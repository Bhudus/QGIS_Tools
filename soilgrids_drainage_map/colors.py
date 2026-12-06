"""Color schemes for soil maps ("Color soils by").

Shared by SSURGO drainage soil map, SoilGrids drainage soil map and the Drain
spacing recalculator. plan() works out the categories without QGIS, so it can
be tested; apply() builds the QGIS renderer from them.

- Distinct soils: every soil (or zone) its own shade from the QGIS "Greens"
  color ramp. Shades are spread so soils next to each other in the list don't
  get neighboring shades.
- Drainage class: SSURGO drainage classes, dry tan to wet dark blue.
- Drain spacing: graduated blues, darker for narrower spacing (more drain).
- Texture above the drains: sands yellow, loams brown, silts olive, clays
  red to violet.
"""

DISTINCT, DRAINAGE, SPACING, TEXTURE = range(4)
SCHEME_NAMES = {
    DISTINCT: "Distinct soils (QGIS Greens ramp)",
    DRAINAGE: "Drainage class",
    SPACING: "Drain spacing",
    TEXTURE: "Texture above the drains",
}

DRAINAGE_COLORS = [
    ("Excessively drained", "#e9c46a"),
    ("Somewhat excessively drained", "#d9d27a"),
    ("Well drained", "#a7c47a"),
    ("Moderately well drained", "#6fae8f"),
    ("Somewhat poorly drained", "#4a90b8"),
    ("Poorly drained", "#2d6aa6"),
    ("Very poorly drained", "#1b3f73"),
    ("Subaqueous", "#0f2a4d"),
]

TEXTURE_COLORS = [
    ("sand", "#f2dc8b"),
    ("loamy sand", "#ecd27f"),
    ("sandy loam", "#d9b56a"),
    ("loam", "#b98a55"),
    ("silt loam", "#a9a76a"),
    ("silt", "#969a5c"),
    ("sandy clay loam", "#d08f62"),
    ("clay loam", "#c47b5a"),
    ("silty clay loam", "#b56f5c"),
    ("sandy clay", "#a24d4d"),
    ("silty clay", "#8f4a5e"),
    ("clay", "#7a3f6b"),
]

# Narrow (dark) to wide (light).
SPACING_BLUES = ["#0c447c", "#185fa5", "#378add", "#85b7eb", "#b5d4f4", "#e6f1fb"]

# ColorBrewer Greens, the same colors as QGIS's "Greens" ramp, used if that ramp is missing.
GREENS = ["#f7fcf5", "#e5f5e0", "#c7e9c0", "#a1d99b", "#74c476", "#41ab5d", "#238b45", "#006d2c", "#00441b"]

NO_DATA = "#c8c8c8"


def greens_positions(n):
    """Positions along the Greens ramp (0 to 1) for n soils, spread so that
    soils next to each other in the list get clearly different shades. The
    palest end is skipped so no soil is nearly white."""
    if n <= 0:
        return []
    if n == 1:
        return [0.6]
    return [0.15 + 0.85 * ((i * 0.6180339887) % 1.0) for i in range(n)]


def greens_hex(t):
    """Color at position t (0 to 1) of the ColorBrewer Greens ramp."""
    t = min(max(t, 0.0), 1.0) * (len(GREENS) - 1)
    i = min(int(t), len(GREENS) - 2)
    f = t - i
    a, b = GREENS[i], GREENS[i + 1]
    rgb = [round(int(a[k:k + 2], 16) * (1 - f) + int(b[k:k + 2], 16) * f) for k in (1, 3, 5)]
    return "#" + "".join(f"{v:02x}" for v in rgb)


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def spacing_classes(values, max_classes=6):
    """Split the distinct spacings into up to max_classes ranges, (low, high)."""
    vals = sorted({int(v) for v in values if v is not None})
    if not vals:
        return []
    k = min(max_classes, len(vals))
    groups = [vals[round(i * len(vals) / k):round((i + 1) * len(vals) / k)] for i in range(k)]
    return [(g[0], g[-1]) for g in groups if g]


def plan(scheme, values, name_field, spacing_field, unit, label_for=None):
    """Categories for a scheme.

    values: field name -> list of the layer's values in that field.
    name_field: soil name field ("muname" or "soil"); spacing_field and unit
        ("ft" or "m") for the spacing scheme. label_for: optional function
        giving the legend text for a soil name (distinct scheme).
    Returns (class attribute or expression, [(value, legend, color)], note).
    A color is "#rrggbb", or ("greens", t) for a position on the Greens ramp.
    If the layer lacks the field a scheme needs, it falls back to distinct
    soils and note says why.
    """
    note = None
    if scheme == DRAINAGE and "drainage" not in values:
        scheme, note = DISTINCT, "this layer has no drainage class field; colored by distinct soils"
    if scheme == TEXTURE and "tex_above" not in values:
        scheme, note = DISTINCT, "this layer has no tex_above field; colored by distinct soils"
    if scheme == SPACING and (not spacing_field or spacing_field not in values):
        scheme, note = DISTINCT, "this layer has no drain spacing field; colored by distinct soils"

    if scheme == DRAINAGE:
        present = {v for v in values["drainage"] if v not in (None, "")}
        cats = [(name, name, color) for name, color in DRAINAGE_COLORS if name in present]
        known = {name for name, _ in DRAINAGE_COLORS}
        cats += [(v, v, NO_DATA) for v in sorted(present - known)]
        if any(v in (None, "") for v in values["drainage"]):
            cats.append(("", "No drainage class", NO_DATA))
        return "coalesce(\"drainage\", '')", cats, note

    if scheme == TEXTURE:
        present = {v for v in values["tex_above"] if v not in (None, "")}
        cats = [(name, name, color) for name, color in TEXTURE_COLORS if name in present]
        known = {name for name, _ in TEXTURE_COLORS}
        cats += [(v, v, NO_DATA) for v in sorted(present - known)]
        if any(v in (None, "") for v in values["tex_above"]):
            cats.append(("", "No texture data", NO_DATA))
        return "coalesce(\"tex_above\", '')", cats, note

    if scheme == SPACING:
        ranges = spacing_classes(values[spacing_field])
        field = _quote(spacing_field)
        parts, cats = [f"CASE WHEN {field} IS NULL THEN 'none'"], []
        for i, (lo, hi) in enumerate(ranges):
            label = f"{lo} {unit}" if lo == hi else f"{lo}–{hi} {unit}"
            parts.append(f"WHEN {field} <= {hi} THEN '{label}'")
            # Spread the classes over the whole blue ramp, darkest = narrowest.
            idx = 0 if len(ranges) == 1 else round(i * (len(SPACING_BLUES) - 1) / (len(ranges) - 1))
            cats.append((label, label, SPACING_BLUES[idx]))
        if any(v is None for v in values[spacing_field]):
            cats.append(("none", "No spacing", NO_DATA))
        return " ".join(parts) + " END", cats, note

    names = sorted({str(v) for v in values.get(name_field, []) if v not in (None, "")})
    cats = [(n, label_for(n) if label_for else n, ("greens", t))
            for n, t in zip(names, greens_positions(len(names)))]
    return name_field, cats, note


def apply(layer, scheme, name_field, spacing_field, unit, label_for=None, opacity=0.85):
    """Set a categorized renderer on a QGIS vector layer. Returns the fallback note, if any."""
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsStyle, QgsSymbol)
    from qgis.PyQt.QtGui import QColor

    fields = layer.fields().names()
    wanted = {name_field, spacing_field, "drainage", "tex_above"} & set(fields)
    values = {f: [] for f in wanted}
    for feat in layer.getFeatures():
        for f in wanted:
            v = feat[f]
            values[f].append(None if v is None or (hasattr(v, "isNull") and v.isNull()) else v)
    attr, cats, note = plan(scheme, values, name_field, spacing_field, unit, label_for)

    ramp = None
    try:
        ramp = QgsStyle.defaultStyle().colorRamp("Greens")
    except Exception:
        ramp = None
    categories = []
    for value, legend, color in cats:
        symbol = QgsSymbol.defaultSymbol(layer.geometryType())
        if isinstance(color, tuple):
            qc = ramp.color(color[1]) if ramp is not None else QColor(greens_hex(color[1]))
        else:
            qc = QColor(color)
        symbol.setColor(qc)
        symbol.setOpacity(opacity)
        categories.append(QgsRendererCategory(value, symbol, legend))
    layer.setRenderer(QgsCategorizedSymbolRenderer(attr, categories))
    return note
