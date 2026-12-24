# -*- coding: utf-8 -*-
"""
Geometry core for Routine E (Hydraulic Network Fixer).

Pure Python, no QGIS imports, so it can be unit-tested outside QGIS.
Lines are lists of (x, y) tuples in a projected CRS. Distances are in
CRS units (feet for EPSG:3435).

What it does, in order:
  1. (optional) Puts a shared vertex wherever two lines cross, so the
     crossing becomes a junction.
  2. For every line end:
       a. if it lies within `snap_tol` of another line, it is moved onto
          that line (onto an existing vertex when one is within
          `snap_tol`, otherwise onto the closest point, and a matching
          vertex is inserted into the other line);
       b. otherwise, if another line lies straight ahead within the gap
          distance, the end is extended exactly to it (no overshoot) and
          a matching vertex is inserted into that line;
       c. otherwise the end is a free end (outlet, top of a lateral or
          main) and is left exactly where it was drawn.
  3. Splits every line at every vertex into single segments. Because
     junctions are shared vertices with identical coordinates, the
     segments meet exactly.
"""

import math

NODE_EPS = 1e-6  # coordinates closer than this are treated as the same node


# ---------------------------------------------------------------- geometry

def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _closest_on_segment(p, a, b):
    """Closest point to p on segment ab, and its parameter t in [0, 1]."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 == 0.0:
        return a, 0.0
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2
    t = max(0.0, min(1.0, t))
    return (a[0] + t * dx, a[1] + t * dy), t


def _cross(ax, ay, bx, by):
    return ax * by - ay * bx


def _seg_intersection(p1, p2, q1, q2):
    """Single intersection point of segments p1p2 and q1q2 as (point, t, u),
    or None if they don't meet or are parallel/collinear."""
    rx, ry = p2[0] - p1[0], p2[1] - p1[1]
    sx, sy = q2[0] - q1[0], q2[1] - q1[1]
    denom = _cross(rx, ry, sx, sy)
    if abs(denom) < 1e-12 * max(1.0, math.hypot(rx, ry) * math.hypot(sx, sy)):
        return None
    qpx, qpy = q1[0] - p1[0], q1[1] - p1[1]
    t = _cross(qpx, qpy, sx, sy) / denom
    u = _cross(qpx, qpy, rx, ry) / denom
    tol = 1e-9
    if -tol <= t <= 1 + tol and -tol <= u <= 1 + tol:
        t = max(0.0, min(1.0, t))
        u = max(0.0, min(1.0, u))
        return (p1[0] + t * rx, p1[1] + t * ry), t, u
    return None


def _collinear_overlap(p1, p2, q1, q2):
    """True if two segments are collinear and overlap over a positive length."""
    rx, ry = p2[0] - p1[0], p2[1] - p1[1]
    sx, sy = q2[0] - q1[0], q2[1] - q1[1]
    Lr = math.hypot(rx, ry)
    Ls = math.hypot(sx, sy)
    if Lr == 0 or Ls == 0:
        return False
    if abs(_cross(rx, ry, sx, sy)) > 1e-9 * Lr * Ls:
        return False
    # distance of q1 from line p1p2
    if abs(_cross(rx, ry, q1[0] - p1[0], q1[1] - p1[1])) / Lr > NODE_EPS:
        return False
    t0 = ((q1[0] - p1[0]) * rx + (q1[1] - p1[1]) * ry) / (Lr * Lr)
    t1 = ((q2[0] - p1[0]) * rx + (q2[1] - p1[1]) * ry) / (Lr * Lr)
    lo, hi = min(t0, t1), max(t0, t1)
    return min(1.0, hi) - max(0.0, lo) > NODE_EPS / Lr


def _dedupe(pts):
    out = []
    for p in pts:
        if not out or _dist(out[-1], p) > NODE_EPS:
            out.append(p)
    return out


# ------------------------------------------------------------ spatial grid

class _Grid:
    """Uniform grid of line ids, by the bounding box of each segment."""

    def __init__(self, cell):
        self.cell = cell
        self.cells = {}

    def _range(self, xmin, ymin, xmax, ymax):
        c = self.cell
        return (range(int(math.floor(xmin / c)), int(math.floor(xmax / c)) + 1),
                range(int(math.floor(ymin / c)), int(math.floor(ymax / c)) + 1))

    def add_line(self, lid, pts, margin):
        for a, b in zip(pts[:-1], pts[1:]):
            xs, ys = self._range(min(a[0], b[0]) - margin, min(a[1], b[1]) - margin,
                                 max(a[0], b[0]) + margin, max(a[1], b[1]) + margin)
            for i in xs:
                for j in ys:
                    self.cells.setdefault((i, j), set()).add(lid)

    def query(self, xmin, ymin, xmax, ymax):
        found = set()
        xs, ys = self._range(xmin, ymin, xmax, ymax)
        for i in xs:
            for j in ys:
                found |= self.cells.get((i, j), set())
        return found


# ------------------------------------------------------------------ helpers

def _insert_point(pts, seg_index, q, snap_tol):
    """Put node q on segment seg_index of line pts. Uses an existing vertex
    if one lies within snap_tol of q (returns its coordinates), otherwise
    inserts q. Returns the coordinates of the node to use."""
    a, b = pts[seg_index], pts[seg_index + 1]
    da, db = _dist(q, a), _dist(q, b)
    if min(da, db) <= max(snap_tol, NODE_EPS):
        return a if da <= db else b
    pts.insert(seg_index + 1, q)
    return q


def _nearest_on_line(p, pts):
    """(distance, seg_index, point) of the closest point of line pts to p."""
    best = None
    for i in range(len(pts) - 1):
        q, _ = _closest_on_segment(p, pts[i], pts[i + 1])
        d = _dist(p, q)
        if best is None or d < best[0]:
            best = (d, i, q)
    return best


def _nearest_vertex(p, pts):
    best = None
    for i, v in enumerate(pts):
        d = _dist(p, v)
        if best is None or d < best[0]:
            best = (d, i, v)
    return best


# ---------------------------------------------------------------- main API

def fix_network(lines, start_gap=5.0, end_gap=5.0, snap_tol=1.0,
                node_crossings=True, is_canceled=None, progress=None):
    """
    lines: dict {line_key: [(x, y), ...]}  (single-part lines)
    Returns (segments, report)
      segments: list of (line_key, segment_number, (x1, y1), (x2, y2))
      report: dict of counts and a list of the gaps closed
    """
    is_canceled = is_canceled or (lambda: False)
    progress = progress or (lambda pct: None)
    snap_tol = max(0.0, float(snap_tol))
    start_gap = max(0.0, float(start_gap))
    end_gap = max(0.0, float(end_gap))

    report = {
        'input_lines': len(lines), 'skipped_lines': 0, 'crossings_noded': 0,
        'collinear_overlaps': 0, 'ends_snapped': 0, 'ends_extended': 0,
        'free_ends': 0, 'zero_length_dropped': 0, 'segments': 0,
        'gaps_closed': [],  # (line_key, 'start'|'end', gap length)
    }

    # Clean input
    L = {}
    for k, pts in lines.items():
        pts = _dedupe([(float(x), float(y)) for x, y in pts])
        if len(pts) < 2:
            report['skipped_lines'] += 1
            continue
        L[k] = pts
    keys = list(L.keys())
    if not keys:
        return [], report

    # Grid
    xs = [p[0] for pts in L.values() for p in pts]
    ys = [p[1] for pts in L.values() for p in pts]
    extent = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    margin = max(start_gap, end_gap, snap_tol) + NODE_EPS
    cell = max(4 * margin, extent / 256.0, 1e-3)
    grid = _Grid(cell)
    for k in keys:
        grid.add_line(k, L[k], margin)

    def candidates(k, p, r):
        return [c for c in grid.query(p[0] - r, p[1] - r, p[0] + r, p[1] + r) if c != k]

    # ---- 1. node crossings -------------------------------------------
    if node_crossings:
        order = {k: i for i, k in enumerate(keys)}
        pairs = set()
        for k in keys:
            pts = L[k]
            x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
            y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
            for c in grid.query(x0, y0, x1, y1):
                if c != k:
                    pairs.add((k, c) if order[k] < order[c] else (c, k))
        pairs = sorted(pairs, key=lambda pr: (order[pr[0]], order[pr[1]]))
        for n, (ka, kb) in enumerate(pairs):
            if is_canceled():
                return [], report
            A, B = L[ka], L[kb]
            hits = []  # (seg_a, t, seg_b, u, point)
            for i in range(len(A) - 1):
                for j in range(len(B) - 1):
                    if _collinear_overlap(A[i], A[i + 1], B[j], B[j + 1]):
                        report['collinear_overlaps'] += 1
                        continue
                    r = _seg_intersection(A[i], A[i + 1], B[j], B[j + 1])
                    if r:
                        q, t, u = r
                        hits.append((i, t, j, u, q))
            if not hits:
                continue
            # Decide the node coordinates for each hit, preferring existing vertices
            nodes = []
            for i, t, j, u, q in hits:
                va = A[i] if t <= 0.5 else A[i + 1]
                vb = B[j] if u <= 0.5 else B[j + 1]
                if _dist(q, va) <= NODE_EPS and _dist(q, vb) <= NODE_EPS:
                    continue  # already a shared node (lines meet end-to-end or at a vertex)
                if _dist(q, va) <= NODE_EPS:
                    q = va
                elif _dist(q, vb) <= NODE_EPS:
                    q = vb
                if any(_dist(q, h[4]) <= NODE_EPS for h in nodes):
                    continue  # same node found from two adjacent segments
                nodes.append((i, t, j, u, q))
            if not nodes:
                continue
            report['crossings_noded'] += len(nodes)
            # Insert into A and B, back to front so indices stay valid
            for line, si, ti in ((A, 0, 1), (B, 2, 3)):
                for h in sorted(nodes, key=lambda h: (h[si], h[ti]), reverse=True):
                    s, q = h[si], h[4]
                    if _dist(line[s], q) > NODE_EPS and _dist(line[s + 1], q) > NODE_EPS:
                        line.insert(s + 1, q)
            progress(30.0 * (n + 1) / max(1, len(pairs)))
    progress(30.0)

    # ---- 2. line ends -------------------------------------------------
    for n, k in enumerate(keys):
        if is_canceled():
            return [], report
        for which in ('start', 'end'):
            pts = L[k]
            p = pts[0] if which == 'start' else pts[-1]
            gap = start_gap if which == 'start' else end_gap

            # a. touching (within snap tolerance) another line?
            best = None
            for c in candidates(k, p, snap_tol + NODE_EPS):
                r = _nearest_on_line(p, L[c])
                if r and r[0] <= snap_tol + NODE_EPS and (best is None or r[0] < best[0]):
                    best = (r[0], c, r[1], r[2])
            if best is not None:
                d, c, seg, q = best
                v = _nearest_vertex(p, L[c])
                if v[0] <= snap_tol + NODE_EPS:
                    node = v[2]
                else:
                    node = _insert_point(L[c], seg, q, 0.0)
                if _dist(node, p) > NODE_EPS:
                    report['ends_snapped'] += 1
                if which == 'start':
                    pts[0] = node
                else:
                    pts[-1] = node
                continue

            # b. another line straight ahead within the gap distance?
            if gap > 0:
                prev = pts[1] if which == 'start' else pts[-2]
                dx, dy = p[0] - prev[0], p[1] - prev[1]
                seglen = math.hypot(dx, dy)
                ray_end = (p[0] + dx / seglen * gap, p[1] + dy / seglen * gap)
                hit = None
                for c in candidates(k, p, gap + NODE_EPS):
                    C = L[c]
                    for j in range(len(C) - 1):
                        r = _seg_intersection(p, ray_end, C[j], C[j + 1])
                        if r:
                            q, t, u = r
                            dist_ahead = t * gap
                            if dist_ahead > NODE_EPS and (hit is None or dist_ahead < hit[0]):
                                hit = (dist_ahead, c, j, q)
                if hit is not None:
                    dist_ahead, c, j, q = hit
                    node = _insert_point(L[c], j, q, snap_tol)
                    if which == 'start':
                        pts[0] = node
                    else:
                        pts[-1] = node
                    report['ends_extended'] += 1
                    report['gaps_closed'].append((k, which, round(_dist(p, node), 3)))
                    continue

            # c. free end
            report['free_ends'] += 1
        progress(30.0 + 50.0 * (n + 1) / len(keys))

    # ---- 3. explode into segments ---------------------------------------
    segments = []
    for k in keys:
        pts = L[k]
        num = 0
        for a, b in zip(pts[:-1], pts[1:]):
            if _dist(a, b) <= NODE_EPS:
                report['zero_length_dropped'] += 1
                continue
            num += 1
            segments.append((k, num, a, b))
    report['segments'] = len(segments)
    progress(100.0)
    return segments, report
