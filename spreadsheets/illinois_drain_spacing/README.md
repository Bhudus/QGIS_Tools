# Illinois Drain Spacing Calculator

**Workbook:** `Illinois_Drain_Spacing.xlsm` · Version 2 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/releases/download/illinois_drain_spacing-v2/illinois_drain_spacing.zip)

Drain spacing for Illinois soils. Pick a soil and the workbook fills in its drainage group,
hydraulic conductivity, drainable porosity and profile depth from a table of 237 Illinois
soils, or takes the conductivity, drainable porosity and profile depth from SSURGO. It then
calculates subsurface drain spacing three ways:

* **Steady state**: the Hooghoudt equation (or Kirkham's equation for ponded water).
  Gives the spacing for a drainage coefficient, or the drainage coefficient for a spacing.
* **Transient**: the van Schilfgaarde falling water table equation, elliptic or parabolic.
  Gives the spacing for a drawdown time, or the drawdown time for a spacing.
* **Subirrigation**: the NRCS NEH 624 Chapter 10 subirrigation equation for tubing.
  Gives the spacing that holds the mid-drain water table up against a given
  evapotranspiration (irrigation coefficient).

All three use Hooghoudt's equivalent depth (van der Molen & Wesseling series) and a 4-inch
corrugated drain (effective radius 0.017 ft, NEH 624 Table 10-1a).

## Use

On the **Spacing** sheet:

1. Pick the soil in the **Soil Name** cell (an in-cell drop-down; you can also type the name).
   In the drop-down below **Representative Soil** (B11), choose where its properties come
   from: **Representative Soil** (the Illinois soils table) or **SSURGO Soil Properties**
   (see [SSURGO soil properties](#ssurgo-soil-properties)).
2. Optionally tick **Adjust Profile Depth** to enter a site-specific depth to the
   impermeable layer.
3. Click **Calculate Drain Spacing** and choose the Steady State, Transient or
   Sub Irrigation tab.

**Navigate to Official Soil Series Description** opens the soil's USDA description,
**View Drainage Groups** shows the Illinois drainage group recommendations, and
**View General Recommendations** shows the general recommendations.

Units: depths and heights in feet, hydraulic conductivity in ft/day, drainage and
irrigation coefficients in in/day.

## SSURGO soil properties

With **SSURGO Soil Properties** chosen in B11, the hydraulic conductivity, drainable
porosity and profile depth of the soil come from SSURGO, through USDA-NRCS
[Soil Data Access](https://sdmdataaccess.sc.egov.usda.gov/) (the database behind Web Soil
Survey), as soon as a soil is picked. An internet connection is needed. For every Illinois
map unit in which the series is a major component:

* **Profile depth**: the shallowest restrictive layer that limits water movement (abrupt
  textural changes don't count), or else the bottom of the soil description.
* **Hydraulic conductivity**: Ksat thickness-weighted from the surface to the profile depth.
* **Drainable porosity**: saturated water content minus the water content at 1/3 bar,
  thickness-weighted to the profile depth.

Each is averaged over the map units, weighted by the series' acres in each. The cell below
B11 shows the source (for example *SSURGO: 57 IL map units*); point to it for the details.
The drainage group and the other values stay those of the table.

If the series is not a major component of any Illinois map unit, its minor components are
used, then its map units in other states, then the first word of the name (Houghton peat
→ Houghton, Selma_bedrock → Selma). Harvel and Ridott have no SSURGO data, and if Soil Data
Access can't be reached, the table values are kept and a message says so.

SSURGO's drainable porosity is often higher than the table's (Drummer: 0.14 against 0.05),
which matters most for the transient spacing. SSURGO values are estimates for a soil
series, not field measurements.

## Opening the workbook

Windows blocks macros in downloaded files: before opening, right-click the zip →
**Properties** → tick **Unblock** → **OK**, then extract it and click **Enable Content**
in Excel. A splash screen shows for a few seconds when the workbook opens (click it to
close it sooner).

The sheet's buttons, check boxes and drop-down are Form Controls and cell validation, not
ActiveX controls, so the workbook works with Microsoft 365 and Office 2024, which disable
ActiveX by default.

## Code

`vba/` holds the workbook's macros as text, for reading; the workbook already contains them.

* `formSpacing.frm`: the calculator window, with the spacing equations
  (`cmdCalculate_Click`, `cmdTCal_Click`, `cmdSbCalculate_Click`) and the equivalent
  depth (`effdpt2`).
* `Spacing_Sheet9.cls`: the Spacing sheet's controls, soil lookup, SSURGO soil properties
  and splash screen.
* `ThisWorkbook.cls`: sets up the controls, soil list and splash screen when the
  workbook opens.

## Versions

* **2** – B11 chooses the soil properties: **Representative Soil** (the soils table) or
  **SSURGO Soil Properties** (hydraulic conductivity, drainable porosity and profile depth
  from USDA-NRCS Soil Data Access).
* **1** – First published version. Compared with the earlier unpublished workbook:
  the drain is fixed at 4 inches (the drain-diameter list was never filled, so the
  calculations used a 12-inch drain's effective radius); the equivalent-depth series
  for deep impermeable layers includes its missing 1/n factor; the subirrigation
  calculation stops on a zero irrigation coefficient or an impermeable layer at or
  above the drain; the ActiveX controls are replaced; soils whose drainage group has no
  picture (Algansee, Raveenwash, Medway) no longer stop the macro; splash screen added.
