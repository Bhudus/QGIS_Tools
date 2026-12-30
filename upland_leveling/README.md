# Upland Drainage and Leveling 0.4.0

A QGIS plugin for land smoothing, land leveling and surface drainage on US upland crop fields. It works in feet, acres and cubic yards.

## Install

1. Download [`upland_leveling.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/upland_leveling-v0.3.1/upland_leveling.zip).
2. In QGIS, open Plugins > Manage and Install Plugins > Install from ZIP.
3. Choose `upland_leveling.zip` and click Install Plugin.

The tools appear under Upland Drainage and Leveling in the Raster > Tile Drainage, Vector > Tile Drainage and Plugins menus, and in the Processing Toolbox. The same menu loads practice data, which is made up.

## Steps

1. **Turn survey points into a surface**, if you have survey points instead of a DEM. Choose local plane fit (default), natural neighbor or minimum curvature. Check the reported error, any "height jump" warning and the "Points to check" layer. To leave out wrong points, tick "Leave out points that disagree with their neighbors".
2. **Find ponding and flat areas.** Inputs: a DEM and a field boundary. Add ditches or outlets if you have them.
3. **Design smoothing or leveling.** The report compares smoothing with plane grading.
4. **Make stakeout points.**
5. **Check finished work against the design** with a new survey.

Elevations can be in metres or feet. USGS 3DEP elevations are in metres, so leave the elevation units on metres for them. The DEM should reach past the field edge, so the plugin can tell where water can leave.

The default grid cell is 32.8 ft (10 m), which suits a first look or a large field. A smaller cell, such as 10 ft, shows small wet spots and usually gives larger soil volumes. Use it for the final design if the survey is close enough.

## Starting values to check locally

| Setting | Default | Basis |
|---|---|---|
| Cut:fill ratio | 1.25 | Inside the FAO range of 1.1 to 1.5 |
| Minimum slope | 0.1% | Planning assumption |
| Maximum slope | 2% | Planning assumption; set it from erosion limits |
| Deepest cut | 0.5 ft | Planning assumption; set it from topsoil depth |
| Smoothing length and swale width | 100 ft | Planning assumption |

## What it does not do

- Size ditches, or model rainfall and flooding.
- Calculate erosion. Use RUSLE2 or your NRCS office.
- Check that a ditch is deep enough.
- Plan haul routes, or write machine-control files.

## How it works

- **Surface methods.** Local plane fit weights the 12 nearest points by distance. Natural neighbor honors every point and never leaves the range of the points around it; local plane fit fills any area outside the outermost points. Minimum curvature is the smoothest and can overshoot; its tension is 0 unless you raise it. Point spacing usually matters more than the method.
- **Elevation maps** load with the hypsometric colors of the LiDAR Field DEM plugin: green on low ground through yellow to brown on high ground, over the 2nd to 98th percentile of the ground inside the area. The design uses the range of the ground, so a color means the same height on both.
- **Expected error** comes from leaving out a tenth of the points at a time and predicting them from the rest. All methods use the same groups, so you can compare them.
- **Points that disagree with their neighbors** differ from a plane through the 12 nearest points by more than about five times the usual difference. If you choose to leave them out, each one is checked again without the others, because a wrong point also makes the good points beside it look wrong. Only those that still disagree are left out. Correct shots in small low spots, in ditches or on terraces can be left out too, which hides ponding, so look at the "Points to check" layer.
- **Disagreement between methods** is an optional map, in feet. Survey more points where it is high.
- **Ponding** is the depth each low spot fills before it spills.
- **Smoothing** removes short bumps with a local plane filter, then finds the closest surface on which every flow path falls at the minimum slope. Corrections are spread over the swale width so machinery can build them.
- **Plane grading** fits a plane to each polygon and shifts it to reach the cut:fill ratio.

## Tests

- `python tests/test_engine.py` checks the calculations against known answers.
- `tests/test_qgis.py` runs every tool on the practice data. It needs a Python that can import `qgis`.

`core/mincurv_core.py` and `core/natneigh_core.py` are unchanged copies from the Surface Interpolation plugin (`min_curvature` in this repository). Update them from there.

`core/surfaces.py`, `core/engine.py` and `algs/common.py` match the paddy plugin, apart from its plot and canal functions. If you fix something shared, copy the fix to the other plugin.

## License

GPL-3.0-or-later. See `LICENSE` and `COPYING`.
