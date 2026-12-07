"""Supabase review store — the durable review table via PostgREST.

Implements the same review-table contract as CsvReviewWriter /
GoogleSheetWriter (``read_rows()`` / ``write_rows(rows)``), so stage4,
apply_decision, sync_approvals and the dashboard work unchanged.

Storage layout: one Postgres table (``review_queue``) whose column names are
the snake_case form of the spreadsheet COLUMNS ("Approve/Reject" →
``approve_reject``), all TEXT for exact spreadsheet parity, plus
``updated_at``. Writes go through the atomic ``replace_review_rows(jsonb)``
RPC (one transaction), so a crash can never leave a half-written table.

Talks to Supabase's PostgREST HTTP API with plain ``requests`` — no extra
dependency. Auth: the service_role key, server-side only.
"""

from __future__ import annotations

import json

from .redaction import redact_secrets
from .sheets import COLUMNS, _cell

DEFAULT_TABLE = "review_queue"


def _to_col(key: str) -> str:
    """Contract dict key → SQL column ("Approve/Reject" → "approve_reject")."""
    return key.lower().replace("/", "_")


_COL_TO_KEY = {_to_col(c): c for c in COLUMNS}


def _to_db_row(row: dict) -> dict:
    """Contract row → SQL row. Only known columns travel (extras ignored)."""
    return {
        _to_col(c): "" if row.get(c) is None else _cell(row.get(c, "")) for c in COLUMNS
    }


def _from_db_row(db: dict) -> dict:
    """SQL row → contract row with the exact COLUMNS keys."""
    return {key: str(db.get(col, "") or "") for col, key in _COL_TO_KEY.items()}


def _score_key(row: dict) -> float:
    try:
        return float(row.get("score") or 0)
    except (TypeError, ValueError):
        return 0.0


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


class SupabaseReviewWriter:
    """Review table in Supabase Postgres (PostgREST API).

    ``http`` is injectable for tests: a callable
    ``http(method, url, headers, params, payload) -> parsed JSON``.
    """

    def __init__(
        self,
        url: str,
        service_key: str,
        table: str = DEFAULT_TABLE,
        http=None,
    ):
        self.base = (url or "").rstrip("/")
        self.key = service_key or ""
        self.table = table
        self._http = http or _requests_http

    def _call(self, method: str, path: str, params=None, payload=None):
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Accept": "application/json",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        try:
            return self._http(method, f"{self.base}{path}", headers, params or {}, payload)
        except Exception as err:  # never let the key leak through errors
            raise RuntimeError(redact_secrets(str(err))) from None

    def read_rows(self) -> list:
        data = self._call(
            "GET",
            f"/rest/v1/{self.table}",
            params={"select": "*", "order": "canonical_key.asc"},
        )
        rows = [_from_db_row(r) for r in (data or [])]
        rows.sort(key=_score_key, reverse=True)  # numeric score desc, sheet order
        return rows

    def write_rows(self, rows: list) -> str:
        dedup: dict = {}
        for r in rows:
            dedup[str(r.get("canonical_key", ""))] = r  # last wins, like the sheet
        payload = [_to_db_row(r) for r in dedup.values()]
        self._call("POST", f"/rest/v1/rpc/replace_review_rows", payload={"rows": payload})
        return f"supabase:{self.table}"

    def __repr__(self) -> str:  # never echo the key
        return f"SupabaseReviewWriter(table={self.table!r})"
