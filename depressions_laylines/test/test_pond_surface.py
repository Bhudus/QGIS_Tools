"""Checks of terrain.pond_surface (no QGIS needed).

    python3 depressions_laylines/test/test_pond_surface.py
"""
import importlib
import os
import sys
import types

import numpy as np

pkg = types.ModuleType("dl_alg")               # the modules without the QGIS plugin
pkg.__path__ = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "algorithms")]
sys.modules["dl_alg"] = pkg
T = importlib.import_module("dl_alg.terrain")
fill = importlib.import_module("dl_alg.sinkfill").fill_sinks_wang_liu

CELL = 3.0
Y, X = np.mgrid[0:150, 0:300]


def flat_field():
    """A field at 0.05% with a 2 ft deep pond and some roughness."""
    z = 100 + 0.0005 * CELL * (300 - X) + np.random.default_rng(1).normal(size=X.shape) * 0.03
    r = np.hypot(X - 90, Y - 75) / 30
    return np.where(r < 1, np.minimum(z, 98.4 + 2 * r ** 2), z)


def test_ramp_left_out():
    z = flat_field()
    no = np.zeros(z.shape, bool)
    no[60:70, 200:210] = True
    level = fill(z, no, CELL)
    ramped = fill(z, no, CELL, 0.06)
    assert (ramped - level).max() > 0.2                    # what used to be counted as depth
    assert np.array_equal(T.pond_surface(z, no, CELL), level)
    given = T.pond_surface(z, no, CELL, ramped)
    inner = np.s_[5:-5, 5:-5]
    assert np.abs(given - level)[inner][~no[inner]].max() < 0.02


def test_level_filled_dem_is_kept():
    """A level filled DEM clipped from a larger one keeps ponds that cross the clip."""
    z = flat_field()
    no = np.zeros(z.shape, bool)
    level = fill(z, no, CELL)
    cut = np.s_[:, 90:]                                    # through the pond
    got = T.pond_surface(z[cut], no[cut], CELL, level[cut])
    assert np.allclose(got, level[cut])
    assert (level[cut] - fill(z[cut], no[cut], CELL)).max() > 1.0   # lost by filling alone


if __name__ == "__main__":
    for name, f in sorted(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            print("ok", name)
