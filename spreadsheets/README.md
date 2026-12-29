# Drainage spreadsheets

Excel workbooks (with macros) for subsurface drainage design, by Richard Cooke. Each
folder has the workbook, a zip of it for downloading, a README and the workbook's VBA
code as text (`vba/`) so you can read the macros before running them.

| Workbook | What it does |
|---|---|
| [Bioreactor Sizing](bioreactor_sizing/) | Sizes a denitrifying woodchip bioreactor for a tile system and estimates its nitrate load reduction from DRAINMOD daily drain flows (run with Daymet weather and SSURGO soils, or an existing .plt file), following Cooke and Bell (2014) and NRCS Code 605: design flows, seasonal stoplog schedule and optimization, size optimization, woodchip properties from Johnson et al. (2022), Code 605 checks, year-to-year performance, cost and a design report that exports to Word |
| [County Simulations](county_simulations/) | Runs DRAINMOD for a county and soil over a range of drain depths and spacings, with weather from Daymet (observed) or NASA NEX-GDDP-CMIP6 (projected climate) or your own files, and charts corn and soybean yield and the water balance against spacing, with or without DWM or subirrigation, and ranks the designs by after-tax net present value |
| [DRAINMOD Calibration](drainmod_calibration/) | Calibrates a DRAINMOD project to measured drain flow and water table depth by maximizing the KGE (DDS search, runs side by side), after a sensitivity analysis that ranks the parameters |
| [DRAINMOD Drainage Design](drainmod_drainage_design/) | Runs a DRAINMOD project for every combination of drain depth, drain spacing and weather set (current and future), and charts relative yield against spacing; for a chosen depth and spacing, gives the probability of exceedance of daily drain flow and monthly design flows under both weather sets; drains can also run with controlled drainage or subirrigation, compared with free drainage |
| [DRAINMOD Path Fixer](drainmod_path_fixer/) | Rewrites the paths in a moved or copied DRAINMOD project (.prj, .gen and input files) so DRAINMOD finds its files, with a check first, .bak copies and undo |
| [Economic Analysis](economic_analysis/) | After-tax economics of a drainage system per acre: net present value, undiscounted and discounted payback, internal rate of return and break-even income, from the system cost (by lateral or detailed pipe costs) and crop yield increases, with scenarios, sensitivity tables and a cash flow chart |
| [Illini Drainage Design Tables and Calculators](illini_drainage_design_tables/) | Ditch radii, drain lengths and grades, wheel loads, trench depths, pumping plants, Manning's equation for open channels and outlet ditch capacity from drainage curves, converted from the Illinois AGENG Visual Basic programs |
| [Illinois Drain Spacing Calculator](illinois_drain_spacing/) | Looks up an Illinois soil's properties (from the Illinois soils table or SSURGO) and gives the drain spacing from the Hooghoudt or Kirkham (steady state), van Schilfgaarde (transient) or NRCS subirrigation equation, with subirrigation water levels from soil properties (NEH 624-10) |
| [Land Productivity Index](land_productivity_index/) | Rates land in Sierra Leone from 0 to 100 from its climate, landscape and soil, for arable farming in general or for one of 22 crops with a suitability class |
| [Main Telescoping Worksheet](main_telescoping_worksheet/) | Sizes the sections of a telescoping main from the laterals, upstream area, attached pipes, inflows and inlets it carries |
| [Pipe Sizing](pipe_sizing/) | Manning's equation for drain pipe with optional sediment: drained area, standard tile size, slope, flow rate or velocity from any two of the others, with a pipe capacity chart |
| [Saturated Buffer Design](saturated_buffer_design/) | Designs a saturated buffer after NRCS Code 604 from the sites of the Saturated Buffers plugin or typed values, and estimates the nitrate removed from daily drain flows, made by running DRAINMOD from the workbook with Daymet weather and SSURGO soils or read from a .plt file, with the best width, year-to-year results, low and high removal coefficients, Code 604 checks, cost per pound and a design report that exports to Word |
| [Tile Flow Net](tile_flownet/) | Steady 2-D flow to and from parallel tile drains with a free water table: for drainage, the recharge for a given mid-drain water table, compared with Hooghoudt's equation; for subirrigation, the drawdown for a given irrigation coefficient (ET) and water level at the drains, compared with inverse Hooghoudt; each with its flow net (streamlines and equipotentials) drawn with a vertical exaggeration |
| [Tile Flow Net – Transient](tile_flownet_transient/) | Follows the water table between tile drains day by day from daily rain and ET, with the drains free or held at a level (controlled drainage / subirrigation): daily drain flow, runoff and water table, water balance and SEW30, and the flow net for any day chosen with a slider |
| [Tile Outlet Flows](tile_outlet_flows/) | Gives the flow from a tile system for each of a column of stream depths, from the rating curve of the Tile Outlet Submergence plugin, with a chart of stream depth against flow |
| [Tile Slopes](tile_slopes/) | Sets tile depths and grades along a main or lateral from a surface profile, within depth and slope limits |

## Opening a downloaded workbook

Windows marks files downloaded from the internet, and Excel then blocks their macros.
Before opening, right-click the zip (or the .xlsm) → **Properties** → tick **Unblock** →
**OK**. Unblocking the zip before extracting it also unblocks the workbook inside. Then
open the workbook and click **Enable Content** if Excel asks.

The `vba/` files are copies of the code for reading; the workbook already contains it.
