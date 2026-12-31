# -*- coding: utf-8 -*-
"""NASA NEX-GDDP-CMIP6 at one point, from the NCCS THREDDS server. No QGIS.

One file holds one variable for one year, so each is a small request:
AMES/NEX/GDDP-CMIP6/<model>/<scenario>/<member>/<var>/<var>_day_..._<year>[_v2.0].nc
"""
import datetime as dt
import os
import re
import shutil
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlencode

import numpy as np

from . import net
from .weather import ClimateError, Daily, clean, year_days

BASE = "https://ds.nccs.nasa.gov/thredds"
ROOT = "AMES/NEX/GDDP-CMIP6"
MODELS = ["ACCESS-CM2", "ACCESS-ESM1-5", "BCC-CSM2-MR", "CanESM5", "CESM2", "CESM2-WACCM", "CMCC-CM2-SR5", "CMCC-ESM2",
          "CNRM-CM6-1", "CNRM-ESM2-1", "EC-Earth3", "EC-Earth3-Veg-LR", "FGOALS-g3", "GFDL-CM4", "GFDL-CM4_gr2", "GFDL-ESM4",
          "GISS-E2-1-G", "HadGEM3-GC31-LL", "HadGEM3-GC31-MM", "IITM-ESM", "INM-CM4-8", "INM-CM5-0", "IPSL-CM6A-LR",
          "KACE-1-0-G", "KIOST-ESM", "MIROC-ES2L", "MIROC6", "MPI-ESM1-2-HR", "MPI-ESM1-2-LR", "MRI-ESM2-0", "NESM3",
          "NorESM2-LM", "NorESM2-MM", "TaiESM1", "UKESM1-0-LL"]
# The five of the ISIMIP3b project
FIRST = ["GFDL-ESM4", "IPSL-CM6A-LR", "MPI-ESM1-2-HR", "MRI-ESM2-0", "UKESM1-0-LL"]
SCENARIOS = ["ssp126", "ssp245", "ssp370", "ssp585"]
VARS = {"pr": "rain", "tasmax": "tmax", "tasmin": "tmin", "rsds": "srad", "hurs": "rh", "sfcWind": "wind"}
NEED = ("pr", "tasmax", "tasmin")
WORKERS = 4
XL = "{http://www.w3.org/1999/xlink}"
_YEAR = re.compile(r"_(\d{4})(?:_v(\d+(?:\.\d+)*))?\.nc$")


class Stopped(Exception):
    pass


_way = {"qgis": False, "worked": False}


def ask(url, timeout=90, tries=5):
    """Python's HTTPS client first, because QGIS networking cannot time out in these download threads. QGIS
    networking, with its proxy settings, takes over if Python has never got an answer."""
    try:
        data = net.http_get(url, timeout=timeout, retries=tries if _way["worked"] or _way["qgis"] else 2, use_qgis=_way["qgis"])
        _way["worked"] = True
        return data
    except net.NetError as e:
        m = re.search(r"HTTP (\d{3})", str(e))
        if m:
            _way["worked"] = True
            raise net.NetError("The NASA server did not send the data (error %s)." % m.group(1))
        if _way["worked"] or _way["qgis"]:
            raise net.NetError("The NASA server did not answer. %s" % str(e).split("\n")[0])
    try:
        data = net.http_get(url, timeout=timeout, retries=2)
    except net.NetError as e:
        raise net.NetError("The NASA server could not be reached. %s" % str(e).split("\n")[0])
    _way["qgis"] = _way["worked"] = True
    return data


def catalog(path):
    """(names of sub-folders, {file name: path}) of one folder on the server."""
    data = ask("%s/catalog/%s/catalog.xml" % (BASE, path), 60)
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise net.NetError("The NASA server sent an unexpected answer for %s." % path)
    dirs, files = [], {}
    for e in root.iter():
        tag = e.tag.rsplit("}", 1)[-1]
        if tag == "catalogRef":
            dirs.append(e.get(XL + "title") or e.get("name") or "")
        elif tag == "dataset" and e.get("urlPath"):
            files[e.get("name") or e.get("urlPath").rsplit("/", 1)[-1]] = e.get("urlPath")
    return dirs, files


def year_files(files):
    """{year: path}, the newest version of each year."""
    best = {}
    for name, path in files.items():
        m = _YEAR.search(name)
        if m:
            v = tuple(int(x) for x in (m.group(2) or "0").split("."))
            y = int(m.group(1))
            if y not in best or v > best[y][0]:
                best[y] = (v, path)
    return {y: p for y, (v, p) in best.items()}


def point_url(path, var, lon, lat):
    return "%s/ncss/grid/%s?%s" % (BASE, path, urlencode([("var", var), ("latitude", "%.4f" % lat),
                                                          ("longitude", "%.4f" % (lon % 360)), ("temporal", "all"), ("accept", "csv")]))


def parse(text, var):
    """Values in the order of the file, with the latitude and longitude of the cell."""
    rows = [r.split(",") for r in text.splitlines() if r.strip()]
    if not rows or rows[0][0].lstrip().startswith("<"):
        raise net.NetError("The NASA server sent an error page.")
    names = [c.split("[")[0].strip().lower() for c in rows[0]]
    if var.lower() not in names:
        raise net.NetError("The answer from the NASA server has no %s." % var)
    k = names.index(var.lower())
    la, lo = (next((i for i, n in enumerate(names) if n.startswith(w)), None) for w in ("lat", "lon"))
    v, cell = [], None
    for r in rows[1:]:
        if len(r) <= k:
            continue
        try:
            x = float(r[k])
        except ValueError:
            x = np.nan
        v.append(x if abs(x) < 1e19 else np.nan)
        if cell is None and la is not None and lo is not None:
            cell = (float(r[lo]), float(r[la]))
    return np.array(v), cell


def to_calendar(v, year, total=False):
    """One model year (360, 365 or 366 days) on the real calendar.

    A missing 29 February takes the average of its neighbours, and no rain. A 360-day year is stretched:
    five or six days appear twice, the second time without rain, so the total stays the same."""
    n, days = len(v), year_days(year)
    if n == days:
        return v
    if n == 365 and days == 366:
        return np.insert(v, 59, 0.0 if total else (v[58] + v[59]) / 2)
    if n == 366 and days == 365:
        out = np.delete(v, 59)
        if total:
            out[58] += v[59]
        return out
    if n == 360:
        i = ((np.arange(days) + 0.5) * 360.0 / days).astype(int)
        out = v[i].copy()
        if total:
            out[1:][i[1:] == i[:-1]] = 0.0
        return out
    raise net.NetError("The %d file has %d days." % (year, n))


def fetch(model, scenario, lon, lat, y0, y1, work, info=print, tick=lambda f: None, stop=lambda: False):
    """Daily weather of one climate model run at a point -> Daily with notes. `work` keeps finished pieces,
    so that a run that breaks off carries on where it stopped."""
    root = "%s/%s/%s" % (ROOT, model, scenario)
    members, _ = catalog(root)
    if not members:
        raise ClimateError("%s has no %s run." % (model, scenario))
    member = "r1i1p1f1" if "r1i1p1f1" in members else sorted(members)[0]
    have, _ = catalog("%s/%s" % (root, member))
    miss = [v for v in NEED if v not in have]
    if miss:
        raise ClimateError("%s %s has no %s." % (model, scenario, ", ".join(miss)))
    jobs, lost = [], []
    for var in VARS:
        if var not in have:
            lost.append(VARS[var])
            continue
        if stop():
            raise Stopped()
        f = year_files(catalog("%s/%s/%s" % (root, member, var))[1])
        gap = [y for y in range(y0, y1 + 1) if y not in f]
        if gap and var in NEED:
            raise ClimateError("%s %s has no %s for %s." % (model, scenario, var, ", ".join(map(str, gap[:5]))))
        if gap:
            lost.append(VARS[var])
            continue
        jobs += [(var, y, f[y]) for y in range(y0, y1 + 1)]
    os.makedirs(work, exist_ok=True)
    halt = threading.Event()

    def one(job):
        var, y, path = job
        keep = os.path.join(work, "%s_%d.npy" % (var, y))
        if os.path.exists(keep):
            try:
                a = np.load(keep)
                return job, a[2:], (a[0], a[1])
            except (ValueError, OSError, EOFError):
                pass
        if halt.is_set():
            raise Stopped()
        v, cell = parse(ask(point_url(path, var, lon, lat)).decode("utf-8", "replace"), var)
        v = to_calendar(v, y, var == "pr")
        if not np.isfinite(v).any():
            raise ClimateError("There are no climate projections at this point. It may be open sea: choose a point inland.")
        cell = cell or (lon, lat)
        with open(keep + ".part", "wb") as f:
            np.save(f, np.concatenate([[cell[0], cell[1]], v]))
        os.replace(keep + ".part", keep)
        return job, v, cell

    got, cell = {}, None
    with ThreadPoolExecutor(WORKERS) as ex:
        todo = [ex.submit(one, j) for j in jobs]
        try:
            for i, t in enumerate(as_completed(todo)):
                if stop():
                    raise Stopped()
                (var, y, _), v, cell = t.result()
                got[var, y] = v
                tick((i + 1.0) / len(jobs))
        except BaseException:
            halt.set()
            for t in todo:
                t.cancel()
            raise
    raw = {VARS[v]: np.concatenate([got[v, y] for y in range(y0, y1 + 1)]) for v in VARS if (v, y0) in got}
    d = Daily(dt.date(y0, 1, 1), raw)
    d.notes = clean(d, lat)
    d.notes["missing"] = lost
    d.cell = ((cell[0] + 180) % 360 - 180, cell[1])
    d.member = member
    shutil.rmtree(work, ignore_errors=True)
    return d
