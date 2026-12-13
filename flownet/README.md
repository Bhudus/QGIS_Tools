# Flow Net

**QGIS plugin** · Version 1.2 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/releases/download/flownet-v1.2/flownet.zip)

Draws a flow net from the two grids written by the
[Tile Flow Net](../spreadsheets/tile_flownet/) Excel workbook, which solves 2-D steady
free-surface (water table) flow between parallel tile drains:

* `FreeSurface_Head.asc` and `FreeSurface_Psi.asc` – drainage
* `Subirrigation_Head.asc` and `Subirrigation_Psi.asc` – subirrigation

Head is in ft; the stream function is in ft²/day and blank inside the drain.
Equipotentials are contours of head; streamlines are contours of the stream function.
For drainage every streamline starts where recharge enters the water table and ends at
the drain; for subirrigation it starts at the drain and ends where the ET leaves the
water table (the stream function is then negative, and the lines are spaced by its size).

## Install

In QGIS: **Plugins → Manage and Install Plugins → Install from ZIP**, pick `flownet.zip`.
The tool appears in the Processing Toolbox under **Flow net → Groundwater**, and under
**Plugins → Flow Net**.

## Use

| Input | What it does |
|---|---|
| Head grid, Stream function grid | The two `.asc` files from the same run of the workbook, drainage or subirrigation (they are checked to be the same grid) |
| Vertical exaggeration | Multiplies every elevation (default 10). The section is a few feet deep and tens of feet wide, so without it the net is a thin strip. Right angles and squares are stretched by the same factor; use 1 to check them |
| Number of equal head drops | Equipotentials split the head range into equal drops (default 10) |
| K for a square flow net | In in/hr as in the workbook. When given, streamlines are spaced so ΔΨ = K·ΔH and the cells are curvilinear squares at true scale (the last channel is usually partial); 0 uses the number of flow channels |
| Number of equal flow channels | Used when K = 0 (default 10) |
| Mirror about the midpoint | Shows the full spacing from drain to drain (default on) |
| CRS | Only a label: coordinates are local ft (x from the midpoint, y = height above the impermeable layer × exaggeration). Pick a CRS in feet for scale bars in feet |

Outputs, styled when loaded: **Equipotentials** (blue dashed, labelled with head),
**Streamlines** (red), **Section outline** (black: impermeable layer, drain planes and the
water table, taken exactly from the head grid because head equals elevation on the water
table), **Drain** (grey polygon), and optionally an exaggerated **head raster** (GeoTIFF)
for colour shading.

## Code

`flownet_core.py` reads the grids, picks the contour levels and builds the outline (no
QGIS imports, so it can be tested on its own); `flownet_algorithm.py` is the Processing
algorithm (GDAL contouring, outputs and styling); `flownet_provider.py` and
`flownet_plugin.py` register it.

## Versions

* **1.2** – Subirrigation grids (workbook v2): streamlines for a negative stream function.
* **1.1** – Accepts the drain hole in the stream-function grid, so streamlines end at the
  drain, and adds the Drain layer.
* **1.0** – First release.
