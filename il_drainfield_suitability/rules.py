# -*- coding: utf-8 -*-
"""
Sizing, separation and setback rules for seepage beds taken from the
Illinois Private Sewage Disposal Code, 77 Ill. Adm. Code 905.

This module has no QGIS dependency so it can be unit-tested on its own.

Sources (check against the current code before relying on a result):
  * 905.55        Soil investigation is the design basis after Jan 1, 2014;
                  percolation tests are informational only.
  * 905.60(a)(7)  >= 2 ft between the bottom of the system and the limiting
                  layer; 3 ft for Design Groups I-VI or loading rates above
                  0.62 gal/sq ft/day.
  * 905.60(e)     Seepage bed bottom area = 1.5 x the area in Illustration H
                  Exhibit A or Illustration M Exhibit A.
  * App. A, Illustration A   Residential design flow, 200 gal/day/bedroom.
  * App. A, Illustration D   Minimum setbacks for a subsurface seepage system
                  (valid for clay, silt and loam soils only).
  * App. A, Illustration H Exhibit A   Gravel system size by perc time.
  * App. A, Illustration M Exhibit A   Loading rate by soil Design Group.
"""

import math
import re

GPD_PER_BEDROOM = 200.0          # Illustration A, single-family residence
SEEPAGE_BED_FACTOR = 1.5         # 905.60(e)
SEPARATION_SHALLOW_IN = 24.0     # 905.60(a)(7): 2 ft
SEPARATION_DEEP_IN = 36.0        # 905.60(a)(7): 3 ft
DEEP_SEPARATION_RATE = 0.62      # loading rates ABOVE this need 3 ft

# Illustration D, "Subsurface Seepage System" row (feet).
DEFAULT_SETBACKS_FT = {
    "wells": 75.0,          # well, cistern, or suction line from pump to well
    "water_lines": 25.0,    # pressure water supply line
    "surface_water": 25.0,  # lake, stream, in-ground swimming pool, other water
    "dwellings": 10.0,
    "property_line": 5.0,
    "drains": 10.0,         # artificial drain
}

# Illustration M, Exhibit A: Design Group -> (sq ft per bedroom, gal/sq ft/day).
# None = subsurface disposal not recommended.
DESIGN_GROUPS = {
    1: None,
    2: (200.0, 1.00),
    3: (220.0, 0.91),
    4: (240.0, 0.84),
    5: (265.0, 0.75),
    6: (290.0, 0.69),
    7: (325.0, 0.62),
    8: (385.0, 0.52),
    9: (445.0, 0.45),
    10: (500.0, 0.40),
    11: (740.0, 0.27),
    12: (1000.0, 0.20),
    13: None,
}

# Illustration H, Exhibit A (gravel system): upper bound of the time in
# minutes for the last 6 inches of water to fall -> (sq ft per bedroom,
# gal/sq ft/day). A time between rows uses the next slower (larger) row.
PERC_TABLE = [
    (60.0, 200.0, 1.00),
    (90.0, 210.0, 0.95),
    (120.0, 235.0, 0.85),
    (150.0, 265.0, 0.75),
    (180.0, 290.0, 0.69),
    (240.0, 320.0, 0.62),
    (300.0, 350.0, 0.57),
    (360.0, 385.0, 0.52),
]
PERC_MIN = 18.0
PERC_MAX = 360.0

# Setbacks in Illustration D apply to clay, silt and loam soils only.
SANDY_TEXTURES = (
    "sand", "coarse sand", "fine sand", "very fine sand",
    "loamy sand", "loamy coarse sand", "loamy fine sand",
    "loamy very fine sand",
)
COARSE_WORDS = ("gravel", "gravelly", "cobbl", "stone", "fragmental", "bedrock")

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7,
         "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12, "XIII": 13}

METHOD_GROUP = 0
METHOD_RATE = 1
METHOD_PERC = 2


class SoilRating(object):
    """Result of rating one soil map unit for a seepage bed."""

    def __init__(self):
        self.suitable = False
        self.reason = ""
        self.sqft_per_bedroom = None   # trench/field basis, before the 1.5x
        self.loading_rate = None       # gal/sq ft/day
        self.required_sep_in = None
        self.flags = []

    def __repr__(self):
        return ("SoilRating(suitable=%r, reason=%r, sqft_per_bedroom=%r, "
                "loading_rate=%r, required_sep_in=%r, flags=%r)" % (
                    self.suitable, self.reason, self.sqft_per_bedroom,
                    self.loading_rate, self.required_sep_in, self.flags))


def _is_blank(value):
    if value is None:
        return True
    try:
        # QVariant NULL from QGIS
        if hasattr(value, "isNull") and value.isNull():
            return True
    except Exception:
        pass
    return str(value).strip() == "" or str(value).strip().upper() == "NULL"


def parse_design_group(value):
    """Return an int 1-13 from values like 'VII', 7, '7', 'Group VII'.

    Returns 0 for 'NR' (not recommended) and None if unreadable."""
    if _is_blank(value):
        return None
    text = str(value).strip().upper()
    if text in ("NR", "N/R", "NOT RECOMMENDED"):
        return 0
    text = re.sub(r"^(DESIGN\s+)?GROUP\s*", "", text).strip()
    try:
        number = int(float(text))
        return number if 1 <= number <= 13 else None
    except ValueError:
        pass
    return ROMAN.get(text)


def to_float(value):
    if _is_blank(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def required_separation_in(loading_rate, design_group=None):
    """905.60(a)(7): 3 ft for Design Groups I-VI or rates above 0.62."""
    if design_group is not None and 1 <= design_group <= 6:
        return SEPARATION_DEEP_IN
    if loading_rate is not None and loading_rate > DEEP_SEPARATION_RATE + 1e-9:
        return SEPARATION_DEEP_IN
    return SEPARATION_SHALLOW_IN


def rate_soil(value, method):
    """Rate a soil unit from its design group, loading rate or perc time."""
    r = SoilRating()
    if method == METHOD_GROUP:
        group = parse_design_group(value)
        if group is None:
            r.reason = "Design group missing or unreadable (%s)" % value
            return r
        if group == 0 or DESIGN_GROUPS.get(group) is None:
            r.reason = "Design group %s: subsurface disposal not recommended" % value
            return r
        r.sqft_per_bedroom, r.loading_rate = DESIGN_GROUPS[group]
        r.required_sep_in = required_separation_in(r.loading_rate, group)
        if group in (9, 10):
            r.flags.append("Illus. M footnote: below minimum perc rate; confirm with health dept")
        r.suitable = True
        return r

    if method == METHOD_RATE:
        rate = to_float(value)
        if rate is None:
            r.reason = "Loading rate missing (%s)" % value
            return r
        if rate <= 0:
            r.reason = "Loading rate %.2f: not suitable for subsurface disposal" % rate
            return r
        r.loading_rate = rate
        r.sqft_per_bedroom = GPD_PER_BEDROOM / rate
        r.required_sep_in = required_separation_in(rate)
        r.suitable = True
        return r

    if method == METHOD_PERC:
        minutes = to_float(value)
        if minutes is None:
            r.reason = "Perc time missing (%s)" % value
            return r
        if minutes < PERC_MIN:
            r.reason = "Perc time %.0f min is under 18: too fast (unsuitable)" % minutes
            return r
        if minutes > PERC_MAX:
            r.reason = "Perc time %.0f min is over 360: too slow (unsuitable)" % minutes
            return r
        for upper, sqft, rate in PERC_TABLE:
            if minutes <= upper + 1e-9:
                r.sqft_per_bedroom, r.loading_rate = sqft, rate
                break
        r.required_sep_in = required_separation_in(r.loading_rate)
        r.flags.append("Perc data is informational only since 2014 (905.55); a soil investigation is required for design")
        r.suitable = True
        return r

    r.reason = "Unknown method"
    return r


def required_bed_area_sqft(rating, bedrooms=0, commercial_gpd=0.0, reserve_pct=0.0,
                          min_field_sqft=0.0):
    """Bottom area of a seepage bed in sq ft, including any reserve area.

    Residential: sq ft/bedroom x bedrooms x 1.5.
    Commercial/institutional (commercial_gpd > 0): gpd / rate x 1.5.
    min_field_sqft: a county minimum seepage area, applied to the field area
    before the 1.5 bed factor."""
    if not rating.suitable:
        return None
    if commercial_gpd and commercial_gpd > 0:
        base = commercial_gpd / rating.loading_rate
    else:
        base = rating.sqft_per_bedroom * max(int(bedrooms), 1)
    base = max(base, min_field_sqft or 0.0)
    return base * SEEPAGE_BED_FACTOR * (1.0 + max(reserve_pct, 0.0) / 100.0)


def depth_to_inches(value, units):
    """units: 0 = inches, 1 = feet, 2 = centimeters."""
    v = to_float(value)
    if v is None:
        return None
    return {0: v, 1: v * 12.0, 2: v / 2.54}.get(units, v)


def separation_needed(state_required_in, county_min_in=0.0):
    """Separation to use below the bed: the state's, or a county's if larger.

    Returns (required_in, raised_by_county)."""
    state = state_required_in or 0.0
    county = county_min_in or 0.0
    if county > state + 1e-9:
        return float(county), True
    return state_required_in, False


def check_separation(limit_depth_in, bed_bottom_in, required_in):
    """Return (ok, available_in). ok is None if depth is unknown."""
    if limit_depth_in is None:
        return None, None
    available = limit_depth_in - bed_bottom_in
    return available >= required_in - 1e-9, available


def is_sandy(texture):
    """True if a texture is outside the clay/silt/loam range Illustration D covers."""
    if _is_blank(texture):
        return False
    t = str(texture).strip().lower()
    t = re.sub(r"\s+", " ", t)
    if any(word in t for word in COARSE_WORDS):
        return True
    return t in SANDY_TEXTURES


def slope_pct_from_degrees(deg):
    return math.tan(math.radians(deg)) * 100.0
