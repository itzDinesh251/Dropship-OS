"""Perceptual thumbnail hashing (DCT pHash) — Stage 2 dedupe.

Algorithm (standard pHash, same family as the audited engine):
  1. decode JPEG/PNG -> RGBA (Pillow; webp/gif -> None, fall back to names)
  2. center-crop to a square (robust to aspect-ratio differences)
  3. box-downsample to 32x32 grayscale
  4. 2D DCT-II, keep the 8x8 low-frequency block
  5. threshold at the median -> 64-bit hash
Hashes are version-prefixed ("p2:...") so values from different algorithms
are never compared (hamming -> inf, degrades to name matching).
"""

from __future__ import annotations

import math

PREFIX = "p2:"
N = 32

# cos[k*N + n] = cos(pi/N * (n + 0.5) * k)
_COS = [
    [math.cos(math.pi / N * (n + 0.5) * k) for n in range(N)] for k in range(N)
]


def _decode_rgba(data: bytes):
    try:
        from io import BytesIO

        from PIL import Image

        img = Image.open(BytesIO(data))
        if img.format not in ("JPEG", "PNG"):
            return None
        return img.convert("RGBA")
    except Exception:
        return None


def _load_bytes(src: str) -> bytes | None:
    if src.startswith("http://") or src.startswith("https://"):
        try:
            import requests

            res = requests.get(src, timeout=15)
            return res.content if res.ok else None
        except Exception:
            return None
    try:
        with open(src, "rb") as f:
            return f.read()
    except OSError:
        return None


def _gray_grid(img, n: int):
    """Center-square crop + box-downsample to n x n grayscale."""
    from PIL import Image as _Image

    w, h = img.size
    s = min(w, h)
    img = img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
    img = img.resize((n, n), _Image.BOX)
    return [float(img.getpixel((x, y))) for y in range(n) for x in range(n)]


def _dct2(grid):
    """2D DCT-II via the precomputed cosine table."""
    out = [0.0] * (N * N)
    for k1 in range(N):
        c1 = _COS[k1]
        for k2 in range(N):
            c2 = _COS[k2]
            acc = 0.0
            for n1 in range(N):
                row = n1 * N
                g1 = c1[n1]
                for n2 in range(N):
                    acc += grid[row + n2] * g1 * c2[n2]
            out[k1 * N + k2] = acc
    return out


def perceptual_hash(source: str) -> str | None:
    """'p2:<64 bits>' or None when the image can't be hashed."""
    raw = _load_bytes(source)
    if not raw:
        return None
    img = _decode_rgba(raw)
    if img is None:
        return None
    try:
        grid = _gray_grid(img, N)
        dct = _dct2(grid)
        # 8x8 low-frequency block, DC excluded from the median
        block = [dct[r * N + c] for r in range(8) for c in range(8)]
        vals = block[1:]
        med = sorted(vals)[len(vals) // 2]
        bits = "".join("1" if v > med else "0" for v in block)
        return PREFIX + bits
    except Exception:
        return None


def hamming(h1: str | None, h2: str | None) -> float:
    """Bit differences; inf when hashes are missing or version-mismatched."""
    if not h1 or not h2 or not h1.startswith(PREFIX) or not h2.startswith(PREFIX):
        return math.inf
    return float(sum(a != b for a, b in zip(h1[len(PREFIX) :], h2[len(PREFIX) :])))
