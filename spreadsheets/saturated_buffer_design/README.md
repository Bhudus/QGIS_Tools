# Saturated Buffer Design

**Workbook:** `Saturated_Buffer_Design.xlsm` · Version 2.1 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/raw/main/spreadsheets/saturated_buffer_design/saturated_buffer_design.zip)

Designs a saturated buffer for a tile outlet after NRCS Conservation Practice Standard 604, and
estimates the nitrate it removes from daily drain flows. It can run DRAINMOD for the field, with
Daymet weather and SSURGO soils, to make those flows. The design is worksheet formulas; macros are
used only to make new flows and to read `.plt` files.

## Needs

* Excel, for the design. Windows Excel with macros enabled, for making new flows.
* DRAINMOD (`dmhydro.exe`, free from
  [NC State University](https://bae.ncsu.edu/agricultural-water-management/drainmod/download/)) and
  internet access, only for making new flows.

Windows blocks macros in downloaded files: see *Opening a downloaded workbook* in the
[spreadsheets README](../README.md).

## Sheets

| Sheet | What it does |
|---|---|
| **Guide** | Steps, equations, limits and references |
| **Sites** | Paste the CSV from the [Saturated Buffers](../../saturated_buffer/) QGIS plugin here (a made-up example is in place) |
| **Design** | Inputs and results for one site: capacity, residence time, annual removal, low and high removal coefficients, pipe size, water over the boards, main backed up, and cost per pound of nitrate |
| **New Flow File** | Runs DRAINMOD for a field and puts the daily drain flows on **Flows** |
| **Flows** | Up to 41 years of daily drain flow, with the flow treated and nitrate removed each day |
| **Width and Length** | Annual removal for 15 widths and 15 lengths, and the best width |
| **Years** | Results for each year, wet and dry |
| **Code 604** | Ten checks worked out from the design and nine to confirm on site |
| **Report** | One page to print |

## Use

Yellow cells with blue text are inputs; green cells are results.

1. Paste the plugin's CSV at A5 of **Sites**, header row included, or skip this step.
2. On **Design**, pick the site. Anything typed under *Your value* replaces the plugin's value.
3. Get the daily drain flows on **Flows** in one of three ways:
   * **New Flow File**, below, runs DRAINMOD.
   * **Read a .plt file**, on **Flows**, reads a DRAINMOD daily output file.
   * Set the first day and the unit, and paste one flow a day at B6. Clear old values below your last
     day.
4. Choose the width and length from **Width and Length**, and type them on **Design**.
5. Answer the questions on **Code 604** and print **Report**.

The example flows are the DRAINMOD record in the [Bioreactor Sizing](../bioreactor_sizing/) workbook.

## New Flow File

The sheet of the same name in [Bioreactor Sizing](../bioreactor_sizing/), for this workbook.

**Once:** extract the zip and move its **DDESIGN** folder to `C:\DDESIGN` (or use the one you already
have from Bioreactor Sizing or DRAINMOD Drainage Design). Install DRAINMOD and copy `dmhydro.exe` and
`DMSOILP.EXE` into `C:\DDESIGN\Program`.

1. Choose the state and county, type the latitude and longitude, or click **Locate from Map**. A change
   of county sets the site to the county's centroid.
2. The soil is the dominant SSURGO soil at the site, or any soil in the state's list.
3. Enter the drain depth and spacing, the crop, and whether the field has managed drainage. *Yes* opens
   the weir schedule, for controlled drainage or subirrigation.
4. Choose the years of Daymet weather (1980 on, up to 41 years), or your own `.RAI` and `.TEM` files.
5. Click **Generate Daily Drain Flows**. The flows are saved as a `.plt` file and put on **Flows**. If
   DRAINMOD wrote soil temperatures (`.ost`), you are asked whether to use their monthly means on
   **Design**.

Compared with Bioreactor Sizing, the state, county and crop are lists in cells instead of option
buttons, and the weir schedule cannot follow the bioreactor's stoplogs. The weir here is in the field's
drains; the boards of the saturated buffer are on **Design** and do not change the drain flow.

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

* **2.1** – Fixed: the Locate from Map button had no macro behind it.
* **2** – New Flow File sheet: runs DRAINMOD for a field, as Bioreactor Sizing does. Reads `.plt` files and
  takes monthly soil temperatures from `.ost` files. The workbook now has macros.
* **1** – First version.
