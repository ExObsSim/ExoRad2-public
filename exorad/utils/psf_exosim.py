"""
PSFs read from HDF5 files in the PAOS layout, the way ExoSim 2 reads them.

Select it in a channel with::

    <PSF> path/to/psf.h5
        <format> exosim </format>
        <oversampling> 3 </oversampling>   (optional, default 3)
    </PSF>

The file has one group per wavelength, named after the wavelength in micron
with a decimal point (``"0.7"``, ``"1.0"``), each holding one or more surface
groups; the last one (sorted by name) gives ``amplitude``, ``dy`` and ``dx``
(the sample pitch of array axes 0 and 1, in metres) and ``wl`` (metres). This
is the layout of PAOS and of the PSFs that ``arielpayloads.psf_ensemble``
extracts from an ensemble, and the one ExoSim's ``LoadPsfPaos`` reads.

Physical model and numerics
---------------------------
The image is the squared amplitude; each sample is the energy in its cell
(``dy x dx``, centred on the sample), so the sum of the image is the fraction
of the energy the file puts in the focal plane. The steps are those of
ExoSim's ``LoadPsfPaos``, ported here so that the two codes give the same
images:

1. each image is rebinned exactly onto a grid of sub-pixels of size
   ``delta_pix / oversampling``: every sub-pixel receives the overlap of the
   file cells with it, which conserves the energy inside the window. The
   centre sample of the file array (``shape // 2``) falls on the centre
   sub-pixel ``L // 2``;
2. between the sampled wavelengths the sub-pixel images are interpolated
   linearly; outside them the image of the nearest sampled wavelength
   :math:`\\lambda_e` is stretched by :math:`s = \\lambda / \\lambda_e` about
   its centre, conserving its energy, which is exact for the diffraction
   pattern and keeps the aberrations of the edge wavelength;
3. the pixel response is the sum over a box of ``oversampling x
   oversampling`` sub-pixels (a uniform pixel, no diffusion): the PRF at
   each sub-pixel is the energy collected by a pixel centred there, so its
   maximum is the largest energy a pixel can collect over the sub-pixel
   phases.

The window is ``L = size * oversampling - 1`` sub-pixels on both axes, as in
ExoSim. ExoSim takes ``size`` from the detector (the smaller of the two
sizes); ExoRad does not know it, so by default the window covers the whole
file array and no energy is cut. Array axis 0 is the y direction (spatial
for a spectrometer) and axis 1 the x direction (spectral), as in ExoSim and
in ``find_aperture_radius``.

Example
-------
>>> prf, kernel, extent = exosim_psf(
...     [0.7] * u.um, 18 * u.um, "psf.h5"
... )  # doctest: +SKIP
>>> prf.max()  # largest fraction of the energy in one pixel  # doctest: +SKIP
"""

from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from typing import Any

import astropy.units as u
import h5py
import numpy as np
from scipy import signal
from scipy.interpolate import interp1d

logger = logging.getLogger("exorad.psf_exosim")

DEFAULT_OVERSAMPLING = 3
_KEY = re.compile(r"\d+(?:\.\d*)")


def psf_oversampling(psf_description) -> int:
    """
    Sub-pixels per pixel for a ``<PSF>`` entry: its ``oversampling`` child, or 3.

    Parameters
    ----------
    psf_description : dict
        the ``PSF`` entry of a channel, as ``LoadOptions`` reads it

    Returns
    -------
    int
        the oversampling

    Raises
    ------
    ValueError
        if it is not a positive integer
    """
    entry = (
        psf_description.get("oversampling")
        if isinstance(psf_description, dict)
        else None
    )
    if entry is None:
        return DEFAULT_OVERSAMPLING
    value: Any = entry["value"] if isinstance(entry, dict) else entry
    number = float(getattr(value, "value", value))
    if number != int(number) or int(number) < 1:
        raise ValueError(f"PSF oversampling must be a positive integer, got {value}")
    return int(number)


# ------------------------------------------------------------ reading


def _read(filename):
    """Sampled wavelengths (um, ascending) and (image, pitch0, pitch1 in um)."""
    try:
        data = h5py.File(os.path.expanduser(filename), "r")
    except OSError as e:
        raise FileNotFoundError(f"cannot read the PSF file {filename}: {e}") from e
    wls, images = [], []
    with data:
        for key in [k for k in data if _KEY.match(k)]:
            surface = data[key][max(data[key].keys())]  # last surface by name
            amp = surface["amplitude"][()]
            wls.append(float(surface["wl"][()]) * 1e6)
            images.append(
                (
                    amp * amp,
                    float(surface["dy"][()]) * 1e6,
                    float(surface["dx"][()]) * 1e6,
                )
            )
    if not wls:
        raise ValueError(f"no wavelength group in the PSF file {filename}")
    order = np.argsort(wls)
    return np.asarray(wls)[order], [images[k] for k in order]


# ------------------------------------------------------------ resampling


def _overlap_matrix(sub_centres, sub_size, paos_centres, paos_size):
    """
    Overlap matrix between two sets of equally spaced 1D cells.

    Element ``[i, j]`` is the length of the overlap between the sub-pixel
    ``i`` and the file cell ``j``, divided by the file cell length: each row of
    ``W @ image`` is the energy collected by the sub-pixel.
    """
    s_lo = (sub_centres - 0.5 * sub_size)[:, None]
    s_hi = (sub_centres + 0.5 * sub_size)[:, None]
    p_lo = (paos_centres - 0.5 * paos_size)[None, :]
    p_hi = (paos_centres + 0.5 * paos_size)[None, :]
    overlap = np.clip(np.minimum(s_hi, p_hi) - np.maximum(s_lo, p_lo), 0.0, None)
    return overlap / paos_size


def _rebin(ima, pitch0, pitch1, sub, length):
    """Exact rebinning onto ``length x length`` sub-pixels of size ``sub``."""
    paos_0 = np.arange(ima.shape[0]) * pitch0
    paos_1 = np.arange(ima.shape[1]) * pitch1
    grid = np.arange(length) * sub
    grid_0 = grid - (grid[length // 2] - paos_0[ima.shape[0] // 2])
    grid_1 = grid - (grid[length // 2] - paos_1[ima.shape[1] // 2])
    w0 = _overlap_matrix(grid_0, sub, paos_0, pitch0)
    w1 = _overlap_matrix(grid_1, sub, paos_1, pitch1)
    return w0 @ ima @ w1.T


def _scaling_matrix(n, s):
    """
    Exact rebinning of ``n`` cells stretched by ``s`` about the centre cell
    ``n // 2`` back onto the same cells.
    """
    idx = np.arange(n) - n // 2
    out_lo, out_hi = (idx - 0.5)[:, None], (idx + 0.5)[:, None]
    src_lo, src_hi = (s * (idx - 0.5))[None, :], (s * (idx + 0.5))[None, :]
    overlap = np.clip(
        np.minimum(out_hi, src_hi) - np.maximum(out_lo, src_lo), 0.0, None
    )
    return overlap / s


def scale_psf_image(image, s):
    """
    Stretch an image of cell energies by ``s`` about its centre cell, keeping
    the energy that stays in the window (ExoSim's ``scale_psf_image``).
    """
    image = np.asarray(image, dtype=float)
    if s <= 0:
        raise ValueError("the scale factor must be positive")
    if abs(s - 1.0) < 1e-12:
        return image.copy()
    return (
        _scaling_matrix(image.shape[0], s)
        @ image
        @ _scaling_matrix(image.shape[1], s).T
    )


def _interpolate(cube, wl_sampled, wl):
    """
    Images at ``wl`` from the images at ``wl_sampled`` (ascending), as
    ExoSim's ``LoadPsfPaos.wl_interpolate``: linear inside, scaled edge image
    outside, the edge image scaled everywhere when a single one is given.
    """
    out = np.empty((wl.size, *cube.shape[1:]))
    if wl_sampled.size > 1:
        flat = cube.reshape(cube.shape[0], -1)
        f = interp1d(
            wl_sampled, flat, axis=0, bounds_error=False, fill_value="extrapolate"
        )
        out[:] = f(wl).reshape(out.shape)
        for mask, edge in ((wl < wl_sampled[0], 0), (wl > wl_sampled[-1], -1)):
            for k in np.where(mask)[0]:
                out[k] = scale_psf_image(cube[edge], wl[k] / wl_sampled[edge])
    else:
        for k in range(wl.size):
            out[k] = scale_psf_image(cube[0], wl[k] / wl_sampled[0])
    return out


@lru_cache(maxsize=16)
def _sampled_cube(filename, signature, delta_um, oversampling, size):
    """Sub-pixel images at the sampled wavelengths (cached per file and grid)."""
    wl_sampled, images = _read(filename)
    sub = delta_um / oversampling
    if size is None:
        extent = max(max(im.shape[0] * p0, im.shape[1] * p1) for im, p0, p1 in images)
        size = int(np.ceil(extent / delta_um)) + 1
    length = int(size * oversampling - 1)
    cube = np.array([_rebin(im, p0, p1, sub, length) for im, p0, p1 in images])
    return wl_sampled, cube


def exosim_psf_images(
    wl, delta_pix, filename, oversampling=DEFAULT_OVERSAMPLING, size=None
):
    """
    Sub-pixel PSF images at the given wavelengths, as ExoSim computes them.

    Parameters
    ----------
    wl : astropy.units.Quantity
        wavelengths (any length unit)
    delta_pix : astropy.units.Quantity
        detector pixel size
    filename : str
        HDF5 file in the PAOS layout
    oversampling : int
        sub-pixels per pixel (default 3, the oversampling of the Ariel
        channels in ExoSim)
    size : int, optional
        window side in pixels (default: the whole file array)

    Returns
    -------
    numpy.ndarray
        ``(n_wl, L, L)`` images, ``L = size * oversampling - 1``; each sample
        is the energy in its sub-pixel. Axis 1 is y, axis 2 is x.

    Raises
    ------
    FileNotFoundError
        if the file cannot be opened
    ValueError
        if it has no wavelength group
    """
    path = os.path.expanduser(str(filename))
    if not os.path.isfile(path):
        raise FileNotFoundError(f"PSF file not found: {filename}")
    stat = os.stat(path)
    wl_um = np.atleast_1d(u.Quantity(wl).to_value(u.um)).astype(float)
    delta_um = float(u.Quantity(delta_pix).to_value(u.um))
    wl_sampled, cube = _sampled_cube(
        path,
        (stat.st_size, stat.st_mtime_ns),
        delta_um,
        int(oversampling),
        None if size is None else int(size),
    )
    return _interpolate(cube, wl_sampled, wl_um)


def exosim_psf(wl, delta_pix, filename, oversampling=DEFAULT_OVERSAMPLING, size=None):
    """
    PRF of the first wavelength of ``wl``, in the form ExoRad's instruments use.

    Parameters
    ----------
    wl : astropy.units.Quantity
        wavelength (the first value is used, as for the other PSF formats)
    delta_pix : astropy.units.Quantity
        detector pixel size
    filename : str
        HDF5 file in the PAOS layout
    oversampling : int
        sub-pixels per pixel (default 3)
    size : int, optional
        window side in pixels (default: the whole file array)

    Returns
    -------
    numpy.ndarray
        PRF: at each sub-pixel, the energy collected by a pixel centred there
        (axis 0 along y, axis 1 along x)
    numpy.ndarray
        the pixel kernel, ``oversampling x oversampling`` ones
    tuple of astropy.units.Quantity
        extent of the window ``(x_min, x_max, y_min, y_max)``, for plotting

    Raises
    ------
    FileNotFoundError
        if the file cannot be opened
    """
    wl = np.atleast_1d(u.Quantity(wl))[:1]
    image = exosim_psf_images(wl, delta_pix, filename, oversampling, size)[0]
    kernel = np.ones((int(oversampling), int(oversampling)))
    prf = signal.convolve2d(image, kernel, mode="same")
    sub = u.Quantity(delta_pix).to(u.um) / oversampling
    half0, half1 = (image.shape[0] // 2) * sub, (image.shape[1] // 2) * sub
    extent = (-half1, half1, -half0, half0)
    logger.debug(f"PSF from {filename} at {wl[0]}: peak pixel fraction {prf.max():.4g}")
    return prf, kernel, extent
