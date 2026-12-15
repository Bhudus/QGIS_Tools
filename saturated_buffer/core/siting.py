"""Siting of saturated buffers along a channel (pure Python, no QGIS).

A station is a cross section of the bank, square to the channel. Everything here
is in feet; the ground comes from a callback, so the module can be tested alone.
"""
import math

from . import hydraulics as H

OK, CHECK, NO = "Suitable", "Check", "Not suitable"


class Channel:
    """A channel centerline with chainage."""

    def __init__(self, pts):
        self.pts = [pts[0]]
        for p in pts[1:]:
            if math.dist(p, self.pts[-1]) > 1e-6:
                self.pts.append(p)
        self.s = [0.0]
        for a, b in zip(self.pts, self.pts[1:]):
            self.s.append(self.s[-1] + math.dist(a, b))
        self.length = self.s[-1]

    def at(self, s):
        s = min(max(s, 0.0), self.length)
        lo, hi = 0, len(self.s) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.s[mid] <= s:
                lo = mid
            else:
                hi = mid
        t = (s - self.s[lo]) / (self.s[hi] - self.s[lo])
        a, b = self.pts[lo], self.pts[hi]
        return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])

    def tangent(self, s, half=40.0):
        """Direction over a chord, so small wiggles of the line do not matter."""
        a, b = self.at(s - half), self.at(s + half)
        d = math.dist(a, b)
        return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 0 else (1.0, 0.0)

    def project(self, p):
        """(distance, chainage, side) of a point; side +1 left, -1 right of the line."""
        best = (math.inf, 0.0, 1)
        for i, (a, b) in enumerate(zip(self.pts, self.pts[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
            t = min(max(t, 0.0), 1.0)
            d = math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
            if d < best[0]:
                cross = dx * (p[1] - a[1]) - dy * (p[0] - a[0])
                best = (d, self.s[i] + t * math.hypot(dx, dy), 1 if cross >= 0 else -1)
        return best


def bank_section(channel, s, side, ground, step, search=15.0, reach=80.0, flat=0.10):
    """The channel's water (lowest ground near the line) and the top of its bank.

    The top is where the ground has risen at least half a foot above the channel and
    rises less than `flat` over the next 3 and 10 ft. Returns a dict, or None where the
    channel does not show in the DEM.
    """
    x0, y0 = channel.at(s)
    tx, ty = channel.tangent(s)
    nx, ny = -ty * side, tx * side

    def z(off):
        return ground(x0 + nx * off, y0 + ny * off)

    n = int(math.ceil(search / step))
    low = min(((z(i * step), i * step) for i in range(-n, n + 1)
               if z(i * step) is not None), default=None)
    if low is None:
        return None
    water, off = low
    while off <= search + reach:
        g, g3, g10 = z(off), z(off + 3.0), z(off + 10.0)
        if g is None or g3 is None or g10 is None:
            return None
        if g - water >= 0.5 and g3 - g <= flat * 3.0 and g10 - g <= flat * 10.0:
            return {"s": s, "normal": (nx, ny), "origin": (x0, y0), "water": water,
                    "top_off": off, "top": g}
        off += step
    return None


def offset_point(sec, off):
    return sec["origin"][0] + sec["normal"][0] * off, sec["origin"][1] + sec["normal"][1] * off


def rate_station(sec, width, ground, soil, p, clear=None):
    """Add the pipe location, heads, flow and status of a station to its section.

    soil: dict of soil.summarize() or None. p: dict with wt, max_bank, min_om,
    porosity. clear(x, y, sec): an optional reason the pipe cannot go there.
    """
    st = dict(sec)
    st["reasons"], st["status"] = [], OK

    def mark(status, why):
        st["reasons"].append(why)
        if status == NO or st["status"] == OK:
            st["status"] = status

    st["xy"] = offset_point(sec, sec["top_off"] + width)
    st["bank_xy"] = offset_point(sec, sec["top_off"])
    st["bank"] = sec["top"] - sec["water"]
    st["ground"] = ground(*st["xy"])
    st["q"] = 0.0
    if st["ground"] is None:
        mark(NO, "outside the DEM")
        return st
    if soil is None:
        mark(NO, "no soil data")
        return st
    st["soil"] = soil
    if clear is not None:
        why = clear(st["xy"][0], st["xy"][1], st)
        if why:
            mark(NO, why)
    if st["bank"] > p["max_bank"]:
        mark(NO, "bank higher than {:g} ft".format(p["max_bank"]))
    if soil["om"] is None:
        mark(CHECK, "organic matter not mapped")
    elif soil["om"] < p["min_om"]:
        mark(NO, "organic matter below {:g}%".format(p["min_om"]))
    if soil["high_k"]:
        mark(CHECK, "sand or gravel layer")
    if not soil["mapped"]:
        mark(CHECK, "restrictive layer not mapped")
    set_level(st, width, st["ground"] - p["wt"])
    if st["q"] <= 0:
        mark(NO, "no head toward the channel")
    else:
        base = st["ground"] - soil["restr"]
        for i in range(1, 10):
            x = width * i / 10.0
            g = ground(*offset_point(sec, sec["top_off"] + width - x))
            if g is not None and base + H.water_height(x, width, st["h1"], st["h2"]) > g + 0.1:
                mark(CHECK, "water would surface in the buffer")
                break
    return st


def set_level(st, width, level):
    """Heads and unit flow of a station for a managed water elevation at the pipe."""
    base = st["ground"] - st["soil"]["restr"]
    st["level"] = level
    st["h1"] = max(level - base, 0.0)
    st["h2"] = max(st["water"] - base, 0.0)
    st["q"] = H.unit_flow(st["soil"]["k"], st["h1"], st["h2"], width)


def choose_run(stations, start, max_len, target_q, start_gap):
    """Indices (lo, hi) of the run of usable stations that starts nearest the outlet
    and grows toward the better end until it takes target_q or reaches max_len."""
    use = [s is not None and s["status"] != NO for s in stations]
    n = len(stations)
    near = [i for i in range(n) if use[i]
            and abs(stations[i]["s"] - start) <= start_gap]
    if not near:
        return None
    lo = hi = min(near, key=lambda i: abs(stations[i]["s"] - start))

    def seg(i, j):
        a, b = stations[i], stations[j]
        d = math.dist(a["xy"], b["xy"])
        return d, 0.5 * (a["q"] + b["q"]) * d

    length = flow = 0.0
    while flow < target_q:
        options = []
        for i, j in ((lo - 1, lo), (hi + 1, hi)):
            if 0 <= i < n and use[i]:
                d, q = seg(i, j)
                if length + d <= max_len + 1e-6:
                    options.append((stations[i]["q"], i, d, q))
        if not options:
            break
        _, i, d, q = max(options, key=lambda o: (o[0], -abs(stations[o[1]]["s"] - start)))
        lo, hi = min(lo, i), max(hi, i)
        length += d
        flow += q
    return lo, hi


def level_reaches(stations, lo, hi, start, step):
    """Split a run into reaches held at one water level: [(i, j), ...], the first
    holding the station nearest the outlet. The ground within a reach varies by no
    more than step."""
    g = [s["ground"] if s is not None else None for s in stations]
    c = min(range(lo, hi + 1), key=lambda i: abs(stations[i]["s"] - start))
    i = j = c
    zmin = zmax = g[c]
    grown = True
    while grown:
        grown = False
        for k in (i - 1, j + 1):
            if lo <= k <= hi and max(zmax, g[k]) - min(zmin, g[k]) <= step:
                zmin, zmax = min(zmin, g[k]), max(zmax, g[k])
                i, j = min(i, k), max(j, k)
                grown = True
    out = [(i, j)]
    for direction, edge, end in ((1, j, hi), (-1, i, lo)):
        a = edge
        while a != end:
            b = a + direction
            zmin, zmax = min(g[a], g[b]), max(g[a], g[b])
            while b != end:
                k = b + direction
                if max(zmax, g[k]) - min(zmin, g[k]) > step:
                    break
                zmin, zmax = min(zmin, g[k]), max(zmax, g[k])
                b = k
            out.append((min(a, b), max(a, b)))
            a = b
    return out


def design_site(stations, start, width, p):
    """The distribution pipe and performance at one outlet, or None if no bank near
    the outlet can be used.

    p: wt, level_step, max_len, min_len, start_gap, target_share, capacity (cu ft/day),
    porosity, lam, conc.
    """
    run = choose_run(stations, start, p["max_len"], p["target_share"] * p["capacity"],
                     p["start_gap"])
    if run is None:
        return None
    lo, hi = run
    reaches, tot = [], {k: 0.0 for k in ("len", "q", "rem", "k", "h1", "h2", "restr", "drop",
                                         "wt", "bank", "om", "oml")}
    for a, b in level_reaches(stations, lo, hi, start, p["level_step"]):
        if a == b and hi > lo:
            continue
        level = min(stations[i]["ground"] for i in range(a, b + 1)) - p["wt"]
        q_r = len_r = 0.0
        pts = [dict(stations[i]) for i in range(a, b + 1)]
        for st in pts:
            set_level(st, width, level)
        for s1, s2 in zip(pts, pts[1:]):
            d = math.dist(s1["xy"], s2["xy"])
            len_r += d
            for st in (s1, s2):
                w = 0.5 * d
                days = H.residence_days(st["soil"]["k"], st["h1"], st["h2"], width,
                                        p["porosity"])
                q_r += st["q"] * w
                tot["rem"] += st["q"] * w * H.removal_fraction(p["lam"], days)
                for key, v in (("k", st["soil"]["k"]), ("h1", st["h1"]), ("h2", st["h2"]),
                               ("restr", st["soil"]["restr"]),
                               ("drop", st["ground"] - st["water"]),
                               ("wt", st["ground"] - level), ("bank", st["bank"])):
                    tot[key] += v * w
                if st["soil"]["om"] is not None:
                    tot["om"] += st["soil"]["om"] * w
                    tot["oml"] += w
        reaches.append({"pts": pts, "level": level, "length": len_r, "q": q_r})
        tot["len"] += len_r
        tot["q"] += q_r
    if tot["len"] < p["min_len"] or tot["q"] <= 0:
        return None
    L = tot["len"]
    out = {k: tot[k] / L for k in ("k", "h1", "h2", "restr", "drop", "wt", "bank")}
    # the one conductivity that gives this flow at the mean heads, where soils differ
    out["k"] = tot["q"] * 2.0 * width / (L * (out["h1"] ** 2 - out["h2"] ** 2))
    out["om"] = tot["om"] / tot["oml"] if tot["oml"] else None
    grounds = [stations[i]["ground"] for i in range(lo, hi + 1)]
    taken = min(tot["q"], p["capacity"]) if p["capacity"] > 0 else tot["q"]
    # below its capacity the buffer holds the water longer: this is the low side
    removed = tot["rem"] / tot["q"]
    flags = []
    for i in range(lo, hi + 1):
        for why in stations[i]["reasons"]:
            if why not in flags:
                flags.append(why)
    out.update({
        "lo": lo, "hi": hi, "reaches": reaches, "length": L, "q": tot["q"],
        "share": taken / p["capacity"] if p["capacity"] > 0 else None,
        "removal": removed, "lb_day": taken * removed * p["conc"] * H.LB_PER_CUFT_MGL,
        "days": H.residence_days(out["k"], out["h1"], out["h2"], width, p["porosity"]),
        "fall": max(grounds) - min(grounds), "flags": flags,
        "max_bank": max(stations[i]["bank"] for i in range(lo, hi + 1)),
        "size": _pipe_size(reaches, start)})
    return out


def _pipe_size(reaches, start):
    """Size (in) for the pipe each way from the outlet, which carries the flow of
    everything beyond it on that side. None if a side needs more than 15 in."""
    side = {-1: [0.0, 0.0], 1: [0.0, 0.0]}
    for r in reaches:
        for a, b in zip(r["pts"], r["pts"][1:]):
            d = math.dist(a["xy"], b["xy"])
            s = side[1 if 0.5 * (a["s"] + b["s"]) >= start else -1]
            s[0] += 0.5 * (a["q"] + b["q"]) * d
            s[1] += d
    sizes = [H.distribution_pipe_size(q, d) for q, d in side.values() if d > 0]
    return None if None in sizes else max(sizes)


def mean_heads(stations):
    """Mean k, h1, h2 of the usable stations, for the first choice of a width."""
    use = [s for s in stations if s is not None and s["status"] != NO]
    if not use:
        return None
    return tuple(sum(v) / len(use) for v in zip(*(
        (s["soil"]["k"], s["h1"], s["h2"]) for s in use)))


def backed_up_tile(lines, level, min_depth, step=25.0):
    """Length (ft) of tile below the water level held at the structure, and the part
    of it where that level is within min_depth of the ground.

    lines: [[(x, y, tile z, ground z), ...], ...].
    """
    wet = shallow = 0.0
    for pts in lines:
        for a, b in zip(pts, pts[1:]):
            d = math.dist(a[:2], b[:2])
            n = max(int(math.ceil(d / step)), 1)
            for i in range(n):
                t = (i + 0.5) / n
                z = a[2] + t * (b[2] - a[2])
                g = a[3] + t * (b[3] - a[3])
                if z < level:
                    wet += d / n
                    if math.isfinite(g) and g - level < min_depth:
                        shallow += d / n
    return wet, shallow
