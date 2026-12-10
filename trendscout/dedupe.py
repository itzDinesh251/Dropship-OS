"""Stage 2 — deduplication. Perceptual thumbnail hash + fuzzy product names,
union-find clustering (ported from the audited engine).

Link rules:
  * fuzzy name match: nameSimilarity >= 0.72
  * same photo: pHash Hamming <= 12 (realistic thumb crops) AND nameSim >= 0.3
"""

from __future__ import annotations

import re
import unicodedata

from .caption import GENERIC_HASHTAG_TOKENS
from .imagehash import hamming, perceptual_hash

FILLER = {
    "free", "shipping", "hot", "sale", "new", "best", "top", "quality",
    "dropshipping", "wholesale", "drop", "ship", "official", "store", "shop",
    "promo", "discount", "2023", "2024", "2025", "2026", "for", "with", "and",
    "the", "a", "an", "of",
}

_EMOJI = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"  # flags
    "\U0001F300-\U0001FAFF"  # pictographs + symbols
    "\U00002600-\U000027BF"
    "\ufe00-\ufe0f"          # variation selectors
    "\u200d"                 # ZWJ
    "]+",
    flags=re.UNICODE,
)


def normalize_name(name: str) -> str:
    s = (name or "").lower()
    s = _EMOJI.sub(" ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    words = [w for w in s.split() if len(w) > 1 and w not in FILLER]
    return " ".join(words).strip()


def _tokens(name: str) -> set:
    return set(normalize_name(name).split())


def similarity_tokens(name: str) -> list:
    """Clustering-only name tokens (A3): generic hashtag words (fyp, viral,
    trending, tiktokmademebuyit, ...) never count toward product-name
    similarity. Used ONLY in `cluster_items` — `slug()` / `normalize_name()`
    are untouched, so canonical keys of existing rows cannot change (C-004)."""
    return [w for w in normalize_name(name).split() if w not in GENERIC_HASHTAG_TOKENS]


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _levenshtein_ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    m, n = len(a), len(b)
    if m > 250 or n > 250:
        return 0.0
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        cur = [i] + [0] * n
        for j in range(1, n + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return 1 - prev[n] / max(m, n)


def name_similarity(a: str, b: str) -> float:
    return 0.55 * _jaccard(_tokens(a), _tokens(b)) + 0.45 * _levenshtein_ratio(
        normalize_name(a), normalize_name(b)
    )


def _sim_from(norm_a, toks_a, norm_b, toks_b) -> float:
    return 0.55 * _jaccard(toks_a, toks_b) + 0.45 * _levenshtein_ratio(norm_a, norm_b)


def _sim_upper_bound(size_a: int, size_b: int, len_a: int, len_b: int) -> float:
    """Upper bound from sizes alone — skip pairs that provably can't link."""
    smax = max(size_a, size_b)
    jac_ub = min(size_a, size_b) / smax if smax else 0.0
    lmax = max(len_a, len_b)
    lev_ub = 1 - (lmax - min(len_a, len_b)) / lmax if lmax else 0.0
    return 0.55 * jac_ub + 0.45 * lev_ub


def fnv1a(s: str) -> str:
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    # base36, first 4 chars
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    for _ in range(4):
        out = digits[h % 36] + out
        h //= 36
    return out


def slug(name: str) -> str:
    base = re.sub(r"\s+", "-", normalize_name(name))
    if not base:
        return "product"
    # Truncation must not merge two different products — hash suffix when cut.
    return base if len(base) <= 48 else f"{base[:48]}-{fnv1a(base)}"


def representative(items: list) -> dict:
    """Clean product titles beat UGC paragraphs: <= 8 words and <= 48 chars
    qualify as clean; clean -> longest wins, noisy -> shortest wins."""
    def is_clean(n: str) -> bool:
        return len(n.strip().split()) <= 8 and len(n) <= 48

    def key(it):
        n = it["product_name"]
        return (not is_clean(n), -len(n) if is_clean(n) else len(n))

    return sorted(items, key=key)[0]


def cluster_items(items: list, hash_of) -> list[list[dict]]:
    """Union-find over the two link rules. `hash_of(item)` returns a pHash str
    or None (item's own image_hash is preferred by the caller)."""
    hashed = []
    memo: dict = {}
    for it in items:
        h = it.get("image_hash")
        if not h:
            thumb = it.get("thumbnail_image_url") or ""
            if thumb not in memo:
                memo[thumb] = perceptual_hash(thumb) if thumb else None
            h = memo[thumb]
        hashed.append((it, h))

    # Similarity input is generic-hashtag-filtered (A3): two different
    # products sharing only #fyp/#viral-style tokens must never merge.
    norms = [" ".join(similarity_tokens(it["product_name"])) for it, _ in hashed]
    toks = [set(n.split()) for n in norms]
    parent = list(range(len(hashed)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(hashed)):
        for j in range(i + 1, len(hashed)):
            if find(i) == find(j):
                continue
            ub = _sim_upper_bound(len(toks[i]), len(toks[j]), len(norms[i]), len(norms[j]))
            if ub < 0.3:
                continue
            hash_close = hamming(hashed[i][1], hashed[j][1]) <= 12
            name_worthy = ub >= 0.72
            if not hash_close and not name_worthy:
                continue
            sim = _sim_from(norms[i], toks[i], norms[j], toks[j])
            if (name_worthy and sim >= 0.72) or (hash_close and sim >= 0.3):
                parent[find(j)] = find(i)

    groups: dict = {}
    for i, (it, _) in enumerate(hashed):
        groups.setdefault(find(i), []).append(it)
    return list(groups.values())
