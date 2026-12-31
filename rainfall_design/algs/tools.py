# -*- coding: utf-8 -*-
import csv
import datetime as dt
import os

from qgis.core import (
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProcessingAlgorithm, QgsProcessingException,
    QgsProcessingParameterEnum, QgsProcessingParameterFile, QgsProcessingParameterFileDestination, QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber, QgsProcessingParameterPoint, QgsProcessingParameterString)

from ..core import climateserv, crop, power, rain, report, weather

PLACES = [("The point below", None), ("Bo", (-11.74, 7.96)), ("Bonthe", (-12.50, 7.53)), ("Freetown", (-13.23, 8.48)),
          ("Kabala, Koinadugu", (-11.55, 9.59)), ("Kailahun", (-10.57, 8.28)), ("Kamakwie, Karene", (-12.24, 9.50)),
          ("Kambia", (-12.92, 9.12)), ("Kenema", (-11.19, 7.88)), ("Koidu, Kono", (-10.97, 8.64)),
          ("Lungi", (-13.20, 8.62)), ("Magburaka, Tonkolili", (-11.95, 8.72)), ("Makeni, Bombali", (-12.04, 8.89)),
          ("Moyamba", (-12.43, 8.16)), ("Njala", (-12.08, 8.11)), ("Port Loko", (-12.79, 8.77)),
          ("Pujehun", (-11.72, 7.35)), ("Rokupr", (-12.95, 9.02))]
CSV = "CSV files (*.csv *.txt)"
KINDS = ["AquaCrop", "DSSAT"]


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

    def num(self, name, text, default, lo, hi, whole=False):
        T = QgsProcessingParameterNumber
        self.addParameter(T(name, text, T.Integer if whole else T.Double, default, False, lo, hi))

    def out(self, name, text, kind):
        self.addParameter(QgsProcessingParameterFileDestination(name, text, kind))

    def processAlgorithm(self, p, context, feedback):
        try:
            return self.work(p, context, feedback)
        except (rain.RainError, climateserv.net.NetError, weather.WeatherError) as e:
            raise QgsProcessingException(str(e))

    def place_inputs(self):
        self.addParameter(QgsProcessingParameterEnum("PLACE", "Place", [x[0] for x in PLACES], defaultValue=0))
        self.addParameter(QgsProcessingParameterPoint("POINT", "Point", optional=True))

    def place(self, p, context):
        name, xy = PLACES[self.parameterAsEnum(p, "PLACE", context)]
        if xy is None:
            if p.get("POINT") in (None, ""):
                raise QgsProcessingException("Choose a place from the list, or pick a point.")
            q = self.parameterAsPoint(p, "POINT", context, QgsCoordinateReferenceSystem("EPSG:4326"))
            xy, name = (q.x(), q.y()), "%.4f, %.4f" % (q.y(), q.x())
        return name, xy

    def read(self, p, name, order, context, feedback):
        r = rain.read_csv(self.parameterAsFile(p, name, context), self.parameterAsEnum(p, order, context))
        feedback.pushInfo("%s: %s to %s, %d days with an amount." % (
            os.path.basename(self.parameterAsFile(p, name, context)), r.start, r.end, int((r.mm >= 0).sum())))
        if r.skipped:
            feedback.pushWarning("%d rows could not be read and were left out." % r.skipped)
        return r


def save(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class GetRainfall(Alg):
    NAME, TITLE = "get_rainfall", "1. Get daily rainfall from satellite"
    HELP = ("Downloads daily rainfall (CHIRPS version 2, about 5 × 5 km) for a town or a point, and saves it as a CSV file "
            "with the columns date and rain_mm.\n\nChoose a town, or keep <i>The point below</i> and click the … button beside "
            "Point to pick a place on the map. It works anywhere between 50°S and 50°N.\n\nThe service prepares the data first, "
            "so 45 years can take several minutes. Keep the file: production of CHIRPS version 2 ends with December 2026.\n\n"
            "Needs an internet connection.")

    def initAlgorithm(self, config=None):
        last = min(dt.date.today().year - 1, 2026)
        self.place_inputs()
        self.num("FROM", "First year", 1981, 1981, 2026, True)
        self.num("TO", "Last year", last, 1981, 2026, True)
        self.out("OUTPUT", "Daily rainfall", CSV)

    def work(self, p, context, feedback):
        name, xy = self.place(p, context)
        if not (-180 <= xy[0] <= 180 and -50 <= xy[1] <= 50):
            raise QgsProcessingException("The point is outside the area CHIRPS covers (50°S to 50°N).")
        a, b = self.parameterAsInt(p, "FROM", context), self.parameterAsInt(p, "TO", context)
        if b < a:
            raise QgsProcessingException("The last year is before the first year.")
        feedback.pushInfo("Rainfall for %s (longitude %.4f, latitude %.4f)." % (name, xy[0], xy[1]))
        r = climateserv.fetch(xy[0], xy[1], a, b, feedback.pushInfo, feedback.setProgress, feedback.isCanceled)
        if r is None:
            return {}
        out = self.parameterAsFileOutput(p, "OUTPUT", context)
        rain.write_csv(r, out)
        feedback.pushInfo("Saved %s to %s." % (r.start, r.end))
        if r.end < dt.date(b, 12, 31):
            feedback.pushWarning("The service has no rainfall after %s." % r.end)
        ys = r.full_years()
        if ys:
            feedback.pushInfo("Average year: %.0f mm (%d full years)." % (rain.summary(r, ys)["annual_mean"], len(ys)))
        return {"OUTPUT": out}


class CompareGauge(Alg):
    NAME, TITLE = "compare_gauge", "2. Check and correct with a rain gauge"
    HELP = ("Compares satellite rainfall with a rain gauge over the days they share, and saves a corrected satellite record: "
            "each day times a factor for its month.\n\nThe gauge file is a CSV with a header row and either a date column or "
            "year, month and day columns, and a column of rain in mm. Leave missing days blank; −99 and similar also count as "
            "missing.\n\nThe report also compares the heaviest days, and suggests a safety margin for design storms.")

    def initAlgorithm(self, config=None):
        F = QgsProcessingParameterFile
        self.addParameter(F("SATELLITE", "Satellite rainfall (from tool 1)", extension="csv"))
        self.addParameter(F("GAUGE", "Rain gauge file", fileFilter=CSV))
        self.addParameter(QgsProcessingParameterEnum("ORDER", "Dates in the gauge file", rain.ORDERS, defaultValue=1))
        self.addParameter(QgsProcessingParameterString("NAME", "Name of the gauge", "", optional=True))
        self.out("OUTPUT", "Corrected daily rainfall", CSV)
        self.out("REPORT", "Report", "HTML files (*.html)")

    def work(self, p, context, feedback):
        s = rain.read_csv(self.parameterAsFile(p, "SATELLITE", context), 0)
        g = self.read(p, "GAUGE", "ORDER", context, feedback)
        c = rain.compare(s, g)
        out, rep = (self.parameterAsFileOutput(p, k, context) for k in ("OUTPUT", "REPORT"))
        rain.write_csv(s.scaled(c["factor"]), out)
        save(rep, report.compare_report(self.parameterAsString(p, "NAME", context), c))
        feedback.pushInfo("Satellite total is %+.0f%% against the gauge over %d shared days."
                          % (100 * (1 / c["overall"] - 1), c["days"]))
        return {"OUTPUT": out, "REPORT": rep, "OVERALL_FACTOR": c["overall"]}


class RainfallReport(Alg):
    NAME, TITLE = "rainfall_report", "3. Rainfall report and design storms"
    HELP = ("Makes a report from a daily rainfall file: monthly and yearly averages, dry and wet years, the start and end of the "
            "rains, dry spells, and design storms of 1, 2, 3 and 5 days for once in 2 to 100 years.\n\nUse the satellite file "
            "from tool 1, the corrected file from tool 2, or a rain gauge file of your own. Design storms need at least 10 full "
            "years.\n\n<b>Safety margin</b> is added to the design storms. Satellite rainfall usually underestimates the "
            "heaviest days. The default of 20% is a planning assumption: replace it with the margin tool 2 suggests, or 0 for a "
            "good gauge record.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("INPUT", "Daily rainfall", fileFilter=CSV))
        self.addParameter(QgsProcessingParameterEnum("ORDER", "Dates in the file", rain.ORDERS, defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum("SOURCE", "Where it comes from", report.SOURCES, defaultValue=0))
        self.addParameter(QgsProcessingParameterString("NAME", "Place", "", optional=True))
        self.num("MARGIN", "Safety margin on design storms (%)", 20, 0, 200)
        self.addParameter(QgsProcessingParameterEnum("FIT", "Curve for design storms", list(rain.FITS), defaultValue=0))
        self.num("WET", "Rain day: at least (mm)", 1, 0.1, 10)
        self.num("START_MM", "Start of the rains: rain in 3 days (mm)", 20, 5, 100)
        self.num("SPELL", "Start of the rains: longest dry spell in the next 30 days (days)", 10, 3, 30, True)
        self.out("REPORT", "Report", "HTML files (*.html)")
        self.out("STORMS", "Design storms", CSV)
        self.out("MONTHS", "Monthly rainfall by year", CSV)

    def work(self, p, context, feedback):
        r = self.read(p, "INPUT", "ORDER", context, feedback)
        ys = r.full_years()
        if not ys:
            raise QgsProcessingException("No year has at least 95% of its days, so there is nothing to average.")
        gaps = [y for y in range(r.year[0], r.year[-1] + 1) if y not in ys]
        if gaps:
            feedback.pushWarning("Left out, with more than 5%% of days missing: %s." % ", ".join(map(str, gaps)))
        wet, sm = (self.parameterAsDouble(p, k, context) for k in ("WET", "START_MM"))
        spell = self.parameterAsInt(p, "SPELL", context)
        margin = self.parameterAsDouble(p, "MARGIN", context) / 100.0
        fit = list(rain.FITS)[self.parameterAsEnum(p, "FIT", context)]
        s, seas = rain.summary(r, ys, wet), rain.season(r, ys, wet, sm, spell)
        feedback.setProgress(40)
        st = rain.storms(r, ys, fit, margin) if len(ys) >= 10 else None
        rep, sto, mon = (self.parameterAsFileOutput(p, k, context) for k in ("REPORT", "STORMS", "MONTHS"))
        save(rep, report.rainfall_report(self.parameterAsString(p, "NAME", context), r, ys, s, seas, st, fit, margin, wet,
                                         self.parameterAsEnum(p, "SOURCE", context), sm, spell))
        report.write_months(mon, ys, s)
        res = {"REPORT": rep, "MONTHS": mon, "ANNUAL_MEAN": s["annual_mean"]}
        feedback.pushInfo("Average year: %.0f mm." % s["annual_mean"])
        if st is None:
            feedback.pushWarning("No design storms: they need at least 10 full years and this record has %d." % len(ys))
        else:
            report.write_storms(sto, st, margin)
            res["STORMS"] = sto
            feedback.pushInfo("1-day storm once in 10 years: %.0f mm, with the margin." % st[0]["design"][2])
        return res


class CropWeather(Alg):
    NAME, TITLE = "crop_weather", "4. Write AquaCrop and DSSAT files"
    HELP = ("Writes past weather files for AquaCrop and DSSAT from a daily rainfall file. The files match those of the Climate Projections for Crop "
            "Models plugin, so past and future runs can be compared.\n\nCrop models also need temperature, solar radiation, humidity and wind. The tool "
            "gets them from NASA POWER for the place you choose, from 1981, which needs an internet connection. Or give your own weather file, with "
            "the columns date, tmin and tmax (°C), and srad (MJ/m² a day), rh (%) and wind (m/s at 10 m) if you have them.\n\nIf the rainfall file has "
            "such columns too, they are used first.\n\n<b>Choose the place the rain belongs to.</b> The rainfall file does not say where it is from.\n\n"
            "<b>Years:</b> 0 uses all the full years of the rainfall file. Missing rain is filled from NASA, scaled to your record, and the report says on "
            "how many days.\n\n<b>DSSAT site code</b> is two letters or digits that begin the name of the DSSAT file.")

    def initAlgorithm(self, config=None):
        F = QgsProcessingParameterFile
        self.addParameter(F("INPUT", "Daily rainfall (from tool 1 or 2, or a gauge)", fileFilter=CSV))
        self.addParameter(QgsProcessingParameterEnum("ORDER", "Dates in the files", rain.ORDERS, defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum("SOURCE", "Where the rain comes from", report.SOURCES, defaultValue=0))
        self.place_inputs()
        self.addParameter(QgsProcessingParameterString("NAME", "Name of the place (optional)", "", optional=True))
        self.num("FROM", "First year (0 = all)", 0, 0, 2100, True)
        self.num("TO", "Last year (0 = all)", 0, 0, 2100, True)
        self.num("ELEV", "Elevation of the site (m)", 100, -100, 5000)
        self.addParameter(F("WEATHER", "Your own weather file, instead of NASA POWER (optional)", optional=True, fileFilter=CSV))
        self.addParameter(QgsProcessingParameterEnum("KINDS", "Files for", KINDS, True, [0, 1]))
        self.addParameter(QgsProcessingParameterString("CODE", "DSSAT site code (2 characters)", "", optional=True))
        self.addParameter(QgsProcessingParameterFolderDestination("OUT", "Folder for the weather files"))

    def work(self, p, context, feedback):
        place, (lon, lat) = self.place(p, context)
        if not (-180 <= lon <= 180 and -66 <= lat <= 66):
            raise QgsProcessingException("The point is outside the area this tool covers (66°S to 66°N).")
        typed = self.parameterAsString(p, "NAME", context).strip()
        code = self.parameterAsString(p, "CODE", context).strip().upper()
        if not code:
            code = "SL" if not typed and place[:1] in "-0123456789" else (crop.safe(typed or place).upper() + "X")[:2]
        place = typed or place
        if len(code) != 2 or not (code.isascii() and code.isalnum()):
            raise QgsProcessingException("The DSSAT site code must be two letters or digits, such as BO.")
        kinds = [KINDS[k] for k in self.parameterAsEnums(p, "KINDS", context)]
        if not kinds:
            raise QgsProcessingException("Choose AquaCrop, DSSAT or both.")
        elev, order = self.parameterAsDouble(p, "ELEV", context), self.parameterAsEnum(p, "ORDER", context)
        r = self.read(p, "INPUT", "ORDER", context, feedback)
        path = self.parameterAsFile(p, "WEATHER", context)
        ys = [y for y in r.full_years() if path or y >= power.FIRST]
        if not ys:
            raise QgsProcessingException("The rainfall file has no year%s with at least 95% of its days." % ("" if path else " from 1981 on"))
        a, b = self.parameterAsInt(p, "FROM", context) or ys[0], self.parameterAsInt(p, "TO", context) or ys[-1]
        if b < a:
            raise QgsProcessingException("The last year is before the first year.")
        if a < r.year[0] or b > r.year[-1]:
            raise QgsProcessingException("The rainfall file covers %d to %d. Choose years within it." % (r.year[0], r.year[-1]))
        if not path and a < power.FIRST:
            raise QgsProcessingException("NASA POWER starts in 1981. Choose a later first year, or give your own weather file.")
        if a < 1950 or b > 2100 or b - a > 98:
            raise QgsProcessingException("Choose at most 99 years, between 1950 and 2100.")
        gaps = [y for y in range(a, b + 1) if y not in ys]
        if gaps:
            feedback.pushWarning("More than 5% of the rain is missing in: " + ", ".join(map(str, gaps)) + ". Those years are filled and are less certain.")
        if path:
            base = weather.read_columns(path, order)
            if "tmin" not in base or "tmax" not in base:
                raise QgsProcessingException("The weather file needs the columns date, tmin and tmax.")
        else:
            feedback.pushInfo("Weather for %s (longitude %.4f, latitude %.4f)." % (place, lon, lat))
            base = power.fetch(lon, lat, a, b, feedback.pushInfo, lambda x: feedback.setProgress(0.8 * x), feedback.isCanceled)
            if base is None:
                return {}
        d, notes = weather.join(r, a, b, weather.read_columns(self.parameterAsFile(p, "INPUT", context), order), base, lat)
        if gaps:
            notes.insert(0, "More than 5% of the rain was missing in: " + ", ".join(map(str, gaps)) + ".")
        et = weather.eto(d, lat, elev)
        n = report.numbers(d, et)
        out = self.parameterAsString(p, "OUT", context)
        os.makedirs(out, exist_ok=True)
        files = [("weather_daily.csv", "every day, with all the columns")]
        weather.write_csv(d, os.path.join(out, "weather_daily.csv"))
        for k in kinds:
            sub = os.path.join(out, k)
            os.makedirs(sub, exist_ok=True)
            crop.write_readme(sub, k)
            if k == "AquaCrop":
                crop.write_co2(sub)
                files.append(("AquaCrop/%s.CLI" % crop.write_aquacrop(sub, d, et, place), "climate file for AquaCrop, with the files it names"))
            else:
                f = crop.write_dssat(sub, d, place, code, lat, lon, elev)
                files.append(("DSSAT/" + f, "weather file for DSSAT"))
                with open(os.path.join(sub, "DSSAT_files.csv"), "w", newline="", encoding="utf-8") as g:
                    csv.writer(g).writerows([["file", "climate_model", "scenario", "first_year", "last_year"], [f, "observed", "past", a, b]])
        rep, summ = os.path.join(out, "weather_report.html"), os.path.join(out, "weather_summary.csv")
        files.append(("weather_summary.csv", "averages, with the same columns as climate_summary.csv"))
        save(rep, report.weather_report(place, lon, lat, elev, d, n, self.parameterAsEnum(p, "SOURCE", context), not path, notes, files))
        report.write_summary(summ, n)
        for t in notes:
            feedback.pushInfo(t)
        feedback.pushInfo("%d to %d: %.0f mm of rain and %.0f mm of ETo a year. Report: %s" % (a, b, n["rain"], n["eto"], rep))
        return {"OUT": out, "REPORT": rep, "SUMMARY": summ}
