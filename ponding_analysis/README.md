# Ponding Analysis

QGIS plugin (Processing tool) that shows **which wet spots in a field matter**: how much each
pond holds, how much rain fills it, where it spills, and how long a storm leaves the crop under
water. It sits between **Depressions and Laylines** (where the low spots are) and **Surface and
Blind Inlets** (draining them).

Menu: *Raster ▸ Tile Drainage ▸ Ponding analysis…*, or the Processing Toolbox.

It is a screening tool. It does not model the flow of water over the ground in time.

## Inputs

| Input | |
|---|---|
| DEM | Bare earth, **not** sink-filled, in a projected CRS. Take it beyond the field, over all the land that drains to it (LiDAR Field DEM can build one for a StreamStats watershed). |
| Field boundary | Optional. Ponds that touch it are reported; hours and acres under water count only ground inside it. |
| Depressions | Optional, from Depressions and Laylines. Only ponds that hold one are reported, with their `dep_id`. |
| Storm rain | Inches, default 3. **Set it for your place** and return period (NOAA Atlas 14 in the U.S.). |
| Curve number | Default 78. Set it for the soil and cover. |
| Hours under water the crop tolerates | Default 24. |
| Water loss through the soil | How fast ponded water goes down, in/day, default 3/8. It is limited by the tile or by the soil surface, whichever is slower. |
| Drainage intensity values | Optional raster from the Drainage Intensity plugin (Kirkham equation, ponded surface), used in place of that rate where it has values. |
| Inlets | Optional, from Surface and Blind Inlets, to compare ponding with and without them. |
| Advanced | Evaporation, smallest pond reported (0.5 ft, 0.05 ac), sub-ponds merged when shallower than 0.25 ft, sand filter conductivity, orifice coefficient. |

## What it does

**Ponds.** Each cell drains by D8 steepest descent to a low point. Low points are joined in order
of the lowest pass between them, which gives each pond and the sub-ponds inside it (the depression
hierarchy of Barnes, Callaghan and Wickert, 2020). The water surface of a pond is level: no slope
is added across it.

**Rain to fill.** Storage over drainage area gives the runoff that fills the pond by itself
(`fill_ro_in`). The rain to fill (`fill_rain_in`) also counts overflow from ponds upstream.

**Storm.** The runoff, by the NRCS curve number method (I<sub>a</sub> = 0.2 S), arrives at once in
empty ponds. Full ponds spill into the next, and sub-ponds merge when both are full. No water is
lost in the accounting.

**Time under water.** Each pool falls by dV/dt = −(loss rate × wet area) − Q(h), and splits at the
passes on the way down. A surface inlet passes the smaller of its orifice flow, C<sub>d</sub> A
√(2 g h), and what its lead pipe carries full. A blind inlet passes its sand filter's steady flow.
An inlet drains only the sub-pond it is in once the water falls below the pass.

**Ranking.** By acre-hours in the field under water beyond the tolerance. Pond 1 matters most.

## Outputs

* **Ponds** (polygons at the spill level): `pond_id` (priority order), `dep_ids`, `status`,
  `area_ac`, `max_dep_ft`, `vol_cu_yd`, `low_ft`, `spill_ft`, `subponds`, `drain_ac`, `open` (1: the
  DEM's edge cuts its drainage area), `fill_ro_in`, `fill_rain_in` (empty: more than 20 in),
  `spills_to` (empty: the edge of the DEM); in the storm, `in_cu_yd`, `held_cu_yd`, `over_cu_yd`,
  `storm_ft` and `storm_ac` (depth and area of water), `pond_h` (longest time under water in the
  field), `over_ac` and `acre_h` (acres and acre-hours past the tolerance); with inlets, `inlets`,
  `inlet_h` and `inlet_ac_h`.
* **Overflow paths** (lines): from each pond's outlet to the next reported pond or the DEM's edge.
* **Stage-storage** (table): elevation, stage, area and volume for each pond (`part` 3) and its
  sub-ponds (3.1, 3.2, 3.2.1 …). A pond's own curve treats it as one level pool.
* **Hours under water** (raster), in classes by the crop's tolerance. 0: inside a pond but above the
  storm's water. No data: outside the ponds.
* **Ponding report** (HTML): the ponds in order, with their curves.

## Notes

* A culvert or intake the DEM does not show makes a pond look larger than it is. Check ponds
  against roads and lanes.
* The storm fills the ponds before anything drains, so depths and times are on the high side for
  long, gentle rain. A second rain, a crusted surface or a full tile makes them longer.
* Volumes can be well below those of Depressions and Laylines before version 0.5.0, which counted
  the minimum slope of the filled DEM as depth.
* DEMs over 2 million cells are resampled to larger cells.
* Check wetland status (Wetland Screen) before draining a pond.

## Tests

`python3 ponding_analysis/test/test_ponding.py` (no QGIS needed).

## Author

Richard Cooke.
