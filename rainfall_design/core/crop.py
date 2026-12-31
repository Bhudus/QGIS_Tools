# -*- coding: utf-8 -*-
"""Weather files for AquaCrop (version 7.1 or later) and DSSAT (version 4.8). No QGIS."""
import csv
import os
import re

import numpy as np

from .weather import dewpoint, sun, vapour, wind2

CO2 = "SSP2-45.CO2"
HERE = os.path.dirname(__file__)


def co2():
    """{year: ppm}: measured to 2014, then SSP2-4.5 (Meinshausen and others, 2020)."""
    with open(os.path.join(HERE, "co2.csv"), encoding="utf-8") as f:
        return {int(r["year"]): float(r["ssp245"]) for r in csv.DictReader(f)}


def _put(path, lines, end="\r\n"):
    with open(path, "w", newline="", encoding="ascii", errors="replace") as f:
        f.write(end.join(lines) + end)


def safe(text):
    return re.sub(r"[^A-Za-z0-9]+", "", text.split(",")[0].title()) or "Site"


# -------------------------------------------------------------- AquaCrop

def write_co2(folder):
    _put(os.path.join(folder, CO2), ["Atmospheric CO2 1950 to 2100, SSP2-4.5 (Meinshausen and others, 2020)", "Year     CO2 (ppm by volume)",
                                     "============================"] + ["  %d  %.2f" % (y, p) for y, p in sorted(co2().items())])


def write_aquacrop(folder, d, et, place):
    """.Tnx, .ETo, .PLU and .CLI for the record. Returns the name without its extension."""
    a, b = d.year[0], d.year[-1]
    name = "%s_observed_%d-%d" % (safe(place), a, b)
    title = "%s, past weather, %d to %d" % (place, a, b)
    head = [title, "     1  : Daily records (1=daily, 2=10-daily and 3=monthly data)",
            "%6d  : First day of record (1, 11 or 21 for 10-day or 1 for months)" % d.start.day,
            "%6d  : First month of record" % d.start.month,
            "%6d  : First year of record (1901 if not linked to a specific year)" % d.start.year, ""]
    p = os.path.join(folder, name)
    _put(p + ".Tnx", head + ["  Tmin (C)   TMax (C)", "========================"] +
         ["%.1f\t%.1f" % t for t in zip(d.v["tmin"] + 0.0, d.v["tmax"] + 0.0)])
    _put(p + ".ETo", head + ["  Average ETo (mm/day)", "======================="] + ["%.1f" % x for x in et])
    _put(p + ".PLU", head + ["  Total Rain (mm)", "======================="] + ["%.1f" % x for x in d.v["rain"]])
    _put(p + ".CLI", [title, "   7.1  : AquaCrop Version (August 2023)", name + ".Tnx", name + ".ETo", name + ".PLU", CO2])
    return name


# ----------------------------------------------------------------- DSSAT

def tav_amp(d):
    m = (d.v["tmin"] + d.v["tmax"]) / 2
    by = [m[d.month == k].mean() for k in range(1, 13)]
    return float(m.mean()), float(max(by) - min(by))


def write_dssat(folder, d, place, site, lat, lon, elev):
    """One .WTH file with all the years. Returns its name."""
    code = site + "OB"                                   # no climate model file ends in B
    n = d.year[-1] - d.year[0] + 1
    name = "%s%02d%02d.WTH" % (code, d.year[0] % 100, n)
    tav, amp = tav_amp(d)
    t = co2()
    s, dew, w = sun(d, lat), dewpoint(vapour(d)), wind2(d) * 86.4                # km a day at 2 m
    L = ["$WEATHER DATA : %s, past weather" % place, "",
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
        "AquaCrop": ["Copy all the files in this folder to the DATA folder of AquaCrop, then choose the .CLI file as the climate file.",
                     "It names its own temperature, ETo, rain and CO2 files. The CO2 file has the measured values to 2014, and the",
                     "SSP2-4.5 scenario after that. Made for AquaCrop 7.1 or later."],
        "DSSAT": ["Copy the .WTH file to the Weather folder of DSSAT (C:\\DSSAT48\\Weather). In the experiment file, use the whole",
                  "8-character name as the weather station (WSTA). DSSAT_files.csv lists the file and its years.",
                  "Set the CO2 option of the simulation controls to W, so that DSSAT reads the CO2 of each year from the file.",
                  "With the default option it uses a fixed CO2 for every year. Years have four digits: use DSSAT 4.8 or later."]}[kind]
    _put(os.path.join(folder, "READ_ME.txt"), text)
