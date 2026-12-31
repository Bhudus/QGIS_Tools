# -*- coding: utf-8 -*-
"""Daily temperature, solar radiation, humidity, wind and rain at a point from NASA POWER, 1981 to last week. No QGIS."""
import datetime as dt
import json
import urllib.parse

from . import net
from .weather import LIMITS, WeatherError

BASE = "https://power.larc.nasa.gov/api/temporal/daily/point"
VARS = {"T2M_MIN": "tmin", "T2M_MAX": "tmax", "ALLSKY_SFC_SW_DWN": "srad", "RH2M": "rh", "WS10M": "wind", "PRECTOTCORR": "rain"}
FIRST = 1981
STEP = 10                                               # years in one request


def parse(data):
    """{column: {date ordinal: value}} from one reply."""
    try:
        r = json.loads(data.decode("utf-8"))
        p, fill = r["properties"]["parameter"], float(r.get("header", {}).get("fill_value", -999))
        unit = str(r.get("parameters", {}).get("ALLSKY_SFC_SW_DWN", {}).get("units", "MJ")).lower()
        k = 3.6 if "kw" in unit else 1.0                # MJ/m2 a day is what the farming option gives
        out = {}
        for name, col in VARS.items():
            lo, hi = LIMITS.get(col, (0, 1000))
            t = out[col] = {}
            for day, v in p.get(name, {}).items():
                v = fill if v is None else float(v)
                if v == fill or v <= -900:
                    continue
                v *= k if col == "srad" else 1.0
                if lo <= v <= hi:
                    t[dt.datetime.strptime(day, "%Y%m%d").toordinal()] = v
        return out
    except (ValueError, KeyError, TypeError, AttributeError):
        raise WeatherError("NASA POWER sent an unexpected answer. Try again later.")


def fetch(lon, lat, y0, y1, info=print, progress=lambda f: None, stop=lambda: False):
    """None if stopped."""
    out, last = {c: {} for c in VARS.values()}, dt.date.today() - dt.timedelta(days=1)
    spans = [(a, min(a + STEP - 1, y1)) for a in range(max(y0, FIRST), y1 + 1, STEP)]
    for i, (a, b) in enumerate(spans):
        if stop():
            return None
        info("NASA POWER, %d–%d…" % (a, b))
        end = min(dt.date(b, 12, 31), last)
        q = {"parameters": ",".join(VARS), "community": "AG", "longitude": "%.4f" % lon, "latitude": "%.4f" % lat, "start": "%d0101" % a,
             "end": end.strftime("%Y%m%d"), "format": "JSON", "time-standard": "LST"}
        try:
            got = parse(net.http_get(BASE + "?" + urllib.parse.urlencode(q, safe=","), timeout=180))
        except net.NetError as e:
            raise net.NetError("NASA POWER did not send the weather. Try again later.\n%s" % e)
        for c, t in got.items():
            out[c].update(t)
        progress(100.0 * (i + 1) / len(spans))
    return out
