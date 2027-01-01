# -*- coding: utf-8 -*-
import datetime as dt
import json
import math
import os

import numpy as np
from osgeo import gdal, ogr, osr
from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsCoordinateTransform, QgsFeature, QgsFeatureSink, QgsField, QgsFields, QgsGeometry, QgsProcessing, QgsProcessingAlgorithm,
    QgsProcessingException, QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFile, QgsProcessingParameterFileDestination, QgsProcessingParameterNumber, QgsProcessingParameterRasterDestination,
    QgsProcessingParameterRasterLayer, QgsProcessingParameterString, QgsUnitTypes, QgsWkbTypes)

from ..core import balance, rain, report, storage, weather

CSV = "CSV files (*.csv *.txt)"
STORE = "CSV files (*.csv)"
HTML = "HTML files (*.html)"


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

    def out(self, name, text, kind):
        self.addParameter(QgsProcessingParameterFileDestination(name, text, kind))

    def save(self, p, context, text):
        path = self.parameterAsFileOutput(p, "REPORT", context)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def tell(self, notes, feedback):
        for t, k in notes:
            (feedback.pushWarning if k == "bad" else feedback.pushInfo)(t)

    def pick(self, name, text, options, default):
        self.addParameter(QgsProcessingParameterEnum(name, text, options, defaultValue=default))

    def processAlgorithm(self, p, context, feedback):
        try:
            return self.work(p, context, feedback)
        except (balance.WaterError, storage.StorageError, rain.RainError, weather.WeatherError) as e:
            raise QgsProcessingException(str(e))


class BundStorage(Alg):
    NAME, TITLE = "bund_storage", "1. Water behind a bund"
    HELP = ("Draw a line for the bund across the valley. The tool finds how much water it holds at each height, the land it floods, and the soil the bund "
            "needs.\n\n<b>Ground surface:</b> use one from a proper survey, such as from the survey tool of Paddy leveling or from Surface Interpolation. Satellite "
            "elevation is far too rough for bunds of 1 or 2 m.\n\n<b>Bund line:</b> take it up the slope on both sides, to ground higher than the bund top. The survey must "
            "cover the whole pond upstream.\n\n<b>Spillway floor below the bund top:</b> take it from tool 2 of the Canal and Spillway Sizing plugin. The water is full "
            "at that level.\n\nThe storage file goes into tool 3, which shows how long the water lasts.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer("DEM", "Ground surface"))
        self.pick("VUNITS", "Units of the ground surface", ["metres", "US survey feet", "international feet"], 0)
        self.addParameter(QgsProcessingParameterFeatureSource("BUND", "Bund line", [QgsProcessing.TypeVectorLine]))
        self.num("HEIGHT", "Height of the bund at its lowest point (m)", 1.5, 0.2, 15)
        self.num("FREE", "Spillway floor below the bund top (cm)", 75, 10, 500)
        self.num("CREST", "Width of the bund top (m)", 1, 0.3, 10)
        self.num("UP", "Water side of the bund (m across for 1 m down)", 2.5, 0.5, 6)
        self.num("DOWN", "Dry side of the bund (m across for 1 m down)", 2, 0.5, 6)
        self.num("SETTLE", "Extra height for settling (%)", 10, 0, 30)
        self.num("LABOR", "Soil moved by one person in a day (m³)", 2, 0.1, 1000)
        self.addParameter(QgsProcessingParameterFeatureSink("POND", "Flooded land when full", QgsProcessing.TypeVectorPolygon))
        self.addParameter(QgsProcessingParameterRasterDestination("DEPTH", "Water depth when full"))
        self.out("CURVE", "Storage file", STORE)
        self.out("REPORT", "Report", HTML)

    def work(self, p, context, feedback):
        N = lambda k: self.parameterAsDouble(p, k, context)                              # noqa: E731
        dem = self.parameterAsRasterLayer(p, "DEM", context)
        if dem is None:
            raise QgsProcessingException("The ground surface could not be read.")
        crs = dem.crs()
        if not crs.isValid() or crs.isGeographic():
            raise QgsProcessingException("The ground surface uses degrees (or has no coordinate system). Reproject it to a metric system such as UTM.")
        k = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), QgsUnitTypes.DistanceMeters)
        unit = [1.0, 1200 / 3937.0, 0.3048][self.parameterAsEnum(p, "VUNITS", context)]
        ds = gdal.Open(dem.source())
        if ds is None:
            raise QgsProcessingException("The ground surface must be a raster file, such as a GeoTIFF.")
        gt, band = ds.GetGeoTransform(), ds.GetRasterBand(1)
        if gt[2] or gt[4] or abs(abs(gt[1]) - abs(gt[5])) > 1e-3 * abs(gt[1]):
            raise QgsProcessingException("The ground surface is rotated or its cells are not square. Save it again with square cells.")
        if ds.RasterXSize * ds.RasterYSize > 40000000:
            raise QgsProcessingException("The ground surface is very large. Clip it to the valley.")
        z = band.ReadAsArray().astype(float)
        nd = band.GetNoDataValue()
        z[~np.isfinite(z) | ((z == nd) if nd is not None else False) | (np.abs(z) > 1e5)] = np.nan
        z *= unit
        cell = abs(gt[1]) * k
        src = self.parameterAsSource(p, "BUND", context)
        tr = QgsCoordinateTransform(src.sourceCrs(), crs, context.transformContext())
        parts = []
        for f in src.getFeatures():
            g = QgsGeometry(f.geometry())
            if not g.isNull() and not g.isEmpty():
                g.transform(tr)
                parts.append(g)
        g = QgsGeometry.unaryUnion(parts) if len(parts) > 1 else parts[0] if parts else None
        if g is not None and g.isMultipart():
            g = g.mergeLines()
        if g is None or len(g.asGeometryCollection()) != 1:
            raise QgsProcessingException("Give one bund line. This layer has %s. Select the one you want and tick “Selected features only”." % ("none" if g is None else "%d that do not join" % len(g.asGeometryCollection())))
        xy = np.array([(v.x(), v.y()) for v in g.vertices()])
        pix = np.column_stack([(xy[:, 0] - gt[0]) / gt[1], (xy[:, 1] - gt[3]) / gt[5]])
        pix = pix[np.r_[True, np.hypot(*np.diff(pix, axis=0).T) > 1e-9]]
        P = storage.pool(z, pix, feedback.isCanceled)
        if P is None:
            return {}
        # Ground along the bund
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(pix, axis=0).T))] * cell
        s = np.linspace(0, d[-1], max(3, int(math.ceil(d[-1] / cell * 2)) + 1))
        c, r = np.interp(s, d, pix[:, 0]) - .5, np.interp(s, d, pix[:, 1]) - .5
        i, j = np.floor(r).astype(int), np.floor(c).astype(int)
        ii, jj = np.clip(i, 0, z.shape[0] - 2), np.clip(j, 0, z.shape[1] - 2)
        fr, fc = np.clip(r - ii, 0, 1), np.clip(c - jj, 0, 1)
        ground = z[ii, jj] * (1 - fr) * (1 - fc) + z[ii + 1, jj] * fr * (1 - fc) + z[ii, jj + 1] * (1 - fr) * fc + z[ii + 1, jj + 1] * fr * fc
        ok = np.isfinite(ground)
        if ok.mean() < 0.9:
            raise QgsProcessingException("Part of the bund lies outside the ground surface. Extend the survey or shorten the line.")
        ground = np.interp(s, s[ok], ground[ok])
        free, crest, up, down, settle = N("FREE") / 100, N("CREST"), N("UP"), N("DOWN"), 1 + N("SETTLE") / 100
        low, top = float(ground.min()), float(ground.min()) + N("HEIGHT")
        full, notes = top - free, []
        if full <= P["bottom"] + 0.05:
            raise QgsProcessingException("The bund is too low: the spillway floor would be at the ground. Make the bund higher than %.2f m." % (free + 0.05 + P["bottom"] - low))
        r0, c0 = P["spill_cell"]
        where = "x %.1f, y %.1f" % (gt[0] + (c0 + .5) * gt[1], gt[3] + (r0 + .5) * gt[5])
        if full > P["spill"] + 1e-6:
            if P["edge"]:
                notes.append(("The pond reaches the edge of your survey at level %.2f m (near %s). It cannot be worked out above that, so this report stops there. Survey further to see more." % (P["spill"], where), "bad"))
            else:
                notes.append(("Water would run round the bund at level %.2f m (near %s), below the %.2f m you asked for. This report stops there. Make the bund longer, up to higher ground." % (P["spill"], where, full), "bad"))
            full = P["spill"]
            top = full + free
        ends = min(ground[0], ground[-1])
        if ends < top - 0.05:
            notes.append(("The bund line ends on ground %.2f m below the bund top. Take it further up the slope." % (top - ends), "bad"))
        if cell > 5:
            notes.append(("The cells are %.3g m wide, which is coarse for a bund. Use a surface from a survey with cells of 1 to 5 m." % cell, "bad"))
        if top - low > 2:
            notes.append(("A bund over 2 m high needs an engineer's design. Use this only as a first idea.", "bad"))
        if full - P["bottom"] < 0.5:
            notes.append(("The water is less than 50 cm deep when full. Most of it will evaporate early in the dry season.", ""))
        step = next(x for x in (0.05, 0.1, 0.2, 0.25, 0.5, 1, 2) if (min(P["spill"], full + 1) - P["bottom"]) / x <= 14)
        most = min(P["spill"], full + 1)
        at = np.unique(np.round(np.r_[np.arange(step, most - P["bottom"] - 1e-6, step), full - P["bottom"]], 6))
        at = at[(np.abs(at - (full - P["bottom"])) > 0.2 * step) | (np.abs(at - (full - P["bottom"])) < 1e-6)]
        A, V = storage.curve(z, P["levels"], P["bottom"] + at, cell * cell)
        T = []
        for x, a, v in zip(at, A, V):
            lev = P["bottom"] + x
            q, length, _, _ = storage.earth(s, ground, low + (lev + free - low) * settle, crest, up, down)
            T.append((x, lev, a, v, lev + free, q, length))
        w = int(np.argmin(np.abs(at - (full - P["bottom"]))))
        _, _, high, base = storage.earth(s, ground, top, crest, up, down)
        info = {"name": os.path.basename(src.sourceName()) or "Bund", "high": high, "base": base, "crest": crest, "free": free, "labor": N("LABOR"), "settle": N("SETTLE"), "cell": cell}
        path = self.parameterAsFileOutput(p, "CURVE", context)
        # A close curve for tool 3
        fine = np.unique(np.round(np.r_[0, np.linspace(0, at[-1], 41), at], 6))
        fa, fv = storage.curve(z, P["levels"], P["bottom"] + fine, cell * cell)
        fq = [storage.earth(s, ground, low + (P["bottom"] + x + free - low) * settle, crest, up, down)[0] for x in fine]
        storage.write_curve(path, fine, (P["bottom"] + fine) / unit, fa, fv, fq, float(at[w]))
        # Map layers
        depth = np.full(z.shape, -9999.0, "f4")
        mask = np.zeros(z.shape, np.uint8)
        for cellq, lev in P["levels"].items():
            if lev < full:
                depth[cellq], mask[cellq] = full - z[cellq], 1
        dp = self.parameterAsOutputLayer(p, "DEPTH", context)
        o = gdal.GetDriverByName("GTiff").Create(dp, z.shape[1], z.shape[0], 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE"])
        if o is None:
            raise QgsProcessingException("The depth file could not be written: %s" % dp)
        o.SetGeoTransform(gt)
        o.SetProjection(ds.GetProjection())
        o.GetRasterBand(1).SetNoDataValue(-9999)
        o.GetRasterBand(1).WriteArray(depth)
        o = None
        m = gdal.GetDriverByName("MEM").Create("", z.shape[1], z.shape[0], 1, gdal.GDT_Byte)
        m.SetGeoTransform(gt)
        m.GetRasterBand(1).WriteArray(mask)
        mem = ogr.GetDriverByName("Memory").CreateDataSource("m")
        lay = mem.CreateLayer("p", osr.SpatialReference(ds.GetProjection()) if ds.GetProjection() else None, ogr.wkbPolygon)
        gdal.Polygonize(m.GetRasterBand(1), m.GetRasterBand(1), lay, -1, [])
        shape = QgsGeometry.unaryUnion([QgsGeometry.fromWkt(f.GetGeometryRef().ExportToWkt()) for f in lay])
        shape.convertToMultiType()
        fl = QgsFields()
        for n in ("level", "depth_m", "area_ha", "volume_m3", "bund_top", "bund_soil_m3"):
            fl.append(QgsField(n, QVariant.Double))
        sink, sid = self.parameterAsSink(p, "POND", context, fl, QgsWkbTypes.MultiPolygon, crs)
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(p, "POND"))
        q = T[w]
        ft = QgsFeature(fl)
        ft.setGeometry(shape)
        ft.setAttributes([round(float(v), d) for v, d in ((q[1] / unit, 3), (q[0], 2), (q[2] / 1e4, 3), (q[3], 1), (q[4] / unit, 3), (q[5], 1))])
        if not sink.addFeature(ft, QgsFeatureSink.FastInsert):
            raise QgsProcessingException("Could not write the flooded land: %s" % sink.lastError())
        del sink
        self.tell(notes, feedback)
        feedback.pushInfo("Full at level %.2f m: %.0f m³ of water on %.2f ha. The bund needs %.0f m³ of soil." % (q[1], q[3], q[2] / 1e4, q[5]))
        return {"POND": sid, "DEPTH": dp, "CURVE": path, "REPORT": self.save(p, context, report.bund(info, T, w, (s, ground), notes)), "VOLUME_M3": q[3], "AREA_M2": q[2], "SOIL_M3": q[5], "FULL_LEVEL": q[1]}


class DugPond(Alg):
    NAME, TITLE = "dug_pond", "2. Dug pond"
    HELP = ("Works out how much water a pond dug into the ground holds, and how much soil must be dug. The sides slope, so the bottom is smaller than the top.\n\n"
            "Gentle sides are safer and last longer: 2 across to 1 down suits loam, 1.5 stiff clay, and 3 sandy soil.\n\nThe storage file goes into tool 3, which shows "
            "how long the water lasts.")

    def initAlgorithm(self, config=None):
        self.num("L", "Length at ground level (m)", 25, 2, 1000)
        self.num("B", "Width at ground level (m)", 15, 2, 1000)
        self.num("D", "Depth (m)", 2, 0.3, 10)
        self.num("SIDE", "Side slope (m across for 1 m down)", 2, 0, 6)
        self.num("FREE", "Water below the ground when full (cm)", 30, 0, 300)
        self.num("LABOR", "Soil dug by one person in a day (m³)", 2, 0.1, 1000)
        self.out("CURVE", "Storage file", STORE)
        self.out("REPORT", "Report", HTML)

    def work(self, p, context, feedback):
        N = lambda k: self.parameterAsDouble(p, k, context)                              # noqa: E731
        V = {"L": N("L"), "B": N("B"), "D": N("D"), "side": N("SIDE"), "free": N("FREE") / 100, "labor": N("LABOR"), "name": "Dug pond"}
        h, A, v, soil, V["l"], V["b"] = storage.dug(V["L"], V["B"], V["D"], V["side"], V["free"])
        notes = []
        if V["side"] < 1:
            notes.append(("The sides are very steep and may fall in. Use at least 1 across to 1 down in stiff clay, and more in other soils.", "bad"))
        if V["D"] > 2:
            notes.append(("Digging deeper than 2 m by hand is dangerous without sloping sides and someone watching.", "bad"))
        path = self.parameterAsFileOutput(p, "CURVE", context)
        storage.write_curve(path, h, None, A, v, np.full(len(h), soil), float(h[-1]))
        self.tell(notes, feedback)
        feedback.pushInfo("It holds %.0f m³ and needs %.0f m³ of digging." % (v[-1], soil))
        return {"CURVE": path, "REPORT": self.save(p, context, report.dug(V, h, A, v, soil, notes)), "VOLUME_M3": float(v[-1]), "SOIL_M3": soil}


class Lasting(Alg):
    NAME, TITLE = "lasting", "3. How long the water lasts"
    HELP = ("Follows the water in a pond day by day through all the years of a weather file. Shows when it fills, when it runs dry, and how much of a dry-season crop it can "
            "water.\n\n<b>Storage file:</b> from tool 1 or 2.\n\n<b>Weather:</b> weather_daily.csv from tool 4 of the Rainfall and Design Storms plugin, or from the Climate Projections "
            "plugin. A plain daily rainfall file also works.\n\n<b>Water coming in:</b> the site file from the Valley Catchment plugin, or the area of land that drains to the pond. "
            "Set the area to 0 if only rain falls into it.\n\n<b>Measured flows</b> of the stream in the dry season make the answer much better: give the records file of the Field Record "
            "phone page, or a CSV with date and flow_ls.\n\n<b>Seepage</b> is the least certain value. The report shows how the answer changes with it, and how to measure it.")

    def initAlgorithm(self, config=None):
        F = QgsProcessingParameterFile
        self.addParameter(F("CURVE", "Storage file (from tool 1 or 2)", fileFilter=STORE))
        self.addParameter(F("WEATHER", "Daily weather or rainfall", fileFilter=CSV))
        self.pick("ORDER", "Dates in the file", rain.ORDERS, 0)
        self.addParameter(F("SITE", "Site file from the Valley Catchment plugin", optional=True, fileFilter="Site files (*.json)"))
        self.num("HA", "Or type the land that drains to the pond (ha)", None, 0, 100000, True)
        self.pick("CROP", "Crop to water", [c[0] for c in balance.CROPS], 6)
        self.pick("WHEN", "Planted or transplanted on", [balance.date_name(i) for i in range(len(balance.DATES))], 23)
        self.num("EFF", "Water taken that reaches the crop (%)", 60, 10, 100)
        self.num("OTHER", "Water for people and animals (m³ a day)", 0, 0, 100000)
        self.num("SEEP", "Seepage (mm a day)", 4, 0, 100)
        self.num("CN", "Curve number of the land (empty: from the site file, or 75)", None, 30, 98, True)
        self.num("SOIL", "Water the land's soil holds for plants (mm)", 150, 20, 500)
        self.num("K", "Life of the springs: days to fall to a third", 60, 5, 400)
        self.addParameter(F("FLOWS", "Measured flows (optional)", optional=True, fileFilter=CSV))
        self.addParameter(QgsProcessingParameterString("FSITE", "Name of the site in that file, if it has several", "", optional=True))
        self.num("ETYEAR", "For a rainfall file: reference evaporation (mm a year)", sum(balance.ET0), 500, 3000)
        self.num("ELEV", "For a weather file: elevation (m)", 100, -100, 5000)
        self.num("LAT", "For a weather file without a site file: latitude (degrees)", 8.5, -60, 60)
        self.out("REPORT", "Report", HTML)
        self.out("DAILY", "Water in the pond each day, with no crop", STORE)

    def given(self, p, name):
        return p.get(name) not in (None, "")

    def site(self, p, context):
        path = self.parameterAsFile(p, "SITE", context)
        if not path:
            return {}
        try:
            with open(path, encoding="utf-8") as f:
                s = json.load(f)
            assert s["format"] == "valley-site" and float(s["area_km2"]) > 0 and abs(float(s["lat"])) <= 66
            return s
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            raise QgsProcessingException("This is not a site file from the Valley Catchment and Design Flow plugin.")

    def climate(self, p, context, feedback, lat, notes):
        """First day, rain and ETo for whole years."""
        path, order = self.parameterAsFile(p, "WEATHER", context), self.parameterAsEnum(p, "ORDER", context)
        r = rain.read_csv(path, order)
        ys = r.full_years()
        if len(ys) < 5:
            raise QgsProcessingException("The file has %d full years. At least 5 are needed." % len(ys))
        bad = [y for y in range(ys[0], ys[-1] + 1) if y not in ys]
        if bad:
            raise QgsProcessingException("More than 5% of the days are missing in: " + ", ".join(map(str, bad)) + ". Tool 4 of the Rainfall and Design Storms plugin fills such gaps.")
        i = (r.year >= ys[0]) & (r.year <= ys[-1])
        days, p_ = r.ord[i], r.mm[i]
        first = r.date(int(np.flatnonzero(i)[0]))
        whole = first.replace(month=1, day=1).toordinal(), first.replace(year=ys[-1], month=12, day=31).toordinal()
        full = np.full(whole[1] - whole[0] + 1, np.nan)
        full[days - whole[0]] = p_
        gap = int(np.isnan(full).sum())
        if gap:
            notes.append(("Rain is missing on %d days. They were taken as dry." % gap, ""))
        first, p_ = first.fromordinal(whole[0]), np.nan_to_num(full)
        d = weather.Daily(first, {"rain": p_})
        c = weather.read_columns(path, order)
        if "tmin" in c and "tmax" in c:
            for k in ("tmin", "tmax", "srad", "rh", "wind"):
                x = np.array([c.get(k, {}).get(int(o), np.nan) for o in d.ord])
                ok = np.isfinite(x)
                if ok.mean() < 0.95:
                    if k in ("tmin", "tmax"):
                        raise QgsProcessingException("More than 5% of the days have no temperature. Use a file without gaps, or a plain rainfall file.")
                    continue
                d.v[k] = np.interp(d.ord, d.ord[ok], x[ok])
            weather.order_temps(d.v)
            e = weather.eto(d, lat, self.parameterAsDouble(p, "ELEV", context))
            feedback.pushInfo("Evapotranspiration is worked out from the temperature%s in the file." % (" and the other weather" if "srad" in d.v else ""))
        else:
            k = self.parameterAsDouble(p, "ETYEAR", context) / sum(balance.ET0)
            days_in = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
            e = (np.array(balance.ET0) * k / days_in)[d.month - 1]
            notes.append(("The file has no temperature, so evapotranspiration is the same every year: %.0f mm." % (e.sum() / len(ys)), ""))
        return first, p_, e, ys

    def work(self, p, context, feedback):
        N = lambda k: self.parameterAsDouble(p, k, context)                              # noqa: E731
        curve, s, notes = storage.read_curve(self.parameterAsFile(p, "CURVE", context)), self.site(p, context), []
        if not s and not self.given(p, "HA"):
            raise QgsProcessingException("Give the site file, or type the land that drains to the pond. Type 0 if only rain falls into it.")
        land = N("HA") if self.given(p, "HA") else 100 * float(s["area_km2"])
        cn = N("CN") if self.given(p, "CN") else float(s.get("curve_number") or 75)
        first, r, e, ys = self.climate(p, context, feedback, float(s["lat"]) if s else N("LAT"), notes)
        h, A, V, soil, full = curve
        net = max(land - float(np.interp(full, h, A)) / 1e4, 0) if land else 0
        k, path = N("K"), self.parameterAsFile(p, "FLOWS", context)
        if path and net:
            flows, left = balance.read_flows(path, self.parameterAsString(p, "FSITE", context).strip())
            k, _, off = balance.fit_k(r, e, cn, N("SOIL"), first, flows, net / 100)
            feedback.pushInfo("Measured flows used: %d. Springs that last %g days fit them best." % (len(flows), k))
            if off > 2:
                notes.append(("The model does not match your measured flows well: it is typically off by a factor of %.1f. Use the results with great care." % off, "bad"))
        elif net:
            notes.append(("No measured flows were given, so the water that comes in during the dry season is a guess.", ""))
        quick, slow = balance.hills(r, e, cn, N("SOIL"), k)
        inflow = (quick + slow[:, 0]) * net * 10
        c, when = self.parameterAsEnum(p, "CROP", context), self.parameterAsEnum(p, "WHEN", context)
        levels = np.unique(np.round(np.r_[full, [x for x in np.linspace(h[-1] / 6, h[-1], 6) if abs(x - full) > h[-1] / 15]], 6))
        caps = np.interp(levels, h, V)
        levels, caps = levels[caps > 0], caps[caps > 0]
        pick = int(np.argmin(np.abs(levels - full)))
        areas = np.r_[0, np.geomspace(0.01, max(0.05, caps[-1] / 400 + inflow[np.isin([(first + dt.timedelta(int(i))).month for i in range(len(r))], (1, 2, 3))].mean() / 20), 36)]
        args = (r, e, ys, first, curve)
        more = (N("OTHER"), N("EFF") / 100, c, when, 200.0, 50.0, feedback.isCanceled)
        res = storage.last(*args, caps, areas, inflow, N("SEEP"), *more, lambda f: feedback.setProgress(0.5 * f))
        if res is None:
            return {}
        vol, ratio, got, _ = res
        if not got:
            raise QgsProcessingException("The weather file is too short for this crop and planting date.")
        days = [first + dt.timedelta(i) for i in range(len(r))]
        md = np.array([x.month * 100 + x.day for x in days])
        doy = np.array([min(x.timetuple().tm_yday, 365) for x in days])
        dec = np.flatnonzero(md == 1201)

        def dry_date(v, cap):
            """Date by which it is empty in a dry year (the earliest 1 year in 5)."""
            d = []
            for i in dec:
                w = np.flatnonzero(v[i:i + 212] <= 0.02 * cap)
                if i + 212 <= len(v):
                    d.append(w[0] if len(w) else 999)
            if not d:
                return "–"
            x = np.sort(d)[max(0, int(math.ceil(0.2 * len(d))) - 1)]
            x = dt.date(2001, 12, 1) + dt.timedelta(int(x)) if x < 999 else None
            return "%d %s" % (x.day, balance.MONTHS[x.month - 1]) if x else "holds water<br>all season"

        by = lambda v, q: np.array([np.percentile(v[doy == j], q) for j in range(1, 366)])                # noqa: E731
        area = [balance.low(storage.best_area(ratio[:, i], areas)) for i in range(len(caps))]
        R = {"area": area, "full": [float((vol[dec, i, 0] > 0.95 * caps[i]).mean()) for i in range(len(caps))], "dry": [dry_date(vol[:, i, 0], caps[i]) for i in range(len(caps))],
             "mid0": by(vol[:, pick, 0], 50), "low0": by(vol[:, pick, 0], 20), "mid1": None, "stream": None, "soil": float(np.median(ratio[:, pick, 0]))}
        if R["soil"] >= balance.ENOUGH:
            notes.append(("In most years this crop needs no watering on this planting date: rain and soil moisture are enough. The crop area below is then not a real limit. Choose a later date.", "bad"))
        if area[pick] >= 0.005:
            x = storage.last(*args, [caps[pick]], [area[pick]], inflow, N("SEEP"), *more)
            if x is None:
                return {}
            R["mid1"] = by(x[0][:, 0, 0], 50)
        season = np.isin([x.month for x in days], (12, 1, 2, 3, 4))
        before = np.r_[caps[pick], vol[:-1, pick, 0]]
        a = np.interp(before, V, A)
        wet = before > 0
        R["fate"] = [float(x[season].sum() / len(ys)) for x in (inflow + r / 1000 * a, storage.WATER * e / 1000 * a * wet, N("SEEP") / 1000 * a * wet, np.minimum(before, N("OTHER")))]
        if net:                                             # the same stream without a pond
            x = storage.last(*args, [1e-3 * V[1]], areas, inflow, N("SEEP"), *more)
            if x is None:
                return {}
            R["stream"] = balance.low(storage.best_area(x[1][:, 0], areas))
        seeps, sa, sd = sorted({0.5, 2.0, 4.0, 8.0, 15.0, N("SEEP")}), [], []
        for i, x in enumerate(seeps):
            q = storage.last(*args, [caps[pick]], areas, inflow, x, *more)
            if q is None:
                return {}
            sa.append(balance.low(storage.best_area(q[1][:, 0], areas)))
            sd.append(dry_date(q[0][:, 0, 0], caps[pick]))
            feedback.setProgress(50 + 50.0 * (i + 1) / len(seeps))
        R["seep"] = (seeps, sa, sd)
        if R["full"][pick] < 0.8:
            notes.append(("It is full on 1 December in only %.0f%% of years. %s" % (100 * R["full"][pick], "It loses water faster than it comes in." if caps[pick] < inflow.sum() / len(ys) else "The land that drains to it is too small to fill it." if land else "Rain alone does not fill it."), ""))
        Vr = {"name": s.get("name") or "Pond", "crop": c, "when": when, "pick": pick, "caps": caps, "h": levels, "soil": np.interp(levels, h, soil), "y0": ys[0], "y1": ys[-1], "seep": N("SEEP"), "eff": N("EFF") / 100, "other": N("OTHER"),
              "source": "%.1f ha of land drains to it." % land if land else "Only rain falls into it."}
        path = self.parameterAsFileOutput(p, "DAILY", context)
        with open(path, "w", encoding="utf-8") as f:
            f.write("date,volume_m3,depth_m,area_m2,inflow_m3\n")
            dd, aa = np.interp(vol[:, pick, 0], V, h), np.interp(vol[:, pick, 0], V, A)
            f.writelines("%s,%.1f,%.2f,%.0f,%.1f\n" % q for q in zip([x.isoformat() for x in days], vol[:, pick, 0], dd, aa, inflow))
        self.tell(notes, feedback)
        feedback.pushInfo("%.0f m³ when full. %s planted %s: %.2f ha in 4 years of 5. With no crop, in a dry year: %s." % (caps[pick], balance.CROPS[c][0].split(",")[0], balance.date_name(when), area[pick], R["dry"][pick].replace("<br>", " ")))
        return {"REPORT": self.save(p, context, report.lasting(Vr, R, notes)), "DAILY": path, "CROP_HA": area[pick], "FULL_PCT": 100 * R["full"][pick]}
