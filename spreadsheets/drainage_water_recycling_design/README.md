# Drainage Water Recycling Design

**Workbook:** `Drainage_Water_Recycling.xlsm` · Version 1.1 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/raw/main/spreadsheets/drainage_water_recycling_design/drainage_water_recycling_design.zip)

Sizes a reservoir that stores tile drainage and returns it to the crop as irrigation. From daily drain
flow, rain and reference ET it gives the share of the irrigation need met, the nitrate kept out of the
stream, the crop gain and the cost. It can run DRAINMOD for the field, with Daymet weather and SSURGO
soils, to make the daily values.

## Needs

* Windows Excel with macros enabled. The daily water balance, DRAINMOD runs, reading files, trying sizes
  and the Word report are macros.
* DRAINMOD (`dmhydro.exe`, free from
  [NC State University](https://bae.ncsu.edu/agricultural-water-management/drainmod/download/)) and
  internet access, only for making new flows.

Windows blocks macros in downloaded files: see *Opening a downloaded workbook* in the
[spreadsheets README](../README.md).

## Sheets

The layout follows [Bioreactor Sizing](../bioreactor_sizing/) and
[Saturated Buffer Design](../saturated_buffer_design/).

| Sheet | What it does |
|---|---|
| **Main** | The design on one screen |
| **Settings** | Reservoir shape, irrigation, monthly values, crops, costs, and the results in full |
| **Process** | The equations |
| **New Flow File** | Runs DRAINMOD for a field and puts the daily values on **Flows** |
| **Flows** | Up to 41 years of daily drain flow, rain and reference ET |
| **Reservoir Size** | Results for twelve sizes, the size that meets your aim, and how much the soil matters |
| **Years** | Each year, and the average month |
| **Code 436** | Nine checks worked out from the design and ten to confirm on site |
| **Sites** | The CSV of the [Drainage Water Recycling](../../drainage_water_recycling/) QGIS plugin |
| **Report** | The design report, to print or export to Word |
| **Guide** | Steps, method, limits and references |
| **Balance**, **Crop Curves** | The daily steps, written by **Update Daily Balance**, and the crop coefficient for each day |

## Use

Blue numbers are inputs. The results follow each change. If Main says *Out of date*, click **Update
Results**.

1. Type the areas, reservoir, irrigation, soil and crop on **Main**. Or click **Import Plugin CSV** on
   **Sites**, pick the site on **Main** and click **Load Site**.
2. Get the daily values in one of three ways:
   * **Create New plt Files** opens New Flow File, which runs DRAINMOD.
   * **Read Existing plt & Weather Files** reads a `.plt` file and the `.RAI` and `.TEM` files of the
     same run. It finds them by itself when they have the same name as the `.plt` file.
   * Paste drain flow, rain and reference ET on **Flows** from B6. Clear old values below your last day.
3. Check **Settings**. The costs, prices and yields are placeholders.
4. Click **Find the Best Size**, then put your choice on **Main**.
5. Answer the questions on **Code 436**, then click **View Report**.

The example has the rain and temperature of Champaign, Illinois, 1980 to 2010, and **made-up drain
flows**. It shows how the workbook works, not what to expect.

## New Flow File

The same sheet as in Bioreactor Sizing. **Once:** extract the zip and move its **DDESIGN** folder to
`C:\DDESIGN` (or use the one you already have). Install DRAINMOD and copy `dmhydro.exe` and
`DMSOILP.EXE` into `C:\DDESIGN\Program`. Then choose the site, soil, drains, crop and years and click
**Generate Daily Drain Flows**. The `.plt` file is saved with the `.RAI` and `.TEM` files of the run
beside it.

## Method

* **Reservoir**, each day: add rain on it; take off evaporation, seepage and irrigation; then add tile
  flow up to the inlet pump's capacity and the room left. The rest of the tile flow goes to the stream.
* **Field**, each day: FAO-56 root-zone balance with one crop coefficient. When the share of the soil
  water used reaches the trigger, the depletion is refilled, up to what the system can apply in a day.
* The same field is followed with no irrigation and with no shortage. The need met is the irrigation
  applied over that of the field with no shortage.
* **Yield**: 1 − Ky (1 − ETa / ETc) over the season (FAO-33).
* **Reference ET**: Hargreaves and Samani, from daily temperatures and the latitude.
* **Nitrate**: all the nitrate in the tile water captured counts as kept out of the stream.

The approach follows EDWRD (Reinhart et al., 2020), which uses a dual crop coefficient. This is a
separate, simpler calculation and has not been compared with it.

## Limits

* Water the crop draws from a shallow water table is left out unless you set a share on **Settings**.
  Leaving it out overstates the irrigation need and the crop gain on many tile-drained soils.
* Runoff, yield lost to wetness, extra drain flow after irrigation and nitrate changes in the reservoir
  are left out. The drain flows are those of a field that is not irrigated.
* Without the plugin's earthwork, it is taken as 1,430 × (acre-feet)^0.75 cubic yards, a fit to balanced
  reservoirs 8 to 12 ft deep on nearly level ground. With it, other sizes are scaled by the same power.

## Versions

* **1.1** – The daily balance runs in a macro. It was about 360,000 linked formulas that Excel recalculated
  on opening and after every change. The results are the same.
* **1** – First version.
