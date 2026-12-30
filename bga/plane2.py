"""UX-297: what a Plane 2 report is, and which shape the one in hand is.

Direction 15's rules 2 and 5 - *events are a stream* and *analysis
reads aggregates* - meet the disk here. Until this item the report was
the aggregates **and** the whole per-process record list under
`"processes"`; measured on a 200,000-process capture, that list was
53.2 MB of a 53.2 MB document (99.9%), and no production reader read
it: `correlate`, `analyze` and the store aggregate all read the
per-element reductions sitting beside it. At the field's scale the same
list is ~1.5 GB, parsed at a measured 2.9x bytes-to-RAM by anything
that opened the file.

So a report written from `UX-297` onward carries the reductions alone
and stamps itself `plane2/v4`. The records live where they were always
written: the raw trace log the snapshot keeps (`plane2.log.gz`), which
is what the timeline is rendered from and what
`bst_native_build_tracer.load_records` reads when something genuinely
needs per-process rows.

**One interface for reading.** A store holds captures from before this
item, and they still analyze - the aggregates a legacy monolith carries
are the same aggregates, in the same keys. The only difference a reader
can see is `records_embedded`, which the analysis publishes so that
"this run's report is 1.5 GB" is a fact about the capture rather than a
mystery about the tool.
"""

import functools
import json
import os
import sys
from collections import Counter
from typing import Optional

from bga.plural import plural
from bga.shown import command_line, duration

SCHEMA = "plane2/v4"

# `UX-1524`: v4 publishes `jobserver_shares`, `jobserver_admission_wait_by_element` and
# `jobserver_pool_series` in place of the raw `jobserver_ledger` - a list as long as the night's
# ledger, read by three reductions. A reader given v3 derives the same three from the list.
PREVIOUS_SCHEMA = "plane2/v3"

# `UX-384`: v3 removed `elements` from each `redundant_operations`
# finding. `UX-375` capped that population at 40 rows and the *names
# inside* the rows were the term left over - the one part still
# O(elements). Measured with 40 capped rows and the element count
# varied:
#
# ```text
#  elements  rows  section B  elements B   share
#        40    40     36,901      28,840   78.2%
#       400    40    296,221     288,040   97.2%
#      1200    40    880,341     872,040   99.1%
# ```
#
# `element_count` and `worst_element` were already published beside it
# and are what a consumer reads - `bga correlate`, the only consumer in
# this repository, never opened the list. Removing a published key is
# what makes this a version rather than an addition, on the precedent
# `UX-297` set when it removed the per-process record list for the same
# reason.
REDUNDANCY_SCHEMA = "plane2/v2"

# The unstamped shape every capture wrote before `UX-297`: the same
# aggregates, plus the record list. Named rather than left as "the old
# one" because a reader meeting either has to be able to say which, and
# an id is the only thing a machine can compare.
LEGACY_SCHEMA = "plane2/v1"

# Read, never written. `bga.contracts` inventories them as superseded,
# so a release can say which shapes it still opens as well as which it
# emits - an old store is full of both kinds.
SUPERSEDED = (PREVIOUS_SCHEMA, REDUNDANCY_SCHEMA, LEGACY_SCHEMA)

RECORDS_KEY = "processes"

# `UX-389`: **where every block of a Plane 2 report goes.**
#
# Counted against an all-planes capture of
# `examples/06-macro-micro-optimization` when this was filed:
#
# ```text
# plane2 blocks in the capture            25
#   a key in analyze/v5                    6
#   reaching the page through the join     6
#   terminal only                         14
# ```
#
# Fourteen of them were the *did the instrument see everything*
# questions - whether the ptrace spine ran, which elements could hide a
# static binary, how long the hook was watching - and a reader in a
# browser had no way to learn that the numbers under the attribution
# table were a floor rather than a measurement. That is `UX-107`'s rule
# one level up: the page cannot say "nobody could look" while the block
# that knows is at a terminal.
#
# The gap grew every round, because nothing held the two ends together:
# `UX-370` moved three blocks, `UX-383` three more, and `UX-385` added
# a fifteenth terminal-only block in the same round it was filed.
#
# So each block declares one of three destinations, and **silence is
# not one of them** - that is what produced fourteen. A block added
# with no entry fails `test_every_plane2_block_has_a_destination.py`,
# which is the whole point of writing the inventory down rather than
# leaving it implied by what `bga/cli.py` happens to copy.
PAYLOAD = "payload"  #: a named key of `analyze/v5`
JOIN = "join"  #: a field on an `element_join` row (`UX-382`)
TERMINAL = "terminal"  #: deliberately terminal-only, with a reason

#: `{block: (destination, where, why)}` for every top-level key a
#: `plane2/v4` report carries. `where` is the payload key or the join
#: field it lands on; for a terminal-only block it is empty and `why`
#: carries the reason.
DESTINATIONS = {
    # --- the run-level measurements the page draws in their own right
    "by_binary": (PAYLOAD, "by_binary", ""),
    "binary_cost": (PAYLOAD, "binary_cost", ""),
    "configure_phase": (PAYLOAD, "configure_phase", ""),
    "cpu_time": (PAYLOAD, "cpu_time", ""),
    "peak_memory": (PAYLOAD, "peak_memory", ""),
    "resource_pressure": (PAYLOAD, "resource_pressure", ""),
    # --- the capture's own identity: what the instrument could see.
    # All six land in `plane2_coverage`, which is the block a reader
    # already opens to ask how much of the build Plane 2 saw - not six
    # new sections scattered among the findings.
    "stream_coverage": (PAYLOAD, "plane2_coverage", ""),
    "spine_policy": (PAYLOAD, "plane2_coverage.spine_policy", ""),
    "process_count": (PAYLOAD, "plane2_coverage.process_count", ""),
    "max_concurrency": (PAYLOAD, "plane2_coverage.max_concurrency", ""),
    # Renamed on the way in, and converted: the payload's one unit
    # for a duration is microseconds (`bga:quantity: duration_us`), and
    # a key that says `_s` while its neighbours say `_us` is the label
    # `UX-351` is about.
    "wall_span_s": (PAYLOAD, "plane2_coverage.wall_span_us", ""),
    "static_census": (PAYLOAD, "plane2_coverage.static_census", ""),
    # The two sentences that qualify the two blocks above them. A
    # number whose caveat stayed at the terminal is the same defect in
    # miniature, so they travel with what they qualify.
    "open_records_note": (PAYLOAD, "plane2_coverage.open_records_note", ""),
    "static_binary_disclaimer": (PAYLOAD, "plane2_coverage.static_binary_disclaimer", ""),
    # --- the per-element blocks, on the join row by `UX-382`'s rule
    "per_element_parallelism": (JOIN, "requested_jobs", ""),
    "redundant_operations": (JOIN, "redundancy_count", ""),
    "declared_vs_used": (JOIN, "unused_dependencies", ""),
    # --- terminal-only, on purpose, each with the reason
    "by_element": (
        TERMINAL,
        "",
        "Processes per element, which is the input the attribution "
        "table is built from rather than an answer of its own — and "
        "`element_join` already carries one row per element. Publishing "
        "it beside them would publish one population twice.",
    ),
    "element_attribution": (
        TERMINAL,
        "",
        "How the capture labelled its processes, summarised. Its "
        "`recognized_elements` is the join's own population and its "
        "share is `plane2_coverage.opens_coverage` seen from the other "
        "side; what is left is a debugging view of the labeller.",
    ),
    "invocation_correlation": (
        TERMINAL,
        "",
        "The pid-to-element mapping itself, resolved and ambiguous. "
        "Every join row rests on it, so it is apparatus rather than a "
        "measurement — and it names pids, which mean nothing after the "
        "build that owned them exited.",
    ),
    "opens_captured": (
        TERMINAL,
        "",
        "Per-element open-window bookkeeping (paths, windows, dropped). "
        "`plane2_coverage.opens_coverage` is the run-level answer a "
        "reader needs; the per-element breakdown is for diagnosing a "
        "capture, which is `bga doctor`'s job.",
    ),
    "lost_records": (PAYLOAD, "plane2_coverage.lost_records", ""),
    "unreadable": (PAYLOAD, "plane2_coverage.unreadable", ""),
    "jobserver_refused": (PAYLOAD, "plane2_coverage.jobserver_refused", ""),
    "junction_names": (
        TERMINAL,
        "",
        "How many sandboxes the junction map relabelled, and which "
        "projects two junctions reach. Apparatus like "
        "`invocation_correlation`: every join row already carries the "
        "full name it produced.",
    ),
    "redundant_operations_coverage": (
        TERMINAL,
        "",
        "What the redundancy scan excluded and why. A caveat on a "
        "population the join already caps, and the cap is "
        "stated where the rows are.",
    ),
    "matched_count": (
        TERMINAL,
        "",
        "Records matched to an element, before the reductions. "
        "`plane2_coverage.processes` is the same census at the level a "
        "reader asks it.",
    ),
    "open_count": (
        TERMINAL,
        "",
        "Raw open events, which is a size of the trace log rather than "
        "a property of the build — the trace's own size is published "
        "by the capture layout.",
    ),
    "compile_cost_by_subtree": (
        TERMINAL,
        "",
        "Each element's compiler CPU by source subtree. It reaches a reader on correlate's "
        "split-candidate line, which names the top three depth-1 subtrees; the per-element block is that "
        "line's input, and only an element the line names needs it.",
    ),
    "recc": (
        TERMINAL,
        "",
        "Per element where recc ran: its invocations, deps and compile runs, their CPU and recc's own, the "
        "metrics counters, the time spent on its cache and the CPU the hits saved. "
        "`recc-compiled-elsewhere` and `recc-cache-worth` read it; absent when recc ran nowhere.",
    ),
    "recc_server": (
        TERMINAL,
        "",
        "What a build took from the cache server BuildStream is configured with: results new to this machine, the hits "
        "among them or why they are not known, the host's own network bytes, and the longest wait with nothing compiling "
        ". `recc-cache-worth` reads it; absent with no server or no recc.",
    ),
    "bazel": (
        TERMINAL,
        "",
        "Per element where a bazel client built: the clients, those the hook alone saw, so their actions are missing, and "
        "those with no `--jobs`. The capture's own text says what to do; absent when bazel ran nowhere.",
    ),
    "recc_metrics_unattributed": (
        TERMINAL,
        "",
        "The counters of a statsd file no sandbox row claims, and the count of torn sidecar rows: published so a null `metrics` is not read as off.",
    ),
    "wrapped_command_exit_code": (
        TERMINAL,
        "",
        "Whether the wrapped `bst` command succeeded. Plane 1 publishes "
        "the run's outcome, and two documents answering that "
        "differently is the disagreement this tool exists not to have.",
    ),
}

#: The blocks `coverage_additions` copies into `plane2_coverage`, in
#: the order they are read. Derived from `DESTINATIONS` so the
#: inventory above is the one place the carry is written down.
COVERAGE_ADDITIONS = tuple(
    block
    for block, (kind, where, _why) in DESTINATIONS.items()
    if kind == PAYLOAD and where.startswith("plane2_coverage.")
)


def shortfall(report: dict) -> list:
    """UX-2632: what a capture lost or could not read, a line each; nothing for a whole one."""
    unreadable = report.get("unreadable") or {}
    named = (
        ("trace_lines", "process record", "process records"),
        ("opens_blocks", "block of opened paths", "blocks of opened paths"),
        ("invocation_rows", "sandbox row", "sandbox rows"),
        ("decision_rows", "jobserver decision row", "jobserver decision rows"),
    )
    parts = [plural(unreadable[key], one, many) for key, one, many in named if unreadable.get(key)]
    lines = [f"Unreadable, left out of this report: {', '.join(parts)} - cut short or malformed."] if parts else []
    if report.get("lost_records"):
        lost = ", ".join(report["lost_records"])
        lines.append(f"Lost or cut short, a write was refused: {lost} - no figure is given for what they lack.")
    if report.get("jobserver_refused"):
        lines.append(f"The job pool could not start, so this build ran without one: {report['jobserver_refused']}.")
    return lines


def seen(report: dict) -> dict:
    """`stream_coverage`; for a capture that saw no process, what `plane2_coverage` opens with where that capture has a
    shortfall to tell (UX-3961): none seen, or no count where what it lost may have held some. Else empty."""
    if report.get("stream_coverage") or not shortfall(report):
        return dict(report.get("stream_coverage") or {})
    lost = report.get("lost_records") or report.get("unreadable")
    return {"process_count": report.get("process_count")} if lost else {"processes": 0}


def measured(coverage: Optional[dict]) -> bool:
    """Whether a `plane2_coverage` block is of a run Plane 2 saw a process of."""
    return bool(coverage) and 0 not in (coverage.get("processes"), coverage.get("process_count"))


def cpu_spent_us(row: dict) -> int:
    """What an element ran, in microseconds: the kernel's count where the report has one, for `cpu_us` lacks what left no record."""
    return max(row.get("cpu_us") or 0, row.get("kernel_cpu_us") or 0)


def queue_is_known(row: dict) -> bool:
    """Whether `runq_us` speaks for the element: a process was measured, and no more of them were not."""
    measured = row.get("runq_measured") or 0
    return measured > 0 and measured >= (row.get("runq_unmeasured") or 0)


def coverage_additions(report: Optional[dict]) -> dict:
    """The capture's own identity, for `plane2_coverage` to carry.

    `UX-389`: six blocks that change how every other number is read -
    whether the spine ran, how many processes were traced, how long the
    hook was watching, which elements could be hiding a static binary -
    plus the two sentences that qualify them. A block the report does
    not carry is left out rather than published empty, which is
    `UX-388`'s distinction between absent and none.
    """
    if not isinstance(report, dict):
        return {}
    carried = {}
    for block in COVERAGE_ADDITIONS:
        value = report.get(block)
        if value is None:
            continue
        name = DESTINATIONS[block][1].split(".", 1)[1]
        if name.endswith("_us"):
            value = int(round(value * 1_000_000))
        elif name == "static_census":
            # The run-level half only. `per_element` is a map keyed by
            # element uid holding one bookkeeping record each - the
            # census's own working, 11 rows of it on this fixture and
            # one per element at any scale. `UX-288`'s rule says a
            # second copy of the element population needs a reason, and
            # "what the census counted per element" is `bga doctor`'s
            # question rather than a reader's; `elements_at_risk` is
            # the answer this block exists to give.
            value = {key: member for key, member in value.items() if key != "per_element"}
        carried[name] = value
    return carried


#: `UX-1524`: the reductions `plane2/v4` publishes in place of the raw `jobserver_ledger`.
JOBSERVER_REDUCTIONS = (
    "jobserver_shares",
    "jobserver_admission_wait_by_element",
    "jobserver_pool_series",
    "jobserver_rows_rejected",
)


def _count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _tick(row: dict) -> Optional[tuple]:
    """`(busy_cores, pool, t_us)` of a well-formed tick: `busy_cores` None or a finite number, the others ints."""
    busy, pool, t_us = row.get("busy_cores"), row.get("pool"), row.get("t_us")
    finite = isinstance(busy, (int, float)) and not isinstance(busy, bool) and abs(busy) <= sys.float_info.max
    if not (busy is None or finite) or not isinstance(pool, int) or not _count(pool) or not isinstance(t_us, int):
        return None
    return (busy, pool, t_us) if _count(t_us) else None


def name_decisions(rows: list, named: Optional[dict], sandboxes_of: Optional[dict] = None) -> list:
    """UX-3940: the shim's `rows`, each that names no element named by its sandbox in `named` (`{sandbox: element}`).

    A build root several elements share names none of them; the sandbox's own commands do. The n-th row of a pid that
    `sandboxes_of` counts is sandbox `PID.n`'s, when it has a row each; any other pid of two rows names no one. An
    element that is none of the row's `candidates` is not taken, and a row that is named has none. A row with no
    `bst show` behind it (`qualified: false`) carries the shim's tag, not a name. The capture, which knows
    `sandboxes_of`, marks a row it could not name `unplaced`, so a later reader does not name it by its pid."""
    named = named or {}
    count = Counter(str(row.get("pid")) for row in rows if isinstance(row, dict))
    seen: Counter = Counter()
    out = []
    for row in rows:
        if not isinstance(row, dict) or row.get("unplaced"):
            out.append(row)
            continue
        pid = str(row.get("pid"))
        seen[pid] += 1
        many = (sandboxes_of or {}).get(pid, 1)
        element = named.get(pid if many == 1 else f"{pid}.{seen[pid]}") if count[pid] == many else None
        owners = row.get("candidates")
        nameless = row.get("element") is None or row.get("qualified") is False
        if nameless and element and (not isinstance(owners, list) or not owners or element in owners):
            row = {key: value for key, value in row.items() if key != "candidates"} | {"element": element}
        elif nameless and sandboxes_of is not None:
            row = {**row, "unplaced": True}
        out.append(row)
    return out


def jobserver_decisions(report: Optional[dict]) -> list:
    """The report's decision rows; one written before UX-3940 has its rows named here."""
    report = report or {}
    named = (report.get("invocation_correlation") or {}).get("resolved") or {}
    ran = {row.get("element") for row in report.get("per_element_parallelism") or [] if isinstance(row, dict)}
    rows = [
        {**row, "qualified": False}  # from before UX-2187: a build root's own name, said to be an element's
        if isinstance(row, dict)
        and "qualified" not in row
        and str(row.get("pid")) in named
        and row.get("element")
        and row["element"] not in ran
        else row
        for row in report.get("jobserver_decisions") or []
    ]
    return name_decisions(rows, named)


def jobserver_reductions(report: dict) -> dict:
    """`UX-1524`: the report's four `JOBSERVER_REDUCTIONS`; a `plane2/v3` report carries the raw
    `jobserver_ledger` instead, reduced here under `tools.jobserver.ledger.ledger_reductions`'s rule (`bga`
    never imports `tools`): `wait_us`, `pool` and `t_us` ints and never bools, `element` a str, `busy_cores`
    None or a finite number, any other row rejected."""
    if all(key in report for key in JOBSERVER_REDUCTIONS):
        return {key: report[key] for key in JOBSERVER_REDUCTIONS}
    return _reduce_ledger(report.get("jobserver_ledger") or [], (report.get("jobserver_pool") or {}).get("capacity"))


def _reduce_ledger(rows: list, capacity: Optional[int]) -> dict:
    ticks = idle = starved = 0
    waits: dict = {}
    rejected = {"admission_wait": 0, "tick": 0}
    series: list = []
    tail = None
    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("event") == "admission_wait":
            element, wait_us = row.get("element"), row.get("wait_us")
            if isinstance(element, str) and _count(wait_us):
                waits[element] = waits.get(element, 0) + wait_us
            else:
                rejected["admission_wait"] += 1
            continue
        if "action" not in row:
            continue
        tick = _tick(row)
        if tick is None:
            rejected["tick"] += 1
            continue
        busy, pool, t_us = tick
        ticks += 1
        if capacity and busy is not None and busy < capacity - 1:
            idle, starved = idle + (pool > 0), starved + (pool == 0)
        if series and series[-1][1] == pool:
            tail = [t_us, pool]
        else:
            series.append([t_us, pool])
            tail = None
    shared = bool(ticks and capacity)
    return {
        "jobserver_shares": {
            "tokens_idle_share": idle / ticks if shared else 0.0,
            "tokens_starved_share": starved / ticks if shared else 0.0,
            "ticks": ticks,
        },
        "jobserver_admission_wait_by_element": waits,
        "jobserver_pool_series": series + ([tail] if tail else []),
        "jobserver_rows_rejected": rejected,
    }


def shape_of(report: Optional[dict]) -> Optional[str]:
    """Which contract this report is, from the report itself."""
    if not isinstance(report, dict):
        return None
    declared = report.get("schema")
    if isinstance(declared, str) and declared.startswith("plane2/"):
        return declared
    return LEGACY_SCHEMA


def provenance(report: Optional[dict]) -> Optional[dict]:
    """What served this run's Plane 2 numbers, for the payload to carry.

    The item asks that *which path served the data* be stated rather
    than inferred. Both paths publish the same numbers - that equality
    is the migration's guard - so the difference a reader needs is not
    "are these trustworthy" but "why is this file the size it is, and
    what does it still cost to open".
    """
    shape = shape_of(report)
    if shape is None:
        return None
    embedded = RECORDS_KEY in (report or {})
    return {
        "schema": shape,
        "records_embedded": embedded,
        "records": len((report or {}).get(RECORDS_KEY) or []) if embedded else 0,
        "note": (
            "This run's Plane 2 report predates the aggregate-only format and embeds its "
            "per-process record list, which no published number reads. "
            "The aggregates below are the same either way; the file is "
            "large for a reason that is now historical."
            if embedded
            else "This run's Plane 2 report carries per-element aggregates "
            "only. The per-process records are in the raw trace log the "
            "snapshot keeps, which is what the timeline is built from."
        ),
    }


# UX-296's bound, moved here from `tools/bga_view.py` because `UX-329`
# gave it a second caller and a policy with two copies is a policy that
# will disagree with itself.
#
# The measurement that sets it: one `json.load` of the monolith costs a
# measured **2.9x its bytes** in resident memory. 64 MB of report is
# therefore ~186 MB of transient RSS - the most an interactive command
# should take without being asked, and two orders of magnitude below the
# field capture that started this (1.5 GB of report, ~4.3 GB of RAM,
# ~30 s, twice, before the socket existed).
VIEW_MAX_BYTES = 64 * 1024 * 1024

# UX-329: the absence grammar, split. One sentence pair, three readers.
#
# Before this there was one sentence - "this run kept no raw Plane 2
# log, so there is no timeline to carry" - and it was printed for two
# different situations a reader cannot tell apart from it: a capture
# that never traced anything, and a capture that traced everything and
# dropped the raw log afterwards (`--no-keep-raw`, or a store pruned by
# hand). The first is a machine that could not capture; the second is a
# complete measurement missing only its timeline. `UX-156`'s rule -
# absence is stated, not implied - applied to the plane.
# `UX-362`: this sentence says what it owns and stops. It used to end
# "...no per-process detail **and no timeline**", and the timeline half
# was never Plane 2's to claim: `bga timeline` renders from the wrapped
# BuildStream log, and a Plane 1 capture with no Plane 2 has a timeline,
# a working Perfetto button and an inlined trace. `UX-358`'s fixture is
# exactly that run, and the page carried the button and this denial at
# the same time for two rounds. Whether there is a timeline is
# `run.has_timeline`, which the page reads and the handoff acts on.
NOT_CAPTURED = (
    "Plane 2 was not captured for this run, so there is no "
    "per-process detail. `bga snapshot -- bst build TARGET` "
    "captures both planes."
)
NOT_ATTACHED = "Plane 2 not attached to this run"
NOT_JOINED = " It was not joined here: "
NATIVE_REPORT_NOT_ATTACHED = NOT_ATTACHED + ": a report exists at {report}; `{command}` joins them."
CAPTURED_NO_RAW_LOG = (
    "Plane 2 was captured — its report is beside this run "
    "— but the raw trace log it was built from was not "
    "kept, so there is no timeline to render. `bga "
    "snapshot` keeps one by default; `--no-keep-raw` and a "
    "hand-pruned store are the two ways it goes missing."
)


DECLINED = (
    "Plane 2 was captured and this report was asked not to read it "
    "(`--no-plane2`), so every figure below is Plane 1 alone."
)

# The relative clause after "need Plane 2," in a sentence that names what Plane 1 alone cannot say.
WHY_NOT_CAPTURED = "which this run did not capture"
WHY_TOO_LARGE = "which is too large to join here"
WHY_DECLINED = "which this report was asked not to read"


def why_absent(absence: Optional[str]) -> str:
    """The clause for a `plane2_absence` sentence: `--no-plane2`, else not captured."""
    return WHY_DECLINED if absence == DECLINED else WHY_NOT_CAPTURED


#: `UX-726`: the fourth state, which `UX-685`'s seed-2 walk met and no
#: sentence covered. A report that exists and recorded nothing is not
#: "no absence" - the reader who asked for Plane 1 alone gets it, and
#: the reader whose hook failed to attach gets the same file.
CAPTURED_EMPTY = (
    "Plane 2 was captured and recorded no process at all, so "
    "there is no per-process detail. That is what every "
    "`bga snapshot` flag that reads like \"off\" produces — "
    "`--no-inject`, `--no-trace-opens`, `--trace-spine=off` — "
    "and it is also what a hook that failed to attach looks "
    "like. `bga wrap` then `bga extract` captures Plane 1 "
    "alone on purpose."
)


#: `UX-2851`: the commonest way a report is empty, and no flag or hook is to blame.
NOTHING_BUILT = (
    "Everything was cached, so nothing was built in this run and Plane 2 had no process to record. "
    "It records the next build that builds something."
)


#: UX-1999: how a report of another build is told, wherever it is refused.
OTHER_BUILD = "The Plane 2 report shares no element with this run"


#: ... and one whose names match only without their junction.
SHORT_NAMES = "The Plane 2 report names no element as this run does"


def other_build(native_report: dict, elements) -> Optional[str]:
    """UX-1999: why the report is not this run's, or None: it traced elements, and none of them is in `elements`.

    A junctioned element can be known by its short name on one side, so names meet on their last component.
    """
    if (native_report.get("element_attribution") or {}).get("reliable") is False:
        return None  # its names are not elements, which says nothing about the build
    rows = native_report.get("by_element")
    traced = sorted(name for name in rows if name.endswith(".bst")) if isinstance(rows, dict) else []
    known = {uid.rsplit(":", 1)[-1] for uid in elements}
    if not traced or not known or any(name.rsplit(":", 1)[-1] in known for name in traced):
        return None
    named = ", ".join(traced[:3]) + (f" and {len(traced) - 3} more" if len(traced) > 3 else "")
    return f"{OTHER_BUILD}: it traced {named}. It is from a different build, or its names are not elements."


def short_names(native_report: dict, elements) -> Optional[str]:
    """UX-1999: why a report of this run joins none of it: it names junctioned elements without their junction."""
    rows = native_report.get("by_element")
    traced = sorted(name for name in rows if name.endswith(".bst")) if isinstance(rows, dict) else []
    known = set(elements)
    if not traced or not known or any(name in known for name in traced):
        return None
    return (
        f"{SHORT_NAMES}: {', '.join(traced[:3])}{f' and {len(traced) - 3} more' if len(traced) > 3 else ''}. "
        "They match its elements only without the junction that reaches them."
    )


def read_report(path) -> dict:
    """The report at `path`; `OSError` or `ValueError`, in words, where it is not one (UX-2907)."""
    with open(path, encoding="utf-8") as handle:
        report = json.load(handle)
    if not isinstance(report, dict):
        raise ValueError(f"it holds a JSON {type(report).__name__}, not a report object")
    return report


def not_attached(run_dir: str, report: str, why: Optional[str] = None) -> str:
    joins = command_line(['bga', 'correlate', run_dir, report])
    said = NATIVE_REPORT_NOT_ATTACHED.format(report=report, command=joins)
    return f"{said}{NOT_JOINED}{why}." if why else said


#: UX-1680: an element's processes run inside its BUILD task. How far past it their span may read, on two clocks,
#: and how much of it may pass before the first and after the last of them: a share of a long one, to a cap. 22 captures:
#: 0.51 s, and 7.6 s, or 0.9% and 17.3 s at most.
#: An element that ran longer than `UNTRACED_S` and has no time in the report is missing from it.
TASK_SLACK_S = 1.0
TASK_REST_S = 10.0
TASK_REST_SHARE = 0.01
TASK_REST_CAP_S = 20.0
UNTRACED_S = 5.0


def _last_name(uid: str) -> str:
    return uid.rsplit(":", 1)[-1]


def _build_seconds(run_dir: str) -> dict:
    """`{element: seconds}` of the run's BUILD tasks, first start to last end."""
    with open(os.path.join(run_dir, "trace.json"), encoding="utf-8") as handle:
        spans = json.load(handle)["spans"]
    windows: dict = {}
    for span in spans:
        uid, kind = span["task_key"].split("|")[:2]
        if kind == "BUILD":
            windows.setdefault(uid, []).append((span["ts_us"], span["ts_us"] + span["dur_us"]))
    return {
        name: (max(end for _s, end in rows) - min(start for start, _e in rows)) / 1e6 for name, rows in windows.items()
    }


@functools.lru_cache(maxsize=8)
def _why_another_run(run_dir: str, report: str, _stamps: tuple) -> Optional[str]:
    """UX-1680: why the report is not known to be this run's, or None. Cache keys cannot say: two runs of one commit share them."""
    try:
        return _another_run(read_report(report), _build_seconds(run_dir))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        return "the two could not be compared"


def _owners(traced: list, built: dict) -> dict:
    """`{name in the report: the run's elements it may be}`; a name without its junction may be each that ends in it."""
    named = set(traced)
    ends: dict = {}
    for uid in built:
        ends.setdefault(_last_name(uid), []).append(uid)
    return {
        name: [uid for uid in ends.get(name, []) if uid == name or uid not in named]
        if ":" not in name
        else [uid for uid in (name,) if uid in built]
        for name in traced
    }


def _another_run(native: dict, built: dict) -> Optional[str]:
    traced = sorted(name for name in native["by_element"] if name.endswith(".bst"))
    if not traced or (native.get("element_attribution") or {}).get("reliable") is False:
        return "it names no element to compare with this run"
    owners = _owners(traced, built)
    strangers = [name for name in traced if not owners[name]]
    if strangers:
        more = f" and {len(strangers) - 1} more" if len(strangers) > 1 else ""
        return f"it traced {strangers[0]}{more}, which this run did not build"
    shared = [name for name in traced if len(owners[name]) > 1]
    if shared:
        return f"its {shared[0]} may be any of {len(owners[shared[0]])} elements of this run"
    timed = [
        (owners[row["element"]][0], built[owners[row["element"]][0]], row["element_span_s"])
        for row in native.get("per_element_parallelism") or []
        if row.get("element_span_s") and row["element"] in owners
    ]
    if not timed:
        return "it holds no element's time to compare with this run"
    for name, task, span in timed:
        if not -TASK_SLACK_S <= task - span <= max(TASK_REST_S, min(TASK_REST_CAP_S, TASK_REST_SHARE * task)):
            return f"its {name} ran for {duration(span * 1e6)} and this run's for {duration(task * 1e6)}, so it is from another run"
    # `by_element` also names an element whose processes never ended, with no time to compare
    known = {name for name, _task, _span in timed}
    untraced = {name: task for name, task in built.items() if name not in known and task > UNTRACED_S}
    if untraced:
        name = max(untraced, key=lambda n: untraced[n])
        return f"it holds no time of {name}, which this run built for {duration(untraced[name] * 1e6)}"
    return None


def published_report(run_dir: str) -> tuple:
    """`(path, why)`: the `native-report.json` a published capture keeps, and why it is not known to be this run's.

    One over the bound is not read, so it is not known either.
    """
    from . import run_store

    run_dir = os.path.abspath(run_dir)
    path = run_store.nearby_native_report(run_dir)
    if path is None:
        return None, None
    try:
        report, trace = os.stat(path), os.stat(os.path.join(run_dir, "trace.json"))
    except OSError:
        return path, "the two could not be compared"
    if report.st_size > VIEW_MAX_BYTES:
        return (
            path,
            f"it is {run_store.human_bytes(report.st_size)}, over the {run_store.human_bytes(VIEW_MAX_BYTES)} read here",
        )
    stamps = tuple((s.st_ino, s.st_ctime_ns, s.st_size) for s in (report, trace))
    return path, _why_another_run(run_dir, path, stamps)


def absence(run_dir: str, declined: bool = False):
    """Which absence this run has, as a sentence, or `None` for none.

    Three states and not two, and the split is the whole item: a reader
    given "no timeline" cannot tell a machine that never captured Plane
    2 from a complete capture whose raw log was dropped, and those are a
    broken machine and a fine measurement respectively.

    It asks the filesystem itself rather than taking a caller's
    boolean - the terminal, the page and the export all call this, and a
    parameter is a way for the three to disagree again.
    """
    from . import run_store

    run_dir = os.path.abspath(run_dir)
    report = run_store.sibling_plane2(run_dir)
    if report is None:
        report, why = published_report(run_dir)
        if report is None:
            return NOT_CAPTURED
        if why:
            return not_attached(run_dir, report, why)
    if declined:
        return DECLINED
    if run_store.sibling_raw_log(run_dir) is None:
        return CAPTURED_NO_RAW_LOG
    # `UX-726`: last, because the three above are about what is *beside*
    # the run and this one is about what is *in* the report.
    if _recorded_nothing(report):
        return NOTHING_BUILT if run_store.built_nothing(run_dir) else CAPTURED_EMPTY
    return None


def _recorded_nothing(path):
    """Whether a Plane 2 report counted no process at all.

    A missing or unreadable file is not this state - `absence` has
    already ruled the file present, so a read that fails is a corrupt
    report and not an empty one, and saying "recorded nothing" about it
    would be a guess.
    """
    if not path:
        return False
    try:
        return read_report(path).get("process_count") == 0
    except (OSError, ValueError):
        return False


def attachable(run_dir: str, stored: bool = False):
    """`(path, refusal)` for the Plane 2 report beside a run directory.

    `UX-329`: one discovery function, three callers. `bga correlate` and
    `bga view` both found the sibling and attached it; `bga analyze`
    required `--plane2` and hinted at nothing - so on a snapshot holding
    a Plane 2 report, `bga analyze @last` published
    `plane2_coverage: null` while `bga view @last` on the same alias
    published it in full, against `bga view --help`'s own promise that
    "the viewer and the terminal can never disagree about what a run
    says".

    `path` is the report to attach, or `None`. `refusal` is the sentence for a
    report over the size bound, said rather than done quietly (`UX-194`);
    `stored` words it for a Plane 1 analysis already stored (`UX-1389`).
    """
    from . import run_store

    path = run_store.sibling_plane2(os.path.abspath(run_dir))
    if path is None:
        published, why = published_report(run_dir)  # UX-1680: `absence` says why it is not used
        return (None if why else published), None
    try:
        size = os.path.getsize(path)
    except OSError:
        return None, None
    if size <= VIEW_MAX_BYTES:
        return path, None
    return None, (
        f"Plane 2 is {run_store.human_bytes(size)} and this run's "
        f"{'stored analysis was made without it' if stored else 'capture published no analysis'}, "
        f"so the report is rendered from Plane 1 alone — parsing it "
        f"here costs about {run_store.human_bytes(int(size * 2.9))} of memory. "
        f"`bga snapshot -- bst build TARGET` publishes an analysis "
        f"that carries both planes."
    )


# `UX-894`: the denominator a per-element parallelism ratio divided by.
# Two numbers that can disagree are two fields, so the ratio says which
# one it used rather than leaving a reader to infer it.
GRAPH_DENOMINATOR = "graph"

#: What an element achieved that it was never granted. `core.bst` on
#: `tests/fixtures/macro_micro` is `notparallel`, ran two overlapping
#: work processes, and scored 2.0 against a width of one - a fact about
#: the sandbox, not a parallelism score, so it is a finding and the
#: ratio is held at 1.0.
OVERLAP_FINDING = "overlap_exceeds_granted_width"
PINNED_FINDING = "pinned_to_one_job"
#: An argv `-j1` on a row no graph element answers for: the width is unknown, so it is not called pinned.
WIDTH_UNKNOWN_FINDING = "granted_width_unknown"
WIDTH_FINDINGS = (OVERLAP_FINDING, PINNED_FINDING, WIDTH_UNKNOWN_FINDING)
_ARGV_PINS = (PINNED_FINDING, WIDTH_UNKNOWN_FINDING)


def run_wide_findings(rows) -> dict[str, int]:
    """Finding id -> traced elements, for each id every traced element carries (UX-1366).

    `rows` is `per_element_parallelism`. Traced is an element that ran work processes and was scored
    against a graph width; fewer than two say nothing about the run."""
    traced = [row for row in rows or [] if (row.get("peak_work_concurrency") or 0) > 0 and row.get("jobs_denominator")]
    if len(traced) < 2:
        return {}
    shared = set.intersection(*(set(row.get("findings") or []) for row in traced))
    return {finding: len(traced) for finding in sorted(shared)}


def drop_run_wide(rows, wide) -> None:
    """Remove the ids in `wide` from each join row's `native_findings`: the run-wide finding says them once."""
    for row in rows:
        row["native_findings"] = [f for f in row.get("native_findings") or [] if f not in wide]


def resolved_widths(graph_path: str) -> dict[str, int]:
    """Element uid -> the native width BuildStream resolved for it.

    `UX-377` put `max_jobs` and `notparallel` in `graph.json` per
    element, because `--max-jobs` reaches a command line on exactly one
    of its three routes. `notparallel` is a width of one and not a
    missing value; an element with neither is absent here, and an
    absent element gets no ratio rather than a ratio of one.

    `{}` on any failure - best-effort, the posture every other
    cross-document read in this module takes.
    """
    try:
        with open(graph_path, encoding="utf-8") as handle:
            graph = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    widths: dict[str, int] = {}
    for element in graph.get("elements") or []:
        uid = element.get("uid")
        if not uid:
            continue
        width = 1 if element.get("notparallel") else element.get("max_jobs")
        if width is not None:
            widths[uid] = int(width)
    return widths


def width_lookup(widths: dict[str, int], native_report: dict):
    """Row name -> resolved width: by uid, else by the one uid whose basename is `<name>.bst`.

    UX-1366: under a `build-root` override an uncorrelated sandbox keeps its `--dir`'s last segment
    (`libsepol` for `bootstrap/libsepol.bst`); a basename two uids share, and the tracer's own
    non-element buckets, answer nothing."""
    stems: dict[str, Optional[str]] = {}
    for uid in widths:
        stem = uid.rsplit("/", 1)[-1].removesuffix(".bst")
        stems[stem] = None if stem in stems else uid
    buckets = {"unknown", (native_report.get("element_attribution") or {}).get("unresolved_bucket")}

    def lookup(name: Optional[str]) -> Optional[int]:
        if name in widths:
            return widths[name]
        uid = None if name in buckets else stems.get(name or "")
        return widths[uid] if uid else None

    return lookup


def apply_resolved_widths(native_report: dict, widths: dict[str, int]) -> int:
    """Score each element against the width it was granted. Rows filled.

    `UX-894`: `requested_jobs` is `-j(\\d+)` over the argv of `make`,
    `gmake` and `ninja` - a per-invocation flag, so the published ratio
    could exceed 1.0 on an element BuildStream declared `notparallel`.
    The recipe's own request stays published, because that is what a
    recipe author edits; the ratio divides by the resolved width, and
    `jobs_denominator` names which.

    Idempotent, so a capture that carried no `graph.json` when its
    report was written is corrected the first time one is in hand.
    """
    filled = 0
    entries = native_report.get("per_element_parallelism") or []
    lookup = width_lookup(widths, native_report)
    widest = max((lookup(entry.get("element")) or 0 for entry in entries), default=0)
    for entry in entries:
        width = lookup(entry.get("element"))
        entry["resolved_jobs"] = width
        was = entry.get("findings") or []
        findings = [f for f in was if f not in WIDTH_FINDINGS]
        if width is None:
            entry["jobs_denominator"] = None
            entry["achieved_vs_requested"] = None
            # UX-1366: the capture's pin is an argv `-j1`; where the graph grants widths but not this row's, it is unknown.
            if widths:
                entry["findings"] = findings + ([WIDTH_UNKNOWN_FINDING] if set(was) & set(_ARGV_PINS) else [])
            continue
        filled += 1
        entry["jobs_denominator"] = GRAPH_DENOMINATOR
        peak = entry.get("peak_work_concurrency") or 0
        # UX-1138: pinned is the resolved width, not an argv `-j1` - autotools' install step writes one.
        if width == 1 and widest > 1:
            findings.append(PINNED_FINDING)
        if width > 0 and peak > width:
            findings.append(OVERLAP_FINDING)
        entry["findings"] = findings
        # Held at 1.0: overlap never granted is the finding above, not a score of 2.0 at width one (`UX-894`).
        entry["achieved_vs_requested"] = min(1.0, peak / width) if width > 0 else None
    return filled


def binary_totals(native_report: Optional[dict]) -> list[dict]:
    """`UX-1247`: one row per binary - CPU, wall, calls, elements - ranked by CPU.

    CPU and wall are the sums of `binary_cost`'s (element, binary) pairs and
    calls the capture's whole-run `by_binary`. A report whose elements carry
    only the two top-N rankings leaves `cpu_us`, `wall_us` and `elements`
    absent rather than partial, and ranks by calls. `UX-1275`: `blocked_us` sums the
    pairs' blocked time and `blocked_share` is it over the binary's wall; absent when no pair carries it.
    """
    report = native_report or {}
    costs = [
        cost for cost in (report.get("binary_cost") or {}).values() if isinstance(cost, dict) and cost.get("available")
    ]
    whole = all(cost.get("binaries") for cost in costs)
    summed: dict[str, dict] = {}
    for cost in costs if whole else ():
        for entry in cost["binaries"]:
            one = summed.setdefault(entry.get("binary"), {"cpu_us": 0, "wall_us": 0, "calls": 0, "elements": 0})
            one["cpu_us"] += entry.get("cpu_us") or 0
            one["wall_us"] += round((entry.get("wall_s") or 0) * 1_000_000)
            one["calls"] += entry.get("count") or 0
            one["elements"] += 1
            if entry.get("blocked_us") is not None:
                one["blocked_us"] = one.get("blocked_us", 0) + entry["blocked_us"]
    calls = dict(report.get("by_binary") or {}) or {name: one["calls"] for name, one in summed.items()}
    rows = []
    for name in sorted(set(calls) | set(summed)):
        row = {"binary": name, "calls": calls.get(name, 0)}
        if name in summed:
            one = summed[name]
            row.update(cpu_us=one["cpu_us"], wall_us=one["wall_us"], elements=one["elements"])
            if "blocked_us" in one:
                row["blocked_us"] = one["blocked_us"]
                if one["wall_us"]:
                    row["blocked_share"] = round(one["blocked_us"] / one["wall_us"], 3)
        rows.append(row)
    rows.sort(key=lambda row: (-row.get("cpu_us", -1), -row["calls"], row["binary"]))
    return rows
