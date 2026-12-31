"""Makes the practice files: invented rainfall with a Sierra Leone-like season."""
import datetime as dt, os
import numpy as np
r = np.random.default_rng(7)
P = [.02, .04, .1, .3, .55, .7, .8, .85, .8, .65, .3, .06]; M = [6, 8, 10, 13, 15, 16, 19, 21, 18, 15, 12, 8]
D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo")
d, end, wet = dt.date(1991, 1, 1), dt.date(2020, 12, 31), False
sat, gau = open(D + "/practice_satellite.csv", "w"), open(D + "/practice_gauge.csv", "w")
sat.write("date,rain_mm\n"); gau.write("Date,Rainfall (mm)\n")
while d <= end:
    p = P[d.month - 1]; wet = r.random() < (p * .7 + .3 if wet else p * .85)
    s = r.gamma(.8, M[d.month - 1] / .8) if wet else 0.0
    sat.write("%s,%.1f\n" % (d, s))
    if d.year >= 2013:
        g = s * r.lognormal(.02, .55) * (1.25 if d.month in (7, 8, 9) else 1.05) if r.random() > .08 else (r.gamma(.6, 8) if r.random() < p else 0)
        gau.write("%s,%s\n" % (d.strftime("%d/%m/%Y"), "" if r.random() < .01 else "%.1f" % g))
    d += dt.timedelta(1)

sat.close(); gau.close()

# Weather to go with the satellite rain: cooler and darker on wet days
import csv
rows = list(csv.reader(open(D + "/practice_satellite.csv")))[1:]
r = np.random.default_rng(8)
with open(D + "/practice_weather.csv", "w") as f:
    f.write("date,tmin,tmax,srad,rh,wind\n")
    for t, v in rows:
        s = 2 * np.pi * (dt.date.fromisoformat(t).timetuple().tm_yday - 60) / 365; c = float(v) >= 1
        tx = 31.2 + 1.9 * np.cos(s) - 1.6 * c + r.normal(0, .8); tn = min(21.6 + .9 * np.cos(s - .9) + r.normal(0, .7), tx - 2)
        f.write("%s,%.1f,%.1f,%.1f,%.0f,%.1f\n" % (t, tn, tx, np.clip(19.5 + 2.2 * np.cos(s) - 5 * c + r.normal(0, 2), 4, 27),
                                                  np.clip(80 - 8 * np.cos(s) + 4 * c + r.normal(0, 4), 25, 99), np.clip(1.9 + .3 * np.cos(s) + r.normal(0, .5), .3, 8)))
