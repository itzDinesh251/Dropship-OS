// Perceptual image hashing (average hash, aHash) using pure-JS decoders so the
// pipeline has zero native dependencies. Used by Stage 2 dedup: the same
// product photo on TikTok, IG and Pinterest hashes to nearly identical values.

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

/** 8x8 average hash as a 64-char bitstring. */
function aHash(img: Rgba): string {
  const N = 8;
  const cellW = img.width / N;
  const cellH = img.height / N;
  const gray: number[] = [];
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
      gray.push(count > 0 ? sum / count : 0);
    }
  }
  const mean = gray.reduce((a, b) => a + b, 0) / gray.length;
  return gray.map((v) => (v > mean ? "1" : "0")).join("");
}

export function hamming(a: string, b: string): number {
  if (a.length !== b.length) return Infinity;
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
  const hash = img ? aHash(img) : null;
  // Only cache successes — a transient fetch/decode failure must stay retryable.
  if (hash) hashCache.set(urlOrPath, hash);
  return hash;
}
