# -*- coding: utf-8 -*-
"""Canal, spillway and culvert hydraulics. The same rules as the Canal and Spillway Size phone page.

Metres, m3/s and slopes as fractions. No QGIS."""
import math

# safe speed m/s, too fast above m/s, side slope (horizontal per 1 vertical), name
SOILS = [("Sand", 0.3, 0.7, 2.0), ("Sandy loam", 0.5, 0.7, 2.0), ("Clay loam", 0.6, 0.9, 1.5), ("Stiff clay", 0.9, 1.5, 1.0)]
WEEDS = [("Kept clean all season", 0.03), ("Weeded once or twice a season", 0.035), ("Often full of weeds", 0.05)]
CLEAN = 0.025
SILT = 0.3                                   # m/s; slower water drops silt
STEP = 0.05
# FAO Irrigation and Drainage Paper 64, table 4: speed m/s, depth m, flow m3/s for each m of width
CRESTS = [("Grass on sand or sandy loam", (0.30, 0.15, 0.05)), ("Grass on sandy loam to sandy clay loam", (0.60, 0.30, 0.20)),
          ("Grass on sandy clay loam", (0.75, 0.50, 0.35)), ("Grass on light clay", (1.00, 0.60, 0.60)),
          ("Grass on heavy clay or gravel", (1.25, 0.75, 1.00)), ("Hard rock", (1.50, 1.50, 2.50)),
          ("Stone sill, level top", 1.5), ("Smooth concrete sill, level top", 1.7)]
PIPES = [0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2]
WALLS = [("Concrete or smooth plastic", 0.013), ("Corrugated metal or plastic", 0.024)]


class SizeError(Exception):
    pass


def up(x, s):
    return math.ceil(x / s - 1e-6) * s


def manning(b, d, z, S, n):
    A = (b + z * d) * d
    return A * (A / (b + 2 * d * math.sqrt(1 + z * z))) ** (2 / 3.0) * math.sqrt(S) / n


def depth(Q, b, z, S, n):
    lo, hi = 0.0, 20.0
    for _ in range(60):
        m = (lo + hi) / 2
        if manning(b, m, z, S, n) < Q:
            lo = m
        else:
            hi = m
    return hi


def speed(Q, b, z, S, n=CLEAN):
    d = depth(Q, b, z, S, n)
    return Q / ((b + z * d) * d)


def freeboard(supply, d):
    """Bank above the water: 20 cm, or half the depth in deeper supply canals (FAO)."""
    return 0.5 * d if supply and d > 0.4 else 0.2


def natural(Q, S, z, n):
    """Bottom width and water depth of a canal of usual shape."""
    r = 1 if Q < 0.1 else 1.5 if Q < 1 else 2 if Q < 3 else 3
    b = 0.3
    for _ in range(400):
        d = depth(Q, b, z, S, n)
        if b >= r * d - 1e-9:
            break
        b += STEP
    return b, depth(Q, b, z, S, n)


def safe_bed(Q, z, n, v):
    """Steepest bed on which clean water keeps to speed v."""
    lo, hi = 1e-6, 0.2
    for _ in range(50):
        m = math.sqrt(lo * hi)
        if speed(Q, natural(Q, m, z, n)[0], z, m) > v:
            hi = m
        else:
            lo = m
    return lo


def size(Q, flat, steep, soil, n, supply, room=None):
    """A canal for flow Q on a bed between two slopes.

    It must carry Q with weeds on its flattest stretch, and clean water must be safe on its steepest one. If it
    is not, the bed is laid flatter, at `bed`, and the rest of the fall goes into drops. `room` is the depth
    of a canal that is already laid out: the canal is then widened, to three
    times the usual width at most, so that the water stays low enough in it. If that is not enough, it is dug deeper."""
    _, v, vmax, z = SOILS[soil]
    flat = max(flat, 1e-5)
    steep = max(steep, flat)
    b, d = natural(Q, flat, z, n)
    raw = speed(Q, b, z, steep)
    bed = steep
    if raw > v * 1.001:
        bed = safe_bed(Q, z, n, v)
        flat = min(flat, bed)
        b, d = natural(Q, flat, z, n)
    fits = True
    if room is not None:
        usual = b, d
        while d + freeboard(supply, d) > room + 1e-6 and b < 3 * usual[0] - 1e-6:
            b += STEP
            d = depth(Q, b, z, flat, n)
        fits = d + freeboard(supply, d) <= room + 1e-6
        if not fits:
            b, d = usual
    return finish(Q, b, flat, bed, soil, n, supply, room if fits else None, raw=raw, fits=fits)


def finish(Q, b, flat, bed, soil, n, supply, room=None, raw=None, fits=True):
    z = SOILS[soil][3]
    d = depth(Q, b, z, flat, n)
    deep = up(d + freeboard(supply, d), STEP)
    if room is not None:
        deep = room
    return {"b": b, "d": d, "z": z, "deep": deep, "top": b + 2 * z * deep, "flat": flat, "bed": bed, "raw": raw, "fits": fits,
            "speed": speed(Q, b, z, bed), "slow": Q / ((b + z * d) * d), "area": (b + z * deep) * deep}


def spillway(Q, crest, sill=0.3):
    """Width, flood depth, and height of the bund top above the spillway floor."""
    k = CRESTS[crest][1]
    v = None
    if isinstance(k, tuple):
        v, d, q = k
    else:
        d, q = sill, k * sill ** 1.5
    w = up(max(Q / q, 0.5), 0.5 if Q / q > 5 else 0.1)
    return {"w": w, "q": q, "design": d, "v": v, "d": over(Q, w, d, q), "H": up(max(0.5, d + 0.3), STEP)}


def over(Q, w, d, q):
    """Flood depth on a spillway w wide that carries q for each metre at depth d."""
    return d * (Q / w / q) ** (2 / 3.0)


def pipe(Q, D, n, L, h):
    """One pipe flowing full, water standing h above its top upstream and at its top downstream."""
    g2 = 19.62
    A = math.pi * D * D / 4
    full = A * math.sqrt(g2 * h / (1.5 + g2 * n * n * L / (D / 4) ** (4 / 3.0)))
    one = min(full, 0.6 * A * math.sqrt(g2 * (h + D / 2)))
    k = max(1, math.ceil(Q / one - 1e-6))
    return {"one": one, "count": k, "speed": Q / k / A}
