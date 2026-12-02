# SSURGO septic soil map (QGIS plugin)

This plugin turns a lot or field boundary into a septic soil map. For the
dominant soil of each SSURGO map unit, it estimates the values the Illinois
Private Sewage Disposal Code (77 Ill. Adm. Code 905) uses to size and site a
seepage field or bed. The data come from USDA-NRCS Soil Data Access, the
database behind Web Soil Survey.

The output is ready to use as the soils layer of
[Illinois Drainfield Suitability](../il_drainfield_suitability).

These are screening estimates from county-scale soil maps. A soil
investigation by a qualified person (905.55) sets the real loading rate and
limiting layer.

## Install

1. Download [`ssurgo_septic_soil.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/ssurgo_septic_soil-v0.1.0/ssurgo_septic_soil.zip).
2. In QGIS, open **Plugins → Manage and Install Plugins → Install from ZIP**.
3. Choose `ssurgo_septic_soil.zip` and click **Install Plugin**.
4. QGIS may warn that installing plugins from ZIP can be unsafe. Accept the warning to continue.

Requires QGIS 3.22 or newer and an internet connection.

## Use

1. Load a lot or field boundary (any polygon layer with a CRS). Alternatively,
   click **Trace Lot and Get Septic Soil Map** on the toolbar and click the
   corners of the lot. Right-click or press Enter to finish.
2. Open the tool. It's under **Vector → SSURGO septic soil map → Get Septic
   Soil Map for Polygons…**, or in the Processing Toolbox under **SSURGO
   septic soil map → Soils**.
3. Enter the planned depth of the bed or trench bottom (default 24 in) and how
   far below it to look for the most limiting soil (default 36 in).
4. Choose a label and click **Run**.

The map is colored by Design Group: green for fast soils, red for slow, gray
for not recommended. If you save it as a shapefile, a `.qml` style file is
saved next to it.

## Using it with Illinois Drainfield Suitability

Save the septic soil map in a **projected** CRS. The output uses the boundary
layer's CRS, so start from a boundary in NAD83 / Illinois East or West, or
reproject the result. Then pick it as the soils layer in Illinois Drainfield
Suitability. Its field choices default to `design_grp` (with the
Design Group sizing basis), `limit_in` (inches) and `texture`. To size from
the loading rate instead, choose the loading-rate basis and the `load_rate`
field.

## Fields

| Field | Meaning |
|---|---|
| `mukey`, `musym`, `muname`, `compname`, `comppct` | Map unit and its dominant component |
| `drainage`, `hydgrp`, `acres` | Drainage class, hydrologic group, area |
| `shwt_in` | Seasonal high water table, inches. This is the shallowest "wet" soil moisture depth in any month or, if there's none, the map unit's annual minimum water table. It describes natural conditions, before tile drainage. |
| `restr_in`, `restr_kind` | Shallowest restrictive layer (bedrock, fragipan, dense till, and so on). Abrupt textural changes are left out. |
| `limit_in`, `limit_by` | **Depth to the limiting layer** (inches) and what it is. This is the shallowest of the water table, a restrictive layer, or a bedrock (R, Cr), fragipan (x), densic (d) or thick organic horizon. If none is found, it's the bottom of the soil description. |
| `ctrl_hz` | The horizon that sets the loading rate: the lowest-rated horizon from the bed bottom down to the evaluation depth or the limiting layer |
| `texture`, `tex_row` | That horizon's texture and its Illustration M Exhibit B row (1–9) |
| `structure`, `consist`, `parent` | Its structure, moist consistence and parent material, for checking the Exhibit B column by hand |
| `ksat_inhr`, `perm_class` | Its Ksat in in/hr and permeability class |
| `rate_range` | Loading rates Exhibit B allows for the texture row |
| `load_rate` | **Estimated loading rate**, gal/sq ft/day. 0 means not recommended. |
| `design_grp`, `sqft_br` | **Design Group** (II–XII, or NR) and trench field area per bedroom, from Exhibit A. A seepage bed needs 1.5 times this area. |
| `req_sep_in` | Separation required by 905.60(a)(7): 36 in for Design Groups I–VI or rates above 0.62, otherwise 24 in |
| `max_bed_in` | Deepest bed bottom that keeps that separation (`limit_in − req_sep_in`). A negative value is the depth of fill or mound needed above grade. |
| `nrcs_sept`, `nrcs_why` | NRCS "ENG - Septic Tank Absorption Fields" rating and its main reasons, for comparison |
| `notes` | Assumptions and warnings |

## How the loading rate is estimated

Illustration M sets a loading rate from the texture of the most limiting layer
(Exhibit B rows), plus its structure grade, moist consistence and parent
material (Exhibit B columns A–O). Each rate belongs to one Design Group in
Exhibit A.

SSURGO doesn't record structure and consistence reliably enough to pick the
Exhibit B column, so the plugin works in three steps:

1. **Texture row.** The horizon's texture gives its Exhibit B row, which bounds
   the possible rates. For example, a silt loam (row 5) can be anywhere from
   0.27 to 0.75. Silty clay loam and clay loam fall in row 6 below 35% clay
   and row 7 at or above it. Very and extremely gravelly sands are row 1, and
   organic, fragic, lithic and paralithic material is row 9. Both rows are not
   recommended.
2. **Ksat.** Within that range, the rate comes from the horizon's Ksat and the
   permeability range of each Design Group in Exhibit A:

   | Permeability | Ksat (in/hr) | Design Group |
   |---|---|---|
   | Very rapid | > 20 | I (not recommended) |
   | Rapid | 6–20 | II |
   | Moderately rapid, high / low | 3.46–6 / 2–3.46 | III / IV |
   | Moderate, very high / high / – / low | 1.48–2 / 1.10–1.48 / 0.81–1.10 / 0.6–0.81 | V / VI / VII / VIII |
   | Moderately slow, high / low | 0.35–0.6 / 0.2–0.35 | IX / X |
   | Slow | 0.06–0.2 | XI |
   | Very slow | < 0.06 | XII |

   The high and low parts of a class are split evenly on a log scale.
3. **Clamp.** The estimate is limited to the range for the texture row and
   rounded down to a rate that appears in that row. Where Ksat is below the
   range of a row that includes N/R cells, the notes warn that massive or firm
   material there would be not recommended.

The plugin uses the dominant component of each map unit only.

## Limitations

- SSURGO map units are mapped at 1:12,000–1:24,000 and describe typical soils,
  not your lot. Inclusions of wetter or shallower soils are common.
- Water tables describe natural conditions, before tile drainage. 905.60
  allows artificial drains to lower a seasonal water table only when they're
  designed for it.
- The Exhibit B table is in `septic.py`. All 15 columns are transcribed, so
  if a soil classifier gives you the structure and consistence, you can check
  the exact cell there.
