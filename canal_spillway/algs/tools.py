# -*- coding: utf-8 -*-
import json
import math

import numpy as np
from qgis.PyQt.QtCore import QVariant
from qgis.core import (
    QgsCoordinateTransform, QgsFeature, QgsFeatureSink, QgsField, QgsFields, QgsGeometry, QgsPoint, QgsLineString, QgsPointXY, QgsProcessing,
    QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource, QgsProcessingParameterFile, QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber, QgsProcessingParameterRasterLayer, QgsUnitTypes, QgsWkbTypes)

from ..core import hydro as hy
from ..core import network as nw
from ..core import report

VALUES = ["Low", "Design", "High"]
KEYS = ["low_m3s", "peak_m3s", "high_m3s"]
YEARS = [2, 5, 10, 25, 50, 100]
DROP = 0.30
BANK_TOP = 0.30


class Alg(QgsProcessingAlgorithm):
    NAME = TITLE = HELP = ""

    def name(self):
        return self.NAME

    def displayName(self):
        return self.TITLE

    def shortHelpString(self):
        return self.HELP

    def createInstance(self):
        return type(self)()

    def num(self, name, text, default, lo, hi, optional=False):
        self.addParameter(QgsProcessingParameterNumber(name, text, QgsProcessingParameterNumber.Double, default, optional, lo, hi))

    def pick(self, name, text, options, default):
        self.addParameter(QgsProcessingParameterEnum(name, text, options, defaultValue=default))

    def report(self):
        self.addParameter(QgsProcessingParameterFileDestination("REPORT", "Report", "HTML files (*.html)"))

    def flood_inputs(self, value):
        self.addParameter(QgsProcessingParameterFile("SITE", "Site file with flows, from Valley Catchment tool 3", optional=True, fileFilter="Site files (*.json)"))
        self.pick("YEARS", "Flood that comes once in (years)", [str(y) for y in YEARS], 3)
        self.pick("VALUE", "Value from the site file", VALUES, value)

    def site(self, p, context):
        """(name, {years: (low, design, high)}) or None"""
        path = self.parameterAsFile(p, "SITE", context)
        if not path:
            return None
        try:
            with open(path, encoding="utf-8") as f:
                s = json.load(f)
            assert s["format"] == "valley-site"
            fl = {int(r["years"]): tuple(float(r[k]) for k in KEYS) for r in s.get("flows") or []}
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            raise QgsProcessingException("This is not a site file from the Valley Catchment and Design Flow plugin.")
        if not fl:
            raise QgsProcessingException("This site file has no flows yet. Use the one that tool 3, Design flows, writes.")
        return s.get("name") or "Valley", fl

    def flood(self, p, context, site):
        y = YEARS[self.parameterAsEnum(p, "YEARS", context)]
        k = self.parameterAsEnum(p, "VALUE", context)
        name, fl = site
        if y not in fl:
            raise QgsProcessingException("The site file has no flood for once in %d years. It has: %s." % (y, ", ".join(map(str, sorted(fl)))))
        return fl[y][k], "%s flood once in %d years, %s" % (VALUES[k], y, name)

    def given_flow(self, p, context):
        """Flow, where it comes from, name, and the site's floods."""
        site = self.site(p, context)
        typed = self.parameterAsDouble(p, "FLOW", context) if p.get("FLOW") not in (None, "") else 0
        if typed > 0:
            return typed / 1000, "Flow typed in", site[0] if site else "", site[1] if site else {}
        if site is None:
            raise QgsProcessingException("Type the flow, or give the site file with flows from the Valley Catchment plugin.")
        q, how = self.flood(p, context, site)
        return q, how, site[0], site[1]

    def processAlgorithm(self, p, context, feedback):
        try:
            return self.work(p, context, feedback)
        except hy.SizeError as e:
            raise QgsProcessingException(str(e))

    def save(self, p, context, text):
        path = self.parameterAsFileOutput(p, "REPORT", context)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path


class SizeCanals(Alg):
    NAME, TITLE = "size_canals", "1. Size canals"
    HELP = ("Works out the flow in every canal and the size it needs. Made for the canals from 'Add field canals at intervals' in the Paddy leveling "
            "plugin; any other canal lines work too.\n\nEach canal gets the land nearest to it. Field drains empty into the main drain, and a supply "
            "canal carries the water of the field canals that leave it.\n\nEach canal must carry its flow with weeds on its flattest stretch, and "
            "clean water must not cut the soil on its steepest one. Where it would, the tool lays the bed flatter and counts the stone drops. "
            "A drain that is already laid out keeps its depth and is made wider if the water needs it.\n\n<b>The sized canals can go back into "
            "Paddy leveling</b> as the canals for the plot layout, which then leaves the right strip for each.\n\n<b>Site file:</b> only if water "
            "from the hills runs into the main drain. A main drain rarely has to hold the whole flood of a valley: rice can stand under water for a "
            "short time, or a canal along the edge can lead the hill water past.\n\nThe starting values are assumptions: check them for your site. "
            "The tool does not check seepage or the strength of the banks.")

    def initAlgorithm(self, config=None):
        S, V = QgsProcessingParameterFeatureSource, QgsProcessing
        self.addParameter(S("CANALS", "Canals", [V.TypeVectorLine]))
        self.addParameter(S("AREA", "Rice land (boundary)", [V.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterRasterLayer("DEM", "Ground surface (needed for canals without levels)", optional=True))
        self.pick("VUNITS", "Units of the levels and the ground surface", ["metres", "US survey feet", "international feet"], 0)
        self.pick("KIND", "Canals without a purpose are", ["Drains", "Supply canals"], 0)
        self.num("RAIN", "Drains: rain to drain off in a day (mm)", 100, 1, 500)
        self.num("NEED", "Irrigation: water needed (litres a second per ha)", 2, 0.1, 50)
        self.pick("SOIL", "Soil", [s[0] for s in hy.SOILS], 2)
        self.pick("WEEDS", "Weeding", [w[0] for w in hy.WEEDS], 1)
        self.num("PATH", "Path on each side of a drain (cm)", 50, 0, 500)
        self.flood_inputs(1)
        self.addParameter(QgsProcessingParameterFeatureSink("OUT", "Sized canals", V.TypeVectorLine))
        self.report()

    def read(self, p, context, feedback):
        src = self.parameterAsSource(p, "CANALS", context)
        crs = src.sourceCrs()
        if not crs.isValid() or crs.isGeographic():
            raise QgsProcessingException("The canal layer uses degrees (or has no coordinate system). Reproject it to a metric system such as UTM.")
        k = QgsUnitTypes.fromUnitToUnitFactor(crs.mapUnits(), QgsUnitTypes.DistanceMeters)
        dem = self.parameterAsRasterLayer(p, "DEM", context)
        tr = QgsCoordinateTransform(crs, dem.crs(), context.transformContext()) if dem is not None else None
        names = src.fields().names()
        unit = [1.0, 1200 / 3937.0, 0.3048][self.parameterAsEnum(p, "VUNITS", context)]
        supply = self.parameterAsEnum(p, "KIND", context) == 1
        out, dropped = [], 0
        for f in src.getFeatures():
            g = f.geometry()
            if g.isNull() or g.isEmpty():
                continue
            if g.isMultipart():
                g = g.mergeLines() if len(g.asGeometryCollection()) > 1 else g
            why = str(f["purpose"] or "") if "purpose" in names else ""
            for part in g.asGeometryCollection():
                v = list(part.vertices())
                xy = np.array([(a.x() * k, a.y() * k) for a in v])
                if len(v) < 2 or nw.stations(xy)[-1] < 1:
                    dropped += 1
                    continue
                keep = np.r_[True, np.hypot(*np.diff(xy, axis=0).T) > 1e-6]
                v, xy = [a for a, b in zip(v, keep) if b], xy[keep]
                sup = why.lower().startswith(("irrig", "supply")) if why else supply
                has = bool(why) and all(a.is3D() and a.z() == a.z() for a in v)
                lev = np.array([a.z() for a in v]) * unit if has else None
                if has and "fall_cm" in names and len(g.asGeometryCollection()) == 1 and abs(lev[0] - lev[-1]) > 0.01:
                    try:                                          # Paddy leveling gives the fall in cm, whatever the survey units
                        r = float(f["fall_cm"]) / 100 / float(lev[0] - lev[-1])
                        if min(abs(r / q - 1) for q in (0.3048, 1 / 0.3048)) < 0.05:
                            raise QgsProcessingException("The levels of the canals are not in the units you chose. Choose %s." % ("feet" if r < 1 else "metres"))
                    except (TypeError, ValueError):
                        pass
                ground = None
                if dem is not None:
                    q = nw.dense(xy, 2.0) / k
                    e = np.array([dem.dataProvider().sample(tr.transform(QgsPointXY(*a)), 1) for a in q], float)
                    e = np.where(e[:, 1] > 0, e[:, 0] * unit, np.nan)
                    ok = np.isfinite(e)
                    if ok.mean() > 0.8:
                        s = np.linspace(0, 1, len(e))
                        ground = np.interp(nw.stations(xy) / nw.stations(xy)[-1], s, np.interp(s, s[ok], e[ok]))
                given = None
                if has and "depth_cm" in names:
                    try:
                        given = float(f["depth_cm"]) / 100
                    except (TypeError, ValueError):
                        pass
                if lev is None and ground is None:
                    raise QgsProcessingException("Some canals have no levels%s. Use the canals from Paddy leveling, or give the ground surface." % (
                        " and lie outside the ground surface" if dem is not None else ""))
                z = lev if lev is not None else ground
                if z[0] < z[-1]:                                   # list from upstream
                    xy, z = xy[::-1], z[::-1]
                    ground = None if ground is None else ground[::-1]
                try:
                    n = int(f["canal"]) if "canal" in names else None
                except (TypeError, ValueError):
                    n = None
                kind = why or ("supply canal" if sup else "drain")
                out.append({"n": n, "kind": kind, "supply": sup, "main": kind.lower().startswith(("main", "supply")) and bool(why), "xy": xy, "z": z, "lev": lev is not None,
                            "ground": ground, "given": given if not sup else None})
        if not out:
            raise QgsProcessingException("The canal layer has no usable lines.")
        if dropped:
            feedback.pushWarning("Left out %d line(s) shorter than 1 m." % dropped)
        if len({c["n"] for c in out}) < len(out) or None in {c["n"] for c in out}:
            for i, c in enumerate(out, 1):
                c["n"] = i
        return out, crs, k

    def land(self, p, context, crs, k):
        src = self.parameterAsSource(p, "AREA", context)
        tr = QgsCoordinateTransform(src.sourceCrs(), crs, context.transformContext())
        parts = []
        for f in src.getFeatures():
            g = QgsGeometry(f.geometry())
            if not g.isNull() and not g.isEmpty():
                g.transform(tr)
                parts.append(g.makeValid())
        if not parts:
            raise QgsProcessingException("The rice land layer has no polygons.")
        a = QgsGeometry.unaryUnion(parts)
        box, size = a.boundingBox(), a.area()
        step = math.sqrt(size / 6000)
        eng = QgsGeometry.createGeometryEngine(a.constGet())
        eng.prepareGeometry()
        pts = [(x, y) for x in np.arange(box.xMinimum() + step / 2, box.xMaximum(), step) for y in np.arange(box.yMinimum() + step / 2, box.yMaximum(), step)
               if eng.contains(QgsPoint(x, y))]
        return np.array(pts).reshape(-1, 2) * k, size * k * k

    def work(self, p, context, feedback):
        cs, crs, k = self.read(p, context, feedback)
        pts, size = self.land(p, context, crs, k)
        N = lambda n: self.parameterAsDouble(p, n, context)                         # noqa: E731
        soil = self.parameterAsEnum(p, "SOIL", context)
        name, safe, fast, _ = hy.SOILS[soil]
        weeds = hy.WEEDS[self.parameterAsEnum(p, "WEEDS", context)]
        path = N("PATH") / 100
        notes = []
        # Land and flow
        for c in cs:
            c["own"] = 0.0
        for sup in (False, True):
            g = [c for c in cs if c["supply"] == sup]
            field = [c for c in g if not c["main"]] if sup else g      # supply canals serve through their field canals
            for c, a in zip(field or g, nw.share(pts, size / max(len(pts), 1), field or g)):
                c["own"] = a
        up = nw.parents(cs)
        ha = nw.gather([c["own"] for c in cs], up) / 1e4
        extra = np.zeros(len(cs))
        site = self.site(p, context)
        if site:
            q, how = self.flood(p, context, site)
            mains = [i for i, c in enumerate(cs) if not c["supply"] and c["main"]] or [i for i, c in enumerate(cs) if not c["supply"] and up[i] is None]
            if not mains:
                raise QgsProcessingException("There is no drain to take the hill water from the site file. Leave the site file out for irrigation canals.")
            i = max(mains, key=lambda i: ha[i])
            extra[i] = q
            notes.append(("Hill water of %s enters canal %d: %s." % (report.flow(q), cs[i]["n"], how), ""))
            if q > 1:
                notes.append(("That is a lot for a drain inside rice land. Think of a canal along the edge of the valley that leads the hill water past the rice.", ""))
        loose = [c["n"] for i, c in enumerate(cs) if up[i] is None and not c["main"] and any(o["main"] and o["supply"] == c["supply"] for o in cs)]
        if loose:
            notes.append(("Not joined to a main canal: %s. Their water was not counted in it. Check that the lines meet." % ", ".join(map(str, loose[:20])), ""))
        alone = [c["n"] for i, c in enumerate(cs) if c["supply"] and up[i] is None and not c["main"]]
        if alone and not any(c["main"] and c["supply"] for c in cs):
            notes.append(("Irrigation canals without a supply canal in this layer: %s. Each needs its own water source." % ", ".join(map(str, alone[:20])), ""))
        # Size each canal
        for i, c in enumerate(cs):
            s = nw.stations(c["xy"])
            c["L"], c["ha"] = float(s[-1]), float(ha[i])
            lo, hi, mean = nw.slopes(s, c["z"])
            if not c["lev"]:
                lo = hi = mean                             # bare ground is too rough for a slope over short stretches
            if hi < 2e-5:
                raise QgsProcessingException("Canal %d has no fall, so water would not run in it. Redraw it, or lay it out with levels in Paddy leveling." % c["n"])
            c["lo"], c["hi"] = max(lo, 2e-5), max(hi, 2e-5)
            c["q"] = max(ha[i] * (N("NEED") / 1000 if c["supply"] else N("RAIN") / 8640) + extra[i], 1e-4)
            room = None
            if not c["supply"] and c["lev"]:
                room = c["given"]
                if c["ground"] is not None:
                    d = c["ground"] - c["z"]
                    room = float(np.percentile(d, 10)) if np.percentile(d, 10) > 0.1 else room
            c["room"] = room
            c["c"] = hy.size(c["q"], c["lo"], c["hi"], soil, weeds[1], c["supply"], room)
        # One size for each kind is simpler to set out and dig
        for kind in {c["kind"] for c in cs}:
            g = [c for c in cs if c["kind"] == kind]
            b = max(c["c"]["b"] for c in g)
            for c in g:
                o = c["c"]
                if o["b"] < b:
                    c["c"] = hy.finish(c["q"], b, o["flat"], o["bed"], soil, weeds[1], c["supply"], c["room"] if o["fits"] else None, o["raw"], o["fits"])
        flds = QgsFields()
        T = {"i": QVariant.Int, "f": QVariant.Double, "s": QVariant.String}
        for n, t in (("canal", "i"), ("purpose", "s"), ("length_m", "f"), ("land_ha", "f"), ("flow_ls", "f"), ("slope_pct", "f"), ("bottom_cm", "f"), ("top_cm", "f"),
                     ("depth_cm", "f"), ("water_cm", "f"), ("side", "f"), ("speed_ms", "f"), ("drops", "i"), ("dig_m3", "f"), ("bank_m3", "f"), ("strip_m", "f"), ("advice", "s")):
            flds.append(QgsField(n, T[t]))
        sink, sid = self.parameterAsSink(p, "OUT", context, flds, QgsWkbTypes.LineStringZ, crs)
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(p, "OUT"))
        shallow, cut, silt, raised = [], [], [], []
        for c in cs:
            o, s = c["c"], nw.stations(c["xy"])
            adv = []
            c["drops"], c["bank"] = 0, 0.0
            if o["raw"] > safe * 1.001:
                h = nw.drops(s, c["z"], o["bed"]) if c["lev"] else max(0.0, (c["hi"] - o["bed"]) * c["L"])
                c["drops"] = int(math.ceil(h / DROP - 0.1))
                if c["drops"] > 0:
                    cut.append(c["n"])
                    adv.append("bed at most %.2f%%, with %d drop%s of 30 cm" % (100 * o["bed"], c["drops"], "" if c["drops"] == 1 else "s"))
                else:
                    adv.append("may wear in the steepest stretch")
            if not o["fits"]:
                shallow.append(c["n"])
                adv.append("the planned %.0f cm is too shallow; dig %.0f cm" % (100 * c["room"], 100 * o["deep"]))
            if o["slow"] < hy.SILT:
                silt.append(c["n"])
            if c["supply"]:
                fb = o["deep"] - o["d"]
                over = np.full(len(s), 0.25 + fb) if c["ground"] is None or not c["lev"] else np.maximum(c["z"] + fb - c["ground"], 0)
                if over.max() > o["deep"] + 1e-6:            # raised above the ground: the floor goes down to the ground, not onto fill
                    o = c["c"] = hy.finish(c["q"], o["b"], o["flat"], o["bed"], soil, weeds[1], True, hy.up(float(over.max()), hy.STEP), o["raw"], o["fits"])
                    raised.append(c["n"])
                bed = np.maximum(o["deep"] - over, 0)
                a = 2 * over * (BANK_TOP + o["z"] * over)
                c["bank"] = float((0.5 * (a[1:] + a[:-1]) * np.diff(s)).sum())
                strip = o["top"] + 2 * (BANK_TOP + o["z"] * float(over.max()))
            else:
                bed = np.full(len(s), o["deep"]) if c["ground"] is None or not c["lev"] else np.maximum(c["ground"] - c["z"] + (o["deep"] - c["room"] if not o["fits"] else 0), 0)
                strip = o["b"] + 2 * o["z"] * float(max(bed.max(), o["deep"])) + 2 * path
            a = bed * (o["b"] + o["z"] * bed)
            c["dig"] = float((0.5 * (a[1:] + a[:-1]) * np.diff(s)).sum())
            c["advice"] = "; ".join(adv) or "ok"
            ft = QgsFeature(flds)
            z = c["z"] if c["lev"] else [float("nan")] * len(s)
            ft.setGeometry(QgsGeometry(QgsLineString([QgsPoint(x / k, y / k, float(v)) for (x, y), v in zip(c["xy"], z)])))
            ft.setAttributes([v.item() if hasattr(v, "item") else v for v in [int(c["n"]), c["kind"], round(c["L"], 1), round(c["ha"], 3), round(1000 * c["q"], 1), round(100 * float(c["z"][0] - c["z"][-1]) / c["L"], 3), round(100 * o["b"]),
                              round(100 * o["top"]), round(100 * o["deep"]), round(100 * o["d"], 1), o["z"], round(o["speed"], 2), c["drops"], round(c["dig"], 1), round(c["bank"], 1), round(strip, 2), c["advice"]]])
            if not sink.addFeature(ft, QgsFeatureSink.FastInsert):
                raise QgsProcessingException("Could not write the sized canals: %s" % sink.lastError())
        del sink
        if cut:
            notes.append(("The ground is steep enough for clean water to cut the soil in these canals: %s. Lay the bed no steeper than the table says and take up the rest in stone drops." % ", ".join(map(str, cut[:20])), "bad"))
        if shallow:
            notes.append(("Too shallow as laid out: %s. Dig them to the depth in the table, or lay them out again deeper in Paddy leveling." % ", ".join(map(str, shallow[:20])), "bad"))
        if raised:
            notes.append(("These canals stand above the ground, so that water can flow onto the plots: %s. Their floor is at ground level, deeper than the flow needs. Boards or stones at the outlets hold the water up." % ", ".join(map(str, raised[:20])), ""))
        if silt:
            notes.append(("Slow water with weeds in %d of %d canals. Silt will settle, so clean them every season." % (len(silt), len(cs)), ""))
        need, dug = sum(c["bank"] for c in cs), sum(c["dig"] for c in cs if c["supply"])
        if need > dug:
            notes.append(("The banks of the supply and irrigation canals need %.0f m³ of soil, and digging them gives %.0f m³. Bring the rest from nearby, such as from drains or leveling." % (need, dug), ""))
        if any(c["ground"] is None or not c["lev"] for c in cs):
            notes.append(("Digging is worked out at the full depth all along each canal. Give the ground surface, with canals laid out in Paddy leveling, for a closer figure.", ""))
        setup = "%.2f ha of rice land. Drains: %g mm of rain in a day. Irrigation: %g litres a second per ha. Soil: %s. %s." % (
            size / 1e4, N("RAIN"), N("NEED"), name.lower(), weeds[0])
        for t, kind in notes:
            (feedback.pushWarning if kind == "bad" else feedback.pushInfo)(t)
        for kind in dict.fromkeys(c["kind"] for c in cs):
            o = max((c for c in cs if c["kind"] == kind), key=lambda c: (c["c"]["b"], c["c"]["deep"]))["c"]
            feedback.pushInfo("%s: bottom %.0f cm, top %.0f cm, depth %.0f cm" % (kind[:1].upper() + kind[1:], 100 * o["b"], 100 * o["top"], 100 * o["deep"]))
        cs.sort(key=lambda c: (not c["main"], c["n"]))
        return {"OUT": sid, "REPORT": self.save(p, context, report.canals(cs, setup, notes)), "DIG_M3": sum(c["dig"] for c in cs), "BANK_M3": need, "DROPS": sum(c["drops"] for c in cs),
                "TOO_SHALLOW": len(shallow), "LARGEST_LS": 1000 * max(c["q"] for c in cs)}


class SizeSpillway(Alg):
    NAME, TITLE = "size_spillway", "2. Size a spillway for a bund"
    HELP = ("Finds how wide a spillway must be to pass a flood without water running over the bund, and how far its floor must be below the bund top.\n\n"
            "Take the flood from the <b>site file</b> that tool 3 of the Valley Catchment plugin writes, or type it. <b>Use the high value:</b> floods from "
            "small valleys are poorly known, and a bund that overflows is usually lost.\n\nThe report shows how deep every other flood in the site file "
            "would run, and compares grass, rock, stone and concrete.\n\nWater held back behind the bund is not counted, which is on the safe side. A "
            "bund over 2 m high, one above houses or a road, or a flood over 5 m³ a second needs an engineer's design.")

    def initAlgorithm(self, config=None):
        self.flood_inputs(2)
        self.num("FLOW", "Or type the flood (litres a second)", None, 0, 1e6, True)
        self.pick("CREST", "Spillway made of", [c[0] for c in hy.CRESTS], 3)
        self.num("SILL", "Stone or concrete sill: flood depth over it (cm)", 30, 5, 150)
        self.num("BUND", "Height of the bund (m)", 1.2, 0.3, 15)
        self.report()

    def work(self, p, context, feedback):
        Q, how, name, floods = self.given_flow(p, context)
        crest = self.parameterAsEnum(p, "CREST", context)
        sill, bund = self.parameterAsDouble(p, "SILL", context) / 100, self.parameterAsDouble(p, "BUND", context)
        r = hy.spillway(Q, crest, sill)
        o = lambda q: hy.over(q, r["w"], r["design"], r["q"])                             # noqa: E731
        notes = []
        if r["H"] >= bund:
            notes.append(("The bund is too low for this spillway: its floor would be at or below the ground. Raise the bund, or choose a sill with less flood depth.", "bad"))
        if bund > 2 or Q > 5:
            notes.append(("%s needs an engineer's design. Use this only as a first idea." % ("A bund over 2 m high" if bund > 2 else "A flood of %s" % report.flow(Q)), "bad"))
        d = o(1.5 * Q)
        notes.append(("If the flood is half as big again, the water rises to %.0f cm, still %.0f cm below the bund top." % (100 * d, 100 * (r["H"] - d)), "ok") if d < r["H"] else
                     ("If the flood is half as big again, the water rises to %.0f cm and runs over the bund. Make the spillway wider or the bund higher." % (100 * d), "bad"))
        if r["w"] > 20:
            notes.append(("This is very wide. A stone or concrete sill with a deeper flood can be narrower. Compare below.", ""))
        if r["v"] is not None and crest < 5:
            notes.append(("This works only with good grass cover. The speed at the entrance is up to %.2f m/s." % r["v"], ""))
        elif r["v"] is None:
            notes.append(("Build a stone floor below the sill, where the water falls, or it will dig a hole and undermine it.", ""))
        if floods and "Low" in how:
            notes.append(("The low value was used. For a spillway, use the high value.", "bad"))
        for t, kind in notes:
            (feedback.pushWarning if kind == "bad" else feedback.pushInfo)(t)
        feedback.pushInfo("%s for %s: %.1f m wide, floor %.0f cm below the bund top, flood %.0f cm deep." % (hy.CRESTS[crest][0], report.flow(Q), r["w"], 100 * r["H"], 100 * r["d"]))
        text = report.spill(name or "Bund spillway", Q, how, r, crest, bund, [(i, hy.spillway(Q, i, sill)) for i in range(len(hy.CRESTS))],
                            [(y, [(q, o(q)) for q in v]) for y, v in sorted(floods.items())], notes)
        return {"REPORT": self.save(p, context, text), "WIDTH_M": r["w"], "FLOOR_BELOW_TOP_M": r["H"], "FLOOD_DEPTH_M": r["d"], "FLOW_M3S": Q}


class SizeCulvert(Alg):
    NAME, TITLE = "size_culvert", "3. Size a culvert"
    HELP = ("Finds how many pipes of each size carry a flow under a path or a bank, and picks the smallest size, 30 cm or more, that needs no more pipes than you allow.\n\n"
            "Take the flow from the site file of the Valley Catchment plugin, or type it, for example from the table of tool 1.\n\nThe pipes run full, "
            "with the water below them standing at the top of the pipe. Pipes under 30 cm block easily with leaves.")

    def initAlgorithm(self, config=None):
        self.flood_inputs(1)
        self.num("FLOW", "Or type the flow (litres a second)", None, 0, 1e6, True)
        self.pick("WALL", "Pipe made of", [w[0] for w in hy.WALLS], 0)
        self.num("LENGTH", "Pipe length (m)", 5, 0.5, 200)
        self.num("HEAD", "Water allowed above the top of the pipe, upstream (cm)", 30, 2, 500)
        self.num("MOST", "Most pipes side by side", 2, 1, 20)
        self.report()

    def work(self, p, context, feedback):
        Q, how, name, _ = self.given_flow(p, context)
        w = hy.WALLS[self.parameterAsEnum(p, "WALL", context)]
        L, h, most = (self.parameterAsDouble(p, k, context) for k in ("LENGTH", "HEAD", "MOST"))
        rows = [dict(hy.pipe(Q, D, w[1], L, h / 100), D=D) for D in hy.PIPES]
        ok = [r for r in rows if r["D"] >= 0.3 and r["count"] <= most]
        pick = ok[0] if ok else rows[-1]
        notes = []
        if not ok:
            notes.append(("Even the largest pipe needs %d side by side. Use a bridge or a stone ford, or let more water stand upstream." % pick["count"], "bad"))
        if pick["speed"] > 1.5:
            notes.append(("The water leaves fast. Lay stones at the outlet.", ""))
        notes.append(("Pack soil firmly around the pipes, and cover them with at least %.0f cm of soil if carts or tractors cross. Keep the path at least 20 cm above the water upstream." % (
            100 * max(0.3, pick["D"] / 2)), ""))
        for t, kind in notes:
            (feedback.pushWarning if kind == "bad" else feedback.pushInfo)(t)
        feedback.pushInfo("%s: %d pipe(s) of %.0f cm." % (report.flow(Q), pick["count"], 100 * pick["D"]))
        return {"REPORT": self.save(p, context, report.culvert(name or "Culvert", Q, how, w[0], L, h / 100, rows, pick, notes)), "PIPES": pick["count"], "SIZE_CM": 100 * pick["D"], "FLOW_M3S": Q}
