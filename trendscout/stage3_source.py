"""Stage 3 — Auto-sourcing. Reverse image search on wholesale/dropship
marketplaces ONLY (domain policy in trendscout.domain), ranked by the spec
formula on FX-normalized prices. Top 3 suppliers are attached to each
candidate as supplier_N_* fields."""

from __future__ import annotations

from .config import Config, get_config, pipeline_mode
from .suppliers import find_suppliers


def stage3_find_suppliers(scored_data: list, cfg: Config | None = None) -> list:
    """Scored candidates -> candidates with top-3 ranked suppliers."""
    cfg = cfg or get_config()
    mode = pipeline_mode(cfg)
    for cand in scored_data:
        cand["suppliers"] = find_suppliers(
            cand["canonical_key"],
            cand.get("keyword") or cand["product_name"],
            cand.get("thumbnail_image_url") or "",
            cfg,
            mode,
        )
    return scored_data
