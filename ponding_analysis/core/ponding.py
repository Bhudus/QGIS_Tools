"""Ponds of a DEM: storage, spill order, filling by a storm and time to drain.

Everything is in feet, square feet, cubic feet and hours. Pure Python + numpy.

1. Every cell drains by D8 steepest descent to a low point (its basin) or to the
   edge of the DEM. Flats drain toward their outlet.
2. Basins are joined in order of the lowest pass between them, which gives the
   ponds: a *top* pond spills out toward the edge of the DEM; inside it, two
   sub-ponds that meet at a pass are the children of the pond over them. The idea
   is the depression hierarchy of Barnes, Callaghan and Wickert (2020, Earth
   Surf. Dynam. 8, 431-445). Sub-ponds shallower than a set depth are merged into
   the one they spill into, so DEM noise does not split a pond.
3. A storm's runoff is put in the ponds and passed on as they fill, spill and
   merge (the approach of Barnes et al. 2021, Earth Surf. Dynam. 9, 105-121).
4. Each pool then falls by soil intake, evaporation and any inlets, dV/dt =
   -(rate x wet area) - Q(h), splitting at the passes on the way down.
"""
import math
from collections import deque

import numpy as np

G = 32.174
SQ_FT_PER_ACRE = 43560.0
CU_FT_PER_CU_YD = 27.0
_D8 = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


# ---------------------------------------------------------------- basins
def rim_cells(valid):
    """Valid cells at the edge of the DEM or beside NoData: where water leaves."""
    v = np.zeros((valid.shape[0] + 2, valid.shape[1] + 2), dtype=bool)
    v[1:-1, 1:-1] = valid
    inner = np.ones(valid.shape, dtype=bool)
    r, c = valid.shape
    for dr, dc in _D8:
        inner &= v[1 + dr:r + 1 + dr, 1 + dc:c + 1 + dc]
    return valid & ~inner


def receivers(z, valid, rim):
    """Steepest-descent receiver of each cell (flat index; -1 for the rim, NoData
    and low points). Flat ground is drained toward the cells that leave it."""
    rows, cols = z.shape
    zp = np.full((rows + 2, cols + 2), np.inf)
    zp[1:-1, 1:-1] = np.where(valid, z, np.inf)
    best = np.zeros(z.shape)
    rec = np.full(z.shape, -1, dtype=np.int64)
    level = np.zeros(z.shape, dtype=bool)               # has a neighbour as high
    base = np.arange(rows * cols, dtype=np.int64).reshape(rows, cols)
    zz = np.where(valid, z, 0.0)
    for dr, dc in _D8:
        zn = zp[1 + dr:rows + 1 + dr, 1 + dc:cols + 1 + dc]
        s = (zz - zn) / (math.sqrt(2.0) if dr and dc else 1.0)
        better = s > best
        best = np.where(better, s, best)
        rec = np.where(better, base + dr * cols + dc, rec)
        level |= zn == zz
    rec[~valid | rim] = -1
    rec = rec.ravel()
    flat = ((rec < 0) & (valid & ~rim & level).ravel())
    if flat.any():
        zf = zz.ravel()
        ok = valid.ravel()
        q = deque()
        for c in np.flatnonzero(flat).tolist():
            i, j = divmod(c, cols)
            for dr, dc in _D8:                           # interior: neighbours exist
                k = (i + dr) * cols + j + dc
                if ok[k] and not flat[k] and zf[k] == zf[c]:
                    rec[c] = k
                    q.append(c)
                    break
        for c in q:
            flat[c] = False
        while q:
            c = q.popleft()
            i, j = divmod(c, cols)
            for dr, dc in _D8:
                ii, jj = i + dr, j + dc
                if 0 <= ii < rows and 0 <= jj < cols:
                    k = ii * cols + jj
                    if flat[k] and zf[k] == zf[c]:
                        flat[k] = False
                        rec[k] = c
                        q.append(k)
        # flat low points: one receiver for the whole flat
        for c in np.flatnonzero(flat).tolist():
            if not flat[c]:
                continue
            flat[c] = False
            q.append(c)
            while q:
                a = q.popleft()
                i, j = divmod(a, cols)
                for dr, dc in _D8:
                    k = (i + dr) * cols + j + dc
                    if flat[k] and zf[k] == zf[c]:
                        flat[k] = False
                        rec[k] = c
                        q.append(k)
    return rec


def basins(rec, valid, rim):
    """(basin of each cell: 0 the edge, 1..n the low points, -1 NoData; n)."""
    parent = np.where(rec >= 0, rec, np.arange(rec.size))
    while True:
        nxt = parent[parent]
        if np.array_equal(nxt, parent):
            break
        parent = nxt
    v, rm = valid.ravel(), rim.ravel()
    pits = np.flatnonzero((rec < 0) & v & ~rm)
    num = np.zeros(rec.size, dtype=np.int64)
    num[pits] = np.arange(1, pits.size + 1)
    lab = num[parent]
    lab[~v] = -1
    return lab, int(pits.size)


def passes(z, lab, n):
    """Lowest pass between each pair of touching basins, lowest first:
    (elevation, cell on one side, cell on the other)."""
    rows, cols = z.shape
    lb = lab.reshape(rows, cols)
    idx = np.arange(z.size, dtype=np.int64).reshape(rows, cols)
    E, A, B = [], [], []
    for sa, sb in (((slice(None), slice(0, -1)), (slice(None), slice(1, None))),
                   ((slice(0, -1), slice(None)), (slice(1, None), slice(None))),
                   ((slice(0, -1), slice(0, -1)), (slice(1, None), slice(1, None))),
                   ((slice(0, -1), slice(1, None)), (slice(1, None), slice(0, -1)))):
        la, l2 = lb[sa], lb[sb]
        m = (la != l2) & (la >= 0) & (l2 >= 0)
        E.append(np.maximum(z[sa][m], z[sb][m]))
        A.append(idx[sa][m])
        B.append(idx[sb][m])
    e, a, b = np.concatenate(E), np.concatenate(A), np.concatenate(B)
    lo, hi = np.minimum(lab[a], lab[b]), np.maximum(lab[a], lab[b])
    key = lo * (n + 1) + hi
    order = np.lexsort((e, key))
    first = np.ones(order.size, dtype=bool)
    first[1:] = key[order][1:] != key[order][:-1]
    pick = order[first]
    pick = pick[np.argsort(e[pick], kind="stable")]
    return e[pick], a[pick], b[pick]


# ----------------------------------------------------------------- ponds
class Node:
    """A pond or sub-pond."""
    __slots__ = ("low", "low_cell", "spill", "out_from", "out_to", "kids", "own", "catch",
                 "cells", "z", "cap", "cells_in", "top")

    def __init__(self, low, low_cell):
        self.low, self.low_cell = low, low_cell
        self.spill = self.out_from = self.out_to = None
        self.kids = ()
        self.own, self.catch = [], []      # basins: whose cells it holds / that drain to it
        self.top = False

    def leaves(self):
        if not self.kids:
            return [self]
        return self.kids[0].leaves() + self.kids[1].leaves()

    @property
    def depth(self):
        return self.spill - self.low


class Terrain:
    """The ponds of a DEM (feet)."""

    def __init__(self, dem, valid, cell, min_sub_depth=0.25):
        self.shape = dem.shape
        self.cell = float(cell)
        self.ca = self.cell ** 2
        self.valid = valid
        self.z2 = np.where(valid, dem, 0.0).astype(float)
        self.z = self.z2.ravel()
        self.rim = rim_cells(valid)
        self.rec = receivers(self.z2, valid, self.rim)
        self.lab, self.n = basins(self.rec, valid, self.rim)
        self.count = np.bincount(self.lab[self.lab >= 0], minlength=self.n + 1)
        self._join(float(min_sub_depth))
        self._volumes()
        self._open()

    # basin -> the leaf (sub-pond) its runoff goes to
    def leaf_of(self, basin):
        r = basin
        while self._into[r] != r:
            r = self._into[r]
        while self._into[basin] != r:
            self._into[basin], basin = r, self._into[basin]
        return self._leaf[r]

    def _join(self, thr):
        n = self.n
        self._into = list(range(n + 1))
        self._leaf = [None] * (n + 1)
        node = [None] * (n + 1)                          # of each set of joined basins
        pit = np.flatnonzero((self.rec < 0) & (self.lab > 0))
        for c in pit.tolist():
            k = int(self.lab[c])
            nd = Node(float(self.z[c]), c)
            nd.own, nd.catch = [k], [k]
            node[k] = self._leaf[k] = nd
        up = list(range(n + 1))

        def find(a):
            while up[a] != a:
                up[a] = up[up[a]]
                a = up[a]
            return a

        self.tops = []                                   # in the order they reach the edge
        for e, a, b in zip(*(v.tolist() for v in passes(self.z2, self.lab, n))):
            ba, bb = int(self.lab[a]), int(self.lab[b])
            ra, rb = find(ba), find(bb)
            if ra == rb:
                continue
            out = find(0)
            if out in (ra, rb):
                if rb != out:
                    ra, rb, a, b = rb, ra, b, a
                nd = node[ra]
                nd.spill, nd.out_from, nd.out_to, nd.top = e, a, b, True
                self.tops.append(nd)
                up[ra] = out
                continue
            A, B = node[ra], node[rb]
            if min(e - A.low, e - B.low) < thr:
                if A.low < B.low:                        # A: the shallower
                    A, B, a, b, ba, bb = B, A, b, a, bb, ba
                into = self.leaf_of(bb)
                B.own += A.own
                into.catch += A.catch
                keep = self._root(bb)
                self._into[self._root(ba)] = keep
                new = B
            else:
                A.spill = B.spill = e
                A.out_from, A.out_to, B.out_from, B.out_to = a, b, b, a
                low = A if A.low <= B.low else B
                new = Node(low.low, low.low_cell)
                new.kids = (A, B)
            up[ra] = rb
            node[rb] = new

    def _root(self, basin):
        while self._into[basin] != basin:
            basin = self._into[basin]
        return basin

    def _volumes(self):
        level = np.full(self.n + 1, -np.inf)

        def every(nd):
            out = [nd]
            for k in nd.kids:
                out += every(k)
            return out

        self.nodes = {id(t): every(t) for t in self.tops}
        for t in self.tops:
            for nd in self.nodes[id(t)]:
                level[nd.own] = t.spill
        lab = np.maximum(self.lab, 0)
        self.fill = np.where(self.lab > 0, np.maximum(self.z, level[lab]), self.z)
        self.wet = (self.lab > 0) & (self.z < level[lab])
        w = np.flatnonzero(self.wet)
        w = w[np.argsort(self.lab[w], kind="stable")]
        start = np.searchsorted(self.lab[w], np.arange(self.n + 2))
        for t in self.tops:
            for nd in reversed(self.nodes[id(t)]):       # children before parents
                parts = [w[start[k]:start[k + 1]] for k in nd.own]
                parts += [k.cells for k in nd.kids]
                nd.cells = np.concatenate(parts) if len(parts) > 1 else parts[0]
            for nd in self.nodes[id(t)]:
                c = nd.cells[self.z[nd.cells] < nd.spill]
                c = c[np.argsort(self.z[c], kind="stable")]
                nd.cells, nd.z = c, self.z[c]
                nd.cap = float((nd.spill - nd.z).sum()) * self.ca
                nd.cells_in = float(self.count[nd.catch].sum()) if nd.catch else 0.0

    def _open(self):
        """Basins that the edge of the DEM cuts: more land may drain to them."""
        r, c = self.shape
        zp = np.full((r + 2, c + 2), -np.inf)
        zp[1:-1, 1:-1] = np.where(self.rim, self.z2, -np.inf)
        m = np.zeros(self.shape, dtype=bool)
        for dr, dc in _D8:
            m |= zp[1 + dr:r + 1 + dr, 1 + dc:c + 1 + dc] > self.z2
        self.cut = np.zeros(self.n + 1, dtype=bool)
        lab = self.lab.reshape(self.shape)
        self.cut[np.unique(lab[m & (lab > 0)])] = True

    def drain_area(self, top):
        """Land (sq ft) that drains straight to a pond, itself included."""
        return sum(k.cells_in for k in top.leaves()) * self.ca

    def is_open(self, top):
        return any(self.cut[k.catch].any() for k in top.leaves())

    # ------------------------------------------------------------- storm
    def fill_depths(self, runoff):
        """For runoff depths (ft, array): the water reaching each top pond, cu ft,
        from its own land and from ponds that spill into it."""
        extra = {}
        total = {}
        for t in reversed(self.tops):                    # upstream ponds first
            w = self.drain_area(t) * runoff + extra.pop(id(t), 0.0)
            total[id(t)] = w
            b = int(self.lab[t.out_to])
            if b > 0:
                k = self._top_of(b)
                extra[id(k)] = extra.get(id(k), 0.0) + np.maximum(w - t.cap, 0.0)
        return total

    def _top_of(self, basin):
        if not hasattr(self, "_tops_by_basin"):
            d = {}
            for t in self.tops:
                for nd in self.nodes[id(t)]:
                    for k in nd.own:
                        d[k] = t
            self._tops_by_basin = d
        return self._tops_by_basin[basin]

    def storm(self, runoff):
        """Fill the ponds with a runoff depth (ft) falling at once.

        Returns {id(top): dict(inflow, overflow, pools [(node, volume)])} and the
        water that left over the edge of the DEM."""
        water = {}
        out = {}
        gone = float(self.count[0]) * self.ca * runoff
        for t in self.tops:
            for lf in t.leaves():
                water[id(lf)] = lf.cells_in * self.ca * runoff
        for t in reversed(self.tops):
            total = sum(water[id(k)] for k in t.leaves())
            over = max(total - t.cap, 0.0)
            pools = []
            self._pool(t, water, pools)
            out[id(t)] = {"inflow": total, "overflow": over, "pools": pools}
            b = int(self.lab[t.out_to])
            if over > 0:
                if b > 0:
                    water[id(self.leaf_of(b))] += over
                else:
                    gone += over
        return out, gone

    def _pool(self, nd, water, pools):
        total = sum(water[id(k)] for k in nd.leaves())
        if not nd.kids:
            if total > 0:
                pools.append((nd, min(total, nd.cap)))
            return
        A, B = nd.kids
        if total >= A.cap + B.cap:                       # both full: one pool over them
            pools.append((nd, min(total, nd.cap)))
            return
        wa = sum(water[id(k)] for k in A.leaves())
        wb = total - wa
        if wb > B.cap:
            A, B, wa, wb = B, A, wb, wa
        if wa > A.cap:                                   # A spills into B
            pools.append((A, A.cap))
            lf = self.leaf_of(int(self.lab[A.out_to]))
            water[id(lf)] += wa - A.cap
            self._pool(B, water, pools)
            return
        self._pool(A, water, pools)
        self._pool(B, water, pools)

    def level_of(self, nd, volume):
        """Water level of a volume (cu ft) in a pond."""
        if volume >= nd.cap:
            return nd.spill
        z = nd.z
        k = np.arange(1, z.size + 1)
        cum = np.cumsum(z)
        at = (k * z - cum) * self.ca                     # volume when the level is at z[k-1]
        i = int(np.searchsorted(at, volume, side="right"))
        i = max(i, 1)
        return min((volume / self.ca + cum[i - 1]) / i, nd.spill)

    # ---------------------------------------------------------- drainage
    def recede(self, pools, rate, inlets=()):
        """Hours each cell stays under water after the ponds are filled.

        rate    loss through the surface in each cell (ft/h, flat array, > 0)
        inlets  [dict(cell, k, cap)]: Q = min(k sqrt(h), cap) in cu ft/h, h the depth
                over the inlet's cell; k None: Q = cap whenever it is under water
        Returns (cells, hours)."""
        C, T = [], []
        for nd, vol in pools:
            if vol > 0:
                self._recede(nd, self.level_of(nd, vol), 0.0, rate, inlets, C, T)
        if not C:
            return np.zeros(0, dtype=np.int64), np.zeros(0)
        return np.concatenate(C), np.concatenate(T)

    def _recede(self, nd, h0, t0, rate, inlets, C, T, steps=120):
        stop = nd.kids[0].spill if nd.kids else nd.low
        mine = [q for q in inlets if nd.low <= self.z[q["cell"]] < h0
                and (nd.cells == q["cell"]).any()]
        k = int(np.searchsorted(nd.z, h0, side="left"))
        cells, z = nd.cells[:k], nd.z[:k]
        t_split = t0
        if h0 > stop and k:
            u = np.linspace(1.0, 0.0, steps + 1)
            h = stop + (h0 - stop) * u ** 2              # finer toward the bottom
            mid = 0.5 * (h[1:] + h[:-1])
            m = np.maximum(np.searchsorted(z, mid, side="left"), 1)
            loss = np.cumsum(rate[cells])[m - 1] * self.ca
            for q in mine:
                d = np.maximum(mid - self.z[q["cell"]], 0.0)
                if q["k"] is None:
                    loss = loss + np.where(d > 0, q["cap"], 0.0)
                else:
                    f = q["k"] * np.sqrt(d)
                    loss = loss + (np.minimum(f, q["cap"]) if q["cap"] else f)
            t = t0 + np.concatenate([[0.0], np.cumsum((h[:-1] - h[1:]) * m * self.ca / loss)])
            t_split = float(t[-1])
            above = z >= stop
            C.append(cells[above])
            T.append(np.interp(z[above], h[::-1], t[::-1]))
        if nd.kids:
            if nd.own:                                   # shallow side pockets: soil only
                own = np.isin(self.lab[cells], nd.own) & (z < stop)
                C.append(cells[own])
                T.append(t_split + (stop - z[own]) / rate[cells[own]])
            for kid in nd.kids:
                self._recede(kid, kid.spill, t_split, rate, inlets, C, T, steps)

    # ------------------------------------------------------------ curves
    def curve(self, nd, levels=21):
        """Stage-area-storage of a pond: (level ft, depth ft, area sq ft, volume cu ft)."""
        h = np.linspace(nd.low, nd.spill, levels)
        k = np.searchsorted(nd.z, h, side="left")
        cum = np.concatenate([[0.0], np.cumsum(nd.z)])
        return h, h - nd.low, k * self.ca, np.maximum(k * h - cum[k], 0.0) * self.ca

    def names(self, top, name):
        """[(name, node)]: the pond as '3', its sub-ponds '3.1', '3.2', '3.2.1' ..."""
        out = [(name, top)]
        for i, k in enumerate(sorted(top.kids, key=lambda q: -q.cap), 1):
            out += self.names(k, "{}.{}".format(name, i))
        return out

    # ------------------------------------------------------------- spill
    def spill_path(self, top, reported):
        """Overflow of a pond: (cells from its outlet down, the pond it reaches or None).

        Small ponds not in `reported` (a set of id(top)) are crossed to their own
        outlet; the path ends at a reported pond or at the edge of the DEM."""
        path = [top.out_from]
        c = top.out_to
        for _ in range(len(self.tops) + 1):
            while True:
                path.append(c)
                b = int(self.lab[c])
                if b > 0 and self.wet[c]:
                    t = self._top_of(b)
                    if id(t) in reported:
                        return path, t
                if self.rec[c] < 0:
                    break
                c = int(self.rec[c])
            if self.lab[c] <= 0:
                return path, None
            t = self._top_of(int(self.lab[c]))
            path.append(t.out_from)
            c = t.out_to
        return path, None


# --------------------------------------------------------------- storm depth
def cn_runoff(rain, cn):
    """Runoff (in) of a rain (in) by the NRCS curve number method (Ia = 0.2 S)."""
    s = 1000.0 / cn - 10.0
    rain = np.asarray(rain, float)
    return np.where(rain > 0.2 * s, (rain - 0.2 * s) ** 2 / np.maximum(rain + 0.8 * s, 1e-12),
                    0.0)


def rain_to_fill(terrain, tops, cn, rain_max=20.0, step=0.02):
    """Rain (in) that fills each pond, with the overflow of ponds above it counted;
    None when it takes more than rain_max."""
    rain = np.arange(0.0, rain_max + step / 2, step)
    total = terrain.fill_depths(cn_runoff(rain, cn) / 12.0)
    out = {}
    for t in tops:
        w = total[id(t)]
        i = int(np.searchsorted(w, t.cap, side="left"))  # w only rises with the rain
        if i >= rain.size:
            out[id(t)] = None
        elif i == 0:
            out[id(t)] = 0.0
        else:
            f = (t.cap - w[i - 1]) / (w[i] - w[i - 1])
            out[id(t)] = float(rain[i - 1] + f * step)
    return out


def pipe_capacity(d_in, slope):
    """Full-pipe Manning flow (cfs), corrugated tubing (Routine K's roughness)."""
    n = 0.015 if d_in <= 8 else (0.017 if d_in <= 12 else 0.020)
    d = d_in / 12.0
    return (1.49 / n) * (math.pi * d * d / 4.0) * (d / 4.0) ** (2.0 / 3.0) * math.sqrt(slope)


def orifice_k(d_in, cd=0.6):
    """k of Q = k sqrt(h), cu ft per hour, h in ft."""
    return cd * math.pi * (d_in / 12.0) ** 2 / 4.0 * math.sqrt(2.0 * G) * 3600.0
