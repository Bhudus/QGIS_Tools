# Bioreactor Sizing

**Workbook:** `Bioreactor_Sizing.xlsm` · Version 1.2 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/releases/download/bioreactor_sizing-v1.2/bioreactor_sizing.zip)

Sizes a denitrifying woodchip bioreactor for a tile drainage system and estimates its
nitrate load reduction, following the protocol of Cooke and Bell (2014) and the NRCS
Conservation Practice Standard 605 (Denitrifying Bioreactor). Daily drain flows come
from DRAINMOD, run from the workbook with Daymet weather and SSURGO soils, or from a
DRAINMOD daily output (.plt) file you already have. A daily nitrate balance of the
bioreactor gives the load treated, removed and bypassed for every day of the simulation.

## Needs

* Windows Excel with macros enabled.
* DRAINMOD (`dmhydro.exe`, free from
  [NC State University](https://bae.ncsu.edu/agricultural-water-management/drainmod/download/))
  to make new daily flow files. Not needed to size a bioreactor from an existing .plt file.
* Internet access for Daymet weather and SSURGO soils (USDA Soil Data Access).
* Microsoft Word, only for **Export report to Word** (without Word the report can be
  saved as a PDF).

## DRAINMOD folder (DDESIGN)

The zip includes **DDESIGN**, the DRAINMOD folder that comes with
[DRAINMOD Drainage Design](../drainmod_drainage_design/): crop files (`corn.cin`,
`soybeans.cin` and their managed-drainage copies), DSSAT files, Illinois soil files, an
example project and Champaign weather. The workbook is set up for `C:\DDESIGN`.

1. Extract the zip and move the **DDESIGN** folder to `C:\DDESIGN`.
2. Install DRAINMOD and copy `dmhydro.exe` and `DMSOILP.EXE` from its program folder into
   `C:\DDESIGN\Program`.
3. Open the workbook (see *Opening a downloaded workbook* in the
   [spreadsheets README](../README.md)).

The folder can go elsewhere: the workbook asks for it (the folder that holds `crops`,
`inputs` and `outputs`) when it is not at the path on the New Flow File sheet. Runs write
`inputs\Run0.prj/.gen` and `outputs\run0.plt`, downloaded weather and soil files go in
`online`, and saved daily flow files in `PLT Files`.

## Use

### Main sheet

* **Read existing plt & ost files** loads a DRAINMOD daily output file and the soil
  temperature (.ost) file of the same name; **Create new plt &
  ost files** opens the New Flow File sheet.
* **Design method**: the N-year, 24-hour drain flow (annual maxima, or ranked average
  flows), a percentage of the outlet tile's capacity, or a constant flow rate. The N-year
  methods can be multiplied by a percentage of the peak flow (Settings; 15 % follows the
  Illinois Code 605 guidance).
* Contributing area, tile size and grade, bioreactor length, width and woodchip height,
  nitrate concentration (constant, or set by month on the Settings sheet) and the stoplog
  heights for the critical period.
* **Woodchip properties**: a list of Illinois NRCS design values and the six woodchips
  tested by Johnson et al. (2022) at three compaction levels (supplementary Table S4),
  with three custom rows; Figure 1 of that paper (CC BY 4.0) is shown from column O.
* Results: flow capacity, load reduction (%), nitrate removed (lb/acre/year), and the
  constant-flow results.

### Settings sheet

* **Removal rate**: rate = coefficient × 10^(index × water temperature) (Addy et al.
  values by default), a limiting nitrate concentration and the % removed below it, and a
  factor for bioreactor age (first-year rate declining to the long-term rate: long-term,
  average over the design life, or one year of operation).
* **Nitrate concentration**: constant (the Main sheet value), entered monthly values, or
  a literature monthly shape (higher in spring, lower in late summer and fall) scaled so
  its flow-weighted mean equals the Main concentration. Each day uses its month's value.
* **Water temperature**: entered monthly values, or soil temperature from a damped
  sinusoid fitted to the air temperature, at the drain depth, averaged down to the drain or
  at the bioreactor depth (default), or DRAINMOD's simulated soil temperature (.ost file,
  read with the .plt) interpolated to the bioreactor depth day by day, so each day has its
  own removal rate. Without an .ost file the bioreactor-depth soil temperature is used.
* **Stoplog table**: up to six settings a year (upstream and downstream heights). Each
  period is checked for flow capacity against the N-year flows of the months it covers,
  retention time against the critical residence time of those months, and a minimum gap
  between the upstream and downstream stoplogs (3 in). The default schedule is from
  Cooke and Bell (2014), Fig. 7.
* **Stoplog optimization**: the schedule that removes the most nitrate, with levels in
  whole 5-in or 7-in boards, a maximum upstream level, a minimum downstream level and the
  minimum retention time.
* **Bioreactor size**: the smallest length and width that reach a load reduction (long-term
  or in a share of years, e.g. 8 years in 10), with retention, capacity and
  length-to-width limits.
* **Design checks**: Code 605 Options 1 (15 % of peak flow, 3 h retention) and 2 (20 %
  annual load reduction), a warning above a high load reduction (80 %), inlet headers
  (length-to-width above 4:1), the drain-down orifice (48 h), a design life check with
  aged woodchip properties, contributing area from the outlet pipe or the tile layout
  (Cooke and Bell, 2014, eqs. 1 and 2), year-to-year load reduction and cost inputs.

### New Flow File sheet

Runs DRAINMOD for a site (county centroid, latitude/longitude, or a point picked with
**Locate from Map**, which opens a map in the web browser and sets the state, county,
site and SSURGO soil from the point clicked): Daymet weather, the
dominant SSURGO soil or any soil of the state on the Soils sheet, drain depth and spacing,
corn, soybeans or a rotation, and optionally controlled drainage or subirrigation. The
weir schedule can follow the **bioreactor stoplog schedule**, so the field drains' outlet
is held at the upstream stoplog heights. **Generate Daily Flow Files** saves the
daily flows as a .plt file and reads them straight into the Main sheet.

### Report sheet

A design record that prints one page wide: project and site, drainage system and design
flow, bioreactor, design basis, the stoplog schedule with capacity, retention and checks
for each period, performance (long-term and year to year), Code 605 and other checks,
cost and $/lb N removed, charts and references. **Export report to Word** (beside the
report) writes it to a .docx file: tables as Word tables, charts as pictures.

## References

* Addy, K., et al. 2016. Denitrifying bioreactors for nitrate removal: a meta-analysis.
  Journal of Environmental Quality 45: 873–881.
* Cooke, R.A. and N.L. Bell. 2014. Protocol and interactive routine for the design of
  subsurface bioreactors. Applied Engineering in Agriculture 30(5): 761–771.
* Johnson, G.M., R.D. Christianson, R.A.C. Cooke, C. Díaz-García and L.E. Christianson.
  2022. Denitrifying bioreactor woodchip sourcing guidance based on physical and hydraulic
  properties. Ecological Engineering 184: 106791.
* USDA-NRCS. 2020. Conservation Practice Standard 605, Denitrifying Bioreactor.

## Code

`vba/Module1.bas` and `vba/Module2.bas` (the macros), `vba/Main_Sheet4.cls`,
`vba/Settings_Sheet5.cls` and `vba/NewFlowFile_Sheet9.cls` (sheet controls and events) and
`vba/ThisWorkbook.cls` (runs when the workbook opens).

## Versions

* **1.2** – Water temperature from DRAINMOD's daily soil temperature (.ost) at the
  bioreactor depth, with a daily removal rate; the .ost file is read with the .plt.
* **1.1** – Locate from Map on the New Flow File sheet; monthly nitrate concentration
  (constant, entered or a literature shape); new daily flow files are read into Main
  automatically; the workbook no longer waits for a printer when it opens.
* **1.0.1** – Opens without Excel's repair message (the stale calculation chain is removed).
* **1** – First published version.
