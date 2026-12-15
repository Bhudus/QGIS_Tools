"""Run the tool in QGIS on a made-up field: a winding 5-ft ditch, a tile network and
point outlets, with made-up SSURGO replies.

  python3 saturated_buffer/test/run_synthetic.py OUTPUT_FOLDER [EPSG]
"""
import json
import math
import os
import sys

import numpy as np
from osgeo import gdal, osr
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsFeature, QgsField, QgsGeometry, QgsLineString, QgsPoint, QgsPointXY,
                       QgsProcessingContext, QgsProcessingFeedback, QgsProject, QgsRasterLayer,
                       QgsRectangle, QgsVectorLayer)
from qgis.PyQt.QtCore import QVariant

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
out_dir = os.path.abspath(sys.argv[1])
epsg = int(sys.argv[2]) if len(sys.argv) > 2 else 26916
os.makedirs(out_dir, exist_ok=True)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
app = QgsApplication([], False)
app.initQgis()
from saturated_buffer import sda  # noqa: E402
from saturated_buffer.algorithm import SaturatedBufferAlgorithm  # noqa: E402

crs = QgsCoordinateReferenceSystem("EPSG:{}".format(epsg))
FT = 1.0 if epsg == 3435 else 0.3048            # CRS units per foot (vertical the same)
X0, Y0 = (1_000_000.0, 1_250_000.0) if epsg == 3435 else (395_000.0, 4_440_000.0)
gdal.UseExceptions()


def X(x):
    return X0 + x * FT


def Y(y):
    return Y0 + y * FT


def ditch_y(x):
    return 600.0 + 90.0 * np.sin(x / 420.0)


# DEM, 3-ft cells: field north of the ditch rising 0.4%, falling 0.05% along the ditch
cell, W, HT = 3.0, 4200.0, 2400.0
xs, ys = np.arange(cell / 2, W, cell), np.arange(HT - cell / 2, 0, -cell)
gx, gy = np.meshgrid(xs, ys)
slope = 90.0 / 420.0 * np.cos(gx / 420.0)
d = np.abs(gy - ditch_y(gx)) / np.sqrt(1 + slope ** 2)
height = np.where(gx > 3300, 10.0, 5.0)                 # a 10-ft bank at the east end
bed = 690.0 - 0.0005 * gx
z = np.minimum(bed + np.maximum(d - 3, 0) / 1.5, bed + height + 0.004 * np.maximum(d - 12, 0))
dem = os.path.join(out_dir, "dem.tif")
ds = gdal.GetDriverByName("GTiff").Create(dem, len(xs), len(ys), 1, gdal.GDT_Float32)
ds.SetGeoTransform((X0, cell * FT, 0, Y(HT), 0, -cell * FT))
sr = osr.SpatialReference()
sr.ImportFromEPSG(epsg)
ds.SetProjection(sr.ExportToWkt())
ds.GetRasterBand(1).WriteArray((z * FT).astype("float32"))
ds = None


def layer(kind, name, fields, rows):
    lyr = QgsVectorLayer("{}?crs=EPSG:{}".format(kind, epsg), name, "memory")
    lyr.dataProvider().addAttributes([QgsField(n, t) for n, t in fields])
    lyr.updateFields()
    for g, a in rows:
        f = QgsFeature(lyr.fields())
        f.setGeometry(g)
        f.setAttributes(a)
        assert lyr.dataProvider().addFeature(f)
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr, False)
    return lyr


cx = np.arange(0, W + 1, 30.0)
pts = [QgsPointXY(X(x), Y(float(ditch_y(x)))) for x in cx]
ditch = layer("LineString", "ditch", [("id", QVariant.Int)], [
    (QgsGeometry.fromPolylineXY(pts[:71]), [1]), (QgsGeometry.fromPolylineXY(pts[70:]), [2])])


def zm(points):
    def ground(x, y):
        i, j = int((HT - y) / cell), int(x / cell)
        return float(z[min(i, len(ys) - 1), min(j, len(xs) - 1)])
    return QgsGeometry(QgsLineString([QgsPoint(X(x), Y(y), t * FT, ground(x, y) * FT)
                                      for x, y, t in points]))


D, I = QVariant.Double, QVariant.Int
oy = float(ditch_y(1500.0)) + 6.0
net = layer("LineStringZM", "network", [("id", I), ("ds_link", I), ("FLOW_LENGTH", D),
                                         ("DRAIN_SPACE", D)], [
    (zm([(1500, 2000, 696.5), (1500, 1000, 692.5), (1500, oy, 691.2)]), [1, 0, 21780.0, 80.0]),
    (zm([(2300, 1800, 699.0), (1500, 1800, 695.7)]), [2, 1, 800.0, 80.0])])
outlets = layer("Point", "outlets", [("acres", D)], [
    (QgsGeometry.fromPointXY(QgsPointXY(X(2600), Y(float(ditch_y(2600)) + 8))), [25.0]),
    (QgsGeometry.fromPointXY(QgsPointXY(X(3900), Y(float(ditch_y(3900)) + 8))), [15.0]),
    (QgsGeometry.fromPointXY(QgsPointXY(X(2000), Y(2200))), [15.0])])

wgs = QgsCoordinateReferenceSystem("EPSG:4326")
to_wgs = QgsCoordinateTransform(crs, wgs, QgsProject.instance().transformContext())


def box(x0, x1):
    g = QgsGeometry.fromRect(QgsRectangle(X(x0), Y(0), X(x1), Y(HT)))
    g.transform(to_wgs)
    return g.asWkt(8)


queries = []


def fake_sda(sql, feedback=None):
    queries.append(sql)
    if "GetClippedMapunits" in sql:
        return [{"mukey": "1", "cokey": "11", "muname": "Drummer", "wkt": box(-100, 2200)},
                {"mukey": "2", "cokey": "22", "muname": "Sawmill", "wkt": box(2200, 4300)}]
    if "chorizon" in sql:
        return [dict(zip(("cokey", "hzdept_r", "hzdepb_r", "ksat_r", "om_r"), r)) for r in (
            ("11", "0", "48", "9.0", "6.0"), ("11", "48", "119", "9.0", "1.5"),
            ("11", "119", "203", "4.0", None), ("22", "0", "91", "9.0", "4.0"),
            ("22", "91", "203", "28.0", "0.8"))]
    return [{"cokey": "11", "resdept_r": "183"}]


sda.run_query = fake_sda


class Log(QgsProcessingFeedback):
    def pushInfo(self, s):
        print("  ", s)

    def reportError(self, s, fatalError=False):
        print("  !", s)


def run(**kw):
    alg = SaturatedBufferAlgorithm()
    alg.initAlgorithm({})
    ctx = QgsProcessingContext()
    ctx.setProject(QgsProject.instance())
    prm = {"CHANNELS": ditch, "DEM": QgsRasterLayer(dem, "dem"), "Z_UNITS": 0 if FT == 1 else 1,
           "SITES": os.path.join(out_dir, "sites.gpkg"), "PIPES": os.path.join(out_dir, "pipes.gpkg"),
           "BUFFERS": os.path.join(out_dir, "buffers.gpkg"),
           "STATIONS": os.path.join(out_dir, "stations.gpkg"),
           "REPORT": os.path.join(out_dir, "report.html"), "CSV": os.path.join(out_dir, "sites.csv")}
    prm.update(kw)
    ok, msg = alg.checkParameterValues(prm, ctx)
    assert ok, msg
    fb = Log()
    assert alg.prepareAlgorithm(prm, ctx, fb) if hasattr(alg, "prepareAlgorithm") else True
    res = alg.processAlgorithm(prm, ctx, fb)
    alg._sinks = {}
    del ctx
    return res


def rows(name):
    return list(QgsVectorLayer(os.path.join(out_dir, name + ".gpkg"), name, "ogr").getFeatures())


print("SSURGO")
run(NETWORK=net, OUTLETS=outlets, AREA_FIELD="acres")
sites = {f["site"]: f for f in rows("sites")}
t = sites["Tile 1"]
assert len(sites) == 4 and abs(t["drained_ac"] - 40.0) < 0.01
assert t["rating"] != "Not suitable" and t["length_ft"] > 900, t.attributes()
assert abs(t["max_bank_ft"] - 5.0) < 0.6, t["max_bank_ft"]
assert 183 / 30.48 < t["restr_ft"] < 6.5                # the pipe crosses into the second soil
by_bank = [f for f in sites.values() if "bank higher" in str(f["flags"])]
far = [f for f in sites.values() if "no ditch" in str(f["flags"])]
assert len(by_bank) == 1 and len(far) == 1
assert all(f["rating"] == "Not suitable" for f in by_bank + far)
# pipes: on the field side, level, buried, and off one another
total = 0.0
for f in rows("pipes"):
    g = f.geometry()
    total += f["length_ft"]
    assert abs(g.length() / FT - f["length_ft"]) < 1.0
    for v in g.vertices():
        x, y = (v.x() - X0) / FT, (v.y() - Y0) / FT
        assert y > ditch_y(x) + 20
        assert abs(v.z() / FT - f["invert_ft"]) < 0.01 and v.m() / FT - v.z() / FT >= 2.49
assert abs(total - sum(f["length_ft"] or 0 for f in sites.values())) < 1.0
pg = [f.geometry() for f in rows("pipes")]
for f in rows("buffers"):
    w = f["width_ft"]
    assert f.geometry().isGeosValid()
    L = sites[f["site"]]["length_ft"]
    assert 0.8 * w * L < f["area_ac"] * 43560 < 1.2 * w * L, (f["area_ac"] * 43560, w * L)
summary = {k: {n.name(): f[n.name()] for n in f.fields() if not isinstance(f[n.name()], QVariant)}
           for k, f in sites.items()}
with open(os.path.join(out_dir, "summary.json"), "w") as fh:
    json.dump(summary, fh, indent=1)

print("Typed values, fixed width, no network")
n = len(queries)
run(OUTLETS=outlets, SOIL=1, WIDTH=50.0, TARGET=1.0, AREA=20.0)
assert len(queries) == n
s2 = {f["site"]: f for f in rows("sites")}
got = [f for f in s2.values() if f["rating"] != "Not suitable"]
assert len(got) == 1 and got[0]["width_ft"] == 50.0 and got[0]["drained_ac"] == 20.0
assert got[0]["share_pct"] >= 1.0 and got[0]["length_ft"] < 1000
# by hand: K (h1^2 - h2^2) / 2W
h1, h2 = 6.5 - got[0]["wt_ft"], 6.5 - got[0]["drop_ft"]
assert math.isclose(got[0]["q_cuft_day"] / got[0]["length_ft"], 2.0 * (h1 ** 2 - h2 ** 2) / 100,
                    rel_tol=0.02)

print("No land for the buffer")
land = layer("Polygon", "land", [("id", I)], [
    (QgsGeometry.fromRect(QgsRectangle(X(0), Y(0), X(1500), Y(HT))), [1])])
run(NETWORK=net, LAND=land, SOIL=1)
assert all((v.x() - X0) / FT <= 1501 for f in rows("pipes") for v in f.geometry().vertices())
run(NETWORK=net, OUTLETS=outlets, AREA_FIELD="acres")        # leave the first case in the folder
print("all checks passed")
os._exit(0)
