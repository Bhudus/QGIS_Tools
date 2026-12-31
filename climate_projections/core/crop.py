# -*- coding: utf-8 -*-
"""Weather files for AquaCrop (version 7.1 or later) and DSSAT (version 4.8). No QGIS."""
import csv
import os
import re

import numpy as np

from .nex import MODELS, SCENARIOS
from .weather import dewpoint, sun, vapour, wind2

SSP = {"ssp126": "SSP1-2.6", "ssp245": "SSP2-4.5", "ssp370": "SSP3-7.0", "ssp585": "SSP5-8.5", "historical": "Past"}
HERE = os.path.dirname(__file__)
KEYS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
MARK = {"historical": "0", "ssp126": "1", "ssp245": "2", "ssp370": "3", "ssp585": "5"}


def co2():
    """{scenario: {year: ppm}}; the past is the same in every scenario to 2014."""
    with open(os.path.join(HERE, "co2.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    t = {s: {int(r["year"]): float(r[s]) for r in rows} for s in SCENARIOS}
    t["historical"] = t["ssp245"]
    return t


def _put(path, lines, end="\r\n"):
    with open(path, "w", newline="", encoding="ascii", errors="replace") as f:
        f.write(end.join(lines) + end)


def safe(text):
    return re.sub(r"[^A-Za-z0-9]+", "", text.split(",")[0].title()) or "Site"


# -------------------------------------------------------------- AquaCrop

def co2_name(scenario):
    return "%s.CO2" % SSP["ssp245" if scenario == "historical" else scenario].replace(".", "")


def write_co2(folder, scenarios):
    t = co2()
    for s in sorted({"ssp245" if x == "historical" else x for x in scenarios}):
        _put(os.path.join(folder, co2_name(s)),
             ["Atmospheric CO2 1950 to 2100, %s (Meinshausen and others, 2020)" % SSP[s], "Year     CO2 (ppm by volume)",
              "============================"] + ["  %d  %.2f" % (y, p) for y, p in sorted(t[s].items())])


def write_aquacrop(folder, d, et, place, model, scenario):
    """.Tnx, .ETo, .PLU and .CLI for one run. Returns the name without its extension."""
    a, b = d.year[0], d.year[-1]
    name = "%s_%s_%s_%d-%d" % (safe(place), model, "past" if scenario == "historical" else scenario, a, b)
    title = "%s, %s %s, %d to %d. Climate model, not a forecast" % (place, model, SSP[scenario], a, b)
    head = [title, "     1  : Daily records (1=daily, 2=10-daily and 3=monthly data)",
            "%6d  : First day of record (1, 11 or 21 for 10-day or 1 for months)" % d.start.day,
            "%6d  : First month of record" % d.start.month,
            "%6d  : First year of record (1901 if not linked to a specific year)" % d.start.year, ""]
    p = os.path.join(folder, name)
    _put(p + ".Tnx", head + ["  Tmin (C)   TMax (C)", "========================"] +
         ["%.1f\t%.1f" % t for t in zip(d.v["tmin"] + 0.0, d.v["tmax"] + 0.0)])
    _put(p + ".ETo", head + ["  Average ETo (mm/day)", "======================="] + ["%.1f" % x for x in et])
    _put(p + ".PLU", head + ["  Total Rain (mm)", "======================="] + ["%.1f" % x for x in d.v["rain"]])
    _put(p + ".CLI", [title, "   7.1  : AquaCrop Version (August 2023)", name + ".Tnx", name + ".ETo", name + ".PLU", co2_name(scenario)])
    return name


# ----------------------------------------------------------------- DSSAT

def station(site, model, scenario):
    """Four characters: two for the site, one for the climate model, one for the scenario."""
    return site + KEYS[MODELS.index(model)] + MARK[scenario]


def tav_amp(d):
    m = (d.v["tmin"] + d.v["tmax"]) / 2
    by = [m[d.month == k].mean() for k in range(1, 13)]
    return float(m.mean()), float(max(by) - min(by))


def write_dssat(folder, d, place, model, scenario, site, lat, lon, elev):
    """One .WTH file with all the years. Returns its name."""
    code = station(site, model, scenario)
    n = d.year[-1] - d.year[0] + 1
    name = "%s%02d%02d.WTH" % (code, d.year[0] % 100, n)
    tav, amp = tav_amp(d)
    t = co2()[scenario]
    s, dew, w = sun(d, lat), dewpoint(vapour(d)), wind2(d) * 86.4                # km a day at 2 m
    L = ["$WEATHER DATA : %s, %s %s, climate model, not a forecast" % (place, model, SSP[scenario]), "",
         "@ INSI      LAT     LONG  ELEV   TAV   AMP REFHT WNDHT",
         "  %s %8.3f %8.3f %5.0f %5.1f %5.1f   2.0   2.0" % (code, lat, lon, elev, tav, amp),
         "@  DATE  SRAD  TMAX  TMIN  RAIN  DEWP  WIND  DCO2"]
    v = d.v
    for i in range(len(d)):
        L.append("%4d%03d %5.1f %5.1f %5.1f %5.1f %5.1f %5.0f %5.0f" % (
            d.year[i], d.doy[i], s[i], v["tmax"][i], v["tmin"][i], v["rain"][i], dew[i], w[i], t[int(d.year[i])]))
    _put(os.path.join(folder, name), L)
    return name


# ----------------------------------------------------------------- notes

def write_readme(folder, kind):
    text = {
        "AquaCrop": ["Copy all the files in this folder to the DATA folder of AquaCrop, then choose a .CLI file as the climate file.",
                     "Each .CLI file names its own temperature, ETo, rain and CO2 files. The past runs use the SSP2-4.5 CO2 file,",
                     "which has the measured values to 2014. Made for AquaCrop 7.1 or later."],
        "DSSAT": ["Copy the .WTH files to the Weather folder of DSSAT (C:\\DSSAT48\\Weather). In the experiment file, use the whole",
                  "8-character name as the weather station (WSTA). DSSAT_files.csv lists the climate model and scenario of each file.",
                  "Set the CO2 option of the simulation controls to W, so that DSSAT reads the CO2 of the scenario from the file.",
                  "With the default option it uses a fixed CO2 for every year. Years have four digits: use DSSAT 4.8 or later."]}[kind]
    _put(os.path.join(folder, "READ_ME.txt"), text + ["", "Compare averages over 20 to 30 years, past and future, of the same climate model.",
                                                      "A single year or day is not a forecast."])


def changes(past, run):
    """What a run changes against the past of the same model."""
    pct = lambda k: 100 * (run[k] / past[k] - 1) if past[k] else np.nan                     # noqa: E731
    return {"rain": pct("rain"), "temp": run["temp"] - past["temp"], "eto": pct("eto"), "max1": pct("max1"),
            "wet_days": run["wet_days"] - past["wet_days"], "start": run["start"] - past["start"],
            "length": run["length"] - past["length"], "dry": run["dry"] - past["dry"]}
