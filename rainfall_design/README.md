# Rainfall and Design Storms 0.2.0

A QGIS plugin that gets daily rainfall for any point, checks it against a rain gauge, and
reports seasons, dry years and design storms. It also writes past weather files for AquaCrop and
DSSAT. Made for Sierra Leone; it works anywhere
between 50°S and 50°N. Second test version.

## Install

1. Download [`rainfall_design.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/rainfall_design-v0.2.0/rainfall_design.zip).
2. In QGIS, open Plugins > Manage and Install Plugins > Install from ZIP.
3. Choose `rainfall_design.zip` and click Install Plugin.

The tools appear under Plugins > Rainfall and Design Storms and in the Processing Toolbox.
The same menu opens tools 2, 3 and 4 on practice data, which is made up. QGIS 3.34 or later.

## Tools

1. **Get daily rainfall from satellite.** Choose a town or pick a point on the map. Saves a CSV
   with `date` and `rain_mm`, from 1981. The service prepares the data first, so a full record
   can take several minutes.
2. **Check and correct with a rain gauge.** Compares the satellite with a gauge over the days they
   share, and saves a corrected record. Suggests a safety margin for design storms.
3. **Rainfall report and design storms.** From tool 1, tool 2 or your own gauge file: averages by
   month and year, 1-in-5 dry and wet years, start and end of the rains, dry spells, and storms
   of 1, 2, 3 and 5 days for once in 2 to 100 years. Also saves the storms and the monthly
   rainfall of each year as CSV files.
4. **Write AquaCrop and DSSAT files.** Joins your rainfall with temperature, solar radiation, humidity and
   wind from NASA POWER (from 1981, needs internet) or from your own weather file, calculates reference
   evapotranspiration (ETo), and writes the weather files, a daily CSV, a report and a summary. The files
   have the same form as those of the Climate Projections for Crop Models plugin.

## Using the crop model files

**AquaCrop 7.1 or later.** Copy everything in the `AquaCrop` folder to the DATA folder of AquaCrop, and
choose the `.CLI` file as the climate file.

**DSSAT 4.8 or later.** Copy the `.WTH` file to `C:\DSSAT48\Weather`. In the experiment file, give the whole
8-character name as the weather station. **Set the CO₂ option in the simulation controls to W.**

**Comparing with projections.** Use this record for how crops did in past years. For the effect of climate change,
compare the future of a climate model with the past of the same model, not with this record.

## Your own weather file

A CSV with `date`, `tmin` and `tmax` (°C), and if you have them `srad` (MJ/m² a day), `rh` (%) and `wind`
(m/s at 10 m). Any of these columns in the rainfall file are used first.

## Rain gauge files

A CSV with a header row, a date column (or year, month and day columns) and a rain column in mm.
Leave missing days blank. −99 and similar count as missing, and `tr` or `trace` as 0.

## What to keep in mind

- Rainfall is CHIRPS version 2, about 5 × 5 km. Its daily amounts are 5-day totals divided
  among the days, so heavy storms, dry spells and rain days are the least certain results.
- Production of CHIRPS version 2 ends with December 2026. Keep the files you download. Version 3
  is not supported yet.
- NASA POWER covers about 55 km for temperature, humidity and wind, and 110 km for solar radiation. Hills and the
  coast are smoothed out. Its radiation starts in 1984: earlier days are estimated from the temperature range.
- Design storms from satellite rainfall that has not been checked with a gauge are provisional.
- A planning aid. Have designs reviewed locally before building.

## Starting values to check locally

| Setting | Default | Basis |
|---|---|---|
| Safety margin on design storms | 20% | Planning assumption; use the value tool 2 suggests |
| Rain day | 1 mm | Common practice |
| Start of the rains | 20 mm in 3 days from 1 March, no dry spell over 10 days in the next 30 | Planning assumption, after common West African definitions |
| End of the rains | From 1 October, before 20 days with less than 20 mm | Planning assumption |

## How it works

- **Years** with more than 5% of days missing are left out.
- **Design storms** fit a Gumbel curve (or GEV) to the largest total of each year by L-moments. The
  90% range comes from resampling the years 400 times.
- **Correction** multiplies each day by gauge ÷ satellite for its month. Months with little rain are
  drawn towards the overall factor.
- **Missing rain** in tool 4 is filled with NASA's rain, scaled to your record by month. The report says on how many days.
- **ETo** is FAO 56 Penman-Monteith. **CO₂** is measured to 2014, then the SSP2-4.5 scenario.

## Tests

- `python tests/test_core.py` checks the calculations against known answers, and the download
  against stand-in servers.
- `python tests/test_qgis.py` runs every tool. It needs a Python that can import `qgis`.
- The practice files were also run in AquaCrop 7.4 and DSSAT 4.8.6, which read back the weather the plugin wrote.

## License

GPL-3.0-or-later. See `LICENSE` and `COPYING`. Rainfall data: Climate Hazards Center, University of
California, Santa Barbara, through ClimateSERV (SERVIR). Other weather: NASA POWER, Langley Research Center.
CO₂: Meinshausen, M. and others (2020), Geoscientific Model Development 13, 3571–3605.
