"""Run the tool in QGIS on a made-up field with a tile network, point outlets, a stream
and made-up SSURGO replies.

  python3 drainage_water_recycling/test/run_synthetic.py OUTPUT_FOLDER [EPSG]
"""
import math
import os
import sys
import time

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
from drainage_water_recycling import sda  # noqa: E402
from drainage_water_recycling.algorithm import DrainageWaterRecyclingAlgorithm  # noqa: E402

crs = QgsCoordinateReferenceSystem("EPSG:{}".format(epsg))
FT = 1.0 if epsg == 3435 else 0.3048            # CRS units per foot (vertical the same)
X0, Y0 = (1_000_000.0, 1_250_000.0) if epsg == 3435 else (395_000.0, 4_440_000.0)
gdal.UseExceptions()


def X(x):
    return X0 + x * FT


def Y(y):
    return Y0 + y * FT


# DEM, 5-ft cells: a field falling 0.6% to the south with a swale down the middle
cell, W, HT = 5.0, 5000.0, 4000.0
xs, ys = np.arange(cell / 2, W, cell), np.arange(HT - cell / 2, 0, -cell)
gx, gy = np.meshgrid(xs, ys)


def ground(x, y):
    return 700.0 + 0.006 * y + 2.5 * np.cos((x - 2500.0) / 900.0 * math.pi) * -1.0


z = ground(gx, gy)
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


def zm(points):
    return QgsGeometry(QgsLineString([QgsPoint(X(x), Y(y), t * FT, float(ground(x, y)) * FT)
                                      for x, y, t in points]))


D, I = QVariant.Double, QVariant.Int
OX, OY = 2500.0, 900.0
INV = float(ground(OX, OY)) - 5.0
net = layer("LineStringZM", "network", [("id", I), ("ds_link", I), ("FLOW_LENGTH", D),
                                         ("DRAIN_SPACE", D)], [
    (zm([(2500, 3000, INV + 8), (2500, 1500, INV + 2), (OX, OY, INV)]), [1, 0, 43560.0, 80.0]),
    (zm([(3600, 2200, INV + 8), (2500, 2200, INV + 5)]), [2, 1, 1100.0, 80.0])])
outlets = layer("Point", "outlets", [("acres", D)], [
    (QgsGeometry.fromPointXY(QgsPointXY(X(900), Y(1000))), [30.0]),
    (QgsGeometry.fromPointXY(QgsPointXY(X(4800), Y(3900))), [0.5])])
land = layer("Polygon", "land", [("id", I)], [
    (QgsGeometry.fromRect(QgsRectangle(X(200), Y(300), X(4800), Y(3700))), [1])])
stream = layer("LineString", "stream", [("id", I)], [
    (QgsGeometry.fromPolylineXY([QgsPointXY(X(0), Y(600)), QgsPointXY(X(5000), Y(600))]), [1])])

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
        return [{"mukey": "1", "cokey": "11", "muname": "Drummer", "wkt": box(-100, 2500)},
                {"mukey": "2", "cokey": "22", "muname": "Sawmill", "wkt": box(2500, 5100)}]
    if "chorizon" in sql:
        return [dict(zip(("cokey", "hzdept_r", "hzdepb_r", "ksat_r", "awc_r"), r)) for r in (
            ("11", "0", "100", "3.0", "0.22"), ("11", "100", "203", "2.0", "0.16"),
            ("22", "0", "100", "9.0", "0.18"), ("22", "100", "203", "92.0", "0.05"))]
    if "muaggatt" in sql:
        return [{"mukey": "1", "wtdepannmin": "15", "flodfreqdcd": "None"},
                {"mukey": "2", "wtdepannmin": "61", "flodfreqdcd": "Occasional"}]
    return [{"cokey": "22", "resdept_r": "150"}]


sda.run_query = fake_sda


class Log(QgsProcessingFeedback):
    def pushInfo(self, s):
        print("  ", s)

    def reportError(self, s, fatalError=False):
        print("  !", s)


def run(**kw):
    alg = DrainageWaterRecyclingAlgorithm()
    alg.initAlgorithm({})
    ctx = QgsProcessingContext()
    ctx.setProject(QgsProject.instance())
    prm = {"DEM": QgsRasterLayer(dem, "dem"), "Z_UNITS": 0 if FT == 1 else 1,
           "SITES": os.path.join(out_dir, "sites.gpkg"),
           "RESERVOIRS": os.path.join(out_dir, "reservoirs.gpkg"),
           "INLETS": os.path.join(out_dir, "inlets.gpkg"),
           "STAGES": os.path.join(out_dir, "stages.gpkg"),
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


def local(geom):
    """Polygon corners in the test field's feet."""
    return [((v.x() - X0) / FT, (v.y() - Y0) / FT) for v in geom.vertices()][:4]


def check_shapes(p_in=3.0, crest=10.0, freeboard=2.0, shrink=1.2):
    """Cut and fill again from the delivered polygons, on a fine grid, with the true ground."""
    sites = {f["site"]: f for f in rows("sites")}
    part = {}
    for f in rows("reservoirs"):
        part[f["site"], f["part"]] = f
    for name, s in sites.items():
        if s["rating"] == "Not suitable":
            continue
        w = part[name, "Water when full"]
        c = local(w.geometry())
        o = np.mean(c, axis=0)
        ex, ey = np.subtract(c[1], c[0]), np.subtract(c[3], c[0])
        L, B = np.hypot(*ex), np.hypot(*ey)
        ex, ey = ex / L, ey / B
        assert abs(L * B / 43560 - s["surface_ac"]) < 0.01 * s["surface_ac"]
        m = 110.0
        u, v = np.meshgrid(np.arange(-L / 2 - m, L / 2 + m, 2.0) + 1, np.arange(-B / 2 - m, B / 2 + m, 2.0) + 1)
        g = ground(o[0] + u * ex[0] + v * ey[0], o[1] + u * ex[1] + v * ey[1])
        d = np.maximum(abs(u) - L / 2, abs(v) - B / 2)
        full = w["elev_ft"]
        top = full + freeboard
        out = np.maximum(d - freeboard * p_in - crest, 0) / 3.0
        new = np.where(d <= freeboard * p_in, np.maximum(full + d / p_in, full - s["depth_ft"]), top)
        new = np.where(out > 0, np.clip(g, top - out, top + out), new)
        cut, fill = (g - new)[g > new].sum() * 4 / 27, (new - g)[new > g].sum() * 4 / 27
        need = max(cut, shrink * fill)
        assert abs(need - s["earthwork_cuyd"]) < 0.03 * need, (name, need, s["earthwork_cuyd"])
        assert abs(max(cut - shrink * fill, 0) - s["surplus_cuyd"]) < 0.03 * need
        held = np.maximum(full - new, 0)[d < 0].sum() * 4 / 43560
        assert abs(held - s["storage_acft"]) < 0.01 * held, (held, s["storage_acft"])
        st = [q for q in rows("stages") if q["site"] == name]
        assert len(st) == 11 and abs(st[-1]["storage_acft"] - s["storage_acft"]) < 0.01
    return sites, part


print("SSURGO")
t0 = time.time()
run(NETWORK=net, OUTLETS=outlets, AREA_FIELD="acres", LAND=land, KEEP_OUT=stream)
print("  {:.0f} s".format(time.time() - t0))
sites, part = check_shapes()
assert set(sites) == {"Tile 1 A", "Tile 1 B", "Outlet 1 A", "Outlet 1 B", "Outlet 2"}, set(sites)
a = sites["Tile 1 A"]
assert abs(a["drained_ac"] - 80.0) < 0.01 and abs(a["surface_ac"] - 4.8) < 0.01
assert sites["Outlet 2"]["rating"] == "Not suitable" and "too small" in sites["Outlet 2"]["flags"]
assert abs(a["invert_ft"] - INV) < 0.01 and abs(a["lift_ft"] - (a["full_ft"] - INV)) < 0.02
assert a["cost"] <= sites["Tile 1 B"]["cost"]
toes = {k[0]: f.geometry() for k, f in part.items() if k[1] == "Edge of the earthwork"}
for k, g in toes.items():
    for x, y in local(g):
        assert 249.9 < x < 4750.1 and 649.5 < y < 3650.1, (k, x, y)
    for m, h in toes.items():
        if k < m and (k.split()[:2] == m.split()[:2] or k.endswith("A") and m.endswith("A")):
            assert not g.intersects(h), (k, m)
for f in rows("inlets"):
    s = sites[f["site"]]
    assert abs(f.geometry().length() / FT - s["inlet_ft"]) < 1.0
    assert abs(f["lift_ft"] - s["lift_ft"]) < 0.01
east = [s for s in sites.values() if s["rating"] != "Not suitable" and "floods" in str(s["flags"])]
assert all("rock" in s["flags"] and s["liner"] == "likely" for s in east)
west = sites["Outlet 1 A"]
assert abs(west["awc_in_in"] - 0.22) < 0.001 and "seepage" not in west["flags"], west["flags"]
assert abs(a["awc_in_in"] - 0.18) < 0.001          # all on the eastern soil
assert all("uplift" in s["flags"] for s in (a, west))
with open(os.path.join(out_dir, "sites.csv")) as fh:
    print(fh.read())

print("Low bank, typed soil, set area, no land given")
n = len(queries)
run(NETWORK=net, SOIL=1, SIZE_AC=3.0, MAX_BANK=6.0, CHOICES=1, MAX_DIST=800.0)
assert len(queries) == n
s2, _ = check_shapes()
s = s2["Tile 1"]
assert abs(s["bank_ft"] - 6.0) < 0.02 and s["surplus_cuyd"] > 1000 and "left over" in s["flags"]
assert s["surface_ac"] == 3.0 and abs(s["awc_in_in"] - 0.2) < 1e-9
dist = math.dist(((list(rows("sites"))[0].geometry().asPoint().x() - X0) / FT,
                  (list(rows("sites"))[0].geometry().asPoint().y() - Y0) / FT), (OX, OY))
assert dist <= 801.0

print("No room")
small = layer("Polygon", "small", [("id", I)], [
    (QgsGeometry.fromRect(QgsRectangle(X(2300), Y(700), X(2700), Y(1100))), [1])])
run(NETWORK=net, LAND=small, SOIL=1)
assert [f["flags"] for f in rows("sites")] == ["no room inside the land that can be used"]
assert not rows("reservoirs")
run(NETWORK=net, OUTLETS=outlets, AREA_FIELD="acres", LAND=land, KEEP_OUT=stream)
print("all checks passed")
os._exit(0)
