# -*- coding: utf-8 -*-
"""Copernicus 30 m elevation (GLO-30) and grids in metres. Uses GDAL."""
import math
import os
import tempfile

import numpy as np
from osgeo import gdal, osr

from . import net
from .terrain import ValleyError

BASE = "https://copernicus-dem-30m.s3.amazonaws.com/"
MOST_CELLS = 4000000
NONE = -9999.0


def tile_names(w, s, e, n):
    out = []
    for y in range(int(math.floor(s)), int(math.ceil(n))):
        for x in range(int(math.floor(w)), int(math.ceil(e))):
            t = "Copernicus_DSM_COG_10_%s%02d_00_%s%03d_00_DEM" % (
                "N" if y >= 0 else "S", abs(y), "E" if x >= 0 else "W", abs(x))
            out.append("%s/%s.tif" % (t, t))
    return out


def utm(lon, lat):
    """EPSG code of the UTM zone."""
    return (32600 if lat >= 0 else 32700) + min(60, int((lon + 180) // 6) + 1)


def _srs(epsg):
    s = osr.SpatialReference()
    s.ImportFromEPSG(epsg)
    return s.ExportToWkt()


def _warp(src, out, epsg, bounds, bounds_epsg, res):
    return gdal.Warp(out, src, format="GTiff", dstSRS=_srs(epsg), outputBounds=bounds,
                     outputBoundsSRS=_srs(bounds_epsg), xRes=res, yRes=res, resampleAlg="bilinear",
                     dstNodata=NONE, outputType=gdal.GDT_Float32, targetAlignedPixels=True,
                     creationOptions=["COMPRESS=DEFLATE", "PREDICTOR=3", "TILED=YES"])


def _exists(url):
    """False when the server says there is no such tile (open sea); errors are raised."""
    try:
        net.http_get(url.rsplit("/", 1)[0] + "/PREVIEW/" + os.path.basename(url).replace("_COG_", "_").replace("_DEM.tif", "_QL.kml"))
        return True
    except net.NetError as e:
        if "HTTP 404" in str(e):
            return False
        raise


def download(w, s, e, n, out, info=print, step=lambda p: None, stop=lambda: False):
    """Elevation for a box in degrees, saved in UTM at 30 m."""
    if (e - w) * (n - s) > 0.7:
        raise ValleyError("The area is too large. Choose one smaller than about 90 × 90 km.")
    keep = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
            "GDAL_HTTP_TIMEOUT": "60", "GDAL_HTTP_MAX_RETRY": "3"}
    old = {k: gdal.GetConfigOption(k) for k in keep}
    folder, src, names = None, [], tile_names(w, s, e, n)
    epsg = utm((w + e) / 2, (s + n) / 2)
    gdal.PushErrorHandler("CPLQuietErrorHandler")
    try:
        for k, v in keep.items():
            gdal.SetConfigOption(k, v)
        for i, t in enumerate(names):
            if stop():
                return None
            url = BASE + t
            ds = None
            if BASE.startswith("https"):
                try:
                    ds = gdal.Open("/vsicurl/" + url)   # reads only the part that is needed
                except RuntimeError:
                    ds = None
            if ds is not None:
                info("Reading part of %s" % os.path.basename(t))
                src.append("/vsicurl/" + url)
            elif _exists(url):
                info("Downloading %s (about 40 MB)" % os.path.basename(t))
                folder = folder or tempfile.mkdtemp(prefix="valley_dem_")
                p = os.path.join(folder, os.path.basename(t))
                with open(p, "wb") as f:
                    f.write(net.http_get(url, timeout=600))
                src.append(p)
            else:
                info("No elevation tile %s: open sea." % os.path.basename(t))
            step(70.0 * (i + 1) / len(names))
        if not src:
            raise ValleyError("There is no elevation here. The area may be open sea.")
        ds = None
        try:
            ds = _warp(src, out, epsg, (w, s, e, n), 4326, 30)
        except RuntimeError:
            pass
        if ds is None:
            raise ValleyError("The elevation could not be read. Check the internet connection and try again.\n%s"
                              % gdal.GetLastErrorMsg())
        ds = None
    finally:
        gdal.PopErrorHandler()
        for k, v in old.items():
            gdal.SetConfigOption(k, v)
        if folder:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)
    step(100)
    return out


def load(path, lon, lat, info=print):
    """Heights as an array in metres on a square grid in metres.

    Returns z, missing, geotransform, projection (WKT). Grids in degrees or feet, or with
    oblong or very many cells, are resampled first."""
    try:
        ds = gdal.Open(path)
    except RuntimeError:
        ds = None
    if ds is None:
        raise ValleyError("The elevation file could not be opened: %s" % path)
    gt, wkt = ds.GetGeoTransform(), ds.GetProjection()
    if not wkt:
        raise ValleyError("The elevation layer has no coordinate system. Set it first.")
    s = osr.SpatialReference(wkt=wkt)
    metres = s.IsProjected() and abs(s.GetLinearUnits() - 1) < 1e-6
    square = abs(abs(gt[1]) - abs(gt[5])) < 1e-6 * abs(gt[1]) and gt[2] == gt[4] == 0
    cells = ds.RasterXSize * ds.RasterYSize
    if not metres or not square or cells > MOST_CELLS:
        cell = abs(gt[1]) if metres else (abs(gt[1]) * 111320 if s.IsGeographic() else abs(gt[1]) * s.GetLinearUnits())
        res = max(cell, cell * math.sqrt(cells / float(MOST_CELLS)))
        res = 30.0 if s.IsGeographic() and 25 < res < 35 else float("%.3g" % res)
        ds = gdal.Warp("", ds, format="MEM", dstSRS=wkt if metres else _srs(utm(lon, lat)), xRes=res, yRes=res,
                       resampleAlg="average" if res > 1.5 * cell else "bilinear", dstNodata=NONE, outputType=gdal.GDT_Float32)
        info("The elevation was resampled to %g m cells." % res)
    b = ds.GetRasterBand(1)
    z = b.ReadAsArray().astype(float)
    nd = b.GetNoDataValue()
    bad = ~np.isfinite(z)
    if nd is not None:
        bad |= z == nd
    z[bad] = 0
    return z, bad, ds.GetGeoTransform(), ds.GetProjection()


def rings(mask, gt, wkt):
    """Outline of a mask as WKT, in the grid's coordinates."""
    from osgeo import ogr
    r, c = mask.shape
    d = gdal.GetDriverByName("MEM").Create("", c, r, 1, gdal.GDT_Byte)
    d.SetGeoTransform(gt)
    d.SetProjection(wkt)
    d.GetRasterBand(1).WriteArray(mask.astype(np.uint8))
    v = ogr.GetDriverByName("Memory").CreateDataSource("x")
    lay = v.CreateLayer("a", geom_type=ogr.wkbPolygon)
    gdal.Polygonize(d.GetRasterBand(1), d.GetRasterBand(1), lay, -1, ["8CONNECTED=8"])
    g = ogr.Geometry(ogr.wkbMultiPolygon)
    for f in lay:
        g.AddGeometry(f.GetGeometryRef())
    g = g.UnionCascaded() or g
    return g.ExportToWkt()


def burn_mask(lines_wkt, shape, gt, wkt):
    """Cells crossed by lines given in the grid's coordinates."""
    from osgeo import ogr
    d = gdal.GetDriverByName("MEM").Create("", shape[1], shape[0], 1, gdal.GDT_Byte)
    d.SetGeoTransform(gt)
    d.SetProjection(wkt)
    v = ogr.GetDriverByName("Memory").CreateDataSource("x")
    s = osr.SpatialReference(wkt=wkt)
    lay = v.CreateLayer("a", s, ogr.wkbUnknown)
    for w in lines_wkt:
        f = ogr.Feature(lay.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkt(w))
        lay.CreateFeature(f)
    gdal.RasterizeLayer(d, [1], lay, burn_values=[1], options=["ALL_TOUCHED=TRUE"])
    return d.GetRasterBand(1).ReadAsArray() > 0
