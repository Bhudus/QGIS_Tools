# Tile Flow Net – Transient

**Workbook:** `Tile_Flownet_Transient.xlsm` · Version 1 ·
[download zip](https://github.com/Bhudus/QGIS_Tools/releases/download/tile_flownet_transient-v1/tile_flownet_transient.zip)

Follows the water table between parallel tile drains day by day from daily rain and ET,
with the drains free or held at a water level (controlled drainage / subirrigation), and
draws the flow net for any day you pick with a slider. It is the transient companion of
[Tile Flow Net](../tile_flownet/) and uses the same VBA module and 2-D finite-volume
grid (refined toward the drain, with the drain as a disc of the tile's radius).

![Example period](preview.png)

## Use

1. On **Daily weather**, one row per day from row 2: A date (optional), B rain (in),
   C ET (in/day; blank = 0), D the water level held at the drains (ft below ground;
   **blank = free drainage**). The example data are synthetic – replace them with your own.
2. On **Transient**, enter (column C):

| Cell | Input |
|---|---|
| C2 | Drain spacing L (ft) |
| C3 | Drain depth below the ground surface (ft) |
| C4 | Depth to the impermeable layer below the ground surface (ft) |
| C5 | Starting water table midway, depth below ground (ft); the start is the Dupuit ellipse from drain level at the drain |
| C6 | Drain radius (in) – a 4-inch tile is 2 in |
| C7 | Hydraulic conductivity K (in/hr), or TRUE in C13 and K by layer in B19:C (depth to layer bottom, K) |
| C8 | Nx: columns across the half spacing (refined toward the drain); 21 is usually enough |
| C9 | Vertical grid step dz (ft); keep it at most a third of the drain radius |
| C10 | Drainable porosity Sy (fraction) |
| C11 | Largest water-table move in one time step (ft); days are split into shorter steps to stay below it |
| C12 | ET is taken in full while the water table is within this depth of the ground (ft) … |
| C14 | … and falls linearly to zero at this depth (ft) (extinction depth) |
| C16 | Vertical exaggeration of the flow net |
| J3, J4, J5 | Flow net: number of head drops, number of flow channels, show the full spacing |

3. Run the macro **SolveTransient**. Progress shows in the status bar.
4. Move the **day slider** under J7 (or type a day in J7 and run **ShowDay**) to see that
   day's flow net, its water table against the starting one, and a marker on the
   rain/drain-flow and water-table charts.

## Results

* **Transient** I20:K35 – for the period: rain, ET taken from the water table, drain
  outflow, water supplied by the drains, runoff, change in storage, water-balance error,
  SEW30 midway (cm-days of water table within 30 cm of the ground), days within 30 cm,
  the shallowest water table and its day.
* **Daily results** – each day's rain, ET, drain flow (negative = supplied by the drains),
  runoff, water table midway, drain level and time steps.
* **Profiles** – the water table at every column at the end of each day.

## How it works

Each time step, the head is solved on the saturated grid with a storage term at the
water table (drainable porosity × water-table change, implicit, so stable for any step)
and the net recharge (rain − ET) entering there; the drain nodes are held at drain level
(free) or at the held water level. The new water table is the head at the top node.

* All rain reaches the water table the same day; water that would raise it above the
  ground runs off. The unsaturated zone is not modelled.
* ET is taken from the water table, in full when it is shallow and tapering to zero at
  the extinction depth.
* A free drain only takes water in. A held level can drain or supply, including when the
  water table has fallen below the drain (the drain keeps the soil around it saturated
  up to the held level).
* With constant recharge the water table settles to the steady solution of Tile Flow Net,
  and the water balance closes to about 1e-11 in.

## Files

* `Tile_Flownet_Transient.xlsm` – the workbook (macros: SolveTransient, ShowDay, DrawFlowNet)
* `vba/FreeSurface.bas` – the VBA module, for reading. The same module also runs the
  steady drainage and subirrigation macros of Tile Flow Net.

Author: Richard Cooke (raccooke@gmail.com)
