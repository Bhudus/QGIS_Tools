"""Local to World Coordinates: the transformation, without QGIS (pure Python + numpy).

A local survey (a total station set up on an assumed origin such as N 5000,
E 5000, elevation 100, with north wherever the crew pointed it) is moved onto a
projected coordinate system by a 2D similarity transformation:

    X = X0 + s * ( (E - E0) * cos(t) + (N - N0) * sin(t) )
    Y = Y0 + s * (-(E - E0) * sin(t) + (N - N0) * cos(t) )

where (E0, N0) is a local point whose world position is (X0, Y0), t is the
rotation (the azimuth of local north in the world grid, degrees clockwise from
grid north) and s the scale: the local-to-map unit factor times any scale factor
(ground to grid, or solved from control). Elevations are shifted by a constant.

The parameters come either from one reference point with a rotation and scale,
or from a least-squares fit to two or more control points known in both systems
(a 4-parameter Helmert transformation, or 3 parameters with the scale held).
"""
import cmath
import math
import re

import numpy as np

# local units -> metres
UNITS = {
    "us_ft": 1200.0 / 3937.0,      # US survey foot
    "ft": 0.3048,                  # international foot
    "m": 1.0,
}
UNIT_LABELS = {"us_ft": "US survey ft", "ft": "ft", "m": "m"}

# column orders of total-station point files (P point number, N northing,
# E easting, Z elevation, D description)
ORDERS = ["PNEZD", "PENZD", "NEZD", "ENZD", "PNED", "PEND"]


class LocalToWorldError(Exception):
    pass


# ====================================================================== point files

def _split(line, delim):
    if delim is None:
        return line.split()
    return [t.strip().strip('"').strip("'") for t in line.split(delim)]


def detect_delimiter(lines):
    """Comma, tab or semicolon if most data lines have one; otherwise white space."""
    sample = [ln for ln in lines if ln.strip()][:50]
    if not sample:
        return None
    for d in (",", "\t", ";"):
        if sum(d in ln for ln in sample) >= 0.8 * len(sample):
            return d
    return None


def _num(tok):
    try:
        v = float(tok)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def parse_points(text, order="PNEZD"):
    """Points of a total-station export, as (points, skipped lines).

    Each point is a dict {id, n, e, z, desc, line}. Lines whose northing or
    easting is not a number (headers, notes) are skipped and counted. A missing
    elevation or description is None / "". With white space between the fields,
    everything after the description column is part of the description.
    """
    order = order.upper()
    if order not in ORDERS:
        raise LocalToWorldError("Unknown column order {}".format(order))
    lines = text.splitlines()
    delim = detect_delimiter(lines)
    idx = {c: order.index(c) for c in order}
    pts, skipped = [], []
    for k, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        toks = _split(raw.strip(), delim)
        n = _num(toks[idx["N"]]) if len(toks) > idx["N"] else None
        e = _num(toks[idx["E"]]) if len(toks) > idx["E"] else None
        if n is None or e is None:
            skipped.append(k)
            continue
        z = None
        if "Z" in idx and len(toks) > idx["Z"]:
            z = _num(toks[idx["Z"]])
        pid = toks[idx["P"]].strip() if "P" in idx and len(toks) > idx["P"] else str(len(pts) + 1)
        desc = ""
        if len(toks) > idx["D"]:
            if delim is None:
                desc = " ".join(toks[idx["D"]:])
            else:                                  # the rest of the line, verbatim
                desc = raw.strip().split(delim, idx["D"])[idx["D"]].strip().strip('"')
        pts.append({"id": pid, "n": n, "e": e, "z": z, "desc": desc, "line": k})
    return pts, skipped


def format_points(points, order="PNEZD", decimals=3, delim=","):
    """Points as text in the given column order (for a data collector)."""
    out = []
    fmt = "{:." + str(int(decimals)) + "f}"
    for p in points:
        row = []
        for c in order.upper():
            if c == "P":
                row.append(str(p["id"]))
            elif c == "N":
                row.append(fmt.format(p["n"]))
            elif c == "E":
                row.append(fmt.format(p["e"]))
            elif c == "Z":
                row.append("" if p.get("z") is None else fmt.format(p["z"]))
            elif c == "D":
                row.append(p.get("desc") or "")
        out.append(delim.join(row))
    return "\n".join(out) + ("\n" if out else "")


# ====================================================================== transformation

class Transform:
    """X = a*E + b*N + c ;  Y = d*E + f*N + g  (a similarity: a = f, b = -d)."""

    def __init__(self, scale, rotation_deg, e0, n0, x0, y0):
        self.scale = float(scale)                  # local units -> map units, overall
        self.rotation = float(rotation_deg) % 360.0
        self.e0, self.n0, self.x0, self.y0 = float(e0), float(n0), float(x0), float(y0)
        t = math.radians(self.rotation)
        s = self.scale
        self.a, self.b = s * math.cos(t), s * math.sin(t)
        self.d, self.f = -s * math.sin(t), s * math.cos(t)
        self.c = self.x0 - self.a * self.e0 - self.b * self.n0
        self.g = self.y0 - self.d * self.e0 - self.f * self.n0

    def apply(self, e, n):
        e = np.asarray(e, dtype=float)
        n = np.asarray(n, dtype=float)
        return self.a * e + self.b * n + self.c, self.d * e + self.f * n + self.g

    def inverse(self, x, y):
        x = np.asarray(x, dtype=float) - self.c
        y = np.asarray(y, dtype=float) - self.g
        det = self.a * self.f - self.b * self.d
        return (self.f * x - self.b * y) / det, (-self.d * x + self.a * y) / det

    def qtransform_args(self):
        """(m11, m12, m21, m22, dx, dy) for QTransform: x' = m11 x + m21 y + dx."""
        return self.a, self.d, self.b, self.f, self.c, self.g


def from_reference(e0, n0, x0, y0, rotation_deg, unit_factor, scale_factor=1.0):
    """Transformation from one reference point, a rotation and a scale factor.

    unit_factor: local units -> map units. scale_factor: any further scale,
    e.g. the combined (ground to grid) factor.
    """
    if unit_factor <= 0 or scale_factor <= 0:
        raise LocalToWorldError("The scale must be positive.")
    return Transform(unit_factor * scale_factor, rotation_deg, e0, n0, x0, y0)


def fit_control(local, world, unit_factor, fixed_scale=None):
    """Least-squares similarity transformation from control points.

    local: [(E, N)] in local units; world: [(X, Y)] in map units. With
    fixed_scale (e.g. 1.0, or the combined factor) only the shift and rotation
    are solved (3 parameters); otherwise the scale too (4 parameters).
    Returns (Transform, info) with info = {scale_factor, residuals [(dX, dY, r)],
    rms, n, dof}.
    """
    p = np.asarray(local, dtype=float).reshape(-1, 2) * float(unit_factor)
    q = np.asarray(world, dtype=float).reshape(-1, 2)
    if len(p) != len(q):
        raise LocalToWorldError("Local and world control lists differ in length.")
    if len(p) < 2:
        raise LocalToWorldError("At least two control points are needed to fit the "
                                "rotation; use the one-point method with a rotation "
                                "instead.")
    pc, qc = p.mean(axis=0), q.mean(axis=0)
    pz = (p[:, 0] - pc[0]) + 1j * (p[:, 1] - pc[1])
    qz = (q[:, 0] - qc[0]) + 1j * (q[:, 1] - qc[1])
    spread = float(np.sum(np.abs(pz) ** 2))
    if spread <= 1e-12 * max(1.0, float(np.max(np.abs(p)))) ** 2:
        raise LocalToWorldError("The control points are all at the same local position.")
    m = complex(np.sum(np.conj(pz) * qz)) / spread
    if fixed_scale is not None:
        if abs(m) < 1e-15:
            raise LocalToWorldError("The control points do not fix a rotation.")
        m = float(fixed_scale) * m / abs(m)
    s = abs(m)                                     # map units per local unit * unit_factor
    phi = cmath.phase(m)                           # counterclockwise
    rotation = (-math.degrees(phi)) % 360.0        # azimuth of local north, clockwise
    e0, n0 = pc / float(unit_factor)
    T = Transform(s * float(unit_factor), rotation, e0, n0, qc[0], qc[1])
    x, y = T.apply(np.asarray(local, dtype=float)[:, 0], np.asarray(local, dtype=float)[:, 1])
    dx, dy = q[:, 0] - x, q[:, 1] - y
    r = np.hypot(dx, dy)
    k = 3 if fixed_scale is not None else 4
    n = len(p)
    info = {
        "scale_factor": s,
        "residuals": [(float(a), float(b), float(c)) for a, b, c in zip(dx, dy, r)],
        "rms": float(math.sqrt(np.mean(r ** 2))),
        "n": n,
        "dof": 2 * n - k,
    }
    return T, info


def check_control(local, world, unit_factor, fixed_scale=None, tolerance=None):
    """Leave-one-out check of every control point.

    Each point is left out in turn, the transformation fitted to the others, and
    the distance from where that fit puts the point to its world position
    measured (its prediction error). A point is flagged when that distance is
    over the tolerance (if given) or, with at least four points, over three times
    the RMS of the fit to the others (a bad point pulls the full fit toward it,
    so its own residual hides it; the prediction error does not).
    Returns [(prediction error or None, flag text)].
    """
    loc = np.asarray(local, dtype=float).reshape(-1, 2)
    wor = np.asarray(world, dtype=float).reshape(-1, 2)
    n = len(loc)
    out = []
    for i in range(n):
        keep = [j for j in range(n) if j != i]
        err, why = None, []
        if len(keep) >= 2:
            try:
                T, info = fit_control(loc[keep], wor[keep], unit_factor, fixed_scale)
            except LocalToWorldError:
                T = None
            if T is not None:
                x, y = T.apply(loc[i, 0], loc[i, 1])
                err = float(math.hypot(wor[i, 0] - x, wor[i, 1] - y))
                if tolerance is not None and err > tolerance:
                    why.append("over tolerance")
                if n >= 4 and info["dof"] >= 2 and err > 3.0 * max(info["rms"], 1e-6):
                    why.append("over 3 x the RMS of the others")
        out.append((err, ", ".join(why)))
    return out


def scale_warning(scale_factor):
    """A note when a solved scale suggests wrong units or a bad control point."""
    s = float(scale_factor)
    for ratio, what in ((0.3048, "the local units may be metres, not feet"),
                        (1 / 0.3048, "the local units may be feet, not metres"),
                        (1200 / 3937 / 0.3048, "US survey vs international feet")):
        if abs(s / ratio - 1) < 0.002 and abs(s - 1) > 0.002:
            return "Solved scale {:.6f}: {}.".format(s, what)
    if abs(s - 1) > 0.002:
        return ("Solved scale {:.6f} is {:+.0f} ppm from 1: check the local units and the "
                "control points.").format(s, (s - 1) * 1e6)
    return None


# ====================================================================== scale and elevation

EARTH_RADIUS = 6371000.0


def elevation_factor(ellipsoid_height_m):
    """Ground to ellipsoid: R / (R + h)."""
    return EARTH_RADIUS / (EARTH_RADIUS + float(ellipsoid_height_m))


def robust_shift(diffs):
    """Median of the differences and their median absolute deviation."""
    d = np.asarray([v for v in diffs if v is not None and math.isfinite(v)], dtype=float)
    if not len(d):
        return None, None, 0
    med = float(np.median(d))
    return med, float(np.median(np.abs(d - med))), len(d)


# ====================================================================== text

def dms(deg):
    """Decimal degrees as d°mm'ss.s\"."""
    sign = "-" if deg < 0 else ""
    a = abs(float(deg))
    d = int(a)
    m = int((a - d) * 60)
    s = (a - d - m / 60.0) * 3600
    if s >= 59.95:
        s = 0.0
        m += 1
    if m >= 60:
        m = 0
        d += 1
    return "{}{}°{:02d}'{:04.1f}\"".format(sign, d, m, s)


def parse_angle(text):
    """Degrees from '12.5', '12 30 00', '12°30'00\"', '12-30-00' or '-12d30m'."""
    t = str(text).strip()
    if not t:
        return 0.0
    v = _num(t)
    if v is not None:
        return v
    neg = t.startswith("-")
    parts = [p for p in re.split(r"[^0-9.]+", t) if p]
    if not parts or len(parts) > 3:
        raise LocalToWorldError("Cannot read the angle '{}'.".format(text))
    vals = [float(p) for p in parts] + [0.0] * (3 - len(parts))
    deg = vals[0] + vals[1] / 60.0 + vals[2] / 3600.0
    return -deg if neg else deg
