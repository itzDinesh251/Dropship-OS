// Perceptual image hashing (DCT pHash) using pure-JS decoders so the pipeline
// has zero native dependencies. Used by Stage 2 dedup: the same product photo
// on TikTok, IG and Pinterest hashes to nearly identical values.
//
// Algorithm (standard pHash):
//   1. decode JPEG/PNG → RGBA
//   2. center-crop to a square (robust to aspect-ratio differences)
//   3. box-downsample to 32×32 grayscale
//   4. 2D DCT-II, keep the 8×8 low-frequency block
//   5. threshold at the median → 64-bit hash
// Hashes are version-prefixed ("p2:…") so values from different algorithms are
// never compared (hamming → Infinity, degrades to name matching).

import { promises as fs } from "fs";
import path from "path";
import jpeg from "jpeg-js";
import { PNG } from "pngjs";

interface Rgba {
  width: number;
  height: number;
  data: Uint8Array; // RGBA
}

function decodeImage(buf: Buffer): Rgba | null {
  // Sniff magic bytes: JPEG FFD8, PNG 89504E47
  if (buf.length > 3 && buf[0] === 0xff && buf[1] === 0xd8) {
    try {
      const img = jpeg.decode(buf, { useTArray: true, maxMemoryUsageInMB: 64 });
      return { width: img.width, height: img.height, data: img.data };
    } catch {
      return null;
    }
  }
  if (buf.length > 4 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) {
    try {
      const png = PNG.sync.read(buf);
      return { width: png.width, height: png.height, data: png.data };
    } catch {
      return null;
    }
  }
  return null; // webp/gif/etc. → skip hash, fall back to name matching
}

function centerSquare(img: Rgba): Rgba {
  const s = Math.min(img.width, img.height);
  if (s === img.width && s === img.height) return img;
  const x0 = Math.floor((img.width - s) / 2);
  const y0 = Math.floor((img.height - s) / 2);
  const data = new Uint8Array(s * s * 4);
  for (let y = 0; y < s; y++) {
    const src = ((y + y0) * img.width + x0) * 4;
    data.set(img.data.subarray(src, src + s * 4), y * s * 4);
  }
  return { width: s, height: s, data };
}

/** Box-downsample the (square) image to N×N grayscale. */
function grayGrid(img: Rgba, N: number): Float64Array {
  const out = new Float64Array(N * N);
  const cellW = img.width / N;
  const cellH = img.height / N;
  for (let cy = 0; cy < N; cy++) {
    for (let cx = 0; cx < N; cx++) {
      const x0 = Math.floor(cx * cellW);
      const x1 = Math.max(x0 + 1, Math.floor((cx + 1) * cellW));
      const y0 = Math.floor(cy * cellH);
      const y1 = Math.max(y0 + 1, Math.floor((cy + 1) * cellH));
      let sum = 0;
      let count = 0;
      for (let y = y0; y < y1 && y < img.height; y++) {
        for (let x = x0; x < x1 && x < img.width; x++) {
          const i = (y * img.width + x) * 4;
          sum += 0.299 * img.data[i] + 0.587 * img.data[i + 1] + 0.114 * img.data[i + 2];
          count++;
        }
      }
      out[cy * N + cx] = count > 0 ? sum / count : 0;
    }
  }
  return out;
}

// Precomputed DCT-II cosine table: cos[ k*N + n ] = cos(π/N · (n+0.5) · k)
const N32 = 32;
const COS = (() => {
  const t = new Float64Array(N32 * N32);
  for (let k = 0; k < N32; k++) {
    for (let n = 0; n < N32; n++) {
      t[k * N32 + n] = Math.cos((Math.PI / N32) * (n + 0.5) * k);
    }
  }
  return t;
})();

function dct1d(row: Float64Array, offset: number, stride: number): Float64Array {
  const out = new Float64Array(N32);
  for (let k = 0; k < N32; k++) {
    let s = 0;
    for (let n = 0; n < N32; n++) s += row[offset + n * stride] * COS[k * N32 + n];
    out[k] = s;
  }
  return out;
}

/** 64-bit DCT perceptual hash as "p2:" + bitstring. */
function pHash(img: Rgba): string {
  const gray = grayGrid(centerSquare(img), N32);
  // DCT along rows
  const rows: Float64Array[] = [];
  for (let y = 0; y < N32; y++) rows.push(dct1d(gray, y * N32, 1));
  // DCT along columns of the row-DCTs
  const cols: Float64Array[] = [];
  const colInput = new Float64Array(N32 * N32);
  for (let y = 0; y < N32; y++) colInput.set(rows[y], y * N32);
  for (let x = 0; x < N32; x++) cols.push(dct1d(colInput, x, N32));
  // 8×8 low-frequency block (cols[k][y] holds freq k of column y's DCT… transpose)
  const low: number[] = [];
  for (let fy = 0; fy < 8; fy++) {
    for (let fx = 0; fx < 8; fx++) {
      low.push(cols[fx][fy]);
    }
  }
  const sorted = [...low].sort((a, b) => a - b);
  const median = (sorted[31] + sorted[32]) / 2;
  return "p2:" + low.map((v) => (v > median ? "1" : "0")).join("");
}

export function hamming(a: string, b: string): number {
  if (!a || !b) return Infinity;
  if (a.length !== b.length) return Infinity;
  // Different algorithm versions are incomparable.
  if (a.slice(0, 3) !== b.slice(0, 3)) return Infinity;
  let d = 0;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) d++;
  return d;
}

async function loadBuffer(urlOrPath: string): Promise<Buffer | null> {
  try {
    if (urlOrPath.startsWith("http://") || urlOrPath.startsWith("https://")) {
      const res = await fetch(urlOrPath, { signal: AbortSignal.timeout(5_000) });
      if (!res.ok) return null;
      const buf = Buffer.from(await res.arrayBuffer());
      return buf.length > 4_000_000 ? null : buf;
    }
    // "/thumbs/x.jpg" resolves inside public/
    const local = urlOrPath.startsWith("/")
      ? path.join(process.cwd(), "public", urlOrPath)
      : path.resolve(urlOrPath);
    return await fs.readFile(local);
  } catch {
    return null;
  }
}

const hashCache = new Map<string, string | null>();

/** Perceptual hash of a thumbnail (local path or remote URL). Null when unavailable. */
export async function perceptualHash(urlOrPath: string): Promise<string | null> {
  if (hashCache.has(urlOrPath)) return hashCache.get(urlOrPath)!;
  const buf = await loadBuffer(urlOrPath);
  const img = buf ? decodeImage(buf) : null;
  const hash = img ? pHash(img) : null;
  // Only cache successes — a transient fetch/decode failure must stay retryable.
  if (hash) hashCache.set(urlOrPath, hash);
  return hash;
}
