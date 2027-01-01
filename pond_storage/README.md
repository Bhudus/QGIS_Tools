# Pond and Bund Storage 0.1.0

A QGIS plugin that shows how much water a bund or a dug pond holds, and how long it lasts through the dry season.
**In testing:** it has run on made-up practice data, not yet on a real site.

## Install

1. Download [`pond_storage.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/pond_storage-v0.1.0/pond_storage.zip).
2. In QGIS, open Plugins > Manage and Install Plugins > Install from ZIP.
3. Choose `pond_storage.zip` and click Install Plugin.

*Plugins > Pond and Bund Storage* opens tools 1 and 3 on practice data, which is made up. QGIS 3.34 or later.

## Tools

1. **Water behind a bund.** Takes a surveyed ground surface and a line for the bund. Gives the water held, the land flooded and the
   soil needed at each height, a map of the water depth, and a storage file. It stops where water would run round the end of the bund
   or past the edge of the survey, and says which.
2. **Dug pond.** Gives the water held and the soil to dig for a pond with sloping sides, and a storage file.
3. **How long the water lasts.** Takes a storage file, daily weather and the land that drains to the pond. Shows when it fills and runs dry,
   and the crop area it can water in 4 years of 5, for this size and for smaller and larger ones.

## What to use

- **Ground surface:** from a proper survey, with cells of 1 to 5 m. Satellite elevation is far too rough for bunds of 1 or 2 m.
- **Spillway floor below the bund top:** from the Canal and Spillway Sizing plugin.
- **Weather:** `weather_daily.csv` from Rainfall and Design Storms or Climate Projections, or a daily rainfall file.
- **Water coming in:** the site file from Valley Catchment and Design Flow, or the area in ha.
- **Measured flows** (optional): the records file from the Field Record phone page.

## Values to check

| Value | Start | Basis |
|---|---|---|
| Seepage | 4 mm a day | Assumption. A small dam at Njala lost 0.51; sandy ground loses far more. Measure it |
| Open-water evaporation | 1.05 × ETo | FAO Irrigation and Drainage Paper 56 |
| Water taken that reaches the crop | 60% | Assumption |
| Side slopes of the bund | 2.5 and 2 across to 1 down | Assumption, usual for small earth bunds |
| Life of the springs | 60 days | Assumption. Measured flows replace it |

## Limits

- It does not check whether the ground or the bund is strong or tight enough, and it does not count silt.
- The soil for a trench under the bund is not counted.
- Crops get at most 10 mm of water a day, and start with the soil moisture that rain leaves in swamp
  land. On drier land the same pond waters a smaller area.
- A bund over 2 m high, or one above houses or a road, needs an engineer's design.

Seepage at Njala: Blango, Cooke, Moiwo, Sawyerr and Kangoma (2020). Crop factors: FAO Training Manual 3 and FAO 56.

## Tests

`python tests/test_core.py` needs NumPy. `tests/test_qgis.py` needs a Python with QGIS. License: GPL-3.0-or-later.
