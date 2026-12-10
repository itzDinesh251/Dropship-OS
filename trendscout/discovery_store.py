"""Discovery run/candidate store — durable history for the dashboard feature.

Follows ``supabase_store.py`` conventions: plain ``requests`` against
Supabase's PostgREST API with the service-role key (server-side only),
an injectable ``http`` callable for tests, and errors redacted before
they can propagate. When Supabase env is not configured, a JSON-file
fallback (``data_dir/discovery_store.json``) keeps the feature working.

Tables (run the SQL in ``docs/discovery_tables.sql`` yourself):

* ``discovery_runs``       — one row per run (mode ``test`` | ``live``)
* ``discovery_candidates`` — one row per kept candidate. **LIVE runs
  only** — the Discovery-only test writes NOTHING to the candidate
  store (it records its run row and stops).

Thumbnail policy (decided 2026-12): store the image URL STRING only —
never bytes, never local files. The UI renders direct CDN links with
lazy loading, ``referrerpolicy=no-referrer`` (anti-hotlink), and an
onerror placeholder for broken/expired URLs.
"""

from __future__ import annotations

import json
import os

from .redaction import redact_secrets

RUNS_TABLE = "discovery_runs"
CANDIDATES_TABLE = "discovery_candidates"


def _requests_http(method: str, url: str, headers: dict, params: dict, payload):
    import requests

    resp = requests.request(
        method,
        url,
        headers=headers,
        params=params or None,
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    if not resp.content:
        return []
    return resp.json()


def candidate_row(run_id: str, c: dict) -> dict:
    """Scored candidate -> persistence row. Thumbnail travels as a URL
    string only; product_name is nullable on purpose."""
    scores = c.get("scores") or {}
    breakdown = dict(scores)
    # Structured row status rides in the jsonb score_breakdown (schema-safe:
    # no DDL change needed) — renderers prefer top-level then this blob.
    status = str(c.get("row_status") or "kept")
    reasons = list(c.get("rejection_reasons") or [])
    if status != "kept":
        breakdown["_row_status"] = status
    if reasons:
        breakdown["_rejection_reasons"] = reasons
    # A2/A4 display metadata rides in the same jsonb blob (DDL untouched):
    # renderers prefer top-level fields, then this blob.
    for _src, _blob in (
        ("display_name", "_display_name"),
        ("raw_caption", "_raw_caption"),
        ("post_age_days", "_post_age_days"),
    ):
        _v = c.get(_src)
        if _v not in (None, ""):
            breakdown[_blob] = _v
    return {
        "run_id": run_id,
        "candidate_id": str(c.get("id", "")),
        "source_key": ",".join(c.get("source_keys") or []) or str(c.get("source_key", "")),
        "source_platform": ",".join(str(p) for p in (c.get("platforms") or [])),
        "title": str(c.get("product_name", "") or ""),
        "product_name": c.get("product_name") or None,
        "post_url": next(
            (str(l.get("url", "")) for l in (c.get("content_links") or []) if l.get("url")),
            "",
        ),
        "product_url": str(c.get("product_url", "") or ""),
        "thumbnail_url": str(c.get("thumbnail_image_url", "") or ""),
        "platforms": list(c.get("platforms") or []),
        "engagement": dict(c.get("engagement_metrics") or {}),
        "score_total": float(scores.get("total") or 0.0),
        "score_breakdown": breakdown,
    }


class DiscoveryStore:
    """Supabase (PostgREST) persistence. ``http`` injectable for tests:
    ``http(method, url, headers, params, payload) -> parsed JSON``."""

    def __init__(self, url: str, service_key: str, http=None):
        self.base = (url or "").rstrip("/")
        self.key = service_key or ""
        self._http = http or _requests_http

    def _call(self, method: str, path: str, params=None, payload=None):
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Accept": "application/json",
            "Prefer": "return=minimal",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        try:
            return self._http(method, f"{self.base}{path}", headers, params or {}, payload)
        except Exception as err:  # never let the key leak through errors
            raise RuntimeError(redact_secrets(str(err))) from None

    def save_run(self, run: dict) -> None:
        self._call("POST", f"/rest/v1/{RUNS_TABLE}", payload=run)

    def save_candidates(self, run_id: str, rows: list) -> None:
        if rows:
            self._call("POST", f"/rest/v1/{CANDIDATES_TABLE}", payload=rows)

    def load_runs(self, limit: int = 25) -> list:
        data = self._call(
            "GET",
            f"/rest/v1/{RUNS_TABLE}",
            params={"select": "*", "order": "finished_at.desc", "limit": str(limit)},
        )
        return list(data or [])

    def load_candidates(self, run_id: str | None = None, source_key: str | None = None,
                        limit: int = 200) -> list:
        params = {"select": "*", "order": "score_total.desc", "limit": str(limit)}
        if run_id:
            params["run_id"] = f"eq.{run_id}"
        if source_key:
            params["source_key"] = f"cs.{source_key}"
        data = self._call("GET", f"/rest/v1/{CANDIDATES_TABLE}", params=params)
        return list(data or [])

    def __repr__(self) -> str:  # never echo the key
        return "DiscoveryStore(supabase)"


class JsonDiscoveryStore:
    """File-backed fallback: one JSON file, same interface as DiscoveryStore."""

    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "discovery_store.json")

    def _load(self) -> dict:
        try:
            with open(self.path) as f:
                data = json.load(f)
            return {"runs": list(data.get("runs") or []), "candidates": list(data.get("candidates") or [])}
        except (OSError, ValueError):
            return {"runs": [], "candidates": []}

    def _save(self, data: dict) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        data["runs"] = data["runs"][-100:]
        data["candidates"] = data["candidates"][-1000:]
        with open(self.path, "w") as f:
            json.dump(data, f)

    def save_run(self, run: dict) -> None:
        data = self._load()
        data["runs"].append(run)
        self._save(data)

    def save_candidates(self, run_id: str, rows: list) -> None:
        if not rows:
            return
        data = self._load()
        data["candidates"].extend(rows)
        self._save(data)

    def load_runs(self, limit: int = 25) -> list:
        return list(reversed(self._load()["runs"]))[:limit]

    def load_candidates(self, run_id: str | None = None, source_key: str | None = None,
                        limit: int = 200) -> list:
        rows = self._load()["candidates"]
        if run_id:
            rows = [r for r in rows if r.get("run_id") == run_id]
        if source_key:
            rows = [r for r in rows if source_key in str(r.get("source_key", ""))]
        rows.sort(key=lambda r: -(float(r.get("score_total") or 0)))
        return rows[:limit]

    def __repr__(self) -> str:
        return f"JsonDiscoveryStore(path={self.path!r})"


def get_store(cfg=None):
    """Supabase when configured, JSON-file fallback otherwise."""
    if cfg is None:
        from .config import get_config

        cfg = get_config()
    if cfg.supabase_url and cfg.supabase_service_role_key:
        return DiscoveryStore(cfg.supabase_url, cfg.supabase_service_role_key)
    return JsonDiscoveryStore(cfg.data_dir)
