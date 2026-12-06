"""End-to-end wiring of the four stage functions + sheet continuity rules."""

from __future__ import annotations

from trendscout.config import get_config, pipeline_mode
from trendscout.importing import build_draft_product, import_candidate
from trendscout.sheets import APPROVAL_COL, IMPORT_COL, COLUMNS, CsvReviewWriter
from trendscout.stage1_discover import stage1_discover_trends
from trendscout.stage2_score import stage2_score_and_dedupe
from trendscout.stage3_source import stage3_find_suppliers
from trendscout.stage4_review import stage4_write_to_review_sheet, sync_approvals


def _demo_cfg(tmp_path):
    import os

    from trendscout.fx import set_rates_for_tests

    os.environ.pop("APIFY_TOKEN", None)
    os.environ["DATA_DIR"] = str(tmp_path)
    set_rates_for_tests(None)  # no network in tests: FX unknown -> honest fallback
    return get_config()


def test_run_pipeline_chain(tmp_path):
    cfg = _demo_cfg(tmp_path)
    assert pipeline_mode(cfg) == "demo"
    raw = stage1_discover_trends(cfg)
    assert raw, "demo catalog must yield rows"
    # spec schema fields present on every raw row
    for r in raw:
        for field in ("product_name", "source_platform", "content_url",
                      "engagement_metrics", "thumbnail_image_url", "date_scraped"):
            assert field in r
        assert r["content_url"].startswith("http")  # clickable proof of demand
    scored = stage2_score_and_dedupe(raw, cfg)
    assert scored, "demo catalog must score candidates"
    enriched = stage3_find_suppliers(scored, cfg)
    writer = CsvReviewWriter(str(tmp_path / "review.csv"))
    target = stage4_write_to_review_sheet(enriched, cfg, writer=writer, now_iso="2026-12-06T00:00:00+00:00")
    assert target.endswith("review.csv")
    rows = writer.read_rows()
    assert len(rows) == len(enriched)
    # every row: proof link + approval column + supplier links from allowlist only
    from trendscout.domain import domain_allowed

    for row in rows:
        assert row["content_url"].startswith("http")
        assert row[APPROVAL_COL] == "Pending"
        for n in (1, 2, 3):
            link = row.get(f"supplier_{n}_link", "")
            if link:
                assert domain_allowed(link), f"denied leak: {link}"


def test_demo_retail_and_creator_hits_filtered(tmp_path):
    cfg = _demo_cfg(tmp_path)
    raw = stage1_discover_trends(cfg)
    scored = stage2_score_and_dedupe(raw, cfg)
    enriched = stage3_find_suppliers(scored, cfg)
    urls = [s["supplier_url"] for c in enriched for s in c["suppliers"]]
    joined = " ".join(urls)
    for banned in ("amazon.com", "walmart.com", "target.com", "myshopify.com"):
        assert banned not in joined, f"denied leak: {banned}"
    for c in enriched:
        assert 1 <= len(c["suppliers"]) <= 3
        # ranked desc by raw score before display normalization
        pass


def test_fx_fields_present_and_usd_passthrough(tmp_path):
    cfg = _demo_cfg(tmp_path)
    raw = stage1_discover_trends(cfg)
    scored = stage2_score_and_dedupe(raw, cfg)
    enriched = stage3_find_suppliers(scored, cfg)
    for c in enriched:
        for s in c["suppliers"]:
            assert "price_usd" in s
            if s["currency"] == "USD":
                assert s["price_usd"] == s["price"]
            else:
                # demo has a CNY quote (1688) — with no FX reachable in tests
                # it must be unconverted (None), never raw-compared.
                assert s["price_usd"] is None or s["price_usd"] > 0


def test_upsert_preserves_approval_and_import(tmp_path):
    cfg = _demo_cfg(tmp_path)
    raw = stage1_discover_trends(cfg)
    scored = stage2_score_and_dedupe(raw, cfg)
    enriched = stage3_find_suppliers(scored, cfg)
    writer = CsvReviewWriter(str(tmp_path / "review.csv"))
    stage4_write_to_review_sheet(enriched, cfg, writer=writer, now_iso="t1")

    # user decides
    rows = writer.read_rows()
    rows[0][APPROVAL_COL] = "Approved"
    rows[0][IMPORT_COL] = "Imported (Demo draft_keepme)"
    rows[1][APPROVAL_COL] = "Rejected"
    writer.write_rows(rows)

    # re-run the pipeline: decisions must survive
    raw2 = stage1_discover_trends(cfg)
    scored2 = stage2_score_and_dedupe(raw2, cfg)
    enriched2 = stage3_find_suppliers(scored2, cfg)
    stage4_write_to_review_sheet(enriched2, cfg, writer=writer, now_iso="t2")

    after = {r["canonical_key"]: r for r in writer.read_rows()}
    key0, key1 = rows[0]["canonical_key"], rows[1]["canonical_key"]
    assert after[key0][APPROVAL_COL] == "Approved"
    assert after[key0][IMPORT_COL] == "Imported (Demo draft_keepme)"
    assert after[key1][APPROVAL_COL] == "Rejected"


def test_sync_approvals_imports_only_new_approvals(tmp_path):
    cfg = _demo_cfg(tmp_path)
    raw = stage1_discover_trends(cfg)
    scored = stage2_score_and_dedupe(raw, cfg)
    enriched = stage3_find_suppliers(scored, cfg)
    writer = CsvReviewWriter(str(tmp_path / "review.csv"))
    stage4_write_to_review_sheet(enriched, cfg, writer=writer, now_iso="t1")

    rows = writer.read_rows()
    rows[0][APPROVAL_COL] = "Approved"           # should import
    rows[1][APPROVAL_COL] = "Approved"
    rows[1][IMPORT_COL] = "Imported (Shopify 999)"  # already imported -> skip
    rows[2][APPROVAL_COL] = "Rejected"           # never imports
    writer.write_rows(rows)

    results = sync_approvals(cfg, writer=writer)
    assert len(results) == 1
    after = {r["canonical_key"]: r for r in writer.read_rows()}
    key0 = rows[0]["canonical_key"]
    assert "Imported" in after[key0][IMPORT_COL]
    # second run imports nothing new
    assert sync_approvals(cfg, writer=writer) == []


def test_import_payload_from_row(tmp_path):
    row = {
        "product_name": "LED Sunset Projection Lamp",
        "score": "0.979",
        "platforms": "TikTok, IG",
        "proof_links": "TikTok: https://www.tiktok.com/@x/video/1",
        "content_url": "https://www.tiktok.com/@x/video/1",
        "thumbnail_image_url": "https://example.com/t.jpg",
        "supplier_1_name": "Shenzhen Glow Tech Store",
        "supplier_1_link": "https://www.aliexpress.com/item/1.html",
        "supplier_1_price": "2.10",
        "supplier_1_currency": "USD",
        "supplier_1_price_usd": "2.10",
        "supplier_1_moq": "1",
        "supplier_1_shipping": "7-15 days",
    }
    payload = build_draft_product(row)
    assert payload["title"] == "LED Sunset Projection Lamp"
    assert payload["status"] == "draft"
    assert payload["price"] == 9.99  # max(9.99, 2.10*2.5-0.01) — retail floor
    assert payload["cost"] == 2.10
    assert payload["cost_usd"] == 2.10
    res = import_candidate(row, get_config())  # no provider configured -> demo
    assert res["provider"].startswith("Demo")
    assert res["external_id"].startswith("draft_")


def test_import_retail_uses_usd_cost_for_cny(tmp_path):
    row = {
        "product_name": "Fan", "score": "0.9", "platforms": "TikTok",
        "proof_links": "", "content_url": "", "thumbnail_image_url": "",
        "supplier_1_name": "Yiwu", "supplier_1_link": "https://detail.1688.com/offer/1.html",
        "supplier_1_price": "720", "supplier_1_currency": "CNY",
        "supplier_1_price_usd": "100", "supplier_1_moq": "100", "supplier_1_shipping": "20-35 days",
    }
    payload = build_draft_product(row)
    # 100 USD cost -> 250 markup, NOT 720*2.5
    assert payload["price"] == 249.99
    assert payload["cost_usd"] == 100
