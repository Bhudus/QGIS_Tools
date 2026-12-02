"""Septic soil ratings for Illinois, estimated from SSURGO.

No QGIS imports, so this module can be tested on its own.

The Illinois Private Sewage Disposal Code (77 Ill. Adm. Code 905, Appendix A,
Illustration M) assigns a loading rate to the most limiting soil layer from its
texture (Exhibit B rows 1-9) and its structure, moist consistence and parent
material (Exhibit B columns A-O). Each loading rate belongs to one Design Group
(Exhibit A). SSURGO does not describe structure and consistence reliably enough
to pick an Exhibit B column, so this module:

  1. finds the texture row of each horizon, which bounds the possible rates;
  2. estimates the rate from the horizon's saturated hydraulic conductivity
     (Ksat) and the permeability range of each Design Group in Exhibit A;
  3. keeps that estimate inside the range allowed for the texture row.

The result is a screening estimate. A soil classifier's field description sets
the real loading rate (905.55).
"""
import math
import re

# Exhibit B loading rates by texture row, gal/sq ft/day, columns A-O.
# None = N/A for that row; 0.0 = N/R (not recommended).
EXHIBIT_B = {
    1: [None] * 15,
    2: [1.00, 1.00, None, None, None, None, None, None, None, None, 1.00, None, None, None, None],
    3: [0.84, 0.91, None, None, None, None, None, None, None, None, 0.91, 0.84, None, None, None],
    4: [0.75, 0.75, None, 0.84, None, 0.69, None, 0.75, None, None, 0.84, 0.75, 0.69, 0.62, 0.52],
    5: [0.62, 0.69, 0.62, 0.75, 0.52, 0.45, 0.40, 0.62, 0.52, None, 0.62, 0.52, 0.45, 0.27, 0.0],
    6: [0.52, 0.52, 0.45, 0.62, 0.52, 0.40, 0.27, 0.52, 0.40, 0.27, 0.52, 0.45, 0.27, 0.0, 0.0],
    7: [None, None, 0.40, 0.45, 0.40, 0.27, 0.20, 0.40, 0.27, 0.20, None, 0.20, 0.0, 0.0, 0.0],
    8: [None, None, None, None, 0.20, None, None, None, 0.20, 0.0, None, None, 0.0, None, 0.0],
    9: [0.0] * 15,
}

# Exhibit A: Design Group -> (loading rate gal/sq ft/day, sq ft per bedroom).
DESIGN_GROUPS = [
    ("II", 1.00, 200), ("III", 0.91, 220), ("IV", 0.84, 240), ("V", 0.75, 265),
    ("VI", 0.69, 290), ("VII", 0.62, 325), ("VIII", 0.52, 385), ("IX", 0.45, 445),
    ("X", 0.40, 500), ("XI", 0.27, 740), ("XII", 0.20, 1000),
]
_GROUP_BY_RATE = {round(rate, 2): (name, sqft) for name, rate, sqft in DESIGN_GROUPS}

# Exhibit A permeability range of each Design Group, as Ksat in in/hr.
# Permeability classes: very rapid > 20, rapid 6-20, moderately rapid 2-6,
# moderate 0.6-2, moderately slow 0.2-0.6, slow 0.06-0.2, very slow < 0.06.
# A class split into "high"/"low" (or four parts for moderate) is divided
# evenly on a log scale.
def _log_split(lo, hi, parts):
    step = (math.log10(hi) - math.log10(lo)) / parts
    return [10 ** (math.log10(lo) + step * k) for k in range(1, parts)]

_MR = _log_split(2.0, 6.0, 2)       # moderately rapid: low | high
_MOD = _log_split(0.6, 2.0, 4)      # moderate: low | (moderate) | high | very high
_MS = _log_split(0.2, 0.6, 2)       # moderately slow: low | high

# (lower Ksat bound in/hr, design group or "NR"), checked from the top down.
KSAT_GROUPS = [
    (20.0, "NR"),        # very rapid: Design Group I, not recommended
    (6.0, "II"),         # rapid
    (_MR[0], "III"),     # moderately rapid, high
    (2.0, "IV"),         # moderately rapid, low
    (_MOD[2], "V"),      # moderate, very high
    (_MOD[1], "VI"),     # moderate, high
    (_MOD[0], "VII"),    # moderate
    (0.6, "VIII"),       # moderate, low
    (_MS[0], "IX"),      # moderately slow, high
    (0.2, "X"),          # moderately slow, low
    (0.06, "XI"),        # slow
    (0.0, "XII"),        # very slow
]
PERM_CLASS = [(20.0, "very rapid"), (6.0, "rapid"), (2.0, "moderately rapid"), (0.6, "moderate"),
              (0.2, "moderately slow"), (0.06, "slow"), (0.0, "very slow")]

UMS_TO_INHR = 0.141732  # 1 micrometre/second = 0.1417 inch/hour

# Exhibit B rows by texture. Gravelly classes are listed where the code names them.
_ROW_NAMES = {
    1: ["fragmental", "extremely gravelly sand", "very gravelly sand", "extremely gravelly coarse sand",
        "very gravelly coarse sand"],
    2: ["sand", "loamy coarse sand", "loamy sand", "gravelly sand", "coarse sand", "gravelly loamy sand",
        "gravelly coarse sand", "gravelly loamy coarse sand"],
    3: ["fine sand", "loamy fine sand", "coarse sandy loam"],
    4: ["sandy loam", "fine sandy loam", "gravelly sandy loam", "gravelly loam", "gravelly silt loam",
        "gravelly fine sandy loam", "gravelly coarse sandy loam"],
    5: ["loam", "silt loam", "very fine sandy loam", "sandy clay loam", "silt", "very fine sand",
        "loamy very fine sand", "gravelly clay loam"],
    8: ["sandy clay", "clay", "silty clay"],
    9: ["muck", "peat", "mucky peat", "peaty muck", "organic", "fragic", "lithic", "paralithic",
        "bedrock", "unweathered bedrock", "weathered bedrock", "cemented material", "indurated"],
}
_ROW_OF = {name: row for row, names in _ROW_NAMES.items() for name in names}
_CLAY_SPLIT = {"silty clay loam", "clay loam"}  # row 6 below 35% clay, row 7 at or above

# Rock-fragment and other modifiers dropped to reach the base texture class.
_MODIFIERS = re.compile(
    r"^(extremely|very)?\s*(gravelly|cobbly|stony|bouldery|channery|flaggy|cherty|shaly|slaty|"
    r"mucky|peaty|ashy|parachannery|paragravelly)\s+")
_GRAVELLY_STRONG = re.compile(r"^(extremely|very)\s+(gravelly|cobbly|stony|channery|flaggy|cherty|shaly)\s+")


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def texture_row(texdesc, clay=None):
    """Exhibit B row (1-9) for a SSURGO texture description, or None.

    Returns (row, base class used, note)."""
    t = _norm(texdesc)
    if not t:
        return None, None, None
    if t.startswith("stratified"):
        # e.g. "stratified sand to silt loam": rate on the finer end, which limits.
        parts = re.split(r"\s+to\s+", t.replace("stratified", "", 1).strip())
        rows = [texture_row(p, clay)[0] for p in parts]
        rows = [r for r in rows if r is not None]
        return (max(rows), parts[-1], "stratified; rated on the finer layer") if rows else (None, None, None)
    if t in _ROW_OF:
        return _ROW_OF[t], t, None
    if t in _CLAY_SPLIT:
        return _clay_row(clay), t, None if clay is not None else "clay % missing; assumed below 35%"
    note = None
    base = t
    if _GRAVELLY_STRONG.match(t):
        note = "very/extremely gravelly; rated as the gravelly class"
        base = _GRAVELLY_STRONG.sub("gravelly ", t)
        if base in _ROW_OF:
            row = _ROW_OF[base]
            # Very or extremely gravelly sands are row 1.
            if _norm(re.sub(r"^gravelly\s+", "", base)) in ("sand", "coarse sand", "loamy sand", "loamy coarse sand"):
                return 1, t, None
            return row, base, note
    stripped = base
    while _MODIFIERS.match(stripped):
        stripped = _MODIFIERS.sub("", stripped, count=1)
    if stripped in _ROW_OF:
        return _ROW_OF[stripped], stripped, note
    if stripped in _CLAY_SPLIT:
        return _clay_row(clay), stripped, note
    return None, None, "texture not in Exhibit B: " + t


def _clay_row(clay):
    return 7 if clay is not None and clay >= 35.0 else 6


def row_rates(row):
    """(min, max, has_nr) of the loading rates Exhibit B allows for a row."""
    cells = EXHIBIT_B.get(row) or []
    rates = [c for c in cells if c]
    has_nr = any(c == 0.0 for c in cells)
    if not rates:
        return None, None, has_nr
    return min(rates), max(rates), has_nr


def ksat_group(ksat_inhr):
    """Design group (or 'NR') whose Exhibit A permeability range holds a Ksat."""
    if ksat_inhr is None:
        return None
    for lower, group in KSAT_GROUPS:
        if ksat_inhr >= lower:
            return group
    return "XII"


def perm_class(ksat_inhr):
    if ksat_inhr is None:
        return None
    for lower, name in PERM_CLASS:
        if ksat_inhr >= lower:
            return name
    return "very slow"


def group_rate(group):
    for name, rate, _ in DESIGN_GROUPS:
        if name == group:
            return rate
    return None


def group_of_rate(rate):
    """(design group, sq ft per bedroom) for a loading rate; ('NR', None) for 0."""
    if not rate:
        return "NR", None
    return _GROUP_BY_RATE.get(round(rate, 2), (None, None))


def required_separation_in(rate, group):
    """905.60(a)(7): 3 ft for Design Groups I-VI or rates above 0.62, else 2 ft."""
    if group in ("I", "II", "III", "IV", "V", "VI") or (rate and rate > 0.62 + 1e-9):
        return 36.0
    return 24.0


class HorizonRating(object):
    def __init__(self, top_in, bot_in, name, texdesc):
        self.top_in, self.bot_in, self.name, self.texdesc = top_in, bot_in, name, texdesc
        self.row = None
        self.ksat_inhr = None
        self.rate = None          # 0.0 = not recommended
        self.range = (None, None)
        self.notes = []

    def label(self):
        return "%s %.0f-%.0f in" % (self.name or "horizon", self.top_in, self.bot_in)


def rate_horizon(top_cm, bot_cm, name, texdesc, clay, ksat_ums):
    """Estimated Exhibit B loading rate for one horizon."""
    h = HorizonRating(top_cm / 2.54, bot_cm / 2.54, name, texdesc)
    h.row, _, note = texture_row(texdesc, clay)
    if note:
        h.notes.append(note)
    if h.row is None and is_restrictive_name(name):
        h.row = 9
    h.ksat_inhr = None if ksat_ums is None else ksat_ums * UMS_TO_INHR
    if h.row is None:
        if h.ksat_inhr is None:
            h.notes.append("no texture or Ksat")
            return h
        h.notes.append("rated from Ksat only")
        g = ksat_group(h.ksat_inhr)
        h.rate = 0.0 if g == "NR" else group_rate(g)
        return h
    if h.row in (1, 9):
        h.rate = 0.0
        h.notes.append("Exhibit B row %d: not recommended" % h.row)
        return h
    lo, hi, has_nr = row_rates(h.row)
    h.range = (lo, hi)
    if h.ksat_inhr is None:
        h.rate = lo
        h.notes.append("no Ksat; lowest rate for the texture used")
        return h
    g = ksat_group(h.ksat_inhr)
    est = hi if g == "NR" else group_rate(g)
    if est > hi:
        h.rate = hi
    elif est < lo:
        h.rate = lo
        if has_nr:
            h.notes.append("Ksat below the texture's range; massive or firm material here is N/R")
    else:
        h.rate = _nearest_allowed(h.row, est)
    return h


def _nearest_allowed(row, rate):
    """Snap an estimate to a rate that actually appears in the row (never higher)."""
    allowed = sorted({c for c in EXHIBIT_B[row] if c})
    below = [a for a in allowed if a <= rate + 1e-9]
    return below[-1] if below else allowed[0]


# Horizon names that mark a barrier: bedrock (R, Cr), fragipan (x) and densic (d) layers.
_RESTRICTIVE_HZ = re.compile(r"^\d*(R|Cr)\b|^\d*[A-Z]+[a-z]*x|^\d*[A-Z]+[a-z]*d\b|^\d*Cd")


def is_restrictive_name(hzname):
    return bool(hzname) and bool(_RESTRICTIVE_HZ.search(hzname.strip()))


# Restrictive layer kinds in SSURGO that are a change of texture, not a barrier.
NOT_BARRIERS = ("Abrupt textural change", "Strongly contrasting textural stratification")


def limiting_layer(shwt_cm, restrictions, horizons):
    """Shallowest limiting layer: (depth in, what it is).

    shwt_cm: seasonal high water table depth (cm) or None.
    restrictions: [(depth cm, kind)].
    horizons: [(top cm, bottom cm, hzname, texdesc)] in depth order.
    """
    found = []
    if shwt_cm is not None:
        found.append((shwt_cm, "seasonal high water table"))
    for depth, kind in restrictions:
        if depth is not None and (kind or "") not in NOT_BARRIERS:
            found.append((depth, (kind or "restrictive layer").lower()))
    for top, bot, name, tex in horizons:
        if top is None:
            continue
        row = texture_row(tex)[0]
        organic = row == 9 and _norm(tex) in ("muck", "peat", "mucky peat", "peaty muck", "organic")
        if organic and (bot or top) - top < 20:
            continue  # thin litter or muck at the surface
        if is_restrictive_name(name) or row == 9:
            found.append((top, "%s horizon (%s)" % (name or "restrictive", tex or "no texture")))
            break
    if not found:
        return None, None
    depth, what = min(found, key=lambda f: f[0])
    return depth / 2.54, what


def most_limiting(rated, bed_in, zone_in, limit_in=None):
    """Lowest-rate horizon from the bed bottom down zone_in inches (or to the limiting layer)."""
    bottom = bed_in + zone_in
    if limit_in is not None:
        bottom = min(bottom, max(limit_in, bed_in + 0.1))
    zone = [h for h in rated if h.rate is not None and h.top_in < bottom and h.bot_in > bed_in]
    if not zone:
        below = [h for h in rated if h.rate is not None and h.bot_in > bed_in]
        zone = below[:1] or [h for h in rated if h.rate is not None][-1:]
    if not zone:
        return None
    return min(zone, key=lambda h: (h.rate, h.top_in))
