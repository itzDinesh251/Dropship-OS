"""Review-table decisions: the sheet mirrors on-page actions without clobbering."""

from __future__ import annotations

from trendscout.sheets import CsvReviewWriter, apply_decision


def test_apply_decision_updates_only_the_matching_row(tmp_path):
    w = CsvReviewWriter(str(tmp_path / "rq.csv"))
    w.write_rows([
        {"canonical_key": "a", "product_name": "A", "score": 0.6,
         "Approve/Reject": "Pending", "Import_Status": "Imported (demo draft_a)"},
        {"canonical_key": "b", "product_name": "B", "score": 0.5,
         "Approve/Reject": "Approved", "Import_Status": ""},
    ])
    assert apply_decision(w, "a", "Rejected") == "synced to review table"
    out = {r["canonical_key"]: r for r in w.read_rows()}
    assert out["a"]["Approve/Reject"] == "Rejected"
    assert out["a"]["Import_Status"] == "Imported (demo draft_a)"  # untouched
    assert out["b"]["Approve/Reject"] == "Approved"                # untouched


def test_apply_decision_unknown_key_reports_not_found(tmp_path):
    w = CsvReviewWriter(str(tmp_path / "rq.csv"))
    w.write_rows([{"canonical_key": "a", "Approve/Reject": "Pending"}])
    assert apply_decision(w, "zzz", "Approved") == "row not found in review table"
    assert w.read_rows()[0]["Approve/Reject"] == "Pending"
