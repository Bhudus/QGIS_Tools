"""Makes the practice valley, 2 m cells, and a bund line. Run in a Python with GDAL."""
import os
import numpy as np
from osgeo import gdal, ogr, osr
D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo") + os.sep
nx, ny, c = 260, 110, 2.0; x = (np.arange(nx) + .5) * c; y = (ny / 2 - np.arange(ny) - .5) * c
mid = 14 * np.sin(x / 110); off = np.abs(y[:, None] - mid[None, :]); floor = 18 + 8 * np.sin(x / 90 + 1)
r = np.random.default_rng(5); rough = sum(r.normal(0, s) * np.sin(x[None, :] / l + r.uniform(0, 6)) * np.sin(y[:, None] / l + r.uniform(0, 6)) for l, s in ((9, .04), (14, .05), (23, .06)))
z = 60 + .0045 * x[None, :] + np.where(off < floor, .004 * off, .004 * floor + .055 * (off - floor)) + rough
s = osr.SpatialReference(); s.ImportFromEPSG(32628); d = gdal.GetDriverByName("GTiff").Create(D + "practice_valley.tif", nx, ny, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE", "PREDICTOR=3"])
d.SetGeoTransform((797700, c, 0, 902610, 0, -c)); d.SetProjection(s.ExportToWkt()); d.GetRasterBand(1).WriteArray(z.astype("f4")); d = None
if os.path.exists(D + "practice_bund.gpkg"): os.remove(D + "practice_bund.gpkg")
o = ogr.GetDriverByName("GPKG").CreateDataSource(D + "practice_bund.gpkg"); l = o.CreateLayer("bund", s, ogr.wkbLineString); f = ogr.Feature(l.GetLayerDefn())
f.SetGeometry(ogr.CreateGeometryFromWkt("LINESTRING(797760 902570, 797762 902505, 797758 902448)")); l.CreateFeature(f); o = None
