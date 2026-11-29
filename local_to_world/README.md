# Local to World Coordinates

A QGIS plugin that moves a survey made in **local coordinates** onto a real
**coordinate system** (State Plane, UTM), so old survey data lines up with aerial
imagery, LiDAR, field boundaries and new GPS work.

A typical case: a total-station survey from years ago, set up on an assumed
origin (N 5000, E 5000, elevation 100), with north wherever the crew pointed the
instrument. The points are good relative to each other, but they sit nowhere on
the map. With two or more points that can still be found in the field (or seen
on imagery), this plugin works out where the whole survey belongs and moves it
there.

**Processing ▸ Toolbox ▸ Local to world coordinates ▸ Local survey to world
coordinates**, or **Vector ▸ Tile Drainage**, or the toolbar button.

## What you need

1. **The survey**: the point file from the data collector, or a layer in local
   coordinates.
2. **The local units**: US survey feet, international feet or metres.
3. **Something tying the survey to the world**, one of these:
   - **Control points** (recommended): two or more survey points with a known
     world position. That can be a GPS (RTK) shot on a pin or corner that is
     still there, or a point you can see on aerial imagery (a culvert end, a
     building corner), digitized in QGIS. Three or more give a check on each
     other.
   - **One reference point and a rotation**: the world position of one survey
     point and the direction of the survey's north.

## Inputs

| Setting | |
|---|---|
| Survey data | *Point file* (text or CSV from the data collector) or *Vector layer* in local coordinates. |
| Point file, Column order | P point number, N northing, E easting, Z elevation, D description: `P,N,E,Z,D` (default), `P,E,N,Z,D`, `N,E,Z,D`, `E,N,Z,D`, `P,N,E,D`, `P,E,N,D`. Comma, tab, semicolon or space between the fields; header and note lines are skipped and counted in the log. |
| Layer, Point number field | Any layer whose coordinates are local, for example a DXF of the survey loaded into QGIS. Its coordinate system is ignored: x is read as easting and y as northing. The point number field (points only) matches control points by number. |
| Local units | US survey feet (default), international feet or metres. |
| World coordinate system | A projected system: State Plane (e.g. Illinois East, EPSG:3435), UTM, etc. Default: the project's. |

### Method

**Control points: two or more points known in both systems** (default)

| Setting | |
|---|---|
| Control points | A point layer of the world positions, in **any** coordinate system: GPS shots loaded from a CSV in latitude/longitude are fine. |
| Survey point number field | Matches each control point to the survey point with the same number, **or** |
| Local northing / easting fields | the control layer carries the local coordinates itself (when the control points are not in the survey file). |
| World elevation field | Optional, in the output elevation units, for the elevation shift. |
| Flag tolerance (advanced) | Flag any control point farther off than this (local units). 0: only the 3 × RMS test. |
| Leave out those flagged and fit again | Off by default. |

The shift, rotation and (optionally) scale are fitted by least squares (a
Helmert transformation). Each control point is then **checked by leaving it
out**: the transformation is fitted to the others and the distance from where
they put the point to its known position is reported (`LEFT_OUT`). A point
more than three times the RMS of the others (with four or more points), or
over the tolerance, is flagged **Check** (red in the check layer). A bad point
pulls the full fit toward itself, so its own residual can look small; the
left-out distance does not hide it. Correct or remove it, or tick *leave out
those flagged*, and run again.

**One reference point and a rotation**

| Setting | |
|---|---|
| Reference point number, or local northing / easting | Which survey point is known (default N 5000, E 5000). |
| World position | Click it on the map, or type it with its coordinate system, e.g. `-90.1354835,40.4502679 [EPSG:4326]` for longitude, latitude from a GPS. |
| Rotation | The azimuth of the survey's north in the world grid, degrees clockwise from grid north: `12.5`, `12 30 00` or `12°30'00"`. Use 0 if the survey was turned to grid north (or to shift it only). |
| Local / world elevation of the reference point | For the elevation shift. |

### Scale

Total stations measure **ground** distances. Grid distances on a projected
system differ by the *combined scale factor*: typically tens of parts per
million, a few hundredths of a foot per 1000 ft. That is small for drainage
work but it adds up across a large site.

| Scale | |
|---|---|
| None (default) | Distances as surveyed. |
| Ground to grid | The combined factor at the site: the projection's scale factor, times the elevation factor if the site's **ellipsoid height** is given (advanced; about the elevation less 33 m in the Midwest). |
| Given scale factor | Grid / ground, e.g. from the surveyor's notes. |
| Solve from the control points | Fitted with the rest (needs control). A solved scale far from 1 means wrong units or a bad control point; the log says which looks likely (e.g. "the local units may be metres, not feet"). |

### Elevations

| Elevations | |
|---|---|
| Keep as surveyed (default) | |
| Shift by a constant | In the output elevation units. |
| Shift to the control / reference point elevations | The median difference over the control points with both elevations (or the reference point's). |
| Shift to a DEM | The median difference between a DEM (LiDAR) and the surveyed elevations over the whole survey. Shots that are not on the ground (tops of structures, ditch bottoms) do not throw it off. Give the DEM's elevation units. |

**Output elevation units**: the same as the local units (default), metres, US
survey feet or international feet.

## Outputs

- **Survey in world coordinates**. From a point file: points (3D when there
  are elevations) with `POINT`, `DESC`, `LOCAL_N`, `LOCAL_E`, `LOCAL_Z`,
  `NORTHING`, `EASTING`, `ELEV`, `LAT`, `LON`. From a layer: its features,
  moved, with their own fields (Z shifted when the layer has Z).
- **Control point check**: each control point at its world position, with its
  local coordinates, where the fit puts it (`FIT_N`, `FIT_E`), the residual
  (`D_N`, `D_E`, `RESIDUAL`), the left-out distance (`LEFT_OUT`) and `STATUS`
  (OK, Check, Left out), in map units.
- **World point file for the data collector** (optional): the points in world
  coordinates, in the same column order as the input file, 3 decimals.

The **log** gives the transformation: a reference point in both systems, the
rotation, the scale factor in ppm, the RMS of the control, and the elevation
shift. It also gives the one-point settings that reproduce it, so **later
files from the same site** can be converted without the control.

## Tips

- Spread the control points around the survey, not in a line or a cluster:
  the rotation is only as good as their spread.
- Two control points fix the transformation but cannot check each other
  (with the scale solved they fit exactly). Use three or more when you can.
- If the RMS is larger than the control is good for (a few hundredths of a
  foot for RTK on pins, a foot or more for points digitized on imagery), look
  at the check layer for the point to blame.
- If nothing lines up, check the column order (northing and easting swapped
  is the most common mistake) and the local units.

## Testing

`test/test_core.py` tests the transformation (no QGIS needed):

    python local_to_world/test/test_core.py

`test/run_scenarios.py` runs the whole Processing algorithm on a stand-in for
the QGIS classes (`test/fake_qgis.py`) against a known transformation: control
by point number or local coordinates, GPS control in latitude/longitude,
ground to grid, the one-point method, elevations from control and from a
DEM, a bad control point flagged and left out, a 3D line layer, and the
point file output.

## Licence

GNU General Public License v3 or later; see `LICENSE` and `COPYING`.
