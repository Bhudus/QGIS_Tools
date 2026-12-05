# Existing Tile Finder (QGIS plugin)

Finds the old tile in a field before new drainage is designed: from aerial and
drone imagery, and from old paper tile maps.

- **Imagery**: brings out the narrow stripes that tile leaves in bare soil or
  crops, traces them as candidate tile lines, and reports the line sets with
  their direction and spacing.
- **Scanned tile maps**: places a scan or photo of a paper tile map over the
  field, fits it to the ground from links you draw, and traces the tile lines
  drawn in one colour.

> **The lines are candidates, not a survey.** Field roads, tillage, planter and
> sprayer tracks, crop rows and old fences also make lines, and old maps were
> often drawn from memory. Confirm tile with a probe, a locator or a jetting
> camera before connecting to it, crossing it or relying on it.

Requires QGIS 3.34 LTR or newer. Uses only QGIS (numpy and GDAL). The NAIP
download needs an internet connection and works in the lower 48 states.

## Install

1. Download [`existing_tile_finder.zip`](https://github.com/Bhudus/QGIS_Tools/releases/download/existing_tile_finder-v0.1.0/existing_tile_finder.zip).
2. In QGIS: **Plugins ▸ Manage and Install Plugins ▸ Install from ZIP**, then pick
   the zip. (Enable *Show also experimental plugins* under Settings if QGIS hides it.)
3. Run the tools from **Plugins ▸ Existing Tile Finder**, the toolbar button
   (Find tile lines), **Raster → Tile Drainage**, or the Processing Toolbox
   (*Existing tile finder*).

## Tools

| Tool | What it does |
|---|---|
| 1. Download NAIP imagery | The latest NAIP image (red, green, blue, near infrared; 0.6 m or finer) for a field or extent, from the USGS National Map image service, as a GeoTIFF in CONUS Albers. The log lists the year and date flown. |
| 2. Find tile lines in imagery | Enhanced image, line strength and direction rasters, candidate tile lines grouped into sets, and a report with each set's direction and spacing. |
| 3. Place a scanned tile map | Puts a scan or photo (no CRS needed) over the field at its own shape, optionally turned, so links can be drawn. |
| 4. Fit a scanned tile map to links | Georeferences the placed scan from links (Helmert, affine, 2nd order polynomial or thin plate spline), with the residual of each link, and moves lines already digitized on the scan with the same fit. |
| 5. Trace tile lines on a scanned map | Traces the lines of one colour on a georeferenced scan into a line layer. |

## Finding tile in imagery

The best images are of **bare soil one to three days after a soaking spring
rain**, when the soil over the tile has dried first and shows lighter. Crops
under stress in a dry spell can show the tile as better (darker) growth. Try
several years and seasons: drone images, NAIP (summer, so mostly crop marks),
and older aerial photographs from USGS EarthExplorer, state archives or the FSA
office. The tool works in the image's CRS if it is projected in metres,
otherwise in the UTM zone. An image with no coordinates (a screenshot of an
online map, a scanned photo) can be used too: give the ground size of one of
its pixels (a known distance, such as a field edge, divided by its length in
pixels). The field boundary is then not used and the outputs are in local
coordinates; georeference the image first (tools 3 and 4) to get lines on the
map.

How it works:

1. **Enhance**: the chosen band (brightness, red, green, blue, near infrared,
   NDVI, any band, a weighted sum of bands, the harmonic mean of the first
   three bands, or excess green 2G − R − B) is resampled to the working pixel size (0.6 m), and the
   brightness changes larger than 60 m (soils, slopes, wet spots) are removed
   inside the field and the rest scaled to the local contrast. The *Enhanced
   image* alone often shows the tile by eye.
2. **Line filters** in 24 directions, 2 m wide (the stripe over a tile trench)
   and 20 m long, give the *Line strength* (a z score, band 1) and its direction
   (azimuth in degrees from north, band 2).
3. **Tracing**: pixels above the threshold (z 3) are thinned to one-pixel
   lines and followed into polylines; pieces that line up across gaps up to
   15 m (where a line crosses another or fades) are joined, and lines shorter
   than 40 m, or within 8 m of the field edge, are dropped.
4. **Line sets**: the dominant directions, weighted by length, and for each the
   spacing of the parallel lines two ways: the repeat of the pattern across the
   direction (autocorrelation) and the median distance between neighbouring
   lines. When the two agree, the set is most likely a pattern of laterals. A
   spacing of a few crop rows or of a planter or sprayer width points to field
   operations instead.

**Band choice.** On bare soil the new or old trenches are lighter in every
visible band, so brightness or any one band does about equally well. For tile
that shows as crop differences, try near infrared, NDVI, excess green (choose
*Lighter*: greener is higher) or a weighted sum such as −1, 2, −1 to stress
green. Weights are given one per band from band 1; negative weights subtract a
band, and the sum is divided by the total of the absolute weights.

*Directions: Keep only lines near the dominant directions* drops the odd lines
once the pattern is clear. The candidate lines have a *confirmed* attribute for
marking the lines checked in the field.

| Output | Contents |
|---|---|
| Enhanced image | The detrended, contrast-scaled band (grey stretch). |
| Line strength and direction | Band 1 z score, band 2 azimuth (0–180°). |
| Candidate tile lines | id, set, length (m, ft), azimuth, mean strength, straightness (chord/length), confirmed. Coloured by set. |
| Report (optional) | HTML: line sets with direction, share, lines, length and both spacings; the settings; caveats. |

## Georeferencing a scanned tile map

1. **3. Place a scanned tile map**: pick the scan and the field boundary (or an
   extent). Set *Rotation* if the drawing's north is not up.
2. Make a new line layer in the same CRS (shown in the log) and draw **links**:
   each one starts on a point of the scan (field corner, road intersection,
   building corner, outlet, an old tile line junction found in the field) and
   ends where that point really is on the imagery. Snapping to the imagery or a
   field boundary helps. Spread the links around the drawing: at least 3 for
   affine, 6 for 2nd order.
3. **4. Fit a scanned tile map to links**:
   - *Helmert* (shift, turn, one scale) and *Affine* (also stretch and shear)
     keep straight lines straight and do not resample the image; use them for
     drafted or surveyed maps.
   - *2nd order polynomial* and *thin plate spline* bend the image, for paper
     that has stretched or sketches not to scale. A thin plate spline fits every
     link exactly, so it has no residuals to check a link by.
   - The *Link residuals* layer and the log (RMS, scale, rotation) show how well
     the fit holds; a link far worse than the others was probably misplaced.
   - Lines digitized on the placed scan can be moved with the same fit.
4. **5. Trace tile lines on a scanned map**: pick the colour of the tile lines
   on the georeferenced scan with the colour picker. Raise the tolerance if parts
   of lines are missed, lower it if text and other linework are picked up. Edit
   the result: lettering in the same colour gives short pieces, mostly dropped
   by the minimum length.

## Testing

`test/test_lines.py` builds a synthetic field (lighter stripes every 18 m at
30° with a main at 120°, on a varying background with noise) and checks that
the direction, the spacing (18 m both ways) and the main are found, and that
noise alone gives no lines. `test/test_georef.py` checks the fits, residuals,
placing and the composed geotransform.
