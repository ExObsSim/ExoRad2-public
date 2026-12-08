"""PSF-format and encircled-energy aperture branches of the instruments."""

import copy

import astropy.units as u
import numpy as np
import pytest
from astropy.io import fits
from test_options import payload_file

from exorad.models.instruments import Photometer, Spectrometer
from exorad.tasks.loadOptions import LoadOptions

_OPTIONS = LoadOptions()(filename=payload_file())


@pytest.fixture
def options():
    return copy.deepcopy(_OPTIONS)


@pytest.fixture
def fits_psf(tmp_path):
    yy, xx = np.mgrid[-32:32, -32:32]
    img = np.exp(-(xx**2 + yy**2) / 40.0)
    img /= img.sum()
    hdr = fits.Header()
    hdr["CDELT1"] = hdr["CDELT2"] = 0.5
    hdr["CRPIX1"] = hdr["CRPIX2"] = 32
    hdr["WAVELEN"] = 0.55
    path = tmp_path / "psf.fits"
    fits.writeto(path, img.astype(np.float64), hdr)
    return str(path)


class TestPhotometerPSF:
    def test_ene_aperture_with_airy_psf(self, options):
        options["channel"]["Phot"]["aperture"] = {"EnE": {"value": 0.83}}
        phot = Photometer("Phot", options["channel"]["Phot"], options)
        phot.build()
        assert phot.built_instr["window_size_px"] is not None

    def test_paos_psf(self, options, paos_h5):
        options["channel"]["Phot"]["PSF"] = {
            "value": paos_h5,
            "format": {"value": "paos"},
        }
        phot = Photometer("Phot", options["channel"]["Phot"], options)
        phot.build()
        assert phot.built_instr["PRF"].ndim == 2

    def test_pixel_based_psf_with_ene(self, options, fits_psf):
        options["channel"]["Phot"]["PSF"] = {
            "value": fits_psf,
            "format": {"value": "pixel_based"},
        }
        options["channel"]["Phot"]["aperture"] = {"EnE": {"value": 0.83}}
        phot = Photometer("Phot", options["channel"]["Phot"], options)
        phot.build()
        assert phot.built_instr["window_size_px"] is not None


class TestSpectrometerPSF:
    def test_paos_psf(self, options, paos_h5):
        options["channel"]["Spec"]["PSF"] = {
            "value": paos_h5,
            "format": {"value": "paos"},
        }
        spec = Spectrometer("Spec", options["channel"]["Spec"], options)
        spec.build()
        assert "gain_prf_data" in spec.built_instr

    def test_pixel_based_psf(self, options, fits_psf):
        options["channel"]["Spec"]["PSF"] = {
            "value": fits_psf,
            "format": {"value": "pixel_based"},
        }
        spec = Spectrometer("Spec", options["channel"]["Spec"], options)
        spec.build()
        assert "gain_prf_data" in spec.built_instr

    def test_wfe_strehl(self, options):
        options["channel"]["Spec"]["WFErms"] = {"value": 100 * u.nm}
        spec = Spectrometer("Spec", options["channel"]["Spec"], options)
        spec.build()
        assert spec.built_instr is not None


# --------------------------------------------------------------------------
# <format>exosim</format>: HDF5 in the PAOS layout, read as ExoSim reads it

SIG_Y, SIG_X = 12.0, 6.0  # um, wider along y (array axis 0)


def _exosim_file(path, wl_um, pitch=1.0, m=161):
    import h5py

    c = m // 2
    i, j = np.indices((m, m), dtype=float)
    img = np.exp(
        -0.5 * ((((i - c) * pitch) / SIG_Y) ** 2 + (((j - c) * pitch) / SIG_X) ** 2)
    )
    img /= img.sum()
    with h5py.File(path, "w") as f:
        g = f.create_group(f"{wl_um}").create_group("S01")
        g["amplitude"] = np.sqrt(img)
        g["dy"] = pitch * 1e-6
        g["dx"] = pitch * 1e-6
        g["wl"] = wl_um * 1e-6
    return str(path)


def _pixel_fraction(delta, sigma):
    from scipy.special import erf

    return erf(delta / 2 / (np.sqrt(2) * sigma))


class TestExosimFormat:
    def test_photometer_peak_pixel(self, options, tmp_path):
        options["channel"]["Phot"]["PSF"] = {
            "value": _exosim_file(tmp_path / "p.h5", 0.55),
            "format": {"value": "exosim"},
        }
        phot = Photometer("Phot", options["channel"]["Phot"], options)
        phot.build()
        s = phot.table["Wavelength"][0].to_value(u.um) / 0.55  # size scaling
        expected = _pixel_fraction(18.0, SIG_Y * s) * _pixel_fraction(18.0, SIG_X * s)
        assert phot.built_instr["PRF"].max() == pytest.approx(expected, rel=1e-2)

    def test_photometer_oversampling_option(self, options, tmp_path):
        options["channel"]["Phot"]["PSF"] = {
            "value": _exosim_file(tmp_path / "p.h5", 0.55),
            "format": {"value": "exosim"},
            "oversampling": {"value": 5},
        }
        phot = Photometer("Phot", options["channel"]["Phot"], options)
        phot.build()
        assert phot.built_instr["pixelRF"].shape == (5, 5)

    def test_photometer_encircled_energy_aperture(self, options, tmp_path):
        # a Gaussian with sigma = c F lambda on both axes: the ellipse of
        # radius r (in F-lambda) holds 1 - exp(-r^2 / 2 c^2)
        fx = options["channel"]["Phot"]["Fnum_x"]["value"].value
        fy = options["channel"]["Phot"]["Fnum_y"]["value"].value
        import h5py

        # c = 1: the 83% radius (1.9 F-lambda) is above 1, the smallest radius
        # find_aperture_radius tries
        wl, c, m, pitch = 0.55, 1.0, 481, 0.5
        i, j = np.indices((m, m), dtype=float)
        y, x = (i - m // 2) * pitch, (j - m // 2) * pitch
        img = np.exp(-0.5 * ((y / (c * fy * wl)) ** 2 + (x / (c * fx * wl)) ** 2))
        img /= img.sum()
        path = tmp_path / "ee.h5"
        with h5py.File(path, "w") as f:
            g = f.create_group(f"{wl}").create_group("S01")
            g["amplitude"] = np.sqrt(img)
            g["dy"] = g["dx"] = pitch * 1e-6
            g["wl"] = wl * 1e-6
        options["channel"]["Phot"]["PSF"] = {
            "value": str(path),
            "format": {"value": "exosim"},
            "oversampling": {"value": 9},
        }
        options["channel"]["Phot"]["aperture"] = {"EnE": {"value": 0.83}}
        # a pixel much smaller than the PSF, so that the PRF (the PSF
        # convolved with the pixel) is still close to the Gaussian
        delta = 2.0
        options["channel"]["Phot"]["detector"]["delta_pix"]["value"] = delta * u.um
        phot = Photometer("Phot", options["channel"]["Phot"], options)
        phot.build()
        lam = phot.table["Wavelength"][0].to_value(u.um)
        # find_aperture_radius interpolates linearly between whole radii:
        # do the same on the analytic curve. At the band wavelength lam the
        # image is stretched by lam / wl, so sigma is still c F lam
        radii = np.arange(1, 6)
        ee = 1 - np.exp(-(radii**2) / (2 * c**2))
        r = np.interp(0.83, ee, radii)
        expected = np.pi * r**2 * fx * fy * lam**2 / delta**2
        got = float(np.atleast_1d(phot.built_instr["window_size_px"])[0])
        assert got == pytest.approx(expected, rel=3e-2)

    def test_spectrometer_gain_collapses_the_spectral_axis(self, options, tmp_path):
        options["channel"]["Spec"]["PSF"] = {
            "value": _exosim_file(tmp_path / "s.h5", 1.5),
            "format": {"value": "exosim"},
        }
        options["channel"]["Spec"].pop("WFErms", None)
        spec = Spectrometer("Spec", options["channel"]["Spec"], options)
        spec.build()
        gain = spec.built_instr["gain_prf_data"]
        wl = np.asarray(gain["wl_grid"]["value"])
        got = np.asarray(gain["data"]["value"])
        # brightest pixel row of the spatial (y) profile, checked at the
        # wavelength nearest to the one of the file (elsewhere the image is
        # stretched on the sub-pixel grid, as in ExoSim)
        k = int(np.argmin(np.abs(wl - 1.5)))
        assert got[k] == pytest.approx(
            _pixel_fraction(18.0, SIG_Y * wl[k] / 1.5), rel=1e-2
        )
        # summing along y instead (the legacy axis) would give the x profile
        assert np.all(got < 0.9 * _pixel_fraction(18.0, SIG_X * wl / 1.5))
