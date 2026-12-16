"""Geometry and earthwork of a rectangular farm reservoir on sloping ground (numpy only).

Lengths and elevations are in feet. The shape is given by its water surface when full: a
rectangle `length` x `width`, `depth` of water over a level floor, and the inside slope.
"""
import math

import numpy as np

SQ_FT_PER_ACRE = 43560.0
CU_FT_PER_CU_YD = 27.0
MIN_FLOOR = 10.0                     # ft, narrowest floor that can be built


def dimensions(area_sqft, ratio):
    """(length, width) of a rectangle with this area and length-to-width ratio."""
    w = math.sqrt(area_sqft / ratio)
    return w * ratio, w


def fit_depth(width, depth, slope):
    """The depth, cut back where the side slopes would meet before the floor."""
    return min(depth, (width - MIN_FLOOR) / (2.0 * slope)) if slope > 0 else depth


def water_area(length, width, depth, slope, below):
    """Water surface (sq ft) `below` ft under the full level."""
    b = min(max(below, 0.0), depth)
    return max(length - 2 * slope * b, 0.0) * max(width - 2 * slope * b, 0.0)


def volume(length, width, depth, slope, below=0.0):
    """Water held (cu ft) with the surface `below` ft under the full level (prismoidal rule)."""
    h = depth - below
    if h <= 0:
        return 0.0
    a = [water_area(length, width, depth, slope, below + h * t) for t in (0.0, 0.5, 1.0)]
    return h / 6.0 * (a[0] + 4 * a[1] + a[2])


class Shape:
    """One reservoir shape: the offsets of its crest and the sample grid around it."""

    def __init__(self, length, width, depth, slope_in, slope_out, freeboard, crest, reach=20.0,
                 cell=None):
        self.length, self.width, self.depth = length, width, depth
        self.zi, self.zo, self.freeboard, self.crest = slope_in, slope_out, freeboard, crest
        self.lip = freeboard * slope_in            # water edge to the inside of the crest
        self.out = self.lip + crest                # water edge to the outside of the crest
        margin = self.out + reach * slope_out
        cell = cell or max(width / 24.0, 4.0)
        nu = int(math.ceil((length + 2 * margin) / cell))
        nv = int(math.ceil((width + 2 * margin) / cell))
        du, dv = (length + 2 * margin) / nu, (width + 2 * margin) / nv
        self.u, self.v = np.meshgrid((np.arange(nu) + .5) * du - length / 2 - margin,
                                     (np.arange(nv) + .5) * dv - width / 2 - margin)
        self.da = du * dv
        self.d = np.maximum(np.abs(self.u) - length / 2, np.abs(self.v) - width / 2)
        d = self.d
        # finished surface relative to the full level, inside the outer edge of the crest
        self.rel = np.where(d <= self.lip, np.maximum(d / slope_in, -depth), freeboard)
        self.inner = d <= self.out
        self.run = np.maximum(d - self.out, 0.0) / slope_out

    def points(self, x, y, angle):
        """Map coordinates of the sample grid: centre (x, y), long side at `angle` (radians)."""
        c, s = math.cos(angle), math.sin(angle)
        return x + self.u * c - self.v * s, y + self.u * s + self.v * c

    def finished(self, ground, full):
        """Finished ground for a full water level: the outside slope runs down or up to meet
        the ground."""
        top = full + self.freeboard
        outside = np.clip(ground, top - self.run, top + self.run)
        return np.where(self.inner, full + self.rel, outside)

    def earthwork(self, ground, full):
        """(cut, fill) in cubic feet."""
        diff = self.finished(ground, full) - ground
        return (float(-diff[diff < 0].sum()) * self.da, float(diff[diff > 0].sum()) * self.da)

    def balance(self, ground, shrink):
        """Full level at which the cut makes the fill. `shrink`: cut needed per unit of fill."""
        lo, hi = float(ground.min()) - self.freeboard - 5.0, float(ground.max()) + self.depth + 5.0
        for _ in range(40):
            mid = (lo + hi) / 2
            cut, fill = self.earthwork(ground, mid)
            if cut > shrink * fill:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    def evaluate(self, ground, full):
        """Earthwork, embankment height and footprint at a full level."""
        cut, fill = self.earthwork(ground, full)
        diff = np.abs(self.finished(ground, full) - ground)
        edge = (np.abs(self.d - self.out) <= max(math.sqrt(self.da), 4.0))
        low = float(ground[edge].min())
        moved = self.inner | (diff > 0.05)
        # an earthwork that has not met the ground at the rim of the grid runs past it
        rim = np.zeros_like(moved)
        rim[0, :] = rim[-1, :] = rim[:, 0] = rim[:, -1] = True
        u, v = self.u[moved], self.v[moved]
        h = math.sqrt(self.da) / 2
        return {"full": full, "cut": cut, "fill": fill, "ties_in": not bool((moved & rim).any()),
                "bank_ft": max(full + self.freeboard - low, 0.0),
                "water_above_ft": full - low,
                "floor": full - self.depth,
                "floor_below_ft": float(ground[self.d <= -self.depth * self.zi].mean())
                - (full - self.depth) if (self.d <= -self.depth * self.zi).any() else self.depth,
                "box": (float(u.min()) - h, float(v.min()) - h, float(u.max()) + h,
                        float(v.max()) + h)}


def corners(box, x, y, angle):
    """Map coordinates of a box given in the shape's own axes."""
    c, s = math.cos(angle), math.sin(angle)
    u0, v0, u1, v1 = box
    return [(x + u * c - v * s, y + u * s + v * c)
            for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]


def box_at(length, width, offset):
    return (-length / 2 - offset, -width / 2 - offset, length / 2 + offset, width / 2 + offset)


def ground_slope(shape, ground):
    """Slope (%) of the plane through the ground under the reservoir."""
    m = shape.inner
    a = np.c_[shape.u[m], shape.v[m], np.ones(int(m.sum()))]
    s = np.linalg.lstsq(a, ground[m], rcond=None)[0]
    return 100.0 * math.hypot(s[0], s[1])


def stage_table(length, width, depth, slope, full, steps=10):
    """[(elevation, depth, surface ac, volume ac-ft), ...] from empty to full."""
    out = []
    for i in range(steps + 1):
        h = depth * i / steps
        out.append((full - depth + h, h,
                    water_area(length, width, depth, slope, depth - h) / SQ_FT_PER_ACRE,
                    volume(length, width, depth, slope, depth - h) / SQ_FT_PER_ACRE))
    return out
