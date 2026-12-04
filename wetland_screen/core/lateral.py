"""Lateral effect of a subsurface drain on wetland hydrology (setback distance).

Pure Python, no QGIS imports.

Method: USDA-NRCS National Engineering Handbook Part 650 (Engineering Field
Handbook), Chapter 19, Hydrology Tools for Wetland Identification and Analysis
(2015), section 650.1909: the van Schilfgaarde equation as modified by NRCS,

    S = 3 * sqrt( K t D / ( f' ln[ m0 (2D + m) / ( m (2D + m0) ) ] ) )

    S   drain spacing (ft) that lowers the water table midway between drains
        from m0 to m above the drain in t days; the lateral effect is Le = S / 2
    K   saturated hydraulic conductivity (ft/day)
    t   time (days), 14 for the wetland hydrology criterion (14 consecutive days
        of saturation within 12 in of the surface)
    D   depth of flow below the drain: first the distance a from the drain to
        the impermeable layer (estimated spacing S'), then the equivalent depth
        de (Moody) for S', repeated until S and S' agree within 10 percent
    f'  drainable porosity adjusted for surface storage s (ft):
        f' = f + s / (m0 - m)
    m0  initial water table height above the drain (drain depth, surface at 0)
    m   height after drawdown (drain depth minus the drawdown, 1 ft)

The handbook's example (Glencoe, 4 ft drain, impermeable layer at 10 ft,
Ksat 0.153 in/h, f 0.011, s 0.1 in, re 0.034 ft) gives S' = 231 ft,
de = 4.78 ft, S = 212 ft and Le = 106 ft; test/test_lateral.py checks it.

Inputs follow NRCS's current Chapter 19 rules (Title 210 PPR650.1909):
drawdown 12 in in 14 days; depth to the impermeable layer 10 ft (or the
shallowest SSURGO restrictive layer), with the deepest horizon's conductivity
extended down to it; soil hydraulic properties from Rosetta (NRCS cites
Rosetta 1.3; Rosetta 1 is used here); drainable porosity at the drawdown head,
f = theta_s - theta(psi = drawdown) (van Genuchten), thickness-weighted over the
drawdown depth; components under 10 percent left out and a map unit's lateral
effect the highest of its components; lateral effect capped at 500 ft; surface
storage 0 in (discharge and flow-through depressions, slopes) or 0.12 in
(flats, recharge depressions). K is Rosetta's saturated conductivity,
thickness-weighted from the surface to the impermeable layer.

Published state NRCS setback tables (e.g. Minnesota BWSR 2013) came from
earlier inputs and can differ; where one exists it should be used instead.

Organic soils (Saprists, Hemists, Fibrists), for which Rosetta does not apply,
use the NRCS setback table for organic soils given in Minnesota BWSR's
drainage setback guidance (2013), Appendix 3.
"""
import math

CM_PER_FT = 30.48
UMS_TO_FT_DAY = 86400.0 / 1e6 / 0.3048         # um/s -> ft/day


# ---------------------------------------------------------------- van Schilfgaarde
def moody_de(a, s, re):
    """Equivalent depth (ft) after Moody, as in NEH 650-19 (eq. 19-9, 19-10).

    a: distance from the drain to the impermeable layer (ft); s: drain spacing (ft);
    re: effective drain radius (ft).
    """
    if a <= 0:
        return 0.0
    r = a / s
    if r <= 0.3:
        alpha = 3.55 - 1.6 * r + 2.0 * r * r
        return a / (1.0 + r * (8.0 / math.pi * math.log(a / re) - alpha))
    return math.pi * s / (8.0 * (math.log(s / re) - 1.15))


def _spacing(k, t, d, f_adj, m0, m):
    ratio = (m0 * (2.0 * d + m)) / (m * (2.0 * d + m0))
    return 3.0 * math.sqrt(k * t * d / (f_adj * math.log(ratio)))


def lateral_effect(k_ft_day, t_days, drain_ft, barrier_ft, f, drawdown_ft=1.0,
                   surface_in=0.0, re_ft=0.017, max_iter=20):
    """Lateral effect distance of a drain, NEH 650-19 (modified van Schilfgaarde).

    Returns a dict: le (ft), s (ft), s_est (ft, the last S'), de (ft), f_adj, a (ft),
    m0, m, note. le is None, with a note, when the equation does not apply.
    """
    out = {"le": None, "s": None, "s_est": None, "de": None, "f_adj": None,
           "a": None, "m0": drain_ft, "m": drain_ft - drawdown_ft, "note": ""}
    if k_ft_day is None or k_ft_day <= 0:
        out["note"] = "no hydraulic conductivity"
        return out
    if f is None or f <= 0:
        out["note"] = "no drainable porosity"
        return out
    m0, m = drain_ft, drain_ft - drawdown_ft
    if m <= 0:
        out["note"] = "drawdown reaches the drain"
        return out
    a = barrier_ft - drain_ft
    out["a"] = a
    if a <= 0:
        out["note"] = "impermeable layer at or above the drain"
        return out
    f_adj = f + (surface_in / 12.0) / (m0 - m)
    out["f_adj"] = f_adj
    s_est = _spacing(k_ft_day, t_days, a, f_adj, m0, m)
    de = s = None
    for _ in range(max_iter):
        de = moody_de(a, s_est, re_ft)
        s = _spacing(k_ft_day, t_days, de, f_adj, m0, m)
        if abs(s - s_est) <= 0.10 * s_est:
            break
        s_est = s
    out.update(s=s, s_est=s_est, de=de, le=s / 2.0)
    return out


# ---------------------------------------------------------------- soil properties
def vg_theta(h_cm, theta_r, theta_s, alpha, n):
    """Water content at suction h (cm), van Genuchten (m = 1 - 1/n)."""
    if h_cm <= 0:
        return theta_s
    m = 1.0 - 1.0 / n
    return theta_r + (theta_s - theta_r) / (1.0 + (alpha * h_cm) ** n) ** m


def drainable_porosity_head(layers, drawdown_cm=CM_PER_FT):
    """Drainable porosity at the drawdown head, theta_s - theta(psi = drawdown),
    thickness-weighted over the top drawdown_cm (NRCS PPR650.1909, equation 1).

    layers: [(top_cm, bottom_cm, (theta_r, theta_s, alpha 1/cm, n)), ...]; the
    deepest layer with parameters is taken to continue down. None without layers.
    """
    layers = sorted((L for L in layers if L[2] is not None), key=lambda L: L[0])
    if not layers:
        return None
    total = 0.0
    for i, (top, bot, p) in enumerate(layers):
        t = 0.0 if i == 0 else max(top, 0.0)
        b = drawdown_cm if i == len(layers) - 1 else min(bot, drawdown_cm)
        if b <= t:
            continue
        tr, ts, a, n = p
        total += (ts - vg_theta(drawdown_cm, tr, ts, a, n)) * (b - t)
        if bot >= drawdown_cm:
            break
    return total / drawdown_cm


def drainable_porosity(layers, drawdown_cm=CM_PER_FT, step_cm=1.0):
    """Drainable porosity (cm/cm) of the top `drawdown_cm`, by 1 cm slices.

    The water-volume form of NEH 650-19's example spreadsheet, kept for
    comparison; the screen uses drainable_porosity_head.

    layers: [(top_cm, bottom_cm, (theta_r, theta_s, alpha 1/cm, n)), ...]. Water
    drained when the water table falls from the surface to drawdown_cm, summed in
    1 cm slices (suction = height above the water table), divided by drawdown_cm.
    None if the top of the soil has no parameters.
    """
    layers = sorted((L for L in layers if L[2] is not None), key=lambda L: L[0])
    if not layers:
        return None
    total, z = 0.0, 0.0
    while z < drawdown_cm - 1e-9:
        dz = min(step_cm, drawdown_cm - z)
        zc = z + dz / 2.0
        p = _layer_at(layers, zc)
        tr, ts, a, n = p
        total += (ts - vg_theta(drawdown_cm - zc, tr, ts, a, n)) * dz
        z += dz
    return total / drawdown_cm


def _layer_at(layers, depth_cm):
    for top, bot, p in layers:
        if top <= depth_cm < bot:
            return p
    return layers[0][2] if depth_cm < layers[0][0] else layers[-1][2]


def weighted_ksat(horizons, bottom_cm, factor=UMS_TO_FT_DAY):
    """Thickness-weighted Ksat (ft/day) from the surface to bottom_cm.

    horizons: [(top_cm, bottom_cm, ksat_um_s), ...]; horizons without Ksat are
    skipped, the deepest is taken to continue down to bottom_cm.
    """
    hz = sorted((h for h in horizons if h[2] is not None and h[1] > h[0]), key=lambda h: h[0])
    if not hz:
        return None
    s = w = 0.0
    for i, (top, bot, ks) in enumerate(hz):
        b = bottom_cm if i == len(hz) - 1 else min(bot, bottom_cm)
        th = max(0.0, b - max(top, 0.0))
        s += ks * th
        w += th
        if bot >= bottom_cm:
            break
    return s / w * factor if w > 0 else None


# ---------------------------------------------------------------- organic soils
# Setback (ft) by drain depth (ft) for organic soils: NRCS values in Minnesota
# BWSR, "Guidance for Determining Drainage Setbacks" (2013), Appendix 3.
# None stands for "more than 250 ft".
ORGANIC_SETBACKS = {
    "saprists": {2: 40, 3: 60, 4: 70, 5: 80},
    "hemists": {2: 150, 3: 200, 4: None, 5: None},
    "fibrists": {2: 200, 3: None, 4: None, 5: None},
}


def organic_setback(suborder, drain_ft):
    """(setback ft or None, note) for an organic soil from the NRCS/BWSR table.

    Interpolates between the tabulated drain depths (2 to 5 ft) and holds the end
    values beyond them. None with a note when the table gives more than 250 ft.
    """
    key = (suborder or "").strip().lower()
    tab = ORGANIC_SETBACKS.get(key)
    if tab is None:
        return None, "not an organic suborder"
    depths = sorted(tab)
    d = min(max(drain_ft, depths[0]), depths[-1])
    lo = max(x for x in depths if x <= d)
    hi = min(x for x in depths if x >= d)
    v_lo, v_hi = tab[lo], tab[hi]
    if v_lo is None or v_hi is None:
        return 250.0, "organic soil ({}): more than 250 ft, 250 ft used".format(key)
    if hi == lo:
        return float(v_lo), "organic soil ({}), NRCS table".format(key)
    return (v_lo + (v_hi - v_lo) * (d - lo) / (hi - lo),
            "organic soil ({}), NRCS table".format(key))


# ---------------------------------------------------------------- texture fallback
# Rosetta class averages (Schaap, Leij and van Genuchten 2001, J. Hydrology 251:
# 163-176), the Rosetta 1 texture-class model: theta_r, theta_s, log10(alpha 1/cm),
# log10(n), log10(Ks cm/day), as in the DRAINMOD Soil File and SSURGO drainage soil
# map plugins. Used when Rosetta can't be reached or a horizon has no bulk density.
ROSETTA_CLASS = {
    "clay": (0.098, 0.459, -1.825, 0.098, 1.169), "clay loam": (0.079, 0.442, -1.801, 0.151, 0.913),
    "loam": (0.061, 0.399, -1.954, 0.168, 1.081), "loamy sand": (0.049, 0.390, -1.459, 0.242, 2.022),
    "sand": (0.053, 0.375, -1.453, 0.502, 2.808), "sandy clay": (0.117, 0.385, -1.476, 0.082, 1.055),
    "sandy clay loam": (0.063, 0.384, -1.676, 0.124, 1.120),
    "sandy loam": (0.039, 0.387, -1.574, 0.161, 1.583),
    "silt": (0.050, 0.489, -2.182, 0.225, 1.641), "silt loam": (0.065, 0.439, -2.296, 0.221, 1.261),
    "silty clay": (0.111, 0.481, -1.790, 0.121, 0.983),
    "silty clay loam": (0.090, 0.482, -2.076, 0.182, 1.065),
}


def texture_class(sand, silt, clay):
    """USDA texture class from sand, silt and clay (%), normalised to 100."""
    total = sand + silt + clay
    if total <= 0:
        raise ValueError("sand + silt + clay must be > 0")
    sand, silt, clay = (100.0 * v / total for v in (sand, silt, clay))
    if silt + 1.5 * clay < 15:
        return "sand"
    if silt + 2 * clay < 30:
        return "loamy sand"
    if (7 <= clay < 20 and sand > 52) or (clay < 7 and silt < 50):
        return "sandy loam"
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return "loam"
    if silt >= 80 and clay < 12:
        return "silt"
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return "silt loam"
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return "sandy clay loam"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "clay loam"
    if 27 <= clay < 40 and sand <= 20:
        return "silty clay loam"
    if clay >= 35 and sand > 45:
        return "sandy clay"
    if clay >= 40 and silt >= 40:
        return "silty clay"
    return "clay"


def class_vg(sand, silt, clay):
    """((theta_r, theta_s, alpha 1/cm, n), Ks cm/day): Rosetta class average."""
    tr, ts, la, ln, lks = ROSETTA_CLASS[texture_class(sand, silt, clay)]
    return (tr, ts, 10 ** la, 10 ** ln), 10 ** lks


def vg_from_rosetta_row(p):
    """((theta_r, theta_s, alpha, n), Ks cm/day) from a Rosetta response row
    [theta_r, theta_s, log10 alpha, log10 n, log10 Ks, ...]; None if unusable."""
    try:
        tr, ts, la, ln, lks = (float(p[i]) for i in range(5))
    except (TypeError, ValueError, IndexError):
        return None
    if any(math.isnan(v) for v in (tr, ts, la, ln, lks)) or ln <= 0 or not 0 <= tr < ts <= 1:
        return None
    return (tr, ts, 10 ** la, 10 ** ln), 10 ** lks


# ---------------------------------------------------------------- one soil
MAX_LE_FT = 500.0          # NRCS PPR650.1909: lateral effect capped at 500 ft
MIN_COMP_PCT = 10          # components under 10 percent are left out


def soil_lateral_effect(comp, horizons, restrict_cm, props, opts):
    """Lateral effect of a drain in one soil component.

    comp: dict with compname, taxsuborder.
    horizons: [(top_cm, bottom_cm), ...] in depth order.
    restrict_cm: depth of the shallowest restrictive layer, or None.
    props: per horizon ((theta_r, theta_s, alpha, n), Ks cm/day) or None.
    opts: drain_ft, t_days, drawdown_ft, surface_in, re_ft, barrier_ft (default
          depth to the impermeable layer), max_le_ft.
    Returns dict: le_ft, k_ft_day, f, barrier_ft, method, note.
    """
    drain = opts["drain_ft"]
    cap = opts.get("max_le_ft", MAX_LE_FT)
    res = {"le_ft": None, "k_ft_day": None, "f": None, "barrier_ft": None,
           "method": "", "note": ""}
    org, note = organic_setback(comp.get("taxsuborder"), drain)
    if org is not None:
        res.update(le_ft=min(org, cap), method="NRCS organic soil table", note=note)
        return res
    barrier = opts["barrier_ft"]
    if restrict_cm is not None and restrict_cm / CM_PER_FT < barrier:
        barrier = restrict_cm / CM_PER_FT
    res["barrier_ft"] = barrier
    ks = [(h[0], h[1], p[1]) for h, p in zip(horizons, props) if p is not None]
    k = weighted_ksat(ks, barrier * CM_PER_FT, 1.0 / CM_PER_FT)          # cm/day -> ft/day
    layers = [(h[0], h[1], p[0]) for h, p in zip(horizons, props) if p is not None]
    f = drainable_porosity_head(layers, opts["drawdown_ft"] * CM_PER_FT)
    res.update(k_ft_day=k, f=f)
    r = lateral_effect(k, opts["t_days"], drain, barrier, f, opts["drawdown_ft"],
                       opts["surface_in"], opts["re_ft"])
    le = r["le"]
    if le is not None and le > cap:
        res["note"] = "capped at {:g} ft (calculated {:.0f} ft)".format(cap, le)
        le = cap
    else:
        res["note"] = r["note"]
    res.update(le_ft=le, method="NEH 650-19 van Schilfgaarde")
    return res


def mapunit_lateral_effect(components):
    """Map unit lateral effect: the highest of its components of 10 percent or more.

    components: [(comppct, result dict from soil_lateral_effect, compname), ...].
    Returns (le_ft or None, compname of the governing component).
    """
    best, who = None, ""
    for pct, res, name in components:
        if pct is None or pct < MIN_COMP_PCT or res.get("le_ft") is None:
            continue
        if best is None or res["le_ft"] > best:
            best, who = res["le_ft"], name
    return best, who
