"""Saturated buffer hydraulics and nitrate removal (pure Python, no QGIS).

Units: feet, days, mg/L. Heads are heights of the water above the restrictive
layer: h1 at the distribution pipe, h2 at the channel. Flow is steady and
one-dimensional from the pipe to the channel (Dupuit), with first-order nitrate
removal, after McEachran et al. (2020), J. Environ. Qual. 49:1624-1632.
"""
import math

FT_PER_M = 1.0 / 0.3048
SQ_FT_PER_ACRE = 43560.0
LB_PER_CUFT_MGL = 6.2428e-5                 # lb in 1 cu ft at 1 mg/L
KSAT_UMS_TO_FT_DAY = 0.0864 * FT_PER_M      # um/s -> ft/day
U_OPT = 1.2564312                           # root of exp(u) = 1 + 2u
NOMINAL_SIZES = (4, 5, 6, 8, 10, 12, 15)


def unit_flow(k, h1, h2, width):
    """Flow into the buffer per foot of distribution pipe (sq ft/day), eq. 3."""
    if h1 <= h2 or width <= 0:
        return 0.0
    return k * (h1 * h1 - h2 * h2) / (2.0 * width)


def residence_days(k, h1, h2, width, porosity):
    """Travel time from the pipe to the channel (days), eq. 5."""
    if h1 <= h2 or k <= 0:
        return math.inf
    return (4.0 / 3.0) * porosity * width * width * (h1 ** 3 - h2 ** 3) / (
        k * (h1 * h1 - h2 * h2) ** 2)


def removal_fraction(lam, days):
    """Share of the nitrate entering the buffer that is removed, eq. 4."""
    return 1.0 if math.isinf(days) else 1.0 - math.exp(-lam * days)


def optimal_width(k, h1, h2, porosity, lam):
    """Width (ft) that removes the most nitrate while the tile flow exceeds
    the capacity of the buffer, eq. 6."""
    if h1 <= h2 or lam <= 0 or porosity <= 0:
        return None
    return math.sqrt(0.75 * U_OPT * k * (h1 * h1 - h2 * h2) ** 2 /
                     (porosity * lam * (h1 ** 3 - h2 ** 3)))


def water_height(x, width, h1, h2):
    """Height of the water table above the restrictive layer, x ft from the pipe."""
    return math.sqrt(max(h1 * h1 - (h1 * h1 - h2 * h2) * x / width, 0.0))


def system_capacity(acres, coef_in_day):
    """Drainage system capacity (cu ft/day): drained area x drainage coefficient."""
    return acres * SQ_FT_PER_ACRE * coef_in_day / 12.0


def roughness(d_in):
    """Manning n of single-wall tubing, as Routine K of the Illini Drainage Tools."""
    return 0.015 if d_in <= 8 else (0.017 if d_in <= 12 else 0.020)


def distribution_head_loss(q_cuft_day, length, d_in):
    """Friction loss (ft) along a distribution pipe that loses its flow evenly:
    a third of the loss with the whole flow carried to the end."""
    d = d_in / 12.0
    cfs = q_cuft_day / 86400.0
    area = math.pi * d * d / 4.0
    sf = (cfs * roughness(d_in) / (1.49 * area * (d / 4.0) ** (2.0 / 3.0))) ** 2
    return sf * length / 3.0


def distribution_pipe_size(q_cuft_day, length, max_loss=0.1):
    """Smallest size (in) with no more than max_loss ft of friction, or None."""
    for s in NOMINAL_SIZES:
        if distribution_head_loss(q_cuft_day, length, s) <= max_loss:
            return s
    return None
