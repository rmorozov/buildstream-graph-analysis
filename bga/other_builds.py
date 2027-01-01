"""`UX-4661`: what the report page and the page for all builds read beside one run: the pair, the store, the year.

Three documents, each made when a page asks for it. They are the server's to its own pages, as `run.json` is, so none
is a contract: `cutoff.json` is `bga cutoff`'s own document, and the other two hold what `bga snapshot`,
`bga release-trend`, `bga churn` and `bga moves` say, cut to what a page draws.
"""

import json
import os
from pathlib import Path
from typing import Optional

from . import buildclass, capacity_model, churn, cutoff, moves, release_trend, run_store
from .cache_trend import MIN_BASELINE_RUNS, _band_findings
from .project_graph import ProjectError
from .store_aggregate import UNKNOWN_HOST_CLASS, aggregate, class_label

#: Builds a day the fleet table is made for, and the average wait it aims at: assumed here, and said on the page.
RATES = (100, 200, 400)
TARGET_WAIT_US = 5 * 60 * 1_000_000
#: Builds drawn as marks on one line, the newest; the figures beside them are over all.
MARKS = 60
_TOP = 12  # rows of a list
_MOVED = 5  # elements a pair of releases names


def _context(run: str) -> dict:
    try:
        with open(os.path.join(run, "run-context.json"), encoding="utf-8") as handle:
            read = json.load(handle)
    except (OSError, ValueError):
        return {}
    return read if isinstance(read, dict) else {}


def pair_recorded(*runs: str) -> bool:
    """Whether each run recorded what its builds made: without that there is no telling a wasted rebuild."""
    blocks = [_context(run).get("artifact_outputs") for run in runs]
    return all(isinstance(block, dict) and block.get("elements") for block in blocks)


def pair(baseline: str, run: str) -> dict:
    """`bga cutoff BASELINE RUN`'s document."""
    from .analyzer import BuildEfficiencyAnalyzer

    views = []
    for one in (baseline, run):
        analyzer = BuildEfficiencyAnalyzer()
        run_id = analyzer.analyze(Path(one)).run_id
        views.append({**cutoff.run_view(analyzer), "run": run_store.as_typed(one), "run_id": run_id})
    return cutoff.project(*views)


# The store --------------------------------------------------------------------------------------------------------


def _finished(listing: dict) -> list[dict]:
    rows = listing.get("snapshots") or []
    return [row for row in rows if not row.get("incomplete_reason") and row.get("total_duration_us") is not None]


def _day(stamp: str) -> str:
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}"


def _build(row: dict) -> dict:
    return {"stamp": row["stamp"], "duration_us": row["total_duration_us"]}


def _machine(host: str, rows: list[dict], entry: Optional[dict]) -> dict:
    shape = (entry or {}).get("duration_us") or {}
    return {
        "host_class": host,
        "builds": len(rows),
        "median_us": shape.get("median"),
        "longest_us": max(row["total_duration_us"] for row in rows),
        "marks": [_build(row) for row in rows[-MARKS:]],
    }


def _kind(label: Optional[str], rows: list[dict], classes: dict[str, dict]) -> dict:
    """The builds of one declared kind: each machine apart, because a middle over two of them is nobody's."""
    by_host: dict[str, list[dict]] = {}
    for row in rows:
        by_host.setdefault(row.get("host_class") or UNKNOWN_HOST_CLASS, []).append(row)
    machines = [
        _machine(host, mine, classes.get(class_label(host, mine[0].get("build_class"))))
        for host, mine in by_host.items()
    ]
    machines.sort(key=lambda one: (one["median_us"] or one["longest_us"], one["host_class"]))
    by_length = sorted(rows, key=lambda row: (row["total_duration_us"], row["stamp"]))
    hits = [{"hit_share": row["cache_hit_rate"]} for row in rows if row.get("cache_hit_rate") is not None]
    shares = [row["hit_share"] for row in hits]
    return {
        "kind": label,
        "builds": len(rows),
        "shortest": _build(by_length[0]),
        "longest": {**_build(by_length[-1]), "host_class": by_length[-1].get("host_class")},
        "machines": machines,
        "cache": {
            "builds": len(shares),
            "newest": shares[-1],
            "lowest": min(shares),
            "highest": max(shares),
            "judged": len(shares) > MIN_BASELINE_RUNS,
            "worse": [found["title"] for found in _band_findings(hits)],
        }
        if shares
        else None,
    }


def _releases(project: str) -> list[dict]:
    """`bga release-trend` for each kind of build that names a release."""
    found = []
    for named in release_trend.read(project)["classes"]:
        if not (named["type"] and named["releases"]):
            continue
        for one in release_trend.read(project, named["type"])["populations"]:
            rows = [
                {key: row[key] for key in ("release", "finished", "read", "duration_us", "longest_us")}
                for row in one["releases"]
            ]
            changes = [
                {
                    **{key: change[key] for key in ("before", "after", "duration_change_us", "inside_noise")},
                    "moved": [
                        {key: row[key] for key in ("element_uid", "presence", "change_us")}
                        for row in change["moved"][:_MOVED]
                    ],
                }
                for change in one["changes"]
            ]
            kind = buildclass.label({"type": named["type"], "variant": one["variant"]})
            found.append({"kind": kind, "host_class": one["host_class"], "releases": rows, "changes": changes})
    return found


def store(project: str, listing: dict) -> dict:
    """Every finished build of the store, by kind and machine, and the machines a day's builds would need."""
    rows, summed = _finished(listing), aggregate(listing)
    classes = {class_label(one["host_class"], one.get("build_class")): one for one in summed["host_classes"]}
    kinds: dict[Optional[str], list[dict]] = {}
    for row in rows:
        kinds.setdefault(buildclass.label(row.get("build_class")), []).append(row)
    return {
        "builds": len(rows),
        "left_out": summed["excluded"],
        "since": _day(rows[0]["stamp"]) if rows else None,
        "until": _day(rows[-1]["stamp"]) if rows else None,
        "kinds": [
            _kind(label, held, classes)
            for label, held in sorted(kinds.items(), key=lambda one: (-len(one[1]), one[0] or ""))
        ],
        "fleet": {
            "target_wait_us": TARGET_WAIT_US,
            "needs_runs": capacity_model.FLEET_RUNS,
            "most_machines": capacity_model.FLEET_MAX,
            "machines": capacity_model.fleets(listing, RATES, TARGET_WAIT_US),
        },
        "releases": _releases(project),
    }


# The year ---------------------------------------------------------------------------------------------------------


def has_year(project: Optional[str]) -> bool:
    """Whether the project has a git log to replay: two looks, and no replay."""
    if project is None:
        return False
    try:
        churn._checkout(project)
    except ProjectError:
        return False
    return True


def targets(run: str) -> tuple:
    """What the build was asked for: a move counts on what those need."""
    asked = _context(run).get("run_identity") or {}
    return tuple(asked.get("targets") or ()) if isinstance(asked, dict) else ()


def year(project: str, run: str, asked: tuple = (), pair_read: Optional[dict] = None) -> dict:
    """`bga churn` and `bga moves` over one replay of the last 365 days, in this run's build times."""
    replayed = churn.history(project, None, asked, None, run)
    document, cost = replayed.document, replayed.document["rebuild_cost"]
    ranked = moves.read(project, None, asked, None, moves.Asked(run_dir=run, pair=pair_read, churn=replayed))
    causes = {row["name"]: row for row in cost.get("causes") or []}
    counts = document["commits"]
    return {
        "window": document["window"],
        "commits": {
            key: counts[key] for key in ("replayed", "not_judged", "keying", "half", "rekeying_half", "rekeyed_builds")
        },
        "ranked_by": ranked["ranked_by"],
        "not_priced": cost.get("not_priced"),
        "build_us": cost.get("build_us"),
        "priced_elements": cost.get("priced_elements"),
        "priced_share": cost["priced_builds"] / counts["rekeyed_builds"]
        if cost.get("priced_builds") and counts["rekeyed_builds"]
        else None,
        "causes": [
            {key: row.get(key) for key in ("name", "commits", "rekeyed_builds", "build_us")}
            for row in list(causes.values())[:_TOP]
        ],
        "moves": [
            {key: row.get(key) for key in ("move", "name", "does", "evidence", "builds", "build_us", "share")}
            for row in ranked["moves"][:_TOP]
        ],
        "moves_found": len(ranked["moves"]),
        "before": ranked["before"],
        "after": ranked["after"],
        "elements": {
            row["name"]: {
                "changes": row["direct_commits"],
                "rebuilds": row["rekeyed_commits"],
                "build_us": causes.get(row["name"], {}).get("build_us"),
            }
            for row in document["elements"]
            if row["rekeyed_commits"]
        },
    }
