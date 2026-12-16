"""Saturated Buffers: a QGIS Processing algorithm.

Finds where saturated buffers fit along ditches and streams below tile outlets,
lays out the distribution pipe and estimates the flow and nitrate treated.
"""
import math
import os

import numpy as np
from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsFillSymbol,
    QgsGeometry,
    QgsLineString,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPoint,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterRasterLayer,
    QgsRectangle,
    QgsRendererCategory,
    QgsUnitTypes,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.PyQt.QtGui import QIcon

from . import report, sda
from .core import hydraulics as H
from .core import siting as S
from .core import soil as Soil

FT_PER_M = 1.0 / 0.3048
ZUNITS = ["Feet", "Metres"]
SOILS = ["SSURGO (USDA Soil Data Access, needs the internet)", "The values typed below"]
GOOD, POSSIBLE, NOT = "Good", "Possible", "Not suitable"
COLOURS = {GOOD: "#33a02c", POSSIBLE: "#ff9f1c", NOT: "#e31a1c",
           S.OK: "#33a02c", S.CHECK: "#ff9f1c", S.NO: "#e31a1c"}
_POST = {}


def _ft_per_unit(crs):
    try:
        from qgis.core import Qgis
        m = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), Qgis.DistanceUnit.Meters)
    except (ImportError, AttributeError):
        m = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), QgsUnitTypes.DistanceMeters)
    return m * FT_PER_M


def _float(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


class _Styler(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, kind, field):
        super().__init__()
        self.kind, self.field = kind, field

    def postProcessLayer(self, layer, context, feedback):
        if not isinstance(layer, QgsVectorLayer):
            return
        try:
            cats = []
            for v in ((S.OK, S.CHECK, S.NO) if self.kind == "stations"
                      else (GOOD, POSSIBLE, NOT)):
                c = COLOURS[v]
                if self.kind == "sites":
                    sym = QgsMarkerSymbol.createSimple(
                        {"name": "circle", "color": c, "size": "4", "outline_color": "#000000"})
                elif self.kind == "stations":
                    sym = QgsMarkerSymbol.createSimple(
                        {"name": "circle", "color": c, "size": "1.4", "outline_style": "no"})
                elif self.kind == "pipes":
                    sym = QgsLineSymbol.createSimple({"color": c, "width": "1.1"})
                else:
                    sym = QgsFillSymbol.createSimple(
                        {"color": "{},{},{},85".format(*(int(c[i:i + 2], 16) for i in (1, 3, 5))),
                         "outline_color": c, "outline_width": "0.3"})
                cats.append(QgsRendererCategory(v, sym, v))
            layer.setRenderer(QgsCategorizedSymbolRenderer(self.field, cats))
            layer.triggerRepaint()
        except Exception:  # noqa: BLE001  (styling is a nicety)
            pass


class _Dem:
    """Bilinear ground elevation (ft) at points in feet of the DEM's CRS."""

    def __init__(self, layer, box, xf, zf):
        from osgeo import gdal
        src = gdal.Open(layer.source())
        if src is None:
            raise QgsProcessingException("Could not open the DEM with GDAL.")
        gt = src.GetGeoTransform()
        if gt[2] or gt[4]:
            raise QgsProcessingException("The DEM is rotated: warp it to a north-up grid first.")
        c0 = max(int((box.xMinimum() - gt[0]) / gt[1]) - 2, 0)
        c1 = min(int((box.xMaximum() - gt[0]) / gt[1]) + 3, src.RasterXSize)
        r0 = max(int((box.yMaximum() - gt[3]) / gt[5]) - 2, 0)
        r1 = min(int((box.yMinimum() - gt[3]) / gt[5]) + 3, src.RasterYSize)
        if c1 - c0 < 2 or r1 - r0 < 2:
            raise QgsProcessingException("The DEM does not cover the tile outlets.")
        if (c1 - c0) * (r1 - r0) > 150_000_000:
            raise QgsProcessingException("The outlets cover too much of the DEM to read at once: "
                                         "run the tool for a smaller area.")
        band = src.GetRasterBand(1)
        a = band.ReadAsArray(c0, r0, c1 - c0, r1 - r0).astype("float32")
        nd = band.GetNoDataValue()
        if nd is not None:
            a[a == np.float32(nd)] = np.nan
        self.a = a * np.float32(zf)
        self.x0 = (gt[0] + c0 * gt[1]) * xf
        self.y0 = (gt[3] + r0 * gt[5]) * xf
        self.dx, self.dy = gt[1] * xf, gt[5] * xf

    @property
    def cell(self):
        return min(abs(self.dx), abs(self.dy))

    def __call__(self, x, y):
        c = (x - self.x0) / self.dx - 0.5
        r = (y - self.y0) / self.dy - 0.5
        i, j = int(math.floor(r)), int(math.floor(c))
        if i < 0 or j < 0 or i + 1 >= self.a.shape[0] or j + 1 >= self.a.shape[1]:
            return None
        u, v = r - i, c - j
        z = ((1 - u) * ((1 - v) * self.a[i, j] + v * self.a[i, j + 1])
             + u * ((1 - v) * self.a[i + 1, j] + v * self.a[i + 1, j + 1]))
        return float(z) if math.isfinite(z) else None


class SaturatedBufferAlgorithm(QgsProcessingAlgorithm):
    CHANNELS, DEM, Z_UNITS = "CHANNELS", "DEM", "Z_UNITS"
    NETWORK, OUTLETS, AREA_FIELD, AREA = "NETWORK", "OUTLETS", "AREA_FIELD", "AREA"
    COEF, LAND, MAX_DIST = "COEF", "LAND", "MAX_DIST"
    SOIL, K, RESTR, OM = "SOIL", "K", "RESTR", "OM"
    WIDTH, MAX_WIDTH, MAX_LEN, MIN_LEN, TARGET = ("WIDTH", "MAX_WIDTH", "MAX_LEN", "MIN_LEN",
                                                  "TARGET")
    WT, PIPE_DEPTH, MAX_BANK, MIN_OM, MIN_FIELD = ("WT", "PIPE_DEPTH", "MAX_BANK", "MIN_OM",
                                                   "MIN_FIELD")
    LAMBDA, POROSITY, CONC, STATION, LEVEL_STEP = ("LAMBDA", "POROSITY", "CONC", "STATION",
                                                   "LEVEL_STEP")
    SITES, PIPES, BUFFERS, STATIONS = "SITES", "PIPES", "BUFFERS", "STATIONS"
    REPORT, CSV = "REPORT", "CSV"

    def tr(self, s):
        return QCoreApplication.translate("SaturatedBuffer", s)

    def createInstance(self):
        return SaturatedBufferAlgorithm()

    def name(self):
        return "saturatedbuffer"

    def displayName(self):
        return self.tr("Saturated buffers")

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def shortHelpString(self):
        return self.tr(
            "<p>Finds where a saturated buffer fits along the ditch or stream below each tile "
            "outlet, lays out its distribution pipe, and estimates the flow and nitrate it "
            "would treat.</p>"
            "<p><b>Outlets</b>: from a Drainage Network of the Illini tools (its drained area and "
            "tile elevations are used), from a point layer, or both.</p>"
            "<p><b>Bank stations</b>: the DEM is sampled square to the channel on the outlet's "
            "side. Each station is rated against NRCS Code 604: bank no higher than 8 ft, at "
            "least 1.2% organic matter in the top 2.5 ft, and a head toward the channel. Sand or "
            "gravel layers, an unmapped restrictive layer and water surfacing in the buffer are "
            "marked Check.</p>"
            "<p><b>Width</b>: 0 uses the width that removes the most nitrate (McEachran et al., "
            "2020), no less than the 30 ft of Code 604.</p>"
            "<p><b>Pipe</b>: runs from the outlet along the usable bank until it takes the target "
            "share of the drainage system capacity or reaches the longest length. It is split "
            "where the ground needs a new water level (another control structure).</p>"
            "<p><b>Rating</b>: <i>Good</i> takes at least 5% of the drainage system capacity with "
            "nothing to check; <i>Possible</i> takes less or has something to check.</p>"
            "<p>The <b>CSV</b> pastes into the Saturated Buffer Design workbook, which works out "
            "the annual nitrate load removed from daily drain flows.</p>"
            "<p>A screen for planning. Confirm the soil, the restrictive layer, the conductivity "
            "and the stability of the bank on site.</p>")

    def _num(self, name, label, default, lo, hi, advanced=False):
        p = QgsProcessingParameterNumber(name, self.tr(label), QgsProcessingParameterNumber.Double,
                                         defaultValue=default, minValue=lo, maxValue=hi)
        if advanced:
            p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.CHANNELS, self.tr("Ditches and streams (centerlines)"),
            [QgsProcessing.TypeVectorLine]))
        self.addParameter(QgsProcessingParameterRasterLayer(
            self.DEM, self.tr("DEM (bare earth, not sink-filled)")))
        self.addParameter(QgsProcessingParameterEnum(
            self.Z_UNITS, self.tr("Elevation units of the DEM and the network"), options=ZUNITS,
            defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.NETWORK, self.tr("Drainage network (Illini tools)"),
            [QgsProcessing.TypeVectorLine], optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.OUTLETS, self.tr("Tile outlets (points)"),
            [QgsProcessing.TypeVectorPoint], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.AREA_FIELD, self.tr("Outlet points: field with the drained area (acres)"),
            parentLayerParameterName=self.OUTLETS, optional=True))
        self._num(self.AREA, "Outlet points: drained area where there is no field (acres)", 40.0,
                  0.01, 100000.0)
        self._num(self.COEF, "Drainage coefficient (in/day)", 0.375, 0.01, 10.0)
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.LAND, self.tr("Land that can be used for the buffer"),
            [QgsProcessing.TypeVectorPolygon], optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.SOIL, self.tr("Soil properties from"), options=SOILS, defaultValue=0))
        self._num(self.K, "Typed soil: saturated hydraulic conductivity (ft/day)", 2.0, 0.001,
                  10000.0)
        self._num(self.RESTR, "Depth to the restrictive layer, typed or where SSURGO maps none "
                  "(ft)", 6.5, 1.5, 50.0)
        self._num(self.OM, "Typed soil: organic matter in the top 2.5 ft (%)", 2.0, 0.0, 100.0)
        self._num(self.WIDTH, "Buffer width, pipe to top of bank (ft; 0 = best for nitrate)", 0.0,
                  0.0, 1000.0)
        self._num(self.MAX_WIDTH, "Widest buffer when the best width is used (ft)", 100.0, 30.0,
                  1000.0)
        self._num(self.MAX_LEN, "Longest distribution pipe (ft)", 1000.0, 50.0, 20000.0)
        self._num(self.TARGET, "Stop the pipe at this share of the drainage capacity (%)", 100.0,
                  1.0, 100.0)
        self._num(self.WT, "Water table below the ground at the pipe (ft)", 1.0, 0.0, 10.0)
        self._num(self.PIPE_DEPTH, "Depth of the distribution pipe (ft)", 2.5, 2.0, 15.0)
        self._num(self.CONC, "Nitrate-N in the tile water (mg/L)", 12.0, 0.0, 1000.0)
        self._num(self.LAMBDA, "Nitrate removal coefficient (1/day)", 0.1, 0.0001, 100.0,
                  advanced=True)
        self._num(self.POROSITY, "Effective porosity", 0.1, 0.01, 0.6, advanced=True)
        self._num(self.MAX_BANK, "Highest bank (ft)", 8.0, 0.5, 100.0, advanced=True)
        self._num(self.MIN_OM, "Least organic matter in the top 2.5 ft (%)", 1.2, 0.0, 100.0,
                  advanced=True)
        self._num(self.MIN_LEN, "Shortest distribution pipe (ft)", 100.0, 25.0, 20000.0,
                  advanced=True)
        self._num(self.LEVEL_STEP, "Change of ground along the pipe held by one water level (ft)",
                  1.0, 0.1, 3.0, advanced=True)
        self._num(self.MIN_FIELD, "Tile backed up: least depth to water wanted in the field (ft)",
                  3.0, 0.0, 20.0, advanced=True)
        self._num(self.MAX_DIST, "Farthest channel from an outlet (ft)", 200.0, 1.0, 10000.0,
                  advanced=True)
        self._num(self.STATION, "Distance between bank stations (ft)", 25.0, 5.0, 200.0,
                  advanced=True)
        for key, label, kind in (
                (self.SITES, "Buffer sites", QgsProcessing.TypeVectorPoint),
                (self.PIPES, "Distribution pipes", QgsProcessing.TypeVectorLine),
                (self.BUFFERS, "Buffer areas", QgsProcessing.TypeVectorPolygon),
                (self.STATIONS, "Bank stations", QgsProcessing.TypeVectorPoint)):
            self.addParameter(QgsProcessingParameterFeatureSink(key, self.tr(label), kind))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.REPORT, self.tr("Report"), "HTML files (*.html)", optional=True,
            createByDefault=False))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.CSV, self.tr("Sites for the design workbook"), "CSV files (*.csv)",
            optional=True, createByDefault=False))

    def checkParameterValues(self, parameters, context):
        if (self.parameterAsSource(parameters, self.NETWORK, context) is None
                and self.parameterAsSource(parameters, self.OUTLETS, context) is None):
            return False, self.tr("Give a drainage network, a layer of tile outlets, or both.")
        w = self.parameterAsDouble(parameters, self.WIDTH, context)
        if 0 < w < 5:
            return False, self.tr("The buffer width is 0 (best for nitrate) or at least 5 ft.")
        return super().checkParameterValues(parameters, context)

    # ------------------------------------------------------------- inputs
    def _parts(self, source, crs, context):
        tr = QgsCoordinateTransform(source.sourceCrs(), crs, context.transformContext())
        for f in source.getFeatures():
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            g.transform(tr)
            yield f, g

    def _channels(self, source, crs, context, xf):
        geoms = []
        for _, g in self._parts(source, crs, context):
            geoms.append(QgsGeometry.fromMultiPolylineXY(
                g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]))
        if not geoms:
            raise QgsProcessingException(self.tr("The ditches and streams layer has no lines."))
        merged = QgsGeometry.unaryUnion(geoms).mergeLines()
        lines = merged.asMultiPolyline() if merged.isMultipart() else [merged.asPolyline()]
        return [S.Channel([(p.x() * xf, p.y() * xf) for p in ln]) for ln in lines if len(ln) > 1]

    def _outlets_from_network(self, source, crs, context, xf, zf, coef, feedback):
        names = [f.name() for f in source.fields()]
        need = ("id", "ds_link", "FLOW_LENGTH", "DRAIN_SPACE")
        missing = [n for n in need if n not in names]
        if missing:
            raise QgsProcessingException(self.tr(
                "The drainage network has no {}: use a Drainage Network from the Illini layout or "
                "design tools, or give the outlets as points.").format(", ".join(missing)))
        links = {}
        for f, g in self._parts(source, crs, context):
            if not QgsWkbTypes.hasZ(g.wkbType()):
                raise QgsProcessingException(self.tr(
                    "The drainage network has no tile elevations (Z)."))
            hm = QgsWkbTypes.hasM(g.wkbType())
            pts = [(v.x() * xf, v.y() * xf, v.z() * zf, v.m() * zf if hm else math.nan)
                   for v in g.vertices()]
            length, space = _float(f["FLOW_LENGTH"]), _float(f["DRAIN_SPACE"])
            links[int(f["id"])] = {
                "ds": int(_float(f["ds_link"]) or 0), "pts": pts,
                "acres": (length or 0.0) * (space or 0.0) / H.SQ_FT_PER_ACRE}
        out = []
        for lid, ln in links.items():
            if ln["ds"] in links:
                continue

            def root(k):
                seen = set()
                while links[k]["ds"] in links and k not in seen:
                    seen.add(k)
                    k = links[k]["ds"]
                return k
            lines = [v["pts"] for k, v in links.items() if root(k) == lid]
            pts, back, far = ln["pts"], 0.0, ln["pts"][0]
            for a, b in zip(reversed(pts), list(reversed(pts))[1:]):
                back += math.dist(a[:2], b[:2])
                if back >= 50.0:
                    far = b
                    break
            out.append({"site": "Tile {}".format(lid), "xy": pts[-1][:2], "from": far[:2],
                        "acres": ln["acres"], "lines": lines, "invert": pts[-1][2]})
        return out

    def _outlets_from_points(self, source, field, acres, crs, context, xf):
        out = []
        for f, g in self._parts(source, crs, context):
            p = g.asMultiPoint()[0] if g.isMultipart() else g.asPoint()
            a = _float(f[field]) if field else None
            xy = (p.x() * xf, p.y() * xf)
            out.append({"site": "Outlet {}".format(f.id()), "xy": xy, "from": xy,
                        "acres": a if a and a > 0 else acres, "lines": None, "invert": None})
        return out

    def _soils(self, geom, crs, context, wt, restr, feedback):
        """[(geometry in crs, soil summary or None, map unit name), ...] from SSURGO."""
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        g = QgsGeometry(geom)
        g.transform(QgsCoordinateTransform(crs, wgs, context.transformContext()))
        try:
            rows = sda.run_query(sda.clipped_mapunits_sql(g.asWkt(7)), feedback)
            keys = sorted({r["cokey"] for r in rows if r.get("cokey")})
            hz = sda.run_query(sda.horizons_sql(keys), feedback) if keys else []
            rs = sda.run_query(sda.restrictions_sql(keys), feedback) if keys else []
        except sda.SdaError as e:
            raise QgsProcessingException(self.tr(
                "{}\nTry again later, or set 'Soil properties from' to the typed values.").format(e))
        if not rows:
            raise QgsProcessingException(self.tr(
                "SSURGO has no soil map along these channels. Set 'Soil properties from' to the "
                "typed values."))
        horizons, restrict = {}, {str(r["cokey"]): _float(r["resdept_r"]) for r in rs}
        for h in hz:
            horizons.setdefault(str(h["cokey"]), []).append({
                "top": _float(h["hzdept_r"]), "bottom": _float(h["hzdepb_r"]),
                "ksat": _float(h["ksat_r"]), "om": _float(h["om_r"])})
        back = QgsCoordinateTransform(wgs, crs, context.transformContext())
        out = []
        for r in rows:
            poly = QgsGeometry.fromWkt(r["wkt"])
            poly.transform(back)
            key = str(r.get("cokey"))
            hs = [h for h in horizons.get(key, [])
                  if h["top"] is not None and h["bottom"] is not None]
            out.append((poly, Soil.summarize(hs, restrict.get(key), wt, restr), r["muname"]))
        feedback.pushInfo(self.tr("SSURGO: {} map unit(s) along the channels.").format(
            len({r["mukey"] for r in rows})))
        return out

    # ---------------------------------------------------------------- run
    def processAlgorithm(self, parameters, context, feedback):
        dem_layer = self.parameterAsRasterLayer(parameters, self.DEM, context)
        if dem_layer is None:
            raise QgsProcessingException(self.tr("Could not load the DEM."))
        crs = dem_layer.crs()
        if not crs.isValid() or crs.isGeographic():
            raise QgsProcessingException(self.tr(
                "The DEM must be in a projected coordinate system (metres or feet)."))
        xf = _ft_per_unit(crs)
        zf = 1.0 if self.parameterAsEnum(parameters, self.Z_UNITS, context) == 0 else FT_PER_M
        P = {k: self.parameterAsDouble(parameters, k, context) for k in (
            self.AREA, self.COEF, self.K, self.RESTR, self.OM, self.WIDTH, self.MAX_WIDTH,
            self.MAX_LEN, self.MIN_LEN, self.TARGET, self.WT, self.PIPE_DEPTH, self.CONC,
            self.LAMBDA, self.POROSITY, self.MAX_BANK, self.MIN_OM, self.LEVEL_STEP,
            self.MIN_FIELD, self.MAX_DIST, self.STATION)}
        if P[self.WT] >= P[self.PIPE_DEPTH]:
            feedback.reportError(self.tr(
                "The managed water table is below the distribution pipe: no water would enter."))
            raise QgsProcessingException(self.tr(
                "Set the pipe deeper than the water table at the pipe."))
        p = {"wt": P[self.WT], "max_bank": P[self.MAX_BANK], "min_om": P[self.MIN_OM],
             "porosity": P[self.POROSITY], "lam": P[self.LAMBDA], "conc": P[self.CONC],
             "level_step": P[self.LEVEL_STEP], "max_len": P[self.MAX_LEN],
             "min_len": P[self.MIN_LEN], "start_gap": 100.0,
             "target_share": P[self.TARGET] / 100.0}

        channels = self._channels(self.parameterAsSource(parameters, self.CHANNELS, context),
                                  crs, context, xf)
        outlets = []
        src = self.parameterAsSource(parameters, self.NETWORK, context)
        if src is not None:
            outlets += self._outlets_from_network(src, crs, context, xf, zf, P[self.COEF], feedback)
        src = self.parameterAsSource(parameters, self.OUTLETS, context)
        if src is not None:
            fld = self.parameterAsFields(parameters, self.AREA_FIELD, context)
            outlets += self._outlets_from_points(src, fld[0] if fld else None, P[self.AREA], crs,
                                                 context, xf)
        if not outlets:
            raise QgsProcessingException(self.tr("There are no tile outlets."))
        feedback.pushInfo(self.tr("{} tile outlet(s), {} channel line(s).").format(
            len(outlets), len(channels)))

        # the channel, place along it and side of each outlet
        for o in outlets:
            d, i = min((c.project(o["xy"])[0], i) for i, c in enumerate(channels))
            o["dist"], o["ch"] = d, i if d <= P[self.MAX_DIST] else None
            o["start"] = channels[i].project(o["xy"])[1]
            o["side"] = channels[i].project(o["from"])[2]
            o["side_sure"] = channels[i].project(o["from"])[0] > 2.0
        near = [o for o in outlets if o["ch"] is not None]
        land = None
        src = self.parameterAsSource(parameters, self.LAND, context)
        if src is not None:
            land = QgsGeometry.unaryUnion([g for _, g in self._parts(src, crs, context)])
        max_w = P[self.WIDTH] or P[self.MAX_WIDTH]
        soils, dem = [], None
        uniform = {"k": P[self.K], "restr": P[self.RESTR], "mapped": True, "om": P[self.OM],
                   "high_k": False}
        if near:
            reach = P[self.MAX_LEN] + 200.0
            pieces = []
            for o in near:
                c = channels[o["ch"]]
                lo, hi = max(o["start"] - reach, 0.0), min(o["start"] + reach, c.length)
                inner = [pt for pt, s in zip(c.pts, c.s) if lo < s < hi]
                pieces.append(QgsGeometry.fromPolylineXY(
                    [QgsPointXY(x / xf, y / xf) for x, y in [c.at(lo)] + inner + [c.at(hi)]]))
            corridor = QgsGeometry.unaryUnion(pieces)
            box = QgsRectangle(corridor.boundingBox())
            box.grow((max_w + 130.0) / xf)
            dem = _Dem(dem_layer, box, xf, zf)
            if self.parameterAsEnum(parameters, self.SOIL, context) == 0:
                feedback.setProgressText(self.tr("Soils from SSURGO"))
                area = corridor.buffer((max_w + 110.0) / xf, 4).simplify(5.0 / xf)
                soils = self._soils(area, crs, context, P[self.WT], P[self.RESTR], feedback)
        feedback.setProgress(20)

        def soil_at(x, y):
            if not soils:
                return uniform
            pt = QgsGeometry.fromPointXY(QgsPointXY(x / xf, y / xf))
            for g, s, _ in soils:
                if g.intersects(pt):
                    return s
            return None

        taken = []                                   # pipes already placed
        self._start_sinks(parameters, context, crs)
        rows = []
        order = sorted(outlets, key=lambda o: -o["acres"])     # the larger systems choose first
        for n, o in enumerate(order):
            if feedback.isCanceled():
                break
            rows.append(self._site(o, channels, dem, soil_at, land, taken, p, P, xf, feedback))
            feedback.setProgress(20 + 70 * (n + 1) / len(order))
        ranked = sorted((r for r in rows if r["rating"] != NOT), key=lambda r: -r["n_lb_day"])
        for i, r in enumerate(ranked, 1):
            r["rank"] = i
        for r in rows:
            self._write_site(r, p, P, xf, zf)
        rows.sort(key=lambda r: r.get("rank") or 1e9)

        out = dict(self._ids)
        path = self.parameterAsFileOutput(parameters, self.REPORT, context)
        if path:
            settings = [(d.description(), self._shown(d, parameters, context))
                        for d in self.parameterDefinitions()
                        if isinstance(d, (QgsProcessingParameterNumber, QgsProcessingParameterEnum))]
            report.write_html(path, rows, settings)
            out[self.REPORT] = path
        path = self.parameterAsFileOutput(parameters, self.CSV, context)
        if path:
            report.write_csv(path, rows)
            out[self.CSV] = path
        for r in rows:
            if r["rating"] == NOT:
                feedback.pushInfo(self.tr("{}: not suitable ({}).").format(r["site"], r["flags"]))
            else:
                feedback.pushInfo(self.tr(
                    "{}: {}. {:,.0f} ft of pipe, {:.0f} ft wide, takes {:.1f}% of the drainage "
                    "system capacity and removes {:.0f}% of the nitrate in it.{}").format(
                    r["site"], r["rating"].lower(), r["length_ft"], r["width_ft"], r["share_pct"],
                    r["removal_pct"], " Check: " + r["flags"] + "." if r["flags"] else ""))
        for key, kind, field in ((self.SITES, "sites", "rating"), (self.PIPES, "pipes", "rating"),
                                 (self.BUFFERS, "buffers", "rating"),
                                 (self.STATIONS, "stations", "status")):
            dest = self._ids.get(key)
            if dest and context.willLoadLayerOnCompletion(dest):
                _POST[dest] = _Styler(kind, field)
                context.layerToLoadOnCompletionDetails(dest).setPostProcessor(_POST[dest])
        return out

    def _shown(self, d, parameters, context):
        if isinstance(d, QgsProcessingParameterEnum):
            return d.options()[self.parameterAsEnum(parameters, d.name(), context)]
        return "{:g}".format(self.parameterAsDouble(parameters, d.name(), context))

    # ---------------------------------------------------------- one outlet
    def _site(self, o, channels, dem, soil_at, land, taken, p, P, xf, feedback):
        row = {"site": o["site"], "xy": o["xy"], "drained_ac": o["acres"],
               "coef_in_day": P[self.COEF], "porosity": p["porosity"], "lambda_day": p["lam"],
               "no3_mg_l": p["conc"], "rating": NOT, "rank": None, "stations": [],
               "design": None, "n_lb_day": 0.0}
        if o["ch"] is None:
            row["flags"] = "no ditch or stream within {:g} ft of the outlet".format(
                P[self.MAX_DIST])
            return row
        ch = channels[o["ch"]]
        step = P[self.STATION]
        n = int((p["max_len"] + p["start_gap"]) / step) + 1
        chain = [o["start"] + i * step for i in range(-n, n + 1)]
        chain = [s for s in chain if 0.0 <= s <= ch.length]
        z_step = min(max(dem.cell / 2.0, 0.5), 2.0)
        others = [QgsGeometry.fromPolylineXY([QgsPointXY(*q) for q in c.pts]) for c in channels]

        def rate(side, width):
            sts = []
            for s in chain:
                sec = S.bank_section(ch, s, side, dem, z_step)
                if sec is None:
                    sts.append(None)
                    continue
                x, y = S.offset_point(sec, sec["top_off"] + width)

                def clear(px, py, st):
                    pt = QgsGeometry.fromPointXY(QgsPointXY(px, py))
                    if land is not None and not land.contains(
                            QgsGeometry.fromPointXY(QgsPointXY(px / xf, py / xf))):
                        return "outside the land for the buffer"
                    if min(g.distance(pt) for g in others) < 0.8 * (st["top_off"] + width):
                        return "nearer to another reach of the channel"
                    if any(g.distance(pt) < width for g in taken):
                        return "used by the buffer of another outlet"
                    return None
                sts.append(S.rate_station(sec, width, dem, soil_at(x, y), p, clear))
            return sts

        p = dict(p, capacity=H.system_capacity(o["acres"], P[self.COEF]))
        tries = []
        for side in ((o["side"],) if o["side_sure"] else (1, -1)):
            width, opt = P[self.WIDTH], None
            first = rate(side, width or 30.0)
            m = S.mean_heads(first)
            if m is not None:
                opt = H.optimal_width(m[0], m[1], m[2], p["porosity"], p["lam"])
            if not width:
                width = min(max(opt or 30.0, 30.0), P[self.MAX_WIDTH])
                width = round(width / 5.0) * 5.0
            sts = first if width == (P[self.WIDTH] or 30.0) else rate(side, width)
            d = S.design_site(sts, o["start"], width, p)
            tries.append((d["lb_day"] if d else -1.0, side, width, sts, d))
        _, side, width, sts, d = max(tries, key=lambda t: t[0])
        row["stations"], row["width_ft"] = [s for s in sts if s is not None], width
        if d is None:
            why = {}
            for s in row["stations"]:
                if s["status"] == S.NO and abs(s["s"] - o["start"]) <= p["start_gap"] + p["min_len"]:
                    for r in s["reasons"]:
                        why[r] = why.get(r, 0) + 1
            row["flags"] = ("; ".join(sorted(why, key=why.get, reverse=True)[:3])
                            or ("no channel bank shows in the DEM" if not row["stations"] else
                                "less than {:g} ft of usable bank".format(p["min_len"])))
            return row
        flags = list(d["flags"])
        if not o["side_sure"]:
            flags.append("outlet lies on the channel line: confirm the side")
        wet = shallow = None
        if o["lines"]:
            wet, shallow = S.backed_up_tile(o["lines"], d["reaches"][0]["level"], P[self.MIN_FIELD])
            if shallow > 0:
                flags.append("backs up {:,.0f} ft of tile with less than {:g} ft to water".format(
                    shallow, P[self.MIN_FIELD]))
        if d["share"] < 0.05:
            flags.append("takes less than 5% of the drainage system capacity (Code 604 then asks for as much as "
                         "the bank allows)")
        if width < 30.0:
            flags.append("narrower than the 30 ft of Code 604")
        for r in d["reaches"]:
            taken.append(QgsGeometry.fromPolylineXY([QgsPointXY(*s["xy"]) for s in r["pts"]]))
        row.update({
            "design": d, "rating": POSSIBLE if flags else GOOD, "flags": "; ".join(flags),
            "length_ft": d["length"], "k_ft_day": d["k"], "restr_ft": d["restr"],
            "wt_ft": d["wt"], "drop_ft": d["drop"], "max_bank_ft": d["max_bank"],
            "om_pct": d["om"], "structures": len(d["reaches"]), "backed_ft": wet,
            "opt_width_ft": H.optimal_width(d["k"], d["h1"], d["h2"], p["porosity"], p["lam"]),
            "shallow_ft": shallow, "q_cuft_day": d["q"], "share_pct": 100.0 * d["share"],
            "days": d["days"], "removal_pct": 100.0 * d["removal"], "n_lb_day": d["lb_day"],
            "pipe_in": d["size"], "board_ft": d["reaches"][0]["level"], "fall_ft": d["fall"]})
        return row

    # ------------------------------------------------------------- output
    SITE_FIELDS = [
        ("site", "S"), ("rank", "I"), ("rating", "S"), ("drained_ac", 2), ("length_ft", 1),
        ("width_ft", 1), ("opt_width_ft", 1), ("k_ft_day", 3), ("restr_ft", 2), ("om_pct", 2),
        ("wt_ft", 2), ("drop_ft", 2), ("max_bank_ft", 2), ("fall_ft", 2), ("structures", "I"),
        ("board_ft", 2), ("pipe_in", "I"), ("q_cuft_day", 1), ("share_pct", 2), ("days", 2),
        ("removal_pct", 1), ("n_lb_day", 3), ("backed_ft", 0), ("shallow_ft", 0), ("flags", "S")]
    STATION_FIELDS = [
        ("site", "S"), ("station_ft", 1), ("status", "S"), ("bank_ft", 2), ("ground_ft", 2),
        ("channel_ft", 2), ("k_ft_day", 3), ("restr_ft", 2), ("om_pct", 2), ("q_sqft_day", 3),
        ("reasons", "S")]

    @staticmethod
    def _qfields(spec):
        fs = QgsFields()
        for name, t in spec:
            fs.append(QgsField(name, {"S": QVariant.String, "I": QVariant.Int}.get(
                t, QVariant.Double)))
        return fs

    @staticmethod
    def _values(spec, rec):
        out = []
        for name, t in spec:
            v = rec.get(name)
            if v is None or t == "S":
                out.append(v)
            else:
                out.append(int(v) if t == "I" else round(float(v), t))
        return out

    def _start_sinks(self, parameters, context, crs):
        self._ids, self._sinks, self._fs = {}, {}, {}
        pipe = [("site", "S"), ("reach", "I"), ("rating", "S"), ("length_ft", 1), ("board_ft", 2),
                ("invert_ft", 2), ("size_in", "I"), ("q_cuft_day", 1)]
        area = [("site", "S"), ("rating", "S"), ("width_ft", 1), ("area_ac", 3)]
        self._pipe_spec, self._area_spec = pipe, area
        for key, spec, wkb in ((self.SITES, self.SITE_FIELDS, QgsWkbTypes.Point),
                               (self.PIPES, pipe, QgsWkbTypes.LineStringZM),
                               (self.BUFFERS, area, QgsWkbTypes.MultiPolygon),
                               (self.STATIONS, self.STATION_FIELDS, QgsWkbTypes.Point)):
            self._fs[key] = self._qfields(spec)
            self._sinks[key], self._ids[key] = self.parameterAsSink(
                parameters, key, context, self._fs[key], wkb, crs)

    def _add(self, key, geom, values):
        f = QgsFeature(self._fs[key])
        f.setGeometry(geom)
        f.setAttributes(values)
        self._sinks[key].addFeature(f, QgsFeatureSink.FastInsert)

    def _write_site(self, r, p, P, xf, zf):
        def pt(xy):
            return QgsPointXY(xy[0] / xf, xy[1] / xf)
        self._add(self.SITES, QgsGeometry.fromPointXY(pt(r["xy"])),
                  self._values(self.SITE_FIELDS, r))
        for s in r["stations"]:
            soil = s.get("soil") or {}
            self._add(self.STATIONS, QgsGeometry.fromPointXY(pt(s["xy"])), self._values(
                self.STATION_FIELDS, {
                    "site": r["site"], "station_ft": s["s"], "status": s["status"],
                    "bank_ft": s["bank"], "ground_ft": s["ground"], "channel_ft": s["water"],
                    "k_ft_day": soil.get("k"), "restr_ft": soil.get("restr"),
                    "om_pct": soil.get("om"), "q_sqft_day": s["q"],
                    "reasons": "; ".join(s["reasons"])}))
        if r["design"] is None:
            return
        quads = []
        for i, reach in enumerate(r["design"]["reaches"], 1):
            # one level pipe: the pipe depth below the lowest ground of the reach
            inv = reach["level"] + p["wt"] - P[self.PIPE_DEPTH]
            self._add(self.PIPES, QgsGeometry(QgsLineString([
                QgsPoint(s["xy"][0] / xf, s["xy"][1] / xf, inv / zf, s["ground"] / zf)
                for s in reach["pts"]])), self._values(self._pipe_spec, {
                    "site": r["site"], "reach": i, "rating": r["rating"],
                    "length_ft": reach["length"], "board_ft": reach["level"], "invert_ft": inv,
                    "size_in": r["pipe_in"], "q_cuft_day": reach["q"]}))
            for a, b in zip(reach["pts"], reach["pts"][1:]):
                q = QgsGeometry.fromPolygonXY([[pt(a["xy"]), pt(b["xy"]), pt(b["bank_xy"]),
                                                pt(a["bank_xy"]), pt(a["xy"])]])
                quads.append(q if q.isGeosValid() else q.convexHull())
        g = QgsGeometry.unaryUnion(quads)
        g.convertToMultiType()
        self._add(self.BUFFERS, g, self._values(self._area_spec, {
            "site": r["site"], "rating": r["rating"], "width_ft": r["width_ft"],
            "area_ac": g.area() * xf * xf / H.SQ_FT_PER_ACRE}))
