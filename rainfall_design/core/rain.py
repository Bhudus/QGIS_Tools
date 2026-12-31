# -*- coding: utf-8 -*-
"""Daily rainfall: reading, statistics, design storms, gauge comparison.

Plain Python and NumPy, no QGIS. A record is a Record: a start date and an
array of mm a day without gaps in the dates, NaN where a day is missing.
"""
import csv
import datetime as dt
import math
import re

import numpy as np

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
RETURN_PERIODS = [2, 5, 10, 25, 50, 100]
DURATIONS = [1, 2, 3, 5]
EULER = 0.5772156649015329
FULL_YEAR = 0.95        # share of days a year needs to be used


class RainError(Exception):
    pass


class Record:
    def __init__(self, start, mm):
        self.start = start
        self.mm = np.asarray(mm, float)
        ords = np.arange(len(self.mm)) + start.toordinal()
        d = [dt.date.fromordinal(int(o)) for o in ords]
        self.ord = ords
        self.year = np.array([x.year for x in d], int)
        self.month = np.array([x.month for x in d], int)

    @classmethod
    def from_pairs(cls, pairs):
        """pairs: {date: mm or NaN}"""
        if not pairs:
            raise RainError("The file has no days with a date and a rainfall amount.")
        a, b = min(pairs), max(pairs)
        n = b.toordinal() - a.toordinal() + 1
        if n > 366 * 250:
            raise RainError("The dates run from %s to %s. Check the date format." % (a, b))
        mm = np.full(n, np.nan)
        for d, v in pairs.items():
            mm[d.toordinal() - a.toordinal()] = v
        return cls(a, mm)

    @property
    def end(self):
        return dt.date.fromordinal(int(self.ord[-1]))

    def date(self, i):
        return dt.date.fromordinal(int(self.ord[i]))

    def full_years(self):
        out = []
        for y in range(self.year[0], self.year[-1] + 1):
            days = 366 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 365
            if np.isfinite(self.mm[self.year == y]).sum() >= FULL_YEAR * days:
                out.append(y)
        return out

    def scaled(self, by_month):
        return Record(self.start, self.mm * np.asarray(by_month, float)[self.month - 1])


# ---------------------------------------------------------------- files

ORDERS = ["Year-month-day (2020-08-14)", "Day/month/year (14/08/2020)",
          "Month/day/year (08/14/2020)"]


def parse_date(text, order):
    p = re.findall(r"\d+", text.split("T")[0].split(" ")[0])
    if len(p) == 1 and len(p[0]) == 8:                      # 20200814
        p = [p[0][:4], p[0][4:6], p[0][6:]]
        order = 0
    if len(p) != 3:
        return None
    if len(p[0]) == 4:                                      # year first, always clear
        order = 0
    y, m, d = {0: (0, 1, 2), 1: (2, 1, 0), 2: (2, 0, 1)}[order]
    try:
        year = int(p[y])
        if len(p[y]) <= 2:
            year += 1900 if year > 50 else 2000
        return dt.date(year, int(p[m]), int(p[d]))
    except ValueError:
        return None


def parse_mm(text):
    """mm, NaN for a missing day. Trace counts as 0."""
    t = text.strip().lower()
    if t in ("", "na", "nan", "null", "none", "-", "m", "missing"):
        return math.nan
    if t in ("t", "tr", "trace", "nil"):
        return 0.0
    v = float(t.replace(",", ".") if t.count(",") == 1 and "." not in t else t)
    return v if 0 <= v < 2000 else math.nan                 # -99, -9999 and typing errors


def _column(head, words):
    for w in words:
        for i, h in enumerate(head):
            if w == h or (len(w) > 2 and w in h):
                return i
    return None


def read_csv(path, order=1):
    """Record from a CSV with a date column (or year, month, day) and a rain column."""
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    first = text.split("\n", 1)[0]
    sep = max(",;\t", key=first.count)
    rows = [r for r in csv.reader(text.splitlines(), delimiter=sep) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise RainError("The file is empty: %s" % path)
    head = [c.strip().lower() for c in rows[0]]
    has_head = not any(parse_date(c, order) for c in rows[0])
    iy, im, idd = (head.index(n) if n in head else None for n in ("year", "month", "day"))
    split = None not in (iy, im, idd)
    if has_head:
        ir = _column(head, ["rain_mm", "rain", "rainfall", "precip", "prcp", "mm", "value"])
        idate = _column(head, ["date", "day", "time"])
        body = rows[1:]
    else:
        ir, idate, body = 1, 0, rows
    if ir is None or (idate is None and not split):
        raise RainError("Could not find the columns. The first row should name a date column "
                        "(or year, month and day) and a rain column, such as: date,rain_mm")
    pairs, bad = {}, 0
    for r in body:
        try:
            if split:
                d = dt.date(int(float(r[iy])), int(float(r[im])), int(float(r[idd])))
            else:
                d = parse_date(r[idate], order)
            v = parse_mm(r[ir])
        except (ValueError, IndexError):
            bad += 1
            continue
        if d is None:
            bad += 1
            continue
        if d in pairs and np.isfinite(pairs[d]) and np.isfinite(v) and pairs[d] != v:
            raise RainError("The date %s is in the file twice, with different amounts." % d)
        if d not in pairs or np.isfinite(v):
            pairs[d] = v
    if bad > 0.05 * len(body):
        raise RainError("%d of %d rows could not be read. Check the date format chosen." % (bad, len(body)))
    rec = Record.from_pairs(pairs)
    rec.skipped = bad
    return rec


def write_csv(rec, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "rain_mm"])
        for i, v in enumerate(rec.mm):
            w.writerow([rec.date(i).isoformat(), "%.1f" % v if np.isfinite(v) else ""])


# ----------------------------------------------------------- statistics

def monthly_totals(rec, years):
    """Years x 12 array of mm. A month with some days missing is scaled up from the
    days it has; NaN when more than a fifth are missing."""
    out = np.full((len(years), 12), np.nan)
    for i, y in enumerate(years):
        for m in range(12):
            v = rec.mm[(rec.year == y) & (rec.month == m + 1)]
            ok = np.isfinite(v)
            if len(v) and ok.sum() >= 0.8 * len(v):
                out[i, m] = v[ok].sum() * len(v) / ok.sum()
    return out


def summary(rec, years, wet=1.0):
    M = monthly_totals(rec, years)
    ann = np.array([np.nansum(rec.mm[rec.year == y]) for y in years])
    days = np.array([(rec.mm[rec.year == y] >= wet).sum() for y in years])
    return {"monthly": M, "mean": np.nanmean(M, 0),
            "dry": np.nanpercentile(M, 20, 0), "wet": np.nanpercentile(M, 80, 0),
            "annual": ann, "wet_days": days,
            "annual_mean": float(ann.mean()),
            "annual_dry": {t: float(np.percentile(ann, 100.0 / t)) for t in (5, 10)},
            "annual_wet": {t: float(np.percentile(ann, 100 - 100.0 / t)) for t in (5, 10)}}


def _longest_dry(v, wet):
    best = run = 0
    for x in v:
        run = run + 1 if x < wet else 0
        best = max(best, run)
    return best


def season(rec, years, wet=1.0, start_mm=20.0, spell=10):
    """Start and end of the rains and dry spells, for each year.

    Start: the first day from 1 March on which 3 days bring start_mm or more, with no dry
    spell longer than `spell` days in the 30 days after. End: the last day from 1 October
    after which 20 days bring less than 20 mm. Missing days count as dry."""
    out = []
    mm = np.nan_to_num(rec.mm)
    for y in years:
        i0 = dt.date(y, 1, 1).toordinal() - rec.ord[0]
        if i0 < 0 or i0 + 364 >= len(mm):
            continue
        v = mm[i0:i0 + 365]
        s = e = None
        for d in range(59, 243):                            # 1 March to the end of August
            if v[d] >= wet and v[d:d + 3].sum() >= start_mm and \
                    _longest_dry(v[d + 3:d + 33], wet) <= spell:
                s = d
                break
        for d in range(273, 365):                           # from 1 October
            k = v[d:d + 20].sum() + (mm[i0 + 365:i0 + d + 20].sum() if d + 20 > 365 else 0)
            if k < 20:
                e = d
                break
        if e is None:
            e = 364
        dry = None if s is None else _longest_dry(v[s:e], wet)
        early = None if s is None else _longest_dry(v[s + 3:s + 63], wet)
        out.append({"year": y, "start": s, "end": e, "longest": dry, "early": early})
    return out


def day_text(d):
    """Day of the year (0 = 1 January) as '21 April'."""
    x = dt.date(2001, 1, 1) + dt.timedelta(days=int(round(d)))
    return "%d %s" % (x.day, x.strftime("%B"))


# -------------------------------------------------------- design storms

def annual_max(rec, years, days):
    """Largest total over `days` days in each year; a year with a gap uses the rest of it."""
    out = []
    mm = np.nan_to_num(rec.mm)
    c = np.concatenate([[0.0], np.cumsum(mm)])
    for y in years:
        i = np.flatnonzero(rec.year == y)
        a, b = i[0], i[-1] + 1
        t = c[a + days:b + 1] - c[a:b + 1 - days]
        out.append(t.max())
    return np.array(out)


def l_moments(x):
    x = np.sort(np.asarray(x, float))
    n = len(x)
    j = np.arange(1, n + 1)
    b0 = x.mean()
    b1 = ((j - 1) / (n - 1) * x).mean()
    b2 = ((j - 1) * (j - 2) / ((n - 1) * (n - 2)) * x).mean()
    l1, l2, l3 = b0, 2 * b1 - b0, 6 * b2 - 6 * b1 + b0
    return l1, l2, (l3 / l2 if l2 > 0 else 0.0)


def gumbel(x, T):
    l1, l2, _ = l_moments(x)
    a = l2 / math.log(2)
    return (l1 - EULER * a) - a * np.log(-np.log(1 - 1 / np.asarray(T, float)))


def gev(x, T):
    """GEV by L-moments (Hosking and Wallis, 1997)."""
    l1, l2, t3 = l_moments(x)
    if l2 <= 0:
        return np.full(len(T), l1)
    c = 2 / (3 + t3) - math.log(2) / math.log(3)
    k = 7.8590 * c + 2.9554 * c * c
    if abs(k) < 1e-6:
        return gumbel(x, T)
    g = math.gamma(1 + k)
    a = l2 * k / ((1 - 2 ** -k) * g)
    xi = l1 - a * (1 - g) / k
    return xi + a / k * (1 - (-np.log(1 - 1 / np.asarray(T, float))) ** k)


FITS = {"Gumbel": gumbel, "GEV": gev}


def storms(rec, years, fit="Gumbel", margin=0.0, boot=400):
    """Design storms by duration: fitted mm, 90% range and the value with the margin."""
    if len(years) < 10:
        raise RainError("Design storms need at least 10 full years; this record has %d." % len(years))
    f = FITS[fit]
    rng = np.random.default_rng(1)
    out = []
    for d in DURATIONS:
        x = annual_max(rec, years, d)
        q = f(x, RETURN_PERIODS)
        b = np.array([f(rng.choice(x, len(x)), RETURN_PERIODS) for _ in range(boot)])
        other = FITS["GEV" if fit == "Gumbel" else "Gumbel"](x, RETURN_PERIODS)
        out.append({"days": d, "max": x, "mm": q, "low": np.percentile(b, 5, 0),
                    "high": np.percentile(b, 95, 0), "other": other,
                    "design": q * (1 + margin)})
    # A longer storm never brings less than a shorter one
    for k in ("mm", "design"):
        for i in range(1, len(out)):
            out[i][k] = np.maximum(out[i][k], out[i - 1][k])
    return out


# --------------------------------------------------- gauge comparison

def compare(sat, gauge, wet=1.0):
    """Satellite against gauge over the days both have."""
    a = max(sat.ord[0], gauge.ord[0])
    b = min(sat.ord[-1], gauge.ord[-1])
    if b < a:
        raise RainError("The two records do not overlap: satellite %s to %s, gauge %s to %s."
                        % (sat.start, sat.end, gauge.start, gauge.end))
    s = sat.mm[a - sat.ord[0]:b - sat.ord[0] + 1].copy()
    g = gauge.mm[a - gauge.ord[0]:b - gauge.ord[0] + 1]
    ok = np.isfinite(s) & np.isfinite(g)
    if ok.sum() < 90:
        raise RainError("Only %d days have both a satellite and a gauge amount; at least 90 are needed."
                        % ok.sum())
    month = sat.month[a - sat.ord[0]:b - sat.ord[0] + 1]
    year = sat.year[a - sat.ord[0]:b - sat.ord[0] + 1]
    s[~ok] = np.nan
    g = np.where(ok, g, np.nan)
    ts, tg = np.nansum(s), np.nansum(g)
    if ts <= 0 or tg <= 0:
        raise RainError("One of the records has no rain in the days they share.")
    overall = tg / ts
    # Monthly factors: pulled towards the overall one where there is little rain to go by
    fac, sm, gm, yrs = np.ones(12), np.zeros(12), np.zeros(12), np.zeros(12, int)
    for m in range(12):
        k = ok & (month == m + 1)
        sm[m], gm[m] = np.nansum(s[k]), np.nansum(g[k])
        yrs[m] = len({y for y in np.unique(year[k]) if (k & (year == y)).sum() >= 20})
        w = 200.0                                           # mm of prior weight
        fac[m] = (gm[m] + w * overall) / (sm[m] + w)
    fac = np.clip(fac, 0.4, 2.5)
    # Months with both, for the scatter and the correlation
    pts = []
    for y in np.unique(year):
        for m in range(1, 13):
            k = ok & (year == y) & (month == m)
            if k.sum() >= 25:
                pts.append((np.nansum(s[k]), np.nansum(g[k])))
    pts = np.array(pts) if pts else np.zeros((0, 2))
    r = float(np.corrcoef(pts.T)[0, 1]) if len(pts) > 3 and pts.std(0).min() > 0 else math.nan
    # Heavy rain: the largest day of each shared year, and the top 1 in 100 days
    ms, mg, mc = [], [], []
    sc = s * fac[month - 1]
    for y in np.unique(year):
        k = ok & (year == y)
        if k.sum() >= 330:
            ms.append(np.nanmax(s[k]))
            mg.append(np.nanmax(g[k]))
            mc.append(np.nanmax(sc[k]))
    heavy, after = ((float(np.mean(mg) / np.mean(v)) if len(ms) >= 3 else math.nan) for v in (ms, mc))
    return {"days": int(ok.sum()), "from": dt.date.fromordinal(int(a)), "to": dt.date.fromordinal(int(b)),
            "overall": float(overall), "factor": fac, "sat_month": sm, "gauge_month": gm,
            "years_month": yrs, "points": pts, "r": r, "heavy": heavy, "heavy_after": after, "heavy_years": len(ms),
            "max_sat": np.array(ms), "max_gauge": np.array(mg),
            "p99_sat": float(np.nanpercentile(s, 99)), "p99_gauge": float(np.nanpercentile(g, 99)),
            "wet_sat": float((s[ok] >= wet).mean() * 365), "wet_gauge": float((g[ok] >= wet).mean() * 365)}
