# -*- coding: utf-8 -*-
import csv
import json
import os

import numpy as np
from qgis.core import (
    QgsCoordinateReferenceSystem, QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingParameterEnum,
    QgsProcessingParameterFile, QgsProcessingParameterFolderDestination, QgsProcessingParameterNumber,
    QgsProcessingParameterPoint, QgsProcessingParameterString)

from ..core import crop, nex, rain, report, weather
from ..core.net import NetError

PLACES = [("The point below", None), ("Bo", (-11.74, 7.96)), ("Bonthe", (-12.50, 7.53)), ("Freetown", (-13.23, 8.48)),
          ("Kabala, Koinadugu", (-11.55, 9.59)), ("Kailahun", (-10.57, 8.28)), ("Kamakwie, Karene", (-12.24, 9.50)),
          ("Kambia", (-12.92, 9.12)), ("Kenema", (-11.19, 7.88)), ("Koidu, Kono", (-10.97, 8.64)),
          ("Lungi", (-13.20, 8.62)), ("Magburaka, Tonkolili", (-11.95, 8.72)), ("Makeni, Bombali", (-12.04, 8.89)),
          ("Moyamba", (-12.43, 8.16)), ("Njala", (-12.08, 8.11)), ("Port Loko", (-12.79, 8.77)),
          ("Pujehun", (-11.72, 7.35)), ("Rokupr", (-12.95, 9.02))]
WGS = "EPSG:4326"
KINDS = ["AquaCrop", "DSSAT"]
SITE = "climate_site.json"
NAMES = {"srad": "solar radiation", "rh": "humidity", "wind": "wind", "tmin": "minimum temperature", "tmax": "maximum temperature", "rain": "rain"}
INSTEAD = {"srad": "estimated from the temperature range", "rh": "estimated from the minimum temperature", "wind": "taken as 2 m/s"}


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

    def processAlgorithm(self, p, context, feedback):
        try:
            return self.work(p, context, feedback)
        except (weather.ClimateError, rain.RainError, NetError) as e:
            raise QgsProcessingException(str(e))

    def folder(self, p, name, context):
        f = self.parameterAsString(p, name, context)
        os.makedirs(f, exist_ok=True)
        return f


def file_name(model, scenario, a, b):
    return "%s_%s_%d-%d.csv" % (model, scenario, a, b)


class GetClimate(Alg):
    NAME, TITLE = "get_climate", "1. Get daily climate projections"
    HELP = ("Downloads daily rain, temperature, solar radiation, humidity and wind for a town or a point, from NASA's NEX-GDDP-CMIP6 "
            "projections (about 25 × 25 km).\n\nEach climate model comes with its past, to compare with the future. <b>Use at least five "
            "climate models:</b> they disagree about rain in West Africa.\n\n<b>This is slow.</b> The server gives one year of one variable at a "
            "time, so the starting choices need about 3,600 small requests. Leave it running. If it stops, or you cancel it, run it again "
            "with the same folder and it carries on where it left off. To try it out, choose one climate model and one scenario.\n\n"
            "Scenarios: SSP1-2.6 is low emissions, SSP2-4.5 middle, SSP3-7.0 high and SSP5-8.5 very high.\n\nNeeds an internet connection.")

    def initAlgorithm(self, config=None):
        E, N = QgsProcessingParameterEnum, nex.MODELS
        self.addParameter(E("PLACE", "Place", [x[0] for x in PLACES], defaultValue=0))
        self.addParameter(QgsProcessingParameterPoint("POINT", "Point", optional=True))
        self.addParameter(E("SCENARIOS", "Scenarios", [crop.SSP[s] for s in nex.SCENARIOS], True, [0, 1, 3]))
        self.addParameter(E("MODELS", "Climate models", N, True, [N.index(m) for m in nex.FIRST]))
        self.num("PAST_FROM", "Past: first year", 1985, 1950, 2014, True)
        self.num("PAST_TO", "Past: last year", 2014, 1950, 2014, True)
        self.num("FROM", "Future: first year", 2031, 2015, 2100, True)
        self.num("TO", "Future: last year", 2060, 2015, 2100, True)
        self.addParameter(QgsProcessingParameterFolderDestination("FOLDER", "Folder for the climate data"))

    def work(self, p, context, feedback):
        name, xy = PLACES[self.parameterAsEnum(p, "PLACE", context)]
        if xy is None:
            if p.get("POINT") in (None, ""):
                raise QgsProcessingException("Choose a place from the list, or pick a point.")
            q = self.parameterAsPoint(p, "POINT", context, QgsCoordinateReferenceSystem(WGS))
            xy, name = (q.x(), q.y()), "%.4f, %.4f" % (q.y(), q.x())
        if not (-180 <= xy[0] <= 180 and -60 <= xy[1] <= 90):
            raise QgsProcessingException("The point is outside the area NASA covers (60°S to 90°N).")
        i = lambda k: self.parameterAsInt(p, k, context)                                # noqa: E731
        base, fut = (i("PAST_FROM"), i("PAST_TO")), (i("FROM"), i("TO"))
        if base[1] < base[0] or fut[1] < fut[0]:
            raise QgsProcessingException("A last year is before its first year.")
        if min(base[1] - base[0], fut[1] - fut[0]) < 19:
            feedback.pushWarning("Use at least 20 years, better 30. Fewer years mostly show chance, not a change of climate.")
        sc = [nex.SCENARIOS[k] for k in self.parameterAsEnums(p, "SCENARIOS", context)]
        models = [nex.MODELS[k] for k in self.parameterAsEnums(p, "MODELS", context)]
        if not sc or not models:
            raise QgsProcessingException("Choose at least one scenario and one climate model.")
        folder = self.folder(p, "FOLDER", context)
        site = {"format": "climate-site", "version": 1, "name": name, "lon": round(xy[0], 6), "lat": round(xy[1], 6),
                "past": base, "future": fut, "runs": {}}
        old = read_site(folder, True)
        if old:
            if abs(old["lon"] - site["lon"]) > 1e-5 or abs(old["lat"] - site["lat"]) > 1e-5:
                raise QgsProcessingException("This folder already has the climate of another place: %s. Choose another folder." % old["name"])
            if tuple(old["past"]) == base and tuple(old["future"]) == fut:
                site["runs"] = old["runs"]
            else:
                raise QgsProcessingException("This folder already has other years: %d–%d and %d–%d. Choose another folder." % (
                    *old["past"], *old["future"]))
        jobs = [(m, s) for m in models for s in ["historical"] + sc]
        feedback.pushInfo("Climate for %s (longitude %.4f, latitude %.4f): %d climate models, %d runs." % (name, *xy, len(models), len(jobs)))
        failed, skip = [], set()
        save_site(folder, site)
        for n, (m, s) in enumerate(jobs):
            a, b = base if s == "historical" else fut
            f = file_name(m, s, a, b)
            key = m + " " + s
            if key in site["runs"] and os.path.exists(os.path.join(folder, f)):
                feedback.pushInfo("%s %s: already here." % (m, crop.SSP[s]))
                continue
            if m in skip:
                continue
            feedback.pushInfo("%s %s, %d–%d…" % (m, crop.SSP[s], a, b))
            try:
                d = nex.fetch(m, s, xy[0], xy[1], a, b, os.path.join(folder, "unfinished", "%s_%s_%d-%d" % (m, s, a, b)), feedback.pushInfo,
                              lambda x: feedback.setProgress(100.0 * (n + x) / len(jobs)), feedback.isCanceled)
            except nex.Stopped:
                feedback.pushInfo("Stopped. Run the tool again with the same folder to carry on.")
                return {"FOLDER": folder}
            except (weather.ClimateError, NetError) as e:
                feedback.pushWarning("%s %s was left out: %s" % (m, crop.SSP[s], str(e).split("\n")[0]))
                failed.append((m, s, isinstance(e, NetError)))
                if s == "historical":
                    skip.add(m)
                    feedback.pushWarning("Without its past, %s cannot be used." % m)
                continue
            weather.write_csv(d, os.path.join(folder, f))
            site["runs"][key] = {"model": m, "scenario": s, "file": f, "member": d.member, "cell": d.cell, "changed": d.notes}
            save_site(folder, site)
        have = {r["model"] for r in site["runs"].values() if r["scenario"] == "historical"}
        if not have:
            raise QgsProcessingException("Nothing could be downloaded. See the messages above. If the server did not answer, try again later "
                                         "with the same folder.")
        try:
            os.rmdir(os.path.join(folder, "unfinished"))
        except OSError:
            pass
        if any(x[2] for x in failed):
            feedback.pushWarning("The server did not answer for some runs. Run the tool again with the same folder to fetch only those.")
        feedback.pushInfo("Finished. Runs in the folder: %d. Climate models ready to use: %d. Go on with tool 2." % (len(site["runs"]), len(have)))
        return {"FOLDER": folder, "RUNS": len(site["runs"])}


def save_site(folder, site):
    with open(os.path.join(folder, SITE), "w", encoding="utf-8") as f:
        json.dump(site, f, indent=1)


def read_site(folder, quiet=False):
    try:
        with open(os.path.join(folder, SITE), encoding="utf-8") as f:
            s = json.load(f)
        assert s["format"] == "climate-site" and s["runs"] is not None
        return s
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        if quiet:
            return None
        raise QgsProcessingException("This folder has no climate data. Choose the folder made by tool 1.")


class WeatherFiles(Alg):
    NAME, TITLE = "weather_files", "2. Correct, and write AquaCrop and DSSAT files"
    HELP = ("Takes the folder from tool 1, corrects the climate models against a local record, calculates reference evapotranspiration (ETo), "
            "and writes weather files for AquaCrop and DSSAT with a report of what changes.\n\n<b>Local record</b> is a CSV with a header row, dates "
            "and rain in mm: a rain gauge, or the file from the Rainfall and Design Storms plugin. It needs at least 10 full years within the past "
            "years of tool 1. Columns called tmin and tmax are used too. The correction keeps the change each climate model gives.\n\n"
            "<b>DSSAT site code</b> is two letters or digits that begin the names of the DSSAT files.\n\nEach folder has a READ_ME file that says "
            "where to copy the files. CO₂ of each scenario is included.")

    def initAlgorithm(self, config=None):
        F = QgsProcessingParameterFile
        self.addParameter(F("FOLDER", "Climate data folder (from tool 1)", F.Folder))
        self.addParameter(F("LOCAL", "Local record of daily rain (recommended)", optional=True, fileFilter="CSV files (*.csv *.txt)"))
        self.addParameter(QgsProcessingParameterEnum("ORDER", "Dates in the local record", rain.ORDERS, defaultValue=0))
        self.num("ELEV", "Elevation of the site (m)", 100, -100, 5000)
        self.addParameter(QgsProcessingParameterEnum("KINDS", "Files for", KINDS, True, [0, 1]))
        self.addParameter(QgsProcessingParameterString("CODE", "DSSAT site code (2 characters)", "", optional=True))
        self.addParameter(QgsProcessingParameterFolderDestination("OUT", "Folder for the weather files"))

    def work(self, p, context, feedback):
        folder = self.parameterAsFile(p, "FOLDER", context)
        site = read_site(folder)
        lat, lon, place = site["lat"], site["lon"], site["name"]
        elev = self.parameterAsDouble(p, "ELEV", context)
        kinds = [KINDS[k] for k in self.parameterAsEnums(p, "KINDS", context)]
        if not kinds:
            raise QgsProcessingException("Choose AquaCrop, DSSAT or both.")
        code = self.parameterAsString(p, "CODE", context).strip().upper() or (crop.safe(place).upper() + "X")[:2]
        if place[:1] in "-0123456789" and not self.parameterAsString(p, "CODE", context).strip():
            code = "SL"
        if len(code) != 2 or not (code.isascii() and code.isalnum()):
            raise QgsProcessingException("The DSSAT site code must be two letters or digits, such as BO.")
        path = self.parameterAsFile(p, "LOCAL", context)
        local = weather.read_local(path, self.parameterAsEnum(p, "ORDER", context)) if path else {}
        by = {}
        for r in site["runs"].values():
            by.setdefault(r["model"], {})[r["scenario"]] = r
        models = [m for m in nex.MODELS if "historical" in by.get(m, {})]
        if not models:
            raise QgsProcessingException("There is no past run in this folder. Run tool 1 again to finish it.")
        out = self.folder(p, "OUT", context)
        if os.path.abspath(out) == os.path.abspath(folder):
            raise QgsProcessingException("Choose another folder for the weather files.")
        sub = {}
        for k in kinds:
            sub[k] = os.path.join(out, k)
            os.makedirs(sub[k], exist_ok=True)
            crop.write_readme(sub[k], k)
        runs, raw, listed, notes, fixed, span = {"historical": {}}, {"historical": {}}, [], [], [], None
        obs = None
        for n, m in enumerate(models):
            if feedback.isCanceled():
                return {}
            sc = [s for s in ["historical"] + nex.SCENARIOS if s in by[m]]
            d = [weather.read_csv(os.path.join(folder, by[m][s]["file"])) for s in sc]
            new = d
            if local:
                a, b, fixed, span = weather.correct(d[0], d[1:], local)
                new = [a] + b
                if obs is None:
                    obs = local_numbers(d[0], local, span)
            for s, x0, x in zip(sc, d, new):
                et = weather.eto(x, lat, elev)
                runs.setdefault(s, {})[m] = report.numbers(x, et)
                raw.setdefault(s, {})[m] = report.numbers(x0, weather.eto(x0, lat, elev)) if local else runs[s][m]
                if "AquaCrop" in kinds:
                    crop.write_aquacrop(sub["AquaCrop"], x, et, place, m, s)
                if "DSSAT" in kinds:
                    listed.append([crop.write_dssat(sub["DSSAT"], x, place, m, s, code, lat, lon, elev), m, "past" if s == "historical" else s,
                                   x.year[0], x.year[-1]])
                ch = by[m][s]["changed"]
                for k in ch.get("missing", []):
                    notes.append("%s %s: NASA has no %s, so it was %s." % (m, crop.SSP[s], NAMES[k], INSTEAD[k]))
                bad = ["%s on %d days" % (NAMES[k], v) for k, v in ch.items() if k in NAMES and v > 0]
                if bad:
                    notes.append("%s %s: missing or impossible values replaced: %s." % (m, crop.SSP[s], ", ".join(bad)))
            feedback.pushInfo("%s: %d weather files, past %.0f mm of rain a year." % (m, len(sc), runs["historical"][m]["rain"]))
            feedback.setProgress(95.0 * (n + 1) / len(models))
        if "AquaCrop" in kinds:
            crop.write_co2(sub["AquaCrop"], list(runs))
        if "DSSAT" in kinds:
            with open(os.path.join(sub["DSSAT"], "DSSAT_files.csv"), "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows([["file", "climate_model", "scenario", "first_year", "last_year"]] + listed)
        if not local:
            feedback.pushWarning("No local record was given, so the rain is not corrected for this place.")
        if len(models) < 5:
            feedback.pushWarning("Only %d climate models. Use five or more to see how far they disagree." % len(models))
        rep, summ = os.path.join(out, "climate_report.html"), os.path.join(out, "climate_summary.csv")
        with open(rep, "w", encoding="utf-8") as f:
            f.write(report.build(place, lon, lat, elev, tuple(site["past"]), tuple(site["future"]), runs, raw, obs, fixed, span, notes,
                                 by[models[0]]["historical"]["cell"]))
        report.write_summary(summ, runs)
        feedback.pushInfo("Report: %s" % rep)
        return {"OUT": out, "REPORT": rep, "SUMMARY": summ}


def local_numbers(d, local, span):
    """The averages of the local record itself, over its full years."""
    i = (d.year >= span[0]) & (d.year <= span[1])
    x = np.array([local["rain"].get(int(o), np.nan) for o in d.ord[i]])
    r = rain.Record(d.date(int(np.flatnonzero(i)[0])), x)
    ys = [y for y in r.full_years()]
    s, q = rain.summary(r, ys), [k["start"] for k in rain.season(r, ys) if k["start"] is not None]
    t = [np.array([local[k].get(int(o), np.nan) for o in d.ord[i]]) for k in ("tmin", "tmax") if k in local]
    return {"rain": s["annual_mean"], "month": s["mean"], "wet_days": float(s["wet_days"].mean()), "max1": float(rain.annual_max(r, ys, 1).mean()),
            "start": float(np.mean(q)) if q else np.nan, "temp": float(np.nanmean((t[0] + t[1]) / 2)) if len(t) == 2 else np.nan, "eto": np.nan}
