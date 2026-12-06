"""Reddit — rising posts/keywords in dropshipping-relevant subreddits.

Uses PRAW when REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET are set, otherwise the
public JSON endpoints (`/r/<sub>/rising.json`) with the required User-Agent.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from ..models import RawSignal, utcnow
from .base import BaseSource, as_number

DEFAULT_SUBREDDITS = ("dropship", "ecommerce", "Entrepreneur", "smallbusiness", "trending")
RISING_URL = "https://www.reddit.com/r/{sub}/rising.json"


def _age_hours(created_utc: float, now: datetime | None = None) -> float:
    now = now or utcnow()
    created = datetime.fromtimestamp(float(created_utc), tz=timezone.utc)
    return max((now - created).total_seconds() / 3600.0, 0.0)


class RedditSource(BaseSource):
    name = "reddit"
    platform = "reddit"
    host = "www.reddit.com"

    def __init__(self, *, subreddits: tuple[str, ...] | list[str] = DEFAULT_SUBREDDITS,
                 limit: int = 25, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.subreddits = list(subreddits)
        self.limit = int(limit)

    async def _gather(self) -> list[RawSignal]:
        praw_signals = self._gather_with_praw()
        if praw_signals is not None:
            return praw_signals

        out: list[RawSignal] = []
        for sub in self.subreddits:
            try:
                out.extend(await self._gather_subreddit(sub))
            except Exception as exc:  # noqa: BLE001 - one subreddit failing is not fatal
                self.log.warning("reddit r/%s failed, continuing without it: %s", sub, exc)
        return out

    # -- PRAW path ------------------------------------------------------------

    def _gather_with_praw(self) -> list[RawSignal] | None:
        client_id = os.environ.get("REDDIT_CLIENT_ID")
        client_secret = os.environ.get("REDDIT_CLIENT_SECRET")
        if not client_id or not client_secret:
            return None
        try:
            import praw  # imported lazily: optional dependency
        except ImportError:
            self.log.warning("praw not installed — falling back to Reddit public JSON")
            return None

        reddit = praw.Reddit(
            client_id=client_id,
            client_secret=client_secret,
            user_agent=os.environ.get("REDDIT_USER_AGENT", self.user_agent),
        )
        out: list[RawSignal] = []
        for sub in self.subreddits:
            try:
                for post in reddit.subreddit(sub).rising(limit=self.limit):
                    out.append(self._signal_from_post(
                        title=post.title,
                        sub=sub,
                        score=int(post.score),
                        comments=int(post.num_comments),
                        created_utc=float(post.created_utc),
                        permalink=f"https://www.reddit.com{post.permalink}",
                    ))
            except Exception as exc:  # noqa: BLE001
                self.log.debug("reddit r/%s (praw) failed: %s", sub, exc)
        return out

    # -- public JSON path -----------------------------------------------------

    async def _gather_subreddit(self, sub: str) -> list[RawSignal]:
        payload = await self._get_json(
            RISING_URL.format(sub=sub),
            params={"limit": str(self.limit)},
        )
        out: list[RawSignal] = []
        for child in payload.get("data", {}).get("children", []):
            post = child.get("data", {})
            if not post.get("title"):
                continue
            out.append(self._signal_from_post(
                title=post["title"],
                sub=sub,
                score=int(as_number(post.get("score"))),
                comments=int(as_number(post.get("num_comments"))),
                created_utc=as_number(post.get("created_utc")),
                permalink="https://www.reddit.com" + str(post.get("permalink", "")),
            ))
        return out

    def _signal_from_post(self, *, title: str, sub: str, score: int,
                          comments: int, created_utc: float, permalink: str) -> RawSignal:
        age = max(_age_hours(created_utc), 1.0)
        return RawSignal(
            keyword=title,
            platform=self.platform,
            category=sub,
            volume_estimate=max(score, 0),
            growth_rate=comments / age,
            competition=0.5,
            metadata={
                "comments": comments,
                "age_hours": round(age, 1),
                "url": permalink,
            },
        )
