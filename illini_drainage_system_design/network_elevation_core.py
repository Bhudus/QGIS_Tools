# -*- coding: utf-8 -*-
"""
DEM sampling and segment statistics for Routine H (Network Elevation Exports).

Pure Python, no QGIS imports, so it can be unit-tested outside QGIS.

GridSampler reads elevations from a north-up raster grid held in memory:
  get(row, col) -> value or None (None for no-data)
  x0, y_top     coordinates of the grid's top-left corner
  px, py        pixel width and height (both positive)
Nearest takes the value of the pixel the point falls in (as QGIS "Drape"
did). Bilinear interpolates between the four nearest pixel centres, and
falls back to nearest at the edge of the grid or next to no-data.

segment_profile works on one line (its vertices in the line layer's
projected CRS) with a sample(x, y) function that returns an elevation or None.
"""

import math


class GridSampler:
    def __init__(self, get, x0, y_top, px, py, ncols, nrows, bilinear=False):
        self.get, self.x0, self.y_top = get, x0, y_top
        self.px, self.py, self.ncols, self.nrows = px, py, ncols, nrows
        self.bilinear = bilinear

    def _cell(self, r, c):
        if 0 <= r < self.nrows and 0 <= c < self.ncols:
            return self.get(r, c)
        return None

    def nearest(self, x, y):
        c = int(math.floor((x - self.x0) / self.px))
        r = int(math.floor((self.y_top - y) / self.py))
        return self._cell(r, c)

    def interpolate(self, x, y):
        fx = (x - self.x0) / self.px - 0.5
        fy = (self.y_top - y) / self.py - 0.5
        c0, r0 = int(math.floor(fx)), int(math.floor(fy))
        t, u = fx - c0, fy - r0
        v00, v01 = self._cell(r0, c0), self._cell(r0, c0 + 1)
        v10, v11 = self._cell(r0 + 1, c0), self._cell(r0 + 1, c0 + 1)
        if None in (v00, v01, v10, v11):
            return self.nearest(x, y)
        return (v00 * (1 - t) * (1 - u) + v01 * t * (1 - u) +
                v10 * (1 - t) * u + v11 * t * u)

    def __call__(self, x, y):
        return self.interpolate(x, y) if self.bilinear else self.nearest(x, y)


def _stations(vertices, spacing):
    """Points every `spacing` along the line, plus every vertex, as
    (distance along the line, x, y, is_vertex). Distances are planimetric."""
    out = [(0.0, vertices[0][0], vertices[0][1], True)]
    dist = 0.0
    next_station = spacing if spacing > 0 else float('inf')
    for (xa, ya), (xb, yb) in zip(vertices[:-1], vertices[1:]):
        seg = math.hypot(xb - xa, yb - ya)
        if seg == 0:
            out.append((dist, xb, yb, True))   # keep one station per vertex
            continue
        while next_station < dist + seg - 1e-9:
            t = (next_station - dist) / seg
            out.append((next_station, xa + t * (xb - xa), ya + t * (yb - ya), False))
            next_station += spacing
        dist += seg
        out.append((dist, xb, yb, True))
        if next_station <= dist + 1e-9:
            next_station = dist + spacing
    return out


def segment_profile(vertices, sample, spacing):
    """
    vertices: [(x, y), ...] of one line (one part), in a projected CRS
    sample:   function (x, y) -> elevation or None
    spacing:  distance between profile points (layer units); 0 = vertices only
    Returns a dict:
      length        planimetric length (layer units)
      elev_first, elev_last   elevation at the first and last vertex (None if no data)
      elev_min      lowest elevation found along the line (profile and vertices)
      dist_min      distance from the first vertex to that lowest point
      slope         abs(elev_first - elev_last) / length (a fraction), or None
      vertex_z      elevation at each vertex (None where no data)
      profile       [(dist, dist_surf, x, y, z)] at every station; z None where no data
      nodata_points number of stations with no data
    """
    pts = [(float(x), float(y)) for x, y in vertices]
    stations = _stations(pts, spacing)
    profile, vertex_z = [], []
    dist_surf, prev = 0.0, None
    nodata = 0
    for d, x, y, is_vertex in stations:
        z = sample(x, y)
        if z is not None and (isinstance(z, float) and math.isnan(z)):
            z = None
        if z is None:
            nodata += 1
        if prev is not None:
            dz = (z - prev[2]) if (z is not None and prev[2] is not None) else 0.0
            dist_surf += math.hypot(d - prev[0], dz)
        profile.append((d, dist_surf, x, y, z))
        if is_vertex:
            vertex_z.append(z)
        prev = (d, None, z)
    length = stations[-1][0]
    first, last = profile[0][4], profile[-1][4]
    valid = [(p[4], p[0]) for p in profile if p[4] is not None]
    elev_min, dist_min = (min(valid) if valid else (None, None))
    slope = None
    if first is not None and last is not None and length > 0:
        slope = abs(first - last) / length
    return {'length': length, 'elev_first': first, 'elev_last': last,
            'elev_min': elev_min, 'dist_min': dist_min, 'slope': slope,
            'vertex_z': vertex_z, 'profile': profile, 'nodata_points': nodata}
