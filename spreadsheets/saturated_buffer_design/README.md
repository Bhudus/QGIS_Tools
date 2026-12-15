# Saturated Buffer Design

**Workbook:** `Saturated_Buffer_Design.xlsx` · Version 1 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/raw/main/spreadsheets/saturated_buffer_design/saturated_buffer_design.zip)

Designs a saturated buffer for a tile outlet after NRCS Conservation Practice Standard 604, and
estimates the nitrate it removes from daily drain flows, such as those from DRAINMOD. Everything is
worksheet formulas; the workbook has no macros.

| Sheet | What it does |
|---|---|
| **Guide** | Steps, equations, limits and references |
| **Sites** | Paste the CSV from the [Saturated Buffers](../../saturated_buffer/) QGIS plugin here (a made-up example is in place) |
| **Design** | Inputs and results for one site: capacity, residence time, annual removal, low and high removal coefficients, pipe size, water over the boards, main backed up, and cost per pound of nitrate |
| **Flows** | Up to 41 years of daily drain flow, with the flow treated and nitrate removed each day |
| **Width and Length** | Annual removal for 15 widths and 15 lengths, and the best width |
| **Years** | Results for each year, wet and dry |
| **Code 604** | Ten checks worked out from the design and nine to confirm on site |
| **Report** | One page to print |

## Use

Yellow cells with blue text are inputs; green cells are results.

1. Paste the plugin's CSV at A5 of **Sites**, header row included, or skip this step.
2. On **Design**, pick the site. Anything typed under *Your value* replaces the plugin's value.
3. On **Flows**, set the first day and the unit, and paste one flow a day at B6. From a DRAINMOD
   `.plt` file use the 5th column, in cm/day. Clear old values below your last day.
4. Choose the width and length from **Width and Length**, and type them on **Design**.
5. Answer the questions on **Code 604** and print **Report**.

The example flows are the DRAINMOD record in the [Bioreactor Sizing](../bioreactor_sizing/) workbook.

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

* **1** – First version.
