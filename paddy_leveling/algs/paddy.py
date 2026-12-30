# -*- coding: utf-8 -*-
"""Plot layout and leveling tools."""
import numpy as np
from qgis.core import (
    QgsFeature, QgsFeatureSink, QgsFields, QgsGeometry, QgsProcessing,
    QgsProcessingException, QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource, QgsProcessingParameterFileDestination,
    QgsProcessingParameterRasterDestination, QgsProcessingParameterRasterLayer,
    QgsWkbTypes)

from ..core import engine
from .common import (
    Alg, DIVERGE, UNIT, V_FACT, V_NAMES, bullets, field, geometries, limit, load, plain,
    maps, picture, read_canals, style, style_elevation, table, warn,
    write_report)

GROUP = "2. Design"
IDEAL, MOST = 0.05, 0.10      # JICA/MAFFS height difference inside a plot


def rating(r):
    return "Good" if r <= IDEAL else "Acceptable" if r <= MOST else "Uneven"


class PaddyLayout(Alg):
    NAME = "paddy_layout"
    TITLE = "Lay out plots along the contour"
    GROUP = GROUP
    HELP = (
        "Suggests bund lines and plots for an inland valley swamp or other "
        "lowland.\n\nBunds follow the contour, as the JICA/Ministry of "
        "Agriculture rice package advises, so less soil is moved and subsoil "
        "stays out of the topsoil. A larger height step gives fewer, wider "
        "plots but deeper cuts: the deepest cut is about half the step.\n\n"
        "Treat the result as a first sketch. Walk the site, adjust the lines "
        "with the farmers, then run 'Level the plots'. If plots already "
        "exist, digitize them and skip this tool.\n\nThis needs a real survey. "
        "Satellite elevation models are far too coarse.\n\nThe default grid "
        "cell, 10 m, suits a first look. For the final layout use 1 m: many "
        "plots are only 15 to 30 m wide, and 10 m gives rough edges.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(
            "DEM", "Ground elevation (from your survey)"))
        self.addParameter(QgsProcessingParameterEnum(
            "VUNITS", "Elevation units", V_NAMES, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "AREA", "Area to develop", [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "DRAINS", "Canals (your own lines, or the output of 'Add field "
            "canals at intervals')",
            [QgsProcessing.TypeVectorLine], optional=True))
        self.num("DRAIN_WIDTH", "Strip to keep free for each canal, where the "
                 "layer does not give one (m)", 2, 0)
        self.num("STEP", "Height step between bunds (cm)", 15, 2, 200)
        self.num("MAX_PLOT", "Largest plot (m²)", 1000, 20)
        self.num("MIN_PLOT", "Smallest plot (m²)", 100, 1)
        self.num("CELL", "Grid cell (m)", 10, 0.1)
        self.addParameter(QgsProcessingParameterFeatureSink("PLOTS", "Plots"))
        self.addParameter(QgsProcessingParameterFeatureSink(
            "BUNDS", "Bund lines"))

    @staticmethod
    def join_slivers(cells, least):
        """Join undersized pieces to the neighbour with the longest border."""
        cells = sorted(cells, key=lambda g: g.area())
        kept = []
        while cells:
            g = cells.pop(0)
            if g.area() >= least:
                return kept + [g] + cells
            best, size = None, 0.0
            for i, o in enumerate(cells):
                if not o.boundingBox().intersects(g.boundingBox()):
                    continue
                t = g.intersection(o)
                if t.length() > size:
                    best, size = i, t.length()
            if best is None:
                if g.area() > 0.3 * least:
                    kept.append(g)   # stands alone, for example by a canal
                continue
            u = cells.pop(best).combine(g)
            if u.isMultipart():
                u = max(u.asGeometryCollection(), key=lambda t: t.area())
            cells.append(u)
            cells.sort(key=lambda t: t.area())
        return kept

    def processAlgorithm(self, p, context, feedback):
        f = V_FACT[self.parameterAsEnum(p, "VUNITS", context)]

        def N(n):
            return self.parameterAsDouble(p, n, context)
        if N("MIN_PLOT") > 0.5 * N("MAX_PLOT"):
            raise QgsProcessingException(
                "The smallest plot must be at most half the largest plot.")
        grid, z, zones, polys, _ = load(
            self, p, context, feedback, "DEM", "AREA", N("CELL"), f)
        mask = zones > 0
        strips, centres = [], []
        for q in read_canals(self.parameterAsSource(p, "DRAINS", context),
                             grid.crs, context):
            w = N("DRAIN_WIDTH") if q["strip"] is None else q["strip"]
            if w > 0:
                strips.append(q["geom"].buffer(0.5 * w / grid.k, 4))
                centres.append(q["geom"])
        if strips:
            # The centre line keeps a narrow strip unbroken on a coarse grid.
            ones = [1] * len(strips)
            mask &= (grid.burn(strips, ones) == 0) & (
                grid.burn(centres, ones, True) == 0)
            if not mask.any():
                raise QgsProcessingException(
                    "The canals leave no room for plots. Use a wider spacing.")
        lab = engine.plot_layout(z, mask, grid.cell, N("STEP") / 100,
                                 N("MAX_PLOT"), N("MIN_PLOT"))
        feedback.setProgress(60)
        # Smooth the shared boundaries once, so neighbours still fit together.
        outl = [g.convertToType(QgsWkbTypes.LineGeometry, True)
                for g in grid.polygons(lab).values()]
        net = QgsGeometry.unaryUnion(outl).mergeLines()
        arcs = [a.simplify(1.2 * grid.res) for a in net.asGeometryCollection()]
        net = QgsGeometry.unaryUnion([a for a in arcs if not a.isEmpty()])
        cells = QgsGeometry.polygonize(
            net.asGeometryCollection()).asGeometryCollection()
        # Drop canal strips and outside gaps before joining small pieces.
        burned = grid.burn(cells, range(1, len(cells) + 1))
        n = len(cells) + 1
        share = np.bincount(burned.ravel(), (lab > 0).ravel(), n) / \
            np.maximum(np.bincount(burned.ravel(), minlength=n), 1)
        cells = [g for i, g in enumerate(cells, 1) if share[i] >= 0.5]
        cells = self.join_slivers(cells, 0.8 * N("MIN_PLOT") / grid.k ** 2)
        net = QgsGeometry.unaryUnion([c.convertToType(
            QgsWkbTypes.LineGeometry, True) for c in cells])

        flds = QgsFields()
        for n, k in (("plot", "int"), ("area_m2", "float"),
                     ("diff_cm", "float"), ("ground_m", "float")):
            flds.append(field(n, k))
        sink, sid = self.parameterAsSink(
            p, "PLOTS", context, flds, QgsWkbTypes.Polygon, grid.crs)
        burned = grid.burn(cells, range(1, len(cells) + 1))
        n, areas, diffs = 0, [], []
        for i, g in enumerate(cells, 1):
            m = burned == i
            if not m.any() or (lab[m] > 0).mean() < 0.5:
                continue            # canal strip or an outside gap
            v = z[m & mask]
            n += 1
            diffs.append(float(np.percentile(v, 95) - np.percentile(v, 5)))
            areas.append(g.area() * grid.k ** 2)
            ft = QgsFeature(flds)
            ft.setGeometry(g)
            ft.setAttributes(plain([n, round(areas[-1], 1),
                              round(diffs[-1] * 100, 1),
                              round(float(v.mean()), 3)]))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
        del sink
        if not n:
            raise QgsProcessingException("No plots fit. Reduce the smallest "
                                         "plot size or the grid cell.")
        bf = QgsFields()
        bf.append(field("length_m", "float"))
        sink, bid = self.parameterAsSink(
            p, "BUNDS", context, bf, QgsWkbTypes.LineString, grid.crs)
        tot = 0.0
        for a in net.mergeLines().asGeometryCollection():
            ft = QgsFeature(bf)
            ft.setGeometry(a)
            L = a.length() * grid.k
            tot += L
            ft.setAttributes(plain([round(L, 1)]))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
        del sink
        feedback.pushInfo(
            "%d plots, %.0f to %.0f m² (average %.0f). Bunds: %.0f m. Height "
            "difference inside plots before leveling: average %.0f cm, worst "
            "%.0f cm." % (n, min(areas), max(areas), np.mean(areas), tot,
                          100 * np.mean(diffs), 100 * max(diffs)))
        return {"PLOTS": sid, "BUNDS": bid, "N_PLOTS": n, "BUND_M": tot}


class PaddyLevel(Alg):
    NAME = "paddy_level"
    TITLE = "Level the plots and size the bunds"
    GROUP = GROUP
    HELP = (
        "Finds the flat level for each plot that balances digging and "
        "filling, including the soil for its bunds, and checks that water "
        "can drain from plot to plot down to the canal.\n\nThe JICA/Ministry "
        "of Agriculture rice package for Sierra Leone asks for a height "
        "difference inside a plot of 5 cm or less, and 10 cm at most.\n\n"
        "Cut is negative and fill is positive, in centimetres. Bund size, soil "
        "ratio and work rate are starting values: change them to suit the "
        "soil and the crew.\n\nThe canal is assumed to be low enough to take "
        "water from every plot beside it. Check this on site.\n\nLines from "
        "'Add field canals at intervals' carry their own levels. With those, "
        "the tool also checks that each drain is at least 10 cm below the "
        "plots beside it, and that irrigation water can reach every plot.\n\n"
        "The default grid cell, 10 m, suits a first look. For the final "
        "design use 0.5 m: 10 m can miss small plots and gives other soil "
        "volumes.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(
            "DEM", "Ground elevation (from your survey)"))
        self.addParameter(QgsProcessingParameterEnum(
            "VUNITS", "Elevation units", V_NAMES, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "PLOTS", "Plots", [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "DRAINS", "Canals (if empty, only the lowest plot is taken to "
            "have an outlet)",
            [QgsProcessing.TypeVectorLine], optional=True))
        self.num("GAP", "Reach across bunds and canal banks (m)", 2, 0.1, 20)
        self.num("RATIO", "Cut:fill ratio", 1.2, 1.0, 2.0)
        self.num("MAX_CUT", "Deepest cut the topsoil allows (cm)", 10, 1)
        self.num("WATER", "Deepest water to hold (cm)", 10, 1)
        self.num("FREEBOARD", "Bund height above that water (cm)", 10, 0)
        self.num("BUND_TOP", "Bund top width (cm)", 30, 5)
        self.num("BUND_SIDE", "Bund side slope (horizontal per 1 vertical)",
                 1.0, 0, 4)
        self.addParameter(QgsProcessingParameterBoolean(
            "NEW_BUNDS", "Take soil for new bunds from the plots", True))
        self.num("RATE", "Soil one person moves per day (m³)", 2.0, 0.1)
        self.num("CELL", "Grid cell (m)", 10, 0.1)
        self.addParameter(QgsProcessingParameterRasterDestination(
            "DESIGN", "Design elevation"))
        self.addParameter(QgsProcessingParameterRasterDestination(
            "CUTFILL", "Cut and fill (cm)"))
        self.addParameter(QgsProcessingParameterFeatureSink(
            "OUT", "Leveled plots"))
        self.addParameter(QgsProcessingParameterFileDestination(
            "REPORT", "Report", "HTML files (*.html)"))

    def processAlgorithm(self, p, context, feedback):
        f = V_FACT[self.parameterAsEnum(p, "VUNITS", context)]

        def N(n):
            return self.parameterAsDouble(p, n, context)
        grid, z, lab, polys, _ = load(
            self, p, context, feedback, "DEM", "PLOTS", N("CELL"), f)
        notes = []
        lost = [i for i in range(1, len(polys) + 1) if not (lab == i).any()]
        if lost:
            notes.append("%d plot(s) were skipped: too small for the grid "
                         "cell, overlapping, or without elevation."
                         % len(lost))
        canals = read_canals(self.parameterAsSource(p, "DRAINS", context),
                             grid.crs, context)
        gap = max([N("GAP")] + [0.5 * q["strip"] + 2 * grid.cell
                                for q in canals if q["strip"]])
        drains = [q for q in canals if not q["supply"]]
        feeds = [q for q in canals if q["supply"]]
        drain = barrier = bed = supply = None
        if canals:
            barrier = grid.burn([q["geom"] for q in canals],
                                [1] * len(canals), True) > 0
        if feeds:
            supply = grid.line_levels(feeds, f)
            if not np.isfinite(supply).any():
                supply = None
                notes.append("The irrigation canals have no water levels, so "
                             "the irrigation check was skipped.")
        if drains:
            drain = grid.burn([q["geom"] for q in drains],
                              [1] * len(drains), True) > 0
            bed = grid.line_levels(drains, f)
        else:
            notes.append("No drainage canal was given, so only the lowest plot was "
                         "taken to have an outlet.")
        h = (N("WATER") + N("FREEBOARD")) / 100
        sec = engine.bund_section(h, N("BUND_TOP") / 100, N("BUND_SIDE"))
        new = self.parameterAsBoolean(p, "NEW_BUNDS", context)
        design, plots = engine.level_plots(
            z, lab, grid.cell, N("RATIO"), sec, new, drain, 0.02, gap,
            barrier, bed, supply, N("WATER") / 100)
        feedback.setProgress(70)
        maxcut = N("MAX_CUT") / 100

        flds = QgsFields()
        for n, k in (("plot", "int"), ("area_m2", "float"),
                     ("level_m", "float"), ("diff_cm", "float"),
                     ("now", "str"), ("cut_m3", "float"), ("fill_m3", "float"),
                     ("max_cut_cm", "float"), ("max_fill_cm", "float"),
                     ("step_cm", "float"), ("bund_m", "float"),
                     ("bund_m3", "float"), ("days", "float"),
                     ("drains_to", "str"), ("water_from", "str"),
                     ("advice", "str")):
            flds.append(field(n, k))
        sink, sid = self.parameterAsSink(
            p, "OUT", context, flds, QgsWkbTypes.MultiPolygon, grid.crs)
        rows, deep, dry, thirsty = [], [], [], []
        for q in plots:
            i = q["id"]
            days = q["cut"] / N("RATE")
            adv = []
            if q["max_cut"] > maxcut:
                deep.append(i)
                adv.append("split the plot or set topsoil aside")
            if q["drains_to"] is None:
                dry.append(i)
                adv.append("no way to drain by gravity")
            to = "none" if q["drains_to"] is None else \
                ("canal" if drain is not None else "outlet") \
                if q["drains_to"] == 0 else "plot %d" % q["drains_to"]
            src = "" if supply is None else "none" if \
                q["water_from"] is None else "canal" if \
                q["water_from"] == 0 else "plot %d" % q["water_from"]
            if src == "none":
                thirsty.append(i)
                adv.append("irrigation cannot reach it")
            now = rating(q["range90_before"])
            g = polys[i - 1][1]
            g.convertToMultiType()
            ft = QgsFeature(flds)
            ft.setGeometry(g)
            ft.setAttributes(plain([
                i, round(float(q["area"]), 1), round(q["level"] / f, 3),
                round(q["range90_before"] * 100, 1), now,
                round(q["cut"], 1), round(q["fill"], 1),
                round(q["max_cut"] * 100, 1), round(q["max_fill"] * 100, 1),
                round(q["step"] * 100, 1), round(q["bund_len"], 1),
                round(q["bund_vol"], 1), round(days, 1), to, src,
                "; ".join(adv) or "ok"]))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
            rows.append([i, "%.0f" % q["area"], "%.0f cm" % (
                q["range90_before"] * 100), now, "%.1f" % q["cut"],
                "%.0f cm" % (q["max_cut"] * 100), "%.0f cm" % (
                    q["step"] * 100), "%.0f" % days, to, src or "-",
                "; ".join(adv) or "ok"])
        del sink
        if deep:
            notes.append(
                "%d of %d plots need cuts deeper than %.0f cm: %s. Set the "
                "topsoil aside and put it back, or lay out narrower plots."
                % (len(deep), len(plots), maxcut * 100,
                   ", ".join(map(str, deep[:20]))
                   + (" ..." if len(deep) > 20 else "")))
        if dry:
            notes.append(
                "%d plots cannot drain by gravity: %s. Add a drain, or change "
                "the plot levels. Standing water that cannot be drained also "
                "raises the risk of iron toxicity." % (
                    len(dry), ", ".join(map(str, dry[:20]))
                    + (" ..." if len(dry) > 20 else "")))
        if thirsty:
            notes.append(
                "Irrigation water cannot reach %d plots: %s. Raise the canal "
                "water level, move the canal to higher ground, or add one."
                % (len(thirsty), ", ".join(map(str, thirsty[:20]))
                   + (" ..." if len(thirsty) > 20 else "")))
        for n in notes:
            warn(feedback, n)
        path = self.parameterAsOutputLayer(p, "DESIGN", context)
        grid.write(path, design / f, "Design elevation, survey units")
        style_elevation(context, path,
                        np.where(np.isfinite(design), z, np.nan) / f)
        path2 = self.parameterAsOutputLayer(p, "CUTFILL", context)
        dz = (design - z) * 100
        grid.write(path2, dz, "Cut (-) / fill (+), cm")
        top = max(limit(dz), 1.0)
        style(context, path2, DIVERGE, top)
        cut = sum(q["cut"] for q in plots)
        fill = sum(q["fill"] for q in plots)
        bv = sum(q["bund_vol"] for q in plots)
        area = sum(q["area"] for q in plots)
        mask = lab > 0
        summ = [
            ("Plots", "%d on %s" % (len(plots), UNIT.A(area))),
            ("Soil to dig", "%.0f m³ (%.0f m³ per ha)" % (
                cut, cut / area * 1e4)),
            ("Soil to spread as fill", "%.0f m³" % fill),
            ("Soil for bunds", "%.0f m³ in %.0f m of bund" % (
                bv, sum(q["bund_len"] for q in plots)) if new
             else "not included"),
            ("Work", "about %.0f person-days at %.1f m³ per day" % (
                cut / N("RATE"), N("RATE"))),
            ("Bund size", "%.0f cm high above the plot, %.0f cm wide on top, "
             "%.0f cm at the base" % (h * 100, N("BUND_TOP"), 100 * (
                 N("BUND_TOP") / 100 + 2 * N("BUND_SIDE") * h))),
            ("Plots that drain by gravity", "%d of %d" % (
                len(plots) - len(dry), len(plots))),
            ("Plots that irrigation can reach", "no irrigation canals given"
             if supply is None else "%d of %d" % (
                 len(plots) - len(thirsty), len(plots))),
            ("Plots uneven now (over 10 cm)", "%d" % sum(
                q["range90_before"] > MOST for q in plots))]
        path3 = self.parameterAsFileOutput(p, "REPORT", context)
        write_report(
            path3, "Paddy leveling plan", table(summ)
            + (bullets(notes) if notes else "")
            + maps([("Dig and fill", picture(dz, DIVERGE, top, mask, 600),
                     "Brown = dig, blue = fill, full color at %.0f cm" % top)])
            + "<h3>Plots</h3>" + table(rows, [
                "Plot", "Area m²", "Height difference now", "Rating",
                "Dig m³", "Deepest cut", "Drop to next plot", "Person-days",
                "Drains to", "Water from", "Advice"])
            + "<p><small>Height difference and deepest cut leave out the most "
            "extreme 5% at each end, to limit the effect of survey noise. On the downhill side, the "
            "bund must also hold back the drop to the next plot.</small></p>")
        for r in summ:
            feedback.pushInfo("%s: %s" % r)
        return {"DESIGN": path, "CUTFILL": path2, "OUT": sid, "REPORT": path3,
                "CUT_M3": cut, "FILL_M3": fill, "NO_DRAIN": len(dry),
                "NO_WATER": len(thirsty)}
