"""No string headed for logs or API clients may contain a secret value."""

from __future__ import annotations

from trendscout.redaction import redact_secrets


def test_values_and_url_fragments_redacted(monkeypatch):
    monkeypatch.setenv("APIFY_TOKEN", "secret-apify-token-123")
    monkeypatch.setenv("AUTODS_WEBHOOK_URL", "https://hooks.example.com/s3cr3tpath")
    monkeypatch.setenv("SHOPIFY_ADMIN_TOKEN", "shpat_9f8e7d6c5b4a3210")
    msg = (
        "err secret-apify-token-123 url https://hooks.example.com/s3cr3tpath "
        "split /s3cr3tpath tok shpat_9f8e7d6c5b4a3210"
    )
    out = redact_secrets(msg)
    for frag in ("secret-apify-token-123", "s3cr3tpath", "shpat_9f8e7d6c5b4a3210"):
        assert frag not in out
    assert "err" in out and "url" in out and "split" in out


def test_non_secret_env_values_survive(monkeypatch):
    monkeypatch.setenv("SCORE_THRESHOLD", "0.5")
    monkeypatch.setenv("REVIEW_WORKSHEET", "Review_Queue")
    assert redact_secrets("threshold 0.5 in Review_Queue") == "threshold 0.5 in Review_Queue"


def test_short_secret_values_never_mangle_text(monkeypatch):
    monkeypatch.setenv("APIFY_TOKEN", "abc")  # too short to trust as a marker
    assert redact_secrets("abc def abc") == "abc def abc"


def test_plain_env_names_not_treated_as_secrets(monkeypatch):
    monkeypatch.setenv("SOME_PLAIN_VALUE", "hello-world-value")
    assert redact_secrets("hello-world-value") == "hello-world-value"
