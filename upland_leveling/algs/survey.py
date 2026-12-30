# -*- coding: utf-8 -*-
"""Survey, stakeout and checking tools for this plugin's units."""
import numpy as np
from qgis.core import (
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature,
    QgsFeatureSink, QgsFields, QgsGeometry, QgsPointXY, QgsProcessing,
    QgsProcessingException, QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField, QgsProcessingParameterFileDestination,
    QgsProcessingParameterRasterDestination, QgsProcessingParameterRasterLayer,
    QgsWkbTypes)

from ..core import engine, natneigh_core, surfaces
from .common import (
    Alg, DIVERGE, Grid, POND, UNIT, V_FACT, V_NAMES, extent_of, field, geometries,
    limit, load, plain, maps, picture, style, style_elevation, table, warn, write_report)


class GridSurvey(Alg):
    NAME = "grid_survey"
    TITLE = "Turn survey points into a surface"
    GROUP = "1. Survey"
    HELP = (
        "Makes an elevation grid from RTK, total station or level points.\n\n"
        "<b>Local plane fit:</b> fits a sloping plane through the 12 nearest "
        "points, weighted by distance. Fast.\n<b>Natural neighbor:</b> "
        "honors every point and stays within the heights around it. Cells "
        "outside the outermost points are filled by local plane fit.\n"
        "<b>Minimum curvature:</b> the smoothest surface through the points. "
        "It can rise above or fall below them, and is slower. Tension above 0 "
        "limits that, but acts more strongly on finer grids.\n\n"
        "Point spacing usually matters more than the method. The optional "
        "'Disagreement between methods' map shows where the surface depends "
        "on the method: survey more points there.\n\n"
        "The log reports the expected error, found by leaving out a tenth of "
        "the points at a time and predicting them from the rest. It should be well under your grading "
        "tolerance, often about 0.1 ft.\n\nPoints that disagree "
        "sharply with their neighbors are saved as 'Points to check'. They "
        "are used unless you tick <b>Leave out points that disagree with "
        "their neighbors</b>. Each one is then checked again without the "
        "others, because one wrong point also makes the good points beside it "
        "look wrong. Points that still disagree are left out, and the 'used' "
        "column of 'Points to check' says no. Your survey layer is not "
        "changed.\n\n<b>Look at the points before you rely on this.</b> A "
        "correct shot in a small low spot, a ditch, or on a terrace or mound "
        "also disagrees with its neighbors. Leaving it out hides that "
        "feature, and water that would stand there.\n\nThe log also "
        "warns when one group of points sits at a different height from the "
        "rest, as happens when the benchmark changes between sessions.\n\nTake "
        "points past the field edge, along ditches, and on every visible "
        "high and low spot.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            "POINTS", "Survey points", [QgsProcessing.TypeVectorPoint]))
        self.addParameter(QgsProcessingParameterField(
            "Z", "Elevation field (empty = use the points' own Z)", None,
            "POINTS", QgsProcessingParameterField.Numeric, optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            "VUNITS", "Elevation units", V_NAMES, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "AREA", "Boundary", [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterEnum(
            "METHOD", "Method", surfaces.NAMES, defaultValue=0))
        self.num("TENSION", "Tension, for minimum curvature only (0 = none, "
                 "1 = most)", 0, 0, 1)
        self.num("CELL", "Grid cell (ft; 32.8 ft = 10 m)", 32.8, 0.5)
        self.addParameter(QgsProcessingParameterBoolean(
            "SKIP_ODD", "Leave out points that disagree with their neighbors",
            False))
        self.addParameter(QgsProcessingParameterRasterDestination(
            "DEM", "Surveyed surface (same units as the points)"))
        self.addParameter(QgsProcessingParameterFeatureSink(
            "CHECK", "Points to check"))
        self.addParameter(QgsProcessingParameterRasterDestination(
            "SPREAD", "Disagreement between methods (ft; slower)", None, True,
            False))

    @staticmethod
    def triangulate(x, y):
        """Delaunay triangles from SciPy, or from QGIS if SciPy is missing."""
        try:
            return natneigh_core.triangulate_scipy(x, y)
        except ImportError:
            pass
        except Exception:
            raise ValueError("Could not connect the points into triangles. "
                             "Do they all lie on one line?")
        xl, yl = x.tolist(), y.tolist()
        index = {q: i for i, q in enumerate(zip(xl, yl))}
        t = QgsGeometry.fromMultiPointXY([
            QgsPointXY(a, b) for a, b in zip(xl, yl)]).delaunayTriangulation(
                0.0, False)
        tris = []
        for g in t.asGeometryCollection():
            ring = (g.asPolygon() or [[]])[0]
            try:
                if len(ring) >= 4:
                    tris.append([index[(q.x(), q.y())] for q in ring[:3]])
            except KeyError:
                continue
        if not tris:
            raise ValueError("Could not connect the points into triangles. "
                             "Do they all lie on one line?")
        return np.array(tris, dtype=np.intp)

    def processAlgorithm(self, p, context, feedback):
        try:
            return self.grid(p, context, feedback)
        except (surfaces.mincurv_core.Canceled, natneigh_core.Canceled):
            return {}
        except ValueError as x:
            raise QgsProcessingException(str(x))

    def grid(self, p, context, feedback):
        src = self.parameterAsSource(p, "POINTS", context)
        crs = src.sourceCrs()
        polys = geometries(self.parameterAsSource(p, "AREA", context), crs,
                           context)
        if not polys:
            raise QgsProcessingException("The boundary layer has no polygons.")
        grid = Grid(crs, extent_of(polys), self.parameterAsDouble(
            p, "CELL", context) * UNIT.lf, 1)
        name = self.parameterAsString(p, "Z", context)
        seen = {}
        for ft in src.getFeatures():
            g = ft.geometry()
            if g.isNull():
                continue
            for v in g.vertices():
                z = ft[name] if name else v.z()
                try:
                    z = float(z)
                except (TypeError, ValueError):
                    continue
                if np.isfinite(z):
                    seen.setdefault((round(v.x(), 3), round(v.y(), 3)),
                                    []).append(z)
        if len(seen) < 6:
            raise QgsProcessingException(
                "At least 6 points with an elevation are needed (found %d)."
                % len(seen))
        x, y = np.array(list(seen)).T
        z = np.array([np.mean(v) for v in seen.values()])
        x, y = x - grid.x0, y - grid.y0
        inside = grid.burn([g for _, g in polys], [1] * len(polys), True) > 0
        f = V_FACT[self.parameterAsEnum(p, "VUNITS", context)]
        method = self.parameterAsEnum(p, "METHOD", context)
        tension = self.parameterAsDouble(p, "TENSION", context)
        area = sum(g.area() for _, g in polys)
        stop = feedback.isCanceled
        said = []
        # Odd points are judged the same way whichever method is chosen.
        e, bad, wrong = surfaces.odd_points(x, y, z, 0.005 / f)
        skip = self.parameterAsBool(p, "SKIP_ODD", context)
        every_point = x, y, z
        if skip:
            if len(z) - wrong.sum() < 6:
                raise QgsProcessingException(
                    "Fewer than 6 points would be left without those that "
                    "disagree with their neighbors.")
        else:
            wrong = np.zeros(len(z), bool)
        x, y, z = x[~wrong], y[~wrong], z[~wrong]

        def surface(m, lo, hi):
            a, filled = surfaces.make(
                m, x, y, z, 0.0, 0.0, grid.res, grid.nr, grid.nc, inside,
                tension, self.triangulate, cancelled=stop, log=said.append,
                progress=lambda t: feedback.setProgress(lo + (hi - lo) * t))
            if filled:
                feedback.pushInfo(
                    "%.1f%% of the area lies outside the survey points. "
                    "Local plane fit filled it." % (
                        100.0 * filled / inside.sum()))
            if m == surfaces.CURVATURE and said and "limit" in said[-1]:
                warn(feedback, "Minimum curvature stopped before it fully "
                     "settled. Try a larger grid cell.")
            return a
        spread = self.parameterAsOutputLayer(p, "SPREAD", context) \
            if p.get("SPREAD") else None
        a = surface(method, 0, 40)
        path = self.parameterAsOutputLayer(p, "DEM", context)
        grid.write(path, a, "Elevation, survey units")
        style_elevation(context, path, np.where(inside, a, np.nan))
        feedback.pushInfo("Method: %s%s" % (
            surfaces.NAMES[method], ", tension %g" % tension
            if method == surfaces.CURVATURE else ""))
        if spread:
            every = [a if m == method else surface(m, 40 + 10 * m, 50 + 10 * m)
                     for m in range(3)]
            d = f * (np.max(every, 0) - np.min(every, 0)) / UNIT.hf
            grid.write(spread, d, "Highest minus lowest of 3 methods, ft")
            style(context, spread, POND, max(limit(d), 0.05))
            v = d[inside]
            feedback.pushInfo(
                "The three methods differ by %.2f ft on average, and by more "
                "than 0.1 ft on %.0f%% of the area." % (
                    v.mean(), 100 * (v > 0.1).mean()))
        q = surfaces.left_out_error(
            method, x, y, z, np.sqrt(area / len(z)), tension,
            self.triangulate, cancelled=stop,
            progress=lambda t: feedback.setProgress(70 + 30 * t))
        if stop():
            return {}
        q = q[np.isfinite(q)]
        rms = float(np.sqrt(np.mean(q ** 2)))
        mad = float(np.median(np.abs(q)))
        used = len(z)
        x, y, z = every_point
        flds = QgsFields()
        for n in ("elev", "differs_by"):
            flds.append(field(n, "float"))
        flds.append(field("used", "str"))
        sink, sid = self.parameterAsSink(
            p, "CHECK", context, flds, QgsWkbTypes.Point, crs)
        for i in np.flatnonzero(bad):
            ft = QgsFeature(flds)
            ft.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(
                float(x[i] + grid.x0), float(y[i] + grid.y0))))
            ft.setAttributes(plain([
                float(z[i]), round(float(e[i]), 3),
                "no" if wrong[i] else "yes"]))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
        del sink
        jump = engine.find_height_jump(x, y, z)
        if jump:
            warn(feedback, "HEIGHT JUMP: %d points at or below %.2f sit about "
                 "%.2f lower than the points beside them. This usually means "
                 "two survey sessions used different benchmark heights. The "
                 "surface is wrong until those heights are corrected. Find "
                 "the true difference from a benchmark measured in both "
                 "sessions." % jump[:3])
        area *= grid.k ** 2
        feedback.pushInfo(
            "%d points used, about %.1f per acre. Expected error between points: "
            "%.3f typical, %.3f RMS (survey units)."
            % (used, used / (area / UNIT.af), mad, rms))
        if skip:
            n = int(wrong.sum())
            back = int((bad & ~wrong).sum())
            feedback.pushInfo(
                "Points left out: %d. They are in the 'Points to check' "
                "layer with 'no' under 'used'.%s" % (
                    n, "" if not back else " Points that disagreed only "
                    "because of a wrong neighbor, and were used: %d." % back)
                if n else "No points were left out: none disagree with "
                "their neighbors once checked again.")
            if n:
                warn(feedback, "Check the points left out: a correct shot in a "
                     "small low spot or on a high spot also disagrees with "
                     "its neighbors. The expected error does not count them.")
            if n > 0.05 * len(z):
                warn(feedback, "%.0f%% of the points were left out. That is a "
                     "lot for survey mistakes. They may be terraces, ditches or "
                     "a session with a different benchmark height. Look at "
                     "them before you use this surface." % (100.0 * n / len(z)))
        elif bad.any():
            warn(feedback, "%d point(s) disagree with their neighbors. Check "
                 "the 'Points to check' layer. To leave out the wrong ones, "
                 "tick 'Leave out points that disagree with their "
                 "neighbors'." % bad.sum())
        out = {"DEM": path, "CHECK": sid, "RMSE": rms, "TYPICAL_ERROR": mad,
               "LEFT_OUT": int(wrong.sum())}
        if spread:
            out["SPREAD"] = spread
        return out


class Stakeout(Alg):
    NAME = "stakeout"
    TITLE = "Make stakeout points"
    GROUP = "3. Field work"
    HELP = (
        "Makes a grid of points with the ground level, design level and the "
        "cut or fill at each one, for stakes or for a GNSS rover. Save the "
        "output as CSV to load it on a controller or phone; longitude and "
        "latitude are included.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(
            "DEM", "Ground elevation"))
        self.addParameter(QgsProcessingParameterRasterLayer(
            "DESIGN", "Design elevation"))
        self.addParameter(QgsProcessingParameterEnum(
            "VUNITS", "Elevation units of both", V_NAMES, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "AREA", "Field boundary", [QgsProcessing.TypeVectorPolygon]))
        self.num("SPACING", "Stake spacing (ft)", 100, 1)
        self.addParameter(QgsProcessingParameterFeatureSink(
            "STAKES", "Stakeout points"))

    def processAlgorithm(self, p, context, feedback):
        f = V_FACT[self.parameterAsEnum(p, "VUNITS", context)]
        u = UNIT
        gap = self.parameterAsDouble(p, "SPACING", context) * u.lf
        design = self.parameterAsRasterLayer(p, "DESIGN", context)
        cell = min(gap, design.rasterUnitsPerPixelX() * Grid(
            design.crs(), design.extent(), 1e5).k)
        grid, z, zones, polys, _ = load(
            self, p, context, feedback, "DESIGN", "AREA", cell, f)
        dem = self.parameterAsRasterLayer(p, "DEM", context)
        g0 = grid.sample(dem, f)
        n = max(1, int(round(gap / cell)))
        flds = QgsFields()
        for a, k in (("stake", "str"), ("area_no", "int"),
                     ("ground", "float"), ("design", "float"),
                     ("change_" + u.h, "float"), ("label", "str"),
                     ("lon", "float"), ("lat", "float")):
            flds.append(field(a, k))
        sink, sid = self.parameterAsSink(
            p, "STAKES", context, flds, QgsWkbTypes.Point, grid.crs)
        ll = QgsCoordinateTransform(
            grid.crs, QgsCoordinateReferenceSystem("EPSG:4326"),
            context.transformContext())
        count = 0
        for a, r in enumerate(range(3 + n // 2, grid.nr, n), 1):
            for b, c in enumerate(range(3 + n // 2, grid.nc, n), 1):
                if zones[r, c] == 0 or not np.isfinite(g0[r, c]):
                    continue
                d = float(z[r, c] - g0[r, c])
                t = u.H(abs(d))
                lab = "OK" if abs(d) < 0.5 * u.hf * 10 ** -u.hd else (
                    "FILL " if d > 0 else "CUT ") + t
                pt = QgsPointXY(*grid.centre(r, c))
                w = ll.transform(pt)
                ft = QgsFeature(flds)
                ft.setGeometry(QgsGeometry.fromPointXY(pt))
                ft.setAttributes(plain([
                    "%d-%d" % (a, b), int(zones[r, c]),
                    round(float(g0[r, c] / f), 3), round(float(z[r, c] / f), 3),
                    round(d / u.hf, u.hd), lab, round(w.x(), 7),
                    round(w.y(), 7)]))
                sink.addFeature(ft, QgsFeatureSink.FastInsert)
                count += 1
        del sink
        if not count:
            warn(feedback, "No stakes fell inside the area. Use a smaller "
                 "spacing.")
        feedback.pushInfo("%d stakes" % count)
        return {"STAKES": sid, "COUNT": count}


class CheckFinished(Alg):
    NAME = "check_finished"
    TITLE = "Check finished work against the design"
    GROUP = "3. Field work"
    HELP = (
        "Compares a survey taken after the earthwork with the design.\n\nAn "
        "area passes when at least 90% of it is within the tolerance and 99% is "
        "within twice the tolerance, so that a small unfinished low spot still "
        "shows up. After checking heights, run 'Find ponding and flat areas' "
        "on the new survey to confirm that the field drains.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(
            "BUILT", "Elevation after the work"))
        self.addParameter(QgsProcessingParameterRasterLayer(
            "DESIGN", "Design elevation"))
        self.addParameter(QgsProcessingParameterEnum(
            "VUNITS", "Elevation units of both", V_NAMES, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "AREA", "Field boundary", [QgsProcessing.TypeVectorPolygon]))
        self.num("TOL", "Tolerance, plus or minus (ft)", 0.1, 0.001)
        self.addParameter(QgsProcessingParameterRasterDestination(
            "DIFF", "Height error"))
        self.addParameter(QgsProcessingParameterFeatureSink(
            "OUT", "Checked areas"))
        self.addParameter(QgsProcessingParameterFileDestination(
            "REPORT", "Report", "HTML files (*.html)"))

    def processAlgorithm(self, p, context, feedback):
        f = V_FACT[self.parameterAsEnum(p, "VUNITS", context)]
        u = UNIT
        tol = self.parameterAsDouble(p, "TOL", context) * u.hf
        design = self.parameterAsRasterLayer(p, "DESIGN", context)
        cell = design.rasterUnitsPerPixelX() * Grid(
            design.crs(), design.extent(), 1e5).k
        grid, z, zones, polys, _ = load(
            self, p, context, feedback, "DESIGN", "AREA", cell, f)
        b = grid.sample(self.parameterAsRasterLayer(p, "BUILT", context), f)
        e = np.where(zones > 0, b - z, np.nan)
        if not np.isfinite(e).any():
            raise QgsProcessingException("The layers do not overlap.")
        flds = QgsFields()
        for n, k in (("area_no", "int"), ("mean_" + u.h, "float"),
                     ("rms_" + u.h, "float"), ("diff_" + u.h, "float"),
                     ("within_pct", "float"), ("result", "str")):
            flds.append(field(n, k))
        sink, sid = self.parameterAsSink(
            p, "OUT", context, flds, QgsWkbTypes.MultiPolygon, grid.crs)
        rows, fails = [], 0
        for i, (_, g) in enumerate(polys, 1):
            v = e[(zones == i) & np.isfinite(e)]
            if not v.size:
                continue
            pct = 100.0 * float((np.abs(v) <= tol).mean())
            ok = pct >= 90 and np.percentile(np.abs(v), 99) <= 2 * tol
            fails += not ok
            r = [i, round(float(v.mean()) / u.hf, 3),
                 round(float(np.sqrt((v ** 2).mean())) / u.hf, 3),
                 round(float(np.percentile(v, 95) - np.percentile(v, 5))
                       / u.hf, 3), round(pct, 1), "pass" if ok else "rework"]
            g.convertToMultiType()
            ft = QgsFeature(flds)
            ft.setGeometry(g)
            ft.setAttributes(plain(r))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
            rows.append(r)
        del sink
        path = self.parameterAsOutputLayer(p, "DIFF", context)
        d = e / u.hf
        grid.write(path, d, "Built minus design, " + u.h)
        top = max(limit(d), 1e-3)
        style(context, path, DIVERGE, top)
        path2 = self.parameterAsFileOutput(p, "REPORT", context)
        write_report(
            path2, "Finished work check",
            "<p><b>%d of %d areas pass</b> (90%% within ±%s, 99%% within twice that).</p>" % (
                len(rows) - fails, len(rows), u.H(tol))
            + table(rows, ["Area", "Average error (%s)" % u.h,
                           "RMS error (%s)" % u.h,
                           "Spread of error (%s)" % u.h,
                           "Within tolerance (%)", "Result"])
            + maps([("Height error", picture(
                d, DIVERGE, top, np.isfinite(d), 600),
                "Brown = too low, blue = too high, full color at %.2f %s"
                % (top, u.h))]))
        feedback.pushInfo("%d of %d areas pass" % (len(rows) - fails, len(rows)))
        return {"DIFF": path, "OUT": sid, "REPORT": path2, "FAILED": fails}
