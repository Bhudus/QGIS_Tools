"""Fitting a scanned tile map to the ground from control point pairs (pure numpy).

Each pair is (source x, source y) on the scan, as placed on the map, and
(target x, target y) where that point really is. Methods, by the least number of
pairs they need:

- "helmert" (2): shift, rotation and one scale; keeps the drawing's shape.
- "affine" (3): also a scale in each direction and shear (1st order polynomial).
- "poly2" (6): 2nd order polynomial, for paper that has stretched or a hand
  drawing that is not to scale.

The residual of each pair (the distance between its target and where the fit
puts its source) shows pairs that were misplaced.
"""
import math

import numpy as np

MIN_PAIRS = {"helmert": 2, "affine": 3, "poly2": 6}


def _design(x, y, method):
    one = np.ones_like(x)
    if method == "affine":
        return np.column_stack([one, x, y])
    if method == "poly2":
        return np.column_stack([one, x, y, x * x, x * y, y * y])
    raise ValueError(method)


def fit(src, dst, method="affine"):
    """Least-squares transform from src to dst points ([(x, y), ...]).

    Returns a dict: method, params, residuals (per pair, target units), rms,
    and for helmert/affine the scale and rotation (degrees counterclockwise).
    Coordinates are centred internally for numerical stability.
    """
    src = np.asarray(src, float)
    dst = np.asarray(dst, float)
    n = len(src)
    if n < MIN_PAIRS[method]:
        raise ValueError("{} needs at least {} control point pairs, got {}".format(
            method, MIN_PAIRS[method], n))
    cs, cd = src.mean(0), dst.mean(0)
    s, d = src - cs, dst - cd
    res = {"method": method, "cs": cs, "cd": cd}
    if method == "helmert":
        # x' = a x - b y ; y' = b x + a y
        A = np.zeros((2 * n, 2))
        A[0::2, 0], A[0::2, 1] = s[:, 0], -s[:, 1]
        A[1::2, 0], A[1::2, 1] = s[:, 1], s[:, 0]
        a, b = np.linalg.lstsq(A, d.reshape(-1), rcond=None)[0]
        res["params"] = (a, b)
        res["scale"] = math.hypot(a, b)
        res["rotation"] = math.degrees(math.atan2(b, a))
    else:
        M = _design(s[:, 0], s[:, 1], method)
        px = np.linalg.lstsq(M, d[:, 0], rcond=None)[0]
        py = np.linalg.lstsq(M, d[:, 1], rcond=None)[0]
        res["params"] = (px, py)
        if method == "affine":
            sx = math.hypot(px[1], py[1])
            sy = math.hypot(px[2], py[2])
            res["scale"] = math.sqrt(abs(px[1] * py[2] - px[2] * py[1]))
            res["scale_xy"] = (sx, sy)
            res["rotation"] = math.degrees(math.atan2(py[1], px[1]))
    pred = apply(res, src)
    r = np.hypot(*(pred - dst).T)
    res["residuals"] = r.tolist()
    dof = 2 * n - {"helmert": 4, "affine": 6, "poly2": 12}[method]
    res["rms"] = float(math.sqrt((r * r).sum() / n)) if n else 0.0
    res["dof"] = dof
    return res


def apply(t, pts):
    """Apply a fitted transform to [(x, y), ...]; returns an (n, 2) array."""
    p = np.asarray(pts, float) - t["cs"]
    if t["method"] == "helmert":
        a, b = t["params"]
        out = np.column_stack([a * p[:, 0] - b * p[:, 1], b * p[:, 0] + a * p[:, 1]])
    else:
        M = _design(p[:, 0], p[:, 1], t["method"])
        px, py = t["params"]
        out = np.column_stack([M @ px, M @ py])
    return out + t["cd"]


def geotransform_for_affine(t, src_gt):
    """GDAL geotransform of the scan after an affine or Helmert fit.

    src_gt: the scan's current (placed) geotransform. The composition of the
    pixel -> placed map and placed map -> ground affines is itself affine.
    """
    x0, a1, a2, y0, b1, b2 = src_gt
    o = apply(t, [(x0, y0)])[0]
    ex = apply(t, [(x0 + a1, y0 + b1)])[0] - o        # one pixel along a row
    ey = apply(t, [(x0 + a2, y0 + b2)])[0] - o        # one pixel down a column
    return (o[0], ex[0], ey[0], o[1], ex[1], ey[1])


def place(width, height, extent, rotation_deg=0.0, margin=0.0):
    """Geotransform that fits a width x height image inside extent (xmin, ymin,
    xmax, ymax), keeping its aspect, centred, turned rotation_deg clockwise."""
    xmin, ymin, xmax, ymax = extent
    w, h = (xmax - xmin) * (1 - 2 * margin), (ymax - ymin) * (1 - 2 * margin)
    th = math.radians(rotation_deg)
    c, s = abs(math.cos(th)), abs(math.sin(th))
    bw, bh = width * c + height * s, width * s + height * c    # rotated box, pixels
    px = min(w / bw, h / bh)
    cx, cy = (xmin + xmax) / 2.0, (ymin + ymax) / 2.0
    # pixel (col, row) -> map: centre offset, rotate clockwise
    ct, st = math.cos(th), math.sin(th)
    a1, b1 = px * ct, -px * st          # along a row (east when unrotated)
    a2, b2 = -px * st, -px * ct         # down a column (south when unrotated)
    x0 = cx - (a1 * width + a2 * height) / 2.0
    y0 = cy - (b1 * width + b2 * height) / 2.0
    return (x0, a1, a2, y0, b1, b2)


def to_pixel(gt, x, y):
    """Map to fractional (col, row) for a geotransform with rotation terms."""
    x0, a1, a2, y0, b1, b2 = gt
    det = a1 * b2 - a2 * b1
    dx, dy = x - x0, y - y0
    return ((b2 * dx - a2 * dy) / det, (-b1 * dx + a1 * dy) / det)


def ink_mask(rgb, color, tol):
    """Pixels whose colour is within tol (0-441 RGB distance) of color (r, g, b).

    rgb: (3, rows, cols) array. A tolerance from a few dozen works for printed
    or inked lines on a clean scan.
    """
    r, g, b = (rgb[i].astype(float) for i in range(3))
    d = np.sqrt((r - color[0]) ** 2 + (g - color[1]) ** 2 + (b - color[2]) ** 2)
    return d <= tol
