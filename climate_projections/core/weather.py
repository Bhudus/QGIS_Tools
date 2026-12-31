# -*- coding: utf-8 -*-
"""Daily weather: units, checks, correction against a local record, reference evapotranspiration. No QGIS.

rain mm, tmin and tmax degC, srad MJ/m2, rh % (mean), wind m/s at 10 m, eto mm."""
import csv
import datetime as dt
import math

import numpy as np

from . import rain

COLS = ["tmin", "tmax", "rain", "srad", "rh", "wind"]
TRACE = 0.1                                             # mm; less than this counts as a dry day


class ClimateError(Exception):
    pass


def year_days(y):
    return 366 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 365


class Daily:
    """Arrays by name from one start date, without gaps in the dates."""

    def __init__(self, start, data):
        self.start, self.v = start, {k: np.asarray(a, float) for k, a in data.items()}
        n = len(next(iter(self.v.values())))
        if any(len(a) != n for a in self.v.values()):
            raise ClimateError("The columns do not have the same number of days.")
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


# ----------------------------------------------------- downloaded values

def clean(d, lat):
    """Units and impossible values, in place. Returns how many days were changed, by column."""
    v, n = d.v, {}
    v["rain"] = v["rain"] * 86400.0                     # kg/m2/s -> mm a day
    for k in ("tmin", "tmax"):
        v[k] = v[k] - 273.15
    if "srad" in v:
        v["srad"] = v["srad"] * 0.0864                  # W/m2 -> MJ/m2 a day
    lim = {"rain": (0, 1000), "tmin": (-60, 60), "tmax": (-60, 60), "rh": (1, 100), "wind": (0, 60)}
    top = ra(d.doy, lat)
    for k in list(v):
        a = v[k]
        lo, hi = (0.03 * top, 0.80 * top) if k == "srad" else lim[k]
        bad = np.isfinite(a) & ((a < lo - 1e-9) | (a > hi + 1e-9))
        gap = ~np.isfinite(a)
        if gap.mean() > 0.05:
            raise ClimateError("More than 5%% of the days have no %s." % k)
        a = np.clip(a, lo, hi)
        if gap.any():
            a[gap] = 0.0 if k == "rain" else np.interp(np.flatnonzero(gap), np.flatnonzero(~gap), a[~gap])
        v[k] = a
        n[k] = int((bad | gap).sum())
    v["rain"][v["rain"] < TRACE] = 0.0
    n["swapped"] = order_temps(v)
    return n


def order_temps(v):
    s = v["tmin"] > v["tmax"]
    v["tmin"][s], v["tmax"][s] = v["tmax"][s], v["tmin"][s].copy()
    return int(s.sum())


# ----------------------------------------------------------------- files

def write_csv(d, path):
    keys = [k for k in COLS if k in d.v]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date"] + keys)
        for i in range(len(d)):
            w.writerow([d.date(i).isoformat()] + ["%.1f" % (d.v[k][i] + 0.0) for k in keys])


def read_csv(path):
    """A file written by write_csv."""
    try:
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        a, b = dt.date.fromisoformat(rows[1][0]), dt.date.fromisoformat(rows[-1][0])
        if b.toordinal() - a.toordinal() != len(rows) - 2:
            raise ValueError
        return Daily(a, {k: [float(r[j + 1]) for r in rows[1:]] for j, k in enumerate(rows[0][1:])})
    except (OSError, ValueError, IndexError):
        raise ClimateError("This climate file could not be read. Download it again with tool 1: %s" % path)


def read_local(path, order):
    """A local record: rain, and minimum and maximum temperature if the file has them. {name: {date ordinal: value}}"""
    r = rain.read_csv(path, order)
    out = {"rain": {int(o): v for o, v in zip(r.ord, r.mm) if np.isfinite(v)}}
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    sep = max(",;\t", key=text.split("\n", 1)[0].count)
    rows = [x for x in csv.reader(text.splitlines(), delimiter=sep) if any(c.strip() for c in x)]
    head = [c.strip().lower() for c in rows[0]]
    idate = rain._column(head, ["date", "day", "time"])
    split = [head.index(n) if n in head else None for n in ("year", "month", "day")]
    for k, words in (("tmin", ["tmin", "tmin_c", "min_temp", "minimum temp"]), ("tmax", ["tmax", "tmax_c", "max_temp", "maximum temp"])):
        j = rain._column(head, words)
        if j is None:
            continue
        got = {}
        for x in rows[1:]:
            try:
                d = (dt.date(*(int(float(x[i])) for i in split)) if None not in split else rain.parse_date(x[idate], order))
                t = float(x[j])
            except (ValueError, IndexError):
                continue
            if d is not None and -30 < t < 60:
                got[d.toordinal()] = t
        if got:
            out[k] = got
    return out


# ------------------------------------------------------------ correction

def _cdf(sample, x):
    s = np.sort(sample)
    return np.interp(x, s, (np.arange(len(s)) + 0.5) / len(s))


def _q(sample, p):
    s = np.sort(sample)
    return np.interp(p, (np.arange(len(s)) + 0.5) / len(s), s)


def map_month(obs, past, x, ratio, rng):
    """Quantile delta mapping (Cannon and others, 2015): the values take on the spread of the local record, and
    keep the change the climate model gives at each quantile. For x = past there is no change."""
    if ratio:
        f = lambda a: np.where(a < TRACE, rng.uniform(1e-3, TRACE, len(a)), a)       # noqa: E731
        obs, past, x = f(obs), f(past), f(x)
    p = _cdf(x, x)
    o, h = _q(obs, p), _q(past, p)
    if not ratio:
        return o + x - h
    out = o * np.minimum(np.maximum(x, TRACE) / np.maximum(h, TRACE), 5.0)
    return np.where(out < TRACE, 0.0, out)


def correct(past, runs, local, min_years=10):
    """Corrects a model's past and future runs against the local record over the years both have.
    Returns (past, [runs], columns corrected, (first, last year))."""
    done, span = [], None
    past2, runs2 = past.copy(), [r.copy() for r in runs]
    rng = np.random.default_rng(1)
    for k in ("rain", "tmin", "tmax"):
        if k not in local:
            continue
        o = np.array([local[k].get(int(i), np.nan) for i in past.ord])
        full = [y for y in past.years() if np.isfinite(o[past.year == y]).mean() >= 0.9]
        if len(full) < min_years:
            if k == "rain":
                raise ClimateError("The local record has %d full years in %d–%d; at least %d are needed to correct the "
                                   "climate models. Use a longer record, or leave it out." % (
                                       len(full), past.year[0], past.year[-1], min_years))
            continue
        use = np.isin(past.year, full) & np.isfinite(o)
        for m in range(1, 13):
            a = use & (past.month == m)
            ob, h = o[a], past.v[k][a]
            i = past.month == m
            past2.v[k][i] = map_month(ob, h, past.v[k][i], k == "rain", rng) if len(full) == len(past.years()) else \
                _apply(ob, h, past.v[k][i], k == "rain", rng)
            for r, r2 in zip(runs, runs2):
                ys = r.years()
                parts = np.array_split(ys, max(1, int(round(len(ys) / 30.0))))
                for q in parts:                                             # about 30 years at a time
                    i = (r.month == m) & (r.year >= q[0]) & (r.year <= q[-1])
                    r2.v[k][i] = map_month(ob, h, r.v[k][i], k == "rain", rng)
        done.append(k)
        if k == "rain":
            span = (full[0], full[-1], len(full))
    for d in [past2] + runs2:
        order_temps(d.v)
    return past2, runs2, done, span


def _apply(obs, h, x, ratio, rng):
    """Plain quantile mapping for past years outside the years used."""
    if ratio:
        f = lambda a: np.where(a < TRACE, rng.uniform(1e-3, TRACE, len(a)), a)       # noqa: E731
        obs, h, x = f(obs), f(h), f(x)
    y = _q(obs, _cdf(h, x))
    return np.where(y < TRACE, 0.0, y) if ratio else y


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
