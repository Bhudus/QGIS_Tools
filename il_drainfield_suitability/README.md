# Illinois Drainfield Suitability (QGIS plugin)

This plugin adds a Processing tool that screens for areas where a septic
**seepage bed** could meet the Illinois Private Sewage Disposal Code
(77 Ill. Adm. Code 905). You can open it from any of these:

- **Vector → Tile Drainage → Illinois Drainfield Suitability…**, the menu
  shared by the drainage tools in this repository
- **Vector → Illinois Drainfield Suitability → Illinois Drainfield Suitability…**
- **Processing Toolbox → Illinois drainfield suitability → Illinois
  drainfield suitability (77 IAC 905)**

It is a screening tool only. Before a site can be permitted it still needs a
soil investigation by a qualified person (905.55), and the local health
department's permit decides the actual site. Many county ordinances add
larger setbacks, reserve areas or other rules, so check yours.

## Install

1. Download [`il_drainfield_suitability.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/il_drainfield_suitability-v0.4.0/il_drainfield_suitability.zip).
2. In QGIS, open **Plugins → Manage and Install Plugins → Install from ZIP**.
3. Choose `il_drainfield_suitability.zip` and click **Install Plugin**.
4. QGIS may warn that installing plugins from ZIP can be unsafe. Accept the warning to continue.
5. If the tool doesn't show up in the Processing Toolbox, restart QGIS.

The plugin works with QGIS 3.16 and later, including QGIS 4 (Qt6).

## What it checks

| Check | Rule used | Code reference |
|---|---|---|
| Soil suitability | Design Groups I and XIII, a loading rate of 0, or a perc time under 18 or over 360 min are rejected | Illus. M Exh. A; Illus. H Exh. A |
| Field size per bedroom | Group II 200 sq ft … Group XII 1,000 sq ft. Perc basis: 200–385 sq ft. Loading-rate basis: 200 gpd ÷ rate | Illus. M, Illus. H, Illus. A |
| Seepage bed size | 1.5 × the field area × number of bedrooms. Commercial: gpd ÷ rate × 1.5. Optional county reserve % is added on top | 905.60(e) |
| Vertical separation | (limiting-layer depth − bed-bottom depth) must be ≥ 3 ft for Groups I–VI or rates > 0.62 gal/sq ft/day, and ≥ 2 ft otherwise | 905.60(a)(7) |
| Setbacks (defaults, ft) | Well / cistern / suction line 75 · pressure water line 25 · lake, stream, in-ground pool 25 · dwelling 10 · property line 5 · artificial drain 10 | Illus. D, "Subsurface Seepage System" row |
| Texture flag | Sand and gravel textures are flagged, because the Illus. D setbacks cover clay, silt and loam only | Illus. D note 1 |
| Slope (optional) | User-set limit. The state code sets no slope limit for beds; 10% applies only to fill placement | 905.60(a)(9) |

## Inputs

- **Soils layer (required).** A polygon layer in a **projected** CRS, such as
  NAD83 / Illinois East (ftUS) or West, or UTM 16N. The
  [SSURGO septic soil map](../ssurgo_septic_soil) plugin makes this layer
  from SSURGO. Its `design_grp`, `limit_in` and `texture` fields are picked
  by default, so you only need to save it in a projected CRS. Otherwise, the
  attribute table needs a field holding one of these:
  - the Illinois Design Group, as `VII`, `7` or `Group VII` (`NR` is rejected)
  - a loading rate in gal/sq ft/day, from the Illustration M Exhibit B key
  - a perc time: minutes for the last 6 inches to fall. Since 2014 this is
    informational only, and the output flags it.
- **Depth to limiting layer (strongly recommended).** The shallowest of the
  seasonal high water table, bedrock, fragipan or dense till, in inches, feet
  or cm. If you leave it out, vertical separation is not checked and the log
  warns you.
  - From SSURGO you can use the minimum of `wtdepannmin` (cm) and
    `brockdepmin` (cm), and of the restriction depth if you have it. Build
    the field with the Field Calculator, for example
    `min("wtdepannmin", "brockdepmin")`.
- **Planned bed-bottom depth.** Default 24 in below grade.
- **Texture field (optional).** Used for the sand/gravel flag.
- **Bedrooms**, or a **commercial design flow** in gal/day.
- **Optional layers:** study area, parcels, wells, water lines, surface water
  and pools, dwellings, artificial drains, and an "other exclusions" layer
  (floodplain, easements, driveways). Each layer has its own setback distance.
- **DEM plus maximum slope %** (optional).

## County rules

By default, the tool finds which county the site is in and applies that
county's rules on top of the state code:

1. It sends the center of the study area (or of the soils layer) to the US
   Census geocoder, with the FCC area service as a fallback. This step needs
   an internet connection.
2. It looks the county up in `counties.csv`, which ships with the plugin.
3. For each setback and for the reserve area, it uses the larger of the value
   you entered and the county's value. If the county sets a minimum seepage
   area, a minimum loading rate, or more separation between the bed bottom and
   the limiting layer than the state's 2 or 3 ft, those are applied too.
4. The log names the county and the ordinance source, says which values were
   raised, and shows the county's notes. The notes cover rules the tool
   can't map, such as public sewer availability, flood zones, or wells for
   multi-family buildings.

Under **County rules** you can also apply a county you name, or turn county
rules off. If the lookup fails, the tool uses the name in **County name**.

The table has a row for all 102 Illinois counties, and every row has been
checked. **Read** means the county ordinance was read and entered; **state
code** means the county applies the state code with no siting rules of its
own; **not found** means no readable county ordinance was found online. A
"not found" row names the local health department and uses state minimums.

| County | Status | What the table adds to the state code |
|---|---|---|
| Champaign | Read | Nothing that changes the map. Notes: no permit if a public sewer is within 300 ft; flood-zone limits; 200 ft from a well for multi-family dwellings; plat rules for lots under 5 acres |
| McLean | Read | Minimum seepage area of 300 sq ft. Notes: aerobic units get no ⅔ size reduction; 15 ft from geothermal loops |
| Piatt | Read | Minimum loading rate of 0.45, because the DeWitt-Piatt application's sizing table stops there. Note: 1-acre minimum residential lot (zoning) |
| Ford | Read | Nothing. Note: the county guide recommends a field 25% larger than required |
| Douglas | State code | No county ordinance found online |
| Edgar | Not found | No ordinance text found online, so state minimums are used |
| Fulton | Read | Nothing that changes the map. Notes: a permit may be refused if a sewer is within 200 ft; curtain drains must follow the 2014 Illinois Soil Classifiers Association guidance; limits on aerobic units |
| Peoria | Read | Minimum seepage area of 200 sq ft. Notes: sewer within 300 ft or 1,000 ft; each lot in a new subdivision needs a full replacement area |
| Knox | Read | Minimum seepage area of 200 sq ft, and a 100% reserve because every lot with a seepage field needs a replacement area. Both come from the ordinance that takes effect January 1, 2027 |
| Tazewell | Read | Nothing that changes the map. Notes: 10–25 ft from buried sprinkler systems; aerobic unit inspections |
| McDonough | State code | No county ordinance text found online |
| Mason | State code | No county ordinance text found online. Note: the system area must be protected during construction |
| Schuyler | Not found | No ordinance text found online, so state minimums are used |
| Warren | Not found | The county health ordinance's sewage text isn't online, so state minimums are used |
| McHenry | Read | Seepage beds only in moderately rapid or faster soils (minimum loading rate 0.84); 50 ft from surface water, 20 ft from dwellings and from field or curtain drains. Notes: no systems on slopes over 25% or in the 100-year floodplain; half an acre of non-critical soils on newer small parcels; 25 ft from in-ground pools and easements |
| Lake | Read | 100% reserve area. Notes: 20 ft from a building with a footing drain; slope 25% or less; not below the base flood elevation; 25 ft from wetlands and pools |
| Will | Read | Minimum seepage area of 900 sq ft. Notes: 25 ft from in-ground pools, ponds and irrigation; 2.5-acre lots for subdivisions near a sewer; the county's own setback table isn't online |
| Cook | State code | The county health department applies the state code. Note: Barrington Hills, Inverness, Palos Park and South Barrington have their own ordinances |
| Kane | Not found | The county ordinance's siting sections couldn't be opened online, so state minimums are used |
| DuPage | Not found | The county ordinance's design section couldn't be opened online, so state minimums are used |
| Coles | Read | Nothing that changes the map. Notes: sewer within 300 ft or 1,000 ft; curtain drains may correct a high water table |
| Ogle | Read | Nothing that changes the map. Notes: new subdivision lots need 9,000–18,000 sq ft of good soils reserved for a primary and a replacement system; 1,200-gal tank minimum |
| Adams | Read | Nothing that changes the map. Notes: 20,000 sq ft minimum for newly platted lots; sewer within 200 ft or 1,000 ft |
| Macoupin | Read | 100% reserve, because every lot needs room for a second system. Notes: 1-acre lots with a private well; sewer within 300 ft or 1,000 ft |
| Kendall | Read | Nothing that changes the map. Notes: no systems on farmed land; interceptor drain spacing; full replacement area for non-residential sites |
| DeKalb | Read | Nothing that changes the map. Notes: sewer within 300 ft or 1,000 ft; the old 25 ft distance from farm tile was dropped in the 2026 code |
| Grundy | State code | The county health department applies the state code. Notes: no seepage fields in ponded or flooded areas; fill rules |
| Woodford | Not found | Most of the county ordinance is an unreadable scan, so state minimums are used. Note: lot sizes of 30,000 sq ft to 1 acre by soil, for lots platted after May 1, 2007 |
| Kankakee | Not found | No county ordinance text found online, so state minimums are used |
| Stark | Read | Minimum seepage area of 200 sq ft, and a 100% reserve because each lot designates room for the original and an equal replacement. Notes: 1-acre lots with a private well; sewer within 200 ft must be used |
| De Witt | Read | Minimum loading rate of 0.45, from the DeWitt-Piatt sizing table (same as Piatt) |
| Macon | Read | Nothing that changes the map. Notes: 75 ft from closed-loop and vertical geothermal wells; sewer within 300 ft or 1,000 ft |
| Madison | Read | 100% reserve, because ground must be set aside for a second field. Notes: sewer within 200 ft; in new subdivisions, 100 ft from wells and water, slopes under 12%, 40,000 sq ft lots |
| St. Clair | Read | Nothing that changes the map. Note: 1 acre of usable space for new subdivision lots |
| Monroe | Read | Minimum seepage area of 200 sq ft and a 100% reserve. Notes: karst rules, including 75 ft from sinkholes, which the tool can't map |
| Jersey | Read | Nothing that changes the map. Note: 1-acre minimum lot |
| Marshall | Not found | The county ordinance's text couldn't be read online, so state minimums are used |
| Livingston | Not found | No county ordinance text found online, so state minimums are used |
| Logan | Not found | No county ordinance text found online, so state minimums are used |
| Stephenson | Read | Minimum seepage area of 200 sq ft, and 48 in between the bed bottom and the limiting layer instead of 24 or 36 in. Note: 2-acre lots |
| Henry | Read | Minimum seepage area of 200 sq ft and a 100% reserve (same ordinance as Stark). Notes: 1-acre lots with a private well; sewer within 200 ft must be used |
| Lee | Read | Nothing that changes the map. Note: 3 borings per site |
| LaSalle | State code | The county health department applies the state code. Note: 1-acre lots on septic and well (35 acres in A-1) |
| Winnebago | Not found | The county's Private Sewage Disposal Code isn't online, so state minimums are used |
| Boone | Not found | The county's Private Sewage Disposal Code isn't online, so state minimums are used |
| Bureau | Not found | The ordinance is listed but not linked online, so state minimums are used |
| Putnam | Not found | The ordinance is listed but not linked online, so state minimums are used |
| Jo Daviess | Read | 100% reserve, because each lot needs room for a second system. Note: borings at least 5 ft deep, sized from the county's soil groupings |
| Morgan | State code | The county health department applies the state code |
| Carroll | Not found | County codes are cited but not online, so state minimums are used |
| Whiteside | Not found | Only application forms are online, so state minimums are used |
| Rock Island | Not found | The 2016 ordinance is posted as an unreadable scan, so state minimums are used |
| Mercer | Not found | No county ordinance text found online, so state minimums are used |
| Sangamon | Not found | The county ordinance isn't online, so state minimums are used. Note: no septic in Lake Springfield watershed zones A–D |
| Menard | Not found | Served by Sangamon County's health department; neither ordinance is online, so state minimums are used |
| Christian | Not found | The 2024 ordinance couldn't be opened online, so state minimums are used |
| Perry | Read | Minimum seepage area of 300 sq ft. Notes: 1-acre lots; soil investigation only, no perc tests; sewer within 300 ft or 1,000 ft |
| Cass | Read | Minimum seepage area of 200 sq ft. Note: sewer within 1,000 ft for commercial, subdivision or multi-family use |
| Franklin | Read | 100% reserve, because each lot needs room for a second system. Note: 1-acre lots |
| Clark, Crawford, Wayne, Moultrie, Greene, Brown, Randolph | State code | Each county health department applies the state code |
| Vermilion, Effingham, Clay, Montgomery, Calhoun, Clinton, Iroquois | Not found | Each has a county ordinance that is cited but not readable online, so state minimums are used |
| Jackson, Williamson | Not found | County ordinances exist but only fee amendments or an appendix title were found, so state minimums are used. Note: neighboring Franklin requires 1-acre lots and a second system area |
| Alexander, Hardin, Johnson, Massac, Pope, Pulaski, Union | Not found | Southern Seven Health Department counties; their ordinances aren't readable online, so state minimums are used. Note: karst areas; no discharge into sinkholes or caves |
| Gallatin, Saline, White | Not found | Egyptian Health Department counties; their ordinances are posted as unreadable scans, so state minimums are used |
| Fayette, Marion, Hancock, Henderson, Pike, Cumberland, Lawrence, Bond, Edwards, Hamilton, Jasper, Jefferson, Richland, Scott, Shelby, Wabash, Washington | Not found | No county ordinance text found online, so state minimums are used |

For a "not found" county, the log names its health department and says state
minimums were used. If you get a copy of one of those ordinances, its values can be added. To add a county, add a row to `counties.csv`. Setbacks are in feet,
`reserve_pct` is a percentage, `min_field_sqft` is in sq ft,
`min_load_rate` is in gal/sq ft/day and `min_sep_in` is the separation
below the bed bottom in inches (0 means the state's 24 or 36 in). Then reinstall the plugin, or copy the
file into the installed plugin folder.

## Outputs

- **Candidate seepage bed areas.** One polygon per contiguous piece, split
  by parcel. Fields:
  - `sqft_br`, `load_rate`
  - `req_sep_in`, `limit_in`, `avail_sep` (inches)
  - `req_sqft`: the bed bottom area needed
  - `area_sqft`: the polygon's area
  - `big_enough`: 1 or 0
  - `flags`
- **Rejected soil units.** Each one lists the reason it was rejected.
- **Setback exclusion zones.** The merged buffers.

"Drop areas narrower than" (default 10 ft) removes slivers that a bed
couldn't fit into. `big_enough` compares total area only, so look at the
polygon's shape before relying on it.

## Limitations

- The rating is done per soil map unit. A bed is never sized across two
  different soils.
- SSURGO map units are mapped at 1:12,000–1:24,000 scale, which is too coarse
  for siting a bed. Use the result to choose where to dig soil pits, not to
  replace them.
- The tables are transcribed from 77 IAC 905 Appendix A as amended at 37 Ill.
  Reg. 14994 (eff. Aug 28, 2013). If the code is amended, edit `rules.py`
  (all tables are at the top of that file).
