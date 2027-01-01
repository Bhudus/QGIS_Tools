"""Makes the practice valley: invented ground, 9 x 9 km, with a branching swamp. Needs GDAL."""
import os
import numpy as np
from osgeo import gdal, osr
r = np.random.default_rng(5); N = 300; C = 30.
x, y = np.meshgrid((np.arange(N) + .5) * C, (np.arange(N) + .5) * C)          # y down from the north
def noise(k):
    a = r.normal(size=(k + 3, k + 3)); u = x / (N * C) * k; v = y / (N * C) * k; i, j = u.astype(int), v.astype(int); f, g = u - i, v - j
    f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g)
    return (a[j, i] * (1 - f) + a[j, i + 1] * f) * (1 - g) + (a[j + 1, i] * (1 - f) + a[j + 1, i + 1] * f) * g
mid = 4500 + 700 * np.sin(y / 1500)
z = 95 - y * .0045 + 34 * (1 - np.exp(-(np.abs(x - mid) / 1100) ** 1.6))
for x0, y0, sgn in ((1500, 1700, 1), (7600, 2600, -1), (1900, 4600, 1), (7300, 5600, -1)):    # side valleys
    yy = y0 + .35 * np.abs(x - x0); on = (sgn * (x - x0) > -900) & (sgn * (mid - x) > -200)
    z -= np.where(on, 17 * np.exp(-((y - yy) / 260.) ** 2) * np.clip(np.abs(x - mid) / 900, .0, 1), 0)
z += 5 * noise(6) + 2.2 * noise(18) + r.normal(0, .5, z.shape)
p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo", "practice_valley.tif")
d = gdal.GetDriverByName("GTiff").Create(p, N, N, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE", "PREDICTOR=3"])
s = osr.SpatialReference(); s.ImportFromEPSG(32628); d.SetProjection(s.ExportToWkt()); d.SetGeoTransform((792000, C, 0, 905000, 0, -C))
d.GetRasterBand(1).WriteArray(np.round(z, 1).astype(np.float32)); d = None
print(os.path.getsize(p), float(mid[200, 0]) + 792000, 905000 - 6200)
