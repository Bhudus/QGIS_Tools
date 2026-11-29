"""Local to World Coordinates: a QGIS Processing algorithm.

Moves a survey made in local coordinates (a total station on an assumed origin)
onto a projected coordinate system, from control points known in both systems
or from one reference point and a rotation. The transformation itself is in
core.py (no QGIS), so it can be tested on its own.
"""
import math
import os

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsMarkerSymbol,
    QgsPoint,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterCrs,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterPoint,
    QgsProcessingParameterRasterLayer,
    QgsProcessingParameterString,
    QgsRendererCategory,
    QgsUnitTypes,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.PyQt.QtGui import QIcon, QTransform

from . import core as C

PLUGIN_DIR = os.path.dirname(__file__)
LOCAL_UNIT_KEYS = ["us_ft", "ft", "m"]
Z_UNIT_KEYS = [None, "m", "us_ft", "ft"]          # None: the local units
_POST = {}                                         # keeps style post-processors alive

SRC_FILE, SRC_LAYER = 0, 1
M_CONTROL, M_REFERENCE = 0, 1
S_NONE, S_GRID, S_GIVEN, S_SOLVE = 0, 1, 2, 3
Z_KEEP, Z_CONST, Z_POINTS, Z_DEM = 0, 1, 2, 3


def _advanced(param):
    try:
        from qgis.core import Qgis
        param.setFlags(param.flags() | Qgis.ProcessingParameterFlag.Advanced)
    except (ImportError, AttributeError):
        param.setFlags(param.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
    return param


def _meters_per_unit(crs):
    """Metres in one map unit of a projected CRS (US survey feet told from feet)."""
    proj = crs.toProj() or ""
    for tok in proj.split():
        if tok == "+units=us-ft":
            return C.UNITS["us_ft"]
        if tok == "+units=ft":
            return C.UNITS["ft"]
        if tok == "+units=m":
            return 1.0
        if tok.startswith("+to_meter="):
            try:
                return float(tok.split("=", 1)[1])
            except ValueError:
                pass
    try:
        from qgis.core import Qgis
        return QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), Qgis.DistanceUnit.Meters)
    except (ImportError, AttributeError):
        return QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), QgsUnitTypes.DistanceMeters)


def _unit_label(crs):
    mpu = _meters_per_unit(crs)
    if abs(mpu - 1.0) < 1e-9:
        return "m"
    if abs(mpu - C.UNITS["us_ft"]) < 1e-9:
        return "US survey ft"
    if abs(mpu - 0.3048) < 1e-9:
        return "ft"
    return "map units"


class _Styler(QgsProcessingLayerPostProcessorInterface):
    def postProcessLayer(self, layer, context, feedback):
        if not isinstance(layer, QgsVectorLayer):
            return
        try:
            cats = []
            for value, colour, label in (("OK", "#33a02c", "Control point fits"),
                                         ("Check", "#e31a1c", "Control point to check"),
                                         ("Left out", "#999999",
                                          "Flagged and left out of the fit")):
                cats.append(QgsRendererCategory(value, QgsMarkerSymbol.createSimple(
                    {"name": "triangle", "color": colour, "size": "3.2",
                     "outline_color": "#222222"}), label))
            layer.setRenderer(QgsCategorizedSymbolRenderer("STATUS", cats))
            layer.triggerRepaint()
        except Exception:  # noqa: BLE001  (styling is a nicety)
            pass


class LocalToWorldAlgorithm(QgsProcessingAlgorithm):
    SOURCE = "SOURCE"
    POINT_FILE = "POINT_FILE"
    ORDER = "ORDER"
    LAYER = "LAYER"
    LAYER_ID = "LAYER_ID"
    LOCAL_UNITS = "LOCAL_UNITS"
    OUTPUT_CRS = "OUTPUT_CRS"
    METHOD = "METHOD"
    CONTROL = "CONTROL"
    CONTROL_ID = "CONTROL_ID"
    CONTROL_N = "CONTROL_N"
    CONTROL_E = "CONTROL_E"
    CONTROL_Z = "CONTROL_Z"
    TOLERANCE = "TOLERANCE"
    DROP_FLAGGED = "DROP_FLAGGED"
    REF_ID = "REF_ID"
    REF_N = "REF_N"
    REF_E = "REF_E"
    REF_Z = "REF_Z"
    REF_WORLD = "REF_WORLD"
    REF_WORLD_Z = "REF_WORLD_Z"
    ROTATION = "ROTATION"
    SCALE_MODE = "SCALE_MODE"
    SCALE = "SCALE"
    SITE_HEIGHT = "SITE_HEIGHT"
    Z_MODE = "Z_MODE"
    Z_SHIFT = "Z_SHIFT"
    DEM = "DEM"
    DEM_UNITS = "DEM_UNITS"
    Z_UNITS = "Z_UNITS"
    OUTPUT = "OUTPUT"
    CONTROL_OUTPUT = "CONTROL_OUTPUT"
    POINT_FILE_OUTPUT = "POINT_FILE_OUTPUT"

    def tr(self, s):
        return QCoreApplication.translate("LocalToWorld", s)

    def createInstance(self):
        return LocalToWorldAlgorithm()

    def name(self):
        return "localtoworld"

    def displayName(self):
        return self.tr("Local survey to world coordinates")

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(os.path.join(PLUGIN_DIR, "icon.svg"))

    def shortHelpString(self):
        return self.tr(
            "<p>Moves a survey made in <b>local coordinates</b>, such as a total station "
            "set up on an assumed origin (N 5000, E 5000, elevation 100) with north "
            "wherever the crew pointed it, onto a projected <b>coordinate system</b> "
            "(State Plane, UTM), so old survey data lines up with aerial imagery, LiDAR "
            "and new GPS work.</p>"
            "<p><b>Input</b>: the point file from the data collector (text or CSV, "
            "with the column order chosen: P point number, N northing, E easting, "
            "Z elevation, D description; header lines are skipped), or any vector layer "
            "whose coordinates are local (a DXF of the survey, for example: its "
            "coordinate system is ignored, x is read as easting and y as northing). "
            "Give the <b>local units</b>.</p>"
            "<p><b>Method</b>:<br>"
            "<i>Control points</i> (recommended): two or more points known in both "
            "systems, as a point layer in any coordinate system: GPS shots of survey "
            "points that can still be found, or points digitized on imagery "
            "(a corner post, a culvert end). Each is matched to the survey by its point "
            "number, or carries its local northing and easting in two fields. The "
            "shift, rotation and (optionally) scale are fitted by least squares. With "
            "three or more points the fit is checked: each point is left out in turn "
            "and its distance from where the others put it reported; points far off "
            "are flagged <i>Check</i>.<br>"
            "<i>One reference point and a rotation</i>: the local northing and easting "
            "of one point (or its point number), its world position (click it on the "
            "map, or type it, e.g. <tt>-90.1354835,40.4502679 [EPSG:4326]</tt>), and "
            "the azimuth of local north in the world grid (degrees clockwise; "
            "<tt>12.5</tt> or <tt>12 30 00</tt>). With no rotation known, use 0: the "
            "survey is then only shifted.</p>"
            "<p><b>Scale</b>: total stations measure ground distances, which differ from "
            "grid distances by the combined scale factor (tens of ppm: a few hundredths "
            "of a foot per 1000 ft). <i>None</i> keeps the distances as surveyed; "
            "<i>Ground to grid</i> works out the combined factor at the site (projection, "
            "and elevation if the site's ellipsoid height is given); or give a factor, "
            "or solve it from the control points (a solved scale far from 1 points to "
            "wrong units or a bad control point).</p>"
            "<p><b>Elevations</b>: kept as surveyed, shifted by a constant, shifted to "
            "the world elevations of the control (or reference) point(s), or shifted to "
            "a <b>DEM</b> such as LiDAR (the median difference between the DEM and the "
            "surveyed elevations, so a few shots off the ground do not matter). The "
            "output elevation units can differ from the local units.</p>"
            "<p><b>Outputs</b>: the survey in world coordinates (points with point "
            "number, description, local and world coordinates, latitude and longitude; "
            "or the input layer's features moved), the control-point check, and "
            "optionally a world point file in the same column order for the data "
            "collector. The log gives the transformation (reference point, rotation, "
            "scale, elevation shift) so later files from the same site can be "
            "converted with the one-point method, without the control.</p>")

    # ------------------------------------------------------------------ parameters
    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterEnum(
            self.SOURCE, self.tr("Survey data"),
            options=[self.tr("Point file from the total station (text / CSV)"),
                     self.tr("Vector layer in local coordinates (e.g. a DXF)")],
            defaultValue=SRC_FILE))
        self.addParameter(QgsProcessingParameterFile(
            self.POINT_FILE, self.tr("Point file"), optional=True,
            fileFilter="Point files (*.csv *.txt *.pnt *.asc *.xyz);;All files (*.*)"))
        self.addParameter(QgsProcessingParameterEnum(
            self.ORDER, self.tr("Column order of the point file"),
            options=[",".join(o) for o in C.ORDERS], defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.LAYER, self.tr("Layer in local coordinates"),
            [QgsProcessing.TypeVectorAnyGeometry], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.LAYER_ID, self.tr("Point number field of the layer (to match control "
                                   "points)"),
            parentLayerParameterName=self.LAYER, optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.LOCAL_UNITS, self.tr("Local units"),
            options=[self.tr("US survey feet"), self.tr("International feet"),
                     self.tr("Metres")], defaultValue=0))
        self.addParameter(QgsProcessingParameterCrs(
            self.OUTPUT_CRS, self.tr("World coordinate system (projected)"),
            defaultValue="ProjectCrs"))

        self.addParameter(QgsProcessingParameterEnum(
            self.METHOD, self.tr("Method"),
            options=[self.tr("Control points: two or more points known in both systems "
                             "(best fit)"),
                     self.tr("One reference point and a rotation")],
            defaultValue=M_CONTROL))
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.CONTROL, self.tr("Control points: world positions (any coordinate "
                                  "system)"),
            [QgsProcessing.TypeVectorPoint], optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.CONTROL_ID, self.tr("Control points: survey point number field"),
            parentLayerParameterName=self.CONTROL, optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.CONTROL_N, self.tr("Control points: local northing field (instead of "
                                    "the point number)"),
            parentLayerParameterName=self.CONTROL, type=QgsProcessingParameterField.Numeric,
            optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.CONTROL_E, self.tr("Control points: local easting field"),
            parentLayerParameterName=self.CONTROL, type=QgsProcessingParameterField.Numeric,
            optional=True))
        self.addParameter(QgsProcessingParameterField(
            self.CONTROL_Z, self.tr("Control points: world elevation field (output "
                                    "elevation units; for the elevation shift)"),
            parentLayerParameterName=self.CONTROL, type=QgsProcessingParameterField.Numeric,
            optional=True))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.TOLERANCE, self.tr("Control points: flag any farther off than this "
                                    "(local units, 0 = only the 3 x RMS test)"),
            QgsProcessingParameterNumber.Double, defaultValue=0.0, minValue=0.0)))
        self.addParameter(QgsProcessingParameterBoolean(
            self.DROP_FLAGGED, self.tr("Control points: leave out those flagged and fit "
                                       "again"), defaultValue=False))

        self.addParameter(QgsProcessingParameterString(
            self.REF_ID, self.tr("Reference point: point number in the survey (or give "
                                 "its local coordinates below)"), optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            self.REF_N, self.tr("Reference point: local northing"),
            QgsProcessingParameterNumber.Double, defaultValue=5000.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.REF_E, self.tr("Reference point: local easting"),
            QgsProcessingParameterNumber.Double, defaultValue=5000.0))
        self.addParameter(QgsProcessingParameterPoint(
            self.REF_WORLD, self.tr("Reference point: world position (click on the map, "
                                    "or type x,y [CRS])"), optional=True))
        self.addParameter(QgsProcessingParameterString(
            self.ROTATION, self.tr("Rotation: azimuth of local north in the world grid "
                                   "(degrees clockwise; 12.5 or 12 30 00)"),
            defaultValue="0"))
        self.addParameter(QgsProcessingParameterNumber(
            self.REF_Z, self.tr("Reference point: local elevation (for the elevation "
                                "shift, if not taken from the point number)"),
            QgsProcessingParameterNumber.Double, optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            self.REF_WORLD_Z, self.tr("Reference point: world elevation (output elevation "
                                      "units)"),
            QgsProcessingParameterNumber.Double, optional=True))

        self.addParameter(QgsProcessingParameterEnum(
            self.SCALE_MODE, self.tr("Scale"),
            options=[self.tr("None: distances as surveyed"),
                     self.tr("Ground to grid: combined scale factor at the site"),
                     self.tr("Given scale factor"),
                     self.tr("Solve from the control points")],
            defaultValue=S_NONE))
        self.addParameter(QgsProcessingParameterNumber(
            self.SCALE, self.tr("Given scale factor (grid / ground)"),
            QgsProcessingParameterNumber.Double, defaultValue=1.0, minValue=0.5,
            maxValue=2.0))
        self.addParameter(_advanced(QgsProcessingParameterNumber(
            self.SITE_HEIGHT, self.tr("Ground to grid: site ellipsoid height, m (about "
                                      "the elevation less 33 m in the Midwest; blank = "
                                      "projection factor only)"),
            QgsProcessingParameterNumber.Double, optional=True)))

        self.addParameter(QgsProcessingParameterEnum(
            self.Z_MODE, self.tr("Elevations"),
            options=[self.tr("Keep as surveyed"),
                     self.tr("Shift by a constant"),
                     self.tr("Shift to the control / reference point elevations"),
                     self.tr("Shift to a DEM (median difference)")],
            defaultValue=Z_KEEP))
        self.addParameter(QgsProcessingParameterNumber(
            self.Z_SHIFT, self.tr("Elevation shift (output elevation units)"),
            QgsProcessingParameterNumber.Double, defaultValue=0.0))
        self.addParameter(QgsProcessingParameterRasterLayer(
            self.DEM, self.tr("DEM (e.g. LiDAR)"), optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.DEM_UNITS, self.tr("DEM elevation units"),
            options=[self.tr("Metres"), self.tr("US survey feet"),
                     self.tr("International feet")], defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum(
            self.Z_UNITS, self.tr("Output elevation units"),
            options=[self.tr("Same as the local units"), self.tr("Metres"),
                     self.tr("US survey feet"), self.tr("International feet")],
            defaultValue=0))

        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, self.tr("Survey in world coordinates"),
            QgsProcessing.TypeVectorAnyGeometry))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.CONTROL_OUTPUT, self.tr("Control point check"), QgsProcessing.TypeVectorPoint,
            optional=True, createByDefault=True))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.POINT_FILE_OUTPUT, self.tr("World point file for the data collector "
                                            "(same column order)"),
            fileFilter="CSV files (*.csv);;Text files (*.txt)", optional=True,
            createByDefault=False))

    # ------------------------------------------------------------------ helpers
    def _grid_factor(self, crs, x, y, context):
        """Projection scale factor (grid / ellipsoid) at (x, y) of a projected CRS."""
        mpu = _meters_per_unit(crs)
        h = 500.0 / mpu
        da = QgsDistanceArea()
        da.setSourceCrs(crs, context.transformContext())
        da.setEllipsoid(crs.ellipsoidAcronym() or "WGS84")
        ks = []
        for (x1, y1, x2, y2) in ((x - h, y, x + h, y), (x, y - h, x, y + h)):
            d = da.measureLine(QgsPointXY(x1, y1), QgsPointXY(x2, y2))
            if d > 0:
                ks.append(2 * h * mpu / d)
        if not ks:
            raise QgsProcessingException(self.tr(
                "Could not work out the grid scale factor in this coordinate system."))
        return sum(ks) / len(ks)

    def _read_survey(self, parameters, context, feedback):
        """('file', points, skipped, order) or ('layer', source, id field)."""
        if self.parameterAsEnum(parameters, self.SOURCE, context) == SRC_FILE:
            path = self.parameterAsFile(parameters, self.POINT_FILE, context)
            if not path or not os.path.isfile(path):
                raise QgsProcessingException(self.tr("Choose the point file."))
            order = C.ORDERS[self.parameterAsEnum(parameters, self.ORDER, context)]
            with open(path, encoding="utf-8-sig", errors="replace") as fh:
                pts, skipped = C.parse_points(fh.read(), order)
            if not pts:
                raise QgsProcessingException(self.tr(
                    "No points read from the file: check the column order ({})."
                    ).format(",".join(order)))
            return {"kind": "file", "points": pts, "skipped": skipped, "order": order}
        src = self.parameterAsSource(parameters, self.LAYER, context)
        if src is None:
            raise QgsProcessingException(self.tr("Choose the layer in local coordinates."))
        idf = self.parameterAsString(parameters, self.LAYER_ID, context) or None
        pts = []
        if QgsWkbTypes.geometryType(src.wkbType()) == QgsWkbTypes.PointGeometry:
            has_z = QgsWkbTypes.hasZ(src.wkbType())
            for f in src.getFeatures():
                g = f.geometry()
                if g is None or g.isEmpty():
                    continue
                v = g.vertexAt(0)
                z = v.z() if has_z and not math.isnan(v.z()) else None
                pid = str(f[idf]) if idf else str(f.id())
                pts.append({"id": pid, "n": v.y(), "e": v.x(), "z": z, "desc": "",
                            "fid": f.id()})
        return {"kind": "layer", "source": src, "id_field": idf, "points": pts}

    # ------------------------------------------------------------------ run
    def processAlgorithm(self, parameters, context, feedback):
        crs = self.parameterAsCrs(parameters, self.OUTPUT_CRS, context)
        if crs is None or not crs.isValid():
            raise QgsProcessingException(self.tr("Choose the world coordinate system."))
        if crs.isGeographic():
            raise QgsProcessingException(self.tr(
                "Choose a projected coordinate system (State Plane or UTM, for example), "
                "not latitude/longitude: the survey is a flat grid."))
        lu = LOCAL_UNIT_KEYS[self.parameterAsEnum(parameters, self.LOCAL_UNITS, context)]
        mpu = _meters_per_unit(crs)
        uf = C.UNITS[lu] / mpu                          # local units -> map units
        ulab, mlab = C.UNIT_LABELS[lu], _unit_label(crs)
        zkey = Z_UNIT_KEYS[self.parameterAsEnum(parameters, self.Z_UNITS, context)] or lu
        zconv = C.UNITS[lu] / C.UNITS[zkey]              # local elevations -> output units
        zlab = C.UNIT_LABELS[zkey]

        survey = self._read_survey(parameters, context, feedback)
        pts = survey["points"]
        by_id = {}
        for p in pts:
            by_id.setdefault(str(p["id"]).strip(), p)
        if survey["kind"] == "file":
            feedback.pushInfo(self.tr("Read {} points ({} lines skipped: headers or "
                                      "notes).").format(len(pts), len(survey["skipped"])))
            if survey["skipped"] and len(survey["skipped"]) <= 10:
                feedback.pushInfo(self.tr("Skipped lines: {}").format(
                    ", ".join(str(k) for k in survey["skipped"])))

        method = self.parameterAsEnum(parameters, self.METHOD, context)
        smode = self.parameterAsEnum(parameters, self.SCALE_MODE, context)
        given = self.parameterAsDouble(parameters, self.SCALE, context)
        site_h = parameters.get(self.SITE_HEIGHT)
        site_h = None if site_h in (None, "") else self.parameterAsDouble(
            parameters, self.SITE_HEIGHT, context)

        def combined(x, y):
            k = self._grid_factor(crs, x, y, context)
            msg = self.tr("Grid scale factor of the projection at the site: {:.8f}").format(k)
            if site_h is not None:
                ke = C.elevation_factor(site_h)
                msg += self.tr("; elevation factor at {:.0f} m: {:.8f}").format(site_h, ke)
                k *= ke
            else:
                msg += self.tr(" (no site height given: elevation factor left out)")
            feedback.pushInfo(msg)
            feedback.pushInfo(self.tr("Combined scale factor (grid / ground): {:.8f} "
                                      "({:+.1f} ppm)").format(k, (k - 1) * 1e6))
            return k

        control_rows = []
        ref_local_z = ref_world_z = None
        if method == M_CONTROL:
            T, info, control_rows = self._fit_from_control(
                parameters, context, feedback, crs, by_id, uf, smode, given, combined)
        else:
            if smode == S_SOLVE:
                raise QgsProcessingException(self.tr(
                    "A scale can only be solved from control points; choose None, Ground "
                    "to grid or a given scale factor for the one-point method."))
            rid = (self.parameterAsString(parameters, self.REF_ID, context) or "").strip()
            if rid:
                if rid not in by_id:
                    raise QgsProcessingException(self.tr(
                        "Reference point number {} is not in the survey.").format(rid))
                e0, n0, ref_local_z = by_id[rid]["e"], by_id[rid]["n"], by_id[rid]["z"]
            else:
                e0 = self.parameterAsDouble(parameters, self.REF_E, context)
                n0 = self.parameterAsDouble(parameters, self.REF_N, context)
            if parameters.get(self.REF_Z) not in (None, "") and ref_local_z is None:
                ref_local_z = self.parameterAsDouble(parameters, self.REF_Z, context)
            if parameters.get(self.REF_WORLD) in (None, ""):
                raise QgsProcessingException(self.tr(
                    "Give the world position of the reference point."))
            wp = self.parameterAsPoint(parameters, self.REF_WORLD, context, crs)
            try:
                rot = C.parse_angle(self.parameterAsString(parameters, self.ROTATION, context))
            except C.LocalToWorldError as e:
                raise QgsProcessingException(str(e))
            sf = {S_NONE: 1.0, S_GIVEN: given}.get(smode)
            if smode == S_GRID:
                sf = combined(wp.x(), wp.y())
            T = C.from_reference(e0, n0, wp.x(), wp.y(), rot, uf, sf)
            info = {"scale_factor": sf}
            if parameters.get(self.REF_WORLD_Z) not in (None, ""):
                ref_world_z = self.parameterAsDouble(parameters, self.REF_WORLD_Z, context)

        # ---- elevation shift
        zmode = self.parameterAsEnum(parameters, self.Z_MODE, context)
        zshift = 0.0
        if zmode == Z_CONST:
            zshift = self.parameterAsDouble(parameters, self.Z_SHIFT, context)
        elif zmode == Z_POINTS:
            if method == M_CONTROL:
                diffs = [r["world_z"] - r["local_z"] * zconv for r in control_rows
                         if r.get("world_z") is not None and r.get("local_z") is not None]
                med, mad, n = C.robust_shift(diffs)
                if med is None:
                    raise QgsProcessingException(self.tr(
                        "No control point has both a world elevation (field) and a "
                        "surveyed elevation."))
                zshift = med
                feedback.pushInfo(self.tr("Elevation shift from {} control points: {:+.3f} "
                                          "{} (spread {:.3f}).").format(n, med, zlab, mad))
            else:
                if ref_world_z is None or ref_local_z is None:
                    raise QgsProcessingException(self.tr(
                        "The elevation shift from the reference point needs its local "
                        "elevation (point number or field) and its world elevation."))
                zshift = ref_world_z - ref_local_z * zconv
        elif zmode == Z_DEM:
            zshift = self._dem_shift(parameters, context, feedback, crs, survey, T, zconv,
                                     zkey, zlab)

        # ---- report the transformation
        self._report(feedback, T, info, method, ulab, mlab, zshift, zlab, zmode, uf)

        # ---- write
        out = self._write(parameters, context, feedback, crs, survey, T, zconv, zshift)
        if control_rows:
            out.update(self._write_control(parameters, context, crs, control_rows, mlab))
        return out

    # ------------------------------------------------------------------ control fit
    def _fit_from_control(self, parameters, context, feedback, crs, by_id, uf, smode, given,
                          combined):
        csrc = self.parameterAsSource(parameters, self.CONTROL, context)
        if csrc is None:
            raise QgsProcessingException(self.tr(
                "Choose the control point layer (or use the one-point method)."))
        idf = self.parameterAsString(parameters, self.CONTROL_ID, context) or None
        nf = self.parameterAsString(parameters, self.CONTROL_N, context) or None
        ef = self.parameterAsString(parameters, self.CONTROL_E, context) or None
        zf = self.parameterAsString(parameters, self.CONTROL_Z, context) or None
        if not idf and not (nf and ef):
            raise QgsProcessingException(self.tr(
                "Say how the control points are matched to the survey: the survey point "
                "number field, or the local northing and easting fields."))
        xform = QgsCoordinateTransform(csrc.sourceCrs(), crs, context.transformContext())
        rows, unmatched = [], []
        for f in csrc.getFeatures():
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            g = QgsGeometry(g)
            if csrc.sourceCrs().isValid():
                g.transform(xform)
            v = g.vertexAt(0)
            row = {"fid": f.id(), "x": v.x(), "y": v.y(), "world_z": None}
            if zf and f[zf] not in (None, "") and _is_num(f[zf]):
                row["world_z"] = float(f[zf])
            if nf and ef and _is_num(f[nf]) and _is_num(f[ef]):
                row.update(id=str(f[idf]) if idf else str(f.id()),
                           n=float(f[nf]), e=float(f[ef]), local_z=None)
                if idf and str(f[idf]).strip() in by_id:
                    row["local_z"] = by_id[str(f[idf]).strip()]["z"]
            elif idf:
                key = str(f[idf]).strip()
                if key not in by_id:
                    unmatched.append(key)
                    continue
                p = by_id[key]
                row.update(id=key, n=p["n"], e=p["e"], local_z=p["z"])
            else:
                unmatched.append(str(f.id()))
                continue
            rows.append(row)
        if unmatched:
            feedback.reportError(self.tr("{} control point(s) not found in the survey and "
                                         "left out: {}").format(
                len(unmatched), ", ".join(unmatched[:20])), False)
        if len(rows) < 2:
            raise QgsProcessingException(self.tr(
                "{} control point(s) matched the survey; at least two are needed (or use "
                "the one-point method with a rotation).").format(len(rows)))
        local = [(r["e"], r["n"]) for r in rows]
        world = [(r["x"], r["y"]) for r in rows]
        fixed = {S_NONE: 1.0, S_GIVEN: given, S_SOLVE: None}.get(smode)
        if smode == S_GRID:
            fixed = combined(sum(x for x, _ in world) / len(world),
                             sum(y for _, y in world) / len(world))
        try:
            T, info = C.fit_control(local, world, uf, fixed)
        except C.LocalToWorldError as e:
            raise QgsProcessingException(str(e))
        tol = self.parameterAsDouble(parameters, self.TOLERANCE, context)
        checks = C.check_control(local, world, uf, fixed, tol * uf if tol > 0 else None)
        for r, (loo, flag) in zip(rows, checks):
            r.update(loo=loo, flag=flag, status="Check" if flag else "OK")
        flagged = [r for r in rows if r["flag"]]
        if flagged and self.parameterAsBool(parameters, self.DROP_FLAGGED, context):
            kept = [r for r in rows if not r["flag"]]
            if len(kept) < 2:
                feedback.reportError(self.tr(
                    "Too few control points would be left to leave out those flagged; "
                    "all are used."), False)
            else:
                T, info = C.fit_control([(r["e"], r["n"]) for r in kept],
                                        [(r["x"], r["y"]) for r in kept], uf, fixed)
                for r in flagged:
                    r["status"] = "Left out"
                feedback.pushInfo(self.tr("Left out of the fit: {}").format(
                    ", ".join(r["id"] for r in flagged)))
        for r in rows:
            fx, fy = (float(v) for v in T.apply(r["e"], r["n"]))
            r.update(fit_x=fx, fit_y=fy, dx=r["x"] - fx, dy=r["y"] - fy,
                     res=math.hypot(r["x"] - fx, r["y"] - fy))
        if smode == S_SOLVE:
            w = C.scale_warning(info["scale_factor"])
            if w:
                feedback.reportError(w, False)
        if info["n"] == 2 and smode == S_SOLVE:
            feedback.reportError(self.tr(
                "Two control points with the scale solved fit exactly: there is nothing "
                "to check them against. A third point gives a check."), False)
        still = [r["id"] for r in rows if r["status"] == "Check"]
        if still:
            feedback.reportError(self.tr(
                "Control points to check: {}. They are still in the fit and pull it toward "
                "them: correct or remove them, or tick 'leave out those flagged', and run "
                "again.").format(", ".join(still)), False)
        return T, info, rows

    # ------------------------------------------------------------------ DEM
    def _dem_shift(self, parameters, context, feedback, crs, survey, T, zconv, zkey, zlab):
        """Median of (DEM - surveyed elevation) over the survey, in output units."""
        dem = self.parameterAsRasterLayer(parameters, self.DEM, context)
        if dem is None or not dem.isValid():
            raise QgsProcessingException(self.tr("Choose the DEM for the elevation shift."))
        dkey = ["m", "us_ft", "ft"][self.parameterAsEnum(parameters, self.DEM_UNITS, context)]
        dem_to_out = C.UNITS[dkey] / C.UNITS[zkey]
        xf = QgsCoordinateTransform(crs, dem.crs(), context.transformContext())
        prov = dem.dataProvider()
        samples = []
        for e, n, z in self._survey_xyz(survey):
            if z is None:
                continue
            x, y = T.apply(e, n)
            try:
                pt = xf.transform(QgsPointXY(float(x), float(y)))
            except Exception:  # noqa: BLE001
                continue
            val, ok = prov.sample(pt, 1)
            if ok and val is not None and not math.isnan(val):
                samples.append((val, z))
            if len(samples) >= 200000:
                break
        if not samples:
            raise QgsProcessingException(self.tr(
                "No surveyed point with an elevation falls on the DEM: check the "
                "horizontal transformation first (run with the elevations kept)."))
        diffs = [v * dem_to_out - z * zconv for v, z in samples]
        med, mad, n = C.robust_shift(diffs)
        feedback.pushInfo(self.tr("Elevation shift to the DEM from {} points: {:+.3f} {} "
                                  "(median absolute deviation {:.3f}).").format(
            n, med, zlab, mad))
        return med

    @staticmethod
    def _survey_xyz(survey):
        if survey["kind"] == "file" or survey["points"]:
            for p in survey["points"]:
                yield p["e"], p["n"], p["z"]
            return
        src = survey["source"]
        if not QgsWkbTypes.hasZ(src.wkbType()):
            return
        for f in src.getFeatures():
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            for v in g.vertices():
                if not math.isnan(v.z()):
                    yield v.x(), v.y(), v.z()

    # ------------------------------------------------------------------ log
    def _report(self, feedback, T, info, method, ulab, mlab, zshift, zlab, zmode, uf):
        sf = T.scale / uf
        feedback.pushInfo("")
        feedback.pushInfo(self.tr("Transformation ({}):").format(
            self.tr("fitted to {} control points").format(info["n"]) if method == M_CONTROL
            else self.tr("one reference point")))
        feedback.pushInfo(self.tr("  Local N {:.3f}, E {:.3f} ({}) -> world E {:.3f}, "
                                  "N {:.3f} ({})").format(T.n0, T.e0, ulab, T.x0, T.y0, mlab))
        rot = (T.rotation + 180.0) % 360.0 - 180.0
        feedback.pushInfo(self.tr("  Rotation: local north at azimuth {:.6f} deg ({}) "
                                  "clockwise from grid north").format(rot, C.dms(rot)))
        line = self.tr("  Scale factor (grid / ground): {:.8f} ({:+.1f} ppm)").format(
            sf, (sf - 1) * 1e6)
        if abs(uf - 1.0) > 1e-12:
            line += self.tr(", with {:.10f} {} per {}").format(uf, mlab, ulab)
        feedback.pushInfo(line)
        if method == M_CONTROL:
            rms = self.tr("  RMS of the control residuals: {:.3f} {}").format(info["rms"], mlab)
            if abs(uf - 1.0) > 1e-12:
                rms += " ({:.3f} {})".format(info["rms"] / uf, ulab)
            feedback.pushInfo(rms)
        if zmode != Z_KEEP:
            feedback.pushInfo(self.tr("  Elevation shift: {:+.3f} {}").format(zshift, zlab))
        feedback.pushInfo(self.tr(
            "  To convert more files from this site without the control, use the one-point "
            "method with reference point N {:.3f}, E {:.3f}, world position {:.3f}, {:.3f}, "
            "rotation {:.6f} and a given scale factor of {:.8f}.").format(
            T.n0, T.e0, T.x0, T.y0, rot, sf))
        feedback.pushInfo("")

    # ------------------------------------------------------------------ outputs
    def _write(self, parameters, context, feedback, crs, survey, T, zconv, zshift):
        out = {}
        to_ll = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem("EPSG:4326"),
                                       context.transformContext())
        if survey["kind"] == "file":
            pts = survey["points"]
            has_z = any(p["z"] is not None for p in pts)
            fields = QgsFields()
            for name, typ in (("POINT", QVariant.String), ("DESC", QVariant.String),
                              ("LOCAL_N", QVariant.Double), ("LOCAL_E", QVariant.Double),
                              ("LOCAL_Z", QVariant.Double), ("NORTHING", QVariant.Double),
                              ("EASTING", QVariant.Double), ("ELEV", QVariant.Double),
                              ("LAT", QVariant.Double), ("LON", QVariant.Double)):
                fields.append(QgsField(name, typ))
            wkb = QgsWkbTypes.PointZ if has_z else QgsWkbTypes.Point
            sink, dest = self.parameterAsSink(parameters, self.OUTPUT, context, fields, wkb,
                                              crs)
            if sink is None:
                raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))
            world_pts = []
            for i, p in enumerate(pts):
                if feedback.isCanceled():
                    break
                x, y = (float(v) for v in T.apply(p["e"], p["n"]))
                z = None if p["z"] is None else p["z"] * zconv + zshift
                try:
                    ll = to_ll.transform(QgsPointXY(x, y))
                    lat, lon = ll.y(), ll.x()
                except Exception:  # noqa: BLE001
                    lat = lon = None
                f = QgsFeature(fields)
                f.setGeometry(QgsGeometry(QgsPoint(x, y, z if z is not None else math.nan))
                              if has_z else QgsGeometry.fromPointXY(QgsPointXY(x, y)))
                f.setAttributes([p["id"], p["desc"], p["n"], p["e"], p["z"], y, x, z, lat,
                                 lon])
                sink.addFeature(f, QgsFeatureSink.FastInsert)
                world_pts.append({"id": p["id"], "n": y, "e": x, "z": z, "desc": p["desc"]})
                feedback.setProgress(100.0 * (i + 1) / len(pts))
            out[self.OUTPUT] = dest
            self._write_point_file(parameters, context, feedback, world_pts,
                                   survey["order"], out)
            return out

        src = survey["source"]
        sink, dest = self.parameterAsSink(parameters, self.OUTPUT, context, src.fields(),
                                          src.wkbType(), crs)
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))
        qt = QTransform(*T.qtransform_args())
        has_z = QgsWkbTypes.hasZ(src.wkbType())
        total = max(1, src.featureCount())
        world_pts = []
        idf = survey["id_field"]
        for i, f in enumerate(src.getFeatures()):
            if feedback.isCanceled():
                break
            g = f.geometry()
            if g is not None and not g.isEmpty():
                g = QgsGeometry(g)
                if has_z:
                    g.transform(qt, zshift / zconv, zconv)
                else:
                    g.transform(qt)
                f.setGeometry(g)
                if QgsWkbTypes.geometryType(src.wkbType()) == QgsWkbTypes.PointGeometry:
                    v = g.vertexAt(0)
                    world_pts.append({"id": str(f[idf]) if idf else str(f.id()),
                                      "n": v.y(), "e": v.x(),
                                      "z": v.z() if has_z and not math.isnan(v.z()) else None,
                                      "desc": ""})
            sink.addFeature(f, QgsFeatureSink.FastInsert)
            feedback.setProgress(100.0 * (i + 1) / total)
        out[self.OUTPUT] = dest
        self._write_point_file(parameters, context, feedback, world_pts, "PNEZD", out)
        return out

    def _write_point_file(self, parameters, context, feedback, world_pts, order, out):
        path = self.parameterAsFileOutput(parameters, self.POINT_FILE_OUTPUT, context)
        if not path:
            return
        if not world_pts:
            feedback.reportError(self.tr("A point file can only be written for points; "
                                         "none written."), False)
            return
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(C.format_points(world_pts, order, 3))
        feedback.pushInfo(self.tr("World point file ({}): {}").format(",".join(order), path))
        out[self.POINT_FILE_OUTPUT] = path

    def _write_control(self, parameters, context, crs, rows, mlab):
        fields = QgsFields()
        for name, typ in (("POINT", QVariant.String), ("LOCAL_N", QVariant.Double),
                          ("LOCAL_E", QVariant.Double), ("FIT_N", QVariant.Double),
                          ("FIT_E", QVariant.Double), ("D_N", QVariant.Double),
                          ("D_E", QVariant.Double), ("RESIDUAL", QVariant.Double),
                          ("LEFT_OUT", QVariant.Double), ("STATUS", QVariant.String),
                          ("NOTE", QVariant.String)):
            fields.append(QgsField(name, typ))
        sink, dest = self.parameterAsSink(parameters, self.CONTROL_OUTPUT, context, fields,
                                          QgsWkbTypes.Point, crs)
        if sink is None:
            return {}
        for r in rows:
            f = QgsFeature(fields)
            f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(r["x"], r["y"])))
            f.setAttributes([r["id"], r["n"], r["e"], r["fit_y"], r["fit_x"], r["dy"],
                             r["dx"], r["res"], r["loo"], r["status"], r["flag"]])
            sink.addFeature(f, QgsFeatureSink.FastInsert)
        if context.willLoadLayerOnCompletion(dest):
            _POST[dest] = _Styler()
            context.layerToLoadOnCompletionDetails(dest).setPostProcessor(_POST[dest])
        return {self.CONTROL_OUTPUT: dest}


def _is_num(v):
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False
