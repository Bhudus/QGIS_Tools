"""Run: python3 saturated_buffer/test/test_core.py (no QGIS needed)."""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core import hydraulics as H, siting as S, soil as So  # noqa: E402


def close(a, b, rel=1e-3):
    assert abs(a - b) <= rel * max(abs(b), 1e-12), (a, b)


def test_optimum_is_the_maximum():
    k, h1, h2, ne, lam = 2.0, 6.0, 1.5, 0.1, 0.1
    def removed(w):
        return H.unit_flow(k, h1, h2, w) * H.removal_fraction(
            lam, H.residence_days(k, h1, h2, w, ne))
    best = max((removed(w / 100.0), w / 100.0) for w in range(100, 30000))[1]
    close(H.optimal_width(k, h1, h2, ne, lam), best, 2e-3)
    close(math.sqrt(0.75 * H.U_OPT), 0.97, 2e-3)        # McEachran et al., eq. 6


def test_residence_by_integration():
    k, h1, h2, w, ne = 1.5, 7.0, 2.0, 40.0, 0.12
    q, n = H.unit_flow(k, h1, h2, w), 20000
    t = sum(ne * H.water_height((i + .5) * w / n, w, h1, h2) / q * w / n for i in range(n))
    close(H.residence_days(k, h1, h2, w, ne), t, 1e-4)


def test_published_sites():
    """Confined form, eq. 8, is close to eq. 6 for the BC-1 site (dh/h2 about 0.3)."""
    k, dh, lam = 0.52, 1.38, 0.0834
    h2 = dh / 0.3
    close(H.optimal_width(k, h2 + dh, h2, 0.1, lam), 1.12 * math.sqrt(k * dh / (0.1 * lam)), .03)


def test_distribution_loss():
    """A third of the full-flow loss: sum it over small steps."""
    q, L, d, n = 5000.0, 800.0, 4, 4000
    full = 3.0 * H.distribution_head_loss(q, L, d) / L
    loss = sum(full * (1 - (i + .5) / n) ** 2 * L / n for i in range(n))
    close(H.distribution_head_loss(q, L, d), loss)


def test_soil():
    hz = [{"top": 0, "bottom": 30, "ksat": 9.0, "om": 4.0},
          {"top": 30, "bottom": 100, "ksat": 9.0, "om": 2.0},
          {"top": 100, "bottom": 200, "ksat": 0.9, "om": 0.5}]
    s = So.summarize(hz, None, 1.0, 100 / 30.48)
    close(s["k"], 9.0 * 0.28346, 1e-3)
    close(s["om"], (4 * 30 + 2 * 46.2) / 76.2)
    assert not s["mapped"] and not s["high_k"]
    assert So.summarize(hz, 150, 1.0, 5.0)["mapped"]
    assert So.summarize([], None, 1.0, 5.0) is None


# a straight ditch along y = 0, 5 ft deep, banks at 2:1 from a 4 ft bottom
def _ground(x, y):
    d = abs(y)
    z = 95.0 if d <= 2 else min(95.0 + (d - 2) / 2.0, 100.0)
    return z + 0.001 * x


SOIL = {"k": 2.0, "restr": 7.0, "mapped": True, "om": 3.0, "high_k": False}
P = {"wt": 1.0, "max_bank": 8.0, "min_om": 1.2, "porosity": 0.1, "lam": 0.1, "conc": 12.0,
     "level_step": 1.0, "max_len": 1000.0, "min_len": 100.0, "start_gap": 100.0,
     "target_share": 1.0, "capacity": H.system_capacity(40, 0.375)}


def _stations(width, soil=SOIL, n=81):
    ch = S.Channel([(0, 0), (500, 0), (2000, 0)])
    out = []
    for i in range(n):
        sec = S.bank_section(ch, i * 25.0, 1, _ground, 1.0)
        out.append(S.rate_station(sec, width, _ground, soil, P))
    return out


def test_bank():
    st = _stations(40.0)[40]
    assert 10.0 <= st["top_off"] <= 12.5, st["top_off"]
    close(st["bank"], 5.0, 0.11)
    assert st["status"] == S.OK, st["reasons"]
    close(st["xy"][1], st["top_off"] + 40.0)
    close(st["h1"], 6.0)
    close(st["h2"], 2.0, 0.02)


def test_site():
    sts = _stations(40.0)
    d = S.design_site(sts, 1000.0, 40.0, P)
    close(d["length"], 1000.0)
    assert d["share"] < 1.0 and len(d["reaches"]) == 1 and d["fall"] <= 1.0 + 1e-9
    # level at 1 ft below the lowest ground of the reach
    lowest = min(s["ground"] for r in d["reaches"] for s in r["pts"])
    close(d["reaches"][0]["level"], lowest - 1.0)
    q = sum(H.unit_flow(2.0, s["h1"], s["h2"], 40.0) for s in d["reaches"][0]["pts"]) / 41 * 1000
    close(d["q"], q, 0.01)
    assert d["size"] == H.distribution_pipe_size(d["q"] / 2, 500.0)     # 500 ft each way
    # a smaller target stops the pipe early
    p2 = dict(P, target_share=0.01)
    assert S.design_site(sts, 1000.0, 40.0, p2)["length"] < d["length"]


def test_reaches_and_gaps():
    sts = _stations(40.0)
    for s in sts:                                   # 10x the fall: 1% along the channel
        s["ground"] += 0.009 * s["s"]
    r = S.level_reaches(sts, 20, 60, 1000.0, 1.0)
    assert len(r) == 10 or len(r) == 11, r
    cover = sorted(r)
    assert cover[0][0] == 20 and cover[-1][1] == 60
    assert all(a[1] == b[0] for a, b in zip(cover, cover[1:]))
    sts = _stations(40.0)
    sts[45]["status"] = S.NO
    assert S.choose_run(sts, 1000.0, 1e9, 1e12, 100.0) == (0, 44)
    assert S.choose_run([None] * 81, 1000.0, 1e9, 1e12, 100.0) is None


def test_rejections():
    assert _stations(40.0, dict(SOIL, om=0.8))[5]["status"] == S.NO
    assert _stations(40.0, dict(SOIL, mapped=False))[5]["status"] == S.CHECK
    assert S.design_site(_stations(40.0, None), 1000.0, 40.0, P) is None


def test_backwater():
    line = [(0, 0, 94.0, 99.0), (1000, 0, 104.0, 109.0)]
    wet, shallow = S.backed_up_tile([line], 98.0, 3.0)
    close(wet, 400.0, 0.04)
    close(shallow, 200.0, 0.06)


if __name__ == "__main__":
    for name, f in sorted(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
