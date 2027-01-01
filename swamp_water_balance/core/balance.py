# -*- coding: utf-8 -*-
"""Daily water balance of a swamp and the hills above it. NumPy, no QGIS. All depths in mm.

The swamp has one store, w: 0 is soil full of water, above 0 is water standing on it, and -fill is soil with
nothing left for plants."""
import csv
import datetime as dt
import math

import numpy as np

from . import rain as rn

MONTHS = rn.MONTHS
# Reference evaporation, mm a month. The total, 1,322 mm, was measured at Njala in 2015 (Blango, Cooke, Moiwo and
# Kangoma, 2022); how it is shared over the months is an assumption. The same as in the Valley Catchment plugin.
ET0 = [115, 120, 140, 130, 118, 98, 85, 80, 95, 110, 113, 118]
EASY = {True: 0.2, False: 0.5}          # share of the soil water rice, and other crops, take up without trouble
OPEN = 1.05                             # evaporation of a wet swamp with no crop, as a share of ETo
ENOUGH = 0.90                           # a crop does well with this share of the water it needs
SOAK = 20                               # days of wetting before rice is planted
GRID = np.r_[0.02, 0.05, np.arange(1, 11) / 10.0]
# name, grows in standing water, [(days, crop factor)] for each stage, source
_S = "FAO Training Manual 3"
CROPS = [("Rice, 90 days in the field", True, [(40, 1.1), (25, 1.2), (25, 1.0)], _S),
         ("Rice, 120 days in the field", True, [(60, 1.1), (30, 1.2), (30, 1.0)], _S),
         ("Sweet potato, 125 days", False, [(15, 0.5), (30, 0.8), (50, 1.15), (30, 0.9)], "FAO 56"),
         ("Groundnut, 130 days", False, [(25, 0.45), (35, 0.75), (45, 1.05), (25, 0.7)], _S),
         ("Green maize, 80 days", False, [(20, 0.4), (25, 0.8), (25, 1.15), (10, 1.0)], _S),
         ("Green beans, 75 days", False, [(15, 0.35), (25, 0.7), (25, 1.1), (10, 0.9)], _S),
         ("Leafy vegetables, 60 days", False, [(20, 0.45), (20, 0.6), (15, 1.0), (5, 0.9)], _S),
         ("Pepper, 120 days", False, [(25, 0.35), (35, 0.7), (40, 1.05), (20, 0.9)], _S),
         ("Tomato or eggplant, 135 days", False, [(30, 0.45), (40, 0.75), (40, 1.15), (25, 0.8)], _S)]
DATES = [(m, d) for m in range(1, 13) for d in (1, 16)]


class WaterError(Exception):
    pass


def date_name(i):
    return "%d %s" % (DATES[i][1], MONTHS[DATES[i][0] - 1])


def runoff(p, cn):
    s = 25400.0 / cn - 254
    return np.where(p > 0.2 * s, (p - 0.2 * s) ** 2 / (p + 0.8 * s), 0.0)


def hills(p, e, cn, soil, k):
    """Water leaving the hills each day: (quick, slow). k, days, can be several values; slow is days x values.

    Storm water runs off by the curve number. The rest meets evaporation and refills the soil, and what is left
    over feeds the ground water, which drains by 1/k a day."""
    k = np.atleast_1d(np.asarray(k, float))
    quick = runoff(p, cn)
    soak = p - quick
    share = 1 - np.exp(-1 / k)
    n, out = len(p), np.zeros((len(p), len(k)))
    w, g = soil, np.zeros(len(k))
    lead = min(n, 3 * 365)
    for i in list(range(lead)) + list(range(n)):        # the first 3 years once, to fill the stores
        d = soak[i] - e[i]
        if d >= 0:
            w += d
            g = g + max(0.0, w - soil)
            w = min(w, soil)
        else:
            w *= math.exp(d / soil)
        q = g * share
        g = g - q
        out[i] = q
    return quick, out


def dryness(w, fill, easy):
    """Share of its full water use that a crop, or the bare swamp, can keep up."""
    return np.clip((fill + w) / ((1 - easy) * fill), 0, 1)


def step(w, p, give, e, target, top, seep, fill, easy):
    """One day. Returns the new store, water used by the crop, hill water taken in, seepage and spill."""
    w = w + p
    take = np.clip(target - w, 0, give)
    w = w + take
    use = np.minimum(e * dryness(w, fill, easy), np.maximum(w + fill, 0))
    w = w - use
    lost = np.minimum(seep, np.maximum(w, 0))
    w = w - lost
    spill = np.maximum(w - top, 0)
    return w - spill, use, take, lost, spill


def swamp(p, e, give, seep, fill, pond):
    """Store at the end of each day with no crop. give (days x cases) and seep (cases)."""
    give = give.reshape(len(p), -1)
    seep = np.broadcast_to(np.asarray(seep, float), give.shape[1])
    w, out = np.zeros(give.shape[1]), np.zeros(give.shape)
    lead = min(len(p), 365)
    for i in list(range(lead)) + list(range(len(p))):
        w = step(w, p[i], give[i], OPEN * e[i], pond, pond, seep, fill, EASY[True])[0]
        out[i] = w
    return out


def crop(c, starts, state, p, e, give, areas, seep, fill, pond):
    """Share of its water that crop c gets: starts x areas. starts: day numbers; give: mm on the whole swamp;
    areas: shares of the swamp, which divide the hill water between them."""
    _, wet, stages, _ = CROPS[c]
    kc = np.concatenate([np.full(n, v) for n, v in stages])
    starts, areas = np.asarray(starts), np.asarray(areas, float)[None, :]
    top = pond if wet else 0.0
    target = pond if wet else -0.1 * fill
    before = SOAK if wet else 0
    begin = np.maximum(starts - before, 0)
    w = np.minimum(np.repeat(state[np.maximum(begin - 1, 0)][:, None], areas.shape[1], 1), top)
    got, need = np.zeros(w.shape), np.zeros((len(starts), 1))
    for j in range(before + len(kc)):
        i = np.minimum(begin + j, len(p) - 1)
        k = kc[j - before] if j >= before else OPEN
        d = k * e[i][:, None]
        w, use, _, _, _ = step(w, p[i][:, None], give[i][:, None] / areas, d, target, top, seep, fill, EASY[wet])
        if j >= before:
            got += use
            need += d
    return got / np.maximum(need, 1e-9)


def season_days(c):
    return sum(n for n, _ in CROPS[c][2])


def starts_of(years, first, n, c, when):
    """Day numbers of planting on date `when` in each year for which the whole season is in the record."""
    out = []
    for y in years:
        i = (dt.date(y, *DATES[when]) - first).days
        if i >= (SOAK if CROPS[c][1] else 0) and i + season_days(c) <= n:
            out.append(i)
    return out


def best_area(ratio):
    """Largest share of the swamp that gets enough water, for each year."""
    ok = ratio >= ENOUGH
    best = np.where(ok, GRID[None, :], 0).max(1)
    for r in np.flatnonzero((best > 0) & (best < 1)):       # between two steps of the grid
        j = int(np.flatnonzero(ok[r])[-1])
        a, b = ratio[r, j], ratio[r, j + 1]
        best[r] = GRID[j] + (GRID[j + 1] - GRID[j]) * (a - ENOUGH) / max(a - b, 1e-9)
    return best


def low(x):
    """Value reached or passed in 4 years of 5."""
    return float(np.percentile(x, 20)) if len(x) else float("nan")


# ---------------------------------------------------------- measured flows

def read_flows(path, site=""):
    """[(date, litres a second)] from a field records file or any CSV with a date and a flow_ls column.

    Flows measured while it rained or in the 2 days after are left out: they are not ground water. Returns the
    list and the number left out."""
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if isinstance(v, str)} for r in csv.DictReader(f)]
    if not rows or "flow_ls" not in rows[0] or "date" not in rows[0]:
        raise WaterError("The file of measured flows needs the columns date and flow_ls.")
    names = {r.get("site", "") for r in rows if r["flow_ls"]}
    if site:
        rows = [r for r in rows if r.get("site", "").lower() == site.lower()]
    elif len(names) > 1:
        raise WaterError("The file has flows from several sites. Type the name of one: %s." % ", ".join(sorted(names)))
    out, left = [], 0
    for r in rows:
        if not r["flow_ls"]:
            continue
        d = rn.parse_date(r["date"], 0)
        try:
            q = float(r["flow_ls"])
        except ValueError:
            continue
        if d is None or q < 0:
            continue
        if r.get("rain_before") in ("raining now", "in the last 2 days"):
            left += 1
            continue
        out.append((d, q))
    if not out:
        raise WaterError("The file has no measured flows that can be used%s." % (" for the site %s" % site if site else ""))
    return out, left


def at_dates(q, first, when):
    """Flow on each date, or the middle value of all years for that time of year when the record does not reach it."""
    days = np.array([(first + dt.timedelta(i)).timetuple().tm_yday for i in range(len(q))])
    out = []
    for d in when:
        i = (d - first).days
        out.append(q[i] if 0 <= i < len(q) else np.median(q[np.abs(days - min(d.timetuple().tm_yday, 365)) <= 2], 0))
    return np.array(out)


def fit_k(p, e, cn, soil, first, flows, km2):
    """Days that make the slow flow match the measured flows best, and the flows it gives."""
    ks = np.unique(np.round(np.geomspace(5, 400, 45)))
    slow = hills(p, e, cn, soil, ks)[1] * km2 * 1000 / 86.4
    m = at_dates(slow, first, [d for d, _ in flows])
    o = np.array([q for _, q in flows])[:, None]
    err = (np.log(np.maximum(m, 0.1) / np.maximum(o, 0.1)) ** 2).mean(0)
    j = int(np.argmin(err))
    return float(ks[j]), m[:, j], float(math.exp(math.sqrt(err[j])))


# ------------------------------------------------------------- everything

def study(p, e, first, km2, ha, cn, soil, k, share, seep, fill, pond, crop2, when2, stop=lambda: False, step_done=lambda f: None):
    """All the results for one swamp. p, e: daily rain and ETo for whole years from `first`. None if stopped."""
    n = len(p)
    d = [first + dt.timedelta(i) for i in range(n)]
    year, month = np.array([x.year for x in d]), np.array([x.month for x in d])
    years = list(range(year[0], year[-1] + 1))
    hill = km2 * 100 - ha
    if hill <= 0:
        raise WaterError("The swamp is as large as its catchment. Check the two areas.")
    quick, slow = hills(p, e, cn, soil, k)
    slow = slow[:, 0]
    flow = (quick + slow) * hill * 10 / 86400 * 1000                     # litres a second
    give = (quick + slow) * hill / ha * share                            # mm on the swamp
    w = swamp(p, e, give, seep, fill, pond)[:, 0]
    step_done(15)
    by = lambda a, f: np.array([[f(a[(year == y) & (month == m)]) for m in range(1, 13)] for y in years])        # noqa: E731
    lps = by(flow, np.mean)
    kind = np.select([w > 5, w > -EASY[True] * fill, w > -0.6 * fill], [0, 1, 2], 3)
    R = {"years": years, "rain": by(p, np.sum).mean(0), "eto": by(e, np.sum).mean(0), "flow": lps.mean(0), "flow_dry": np.percentile(lps, 20, 0),
         "slow": by(slow * hill * 10 / 86.4, np.mean).mean(0), "wet": np.array([[(kind[month == m] == j).mean() for j in range(4)] for m in range(1, 13)]),
         "hill_ha": hill, "yield_mm": float((quick + slow).sum() / len(years)), "rain_year": float(p.sum() / len(years)), "w": w, "flow_day": flow}
    plant, soaked = np.full((len(CROPS), len(DATES)), np.nan), np.zeros((len(CROPS), len(DATES)))
    for c in range(len(CROPS)):
        if stop():
            return None
        st = [starts_of(years, first, n, c, j) for j in range(len(DATES))]
        flat = [i for s in st for i in s]
        r = crop(c, flat, w, p, e, give, [1.0], seep, fill, pond)[:, 0]
        a = 0
        for j, s in enumerate(st):
            if s:
                plant[c, j] = (r[a:a + len(s)] >= ENOUGH).mean()
                soaked[c, j] = np.mean([(w[i:i + season_days(c)] >= 0).mean() for i in s])
            a += len(s)
        step_done(15 + 35.0 * (c + 1) / len(CROPS))
    R["plant"], R["soaked"] = plant, soaked
    R["area"] = []
    for j in range(len(DATES)):
        if stop():
            return None
        s = starts_of(years, first, n, crop2, j)
        b = best_area(crop(crop2, s, w, p, e, give, GRID, seep, fill, pond)) * ha if s else np.zeros(0)
        R["area"].append((low(b), float(np.median(b)) if len(b) else float("nan"), b))
        step_done(50 + 30.0 * (j + 1) / len(DATES))
    # How the answer changes with the values that are least certain
    s, ks, shares = starts_of(years, first, n, crop2, when2), sorted({30.0, 60.0, 120.0, float(k)}), sorted({0.1, 0.25, 0.5, 0.75, float(share)})
    area = lambda g, sp: low(best_area(crop(crop2, s, swamp(p, e, g, sp, fill, pond)[:, 0], p, e, g, GRID, sp, fill, pond)) * ha)      # noqa: E731
    sl, T = hills(p, e, cn, soil, ks)[1], []
    for i in range(len(ks)):
        if stop():
            return None
        T.append([area((quick + sl[:, i]) * hill / ha * f, seep) for f in shares])
        step_done(80 + 15.0 * (i + 1) / len(ks))
    R["sens"] = (ks, shares, T)
    seeps = sorted({0.5, 2.0, 4.0, 8.0, float(seep)})
    R["seep"] = (seeps, [area(give, x) for x in seeps]) if CROPS[crop2][1] else None
    return R
