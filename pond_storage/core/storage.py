# -*- coding: utf-8 -*-
"""Water held behind a bund or in a dug pond, and how long it lasts. NumPy, no QGIS. Metres and cubic metres."""
import csv
import heapq
import math

import numpy as np

from . import balance as bl

WATER = 1.05                            # evaporation of open water, as a share of ETo (FAO 56)

MOST = 10.0                             # mm of water that reaches the plots in one day, at most


class StorageError(Exception):
    pass


# ------------------------------------------------------------ behind a bund

def wall(line, shape, cell):
    """Cells touched by the line (col, row positions in cells). No gap that water could pass from side to side."""
    out = np.zeros(shape, bool)
    for (x0, y0), (x1, y1) in zip(line[:-1], line[1:]):
        t = [0.0, 1.0]                                    # every crossing of a cell edge
        for a, b in ((x0, x1), (y0, y1)):
            if a != b:
                k = np.arange(math.floor(min(a, b)) + 1, math.ceil(max(a, b)))
                t += list((k - a) / (b - a))
        t = np.unique(t)
        m = (t[1:] + t[:-1]) / 2
        c, r = np.floor(x0 + m * (x1 - x0)).astype(int), np.floor(y0 + m * (y1 - y0)).astype(int)
        ok = (c >= 0) & (r >= 0) & (c < shape[1]) & (r < shape[0])
        out[r[ok], c[ok]] = True
    return out


def beside(line, w):
    """Cells next to the wall on its left and on its right."""
    R, C = np.nonzero(w)
    near = {(int(r + a), int(c + b)) for r, c in zip(R, C) for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0))}
    near = [q for q in near if 0 <= q[0] < w.shape[0] and 0 <= q[1] < w.shape[1] and not w[q]]
    p = np.array([(c + .5, r + .5) for r, c in near])
    best, side = np.full(len(p), np.inf), np.zeros(len(p))
    a, b = line[:-1], line[1:]
    for (x0, y0), (x1, y1) in zip(a, b):
        L2 = (x1 - x0) ** 2 + (y1 - y0) ** 2
        t = ((p[:, 0] - x0) * (x1 - x0) + (p[:, 1] - y0) * (y1 - y0)) / L2
        k = np.clip(t, 0, 1)
        d = np.hypot(p[:, 0] - x0 - k * (x1 - x0), p[:, 1] - y0 - k * (y1 - y0))
        s = np.where((t > 0) & (t < 1), (x1 - x0) * (p[:, 1] - y0) - (y1 - y0) * (p[:, 0] - x0), 0)   # not past the ends
        hit = d < best
        best[hit], side[hit] = d[hit], np.sign(s[hit])
    return [[q for q, s in zip(near, side) if s == v] for v in (-1, 1)]


def rise(z, w, seed, stop=lambda: False, most=3000000):
    """Lets water rise from the seed cell. Returns {cell: level at which it floods}, the level at which water
    gets away, the cell where it does, and whether that is the edge of the survey."""
    rows, cols = z.shape
    good = np.isfinite(z)
    heap, level, high = [(float(z[seed]), seed)], {seed: float(z[seed])}, {seed: seed}
    done = {}
    while heap:
        v, q = heapq.heappop(heap)
        if q in done:
            continue
        done[q] = v
        if len(done) % 20000 == 0 and stop():
            return None
        if len(done) > most:
            raise StorageError("The pond is very large. Use a coarser surface, or clip it to the valley.")
        for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            n = (q[0] + a, q[1] + b)
            if not (0 <= n[0] < rows and 0 <= n[1] < cols) or not (good[n] or w[n]):
                top = high[q]
                return done, v, top, top == q                       # the survey ends here
            if w[n] or n in done:
                continue
            e = max(v, float(z[n]))
            if e < level.get(n, math.inf):
                level[n] = e
                high[n] = n if z[n] >= v else high[q]
                heapq.heappush(heap, (e, n))
    raise StorageError("The water has no way out. Check that the bund does not close a ring.")


def pool(z, line, stop=lambda: False):
    """The deeper pool of the two sides of the bund."""
    w = wall(line, z.shape, 1)
    if not w.any():
        raise StorageError("The bund lies outside the ground surface.")
    if not np.isfinite(z[w]).any():
        raise StorageError("There is no ground surface under the bund.")
    best = None
    for side in beside(line, w):
        side = [q for q in side if np.isfinite(z[q])]
        if not side:
            continue
        seed = min(side, key=lambda q: z[q])
        r = rise(z, w, seed, stop)
        if r is None:
            return None
        low = min((q for q, v in r[0].items() if v < r[1]), key=lambda q: z[q], default=seed)     # floods before the water gets away
        if z[low] < z[seed]:                              # the deepest ground is not beside the bund: fill from there
            seed = low
            r = rise(z, w, seed, stop)
            if r is None:
                return None
        if best is None or r[1] - z[seed] > best[1] - z[best[4]]:
            best = r + (seed,)
    if best is None or best[1] - z[best[4]] < 0.02:
        raise StorageError("The bund holds no water: it must cross the valley from one side to the other, and the surface must reach well above it.")
    held = {q: v for q, v in best[0].items() if v < best[1]}              # ground past the overflow is not in the pond
    return {"levels": held, "spill": best[1], "spill_cell": best[2], "edge": best[3], "seed": best[4], "bottom": float(z[best[4]]), "wall": w}


def curve(z, levels, at, cell2):
    """Flooded area and volume at each water level."""
    q = np.array(list(levels.keys()))
    e, g = np.array(list(levels.values())), z[q[:, 0], q[:, 1]]
    return (np.array([(e < v).sum() * cell2 for v in at]), np.array([np.maximum(v - g[e < v], 0).sum() * cell2 for v in at]))


def earth(s, ground, top, crest, up, down):
    """Soil in a bund with its top at one level: volume, length, greatest height and base width."""
    h = np.maximum(top - ground, 0)
    a = h * (crest + (up + down) / 2 * h)
    return float((0.5 * (a[1:] + a[:-1]) * np.diff(s)).sum()), float(np.diff(s)[(h[1:] + h[:-1]) > 0].sum()), float(h.max()), float(crest + (up + down) * h.max())


# --------------------------------------------------------------- dug pond

def dug(L, B, D, side, free, n=20):
    """Heights, areas and volumes of a pond with sloping sides; L, B at ground level, full `free` below it."""
    l, b = L - 2 * side * D, B - 2 * side * D
    if l <= 0 or b <= 0:
        raise StorageError("The sides meet before the bottom. Make the pond larger, shallower or steeper: at this depth it needs at least %.1f m each way." % (2 * side * D))
    if free >= D:
        raise StorageError("The water would be below the bottom of the pond.")
    h = np.linspace(0, D - free, n + 1)
    vol = lambda x: l * b * x + side * (l + b) * x ** 2 + 4 * side ** 2 * x ** 3 / 3                # noqa: E731
    return h, (l + 2 * side * h) * (b + 2 * side * h), vol(h), float(vol(D)), l, b


# ------------------------------------------------------------ curve files

HEAD = ["water_depth_m", "level", "area_m2", "volume_m3", "soil_m3", "full"]


def write_curve(path, h, level, area, vol, soil, full):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        for i in range(len(h)):
            w.writerow(["%.3f" % h[i], "" if level is None else "%.3f" % level[i], "%.1f" % area[i], "%.1f" % vol[i],
                        "%.1f" % soil[i], "yes" if abs(h[i] - full) < 1e-6 else ""])


def read_curve(path):
    """(depths, areas, volumes, soil, depth when full)"""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            r = list(csv.DictReader(f))
        h, a, v, s = (np.array([float(x[k]) for x in r]) for k in ("water_depth_m", "area_m2", "volume_m3", "soil_m3"))
        full = [float(x["water_depth_m"]) for x in r if x["full"].strip() == "yes"]
        assert len(h) >= 3 and (np.diff(h) > 0).all() and (np.diff(v) >= 0).all() and v[-1] > 0
    except (OSError, KeyError, ValueError, TypeError, AttributeError, AssertionError):
        raise StorageError("This is not a storage file from tool 1 or 2.")
    return h, a, v, s, full[0] if full else float(h[-1])


# ------------------------------------------------------- through the years

def last(p, e, years, first, curve_, caps, areas, inflow, seep, other, eff, c, when, fill, bund, stop=lambda: False, step_done=lambda f: None):
    """Daily water in the pond for several sizes (caps, m3) and crop areas (ha).

    p, e: daily rain and ETo, mm. inflow: m3 a day. other: m3 a day taken for people or animals. eff: share of the
    water taken that reaches the crop. Returns volumes at the end of each day, and the share of its water that the
    crop gets in each year."""
    import datetime as dt
    h, A, V, _, _ = curve_
    keep = np.r_[True, np.diff(V) > 0]
    A, V = A[keep], V[keep]
    _, wet, stages, _ = bl.CROPS[c]
    kc = np.concatenate([np.full(n, v) for n, v in stages])
    n = len(p)
    day = np.full(n, -99)
    season = np.full(n, -1)
    got_years = []
    for y in years:
        i = (dt.date(y, *bl.DATES[when]) - first).days
        b = i - (bl.SOAK if wet else 0)
        if b >= 0 and i + len(kc) <= n and season[b] < 0:
            day[b:i + len(kc)] = np.arange(b - i, len(kc))
            season[b:i + len(kc)] = len(got_years)
            got_years.append(y)
    caps, areas = np.asarray(caps, float)[:, None], np.asarray(areas, float)[None, :]
    shape = (caps.shape[0], areas.shape[1])
    m2 = np.maximum(areas * 1e4, 1e-6)
    vol, w = np.broadcast_to(caps, shape).copy(), np.full(shape, -0.5 * fill)
    out = np.zeros((n,) + shape)
    got, need = np.zeros((len(got_years),) + shape), np.zeros(len(got_years))
    spill = np.zeros((n, shape[0]))
    full_area = np.interp(caps, V, A)
    lead = min(n, 365)
    for real, i in [(False, i) for i in range(lead)] + [(True, i) for i in range(n)]:
        if i % 500 == 0:
            if stop():
                return None
            step_done(100.0 * i / n)
        a = np.interp(vol, V, A)
        vol = vol + inflow[i] + p[i] / 1000 * full_area                  # rain on the banks runs in too
        vol = np.maximum(vol - a * (WATER * e[i] + seep) / 1000, 0)
        use = np.minimum(vol, other)
        vol = vol - use
        on = season[i] >= 0                                 # crop, or the days of soaking before rice
        k = kc[day[i]] if on and day[i] >= 0 else bl.OPEN
        d = k * e[i]
        give = np.minimum(vol * eff / m2 * 1000, MOST) if on else np.zeros(shape)
        give = np.where(areas > 0, give, 0)
        flood = wet and on
        w, u, take, _, _ = bl.step(w, p[i], give, d, (bund if wet else -0.1 * fill) if on else -1e9, bund if flood else 0.0, seep, fill, bl.EASY[wet])
        vol = np.maximum(vol - take * m2 / 1000 / eff, 0)
        over = np.maximum(vol - caps, 0)                     # what comes in today can be used before it spills
        vol = vol - over
        if real:
            out[i] = vol
            spill[i] = over[:, 0]
            if on and day[i] >= 0:
                got[season[i]] += u
                need[season[i]] += d
    return out, got / np.maximum(need, 1e-9)[:, None, None], got_years, spill


def best_area(ratio, areas):
    """Largest crop area (ha) with enough water in each year: ratio is years x areas."""
    out = []
    for r in ratio:
        ok = np.flatnonzero(r >= bl.ENOUGH)
        if not len(ok):
            out.append(0.0)
            continue
        j = ok[-1]
        if j == len(areas) - 1:
            out.append(float(areas[-1]))
        else:
            out.append(float(areas[j] + (areas[j + 1] - areas[j]) * (r[j] - bl.ENOUGH) / max(r[j] - r[j + 1], 1e-9)))
    return np.array(out)
