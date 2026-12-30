# -*- coding: utf-8 -*-
"""Field canals at regular intervals, for drainage, irrigation or both."""
import math

import numpy as np
from qgis.core import (
    QgsFeature, QgsFeatureSink, QgsFields, QgsGeometry, QgsLineString,
    QgsPoint, QgsPointXY, QgsProcessing, QgsProcessingException,
    QgsProcessingParameterBoolean, QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource, QgsProcessingParameterFileDestination,
    QgsProcessingParameterPoint, QgsProcessingParameterRasterLayer,
    QgsWkbTypes)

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
        "<b>Create the main canal:</b> tick this if you have not drawn one. "
        "For drainage, or for both, the tool puts one main drain along the "
        "lowest ground, to the lowest point on the edge. For irrigation only, "
        "it puts supply canals along the high edge on each side of the lowest "
        "ground, and the field canals stop there. Click the "
        "real outlet or water source if you know it. Treat the line as a "
        "first sketch: walk it, edit it, then select it and run again with it "
        "as the main canal (selected features only). "
        "It does not follow side valleys.\n\n"
        "<b>Without a main canal:</b> parallel canals run straight "
        "downhill.\n\n"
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
        self.addParameter(QgsProcessingParameterBoolean(
            "CREATE_MAIN", "Create the main canal, if none is given above",
            False))
        self.addParameter(QgsProcessingParameterPoint(
            "OUTLET", "Outlet of the created main drain, or water source for "
            "irrigation (empty = found from the ground)", optional=True))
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

    def create_mains(self, z, mask, grid, area, gap, supply, point):
        """Main canals from the ground: (lines from upstream, low lines)."""
        zs = engine.smooth(z, mask, grid.cell, max(15.0, 3 * grid.cell))
        lab, _ = engine.label(mask.astype(int), mask)
        size = np.bincount(lab.ravel())
        parts = [lab == k for k in range(1, len(size))
                 if size[k] >= max(0.1 * mask.sum(), 6)]

        def nearest(m):
            r, c = np.nonzero(m)
            q = [grid.centre(a, b) for a, b in zip(r, c)]
            d = [math.hypot(a - point.x(), b - point.y()) for a, b in q]
            i = int(np.argmin(d))
            return d[i], (int(r[i]), int(c[i]))

        def ahead(q, r, reach):
            """Where the line from r through q next meets the edge."""
            d = max(math.hypot(q[0] - r[0], q[1] - r[1]), 1e-9)
            ray = QgsGeometry.fromPolylineXY([QgsPointXY(*q), QgsPointXY(
                q[0] + reach * (q[0] - r[0]) / d,
                q[1] + reach * (q[1] - r[1]) / d)])
            hit = ray.intersection(edge)
            if hit.isEmpty():
                return None
            v = min(hit.vertices(), key=lambda v: math.hypot(
                v.x() - q[0], v.y() - q[1]))
            return v.x(), v.y()

        def tidy(x, y, widths):
            """The line rounded off as far as it stays inside the area."""
            for w in widths:
                a, b = cn.smooth_line(np.asarray(x), np.asarray(y), w)
                g = QgsGeometry.fromPolylineXY([
                    QgsPointXY(u, v) for u, v in zip(a, b)]).simplify(0.05 * w)
                if room.contains(g):
                    return g
            most = [q for q in g.intersection(area).asGeometryCollection()
                    if q.type() == QgsWkbTypes.LineGeometry]
            return max(most, key=lambda q: q.length()) if most else None

        edge = QgsGeometry(area.constGet().boundary())
        room = area.buffer(0.05 * grid.res, 4)
        far = area.boundingBox().width() + area.boundingBox().height()
        near = None
        if point is not None:
            near = int(np.argmin([nearest(m)[0] for m in parts]))
        mains, low = [], []
        for i, m in enumerate(parts):
            here = near == i
            cells = cn.low_line(
                zs, m, nearest(m)[1] if here and not supply else None)
            if len(cells) < 2:
                continue
            q = [grid.centre(a, b) for a, b in cells]
            q = [v for v in (ahead(q[0], q[1], 2 * grid.res),) if v] + q
            g = tidy(*zip(*q), (max(0.6 * gap, 3 * grid.res), 3 * grid.res,
                                1.5 * grid.res))
            if g is None:
                continue
            v = [(a.x(), a.y()) for a in g.asPolyline()]
            if not supply:
                mains.append(QgsGeometry.fromPolylineXY([
                    QgsPointXY(*a) for a in v[::-1]]))
                continue
            # Carry the low line on to the edge at both ends: it then parts
            # the area into sides, each with a high edge of its own.
            back = [g.interpolate(k * g.length()).asPoint()
                    for k in (0.4, 0.6)]
            v = [a for a in (ahead(v[0], (back[0].x(), back[0].y()), far),)
                 if a] + v + [a for a in (ahead(
                     v[-1], (back[1].x(), back[1].y()), far),) if a]
            g = QgsGeometry.fromPolylineXY([QgsPointXY(*a) for a in v])
            low.append(g)
            r, c = np.argwhere(m)[len(np.argwhere(m)) // 2]
            mid = QgsGeometry.fromPointXY(QgsPointXY(*grid.centre(r, c)))
            mains += self.high_edges(g, area, mid, grid, zs, gap, tidy,
                                     point if here else None)
        return mains, low

    def high_edges(self, low, area, middle, grid, zs, gap, tidy, point):
        """Supply canals along the edge on each side of the low line."""
        inner = area.buffer(-min(0.5 * grid.res, 2.0 / grid.k), 4)
        shapes = [q for q in inner.asGeometryCollection()
                  if q.type() == QgsWkbTypes.PolygonGeometry]
        if not shapes:
            return []
        shape = min(shapes, key=lambda q: (q.distance(middle), -q.area()))
        ring = QgsGeometry.fromPolylineXY(shape.asPolygon()[0])
        arcs = ring.difference(low.buffer(grid.res, 4))
        if arcs.isMultipart():
            arcs = arcs.mergeLines()
        found = []
        for arc in arcs.asGeometryCollection():
            L = arc.length()
            if L < max(0.1 * ring.length(), 3 * grid.res):
                continue
            step = min(grid.res, L / 20)
            t = np.linspace(0, L, int(math.ceil(L / step)) + 1)
            P = [arc.interpolate(min(a, L)) for a in t]
            d = np.array([low.distance(a) for a in P])
            a, b = cn.level_stretch(d, t[1], max(15.0 / grid.k, 2 * grid.res))
            if t[b] - t[a] < 0.5 * gap or np.median(d[a:b + 1]) < max(
                    0.4 * gap, 2.5 * grid.res):
                continue                          # beside the low line itself
            x, y = np.array([(v.asPoint().x(), v.asPoint().y())
                             for v in P[a:b + 1]]).T
            r, c, ok = grid.cells_of(x, y)
            h = cn.fill_gaps(np.where(ok, zs[r, c], np.nan))
            if h is not None:
                found.append((x, y, h))
        pick = None
        if point is not None and found:
            pick = int(np.argmin([np.hypot(x - point.x(), y - point.y()).min()
                                  for x, y, _ in found]))
        out = []
        widths = (4 * grid.res, 2 * grid.res, grid.res)
        for i, (x, y, h) in enumerate(found):
            s = int(np.argmin(np.hypot(x - point.x(), y - point.y()))) \
                if i == pick else int(np.argmax(h))
            n = len(x) - 1
            # Water runs both ways from the source, unless it is near an end.
            if s < 0.25 * n:
                runs = [slice(None)]
            elif s > 0.75 * n:
                runs = [slice(None, None, -1)]
            else:
                runs = [slice(s, None), slice(s, None, -1)]
            for q in runs:
                g = tidy(x[q], y[q], widths)
                if g is not None:
                    out.append(g)
        return out

    def branches(self, main, area, gap, longest, shortest, stops=()):
        """Field canals off a main line: [(station index, start, end)].

        They end where they meet one of `stops`.
        """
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
                cut = [main] + list(stops) + [k.buffer(0.35 * gap, 6)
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
        made, stops = False, ()
        point = None
        if p.get("OUTLET") not in (None, ""):
            point = self.parameterAsPoint(p, "OUTLET", context, grid.crs)
        if self.parameterAsBool(p, "CREATE_MAIN", context):
            if mains:
                feedback.pushInfo("Used the main canal you gave, so none was "
                                  "created.")
            else:
                mains, low = self.create_mains(
                    z, zones > 0, grid, area, gap, why == IRRIGATE, point)
                mains = [m for m in mains if m.length() >= shortest]
                if not mains:
                    raise QgsProcessingException(
                        "No main canal could be created: the area is too "
                        "small for the grid cell. Use a smaller grid cell, "
                        "or draw the canal.")
                made = True
                if why == IRRIGATE:
                    stops = [g.buffer(2.0 / grid.k, 4) for g in low]
        elif point is not None:
            warn(feedback, "The outlet or water source is only used when "
                 "'Create the main canal' is ticked.")
        # raw: (purpose, index of main or None, geometry from upstream)
        raw, trunk = [], []
        if made:
            mains.sort(key=lambda m: -m.length())
            stops = list(stops)
        for k, m in enumerate(mains):
            x, y, s, g = self.profile(m, grid, zs)
            if g is None:
                raise QgsProcessingException(
                    "The main canal lies outside the elevation layer.")
            t = max(1, len(g) // 10)
            line = QgsGeometry.fromPolylineXY([
                QgsPointXY(a, b) for a, b in zip(x, y)])
            if not made and g[:t].mean() < g[-t:].mean():      # turn it to run downhill
                x, y, g = x[::-1], y[::-1], g[::-1]
            trunk.append({"x": x, "y": y, "s": s, "g": g, "cap": None})
            others = [q for j, q in enumerate(mains) if j != k]
            new = []
            for i, a, b in self.branches(line, area, gap, longest, shortest,
                                         stops):
                seg = QgsGeometry.fromPolylineXY([a, b])
                if any(seg.intersects(o) for o in others):
                    continue
                new.append(seg.buffer(0.35 * gap, 4))
                feed = why == IRRIGATE or (why == BOTH and i % 2 == 1)
                if why == IRRIGATE:
                    raw.append(("irrigation", k, a, b))
                elif feed:
                    u = min(5.0 / grid.k, 0.2 * seg.length())
                    raw.append(("irrigation", None, b,
                                seg.interpolate(u).asPoint()))
                else:
                    raw.append(("drain", k, b, a))
            if made:                  # canals of the next main stop at these
                stops += new
                trunk[-1]["idle"] = why == IRRIGATE and not new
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
        trunk = [t for t in trunk if not t.get("idle")]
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
        if made:
            total = sum(t["s"][-1] for t in trunk)
            notes.append(
                ("Supply canals created: %d, %.0f m in all, along the high "
                 "edges. Each needs water at its upper end. "
                 if why == IRRIGATE else
                 "Main drains created: %d, %.0f m in all, along the lowest "
                 "ground. Check that water can leave at the lower end. ")
                % (len(trunk), total)
                + "This is a first sketch. Walk the line, edit it, then select "
                "it and run again with it as the main canal (selected "
                "features only).")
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
