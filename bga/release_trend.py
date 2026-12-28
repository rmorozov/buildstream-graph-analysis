"""`UX-4008`: `release-trend/v1`, what each release costs to build and what moved since the one before.

A release is the name a pipeline declared (`BGA_RELEASE`). Compared are finished builds of one kind, one build class and
one machine. The design, with what was turned down, is `docs/design/release-cost.md`.
"""

import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Optional

from . import buildclass, counted, run_store, schemas
from . import shown as qty
from .compare import DEFAULT_BAND_WINDOW, MIN_BASELINE_RUNS, classify_against_band, compute_band, widen_band
from .plural import plural
from .project_graph import printable
from .store_aggregate import host_class

WINDOW, NEEDS = DEFAULT_BAND_WINDOW, MIN_BASELINE_RUNS
_SHOWN = 5  # elements a pair of releases prints
_FEW = 5  # under this many builds the noise itself is a guess
_VERSION = re.compile(r"[0-9]{1,18}(\.[0-9]{1,18})*")
_NO_RELEASE, _OTHER_CLASS, _NO_TIME = "no_release", "other_class", "no_recorded_duration"
_NO_ELEMENTS = "no_element_times"
_OWN_WORDS = {
    _NO_RELEASE: "declared no release",
    _OTHER_CLASS: "of another build type",
    _NO_TIME: "with no recorded time",
    _NO_ELEMENTS: "with no readable element times",
}
_KINDS = {"full": "builds from nothing", "incremental": "builds on a cache", "unknown": "builds of an unrecorded kind"}


def _median(values) -> int:
    """In whole microseconds, so that an element's change and the rest add up exactly."""
    ordered = sorted(values)
    half = len(ordered) // 2
    return ordered[half] if len(ordered) % 2 else (ordered[half - 1] + ordered[half]) // 2


def _outside(samples: list, median: int) -> bool:
    band = compute_band(samples)
    if band is None:
        return False
    said = classify_against_band(median, widen_band(band, _median(samples)))
    return said not in ("no_significant_change", "within_observed_range")


def _moved(before: list, after: list) -> bool:
    """Outside the noise of either release: judged by the earlier one alone, 3 nights call 80 of 500 unchanged elements moved."""
    return _outside(before, _median(after)) and _outside(after, _median(before))


def _duration_us(context: dict) -> Optional[int]:
    from .ingest.loader import MAX_SPAN_US

    clock = context.get("wall_clock")
    if not isinstance(clock, dict):
        return None
    start, end = clock.get("start_us"), clock.get("end_us")
    if type(start) is not int or type(end) is not int:
        return None
    return end - start if 0 <= end - start <= MAX_SPAN_US else None


def _json(run_dir: str, name: str) -> dict:
    try:
        with open(os.path.join(run_dir, name), encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _build_times(run_dir: str) -> Optional[dict[str, int]]:
    """Each element's build time in one run, every BUILD task of it; `None` where the trace does not say them all."""
    times: Counter = Counter()
    spans = _json(run_dir, "trace.json").get("spans")
    for span in spans if isinstance(spans, list) else ():
        if not isinstance(span, dict):
            return None
        uid, _, stage = str(span.get("task_key")).partition("|")
        if stage.startswith("BUILD|"):
            took = span.get("dur_us")
            if type(took) is not int or took < 0:
                return None
            times[uid] += took
    queue = (run_store.run_context(run_dir).get("queue_summary") or {}).get("build") or {}
    processed = queue.get("processed")  # what BuildStream says it built: fewer in the trace is a lost measurement
    return dict(times) if times and not (type(processed) is int and len(times) < processed) else None


def _elements_of(run_dir: str) -> Optional[set]:
    rows = _json(run_dir, "graph.json").get("elements")
    return {str(row.get("uid")) for row in rows if isinstance(row, dict)} if isinstance(rows, list) else None


def _release_of(context: dict) -> Optional[str]:
    name = context.get("release")
    return name if isinstance(name, str) and name.strip() else None


def _class_of(context: dict) -> dict:
    declared = context.get("build_class")
    return declared if isinstance(declared, dict) else {}


def _type_of(context: dict) -> Optional[str]:
    kind = _class_of(context).get("type")
    return kind if isinstance(kind, str) and kind else None


def _variant_of(context: dict) -> tuple:
    variant = _class_of(context).get("variant")
    pairs = variant.items() if isinstance(variant, dict) else ()
    return tuple(sorted((str(name), str(value)) for name, value in pairs))


def _ordered(first_seen: list) -> tuple[str, list]:
    """By version where every name is one: a fix for 27.1 can be built after 28.0.0 has begun."""
    if all(_VERSION.fullmatch(name) for name in first_seen):
        return "version", sorted(first_seen, key=lambda name: [int(part) for part in name.split(".")])
    return "first_capture", list(first_seen)


def _classes(contexts: list) -> list[dict]:
    """The build types the store holds, each with its builds and the releases they name."""
    held: dict[Optional[str], list] = {}
    for _, context in contexts:
        held.setdefault(_type_of(context), []).append(_release_of(context))
    return [
        {
            "type": kind,
            "builds": len(names),
            "undeclared": names.count(None),
            "releases": _ordered(list(dict.fromkeys(name for name in names if name)))[1],
        }
        for kind, names in sorted(held.items(), key=lambda row: (row[0] is None, row[0] or ""))
    ]


def _priced(run_dirs: list, duration_us: int) -> dict:
    """The CPUs the release's builds were priced at, as `analyze` prices one; null where they are not all the same."""
    from .floors.cpu import priced_cpus
    from .ingest.loader import load_run_context

    paths = [Path(run) / "run-context.json" for run in run_dirs]
    paths = [path if path.is_file() else path.with_name("run_context.json") for path in paths]  # its old name
    found = [priced_cpus(load_run_context(path)).get("priced_cpus") for path in paths]
    cpus = found[0] if all(one == found[0] for one in found) else None
    return {"priced_cpus": cpus, "core_us": duration_us * cpus["count"] if cpus else None}


def _newest(runs: list, left: Counter) -> list:
    """The last builds that say what each element took, oldest first; one that does not is counted in `left`."""
    kept: list = []
    for run, wall in reversed(runs):
        if len(kept) == WINDOW:
            break
        times = _build_times(run)
        if times is None:
            left[_NO_ELEMENTS] += 1
        else:
            kept.append((run, wall, times))
    return kept[::-1]


def _release(name: str, runs: list, left: Counter) -> dict:
    """One release's figures over its newest finished builds, and what `_change` reads of it under `_`."""
    before = left[_NO_ELEMENTS]
    kept = _newest(runs, left)
    row = {
        "release": name,
        "finished": len(runs) - left[_NO_ELEMENTS] + before,
        "read": 0,
        "duration_us": None,
        "longest_us": None,
    }
    row.update(elements_us=None, elements=None, seldom_built=None, priced_cpus=None, core_us=None)
    if len(kept) < NEEDS:
        return row
    walls = [wall for _, wall, _ in kept]
    samples: dict[str, list] = {}
    for _, _, times in kept:
        for uid, took in times.items():
            samples.setdefault(uid, []).append(took)
    usual = {uid: _median(took) for uid, took in samples.items() if len(took) * 2 > len(kept)}
    row.update(
        read=len(kept),
        duration_us=_median(walls),
        longest_us=max(walls),
        elements_us=sum(usual.values()),
        elements=len(usual),
        seldom_built=len(samples) - len(usual),
        **_priced([run for run, _, _ in kept], _median(walls)),
    )
    row["_"] = {"walls": walls, "samples": samples, "usual": usual, "newest": kept[-1][0]}
    return row


def _presence(uid: str, old: dict, new: dict, graphs: list) -> str:
    """`new` and `gone` where the other release has no such element: neither timed there nor in its graph."""
    if uid in old["usual"] and uid in new["usual"]:
        return "both"
    came = uid in new["usual"]
    other, held = (old, graphs[0]) if came else (new, graphs[1])
    absent = uid not in other["samples"] and held is not None and uid not in held
    return ("new" if came else "gone") if absent else ("built_more_often" if came else "built_less_often")


def _change(before: dict, after: dict) -> dict:
    """What moved between two releases: rows for the elements that did, and the sum of the others."""
    old, new = before["_"], after["_"]
    graphs = [_elements_of(side["newest"]) for side in (old, new)]
    rows, rest, unjudged = [], 0, 0
    for uid in old["usual"].keys() | new["usual"].keys():
        a, b = old["usual"].get(uid), new["usual"].get(uid)
        was, now = old["samples"].get(uid, []), new["samples"].get(uid, [])
        presence, moved = _presence(uid, old, new, graphs), (b or 0) - (a or 0)
        judged = min(len(was), len(now)) >= NEEDS
        if presence == "both" and not (judged and _moved(was, now)):
            rest += moved
            unjudged += not judged
            continue
        rows.append(
            {
                "element_uid": uid,
                "presence": presence,
                "before_us": a,
                "after_us": b,
                "change_us": moved,
                "built_before": len(was),
                "built_after": len(now),
            }
        )
    rows.sort(key=lambda row: (-abs(row["change_us"]), row["element_uid"]))
    return {
        "before": before["release"],
        "after": after["release"],
        "duration_change_us": after["duration_us"] - before["duration_us"],
        "duration_ratio": after["duration_us"] / before["duration_us"] if before["duration_us"] else None,
        "inside_noise": not _moved(old["walls"], new["walls"]),
        "elements_change_us": after["elements_us"] - before["elements_us"],
        "moved": rows,
        "rest_us": rest,
        "unjudged": unjudged,
    }


def _populations(members: list, order: list, left: Counter) -> list[dict]:
    """One entry a machine, variant and kind of build; the largest first."""
    groups: dict[tuple, list] = {}
    for run, context, wall in members:
        key = (host_class(context.get("host_manifest")), _variant_of(context))
        groups.setdefault(key, []).append((run, context["release"], wall, counted.kind_of(run)))
    found = []
    for (host, variant), runs in groups.items():
        kinds = Counter(kind for *_, kind in runs)
        known = [kind for kind, _ in kinds.most_common() if kind != "unknown"] or ["unknown"]
        for kind in known:  # an unrecorded kind goes with the usual one, as `counted.why_not` lets it
            mine = [
                (run, name, wall) for run, name, wall, its in runs if (known[0] if its == "unknown" else its) == kind
            ]
            found.append(
                _population({"host_class": host, "variant": dict(variant), "run_mode": kind}, mine, order, left)
            )
    return sorted(found, key=lambda one: -sum(row["finished"] for row in one["releases"]))


def _population(named: dict, runs: list, order: list, left: Counter) -> dict:
    by_release: dict[str, list] = {}
    for run, name, wall in runs:
        by_release.setdefault(name, []).append((run, wall))
    rows = [_release(name, by_release[name], left) for name in order if name in by_release]
    known = [row for row in rows if row["read"]]
    changes = [_change(before, after) for before, after in zip(known, known[1:])]
    for row in rows:
        row.pop("_", None)
    return {**named, "releases": rows, "changes": changes}


def read(project: str, kind: Optional[str] = None, bundles: Optional[str] = None) -> dict:
    """The document for the store of `project`; `bundles` is the tree it was unpacked from, for the reader."""
    runs = [os.path.join(snapshot, run_store.RUN_SUBDIR) for snapshot in run_store.list_runs(project)]
    contexts = [(run, run_store.run_context(run)) for run in runs]
    left: Counter = Counter()
    members, seen = [], []
    for run, context in contexts if kind is not None else ():
        release = _release_of(context)
        wall = _duration_us(context)
        if _type_of(context) != kind:
            left[_OTHER_CLASS] += 1
        elif release is None:
            left[_NO_RELEASE] += 1
        else:
            seen.append(release)
            why = counted.why_not(run) or (_NO_TIME if wall is None else None)
            if why:
                left[why] += 1
            else:
                members.append((run, context, wall))
    ordered_by, order = _ordered(list(dict.fromkeys(seen)))
    populations = _populations(members, order, left)
    return schemas.stamp(
        {
            "source": {"kind": "bundles" if bundles else "store", "path": bundles or os.path.abspath(project)},
            "captures": len(runs),
            "type": kind,
            "classes": _classes(contexts),
            "ordered_by": ordered_by if order else None,
            "window": WINDOW,
            "needs": NEEDS,
            "populations": populations,
            "left_out": dict(sorted(left.items())),
        },
        schemas.RELEASE_TREND,
    )


def _signed(us: int) -> str:
    return ("+" if us > 0 else "") + qty.duration(us)


def _table(rows: list) -> list[str]:
    """Columns as wide as their widest cell; the first and the last stand left."""
    widths = [max(len(row[at]) for row in rows) for at in range(len(rows[0]))]
    last = len(widths) - 1
    return [
        "  ".join(
            cell.ljust(w) if at in (0, last) else cell.rjust(w) for at, (cell, w) in enumerate(zip(row, widths))
        ).rstrip()
        for row in rows
    ]


def _against(change: Optional[dict]) -> str:
    if change is None:
        return ""
    share = f" ({change['duration_ratio'] - 1:+.0%})" if change["duration_ratio"] is not None else ""
    noise = ", inside the noise" if change["inside_noise"] else ""
    return f"{_signed(change['duration_change_us'])}{share}{noise}, against {printable(change['before'])}"


def _release_lines(one: dict) -> list[str]:
    from .report.rate import core_hours

    against = {change["after"]: change for change in one["changes"]}
    rows: list[tuple[str, ...]] = [
        ("release", "builds", "time", "longest", "elements' time", "core-hours", "change in time")
    ]
    for row in one["releases"]:
        name = printable(row["release"])
        if not row["read"]:
            rows.append(
                (name, str(row["finished"]), "-", "-", "-", "-", f"too few: {NEEDS} finished builds are needed")
            )
            continue
        cpus = row["priced_cpus"]
        priced = core_hours(row["duration_us"], cpus).removesuffix(" core-hours") if cpus else "-"
        times = [qty.duration(row[key]) for key in ("duration_us", "longest_us", "elements_us")]
        rows.append((name, str(row["read"]), *times, priced, _against(against.get(row["release"]))))
    return [f"  {line}" for line in _table(rows)]


def _how(row: dict, change: dict, reads: dict) -> str:
    if row["presence"] in ("new", "gone"):
        return row["presence"]
    if row["presence"] == "both":
        return f"{qty.duration(row['before_us'])} -> {qty.duration(row['after_us'])}"
    return (
        f"built in {row['built_after']} of {reads[change['after']]} builds, "
        f"{row['built_before']} of {reads[change['before']]} before"
    )


def _change_lines(change: dict, reads: dict) -> list[str]:
    total, shown = change["elements_change_us"], change["moved"][:_SHOWN]
    more = len(change["moved"]) - len(shown)
    rest = total - sum(row["change_us"] for row in shown)
    rows = [(_signed(row["change_us"]), printable(row["element_uid"]), _how(row, change, reads)) for row in shown]
    others = f"the rest: {plural(more, 'more element')} that moved, and those inside their noise"
    others = others if more else "every other element, inside its noise"
    if change["unjudged"]:
        others += f"; {change['unjudged']:,} built too seldom to judge"
    rows.append((_signed(rest), others, ""))
    width = max(len(row[0]) for row in rows)
    lines = [
        "",
        f"  {printable(change['before'])} -> {printable(change['after'])}: elements' time {_signed(total)}",
        *(f"    {moved:>{width}}  {name}{f'  {how}' if how else ''}" for moved, name, how in rows),
    ]
    if min(reads[change["before"]], reads[change["after"]]) < _FEW:
        lines.append(f"    One side has fewer than {_FEW} builds: a small move here may be chance.")
    return lines


def _heading(one: dict, kind: Optional[str]) -> str:
    build = buildclass.label({"type": kind, "variant": one["variant"]})
    return (
        f"{printable(build or '')}, {_KINDS.get(one['run_mode'], one['run_mode'])}, on {printable(one['host_class'])}"
    )


def _class_lines(document: dict) -> list[str]:
    lines = ["Name the build type to compare with --type. This store holds:"]
    for row in document["classes"]:
        named = ", ".join(map(printable, row["releases"])) or "none"
        kind = printable(row["type"]) if row["type"] else "(no build type declared)"
        lines.append(f"  {kind}: {plural(row['builds'], 'build')}, releases: {named}")
    usable = [row["type"] for row in document["classes"] if row["type"] and row["releases"]]
    if usable:
        where = ["--bundles", document["source"]["path"]] if document["source"]["kind"] == "bundles" else []
        lines += ["", f"  {qty.command_line(['bga', 'release-trend', '--type', usable[0], *where])}"]
    else:
        lines += [
            "",
            "No build here names both. Set BGA_BUILD_TYPE=night and BGA_RELEASE=27.1.0 where the pipeline captures.",
        ]
    return lines


def _left_lines(document: dict) -> list[str]:
    left = document["left_out"]
    own = [f"{left[why]:,} {words}" for why, words in _OWN_WORDS.items() if left.get(why)]
    others = {why: count for why, count in left.items() if why not in _OWN_WORDS}
    said = own + ([counted.said(others)] if others else [])
    return ["", f"Left out: {', '.join(said)}."] if said else []


def _price_lines(document: dict) -> list[str]:
    from .report.rate import preambles

    held = [row["priced_cpus"] for one in document["populations"] for row in one["releases"] if row["priced_cpus"]]
    said = dict.fromkeys(line for cpus in held for line in preambles(None, None, cpus))
    return ["", *said] if said else []


def render(document: dict) -> str:
    if document["type"] is None:
        return "\n".join(_class_lines(document))
    lines = [f"What each release costs to build: the median of its last {WINDOW} finished builds"]
    bare = []
    for one in document["populations"]:
        reads = {row["release"]: row["read"] for row in one["releases"]}
        if not any(reads.values()):
            bare.append(one)
            continue
        lines += ["", _heading(one, document["type"]), *_release_lines(one)]
        for change in one["changes"]:
            lines += _change_lines(change, reads)
        if len(one["releases"]) > 1 and not one["changes"]:
            lines += ["", f"  Nothing to compare: one release here has {NEEDS} finished builds."]
    for one in bare:
        named = ", ".join(f"{printable(row['release'])} ({row['finished']})" for row in one["releases"])
        lines += [
            "",
            f"Too few to read, {_heading(one, document['type'])}: {named}. {NEEDS} finished builds of a release are needed.",
        ]
    if not document["populations"]:
        lines += ["", f"No finished build of type {printable(document['type'])} names a release."]
    elif not any(one["changes"] for one in document["populations"]) and len(document["populations"]) > 1:
        lines += ["", "No machine built two of these releases the same way, so there is no difference to print."]
    seldom = [
        f"{printable(row['release'])} {row['seldom_built']:,}"
        for one in document["populations"]
        for row in one["releases"]
        if row["seldom_built"]
    ]
    if seldom:
        lines += ["", f"Not in the elements' time, built by half of the builds or fewer: {', '.join(seldom)}."]
    return "\n".join([*lines, *_left_lines(document), *_price_lines(document)])
