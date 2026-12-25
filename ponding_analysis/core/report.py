"""The printable report: ponds in priority order, each with its stage-storage curve."""
from html import escape

CSS = """
body{font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif;color:#1d2733;margin:32px auto;
max-width:980px;padding:0 20px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:34px 0 8px}
p{margin:6px 0}.muted{color:#5a6675}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:6px 8px;border-bottom:1px solid #d9dee5;text-align:right;vertical-align:top}
th{font-weight:600;vertical-align:bottom}td.l,th.l{text-align:left}.wide{overflow-x:auto}
.long{color:#a8330b;font-weight:600}
.pond{display:flex;gap:28px;flex-wrap:wrap;break-inside:avoid;border-top:1px solid #d9dee5;
padding:16px 0}
.pond h3{margin:0 0 6px;font-size:16px}.pond>div{flex:1 1 380px}
svg text{font-size:12px;fill:#5a6675}
"""


def num(v, d=2):
    return "–" if v is None else "{:,.{}f}".format(v, d)


def curve_svg(curve, storm_level):
    """Storage against stage, with the storm's level marked. curve: [(stage ft, cu yd)]."""
    w, h, left, bottom, top, right = 420, 232, 48, 40, 28, 14
    x1, y1 = curve[-1]
    x1, y1 = x1 or 1.0, y1 or 1.0

    def at(x, y):
        return (left + (w - left - right) * x / x1, h - bottom - (h - bottom - top) * y / y1)
    pts = " ".join("{:.1f},{:.1f}".format(*at(x, y)) for x, y in curve)
    out = ['<svg viewBox="0 0 {} {}" width="100%" role="img" aria-label="Storage against '
           'stage">'.format(w, h)]
    for f in (0, 0.5, 1):
        _, y = at(0, f * y1)
        x, _ = at(f * x1, 0)
        out.append('<line x1="{}" x2="{}" y1="{:.1f}" y2="{:.1f}" stroke="#e3e7ec"/>'.format(
            left, w - right, y, y))
        out.append('<text x="{}" y="{:.1f}" text-anchor="end">{:,.0f}</text>'.format(
            left - 6, y + 4, f * y1))
        out.append('<text x="{:.1f}" y="{}" text-anchor="{}">{:.2f}</text>'.format(
            x, h - bottom + 16, "end" if f == 1 else "middle", f * x1))
    out.append('<polyline points="{}" fill="none" stroke="#1f6fb2" stroke-width="2"/>'.format(pts))
    if storm_level is not None:
        x, _ = at(min(storm_level, x1), 0)
        out.append('<line x1="{0:.1f}" x2="{0:.1f}" y1="{1}" y2="{2}" stroke="#a8330b" '
                   'stroke-dasharray="4 3"/>'.format(x, top, h - bottom))
        end = x > w * 0.6
        out.append('<text x="{:.1f}" y="{}" text-anchor="{}" style="fill:#a8330b">storm</text>'
                   .format(x + (-5 if end else 5), top + 10, "end" if end else "start"))
    out.append('<text x="{}" y="{}" text-anchor="middle">Stage above the lowest point (ft)</text>'
               .format((left + w - right) / 2, h - 6))
    out.append('<text x="4" y="10">cu yd</text></svg>')
    return "".join(out)


def report_html(meta, ponds, max_curves=60):
    """meta: dict(title, lines [str], notes [str], tolerance, inlets bool)."""
    tol, inl = meta["tolerance"], meta["inlets"]
    head = ["Pond", "Area (ac)", "Max depth (ft)", "Storage (cu yd)", "Drains to it (ac)",
            "Rain to fill (in)", "Spills to", "Under water (h)", "Excess (ac-h)"]
    if inl:
        head += ["With inlets (h)", "Excess with inlets (ac-h)"]
    o = ["<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
         "content='width=device-width'><title>{0}</title><style>{1}</style></head><body>"
         "<h1>{0}</h1>".format(escape(meta["title"]), CSS)]
    o += ["<p class='muted'>{}</p>".format(escape(s)) for s in meta["lines"]]
    o.append("<h2>Ponds in priority order</h2><div class='wide'><table><tr>")
    o += ["<th{}>{}</th>".format(" class='l'" if h == "Spills to" else "", h) for h in head]
    o.append("</tr>")

    def hours(v):
        return "<td{}>{}</td>".format(" class='long'" if v is not None and v > tol else "",
                                      num(v, 0))
    for p in ponds:
        o.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}{}</td><td>{}</td>"
                 "<td class='l'>{}</td>{}<td>{}</td>".format(
                     p["pond_id"], num(p["area_ac"]), num(p["max_dep_ft"]),
                     num(p["vol_cu_yd"], 0), num(p["drain_ac"], 1), "+" if p["open"] else "",
                     num(p["fill_rain"], 2) if p["fill_rain"] is not None else "&gt; 20",
                     escape(p["spills_to"]), hours(p["pond_h"]), num(p["acre_h"], 1)))
        if inl:
            o.append(hours(p["inlet_h"]) + "<td>{}</td>".format(num(p["inlet_ac_h"], 1)))
        o.append("</tr>")
    o.append("</table></div><p class='muted'>Under water: the longest anywhere in the field. Excess: acres in the field under water longer than "
             "{:g} hours, times the hours over. A + marks a drainage area cut by the edge of the "
             "DEM: more land may drain to the pond.</p><h2>Stage and storage</h2>".format(tol))
    for p in ponds[:max_curves]:
        o.append("<div class='pond'><div><h3>Pond {}</h3><p>Lowest point {} ft, spills at {} ft, "
                 "{}.</p><p>In the storm: {} cu yd in, {} cu yd held, {} cu yd passed on.</p>"
                 .format(p["pond_id"], num(p["low_ft"]), num(p["spill_ft"]),
                         "one pond" if not p["subponds"] else
                         "{} sub-ponds that join as it fills".format(p["subponds"]),
                         num(p["in_cu_yd"], 0), num(p["held_cu_yd"], 0), num(p["over_cu_yd"], 0)))
        if p["dep_ids"]:
            o.append("<p>Depressions: {}</p>".format(escape(p["dep_ids"])))
        o.append("</div><div>{}</div></div>".format(curve_svg(p["curve"], p["storm_ft"])))
    if len(ponds) > max_curves:
        o.append("<p>The other {} ponds are in the Stage-storage table.</p>".format(
            len(ponds) - max_curves))
    o.append("<h2>How to read this</h2><ul>")
    o += ["<li>{}</li>".format(escape(s)) for s in meta["notes"]]
    o.append("</ul></body></html>")
    return "".join(o)
