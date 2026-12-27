"""Stand-in for UX-4000's `bga/counted.py`; the slowdown gate's own file replaces it."""

from pathlib import Path
from typing import Optional

from . import run_store


def kind_of(run_dir: str) -> str:
    queue = (run_store.run_context(run_dir).get("queue_summary") or {}).get("build") or {}
    skipped = queue.get("skipped")
    if not isinstance(skipped, int):
        return "unknown"
    return "incremental" if skipped else "full"


def why_not(run_dir: str, kind: Optional[str] = None, cached_too: bool = False) -> Optional[str]:
    from .exceptions import IngestionError
    from .ingest.loader import load_run_context

    try:
        context = load_run_context(Path(run_dir) / "run-context.json")
    except (OSError, ValueError, IngestionError):
        return "unreadable"
    if context.incomplete_reason:
        return context.incomplete_reason
    if not cached_too and (context.built_element_count == 0 or run_store.built_nothing(run_dir)):
        return "built_nothing"
    if kind not in (None, "unknown") and context.run_mode not in ("unknown", kind):
        return "other_kind"
    return None


def said(by_reason: dict[str, int]) -> str:
    words = {"built_nothing": "built nothing", "other_kind": "of another kind"}
    return ", ".join(f"{count} {words.get(why, why)}" for why, count in sorted(by_reason.items()))
