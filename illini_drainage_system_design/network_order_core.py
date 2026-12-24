# -*- coding: utf-8 -*-
"""
Ordering for Routine G (Tile Network Ordering).

Pure Python, no QGIS imports, so it can be unit-tested outside QGIS.

Input: one (TILE_FROM, TILE_TO) pair per segment, in layer order. TILE_FROM
is the segment's own ID; TILE_TO is the ID of the segment it drains into,
or 'Out' for the outlet.

Output per segment:
  walk_index  position in a breadth-first walk from the outlet (outlet = 0),
              visiting the segments draining into each segment in layer order
              (the same order as earlier versions of Routine G)
  order       Strahler order: 1 for a segment with nothing draining into it;
              otherwise the highest order draining into it, plus 1 if that
              highest order comes from two or more segments
"""


class NetworkOrderError(Exception):
    pass


def norm_id(v):
    """Compare IDs the same way whether they are stored as text or numbers."""
    if v is None:
        return None
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    s = str(v).strip()
    if s in ('', 'NULL'):
        return None
    return s


def order_network(pairs, outlet='Out', is_canceled=None):
    """
    pairs: list of (from_id, to_id), one per segment, in layer order.
    Returns (walk_index, order): two dicts keyed by normalized segment ID.
    Raises NetworkOrderError with a readable message for bad input.
    """
    is_canceled = is_canceled or (lambda: False)
    ids, tos = [], []
    for f, t in pairs:
        fid, tid = norm_id(f), norm_id(t)
        if fid is None:
            raise NetworkOrderError('A segment has an empty Tile_From value.')
        if tid is None:
            raise NetworkOrderError('Segment {} has an empty Tile_To value.'.format(fid))
        ids.append(fid)
        tos.append(tid)
    if not ids:
        raise NetworkOrderError('The layer has no segments.')

    seen, dupes = set(), []
    for i in ids:
        if i in seen:
            dupes.append(i)
        seen.add(i)
    if dupes:
        raise NetworkOrderError(
            'Each segment needs its own unique ID. Repeated: {}. '
            'Check that the ID field is TILE_FROM or TILE_ID from Routine F.'.format(', '.join(sorted(set(dupes))[:20])))

    outlets = [i for i, t in zip(ids, tos) if t == outlet]
    if not outlets:
        raise NetworkOrderError(
            "No segment has Tile_To = 'Out'. Check that \"Tile_To\" is TILE_TO from Routine F.")

    unknown = sorted({t for t in tos if t != outlet and t not in seen})
    if unknown:
        bad = [i for i, t in zip(ids, tos) if t in unknown]
        raise NetworkOrderError(
            "{} segments drain into an ID that isn't in the layer (Tile_To {}{}). Segments: {}{}. "
            "Run Routine F with \"Leave them out\" for segments not connected to the outlet.".format(
                len(bad), ', '.join(unknown[:10]), ', ...' if len(unknown) > 10 else '',
                ', '.join(bad[:30]), ', ...' if len(bad) > 30 else ''))

    upstream = {}
    for i, t in zip(ids, tos):
        upstream.setdefault(t, []).append(i)

    # breadth-first walk from the outlet
    walk = []
    level = [outlet]
    while level:
        if is_canceled():
            return None, None
        nxt = []
        for node in level:
            for s in upstream.get(node, ()):
                walk.append(s)
                nxt.append(s)
        level = nxt
    if len(walk) != len(ids):
        reached = set(walk)
        missing = [i for i in ids if i not in reached]
        raise NetworkOrderError(
            "{} segments can't be reached from the outlet (Tile_From {}{}). They form a loop or a "
            "separate network. Run Routine F again on the Routine E output.".format(
                len(missing), ', '.join(missing[:50]), ', ...' if len(missing) > 50 else ''))
    walk_index = {s: n for n, s in enumerate(walk)}

    # Strahler order, upstream first (reverse of the walk), no recursion
    order = {}
    for s in reversed(walk):
        ups = [order[u] for u in upstream.get(s, ())]
        if not ups:
            order[s] = 1
        else:
            top = max(ups)
            order[s] = top + 1 if ups.count(top) >= 2 else top
    return walk_index, order


def upstream_totals(pairs, values, outlet='Out', is_canceled=None):
    """
    Total of `values` over each segment and everything upstream of it
    (Routine I: FLOW_LENGTH = tile length draining through each segment).

    pairs:  list of (segment_id, to_id), one per segment, in layer order
    values: list of numbers (None counts as 0), same order
    Checks the network like order_network (unique IDs, an outlet, no unknown
    TO values, no loops or separate networks) and raises NetworkOrderError.
    Returns a dict keyed by normalized segment ID.
    """
    walk_index, _ = order_network(pairs, outlet=outlet, is_canceled=is_canceled)
    if walk_index is None:
        return None
    total = {}
    upstream = {}
    for (f, t), v in zip(pairs, values):
        s = norm_id(f)
        total[s] = float(v) if v is not None else 0.0
        upstream.setdefault(norm_id(t), []).append(s)
    for s in sorted(walk_index, key=walk_index.get, reverse=True):   # upstream first
        for u in upstream.get(s, ()):
            total[s] += total[u]
    return total
