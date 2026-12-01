# Tile Angle (QGIS plugin)

Measures the direction to run tile laterals for
[Tile Drainage Layout](../tile_drainage_layout): click a field edge, a contour
line (from Boundary Contours, say) or an existing main, or click two points on
the map, and the direction is shown as a compass azimuth and copied to the
clipboard, ready to paste into Tile Drainage Layout's **Lateral direction**.

Formerly *Line Angle*. Version 2.0 changed the convention from the mathematical
angle (counter-clockwise from east) to the compass azimuth (clockwise from
north) that Tile Drainage Layout uses.

## Install
1. Download [`line_angle.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/line_angle-v2.0.0/line_angle.zip).
2. In QGIS: **Plugins → Manage and Install Plugins → Install from ZIP**.
3. Choose `line_angle.zip`, click **Install Plugin**. It replaces Line Angle if
   that is installed (the plugin keeps its folder name, `line_angle`).
4. **Tile Angle** buttons appear on the Plugins toolbar.

The tools are listed under **Vector → Tile Drainage**, a menu shared by the
drainage tools in this repository, and under **Plugins → Tile Angle**.

## Directions
- **Lateral direction**: 0–180°, clockwise from north, ignoring which way the
  line runs: 0 = north–south, 45 = northeast–southwest, 90 = east–west. This is
  exactly what Tile Drainage Layout's *Lateral direction* expects (laterals have
  no direction), and it is the value copied to the clipboard.
- **Azimuth**: 0–360°, clockwise from north (0 = north, 90 = east, 180 = south,
  270 = west), in the direction the line was digitized (vertex *i* → *i+1*) or
  from the start point to the end point.

## Use
### Pick a segment
1. Click the **Tile Angle – Pick Segment** button.
2. Click on (or near) any line in a visible line layer. The active layer is preferred.
3. The nearest segment is highlighted and the message bar shows its lateral
   direction and azimuth. The lateral direction is copied to the clipboard.

### Two points
Click the **Tile Angle – Two Points** button, click a start point, then an end
point. A line follows the cursor with the live direction in the status bar; the
final lateral direction and azimuth (start → end) are shown in the message bar
and the lateral direction is copied to the clipboard. It uses the project's
snapping settings, so you can snap to vertices or segments. Right-click or
**Esc** cancels a measurement in progress.

## Processing tool: Segment angles
Processing Toolbox → **Tile Angle → Segment angles** (also usable in models and
batch mode). Useful for checking the directions of the laterals and mains in a
finished layout.

- Input: any line layer. Output: one feature per segment, keeping the original
  attributes plus `part`, `seg_index`, the azimuth field (default `azimuth`,
  0–360°) and optionally the lateral direction field (default `direction`, 0–180°).
- Directions are computed in the input layer's CRS — reproject first if you need another CRS.
- Zero-length segments are skipped by default. Curves are straightened; Z/M are dropped.
- Models built with version 1.x keep working (the algorithm id is unchanged),
  but the default field names are now `azimuth` and `direction` instead of
  `angle` and `orient`, and the values are azimuths.

## Notes
- The pick and two-point tools work in the **map canvas CRS**, so north is up on
  the map you see. Use a projected CRS (such as UTM or State Plane): in a
  geographic CRS (degrees) the value is the direction on the plotted map, not a
  true bearing, and in any projection grid north can differ slightly from true north.
- The old mathematical angle (counter-clockwise from east) is `(90 − azimuth) mod 360`.
