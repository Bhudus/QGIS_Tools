# -*- coding: utf-8 -*-
"""Design flows and monthly water yield. Plain Python and NumPy, no QGIS."""
import csv
import math

import numpy as np

from .terrain import ValleyError

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
GROUPS = ["A: deep sand or gravel, water soaks in fast", "B: loam, well drained",
          "C: clay loam, or a gravelly or clay layer below", "D: clay, or water near the surface"]
# Curve numbers for average wetness by soil group A to D. National Engineering Handbook part 630,
# chapter 9, except the swamp, which is an assumption.
COVERS = [("FOREST", "Forest", (30, 55, 70, 77)), ("BUSH", "Bush fallow", (35, 56, 70, 77)),
          ("GRASS", "Grassland, grazing", (49, 69, 79, 84)), ("CROPS", "Upland rice and other crops", (65, 76, 84, 88)),
          ("VILLAGE", "Villages, roads, bare ground", (72, 82, 87, 89)), ("SWAMP", "Swamp, valley bottom", (95, 95, 95, 95))]
SHAPES = ["Steady rain (28% in the wettest hour)", "Average (35% in the wettest hour)",
          "Squall (45% in the wettest hour)"]
SHAPE_N = [0.40, 0.33, 0.25]            # P(t) = P(24) x (t / 24)^n
BOTTOMS = ["Ordinary valley", "Flat, swampy valley (slower, lower peak)"]
PEAK = [484.0, 300.0]                   # peak rate factor
DT = 0.05                               # hours


def curve_number(shares, group):
    """Weighted curve number, average wetness. shares: {cover: %}"""
    t = sum(shares.values())
    if abs(t - 100) > 0.5:
        raise ValleyError("The land cover shares add up to %g%%, not 100%%." % t)
    return sum(shares[k] * cn[group] for k, _, cn in COVERS) / t


def wet(cn):
    return 23 * cn / (10 + 0.13 * cn)


def runoff(p, cn):
    """Runoff depth in mm for rain p in mm (works on arrays)."""
    s = 25400.0 / cn - 254
    p = np.asarray(p, float)
    return np.where(p > 0.2 * s, (p - 0.2 * s) ** 2 / (p + 0.8 * s), 0.0)


def tc_lag(path_m, slope, cn):
    """Time of concentration, hours: NRCS lag equation. slope: mean catchment slope."""
    y = max(slope * 100, 0.5)
    s = 1000.0 / min(max(cn, 50), 95) - 10
    return (path_m / 0.3048) ** 0.8 * (s + 1) ** 0.7 / (1900 * math.sqrt(y)) / 0.6


def tc_kirpich(path_m, slope):
    return 0.0195 * path_m ** 0.77 * max(slope, 0.0005) ** -0.385 / 60


def storm(p24, n):
    """24-hour storm in steps of DT with the wettest part in the middle (mm a step)."""
    k = int(round(24 / DT))
    c = p24 * (np.arange(1, k + 1) / float(k)) ** n
    d = np.diff(np.concatenate([[0.0], c]))             # largest first
    out = np.zeros(k)
    mid = k // 2
    pos = [mid]
    for i in range(1, k):
        pos.append(mid + (i + 1) // 2 if i % 2 else mid - i // 2)
    pos = [q for q in pos if 0 <= q < k]
    out[pos] = d[:len(pos)]
    if len(pos) < k:
        out[[q for q in range(k) if q not in set(pos)]] = d[len(pos):]
    return out


def hydrograph(p24, n, cn, area, tc, prf):
    """Flow in m3/s at steps of DT hours, by the unit hydrograph method."""
    excess = np.diff(np.concatenate([[0.0], runoff(np.cumsum(storm(p24, n)), cn)]))
    tp = DT / 2 + 0.6 * tc
    tb = tp * 2 * 645.33 / prf                          # triangle with the right volume
    fine = 10                                           # average the triangle over each step
    t = (np.arange(int(math.ceil(tb / DT)) * fine) + .5) * DT / fine
    u = np.where(t < tp, t / tp, np.maximum(0, (tb - t) / (tb - tp))).reshape(-1, fine).mean(1)
    u /= u.sum()                                        # share of the runoff in each step
    return np.convolve(excess, u) * area * 1000 / (DT * 3600)


def flows(storms_mm, area, path_m, mean_slope, path_slope, cn2, wet_soil=False, shape=1, bottom=0, to24=1.13):
    """Peak flow for each storm {years: 1-day mm}: a design value and a low and a high one."""
    if not 1 <= cn2 <= 100:
        raise ValleyError("The curve number must be between 1 and 100.")
    cn3 = wet(cn2)
    prf = PEAK[bottom]
    lag2, lag3 = (tc_lag(path_m, mean_slope, c) for c in (cn2, cn3))
    fast = min(lag3, tc_kirpich(path_m, path_slope))
    lag2, lag3, fast = (max(v, 0.1) for v in (lag2, lag3, fast))
    cn, tc = (cn3, lag3) if wet_soil else (cn2, lag2)
    out = []
    for T in sorted(storms_mm):
        p = storms_mm[T] * to24
        q = hydrograph(p, SHAPE_N[shape], cn, area, tc, prf)
        lo = hydrograph(p, SHAPE_N[0], cn2, area, lag2, prf).max()
        hi = hydrograph(p, SHAPE_N[2], cn3, area, fast, prf).max()
        d = float(runoff(p, cn))
        out.append({"years": T, "day_mm": storms_mm[T], "p24": p, "runoff_mm": d, "volume_m3": d * area * 1000,
                    "peak": float(q.max()), "low": float(min(lo, q.max())), "high": float(max(hi, q.max())), "q": q})
    return {"cn2": cn2, "cn3": cn3, "cn": cn, "tc": tc, "tc_fast": fast, "rows": out}


# --------------------------------------------------------- water yield

# Reference evaporation, mm a month. The total, 1,322 mm, was measured at Njala in 2015 (Blango,
# Cooke, Moiwo and Kangoma, 2022); how it is shared over the months is an assumption.
ET0 = [115, 120, 140, 130, 118, 98, 85, 80, 95, 110, 113, 118]


def water_yield(rain, et0=ET0, soil=150.0, hold=0.6):
    """Monthly flow in mm for rows of 12 months of rain, one a year.

    Rain first meets evaporation and refills the soil. The rest is surplus: each month a share
    (1 - hold) of the water in store leaves the valley and the rest is held over."""
    rain = np.asarray(rain, float)
    out = np.zeros_like(rain)
    w, g = soil, 0.0
    for spin in (True, False):
        for y in (range(min(3, len(rain))) if spin else range(len(rain))):
            for m in range(12):
                p, e = rain[y, m], et0[m]
                if p >= e:
                    w += p - e
                    g += max(0.0, w - soil)
                    w = min(w, soil)
                else:
                    w *= math.exp((p - e) / soil)
                q = g * (1 - hold)
                g -= q
                if not spin:
                    out[y, m] = q
    return out


# --------------------------------------------------------------- files

def _rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = list(csv.DictReader(f))
    if not r:
        raise ValleyError("The file is empty: %s" % path)
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in x.items()} for x in r]


def read_storms(path):
    """{return period: 1-day mm} from the design storms file of the rainfall plugin."""
    out = {}
    try:
        for x in _rows(path):
            if int(float(x["days"])) == 1:
                out[int(float(x["return_period_years"]))] = float(x["design_mm"])
    except (KeyError, ValueError):
        raise ValleyError("This is not a design storms file from the Rainfall and Design Storms plugin: %s" % path)
    if not out:
        raise ValleyError("The file has no 1-day storms: %s" % path)
    return out


def read_months(path):
    """Years and their 12 monthly totals from the rainfall plugin's monthly file."""
    ys, v = [], []
    for x in _rows(path):
        try:
            y = int(x["year"])
        except KeyError:
            raise ValleyError("This is not a monthly rainfall file from the Rainfall and Design Storms plugin: %s" % path)
        except ValueError:
            continue                                    # the row of averages
        try:
            row = [float(x[m.lower()]) for m in MONTHS]
        except (KeyError, ValueError):
            continue                                    # a year with a gap
        ys.append(y)
        v.append(row)
    if len(ys) < 3:
        raise ValleyError("The monthly rainfall file needs at least 3 complete years.")
    return ys, np.array(v)
