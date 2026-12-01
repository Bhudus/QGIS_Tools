# Yield Compare: QGIS plugin

Compares crop yields from two or more yield-monitor point layers (up to 8 fields, years or treatments), and checks whether yield drops midway between tile drains. Started as a QGIS 3.22+ / QGIS 4 port of the University of Illinois VB6 + MapWinGIS **Yield Statistics** program (`prjYields.vbp`).

## Install
1. Download [`yield_compare.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/yield_compare-v0.5.1/yield_compare.zip).
   In QGIS: **Plugins → Manage and Install Plugins… → Install from ZIP**, then choose the zip.
2. Open it from **Vector → Tile Drainage → Compare Field Yields…** or the toolbar icon.

## Try it with the sample fields
Click **Load sample fields** at the top of the dialog and choose a sample set, then **Calculate Statistics**. This adds the yield layers, tile network and boundaries to the project in a group, and fills in the dialog (yield and pass columns, network, drain spacings, thresholds).

Two sample sets are bundled. Both sit on the same made-up local grid in feet, with no real-world location; open them in a new project. If QGIS asks for a coordinate system, choose *No CRS*.

### Synthetic fields A and B (known answers)
The synthetic fields are They are not, and are not derived from, any real field, and they sit on a made-up local grid in feet (the `.prj` is a local coordinate system), so they have no real-world location and no background map lines up with them.

| | Sample Field A (29 ac) | Sample Field B (24 ac) |
|---|---|---|
| Laterals | East–west, **100 ft** apart: too wide for the soil | North–south, **60 ft** apart: well drained |
| Built-in drainage effect | Yield loss grows with distance from the tile, 22 bu/ac midway | 3 bu/ac midway; untiled wet north-east corner about 30 bu/ac lower |
| Harvest passes | 30 ft, parallel to the laterals (1° off) | 30 ft, parallel to the laterals (1.5° off) |

Both fields also have the other features of real yield-monitor data:
* a random offset for each pass (sd 5 bu/ac)
* flow-delay smoothing along the pass
* low readings at the start of each pass
* a few spikes
* soil patches at two scales
* a gentle trend across the field

What the plugin finds with the defaults and **Reset from tails** at 1 %:
* **Field A:** midway yield is **16 bu/ac (8 %) lower** than over the tile (95 % CI 7 to 25 lower, p ≈ 0.007). The spacing is too wide.
* **Field B:** no difference between midway and over the tile (−0.3 bu/ac, CI −4.0 to +3.5). The untiled corner (*Beyond reach*) is about 19 bu/ac lower than the tiled area. It is about 30 bu/ac lower in its core; the average includes the edge of the corner, where the loss is still building.
* **Field A vs Field B:** Field A averages 9 bu/ac less, but the interval (−24.5 to +6.6) includes zero. With soil patches hundreds of feet across, each field carries the information of only a handful of independent points, so a difference in field means of this size can't be told apart from soil differences. Untick *Allow for spatial autocorrelation* to see how confidently the ordinary test (p < 10⁻²⁰⁰) would claim otherwise.
* **Without the pass column**, Field A's interval narrows to 14–18 bu/ac: overconfident, because the pass offsets are ignored.

`tools/make_sample_data.py` (in the repository, not in the plugin zip) regenerates the synthetic sample files and documents exactly how they were built.

### Real strips A–D (location masked)
Four drained strips of 4.1–5.0 acres in one real field, harvested for corn in 2019, with the Illini tile network designed for them:
* laterals 30 ft apart, plus submains and mains
* a 30 ft header

**What was done to the data:**
* **Location masked:** the strips, network and boundaries were rotated by a random angle, mirrored and moved onto the sample grid, together, so all distances and the tile-to-yield geometry are unchanged. Headings were rotated and mirrored to match.
* **Elevations** in the yield points, the network attributes and the network's Z values were shifted by one undisclosed constant, so relief, depths and grades are exact but the true elevation is not.
* **Removed:** harvest dates and times, variety, machine and section IDs, and the original names and IDs.
* **Added:** `Pass_Num`, derived from the time sequence (a new pass at a time gap, a turn or a jump).

The loader sets the thresholds to **50–350 bu/ac**. Between 4 % and 8 % of readings are near zero (turns, fill delay), so trimming 1 % of each tail would leave them in.

What the plugin finds:
* **Mean yields** of 187, 211, 223 and 211 bu/ac (strips A–D), but no clear difference between strips: overall p = 0.12, and no pair after adjusting for six comparisons. Each strip of about 1,100 points carries the information of only 16–33 independent points. Ignoring autocorrelation, five of the six pairs would be "highly significant".
* **No clear midway loss in any strip.** Strip B shows −19.5 bu/ac (p = 0.11; p = 0.00009 if autocorrelation is ignored).
* **The header is as wide as the drain spacing**, and the plugin says so in the results. In strips A–C the combine also ran parallel to the laterals, so each reading averages the full width between two laterals, whether the pass is centred over a tile or midway. A yield monitor simply cannot see yield change across a 30 ft spacing here. Only in strip D did the combine cross the laterals (at about 64°).

This makes the strips a good example of what the tool can and cannot tell you. A field designed to answer the drainage question would have passes crossing the laterals, or a header narrower than half the spacing.

## Use
1. Load the yield layers into QGIS.
2. Pick each one as **Field 1**, **Field 2**, … (**Add field** for a third and more, up to 8; **Remove** to drop one). For each, choose the yield column (a `Yld…` column is picked automatically) and an optional scale factor, and the **harvest pass column** (a column with "pass" in its name, such as `Pass_Num`, is picked automatically).
3. Leave **Allow for spatial autocorrelation** ticked (see below).
4. Optional:
   * **Perform regression analysis**: yield against a regressor column (moisture, elevation, speed…), by least squares or **reweighted least squares**.
   * **Confine to range** of a constraining column.
   * **Yield vs distance to tile**: see below.
5. **Calculate Statistics**. Results are on six tabs:
   * **Statistics**
   * **Equivalence tests**, with a plain-language summary of the difference in mean yield and its 95 % confidence interval
   * **Distance to tile**
   * **Histograms**
   * **Regression**
   * **Spatial correlation**: the variograms

   Both layers are coloured on the map by yield.
6. **Reset from tails** trims the given fraction from each tail and recalculates.
7. **Export report…** writes a CSV. Plots can be saved from the toolbar above each plot.

## Spatial autocorrelation
Neighbouring yield-monitor points are not independent: a wet spot, a sandy knoll or a harvest pass affects many points at once. Ordinary tests treat 4,000 points as 4,000 independent observations, so almost any difference comes out "significant". In tests on synthetic fields with identical true yields, the ordinary t-test reported a significant difference 87 % of the time; with the correction it was 3–5 %, as it should be.

For each field the plugin removes a planar trend and fits a correlation model with three parts:
* **Between harvest passes**: points in the same pass share an offset (header, flow delay, operator). This part needs the pass column.
* **Spatial**: correlation that decays with distance (an exponential variogram), fitted on pairs of points in different passes.
* **Along a pass**: the extra correlation between nearby points in the same pass.

Each spatial part is kept only if a permutation test (99 shuffles, 1 % level) finds it, so random noise is left alone.

The model is then used two ways:
* **Comparing fields** (means, medians, variances, histograms) uses the *effective number of independent points* (`n_eff`). The Statistics tab shows it: typically about 100 for a 4,000-point field.
* **Comparisons within a field** (over vs between drains, regression slopes) use the variance of the contrast computed from the model. Patches of good or poor ground that both groups share then cancel out, as they should.

The Equivalence tests tab also shows the p-value ignoring autocorrelation, for comparison with the VB6 program.

**Limits:**
* The fields are treated as independent of each other. For the same field in two years, the shared soil pattern makes the test conservative.
* Pass effects are treated as independent of each other.
* The correlation is assumed the same in all directions apart from the pass terms.
* The histogram test is very conservative under strong autocorrelation: values in neighbouring histogram bins are less correlated than the yields themselves, so scaling by the yields' effective number of points over-corrects. Rely on the tests of means and medians.

## Comparing three or more fields
With two fields the results are the two-field tests above. With three or more, the **Equivalence tests** tab shows:
* **Tests across all fields**: whether all the fields share the same
  * mean (Welch's ANOVA, which allows unequal variances)
  * median (the same test on medians with robust standard deviations)
  * variance (Bartlett's test)
  * histogram (χ² test of homogeneity on 30 common bins)
  * regression slope (an F test of equal slopes)

  Each allows for spatial autocorrelation through every field's effective number of points, and each also shows the p-value ignoring autocorrelation.
* **Pairwise comparisons**: for every pair of fields, the difference in mean yield with its 95 % confidence interval, and the p-values of the four (or five) two-field tests. The p-values are **adjusted for the number of pairs** (Holm's method): with 4 fields there are 6 pairs, and without the adjustment a "difference" would turn up by chance far more often than 5 % of the time.
* A plain-language summary: whether mean yields differ, the fields ranked by mean yield, and which pairs differ.

In tests on four identical but patchy synthetic fields, the overall test flagged a difference in 1 run of 25, and so did the pairwise comparisons; ignoring autocorrelation flagged every run. When one field was 15 bu/ac higher, the overall test found it every time, and the pairs flagged were exactly those involving that field.

Two fields can share a layer, for example two parts of one field chosen with **Selected features only**, or two layers can come from the same field in different years.

## Yield vs distance to tile
Tick **Yield vs distance to tile**, choose the tile network layer and check the **drain spacing of each field**. Comparing two spacings is often the point, so each field has its own.
* For an Illini Subsurface Drain Layout network, each field's spacing is read from `DRAIN_SPACE` (`DRAIN_SPAC` in a shapefile, which cuts names to 10 characters) of the laterals within that field, and **Laterals only** uses `kind = 'lateral'`.
* Any line layer works. One layer can hold the networks of every field.
* With two or more fields, the tab also tests whether the **midway loss is the same in every field**, as a percentage of yield over the tile. This answers questions such as "is the loss worse at 100 ft spacing than at 60 ft?". The test is an F test that allows for each field's uncertainty, including how few effective points each estimate rests on.

For each yield point the plugin finds the distance to the nearest tile line (QGIS spatial index, in a projected CRS: the network's, or UTM if the layers are in latitude/longitude). It then reports:
* **Yield in distance bands** from the tile out to half the drain spacing, plotted with 95 % confidence intervals.
* **Midway minus over the tile**: mean yield in the outer quarter (midway between laterals) minus the inner quarter (over the tile), with its 95 % confidence interval and p-value. A clear drop midway suggests the drains are too far apart for the soil.
* **Trend**: the straight-line change in yield from the tile to midway.
* **Beyond reach**: yield more than half a spacing from any tile (untiled parts of the field) compared with yield within reach.

**Choose the pass column.** When laterals run parallel to the harvest passes, distance to tile is largely "which pass", and differences between passes (header, flow lag, direction) can look like a drainage effect.

In tests on real yield data (fd_North-2007) with made-up laterals parallel to the passes at 50 and 70 ft, the ordinary test flagged a "drainage effect" in about half the cases. With the pass column the plugin flagged none.

**Header width.** Each yield reading averages the crop across the header. When the header is at least half the drain spacing, and especially when the passes run parallel to the laterals, yield change across the spacing is smoothed out. If a yield layer has a swath-width column (a name containing "swath" or "swth"), the plugin checks this and warns in the results.

The analysis shows an association, not a cause. Anything else that repeats at the drain spacing, such as sprayer wheel tracks or old tile, can produce the same pattern. The fd_North-2007 data itself has a strong pattern repeating every ~120 ft parallel to the harvest passes, which would be worth checking against the field's tile map.

## What maps to what (VB6 program)
| VB6 form | Plugin |
|---|---|
| File pickers + Map 1 / Map 2 mini-maps | Layer drop-downs; layers display in the QGIS map canvas |
| Yield column, Scale factor, Regressor column | Same, per field |
| Confine to Range (Upper/Lower Limit, constraining column) | Same |
| Lower/Upper Threshold, Reset (`txtGProb(4)`) | Thresholds group, "Reset from tails" |
| Gaussian / Empirical Exceedance Probability + recalc buttons | "Exceedance probability" per field; both values always shown |
| No. of Points, Min, Max, Average, Std. Dev., Median, I.Q. Range/Ratio | Statistics tab |
| Testing for Normality (J-B, skewness, kurtosis) | Statistics tab |
| Equivalence of Means / Medians / Variances / Histograms / Slopes | Equivalence tests tab |
| picHist / picLine graphs, Save Bitmap | Histograms / Regression tabs (matplotlib, with save) |
| Min/Max Color, map colouring | Map colouring group (QGIS graduated renderer) |
| Enter Mapview form (layers, labels, zoom, colour breaks) | Native QGIS. Not needed |
| Contour button | Was an empty stub in the VB code. Not ported (QGIS Processing has interpolation + contour tools) |

## Differences from the VB6 program
Most of these are bugs in the original that were fixed. With **Allow for spatial autocorrelation** unticked, results are close to the old program but not always identical.

* **Spatial autocorrelation** is allowed for (new, see above).
* **Scale factors**: VB applied Field 1's yield scale factor to Field 2 in most calculations. Each field now uses its own.
* **Reset thresholds**: VB used Field 2's yield column for both fields and kept the old thresholds in effect. It now uses each field's own column on the untrimmed data.
* **Reweighted LS**: VB scanned slopes with a malformed angle range and a random intercept offset (results changed run to run). The new version scans slope angles ±90° around the OLS slope and computes the exact least-median-of-squares intercept for each one, so it is deterministic. The 2.5-sigma two-pass reweighting and weighted refit are unchanged. The LMS step now also respects thresholds and constraints.
* **Robust median test**: same reweighting as VB, now applied to the filtered points only.
* **Histogram χ² test**: same statistic. Degrees of freedom = (bins with data in both fields) − 1 instead of a fixed 29, and the p-value is the standard upper tail instead of "2 × min(P, 1−P)".
* **Variance F test**: exact two-tailed p-value.
* **Jarque-Bera p-value**: asymptotic χ²(2), instead of ALGLIB's small-sample table (identical for yield-monitor-sized samples).
* **Inverse normal**: exact, instead of the Abramowitz–Stegun approximation (differences < 0.0005 σ).
* **Min / Max**: reported for the points actually analysed (after thresholds). VB reported pre-threshold values.
* **Missing values (NULL)** are skipped. There is also an option to use only the selected features.
* **Slope tests** appear only when regression is on (VB showed meaningless values otherwise).

## Files
* `stats_core.py`: all statistics (pure Python + numpy, no QGIS dependency; replaces the ALGLIB `.bas` modules)
* `dialog.py`: user interface, tile distances, map styling, plots, export
* `plugin.py`, `__init__.py`, `metadata.txt`, `icon.png`: QGIS plugin plumbing
* `sample_data/`: the two synthetic sample fields (`sample_*`) and the four masked real strips (`real_*`): yield points, tile networks and boundaries
* `tests/test_stats_core.py`: checks of the statistics on synthetic fields (run with `python tests/test_stats_core.py`; needs numpy only). In the repository only.
* `tools/make_sample_data.py`: regenerates `sample_data/`. In the repository only.

Layers on a local grid (an engineering CRS, or no CRS) are analysed in their own units. Layers in latitude/longitude are projected to UTM for distances.
