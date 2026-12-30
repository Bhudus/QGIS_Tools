# -*- coding: utf-8 -*-
"""Field canals at regular intervals, for drainage, irrigation or both."""
import math

import numpy as np
from qgis.core import (
    QgsFeature, QgsFeatureSink, QgsFields, QgsGeometry, QgsLineString,
    QgsPoint, QgsPointXY, QgsProcessing, QgsProcessingException,
    QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource, QgsProcessingParameterFileDestination,
    QgsProcessingParameterRasterLayer, QgsWkbTypes)

from ..core import canals as cn
from ..core import engine
from .common import (
    Alg, UNIT, V_FACT, V_NAMES, bullets, field, geometries, load, plain, table,
    warn, write_report)

GROUP = "2. Design"
DRAIN, IRRIGATE, BOTH = 0, 1, 2
BANK_TOP, BANK_SPARE = 0.3, 0.1      # irrigation bank: top width, freeboard


class FieldCanals(Alg):
    NAME = "field_canals"
    TITLE = "Add field canals at intervals"
    GROUP = GROUP
    HELP = (
        "Places canals across the area at the spacing you choose, sets their "
        "levels, and estimates the digging. Use the output as the canal layer "
        "in the layout and leveling tools.\n\n<b>With a main canal:</b> field "
        "canals leave it at right angles, on both sides. For drainage, or for "
        "both, draw the main drain along the lowest ground. For irrigation "
        "only, draw the main supply canal along the highest ground.\n\n"
        "<b>Without one:</b> parallel canals run straight downhill.\n\n"
        "<b>Drainage and irrigation in turn:</b> every second canal is an "
        "irrigation canal. It starts at the outer edge and stops short of the "
        "main drain. A supply canal along the edge must feed it.\n\nDrain beds "
        "always fall toward the outlet, at the least slope or more. Irrigation "
        "water levels fall away from the source, and stay within the height "
        "you allow above the ground.\n\nSpacing and sizes are yours to set: "
        "they depend on soil, rainfall and the water source. This tool does "
        "not calculate flow or seepage.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterRasterLayer(
            "DEM", "Ground elevation (from your survey)"))
        self.addParameter(QgsProcessingParameterEnum(
            "VUNITS", "Elevation units", V_NAMES, defaultValue=0))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "AREA", "Area to develop", [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "MAIN", "Main canal", [QgsProcessing.TypeVectorLine],
            optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            "PURPOSE", "Field canals are for",
            ["Drainage", "Irrigation", "Drainage and irrigation in turn"],
            defaultValue=0))
        self.num("SPACING", "Distance between field canals (m)", 50, 3)
        self.num("MAX_LEN", "Longest field canal (m)", 200, 5)
        self.num("MIN_LEN", "Shortest field canal (m)", 20, 1)
        self.num("DIRECTION", "Direction without a main canal (degrees "
                 "clockwise from north; empty = downhill)", None, 0, 360, True)
        self.num("GRADE", "Least slope along canals (%)", 0.1, 0, 5)
        self.num("DRAIN_DEPTH", "Least depth of field drains (cm)", 50, 5)
        self.num("MAIN_DEPTH", "Least depth of the main drain (cm)", 80, 5)
        self.num("MAX_DEPTH", "Warn when a drain is deeper than (cm)", 120, 10)
        self.num("HEAD", "Irrigation: highest water level above ground (cm)",
                 25, 0)
        self.num("IRR_DEPTH", "Irrigation: depth of water in the canal (cm)",
                 30, 5)
        self.num("BOTTOM", "Bottom width (cm)", 30, 5)
        self.num("SIDE", "Side slope (horizontal per 1 vertical)", 1.0, 0, 4)
        self.num("PATH", "Path or bank on each side of a drain (cm)", 50, 0)
        self.num("CELL", "Grid cell (m)", 10, 0.1)
        self.addParameter(QgsProcessingParameterFeatureSink(
            "CANALS", "Canals"))
        self.addParameter(QgsProcessingParameterFileDestination(
            "REPORT", "Report", "HTML files (*.html)"))

    # -- placing the lines -------------------------------------------------
    @staticmethod
    def clip(p0, d, length, area, cutters):
        """Points of the ray p0 + t*d inside area, up to the first cutter."""
        a = QgsPointXY(p0.x() + 1e-3 * d[0], p0.y() + 1e-3 * d[1])
        b = QgsPointXY(p0.x() + length * d[0], p0.y() + length * d[1])
        ray = QgsGeometry.fromPolylineXY([a, b])
        inside = ray.intersection(area)
        best = None
        for g in inside.asGeometryCollection():
            if g.type() != QgsWkbTypes.LineGeometry:
                continue
            for part in ([g.asPolyline()] if not g.isMultipart()
                         else g.asMultiPolyline()):
                if len(part) < 2:
                    continue
                t = [math.hypot(q.x() - p0.x(), q.y() - p0.y()) for q in part]
                if best is None or min(t) < best[0]:
                    best = (min(t), max(t))
        if best is None:
            return None
        t0, t1 = best
        for c in cutters:
            x = ray.intersection(c)
            if not x.isEmpty():
                near = min(math.hypot(v.x() - p0.x(), v.y() - p0.y())
                           for v in x.vertices())
                if near > 0.05:
                    t1 = min(t1, near)
        return (t0, t1) if t1 > t0 else None

    def branches(self, main, area, gap, longest, shortest):
        """Field canals off a main line: [(station index, start, end)]."""
        L = main.length()
        n = max(1, int(round(L / gap)))
        first = 0.5 * (L - (n - 1) * gap)
        w = max(0.5 * gap, 0.02 * L)
        kept = {-1: [], 1: []}
        out = []
        for i in range(n):
            s = min(max(first + i * gap, 0), L)
            p = main.interpolate(s).asPoint()
            a = main.interpolate(max(0, s - w)).asPoint()
            b = main.interpolate(min(L, s + w)).asPoint()
            h = math.hypot(b.x() - a.x(), b.y() - a.y())
            if h == 0:
                continue
            for side in (-1, 1):
                d = (-side * (b.y() - a.y()) / h, side * (b.x() - a.x()) / h)
                # On the inside of a bend, stop before crowding the last one.
                cut = [main] + [k.buffer(0.35 * gap, 6)
                                for k in kept[side][-3:]]
                t = self.clip(p, d, longest, area, cut)
                if t is None or t[0] > 0.25 * gap or t[1] < shortest:
                    continue
                e = QgsPointXY(p.x() + t[1] * d[0], p.y() + t[1] * d[1])
                # Near a sharp bend a right angle can run beside the main canal.
                if main.distance(QgsGeometry.fromPointXY(e)) < 0.6 * t[1]:
                    continue
                kept[side].append(QgsGeometry.fromPolylineXY([p, e]))
                out.append((i, p, e))
        return out

    @staticmethod
    def parallels(area, az, gap, longest, shortest):
        """Lines in direction az across the area: [(index, start, end)]."""
        a = math.radians(az)
        d, q = (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))
        c = area.boundingBox().center()
        R = 0.5 * math.hypot(area.boundingBox().width(),
                             area.boundingBox().height())
        m = int(math.ceil(R / gap)) + 1
        out = []
        for i in range(-m, m + 1):
            x, y = c.x() + i * gap * q[0], c.y() + i * gap * q[1]
            ln = QgsGeometry.fromPolylineXY([
                QgsPointXY(x - R * d[0], y - R * d[1]),
                QgsPointXY(x + R * d[0], y + R * d[1])]).intersection(area)
            for g in ln.asGeometryCollection():
                if g.type() != QgsWkbTypes.LineGeometry:
                    continue
                for v in (g.asMultiPolyline() if g.isMultipart()
                          else [g.asPolyline()]):
                    if len(v) < 2:
                        continue
                    T = math.hypot(v[-1].x() - v[0].x(), v[-1].y() - v[0].y())
                    if T < shortest:
                        continue
                    k = int(math.ceil(T / longest))
                    if k > 1:
                        return None      # too long for one canal
                    out.append((i + m, v[0], v[-1]))
        return out

    # -- levels ------------------------------------------------------------
    def profile(self, geom, grid, zs):
        """Points along geom with ground level: x, y, distance (m), ground."""
        L = geom.length()
        n = max(2, int(math.ceil(L / grid.res)) + 1)
        P = [geom.interpolate(min(t, L)).asPoint()
             for t in np.linspace(0, L, n)]
        x, y = np.array([(q.x(), q.y()) for q in P]).T
        r, c, ok = grid.cells_of(x, y)
        g = cn.fill_gaps(np.where(ok, zs[r, c], np.nan))
        return x, y, np.linspace(0, L, n) * grid.k, g

    def processAlgorithm(self, p, context, feedback):
        f = V_FACT[self.parameterAsEnum(p, "VUNITS", context)]

        def N(n):
            return self.parameterAsDouble(p, n, context)
        why = self.parameterAsEnum(p, "PURPOSE", context)
        grid, z, zones, polys, _ = load(
            self, p, context, feedback, "DEM", "AREA", N("CELL"), f)
        area = QgsGeometry.unaryUnion([g for _, g in polys])
        known = np.isfinite(z)
        zs = engine.smooth(z, known, grid.cell, 5.0)
        gap, longest, shortest = (N(q) / grid.k for q in (
            "SPACING", "MAX_LEN", "MIN_LEN"))
        grade = N("GRADE") / 100
        bottom, side = N("BOTTOM") / 100, N("SIDE")
        dd, dm = N("DRAIN_DEPTH") / 100, N("MAIN_DEPTH") / 100
        head, wd = N("HEAD") / 100, N("IRR_DEPTH") / 100
        notes = []

        mains = []
        for _, g in geometries(self.parameterAsSource(p, "MAIN", context),
                               grid.crs, context):
            m = g.mergeLines() if g.isMultipart() else g
            mains += [q for q in m.asGeometryCollection() if q.length() > 0]
        # raw: (purpose, index of main or None, geometry from upstream)
        raw, trunk = [], []
        for k, m in enumerate(mains):
            x, y, s, g = self.profile(m, grid, zs)
            if g is None:
                raise QgsProcessingException(
                    "The main canal lies outside the elevation layer.")
            t = max(1, len(g) // 10)
            line = QgsGeometry.fromPolylineXY([
                QgsPointXY(a, b) for a, b in zip(x, y)])
            if g[:t].mean() < g[-t:].mean():      # turn it to run downhill
                x, y, g = x[::-1], y[::-1], g[::-1]
            trunk.append({"x": x, "y": y, "s": s, "g": g, "cap": None})
            others = [q for j, q in enumerate(mains) if j != k]
            for i, a, b in self.branches(line, area, gap, longest, shortest):
                seg = QgsGeometry.fromPolylineXY([a, b])
                if any(seg.intersects(o) for o in others):
                    continue
                feed = why == IRRIGATE or (why == BOTH and i % 2 == 1)
                if why == IRRIGATE:
                    raw.append(("irrigation", k, a, b))
                elif feed:
                    u = min(5.0 / grid.k, 0.2 * seg.length())
                    raw.append(("irrigation", None, b,
                                seg.interpolate(u).asPoint()))
                else:
                    raw.append(("drain", k, b, a))
        if not mains:
            az = self.val(p, "DIRECTION", context)
            if az is None:
                az = engine.fit_plane(z, zones > 0, grid.cell)[2]
            lines = self.parallels(area, az, gap, longest, shortest)
            if lines is None:
                raise QgsProcessingException(
                    "Some canals would be longer than the limit. Draw a main "
                    "canal, choose a smaller area, or raise the limit.")
            for i, a, b in lines:
                feed = why == IRRIGATE or (why == BOTH and i % 2 == 1)
                raw.append(("irrigation" if feed else "drain", None, a, b))
            notes.append("There is no main canal, so each field canal needs "
                         "its own outlet or water source at the edge.")
        if not raw:
            raise QgsProcessingException(
                "No field canals fit. Reduce the spacing or the shortest "
                "length, or check that the main canal is inside the area.")

        out = []
        if why == IRRIGATE:                       # the main canal feeds them
            for t in trunk:
                t["lev"] = cn.run_down(t["g"] + head, t["s"], grade)
        for kind, k, a, b in raw:
            x, y, s, g = self.profile(QgsGeometry.fromPolylineXY([a, b]),
                                      grid, zs)
            if g is None:
                continue
            if kind == "drain":
                lev = cn.run_down(g - dd, s, grade)
                if k is not None:
                    t = trunk[k]
                    j = int(np.argmin((t["x"] - b.x()) ** 2
                                      + (t["y"] - b.y()) ** 2))
                    if t["cap"] is None:
                        t["cap"] = t["g"] - dm
                    t["cap"][j] = min(t["cap"][j], lev[-1])
            else:
                cap = g + head
                if k is not None:
                    t = trunk[k]
                    j = int(np.argmin((t["x"] - a.x()) ** 2
                                      + (t["y"] - a.y()) ** 2))
                    cap[0] = min(cap[0], t["lev"][j])
                lev = cn.run_down(cap, s, grade)
            out.append((kind, x, y, s, g, lev))
        for t in trunk:
            if why == IRRIGATE:
                out.append(("supply canal", t["x"], t["y"], t["s"], t["g"],
                            t["lev"]))
            else:
                cap = t["g"] - dm if t["cap"] is None else t["cap"]
                out.append(("main drain", t["x"], t["y"], t["s"], t["g"],
                            cn.run_down(cap, t["s"], grade)))

        flds = QgsFields()
        for n, k in (("canal", "int"), ("purpose", "str"),
                     ("length_m", "float"), ("fall_cm", "float"),
                     ("slope_pct", "float"), ("depth_cm", "float"),
                     ("dig_m3", "float"), ("bank_m3", "float"),
                     ("strip_m", "float"), ("advice", "str")):
            flds.append(field(n, k))
        sink, sid = self.parameterAsSink(
            p, "CANALS", context, flds, QgsWkbTypes.LineStringZ, grid.crs)
        rows, deep, low = [], [], []
        tot = {}
        strips = []
        for i, (kind, x, y, s, g, lev) in enumerate(out, 1):
            drain = "drain" in kind
            bed = lev if drain else lev - wd
            d = g - bed
            top = max(0.0, float(d.max()))
            dig = cn.trapezoid_volume(d, s, bottom, side)
            bank, adv = 0.0, "ok"
            if drain:
                strip = bottom + 2 * side * top + 2 * N("PATH") / 100
                if top > N("MAX_DEPTH") / 100:
                    deep.append(i)
                    adv = "deep digging; move or shorten it"
            else:
                hb = np.maximum(lev + BANK_SPARE - g, 0)
                bank = 2 * cn.trapezoid_volume(hb, s, BANK_TOP, side)
                strip = bottom + 2 * side * wd + 2 * (
                    BANK_TOP + side * (head + BANK_SPARE))
                under = float((lev < g + 0.05).mean())
                if under > 0.1:
                    low.append(i)
                    adv = "water below ground on %.0f%% of it" % (100 * under)
            fall = float(lev[0] - lev[-1])
            L = float(s[-1])
            ft = QgsFeature(flds)
            ft.setGeometry(QgsGeometry(QgsLineString([
                QgsPoint(float(a), float(b), float(c / f))
                for a, b, c in zip(x, y, lev)])))
            ft.setAttributes(plain([
                i, kind, round(L, 1), round(100 * fall, 1),
                round(100 * fall / L, 3), round(100 * top), round(dig, 1),
                round(bank, 1), round(strip, 2), adv]))
            sink.addFeature(ft, QgsFeatureSink.FastInsert)
            strips.append(ft.geometry().buffer(0.5 * strip / grid.k, 4))
            q = tot.setdefault(kind, [0, 0.0, 0.0, 0.0])
            for j, v in enumerate((1, L, dig, bank)):
                q[j] += v
            rows.append([i, kind, "%.0f" % L, "%.0f" % (100 * fall),
                         "%.2f" % (100 * fall / L), "%.0f" % (100 * top),
                         "%.0f" % dig, "%.1f" % strip, adv])
        del sink
        if deep:
            notes.append("%d drain(s) go deeper than %.0f cm: %s." % (
                len(deep), N("MAX_DEPTH"), ", ".join(map(str, deep[:20]))))
        if low:
            notes.append(
                "In %d irrigation canal(s) the water sits below the ground "
                "for part of the way, so it cannot flow onto the plots there: "
                "%s." % (len(low), ", ".join(map(str, low[:20]))))
        if why == BOTH:
            notes.append("The irrigation canals start at the outer edge. They "
                         "need a supply canal there.")
        for n in notes:
            warn(feedback, n)
        size = area.area()
        lost = 100 * QgsGeometry.unaryUnion(strips).intersection(
            area).area() / size
        ha = size * grid.k ** 2 / 1e4
        summ = [["%s: %d" % (k.capitalize(), v[0]), "%.0f m" % v[1],
                 "%.0f m³" % v[2], "%.0f m³" % v[3] if v[3] else "-"]
                for k, v in tot.items()]
        length = sum(v[1] for v in tot.values())
        dig = sum(v[2] for v in tot.values())
        summ.append(["All, on %s" % UNIT.A(size * grid.k ** 2),
                     "%.0f m (%.0f m per ha)" % (length, length / ha),
                     "%.0f m³" % dig,
                     "%.0f m³" % sum(v[3] for v in tot.values())])
        path = self.parameterAsFileOutput(p, "REPORT", context)
        write_report(
            path, "Field canals", table(
                summ, ["Canals", "Length", "Soil to dig", "Soil for banks"])
            + "<p>Canals and their banks take %.1f%% of the area.</p>" % lost
            + (bullets(notes) if notes else "") + "<h3>Canals</h3>" + table(
                rows, ["Canal", "Purpose", "Length m", "Fall cm", "Slope %",
                       "Deepest digging cm", "Dig m³", "Strip m", "Advice"])
            + "<p><small>Fall and slope are for the drain bed or the "
            "irrigation water level, from the upstream end.</small></p>")
        for r in summ:
            feedback.pushInfo(" | ".join(r))
        feedback.pushInfo("Canals take %.1f%% of the area." % lost)
        return {"CANALS": sid, "REPORT": path, "LENGTH_M": length,
                "DIG_M3": dig, "LAND_PCT": lost, "COUNT": len(out),
                "DEEP": len(deep), "LOW": len(low)}
