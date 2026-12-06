# SSURGO drainage soil map (QGIS plugin)

Turns a field boundary into a labeled soil map. It uses USDA-NRCS Soil Data Access, the database behind Web Soil Survey.

## Install

1. Download [`ssurgo_soil_map.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/ssurgo_soil_map-v1.15.0/ssurgo_soil_map.zip).
2. In QGIS, open **Plugins → Manage and Install Plugins → Install from ZIP**.
3. Choose `ssurgo_soil_map.zip` and click **Install Plugin**.
4. QGIS may warn that installing plugins from ZIP can be unsafe. Accept the warning to continue.

Requires QGIS 3.22 or newer and an internet connection.

The plugin is also listed under **Vector → Tile Drainage**, a menu shared by the drainage tools in this repository, as well as under **Vector → SSURGO drainage soil map**.

## Use with a shapefile

1. Load your field boundary shapefile, or any polygon layer. The layer needs a CRS, which for a shapefile means a `.prj` file.
2. Open the tool in either of these ways:
   - **Vector → SSURGO drainage soil map → Get Soil Map for Polygons…**
   - The soil-layers toolbar button.
   - In the Processing Toolbox, **SSURGO drainage soil map → Soils → Get soil map for polygons (SSURGO)**.
3. Pick the input layer and choose what to label the soils with: the soil name, the map unit symbol, both, the series name only (e.g. Drummer), the drain spacing, soil name and drain spacing, the subirrigation spacing, soil name and subirrigation spacing, drain depth / spacing (e.g. 3.5 ft / 70 ft), the drain envelope (sock), or soil name and drain envelope. Enter the drain depth and drainage coefficient (see [Drain spacing](#drain-spacing)).
4. Under **Soil map**, click **…**, choose **Save to File**, and pick a `.shp` file name.
5. Click **Run**.

The output loads with a different color for each soil and a label on each polygon. A `.qml` file with the same name is saved next to the shapefile, so the colors and labels come back whenever the shapefile is opened.

## Trace a field on the map

1. Zoom to the field. Aerial imagery helps; add it with the QuickMapServices or XYZ Tiles browser entries.
2. Click **Trace Field and Get Soil Map** on the toolbar, or open it from **Vector → SSURGO drainage soil map**.
3. Click each corner of the field. Right-click or press Enter to finish.
   - Backspace removes the last corner.
   - Esc starts over.
   - Snapping applies if you've turned it on.
4. A "Traced field" layer is added and the soil map tool opens with it already selected. Click **Run**.

The traced field is a temporary layer. To keep it, save the **Field boundary outline** output to a `.shp` file, or right-click the layer and choose **Make Permanent**.

## Field boundary outline

**Outline the field boundary on the soil map** is checked by default. It adds a **Field boundary outline** layer on top of the soils: a bold yellow-and-black line with an `acres` field. Uncheck it to get the soil map only.

## Color soils by

**Color soils by** sets how the soil map is colored:

- **Distinct soils (QGIS Greens ramp)** (default): each soil gets its own shade of green, spread so neighboring entries in the legend look different.
- **Drainage class:** dry tan (excessively drained) to wet dark blue (very poorly drained), so the areas that need drainage stand out.
- **Drain spacing:** graduated blues in up to six classes, darker for narrower spacing (more drain per acre).
- **Texture above the drains** (`tex_above`): sands yellow, loams brown, silts olive, clays red to violet.

Soils with no value for the chosen scheme, such as water or pits, are gray. The colors are saved in the `.qml` style next to a saved shapefile.

## Output fields

| Field | Meaning |
|---|---|
| mukey, musym | Map unit key and map unit symbol |
| muname | Soil name, without the slope or flooding phase |
| series | First word of the soil name, the series (e.g. Drummer, Sawmill) |
| compname | Dominant component (soil series) |
| drainage | Drainage class |
| hydgrp | Hydrologic soil group |
| tex_above | USDA texture from the surface to drain depth (thickness-weighted sand, silt and clay of the dominant component's horizons) |
| acres | Geodesic acres of this soil polygon |
| ka_ftday | Ksat above the drains (ft/day), thickness-weighted from the surface to drain depth |
| kb_ftday | Ksat below the drains (ft/day), thickness-weighted from drain depth to the impermeable layer |
| barrier_ft | Depth to the impermeable layer (ft) |
| spacing_ft | Drain spacing (ft) from the Hooghoudt equation, to the nearest 5 ft |
| ka_sub | Ksat (ft/day) of the saturated zone above the drains during subirrigation |
| subirr_ft | Subirrigation drain spacing (ft) from the inverse Hooghoudt equation, to the nearest 5 ft |
| hw_ft | Subirrigation water level held over the drains, height above the drain (ft) |
| hm_ft | Lowest mid-drain water table during subirrigation, height above the drain (ft) |
| supply_in | Depth below the effective root zone from which the soil can supply the irrigation coefficient by upward flow (in). Empty with entered water levels. |
| ksat_prof | Ksat of each horizon, as `top-bottom:Ksat/low/high` with depths in cm and Ksat in m/day (SSURGO representative, low and high values), separated by `;`. Read by the [Drain spacing recalculator](../drain_spacing_recalc) to work out spacings and spacing ranges for other drain depths. |
| env_rec | Drain envelope (sock) recommendation for the soil at drain depth: No envelope, Knit sock optional, Knit sock, Knit sock, fine (Type H), Sand sock or Not rated. See [Drain envelope](#drain-envelope-sock). |
| env_why | The criteria that set the recommendation (clay, plasticity index, clay/silt ratio, d50, sock opening) and the horizon, in cm. |
| env_d90 | d90 (µm) of that horizon, from its SSURGO sand and silt fractions. |
| env_aos | Largest sock opening O90 (µm), 2.5 × d90, for soils with less than 10% clay. |

## Drain spacing

Set **Drain depth (ft)** (default 3.5) and **Drainage coefficient (in/day)** (default 0.375, i.e. 3/8 in/day). The **Drain diameter** under Advanced Parameters (default 4 in) only affects the equivalent depth.

Spacing comes from the steady-state [Hooghoudt equation](https://en.wikipedia.org/wiki/Drainage_equation), with the water table midway between drains at the soil surface, so the head h equals the drain depth:

q L² = 8 Kb d h + 4 Ka h²

- q is the drainage coefficient and L is the drain spacing.
- Ka and Kb come from SSURGO `ksat_r` for the dominant component's horizons, thickness-weighted above and below drain depth.
- d is the equivalent depth. It is computed from L, the depth D of the impermeable layer below the drains and the drain radius, using van der Molen and Wesseling (1991). Because d depends on L, the equation is solved numerically.
- The impermeable layer is the shallowest SSURGO restrictive layer, such as bedrock, a fragipan or a dense till. Abrupt textural changes don't count. If there is no restrictive layer, the bottom of the soil description is used, usually 60 to 80 in.
- If the impermeable layer is at or above drain depth, D is 0. Spacing then uses only flow above the drains, and the log shows a warning.
- Soils with no Ksat data, such as water, pits or urban land, get no spacing.

## Subirrigation spacing

Set **Irrigation coefficient for subirrigation (in/day)** (default 0.25), the design peak ET rate the drains must supply.

### Water levels from soil properties (default)

**Subirrigation water levels** is set to **From soil properties (NEH 624, Chapter 10)** by default. Each soil then gets its own water levels, following USDA-NRCS National Engineering Handbook Part 624, Chapter 10 (Water Table Control):

- **Water level over the drains (`hw_ft`).** It is held below the crop's effective root zone plus a safety zone. Set **Effective root zone depth** (default 12 in, about half the root depth; the handbook uses 12 in for corn) and **Safety zone below the effective root zone** (default 9 in; the handbook asks for at least 6 in and prefers 9 to 12 in). With the defaults, water is held 21 in below the surface, as in the handbook's Examples 10-2 and 10-4.
- **Lowest mid-drain water table (`hm_ft`).** It may fall to the effective root zone plus the depth from which the soil can still supply the irrigation coefficient (the peak ET) by upward flow from the water table (`supply_in`). The handbook reads this depth from upward-flux curves for 11 soils (Figure 10-33). Here it is calculated for each soil the same way: steady upward flow through each horizon, using van Genuchten–Mualem unsaturated conductivity from Rosetta 3 (sand, silt, clay and bulk density, with Rosetta's unsaturated K0 and L parameters), with the roots holding the root zone at no more than 15,000 cm suction. If Rosetta 3 can't be reached, Rosetta 3 class averages for each horizon's texture are used.

If a soil can't supply the peak ET from below the safety zone, there is no allowable sag and it gets no subirrigation spacing; the log says how many soils this applied to. If the water table could fall below the drains midway between them, the mid-drain water table is set at drain level.

Calculated this way, the supply depth for the handbook's example rate of 0.25 in/day ranges from about 7 in (clay) to 35 in (silt) across the texture classes, the same range as Figure 10-33; a Goldsboro-like sandy loam over sandy clay loam gives 13 in, against 16 in read from the figure.

### Entered water levels

Choose **Values entered below** to use the same **Entered: water level at the drains** (default 2.0 ft) and **Entered: mid-drain water table** (default 1.5 ft) for every soil. Both are heights above the drains. The level at the drains must be higher than the mid-drain water table and no higher than the drain depth.

### Equation

The spacing uses the inverse Hooghoudt equation. Water held at Hw in the drains flows out to the midplane, where the water table is Hm:

q L² = 8 Kb d (Hw − Hm) + 4 Ka (Hw² − Hm²)

- q is the irrigation coefficient.
- Kb, d and the impermeable layer are the same as for drainage.
- Ka (`ka_sub`) is averaged over the saturated zone above the drains, from Hw down to the drains, rather than from the surface.

Treat the results as a design starting point. SSURGO Ksat values are estimates for a soil series, not field measurements.

## Drain envelope (sock)

`env_rec` recommends whether the drains need an envelope, and which kind, from the soil around them: the riskiest horizon from 30 cm (1 ft) above the drain depth to 15 cm below it. The criteria are the published ones for the need for an envelope (FAO Irrigation and Drainage Paper 60, Chapter 6; MSU Extension bulletin E3467):

| Recommendation | When |
|---|---|
| No envelope | 30% clay or more or a plasticity index of 12 or more. |
| Knit sock optional | 20–30% clay that is cohesive (plasticity index 6 or more, clay/silt ratio 0.5 or more): sedimentation is unlikely, but possible. |
| Knit sock | Less than 20% clay, a plasticity index under 6, or a clay/silt (2–20 µm) ratio under 0.5 (or less than 10% clay where 2.5 × d90 is 600 µm or more). A standard knit sock (ASTM D6707 Type A, largest opening 0.600 mm) is enough, because soils with some clay bridge over its openings. |
| Knit sock, fine (Type H) | Less than 10% clay, where 2.5 × d90 is 425–600 µm: a Type H knit sock (0.425 mm). |
| Sand sock | Less than 10% clay, where 2.5 × d90 is under 425 µm (fine and very fine sands, coarse silts): a finer geotextile sock with its opening O90 at or below `env_aos`. |
| Not rated | No particle size data at drain depth. |

Soils with less than 10% clay have little cohesion, so the sock itself has to hold them back. Its largest opening, O90, should be no more than 2.5 times the soil's d90 (Dierickx's criterion for thin envelopes, FAO 60 Chapter 3); `env_aos` gives that limit in µm. `env_why` lists the criteria that set the recommendation and the horizon; `env_d90` is the horizon's d90 (log-linear between SSURGO's clay, fine silt, silt and five sand fractions). Confirm the soil with a particle size analysis at drain depth, and check the sock's apparent opening size (AOS) with the supplier.

## Notes

- An internet connection is required. The plugin uses QGIS's network settings, so a proxy set in QGIS Options applies.
- Areas outside SSURGO coverage return no soils, and the log shows a warning.
- Soil Data Access can time out on very large polygons, roughly tens of thousands of acres. Split those first.
- Soil properties are for each map unit's dominant component, the same simplification Web Soil Survey's "dominant component" option uses.

## References

- Stuyt, L. C. P. M., Dierickx, W. and Martínez Beltrán, J. (2005). *Materials for subsurface land drainage systems*. FAO Irrigation and Drainage Paper 60 Rev. 1, Chapters 3 and 6.
- Ghane, E. Knitted-sock or sand-slot. Michigan State University Extension bulletin E3467.
- ASTM D6707, Standard Specification for Circular-Knit Geotextile for Use in Subsurface Drainage Applications (Type A AOS 0.600 mm, Type H 0.425 mm).
- USDA-NRCS (2001). National Engineering Handbook Part 624, Chapter 10: Water Table Control.
- Zhang, Y. and Schaap, M. G. (2017). Weighted recalibration of the Rosetta pedotransfer model with improved estimates of hydraulic parameter distributions and summary statistics (Rosetta3). *Journal of Hydrology* 547, 39–53.
- Schaap, M. G. and Leij, F. J. (2000). Improved prediction of unsaturated hydraulic conductivity with the Mualem-van Genuchten model. *Soil Science Society of America Journal* 64, 843–851.
