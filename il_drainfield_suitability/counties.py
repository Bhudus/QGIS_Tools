# -*- coding: utf-8 -*-
"""County private sewage rules (counties.csv) and county lookup from a location.

The CSV holds one row per county whose ordinance has been checked. Counties
not in it get the state minimums of 77 Ill. Adm. Code 905. Edit the CSV to
add a county; no code change is needed.

Parsing is kept free of QGIS so it can be tested on its own; only
detect_county() uses the QGIS network stack.
"""
import csv
import json
import os
import re

from . import rules as R

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "counties.csv")
SETBACK_KEYS = ["wells", "water_lines", "surface_water", "dwellings", "property", "drains"]
NUMERIC = ["sb_" + k for k in SETBACK_KEYS] + ["reserve_pct", "min_field_sqft", "min_load_rate", "min_sep_in"]

STATE_DEFAULT = {
    "county": None, "fips": None, "status": "state minimums", "checked": None,
    "sb_wells": R.DEFAULT_SETBACKS_FT["wells"],
    "sb_water_lines": R.DEFAULT_SETBACKS_FT["water_lines"],
    "sb_surface_water": R.DEFAULT_SETBACKS_FT["surface_water"],
    "sb_dwellings": R.DEFAULT_SETBACKS_FT["dwellings"],
    "sb_property": R.DEFAULT_SETBACKS_FT["property_line"],
    "sb_drains": R.DEFAULT_SETBACKS_FT["drains"],
    "reserve_pct": 0.0, "min_field_sqft": 0.0, "min_load_rate": 0.0, "min_sep_in": 0.0,
    "notes": "County ordinance not in the county table; state minimums of 77 IAC 905 used.",
    "source": "",
}


def normalize(name):
    """'Champaign County', 'champaign', ' DeWitt ' -> 'champaign' / 'dewitt'."""
    n = (name or "").strip().lower()
    n = re.sub(r"\s+county$", "", n)
    n = n.replace(".", "").replace("'", "")
    return re.sub(r"\s+", "", n)


def load(path=CSV_PATH):
    """{normalized name: row} and {fips: row} from the CSV."""
    by_name, by_fips = {}, {}
    if not os.path.exists(path):
        return by_name, by_fips
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for k in NUMERIC:
                try:
                    row[k] = float(row.get(k) or 0)
                except ValueError:
                    row[k] = 0.0
            by_name[normalize(row["county"])] = row
            if row.get("fips"):
                by_fips[row["fips"].strip()] = row
    return by_name, by_fips


def lookup(county=None, fips=None, path=CSV_PATH):
    """County row, or the state default (with the county name filled in)."""
    by_name, by_fips = load(path)
    row = None
    if fips:
        row = by_fips.get(str(fips).strip())
    if row is None and county:
        row = by_name.get(normalize(county))
    if row is not None:
        return dict(row)
    out = dict(STATE_DEFAULT)
    out["county"] = county
    out["fips"] = fips
    return out


def combine(entered, county_row):
    """Setbacks and limits to use: the larger of the value entered and the county's.

    entered: dict with the same keys as NUMERIC. Returns (values, raised) where
    raised lists the keys the county table increased."""
    values, raised = {}, []
    for k in NUMERIC:
        e = float(entered.get(k) or 0)
        c = float(county_row.get(k) or 0)
        values[k] = max(e, c)
        if c > e + 1e-9:
            raised.append(k)
    return values, raised


# ---------------------------------------------------------------- lookup
CENSUS_URL = ("https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
              "?x={lon:.6f}&y={lat:.6f}&benchmark=Public_AR_Current&vintage=Current_Current"
              "&layers=Counties&format=json")
FCC_URL = "https://geo.fcc.gov/api/census/area?lat={lat:.6f}&lon={lon:.6f}&format=json"


def parse_census(text):
    """(county name, 5-digit FIPS) from a Census geocoder reply, or (None, None)."""
    try:
        data = json.loads(text)
        geos = data["result"]["geographies"]
        counties = geos.get("Counties") or next(
            (v for k, v in geos.items() if "count" in k.lower()), [])
        c = counties[0]
        name = c.get("BASENAME") or re.sub(r"\s+County$", "", c.get("NAME", ""))
        fips = c.get("GEOID") or (c.get("STATE", "") + c.get("COUNTY", ""))
        return (name or None), (fips or None)
    except (ValueError, KeyError, IndexError, TypeError, StopIteration):
        return None, None


def parse_fcc(text):
    """(county name, 5-digit FIPS) from an FCC Area API reply, or (None, None)."""
    try:
        data = json.loads(text)
        r = data["results"][0]
        name = re.sub(r"\s+County$", "", r.get("county_name") or "")
        return (name or None), (r.get("county_fips") or None)
    except (ValueError, KeyError, IndexError, TypeError):
        return None, None


def _get(url, feedback=None):
    from qgis.core import QgsBlockingNetworkRequest
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest

    blocking = QgsBlockingNetworkRequest()
    err = blocking.get(QNetworkRequest(QUrl(url)), True, feedback)
    no_error = getattr(QgsBlockingNetworkRequest, "NoError", None)
    if no_error is None:
        no_error = QgsBlockingNetworkRequest.ErrorCode.NoError
    if err != no_error:
        return None
    return bytes(blocking.reply().content().data()).decode("utf-8", "replace")


def detect_county(lon, lat, feedback=None):
    """(county name, FIPS, service) for a WGS84 point, trying the Census geocoder then the FCC."""
    for url, parser, service in ((CENSUS_URL, parse_census, "US Census geocoder"),
                                 (FCC_URL, parse_fcc, "FCC Area API")):
        try:
            text = _get(url.format(lon=lon, lat=lat), feedback)
        except Exception:  # network stack unavailable
            text = None
        if text:
            name, fips = parser(text)
            if name:
                return name, fips, service
    return None, None, None
