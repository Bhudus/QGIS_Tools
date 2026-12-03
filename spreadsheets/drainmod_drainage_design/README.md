# DRAINMOD Drainage Design

**Workbook:** `DRAINMOD_DrainageDesign.xlsm` · Version 3.5 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/releases/download/drainmod_drainage_design-v3.5/drainmod_drainage_design.zip)

Runs a DRAINMOD project for every combination of weather set, drain depth and drain
spacing, and plots DRAINMOD's average relative yield against drain spacing: one chart per
crop, one line per drain depth and weather set. Use it to choose a depth and spacing
that hold up under both current and projected (future) weather.

For one chosen depth and spacing, the **POE analysis** gives the probability of
exceedance of daily drain flow under each weather set: daily flow statistics, the design
drain flow at a P.O.E. (or the P.O.E. of a flow), monthly design flows and the empirical
distribution function, with the current and future weather on the same charts. It is a
port of the MonthlyPOE (DrainPOE) Visual Basic program.

## Needs

* Windows Excel with macros enabled.
* DRAINMOD (`dmhydro.exe`, from
  [NC State University](https://bae.ncsu.edu/agricultural-water-management/drainmod/download/))
  and a DRAINMOD project (.prj with its .gen) that runs with a
  crop sequence and yield inputs.
* Rainfall (.RAI) and temperature (.TEM) files for the current weather and, optionally,
  for a future climate (for example from the
  [DRAINMOD Climate-Scenario Weather Files](../../drainmod_climate/) plugin).

## Example project (DDESIGN)

The zip includes an example, the **DDESIGN** folder: a Drummer soil project for a
corn–soybean rotation (`inputs\Design.prj`), Champaign weather for the current climate
(1980–2010, `Champaign0`) and a future climate (2040–2099, `Champaign1`), and soil, crop
and DSSAT files for Illinois soils. The workbook is already set up for it. DRAINMOD itself
is not included: you add it.

1. Extract the zip and move the **DDESIGN** folder to `C:\DDESIGN`.
2. Install DRAINMOD (free from NC State University:
   <https://bae.ncsu.edu/agricultural-water-management/drainmod/download/>) and copy
   `dmhydro.exe` and `DMSOILP.EXE` from its program folder into `C:\DDESIGN\Program`.
3. Open the workbook (see *Opening a downloaded workbook* in the
   [spreadsheets README](../README.md)) and click **1. Read project and weather files**,
   then **2. Run design analysis**.

The folder can go elsewhere too: select its `inputs\Design.prj` on the Setup sheet and
the workbook offers to rewrite the paths in the project files (keeping the originals as
`.bak`).

## Use

On the **Setup** sheet:

1. Select the DRAINMOD project. `dmhydro.exe` is filled in from the project's Program
   folder if it has one.
2. Choose the rainfall and temperature files of the current and the future weather.
   The station IDs are read from the weather files
   themselves and written with them into the runs' .gen copies, so they always match. Leave the Future row empty to run only
   the current weather.
3. Click **1. Read project and weather files**. Each set's simulation years come from its
   files; type a first and last year to override them.
4. Enter the range of drain depths and spacings in **feet** (from, to, step). Depths at or
   below the impermeable layer are skipped; equivalent depth and Kirkham G are
   recalculated for every depth and spacing.
5. Click **2. Run design analysis**. Runs go several side by side (set how many) after a
   check that they match a single run. Press Esc to stop and keep what has run.
6. **Charts**: relative yield vs spacing per crop; the buttons switch between overall,
   excess water, drought and planting delay. Colour = drain depth; solid = first weather
   set, dashed = second.

**Results** has the averages for each run; the hidden **Yearly** sheet has every year and
the hidden **Run Log** lists each run (right-click a sheet tab → Unhide).

### Drainage water management (controlled drainage or subirrigation)

The **Drainage water management** block on the Setup sheet (columns H–J) runs the drains
with controlled drainage or subirrigation instead of free drainage, as in the County
Simulation workbook:

* **Water management**: Free drainage (default), Controlled drainage or Subirrigation.
* **Also run free drainage for comparison** (default Yes): every depth and spacing is run
  both ways. Each crop then gets two charts, one for each weather set (current above
  future), with free drainage (solid lines, filled markers) and controlled drainage or
  subirrigation (dotted lines, open squares) on the same chart.
* The outlet is **raised after harvest** and **lowered before planting** (default 1 November
  to 1 April, 1 ft below the surface) and, if filled in, raised again **during the growing
  season**. The growing-season level is entered in inches below the soil surface. For
  subirrigation it is the water level held in the
  outlet by pumping, up to the **maximum pumping capacity** (default 1 in/day).
* DRAINMOD sets the outlet once a month, on the day given; a lowered outlet is at 200 cm
  (free drainage). The settings go in the .gen copies (drainage-system type 2 = controlled
  drainage, 3 = subirrigation; monthly outlet line; pumping capacity) and in the
  *Weir Control* lines of copies of the crop files, `<crop>_wm.cin`, next to the originals,
  which the runs' projects point to. The POE analysis uses the chosen water management too.
* The status line warns when the raised outlet is not above the drains at some drain
  depth (those runs are the same as free drainage).

### POE analysis (daily drain flow)

1. Under **POE analysis** on the Setup sheet, enter one drain depth and spacing in feet
   (default 3.5 ft and 80 ft; a blank cell uses the default).
2. Click **4. Run POE analysis**. DRAINMOD runs once per weather set with that drain, and
   its daily drain flow is read from the run's daily summary (`.DAY`).
3. The **POE Calculator** sheet shows, for each weather set side by side: number of days
   and of flow days, maximum, average (the median of the flow days, as in MonthlyPOE)
   and mean annual drain flow, the P.O.E. and design drain flow, and the design flow of
   each month.
   * Change the **P.O.E. (%)** to get the design flow, or type a **design drain flow**
     to get its P.O.E.: the results update at once, with no new DRAINMOD runs.
   * Charts (colour = weather set): monthly design flows (columns) with each set's annual
     design flow (dashed line), and the empirical distribution function of daily drain
     flow (P.O.E. against drain flow).
   * The daily flows of each run are on the hidden **POE Daily** sheet.

The statistics follow MonthlyPOE step by step, so they match it for the same daily data.

### Depth below drain field (water table)

1. Under **Depth below drain field** on the Setup sheet (columns H–I, rows 24–27), enter
   one drain depth and spacing and the depth of the bottom of the drain field, in feet
   below the soil surface (defaults 3.5 ft, 80 ft and 2 ft).
2. Click **5. Run depth below drain field**. DRAINMOD runs once per weather set with that
   drain and free drainage (it sets **Water management** on the Setup sheet to Free
   drainage), and the daily
   water table depth (DTWT) is read from the run's daily summary (`.DAY`).
3. The **Drain Field** sheet shows, for each weather set: the average daily water table
   depth, the average annual water table depth below the bottom of the drain field
   (water table depth minus drain field depth; below zero the water table is above the
   bottom of the drain field) and the days per year the water table is above it; the
   average water table depth for each day of the year; and each year's averages. Charts:
   the average water table depth through the year with the drain field bottom, and the
   yearly average depth below the drain field (axis reversed: deeper is lower). Partial years are listed but left out of
   the averages.

### DRAINMOD output files

Whatever the project's own output settings, the runs set them in their copies of the
`.gen` (the Printout and Input Control line): design runs write no daily (`.DAY`),
monthly (`.MON`) or plot (`.PLT`) files, POE and drain field runs write `.DAY` (and,
with it, `.MON`) but no `.PLT`.

## Your files

The runs never change your project: they write `<name>_dsg.prj/.gen` (and `_dsg2`,
`_dsg3`, … for runs side by side) next to it. If the project folder was moved or copied
(for example from `C:\DDESIGN`), **1. Read project** (or **Fix paths…**) offers to rewrite
the paths in the project files, keeping each original as `.bak`.

## Code

`vba/modDrain.bas` (all the macros), `vba/ThisWorkbook.cls` (adds the buttons when the
workbook opens) and `vba/Sheet6.cls` (the POE Calculator sheet: recalculates when the
P.O.E. or design flow is changed).

## Versions

* **3.5** – The depth below drain field analysis runs with free drainage and sets
  Water management to Free drainage.
* **3.4** – Growing-season / subirrigation water level entered in inches; reversed
  axis on the yearly depth-below-drain-field chart.
* **3.3** – Depth below drain field: average daily water table depth and average annual
  depth below the bottom of a drain field for one depth and spacing (Drain Field sheet);
  the outlet and subirrigation depths are labelled as depths below the soil surface.
* **3.2** – Station IDs are taken from the weather files, so the runs' .gen climate lines
  match the files.
* **3.1** – With drainage water management, two charts per crop: current weather and
  future weather, each comparing free drainage with the managed drains.
* **3** – Drainage water management: controlled drainage or subirrigation with outlet
  dates and depths, optionally compared with free drainage on the same charts.
* **2** – POE analysis: **4. Run POE analysis** and the POE Calculator sheet (probability
  of exceedance of daily drain flow, monthly design flows, both weather sets on each
  chart). Design runs no longer write daily, monthly or plot files.
* **1** – First published version.
