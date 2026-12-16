"""HTML report and the CSV that the Saturated Buffer Design workbook reads."""
import csv
import html

# (column, decimals); the order is that of the Sites sheet of the workbook
CSV_COLUMNS = [
    ("site", None), ("rating", None), ("drained_ac", 2), ("coef_in_day", 4), ("length_ft", 0),
    ("width_ft", 1), ("k_ft_day", 3), ("restr_ft", 2), ("wt_ft", 2), ("drop_ft", 2),
    ("max_bank_ft", 2), ("om_pct", 2), ("porosity", 3), ("lambda_day", 4), ("no3_mg_l", 2),
    ("structures", 0), ("backed_ft", 0), ("shallow_ft", 0), ("flags", None)]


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
    cols = [("Site", "site", None), ("Rank", "rank", None), ("Rating", "rating", None),
            ("Drained area (ac)", "drained_ac", 1), ("Pipe length (ft)", "length_ft", 0),
            ("Buffer width (ft)", "width_ft", 0), ("Best width (ft)", "opt_width_ft", 0),
            ("K (ft/day)", "k_ft_day", 2), ("Bank height (ft)", "max_bank_ft", 1),
            ("Organic matter (%)", "om_pct", 1), ("Buffer capacity (cu ft/day)", "q_cuft_day", 0),
            ("Share of drainage capacity (%)", "share_pct", 1),
            ("Residence time (days)", "days", 1), ("Nitrate removed in buffer (%)", "removal_pct", 0),
            ("N removed at capacity (lb/day)", "n_lb_day", 2), ("Pipe size (in)", "pipe_in", 0),
            ("Water levels", "structures", 0)]
    colour = {"Good": "#d9efd5", "Possible": "#fdeecb", "Not suitable": "#f8d5d2"}
    out = ["<!doctype html><html lang='en'><meta charset='utf-8'><title>Saturated buffers</title>"
           "<style>body{font:15px/1.5 'Segoe UI',Arial,sans-serif;margin:32px;color:#222}"
           "table{border-collapse:collapse;margin:12px 0}th,td{border:1px solid #ccc;"
           "padding:5px 8px;text-align:right;vertical-align:top}th{background:#13294B;color:#fff;"
           "font-weight:600}td:first-child,td:nth-child(3){text-align:left}h1{color:#13294B}"
           "</style><h1>Saturated buffer sites</h1>",
           "<p>A screen from the DEM and soil maps, after NRCS Code 604 and McEachran et al. "
           "(2020). Soil borings, the restrictive layer, conductivity and bank stability must be "
           "confirmed on site before design.</p><div style='overflow-x:auto'><table><tr>"]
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
