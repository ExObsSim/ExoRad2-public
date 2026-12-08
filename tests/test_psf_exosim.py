"""PSFs read from HDF5 files in the PAOS layout, as ExoSim reads them
(``<PSF><format>exosim</format></PSF>``)."""

import astropy.units as u
import h5py
import numpy as np
import pytest
from scipy.special import erf

from exorad.utils.psf_exosim import exosim_psf, exosim_psf_images

PAOS_PIX = 0.5  # um
SIG0, SIG1 = 4.0, 2.5  # um, axis 0 (y) wider than axis 1 (x)


def _gauss(m, s0, s1, c0=0.0, c1=0.0, pix0=PAOS_PIX, pix1=PAOS_PIX):
    """Cell energies of a Gaussian of unit volume (point samples x cell area)."""
    c = m // 2
    i, j = np.indices((m, m), dtype=float)
    x0, x1 = (i - c) * pix0 - c0, (j - c) * pix1 - c1
    img = np.exp(-0.5 * ((x0 / s0) ** 2 + (x1 / s1) ** 2))
    return img * pix0 * pix1 / (2 * np.pi * s0 * s1)


def write_paos(path, images, wls_um, pix0=PAOS_PIX, pix1=PAOS_PIX):
    """PAOS layout: amplitude, axis 0 sampled with ``dy``, ``wl`` in metres."""
    with h5py.File(path, "w") as f:
        for wl, img in zip(wls_um, images, strict=True):
            g = f.create_group(f"{wl}").create_group("S01")
            g["amplitude"] = np.sqrt(img)
            g["dy"] = pix0 * 1e-6
            g["dx"] = pix1 * 1e-6
            g["wl"] = wl * 1e-6
    return str(path)


@pytest.fixture
def single(tmp_path):
    img = _gauss(161, SIG0, SIG1)
    return write_paos(tmp_path / "one.h5", [img], [1.0]), img


def test_peak_pixel_is_the_analytic_pixel_energy(tmp_path):
    # point samples of the Gaussian times the cell area differ from the cell
    # integrals to second order in the pitch: -3e-3 at 0.5 um, -8e-4 at
    # 0.25 um, -2e-4 at 0.125 um
    pix = 0.25
    img = _gauss(321, SIG0, SIG1, pix0=pix, pix1=pix)
    path = write_paos(tmp_path / "fine.h5", [img], [1.0], pix0=pix, pix1=pix)
    delta = 6.0
    prf, kernel, _ = exosim_psf([1.0] * u.um, delta * u.um, path, oversampling=3)
    # pixel centred on the PSF: product of the two 1D fractions
    expected = erf(delta / 2 / (np.sqrt(2) * SIG0)) * erf(
        delta / 2 / (np.sqrt(2) * SIG1)
    )
    assert prf.max() == pytest.approx(expected, rel=1e-3)
    assert kernel.shape == (3, 3)


def test_axis0_is_y_and_axis1_is_x(single):
    path, _ = single
    img = exosim_psf_images([1.0] * u.um, 6.0 * u.um, path, oversampling=3)[0]
    i, j = np.indices(img.shape)
    var0 = (img * (i - img.shape[0] // 2) ** 2).sum() / img.sum() * 2.0**2
    var1 = (img * (j - img.shape[1] // 2) ** 2).sum() / img.sum() * 2.0**2
    # sub-pixel of 2 um: box variance 2**2 / 12 added by the cell integration
    assert np.sqrt(var0) == pytest.approx(np.hypot(SIG0, 2 / np.sqrt(12)), rel=1e-2)
    assert np.sqrt(var1) == pytest.approx(np.hypot(SIG1, 2 / np.sqrt(12)), rel=1e-2)


def test_window_covering_the_file_conserves_the_energy(single):
    path, img = single
    fine = exosim_psf_images([1.0] * u.um, 6.0 * u.um, path, oversampling=3)[0]
    assert fine.sum() == pytest.approx(img.sum(), rel=1e-9)
    assert fine.min() >= 0


def test_wavelengths_between_and_beyond_the_file(tmp_path):
    a, b = _gauss(161, 3.0, 2.0), _gauss(161, 5.0, 3.0)
    path = write_paos(tmp_path / "two.h5", [a, b], [1.0, 2.0])
    lo, hi, mid, out = exosim_psf_images(
        [1.0, 2.0, 1.5, 3.0] * u.um, 6.0 * u.um, path, oversampling=3
    )
    # linear interpolation between the sampled wavelengths
    np.testing.assert_allclose(mid, 0.5 * (lo + hi), rtol=1e-12, atol=1e-15)
    # beyond them: the edge image scaled in size by 3/2, energy kept
    assert out.sum() == pytest.approx(hi.sum(), rel=1e-3)
    i = np.indices(out.shape)[0] - out.shape[0] // 2
    width = lambda im: np.sqrt((im * i**2).sum() / im.sum())  # noqa: E731
    assert width(out) / width(hi) == pytest.approx(1.5, rel=2e-2)


def test_window_size_in_pixels(single):
    path, _ = single
    fine = exosim_psf_images([1.0] * u.um, 6.0 * u.um, path, oversampling=3, size=8)[0]
    assert fine.shape == (8 * 3 - 1, 8 * 3 - 1)  # as ExoSim


def test_unreadable_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError):
        exosim_psf([1.0] * u.um, 6.0 * u.um, str(tmp_path / "none.h5"))


def test_same_images_as_exosim(tmp_path):
    paos = pytest.importorskip("exosim.tasks.instrument.load_psf_paos")
    a = _gauss(121, 3.0, 2.0, c0=0.7, pix0=0.6, pix1=0.4)
    b = _gauss(121, 4.0, 2.5, c1=-0.4, pix0=0.6, pix1=0.4)
    path = write_paos(tmp_path / "two.h5", [a, b], [1.0, 2.0], pix0=0.6, pix1=0.4)
    wl = np.array([0.8, 1.0, 1.4, 2.0, 2.6]) * u.um
    ours = exosim_psf_images(wl, 18.0 * u.um, path, oversampling=3, size=8)
    task = paos.LoadPsfPaos()
    task.set_log_name()
    params = {
        "detector": {
            "spatial_pix": 8,
            "spectral_pix": 8,
            "delta_pix": 18.0 * u.um,
            "oversampling": 3,
        },
        "psf": {"time_dependence": False},
    }
    theirs = task.model(path, params, wl, np.array([0.0]) * u.hr)[0]
    np.testing.assert_allclose(ours, theirs, rtol=1e-10, atol=1e-15)
