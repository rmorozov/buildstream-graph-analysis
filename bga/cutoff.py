"""UX-1807: what early cutoff would have saved between two captures.

BuildStream's key hashes the dependencies' keys, never their output, so a
rebuild that comes out byte-identical still re-keys everything above it.
Both outputs exist after the second build, so the skipped set is replayed
over them rather than assumed: walking the candidate's graph in dependency
order, a re-keyed element rebuilds when its own inputs moved (its weak key
did) or something in its build scope came out different; otherwise an ideal
cutoff keeps the baseline's artifact and the build is saved.

Anything unread counts as different, so the saving is a lower bound.
"""

import os
from typing import Optional

from . import schemas
from .artifact_weight import read_outputs
from .plural import plural

ASSUMPTIONS = {
    "ideal_cutoff": "BuildStream has no early cutoff: the saving is what one would have skipped, "
    "by a snapshot import or by hashing outputs instead of keys.",
    "unread_is_different": "An artifact that could not be read on both sides counts as changed, "
    "so the saving is a lower bound where artifacts are missing.",
    "work_not_wall": "Seconds are the skipped elements' own build durations summed, not wall clock.",
    "environment_not_compared": "A dependency's integration commands run in its declared environment, which is not "
    "compared: an edit to that alone reads identical.",
    "one_change": "One pair of builds prices the change between them, not the project's usual change.",
}

CONVENTION = (
    "A replay over two builds that both ran. `identical` compares the files tree a consumer "
    "stages and the public data it reads."
)

TOP = 10


def run_view(analyzer) -> dict:
    """The parts of one loaded and analysed run this reads."""
    from .graph.edg import compute_element_durations
    from .ingest.models import TaskKind

    context, graph = analyzer.run_context, analyzer.graph
    keys = {element.uid: _resolved(element.cache_key) for element in graph.elements}
    recorded = _recorded(getattr(context, 'artifact_outputs', None))
    cachedir = (getattr(context, 'cache_capacity', None) or {}).get('cachedir')
    source = "capture"
    if recorded is None:
        # A capture older than the block: its cache may still be on this machine.
        source = "cache"
        recorded = read_outputs(cachedir, None, keys.items()) if cachedir else {}
    built = [
        task
        for task in analyzer.normalized_tasks or []
        if task.task_key.task_kind is TaskKind.BUILD and task.status in (None, "SUCCESS")
    ]
    return {
        "graph": graph,
        "keys": keys,
        "outputs": recorded,
        "outputs_from": source,
        "build_us": compute_element_durations(built),
    }


def _resolved(key: Optional[str]) -> Optional[str]:
    """`bst show` prints a key it could not resolve as question marks; two of those are not one key."""
    return key if key and key.strip("?") else None


def _recorded(block) -> Optional[dict]:
    """The capture's rows, a malformed one read as incomplete rather than trusted."""
    rows = block.get("elements") if isinstance(block, dict) else None
    if not isinstance(rows, dict):
        return None
    return {uid: row if _well_formed(row) else {"source": "incomplete"} for uid, row in rows.items()}


def _well_formed(row) -> bool:
    if not isinstance(row, dict) or not isinstance(row.get("source"), str):
        return False
    return row["source"] != "ref" or bool(row.get("files") and row.get("public_data"))


def project(baseline: dict, candidate: dict) -> dict:
    """`cutoff/v1` over two `run_view`s: refused, or priced."""
    document = {
        "runs": [_run_summary(role, run) for role, run in (("baseline", baseline), ("candidate", candidate))],
        "convention": CONVENTION,
        "assumptions": [{"id": key, "text": text} for key, text in ASSUMPTIONS.items()],
        "refusals": _refusals(baseline, candidate),
        "cutoff": None,
    }
    if not document["refusals"]:
        document["cutoff"] = _priced(baseline, candidate)
    return schemas.stamp(document, schemas.CUTOFF)


def _run_summary(role: str, run: dict) -> dict:
    rows = run["outputs"].values()
    return {
        "role": role,
        "run": run.get("run"),
        "run_id": run.get("run_id"),
        "elements": len(run["keys"]),
        "artifacts_read": sum(1 for row in rows if row.get("source") == "ref"),
        "artifacts_from": run["outputs_from"],
    }


def _refusals(baseline: dict, candidate: dict) -> list[dict]:
    def refuse(check, sentence):
        return [{"check": check, "sentence": sentence}]

    # The directory, not `run_id`: that hashes the configuration, and an uncommitted edit leaves it alone.
    if baseline.get("run") and os.path.realpath(baseline["run"]) == os.path.realpath(candidate["run"]):
        return refuse("same_run", "The same run is named twice: name the build before the change and the one after.")
    if not (any(baseline["keys"].values()) and any(candidate["keys"].values())):
        return refuse("no_cache_keys", "A run carries no cache keys, so nothing says which elements were re-keyed.")
    if not set(baseline["keys"]) & set(candidate["keys"]):
        return refuse("no_shared_elements", "The two runs share no element: they are not builds of one project.")
    unread = [role for role, run in (("baseline", baseline), ("candidate", candidate)) if not _readable(run)]
    if unread:
        return refuse(
            "no_artifacts",
            f"No artifact of the {' or the '.join(unread)} could be read, from the capture or from the cache it "
            "names. Snapshot both builds with this bga, on the machine that holds their cache.",
        )
    return []


def _readable(run: dict) -> bool:
    return any(row.get("source") == "ref" for row in run["outputs"].values())


def _verdict(uid: str, baseline: dict, candidate: dict) -> tuple[str, Optional[str]]:
    """`(verdict, why it is unknown)` for one re-keyed element."""
    if uid not in baseline["keys"]:
        return "unknown", "new_element"
    if not (baseline["keys"][uid] and candidate["keys"].get(uid)):
        return "unknown", "unresolved_key"
    rows = []
    for role, run in (("baseline", baseline), ("candidate", candidate)):
        row = run["outputs"].get(uid) or {"source": "ref_absent"}
        if row.get("source") != "ref":
            return "unknown", f"{role}_{row.get('source')}"
        rows.append(row)
    old, new = rows
    if old["files"] != new["files"]:
        return "different", None
    return ("identical", None) if old["public_data"] == new["public_data"] else ("public_data_differs", None)


def _own_inputs(uid: str, baseline: dict, candidate: dict) -> Optional[bool]:
    """Did the element's own inputs move? `None` when either weak key was not read."""
    old = (baseline["outputs"].get(uid) or {}).get("weak_key")
    new = (candidate["outputs"].get(uid) or {}).get("weak_key")
    return None if not (old and new) else old != new


def _cause(own: Optional[bool], dependency_moved: bool) -> str:
    """What re-keyed the element. A compose, filter or script (and a `strict: true` edge) hashes its dependencies'
    weak keys too, so under one that moved its own says less."""
    if own is None:
        return "unknown"
    if not own:
        return "dependency"
    return "own_or_dependency" if dependency_moved else "own"


def _priced(baseline: dict, candidate: dict) -> dict:
    from .graph.edg import compute_rebuild_reach

    graph = candidate["graph"]
    reach, stages = compute_rebuild_reach(graph), compute_rebuild_reach(graph, scope_only=True)
    old_keys, build_us = baseline["keys"], candidate["build_us"]
    rows: list[dict] = []
    drifted: list[str] = []
    unread: list[str] = []
    # Bitsets over the graph: the elements whose build scope holds an output the cutoff replay changed, one
    # that merely read different, and one whose weak key moved.
    changed = differs = own_moved = 0
    for uid in reach.topological():
        key = candidate["keys"].get(uid)
        verdict, unknown = _verdict(uid, baseline, candidate)
        if key and key == old_keys.get(uid):
            if verdict != "identical":
                # Evicted and rebuilt, or two caches: its consumers staged something else, or may have.
                (unread if verdict == "unknown" else drifted).append(uid)
                changed |= stages.mask(uid)
                differs |= stages.mask(uid)
            continue
        bit = reach.bit(uid)
        own = _own_inputs(uid, baseline, candidate)
        cause = _cause(own, bool(own_moved & bit))
        # An unread or failed baseline leaves no artifact to keep.
        skipped = cause == "dependency" and verdict != "unknown" and not changed & bit
        same = verdict == "identical"
        if not skipped and not same:
            changed |= stages.mask(uid)
        irreproducible = verdict == "different" and cause == "dependency" and not differs & bit
        if not same:
            differs |= stages.mask(uid)
        if own is not False:
            own_moved |= stages.mask(uid)
        rows.append(
            {
                "element": uid,
                "verdict": verdict,
                "unknown_reason": unknown,
                "cause": cause,
                "skipped": skipped,
                "irreproducible": irreproducible,
                "build_us": build_us.get(uid),
            }
        )
    recorded = all(dep.also_runtime is not None for dep in graph.dependencies if dep.dependency_type != "runtime")
    return {
        **_weighed(rows, reach),
        "build_scopes": "recorded" if recorded else "widened",
        "same_key_different": sorted(drifted),
        "same_key_unread": sorted(unread),
        "elements": rows,
    }


def _weighed(rows: list[dict], reach) -> dict:
    """The seconds above each row, the rows in order of them, and the totals."""
    rekeyed_us = {row["element"]: row["build_us"] or 0 for row in rows}
    skipped_us = {row["element"]: row["build_us"] or 0 for row in rows if row["skipped"]}
    for row in rows:
        row["above_us"] = reach.weighted_sum(row["element"], rekeyed_us)
    for row in rows:
        stops = row["verdict"] == "identical" and not row["skipped"]
        row["saved_us"] = reach.weighted_sum(row["element"], skipped_us) if stops else None
    rows.sort(key=lambda row: (-(row["saved_us"] or 0), row["saved_us"] is None, -row["above_us"], row["element"]))
    return _totals(rows, rekeyed_us, skipped_us)


def _totals(rows: list[dict], rekeyed_us: dict, skipped_us: dict) -> dict:
    def count(**want):
        return sum(1 for row in rows if all(row[key] == value for key, value in want.items()))

    return {
        "rekeyed": len(rows),
        "identical": count(verdict="identical"),
        "public_data_differs": count(verdict="public_data_differs"),
        "different": count(verdict="different"),
        "unknown": count(verdict="unknown"),
        "irreproducible": count(irreproducible=True),
        "skipped": count(skipped=True),
        "skipped_not_built": count(skipped=True, build_us=None),
        "rekeyed_build_us": sum(rekeyed_us.values()),
        "saved_us": sum(skipped_us.values()),
    }


def _s(us: int) -> str:
    return f"{us / 1e6:.1f}s"


def render(document: dict) -> list[str]:
    """The answer as text, from the document alone."""
    lines = ["Early cutoff: what stopping at an unchanged output would have saved"]
    for run in document["runs"]:
        lines.append(
            f"  {run['role']} {run['run'] or '(unnamed)'}: "
            f"{run['artifacts_read']} of {plural(run['elements'], 'artifact')} read from the {run['artifacts_from']}"
        )
    for refusal in document["refusals"]:
        lines.append(f"  Refused: {refusal['sentence']}")
    priced = document["cutoff"]
    if priced:
        lines += _render_priced(priced)
    lines += [f"  [{assumption['id']}] {assumption['text']}" for assumption in document["assumptions"]]
    return [*lines, f"  {document['convention']}"]


def _render_priced(priced: dict) -> list[str]:
    if not priced["rekeyed"]:
        return ["  No element was re-keyed between the two runs, so there is nothing to cut off."]
    lines = [
        f"  Skipped: {priced['skipped']} of {plural(priced['rekeyed'], 're-keyed element')}, "
        f"{_s(priced['saved_us'])} of {_s(priced['rekeyed_build_us'])} build time [ideal_cutoff] [work_not_wall]",
        f"  Outputs: {priced['identical']} identical under a new key, {priced['different']} different, "
        f"{priced['public_data_differs']} with only the public data changed, "
        f"{priced['unknown']} unknown [unread_is_different]",
    ]
    if priced["build_scopes"] == "widened":
        lines.append(
            "  This graph predates the runtime half of a build edge, so a changed output is taken to reach every "
            "element above it: savings past a second rebuild are missed"
        )
    if priced["skipped_not_built"]:
        lines.append(
            f"  {priced['skipped_not_built']} of the skipped have no build in the candidate (pulled, or already cached), "
            "so they save no build time"
        )
    rows = priced["elements"]
    lines += _table(
        "Came out identical - where a cutoff stops (rows overlap; the total above does not)",
        [(row, row["saved_us"]) for row in rows if row["saved_us"] is not None],
        "saved above",
    )
    lines += _table(
        "Came out different - the most an identical output would have saved",
        [(row, row["above_us"]) for row in rows if row["verdict"] == "different" and not row["skipped"]],
        "re-keyed above",
    )
    if priced["same_key_different"]:
        names = priced["same_key_different"]
        lines.append(f"  Same key, different output - counted as changed ({len(names)}): {_names(names)}")
    if priced["same_key_unread"]:
        names = priced["same_key_unread"]
        lines.append(f"  Same key, unread output - counted as changed ({len(names)}): {_names(names)}")
    drifted = [row["element"] for row in rows if row["irreproducible"]]
    if drifted:
        lines.append(f"  Not reproducible - same inputs, different output ({len(drifted)}): {_names(drifted)}")
    reasons: dict[str, list[str]] = {}
    for row in rows:
        if row["unknown_reason"]:
            reasons.setdefault(row["unknown_reason"], []).append(row["element"])
    for reason, names in sorted(reasons.items()):
        lines.append(f"  Unknown, {reason.replace('_', ' ')} ({len(names)}): {_names(names)}")
    return lines


def _names(names: list[str]) -> str:
    more = f", and {len(names) - TOP} more" if len(names) > TOP else ""
    return ", ".join(names[:TOP]) + more


def _table(title: str, rows: list[tuple], label: str) -> list[str]:
    if not rows:
        return []
    lines = [f"  {title}:"]
    lines += [f"    {_s(value):>9} {label}  {row['element']}" for row, value in rows[:TOP]]
    return lines + ([f"    ... and {len(rows) - TOP} more (--format json has every row)"] if len(rows) > TOP else [])
