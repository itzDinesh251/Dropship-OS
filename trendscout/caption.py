"""Caption cleaning, generic-hashtag vocabulary, and product-likeness cues
(discovery quality, Phase 1 — A2 / A3 / B3).

`clean_caption()` output is used for DISPLAY names and similarity input
ONLY. Canonical keys keep flowing through the untouched
`dedupe.normalize_name()` -> `dedupe.slug()` path (C-004: the keys of
existing rows must never change).
"""

from __future__ import annotations

import html
import re

# Emoji + pictographs + variation selectors + ZWJ (same audited ranges as
# dedupe._EMOJI).
_EMOJI = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"  # flags
    "\U0001F300-\U0001FAFF"  # pictographs + symbols
    "\u2600-\u27BF"
    "\ufe00-\ufe0f"  # variation selectors
    "\u200d"  # ZWJ
    "]+",
    flags=re.UNICODE,
)

_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_MENTION = re.compile(r"(?<!\w)@\w+")
_HASHTAG = re.compile(r"(?<!\w)#\w+")
_WORD = re.compile(r"[A-Za-z]{3,}")

# Generic hashtag / engagement-bait vocabulary: never product text (A3).
# These tokens must not count toward product-name similarity in clustering;
# dedupe.similarity_tokens() filters exactly this set. Listed in the spec as
# "fyp, foryou, viral, trending, tiktokmademebuyit, tiktokshop, amazonfinds,
# musthave and the same words after cleaning", plus the obvious variants that
# appear in real captions (musthaves, foryoupage, viralvideo, trendingnow).
GENERIC_HASHTAG_TOKENS = {
    "fyp",
    "foryou",
    "foryoupage",
    "viral",
    "viralvideo",
    "trending",
    "trendingnow",
    "tiktokmademebuyit",
    "tiktokshop",
    "amazonfinds",
    "musthave",
    "musthaves",
}

# Caption filler beyond the generic set: engagement bait and glue words that
# carry no product information (A2). Deliberately conservative — display and
# similarity only, never keys or ranking.
_CAPTION_FILLER = GENERIC_HASHTAG_TOKENS | {
    "follow",
    "like",
    "share",
    "comment",
    "subscribe",
    "repost",
    "duet",
    "stitch",
    "waitforit",
    "wait",
    "omg",
    "lol",
    "wow",
    "pov",
    "link",
    "bio",
}

_FILLER_PHRASES = (
    re.compile(r"\bwait\s+for\s+it\b", re.IGNORECASE),
    re.compile(r"\blink\s+in\s+(?:my\s+|the\s+)?bio\b", re.IGNORECASE),
    re.compile(r"\bfull\s+video\b", re.IGNORECASE),
    re.compile(r"\bpart\s*\d+\b", re.IGNORECASE),
    re.compile(r"\bpt\s*\d+\b", re.IGNORECASE),
)


def clean_caption(text: str) -> str:
    """Strip #hashtags, @mentions, URLs, emoji and filler; collapse
    whitespace. DISPLAY / similarity input only (A2) — never a key input."""
    s = html.unescape(text or "")
    s = _URL.sub(" ", s)
    s = _MENTION.sub(" ", s)
    s = _HASHTAG.sub(" ", s)
    s = _EMOJI.sub(" ", s)
    for pat in _FILLER_PHRASES:
        s = pat.sub(" ", s)
    words = [w for w in re.findall(r"[^\s]+", s) if w.lower().strip(".,;:!?…") not in _CAPTION_FILLER]
    out = " ".join(words)
    out = re.sub(r"\s+", " ", out).strip()
    return out.strip(" \t.,;:!?—-=+")


def meaningful_tokens(cleaned: str) -> list:
    """Alphabetic tokens of length >= 3 — the A2 'no_product_text' rule:
    fewer than 2 of these after cleaning => the row has no product text."""
    return _WORD.findall(cleaned or "")


# B3 — product-likeness cues (measurement only; NEVER filters or ranks).
_CUE_PATTERNS = (
    ("portable", re.compile(r"\bportable\b", re.IGNORECASE)),
    ("usb", re.compile(r"\busb\b|\btype[- ]?c\b", re.IGNORECASE)),
    ("led", re.compile(r"\bled\b", re.IGNORECASE)),
    ("link in bio", re.compile(r"link\s+in\s+(?:my\s+|the\s+)?bio", re.IGNORECASE)),
    ("review", re.compile(r"\breview", re.IGNORECASE)),
    ("unboxing", re.compile(r"unbox", re.IGNORECASE)),
    ("haul", re.compile(r"\bhaul\b", re.IGNORECASE)),
    ("price", re.compile(r"\bprice\b|[$€£]\s?\d", re.IGNORECASE)),
    ("buy", re.compile(r"\bbuy\b", re.IGNORECASE)),
    ("shop", re.compile(r"\bshop\b|\bshopping\b", re.IGNORECASE)),
    ("order", re.compile(r"\border\b", re.IGNORECASE)),
    ("sale", re.compile(r"\bsale\b|\bdiscount\b|\b\d+\s?%\s?off\b", re.IGNORECASE)),
    ("get yours", re.compile(r"(?:get|grab)\s+(?:yours|it)\b", re.IGNORECASE)),
    ("amazon", re.compile(r"\bamazon\b", re.IGNORECASE)),
    ("tiktok shop", re.compile(r"tiktok\s?shop", re.IGNORECASE)),
    ("restock", re.compile(r"\brestock", re.IGNORECASE)),
)


def product_cues(text: str) -> list:
    """Purchase-intent cues found in the RAW caption (B3). Display-only."""
    low = text or ""
    return [name for name, pat in _CUE_PATTERNS if pat.search(low)]
