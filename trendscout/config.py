"""Environment-driven configuration. No secrets in code — see .env.example."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v else default


@dataclass(frozen=True)
class Config:
    # Stage 1 — discovery (Apify actors; override actor IDs as needed)
    apify_token: str | None = field(default_factory=lambda: _env("APIFY_TOKEN"))
    actors: dict = field(
        default_factory=lambda: {
            "tiktok": _env("APIFY_TIKTOK_ACTOR", "clockworks~tiktok-scraper"),
            "meta-ads": _env("APIFY_META_ADS_ACTOR", "apify~facebook-ads-scraper"),
            "pinterest": _env("APIFY_PINTEREST_ACTOR", "memo23~pinterest-search-scraper"),
            "reddit": _env("APIFY_REDDIT_ACTOR", "apify~reddit-scraper"),
            "trends": _env("APIFY_TRENDS_ACTOR", "axiomworks~google-trends-scraper"),
            "amazon": _env("APIFY_AMAZON_ACTOR", "junglee~amazon-crawler"),
        }
    )
    minea_api_key: str | None = field(default_factory=lambda: _env("MINEA_API_KEY"))
    pinterest_access_token: str | None = field(
        default_factory=lambda: _env("PINTEREST_ACCESS_TOKEN")
    )

    # Stage 3 — supplier lookups
    aliexpress_reverse_actor: str = field(
        default_factory=lambda: _env(
            "APIFY_ALIEXPRESS_REVERSE_ACTOR", "compass~aliexpress-reverse-image-search"
        )
    )
    cj_api_key: str | None = field(default_factory=lambda: _env("CJ_API_KEY"))
    spocket_api_key: str | None = field(default_factory=lambda: _env("SPOCKET_API_KEY"))
    zendrop_api_key: str | None = field(default_factory=lambda: _env("ZENDROP_API_KEY"))

    # Persistent review store — Supabase (Postgres via PostgREST). Preferred
    # when both vars are set; then Google Sheets; then the local CSV fallback.
    supabase_url: str | None = field(default_factory=lambda: _env("SUPABASE_URL"))
    supabase_service_role_key: str | None = field(
        default_factory=lambda: _env("SUPABASE_SERVICE_ROLE_KEY")
    )

    # Stage 4 — review sheet (Google Sheets via service account). On Vercel,
    # prefer GOOGLE_SERVICE_ACCOUNT_JSON (the key JSON as an env var string)
    # since there is no persistent filesystem to hold the key file.
    google_service_account_file: str | None = field(
        default_factory=lambda: _env("GOOGLE_SERVICE_ACCOUNT_FILE")
    )
    google_service_account_json: str | None = field(
        default_factory=lambda: _env("GOOGLE_SERVICE_ACCOUNT_JSON")
    )
    google_sheet_id: str | None = field(default_factory=lambda: _env("GOOGLE_SHEET_ID"))
    review_worksheet: str = field(default_factory=lambda: _env("REVIEW_WORKSHEET", "Review_Queue"))

    # Import-on-approve providers (priority order in importing.py)
    shopify_store_domain: str | None = field(
        default_factory=lambda: _env("SHOPIFY_STORE_DOMAIN")
    )
    shopify_admin_token: str | None = field(
        default_factory=lambda: _env("SHOPIFY_ADMIN_TOKEN")
    )
    autods_webhook_url: str | None = field(default_factory=lambda: _env("AUTODS_WEBHOOK_URL"))
    dsers_webhook_url: str | None = field(default_factory=lambda: _env("DSERS_WEBHOOK_URL"))

    # Stage 2 — scoring knobs (spec defaults)
    score_threshold: float = field(default_factory=lambda: float(_env("SCORE_THRESHOLD", "0.5")))
    top_n_per_week: int = field(default_factory=lambda: int(_env("TOP_N_PER_WEEK", "20")))
    top_n_suppliers: int = 3

    # Discovery quality, Phase 1 (additive knobs; defaults preserve spend):
    # A4 — posts older than this are rejected as "stale_post" (verified
    # createTime/createTimeISO output fields).
    max_post_age_days: int = field(default_factory=lambda: int(_env("MAX_POST_AGE_DAYS", "30")))
    # A5 — TikTok hashtag feed (verified `hashtags` input field). The
    # existing text query stays (C-013). Comma-separated, configurable.
    tiktok_hashtags: list = field(
        default_factory=lambda: [
            t.strip().lstrip("#")
            for t in (_env("TIKTOK_HASHTAGS", "tiktokmademebuyit,tiktokshopfinds,amazonfinds,viralproducts,homegadgets") or "").split(",")
            if t.strip()
        ]
    )

    # Local state (baselines + demo run counter + CSV fallback). On Vercel
    # only /tmp is writable, so the default moves there automatically.
    data_dir: str = field(
        default_factory=lambda: _env(
            "DATA_DIR", "/tmp/trendscout-data" if os.environ.get("VERCEL") else "data"
        )
    )


def get_config() -> Config:
    return Config()


def pipeline_mode(cfg: Config | None = None) -> str:
    """Demo/live dual mode: demo when no scraper credential is configured.
    LIVE mode must never mix synthetic rows into the feed."""
    cfg = cfg or get_config()
    return "demo" if not cfg.apify_token else "live"
