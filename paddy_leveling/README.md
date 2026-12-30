# Paddy Drainage and Leveling 0.6.0

A QGIS plugin for laying out, leveling and draining rice plots in the lowlands of Sierra Leone. It works in metres, centimetres and cubic metres.

## Install

1. Download [`paddy_leveling.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/paddy_leveling-v0.6.0/paddy_leveling.zip).
2. In QGIS, open Plugins > Manage and Install Plugins > Install from ZIP.
3. Choose `paddy_leveling.zip` and click Install Plugin.

The tools appear under Plugins > Paddy Drainage and Leveling and in the Processing Toolbox. The same menu loads practice data, which is made up.

## Steps

1. **Turn survey points into a surface.** Choose local plane fit (default), natural neighbor or minimum curvature. Check the reported error, any "height jump" warning and the "Points to check" layer. To leave out wrong points, tick "Leave out points that disagree with their neighbors".
2. **Add field canals at intervals**, if you want them. Choose drainage, irrigation, or the two in turn, and the distance between canals. If you have not drawn a main canal, tick "Create the main canal", and click the outlet or water source if you know it. Then walk the line, edit it, and give it as the main canal in a second run.
3. **Lay out plots along the contour**, or digitize plots that already exist. Give it the canals from step 2, or lines you drew.
4. **Level the plots and size the bunds.** The report lists soil, labor, bund size, drainage and irrigation reach for each plot. Use the same canals.
5. **Make stakeout points**, 5 or 10 m apart.
6. **Check finished work against the design.** The 2.5 cm tolerance matches the 5 cm target below.

Use a projected coordinate system such as UTM (EPSG:32628 or EPSG:32629). Satellite elevation models are too coarse for this work. The default grid cell is 10 m, which suits a first look at a large site. For the final design of one block, set the grid cell to 1 m in every tool and 0.5 m for leveling: plots are often only 15 to 30 m wide, and a 10 m cell gives rough plot edges and other plot sizes and soil volumes. Use a survey surface at least as fine as the design.

## Starting values to check locally

| Setting | Default | Basis |
|---|---|---|
| Height difference inside a plot | 5 cm target, 10 cm at most | JICA / Ministry of Agriculture rice package, Sierra Leone |
| Cut:fill ratio | 1.2 | Inside the FAO range of 1.1 to 1.5 |
| Deepest cut | 10 cm | Planning assumption; set it from topsoil depth |
| Bund height, width and side slope | 20 cm, 30 cm, 1:1 | Planning assumption |
| Work rate | 2 m³ per person per day | Planning assumption |
| Height step between bunds | 15 cm | Planning assumption |
| Distance between field canals | 50 m | Planning assumption; depends on soil, rainfall and water source |
| Depth of field drains and main drain | 50 cm and 80 cm | Planning assumption |
| Least slope along canals | 0.1% | Planning assumption |
| Irrigation water above ground | up to 25 cm | Planning assumption |
| Canal bottom width and side slope | 30 cm, 1:1 | Planning assumption |

## What it does not do

- Calculate canal flow, seepage or the right canal spacing.
- Size spillways, or model rainfall and flooding.
- Check that a canal you drew yourself is deep enough. Canals from step 2 carry their own levels, so those are checked.
- Lay out the supply canal along the edge that feeds alternating irrigation canals.
- Follow side valleys when it creates a main drain, or check that the outlet and water source it picks exist. Draw those canals yourself.

## How it works

- **Surface methods.** Local plane fit weights the 12 nearest points by distance. Natural neighbor honors every point and never leaves the range of the points around it; local plane fit fills any area outside the outermost points. Minimum curvature is the smoothest and can overshoot; its tension is 0 unless you raise it. Point spacing usually matters more than the method.
- **Elevation maps** load with the hypsometric colors of the LiDAR Field DEM plugin: green on low ground through yellow to brown on high ground, over the 2nd to 98th percentile of the ground inside the area. The design uses the range of the ground, so a color means the same height on both.
- **Expected error** comes from leaving out a tenth of the points at a time and predicting them from the rest. All methods use the same groups, so you can compare them.
- **Points that disagree with their neighbors** differ from a plane through the 12 nearest points by more than about five times the usual difference. If you choose to leave them out, each one is checked again without the others, because a wrong point also makes the good points beside it look wrong. Only those that still disagree are left out. Shots on bunds, ditches and mounds can be left out too, so look at the "Points to check" layer.
- **Disagreement between methods** is an optional map, in centimetres. Survey more points where it is high.
- **Layout** cuts the lowland into contour bands, then into plots within the size limits.
- **Created main canals.** A main drain follows the line that gathers the most ground on its way to the outlet, rounded off, and stops where less than 3% of the area is left above it. For irrigation, the lowest line parts the area into sides, and a supply canal follows the high edge of each side from its highest point. Field canals stop at the lowest line.
- **Field canals** leave the main canal at right angles, or run straight downhill if there is none. Each drain bed is the shallowest one that keeps the least depth and always falls. Irrigation water levels fall away from the source.
- **Leveling** gives each plot one level at which the soil dug equals the ratio times the fill plus the bund soil.
- **Drainage** follows water from the canal back uphill, plot to plot, and lists the plots it cannot reach. **Irrigation** is followed the same way, down from the canals.

## Tests

- `python tests/test_engine.py` checks the calculations against known answers.
- `tests/test_qgis.py` runs every tool on the practice data. It needs a Python that can import `qgis`.

`core/mincurv_core.py` and `core/natneigh_core.py` are unchanged copies from the Surface Interpolation plugin (`min_curvature` in this repository). Update them from there.

Apart from the plot, canal and surface functions, `core/engine.py` and `algs/common.py` match the upland plugin. If you fix something shared, copy the fix to the other plugin.

## License

GPL-3.0-or-later. See `LICENSE` and `COPYING`.
