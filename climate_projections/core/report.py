# -*- coding: utf-8 -*-
"""Summary numbers and the HTML report. No QGIS."""
import csv
import html
import math

import numpy as np

from . import rain
from .crop import SSP, changes
from .rain import MONTHS, day_text

CSS = """body{font:16px/1.5 'Segoe UI',system-ui,sans-serif;color:#1b2a33;max-width:900px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:0}h2{font-size:20px;margin:32px 0 6px;color:#0d4f7c}p{margin:6px 0;max-width:72ch}
table{border-collapse:collapse;margin:10px 0;font-size:15px}td,th{padding:5px 11px;border-bottom:1px solid #cfd8dd;text-align:right}
td:first-child,th:first-child{text-align:left;white-space:nowrap}th{background:#eaf2f7}.note{background:#fff1cf;padding:10px 14px;border-radius:4px}
.t{overflow-x:auto}svg{max-width:100%;height:auto}svg text{font:12px 'Segoe UI',system-ui,sans-serif;fill:#1b2a33}.s{color:#566771;font-size:14px}
@media print{body{padding:0}h2{break-after:avoid}svg,table{break-inside:avoid}}"""
W = 820
COL = {"historical": "#8a9aa3", "ssp126": "#38a3d6", "ssp245": "#0d4f7c", "ssp370": "#d98a1f", "ssp585": "#b8452b"}


def numbers(d, et):
    """Averages of one run."""
    r, ys = d.record(), d.years()
    s = rain.summary(r, ys)
    q = rain.season(r, ys)
    ok = [x for x in q if x["start"] is not None]
    mean = lambda k: float(np.mean([x[k] for x in ok])) if ok else math.nan                   # noqa: E731
    return {"rain": s["annual_mean"], "month": s["mean"], "dry_year": s["annual_dry"][5], "wet_days": float(s["wet_days"].mean()),
            "max1": float(rain.annual_max(r, ys, 1).mean()), "temp": float(((d.v["tmin"] + d.v["tmax"]) / 2).mean()),
            "tmax": float(d.v["tmax"].mean()), "tmin": float(d.v["tmin"].mean()), "eto": float(et.sum() / len(ys)),
            "start": mean("start"), "end": mean("end"), "length": mean("end") - mean("start"), "dry": mean("longest"),
            "none": len(q) - len(ok)}


def table(head, rows):
    return "<div class='t'><table><tr>%s</tr>%s</table></div>" % (
        "".join("<th>%s</th>" % h for h in head), "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows))


def _sg(x, n=0, unit=""):
    if x is None or not np.isfinite(x):
        return "–"
    t = "%.*f" % (n, abs(x))
    return ("+" if x > 0 else "−") + t + unit if float(t) else t + unit


def _svg(s, h, label):
    return "<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>%s</svg>" % (W, h, html.escape(label), s)


def _ticks(lo, hi):
    span = max(hi - lo, 1e-6)
    p = 10 ** math.floor(math.log10(span))
    st = next(s for s in (p / 5, p / 2, p, 2 * p, 5 * p) if span / s <= 7)
    a = math.floor(lo / st) * st
    return [a + i * st for i in range(int(math.ceil((hi - a) / st)) + 1)], st


def dots(ch, key, unit, n, label):
    """One row for each scenario, one dot for each climate model, a bar at the median."""
    vals = [c[key] for s in ch.values() for c in s.values() if np.isfinite(c[key])]
    if not vals:
        return ""
    t, st = _ticks(min(0, min(vals)), max(0, max(vals)))
    lo, hi = t[0], t[-1]
    X = lambda v: 90 + (v - lo) / (hi - lo) * (W - 130)                                       # noqa: E731
    h = 34 * len(ch) + 34
    s = ""
    for v in t:
        zero = abs(v) < st / 1e3
        s += "<line x1='%.1f' x2='%.1f' y1='6' y2='%d' stroke='%s' stroke-width='%s'/><text x='%.1f' y='%d' text-anchor='middle'>%s</text>" % (
            X(v), X(v), h - 24, "#1b2a33" if zero else "#dbe3e7", "1.5" if zero else "1", X(v), h - 6,
            "0" if zero else _sg(v, max(0, -int(math.floor(math.log10(st)))) if st < 1 else 0, unit))
    for i, (sc, by) in enumerate(ch.items()):
        y = 24 + 34 * i
        v = [c[key] for c in by.values() if np.isfinite(c[key])]
        s += "<text x='0' y='%d' style='font-weight:600'>%s</text>" % (y + 4, SSP[sc])
        for x in v:
            s += "<circle cx='%.1f' cy='%d' r='5.5' fill='%s' fill-opacity='.55'/>" % (X(x), y, COL[sc])
        if v:
            s += "<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='%s' stroke-width='3.5'/>" % (X(np.median(v)), X(np.median(v)), y - 12, y + 12, COL[sc])
    return _svg(s, h, label)


def months(lines, unit, label):
    """lines: [(name, colour, 12 values)]"""
    top = max(float(np.nanmax(v)) for _, _, v in lines) * 1.05
    t, st = _ticks(0, top)
    top, y0, h = max(top, t[-1]), 226, 200
    X = lambda i: 70 + i * (W - 100) / 11.0                                                   # noqa: E731
    s = "<text x='4' y='12'>%s</text>" % unit
    for v in t:
        y = y0 - v / top * h
        s += "<line x1='48' x2='%d' y1='%.1f' y2='%.1f' stroke='#dbe3e7'/><text x='42' y='%.1f' text-anchor='end'>%s</text>" % (W, y, y, y + 4, "{:,.0f}".format(v))
    for name, col, v in lines:
        s += "<polyline points='%s' fill='none' stroke='%s' stroke-width='2.5'%s/>" % (
            " ".join("%.1f,%.1f" % (X(i), y0 - x / top * h) for i, x in enumerate(v)), col, " stroke-dasharray='6 4'" if name == "Local record" else "")
    for i, m in enumerate(MONTHS):
        s += "<text x='%.1f' y='%d' text-anchor='middle'>%s</text>" % (X(i), y0 + 18, m)
    x = 70
    for name, col, _ in lines:
        s += "<line x1='%d' x2='%d' y1='266' y2='266' stroke='%s' stroke-width='3'%s/><text x='%d' y='270'>%s</text>" % (
            x, x + 24, col, " stroke-dasharray='6 4'" if name == "Local record" else "", x + 30, name)
        x += 60 + 8 * len(name)
    return _svg(s, 278, label)


def med(vals):
    v = [x for x in vals if np.isfinite(x)]
    return float(np.median(v)) if v else math.nan


KEYS = [("rain", "Rain in a year", 0, "%"), ("temp", "Average temperature", 1, " °C"), ("eto", "ETo in a year", 0, "%"),
        ("wet_days", "Rain days in a year", 0, ""), ("max1", "Wettest day of the year", 0, "%"),
        ("start", "Start of the rains (days, + later)", 0, ""), ("length", "Length of the rains (days)", 0, ""),
        ("dry", "Longest dry spell in the rains (days)", 0, "")]


def build(place, lon, lat, elev, base, future, runs, raw, local, fixed, span, notes, cell):
    """runs, raw: {scenario: {model: numbers}} after and before correction; local: numbers of the local record or None."""
    past = runs["historical"]
    sc = [s for s in ("ssp126", "ssp245", "ssp370", "ssp585") if s in runs]
    ch = {s: {m: changes(past[m], n) for m, n in runs[s].items()} for s in sc}
    models = list(past)
    b = ["<p>%d climate model%s. Past %d–%d, future %d–%d. NASA cell centre %.3f, %.3f, about 25 × 25 km. Elevation used: %.0f m.</p>" % (
        len(models), "" if len(models) == 1 else "s", base[0], base[1], future[0], future[1], cell[1], cell[0], elev)]
    b.append("<p class='note'><b>Not a forecast.</b> Each file is one possible run of the climate. Compare averages of the past and the "
             "future of the same climate model. No single year or day has a meaning of its own.%s</p>" % (
                 "" if len(models) >= 5 else " <b>With only %d climate model%s the range below is too narrow.</b> Use five or more." % (
                     len(models), "" if len(models) == 1 else "s")))
    if sc:
        b.append("<h2>What changes</h2><p>The middle climate model, with the lowest and highest in brackets.</p>")
        rows = []
        for k, name, n, u in KEYS:
            r = [name]
            for s in sc:
                v = [c[k] for c in ch[s].values() if np.isfinite(c[k])]
                r.append("–" if not v else "<b>%s</b> (%s to %s)" % (_sg(med(v), n, u), _sg(min(v), n, u), _sg(max(v), n, u)) if len(v) > 1 else "<b>%s</b>" % _sg(v[0], n, u))
            rows.append(r)
        b.append(table(["Change"] + [SSP[s] for s in sc], rows))
        for s in sc:
            v = [c["rain"] for c in ch[s].values() if np.isfinite(c["rain"])]
            up = sum(x > 0 for x in v)
            if len(v) > 1:
                b.append("<p>%s: more rain in %d of %d climate models, less in %d.</p>" % (SSP[s], up, len(v), len(v) - up))
        b.append("<h2>Rain in a year</h2><p class='s'>One dot for each climate model. The bar is the middle one.</p>" + dots(ch, "rain", "%", 0, "Change in yearly rain"))
        b.append("<h2>Average temperature</h2>" + dots(ch, "temp", "°", 1, "Change in average temperature"))
    b.append("<h2>Rain through the year</h2><p class='s'>Average of the climate models.</p>")
    avg = lambda by: np.mean([n["month"] for n in by.values()], 0)                            # noqa: E731
    lines = [("Past", COL["historical"], avg(past))] + [(SSP[s], COL[s], avg(runs[s])) for s in sc]
    if local is not None:
        lines.append(("Local record", "#1b2a33", local["month"]))
    b.append(months(lines, "mm", "Average rain in each month"))

    b.append("<h2>How well the past fits</h2>")
    f0 = lambda x: "–" if not np.isfinite(x) else "{:,.0f}".format(x)                          # noqa: E731
    row = lambda name, n: [name, f0(n["rain"]), f0(n["wet_days"]), f0(n["max1"]), "–" if not np.isfinite(n["start"]) else day_text(n["start"]),  # noqa: E731
                           "%.1f" % n["temp"] if np.isfinite(n["temp"]) else "–", f0(n["eto"])]
    head = ["Past %d–%d" % base, "Rain (mm)", "Rain days", "Wettest day (mm)", "Start of rains", "Temperature (°C)", "ETo (mm)"]
    if local is not None:
        b.append("<p>Corrected against the local record over %d full years between %d and %d: %s. The other columns keep NASA's own "
                 "correction.</p>" % (span[2], span[0], span[1], ", ".join({"rain": "rain", "tmin": "minimum temperature", "tmax": "maximum temperature"}[k] for k in fixed)))
        b.append(table(head, [row("<b>Local record</b>", local)] + [x for m in models for x in (
            row(html.escape(m) + ", as downloaded", raw["historical"][m]), row(html.escape(m) + ", corrected", past[m]))]))
        b.append("<p class='s'>The correction makes the past match the amounts in the record month by month. It does not change the order of wet and dry days, so the start of the rains can still differ. It cannot mend a climate model whose rains come for "
                 "the wrong reasons.</p>")
    else:
        b.append("<p class='note'><b>Not checked against local rain.</b> These values have only NASA's correction, to a coarse global record. Add a "
                 "rain gauge record, or a satellite record from the Rainfall and Design Storms plugin, to correct them.</p>")
        b.append(table(head, [row(html.escape(m), past[m]) for m in models]))

    if sc:
        b.append("<h2>Each climate model</h2>")
        b.append(table(["Climate model", "Scenario", "Rain (mm)", "Change", "Temperature", "ETo", "Start of rains", "Longest dry spell"], [
            [html.escape(m), SSP[s], f0(runs[s][m]["rain"]), _sg(ch[s][m]["rain"], 0, "%"), _sg(ch[s][m]["temp"], 1, " °C"),
             _sg(ch[s][m]["eto"], 0, "%"), _sg(ch[s][m]["start"], 0, " days"), _sg(ch[s][m]["dry"], 0, " days")]
            for m in models for s in sc if m in runs[s]]))
    if notes:
        b.append("<h2>Notes on the data</h2><ul>%s</ul>" % "".join("<li>%s</li>" % html.escape(n) for n in notes))
    b.append("<p class='s'>ETo: FAO 56 Penman-Monteith. Start of the rains: from 1 March, 20 mm in 3 days with no dry spell over 10 days in the next "
             "30. Rain day: 1 mm or more. Data: NASA NEX-GDDP-CMIP6 (Thrasher and others, 2022). CO₂: Meinshausen and others (2020). "
             "A planning aid.</p>")
    t = "Climate projections"
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>%s</title><style>%s</style></head>"
            "<body><h1>%s</h1><p class='s'>%s (%.4f, %.4f)</p>%s</body></html>" % (t, CSS, t, html.escape(place), lat, lon, "".join(b)))


def write_summary(path, runs):
    past = runs["historical"]
    ab = ["rain", "dry_year", "wet_days", "max1", "tmin", "tmax", "temp", "eto", "start", "length", "dry"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "scenario", "rain_mm", "rain_1in5_dry_mm", "rain_days", "wettest_day_mm", "tmin_c", "tmax_c", "tmean_c", "eto_mm",
                    "start_day_of_year", "season_days", "longest_dry_spell_days", "rain_change_pct", "temp_change_c", "eto_change_pct"])
        for s, by in runs.items():
            for m, n in by.items():
                c = changes(past[m], n)
                w.writerow([m, "past" if s == "historical" else s] + [
                    "" if not np.isfinite(n[k]) else "%.1f" % (n[k] + (k == "start")) for k in ab] +
                    ([""] * 3 if s == "historical" else ["%.1f" % c[k] for k in ("rain", "temp", "eto")]))
