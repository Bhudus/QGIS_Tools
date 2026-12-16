"""Soil properties for a reservoir and the land it irrigates, from SSURGO (pure Python)."""
CM_PER_FT = 30.48
CM_PER_IN = 2.54
# NRCS soil survey classes for pond reservoir areas: Ksat (um/s) between 20 and 60 inches
SEEP_SOME, SEEP_HIGH = 4.0, 14.0


def _overlap(h, top, bottom):
    if h["top"] is None or h["bottom"] is None:
        return 0.0
    return max(min(h["bottom"], bottom) - max(h["top"], top), 0.0)


def summarize(horizons, rock_cm, root_in=36.0):
    """horizons: [{top, bottom (cm), ksat (um/s), awc (cm/cm)}].

    awc: water held over the root zone, inch per inch; ksat_high: fastest layer from 20 to 60
    inches; ksat_deep: slowest layer below 40 inches, where a floor is most often dug.
    """
    root = root_in * CM_PER_IN
    tot = thick = 0.0
    for h in horizons:
        t = _overlap(h, 0.0, root)
        if h.get("awc") is not None and t > 0:
            tot += h["awc"] * t
            thick += t
    mid = [h["ksat"] for h in horizons if h.get("ksat") is not None
           and _overlap(h, 20 * CM_PER_IN, 60 * CM_PER_IN) > 0]
    deep = [h["ksat"] for h in horizons if h.get("ksat") is not None
            and _overlap(h, 40 * CM_PER_IN, 1000.0) > 0]
    if not horizons:
        return None
    return {"awc": tot / thick if thick else None, "ksat_high": max(mid) if mid else None,
            "ksat_deep": min(deep) if deep else None,
            "rock_ft": rock_cm / CM_PER_FT if rock_cm is not None else None}


def seepage_class(ksat_high):
    if ksat_high is None:
        return "unknown"
    return "low" if ksat_high < SEEP_SOME else "moderate" if ksat_high <= SEEP_HIGH else "high"
