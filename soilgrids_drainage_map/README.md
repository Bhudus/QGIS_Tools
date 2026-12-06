# SoilGrids drainage soil map (QGIS plugin)

The worldwide, metric companion to [SSURGO drainage soil map](../ssurgo_soil_map). Give it a field boundary anywhere in the world and it returns soil zones, each with a drain spacing and a subirrigation spacing in metres. It uses [ISRIC SoilGrids 2.0](https://soilgrids.org) for soil properties and [Rosetta 3](https://www.handbook60.org/rosetta/) for hydraulic conductivity.

SoilGrids values are machine-learning predictions on a 250 m grid, not mapped soils like SSURGO. Treat the zones and spacings as a first estimate, and use the SSURGO plugin in the United States.

## Install

1. Download [`soilgrids_drainage_map.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/soilgrids_drainage_map-v0.6.0/soilgrids_drainage_map.zip).
2. In QGIS, open **Plugins → Manage and Install Plugins → Install from ZIP**.
3. Choose `soilgrids_drainage_map.zip` and click **Install Plugin**.
4. QGIS may warn that installing plugins from ZIP can be unsafe. Accept the warning to continue.

Requires QGIS 3.22 or newer and an internet connection. The plugin is listed under **Vector → Tile Drainage** and **Vector → SoilGrids drainage soil map**.

## Use

1. Load your field boundary, or any polygon layer with a CRS. You can also click **Trace Field and Get Drainage Soil Zones (SoilGrids)** on the toolbar and click the field corners on the map. Right-click or press Enter to finish.
2. Open **Vector → SoilGrids drainage soil map → Get Drainage Soil Zones for Polygons (SoilGrids)…**, or find the tool in the Processing Toolbox.
3. Enter the drainage and subirrigation design values (see below), and choose what to label the zones with: the zone name, the drain or subirrigation spacing, the zone name with either spacing, drain depth / spacing (e.g. 1.2 m / 21 m), the drain envelope (sock), or the zone name and drain envelope.
4. Under **Soil zones**, click **…**, choose **Save to File**, and pick a `.shp` file name if you want to keep the result. A `.qml` style file with the same name is saved next to it.
5. Click **Run**.

## Inputs

| Input | Default | Notes |
|---|---|---|
| Drain depth (m) | 1.0 | |
| Drainage coefficient (mm/day) | 10 | |
| Depth to impermeable layer (m) | 2.0 | SoilGrids has no restrictive-layer data. SoilGrids stops at 2 m; a deeper barrier assumes the 1–2 m layer continues down to it. |
| Drain diameter (mm) | 100 | Advanced. Only affects the equivalent depth. |
| Irrigation coefficient for subirrigation (mm/day) | 6 | Typically the design peak ET. |
| Subirrigation water levels | From soil properties | Sets each zone's water levels from its soil properties, following NEH Part 624, Chapter 10 (see [Subirrigation water levels](#subirrigation-water-levels)), or uses the entered values below. |
| Effective root zone depth (m) | 0.30 | About half the root depth. Used with water levels from soil properties. |
| Safety zone below the effective root zone (m) | 0.23 | At least 0.15 m; 0.23 to 0.30 m preferred. Used with water levels from soil properties. |
| Entered: water level at the drains (m above drain) | 0.6 | Used with entered water levels. Must be higher than the mid-drain water table and no higher than the drain depth. |
| Entered: mid-drain water table (m above drain) | 0.45 | Used with entered water levels. |

## How the zones are made

1. For each field polygon, the plugin downloads SoilGrids sand, clay and bulk density at the six standard depths (0–5, 5–15, 15–30, 30–60, 60–100 and 100–200 cm) from the SoilGrids Web Coverage Service. If that service fails, it reads the same layers from the SoilGrids cloud files instead.
2. Each 250 m cell inside the field gets a USDA texture class above the drains (surface to drain depth) and below them (drain depth to the impermeable layer, up to 2 m).
3. Cells with the same pair of classes become one zone, named for example `silt loam over clay loam`, or `silty clay` when both are the same.
4. The zone's sand, silt, clay and bulk density are averaged layer by layer, weighted by the area of each cell inside the field.
5. Ksat for each zone and layer comes from Rosetta 3 (sand, silt, clay and bulk density model). If the Rosetta service can't be reached, Rosetta texture-class averages are used instead, and `ksat_src` says so.

Cells with no SoilGrids data (water, urban areas, or outside the SoilGrids soil mask) are left out, and the log says how many hectares that was.

## Spacing equations

Drain spacing uses the steady-state [Hooghoudt equation](https://en.wikipedia.org/wiki/Drainage_equation) with the water table midway between drains at the soil surface, so the head h equals the drain depth:

q L² = 8 Kb d h + 4 Ka h²

Subirrigation spacing uses the inverse Hooghoudt equation. Water held at Hw in the drains flows out to the midplane, where the water table is Hm:

q L² = 8 Kb d (Hw − Hm) + 4 Ka (Hw² − Hm²)

- q is the drainage coefficient, or the irrigation coefficient for subirrigation.
- Ka is the thickness-weighted Ksat above the drains. For drainage it runs from the surface to the drains; for subirrigation, over the saturated zone from Hw down to the drains.
- Kb is the thickness-weighted Ksat from the drains to the impermeable layer.
- d is the equivalent depth, from van der Molen and Wesseling (1991). Because d depends on L, the equation is solved numerically.

Spacings are rounded to the nearest metre.

## Subirrigation water levels

By default each zone gets its own subirrigation water levels, following USDA-NRCS National Engineering Handbook Part 624, Chapter 10 (Water Table Control):

- **Water level over the drains (`hw_m`).** It is held below the crop's effective root zone plus a safety zone (0.30 m and 0.23 m by default, i.e. 0.53 m below the surface).
- **Lowest mid-drain water table (`hm_m`).** It may fall to the effective root zone plus the depth from which the soil can still supply the irrigation coefficient (the peak ET) by upward flow (`supply_m`). The handbook reads this depth from upward-flux curves for 11 soils (Figure 10-33). Here it is calculated for each zone the same way: steady upward flow through each SoilGrids layer, using van Genuchten–Mualem unsaturated conductivity from Rosetta 3 (with Rosetta's unsaturated K0 and L parameters), with the roots holding the root zone at no more than 15,000 cm suction. If Rosetta 3 can't be reached, Rosetta 3 class averages for each layer's texture are used.

If a zone can't supply the peak ET from below the safety zone, there is no allowable sag and it gets no subirrigation spacing; the log says how many zones this applied to. If the water table could fall below the drains midway between them, the mid-drain water table is set at drain level.

## Color zones by

**Color zones by** sets how the soil zones are colored (SoilGrids has no drainage classes):

- **Distinct soils (QGIS Greens ramp)** (default): each zone gets its own shade of green, spread so neighboring entries in the legend look different.
- **Drain spacing:** graduated blues in up to six classes, darker for narrower spacing (more drain per hectare).
- **Texture above the drains** (`tex_above`): sands yellow, loams brown, silts olive, clays red to violet.

Zones with no value for the chosen scheme are gray. The colors are saved in the `.qml` style next to a saved shapefile.

## Output fields

| Field | Meaning |
|---|---|
| field_id | Input feature the zone belongs to |
| zone | Zone number within that field |
| soil | Zone name: texture above the drains, and below them if different |
| tex_above, tex_below | USDA texture above and below the drains |
| hectares | Area of the zone inside the field |
| ka_mday, kb_mday | Ksat above and below the drains (m/day) |
| barrier_m | Depth to the impermeable layer used (m) |
| spacing_m | Drain spacing (m), Hooghoudt |
| ka_sub | Ksat of the saturated zone above the drains during subirrigation (m/day) |
| subirr_m | Subirrigation spacing (m), inverse Hooghoudt |
| hw_m | Subirrigation water level held over the drains, height above the drain (m) |
| hm_m | Lowest mid-drain water table during subirrigation, height above the drain (m) |
| supply_m | Depth below the effective root zone from which the soil can supply the irrigation coefficient by upward flow (m). Empty with entered water levels. |
| ksat_src | Rosetta 3, or Rosetta class averages if the service was unavailable |
| ksat_prof | Ksat of each SoilGrids layer, as `top-bottom:Ksat/low/high` with depths in cm and Ksat in m/day, separated by `;`. Low and high are Rosetta's log10 Ksat estimate minus and plus one standard deviation of its bootstrap; they are left out when the Rosetta service isn't available. Read by the [Drain spacing recalculator](../drain_spacing_recalc) to work out spacings and spacing ranges for other drain depths. |
| env_rec | Drain envelope (sock) recommendation for the soil at drain depth: No envelope, Knit sock optional, Knit sock, Knit sock, fine (Type H), Sand sock or Not rated. See [Drain envelope](#drain-envelope-sock). |
| env_why | The criteria that set the recommendation and the SoilGrids layer, in cm. |
| env_d90 | Estimated d90 (µm) of that layer. |
| env_aos | Largest sock opening O90 (µm), 2.5 × d90, for soils with less than 10% clay. |

## Drain envelope (sock)

`env_rec` recommends whether the drains need an envelope, and which kind, from the soil around them: the riskiest layer from 0.3 m above the drain depth to 0.15 m below it. The criteria are the published ones for the need for an envelope (FAO Irrigation and Drainage Paper 60, Chapter 6; MSU Extension bulletin E3467):

| Recommendation | When |
|---|---|
| No envelope | 30% clay or more. |
| Knit sock optional | 20–30% clay that is cohesive: sedimentation is unlikely, but possible. |
| Knit sock | Less than 20% clay (or less than 10% clay where 2.5 × d90 is 600 µm or more). A standard knit sock (ASTM D6707 Type A, largest opening 0.600 mm) is enough, because soils with some clay bridge over its openings. |
| Knit sock, fine (Type H) | Less than 10% clay, where 2.5 × d90 is 425–600 µm: a Type H knit sock (0.425 mm). |
| Sand sock | Less than 10% clay, where 2.5 × d90 is under 425 µm (fine and very fine sands, coarse silts): a finer geotextile sock with its opening O90 at or below `env_aos`. |
| Not rated | No particle size data at drain depth. |

Soils with less than 10% clay have little cohesion, so the sock itself has to hold them back. Its largest opening, O90, should be no more than 2.5 times the soil's d90 (Dierickx's criterion for thin envelopes, FAO 60 Chapter 3); `env_aos` gives that limit in µm. `env_why` lists the criteria that set the recommendation and the layer; `env_d90` is the layer's d90 (estimated from sand, silt and clay alone, as SoilGrids has no sand fractions or plasticity index; treat it as a rough guide). Confirm the soil with a particle size analysis at drain depth, and check the sock's apparent opening size (AOS) with the supplier.

## Data sources

- Stuyt, L. C. P. M., Dierickx, W. and Martínez Beltrán, J. (2005). *Materials for subsurface land drainage systems*. FAO Irrigation and Drainage Paper 60 Rev. 1, Chapters 3 and 6.
- Ghane, E. Knitted-sock or sand-slot. Michigan State University Extension bulletin E3467.
- ASTM D6707, Standard Specification for Circular-Knit Geotextile for Use in Subsurface Drainage Applications (Type A AOS 0.600 mm, Type H 0.425 mm).
- Poggio, L., de Sousa, L. M., Batjes, N. H., et al. (2021). SoilGrids 2.0: producing soil information for the globe with quantified spatial uncertainty. *SOIL* 7, 217–240. Data licensed CC BY 4.0.
- Zhang, Y. and Schaap, M. G. (2017). Weighted recalibration of the Rosetta pedotransfer model with improved estimates of hydraulic parameter distributions and summary statistics (Rosetta3). *Journal of Hydrology* 547, 39–53.
- USDA-NRCS (2001). National Engineering Handbook Part 624, Chapter 10: Water Table Control.
- Schaap, M. G. and Leij, F. J. (2000). Improved prediction of unsaturated hydraulic conductivity with the Mualem-van Genuchten model. *Soil Science Society of America Journal* 64, 843–851.
- Schaap, M. G., Leij, F. J. and van Genuchten, M. Th. (2001). Rosetta: a computer program for estimating soil hydraulic parameters with hierarchical pedotransfer functions. *Journal of Hydrology* 251, 163–176.
