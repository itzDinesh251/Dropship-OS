"""TrendScout — pure-Python dropshipping product-research pipeline.

Four stages chained by ``main.run_pipeline()``:

    stage1_discover_trends()          -> raw trend rows (Raw_Trend_Feed)
    stage2_score_and_dedupe(raw)      -> scored, deduped candidates
    stage3_find_suppliers(scored)     -> candidates + top-3 suppliers
    stage4_write_to_review_sheet(...) -> Google Sheet review table

Every stage is a plain function: any trigger (manual CLI, cron, a workflow
tool later) can call ``run_pipeline()`` unmodified.
"""

__all__ = ["run_pipeline"]


def __getattr__(name: str):
    if name == "run_pipeline":
        from main import run_pipeline

        return run_pipeline
    raise AttributeError(name)
