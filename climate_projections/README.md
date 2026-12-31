# Climate Projections for Crop Models 0.1.0

A QGIS plugin that downloads daily climate projections for any point, corrects them with a local rain
record, and writes weather files for AquaCrop and DSSAT. Made for Sierra Leone; it works on land
anywhere between 60°S and 90°N. First test version.

## Install

1. Download [`climate_projections.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/climate_projections-v0.1.0/climate_projections.zip).
2. In QGIS, open Plugins > Manage and Install Plugins > Install from ZIP.
3. Choose `climate_projections.zip` and click Install Plugin.

The tools appear under Plugins > Climate Projections for Crop Models and in the Processing Toolbox.
The same menu opens tool 2 on practice data, which is made up. QGIS 3.34 or later.

## Tools

1. **Get daily climate projections.** Choose a town or a point, the scenarios, the climate models and the
   years. Saves rain, temperature, solar radiation, humidity and wind for the past and the future of each
   climate model. The starting choices need about 3,600 small requests, so leave it running. If it stops,
   run it again with the same folder and it carries on.
2. **Correct, and write AquaCrop and DSSAT files.** Corrects each climate model with your own rain record,
   calculates reference evapotranspiration (ETo), and writes the weather files and a report of what changes.

## Using the files

**AquaCrop 7.1 or later.** Copy everything in the `AquaCrop` folder to the DATA folder of AquaCrop, and
choose a `.CLI` file as the climate file. The CO₂ of the scenario comes with it.

**DSSAT 4.8 or later.** Copy the `.WTH` files to `C:\DSSAT48\Weather`. In the experiment file, give the whole
8-character name as the weather station. `DSSAT_files.csv` says which climate model and scenario each file
holds. **Set the CO₂ option in the simulation controls to W.** Otherwise DSSAT uses 380 ppm in every year.

## Local record

A CSV with a header row, dates and rain in mm: a rain gauge, or the file from the Rainfall and Design
Storms plugin. It needs at least 10 full years within the past years of tool 1. Columns called `tmin` and
`tmax` are corrected too. Without a record the files have only NASA's correction, to a coarse global one.

## What to keep in mind

- These are not forecasts. A file for 2050 holds a possible year, not the weather of 2050. Compare averages
  over 20 to 30 years, past and future, of the same climate model.
- Climate models disagree about rain in West Africa. Use at least five, and report the range.
- The correction fixes the amounts of rain, not the order of wet and dry days. Dry spells and the start of the
  rains are less certain than monthly totals.
- One cell is about 25 × 25 km. Hills and the coast are smoothed out.

## Starting values to check locally

| Setting | Default | Basis |
|---|---|---|
| Climate models | GFDL-ESM4, IPSL-CM6A-LR, MPI-ESM1-2-HR, MRI-ESM2-0, UKESM1-0-LL | The five of the ISIMIP3b project |
| Scenarios | SSP1-2.6, SSP2-4.5, SSP5-8.5 | Low, middle and very high emissions |
| Years | 1985–2014 and 2031–2060 | 30 years each |
| Elevation | 100 m | Has little effect: ETo differs by about 1% between 50 and 450 m |

## How it works

- **Data.** NASA NEX-GDDP-CMIP6, newest version of each file. Humidity over 100% and impossible radiation are
  replaced, and the report says on how many days.
- **Calendars.** Some climate models have no 29 February, or 360 days a year. The missing days are filled so
  that the rain of the year stays the same.
- **Correction.** Quantile delta mapping by month (Cannon and others, 2015): the past takes on the spread of the
  local record, and the future keeps the change the climate model gives.
- **ETo.** FAO 56 Penman-Monteith. Missing humidity, wind or radiation is estimated as FAO 56 advises, and noted.
- **CO₂.** Yearly values of each scenario from Meinshausen and others (2020).

## Tests

- `python tests/test_core.py` checks the calculations, including FAO 56's worked example, and the download
  against a stand-in server.
- `python tests/test_qgis.py` runs both tools. It needs a Python that can import `qgis`.
- The practice files were also run in AquaCrop 7.4 and DSSAT 4.8.6, which read back the rain, ETo, temperature
  and CO₂ the plugin wrote.

## License

GPL-3.0-or-later. See `LICENSE` and `COPYING`. Projections: Thrasher, B. and others (2022), NASA Global Daily
Downscaled Projections, CMIP6, Scientific Data 9, 262. CO₂: Meinshausen, M. and others (2020), Geoscientific Model
Development 13, 3571–3605.
