# Field Record

**[Open the page](https://bhudus.github.io/QGIS_Tools/calculators/field_record/)** · Test version

A phone page for recording field measurements at swamp and farm sites in Sierra Leone: stream flow, flood marks,
groundwater, soil, canals and bunds, and rain gauge readings, with the GPS position. After it has been opened once
with a signal, it works without one.

## Where the records are

Only on the phone, in the browser that was used, until they are sent. Nothing is uploaded. Send them every day.
On an iPhone, add the page to the home screen first and always open it from there: Safari can delete the records of
a page that has not been used for 7 days.

## Files

| File | For |
|---|---|
| `field_records_DATE.csv` | Excel, one row for each record |
| `field_points_DATE.geojson` | QGIS, drag it into the map. Sites and records, without the rain |
| `rain_SITE.csv` | Rainfall and Design Storms plugin, as the rain gauge file. Dates are year-month-day |
| `field_records_backup_DATE.txt` | Bringing the records in again, or putting several phones together |

`water_below_ground_cm` is negative where water stands above the ground.

## How things are worked out

* **Float:** width × mean depth × surface speed × a factor of 0.66 (water up to 30 cm deep) to 0.80, from the
  USBR Water Measurement Manual, table 13-1. Five evenly spaced depths, zero at both banks. Expect an error of 20% or more.
* **Bucket:** litres divided by the mean time.
* **Soil texture:** the ribbon method of FAO and USDA.
* **Rain:** a morning reading is dated the day before. Readings over more than one day are left out of the rain file.

`index.html` is the whole page. `sw.js` keeps the copy on the phone.
