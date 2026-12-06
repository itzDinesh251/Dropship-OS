"""Stage 4 — Review sheet. Writes the review table (Google Sheet or CSV):
one row per candidate with clickable proof links, supplier slots, and an
'Approve/Reject' column — this sheet IS the review dashboard.

Upsert semantics carry over from the audited engine: re-running the pipeline
updates scores/suppliers in place but NEVER wipes the user's approval
decisions or import records.

sync_approvals() replaces the old approve webhook: read the column, import
every "Approved" row as a draft product (Shopify > AutoDS > DSers > demo),
and write the result into Import_Status.
"""

from __future__ import annotations

from .config import Config, get_config
from .importing import import_candidate
from .sheets import APPROVAL_COL, IMPORT_COL, PENDING, build_writer


def _row_from_candidate(c: dict, now_iso: str) -> dict:
    links = c.get("content_links") or []
    proof = " | ".join(f"{l['platform']}: {l['url']}" for l in links)
    row = {
        "canonical_key": c["canonical_key"],
        "product_name": c["product_name"],
        "score": c["scores"]["total"],
        "engagement_growth_rate": c["scores"]["engagement_growth_rate"],
        "cross_platform_mentions": c["scores"]["cross_platform_mentions"],
        "google_trends_momentum": c["scores"]["google_trends_momentum"],
        "platforms": ", ".join(c["platforms"]),
        "content_url": links[0]["url"] if links else "",  # clickable proof
        "proof_links": proof,
        "thumbnail_image_url": c.get("thumbnail_image_url") or "",
        "keyword": c.get("keyword") or "",
        "date_scored": now_iso,
        APPROVAL_COL: PENDING,
        IMPORT_COL: "",
    }
    for i in range(3):
        n = i + 1
        s = c["suppliers"][i] if i < len(c["suppliers"]) else None
        row.update(
            {
                f"supplier_{n}_name": (s or {}).get("supplier_name", ""),
                f"supplier_{n}_link": (s or {}).get("supplier_url", ""),
                f"supplier_{n}_price": (s or {}).get("price", ""),
                f"supplier_{n}_currency": (s or {}).get("currency", ""),
                f"supplier_{n}_price_usd": (s or {}).get("price_usd") if s and s.get("price_usd") is not None else "",
                f"supplier_{n}_moq": (s or {}).get("moq", ""),
                f"supplier_{n}_shipping": (s or {}).get("shipping_time", ""),
                f"supplier_{n}_rating": (s or {}).get("rating", ""),
                f"supplier_{n}_sold": (s or {}).get("sold_count", ""),
            }
        )
    return row


def stage4_write_to_review_sheet(
    enriched_data: list,
    cfg: Config | None = None,
    writer=None,
    now_iso: str = "",
) -> str:
    """Upsert candidates into the review table. Returns the table location.

    Existing rows keep their Approve/Reject + Import_Status values — a re-run
    must never reset a human decision.
    """
    cfg = cfg or get_config()
    writer = writer or build_writer(cfg)
    existing = {r.get("canonical_key"): dict(r) for r in writer.read_rows()}

    for c in enriched_data:
        row = _row_from_candidate(c, now_iso)
        prev = existing.get(c["canonical_key"])
        if prev:
            row[APPROVAL_COL] = prev.get(APPROVAL_COL) or PENDING
            row[IMPORT_COL] = prev.get(IMPORT_COL) or ""
        existing[c["canonical_key"]] = row

    rows = sorted(existing.values(), key=lambda r: -float(r.get("score") or 0))
    return writer.write_rows(rows)


def sync_approvals(cfg: Config | None = None, writer=None, session=None) -> list:
    """Import every 'Approved' row that has not been imported yet.

    This is the code-based replacement for the old approve webhook: any
    trigger (manual CLI, cron later) can call it unmodified.
    """
    cfg = cfg or get_config()
    writer = writer or build_writer(cfg)
    rows = writer.read_rows()
    results = []
    changed = False
    for row in rows:
        decision = (row.get(APPROVAL_COL) or "").strip().lower()
        if decision != "approved" or (row.get(IMPORT_COL) or "").strip():
            continue
        res = import_candidate(row, cfg, session)
        row[IMPORT_COL] = f"Imported ({res['provider']} {res['external_id']})".strip()
        changed = True
        results.append({"product": row.get("product_name"), **{k: res[k] for k in ("provider", "external_id", "detail")}})
        print(f"[stage4] imported: {row.get('product_name')} -> {res['provider']} {res['external_id']}")
    if changed:
        writer.write_rows(rows)
    return results
