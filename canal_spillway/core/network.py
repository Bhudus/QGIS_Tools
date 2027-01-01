# -*- coding: utf-8 -*-
"""Which canal serves which land, and where each one empties. NumPy only.

A canal is a dict: xy (n x 2 array, metres, from upstream), lev (levels, m, or None), supply, main."""
import numpy as np


def stations(xy):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]


def dense(xy, step):
    s = stations(xy)
    t = np.linspace(0, s[-1], max(2, int(np.ceil(s[-1] / step)) + 1))
    return np.column_stack([np.interp(t, s, xy[:, i]) for i in (0, 1)])


def slopes(s, lev, window=20.0):
    """Flattest and steepest slope over stretches of about `window` m, and the average."""
    L = s[-1]
    mean = (lev[0] - lev[-1]) / L
    if L <= 1.5 * window:
        return mean, mean, mean
    a = np.linspace(0, L - window, max(2, int(np.ceil(L / window * 2))))
    q = (np.interp(a, s, lev) - np.interp(a + window, s, lev)) / window
    return float(q.min()), float(q.max()), float(mean)


def drops(s, lev, bed, window=20.0):
    """Height, m, to take up in drops if the bed is laid no steeper than `bed`."""
    n = max(1, int(round(s[-1] / window)))
    q = np.interp(np.linspace(0, s[-1], n + 1), s, lev)
    return float(np.maximum(q[:-1] - q[1:] - bed * s[-1] / n, 0).sum())


def share(points, each, canals):
    """Area nearest to each canal. points: k x 2, each: area of one point."""
    out = np.zeros(len(canals))
    if not len(canals) or not len(points):
        return out
    best = np.full(len(points), np.inf)
    who = np.zeros(len(points), int)
    for i, c in enumerate(canals):
        q = dense(c["xy"], 3.0)
        for a in range(0, len(q), 400):
            d = np.sqrt(((points[:, None] - q[None, a:a + 400]) ** 2).sum(2)).min(1)
            hit = d < best
            best[hit], who[hit] = d[hit], i
    np.add.at(out, who, each)
    return out


def parents(canals, tol=3.0):
    """Index of the canal each one is joined to, or None. Drains join at their lower end, supply at the upper."""
    out = []
    for i, c in enumerate(canals):
        end, best = c["xy"][0 if c["supply"] else -1], None
        for j, o in enumerate(canals):
            if i == j or o["supply"] != c["supply"] or (c["main"] and not o["main"]):
                continue
            q = dense(o["xy"], 1.0)
            d = np.hypot(*(q - end).T)
            m = int(np.argmin(d))
            f = m / (len(q) - 1.0)
            side = f < 0.02 if c["supply"] else f > 0.98      # both only meet at the same outlet or source
            if d[m] > tol or (side and not (o["main"] and not c["main"])):
                continue
            key = (not o["main"], d[m])
            if best is None or key < best[0]:
                best = (key, j)
        out.append(None if best is None else best[1])
    for i in range(len(out)):                    # no loops
        seen, j = {i}, out[i]
        while j is not None:
            if j in seen:
                out[i] = None
                break
            seen.add(j)
            j = out[j]
    return out


def gather(own, parent):
    """Own values plus those of every canal joined to it, directly or not."""
    out = np.array(own, float)
    for i, v in enumerate(own):
        j = parent[i]
        while j is not None:
            out[j] += v
            j = parent[j]
    return out
