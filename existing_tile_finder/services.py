"""NAIP imagery from the USGS National Map image service, and GDAL helpers."""
import json
import math
import os
import tempfile
import urllib.parse

from qgis.core import QgsBlockingNetworkRequest
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest

NAIP_URL = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer"
MAX_PX = 4000


class ServiceError(Exception):
    pass


def _get(url, feedback=None):
    req = QNetworkRequest(QUrl(url))
    req.setHeader(QNetworkRequest.UserAgentHeader, "QGIS Existing Tile Finder plugin")
    bl = QgsBlockingNetworkRequest()
    err = bl.get(req, forceRefresh=True, feedback=feedback)
    if err != QgsBlockingNetworkRequest.NoError:
        raise ServiceError(bl.errorMessage() or "network error")
    return bytes(bl.reply().content())


def naip_years(bbox_5070, feedback=None):
    """Years and dates of the NAIP images covering a CONUS Albers box."""
    g = json.dumps({"xmin": bbox_5070[0], "ymin": bbox_5070[1], "xmax": bbox_5070[2],
                    "ymax": bbox_5070[3], "spatialReference": {"wkid": 5070}})
    q = urllib.parse.urlencode({
        "where": "Category = 1", "geometry": g, "geometryType": "esriGeometryEnvelope",
        "spatialRel": "esriSpatialRelIntersects", "returnGeometry": "false",
        "outFields": "Year,acquisition_date,resolution_value,band_count", "f": "json"})
    try:
        js = json.loads(_get(NAIP_URL + "/query?" + q, feedback).decode("utf-8", "replace"))
    except ValueError:
        raise ServiceError("the NAIP service returned an unexpected response")
    if "error" in js:
        raise ServiceError(str(js["error"].get("message", js["error"])))
    return [f.get("attributes", {}) for f in js.get("features", [])]


def naip_download(bbox_5070, res_m, out_path, feedback=None):
    """Download NAIP (4 bands: red, green, blue, near infrared) for a CONUS Albers
    box at res_m metres, in pieces of at most 4000 pixels, into one GeoTIFF."""
    from osgeo import gdal
    xmin, ymin, xmax, ymax = bbox_5070
    nx = max(1, int(math.ceil((xmax - xmin) / res_m)))
    ny = max(1, int(math.ceil((ymax - ymin) / res_m)))
    xmax, ymin = xmin + nx * res_m, ymax - ny * res_m
    tmp = tempfile.mkdtemp(prefix="naip_")
    parts = []
    tx, ty = int(math.ceil(nx / MAX_PX)), int(math.ceil(ny / MAX_PX))
    k = 0
    for j in range(ty):
        for i in range(tx):
            if feedback is not None and feedback.isCanceled():
                raise ServiceError("canceled")
            c0, c1 = i * MAX_PX, min(nx, (i + 1) * MAX_PX)
            r0, r1 = j * MAX_PX, min(ny, (j + 1) * MAX_PX)
            bb = (xmin + c0 * res_m, ymax - r1 * res_m, xmin + c1 * res_m, ymax - r0 * res_m)
            q = urllib.parse.urlencode({
                "bbox": ",".join("{:.3f}".format(v) for v in bb), "bboxSR": 5070,
                "imageSR": 5070, "size": "{},{}".format(c1 - c0, r1 - r0),
                "format": "tiff", "pixelType": "U8", "interpolation": "RSP_BilinearInterpolation",
                "f": "image"})
            data = _get(NAIP_URL + "/exportImage?" + q, feedback)
            if not data.startswith((b"II*", b"MM\x00*")):
                raise ServiceError("the NAIP service did not return an image: " +
                                   data[:200].decode("utf-8", "replace"))
            p = os.path.join(tmp, "part{}.tif".format(k))
            with open(p, "wb") as fh:
                fh.write(data)
            parts.append(p)
            k += 1
            if feedback is not None:
                feedback.setProgress(90.0 * k / (tx * ty))
    vrt = gdal.BuildVRT(os.path.join(tmp, "naip.vrt"), parts)
    gdal.Translate(out_path, vrt, format="GTiff", creationOptions=["COMPRESS=DEFLATE", "TILED=YES"])
    vrt = None
    return out_path
