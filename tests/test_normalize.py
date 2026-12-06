"""Tests for the unified schema normalization."""
from __future__ import annotations

from datetime import datetime, timezone

from trend_discovery.models import UNIFIED_SCHEMA_FIELDS, RawSignal
from trend_discovery.normalize import normalize_keyword, normalize_signal


def test_keyword_normalization() -> None:
    assert normalize_keyword("  #Summer   Style ") == "summer style"
    assert normalize_keyword("##Double Hash") == "double hash"
    assert normalize_keyword(None) == ""
    assert normalize_keyword("   ") == ""
    assert normalize_keyword(12345) == "12345"


def test_signal_follows_unified_schema() -> None:
    trend = normalize_signal(
        RawSignal(
            keyword=" LED Sunset Lamp ",
            platform="TikTok",
            category="#Lighting",
            volume_estimate=4820000,
            growth_rate=1.25,
            competition=0.4,
            timestamp=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
            metadata={"views": 4820000},
        )
    )
    assert trend is not None
    payload = trend.to_dict()
    for field in UNIFIED_SCHEMA_FIELDS:
        assert field in payload
    assert payload["keyword"] == "led sunset lamp"
    assert payload["platform"] == "tiktok"
    assert payload["category"] == "lighting"
    assert payload["volume_estimate"] == 4820000
    assert payload["growth_rate"] == 1.25
    assert payload["competition"] == 0.4
    assert payload["timestamp"] == "2026-12-06T12:00:00+00:00"
    assert payload["metadata"] == {"views": 4820000}


def test_empty_keyword_is_dropped() -> None:
    assert normalize_signal(RawSignal(keyword="   #  ", platform="tiktok")) is None
    assert normalize_signal(RawSignal(keyword="", platform="tiktok")) is None


def test_competition_is_clamped() -> None:
    high = normalize_signal(RawSignal(keyword="x", platform="p", competition=7.5))
    low = normalize_signal(RawSignal(keyword="x", platform="p", competition=-7.5))
    assert high is not None and high.competition == 1.0
    assert low is not None and low.competition == 0.0


def test_numeric_coercion() -> None:
    trend = normalize_signal(
        RawSignal(keyword="x", platform="p", volume_estimate=12.7, growth_rate="3.5")
    )
    assert trend is not None
    assert trend.volume_estimate == 13
    assert trend.growth_rate == 3.5


def test_naive_timestamp_becomes_utc() -> None:
    trend = normalize_signal(
        RawSignal(keyword="x", platform="p", timestamp=datetime(2026, 12, 6, 8, 30))
    )
    assert trend is not None
    assert trend.timestamp.tzinfo == timezone.utc
    assert trend.day == "2026-12-06"


def test_missing_timestamp_defaults_to_now() -> None:
    trend = normalize_signal(RawSignal(keyword="x", platform="p"))
    assert trend is not None
    assert trend.timestamp.tzinfo is not None
