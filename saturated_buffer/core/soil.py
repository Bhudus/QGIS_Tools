"""Soil properties of a saturated buffer from SSURGO horizons (pure Python)."""
from .hydraulics import KSAT_UMS_TO_FT_DAY

CM_PER_FT = 30.48
OM_DEPTH_CM = 76.2                  # Code 604: organic carbon in the top 2.5 ft
HIGH_KSAT_UMS = 100.0               # NRCS "very high" Ksat class: sand and gravel


def _mean(horizons, key, top, bottom):
    total = thick = 0.0
    for h in horizons:
        v = h.get(key)
        if v is None or h["top"] is None or h["bottom"] is None:
            continue
        t = min(h["bottom"], bottom) - max(h["top"], top)
        if t > 0:
            total += v * t
            thick += t
    return total / thick if thick > 0 else None


def summarize(horizons, restrict_cm, wt_ft, default_restrict_ft):
    """Buffer properties of one soil.

    horizons: [{top, bottom (cm), ksat (um/s), om (percent)}]. The conductivity is
    the thickness-weighted mean between the managed water table and the restrictive
    layer, since the flow is along the layers. Returns None without any Ksat.
    """
    mapped = restrict_cm is not None
    restr_ft = restrict_cm / CM_PER_FT if mapped else default_restrict_ft
    k = _mean(horizons, "ksat", wt_ft * CM_PER_FT, restr_ft * CM_PER_FT)
    if k is None:
        return None
    high = any(h.get("ksat") is not None and h["ksat"] >= HIGH_KSAT_UMS
               and h["top"] < restr_ft * CM_PER_FT for h in horizons)
    return {"k": k * KSAT_UMS_TO_FT_DAY, "restr": restr_ft, "mapped": mapped,
            "om": _mean(horizons, "om", 0.0, OM_DEPTH_CM), "high_k": high}

