# -*- coding: utf-8 -*-
"""HTML reports with drawn-in SVG charts. No QGIS."""
import csv
import html
import math

import numpy as np

from . import rain
from .rain import MONTHS, RETURN_PERIODS, day_text

CSS = """body{font:16px/1.5 'Segoe UI',system-ui,sans-serif;color:#1b2a33;max-width:900px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:0}h2{font-size:20px;margin:32px 0 6px;color:#0d4f7c}p{margin:6px 0;max-width:72ch}
table{border-collapse:collapse;margin:10px 0;font-size:15px}td,th{padding:5px 12px;border-bottom:1px solid #cfd8dd;text-align:right}
td:first-child,th:first-child{text-align:left}th{background:#eaf2f7}.note{background:#fff1cf;padding:10px 14px;border-radius:4px}
.big{display:flex;flex-wrap:wrap;gap:10px 36px;margin:14px 0}.big b{display:block;font-size:26px;color:#0d4f7c;line-height:1.2}
svg{max-width:100%;height:auto}svg text{font:12px 'Segoe UI',system-ui,sans-serif;fill:#1b2a33}small,.s{color:#566771;font-size:14px}
@media print{body{padding:0}h2{break-after:avoid}svg,table{break-inside:avoid}}"""
W, H = 820, 260
BLUE, DARK, RUST = "#38a3d6", "#0d4f7c", "#b8452b"


def n0(x):
    return "–" if x is None or not np.isfinite(x) else "{:,.0f}".format(x)


def table(head, rows):
    return "<table><tr>%s</tr>%s</table>" % (
        "".join("<th>%s</th>" % h for h in head),
        "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows))


def page(title, place, body):
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>%s</title><style>%s</style></head>"
            "<body><h1>%s</h1><p class='s'>%s</p>%s</body></html>"
            % (html.escape(title), CSS, html.escape(title), html.escape(place), body))


def _step(top):
    p = 10 ** math.floor(math.log10(max(top, 1)))
    return next(s for s in (p / 5, p / 2, p, 2 * p) if top / s <= 6)


def _axis(top, y0, h, unit="mm"):
    s, v, st = "", 0.0, _step(top)
    while v <= top * 1.001:
        y = y0 - v / top * h
        s += ("<line x1='48' x2='%d' y1='%.1f' y2='%.1f' stroke='#dbe3e7'/><text x='42' y='%.1f' text-anchor='end'>%s</text>"
              % (W, y, y, y + 4, n0(v)))
        v += st
    return s + "<text x='4' y='12'>%s</text>" % unit


def _svg(s, h=H, label=""):
    return "<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>%s</svg>" % (W, h, html.escape(label), s)


def month_chart(s):
    top, y0, h = float(np.nanmax(s["wet"])) * 1.05 or 1.0, 225, 200
    b = (W - 56) / 12.0
    out = _axis(top, y0, h)
    for i in range(12):
        x = 52 + i * b
        q = lambda v: y0 - v / top * h                                       # noqa: E731
        out += "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s'/>" % (
            x + 5, q(s["mean"][i]), b - 10, y0 - q(s["mean"][i]), BLUE)
        c = x + b / 2
        out += ("<path d='M%.1f %.1fV%.1fM%.1f %.1fh12M%.1f %.1fh12' stroke='%s' stroke-width='2' fill='none'/>"
                % (c, q(s["dry"][i]), q(s["wet"][i]), c - 6, q(s["dry"][i]), c - 6, q(s["wet"][i]), DARK))
        out += "<text x='%.1f' y='243' text-anchor='middle'>%s</text>" % (c, MONTHS[i])
    return _svg(out, 250, "Average rainfall in each month")


def year_chart(years, ann, mean):
    top, y0, h = float(ann.max()) * 1.05, 225, 200
    b = (W - 56) / float(len(years))
    out = _axis(top, y0, h)
    every = max(1, int(math.ceil(44 / b)))
    for i, y in enumerate(years):
        hh = ann[i] / top * h
        out += "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s'/>" % (
            52 + i * b + 1, y0 - hh, max(b - 2, 1), hh, BLUE)
        if i % every == 0:
            out += "<text x='%.1f' y='243' text-anchor='middle'>%d</text>" % (52 + (i + .5) * b, y)
    y = y0 - mean / top * h
    out += "<line x1='48' x2='%d' y1='%.1f' y2='%.1f' stroke='%s' stroke-width='2' stroke-dasharray='6 4'/>" % (W, y, y, RUST)
    return _svg(out, 250, "Rainfall in each year")


def storm_chart(st, fit):
    """Largest day of each year against its return period, with the fitted line."""
    from .rain import FITS
    x = np.sort(st["max"])[::-1]
    T = (len(x) + 0.12) / (np.arange(1, len(x) + 1) - 0.44)                  # Gringorten
    ts = np.geomspace(1.2, 100, 60)
    fitv = FITS[fit](st["max"], ts)
    top = max(x.max(), st["high"].max(), fitv.max()) * 1.05
    y0, h = 225, 200
    red = lambda t: -np.log(-np.log(1 - 1 / np.asarray(t, float)))           # noqa: E731
    lo, hi = float(red(1.02)), float(red(100))
    X = lambda t: 52 + (float(red(t)) - lo) / (hi - lo) * (W - 70)           # noqa: E731
    Y = lambda v: y0 - max(v, 0) / top * h                                   # noqa: E731
    out = _axis(top, y0, h)
    band = [(X(t), Y(v)) for t, v in zip(RETURN_PERIODS, st["high"])] + \
           [(X(t), Y(v)) for t, v in list(zip(RETURN_PERIODS, st["low"]))[::-1]]
    out += "<polygon points='%s' fill='%s' opacity='.2'/>" % (" ".join("%.1f,%.1f" % p for p in band), BLUE)
    out += "<polyline points='%s' fill='none' stroke='%s' stroke-width='2.5'/>" % (
        " ".join("%.1f,%.1f" % (X(t), Y(v)) for t, v in zip(ts, fitv)), DARK)
    for t, v in zip(T, x):
        if 1.02 < t <= 100:
            out += "<circle cx='%.1f' cy='%.1f' r='3.5' fill='%s'/>" % (X(t), Y(v), RUST)
    for t in RETURN_PERIODS:
        out += "<text x='%.1f' y='243' text-anchor='middle'>%d</text>" % (min(X(t), W - 12), t)
    out += "<text x='52' y='258'>Return period (years)</text>"
    return _svg(out, 262, "Largest one-day rainfall and the fitted line")


SOURCES = ["Satellite (CHIRPS), not corrected", "Satellite (CHIRPS), corrected with a rain gauge", "Rain gauge"]


def rainfall_report(place, rec, years, s, seas, st, fit, margin, wet, source, start_mm, spell):
    b = []
    missing = 100.0 * (1 - np.isfinite(rec.mm).mean())
    b.append("<p>%s. Daily record from %s to %s, %d full years used%s.</p>" % (
        SOURCES[source], rec.start, rec.end, len(years),
        ", %.1f%% of days missing" % missing if missing > 0.05 else ""))
    if source == 0:
        b.append("<p class='note'><b>Provisional.</b> This is a satellite estimate that has not been checked against a "
                 "local rain gauge. Averages over a month or a year are usually more reliable than single days. Its daily "
                 "amounts are 5-day totals divided among the days, so heavy storms, dry spells and the number of rain days "
                 "are the least certain results.</p>")
    b.append("<div class='big'><span><b>%s mm</b>average year</span><span><b>%s mm</b>dry year, 1 in 5</span>"
             "<span><b>%s mm</b>wet year, 1 in 5</span><span><b>%s</b>days a year with %g mm or more</span></div>" % (
                 n0(s["annual_mean"]), n0(s["annual_dry"][5]), n0(s["annual_wet"][5]), n0(s["wet_days"].mean()), wet))
    b.append("<h2>Rainfall by month</h2><p>Bars are averages. The lines run from the 1-in-5 dry month to the 1-in-5 wet "
             "month.</p>" + month_chart(s))
    b.append(table(["mm"] + MONTHS, [["Average"] + [n0(v) for v in s["mean"]], ["Dry, 1 in 5"] + [n0(v) for v in s["dry"]],
                                     ["Wet, 1 in 5"] + [n0(v) for v in s["wet"]]]))
    b.append("<h2>Rainfall by year</h2><p>The dashed line is the average.</p>" + year_chart(years, s["annual"], s["annual_mean"]))
    # season
    got = [x for x in seas if x["start"] is not None]
    b.append("<h2>The rainy season</h2>")
    if len(got) < 5:
        b.append("<p>A clear start to the rains was found in only %d years, so no season is given.</p>" % len(got))
    else:
        sd, ed = np.array([x["start"] for x in got]), np.array([x["end"] for x in got])
        q = lambda v, p: day_text(np.percentile(v, p))                       # noqa: E731
        ln = ed - sd
        b.append(table(["", "Early or short, 1 in 5", "Middle", "Late or long, 1 in 5"], [
            ["Start of the rains", q(sd, 20), q(sd, 50), q(sd, 80)], ["End of the rains", q(ed, 20), q(ed, 50), q(ed, 80)],
            ["Length (days)", n0(np.percentile(ln, 20)), n0(np.median(ln)), n0(np.percentile(ln, 80))]]))
        early = np.array([x["early"] for x in got])
        b.append("<p>In the 2 months after the start, the longest dry spell is typically %s days. It reached 7 days or more "
                 "in %.0f%% of years.</p>" % (n0(np.median(early)), 100.0 * (early >= 7).mean()))
        b.append("<p class='s'>Start: the first day from 1 March when 3 days bring %g mm or more, with no dry spell over %d "
                 "days in the 30 days after. End: the last rain after 1 October before 20 days with less than 20 mm. A dry "
                 "day has less than %g mm.%s</p>" % (start_mm, spell, wet, "" if len(got) == len(seas) else
                                                      " No start was found in %d years." % (len(seas) - len(got))))
    # storms
    b.append("<h2>Design storms</h2>")
    if st is None:
        b.append("<p>Design storms need at least 10 full years of record. This one has %d.</p>" % len(years))
    else:
        b.append("<p>Rain in mm to design for. %s</p>" % (
            "A safety margin of %g%% has been added." % (margin * 100) if margin else "No safety margin has been added."))
        head = ["Once in"] + ["%d years" % t for t in RETURN_PERIODS]
        lab = lambda d: "%d day%s" % (d, "" if d == 1 else "s")              # noqa: E731
        b.append(table(head, [[lab(x["days"])] + ["<b>%s</b>" % n0(v) for v in x["design"]] for x in st]))
        b.append("<h2>How sure is the 1-day storm?</h2>" + storm_chart(st[0], fit))
        b.append("<p>Dots are the largest day of each year. The line is the fitted %s curve and the shaded band its 90%% range, "
                 "both without the margin.</p>" % fit)
        o = "GEV" if fit == "Gumbel" else "Gumbel"
        b.append(table(head, [["%s fit" % fit] + [n0(v) for v in st[0]["mm"]],
                              ["90% range"] + ["%s–%s" % (n0(p), n0(q)) for p, q in zip(st[0]["low"], st[0]["high"])],
                              ["%s fit, to compare" % o] + [n0(v) for v in st[0]["other"]]]))
        if len(years) < 50:
            b.append("<p>With %d years of record, storms rarer than about once in %d years are extrapolated. Treat them with "
                     "care.</p>" % (len(years), 2 * len(years) if len(years) < 25 else 50))
        b.append("<p class='s'>The band shows only the uncertainty from the length of the record. It does not include errors "
                 "in the satellite estimate or the gauge. A 1-day amount is for a calendar day; the largest amount in any 24 "
                 "hours is usually about 13% more.</p>")
    b.append("<p class='s'>A planning aid. Have designs reviewed locally before building. %s</p>" % (
        "Rainfall: CHIRPS version 2, Climate Hazards Center, University of California, Santa Barbara, through ClimateSERV."
        if source < 2 else ""))
    return page("Rainfall and design storms", place, "".join(b))


def compare_report(place, c):
    f, b = c["factor"], []
    pct = 100 * (1 / c["overall"] - 1)
    b.append("<p>The two records share %s days, from %s to %s.</p>" % (n0(c["days"]), c["from"], c["to"]))
    b.append("<div class='big'><span><b>%+.0f%%</b>satellite total against the gauge</span><span><b>%s</b>match of monthly "
             "totals (1 is perfect)</span><span><b>%s</b>largest day, gauge ÷ satellite</span></div>" % (
                 pct, "%.2f" % c["r"] if np.isfinite(c["r"]) else "–", "%.2f" % c["heavy"] if np.isfinite(c["heavy"]) else "–"))
    if c["days"] < 3 * 365:
        b.append("<p class='note'>Less than 3 years are shared. The correction may not hold in other years.</p>")
    if np.isfinite(c["heavy"]):
        b.append("<h2>Heavy rain</h2><p>Over %d shared years, the largest day of the year averages %s mm at the gauge and %s mm "
                 "from the satellite. " % (c["heavy_years"], n0(c["max_gauge"].mean()), n0(c["max_sat"].mean())))
        after = c["heavy_after"]
        if after > 1.05:
            b.append("The monthly correction does not fully fix this. Use a safety margin of about <b>%d%%</b> for design storms "
                     "from the corrected record.</p>" % (5 * math.ceil((after - 1) * 20)))
        else:
            b.append("The monthly correction is enough for the largest days.</p>")
        b.append("<p class='s'>A gauge measures one spot and the satellite averages about 5 × 5 km, so the gauge is expected "
                 "to show heavier single days.</p>")
    else:
        b.append("<h2>Heavy rain</h2><p>At least 3 nearly complete shared years are needed to compare the largest days.</p>")
    b.append("<h2>Correction by month</h2><p>The corrected record is the satellite amount times the factor for its month.</p>")
    b.append(table(["Month", "Gauge (mm)", "Satellite (mm)", "Years shared", "Factor"], [
        [MONTHS[i], n0(c["gauge_month"][i]), n0(c["sat_month"][i]), c["years_month"][i], "%.2f" % f[i]] for i in range(12)]))
    b.append("<p class='s'>Totals over the shared days. Where there is little rain to go by, the factor is drawn towards the "
             "overall one (%.2f). Factors are kept between 0.4 and 2.5.</p>" % c["overall"])
    b.append("<h2>Rain days</h2><p>The gauge has about %s days a year with rain and the satellite %s. The correction does not "
             "change this.</p>" % (n0(c["wet_gauge"]), n0(c["wet_sat"])))
    if len(c["points"]):
        top = float(c["points"].max()) * 1.05 or 1.0
        S = 300
        g = "<rect x='50' y='10' width='%d' height='%d' fill='#f4f8fa'/><line x1='50' y1='%d' x2='%d' y2='10' stroke='#7b8b94' stroke-dasharray='5 4'/>" % (S, S, S + 10, S + 50)
        for x, y in c["points"]:
            g += "<circle cx='%.1f' cy='%.1f' r='4' fill='%s' opacity='.75'/>" % (50 + x / top * S, 10 + S - y / top * S, DARK)
        for v in (0, _step(top) * int(top / _step(top))):
            g += "<text x='%.1f' y='%d' text-anchor='middle'>%s</text><text x='44' y='%.1f' text-anchor='end'>%s</text>" % (
                50 + v / top * S, S + 26, n0(v), 14 + S - v / top * S, n0(v))
        g += "<text x='%d' y='%d'>Dots on the dashed line would match exactly.</text><text x='50' y='%d'>Satellite, mm in a month</text><text x='%d' y='24'>Gauge, mm in a month (up)</text>" % (S + 66, S, S + 44, S + 66)
        b.append("<h2>Month by month</h2>" + _svg(g, S + 50, "Gauge against satellite monthly totals"))
    return page("Satellite rainfall against a rain gauge", place, "".join(b))


def write_storms(path, st, margin):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["days", "return_period_years", "fitted_mm", "low_90_mm", "high_90_mm", "margin_percent", "design_mm"])
        for x in st:
            for i, t in enumerate(RETURN_PERIODS):
                w.writerow([x["days"], t] + ["%.1f" % v for v in (x["mm"][i], x["low"][i], x["high"][i], margin * 100, x["design"][i])])


def write_months(path, years, s):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["year"] + MONTHS + ["total"])
        for i, y in enumerate(years):
            w.writerow([y] + ["%.1f" % v if np.isfinite(v) else "" for v in s["monthly"][i]] + ["%.1f" % s["annual"][i]])
        w.writerow(["average"] + ["%.1f" % v for v in s["mean"]] + ["%.1f" % s["annual_mean"]])


# ------------------------------------------------- weather for crop models

def numbers(d, et):
    """Averages of a weather record, the same ones as in the Climate Projections plugin."""
    r, ys = d.record(), d.years()
    s, q = rain.summary(r, ys), rain.season(r, ys)
    ok = [x for x in q if x["start"] is not None]
    mean = lambda k: float(np.mean([x[k] for x in ok])) if ok else math.nan                   # noqa: E731
    by = lambda a: [float(a[d.month == m].sum() / len(ys)) for m in range(1, 13)]             # noqa: E731
    avg = lambda a: [float(a[d.month == m].mean()) for m in range(1, 13)]                     # noqa: E731
    return {"rain": s["annual_mean"], "dry_year": s["annual_dry"][5], "wet_days": float(s["wet_days"].mean()),
            "max1": float(rain.annual_max(r, ys, 1).mean()), "temp": float(((d.v["tmin"] + d.v["tmax"]) / 2).mean()),
            "tmax": float(d.v["tmax"].mean()), "tmin": float(d.v["tmin"].mean()), "eto": float(et.sum() / len(ys)),
            "start": mean("start"), "length": mean("end") - mean("start"), "dry": mean("longest"),
            "m_rain": by(d.v["rain"]), "m_eto": by(et), "m_tmin": avg(d.v["tmin"]), "m_tmax": avg(d.v["tmax"]), "m_srad": avg(d.v["srad"])}


def balance_chart(n):
    """Rain as bars and ETo as a line, for each month."""
    top, y0, h, b = max(n["m_rain"] + n["m_eto"]) * 1.05 or 1.0, 225, 200, (W - 56) / 12.0
    out, line = _axis(top, y0, h), []
    for i in range(12):
        x, v = 52 + i * b, n["m_rain"][i] / top * h
        out += "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s'/><text x='%.1f' y='243' text-anchor='middle'>%s</text>" % (
            x + 5, y0 - v, b - 10, v, BLUE, x + b / 2, MONTHS[i])
        line.append("%.1f,%.1f" % (x + b / 2, y0 - n["m_eto"][i] / top * h))
    return _svg(out + "<polyline points='%s' fill='none' stroke='%s' stroke-width='3'/>" % (" ".join(line), RUST), 250, "Rain and ETo in each month")


def weather_report(place, lon, lat, elev, d, n, source, nasa, notes, files):
    b = ["<p>Daily weather from %d to %d, %d years without gaps. Rain: %s. Temperature, sun, humidity and wind: %s.</p>" % (
        d.year[0], d.year[-1], len(d.years()), SOURCES[source][:1].lower() + SOURCES[source][1:], "NASA POWER" if nasa else "your weather file")]
    if source == 0:
        b.append("<p class='note'><b>The rain has not been checked against a gauge.</b> Satellite rain is least certain for single days and dry "
                 "spells, and crop models react to both. Use tool 2 first if there is a gauge nearby.</p>")
    b.append("<div class='big'><span><b>%s mm</b>rain a year</span><span><b>%s mm</b>ETo a year</span><span><b>%.1f °C</b>average temperature</span>"
             "<span><b>%s</b>rain days a year</span></div>" % (n0(n["rain"]), n0(n["eto"]), n["temp"], n0(n["wet_days"])))
    b.append("<h2>Rain and crop water demand by month</h2><p>Bars are rain. The line is reference evapotranspiration (ETo), the water a "
             "short green crop uses.</p>" + balance_chart(n))
    f1 = lambda v: "%.1f" % v                                                                 # noqa: E731
    b.append(table([""] + MONTHS, [["Rain (mm)"] + [n0(v) for v in n["m_rain"]], ["ETo (mm)"] + [n0(v) for v in n["m_eto"]],
                                   ["Highest (°C)"] + [f1(v) for v in n["m_tmax"]], ["Lowest (°C)"] + [f1(v) for v in n["m_tmin"]],
                                   ["Sun (MJ/m²)"] + [f1(v) for v in n["m_srad"]]]))
    b.append("<h2>Files</h2><ul>%s</ul>" % "".join("<li><b>%s</b>: %s</li>" % f for f in files))
    if notes:
        b.append("<h2>Notes on the data</h2><ul>%s</ul>" % "".join("<li>%s</li>" % html.escape(t) for t in notes))
    b.append("<p class='s'>ETo: FAO 56 Penman-Monteith, at %g m. %sCO₂: measured to 2014, then the SSP2-4.5 scenario (Meinshausen and others, "
             "2020). A planning aid.</p>" % (elev, "NASA POWER covers about 55 km for temperature, humidity and wind, and 110 km for sun, so hills and "
                                             "the coast are smoothed out. " if nasa else ""))
    return page("Weather for crop models", "%s (%.4f, %.4f)" % (place, lat, lon), "".join(b))


def write_summary(path, n):
    """The columns of climate_summary.csv from the Climate Projections plugin, so the rows can be put together."""
    ab = ["rain", "dry_year", "wet_days", "max1", "tmin", "tmax", "temp", "eto", "start", "length", "dry"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "scenario", "rain_mm", "rain_1in5_dry_mm", "rain_days", "wettest_day_mm", "tmin_c", "tmax_c", "tmean_c", "eto_mm",
                    "start_day_of_year", "season_days", "longest_dry_spell_days", "rain_change_pct", "temp_change_c", "eto_change_pct"])
        w.writerow(["observed", "past"] + ["" if not np.isfinite(n[k]) else "%.1f" % (n[k] + (k == "start")) for k in ab] + [""] * 3)
