"""Pinterest Trends — trending searches/interests.

Best-effort: reads the trends.pinterest.com page payload (Next.js
``__NEXT_DATA__`` / ``__INITIAL_STATE__`` blobs) and walks it for named,
quantified trend entries. Any failure degrades to an empty result.
"""
from __future__ import annotations

from typing import Any

from ..models import RawSignal
from .base import BaseSource, as_number, extract_json_blob

TRENDS_URL = "https://trends.pinterest.com/"

_BLOB_MARKERS = (
    '<script id="__NEXT_DATA__" type="application/json">',
    'window.__INITIAL_STATE__ = ',
    '__NEXT_DATA__ = ',
)

_NAME_KEYS = ("keyword", "trend_name", "trendName", "query", "name", "title")
_VOLUME_KEYS = ("volume", "search_volume", "searchVolume", "searches", "count", "impressions")
_GROWTH_KEYS = ("growth", "growth_rate", "growthRate", "pct_growth", "percent_change", "change")

_MAX_DEPTH = 9


def _walk_trends(node: Any, out: list[dict[str, Any]], depth: int = 0) -> None:
    if depth > _MAX_DEPTH:
        return
    if isinstance(node, dict):
        name = None
        for key in _NAME_KEYS:
            value = node.get(key)
            if isinstance(value, str) and 2 <= len(value) <= 90:
                name = value
                break
        if name:
            volume = 0
            growth = 0.0
            for key in _VOLUME_KEYS:
                if key in node:
                    volume = int(as_number(node[key]))
                    break
            for key in _GROWTH_KEYS:
                if key in node:
                    growth = as_number(node[key])
                    break
            if volume > 0 or growth != 0.0:
                out.append({"name": name, "volume": volume, "growth": growth, "node": node})
        for value in node.values():
            _walk_trends(value, out, depth + 1)
    elif isinstance(node, list):
        for value in node:
            _walk_trends(value, out, depth + 1)


class PinterestTrendsSource(BaseSource):
    name = "pinterest-trends"
    platform = "pinterest"
    host = "trends.pinterest.com"

    async def _gather(self) -> list[RawSignal]:
        html = await self._get_text(TRENDS_URL, headers={"Accept": "text/html"})

        blob: Any = None
        for marker in _BLOB_MARKERS:
            blob = extract_json_blob(html, marker)
            if blob is not None:
                break
        if blob is None:
            self.log.warning("pinterest trends: no embedded data blob found")
            return []

        found: list[dict[str, Any]] = []
        _walk_trends(blob, found)

        signals: list[RawSignal] = []
        seen: set[str] = set()
        for entry in found:
            key = entry["name"].strip().lower()
            if key in seen:
                continue
            seen.add(key)
            growth = entry["growth"]
            signals.append(
                RawSignal(
                    keyword=entry["name"],
                    platform=self.platform,
                    category="trending_search",
                    volume_estimate=entry["volume"],
                    growth_rate=growth / 100.0 if abs(growth) > 10 else growth,
                    competition=0.4,  # Pinterest demand is usually under-supplied
                    metadata={"source_url": TRENDS_URL},
                )
            )
        return signals
