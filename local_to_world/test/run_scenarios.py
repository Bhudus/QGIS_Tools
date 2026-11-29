"""Run local_to_world's processAlgorithm end to end on the fake QGIS classes."""
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_qgis as F  # noqa: E402

F.install()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from local_to_world import algorithm as A  # noqa: E402
from local_to_world import core as C  # noqa: E402

US = C.UNITS["us_ft"]
SPF = F.QgsCoordinateReferenceSystem("EPSG:3435", mpu=US)             # State Plane, US ft
UTM = F.QgsCoordinateReferenceSystem("EPSG:26916", mpu=1.0)           # UTM, metres
WGS = F.QgsCoordinateReferenceSystem("EPSG:4326", geographic=True)
NOCRS = F.QgsCoordinateReferenceSystem("")

# the truth: local US ft, origin 5000/5000 at State Plane (1_050_000, 1_250_000) US ft,
# local north at azimuth 12.5, ground-to-grid = the fake projection factor
TRUTH = C.from_reference(5000, 5000, 1_050_000.0, 1_250_000.0, 12.5, 1.0, F.GRID_K)
ZSHIFT_FT = 612.34                 # world elevation = local + this (US ft)

SURVEY = [("1", 5000.0, 5000.0, 100.0, "CP1 IRON PIN"), ("2", 5400.0, 5050.0, 101.2, "CP2"),
          ("3", 5350.0, 5800.0, 98.4, "CP3 CULVERT"), ("4", 4800.0, 5600.0, 99.0, "CP4"),
          ("5", 5100.0, 5300.0, 99.7, "TILE OUTLET"), ("6", 4950.0, 5900.0, 97.9, "FENCE")]


def survey_text():
    return "Point,Northing,Easting,Elevation,Desc\n" + "\n".join(
        "{},{:.3f},{:.3f},{:.3f},{}".format(*r) for r in SURVEY) + "\n"


def control_layer(ids, crs=SPF, noise=None, with_z=True, local_fields=False, z_factor=1.0):
    fields = F.QgsFields([F.QgsField("PT"), F.QgsField("ELEV"), F.QgsField("LN"),
                          F.QgsField("LE")])
    feats = []
    for k, (pid, n, e, z, _) in enumerate(SURVEY):
        if pid not in ids:
            continue
        x, y = (float(v) for v in TRUTH.apply(e, n))
        if noise and pid in noise:
            x += noise[pid][0]
            y += noise[pid][1]
        mx, my = x * US, y * US
        if crs.isGeographic():
            px, py = F._ll_from_m(mx, my)
        else:
            px, py = mx / crs._mpu, my / crs._mpu
        f = F.QgsFeature(fields, fid=k)
        f.setGeometry(F.QgsGeometry.fromPointXY(F.QgsPointXY(px, py)))
        f.setAttributes([pid, (z + ZSHIFT_FT) * z_factor if with_z else None,
                         n if local_fields else None, e if local_fields else None])
        feats.append(f)
    return F.FakeSource(crs, "Point", fields, feats)


def run(params):
    alg = A.LocalToWorldAlgorithm()
    alg.initAlgorithm()
    fb = F.Feedback()
    p = {"OUTPUT": "out", "CONTROL_OUTPUT": "ctl", "OUTPUT_CRS": SPF}
    p.update(params)
    out = alg.processAlgorithm(p, F.Context(), fb)
    return alg, out, fb


def err_ft(alg, crs=SPF):
    """Largest horizontal error of the output points against the truth, in US ft."""
    worst = 0.0
    feats = alg.sinks["OUTPUT"].features
    by = {r[0]: r for r in SURVEY}
    for f in feats:
        pid = f["POINT"]
        _, n, e, _, _ = by[pid]
        tx, ty = (float(v) for v in TRUTH.apply(e, n))
        v = f.geometry().vertexAt(0)
        x, y = v.x() * crs._mpu / US, v.y() * crs._mpu / US
        worst = max(worst, math.hypot(x - tx, y - ty))
    return worst


def write_survey():
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w") as fh:
        fh.write(survey_text())
    return path


def main():
    path = write_survey()
    base = {"SOURCE": 0, "POINT_FILE": path, "ORDER": 0, "LOCAL_UNITS": 0}
    ids4 = {"1", "2", "3", "4"}

    # 1 control by point number, scale held at 1: off only by the 40 ppm ground/grid
    alg, out, fb = run(dict(base, METHOD=0, CONTROL=control_layer(ids4), CONTROL_ID="PT"))
    e = err_ft(alg)
    print("1 control, scale 1:          max error {:.4f} ft".format(e))
    assert e < 0.05

    # 2 scale solved: exact
    alg, out, fb = run(dict(base, METHOD=0, CONTROL=control_layer(ids4), CONTROL_ID="PT",
                            SCALE_MODE=3))
    e = err_ft(alg)
    print("2 control, scale solved:     max error {:.6f} ft".format(e))
    assert e < 1e-5, fb.info

    # 3 ground to grid (fake projection factor): exact, control in lat/long
    alg, out, fb = run(dict(base, METHOD=0, CONTROL=control_layer(ids4, crs=WGS),
                            CONTROL_ID="PT", SCALE_MODE=1))
    e = err_ft(alg)
    print("3 ground to grid, GPS ll:    max error {:.6f} ft".format(e))
    assert e < 1e-4, e
    assert any("Combined scale factor" in s for s in fb.info)

    # 4 one reference point typed as lat/long, rotation as d m s, ground to grid
    x0, y0 = (v * US for v in TRUTH.apply(5000, 5000))
    lon, lat = F._ll_from_m(x0, y0)
    alg, out, fb = run(dict(base, METHOD=1, REF_ID="1", REF_WORLD=(lon, lat, WGS),
                            ROTATION="12 30 00", SCALE_MODE=1, Z_MODE=2,
                            REF_WORLD_Z=100.0 + ZSHIFT_FT))
    e = err_ft(alg)
    print("4 one point (lat/long):      max error {:.6f} ft".format(e))
    assert e < 1e-4
    z = [f["ELEV"] for f in alg.sinks["OUTPUT"].features]
    assert abs(z[1] - (101.2 + ZSHIFT_FT)) < 1e-9

    # 5 elevation from the control Z field, output elevations in metres
    alg, out, fb = run(dict(base, METHOD=0, CONTROL=control_layer(ids4, z_factor=US),
                            CONTROL_ID="PT", SCALE_MODE=3, Z_MODE=2, CONTROL_Z="ELEV",
                            Z_UNITS=1))
    z = alg.sinks["OUTPUT"].features[2]["ELEV"]
    print("5 elevation from control, m: {:.4f} m (expect {:.4f})".format(
        z, (98.4 + ZSHIFT_FT) * US))
    assert abs(z - (98.4 + ZSHIFT_FT) * US) < 1e-6

    # 6 DEM in metres on UTM, survey shots 0.1 ft above ground except one 3 ft off
    def dem(x, y):
        best = None
        for pid, n, e_, z_, _ in SURVEY:
            tx, ty = (v * US for v in TRUTH.apply(e_, n))
            if math.hypot(tx - x, ty - y) < 1.0:
                off = 3.0 if pid == "6" else -0.1
                best = (z_ + ZSHIFT_FT + off) * US
        return best
    alg, out, fb = run(dict(base, METHOD=0, CONTROL=control_layer(ids4), CONTROL_ID="PT",
                            SCALE_MODE=3, Z_MODE=3, DEM=F.FakeRaster(UTM, dem), DEM_UNITS=0))
    z = alg.sinks["OUTPUT"].features[0]["ELEV"]
    print("6 DEM shift (median):        CP1 elev {:.3f} ft (expect {:.3f})".format(
        z, 100.0 + ZSHIFT_FT - 0.1))
    assert abs(z - (100.0 + ZSHIFT_FT - 0.1)) < 1e-6

    # 7 a bad control point is flagged in the check layer
    noise = {"1": (0.02, -0.01), "2": (-0.01, 0.02), "3": (0.0, 0.01), "4": (0.01, 0.0),
             "5": (4.0, 2.0), "6": (-0.02, 0.0)}
    alg, out, fb = run(dict(base, METHOD=0,
                            CONTROL=control_layer({r[0] for r in SURVEY}, noise=noise),
                            CONTROL_ID="PT", SCALE_MODE=3))
    st = {f["POINT"]: (f["STATUS"], f["LEFT_OUT"]) for f in alg.sinks["CONTROL_OUTPUT"].features}
    print("7 bad control point:         ", {k: v[0] for k, v in st.items()},
          "left-out error of 5: {:.2f} ft".format(st["5"][1]))
    assert st["5"][0] == "Check" and all(st[k][0] == "OK" for k in st if k != "5")

    # 8 control carrying local coordinates (no point numbers), metric output, US ft local
    alg, out, fb = run(dict(base, METHOD=0, OUTPUT_CRS=UTM,
                            CONTROL=control_layer(ids4, local_fields=True),
                            CONTROL_N="LN", CONTROL_E="LE", SCALE_MODE=3))
    e = err_ft(alg, UTM)
    print("8 local-coord fields, UTM:   max error {:.6f} ft".format(e))
    assert e < 1e-4

    # 9 layer input (3D line in local coordinates, e.g. from a DXF) and point file out
    fields = F.QgsFields([F.QgsField("LAYER")])
    line = F.QgsFeature(fields, fid=1)
    line.setGeometry(F.QgsGeometry.fromPolyline([F.QgsPoint(5000, 5000, 100),
                                                 F.QgsPoint(5800, 5350, 98.4)]))
    line.setAttributes(["TILE"])
    lay = F.FakeSource(NOCRS, "LineStringZ", fields, [line])
    alg, out, fb = run({"SOURCE": 1, "LAYER": lay, "LOCAL_UNITS": 0, "METHOD": 0,
                        "CONTROL": control_layer(ids4, local_fields=True),
                        "CONTROL_N": "LN", "CONTROL_E": "LE", "SCALE_MODE": 3,
                        "Z_MODE": 1, "Z_SHIFT": ZSHIFT_FT})
    g = alg.sinks["OUTPUT"].features[0].geometry()
    tx, ty = (float(v) for v in TRUTH.apply(5800, 5350))
    v = g.vertexAt(1)
    print("9 3D line layer:             vertex error {:.6f} ft, z {:.2f}".format(
        math.hypot(v.x() - tx, v.y() - ty), v.z()))
    assert math.hypot(v.x() - tx, v.y() - ty) < 1e-5 and abs(v.z() - (98.4 + ZSHIFT_FT)) < 1e-9

    # 10 world point file in the same column order, and an error message for one point
    outcsv = tempfile.mktemp(suffix=".csv")
    alg, out, fb = run(dict(base, METHOD=0, CONTROL=control_layer(ids4), CONTROL_ID="PT",
                            SCALE_MODE=3, POINT_FILE_OUTPUT=outcsv))
    lines = open(outcsv).read().splitlines()
    print("10 point file:               ", lines[0])
    assert lines[0].startswith("1,1250000.000,1050000.000,100.000,CP1 IRON PIN")
    try:
        run(dict(base, METHOD=0, CONTROL=control_layer({"1"}), CONTROL_ID="PT"))
    except F.QgsProcessingException as ex:
        print("11 one control point:         error:", ex)
    else:
        raise AssertionError("expected an error")
    # 12 the flagged point left out: the fit comes back to the truth
    alg, out, fb = run(dict(base, METHOD=0,
                            CONTROL=control_layer({r[0] for r in SURVEY}, noise=noise),
                            CONTROL_ID="PT", SCALE_MODE=3, DROP_FLAGGED=True))
    st = {f["POINT"]: f["STATUS"] for f in alg.sinks["CONTROL_OUTPUT"].features}
    e = err_ft(alg)
    print("12 flagged point left out:   ", st["5"], "max error {:.3f} ft".format(e))
    assert st["5"] == "Left out" and e < 0.05
    print("\nLog of run 12:")
    print("\n".join("   " + s for s in fb.info + fb.errors))
    print("\nall scenarios passed")


if __name__ == "__main__":
    main()
