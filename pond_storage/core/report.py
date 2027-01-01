# -*- coding: utf-8 -*-
"""HTML reports. No QGIS."""
import html
import math

import numpy as np

from .balance import CROPS, MONTHS, date_name

CSS = """body{font:16px/1.5 'Segoe UI',system-ui,sans-serif;color:#1b2a33;max-width:940px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:0}h2{font-size:20px;margin:32px 0 6px;color:#0d4f7c}p,ul{margin:6px 0;max-width:74ch}
table{border-collapse:collapse;margin:10px 0;font-size:15px}td,th{padding:5px 11px;border-bottom:1px solid #cfd8dd;text-align:right}
td:first-child,th:first-child{text-align:left}th{background:#eaf2f7}tr.b{font-weight:700;background:#fff8e6}.t{overflow-x:auto}
.note{background:#fff1cf;padding:10px 14px;border-radius:4px;max-width:none}.bad{background:#f8dcd3}.ok{background:#e0f0d8}
.big{display:flex;flex-wrap:wrap;gap:10px 36px;margin:14px 0}.big b{display:block;font-size:26px;color:#0d4f7c;line-height:1.2}
svg{width:100%;height:auto;display:block}svg text{font:14px 'Segoe UI',system-ui,sans-serif;fill:#1b2a33}.s{color:#566771;font-size:14px}
.key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px}.key i{display:inline-block;width:16px;height:4px;margin-right:6px;vertical-align:4px}
@media print{body{padding:0}h2{break-after:avoid}svg,tr{break-inside:avoid}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}"""
W = 900


def n0(v):
    return "–" if not math.isfinite(v) else "{:,.0f}".format(v)


def vol(v):
    return "–" if not math.isfinite(v) else "%.1f" % v if v < 10 else "{:,.0f}".format(v if v < 1000 else float("%.3g" % v))


def ha(v):
    return "–" if not math.isfinite(v) else "%.2f" % v if v < 1 else "%.1f" % v


def table(head, rows, bold=()):
    return "<div class='t'><table><tr>%s</tr>%s</table></div>" % ("".join("<th>%s</th>" % h for h in head), "".join(
        "<tr%s>%s</tr>" % (" class='b'" if i in bold else "", "".join("<td>%s</td>" % c for c in r)) for i, r in enumerate(rows)))


def note(text, kind=""):
    return "<p class='note %s'>%s</p>" % (kind, text)


def big(items):
    return "<div class='big'>%s</div>" % "".join("<span><b>%s</b>%s</span>" % i for i in items)


def page(title, sub, body):
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>%s</title><style>%s</style></head>"
            "<body><h1>%s</h1><p class='s'>%s</p>%s</body></html>" % (title, CSS, title, html.escape(sub), body))


def _svg(s, h, label):
    return "<svg viewBox='0 0 %d %d' role='img' aria-label='%s'>%s</svg>" % (W, h, label, s)


def _ticks(top, most=5):
    s = 10 ** math.floor(math.log10(top))
    s = next(s * k for k in (0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10) if top / (s * k) <= most)
    return [round(s * i, 9) for i in range(int(top / s + 1e-9) + 1)]


def profile(s, ground, top, full):
    lo, hi = float(ground.min()), max(top, float(ground.max()))
    X, Y = (lambda v: 60 + v / s[-1] * (W - 80)), (lambda v: 200 - (v - lo) / max(hi - lo, .1) * 165)
    g = " ".join("%.1f,%.1f" % (X(a), Y(b)) for a, b in zip(s, ground))
    bund = " ".join("%.1f,%.1f" % (X(a), Y(max(b, top))) for a, b in zip(s, ground))
    lake = " ".join("%.1f,%.1f" % (X(a), Y(max(b, full))) for a, b in zip(s, ground))
    back = " ".join("%.1f,%.1f" % (X(a), Y(b)) for a, b in zip(s[::-1], ground[::-1]))
    out = "<polygon points='%s %s' fill='#d9a441'/><polygon points='%s %s' fill='#7cc4ea'/>" % (bund, back, lake, back)
    out += "<polygon points='%s %.1f,215 %.1f,215' fill='#a07a4c'/>" % (g, X(s[-1]), X(0))
    for v, t in ((top, "Top"), (full, "Full")):
        out += "<text x='54' y='%.1f' text-anchor='end'>%s</text>" % (Y(v) + 5, t)
    for v in _ticks(s[-1], 8):
        out += "<text x='%.1f' y='234' text-anchor='middle'>%g m</text>" % (X(v), v)
    return _svg(out, 240, "The bund seen from upstream") + "<p class='key'><span><i style='background:#7cc4ea;height:12px'></i>Water when full</span><span><i style='background:#d9a441;height:12px'></i>Bund above the water</span></p>"


def lines(xs, series, unit, labels=None, h=200):
    top = max(max(float(np.nanmax(y)) for _, y, _ in series), 1e-6) * 1.06
    X, Y = (lambda v: 76 + (v - xs[0]) / (xs[-1] - xs[0]) * (W - 96)), (lambda v: 22 + h * (1 - v / top))
    out = "<text x='6' y='13'>%s</text>" % unit
    for v in _ticks(top):
        out += "<path d='M76 %.1fH%d' stroke='#cfd8dd'/><text x='70' y='%.1f' text-anchor='end'>%s</text>" % (Y(v), W - 20, Y(v) + 5, "{:,g}".format(v))
    for x, t in labels or []:
        out += "<text x='%.1f' y='%d' text-anchor='middle'>%s</text>" % (X(x), h + 42, t)
    for _, y, c in series:
        out += "<polyline points='%s' fill='none' stroke='%s' stroke-width='3'/>" % (" ".join("%.1f,%.1f" % (X(a), Y(b)) for a, b in zip(xs, y)), c)
    return _svg(out, h + 50, unit) + "<p class='key'>%s</p>" % "".join("<span><i style='background:%s'></i>%s</span>" % (c, n) for n, _, c in series)


def bund(V, T, full_i, prof, notes):
    """T: rows of (water depth, level, area, volume, bund top, soil, bund length)."""
    r = T[full_i]
    b = [note(t, k) for t, k in notes]
    b.append(big([(vol(r[3]) + " m³", "water when full"), (ha(r[2] / 1e4) + " ha", "flooded"), ("%.2f m" % r[0], "deepest water"), (vol(r[5]) + " m³", "soil for the bund"), ("%.1f" % (r[3] / max(r[5], 1e-9)), "m³ of water for each m³ of soil")]))
    b.append("<p>Bund %.0f m long, up to %.2f m high and %.1f m wide at the ground. Top %.1f m wide, at level %.2f m. The water is full at level %.2f m, where the spillway floor is.</p>" % (r[6], V["high"], V["base"], V["crest"], r[4], r[1]))
    b.append("<h2>The bund, seen from upstream</h2>" + profile(prof[0], prof[1], r[4], r[1]))
    b.append("<h2>Other heights</h2><p>The bund top is always %.0f cm above the full level. Choose the height where each extra m³ of soil still stores a good deal of water.</p>" % (100 * V["free"]))
    b.append(table(["Deepest water (m)", "Full level (m)", "Flooded (ha)", "Water (m³)", "Soil for the bund (m³)", "Water for each m³ of soil", "Work (person-days)"], [
        ["%.2f" % q[0], "%.2f" % q[1], ha(q[2] / 1e4), vol(q[3]), vol(q[5]), "%.1f" % (q[3] / max(q[5], 1e-9)), n0(q[5] / V["labor"])] for q in T], (full_i,)))
    b.append("<h2>Before you build</h2><ul><li>Size the spillway for a large flood with the Canal and Spillway Sizing plugin. Its floor belongs at the full level. If it needs the bund top to be higher above its floor, run this tool again with that value.</li>"
             "<li>Dig out grass, roots and soft soil under the bund, and cut a trench along its middle down to firm clay. That soil is not counted here.</li><li>Build it %g%% higher than planned, because new soil settles. That is counted.</li>"
             "<li>Get an engineer's design for a bund over 2 m high, or with houses or a road below it.</li><li>Check who uses the land that will be flooded, and the water below the bund.</li></ul>" % V["settle"])
    b.append("<p class='s'>Volumes come from the ground surface, %.3g m cells. The water the bund itself takes up is not counted. Soil is measured in place in the bund; loose soil takes more room. A planning aid.</p>" % V["cell"])
    return page("Water behind a bund", V["name"], "".join(b))


def dug(V, h, A, vols, soil, notes):
    b = [note(t, k) for t, k in notes]
    b.append(big([(vol(vols[-1]) + " m³", "water when full"), (vol(soil) + " m³", "soil to dig"), ("%.1f × %.1f m" % (V["l"], V["b"]), "bottom"), (n0(soil / V["labor"]), "person-days to dig")]))
    b.append("<p>%.4g × %.4g m at the top and %.4g m deep, with sides of %.4g across to 1 down. The water stands %.0f cm below the ground when full.</p>" % (V["L"], V["B"], V["D"], V["side"], 100 * V["free"]))
    b.append("<h2>Water at each depth</h2>" + table(["Water depth (m)", "Surface (m²)", "Water (m³)"], [["%.2f" % x, n0(a), vol(v)] for x, a, v in list(zip(h, A, vols))[::4]], (len(h[::4]) - 1,)))
    b.append("<h2>Before you dig</h2><ul><li>Dig a test hole to the full depth first. Sand or gravel will not hold water.</li><li>If groundwater fills the hole, the pond will fill from below. It will also fall with the groundwater in the dry season.</li>"
             "<li>Put the soil at least 1 m back from the edge, so that it does not wash in or push the sides down.</li><li>Fence the pond, and leave a gentle way out. Children and animals drown in steep ponds.</li></ul>")
    return page("Dug pond", V["name"], "".join(b))


def lasting(V, R, notes):
    c = CROPS[V["crop"]][0]
    label = c.split(",")[0].lower() if V["crop"] > 1 else c.split()[1] + "-day rice"
    b = [note(t, k) for t, k in notes]
    i = V["pick"]
    b.append(big([(ha(R["area"][i]) + " ha", "%s planted %s,<br>in 4 years of 5" % (html.escape(label), date_name(V["when"]))), ("%.0f%%" % (100 * R["full"][i]), "of years it is full<br>on 1 December"),
                  ("Holds water" if "holds" in R["dry"][i] else R["dry"][i], "all season with no crop,<br>even in a dry year" if "holds" in R["dry"][i] else "when it runs dry with no crop,<br>in a dry year (1 in 5)")]))
    if R["stream"] is not None:
        b.append("<p>The stream alone, with no pond, could water %s ha. The pond adds the rest.</p>" % ha(R["stream"]))
    b.append("<p>Rain and the moisture already in the soil meet %.0f%% of what this crop needs in a typical year. This is for swamp land, which is still wet when the rains end. Drier land needs more from the pond, so the area would be smaller.</p>" % (100 * R["soil"]))
    b.append("<p>Full, it holds %s m³. Weather from %d to %d. %s Seepage is %g mm a day, and %g%% of the water taken for the crop reaches it.%s</p>" % (
        vol(V["caps"][i]), V["y0"], V["y1"], V["source"], V["seep"], 100 * V["eff"], " People and animals take %g m³ a day." % V["other"] if V["other"] else ""))
    b.append("<h2>Water in the pond through the year</h2><p>Typical year: as many years above as below. Dry year: 4 years of 5 have at least this much.</p>" + lines(
        np.arange(1, 367)[:365], [("No crop, typical year", R["mid0"], "#1f78b4"), ("No crop, dry year", R["low0"], "#8fcbe8")] + ([("With %s ha of %s, typical year" % (ha(R["area"][i]), html.escape(label)), R["mid1"], "#b8452b")] if R["mid1"] is not None else []),
        "m³", [(15 + 30.4 * m, MONTHS[m]) for m in range(12)]))
    if len(V["caps"]) > 1:
        b.append("<h2>If it were smaller or larger</h2>" + table(["Deepest water (m)", "Holds (m³)", "Soil (m³)", "Full on 1 December (% of years)", "Runs dry with no crop, dry year", "Crop in 4 years of 5 (ha)"], [
            ["%.2f" % V["h"][k], vol(V["caps"][k]), vol(V["soil"][k]), "%.0f" % (100 * R["full"][k]), R["dry"][k], ha(R["area"][k])] for k in range(len(V["caps"]))], (i,)))
    b.append("<h2>Where the water goes</h2><p>In an average year with no crop, from 1 December to the end of April, for this size.</p>" + table(["Comes in (m³)", "Evaporation (m³)", "Seepage (m³)", "People and animals (m³)"], [[vol(x) for x in R["fate"]]]))
    b.append("<h2>If seepage were different</h2><p><b>Measure it:</b> in a dry week, mark the water level and see how many mm it falls in a day. Take off 4 to 5 mm for evaporation.</p>" + table(
        ["Seepage (mm a day)"] + ["%g" % s for s in R["seep"][0]], [["Crop in 4 years of 5 (ha)"] + [ha(x) for x in R["seep"][1]], ["Runs dry with no crop, dry year"] + list(R["seep"][2])]))
    b.append("<p class='s'>A small dam at Njala lost 0.51 mm a day to seepage (Blango and others, 2020). Sandy ground loses far more.</p>")
    b.append("<h2>How it is worked out</h2><p>A balance for every day: water from the hills and rain come in; evaporation (1.05 × ETo), seepage and use go out; what does not fit goes over the spillway. Silt is not counted, and it fills small ponds "
             "over the years. A crop has enough water when it gets at least 90%% of what it needs over the season. The plots get at most 10 mm a day. Rice also loses %g mm a day to seepage in its plots, and needs its soil soaked first. A planning aid.</p>" % V["seep"])
    return page("How long the water lasts", V["name"], "".join(b))
