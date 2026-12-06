"""TikTok Creative Center — popular hashtags (7-day window)."""
from __future__ import annotations

from typing import Any

from ..models import RawSignal
from .base import BaseSource, as_number

API_URL = "https://ads.tiktok.com/creative_radar_api/v1/popular_trend/hashtag/list"
REFERER = "https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en"


def _item_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("data_list", "list", "rows", "items"):
        nested = payload.get(key)
        if isinstance(nested, list):
            return [x for x in nested if isinstance(x, dict)]
    data = payload.get("data")
    if isinstance(data, dict):
        return _item_list(data)
    return []


class TikTokSource(BaseSource):
    name = "tiktok"
    platform = "tiktok"
    host = "ads.tiktok.com"

    async def _gather(self) -> list[RawSignal]:
        payload = await self._get_json(
            API_URL,
            params={
                "period": "7",
                "country_code": "US",
                "page": "1",
                "page_size": "50",
                "sort_by": "popular",
            },
            headers={"Referer": REFERER, "Accept": "application/json"},
        )

        signals: list[RawSignal] = []
        for rank, item in enumerate(_item_list(payload), start=1):
            keyword = (
                item.get("hashtag_name")
                or item.get("hashtagName")
                or item.get("keyword")
                or item.get("title")
                or ""
            )
            if not keyword:
                continue
            volume = as_number(
                item.get("video_views")
                or item.get("videoViews")
                or item.get("view_count")
                or item.get("publish_cnt")
            )
            growth = as_number(item.get("growth_rate") or item.get("growthRate"))
            signals.append(
                RawSignal(
                    keyword=str(keyword),
                    platform=self.platform,
                    category="hashtag",
                    volume_estimate=int(volume),
                    growth_rate=growth / 100.0 if growth > 10 else growth,
                    competition=0.5,  # unknown for hashtags — neutral
                    metadata={
                        "rank": item.get("rank", rank),
                        "publish_cnt": as_number(item.get("publish_cnt")),
                        "source_url": REFERER,
                    },
                )
            )
        return signals
