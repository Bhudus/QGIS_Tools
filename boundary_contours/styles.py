# -*- coding: utf-8 -*-
"""
Styling for the Boundary Contours outputs.

* DEM layers (clipped DEM, filled / smoothed DEM) get an "exaggerated" color
  ramp: the colors are spread over the DEM's own elevations by percentile
  (histogram equalization), not evenly from min to max. Each color band then
  covers about the same area, so even a few inches of relief on a flat field
  show up strongly. The 1st and 99th percentiles are the ends of the ramp, so
  a few very high or low cells don't flatten the colors for the rest.
* The hillshade is drawn in grey with Multiply blending, so the color ramp
  shows through it.
* Layer order: contours on top, hillshade below them, then the colored DEM.

The pure-numpy part (exaggerated_stops) can be tested without QGIS.
"""

import numpy as np

# Low (wet) -> high (dry): blue, cyan, green, yellow, orange, red, dark red.
EXAGGERATED_COLORS = [
    "#2c7bb6", "#00a6ca", "#00ccbc", "#90eb9d", "#ffff8c",
    "#f9d057", "#f29e2e", "#e76818", "#d7191c", "#8b1a1a",
]


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _interp_color(colors, t):
    """Color at position t (0..1) along a list of hex colors."""
    rgb = [_hex_to_rgb(c) for c in colors]
    x = t * (len(rgb) - 1)
    i = min(int(x), len(rgb) - 2)
    f = x - i
    a, b = rgb[i], rgb[i + 1]
    return tuple(int(round(a[k] + (b[k] - a[k]) * f)) for k in range(3))


def exaggerated_stops(values, n_stops=24, colors=EXAGGERATED_COLORS, low_pct=1.0, high_pct=99.0):
    """
    Return [(elevation, (r, g, b)), ...] for an interpolated color ramp whose
    stops sit at evenly spaced percentiles of `values` (histogram equalization).
    Stop elevations are strictly increasing; flat stretches are nudged apart.
    Returns [] if there are not enough valid values.
    """
    v = np.asarray(values, dtype=np.float64).ravel()
    v = v[np.isfinite(v)]
    if v.size < 2:
        return []
    pcts = np.linspace(low_pct, high_pct, n_stops)
    levels = np.percentile(v, pcts)
    span = float(levels[-1] - levels[0])
    if span <= 0:  # perfectly flat
        span = max(abs(float(levels[0])) * 1e-6, 1e-6)
        levels = levels[0] + np.linspace(0.0, span, n_stops)
    eps = span * 1e-6
    for i in range(1, len(levels)):
        if levels[i] <= levels[i - 1]:
            levels[i] = levels[i - 1] + eps
    return [
        (float(lv), _interp_color(colors, i / (n_stops - 1)))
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


def style_exaggerated_dem(layer):
    stops = exaggerated_stops(_sample_values(layer))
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
        # Label every 4th stop and the ends, to keep the legend short
        lab = "{:.{d}f}".format(val, d=dec) if (i % 4 == 0 or i == len(stops) - 1) else ""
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


def style_hillshade(layer, opacity=0.6):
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

        def __init__(self, role, apply_style=True):
            super().__init__()
            self.role = role
            self.apply_style = apply_style

        def postProcessLayer(self, layer, context, feedback):
            if layer is None or not layer.isValid():
                return
            RUN_LAYERS[self.role] = layer.id()
            try:
                if self.apply_style:
                    if self.role == "hillshade":
                        style_hillshade(layer)
                    else:
                        style_exaggerated_dem(layer)
                arrange_layers(context.project())
            except Exception as e:
                if feedback:
                    feedback.reportError("Styling {} failed: {}".format(layer.name(), e))
