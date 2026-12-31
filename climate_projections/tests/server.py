"""A stand-in for NASA's server: the same folders, file names and CSV, with invented weather."""
import datetime as dt
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np

HAVE = {"GFDL-ESM4": ["pr", "tasmax", "tasmin", "rsds", "hurs", "sfcWind", "tas"], "UKESM1-0-LL": ["pr", "tasmax", "tasmin", "rsds", "sfcWind"],
        "MRI-ESM2-0": ["pr", "tasmax", "tasmin", "rsds", "hurs", "sfcWind"], "CESM2": ["pr", "tas"]}
UNIT = {"pr": "kg m-2 s-1", "tasmax": "K", "tasmin": "K", "rsds": "W m-2", "hurs": "%", "sfcWind": "m s-1"}
state = {"asked": 0, "fail_after": None, "flaky": 0}
XML = ("<?xml version='1.0'?><catalog xmlns='http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0' "
       "xmlns:xlink='http://www.w3.org/1999/xlink'><dataset name='x'>%s</dataset></catalog>")


def member(m):
    return "r1i1p1f2" if m == "UKESM1-0-LL" else "r1i1p1f1"


def values(m, s, var, y):
    n = 360 if m == "UKESM1-0-LL" else 365
    r = np.random.default_rng(abs(hash((var, y))) % 2 ** 31 if False else (sum(map(ord, m + s + var)) * 10007 + y))
    d = np.arange(n) / n * 2 * np.pi
    if var == "pr":
        w = np.clip(.45 - .5 * np.cos(d), 0, .9)
        return (r.random(n) < w) * r.gamma(.8, 14, n) * (1.1 if s != "historical" else 1) / 86400
    v = {"tasmax": 304 + 2 * np.cos(d) + r.normal(0, 1, n), "tasmin": 295 + np.cos(d) + r.normal(0, .8, n), "rsds": 205 + 25 * np.cos(d) + r.normal(0, 25, n),
         "hurs": 80 - 9 * np.cos(d) + r.normal(0, 4, n), "sfcWind": 2 + r.normal(0, .4, n)}[var]
    if s != "historical" and var.startswith("tas"):
        v = v + 1.5
    if var == "hurs":
        v[10] = 179.4                                                      # as in the real archive
    if var == "rsds":
        v[20] = -500.0
    return v


class H(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def say(self, code, text):
        self.send_response(code); self.end_headers(); self.wfile.write(text.encode())

    def do_GET(self):
        u = urlparse(self.path)
        state["asked"] += 1
        if state["fail_after"] is not None and state["asked"] > state["fail_after"]:
            return self.say(503, "upstream connect error or disconnect/reset before headers. reset reason: connection timeout")
        if state["flaky"] and state["asked"] % state["flaky"] == 0:
            return self.say(503, "upstream connect error")
        p = u.path.strip("/").split("/")[1:]
        if p[0] == "catalog":
            q = p[4:-1]                                                    # after AMES/NEX/GDDP-CMIP6
            ref = lambda names: XML % "".join("<catalogRef xlink:title='%s' xlink:href='%s/catalog.xml' name=''/>" % (n, n) for n in names)   # noqa: E731
            if q[0] not in HAVE:
                return self.say(404, "no")
            if len(q) == 2:
                return self.say(200, ref([member(q[0])]))
            if len(q) == 3:
                return self.say(200, ref(HAVE[q[0]]))
            m, s, r, v = q
            ys = range(1950, 2015) if s == "historical" else range(2015, 2101)
            out = ""
            for y in ys:
                for tail in ("", "_v2.0"):
                    n = "%s_day_%s_%s_%s_gn_%d%s.nc" % (v, m, s, r, y, tail)
                    out += "<dataset name='%s' urlPath='AMES/NEX/GDDP-CMIP6/%s/%s/%s/%s/%s'/>" % (n, m, s, r, v, n)
            return self.say(200, XML % out)
        q, f = parse_qs(u.query), p[-1]
        assert "_v2.0" in f and q["temporal"] == ["all"]
        m, s, var, y = p[5], p[6], q["var"][0], int(re.search(r"_(\d{4})_v2", f).group(1))
        lat, lon = float(q["latitude"][0]), float(q["longitude"][0])
        cla, clo = np.floor(lat * 4) / 4 + .125, np.floor(lon * 4) / 4 + .125
        L = ['time,station,latitude[unit="degrees_north"],longitude[unit="degrees_east"],%s[unit="%s"]' % (var, UNIT[var])]
        for i, x in enumerate(values(m, s, var, y)):
            t = "%d-%02d-%02dT12:00:00Z" % (y, i // 30 + 1, i % 30 + 1) if m == "UKESM1-0-LL" else (dt.date(2001, 1, 1) + dt.timedelta(i)).strftime(str(y) + "-%m-%dT12:00:00Z")
            L.append("%s,GridPointRequestedAt[%.3fN_%.3fE],%.3f,%.3f,%s" % (t, lat, lon, cla, clo, "NaN" if lon > 350 else "%.7G" % x))
        self.say(200, "\n".join(L) + "\n")


def start():
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d/thredds" % s.server_port
