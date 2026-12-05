"""Processing algorithms of Existing Tile Finder."""
import datetime
import html
import math
import os

import numpy as np
from osgeo import gdal, ogr, osr

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature,
                       QgsFeatureSink, QgsField, QgsFields, QgsGeometry, QgsLineSymbol,
                       QgsPointXY, QgsProcessing, QgsProcessingAlgorithm,
                       QgsProcessingException, QgsProcessingLayerPostProcessorInterface,
                       QgsProcessingParameterBoolean, QgsProcessingParameterColor,
                       QgsProcessingParameterEnum, QgsProcessingParameterExtent,
                       QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterFileDestination, QgsProcessingParameterNumber,
                       QgsProcessingParameterRasterDestination,
                       QgsProcessingParameterRasterLayer, QgsProcessingParameterString,
                       QgsProcessingUtils,
                       QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsMarkerSymbol,
                       QgsUnitTypes, QgsWkbTypes)
from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.PyQt.QtGui import QColor, QIcon

from .core import georef as G
from .core import lines as L
from .services import ServiceError, naip_download, naip_years

M_TO_FT = 1 / 0.3048
PLUGIN = "Existing Tile Finder 0.1.0"
ICON = os.path.join(os.path.dirname(__file__), "icon.png")
_POST = {}


# ------------------------------------------------------------------ styling
class _LineStyler(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, field=None, colors=None, color="230,30,30", width="0.6"):
        super().__init__()
        self.field, self.colors, self.color, self.width = field, colors or {}, color, width

    def postProcessLayer(self, layer, context, feedback):
        if not layer or not layer.isValid():
            return
        if self.field and self.colors:
            cats = []
            for val, col in self.colors.items():
                sym = QgsLineSymbol.createSimple({"color": col, "width": self.width})
                cats.append(QgsRendererCategory(val, sym, val))
            layer.setRenderer(QgsCategorizedSymbolRenderer(self.field, cats))
        else:
            layer.renderer().setSymbol(QgsLineSymbol.createSimple(
                {"color": self.color, "width": self.width}))
        layer.triggerRepaint()


class _PointStyler(QgsProcessingLayerPostProcessorInterface):
    def postProcessLayer(self, layer, context, feedback):
        if layer and layer.isValid():
            layer.renderer().setSymbol(QgsMarkerSymbol.createSimple(
                {"name": "cross2", "color": "255,0,255", "size": "4"}))
            layer.triggerRepaint()


class _RasterStyler(QgsProcessingLayerPostProcessorInterface):
    """Gray stretch from mn to mx for the first band."""
    def __init__(self, mn, mx):
        super().__init__()
        self.mn, self.mx = mn, mx

    def postProcessLayer(self, layer, context, feedback):
        from qgis.core import (QgsContrastEnhancement, QgsSingleBandGrayRenderer)
        if not layer or not layer.isValid():
            return
        r = QgsSingleBandGrayRenderer(layer.dataProvider(), 1)
        ce = QgsContrastEnhancement(layer.dataProvider().dataType(1))
        ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
        ce.setMinimumValue(self.mn)
        ce.setMaximumValue(self.mx)
        r.setContrastEnhancement(ce)
        layer.setRenderer(r)
        layer.triggerRepaint()


def _style_outputs(context, pairs):
    for lid, styler in pairs:
        if lid and context.willLoadLayerOnCompletion(lid):
            _POST[lid] = styler
            context.layerToLoadOnCompletionDetails(lid).setPostProcessor(styler)


# ------------------------------------------------------------------ helpers
def _work_crs(crs, centre_wgs):
    """The raster's CRS when it is projected in metres, otherwise the UTM zone."""
    if crs.isValid() and not crs.isGeographic() and \
            crs.mapUnits() == QgsUnitTypes.DistanceMeters:
        return crs
    lon, lat = centre_wgs.x(), centre_wgs.y()
    zone = int((lon + 180) // 6) + 1
    return QgsCoordinateReferenceSystem("EPSG:{}".format((32600 if lat >= 0 else 32700) + zone))


class _Tr:
    """Coordinate transform through GDAL/PROJ (osr).

    QGIS transforms follow the project's transformation settings; a project
    operation that needs a grid shift file that is not installed can leave them
    doing nothing, so the tools transform with GDAL, as GDAL reads the rasters.
    """

    def __init__(self, src_crs, dst_crs):
        self.same = src_crs == dst_crs
        if not self.same:
            a, b = _osr(src_crs), _osr(dst_crs)
            self.same = bool(a.IsSame(b))
            self.ct = None if self.same else osr.CoordinateTransformation(a, b)

    def geom(self, g):
        if self.same:
            return QgsGeometry(g)
        og = ogr.CreateGeometryFromWkt(g.asWkt())
        if og is None or og.Transform(self.ct) != 0:
            raise QgsProcessingException("A geometry could not be transformed.")
        return QgsGeometry.fromWkt(og.ExportToWkt())

    def point(self, x, y):
        if self.same:
            return x, y
        p = self.ct.TransformPoint(x, y)
        return p[0], p[1]


def _osr(crs):
    s = osr.SpatialReference()
    if s.SetFromUserInput(_gdal_srs(crs)) != 0:
        s.ImportFromWkt(crs.toWkt())
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


def _union(source, crs, context):
    """Union of a polygon source's features, in crs."""
    if source is None:
        return None
    tr = _Tr(source.sourceCrs(), crs)
    gs = []
    for f in source.getFeatures():
        g = QgsGeometry(f.geometry())
        if g.isNull() or g.isEmpty():
            continue
        gs.append(tr.geom(g).makeValid())
    if not gs:
        raise QgsProcessingException("The field boundary layer has no polygons.")
    return QgsGeometry.unaryUnion(gs)


def _gdal_srs(crs):
    """CRS as GDAL takes it: the EPSG code when there is one, otherwise WKT."""
    a = crs.authid()
    if a and a.upper().startswith(("EPSG:", "ESRI:", "IAU_")):
        return a
    return crs.toWkt()


def _gdal_wkt(crs):
    """WKT of a CRS through GDAL's own definition (for SetProjection)."""
    s = osr.SpatialReference()
    if s.SetFromUserInput(_gdal_srs(crs)) != 0:
        return crs.toWkt()
    return s.ExportToWkt()


def _rasterize(geom, gt, shape, wkt):
    """Boolean mask of a QGIS polygon geometry on a grid."""
    drv = gdal.GetDriverByName("MEM")
    ds = drv.Create("", shape[1], shape[0], 1, gdal.GDT_Byte)
    ds.SetGeoTransform(gt)
    ds.SetProjection(wkt)
    src = ogr.GetDriverByName("Memory").CreateDataSource("m")
    srs = osr.SpatialReference()
    srs.ImportFromWkt(wkt)
    lyr = src.CreateLayer("f", srs, ogr.wkbMultiPolygon)
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(ogr.CreateGeometryFromWkt(geom.asWkt()))
    lyr.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], lyr, burn_values=[1])
    return ds.GetRasterBand(1).ReadAsArray().astype(bool)


def _raster_path(layer):
    if layer is None:
        return None
    if layer.providerType() != "gdal":
        raise QgsProcessingException("The image must be a file raster (GeoTIFF, JPEG, PNG...).")
    return layer.source()


def _write_tif(path, arrays, gt, wkt, nodata=-9999.0, dtype=gdal.GDT_Float32):
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(path, arrays[0].shape[1], arrays[0].shape[0], len(arrays), dtype,
                    ["COMPRESS=DEFLATE", "TILED=YES"])
    ds.SetGeoTransform(gt)
    ds.SetProjection(wkt)
    for i, a in enumerate(arrays):
        b = ds.GetRasterBand(i + 1)
        if nodata is not None:
            b.SetNoDataValue(nodata)
            a = np.where(np.isfinite(a), a, nodata)
        b.WriteArray(a)
    ds.FlushCache()
    ds = None


def _add(sink, fields, geom, attrs):
    if sink is None:
        return
    f = QgsFeature(fields)
    f.setGeometry(geom)
    f.setAttributes(attrs)
    sink.addFeature(f, QgsFeatureSink.FastInsert)


class _Base(QgsProcessingAlgorithm):
    def tr(self, s):
        return QCoreApplication.translate("ExistingTileFinder", s)

    def createInstance(self):
        return type(self)()

    def group(self):
        return self.tr("Existing tile")

    def groupId(self):
        return "existingtile"

    def icon(self):
        return QIcon(ICON)

    def _num(self, name, desc, default, mn=None, mx=None, advanced=False, integer=False):
        p = QgsProcessingParameterNumber(
            name, desc, QgsProcessingParameterNumber.Integer if integer
            else QgsProcessingParameterNumber.Double, default, False,
            mn if mn is not None else -1e12, mx if mx is not None else 1e12)
        if advanced:
            p.setFlags(p.flags() | QgsProcessingParameterNumber.FlagAdvanced)
        self.addParameter(p)


# ================================================================== NAIP
class DownloadNaip(_Base):
    FIELD, EXTENT, BUFFER, RES, OUTPUT = "FIELD", "EXTENT", "BUFFER", "RES", "OUTPUT"

    def name(self):
        return "downloadnaip"

    def displayName(self):
        return self.tr("1. Download NAIP imagery")

    def shortHelpString(self):
        return self.tr(
            "Downloads the most recent NAIP aerial image (USDA National Agriculture Imagery "
            "Program, 4 bands: red, green, blue, near infrared, 0.6 m or finer) for a field, from "
            "the USGS National Map image service, as a GeoTIFF in CONUS Albers (EPSG:5070). "
            "Lower 48 states only.\n\nNAIP is flown in the growing season, so tile lines show "
            "mainly as crop differences. Bare-soil images a day or two after a spring rain, "
            "from a drone or from older aerial photographs (USGS EarthExplorer, state archives, "
            "the FSA office), usually show tile best; any of them can be used with "
            "2. Find tile lines in imagery.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.FIELD, self.tr("Field boundary (or use the extent below)"),
            [QgsProcessing.TypeVectorPolygon], optional=True))
        self.addParameter(QgsProcessingParameterExtent(self.EXTENT, self.tr("Extent"),
                                                       optional=True))
        self._num(self.BUFFER, self.tr("Margin around the field (m)"), 30.0, 0, 2000)
        self._num(self.RES, self.tr("Pixel size (m)"), 0.6, 0.3, 10)
        self.addParameter(QgsProcessingParameterRasterDestination(self.OUTPUT,
                                                                  self.tr("NAIP image")))

    def processAlgorithm(self, parameters, context, feedback):
        alb = QgsCoordinateReferenceSystem("EPSG:5070")
        src = self.parameterAsSource(parameters, self.FIELD, context)
        if src is not None:
            g = _union(src, alb, context)
            bb = g.boundingBox()
        else:
            ext = self.parameterAsExtent(parameters, self.EXTENT, context, alb)
            if ext is None or ext.isNull() or ext.isEmpty():
                raise QgsProcessingException(self.tr("Give a field boundary or an extent."))
            bb = ext
        m = self.parameterAsDouble(parameters, self.BUFFER, context)
        res = self.parameterAsDouble(parameters, self.RES, context)
        box = (bb.xMinimum() - m, bb.yMinimum() - m, bb.xMaximum() + m, bb.yMaximum() + m)
        if (box[2] - box[0]) * (box[3] - box[1]) / (res * res) > 400e6:
            raise QgsProcessingException(self.tr("The area is too large for this pixel size."))
        out = self.parameterAsOutputLayer(parameters, self.OUTPUT, context)
        try:
            yrs = naip_years(box, feedback)
            if yrs:
                ys = sorted({(a.get("Year"), a.get("acquisition_date")) for a in yrs},
                            key=lambda t: (t[0] or 0, t[1] or 0))
                txt = ", ".join("{} ({})".format(y, datetime.datetime.utcfromtimestamp(
                    d / 1000).strftime("%d %b %Y") if d else "?") for y, d in ys)
                feedback.pushInfo(self.tr("NAIP images covering the area: {}").format(txt))
            naip_download(box, res, out, feedback)
        except ServiceError as e:
            raise QgsProcessingException(self.tr("NAIP download failed: {}").format(e))
        return {self.OUTPUT: out}


# ================================================================== find lines
BANDS = ["Brightness (mean of the first three bands)", "Red (band 1)", "Green (band 2)",
         "Blue (band 3)", "Near infrared (band 4)", "NDVI (bands 4 and 1)",
         "Band number below",
         "Weighted bands (weights below)",
         "Harmonic mean of the first three bands",
         "Excess green (2 x band 2 - band 1 - band 3)"]
POLARITIES = ["Lighter (drier soil over the tile)", "Darker (wetter soil or better crop)",
              "Either"]
DIR_MODES = ["Keep lines in every direction", "Keep only lines near the dominant directions"]
SET_COLORS = ["230,30,30", "30,90,230", "20,160,60", "230,140,0"]


class FindTileLines(_Base):
    (IMAGE, FIELD, BAND, BAND_NO, POLARITY, RES, WIDTH, FLEN, DETREND, THRESH, MIN_LEN, GAP,
     EDGE, DIRS, ENHANCED, STRENGTH, LINES, REPORT, NOGEO_PX, WEIGHTS) = (
        "IMAGE", "FIELD", "BAND", "BAND_NO", "POLARITY", "RES", "WIDTH", "FLEN", "DETREND",
        "THRESH", "MIN_LEN", "GAP", "EDGE", "DIRS", "ENHANCED", "STRENGTH", "LINES", "REPORT",
        "NOGEO_PX", "WEIGHTS")

    def name(self):
        return "findtilelines"

    def displayName(self):
        return self.tr("2. Find tile lines in imagery")

    def shortHelpString(self):
        return self.tr(
            "Finds the lines of old tile in an aerial or drone image of a field.\n\n"
            "Tile often shows as narrow, long stripes: lighter where the soil over the tile "
            "dried first after a rain, or darker where the crop over it grew better. The tool "
            "(1) removes the slow changes in brightness across the field (soils, slopes, "
            "wet spots) and scales the rest to the local contrast, giving an Enhanced image "
            "that is often enough to see the tile by eye; (2) runs line filters in 24 "
            "directions, as wide as a tile trench and longer along the line, giving a Line "
            "strength (z score) and its direction; (3) traces the strongest lines, joins "
            "pieces that line up across gaps (where a line crosses another or fades), and "
            "keeps those longer than the minimum length. The report gives the dominant "
            "directions of the lines and the spacing of parallel lines.\n\n"
            "An image with no coordinates, such as a screenshot of an online map, can be used "
            "if you give the ground size of one of its pixels (measure a known distance on it, "
            "for example a field edge, and divide by its length in pixels); the field boundary "
            "is then not used and the outputs have no coordinate system.\n\n"
            "Band choices: on bare soil, brightness or any single visible band works about "
            "equally well. Weighted bands takes one weight per band (e.g. 0.3, 0.6, 0.1 for "
            "red, green, blue, or -1, 2, -1 to stress green); negative weights subtract a band. "
            "The harmonic mean leans towards the darkest band. Excess green (2G - R - B) shows "
            "crop vigour: where better crop marks the tile, choose 'Lighter' with it, as greener "
            "is higher.\n\n"
            "Tips: use bare-soil images taken 1 to 3 days after a soaking rain in spring, "
            "or a crop under stress in a dry spell; try more than one year and season. "
            "Field roads, crop rows, tillage, sprayer tracks and old fence lines also make "
            "lines: rows and tracks run with the planting direction at regular spacing, so "
            "compare with the planting direction. The lines are candidates: confirm with a "
            "tile probe, a locator or a jetting camera before you connect to or cross them.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(self.IMAGE, self.tr("Image")))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.FIELD, self.tr("Field boundary"), [QgsProcessing.TypeVectorPolygon],
            optional=True))
        self.addParameter(QgsProcessingParameterEnum(self.BAND, self.tr("Image band to use"),
                                                     BANDS, defaultValue=0))
        self.addParameter(QgsProcessingParameterString(
            self.WEIGHTS, self.tr("Band weights (for 'Weighted bands'), one per band from band 1, "
                                  "e.g. 0.3, 0.6, 0.1"), "1, 1, 1"))
        self._num(self.BAND_NO, self.tr("Band number (for 'Band number below')"), 1, 1, 100,
                  integer=True)
        self.addParameter(QgsProcessingParameterEnum(self.POLARITY, self.tr("Tile lines are"),
                                                     POLARITIES, defaultValue=0))
        self._num(self.RES, self.tr("Working pixel size (m)"), 0.6, 0.1, 5)
        self._num(self.NOGEO_PX, self.tr("For an image with no coordinates (a screenshot or "
                                         "scan): ground size of one image pixel (m)"),
                  0.0, 0, 100)
        self._num(self.WIDTH, self.tr("Width of the tile line in the image (m)"), 2.0, 0.3, 20)
        self._num(self.MIN_LEN, self.tr("Minimum line length (m)"), 40.0, 5, 2000)
        self.addParameter(QgsProcessingParameterEnum(self.DIRS, self.tr("Directions"),
                                                     DIR_MODES, defaultValue=0))
        self._num(self.FLEN, self.tr("Line filter length (m)"), 20.0, 2, 200, advanced=True)
        self._num(self.DETREND, self.tr("Remove brightness changes larger than (m)"), 60.0, 5,
                  1000, advanced=True)
        self._num(self.THRESH, self.tr("Line strength threshold (z score)"), 3.0, 0.5, 20,
                  advanced=True)
        self._num(self.GAP, self.tr("Join pieces across gaps up to (m)"), 15.0, 0, 200,
                  advanced=True)
        self._num(self.EDGE, self.tr("Ignore lines within this distance of the field edge (m)"),
                  8.0, 0, 200, advanced=True)
        self.addParameter(QgsProcessingParameterRasterDestination(
            self.ENHANCED, self.tr("Enhanced image")))
        self.addParameter(QgsProcessingParameterRasterDestination(
            self.STRENGTH, self.tr("Line strength (z score) and direction")))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.LINES, self.tr("Candidate tile lines"), QgsProcessing.TypeVectorLine))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.REPORT, self.tr("Report"), self.tr("HTML files (*.html)"), optional=True,
            createByDefault=False))

    def _read_nogeo(self, ds0, need, res, px, has_field, feedback):
        """Read an image with no coordinates on a local grid of px metres per pixel,
        averaged in blocks to about the working pixel size."""
        if px <= 0:
            raise QgsProcessingException(self.tr(
                "The image has no coordinates (a screenshot or a scan). Either georeference "
                "it first (3. Place a scanned tile map and 4. Fit a scanned tile map to links, "
                "or the QGIS Georeferencer), or give the ground size of one image pixel under "
                "'For an image with no coordinates'."))
        if has_field:
            feedback.reportError(self.tr("The image has no coordinates, so the field boundary "
                                         "is not used."), False)
        f = max(1, int(round(res / px)))
        rows, cols = ds0.RasterYSize // f, ds0.RasterXSize // f
        if rows < 20 or cols < 20:
            raise QgsProcessingException(self.tr("The image is too small for this pixel size."))
        arr = {}
        valid = np.ones((rows, cols), bool)
        for b in need:
            band = ds0.GetRasterBand(b)
            a = band.ReadAsArray().astype(float)[:rows * f, :cols * f]
            nd = band.GetNoDataValue()
            v = np.ones(a.shape, bool) if nd is None else a != nd
            a = a.reshape(rows, f, cols, f).mean(axis=(1, 3))
            valid &= v.reshape(rows, f, cols, f).all(axis=(1, 3))
            arr[b] = a
        r = px * f
        feedback.pushInfo(self.tr("No coordinates: working grid {} x {} pixels of {:.2f} m "
                                  "(blocks of {} image pixels), in local coordinates.").format(
            cols, rows, r, f))
        gt = (0.0, r, 0.0, rows * r, 0.0, -r)
        return arr, valid, gt, r, QgsCoordinateReferenceSystem(), "", None

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsRasterLayer(parameters, self.IMAGE, context)
        path = _raster_path(layer)
        band_mode = self.parameterAsEnum(parameters, self.BAND, context)
        band_no = self.parameterAsInt(parameters, self.BAND_NO, context)
        weights = []
        if band_mode == 7:
            txt = self.parameterAsString(parameters, self.WEIGHTS, context) or ""
            try:
                weights = [float(w) for w in txt.replace(";", ",").replace(" ", ",").split(",")
                           if w.strip()]
            except ValueError:
                raise QgsProcessingException(self.tr("Band weights must be numbers separated by "
                                                     "commas, e.g. 0.3, 0.6, 0.1."))
            if not weights or not any(weights):
                raise QgsProcessingException(self.tr("Give at least one non-zero band weight."))
        pol = ["lighter", "darker", "either"][self.parameterAsEnum(parameters, self.POLARITY,
                                                                    context)]
        res = self.parameterAsDouble(parameters, self.RES, context)
        width = self.parameterAsDouble(parameters, self.WIDTH, context)
        flen = self.parameterAsDouble(parameters, self.FLEN, context)
        detr = self.parameterAsDouble(parameters, self.DETREND, context)
        thresh = self.parameterAsDouble(parameters, self.THRESH, context)
        min_len = self.parameterAsDouble(parameters, self.MIN_LEN, context)
        gap = self.parameterAsDouble(parameters, self.GAP, context)
        edge = self.parameterAsDouble(parameters, self.EDGE, context)
        dir_mode = self.parameterAsEnum(parameters, self.DIRS, context)

        ds0 = gdal.Open(path)
        nb = ds0.RasterCount
        need = {0: [1, 2, 3] if nb >= 3 else [1], 1: [1], 2: [2], 3: [3], 4: [4], 5: [1, 4],
                6: [band_no], 7: [i + 1 for i, w in enumerate(weights) if w] or [1],
                8: [1, 2, 3], 9: [1, 2, 3]}[band_mode]
        if max(need) > nb:
            raise QgsProcessingException(self.tr("The image has {} band(s); the band choice "
                                                 "needs band {}.").format(nb, max(need)))
        lcrs = layer.crs()
        src = self.parameterAsSource(parameters, self.FIELD, context)
        if not lcrs.isValid():
            arr, valid, gt, res, crs, wkt, fg = self._read_nogeo(
                ds0, need, res, self.parameterAsDouble(parameters, self.NOGEO_PX, context),
                src is not None, feedback)
            ny, nx = valid.shape
        else:
            wgs = QgsCoordinateReferenceSystem("EPSG:4326")
            c = layer.extent().center()
            cw = QgsPointXY(*_Tr(lcrs, wgs).point(c.x(), c.y()))
            crs = _work_crs(lcrs, cw)
            fg = _union(src, crs, context) if src is not None else None
            srs = _gdal_srs(crs)
            # the image's footprint in the work CRS, from GDAL itself
            vrt = gdal.Warp("", path, format="VRT", dstSRS=srs, xRes=res, yRes=res)
            if vrt is None:
                raise QgsProcessingException(self.tr("The image could not be reprojected to {}."
                                                     ).format(crs.authid()))
            vg = vrt.GetGeoTransform()
            rx0, ry1 = vg[0], vg[3]
            rx1, ry0 = rx0 + vrt.RasterXSize * vg[1], ry1 + vrt.RasterYSize * vg[5]
            wkt = vrt.GetProjection()
            vrt = None
            if fg is not None:
                bb = fg.boundingBox()
                x0, y0 = max(bb.xMinimum() - 2 * res, rx0), max(bb.yMinimum() - 2 * res, ry0)
                x1, y1 = min(bb.xMaximum() + 2 * res, rx1), min(bb.yMaximum() + 2 * res, ry1)
                if x1 <= x0 or y1 <= y0:
                    raise QgsProcessingException(self.tr("The field is outside the image."))
            else:
                x0, y0, x1, y1 = rx0, ry0, rx1, ry1
            nx, ny = int(math.ceil((x1 - x0) / res)), int(math.ceil((y1 - y0) / res))
            if nx * ny > 60e6:
                raise QgsProcessingException(self.tr("The area is {} x {} pixels at {} m: use a "
                                                     "larger working pixel size or a field "
                                                     "boundary.").format(nx, ny, res))
            if nx < 20 or ny < 20:
                raise QgsProcessingException(self.tr("The area is too small for this pixel size."))
            bounds = (x0, y1 - ny * res, x0 + nx * res, y1)
            feedback.pushInfo(self.tr("Working grid: {} x {} pixels of {} m in {}").format(
                nx, ny, res, crs.authid()))
            wd = gdal.Warp("", path, format="MEM", dstSRS=srs, outputBounds=bounds, xRes=res,
                           yRes=res, resampleAlg="average", outputType=gdal.GDT_Float32,
                           dstNodata=-9999.0)
            if wd is None:
                raise QgsProcessingException(self.tr("The image could not be read."))
            gt = wd.GetGeoTransform()
            arr = {}
            valid = np.ones((ny, nx), bool)
            for b in need:
                a = wd.GetRasterBand(b).ReadAsArray().astype(float)
                valid &= a != -9999.0
                nd = ds0.GetRasterBand(b).GetNoDataValue()
                if nd is not None:
                    valid &= a != nd
                arr[b] = a
            for b in range(1, min(nb, wd.RasterCount) + 1):     # an alpha band marks no data
                if ds0.GetRasterBand(b).GetColorInterpretation() == gdal.GCI_AlphaBand:
                    valid &= wd.GetRasterBand(b).ReadAsArray() > 0
        if band_mode == 0:
            img = sum(arr[b] for b in need) / len(need)
        elif band_mode == 5:
            with np.errstate(invalid="ignore", divide="ignore"):
                img = (arr[4] - arr[1]) / (arr[4] + arr[1])
        elif band_mode == 7:
            tot = sum(abs(w) for w in weights)
            img = sum(weights[b - 1] * arr[b] for b in need) / tot
        elif band_mode == 8:
            # harmonic mean; +1 keeps black (0) pixels finite on 8-bit images
            img = 3.0 / sum(1.0 / (np.maximum(arr[b], 0) + 1.0) for b in need) - 1.0
        elif band_mode == 9:
            img = 2.0 * arr[2] - arr[1] - arr[3]
        else:
            img = arr[need[0]]
        mask = valid & np.isfinite(img)
        if fg is not None:
            mask &= _rasterize(fg, gt, (ny, nx), wkt)
        if mask.sum() < 400:
            raise QgsProcessingException(self.tr("Too few image pixels inside the field."))
        feedback.setProgress(10)

        z = L.detrend(img, mask, detr / res)
        feedback.setProgress(25)
        if feedback.isCanceled():
            return {}
        score, ang = L.line_strength(z, width / res, flen / res, 24, pol)
        feedback.setProgress(60)
        inner = mask
        if fg is not None and edge > 0:
            ig = fg.buffer(-edge, 8)
            inner = _rasterize(ig, gt, (ny, nx), wkt) & mask if not ig.isEmpty() else mask & False
        lines = L.trace(score, ang, gt, thresh, min_len, gap, 15.0, edge_mask=inner)
        dirs = L.directions(lines)
        if dir_mode == 1 and dirs:
            lines = L.trace(score, ang, gt, thresh, min_len, gap, 15.0,
                            keep_dirs=[d for d, _ in dirs], dir_tol=15.0, edge_mask=inner)
        feedback.setProgress(85)
        sets = []
        for k, (d, share) in enumerate(dirs):
            s_acf, s_gap, n = L.spacing(lines, d)
            sets.append({"name": "Set {}".format(k + 1), "az": d, "share": share,
                         "acf": s_acf, "gap": s_gap, "n": n})

        def set_of(l):
            best = None
            for s in sets:
                dd = L.adiff(l["azimuth"], s["az"])
                if dd <= 15 and (best is None or dd < best[0]):
                    best = (dd, s["name"])
            return best[1] if best else "Other"

        # outputs
        en_path = self.parameterAsOutputLayer(parameters, self.ENHANCED, context)
        st_path = self.parameterAsOutputLayer(parameters, self.STRENGTH, context)
        _write_tif(en_path, [z.astype(np.float32)], gt, wkt)
        _write_tif(st_path, [score.astype(np.float32), ang.astype(np.float32)], gt, wkt)
        fields = QgsFields()
        for n_, t in (("id", QVariant.Int), ("set", QVariant.String),
                      ("length_m", QVariant.Double), ("length_ft", QVariant.Double),
                      ("azimuth", QVariant.Double), ("strength", QVariant.Double),
                      ("straight", QVariant.Double), ("confirmed", QVariant.String)):
            fields.append(QgsField(n_, t))
        sink, lid = self.parameterAsSink(parameters, self.LINES, context, fields,
                                         QgsWkbTypes.LineString, crs)
        total = {}
        for i, l in enumerate(lines):
            st = set_of(l)
            l["set"] = st
            total[st] = total.get(st, 0.0) + l["length"]
            g = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in l["pts"]])
            _add(sink, fields, g, [i + 1, st, round(l["length"], 1),
                                   round(l["length"] * M_TO_FT, 0), round(l["azimuth"], 1),
                                   None if l["score"] is None else round(l["score"], 2),
                                   round(l["straightness"], 3), None])
        summary = []
        for s in sets:
            sp = s["acf"] or s["gap"]
            summary.append("{}: azimuth {:.0f} deg, {:.0f}% of the length{}".format(
                s["name"], s["az"], 100 * s["share"],
                ", spacing about {:.0f} ft ({:.1f} m)".format(sp * M_TO_FT, sp) if sp else ""))
        feedback.pushInfo(self.tr("{} candidate lines, {:,.0f} ft in all.").format(
            len(lines), sum(l["length"] for l in lines) * M_TO_FT))
        for t in summary:
            feedback.pushInfo(t)

        rep = self.parameterAsFileOutput(parameters, self.REPORT, context)
        out = {self.ENHANCED: en_path, self.STRENGTH: st_path, self.LINES: lid,
               "LINE_COUNT": len(lines), "SETS": summary}
        if rep:
            with open(rep, "w", encoding="utf-8") as fh:
                fh.write(_find_report(layer.name(), sets, lines, total, {
                    "band": "band {}".format(band_no) if band_mode == 6 else (
                        "weighted bands ({})".format(", ".join("{:g}".format(w) for w in weights))
                        if band_mode == 7 else BANDS[band_mode]),
                    "polarity": POLARITIES[["lighter", "darker", "either"].index(pol)],
                    "res": res, "width": width, "flen": flen, "detrend": detr,
                    "thresh": thresh, "min_len": min_len, "gap": gap, "edge": edge,
                    "dirs": DIR_MODES[dir_mode]}))
            out[self.REPORT] = rep
        colors = {s["name"]: SET_COLORS[i % len(SET_COLORS)] for i, s in enumerate(sets)}
        colors["Other"] = "150,150,150"
        sz = np.nanpercentile(z, [2, 98]) if np.isfinite(z).any() else (-2, 2)
        _style_outputs(context, [(lid, _LineStyler("set", colors, width="0.7")),
                                 (en_path, _RasterStyler(float(sz[0]), float(sz[1]))),
                                 (st_path, _RasterStyler(0.0, max(thresh * 1.6, 3.0)))])
        return out


def _find_report(image, sets, lines, total, p):
    e = html.escape
    o = ["<!DOCTYPE html><html><head><meta charset='utf-8'><title>Existing tile lines</title>"
         "<style>body{font-family:Segoe UI,Arial,sans-serif;max-width:900px;margin:24px auto;"
         "color:#222}table{border-collapse:collapse;margin:8px 0 16px}td,th{border:1px solid "
         "#ccc;padding:4px 8px;text-align:left}th{background:#f2f2f2}.box{background:#fff7e0;"
         "border:1px solid #e0c060;padding:8px 12px;margin:12px 0}</style></head><body>"]
    o.append("<h1>Existing tile lines</h1><p>Image: {}. Generated {} by {}.</p>".format(
        e(image), datetime.datetime.now().strftime("%d %b %Y %H:%M"), PLUGIN))
    o.append("<p>{} candidate lines, {:,.0f} ft in all.</p>".format(
        len(lines), sum(l["length"] for l in lines) * M_TO_FT))
    o.append("<h2>Line sets</h2>")
    if sets:
        o.append("<table><tr><th>Set</th><th>Azimuth (deg from north)</th><th>Share of "
                 "length</th><th>Lines</th><th>Length (ft)</th><th>Spacing, pattern (ft)</th>"
                 "<th>Spacing, neighbours (ft)</th></tr>")
        for s in sets:
            o.append("<tr><td>{}</td><td>{:.0f}</td><td>{:.0f}%</td><td>{}</td><td>{:,.0f}</td>"
                     "<td>{}</td><td>{}</td></tr>".format(
                         s["name"], s["az"], 100 * s["share"], s["n"],
                         total.get(s["name"], 0) * M_TO_FT,
                         "{:.0f}".format(s["acf"] * M_TO_FT) if s["acf"] else "-",
                         "{:.0f}".format(s["gap"] * M_TO_FT) if s["gap"] else "-"))
        o.append("</table><p>The pattern spacing is the first strong repeat of the line "
                 "pixels across the set's direction; the neighbour spacing is the median "
                 "distance between neighbouring parallel lines. When they agree, the set is "
                 "most likely a regular pattern of laterals. A spacing of a few rows (30 in "
                 "multiples) or of a sprayer or planter width suggests field operations instead."
                 "</p>")
    else:
        o.append("<p>No dominant direction: the lines found do not form a regular pattern.</p>")
    o.append("<h2>Settings</h2><table>")
    for k, lab in (("band", "Band"), ("polarity", "Tile lines are"),
                   ("res", "Working pixel size (m)"), ("width", "Line width (m)"),
                   ("flen", "Line filter length (m)"), ("detrend", "Detrend size (m)"),
                   ("thresh", "Threshold (z)"), ("min_len", "Minimum length (m)"),
                   ("gap", "Join gaps up to (m)"), ("edge", "Field edge ignored (m)"),
                   ("dirs", "Directions")):
        o.append("<tr><th>{}</th><td>{}</td></tr>".format(lab, e(str(p[k]))))
    o.append("</table><div class='box'><b>These are candidate lines from an image, not a "
             "survey.</b> Field roads, tillage, planter and sprayer tracks, crop rows and old "
             "fences also make lines. Confirm tile with a probe, a locator or a jetting camera "
             "before connecting to it, crossing it or relying on it, and mark the confirmed "
             "lines in the <i>confirmed</i> attribute.</div></body></html>")
    return "".join(o)


# ================================================================== scanned maps
class PlaceScan(_Base):
    SCAN, FIELD, EXTENT, ROTATION, OUTPUT = "SCAN", "FIELD", "EXTENT", "ROTATION", "OUTPUT"

    def name(self):
        return "placescan"

    def displayName(self):
        return self.tr("3. Place a scanned tile map")

    def shortHelpString(self):
        return self.tr(
            "First step in georeferencing a scanned or photographed paper tile map. Places "
            "the scan over the field (or an extent), at its own shape, so it shows on the map "
            "next to the imagery. Turn it with Rotation if the drawing's north is not up.\n\n"
            "Then make a line layer in the same CRS and draw links: each link starts on a "
            "point of the scan (a field corner, road intersection, building corner, outlet) "
            "and ends where that point really is on the imagery. Use at least 3 links (6 for "
            "a 2nd order fit), spread around the drawing, and run 4. Fit a scanned tile map "
            "to links.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(
            self.SCAN, self.tr("Scanned map (image file, need not have a CRS)")))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.FIELD, self.tr("Field boundary to place it on"),
            [QgsProcessing.TypeVectorPolygon], optional=True))
        self.addParameter(QgsProcessingParameterExtent(
            self.EXTENT, self.tr("Or an extent to place it in"), optional=True))
        self._num(self.ROTATION, self.tr("Rotation (degrees clockwise)"), 0.0, -360, 360)
        self.addParameter(QgsProcessingParameterRasterDestination(
            self.OUTPUT, self.tr("Placed scan")))

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsRasterLayer(parameters, self.SCAN, context)
        path = _raster_path(layer)
        src = self.parameterAsSource(parameters, self.FIELD, context)
        if src is not None:
            crs = context.project().crs() if context.project() else src.sourceCrs()
            if not crs.isValid() or crs.isGeographic():
                crs = src.sourceCrs()
            if crs.isGeographic():
                c = _union(src, QgsCoordinateReferenceSystem("EPSG:4326"), context)
                crs = _work_crs(crs, c.centroid().asPoint())
            bb = _union(src, crs, context).boundingBox()
        else:
            crs = self.parameterAsExtentCrs(parameters, self.EXTENT, context)
            bb = self.parameterAsExtent(parameters, self.EXTENT, context, crs)
            if bb is None or bb.isEmpty():
                raise QgsProcessingException(self.tr("Give a field boundary or an extent."))
            if crs.isGeographic():
                c = QgsPointXY(*_Tr(crs, QgsCoordinateReferenceSystem("EPSG:4326")).point(
                    bb.center().x(), bb.center().y()))
                pc = _work_crs(crs, c)
                bb = _Tr(crs, pc).geom(QgsGeometry.fromRect(bb)).boundingBox()
                crs = pc
        ds = gdal.Open(path)
        gt = G.place(ds.RasterXSize, ds.RasterYSize,
                     (bb.xMinimum(), bb.yMinimum(), bb.xMaximum(), bb.yMaximum()),
                     self.parameterAsDouble(parameters, self.ROTATION, context))
        out = self.parameterAsOutputLayer(parameters, self.OUTPUT, context)
        od = gdal.Translate(out, ds, format="GTiff", creationOptions=["COMPRESS=DEFLATE"])
        od.SetGeoTransform(gt)
        od.SetProjection(_gdal_wkt(crs))
        od.FlushCache()
        od = None
        feedback.pushInfo(self.tr("Placed in {}. Draw links from points on the scan to "
                                  "their true positions in a line layer in this CRS.").format(
            crs.authid()))
        return {self.OUTPUT: out}


METHODS = ["Helmert: shift, turn and scale (2+ links)",
           "Affine: also stretch and shear (3+ links)",
           "2nd order polynomial (6+ links)",
           "Thin plate spline: every link exact (10+ links)"]


class FitScan(_Base):
    PLACED, LINKS, METHOD, VECTORS, OUTPUT, LINES_OUT, RESID = (
        "PLACED", "LINKS", "METHOD", "VECTORS", "OUTPUT", "LINES_OUT", "RESID")

    def name(self):
        return "fitscan"

    def displayName(self):
        return self.tr("4. Fit a scanned tile map to links")

    def shortHelpString(self):
        return self.tr(
            "Georeferences a placed scan (from 3. Place a scanned tile map) with links drawn "
            "from points on the scan to where they really are. Each link is a line: its first "
            "vertex on the scan, its last vertex at the true position.\n\n"
            "Helmert and Affine move the image without resampling it and keep straight lines "
            "straight; use them for drafted or surveyed maps. 2nd order polynomial and thin "
            "plate spline bend the image, for stretched paper or sketches not to scale. "
            "The Link residuals layer shows how far each link's true point is from where the "
            "fit puts it: a link far worse than the others was probably misplaced.\n\n"
            "Lines already digitized on the placed scan (Lines to move) are moved with the "
            "same fit.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(self.PLACED,
                                                            self.tr("Placed scan")))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.LINKS, self.tr("Links (scan point to true point)"),
            [QgsProcessing.TypeVectorLine]))
        self.addParameter(QgsProcessingParameterEnum(self.METHOD, self.tr("Fit"), METHODS,
                                                     defaultValue=1))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.VECTORS, self.tr("Lines to move (digitized on the placed scan)"),
            [QgsProcessing.TypeVectorLine], optional=True))
        self.addParameter(QgsProcessingParameterRasterDestination(
            self.OUTPUT, self.tr("Georeferenced scan")))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.RESID, self.tr("Link residuals"), QgsProcessing.TypeVectorPoint))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.LINES_OUT, self.tr("Moved lines"), QgsProcessing.TypeVectorLine,
            optional=True, createByDefault=False))

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsRasterLayer(parameters, self.PLACED, context)
        path = _raster_path(layer)
        crs = layer.crs()
        links = self.parameterAsSource(parameters, self.LINKS, context)
        method = self.parameterAsEnum(parameters, self.METHOD, context)
        tr = _Tr(links.sourceCrs(), crs)
        src, dst, ids = [], [], []
        for f in links.getFeatures():
            g = QgsGeometry(f.geometry())
            if g.isNull() or g.isEmpty():
                continue
            g = tr.geom(g)
            parts = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            for p in parts:
                if len(p) >= 2:
                    src.append((p[0].x(), p[0].y()))
                    dst.append((p[-1].x(), p[-1].y()))
                    ids.append(f.id())
        need = [2, 3, 6, 10][method]
        if len(src) < need:
            raise QgsProcessingException(self.tr("This fit needs at least {} links; the layer "
                                                 "has {}.").format(need, len(src)))
        ds = gdal.Open(path)
        gt0 = ds.GetGeoTransform()
        out = self.parameterAsOutputLayer(parameters, self.OUTPUT, context)
        key = ["helmert", "affine", "poly2", None][method]
        if key:
            t = G.fit(src, dst, key)
            resid = t["residuals"]
            pred = G.apply(t, src)
        else:
            t, resid, pred = None, [0.0] * len(src), np.array(dst)
        if method in (0, 1):
            od = gdal.Translate(out, ds, format="GTiff", creationOptions=["COMPRESS=DEFLATE"])
            od.SetGeoTransform(G.geotransform_for_affine(t, gt0))
            od.SetProjection(_gdal_wkt(crs))
            od.FlushCache()
            od = None
        else:
            gcps = []
            for (sx, sy), (tx, ty) in zip(src, dst):
                col, row = G.to_pixel(gt0, sx, sy)
                gcps.append(gdal.GCP(tx, ty, 0.0, col, row))
            tmp = gdal.Translate("", ds, format="VRT", GCPs=gcps,
                                 outputSRS=_gdal_srs(crs))
            opts = {"tps": True} if method == 3 else {"polynomialOrder": 2}
            gdal.Warp(out, tmp, format="GTiff", dstSRS=_gdal_srs(crs), resampleAlg="bilinear",
                      dstAlpha=True, creationOptions=["COMPRESS=DEFLATE"], **opts)
            if method == 3:
                self._tmp = tmp
                self._tps = gdal.Transformer(tmp, None, ["METHOD=GCP_TPS"])
            self._gt0 = gt0
        # residuals
        rf = QgsFields()
        for n_, ty in (("link", QVariant.Int), ("residual_m", QVariant.Double),
                       ("residual_ft", QVariant.Double)):
            rf.append(QgsField(n_, ty))
        rs, rid = self.parameterAsSink(parameters, self.RESID, context, rf,
                                       QgsWkbTypes.Point, crs)
        for i, ((x, y), r) in enumerate(zip(dst, resid)):
            _add(rs, rf, QgsGeometry.fromPointXY(QgsPointXY(x, y)),
                 [ids[i], round(r, 2), round(r * M_TO_FT, 1)])
        rms = math.sqrt(sum(r * r for r in resid) / len(resid))
        if key:
            feedback.pushInfo(self.tr("RMS residual {:.2f} m ({:.1f} ft) over {} links.").format(
                rms, rms * M_TO_FT, len(src)))
            if "scale" in t:
                feedback.pushInfo(self.tr("Scale x{:.4f}, rotation {:.2f} deg.").format(
                    t["scale"], -t["rotation"]))
        result = {self.OUTPUT: out, self.RESID: rid, "RMS_M": rms}
        # moved lines
        vec = self.parameterAsSource(parameters, self.VECTORS, context)
        if vec is not None:
            sink, lid = self.parameterAsSink(parameters, self.LINES_OUT, context, vec.fields(),
                                             QgsWkbTypes.MultiLineString, crs)
            if sink is not None:
                vt = _Tr(vec.sourceCrs(), crs)
                for f in vec.getFeatures():
                    g = QgsGeometry(f.geometry())
                    if g.isNull() or g.isEmpty():
                        continue
                    g = vt.geom(g)
                    parts = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
                    newp = []
                    for p in parts:
                        pts = [(q.x(), q.y()) for q in p]
                        moved = self._move(t, method, pts)
                        newp.append([QgsPointXY(x, y) for x, y in moved])
                    nf = QgsFeature(vec.fields())
                    nf.setAttributes(f.attributes())
                    nf.setGeometry(QgsGeometry.fromMultiPolylineXY(newp))
                    sink.addFeature(nf, QgsFeatureSink.FastInsert)
                result[self.LINES_OUT] = lid
                _style_outputs(context, [(lid, _LineStyler())])
        _style_outputs(context, [(rid, _PointStyler())])
        return result

    def _move(self, t, method, pts):
        if method < 3:
            return [tuple(p) for p in G.apply(t, pts)]
        out = []
        for x, y in pts:
            col, row = G.to_pixel(self._gt0, x, y)
            ok, (tx, ty, _) = self._tps.TransformPoint(0, col, row)
            out.append((tx, ty))
        return out


class TraceScan(_Base):
    SCAN, FIELD, COLOR, TOL, RES, MIN_LEN, GAP, OUTPUT = (
        "SCAN", "FIELD", "COLOR", "TOL", "RES", "MIN_LEN", "GAP", "OUTPUT")

    def name(self):
        return "tracescan"

    def displayName(self):
        return self.tr("5. Trace tile lines on a scanned map")

    def shortHelpString(self):
        return self.tr(
            "Traces the lines drawn in one colour (the tile, often red, blue or black) on a "
            "georeferenced scan (from 4. Fit a scanned tile map to links), and writes them as "
            "lines. Pick the colour of the tile lines with the colour picker, and raise the "
            "tolerance if parts of the lines are missed or lower it if text and other "
            "linework are picked up. Lettering and symbols in the same colour give short "
            "pieces, dropped by the minimum length; check and edit the result.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(self.SCAN,
                                                            self.tr("Georeferenced scan")))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.FIELD, self.tr("Field boundary (only trace inside)"),
            [QgsProcessing.TypeVectorPolygon], optional=True))
        self.addParameter(QgsProcessingParameterColor(self.COLOR, self.tr("Colour of the tile "
                                                                          "lines"),
                                                      QColor(220, 30, 30), False))
        self._num(self.TOL, self.tr("Colour tolerance (0-441)"), 80.0, 1, 441)
        self._num(self.RES, self.tr("Working pixel size (m, 0 = the scan's own)"), 0.0, 0, 10)
        self._num(self.MIN_LEN, self.tr("Minimum line length (m)"), 15.0, 1, 2000)
        self._num(self.GAP, self.tr("Join pieces across gaps up to (m)"), 10.0, 0, 200)
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, self.tr("Traced tile lines"), QgsProcessing.TypeVectorLine))

    def processAlgorithm(self, parameters, context, feedback):
        layer = self.parameterAsRasterLayer(parameters, self.SCAN, context)
        path = _raster_path(layer)
        crs = layer.crs()
        if not crs.isValid() or crs.isGeographic():
            raise QgsProcessingException(self.tr("The scan must be georeferenced in a "
                                                 "projected CRS (run 3 and 4 first)."))
        unit = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), QgsUnitTypes.DistanceMeters)
        ds = gdal.Open(path)
        if ds.RasterCount < 3 and ds.GetRasterBand(1).GetColorTable() is None:
            gray = True
        else:
            gray = False
        res = self.parameterAsDouble(parameters, self.RES, context)
        wkt = _gdal_wkt(crs)
        src = self.parameterAsSource(parameters, self.FIELD, context)
        fg = _union(src, crs, context) if src is not None else None
        kw = {"format": "MEM", "dstSRS": wkt, "resampleAlg": "near"}
        if res > 0:
            kw.update(xRes=res / unit, yRes=res / unit)
        if fg is not None:
            bb = fg.boundingBox()
            kw["outputBounds"] = (bb.xMinimum(), bb.yMinimum(), bb.xMaximum(), bb.yMaximum())
        if ds.GetRasterBand(1).GetColorTable() is not None:
            ds = gdal.Translate("", ds, format="VRT", rgbExpand="rgb")
        wd = gdal.Warp("", ds, dstAlpha=False, **kw)
        gt = wd.GetGeoTransform()
        ny, nx = wd.RasterYSize, wd.RasterXSize
        if nx * ny > 80e6:
            raise QgsProcessingException(self.tr("The scan is {} x {} pixels: set a working "
                                                 "pixel size.").format(nx, ny))
        col = self.parameterAsColor(parameters, self.COLOR, context)
        tol = self.parameterAsDouble(parameters, self.TOL, context)
        if gray:
            a = wd.GetRasterBand(1).ReadAsArray().astype(float)
            lum = 0.299 * col.red() + 0.587 * col.green() + 0.114 * col.blue()
            ink = np.abs(a - lum) <= tol / math.sqrt(3)
        else:
            rgb = np.stack([wd.GetRasterBand(i).ReadAsArray() for i in (1, 2, 3)])
            ink = G.ink_mask(rgb, (col.red(), col.green(), col.blue()), tol)
        if fg is not None:
            ink &= _rasterize(fg, gt, (ny, nx), wkt)
        # close one-pixel breaks
        ink = L.box_blur(ink.astype(float), 1) >= 3
        feedback.pushInfo(self.tr("{:,} pixels of the line colour.").format(int(ink.sum())))
        feedback.setProgress(30)
        # trace in metres: scale the geotransform to metres, then back
        gtm = tuple(v * unit for v in gt)
        lines = L.trace(ink.astype(float), np.zeros(ink.shape), gtm, 0.5,
                        self.parameterAsDouble(parameters, self.MIN_LEN, context),
                        self.parameterAsDouble(parameters, self.GAP, context), 20.0)
        fields = QgsFields()
        for n_, ty in (("id", QVariant.Int), ("length_m", QVariant.Double),
                       ("length_ft", QVariant.Double), ("azimuth", QVariant.Double)):
            fields.append(QgsField(n_, ty))
        sink, lid = self.parameterAsSink(parameters, self.OUTPUT, context, fields,
                                         QgsWkbTypes.LineString, crs)
        for i, l in enumerate(lines):
            g = QgsGeometry.fromPolylineXY([QgsPointXY(x / unit, y / unit) for x, y in l["pts"]])
            _add(sink, fields, g, [i + 1, round(l["length"], 1),
                                   round(l["length"] * M_TO_FT, 0), round(l["azimuth"], 1)])
        feedback.pushInfo(self.tr("{} lines, {:,.0f} ft.").format(
            len(lines), sum(l["length"] for l in lines) * M_TO_FT))
        _style_outputs(context, [(lid, _LineStyler(color="0,120,255", width="0.7"))])
        return {self.OUTPUT: lid}
