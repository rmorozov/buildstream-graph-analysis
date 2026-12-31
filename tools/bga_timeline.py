"""UX-188: one timeline, both planes, one command.

Field feedback: *"recheck that we can produce chrome:tracing compatible
output for plane2 capture — maybe we can make some kind of merge tool
that can merge timeline from plane 1 and plane 2."*

Round 20 ground-truthed it and found the pieces already there:
`bga log-to-chrome` renders a snapshot's Plane 1 log, every extraction
wrote `run/chrome_trace.json` (`UX-452` stopped it - nothing read the
copy, and `--format chrome` below renders the same shape on demand),
and `bga native-to-chrome combined <plane1_chrome> <raw_log> <out>
--anchor-element X` is precisely the plane merge the field asked for. Three things kept a user from reaching
it, and none of them was the merge:

1. Snapshots did not retain the raw Plane 2 log the combined mode reads
   (`UX-188` item 1 - they do now, gzipped).
2. Wrong input succeeded silently (item 3 - it refuses now).
3. **Nobody composed it.** Reaching the merged timeline took three
   commands with invented paths, which is the pre-`UX-126` shape that
   `bga snapshot` exists to end.

This is item 2: the one command. It composes what already works rather
than reimplementing it, so the merged trace is byte-identical to what
the three-command form produced.

The anchor: `combined` aligns Plane 2's monotonic clock onto Plane 1's
wall clock using one element that appears in both. Given no
`--anchor-element`, this picks the longest-running element the Plane 2
capture actually traced - the one whose span is least sensitive to a
small alignment error.
"""

import argparse
import contextlib
import gzip
import json
import os
import shutil
import sys
from typing import Optional

from bga import hostinfo
from bga import scratch as scratch_dirs

HELP = """Render one Chrome-trace timeline for a snapshot, both planes in it.

Plane 1's element schedule always; Plane 2's process lanes underneath it
when the snapshot kept its raw trace log (`bga snapshot` keeps one by
default). Open the result with Perfetto (https://ui.perfetto.dev) or
chrome://tracing.
"""

RAW_LOG_NAME = "plane2.log.gz"
WRAPPED_LOG_NAME = "build.log"
RUN_SUBDIR = "run"
# `UX-380`: the analysis the capture wrote beside the run, which is
# where the graph-structural facts a slice now carries come from.
# Named in `run_store` so the layout has one authority.
from bga.run_store import ANALYSIS_NAME, PLANE2_NAME, as_typed

# `UX-298`: the two shapes this command can write. TrackEvent is
# Perfetto's own - a stream of packets, written as the records arrive
# and gzipped on the way out - and it is the default because it is what
# the tool the events are for reads natively. Chrome JSON stays for
# `chrome://tracing` and for anyone whose pipeline already parses it;
# it is the compatibility path, not the current one.
FORMAT_TRACKEVENT = "trackevent"
FORMAT_CHROME = "chrome"
FORMATS = (FORMAT_TRACKEVENT, FORMAT_CHROME)

DEFAULT_OUTPUT = {
    FORMAT_TRACKEVENT: "timeline.perfetto-trace.gz",
    FORMAT_CHROME: "timeline.json",
}

# Perfetto counts in nanoseconds; both planes here count in
# microseconds, and Plane 2 in seconds before that.
NS_PER_US = 1000

# --------------------------------------------------------------------------
# `UX-308`: the trace dictionary's slice half.
#
# A slice used to carry its name and nothing else, and for Plane 2 that
# name is the command **truncated to 120 characters** - so the argv tail
# that tells two compiler invocations apart was not in the trace at all.
# Everything below was already in the record or the run directory; none
# of it is new capture.
#
# These keys are a **contract**, not a convenience. They are what a
# details panel shows, what `extract_arg(arg_set_id, 'debug.<key>')`
# selects on, and what `UX-312`'s canned questions are written against -
# so renaming one silently breaks a query someone saved. The guard holds
# the emitted set and this table equal in both directions.
#
# Order is the order a reader meets them: the thing they opened the
# slice for first.
#
# **`cmd` is not here, and its absence is the contract.** `UX-308`
# published it because the name was trimmed to 120 characters and the
# argv tail had to live somewhere; `UX-333` untrimmed the name, so the
# annotation would be the same string a second time. A saved query
# reading `debug.cmd` gets NULL now and must read `slice.name` instead
# - a declared break, recorded here rather than discovered.
PLANE2_ANNOTATIONS = (
    # `UX-321`: **the join key, on both planes.** `UX-210` designed
    # `element-commands` around "the element uid both planes carry", and
    # `UX-308` gave the key to Plane 1 only - so the question filtered
    # Plane 2 slices on a key no Plane 2 slice had and returned zero rows
    # on every trace this emitter can write, silently, because
    # `extract_arg` on an absent key is NULL rather than an error.
    #
    # The alternative was to route the question through the lane's
    # *name* (`native: <element>`), and it is declined: the name is a
    # label - it carries the kind in brackets and is built for a reader
    # at a glance - while the uid is the identity the rest of the tool
    # joins on. A question that parsed a label would be reading the
    # presentation to recover the data.
    (
        "element",
        "the BuildStream element this belongs to - the task it is "
        "for on Plane 1, the sandbox the process ran in on Plane 2. "
        "The same uid on both, which is what lets one query join "
        "them",
    ),
    # `UX-433`: the key a **pivot** needs. `s.name` is the whole command
    # line - 14,424 near-unique strings on the audited capture - so
    # `group by s.name` yields one row per invocation and never one per
    # program. Nothing else on a Plane 2 slice names the executable.
    #
    # **The path as exec'd, not the basename.** `/usr/bin/cc` and
    # `/usr/lib/gcc/x86_64-linux-gnu/12/cc1` are different answers to
    # "which program", and a query can take the basename from a path
    # (`substr(exe, ...)` after the last `/`) while nothing can recover
    # a path from a basename. The `by-executable` question groups on the
    # path and the reader who wants the coarser answer trims it.
    #
    # Not `debug.cmd` restored: `UX-333` measured the full argv at +75.1%
    # when kept beside the interned name, and that decision stands. An
    # executable path is short and low-cardinality - a build uses tens of
    # distinct programs against tens of thousands of command lines - so
    # it interns almost for free. Measured in this item's Outcome.
    (
        "exe",
        "the program this process ran, argv stripped - the path as it "
        "was exec'd, so `/usr/bin/cc` and a compiler's own `cc1` stay "
        "different programs. What to pivot on when the question is "
        "which *program* the build spends its time in",
    ),
    (
        "src",
        "which mechanism recorded it: `hook` (the LD_PRELOAD hook, loaded at exec) or `spine` (the ptrace supervisor)",
    ),
    (
        "cpu_us",
        "CPU microseconds this process itself used, from its own "
        "`getrusage` at exit or the spine's read at the exit-stop",
    ),
    (
        "max_rss_kb",
        "peak resident kilobytes of this process alone - never "
        "summed with another's, which never held it at the same "
        "moment",
    ),
    (
        "exit_status",
        "how it ended, in the spine's own vocabulary: a "
        "decimal exit code, or `signal:N` for a process the "
        "kernel killed. The hook cannot see one - its "
        "destructor runs before the process has a status, and "
        "not at all when it is killed - so a hook-only record "
        "carries no key rather than a zero",
    ),
    (
        "exec_chain",
        "how many `execve`s this one record collapses - a shell that exec'd a compiler is one process and two commands",
    ),
    # `UX-379`: the three axes the same `getrusage` call already
    # carried. Per process, like `cpu_us` and `max_rss_kb` beside them.
    (
        "read_bytes",
        "block-layer bytes this process read - what reached the "
        "device, so a read served from the page cache is 0 and a "
        "large figure is genuinely disk",
    ),
    ("written_bytes", "block-layer bytes this process wrote, on the same terms as `read_bytes`"),
    ("major_faults", "page faults this process had to go to disk for - the signal a memory-starved host produces"),
    (
        "involuntary_switches",
        "times the run queue preempted this process "
        "while it still had work. Rises with "
        "oversubscription rather than with work, which "
        "is what separates a contended build from a "
        "busy one",
    ),
)

PLANE1_ANNOTATIONS = (
    (
        "element",
        "the BuildStream element this belongs to - the task it is "
        "for on Plane 1, the sandbox the process ran in on Plane 2. "
        "The same uid on both, which is what lets one query join "
        "them",
    ),
    (
        "element_kind",
        "its kind from the run's own graph (`cmake`, `import`, "
        "`manual`, ...), or `unknown` where the capture "
        "recorded none",
    ),
    ("task_type", "what the scheduler was doing: `build`, `fetch`, `pull`, `push`, `track`"),
    (
        "outcome",
        "the status BuildStream's log closed the task with - "
        "`SUCCESS`, `FAILURE`, `CACHED` or `SKIPPED`. The cache "
        "outcome is the last two, and only where the log states it",
    ),
    # `UX-380`: where the element sits, not only what it is. Every one
    # of these is published by the analyzer and read here rather than
    # recomputed - a second implementation is how the timeline and the
    # report come to disagree about one element.
    (
        "depth",
        "how far down the dependency graph this element sits - the "
        "longest path in edges from a source, which is the level "
        "`parallelism.levels` decomposes the build by. Absent where the "
        "snapshot carries no analysis",
    ),
    (
        "on_critical_path",
        "whether this element is on the chain that sets the "
        "build's finish time. The set every finding in the "
        "report is ranked against",
    ),
    ("downstream_count", "how many elements sit downstream of this one and wait on it"),
    # `UX-469`: **which queue** the task occupied. `attribution`'s
    # `resource_wait_us` is "time work was ready and the capacity to run
    # it was not free" over the whole build, and the report cannot say
    # which of BuildStream's queues was the contended one - the
    # scheduler has several, with separate limits. Every slice carried
    # the plane it came from and nothing about the queue, so that
    # question died at the report's edge.
    (
        "resource",
        "the scheduler resource this task held while it ran - "
        "`PROCESS` for a build slot, `DOWNLOAD` for a fetch or "
        "pull, `UPLOAD` for a push, `CACHE` for a cache query. "
        "BuildStream limits each separately, so this is the queue "
        "`attribution.resource_wait_us` is time spent waiting in - "
        "which that figure, summed over every queue at once, "
        "cannot name",
    ),
)

# The one category, and the one already-pinned constant it earns
# (`EVENT_CATEGORY_IIDS`, reserved by `UX-298` and unused until now).
# A category is what makes a class of slice filterable in the UI and
# selectable in SQL, and "the work that failed" is the class a reader
# opening a broken build's trace is looking for.
CATEGORY_FAILED = "failed"

# `UX-312`. The plane a slice belongs to, as a category - which is the
# channel `UX-210` designed every canned question around and which the
# trace stopped carrying when `UX-298` changed the format underneath
# them. The Chrome JSON converter wrote a `cat` field; the TrackEvent
# emitter had `EVENT_CATEGORY_IIDS` "reserved rather than used" until
# `UX-308` spent it on `failed`, so between those two rounds every
# query saying `where s.category = 'bst-builder'` matched **nothing**
# and returned zero rows in silence.
#
# The names are `UX-210`'s own, unchanged, because a query someone
# saved against the old trace should start working again rather than
# need rewriting. Interned, so a million slices cost two strings.
CATEGORY_PLANE1 = "bst-builder"
CATEGORY_PLANE2 = "native-process"
# `UX-210` named three scopes and the third is the build itself, which
# is `UX-311`'s identity slice: neither plane, and the thing a reader
# selects when they want to know whose run this is. Every slice in the
# trace carries exactly one of these three, so a question scoped by
# scope can never silently miss a class of them.
CATEGORY_RUN = "bst-invocation"


def _executable(cmd) -> Optional[str]:
    """`UX-433`: argv[0] of a recorded command, or `None`.

    The capture writes the command as one string, so this is a split on
    the first space rather than a shell parse - a path with a space in
    it would be cut short, which is a wrong answer this cannot detect
    and a path with a space in it is not something a toolchain has.
    Recorded here rather than pretended away: the alternative is a
    parser for a quoting convention the capture does not use.

    `None` for an empty command, so the key is **absent** on a record
    that has none rather than present and meaningless - the rule every
    annotation beside it follows.
    """
    first = (cmd or "").strip().split(" ", 1)[0]
    return first or None


def _cpu_us(record: dict) -> Optional[int]:
    """What the report counts for it: its own CPU and its shell's forks' (UX-4463)."""
    own, forks = record.get("cpu_us"), record.get("forks_cpu_us")
    return own if forks is None else (own or 0) + forks


def _plane2_annotations(record: dict):
    """`PLANE2_ANNOTATIONS`, filled from one record.

    A key whose field the record does not carry is **absent**, not
    empty: a hook record has no `exit_status` because the hook cannot
    see one, and writing `0` there would state that the process
    succeeded.
    """
    values = {
        # `UX-321`: the join key. Absent rather than `"unknown"` where
        # the record has none - a query that matched `unknown` would be
        # answering about a bucket rather than about an element.
        "element": record.get("element") or None,
        "exe": _executable(record.get("cmd")),
        "src": record.get("src"),
        "cpu_us": _cpu_us(record),
        "max_rss_kb": record.get("max_rss_kb"),
        "exit_status": record.get("exit_status"),
        "exec_chain": record.get("exec_chain"),
        "read_bytes": record.get("read_bytes"),
        "written_bytes": record.get("written_bytes"),
        "major_faults": record.get("major_faults"),
        "involuntary_switches": record.get("involuntary_switches"),
    }
    return [(key, values[key]) for key, _ in PLANE2_ANNOTATIONS if values[key] is not None]


# The one value that means "this process succeeded". `spine.c` writes
# `exit=%d` for a normal exit and `exit=signal:%d` for a killed one, so
# the status is a **string with a vocabulary**, not a number - and
# `"0"` is the whole of the success half of it. Comparing it to the
# integer `0` would have called every process a failure; comparing
# truthiness would have called `"0"` a failure too.
EXIT_STATUS_OK = "0"


def _plane2_categories(record: dict):
    """`failed` on a process that did not exit 0, and on nothing else.

    A record with no `exit_status` at all is **not** categorised: the
    hook cannot observe one, so its absence is missing evidence rather
    than evidence of success, and marking those slices either way would
    state something the capture does not know.
    """
    status = record.get("exit_status")
    if status is None or str(status) == EXIT_STATUS_OK:
        return (CATEGORY_PLANE2,)
    return (CATEGORY_PLANE2, CATEGORY_FAILED)


def element_kinds(snapshot: str) -> dict:
    """element uid -> its kind, from the run's own graph.

    `UX-308`. The kind is a Plane 1 fact that Plane 1's *log* never
    states - it is in `run/graph.json`, which the capture already wrote
    and which is one small entry per element. A snapshot without one
    (or with one this reader cannot parse) yields `{}` and every task
    annotates `unknown`, which is the honest answer rather than a
    missing key.
    """
    path = os.path.join(snapshot, RUN_SUBDIR, "graph.json")
    try:
        with open(path, encoding="utf-8") as handle:
            graph = json.load(handle)
    except (OSError, ValueError):
        return {}
    kinds = {}
    for element in graph.get("elements") or ():
        uid = element.get("uid")
        if uid:
            kinds[uid] = element.get("element_kind") or "unknown"
    return kinds


def task_resources(snapshot: str) -> dict:
    """`(element uid, task kind)` -> the scheduler resource it held.

    `UX-469`. Read from `run/trace.json`, which the capture already
    wrote, in the same shape `element_kinds` reads `graph.json` and
    `element_structure` reads `analyze.json` - the wrapped log is a
    Plane 1 *log* and states none of these three.

    Keyed by both halves because the resource is a fact about the
    **task**, not the element: `lib0.bst`'s fetch held a DOWNLOAD slot
    and its build held a PROCESS one, and a map keyed on the uid alone
    would answer whichever of them it read last.

    `primary_resource` rather than `resources[]`: measured on a
    two-queue capture, every span's list is a one-element list holding
    exactly its `primary_resource` -

        primary_resource: {'DOWNLOAD': 9, 'PROCESS': 9}
        resources:        {('DOWNLOAD',): 9, ('PROCESS',): 9}

    so a second annotation would carry no value the first does not, at
    one more key on every slice. `UX-360`'s volume budget is about the
    page and the argument is the same here.

    `{}` where the snapshot has no trace or one this cannot parse, and
    the key is then simply absent from every slice - the rule every
    annotation in this module follows.
    """
    path = os.path.join(snapshot, RUN_SUBDIR, "trace.json")
    try:
        with open(path, encoding="utf-8") as handle:
            trace = json.load(handle)
    except (OSError, ValueError):
        return {}
    resources = {}
    for span in trace.get("spans") or ():
        # `uid|kind|phase|attempt` - the composite `UX-466`'s census
        # reports dropped because the trace decomposes it, read here as
        # the two parts that name a task.
        parts = str(span.get("task_key") or "").split("|")
        held = span.get("primary_resource")
        if len(parts) >= 2 and parts[0] and parts[1] and held:
            resources[(parts[0], parts[1].upper())] = held
    return resources


def element_structure(snapshot: str) -> dict:
    """element uid -> where it sits in the graph (`UX-380`).

    `{"depth": n, "on_critical_path": bool, "downstream_count": n}`, read
    from the `analyze.json` the capture already wrote beside the run.

    **Read, not recomputed.** All three are published by the analyzer -
    `elements.unweighted_depth`, `elements.downstream_count` and
    `element_join[].on_critical_path` - and a second implementation here
    is exactly how the timeline and the report come to disagree about
    the same element. A snapshot without an analysis (a run directory
    rendered directly, or one captured before `UX-296` wrote one) yields
    `{}`, and the keys are simply absent from every slice - the rule
    every annotation here follows.

    Depth is `UX-41`'s longest path from a source, which is the same
    number `parallelism.levels` decomposes by; a query that groups on it
    is asking the question that decomposition exists to answer.
    """
    path = os.path.join(snapshot, ANALYSIS_NAME)
    try:
        with open(path, encoding="utf-8") as handle:
            analysis = json.load(handle)
    except (OSError, ValueError):
        return {}
    elements = analysis.get("elements") or {}
    depth = elements.get("unweighted_depth") or {}
    downstream = elements.get("downstream_count") or {}
    structure = {}
    for uid, value in depth.items():
        structure.setdefault(uid, {})["depth"] = value
    for uid, value in downstream.items():
        structure.setdefault(uid, {})["downstream_count"] = value
    on_path = set()
    joined = False
    for row in analysis.get("element_join") or ():
        uid = row.get("element")
        if uid and row.get("on_critical_path") is not None:
            joined = True
            structure.setdefault(uid, {})["on_critical_path"] = bool(row["on_critical_path"])
    if joined:
        return structure
    # `UX-431`: the join is Plane 2's table, and a Plane 1 capture has
    # none - so `on_critical_path` was absent from every slice of every
    # single-plane run, while `critical_path_detail` sat in the same
    # document naming the path. The analyzer's answer either way; this
    # only stops asking the plane that does not have to be there.
    #
    # Every element the analysis knows gets the key, `false` included.
    # A key present on some slices and missing from others is a `group
    # by` that silently drops rows, which is the shape `UX-434` is about.
    for row in analysis.get("critical_path_detail") or ():
        uid = row.get("element_uid")
        if uid:
            on_path.add(uid)
    if on_path:
        for uid in structure:
            structure[uid]["on_critical_path"] = uid in on_path
    return structure


def _plane1_outcomes(events) -> dict:
    """`id(begin event)` -> the status its own end reported.

    The outcome is only known when the task closes, and the annotations
    ride the **begin** (`slice_begin`'s own rule). Plane 1 is a handful
    of tasks already held as a list, so pairing B to E by track and
    order costs nothing and puts the whole answer on one packet - rather
    than splitting a slice's facts across two, which a reader would have
    to reassemble.
    """
    open_by_tid: dict[int, list] = {}
    outcomes = {}
    for event in events:
        phase = event.get("ph")
        if phase == "B":
            open_by_tid.setdefault(event.get("tid", 0), []).append(event)
        elif phase == "E":
            pending = open_by_tid.get(event.get("tid", 0))
            if pending:
                began = pending.pop()
                status = (event.get("args") or {}).get("Status")
                if status:
                    outcomes[id(began)] = status
    return outcomes


# --------------------------------------------------------------------------
# `UX-310`: the counter the reserved constant was waiting for.
#
# `UX-298` pinned `TYPE_COUNTER` with the comment "reserved rather than
# used". This is the caller - and it is **one** series, not the three
# the item imagined, for reasons that are worth having written down.
#
# *The memory curve does not exist.* `max_rss_kb` is `ru_maxrss`: a
# per-process peak over that process's whole lifetime, not a sample at a
# moment. A curve drawn from it would be summing peaks that never
# coexisted, which is precisely what `compute_peak_memory` refuses to do
# and says so at length ("two processes that each peaked at 500 MB at
# different moments never held 1 GB between them"). A counter must come
# from what the capture measured; this one was not measured, so it is
# not drawn.
#
# *"Cores busy" and "open process count" are the same series.* Both are
# "how many traced processes were running at time t", and `bga` already
# has one answer to that: `compute_max_concurrency`, over **matched**
# records only. Open records are excluded there deliberately - a
# `sh -c` wrapper that `_exit()`s never runs its destructor, so its end
# is unknown and its contribution at time t is unknowable. Excluding it
# from a peak and including it in a curve would be two answers to one
# question.
#
# So: one series, whose peak **equals** the published `max_concurrency`
# - the acceptance test's "one pass, one truth". Not a property of the
# fold: it holds because `render` folds this series from the records
# `UX-406` joined with `merge_record_streams`, and unjoined the same
# capture read 24 against a published 13. The guard is
# `test_one_process_is_one_slice.py`'s
# `test_the_counter_peak_is_the_reports_max_concurrency`.
CONCURRENCY_COUNTER = "traced processes running"
CONCURRENCY_UNIT = "processes"

# The stride, as a decision with a number behind it. A sample per
# endpoint is two packets per process - 400,000 on a 200,000-process
# trace, which is packet spam by any reading. Bucketing the build into a
# fixed number of windows makes the cost independent of the build's
# size, and emitting each window's **maximum** as well as its closing
# value keeps the peak exact (so the equality above survives the
# stride) while still drawing the shape rather than an envelope.
COUNTER_WINDOWS = 1000

#: `UX-437`: the host's own series, and where it goes.
#:
#: `bga snapshot` has sampled the host every two seconds since `UX-378`
#: and written `host-samples.jsonl` beside the run. Eight rounds later
#: nothing read it: `read_host_samples()` was called by its own test and
#: by nothing else, and the series reached no payload, no terminal line
#: and no trace.
#:
#: **The trace, as counter tracks**, of the three destinations the item
#: weighed. A sample every two seconds is a time series, and the trace
#: is the only surface in this tool with the build's own time axis to
#: draw it against - the page has sections, not seconds. `UX-310`
#: already built the counter machinery for exactly this shape. Naming a
#: host as starved stays a finding and stays out, which is the split
#: `UX-378` made and this keeps.
#:
#: Bytes, not kB, because §1a's rule is that a value says what it is and
#: `duration_us`-style suffixes do not survive a Perfetto axis: the
#: sampler writes `*_kb` and this multiplies once, here, so the counter
#: a reader sees is in the unit its label claims.
#: `UX-675`: and the three CPU tracks, in milli- units. A counter value
#: is an `int64` on the wire (`counter_value`, field 30) and two of the
#: three are fractional, so the sampler writes the exact ratio and this
#: multiplies once - the same move `KB` makes above, for the same
#: reason. `host cores` is drawn beside `host cores busy` on one axis
#: because "were the cores the binding resource" is a comparison, and
#: `questions.js` used to leave it to the reader to make.
HOST_SAMPLES_NAME = "host-samples.jsonl"
KB = 1024
MILLI = 1000
HOST_COUNTERS = (
    ("mem_available_kb", "host memory available", "bytes", KB),
    ("swap_free_kb", "host swap free", "bytes", KB),
    ("pgmajfault", "host major faults", "faults", 1),
    ("pswpin", "host pages swapped in", "pages", 1),
    ("pswpout", "host pages swapped out", "pages", 1),
    ("cpu_busy_cores", "host cores busy", "millicores", MILLI),
    ("cores", "host cores", "millicores", MILLI),
    ("cpu_stolen_cores", "host cores stolen", "millicores", MILLI),
    ("cpu_iowait_cores", "host cores idle on a disk", "millicores", MILLI),
    ("disk_busy_share", "host busiest disk", "permille", MILLI),
    ("disk_read_bytes", "host disk read", "bytes", 1),
    ("disk_write_bytes", "host disk written", "bytes", 1),
    ("load1", "host load average", "milliprocesses", MILLI),
)


def host_series(snapshot: str) -> list[tuple]:
    """`(wall-clock microseconds, {key: value})` per sample.

    Each row is stamped on `CLOCK_MONOTONIC`, which means nothing beside
    a slice; the header carries the **pair** the sampler read at the
    same instant - `monotonic_at_start` and `wall_at_start` - so the
    walk from one clock to the other is a subtraction and an addition
    and needs no anchor element. That matters: `offset_us` exists to put
    *Plane 2* on Plane 1's clock and is 0 on a capture with no Plane 2,
    while the host was sampled on every capture. Placing the series with
    it would have drawn the host at the epoch on exactly the traces that
    have nothing else to read.

    A capture whose header is missing either half - an interrupted one,
    or a host with no `/proc/meminfo` - yields nothing rather than a
    series on an arbitrary epoch.
    """
    # Relative, like every other import in this module: installed, this
    # file is `bga._tools.bga_timeline` and there is no top-level
    # `tools` package at all. An absolute `tools.` import here passed
    # every local test - the tree has one - and the packaging job's
    # command sweep caught it on the first push (`ModuleNotFoundError:
    # No module named 'tools'`, from `bga timeline`).
    from .bst_native_build_tracer import read_host_samples

    read = read_host_samples(os.path.join(snapshot, HOST_SAMPLES_NAME))
    header = read.get("header") or {}
    start = header.get("monotonic_at_start")
    wall = header.get("wall_at_start")
    if start is None or wall is None:
        return []
    out = []
    for sample in read.get("samples") or []:
        at = sample.get("t")
        if at is None:
            continue
        out.append(((float(wall) + float(at) - float(start)) * 1e6, sample))
    return out


def jobserver_pool_series(snapshot: Optional[str]) -> list[tuple]:
    """UX-847: `(wall-clock microseconds, pool)` from `plane2.json`'s
    `jobserver_pool_series` (UX-1524: the first tick, each change, the last
    tick); a report older than it carries the raw `jobserver_ledger`, reduced
    here the same way - `PoolController.tick` rows only (an `action` row),
    never a wrapper's `event` row (UX-846). `t_us` is already wall-clock
    microseconds since the epoch, so this needs no monotonic-to-wall walk.

    `[]` when the snapshot has no `plane2.json`, or the mode did not
    run - a counter track with nothing to plot is simply not drawn.
    """
    if not snapshot:
        return []
    try:
        with open(os.path.join(snapshot, PLANE2_NAME), encoding="utf-8") as handle:
            report = json.load(handle)
    except (OSError, ValueError):
        return []
    from bga.plane2 import jobserver_reductions

    if not isinstance(report, dict):
        return []
    return [(t_us, pool) for t_us, pool in jobserver_reductions(report)["jobserver_pool_series"]]


def jobserver_element_series(snapshot: Optional[str]) -> dict:
    """`UX-892`: `{element: [(wall-clock microseconds, tokens), ...]}`
    from `plane2.json`'s `jobserver_tokens_by_element`.

    The global pool track above is one number for the whole pool; this
    is one per element, on the same epoch-microsecond clock, so "wide
    for two seconds of a ninety-second element" and "wide throughout"
    stop drawing identically. `{}` when the mode did not run.
    """
    if not snapshot:
        return {}
    try:
        with open(os.path.join(snapshot, PLANE2_NAME), encoding="utf-8") as handle:
            report = json.load(handle)
    except (OSError, ValueError):
        return {}
    series = {}
    for element, record in (report.get("jobserver_tokens_by_element") or {}).items():
        points = (record or {}).get("tokens_held_series")
        if points:
            series[element] = [(row[0], row[1]) for row in points if isinstance(row, (list, tuple)) and len(row) == 2]
    return series


def concurrency_series(records, windows: int = COUNTER_WINDOWS):
    """`(timestamp_s, running processes)` over the build, strided.

    The sweep is `compute_max_concurrency`'s: +1 at a matched record's
    start, -1 at its end, open records excluded. Ties go to the end
    first, so a process that starts exactly as another finishes never
    reads as two running at once - the same rule, because a series that
    disagreed with the scalar about a tie would be a second answer.
    """
    points = []
    for record in records:
        if record.get("open") or record.get("end_ts") is None:
            continue
        points.append((record["start_ts"], 1))
        points.append((record["end_ts"], -1))
    if not points:
        return []
    # `-1` before `+1` at the same timestamp: an end is taken first.
    points.sort(key=lambda point: (point[0], point[1]))

    span = points[-1][0] - points[0][0]
    # `windows=0` is "no stride at all" - every endpoint, which is what
    # a hand-worked case wants to compare against. It is not the
    # shipping setting for the reason in `COUNTER_WINDOWS`.
    if not windows:
        series = []
        running = 0
        for timestamp, delta in points:
            running += delta
            series.append((timestamp, running))
        return _monotonic(series)
    width = (span / windows) if span > 0 else 0.0

    series = []
    running = 0
    window_end = points[0][0] + width if width else None
    best = (points[0][0], 0)
    for timestamp, delta in points:
        if window_end is not None and timestamp > window_end:
            series.append(best)
            series.append((window_end, running))
            while window_end < timestamp:
                window_end += width
            best = (timestamp, 0)
        running += delta
        if running > best[1]:
            best = (timestamp, running)
    series.append(best)
    series.append((points[-1][0], running))
    return _monotonic(series)


def _monotonic(series):
    """The same series without repeated points.

    Perfetto draws a step function and a duplicate is a step of zero
    height, so consecutive identical samples are dropped.

    **Not** a re-ordering. The construction above is ordered by
    construction - every point folded into a window's maximum is at or
    before that window's end, and each window's end precedes the next
    window's points - and a filter that silently dropped a backwards
    sample would *hide* a construction bug rather than fix one. A
    mutation confirmed the branch was dead: removing it changed nothing,
    because nothing ever reached it. The ordering is asserted in
    `test_the_counter_the_constant_was_waiting_for.py` instead, where a
    break in it fails loudly.
    """
    out = []
    for timestamp, value in series:
        if out and out[-1] == (timestamp, value):
            continue
        out.append((timestamp, value))
    return out


# --------------------------------------------------------------------------
# `UX-311`: whose build this was.
#
# A trace file leaves the machine that made it - attached, shared,
# opened weeks later beside five others - and until this it carried no
# identity at all. The report refuses to present an interrupted run's
# numbers as measurements; the trace, opened directly in Perfetto,
# looked like any other build.
#
# The surface is one track and one instant on it, because that is
# portable vocabulary: `trace_processor` selects it like any other
# slice, and the UI shows it without knowing anything about `bga`.
IDENTITY_TRACK = "bga: run"
IDENTITY_TRACK_PID = 0

IDENTITY_ANNOTATIONS = (
    ("run", "the snapshot directory's own stamp - which run this is"),
    ("project", "the project identity the run was captured under"),
    ("targets", "the elements `bst build` was asked for"),
    ("manifest_hash", "the run identity hash two runs are compared by"),
    ("project_git_commit", "the commit the project was at, where it is a git checkout"),
    ("bga_version", "the version of `bga` that wrote this trace"),
    ("bst_version", "the BuildStream the capture ran against"),
    ("host_cpu_model", "the CPU the build ran on, from the host manifest"),
    ("host_cpu_count", "how many cores that host had"),
    ("host_memory_bytes", "how much memory it had"),
    ("kernel_release", "the kernel the sandboxes ran under"),
    ("distro_id", "the distribution the capture was taken on"),
    ("builders", "BuildStream's element-dispatch concurrency for this run"),
    # `UX-380`: the second factor of `UX-116`'s question. `builders` was
    # here and this was not, so a reader could see one of the two
    # numbers whose product is the trace's own process count. Named for
    # the run-context field it is copied from and not `max_jobs`,
    # because run-context/v9's `max_jobs` means `builders` - the two
    # would sit side by side here saying the same thing under different
    # names.
    (
        "native_max_jobs",
        "the per-element concurrency the native build "
        "systems ran with - `bst --max-jobs`, or what the "
        "graph resolved `%{max-jobs}` to. Absent where the "
        "capture could establish neither",
    ),
    (
        "native_max_jobs_source",
        "which of the three the number came from - "
        "`operator_declared`, "
        "`parsed_from_invocation` or "
        "`resolved_from_graph`",
    ),
    (
        "incomplete_reason",
        "why this run is not a measurement - `failed`, "
        "`interrupted` or `suspended`. Absent on a run "
        "that finished, which is the only thing its "
        "absence means",
    ),
    ("anchor_element", "the element the two planes were aligned on"),
    ("plane_offset_us", "the single offset that alignment applied, in microseconds"),
    ("lane_order", "the rule the element lanes are ordered by"),
)

# The scope each key rides on, keyed by scope name - which is also the
# category the emitter tags those slices with, so "which plane carries
# this key" and "which slices a query selects" are the same vocabulary.
#
# `UX-321`: this used to be three lists concatenated, and the union was
# the only thing anyone could ask. That is exactly the question that
# cannot catch a question keyed outside its plane: `element` is in the
# union whether Plane 2 carries it or not, and for two rounds it did
# not.
ANNOTATION_SCOPES = {
    CATEGORY_PLANE1: PLANE1_ANNOTATIONS,
    CATEGORY_PLANE2: PLANE2_ANNOTATIONS,
    CATEGORY_RUN: IDENTITY_ANNOTATIONS,
}


def scopes_of(key: str) -> tuple:
    """Which scopes carry `key`, in the order the scopes are declared."""
    return tuple(scope for scope, keys in ANNOTATION_SCOPES.items() if any(name == key for name, _ in keys))


def _one_contract():
    """The union, in declaration order, each key once.

    `element` rides two scopes with one description (`UX-321`), so the
    union has to dedupe or the dictionary would document it twice and
    the emitted-equals-documented guard would compare a list against a
    set.
    """
    seen, out = set(), []
    for keys in ANNOTATION_SCOPES.values():
        for key, description in keys:
            if key in seen:
                continue
            seen.add(key)
            out.append((key, description))
    return tuple(out)


# The whole trace dictionary's slice half, in one name. Three scopes,
# one contract: a query does not care which plane a key came from, and
# the guard that holds emitted-equals-documented has to see all of them
# or it is only checking the ones it remembers. Which *scope* a key
# rides is `scopes_of`, and that is the question `UX-321` needed.
ANNOTATION_CONTRACT = _one_contract()

# `UX-311`'s deviation, named where the value is produced rather than
# only in the task file. The item asks for the *critical path* first,
# and the timeline has no critical path: it reads two logs and a graph,
# not an analysis, and computing one here would be a second copy of the
# analyzer's own rule. The heaviest traced element first is what this
# command can compute from what it reads, and the trace says which rule
# it used rather than leaving a reader to assume the other one.
LANE_ORDER_RULE = "longest-traced-first"


def run_identity(snapshot: str) -> dict:
    """What `run-context.json` says about the run, flattened.

    Everything here is already on disk; none of it is new capture. A
    snapshot without a readable context yields `{}` and the trace gets
    a bare identity track, which still says *which* run it is - the
    directory stamp is the one fact that needs no file.
    """
    path = os.path.join(snapshot, RUN_SUBDIR, "run-context.json")
    try:
        with open(path, encoding="utf-8") as handle:
            context = json.load(handle)
    except (OSError, ValueError):
        return {}
    identity = context.get("run_identity") or {}
    manifest = context.get("host_manifest") or {}
    toolchain = manifest.get("toolchain") or {}
    scheduler = identity.get("scheduler") or {}
    targets = identity.get("targets") or []
    return {
        "project": identity.get("project_identity"),
        "targets": ", ".join(targets) or None,
        "manifest_hash": identity.get("manifest_hash"),
        "project_git_commit": identity.get("project_git_commit"),
        "bst_version": toolchain.get("bst"),
        "host_cpu_model": manifest.get("cpu_model"),
        "host_cpu_count": manifest.get("cpu_count"),
        # UX-341: the manifest is `host/v2`, in bytes. An older
        # capture is normalised on the way in.
        "host_memory_bytes": hostinfo.normalised(manifest or {}).get("memory_bytes"),
        "kernel_release": manifest.get("kernel_release"),
        "distro_id": manifest.get("distro_id"),
        "builders": scheduler.get("builders"),
        # `UX-380`/`UX-377`: read from the run context's own resolved
        # field rather than re-resolved here. A second implementation of
        # the three-tier rule is how the trace and the report come to
        # disagree about the number the whole capacity chain is keyed on.
        "native_max_jobs": context.get("native_max_jobs"),
        "native_max_jobs_source": context.get("native_max_jobs_source"),
        "incomplete_reason": _incomplete_reason(context.get("build_outcome")),
    }


def _incomplete_reason(build_outcome):
    """Why this run is not a measurement, by `bga`'s own one rule.

    `UX-156`/`UX-157`/`UX-185` are answered by a single accessor
    precisely so a consumer cannot handle one and forget the others -
    which is what happened between the first two. Re-deriving it here
    would be the fourth place to forget the third; the model is
    constructed instead, which costs one import and is the same answer
    by construction.
    """
    if not build_outcome:
        return None
    from bga.ingest.models import RunContext

    return RunContext(build_outcome=build_outcome).incomplete_reason


def identity_annotations(snapshot: str, anchor, offset_us):
    """`IDENTITY_ANNOTATIONS`, filled - absent keys for absent facts."""
    from bga import __version__

    values = dict(run_identity(snapshot))
    values.update(
        {
            "run": os.path.basename(os.path.normpath(snapshot)) or None,
            "bga_version": __version__,
            "anchor_element": anchor,
            "plane_offset_us": None if offset_us is None else int(round(offset_us)),
            "lane_order": LANE_ORDER_RULE,
        }
    )
    return [(key, values.get(key)) for key, _ in IDENTITY_ANNOTATIONS if values.get(key) is not None]


def identity_track_name(reason) -> str:
    """The track's own name, which says `interrupted` where it applies.

    An annotation is something a reader has to open a slice to see. The
    honesty `UX-156` enforces in the report belongs where the first
    scroll lands, so the incompleteness is in the **name** and the
    reason is in the annotation beside it.
    """
    return IDENTITY_TRACK if not reason else f"{IDENTITY_TRACK} ({reason})"


# --------------------------------------------------------------------------
# `UX-309`: the arrows.
#
# A flow is one id on two slices, and Perfetto infers the direction from
# their timestamps - "the earliest event with the same flow ID becomes
# the source". So the emitter is told "this slice is in flow F" and
# "this one ends it", never "from A to B", and an edge whose two slices
# are in the wrong time order would be drawn **backwards**. That is the
# one way this can state something false, so it is checked rather than
# assumed: an edge whose source does not begin before its sink is
# dropped and counted, and the count is in the render result.
#
# Two relations qualify, and only two. `graph.json`'s dependency edges
# are a Plane 1 fact the trace never said; `ppid` inside one sandbox is
# a Plane 2 fact the record already carries. There is no captured
# relation between one element's process and another's, and a flow that
# invented one would be a lie the UI draws in bold.
FLOW_DEPENDENCY = "dependency"
FLOW_EXEC = "parent"

#: `UX-431`: why a graph edge produced no arrow. One key per reason,
#: and the render result carries the whole mapping rather than a single
#: total, so a reader who finds no arrows can tell "your build was
#: cached" from "the trace could not order these".
#:
#: The sentence each one prints is here rather than in `describe`,
#: because the reason and its wording are one fact.
LOSS_NO_TASK = "no_task"
LOSS_OUT_OF_ORDER = "out_of_order"
FLOW_LOSS_REASONS = {
    LOSS_NO_TASK: "one end built nothing in this run (cached, or built earlier), so there is no slice to draw from",
    LOSS_OUT_OF_ORDER: "the two slices do not begin in the dependency's order, so an arrow would point the wrong way",
}


def dependency_edges(snapshot: str):
    """`(predecessor, successor)` for every build-order edge in the run.

    From `run/graph.json`, which the capture already wrote. A snapshot
    without one yields nothing rather than raising: the timeline's job
    is to draw what it has.
    """
    path = os.path.join(snapshot, RUN_SUBDIR, "graph.json")
    try:
        with open(path, encoding="utf-8") as handle:
            graph = json.load(handle)
    except (OSError, ValueError):
        return []
    edges = []
    for edge in graph.get("dependencies") or ():
        predecessor, successor = edge.get("predecessor"), edge.get("successor")
        if predecessor and successor and predecessor != successor:
            edges.append((predecessor, successor))
    return edges


def _builds(spans):
    """The build slices, or every slice of an element that has none: a dependency orders builds, not fetches."""
    return [pair for pair in spans or () if (pair[0].get("args") or {}).get("action") == "build"] or spans


def _last_to_end(spans):
    """The begin event of the build slice that ended last, or `None`."""
    return max(_builds(spans), key=lambda pair: pair[1])[0] if spans else None


def _first_to_begin(spans):
    """The begin event of the build slice that started first, or `None`."""
    return min(_builds(spans), key=lambda pair: pair[0]["ts"])[0] if spans else None


def flow_accounting(snapshot: str):
    """`UX-431`'s accounting, without rendering the trace. `None` if it
    cannot be computed.

    `UX-443`: the served page could not have this. `UX-296` moved the
    render off the startup path - building it there put a 30 GB
    projected read between the user and the socket on a field capture -
    and `flow_losses` was a fact only the render knew, so `run.json`
    was written without it and the section drew nothing.

    It does not need the render. The accounting is a function of the
    **build log and the dependency graph**, both of which are small and
    both of which are parsed elsewhere already. What is expensive is
    Plane 2, and this never opens it. Measured by wrapping `open` while
    each path ran over a capture with a real raw log:

        plane-1 only opens:  build.log, run/graph.json
        full render opens:   analyze.json, build.log, host-samples.jsonl,
                             plane2.log.gz, run/graph.json,
                             run/run-context.json

    That is the property, not the timing: `plane2.log.gz` is the file
    `UX-296`'s measurement was about, and it is absent from the first
    list. The timing agrees anyway - 0.005s against 0.090s on that
    capture - but a time on a 56 KB log would not have settled it.

    The numbers are the same ones the render publishes; the guard holds
    the two equal rather than trusting that.
    """
    wrapped = os.path.join(snapshot, WRAPPED_LOG_NAME)
    if not os.path.exists(wrapped):
        return None
    scratch = scratch_dirs.make("bga-flows-")
    try:
        from .bst_log_to_chrome_trace import main as plane1_main

        plane1 = os.path.join(scratch, "plane1.json")
        if plane1_main([wrapped, plane1], quiet=True):
            return None
        with open(plane1, encoding="utf-8") as handle:
            events = json.load(handle)
        edges = dependency_edges(snapshot)
        _flows, losses, next_flow = _plane1_flows(events, edges, 1)
        return {"edges": len(edges), "drawn": next_flow - 1, **losses}
    except (OSError, ValueError):
        return None
    finally:
        scratch_dirs.remove(scratch)


def _plane1_flows(plane1_events, edges, first_flow_id):
    """Which begin-event carries which flow id, for the graph's edges.

    Returns `(by_event_id, losses, next_flow_id)`, where `losses` names
    **every** reason an edge produced no arrow and how many it took -
    `UX-431`. Until round 70 one of the two reasons was counted and the
    other was not, and the uncounted one is the ordinary case: on a
    mostly-cached build of `examples/06` all 34 edges took it, and the
    render result said nothing had been dropped. A zero meaning "nothing
    was lost" and a zero meaning "this counter does not watch that door"
    are indistinguishable, and the second converts an absence the reader
    might have questioned into an assurance. The invariant a guard can
    hold is the whole point of naming them: **emitted plus every reason
    equals the edge count.**

    An element's **last-ending** build slice is the source of its
    outgoing edges and its **first-beginning** one the sink of its
    incoming ones; an element with no build gives any slice (`UX-2847`:
    a cold build's fetch begins before the dependency does).
    """
    # B paired to E per track, as `_plane1_outcomes` does - keeping the
    # begin *object*, because that is what carries the flow ids.
    spans = {}
    open_by_tid = {}
    for event in plane1_events:
        phase = event.get("ph")
        if phase == "B":
            open_by_tid.setdefault(event.get("tid", 0), []).append(event)
        elif phase == "E":
            pending = open_by_tid.get(event.get("tid", 0))
            if not pending:
                continue
            began = pending.pop()
            element = (began.get("args") or {}).get("element")
            if not element:
                continue
            spans.setdefault(element, []).append((began, event["ts"]))

    flows = {}
    flow_id = first_flow_id
    losses = dict.fromkeys(FLOW_LOSS_REASONS, 0)
    for predecessor, successor in edges:
        source = _last_to_end(spans.get(predecessor))
        sink = _first_to_begin(spans.get(successor))
        if source is None or sink is None:
            # One end of the edge produced no task in this run - a
            # cached element, or one built earlier. Nothing to connect,
            # and an arrow to nowhere is not an improvement. Counted
            # since `UX-431`: this is the *usual* case on the build
            # people actually profile, and the reader who finds no
            # arrows is owed the reason.
            losses[LOSS_NO_TASK] += 1
            continue
        if source["ts"] >= sink["ts"]:
            # The flow ids ride the **begin** events, so the begins are
            # what Perfetto compares. Equal or reversed, it would draw
            # the arrow backwards - the reverse of the dependency - or
            # pick one at random. On `examples/06` this is two edges:
            # `toolchain.bst` is instantaneous and both its dependents
            # begin in the microsecond it does.
            losses[LOSS_OUT_OF_ORDER] += 1
            continue
        flows.setdefault(id(source), ([], []))[0].append(flow_id)
        flows.setdefault(id(sink), ([], []))[1].append(flow_id)
        flow_id += 1
    return flows, losses, flow_id


def _plane2_flows(records, first_flow_id):
    """`id(record)` -> flow ids, for the exec chain inside one sandbox.

    A record's `ppid` names its parent, and pids are namespaced per
    sandbox - so the parent is looked up inside the same
    `(invocation, element)` and never across two, because no captured
    relation exists between one element's process and another's.

    A pid is reused inside a sandbox, so the parent is the holder of
    that pid whose own span contains the child's start; two candidates
    that both do would be a pid alive twice at once, which
    `--unshare-pid` does not do.
    """
    by_pid = {}
    for record in records:
        key = (record.get("invocation"), record.get("element"), record["pid"])
        by_pid.setdefault(key, []).append(record)

    flows = {}
    flow_id = first_flow_id
    for record in records:
        parent_key = (record.get("invocation"), record.get("element"), record.get("ppid"))
        if record.get("ppid") is None or parent_key[2] == record["pid"]:
            continue
        parent = None
        for candidate in by_pid.get(parent_key) or ():
            if candidate["start_ts"] > record["start_ts"]:
                continue
            end = candidate.get("end_ts")
            if end is not None and end < record["start_ts"]:
                continue
            parent = candidate
        if parent is None:
            continue
        flows.setdefault(id(parent), ([], []))[0].append(flow_id)
        flows.setdefault(id(record), ([], []))[1].append(flow_id)
        flow_id += 1
    return flows, flow_id


def _plane1_annotations(
    event: dict, kinds: dict, outcome, structure: Optional[dict] = None, resources: Optional[dict] = None
) -> list:
    args = event.get("args") or {}
    element = args.get("element")
    # `UX-380`: where this element sits, not only what it is. Absent
    # rather than defaulted where the snapshot has no analysis - a
    # `depth` of 0 written for an unknown element would put every
    # unanalysed task at the graph's root.
    place = ((structure or {}).get(element) or {}) if element else {}
    values = {
        "element": element,
        "element_kind": kinds.get(element, "unknown") if element else None,
        "task_type": args.get("action"),
        "outcome": outcome,
        "depth": place.get("depth"),
        "on_critical_path": place.get("on_critical_path"),
        "downstream_count": place.get("downstream_count"),
        # `UX-469`: keyed by the task, not the element - one element's
        # fetch and its build hold different slots.
        "resource": (resources or {}).get((element, str(args.get("action") or "").upper())),
    }
    return [(key, values[key]) for key, _ in PLANE1_ANNOTATIONS if values[key] is not None]


def _no_wrapped_log(snapshot: str) -> str:
    """Why there is no `build.log`, told apart rather than assumed.

    `UX-330`. The message used to say one thing - *"`bga timeline`
    renders a snapshot directory, not a run directory - try its
    parent"* - and it is right for exactly one of the three ways to get
    here. Pointed at a snapshot that simply kept no wrapped log (a
    `gen-synthetic` store, an import, a capture run without the
    wrapper), it sent the reader up a directory to a place with no
    snapshot in it at all, and the real cause was never named.

    So the three cases are distinguished by what is actually on disk,
    and each names its own remedy.
    """
    if os.path.isdir(os.path.join(snapshot, "run")):
        # A snapshot, and the log is the thing that is missing.
        return (
            f"{snapshot}: no {WRAPPED_LOG_NAME}. This is a snapshot "
            f"directory - it has a `run/` - but `bga timeline` needs the "
            f"wrapped BuildStream log the build wrote, and this capture "
            f"kept none. A snapshot taken by `bga snapshot -- bst build "
            f"...` has one; a run directory imported or generated on its "
            f"own does not, and there is no timeline to draw from it."
        )
    if os.path.exists(os.path.join(snapshot, "graph.json")):
        # A run directory. The old message's case, and still its advice.
        parent = os.path.dirname(os.path.abspath(snapshot)) or "."
        # UX-4162: named as the fix only where it is one.
        around = (
            f"try {parent}"
            if os.path.exists(os.path.join(parent, WRAPPED_LOG_NAME))
            else f"but {parent} holds no {WRAPPED_LOG_NAME} either, so there is no timeline to draw from it"
        )
        return (
            f"{snapshot}: no {WRAPPED_LOG_NAME} here. This looks like a "
            f"*run* directory (it has a `graph.json`); `bga timeline` "
            f"renders the snapshot directory around it - {around}."
        )
    return (
        f"{snapshot}: no {WRAPPED_LOG_NAME} here, and no `run/` or "
        f"`graph.json` either - this is neither a snapshot directory nor "
        f"a run directory. `bga timeline` renders the directory `bga "
        f"snapshot` created."
    )


def _raw_log(snapshot: str) -> Optional[str]:
    """The snapshot's raw Plane 2 log, compressed or not."""
    for name in (RAW_LOG_NAME, RAW_LOG_NAME[:-3]):
        candidate = os.path.join(snapshot, name)
        if os.path.exists(candidate):
            return candidate
    return None


def _open_raw(path: str):
    return (
        gzip.open(path, "rt", encoding="utf-8", errors="ignore")
        if path.endswith(".gz")
        else open(path, encoding="utf-8", errors="ignore")
    )


def pick_anchor(raw_log: str) -> Optional[str]:
    """The element whose Plane 2 span is longest, or None.

    The alignment is a single offset, so any element in both planes
    works; the longest one is chosen because a fixed error in the offset
    is the smallest *share* of its span, and because it is the element a
    reader opening the timeline is most likely looking for.
    """
    from .bst_native_build_tracer import stream_records, stream_trace_events

    spans = {}
    with _open_raw(raw_log) as handle:
        # `UX-297`: a max per element, which is a fold - so the records
        # stream past rather than piling up, and the events behind them
        # never exist as a list at all.
        for record in stream_records(stream_trace_events(handle)):
            element = record.get("element")
            if not element or element == "unknown":
                continue
            start, end = record.get("start_ts"), record.get("end_ts")
            if start is None or end is None:
                continue
            spans[element] = max(spans.get(element, 0), end - start)
    return max(spans, key=spans.get) if spans else None


def sandbox_names(snapshot: Optional[str]) -> dict:
    """UX-4461: `{invocation: element}`, the report's own answer; `{}` where a report has none.

    The raw log's tag is the sandbox's build root, which names no element where a project shares one."""
    try:
        with open(os.path.join(snapshot or "", PLANE2_NAME), encoding="utf-8") as handle:
            report = json.load(handle)
    except (OSError, ValueError):
        return {}
    correlation = report.get("invocation_correlation") if isinstance(report, dict) else None
    named = correlation.get("resolved") if isinstance(correlation, dict) else None
    return named if isinstance(named, dict) else {}


def element_spans(raw_log: str, names: Optional[dict] = None) -> dict:
    """One streaming pass over the raw log: per element, the longest
    single process and the earliest start.

    `UX-298`. Both numbers the merge needs come out of the same walk -
    the anchor is the element with the longest traced process
    (`pick_anchor`'s rule, unchanged), and the offset needs that
    element's earliest monotonic start. Doing it once means the log is
    read twice rather than three times, and nothing is held but one
    entry per element.
    """
    from .bst_native_build_tracer import FirstStarts, named_events, stream_records, stream_trace_events

    spans, firsts = {}, FirstStarts()
    with _open_raw(raw_log) as handle:
        events = named_events(stream_trace_events(handle), names)
        for _record in _folding_spans(stream_records(firsts.watch(events)), spans):
            pass
    return _by_the_kernel(spans, firsts)


def _by_the_kernel(spans: dict, firsts) -> dict:
    """UX-3770: a START line written late dates no element."""
    for element, entry in spans.items():
        entry["earliest"] = firsts.of(element, entry["earliest"])
    return spans


def _folding_spans(records, spans: dict):
    """`records`, unchanged, folding `element_spans`' entry into `spans`."""
    for record in records:
        element = record.get("element")
        start, end = record.get("start_ts"), record.get("end_ts")
        if element and element != "unknown" and start is not None and end is not None:
            entry = spans.get(element)
            if entry is None:
                spans[element] = {"longest": end - start, "earliest": start}
            else:
                entry["longest"] = max(entry["longest"], end - start)
                entry["earliest"] = min(entry["earliest"], start)
        yield record


def _plane2_pass(raw_log: str, names: Optional[dict] = None):
    """`(element_spans, records)` from **one** read of the raw log.

    `records` are merged (`UX-107`) and ordered by start - see
    `_write_trackevent` for why the sort stays. `UX-1081`'s review: the
    spans and the records were two reads of the same log per render.
    """
    from .bst_native_build_tracer import (
        FirstStarts,
        merge_record_streams,
        named_events,
        stream_records,
        stream_trace_events,
    )

    spans, firsts = {}, FirstStarts()
    with _open_raw(raw_log) as handle:
        ordered = sorted(
            _folding_spans(stream_records(firsts.watch(named_events(stream_trace_events(handle), names))), spans),
            key=lambda record: record["start_ts"],
        )
    return _by_the_kernel(spans, firsts), merge_record_streams(ordered)


#: `UX-1081`'s review: inside `shared_inputs()`, what `render` derives
#: from a snapshot that no `planes` step changes, by key.
_SHARED: Optional[dict] = None


@contextlib.contextmanager
def shared_inputs():
    """`render` prepares each snapshot's step-independent inputs once.

    `bga view --export` counts a step's tracks and then renders it; both
    read the same Plane 1 conversion and Plane 2 record list. Nothing is
    kept after the block.
    """
    global _SHARED
    if _SHARED is not None:
        yield
        return
    _SHARED = {}
    try:
        yield
    finally:
        _SHARED = None


def _shared(key, compute):
    """`compute()`, once per key inside `shared_inputs()`."""
    if _SHARED is None:
        return compute()
    if key not in _SHARED:
        _SHARED[key] = compute()
    return _SHARED[key]


def plane1_elements(plane1_events) -> set:
    """The elements Plane 1 recorded a builder task for.

    `UX-298`: the anchor has to be in **both** planes, and picking it
    from Plane 2 alone can name one Plane 1 never built - a capture
    whose heaviest traced element was, say, a subproject built in an
    earlier run. The merge then refuses with `no Plane 1 'bst-builder' B
    event found`, which is a correct refusal to a question that should
    not have been asked. Found by this item's own streaming fixture, on
    a shape the two-element fixtures could not produce.
    """
    return {
        (event.get("args") or {}).get("element")
        for event in plane1_events
        if event.get("ph") == "B" and event.get("cat") == "bst-builder"
    } - {None}


#: UX-4461: why a snapshot with a raw log is drawn without it.
NOTHING_SHARED = (
    "the Plane 2 capture attributes no process to an element this build "
    "ran, so there is nothing to align the two planes on"
)


def choose_anchor(spans, plane1_events) -> Optional[str]:
    """The longest-traced element that **both** planes know.

    Longest, for `pick_anchor`'s reason: a fixed error in the offset is
    the smallest share of the longest span. Shared, because an anchor
    only one plane has is not an anchor: None where the planes name
    nothing in common, and Plane 1 is drawn alone (UX-4461).
    """
    shared = spans.keys() & plane1_elements(plane1_events)
    return max(sorted(shared), key=lambda name: spans[name]["longest"]) if shared else None


def _plane1_start_us(plane1_events) -> float:
    """The earliest Plane 1 stamp, or 0.

    Where the identity instant goes (`UX-311`): at the beginning of the
    trace rather than at zero, so it sits with the run it describes on
    whatever window the UI opens on rather than off the left edge.
    """
    stamps = [event["ts"] for event in plane1_events if event.get("ph") in ("B", "E") and event.get("ts") is not None]
    return min(stamps) if stamps else 0.0


def _plane1_offset_us(plane1_events, spans, anchor_element) -> float:
    """Plane 2's monotonic clock, placed on Plane 1's wall clock.

    The same single anchor point `native_trace_to_chrome_trace` uses -
    the anchor element's Plane 1 **build** task against its earliest
    Plane 2 process - reached through that module so the two formats
    cannot drift apart on the one number that decides whether the
    planes line up.
    """
    from .native_trace_to_chrome_trace import compute_clock_offset_us

    earliest = spans[anchor_element]["earliest"]
    return compute_clock_offset_us(plane1_events, [{"element": anchor_element, "start_ts": earliest}], anchor_element)


def _write_trackevent(
    plane1_events,
    raw_log,
    spans,
    anchor_element,
    output,
    kinds=None,
    edges=(),
    snapshot=None,
    structure=None,
    only_element=None,
    resources=None,
    tracks_only=False,
    records=None,
):
    """The trace, packet by packet - nothing accumulates but the rows.

    Plane 1 is a handful of tasks and goes in first from the list the
    converter already built. Plane 2 is read as a stream of *events*
    (`UX-297`) and drawn from the record list those events fold to: one
    packet is written per slice and none are buffered, but the records
    are ordered by start before drawing, for the reason the loop below
    states. What grows with the build is one entry per `(element, pid)`
    lane - the same cardinality the Chrome converter's `tid` had, named
    here rather than left to be discovered - and one record per
    process, which is what a per-process timeline is.

    `UX-1081`: `tracks_only` still opens every track this would (so
    `trace.tracks` comes out exactly the same), but skips every slice,
    instant and counter point - the record population, not the track
    population, is what those cost. `export`'s degradation ladder reads
    a step's track count this way before committing to the render that
    writes it. `records` is `_plane2_pass`'s, when the caller has it.
    """
    from .native_trace.trackevent import TrackEventWriter

    offset_us = _plane1_offset_us(plane1_events, spans, anchor_element) if anchor_element else 0.0
    kinds = kinds or {}
    resources = resources or {}
    outcomes = _plane1_outcomes(plane1_events)
    # `UX-309`: flow ids are global within a trace, so one counter runs
    # through both planes. Plane 1's are assigned first because Plane 1
    # is written first; Plane 2's continue from wherever that ended.
    plane1_flows, losses, next_flow = _plane1_flows(plane1_events, edges, 1)
    flow_count = next_flow - 1
    # `UX-431`: the accounting, not a total. Every edge in `graph.json`
    # is either an arrow or a named reason there is none, and these four
    # numbers are what lets a reader - or a guard - check that.
    accounting = {"edges": len(edges), "drawn": flow_count, **losses}

    with TrackEventWriter(output) as trace:
        # `UX-311`: say once that the lane order is the ranks below, or
        # every rank is a hint no UI reads.
        trace.order_processes_explicitly()

        # `UX-311`: whose build this was, first lane and first thing a
        # reader meets. One instant on one track - portable vocabulary,
        # so `trace_processor` selects it like any other slice.
        reason = None
        if snapshot is not None:
            identity = identity_annotations(snapshot, anchor_element, offset_us)
            reason = dict(identity).get("incomplete_reason")
            identity_track = trace.process_track(identity_track_name(reason), pid=IDENTITY_TRACK_PID, rank=0)
            if not tracks_only:
                start_us = _plane1_start_us(plane1_events)
                trace.instant(
                    int(round(start_us * NS_PER_US)),
                    identity_track,
                    identity_track_name(reason),
                    annotations=identity,
                    categories=(CATEGORY_RUN,),
                )

        # Plane 1: one lane, one thread track per task tid, which is
        # the convention `bst_log_to_chrome_trace` already writes.
        plane1_track = trace.process_track("Plane 1: BuildStream", pid=1, rank=1)

        host_tracks = {}
        host_points = 0
        # `UX-437`: the host's series, against the build that ran on it.
        #
        # Hung off the Plane 1 lane and emitted here rather than beside
        # the concurrency counter below, because the host was sampled
        # whether or not the build was traced: gating it on `records`
        # would make the one series that says "the machine ran out of
        # memory" visible only on captures that already had Plane 2.
        #
        # Counted separately from `trace.counters` on purpose. That
        # number is `UX-310`'s concurrency series and three guards read
        # it as such; folding a second population into it would make
        # `one["counters"] < whole["counters"]` (`UX-430`) pass on a
        # difference that is no longer concurrency at all.
        for at_us, sample in host_series(snapshot):
            for key, label, unit, scale in HOST_COUNTERS:
                value = sample.get(key)
                if value is None:
                    continue
                track = host_tracks.get(label)
                if track is None:
                    track = host_tracks[label] = trace.counter_track(label, parent=plane1_track, unit_name=unit)
                if not tracks_only:
                    trace.counter(int(round(at_us * NS_PER_US)), track, int(round(value * scale)))
                host_points += 1

        # UX-847: the dynamic pool's own record, drawn the same way -
        # one counter, "pool" over time, not the wrapper's individual
        # acquire/release rows (Direction 20's "a counter, not slices").
        for t_us, pool in jobserver_pool_series(snapshot):
            track = host_tracks.get("jobserver pool")
            if track is None:
                track = host_tracks["jobserver pool"] = trace.counter_track(
                    "jobserver pool", parent=plane1_track, unit_name="tokens"
                )
            if not tracks_only:
                trace.counter(int(round(t_us * NS_PER_US)), track, int(pool))
            host_points += 1

        # `UX-892`: and one track per element beside it. The pool track
        # says how wide the pool was; these say which element was
        # holding it, which is the question a recipe author has.
        for element, points in sorted(jobserver_element_series(snapshot).items()):
            label = f"jobserver tokens: {element}"
            track = host_tracks.get(label)
            if track is None:
                track = host_tracks[label] = trace.counter_track(label, parent=plane1_track, unit_name="tokens")
            for t_us, tokens in points:
                if not tracks_only:
                    trace.counter(int(round(t_us * NS_PER_US)), track, int(tokens))
                host_points += 1

        threads = {}
        names = {}
        for event in plane1_events:
            phase = event.get("ph")
            if phase == "M" and event.get("name") == "thread_name":
                names[event.get("tid")] = (event.get("args") or {}).get("name")
            if phase not in ("B", "E"):
                continue
            tid = event.get("tid", 0)
            track = threads.get(tid)
            if track is None:
                track = threads[tid] = trace.thread_track(
                    names.get(tid) or f"tid {tid}", parent=plane1_track, pid=1, tid=tid
                )
            if tracks_only:
                continue
            timestamp = int(round(event["ts"] * NS_PER_US))
            if phase == "B":
                sources, sinks = plane1_flows.get(id(event), ((), ()))
                trace.slice_begin(
                    timestamp,
                    track,
                    event.get("name") or "task",
                    annotations=_plane1_annotations(event, kinds, outcomes.get(id(event)), structure, resources),
                    categories=(CATEGORY_PLANE1,),
                    flows=sources,
                    terminating_flows=sinks,
                )
            else:
                trace.slice_end(timestamp, track)

        if not raw_log:
            return {
                "packets": trace.packets,
                "slices": trace.slices,
                "tracks": trace.tracks,
                "flows": flow_count,
                "flow_losses": accounting,
                "incomplete_reason": reason,
                "lane_order": LANE_ORDER_RULE,
                "counters": 0,
                "counter_peak": None,
                "host_counters": host_points,
                "host_series": sorted(host_tracks),
            }

        # Plane 2: one process lane per element, one thread lane per
        # traced pid inside it.
        # `UX-311`: the lane order. Ranks 0 and 1 are the identity and
        # Plane 1; element lanes take 2 upward, heaviest first, which is
        # `LANE_ORDER_RULE` and is *not* the critical path - see there
        # for why this command cannot know that one. The pid stays the
        # sorted-name index so a lane's identity does not move when a
        # run's timings do.
        ranked = sorted(spans, key=lambda name: (-spans[name]["longest"], name))
        element_rank = {element: index + 2 for index, element in enumerate(ranked)}
        element_pid = {element: index + 2 for index, element in enumerate(sorted(spans))}
        lanes = {}
        # `UX-297`: the events stream; the records are still sorted
        # by start before they are drawn, and that is deliberate.
        # Slices are emitted per *track*, and a track here is
        # `(element, pid)` - which a dual-stream process shares with
        # itself. The spine sees the exec first and the kernel exit
        # last; the hook's constructor runs after the exec and its
        # `atexit` before the exit, so the pass yields the hook's
        # record first and the spine's second while their starts run
        # the other way. Measured on the four-line case: streamed
        # `[hook 100.001, spine 100.000]` against sorted
        # `[spine 100.000, hook 100.001]`. Emitting that order into
        # the trace would reorder two slices on one track under a
        # change about memory, so the sort stays and the floor here
        # is O(processes) - the events, which are twice as many, are
        # the ones that no longer pile up.
        # `UX-406`: **the same join the report uses.** With the
        # spine on, a dynamically-linked process is recorded twice -
        # once by the hook and once by the spine - and this path
        # emitted both, so the trace carried 813 `debug.src=hook`
        # slices beside 813 `debug.src=spine` ones for 813
        # processes. `merge_record_streams` is `UX-107`'s join and
        # was already what stops the *report* double-counting; the
        # timeline simply never called it.
        #
        # Everything below derives from this list - the slices, the
        # exec-chain flows, the concurrency counter - so joining
        # here fixes all three at once, and the counter's peak
        # equals the report's `max_concurrency` again, which is the
        # equality `docs/spec/trace-dictionary.md` publishes and
        # `UX-310` was closed on. `UX-572`: that equality is this
        # call's consequence, so both sentences name it.
        if records is None:
            records = _plane2_pass(raw_log, sandbox_names(snapshot))[1]
        # `UX-309`: the exec chain needs each record's parent, which
        # is a lookup over the list the sort already materialized -
        # no second read of the log, and no second copy of it.
        # `UX-430`: the narrowing, applied to the record list every
        # other Plane 2 number is derived from - the lanes, the exec
        # flows and the concurrency counter all fold from `records`,
        # so filtering here keeps them consistent with each other
        # rather than showing one element's lanes under the whole
        # build's counter.
        source = records
        if only_element is not None:
            records = [record for record in records if record.get("element") == only_element]
        # `UX-1081`'s review: the same records give the same flows and
        # series; `source` rides in the value so its `id` stays its own.
        _source, plane2_flows, next_flow, series = _shared(
            ("plane2-derived", id(source), only_element, next_flow),
            lambda: (source, *_plane2_flows(records, next_flow), concurrency_series(records)),
        )
        flow_count = next_flow - 1
        # `UX-310`: the series, folded from the records already in
        # hand and hung off the Plane 1 lane so it graphs above the
        # build rather than inside one element's group.
        counter_track = None
        if series:
            counter_track = trace.counter_track(CONCURRENCY_COUNTER, parent=plane1_track, unit_name=CONCURRENCY_UNIT)
            if not tracks_only:
                for timestamp, value in series:
                    trace.counter(int(round(timestamp * 1e6 * NS_PER_US + offset_us * NS_PER_US)), counter_track, value)
        for record in records:
            element = record.get("element") or "unknown"
            pid = element_pid.get(element)
            if pid is None:
                pid = element_pid[element] = len(element_pid) + 2
            lane = lanes.get(element)
            if lane is None:
                # `UX-311`: the kind in the label, so a lane says
                # what sort of element it is without a lookup.
                kind = kinds.get(element)
                label = f"native: {element} ({kind})" if kind else f"native: {element}"
                lane = lanes[element] = {
                    "track": trace.process_track(label, pid=pid, rank=element_rank.get(element, len(element_rank) + 2)),
                    "threads": {},
                }
            thread = lane["threads"].get(record["pid"])
            if thread is None:
                thread = lane["threads"][record["pid"]] = trace.thread_track(
                    f"pid {record['pid']}", parent=lane["track"], pid=pid, tid=record["pid"]
                )
            if tracks_only:
                continue
            start_ns = int(round(record["start_ts"] * 1e6 * NS_PER_US + offset_us * NS_PER_US))
            # `UX-333`: the whole command, and nothing beside it.
            #
            # `UX-308` trimmed this to 120 characters and put the
            # full argv in `debug.cmd`, reasoning that a lane is
            # read at a glance and length belongs in an annotation.
            # The field report says the click is the wrong trade,
            # and measuring it says worse: a compiler argv's
            # distinguishing part is the **file at the end**, and
            # its first 120 characters are the flags every
            # invocation shares. Three thousand distinct compiles
            # interned to **one** name - the whole workload drawn
            # as one repeated label. The trim did not hide detail;
            # it destroyed identity.
            #
            # Dropping `debug.cmd` with it is what makes this
            # nearly free: the string is interned once as a name
            # instead of twice (+0.6% raw against +75.1% for
            # keeping both). Near-unique names mean interning saves
            # little, and that is the point - the bytes moved from
            # the annotation to the name table rather than doubled.
            name = record.get("cmd") or "process"
            annotations = _plane2_annotations(record)
            categories = _plane2_categories(record)
            sources, sinks = plane2_flows.get(id(record), ((), ()))
            if record["open"] or record["end_ts"] is None:
                # No observed exit. An instant, never a zero-width
                # bar and never a fabricated end (`UX-188`).
                trace.instant(
                    start_ns,
                    thread,
                    f"{name} (no observed exit)",
                    annotations=annotations,
                    categories=categories,
                    flows=sources,
                    terminating_flows=sinks,
                )
                continue
            end_ns = int(round(record["end_ts"] * 1e6 * NS_PER_US + offset_us * NS_PER_US))
            trace.slice_begin(
                start_ns,
                thread,
                name,
                annotations=annotations,
                categories=categories,
                flows=sources,
                terminating_flows=sinks,
            )
            trace.slice_end(max(end_ns, start_ns), thread)
        return {
            "packets": trace.packets,
            "slices": trace.slices,
            "tracks": trace.tracks,
            "flows": flow_count,
            "flow_losses": accounting,
            "incomplete_reason": reason,
            "lane_order": LANE_ORDER_RULE,
            "counters": len(series),
            "counter_peak": max((v for _t, v in series), default=None),
            "host_counters": host_points,
            "host_series": sorted(host_tracks),
        }


#: `UX-430`: what a caller may ask the timeline to leave out.
#:
#: The byte budget was the only bound the handoff had, and bytes are not
#: what Perfetto spends - it draws a **row per track**. Measured on the
#: seeded scale run (`bga gen-synthetic --seed 1`, 1,202 elements) with
#: twelve processes an element:
#:
#: ```text
#:                  measured      TRACE_BUDGET_B
#:   trace bytes      486,165           4,194,304    11.6% of it
#:   slices            15,628                   -
#:   tracks            16,832                   -    more tracks than slices
#:   counters           2,000                   -
#: ```
#:
#: So a capture can sit at an eighth of its byte budget and still open a
#: viewer with sixteen thousand rows in it. `PLANE1_ONLY` drops the
#: process lanes, which is the whole of the growth: the same run renders
#: 1,204 tracks that way. `only_element` keeps one element's, for the
#: reader who already knows which element they are investigating.
PLANES_BOTH = "both"
PLANE1_ONLY = "1"
PLANE_CHOICES = (PLANES_BOTH, PLANE1_ONLY)


def _plane1_events(wrapped: str, plane1: str) -> list:
    """Plane 1's events, converted into `plane1` and read back."""
    from .bst_log_to_chrome_trace import main as plane1_main

    # The existing converters, called rather than reimplemented, so this
    # command cannot drift from the three-command form it replaces.
    code = plane1_main([wrapped, plane1], quiet=True)
    if code:
        raise RuntimeError(f"rendering Plane 1 failed (exit {code})")
    with open(plane1, encoding="utf-8") as handle:
        return json.load(handle)


def _spans_and_records(raw: Optional[str], fmt: str, names: dict):
    """`(spans, records)`: trackevent's in one shared read of the raw log;
    chrome's merge reads the log itself, so it gets the spans alone."""
    if not raw:
        return {}, None
    if fmt == FORMAT_TRACKEVENT:
        return _shared(("plane2", raw), lambda: _plane2_pass(raw, names))
    return element_spans(raw, names), None


def render(
    snapshot: str,
    output: Optional[str],
    anchor_element: Optional[str] = None,
    quiet: bool = False,
    fmt: str = FORMAT_TRACKEVENT,
    planes: str = PLANES_BOTH,
    only_element: Optional[str] = None,
    tracks_only: bool = False,
) -> dict:
    """Write the timeline. Returns what went into it, for the caller to say.

    `quiet` for a caller rendering into a scratch path it will delete -
    `bga view`, which serves the bytes rather than the file. Without it
    the converters name a path that is gone by the time anyone reads
    the line (`UX-197` item 2, and `UX-194` for this second caller).

    `fmt` is `UX-298`: `trackevent` writes Perfetto's own format as a
    stream of packets, `chrome` writes the legacy JSON the two
    converters have always produced. Both read the same two logs and
    align on the same anchor, so the choice is a matter of what will
    open the file, not of what is in it.

    `tracks_only` (`UX-1081`, `trackevent` only): `output` may be
    `None`; nothing is written, and `result["tracks"]` is the number a
    full render of the same run and `planes` would open.
    """
    from .native_trace_to_chrome_trace import main as merge_main

    if fmt not in FORMATS:
        raise ValueError(f"unknown timeline format {fmt!r}; expected one of {', '.join(FORMATS)}")

    wrapped = os.path.join(snapshot, WRAPPED_LOG_NAME)
    if not os.path.exists(wrapped):
        raise FileNotFoundError(_no_wrapped_log(snapshot))

    scratch = scratch_dirs.make("bga-timeline-")
    try:
        plane1 = os.path.join(scratch, "plane1.json")
        # `UX-1081`'s review: trackevent reads the events, never the
        # file, so a shared block converts Plane 1 once.
        plane1_events = (
            _shared(("plane1", wrapped), lambda: _plane1_events(wrapped, plane1))
            if fmt == FORMAT_TRACKEVENT
            else _plane1_events(wrapped, plane1)
        )

        raw = _raw_log(snapshot)
        # `UX-430`: asked for Plane 1 alone, the raw log is simply not
        # read - the same path a snapshot without one takes, so there is
        # one shape of Plane-1-only trace rather than two.
        narrowed = None
        if planes == PLANE1_ONLY and raw is not None:
            narrowed = (
                "Plane 1 only, because --planes 1 was asked for. "
                "The process lanes are what the track count grows "
                "with; this run's raw log is still beside the "
                "snapshot"
            )
            raw = None
        names = _shared(("names", snapshot), lambda: sandbox_names(snapshot)) if raw else {}
        spans, records = _spans_and_records(raw, fmt, names)
        anchor = anchor_element or choose_anchor(spans, plane1_events)

        if fmt == FORMAT_TRACKEVENT:
            written = _write_trackevent(
                plane1_events,
                raw if anchor else None,
                spans,
                anchor,
                output,
                kinds=_shared(("kinds", snapshot), lambda: element_kinds(snapshot)),
                edges=_shared(("edges", snapshot), lambda: dependency_edges(snapshot)),
                snapshot=snapshot,
                structure=_shared(("structure", snapshot), lambda: element_structure(snapshot)),
                resources=_shared(("resources", snapshot), lambda: task_resources(snapshot)),
                only_element=only_element,
                tracks_only=tracks_only,
                records=records,
            )
            result = {
                "planes": ["1", "2"] if (raw and anchor) else ["1"],
                "anchor": anchor,
                "raw_log": raw and as_typed(raw),
                "format": fmt,
            }
            result.update(written)
            if narrowed:
                result["omitted"] = narrowed
            if only_element:
                result["only_element"] = only_element
            if raw and not anchor:
                result["omitted"] = NOTHING_SHARED
            return result

        if output is None:
            # `tracks_only` (`UX-1081`) is `trackevent`-only, which has
            # already returned above; the chrome path below always
            # writes a real file.
            raise ValueError("output is required for the chrome format")

        if raw is None:
            shutil.copyfile(plane1, output)
            return {"planes": ["1"], "anchor": None, "raw_log": None, "format": fmt, **_chrome_counts(output)}

        if anchor is None:
            # A raw log with no element-attributed span: the merge has
            # nothing to align on, so Plane 1 alone is the honest output.
            shutil.copyfile(plane1, output)
            return {
                "planes": ["1"],
                "anchor": None,
                "raw_log": raw and as_typed(raw),
                "format": fmt,
                **_chrome_counts(output),
                "omitted": NOTHING_SHARED,
            }

        # `combined` reads an uncompressed log; decompress into scratch.
        source = raw
        if raw.endswith(".gz"):
            source = os.path.join(scratch, "plane2.log")
            with _open_raw(raw) as handle, open(source, "w", encoding="utf-8") as out:
                shutil.copyfileobj(handle, out, length=1024 * 1024)

        code = merge_main(["combined", plane1, source, output, "--anchor-element", anchor], quiet=quiet, names=names)
        if code:
            raise RuntimeError(f"merging Plane 2 failed (exit {code})")
        return {
            "planes": ["1", "2"],
            "anchor": anchor,
            "raw_log": raw and as_typed(raw),
            "format": fmt,
            **_chrome_counts(output),
        }
    finally:
        scratch_dirs.remove(scratch)


#: `UX-395`: what the chrome JSON carries, and what it does not.
#:
#: Measured on one snapshot, both formats from the same two logs:
#:
#: ```text
#:                     slices   flows   counters
#: trackevent             826     836        538
#: chrome                 663       0        0
#: ```
#:
#: The zeroes were **omitted** from the summary rather than printed, so
#: the output did not hint that two thirds of the trace's structure was
#: gone - and three of the canned questions (`waited-on-flow`,
#: `concurrency-curve`, `were-the-cores-busy`) read exactly the tables
#: it lacks, returning zero rows. That is `UX-107`'s rule at the trace
#: boundary: *nobody could look* rendered as *looked and found nothing*.
CHROME_CARRIES_NO = ("flows", "counters")

CHROME_COST = (
    "This format carries slices only - no flows and no counters - so "
    "the queries that read them (`waited-on-flow`, `concurrency-curve`, "
    "`were-the-cores-busy`) return nothing. `--format trackevent` "
    "carries all three."
)


def _chrome_counts(output: str) -> dict:
    """Slices in the written JSON, and the two structures it cannot hold.

    Counted from the file rather than from the converter's own
    bookkeeping: this path calls two converters that have always
    written this shape, and what the summary should report is what
    landed on disk.
    """
    try:
        with open(output, encoding="utf-8") as handle:
            events = json.load(handle)
    except (OSError, ValueError):  # pragma: no cover
        return {}
    rows = events.get("traceEvents") if isinstance(events, dict) else events
    slices = sum(1 for event in (rows or []) if isinstance(event, dict) and event.get("ph") in ("X", "B"))
    return {"slices": slices, "flows": 0, "counters": 0}


def _flow_accounting_lines(result: dict) -> list[str]:
    """`UX-431`: what the graph's edges became, one line each.

    Printed whenever the run had edges at all, including the run where
    every edge became an arrow - a summary that speaks up only on loss
    teaches a reader that silence means nothing was lost, which is the
    reading this item exists to remove. Only the reasons that actually
    took an edge are named, so an ordinary build is one line.
    """
    accounting = result.get("flow_losses") or {}
    edges = accounting.get("edges") or 0
    if not edges:
        return []
    drawn = accounting.get("drawn") or 0
    lines = [f"  {drawn} of {edges} dependency edge(s) drawn as arrows."]
    for reason, sentence in FLOW_LOSS_REASONS.items():
        count = accounting.get(reason) or 0
        if count:
            lines.append(f"    {count} not drawn: {sentence}.")
    return lines


def describe(result: dict, output: str) -> str:
    lines = []
    if result["planes"] == ["1", "2"]:
        lines.append(f"Wrote both planes to {output}, aligned on {result['anchor']}.")
    else:
        lines.append(f"Wrote Plane 1 to {output}.")
        lines.append(
            "  Plane 2 is not in it: "
            + (
                result.get("omitted")
                or "this snapshot kept no raw trace log. `bga snapshot` keeps "
                "one by default; a capture taken with --no-keep-raw, or "
                "before bga kept it, has only the processed report."
            )
        )
    if result.get("format") == FORMAT_CHROME:
        # `UX-395`: the two zeroes are *printed*, not omitted. A row a
        # summary leaves out is a row a reader assumes was fine.
        lines.append(
            f"  {result.get('slices', 0)} slices, {result.get('flows', 0)} flows, {result.get('counters', 0)} counters."
        )
        lines.append(f"  {CHROME_COST}")
        lines.append("  Open it with Perfetto (https://ui.perfetto.dev) or chrome://tracing.")
    else:
        # `chrome://tracing` is deliberately not offered here: it reads
        # the JSON shape, not this one, and naming a viewer that will
        # refuse the file is the kind of dead offer `UX-194` fixed.
        lines.append(
            f"  {result.get('slices', 0)} slices, "
            f"{result.get('flows', 0)} flows, "
            f"{result.get('counters', 0)} counters on "
            f"{result.get('tracks', 0)} tracks. Open it with "
            "Perfetto (https://ui.perfetto.dev), which reads this "
            "format natively; `bga timeline --format chrome` writes "
            "the legacy JSON for chrome://tracing."
        )
        # `UX-437`: the host series, named here and not folded into the
        # counter total above, because it answers a different question -
        # what the machine was doing - and because a capture that has
        # none should say so rather than leave a reader to assume it
        # was drawn (`UX-395`'s rule about printed zeroes).
        series_names = result.get("host_series") or ()
        if series_names:
            lines.append(
                f"  {result.get('host_counters', 0)} host counters on "
                f"{len(series_names)} tracks: "
                f"{', '.join(series_names)}."
            )
        else:
            lines.append(
                f"  No host series: this snapshot has no "
                f"{HOST_SAMPLES_NAME}. `bga snapshot` writes one; "
                f"a capture taken before bga wrote it has none."
            )
        # `UX-430`: the track count is what the viewer spends, and the
        # byte budget cannot see it - measured on the seeded scale run,
        # 16,832 tracks in 486 KB, an eighth of the byte bound. So the
        # narrowing that reduces it is named here rather than left for
        # the reader to find in `--help` after the file will not open.
        if result.get("only_element"):
            lines.append(
                f"  Plane 2 narrowed to {result['only_element']}: "
                f"its lanes, its exec arrows and its share of the "
                f"counter, and no other element's."
            )
        elif "2" in (result.get("planes") or ()):
            lines.append(
                "  `--planes 1` leaves the process lanes out and "
                "`--only-element` keeps one element's, if this is "
                "more rows than Perfetto will draw."
            )
    # `UX-431`: after the totals, whatever the graph's edges became. The
    # chrome format drops flows entirely (`UX-395`), so this is where a
    # reader who ran the default command is told - and it is printed on
    # both branches, because a `chrome` run's edges are lost too and
    # saying so once is cheaper than a reader deducing it.
    lines.extend(_flow_accounting_lines(result))
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    from bga.help_format import CompactRawHelp

    parser = argparse.ArgumentParser(
        prog="bga timeline",
        description=HELP,
        formatter_class=lambda prog: CompactRawHelp(prog),
    )
    parser.add_argument(
        "run",
        nargs="?",
        default="@last",
        help="The snapshot to render; `@last` by default, same alias grammar as every other command.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        metavar="PATH",
        help=f"Where to write the trace. Default: `{DEFAULT_OUTPUT[FORMAT_TRACKEVENT]}` in the snapshot "
        f"(`{DEFAULT_OUTPUT[FORMAT_CHROME]}` with `--format chrome`); for a bundle, in the current directory.",
    )
    parser.add_argument(
        "--anchor-element",
        default=None,
        metavar="ELEMENT",
        help="Align the two planes on this element instead of the longest-running one Plane 2 traced.",
    )
    parser.add_argument(
        "--planes",
        default=PLANES_BOTH,
        choices=list(PLANE_CHOICES),
        help="`both` (the default) draws Plane 1's element spans and "
        "Plane 2's process lanes. `1` leaves the process lanes out - "
        "Perfetto draws a row per track and the process lanes are "
        "where the count grows, so this is what to reach for when a "
        "big capture will not open.",
    )
    parser.add_argument(
        "--only-element",
        default=None,
        metavar="ELEMENT",
        help="Keep Plane 2's lanes for this element alone. Its slices, its "
        "exec-chain arrows and the concurrency counter all narrow "
        "together, so the counter reads this element rather than the "
        "whole build.",
    )
    parser.add_argument(
        "--format",
        default=FORMAT_TRACKEVENT,
        choices=list(FORMATS),
        help="`trackevent` (the default) writes Perfetto's own protobuf "
        "trace, gzipped and written as a stream, with the dependency "
        "flows and the concurrency counters in it. `chrome` writes the "
        "legacy Chrome JSON - slices only, no flows and no counters, so "
        "the queries that read them return nothing - "
        "for `chrome://tracing` and for a pipeline "
        "that already parses it.",
    )
    args = parser.parse_args(argv)

    from bga import run_store

    try:
        snapshot = run_store.snapshot_at(args.run, run_store.project_root())
    except Exception as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    output = args.output or os.path.join(snapshot, DEFAULT_OUTPUT[args.format])
    if not args.output and run_store.is_unpacked(snapshot):
        # The unpacked copy is deleted at exit, so the drawing goes where the reader is.
        output = f"{os.path.basename(snapshot)}-{DEFAULT_OUTPUT[args.format]}"
    try:
        result = render(
            snapshot,
            output,
            anchor_element=args.anchor_element,
            fmt=args.format,
            planes=args.planes,
            only_element=args.only_element,
        )
    except (FileNotFoundError, RuntimeError) as error:
        print(f"Error: {as_typed(str(error))}", file=sys.stderr)
        return 2

    print(describe(result, output), file=sys.stderr)
    print(json.dumps({"output": output, **result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
