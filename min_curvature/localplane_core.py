# -*- coding: utf-8 -*-
"""
Local plane fit (moving least squares) on a regular grid - numpy only.

Each grid node gets the value, at that node, of a sloping plane fitted by
weighted least squares to its k nearest data points.  With d the distance to a
point and h the distance to the furthest of the k points, the weight is

        (1 - (d / h)^3)^3 / (d / h + 0.02)^2

so close points dominate and the furthest one counts for almost nothing.

* Linear surfaces are reproduced, except beyond the data where the limit
  below applies.
* The surface passes very close to each data point, but not exactly through it.
* Where the neighbors are nearly in line a plane is not defined, and the
  weighted mean is used instead.
* Values are limited to the range of the k neighbors widened by half that range
  on each side, which bounds the extrapolation.
"""
import numpy as np


class Canceled(Exception):
    """Raised when the caller requests cancellation."""


def _finder(px, py, k):
    """Function (x, y) -> (distances, indices) of the k nearest points."""
    try:
        from scipy.spatial import cKDTree
    except ImportError:
        def brute(x, y):
            d2 = (x[:, None] - px) ** 2 + (y[:, None] - py) ** 2
            i = np.argpartition(d2, k - 1, axis=1)[:, :k]
            return np.sqrt(np.take_along_axis(d2, i, 1)), i
        return brute, max(1, int(4000000 // px.size))
    tree = cKDTree(np.column_stack((px, py)))
    return (lambda x, y: tree.query(np.column_stack((x, y)), k=k)), 100000


def local_plane_grid(px, py, pz, xmin, ymax, cell, nrows, ncols, neighbors=12,
                     progress=None, log=None, cancelled=None):
    """
    Parameters
    ----------
    px, py, pz : 1-d arrays of UNIQUE points (see natneigh_core.dedupe_points)
    xmin, ymax, cell, nrows, ncols : grid definition; cell (row, col) has its
                 centre at (xmin + (col+.5)*cell, ymax - (row+.5)*cell)
    neighbors  : number of nearest points used for each node

    Returns an (nrows, ncols) float64 array with a value in every cell.
    """
    progress = progress or (lambda f: None)
    log = log or (lambda s: None)
    cancelled = cancelled or (lambda: False)

    px = np.asarray(px, dtype=np.float64)
    py = np.asarray(py, dtype=np.float64)
    pz = np.asarray(pz, dtype=np.float64)
    if px.size < 3:
        raise ValueError("At least 3 points are required.")
    k = min(int(neighbors), px.size)
    if k < 3:
        raise ValueError("At least 3 neighbors are required.")
    # With no point beyond the k-th one, keep its weight above zero.
    reach = 1.5 if k == px.size else 1.0001
    find, chunk = _finder(px, py, k)

    total = nrows * ncols
    out = np.empty(total)
    for a in range(0, total, chunk):
        if cancelled():
            raise Canceled()
        n = np.arange(a, min(a + chunk, total))
        x = xmin + (n % ncols + 0.5) * cell
        y = ymax - (n // ncols + 0.5) * cell
        d, i = find(x, y)
        q = d / (d.max(axis=1, keepdims=True) * reach + 1e-9 * cell)
        w = (1.0 - q ** 3) ** 3 / (q + 0.02) ** 2
        w /= w.sum(axis=1, keepdims=True)
        dx, dy, z = px[i] - x[:, None], py[i] - y[:, None], pz[i]
        mx, my, mz = (w * dx).sum(1), (w * dy).sum(1), (w * z).sum(1)
        ex, ey, ez = dx - mx[:, None], dy - my[:, None], z - mz[:, None]
        cxx, cyy, cxy = (w * ex * ex).sum(1), (w * ey * ey).sum(1), (w * ex * ey).sum(1)
        cxz, cyz = (w * ex * ez).sum(1), (w * ey * ez).sum(1)
        ridge = 1e-6 * (cxx + cyy) + 1e-300
        cxx, cyy = cxx + ridge, cyy + ridge
        det = cxx * cyy - cxy ** 2
        ok = det > 1e-3 * cxx * cyy
        det = np.where(ok, det, 1.0)
        bx = np.where(ok, (cxz * cyy - cyz * cxy) / det, 0.0)
        by = np.where(ok, (cyz * cxx - cxz * cxy) / det, 0.0)
        lo, hi = z.min(axis=1), z.max(axis=1)
        half = 0.5 * (hi - lo)
        out[n] = np.clip(mz - bx * mx - by * my, lo - half, hi + half)
        progress((a + n.size) / float(total))
    log("Local plane fit: %d nearest points per cell" % k)
    return out.reshape(nrows, ncols)
