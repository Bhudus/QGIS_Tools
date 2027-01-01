# -*- coding: utf-8 -*-
import json

import numpy as np
from qgis.core import (
    QgsDistanceArea, QgsProcessing, QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingParameterEnum, QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFile, QgsProcessingParameterFileDestination, QgsProcessingParameterNumber, QgsProcessingParameterString, QgsUnitTypes)

from ..core import balance, rain, report, weather

CSV = "CSV files (*.csv *.txt)"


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

    def processAlgorithm(self, p, context, feedback):
        try:
            return self.work(p, context, feedback)
        except (balance.WaterError, rain.RainError, weather.WeatherError) as e:
            raise QgsProcessingException(str(e))


class SwampBalance(Alg):
    NAME, TITLE = "swamp_balance", "Swamp water balance"
    HELP = ("Shows in which months a swamp has enough water, when each crop can be planted, and how much land a dry-season crop could cover.\n\n"
            "<b>Weather:</b> best is weather_daily.csv from tool 4 of the Rainfall and Design Storms plugin, or from the Climate Projections plugin to see the "
            "future. A plain daily rainfall file also works; evaporation is then the same every year. At least 5 full years are needed, and 20 or more are better.\n\n"
            "<b>Site file:</b> from the Valley Catchment and Design Flow plugin. It gives the catchment area and, after its tool 3, the curve number. Or type them.\n\n"
            "<b>Hill water that reaches the plots:</b> water from the valley sides and from the stream that canals can lead to the plots. With no canal from the stream, "
            "use 10 to 25%.\n\n<b>Measured flows:</b> flows of the stream in the dry season are the best check on this tool. Give the records file of the Field Record phone "
            "page, or a CSV with date and flow_ls (litres a second). The tool then sets the life of the springs to match. Measure where the stream enters the swamp.\n\n"
            "The starting values are assumptions. The report shows how the answer changes with the least certain ones.")

    def initAlgorithm(self, config=None):
        F = QgsProcessingParameterFile
        self.addParameter(F("WEATHER", "Daily weather or rainfall", fileFilter=CSV))
        self.pick("ORDER", "Dates in the file", rain.ORDERS, 0)
        self.addParameter(F("SITE", "Site file from the Valley Catchment plugin", optional=True, fileFilter="Site files (*.json)"))
        self.num("KM2", "Or type the catchment area (km²)", None, 0.01, 1000, True)
        self.addParameter(QgsProcessingParameterFeatureSource("AREA", "Swamp (boundary)", [QgsProcessing.TypeVectorPolygon], optional=True))
        self.num("HA", "Or type the swamp area (ha)", None, 0.05, 10000, True)
        self.pick("CROP", "Dry-season crop to look at", [c[0] for c in balance.CROPS], 0)
        self.pick("WHEN", "Planted or transplanted on", [balance.date_name(i) for i in range(len(balance.DATES))], 23)
        self.num("SHARE", "Hill water that reaches the plots (%)", 50, 0, 100)
        self.num("SEEP", "Seepage where water stands (mm a day)", 4, 0, 50)
        self.num("POND", "Water the bunds can hold (cm)", 10, 0, 50)
        self.num("FILL", "Water to fill the swamp soil from dry to full (mm)", 200, 30, 600)
        self.num("CN", "Curve number of the hills (empty: from the site file, or 75)", None, 30, 98, True)
        self.num("SOIL", "Water the hill soil holds for plants (mm)", 150, 20, 500)
        self.num("K", "Life of the springs: days to fall to a third", 60, 5, 400)
        self.addParameter(F("FLOWS", "Measured flows (optional)", optional=True, fileFilter=CSV))
        self.addParameter(QgsProcessingParameterString("FSITE", "Name of the site in that file, if it has several", "", optional=True))
        self.num("ETYEAR", "For a rainfall file: reference evaporation (mm a year)", sum(balance.ET0), 500, 3000)
        self.num("ELEV", "For a weather file: elevation (m)", 100, -100, 5000)
        self.num("LAT", "For a weather file without a site file: latitude (degrees)", 8.5, -60, 60)
        for k, t, f in (("REPORT", "Report", "HTML files (*.html)"), ("MONTHS", "Months", "CSV files (*.csv)"), ("PLANTING", "Planting dates", "CSV files (*.csv)")):
            self.addParameter(QgsProcessingParameterFileDestination(k, t, f))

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

    def swamp_ha(self, p, context):
        if self.given(p, "HA"):
            return self.parameterAsDouble(p, "HA", context)
        src = self.parameterAsSource(p, "AREA", context)
        if src is None:
            raise QgsProcessingException("Give the swamp boundary, or type its area.")
        m = QgsDistanceArea()
        m.setSourceCrs(src.sourceCrs(), context.transformContext())
        m.setEllipsoid("WGS84")
        a = sum(m.measureArea(f.geometry()) for f in src.getFeatures() if not f.geometry().isNull())
        a = m.convertAreaMeasurement(a, QgsUnitTypes.AreaHectares)
        if a <= 0:
            raise QgsProcessingException("The swamp layer has no area.")
        return a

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
        s, notes = self.site(p, context), []
        if not s and not self.given(p, "KM2"):
            raise QgsProcessingException("Give the site file, or type the catchment area.")
        km2 = N("KM2") if self.given(p, "KM2") else float(s["area_km2"])
        ha = self.swamp_ha(p, context)
        if ha >= 100 * km2:
            raise QgsProcessingException("The swamp (%.1f ha) is not smaller than its catchment (%.1f ha). Check the two areas." % (ha, 100 * km2))
        if ha > 40 * km2:
            notes.append(("The swamp is over 40% of its catchment, which is unusual for an inland valley. Check that the catchment outlet is at the bottom end of the swamp.", "bad"))
        cn = N("CN") if self.given(p, "CN") else float(s.get("curve_number") or 75)
        first, r, e, ys = self.climate(p, context, feedback, float(s["lat"]) if s else N("LAT"), notes)
        V = {"ha": ha, "km2": km2, "cn": cn, "soil": N("SOIL"), "k": N("K"), "share": N("SHARE") / 100, "seep": N("SEEP"), "fill": N("FILL"), "pond": 10 * N("POND"),
             "crop": self.parameterAsEnum(p, "CROP", context), "when": self.parameterAsEnum(p, "WHEN", context)}
        fit, path = None, self.parameterAsFile(p, "FLOWS", context)
        if path:
            flows, left = balance.read_flows(path, self.parameterAsString(p, "FSITE", context).strip())
            k, model, off = balance.fit_k(r, e, cn, V["soil"], first, flows, km2 - ha / 100)
            fit = {"k": k, "flows": flows, "model": model, "off": off, "used": True}
            V["k"] = k
            feedback.pushInfo("Measured flows used: %d. Springs that last %g days fit them best." % (len(flows), k))
            if left:
                notes.append(("Measured flows left out because it had just rained: %d." % left, ""))
            if off > 2:
                notes.append(("The model does not match your measured flows well: it is typically off by a factor of %.1f. Use the results with great care." % off, "bad"))
            elif len(flows) < 4:
                notes.append(("Measured flows used: only %d. Measure every few weeks through one dry season." % len(flows), ""))
        else:
            notes.append(("No measured flows were given, so the dry-season flow is a guess. See “How sure is this?”.", ""))
        R = balance.study(r, e, first, km2, ha, cn, V["soil"], V["k"], V["share"], V["seep"], V["fill"], V["pond"], V["crop"], V["when"], feedback.isCanceled, feedback.setProgress)
        if R is None:
            return {}
        rep, mo, pl = (self.parameterAsFileOutput(p, k, context) for k in ("REPORT", "MONTHS", "PLANTING"))
        with open(rep, "w", encoding="utf-8") as f:
            f.write(report.report(s.get("name") or "Swamp", V, R, ys[0], ys[-1], fit, notes))
        report.write_months(mo, R)
        report.write_planting(pl, R, V)
        for t, k in notes:
            (feedback.pushWarning if k == "bad" else feedback.pushInfo)(t)
        a = R["area"][V["when"]][0]
        feedback.pushInfo("%s planted %s: %.1f of %.1f ha has enough water in 4 years of 5." % (balance.CROPS[V["crop"]][0].split(",")[0], balance.date_name(V["when"]), a, ha))
        return {"REPORT": rep, "MONTHS": mo, "PLANTING": pl, "AREA_HA": a, "SPRING_DAYS": V["k"]}
