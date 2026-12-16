"""HTML report and the CSV that the Drainage Water Recycling workbook reads."""
import csv
import html

# (column, decimals); the order is that of the Sites sheet of the workbook
CSV_COLUMNS = [
    ("site", None), ("rating", None), ("drained_ac", 2), ("irrigated_ac", 2),
    ("surface_ac", 3), ("depth_ft", 2), ("side_slope", 2), ("ratio", 2), ("storage_acft", 2),
    ("awc_in_in", 3), ("water_up_ft", 1), ("lift_ft", 1), ("inlet_ft", 0), ("earthwork_cuyd", 0),
    ("land_ac", 2), ("tile_ft", 0), ("liner", None), ("flags", None)]


def _fmt(v, dec):
    if v is None:
        return ""
    return str(v) if dec is None else "{:.{}f}".format(v, dec)


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([c for c, _ in CSV_COLUMNS])
        for r in rows:
            w.writerow([_fmt(r.get(c), d) for c, d in CSV_COLUMNS])


def write_html(path, rows, settings):
    e = html.escape
    cols = [("Site", "site", None), ("Choice", "choice", None), ("Rating", "rating", None),
            ("Drained area (ac)", "drained_ac", 1), ("Water surface (ac)", "surface_ac", 2),
            ("Depth (ft)", "depth_ft", 1), ("Storage (ac-ft)", "storage_acft", 1),
            ("Storage over the drained area (in)", "storage_in", 1),
            ("Full level (ft)", "full_ft", 1), ("Floor (ft)", "floor_ft", 1),
            ("Earthwork (cu yd)", "earthwork_cuyd", 0),
            ("Bank above ground (ft)", "bank_ft", 1), ("Land taken (ac)", "land_ac", 2),
            ("Inlet pipe (ft)", "inlet_ft", 0), ("Inlet lift (ft)", "lift_ft", 1),
            ("Tile to move (ft)", "tile_ft", 0), ("Soil seepage", "seepage", None),
            ("Ranking cost ($)", "cost", 0)]
    colour = {"Good": "#d9efd5", "Possible": "#fdeecb", "Not suitable": "#f8d5d2"}
    out = ["<!doctype html><html lang='en'><meta charset='utf-8'>"
           "<title>Drainage water recycling</title>"
           "<style>body{font:15px/1.5 'Segoe UI',Arial,sans-serif;margin:32px;color:#222}"
           "table{border-collapse:collapse;margin:12px 0}th,td{border:1px solid #ccc;"
           "padding:5px 8px;text-align:right;vertical-align:top}th{background:#13294B;color:#fff;"
           "font-weight:600}td:first-child,td:nth-child(3){text-align:left}h1{color:#13294B}"
           "</style><h1>Drainage water recycling: reservoir sites</h1>",
           "<p>A screen from the DEM and soil maps. Borings, the water table, seepage, wetlands, "
           "utilities and permits must be checked on site before design under NRCS Codes 436 and "
           "378. The ranking cost covers earthwork, inlet pipe and tile moved, and is only for "
           "comparing sites.</p><div style='overflow-x:auto'><table><tr>"]
    out += ["<th>{}</th>".format(e(c[0])) for c in cols]
    out.append("</tr>")
    for r in rows:
        out.append("<tr style='background:{}'>".format(colour.get(r["rating"], "#fff")))
        out += ["<td>{}</td>".format(e(_fmt(r.get(k), d))) for _, k, d in cols]
        out.append("</tr>")
    out.append("</table></div><h2>To check at each site</h2><ul>")
    for r in rows:
        out.append("<li><b>{}</b>: {}</li>".format(
            e(str(r["site"])), e(r.get("flags") or "nothing flagged")))
    out.append("</ul><h2>Settings</h2><table>")
    out += ["<tr><td>{}</td><td>{}</td></tr>".format(e(str(a)), e(str(b))) for a, b in settings]
    out.append("</table></html>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(out))
