# Wetland Screen (QGIS plugin)

Screens fields for wetland, stream and floodplain issues before drainage design,
from public maps. Each field is rated **High**, **Moderate** or **Low**, with the
reasons and next steps, in a set of styled layers and a printable report. This
covers the *Drainage needed?* step of the drainage design process.

Version 0.2.0 adds **lateral effect setbacks** around the wetlands to keep, from
the soil, and a **planned tile check** that marks each run of your planned tile
as *In wetland*, *Within setback* or *Clear*.

> **This is a screen, not a wetland determination.** The maps it uses can be out
> of date, coarse or wrong for a given field. Only NRCS determines wetlands for
> USDA programs, and the U.S. Army Corps of Engineers for the Clean Water Act.
> USDA program participants update form AD-1026 at the FSA office before new or
> improved drainage, whatever this screen shows. NRCS then issues a certified
> wetland determination (NRCS-CPA-026-WC) where there is none.

Requires QGIS 3.34 LTR or newer and an internet connection. Works in the lower
48 states. Uses only QGIS.

## Install

1. Download [`wetland_screen.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/wetland_screen-v0.2.0/wetland_screen.zip).
2. In QGIS: **Plugins ▸ Manage and Install Plugins ▸ Install from ZIP**, then pick
   the zip. (Enable *Show also experimental plugins* under Settings if QGIS hides it.)
3. Run it from the toolbar button, **Vector → Tile Drainage**, **Raster → Tile
   Drainage**, **Plugins ▸ Wetland Screen**, or the Processing Toolbox. From Python:

```python
processing.run("wetlandscreen:wetlandscreen", {
    "FIELD": "fields.gpkg", "NAME_FIELD": "name", "SEARCH": 300,
    "SUMMARY": "TEMPORARY_OUTPUT", "WETLANDS": "TEMPORARY_OUTPUT",
    "SOILS": "TEMPORARY_OUTPUT", "STREAMS": "TEMPORARY_OUTPUT",
    "FLOOD": "TEMPORARY_OUTPUT", "LATERAL": True, "DRAIN_DEPTH": 3.5,
    "TILE": "planned_tile.gpkg", "SETBACKS": "TEMPORARY_OUTPUT",
    "TILE_CHECK": "TEMPORARY_OUTPUT", "REPORT": "C:/drainage/screen.html"})
```

## What it checks

| Source | Service | Used for |
|---|---|---|
| National Wetlands Inventory (USFWS) | Wetlands Mapper REST service, layer 0 | Wetland and deepwater polygons in and near the field. Each NWI code (e.g. `PEM1Cf`) is decoded, and farmed (`f`) and deepwater habitats are marked. |
| SSURGO hydric soils (USDA-NRCS) | Soil Data Access | Map units in the field, with the percentage of their components that are hydric (`muaggatt.hydclprs`) and the NRCS hydric class: all hydric (100%), predominantly hydric (66–99%), partially hydric (33–65%), predominantly nonhydric (1–32%), not hydric. |
| National Hydrography Dataset (USGS) | NHD MapServer, *Flowline – Large Scale* | Streams, ditches and conduits in and near the field, with their length in the field and distance from it. |
| FEMA National Flood Hazard Layer | NFHL MapServer, *Flood Hazard Zones* | 1% annual chance floodplain (special flood hazard area) and regulatory floodway in the field. |
| Your determinations (optional) | Any polygon layer | Wetland on your NRCS certified wetland determination maps. By default the labels W, FW, FWP, CW and MW count as wetland, and every polygon counts if no label attribute is given. |

Each source can be switched off. If a service doesn't answer, the screen
carries on without it, and the field is marked as not fully checked.

## Rating

The default thresholds can be changed under the advanced settings.

| Rating | When |
|---|---|
| **High** | 0.1 ac or more of NWI wetland or water in the field, or wetland on your determination layer. |
| **Moderate** | At least one of: 5% or more of the field in all or predominantly hydric soil; an NWI wetland within the search distance (300 ft); a mapped stream or ditch in or near the field; floodplain or floodway in the field. |
| **Low** | None of these. *Low (partial)* when some sources couldn't be checked, *Not checked* when none could. |

Next steps are added to match what was found:
- **Wetland or hydric soil**: ask NRCS early for the certified wetland determination. Prior converted cropland is generally exempt.
- **Stream or ditch**: outlet, crossing or channel work may need a Corps Section 404 permit and state or drainage district approval.
- **Floodplain or floodway**: a floodplain permit may be needed.

## Lateral effect setbacks and planned tile

A drain lowers the water table for some distance on each side, its *lateral
effect*. Under the wetland conservation provisions, a drain closer to a wetland
than its lateral effect can drain the wetland. With **Lateral effect setbacks**
on (the default), the tool draws a setback around each wetland to keep, soil by
soil, following NRCS practice:

- **Wetlands to keep**: wetlands on your determination layer if you give one,
  otherwise NWI wetlands (deepwater habitats left out). This can be changed to
  both, determination only or NWI only.
- **Lateral effect** for each SSURGO component of 10% or more of the map unit, by
  the van Schilfgaarde equation as modified by NRCS in the *Engineering Field
  Handbook* (NEH Part 650), Chapter 19: the distance within which a drain at the
  given depth (default 3.5 ft) lowers the water table from the surface to 12 in
  in 14 days. Hydraulic conductivity and drainable porosity come from Rosetta 1
  (Schaap et al., 2001), from each horizon's sand, silt, clay and bulk density;
  drainable porosity is the water released between saturation and the drawdown
  head. The impermeable layer is at 10 ft or the shallowest SSURGO restrictive
  layer. Organic soils use the NRCS organic soil table. The map unit's setback is
  the highest of its components, capped at 500 ft.
- **State NRCS setback table** (optional): a table of soil names or map unit
  symbols and setbacks, for example your state's lateral effect table from the
  Field Office Technical Guide. Where it lists the soil, it is used instead.
- **Planned tile** (optional): a line layer of planned laterals and mains. Each
  piece in a field is marked **In wetland**, **Within setback** (with the soil
  and setback) or **Clear**. Tile in a wetland or setback rates the field High,
  with the next step to move it, end it, or run it through in non-perforated
  pipe, and confirm with NRCS before installation.

The drawdown, time, surface storage, impermeable layer, drain radius and
maximum setback can be changed under the advanced settings.

> **The setbacks are estimates for planning.** NRCS sets the lateral effect
> that applies to a certified wetland determination, and many states publish
> their own setback tables, which take precedence.

## Outputs

| Output | Contents |
|---|---|
| Screen by field | The field polygons, styled by rating. Fields: area, screen, reasons, next steps, NWI area in the field, farmed NWI area, NWI wetlands nearby, hydric area and share, stream length in the field, nearest stream, floodplain and floodway area, determination wetland area, setback area, planned tile in wetlands and in setbacks, sources checked. |
| NWI wetlands | NWI polygons within the search area, with code, description, type, farmed, deepwater, area in the field and distance. |
| Hydric soils | Map units clipped to each field, with symbol, name, hydric % and class, drainage class and area. Styled by hydric class. |
| Streams and ditches | NHD flowlines within the search area, with name, type, length in the field and distance. |
| Flood zones | FEMA zones clipped to each field, with zone, subtype and area. |
| Lateral effect setbacks | Setback zones around the wetlands to keep, by soil map unit in each field, with the governing component, setback, K, drainable porosity, impermeable layer depth and method. |
| Planned tile check | Your planned tile cut by field, wetland and setback, styled red (in wetland), orange (within setback) and green (clear), with length, soil and setback. |
| Screening report | Printable HTML: a summary table, then each field's rating, reasons, next steps and the features found, with sources. |

The overlay layers are in CONUS Albers (EPSG:5070), the equal-area projection
used for the areas. The summary layer keeps the field layer's coordinate system.

## Notes

- **NWI** was mapped mostly from aerial photos, often decades ago. It misses some farmed wetlands and shows some that are already drained. **Hydric soils** show where wetlands formed, not where they are now: much of the drained Corn Belt is hydric prior converted cropland. That is why hydric soils alone rate *Moderate*.
- The NHD large-scale layer may miss small private ditches. The FEMA layer covers only mapped communities.
- Settings are kept while the project stays open, layers included. A new or different project goes back to the defaults, as does **Plugins ▸ Wetland Screen ▸ Reset saved settings to defaults**.

## Sources for the lateral effect

- USDA-NRCS. 2015. *National Engineering Handbook* Part 650, Chapter 19, Hydrology Tools for Wetland Identification and Analysis (lateral effect, modified van Schilfgaarde equation).
- USDA-NRCS. 2025. Title 210, PPR650.1909, Drainage Equations for Lateral Effect Determination.
- Schaap, M.G., F.J. Leij and M.Th. van Genuchten. 2001. Rosetta: a computer program for estimating soil hydraulic parameters with hierarchical pedotransfer functions. *J. Hydrology* 251: 163–176.
- Minnesota Board of Water and Soil Resources. 2013. Organic soil lateral effect setbacks (Appendix 3).
- SSURGO, through USDA-NRCS Soil Data Access.

## Testing

`test/test_lateral.py` checks the lateral effect against the worked example in
NEH 650 Chapter 19 (Le 106 ft), the equivalent depth, drainable porosity,
weighted conductivity, the organic soil table and the map unit rules.
