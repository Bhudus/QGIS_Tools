# Land Productivity Index

**Workbook:** `Land_Productivity_Index.xlsm` · Version 1 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/raw/main/spreadsheets/land_productivity_index/land_productivity_index.zip)

Rates land in Sierra Leone for farming from its climate, landscape and soil, as an index
from 0 to 100. One sheet rates land for arable farming in general; the other rates it for
one of 22 crops and gives a suitability class.

## Use

**LPI** (arable farming in general)

1. Choose the texture, drainage, inundation and soil moisture regime from the lists.
2. Type the other soil, landscape and climate values. Each is rated from Table 7, which
   the **View Table 7** buttons show.
3. Type the ratings for pH, organic matter, CEC, potassium and base saturation (row 37).
   They are not looked up.

The index is 0.8 × the land suitability factor + 0.2 × the fertility factor.

**LPI_Crops** (one crop)

1. Choose the soil series and the crop.
2. Choose the input level (low, intermediate or high). It sets which slope ratings are used.
3. Type your own values over the ones in the *Series Value* rows, and choose the
   flooding/drainage and texture/structure classes.

The index is 0.8 × climate × landscape + 0.2 × fertility, and updates as you type.

| Index | Class |
|---|---|
| 75 to 100 | S1 |
| 50 to 75 | S2 |
| 25 to 50 | S3 |
| 15 to 25 | N1 |
| Below 15 | N2 |

Crops: Arabica and Robusta coffee, banana, maize, cassava, cashew, citrus, cocoa, cowpea,
groundnut, cabbage, carrot, mango, oil palm, onion, pineapple, sweet potato, tomato, and
upland, bunded, naturally flooded and irrigated rice.

## Before you rely on a result

* Choosing a crop fills in near-ideal values, so the index starts near 100. It means
  nothing for your land until you type your own values.
* Choosing a soil series only sets its name. The workbook has no soil properties for the
  series yet.
* Robusta coffee: the sunshine (n/N) table has values out of order, so that rating is
  unreliable.
* Oil palm, bunded rice and irrigated rice are rated for slope only at the low input
  level, and upland rice only at the low and intermediate levels. Naturally flooded rice
  is not rated for slope.

## Opening the workbook

It needs Excel for Windows, with macros on. Before opening, right-click the zip →
**Properties** → tick **Unblock** → **OK**, then extract it and click **Enable Content**.

## Code

`vba/Module1.bas`: the rating functions. `vba/LPI_Sheet1.cls` and
`vba/LPI_Crops_Sheet5.cls`: the lists and buttons on each sheet. `vba/ThisWorkbook.cls`:
fills the lists when the workbook opens. They are copies for reading; the workbook already
contains the code.

## Versions

* **1** – First published version.
