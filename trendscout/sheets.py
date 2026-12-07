"""Review table writers: Google Sheets (gspread) primary, local CSV fallback.

The review sheet IS the review dashboard — one row per candidate with an
'Approve/Reject' column the user edits by hand. Stage 4 upserts rows by
canonical_key and must preserve the user's approval decisions across re-runs.
"""

from __future__ import annotations

import csv
import json
import os

COLUMNS = [
    "canonical_key", "product_name", "score",
    "engagement_growth_rate", "cross_platform_mentions", "google_trends_momentum",
    "platforms", "content_url", "proof_links", "thumbnail_image_url", "keyword",
    "date_scored",
    "supplier_1_name", "supplier_1_link", "supplier_1_price", "supplier_1_currency",
    "supplier_1_price_usd", "supplier_1_moq", "supplier_1_shipping", "supplier_1_rating", "supplier_1_sold",
    "supplier_2_name", "supplier_2_link", "supplier_2_price", "supplier_2_currency",
    "supplier_2_price_usd", "supplier_2_moq", "supplier_2_shipping", "supplier_2_rating", "supplier_2_sold",
    "supplier_3_name", "supplier_3_link", "supplier_3_price", "supplier_3_currency",
    "supplier_3_price_usd", "supplier_3_moq", "supplier_3_shipping", "supplier_3_rating", "supplier_3_sold",
    "Approve/Reject", "Import_Status",
]

APPROVAL_COL = "Approve/Reject"
IMPORT_COL = "Import_Status"
PENDING = "Pending"


class CsvReviewWriter:
    """Local review table (CSV) — the --dry-run / no-credentials fallback."""

    def __init__(self, path: str):
        self.path = path

    def read_rows(self) -> list:
        if not os.path.exists(self.path):
            return []
        with open(self.path, newline="") as f:
            return [dict(r) for r in csv.DictReader(f)]

    def write_rows(self, rows: list) -> str:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({c: r.get(c, "") for c in COLUMNS})
        return self.path


def parse_service_account_json(raw: str) -> dict:
    """Parse GOOGLE_SERVICE_ACCOUNT_JSON from either accepted form.

    Accepts the key exactly as Google hands it over (raw JSON, newlines and
    all) OR a base64-encoded copy of that JSON (single line). Returns the
    parsed dict; raises ValueError with a clear message on anything else.
    """
    import base64

    text = (raw or "").strip()
    if not text:
        raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON is empty")
    if text.startswith("{"):
        return json.loads(text)
    try:
        decoded = base64.b64decode("".join(text.split()), validate=True).decode("utf-8")
        return json.loads(decoded)
    except Exception:
        raise ValueError(
            "GOOGLE_SERVICE_ACCOUNT_JSON must be the service-account key as "
            "raw JSON (starts with '{') or base64-encoded JSON"
        ) from None


class GoogleSheetWriter:
    """Google Sheet review table via gspread + a service account.

    Credentials come from a key file (local) or the key JSON as an env-var
    string (Vercel) — whichever is configured.
    """

    def __init__(self, sheet_id: str, worksheet: str, credentials_file: str | None = None, credentials_json: str | None = None):
        import gspread

        if credentials_json:
            gc = gspread.service_account_from_dict(parse_service_account_json(credentials_json))
        else:
            gc = gspread.service_account(filename=credentials_file)
        sh = gc.open_by_key(sheet_id)
        try:
            self.ws = sh.worksheet(worksheet)
        except gspread.WorksheetNotFound:
            self.ws = sh.add_worksheet(title=worksheet, rows=200, cols=len(COLUMNS))
            self.ws.append_row(COLUMNS, value_input_option="RAW")

    def read_rows(self) -> list:
        records = self.ws.get_all_records()
        return [dict(r) for r in records]

    def write_rows(self, rows: list) -> str:
        values = [COLUMNS] + [[_cell(r.get(c, "")) for c in COLUMNS] for r in rows]
        self.ws.clear()
        self.ws.update(values, value_input_option="RAW")
        return f"https://docs.google.com/spreadsheets/d/{self.ws.spreadsheet.id}"


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def apply_decision(writer, canonical_key: str, decision: str) -> str:
    """Mirror an on-page Approve/Reject decision into the review table.

    Reads the current rows, flips ONLY the matching row's Approve/Reject
    column (everything else — Import_Status included — is preserved), and
    writes the table back. Returns a short status for the UI.
    """
    rows = writer.read_rows()
    hit = False
    for r in rows:
        if str(r.get("canonical_key", "")) == canonical_key:
            r["Approve/Reject"] = decision
            hit = True
    if not hit:
        return "row not found in review table"
    writer.write_rows(rows)
    return "synced to review table"


def build_writer(cfg, dry_run: bool = False):
    if not dry_run and cfg.supabase_url and cfg.supabase_service_role_key:
        from .supabase_store import SupabaseReviewWriter

        return SupabaseReviewWriter(cfg.supabase_url, cfg.supabase_service_role_key)
    creds_json = cfg.google_service_account_json
    creds_file = cfg.google_service_account_file
    if not dry_run and cfg.google_sheet_id and (creds_json or creds_file):
        return GoogleSheetWriter(
            cfg.google_sheet_id,
            cfg.review_worksheet,
            credentials_file=creds_file,
            credentials_json=creds_json,
        )
    return CsvReviewWriter(os.path.join(cfg.data_dir, "review_queue.csv"))
