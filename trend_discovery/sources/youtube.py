"""YouTube — trending videos.

Default path scrapes the trending feed's ``ytInitialData`` JSON (no API key
needed). With YOUTUBE_API_KEY set, uses the official Data API v3 instead.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Any

from ..models import RawSignal
from .base import BaseSource, as_number, extract_json_blob

TRENDING_URL = "https://www.youtube.com/feed/trending"
API_URL = "https://www.googleapis.com/youtube/v3/videos"

_AGE_UNITS = {
    "second": 1 / 3600,
    "minute": 1 / 60,
    "hour": 1.0,
    "day": 24.0,
    "week": 168.0,
    "month": 720.0,
    "year": 8760.0,
}
_AGE_RE = re.compile(r"(\d+)\s*(second|minute|hour|day|week|month|year)s?", re.I)
_VIEWS_RE = re.compile(r"([\d,\.]+)\s*views?", re.I)

#: views per hour that maps to a growth rate of ~1.0 on the scoring curve
_VELOCITY_SCALE = 100_000.0


def _parse_age_hours(text: str) -> float:
    match = _AGE_RE.search(text or "")
    if not match:
        return 24.0
    return int(match.group(1)) * _AGE_UNITS[match.group(2).lower()]


def _walk_video_renderers(node: Any, out: list[dict[str, Any]], depth: int = 0) -> None:
    if depth > 12:
        return
    if isinstance(node, dict):
        for key in ("videoRenderer", "videoWithContextRenderer", "compactVideoRenderer"):
            renderer = node.get(key)
            if isinstance(renderer, dict):
                out.append(renderer)
        for value in node.values():
            _walk_video_renderers(value, out, depth + 1)
    elif isinstance(node, list):
        for value in node:
            _walk_video_renderers(value, out, depth + 1)


def _title_of(renderer: dict[str, Any]) -> str:
    title = renderer.get("title", {})
    runs = title.get("runs") if isinstance(title, dict) else None
    if runs and isinstance(runs, list):
        return str(runs[0].get("text", ""))
    if isinstance(title, dict) and title.get("simpleText"):
        return str(title["simpleText"])
    return ""


class YouTubeTrendingSource(BaseSource):
    name = "youtube-trending"
    platform = "youtube"
    host = "www.youtube.com"

    async def _gather(self) -> list[RawSignal]:
        api_key = os.environ.get("YOUTUBE_API_KEY")
        if api_key:
            return await self._gather_api(api_key)
        return await self._gather_scrape()

    # -- official API ---------------------------------------------------------

    async def _gather_api(self, api_key: str) -> list[RawSignal]:
        payload = await self._get_json(
            API_URL,
            params={
                "part": "snippet,statistics",
                "chart": "mostPopular",
                "maxResults": "50",
                "regionCode": "US",
                "key": api_key,
            },
        )
        out: list[RawSignal] = []
        for item in payload.get("items", []):
            snippet = item.get("snippet", {})
            stats = item.get("statistics", {})
            title = snippet.get("title")
            if not title:
                continue
            views = int(as_number(stats.get("viewCount")))
            published = snippet.get("publishedAt", "")
            try:
                created = datetime.fromisoformat(published.replace("Z", "+00:00"))
                age = max((datetime.now(timezone.utc) - created).total_seconds() / 3600.0, 1.0)
            except ValueError:
                age = 24.0
            out.append(self._signal(title, views, age, item.get("id"), stats))
        return out

    # -- trending page scrape -------------------------------------------------

    async def _gather_scrape(self) -> list[RawSignal]:
        html = await self._get_text(TRENDING_URL, headers={"Accept": "text/html"})
        blob = extract_json_blob(html, "var ytInitialData = ")
        if blob is None:
            self.log.warning("youtube trending: ytInitialData blob not found")
            return []

        renderers: list[dict[str, Any]] = []
        _walk_video_renderers(blob, renderers)

        out: list[RawSignal] = []
        seen: set[str] = set()
        for renderer in renderers:
            title = _title_of(renderer)
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())

            views = 0
            for key in ("viewCountText", "shortViewCountText"):
                text_node = renderer.get(key, {})
                text = text_node.get("simpleText", "") if isinstance(text_node, dict) else ""
                match = _VIEWS_RE.search(text) or _VIEWS_RE.search(str(text_node))
                if match:
                    views = int(as_number(match.group(1)))
                    break

            age_text = renderer.get("publishedTimeText", {})
            age = _parse_age_hours(
                age_text.get("simpleText", "") if isinstance(age_text, dict) else str(age_text)
            )

            video_id = renderer.get("videoId")
            out.append(self._signal(title, views, age, video_id, renderer.get("stats", {})))
        return out

    # -- shared ---------------------------------------------------------------

    def _signal(self, title: str, views: int, age_hours: float,
                video_id: Any, stats: Any) -> RawSignal:
        velocity = views / max(age_hours, 1.0)
        return RawSignal(
            keyword=title,
            platform=self.platform,
            category="trending",
            volume_estimate=max(views, 0),
            growth_rate=velocity / _VELOCITY_SCALE,
            competition=0.5,
            metadata={
                "video_id": video_id,
                "age_hours": round(age_hours, 1),
                "views_per_hour": round(velocity, 1),
                "likes": as_number((stats or {}).get("likeCount")) if isinstance(stats, dict) else 0,
            },
        )
