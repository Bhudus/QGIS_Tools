# -*- coding: utf-8 -*-
"""Diagnosis and design tools."""
import numpy as np
from qgis.core import (
    QgsFeature, QgsFeatureSink, QgsFields, QgsProcessing,
    QgsProcessingException, QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFileDestination, QgsProcessingParameterRasterDestination,
    QgsProcessingParameterRasterLayer, QgsWkbTypes)

from ..core import engine
from .common import (
    ACRE, Alg, DIVERGE, FT, POND, UNIT, V_FACT, V_NAMES, YD3, bullets, dilate,
    field, geometries, limit, load, plain, maps, picture, style,
    style_elevation, table, warn, write_report)

GROUP = "2. Design"


class Upland(Alg):
    GROUP = GROUP

    def inputs(self):
        self.addParameter(QgsProcessingParameterRasterLayer(
            "DEM", "Elevation (DEM)"))
        self.addParameter(QgsProcessingParameterEnum(
            "VUNITS", "Elevation units of the DEM (USGS 3DEP is in metres)",
            V_NAMES, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "FIELD", "Field boundary (each polygon is a separate zone)",
            [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "OUTLETS", "Ditches or outlets that take the water (if empty, "
            "water may leave wherever the ground outside is lower)",
            [QgsProcessing.TypeVectorAnyGeometry], optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "LOCKED", "Areas to leave untouched, such as trees or buildings",
            [QgsProcessing.TypeVectorPolygon], optional=True))

    def read(self, p, context, feedback):
        f = V_FACT[self.parameterAsEnum(p, "VUNITS", context)]
        cell = self.parameterAsDouble(p, "CELL", context) * FT
        grid, z, zones, polys, blocked = load(
            self, p, context, feedback, "DEM", "FIELD", cell, f, "LOCKED")
        mask = zones > 0
        self.notes = []
        rng = float(np.nanmax(z[mask]) - np.nanmin(z[mask]))
        if rng > 60:
            self.note(feedback, "Elevation varies by %.0f ft across the field. "
                      "Check that the elevation units are right." % (rng / FT))
        self.fixed = None
        lines = geometries(self.parameterAsSource(p, "OUTLETS", context),
                           grid.crs, context)
        if lines:
            r = 1.0 * grid.res
            near = grid.burn([g.buffer(r, 4) for _, g in lines],
                             [1] * len(lines), True) > 0
            self.fixed = mask & near
            if not self.fixed.any():
                raise QgsProcessingException(
                    "The outlets do not touch the field. Draw them along or "
                    "inside the boundary (within one grid cell).")
        self.blocked = blocked
        outlets, floors, known = self.outlets(z, z, mask)
        if not known:
            self.note(feedback, "There is no elevation outside the field, so "
                      "water was allowed to leave along the whole edge. Add "
                      "an outlet layer or a larger DEM for a realistic check.")
        return grid, z, zones, polys, mask, outlets, floors, f

    def note(self, feedback, text):
        self.notes.append(text)
        warn(feedback, text)

    def outlets(self, z, surface, mask):
        """Outlet cells for `surface` with natural ground z around it."""
        if self.fixed is not None:
            return self.fixed, np.full(mask.shape, np.nan), True
        za = np.where(mask, surface, np.where(self.blocked, np.nan, z))
        out, floors, known = engine.open_edges(za, mask)
        if not known and self.blocked.any():
            keep = out & ~dilate(self.blocked)
            out = keep if keep.any() else out
        return out, floors, known


def drain_rows(s):
    return ["%s (%.1f%%)" % (UNIT.A(s["pond_area"]), s["pond_pct"]),
            UNIT.V(s["pond_volume"]), str(s["n_ponds"]),
            "%s (%.1f%%)" % (UNIT.A(s["slow_area"]), s["slow_pct"])]


class UplandDiagnose(Upland):
    NAME = "upland_diagnose"
    TITLE = "Find ponding and flat areas"
    HELP = (
        "Shows where water would stand on the field as it is now, before you "
        "design anything.\n\nPonding depth is how deep each low spot fills "
        "before it spills. It is based on the ground shape only: it does not "
        "model rainfall or infiltration.\n\nIgnore ponds shallower than your "
        "survey error. For many lidar DEMs that means roughly 0.3 ft; for "
        "RTK surveys about 0.1 ft.\n\nThe default grid cell is 32.8 ft "
        "(10 m). A smaller one, such as 10 ft, shows small wet spots.")

    def initAlgorithm(self, config=None):
        self.inputs()
        self.num("MIN_SLOPE", "Minimum slope for drainage (%)", 0.1, 0.01, 5)
        self.num("POND", "Ignore ponds shallower than (ft)", 0.1, 0.0)
        self.num("CELL", "Grid cell (ft; 32.8 ft = 10 m)", 32.8, 0.5)
        self.addParameter(QgsProcessingParameterRasterDestination(
            "DEPTH", "Ponding depth (ft)"))
        self.addParameter(QgsProcessingParameterFeatureSink(
            "PONDS", "Low spots"))
        self.addParameter(QgsProcessingParameterFileDestination(
            "REPORT", "Report", "HTML files (*.html)"))

    def processAlgorithm(self, p, context, feedback):
        grid, z, zones, polys, mask, out, floors, f = self.read(
            p, context, feedback)
        smin = self.parameterAsDouble(p, "MIN_SLOPE", context) / 100
        pond = self.parameterAsDouble(p, "POND", context) * FT
        s = engine.drainage_check(z, mask, out, grid.cell, smin, pond)
        path = self.parameterAsOutputLayer(p, "DEPTH", context)
        d = s["depth"] / FT
        grid.write(path, d, "Ponding depth, ft")
        top = max(s["pond_max"] / FT, 0.01)
        style(context, path, POND, top, 0.0)
        flds = QgsFields()
        for n, k in (("pond", "int"), ("depth_ft", "float"),
                     ("area_ac", "float"), ("vol_yd3", "float")):
            flds.append(field(n, k))
        sink, sid = self.parameterAsSink(
            p, "PONDS", context, flds, QgsWkbTypes.MultiPolygon, grid.crs)
        a = grid.cell ** 2
        for k, g in grid.polygons(s["labels"]).items():
            m = s["labels"] == k
            ft = QgsFeature(flds)
            g.convertToMultiType()
            ft.setGeometry(g)
            ft.setAttributes(plain([int(k), round(float(s["depth"][m].max() / FT), 3),
                              round(float(m.sum() * a / ACRE), 4),
                              round(float(s["depth"][m].sum() * a / YD3), 1)]))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
        del sink
        rows = list(zip(["Ponded area", "Water held", "Number of low spots",
                         "Flatter than %.2f%%" % (smin * 100)], drain_rows(s)))
        rows = [("Field area", UNIT.A(s["area"]))] + rows + [
            ("Deepest low spot", UNIT.H(s["pond_max"])),
            ("Longest flow path", UNIT.L(s["longest_path"]))]
        path2 = self.parameterAsFileOutput(p, "REPORT", context)
        write_report(path2, "Ponding and flat areas", table(rows)
                     + bullets(self.notes) + maps([(
                         "Ponding depth", picture(d, POND, top, mask, 600),
                         "Darkest blue = %.2f ft" % top)]))
        for r in rows:
            feedback.pushInfo("%s: %s" % r)
        return {"DEPTH": path, "PONDS": sid, "REPORT": path2,
                "PONDED_ACRES": s["pond_area"] / ACRE}


class UplandDesign(Upland):
    NAME = "upland_design"
    TITLE = "Design smoothing or leveling"
    HELP = (
        "Designs a surface that drains and compares two methods in the "
        "report.\n\n<b>Smoothing:</b> keeps the natural shape, takes out small "
        "highs and lows, then fills low spots and grades broad, shallow swales "
        "so every flow path falls at the minimum slope. It usually moves much "
        "less soil. A wider swale is easier to farm across but moves more.\n\n"
        "<b>Plane grading:</b> one uniform slope per polygon. Leave the slope "
        "and direction empty for the best fit.\n\nCut is negative and fill is "
        "positive. The cut:fill ratio allows for fill soil packing down; "
        "FAO gives 1.1 to 1.5 depending on the soil.\n\nThis tool does not "
        "size ditches or model erosion. NRCS practice standard 462 asks for "
        "grades and slope lengths to be set with NRCS erosion methods.\n\n"
        "The default grid cell is 32.8 ft (10 m). For the final design of a "
        "closely surveyed field, use a smaller one, such as 10 ft: it "
        "follows the ground better and usually gives more soil to move.")

    def initAlgorithm(self, config=None):
        self.inputs()
        self.addParameter(QgsProcessingParameterEnum(
            "METHOD", "Method to save (the report compares both)",
            ["Smoothing (follows the natural shape)", "Plane grading"],
            defaultValue=0))
        self.num("MIN_SLOPE", "Minimum slope for drainage (%)", 0.1, 0.01, 5)
        self.num("MAX_SLOPE", "Maximum slope (%)", 2.0, 0.01, 30)
        self.num("RATIO", "Cut:fill ratio", 1.25, 1.0, 2.0)
        self.num("MAX_CUT", "Deepest cut the topsoil allows (ft)", 0.5, 0.01)
        self.num("SMOOTH", "Smoothing: remove bumps shorter than about (ft)",
                 100, 0)
        self.num("SWALE", "Smoothing: spread swales and fills over about (ft)",
                 100, 0)
        self.num("PLANE_SLOPE", "Plane: fixed slope (%)", None, 0, 30, True)
        self.num("PLANE_DIR", "Plane: fixed downhill direction (degrees "
                 "clockwise from north)", None, 0, 360, True)
        self.num("EXTRA", "Extra soil needed for pads or roads (yd³)", 0, 0)
        self.num("COST", "Earthmoving cost ($ per yd³ of cut)", None, 0, None,
                 True)
        self.num("POND", "Ignore ponds shallower than (ft)", 0.1, 0.0)
        self.num("CELL", "Grid cell (ft; 32.8 ft = 10 m)", 32.8, 0.5)
        self.addParameter(QgsProcessingParameterRasterDestination(
            "DESIGN", "Design elevation (same units as the DEM)"))
        self.addParameter(QgsProcessingParameterRasterDestination(
            "CUTFILL", "Cut and fill (ft)"))
        self.addParameter(QgsProcessingParameterFeatureSink(
            "ZONES", "Zone summary"))
        self.addParameter(QgsProcessingParameterFileDestination(
            "REPORT", "Report", "HTML files (*.html)"))

    def processAlgorithm(self, p, context, feedback):
        grid, z, zones, polys, mask, out, floors, f = self.read(
            p, context, feedback)

        def N(n):
            return self.parameterAsDouble(p, n, context)
        smin, smax = N("MIN_SLOPE") / 100, N("MAX_SLOPE") / 100
        if smax < smin:
            raise QgsProcessingException("Maximum slope is below the minimum.")
        ratio, maxcut = N("RATIO"), N("MAX_CUT") * FT
        extra, pond = N("EXTRA") * YD3, N("POND") * FT
        ps, pd = self.val(p, "PLANE_SLOPE", context), \
            self.val(p, "PLANE_DIR", context)
        cost = self.val(p, "COST", context)
        cell = grid.cell

        # Smoothing works on the whole field, so water can cross zones.
        smooth, info = engine.smoothing_design(
            z, mask, out, floors, cell, smin, N("SMOOTH") * FT, ratio, extra,
            lambda t: feedback.setProgress(70 * t), N("SWALE") * FT)
        if info["groove"] > 0.03 and N("SWALE") > 0:
            self.note(feedback, "Smoothing left grooves up to %s deep that are "
                      "one grid cell wide. Look for them on the cut and fill "
                      "map; a wider swale setting may remove them."
                      % UNIT.H(info["groove"]))
        if feedback.isCanceled():
            return {}
        plane = np.full(z.shape, np.nan)
        planes = {}
        for i in np.unique(zones[mask]):
            m = zones == i
            d, s, az = engine.fit_plane(z, m, cell, smin, smax,
                                        None if ps is None else ps / 100, pd)
            d = d + engine.balance_offset(z, d, m, cell, ratio,
                                          extra * m.sum() / mask.sum())
            plane[m] = d[m]
            planes[int(i)] = (s, az)
        feedback.setProgress(80)

        before = engine.drainage_check(z, mask, out, cell, smin, pond)
        res = []
        for name, d in (("Smoothing", smooth), ("Plane grading", plane)):
            o, _, _ = self.outlets(z, d, mask)
            s = engine.drainage_check(d, mask, o, cell, smin, pond)
            cut, fill = engine.cut_fill(z, d, mask, cell)
            dz = np.where(mask, d - z, np.nan)
            deep = np.nansum(dz < -maxcut) * cell ** 2
            s.update(name=name, design=d, dz=dz, cut=cut, fill=fill, deep=deep,
                     max_cut=max(0.0, -float(np.nanmin(dz))),
                     max_fill=max(0.0, float(np.nanmax(dz))),
                     steep=float(np.nansum(engine.steepest_descent(
                         d, mask, cell) > smax * 1.001) * cell ** 2))
            res.append(s)
        pick = self.parameterAsEnum(p, "METHOD", context)
        s = res[pick]

        if not info["ratio_met"] and pick == 0:
            self.note(feedback, "Smoothing could not reach the cut:fill ratio "
                      "without cutting outlets below the ground outside. "
                      "Soil to bring in: about %s." % UNIT.V(max(
                          0, ratio * (info["fill"] + extra) - info["cut"])))
        if s["deep"] > 0.0005 * s["area"]:
            self.note(feedback, "%s would be cut deeper than %s. Stockpile and "
                      "replace topsoil there, use smaller zones, or lower the "
                      "minimum slope." % (UNIT.A(s["deep"]), UNIT.H(maxcut)))
        if s["steep"] > 0.0005 * s["area"]:
            self.note(feedback, "%s is steeper than %.2f%%. Check erosion there "
                      "with RUSLE2 or your NRCS office."
                      % (UNIT.A(s["steep"]), smax * 100))
        if s["pond_area"] > 0 or s["slow_pct"] > 1:
            self.note(feedback, "The chosen design still leaves %s ponded and "
                      "%.1f%% of the field flatter than the minimum slope. "
                      "%s" % (UNIT.A(s["pond_area"]), s["slow_pct"],
                              "Try smoothing, other zones, or another "
                              "direction." if pick else
                              "Check the outlets."))
        if pick == 1 and len(planes) > 1:
            big = 0.0
            for a, b in ((zones[:, :-1], zones[:, 1:]),
                         (zones[:-1], zones[1:])):
                da, db = (plane[:, :-1], plane[:, 1:]) if a.shape[1] < \
                    zones.shape[1] else (plane[:-1], plane[1:])
                m = (a > 0) & (b > 0) & (a != b)
                if m.any():
                    big = max(big, float(np.abs(da - db)[m].max()))
            if big > FT:
                self.note(feedback, "Neighboring zones differ by up to %s. NRCS "
                          "standard 462 calls for a permanent border when "
                          "the difference is over 1 ft." % UNIT.H(big))

        path = self.parameterAsOutputLayer(p, "DESIGN", context)
        grid.write(path, s["design"] / f, "Design elevation, DEM units")
        style_elevation(context, path, np.where(zones > 0, z, np.nan) / f)
        path2 = self.parameterAsOutputLayer(p, "CUTFILL", context)
        dz = s["dz"] / FT
        grid.write(path2, dz, "Cut (-) / fill (+), ft")
        top = max(limit(dz), 0.01)
        style(context, path2, DIVERGE, top)

        flds = QgsFields()
        for n, k in (("zone", "int"), ("area_ac", "float"),
                     ("cut_yd3", "float"), ("fill_yd3", "float"),
                     ("max_cut_ft", "float"), ("max_fill_ft", "float"),
                     ("slope_pct", "float"), ("downhill_deg", "float")):
            flds.append(field(n, k))
        sink, sid = self.parameterAsSink(
            p, "ZONES", context, flds, QgsWkbTypes.MultiPolygon, grid.crs)
        for i, (_, g) in enumerate(polys, 1):
            m = zones == i
            if not m.any():
                continue
            cut, fill = engine.cut_fill(z, s["design"], m, cell)
            ft = QgsFeature(flds)
            g.convertToMultiType()
            ft.setGeometry(g)
            ft.setAttributes(plain([
                i, round(float(m.sum() * cell ** 2 / ACRE), 3),
                round(cut / YD3, 1), round(fill / YD3, 1),
                round(max(0.0, -float(dz[m].min())), 3),
                round(max(0.0, float(dz[m].max())), 3)]
                + ([round(planes[i][0] * 100, 3), round(planes[i][1], 1)]
                   if pick else [None, None])))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
        del sink

        def ratio_text(q):
            t = q["fill"] + extra
            return "%.2f" % (q["cut"] / t) if t > 0 else "-"
        names = ["Ponded area", "Water held", "Low spots",
                 "Flatter than %.2f%%" % (smin * 100)]
        b, r0, r1 = drain_rows(before), drain_rows(res[0]), drain_rows(res[1])
        rows = [
            ["Cut", "-", UNIT.V(res[0]["cut"]), UNIT.V(res[1]["cut"])],
            ["Fill (without extra soil)", "-", UNIT.V(res[0]["fill"]),
             UNIT.V(res[1]["fill"])],
            ["Cut:fill ratio", "-", ratio_text(res[0]), ratio_text(res[1])],
            ["Cut per acre", "-"] + [
                "%.0f yd³/ac" % (q["cut"] / YD3 / (q["area"] / ACRE))
                for q in res],
            ["Deepest cut", "-", UNIT.H(res[0]["max_cut"]),
             UNIT.H(res[1]["max_cut"])],
            ["Deepest fill", "-", UNIT.H(res[0]["max_fill"]),
             UNIT.H(res[1]["max_fill"])],
            ["Area cut deeper than %s" % UNIT.H(maxcut), "-", UNIT.A(res[0]["deep"]),
             UNIT.A(res[1]["deep"])]]
        if cost is not None:
            rows.append(["Earthmoving cost", "-"] + [
                "${:,.0f}".format(q["cut"] / YD3 * cost) for q in res])
        rows += [[n, x, y, w] for n, x, y, w in zip(names, b, r0, r1)]
        good = s["pond_area"] == 0 and s["slow_pct"] <= 1
        t2 = max(before["pond_max"], s["pond_max"], 0.01) / FT
        body = (
            "<p><b>Saved design: %s. %s</b></p><p>Field area %s. Minimum slope "
            "%.2f%%. Target cut:fill ratio %.2f.</p>" % (
                s["name"], "Every part of the field drains."
                if good else "Some of the field still does not drain.",
                UNIT.A(s["area"]), smin * 100, ratio)
            + table(rows, ["", "Now", "Smoothing", "Plane grading"])
            + (bullets(self.notes) if self.notes else "")
            + maps([
                ("Cut and fill", picture(dz, DIVERGE, top, mask),
                 "Brown = cut, blue = fill, full color at %.2f ft" % top),
                ("Ponding now", picture(before["depth"] / FT, POND, t2, mask),
                 "Darkest blue = %.2f ft" % t2),
                ("Ponding after", picture(s["depth"] / FT, POND, t2, mask),
                 "Same scale")]))
        if pick:
            body += "<h3>Planes</h3>" + table(
                [[k, "%.3f%%" % (v[0] * 100), "%.0f°" % v[1]]
                 for k, v in planes.items()],
                ["Zone", "Slope", "Downhill direction"])
        path3 = self.parameterAsFileOutput(p, "REPORT", context)
        write_report(path3, "Upland surface drainage design", body)
        for r in rows:
            feedback.pushInfo(" | ".join(r))
        return {"DESIGN": path, "CUTFILL": path2, "ZONES": sid,
                "REPORT": path3, "CUT_YD3": s["cut"] / YD3,
                "FILL_YD3": s["fill"] / YD3,
                "PONDED_ACRES_AFTER": s["pond_area"] / ACRE}
