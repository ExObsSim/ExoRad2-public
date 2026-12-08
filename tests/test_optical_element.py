import astropy.units as u
import numpy as np
import pytest
from astropy.table import QTable

from exorad.models.optics.opticalElement import OpticalElement
from exorad.models.utils import get_wl_col_name

WL = np.linspace(1.0, 10.0, 50) * u.um


def _desc(**extra):
    d = {"value": "M1", "type": {"value": "surface"}}
    d.update(extra)
    return d


class TestTransmission:
    def test_constant_transmission(self):
        el = OpticalElement(_desc(transmission={"value": 0.9}), WL)
        assert np.allclose(el.transmission, 0.9)
        assert el.position == "path"

    def test_reflectivity_fallback(self):
        el = OpticalElement(_desc(reflectivity={"value": 0.8}), WL)
        assert np.allclose(el.transmission, 0.8)

    def test_wavelength_bounds(self):
        el = OpticalElement(
            _desc(
                transmission={"value": 1.0},
                wl_min={"value": 3.0 * u.um},
                wl_max={"value": 7.0 * u.um},
            ),
            WL,
        )
        assert el.transmission[3.0 * u.um > WL].max() == 0.0
        assert el.transmission[7.0 * u.um < WL].max() == 0.0
        assert el.transmission[(4 * u.um < WL) & (6 * u.um > WL)].min() == 1.0

    def test_default_transmission_is_unity(self):
        el = OpticalElement(_desc(), WL)
        assert np.allclose(el.transmission, 1.0)

    def test_both_without_use_raises(self):
        with pytest.raises(KeyError):
            OpticalElement(
                _desc(transmission={"value": 0.9}, reflectivity={"value": 0.8}), WL
            )

    def test_both_with_use(self):
        el = OpticalElement(
            _desc(
                transmission={"value": 0.9},
                reflectivity={"value": 0.8},
                use={"value": "reflectivity"},
            ),
            WL,
        )
        assert np.allclose(el.transmission, 0.8)

    def test_from_data_table(self):
        data = QTable(
            {
                "Wavelength": [1.0, 10.0] * u.um,
                "Transmission": [0.5, 0.5],
                "Emissivity": [0.5, 0.5],
            }
        )
        el = OpticalElement(_desc(data=data), WL)
        assert np.allclose(el.transmission, 0.5)

    def test_data_table_missing_transmission_column_raises(self):
        data = QTable(
            {
                "Wavelength": [1.0, 10.0] * u.um,
                "Nonsense": [0.5, 0.5],
                "Emissivity": [0.5, 0.5],
            }
        )
        with pytest.raises(KeyError):
            OpticalElement(_desc(data=data), WL)


class TestEmissivityTemperatureAngle:
    def test_constant_emissivity_and_temperature(self):
        el = OpticalElement(
            _desc(
                transmission={"value": 1.0},
                emissivity={"value": 0.1},
                temperature={"value": 80 * u.K},
                solid_angle={"value": 0.5 * u.sr},
            ),
            WL,
        )
        assert np.allclose(el.emissivity, 0.1)
        assert el.temperature == 80 * u.K
        assert el.angle == 0.5 * u.sr

    def test_unitless_temperature_and_angle_get_units(self):
        el = OpticalElement(
            _desc(
                transmission={"value": 1.0},
                temperature={"value": 90},
                solid_angle={"value": 0.3},
            ),
            WL,
        )
        assert el.temperature.unit == u.K
        assert el.angle.unit == u.sr

    def test_detector_box_defaults(self):
        el = OpticalElement({"value": "det", "type": {"value": "detector box"}}, WL)
        assert np.allclose(el.emissivity, 1.0)
        assert el.position == "detector"

    def test_optics_box_position(self):
        el = OpticalElement({"value": "ob", "type": {"value": "optics box"}}, WL)
        assert el.position == "optics box"

    def test_default_emissivity_is_zero(self):
        el = OpticalElement(_desc(transmission={"value": 1.0}), WL)
        assert np.allclose(el.emissivity, 0.0)

    def test_emissivity_from_data_table(self):
        data = QTable(
            {
                "Wavelength": [1.0, 10.0] * u.um,
                "Transmission": [0.9, 0.9],
                "Emissivity": [0.2, 0.2],
            }
        )
        el = OpticalElement(_desc(data=data), WL)
        assert np.allclose(el.emissivity, 0.2)

    def test_emissivity_data_table_missing_column_raises(self):
        data = QTable(
            {
                "Wavelength": [1.0, 10.0] * u.um,
                "Transmission": [0.9, 0.9],
                "Nonsense": [0.2, 0.2],
            }
        )
        with pytest.raises(KeyError):
            OpticalElement(_desc(data=data), WL)


class TestGetWlColName:
    def test_explicit_name(self):
        d = QTable({"lam": [1, 2] * u.um})
        assert get_wl_col_name(d, {"wl_col_name": {"value": "lam"}}) == "lam"

    def test_missing_raises(self):
        d = QTable({"nope": [1, 2]})
        with pytest.raises(KeyError):
            get_wl_col_name(d)


class TestHDF5Element:
    """Optical elements read from an HDF5 file, as in the Ariel MPDB export.

    The file used here mimics the two layouts ExoSim 2 accepts: the curve and
    its wavelength as datasets directly in the group, or inside a subgroup
    named after the curve. Efficiency and emissivity sit on different
    wavelength grids, as they do in the MPDB.
    """

    @pytest.fixture
    def hdf5_file(self, tmp_path):
        h5py = pytest.importorskip("h5py")
        path = tmp_path / "mpdb.hdf5"
        with h5py.File(path, "w") as f:
            # subgroup layout: optics/m1/<key>/{<key>, wavelength}
            g = f.create_group("optics/m1")
            eff = g.create_group("reflectivity.eol")
            eff["wavelength"] = np.array([1.0, 10.0])
            eff["reflectivity.eol"] = np.array([0.9, 0.99])
            eff["reflectivity.eol_flag"] = np.array([0, 0])
            em = g.create_group("emissivity")
            em["wavelength"] = np.array([2.0, 4.0])
            em["emissivity"] = np.array([0.02, 0.04])
            # flat layout: optics/d1/{transmission, wavelength}
            d = f.create_group("optics/d1")
            d["wavelength"] = np.array([1.0, 10.0])
            d["transmission"] = np.array([0.5, 0.5])
        return str(path)

    def _hdf5_desc(self, path, group="optics/m1", **keys):
        return _desc(
            hdf5_file={"value": path},
            group_key={"value": group},
            wavelength_key={"value": "wavelength"},
            **{k: {"value": v} for k, v in keys.items()},
        )

    def test_efficiency_and_emissivity_on_their_own_grids(self, hdf5_file):
        wl = np.array([1.0, 3.0, 5.5, 10.0]) * u.um
        el = OpticalElement(
            self._hdf5_desc(
                hdf5_file,
                efficiency_key="reflectivity.eol",
                emissivity_key="emissivity",
            ),
            wl,
        )
        # linear between (1, 0.9) and (10, 0.99): 0.9 + 0.01 * (wl - 1)
        assert np.allclose(el.transmission, [0.9, 0.92, 0.945, 0.99])
        # linear between (2, 0.02) and (4, 0.04), zero outside that range
        assert np.allclose(el.emissivity, [0.0, 0.03, 0.0, 0.0])

    def test_flat_layout(self, hdf5_file):
        el = OpticalElement(
            self._hdf5_desc(
                hdf5_file, group="optics/d1", efficiency_key="transmission"
            ),
            WL,
        )
        assert np.allclose(el.transmission, 0.5)

    def test_missing_emissivity_key_means_no_emission(self, hdf5_file):
        el = OpticalElement(
            self._hdf5_desc(hdf5_file, efficiency_key="reflectivity.eol"), WL
        )
        assert np.allclose(el.emissivity, 0.0)

    def test_missing_efficiency_key_means_unit_transmission(self, hdf5_file):
        el = OpticalElement(self._hdf5_desc(hdf5_file, emissivity_key="emissivity"), WL)
        assert np.allclose(el.transmission, 1.0)

    def test_unknown_group_raises(self, hdf5_file):
        with pytest.raises(KeyError, match="optics/m9"):
            OpticalElement(
                self._hdf5_desc(
                    hdf5_file, group="optics/m9", efficiency_key="reflectivity.eol"
                ),
                WL,
            )

    def test_unknown_curve_raises(self, hdf5_file):
        with pytest.raises(KeyError, match=r"transmission\.bol"):
            OpticalElement(
                self._hdf5_desc(hdf5_file, efficiency_key="transmission.bol"), WL
            )

    def test_missing_group_key_raises(self, hdf5_file):
        desc = self._hdf5_desc(hdf5_file, efficiency_key="reflectivity.eol")
        del desc["group_key"]
        with pytest.raises(KeyError, match="group_key"):
            OpticalElement(desc, WL)


class TestHDF5CurveSources:
    """Each curve of an HDF5 element can come from its own group or file.

    ``mpdb.hdf5`` mimics the MPDB: ``ta/m1`` has only a reflectivity, ``ta/m2``
    a reflectivity and an emissivity. ``other.hdf5`` holds an emissivity under
    a different wavelength name.
    """

    @pytest.fixture
    def files(self, tmp_path):
        h5py = pytest.importorskip("h5py")
        mpdb, other = tmp_path / "mpdb.hdf5", tmp_path / "other.hdf5"
        with h5py.File(mpdb, "w") as f:
            for group, curves in {
                "ta/m1": {"reflectivity.eol": 0.9},
                "ta/m2": {"reflectivity.eol": 0.5, "emissivity": 0.03},
            }.items():
                for curve, value in curves.items():
                    f[f"{group}/{curve}/wavelength"] = np.array([0.5, 20.0])
                    f[f"{group}/{curve}/{curve}"] = np.array([value, value])
        with h5py.File(other, "w") as f:
            f["c/lambda"] = np.array([0.5, 20.0])
            f["c/emissivity"] = np.array([0.2, 0.2])
        return str(mpdb), str(other)

    @staticmethod
    def _m1(mpdb, **keys):
        return _desc(
            hdf5_file={"value": mpdb},
            group_key={"value": "ta/m1"},
            wavelength_key={"value": "wavelength"},
            efficiency_key={"value": "reflectivity.eol"},
            emissivity_key={"value": "emissivity"},
            **{k: {"value": v} for k, v in keys.items()},
        )

    def test_without_overrides_every_curve_reads_the_shared_group(self, files):
        mpdb, _ = files
        with pytest.raises(KeyError, match="'emissivity' not found in group 'ta/m1'"):
            OpticalElement(self._m1(mpdb), WL)

    def test_emissivity_from_another_group(self, files):
        mpdb, _ = files
        el = OpticalElement(self._m1(mpdb, emissivity_group_key="ta/m2"), WL)
        assert np.allclose(el.transmission, 0.9)  # still ta/m1
        assert np.allclose(el.emissivity, 0.03)  # from ta/m2

    def test_emissivity_from_another_file_and_wavelength_key(self, files):
        mpdb, other = files
        el = OpticalElement(
            self._m1(
                mpdb,
                emissivity_hdf5_file=other,
                emissivity_group_key="c",
                emissivity_wavelength_key="lambda",
            ),
            WL,
        )
        assert np.allclose(el.transmission, 0.9)
        assert np.allclose(el.emissivity, 0.2)

    def test_efficiency_override_leaves_emissivity_on_the_shared_group(self, files):
        mpdb, _ = files
        desc = self._m1(mpdb, efficiency_group_key="ta/m1")
        desc["group_key"] = {"value": "ta/m2"}
        el = OpticalElement(desc, WL)
        assert np.allclose(el.transmission, 0.9)
        assert np.allclose(el.emissivity, 0.03)


class TestDataTableKeys:
    """``efficiency_key`` and ``emissivity_key`` name the columns of a data table."""

    def test_named_columns(self):
        data = QTable()
        data["wavelength"] = [1.0, 10.0] * u.um
        data["transmission_eol"] = [0.8, 0.8]
        data["emissivity_cbe"] = [0.1, 0.1]
        el = OpticalElement(
            _desc(
                data=data,
                efficiency_key={"value": "transmission_eol"},
                emissivity_key={"value": "emissivity_cbe"},
            ),
            WL,
        )
        assert np.allclose(el.transmission, 0.8)
        assert np.allclose(el.emissivity, 0.1)
