# -*- coding: utf-8 -*-
"""CHIRPS version 2 daily rainfall at a point, from the ClimateSERV service.

The service works in three steps: submit a request, ask how far it is, collect the
result. It takes at most 20 years at a time.
"""
import datetime as dt
import json
import math
import time
import urllib.parse

from . import net
from .rain import RainError, Record

BASE = "https://climateserv.servirglobal.net/api/"
FIRST = 1981
YEARS = 15              # years in one request
WAIT = 4                # seconds between checks
STALL = 420             # give up when nothing moves for this long


def _call(name, **q):
    return json.loads(net.http_get(BASE + name + "/?" + urllib.parse.urlencode(q)).decode("utf-8"))


def submit(lon, lat, a, b):
    r = _call("submitDataRequest", datatype=0, begintime=a.strftime("%m/%d/%Y"),
              endtime=b.strftime("%m/%d/%Y"), intervaltype=0, operationtype=5,
              dateType_Category="default", isZip_CurrentDataType="false",
              geometry=json.dumps({"type": "Point", "coordinates": [round(lon, 4), round(lat, 4)]}))
    if not isinstance(r, list) or len(r) != 1 or len(str(r[0])) < 30:
        raise RainError("The rainfall service did not accept the request: %s" % r)
    return r[0]


def parse(d):
    """{date: mm} from a result."""
    out = {}
    for x in d.get("data", []):
        v = x.get("raw_value", (x.get("value") or {}).get("avg"))
        v = math.nan if v is None or v < 0 else float(v)
        out[dt.date(int(x["year"]), int(x["month"]), int(x["day"]))] = v
    return out


def pieces(y0, y1):
    return [(dt.date(y, 1, 1), dt.date(min(y + YEARS - 1, y1), 12, 31)) for y in range(y0, y1 + 1, YEARS)]


def fetch(lon, lat, y0, y1, info=print, progress=lambda p: None, cancelled=lambda: False,
          wait=WAIT, stall=STALL):
    todo = {}
    for a, b in pieces(y0, y1):
        todo[(a, b)] = {"id": submit(lon, lat, a, b), "done": 0.0, "tries": 1}
        info("Asked for %d to %d." % (a.year, b.year))
    pairs, moved, total = {}, time.time(), len(todo)
    left = dict(todo)
    while left:
        if cancelled():
            return None
        for k in list(left):
            j = left[k]
            p = float(_call("getDataRequestProgress", id=j["id"])[0])
            if p < 0:
                if j["tries"] >= 3:
                    raise RainError("The rainfall service failed three times for %d to %d. Try again later."
                                    % (k[0].year, k[1].year))
                j.update(id=submit(lon, lat, *k), tries=j["tries"] + 1, done=0.0)
                info("The service failed for %d to %d; asked again." % (k[0].year, k[1].year))
                moved = time.time()
                continue
            if p > j["done"]:
                j["done"], moved = p, time.time()
            if p >= 100:
                pairs.update(parse(_call("getDataFromRequest", id=j["id"])))
                info("Received %d to %d." % (k[0].year, k[1].year))
                del left[k]
        progress(sum(j["done"] for j in todo.values()) / total)
        if left:
            if time.time() - moved > stall:
                raise RainError("The rainfall service has stopped responding. Try again later.")
            time.sleep(wait)
    if not pairs:
        raise RainError("The service has no rainfall for these years.")
    rec = Record.from_pairs(pairs)
    if not (rec.mm >= 0).any():
        raise RainError("There is no rainfall at this point. It may be in the sea: choose a point on land.")
    return rec
