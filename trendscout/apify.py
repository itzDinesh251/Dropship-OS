"""Direct Apify calls via the official apify-client SDK (no middleware)."""

from __future__ import annotations

import datetime
import inspect


def _call_actor(actor_client, run_input: dict, timeout_s: int):
    """Call ActorClient.call() across apify-client SDK generations.

    v1/v2 take ``timeout_secs`` (seconds); v3.x renamed the run bound to
    ``run_timeout`` (a timedelta), added ``wait_duration``, and made every
    parameter keyword-only. Introspect the installed client instead of
    pinning one SDK generation — the original call crashed on v3 with
    "unexpected keyword argument 'timeout_secs'".
    """
    params = inspect.signature(actor_client.call).parameters
    kwargs = {"run_input": run_input}
    if "timeout_secs" in params:  # apify-client 1.x/2.x
        kwargs["timeout_secs"] = timeout_s
    if "wait_secs" in params:  # apify-client 1.x/2.x client wait bound
        kwargs["wait_secs"] = timeout_s
    if "run_timeout" in params:  # apify-client 3.x (timedelta)
        kwargs["run_timeout"] = datetime.timedelta(seconds=timeout_s)
    if "wait_duration" in params:  # apify-client 3.x client wait bound
        kwargs["wait_duration"] = datetime.timedelta(seconds=timeout_s)
    return actor_client.call(**kwargs)


def _dataset_id_of(run) -> str:
    """Extract the default dataset id from a call() result.

    v1/v2 return a dict keyed 'defaultDatasetId'; v3 returns a Run object
    with a default_dataset_id attribute.
    """
    if not run:
        return ""
    if isinstance(run, dict):
        return str(run.get("defaultDatasetId") or run.get("default_dataset_id") or "")
    return str(
        getattr(run, "default_dataset_id", "") or getattr(run, "defaultDatasetId", "") or ""
    )


def run_actor(token: str, actor: str, run_input: dict, timeout_s: int = 90) -> list:
    """Run an Apify actor synchronously and return its dataset items.

    Actor IDs use the 'owner~slug' form (e.g. 'compass~aliexpress-reverse-image-search').
    """
    from apify_client import ApifyClient

    client = ApifyClient(token)
    run = _call_actor(client.actor(actor), run_input, timeout_s)
    dataset_id = _dataset_id_of(run)
    if not dataset_id:
        return []
    return list(client.dataset(dataset_id).iterate_items())


def as_num(v, default: float = 0.0) -> float:
    try:
        n = float(v)
        return n if n == n and abs(n) != float("inf") else default
    except (TypeError, ValueError):
        return default


def as_str(v, default: str = "") -> str:
    return v if isinstance(v, str) and v else default
