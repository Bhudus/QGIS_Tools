# -*- coding: utf-8 -*-
"""HTML reports with drawn-in sketches. No QGIS."""
import html

from .hydro import CRESTS, SILT, SOILS

CSS = """body{font:16px/1.5 'Segoe UI',system-ui,sans-serif;color:#1b2a33;max-width:920px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:0}h2{font-size:20px;margin:32px 0 6px;color:#0d4f7c}p{margin:6px 0;max-width:72ch}
table{border-collapse:collapse;margin:10px 0;font-size:15px}td,th{padding:5px 11px;border-bottom:1px solid #cfd8dd;text-align:right;vertical-align:top}
td:first-child,th:first-child{text-align:left}td.l,th.l{text-align:left}th{background:#eaf2f7}.t{overflow-x:auto}
.note{background:#fff1cf;padding:10px 14px;border-radius:4px;max-width:none}.bad{background:#f8dcd3}.ok{background:#e0f0d8}
.big{display:flex;flex-wrap:wrap;gap:10px 36px;margin:14px 0}.big b{display:block;font-size:26px;color:#0d4f7c;line-height:1.2}
svg{width:100%;max-width:560px;height:auto;display:block}svg text{font:600 17px 'Segoe UI',system-ui,sans-serif;fill:#1b2a33;paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round}
.s{color:#566771;font-size:14px}@media print{body{padding:0}h2{break-after:avoid}svg,tr{break-inside:avoid}}"""


def cm(x):
    return "%.0f" % (100 * x)


def flow(q):
    return "%.1f l/s" % (1000 * q) if q < 0.01 else "%.0f l/s" % (1000 * q) if q < 1 else "%.2f m³/s" % q if q < 10 else "%.0f m³/s" % q


def table(head, rows, left=()):
    c = lambda i: " class='l'" if i in left else ""                                      # noqa: E731
    return "<div class='t'><table><tr>%s</tr>%s</table></div>" % (
        "".join("<th%s>%s</th>" % (c(i), h) for i, h in enumerate(head)),
        "".join("<tr>%s</tr>" % "".join("<td%s>%s</td>" % (c(i), v) for i, v in enumerate(r)) for r in rows))


def note(text, kind=""):
    return "<p class='note %s'>%s</p>" % (kind, text)


def big(items):
    return "<div class='big'>%s</div>" % "".join("<div><b>%s</b>%s</div>" % i for i in items)


def _line(d):
    return "<path d='%s' stroke='#1b2a33' stroke-width='1.8' fill='none'/>" % d


def _h(a, b, y, t, dy=-9):
    return _line("M%.1f %.1fH%.1fM%.1f %.1fv12M%.1f %.1fv12" % (a, y, b, a, y - 6, b, y - 6)) + (
        "<text x='%.1f' y='%.1f' text-anchor='middle'>%s</text>" % ((a + b) / 2, y + dy, t))


def _v(x, a, b, t):
    return _line("M%.1f %.1fV%.1fM%.1f %.1fh12M%.1f %.1fh12" % (x, a, b, x - 6, a, x - 6, b)) + (
        "<text x='%.1f' y='%.1f'>%s</text>" % (x + 12, (a + b) / 2 + 6, t))


def canal_sketch(c, supply):
    s = min(300 / max(c["top"], 1.2), 120 / max(c["deep"], .5), 100)
    gy, cx = (170, 280) if supply else (110, 280)
    top = gy - (.5 * c["deep"] * s if supply else 0)
    bot, hb, ht = top + c["deep"] * s, c["b"] * s / 2, c["top"] * s / 2
    wy = bot - c["d"] * s
    hw, bw = hb + c["z"] * c["d"] * s, max(.3 * s, 12) if supply else 0
    q = "<path d='M0 %.1fH560V270H0z' fill='#c39a63'/>" % gy
    if supply:
        bz = (gy - top) * c["z"]
        q += "<path d='M%.1f %.1fL%.1f %.1fH%.1fL%.1f %.1fz' fill='#c39a63'/>" % (cx - ht - bw - bz, gy + 1, cx - ht - bw, top, cx + ht + bw, cx + ht + bw + bz, gy + 1)
    q += "<path d='M%.1f %.1fL%.1f %.1fH%.1fL%.1f %.1fz' fill='#eef6fb'/>" % (cx - ht, top - 1, cx - hb, bot, cx + hb, cx + ht, top - 1)
    q += "<path d='M%.1f %.1fL%.1f %.1fH%.1fL%.1f %.1fz' fill='#38b6e8'/>" % (cx - hw, wy, cx - hb, bot, cx + hb, cx + hw, wy)
    q += _h(cx - ht, cx + ht, top - 16, "Top %s cm" % cm(c["top"])) + _h(cx - hb, cx + hb, bot + 12, "Bottom %s cm" % cm(c["b"]), 24)
    return "<svg viewBox='0 %d 560 %d' role='img' aria-label='Cross section'>%%s</svg>" % ((50, 220) if supply else (60, 210)) % (q + _v(min(cx + ht + bw + 18, 470), top, bot, "%s cm" % cm(c["deep"])))


def spill_sketch(r):
    s, v = min(300 / max(r["w"], 3), 90), min(130 / (r["H"] + .3), 110)
    top, x0 = 70, 80
    sill, x1 = top + r["H"] * v, x0 + r["w"] * s
    wy, sl = sill - r["d"] * v, r["H"] * v * .6
    sw = (sill - wy) * .6
    q = "<path d='M0 %.1fH%.1fL%.1f %.1fH%.1fL%.1f %.1fH560V270H0z' fill='#c39a63'/>" % (top, x0 - sl, x0, sill, x1, x1 + sl, top)
    q += "<path d='M%.1f %.1fL%.1f %.1fH%.1fL%.1f %.1fz' fill='#38b6e8'/>" % (x0 - sw, wy, x0, sill, x1, x1 + sw, wy)
    q += _h(x0, x1, sill + 16, "%.1f m wide" % r["w"], 24) + _v(x1 + sl + 20, top, sill, "%s cm" % cm(r["H"]))
    q += "<text x='%.1f' y='%.1f' text-anchor='middle'>Flood %s cm</text><text x='8' y='%d'>Bund top</text>" % ((x0 + x1) / 2, min(wy - 8, top), cm(r["d"]), top - 12)
    return "<svg viewBox='0 0 560 270' role='img' aria-label='Spillway'>%s</svg>" % q


def page(title, sub, body):
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>%s</title><style>%s</style></head>"
            "<body><h1>%s</h1><p class='s'>%s</p>%s</body></html>" % (title, CSS, title, html.escape(sub), body))


FOOT = "<p class='s'>%s A planning aid: have it reviewed locally before building.</p>"


def canals(rows, setup, notes):
    """rows: dicts with n, kind, ha, q, L and the sized section c."""
    b = ["<p>%s</p>" % html.escape(setup)] + [note(t, k) for t, k in notes]
    b.append("<h2>Size to dig</h2><p>One size for each kind of canal: the widest that any of them needs.</p>")
    for kind in dict.fromkeys(r["kind"] for r in rows):
        g = [r for r in rows if r["kind"] == kind]
        r = max(g, key=lambda r: (r["c"]["b"], r["c"]["deep"], r["q"]))
        c = r["c"]
        b.append("<h2 style='color:#1b2a33;font-size:18px'>%s (%d)</h2>" % (html.escape(kind[:1].upper() + kind[1:]), len(g)))
        b.append(big([(cm(c["b"]) + " cm", "bottom width"), (cm(c["top"]) + " cm", "top width"), (cm(c["deep"]) + " cm", "bottom to top of bank" if r["supply"] else "depth"),
                      ("%.0f m" % sum(x["L"] for x in g), "in all"), ("%.0f m³" % sum(x["dig"] for x in g), "to dig")] + ([("%.0f m³" % sum(x["bank"] for x in g), "soil for banks")] if r["supply"] else [])) + canal_sketch(c, r["supply"]))
    b.append("<h2>Every canal</h2>")
    b.append(table(["Canal", "Kind", "Land (ha)", "Flow (l/s)", "Slope (%)", "Bottom (cm)", "Top (cm)", "Depth (cm)", "Water (cm)", "Speed (m/s)", "Drops", "Dig (m³)", "Banks (m³)"], [
        [r["n"], html.escape(r["kind"]), "%.2f" % r["ha"], ("%.1f" if r["q"] < 0.01 else "%.0f") % (1000 * r["q"]), "<span style='white-space:nowrap'>%.2f–%.2f</span>" % (100 * r["lo"], 100 * r["hi"]) if r["hi"] - r["lo"] > 5e-5 else "%.2f" % (100 * r["hi"]),
         cm(r["c"]["b"]), cm(r["c"]["top"]), cm(r["c"]["deep"]), cm(r["c"]["d"]), "%.2f" % r["c"]["speed"], r["drops"] or "–", "%.0f" % r["dig"], "%.0f" % r["bank"] if r["supply"] else "–"]
        for r in rows], (1,)))
    todo = ["<li>Canal %s: %s.</li>" % (r["n"], html.escape(r["advice"])) for r in rows if r["advice"] != "ok"]
    if todo:
        b.append("<h2>What to change</h2><ul>%s</ul>" % "".join(todo))
    b.append("<p class='s'>Water: depth with weeds on the flattest stretch. Speed: clean water on the steepest stretch, or on the flatter bed where drops are needed. "
             "Below %.1f m/s water drops silt. A drop is a 30 cm step of stone.</p>" % SILT)
    b.append("<h2>Limits used</h2>" + table(["Soil", "Safe speed (m/s)", "Too fast above (m/s)", "Bank slope (across : down)"], [
        [n, v, x, "%g : 1" % z] for n, v, x, z in SOILS]))
    b.append(FOOT % "Manning's equation. Speeds: FAO Irrigation Manual. Bank slopes: FAO Training Series. Seepage and bank strength are not checked.")
    return page("Canal sizes", "Canal and Spillway Sizing", "".join(b))


def spill(name, Q, how, r, crest, bund, others, floods, notes):
    b = [big([("%.1f m" % r["w"], "spillway width"), (cm(r["H"]) + " cm", "from its floor to the bund top"), (cm(r["d"]) + " cm", "flood depth"), (flow(Q), "flood it passes"),
              ("%.2f m" % max(0, bund - r["H"]), "bund height left to hold water")]), "<p>%s. %s.</p>" % (html.escape(how), CRESTS[crest][0]), spill_sketch(r)]
    b += [note(t, k) for t, k in notes]
    if floods:
        b.append("<h2>What other floods would do to this spillway</h2><p>Flood depth over the floor, in cm. The bund top is at %s cm.</p>" % cm(r["H"]))
        f = lambda d: "<b style='color:#a5341b'>%s, over the bund</b>" % cm(d) if d >= r["H"] else cm(d)     # noqa: E731
        b.append(table(["Once in", "Low flow", "Depth", "Design flow", "Depth", "High flow", "Depth"], [
            ["%d years" % y] + [v for q, d in x for v in (flow(q), f(d))] for y, x in floods]))
    b.append("<h2>The same flood with other spillways</h2>")
    b.append(table(["Spillway", "Width (m)", "Flood depth (cm)", "Floor to bund top (cm)", "Speed at the entrance (m/s)"], [
        [("<b>%s</b>" % CRESTS[i][0]) if i == crest else CRESTS[i][0], "%.1f" % o["w"], cm(o["d"]), cm(o["H"]), "–" if o["v"] is None else "%.2f" % o["v"]] for i, o in others]))
    b.append("<h2>Before you build</h2><ul><li>Cut the spillway in firm natural ground beside the bund, not through new fill, with a level entrance.</li>"
             "<li>Lead the water back to the stream well away from the bund, on a slope of about 5% or less, and widen the channel to 1.5 to 2 times the entrance.</li>"
             "<li>Build the bund 5 to 10% higher than planned, because new earth settles.</li><li>Ask people how high the worst flood they remember came. If it was higher, use that.</li>"
             "<li>Get an engineer's design if the bund is over 2 m high, if houses or a road are below it, or if the flood is over 5 m³/s.</li></ul>")
    b.append(FOOT % "Grass and rock: table 4 of FAO Irrigation and Drainage Paper 64. Sills: 1.7 × width × depth^1.5 for concrete, 1.5 for stone. Water held back behind the bund is not counted, "
                    "which is on the safe side.")
    return page("Spillway", name, "".join(b))


def culvert(name, Q, how, wall, L, h, rows, pick, notes):
    b = [big([("%d × %s cm" % (pick["count"], cm(pick["D"])), "pipes"), (flow(Q), "flow to pass"), (flow(pick["one"]), "each pipe can carry"), ("%.1f m/s" % pick["speed"], "speed in the pipe")]),
         "<p>%s. %s, %.1f m long, with water up to %s cm above the top of the pipe.</p>" % (html.escape(how), wall, L, cm(h))] + [note(t, k) for t, k in notes]
    b.append("<h2>All sizes</h2>" + table(["Inside size (cm)", "Each carries", "Pipes needed", "Speed (m/s)"], [
        [("<b>%s</b>" if r is pick else "%s") % cm(r["D"]), flow(r["one"]), r["count"], "%.1f" % r["speed"]] for r in rows]))
    b.append(FOOT % "Pipes flow full, with the water downstream at the top of the pipe. Losses: 0.5 at the entrance, 1 at the exit, and friction.")
    return page("Culvert", name, "".join(b))
