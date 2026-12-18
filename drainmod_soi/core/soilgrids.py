"""SoilGrids 2.0 (ISRIC) at a point, as horizons in the same form as sda.horizons().

Used outside SSURGO coverage. SoilGrids gives predictions on a 250 m grid at
six standard depths to 2 m: sand, silt, clay, bulk density, soil organic
carbon and volumetric water content at 33 and 1500 kPa. It has no Ksat and
no depth to bedrock.

Two ways in, tried in order:

1. The SoilGrids REST point query (one request for everything). ISRIC runs it
   as a beta service that is sometimes paused, and asks for no more than five
   calls a minute.
2. The SoilGrids Web Coverage Service, one small request per property and
   depth, reading the 250 m cell under the point. Needs GDAL (always there in
   QGIS). Water contents are not read this way.
"""
import math
import os
import tempfile

from . import http

REST_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
WCS_URL = (
    "https://maps.isric.org/mapserv?map=/map/{prop}.map&SERVICE=WCS&VERSION=2.0.1"
    "&REQUEST=GetCoverage&COVERAGEID={prop}_{depth}_mean&FORMAT=GEOTIFF_INT16"
    "&SUBSET=X({xmin},{xmax})&SUBSET=Y({ymin},{ymax})"
    "&SUBSETTINGCRS=http://www.opengis.net/def/crs/EPSG/0/152160"
    "&OUTPUTCRS=http://www.opengis.net/def/crs/EPSG/0/152160"
)
IGH_PROJ = "+proj=igh +lat_0=0 +lon_0=0 +datum=WGS84 +units=m +no_defs"
CELL = 250.0

DEPTHS = [("0-5cm", 0, 5), ("5-15cm", 5, 15), ("15-30cm", 15, 30),
          ("30-60cm", 30, 60), ("60-100cm", 60, 100), ("100-200cm", 100, 200)]
PROPERTIES = ("sand", "silt", "clay", "bdod", "soc", "wv0033", "wv1500")
# SoilGrids stores integers; divide to get %, g/cm3, g/kg, and volume % for water.
FACTORS = {"sand": 10.0, "silt": 10.0, "clay": 10.0, "bdod": 100.0, "soc": 10.0,
           "wv0033": 10.0, "wv1500": 10.0}
OM_PER_OC = 1.724  # organic matter = 1.724 x organic carbon
NODATA = -32768


class SoilGridsError(Exception):
    pass


def _rest(lon, lat):
    """{(prop, depth label): value in conventional units} from the REST point query."""
    q = ("lon=%.6f&lat=%.6f&" % (lon, lat)
         + "&".join("property=" + p for p in PROPERTIES) + "&"
         + "&".join("depth=" + d for d, _, _ in DEPTHS) + "&value=mean")
    data = http.get_json(REST_URL + "?" + q)
    layers = (data.get("properties") or {}).get("layers") if isinstance(data, dict) else None
    if not layers:
        raise SoilGridsError("the SoilGrids point query returned no layers")
    out = {}
    for layer in layers:
        name = layer.get("name")
        if name not in FACTORS:
            continue
        factor = (layer.get("unit_measure") or {}).get("d_factor") or FACTORS[name]
        for d in layer.get("depths") or []:
            v = (d.get("values") or {}).get("mean")
            if v is not None:
                out[(name, d.get("label"))] = float(v) / float(factor)
    return out


def _to_igh(lon, lat):
    from osgeo import osr
    src, dst = osr.SpatialReference(), osr.SpatialReference()
    src.ImportFromEPSG(4326)
    dst.ImportFromProj4(IGH_PROJ)
    try:
        src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    except AttributeError:  # GDAL < 3
        pass
    x, y, _ = osr.CoordinateTransformation(src, dst).TransformPoint(lon, lat)
    return x, y


def _wcs(lon, lat):
    """Same as _rest(), from the Web Coverage Service (no water contents)."""
    from osgeo import gdal
    x, y = _to_igh(lon, lat)
    xmin, ymin = math.floor(x / CELL) * CELL - CELL, math.floor(y / CELL) * CELL - CELL
    xmax, ymax = xmin + 3 * CELL, ymin + 3 * CELL
    folder = tempfile.mkdtemp(prefix="drainmod_soilgrids_")
    out = {}
    for prop in ("sand", "silt", "clay", "bdod", "soc"):
        for label, _, _ in DEPTHS:
            url = WCS_URL.format(prop=prop, depth=label, xmin=xmin, xmax=xmax, ymin=ymin, ymax=ymax)
            content = http.get_bytes(url)
            if content[:4] not in (b"II*\x00", b"MM\x00*"):
                raise SoilGridsError("the SoilGrids map service did not return a GeoTIFF: "
                                     + content[:200].decode("utf-8", "replace"))
            path = os.path.join(folder, "%s_%s.tif" % (prop, label))
            with open(path, "wb") as f:
                f.write(content)
            ds = gdal.Open(path)
            gt = ds.GetGeoTransform()
            arr = ds.GetRasterBand(1).ReadAsArray()
            ds = None
            col = int((x - gt[0]) / gt[1])
            row = int((y - gt[3]) / gt[5])
            if not (0 <= row < arr.shape[0] and 0 <= col < arr.shape[1]):
                raise SoilGridsError("the point fell outside the SoilGrids cells returned")
            v = int(arr[row][col])
            if v != NODATA:
                out[(prop, label)] = v / FACTORS[prop]
    return out


def horizons_at(lon, lat):
    """SoilGrids horizons at a WGS84 point, like sda.horizons(), and a note on
    where they came from. Raises LookupError where SoilGrids has no soil
    (water, urban, ice) and SoilGrids Error if neither service answers."""
    errors = []
    values, how = None, None
    try:
        values, how = _rest(lon, lat), "SoilGrids 2.0 point query (rest.isric.org)"
    except Exception as e:  # noqa: BLE001 - try the map service instead
        errors.append("point query: %s" % e)
    if not values:
        try:
            values, how = _wcs(lon, lat), "SoilGrids 2.0 map service (maps.isric.org)"
        except Exception as e:  # noqa: BLE001
            errors.append("map service: %s" % e)
    if values is None:
        raise SoilGridsError("SoilGrids could not be reached (" + "; ".join(errors) + ")")

    out = []
    for label, top, bottom in DEPTHS:
        sand, silt, clay = (values.get((p, label)) for p in ("sand", "silt", "clay"))
        if not sand and not clay:
            continue  # no soil prediction at this depth
        if silt is None and sand is not None and clay is not None:
            silt = max(0.0, 100.0 - sand - clay)
        bd = values.get(("bdod", label))
        soc = values.get(("soc", label))
        out.append({
            "hzname": label,
            "top": float(top), "bottom": float(bottom),
            "sand": sand, "silt": silt, "clay": clay,
            "om": soc / 10.0 * OM_PER_OC if soc is not None else None,  # g/kg OC -> % OM
            "db": bd if bd else None,
            "ksat_cmhr": None,  # SoilGrids has no Ksat
            "wsat": None,
            "w33": values.get(("wv0033", label)),
            "w1500": values.get(("wv1500", label)),
            "texdesc": "",
        })
    if not out:
        raise LookupError("SoilGrids has no soil prediction at %.5f, %.5f "
                          "(water, urban area or ice?)" % (lat, lon))
    note = how
    if errors and how:
        note += " (the point query failed: %s)" % errors[0].split(": ", 1)[-1][:120]
    return out, note
