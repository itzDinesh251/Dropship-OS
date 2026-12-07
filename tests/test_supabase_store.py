"""Supabase review store — PostgREST writer behind the review-table contract.

No network in tests: an in-memory fake stands in for Supabase's REST API,
and a fake `gspread` module stands in for Google — only the real client
code paths are exercised.
"""

from __future__ import annotations

import sys
import types

import pytest

from trendscout.sheets import (
    COLUMNS,
    CsvReviewWriter,
    GoogleSheetWriter,
    apply_decision,
    build_writer,
)
from trendscout.supabase_store import SupabaseReviewWriter

KEY = "sb-secret-key"


class FakeHttp:
    """In-memory stand-in for Supabase's PostgREST endpoints."""

    def __init__(self, db_rows=None):
        self.db = [dict(r) for r in (db_rows or [])]
        self.calls = []

    def __call__(self, method, url, headers, params, payload):
        self.calls.append(
            {"method": method, "url": url, "headers": dict(headers),
             "params": params, "payload": payload}
        )
        assert headers.get("apikey") == KEY
        assert headers.get("Authorization") == f"Bearer {KEY}"
        if url.endswith("/rest/v1/review_queue") and method == "GET":
            return [dict(r) for r in self.db]
        if url.endswith("/rest/v1/rpc/replace_review_rows") and method == "POST":
            self.db = [dict(r) for r in payload["rows"]]
            return []
        raise AssertionError(f"unexpected call {method} {url}")


def _cfg(tmp_path, **kw):
    base = dict(
        supabase_url=None, supabase_service_role_key=None,
        google_service_account_json=None, google_service_account_file=None,
        google_sheet_id=None, review_worksheet="Review_Queue",
        data_dir=str(tmp_path),
    )
    base.update(kw)
    return types.SimpleNamespace(**base)


# ── read/write round-trip through the fake PostgREST ────────────────────────


def test_read_rows_restores_contract_keys_and_sorts_numeric():
    http = FakeHttp([
        {"canonical_key": "b", "product_name": "B", "score": "0.5",
         "approve_reject": "Approved", "import_status": "Imported (draft_b)"},
        {"canonical_key": "a", "product_name": "A", "score": "0.55",
         "approve_reject": "Pending", "import_status": ""},
        {"canonical_key": "c", "product_name": "C", "score": "0.10",
         "approve_reject": "Rejected", "import_status": ""},
    ])
    w = SupabaseReviewWriter("http://sb", KEY, http=http)
    rows = w.read_rows()
    assert [r["product_name"] for r in rows] == ["A", "B", "C"]  # numeric desc
    assert rows[1]["Approve/Reject"] == "Approved"              # key restored
    assert rows[1]["Import_Status"] == "Imported (draft_b)"
    assert all(set(r) == set(COLUMNS) for r in rows)


def test_write_rows_posts_single_atomic_rpc_with_normalized_payload():
    http = FakeHttp()
    w = SupabaseReviewWriter("http://sb", KEY, http=http)
    result = w.write_rows([
        {"canonical_key": "a", "product_name": "A", "score": 0.86,
         "Approve/Reject": "Approved", "junk_column": "ignored"},
        {"canonical_key": "a", "product_name": "A (dup last-wins)", "score": 0.86,
         "Approve/Reject": "Approved"},
    ])
    assert result == "supabase:review_queue"
    posts = [c for c in http.calls if c["method"] == "POST"]
    assert len(posts) == 1                      # one transactional RPC
    assert posts[0]["url"].endswith("/rest/v1/rpc/replace_review_rows")
    sent = posts[0]["payload"]["rows"]
    assert len(sent) == 1                       # dedupe: last wins
    assert sent[0]["product_name"] == "A (dup last-wins)"
    assert sent[0]["approve_reject"] == "Approved"
    assert sent[0]["score"] == "0.86"           # _cell string parity
    assert "junk_column" not in sent[0]         # extras ignored, like the sheet
    assert set(sent[0]) == {_c for _c in sent[0]}  # all snake_case keys


def test_apply_decision_flips_only_target_and_preserves_import_status():
    http = FakeHttp([
        {"canonical_key": "a", "product_name": "A", "score": "0.6",
         "approve_reject": "Pending", "import_status": "Imported (draft_a)"},
        {"canonical_key": "b", "product_name": "B", "score": "0.5",
         "approve_reject": "Approved", "import_status": ""},
    ])
    w = SupabaseReviewWriter("http://sb", KEY, http=http)
    assert apply_decision(w, "a", "Rejected") == "synced to review table"
    out = {r["canonical_key"]: r for r in w.read_rows()}
    assert out["a"]["Approve/Reject"] == "Rejected"
    assert out["a"]["Import_Status"] == "Imported (draft_a)"   # untouched
    assert out["b"]["Approve/Reject"] == "Approved"            # untouched


def test_stage4_merge_preserves_decisions_across_reruns():
    from trendscout.stage4_review import stage4_write_to_review_sheet

    def _candidate(key, name, score):
        return {
            "canonical_key": key, "product_name": name, "keyword": "kw",
            "thumbnail_image_url": "https://img.example/t.jpg",
            "platforms": ["tiktok"],
            "content_links": [{"platform": "tiktok", "url": "https://www.tiktok.com/@a/video/1"}],
            "scores": {"total": score, "engagement_growth_rate": 0.5,
                       "cross_platform_mentions": 0.5, "google_trends_momentum": 0},
            "suppliers": [{"supplier_name": "S1", "supplier_url": "https://www.aliexpress.com/item/1.html",
                           "price": 3.5, "currency": "USD", "price_usd": 3.5, "moq": 1,
                           "shipping_time": "10d", "rating": 4.8, "sold_count": 120}],
        }

    http = FakeHttp([
        {"canonical_key": "a", "product_name": "A", "score": "0.6",
         "approve_reject": "Approved", "import_status": "Imported (draft_a)"},
    ])
    w = SupabaseReviewWriter("http://sb", KEY, http=http)
    stage4_write_to_review_sheet(
        [_candidate("a", "A v2", 0.7), _candidate("c", "C", 0.4)], writer=w
    )
    out = {r["canonical_key"]: r for r in w.read_rows()}
    assert out["a"]["Approve/Reject"] == "Approved"            # preserved
    assert out["a"]["Import_Status"] == "Imported (draft_a)"   # preserved
    assert out["a"]["product_name"] == "A v2"                  # refreshed
    assert out["c"]["Approve/Reject"] == "Pending"


# ── factory priority: Supabase → Google Sheets → CSV ────────────────────────


class _FakeWorksheet:
    def __init__(self, store):
        self.store = store
        self.spreadsheet = types.SimpleNamespace(id="fake-sheet-id")

    def get_all_records(self):
        values = self.store.get("values") or [COLUMNS]
        hdr, *rows = values
        return [dict(zip(hdr, r)) for r in rows]

    def clear(self):
        self.store["values"] = []

    def update(self, values, value_input_option=None):
        self.store["values"] = [list(v) for v in values]

    def append_row(self, row, value_input_option=None):
        self.store.setdefault("values", [list(COLUMNS)]).append(list(row))


@pytest.fixture
def fake_gspread(monkeypatch):
    store: dict = {}
    mod = types.ModuleType("gspread")
    mod.WorksheetNotFound = type("WorksheetNotFound", (Exception,), {})

    class _Client:
        def open_by_key(self, key):
            ws = _FakeWorksheet(store)

            class _Sh:
                def worksheet(self, name):
                    return ws

                def add_worksheet(self, **kw):
                    ws.append_row(COLUMNS)
                    return ws

            return _Sh()

    mod.service_account_from_dict = lambda d: _Client()
    mod.service_account = lambda filename=None: _Client()
    monkeypatch.setitem(sys.modules, "gspread", mod)
    return store


def test_build_writer_prefers_supabase_over_google(tmp_path):
    w = build_writer(_cfg(
        tmp_path,
        supabase_url="http://sb", supabase_service_role_key=KEY,
        google_sheet_id="sheet-123",
        google_service_account_json='{"client_email": "a@b"}',
    ))
    assert isinstance(w, SupabaseReviewWriter)


def test_build_writer_google_when_only_google_configured(tmp_path, fake_gspread):
    w = build_writer(_cfg(
        tmp_path,
        google_sheet_id="sheet-123",
        google_service_account_json='{"client_email": "a@b", "private_key": "zzz"}',
    ))
    assert isinstance(w, GoogleSheetWriter)


def test_build_writer_csv_when_nothing_configured(tmp_path):
    w = build_writer(_cfg(tmp_path))
    assert isinstance(w, CsvReviewWriter)
    assert w.path.endswith("review_queue.csv")


def test_build_writer_dry_run_forces_csv_even_with_supabase(tmp_path):
    w = build_writer(_cfg(
        tmp_path, supabase_url="http://sb", supabase_service_role_key=KEY
    ), dry_run=True)
    assert isinstance(w, CsvReviewWriter)


# ── secret hygiene + dashboard recovery ─────────────────────────────────────


def test_transport_errors_never_leak_the_service_key(monkeypatch):
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "super-secret-key-123")

    def _boom(method, url, headers, params, payload):
        raise RuntimeError("connect failed for super-secret-key-123")

    w = SupabaseReviewWriter("http://sb", "super-secret-key-123", http=_boom)
    with pytest.raises(RuntimeError) as exc:
        w.read_rows()
    assert "super-secret-key-123" not in str(exc.value)


def test_dashboard_recovers_from_supabase_after_instance_wipe(tmp_path, monkeypatch):
    from trendscout import supabase_store

    monkeypatch.setenv("SUPABASE_URL", "http://sb")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", KEY)

    class _StubReader:
        def __init__(self, *a, **kw):
            pass

        def read_rows(self):
            return [{
                "canonical_key": "widget-x", "product_name": "Widget X",
                "score": "0.72", "platforms": "tiktok", "Approve/Reject": "Approved",
            }]

    monkeypatch.setattr(supabase_store, "SupabaseReviewWriter", _StubReader)

    import time as _time

    from trendscout.web import COOKIE_NAME, handle, sign_session

    secret = "pw123456"
    cookie = {"Cookie": f"{COOKIE_NAME}={sign_session(secret, int(_time.time()) + 3600)}"}
    assert not (tmp_path / "web_state.json").exists()  # fresh instance
    status, _h, body = handle(
        "GET", "page", cookie, secret=secret,
        data_dir=str(tmp_path),
    )
    assert status == 200
    assert "Widget X" in body and "Approved" in body
