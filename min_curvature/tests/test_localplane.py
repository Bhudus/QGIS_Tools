"""Standalone checks for the local plane fit (needs numpy only):
    python tests/test_localplane.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import localplane_core  # noqa: E402
from localplane_core import local_plane_grid  # noqa: E402


def surface(x, y):
    return 50 + 0.3 * x - 0.1 * y + 20 * np.sin(x / 25) * np.cos(y / 35)


def main():
    rng = np.random.default_rng(1)
    W, H, cell = 100.0, 80.0, 0.5
    nr, nc = int(H / cell), int(W / cell)
    xs, ys = (np.arange(nc) + 0.5) * cell, H - (np.arange(nr) + 0.5) * cell
    X, Y = np.meshgrid(xs, ys)
    px, py = rng.uniform(0, W, 500), rng.uniform(0, H, 500)

    # 1. accuracy on a smooth surface
    Z = local_plane_grid(px, py, surface(px, py), 0, H, cell, nr, nc)
    rmse = np.sqrt(np.mean((Z - surface(X, Y))[10:-10, 10:-10] ** 2))
    print('RMSE: %.4f' % rmse)
    assert np.isfinite(Z).all() and rmse < 0.3

    # 2. planes are reproduced, also in large projected coordinates
    ox, oy = 450000.0, 4650000.0
    P = local_plane_grid(px + ox, py + oy, 300 + 0.002 * px - 0.001 * py, ox, oy + H, cell, nr, nc)
    # (a few corner cells beyond the data meet the extrapolation limit)
    err = np.abs(P - (300 + 0.002 * X - 0.001 * Y))[10:-10, 10:-10].max()
    print('plane: %.1e' % err)
    assert err < 1e-5

    # 3. the search without scipy gives the same surface
    keep = localplane_core._finder
    sys.modules['scipy.spatial'], old = None, sys.modules.get('scipy.spatial')
    try:
        assert keep(px, py, 12)[1] < 100000
        B = local_plane_grid(px, py, surface(px, py), 0, H, cell, nr, nc)
    finally:
        if old is None:
            del sys.modules['scipy.spatial']
        else:
            sys.modules['scipy.spatial'] = old
    assert np.abs(B - Z).max() < 1e-9

    # 4. few points, points in line, and extrapolation stay finite and bounded
    T = local_plane_grid([0, 10, 0], [0, 0, 10], [1.0, 2.0, 3.0], 0, 10, 1.0, 10, 10)
    assert np.abs(T[9, 0] - 1.15) < 1e-3
    L = local_plane_grid(np.arange(20.0), np.zeros(20), np.arange(20.0), 0, 10, 1.0, 20, 20)
    assert np.isfinite(L).all()
    E = local_plane_grid(px, py, surface(px, py), -200, 280, 5.0, 96, 100)
    s = surface(px, py)
    assert E.min() >= s.min() - np.ptp(s) and E.max() <= s.max() + np.ptp(s)
    print('OK')


if __name__ == '__main__':
    main()
