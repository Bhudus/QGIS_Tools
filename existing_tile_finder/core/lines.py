"""Finding old tile lines in imagery: pure numpy, no QGIS.

Tile lines show in bare-soil imagery (and sometimes in crops) as narrow, long,
straight or gently curving stripes, lighter where the soil over the tile dried
first, or darker where crop grew better. The steps:

1. ``detrend``: remove the slow changes in brightness across the field (soils,
   topography, moisture) and scale to local contrast, inside the field only.
2. ``line_strength``: oriented line filters (second derivative of a Gaussian
   across the line, a Gaussian along it) at a set of directions; the strongest
   response and its direction at each pixel, as a robust z score.
3. ``trace``: threshold, thin to one-pixel lines, follow them into polylines,
   simplify, join pieces that line up across small gaps, drop short ones.
4. ``directions`` and ``spacing``: the dominant directions of the lines and the
   spacing between parallel lines, from the autocorrelation of the line pixels
   projected across each direction.

Coordinates: arrays are row-major with row 0 at the top. ``gt`` is a GDAL
geotransform (x0, dx, 0, y0, 0, -dy) in a projected CRS in metres.
"""
import math

import numpy as np


# ------------------------------------------------------------------ filtering
def box_blur(a, r):
    """Mean over a (2r+1) square window with edges handled by shrinking it."""
    r = int(max(r, 0))
    if r == 0:
        return a.astype(float)
    p = np.pad(a.astype(float), ((r + 1, r), (r + 1, r)), mode="constant")
    c = p.cumsum(0).cumsum(1)
    s = c[2 * r + 1:, 2 * r + 1:] - c[:-2 * r - 1, 2 * r + 1:] - c[2 * r + 1:, :-2 * r - 1] \
        + c[:-2 * r - 1, :-2 * r - 1]
    return s


def masked_blur(a, mask, r, passes=2):
    """Normalised box blur (repeated, close to a Gaussian) of a inside mask."""
    v = np.where(mask, a, 0.0)
    w = mask.astype(float)
    for _ in range(passes):
        v, w = box_blur(v, r), box_blur(w, r)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = v / w
    out[w <= 1e-9] = 0.0
    return out


def detrend(img, mask, window_px, contrast_px=None):
    """High-pass the image inside the mask and scale it to local contrast.

    window_px: the size (pixels) of the slow changes to remove, about 2-3 times
    the drain spacing. Returns an array with nan outside the mask.
    """
    img = np.asarray(img, float)
    mask = mask & np.isfinite(img)
    r = max(1, int(round(window_px / 4.0)))           # two box passes ~ window
    hp = img - masked_blur(img, mask, r)
    rc = max(1, int(round((contrast_px or window_px) / 4.0)))
    sd = np.sqrt(np.maximum(masked_blur(hp * hp, mask, rc), 1e-12))
    out = hp / sd
    out[~mask] = np.nan
    return out


def _kernel(theta, sigma_w, sigma_l):
    """Line kernel for azimuth theta (radians clockwise from north, image row 0 north).

    Responds positively to a light line: minus the second derivative of a
    Gaussian across the line times a Gaussian along it, zero mean.
    """
    h = int(math.ceil(3 * max(sigma_l, 2 * sigma_w)))
    y, x = np.mgrid[-h:h + 1, -h:h + 1].astype(float)
    # unit vector along the line in (x east, row down) coordinates
    ux, uy = math.sin(theta), -math.cos(theta)
    u = x * ux + y * uy                     # along
    v = -x * uy + y * ux                    # across
    g = np.exp(-u * u / (2 * sigma_l ** 2)) * np.exp(-v * v / (2 * sigma_w ** 2))
    k = g * (1.0 - v * v / sigma_w ** 2)    # minus 2nd derivative (up to scale)
    k -= k.mean()
    k /= np.abs(k).sum()
    return k


def _fftconv(a, k):
    """Same-size convolution by FFT (zero padding)."""
    kh, kw = k.shape
    sh = (a.shape[0] + kh, a.shape[1] + kw)
    fa = np.fft.rfft2(a, sh)
    fk = np.fft.rfft2(k, sh)
    c = np.fft.irfft2(fa * fk, sh)
    r0, c0 = kh // 2, kw // 2
    return c[r0:r0 + a.shape[0], c0:c0 + a.shape[1]]


def line_strength(z, width_px, length_px, n_angles=24, polarity="either"):
    """Strongest oriented line response and its azimuth (degrees 0-180).

    z: detrended image (nan outside the field). polarity: "lighter", "darker"
    or "either". Returns (score, azimuth_deg) with score a robust z score
    (median 0, MAD-scaled) and nan outside the field.
    """
    valid = np.isfinite(z)
    a = np.where(valid, z, 0.0)
    best = np.full(a.shape, -np.inf)
    ang = np.zeros(a.shape)
    sw = max(width_px / 2.355, 0.5)          # width = FWHM of the stripe
    sl = max(length_px / 2.0, 2.0)
    for i in range(n_angles):
        th = math.pi * i / n_angles
        r = _fftconv(a, _kernel(th, sw, sl))
        if polarity == "darker":
            r = -r
        elif polarity == "either":
            r = np.abs(r)
        m = r > best
        best[m] = r[m]
        ang[m] = 180.0 * i / n_angles
    vals = best[valid]
    if vals.size:
        med = np.median(vals)
        mad = np.median(np.abs(vals - med)) * 1.4826 or (vals.std() or 1.0)
        best = (best - med) / mad
    best[~valid] = np.nan
    ang[~valid] = np.nan
    return best, ang


# ------------------------------------------------------------------ thinning
def skeletonize(b):
    """Zhang-Suen thinning of a boolean array (numpy, vectorised)."""
    im = np.pad(b.astype(np.uint8), 1)
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            p2 = im[:-2, 1:-1]; p3 = im[:-2, 2:]; p4 = im[1:-1, 2:]; p5 = im[2:, 2:]
            p6 = im[2:, 1:-1]; p7 = im[2:, :-2]; p8 = im[1:-1, :-2]; p9 = im[:-2, :-2]
            c = im[1:-1, 1:-1]
            nb = [p2, p3, p4, p5, p6, p7, p8, p9]
            B = sum(n.astype(int) for n in nb)
            seq = nb + [p2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(int) for i in range(8))
            if step == 0:
                c1 = (p2 * p4 * p6) == 0
                c2 = (p4 * p6 * p8) == 0
            else:
                c1 = (p2 * p4 * p8) == 0
                c2 = (p2 * p6 * p8) == 0
            rm = (c == 1) & (B >= 2) & (B <= 6) & (A == 1) & c1 & c2
            if rm.any():
                im[1:-1, 1:-1][rm] = 0
                changed = True
    return im[1:-1, 1:-1].astype(bool)


_NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def trace_skeleton(sk):
    """Follow a one-pixel skeleton into pixel chains [(row, col), ...]."""
    pts = set(zip(*np.nonzero(sk)))
    nbrs = {}
    for p in pts:
        r, c = p
        # a diagonal neighbour also reached through a shared side neighbour is skipped,
        # so staircase steps do not look like junctions
        nbrs[p] = [(r + dr, c + dc) for dr, dc in _NB if (r + dr, c + dc) in pts and not (
            dr and dc and ((r + dr, c) in pts or (r, c + dc) in pts))]
    nodes = {p for p, n in nbrs.items() if len(n) != 2}
    used = set()                               # edges as frozensets
    chains = []

    def walk(a, b):
        ch = [a, b]
        used.add(frozenset((a, b)))
        prev, cur = a, b
        while cur not in nodes:
            nxt = [q for q in nbrs[cur] if q != prev and frozenset((cur, q)) not in used]
            if not nxt:
                break
            q = nxt[0]
            used.add(frozenset((cur, q)))
            ch.append(q)
            prev, cur = cur, q
            if cur == a:
                break
        return ch

    for n in nodes:
        for q in nbrs[n]:
            if frozenset((n, q)) not in used:
                chains.append(walk(n, q))
    for p in pts:                              # closed loops with no node
        for q in nbrs[p]:
            if frozenset((p, q)) not in used:
                nodes.add(p)
                chains.append(walk(p, q))
    return chains


# ------------------------------------------------------------------ polylines
def simplify(pts, tol):
    """Douglas-Peucker on [(x, y), ...]."""
    if len(pts) < 3:
        return list(pts)
    a, b = np.array(pts[0], float), np.array(pts[-1], float)
    d = b - a
    L = math.hypot(*d)
    P = np.array(pts, float)
    if L == 0:
        dist = np.hypot(*(P - a).T)
    else:
        dist = np.abs(d[0] * (P[:, 1] - a[1]) - d[1] * (P[:, 0] - a[0])) / L
    i = int(dist.argmax())
    if dist[i] > tol:
        return simplify(pts[:i + 1], tol)[:-1] + simplify(pts[i:], tol)
    return [pts[0], pts[-1]]


def length(pts):
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
               for i in range(len(pts) - 1))


def azimuth(p, q):
    """Axial azimuth (0-180 degrees clockwise from north) from p to q."""
    return math.degrees(math.atan2(q[0] - p[0], q[1] - p[1])) % 180.0


def adiff(a, b):
    """Difference of two axial directions (0-90)."""
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _end_dir(pts, at_end, span):
    """Axial direction of the last `span` metres at one end."""
    seq = pts[::-1] if not at_end else pts
    q = seq[-1]
    acc = 0.0
    for i in range(len(seq) - 2, -1, -1):
        acc += math.hypot(seq[i + 1][0] - seq[i][0], seq[i + 1][1] - seq[i][1])
        p = seq[i]
        if acc >= span:
            break
    return azimuth(p, q)


def join_lines(lines, gap, angle_tol, span=15.0):
    """Join polylines whose ends line up across a gap (closest pairs first)."""
    lines = [list(l) for l in lines if len(l) >= 2]
    cell = max(gap, 1e-6)
    while True:
        grid = {}
        for i, l in enumerate(lines):
            for e in (0, 1):
                p = l[-1] if e else l[0]
                grid.setdefault((int(p[0] // cell), int(p[1] // cell)), []).append((i, e))
        cands = []
        for i, l in enumerate(lines):
            for ea in (0, 1):
                pa = l[-1] if ea else l[0]
                gx, gy = int(pa[0] // cell), int(pa[1] // cell)
                for kx in (-1, 0, 1):
                    for ky in (-1, 0, 1):
                        for j, eb in grid.get((gx + kx, gy + ky), ()):
                            if j <= i:
                                continue
                            pb = lines[j][-1] if eb else lines[j][0]
                            d = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                            if d > gap:
                                continue
                            da, db = _end_dir(l, ea, span), _end_dir(lines[j], eb, span)
                            if adiff(da, db) > angle_tol:
                                continue
                            # the other end must lie near the line's continuation
                            # (small offsets allowed where lines cross)
                            t = math.radians(da)
                            off = abs((pb[0] - pa[0]) * math.cos(t) -
                                      (pb[1] - pa[1]) * math.sin(t))
                            if off > max(2.0, d * math.sin(math.radians(angle_tol))):
                                continue
                            cands.append((d, i, ea, j, eb))
        if not cands:
            return lines
        cands.sort()
        busy = set()
        merged = {}
        for d, i, ea, j, eb in cands:
            if i in busy or j in busy:
                continue
            busy.update((i, j))
            a = lines[i] if ea else lines[i][::-1]
            b = lines[j] if not eb else lines[j][::-1]
            merged[i] = a + b
            merged[j] = None
        lines = [merged.get(k, l) for k, l in enumerate(lines) if merged.get(k, 0) is not None]


def trace(score, ang, gt, threshold=2.5, min_len=40.0, gap=15.0, angle_tol=15.0,
          keep_dirs=None, dir_tol=20.0, edge_mask=None):
    """Candidate tile lines from the line-strength score.

    Returns [{"pts": [(x, y), ...], "length", "azimuth", "score"}] in map units
    (metres), longest first. keep_dirs: azimuths (deg) to keep, others dropped.
    """
    dx = gt[1]
    b = np.isfinite(score) & (score >= threshold)
    if edge_mask is not None:
        b &= edge_mask
    if keep_dirs:
        ok = np.zeros_like(b)
        a = np.nan_to_num(ang)
        for d in keep_dirs:
            dd = np.abs(a - d) % 180.0
            ok |= np.minimum(dd, 180.0 - dd) <= dir_tol
        b &= ok
    sk = skeletonize(b)
    chains = trace_skeleton(sk)

    def xy(rc):
        return (gt[0] + (rc[1] + 0.5) * gt[1] + (rc[0] + 0.5) * gt[2],
                gt[3] + (rc[1] + 0.5) * gt[4] + (rc[0] + 0.5) * gt[5])

    pieces = []
    for ch in chains:
        if len(ch) < 3:
            continue
        p = simplify([xy(rc) for rc in ch], 1.5 * dx)
        if length(p) >= 3 * dx:
            pieces.append(p)
    lines = join_lines(pieces, gap, angle_tol)
    out = []
    inv = 1.0 / dx
    for p in lines:
        p = simplify(p, 1.5 * dx)
        L = length(p)
        if L < min_len:
            continue
        # straightness: drop wiggly chains (crop rows edges, field roads curve too, but rarely)
        chord = math.hypot(p[-1][0] - p[0][0], p[-1][1] - p[0][1])
        vals = []
        for i in range(len(p) - 1):
            n = max(1, int(math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1]) * inv))
            for t in range(n):
                x = p[i][0] + (p[i + 1][0] - p[i][0]) * t / n
                y = p[i][1] + (p[i + 1][1] - p[i][1]) * t / n
                c = int((x - gt[0]) / gt[1])
                r = int((y - gt[3]) / gt[5])
                if 0 <= r < score.shape[0] and 0 <= c < score.shape[1] and \
                        np.isfinite(score[r, c]):
                    vals.append(score[r, c])
        out.append({"pts": p, "length": L, "azimuth": azimuth(p[0], p[-1]),
                    "score": float(np.mean(vals)) if vals else None,
                    "straightness": chord / L if L else 0.0})
    out.sort(key=lambda d: -d["length"])
    return out


# ------------------------------------------------------------------ patterns
def directions(lines, max_dirs=3, bin_deg=5.0, min_share=0.15):
    """Dominant line directions, weighted by length: [(azimuth, share), ...]."""
    nb = int(180 / bin_deg)
    h = np.zeros(nb)
    for l in lines:
        h[int(l["azimuth"] // bin_deg) % nb] += l["length"]
    if h.sum() <= 0:
        return []
    hs = (np.roll(h, 1) + 2 * h + np.roll(h, -1)) / 4.0     # circular smoothing
    tot = h.sum()
    out = []
    for _ in range(max_dirs):
        i = int(hs.argmax())
        if hs[i] <= 0:
            break
        # share = lines within +-2 bins
        idx = [(i + k) % nb for k in range(-2, 3)]
        share = h[idx].sum() / tot
        if share < min_share:
            break
        # length-weighted mean azimuth near the peak
        c = (i + 0.5) * bin_deg
        num = den = 0.0
        for l in lines:
            d = ((l["azimuth"] - c + 90) % 180) - 90
            if abs(d) <= 2.5 * bin_deg:
                num += d * l["length"]
                den += l["length"]
        out.append(((c + num / den) % 180.0 if den else c, share))
        hs[idx] = 0
        h[idx] = 0
    return out


def spacing(lines, az, tol=15.0, min_s=5.0, max_s=60.0, bin_m=0.5):
    """Spacing (m) of parallel lines near azimuth az.

    Projects points every metre along each line onto the axis across the
    direction, and finds the first strong autocorrelation peak between min_s and
    max_s. Also returns the median gap between neighbouring lines that overlap
    along their length. Returns (spacing_acf or None, median_gap or None, n_lines).
    """
    t = math.radians(az)
    ux, uy = math.sin(t), math.cos(t)              # along (x east, y north)
    sel = [l for l in lines if adiff(l["azimuth"], az) <= tol]
    if len(sel) < 3:
        return None, None, len(sel)
    offs = []
    spans = []
    longest = max(l["length"] for l in sel)
    for l in sel:
        p = l["pts"]
        o_line = []
        for i in range(len(p) - 1):
            n = max(1, int(math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1])))
            for k in range(n):
                x = p[i][0] + (p[i + 1][0] - p[i][0]) * k / n
                y = p[i][1] + (p[i + 1][1] - p[i][1]) * k / n
                o_line.append(-x * uy + y * ux)
        offs.extend(o_line)
        along = [x * ux + y * uy for x, y in p]
        if l["length"] >= 0.4 * longest:          # neighbours: the main lines only
            spans.append((float(np.mean(o_line)), min(along), max(along)))
    offs = np.array(offs)
    lo = offs.min()
    nb = int((offs.max() - lo) / bin_m) + 1
    h = np.bincount(((offs - lo) / bin_m).astype(int), minlength=nb).astype(float)
    h -= h.mean()
    n = len(h)
    f = np.fft.rfft(h, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    s_acf = None
    if ac[0] > 0:
        ac /= ac[0]
        i0, i1 = int(min_s / bin_m), min(int(max_s / bin_m), n - 2)
        peaks = [i for i in range(max(i0, 1), i1 + 1)
                 if ac[i] > ac[i - 1] and ac[i] >= ac[i + 1] and ac[i] > 0.1]
        best = None
        if peaks:
            top = max(ac[i] for i in peaks)
            best = next(i for i in peaks if ac[i] >= 0.6 * top)
        if best is not None:
            s_acf = best * bin_m
    # neighbour gaps between overlapping lines
    spans.sort()
    gaps = []
    for i, (o, a0, a1) in enumerate(spans):
        for o2, b0, b1 in spans[i + 1:]:
            if min(a1, b1) - max(a0, b0) > 10 and o2 - o >= min_s * 0.6:
                if o2 - o <= max_s:
                    gaps.append(o2 - o)
                break
    return s_acf, (float(np.median(gaps)) if gaps else None), len(sel)
