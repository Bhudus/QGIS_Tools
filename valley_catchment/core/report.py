# -*- coding: utf-8 -*-
"""The report, with drawn-in SVG charts. No QGIS."""
import csv
import html
import math

import numpy as np

from .flow import BOTTOMS, COVERS, DAYS, DT, GROUPS, MONTHS, SHAPES

CSS = """body{font:16px/1.5 'Segoe UI',system-ui,sans-serif;color:#1b2a33;max-width:900px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:0}h2{font-size:20px;margin:32px 0 6px;color:#0d4f7c}p{margin:6px 0;max-width:72ch}
table{border-collapse:collapse;margin:10px 0;font-size:15px}td,th{padding:5px 12px;border-bottom:1px solid #cfd8dd;text-align:right}
td:first-child,th:first-child{text-align:left}th{background:#eaf2f7}.note{background:#fff1cf;padding:10px 14px;border-radius:4px}
.big{display:flex;flex-wrap:wrap;gap:10px 36px;margin:14px 0}.big b{display:block;font-size:26px;color:#0d4f7c;line-height:1.2}
.two{display:flex;flex-wrap:wrap;gap:24px;align-items:flex-start}svg{max-width:100%;height:auto}
svg text{font:12px 'Segoe UI',system-ui,sans-serif;fill:#1b2a33}.s{color:#566771;font-size:14px}
@media print{body{padding:0}h2{break-after:avoid}svg,table{break-inside:avoid}}"""
W = 820
BLUE, DARK, RUST = "#38a3d6", "#0d4f7c", "#b8452b"


def num(x, d=0):
    return "–" if x is None or not np.isfinite(x) else "{:,.{}f}".format(x, d)


def sig(x):
    """Flow with a sensible number of digits."""
    return num(x, 0 if x >= 20 else 1 if x >= 2 else 2)


def table(head, rows):
    return "<table><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % h for h in head), "".join(
        "<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows))


def _axis(top, y0, h, unit):
    p = 10 ** math.floor(math.log10(top))
    st = next(s for s in (p / 5, p / 2, p, 2 * p) if top / s <= 6)
    s, i = "", 0
    while i * st <= top * 1.001:
        y = y0 - i * st / top * h
        s += "<line x1='52' x2='%d' y1='%.1f' y2='%.1f' stroke='#dbe3e7'/><text x='46' y='%.1f' text-anchor='end'>%s</text>" % (
            W, y, y, y + 4, num(i * st, 0 if st >= 1 else 1 if st >= .1 else 2))
        i += 1
    return s + "<text x='4' y='12'>%s</text>" % unit


def _svg(s, h, label):
    return "<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>%s</svg>" % (W, h, html.escape(label), s)


def hydro_chart(rows):
    show = [r for r in rows if r["years"] in (2, 10, 50)] or rows[:3]
    top = max(r["q"].max() for r in show) * 1.08
    big = show[-1]["q"]
    on = np.flatnonzero(big > big.max() * .02)
    a, b = max(0, on[0] - 10), min(len(big), on[-1] + 20)
    y0, h = 225, 200
    X = lambda i: 56 + (i - a) / float(b - a) * (W - 70)                     # noqa: E731
    s = _axis(top, y0, h, "m³/s")
    for n, (r, col) in enumerate(zip(show, (BLUE, DARK, RUST))):
        q = r["q"][a:b]
        s += "<polyline points='%s' fill='none' stroke='%s' stroke-width='2.5'/>" % (
            " ".join("%.1f,%.1f" % (X(a + i), y0 - v / top * h) for i, v in enumerate(q)), col)
        ly = 44 + 24 * n
        s += ("<line x1='%d' x2='%d' y1='%d' y2='%d' stroke='%s' stroke-width='3'/><text x='%d' y='%d'>Once in %d years</text>"
              % (W - 170, W - 142, ly, ly, col, W - 134, ly + 4, r["years"]))
    hrs = (b - a) * DT
    st = next(v for v in (1, 2, 3, 4, 6, 12, 24) if hrs / v <= 10)
    for t in range(0, int(hrs) + 1, st):
        s += "<text x='%.1f' y='243' text-anchor='middle'>%d</text>" % (X(a + t / DT), t)
    return _svg(s + "<text x='56' y='260'>Hours</text>", 264, "Flow during the design storms")


def yield_chart(mean, dry):
    top, y0, h = max(mean.max(), .1) * 1.08, 225, 200
    b = (W - 60) / 12.0
    s = _axis(top, y0, h, "L/s")
    for i in range(12):
        x = 56 + i * b
        for v, dx, w, col in ((mean[i], 5, b / 2 - 6, BLUE), (dry[i], b / 2 + 1, b / 2 - 6, DARK)):
            s += "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s'/>" % (x + dx, y0 - v / top * h, w, v / top * h, col)
        s += "<text x='%.1f' y='243' text-anchor='middle'>%s</text>" % (x + b / 2, MONTHS[i])
    return _svg(s, 250, "Average flow in each month")


def sketch(site):
    """Plan of the catchment, from the site file."""
    ring = [np.array(r) for r in site["outline"]]
    allp = np.vstack(ring)
    kx = math.cos(math.radians(allp[:, 1].mean()))
    lo, hi = allp.min(0), allp.max(0)
    size = max((hi[0] - lo[0]) * kx, hi[1] - lo[1])
    S = 380.0
    P = lambda a: " ".join("%.1f,%.1f" % (10 + (x - lo[0]) * kx / size * S, 10 + (hi[1] - y) / size * S) for x, y in a)   # noqa: E731
    w, h = (hi[0] - lo[0]) * kx / size * S + 20, (hi[1] - lo[1]) / size * S + 50
    s = "".join("<polygon points='%s' fill='#dfeedd' stroke='#3f6b3a' stroke-width='2'/>" % P(r) for r in ring)
    s += "".join("<polyline points='%s' fill='none' stroke='%s' stroke-width='2'/>" % (P(r), BLUE) for r in site["streams"])
    s += "<polyline points='%s' fill='none' stroke='%s' stroke-width='2' stroke-dasharray='6 4'/>" % (P(site["path"]), RUST)
    x, y = P([(site["lon"], site["lat"])]).split(",")
    s += "<circle cx='%s' cy='%s' r='6' fill='%s' stroke='#fff' stroke-width='2'/>" % (x, y, RUST)
    m = size * 111320
    bar = next(v for v in (20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50) if v <= m / 2.5 or v == 50)
    s += "<path d='M12 %.1fh%.1f' stroke='#1b2a33' stroke-width='4'/><text x='12' y='%.1f'>%s</text>" % (
        h - 22, bar / m * S, h - 4, "%g km" % (bar / 1000.0) if bar >= 1000 else "%d m" % bar)
    return "<svg viewBox='0 0 %.0f %.0f' style='width:%.0fpx' role='img' aria-label='Plan of the catchment'>%s</svg>" % (max(w, 120), h, max(w, 120), s)


def report(site, F, shares, group, opts, y):
    """opts: wet, shape, bottom, to24, cn_given. y: None or dict with years, rain, flow (years x 12, mm), hold."""
    A, rows, b = site["area_km2"], F["rows"], []
    mid = next((r for r in rows if r["years"] == 10), rows[0])
    b.append("<p class='note'><b>Provisional.</b> These flows are calculated, not measured, and there are few flow records from "
             "small valleys in Sierra Leone to check them against. Design for the high value where failure would put people, "
             "homes or a road at risk, and ask people nearby how high past floods have come.</p>")
    b.append("<div class='big'><span><b>%s km²</b>catchment</span><span><b>%s m³/s</b>peak flow, once in %d years</span>"
             "<span><b>%s to %s m³/s</b>low to high for that flow</span></div>" % (
                 num(A, 2), sig(mid["peak"]), mid["years"], sig(mid["low"]), sig(mid["high"])))
    b.append("<h2>The catchment</h2><div class='two'><div>%s<p class='s'>Dot: outlet. Dashed: longest flow path.</p></div>" % sketch(site))
    b.append(table(["", ""], [
        ["Area", "%s km² (%s ha)" % (num(A, 2), num(A * 100))], ["Outlet", "%.5f, %.5f" % (site["lat"], site["lon"])],
        ["Longest flow path", "%s km" % num(site["path_m"] / 1000, 2)], ["Drop along it", "%s m" % num(site["drop_m"])],
        ["Slope of the path", "%s%%" % num(100 * site["path_slope"], 2)], ["Average land slope", "%s%%" % num(100 * site["mean_slope"], 1)],
        ["Highest ground", "%s m" % num(site["top_m"])], ["Outlet level", "%s m" % num(site["outlet_m"])]]) + "</div>")
    b.append("<h2>Design flows</h2>")
    b.append(table(["Once in", "Rain in 1 day (mm)", "Runoff (mm)", "Volume (m³)", "Low (m³/s)", "Peak flow (m³/s)", "High (m³/s)"], [
        ["%d years" % r["years"], num(r["day_mm"]), num(r["runoff_mm"]), num(round(r["volume_m3"], -3)), sig(r["low"]), "<b>%s</b>" % sig(r["peak"]),
         sig(r["high"])] for r in rows]))
    b.append("<p class='s'>Low: steady rain on soil of average wetness. High: a squall on wet soil, with water arriving as fast as "
             "either formula gives. The range does not include errors in the rainfall. It also leaves out storage behind bunds, which lowers the peak.</p>")
    b.append(hydro_chart(rows))
    b.append("<h2>What went in</h2>")
    r2 = [["Curve number, average wetness", num(F["cn2"], 1)], ["Curve number, wet soil", num(F["cn3"], 1)],
          ["Curve number used for the peak flow", num(F["cn"], 1)], ["Time of concentration", "%s hours" % num(F["tc"], 1)],
          ["Fastest time, for the high value", "%s hours" % num(F["tc_fast"], 1)], ["Storm shape", SHAPES[opts["shape"]]],
          ["Valley", BOTTOMS[opts["bottom"]]], ["24-hour rain ÷ 1-day rain", num(opts["to24"], 2)]]
    if not opts["cn_given"]:
        r2.append(["Soil group", GROUPS[group]])
        r2 += [[n, "%g%%" % shares[k]] for k, n, _ in COVERS if shares[k]]
    b.append(table(["", ""], r2))
    if A > 50 or A < .1:
        b.append("<p class='note'>The method suits catchments of about 0.1 to 50 km². Get another estimate for this one.</p>")
    if y:
        q = y["flow"] * A * 1000 / (np.array(DAYS) * 86400) * 1000                                    # L/s
        mean, dry = q.mean(0), np.percentile(q, 20, 0)
        P, Q = y["rain"].mean(0), y["flow"].mean(0)
        b.append("<h2>Water through the year</h2><p>Average flow leaving the valley. Light bars are the average of %d years, dark bars "
                 "the 1-in-5 dry year.</p>%s" % (len(y["years"]), yield_chart(mean, dry)))
        b.append(table([""] + MONTHS, [["Rain (mm)"] + [num(v) for v in P], ["Flow (mm)"] + [num(v) for v in Q],
                                       ["Average (L/s)"] + [sig(v) if v >= .05 else "0" for v in mean],
                                       ["Dry year (L/s)"] + [sig(v) if v >= .05 else "0" for v in dry]]))
        b.append("<p>Over the year about %s%% of the rain leaves as flow, %s m³. December to April carries %s%% of it.</p>" % (
            num(100 * Q.sum() / P.sum()), num(round(Q.sum() * A * 1000, -4)), num(100 * (Q[:4].sum() + Q[11]) / Q.sum())))
        b.append("<p class='note'>The dry-season flows are the least certain numbers here. Many small valleys dry up. Measure the flow in "
                 "February to April before planning a dry-season crop.</p>")
        b.append("<p class='s'>A monthly balance of rain, evaporation (%s mm a year) and %g mm of soil storage. Each month %g%% of the "
                 "water in the ground is held over to the next. Not included: water used or stored in the valley.</p>" % (
                     num(sum(y["et0"])), y["soil"], 100 * y["hold"]))
    b.append("<p class='s'>A planning aid. Have designs reviewed locally before building. Peak flow: curve number and unit hydrograph "
             "method of the US Natural Resources Conservation Service.</p>")
    t = "Catchment and design flow"
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>%s</title><style>%s</style></head><body><h1>%s</h1>"
            "<p class='s'>%s</p>%s</body></html>" % (t, CSS, t, html.escape(site.get("name") or ""), "".join(b)))


def write_flows(path, F):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["return_period_years", "rain_1day_mm", "rain_24h_mm", "runoff_mm", "volume_m3", "low_m3s", "peak_m3s", "high_m3s"])
        for r in F["rows"]:
            w.writerow([r["years"]] + ["%.1f" % r[k] for k in ("day_mm", "p24", "runoff_mm")] + ["%.0f" % r["volume_m3"]]
                       + ["%.3f" % r[k] for k in ("low", "peak", "high")])
