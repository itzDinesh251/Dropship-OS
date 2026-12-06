"""Source registry: all six trend sources, in one place."""
from __future__ import annotations

from typing import Any

from .amazon import AmazonMoversSource
from .base import BaseSource, FatalHTTPError, extract_json_blob
from .google_trends import GoogleTrendsSource
from .pinterest import PinterestTrendsSource
from .reddit import RedditSource
from .tiktok import TikTokSource
from .youtube import YouTubeTrendingSource

SOURCE_CLASSES: tuple[type[BaseSource], ...] = (
    TikTokSource,
    GoogleTrendsSource,
    RedditSource,
    AmazonMoversSource,
    PinterestTrendsSource,
    YouTubeTrendingSource,
)

__all__ = [
    "SOURCE_CLASSES",
    "default_sources",
    "BaseSource",
    "FatalHTTPError",
    "extract_json_blob",
    "TikTokSource",
    "GoogleTrendsSource",
    "RedditSource",
    "AmazonMoversSource",
    "PinterestTrendsSource",
    "YouTubeTrendingSource",
]


def default_sources(**kwargs: Any) -> list[BaseSource]:
    """Build one instance of every source, sharing common options."""
    return [cls(**kwargs) for cls in SOURCE_CLASSES]
