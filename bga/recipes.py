"""UX-4664: what the page of one recipe reads: when each built element ran, what beside it, and its CPU by kind of work.

`recipes.json` is the server's to its own page, made when a page of a recipe is opened, and it goes into a saved report. It is no
contract, as `other_builds`' documents are none.
"""

import json
import os
from pathlib import Path
from statistics import median
from typing import Optional

from . import work_kinds
from .ingest.models import TaskKind

#: An element that took less CPU says little of what a recipe usually spends it on.
LEAST_CPU_US = 20 * 1_000_000
#: Neighbours a page names.
_BESIDE = 3
#: Recipes a saved report carries, the longest: as many as the page's map draws.
SAVED = 200
#: How far over the usual share a kind of work stands before the page says so.
_MORE = 0.12


def _spans(tasks) -> dict[str, tuple[int, int]]:
    """`{element: (start, finish)}` of its longest build, the length every path reads (UX-53)."""
    spans: dict[str, tuple[int, int]] = {}
    for task in tasks:
        if task.task_key.task_kind == TaskKind.BUILD:
            uid, held = task.task_key.element_uid, spans.get(task.task_key.element_uid)
            if held is None or task.finish_us - task.start_us > held[1] - held[0]:
                spans[uid] = (task.start_us, task.finish_us)
    return spans


def _beside(uid: str, spans: dict[str, tuple[int, int]]) -> dict:
    start, finish = spans[uid]
    over = {
        other: min(finish, b) - max(start, a)
        for other, (a, b) in spans.items()
        if other != uid and a < finish and b > start
    }
    longest = sorted(over, key=lambda other: (-over[other], other))
    return {"count": len(over), "longest": longest[:_BESIDE]}


def _sources(run: str) -> dict[str, str]:
    """`{element: where its first source comes from}`."""
    try:
        with open(os.path.join(run, "sources.json"), encoding="utf-8") as handle:
            read = json.load(handle).get("elements") or {}
    except (OSError, ValueError, AttributeError):
        return {}
    return {uid: rows[0]["identity"] for uid, rows in read.items() if rows and rows[0].get("identity")}


def _usual(work: dict[str, dict[str, int]]) -> dict[str, float]:
    """The middle share of each kind of work, over the elements that took `LEAST_CPU_US` or more."""
    enough = [spent for spent in work.values() if sum(spent.values()) >= LEAST_CPU_US]
    if len(enough) < 3:
        return {}
    return {
        kind: round(median(spent.get(kind, 0) / sum(spent.values()) for spent in enough), 4)
        for kind in work_kinds.NAMES
    }


def _work(spent: Optional[dict[str, int]]) -> Optional[dict]:
    if not spent:
        return None
    whole = sum(spent.values())
    seen = {kind: cpu_us for kind, cpu_us in spent.items() if kind != work_kinds.UNSEEN}
    return {kind: [cpu_us, round(cpu_us / whole, 4)] for kind, cpu_us in sorted(seen.items(), key=lambda one: -one[1])}


def _unseen(spent: Optional[dict[str, int]]) -> float:
    """The share of its CPU that no program of it reported."""
    return round(spent.get(work_kinds.UNSEEN, 0) / sum(spent.values()), 4) if spent else 0.0


def _more_than_usual(spent: Optional[dict[str, int]], usual: dict[str, float]) -> Optional[str]:
    """The kind of work it spends most over the usual share on, where that is `_MORE` or more and it took CPU enough to say."""
    if not spent or not usual or (whole := sum(spent.values())) < LEAST_CPU_US:
        return None
    over = {
        kind: cpu_us / whole - usual[kind]
        for kind, cpu_us in spent.items()
        if kind not in (work_kinds.REST, work_kinds.UNSEEN)
    }
    kind = max(over, key=lambda one: over[one], default=None)
    return kind if kind and over[kind] >= _MORE else None


def read(run: str) -> dict:
    """Every element the run built, the longest first."""
    from .analyzer import BuildEfficiencyAnalyzer
    from .edge_whatif import native_report_beside

    analyzer = BuildEfficiencyAnalyzer()
    analyzer.analyze(Path(run))
    tasks = analyzer.normalized_tasks
    spans, sources = _spans(tasks), _sources(run)
    known = [element.uid for element in getattr(analyzer.graph, "elements", ())]
    work = work_kinds.cpu_by_kind(native_report_beside(run, known))
    origin = min((task.start_us for task in tasks), default=0)
    usual = _usual({uid: spent for uid, spent in work.items() if uid in spans})
    return {
        "span_us": max((task.finish_us for task in tasks), default=0) - origin,
        "built": len(spans),
        "kinds": work_kinds.NAMES,
        "usual": usual,
        "recipes": {
            uid: {
                "start_us": spans[uid][0] - origin,
                "duration_us": spans[uid][1] - spans[uid][0],
                "beside": _beside(uid, spans),
                "work": _work(work.get(uid)),
                "unseen": _unseen(work.get(uid)),
                "more_than_usual": _more_than_usual(work.get(uid), usual),
                "source": sources.get(uid),
            }
            for uid in sorted(spans, key=lambda uid: (spans[uid][0] - spans[uid][1], uid))
        },
    }


def saved(document: dict) -> Optional[dict]:
    """What a saved report carries: the `SAVED` longest, and none where no program was read, for it can try nothing either."""
    if not any(one["work"] for one in document["recipes"].values()):
        return None
    held = dict(list(document["recipes"].items())[:SAVED])
    for one in held.values():
        one["beside"]["longest"] = [other for other in one["beside"]["longest"] if other in held]
    return {**document, "recipes": held}
