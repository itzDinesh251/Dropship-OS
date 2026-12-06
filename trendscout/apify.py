"""Direct Apify calls via the official apify-client SDK (no middleware)."""

from __future__ import annotations


def run_actor(token: str, actor: str, run_input: dict, timeout_s: int = 90) -> list:
    """Run an Apify actor synchronously and return its dataset items.

    Actor IDs use the 'owner~slug' form (e.g. 'compass~aliexpress-reverse-image-search').
    """
    from apify_client import ApifyClient

    client = ApifyClient(token)
    run = client.actor(actor).call(run_input=run_input, timeout_secs=timeout_s)
    if not run:
        return []
    dataset_id = run.get("defaultDatasetId")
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
