# -*- coding: utf-8 -*-
"""HTML report and CSV files. No QGIS."""
import csv
import html
import math

import numpy as np

from .balance import CROPS, DATES, ENOUGH, MONTHS, date_name, season_days

CSS = """body{font:16px/1.5 'Segoe UI',system-ui,sans-serif;color:#1b2a33;max-width:940px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:0}h2{font-size:20px;margin:32px 0 6px;color:#0d4f7c}p{margin:6px 0;max-width:74ch}
table{border-collapse:collapse;margin:10px 0;font-size:15px}td,th{padding:5px 10px;border-bottom:1px solid #cfd8dd;text-align:right}
td:first-child,th:first-child{text-align:left}th{background:#eaf2f7}.t{overflow-x:auto}.heat td,.heat th{padding:5px 2px;text-align:center;font-size:13px;border:1px solid #fff;min-width:27px}
.heat td:first-child,.heat th:first-child{text-align:left;white-space:nowrap;padding-right:8px;font-size:14px}
.note{background:#fff1cf;padding:10px 14px;border-radius:4px;max-width:none}.bad{background:#f8dcd3}.ok{background:#e0f0d8}
.big{display:flex;flex-wrap:wrap;gap:10px 36px;margin:14px 0}.big b{display:block;font-size:26px;color:#0d4f7c;line-height:1.2}
svg{width:100%;height:auto;display:block}svg text{font:14px 'Segoe UI',system-ui,sans-serif;fill:#1b2a33}.s{color:#566771;font-size:14px}
.key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px}.key i{display:inline-block;width:14px;height:14px;margin-right:6px;vertical-align:-2px}
@media print{body{padding:0}h2{break-after:avoid}svg,tr{break-inside:avoid}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}"""
WET = [("Water standing", "#2b7fb8"), ("Soaked, little or no standing water", "#8fcbe8"), ("Drying", "#e9c46a"), ("Dry", "#b8703a")]
W = 900


def n0(v):
    return "–" if v is None or not math.isfinite(v) else "{:,.0f}".format(v)


def n1(v):
    return "–" if not math.isfinite(v) else "%.1f" % v


def ha_(v):
    return "–" if not math.isfinite(v) else "%.2f" % v if v < 1 else "%.1f" % v


def table(head, rows, cls=""):
    return "<div class='t'><table class='%s'><tr>%s</tr>%s</table></div>" % (
        cls, "".join("<th>%s</th>" % h for h in head), "".join("<tr>%s</tr>" % "".join(c if c.startswith("<td") else "<td>%s</td>" % c for c in r) for r in rows))


def note(text, kind=""):
    return "<p class='note %s'>%s</p>" % (kind, text)


def _svg(body, h, label):
    return "<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>%s</svg>" % (W, h, label, body)


def wet_chart(wet):
    b, h, out = (W - 60) / 12.0, 180, ""
    for v in (0, 50, 100):
        y = 10 + h * (1 - v / 100.0)
        out += "<path d='M50 %.1fH%d' stroke='#cfd8dd'/><text x='44' y='%.1f' text-anchor='end'>%d%%</text>" % (y, W - 8, y + 5, v)
    for m in range(12):
        y = 10.0 + h
        for j in range(4):
            d = wet[m, j] * h
            y -= d
            out += "<rect x='%.1f' y='%.2f' width='%.1f' height='%.2f' fill='%s'/>" % (54 + m * b, y, b - 6, d, WET[j][1])
        out += "<text x='%.1f' y='%d' text-anchor='middle'>%s</text>" % (54 + m * b + (b - 6) / 2, h + 30, MONTHS[m])
    return _svg(out, h + 38, "Share of days that the swamp is wet or dry, by month") + "<p class='key'>%s</p>" % "".join("<span><i style='background:%s'></i>%s</span>" % (c, n) for n, c in WET)


def flow_chart(mean, dry):
    top, h, b, out = max(mean.max(), 1e-6) * 1.08, 180, (W - 60) / 12.0, ""
    s = 10 ** math.floor(math.log10(top))
    s = next(s * k for k in (0.2, 0.5, 1, 2, 5) if top / (s * k) <= 5)
    v = 0
    while v <= top:
        y = 20 + h * (1 - v / top)
        out += "<path d='M50 %.1fH%d' stroke='#cfd8dd'/><text x='44' y='%.1f' text-anchor='end'>%g</text>" % (y, W - 8, y + 5, v)
        v = round(v + s, 9)
    for m in range(12):
        x = 54 + m * b
        for d, c, k in ((mean[m], "#38a2da", 0), (dry[m], "#b8452b", 1)):
            d = d / top * h
            out += "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s'/>" % (x + k * (b - 8) / 2, 20 + h - d, (b - 8) / 2 - 1, d, c)
        out += "<text x='%.1f' y='%d' text-anchor='middle'>%s</text>" % (x + (b - 8) / 2, h + 40, MONTHS[m])
    return _svg(out, h + 48, "Flow from the hills by month") + ("<p class='key'><span><i style='background:#38a2da'></i>Average</span><span><i style='background:#b8452b'></i>"
                                                               "Dry year, 1 in 5</span></p>")


def _cell(v, wet):
    if not math.isfinite(v):
        return "<td>–</td>"
    c = "#3f8f4f" if v >= .8 else "#a9d08e" if v >= .6 else "#ffe08a" if v >= .4 else "#f0a35e" if v >= .2 else "#d9694a"
    return "<td style='background:%s;color:%s'>%s%s</td>" % (c, "#fff" if v >= .8 else "#1b2a33", "%.0f" % (100 * v), "*" if wet else "")


def heat(R, rows):
    head = [""] + ["%s<br>%d" % (MONTHS[m - 1], d) for m, d in DATES]
    return table(head, [[CROPS[c][0].split(",")[0] if c > 1 else CROPS[c][0].replace(" in the field", "")] + [
        _cell(R["plant"][c, j], not CROPS[c][1] and R["soaked"][c, j] > 0.5) for j in range(len(DATES))] for c in rows], "heat")


def report(name, V, R, first, last, fit, notes):
    c, j, ha = V["crop"], V["when"], V["ha"]
    crop, a = CROPS[c][0], R["area"][j]
    label = crop.split(",")[0].lower() if c > 1 else crop.split()[1] + "-day rice"
    when = date_name(j)
    soaked = [MONTHS[m] for m in range(12) if R["wet"][m, :2].sum() >= 0.8]
    low_m = int(np.argmin(R["flow_dry"]))
    b = [note(t, k) for t, k in notes]
    b.append("<div class='big'><span><b>%s ha</b>%s planted %s,<br>in 4 years of 5</span><span><b>%d months</b>swamp soaked or flooded</span><span><b>%s l/s</b>flow from the hills in<br>%s of a dry year</span></div>" % (
        ha_(a[0]), html.escape(label), when, len(soaked), n1(R["flow_dry"][low_m]), MONTHS[low_m]))
    b.append("<p>Swamp of %s ha below %s ha of hills. Weather from %d to %d: %s mm of rain and %s mm of reference evapotranspiration (ETo) a year. %d%% of the hill water reaches the plots, and %g mm a day is lost "
             "to seepage where water stands.</p>" % (ha_(ha), n1(R["hill_ha"]), first, last, n0(R["rain_year"]), n0(R["eto"].sum()), round(100 * V["share"]), V["seep"]))
    b.append("<h2>When is the swamp wet?</h2><p>Share of days in each month, with no crop and bunds that hold %g cm of water.</p>" % (V["pond"] / 10) + wet_chart(R["wet"]))
    b.append("<h2>When can each crop be planted?</h2><p>Years out of 100 in which the whole swamp gets at least %d%% of the water the crop needs, by planting date. "
             "%sA star means that the soil is soaked for over half the season: crops other than rice then need raised beds and drains.</p>" % (
                 100 * ENOUGH, "The dates of rice are for transplanting. ") + heat(R, range(len(CROPS))))
    b.append("<h2>How much %s can the water support?</h2><p>The largest area that gets enough water. In the dry season a smaller area can share the same stream.</p>" % html.escape(label))
    b.append(table(["Planted", "4 years of 5 (ha)", "Middle year (ha)"], [[("<b>%s</b>" if i == j else "%s") % date_name(i), ha_(x[0]), ha_(x[1])] for i, x in sorted(enumerate(R["area"]), key=lambda q: (q[0] + 6) % 24)
                                                                         if DATES[i][0] in (10, 11, 12, 1, 2, 3, 4, 5)]))
    ks, shares, T = R["sens"]
    b.append("<h2>How sure is this?</h2><p>Area of %s in ha, planted %s, in 4 years of 5, if the two least certain values were different. <b>A few measurements of the stream in the dry season would settle the first "
             "one.</b></p>" % (html.escape(label), when))
    same = lambda x, y: abs(x - y) < 1e-9                                                     # noqa: E731
    b.append(table(["Springs fall to<br>a third in"] + ["%g%% of hill water<br>reaches the plots" % round(100 * s) for s in shares], [
        ["%g days" % k] + [("<b>%s</b>" if same(k, V["k"]) and same(s, V["share"]) else "%s") % ha_(T[i][m]) for m, s in enumerate(shares)]
        for i, k in enumerate(ks)]))
    if R["seep"]:
        b.append(table(["Seepage (mm a day)"] + ["%g" % s for s in R["seep"][0]], [["Area (ha)"] + [("<b>%s</b>" if same(s, V["seep"]) else "%s") % ha_(x) for s, x in zip(*R["seep"])]]))
        b.append("<p class='s'>Seepage: FAO uses 4 mm a day for heavy clay and 8 for sand. A small dam at Njala lost 0.51 (Blango and others, 2020).</p>")
    b.append("<h2>Water from the hills</h2><p>Average flow in each month, in litres a second. It includes storm water, most of which runs past in a few hours.</p>" + flow_chart(R["flow"], R["flow_dry"]))
    b.append(table([""] + MONTHS, [["Average (l/s)"] + [n1(v) for v in R["flow"]], ["Dry year (l/s)"] + [n1(v) for v in R["flow_dry"]], ["From springs (l/s)"] + [n1(v) for v in R["slow"]],
                                   ["Rain (mm)"] + [n0(v) for v in R["rain"]], ["ETo (mm)"] + [n0(v) for v in R["eto"]]]))
    if fit:
        b.append("<h2>Measured flows</h2><p>Springs that last %g days fit your measurements best. The model is then typically within a factor of %.1f of them.%s</p>" % (
            fit["k"], fit["off"], "" if fit["used"] else " <b>This run used %g days, as you set.</b>" % V["k"]))
        b.append(table(["Date", "Measured (l/s)", "Model, from springs (l/s)"], [[d.isoformat(), n1(q), n1(m)] for (d, q), m in zip(fit["flows"], fit["model"])]))
    b.append("<h2>How it is worked out</h2><p>A balance for every day. Storm water runs off the hills by the curve number (%g). The rest of the rain meets evaporation and refills the hill soil (%g mm). What is left over feeds the "
             "springs, which fall to about a third in %g days without rain.</p><p>The swamp soil takes %g mm from dry to full. Rice is kept flooded while there is water. Other crops are watered to just below full. "
             "A crop uses less than it needs once it has taken %d%% (rice) or %d%% (other crops) of the soil water.</p>" % (V["cn"], V["soil"], V["k"], V["fill"], 20, 50))
    b.append(table(["Crop", "Days", "Crop factors", "Source"], [[n, str(season_days(i)), " · ".join("%g (%d days)" % (k, d) for d, k in st), src] for i, (n, _, st, src) in enumerate(CROPS)]))
    b.append("<p class='s'>It does not check flood damage, the fertility of the soil, iron toxicity, or people downstream who use the same water. A shortage at flowering hurts more than the same shortage at another time. "
             "A planning aid: compare it with what farmers in the swamp say about the driest months.</p>")
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Swamp water balance</title><style>%s</style></head><body><h1>Swamp water balance</h1>"
            "<p class='s'>%s</p>%s</body></html>" % (CSS, html.escape(name), "".join(b)))


def write_months(path, R):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["month", "rain_mm", "eto_mm", "hill_flow_ls", "hill_flow_dry_year_ls", "spring_flow_ls", "standing_water_pct", "soaked_pct", "drying_pct", "dry_pct"])
        for m in range(12):
            w.writerow([MONTHS[m]] + ["%.1f" % v for v in [R["rain"][m], R["eto"][m], R["flow"][m], R["flow_dry"][m], R["slow"][m]] + [100 * x for x in R["wet"][m]]])


def write_planting(path, R, V):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["crop", "planted", "years_with_enough_water_pct", "days_soaked_pct", "area_4_years_of_5_ha", "area_middle_year_ha"])
        for c in range(len(CROPS)):
            for j in range(len(DATES)):
                v = R["plant"][c, j]
                a = R["area"][j][:2] if c == V["crop"] else (math.nan, math.nan)
                w.writerow([CROPS[c][0], date_name(j)] + ["" if not math.isfinite(x) else "%.*f" % (d, x) for x, d in ((100 * v, 0), (100 * R["soaked"][c, j], 0), (a[0], 2), (a[1], 2))])
