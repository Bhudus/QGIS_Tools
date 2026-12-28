# Surface Interpolation - Minimum Curvature / Natural Neighbor / Local Plane Fit (QGIS 3 plugin)

Adds a Processing algorithm that grids scattered point data into a raster using
**minimum curvature** (with optional tension), **natural neighbor (Sibson)** or
**local plane fit** interpolation.

**Processing Toolbox → Surface interpolation → Interpolation → Surface interpolation (minimum curvature / natural neighbor / local plane fit)**

The dialog mirrors the native *IDW interpolation* algorithm:

| Parameter | Notes |
|---|---|
| Input points | Point layer (any CRS) |
| Z value attribute | Numeric field; leave empty to use the Z coordinate of 3D points |
| Interpolation method | Minimum curvature, Natural neighbor (Sibson), or Local plane fit |
| Tension | *Minimum curvature only.* 0 = minimum curvature, 1 = membrane (Laplace) |
| Extent | Optional - defaults to the layer extent |
| Output raster size | Pixel size in layer units; 0 = automatic (~250 cells on the long side) |
| *Advanced:* Maximum iterations, Convergence limit, Relaxation factor | *Minimum curvature only* |
| *Advanced:* Number of nearest points | *Local plane fit only.* Default 12 |
| Interpolated | Output raster (GeoTIFF, or any GDAL format by file extension) |

## Choosing a method

| | Minimum curvature | Natural neighbor | Local plane fit |
|---|---|---|---|
| Character | Global, very smooth spline | Local, weighted average of neighbors | Local, sloping plane through the nearest points |
| Overshoot beyond data range | Possible (reduce with tension) | Never | Limited to half the range of the nearest points |
| Outside the convex hull of the points | Extrapolated (every cell gets a value) | NoData | Extrapolated (every cell gets a value) |
| Honours the data | Within a small tolerance | Exactly | Closely, not exactly |
| Best for | Smooth fields: elevation, potential fields | Irregular or clustered data where artefacts are unacceptable | Quick surfaces of gently sloping land, filled to the edge |

## Install
Download [`min_curvature.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/min_curvature-v1.2.0/min_curvature.zip), then in QGIS use
`Plugins → Manage and Install Plugins → Install from ZIP`, choose `min_curvature.zip`, tick the plugin.
Requires QGIS ≥ 3.16. Only numpy and GDAL are required (both ship with QGIS).
Natural neighbor needs a Delaunay triangulation: scipy is used if installed,
otherwise the GEOS triangulation built into QGIS.

Open it from **Raster → Tile Drainage → Surface Interpolation (Minimum Curvature / Natural Neighbor / Local Plane Fit)…** (a menu shared by the drainage tools in this repository) or from the Processing Toolbox.

## Methods

**Minimum curvature** solves `(1 − T)∇⁴z − T∇²z = 0` on the output grid (13-point
stencil) with successive over-relaxation on a coarse→fine grid hierarchy
(Briggs 1974, Swain 1976, Smith & Wessel 1990).
A best-fit plane is removed first and added back at the end; each data point
constrains its nearest node, corrected with the local gradient (the corrected
values are under-relaxed, and if a grid level ever diverges it is repeated
without the correction, so the solver cannot blow up); points in the
same cell are averaged; edges use linear extrapolation.

**Natural neighbor** computes Sibson weights: the area a new point's Voronoi cell
takes from each neighbor's cell. The computation is vectorised over all cells
(Bowyer-Watson cavity of each cell → stolen-area polygons by the shoelace
formula). Linear surfaces are reproduced exactly. Cells exactly on a data point or in
degenerate (cocircular) configurations fall back to linear interpolation in the
containing triangle. All points of the layer are used - also those outside the
extent, since they influence cells near its edge. Points with identical
coordinates are averaged.

**Local plane fit** (moving least squares) fits a plane by weighted least
squares to the nearest points of each cell (12 by default) and takes its value
at the cell centre. The weight is `(1 - q³)³ / (q + 0.02)²`, where `q` is the
distance divided by the distance to the furthest of those points. Linear
surfaces are reproduced, except well beyond the data. Where the points are nearly in line, their weighted
mean is used. Values are limited to the range of the nearest points plus half
that range on each side. All points of the layer are used, and points with
identical coordinates are averaged. scipy speeds up the search if installed.

`mincurv_core.py`, `natneigh_core.py` and `localplane_core.py` are pure numpy and
usable outside QGIS (`tests/test_core.py`, `tests/test_natneigh.py`,
`tests/test_localplane.py`).
