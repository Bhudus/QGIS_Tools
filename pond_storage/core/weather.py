# -*- coding: utf-8 -*-
"""Daily weather: temperature, sun, humidity and wind, and reference evapotranspiration. No QGIS.

rain mm, tmin and tmax degC, srad MJ/m2, rh % (mean), wind m/s at 10 m, eto mm.
The calculations are those of the Climate Projections for Crop Models plugin."""
import csv
import datetime as dt
import math

import numpy as np

from . import rain

COLS = ["tmin", "tmax", "rain", "srad", "rh", "wind"]
TRACE = 0.1                                             # mm; less than this counts as a dry day
LIMITS = {"tmin": (-60, 60), "tmax": (-60, 60), "rh": (1, 100), "wind": (0, 60)}
WORDS = {"tmin": ["tmin", "min_temp", "minimum temp", "min temp"], "tmax": ["tmax", "max_temp", "maximum temp", "max temp"],
         "srad": ["srad", "solar", "radiation"], "rh": ["rh", "humidity"], "wind": ["wind"]}


class WeatherError(Exception):
    pass


def year_days(y):
    return 366 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 365


class Daily:
    """Arrays by name from one start date, without gaps in the dates."""

    def __init__(self, start, data):
        self.start, self.v = start, {k: np.asarray(a, float) for k, a in data.items()}
        n = len(next(iter(self.v.values())))
        if any(len(a) != n for a in self.v.values()):
            raise WeatherError("The columns do not have the same number of days.")
        self.ord = np.arange(n) + start.toordinal()
        d = [dt.date.fromordinal(int(o)) for o in self.ord]
        self.year = np.array([x.year for x in d], int)
        self.month = np.array([x.month for x in d], int)
        self.doy = np.array([x.timetuple().tm_yday for x in d], int)

    def __len__(self):
        return len(self.ord)

    def date(self, i):
        return dt.date.fromordinal(int(self.ord[i]))

    def copy(self):
        return Daily(self.start, {k: a.copy() for k, a in self.v.items()})

    def years(self):
        return list(range(self.year[0], self.year[-1] + 1))

    def record(self):
        return rain.Record(self.start, self.v["rain"])


# --------------------------------------------------------------- the sun

def ra(doy, lat):
    """Radiation at the top of the atmosphere, MJ/m2 a day (FAO 56, equation 21)."""
    f, j = math.radians(lat), 2 * math.pi * np.asarray(doy, float) / 365
    dr, dec = 1 + 0.033 * np.cos(j), 0.409 * np.sin(j - 1.39)
    ws = np.arccos(np.clip(-math.tan(f) * np.tan(dec), -1, 1))
    return 24 * 60 / math.pi * 0.0820 * dr * (ws * math.sin(f) * np.sin(dec) + math.cos(f) * np.cos(dec) * np.sin(ws))


def order_temps(v):
    s = v["tmin"] > v["tmax"]
    v["tmin"][s], v["tmax"][s] = v["tmax"][s], v["tmin"][s].copy()
    return int(s.sum())


# ----------------------------------------------------------------- files

def read_columns(path, order):
    """{column: {date ordinal: value}} for every weather column but rain that the file has."""
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    sep = max(",;\t", key=text.split("\n", 1)[0].count)
    rows = [x for x in csv.reader(text.splitlines(), delimiter=sep) if any(c.strip() for c in x)]
    if len(rows) < 2:
        return {}
    head = [c.strip().lower() for c in rows[0]]
    split = [head.index(n) if n in head else None for n in ("year", "month", "day")]
    idate = rain._column(head, ["date", "day", "time"])
    if idate is None and None in split:
        return {}
    cols = {k: rain._column(head, w) for k, w in WORDS.items()}
    out = {k: {} for k, j in cols.items() if j is not None}
    for x in rows[1:]:
        try:
            d = dt.date(*(int(float(x[i])) for i in split)) if None not in split else rain.parse_date(x[idate], order)
        except (ValueError, IndexError):
            continue
        if d is None:
            continue
        for k in out:
            try:
                t = float(x[cols[k]])
            except (ValueError, IndexError):
                continue
            lo, hi = LIMITS.get(k, (0, 45))
            if lo <= t <= hi:
                out[k][d.toordinal()] = t
    return {k: v for k, v in out.items() if v}


# ------------------------------------------------ evapotranspiration

def es(t):
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def vapour(d):
    """Actual vapour pressure, kPa: from the mean humidity (FAO 56, equation 19), or taking the lowest
    temperature as the dew point (equation 48)."""
    v = d.v
    return v["rh"] / 100 * (es(v["tmin"]) + es(v["tmax"])) / 2 if "rh" in v else es(v["tmin"])


def dewpoint(ea):
    x = np.log(np.maximum(ea, 0.05) / 0.6108)
    return 237.3 * x / (17.27 - x)


def wind2(d):
    """Wind at 2 m from wind at 10 m (equation 47); 2 m/s when it is missing."""
    return d.v["wind"] * 4.87 / math.log(67.8 * 10 - 5.42) if "wind" in d.v else np.full(len(d), 2.0)


def sun(d, lat):
    """Solar radiation; from the temperature range when it is missing (equation 50, 0.17)."""
    if "srad" in d.v:
        return d.v["srad"]
    return 0.17 * np.sqrt(np.maximum(d.v["tmax"] - d.v["tmin"], 0)) * ra(d.doy, lat)


def eto(d, lat, elev):
    """FAO 56 Penman-Monteith reference evapotranspiration, mm a day (equation 6)."""
    v, tm = d.v, (d.v["tmin"] + d.v["tmax"]) / 2
    ea = np.minimum(vapour(d), (es(v["tmin"]) + es(v["tmax"])) / 2)
    rs, top, u = sun(d, lat), ra(d.doy, lat), wind2(d)
    g = 0.665e-3 * 101.3 * ((293 - 0.0065 * elev) / 293) ** 5.26
    dl = 4098 * es(tm) / (tm + 237.3) ** 2
    clear = np.clip(rs / ((0.75 + 2e-5 * elev) * top), 0.3, 1)
    k = lambda t: (t + 273.16) ** 4                                         # noqa: E731
    rnl = 4.903e-9 * (k(v["tmax"]) + k(v["tmin"])) / 2 * (0.34 - 0.14 * np.sqrt(ea)) * (1.35 * clear - 0.35)
    rn = 0.77 * rs - rnl
    vpd = (es(v["tmin"]) + es(v["tmax"])) / 2 - ea
    e = (0.408 * dl * rn + g * 900 / (tm + 273) * u * vpd) / (dl + g * (1 + 0.34 * u))
    return np.maximum(e, 0)
