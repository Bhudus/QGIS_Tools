# Tile Flow Net

**Workbook:** `Tile_Flownet.xlsm` · Version 1 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/raw/main/spreadsheets/tile_flownet/tile_flownet.zip)

Solves 2-D steady flow to parallel tile drains with a free water table, compares the
recharge with Hooghoudt's equation, and draws the flow net – equipotentials and
streamlines – on the **Flow net** sheet. Recharge enters through the water table and the
drain is the only outlet, so every streamline ends at the drain.

## Use

On **Flow net**, enter (column C):

| Cell | Input |
|---|---|
| C2 | Drain spacing L (ft) |
| C3 | Drain depth below the ground surface (ft) |
| C4 | Depth to the impermeable layer below the ground surface (ft). The drain is C4 − C3 above the impermeable layer (D in Hooghoudt's equation) |
| C5 | Water-table height midway between the drains, above drain level, m (ft) – at most C3 |
| C6 | Drain radius (in) – a 4-inch tile is 2 in |
| C7 | Hydraulic conductivity K (in/hr) |
| C8 | Nx: columns across the half spacing; the grid is refined toward the drain |
| C9 | Vertical grid step dz (ft), e.g. 0.05; keep it at most a third of the drain radius |
| C10–C12 | Tolerance on the water table (ft), maximum iterations, relaxation |
| C13, B19:C… | TRUE to use K by layer: depth to the bottom of each layer below the ground (ft) and its K (in/hr), from the top down |
| C14, C15 | Write raster files of head and stream function (and their folder) |
| C16 | Vertical exaggeration of the flow net (default 10) |
| J3, J4, J5 | Number of equal head drops, number of equal flow channels, full spacing (TRUE) or half |

Then run the macros:

* **SolveFreeSurface** – solves, writes the results (I21:J44), the water-table profile
  (E:G, charted as *Water table shape*: numerical against the Dupuit ellipse) and the
  flow net. A run takes from a few seconds to a few tens of seconds.
* **DrawFlowNet** – redraws only the flow net from the last solution, after changing the
  exaggeration or the number of lines.

The flow net chart shows the streamlines (labelled with the stream function, ft²/day, on
the left half), the equipotentials (labelled with head, ft, on the right half), the water
table, the drains, the impermeable layer, the ground surface and any layer boundaries.
The exaggeration is applied through the chart's proportions, so the axes stay in real
feet; D16 shows the exaggeration actually drawn.

Results include the numerical recharge q, Hooghoudt's q (general equivalent-depth formula)
and the Dupuit q, their ratio, the drain inflow as a share of the recharge (1 by
construction, as a check), the residual of the head equations and the convergence of the
water table. The macro also writes a **Grids** sheet (head, stream function and K at every
node) and a **Flow net data** sheet (the plotted lines).

The raster files `FreeSurface_Head.asc` / `.grd` and `FreeSurface_Psi.asc` / `.grd` open in
any GIS; the [Flow Net](../../flownet/) QGIS plugin draws a flow net from them.

## Method

Half the spacing, by symmetry, on a finite-volume grid refined toward the drain. The drain
is the quarter disc of radius r0 around the drain point, held at drain level. For a trial
water table the head per unit recharge is solved exactly (banded direct solve), the
recharge is set so the water table midway is at m above the drain, and the water table is
moved toward the head found on it (on the water table, head equals elevation) until they
agree. The stream function is summed from the computed flows. Contours are traced by
marching squares on the solution grid and joined into lines.

## Code

`vba/FreeSurface.bas`: the whole model – `SolveFreeSurface`, `DrawFlowNet`, the solver,
the contouring and the chart. The sheet and workbook modules hold no code.

## Versions

* **1** – First published version.
