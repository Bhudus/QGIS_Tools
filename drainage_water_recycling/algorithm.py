"""Drainage Water Recycling: a QGIS Processing algorithm.

Finds places for a reservoir that stores tile drainage for irrigation, shapes it so the cut
makes the embankment, and gives its storage, earthwork and inlet lift.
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
    QgsLineSymbol,
    QgsMarkerSymbol,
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
from .core import reservoir as R
from .core import soil as Soil

FT_PER_M = 1.0 / 0.3048
ZUNITS = ["Feet", "Metres"]
SOILS = ["SSURGO (USDA Soil Data Access, needs the internet)", "None (use the typed value)"]
GOOD, POSSIBLE, NOT = "Good", "Possible", "Not suitable"
COLOURS = {GOOD: "#33a02c", POSSIBLE: "#ff9f1c", NOT: "#e31a1c"}
WATER, CREST, TOE = "Water when full", "Embankment crest", "Edge of the earthwork"
PART_COLOURS = {WATER: "#3b82c4", CREST: "#b08d57", TOE: "#d8c39a"}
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
            for v in ((TOE, CREST, WATER) if self.kind == "reservoirs" else (GOOD, POSSIBLE, NOT)):
                c = (PART_COLOURS if self.kind == "reservoirs" else COLOURS)[v]
                if self.kind == "sites":
                    sym = QgsMarkerSymbol.createSimple(
                        {"name": "circle", "color": c, "size": "4", "outline_color": "#000000"})
                elif self.kind == "inlets":
                    sym = QgsLineSymbol.createSimple({"color": c, "width": "1.1"})
                else:
                    sym = QgsFillSymbol.createSimple(
                        {"color": "{},{},{},150".format(*(int(c[i:i + 2], 16) for i in (1, 3, 5))),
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
        """Ground at arrays of points; NaN outside the DEM or where it has no data."""
        c = (np.asarray(x) - self.x0) / self.dx - 0.5
        r = (np.asarray(y) - self.y0) / self.dy - 0.5
        i, j = np.floor(r).astype(int), np.floor(c).astype(int)
        bad = (i < 0) | (j < 0) | (i + 1 >= self.a.shape[0]) | (j + 1 >= self.a.shape[1])
        i = np.clip(i, 0, self.a.shape[0] - 2)
        j = np.clip(j, 0, self.a.shape[1] - 2)
        u, v = r - i, c - j
        z = ((1 - u) * ((1 - v) * self.a[i, j] + v * self.a[i, j + 1])
             + u * ((1 - v) * self.a[i + 1, j] + v * self.a[i + 1, j + 1]))
        return np.where(bad, np.nan, z)


class DrainageWaterRecyclingAlgorithm(QgsProcessingAlgorithm):
    DEM, Z_UNITS, NETWORK, OUTLETS = "DEM", "Z_UNITS", "NETWORK", "OUTLETS"
    AREA_FIELD, AREA, TILE_DEPTH = "AREA_FIELD", "AREA", "TILE_DEPTH"
    LAND, KEEP_OUT, IRRIGATED, SETBACK = "LAND", "KEEP_OUT", "IRRIGATED", "SETBACK"
    SIZE_PCT, SIZE_AC, DEPTH, RATIO = "SIZE_PCT", "SIZE_AC", "DEPTH", "RATIO"
    SLOPE_IN, SLOPE_OUT, FREEBOARD, CREST = "SLOPE_IN", "SLOPE_OUT", "FREEBOARD", "CREST"
    MAX_BANK, SHRINK, MAX_GROUND = "MAX_BANK", "SHRINK", "MAX_GROUND"
    MAX_DIST, SPACING, TURN, CHOICES = "MAX_DIST", "SPACING", "TURN", "CHOICES"
    SOIL, AWC, EARTH_COST, PIPE_COST, TILE_COST = ("SOIL", "AWC", "EARTH_COST", "PIPE_COST",
                                                   "TILE_COST")
    SITES, RESERVOIRS, INLETS, STAGES = "SITES", "RESERVOIRS", "INLETS", "STAGES"
    REPORT, CSV = "REPORT", "CSV"

    def tr(self, s):
        return QCoreApplication.translate("DrainageWaterRecycling", s)

    def createInstance(self):
        return DrainageWaterRecyclingAlgorithm()

    def name(self):
        return "drainagewaterrecycling"

    def displayName(self):
        return self.tr("Drainage water recycling")

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def shortHelpString(self):
        return self.tr(
            "<p>Finds places near each tile outlet for a reservoir that stores drainage water for "
            "irrigation, and shapes it.</p>"
            "<p><b>Outlets</b>: from a Drainage Network of the Illini tools (its drained area and "
            "tile elevations are used), from a point layer, or both.</p>"
            "<p><b>Size</b>: the water surface is a share of the drained area (6% unless changed), "
            "or a typed area. Use the Drainage Water Recycling workbook to find the size that "
            "meets the irrigation need, then run the tool again with it.</p>"
            "<p><b>Places</b>: rectangles are tried over the land around the outlet, turned in "
            "steps. Each is set at the level where the soil dug out makes the embankment, or "
            "lower where the bank would be too high. Places are ranked by the cost of earthwork, "
            "inlet pipe and tile to move.</p>"
            "<p><b>Rating</b>: <i>Good</i> has nothing to check; <i>Possible</i> has something "
            "listed to check.</p>"
            "<p>The <b>CSV</b> pastes into the Sites sheet of the workbook.</p>"
            "<p>A screen for planning. Borings, the water table, seepage, wetlands, utilities and "
            "permits must be checked on site.</p>")

    def _num(self, name, label, default, lo, hi, advanced=False):
        p = QgsProcessingParameterNumber(name, self.tr(label), QgsProcessingParameterNumber.Double,
                                         defaultValue=default, minValue=lo, maxValue=hi)
        if advanced:
            p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(self.DEM, self.tr("DEM (bare earth)")))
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
        self._num(self.AREA, "Outlet points: drained area where there is no field (acres)", 80.0,
                  0.01, 100000.0)
        self._num(self.TILE_DEPTH, "Outlet points: depth of the tile at the outlet (ft)", 4.0, 0.0,
                  30.0)
        for key, label in ((self.LAND, "Land that can be used for the reservoir"),
                           (self.IRRIGATED, "Land to irrigate (blank = the drained area)")):
            self.addParameter(QgsProcessingParameterFeatureSource(
                key, self.tr(label), [QgsProcessing.TypeVectorPolygon], optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.KEEP_OUT, self.tr("Keep away from (streams, wetlands, buildings, utilities)"),
            [QgsProcessing.TypeVectorAnyGeometry], optional=True))
        self._num(self.SETBACK, "Distance to keep from those and from the edge of the land (ft)",
                  50.0, 0.0, 5000.0)
        self._num(self.SIZE_PCT, "Water surface when full, share of the drained area (%)", 6.0, 0.1,
                  100.0)
        self._num(self.SIZE_AC, "Water surface when full (acres; 0 = use the share)", 0.0, 0.0,
                  1000.0)
        self._num(self.DEPTH, "Depth of water when full (ft)", 10.0, 2.0, 40.0)
        self._num(self.RATIO, "Length of the reservoir / width", 1.5, 1.0, 10.0)
        self._num(self.MAX_DIST, "Farthest reservoir from the outlet (ft)", 1500.0, 50.0, 20000.0)
        self.addParameter(QgsProcessingParameterNumber(
            self.CHOICES, self.tr("Places to show for each outlet"),
            QgsProcessingParameterNumber.Integer, defaultValue=2, minValue=1, maxValue=10))
        self.addParameter(QgsProcessingParameterEnum(
            self.SOIL, self.tr("Soils from"), options=SOILS, defaultValue=0))
        self._num(self.AWC, "Available water of the irrigated soil, typed or where SSURGO has none "
                  "(in/in)", 0.20, 0.01, 0.5)
        self._num(self.SLOPE_IN, "Inside slope (horizontal : 1 vertical)", 3.0, 1.0, 10.0, True)
        self._num(self.SLOPE_OUT, "Outside slope (horizontal : 1 vertical)", 3.0, 1.0, 10.0, True)
        self._num(self.FREEBOARD, "Freeboard above the full level (ft)", 2.0, 0.5, 10.0, True)
        self._num(self.CREST, "Width of the embankment crest (ft)", 10.0, 2.0, 50.0, True)
        self._num(self.MAX_BANK, "Highest embankment above the ground (ft)", 10.0, 1.0, 35.0, True)
        self._num(self.SHRINK, "Soil dug for each cubic yard of finished embankment (cu yd)", 1.2,
                  1.0, 2.0, True)
        self._num(self.MAX_GROUND, "Steepest ground (%)", 8.0, 0.5, 50.0, True)
        self._num(self.SPACING, "Distance between places tried (ft; 0 = from the size)", 0.0, 0.0,
                  2000.0, True)
        self._num(self.TURN, "Turn between directions tried (degrees)", 30.0, 5.0, 90.0, True)
        self._num(self.EARTH_COST, "Ranking: earthwork ($/cu yd)", 4.0, 0.0, 1000.0, True)
        self._num(self.PIPE_COST, "Ranking: inlet pipe ($/ft)", 25.0, 0.0, 10000.0, True)
        self._num(self.TILE_COST, "Ranking: tile under the reservoir to move ($/ft)", 3.0, 0.0,
                  1000.0, True)
        for key, label, kind in (
                (self.SITES, "Reservoir sites", QgsProcessing.TypeVectorPoint),
                (self.RESERVOIRS, "Reservoirs", QgsProcessing.TypeVectorPolygon),
                (self.INLETS, "Inlet pipes", QgsProcessing.TypeVectorLine),
                (self.STAGES, "Stage and storage", QgsProcessing.TypeVector)):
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

    def _outlets_from_network(self, source, crs, context, xf, zf):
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
                "acres": (length or 0.0) * (space or 0.0) / R.SQ_FT_PER_ACRE}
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
            pts = ln["pts"]
            out.append({"site": "Tile {}".format(lid), "xy": pts[-1][:2], "acres": ln["acres"],
                        "lines": lines, "invert": pts[-1][2]})
        return out

    def _outlets_from_points(self, source, field, acres, crs, context, xf):
        out = []
        for f, g in self._parts(source, crs, context):
            p = g.asMultiPoint()[0] if g.isMultipart() else g.asPoint()
            a = _float(f[field]) if field else None
            out.append({"site": "Outlet {}".format(f.id()), "xy": (p.x() * xf, p.y() * xf),
                        "acres": a if a and a > 0 else acres, "lines": [], "invert": None})
        return out

    def _union(self, source, crs, context, buffer=0.0):
        geoms = [g.buffer(buffer, 4) if buffer else QgsGeometry(g)
                 for _, g in self._parts(source, crs, context)]
        return QgsGeometry.unaryUnion(geoms) if geoms else None

    def _soils(self, geom, crs, context, feedback):
        """[{geom, name, flood, wet_ft, awc, ksat_high, ksat_deep, rock_ft}, ...] from SSURGO."""
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        g = QgsGeometry(geom)
        g.transform(QgsCoordinateTransform(crs, wgs, context.transformContext()))
        try:
            rows = sda.run_query(sda.clipped_mapunits_sql(g.asWkt(7)), feedback)
            keys = sorted({r["cokey"] for r in rows if r.get("cokey")})
            hz = sda.run_query(sda.horizons_sql(keys), feedback) if keys else []
            rock = sda.run_query(sda.bedrock_sql(keys), feedback) if keys else []
            mus = sda.run_query(sda.mapunits_sql({r["mukey"] for r in rows}), feedback) \
                if rows else []
        except sda.SdaError as e:
            raise QgsProcessingException(self.tr(
                "{}\nTry again later, or set 'Soils from' to None.").format(e))
        if not rows:
            raise QgsProcessingException(self.tr(
                "SSURGO has no soil map here. Set 'Soils from' to None."))
        horizons, rocks = {}, {str(r["cokey"]): _float(r["resdept_r"]) for r in rock}
        agg = {str(r["mukey"]): r for r in mus}
        for h in hz:
            horizons.setdefault(str(h["cokey"]), []).append({
                "top": _float(h["hzdept_r"]), "bottom": _float(h["hzdepb_r"]),
                "ksat": _float(h["ksat_r"]), "awc": _float(h["awc_r"])})
        back = QgsCoordinateTransform(wgs, crs, context.transformContext())
        out = []
        for r in rows:
            poly = QgsGeometry.fromWkt(r["wkt"])
            poly.transform(back)
            key, mu = str(r.get("cokey")), agg.get(str(r["mukey"]), {})
            s = Soil.summarize(horizons.get(key, []), rocks.get(key)) or {}
            wet = _float(mu.get("wtdepannmin"))
            out.append(dict({"awc": None, "ksat_high": None, "ksat_deep": None, "rock_ft": None},
                            **s, geom=poly, name=r["muname"], flood=mu.get("flodfreqdcd"),
                            wet_ft=wet / Soil.CM_PER_FT if wet is not None else None))
        feedback.pushInfo(self.tr("SSURGO: {} map unit(s).").format(len({r["mukey"] for r in rows})))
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
        P = {d.name(): self.parameterAsDouble(parameters, d.name(), context)
             for d in self.parameterDefinitions() if isinstance(d, QgsProcessingParameterNumber)}
        outlets = []
        src = self.parameterAsSource(parameters, self.NETWORK, context)
        if src is not None:
            outlets += self._outlets_from_network(src, crs, context, xf, zf)
        src = self.parameterAsSource(parameters, self.OUTLETS, context)
        if src is not None:
            names = self.parameterAsFields(parameters, self.AREA_FIELD, context)
            outlets += self._outlets_from_points(src, names[0] if names else None, P[self.AREA],
                                                 crs, context, xf)
        if not outlets:
            raise QgsProcessingException(self.tr("There are no tile outlets."))
        box = QgsRectangle()
        box.setMinimal()
        for o in outlets:
            o["area"] = P[self.SIZE_AC] or o["acres"] * P[self.SIZE_PCT] / 100.0
            o["size"] = R.dimensions(max(o["area"], 1e-6) * R.SQ_FT_PER_ACRE, P[self.RATIO])
            reach = P[self.MAX_DIST] + sum(o["size"]) + 200.0
            x, y = o["xy"]
            box.combineExtentWith(QgsRectangle((x - reach) / xf, (y - reach) / xf,
                                               (x + reach) / xf, (y + reach) / xf))
        dem = _Dem(dem_layer, box, xf, zf)
        land = keep = None
        src = self.parameterAsSource(parameters, self.LAND, context)
        if src is not None:
            land = self._union(src, crs, context)
            if land is None:
                raise QgsProcessingException(self.tr("The land for the reservoir has no polygons."))
            if P[self.SETBACK]:
                land = land.buffer(-P[self.SETBACK] / xf, 4)
            if land.isEmpty():
                raise QgsProcessingException(self.tr(
                    "Nothing is left of the land for the reservoir after the setback."))
        src = self.parameterAsSource(parameters, self.KEEP_OUT, context)
        if src is not None:
            keep = self._union(src, crs, context, max(P[self.SETBACK], 0.5) / xf)
        src = self.parameterAsSource(parameters, self.IRRIGATED, context)
        watered = self._union(src, crs, context) if src is not None else None
        for o in outlets:
            if watered is not None:
                o["watered"] = watered
                o["irrigated_ac"] = watered.area() * xf * xf / R.SQ_FT_PER_ACRE
            else:
                o["irrigated_ac"] = o["acres"]
                pts = [QgsPointXY(q[0] / xf, q[1] / xf) for ln in o["lines"] for q in ln]
                o["watered"] = QgsGeometry.fromMultiPointXY(pts).convexHull() if len(pts) > 2 else \
                    QgsGeometry.fromPointXY(QgsPointXY(o["xy"][0] / xf, o["xy"][1] / xf)).buffer(
                        math.sqrt(o["acres"] * R.SQ_FT_PER_ACRE / math.pi) / xf, 8)
        feedback.setProgress(5)

        self._start_sinks(parameters, context, crs)
        taken, rows = [], []
        order = sorted(outlets, key=lambda o: -o["acres"])     # the larger systems choose first
        for n, o in enumerate(order):
            if feedback.isCanceled():
                break
            feedback.setProgressText(self.tr("Places for {}").format(o["site"]))
            rows += self._places(o, dem, land, keep, taken, P, xf, feedback)
            feedback.setProgress(5 + 75 * (n + 1) / len(order))

        soils = []
        if self.parameterAsEnum(parameters, self.SOIL, context) == 0 and rows:
            feedback.setProgressText(self.tr("Soils from SSURGO"))
            geoms = [r["toe"] for r in rows if r["shape"]] + [o["watered"] for o in order]
            area = QgsGeometry.unaryUnion([g.buffer(1.0 / xf, 4) for g in geoms])
            soils = self._soils(area.simplify(3.0 / xf), crs, context, feedback)
        feedback.setProgress(90)
        for r in rows:
            self._finish(r, soils, P, xf)
            self._write(r, P, xf, zf)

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
                feedback.pushInfo(self.tr("{}: no place found ({}).").format(r["site"], r["flags"]))
            else:
                feedback.pushInfo(self.tr(
                    "{}: {}. {:.1f} acres of water, {:.1f} ac-ft, {:,.0f} cu yd of earthwork, inlet "
                    "lift {:.0f} ft.{}").format(
                    r["site"], r["rating"].lower(), r["surface_ac"], r["storage_acft"],
                    r["earthwork_cuyd"], r["lift_ft"],
                    " Check: " + r["flags"] + "." if r["flags"] else ""))
        for key, kind, field in ((self.SITES, "sites", "rating"), (self.INLETS, "inlets", "rating"),
                                 (self.RESERVOIRS, "reservoirs", "part")):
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
    def _poly(self, box, c, xf):
        ring = [QgsPointXY(x / xf, y / xf) for x, y in R.corners(box, *c)]
        return QgsGeometry.fromPolygonXY([ring + ring[:1]])

    def _places(self, o, dem, land, keep, taken, P, xf, feedback):
        """The cheapest places for one outlet that do not overlap, best first."""
        base = {"site": o["site"], "outlet": o, "drained_ac": o["acres"], "choice": 1,
                "irrigated_ac": o["irrigated_ac"], "shape": None, "xy": o["xy"], "rating": NOT,
                "side_slope": P[self.SLOPE_IN], "ratio": P[self.RATIO]}
        length, width = o["size"]
        depth = R.fit_depth(width, P[self.DEPTH], P[self.SLOPE_IN])
        if depth < 3.0 or o["area"] < 0.1:
            return [dict(base, flags="a reservoir of {:.2f} acres is too small to build (less than "
                         "0.1 acre, or too narrow for 3 ft of water)".format(o["area"]))]
        shape = R.Shape(length, width, depth, P[self.SLOPE_IN], P[self.SLOPE_OUT],
                        P[self.FREEBOARD], P[self.CREST], reach=P[self.MAX_BANK] + 8.0)
        step = P[self.SPACING] or min(max(width / 3.0, 50.0), 200.0)
        far = P[self.MAX_DIST]
        turns = [math.radians(a) for a in np.arange(0.0, 180.0, P[self.TURN])]
        if land is not None:                         # also square to the land
            a = land.orientedMinimumBoundingBox()[2]
            turns += [math.radians((90.0 - a + k) % 180.0) for k in (0, 90)]
        turns = sorted({round(t, 4) for t in turns})
        x0, y0 = o["xy"]
        n = int(far / step)
        if (2 * n + 1) ** 2 * len(turns) > 400_000:
            raise QgsProcessingException(self.tr(
                "Too many places to try: raise the distance between places or lower the farthest "
                "distance."))

        def engine(g):
            e = QgsGeometry.createGeometryEngine(g.constGet())
            e.prepareGeometry()
            return e
        inside, off = engine(land) if land is not None else None, None
        if keep is not None:
            off = engine(keep)
        crest = R.box_at(length, width, shape.out)
        why, found = {}, []

        def no(reason):
            why[reason] = why.get(reason, 0) + 1
        for i in range(-n, n + 1):
            if feedback.isCanceled():
                break
            for j in range(-n, n + 1):
                x, y = x0 + i * step, y0 + j * step
                if math.hypot(x - x0, y - y0) > far:
                    continue
                for t in turns:
                    c = (x, y, t)
                    g = self._poly(crest, c, xf)
                    if inside is not None and not inside.contains(g.constGet()):
                        no("no room inside the land that can be used")
                        continue
                    if off is not None and off.intersects(g.constGet()):
                        no("too close to what must be avoided")
                        continue
                    ground = dem(*shape.points(x, y, t))
                    if np.isnan(ground).any():
                        no("outside the DEM")
                        continue
                    full = shape.balance(ground, P[self.SHRINK])
                    e = shape.evaluate(ground, full)
                    if e["bank_ft"] > P[self.MAX_BANK]:
                        e = shape.evaluate(ground, full - (e["bank_ft"] - P[self.MAX_BANK]))
                    slope = R.ground_slope(shape, ground)
                    if slope > P[self.MAX_GROUND]:
                        no("ground steeper than {:g}%".format(P[self.MAX_GROUND]))
                        continue
                    if not e["ties_in"]:
                        no("the earthwork does not meet the ground")
                        continue
                    toe = self._poly(e["box"], c, xf)
                    if inside is not None and not inside.contains(toe.constGet()):
                        no("no room inside the land that can be used")
                        continue
                    if off is not None and off.intersects(toe.constGet()):
                        no("too close to what must be avoided")
                        continue
                    pipe = self._poly(R.box_at(length, width, 0.0), c, xf).distance(
                        QgsGeometry.fromPointXY(QgsPointXY(x0 / xf, y0 / xf))) * xf
                    moved = max(e["cut"], P[self.SHRINK] * e["fill"]) / R.CU_FT_PER_CU_YD
                    cost = moved * P[self.EARTH_COST] + pipe * P[self.PIPE_COST]
                    found.append((cost, len(found), c, e, slope, toe, pipe, moved))
        tile = [QgsGeometry.fromPolylineXY([QgsPointXY(q[0] / xf, q[1] / xf) for q in ln])
                for ln in o["lines"]]
        ranked = []
        # tile under the reservoir is slow to measure, so only where it can change the order
        for f in sorted(found, key=lambda f: f[:2])[:400]:
            under = sum(g.intersection(f[5]).length() for g in tile if g.intersects(f[5])) * xf
            ranked.append((f[0] + under * P[self.TILE_COST], f[1], under) + f[2:])
        out = []
        for cost, _, under, c, e, slope, toe, pipe, moved in sorted(ranked, key=lambda f: f[:2]):
            if any(toe.intersects(g) for g in taken):
                no("taken by the reservoir of another outlet")
                continue
            if any(toe.intersects(q["toe"]) for q in out):
                continue
            x, y, _ = c
            out.append(dict(
                base, choice=len(out) + 1, xy=(x, y), shape=shape, at=c, toe=toe, e=e, cost=cost,
                surface_ac=o["area"], depth_ft=depth, slope_pct=slope, full_ft=e["full"],
                water_up_ft=max(e["water_above_ft"], 0.0),
                floor_ft=e["floor"], bank_ft=e["bank_ft"], earthwork_cuyd=moved,
                storage_acft=R.volume(length, width, depth, P[self.SLOPE_IN]) / R.SQ_FT_PER_ACRE,
                surplus_cuyd=max(e["cut"] - P[self.SHRINK] * e["fill"], 0.0) / R.CU_FT_PER_CU_YD,
                land_ac=toe.area() * xf * xf / R.SQ_FT_PER_ACRE, inlet_ft=pipe, tile_ft=under))
            if len(out) == int(P[self.CHOICES]):
                break
        if out:
            taken.append(out[0]["toe"])              # second choices do not block other outlets
        else:
            top = sorted(why, key=why.get, reverse=True)[:3]
            return [dict(base, flags="; ".join(top) or "no place tried")]
        if len(out) > 1:
            for r in out:
                r["site"] = "{} {}".format(o["site"], "ABCDEFGHIJ"[r["choice"] - 1])
        for r in out:
            invert = o["invert"]
            if invert is None:
                z = float(dem(*o["xy"]))
                invert = z - P[self.TILE_DEPTH] if math.isfinite(z) else None
            r["invert_ft"] = invert
            r["lift_ft"] = max(r["full_ft"] - invert, 0.0) if invert is not None else None
            if r["lift_ft"] is None:
                r["lift_ft"] = P[self.TILE_DEPTH] + r["bank_ft"]
        return out

    @staticmethod
    def _awc(geom, soils):
        tot = area = 0.0
        for s in soils:
            if s["awc"] is not None and s["geom"].intersects(geom):
                a = s["geom"].intersection(geom).area()
                tot, area = tot + a * s["awc"], area + a
        return tot / area if area > 0 else None

    def _finish(self, r, soils, P, xf):
        """Soil results, things to check and the rating."""
        r["awc_in_in"] = self._awc(r["outlet"]["watered"], soils) or P[self.AWC]
        if r["shape"] is None:
            return
        flags, e = [], r["e"]
        r["storage_in"] = r["storage_acft"] * 12.0 / r["drained_ac"]
        r["seepage"], r["liner"] = "not checked", "check"
        if soils:
            under = [s for s in soils if s["geom"].intersects(r["toe"])]
            fast = [s["ksat_high"] for s in under if s["ksat_high"] is not None]
            r["seepage"] = Soil.seepage_class(max(fast) if fast else None)
            r["liner"] = {"low": "check", "unknown": "check"}.get(r["seepage"], "likely")
            if r["seepage"] in ("moderate", "high"):
                flags.append("{} seepage in the mapped soil: a liner is likely".format(r["seepage"]))
            elif r["seepage"] == "unknown":
                flags.append("no conductivity in the soil map")
            rock = [s["rock_ft"] for s in under if s["rock_ft"] is not None]
            if rock and min(rock) < r["e"]["floor_below_ft"] + 2.0:
                flags.append("rock or a cemented layer mapped at {:.1f} ft".format(min(rock)))
            wet = [s["wet_ft"] for s in under if s["wet_ft"] is not None]
            r["wet_ft"] = min(wet) if wet else None
            if wet and min(wet) < e["floor_below_ft"]:
                flags.append("floor {:.0f} ft below the ground and the seasonal water table at "
                             "{:.1f} ft: allow for uplift on a liner".format(
                                 e["floor_below_ft"], min(wet)))
            flood = sorted({s["flood"] for s in under if s["flood"] and s["flood"] != "None"})
            if flood:
                flags.append("soil that floods ({})".format(", ".join(flood).lower()))
        if r["slope_pct"] > 3.0:
            flags.append("ground slopes {:.1f}%".format(r["slope_pct"]))
        if e["water_above_ft"] >= 3.0:
            flags.append("water stands {:.1f} ft above the lowest ground: an embankment pond under "
                         "Code 378".format(e["water_above_ft"]))
        if r["tile_ft"] > 0:
            flags.append("{:,.0f} ft of tile under the reservoir to move".format(r["tile_ft"]))
        if r["surplus_cuyd"] > 0.05 * r["earthwork_cuyd"]:
            flags.append("{:,.0f} cu yd of soil left over to spread or haul".format(r["surplus_cuyd"]))
        if r["depth_ft"] < P[self.DEPTH] - 0.01:
            flags.append("depth cut to {:.1f} ft to keep a floor".format(r["depth_ft"]))
        r["flags"], r["rating"] = "; ".join(flags), POSSIBLE if flags else GOOD

    # ------------------------------------------------------------- output
    SITE_FIELDS = [
        ("site", "S"), ("choice", "I"), ("rating", "S"), ("drained_ac", 2), ("irrigated_ac", 2),
        ("surface_ac", 3), ("depth_ft", 2), ("side_slope", 2), ("storage_acft", 2),
        ("storage_in", 2), ("full_ft", 2), ("floor_ft", 2), ("bank_ft", 2), ("slope_pct", 2),
        ("earthwork_cuyd", 0), ("surplus_cuyd", 0), ("land_ac", 2), ("inlet_ft", 0),
        ("invert_ft", 2), ("lift_ft", 2), ("tile_ft", 0), ("awc_in_in", 3), ("wet_ft", 2),
        ("seepage", "S"), ("liner", "S"), ("cost", 0), ("flags", "S")]
    PART_FIELDS = [("site", "S"), ("part", "S"), ("rating", "S"), ("elev_ft", 2), ("area_ac", 3)]
    INLET_FIELDS = [("site", "S"), ("rating", "S"), ("length_ft", 1), ("lift_ft", 2)]
    STAGE_FIELDS = [("site", "S"), ("elev_ft", 2), ("depth_ft", 2), ("surface_ac", 3),
                    ("storage_acft", 3)]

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
        for key, spec, wkb in ((self.SITES, self.SITE_FIELDS, QgsWkbTypes.Point),
                               (self.RESERVOIRS, self.PART_FIELDS, QgsWkbTypes.Polygon),
                               (self.INLETS, self.INLET_FIELDS, QgsWkbTypes.LineString),
                               (self.STAGES, self.STAGE_FIELDS, QgsWkbTypes.NoGeometry)):
            self._fs[key] = self._qfields(spec)
            self._sinks[key], self._ids[key] = self.parameterAsSink(
                parameters, key, context, self._fs[key], wkb,
                crs if wkb != QgsWkbTypes.NoGeometry else QgsCoordinateReferenceSystem())

    def _add(self, key, geom, values):
        f = QgsFeature(self._fs[key])
        if geom is not None:
            f.setGeometry(geom)
        f.setAttributes(values)
        self._sinks[key].addFeature(f, QgsFeatureSink.FastInsert)

    def _write(self, r, P, xf, zf):
        at = QgsGeometry.fromPointXY(QgsPointXY(r["xy"][0] / xf, r["xy"][1] / xf))
        self._add(self.SITES, at, self._values(self.SITE_FIELDS, r))
        s = r["shape"]
        if s is None:
            return
        water = self._poly(R.box_at(s.length, s.width, 0.0), r["at"], xf)
        crest = self._poly(R.box_at(s.length, s.width, s.out), r["at"], xf)
        for part, g, z in ((TOE, r["toe"], None), (CREST, crest, r["full_ft"] + s.freeboard),
                           (WATER, water, r["full_ft"])):
            self._add(self.RESERVOIRS, g, self._values(self.PART_FIELDS, {
                "site": r["site"], "part": part, "rating": r["rating"], "elev_ft": z,
                "area_ac": g.area() * xf * xf / R.SQ_FT_PER_ACRE}))
        o = r["outlet"]["xy"]
        outlet = QgsGeometry.fromPointXY(QgsPointXY(o[0] / xf, o[1] / xf))
        if r["inlet_ft"] > 0.5:
            self._add(self.INLETS, outlet.shortestLine(water), self._values(self.INLET_FIELDS, {
                "site": r["site"], "rating": r["rating"], "length_ft": r["inlet_ft"],
                "lift_ft": r["lift_ft"]}))
        for z, h, a, v in R.stage_table(s.length, s.width, s.depth, s.zi, r["full_ft"]):
            self._add(self.STAGES, None, self._values(self.STAGE_FIELDS, {
                "site": r["site"], "elev_ft": z, "depth_ft": h, "surface_ac": a,
                "storage_acft": v}))
