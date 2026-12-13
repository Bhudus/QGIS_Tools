# Tile Flow Net

**Workbook:** `Tile_Flownet.xlsm` · Version 2 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/releases/download/tile_flownet-v1/tile_flownet.zip)

Solves 2-D steady flow to and from parallel tile drains with a free water table, and
draws the flow net – equipotentials and streamlines:

* **Drainage** (sheet **Flow net**): recharge enters through the water table and the drain
  is the only outlet, so every streamline ends at the drain. For a given water table
  midway, gives the recharge and compares it with Hooghoudt's equation.
* **Subirrigation** (sheet **Subirrigation**): the drains, held at a water level by the
  control structure, supply the ET (the irrigation coefficient), which leaves through the
  water table. Gives the drawdown midway between the drains and compares it with the
  inverse Hooghoudt equation; every streamline starts at the drain.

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

## Subirrigation

Run **SolveSubirrigation**. The first run creates the **Subirrigation** sheet after Flow
net, copying the site inputs (spacing, depths, drain radius, K and layers, grid, drawing
settings); edit them there freely afterwards. The sheet has the same layout as Flow net,
except:

| Cell | Input |
|---|---|
| C5 | Water level held at the drains by the control structure, depth below the ground (ft). It must be above the bottom of the drain |
| C17 | Irrigation coefficient: the ET rate the drains must supply (in/day) |

Results (I21:J44) include the water level above the impermeable layer and above the drain;
the drawdown midway between the drains; the water table midway as a depth below the ground
and a height above drain level; the drawdown from the inverse Hooghoudt equation
q·L² = 8·Kb·d·m + 4·Ka·m·(2·hw − m) (hw = water level above the drain, d = equivalent
depth, as in the Drain spacing recalculator) and with d = D (Dupuit); their ratio; and the
supply from the drain as a share of ET × S (1 by construction, as a check). If the drains
cannot supply the ET at that spacing – no steady water table exists and it falls to the
impermeable layer – the status says so, and the inverse Hooghoudt equation has no
solution either. The flow net marks the held water level at the drains, and the
**Water table shape (subirrigation)** chart compares the water table with the Dupuit
curve. **DrawFlowNet** redraws the flow net of whichever sheet is active. Raster files are
`Subirrigation_Head` and `Subirrigation_Psi` (the stream function is negative there:
flow away from the drain); the Flow Net QGIS plugin (1.2) draws them.

For the default inputs with a 4-inch drain radius, water held 1.5 ft above the drain and
ET 0.25 in/day, the drawdown is 0.86 ft against 0.86 ft by inverse Hooghoudt (ratio 0.996).

## Method

Half the spacing, by symmetry, on a finite-volume grid refined toward the drain. The drain
is the quarter disc of radius r0 around the drain point, held at drain level. For a trial
water table the head per unit recharge is solved exactly (banded direct solve), the
recharge is set so the water table midway is at m above the drain, and the water table is
moved toward the head found on it (on the water table, head equals elevation) until they
agree. The stream function is summed from the computed flows. For subirrigation the drain is
held at the water level, the flux out of the water table is the given ET (no scaling),
and the water table is moved the same way. Contours are traced by marching squares on
the solution grid and joined into lines.

## Code

`vba/FreeSurface.bas`: the whole model – `SolveFreeSurface`, `SolveSubirrigation`,
`DrawFlowNet`, the solver, the contouring and the charts. The sheet and workbook modules hold no code.

## Versions

* **2** – Subirrigation sheet: the drawdown for a given irrigation coefficient (ET) and
  water level at the drains, compared with inverse Hooghoudt, with its flow net.
  Streamline labels sit where each streamline meets the water table.
* **1** – First published version.
