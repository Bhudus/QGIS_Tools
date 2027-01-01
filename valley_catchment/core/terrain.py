# -*- coding: utf-8 -*-
"""Catchment from a grid of ground heights. NumPy only, no QGIS."""
import heapq
import math

import numpy as np

D8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


class ValleyError(Exception):
    pass


def flood(z, bad, stop=lambda: False):
    """Fill hollows so that every cell drains to the edge (priority flood).

    Returns the cell each cell drains to (flat index, -1 at the edge) and the cells in the
    order they were reached, lowest first: every cell comes after the one it drains to."""
    rows, cols = z.shape
    n = rows * cols
    zz = np.where(bad, np.inf, z).ravel().tolist()
    done = bytearray(bad.ravel().astype(np.uint8).tobytes())
    to = [-1] * n
    # Start from cells on the border of the grid or next to missing data
    p = np.pad(bad, 1, constant_values=True)
    edge = np.zeros_like(bad)
    for a, b in D8:
        edge |= p[1 + a:rows + 1 + a, 1 + b:cols + 1 + b]
    heap = []
    for i in np.flatnonzero((edge & ~bad).ravel()).tolist():
        heap.append((zz[i], i, i))
        done[i] = 1
    heapq.heapify(heap)
    order, k = [], n
    push, pop = heapq.heappush, heapq.heappop
    while heap:
        h, _, i = pop(heap)
        order.append(i)
        if not len(order) & 0xFFFF and stop():
            return None, None
        r, c = divmod(i, cols)
        for a, b in D8:
            rr, cc = r + a, c + b
            if 0 <= rr < rows and 0 <= cc < cols:
                j = rr * cols + cc
                if not done[j]:
                    done[j] = 1
                    to[j] = i
                    k += 1                              # first come, first served on flats
                    push(heap, (zz[j] if zz[j] > h else h, k, j))
    return np.array(to), np.array(order)


def steepest(z, bad, to, order):
    """Send each cell to its steepest lower neighbour, where it has one and is not in a
    filled hollow; elsewhere keep the way the flood came in."""
    rows, cols = z.shape
    filled = z.ravel().copy()
    f, t = filled.tolist(), to.tolist()
    for i in order.tolist():
        if t[i] >= 0 and f[t[i]] > f[i]:
            f[i] = f[t[i]]
    F = np.array(f).reshape(rows, cols)
    P = np.full((rows + 2, cols + 2), np.inf)
    P[1:-1, 1:-1] = np.where(bad, np.inf, F)
    best = np.zeros((rows, cols))
    out = to.reshape(rows, cols).copy()
    rr, cc = np.mgrid[0:rows, 0:cols]
    for a, b in D8:
        q = P[1 + a:rows + 1 + a, 1 + b:cols + 1 + b]
        with np.errstate(invalid="ignore"):
            s = (F - q) / math.hypot(a, b)
        k = s > best
        best = np.where(k, s, best)
        out = np.where(k, (rr + a) * cols + cc + b, out)
    out[bad] = -1
    out.ravel()[to < 0] = -1
    return out.ravel(), F


def accumulate(to, order, F):
    """Cells draining through each cell, itself included."""
    acc = np.zeros(len(to))
    acc[order] = 1
    a, t = acc.tolist(), to.tolist()
    # High to low on the filled surface; on flats the flood order decides
    rank = np.empty(len(to), int)
    rank[order] = np.arange(len(order))
    seq = order[np.lexsort((-rank[order], -F.ravel()[order]))]
    for i in seq.tolist():
        if t[i] >= 0:
            a[t[i]] += a[i]
    return np.array(a), seq


def snap(acc, shape, cell, rc, reach, least):
    """The nearest stream cell (least cells draining to it) within reach metres, or the cell
    with the most drainage there when there is no stream."""
    rows, cols = shape
    n = int(reach // cell)
    r0, c0 = rc
    best = None
    for r in range(max(0, r0 - n), min(rows, r0 + n + 1)):
        for c in range(max(0, c0 - n), min(cols, c0 + n + 1)):
            d = math.hypot(r - r0, c - c0) * cell
            if d <= reach and acc[r * cols + c] > 0:
                a = acc[r * cols + c]
                key = (0, d, -a) if a >= least else (1, -a, d)
                if best is None or key < best[0]:
                    best = (key, r * cols + c, d, a >= least)
    if best is None:
        raise ValleyError("The outlet is outside the elevation data.")
    return best[1:]


def upstream(to, seq, out):
    inside = np.zeros(len(to), bool)
    inside[out] = True
    m, t = inside.tolist(), to.tolist()
    for i in seq[::-1].tolist():                        # low to high
        if t[i] >= 0 and m[t[i]]:
            m[i] = True
    return np.array(m)


def longest_path(to, seq, out, inside, cols, cell):
    """Cells of the longest flow path, from its top to the outlet, and its length in m."""
    d = [0.0] * len(to)
    t, m = to.tolist(), inside.tolist()
    far, top = 0.0, out
    for i in seq[::-1].tolist():
        if m[i] and i != out:
            j = t[i]
            step = cell * (math.sqrt(2) if abs(i - j) not in (1, cols) else 1.0)
            d[i] = d[j] + step
            if d[i] > far:
                far, top = d[i], i
    path = [top]
    while path[-1] != out:
        path.append(t[path[-1]])
    return path, far, [d[i] for i in path]


def streams(to, acc, inside, least):
    """Stream lines inside the catchment, as lists of cells from top to bottom."""
    on = inside & (acc >= least)
    idx = np.flatnonzero(on)
    ups = np.zeros(len(to), int)
    nxt = to[idx]
    ok = nxt >= 0
    np.add.at(ups, nxt[ok][on[nxt[ok]]], 1)
    lines = []
    for s in idx[(ups[idx] == 0) | (ups[idx] > 1)].tolist():
        line = [s]
        while True:
            j = int(to[line[-1]])
            if j < 0 or not on[j]:
                break
            line.append(j)
            if ups[j] > 1:
                break
        if len(line) > 1:
            lines.append(line)
    return lines


def catchment(z, bad, cell, rc, reach=150.0, stream_ha=25.0, burn=None, stop=lambda: False, step=lambda p: None):
    """All of it. z in metres, rc the row and column of the outlet, burn an optional mask of
    known streams, which are lowered by 20 m to steer the flow."""
    if bad[rc]:
        raise ValleyError("There is no elevation at the outlet.")
    zr = z.astype(float).copy()
    if burn is not None:
        zr[burn] -= 20.0
    to, order = flood(zr, bad, stop)
    if to is None:
        return None
    step(55)
    to, F = steepest(zr, bad, to, order)
    acc, seq = accumulate(to, order, F)
    step(75)
    least = max(2.0, stream_ha * 1e4 / cell ** 2)
    out, moved, on_stream = snap(acc, z.shape, cell, rc, reach, least)
    inside = upstream(to, seq, out)
    rows, cols = z.shape
    M = inside.reshape(rows, cols)
    q = np.pad(bad, 1, constant_values=True)
    near = np.zeros_like(bad)
    for a, b in D8:
        near |= q[1 + a:rows + 1 + a, 1 + b:cols + 1 + b]
    # Cells on the edge drain off it, so the catchment is cut when it reaches the cells beside them
    q = np.pad(near, 1)
    beside = np.zeros_like(bad)
    for a, b in D8:
        beside |= q[1 + a:rows + 1 + a, 1 + b:cols + 1 + b]
    path, length, dist = longest_path(to, seq, out, inside, cols, cell)
    step(90)
    h = z.ravel()
    d = np.array(dist)                                  # distance to the outlet, falling
    hp = np.minimum.accumulate(h[path])                 # heights along the path without bumps
    at = lambda f: float(np.interp(f * length, d[::-1], hp[::-1]))              # noqa: E731
    gy, gx = np.gradient(np.where(bad, np.nan, z.astype(float)), cell)
    slope = np.hypot(gx, gy)[M]
    slope = slope[np.isfinite(slope)]
    drop = max(0.0, float(hp[0] - hp[-1]))
    return {"to": to, "acc": acc, "inside": M, "outlet": out, "moved": moved, "on_stream": on_stream,
            "path": path, "lines": streams(to, acc, inside, least), "cut": bool((M & beside).any()),
            "area_km2": float(M.sum() * cell ** 2 / 1e6), "path_m": float(length), "drop_m": drop,
            "outlet_m": float(h[out]), "top_m": float(h[inside].max()), "mean_m": float(h[inside].mean()),
            "path_slope": drop / length if length else 0.0,
            "slope_10_85": (at(.85) - at(.10)) / (.75 * length) if length else 0.0,
            "mean_slope": float(slope.mean()) if slope.size else 0.0}
