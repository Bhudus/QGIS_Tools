# Canal and Spillway Sizing

A QGIS plugin that sizes drains, irrigation canals, bund spillways and culverts for small valleys. It uses the same calculations as the [Canal and Spillway Size](https://bhudus.github.io/QGIS_Tools/calculators/canal_spillway/) phone page. **Version 0.1.0, in testing:** it has run on made-up practice data, not yet on a real site. A planning aid: have the results reviewed locally before building.

## The tools

1. **Size canals.** Takes the canals from *Add field canals at intervals* in the Paddy leveling plugin, or any canal lines with a ground surface. Finds the land each canal serves, its flow, and the size it needs. Writes the sized canals, which can go back into the plot layout of Paddy leveling, and a report with a sketch of each kind of canal.
2. **Size a spillway for a bund.** Takes the floods from the site file of the Valley Catchment and Design Flow plugin, or a flow you type. Compares grass, rock, stone and concrete, and shows how deep every other flood would run.
3. **Size a culvert.** Finds how many pipes of each size carry a flow under a path.

## Try it

Download [`canal_spillway.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/canal_spillway-v0.1.0/canal_spillway.zip). Install it with *Plugins > Manage and Install Plugins > Install from ZIP*. Then *Plugins > Canal and Spillway Sizing > Try tool 1 on practice data*, and press Run. The practice data is made up.

## How canals are sized

- Each canal gets the land nearest to it. This ignores ridges and bunds between canals.
- Drain flow is the land times the rain to drain in a day. Irrigation flow is the land times the need in litres a second per ha. The whole flow is used along the full length of the canal.
- Drains join the main drain where their lower end is within 3 m of it. Supply canals feed the canals that start within 3 m of them.
- The flow must fit with weeds on the flattest 20 m of the canal. Clean water on the steepest 20 m must stay within the safe speed for the soil. If not, the bed is laid flatter and the rest of the fall goes into 30 cm stone drops.
- A drain already laid out keeps its depth. It is made wider first, up to three times, and then deeper.
- All canals of one kind get the same bottom width.

## Limits

- The rain to drain and the water need are starting values, not figures for Sierra Leone.
- Floods from small valleys without gauges are uncertain. Use the high value for spillways.
- Seepage, bank strength, bends and tides are not checked.

## Sources

Safe speeds: FAO Irrigation Manual. Bank slopes: FAO Training Series. Spillways: FAO Irrigation and Drainage Paper 64.

## Tests

`python tests/test_core.py` needs NumPy, and Node to compare with the phone page. `tests/test_qgis.py` needs a Python with QGIS. License: GPL-3.0-or-later.
