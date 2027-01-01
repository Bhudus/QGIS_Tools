# -*- coding: utf-8 -*-
"""Calculations: known values, limits, and the same answers as the phone page. No QGIS needed."""
import json, math, os, random, re, shutil, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
from core import hydro as hy, network as nw
near = lambda a, b, t=1e-6: abs(a - b) <= t * max(1, abs(b))

# Manning by hand: b 1, d 0.5, side 1, 0.1%, n 0.03
A, P = .75, 1 + math.sqrt(2); assert near(hy.manning(1, .5, 1, .001, .03), A * (A / P) ** (2 / 3) * math.sqrt(.001) / .03)
random.seed(4)
for _ in range(1500):
    Q, f, soil, n, sup = 10 ** random.uniform(-3, .9), 10 ** random.uniform(-4, -1), random.randrange(4), random.choice([.03, .035, .05]), random.random() < .5
    st = f * random.uniform(1, 5); room = None if random.random() < .5 else random.uniform(.3, 1.5)
    c = hy.size(Q, f, st, soil, n, sup, room)
    assert hy.manning(c["b"], c["d"], c["z"], c["flat"], n) >= Q * (1 - 1e-9)
    assert c["deep"] >= c["d"] + hy.freeboard(sup, c["d"]) - 1e-6
    if c["raw"] > hy.SOILS[soil][1] * 1.001: assert c["speed"] <= hy.SOILS[soil][1] * 1.02
    if room and c["fits"]: assert c["deep"] == room
for i in range(8):
    for Q in (.05, .5, 5, 20):
        r = hy.spillway(Q, i, .3); assert r["d"] <= r["design"] + 1e-9 and r["H"] >= max(.5, r["design"] + .3) - 1e-9 and r["w"] >= .5

# Joining: two drains that meet at the same point of the main drain, a drain in two pieces, supply from the top end
C = lambda xy, main=False, sup=False: {"xy": np.array(xy, float), "main": main, "supply": sup}
net = [C([(0, 0), (100, 0)], True), C([(50, 40), (50, 0)]), C([(50, -40), (50, 0)]), C([(80, 90), (80, 45)]), C([(80, 45), (80, 0)]), C([(20, 60), (20, 30)]),
       C([(0, 200), (100, 200)], True, True), C([(50, 200), (50, 150)], False, True)]
assert nw.parents(net) == [None, 0, 0, 4, 0, None, None, 6], nw.parents(net)
assert list(nw.gather([1] * 8, nw.parents(net))) == [5, 1, 1, 1, 2, 1, 2, 1]
s = np.linspace(0, 200, 21); lev = np.where(s < 100, 10 - .001 * s, 9.9 - .02 * (s - 100)); lo, hi, mean = nw.slopes(s, lev)
assert near(lo, .001, 1e-6) and near(hi, .02, 1e-6) and near(mean, 2.1 / 200)
assert abs(nw.drops(s, lev, .005) - 1.5) < 1e-6

# Same answers as the phone page
page = os.path.join(os.path.dirname(HERE), "calculators", "canal_spillway", "index.html")
if shutil.which("node") and os.path.exists(page):
    with open(page, encoding="utf-8") as f: js = re.search(r'<script id="core">(.*?)</script>', f.read(), re.S).group(1)
    cs = [(10 ** random.uniform(-2.5, .8), 10 ** random.uniform(-3.7, -1.3), random.randrange(4), random.choice([.03, .035, .05]), random.random() < .5) for _ in range(300)]
    sp = [(10 ** random.uniform(-2, 1.2), i, random.choice([.2, .3, .5])) for i in range(8) for _ in range(20)]
    pp = [(10 ** random.uniform(-2, .5), D, n, random.uniform(2, 20), random.uniform(.05, 1)) for D in hy.PIPES for n in (.013, .024) for _ in range(5)]
    js += """;const I=%s,K=['sand','sl','cl','clay'];console.log(JSON.stringify([I[0].map(a=>{const o=canal(a[0],a[1],K[a[2]],a[3],a[4]?'supply':'drain');return[o.b,o.d,o.dig,o.top,o.speed,o.bed]}),
    I[1].map(a=>{const o=spill(a[0],a[1]<6?a[1]:a[1]==6?'stone':'conc',a[2]);return[o.w,o.d,o.H]}),I[2].map(a=>{const o=pipe(...a);return[o.one,o.k,o.v]})]))""" % json.dumps([cs, sp, pp])
    a, b, c = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    for (Q, S, soil, n, sup), r in zip(cs, a):
        o = hy.size(Q, S, S, soil, n, sup); assert all(near(o[k], v) for k, v in zip(("b", "d", "deep", "top", "speed", "bed"), r)), (Q, S, soil, n, sup, o, r)
    for x, r in zip(sp, b): o = hy.spillway(*x); assert all(near(o[k], v) for k, v in zip(("w", "d", "H"), r)), (x, o, r)
    for x, r in zip(pp, c): o = hy.pipe(*x); assert all(near(o[k], v) for k, v in zip(("one", "count", "speed"), r)), (x, o, r)
    print("same as the phone page: %d canals, %d spillways, %d pipes" % (len(cs), len(sp), len(pp)))
else: print("phone page or node not found: comparison skipped")
print("core OK")
