"""Burying methods besides Routine J: Minimum cover, Fewest grade breaks, Least cost.

Ported from the burying engine of the Illini Subsurface Drain Layout plugin
(core/layout.py, DrainageLayout._bury_min_cover and _bury_fewest_breaks), so the
main and submains located here are buried exactly as the layout tool buries
them. Pure numpy, no QGIS imports.

A network is a list of pipe dicts, pipe 0 ending at the outlet:

    pts   (n, 2) vertices, upstream (index 0) -> downstream (index n - 1)
    z     ground elevation at every vertex (m)
    s     station of every vertex (m), increasing downstream
    end   (host pipe, host vertex) the pipe drains into, or None for the outlet pipe
    fixed vertex indices where other pipes join this one
    min   minimum slope of this pipe (m/m)
    root  True for a pipe that drains to no other pipe
    B     burying-segment vertices (junctions plus grade breaks); used by Minimum cover

Each function fills in, per pipe, "inv" (tile elevation at every vertex), "B"
(grade-break and junction vertices) and "steps" [(up, down, notes, InSlope,
OutSlope), ...] and returns a summary dict {segments, flagged, outlet_depth,
start_depth, breaks}.

The parameter object needs: min_cover, max_depth, target_upper, target_lower,
max_grade, min_break_run, break_cost, excavation_weight, max_grade_change,
units ("m" or "ft"), outlet_invert, fix_outlet and bury_method.
"""
from collections import deque

import numpy as np

from . import fewest_breaks as FBK

BURY_ROUTINE_J = "routine_j"
BURY_MIN_COVER = "min_cover"
BURY_FEWEST = "fewest_breaks"
BURY_LEAST_COST = "least_cost"
BURY_METHODS = (BURY_ROUTINE_J, BURY_MIN_COVER, BURY_FEWEST, BURY_LEAST_COST)
BURY_LABELS = {
    BURY_ROUTINE_J: "Routine J (target depth band)",
    BURY_MIN_COVER: "Minimum cover",
    BURY_FEWEST: "Fewest grade breaks",
    BURY_LEAST_COST: "Least cost",
}

# depth limits relaxed in turn (extra depth, extra shallowness, m) when no
# profile fits a pipe
RELAX = ((0.3, 0.0), (1.0, 0.0), (1.0, 0.3))
# break points considered along a pipe: about every 3 m, but no more than this
# many on a long pipe (the search time grows with their square)
MAX_CANDIDATES = 80


class BuryCancelled(Exception):
    pass


# ====================================================================== minimum cover

def bury_min_cover(pipes, p):
    """Bury every pipe as shallow as the minimum cover and minimum grade allow.

    Each pipe is buried from its upstream end down, one burying segment
    (junction to grade break) at a time, the tile straight along each. The
    upstream end sits at the minimum cover; each segment's downstream end
    is as high as it can be while the tile falls at least at the minimum
    grade, keeps the minimum cover at every point along the segment, and
    is no higher than any pipe that joins there. Pipes joining another are
    buried first; afterwards, where the pipe they join lies lower, their
    last segment is taken down to it, so the network stays joined.
    """
    cover = p.min_cover
    joining = {}                                 # host pipe -> [(tributary, index)]
    for P, pp in enumerate(pipes):
        if pp["end"] is not None:
            joining.setdefault(pp["end"][0], []).append((P, pp["end"][1]))
    done, stack = set(), set()
    order = []

    def visit(P):
        if P in done or P in stack:
            return
        stack.add(P)
        for T, _ in joining.get(P, ()):
            visit(T)
        stack.discard(P)
        done.add(P)
        order.append(P)

    for P in range(len(pipes)):
        visit(P)

    def drop_end(T, value, depth=0):
        """Take pipe T's downstream end down to value, and with it any pipe
        that ends at that same point."""
        tp = pipes[T]
        tp["tB"][-1] = value
        if tp["steps"]:
            u, d = tp["steps"][-1][0], tp["steps"][-1][1]
            L = float(tp["s"][d] - tp["s"][u])
            sl = (tp["tB"][-2] - value) / L if L > 0 and len(tp["tB"]) > 1 else 0.0
            tp["steps"][-1][3] = tp["steps"][-1][4] = sl
            if "Dropped to the pipe it joins" not in tp["steps"][-1][2]:
                tp["steps"][-1][2].append("Dropped to the pipe it joins")
        last = len(tp["pts"]) - 1
        for T2, idx2 in joining.get(T, ()):
            t2 = pipes[T2].get("tB")
            if idx2 == last and depth < 100 and t2 is not None and value < t2[-1] - 1e-9:
                drop_end(T2, value, depth + 1)

    nseg = 0
    for P in order:
        pp = pipes[P]
        B, s, z = pp["B"], pp["s"], pp["z"]
        caps = {}
        for T, idx in joining.get(P, ()):
            t_end = pipes[T].get("tB")
            if t_end is not None:
                caps[idx] = min(caps.get(idx, 1e18), float(t_end[-1]))
        tB = [float(z[B[0]]) - cover]
        if B[0] in caps:
            tB[0] = min(tB[0], caps[B[0]])
        steps = []
        for j in range(1, len(B)):
            u, d = B[j - 1], B[j]
            L = float(s[d] - s[u])
            tu = tB[-1]
            if L <= 1e-9:
                tB.append(tu)
                continue
            td = tu - pp["min"] * L                  # minimum grade
            for i in range(u + 1, d + 1):            # minimum cover along the segment
                f = float(s[i] - s[u]) / L
                if f > 1e-9:
                    td = min(td, tu + (float(z[i]) - cover - tu) / f)
            notes = []
            if d in caps and caps[d] < td:
                td = caps[d]
                notes.append("Lowered to a pipe joining here")
            tB.append(td)
            sl = (tu - td) / L
            steps.append([u, d, notes, sl, sl])
            nseg += 1
        pp["tB"] = np.array(tB, dtype=float)
        pp["steps"] = steps
        if (pp["end"] is None and P == 0 and p.fix_outlet and p.outlet_invert is not None
                and steps and pp["tB"][-1] > p.outlet_invert + 1e-9):
            # outlet held at the outlet invert: take the last segment down to it
            u, d = steps[-1][0], steps[-1][1]
            L = float(s[d] - s[u])
            pp["tB"][-1] = float(p.outlet_invert)
            sl = (pp["tB"][-2] - pp["tB"][-1]) / L if L > 0 else 0.0
            steps[-1][3] = steps[-1][4] = sl
            steps[-1][2].append("Dropped to the outlet invert")
        # a tributary whose host lies lower drops its last segment to it
        for T, idx in joining.get(P, ()):
            tp = pipes[T]
            if tp.get("tB") is None or not len(tp["tB"]):
                continue
            host = (float(pp["tB"][B.index(idx)]) if idx in B else
                    float(np.interp(s[idx], s[B], pp["tB"])))
            if host < tp["tB"][-1] - 1e-9:
                drop_end(T, host)

    for pp in pipes:
        B, s = pp["B"], pp["s"]
        pp["inv"] = np.interp(s, s[B], pp["tB"])
        pp["steps"] = [tuple(st[:2]) + (st[2], st[3], st[4]) for st in pp["steps"]]
    root = pipes[0]
    out_depth = float(root["z"][-1] - root["tB"][-1])
    return {"segments": nseg, "flagged": 0, "outlet_depth": out_depth,
            "start_depth": out_depth, "breaks": None}


# ====================================================================== fewest breaks

def _fit_caps(P, caps, hi_for, lo, s, mid, gmin, gmax, start, cand, n_p, min_run):
    """The junction caps of pipe P that can be kept together.

    Caps are added from the downstream end up: the first one that cannot
    be kept with those before it (found by bisection) is eased in steps
    and dropped if that does not help; then the search goes on above it.
    Feasibility only, so without the grade-change limit and in fewest mode.
    """
    keys = sorted(caps, reverse=True)              # downstream first

    def ok(cd):
        hi = hi_for(P, [cd if Q == P else {} for Q in range(n_p)])
        return FBK.solve(s, lo, hi, mid, gmin, gmax, start, cand,
                         min_run=min_run) is not None

    if not ok({}):
        return {}                                  # it cannot fit even without caps
    kept = {}
    i = 0
    while i < len(keys):
        trial = dict(kept)
        trial.update({k: caps[k] for k in keys[i:]})
        if ok(trial):
            return trial
        # the longest run of further caps that still fits
        a, b = i, len(keys)                        # keys[i:a] fit, keys[i:b] do not
        while b - a > 1:
            m = (a + b) // 2
            t2 = dict(kept)
            t2.update({k: caps[k] for k in keys[i:m]})
            if ok(t2):
                a = m
            else:
                b = m
        kept.update({k: caps[k] for k in keys[i:a]})
        bad = keys[a]                              # keys[a] is in conflict
        for rise in (0.05, 0.1, 0.2, 0.4):
            t3 = dict(kept)
            t3[bad] = caps[bad] + rise
            if ok(t3):
                kept[bad] = caps[bad] + rise
                break
        i = a + 1
    return kept


def bury_fewest_breaks(pipes, p, cancel=None):
    """Bury every pipe with the fewest grade breaks the limits allow (or at least cost).

    Pipes are buried from the outlet upstream, each starting at the tile
    elevation of the pipe it joins (the outlet anywhere between the minimum
    cover and the maximum depth, and not below the outlet invert when one
    is given, or held at the outlet invert). Along each pipe the tile is a
    chain of straight runs, at least min_break_run long, that keeps between
    the minimum cover and the maximum depth at every vertex and rises upstream
    at a grade between the minimum and maximum slope; of the profiles with the
    fewest runs, the one closest to the middle of the target depth band is used
    (fewest_breaks.py). With bury_method "least_cost" grade breaks are instead
    balanced against distance from the target depth (and, optionally, depth of
    excavation). Where no profile fits, the depth limits are eased a step at a
    time and the pipe is noted in BURY_CHECK.
    """
    mid_d = 0.5 * (p.target_upper + p.target_lower)
    min_run = float(p.min_break_run)
    step = max(1.0, min(3.0, min_run or 3.0))
    mode = "cost" if p.bury_method == BURY_LEAST_COST else "fewest"
    targets = {P: pp["z"] - mid_d for P, pp in enumerate(pipes)}
    unit = 0.3048 if p.units == "ft" else 1.0
    limit = float(p.max_grade_change) if p.max_grade_change else None
    fixed_out = (float(p.outlet_invert) if p.fix_outlet and p.outlet_invert is not None
                 else None)
    joining = {}
    for P, pp in enumerate(pipes):
        if pp["end"] is not None:
            joining.setdefault(pp["end"][0], []).append(P)
    order, seen = [], set()
    roots = [0] + [P for P, pp in enumerate(pipes) if P > 0 and pp["root"]]
    for r in roots + list(range(len(pipes))):
        if r in seen:
            continue
        queue = deque([r])
        seen.add(r)
        while queue:
            P = queue.popleft()
            order.append(P)
            for T in joining.get(P, ()):
                if T not in seen:
                    seen.add(T)
                    queue.append(T)

    floors = {}

    # the highest tile elevation each pipe can have where it joins its host
    # and still be buried within the limits upstream (tributaries first,
    # exactly, with the same search run down the pipe); the host's tile is
    # kept no higher than that at the junction. One set with the grade-change
    # limit and one without it.
    def hi_for(P, capset, rise=0.0):
        pp = pipes[P]
        z = pp["z"]
        hi = z - p.min_cover
        fl = floors.get(P)
        for idx, c in (capset[P].items() if capset is not None else ()):
            # never asks the host to go below its maximum depth, nor below the
            # lowest it can reach there, rising from its start at the minimum grade
            c2 = max(c + rise, float(z[idx]) - p.max_depth)
            if fl is not None:
                c2 = max(c2, float(fl[idx]) + 0.005)
            hi[idx] = min(hi[idx], c2)
        return hi

    def cands(pp):
        s = pp["s"]
        return FBK.candidates(s, max(step, float(s[-1]) / MAX_CANDIDATES), keep=pp["fixed"])

    def cap_set(lim):
        caps = [dict() for _ in pipes]
        for P in reversed(order):
            pp = pipes[P]
            if pp["end"] is None:
                continue
            s, z = pp["s"], pp["z"]
            hi = hi_for(P, caps)
            t = FBK.highest_end(s, z - p.max_depth, hi, pp["min"], p.max_grade, cands(pp),
                                min_run=min_run, max_change=lim)
            if t is None:                     # cannot fit anyway: the cover estimate
                t = float(hi[0])
                for i in range(1, len(s)):
                    t = min(float(hi[i]), t - pp["min"] * float(s[i] - s[i - 1]))
            H, idx = pp["end"]
            c = t - 0.005
            caps[H][idx] = min(caps[H].get(idx, c), c)
        return caps

    caps_u = cap_set(None)
    caps_l = cap_set(limit) if limit else None

    nseg = nbreak = flagged = 0
    for P in order:
        if cancel is not None and cancel():
            raise BuryCancelled()
        pp = pipes[P]
        s, z = pp["s"], pp["z"]
        n = len(s)
        gmin, gmax = pp["min"], p.max_grade
        lo, mid = z - p.max_depth, targets[P]
        host = pipes[pp["end"][0]] if pp["end"] is not None else None
        if host is not None and "tB_full" in host:
            start = ("fixed", float(host["tB_full"][pp["end"][1]]))
        elif P == 0 and fixed_out is not None:
            start = ("fixed", fixed_out)
        else:
            a, b = float(lo[-1]), float(z[-1] - p.min_cover)
            if P == 0 and p.outlet_invert is not None and a < p.outlet_invert <= b:
                a = float(p.outlet_invert)
            start = ("window", a, b)
        cand = cands(pp)
        # the lowest the tile can be at each vertex: from the start, rising at
        # the minimum grade, and never below the maximum depth
        a_k = lo + gmin * s
        reach = np.maximum.accumulate(a_k[::-1])[::-1] - gmin * s
        floors[P] = np.maximum(reach, float(start[1]) + gmin * (float(s[-1]) - s))
        notes = []
        use_limit = [limit]

        def run(lo_, hi_, g_low):
            return FBK.solve(s, lo_, hi_, mid, g_low, gmax, start, cand,
                             min_run=min_run, mode=mode,
                             break_cost=float(p.break_cost), unit=unit,
                             excavation=float(p.excavation_weight), z=z,
                             max_change=limit if use_limit[0] else None)

        def attempt():
            # serve the pipes joining it first, then the grade-change limit
            res, hi = None, z - p.min_cover
            tries = []
            if caps_u[P]:
                if limit:
                    tries += [(caps_l, True), (caps_u, True)]
                tries += [(caps_u, False)]
            for capset, with_lim in tries:
                use_limit[0] = limit if with_lim else None
                hi_try = hi_for(P, capset)
                res = run(lo, hi_try, gmin)
                if res is not None:
                    hi = hi_try
                    if limit and not with_lim:
                        notes.append("Change-of-slope limit eased")
                    break
            if res is None and caps_u[P]:
                # not every junction can be served: keep as many caps as possible,
                # from the outlet end up, easing (or dropping) only those in conflict
                fitted = _fit_caps(P, caps_u[P], hi_for, lo, s, mid, gmin, gmax, start,
                                   cand, len(pipes), min_run)
                for with_lim in ((True, False) if limit else (False,)):
                    use_limit[0] = limit if with_lim else None
                    hi_try = hi_for(P, [fitted if Q == P else {} for Q in range(len(pipes))])
                    res = run(lo, hi_try, gmin)
                    if res is not None:
                        hi = hi_try
                        if limit and not with_lim:
                            notes.append("Change-of-slope limit eased")
                        break
            if res is None:
                for with_lim in ((True, False) if limit else (False,)):
                    use_limit[0] = limit if with_lim else None
                    hi_try = hi_for(P, None)
                    res = run(lo, hi_try, gmin)
                    if res is not None:
                        hi = hi_try
                        if limit and not with_lim:
                            notes.append("Change-of-slope limit eased")
                        break
            return res, hi

        res, hi = attempt()
        use_limit[0] = False
        if res is None:
            for deep, shallow in RELAX:
                lo2 = z - p.max_depth - deep
                hi2 = np.minimum(hi + shallow, z)
                res = run(lo2, hi2, gmin)
                if res is not None:
                    break
            if res is not None:
                notes.append("No profile within the depth limits; see min_depth "
                             "and max_depth")
        if res is None:
            # within the depth limits, with the grade allowed below the minimum
            # (flat or reverse where the ground leaves no choice)
            for g_low in (0.0, -gmax):
                res = run(lo, np.minimum(hi + 0.3, z), g_low)
                if res is not None:
                    notes.append("No profile within the depth and slope limits")
                    break
        if res is None:
            # follow the target depth up the pipe, within the slope limits
            t_end = start[1] if start[0] == "fixed" else \
                min(max(float(mid[-1]), start[1]), start[2])
            tt = np.empty(n)
            tt[-1] = t_end
            for i in range(n - 2, -1, -1):
                ds_ = float(s[i + 1] - s[i])
                want = min(float(mid[i]), float(hi[i]))
                t_i = min(max(want, tt[i + 1] + gmin * ds_), tt[i + 1] + gmax * ds_)
                tt[i] = min(t_i, float(hi[i]))     # keep the cover, even below min grade
            br = cands(pp)
            res = {"breaks": br, "tile": [float(tt[i]) for i in br], "runs": len(br) - 1}
            notes.append("No profile within the depth and slope limits; tile follows the "
                         "target depth")
        if notes:
            flagged += 1
        br = list(res["breaks"])
        inv = np.interp(s, s[br], res["tile"])
        pp["tB_full"] = inv
        cuts = {0, n - 1} | {int(v) for v in pp["fixed"] if 0 < int(v) < n - 1}
        B = sorted(set(br) | cuts)
        steps = []
        for u, d in zip(B[:-1], B[1:]):
            L = float(s[d] - s[u])
            if L <= 1e-9:
                continue
            sl = float(inv[u] - inv[d]) / L
            nn = list(notes)
            if sl <= 1e-9:
                nn.append("Reverse or zero grade: tile cannot drain")
            elif sl < gmin - 1e-6:
                nn.append("Grade below minimum")
            steps.append((u, d, nn, sl, min(max(sl, gmin), gmax)))
        nseg += res["runs"]
        nbreak += res["runs"] - 1
        pp["inv"] = inv
        pp["B"] = B
        pp["steps"] = steps
    root = pipes[0]
    out_depth = float(root["z"][-1] - root["tB_full"][-1])
    return {"segments": nseg, "flagged": flagged, "outlet_depth": out_depth,
            "start_depth": out_depth, "breaks": nbreak}
