# -*- coding: utf-8 -*-
"""Reading, writing, units and reports shared by the tools."""
import base64
import math

import numpy as np
from osgeo import gdal, ogr, osr
from qgis.PyQt.QtCore import QBuffer, QByteArray
from qgis.PyQt.QtGui import QColor, QImage
from qgis.core import (
    Qgis, QgsColorRampShader, QgsCoordinateReferenceSystem,
    QgsCoordinateTransform, QgsField, QgsGeometry, QgsProcessingAlgorithm,
    QgsGradientColorRamp, QgsGradientStop, QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterNumber, QgsRasterShader,
    QgsSingleBandPseudoColorRenderer, QgsUnitTypes)

FT = 0.3048
YD3 = 0.9144 ** 3
ACRE = 4046.8564224
NODATA = -9999.0
MAX_CELLS = 1500000
V_NAMES = ["metres", "US survey feet", "international feet"]
V_FACT = [1.0, 1200.0 / 3937.0, FT]


def plain(values):
    """Attribute values as Python types; QGIS 3 rejects NumPy numbers."""
    return [v.item() if isinstance(v, np.generic) else v for v in values]


class Units:
    """Display units. Everything is stored in metres internally."""

    def __init__(self, us):
        self.us = us
        self.h, self.hf, self.hd = ("ft", FT, 2) if us else ("cm", 0.01, 1)
        self.len, self.lf = ("ft", FT) if us else ("m", 1.0)
        self.vol, self.vf = ("yd³", YD3) if us else ("m³", 1.0)
        self.area, self.af = ("acres", ACRE) if us else ("ha", 1e4)

    def H(self, m):
        return "%.*f %s" % (self.hd, m / self.hf, self.h)

    def V(self, m3):
        return "{:,.0f} {}".format(m3 / self.vf, self.vol)

    def A(self, m2):
        return "%.2f %s" % (m2 / self.af, self.area)

    def L(self, m):
        return "{:,.0f} {}".format(m / self.lf, self.len)


UNIT = Units(False)      # centimetres, hectares, cubic metres


def field(name, kind):
    """QgsField for 'int', 'float' or 'str' on QGIS 3 and 4."""
    if Qgis.QGIS_VERSION_INT >= 33800:
        from qgis.PyQt.QtCore import QMetaType
        t = QMetaType.Type
        t = {"int": t.Int, "float": t.Double, "str": t.QString}[kind]
    else:
        from qgis.PyQt.QtCore import QVariant
        t = {"int": QVariant.Int, "float": QVariant.Double,
             "str": QVariant.String}[kind]
    return QgsField(name, t)


class Alg(QgsProcessingAlgorithm):
    NAME = TITLE = GROUP = HELP = ""

    def name(self):
        return self.NAME

    def displayName(self):
        return self.TITLE

    def group(self):
        return self.GROUP

    def groupId(self):
        return self.GROUP[0] + "_" + self.GROUP[3:].lower().replace(" ", "_")

    def shortHelpString(self):
        return self.HELP

    def createInstance(self):
        return type(self)()

    def num(self, name, text, default, lo=None, hi=None, optional=False):
        kw = {}
        if lo is not None:
            kw["minValue"] = lo
        if hi is not None:
            kw["maxValue"] = hi
        self.addParameter(QgsProcessingParameterNumber(
            name, text, QgsProcessingParameterNumber.Double, default,
            optional, **kw))

    def val(self, p, name, context):
        """Number, or None when an optional value was left empty."""
        if p.get(name) in (None, "") and \
                self.parameterDefinition(name).defaultValue() is None:
            return None
        return self.parameterAsDouble(p, name, context)


def memory_driver():
    # GDAL 3.11 replaced the "Memory" vector driver with "MEM"
    return ogr.GetDriverByName(
        "MEM" if int(gdal.VersionInfo()) >= 3110000 else "Memory")


class Grid:
    """Working grid over a set of polygons, in the elevation layer's CRS."""

    def __init__(self, crs, extent, cell_m, margin=3):
        self.crs = crs
        if crs.isGeographic() or not crs.isValid():
            raise QgsProcessingException(
                "The elevation layer uses degrees (or has no coordinate "
                "system). Reproject it first: Raster > Projections > Warp. "
                "For Sierra Leone use UTM, for example EPSG:32628 or "
                "EPSG:32629.")
        if crs.authid() in ("EPSG:3857", "EPSG:900913"):
            raise QgsProcessingException(
                "Web Mercator distorts distances and volumes. Reproject the "
                "elevation layer to a local UTM system.")
        self.k = QgsUnitTypes.fromUnitToUnitFactor(
            crs.mapUnits(), QgsUnitTypes.DistanceMeters)
        self.cell = cell_m
        self.res = cell_m / self.k
        m = margin * self.res
        self.x0 = math.floor((extent.xMinimum() - m) / self.res) * self.res
        self.y0 = math.ceil((extent.yMaximum() + m) / self.res) * self.res
        self.nc = int(math.ceil((extent.xMaximum() + m - self.x0) / self.res))
        self.nr = int(math.ceil((self.y0 - extent.yMinimum() + m) / self.res))
        if self.nr * self.nc > MAX_CELLS:
            raise QgsProcessingException(
                "This would need %s grid cells (limit %s). Use a larger grid "
                "cell or a smaller area." % (
                    "{:,}".format(self.nr * self.nc),
                    "{:,}".format(MAX_CELLS)))
        self.gt = (self.x0, self.res, 0.0, self.y0, 0.0, -self.res)

    def mem(self, dtype=gdal.GDT_Float64, fill=0):
        ds = gdal.GetDriverByName("MEM").Create("", self.nc, self.nr, 1, dtype)
        ds.SetGeoTransform(self.gt)
        ds.SetProjection(self.crs.toWkt())
        ds.GetRasterBand(1).Fill(fill)
        return ds

    def srs(self):
        s = osr.SpatialReference()
        s.ImportFromWkt(self.crs.toWkt())
        return s

    def burn(self, geoms, values, touched=False):
        ds = self.mem(gdal.GDT_Int32)
        drv = memory_driver()
        src = drv.CreateDataSource("x")
        lyr = src.CreateLayer("x", self.srs(), ogr.wkbUnknown)
        lyr.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
        for g, v in zip(geoms, values):
            f = ogr.Feature(lyr.GetLayerDefn())
            f.SetGeometry(ogr.CreateGeometryFromWkb(bytes(g.asWkb())))
            f.SetField("v", int(v))
            lyr.CreateFeature(f)
        opts = ["ATTRIBUTE=v"] + (["ALL_TOUCHED=TRUE"] if touched else [])
        gdal.RasterizeLayer(ds, [1], lyr, options=opts)
        return ds.ReadAsArray()

    def sample(self, layer, factor):
        """Elevation of `layer` on this grid, in metres. NaN = no data."""
        if layer.providerType() != "gdal":
            raise QgsProcessingException(
                "Save the elevation layer as a GeoTIFF first.")
        native = layer.rasterUnitsPerPixelX()
        if layer.crs() != self.crs:
            native = self.res
        ds = gdal.Warp(
            "", layer.source(), format="MEM", outputType=gdal.GDT_Float64,
            srcSRS=layer.crs().toWkt(), dstSRS=self.crs.toWkt(),
            outputBounds=(self.x0, self.y0 - self.nr * self.res,
                          self.x0 + self.nc * self.res, self.y0),
            width=self.nc, height=self.nr, dstNodata=NODATA,
            resampleAlg="average" if self.res > 1.5 * native else "bilinear",
            srcNodata=None)
        if ds is None:
            raise QgsProcessingException("Could not read the elevation layer.")
        a = ds.GetRasterBand(1).ReadAsArray().astype(float)
        a[(a == NODATA) | ~np.isfinite(a) | (np.abs(a) > 1e5)] = np.nan
        return a * factor

    def cells_of(self, x, y):
        c = np.floor((np.asarray(x) - self.x0) / self.res).astype(int)
        r = np.floor((self.y0 - np.asarray(y)) / self.res).astype(int)
        ok = (r >= 0) & (c >= 0) & (r < self.nr) & (c < self.nc)
        return np.clip(r, 0, self.nr - 1), np.clip(c, 0, self.nc - 1), ok

    def line_levels(self, canals, factor):
        """Grid of the levels stored on canal lines, in metres."""
        a = np.full((self.nr, self.nc), np.nan)
        for q in canals:
            if not q["levels"]:
                continue
            dense = q["geom"].densifyByDistance(0.5 * self.res)
            v = [(p.x(), p.y(), p.z()) for p in dense.vertices()]
            x, y, z = np.array(v).T
            r, c, ok = self.cells_of(x, y)
            a[r[ok], c[ok]] = z[ok] * factor
        return a

    def write(self, path, a, note):
        ds = gdal.GetDriverByName("GTiff").Create(
            path, self.nc, self.nr, 1, gdal.GDT_Float32,
            ["COMPRESS=DEFLATE", "TILED=YES"])
        if ds is None:
            raise QgsProcessingException("Cannot write " + path)
        ds.SetGeoTransform(self.gt)
        ds.SetProjection(self.crs.toWkt())
        b = ds.GetRasterBand(1)
        b.SetNoDataValue(NODATA)
        b.WriteArray(np.where(np.isfinite(a), a, NODATA).astype(np.float32))
        b.SetDescription(note)
        b.FlushCache()
        ds.FlushCache()

    def polygons(self, lab):
        """{label: QgsGeometry} outlines of a label grid."""
        ds = self.mem(gdal.GDT_Int32)
        b = ds.GetRasterBand(1)
        b.WriteArray(lab.astype(np.int32))
        drv = memory_driver()
        src = drv.CreateDataSource("p")
        lyr = src.CreateLayer("p", self.srs(), ogr.wkbPolygon)
        lyr.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
        gdal.Polygonize(b, b, lyr, 0)
        out = {}
        for f in lyr:
            g = QgsGeometry()
            g.fromWkb(QByteArray(bytes(f.GetGeometryRef().ExportToWkb())))
            out.setdefault(f.GetField("v"), []).append(g)
        return {k: v[0] if len(v) == 1 else QgsGeometry.unaryUnion(v)
                for k, v in out.items()}

    def centre(self, r, c):
        return (self.x0 + (c + 0.5) * self.res, self.y0 - (r + 0.5) * self.res)


def geometries(source, crs, context):
    """[(feature id, valid geometry in crs)] of a vector source."""
    if source is None:
        return []
    tr = QgsCoordinateTransform(source.sourceCrs(), crs,
                                context.transformContext())
    out = []
    for f in source.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        g.transform(tr)
        if not g.isGeosValid():
            g = g.makeValid()
        out.append((f.id(), g))
    return out


def read_canals(source, crs, context):
    """Canal lines with purpose, strip width (m) and levels where present.

    Lines from 'Add field canals at intervals' carry all three. Any other
    line layer is treated as drains of unknown depth.
    """
    if source is None:
        return []
    tr = QgsCoordinateTransform(source.sourceCrs(), crs,
                                context.transformContext())
    names = source.fields().names()
    out = []
    for f in source.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        g.transform(tr)
        why = str(f["purpose"] or "") if "purpose" in names else ""
        try:
            strip = float(f["strip_m"]) if "strip_m" in names else None
        except (TypeError, ValueError):
            strip = None
        first = next(g.vertices())
        out.append({
            "geom": g, "strip": strip,
            "supply": why.lower().startswith(("irrig", "supply")),
            "levels": bool(why) and first.is3D() and first.z() == first.z()})
    return out


def extent_of(geoms):
    e = geoms[0][1].boundingBox()
    for _, g in geoms[1:]:
        e.combineExtentWith(g.boundingBox())
    return e


def load(alg, p, context, feedback, dem, area, cell_m, factor, locked=None):
    """Grid, elevation and zone numbers for a field or set of plots."""
    layer = alg.parameterAsRasterLayer(p, dem, context)
    if layer is None:
        raise QgsProcessingException("Choose an elevation layer.")
    src = alg.parameterAsSource(p, area, context)
    polys = geometries(src, layer.crs(), context)
    if not polys:
        raise QgsProcessingException("The boundary layer has no polygons.")
    grid = Grid(layer.crs(), extent_of(polys), cell_m)
    z = grid.sample(layer, factor)
    zones = grid.burn([g for _, g in polys], range(1, len(polys) + 1))
    inside = zones > 0
    if not (inside & np.isfinite(z)).any():
        raise QgsProcessingException(
            "The boundary and the elevation layer do not overlap.")
    blocked = inside & ~np.isfinite(z)
    if blocked.sum() > 0.001 * inside.sum():
        warn(feedback, "%.1f%% of the area has no elevation data and was left "
             "out." % (100.0 * blocked.sum() / inside.sum()))
    if locked:
        lk = geometries(alg.parameterAsSource(p, locked, context),
                        layer.crs(), context)
        if lk:
            blocked |= grid.burn([g for _, g in lk], [1] * len(lk)) > 0
    zones = np.where(blocked, 0, zones)
    if not (zones > 0).any():
        raise QgsProcessingException("Nothing is left inside the boundary.")
    v = z[zones > 0]
    if factor == 1.0 and native_steps(layer, cell_m, grid):
        warn(feedback, "The elevation layer's pixels are much larger than the "
             "grid cell. Field-scale leveling needs a detailed survey.")
    feedback.pushInfo("Grid %d x %d, cell %.2f m, elevation %.2f to %.2f m"
                      % (grid.nc, grid.nr, cell_m, v.min(), v.max()))
    return grid, z, zones, polys, blocked


def native_steps(layer, cell_m, grid):
    return layer.crs() == grid.crs and \
        layer.rasterUnitsPerPixelX() * grid.k > max(5.0, 4 * cell_m)


def dilate(m):
    p = np.pad(m, 1)
    o = m.copy()
    for a in (0, 1, 2):
        for b in (0, 1, 2):
            o |= p[a:p.shape[0] - 2 + a, b:p.shape[1] - 2 + b]
    return o


def warn(feedback, text):
    if hasattr(feedback, "pushWarning"):
        feedback.pushWarning(text)
    else:
        feedback.pushInfo("WARNING: " + text)


# --------------------------------------------------------------------------
# Styling and reports
# --------------------------------------------------------------------------
DIVERGE = [(-1, "#8c3b0f"), (-0.5, "#d98f4e"), (0, "#f7f5f0"),
           (0.5, "#6fa8cf"), (1, "#1b4f86")]
POND = [(0, "#dcecf7"), (0.5, "#5a9fd0"), (1, "#0b3c6f")]
# Hypsometric, as in LiDAR Field DEM and Depressions and Laylines
ELEVATION = [(0, "#2f7a3e"), (0.25, "#8fbf5a"), (0.5, "#ece39b"),
             (0.75, "#d6a35c"), (1, "#8a5629")]


class Styler(QgsProcessingLayerPostProcessorInterface):
    keep = []

    def __init__(self, stops, scale, lo=None):
        super().__init__()
        self.stops, self.scale = stops, scale
        self.lo = lo

    def postProcessLayer(self, layer, context, feedback):
        ramp = QgsColorRampShader(self.stops[0][0] * self.scale,
                                  self.stops[-1][0] * self.scale)
        ramp.setColorRampType(QgsColorRampShader.Interpolated)
        items = [QgsColorRampShader.ColorRampItem(
            s * self.scale, QColor(c), "%.3g" % (s * self.scale))
            for s, c in self.stops]
        if self.lo is not None:
            items.insert(0, QgsColorRampShader.ColorRampItem(
                self.lo, QColor(0, 0, 0, 0), ""))
        ramp.setColorRampItemList(items)
        sh = QgsRasterShader()
        sh.setRasterShaderFunction(ramp)
        layer.setRenderer(QgsSingleBandPseudoColorRenderer(
            layer.dataProvider(), 1, sh))
        layer.triggerRepaint()


def style(context, path, stops, scale, lo=None):
    if context.willLoadLayerOnCompletion(path):
        s = Styler(stops, max(scale, 1e-6), lo)
        Styler.keep = Styler.keep[-20:] + [s]
        context.layerToLoadOnCompletionDetails(path).setPostProcessor(s)


def color_elevation(layer, low, high):
    """Singleband pseudocolor: green on low ground to brown on high ground."""
    ramp = QgsGradientColorRamp(
        QColor(ELEVATION[0][1]), QColor(ELEVATION[-1][1]), False,
        [QgsGradientStop(s, QColor(c)) for s, c in ELEVATION[1:-1]])
    shader = QgsColorRampShader(low, high)
    shader.setSourceColorRamp(ramp)
    shader.setColorRampType(QgsColorRampShader.Interpolated)
    n = 8
    shader.setColorRampItemList([QgsColorRampShader.ColorRampItem(
        low + (high - low) * i / n, ramp.color(i / n),
        "%.2f" % (low + (high - low) * i / n)) for i in range(n + 1)])
    sh = QgsRasterShader()
    sh.setRasterShaderFunction(shader)
    r = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, sh)
    r.setClassificationMin(low)
    r.setClassificationMax(high)
    layer.setRenderer(r)
    layer.triggerRepaint()


class ElevationStyler(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, low, high):
        super().__init__()
        self.low, self.high = low, high

    def postProcessLayer(self, layer, context, feedback):
        color_elevation(layer, self.low, self.high)


def elevation_range(a):
    """2nd to 98th percentile, so that odd cells do not wash out the field."""
    v = a[np.isfinite(a)]
    low, high = np.percentile(v, (2, 98)) if v.size else (0.0, 1.0)
    return float(low), float(max(high, low + 0.01))


def style_elevation(context, path, ground):
    """Colors an elevation output over the range of `ground`."""
    if context.willLoadLayerOnCompletion(path):
        s = ElevationStyler(*elevation_range(ground))
        Styler.keep = Styler.keep[-20:] + [s]
        context.layerToLoadOnCompletionDetails(path).setPostProcessor(s)


def color_file(layer, path):
    """Colors a raster layer of elevations read from a file."""
    ds = gdal.Open(path)
    b = ds.GetRasterBand(1)
    a = b.ReadAsArray().astype(float)
    if b.GetNoDataValue() is not None:
        a[a == b.GetNoDataValue()] = np.nan
    color_elevation(layer, *elevation_range(a))


def limit(a):
    v = np.abs(a[np.isfinite(a)])
    return float(np.percentile(v, 98)) if v.size else 1.0


def picture(a, stops, scale, mask, width=330):
    """Map image of grid `a` as an HTML img tag."""
    t = np.clip(np.nan_to_num(a) / max(scale, 1e-9), stops[0][0], stops[-1][0])
    pos = [s for s, _ in stops]
    rgb = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)]
                    for _, c in stops])
    img = np.stack([np.interp(t, pos, rgb[:, i]) for i in range(3)], 2)
    img[~mask] = 255
    r, c = np.nonzero(mask)
    img = img[r.min():r.max() + 1, c.min():c.max() + 1]
    h, w = img.shape[:2]
    buf = np.zeros((h, w, 4), np.uint8)
    buf[..., :3] = img[..., ::-1]
    buf[..., 3] = 255
    fmt = getattr(QImage, "Format", QImage).Format_RGB32
    data = buf.tobytes()
    q = QImage(data, w, h, w * 4, fmt).copy()
    ba = QByteArray()
    b = QBuffer(ba)
    b.open(getattr(QBuffer, "OpenModeFlag", QBuffer).WriteOnly)
    q.save(b, "PNG")
    s = min(width / w, 420.0 / h)
    return '<img width="%d" height="%d" src="data:image/png;base64,%s">' % (
        max(1, round(w * s)), max(1, round(h * s)),
        base64.b64encode(bytes(ba)).decode())


def table(rows, head=None):
    h = "<table border='1' cellspacing='0' cellpadding='5'>"
    if head:
        h += "<tr bgcolor='#e4ebe6'>" + "".join(
            "<th align='left'>%s</th>" % c for c in head) + "</tr>"
    for r in rows:
        h += "<tr>" + "".join("<td>%s</td>" % c for c in r) + "</tr>"
    return h + "</table>"


def maps(items):
    """items: [(title, img, caption)] side by side."""
    return "<table cellpadding='6'><tr>" + "".join(
        "<td valign='top'><b>%s</b><br>%s<br><small>%s</small></td>" % i
        for i in items) + "</tr></table>"


def write_report(path, title, body):
    if not path:
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write(
            "<!DOCTYPE html><html><head><meta charset='utf-8'><title>%s"
            "</title><style>body{font-family:Arial,sans-serif;max-width:"
            "1000px;margin:24px;color:#222;line-height:1.4}table{border-"
            "collapse:collapse;border-color:#bbb;margin:8px 0}img{image-"
            "rendering:pixelated;border:1px solid #ccc}</style></head><body>"
            "<h2>%s</h2>%s<p><small>Planning estimate from the "
            "Paddy Drainage and Leveling plugin. Accuracy depends on the survey. Have the design "
            "reviewed locally, and locate buried pipes, tile drains and "
            "cables, before moving soil.</small></p></body></html>"
            % (title, title, body))


def bullets(items):
    return "<ul>" + "".join("<li>%s</li>" % i for i in items) + "</ul>"
