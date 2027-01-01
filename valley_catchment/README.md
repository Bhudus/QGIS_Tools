# Valley Catchment and Design Flow 0.1.0

A QGIS plugin that finds the land draining to a planned bund, spillway, culvert or canal intake,
and estimates the peak flow and the water leaving the valley each month. Made for inland valley
swamps in Sierra Leone, with catchments of about 0.5 to 50 km². First test version.

**In testing.** It has run on made-up practice data, not yet on a real site.

## Install

1. Download [`valley_catchment.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/valley_catchment-v0.1.0/valley_catchment.zip).
2. In QGIS, open Plugins > Manage and Install Plugins > Install from ZIP.
3. Choose `valley_catchment.zip` and click Install Plugin.

The tools appear under Plugins > Valley Catchment and Design Flow and in the Processing Toolbox.
The same menu opens tools 2 and 3 on a practice valley, which is made up. QGIS 3.34 or later.

## Tools

1. **Get elevation for an area.** Draw an area well beyond the ridges around the valley. Downloads
   30 m elevation, up to about 90 × 90 km, in metres.
2. **Find the catchment.** Click the outlet. Saves the catchment, the streams, the outlet used and a
   site file. The outlet moves to a stream within 150 m. If the tool picks the wrong stream, click
   closer or add a layer of known streams.
3. **Design flows and monthly water.** Takes the site file and the storms file from the Rainfall and
   Design Storms plugin. Add that plugin's monthly file for the water through the year. Saves a report,
   a CSV of flows and a site file that later tools can read.

## What to keep in mind

- The flows are calculated, not measured. Use the low to high range, and ask people nearby how
  high past floods have come.
- The elevation shows the top of trees and buildings, not always the ground. In flat bolilands and
  under forest the catchment can be wrong. Check the outline on imagery or walk the ridge.
- The low to high range leaves out errors in the rainfall and in the catchment area.
- The dry-season flows are the least certain. Measure the flow in February to April before planning
  a dry-season crop.
- The safety margin on storms is already in the storms file. Do not add it again.
- A planning aid. Have designs reviewed locally before building.

## Starting values to check locally

| Setting | Default | Basis |
|---|---|---|
| Land cover | 50% bush fallow, 20% crops, 10% forest, 10% grass, 8% swamp, 2% villages | An example only; set your own |
| Soil | Group C | Planning assumption |
| Curve numbers | By land cover and soil | US National Engineering Handbook, part 630, chapter 9. Swamp, 95, is an assumption |
| Storm shape | 35% of the day's rain in the wettest hour | Planning assumption; steady 28%, squall 45% |
| 24-hour rain ÷ 1-day rain | 1.13 | Common practice |
| Flat, swampy valley | Peak rate factor 300 instead of 484 | NRCS standard value 484; 300 is an assumption |
| Reference evaporation | 1,322 mm a year | Njala, 2015: Blango, Cooke, Moiwo and Kangoma (2022) |
| Water the soil can hold | 150 mm | Planning assumption |
| Ground water held over each month | 60% | Planning assumption; no small valley has been used to set it |

## How it works

- **Catchment.** Hollows are filled, and water runs from each cell to its steepest neighbour. A catchment
  that reaches the edge of the elevation is refused, because its area would be too small.
- **Peak flow.** NRCS curve number runoff and triangular unit hydrograph. The time of concentration
  comes from the NRCS lag equation; the high value uses that or Kirpich, whichever is faster.
- **Low and high.** Low: steady rain on soil of average wetness. High: a squall on wet soil.
- **Monthly water.** A balance of rain, evaporation, soil storage and ground water for each year.

## Tests

- `python tests/test_core.py` checks the calculations against shapes and sums with known answers.
- `python tests/test_qgis.py` runs every tool, with a stand-in elevation server. It needs a Python
  that can import `qgis`.

## License

GPL-3.0-or-later. See `LICENSE` and `COPYING`. Elevation: Copernicus DEM GLO-30, © DLR e.V. 2010-2014
and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA;
all rights reserved.
