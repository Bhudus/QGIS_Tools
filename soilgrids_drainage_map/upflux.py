"""Subirrigation water levels from soil properties, after USDA-NRCS NEH Part 624, Chapter 10.

NEH 624-10 (Water Table Control) sets the two subirrigation water levels:

- Water level over the drains: held below the crop's effective root zone plus
  a safety zone (at least 6 in; 9 to 12 in preferred). Examples 10-2 and 10-4
  use a 12 in effective root zone and a 9 in safety zone, i.e. 21 in deep.
- Lowest water table midway between drains: the effective root zone plus the
  depth below it from which the soil can still move water up to the root zone
  at the peak ET rate. The handbook reads that depth from upward-flux curves
  for 11 soils (Figure 10-33).

Here the upward-flux depth is calculated for any soil from its hydraulic
properties, the way those curves are made: steady upward flow q from the
water table, dz = dh / (1 + q / K(h)), integrated from the water table
(suction h = 0) up to the root zone, where the roots hold the suction at
15,000 cm (wilting point) at most. The deepest water table from which flow q
still reaches the root zone is the supply depth. Layers are followed as the
water rises through them.

K(h) is van Genuchten-Mualem with Rosetta 3's unsaturated parameters K0 and
L (Schaap and Leij 2000), which fit unsaturated conductivity much better than
Ksat with L = 0.5. Rosetta 3 class averages are used when the Rosetta service
does not supply them. No QGIS imports.
"""
import math

H_ROOT_CM = 15000.0  # suction limit in the root zone (wilting point)

# Rosetta 3 (sand, silt, clay, bulk density) parameters for a representative
# texture of each USDA class: log10(alpha 1/cm), log10(n), log10(K0 cm/day), L.
CLASS_PARAMS = {
    "sand": (-1.506, 0.425, 1.277, -0.868),
    "loamy sand": (-1.627, 0.257, 1.059, -0.791),
    "sandy loam": (-1.810, 0.170, 0.696, -0.766),
    "loam": (-2.104, 0.151, 0.217, -0.434),
    "silt loam": (-2.371, 0.180, 0.001, 0.152),
    "silt": (-2.439, 0.214, 0.065, 0.496),
    "sandy clay loam": (-1.848, 0.127, 0.430, -1.144),
    "clay loam": (-2.115, 0.128, 0.043, -0.660),
    "silty clay loam": (-2.340, 0.147, -0.168, -0.138),
    "sandy clay": (-1.841, 0.106, 0.316, -1.560),
    "silty clay": (-2.221, 0.127, -0.122, -0.494),
    "clay": (-1.985, 0.101, 0.077, -1.403),
}


def class_params(texture_class):
    """(alpha 1/cm, n, K0 cm/day, L) for a USDA texture class."""
    la, ln, lko, L = CLASS_PARAMS[texture_class]
    return (10 ** la, 10 ** ln, 10 ** lko, L)


def k_unsat(h_cm, params):
    """Unsaturated conductivity (cm/day) at suction h (cm), van Genuchten-Mualem."""
    alpha, n, k0, L = params
    m = 1.0 - 1.0 / n
    se = (1.0 + (alpha * h_cm) ** n) ** (-m)
    if se <= 0.0:
        return 0.0
    inner = 1.0 - se ** (1.0 / m)
    return k0 * se ** L * (1.0 - max(inner, 0.0) ** m) ** 2


# Suction steps, log-spaced from 0.1 cm to the root-zone limit.
_H_STEPS = [0.0] + [10 ** (x / 100.0) for x in range(-100, int(100 * math.log10(H_ROOT_CM)) + 1)]


def _reaches(q, wt_depth, root_cm, layers):
    """True if steady flux q from a water table at wt_depth (cm) reaches root_cm."""
    need = wt_depth - root_cm
    if need <= 0:
        return True
    z = 0.0  # height above the water table
    for h0, h1 in zip(_H_STEPS, _H_STEPS[1:]):
        depth = wt_depth - z
        params = _layer_at(layers, depth)
        k = k_unsat(0.5 * (h0 + h1), params)
        z += (h1 - h0) / (1.0 + q / max(k, 1e-30))
        if z >= need:
            return True
    return False


def _layer_at(layers, depth_cm):
    for top, bot, params in layers:
        if top <= depth_cm < bot:
            return params
    return layers[0][2] if depth_cm < layers[0][0] else layers[-1][2]


def supply_depth_cm(layers, root_cm, q_cm_day, max_cm=500.0):
    """Deepest water table, below the effective root zone, that still supplies q.

    layers: [(top_cm, bottom_cm, (alpha, n, K0, L)), ...] sorted by depth; the
        deepest layer is assumed to continue below its bottom.
    root_cm: depth of the bottom of the effective root zone.
    q_cm_day: peak ET rate to be supplied.
    Returns the depth below the effective root zone in cm (0 if the soil can't
    supply q even with the water table right below the root zone), or None
    with no layers.
    """
    layers = sorted((L for L in layers if L[2] is not None), key=lambda L: L[0])
    if not layers or q_cm_day <= 0:
        return None
    lo, hi = 0.0, max_cm
    if _reaches(q_cm_day, root_cm + hi, root_cm, layers):
        return hi
    if not _reaches(q_cm_day, root_cm + 0.5, root_cm, layers):
        return 0.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if _reaches(q_cm_day, root_cm + mid, root_cm, layers):
            lo = mid
        else:
            hi = mid
        if hi - lo < 0.1:
            break
    return lo


def water_levels(drain_depth_cm, root_cm, safety_cm, supply_cm):
    """Subirrigation heights above the drain (cm), per NEH 624-10.

    Returns (hw, hm, note): hw is the water level held over the drains, hm the
    lowest mid-drain water table. hm is None, with a note, when the soil can't
    supply the ET rate from below the safety zone (no allowable sag).
    """
    hw = drain_depth_cm - (root_cm + safety_cm)
    if supply_cm is None:
        return hw, None, "no soil data"
    if supply_cm <= safety_cm:
        return hw, None, "the soil can't supply the ET rate from below the safety zone"
    hm = drain_depth_cm - (root_cm + supply_cm)
    if hm < 0:
        return hw, 0.0, "the water table could drop to drain level midway between drains"
    return hw, hm, None
