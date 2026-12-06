# -*- coding: utf-8 -*-
"""
Styling for the Boundary Contours outputs.

* DEM layers (clipped DEM, filled / smoothed DEM) are colored with the same
  schemes as the Depressions and Laylines plugin: Hypsometric (green on low
  ground through yellow and tan to brown on high ground, the default), Greens,
  or Tan / brown. The colors span the 2nd to 98th percentile of the field's
  elevations, so odd edge cells don't wash out the field. Two stretches:
    - Exaggerated (default): stops at evenly spaced percentiles (histogram
      equalization), so each color covers about the same area and even a few
      inches of relief stand out;
    - Linear: evenly spaced from the 2nd to the 98th percentile, exactly as
      Depressions and Laylines does it.
* The hillshade is drawn in grey with Multiply blending at 45%, as in
  Depressions and Laylines, so the DEM colors show through it.
* Layer order: contours on top, hillshade below them, then the colored DEM.

The pure-numpy part (exaggerated_stops) can be tested without QGIS.
"""

import numpy as np

# DEM color schemes, as in Depressions and Laylines: (position 0..1, color)
SCHEME_NAMES = [
    "Hypsometric (green - yellow - brown)",
    "Greens",
    "Tan / brown",
    "Don't color the DEM",
]
SCHEME_STOPS = [
    [(0.0, "#2f7a3e"), (0.25, "#8fbf5a"), (0.5, "#ece39b"), (0.75, "#d6a35c"), (1.0, "#8a5629")],
    # QGIS's built-in "Greens" (ColorBrewer); used if the style database lacks it
    [(i / 8.0, c) for i, c in enumerate(
        ["#f7fcf5", "#e5f5e0", "#c7e9c0", "#a1d99b", "#74c476",
         "#41ab5d", "#238b45", "#006d2c", "#00441b"])],
    [(0.0, "#f6eedf"), (0.35, "#dcc196"), (0.7, "#a8743f"), (1.0, "#5e3b1c")],
]
NO_COLOR = 3
STRETCH_NAMES = [
    "Exaggerated: each color covers about the same area",
    "Linear, 2nd to 98th percentile (as Depressions and Laylines)",
]
HILLSHADE_OPACITY = 0.45


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def scheme_color_fn(scheme):
    """Function t (0..1) -> (r, g, b) for a scheme index."""
    stops = [(float(t), _hex_to_rgb(h)) for t, h in SCHEME_STOPS[scheme]]

    def color(t):
        t = min(max(t, 0.0), 1.0)
        for (t0, a), (t1, b) in zip(stops, stops[1:]):
            if t <= t1:
                f = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
                return tuple(int(round(a[k] + (b[k] - a[k]) * f)) for k in range(3))
        return stops[-1][1]
    return color


def exaggerated_stops(values, scheme=0, stretch=0, color_fn=None,
                      low_pct=2.0, high_pct=98.0):
    """
    Return [(elevation, (r, g, b)), ...] for an interpolated color ramp over
    the 2nd..98th percentile of `values`.
      stretch 0 (exaggerated): 24 stops at evenly spaced percentiles;
      stretch 1 (linear): 9 stops evenly spaced in elevation.
    Stop elevations are strictly increasing; flat stretches are nudged apart.
    Returns [] if there are not enough valid values.
    """
    color_fn = color_fn or scheme_color_fn(scheme)
    v = np.asarray(values, dtype=np.float64).ravel()
    v = v[np.isfinite(v)]
    if v.size < 2:
        return []
    if stretch == 1:
        n_stops = 9
        lo, hi = np.percentile(v, [low_pct, high_pct])
        levels = np.linspace(lo, hi, n_stops)
    else:
        n_stops = 24
        levels = np.percentile(v, np.linspace(low_pct, high_pct, n_stops))
    span = float(levels[-1] - levels[0])
    if span <= 0:  # perfectly flat
        span = max(abs(float(levels[0])) * 1e-6, 1e-6)
        levels = levels[0] + np.linspace(0.0, span, n_stops)
    eps = span * 1e-6
    for i in range(1, len(levels)):
        if levels[i] <= levels[i - 1]:
            levels[i] = levels[i - 1] + eps
    return [
        (float(lv), color_fn(i / (n_stops - 1)))
        for i, lv in enumerate(levels)
    ]


def label_decimals(span):
    """Sensible number of decimals for legend labels, given the elevation range."""
    if span >= 100:
        return 0
    if span >= 10:
        return 1
    return 2


# ---------------------------------------------------------------- QGIS part
try:
    from qgis.PyQt.QtGui import QColor, QPainter
    from qgis.core import (
        QgsColorRampShader,
        QgsProcessingLayerPostProcessorInterface,
        QgsProject,
        QgsRasterShader,
        QgsSingleBandGrayRenderer,
        QgsSingleBandPseudoColorRenderer,
    )
    _HAVE_QGIS = True
except Exception:  # allows testing exaggerated_stops without QGIS
    _HAVE_QGIS = False


# Layer ids of this run's outputs, by role, for arranging the layer order
RUN_LAYERS = {}
_KEEP = []  # post-processors must stay referenced until QGIS calls them


def new_run():
    RUN_LAYERS.clear()


def keep(post_processor):
    """QGIS does not take ownership of post-processors, so keep them alive.
    Only recent ones are kept (a model may run the tool several times before
    its layers are loaded and styled)."""
    _KEEP.append(post_processor)
    del _KEEP[:-100]
    return post_processor


def _enum_attr(*candidates):
    for obj, name in candidates:
        val = obj
        try:
            for part in name.split("."):
                val = getattr(val, part)
            return val
        except AttributeError:
            continue
    raise AttributeError(candidates)


def _sample_values(layer, max_cells=1_000_000):
    """Read the raster (downsampled if large) as a numpy array of valid values."""
    from osgeo import gdal
    ds = gdal.Open(layer.source())
    if ds is None:
        return np.array([])
    b = ds.GetRasterBand(1)
    nx, ny = ds.RasterXSize, ds.RasterYSize
    f = max(1.0, (nx * ny / float(max_cells)) ** 0.5)
    bx, by = max(1, int(nx / f)), max(1, int(ny / f))
    arr = b.ReadAsArray(0, 0, nx, ny, buf_xsize=bx, buf_ysize=by).astype(np.float64)
    nd = b.GetNoDataValue()
    ok = np.isfinite(arr)
    if nd is not None:
        ok &= arr != nd
    return arr[ok]


def _qgis_color_fn(scheme):
    """Use QGIS's own "Greens" ramp when available, like Depressions and Laylines."""
    if scheme == 1:
        try:
            from qgis.core import QgsStyle
            ramp = QgsStyle.defaultStyle().colorRamp("Greens")
            if ramp is not None:
                def color(t):
                    c = ramp.color(t)
                    return (c.red(), c.green(), c.blue())
                return color
        except Exception:
            pass
    return scheme_color_fn(scheme)


def style_exaggerated_dem(layer, scheme=0, stretch=0):
    if scheme == NO_COLOR:
        return
    stops = exaggerated_stops(_sample_values(layer), scheme, stretch,
                              color_fn=_qgis_color_fn(scheme))
    if not stops:
        return
    span = stops[-1][0] - stops[0][0]
    dec = label_decimals(span)
    shader = QgsColorRampShader()
    try:
        shader.setColorRampType(_enum_attr(
            (QgsColorRampShader, "Interpolated"),
            (QgsColorRampShader, "Type.Interpolated"),
        ))
    except AttributeError:
        pass  # interpolated is the default
    items = []
    for i, (val, rgb) in enumerate(stops):
        # Linear: label every stop. Exaggerated: every 4th and the ends.
        show = stretch == 1 or i % 4 == 0 or i == len(stops) - 1
        lab = "{:.{d}f}".format(val, d=dec) if show else ""
        items.append(QgsColorRampShader.ColorRampItem(val, QColor(*rgb), lab))
    shader.setColorRampItemList(items)
    shader.setMinimumValue(stops[0][0])
    shader.setMaximumValue(stops[-1][0])
    try:
        shader.setClip(False)  # values beyond the ends keep the end colors
    except AttributeError:
        pass
    rshader = QgsRasterShader()
    rshader.setRasterShaderFunction(shader)
    renderer = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, rshader)
    renderer.setClassificationMin(stops[0][0])
    renderer.setClassificationMax(stops[-1][0])
    layer.setRenderer(renderer)
    layer.triggerRepaint()
    _refresh_legend(layer)


def _refresh_legend(layer):
    try:
        from qgis.utils import iface
        if iface is not None:
            iface.layerTreeView().refreshLayerSymbology(layer.id())
    except Exception:
        pass


def style_hillshade(layer, opacity=HILLSHADE_OPACITY):
    renderer = QgsSingleBandGrayRenderer(layer.dataProvider(), 1)
    try:
        from qgis.core import QgsContrastEnhancement
        ce = QgsContrastEnhancement(layer.dataProvider().dataType(1))
        ce.setContrastEnhancementAlgorithm(_enum_attr(
            (QgsContrastEnhancement, "StretchToMinimumMaximum"),
            (QgsContrastEnhancement, "ContrastEnhancementAlgorithm.StretchToMinimumMaximum"),
        ))
        ce.setMinimumValue(0)
        ce.setMaximumValue(255)
        renderer.setContrastEnhancement(ce)
    except Exception:
        pass
    renderer.setOpacity(opacity)
    layer.setRenderer(renderer)
    layer.setBlendMode(_enum_attr(
        (QPainter, "CompositionMode_Multiply"),
        (QPainter, "CompositionMode.CompositionMode_Multiply"),
    ))
    layer.triggerRepaint()


def arrange_layers(project=None):
    """Order this run's outputs: contours, hillshade, clipped DEM, filled DEM
    (top to bottom), together at the position of the highest of them."""
    project = project or QgsProject.instance()
    root = project.layerTreeRoot()
    order = ["contours", "hillshade", "dem", "surface"]
    nodes = [root.findLayer(RUN_LAYERS[r]) for r in order if RUN_LAYERS.get(r)]
    nodes = [n for n in nodes if n is not None]
    if len(nodes) < 2:
        return
    parent = nodes[0].parent()
    siblings = [n for n in nodes if n.parent() is parent]
    if len(siblings) != len(nodes):
        parent = root  # outputs ended up in different groups: gather at top level
        index = 0
    else:
        index = min(parent.children().index(n) for n in nodes)
    # Insert the copies first, then remove the originals: QGIS drops a layer
    # from the project when its last layer-tree node is removed.
    clones = [n.clone() for n in nodes]
    for k, c in enumerate(clones):
        parent.insertChildNode(index + k, c)
    for n in nodes:
        n.parent().removeChildNode(n)


if _HAVE_QGIS:
    class RasterStylePostProcessor(QgsProcessingLayerPostProcessorInterface):
        """role: 'dem' / 'surface' (exaggerated ramp) or 'hillshade'."""

        def __init__(self, role, apply_style=True, scheme=0, stretch=0):
            super().__init__()
            self.role = role
            self.apply_style = apply_style
            self.scheme = scheme
            self.stretch = stretch

        def postProcessLayer(self, layer, context, feedback):
            if layer is None or not layer.isValid():
                return
            RUN_LAYERS[self.role] = layer.id()
            try:
                if self.apply_style:
                    if self.role == "hillshade":
                        style_hillshade(layer)
                    else:
                        style_exaggerated_dem(layer, self.scheme, self.stretch)
                arrange_layers(context.project())
            except Exception as e:
                if feedback:
                    feedback.reportError("Styling {} failed: {}".format(layer.name(), e))
