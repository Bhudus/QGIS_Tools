# -*- coding: utf-8 -*-
"""Land leveling, smoothing and surface drainage calculations.

NumPy only: no QGIS imports, so everything here can be tested on its own.
All lengths, elevations and volumes are in metres. Grids are row 0 = north.
"""
import heapq
import math

import numpy as np

from .canals import spread

_NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


# --------------------------------------------------------------------------
# Drainage
# --------------------------------------------------------------------------
def priority_flood(z, mask, outlets, cell):
    """Route every cell in mask to an outlet over the lowest spill path.

    Returns (filled, parent, order, dist):
      filled  spill elevation; filled - z is the ponding depth
      parent  flat index of the next cell downstream (-1 at outlets)
      order   flat indices, outlets first
      dist    flow path length to the outlet
    Cells that cannot reach an outlet are left at filled = z, parent = -2.
    """
    nr, nc = z.shape
    w = nc + 2
    zp = np.full((nr + 2, w), np.inf)
    zp[1:-1, 1:-1] = np.where(mask, z, np.inf)
    zl = zp.ravel().tolist()
    done = (~np.isfinite(zp)).ravel().tolist()
    out = np.zeros((nr + 2, w), bool)
    out[1:-1, 1:-1] = outlets & mask
    n = len(zl)
    fill = list(zl)
    parent = [-2] * n
    dist = [0.0] * n
    order = []
    steps = [(dr * w + dc, cell * math.hypot(dr, dc)) for dr, dc in _NB]
    heap = []
    for i in np.flatnonzero(out.ravel()).tolist():
        heap.append((zl[i], zl[i], i))
        done[i] = True
        parent[i] = -1
    heapq.heapify(heap)
    push, pop = heapq.heappush, heapq.heappop
    while heap:
        f, _, i = pop(heap)
        order.append(i)
        di = dist[i]
        for s, d in steps:
            j = i + s
            if done[j]:
                continue
            done[j] = True
            zj = zl[j]
            fj = zj if zj > f else f
            fill[j] = fj
            parent[j] = i
            dist[j] = di + d
            push(heap, (fj, zj, j))

    def unpad(a):
        return np.asarray(a).reshape(nr + 2, w)[1:-1, 1:-1]

    def flat(i):
        return np.where(i >= 0, (i // w - 1) * nc + (i % w - 1), i)

    par = flat(unpad(parent).astype(np.int64))
    ordr = np.asarray(order, dtype=np.int64)
    ordr = flat(ordr) if ordr.size else ordr
    filled = np.where(mask, unpad(fill), np.nan)
    return filled, par, ordr, unpad(dist).astype(float)


def min_earthwork_surface(target, mask, parent, order, dist, min_slope,
                          floors=None):
    """Closest surface to `target` on which every flow path falls >= min_slope.

    With flow directions fixed this is a least-squares isotonic regression on
    a tree, solved exactly by pooling adjacent violators. Without floors it
    also leaves the mean elevation unchanged, so cut equals fill.

    floors: optional grid; at outlets the design is not cut below this level
    (for example the ground just outside the field).
    """
    shape = target.shape
    y = (target - min_slope * dist).ravel()
    n = y.size
    val = y.tolist()              # block mean
    wt = [1.0] * n                # block weight
    uf = list(range(n))           # block membership
    heaps = [None] * n            # child blocks, lowest mean first
    par = parent.ravel().tolist()
    fl = None if floors is None else floors.ravel().tolist()
    push, pop = heapq.heappush, heapq.heappop

    def absorb(i, h):
        v, w = val[i], wt[i]
        while h and h[0][0] < v:
            _, c = pop(h)
            v = (v * w + val[c] * wt[c]) / (w + wt[c])
            w += wt[c]
            uf[c] = i
            hc = heaps[c]
            heaps[c] = None
            if hc:
                if len(hc) > len(h):
                    h, hc = hc, h
                for item in hc:
                    push(h, item)
        val[i], wt[i] = v, w
        return h

    for i in order[::-1].tolist():
        h = absorb(i, heaps[i] or [])
        p = par[i]
        if p < 0 and fl is not None and fl[i] == fl[i] and val[i] < fl[i]:
            w = wt[i]
            big = 1e12
            val[i] = (val[i] * w + fl[i] * big) / (w + big)
            wt[i] = w + big
            h = absorb(i, h)
        heaps[i] = h
        if p >= 0:
            if heaps[p] is None:
                heaps[p] = []
            push(heaps[p], (val[i], i))

    out = np.full(n, np.nan)
    # Outlets first, so a cell's block root is always resolved before it.
    res = [0.0] * n
    for i in order.tolist():
        r = i
        while uf[r] != r:
            r = uf[r]
        k = i
        while uf[k] != r and uf[k] != k:
            uf[k], k = r, uf[k]
        res[i] = val[r]
    out[order] = np.asarray(res)[order]
    out = out.reshape(shape) + min_slope * dist
    return np.where(mask, out, np.nan)


def edge_cells(mask):
    """Cells of mask with at least one of 8 neighbours outside it."""
    p = np.pad(mask, 1)
    inner = np.ones_like(mask)
    for dr, dc in _NB:
        inner &= p[1 + dr:p.shape[0] - 1 + dr, 1 + dc:p.shape[1] - 1 + dc]
    return mask & ~inner


def open_edges(z_all, mask):
    """Edge cells from which water can leave the field over natural ground.

    z_all covers the field and, where known, ground outside it (NaN = unknown).
    Returns (outlets, floors, known): floors is the lowest outside neighbour
    at each outlet; known is False when no outside ground was available.
    """
    edge = edge_cells(mask)
    out = np.where(mask, np.nan, z_all)
    p = np.pad(out, 1, constant_values=np.nan)
    low = np.full(mask.shape, np.inf)
    for dr, dc in _NB:
        q = p[1 + dr:p.shape[0] - 1 + dr, 1 + dc:p.shape[1] - 1 + dc]
        low = np.fmin(low, q)
    has = np.isfinite(low)
    known = bool((edge & has).sum() >= 0.5 * edge.sum())
    if not known:
        return edge, np.full(mask.shape, np.nan), False
    outlets = edge & has & (low <= z_all)
    if not outlets.any():
        zz = np.where(edge, z_all, np.inf)
        outlets = np.zeros_like(mask)
        outlets.flat[int(np.argmin(zz))] = True
    return outlets, np.where(outlets & has, low, np.nan), True


def steepest_descent(z, mask, cell):
    """Largest downhill slope (m/m) from each cell to a neighbour in mask."""
    p = np.pad(np.where(mask, z, np.nan), 1, constant_values=np.nan)
    s = np.full(z.shape, -np.inf)
    for dr, dc in _NB:
        q = p[1 + dr:p.shape[0] - 1 + dr, 1 + dc:p.shape[1] - 1 + dc]
        s = np.fmax(s, (z - q) / (cell * math.hypot(dr, dc)))
    return np.where(mask, s, np.nan)


def label(cls, mask):
    """4-connected components of equal cls inside mask. 0 = outside."""
    nr, nc = cls.shape
    w = nc + 2
    c = np.zeros((nr + 2, w), np.int64)
    c[1:-1, 1:-1] = cls
    m = np.zeros((nr + 2, w), bool)
    m[1:-1, 1:-1] = mask
    c = c.ravel().tolist()
    m = m.ravel().tolist()
    lab = [0] * len(c)
    k = 0
    for i in range(len(c)):
        if not m[i] or lab[i]:
            continue
        k += 1
        lab[i] = k
        stack = [i]
        ci = c[i]
        while stack:
            a = stack.pop()
            for b in (a - 1, a + 1, a - w, a + w):
                if m[b] and not lab[b] and c[b] == ci:
                    lab[b] = k
                    stack.append(b)
    return np.asarray(lab).reshape(nr + 2, w)[1:-1, 1:-1], k


def drainage_check(z, mask, outlets, cell, min_slope, pond_depth):
    """Ponding and grade statistics for one surface."""
    filled, parent, order, dist = priority_flood(z, mask, outlets, cell)
    depth = np.where(mask, filled - z, np.nan)
    wet = mask & (np.nan_to_num(depth) > pond_depth)
    lab, n = label(wet.astype(int), wet)
    a = cell * cell
    sd = steepest_descent(z, mask, cell)
    # On a grid, the steepest of 8 directions can understate a slope by 8%
    slow = mask & ~outlets & (sd < min_slope * 0.92 - 1e-9)
    area = mask.sum() * a
    return {
        "depth": depth, "labels": lab, "parent": parent, "order": order,
        "dist": dist, "n_ponds": n,
        "pond_area": wet.sum() * a,
        "pond_volume": float(np.nansum(np.where(wet, depth, 0)) * a),
        "pond_max": float(np.nanmax(depth)) if mask.any() else 0.0,
        "slow_area": slow.sum() * a, "slow": slow, "area": area,
        "slow_pct": 100.0 * slow.sum() / max(mask.sum(), 1),
        "pond_pct": 100.0 * wet.sum() / max(mask.sum(), 1),
        "max_slope": float(np.nanmax(np.where(mask, sd, np.nan))),
        "p95_slope": float(np.nanpercentile(sd[mask], 95)),
        "longest_path": float(dist[mask].max()),
        "unreached": int((mask & (parent == -2)).sum()),
    }


# --------------------------------------------------------------------------
# Surfaces
# --------------------------------------------------------------------------
def _conv(a, k):
    r = len(k) // 2
    for axis in (0, 1):
        a = np.moveaxis(a, axis, 0)
        p = np.pad(a, ((r, r), (0, 0)))
        out = np.zeros_like(a)
        for i, w in enumerate(k):
            out += w * p[i:i + a.shape[0]]
        a = np.moveaxis(out, 0, axis)
    return a


def smooth(z, mask, cell, length):
    """Local linear (plane) smoothing over about `length` metres.

    Unlike a moving average, it leaves a uniform slope unchanged, including
    at the field edge.
    """
    sd = length / 4.0 / cell
    if sd < 0.3:
        return np.where(mask, z, np.nan)
    r = max(1, int(math.ceil(2.5 * sd)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sd) ** 2)
    k /= k.sum()
    m = mask.astype(float)
    ref = float(z[mask].mean())
    zz = np.where(mask, z - ref, 0.0)
    rr, cc = np.indices(z.shape, dtype=float)
    s0 = _conv(m, k)
    sx, sy = _conv(m * cc, k), _conv(m * rr, k)
    sz = _conv(zz, k)
    s0s = np.where(s0 > 1e-12, s0, 1.0)
    mx, my, mz = sx / s0s, sy / s0s, sz / s0s
    cxx = _conv(m * cc * cc, k) / s0s - mx * mx
    cyy = _conv(m * rr * rr, k) / s0s - my * my
    cxy = _conv(m * cc * rr, k) / s0s - mx * my
    cxz = _conv(zz * cc, k) / s0s - mx * mz
    cyz = _conv(zz * rr, k) / s0s - my * mz
    cxx, cyy = cxx + 1e-6, cyy + 1e-6
    det = cxx * cyy - cxy * cxy
    ok = det > 1e-9
    det = np.where(ok, det, 1.0)
    bx = np.where(ok, (cxz * cyy - cyz * cxy) / det, 0.0)
    by = np.where(ok, (cyz * cxx - cxz * cxy) / det, 0.0)
    out = mz + bx * (cc - mx) + by * (rr - my) + ref
    return np.where(mask, out, np.nan)


def fit_plane(z, mask, cell, min_slope=0.0, max_slope=None,
              slope=None, azimuth=None):
    """Plane through the mean elevation. Returns (surface, slope, azimuth).

    azimuth is the downhill direction in degrees clockwise from grid north.
    Give slope and/or azimuth to fix them; otherwise the least-squares values
    are used, with slope held within min_slope..max_slope.
    """
    r, c = np.nonzero(mask)
    x, y = c * cell, -r * cell
    v = z[mask]
    x0, y0, v0 = x.mean(), y.mean(), v.mean()
    A = np.column_stack([x - x0, y - y0])
    gx, gy = np.linalg.lstsq(A, v - v0, rcond=None)[0]
    if azimuth is None:
        az = math.degrees(math.atan2(-gx, -gy)) % 360 if gx or gy else 180.0
        s = math.hypot(gx, gy)
    else:
        az = azimuth % 360
        s = -(gx * math.sin(math.radians(az)) + gy * math.cos(math.radians(az)))
    if slope is not None:
        s = slope
    else:
        s = max(s, min_slope)
        if max_slope is not None:
            s = min(s, max_slope)
    a = math.radians(az)
    rr, cc = np.indices(z.shape)
    d = (cc * cell - x0) * math.sin(a) + (-rr * cell - y0) * math.cos(a)
    return np.where(mask, v0 - s * d, np.nan), s, az


def cut_fill(z, design, mask, cell):
    """(cut volume, fill volume) in cubic metres, both positive."""
    d = np.where(mask, design - z, 0.0)
    a = cell * cell
    return float(-d[d < 0].sum() * a), float(d[d > 0].sum() * a)


def balance_offset(z, design, mask, cell, ratio, extra_fill=0.0):
    """Vertical shift of `design` giving cut = ratio * (fill + extra_fill)."""
    d = (design - z)[mask]
    a = cell * cell

    def f(h):
        e = d + h
        return -e[e < 0].sum() * a - ratio * (e[e > 0].sum() * a + extra_fill)

    span = float(np.abs(d).max()) + ratio * extra_fill / (d.size * a) + 0.01
    lo, hi = -span, span          # f falls as h rises
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if f(m) > 0:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


def smoothing_design(z, mask, outlets, floors, cell, min_slope, length,
                     ratio, extra_fill=0.0, progress=None, swale=0.0, passes=40):
    """Smooth the field, then grade it so that every cell drains.

    swale is the width (m) over which drainage corrections are spread.

    Returns (design, info). The target is lowered in small steps until the
    cut:fill ratio is met; info["ratio_met"] is False if it could not be.
    """
    base = smooth(z, mask, cell, length)
    _, parent, order, dist = priority_flood(base, mask, outlets, cell)
    # Solving once drains low spots through grooves one cell wide. Spreading
    # each correction over the working width, then solving again, turns the
    # grooves into broad swales that machinery can build and cross.
    groove = 0.0
    for i in range(passes if swale > 2 * cell else 0):
        d = min_earthwork_surface(base, mask, parent, order, dist,
                                  min_slope, floors)
        fix = np.where(mask & (parent != -2), d - base, 0.0)
        groove = float(np.abs(fix).max())
        if groove < 0.006:
            break
        base = base + 1.5 * np.nan_to_num(smooth(fix, mask, cell, swale))
        base[~mask] = np.nan
        _, parent, order, dist = priority_flood(base, mask, outlets, cell)
        if progress:
            progress(0.5 * (i + 1) / passes)
    reach = mask & (parent != -2)
    if not reach.any():
        raise ValueError("No cell can reach an outlet.")

    def run(c):
        d = min_earthwork_surface(base - c, mask, parent, order, dist,
                                  min_slope, floors)
        d = np.where(reach, d, np.where(mask, base - c, np.nan))
        cut, fill = cut_fill(z, d, mask, cell)
        return d, cut - ratio * (fill + extra_fill), cut, fill

    span = max(0.05, 2.0 * ratio * extra_fill / (mask.sum() * cell ** 2))
    lo, hi = 0.0, None
    d, f, cut, fill = run(0.0)
    best = (abs(f), d, 0.0, cut, fill)
    steps = 0
    if f < 0:
        c = span
        flo = f
        while steps < 14:
            steps += 1
            if progress:
                progress(0.5 + steps / 28.0)
            d, f, cut, fill = run(c)
            if abs(f) < best[0]:
                best = (abs(f), d, c, cut, fill)
            if abs(f) <= 0.01 * max(cut, 1e-9):
                break
            if f < 0:
                lo, flo = c, f
                if hi is None:
                    c *= 2
                    if c > 2.0:
                        break
                    continue
            else:
                hi, fhi = c, f
            t = flo / (flo - fhi)
            c = lo + (hi - lo) * min(max(t, 0.1), 0.9)
    _, d, c, cut, fill = best
    total = fill + extra_fill
    met = abs(cut - ratio * total) <= 0.05 * max(cut, ratio * total, 1e-9)
    return d, {"lowered": c, "cut": cut, "fill": fill, "ratio_met": met,
               "groove": groove}


def grid_points(px, py, pz, xs, ys, k=12, leave_one_out=False):
    """Local plane fit through the k nearest points, weighted by distance."""
    n = len(px)
    kk = min(k + (1 if leave_one_out else 0), n)
    out = np.empty(len(xs))
    step = max(1, int(4e6 // n))
    for a in range(0, len(xs), step):
        X, Y = xs[a:a + step], ys[a:a + step]
        d2 = (X[:, None] - px) ** 2 + (Y[:, None] - py) ** 2
        if leave_one_out:
            d2[np.arange(len(X)), np.arange(a, a + len(X))] = np.inf
            use = min(k, n - 1)
        else:
            use = kk
        idx = np.argpartition(d2, use - 1, axis=1)[:, :use]
        d = np.sqrt(np.take_along_axis(d2, idx, 1))
        h = d.max(1, keepdims=True) * 1.0001 + 1e-9
        w = (1 - (d / h) ** 3) ** 3 / (d / h + 0.02) ** 2
        dx, dy, zz = px[idx] - X[:, None], py[idx] - Y[:, None], pz[idx]
        W = w.sum(1, keepdims=True)
        mx, my, mz = ((w * q).sum(1, keepdims=True) / W for q in (dx, dy, zz))
        ex, ey, ez = dx - mx, dy - my, zz - mz
        cxx, cyy = (w * ex * ex).sum(1), (w * ey * ey).sum(1)
        cxy = (w * ex * ey).sum(1)
        cxz, cyz = (w * ex * ez).sum(1), (w * ey * ez).sum(1)
        rg = 1e-6 * (cxx + cyy) + 1e-12
        cxx, cyy = cxx + rg, cyy + rg
        det = cxx * cyy - cxy ** 2
        ok = det > 1e-3 * cxx * cyy
        det = np.where(ok, det, 1.0)
        bx = np.where(ok, (cxz * cyy - cyz * cxy) / det, 0.0)
        by = np.where(ok, (cyz * cxx - cxz * cxy) / det, 0.0)
        v = mz[:, 0] - bx * mx[:, 0] - by * my[:, 0]
        lo, hi = zz.min(1), zz.max(1)
        pad = 0.5 * (hi - lo)
        out[a:a + step] = np.clip(v, lo - pad, hi + pad)
    return out


def find_height_jump(px, py, pz):
    """Look for two interleaved groups of points on different height datums.

    Returns None, or (points in the lower group, highest elevation in it,
    estimated offset, spread of the estimate). It only finds jumps larger
    than the relief of the site.
    """
    n = len(pz)
    if n < 20:
        return None
    o = np.sort(pz)
    gaps = np.diff(o)
    i = int(np.argmax(gaps))
    low = pz <= o[i]
    n_low = int(low.sum())
    if min(low.sum(), n - low.sum()) < 5 or gaps[i] < 0.5 * (
            np.percentile(pz[low], 95) - np.percentile(pz[low], 5)
            + np.percentile(pz[~low], 95) - np.percentile(pz[~low], 5)):
        return None
    if n > 4000:                  # a sample is enough, and saves memory
        k = np.random.default_rng(0).choice(n, 4000, replace=False)
        px, py, pz, low = px[k], py[k], pz[k], low[k]
        if low.sum() < 5 or (~low).sum() < 5:
            return None
    X, Y = px[low], py[low]
    U, V, W = px[~low], py[~low], pz[~low]
    d = np.hypot(X[:, None] - U, Y[:, None] - V)
    near = np.sort(d, 1)[:, 2]
    # Typical spacing of the survey, to keep only truly neighbouring points
    dd = np.hypot(U[:, None] - U, V[:, None] - V)
    ok = near <= 1.5 * np.median(np.sort(dd, 1)[:, 3])
    if ok.sum() < 5:
        return None
    q = grid_points(U, V, W, X[ok], Y[ok]) - pz[low][ok]
    off = float(np.median(q))
    sd = 1.4826 * float(np.median(np.abs(q - off)))
    if sd > 0.15 * off:
        return None               # a real cliff varies far more than this
    return n_low, float(o[i]), off, sd


# --------------------------------------------------------------------------
# Paddy plots
# --------------------------------------------------------------------------
def _pairs(lab):
    """Shared edges between different labels: arrays (a, b) with a, b > 0."""
    p = np.concatenate([
        np.column_stack([lab[:, :-1].ravel(), lab[:, 1:].ravel()]),
        np.column_stack([lab[:-1].ravel(), lab[1:].ravel()])])
    return p[(p[:, 0] != p[:, 1]) & (p[:, 0] > 0) & (p[:, 1] > 0)]


def adjacency(lab):
    """{(a, b): number of shared cell edges} with a < b."""
    p = np.sort(_pairs(lab), axis=1)
    if not len(p):
        return {}
    u, n = np.unique(p, axis=0, return_counts=True)
    return {(int(a), int(b)): int(c) for (a, b), c in zip(u, n)}


def merge_small(lab, z, min_cells, height_weight):
    """Join plots below min_cells to a neighbour of similar level."""
    lab = lab.copy()
    n = int(lab.max()) + 1
    size = np.bincount(lab.ravel(), minlength=n).astype(float)
    tot = np.bincount(lab.ravel(), np.where(lab > 0, z, 0).ravel(), n)
    size[0] = 0
    nb = [dict() for _ in range(n)]
    for (a, b), c in adjacency(lab).items():
        nb[a][b] = c
        nb[b][a] = c
    to = np.arange(n)
    heap = [(size[i], i) for i in range(1, n) if 0 < size[i] < min_cells]
    heapq.heapify(heap)
    while heap:
        s, i = heapq.heappop(heap)
        if to[i] != i or s != size[i] or not nb[i]:
            continue
        zi = tot[i] / size[i]
        per = sum(nb[i].values())
        j = min(nb[i], key=lambda q: abs(tot[q] / size[q] - zi) / height_weight
                - nb[i][q] / per)
        to[i] = j
        size[j] += size[i]
        tot[j] += tot[i]
        for q, c in nb[i].items():
            del nb[q][i]
            if q != j:
                nb[j][q] = nb[j].get(q, 0) + c
                nb[q][j] = nb[j][q]
        nb[i] = {}
        if size[j] < min_cells:
            heapq.heappush(heap, (size[j], j))
    for i in range(n):
        r = i
        while to[r] != r:
            r = to[r]
        to[i] = r
    return to[lab]


def _split(lab, cell, limit, max_area):
    """Cut plots larger than limit into compact pieces near max_area."""
    out = np.zeros_like(lab)
    nxt = 1
    for i in np.unique(lab[lab > 0]):
        r, c = np.nonzero(lab == i)
        k = int(math.ceil(len(r) * cell ** 2 / max_area - 0.05))
        if k <= 1 or len(r) * cell ** 2 <= limit:
            out[r, c] = nxt
            nxt += 1
            continue
        P = np.column_stack([r, c]).astype(float)
        cen = P - P.mean(0)
        axis = np.linalg.svd(cen.T @ cen)[0][:, 0]
        o = np.argsort(cen @ axis)
        C = np.array([P[q].mean(0) for q in np.array_split(o, k)])
        for _ in range(25):
            who = np.argmin(((P[:, None] - C) ** 2).sum(2), 1)
            C2 = np.array([P[who == q].mean(0) if (who == q).any() else C[q]
                           for q in range(k)])
            if np.allclose(C, C2):
                break
            C = C2
        out[r, c] = nxt + who
        nxt += k
    return out


def plot_layout(z, mask, cell, interval, max_area, min_area, smooth_len=8.0):
    """Divide a swamp or slope into contour-following paddy plots."""
    zs = smooth(z, mask, cell, smooth_len)
    base = float(zs[mask].min())
    band = np.where(mask, np.floor((zs - base) / interval), -1).astype(int)
    lab, _ = label(band, mask)
    ncell = max(1.0, min_area / cell ** 2)
    zf = np.where(mask, zs, 0.0)
    lab = merge_small(lab, zf, ncell, interval)
    # Splitting can leave fragments, and joining those can make a plot too
    # large again, so repeat until the sizes settle.
    for turn in range(6):
        size = np.bincount(lab.ravel())[1:] * cell ** 2
        if turn and size.max() <= 1.3 * max_area:
            break
        lab = _split(lab, cell, max_area if turn == 0 else 1.3 * max_area,
                     max_area)
        lab, _ = label(lab, mask)
        lab = merge_small(lab, zf, ncell, interval)
        _, inv = np.unique(lab, return_inverse=True)
        lab = inv.reshape(lab.shape) + (0 if (lab == 0).any() else 1)
    return lab


def grow_labels(lab, steps, barrier=None):
    """Spread plot numbers into gaps (such as bunds) between plots."""
    lab = lab.copy()
    for _ in range(steps):
        p = np.pad(lab, 1)
        new = lab.copy()
        for q in (p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]):
            new = np.where((new == 0) & (q > 0), q, new)
        if barrier is not None:
            new[barrier & (lab == 0)] = 0
        lab = new
    return lab


def level_plots(z, lab, cell, ratio, bund_area=0.0, include_bunds=True,
                near_drain=None, step=0.02, gap=2.0,
                barrier=None, drain_bed=None, supply=None, water=0.1):
    """Level each plot at its own balanced elevation.

    bund_area   bund cross-section (m2); its soil comes out of the plots
    near_drain  boolean grid of drain cells; None = only the lowest plot
                is taken to have an outlet
    barrier     canal cells that separate the plots on either side
    drain_bed   grid of drain bed levels; NaN where not known
    supply      grid of irrigation water levels, or None
    water       depth of water to hold, which the supply must reach
    Returns (design grid, list of plot dictionaries).
    """
    ids = [int(i) for i in np.unique(lab) if i > 0]
    grown = grow_labels(lab, max(1, int(math.ceil(gap / cell))), barrier)
    adj = adjacency(grown)
    g = np.pad(grown, 1)
    per = {i: 0.0 for i in ids}
    for q in (g[:-2, 1:-1], g[2:, 1:-1], g[1:-1, :-2], g[1:-1, 2:]):
        m = (grown > 0) & (q != grown)
        u, n = np.unique(grown[m], return_counts=True)
        for a, b in zip(u, n):
            per[int(a)] += b
    shared = {i: 0.0 for i in ids}
    for (a, b), n in adj.items():
        shared[a] += n
        shared[b] += n
    # Counting cell edges overstates a slanting line; pi/4 is the mean factor
    # for random directions, 1 for lines along the grid. Use the middle.
    fac = cell * 0.89
    design = np.full(z.shape, np.nan)
    plots = {}
    for i in ids:
        m = lab == i
        v = z[m]
        length = (per[i] - 0.5 * shared[i]) * fac
        soil = bund_area * length if include_bunds else 0.0
        flat = np.where(m, v.mean(), np.nan)
        lev = v.mean() + balance_offset(z, flat, m, cell, ratio, soil)
        design[m] = lev
        cut, fill = cut_fill(z, design, m, cell)
        plots[i] = {
            "id": i, "area": m.sum() * cell ** 2, "level": lev,
            "range_before": float(v.max() - v.min()),
            "range90_before": float(np.percentile(v, 95) - np.percentile(v, 5)),
            "cut": cut, "fill": fill, "bund_len": length, "bund_vol": soil,
            "max_cut": max(0.0, float(np.percentile(v, 95) - lev)),
            "max_fill": max(0.0, float(lev - np.percentile(v, 5))),
            "step": 0.0, "drains_to": None, "water_from": None}
    for (a, b) in adj:
        s = abs(plots[a]["level"] - plots[b]["level"])
        hi = a if plots[a]["level"] > plots[b]["level"] else b
        plots[hi]["step"] = max(plots[hi]["step"], s)
    # Follow water from the outlets back uphill, plot to plot.
    queue = []
    if near_drain is not None:
        near = near_drain.copy()
        for _ in range(max(1, int(math.ceil(gap / cell)))):
            p = np.pad(near, 1)
            near = (near | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2]
                    | p[1:-1, 2:])
        queue = [int(i) for i in np.unique(grown[near]) if i > 0]
        if drain_bed is not None:
            # The bed must be at least 10 cm below the plot beside it.
            bed = spread(drain_bed, max(1, int(math.ceil(gap / cell))),
                         np.fmin)
            queue = [i for i in queue if not np.nanmin(np.append(
                bed[grown == i], 1e9)) > plots[i]["level"] - 0.1
                or np.isnan(bed[grown == i]).all()]
    if near_drain is None and ids:
        queue = [min(ids, key=lambda i: plots[i]["level"])]
    for i in queue:
        plots[i]["drains_to"] = 0
    nb = {i: [] for i in ids}
    for a, b in adj:
        nb[a].append(b)
        nb[b].append(a)
    while queue:
        q = queue.pop(0)
        for p in nb[q]:
            if (plots[p]["drains_to"] is None
                    and plots[p]["level"] - plots[q]["level"] >= step):
                plots[p]["drains_to"] = q
                queue.append(p)
    # Irrigation runs the other way: from a canal, then down plot to plot.
    if supply is not None:
        top = spread(supply, max(1, int(math.ceil(gap / cell))), np.fmax)
        for i in ids:
            w = top[grown == i]
            if np.isfinite(w).any() and \
                    np.nanmax(w) >= plots[i]["level"] + water:
                plots[i]["water_from"] = 0
                queue.append(i)
        while queue:
            q = queue.pop(0)
            for p in nb[q]:
                if (plots[p]["water_from"] is None
                        and plots[q]["level"] - plots[p]["level"] >= step):
                    plots[p]["water_from"] = q
                    queue.append(p)
    return design, [plots[i] for i in ids]


def bund_section(height, top, side):
    """Cross-section area (m2) of a bund with side slope side:1 (h:v)."""
    return height * (top + side * height)
