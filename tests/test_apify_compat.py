"""apify-client SDK generation compatibility for run_actor.

The live Discovery-only test surfaced: "ActorClient.call() got an unexpected
keyword argument 'timeout_secs'" — apify-client 3.x renamed the run bound to
run_timeout (timedelta). These locks pin that run_actor works against BOTH
SDK generations without crashing.
"""

import datetime
import sys
import types

from trendscout.apify import run_actor

ITEMS = [{"title": "A", "url": "https://x.example/1"}]


class _FakeDataset:
    def iterate_items(self):
        return iter(ITEMS)


def _install_client(monkeypatch, call_impl, result):
    """Install a fake apify_client module; return the captured client class."""

    class FakeApifyClient:
        last = None

        def __init__(self, token):
            self.token = token
            self.call_kwargs = None
            FakeApifyClient.last = self

        def actor(self, actor_id):
            self.actor_id = actor_id
            return self

        def dataset(self, dataset_id):
            self.dataset_id = dataset_id
            return _FakeDataset()

        def call(self, **kwargs):
            self.call_kwargs = kwargs
            return result

    # Bind the version-specific call signature for introspection.
    FakeApifyClient.call = call_impl
    mod = types.ModuleType("apify_client")
    mod.ApifyClient = FakeApifyClient
    monkeypatch.setitem(sys.modules, "apify_client", mod)
    return FakeApifyClient


def test_run_actor_v3_sdk_run_timeout_timedelta(monkeypatch):
    """apify-client 3.x: call(*, run_input, run_timeout: timedelta, wait_duration)."""

    class Run:
        default_dataset_id = "ds-v3"

    def call_v3(self, *, run_input=None, run_timeout=None, wait_duration=None, timeout=None):
        self.call_kwargs = {
            "run_input": run_input,
            "run_timeout": run_timeout,
            "wait_duration": wait_duration,
        }
        return Run()

    Fake = _install_client(monkeypatch, call_v3, Run())
    out = run_actor("tok", "owner~slug", {"q": 1}, timeout_s=90)
    assert out == ITEMS
    c = Fake.last
    assert c.call_kwargs["run_timeout"] == datetime.timedelta(seconds=90)
    assert c.call_kwargs["wait_duration"] == datetime.timedelta(seconds=90)
    assert c.call_kwargs["run_input"] == {"q": 1}
    assert c.dataset_id == "ds-v3"


def test_run_actor_v1_sdk_timeout_secs(monkeypatch):
    """apify-client 1.x/2.x: call(run_input, timeout_secs, wait_secs) -> dict."""

    def call_v1(self, run_input=None, timeout_secs=None, wait_secs=None):
        self.call_kwargs = {
            "run_input": run_input,
            "timeout_secs": timeout_secs,
            "wait_secs": wait_secs,
        }
        return {"defaultDatasetId": "ds-v1"}

    Fake = _install_client(monkeypatch, call_v1, {"defaultDatasetId": "ds-v1"})
    out = run_actor("tok", "owner~slug", {"q": 2}, timeout_s=60)
    assert out == ITEMS
    c = Fake.last
    assert c.call_kwargs["timeout_secs"] == 60
    assert c.call_kwargs["wait_secs"] == 60
    assert c.dataset_id == "ds-v1"


def test_run_actor_handles_missing_dataset(monkeypatch):
    def call_v3(self, *, run_input=None, run_timeout=None, wait_duration=None):
        self.call_kwargs = {"run_input": run_input}
        return None

    _install_client(monkeypatch, call_v3, None)
    assert run_actor("tok", "owner~slug", {}) == []
