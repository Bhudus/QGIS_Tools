# Roof Tank and Rainfall

**[Open the page](https://bhudus.github.io/QGIS_Tools/calculators/roof_tank/)** · Test version

A phone page that sizes a rainwater tank for a home, school or clinic in Sierra Leone, and
shows monthly rainfall by district. After it has been opened once with a signal, it opens
without one.

## How it works

The tank is followed day by day for a year: rain on the roof × roof share goes in, daily use
comes out, and water above the tank size overflows. Each month's rain is spread evenly over
its days, so short dry spells in the rainy season do not show. The suggested size is the
smallest that never runs dry, at least 7 days of use, rounded up.

## Rainfall

* **Western Area:** Freetown gauge averages, 1961-1990 (World Meteorological Organization).
* **Bo:** gauge averages credited to NOAA.
* **Other districts are estimates:** the district's median yearly total from Wadsworth,
  Jalloh and Lebbie (2019), *Climate* 7(12):144, shared over the months in the national
  pattern for 1961-1990 (CRU, University of East Anglia).
* The usual start of the rains is from the same 2019 study.

## Assumptions to check

* Dry year: 20% less rain, and none counted from 1 December until the rains usually start.
* Water use per person per day: 7 or 20 litres at home, 3 per school pupil, 5 per clinic
  outpatient.
* Share of rain that reaches the tank: metal 0.85, tiles or concrete 0.75, thatch 0.2.

## Files

`index.html` is the whole page. `sw.js` keeps the copy on the phone, and
`manifest.webmanifest` and the icons are for adding it to the home screen.
