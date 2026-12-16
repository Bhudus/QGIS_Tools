# Drainage Water Recycling

QGIS plugin (Processing tool) that finds places near each tile outlet for a **reservoir** that stores
drainage water for irrigation, **shapes** it, and gives its storage, earthwork, inlet lift and what to
check.

Menu: *Vector ▸ Tile Drainage ▸ Drainage water recycling…*, or the Processing Toolbox. Its companion,
the [Drainage Water Recycling Design](../spreadsheets/drainage_water_recycling_design/) workbook, takes
the sites from here and sizes the reservoir from daily drain flow and weather.

> **A screen for planning, not a design.** Borings, the water table, seepage, stability, the spillway,
> wetlands, utilities and permits must be checked on site.

## Install

1. Download [`drainage_water_recycling.zip`](https://github.com/Bhudus/QGIS_Tools/raw/main/drainage_water_recycling/drainage_water_recycling.zip).
2. In QGIS: **Plugins ▸ Manage and Install Plugins ▸ Install from ZIP**, then pick the zip. Tick
   *Show also experimental plugins* under Settings if QGIS hides it.

Requires QGIS 3.22 or newer. Uses only QGIS. SSURGO soils need an internet connection.

## Inputs

| Input | |
|---|---|
| DEM | Bare earth, in a projected coordinate system. |
| Drainage network | Optional. A Drainage Network from the Illini tools: each line with no downstream line is an outlet, with its drained area (`FLOW_LENGTH` × `DRAIN_SPACE`) and tile elevation. |
| Tile outlets | Optional points, with a field for the drained area in acres and a typed tile depth. Give a network, points, or both. |
| Land for the reservoir | Optional polygons the whole earthwork must stay inside. |
| Land to irrigate | Optional. Blank takes the drained area. It sets the irrigated acres and the available water in the CSV. |
| Keep away from | Optional streams, wetlands, buildings or utilities, with one setback (50 ft). |
| Size | Water surface as a share of the drained area (6%), or typed acres; depth (10 ft); length / width (1.5). |
| Farthest reservoir | 1,500 ft from the outlet. |
| Advanced | Slopes (3 to 1), freeboard (2 ft), crest width (10 ft), highest embankment (10 ft), soil dug per yard of embankment (1.2), steepest ground (8%), spacing and turns tried, and the unit costs used for ranking. |

## What it does

**Places.** Rectangles are tried on a grid around the outlet, turned in steps of 30° and square to the
land. A place is dropped when the crest or the edge of the earthwork leaves the land or comes too close
to what must be avoided, when the ground is too steep, or when it leaves the DEM.

**Level.** The full water level is the one at which the cut, divided by the shrink factor, makes the
embankment. Where that puts the crest more than the highest embankment above the lowest ground, the
reservoir is lowered and the soil left over is reported.

**Ranking.** Earthwork, inlet pipe and tile to move, at the unit costs under Advanced. It is for
comparing places, not a cost estimate. Outlets with more drained area choose first. Second and later
choices of one outlet do not overlap each other, but can overlap those of another outlet.

**Soils** (SSURGO, dominant component):

| Checked | Flag |
|---|---|
| Fastest layer from 20 to 60 in | 4 to 14 µm/s moderate seepage, above 14 high: a liner is likely |
| Bedrock or a cemented layer | within 2 ft of the floor |
| Seasonal water table | above the floor: uplift on a liner |
| Flooding frequency | any |

**Other flags.** Ground over 3%; water 3 ft or more above the lowest ground, which makes it an
embankment pond under Code 378; tile under the reservoir; soil left over; a depth cut back because the
side slopes would meet.

**Rating.** *Good*: nothing to check. *Possible*: something listed to check. *Not suitable*: no place
found, with the main reasons. A reservoir in tile-drained land usually has something to check.

## Outputs

* **Reservoir sites** (points), **Reservoirs** (water when full, embankment crest, edge of the
  earthwork) and **Inlet pipes** (straight line from the outlet).
* **Stage and storage** (table): elevation, depth, surface and storage in ten steps.
* **Report** (HTML) and **Sites for the design workbook** (CSV).

Attributes are in feet, acres, acre-feet and cubic yards, with elevations in feet.

## Limits

* Rectangular reservoirs with square corners. The earthwork leaves out topsoil stripping, a core
  trench, the liner and the spillway.
* SSURGO is mapped to about 6.6 ft, often shallower than the floor. Borings decide.
* The lift is from the tile at the outlet to the full level, without friction.
* The DEM shows the ground on the day it was flown.

## Testing

`test/test_core.py` checks volumes and earthwork against sums by hand. `test/run_synthetic.py` runs the
tool in QGIS on a made-up field, in metres and in feet, with made-up SSURGO replies, and works out the
cut, fill and storage again from the delivered polygons.

## References

* Reinhart, B.D., J.R. Frankenberger, C.H. Hay, L.C. Bowling, B.G. Hancock. 2020. Development and
  sensitivity analysis of an online tool for evaluating drainage water recycling decisions. *Trans.
  ASABE* 63(6): 1991-2002.
* USDA-NRCS. Conservation Practice Standards Irrigation Reservoir (Code 436) and Pond (Code 378).

## Author

Richard Cooke.
