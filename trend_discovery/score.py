"""Trend scoring.

score = growth_rate * 0.4 + volume_score * 0.3 + (1 - competition) * 0.3

`growth_rate` and `volume_estimate` are normalized to [0, 1] first:

* growth uses a saturating exponential ``1 - e^-g`` so a 100% growth rate
  scores 0.63 and extreme growth asymptotically approaches 1.0 without any
  single runaway outlier pinning everything else at zero.
* volume uses a log10 scale against a 10M reference, so 10k searches and
  10M searches are comparable rather than four orders of magnitude apart.

`competition` is expected in [0, 1] (0 = wide open, 1 = saturated) and is
clamped defensively.
"""
from __future__ import annotations

import math

GROWTH_WEIGHT = 0.4
VOLUME_WEIGHT = 0.3
COMPETITION_WEIGHT = 0.3

#: log10 scale ceiling: a volume of 10^7 - 1 normalizes to 1.0
_VOLUME_REFERENCE = 7.0

_MAX_GROWTH = 100.0


def normalize_growth(growth_rate: float) -> float:
    """Map a raw growth rate to [0, 1] with a saturating exponential."""
    g = float(growth_rate)
    if g != g or g in (float("inf"), float("-inf")):  # NaN / inf guard
        return 0.0
    if g <= 0:
        return 0.0
    if g > _MAX_GROWTH:
        g = _MAX_GROWTH
    return 1.0 - math.exp(-g)


def normalize_volume(volume_estimate: int) -> float:
    """Map an absolute volume to [0, 1] on a log10 scale."""
    try:
        v = int(volume_estimate)
    except (TypeError, ValueError):
        return 0.0
    if v <= 0:
        return 0.0
    return min(1.0, math.log10(v + 1) / _VOLUME_REFERENCE)


def clamp01(value: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    if v != v:  # NaN
        return 0.0
    return min(1.0, max(0.0, v))


def score_trend(growth_rate: float, volume_estimate: int, competition: float) -> float:
    """Return a 0-1 score: weighted growth, volume and inverted competition."""
    growth_score = normalize_growth(growth_rate)
    volume_score = normalize_volume(volume_estimate)
    competition_score = clamp01(competition)

    value = (
        GROWTH_WEIGHT * growth_score
        + VOLUME_WEIGHT * volume_score
        + COMPETITION_WEIGHT * (1.0 - competition_score)
    )
    return clamp01(value)
