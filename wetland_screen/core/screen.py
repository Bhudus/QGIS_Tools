"""Wetland and compliance screening rules, NWI code decoding and the HTML report.

Pure Python. This is a desktop screen of public maps; it is not a wetland
determination. Only NRCS (for USDA program eligibility) and the U.S. Army
Corps of Engineers (for the Clean Water Act) make determinations.
"""
import html
import re

# ---------------------------------------------------------------- NWI (Cowardin) codes
SYSTEMS = {"M": "Marine", "E": "Estuarine", "R": "Riverine", "L": "Lacustrine",
           "P": "Palustrine"}
CLASSES = {"RB": "rock bottom", "UB": "unconsolidated bottom", "AB": "aquatic bed",
           "RF": "reef", "SB": "streambed", "RS": "rocky shore", "US": "unconsolidated shore",
           "ML": "moss-lichen", "EM": "emergent", "SS": "scrub-shrub", "FO": "forested",
           "OW": "open water"}
REGIMES = {"A": "temporarily flooded", "B": "seasonally saturated", "C": "seasonally flooded",
           "D": "continuously saturated", "E": "seasonally flooded/saturated",
           "F": "semipermanently flooded", "G": "intermittently exposed",
           "H": "permanently flooded", "J": "intermittently flooded",
           "K": "artificially flooded", "L": "subtidal", "M": "irregularly exposed",
           "N": "regularly flooded", "P": "irregularly flooded", "Q": "regularly flooded-fresh",
           "R": "seasonally flooded-fresh", "S": "temporarily flooded-fresh",
           "T": "semipermanently flooded-fresh", "V": "permanently flooded-fresh"}
MODIFIERS = {"b": "beaver", "d": "partly drained/ditched", "f": "farmed", "h": "diked/impounded",
             "r": "artificial substrate", "s": "spoil", "x": "excavated"}


def nwi_describe(code):
    """Plain-language description of an NWI ATTRIBUTE code, e.g. PEM1Cf."""
    if not code:
        return ""
    c = str(code).strip()
    if not c:
        return ""
    parts = []
    sysname = SYSTEMS.get(c[0])
    if sysname is None:
        return c
    parts.append(sysname)
    rest = c[1:]
    m = re.match(r"(\d?)([A-Z]{2})?(\d?)", rest)
    if m:
        cls = m.group(2)
        if cls and cls in CLASSES:
            parts.append(CLASSES[cls])
        rest = rest[m.end():]
    reg = re.search(r"([A-Z])([a-z]*)$", rest)
    if reg:
        if reg.group(1) in REGIMES:
            parts.append(REGIMES[reg.group(1)])
        for ch in reg.group(2):
            if ch in MODIFIERS:
                parts.append(MODIFIERS[ch])
    return ", ".join(parts)


def nwi_is_farmed(code):
    m = re.search(r"[A-Z]([a-z]*)$", str(code or ""))
    return bool(m and "f" in m.group(1))


def nwi_is_deepwater(code):
    """Deepwater habitat rather than wetland: open lake (L1), subtidal (M1, E1) or the
    unconsolidated bottom of a river (R2, R3, R5 UB)."""
    c = str(code or "")
    if c[:2] in ("L1", "M1", "E1"):
        return True
    return c[:1] == "R" and c[1:2] in ("2", "3", "5") and "UB" in c


# ---------------------------------------------------------------- hydric soils
def hydric_class(pct):
    """NRCS hydric rating class from the percent of a map unit's components that are hydric."""
    if pct is None:
        return "Not rated"
    p = float(pct)
    if p >= 100:
        return "All hydric"
    if p >= 66:
        return "Predominantly hydric"
    if p >= 33:
        return "Partially hydric"
    if p > 0:
        return "Predominantly nonhydric"
    return "Not hydric"


# ---------------------------------------------------------------- screening
DEFAULTS = {"nwi_min": 0.1, "hydric_pct": 5.0}


def screen_field(m, units, checked, opts=None):
    """Screening level, reasons and next steps for one field.

    m: metrics dict with keys nwi_in, nwi_near_n, nwi_farmed_in, hydric_hi, area,
       stream_in_len, stream_near_dist, sfha, floodway, cwd_in (areas in units['a'],
       lengths in units['l']; None when not checked).
    checked: set of sources checked: 'nwi', 'soils', 'nhd', 'fema', 'cwd'.
    """
    o = dict(DEFAULTS)
    o.update(opts or {})
    a, ln = units["a"], units["l"]
    high, mod, steps = [], [], []
    if m.get("tile_wet"):
        high.append("{:,.0f} {} of planned tile in a wetland to keep".format(m["tile_wet"], ln))
    if m.get("tile_setback"):
        high.append("{:,.0f} {} of planned tile within the lateral effect setback of a wetland "
                    "to keep".format(m["tile_setback"], ln))
    if "cwd" in checked and m.get("cwd_in"):
        high.append("{:.1f} {} of the field is in wetland on your determination "
                    "layer".format(m["cwd_in"], a))
    if "nwi" in checked:
        if (m.get("nwi_in") or 0) >= o["nwi_min"]:
            txt = "{:.1f} {} of NWI wetland or water in the field".format(m["nwi_in"], a)
            if m.get("nwi_farmed_in"):
                txt += " ({:.1f} {} mapped as farmed)".format(m["nwi_farmed_in"], a)
            high.append(txt)
        elif m.get("nwi_near_n"):
            mod.append("{} NWI wetland(s) within the search distance".format(m["nwi_near_n"]))
    if "soils" in checked and m.get("area"):
        share = 100.0 * (m.get("hydric_hi") or 0) / m["area"]
        if share >= o["hydric_pct"]:
            mod.append("{:.0f}% of the field ({:.1f} {}) is all or predominantly hydric "
                       "soil".format(share, m["hydric_hi"], a))
    if "nhd" in checked:
        if m.get("stream_in_len"):
            mod.append("{:,.0f} {} of mapped stream or ditch in the field".format(
                m["stream_in_len"], ln))
        elif m.get("stream_near_dist") is not None:
            mod.append("mapped stream or ditch {:,.0f} {} from the field".format(
                m["stream_near_dist"], ln))
    if "fema" in checked:
        if m.get("floodway"):
            mod.append("{:.1f} {} of regulatory floodway".format(m["floodway"], a))
        if m.get("sfha"):
            mod.append("{:.1f} {} of FEMA 1% annual chance floodplain".format(m["sfha"], a))

    if high or any("hydric" in r for r in mod) or any("NWI" in r for r in mod):
        steps.append("Ask NRCS early for the field's certified wetland determination "
                     "(NRCS-CPA-026-WC), through the AD-1026 update at the local FSA office. "
                     "Draining or further draining a wetland can cost USDA program "
                     "eligibility (Swampbuster); prior converted cropland is generally exempt.")
    if m.get("tile_wet") or m.get("tile_setback"):
        steps.append("Move or end the planned tile outside the lateral effect setbacks, or run "
                     "it through them in non-perforated pipe, and confirm the setbacks with "
                     "NRCS before installation; draining a wetland to keep can cost USDA "
                     "program eligibility.")
    elif m.get("setback_area"):
        steps.append("Keep perforated tile out of the lateral effect setbacks around the "
                     "wetlands to keep (setbacks layer), or confirm site-specific setbacks "
                     "with NRCS.")
    if any("stream" in r for r in mod):
        steps.append("Outlet, crossing or channel work in a stream or ditch may need a U.S. "
                     "Army Corps of Engineers Section 404 permit and state or drainage "
                     "district approval.")
    if any("floodway" in r or "floodplain" in r for r in mod):
        steps.append("Fill, structures or outlets in the floodplain or floodway may need a "
                     "state or local floodplain permit.")
    level = "High" if high else ("Moderate" if mod else "Low")
    not_checked = [s for s in ("nwi", "soils", "nhd", "fema") if s not in checked]
    if level == "Low" and not_checked:
        level = "Not checked" if not (checked - {"cwd"}) else "Low (partial)"
    if not_checked:
        steps.append("Not checked: {}.".format(", ".join(
            {"nwi": "NWI wetlands", "soils": "hydric soils", "nhd": "streams",
             "fema": "floodplains"}[s] for s in not_checked)))
    return level, high + mod, steps


# ---------------------------------------------------------------- report
CSS = """
body{font-family:'Segoe UI',Arial,sans-serif;font-size:11pt;color:#222;margin:24px;max-width:1100px}
h1{font-size:17pt;color:#13294B;margin:0 0 4px} h2{font-size:13pt;color:#13294B;margin:22px 0 6px}
.meta{color:#555;font-size:9.5pt} table{border-collapse:collapse;margin:6px 0 12px}
th,td{border:1px solid #c8ccd2;padding:3px 7px;font-size:9.5pt;text-align:left;vertical-align:top}
th{background:#eef1f5} td.n{text-align:right} .High{background:#fde2e1;font-weight:600}
.Moderate{background:#fff4d6;font-weight:600} .Low{background:#e3f4e6;font-weight:600} .Not{background:#eee;font-weight:600}
.box{border-left:6px solid #FF5F05;background:#f4f4f4;padding:8px 12px;margin:12px 0;font-size:9.5pt}
.field{page-break-inside:avoid;border-top:3px solid #FF5F05;margin-top:16px;padding-top:4px}
"""


def report_html(fields, meta):
    """fields: list of dicts (name, area, level, reasons, steps, nwi_rows, soil_rows,
    stream_rows, flood_rows); meta: title, generated, units, sources, search, plugin."""
    e = html.escape
    a, ln = meta["units"]["a"], meta["units"]["l"]
    o = ["<!DOCTYPE html><html><head><meta charset='utf-8'><title>{}</title><style>{}"
         "</style></head><body>".format(e(meta["title"]), CSS)]
    o.append("<h1>{}</h1><div class='meta'>Generated {} by {}. Search distance around "
             "fields: {}.</div>".format(e(meta["title"]), e(meta["generated"]),
                                         e(meta["plugin"]), e(meta["search"])))
    o.append("<div class='box'><b>This is a screen, not a wetland determination.</b> It "
             "overlays public maps that can be out of date, coarse or wrong for a given "
             "field. Only NRCS determines wetlands for USDA programs, and the U.S. Army "
             "Corps of Engineers for the Clean Water Act. Whatever this screen shows, USDA "
             "program participants update form AD-1026 at the FSA office before new or "
             "improved drainage, and NRCS issues a certified wetland determination "
             "(NRCS-CPA-026-WC) where there is none. Use the screen to know what to expect "
             "and what to ask.</div>")
    o.append("<h2>Summary</h2><table><tr><th>Field</th><th>Area ({})</th><th>Screen</th>"
             "<th>Why</th></tr>".format(a))
    for f in fields:
        o.append("<tr><td>{}</td><td class='n'>{:.1f}</td><td class='{}'>{}</td><td>{}"
                 "</td></tr>".format(e(f["name"]), f["area"], f["level"].split()[0],
                                     e(f["level"]),
                                     "<br>".join(e(r) for r in f["reasons"]) or "-"))
    o.append("</table>")
    for f in fields:
        o.append("<div class='field'><h2>{} &ndash; <span class='{}'>&nbsp;{}&nbsp;</span>"
                 "</h2>".format(e(f["name"]), f["level"].split()[0], e(f["level"])))
        if f["steps"]:
            o.append("<b>Next steps</b><ul>{}</ul>".format(
                "".join("<li>{}</li>".format(e(s)) for s in f["steps"])))
        for title, rows, cols in (
                ("NWI wetlands and water", f["nwi_rows"],
                 ["Code", "Description", "In field ({})".format(a),
                  "Distance ({})".format(ln)]),
                ("Soils", f["soil_rows"], ["Symbol", "Map unit", "Hydric %", "Hydric class",
                                            "In field ({})".format(a)]),
                ("Streams and ditches (NHD)", f["stream_rows"],
                 ["Name", "Type", "In field ({})".format(ln), "Distance ({})".format(ln)]),
                ("Flood zones (FEMA NFHL)", f["flood_rows"],
                 ["Zone", "Subtype", "In field ({})".format(a)]),
                ("Lateral effect setbacks around wetlands to keep", f.get("setback_rows"),
                 ["Symbol", "Map unit", "Governing component",
                  "Setback ({})".format(ln), "K (ft/day)", "Drainable porosity",
                  "Impermeable layer (ft)", "Method"]),
                ("Planned tile check", f.get("tile_rows"),
                 ["Tile", "Status", "Length ({})".format(ln), "Soil", "Setback ({})".format(ln)])):
            if rows is None:
                continue
            o.append("<b>{}</b>".format(title))
            if not rows:
                o.append("<div class='meta'>None found.</div>")
                continue
            o.append("<table><tr>{}</tr>".format("".join("<th>{}</th>".format(c)
                                                         for c in cols)))
            for r in rows:
                o.append("<tr>{}</tr>".format("".join(
                    "<td class='n'>{:,.1f}</td>".format(v) if isinstance(v, float)
                    else "<td>{}</td>".format(e("" if v is None else str(v))) for v in r)))
            o.append("</table>")
        o.append("</div>")
    if meta.get("lateral"):
        o.append("<h2>Lateral effect setbacks</h2><div class='box'>{}</div>".format(
            e(meta["lateral"])))
    o.append("<h2>Sources</h2><ul>{}</ul>".format(
        "".join("<li>{}</li>".format(e(s)) for s in meta["sources"])))
    o.append("</body></html>")
    return "".join(o)
