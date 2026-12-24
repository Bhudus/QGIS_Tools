# -*- coding: utf-8 -*-
"""
Network walk for Routine F (Network Flow-Path Generator).

Pure Python, no QGIS imports, so it can be unit-tested outside QGIS.

Input: segments as {key: (start_xy, end_xy)}, in layer order.
Line ends closer than `tol` are treated as the same node (clustered on a
grid, so two points a hair apart are never split by a rounding boundary).

From the outlet, the walk goes upstream. Every segment reached gets:
  - to:         key of the segment it drains into ('Out' for the outlet)
  - downstream: True if the segment's drawn end is its downstream end
                (so it is already drawn in the flow direction)
Segments that can't be reached are listed as unconnected. Where the
network closes a loop, the loop is cut where the walk reaches it first and
the place is reported.
"""

import math


class FlowNetworkError(Exception):
    pass


def _cluster_nodes(points, tol):
    """points: list of (x, y). Returns a list of node ids, one per point;
    points within tol of each other (directly or through a chain) share an id."""
    n = len(points)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cell = max(tol, 1e-9)
    grid = {}
    for i, (x, y) in enumerate(points):
        cx, cy = int(math.floor(x / cell)), int(math.floor(y / cell))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((cx + dx, cy + dy), ()):
                    if math.hypot(points[j][0] - x, points[j][1] - y) <= tol:
                        ri, rj = find(i), find(j)
                        if ri != rj:
                            parent[max(ri, rj)] = min(ri, rj)
        grid.setdefault((cx, cy), []).append(i)
    return [find(i) for i in range(n)]


def build_flow_network(segments, outlet_key=None, outlet_point=None, tol=0.01,
                       is_canceled=None):
    """
    segments:     dict {key: ((x1, y1), (x2, y2))}, in layer order
    outlet_key:   key of the outlet segment (from the map selection), or None
    outlet_point: (x, y) of the outlet, or None. If given, the outlet is the
                  segment with an end nearest this point, and that end is the outlet.
    Returns dict with:
      to:           {key: downstream key or 'Out'}
      downstream:   {key: True if drawn start->end follows the flow}
      unconnected:  [keys not reached from the outlet]
      loops:        [(key_reached, key_already_in_network, (x, y) of the node)]
      degenerate:   [keys whose two ends are the same node]
      outlet:       key of the outlet segment
    """
    is_canceled = is_canceled or (lambda: False)
    keys = list(segments.keys())
    if not keys:
        raise FlowNetworkError('The layer has no segments.')

    pts = []
    for k in keys:
        a, b = segments[k]
        pts.append((float(a[0]), float(a[1])))
        pts.append((float(b[0]), float(b[1])))
    node_of = _cluster_nodes(pts, tol)
    start = {k: node_of[2 * i] for i, k in enumerate(keys)}
    end = {k: node_of[2 * i + 1] for i, k in enumerate(keys)}
    node_xy = {}
    for i, nid in enumerate(node_of):
        node_xy.setdefault(nid, pts[i])

    # node -> segments ending there first, then segments starting there, in layer order
    at_end, at_start = {}, {}
    degenerate = []
    for k in keys:
        if start[k] == end[k]:
            degenerate.append(k)
            continue
        at_end.setdefault(end[k], []).append(k)
        at_start.setdefault(start[k], []).append(k)

    def touching(node):
        return at_end.get(node, []) + at_start.get(node, [])

    # ---- outlet and its outlet (downstream) end
    if outlet_point is not None:
        best = None
        for i, k in enumerate(keys):
            if k in degenerate:
                continue
            for which, p in (('start', pts[2 * i]), ('end', pts[2 * i + 1])):
                d = math.hypot(p[0] - outlet_point[0], p[1] - outlet_point[1])
                if best is None or d < best[0]:
                    best = (d, k, which)
        if best is None:
            raise FlowNetworkError('No usable segment found for the outlet point.')
        _, outlet_key, which = best
        out_node = start[outlet_key] if which == 'start' else end[outlet_key]
        others = [s for s in touching(out_node) if s != outlet_key]
        if others:
            raise FlowNetworkError(
                'The outlet point is nearest a segment end that other segments are joined to '
                '(segments {}). Put the outlet point at the free end of the outlet segment.'.format(
                    ', '.join(str(s) for s in others)))
    else:
        if outlet_key not in segments:
            raise FlowNetworkError('The outlet segment {} is not in the layer.'.format(outlet_key))
        if outlet_key in degenerate:
            raise FlowNetworkError('The outlet segment {} has zero length.'.format(outlet_key))
        start_joined = [s for s in touching(start[outlet_key]) if s != outlet_key]
        end_joined = [s for s in touching(end[outlet_key]) if s != outlet_key]
        if start_joined and end_joined:
            raise FlowNetworkError(
                'The selected outlet segment {} is joined to other segments at both ends. '
                'Select the segment at the outlet, whose downstream end is free.'.format(outlet_key))
        # the free end is the outlet; if both ends are free, take the drawn start
        out_node = end[outlet_key] if (start_joined and not end_joined) else start[outlet_key]

    # ---- walk upstream (depth first, claiming all segments at a node at once)
    to = {outlet_key: 'Out'}
    up_node = {}
    downstream = {}

    def orient(k, down_node):
        downstream[k] = (end[k] == down_node)
        up_node[k] = start[k] if end[k] == down_node else end[k]

    orient(outlet_key, out_node)
    loops = []
    loop_pairs = set()
    stack = [outlet_key]
    while stack:
        if is_canceled():
            break
        k = stack.pop()
        node = up_node[k]
        claimed = []
        for s in touching(node):
            if s == k:
                continue
            if s in to:
                # In a tree, the only segments at k's upstream node are k and the
                # segments upstream of it, so one already in the network closes a loop.
                pair = frozenset((k, s))
                if pair not in loop_pairs:
                    loop_pairs.add(pair)
                    loops.append((k, s, node_xy[node]))
                continue
            to[s] = k
            orient(s, node)
            claimed.append(s)
        stack.extend(reversed(claimed))  # first claimed is walked next

    unconnected = [k for k in keys if k not in to and k not in degenerate]
    return {'to': to, 'downstream': downstream, 'unconnected': unconnected,
            'loops': loops, 'degenerate': degenerate, 'outlet': outlet_key}
