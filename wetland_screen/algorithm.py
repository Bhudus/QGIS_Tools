"""Processing algorithm: wetland and compliance screen of fields before drainage design."""
import datetime
import os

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
    QgsMapLayer,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingFeatureSourceDefinition,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingOutputString,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
    QgsProject,
    QgsRendererCategory,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.PyQt.QtGui import QIcon

from .core import (hydric_class, nwi_describe, nwi_is_deepwater, nwi_is_farmed, report_html,
                   screen_field)
from .core import lateral as LE
from .services import (NFHL_URL, NHD_FTYPES, NHD_URL, NWI_URL, ServiceError, arcgis_query,
                       rosetta, sda_hydric_mapunits, sda_profiles)

PLUGIN_DIR = os.path.dirname(__file__)
PLUGIN_NAME = "Wetland Screen 0.2.0"
ALBERS = "EPSG:5070"
_POST = {}

SOURCES = [
    "U.S. Fish and Wildlife Service, National Wetlands Inventory (Wetlands Mapper web service).",
    "USDA-NRCS Soil Survey Geographic Database (SSURGO), via Soil Data Access: map unit "
    "hydric percentage (muaggatt.hydclprs).",
    "U.S. Geological Survey, National Hydrography Dataset, large-scale flowlines.",
    "FEMA National Flood Hazard Layer, flood hazard zones.",
]
SOURCES_LE = [
    "USDA-NRCS (2015). National Engineering Handbook Part 650, Engineering Field Handbook, "
    "Chapter 19: Hydrology Tools for Wetland Identification and Analysis, 650.1909 (van "
    "Schilfgaarde equation as modified by NRCS for lateral effect).",
    "USDA-NRCS (2025). Title 210, PPR650.1909, Drainage Equations for Lateral Effect "
    "Determination (inputs: 12 in drawdown in 14 days, 10 ft impermeable layer, components of "
    "10 percent or more, 500 ft cap, surface storage by wetland class).",
    "Schaap, M.G., Leij, F.J. and van Genuchten, M.Th. (2001). Rosetta: a computer program for "
    "estimating soil hydraulic parameters with hierarchical pedotransfer functions. J. Hydrology "
    "251, 163-176 (Rosetta 1, via the USDA-ARS Handbook 60 web service).",
    "Minnesota Board of Water and Soil Resources (2013). Guidance for determining drainage "
    "setbacks, Appendix 3: NRCS setbacks for organic soils.",
    "SSURGO components, horizons (sand, silt, clay, bulk density) and restrictive layers, via "
    "Soil Data Access.",
]

LEVEL_COLORS = {"High": "220,38,38", "Moderate": "245,158,11", "Low": "34,160,80",
                "Low (partial)": "134,200,140", "Not checked": "150,150,150"}
TILE_COLORS = {"In wetland": "220,38,38", "Within setback": "245,130,11", "Clear": "34,160,80"}
KEEP_CHOICES = ["Determination wetlands if given, otherwise NWI wetlands",
                "NWI and determination wetlands", "Determination wetlands only", "NWI wetlands only"]
HYDRIC_COLORS = {"All hydric": "8,48,107", "Predominantly hydric": "33,113,181",
                 "Partially hydric": "107,174,214", "Predominantly nonhydric": "198,219,239",
                 "Not hydric": "247,247,247", "Not rated": "200,200,200"}

# Settings of the last run, kept while the project stays open; cleared by the
# plugin when a new project is started or another one is loaded.
_LAST_RUN = {}
LAYER_INPUTS = ("FIELD", "CWD", "TILE", "LE_TABLE")


def reset_saved_settings():
    _LAST_RUN.clear()


def _layer_still_there(value):
    if isinstance(value, QgsProcessingFeatureSourceDefinition):
        value = value.source.staticValue()
    if isinstance(value, QgsMapLayer):
        return True
    if not isinstance(value, str) or not value:
        return False
    prj = QgsProject.instance()
    if prj.mapLayer(value) is not None or prj.mapLayersByName(value):
        return True
    return os.path.exists(value.split("|")[0])


def _advanced(param):
    try:
        from qgis.core import Qgis
        param.setFlags(param.flags() | Qgis.ProcessingParameterFlag.Advanced)
    except (ImportError, AttributeError):
        param.setFlags(param.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
    return param


class _CatStyler(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, field, colors, line=False, alpha=150, labels=None):
        super().__init__()
        self.field, self.colors, self.line, self.alpha = field, colors, line, alpha
        self.labels = labels

    def postProcessLayer(self, layer, context, feedback):
        if not isinstance(layer, QgsVectorLayer):
            return
        cats = []
        for val, rgb in self.colors.items():
            if self.line:
                sym = QgsLineSymbol.createSimple({"color": rgb, "width": "0.6"})
            else:
                sym = QgsFillSymbol.createSimple({"color": "{},{}".format(rgb, self.alpha),
                                                  "outline_color": rgb,
                                                  "outline_width": "0.5"})
            cats.append(QgsRendererCategory(val, sym, str(val)))
        layer.setRenderer(QgsCategorizedSymbolRenderer(self.field, cats))
        if self.labels:
            from qgis.core import QgsPalLayerSettings, QgsVectorLayerSimpleLabeling
            s = QgsPalLayerSettings()
            s.fieldName = self.labels
            s.isExpression = True
            layer.setLabeling(QgsVectorLayerSimpleLabeling(s))
            layer.setLabelsEnabled(True)
        layer.triggerRepaint()


class _SimpleStyler(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, props, line=False):
        super().__init__()
        self.props, self.line = props, line

    def postProcessLayer(self, layer, context, feedback):
        if not isinstance(layer, QgsVectorLayer):
            return
        from qgis.core import QgsSingleSymbolRenderer
        sym = (QgsLineSymbol if self.line else QgsFillSymbol).createSimple(self.props)
        layer.setRenderer(QgsSingleSymbolRenderer(sym))
        layer.triggerRepaint()


class WetlandScreenAlgorithm(QgsProcessingAlgorithm):
    FIELD = "FIELD"
    NAME_FIELD = "NAME_FIELD"
    UNITS = "UNITS"
    SEARCH = "SEARCH"
    CHECK_NWI = "CHECK_NWI"
    CHECK_SOILS = "CHECK_SOILS"
    CHECK_NHD = "CHECK_NHD"
    CHECK_FEMA = "CHECK_FEMA"
    CWD = "CWD"
    CWD_FIELD = "CWD_FIELD"
    CWD_VALUES = "CWD_VALUES"
    NWI_MIN = "NWI_MIN"
    HYDRIC_PCT = "HYDRIC_PCT"
    LATERAL = "LATERAL"
    KEEP = "KEEP"
    DRAIN_DEPTH = "DRAIN_DEPTH"
    TILE = "TILE"
    TILE_ID = "TILE_ID"
    LE_TABLE = "LE_TABLE"
    LE_SOIL = "LE_SOIL"
    LE_DIST = "LE_DIST"
    LE_DAYS = "LE_DAYS"
    LE_DRAWDOWN = "LE_DRAWDOWN"
    LE_STORAGE = "LE_STORAGE"
    LE_BARRIER = "LE_BARRIER"
    LE_RADIUS = "LE_RADIUS"
    LE_MAX = "LE_MAX"
    SUMMARY = "SUMMARY"
    WETLANDS = "WETLANDS"
    SOILS = "SOILS"
    STREAMS = "STREAMS"
    FLOOD = "FLOOD"
    SETBACKS = "SETBACKS"
    TILE_CHECK = "TILE_CHECK"
    REPORT = "REPORT"

    NOT_SAVED = ("SUMMARY", "WETLANDS", "SOILS", "STREAMS", "FLOOD", "SETBACKS", "TILE_CHECK",
                 "REPORT")

    def tr(self, s):
        return QCoreApplication.translate("WetlandScreen", s)

    def createInstance(self):
        return WetlandScreenAlgorithm()

    def name(self):
        return "wetlandscreen"

    def displayName(self):
        return self.tr("Wetland and compliance screen")

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(os.path.join(PLUGIN_DIR, "icon.png"))

    # ------------------------------------------------------------ remembered settings
    def addParameter(self, definition, createOutput=True):
        nm = definition.name()
        if nm not in self.NOT_SAVED:
            if not hasattr(self, "_saved_names"):
                self._saved_names = []
            self._saved_names.append(nm)
            if nm in _LAST_RUN:
                value = _LAST_RUN[nm]
                try:
                    ok = (definition.checkValueIsAcceptable(value)
                          if hasattr(definition, "checkValueIsAcceptable") else True)
                    if ok and (nm not in LAYER_INPUTS or _layer_still_there(value)):
                        definition.setDefaultValue(value)
                except (ValueError, TypeError):
                    pass
        return super().addParameter(definition, createOutput)

    def _save_settings(self, parameters):
        for nm in getattr(self, "_saved_names", []):
            if nm not in parameters:
                continue
            value = parameters[nm]
            if isinstance(value, QgsMapLayer):
                value = value.id()
            elif isinstance(value, QgsProcessingFeatureSourceDefinition):
                value = QgsProcessingFeatureSourceDefinition(value)
            _LAST_RUN[nm] = value

    def shortHelpString(self):
        return self.tr(
            "<p>Screens fields for wetland, stream and floodplain issues before drainage "
            "design, from public maps: National Wetlands Inventory wetlands, SSURGO hydric "
            "soils, NHD streams and ditches, FEMA flood zones, and optionally your own "
            "NRCS certified wetland determination polygons.</p>"
            "<p>Each field is rated <b>High</b> (mapped wetland in the field), "
            "<b>Moderate</b> (hydric soils, nearby wetlands, streams or floodplain) or "
            "<b>Low</b>, with the reasons and next steps, in a layer and a printable "
            "report.</p>"
            "<p><b>This is a screen, not a wetland determination.</b> Only NRCS determines "
            "wetlands for USDA programs, and the U.S. Army Corps of Engineers for the Clean "
            "Water Act. USDA program participants update form AD-1026 before new or "
            "improved drainage whatever the screen shows.</p>"
            "<p><b>Lateral effect setbacks</b>: around the wetlands to keep (your determination "
            "wetlands, or NWI), the distance within which a subsurface drain at the given depth "
            "would drain the wetland, for each soil, by the van Schilfgaarde equation as "
            "modified by NRCS (Engineering Field Handbook Chapter 19), with soil properties "
            "from SSURGO and Rosetta. A state NRCS setback table can be given instead. "
            "<b>Planned tile</b>: a line layer of the planned tile is checked against the "
            "wetlands and setbacks, piece by piece.</p>"
            "<p>Works in the lower 48 states (areas are measured in CONUS Albers). Needs "
            "an internet connection.</p>")

    def initAlgorithm(self, config=None):
        num = QgsProcessingParameterNumber.Double
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.FIELD, self.tr("Field boundaries"), [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterField(
            self.NAME_FIELD, self.tr("Field name attribute [optional]"),
            parentLayerParameterName=self.FIELD, optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.UNITS, self.tr("Units"), options=[self.tr("Acres and feet"),
                                                   self.tr("Hectares and metres")],
            defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.SEARCH, self.tr("Search distance around each field (ft or m)"), num,
            defaultValue=300.0, minValue=0.0))
        self.addParameter(QgsProcessingParameterBoolean(
            self.CHECK_NWI, self.tr("Check National Wetlands Inventory"), defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            self.CHECK_SOILS, self.tr("Check hydric soils (SSURGO)"), defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            self.CHECK_NHD, self.tr("Check streams and ditches (NHD)"), defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            self.CHECK_FEMA, self.tr("Check FEMA flood zones"), defaultValue=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.CWD, self.tr("Your certified wetland determination polygons [optional]"),
            [QgsProcessing.TypeVectorPolygon], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.CWD_FIELD, self.tr("Determination label attribute [optional; default: every "
                                    "polygon is wetland]"),
            parentLayerParameterName=self.CWD, optional=True))
        self.addParameter(QgsProcessingParameterString(
            self.CWD_VALUES, self.tr("Labels that are wetland (comma-separated)"),
            defaultValue="W, FW, FWP, CW, MW", optional=True))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.NWI_MIN, self.tr("Smallest NWI area in a field that rates High (acres or "
                                  "hectares)"), num, defaultValue=0.1, minValue=0.0)))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.HYDRIC_PCT, self.tr("Share of all or predominantly hydric soil that rates "
                                     "Moderate (%)"), num, defaultValue=5.0, minValue=0.0,
            maxValue=100.0)))
        self.addParameter(QgsProcessingParameterBoolean(
            self.LATERAL, self.tr("Lateral effect setbacks around wetlands to keep"),
            defaultValue=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.KEEP, self.tr("Wetlands to keep"), options=[self.tr(k) for k in KEEP_CHOICES],
            defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.DRAIN_DEPTH, self.tr("Drain depth (ft; the deepest planned)"), num,
            defaultValue=3.5, minValue=1.0, maxValue=12.0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.TILE, self.tr("Planned tile layout to check [optional]"),
            [QgsProcessing.TypeVectorLine], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.TILE_ID, self.tr("Tile name or number attribute [optional]"),
            parentLayerParameterName=self.TILE, optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.LE_TABLE, self.tr("State NRCS setback table, used instead of the calculation "
                                   "[optional]"), [QgsProcessing.TypeVector], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.LE_SOIL, self.tr("Setback table: soil name or map unit symbol attribute"),
            parentLayerParameterName=self.LE_TABLE, optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.LE_DIST, self.tr("Setback table: setback (ft) attribute"),
            parentLayerParameterName=self.LE_TABLE, type=QgsProcessingParameterField.Numeric,
            optional=True))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.LE_DAYS, self.tr("Lateral effect: drawdown time (days)"), num,
            defaultValue=14.0, minValue=1.0)))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.LE_DRAWDOWN, self.tr("Lateral effect: drawdown (in)"), num,
            defaultValue=12.0, minValue=1.0)))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.LE_STORAGE, self.tr("Lateral effect: surface storage (in; 0 for slope and "
                                     "discharge depressions, 0.12 for flats and recharge "
                                     "depressions)"), num, defaultValue=0.0, minValue=0.0)))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.LE_BARRIER, self.tr("Lateral effect: depth to the impermeable layer where "
                                     "SSURGO has none shallower (ft)"), num,
            defaultValue=10.0, minValue=1.0)))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.LE_RADIUS, self.tr("Lateral effect: effective drain radius (ft)"), num,
            defaultValue=0.017, minValue=0.001)))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.LE_MAX, self.tr("Lateral effect: largest setback (ft)"), num,
            defaultValue=500.0, minValue=1.0)))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.SUMMARY, self.tr("Screen by field"), QgsProcessing.TypeVectorPolygon))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.WETLANDS, self.tr("NWI wetlands"), QgsProcessing.TypeVectorPolygon,
            optional=True, createByDefault=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.SOILS, self.tr("Hydric soils"), QgsProcessing.TypeVectorPolygon,
            optional=True, createByDefault=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.STREAMS, self.tr("Streams and ditches"), QgsProcessing.TypeVectorLine,
            optional=True, createByDefault=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.FLOOD, self.tr("Flood zones"), QgsProcessing.TypeVectorPolygon,
            optional=True, createByDefault=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.SETBACKS, self.tr("Lateral effect setbacks"), QgsProcessing.TypeVectorPolygon,
            optional=True, createByDefault=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.TILE_CHECK, self.tr("Planned tile check"), QgsProcessing.TypeVectorLine,
            optional=True, createByDefault=True))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.REPORT, self.tr("Screening report"), self.tr("HTML files (*.html)"),
            optional=True, createByDefault=True))
        self.addOutput(QgsProcessingOutputString("WARNINGS", self.tr("Warnings")))

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _polys(g):
        """Keep only the polygon parts of a geometry (intersections can add lines/points)."""
        if g is None or g.isEmpty():
            return QgsGeometry()
        if g.type() == QgsWkbTypes.PolygonGeometry:
            return g
        parts = [p for p in g.asGeometryCollection() if p.type() == QgsWkbTypes.PolygonGeometry]
        return QgsGeometry.collectGeometry(parts) if parts else QgsGeometry()

    @staticmethod
    def _lines(g):
        """Keep only the line parts of a geometry."""
        if g is None or g.isEmpty():
            return QgsGeometry()
        if g.type() == QgsWkbTypes.LineGeometry:
            return g
        parts = [p for p in g.asGeometryCollection() if p.type() == QgsWkbTypes.LineGeometry]
        return QgsGeometry.collectGeometry(parts) if parts else QgsGeometry()

    def _mapunit_setbacks(self, mukeys, le_opts, table, feedback, warnings):
        """Lateral effect (ft) of each map unit, cached across fields.

        Returns {mukey: {"le_ft", "comp", "k", "f", "barrier", "method", "note"}}.
        """
        cache = self._le_cache
        todo = [k for k in mukeys if k not in cache]
        if todo:
            try:
                prof = sda_profiles(todo, LE.MIN_COMP_PCT, feedback)
            except ServiceError as e:
                warnings.append("Soil profiles for the lateral effect could not be read: "
                                "{}".format(e))
                prof = {}
            # Rosetta 1 for every horizon with sand, silt, clay and bulk density (one request)
            need = []
            for comps in prof.values():
                for c in comps:
                    for h in c["horizons"]:
                        if None not in h[2:6] and h[5] > 0 and sum(h[2:5]) > 0:
                            key = tuple(round(v, 3) for v in h[2:6])
                            if key not in self._ros_cache and key not in need:
                                need.append(key)
            if need and not self._ros_failed:
                try:
                    for key, row in zip(need, rosetta(need, 1, feedback)):
                        self._ros_cache[key] = LE.vg_from_rosetta_row(row)
                except ServiceError as e:
                    self._ros_failed = True
                    warnings.append("Rosetta could not be reached ({}); Rosetta class averages "
                                    "by texture were used for the lateral effect.".format(e))
            for mk in todo:
                comps = []
                for c in prof.get(str(mk), []):
                    over = table.get((c["compname"] or "").strip().lower())
                    if over is not None:
                        res = {"le_ft": over, "k_ft_day": None, "f": None, "barrier_ft": None,
                               "method": "state NRCS setback table", "note": ""}
                    else:
                        hz, props = [], []
                        for h in c["horizons"]:
                            if h[0] is None or h[1] is None or h[1] <= h[0]:
                                continue
                            hz.append((h[0], h[1]))
                            p = None
                            if None not in h[2:5] and sum(h[2:5]) > 0:
                                key = tuple(round(v, 3) for v in h[2:6]) if h[5] else None
                                p = self._ros_cache.get(key) if key else None
                                if p is None:
                                    p = LE.class_vg(h[2], h[3], h[4])
                            props.append(p)
                        res = LE.soil_lateral_effect(c, hz, c["restrict_cm"], props, le_opts)
                    comps.append((c["comppct"], res, c["compname"]))
                le, who = LE.mapunit_lateral_effect(comps)
                gov = next((r for p_, r, n in comps if n == who), {}) if who else {}
                cache[mk] = {"le_ft": le, "comp": who, "k": gov.get("k_ft_day"),
                             "f": gov.get("f"), "barrier": gov.get("barrier_ft"),
                             "method": gov.get("method", ""), "note": gov.get("note", "")}
        return {k: cache.get(k) for k in mukeys}

    # ------------------------------------------------------------ run
    def processAlgorithm(self, parameters, context, feedback):
        self._save_settings(parameters)
        src = self.parameterAsSource(parameters, self.FIELD, context)
        if src is None:
            raise QgsProcessingException(self.tr("Could not load the field boundaries."))
        metric = self.parameterAsEnum(parameters, self.UNITS, context) == 1
        a_div = 1e4 if metric else 4046.8564224                # m2 -> ha / ac
        l_div = 1.0 if metric else 0.3048                      # m -> m / ft
        units = {"a": "ha" if metric else "ac", "l": "m" if metric else "ft"}
        search_m = self.parameterAsDouble(parameters, self.SEARCH, context) * l_div
        opts = {"nwi_min": self.parameterAsDouble(parameters, self.NWI_MIN, context),
                "hydric_pct": self.parameterAsDouble(parameters, self.HYDRIC_PCT, context)}
        want = {"nwi": self.parameterAsBool(parameters, self.CHECK_NWI, context),
                "soils": self.parameterAsBool(parameters, self.CHECK_SOILS, context),
                "nhd": self.parameterAsBool(parameters, self.CHECK_NHD, context),
                "fema": self.parameterAsBool(parameters, self.CHECK_FEMA, context)}
        warnings = []
        tctx = context.transformContext()
        alb = QgsCoordinateReferenceSystem(ALBERS)
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        to_alb = QgsCoordinateTransform(src.sourceCrs(), alb, tctx)
        wgs_to_alb = QgsCoordinateTransform(wgs, alb, tctx)
        alb_to_wgs = QgsCoordinateTransform(alb, wgs, tctx)
        name_field = self.parameterAsString(parameters, self.NAME_FIELD, context)
        lateral = self.parameterAsBool(parameters, self.LATERAL, context)
        keep_mode = self.parameterAsEnum(parameters, self.KEEP, context)
        drain_ft = self.parameterAsDouble(parameters, self.DRAIN_DEPTH, context)
        le_opts = {"drain_ft": drain_ft,
                   "t_days": self.parameterAsDouble(parameters, self.LE_DAYS, context),
                   "drawdown_ft": self.parameterAsDouble(parameters, self.LE_DRAWDOWN,
                                                         context) / 12.0,
                   "surface_in": self.parameterAsDouble(parameters, self.LE_STORAGE, context),
                   "barrier_ft": self.parameterAsDouble(parameters, self.LE_BARRIER, context),
                   "re_ft": self.parameterAsDouble(parameters, self.LE_RADIUS, context),
                   "max_le_ft": self.parameterAsDouble(parameters, self.LE_MAX, context)}
        if lateral and le_opts["drawdown_ft"] >= drain_ft:
            raise QgsProcessingException(self.tr("The drawdown must be less than the drain "
                                                 "depth."))
        self._le_cache, self._ros_cache, self._ros_failed = {}, {}, False
        ft_to_out = 0.3048 / l_div                              # ft -> ft or m

        # state NRCS setback table: soil name or map unit symbol -> setback (ft)
        table = {}
        tsrc = self.parameterAsSource(parameters, self.LE_TABLE, context)
        if tsrc is not None:
            kf = self.parameterAsString(parameters, self.LE_SOIL, context)
            df = self.parameterAsString(parameters, self.LE_DIST, context)
            if not kf or not df:
                raise QgsProcessingException(self.tr("Choose the soil and setback attributes of "
                                                     "the setback table."))
            for f in tsrc.getFeatures():
                k_, d_ = f[kf], f[df]
                try:
                    if k_ not in (None, "") and str(k_) != "NULL" and d_ is not None:
                        table[str(k_).strip().lower()] = float(d_)
                except (TypeError, ValueError):
                    pass

        # planned tile, in CONUS Albers
        tiles = None
        tile_src = self.parameterAsSource(parameters, self.TILE, context)
        if tile_src is not None:
            tid_field = self.parameterAsString(parameters, self.TILE_ID, context)
            tt = QgsCoordinateTransform(tile_src.sourceCrs(), alb, tctx)
            tiles = []
            for f in tile_src.getFeatures():
                g = QgsGeometry(f.geometry())
                if g.isNull() or g.isEmpty():
                    continue
                g.transform(tt)
                v = f[tid_field] if tid_field else None
                tid = str(v) if v is not None and str(v) not in ("", "NULL") else str(f.id())
                tiles.append((tid, g))

        fields = []
        for f in src.getFeatures():
            g = f.geometry()
            if g.isNull() or g.isEmpty():
                continue
            ga = QgsGeometry(g)
            ga.transform(to_alb)
            ga = ga.makeValid()
            nm = f[name_field] if name_field else None
            nm = str(nm) if nm is not None and str(nm) not in ("", "NULL") \
                else "Field {}".format(f.id())
            fields.append({"name": nm, "geom": QgsGeometry(g), "alb": ga,
                           "search": ga.buffer(search_m, 8) if search_m > 0 else ga})
        if not fields:
            raise QgsProcessingException(self.tr("The layer has no field polygons."))

        # optional determination layer
        cwd_geoms = None
        cwd_src = self.parameterAsSource(parameters, self.CWD, context)
        if cwd_src is not None:
            lab = self.parameterAsString(parameters, self.CWD_FIELD, context)
            vals = {v.strip().upper() for v in (self.parameterAsString(
                parameters, self.CWD_VALUES, context) or "").split(",") if v.strip()}
            t = QgsCoordinateTransform(cwd_src.sourceCrs(), alb, tctx)
            cwd_geoms = []
            for f in cwd_src.getFeatures():
                if lab:
                    v = f[lab]
                    if v is None or str(v).strip().upper() not in vals:
                        continue
                g = QgsGeometry(f.geometry())
                if g.isNull() or g.isEmpty():
                    continue
                g.transform(t)
                cwd_geoms.append(g.makeValid())

        # ---- output sinks (EPSG:5070 for the overlays, field CRS for the summary)
        def mk(spec):
            fl = QgsFields()
            for nm, typ in spec:
                fl.append(QgsField(nm, typ))
            return fl
        S, D, I = QVariant.String, QVariant.Double, QVariant.Int
        a, ln = units["a"], units["l"]
        sum_f = mk([("field", S), ("area_" + a, D), ("screen", S), ("reasons", S),
                    ("next_steps", S), ("nwi_" + a, D), ("nwi_farmed", D), ("nwi_near", I),
                    ("hydric_" + a, D), ("hydric_pct", D), ("stream_" + ln, D),
                    ("stream_dist", D), ("sfha_" + a, D), ("floodway", D), ("cwd_" + a, D),
                    ("setback_" + a, D), ("tile_wet_" + ln, D), ("tile_setb_" + ln, D),
                    ("checked", S)])
        wet_f = mk([("field", S), ("code", S), ("description", S), ("type", S),
                    ("farmed", S), ("deepwater", S), ("in_field_" + a, D),
                    ("distance_" + ln, D)])
        soil_f = mk([("field", S), ("musym", S), ("muname", S), ("hydric_pct", I),
                     ("hydric_cls", S), ("drainage", S), ("area_" + a, D)])
        str_f = mk([("field", S), ("name", S), ("type", S), ("in_field_" + ln, D),
                    ("distance_" + ln, D)])
        fl_f = mk([("field", S), ("zone", S), ("subtype", S), ("sfha", S), ("area_" + a, D)])
        set_f = mk([("field", S), ("musym", S), ("muname", S), ("component", S),
                    ("setback_" + ln, D), ("k_ft_day", D), ("drain_por", D), ("barrier_ft", D),
                    ("method", S), ("note", S)])
        tile_f = mk([("field", S), ("tile", S), ("status", S), ("length_" + ln, D),
                     ("soil", S), ("setback_" + ln, D)])
        s_sum, id_sum = self.parameterAsSink(parameters, self.SUMMARY, context, sum_f,
                                             QgsWkbTypes.MultiPolygon, src.sourceCrs())
        if s_sum is None:
            raise QgsProcessingException(self.tr("Could not create the summary layer."))
        s_wet, id_wet = self.parameterAsSink(parameters, self.WETLANDS, context, wet_f,
                                             QgsWkbTypes.MultiPolygon, alb)
        s_soil, id_soil = self.parameterAsSink(parameters, self.SOILS, context, soil_f,
                                               QgsWkbTypes.MultiPolygon, alb)
        s_str, id_str = self.parameterAsSink(parameters, self.STREAMS, context, str_f,
                                             QgsWkbTypes.MultiLineString, alb)
        s_fl, id_fl = self.parameterAsSink(parameters, self.FLOOD, context, fl_f,
                                           QgsWkbTypes.MultiPolygon, alb)
        s_set, id_set = (self.parameterAsSink(parameters, self.SETBACKS, context, set_f,
                                              QgsWkbTypes.MultiPolygon, alb)
                         if lateral else (None, None))
        s_tile, id_tile = (self.parameterAsSink(parameters, self.TILE_CHECK, context, tile_f,
                                                QgsWkbTypes.MultiLineString, alb)
                           if lateral and tiles is not None else (None, None))

        def add(sink, fl, geom, attrs):
            if sink is None or geom is None or geom.isEmpty():
                return
            g = QgsGeometry(geom)
            g.convertToMultiType()
            f = QgsFeature(fl)
            f.setGeometry(g)
            f.setAttributes(attrs)
            sink.addFeature(f, QgsFeatureSink.FastInsert)

        def r(v, nd=2):
            return None if v is None else round(float(v), nd)

        report_fields = []
        failed = set()
        hydric_seen = set()
        n = len(fields)
        for k, fd in enumerate(fields):
            if feedback.isCanceled():
                return {}
            fg, sg = fd["alb"], fd["search"]
            sw = QgsGeometry(sg)
            sw.transform(alb_to_wgs)
            bb = sw.boundingBox()
            box = (bb.xMinimum(), bb.yMinimum(), bb.xMaximum(), bb.yMaximum())
            m = {"area": fg.area() / a_div}
            checked = set()
            rows = {"nwi": None, "soils": None, "nhd": None, "fema": None}
            feedback.pushInfo(self.tr("{} ({} of {})").format(fd["name"], k + 1, n))

            def fetch(key, url):
                if not want[key] or key in failed:
                    return None
                try:
                    out = []
                    for g, attrs in arcgis_query(url, box, feedback):
                        g = QgsGeometry(g)
                        g.transform(wgs_to_alb)
                        if g.intersects(sg):
                            out.append((g, attrs))
                    checked.add(key)
                    return out
                except ServiceError as e:
                    failed.add(key)
                    warnings.append("{} could not be checked: {}".format(
                        {"nwi": "NWI", "nhd": "NHD", "fema": "FEMA"}[key], e))
                    return None

            # NWI
            feats = fetch("nwi", NWI_URL)
            nwi_keep = None
            if feats is not None:
                nwi_keep = [g for g, at in feats if not nwi_is_deepwater(at.get("attribute"))]
                rows["nwi"] = []
                m.update(nwi_in=0.0, nwi_farmed_in=0.0, nwi_near_n=0)
                for g, at in feats:
                    code = at.get("attribute") or ""
                    inside = self._polys(g.intersection(fg)).area() / a_div
                    dist = g.distance(fg) / l_div
                    farmed = nwi_is_farmed(code)
                    deep = nwi_is_deepwater(code)
                    m["nwi_in"] += inside
                    if farmed:
                        m["nwi_farmed_in"] += inside
                    if inside <= 0 and dist <= search_m / l_div:
                        m["nwi_near_n"] += 1
                    add(s_wet, wet_f, self._polys(g.intersection(sg)),
                        [fd["name"], code, nwi_describe(code), at.get("wetland_type"),
                         "yes" if farmed else "no", "yes" if deep else "no", r(inside),
                         r(dist, 0)])
                    rows["nwi"].append([code, nwi_describe(code), round(inside, 2),
                                        round(dist, 0)])
                rows["nwi"].sort(key=lambda x: (-x[2], x[3]))
            feedback.setProgress(100.0 * (k + 0.3) / n)

            # soils (also read for the lateral effect setbacks)
            mu_list = []
            if (want["soils"] or lateral) and "soils" not in failed:
                try:
                    fw = QgsGeometry(fg).simplify(2.0)
                    fw.transform(alb_to_wgs)
                    mus = sda_hydric_mapunits(fw.asWkt(7), feedback)
                    if want["soils"]:
                        checked.add("soils")
                        rows["soils"] = []
                        m["hydric_hi"] = 0.0
                    for mu in mus:
                        g = QgsGeometry.fromWkt(mu.get("wkt") or "")
                        if g.isNull():
                            continue
                        g.transform(wgs_to_alb)
                        g = self._polys(g.makeValid().intersection(fg))
                        if g.isEmpty():
                            continue
                        ar = g.area() / a_div
                        mu_list.append((str(mu.get("mukey")), mu.get("musym"), mu.get("muname"), g))
                        if not want["soils"]:
                            continue
                        try:
                            pct = int(mu.get("hydclprs")) if mu.get("hydclprs") not in (
                                None, "") else None
                        except (TypeError, ValueError):
                            pct = None
                        cls = hydric_class(pct)
                        hydric_seen.add(cls)
                        if pct is not None and pct >= 66:
                            m["hydric_hi"] += ar
                        add(s_soil, soil_f, g, [fd["name"], mu.get("musym"), mu.get("muname"),
                                                pct, cls, mu.get("drclassdcd"), r(ar)])
                        rows["soils"].append([mu.get("musym"), mu.get("muname"), pct, cls,
                                              round(ar, 2)])
                    if want["soils"]:
                        rows["soils"].sort(key=lambda x: -x[4])
                except ServiceError as e:
                    failed.add("soils")
                    warnings.append("Soils could not be read: {}".format(e))
            feedback.setProgress(100.0 * (k + 0.55) / n)

            # NHD
            feats = fetch("nhd", NHD_URL)
            if feats is not None:
                rows["nhd"] = []
                m.update(stream_in_len=0.0, stream_near_dist=None)
                for g, at in feats:
                    inside = g.intersection(fg).length() / l_div
                    dist = g.distance(fg) / l_div
                    ft = at.get("ftype")
                    try:
                        ftype = NHD_FTYPES.get(int(ft), str(ft))
                    except (TypeError, ValueError):
                        ftype = str(ft) if ft is not None else ""
                    nm = at.get("gnis_name") or ""
                    m["stream_in_len"] += inside
                    if inside <= 0:
                        d0 = m["stream_near_dist"]
                        m["stream_near_dist"] = dist if d0 is None else min(d0, dist)
                    add(s_str, str_f, g.intersection(sg), [fd["name"], nm, ftype, r(inside, 0),
                                                           r(dist, 0)])
                    rows["nhd"].append([nm or "(unnamed)", ftype, round(inside, 0),
                                        round(dist, 0)])
                rows["nhd"].sort(key=lambda x: (-x[2], x[3]))
            feedback.setProgress(100.0 * (k + 0.8) / n)

            # FEMA
            feats = fetch("fema", NFHL_URL)
            if feats is not None:
                rows["fema"] = []
                m.update(sfha=0.0, floodway=0.0)
                for g, at in feats:
                    gi = self._polys(g.intersection(fg))
                    if gi.isEmpty():
                        continue
                    ar = gi.area() / a_div
                    zone = at.get("fld_zone") or ""
                    sub = at.get("zone_subty") or ""
                    sfha = str(at.get("sfha_tf") or "").upper() == "T"
                    if sfha:
                        m["sfha"] += ar
                    if "FLOODWAY" in str(sub).upper():
                        m["floodway"] += ar
                    add(s_fl, fl_f, gi, [fd["name"], zone, sub, "yes" if sfha else "no", r(ar)])
                    rows["fema"].append([zone, sub, round(ar, 2)])

            # determinations
            if cwd_geoms is not None:
                checked.add("cwd")
                m["cwd_in"] = sum(self._polys(g.intersection(fg)).area()
                                  for g in cwd_geoms) / a_div

            # lateral effect setbacks around the wetlands to keep, and the planned tile
            set_rows = tile_rows = None
            if lateral:
                keep = []
                if cwd_geoms is not None and keep_mode in (0, 1, 2):
                    keep += [g for g in cwd_geoms if g.intersects(sg)]
                if keep_mode in (1, 3) or (keep_mode == 0 and cwd_geoms is None):
                    if nwi_keep is None:
                        warnings.append("{}: NWI wetlands were not checked, so they have no "
                                        "setbacks.".format(fd["name"]))
                    else:
                        keep += nwi_keep
                wet = QgsGeometry.unaryUnion(keep).makeValid() if keep else QgsGeometry()
                wet = self._polys(wet)
                zones = []
                set_rows = []
                if not wet.isEmpty() and mu_list:
                    les = self._mapunit_setbacks(sorted({k_ for k_, *_ in mu_list}), le_opts,
                                                 table, feedback, warnings)
                    seen = set()
                    for mukey, musym, muname, g in mu_list:
                        info = les.get(mukey) or {}
                        le_ft = info.get("le_ft")
                        over = table.get(str(musym or "").strip().lower())
                        if over is not None:
                            le_ft, info = over, dict(info, method="state NRCS setback table",
                                                     note="")
                        if mukey not in seen:
                            seen.add(mukey)
                            set_rows.append([
                                musym, muname, info.get("comp") or "-",
                                None if le_ft is None else round(le_ft * ft_to_out, 0),
                                "-" if info.get("k") is None else "{:.2f}".format(info["k"]),
                                "-" if info.get("f") is None else "{:.4f}".format(info["f"]),
                                "-" if info.get("barrier") is None else "{:.1f}".format(
                                    info["barrier"]),
                                (info.get("method") or "no soil data") +
                                ("; " + info["note"] if info.get("note") else "")])
                        if not le_ft:
                            continue
                        zone = self._polys(wet.buffer(le_ft * 0.3048, 16).intersection(g))
                        zone = self._polys(zone.difference(wet)) if not zone.isEmpty() else zone
                        if zone.isEmpty():
                            continue
                        zones.append((zone, musym, le_ft))
                        add(s_set, set_f, zone, [fd["name"], musym, muname, info.get("comp"),
                                                 r(le_ft * ft_to_out, 0), r(info.get("k"), 3),
                                                 r(info.get("f"), 4), r(info.get("barrier"), 1),
                                                 info.get("method"), info.get("note") or None])
                    set_rows.sort(key=lambda x: -(x[3] or 0))
                m["setback_area"] = sum(z.area() for z, *_ in zones) / a_div if zones else 0.0
                if tiles is not None:
                    tile_rows = []
                    zone_u = QgsGeometry.unaryUnion([z for z, *_ in zones]) if zones \
                        else QgsGeometry()
                    m["tile_wet"] = m["tile_setback"] = 0.0
                    for tid, tg in tiles:
                        if not tg.intersects(fg):
                            continue
                        lines = self._lines(tg.intersection(fg))
                        if lines.isEmpty():
                            continue
                        if wet.isEmpty():
                            inw, rest = QgsGeometry(), lines
                        else:
                            inw = self._lines(lines.intersection(wet))
                            rest = self._lines(lines.difference(wet))
                        if not inw.isEmpty():
                            L_ = inw.length() / l_div
                            m["tile_wet"] += L_
                            add(s_tile, tile_f, inw, [fd["name"], tid, "In wetland", r(L_, 0),
                                                      None, None])
                            tile_rows.append([tid, "In wetland", round(L_, 0), "", None])
                        for z, musym, le_ft in zones:
                            part = self._lines(rest.intersection(z)) if not rest.isEmpty() \
                                else QgsGeometry()
                            if part.isEmpty():
                                continue
                            L_ = part.length() / l_div
                            m["tile_setback"] += L_
                            add(s_tile, tile_f, part, [fd["name"], tid, "Within setback",
                                                       r(L_, 0), musym, r(le_ft * ft_to_out, 0)])
                            tile_rows.append([tid, "Within setback", round(L_, 0), musym,
                                              round(le_ft * ft_to_out, 0)])
                        clear = self._lines(rest.difference(zone_u)) if not zone_u.isEmpty() \
                            else rest
                        if not clear.isEmpty():
                            L_ = clear.length() / l_div
                            add(s_tile, tile_f, clear, [fd["name"], tid, "Clear", r(L_, 0),
                                                        None, None])
                            tile_rows.append([tid, "Clear", round(L_, 0), "", None])
                    order = {"In wetland": 0, "Within setback": 1, "Clear": 2}
                    tile_rows.sort(key=lambda x: (order[x[1]], x[0]))

            level, reasons, steps = screen_field(m, units, checked, opts)
            g_out = QgsGeometry(fd["geom"])
            g_out.convertToMultiType()
            f = QgsFeature(sum_f)
            f.setGeometry(g_out)
            f.setAttributes([
                fd["name"], r(m["area"]), level, "; ".join(reasons) or None,
                " ".join(steps) or None, r(m.get("nwi_in")), r(m.get("nwi_farmed_in")),
                m.get("nwi_near_n"), r(m.get("hydric_hi")),
                r(100.0 * m["hydric_hi"] / m["area"], 1) if m.get("hydric_hi") is not None
                and m["area"] else None,
                r(m.get("stream_in_len"), 0), r(m.get("stream_near_dist"), 0),
                r(m.get("sfha")), r(m.get("floodway")), r(m.get("cwd_in")),
                r(m.get("setback_area")), r(m.get("tile_wet"), 0), r(m.get("tile_setback"), 0),
                ", ".join(sorted(checked)) or "none"])
            s_sum.addFeature(f, QgsFeatureSink.FastInsert)
            report_fields.append({"name": fd["name"], "area": m["area"], "level": level,
                                  "reasons": reasons, "steps": steps,
                                  "nwi_rows": rows["nwi"], "soil_rows": rows["soils"],
                                  "stream_rows": rows["nhd"], "flood_rows": rows["fema"],
                                  "setback_rows": set_rows, "tile_rows": tile_rows})
            feedback.pushInfo("  {}: {}".format(level, "; ".join(reasons) or "nothing found"))
            feedback.setProgress(100.0 * (k + 1) / n)

        out = {self.SUMMARY: id_sum}
        post = [(id_sum, _CatStyler("screen", LEVEL_COLORS, alpha=90,
                                    labels="\"field\" || ': ' || \"screen\"")),
                (id_wet, _SimpleStyler({"color": "40,120,200,120", "outline_color": "20,80,160",
                                        "outline_width": "0.4"})),
                (id_soil, _CatStyler("hydric_cls", {k_: v for k_, v in HYDRIC_COLORS.items()
                                                    if k_ in hydric_seen}, alpha=140)),
                (id_str, _SimpleStyler({"color": "0,90,200", "width": "0.7"}, line=True)),
                (id_fl, _SimpleStyler({"color": "0,200,230,70", "outline_color": "0,150,190",
                                       "outline_width": "0.4"}))]
        post += [(id_set, _SimpleStyler({"color": "255,140,0,60", "outline_color": "230,110,0",
                                         "outline_width": "0.4", "outline_style": "dash"})),
                 (id_tile, _CatStyler("status", TILE_COLORS, line=True))]
        for key, (lid, styler) in zip((self.SUMMARY, self.WETLANDS, self.SOILS, self.STREAMS,
                                       self.FLOOD, self.SETBACKS, self.TILE_CHECK), post):
            if not lid:
                continue
            out[key] = lid
            if context.willLoadLayerOnCompletion(lid):
                _POST[lid] = styler
                context.layerToLoadOnCompletionDetails(lid).setPostProcessor(styler)

        rpath = self.parameterAsFileOutput(parameters, self.REPORT, context)
        if rpath:
            meta = {"title": "Wetland and compliance screen", "units": units,
                    "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "plugin": PLUGIN_NAME,
                    "search": "{:g} {}".format(search_m / l_div, units["l"]),
                    "sources": SOURCES + (["Your certified wetland determination layer."]
                                          if cwd_geoms is not None else []) +
                    (SOURCES_LE if lateral else []),
                    "lateral": (
                        "Setbacks are around the wetlands to keep ({}), for a drain {:g} ft deep: "
                        "the distance within which the drain would lower the water table from the "
                        "surface to {:g} in within {:g} days, by the van Schilfgaarde equation as "
                        "modified by NRCS (Engineering Field Handbook Chapter 19), with surface "
                        "storage {:g} in, the impermeable layer at {:g} ft or the shallowest SSURGO "
                        "restrictive layer, Rosetta 1 soil properties for each SSURGO component of "
                        "10 percent or more (the map unit's setback is the highest), organic "
                        "soils from the NRCS table, and at most {:g} ft.{} These are estimates for "
                        "planning: NRCS sets the lateral effect for a certified determination, "
                        "and a state NRCS setback table takes precedence.".format(
                            KEEP_CHOICES[keep_mode].lower(), drain_ft,
                            le_opts["drawdown_ft"] * 12, le_opts["t_days"],
                            le_opts["surface_in"], le_opts["barrier_ft"], le_opts["max_le_ft"],
                            " Setbacks from your state NRCS table were used where it lists the "
                            "soil." if table else "")) if lateral else None}
            with open(rpath, "w", encoding="utf-8") as fh:
                fh.write(report_html(report_fields, meta))
            out[self.REPORT] = rpath
            feedback.pushInfo(self.tr("Report: {}").format(rpath))
        for w in warnings:
            feedback.pushWarning(w)
        feedback.pushInfo(self.tr("This is a screen, not a wetland determination."))
        out["WARNINGS"] = "\n".join(warnings)
        return out
