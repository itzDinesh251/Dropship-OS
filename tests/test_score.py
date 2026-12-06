"""Tests for the trend scoring function and its weights."""
from __future__ import annotations

import math

import pytest

from trend_discovery.score import (
    COMPETITION_WEIGHT,
    GROWTH_WEIGHT,
    VOLUME_WEIGHT,
    clamp01,
    normalize_growth,
    normalize_volume,
    score_trend,
)


def test_weights_sum_to_one() -> None:
    assert GROWTH_WEIGHT + VOLUME_WEIGHT + COMPETITION_WEIGHT == pytest.approx(1.0)


# -- normalization -----------------------------------------------------------


def test_normalize_growth_curve() -> None:
    assert normalize_growth(0) == 0.0
    assert normalize_growth(-3) == 0.0
    assert normalize_growth(1) == pytest.approx(1 - math.exp(-1))
    assert normalize_growth(3) == pytest.approx(1 - math.exp(-3))
    # saturating curve: approaches (and in float64 reaches) 1.0, never exceeds it
    assert normalize_growth(10_000) == 1.0
    assert normalize_growth(1e300) <= 1.0


def test_normalize_volume_log_scale() -> None:
    assert normalize_volume(0) == 0.0
    assert normalize_volume(-5) == 0.0
    assert normalize_volume(9_999_999) == pytest.approx(1.0)
    assert normalize_volume(10**9) == 1.0  # clamped
    # log scale: 10k is well above zero, far below one
    assert 0.5 < normalize_volume(10_000) < 0.8


# -- exact scores ------------------------------------------------------------


def test_all_penalties_zero() -> None:
    # no growth, no volume, fully saturated competition -> 0
    assert score_trend(0.0, 0, 1.0) == pytest.approx(0.0)


def test_competition_term_alone() -> None:
    # wide-open competition with no other signal -> just the 0.3 weight
    assert score_trend(0.0, 0, 0.0) == pytest.approx(0.3)


def test_weighted_sum_matches_formula() -> None:
    growth, volume, competition = 1.0, 9_999_999, 0.0
    expected = (
        GROWTH_WEIGHT * (1 - math.exp(-1))
        + VOLUME_WEIGHT * 1.0
        + COMPETITION_WEIGHT * 1.0
    )
    assert score_trend(growth, volume, competition) == pytest.approx(expected)
    assert score_trend(growth, volume, competition) == pytest.approx(0.8528, abs=1e-4)


def test_ceiling_is_one() -> None:
    assert score_trend(100.0, 10**9, 0.0) == pytest.approx(1.0)
    assert score_trend(100.0, 10**9, -4.0) == pytest.approx(1.0)  # clamped


# -- monotonicity (the weights must actually move the score) -----------------


def test_more_growth_increases_score() -> None:
    low = score_trend(0.1, 100_000, 0.5)
    high = score_trend(2.0, 100_000, 0.5)
    assert high > low
    delta = high - low
    assert delta == pytest.approx(GROWTH_WEIGHT * ((1 - math.exp(-2.0)) - (1 - math.exp(-0.1))))


def test_more_volume_increases_score() -> None:
    assert score_trend(1.0, 10_000_000, 0.5) > score_trend(1.0, 1_000, 0.5)


def test_more_competition_decreases_score() -> None:
    open_ = score_trend(1.0, 1_000_000, 0.0)
    closed = score_trend(1.0, 1_000_000, 1.0)
    assert open_ > closed
    assert open_ - closed == pytest.approx(COMPETITION_WEIGHT)


def test_score_always_within_bounds() -> None:
    for growth in (-5, 0, 0.5, 50, 1e9):
        for volume in (0, 1, 10**6, 10**12):
            for competition in (-1, 0, 0.5, 1, 2):
                value = score_trend(growth, volume, competition)
                assert 0.0 <= value <= 1.0


def test_clamp01() -> None:
    assert clamp01(-3) == 0.0
    assert clamp01(0.25) == 0.25
    assert clamp01(42) == 1.0
    assert clamp01(float("nan")) == 0.0
