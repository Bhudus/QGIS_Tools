import os

from qgis.core import (
    Qgis,
    QgsCategorizedSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeature,
    QgsFeatureRequest,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsPalLayerSettings,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterNumber,
    QgsRendererCategory,
    QgsSymbol,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayerSimpleLabeling,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QColor

from . import septic as S
from .sda import (SdaError, clipped_mapunits_sql, horizons_sql, parent_material_sql, restrictions_sql,
                  run_query, septic_interp_sql, structure_sql, water_table_sql)
from .style import apply_boundary_style

SQ_M_PER_ACRE = 4046.8564224


def _pick(new, old):
    try:
        return new()
    except AttributeError:
        return old()


POLYGON_TYPE = _pick(lambda: Qgis.GeometryType.Polygon, lambda: QgsWkbTypes.PolygonGeometry)
WKB_MULTIPOLYGON = _pick(lambda: Qgis.WkbType.MultiPolygon, lambda: QgsWkbTypes.MultiPolygon)
WKB_COLLECTION = _pick(lambda: Qgis.WkbType.GeometryCollection, lambda: QgsWkbTypes.GeometryCollection)
SOURCE_POLYGON = _pick(lambda: Qgis.ProcessingSourceType.VectorPolygon, lambda: QgsProcessing.TypeVectorPolygon)
FAST_INSERT = _pick(lambda: QgsFeatureSink.Flag.FastInsert, lambda: QgsFeatureSink.FastInsert)
NUMBER_DOUBLE = _pick(lambda: Qgis.ProcessingNumberParameterType.Double,
                      lambda: QgsProcessingParameterNumber.Double)

LABEL_CHOICES = [
    ("Symbol, design group and loading rate",
     "\"musym\" || '\\n' || coalesce('DG ' || \"design_grp\", 'no rating') || "
     "coalesce(' · ' || format_number(\"load_rate\", 2), '')"),
    ("Design group and depth to limiting layer",
     "coalesce('DG ' || \"design_grp\", 'no rating') || '\\n' || "
     "coalesce('limit ' || format_number(\"limit_in\", 0) || ' in', 'no limit found')"),
    ("Deepest allowed bed bottom (in)", "coalesce('bed ≤ ' || format_number(\"max_bed_in\", 0) || ' in', '')"),
    ("Soil name (map unit name)", '"muname"'),
    ("Map unit symbol", '"musym"'),
    ("NRCS septic tank absorption field rating", "coalesce(\"nrcs_sept\", '')"),
]

GROUP_COLORS = {
    "II": "#1a9850", "III": "#47b05a", "IV": "#74c364", "V": "#a1d36d", "VI": "#c7e57f",
    "VII": "#e9f29a", "VIII": "#fee08b", "IX": "#fdbe6e", "X": "#f99355", "XI": "#ec6641",
    "XII": "#d73027", "NR": "#7f7f7f",
}

# Shapefile field names are limited to 10 characters.
OUTPUT_FIELDS = [
    ("mukey", "str", 12, 0),
    ("musym", "str", 12, 0),
    ("muname", "str", 254, 0),
    ("compname", "str", 60, 0),
    ("comppct", "int", 4, 0),
    ("drainage", "str", 40, 0),
    ("hydgrp", "str", 6, 0),
    ("acres", "dbl", 12, 2),
    ("shwt_in", "dbl", 8, 1),      # seasonal high water table
    ("restr_in", "dbl", 8, 1),     # shallowest restrictive layer
    ("restr_kind", "str", 60, 0),
    ("limit_in", "dbl", 8, 1),     # depth to the limiting layer (use in Illinois Drainfield Suitability)
    ("limit_by", "str", 80, 0),
    ("texture", "str", 60, 0),     # texture of the most limiting horizon in the bed zone
    ("tex_row", "int", 2, 0),      # Exhibit B row 1-9
    ("structure", "str", 40, 0),
    ("consist", "str", 30, 0),
    ("parent", "str", 80, 0),
    ("ksat_inhr", "dbl", 10, 3),
    ("perm_class", "str", 20, 0),
    ("ctrl_hz", "str", 40, 0),     # horizon that sets the loading rate
    ("rate_range", "str", 12, 0),  # rates Exhibit B allows for the texture
    ("load_rate", "dbl", 6, 2),    # gal/sq ft/day, 0 = not recommended
    ("design_grp", "str", 4, 0),   # II-XII or NR
    ("sqft_br", "int", 6, 0),      # trench field area per bedroom (Exhibit A)
    ("req_sep_in", "int", 4, 0),   # 905.60(a)(7): 24 or 36 in
    ("max_bed_in", "dbl", 8, 1),   # deepest bed bottom that keeps the separation
    ("nrcs_sept", "str", 30, 0),
    ("nrcs_why", "str", 254, 0),
    ("notes", "str", 254, 0),
]


def _make_field(name, kind, length, prec):
    if Qgis.QGIS_VERSION_INT >= 33800:
        from qgis.PyQt.QtCore import QMetaType
        qtype = {"str": QMetaType.Type.QString, "int": QMetaType.Type.Int, "dbl": QMetaType.Type.Double}[kind]
    else:
        from qgis.PyQt.QtCore import QVariant
        qtype = {"str": QVariant.String, "int": QVariant.Int, "dbl": QVariant.Double}[kind]
    return QgsField(name, qtype, len=length, prec=prec)


def _to_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _to_int(v):
    f = _to_float(v)
    return int(round(f)) if f is not None else None


def _round(v, n):
    return round(v, n) if v is not None else None


def _clip(text, n):
    return text[:n] if text else text


def _polygon_only(geom):
    """Strip Z/M and keep only polygon parts, returned as a multipolygon."""
    g = QgsGeometry(geom)
    if g.isEmpty():
        return g
    abstract = g.get()
    abstract.dropZValue()
    abstract.dropMValue()
    if not g.isGeosValid():
        g = g.makeValid()
    if QgsWkbTypes.geometryType(g.wkbType()) != POLYGON_TYPE or \
            QgsWkbTypes.flatType(g.wkbType()) == WKB_COLLECTION:
        converted = g.convertToType(POLYGON_TYPE, True)
        g = converted if converted is not None else QgsGeometry()
    if not g.isEmpty():
        g.convertToMultiType()
    return g


def _save_qml(layer):
    path = layer.source().split("|")[0]
    if path.lower().endswith(".shp") and os.path.exists(path):
        layer.saveNamedStyle(os.path.splitext(path)[0] + ".qml")


class SepticStyler(QgsProcessingLayerPostProcessorInterface):
    """Colors soils by Design Group (green = fast, red = slow, gray = not recommended) and labels them."""

    instance = None

    def __init__(self, label_expression):
        super().__init__()
        self.label_expression = label_expression

    @staticmethod
    def create(label_expression):
        SepticStyler.instance = SepticStyler(label_expression)
        return SepticStyler.instance

    def postProcessLayer(self, layer, context, feedback):
        if layer.fields().indexOf("design_grp") < 0:
            return
        present = {f["design_grp"] for f in layer.getFeatures()}
        categories = []
        for name, rate, sqft in S.DESIGN_GROUPS:
            if name in present:
                categories.append(self._category(layer, name, GROUP_COLORS[name],
                                                 f"{name}  {rate:.2f} gal/ft²/day, {sqft} ft²/bedroom"))
        if "NR" in present:
            categories.append(self._category(layer, "NR", GROUP_COLORS["NR"], "NR  not recommended"))
        categories.append(self._category(layer, "", "#d9d9d9", "No rating"))
        layer.setRenderer(QgsCategorizedSymbolRenderer("design_grp", categories))

        settings = QgsPalLayerSettings()
        settings.fieldName = self.label_expression
        settings.isExpression = True
        settings.autoWrapLength = 22
        text_format = QgsTextFormat()
        text_format.setSize(9)
        buffer = QgsTextBufferSettings()
        buffer.setEnabled(True)
        buffer.setSize(0.8)
        buffer.setColor(QColor(255, 255, 255))
        text_format.setBuffer(buffer)
        settings.setFormat(text_format)
        try:
            settings.placement = Qgis.LabelPlacement.Horizontal
        except AttributeError:
            settings.placement = QgsPalLayerSettings.Horizontal
        layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
        layer.setLabelsEnabled(True)
        layer.triggerRepaint()
        _save_qml(layer)

    @staticmethod
    def _category(layer, value, color, legend):
        symbol = QgsSymbol.defaultSymbol(layer.geometryType())
        symbol.setColor(QColor(color))
        symbol.setOpacity(0.85)
        return QgsRendererCategory(value, symbol, legend)


class BoundaryStyler(QgsProcessingLayerPostProcessorInterface):
    instance = None

    @staticmethod
    def create():
        BoundaryStyler.instance = BoundaryStyler()
        return BoundaryStyler.instance

    def postProcessLayer(self, layer, context, feedback):
        apply_boundary_style(layer)
        _save_qml(layer)
        layer_id = layer.id()
        from qgis.PyQt.QtCore import QTimer
        QTimer.singleShot(0, lambda: _move_to_top(layer_id))


def _move_to_top(layer_id):
    from qgis.core import QgsProject
    root = QgsProject.instance().layerTreeRoot()
    node = root.findLayer(layer_id)
    if node is None:
        return
    parent = node.parent()
    if parent is None or parent.children() and parent.children()[0] is node:
        return
    clone = node.clone()
    parent.insertChildNode(0, clone)
    parent.removeChildNode(node)


class SepticSoilAlgorithm(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    DISSOLVE = "DISSOLVE"
    LABEL = "LABEL"
    OUTLINE = "OUTLINE"
    BED_DEPTH = "BED_DEPTH"
    ZONE = "ZONE"
    OUTPUT = "OUTPUT"
    BOUNDARY = "BOUNDARY"

    def tr(self, text):
        return QCoreApplication.translate("SepticSoilAlgorithm", text)

    def createInstance(self):
        return SepticSoilAlgorithm()

    def name(self):
        return "septicsoilmap"

    def displayName(self):
        return self.tr("Get septic soil map for polygons (SSURGO)")

    def group(self):
        return self.tr("Soils")

    def groupId(self):
        return "soils"

    def shortHelpString(self):
        return self.tr(
            "Clips USDA-NRCS SSURGO soil map units (the data behind Web Soil Survey) to each input polygon "
            "and rates the dominant soil of each map unit for a septic seepage field or bed under the "
            "Illinois Private Sewage Disposal Code (77 Ill. Adm. Code 905). The output is ready to use "
            "as the soils layer of Illinois Drainfield Suitability: soil field design_grp (Design Group) "
            "or load_rate (loading rate), limiting-layer field limit_in (inches), texture field texture.\n\n"
            "Limiting layer (limit_in): the shallowest of the seasonal high water table (the shallowest "
            "'Wet' soil moisture depth in any month, or the map unit's annual minimum water table), a "
            "restrictive layer (bedrock, fragipan, dense till and other kinds; abrupt textural changes "
            "are left out), or a bedrock, fragipan, densic or organic horizon. If none is found, the "
            "bottom of the soil description is used.\n\n"
            "Loading rate (load_rate) and Design Group (design_grp): each horizon's texture gives its "
            "Exhibit B row of Illustration M, which bounds the possible rates (rate_range). The rate within "
            "that range is estimated from the horizon's Ksat and the permeability range of each Design "
            "Group in Exhibit A, because SSURGO does not record structure, consistence and parent "
            "material well enough to pick an Exhibit B column. The lowest-rated horizon from the bed bottom "
            "down to the soil evaluation depth (or to the limiting layer) sets the rate (ctrl_hz).\n\n"
            "req_sep_in is the separation 905.60(a)(7) requires (36 in for Design Groups I-VI or rates "
            "above 0.62, otherwise 24 in) and max_bed_in the deepest bed bottom that keeps it. The NRCS "
            "Septic Tank Absorption Fields rating and its main reasons are included for comparison.\n\n"
            "These are estimates from county-scale soil maps for screening. A soil investigation by a "
            "qualified person (905.55) sets the real loading rate and limiting layer.\n\n"
            "Needs an internet connection."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.INPUT, self.tr("Lot or field boundary layer (polygons)"), [SOURCE_POLYGON]))
        self.addParameter(QgsProcessingParameterBoolean(
            self.DISSOLVE, self.tr("Merge all polygons into one area before querying"), defaultValue=False))
        self.addParameter(QgsProcessingParameterNumber(
            self.BED_DEPTH, self.tr("Planned depth of bed or trench bottom below grade (in)"), NUMBER_DOUBLE,
            defaultValue=24.0, minValue=0.0, maxValue=120.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.ZONE, self.tr("Soil evaluated below the bed bottom for the loading rate (in)"), NUMBER_DOUBLE,
            defaultValue=36.0, minValue=1.0, maxValue=120.0))
        self.addParameter(QgsProcessingParameterEnum(
            self.LABEL, self.tr("Label soils with"), options=[c[0] for c in LABEL_CHOICES], defaultValue=0))
        self.addParameter(QgsProcessingParameterBoolean(
            self.OUTLINE, self.tr("Outline the boundary on the soil map"), defaultValue=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, self.tr("Septic soil map"), SOURCE_POLYGON))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.BOUNDARY, self.tr("Boundary outline"), SOURCE_POLYGON, optional=True, createByDefault=True))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, self.INPUT))
        dissolve = self.parameterAsBool(parameters, self.DISSOLVE, context)
        label_expr = LABEL_CHOICES[self.parameterAsEnum(parameters, self.LABEL, context)][1]
        outline = self.parameterAsBool(parameters, self.OUTLINE, context)
        bed_in = self.parameterAsDouble(parameters, self.BED_DEPTH, context)
        zone_in = self.parameterAsDouble(parameters, self.ZONE, context)
        feedback.pushInfo(self.tr(
            f"Bed bottom {bed_in:g} in below grade; loading rate from the most limiting horizon in the "
            f"{zone_in:g} in below it."))

        src_crs = source.sourceCrs()
        if not src_crs.isValid():
            raise QgsProcessingException(self.tr(
                "The input layer has no coordinate reference system. Set its CRS (for a shapefile, "
                "the .prj file) and run again."))
        wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")
        to_wgs = QgsCoordinateTransform(src_crs, wgs84, context.transformContext())
        from_wgs = QgsCoordinateTransform(wgs84, src_crs, context.transformContext())
        area_calc = QgsDistanceArea()
        area_calc.setSourceCrs(wgs84, context.transformContext())
        area_calc.setEllipsoid("EPSG:7030")

        parts = []
        for f in source.getFeatures(QgsFeatureRequest()):
            if feedback.isCanceled():
                return {}
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            g = QgsGeometry(g)
            g.transform(to_wgs)
            g = _polygon_only(g)
            if g.isEmpty():
                feedback.pushWarning(self.tr(f"Skipped feature {f.id()}: no polygon area."))
                continue
            parts.append((f.id(), g))
        if not parts:
            raise QgsProcessingException(self.tr("The input layer has no polygons to query."))
        if dissolve:
            parts = [(0, _polygon_only(QgsGeometry.unaryUnion([g for _, g in parts])))]

        fields = QgsFields()
        for spec in OUTPUT_FIELDS:
            fields.append(_make_field(*spec))
        (sink, dest_id) = self.parameterAsSink(
            parameters, self.OUTPUT, context, fields, WKB_MULTIPOLYGON, src_crs)
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))

        all_rows = []
        for n, (src_id, geom) in enumerate(parts):
            if feedback.isCanceled():
                break
            acres = area_calc.measureArea(geom) / SQ_M_PER_ACRE
            feedback.pushInfo(self.tr(f"Querying Soil Data Access for polygon {src_id} ({acres:,.1f} acres)…"))
            try:
                rows = run_query(clipped_mapunits_sql(geom.asWkt(8)), feedback)
            except SdaError as e:
                raise QgsProcessingException(str(e))
            if not rows:
                feedback.pushWarning(self.tr(
                    f"No SSURGO soil data for polygon {src_id}. It may be outside the survey area."))
            all_rows.extend(rows)
            feedback.setProgress(60.0 * (n + 1) / len(parts))

        ratings = self._rate_soils(all_rows, bed_in, zone_in, feedback)
        feedback.setProgress(90.0)

        written = 0
        for r in all_rows:
            if feedback.isCanceled():
                break
            g = _polygon_only(QgsGeometry.fromWkt(r.get("wkt") or ""))
            if g.isEmpty():
                continue
            acres = area_calc.measureArea(g) / SQ_M_PER_ACRE
            g.transform(from_wgs)
            s = ratings.get(_to_int(r.get("cokey")), {})
            feat = QgsFeature(fields)
            feat.setGeometry(g)
            feat.setAttributes([
                r.get("mukey"),
                r.get("musym"),
                (r.get("muname") or "").split(",")[0].strip() or None,
                r.get("compname"),
                _to_int(r.get("comppct_r")),
                r.get("drainagecl"),
                r.get("hydgrp"),
                round(acres, 2),
                _round(s.get("shwt_in"), 1),
                _round(s.get("restr_in"), 1),
                _clip(s.get("restr_kind"), 60),
                _round(s.get("limit_in"), 1),
                _clip(s.get("limit_by"), 80),
                _clip(s.get("texture"), 60),
                s.get("tex_row"),
                _clip(s.get("structure"), 40),
                _clip(s.get("consist"), 30),
                _clip(s.get("parent"), 80),
                _round(s.get("ksat_inhr"), 3),
                s.get("perm_class"),
                _clip(s.get("ctrl_hz"), 40),
                s.get("rate_range"),
                s.get("load_rate"),
                s.get("design_grp"),
                s.get("sqft_br"),
                s.get("req_sep_in"),
                _round(s.get("max_bed_in"), 1),
                _clip(s.get("nrcs_sept"), 30),
                _clip(s.get("nrcs_why"), 254),
                _clip(s.get("notes"), 254),
            ])
            sink.addFeature(feat, FAST_INSERT)
            written += 1
        feedback.setProgress(100.0)
        feedback.pushInfo(self.tr(f"Wrote {written} soil polygons."))

        if context.willLoadLayerOnCompletion(dest_id):
            context.layerToLoadOnCompletionDetails(dest_id).setPostProcessor(SepticStyler.create(label_expr))
        results = {self.OUTPUT: dest_id}
        if outline and parameters.get(self.BOUNDARY) is not None:
            results.update(self._write_boundary(parameters, context, parts, src_crs, from_wgs, area_calc))
        return results

    # ------------------------------------------------------------------
    def _query_chunks(self, sql_fn, keys, feedback, label, required=False):
        out = []
        try:
            for i in range(0, len(keys), 200):
                out.extend(run_query(sql_fn(keys[i:i + 200]), feedback))
        except SdaError as e:
            if required:
                raise QgsProcessingException(self.tr(f"Could not read {label}: {e}"))
            feedback.pushWarning(self.tr(f"Skipped {label}: {e}"))
            return []
        return out

    def _rate_soils(self, rows, bed_in, zone_in, feedback):
        """Septic ratings for each dominant component, keyed by cokey."""
        cokeys = sorted({k for k in (_to_int(r.get("cokey")) for r in rows) if k is not None})
        if not cokeys:
            return {}
        feedback.pushInfo(self.tr(f"Getting horizons, water tables and restrictive layers for {len(cokeys)} soils…"))
        mu_wt = {}
        for r in rows:
            ck = _to_int(r.get("cokey"))
            if ck is not None:
                mu_wt[ck] = (_to_float(r.get("wtdepannmin")), _to_float(r.get("brockdepmin")))

        horizons = {}
        for h in self._query_chunks(horizons_sql, cokeys, feedback, "horizon data", required=True):
            horizons.setdefault(_to_int(h.get("cokey")), []).append(h)
        struct = {}
        for h in self._query_chunks(structure_sql, cokeys, feedback, "structure and consistence"):
            struct[_to_int(h.get("chkey"))] = (h.get("structure"), h.get("consist"))
        shwt = {}
        for w in self._query_chunks(water_table_sql, cokeys, feedback, "seasonal water tables"):
            shwt[_to_int(w.get("cokey"))] = _to_float(w.get("shwt_cm"))
        restr = {}
        for b in self._query_chunks(restrictions_sql, cokeys, feedback, "restrictive layers"):
            restr.setdefault(_to_int(b.get("cokey")), []).append((_to_float(b.get("resdept_r")), b.get("reskind")))
        parent = {}
        for p in self._query_chunks(parent_material_sql, cokeys, feedback, "parent material"):
            parent.setdefault(_to_int(p.get("cokey")), p.get("pmgroupname"))
        nrcs, why = {}, {}
        for x in self._query_chunks(septic_interp_sql, cokeys, feedback, "NRCS septic ratings"):
            ck = _to_int(x.get("cokey"))
            if _to_int(x.get("ruledepth")) == 0:
                nrcs.setdefault(ck, x.get("interphrc"))
            elif x.get("rulename"):
                why.setdefault(ck, [])
                if len(why[ck]) < 3 and x["rulename"] not in why[ck]:
                    why[ck].append(x["rulename"])

        out = {}
        counts = {}
        for ck in cokeys:
            notes = []
            hz = horizons.get(ck, [])
            layers = [(_to_float(h.get("hzdept_r")), _to_float(h.get("hzdepb_r")), h.get("hzname"),
                       h.get("texdesc")) for h in hz]
            wt_cm = shwt.get(ck)
            mu_wt_cm, mu_rock_cm = mu_wt.get(ck, (None, None))
            if wt_cm is None and mu_wt_cm is not None:
                wt_cm = mu_wt_cm
                notes.append("water table from map unit annual minimum")
            restrictions = list(restr.get(ck, []))
            if mu_rock_cm is not None and not restrictions:
                restrictions.append((mu_rock_cm, "Bedrock (map unit)"))
            limit_in, limit_by = S.limiting_layer(wt_cm, restrictions, layers)
            bottoms = [b for _, b, _, _ in layers if b is not None]
            if limit_in is None and bottoms:
                limit_in = max(bottoms) / 2.54
                limit_by = "none found; bottom of soil description"
            barriers = [(d, k) for d, k in restrictions if d is not None and (k or "") not in S.NOT_BARRIERS]
            first = min(barriers, key=lambda b: b[0]) if barriers else (None, None)

            rated = []
            for h in hz:
                top, bot = _to_float(h.get("hzdept_r")), _to_float(h.get("hzdepb_r"))
                if top is None or bot is None or bot <= top:
                    continue
                hr = S.rate_horizon(top, bot, h.get("hzname"), h.get("texdesc"),
                                    _to_float(h.get("claytotal_r")), _to_float(h.get("ksat_r")))
                hr.chkey = _to_int(h.get("chkey"))
                rated.append(hr)
            ctrl = S.most_limiting(rated, bed_in, zone_in, limit_in)
            s = {
                "shwt_in": None if wt_cm is None else wt_cm / 2.54,
                "restr_in": None if first[0] is None else first[0] / 2.54,
                "restr_kind": first[1],
                "limit_in": limit_in,
                "limit_by": limit_by,
                "parent": parent.get(ck),
                "nrcs_sept": nrcs.get(ck),
                "nrcs_why": "; ".join(why.get(ck, [])) or None,
            }
            if ctrl is None:
                notes.append("no horizon data to rate")
                counts["unrated"] = counts.get("unrated", 0) + 1
            else:
                rate = ctrl.rate
                group, sqft = S.group_of_rate(rate)
                lo, hi = ctrl.range
                st, cs = struct.get(getattr(ctrl, "chkey", None), (None, None))
                s.update({
                    "texture": ctrl.texdesc, "tex_row": ctrl.row, "structure": st, "consist": cs,
                    "ksat_inhr": ctrl.ksat_inhr, "perm_class": S.perm_class(ctrl.ksat_inhr),
                    "ctrl_hz": ctrl.label(),
                    "rate_range": None if lo is None else ("%.2f" % lo if lo == hi else "%.2f-%.2f" % (lo, hi)),
                    "load_rate": rate, "design_grp": group, "sqft_br": sqft,
                })
                notes.extend(ctrl.notes)
                if rate:
                    sep = S.required_separation_in(rate, group)
                    s["req_sep_in"] = int(sep)
                    if limit_in is not None:
                        s["max_bed_in"] = limit_in - sep
                        if limit_in - sep < 0:
                            notes.append("limiting layer too shallow for any bed: %.0f in more soil needed "
                                         "above grade (fill or mound)" % (sep - limit_in))
                        elif limit_in - sep < bed_in:
                            notes.append("bed at %g in is too deep: deepest bed bottom %.0f in" % (bed_in, limit_in - sep))
                counts[group] = counts.get(group, 0) + 1
            s["notes"] = "; ".join(notes) or None
            out[ck] = s
        summary = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items(), key=lambda kv: str(kv[0])))
        feedback.pushInfo(self.tr(f"Design groups of the {len(cokeys)} soils: {summary}"))
        return out

    def _write_boundary(self, parameters, context, parts, src_crs, from_wgs, area_calc):
        fields = QgsFields()
        fields.append(_make_field("acres", "dbl", 12, 2))
        (sink, dest_id) = self.parameterAsSink(
            parameters, self.BOUNDARY, context, fields, WKB_MULTIPOLYGON, src_crs)
        if sink is None:
            return {}
        for _, geom in parts:
            acres = area_calc.measureArea(geom) / SQ_M_PER_ACRE
            g = QgsGeometry(geom)
            g.transform(from_wgs)
            feat = QgsFeature(fields)
            feat.setGeometry(g)
            feat.setAttributes([round(acres, 2)])
            sink.addFeature(feat, FAST_INSERT)
        if context.willLoadLayerOnCompletion(dest_id):
            context.layerToLoadOnCompletionDetails(dest_id).setPostProcessor(BoundaryStyler.create())
        return {self.BOUNDARY: dest_id}
