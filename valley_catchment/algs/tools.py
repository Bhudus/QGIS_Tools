# -*- coding: utf-8 -*-
import json

import numpy as np
from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsFeatureSink, QgsField, QgsFields, QgsGeometry,
    QgsPointXY, QgsProcessing, QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingParameterEnum,
    QgsProcessingParameterExtent, QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFile, QgsProcessingParameterFileDestination, QgsProcessingParameterNumber,
    QgsProcessingParameterPoint, QgsProcessingParameterRasterDestination, QgsProcessingParameterRasterLayer,
    QgsProcessingParameterString, QgsWkbTypes)

from ..core import dem, flow, net, report, terrain

SITE = "Site files (*.json)"
WGS = "EPSG:4326"


class Alg(QgsProcessingAlgorithm):
    NAME = TITLE = HELP = ""

    def name(self):
        return self.NAME

    def displayName(self):
        return self.TITLE

    def shortHelpString(self):
        return self.HELP

    def createInstance(self):
        return type(self)()

    def num(self, name, text, default, lo, hi, optional=False):
        self.addParameter(QgsProcessingParameterNumber(name, text, QgsProcessingParameterNumber.Double, default, optional, lo, hi))

    def pick(self, name, text, options, default):
        self.addParameter(QgsProcessingParameterEnum(name, text, options, defaultValue=default))

    def out(self, name, text, kind):
        self.addParameter(QgsProcessingParameterFileDestination(name, text, kind))

    def processAlgorithm(self, p, context, feedback):
        try:
            return self.work(p, context, feedback)
        except (terrain.ValleyError, net.NetError) as e:
            raise QgsProcessingException(str(e))


class GetElevation(Alg):
    NAME, TITLE = "get_elevation", "1. Get elevation data"
    HELP = ("Downloads ground elevation (Copernicus, 30 m) for an area and saves it as a raster in metres.\n\nMake the area well "
            "larger than the valley, so that the whole catchment is inside: up to the hilltops on every side. It can be up to about "
            "90 × 90 km, but 10 to 30 km is quicker to work with.\n\nThese heights include tree tops and roofs. They are good enough to "
            "find a catchment, but not to lay out plots, canals or bunds. Use a field survey for those.\n\nNeeds an internet connection.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterExtent("EXTENT", "Area"))
        self.addParameter(QgsProcessingParameterRasterDestination("OUTPUT", "Elevation"))

    def work(self, p, context, feedback):
        e = self.parameterAsExtent(p, "EXTENT", context, QgsCoordinateReferenceSystem(WGS))
        if e.isEmpty():
            raise QgsProcessingException("Choose an area.")
        out = self.parameterAsOutputLayer(p, "OUTPUT", context)
        r = dem.download(e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum(), out, feedback.pushInfo, feedback.setProgress,
                         feedback.isCanceled)
        return {"OUTPUT": out} if r else {}


class Catchment(Alg):
    NAME, TITLE = "catchment", "2. Find the catchment"
    HELP = ("Finds the land that drains to a point: a planned bund, spillway, culvert or canal intake.\n\nClick the … button beside "
            "Outlet to pick the point on the map. The tool moves it to the nearest stream within the distance you allow. <b>Check on the "
            "map that it went to the right stream</b>, because a wrong stream gives a wrong flow.\n\nIn flat or forested valleys the "
            "elevation can send water the wrong way. If you have lines for the real streams, add them as Known streams.\n\nThe site file "
            "is for tool 3.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer("DEM", "Elevation (from tool 1, or your own)"))
        self.addParameter(QgsProcessingParameterPoint("OUTLET", "Outlet"))
        self.addParameter(QgsProcessingParameterString("NAME", "Name of the site", "", optional=True))
        self.num("SNAP", "Move the outlet to a stream within (m)", 150, 0, 5000)
        self.num("STREAM_HA", "A stream starts where this much land drains to it (ha)", 25, 0.1, 10000)
        self.addParameter(QgsProcessingParameterFeatureSource("STREAMS_IN", "Known streams (optional)",
                                                              [QgsProcessing.TypeVectorLine], optional=True))
        S = QgsProcessingParameterFeatureSink
        self.addParameter(S("CATCHMENT", "Catchment", QgsProcessing.TypeVectorPolygon))
        self.addParameter(S("STREAMS", "Streams", QgsProcessing.TypeVectorLine))
        self.addParameter(S("POINT", "Outlet used", QgsProcessing.TypeVectorPoint))
        self.out("SITE", "Site file", SITE)

    def work(self, p, context, feedback):
        lay = self.parameterAsRasterLayer(p, "DEM", context)
        if lay is None:
            raise QgsProcessingException("Choose the elevation layer.")
        wgs = QgsCoordinateReferenceSystem(WGS)
        ll = self.parameterAsPoint(p, "OUTLET", context, wgs)
        z, bad, gt, wkt = dem.load(lay.source(), ll.x(), ll.y(), feedback.pushInfo)
        crs = QgsCoordinateReferenceSystem.fromWkt(wkt)
        q = self.parameterAsPoint(p, "OUTLET", context, crs)
        rc = int(np.floor((q.y() - gt[3]) / gt[5])), int(np.floor((q.x() - gt[0]) / gt[1]))
        if not (0 <= rc[0] < z.shape[0] and 0 <= rc[1] < z.shape[1]):
            raise QgsProcessingException("The outlet is outside the elevation layer.")
        burn = None
        src = self.parameterAsSource(p, "STREAMS_IN", context)
        if src is not None:
            tr = QgsCoordinateTransform(src.sourceCrs(), crs, context.transformContext())
            w = []
            for f in src.getFeatures():
                g = QgsGeometry(f.geometry())
                if not g.isEmpty():
                    g.transform(tr)
                    w.append(g.asWkt())
            burn = dem.burn_mask(w, z.shape, gt, wkt)
        feedback.setProgress(5)
        c = terrain.catchment(z, bad, gt[1], rc, self.parameterAsDouble(p, "SNAP", context),
                              self.parameterAsDouble(p, "STREAM_HA", context), burn, feedback.isCanceled, feedback.setProgress)
        if c is None:
            return {}
        if c["cut"]:
            raise QgsProcessingException(
                "The catchment runs off the edge of the elevation layer, so its area would be too small. Get elevation for a larger "
                "area with tool 1, or check that the outlet is not beside a large river.")
        if not c["on_stream"]:
            feedback.pushWarning("There is no stream within that distance, so the outlet went to the lowest-lying drainage nearby. "
                                 "Check it on the map.")
        cols = z.shape[1]
        xy = lambda i: QgsPointXY(gt[0] + (i % cols + .5) * gt[1], gt[3] + (i // cols + .5) * gt[5])     # noqa: E731
        back = QgsCoordinateTransform(crs, wgs, context.transformContext())
        deg = lambda pts: [[round(v.x(), 6), round(v.y(), 6)] for v in (back.transform(a) for a in pts)]    # noqa: E731
        poly = QgsGeometry.fromWkt(dem.rings(c["inside"], gt, wkt))
        name = self.parameterAsString(p, "NAME", context)
        site = {"format": "valley-site", "version": 1, "name": name}
        site["lon"], site["lat"] = deg([xy(c["outlet"])])[0]
        for k in ("area_km2", "path_m", "drop_m", "path_slope", "slope_10_85", "mean_slope", "outlet_m", "top_m", "mean_m"):
            site[k] = round(c[k], 6)
        simple = poly.simplify(gt[1] * .75)
        parts = simple.asMultiPolygon() if simple.isMultipart() else [simple.asPolygon()]
        site["outline"] = [deg(a[0]) for a in parts if a]
        site["streams"] = [deg(map(xy, s)) for s in c["lines"]]
        site["path"] = deg(map(xy, c["path"]))
        F = QgsFields()
        for n, t in (("name", QVariant.String), ("area_km2", QVariant.Double), ("path_km", QVariant.Double), ("drop_m", QVariant.Double),
                     ("land_slope_pct", QVariant.Double)):
            F.append(QgsField(n, t))
        at = [name, round(c["area_km2"], 3), round(c["path_m"] / 1000, 3), round(c["drop_m"], 1), round(100 * c["mean_slope"], 1)]
        a, aid = self.parameterAsSink(p, "CATCHMENT", context, F, QgsWkbTypes.MultiPolygon, crs)
        poly.convertToMultiType()
        self.add(a, poly, at)
        G = QgsFields()
        G.append(QgsField("drains_km2", QVariant.Double))
        s, sid = self.parameterAsSink(p, "STREAMS", context, G, QgsWkbTypes.LineString, crs)
        for ln in c["lines"]:
            k = ln[-2] if len(ln) > 2 else ln[-1]
            self.add(s, QgsGeometry.fromPolylineXY([xy(i) for i in ln]), [round(float(c["acc"][k]) * gt[1] ** 2 / 1e6, 3)])
        o, oid = self.parameterAsSink(p, "POINT", context, F, QgsWkbTypes.Point, crs)
        self.add(o, QgsGeometry.fromPointXY(xy(c["outlet"])), at)
        path = self.parameterAsFileOutput(p, "SITE", context)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(site, f)
        feedback.pushInfo("The outlet moved %.0f m to a stream." % c["moved"])
        feedback.pushInfo("Catchment: %.2f km². Longest flow path: %.2f km." % (c["area_km2"], c["path_m"] / 1000))
        return {"CATCHMENT": aid, "STREAMS": sid, "POINT": oid, "SITE": path, "AREA_KM2": c["area_km2"]}

    @staticmethod
    def add(sink, geom, attrs):
        if sink is None:
            return
        f = QgsFeature()
        f.setGeometry(geom)
        f.setAttributes(attrs)
        sink.addFeature(f, QgsFeatureSink.FastInsert)


class DesignFlow(Alg):
    NAME, TITLE = "design_flow", "3. Design flows and water yield"
    HELP = ("Estimates peak flows for once in 2 to 100 years with a low and a high value, and the water leaving the valley each month.\n\n"
            "It needs the site file from tool 2 and the design storms file from the Rainfall and Design Storms plugin. Add that plugin's "
            "monthly rainfall file to get the water through the year.\n\n<b>Set the land cover and soil for your valley.</b> The starting "
            "values are only an example. The shares must add up to 100%.\n\nThe safety margin on the storms is already in the design storms "
            "file, so do not add it again.")

    def initAlgorithm(self, config=None):
        F = QgsProcessingParameterFile
        self.addParameter(F("SITE", "Site file (from tool 2)", fileFilter=SITE))
        self.addParameter(F("STORMS", "Design storms (from the rainfall plugin)", fileFilter="CSV files (*.csv)"))
        self.addParameter(F("MONTHS", "Monthly rainfall by year (from the rainfall plugin)", fileFilter="CSV files (*.csv)", optional=True))
        for (k, n, _), d in zip(flow.COVERS, (10, 50, 10, 20, 2, 8)):
            self.num(k, "%s (%%)" % n, d, 0, 100)
        self.pick("SOIL", "Soil", flow.GROUPS, 2)
        self.num("CN", "Curve number, if you know it (replaces land cover and soil)", None, 30, 99, True)
        self.pick("WET", "Soil before the storm", ["Average wetness", "Wet: heavy rain in the days before"], 0)
        self.pick("SHAPE", "Storm shape", flow.SHAPES, 1)
        self.pick("BOTTOM", "Valley", flow.BOTTOMS, 0)
        self.num("TO24", "24-hour rain ÷ 1-day rain", 1.13, 1, 1.5)
        self.num("ET", "Reference evaporation (mm a year)", sum(flow.ET0), 500, 3000)
        self.num("SOILMM", "Water the soil can hold for plants (mm)", 150, 20, 500)
        self.num("HOLD", "Ground water held over to the next month (%)", 60, 0, 95)
        self.out("REPORT", "Report", "HTML files (*.html)")
        self.out("FLOWS", "Design flows", "CSV files (*.csv)")
        self.out("SITE_OUT", "Site file with flows", SITE)

    def work(self, p, context, feedback):
        d = lambda k: self.parameterAsDouble(p, k, context)                  # noqa: E731
        e = lambda k: self.parameterAsEnum(p, k, context)                    # noqa: E731
        try:
            with open(self.parameterAsFile(p, "SITE", context), encoding="utf-8") as f:
                site = json.load(f)
            assert site["format"] == "valley-site"
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            raise QgsProcessingException("The site file could not be read. Make it with tool 2.")
        storms = flow.read_storms(self.parameterAsFile(p, "STORMS", context))
        shares = {k: d(k) for k, _, _ in flow.COVERS}
        given = p.get("CN") is not None
        cn = d("CN") if given else flow.curve_number(shares, e("SOIL"))
        opts = {"wet": e("WET") == 1, "shape": e("SHAPE"), "bottom": e("BOTTOM"), "to24": d("TO24"), "cn_given": given}
        F = flow.flows(storms, site["area_km2"], site["path_m"], site["mean_slope"], site["path_slope"], cn, opts["wet"],
                       opts["shape"], opts["bottom"], opts["to24"])
        feedback.setProgress(50)
        y = None
        months = self.parameterAsFile(p, "MONTHS", context)
        if months:
            ys, rain = flow.read_months(months)
            et = [v * d("ET") / sum(flow.ET0) for v in flow.ET0]
            y = {"years": ys, "rain": rain, "et0": et, "soil": d("SOILMM"), "hold": d("HOLD") / 100}
            y["flow"] = flow.water_yield(rain, et, y["soil"], y["hold"])
        rep, fl, so = (self.parameterAsFileOutput(p, k, context) for k in ("REPORT", "FLOWS", "SITE_OUT"))
        with open(rep, "w", encoding="utf-8") as f:
            f.write(report.report(site, F, shares, e("SOIL"), opts, y))
        report.write_flows(fl, F)
        site["curve_number"] = round(F["cn"], 1)
        site["tc_hours"] = round(F["tc"], 3)
        site["flows"] = [{"years": r["years"], "rain_24h_mm": round(r["p24"], 1), "low_m3s": round(r["low"], 3),
                          "peak_m3s": round(r["peak"], 3), "high_m3s": round(r["high"], 3), "volume_m3": round(r["volume_m3"])} for r in F["rows"]]
        if y:
            q = y["flow"] * site["area_km2"] * 1000
            site["monthly_m3"] = {"average": [round(v) for v in q.mean(0)], "dry_1_in_5": [round(v) for v in np.percentile(q, 20, 0)]}
        with open(so, "w", encoding="utf-8") as f:
            json.dump(site, f)
        mid = next((r for r in F["rows"] if r["years"] == 10), F["rows"][0])
        feedback.pushInfo("Once in %d years: %.1f m³/s (low %.1f, high %.1f)." % (mid["years"], mid["peak"], mid["low"], mid["high"]))
        return {"REPORT": rep, "FLOWS": fl, "SITE_OUT": so, "PEAK_10": mid["peak"]}
