"""Makes the practice data: invented weather for three climate models and a local rain record. NumPy only."""
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))
from climate_projections.core import weather as w                                # noqa: E402

CHANCE = np.array([.02, .03, .08, .22, .42, .60, .75, .82, .75, .55, .22, .05])
DEPTH = np.array([5, 6, 8, 11, 13, 16, 19, 21, 17, 13, 10, 6.])


def make(y0, y1, seed, wetter=1.0, often=1.0, warm=0.0):
    r = np.random.default_rng(seed)
    n = dt.date(y1, 12, 31).toordinal() - dt.date(y0, 1, 1).toordinal() + 1
    d = w.Daily(dt.date(y0, 1, 1), {"rain": np.zeros(n)})
    c, m = np.zeros(n), np.interp(d.doy, np.arange(12) * 30.4 + 15, CHANCE)
    wet = False
    for i in range(n):
        wet = r.random() < min(.97, often * m[i] * (1.35 if wet else .75) ** .8)
        c[i] = wet
    rain = c * r.gamma(.75, 1, n) * np.interp(d.doy, np.arange(12) * 30.4 + 15, DEPTH) / .75 * wetter
    s = 2 * np.pi * (d.doy - 60) / 365
    slow = np.convolve(r.normal(0, 1, n + 9), np.ones(10) / 10, "valid") * 2
    tx = 31.2 + 1.9 * np.cos(s) + .5 * slow - 1.6 * c + r.normal(0, .8, n) + warm
    tn = 21.6 + .9 * np.cos(s - .9) + .4 * slow + r.normal(0, .7, n) + warm * 1.05
    sr = np.clip(19.5 + 2.2 * np.cos(s) - 5 * c + r.normal(0, 2, n), 4, 27)
    rh = np.clip(76 + 12 * m + 4 * c + r.normal(0, 4, n), 25, 99)
    return w.Daily(d.start, {"rain": np.where(rain < .1, 0, rain), "tmin": tn, "tmax": np.maximum(tx, tn + 1), "srad": sr, "rh": rh,
                             "wind": np.clip(1.9 + .3 * np.cos(s) + r.normal(0, .5, n), .3, 8)})


if __name__ == "__main__":
    out = os.path.join(HERE, "demo", "climate")
    os.makedirs(out, exist_ok=True)
    site = {"format": "climate-site", "version": 1, "name": "Practice site, made up", "lon": -11.74, "lat": 7.96, "past": [1995, 2014],
            "future": [2041, 2060], "runs": {}}
    #                  model, past wetter, past often, future wetter, future often, warming
    for i, (m, a, b, c, e, t) in enumerate([("GFDL-ESM4", .72, 1.12, .76, 1.08, 1.1), ("IPSL-CM6A-LR", .8, .82, .72, .76, 2.0), ("MRI-ESM2-0", .6, 1.2, .67, 1.2, 1.4)]):
        for s, (y0, y1), k, o, h in (("historical", (1995, 2014), a, b, 0), ("ssp245", (2041, 2060), c, e, t)):
            f = "%s_%s_%d-%d.csv" % (m, s, y0, y1)
            w.write_csv(make(y0, y1, 10 * i + len(s), k, o, h), os.path.join(out, f))
            site["runs"][m + " " + s] = {"model": m, "scenario": s, "file": f, "member": "made up", "cell": [-11.625, 7.875],
                                         "changed": {"missing": []}}
    json.dump(site, open(os.path.join(out, "climate_site.json"), "w"), indent=1)
    d = make(1991, 2016, 99)
    with open(os.path.join(HERE, "demo", "practice_rain.csv"), "w") as f:
        f.write("date,rain_mm\n" + "".join("%s,%.1f\n" % (d.date(i), v) for i, v in enumerate(d.v["rain"])))
    print("local rain, mm a year:", round(d.v["rain"].mean() * 365.25))
