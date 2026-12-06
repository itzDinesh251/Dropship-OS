"""Amazon Movers & Shakers — products with the biggest sales rank jumps.

Best-effort HTML parsing (Amazon serves different markup over time and often
blocks bots outright); any failure degrades to an empty result with a log line.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any

from ..models import RawSignal
from .base import BaseSource, as_number

MOVERS_URL = "https://www.amazon.com/gp/movers-and-shakers/"

_TITLE_CLASSES = ("a-size-medium", "a-text-normal", "p13n-sc-css-line-clamp")
_PERCENT = re.compile(r"([+-]?\d[\d,\.]*)\s*%")


class _MoversParser(HTMLParser):
    """Collect (title, percent-change) pairs from Movers & Shakers item blocks."""

    def __init__(self) -> None:
        super().__init__()
        self.items: list[dict[str, str]] = []
        self._current: dict[str, str] | None = None
        self._capture: str | None = None
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if attr_map.get("data-asin"):
            self._flush()
            self._current = {"asin": attr_map["data-asin"] or "", "title": "", "percent": ""}
        if self._current is None:
            return
        class_name = attr_map.get("class") or ""
        if tag in ("span", "div", "p", "a"):
            if any(token in class_name for token in _TITLE_CLASSES):
                self._start_capture("title")
            elif "zg-badge" in class_name or "percent" in class_name.lower():
                self._start_capture("percent")

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._capture and tag in ("span", "div", "p", "a"):
            text = "".join(self._buffer).strip()
            if text and self._current is not None:
                if self._capture == "title" and not self._current["title"]:
                    self._current["title"] = text
                elif self._capture == "percent" and not self._current["percent"]:
                    self._current["percent"] = text
            self._capture = None
            self._buffer = []

    def _start_capture(self, kind: str) -> None:
        if self._capture is None:
            self._capture = kind
            self._buffer = []

    def _flush(self) -> None:
        if self._current and self._current["title"]:
            self.items.append(self._current)
        self._current = None

    def close(self) -> None:  # noqa: D102 - HTMLParser API
        self._flush()
        super().close()


class AmazonMoversSource(BaseSource):
    name = "amazon-movers"
    platform = "amazon"
    host = "www.amazon.com"

    async def _gather(self) -> list[RawSignal]:
        html = await self._get_text(
            MOVERS_URL,
            headers={"Accept": "text/html,application/xhtml+xml"},
        )
        parser = _MoversParser()
        parser.feed(html)
        parser.close()

        signals: list[RawSignal] = []
        seen: set[str] = set()
        for item in parser.items:
            title = item["title"].strip()
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            match = _PERCENT.search(item["percent"]) or _PERCENT.search(html[html.find(title): html.find(title) + 400] if title in html else "")
            # the page always shows a percentage ("92%") -> fraction
            growth = abs(as_number(match.group(1))) / 100.0 if match else 0.0
            signals.append(
                RawSignal(
                    keyword=title,
                    platform=self.platform,
                    category="movers_and_shakers",
                    volume_estimate=0,
                    growth_rate=growth,
                    competition=0.6,  # Amazon marketplace = comparatively competitive
                    metadata={"asin": item["asin"], "source_url": MOVERS_URL},
                )
            )
        return signals
