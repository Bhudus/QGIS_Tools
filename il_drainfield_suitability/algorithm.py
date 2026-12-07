# -*- coding: utf-8 -*-
"""Processing algorithm: candidate seepage bed sites under 77 Ill. Adm. Code 905."""

import os

from qgis.core import (QgsFeature, QgsFeatureRequest, QgsField,
                       QgsFields, QgsGeometry, QgsProcessingAlgorithm,
                       QgsProcessingException, QgsProcessingParameterBoolean,
                       QgsProcessingParameterEnum,
                       QgsProcessingParameterFeatureSink,
                       QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterField,
                       QgsProcessingParameterNumber,
                       QgsProcessingParameterRasterLayer,
                       QgsProcessingParameterString,
                       QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsProcessingUtils, QgsSpatialIndex, QgsVectorLayer)

from . import compat as C
from . import counties as CO
from . import rules as R

SEGMENTS = 8


class SeepageBedSuitability(QgsProcessingAlgorithm):

    SOILS = "SOILS"
    METHOD = "METHOD"
    SOIL_FIELD = "SOIL_FIELD"
    DEPTH_FIELD = "DEPTH_FIELD"
    DEPTH_UNITS = "DEPTH_UNITS"
    BED_DEPTH = "BED_DEPTH"
    TEXTURE_FIELD = "TEXTURE_FIELD"
    BEDROOMS = "BEDROOMS"
    COMMERCIAL_GPD = "COMMERCIAL_GPD"
    RESERVE_PCT = "RESERVE_PCT"
    COUNTY_MODE = "COUNTY_MODE"
    COUNTY = "COUNTY"
    MIN_WIDTH = "MIN_WIDTH"
    STUDY_AREA = "STUDY_AREA"
    PARCELS = "PARCELS"
    WELLS = "WELLS"
    WATER_LINES = "WATER_LINES"
    SURFACE_WATER = "SURFACE_WATER"
    DWELLINGS = "DWELLINGS"
    DRAINS = "DRAINS"
    OTHER = "OTHER"
    DEM = "DEM"
    MAX_SLOPE = "MAX_SLOPE"
    ONLY_ADEQUATE = "ONLY_ADEQUATE"
    OUTPUT = "OUTPUT"
    REJECTED = "REJECTED"
    EXCLUSIONS = "EXCLUSIONS"

    COUNTY_KEY = {"SB_WELLS": "sb_wells", "SB_WATER_LINES": "sb_water_lines",
                  "SB_SURFACE_WATER": "sb_surface_water", "SB_DWELLINGS": "sb_dwellings",
                  "SB_DRAINS": "sb_drains"}

    # (input key, setback key, label, default ft)
    SETBACK_LAYERS = [
        ("WELLS", "SB_WELLS", "Wells, cisterns, pump suction lines", R.DEFAULT_SETBACKS_FT["wells"]),
        ("WATER_LINES", "SB_WATER_LINES", "Pressure water supply lines", R.DEFAULT_SETBACKS_FT["water_lines"]),
        ("SURFACE_WATER", "SB_SURFACE_WATER", "Lakes, streams, in-ground pools, other water bodies", R.DEFAULT_SETBACKS_FT["surface_water"]),
        ("DWELLINGS", "SB_DWELLINGS", "Dwellings", R.DEFAULT_SETBACKS_FT["dwellings"]),
        ("DRAINS", "SB_DRAINS", "Artificial drains (field tile, curtain drains)", R.DEFAULT_SETBACKS_FT["drains"]),
        ("OTHER", "SB_OTHER", "Other exclusion areas (floodplain, easements, driveways)", 0.0),
    ]

    def tr(self, text):
        return text

    def createInstance(self):
        return SeepageBedSuitability()

    def name(self):
        return "seepagebedsuitability"

    def displayName(self):
        return "Illinois drainfield suitability (77 IAC 905)"

    def group(self):
        return "Private sewage disposal"

    def groupId(self):
        return "privatesewage"

    def shortHelpString(self):
        return (
            "Finds candidate areas for a septic seepage bed using the Illinois "
            "Private Sewage Disposal Code (77 Ill. Adm. Code 905).\n\n"
            "Soils: each soil polygon is rated from its Design Group "
            "(Illustration M), its loading rate in gal/sq ft/day, or its perc "
            "time (Illustration H, informational only since 2014). Units of "
            "Design Group I or XIII, perc under 18 or over 360 minutes, or a "
            "zero loading rate are rejected.\n\n"
            "Separation: the depth to the limiting layer minus the bed bottom "
            "depth must be at least 2 ft, or 3 ft for Design Groups I-VI or "
            "loading rates above 0.62 (905.60(a)(7)).\n\n"
            "Size: bed bottom area = 1.5 x the field area for the soil "
            "(905.60(e)), using 200 gal/day per bedroom for homes. Each output "
            "polygon is flagged when it is large enough.\n\n"
            "Setbacks: default distances are the 'Subsurface Seepage System' "
            "row of Illustration D, which applies to clay, silt and loam only. "
            "Polygons on sandy or gravelly texture are flagged.\n\n"
            "A soils layer from SSURGO septic soil map works as is: its design_grp, "
            "limit_in (inches) and texture fields are picked by default.\n\n"
            "Inputs must be in a projected CRS. The result is a screening tool; "
            "a soil investigation (905.55) and the local health department's "
            "permit decide the actual site. Check your county ordinance for "
            "larger setbacks or a reserve area.\n\n"
            "County rules: by default the tool finds the county from the location "
            "(US Census geocoder, internet needed) and looks it up in counties.csv, "
            "which has a row for every Illinois county: each row is marked read, state code or not found; a not-found county gets the state minimums and the name of its health department. Each "
            "setback and the reserve area are the larger of the value entered here and "
            "the county's; a county minimum field area, minimum loading rate or deeper "
            "separation below the bed is also applied. The log lists the county, its source and its notes. Counties "
            "not in the table get the state minimums."
        )

    # ------------------------------------------------------------------ params
    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.SOILS, "Soils layer (polygons, projected CRS)", [C.SOURCE_POLYGON]))
        self.addParameter(QgsProcessingParameterEnum(
            self.METHOD, "Soil sizing basis",
            options=["Design Group, I-XIII (Illustration M)",
                     "Loading rate, gal/sq ft/day (Illustration M key)",
                     "Perc time, minutes for last 6 in (Illustration H)"],
            defaultValue=0))
        self.addParameter(QgsProcessingParameterField(
            self.SOIL_FIELD, "Field holding the design group, loading rate or perc time",
            parentLayerParameterName=self.SOILS, type=C.FIELD_ANY, defaultValue="design_grp"))
        self.addParameter(QgsProcessingParameterField(
            self.DEPTH_FIELD, "Depth to limiting layer field (water table, bedrock, fragipan, dense till)",
            parentLayerParameterName=self.SOILS, type=C.FIELD_NUMERIC, defaultValue="limit_in",
            optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.DEPTH_UNITS, "Units of the depth field",
            options=["inches", "feet", "centimeters"], defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.BED_DEPTH, "Planned depth of bed bottom below grade (inches)",
            type=C.NUM_DOUBLE, defaultValue=24.0, minValue=0.0))
        self.addParameter(QgsProcessingParameterField(
            self.TEXTURE_FIELD, "Soil texture field (to flag sand/gravel)",
            parentLayerParameterName=self.SOILS, type=C.FIELD_ANY, defaultValue="texture", optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            self.BEDROOMS, "Number of bedrooms", type=C.NUM_INTEGER,
            defaultValue=3, minValue=1))
        self.addParameter(QgsProcessingParameterNumber(
            self.COMMERCIAL_GPD, "Commercial/institutional design flow, gal/day (0 = residential)",
            type=C.NUM_DOUBLE, defaultValue=0.0, minValue=0.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.RESERVE_PCT, "Extra reserve/replacement area required by county (%)",
            type=C.NUM_DOUBLE, defaultValue=0.0, minValue=0.0))
        self.addParameter(QgsProcessingParameterEnum(
            self.COUNTY_MODE, "County rules",
            options=["Find the county from the location and apply its rules (internet)",
                     "Apply the rules of the county named below",
                     "Use only the values entered here"],
            defaultValue=0))
        self.addParameter(QgsProcessingParameterString(
            self.COUNTY, "County name (for the second option, or if the lookup fails)",
            optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            self.MIN_WIDTH, "Drop areas narrower than (ft, 0 = off)",
            type=C.NUM_DOUBLE, defaultValue=10.0, minValue=0.0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.STUDY_AREA, "Study area (optional)", [C.SOURCE_POLYGON], optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.PARCELS, "Parcels (property lines)", [C.SOURCE_POLYGON], optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            "SB_PROPERTY", "Setback from property line (ft)", type=C.NUM_DOUBLE,
            defaultValue=R.DEFAULT_SETBACKS_FT["property_line"], minValue=0.0))
        for key, sb_key, label, default in self.SETBACK_LAYERS:
            self.addParameter(QgsProcessingParameterFeatureSource(
                key, label, [C.SOURCE_ANY_GEOM], optional=True))
            self.addParameter(QgsProcessingParameterNumber(
                sb_key, "Setback from %s (ft)" % label.lower(), type=C.NUM_DOUBLE,
                defaultValue=default, minValue=0.0))
        self.addParameter(QgsProcessingParameterRasterLayer(
            self.DEM, "Elevation model (optional, projected, same vertical units)", optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            self.MAX_SLOPE, "Exclude slopes steeper than (%; 0 = off; not a state limit)",
            type=C.NUM_DOUBLE, defaultValue=0.0, minValue=0.0))
        self.addParameter(QgsProcessingParameterBoolean(
            self.ONLY_ADEQUATE, "Only output areas large enough for the bed", defaultValue=False))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, "Candidate seepage bed areas", C.SOURCE_POLYGON))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.REJECTED, "Rejected soil units", C.SOURCE_POLYGON, optional=True,
            createByDefault=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.EXCLUSIONS, "Setback exclusion zones", C.SOURCE_POLYGON, optional=True,
            createByDefault=True))

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _fields_output():
        f = QgsFields()
        f.append(QgsField("soil_fid", C.T_INT))
        f.append(QgsField("soil_value", C.T_STRING))
        f.append(QgsField("parcel_fid", C.T_INT))
        f.append(QgsField("sqft_br", C.T_DOUBLE))
        f.append(QgsField("load_rate", C.T_DOUBLE))
        f.append(QgsField("req_sep_in", C.T_DOUBLE))
        f.append(QgsField("limit_in", C.T_DOUBLE))
        f.append(QgsField("avail_sep", C.T_DOUBLE))
        f.append(QgsField("req_sqft", C.T_DOUBLE))
        f.append(QgsField("area_sqft", C.T_DOUBLE))
        f.append(QgsField("big_enough", C.T_INT))
        f.append(QgsField("flags", C.T_STRING, len=254))
        return f

    @staticmethod
    def _fields_rejected():
        f = QgsFields()
        f.append(QgsField("soil_fid", C.T_INT))
        f.append(QgsField("soil_value", C.T_STRING))
        f.append(QgsField("limit_in", C.T_DOUBLE))
        f.append(QgsField("reason", C.T_STRING, len=254))
        return f

    @staticmethod
    def _polygon_parts(geom):
        """Yield single, 2D polygon geometries from any geometry."""
        if geom is None or geom.isEmpty():
            return
        for part in geom.asGeometryCollection():
            if part.isEmpty() or part.type() != C.GEOM_POLYGON:
                continue
            if part.isMultipart():
                for sub in part.asGeometryCollection():
                    yield sub
            else:
                yield part

    @staticmethod
    def _valid(geom):
        if geom.isGeosValid():
            return geom
        fixed = geom.makeValid()
        return fixed if not fixed.isEmpty() else geom

    @staticmethod
    def _flat(geom, multi=False):
        g = QgsGeometry(geom)
        if g.constGet() is not None:
            g.get().dropZValue()
            g.get().dropMValue()
        if multi:
            g.convertToMultiType()
        return g

    def _read_geoms(self, source, crs, context, rect=None):
        request = QgsFeatureRequest().setDestinationCrs(crs, context.transformContext())
        if rect is not None:
            request.setFilterRect(rect)
        for feat in source.getFeatures(request):
            if feat.hasGeometry() and not feat.geometry().isEmpty():
                yield feat.id(), self._valid(feat.geometry())

    def _slope_exclusion(self, dem, max_slope, crs, context, feedback):
        """Polygons of cells steeper than max_slope percent, in crs."""
        import processing
        from osgeo import gdal

        if dem.crs().isGeographic():
            raise QgsProcessingException("The elevation model must be in a projected CRS.")
        feedback.pushInfo("Computing slope from %s ..." % dem.name())
        slope = processing.run("native:slope", {
            "INPUT": dem, "Z_FACTOR": 1.0, "OUTPUT": "TEMPORARY_OUTPUT"},
            context=context, feedback=feedback, is_child_algorithm=True)["OUTPUT"]

        ds = gdal.Open(slope)
        band = ds.GetRasterBand(1)
        deg = band.ReadAsArray().astype("float64")
        nodata = band.GetNoDataValue()
        import numpy as np
        pct = np.tan(np.radians(deg)) * 100.0
        steep = (pct > max_slope)
        if nodata is not None:
            steep &= deg != nodata
        mask_path = QgsProcessingUtils.generateTempFilename("steep_mask.tif")
        drv = gdal.GetDriverByName("GTiff")
        out = drv.Create(mask_path, ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Byte)
        out.SetGeoTransform(ds.GetGeoTransform())
        out.SetProjection(ds.GetProjection())
        ob = out.GetRasterBand(1)
        ob.WriteArray(steep.astype("uint8"))
        ob.SetNoDataValue(0)
        ob.FlushCache()
        out = None
        ds = None

        poly = processing.run("gdal:polygonize", {
            "INPUT": mask_path, "BAND": 1, "FIELD": "DN",
            "EIGHT_CONNECTEDNESS": False, "OUTPUT": "TEMPORARY_OUTPUT"},
            context=context, feedback=feedback, is_child_algorithm=True)["OUTPUT"]
        layer = QgsVectorLayer(poly, "steep", "ogr")
        request = QgsFeatureRequest().setDestinationCrs(crs, context.transformContext())
        geoms = [f.geometry() for f in layer.getFeatures(request)
                 if f["DN"] == 1 and f.hasGeometry()]
        feedback.pushInfo("Slope: %d steep patches above %.1f%%." % (len(geoms), max_slope))
        return geoms

    def _county_limits(self, parameters, context, feedback, entered, soils, study, crs):
        """Setbacks and limits after applying the county table; logs what was used."""
        mode = self.parameterAsEnum(parameters, self.COUNTY_MODE, context)
        typed = (self.parameterAsString(parameters, self.COUNTY, context) or "").strip()
        if mode == 2:
            feedback.pushInfo("County rules: not applied; using the values entered.")
            return dict(entered)
        name = fips = service = None
        if mode == 0:
            rect = study.boundingBox() if study is not None else soils.sourceExtent()
            pt = QgsGeometry.fromPointXY(rect.center())
            try:
                pt.transform(QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem("EPSG:4326"),
                                                    context.transformContext()))
                p = pt.asPoint()
                feedback.pushInfo("Finding the county at %.5f, %.5f ..." % (p.y(), p.x()))
                name, fips, service = CO.detect_county(p.x(), p.y(), feedback)
            except Exception as e:  # transform or network failure
                feedback.pushWarning("County lookup failed: %s" % e)
            if name:
                feedback.pushInfo("Location is in %s County (FIPS %s), from the %s." % (name, fips, service))
            else:
                feedback.pushWarning("Could not find the county from the location (no internet?).")
        if not name and typed:
            name = typed
            feedback.pushInfo("Using the county entered: %s." % typed)
        if not name:
            feedback.pushWarning("No county: using the values entered (state minimums by default). "
                                 "Type the county name to apply its rules.")
            return dict(entered)
        row = CO.lookup(name, fips)
        values, raised = CO.combine(entered, row)
        feedback.pushInfo("County rules for %s County: status '%s'%s." % (
            row.get("county") or name, row.get("status"),
            ((", searched " if row.get("status") in ("not read", "not found") else ", checked ")
             + row["checked"]) if row.get("checked") else ""))
        if row.get("status") in ("not read", "not found", "state minimums"):
            feedback.pushWarning("%s County's own siting rules are not in the table (none found online); "
                                 "state minimums are used. Check with its health department." % (row.get("county") or name))
        if row.get("notes"):
            feedback.pushWarning("County notes: " + row["notes"])
        if row.get("source"):
            feedback.pushInfo("County source: " + row["source"])
        labels = {"sb_wells": "well setback", "sb_water_lines": "water line setback",
                  "sb_surface_water": "surface water setback", "sb_dwellings": "dwelling setback",
                  "sb_property": "property line setback", "sb_drains": "drain setback",
                  "reserve_pct": "reserve area (%)", "min_field_sqft": "minimum field area (sq ft)",
                  "min_load_rate": "minimum loading rate (gal/sq ft/day)",
                  "min_sep_in": "minimum separation below the bed (in)"}
        for k in raised:
            feedback.pushInfo("  %s raised to %g by the county table." % (labels[k], values[k]))
        if not raised:
            feedback.pushInfo("  The county table raises none of the values entered.")
        return values

    # ------------------------------------------------------------------- main
    def processAlgorithm(self, parameters, context, feedback):
        soils = self.parameterAsSource(parameters, self.SOILS, context)
        if soils is None:
            raise QgsProcessingException("Soils layer is required.")
        crs = soils.sourceCrs()
        if not crs.isValid() or crs.isGeographic():
            raise QgsProcessingException(
                "The soils layer must use a projected CRS (for example NAD83 / "
                "Illinois East or West, ftUS, or UTM). Reproject it first.")
        ft = C.map_units_per_foot(crs)  # map units per foot

        method = self.parameterAsEnum(parameters, self.METHOD, context)
        soil_field = self.parameterAsString(parameters, self.SOIL_FIELD, context)
        depth_field = self.parameterAsString(parameters, self.DEPTH_FIELD, context)
        depth_units = self.parameterAsEnum(parameters, self.DEPTH_UNITS, context)
        bed_depth = self.parameterAsDouble(parameters, self.BED_DEPTH, context)
        texture_field = self.parameterAsString(parameters, self.TEXTURE_FIELD, context)
        bedrooms = self.parameterAsInt(parameters, self.BEDROOMS, context)
        commercial = self.parameterAsDouble(parameters, self.COMMERCIAL_GPD, context)
        reserve = self.parameterAsDouble(parameters, self.RESERVE_PCT, context)
        min_width = self.parameterAsDouble(parameters, self.MIN_WIDTH, context) * ft
        max_slope = self.parameterAsDouble(parameters, self.MAX_SLOPE, context)
        only_adequate = self.parameterAsBool(parameters, self.ONLY_ADEQUATE, context)

        if not depth_field:
            feedback.reportError(
                "No limiting-layer depth field given: vertical separation "
                "(905.60(a)(7)) will NOT be checked.", fatalError=False)

        # Study area -------------------------------------------------------
        study = None
        study_src = self.parameterAsSource(parameters, self.STUDY_AREA, context)
        if study_src is not None:
            geoms = [g for _, g in self._read_geoms(study_src, crs, context)]
            if geoms:
                study = QgsGeometry.unaryUnion(geoms)

        # County rules -----------------------------------------------------
        entered = {"reserve_pct": reserve, "min_field_sqft": 0.0, "min_load_rate": 0.0,
                   "min_sep_in": 0.0,
                   "sb_property": self.parameterAsDouble(parameters, "SB_PROPERTY", context)}
        for sb_key, ck in self.COUNTY_KEY.items():
            entered[ck] = self.parameterAsDouble(parameters, sb_key, context)
        limits = self._county_limits(parameters, context, feedback, entered, soils, study, crs)
        reserve = limits["reserve_pct"]

        # 1. Rate soils ----------------------------------------------------
        out_sink, out_id = self.parameterAsSink(
            parameters, self.OUTPUT, context, self._fields_output(), C.WKB_POLYGON, crs)
        rej_sink, rej_id = self.parameterAsSink(
            parameters, self.REJECTED, context, self._fields_rejected(), C.WKB_MULTIPOLYGON, crs)
        exc_sink, exc_id = self.parameterAsSink(
            parameters, self.EXCLUSIONS, context, QgsFields(), C.WKB_MULTIPOLYGON, crs)

        request = QgsFeatureRequest()
        if study is not None:
            request.setFilterRect(study.boundingBox())
        eligible = []  # (fid, value, rating, limit_in, avail_sep, geometry, flags)
        total = max(soils.featureCount(), 1)
        for i, feat in enumerate(soils.getFeatures(request)):
            if feedback.isCanceled():
                return {}
            feedback.setProgress(int(30.0 * i / total))
            if not feat.hasGeometry():
                continue
            geom = self._valid(feat.geometry())
            if study is not None:
                if not geom.intersects(study):
                    continue
                geom = geom.intersection(study)
                if geom.isEmpty():
                    continue
            value = feat[soil_field]
            rating = R.rate_soil(value, method)
            limit_in = R.depth_to_inches(feat[depth_field], depth_units) if depth_field else None
            reason = rating.reason
            avail = None
            flags = list(rating.flags)
            if rating.suitable and limits["min_load_rate"] > 0 and \
                    rating.loading_rate < limits["min_load_rate"] - 1e-9:
                rating.suitable = False
                reason = ("Loading rate %.2f is below the county minimum of %.2f gal/sq ft/day "
                          "for a conventional field" % (rating.loading_rate, limits["min_load_rate"]))
            county_sep = False
            if rating.suitable:
                rating.required_sep_in, county_sep = R.separation_needed(
                    rating.required_sep_in, limits.get("min_sep_in", 0.0))
            if rating.suitable and depth_field:
                ok, avail = R.check_separation(limit_in, bed_depth, rating.required_sep_in)
                if ok is None:
                    flags.append("Limiting layer depth missing; separation not checked")
                elif not ok:
                    rating.suitable = False
                    reason = ("Only %.0f in between bed bottom (%.0f in) and limiting layer "
                              "(%.0f in); %.0f in required%s" % (
                                  avail, bed_depth, limit_in, rating.required_sep_in,
                                  " by the county" if county_sep else ""))
            if rating.suitable and texture_field and R.is_sandy(feat[texture_field]):
                flags.append("Sand/gravel texture: Illustration D setbacks need Department approval")
            if not rating.suitable:
                if rej_sink is not None:
                    rf = QgsFeature(self._fields_rejected())
                    rf.setGeometry(self._flat(geom, multi=True))
                    rf.setAttributes([feat.id(), str(value), limit_in, reason[:254]])
                    rej_sink.addFeature(rf)
                continue
            eligible.append((feat.id(), value, rating, limit_in, avail, geom, flags))

        feedback.pushInfo("%d soil polygons pass the soil and separation tests." % len(eligible))
        if not eligible:
            results = {self.OUTPUT: out_id}
            if rej_sink is not None:
                results[self.REJECTED] = rej_id
            return results

        extent = QgsGeometry.unaryUnion([e[5] for e in eligible]).boundingBox()

        # 2. Setback / exclusion zones -------------------------------------
        exclusion_geoms = []
        parcels = []
        parcel_src = self.parameterAsSource(parameters, self.PARCELS, context)
        sb_prop = limits["sb_property"] * ft
        if parcel_src is not None:
            grow = extent.buffered(sb_prop + 1)
            for pid, g in self._read_geoms(parcel_src, crs, context, grow):
                parcels.append((pid, g))
                if sb_prop > 0:
                    ring = g.constGet().boundary()
                    if ring is not None:
                        exclusion_geoms.append(QgsGeometry(ring).buffer(sb_prop, SEGMENTS))
            feedback.pushInfo("Parcels: %d, property-line setback %.1f ft." % (
                len(parcels), sb_prop / ft))

        for key, sb_key, label, _ in self.SETBACK_LAYERS:
            src = self.parameterAsSource(parameters, key, context)
            if src is None:
                continue
            dist = (limits[self.COUNTY_KEY[sb_key]] if sb_key in self.COUNTY_KEY
                    else self.parameterAsDouble(parameters, sb_key, context)) * ft
            grow = extent.buffered(dist + 1)
            n = 0
            for _, g in self._read_geoms(src, crs, context, grow):
                if dist > 0:
                    exclusion_geoms.append(g.buffer(dist, SEGMENTS))
                elif g.type() == C.GEOM_POLYGON:
                    exclusion_geoms.append(g)
                n += 1
            feedback.pushInfo("%s: %d features, setback %.1f ft." % (label, n, dist / ft))

        dem = self.parameterAsRasterLayer(parameters, self.DEM, context)
        if dem is not None and max_slope > 0:
            exclusion_geoms.extend(self._slope_exclusion(dem, max_slope, crs, context, feedback))
        feedback.setProgress(50)

        exclusion = QgsGeometry.unaryUnion(exclusion_geoms) if exclusion_geoms else None
        if exclusion is not None and exc_sink is not None:
            ef = QgsFeature()
            ef.setGeometry(self._flat(exclusion, multi=True))
            exc_sink.addFeature(ef)

        parcel_index = None
        if parcels:
            parcel_index = QgsSpatialIndex()
            parcel_lookup = {}
            for pid, g in parcels:
                f = QgsFeature(pid)
                f.setGeometry(g)
                parcel_index.addFeature(f)
                parcel_lookup[pid] = g

        # 3. Subtract exclusions, split by parcel, size-check -------------
        fields = self._fields_output()
        written = adequate = 0
        for n, (fid, value, rating, limit_in, avail, geom, flags) in enumerate(eligible):
            if feedback.isCanceled():
                return {}
            feedback.setProgress(50 + int(50.0 * n / len(eligible)))
            pieces = []
            if parcel_index is not None:
                for pid in parcel_index.intersects(geom.boundingBox()):
                    pg = parcel_lookup[pid]
                    if pg.intersects(geom):
                        pieces.append((pid, geom.intersection(pg)))
            else:
                pieces.append((None, geom))

            req_sqft = R.required_bed_area_sqft(rating, bedrooms, commercial, reserve,
                                                limits["min_field_sqft"])
            for pid, piece in pieces:
                if exclusion is not None and piece.intersects(exclusion):
                    piece = piece.difference(exclusion)
                if min_width > 0 and not piece.isEmpty():
                    opened = piece.buffer(-min_width / 2.0, SEGMENTS).buffer(min_width / 2.0, SEGMENTS)
                    piece = opened.intersection(piece) if not opened.isEmpty() else opened
                for part in self._polygon_parts(piece):
                    area_sqft = part.area() / (ft * ft)
                    if area_sqft < 1.0:
                        continue
                    big = area_sqft >= req_sqft
                    if only_adequate and not big:
                        continue
                    out = QgsFeature(fields)
                    out.setGeometry(self._flat(part))
                    out.setAttributes([
                        fid, str(value), pid, round(rating.sqft_per_bedroom, 1),
                        round(rating.loading_rate, 3), rating.required_sep_in,
                        None if limit_in is None else round(limit_in, 1),
                        None if avail is None else round(avail, 1),
                        round(req_sqft, 0), round(area_sqft, 0), 1 if big else 0,
                        "; ".join(flags)[:254]])
                    out_sink.addFeature(out)
                    written += 1
                    adequate += 1 if big else 0

        feedback.pushInfo("Wrote %d candidate polygons; %d are large enough for "
                          "the required bed area (see req_sqft per polygon)." % (written, adequate))
        results = {self.OUTPUT: out_id}
        if rej_sink is not None:
            results[self.REJECTED] = rej_id
        if exc_sink is not None:
            results[self.EXCLUSIONS] = exc_id
        return results
