# Canal and Spillway Size

**[Open the page](https://bhudus.github.io/QGIS_Tools/calculators/canal_spillway/)** · Test version

A phone page that sizes canals, bund spillways and pipes for small valleys in Sierra Leone, with a
sketch and dimensions in cm. It can also check a canal you already have. After it has been opened once
with a signal, it opens without one.

## How it works

* **Canals:** Manning's equation. The size is worked out with weeds in the canal, and the speed is
  checked for a clean one (roughness 0.025). On ground that is too steep for the soil, it gives a flatter
  bed and the number of stone drops. Speed limits are from FAO's Irrigation Manual, bank slopes from FAO
  Training Series, and the bank above the water in supply canals from FAO's canal manual.
* **Spillways:** grass and rock use the depth, speed and flow for each metre of width in FAO Irrigation and
  Drainage Paper 64. Sills use flow = C × width × depth^1.5, with C 1.7 for concrete and 1.5 for stone.
  The bund top is at least 50 cm above the spillway and 30 cm above the flood.
* **Pipes:** flowing full, with the water downstream at the top of the pipe.
* **Flow:** typed in, or from the rice area, or from the hillside with the rational method and Kirpich's
  travel time.

## Assumptions to check

* 200 mm of rain in a very wet day, about once in 25 years. No published design storm was found.
* 100 mm a day to drain from rice land. 2 litres a second per ha to irrigate rice.
* Share of rain that runs off: forest 35%, bush and farms 50%, farms, villages and bare ground 65%.
* Roughness with weeds: 0.03, 0.035 and 0.05.

A flood worked out from the hillside is a rough estimate. The real one could be half as big, or more than
twice. A first estimate for small canals and low bunds, not a design for bunds over 2 m high.

## Files

`index.html` is the whole page. `sw.js` keeps the copy on the phone, and `manifest.webmanifest` and the
icons are for adding it to the home screen.
