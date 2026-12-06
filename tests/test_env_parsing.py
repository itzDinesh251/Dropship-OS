"""GOOGLE_SERVICE_ACCOUNT_JSON parsing: both accepted input forms.

The user pastes the key into the Vercel dashboard — it must work as-is
(raw JSON, exactly as Google provides it) and as a single-line base64 copy.
"""

from __future__ import annotations

import base64
import json

import pytest

from trendscout.sheets import parse_service_account_json

KEY = {
    "type": "service_account",
    "project_id": "demo-123",
    "private_key_id": "abc",
    "private_key": "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADAN\n-----END PRIVATE KEY-----\n",
    "client_email": "svc@demo-123.iam.gserviceaccount.com",
    "client_id": "123",
}


def test_raw_json_pasted_as_is():
    assert parse_service_account_json(json.dumps(KEY)) == KEY


def test_raw_multiline_json_as_google_gives_it():
    raw = "{\n  \"type\": \"service_account\",\n  \"project_id\": \"demo-123\"\n}"
    assert parse_service_account_json(raw) == {"type": "service_account", "project_id": "demo-123"}


def test_base64_single_line():
    b64 = base64.b64encode(json.dumps(KEY).encode()).decode()
    assert parse_service_account_json(b64) == KEY


def test_base64_with_accidental_line_wraps():
    b64 = base64.b64encode(json.dumps(KEY).encode()).decode()
    wrapped = "\n".join(b64[i : i + 40] for i in range(0, len(b64), 40))
    assert parse_service_account_json(wrapped) == KEY


def test_garbage_rejected_with_clear_error():
    with pytest.raises(ValueError, match="raw JSON"):
        parse_service_account_json("not-a-key")


def test_empty_rejected():
    with pytest.raises(ValueError, match="empty"):
        parse_service_account_json("   ")
