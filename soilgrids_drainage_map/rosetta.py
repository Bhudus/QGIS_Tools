"""Ksat and unsaturated parameters from Rosetta 3 (USDA-ARS web service), with class averages as fallback."""
import math

from .texture import class_ksat_m_day, classify
from .upflux import class_params

ROSETTA3_URL = "https://www.handbook60.org/api/v1/rosetta/3"


def ksat_for_layers(rows, post_json):
    """Saturated hydraulic conductivity (m/day) for each layer.

    rows: list of (sand, silt, clay, bulk_density) in %, %, %, g/cm3.
    post_json: function(url, payload) -> parsed JSON, so the network call can
        go through QGIS (proxy settings) or be replaced in tests.
    Returns (Ksat, low, high, unsat, source text). Ksat, low and high are
    lists in m/day. Uses the Rosetta 3 SSC+BD model in one request. Low and
    high are the mean of log10(Ksat) minus and plus one standard deviation of
    Rosetta's bootstrap estimate, when the service returns it (otherwise
    None). unsat is a list of (alpha 1/cm, n, K0 cm/day, L) for the upward-flux
    calculation: Rosetta 3's own values when it returns K0 and L, otherwise
    Rosetta 3 class averages for the layer's texture. If the service fails,
    everything comes from Rosetta class averages by texture, with no range.
    """
    if not rows:
        return [], [], [], [], "none"
    payload = {"soildata": [[round(s, 2), round(si, 2), round(c, 2), round(bd, 3)]
                            for s, si, c, bd in rows]}
    try:
        resp = post_json(ROSETTA3_URL, payload)
        vg = resp.get("van_genuchten_params") if isinstance(resp, dict) else None
        if not vg or len(vg) != len(rows):
            raise RuntimeError("unexpected Rosetta 3 response")
        sd = resp.get("stdev")
        if not isinstance(sd, list) or len(sd) != len(rows):
            sd = [None] * len(rows)
        out, low, high, unsat = [], [], [], []
        for p, s, row in zip(vg, sd, rows):
            log_ks = float(p[4])  # log10(Ks, cm/day)
            if math.isnan(log_ks):
                raise RuntimeError("Rosetta 3 returned NaN")
            out.append(10 ** log_ks / 100.0)
            try:
                s_ks = float(s[4])  # standard deviation of log10(Ks)
                ok = not math.isnan(s_ks) and s_ks >= 0
            except (TypeError, ValueError, IndexError):
                ok = False
            low.append(10 ** (log_ks - s_ks) / 100.0 if ok else None)
            high.append(10 ** (log_ks + s_ks) / 100.0 if ok else None)
            unsat.append(_unsat_from_response(p, log_ks) or class_params(classify(*row[:3])))
        return out, low, high, unsat, "Rosetta 3 (sand, silt, clay, bulk density)"
    except Exception as e:  # network, service or format problem
        out = [class_ksat_m_day(classify(s, si, c)) for s, si, c, _ in rows]
        none = [None] * len(rows)
        unsat = [class_params(classify(s, si, c)) for s, si, c, _ in rows]
        return out, none, list(none), unsat, f"Rosetta class averages (Rosetta 3 unavailable: {str(e)[:120]})"


def _unsat_from_response(p, log_ks):
    """(alpha, n, K0, L) from a Rosetta 3 response row, or None if it has no
    usable K0 and L. Rows are log10 estimates: theta_r, theta_s, log10(alpha),
    log10(n), log10(Ks), then log10(K0) and L when the service returns them."""
    try:
        la, ln, lko, L = float(p[2]), float(p[3]), float(p[5]), float(p[6])
    except (TypeError, ValueError, IndexError):
        return None
    if any(math.isnan(v) for v in (la, ln, lko, L)) or ln <= 0 or lko > log_ks + 1.0:
        return None  # not log10 values, or K0 far above Ks: don't trust it
    return (10 ** la, 10 ** ln, 10 ** lko, L)
