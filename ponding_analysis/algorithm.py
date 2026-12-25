"""Ponding Analysis: a QGIS Processing algorithm.

For the ponds of a field: stage-storage, the rain that fills them, where they spill,
how long a storm leaves crops under water, and which ponds matter most.
"""
import math
import os

import numpy as np
from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsColorRampShader,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsFillSymbol,
    QgsGeometry,
    QgsLineSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterRasterDestination,
    QgsProcessingParameterRasterLayer,
    QgsRasterLayer,
    QgsRasterShader,
    QgsRendererCategory,
    QgsSingleBandPseudoColorRenderer,
    QgsSingleSymbolRenderer,
    QgsUnitTypes,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.PyQt.QtGui import QColor, QIcon

from .core import ponding as P
from .core.report import report_html

ZUNITS = ["Feet", "Metres"]
RATE_UNITS = ["in/day", "mm/day"]
FT_PER_M = 1.0 / 0.3048
MAX_CELLS = 2_000_000
MIN_RATE = 0.01                          # in/day: keeps every pond draining in the end
LONG, SHORT, DRY = "Too long", "In time", "No water"
_POST = {}


def _ft_per_unit(crs):
    try:
        from qgis.core import Qgis
        m = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), Qgis.DistanceUnit.Meters)
    except (ImportError, AttributeError):
        m = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), QgsUnitTypes.DistanceMeters)
    return m * FT_PER_M


def _open_raster(layer, what):
    from osgeo import gdal
    ds = gdal.Open(layer.source())
    if ds is None:
        raise QgsProcessingException("Could not open the {} with GDAL.".format(what))
    return ds


def _read_dem(layer, feedback):
    """The DEM as (array, valid, geotransform), coarsened if it is very large."""
    from osgeo import gdal
    src = _open_raster(layer, "DEM")
    nx, ny = src.RasterXSize, src.RasterYSize
    if nx * ny > MAX_CELLS:
        f = math.sqrt(nx * ny / MAX_CELLS)
        gt0 = src.GetGeoTransform()
        feedback.pushInfo("The DEM has {:,} cells: it is resampled to cells {:.1f} times "
                          "larger.".format(nx * ny, f))
        src = gdal.Warp("", src, format="MEM", xRes=abs(gt0[1]) * f, yRes=abs(gt0[5]) * f,
                        resampleAlg="average")
    band = src.GetRasterBand(1)
    arr = band.ReadAsArray().astype(float)
    nd = band.GetNoDataValue()
    valid = np.isfinite(arr)
    if nd is not None:
        valid &= arr != nd
    return arr, valid, src.GetGeoTransform()


class _Styler(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, kind, tolerance=24.0):
        super().__init__()
        self.kind = kind
        self.tolerance = tolerance

    def _hours(self, layer):
        """Classes by the crop's tolerance. Set here, since QGIS's own range comes from a
        sample of the cells, which can miss small ponds (it then shows infinity)."""
        t = self.tolerance if self.tolerance > 0 else 24.0
        items = [QgsColorRampShader.ColorRampItem(0.0, QColor(255, 255, 255, 0), "Stays dry")]
        low = 0.0
        for high, colour in ((t, "#9ecae1"), (2 * t, "#fed976"), (4 * t, "#fd8d3c"),
                             (math.inf, "#bd0026")):
            label = ("Up to {:g} h (tolerated)".format(high) if low == 0 else
                     "Over {:g} h".format(low) if math.isinf(high) else
                     "{:g} to {:g} h".format(low, high))
            items.append(QgsColorRampShader.ColorRampItem(high, QColor(colour), label))
            low = high
        ramp = QgsColorRampShader()
        ramp.setColorRampType(QgsColorRampShader.Discrete)
        ramp.setColorRampItemList(items)
        shader = QgsRasterShader()
        shader.setRasterShaderFunction(ramp)
        layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader))
        layer.setOpacity(0.8)
        layer.triggerRepaint()

    def postProcessLayer(self, layer, context, feedback):
        if self.kind == "hours" and isinstance(layer, QgsRasterLayer):
            self._hours(layer)
            return
        if not isinstance(layer, QgsVectorLayer):
            return
        try:
            if self.kind == "ponds":
                cats = []
                for value, colour, label in (
                        (LONG, "214,96,42,150", "Under water longer than the crop tolerates"),
                        (SHORT, "107,174,214,150", "Drains in time"),
                        (DRY, "210,210,210,120", "No water on the field in this storm")):
                    cats.append(QgsRendererCategory(value, QgsFillSymbol.createSimple(
                        {"color": colour, "outline_color": "#33475b", "outline_width": "0.3"}),
                        label))
                layer.setRenderer(QgsCategorizedSymbolRenderer("status", cats))
                s = QgsPalLayerSettings()
                s.fieldName = "pond_id"
                layer.setLabeling(QgsVectorLayerSimpleLabeling(s))
                layer.setLabelsEnabled(True)
            else:
                layer.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple(
                    {"color": "#08519c", "width": "0.6", "line_style": "dash"})))
            layer.triggerRepaint()
        except Exception:  # noqa: BLE001  (styling is a nicety)
            pass


class PondingAnalysisAlgorithm(QgsProcessingAlgorithm):
    DEM, Z_UNITS, FIELD, DEPRESSIONS = "DEM", "Z_UNITS", "FIELD", "DEPRESSIONS"
    RAIN, CN, TOLERANCE = "RAIN", "CN", "TOLERANCE"
    RATE, RATE_RASTER, RATE_UNITS, EVAP = "RATE", "RATE_RASTER", "RATE_UNITS", "EVAP"
    INLETS, FILTER_K, CD = "INLETS", "FILTER_K", "CD"
    MIN_DEPTH, MIN_AREA, SUB_DEPTH = "MIN_DEPTH", "MIN_AREA", "SUB_DEPTH"
    PONDS, PATHS, CURVES, HOURS, REPORT = "PONDS", "PATHS", "CURVES", "HOURS", "REPORT"

    def tr(self, s):
        return QCoreApplication.translate("PondingAnalysis", s)

    def createInstance(self):
        return PondingAnalysisAlgorithm()

    def name(self):
        return "pondinganalysis"

    def displayName(self):
        return self.tr("Ponding analysis")

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def shortHelpString(self):
        return self.tr(
            "<p>Shows which wet spots in a field matter: how much each pond holds, the rain that "
            "fills it, where it spills, and how long a storm leaves the crop under water.</p>"
            "<p><b>DEM</b>: bare earth, not sink-filled. Take it beyond the field, over all the "
            "land that drains to it, or run-on is missed; ponds whose drainage area the DEM cuts "
            "are marked <i>open</i>.</p>"
            "<p><b>Depressions</b> (optional): from Depressions and Laylines. Only the ponds that "
            "hold one are reported, with their dep_id.</p>"
            "<p><b>Storm</b>: set the rain for your place and the return period you design for "
            "(NOAA Atlas 14 in the U.S.). Its runoff is by the NRCS curve number. Ponds fill, "
            "spill into the next and merge, with the runoff arriving at once.</p>"
            "<p><b>Water loss through the soil</b>: how fast ponded water goes down, limited by "
            "the tile or by the soil surface, whichever is slower. Use one rate, or the "
            "<i>Drainage intensity values</i> raster of the Drainage Intensity plugin (Kirkham "
            "equation) with the rate filling its gaps. A crusted or compacted surface can be much "
            "slower.</p>"
            "<p><b>Inlets</b> (optional): the Inlets of Surface and Blind Inlets, to compare "
            "ponding with and without them.</p>"
            "<p><b>Ranking</b>: by acre-hours in the field under water beyond the hours the crop "
            "tolerates. Pond 1 matters most.</p>"
            "<p>Results are in feet, acres, cubic yards, inches and hours. This is a screening "
            "tool: it does not model the flow of water over the ground, culverts the DEM does not "
            "show, or a tile system that is full.</p>")

    def _num(self, name, label, default, lo, hi, advanced=False):
        p = QgsProcessingParameterNumber(name, label, QgsProcessingParameterNumber.Double,
                                         defaultValue=default, minValue=lo, maxValue=hi)
        self._add(p, advanced)

    def _add(self, p, advanced=False):
        if advanced:
            p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)

    def initAlgorithm(self, config=None):
        t = self.tr
        self._add(QgsProcessingParameterRasterLayer(
            self.DEM, t("DEM (bare earth, not sink-filled)")))
        self._add(QgsProcessingParameterEnum(self.Z_UNITS, t("DEM elevation units"),
                                             options=ZUNITS, defaultValue=0))
        self._add(QgsProcessingParameterFeatureSource(
            self.FIELD, t("Field boundary (blank: the whole DEM)"),
            [QgsProcessing.TypeVectorPolygon], optional=True))
        self._add(QgsProcessingParameterFeatureSource(
            self.DEPRESSIONS, t("Depressions (from Depressions and Laylines)"),
            [QgsProcessing.TypeVectorPolygon], optional=True))
        self._num(self.RAIN, t("Storm rain (in)"), 3.0, 0.01, 40.0)
        self._num(self.CN, t("Curve number"), 78.0, 30.0, 100.0)
        self._num(self.TOLERANCE, t("Hours under water the crop tolerates"), 24.0, 0.0, 1000.0)
        self._num(self.RATE, t("Water loss through the soil under a pond (in/day)"), 0.375,
                  MIN_RATE, 1000.0)
        self._add(QgsProcessingParameterRasterLayer(
            self.RATE_RASTER, t("Drainage intensity values (used in place of that rate)"),
            optional=True))
        self._add(QgsProcessingParameterEnum(
            self.RATE_UNITS, t("Drainage intensity units"), options=RATE_UNITS, defaultValue=0))
        self._add(QgsProcessingParameterFeatureSource(
            self.INLETS, t("Inlets (from Surface and Blind Inlets)"),
            [QgsProcessing.TypeVectorPoint], optional=True))
        self._num(self.EVAP, t("Evaporation from the pond (in/day)"), 0.0, 0.0, 2.0, True)
        self._num(self.MIN_DEPTH, t("Report ponds at least this deep (ft)"), 0.5, 0.0, 100.0, True)
        self._num(self.MIN_AREA, t("Report ponds at least this large (acres)"), 0.05, 0.0, 1e6,
                  True)
        self._num(self.SUB_DEPTH, t("Merge sub-ponds shallower than (ft)"), 0.25, 0.0, 100.0, True)
        self._num(self.FILTER_K, t("Blind inlet: sand filter conductivity (ft/day)"), 20.0, 0.01,
                  10000.0, True)
        self._num(self.CD, t("Surface inlet: orifice coefficient"), 0.6, 0.1, 1.0, True)
        self._add(QgsProcessingParameterFeatureSink(
            self.PONDS, t("Ponds"), QgsProcessing.TypeVectorPolygon))
        self._add(QgsProcessingParameterFeatureSink(
            self.PATHS, t("Overflow paths"), QgsProcessing.TypeVectorLine))
        self._add(QgsProcessingParameterFeatureSink(
            self.CURVES, t("Stage-storage"), QgsProcessing.TypeVector))
        self._add(QgsProcessingParameterRasterDestination(
            self.HOURS, t("Hours under water"), optional=True, createByDefault=True))
        self._add(QgsProcessingParameterFileDestination(
            self.REPORT, t("Ponding report"), t("HTML files (*.html)"), optional=True,
            createByDefault=True))

    # ------------------------------------------------------------- helpers
    def _burn(self, source, crs, context, gt, proj, shape, ids=None):
        """Polygons on the DEM grid: 0 outside, else ids[feature number] (or 1)."""
        from osgeo import gdal, ogr, osr
        tr = QgsCoordinateTransform(source.sourceCrs(), crs, context.transformContext())
        srs = osr.SpatialReference()
        srs.ImportFromWkt(proj)
        ds = (ogr.GetDriverByName("Memory") or ogr.GetDriverByName("MEM")).CreateDataSource("m")
        lyr = ds.CreateLayer("m", srs, ogr.wkbUnknown)
        lyr.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
        names = [f.name() for f in source.fields()]
        for n, f in enumerate(source.getFeatures(), 1):
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            g.transform(tr)
            if ids is not None:
                try:
                    ids[n] = str(int(f["dep_id"])) if "dep_id" in names else str(n)
                except (TypeError, ValueError):
                    ids[n] = str(n)
            of = ogr.Feature(lyr.GetLayerDefn())
            of.SetField("v", n if ids is not None else 1)
            of.SetGeometry(ogr.CreateGeometryFromWkb(bytes(g.asWkb())))
            lyr.CreateFeature(of)
        out = gdal.GetDriverByName("MEM").Create("", shape[1], shape[0], 1, gdal.GDT_Int32)
        out.SetGeoTransform(gt)
        out.SetProjection(proj)
        gdal.RasterizeLayer(out, [1], lyr, options=["ATTRIBUTE=v"])
        return out.GetRasterBand(1).ReadAsArray()

    def _rates(self, layer, factor, gt, proj, shape):
        """Drainage intensity (in/day) on the DEM grid, NaN where there is none."""
        from osgeo import gdal
        src = _open_raster(layer, "drainage intensity raster")
        out = gdal.GetDriverByName("MEM").Create("", shape[1], shape[0], 1, gdal.GDT_Float64)
        out.SetGeoTransform(gt)
        out.SetProjection(proj)
        b = out.GetRasterBand(1)
        b.SetNoDataValue(-9999.0)
        b.Fill(-9999.0)
        gdal.Warp(out, src, srcBands=[1], dstBands=[1], resampleAlg="near",
                  srcSRS=layer.crs().toWkt(), dstNodata=-9999.0)
        a = b.ReadAsArray().astype(float)
        a[~np.isfinite(a) | (a < 0)] = np.nan
        return a * factor

    def _read_inlets(self, source, crs, context, gt, terrain, K, cd, feedback):
        names = [f.name() for f in source.fields()]
        need = ("type", "orifice_in", "riser_in", "filter_sqft", "lead_in", "lead_pct")
        if any(k not in names for k in need):
            raise QgsProcessingException(self.tr(
                "The inlets have no sizes: use the Inlets output of Surface and Blind Inlets."))
        tr = QgsCoordinateTransform(source.sourceCrs(), crs, context.transformContext())

        def val(f, k):
            try:
                v = float(f[k])
                return v if v > 0 else None
            except (TypeError, ValueError):
                return None
        rows, cols = terrain.shape
        out, no_lead, off = [], 0, 0
        for f in source.getFeatures():
            g = f.geometry()
            if g is None or g.isEmpty():
                continue
            g.transform(tr)
            p = g.asPoint() if not g.isMultipart() else g.asMultiPoint()[0]
            j, i = int((p.x() - gt[0]) // gt[1]), int((p.y() - gt[3]) // gt[5])
            if not (0 <= i < rows and 0 <= j < cols) or not terrain.wet[i * cols + j]:
                off += 1
                continue
            lead, pct = val(f, "lead_in"), val(f, "lead_pct")
            if lead is None or pct is None:             # not joined to a tile: drains nothing
                no_lead += 1
                continue
            cap = P.pipe_capacity(lead, pct / 100.0) * 3600.0
            if "blind" in str(f["type"]).lower():
                q = (val(f, "filter_sqft") or 0.0) * K / 24.0
                out.append({"cell": i * cols + j, "k": None, "cap": min(q, cap)})
            else:
                d = val(f, "orifice_in") or val(f, "riser_in") or 6.0
                out.append({"cell": i * cols + j, "k": P.orifice_k(d, cd), "cap": cap})
        if no_lead:
            feedback.reportError(self.tr("{} inlet(s) have no lead pipe to a tile and are left "
                                         "out.").format(no_lead))
        if off:
            feedback.reportError(self.tr("{} inlet(s) are not in a pond of this DEM and are left "
                                         "out.").format(off))
        return out

    # ----------------------------------------------------------------- run
    def processAlgorithm(self, parameters, context, feedback):
        dem_layer = self.parameterAsRasterLayer(parameters, self.DEM, context)
        if dem_layer is None:
            raise QgsProcessingException(self.tr("Could not load the DEM."))
        crs = dem_layer.crs()
        if not crs.isValid() or crs.isGeographic():
            raise QgsProcessingException(self.tr(
                "The DEM must be in a projected coordinate system (metres or feet)."))
        V = {k: self.parameterAsDouble(parameters, k, context) for k in (
            self.RAIN, self.CN, self.TOLERANCE, self.RATE, self.EVAP, self.MIN_DEPTH,
            self.MIN_AREA, self.SUB_DEPTH, self.FILTER_K, self.CD)}
        xf = _ft_per_unit(crs)
        zf = 1.0 if self.parameterAsEnum(parameters, self.Z_UNITS, context) == 0 else FT_PER_M
        arr, valid, gt = _read_dem(dem_layer, feedback)
        if not valid.any():
            raise QgsProcessingException(self.tr("The DEM has no data."))
        if gt[2] or gt[4]:
            raise QgsProcessingException(self.tr("The DEM is rotated: warp it to north-up."))
        proj = crs.toWkt()
        cell = math.sqrt(abs(gt[1] * gt[5])) * xf
        feedback.pushInfo(self.tr("DEM: {:,} x {:,} cells of {:.2f} ft.").format(
            arr.shape[1], arr.shape[0], cell))

        feedback.setProgressText(self.tr("Finding the ponds"))
        T = P.Terrain(np.where(valid, arr * zf, 0.0), valid, cell, V[self.SUB_DEPTH])
        feedback.setProgress(40)
        if feedback.isCanceled():
            return {}

        # the field and the depressions
        fsrc = self.parameterAsSource(parameters, self.FIELD, context)
        field = valid.ravel()
        if fsrc is not None:
            field = field & (self._burn(fsrc, crs, context, gt, proj, T.shape) > 0).ravel()
            if not field.any():
                raise QgsProcessingException(self.tr("The field boundary is not on the DEM."))
        dsrc = self.parameterAsSource(parameters, self.DEPRESSIONS, context)
        ids, deps = {}, None
        if dsrc is not None:
            deps = self._burn(dsrc, crs, context, gt, proj, T.shape, ids).ravel()
        ac = P.SQ_FT_PER_ACRE
        ponds = []
        for t in T.tops:
            if (t.depth < V[self.MIN_DEPTH] or t.cells.size * T.ca / ac < V[self.MIN_AREA]
                    or not field[t.cells].any()):
                continue
            held = np.unique(deps[t.cells]) if deps is not None else []
            held = [ids[int(k)] for k in held if k > 0]
            if deps is None or held:
                ponds.append({"top": t, "dep_ids": ", ".join(held)})
        if not ponds:
            raise QgsProcessingException(self.tr(
                "No pond in the field is as deep and as large as asked for."))
        reported = {id(p["top"]) for p in ponds}

        # losses
        rate = np.full(T.z.size, V[self.RATE])
        rl = self.parameterAsRasterLayer(parameters, self.RATE_RASTER, context)
        if rl is not None:
            mm = self.parameterAsEnum(parameters, self.RATE_UNITS, context) == 1
            a = self._rates(rl, 1 / 25.4 if mm else 1.0, gt, proj, T.shape).ravel()
            wet = np.concatenate([p["top"].cells for p in ponds])
            feedback.pushInfo(self.tr("Drainage intensity covers {:.0f}% of the ponds.").format(
                100.0 * np.isfinite(a[wet]).mean()))
            rate = np.where(np.isfinite(a), a, rate)
        rate = (np.maximum(rate, MIN_RATE) + V[self.EVAP]) / 12.0 / 24.0        # ft/h
        isrc = self.parameterAsSource(parameters, self.INLETS, context)
        inlets = None
        if isrc is not None:
            inlets = self._read_inlets(isrc, crs, context, gt, T, V[self.FILTER_K], V[self.CD],
                                       feedback)

        # the storm
        feedback.setProgressText(self.tr("Filling the ponds"))
        runoff = float(P.cn_runoff(V[self.RAIN], V[self.CN]))
        feedback.pushInfo(self.tr("Storm: {:.2f} in of rain, {:.2f} in of runoff.").format(
            V[self.RAIN], runoff))
        if runoff <= 0:
            feedback.reportError(self.tr(
                "This storm makes no runoff, so no pond holds water and every time under water is "
                "0. With curve number {:g}, runoff starts above {:.2f} in of rain.").format(
                    V[self.CN], 0.2 * (1000.0 / V[self.CN] - 10.0)))
        storm, _ = T.storm(runoff / 12.0)
        fill = P.rain_to_fill(T, [p["top"] for p in ponds], V[self.CN])
        feedback.setProgress(65)

        tol = V[self.TOLERANCE]
        hours_map = np.full(T.z.size, np.nan)
        cu = P.CU_FT_PER_CU_YD

        def ponding(res, qs):
            cells, h = T.recede(res["pools"], rate, qs)
            inside = field[cells]
            mine = h[inside]                             # the crop's ground only
            over = np.clip(mine - tol, 0.0, None)
            return (cells, h, float(mine.max()) if mine.size else 0.0,
                    float((over > 0).sum()) * T.ca / ac, float(over.sum()) * T.ca / ac)
        for n, p in enumerate(ponds):
            if feedback.isCanceled():
                return {}
            t = p["top"]
            r = storm[id(t)]
            cells, h, p["pond_h"], p["over_ac"], p["acre_h"] = ponding(r, ())
            hours_map[t.cells] = 0.0                     # in the pond, but above the storm's water
            hours_map[cells] = h
            p.update(cells=cells, area_ac=t.cells.size * T.ca / ac, max_dep_ft=t.depth,
                     vol_cu_yd=t.cap / cu, low_ft=t.low, spill_ft=t.spill,
                     subponds=len(t.leaves()) if t.kids else 0,
                     drain_ac=T.drain_area(t) / ac, open=T.is_open(t),
                     fill_runoff=12.0 * t.cap / T.drain_area(t), fill_rain=fill[id(t)],
                     in_cu_yd=r["inflow"] / cu, over_cu_yd=r["overflow"] / cu,
                     held_cu_yd=sum(v for _, v in r["pools"]) / cu,
                     storm_ac=cells.size * T.ca / ac,
                     storm_ft=max([T.level_of(q, v) - t.low for q, v in r["pools"]
                                   if q.low_cell == t.low_cell] or [0.0]),
                     inlets=None, inlet_h=None, inlet_ac_h=None)
            p["status"] = DRY if p["pond_h"] <= 0 else (LONG if p["over_ac"] > 0 else SHORT)
            if inlets is not None:
                here = [q for q in inlets if (t.cells == q["cell"]).any()]
                p["inlets"] = len(here)
                p["inlet_h"], p["inlet_ac_h"] = p["pond_h"], p["acre_h"]
                if here:
                    hi, _, ai = ponding(r, here)[2:]
                    p["inlet_h"], p["inlet_ac_h"] = hi, ai
            feedback.setProgress(65 + 20 * (n + 1) / len(ponds))
        ponds.sort(key=lambda p: (-p["acre_h"], -p["pond_h"], -p["vol_cu_yd"]))
        for n, p in enumerate(ponds, 1):
            p["pond_id"] = n
        number = {id(p["top"]): p["pond_id"] for p in ponds}
        for p in ponds:
            p["path"], to = T.spill_path(p["top"], reported)
            p["to_id"] = number[id(to)] if to is not None else None
            p["spills_to"] = ("pond {}".format(p["to_id"]) if to is not None
                              else "the edge of the DEM")

        res = self._write(parameters, context, feedback, crs, proj, gt, xf, zf, T, ponds,
                          hours_map, V, runoff, rl is not None, inlets is not None)
        long = [p for p in ponds if p["status"] == LONG]
        feedback.pushInfo(self.tr(
            "{} pond(s) hold {:,.0f} cu yd. In this storm {} stay under water longer than {:g} "
            "hours, {:.2f} acres of the field in all.").format(
                len(ponds), sum(p["vol_cu_yd"] for p in ponds), len(long), tol,
                sum(p["over_ac"] for p in long)))
        nopen = sum(p["open"] for p in ponds)
        if nopen:
            feedback.reportError(self.tr(
                "{} pond(s) are open: the DEM's edge cuts their drainage area, so more runoff may "
                "reach them. A DEM of the whole watershed avoids this.").format(nopen))
        return res

    # -------------------------------------------------------------- output
    def _polygons(self, T, ponds, gt, proj):
        from osgeo import gdal, ogr, osr
        lab = np.zeros(T.z.size, dtype=np.int32)
        for p in ponds:
            lab[p["top"].cells] = p["pond_id"]
        ds = gdal.GetDriverByName("MEM").Create("", T.shape[1], T.shape[0], 1, gdal.GDT_Int32)
        ds.SetGeoTransform(gt)
        ds.SetProjection(proj)
        b = ds.GetRasterBand(1)
        b.WriteArray(lab.reshape(T.shape))
        srs = osr.SpatialReference()
        srs.ImportFromWkt(proj)
        o = (ogr.GetDriverByName("Memory") or ogr.GetDriverByName("MEM")).CreateDataSource("p")
        lyr = o.CreateLayer("p", srs, ogr.wkbPolygon)
        lyr.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
        gdal.Polygonize(b, b, lyr, 0, [])                # 4-connected: valid polygons
        parts = {}
        for f in lyr:
            g = QgsGeometry()
            g.fromWkb(bytes(f.GetGeometryRef().ExportToWkb()))
            parts.setdefault(f.GetField(0), []).append(g)
        out = {}
        for k, gs in parts.items():
            g = QgsGeometry.collectGeometry(gs)
            g.convertToMultiType()
            out[k] = g
        return out

    def _write(self, parameters, context, feedback, crs, proj, gt, xf, zf, T, ponds, hours_map,
               V, runoff, by_raster, with_inlets):
        D, I, S = QVariant.Double, QVariant.Int, QVariant.String

        def fields(spec):
            fs = QgsFields()
            for name, typ in spec:
                fs.append(QgsField(name, typ))
            return fs

        def r(v, d=3):                                   # plain floats: QGIS drops NumPy values
            return None if v is None or not math.isfinite(v) else round(float(v), d)

        def add(sink, fs, geom, attrs):
            f = QgsFeature(fs)
            if geom is not None:
                f.setGeometry(geom)
            f.setAttributes(attrs)
            if not sink.addFeature(f, QgsFeatureSink.FastInsert):
                raise QgsProcessingException(self.tr("Could not write a feature: ")
                                             + sink.lastError())
        res = {}
        fp = fields([
            ("pond_id", I), ("dep_ids", S), ("status", S), ("area_ac", D), ("max_dep_ft", D),
            ("vol_cu_yd", D), ("low_ft", D), ("spill_ft", D), ("subponds", I), ("drain_ac", D),
            ("open", I), ("fill_ro_in", D), ("fill_rain_in", D), ("spills_to", I),
            ("in_cu_yd", D), ("held_cu_yd", D), ("over_cu_yd", D), ("storm_ft", D),
            ("storm_ac", D), ("pond_h", D), ("over_ac", D), ("acre_h", D), ("inlets", I),
            ("inlet_h", D), ("inlet_ac_h", D)])
        sink, res[self.PONDS] = self.parameterAsSink(parameters, self.PONDS, context, fp,
                                                     QgsWkbTypes.MultiPolygon, crs)
        polys = self._polygons(T, ponds, gt, proj)
        for p in ponds:
            add(sink, fp, polys[p["pond_id"]], [
                p["pond_id"], p["dep_ids"] or None, p["status"], r(p["area_ac"]),
                r(p["max_dep_ft"]), r(p["vol_cu_yd"], 1), r(p["low_ft"]), r(p["spill_ft"]),
                p["subponds"], r(p["drain_ac"], 2), int(p["open"]), r(p["fill_runoff"]),
                r(p["fill_rain"], 2), p["to_id"], r(p["in_cu_yd"], 1), r(p["held_cu_yd"], 1),
                r(p["over_cu_yd"], 1), r(p["storm_ft"]), r(p["storm_ac"]), r(p["pond_h"], 1),
                r(p["over_ac"]), r(p["acre_h"], 2), p["inlets"], r(p["inlet_h"], 1),
                r(p["inlet_ac_h"], 2)])
        del sink
        fl = fields([("pond_id", I), ("spills_to", I), ("spill_ft", D), ("length_ft", D),
                     ("over_cu_yd", D)])
        sink, res[self.PATHS] = self.parameterAsSink(parameters, self.PATHS, context, fl,
                                                     QgsWkbTypes.LineString, crs)
        cols = T.shape[1]
        for p in ponds:
            pts = [QgsPointXY(gt[0] + (c % cols + 0.5) * gt[1], gt[3] + (c // cols + 0.5) * gt[5])
                   for c in p["path"]]
            g = QgsGeometry.fromPolylineXY(pts)
            add(sink, fl, g, [p["pond_id"], p["to_id"], r(p["spill_ft"]), r(g.length() * xf, 1),
                              r(p["over_cu_yd"], 1)])
        del sink
        fc = fields([("pond_id", I), ("part", S), ("elev_ft", D), ("stage_ft", D), ("area_ac", D),
                     ("vol_cu_yd", D), ("vol_ac_ft", D)])
        sink, res[self.CURVES] = self.parameterAsSink(parameters, self.CURVES, context, fc,
                                                      QgsWkbTypes.NoGeometry)
        for p in ponds:
            for name, nd in T.names(p["top"], str(p["pond_id"])):
                rows = list(zip(*T.curve(nd)))
                if nd is p["top"]:
                    p["curve"] = [(float(d), float(v) / P.CU_FT_PER_CU_YD) for _, d, _, v in rows]
                for h, d, a, v in rows:
                    add(sink, fc, None, [p["pond_id"], name, r(h), r(d), r(a / P.SQ_FT_PER_ACRE, 4),
                                         r(v / P.CU_FT_PER_CU_YD, 2), r(v / P.SQ_FT_PER_ACRE, 5)])
        del sink

        path = self.parameterAsOutputLayer(parameters, self.HOURS, context)
        if path:
            from osgeo import gdal
            ds = gdal.GetDriverByName("GTiff").Create(path, cols, T.shape[0], 1, gdal.GDT_Float32,
                                                      ["COMPRESS=DEFLATE"])
            if ds is None:
                raise QgsProcessingException(self.tr("Could not write ") + path)
            ds.SetGeoTransform(gt)
            ds.SetProjection(proj)
            b = ds.GetRasterBand(1)
            b.SetNoDataValue(-9999.0)
            b.WriteArray(np.where(np.isfinite(hours_map), hours_map, -9999.0).reshape(T.shape)
                         .astype(np.float32))
            b.ComputeStatistics(False)                   # exact, kept in the file
            b.FlushCache()
            b = None
            ds = None
            res[self.HOURS] = path

        path = self.parameterAsFileOutput(parameters, self.REPORT, context)
        if path:
            loss = ("the drainage intensity raster, {:g} in/day elsewhere" if by_raster
                    else "{:g} in/day").format(V[self.RATE])
            meta = {
                "title": "Ponding analysis", "tolerance": V[self.TOLERANCE],
                "inlets": with_inlets,
                "lines": [
                    "Storm: {:g} in of rain, curve number {:g}, {:.2f} in of runoff.".format(
                        V[self.RAIN], V[self.CN], runoff),
                    "Water loss under the ponds: {}{}. Crop tolerance: {:g} hours.".format(
                        loss, " plus {:g} in/day of evaporation".format(V[self.EVAP])
                        if V[self.EVAP] else "", V[self.TOLERANCE])],
                "notes": [
                    "The storm's runoff arrives at once and the ponds start empty. Time under "
                    "water is from then until the ground is dry, with no more rain.",
                    "Rain to fill counts overflow from ponds upstream.",
                    "The curve treats a pond with sub-ponds as one level pool. Each sub-pond has "
                    "its own curve in the Stage-storage table.",
                    "A culvert or tile intake the DEM does not show makes a pond look larger than "
                    "it is. Check ponds against roads and lanes in the field.",
                    "Inlets are taken to flow freely. A tile system that is full drains slower.",
                    "Check wetland status before draining a pond."]}
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(report_html(meta, ponds))
            res[self.REPORT] = path
        for key, kind in ((self.PONDS, "ponds"), (self.PATHS, "paths"), (self.HOURS, "hours")):
            dest = res.get(key)
            if dest and context.willLoadLayerOnCompletion(dest):
                _POST[dest] = _Styler(kind, V[self.TOLERANCE])
                context.layerToLoadOnCompletionDetails(dest).setPostProcessor(_POST[dest])
        return res
