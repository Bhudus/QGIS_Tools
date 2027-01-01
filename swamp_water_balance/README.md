# Swamp Water Balance 0.1.0

A QGIS plugin that shows in which months an inland valley swamp has enough water, when each crop can be planted, and
how much land a dry-season crop could cover. **In testing:** it has run on made-up practice data, not yet on a real site.

## Install

1. Download [`swamp_water_balance.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/swamp_water_balance-v0.1.0/swamp_water_balance.zip).
2. In QGIS, open Plugins > Manage and Install Plugins > Install from ZIP.
3. Choose `swamp_water_balance.zip` and click Install Plugin.

*Plugins > Swamp Water Balance > Try it on practice data* opens it ready to run. The practice data is made up. QGIS 3.34 or later.

## What it needs

| Input | Where from |
|---|---|
| Daily weather, 5 full years or more | `weather_daily.csv` from tool 4 of Rainfall and Design Storms, or from Climate Projections. A plain daily rainfall file also works |
| Catchment | Site file from Valley Catchment and Design Flow, or type the area |
| Swamp | A boundary layer, or type the area |
| Stream flows measured in the dry season (optional) | Records file from the Field Record phone page, or a CSV with `date` and `flow_ls` |

## What it gives

- The share of days in each month that the swamp is flooded, soaked, drying or dry.
- For nine crops and 24 planting dates, the share of years with enough water on the whole swamp.
- For one crop, the largest area that gets enough water in 4 years of 5.
- How that area changes with the least certain values.
- Two CSV files with the same numbers.

## How it works

- **Hills:** storm water runs off by the curve number. The rest of the rain meets evaporation and refills the soil. What is
  left over feeds the springs, which fall to about a third in the number of days you set (60 to start with). Measured flows set it for you.
- **Swamp:** one store of water, from dry soil to the top of the bunds. Rice is kept flooded while there is water. Other crops are
  watered to just below full, and ponded water is drained off.
- **Enough water** means that a crop gets at least 90% of what it needs over its season.
- **Smaller areas** share the same hill water, so each plot gets more.

## Values to check

| Value | Start | Basis |
|---|---|---|
| Hill water that reaches the plots | 50% | Assumption. 10 to 25% with no canal from the stream |
| Life of the springs | 60 days | Assumption, as in the Valley Catchment plugin. Best replaced by measured flows |
| Seepage where water stands | 4 mm a day | FAO: 4 for heavy clay to 8 for sand. A small dam at Njala lost 0.51 |
| Water to fill the swamp soil | 200 mm | FAO |
| Hill soil storage | 150 mm | Assumption |

It does not check flood damage, soil fertility, iron toxicity or the needs of people downstream. Storm water counts as
available on the day it falls, up to what the bunds can hold. A planning aid.

## Sources

Crop factors, soaking water and seepage: FAO Irrigation Water Management Training Manual 3. Sweet potato and
evapotranspiration: FAO Irrigation and Drainage Paper 56 (the early-season factor is the one for root crops).
Evaporation at Njala: Blango, Cooke, Moiwo and Kangoma (2022). Seepage at Njala: Blango, Cooke, Moiwo, Sawyerr and Kangoma (2020).

## Tests

`python tests/test_core.py` needs NumPy. `tests/test_qgis.py` needs a Python with QGIS. License: GPL-3.0-or-later.
