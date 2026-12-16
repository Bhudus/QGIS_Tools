# Saturated Buffers

QGIS plugin (Processing tool) that finds where a **saturated buffer** fits along the ditch or
stream below each tile outlet, lays out its **distribution pipe**, and estimates the **flow and
nitrate** it would treat, after NRCS Conservation Practice Standard 604.

Menu: *Vector ▸ Tile Drainage ▸ Saturated buffers…*, or the Processing Toolbox (*Saturated
buffers*). Its companion, the [Saturated Buffer Design](../spreadsheets/saturated_buffer_design/)
workbook, takes the sites from here and works out the annual nitrate removed from daily drain flows.

> **A screen for planning, not a design.** Confirm the soil, the restrictive layer, the
> conductivity and the stability of the bank on site.

## Install

1. Download [`saturated_buffer.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/saturated_buffer-v0.1.0/saturated_buffer.zip).
2. In QGIS: **Plugins ▸ Manage and Install Plugins ▸ Install from ZIP**, then pick the zip. Tick
   *Show also experimental plugins* under Settings if QGIS hides it.

Requires QGIS 3.22 or newer. Uses only QGIS. SSURGO soils need an internet connection.

## Inputs

| Input | |
|---|---|
| Ditches and streams | Centerlines: digitized, or NHD flowlines moved onto the channel in the DEM (within about 15 ft). |
| DEM | Bare earth, **not** sink-filled, in a projected coordinate system, with cells of about 5 ft or smaller so the bank shows. |
| Drainage network | Optional. A Drainage Network from the Illini tools: each line with no downstream line is an outlet, with its drained area (`FLOW_LENGTH` × `DRAIN_SPACE`). |
| Tile outlets | Optional points, with a field for the drained area in acres. Give a network, points, or both. |
| Drainage coefficient | 3/8 in/day by default. With the drained area it sets the drainage system capacity. |
| Land that can be used | Optional polygons the pipe must stay inside. |
| Soil | SSURGO (the dominant component of each map unit), or one typed conductivity, depth to the restrictive layer and organic matter. |
| Buffer width | From the pipe to the top of the bank. 0 uses the width that removes the most nitrate, from 30 ft up to the widest allowed. |
| Pipe and water table | Longest pipe (1,000 ft), depth of the pipe (2.5 ft), water table below the ground at the pipe (1 ft). |
| Nitrate | Concentration in the tile water (12 mg/L); under Advanced, the removal coefficient (0.1 per day) and effective porosity (0.1). |

## What it does

**Bank stations.** Every 25 ft along the channel, on the outlet's side, the DEM is sampled square
to the channel. The channel's water level is the lowest ground near the line; the top of the bank
is where the ground stops rising steeply. Each station is then rated:

| | |
|---|---|
| Not suitable | bank higher than 8 ft; less than 1.2% organic matter in the top 2.5 ft; no head toward the channel; outside the land for the buffer; nearer to another reach of the channel; used by another outlet's buffer; no soil or DEM data |
| Check | a sand or gravel layer (Ksat of 100 µm/s or more); no restrictive layer in SSURGO, so the typed depth is used; water would surface in the buffer |

**Pipe.** From the station nearest the outlet (within 100 ft), the pipe grows along the usable bank,
toward the side that takes more water, until it takes the target share of the drainage system
capacity or reaches the longest length. Larger systems choose their bank first. Where the ground
along the pipe changes by more than 1 ft a new water level starts, which needs another control
structure. Each level is set from the lowest ground along it.

**Flow and nitrate** (McEachran et al., 2020), with heads *h1* at the pipe and *h2* at the channel
above the restrictive layer, conductivity *K*, width *W*, porosity *n* and removal coefficient *λ*:

* flow per foot of pipe: *q = K (h1² − h2²) / 2W*
* residence time: *T = (4/3) n W² (h1³ − h2³) / [K (h1² − h2²)²]*
* nitrate removed: *1 − exp(−λT)*
* best width while the buffer is full: *0.97 √{K (h1² − h2²)² / [n λ (h1³ − h2³)]}*

*K* is the thickness-weighted mean between the managed water table and the restrictive layer.

**Pipe size.** The smallest single-wall size with no more than 0.1 ft of friction, the flow leaving
evenly along the pipe.

**Tile backed up** (with a network). The length of tile below the water level held at the structure,
and the part of it with less than 3 ft from that level to the ground.

**Rating.** *Good*: takes at least 5% of the drainage system capacity with nothing to check.
*Possible*: takes less, or has something to check. Code 604 asks for 5%, or as much as practical for
the length of buffer available, so a *Possible* site can still meet it.

## Outputs

* **Buffer sites** (points): the rating, rank by nitrate removed, pipe length, width, capacity and
  the rest, with the reasons in `flags`.
* **Distribution pipes** (lines): one for each water level, with the invert in Z and the ground in M
  in the DEM's units, and the water level to hold (`board_ft`).
* **Buffer areas** (polygons) and **Bank stations** (points, with the reason for each rating).
* **Report** (HTML) and **Sites for the design workbook** (CSV).

Attributes are in feet, inches, acres and pounds.

## Limits

* The removal coefficient is the least certain input. McEachran et al. (2020) report about 0.026 to
  4.7 per day at six Iowa buffers. Compare low and high values in the workbook.
* Flow is taken as steady and one-dimensional over a level restrictive layer.
* The distance water travels is taken as the width from the pipe to the top of the bank.
* LiDAR shows the water surface on the day it was flown, which may not be the usual level.
* `n_lb_day` is the removal while the buffer is full, for ranking. Use the workbook for a year.

## Testing

`test/test_core.py` checks the equations against numerical integration and a straight ditch.
`test/run_synthetic.py` runs the tool in QGIS on a made-up winding ditch and tile network, in metres
and in feet, with made-up SSURGO replies.

## References

* McEachran, A.R., L.C. Dickey, C.R. Rehmann, et al. 2020. Improving the effectiveness of saturated
  riparian buffers for removing nitrate from subsurface drainage. *J. Environ. Qual.* 49.
* USDA-NRCS. 2020. Conservation Practice Standard, Saturated Buffer, Code 604.

## Author

Richard Cooke.
