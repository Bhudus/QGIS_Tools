"""Drain envelope (sock) selector (no QGIS imports).

Applies the published criteria for the need for a drain envelope to the soil
around the drain, and recommends no envelope, a knit sock (optional where the
risk is low), a fine knit sock or a sand sock.

Criteria (FAO Irrigation and Drainage Paper 60 Rev. 1, Stuyt, Dierickx and
Martinez Beltran 2005, Chapter 6, "Guidelines to predict whether an envelope is
required", and Chapter 3 for envelope design):

- Clay content: Michigan State University Extension (Ghane, bulletin E3467):
  with less than 30 percent clay at drain depth, sedimentation may be a
  problem. FAO 60: in temperate areas soils with 20-30 percent clay or more seldom
  need an envelope (Quebec 20, the Netherlands 25, Egypt and India 30).
- Plasticity index (SCS): below 6 a high siltation tendency, 6-12 limited, 12
  or more none.
- Clay/silt ratio (Dieleman and Trafford, silt 2-20 um): the risk of clogging
  falls quickly above 0.5.
- Fine cohesionless sands, d50 of 50-150 um, need an envelope in all cases.
- Uniformity coefficient Cu = d60/d10: below 5 very erosion-sensitive, 5-15
  moderately, over 15 not.
- Thin envelopes (knit and sand socks, geotextiles up to 1 mm thick) should
  have O90 no more than 2.5 times the soil's d90 (Dierickx), and in practice
  not less than about d90 or 200 um, so as not to clog. Applied here to soils
  with less than 10 percent clay, which have little cohesion: a knit sock to
  ASTM D6707 Type A (largest opening 0.600 mm, #30 sieve) where 2.5 d90 is at
  least 600 um, Type H (0.425 mm, #40) where it is at least 425 um, otherwise a
  sand sock (a finer geotextile, opening chosen from O90 <= 2.5 d90). Cohesive
  soils with 10-30 percent clay bridge over the openings, so a Type A knit sock
  is enough.

The soil around the drain is taken as the horizons from 30 cm above the drain
to 15 cm below it, and the one with the highest risk sets the recommendation.
"""
import math

NONE = "No envelope"
OPTIONAL = "Knit sock optional"
KNIT = "Knit sock"
KNIT_H = "Knit sock, fine (Type H)"
SAND = "Sand sock"
NOT_RATED = "Not rated"
ORDER = {NONE: 0, OPTIONAL: 1, KNIT: 2, KNIT_H: 3, SAND: 4}

# Largest opening (AOS, um) of circular-knit socks, ASTM D6707 Type A (#30 sieve)
# and Type H (#40 sieve).
AOS_A, AOS_H = 600.0, 425.0

ABOVE_CM, BELOW_CM = 30.0, 15.0


def psd_points(sand, silt, clay, sub=None):
    """Cumulative percent finer by diameter (um) for a horizon.

    sub: optional SSURGO fractions (percent of the whole soil) with keys
    sandvc, sandco, sandmed, sandfine, sandvf, siltco, siltfine. Without them,
    sand is spread evenly on a log scale between 50 and 2000 um and silt
    between 2 and 50 um.
    """
    pts = [(0.1, 0.0), (2.0, clay)]
    sub = sub or {}
    sf = sub.get("siltfine")
    if sf is not None and sf >= 0 and sf <= silt + 0.5:
        pts.append((20.0, clay + sf))
    pts.append((50.0, clay + silt))
    parts = [sub.get(k) for k in ("sandvf", "sandfine", "sandmed", "sandco", "sandvc")]
    if all(p is not None for p in parts) and sum(parts) > 0:
        scale = sand / sum(parts) if sum(parts) else 1.0
        cum = clay + silt
        for d, p in zip((100.0, 250.0, 500.0, 1000.0, 2000.0), parts):
            cum += p * scale
            pts.append((d, cum))
    else:
        pts.append((2000.0, clay + silt + sand))
    return pts


def diameter(pts, pct):
    """Diameter (um) at a cumulative percent finer, log-linear between points."""
    for (d0, p0), (d1, p1) in zip(pts, pts[1:]):
        if p1 >= pct and p1 > p0:
            f = (pct - p0) / (p1 - p0) if p1 > p0 else 0.0
            f = min(max(f, 0.0), 1.0)
            return 10 ** (math.log10(d0) + f * (math.log10(d1) - math.log10(d0)))
    return pts[-1][0]


def rate_horizon(sand, silt, clay, pi=None, sub=None, measured_psd=True):
    """Envelope recommendation for one horizon.

    Returns {"rec", "why", "d50", "d90", "cu", "clay_silt"}.
    """
    if None in (sand, silt, clay) or sand + silt + clay <= 0:
        return {"rec": NOT_RATED, "why": "no particle size data"}
    tot = sand + silt + clay
    sand, silt, clay = (100.0 * v / tot for v in (sand, silt, clay))
    pts = psd_points(sand, silt, clay, sub)
    d10, d50, d60, d90 = (diameter(pts, p) for p in (10, 50, 60, 90))
    cu = d60 / d10 if d10 > 0 else None
    sf = (sub or {}).get("siltfine")
    fine_silt = sf if sf is not None else silt * 0.45   # 2-20 um share of 2-50 um silt (log)
    clay_silt = clay / fine_silt if fine_silt > 0 else None
    out = {"d50": d50, "d90": d90, "cu": cu, "clay_silt": clay_silt}
    why = []
    low_pi = pi is not None and pi < 6
    if clay >= 30:
        rec = NONE
        why.append("clay {:.0f}% (30% or more)".format(clay))
    elif pi is not None and pi >= 12:
        rec = NONE
        why.append("plasticity index {:.0f} (12 or more)".format(pi))
    elif clay < 10:
        # cohesionless: the sock must hold the soil back, O90 <= 2.5 d90
        top = 2.5 * d90
        if top >= AOS_A:
            rec = KNIT
        elif top >= AOS_H:
            rec = KNIT_H
        else:
            rec = SAND
        why.append("clay {:.0f}%, little cohesion".format(clay))
        if 50 <= d50 <= 150:
            why.append("d50 {:.0f} um (50-150 um, unstable)".format(d50))
        why.append("sock opening at most {:.0f} um (2.5 x d90 {:.0f} um)".format(top, d90))
        out["aos"] = top
    elif clay < 20 or low_pi or (clay_silt is not None and clay_silt < 0.5):
        rec = KNIT
        why.append("clay {:.0f}% (under {}%)".format(clay, 20 if clay < 20 else 30))
        if low_pi:
            why.append("plasticity index {:.0f} (under 6)".format(pi))
        if clay >= 20 and clay_silt is not None and clay_silt < 0.5:
            why.append("clay/silt ratio {:.2f} (under 0.5)".format(clay_silt))
    else:   # 20 to 30 percent clay, cohesive
        rec = OPTIONAL
        why.append("clay {:.0f}% (20-30%)".format(clay))
        if pi is not None:
            why.append("plasticity index {:.0f}".format(pi))
    if not measured_psd and rec in (SAND, KNIT_H, KNIT):
        why.append("particle sizes estimated")
    out["rec"], out["why"] = rec, "; ".join(why)
    return out


def o90_range(d90):
    """Opening size O90 (um) range for a thin envelope: (lowest, highest)."""
    if d90 is None:
        return None
    hi = 2.5 * d90
    lo = min(max(d90, 200.0), hi)
    return lo, hi


def rate_profile(layers, drain_depth_cm):
    """Recommendation for the soil around a drain.

    layers: [(top_cm, bottom_cm, sand, silt, clay, pi, sub), ...] with pi and
    sub optional (None). Returns the rating dict of the riskiest horizon from
    ABOVE_CM above to BELOW_CM below the drain, with "depth" (top-bottom cm) and
    "o90" (lo, hi) for a sock.
    """
    lo, hi = drain_depth_cm - ABOVE_CM, drain_depth_cm + BELOW_CM
    best = None
    deepest = None
    for lay in layers:
        top, bot = lay[0], lay[1]
        if top is None or bot is None or bot <= top:
            continue
        if deepest is None or bot > deepest[1]:
            deepest = lay
        if bot <= lo or top >= hi:
            continue
        r = rate_horizon(*lay[2:5], pi=lay[5] if len(lay) > 5 else None,
                         sub=lay[6] if len(lay) > 6 else None,
                         measured_psd=bool(lay[6]) if len(lay) > 6 else False)
        r["depth"] = "{:.0f}-{:.0f}".format(top, bot)
        if r["rec"] == NOT_RATED:
            continue
        if best is None or ORDER[r["rec"]] > ORDER[best["rec"]]:
            best = r
    if best is None and deepest is not None and deepest[1] <= lo:
        # the description ends above the drain: use the deepest horizon
        lay = deepest
        best = rate_horizon(*lay[2:5], pi=lay[5] if len(lay) > 5 else None,
                            sub=lay[6] if len(lay) > 6 else None,
                            measured_psd=bool(lay[6]) if len(lay) > 6 else False)
        best["depth"] = "{:.0f}-{:.0f}".format(lay[0], lay[1])
        if best["rec"] != NOT_RATED:
            best["why"] += "; deepest horizon described, above the drain"
    if best is None:
        return {"rec": NOT_RATED, "why": "no horizon data at drain depth"}
    best["o90"] = o90_range(best.get("d90")) if best["rec"] in (KNIT, KNIT_H, SAND) else None
    return best
