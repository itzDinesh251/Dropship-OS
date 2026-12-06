"""Google Trends — rising queries.

Primary path: the explore → related-searches widget flow, which returns
"Rising" related queries with growth values (+450%, Breakout).
Fallback: /trends/api/dailytrends, which needs no seed keyword.

Both endpoints are XSSI-prefixed (``)]}'``) — stripped before JSON parsing.
"""
from __future__ import annotations

import json
from typing import Any

from ..models import RawSignal
from .base import BaseSource, as_number

EXPLORE_URL = "https://trends.google.com/trends/api/explore"
RELATED_URL = "https://trends.google.com/trends/api/widgetdata/relatedsearches"
DAILY_URL = "https://trends.google.com/trends/api/dailytrends"


def _strip_xssi(text: str) -> str:
    text = text.lstrip()
    if text.startswith(")]}'"):
        text = text.split("\n", 1)[-1]
    return text


def _parse_growth(formatted: str, raw: Any) -> float:
    """'+450%' → 4.5; 'Breakout' → 5.0. Google reports percentages."""
    if formatted and "breakout" in str(formatted).lower():
        return 5.0
    value = as_number(raw) if raw not in (None, "") else 0.0
    if value == 0.0:
        value = as_number(formatted)
    return abs(value) / 100.0


class GoogleTrendsSource(BaseSource):
    name = "google-trends"
    platform = "google_trends"
    host = "trends.google.com"

    def __init__(self, *, geo: str = "US", seeds: list[str] | None = None,
                 max_seeds: int = 3, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.geo = geo
        self.seeds = seeds or ["dropshipping", "tiktok shop", "viral products"]
        self.max_seeds = int(max_seeds)

    async def _gather(self) -> list[RawSignal]:
        signals = await self._rising_queries()
        if not signals:
            signals = await self._daily_trends()
        return signals

    # -- rising queries (explore + relatedsearches widget) --------------------

    async def _rising_queries(self) -> list[RawSignal]:
        out: list[RawSignal] = []
        for seed in self.seeds[: self.max_seeds]:
            try:
                widget = await self._find_related_widget(seed)
                if not widget:
                    continue
                out.extend(await self._related_queries(seed, widget))
            except Exception as exc:  # noqa: BLE001 - one seed failing must not kill the rest
                self.log.debug("google trends seed %r failed: %s", seed, exc)
        return out

    async def _find_related_widget(self, keyword: str) -> dict[str, Any] | None:
        req = {
            "comparisonItem": [{"keyword": keyword, "geo": self.geo, "time": "today 12-m"}],
            "category": 0,
            "property": "",
        }
        text = await self._get_text(
            EXPLORE_URL,
            params={"req": json.dumps(req), "tz": "-480", "hl": "en-US"},
        )
        payload = json.loads(_strip_xssi(text))
        for widget in payload.get("widgets", []):
            if widget.get("id") == "RELATED_QUERIES" and widget.get("token"):
                return widget
        return None

    async def _related_queries(self, keyword: str, widget: dict[str, Any]) -> list[RawSignal]:
        text = await self._get_text(
            RELATED_URL,
            params={
                "req": json.dumps(widget.get("request", {})),
                "token": widget["token"],
                "tz": "-480",
                "hl": "en-US",
            },
        )
        payload = json.loads(_strip_xssi(text))
        out: list[RawSignal] = []
        ranked_lists = payload.get("default", {}).get("rankedList", [])
        for ranked in ranked_lists:
            rising = "rising" in str(ranked.get("title", "")).lower()
            for entry in ranked.get("rankedKeyword", []):
                query = entry.get("query")
                if not query:
                    continue
                out.append(
                    RawSignal(
                        keyword=str(query),
                        platform=self.platform,
                        category=f"rising:{keyword}",
                        volume_estimate=0,
                        growth_rate=_parse_growth(
                            entry.get("formattedValue", ""), entry.get("value")
                        ),
                        competition=0.4 if rising else 0.5,
                        metadata={
                            "seed": keyword,
                            "kind": "rising" if rising else "top",
                            "formatted_value": entry.get("formattedValue"),
                        },
                    )
                )
        return out

    # -- fallback: daily trends ----------------------------------------------

    async def _daily_trends(self) -> list[RawSignal]:
        text = await self._get_text(DAILY_URL, params={"geo": self.geo, "hl": "en-US"})
        payload = json.loads(_strip_xssi(text))
        out: list[RawSignal] = []
        days = payload.get("default", {}).get("trendingSearchesDays", [])
        for day in days:
            date = day.get("date", "")
            for entry in day.get("trendingSearches", []):
                query = (entry.get("title") or {}).get("query")
                if not query:
                    continue
                traffic = as_number(entry.get("formattedTraffic"))
                out.append(
                    RawSignal(
                        keyword=str(query),
                        platform=self.platform,
                        category="daily_trends",
                        volume_estimate=int(traffic * 1000),  # "200K+" style values
                        growth_rate=1.0,  # trending today implies strong recent growth
                        competition=0.5,
                        metadata={"date": date, "formatted_traffic": entry.get("formattedTraffic")},
                    )
                )
        return out
