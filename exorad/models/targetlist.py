import re

import openpyxl
from astropy import units as u
from astropy.io import ascii

from exorad.log import Logger
from exorad.models.target import Target


def compactString(string):
    return string.replace(" ", "").replace("-", "").lower()


def stripUnitString(string):
    return string.replace("[", "").replace("]", "")


class BaseTargetList(Logger):
    """
    Target list base class
    """

    def __init__(self):
        self.set_log_name()

        self.read_data()
        self._targets = self.create_target_list()

    def star_keys(self):
        raise NotImplementedError

    def star_data(self):
        raise NotImplementedError

    def read_data(self):
        raise NotImplementedError

    def create_target_list(self):
        star_keys = self.star_keys()

        star_data = self.star_data()

        # print(planet_data)
        # print(type(planet_data))
        # quit()
        planet_data = None
        planet_keys = None
        try:
            planet_keys = self.planet_keys()
            planet_data = self.planet_data()
        except Exception:
            pass

        target_list = []
        if planet_data:
            for i, (star, planet) in enumerate(
                zip(star_data, planet_data, strict=False)
            ):
                target = Target()
                target.planet = Target()
                target.star = Target()

                planet_dict = dict(zip(planet_keys, planet, strict=False))

                target.planet.__dict__.update(planet_dict)

                star_dict = dict(zip(star_keys, star, strict=False))

                target.star.__dict__.update(star_dict)
                target.name = target.planet.name
                target.id = i

                target_list.append(target)
        else:
            for i, star in enumerate(star_data):
                target = Target()
                target.star = Target()
                target.id = i

                star_dict = dict(zip(star_keys, star, strict=False))

                target.star.__dict__.update(star_dict)
                target.name = target.star.name

                target_list.append(target)
        return target_list

    @property
    def target(self):
        return self._targets

    def searchTarget(self, name):
        # method inspired from similar functionality in ExoData
        searchName = compactString(name)
        return [
            target
            for target in self.target
            if re.search(searchName, compactString(str(target.star.name)))
            or re.search(searchName, compactString(str(target.planet.name)))
        ]


class XLXSTargetList(BaseTargetList):
    """
    It parses a .xlsx file into a :class:`BaseTargetList` class
    """

    star_data_columns = (1, 6)
    planet_data_columns = (8, 18)
    number_to_be_observed_column = 20
    data_row0 = 4
    units_row = 3

    def __init__(self, filename):
        self.filename = filename

        super().__init__()

    def _get_cell_value(self, row, col):
        cell = self.tmpSheet.cell(row=row + 1, column=col + 1)
        if cell.value is None:
            return ""
        return cell.value

    def _get_row_values(self, row):
        return [
            self._get_cell_value(row, col) for col in range(self.tmpSheet.max_column)
        ]

    def _get_col_values(self, col):
        return [self._get_cell_value(row, col) for row in range(self.tmpSheet.max_row)]

    @staticmethod
    def _missing_as_nan(values):
        """Empty cells of a numeric column as NaN.

        ``_get_cell_value`` returns ``""`` for an empty cell, which cannot be
        multiplied by a unit and is not a number. In a column whose other cells
        are all numbers, an empty cell is a missing value, for example a star
        without a K magnitude, and becomes NaN. Columns of text, such as the
        names, are returned unchanged.

        Examples
        --------
        >>> XLXSTargetList._missing_as_nan([7.0, "", 6])
        [7.0, nan, 6]
        >>> XLXSTargetList._missing_as_nan(["HD 1", ""])
        ['HD 1', '']
        """
        filled = [v for v in values if v != ""]
        if not filled or not all(
            isinstance(v, int | float) and not isinstance(v, bool) for v in filled
        ):
            return values
        return [float("nan") if v == "" else v for v in values]

    def __parseData__(self, col_range):
        keys = self._get_row_values(2)[col_range[0] : col_range[1] + 1]
        keys[0] = "name"
        obj = {}

        for key, col in zip(
            keys, list(range(col_range[0], col_range[1] + 1)), strict=False
        ):
            str_unit = self._get_cell_value(self.units_row, col)
            if str_unit is not None and len(str(str_unit)) > 0:
                try:
                    dim = u.Unit(stripUnitString(str(str_unit)))
                except ValueError:
                    self.warning("Unrecognised physical units")
                    dim = 1
            else:
                dim = 1

            values = self._missing_as_nan(self._get_col_values(col)[self.data_row0 :])
            obj[key] = values * dim

        return obj

    def planet_keys(self):
        return self.planet.keys()

    def star_keys(self):
        return self.star.keys()

    def planet_data(self):
        planet_list = list(self.planet.values())
        return list(map(list, zip(*planet_list, strict=False)))

    def star_data(self):
        star_list = list(self.star.values())
        return list(map(list, zip(*star_list, strict=False)))

    def read_data(self):
        wb = openpyxl.load_workbook(self.filename, data_only=True)
        self.tmpSheet = wb["Sheet1"]

        self.planet = self.__parseData__(col_range=self.planet_data_columns)
        self.planet["Nobs"] = self._get_col_values(self.number_to_be_observed_column)[
            self.data_row0 :
        ]

        self.star = self.__parseData__(col_range=self.star_data_columns)


class CSVTargetList(BaseTargetList):
    """
    It parses a csv file into a :class:`BaseTargetList` class
    """

    def __init__(self, filename):
        self.filename = filename
        super().__init__()

    def read_data(self):
        self.tmpTab = ascii.read(self.filename, format="csv")

    def star_keys(self):
        s_col = [k for k in self.tmpTab.keys() if "star" in k]
        return [k.split(" ")[1] for k in s_col]

    def star_data(self):
        star_k = [k for k in self.tmpTab.keys() if "star" in k]
        units = []
        for k in star_k:
            if len(k.split(" ")) == 3:
                un = k.split(" ")[2]
                units.append(1 * u.Unit(stripUnitString(un)))
            else:
                units.append(None)
        dat = []
        for i in range(len(self.tmpTab[star_k])):
            val = list(self.tmpTab[star_k][i])

            for n in range(len(val)):
                if units[n] is not None:
                    val[n] = val[n] * units[n]
            dat.append([str(x) if isinstance(x, str) else x for x in val])
        return dat

    def planet_keys(self):
        s_col = [k for k in self.tmpTab.keys() if "planet" in k]
        return [k.split(" ")[1] for k in s_col]

    def planet_data(self):
        planet_k = [k for k in self.tmpTab.keys() if "planet" in k]
        units = []
        for k in planet_k:
            if len(k.split(" ")) == 3:
                un = k.split(" ")[2]
                units.append(1 * u.Unit(stripUnitString(un)))
            else:
                units.append(None)
        dat = []
        for i in range(len(self.tmpTab[planet_k])):
            val = list(self.tmpTab[planet_k][i])

            for n in range(len(val)):
                if units[n] is not None:
                    val[n] = val[n] * units[n]
            dat.append([str(x) if isinstance(x, str) else x for x in val])
        return dat


class CSVTargetListMRS(BaseTargetList):
    """
    It parses a csv file into a :class:`BaseTargetList` class
    """

    def __init__(self, filename):
        self.filename = filename
        super().__init__()

    def read_data(self):
        self.tmpTab = ascii.read(self.filename, format="csv")

    def star_keys(self):
        s_col = [k for k in self.tmpTab.keys() if "star" in k.lower()]
        s_col = [k.split(" ", 1)[1].lower() for k in s_col if "error" not in k.lower()]
        return [
            self.check_keys(k[0 : k.find("[") - 1]) if "[" in k else self.check_keys(k)
            for k in s_col
        ]

    def star_data(self):
        star_k = [
            k
            for k in self.tmpTab.keys()
            if "star" in k.lower() and "error" not in k.lower()
        ]
        units = []
        for k in star_k:
            if "[" in k:
                units.append(
                    1 * u.Unit(self.check_units(k[k.find("[") + 1 : k.find("]")]))
                )
            else:
                units.append(None)
        dat = []
        for i in range(len(self.tmpTab[star_k])):
            val = list(self.tmpTab[star_k][i])
            for n in range(len(val)):
                if isinstance(val[n], str):
                    if (
                        "," in val[n]
                    ):  # for some reason, comma are used instead of dots sometimes
                        val[n] = val[n].replace(",", ".")
                    try:
                        float(val[n])
                    except ValueError:
                        val[n]
                if units[n] is not None:
                    val[n] = val[n] * units[n]
            dat.append([str(x) if isinstance(x, str) else x for x in val])
        return dat

    def planet_keys(self):
        s_col = [k for k in self.tmpTab.keys() if "planet" in k.lower()]
        s_col = [k.split(" ", 1)[1].lower() for k in s_col if "error" not in k.lower()]
        return [
            self.check_keys(k[0 : k.find("[") - 1]) if "[" in k else self.check_keys(k)
            for k in s_col
        ]

    def planet_data(self):
        planet_k = [
            k
            for k in self.tmpTab.keys()
            if "planet" in k.lower() and "error" not in k.lower()
        ]
        units = []
        for k in planet_k:
            if "[" in k:
                units.append(
                    1 * u.Unit(self.check_units(k[k.find("[") + 1 : k.find("]")]))
                )
            else:
                units.append(None)
        dat = []
        for i in range(len(self.tmpTab[planet_k])):
            val = list(self.tmpTab[planet_k][i])
            for n in range(len(val)):
                if isinstance(val[n], str):
                    if (
                        "," in val[n]
                    ):  # for some reason, comma are used instead of dots sometimes
                        val[n] = val[n].replace(",", ".")
                    try:
                        float(val[n])
                    except ValueError:
                        val[n]
                if units[n] is not None:
                    val[n] = val[n] * units[n]
            dat.append([str(x) if isinstance(x, str) else x for x in val])
        return dat

    @staticmethod
    def check_units(unit):
        if unit == "Rs":
            return "R_sun"
        if unit == "Ms":
            return "M_sun"
        if unit == "Re":
            return "R_earth"
        if unit == "Me":
            return "M_earth"
        if unit == "Rj":
            return "R_jupiter"
        if unit == "Mj":
            return "M_jupiter"
        if unit == "days":
            return "day"
        return unit

    @staticmethod
    def check_keys(key):
        if key == "mass":
            return "M"
        if key == "radius":
            return "R"
        if key == "temperature":
            return "Teff"
        if key == "distance":
            return "D"
        if key == "period":
            return "P"
        if key == "molecular weight":
            return "mmw"
        if key == "semi-major axis":
            return "a"
        if key == "impact parameter":
            return "b"
        if key == "heat redistribution factor":
            return "Gamma"
        if key == "transit duration":
            return "T14"
        return key


class QTableTargetList(BaseTargetList):
    """
    It parses an :class:`astropy.table.QTable` into a :class:`BaseTargetList` class
    """

    def __init__(self, table):
        self.input_table = table
        super().__init__()

    def read_data(self):
        self.tmpTab = self.input_table

    def star_keys(self):
        s_col = [k for k in self.tmpTab.keys() if "star" in k]
        return [k.split(" ")[1] for k in s_col]

    def star_data(self):
        star_k = [k for k in self.tmpTab.keys() if "star" in k]
        dat = []
        for i in range(len(self.tmpTab[star_k])):
            val = list(self.tmpTab[star_k][i])
            self._check_quantities(val)
            dat.append([str(x) if isinstance(x, str) else x for x in val])
        return dat

    def planet_keys(self):
        s_col = [k for k in self.tmpTab.keys() if "planet" in k]
        return [k.split(" ")[1] for k in s_col]

    def planet_data(self):
        star_k = [k for k in self.tmpTab.keys() if "planet" in k]
        dat = []
        for i in range(len(self.tmpTab[star_k])):
            val = list(self.tmpTab[star_k][i])
            self._check_quantities(val)
            dat.append([str(x) if isinstance(x, str) else x for x in val])
        return dat

    def _check_quantities(self, val):
        for v in val:
            if not isinstance(v, str) and not hasattr(v, "unit"):
                self.error("Wrong target list format: Quantities are required")
                raise TypeError("Wrong target list format: Quantities are required")
