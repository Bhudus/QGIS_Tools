# -*- coding: utf-8 -*-
"""Checks the calculations against known answers, and the download against a stand-in server."""
import datetime as dt, json, os, sys, tempfile, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))
from importlib import import_module
pk = os.path.basename(HERE)
rain, cs = import_module(pk + ".core.rain"), import_module(pk + ".core.climateserv")
T = np.array(rain.RETURN_PERIODS, float)
near = lambda a, b, t: np.testing.assert_allclose(a, b, atol=t)

# L-moments of a small sample, worked by hand: 1 2 4 8
l1, l2, t3 = rain.l_moments([8, 1, 4, 2]); near([l1, l2], [3.75, 23 / 12.], 1e-9); near(t3, (1.25 / 3) / (23 / 12.) * 1.2, .2)
# Fits recover the curves that made the data
r = np.random.default_rng(3); u = (np.arange(1, 20001) - .5) / 20000
near(rain.gumbel(80 - 20 * np.log(-np.log(u)), T), 80 - 20 * np.log(-np.log(1 - 1 / T)), .3)
k, a, x = -.12, 18., 75.
near(rain.gev(x + a / k * (1 - (-np.log(u)) ** k), T), x + a / k * (1 - (-np.log(1 - 1 / T)) ** k), 1.5)
try:
    from scipy.stats import genextreme
    s = genextreme.rvs(.1, 70, 15, size=20000, random_state=1); near(rain.gev(s, T), genextreme.ppf(1 - 1 / T, .1, 70, 15), 1.5)
except ImportError:
    pass

# Known record: 10 mm on every day of June to September, one 100 mm day, one 60+60 pair
def make(y0, y1):
    a, b = dt.date(y0, 1, 1), dt.date(y1, 12, 31)
    d = [a + dt.timedelta(i) for i in range((b - a).days + 1)]
    return rain.Record(a, [10. if 6 <= q.month <= 9 else 0. for q in d])
rec = make(1999, 2012); i = dt.date(2004, 8, 10).toordinal() - rec.ord[0]; rec.mm[i] = 100
i = dt.date(2005, 2, 28).toordinal() - rec.ord[0]; rec.mm[i:i + 2] = 60
ys = rec.full_years(); assert ys == list(range(1999, 2013))
s = rain.summary(rec, ys); near(s["mean"][5], 300, 1e-9); near(s["annual"][0], 1220, 1e-9); near(s["annual"][5], 1310, 1e-9); assert s["wet_days"][0] == 122
assert rain.annual_max(rec, ys, 1)[5] == 100 and rain.annual_max(rec, ys, 2)[6] == 120 and rain.annual_max(rec, ys, 3)[5] == 120
q = rain.season(rec, ys)[0]; assert rain.day_text(q["start"]) == "1 June" and q["longest"] == 0
assert rain.day_text(q["end"]) == "1 October"
# A false start: rain in March followed by a long dry spell does not count
f = make(2001, 2001); f.mm[70:73] = 20; assert rain.day_text(rain.season(f, [2001])[0]["start"]) == "1 June"
# Year with a gap
g = make(2001, 2002); g.mm[100:130] = np.nan; assert g.full_years() == [2002]
# Storms never fall with duration or return period, and the margin is applied
d = rain.read_csv(os.path.join(HERE, "demo", "practice_satellite.csv"), 0); dy = d.full_years(); assert len(dy) == 30
st = rain.storms(d, dy, "GEV", .2)
for n, v in enumerate(st):
    assert (np.diff(v["design"]) > 0).all() and (n == 0 or (v["design"] >= st[n - 1]["design"]).all()) and (v["low"] <= v["high"]).all()
near(st[0]["design"], st[0]["mm"] * 1.2, 1e-6)

# Files
def rd(t, o=1):
    p = os.path.join(tempfile.mkdtemp(), "a.csv"); open(p, "w", encoding="utf-8").write(t); return rain.read_csv(p, o)
v = rd("Date;Rainfall (mm)\n03/02/2020;5,5\n04/02/2020;tr\n05/02/2020;-99\n07/02/2020;2\n")
assert v.start == dt.date(2020, 2, 3) and v.mm[0] == 5.5 and v.mm[1] == 0 and np.isnan(v.mm[2:4]).all() and v.mm[4] == 2
assert rd("Year,Month,Day,Rain\n2020,2,3,5\n2020,2,4,6\n").mm.sum() == 11
assert rd("20200203,5\n20200204,6\n").mm.sum() == 11 and rd("date,rain_mm\n08/14/2020,3\n08/15/2020,3\n", 2).start == dt.date(2020, 8, 14)
for bad in ("date,rain\n08/14/2020,3\n08/15/2020,4\n", "when,what\n1,2\n", "date,rain\n01/02/2020,3\n01/02/2020,4\n"):
    try: rd(bad); raise SystemExit("accepted: " + bad)
    except rain.RainError: pass

# Comparison: a gauge that is 1.5 times the satellite gives 1.5 everywhere
gg = rain.Record(rec.start, rec.mm * 1.5); c = rain.compare(rec, gg)
near(c["overall"], 1.5, 1e-9); near(c["factor"], 1.5, 1e-9); near(c["heavy"], 1.5, 1e-9); near(c["heavy_after"], 1, 1e-9)
c = rain.compare(d, rain.read_csv(os.path.join(HERE, "demo", "practice_gauge.csv"), 1)); near(c["overall"], 1.3, .2); assert c["r"] > .8
near(np.nansum(d.scaled(c["factor"]).mm[d.year >= 2013]) / np.nansum(d.mm[d.year >= 2013]), c["overall"], .05)

# Download. The replies copy those of the real service on 2026-12-29.
JOBS, MODE = {}, {"fail": 1, "sea": False}
class Srv(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = {k: w[0] for k, w in urllib.parse.parse_qs(u.query).items()}; n = u.path.strip("/").split("/")[-1]
        if n == "submitDataRequest":
            a, b = (dt.datetime.strptime(q[k], "%m/%d/%Y").date() for k in ("begintime", "endtime")); i = "66a6d2d0-0862-4e3c-9ed7-%012d" % len(JOBS)
            JOBS[i] = [a, b, 0, json.loads(q["geometry"])]; o = [i] + (["Max date range is: 20 years"] if b.year - a.year >= 20 else [])
        elif n == "getDataRequestProgress":
            j = JOBS[q["id"]]; j[2] += 1
            if MODE["fail"]: MODE["fail"] -= 1; o = [-1]
            else: o = [min(100.0, 50.0 * j[2])]
        else:
            a, b, _, _g = JOBS[q["id"]]; o = {"data": [], "uid": q["id"]}; x = a
            while x <= min(b, dt.date(2026, 9, 30)):
                w = -9999.0 if MODE["sea"] else float(x.day % 5)
                o["data"].append({"year": x.year, "month": x.month, "day": x.day, "date": x.strftime("%m/%d/%Y"), "value": {"avg": w}, "raw_value": w, "NaN": 0.0}); x += dt.timedelta(1)
        t = json.dumps(o).encode(); self.send_response(200); self.end_headers(); self.wfile.write(t)
sv = HTTPServer(("127.0.0.1", 0), Srv); threading.Thread(target=sv.serve_forever, daemon=True).start()
cs.BASE = "http://127.0.0.1:%d/api/" % sv.server_port
cs.net._use_urllib = "qgis.core" not in sys.modules      # QGIS networking needs QGIS running
z = cs.fetch(-11.74, 7.96, 1981, 2026, info=lambda t: None, wait=.01)
assert z.start == dt.date(1981, 1, 1) and z.end == dt.date(2026, 9, 30) and np.isfinite(z.mm).all() and z.mm[2] == 3
assert all(b.year - a.year < 20 for a, b, _, _ in JOBS.values()) and list(JOBS.values())[0][3]["coordinates"] == [-11.74, 7.96]
MODE["sea"] = True
try: cs.fetch(-14.5, 7, 2017, 2017, info=lambda t: None, wait=.01); raise SystemExit("sea accepted")
except rain.RainError as e: assert "sea" in str(e)
MODE.update(sea=False, fail=99)
try: cs.fetch(-11, 7, 2017, 2017, info=lambda t: None, wait=.01); raise SystemExit("failure accepted")
except rain.RainError as e: assert "three times" in str(e)
MODE["fail"] = 0; assert cs.fetch(-11, 7, 2017, 2017, info=lambda t: None, wait=.01, cancelled=lambda: True) is None

# Weather for crop models. FAO 56: example 8 (20 S, 3 September), and example 18 (Brussels, 6 July)
w, crop, power, report = (import_module(pk + ".core." + k) for k in ("weather", "crop", "power", "report"))
near(w.ra(np.array([246]), -20)[0], 32.2, .1)
b = w.Daily(dt.date(2001, 7, 6), {"tmin": [12.3], "tmax": [21.5], "rain": [0], "srad": [22.07], "rh": [100 * 1.409 / 1.997], "wind": [10 / 3.6]})
near(w.eto(b, 50.8, 100)[0], 3.88, .03)
# NASA POWER from a stand-in server. No radiation before 1984, one lost day of humidity, nothing for the last days
ASK = []
class Pow(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}; ASK.append(q)
        a, b = (dt.datetime.strptime(q[k], "%Y%m%d").date() for k in ("start", "end")); o = {k: {} for k in q["parameters"].split(",")}
        for i in range(a.toordinal(), b.toordinal() + 1):
            x = dt.date.fromordinal(i); k = x.strftime("%Y%m%d"); top = float(w.ra(np.array([x.timetuple().tm_yday]), float(q["latitude"]))[0])
            o["T2M_MIN"][k], o["T2M_MAX"][k] = 21.0, 30.0; o["ALLSKY_SFC_SW_DWN"][k] = -999.0 if x.year < 1984 else round(.5 * top, 2)
            o["RH2M"][k] = -999.0 if x == dt.date(1990, 5, 5) else 80.0; o["WS10M"][k] = 2.5; o["PRECTOTCORR"][k] = 4.0
        t = json.dumps({"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(q["longitude"]), float(q["latitude"]), 90.1]}, "properties": {"parameter": o},
            "header": {"fill_value": -999.0, "time_standard": "LST"}, "messages": [], "parameters": {"ALLSKY_SFC_SW_DWN": {"units": "MJ/m^2/day"}}}).encode()
        self.send_response(200); self.end_headers(); self.wfile.write(t)
sp = HTTPServer(("127.0.0.1", 0), Pow); threading.Thread(target=sp.serve_forever, daemon=True).start(); power.BASE = "http://127.0.0.1:%d/p" % sp.server_port
g = power.fetch(-11.74, 7.96, 1981, 2004, info=lambda t: None)
assert [(q["start"], q["end"]) for q in ASK] == [("19810101", "19901231"), ("19910101", "20001231"), ("20010101", "20041231")] and ASK[0]["community"] == "AG"
assert len(g["tmin"]) == 8766 and len(g["srad"]) == 8766 - 1095 and len(g["rh"]) == 8765
q = json.dumps({"properties": {"parameter": {"ALLSKY_SFC_SW_DWN": {"20200101": 5}}}, "parameters": {"ALLSKY_SFC_SW_DWN": {"units": "kW-hr/m^2/day"}}}).encode()
near(list(power.parse(q)["srad"].values())[0], 18, 1e-9)
for bad in (b"<html>", b"{}", b"[]"):
    try: power.parse(bad); raise SystemExit("accepted")
    except w.WeatherError: pass
# Joining: a gap in the rain takes NASA's rain, scaled by month; missing sun follows the temperature range at the measured level
rr = make(1981, 2004); i = dt.date(2003, 7, 1).toordinal() - rr.ord[0]; rr.mm[i:i + 31] = np.nan
d4, notes = w.join(rr, 1981, 2004, {}, g, 7.96); assert len(d4) == 8766 and all(np.isfinite(v).all() for v in d4.v.values())
near(d4.v["rain"][i:i + 31], 10, 1e-6); near(d4.v["srad"][:1095] / w.ra(d4.doy[:1095], 7.96), .5, .003); assert len(notes) == 3, notes
d5, notes = w.join(rr, 1990, 1999, {"tmax": {o: 32.0 for o in range(dt.date(1992, 1, 1).toordinal(), dt.date(1995, 1, 1).toordinal())}}, g, 7.96)
near(d5.v["tmax"], 32, 1e-9)                                                        # the days without a reading are moved by the same 2 degrees
d6, notes = w.join(rr, 1990, 1999, {}, {k: g[k] for k in ("tmin", "tmax")}, 7.96); assert "rh" not in d6.v and "wind" not in d6.v and (w.eto(d6, 7.96, 100) > 0).all()
try: w.join(rr, 1990, 1999, {}, {"tmin": g["tmin"], "tmax": {}}, 7.96); raise SystemExit("accepted")
except w.WeatherError: pass
# The Climate Projections plugin writes the same numbers
if os.path.isdir(os.path.join(os.path.dirname(HERE), "climate_projections")):
    cw, cc = import_module("climate_projections.core.weather"), import_module("climate_projections.core.crop")
    A, B = tempfile.mkdtemp(), tempfile.mkdtemp(); x = cw.Daily(d4.start, d4.v); et = w.eto(d4, 7.96, 100); near(et, cw.eto(x, 7.96, 100), 1e-12)
    m = crop.write_aquacrop(A, d4, et, "Bo"); n = cc.write_aquacrop(B, x, et, "Bo", "GFDL-ESM4", "historical"); rd2 = lambda f, k: open(f).read().split("\n")[k:]
    for e in (".Tnx", ".ETo", ".PLU"): assert rd2(os.path.join(A, m + e), 1) == rd2(os.path.join(B, n + e), 1)
    m = crop.write_dssat(A, d4, "Bo", "BO", 7.96, -11.74, 100); n = cc.write_dssat(B, x, "Bo", "GFDL-ESM4", "historical", "BO", 7.96, -11.74, 100); assert m == "BOOB8124.WTH"
    assert rd2(os.path.join(A, m), 4) == rd2(os.path.join(B, n), 4) and m not in {"BO" + c + k for c in cc.KEYS for k in cc.MARK.values()}
    crop.write_co2(A); cc.write_co2(B, ["historical"]); assert open(os.path.join(A, crop.CO2)).read() == open(os.path.join(B, crop.CO2)).read()
    print("same files as Climate Projections for Crop Models")
print("core: all checks passed")
