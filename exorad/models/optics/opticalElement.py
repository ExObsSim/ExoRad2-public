import os

import numpy as np
from astropy import units as u
from scipy.interpolate import interp1d

from exorad.log import Logger
from exorad.models.utils import get_wl_col_name


class OpticalElement(Logger):
    """
    Handler for an optical element.

    This class represents an optical element within an optical path, managing its
    transmission, emissivity, temperature, and other relevant properties.

    The transmission and emissivity curves can come from

    - a constant (``transmission``, ``reflectivity``, ``emissivity``);
    - a data table already loaded under ``data`` (from ``datafile``), whose
      columns are chosen with ``use`` or ``efficiency_key`` and
      ``emissivity_key``;
    - an HDF5 file, with the same keys ExoSim 2 uses for the Ariel MPDB
      export: ``hdf5_file``, ``group_key``, ``wavelength_key``,
      ``efficiency_key`` and ``emissivity_key``. Each curve is read with its
      own wavelength grid, in micron, and interpolated linearly onto ``wl``,
      with zero outside the tabulated range. The curve can be a dataset next
      to the wavelength dataset in the group, or a subgroup named after the
      curve that holds both datasets. Without ``efficiency_key`` the
      transmission is 1; without ``emissivity_key`` the emissivity follows the
      same rules as an element with no data (``emissivity`` if given, 1 for a
      detector box, 0 otherwise). As in ExoSim 2, one curve can be read from
      another source: ``efficiency_hdf5_file``, ``efficiency_group_key`` and
      ``efficiency_wavelength_key`` (and the same with ``emissivity_``)
      replace the shared keys for that curve only, so a mirror can take its
      reflectivity from its own group and its emissivity from another group or
      file.

    Parameters
    ----------
    description : dict
        Dictionary containing the optical element's description from the payload
        configuration file.
    wl : `astropy.units.Quantity` or array_like
        Wavelength grid where the optical properties of the element are evaluated.
        Should have units of length (e.g., microns).

    Raises
    ------
    KeyError
        If a requested column, HDF5 group or HDF5 dataset is missing, or if an
        HDF5 element lacks ``group_key`` or ``wavelength_key``.

    Examples
    --------
    An element read from the MPDB export, as in the Ariel payload files:

    >>> description = {
    ...     "value": "M2",
    ...     "type": {"value": "surface"},
    ...     "temperature": {"value": 60 * u.K},
    ...     "hdf5_file": {"value": "surfaces/20250506_ITER_6.hdf5"},
    ...     "group_key": {"value": "ta/m2"},
    ...     "wavelength_key": {"value": "wavelength"},
    ...     "efficiency_key": {"value": "reflectivity.eol"},
    ...     "emissivity_key": {"value": "emissivity"},
    ... }
    >>> element = OpticalElement(
    ...     description, wl_grid
    ... )  # doctest: +SKIP

    M1 has only a reflectivity in the MPDB; its emissivity can be read from the
    group of M2:

    >>> description.update(
    ...     value="M1",
    ...     group_key={"value": "ta/m1"},
    ...     emissivity_group_key={"value": "ta/m2"},
    ... )
    >>> element = OpticalElement(
    ...     description, wl_grid
    ... )  # doctest: +SKIP

    Attributes
    ----------
    name : str
        Name of the optical element.
    description : dict
        Original description dictionary of the optical element.
    wl : `astropy.units.Quantity` or array_like
        Wavelength grid.
    transmission : `numpy.ndarray`
        Transmission of the optical element evaluated over the wavelength grid.
    emissivity : `numpy.ndarray`
        Emissivity of the optical element evaluated over the wavelength grid.
    temperature : `astropy.units.Quantity` or None
        Temperature of the optical element in Kelvin. `None` if not specified.
    type : str
        Type of the optical element (e.g., "detector box", "optics box", "surface").
    position : str
        Position of the optical element in the optical path (e.g., "detector",
        "optics box", "path").
    angle : `astropy.units.Quantity` or None
        Solid angle associated with the optical element in steradians. `None` if
        not specified.

    """

    def __init__(self, description, wl):
        """
        Initialize the OpticalElement instance.

        Parameters
        ----------
        description : dict
            Dictionary containing the optical element's description.
        wl : `astropy.units.Quantity` or array_like
            Wavelength grid with appropriate units.
        """
        super().__init__()
        self.name = description["value"]
        self.debug(f"Initializing OpticalElement: {self.name}")
        self.description = description
        self.wl = wl
        self.type = self.description["type"]["value"]
        self.transmission = self._get_transmission()
        self.emissivity = self._get_emissivity()
        self.temperature = self._get_temperature()
        self.position = self._get_position()
        self.angle = self._get_angle()

    def _get_angle(self):
        """
        Retrieve and process the solid angle of the optical element.

        Returns
        -------
        angle : `astropy.units.Quantity` or None
            Solid angle in steradians if specified; otherwise, `None`.
        """
        if "solid_angle" in self.description:
            angle_value = self.description["solid_angle"]["value"]
            if hasattr(angle_value, "unit"):
                return angle_value.to(u.sr)
            self.debug("Angle assumed to be in steradians (sr)")
            return angle_value * u.sr
        # If not specified, return None to use the default value from the instrument
        return None

    def _get_position(self):
        """
        Determine the position of the optical element in the optical path.

        Returns
        -------
        position : str
            Position identifier ("detector", "optics box", or "path").
        """
        if self.type == "detector box":
            return "detector"
        if self.type == "optics box":
            return "optics box"
        return "path"

    def _get_temperature(self):
        """
        Retrieve and process the temperature of the optical element.

        Returns
        -------
        temperature : `astropy.units.Quantity` or None
            Temperature in Kelvin if specified; otherwise, `None`.
        """
        if "temperature" in self.description:
            temp_value = self.description["temperature"]["value"]
            if hasattr(temp_value, "unit"):
                return temp_value.to(u.K)
            self.debug("Temperature assumed to be in Kelvin (K)")
            return temp_value * u.K
        return None

    def _get_transmission(self):
        """
        Calculate the transmission of the optical element over the wavelength grid.

        The method handles various scenarios:
        - If a transmission data file is provided, it interpolates the transmission
          based on the wavelength grid.
        - If both transmission and reflectivity are provided without a specified
          "use" key, it raises an error.
        - Applies wavelength boundaries (`wl_min` and `wl_max`) if specified.

        Returns
        -------
        transmission : `numpy.ndarray`
            Transmission values corresponding to the wavelength grid.

        Raises
        ------
        KeyError
            If the required transmission or reflectivity column is not found in the
            transmission data file.
        """
        if "hdf5_file" in self.description:
            if "efficiency_key" in self.description:
                self.debug("Transmission read from HDF5 file")
                transmission = self._interpolate_hdf5_curve("efficiency_key")
            else:
                self.debug("No efficiency_key for HDF5 element: transmission is 1")
                transmission = np.ones(self.wl.size)
        elif "data" in self.description:
            self.debug("Transmission data file found")
            # Determine which column to use for transmission
            if "use" in self.description:
                colname = self.description["use"]["value"]
            elif "efficiency_key" in self.description:
                colname = self.description["efficiency_key"]["value"]
            else:
                try:
                    colname = "Transmission"
                    _ = self.description["data"][colname]
                except KeyError:
                    try:
                        colname = "Reflectivity"
                        _ = self.description["data"][colname]
                    except KeyError:
                        error_msg = (
                            f"{colname} column name not found in transmission data file"
                        )
                        self.error(error_msg)
                        raise KeyError(error_msg) from None

            # Get the wavelength column name from the data
            wl_colname = get_wl_col_name(
                self.description["data"], description=self.description
            )
            # Create an interpolation function for transmission
            tr_func = interp1d(
                self.description["data"][wl_colname],
                self.description["data"][colname],
                assume_sorted=False,
                fill_value=0.0,
                bounds_error=False,
            )
            # Evaluate the transmission over the wavelength grid
            transmission = tr_func(self.wl)
        elif "transmission" in self.description and "reflectivity" in self.description:
            if "use" in self.description:
                key = self.description["use"]["value"]
                transmission = np.ones(self.wl.size) * self.description[key]["value"]
            else:
                error_msg = "Both transmission and reflectivity are included but 'use' is not indicated"
                self.error(error_msg)
                raise KeyError(error_msg)
        elif "transmission" in self.description or "reflectivity" in self.description:
            try:
                transmission = (
                    np.ones(self.wl.size) * self.description["transmission"]["value"]
                )
            except KeyError:
                transmission = (
                    np.ones(self.wl.size) * self.description["reflectivity"]["value"]
                )
                self.debug(
                    f"Reflectivity keyword found for transmission for {self.name}"
                )
            # Apply wavelength lower bound if specified
            if "wl_min" in self.description:
                wl_min = self.description["wl_min"]["value"].to(self.wl.unit)
                self.debug(f"Transmission lower boundary at {wl_min}")
                idx = np.where(self.wl < wl_min)
                transmission[idx] = 0.0
            # Apply wavelength upper bound if specified
            if "wl_max" in self.description:
                wl_max = self.description["wl_max"]["value"].to(self.wl.unit)
                self.debug(f"Transmission upper boundary at {wl_max}")
                idx = np.where(self.wl > wl_max)
                transmission[idx] = 0.0
        else:
            # Default transmission is 1 (no attenuation)
            transmission = np.ones(self.wl.size)
        self.debug(f"Transmission: {transmission}")
        return transmission

    def _get_emissivity(self):
        """
        Calculate the emissivity of the optical element over the wavelength grid.

        The method handles various scenarios:
        - If an emissivity data file is provided, it interpolates the emissivity
          based on the wavelength grid.
        - If emissivity is specified directly, it applies the constant value.
        - For "detector box" type, emissivity is set to 1.
        - Otherwise, emissivity is set to 0.

        Returns
        -------
        emissivity : `numpy.ndarray`
            Emissivity values corresponding to the wavelength grid.

        Raises
        ------
        KeyError
            If the emissivity column is not found in the emissivity data file.
        """
        if "hdf5_file" in self.description and "emissivity_key" in self.description:
            self.debug("Emissivity read from HDF5 file")
            emissivity = self._interpolate_hdf5_curve("emissivity_key")
        elif "data" in self.description and "hdf5_file" not in self.description:
            self.debug("Emissivity data file found")
            # Get the wavelength column name from the data
            wl_colname = get_wl_col_name(
                self.description["data"], description=self.description
            )

            # Determine the emissivity column name
            em_colname = None
            em_keys = ["Emissivity", "emissivity"]
            if "emissivity_key" in self.description:
                em_keys = [self.description["emissivity_key"]["value"]]
            for em_key in em_keys:
                if em_key in self.description["data"].keys():
                    em_colname = em_key
                    break
            if em_colname is None:
                error_msg = "Emissivity column not found in transmission data file"
                self.error(error_msg)
                raise KeyError(error_msg)

            # Create an interpolation function for emissivity
            em_func = interp1d(
                self.description["data"][wl_colname],
                self.description["data"][em_colname],
                assume_sorted=False,
                fill_value=0.0,
                bounds_error=False,
            )
            # Evaluate the emissivity over the wavelength grid
            emissivity = em_func(self.wl)
        elif "emissivity" in self.description:
            # Apply a constant emissivity value
            emissivity = np.ones(self.wl.size) * self.description["emissivity"]["value"]
        elif self.type == "detector box":
            # Default emissivity for detector box is 1
            emissivity = np.ones(self.wl.size)
        else:
            # Default emissivity is 0 (non-emissive)
            emissivity = np.zeros(self.wl.size)
        self.debug(f"Emissivity: {emissivity}")
        return emissivity

    def _read_hdf5_curve(self, key_name):
        """
        Read one curve of the element from its HDF5 file.

        The file, group and wavelength dataset are those of the curve when
        ``<curve>_hdf5_file``, ``<curve>_group_key`` or
        ``<curve>_wavelength_key`` are given (``<curve>`` is ``key_name``
        without ``_key``), and the element's ``hdf5_file``, ``group_key`` and
        ``wavelength_key`` otherwise.

        Parameters
        ----------
        key_name : str
            Description key that names the curve, ``"efficiency_key"`` or
            ``"emissivity_key"``.

        Returns
        -------
        wavelength : `numpy.ndarray`
            Tabulated wavelengths, in micron (the convention of the MPDB export
            and of ExoSim 2, which reads them as micron).
        values : `numpy.ndarray`
            Curve values, dimensionless.

        Raises
        ------
        KeyError
            If ``group_key`` or ``wavelength_key`` is missing from the
            description, or if the group, the curve or its wavelengths are not
            in the file.
        """
        import h5py

        curve = key_name.removesuffix("_key")

        def source(name):
            # the curve's own key wins over the element's shared one
            for key in (f"{curve}_{name}", name):
                if key in self.description:
                    return str(self.description[key]["value"])
            return None

        path = os.path.expanduser(source("hdf5_file"))
        group_key, wl_key = source("group_key"), source("wavelength_key")
        for required, value in (("group_key", group_key), ("wavelength_key", wl_key)):
            if value is None:
                error_msg = f"{self.name}: '{required}' is needed to read {path}"
                self.error(error_msg)
                raise KeyError(error_msg)
        read_key = str(self.description[key_name]["value"])

        with h5py.File(path, "r") as f:
            if group_key not in f:
                error_msg = f"{self.name}: group '{group_key}' not found in {path}"
                self.error(error_msg)
                raise KeyError(error_msg)
            group = f[group_key]
            if read_key not in group:
                error_msg = (
                    f"{self.name}: '{read_key}' not found in group '{group_key}' "
                    f"of {path}"
                )
                self.error(error_msg)
                raise KeyError(error_msg)
            # the curve is either a dataset next to the wavelengths, or a
            # subgroup holding both, named after the curve
            container = (
                group[read_key] if isinstance(group[read_key], h5py.Group) else group
            )
            if wl_key not in container or not isinstance(
                container[read_key], h5py.Dataset
            ):
                error_msg = (
                    f"{self.name}: datasets '{wl_key}' and '{read_key}' not found "
                    f"in '{container.name}' of {path}"
                )
                self.error(error_msg)
                raise KeyError(error_msg)
            wavelength = np.asarray(container[wl_key][:], dtype=float)
            values = np.asarray(container[read_key][:], dtype=float)
        return wavelength, values

    def _interpolate_hdf5_curve(self, key_name):
        """
        Interpolate one HDF5 curve onto the wavelength grid of the element.

        Linear interpolation on the curve's own wavelengths, zero outside the
        tabulated range, as for the curves read from data tables.

        Parameters
        ----------
        key_name : str
            ``"efficiency_key"`` or ``"emissivity_key"``.

        Returns
        -------
        `numpy.ndarray`
            Curve values on ``self.wl``.
        """
        wavelength, values = self._read_hdf5_curve(key_name)
        wl = self.wl.to(u.um).value if hasattr(self.wl, "unit") else self.wl
        func = interp1d(
            wavelength,
            values,
            assume_sorted=False,
            fill_value=0.0,
            bounds_error=False,
        )
        return func(wl)
