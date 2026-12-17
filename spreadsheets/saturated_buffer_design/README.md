# Saturated Buffer Design

**Workbook:** `Saturated_Buffer_Design.xlsm` · Version 3.2 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/releases/download/saturated_buffer_design-v3.2/saturated_buffer_design.zip)

Designs a saturated buffer for a tile outlet after NRCS Conservation Practice Standard 604, and
estimates the nitrate it removes from daily drain flows. It can run DRAINMOD for the field, with
Daymet weather and SSURGO soils, to make those flows. The design is worksheet formulas; macros are
used to make new flows, read `.plt` files, load a site, run the buttons and export the report.

## Needs

* Excel, for the design. Windows Excel with macros enabled, for making new flows.
* DRAINMOD (`dmhydro.exe`, free from
  [NC State University](https://bae.ncsu.edu/agricultural-water-management/drainmod/download/)) and
  internet access, only for making new flows.

Windows blocks macros in downloaded files: see *Opening a downloaded workbook* in the
[spreadsheets README](../README.md).

## Sheets

The layout follows [Bioreactor Sizing](../bioreactor_sizing/).

| Sheet | What it does |
|---|---|
| **Main** | The design on one screen: inputs, soil and nitrate properties, derived parameters and the load reduction, around a picture of the buffer |
| **Settings** | Bank, control structure, monthly water table, nitrate and soil temperature, distribution pipe, costs, and low and high removal coefficients |
| **Process** | The equations |
| **New Flow File** | Runs DRAINMOD for a field and puts the daily drain flows on **Flows** |
| **Flows** | Up to 41 years of daily drain flow, with the flow treated and nitrate removed each day |
| **Width and Length** | Annual removal for 15 widths and 15 lengths, and the best width |
| **Years** | Results for each year, wet and dry |
| **Code 604** | Ten checks worked out from the design and nine to confirm on site |
| **Sites** | Paste the CSV from the [Saturated Buffers](../../saturated_buffer/) QGIS plugin here (a made-up example is in place) |
| **Report** | The design report, to print or export to Word |
| **Guide** | Steps, equations, limits and references |

## Use

Blue numbers are inputs.

1. Type the drained area, buffer, soil and nitrate on **Main**. Or paste the plugin's CSV at A5 of
   **Sites**, header row included, pick the site on **Main** and click **Load Site**. Loading a site
   replaces the values on **Main** and the *Buffer Site* panel of **Settings**, so type measured values
   afterwards.
2. Check **Settings**.
3. Get the daily drain flows in one of three ways:
   * **Create new plt & ost files** opens New Flow File, below, which runs DRAINMOD.
   * **Read existing plt & ost files** reads a DRAINMOD daily output file.
   * On **Flows**, set the first day and the unit, and paste one flow a day at B6. Clear old values
     below your last day.
4. Choose the width and length from **Width and Length**, and type them on **Main**.
5. Answer the questions on **Code 604**, then click **View Report**.

The example flows are the DRAINMOD record in the Bioreactor Sizing workbook.

## New Flow File

The sheet of the same name in [Bioreactor Sizing](../bioreactor_sizing/), for this workbook.

**Once:** extract the zip and move its **DDESIGN** folder to `C:\DDESIGN` (or use the one you already
have from Bioreactor Sizing or DRAINMOD Drainage Design). Install DRAINMOD and copy `dmhydro.exe` and
`DMSOILP.EXE` into `C:\DDESIGN\Program`.

1. Click the state, choose the county, and type the latitude and longitude, or click **Locate from Map**. A change
   of county sets the site to the county's centroid.
2. The soil is the dominant SSURGO soil at the site, or any soil in the state's list.
3. Enter the drain depth and spacing, the crop, and whether the field has drainage water management. Its box
   opens the weir schedule, for controlled drainage or subirrigation.
4. Choose the years of Daymet weather (1980 on, up to 41 years), or your own `.RAI` and `.TEM` files.
5. Click **Generate Daily Drain Flows**. The flows are saved as a `.plt` file and put on **Flows**. If
   DRAINMOD wrote soil temperatures (`.ost`), you are asked whether to use their monthly means on
   **Settings**.

The weir here is in the field's drains. The boards of the saturated buffer are set by the water table on
**Main** and do not change the drain flow.

## Method

* Each day the buffer takes the drain flow up to its capacity, *K (h1² − h2²) L / 2W*; the rest goes
  over the boards untreated. Below capacity the water stands lower at the pipe and takes longer to
  cross, and the removal is worked out for that day's flow (McEachran et al., 2020).
* The water table, nitrate concentration and soil temperature can change by month. *Open* in a month
  means the boards are out and nothing is diverted.
* The removal coefficient changes with soil temperature by Q10 (2.5 by default).

The removal coefficient, soil temperatures and unit costs are placeholders to replace. Storage in the
buffer, rain, ET and dilution are left out, and all nitrate that does not leave the buffer is counted
as removed. Measure the conductivity on site before final design.

## Versions

* **3.2** – Fixed: the picture on Main covered part of column J.
* **3.1** – Fixed: the nitrate load was zero and the load reduction #DIV/0! in Excel, because the nitrate
  cell was named NO3, which Excel reads as a cell address. This affected every earlier version.
* **3** – The look of Bioreactor Sizing: title banner, Main sheet with a picture of the buffer, Settings,
  Process and the numbered report, with export to Word. The calculations are unchanged.
* **2.1** – Fixed: the Locate from Map button had no macro behind it.
* **2** – New Flow File sheet: runs DRAINMOD for a field, as Bioreactor Sizing does. Reads `.plt` files and
  takes monthly soil temperatures from `.ost` files. The workbook now has macros.
* **1** – First version.
