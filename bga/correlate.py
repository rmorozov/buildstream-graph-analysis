"""UX-51: join Plane 1's "which elements matter" with Plane 2's "what
happened inside them".

The two planes have always been separate tools over separate artifacts,
and `docs/design/directions.md` named the seam between them as the
biggest remaining gap. This module closes it as an **explicit join**
rather than by merging the planes, on evidence measured before the
design was chosen:

- **One capture already produces both artifacts.** `UX-24`'s
  `bst_native_build_tracer.py run --wrapped-log` runs a single real
  `bst build` and emits a Plane 1 log and a Plane 2 report together, so a
  merged capture would buy nothing that is not already available.
- **The join key already exists on both sides and is exact.** Plane 1 is
  keyed by element UID; `UX-23` tags every traced process with its owning
  element. On a real dual capture of `examples/06`, 9 of 9 Plane 2
  elements matched Plane 1 UIDs with zero mismatches. The only Plane 1
  elements absent from Plane 2 were `all.bst` (a `stack`) and
  `toolchain.bst` (an `import`) - elements that run no build commands, so
  their absence is correct rather than a join failure.
- **The horizons genuinely cannot be merged.** `docs/design/architecture.md`
  argues this at length: Plane 2's timeline is one level down inside a
  single element's sandbox and shares no horizon with an element-level
  trace, so attribution cannot be reconciled across them even in
  principle. Anything that looked like a merge would be a join wearing a
  misleading name.

So the contract between the planes is one string - the element UID - and
this module is a third consumer that reads two finished artifacts and
neither plane knows about. That keeps each plane independently
improvable, which is the whole point of leaving it thin.

What the join produces is the thing neither plane can say alone: not
"`core.bst` is 24% of your critical path" (Plane 1) and not "`core.bst`
runs at 0.87 cores busy" (Plane 2), but **"the element that dominates
your critical path is not compute-bound, so fix how it is built, not what
it builds"**.
"""

import collections
import math
import re
from dataclasses import dataclass, field
from typing import Optional

from . import element_scaling, hostinfo, schemas, sweep_curve
from . import plane2 as plane2_shape
from . import shown as qty
from .findings import SEVERITY_HIGH, SEVERITY_INFO, SEVERITY_MEDIUM
from .floors.capacity import compute_default_capacities
from .floors.cpu import BST_MAX_JOBS_CEILING, compute_cpu_floor
from .plural import named_some
from .plural import plural as _count
from .units import GIB, US_PER_S, kb_to_bytes, mb_to_bytes, s_to_us

# An element is "not compute-bound" below this many cores busy. One core
# means a build that never overlapped any work with anything - the
# `notparallel` signature - and real parallel elements in the reference
# capture sit at 1.6-2.1, so the gap between the two populations is wide
# and this sits in it rather than being tuned to either.
_COMPUTE_BOUND_CORES = 1.25
# UX-4161: from here to the line above an element kept about one core busy: as far under one core as that line is over it.
_ONE_CORE_BUSY = 1 / _COMPUTE_BOUND_CORES

# UX-1358: above this share of its sampled time at or under one core busy, an element is not "already
# compute-bound" whatever its mean - on fdsdk `bootstrap/gcc.bst` spent 405.6 s of 40.2 min in one autoreconf loop.
_SERIAL_SHARE_LINE = 0.15
# UX-1402: microseconds of serial stretch over which an element is not "already compute-bound" whatever its share -
# fdsdk bootstrap/gcc.bst ran 292 s serial, 13.9% of its sampled span.
_SERIAL_MINUTES_LINE = 120 * US_PER_S
# UX-1397: over this share of its span starved by siblings (host idle under one core, below its own uncontended rate),
# or for a report without starved time, overlapped by sibling builds, an element is not "already compute-bound".
_STARVED_SHARE_LINE = 0.15
# UX-1397 review: a starved part under the page's 1 ms resolution is rounding between two sums, not a reading.
_STARVED_PART_FLOOR_US = 1_000
# UX-1397: how many overlapping Plane 1 builds a starved line names.
_SIBLINGS_SHOWN = 3
# UX-1358: why a join row has no serial share, when its native report has no sampled serial fields at all.
_SERIAL_NOT_MEASURED = "the native report has no sampled serial time"

# How much of the *build* fixing an element must be worth before the join
# calls it out. Below this, a native-build finding is real but is not
# what to do next.
#
# `UX-71`: this used to read `sensitivity.top_opportunities`, whose score
# is `min(duration, next_binding_gap) / makespan` - a correct upper bound
# and a useless ranking, because the cap is a constant over exactly the
# population being ranked. On a real `freedesktop-sdk` capture all five
# candidates scored an identical 0.0316, so the order was decided by
# element name and this gate never opened for anything. The quantity is
# now `UX-70`'s realizable saving: what the build would actually lose if
# this element became instant.
_REALIZABLE_SAVING_SHARE = 0.05

# UX-72: one binary holding more than half an element's measured CPU is
# a majority, not a tuned threshold - it says "this element is a <binary>
# problem" and points at a different day's work from every other finding
# the join makes.
_DOMINANT_BINARY_SHARE = 0.5

# UX-72: a single process peaking above this much resident memory is
# where concurrent builders start to matter on an ordinary CI runner -
# round 9's host had 16 GB across 4 builders, so 4 GB each.
_PEAK_RSS_NOTABLE_BYTES = GIB

# UX-1134: jobs' worth of memory the advice's fit keeps free; equal to
# `tools.jobserver.memory.MEMORY_RESERVE_JOBS`, the gate's copy.
MEMORY_RESERVE_JOBS = 1

#: `UX-341`: Plane 2's record names its durations in seconds and is an
#: input with its own conventions. Every one it hands over is republished
#: in this document, so the rename happens once, here, rather than in
#: each of the six readers that used to divide by `1e6` beside it.
_SECONDS_FIELDS = ("wall_s", "total_duration_s", "max_element_duration_s")


def _durations_in_us(record: dict) -> dict:
    """A Plane 2 sub-record with its `_s` durations as `_us`."""
    if not isinstance(record, dict):
        return record
    out = {k: v for k, v in record.items() if k not in _SECONDS_FIELDS}
    for name in _SECONDS_FIELDS:
        if name in record:
            out[f"{name[:-2]}_us"] = s_to_us(record[name])
    return out


def _other_element_count(redundancy: dict) -> int:
    """How many elements besides this one run the same operation.

    `UX-384` removed the `elements` list from a redundancy finding -
    with the row cap in place it was the one term still `O(elements)`,
    78% of the section at 40 elements and 99% at 1,200 - and this was
    its only reader in the repository, which used it for `len()` alone.
    The row is keyed by `worst_element`, so that length is exactly
    `element_count - 1`.

    The list is still read when a report carries it and no count: a
    store is full of captures written before `UX-375` added the count,
    and this sentence has to say the same thing about them.
    """
    count = redundancy.get("element_count")
    if not isinstance(count, int):
        count = len(redundancy.get("elements") or ())
    return max(count - 1, 0)


# UX-72: a redundant operation is worth naming in an element's row only
# when it is a real fraction of what fixing that element is worth at all.
# On the real capture `cmake-stage1` pays 2.2s for a shared `rm -rf`
# against 1569.8s of realizable saving - true, and noise in that row,
# while `doxygen` paying 20.4s of its 513.5s for a shared `m4` is not.
# The 1% floor is `UX-65`'s own "below this is rounding" bar.
_REDUNDANCY_NOTABLE_SHARE = 0.01
# Backstop for an element whose saving was never evaluated: a finding
# worth under a second is not a next action however it is measured.
_REDUNDANCY_NOTABLE_S = 1.0

# UX-89: the same bar, applied to the single-process serialization rule,
# which had none. `ar` and `ranlib` are single processes by construction,
# so on `examples/06` every one of the six libs and `app.bst` earned an
# identical "`ranlib` is a SINGLE process holding 0.1s of wall time - a
# serialization point no job count can help" line. A tenth of a second
# inside a two-second element is how `ar` works, not a finding.
#
# `UX-72`'s materiality bar is relative, and the absolute backstop is
# what actually removes this case: a serialization point worth under a
# second is not a next action at any scale, and on a large element the
# 1% share raises the bar further rather than lowering it.
_SERIALIZATION_NOTABLE_SHARE = _REDUNDANCY_NOTABLE_SHARE
_SERIALIZATION_NOTABLE_S = 1.0

_LOOKS_THE_SAME = "a dependency needed only at run time, or read only by a short static program, looks identical here"

# UX-72: evidence classes, strongest first. A measured 81%-of-CPU binary
# and an explicitly hedged dependency candidate must not print as two
# identically-weighted bullets - round 9's join printed eight rows that
# were all the second kind.
#
# UX-75: each class carries a stable id and a severity, so a consumer
# acts on `id` rather than on a substring of the prose, and so the rank
# that orders the text is the same fact the JSON publishes.
_EVIDENCE_PARALLELISM = 1
_EVIDENCE_CPU_CONCENTRATION = 2
_EVIDENCE_SERIALIZATION = 3
_EVIDENCE_MEMORY = 4
_EVIDENCE_REDUNDANCY = 5
_EVIDENCE_DECLARED_VS_USED = 6
_EVIDENCE_NOT_HOST_BOUND = 7

_EVIDENCE_SEVERITY = {
    _EVIDENCE_PARALLELISM: SEVERITY_HIGH,
    _EVIDENCE_CPU_CONCENTRATION: SEVERITY_HIGH,
    _EVIDENCE_SERIALIZATION: SEVERITY_HIGH,
    _EVIDENCE_MEMORY: SEVERITY_MEDIUM,
    _EVIDENCE_REDUNDANCY: SEVERITY_MEDIUM,
    # UX-68: the producer's own words are "this is evidence, not a
    # verdict". Its severity says the same thing in a field a machine can
    # read.
    _EVIDENCE_DECLARED_VS_USED: SEVERITY_INFO,
    # UX-1572: a negative result - the host was not what bound it.
    _EVIDENCE_NOT_HOST_BOUND: SEVERITY_INFO,
}

# A finding below the gate above still earns a line when Plane 2 says the
# fix is cheap and specific - an element running at ~1 core busy is a job
# count, not a rewrite. `UX-65`'s own floor: below 1% of wall clock is
# rounding, not an opportunity, so that is where this stops too.
_CHEAP_WIN_FLOOR = 0.01

# UX-1359: a chain element worth this share of the build, busy on under this share of the
# cores it was granted, gets one line naming both - fdsdk's openssl (4.4%, 1.49 of 4) was silent.
_WIDTH_UNUSED_SAVING_SHARE = 0.005
_WIDTH_UNUSED_SHARE = 0.5

# How many elements the text report names before overflowing to JSON.
_SHOWN_MAX = 8


def width_unused(on_critical_path, saving_share, cores_busy, granted) -> bool:
    """UX-1359's rule: on the chain, worth `_WIDTH_UNUSED_SAVING_SHARE`, under `_WIDTH_UNUSED_SHARE` of its width."""
    return bool(
        on_critical_path
        and saving_share is not None
        and saving_share >= _WIDTH_UNUSED_SAVING_SHARE
        and cores_busy is not None
        and granted
        and cores_busy < granted * _WIDTH_UNUSED_SHARE
    )


def impact_text(share, saving_us, saving_share, slots_rank=False) -> str:
    """What an element is on the chain and what fixing it is worth; where slots set the wall, what the path loses."""
    parts = []
    if share is not None:
        parts.append(f"holds {qty.share(share)} of the critical path")
    if slots_rank and saving_us:
        parts.append(f"fixing it shortens the path by up to {qty.duration(saving_us)}")
    elif saving_share is not None and saving_us:
        parts.append(f"fixing it is worth up to {qty.duration(saving_us)} ({qty.share(saving_share)} of the build)")
    return " and ".join(parts) if parts else "on the critical path"


def width_unused_text(impact, cores_busy, granted) -> str:
    """The one line, both readings named; `bga analyze`'s finding quotes it per element."""
    return (
        f"{impact}, but kept {cores_busy:.2f} of its {granted} granted cores busy "
        f"({qty.share(cores_busy / granted)}) — look at how it is built before what it builds"
    )


@dataclass
class ElementJoin:
    """One element, seen from both planes."""

    element: str
    # Whether Plane 1's declared graph knows this element at all. False
    # means Plane 2 produced a name that looks like an element and is
    # not one (`UX-66`), so nothing may be recommended for it.
    declared: bool = True
    # Plane 1
    on_critical_path: bool = False
    critical_path_share: Optional[float] = None
    potential_saving_us: int = 0
    # UX-71: `potential_saving_us` as a share of the whole build - the
    # quantity the recommendations are gated on. Kept beside the path
    # share rather than replacing it: "what this chain is made of" and
    # "what changing it is worth" are different facts and the report says
    # both.
    saving_share: Optional[float] = None
    blast_radius: Optional[int] = None
    # Plane 2
    cores_busy: Optional[float] = None
    cpu_coverage: Optional[float] = None
    # `UX-383`: the CPU an element actually burned, beside the ratio.
    cpu_us: Optional[int] = None
    fuse_cpu_us: Optional[int] = None  # UX-2440: its view's buildbox-fuse, outside its process tree
    runq_us: Optional[int] = None  # UX-2570: ready to run with no core free
    runq_cpu_us: Optional[int] = None
    runq_measured: Optional[int] = None
    runq_unmeasured: Optional[int] = None
    # `UX-383`: `UX-379`'s pressure counters, summed per element - the
    # opposite of `peak_rss_bytes` below, which is a maximum.
    read_bytes: Optional[int] = None
    written_bytes: Optional[int] = None
    major_faults: Optional[int] = None
    involuntary_switches: Optional[int] = None
    requested_jobs: Optional[int] = None
    # `UX-894`: the width BuildStream granted, and which of the two the
    # ratio beside them divided by.
    resolved_jobs: Optional[int] = None
    jobs_denominator: Optional[str] = None
    native_findings: list[str] = field(default_factory=list)
    unused_dependencies: list[str] = field(default_factory=list)
    # `UX-681`: what "3 unused" is 3 *of*. The denominator is the
    # dependencies Plane 2 could assess - `used` plus
    # `unused_candidates` - and not the element's declared edge count,
    # which would silently score an uncovered dependency as unread.
    assessed_dependencies: Optional[int] = None
    dependency_read_share: Optional[float] = None
    # UX-72: the measurements the join used to read past. Each is
    # produced per element and was published to JSON for rounds without
    # ever reaching the command the workflow ends on.
    dominant_binary: Optional[dict] = None
    serial_binary: Optional[dict] = None
    # UX-1358: sampled wall time at or under one core busy, its share, and who held it - or `known` false and why.
    serial_stretch: Optional[dict] = None
    # UX-1397: sampled time starved by sibling builds, and the Plane 1 builds overlapping this one.
    starved: Optional[dict] = None
    siblings: Optional[dict] = None
    peak_rss_bytes: Optional[int] = None
    worst_redundancy: Optional[dict] = None
    redundancy_count: int = 0
    aggregating_dependencies: list[str] = field(default_factory=list)
    # Synthesis
    recommendations: list[str] = field(default_factory=list)


def _plane1_view(analysis: dict) -> tuple[dict[str, dict], str]:
    """Per-element Plane 1 facts, keyed by element UID.

    Returns the view and the name of the metric its `potential_saving_us`
    came from, because a reader who is handed a ranking is entitled to
    know what it was ranked on - and because the two available metrics
    are not equivalent (`UX-71`).
    """
    sensitivity = analysis.get("sensitivity") or {}
    critical_path = list(schemas.critical_path_uids(analysis))
    critical_path_us = sensitivity.get("critical_path_us") or 0
    total_us = analysis.get("total_duration_us") or 0

    view: dict[str, dict] = {}
    # `UX-382`: this and `blast_radius` below are the join's two
    # denormalised Plane 1 facts - the same values `elements.*` already
    # carries, copied onto the row so the join table can sort on them.
    # `schemas.ELEMENT_PLACEMENT_RULE` states the rule and names both;
    # `tests/unit/test_one_element_one_record.py` holds each equal to
    # the map it came from, which is what keeps a second derivation
    # here from quietly disagreeing with the analyzer's.
    for element in critical_path:
        view.setdefault(element, {})["on_critical_path"] = True

    # UX-70's per-element simulation, published on every critical-path
    # entry. Share of the path comes from here too: it is the same
    # quantity `bga analyze` prints, rather than the capped proxy, so the
    # two commands cannot describe the same element differently.
    detail = analysis.get("critical_path_detail") or []
    realizable: dict[str, int] = {}
    for entry in detail:
        element = entry.get("element_uid")
        if not element:
            continue
        record = view.setdefault(element, {})
        if entry.get("share_of_path") is not None:
            record["critical_path_share"] = entry["share_of_path"]
        saving = entry.get("realizable_saving_us")
        if saving is not None:
            realizable[element] = int(saving)

    if realizable:
        metric = "realizable_saving_us"
        for element, saving in realizable.items():
            record = view.setdefault(element, {})
            record["potential_saving_us"] = saving
            record["saving_share"] = (saving / total_us) if total_us else None
    else:
        # An artifact analysed by a `bga` older than UX-70 carries no
        # simulation. Fall back to the capped proxy rather than refusing
        # to join - degraded, not broken - and say which one was used.
        metric = "sensitivity_score"
        for entry in sensitivity.get("top_opportunities") or []:
            # `UX-343`: `{element_uid, sensitivity, saving_us}`.
            # `sensitivity` is the fraction of the finish this element
            # could remove (UX-44).
            if isinstance(entry, dict):
                element, score = entry["element_uid"], entry["sensitivity"]
            else:
                # A run captured before the producer matched its own
                # declared columns holds `(key, score, impact)`, and a
                # store outlives a release.
                element, score = entry[0], entry[1]
            record = view.setdefault(element, {})
            record.setdefault("critical_path_share", score)
            record["potential_saving_us"] = int(score * critical_path_us)
            record["saving_share"] = score

    # The map is the authority, read here rather than recomputed - see
    # the note on `on_critical_path` above.
    blast = (analysis.get("elements") or {}).get("blast_radius") or {}
    for element, value in blast.items():
        count = value.get("rebuild_count") if isinstance(value, dict) else value
        if count is not None:
            view.setdefault(element, {})["blast_radius"] = count

    return view, metric


def _declared_elements(analysis: dict) -> set:
    """Every element UID Plane 1 knows about, from the declared graph.

    `UX-66` required that "a bucket name that is not a declared element
    uid never enters a join, even if it ends in `.bst`" - because round 7
    measured `flit_core` and `expat` arriving as bwrap `--dir` segments
    where neither is an element. The producer's own check is the
    syntactic one (`assess_element_attribution`: a name ends in `.bst`),
    which is all Plane 2 can do on its own; the *declared graph* is a
    Plane 1 fact, so this is the only place the stronger check can be
    made.

    Built from the per-element signals rather than from the critical path
    alone: a real element that is off the path and has no blast radius
    still belongs to the graph, and refusing it would be a worse error
    than the one being fixed. An analysis carrying none of these signals
    yields an empty set, and the caller then skips the check rather than
    rejecting everything.
    """
    elements = analysis.get("elements") or {}
    known: set = set()
    for key in ("slack", "downstream_count", "blast_radius", "criticality_probability"):
        value = elements.get(key)
        if isinstance(value, dict):
            known |= set(value)
    known |= set(schemas.critical_path_uids(analysis))
    for entry in analysis.get("critical_path_detail") or []:
        uid = entry.get("element_uid")
        if uid:
            known.add(uid)
    return known


_MIN_RATIO_SPAN_S = 0.001


def _serial_stretch_view(entry: dict) -> dict:
    """UX-1358: one `per_element_parallelism` row's sampled serial fields, as the join carries them."""
    stretch = {
        "known": False,
        "sampled_us": s_to_us(entry.get("cpu_sampled_s") or 0.0),
        "contended_us": s_to_us(entry.get("cpu_contended_s") or 0.0),
        "span_us": s_to_us(entry.get("element_span_s") or 0.0),
        "cores_line": entry.get("serial_cores_line"),
        "observed_process_concurrency": entry.get("observed_process_concurrency_in_serial"),
    }
    if entry.get("serial_unknown") or entry.get("serial_wall_s") is None:
        return stretch | {"reason": entry.get("serial_unknown") or "no CPU samples for this element"}
    return stretch | {
        "known": True,
        "wall_us": s_to_us(entry["serial_wall_s"]),
        "share": entry.get("serial_share"),
        # UX-1577: absent from a report written before the producer measured it - the -j1 cause then goes unnamed.
        "jobs_one_us": s_to_us(entry.get("serial_wall_under_jobs_one_s")),
        "owners": [
            {"signature": owner["signature"], "wall_us": s_to_us(owner["wall_s"])}
            for owner in entry.get("serial_owners") or []
        ],
    }


def _starved_view(entry: dict) -> dict:
    """UX-1397: one `per_element_parallelism` row's starved-time fields, as the join carries them."""
    if entry.get("starved_unknown") or entry.get("starved_wall_s") is None:
        return {"known": False, "reason": entry.get("starved_unknown") or "no CPU samples for this element"}
    return {
        "known": True,
        "wall_us": s_to_us(entry["starved_wall_s"]),
        "lost_us": s_to_us(entry.get("starved_lost_s") or 0.0),
        "uncontended_cores": entry.get("uncontended_cores"),
        # UX-1571 review: how the producer took that rate; absent from a report that took it with a host core free.
        "reference": entry.get("uncontended_reference"),
        "span_us": s_to_us(entry.get("element_span_s") or 0.0),
        # UX-1397 review: absent from a report that published only the aggregates - the cause is then unattributed.
        "sibling_wall_us": s_to_us(entry.get("starved_sibling_wall_s")),
        "sibling_lost_us": s_to_us(entry.get("starved_sibling_lost_s")),
        "unattributed_wall_us": s_to_us(entry.get("starved_unattributed_wall_s")) or 0,
        "unattributed_lost_us": s_to_us(entry.get("starved_unattributed_lost_s")) or 0,
        "siblings": [
            {"element": sibling["element"], "wall_us": s_to_us(sibling["wall_s"])}
            for sibling in entry.get("starved_siblings") or []
        ],
    }


def _plane1_siblings(tasks, wanted: set) -> dict[str, dict]:
    """UX-1397: per wanted element, the other Plane 1 BUILD spans overlapping its own, longest first; none, absent."""
    from .ingest.models import TaskKind

    # Normalized tasks only: a raw `TaskSpan` carries no clamped start/finish.
    timed = [(getattr(t, "start_us", None), getattr(t, "finish_us", None), t) for t in tasks or ()]
    spans = sorted(
        (start, finish, t.task_key.element_uid)
        for start, finish, t in timed
        if t.task_key.task_kind == TaskKind.BUILD and start is not None and finish is not None and finish > start
    )
    out: dict[str, dict] = {}
    for lo, hi, uid in spans:
        if uid not in wanted:
            continue
        cuts = sorted((max(a, lo), min(b, hi), other) for a, b, other in spans if other != uid and a < hi and b > lo)
        if not cuts:
            continue
        by_other: collections.Counter = collections.Counter()
        union, reach = 0, lo
        for a, b, other in cuts:
            by_other[other] += b - a
            union += max(0, b - max(a, reach))
            reach = max(reach, b)
        ranked = sorted(by_other.items(), key=lambda kv: (-kv[1], kv[0]))[:_SIBLINGS_SHOWN]
        out[uid] = {
            "span_us": hi - lo,
            "overlap_us": union,
            "elements": [{"element": other, "overlap_us": us} for other, us in ranked],
        }
    return out


#: UX-2570: an element's wait for a core, the CPU of the same processes, and how many of its processes were measured.
_RUNQ_FIELDS = ("runq_us", "runq_cpu_us", "runq_measured", "runq_unmeasured")


def core_starved(row: dict) -> Optional[bool]:
    """Whether its measured processes waited for a core at least as long as they ran; `None` when most were unmeasured."""
    waited = row.get("runq_us")
    if waited is None or not plane2_shape.queue_is_known(row):
        return None
    return waited > 0 and waited >= (row.get("runq_cpu_us") or 0)


def sampled_starved(row: dict) -> bool:
    """UX-1397's sampled reading over its line: other work held the cores this element lacked."""
    return bool(_starved_summary(row.get("starved"), None))


def short_of_cores(row: dict) -> bool:
    """Either reading of a full host; every line about an element's own width or pin yields to it."""
    return bool(core_starved(row)) or sampled_starved(row)


def core_wait_text(runq_us: int, runq_cpu_us: int) -> str:
    """What a starved element waited, and what to change instead of its recipe."""
    return (
        f"its processes waited {qty.duration(runq_us)} for a free core beside {qty.duration(runq_cpu_us)} of CPU, "
        "so the host was full: it needs less CPU work or more cores, not another recipe"
    )


def _cores_busy(entry: dict) -> Optional[float]:
    """An element's CPU over its span: the report's own ratio, or by the kernel's count where that is more (UX-4464)."""
    ratio, span, ran = entry.get("cpu_per_wall_second"), entry.get("wall_span_s"), entry.get("cpu_us") or 0
    spent = plane2_shape.cpu_spent_us(entry)
    return spent / 1e6 / span if ratio is not None and span and spent > ran else ratio


def _add_cpu_view(view: dict[str, dict], cpu_time: dict) -> None:
    """Each element's CPU from `cpu_time`, its own processes' and its sandbox view's fuse."""
    for element, entry in (cpu_time.get("per_element") or {}).items():
        record = view.setdefault(element, {})
        # A ratio over a span shorter than the page's 1 ms resolution is not a measurement.
        span = entry.get("wall_span_s")
        long = span is None or span >= _MIN_RATIO_SPAN_S
        record["cores_busy"] = _cores_busy(entry) if long else None
        record.update(cpu_coverage=entry.get("coverage"), wall_span_us=s_to_us(span))
        # `UX-383`: the ratio reached the join and the quantity did not,
        # so "this element was CPU-bound" was answerable on the page and
        # "and it burned four minutes doing it" was not.
        if entry.get("cpu_us") is not None:
            record["cpu_us"] = plane2_shape.cpu_spent_us(entry)
        if entry.get("runq_measured"):
            record.update({name: entry.get(name) for name in _RUNQ_FIELDS})
    # UX-2440: its own map - an element with only static processes has no `per_element` entry above.
    for element, entry in ((cpu_time.get("sandbox_daemons") or {}).get("per_element") or {}).items():
        view.setdefault(element, {})["fuse_cpu_us"] = entry.get("fuse_cpu_us")


def _plane2_view(native_report: dict) -> dict[str, dict]:
    """Per-element Plane 2 facts, keyed by the same element UID."""
    view: dict[str, dict] = {}

    for entry in native_report.get("per_element_parallelism") or []:
        element = entry.get("element")
        if not element:
            continue
        view.setdefault(element, {}).update(
            {
                "requested_jobs": entry.get("requested_jobs"),
                # `UX-894`: and the width the element was granted,
                # which is what the ratio beside it divided by.
                "resolved_jobs": entry.get("resolved_jobs"),
                "jobs_denominator": entry.get("jobs_denominator"),
                "native_findings": list(entry.get("findings") or []),
            }
        )
        # UX-1358: absent from a report written before the producer sampled it.
        if "cpu_sampled_s" in entry:
            view[element]["serial_stretch"] = _serial_stretch_view(entry)
        # UX-1397: absent from a report written before the producer derived it.
        if "starved_wall_s" in entry:
            view[element]["starved"] = _starved_view(entry)

    _add_cpu_view(view, native_report.get("cpu_time") or {})

    # `UX-383`: `UX-379` measured what each element did to the disk, to
    # memory and to the run queue, and none of it reached a reader in a
    # browser. On the join row rather than in a table of its own, by
    # `UX-382`'s rule - an attribute that needs Plane 2 to exist is a
    # field here.
    #
    # **Summed, unlike `peak_rss_bytes` on the same row.** A block read
    # and a fault are events rather than levels, so two processes that
    # each read 100 MB did read 200 MB between them; a peak is the
    # opposite and adding two of them claims something the measurement
    # cannot support. Both rules are in the schema, on the fields
    # themselves, because that is where a reader about to add them
    # looks.
    pressure = native_report.get("resource_pressure") or {}
    for element, entry in (pressure.get("per_element") or {}).items():
        record = view.setdefault(element, {})
        for name in ("read_bytes", "written_bytes", "major_faults", "involuntary_switches"):
            if entry.get(name) is not None:
                record[name] = entry[name]

    declared = native_report.get("declared_vs_used") or {}
    for entry in declared.get("unused_candidates") or []:
        view.setdefault(entry["element"], {}).setdefault("unused_dependencies", []).append(entry["dependency"])
    # `UX-681`: the share, from the same two lists. An element Plane 2
    # reported as uncovered appears in neither, so it gets no share at
    # all rather than a 1.0 - "every edge was read" and "nobody looked"
    # are different claims, and the second is the common one.
    for name in ("used", "unused_candidates"):
        for entry in declared.get(name) or []:
            record = view.setdefault(entry["element"], {})
            record["assessed_dependencies"] = record.get("assessed_dependencies", 0) + 1
    for record in view.values():
        assessed = record.get("assessed_dependencies")
        if assessed:
            unread = len(record.get("unused_dependencies") or ())
            record["dependency_read_share"] = round(1 - unread / assessed, 3)
    # UX-72: `UX-68` filtered these out of the candidate list three
    # rounds ago and nothing has read them since - no renderer, no
    # consumer. Carried here so the join can say how much it set aside,
    # rather than leaving the filtered population visible only to someone
    # reading the raw JSON.
    for entry in declared.get("aggregating_dependencies") or []:
        view.setdefault(entry["element"], {}).setdefault("aggregating_dependencies", []).append(entry["dependency"])

    # UX-69: where an element's CPU actually went, and whether any of it
    # sat in a single unparallelisable process.
    for element, entry in (native_report.get("binary_cost") or {}).items():
        if not entry.get("available"):
            continue
        record = view.setdefault(element, {})
        by_cpu = entry.get("by_cpu") or []
        if by_cpu:
            record["dominant_binary"] = _durations_in_us(by_cpu[0])
        serial = [s for s in (entry.get("single_process_costs") or []) if s.get("wall_s")]
        if serial:
            record["serial_binary"] = _durations_in_us(max(serial, key=lambda s: s["wall_s"]))

    # UX-63: the largest single process's resident memory.
    for element, entry in ((native_report.get("peak_memory") or {}).get("per_element") or {}).items():
        if entry.get("peak_rss_kb"):
            # UX-341: `ru_maxrss` is KiB, so this is exact and integral.
            # The record keeps its own spelling; the payload publishes
            # bytes, like every other memory figure the tool writes.
            view.setdefault(element, {})["peak_rss_bytes"] = kb_to_bytes(entry["peak_rss_kb"])

    # UX-23/UX-73: cross-element repeats, attributed to the element that
    # paid the most for them. Only the worst one per element is carried:
    # the join names a next action, not a catalogue.
    for finding in native_report.get("redundant_operations") or []:
        worst = finding.get("worst_element")
        if not worst:
            continue
        record = view.setdefault(worst, {})
        record["redundancy_count"] = record.get("redundancy_count", 0) + 1
        current = record.get("worst_redundancy")
        candidate = _durations_in_us(finding)
        if current is None or (candidate.get("max_element_duration_us") or 0) > (
            current.get("max_element_duration_us") or 0
        ):
            record["worst_redundancy"] = candidate

    return view


def _runs_with_the_path(on_path: set, dependencies) -> set:
    """The elements that need one of `on_path` at run time, at any depth: a build that waits for one waits for it (`UX-4561`)."""
    needed_by: dict[str, list[str]] = {}
    for edge in dependencies or ():
        if edge.dependency_type == "runtime" or getattr(edge, "also_runtime", None):
            needed_by.setdefault(edge.predecessor, []).append(edge.successor)
    found, left = set(), list(on_path)
    while left:
        for uid in needed_by.get(left.pop(), ()):
            if uid not in found:
                found.add(uid)
                left.append(uid)
    return found


# UX-82: an unread edge is only worth restructuring around if it is
# holding the build up. An end on the critical path, and a start that is
# on it or runs with one of it, is the
# cheapest honest filter - the projection below then tells the truth
# about what removing them is actually worth, so this bound only has to
# be *permissive enough*, not exact.
def _unread_gating_edges(analysis: dict, native_report: dict, dependencies=None) -> list[tuple]:
    """`(predecessor, successor)` build edges measured never-read that
    also sit on the critical path, or make an element of it wait for one.

    The producer reports `{element, dependency}` where `element` is the
    consumer, so the graph edge runs `dependency -> element`.
    """
    declared = native_report.get("declared_vs_used") or {}
    on_path = set(schemas.critical_path_uids(analysis))
    gating = on_path | _runs_with_the_path(on_path, dependencies)
    known = _declared_elements(analysis)
    edges = []
    for entry in declared.get("unused_candidates") or []:
        predecessor, successor = entry.get("dependency"), entry.get("element")
        if not predecessor or not successor:
            continue
        if known and (predecessor not in known or successor not in known):
            continue
        if predecessor in gating and successor in on_path:
            edges.append((predecessor, successor))
    return sorted(set(edges))


def _connected_edge_groups(edges: list[tuple]) -> list[list[tuple]]:
    """Group edges that share an endpoint.

    Five separately-hedged rows saying "`lib-b` never read `lib-a`" are
    five bricks; one group saying "these six elements form a chain whose
    every internal edge is unread" is the wall (`UX-82`).
    """
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for predecessor, successor in edges:
        union(predecessor, successor)
    groups: dict[str, list[tuple]] = {}
    for edge in edges:
        groups.setdefault(find(edge[0]), []).append(edge)
    return [sorted(group) for _root, group in sorted(groups.items())]


def without_edges(tasks, edges, pruned=frozenset()) -> list:
    """`tasks` with every `(predecessor, successor)` element pair in `edges` unwired and `pruned` elements gone."""
    from dataclasses import replace

    removed = set(edges)
    element_of = {str(task.task_key): task.task_key.element_uid for task in tasks}

    def keep(successor_key: str, dependency_key: str) -> bool:
        pair = (element_of.get(dependency_key), element_of.get(successor_key))
        return pair not in removed and pair[0] not in pruned

    return [
        replace(task, dependencies=[dep for dep in task.dependencies if keep(str(task.task_key), dep)])
        for task in tasks
        if task.task_key.element_uid not in pruned
    ]


def project_without_edges(
    tasks,
    run_context,
    edges: list[tuple],
    dependencies=None,
    fixed: tuple = (),
) -> Optional[dict]:
    """Replay the observed run with `edges` moved to runtime-depends, under `edge_whatif`'s gates (`UX-3222`).

    Same durations, capacity and deterministic scheduler, every element still built; `fixed` builds are instant.
    Not a longest-path recompute: removing five chain edges lets six
    elements become ready at once, and how many builders there are decides what happens next.

    Returns None when there is nothing to replay, rather than a zero that
    would read as "this change saves everything".
    """
    from .edge_whatif import gated_before_and_after
    from .floors.capacity import compute_default_capacities
    from .replay.scheduler import ReplayScheduler

    if not tasks:
        return None
    capacities = compute_default_capacities(run_context)
    recorded, moved = gated_before_and_after(tasks, dependencies or (), edges, fixed)
    before = ReplayScheduler(recorded, run_context).replay(capacities)
    after = ReplayScheduler(moved, run_context).replay(capacities)
    return {
        'replayed_baseline_us': before.makespan_us,
        'projected_us': after.makespan_us,
        'saving_us': max(0, before.makespan_us - after.makespan_us),
        'capacities': dict(capacities),
    }


def _collapse_range(values: list[float], fmt, unit: str = "") -> str:
    """`1.4-1.8` for a spread, `1.6` for agreement.

    UX-89: a grouped block must not imply more precision than the group
    has, and must not spend two numbers where the members agree. The unit
    is carried separately so a range reads `6-9%` rather than `6%-9%`.
    """
    present = [v for v in values if v is not None]
    if not present:
        return ""
    low, high = fmt(min(present)), fmt(max(present))
    return f"{low}{unit}" if low == high else f"{low}-{high}{unit}"


def _collapse_durations(values_us: list[float]) -> str:
    """`2.0-3.0 s` for a spread in one unit, `2.0 s` for agreement."""
    low, high = qty.duration(min(values_us)), qty.duration(max(values_us))
    if low == high:
        return low
    low_n, low_unit = low.rsplit(" ", 1)
    high_unit = high.rsplit(" ", 1)[1]
    return f"{low_n}-{high}" if low_unit == high_unit else f"{low}-{high}"


def _name_elements(elements: list[str]) -> str:
    """`lib-a.bst..lib-f.bst, app.bst` rather than seven full names.

    Only contracts a run of names sharing a prefix and differing in a
    single trailing character - anything looser would invent a family
    that is not there, and a reader has to be able to expand the label
    back into real element names without guessing.
    """
    if len(elements) < 3:
        return ", ".join(elements)
    ordered = sorted(elements)
    runs: list[list[str]] = []
    for name in ordered:
        if runs and _is_next_in_run(runs[-1][-1], name):
            runs[-1].append(name)
        else:
            runs.append([name])
    parts = []
    for run in runs:
        parts.append(f"{run[0]}..{run[-1]}" if len(run) >= 3 else ", ".join(run))
    return ", ".join(parts)


def _is_next_in_run(previous: str, name: str) -> bool:
    """Same length, same everything but one character, and that
    character is the next letter or digit."""
    if len(previous) != len(name):
        return False
    diffs = [i for i, (a, b) in enumerate(zip(previous, name)) if a != b]
    if len(diffs) != 1:
        return False
    a, b = previous[diffs[0]], name[diffs[0]]
    return a.isalnum() and b.isalnum() and ord(b) == ord(a) + 1


def _grouped_serial_stretch(finding_id: str, entries: list[dict], text: str) -> Optional[str]:
    """UX-1402: each element's stretch, never the first member's alone."""
    stretches = [(e['element'], e.get('serial_stretch') or {}) for e in entries]
    if not all(s.get('known') for _, s in stretches):
        return None
    each = ", ".join(
        f"{element} {qty.duration(s['wall_us'])} ({qty.share(s.get('share') or 0.0)})"
        + (f" most in `{qty.command(s['owners'][0]['signature'])}`" if s.get('owners') else "")
        for element, s in stretches
    )
    return (
        f"serial stretch at or under {stretches[0][1].get('cores_line') or 1.25:.2f} cores busy, over the "
        f"{qty.share(_SERIAL_SHARE_LINE)} or the {qty.duration(_SERIAL_MINUTES_LINE)} line: {each}"
        + _serial_cause(all(_under_jobs_one(s) for _, s in stretches))
    )


def _grouped_core_wait(finding_id: str, entries: list[dict], text: str) -> str:
    each = ", ".join(f"{e['element']} {qty.duration(e['runq_us'])}" for e in entries)
    return (
        f"waited for a free core at least as long as they ran ({each}) — the host was full, "
        "so look for CPU to remove or cores to add"
    )


def _grouped_file_view(finding_id: str, entries: list[dict], text: str) -> str:
    each = ", ".join(f"{e['element']} {e['cores_busy']:.2f} + {file_view_cores(e):.2f}" for e in entries)
    return (
        "few cores busy, and buildbox-fuse, which serves their sandboxes' files, kept more busy for each, so they are "
        f"not idle ({each}): {_FEWER_FILE_CALLS}"
    )


#: The steps whose element ran at few cores busy, for no reason outside it.
_FEW_CORES_IDS = ('waiting-not-computing', 'computing-serially', 'pinned-to-one-job', 'underachieved-requested-jobs')


def _grouped_idle_or_serial(entries: list[dict]) -> str:
    """UX-4161: a group may hold both, and then each element is on its own side."""
    waiting = [e['element'] for e in entries if not on_one_core(e)]
    if len(waiting) == len(entries):
        return "waiting, not computing"
    if not waiting:
        queued = sum(map(queued_for_one_core, entries))
        return "computing serially, about one core each on average" + (
            f", with the wait of {queued} for a free core counted in" if queued else ""
        )
    return f"waiting, not computing: {named_some(waiting, 5)}; the others compute serially, about one core on average"


def _grouped_line(finding_id: str, entries: list[dict], text: str) -> Optional[str]:
    """`_grouped_shared_line`, or a finding's own grouped line where one is registered."""
    return _GROUPED_LINES.get(finding_id, _grouped_shared_line)(finding_id, entries, text)


def _grouped_shared_line(finding_id: str, entries: list[dict], text: str) -> Optional[str]:
    """One line standing in for `len(entries)` identical ones.

    Returns None for a finding whose per-element figures do not
    generalize, and the caller then falls back to printing the group's
    first member verbatim - preferring a slightly longer block to a
    summary that quietly drops a number.
    """
    count = len(entries)
    of_cores = re.search(r" cores busy( of \d+ logical / \d+ physical)", text)
    host_cores = of_cores.group(1) if of_cores else ""

    if finding_id == 'already-compute-bound':
        cores = _collapse_range([e.get('cores_busy') for e in entries], lambda v: f"{v:.1f}")
        return (
            f"already compute-bound at {cores} cores busy{host_cores} — nothing to gain from "
            f"their parallelism; shortening them means less work"
        )

    if finding_id == 'serial-share-unknown':
        cores = _collapse_range([e['cores_busy'] for e in entries if e.get('cores_busy') is not None], "{:.1f}".format)
        reasons = sorted({(e.get('serial_stretch') or {}).get('reason') or _SERIAL_NOT_MEASURED for e in entries})
        return (
            f"{cores} cores busy{host_cores} on average, but their serial share is unknown "
            f"({'; '.join(reasons)}), so this does not call them compute-bound"
        )

    if finding_id in _FEW_CORES_IDS:
        cores = _collapse_range([e.get('cores_busy') for e in entries], lambda v: f"{v:.2f}")
        return (
            f"running at only {cores} cores busy{host_cores} — {_grouped_idle_or_serial(entries)}; "
            f"look at how they are built before what they build"
        )

    if finding_id == 'below-granted-width':
        # UX-1359: each element's two readings, never a range that drops one.
        each = ", ".join(
            f"{e['element']} {e['cores_busy']:.2f} of {e['resolved_jobs']} ({qty.duration(e['potential_saving_us'])})"
            for e in entries
        )
        return f"kept under half their granted cores busy{host_cores}: {each} — look at how they are built before what they build"

    if finding_id == 'cpu-concentration':
        binaries = {(e.get('dominant_binary') or {}).get('binary') for e in entries}
        if len(binaries) != 1 or None in binaries:
            return None
        shares = _collapse_range(
            [(e.get('dominant_binary') or {}).get('cpu_share') for e in entries],
            lambda v: f"{v * 100:.0f}",
            "%",
        )
        return (
            f"`{binaries.pop()}` is {shares} of each one's measured CPU — "
            f"they are all the same problem, so look there before anywhere else"
        )

    if finding_id == 'serialization-point':
        binaries = {(e.get('serial_binary') or {}).get('binary') for e in entries}
        if len(binaries) != 1 or None in binaries:
            return None
        walls = _collapse_range(
            [((e.get('serial_binary') or {}).get('wall_us') or 0) / US_PER_S for e in entries],
            lambda v: f"{v:.1f}",
            "s",
        )
        return (
            f"`{binaries.pop()}` is a SINGLE process holding {walls} of wall time "
            f"in each — a serialization point no job count can help"
        )

    if finding_id == 'declared-not-used':
        counts = [len(e.get('unused_dependencies') or []) for e in entries]
        total = sum(counts)
        spread = _collapse_range([float(c) for c in counts], lambda v: f"{v:.0f}")
        return (
            f"opened no file staged by {spread} declared build dependencies each "
            f"({total} edges across the {count}) — worth checking whether those "
            f"edges are needed at build time; this is evidence, not a verdict "
            f"({_LOOKS_THE_SAME}). Per-element lists are in --format json"
        )

    # peak-memory and redundant-operation carry per-element figures whose
    # meaning does not survive being averaged (a shared operation's own
    # element list, an absolute RSS to multiply by concurrency), so they
    # are deliberately not generalized.
    return None


def _grouped_starved(finding_id: str, entries: list[dict], text: str) -> Optional[str]:
    """UX-1397: each member's own starved reading under the one heading its id names, never the first member's alone."""
    each = [
        (e['element'], dict(_starved_summary(e.get('starved'), e.get('siblings'))).get(finding_id)) for e in entries
    ]
    if not all(body for _, body in each):
        return None
    return f"{_STARVED_HEADS[finding_id]}, so this does not call them compute-bound: " + "; ".join(
        f"{element} {body}" for element, body in each
    )


_GROUPED_LINES = {
    'file-view-work': _grouped_file_view,
    'serial-stretch': _grouped_serial_stretch,
    'starved-for-a-core': _grouped_core_wait,
    **dict.fromkeys(
        ('starved-by-siblings', 'starved-by-outside-load', 'starved-cause-not-attributed', 'contention-not-measured'),
        _grouped_starved,
    ),
}


def _grouped_blocks(actionable: list[dict]) -> list[tuple]:
    """Partition `actionable` into (elements, entries, signature) groups.

    UX-89: on `examples/06`'s baseline, `lib-a.bst` through `lib-f.bst`
    and `app.bst` each produced the *same four findings* differing only
    in their parameters - forty lines to convey two facts, and at
    freedesktop-sdk scale the same structure would bury the one
    distinctive row under dozens of interchangeable ones.

    Grouped on the finding-id signature alone, not on the numbers: two
    elements with the same findings are the same *story*, and the
    numbers are what the grouped line puts a range on. Order is
    preserved - the list is already ranked by Plane 1 impact, and a
    group takes the position of its strongest member, so grouping never
    reorders what leads.
    """
    groups: list[tuple] = []
    index: dict[tuple, int] = {}
    for entry in actionable:
        signature = tuple(step['id'] for step in entry['recommendations'])
        if signature in index:
            groups[index[signature]][0].append(entry)
        else:
            index[signature] = len(groups)
            groups.append(([entry], signature))
    return [([e['element'] for e in entries], entries, signature) for entries, signature in groups]


def _group_header(elements: list[str], entries: list[dict]) -> str:
    """`lib-a.bst..lib-f.bst, app.bst (7 elements, 6-9% of the critical
    path each, 2.6-3.0s apiece, 19.7s together)`.

    The per-element impact figures live in the finding text for a single
    element; for a group they belong here, once, because the findings
    below are what the group shares and the impact is what distinguishes
    its members. The total is the number a reader actually acts on -
    seven elements worth 3s each are a different decision from one worth
    3s.
    """
    if len(entries) == 1:
        return f"{elements[0]}:"
    shares = _collapse_range(
        [e.get('critical_path_share') for e in entries],
        lambda v: f"{v * 100:.0f}",
        "%",
    )
    savings_us = [e.get('potential_saving_us') or 0 for e in entries]
    each = _collapse_durations([float(v) for v in savings_us])
    parts = [f"{len(entries)} elements"]
    if shares:
        parts.append(f"{shares} of the critical path each")
    if any(savings_us):
        parts.append(f"{each} apiece, {qty.duration(sum(savings_us))} together")
    return f"{_name_elements(elements)} ({', '.join(parts)}):"


def _core_wait_step(joined: ElementJoin, head: str) -> tuple:
    waited = core_wait_text(joined.runq_us or 0, joined.runq_cpu_us or 0)
    return (_EVIDENCE_PARALLELISM, 'starved-for-a-core', f"{head} {waited}")


def _compute_bound_step(joined: ElementJoin, impact: str, starved: Optional[bool]) -> list[tuple]:
    """UX-1358/UX-1397/UX-2570: "already compute-bound" only when no serial, sampled or measured starved step has a line."""
    serial = _serial_step(joined, impact)
    steps = [serial] if serial else []
    sampled = _starved_summary(joined.starved, joined.siblings)
    if starved and not sampled_starved(vars(joined)):
        # The hook measured the wait, so a sampling gap neither hides it nor calls it unmeasured.
        sampled = []
        steps.append(_core_wait_step(joined, f"{impact}, and runs at {joined.cores_busy:.2f} cores busy —"))
    steps.extend(_sampled_steps(sampled, impact, ", so this does not call it compute-bound"))
    return steps or [
        (
            _EVIDENCE_PARALLELISM,
            'already-compute-bound',
            f"{impact} — already compute-bound at {joined.cores_busy:.2f} cores busy, so there is nothing to gain "
            f"from its parallelism; shortening it means less work",
        )
    ]


# UX-1397: what each starved reading is called, alone and as a group's heading.
_STARVED_HEADS = {
    'starved-by-siblings': "starved by sibling builds",
    'starved-by-outside-load': "starved by load outside this build",
    'starved-cause-not-attributed': "contention measured, cause not attributed",
    'contention-not-measured': "contention not measured",
}


def _starved_summary(starved: Optional[dict], siblings: Optional[dict]) -> list[tuple[str, str]]:
    """UX-1397: `(id, body)` per reading - measured starved time split by whether another element was building in those
    windows, or unattributed from aggregates alone; else, unmeasured, the Plane 1 sibling overlap."""
    if starved and starved.get("known"):
        span_us = starved.get("span_us") or 0
        if not span_us or starved["wall_us"] <= _STARVED_SHARE_LINE * span_us:
            return []
        cores = starved.get("uncontended_cores") or 0
        if starved.get("reference") == "sibling_free":
            rate = (
                f"ran below the {cores:.2f} cores busy it reached with no other element building, while other work "
                f"held the cores it lacked"
            )
        else:
            rate = f"ran on a host with no core idle, below the {cores:.2f} cores busy it reached with one free"

        def part(wall_us, lost_us, where):
            return (
                f"{qty.duration(wall_us)} of its {qty.duration(span_us)} ({qty.share(wall_us / span_us)}) {rate}"
                f"{where} — about {qty.duration(lost_us)} lost to it"
            )

        wall_us, lost_us = starved["wall_us"], starved.get("lost_us") or 0
        if starved.get("sibling_wall_us") is None:
            return [('starved-cause-not-attributed', part(wall_us, lost_us, ""))]
        sibling_us, sibling_lost_us = starved["sibling_wall_us"], starved.get("sibling_lost_us") or 0
        names = ", ".join(f"{s['element']} ({qty.duration(s['wall_us'])})" for s in starved.get("siblings") or [])
        unknown_us, unknown_lost_us = starved.get("unattributed_wall_us") or 0, starved.get("unattributed_lost_us") or 0
        steps = []
        if sibling_us >= _STARVED_PART_FLOOR_US:
            steps.append(('starved-by-siblings', part(sibling_us, sibling_lost_us, f", beside {names}")))
        if unknown_us >= _STARVED_PART_FLOOR_US:
            where = ", while another element may have been building"
            steps.append(('starved-cause-not-attributed', part(unknown_us, unknown_lost_us, where)))
        outside_us = wall_us - sibling_us - unknown_us
        if outside_us >= _STARVED_PART_FLOOR_US:
            outside_lost_us = lost_us - sibling_lost_us - unknown_lost_us
            steps.append(
                ('starved-by-outside-load', part(outside_us, outside_lost_us, ", with no other element building"))
            )
        return steps
    siblings = siblings or {}
    span_us = siblings.get("span_us") or 0
    overlap_us = siblings.get("overlap_us") or 0
    if not span_us or overlap_us < _STARVED_SHARE_LINE * span_us:
        return []
    names = ", ".join(sibling["element"] for sibling in siblings.get("elements") or [])
    reason = (starved or {}).get("reason") or "the native report has no starved time"
    return [
        (
            'contention-not-measured',
            f"{reason}, beside {names} for {qty.duration(overlap_us)} of its {qty.duration(span_us)} "
            f"({qty.share(overlap_us / span_us)})",
        )
    ]


def _serial_step(joined: ElementJoin, impact: str) -> Optional[tuple]:
    """UX-1358: under both serial lines (share, UX-1402 minutes), nothing; over either, the stretch; unsampled, unknown."""
    stretch = joined.serial_stretch or {"known": False, "reason": _SERIAL_NOT_MEASURED}
    if not stretch.get("known"):
        return (
            _EVIDENCE_PARALLELISM,
            'serial-share-unknown',
            f"{impact} — {joined.cores_busy:.2f} cores busy on average, but its serial share is unknown "
            f"({stretch.get('reason') or _SERIAL_NOT_MEASURED}), so this does not call it compute-bound",
        )
    share = stretch.get("share") or 0.0
    wall_us = stretch.get("wall_us") or 0
    over_share = share > _SERIAL_SHARE_LINE
    if not (over_share or wall_us >= _SERIAL_MINUTES_LINE):
        return None
    owners = ", ".join(
        f"`{qty.command(owner['signature'])}` ({qty.duration(owner['wall_us'])})"
        for owner in stretch.get("owners") or []
    )
    alive = stretch.get("observed_process_concurrency")
    decided_us = stretch['sampled_us'] - stretch.get('contended_us', 0)
    crossed = [f"the {qty.share(_SERIAL_SHARE_LINE)} line"] if over_share else []
    if wall_us >= _SERIAL_MINUTES_LINE:
        crossed.append(f"the {qty.duration(_SERIAL_MINUTES_LINE)} line")
    return (
        _EVIDENCE_PARALLELISM,
        'serial-stretch',
        f"{impact} — {qty.duration(stretch['wall_us'])} of its {qty.duration(decided_us)} sampled with a core free "
        f"({qty.share(share)}) ran at or under {stretch.get('cores_line') or 1.25:.2f} cores busy, over "
        + " and ".join(crossed)
        + (f", with {alive:.1f} processes alive on average" if alive is not None else "")
        + (f", most of it in {owners}" if owners else "")
        + _serial_cause(_under_jobs_one(stretch)),
    )


def _under_jobs_one(stretch: dict) -> bool:
    """UX-1577: a live make/ninja `-j1` invocation covered at least half the serial stretch."""
    under_us = stretch.get("jobs_one_us")
    return under_us is not None and 2 * under_us >= (stretch.get("wall_us") or 0) > 0


def _serial_cause(under_jobs_one: bool) -> str:
    """UX-1358 review 2: low sampled CPU cannot tell a dependency chain from a narrow job setting."""
    if under_jobs_one:
        return (
            ": the make/ninja live over it asked for -j1, so this may be a narrow job setting a wider -j could shorten "
            "rather than a dependency chain"
        )
    return ": the sampling shows low parallelism here, and cannot tell a dependency chain from a narrow job setting"


def _width_is_unused(joined: ElementJoin, worth) -> bool:
    width = (joined.on_critical_path, worth, joined.cores_busy, joined.resolved_jobs)
    return width_unused(*width) and not short_of_cores(vars(joined))


def _width_unused_step(unused: bool, ranked: list, impact, joined: ElementJoin) -> list[tuple]:
    """UX-1359's line, unless a parallelism line already speaks for the element."""
    if not unused or any(rank == _EVIDENCE_PARALLELISM for rank, _id, _text in ranked):
        return []
    return [
        (
            _EVIDENCE_PARALLELISM,
            'below-granted-width',
            width_unused_text(impact(), joined.cores_busy, joined.resolved_jobs),
        )
    ]


# UX-1364: the steps whose sentence quotes a cores-busy figure, which then names the host's denominators.
_CORES_BUSY_STEPS = (
    'waiting-not-computing',
    'computing-serially',
    'pinned-to-one-job',
    'underachieved-requested-jobs',
    'file-view-work',
    'starved-for-a-core',
    'already-compute-bound',
    'serial-share-unknown',
    'below-granted-width',
)


def _name_host_cores(steps: list, host_cores: str) -> None:
    for step in steps if host_cores else []:
        if step['id'] in _CORES_BUSY_STEPS:
            step['text'] = step['text'].replace(" cores busy", f" cores busy{host_cores}", 1)


#: UX-2930: the steps that say a measurement is absent, whatever the evidence they stand in for ranks.
_UNMEASURED_STEPS = frozenset({'contention-not-measured', 'serial-share-unknown'})

_ENVELOPE_ABOVE = " — see the memory envelope above for what that means for `builders`"


def _envelope_tail(envelope: Optional[dict]) -> str:
    """What the peak-memory row says of the memory envelope, and why when there is none (UX-104, UX-1576)."""
    if not envelope:
        return (
            " — multiply by however many elements build concurrently before raising `builders` "
            "(the capture recorded no host memory, so this cannot do it for you)"
        )
    if envelope.get('at_observed_builders'):
        return _ENVELOPE_ABOVE
    measured, builders = envelope.get('elements_measured'), envelope.get('builders')
    if not builders:
        return " — the capture recorded no builders count, so there is no envelope at it to compare"
    return (
        f" — no envelope at `builders` {builders}: peaks were measured for {_count(measured, 'element')}, "
        f"fewer than the {builders} builders, so nothing sums to {builders} elements"
    )


def _scaling_steps(scaling: Optional[dict], joined: ElementJoin) -> list[tuple]:
    """UX-1572's line and UX-1576's, where `element_scaling.project` found the element over half the wall."""
    if not scaling:
        return []
    rank, step_id = (
        (_EVIDENCE_PARALLELISM, 'host-saturated')
        if scaling['host_bound']
        else (_EVIDENCE_NOT_HOST_BOUND, 'not-host-bound')
    )
    # Codex on #366: measured starvation over the line means the host did limit it.
    waited_us = joined.runq_us if core_starved(vars(joined)) else None
    sampled = joined.starved if sampled_starved(vars(joined)) else None
    text = element_scaling.scaling_sentence(scaling, sampled, waited_us)
    steps = [(rank, step_id, text)] if text else []
    memory = element_scaling.memory_sentence(scaling.get('memory'))
    return steps + ([(_EVIDENCE_MEMORY, 'memory-in-element', memory)] if memory else [])


def _sampled_steps(sampled: list, impact: str, tail: str = "") -> list[tuple]:
    return [(_EVIDENCE_PARALLELISM, i, f"{impact} — {_STARVED_HEADS[i]}: {body}{tail}") for i, body in sampled]


def _upper_bound(joined: ElementJoin, cores, wall_us) -> str:
    """UX-3226: the worth beside `notparallel` is the element taking no time; its CPU over the cores is the floor."""
    from .edge_whatif import _number

    bound = f". That worth is an upper bound, {joined.element} taking no time"
    cpu = joined.cpu_us
    if not (_number(cpu) and cpu and _number(cores) and cores) or (wall_us and cpu > wall_us * cores):
        return bound
    now = f", against {qty.duration(wall_us)} now" if wall_us else ""
    return (
        f"{bound}: {joined.element} would still take at least {qty.duration(cpu / cores)} "
        f"({qty.duration(cpu)} of measured CPU over the host's {_count(cores, 'core')}){now}"
    )


def _floor_figures(total_us, lb_cpu_us, most_us) -> list[str]:
    """The build, its CPU floor and the room between, in the first unit where the printed three subtract, near `most_us`."""
    for said in (qty.duration, lambda us: f"{us / 1e6:.1f} s", lambda us: f"{us / 1000:.0f} ms"):
        printed = [said(total_us), said(lb_cpu_us)]
        room = qty.as_us(printed[0]) - qty.as_us(printed[1])
        if abs(room - most_us) <= most_us * 0.05 and qty.as_us(said(room)) == room:
            break
    return [*printed, said(room)]


def enforced_floor(cpu_floor: dict, native_report, run_context, cores_busy) -> tuple:
    """`(lb_cpu_us, cores)`: a `cpu_budget` the run went past was not enforced, so the host's cores govern."""
    budget = getattr(run_context, 'cpu_budget', None)
    if budget is None or not cores_busy or cores_busy <= budget:
        return cpu_floor.get('lb_cpu_us'), cpu_floor.get('lb_cpu_governing_cores')
    host = getattr(run_context, 'host_cpu_count', None)
    total = ((native_report or {}).get('cpu_time') or {}).get('total_cpu_us')
    return (int(total) // host, host) if host and total is not None else (None, None)


def above_floor_us(total_us, lb_cpu_us) -> Optional[int]:
    """UX-3418: the build less its floor, 0 where that prints as `0.0%` of the build; None with no floor."""
    if not total_us or lb_cpu_us is None:
        return None
    return total_us - lb_cpu_us if total_us - lb_cpu_us >= total_us * 0.0005 else 0


def _capped_worth(text: str, joined: ElementJoin, total_us, lb_cpu_us, cores) -> Optional[tuple]:
    """`(text, sentence)` with the build's figure held at the CPU floor; None where the floor allows the worth."""
    most = above_floor_us(total_us, lb_cpu_us)
    share = joined.saving_share
    if most is None or share is None or joined.potential_saving_us <= most:
        return None
    said = f"fixing it is worth up to {qty.duration(joined.potential_saving_us)} ({qty.share(share)} of the build)"
    if said not in text:  # a slot-ranked run prices the path, not the build
        return None
    build, floor, room = _floor_figures(total_us, lb_cpu_us, most)
    capped = f"fixing it is worth at most {room} ({qty.share(most / total_us)} of the build)"
    why = (
        f". No wider build saves more than {room}: the build took {build} and its "
        f"measured CPU alone holds {_count(cores, 'core')} for {floor}; {joined.element} taking "
        f"no time would save {qty.duration(joined.potential_saving_us)}"
    )
    return text.replace(said, capped, 1), why


def _busy_host(capacity: dict) -> str:
    """UX-3418: on a host `do NOT raise capacity` names as full, the cores a wider build would share."""
    if not (capacity.get('saturated') and capacity.get('cores_busy') is not None):
        return ""
    cores = hostinfo.core_denominators(capacity['host_cpu_count'], capacity.get('host_physical_cores'))
    return (
        f". The other elements already use the cores, {capacity['cores_busy']:.2f} of {cores} busy over this run, "
        "so a wider build shares them"
    )


#: UX-3418: the pinned step's action, and what replaces it where the CPU floor fills the build.
_WIDEN_THE_PIN = ": remove `notparallel` / raise its job count before touching its sources"
FLOOR_FILLS = "the measured CPU already fills the cores, so a wider build is not expected to shorten this build"
_WORTH_CLAUSE = re.compile(
    r"(?: and )?fixing it (?:is worth [^,]*? of the build\)|shortens the path by up to [\d.]+ \w+(?: \d+ min)?)"
)


def _hold_at_floor(step: dict) -> None:
    """No seconds, and `notparallel` is not the first move."""
    text = _WORTH_CLAUSE.sub("", step['text'], count=1)
    step['text'] = f"on the critical path{text}" if text.startswith(",") else text
    for key in ('text', 'note'):
        if key in step:
            step[key] = step[key].replace(_WIDEN_THE_PIN, f". But {FLOOR_FILLS}")


def _label_upper_bound(steps: list, joined: ElementJoin, cores, wall_us, floor: tuple) -> None:
    """`floor` is `(build_us, lb_cpu_us, governing_cores, busy_host_sentence)`."""
    *measured, busy = floor
    for step in steps:
        if step['id'] == 'pinned-to-one-job':
            if above_floor_us(*measured[:2]) == 0:
                _hold_at_floor(step)
                continue
            capped = _capped_worth(step['text'], joined, *measured)
            if capped:
                step['text'], tail = capped[0], capped[1] + busy
            else:
                tail = busy + _upper_bound(joined, cores, wall_us)
            step['text'] += tail
            if 'note' in step:  # the card's copy drops the impact, so the sentence names its own figure
                step['note'] += tail


_FEWER_FILE_CALLS = "look for many small writes or files before looking at what it computes"
#: UX-2630: a file view under this many cores is no cause for an element's few busy cores.
_FILE_VIEW_FLOOR_CORES = 0.25


def file_view_cores(row: dict) -> Optional[float]:
    """The cores `buildbox-fuse` kept busy for this element, where that and not a wait is why its own are few.

    That is at least half of what its processes leave of one core. None where no fuse was read.
    """
    fuse, own, busy = row.get("fuse_cpu_us"), row.get("cpu_us"), row.get("cores_busy")
    if not fuse or not own or not busy:
        return None
    view = busy * fuse / own  # both over the element's one wall
    return view if view >= max((1 - busy) / 2, _FILE_VIEW_FLOOR_CORES) else None


#: The share of an element's CPU samples that saw a full host, from which its wait for a core speaks for all of its span.
_QUEUED_ALONG = 0.5


def queued_cores(row: dict) -> float:
    """UX-4464: how many of its processes stood ready to run with no core free, on average; 0 where that is not known."""
    waited, own, busy = row.get("runq_us"), row.get("cpu_us"), row.get("cores_busy")
    if not waited or not own or not busy or not plane2_shape.queue_is_known(row):
        return 0.0
    host = row.get("serial_stretch") or {}
    if (host.get("sampled_us") or 0) > 0 and (host.get("contended_us") or 0) < _QUEUED_ALONG * host["sampled_us"]:
        return 0.0  # many queued for a short part of it, and the sum hides that the rest was a wait
    return busy * waited / own  # both over the element's one wall


def on_one_core(row: dict) -> bool:
    """UX-4161, UX-4464: whether an element under the compute-bound line ran, or queued for a core, about all along."""
    return (row.get("cores_busy") or 0.0) + queued_cores(row) >= _ONE_CORE_BUSY


def queued_for_one_core(row: dict) -> bool:
    """`on_one_core` by its queue: by its CPU alone it would read as waiting."""
    return on_one_core(row) and (row.get("cores_busy") or 0.0) < _ONE_CORE_BUSY


def _idle_or_serial(joined: ElementJoin) -> str:
    """What so few cores busy say: a wait, or about one core's work and the binary that took most of it."""
    row = vars(joined)
    if not on_one_core(row):
        return "it is waiting, not computing"
    top = joined.dominant_binary or {}
    share = top.get("cpu_share") or 0
    held = f", {qty.share(share)} of its CPU in `{top['binary']}`" if share >= _DOMINANT_BINARY_SHARE else ""
    if queued_for_one_core(row):
        waited = qty.duration(joined.runq_us or 0)
        return f"it computes serially, with one process on average running or in the {waited} of wait for a free core{held}"
    return f"it computes serially, about one core on average{held}"


def _low_cores_step(joined: ElementJoin, impact: str, starved: Optional[bool]) -> list[tuple]:
    """The step a low cores-busy element gets: starved, pinned, short of its jobs, serial or waiting."""
    low = f"{impact}, but runs at only {joined.cores_busy:.2f} cores busy —"
    detail = f"{low} {_idle_or_serial(joined)}"
    if starved:  # before the pin: a wider -j on a full host only waits more
        return [_core_wait_step(joined, low)]
    sampled = _starved_summary(joined.starved, None)
    if sampled:
        return _sampled_steps(sampled, low.removesuffix(" —"))
    view = file_view_cores(vars(joined))
    if view is not None:
        asked = " Its native build also asked for -j1." if "pinned_to_one_job" in joined.native_findings else ""
        text = f"{low} buildbox-fuse, which serves its sandbox's files, kept {view:.2f} more busy, so it is not idle: "
        return [(_EVIDENCE_PARALLELISM, 'file-view-work', f"{text}{_FEWER_FILE_CALLS}.{asked}")]
    if "pinned_to_one_job" in joined.native_findings:
        step = (
            'pinned-to-one-job',
            f"{detail}, and its native build asked for -j1{_WIDEN_THE_PIN}",
        )
    elif joined.requested_jobs and joined.requested_jobs > 1:
        step = (
            'underachieved-requested-jobs',
            f"{detail}, despite asking for -j{joined.requested_jobs}: its "
            f"native build is not achieving the parallelism it requested",
        )
    else:
        found = 'computing-serially' if on_one_core(vars(joined)) else 'waiting-not-computing'
        step = (found, f"{detail}: look at how it is built before what it builds")
    return [(_EVIDENCE_PARALLELISM, *step)]


def _cores_busy_steps(joined: ElementJoin, impact: str, starved: Optional[bool], unused: bool) -> list[tuple]:
    """What its cores busy says; at or over the compute-bound line a negative result, so the reader stops looking."""
    if (joined.cores_busy or 0.0) < _COMPUTE_BOUND_CORES:
        return _low_cores_step(joined, impact, starved)
    return [] if unused else _compute_bound_step(joined, impact, starved)


def _recommend(joined: ElementJoin, memory_envelope=None, scaling=None, slots_rank=False) -> list[str]:
    """Turn one element's two-plane picture into directed next steps.

    Only fires where the join actually adds something. A Plane 2 finding
    on an element that holds no meaningful share of the critical path is
    true but is not what to do next, and saying so anyway is how a report
    becomes noise (the lesson of `UX-34` and `UX-37`).
    """
    # (evidence rank, id, text) - sorted at the end so the strongest
    # measured finding leads and the hedged one never displaces it.
    ranked: list[tuple] = []
    share = joined.critical_path_share
    worth = joined.saving_share

    # A claim about impact needs a real measure of impact. An element can
    # sit on the critical path and still be unable to move the finish -
    # that is what `UX-44` established and what `UX-70` measured - which
    # is why the gate is the saving rather than mere membership.
    # Rendering "holds 0% of the critical path and is genuinely
    # compute-bound" for such an element, as an earlier version did, is a
    # confident statement about nothing.
    matters = worth is not None and worth >= _REALIZABLE_SAVING_SHARE
    # UX-71: an element the gate excludes is not automatically silent.
    # Worth is only half of "low-hanging fruit"; the other half is how
    # cheap the fix is, and ~1 core busy is the one Plane 2 signal that
    # names a cheap fix outright. On the real capture this is the
    # difference between reporting `bison.bst` (0.91 cores busy, worth
    # 4.0% of the build, fixable by a job-count setting) and saying
    # nothing about it at all.
    cheap_win = (
        not matters
        and worth is not None
        and worth >= _CHEAP_WIN_FLOOR
        and joined.cores_busy is not None
        and joined.cores_busy < _COMPUTE_BOUND_CORES
    )

    def _impact() -> str:
        return impact_text(share, joined.potential_saving_us, worth, slots_rank)

    starved = core_starved(vars(joined))
    unused = _width_is_unused(joined, worth)

    if (matters or cheap_win) and joined.cores_busy is not None:
        ranked.extend(_cores_busy_steps(joined, _impact(), starved, unused))

    ranked.extend(_width_unused_step(unused, ranked, _impact, joined))

    # UX-72: the measurements the join used to read past. Gated on the
    # same "is this what to do next" question as the block above - a
    # per-element CPU breakdown for an element worth 0.1% of the build is
    # true and is not a next step.
    if matters or cheap_win:
        dominant = joined.dominant_binary
        if dominant and (dominant.get("cpu_share") or 0) >= _DOMINANT_BINARY_SHARE:
            ranked.append(
                (
                    _EVIDENCE_CPU_CONCENTRATION,
                    'cpu-concentration',
                    f"{qty.share(dominant['cpu_share'])} of its measured CPU is one binary, "
                    f"`{dominant['binary']}` ({_count(dominant['count'], 'process', 'processes')}, "
                    f"{qty.duration(dominant['cpu_us'])} CPU) — this element is a "
                    f"`{dominant['binary']}` problem, so look there before anywhere else",
                )
            )

        serial = joined.serial_binary
        serial_floor_s = max(
            _SERIALIZATION_NOTABLE_S,
            joined.potential_saving_us / US_PER_S * _SERIALIZATION_NOTABLE_SHARE,
        )
        if serial and (serial.get('wall_us') or 0) / US_PER_S >= serial_floor_s:
            ranked.append(
                (
                    _EVIDENCE_SERIALIZATION,
                    'serialization-point',
                    f"`{serial['binary']}` is a SINGLE process holding "
                    f"{qty.duration(serial['wall_us'])} of wall time — a serialization point no "
                    f"job count can help; it has to get faster or go away",
                )
            )

        if joined.peak_rss_bytes and joined.peak_rss_bytes >= _PEAK_RSS_NOTABLE_BYTES:
            ranked.append(
                (
                    _EVIDENCE_MEMORY,
                    'peak-memory',
                    f"its largest single process peaked at "
                    f"{qty.bytes_(joined.peak_rss_bytes)} resident" + _envelope_tail(memory_envelope),
                )
            )

        ranked.extend(_scaling_steps(scaling, joined))

        redundancy = joined.worst_redundancy
        redundancy_s = ((redundancy or {}).get("max_element_duration_us") or 0) / US_PER_S
        floor_s = max(
            _REDUNDANCY_NOTABLE_S,
            joined.potential_saving_us / US_PER_S * _REDUNDANCY_NOTABLE_SHARE,
        )
        if redundancy and redundancy_s >= floor_s:
            others = _other_element_count(redundancy)
            ranked.append(
                (
                    _EVIDENCE_REDUNDANCY,
                    'redundant-operation',
                    f"it pays {qty.duration(redundancy_s * 1e6)} for an operation "
                    f"{_count(others, 'other element')} also run"
                    f"{'s' if others == 1 else ''} "
                    f"({redundancy['occurrence_count']}x in total): "
                    f"{qty.command(redundancy.get('signature', ''))}",
                )
            )

    if joined.unused_dependencies:
        count = len(joined.unused_dependencies)
        names = ", ".join(sorted(joined.unused_dependencies))
        plural = "dependency" if count == 1 else "dependencies"
        # UX-68: the producer says "this is evidence, not a verdict" -
        # runtime-only dependencies, cached configure probes and
        # directory-existence dependencies are all indistinguishable
        # from here. Rendering that as "removing the edge is free" turned
        # a measurement into a claim the measurement does not support,
        # and on a real capture it did so for 8 of 10 findings.
        ranked.append(
            (
                _EVIDENCE_DECLARED_VS_USED,
                'declared-not-used',
                f"opened no file staged by {count} declared build {plural} "
                f"({names}) — worth checking whether the edge is needed at "
                f"build time, or only at runtime; this is evidence, not a "
                f"verdict ({_LOOKS_THE_SAME})",
            )
        )

    return [
        {
            'id': id,
            'severity': SEVERITY_INFO if id in _UNMEASURED_STEPS else _EVIDENCE_SEVERITY[rank],
            'text': text,
            **_card_note(text, _impact()),
        }
        for rank, id, text in sorted(ranked, key=lambda item: item[0])
    ]


def _card_note(text: str, impact: str) -> dict:
    """UX-2930: `note`, where the element's own card says less than `text`: the card holds the worth and no envelope."""
    note = text[len(impact) :].lstrip(" ,—").removeprefix("but ") if text.startswith(impact) else text
    note = note.replace(_ENVELOPE_ABOVE, "")
    return {} if note == text else {'note': note[:1].upper() + note[1:]}


# UX-83: at or above this share of the host's cores, the run was already
# CPU-busy and another builder buys contention rather than throughput.
# Not tuned: it is the point past which "there is idle CPU to fill" stops
# being true, with a margin for the fact that the measure is an average
# over the whole run rather than over the contended window.
_SATURATION_SHARE = 0.8


def compute_memory_envelope(
    native_report: dict,
    builders: Optional[int],
    host_memory_bytes: Optional[int],
) -> dict:
    """UX-104: how much memory this build's shape needs at N builders,
    and whether the host has it.

    The report's standing memory line is *"its largest single process
    peaked at 1902 MB resident - multiply by however many elements build
    concurrently before raising `builders`"*. That multiplication is the
    tool's job, and every input is already measured: per-element peak RSS
    (`UX-63`), the host's RAM (`UX-104` records it at capture time), and
    the builders count (Plane 1).

    **Conservative by construction, and it says so.** The envelope at N
    is the sum of the N largest measured per-element peaks, as if those N
    elements built at once *and* peaked at the same instant. Neither is
    guaranteed - `compute_peak_memory`'s own note is emphatic that per-
    process peaks must not be summed, because two processes peaking at
    different moments never held the sum between them. The same caution
    applies one level up and is the reason this is an upper bound: for
    the question being asked - "is it safe to raise `builders`?" - an
    upper bound is the useful direction to be wrong in.

    **No invented safety margin.** A reserve for the OS and page cache
    would be a threshold picked from nothing, which this codebase does
    not do; `fits` is a strict comparison against the host's RAM, and
    the payload says plainly that headroom below 100% is not the same as
    safe.

    Returns `{}` when Plane 2 has no memory data or the host's RAM was
    not recorded - the arithmetic needs both, and half of it is not an
    estimate, it is a guess.
    """
    peak_memory = (native_report or {}).get("peak_memory") or {}
    per_element = peak_memory.get("per_element") or {}
    # UX-341: bytes throughout. `peak_rss_kb` arrives from Plane 2 as
    # `ru_maxrss`, which is KiB, so the conversion is exact and integral
    # - the megabyte float this used to carry existed only to be
    # printed, and it put three spellings of one dimension in the
    # payload.
    peaks = sorted(
        (kb_to_bytes(entry.get("peak_rss_kb") or 0) for entry in per_element.values()),
        reverse=True,
    )
    peaks = [peak for peak in peaks if peak > 0]
    if not peaks or not host_memory_bytes:
        return {}

    def _envelope(count: int) -> int:
        # Fewer measured elements than builders means the build cannot
        # actually run that many at once out of this population, so the
        # sum is over what exists rather than padded with a guess.
        return sum(peaks[:count])

    observed = builders if isinstance(builders, int) and builders > 0 else None
    projections = []
    # Projected up to the measured population, and no further. That is a
    # real bound rather than a chosen one: N builders can only be N
    # elements building at once, and beyond the elements whose peak was
    # measured there is nothing to sum but a guess. (An earlier version
    # stopped two past the observed count, which is arbitrary and hid a
    # ceiling three builders away.)
    for count in range(1, len(peaks) + 1):
        envelope = _envelope(count)
        projections.append(
            {
                'builders': count,
                'envelope_bytes': envelope,
                'share_of_host': envelope / host_memory_bytes,
                'fits': envelope <= host_memory_bytes,
            }
        )
    at_observed = next(
        (p for p in projections if p['builders'] == observed),
        None,
    )
    higher = [p for p in projections if observed and p['builders'] > observed]
    first_that_does_not_fit = next((p for p in higher if not p['fits']), None)
    return {
        'host_memory_bytes': host_memory_bytes,
        'builders': observed,
        'elements_measured': len(peaks),
        'largest_element_peak_bytes': peaks[0],
        'at_observed_builders': at_observed,
        'projections': projections,
        'first_builders_that_does_not_fit': (first_that_does_not_fit['builders'] if first_that_does_not_fit else None),
        'note': (
            "The envelope at N builders is the sum of the N largest measured "
            "per-element peak RSS values, as if those elements built at once and "
            "peaked at the same instant — an upper bound, which is the useful "
            "direction to be wrong in for a question about raising --builders. No "
            "reserve is subtracted for the OS or page cache, so headroom below "
            "100% is not the same as safe."
        ),
    }


def summarize_plane2_capacity(
    native_report: dict,
    host_cpu_count: Optional[int] = None,
    host_physical_cores: Optional[int] = None,
) -> dict:
    """What Plane 2 knows about whether more builders would help.

    `UX-83`: measured on one dual-plane capture, `bga analyze` said
    *"31.9% of wall-clock is RESOURCE WAIT - try `--capacity N` with a
    higher N"* and `bga sweep` put the knee at capacity 5, while
    `bga correlate` on the **same capture** named the real fix -
    `core.bst` at 0.90 cores busy with `-j1`, worth -32.4% and costing no
    extra capacity. The capacity axis being unmodeled is a known gap
    (`UX-09`); what was new is that when the missing information is
    present in the same capture, the Plane 1 advice did not consult it.

    Returns the two facts that change the advice, and enough provenance
    to say why. Empty when Plane 2 cannot answer, which leaves today's
    hint standing unchanged.
    """
    cpu_time = native_report.get("cpu_time") or {}
    per_element = cpu_time.get("per_element") or {}
    wall_span = native_report.get("wall_span_s")
    measured_cpu_us = sum(plane2_shape.cpu_spent_us(entry) for entry in per_element.values())
    cores_busy = (measured_cpu_us / 1e6) / wall_span if wall_span and measured_cpu_us else None
    # UX-1139: costliest first, so the sentence's first three are the ones worth fixing.
    pinned = [
        entry["element"]
        for entry in sorted(
            native_report.get("per_element_parallelism") or [],
            key=lambda entry: (-(entry.get("work_span_s") or 0), entry.get("element") or ""),
        )
        if "pinned_to_one_job" in (entry.get("findings") or [])
        and entry.get("element")
        # UX-2570: one that waited for a core leaves none free, so its pin is no spare capacity.
        and not short_of_cores({**(per_element.get(entry["element"]) or {}), "starved": _starved_view(entry)})
    ]
    saturated = cores_busy is not None and host_cpu_count and cores_busy >= _SATURATION_SHARE * host_cpu_count
    summary = {
        "cores_busy": cores_busy,
        "host_cpu_count": host_cpu_count,
        "saturated": bool(saturated),
        "pinned_elements": pinned,
    }
    if host_physical_cores is not None:
        summary["host_physical_cores"] = host_physical_cores
    # UX-2630: host CPU the building elements' slots draw through `buildbox-fuse`, outside `cores_busy`.
    fuse_us = (cpu_time.get("sandbox_daemons") or {}).get("fuse_cpu_us")
    if isinstance(fuse_us, (int, float)) and fuse_us and wall_span and cores_busy is not None:
        summary["file_view_cores"] = fuse_us / 1e6 / wall_span
    return summary


def resource_profile(native_report: dict) -> dict:
    """The two capacity scalars a store row carries, from aggregates only.

    `UX-296`. These were derived at *read* time by parsing every
    snapshot's whole `plane2.json` - measured 1.17 GB of RSS to view a
    2 MB neighbour, because the store aggregate re-parsed each monolith
    to reach exactly these two numbers. Both come out of sections the
    capture already computes:

    - `cores_busy` from `cpu_time.per_element` against `wall_span_s`,
      by the same function the per-run capacity advice is conditioned
      on, so the aggregate and the advice cannot disagree;
    - peak RSS as a **maximum over processes**, never a sum - two
      processes that peaked at different moments never held the total
      between them (`UX-63`).

    Neither reads `processes`, which is the 95% of the document nobody
    consumes (`UX-297`) - so a capture can write this beside its report
    and no reader ever has to open the big file again.

    Empty when the report cannot answer, which is the same absence a
    capture predating this leaves.
    """
    summary = summarize_plane2_capacity(native_report) or {}
    profile = {}
    if summary.get("cores_busy") is not None:
        profile["cores_busy"] = summary["cores_busy"]
    per_element = ((native_report.get("peak_memory") or {}).get("per_element")) or {}
    peaks = [entry.get("peak_rss_kb") for entry in per_element.values() if entry.get("peak_rss_kb")]
    if peaks:
        profile["peak_rss_bytes"] = kb_to_bytes(max(peaks))
    if peaks:  # UX-3042: `{}` for a build with no job past the floor, no key for a capture that never looked
        memory = native_report["peak_memory"]
        profile["element_job_sizes"] = memory.get("element_job_sizes") or {}
        profile["unsized_binaries"] = memory.get("unsized_binaries") or []
        profile["job_sizes_whole"] = not (
            native_report.get("lost_records")
            # UX-3001: where opens are recorded, a refused process line is counted with the blocks
            or any((native_report.get("unreadable") or {}).get(key) for key in ("trace_lines", "opens_blocks"))
            or not all(element.endswith(".bst") for element in profile["element_job_sizes"])  # several under one tag
        )
    return profile


def _allows_clause(constraint: dict, knee_range_top: Optional[int] = None) -> str:
    if constraint['name'] == 'host_cores':
        return f"the host's cores allow {constraint['allows']}"
    if constraint['name'] == 'graph' and sweep_curve.at_edge(constraint['allows'], knee_range_top):
        return f"the graph shows no knee within {constraint['allows']}"
    return f"the {constraint['name']} allows {constraint['allows']}"


def capacity_verdict_sentence(
    builders: int,
    plane2_capacity: dict,
    constraints: list,
    binding: dict,
    knee_range_top: Optional[int] = None,
) -> str:
    """UX-1143: the recommendation as one sentence - what to set, and why the binding constraint binds."""
    host_cores, cores_busy = plane2_capacity['host_cpu_count'], plane2_capacity['cores_busy']
    recommended = binding['allows']
    if recommended == builders:
        action = f"Keep {_count(builders, 'builder')}"
    elif recommended > builders:
        action = f"Try {_count(recommended, 'builder')}, up from {builders}"
    else:
        action = f"Lower builders from {builders} to {recommended}"
    view = plane2_capacity.get('file_view_cores') or 0.0
    per = (cores_busy + view) / builders
    drew = f"drew {per:.2f} cores" + (", its buildbox-fuse included" if view else "")
    if binding['name'] == 'host_cores':
        why = (
            f"the host's {_count(host_cores, 'core')} cap it; the CPU alone could feed "
            f"{binding['clamped_from']}, at {per:.2f} cores per building element"
        )
    elif binding['name'] == 'CPU':
        why = f"each building element {drew}, so the host's {_count(host_cores, 'core')} feed {recommended}"
    elif binding['name'] == 'graph':
        why = f"the graph binds — {sweep_curve.knee_reason(recommended, knee_range_top).split(':')[0]}"
    else:
        why = f"{binding['name']} binds at {recommended}"
    others = [c for c in constraints if c is not binding]
    rest = "; " + ", ".join(_allows_clause(c, knee_range_top) for c in others) if others else ""
    tail = " — a hypothesis to time, not a setting to apply" if recommended > builders else ""
    return f"{action}: {why}{rest}{tail}."


def compute_capacity_recommendation(
    plane2_capacity: dict,
    memory_envelope: dict,
    knee: Optional[int],
    knee_range_top: Optional[int] = None,
    builders: Optional[int] = None,
    native_max_jobs: Optional[int] = None,
    built_elements: Optional[int] = None,
) -> dict:
    """UX-09, finally answered: what should `--builders` and `--max-jobs`
    be, and which constraint is the reason (`UX-116`).

    Every input has been measured for rounds and reported in a different
    block: the sweep's scheduling knee (how many builders the *graph*
    can use), Plane 2's aggregate cores-busy (how much CPU the elements
    actually draw at their current `-j`), `UX-104`'s memory envelope per
    builders value, and the host's core count. What was missing is the
    sentence that intersects them - the difference between four blocks a
    reader must reconcile and the one recommendation they came for.

    **How the CPU ceiling is derived.** At the observed `builders`, the
    run drew `cores_busy` cores; that is `cores_busy / builders` per
    concurrently-building element, measured rather than assumed. The
    number of builders the host's cores can feed at that draw is
    `host_cores * builders / cores_busy`, floored. It is an average over
    the whole run, not over the contended window, so it is a guide and
    the payload says so. `UX-861`: the ratio can put that figure above
    the host's own cores, which is never a recommendation - it is
    clamped to `host_cpu_count`, and the constraint row keeps the
    unclamped figure as `clamped_from` so the reason stays legible.

    **What it will not do.** It never recommends a value it has no
    measurement for, and it does not try configurations - one capture
    in, one recommendation out. `UX-09`'s real timing table remains the
    ground truth this is checked against, not something this replaces.

    Returns `{}` when Plane 2 cannot answer - the same bar `UX-83` uses,
    because a recommendation resting on a missing `cores_busy` is a
    guess wearing a measurement's clothes.
    """
    cores_busy = (plane2_capacity or {}).get('cores_busy')
    host_cores = (plane2_capacity or {}).get('host_cpu_count')
    if cores_busy is None or not host_cores or not builders or builders <= 0:
        return {}
    if built_elements is not None and built_elements < builders:
        return _withheld_recommendation(plane2_capacity, builders, native_max_jobs, built_elements)

    constraints = []
    if knee:
        constraints.append(
            {
                'name': 'graph',
                'allows': knee,
                'reason': sweep_curve.knee_reason(knee, knee_range_top),
            }
        )
    # UX-2630: a slot also draws the CPU of the `buildbox-fuse` that serves its files.
    view = plane2_capacity.get('file_view_cores') or 0.0
    drawn = cores_busy + view
    cpu_allows = int(host_cores * builders / drawn) if drawn > 0 else None
    if cpu_allows is not None:
        cpu_allows = max(cpu_allows, 1)  # drawing more than the host has still builds one at a time
        # UX-861: the ratio is derived from a whole-run average, so it can
        # exceed the host's own cores - a figure above what the machine
        # has is never the recommendation, whatever the arithmetic says.
        clamped_from = cpu_allows if cpu_allows > host_cores else None
        if clamped_from:
            cpu_allows = host_cores
        constraint = {
            # UX-1246: a clamped row is bound by UX-861's host-core policy, not by a CPU measurement.
            'name': 'host_cores' if clamped_from else 'CPU',
            'allows': cpu_allows,
            'reason': (
                f"{drawn:.2f} of {hostinfo.core_denominators(host_cores, (plane2_capacity or {}).get('host_physical_cores'))} "
                f"core{'' if host_cores == 1 else 's'} busy at builders={builders}, i.e. {drawn / builders:.2f} cores per "
                "concurrent element" + (f", {view / builders:.2f} of them buildbox-fuse serving files" if view else "")
            ),
        }
        if clamped_from:
            constraint['clamped_from'] = clamped_from
        constraints.append(constraint)
    memory_allows = _memory_allows(memory_envelope)
    if memory_allows:
        constraints.append(
            {
                'name': 'memory',
                'allows': memory_allows['allows'],
                'reason': memory_allows['reason'],
            }
        )

    if not constraints:
        return {}
    # The CPU-derived row wins a tie, as 'CPU' did by sorting first.
    binding = min(constraints, key=lambda c: (c['allows'], c['name'] not in ('CPU', 'host_cores'), c['name']))
    pinned = (plane2_capacity or {}).get('pinned_elements') or []
    return {
        'verdict': capacity_verdict_sentence(builders, plane2_capacity, constraints, binding, knee_range_top),
        'builders': builders,
        'native_max_jobs': native_max_jobs,
        'host_cpu_count': host_cores,
        'cores_busy': cores_busy,
        'constraints': constraints,
        'binding_constraint': binding['name'],
        'recommended_builders': binding['allows'],
        'builders_change': binding['allows'] - builders,
        'pinned_elements': pinned,
        # UX-14, inherited rather than re-invented: the sweep replays the
        # durations it observed and does not model contention, so a knee
        # is what the *schedule* could do with more builders, not what
        # this host would.
        'caveat': (
            "Derived from this run's shape: the sweep replays observed durations "
            "and does not model contention, and cores-busy is an average "
            "over the whole run rather than over the contended window. One capture "
            "in, one recommendation out — no configuration was tried."
        ),
    }


def _withheld_recommendation(plane2_capacity: dict, builders: int, native_max_jobs, built_elements: int) -> dict:
    """`UX-1324`: fewer built elements than builders measure no bound at `builders`, so none is recommended."""
    reason = (
        f"Builders recommendation withheld: this run built {_count(built_elements, 'element')}, "
        f"too few to measure a bound for {_count(builders, 'builder')}."
    )
    return {
        'verdict': reason,
        'builders': builders,
        'native_max_jobs': native_max_jobs,
        'host_cpu_count': plane2_capacity['host_cpu_count'],
        'cores_busy': plane2_capacity['cores_busy'],
        'constraints': [],
        'binding_constraint': None,
        'recommended_builders': None,
        'builders_change': None,
        'pinned_elements': plane2_capacity.get('pinned_elements') or [],
        'withheld': {'built_elements': built_elements, 'reason': reason},
        'caveat': "A bound needs at least as many built elements as builders; a cold-cache capture builds them all.",
    }


def compute_agent_sizing(result, builders: Optional[int] = None) -> dict:
    """UX-1254: builders, cores and memory for this build on this host, each read off the section it links."""
    rec = getattr(result, 'capacity_recommendation', None) or {}
    plane2 = getattr(result, 'plane2_capacity', None) or {}
    envelope = getattr(result, 'memory_envelope', None) or {}
    host = getattr(result, 'utilization_envelope', None) or {}
    graph = next((c['allows'] for c in rec.get('constraints') or [] if c.get('name') == 'graph'), None)
    observed = rec.get('builders') or builders
    recommended = rec.get('recommended_builders')
    sized = {
        'recommended': recommended,
        'graph_ceiling': graph,
        # UX-1274: a ceiling at the range's top is no knee, and the card says so.
        'swept_to': len(rec.get('sweep') or []) or None,
        'observed': observed,
        'source': 'capacity_recommendation' if rec else None,
    }
    cores = None
    if plane2.get('cores_busy') is not None:
        peak = host.get('busy_cores_p95') if host.get('available') else None
        cores = {
            'average': plane2['cores_busy'],
            'peak': peak,
            'host': plane2.get('host_cpu_count'),
            'source': 'capacity_recommendation' if rec else 'cpu_time',
            'peak_source': 'utilization_envelope' if peak is not None else None,
        }
    memory = None
    # The envelope needs the host's RAM; the per-element peak does not, so a capture without it still sizes.
    per_element, basis = envelope.get('largest_element_peak_bytes'), 'envelope'
    if not per_element:
        per_element = resource_profile(getattr(result, 'plane2_report', None) or {}).get('peak_rss_bytes')
        basis = 'process_peak'
    count = recommended or observed
    if per_element and count:
        # UX-1272: an element's peak bounds it from above; one process's peak bounds it in neither direction.
        memory = {
            'per_element_bytes': per_element,
            'builders': count,
            'bytes': per_element * count,
            'basis': basis,
            'bound': 'upper' if basis == 'envelope' else 'none',
            'source': 'peak_memory',
        }
    missing = [name for name, value in (('cores', cores), ('memory', memory)) if value is None]
    absence = None
    if missing:
        two = len(missing) == 2
        if getattr(result, 'plane2_report', None) is None:
            why = f"{'need' if two else 'needs'} Plane 2, {plane2_shape.why_absent(getattr(result, 'plane2_absence', None))}"
        else:
            why = f"{'were' if two else 'was'} not measured by this capture"
        absence = f"{' and '.join(missing).capitalize()} {why}."
    return {'builders': sized, 'cores': cores, 'memory': memory, 'absence': absence}


def compute_ready_set_width(replay_scheduler) -> Optional[int]:
    """UX-1005 track A: the graph's own ready-set width - the most tasks
    ever simultaneously ready to run, from a replay given effectively
    unlimited `PROCESS` capacity (the task count) so nothing queues on
    capacity and the peak concurrency is purely the dependency graph's
    shape and durations - both real Plane 1 evidence, unlike `max_jobs`/
    `native_max_jobs`, which say what BuildStream or a recipe was told,
    not what the graph offers. `None` with no tasks to replay.
    """
    tasks = getattr(replay_scheduler, 'tasks', None)
    if not tasks:
        return None
    capacities = dict(compute_default_capacities(replay_scheduler.run_context))
    capacities['PROCESS'] = len(tasks)
    result = replay_scheduler.replay(capacities=capacities)
    # A delta-per-instant count, not a sorted event list: a start and a
    # finish landing on the same microsecond net to zero before either
    # is counted, which is `finish_us` exclusive without a tie-break sort.
    delta = collections.Counter()
    for task in result.scheduled_tasks:
        delta[task.start_us] += 1
        delta[task.finish_us] -= 1
    running = peak = 0
    for instant in sorted(delta):
        running += delta[instant]
        peak = max(peak, running)
    return peak or None


def with_own_sweep(recommendation: dict, sweep: Optional[tuple]) -> dict:
    """UX-1363: builders from the safe cap beside this run's `(walls from 1 builder up, knee)`.

    The safe cap never stands alone (no sweep, no builders figure), and the replay holds durations
    fixed, so a knee above the cap is a graph-only what-if, never the recommendation.
    """
    walls, knee = sweep or (None, None)
    safe_cap = recommendation.get('safe_builder_cap')
    builders = safe_cap if safe_cap and knee else None
    what_if = knee if builders and knee > builders else None
    return (
        dict(recommendation, builders=builders, sweep_knee=knee, sweep_walls_us=walls, graph_only_knee=what_if)
        if recommendation
        else {}
    )


#: BuildStream's `userconfig.yaml` `builders` (UX-09).
BST_DEFAULT_BUILDERS = 4


#: UX-4525: cores the chain alone can fill, where several elements at once crowd them and a pool was read to pay
#: (UX-4524, 8 CPUs: 6% faster to 1% slower). On 4 it saved nothing (UX-4520); 5 to 7, and 16 and more, are not read.
CROWDED_HOST_CPUS = range(8, 16)


def host_regime(host_cpu_count: Optional[int], chain_max_jobs: Optional[int]) -> Optional[str]:
    """UX-1368: `small` when the chain's own width fills the host, `serial` for a `-j1` chain, else `fat`."""
    if not host_cpu_count or not chain_max_jobs:
        return None
    if chain_max_jobs >= host_cpu_count:
        return 'small'
    return 'serial' if chain_max_jobs == 1 else 'fat'


def jobserver_label(jobserver: Optional[dict]) -> Optional[str]:
    """UX-1368: `off`, `auto` or the pinned ceiling a capture ran under; `None` when the capture predates the field."""
    if not jobserver:
        return None
    mode = jobserver.get('mode')
    return str(jobserver.get('ceiling') or 'n') if mode == 'n' else mode


#: UX-2015: a chain element busy under this share of its declared width, on a pool shared by builders past the CPUs.
#: UX-2009 read giant.bst 5.1 of 8 under auto32 against 7.2 under off32 (x64, 8 CPUs).
_STARVED_BY_BUILDERS_SHARE = 0.75


def builders_starve_chain(run_context, element: str, cores_busy, declared) -> Optional[str]:
    """UX-2015's one line, or None: builders past the usable CPUs on a pool, and a chain element below its width."""
    mode = jobserver_label(getattr(run_context, 'jobserver', None))
    builders = getattr(run_context, 'max_jobs', None)
    known = [c for c in (getattr(run_context, 'host_cpu_count', None), getattr(run_context, 'cpu_budget', None)) if c]
    cpus = min(known) if known else None
    if mode in (None, 'off') or not builders or not cpus or builders <= cpus:
        return None
    if cores_busy is None or not declared or cores_busy >= declared * _STARVED_BY_BUILDERS_SHARE:
        return None
    return (
        f"{builders} builders on {cpus} usable CPUs under --jobserver {mode}: {element} on the critical path "
        f"kept {cores_busy:.1f} of its declared {declared} cores busy; this capture does not say why; "
        f"the sizing rule would use {safe_builder_cap(cpus, declared)} builders"
    )


def _starved_steps(entry: ElementJoin, run_context, memory_envelope, scaling, slots_rank=False) -> list:
    """`_recommend`'s steps for a declared element, then UX-2015's line when its chain is starved by builders."""
    steps = _recommend(entry, memory_envelope, scaling, slots_rank) if entry.declared else []
    starved = entry.on_critical_path and builders_starve_chain(
        run_context, entry.element, entry.cores_busy, entry.resolved_jobs
    )
    return steps + ([{'id': 'builders-starve-chain', 'severity': SEVERITY_HIGH, 'text': starved}] if starved else [])


def size_by_regime(
    recommendation: dict,
    regime: Optional[str],
    configured: tuple,
    capacity: Optional[dict] = None,
) -> dict:
    """UX-1368: every approach sized for this host, and the one proposed.

    `configured` is `(builders, max-jobs, jobserver label)` as run. Only a fat host (cores above a
    wide chain's max-jobs) has idle cores for `--jobserver auto` to lend; elsewhere builders come
    from `capacity` (the capacity recommendation), else the replay knee, with the jobserver off, or on
    where two or more elements crowd `CROWDED_HOST_CPUS` (`crowded`, UX-4525). A
    capacity of 0 (nothing fits) proposes nothing; a count past the sweep has no replay wall.
    """
    walls, knee, host = (
        recommendation.get('sweep_walls_us'),
        recommendation.get('sweep_knee'),
        recommendation.get('host_cpu_count'),
    )
    if not regime or not walls or not knee or not host:
        return recommendation
    builders, max_jobs, mode = configured
    capacity = capacity or {}
    fits = capacity.get('recommended_builders')
    source = 'capacity' if fits is not None else ('knee, capacity withheld' if 'withheld' in capacity else 'knee')
    default_jobs = min(host, BST_MAX_JOBS_CEILING)
    replayed = min(knee if fits is None else fits, host)
    if regime == 'small' and host in CROWDED_HOST_CPUS and replayed > 1:
        regime = 'crowded'
    approaches = [
        {
            'name': 'off',
            'builders': replayed,
            'max_jobs': min(max_jobs or default_jobs, host),
            'jobserver': 'off',
        },
        {
            'name': 'auto',
            'builders': replayed if regime == 'crowded' else recommendation['safe_builder_cap'],
            'max_jobs': min(max_jobs or default_jobs, host) if regime == 'crowded' else max_jobs or default_jobs,
            'jobserver': 'auto',
        },
        {'name': 'defaults', 'builders': BST_DEFAULT_BUILDERS, 'max_jobs': default_jobs, 'jobserver': 'off'},
    ]
    seen = {(a['builders'], a['max_jobs'], a['jobserver']) for a in approaches}
    if builders and max_jobs and (builders, max_jobs, mode) not in seen:
        approaches.insert(2, {'name': 'configured', 'builders': builders, 'max_jobs': max_jobs, 'jobserver': mode})
    proposed = None if fits == 0 else ('auto' if regime in ('fat', 'crowded') else 'off')
    for approach in approaches:
        count = approach['builders']
        approach['replay_wall_us'] = walls[count - 1] if count and count <= len(walls) else None
        approach['proposed'] = approach['name'] == proposed
    chosen = next((a for a in approaches if a['proposed']), {'builders': None, 'max_jobs': None})
    sized: dict = dict(recommendation, regime=regime, approaches=approaches, jobserver=proposed)
    sized.update(
        builders=chosen['builders'], max_jobs=chosen['max_jobs'], configured=configured, builders_source=source
    )
    if regime != 'fat' or proposed is None:
        sized['graph_only_knee'] = None
    if fits == 0:
        sized['refused'] = capacity.get('verdict') or "the capacity recommendation finds no builders count that fits"
    return sized


#: UX-2006: two critical chains ready together need two builders (run 47990286182: +47.7% -> +1.1%).
SAFE_BUILDERS_MIN = 2


def safe_builder_cap(
    host_cpu_count: int, critical_path_max_jobs: Optional[int], ready_set_width: Optional[int] = None
) -> Optional[int]:
    """The cores the critical path's element leaves free, floored at `SAFE_BUILDERS_MIN` (never past the ready set)."""
    if not critical_path_max_jobs:
        return None
    floor = min(SAFE_BUILDERS_MIN, ready_set_width) if ready_set_width else SAFE_BUILDERS_MIN
    return max(floor, 1, host_cpu_count - critical_path_max_jobs)


def compute_builder_pool_recommendation(
    ready_set_width: Optional[int],
    host_cpu_count: Optional[int],
    critical_path_max_jobs: Optional[int],
    calibrated_cores: Optional[int] = None,
    memory: Optional[tuple] = None,
) -> dict:
    """UX-1005 track A: a builder count and a pool size, each with the
    reading it came from.

    **Builders.** The ready-set width is the naive answer and can
    starve the critical path, as
    measured on a Graviton `13-mixed-graph` (giant.bst 8 wide, 24 single-
    core siblings, 3 repeats, cold cache): 4 builders wall ~143s/host CPU
    1160s; 32 builders wall ~208s/host CPU 1180s (giant's own "Running
    commands" stretched to 198s); 32 + auto 182s/1275s (giant 161s) -
    wider builders drew more host CPU for a *slower* wall, because 33
    jobs contended 16 cores. So a safe cap travels beside the ready-set
    figure: no more builders than the cores the critical path's own
    `max-jobs` element leaves free.

    **Pool.** `UX-1004`'s recorded knee (`$BGA_CALIBRATED_CORES`, the width
    calibration's "knee: width N" reading for this host) when supplied;
    otherwise `host_cpu_count`, labelled uncalibrated rather than
    presented as the same reading.

    **Memory (UX-1134).** `memory` is `(peak_rss_bytes per element, host
    MemTotal bytes)`; when the largest per-job peak x (`pool_size` +
    `MEMORY_RESERVE_JOBS`) exceeds host memory a `memory_bound` entry names
    the element and the job count that fits with that reserve free.

    `{}` with no ready-set width or host core count - a recommendation
    needs both.
    """
    if not ready_set_width or not host_cpu_count:
        return {}
    safe_cap = safe_builder_cap(host_cpu_count, critical_path_max_jobs, ready_set_width)
    if calibrated_cores:
        pool_size = min(calibrated_cores, host_cpu_count)
        pool_reading = f"the calibrated knee ({_count(calibrated_cores, 'effective core')})"
    else:
        pool_size = host_cpu_count
        pool_reading = (
            f"host_cpu_count ({host_cpu_count}) — no calibrated knee supplied "
            "via $BGA_CALIBRATED_CORES, so this is uncalibrated"
        )
    memory_bound = None
    peaks, host_memory = memory or (None, None)
    if peaks and host_memory:
        element, peak = max(peaks.items(), key=lambda item: item[1])
        if peak > 0 and peak * (pool_size + MEMORY_RESERVE_JOBS) > host_memory:
            memory_bound = {
                'element': element,
                'peak_bytes': peak,
                'pool_size': pool_size,
                'host_memory_bytes': host_memory,
                'reserve_jobs': MEMORY_RESERVE_JOBS,
                'fit_jobs': max(1, host_memory // peak - MEMORY_RESERVE_JOBS),
            }
    return {
        'ready_set_width': ready_set_width,
        'memory_bound': memory_bound,
        'ready_set_reading': "the replay's ready-set width",
        'safe_builder_cap': safe_cap,
        'critical_path_max_jobs': critical_path_max_jobs,
        'host_cpu_count': host_cpu_count,
        'pool_size': pool_size,
        'pool_reading': pool_reading,
        'caveat': (
            "Builders past the safe cap read slower (13-mixed-graph, "
            "16 cores: auto 182 s at 32, 118.3 s at 8); the cap is the "
            "cores the critical-path element's own max-jobs leaves free."
        ),
    }


def _memory_allows(memory_envelope: dict) -> Optional[dict]:
    """The largest builders value whose envelope fits in the host's RAM.

    `None` rather than a number when the envelope was never computed, so
    a missing measurement cannot masquerade as an unbounded ceiling.
    """
    envelope = memory_envelope or {}
    projections = envelope.get('projections') or []
    if not projections:
        return None
    fitting = [p['builders'] for p in projections if p['fits']]
    if not fitting:
        return {
            'allows': 0,
            'reason': (
                f"no builders value fits: even one element of this shape peaks at "
                f"~{envelope['largest_element_peak_bytes'] / GIB:.1f} GB "
                f"against {envelope['host_memory_bytes'] / GIB:.1f} GB of RAM"
            ),
        }
    largest = max(fitting)
    measured = envelope.get('elements_measured')
    return {
        'allows': largest,
        'reason': (
            f"the {largest}-builder envelope fits in "
            f"{envelope['host_memory_bytes'] / GIB:.1f} GB"
            + (
                f" (measured over {measured} element peak{'' if measured == 1 else 's'}, "
                f"so it says nothing above {measured})"
                if measured and largest >= measured
                else ""
            )
        ),
    }


#: `UX-677`: how many `UX-675` host-CPU-sample intervals must overlap an
#: element's own BUILD span before its row gets a number rather than a
#: refusal. Measured on `tests/fixtures/host_cpu` (2s sampling, 12
#: intervals over the whole run): the two zero-duration structural
#: elements see 0 overlapping intervals; the eleven real spans range
#: from 1 (`app.bst`, 1.95s - barely inside one 2s gap) through 2 (six
#: elements at ~2-3s) to 5 (`core.bst`, 10s). One interval is a single
#: delta that can extend well past the element's own duration and say
#: nothing about it in particular; two is the floor at which a reading
#: is actually inside the span more than once.
MIN_HOST_SAMPLES_IN_SPAN = 2


def compute_max_jobs_advice(
    host_samples: dict,
    tasks: list[dict],
    max_jobs: dict,
    memory: Optional[tuple] = None,
    pinned_elements: Optional[set] = None,
) -> dict:
    """UX-677: per-element `max-jobs`, under the no-overcommit constraint.

    Joins `UX-675`'s raw host CPU series directly to each element's own
    BUILD span - not `UX-676`'s `underutilized_intervals`/
    `overcommitted_intervals`, which are ranked and capped at 40 rows
    and so are a *sample* of the windows; reading them here would be an
    instrument reading a proxy for the series itself.

    **The constraint.** At every instant, the sum of the `max-jobs`
    recommended for the elements building then must not exceed the
    host's cores. `local_max_concurrency(e)` - the most elements ever
    building at once in a host-sample interval e's own span touches - is
    at least the concurrency at every instant inside that span, so
    `recommended_max_jobs(e) = host_cores // local_max_concurrency(e)`
    means each of the `concurrency(t)` elements building at any instant
    `t` contributes at most `host_cores // concurrency(t)`, and their
    sum is at most `host_cores`.

    **Thin evidence.** An element whose span touches fewer than
    `MIN_HOST_SAMPLES_IN_SPAN` intervals gets a stated refusal instead
    of a number - a recommendation resting on one reading is a guess
    wearing a measurement's clothes (the same bar `UX-83` uses).

    **Memory.** `memory` is `(peak_rss_bytes, host_memory_bytes)` - the
    two always travel together, so `UX-847`'s `pinned_elements` shares
    the slot rather than pushing the signature past five (`PLR0913`).
    When `peak_rss_bytes` is known for every element building alongside
    e at some instant in its span, and their sum there exceeds
    `host_memory_bytes`, e also gets a refusal: no `max-jobs` value
    un-spends memory already measured spent.

    **Pinned.** `UX-847`: `pinned_elements` (UX-842's own `-j1` reading,
    passed through by the caller) overrides every other refusal - a
    number here would be a recommendation the mode already refuses to
    apply (Direction 20 argument 1: a pin is a declaration, not a
    misconfiguration to correct).
    """
    from .utilisation.envelope import intervals as _intervals
    from .utilisation.envelope import wall_samples as _wall_samples

    peak_rss_bytes, host_memory_bytes = memory or (None, None)
    windows = _intervals(_wall_samples(host_samples or {}))
    cores = windows[-1].get("cores") if windows else None
    if not windows or not cores:
        return {}

    def _building(window: dict) -> set:
        return {t["element"] for t in tasks if t["start_us"] < window["end_us"] and t["finish_us"] > window["start_us"]}

    pinned_elements = pinned_elements or set()
    elements = []
    for task in tasks:
        uid = task["element"]
        current = max_jobs.get(uid)
        span = [w for w in windows if task["start_us"] < w["end_us"] and task["finish_us"] > w["start_us"]]
        row = {"element": uid, "current_max_jobs": current, "samples_in_span": len(span)}
        if uid in pinned_elements:
            row["refusal"] = "pinned by the project"
            row["recommended_max_jobs"] = None
            elements.append(row)
            continue
        if len(span) < MIN_HOST_SAMPLES_IN_SPAN:
            row["refusal"] = (
                f"only {_count(len(span), 'host CPU sample interval')} fall "
                f"inside this element's BUILD span — "
                f"{MIN_HOST_SAMPLES_IN_SPAN} needed"
            )
            row["recommended_max_jobs"] = None
            elements.append(row)
            continue
        local_max = max(len(_building(w)) for w in span)
        recommended = max(1, cores // local_max)
        overlap_rss = None
        if peak_rss_bytes:
            for w in span:
                building = _building(w)
                if all(peak_rss_bytes.get(e) is not None for e in building):
                    total = sum(peak_rss_bytes[e] for e in building)
                    overlap_rss = total if overlap_rss is None else max(overlap_rss, total)
        row.update(
            {
                "local_max_concurrency": local_max,
                "recommended_max_jobs": recommended,
                "max_jobs_change": (recommended - current if current is not None else None),
                "peak_rss_bytes": (peak_rss_bytes or {}).get(uid),
                "overlap_peak_rss_bytes": overlap_rss,
                "refusal": None,
            }
        )
        if host_memory_bytes and overlap_rss is not None and overlap_rss > host_memory_bytes:
            row["refusal"] = (
                f"elements building alongside it peaked at "
                f"{overlap_rss} bytes together, over the "
                f"{host_memory_bytes}-byte host — no max-jobs value "
                f"un-spends memory already measured spent"
            )
            row["recommended_max_jobs"] = None
        elements.append(row)

    return {"min_samples_in_span": MIN_HOST_SAMPLES_IN_SPAN, "host_cores": cores, "elements": elements}


#: UX-847: which `jobserver_decisions` decisions mean "this element
#: joined the pool", for the `jobserver.per_element` enum below - both
#: read as `yes` there, because that block asks only whether the
#: element is drawing from the shared pool, not how it is capped.
_JOBSERVER_JOINED_DECISIONS = ("joined", "capped_pending")


def compute_jobserver_shares(ledger_rows: list, capacity: Optional[int]) -> tuple:
    """UX-847: `(tokens_idle_share, tokens_starved_share)` over the
    `PoolController` ticks in `ledger_rows` - rows carrying `action`
    (UX-845's `tick()`), never a wrapper's `event` row (UX-846), which
    is not a control step and is skipped rather than misread as one.

    `tokens_idle_share`: ticks with `busy_cores < capacity - 1` and
    `pool > 0` - tokens on offer, nothing claiming them.
    `tokens_starved_share`: the same busy-cores reading with `pool == 0`
    - cores idle while the pool itself is empty. `(0.0, 0.0)` with no
    ticks or an unknown capacity.
    """
    ticks = [row for row in ledger_rows or [] if isinstance(row, dict) and "action" in row]
    if not ticks or not capacity:
        return 0.0, 0.0
    idle = starved = 0
    for row in ticks:
        busy, pool = row.get("busy_cores"), row.get("pool")
        if busy is None or pool is None or not (busy < capacity - 1):
            continue
        if pool > 0:
            idle += 1
        elif pool == 0:
            starved += 1
    total = len(ticks)
    return idle / total, starved / total


def jobserver_verdict(
    joined: Optional[str],
    peak: Optional[int],
    max_jobs: Optional[int],
    slots: Optional[dict] = None,
    undrawn: Optional[bool] = None,
) -> Optional[str]:
    """UX-1012: `drew` only when joined and the peak width exceeded the
    element's own `max-jobs`; `yes` alone is the offer. `held` reads as
    itself; `None` when a joined element has no peak or no `max-jobs`.
    UX-1008: `pinned`/`unknown_kind` with a peak over `max-jobs + 1`
    read `outside the pool`; the rest read as themselves.
    UX-3742: `slots`, the element's row of `jobserver_slots`, answers `drew` itself where a client held a token, whatever
    `max-jobs` is. UX-3943: at a peak over `max-jobs` with no client that held one, more CPU than the slots no one named
    can hold (`undrawn`) reads `outside the pool`; less is not known, a cargo or rustc keeps no count, and in a capture
    that counts no clients at all (`undrawn` None) the peak answers.
    UX-4521: a client that waited for a slot and never held one asked for it: `waited, got none`."""
    if joined in ("pinned", "unknown_kind"):
        if peak is not None and max_jobs is not None and peak > max_jobs + 1:
            return "outside the pool"
        return joined
    if joined != "yes":
        return joined
    held, unread = (slots or {}).get("slots_peak"), (slots or {}).get("unread")
    if held:
        return "drew"
    if peak is not None and max_jobs is not None and peak > max_jobs:
        if undrawn:
            return "outside the pool"
        return "drew" if undrawn is None else None
    if unread or (held is None and None in (peak, max_jobs)):  # one that was killed may have held some
        return None
    if held == 0 and (slots or {}).get("wait_us"):
        return "waited, got none"
    return "offered, not drawn"


def compute_jobserver_per_element(
    elements: list,
    decision_rows: list,
    tokens_by_element: Optional[dict] = None,
    peak_by_element: Optional[dict] = None,
    admission_wait_by_element: Optional[dict] = None,
    project_max_jobs: Optional[int] = None,
    slots_by_element: Optional[dict] = None,
    undrawn: Optional[dict] = None,
) -> dict:
    """UX-847: per-element `joined` (yes/pinned/held/unknown_kind) and
    the wrapper's own held-token stats, keyed by every element Plane 1
    saw - not only the ones `jobserver_decisions` named, so an element
    the shim never wrote a decision for (a capture older than UX-842,
    or one that built nothing under a sandbox) reads `unknown_kind`
    rather than being silently dropped from the table.

    `held` (UX-846) wins over a `joined`/`capped_pending` decision - a
    tool that held its own tokens instead of reading the pipe is the
    more specific fact - but never over `pinned`: Direction 20 argument
    1 makes `-j1` never join, so a pin sourced from BuildStream's own
    argv outranks a wrapper pid match, which is inference.

    `decision` alone decides `yes` - a table-less kind that spent
    `JOBS` (`jobs_env`, UX-859) reads `joined`/`capped_pending` exactly
    as a table kind does, so it needs no policy name of its own here.

    UX-3940: `held` is a tool that wrote what it held, never one that only ran. An element that ran and has no row,
    where a row no one could name may be its own, reads `None`. A sandbox of the element's own build root speaks
    for it before one with none (an integration sandbox), and for one whose own is unnamed none does.
    """
    by_element: dict = {}
    known = set(elements)
    theirs: dict = {True: set(), False: set()}  # by whether the row has a build root: whose an unnamed one may be
    for row in decision_rows or []:
        uid = row.get("element")
        owners = row.get("candidates")
        if not uid or (row.get("qualified") is False and uid not in known):  # the shim's tag is no name
            theirs[bool(row.get("build_root"))].update(owners if owners and isinstance(owners, list) else known)
        elif uid not in by_element or row.get("build_root") or not by_element[uid].get("build_root"):
            by_element[uid] = row
    tokens_by_element = tokens_by_element or {}
    peak_by_element = peak_by_element or {}
    admission_wait_by_element = admission_wait_by_element or {}
    per_element = {}
    for uid in elements:
        decision_row = by_element.get(uid)
        rooted = bool((decision_row or {}).get("build_root"))
        untold = uid in peak_by_element and not rooted and uid in theirs[True]
        untold = untold or (uid in peak_by_element and decision_row is None and uid in theirs[False])
        decision_row = None if untold else decision_row
        decision = (decision_row or {}).get("decision")
        held = (tokens_by_element.get(uid) or {}).get("tokens_held_max") is not None
        joined: Optional[str]
        if decision == "pinned":
            joined = "pinned"
        elif held:
            joined = "held"
        elif untold:
            joined = None
        elif (
            decision_row is None or decision_row.get("kind") == "unknown" or decision not in _JOBSERVER_JOINED_DECISIONS
        ):
            joined = "unknown_kind"
        else:
            joined = "yes"
        held_stats = tokens_by_element.get(uid) or {}
        slots = (slots_by_element or {}).get(uid) or {}
        peak = peak_by_element.get(uid)
        max_jobs = (decision_row or {}).get("max_jobs")
        if max_jobs is None:
            max_jobs = project_max_jobs
        per_element[uid] = {
            "joined": joined,
            "peak_work_concurrency": peak,
            "max_jobs": max_jobs,
            "verdict": jobserver_verdict(joined, peak, max_jobs, slots, (undrawn or {}).get(uid)),
            "slots_peak": _measured(slots, "slots_peak", "unread"),
            "slot_time_us": _measured(slots, "slot_time_us", "unread"),
            "wait_us": _measured(slots, "wait_us", "unread", "wait_unread"),
            "lone_makes": slots.get("lone_makes"),
            "waits_unread": slots.get("wait_unread"),
            "clients_unread": slots.get("unread"),
            "tokens_held_p50": held_stats.get("tokens_held_p50"),
            "tokens_held_max": held_stats.get("tokens_held_max"),
            "admission_wait_us": admission_wait_by_element.get(uid),
        }
    return per_element


def jobserver_pinned(native_report: Optional[dict]) -> set:
    """The elements that a `-j1` pin holds, or may hold: the row's own, or each owner of a root it shares (UX-2187), or
    with neither each that ran with no row of its own build root (UX-3940)."""
    from .plane2 import jobserver_decisions

    rows = jobserver_decisions(native_report)
    ran = {row.get("element") for row in (native_report or {}).get("per_element_parallelism") or []}
    known = {row.get("element") for row in rows if row.get("build_root")}
    pinned: set = set()
    for row in (row for row in rows if row.get("decision") == "pinned"):
        name = row.get("element")
        may_be = {name} if row.get("qualified") is not False or name in ran else set()
        if name is None or (ran and name not in ran):  # the shim's tag, which an old row does not say it is
            may_be |= set(row.get("candidates") or ran - known)
        pinned |= may_be if row.get("build_root") else may_be - known  # an integration sandbox pins no build
    return pinned - {None}


def jobserver_decisions_lost(native_report: Optional[dict]) -> bool:
    """UX-1827: a pool ran and its decisions are null, their copy lost; absent is a report older than the key."""
    report = native_report or {}
    return bool(report.get("jobserver")) and report.get("jobserver_decisions", []) is None


def _withhold_unread(per_element: dict, decisions_lost: bool, ledger_unread: bool) -> None:
    """UX-1827: null what a lost file decides: every reading for the decisions; for the ledger, whether an element
    held tokens, which only a pin outranks."""
    for row in per_element.values():
        if decisions_lost:
            row.update(joined=None, verdict=None, max_jobs=None)
        elif ledger_unread and row["joined"] != "pinned":
            row.update(joined=None, verdict=None)


def _measured(slots: dict, key: str, *missing: str) -> Optional[int]:
    """`key`, a lower bound where some of its tools wrote none; None where that is all that is known."""
    return slots.get(key) or (None if any(slots.get(count) for count in missing) else slots.get(key))


def _longest(per_element: dict, key: str, *missing: str) -> list:
    """The three elements with the most `key`, `[{element, key, at_least}]`; one with under 10 ms of it is not named."""
    found = sorted(((-row[key], uid) for uid, row in per_element.items() if (row.get(key) or 0) >= 10_000))
    return [
        {"element": uid, key: -less, "at_least": any(per_element[uid].get(count) for count in missing)}
        for less, uid in found[:3]
    ]


def _slot_time_unnamed(per_element: dict, idle: dict) -> Optional[int]:
    """What left the pool less what the rows of `per_element` say was held, at least; None where the vault was
    not counted, or a gap between its ticks hides whether there was any."""
    if idle.get("held_us") is None:
        return None
    named = sum(row.get("slot_time_us") or 0 for row in per_element.values())
    if idle["held_us"] <= named and idle.get("gap_us", 1):
        return None
    return max(0, idle["held_us"] - named)


#: How far below the truth the vault's ticks may put what was out of it, in standard deviations.
_TICK_SIGMAS = 3


def jobserver_undrawn(native_report: dict, elements: list) -> dict:
    """UX-3943: `{element: True}` where its CPU beyond one core for the whole of its run is more than the slot time that no
    tool of `elements` names; else False, or None where the capture counts no clients. The ticks sample that time:
    one deviation of `beyond` drawn in holds shorter than a tick is `sqrt(tick * ceiling * beyond)` at most, and that of the
    holds they fell on is `held_error_us`."""
    slots = native_report.get("jobserver_slots") or {}
    rows, idle = slots.get("by_element") or {}, slots.get("idle") or {}
    rest = False if any(row.get("clients") or row.get("unread") for row in rows.values()) else None
    ceiling = (native_report.get("jobserver_pool") or {}).get("ceiling")
    tick, error = idle.get("tick_us"), idle.get("held_error_us")
    if ceiling is None or tick is None or error is None or None in (idle.get("held_us"), idle.get("gap_us")):
        return dict.fromkeys(elements, rest)
    named = sum((rows.get(uid) or {}).get("slot_time_us") or 0 for uid in set(elements))
    most = max(0, idle["held_us"] - named) + ceiling * idle["gap_us"]
    costs = native_report.get("binary_cost") or {}
    spans = {
        row.get("element"): row.get("element_span_s") for row in native_report.get("per_element_parallelism") or []
    }
    beyond = {
        uid: ((costs.get(uid) or {}).get("measured_cpu_us") or 0) - (spans.get(uid) or 0) * 1e6 for uid in elements
    }
    missed = {uid: _TICK_SIGMAS * math.sqrt(tick * ceiling * max(0, more) + error**2) for uid, more in beyond.items()}
    return {uid: True if spans.get(uid) and beyond[uid] > most + missed[uid] else rest for uid in elements}


def _pool_empty_share(series: list) -> Optional[float]:
    """UX-4522: the share of the controller's time, first tick to last, at which no slot was in the pool or lent from it."""
    whole = series[-1][0] - series[0][0] if series else 0
    if whole <= 0:
        return None
    return sum(after[0] - at for (at, slots), after in zip(series, series[1:]) if slots == 0) / whole


def compute_jobserver_block(
    native_report: dict,
    elements: list,
    tokens_by_element: Optional[dict] = None,
) -> Optional[dict]:
    """UX-847: `analyze/v6`'s additive `jobserver` block, pure over
    Plane 2's tracer report and Plane 1's element population. `None`
    when this run's Plane 2 report carries no mode - a run without
    `--jobserver` produces today's `analyze/v7` byte for byte.
    """
    if not native_report or not native_report.get("jobserver"):
        return None
    pool = native_report.get("jobserver_pool") or {}
    from .plane2 import jobserver_decisions, jobserver_reductions

    reductions = jobserver_reductions(native_report)  # UX-1524: published, or derived from a v3 raw ledger
    shares = reductions["jobserver_shares"]
    idle_share, starved_share = shares["tokens_idle_share"], shares["tokens_starved_share"]

    peak_by_element = {
        entry["element"]: entry.get("peak_work_concurrency")
        for entry in native_report.get("per_element_parallelism") or []
        if isinstance(entry, dict) and entry.get("element")
    }
    slots = native_report.get("jobserver_slots") or {}
    idle = slots.get("idle") or {}
    per_element = compute_jobserver_per_element(
        elements,
        jobserver_decisions(native_report),
        tokens_by_element,
        peak_by_element=peak_by_element,
        admission_wait_by_element=reductions["jobserver_admission_wait_by_element"],
        project_max_jobs=native_report.get("project_max_jobs"),
        slots_by_element=slots.get("by_element"),
        undrawn=jobserver_undrawn(native_report, elements),
    )
    _withhold_unread(per_element, jobserver_decisions_lost(native_report), "unreadable" in shares)
    return {
        "mode": pool.get("mode"),
        "pool_ceiling": pool.get("ceiling"),
        "tokens_idle_share": idle_share,
        "tokens_starved_share": starved_share,
        "pool_empty_share": _pool_empty_share(reductions["jobserver_pool_series"]),
        "pool_opened_with": native_report.get("jobserver_seed"),
        "pool_opening_bound": native_report.get("jobserver_seed_bound"),
        "slot_time_unused_us": idle.get("unused_us"),
        "unused_beside_tool_us": idle.get("beside_client_us"),
        "unused_with_no_tool_us": idle.get("no_client_us"),
        "pool_uncounted_us": idle.get("gap_us"),
        "slot_time_unnamed_us": _slot_time_unnamed(per_element, idle),
        "longest_holders": _longest(per_element, "slot_time_us", "clients_unread"),
        "longest_waits": _longest(per_element, "wait_us", "clients_unread", "waits_unread"),
        "per_element": per_element,
    }


# UX-739: the dispatch sentence. Both replays re-derive order from the
# graph and the builder budget by the same Part 18 LPT rule rather than
# keeping bst's own observed order, so that rule's own distance from real
# dispatch is shared by baseline and projected and cancels to first order.
_PRICE_DISPATCH_ASSUMPTION = (
    "Both the baseline and the projected replay re-derive dispatch order "
    "from the graph and the builder budget by Part 18's LPT rule rather "
    "than keeping bst's own observed order, so that rule's own distance "
    "from real dispatch cancels to first order between the two figures."
)

# UX-739: the floor sentence - two floors, and the direction they err.
_PRICE_FLOOR_ASSUMPTION = (
    "duration_floor_us is a floor, not a prediction: an element capped in "
    "isolation is assumed no slower than observed and unable to finish "
    "its measured CPU work faster than that work spread over the "
    "recommended job count at full speed, so the priced cost errs "
    "optimistic — the real build under these caps is this long or "
    "longer. The benefit of less overcommit for its neighbours is not "
    "modelled."
)


def _advice_row_rank(row: dict) -> tuple:
    """UX-831: priced lowerings first (cheapest first), refusals last.

    `(0, cost)` for a priced LOWERED row, `(1, 0)` for everything else
    still worth a glance (unchanged, thin evidence not yet refused),
    `(2, 0)` for a row `refusal`/`price_refusal` already explains.
    """
    if row.get('refusal') or row.get('price_refusal'):
        return (2, 0)
    current = row.get('current_max_jobs')
    recommended = row.get('recommended_max_jobs')
    priced = row.get('priced')
    if priced is not None and current is not None and recommended is not None and recommended < current:
        return (0, priced['cost_us'])
    return (1, 0)


def price_max_jobs_advice(advice, tasks, run_context, binary_cost) -> dict:
    """UX-739: prices `compute_max_jobs_advice`'s rows by replay.

    Two replays of this run under `ReplayScheduler(tasks, run_context).
    replay(compute_default_capacities(run_context))` - the same shape
    `_project_with_reduced_durations` already uses - one baseline, one
    with a priced element's BUILD task duration overridden to a floor.
    Dispatch is re-derived from the graph and the builder budget, not
    kept from the observed run (`_PRICE_DISPATCH_ASSUMPTION`).

    A LOWERED recommendation is priced against a floor duration -
    `max(observed, measured_cpu_us / recommended)` - built from Plane 2's
    `binary_cost[element].measured_cpu_us`, the element's whole measured
    CPU work (`_PRICE_FLOOR_ASSUMPTION`). A RAISED recommendation is
    refused: this run has no evidence of how the element scales up. No
    `binary_cost` (or `available` false) is refused, naming that. A row
    that already carries `UX-677`'s own `refusal` stays unpriced with no
    added text. An unchanged recommendation costs 0.

    `priced_jointly` applies every priced, lowered recommendation in one
    replay - a recompute, not a sum, because prices do not add.
    """
    from .floors.capacity import compute_default_capacities
    from .ingest.models import TaskKind
    from .replay.scheduler import ReplayScheduler

    elements = (advice or {}).get('elements') or []
    if not elements or not tasks:
        return advice

    binary_cost = binary_cost or {}
    build_tasks = {t.task_key.element_uid: t for t in tasks if t.task_key.task_kind == TaskKind.BUILD}
    capacities = compute_default_capacities(run_context)
    baseline_us = ReplayScheduler(list(tasks), run_context).replay(capacities).makespan_us

    joint_overrides: dict[str, int] = {}
    joint_elements: list[str] = []

    for row in elements:
        if row.get('refusal'):
            continue
        uid = row['element']
        current = row.get('current_max_jobs')
        recommended = row.get('recommended_max_jobs')
        if current is None or recommended is None:
            continue
        task = build_tasks.get(uid)
        observed_us = (task.finish_us - task.start_us) if task else None
        if recommended == current:
            row['priced'] = {
                'replayed_baseline_us': baseline_us,
                'projected_us': baseline_us,
                'cost_us': 0,
                'duration_before_us': observed_us,
                'duration_floor_us': observed_us,
                'kind': 'floor',
            }
            # `UX-831`: the two columns the table draws - `priced`
            # itself stays on the row, undisturbed.
            row['price_cost_us'] = row['priced']['cost_us']
            row['price_kind'] = row['priced']['kind']
            continue
        if recommended > current:
            row['price_refusal'] = (
                f"this run measured {uid} at {current} job{'' if current == 1 else 's'} "
                f"and has no evidence of how it scales up"
            )
            continue
        # recommended < current: needs the element's whole measured CPU
        # work to build the floor.
        if task is None:
            row['price_refusal'] = f"no BUILD task for {uid} in this run — nothing to stretch"
            continue
        cost_entry = binary_cost.get(uid) or {}
        measured_cpu_us = cost_entry.get('measured_cpu_us')
        if not cost_entry.get('available') or measured_cpu_us is None:
            row['price_refusal'] = (
                f"no Plane 2 binary_cost measurement for {uid} — the price needs the element's whole measured CPU work"
            )
            continue
        # `task` is confirmed above; recomputed rather than reusing
        # `observed_us` so its type does not depend on a branch pyright
        # cannot see this far back.
        floor_us = max(task.finish_us - task.start_us, math.ceil(measured_cpu_us / recommended))
        override_key = str(task.task_key)
        projected_us = (
            ReplayScheduler(list(tasks), run_context)
            .replay(capacities, duration_overrides={override_key: floor_us})
            .makespan_us
        )
        row['priced'] = {
            'replayed_baseline_us': baseline_us,
            'projected_us': projected_us,
            'cost_us': max(0, projected_us - baseline_us),
            'duration_before_us': observed_us,
            'duration_floor_us': floor_us,
            'kind': 'floor',
        }
        row['price_cost_us'] = row['priced']['cost_us']
        row['price_kind'] = row['priced']['kind']
        joint_overrides[override_key] = floor_us
        joint_elements.append(uid)

    # `UX-831`: the order in the JSON is the order drawn - priced
    # lowerings first (cheapest `price_cost_us` first), refusals last.
    # Stable, so ties (an unchanged row's cost is always 0) keep
    # `compute_max_jobs_advice`'s own order.
    elements.sort(key=_advice_row_rank)

    if joint_overrides:
        joint_us = (
            ReplayScheduler(list(tasks), run_context).replay(capacities, duration_overrides=joint_overrides).makespan_us
        )
        advice['priced_jointly'] = {
            'replayed_baseline_us': baseline_us,
            'projected_us': joint_us,
            'cost_us': max(0, joint_us - baseline_us),
            'elements': joint_elements,
        }
    advice['pricing_assumptions'] = [_PRICE_DISPATCH_ASSUMPTION, _PRICE_FLOOR_ASSUMPTION]
    return advice


# UX-100: the too-fine signature, stated as a definition rather than as
# a threshold.
#
# The Required Fix asks for a cut "derived from the measured toll
# distribution, not guessed". Deriving one was tried first and the real
# distribution refuses to supply it: on the freedesktop-sdk log tree, 23
# elements have a median toll share of **0.0** and a MAD of **0.0**,
# because BuildStream times these phases to the second and most stagings
# finish inside one. `median + k*MAD` collapses to the median, every
# element clears it, and the "derived" threshold is decorative - `UX-28`
# arriving through the back door.
#
# So the criterion comes from the direction's own sentence instead:
# elements "each paying the UX-99 toll to do less work than the toll
# costs". That is `toll >= work` - a definition, with nothing to tune -
# and it is the same 50% share the direction hypothesised, arrived at
# rather than picked. The measured distribution is still published
# beside it, because "nothing here is close to the line" is the useful
# thing to know when nothing fires: on fdsdk the maximum toll share is
# 16.7%, on a 6-second element.
MERGE_TOLL_AT_LEAST_WORK = 0.5

# ...and an absolute floor, because a 91% toll share on a 0.44s element
# is arithmetic. `UX-99` ranks toll payers by seconds for the same
# reason.
MERGE_TOLL_FLOOR_S = 1.0

# A split candidate must hold at least this share of the critical path.
# `UX-33`'s own materiality bar, one domain over.
SPLIT_PATH_SHARE = 0.10

# ...and show real internal parallelism, or splitting it buys nothing
# that raising its job count would not.
SPLIT_MEAN_CONCURRENCY = 2.0

# UX-1573: the depth-1 source subtrees the line names; the rest stay in Plane 2's `compile_cost_by_subtree`.
SPLIT_SUBTREES_SHOWN = 3
# ...and the unattributed share it names, at or above this.
SPLIT_UNATTRIBUTED_NAMED = 0.05

# UX-682: below this share of each element's own rebuilds, two elements
# co-rebuilding is coincidence rather than the coupling a consolidation
# would exploit.
CO_CHANGE_SHARE = 0.9

# ...and fewer co-rebuilds than this is too few builds to trust a share
# computed from them at all.
MIN_CO_REBUILDS = 3

# UX-684: at or above this share of recorded changes landing at or under
# the graph's own median weighted blast, most changes rebuild the
# cheapest subgraph - `findings.py`'s `CHAIN_BOUND_RATIO` read the same
# way, a halfway line rather than a tuned one.
CACHED_SHAPE_CHEAP_FLOOR = 0.5

# UX-684: how many of `expected_rebuild_cost`'s rows the verdict ranks
# by height and by weight - `PAYERS_NAMED`'s reasoning, one join over.
CACHED_SHAPE_DOMINANT_SHOWN = 5

CACHED_SHAPE_REBUILDS_CHEAP = 'rebuilds_the_cheapest_subgraph'
CACHED_SHAPE_REBUILDS_EXPENSIVE = 'rebuilds_expensive_subgraphs'


def find_granularity_findings(
    analysis: dict,
    native_report: dict,
    cache_logs: Optional[dict] = None,
    tasks=None,
    run_context=None,
    dependencies=None,
) -> list[dict]:
    """UX-100: are the elements the right size?

    Element granularity is BuildStream's oldest tuning question and every
    answer is folklore. Both failure directions are real and opposite,
    and by this round the tool measures every ingredient of both - the
    toll (`UX-99`), durations and critical-path share (Plane 1), internal
    parallelism (Plane 2), invalidation blast (`UX-92`) - while drawing
    no conclusion from any of them. That is the same measure-but-don't-say
    gap `UX-82` closed for graph shape.

    **Too fine** is a group of siblings each paying more toll than this
    project's own toll distribution says is normal. The projected saving
    is replayed, not summed: merging N of them deletes N-1 stagings, and
    whether that shortens the *build* depends on the scheduler, which is
    what a replay knows and arithmetic does not.

    **Too coarse** is hedged harder and never projected, because a
    split's shape is a human decision. It names an element and its
    evidence: a material share of the critical path, real internal
    parallelism Plane 2 measured, and - where the run history can supply
    it - a wide invalidation blast.
    """
    findings = []
    findings.extend(_merge_candidates(dependencies, cache_logs, tasks, run_context))
    findings.extend(_split_candidates(analysis, native_report))
    findings.extend(_consolidate_by_co_change_candidates(cache_logs, dependencies))
    findings.extend(_split_by_co_change_candidates(cache_logs, dependencies))
    return findings


def _merge_candidates(dependencies, cache_logs, tasks, run_context) -> list[dict]:
    payers = ((cache_logs or {}).get('sandbox_tax') or {}).get('top_payers') or []
    measured = [p for p in payers if p.get('total_us')]
    if not measured:
        return []
    toll_share = {p['element']: p['toll_share'] for p in measured}
    toll_us = {p['element']: p['toll_us'] for p in measured}

    # Siblings: elements with the identical set of build dependencies. A
    # merge only makes sense where the graph would not notice - two
    # elements with different parents cannot become one without changing
    # what depends on what.
    #
    # Taken from the caller's graph object, not from the analysis JSON:
    # that payload carries no `graph` key, so reading one there produced
    # a check that could never fire - the defect class this repository
    # keeps finding in its own gates, caught here by printing the parent
    # map while wiring it up.
    parents: dict[str, set] = {}
    for dependency in dependencies or []:
        if getattr(dependency, 'dependency_type', None) == 'runtime':
            continue
        parents.setdefault(dependency.successor, set()).add(dependency.predecessor)
    groups: dict[frozenset, list[str]] = {}
    for element, own_parents in parents.items():
        if element in toll_share:
            groups.setdefault(frozenset(own_parents), []).append(element)

    findings = []
    for parent_set, members in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        over = sorted(
            member
            for member in members
            if toll_share.get(member, 0) >= MERGE_TOLL_AT_LEAST_WORK
            and toll_us.get(member, 0) / 1e6 >= MERGE_TOLL_FLOOR_S
        )
        if len(over) < 2:
            continue
        # Merging N deletes N-1 tolls; the largest is kept, because one
        # staging still happens.
        deleted = sorted((toll_us[member] for member in over), reverse=True)[1:]
        projection = _project_with_reduced_durations(
            tasks,
            run_context,
            {member: toll_us[member] for member in over[1:]},
        )
        findings.append(
            {
                'id': 'merge-candidate',
                'severity': 'medium',
                'elements': over,
                'parents': sorted(parent_set),
                'deleted_toll_us': sum(deleted),
                'projection': projection,
                'projection_is_a_floor': bool(projection),
                'title': (
                    f"{_count(len(over), 'sibling element')} spend at least half their time on "
                    f"sandbox tax rather than on building: {', '.join(over[:4])}. "
                    f"Merging them would delete {_count(len(deleted), 'staging')}, "
                    f"{qty.duration(sum(deleted))} of sandbox tax"
                    + (
                        f" and at least a replayed {qty.duration(projection['saving_us'])} "
                        f"of build — a floor, because the replay shortens the tasks "
                        f"without collapsing them into one"
                        if projection
                        else ""
                    )
                    + ". It also merges their cache granularity: one source change then "
                    "rebuilds the group"
                ),
            }
        )
    if findings:
        return findings

    # Nothing fired. Say how far away the project is from the line, which
    # is the useful form of "no finding" here - and distinguishes it from
    # a check that could not run.
    worst = max(measured, key=lambda p: p['toll_share'])
    return [
        {
            'id': 'merge-not-indicated',
            'severity': 'info',
            'elements': [],
            'title': (
                f"No element pays more sandbox tax than it spends building. Across "
                f"{_count(len(measured), 'measured element')} the largest tax share is "
                f"{qty.share(worst['toll_share'])} ({worst['element']}, "
                f"{qty.duration(worst['toll_us'])} of {qty.duration(worst['total_us'])}), "
                f"against the {qty.share(MERGE_TOLL_AT_LEAST_WORK)} that would make a "
                f"merge worth its cache cost"
            ),
        }
    ]


def _project_with_reduced_durations(tasks, run_context, reductions) -> Optional[dict]:
    """Replay the run with each named element's BUILD shortened by its
    toll - the `UX-82` pattern, applied to durations instead of edges.

    Replayed rather than summed for the same reason: deleting five
    stagings frees capacity, and what happens next is decided by the
    scheduler.

    **It is a lower bound, and `UX-120` measured how loose.** The replay
    shortens N tasks; a real merge leaves *one* task. The group's wave
    structure therefore survives the projection - eight one-second tasks
    on four builders still take two waves - while the real merge collapses
    them into a single sandbox. On the purpose-built fixture the
    projection said 1.0s and the real merged rebuild measured
    substantially more (see `UX-0120`'s verification log for the table).

    Modelling the collapse means synthesising a merged task and rewriting
    the group's edges, which is a different change from this one; until
    then the number is published as a floor and says so, because a
    projection that under-predicts is safe to act on and a projection
    that quietly under-predicts is not.
    """
    from .floors.capacity import compute_default_capacities
    from .replay.scheduler import ReplayScheduler

    if not tasks or not reductions:
        return None
    overrides = {}
    for task in tasks:
        element = task.task_key.element_uid
        if element in reductions and task.task_key.task_kind.value == 'BUILD':
            duration = task.finish_us - task.start_us
            overrides[str(task.task_key)] = max(0, duration - reductions[element])
    if not overrides:
        return None
    capacities = compute_default_capacities(run_context)
    before = ReplayScheduler(list(tasks), run_context).replay(capacities)
    after = ReplayScheduler(list(tasks), run_context).replay(
        capacities,
        duration_overrides=overrides,
    )
    return {
        'replayed_baseline_us': before.makespan_us,
        'projected_us': after.makespan_us,
        'saving_us': max(0, before.makespan_us - after.makespan_us),
    }


def _split_candidates(analysis, native_report) -> list[dict]:
    durations = (analysis.get('elements') or {}).get('element_durations') or {}
    path = schemas.critical_path_uids(analysis)
    horizon = (analysis.get('floors') or {}).get('t_infinity_observed') or 0
    if not path or not horizon:
        return []
    concurrency = {
        entry['element']: entry
        for entry in (native_report.get('per_element_parallelism') or [])
        if entry.get('element')
    }
    by_subtree = native_report.get('compile_cost_by_subtree') or {}
    findings = []
    for element in path:
        share = (durations.get(element) or 0) / horizon
        entry = concurrency.get(element) or {}
        mean = entry.get('mean_work_concurrency') or 0
        if share < SPLIT_PATH_SHARE or mean < SPLIT_MEAN_CONCURRENCY:
            continue
        block = by_subtree.get(element) or {}
        subtrees, unattributed = _top_subtrees(block), _unattributed(block)
        findings.append(
            {
                'id': 'split-candidate',
                'severity': 'info',
                'elements': [element],
                'critical_path_share': share,
                'mean_work_concurrency': mean,
                'work_processes': entry.get('work_process_count'),
                'invalidation_blast': None,
                'title': (
                    f"{element} holds {qty.share(share)} of the critical path and runs "
                    f"{mean:.2f} concurrent work processes inside one element "
                    f"({entry.get('work_process_count')} of them)" + _subtree_clause(subtrees, unattributed)
                ),
                # UX-1573: the top depth-1 source subtrees by the compiler proper's CPU, the evidence a split reads.
                'compile_subtrees': subtrees,
                'compile_unattributed_share': unattributed,
                # The caveat is identical for every candidate, so it is
                # carried separately and the renderer prints it once. Four
                # candidates used to mean four verbatim copies of the same
                # three sentences - 1300 characters saying one thing.
                'rationale': (
                    "That is work BuildStream could have scheduled as separate "
                    "cacheable elements. Evidence, not a recommendation: a split's "
                    "shape is a human decision, and this run's history carries no "
                    "invalidation blast for it (every capture is the same commit), "
                    "which is the third piece of evidence and the one that would "
                    "make the case"
                ),
            }
        )
    return findings


def _top_subtrees(block) -> list[dict]:
    """UX-1573: an element's top `SPLIT_SUBTREES_SHOWN` depth-1 subtrees with CPU, each a share of its compiler CPU."""
    whole = block.get('compiler_cpu_us') or 0
    rows = [row for row in block.get('depth_1') or [] if row['cpu_us'] > 0] if whole else []
    return [
        {'subtree': row['subtree'], 'cpu_us': row['cpu_us'], 'share': row['cpu_us'] / whole}
        for row in rows[:SPLIT_SUBTREES_SHOWN]
    ]


def _unattributed(block) -> Optional[float]:
    """The share of the compiler CPU no subtree holds (relative, cut, pathless or outside the tree); None without."""
    whole = block.get('compiler_cpu_us') or 0
    return (block.get('unkeyed') or {}).get('cpu_us', 0) / whole if whole else None


def _subtree_clause(subtrees, unattributed) -> str:
    named = ', '.join(
        f"{'(top level)' if row['subtree'] == '.' else row['subtree']} {qty.duration(row['cpu_us'])} "
        f"({qty.share(row['share'])})"
        for row in subtrees
    )
    if unattributed is not None and unattributed >= SPLIT_UNATTRIBUTED_NAMED:
        named += f"{'; ' if named else ''}{qty.share(unattributed)} unattributed"
    return f"; compiler CPU by source subtree: {named}" if named else ''


def _consumers_by_element(dependencies) -> dict:
    """`predecessor -> {successors}`, build edges only - the consumer set
    a co-change candidate is checked against.
    """
    consumers: dict = {}
    for dependency in dependencies or []:
        if getattr(dependency, 'dependency_type', None) == 'runtime':
            continue
        consumers.setdefault(dependency.predecessor, set()).add(dependency.successor)
    return consumers


def _consolidate_by_co_change_candidates(cache_logs, dependencies) -> list[dict]:
    change_frequency = (cache_logs or {}).get('change_frequency')
    if not change_frequency:
        return []
    rebuilds = {
        entry['element']: entry.get('rebuilds') or 0
        for entry in change_frequency.get('elements') or []
        if entry.get('element')
    }
    builds_lower_bound = change_frequency.get('builds_lower_bound') or 0
    consumers = _consumers_by_element(dependencies)
    findings = []
    for row in change_frequency.get('co_change') or []:
        a, b = row.get('a'), row.get('b')
        co_rebuilds = row.get('co_rebuilds') or 0
        share_of_a = row.get('share_of_a') or 0
        share_of_b = row.get('share_of_b') or 0
        if co_rebuilds < MIN_CO_REBUILDS or min(share_of_a, share_of_b) < CO_CHANGE_SHARE:
            continue
        # Neither is consumed alone: the two elements' consumer sets are
        # identical *and* non-empty - two co-changing leaves with nobody
        # consuming either are not "consumed together", they are unused.
        shared_consumers = consumers.get(a, set())
        if not shared_consumers or shared_consumers != consumers.get(b, set()):
            continue
        rebuilds_a = rebuilds.get(a, 0)
        rebuilds_b = rebuilds.get(b, 0)
        findings.append(
            {
                'id': 'consolidate-by-co-change',
                'severity': SEVERITY_MEDIUM,
                'elements': [a, b],
                'co_rebuilds': co_rebuilds,
                'share_of_a': share_of_a,
                'share_of_b': share_of_b,
                'title': (
                    f"{a} and {b} rebuilt together in {co_rebuilds} of {rebuilds_a} "
                    f"and {co_rebuilds} of {rebuilds_b} rebuilds; no element "
                    f"consumes one without the other (over at least "
                    f"{builds_lower_bound} builds)"
                ),
            }
        )
    return findings


def _co_change_groups(members, co_change) -> list[list]:
    """Connected components of `members` under "has a co_change row with
    a nonzero `co_rebuilds`" - the relation a split candidate's groups
    must *not* cross.
    """
    linked: dict = {m: set() for m in members}
    for row in co_change or []:
        a, b = row.get('a'), row.get('b')
        if a in linked and b in linked and (row.get('co_rebuilds') or 0) > 0:
            linked[a].add(b)
            linked[b].add(a)
    seen = set()
    groups = []
    for member in members:
        if member in seen:
            continue
        group = []
        stack = [member]
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            group.append(node)
            stack.extend(linked[node] - seen)
        groups.append(sorted(group))
    return groups


def _split_by_co_change_candidates(cache_logs, dependencies) -> list[dict]:
    change_frequency = (cache_logs or {}).get('change_frequency')
    if not change_frequency:
        return []
    rebuilds = {
        entry['element']: entry.get('rebuilds') or 0
        for entry in change_frequency.get('elements') or []
        if entry.get('element')
    }
    builds_lower_bound = change_frequency.get('builds_lower_bound') or 0
    co_change = change_frequency.get('co_change') or []
    consumers = _consumers_by_element(dependencies)
    findings = []
    for element, own_consumers in sorted(consumers.items()):
        groups = _co_change_groups(sorted(own_consumers), co_change)
        if len(groups) < 2:
            continue
        if not all(all(rebuilds.get(member, 0) >= MIN_CO_REBUILDS for member in group) for group in groups):
            continue
        described = [
            f"{{{', '.join(group)}}} ({', '.join(str(rebuilds[m]) for m in group)} rebuilds)" for group in groups
        ]
        findings.append(
            {
                'id': 'split-by-co-change',
                'severity': SEVERITY_INFO,
                'elements': [element],
                'groups': groups,
                'title': (
                    f"{element}'s consumers split into {len(groups)} groups that "
                    f"never co-rebuild with each other: {'; '.join(described)} "
                    f"(over at least {builds_lower_bound} builds)"
                ),
            }
        )
    return findings


def _of_the_per_element_total(result: dict, finding: dict) -> str:
    """` (N of the M never-read edges the per-element lines count)`, both from `result`."""
    total = sum(len(e.get('unused_dependencies') or []) for e in result.get('actionable') or [])
    if not total:
        return ""
    return f" ({len(finding['edges'])} of the {total} never-read declared edges the per-element lines count)"


#: UX-3221: over this many edges no `whatif` command is printed - a truncated one prices something else.
RESTRUCTURING_EDGES_ON_A_COMMAND = 40


def find_restructuring_findings(
    analysis: dict,
    native_report: dict,
    tasks=None,
    run_context=None,
    dependencies=None,
) -> list[dict]:
    """The structural conclusion five per-element rows jointly support.

    On `examples/06`'s baseline the tool had every fact of the macro
    problem and never stated it: `analyze` printed a ten-element critical
    path with `lib-a..lib-f` six links of it, and `correlate` reported
    **each of the five chain edges** as "opened no file staged by …" -
    five disconnected, deliberately-hedged rows, ranked last by design
    (`UX-68`). The one conclusion they support together - *these six
    elements form a chain whose every internal edge is unread; fan them
    out* - was never drawn, and it was the biggest win in the project.

    The hedge stands: this recommends *checking* the edges, and says so.
    What it adds is the prize, replayed rather than guessed - and a
    reason to look at the group at all, which five separate rows at the
    bottom of a list did not provide.
    """
    edges = _unread_gating_edges(analysis, native_report, dependencies)
    if not edges:
        return []
    findings = []
    on_path = set(schemas.critical_path_uids(analysis))
    for group in _connected_edge_groups(edges):
        elements = sorted({uid for edge in group for uid in edge})
        projection = project_without_edges(tasks, run_context, group, dependencies)
        if not (projection or {}).get('saving_us') and not on_path.issuperset(elements):
            continue  # UX-4561: an edge off the path is named for what it saves only
        findings.append(
            {
                'id': 'unread-gating-chain',
                'severity': SEVERITY_HIGH,
                'elements': elements,
                'edges': [list(edge) for edge in group],
                'projection': projection,
            }
        )
    # Biggest projected prize first; an unprojected group sorts last
    # rather than to the top, since "unknown" is not "large".
    return sorted(
        findings,
        key=lambda f: -((f['projection'] or {}).get('saving_us') or 0),
    )


def _scale_of(cache_logs: Optional[dict], native_report: dict) -> dict:
    """`UX-260`'s two distributions, each present only if its plane is.

    Sandbox tax comes from Plane 3's `top_payers`, which despite the
    name is *every* payer sorted rather than a truncated head - a
    distribution over a top-N slice would describe the slice and be
    read as the population.
    """
    from .analyzer import distribution

    shapes = {}
    payers = ((cache_logs or {}).get('sandbox_tax') or {}).get('top_payers') or []
    tolls = [p.get('toll_us') for p in payers if p.get('toll_us') is not None]
    tax = distribution(tolls)
    if tax:
        shapes['sandbox_tax_distribution'] = tax

    counts = [
        entry.get('work_process_count')
        for entry in (native_report or {}).get('per_element_parallelism') or []
        if entry.get('work_process_count') is not None
    ]
    processes = distribution(counts)
    if processes:
        shapes['process_count_distribution'] = processes
    return shapes


def expected_rebuild_cost(analysis: dict, cache_logs: Optional[dict]) -> list[dict]:
    """UX-682: frequency x weighted blast, ranked - the number neither
    factor alone can say. `weighted_duration_us` (`bga/analyzer.py:293-312`)
    is the weighted blast; `rebuild_count` the unweighted, carried
    through as `blast_count`.

    UX-683: a declared-foundation element's cost is real and published
    (`is_foundation`), but it never leads this ranking either - the same
    rule the blast and fan-in rankings apply, sorted here rather than
    filtered, since the row still belongs in the list.
    """
    change_frequency = (cache_logs or {}).get('change_frequency') or {}
    blast = (analysis.get('elements') or {}).get('blast_radius') or {}
    rows = []
    for entry in change_frequency.get('elements') or []:
        element = entry.get('element')
        blast_entry = blast.get(element)
        if not element or blast_entry is None:
            continue
        rebuilds = entry.get('rebuilds') or 0
        weighted_blast_us = blast_entry.get('weighted_duration_us') or 0
        rows.append(
            {
                'element': element,
                'rebuilds': rebuilds,
                'weighted_blast_us': weighted_blast_us,
                'expected_cost_us': rebuilds * weighted_blast_us,
                'blast_count': blast_entry.get('rebuild_count') or 0,
                'is_foundation': bool(blast_entry.get('is_foundation')),
            }
        )
    return sorted(rows, key=lambda r: (r['is_foundation'], -r['expected_cost_us']))


def _successors_of(dependencies) -> dict:
    """Every element's direct dependents over every edge, for the height of the
    chain below it: what waits on it, not what its change rebuilds (`UX-3414`).
    """
    successors: dict = {}
    for dependency in dependencies or []:
        successors.setdefault(dependency.predecessor, set()).add(dependency.successor)
    return successors


def _height_below(node, successors, memo, path) -> int:
    """The longest dependent chain below `node`, in elements - the
    downstream mirror of `compute_unweighted_depth`
    (`bga/graph/edg.py:96`), run from one element's own blast rather
    than from every source in the graph. `memo` is shared across calls
    from `_dominant_elements` since a node's height does not depend on
    where the walk started; `path` guards a cycle this repository's
    graphs do not have rather than assuming one.
    """
    if node in memo:
        return memo[node]
    if node in path:
        return 0
    best = 0
    for child in successors.get(node) or ():
        best = max(best, 1 + _height_below(child, successors, memo, path | {node}))
    memo[node] = best
    return best


def _height_vs_weight_advice(height_rank: int, weight_rank: int) -> str:
    """UX-684's two advices, from one element's rank in its dominant
    peers' height order against its rank in their weight order - never
    `None`: a tie (including the element that leads both rankings)
    reads as `isolate`, the session's follow-up judgement, since
    `weight` is the element's own number and "split" claims a shape
    that a tie has not actually shown.
    """
    if height_rank < weight_rank:
        return "split the tall chain"
    return "isolate the heavy element"


def _dominant_elements(rows: list[dict], blast: dict, dependencies) -> list[dict]:
    """`CACHED_SHAPE_DOMINANT_SHOWN` elements ranked by duration-weighted
    expected cost - `UX-683`'s foundation exemption applies here too, a
    declared foundation never leading a ranking meant to point at a fix.
    """
    from .sources import ASSEMBLING_KINDS

    ranked = sorted(
        (r for r in rows if not r['is_foundation']),
        key=lambda r: -r['expected_cost_us'],
    )[:CACHED_SHAPE_DOMINANT_SHOWN]
    if not ranked:
        return []
    total_expected_cost = sum(r['expected_cost_us'] for r in ranked) or 1
    successors = _successors_of(dependencies)
    memo: dict = {}
    heights = {r['element']: _height_below(r['element'], successors, memo, frozenset()) for r in ranked}
    by_height = sorted(ranked, key=lambda r: -heights[r['element']])
    by_weight = sorted(ranked, key=lambda r: -r['weighted_blast_us'])
    height_rank = {r['element']: i for i, r in enumerate(by_height, start=1)}
    weight_rank = {r['element']: i for i, r in enumerate(by_weight, start=1)}
    out = []
    for r in ranked:
        element = r['element']
        kind = (blast.get(element) or {}).get('element_kind')
        out.append(
            {
                'element': element,
                'expected_cost_us': r['expected_cost_us'],
                'share_of_expected_cost': r['expected_cost_us'] / total_expected_cost,
                'height': heights[element],
                'weight_us': r['weighted_blast_us'],
                'height_rank': height_rank[element],
                'weight_rank': weight_rank[element],
                'advice': _height_vs_weight_advice(height_rank[element], weight_rank[element]),
                'assembling_kind': kind in ASSEMBLING_KINDS,
            }
        )
    return out


def _cached_shape_sentence(cheap_share, cheap_changes, total_changes, dominant) -> str:
    """Height (elements) and weight (seconds) are stated in every case
    - `UX-684`'s "stated separately" - and the tie case adds that the
    dominant element is also the tallest, rather than leaving a reader
    to notice the two ranks agree.
    """
    lead = (
        f"{cheap_changes} of {total_changes} recorded changes "
        f"({qty.share(cheap_share)}) rebuilt at or under the graph's own "
        f"median weighted blast"
    )
    if not dominant:
        return lead + "."
    top = dominant[0]
    tag = " (an assembling kind — it adds height for free)" if top['assembling_kind'] else ""
    tallest = ", also the tallest" if top['height_rank'] == 1 == top['weight_rank'] else ""
    return (
        f"{lead}. {top['element']} dominates the expected cost at "
        f"{qty.share(top['share_of_expected_cost'])}{tag}{tallest}: "
        f"{_count(top['height'], 'element')} below it, "
        f"{qty.duration(top['weight_us'])} of its own weight; {top['advice']}."
    )


def cached_shape(analysis: dict, cache_logs: Optional[dict], dependencies=None) -> Optional[dict]:
    """UX-684: the cached build's mirror of the cold verdict
    (`bga/findings.py:1610-1637`'s `chain_bound`/`scheduler_bound`/
    `inconclusive` rule), stated the same way - the rule and its
    denominator named in the finding rather than left for a reader to
    infer.

    `cheap_share` is the share of recorded changes (each rebuild counted
    once, weighted by nothing) whose element's weighted blast is at or
    under the graph's own p50 across every element `expected_rebuild_cost`
    could see. `rebuilds_the_cheapest_subgraph` at or above
    `CACHED_SHAPE_CHEAP_FLOOR`, `rebuilds_expensive_subgraphs` below it.

    Absent, not a hedged verdict, when there is no Plane 3 change history
    or fewer recorded changes than `MIN_CO_REBUILDS` trusts a share
    with - `_scale_of`'s absence rule, extended past "no shape" to "no
    *reliable* shape": an inconclusive verdict published as data invites
    a reader to act on a coin flip.
    """
    from .store_aggregate import percentile

    change_frequency = (cache_logs or {}).get('change_frequency')
    if not change_frequency:
        return None
    elements = change_frequency.get('elements') or []
    total_changes = sum(entry.get('rebuilds') or 0 for entry in elements)
    if total_changes < MIN_CO_REBUILDS:
        return None

    blast = (analysis.get('elements') or {}).get('blast_radius') or {}
    p50 = percentile(
        [be.get('weighted_duration_us') or 0 for be in blast.values()],
        50,
    )
    cheap_changes = sum(
        entry.get('rebuilds') or 0
        for entry in elements
        if p50 is not None
        and (be := blast.get(entry.get('element'))) is not None
        and (be.get('weighted_duration_us') or 0) <= p50
    )
    cheap_share = cheap_changes / total_changes
    verdict = (
        CACHED_SHAPE_REBUILDS_CHEAP if cheap_share >= CACHED_SHAPE_CHEAP_FLOOR else CACHED_SHAPE_REBUILDS_EXPENSIVE
    )

    rows = expected_rebuild_cost(analysis, cache_logs)
    dominant = _dominant_elements(rows, blast, dependencies)

    return {
        'verdict': verdict,
        'cheap_share': cheap_share,
        'cheap_changes': cheap_changes,
        'total_changes': total_changes,
        'p50_weighted_blast_us': p50,
        'dominant': dominant,
        'sentence': _cached_shape_sentence(cheap_share, cheap_changes, total_changes, dominant),
    }


def correlate(
    analysis: dict,
    native_report: dict,
    tasks=None,
    run_context=None,
    cache_logs: Optional[dict] = None,
    dependencies=None,
) -> dict:
    """Join a Plane 1 analysis with a Plane 2 native report.

    Both arguments are already-parsed artifacts - this function performs
    no IO and knows nothing about how either was produced, which is what
    keeps the two planes independently replaceable.
    """
    from .edge_whatif import _build_walls

    plane1, ranking_metric = _plane1_view(analysis)
    # UX-2841: where slots set the wall, a chain saving shortens the path and not the build.
    slots_rank = any(finding.get("id") == "slot-saving-ranking" for finding in analysis.get("findings") or [])
    plane2 = _plane2_view(native_report)
    declared = _declared_elements(analysis)
    # UX-1999: another build's measurements say nothing here; its names stay below, as undeclared.
    other = plane2_shape.other_build(native_report, declared)
    if other:
        native_report = {}

    # UX-104: the multiplication the per-element memory row used to hand
    # to the reader ("multiply by however many elements build
    # concurrently"). Computed once for the whole join, because it is a
    # fact about the build's shape rather than about any one element -
    # and computed *before* the rows, because whether it exists decides
    # what those rows say.
    # UX-341: the capture records both in MB (`run-context.json` is an input); the payload is in bytes.
    host_memory_bytes = mb_to_bytes(
        getattr(run_context, 'memory_budget_mb', None) or getattr(run_context, 'host_memory_mb', None)
    )
    memory_envelope = compute_memory_envelope(native_report, getattr(run_context, 'max_jobs', None), host_memory_bytes)

    # UX-1364: " of 4 logical / 2 physical" only where the two differ.
    host_logical = getattr(run_context, 'host_cpu_count', None)
    host_physical = getattr(run_context, 'host_physical_cores', None)
    host_cores = ""
    if host_logical and host_physical and host_physical != host_logical:
        host_cores = f" of {hostinfo.core_denominators(host_logical, host_physical)}"

    # UX-3418: the floor `bga analyze` publishes as LB_cpu, and the share that prints `do NOT raise capacity`.
    capacity = summarize_plane2_capacity(native_report, host_logical, host_physical)
    cpu_floor = compute_cpu_floor(native_report, run_context)
    enforced = enforced_floor(cpu_floor, native_report, run_context, capacity.get('cores_busy'))
    floor = (analysis.get("total_duration_us"), *enforced, _busy_host(capacity))
    siblings = _plane1_siblings(tasks, set(plane2))
    walls = _build_walls([t for t in tasks or () if getattr(t, 'start_us', None) is not None])  # not raw spans
    joined: list[ElementJoin] = []
    for element in sorted(set(plane1) | set(plane2)):
        p1 = plane1.get(element, {})
        p2 = plane2.get(element, {})
        entry = ElementJoin(
            element=element,
            # No check to make when Plane 1 published no per-element
            # signals at all - degrade, rather than reject every row.
            declared=(not declared) or element in declared,
            on_critical_path=p1.get("on_critical_path", False),
            critical_path_share=p1.get("critical_path_share"),
            potential_saving_us=p1.get("potential_saving_us", 0),
            saving_share=p1.get("saving_share"),
            blast_radius=p1.get("blast_radius"),
            cores_busy=p2.get("cores_busy"),
            cpu_coverage=p2.get("cpu_coverage"),
            cpu_us=p2.get("cpu_us"),
            fuse_cpu_us=p2.get("fuse_cpu_us"),
            runq_us=p2.get("runq_us"),
            runq_cpu_us=p2.get("runq_cpu_us"),
            runq_measured=p2.get("runq_measured"),
            runq_unmeasured=p2.get("runq_unmeasured"),
            read_bytes=p2.get("read_bytes"),
            written_bytes=p2.get("written_bytes"),
            major_faults=p2.get("major_faults"),
            involuntary_switches=p2.get("involuntary_switches"),
            requested_jobs=p2.get("requested_jobs"),
            resolved_jobs=p2.get("resolved_jobs"),
            jobs_denominator=p2.get("jobs_denominator"),
            native_findings=p2.get("native_findings", []),
            unused_dependencies=p2.get("unused_dependencies", []),
            assessed_dependencies=p2.get("assessed_dependencies"),
            dependency_read_share=p2.get("dependency_read_share"),
            dominant_binary=p2.get("dominant_binary"),
            serial_binary=p2.get("serial_binary"),
            serial_stretch=p2.get("serial_stretch"),
            starved=p2.get("starved"),
            siblings=siblings.get(element),
            peak_rss_bytes=p2.get("peak_rss_bytes"),
            worst_redundancy=p2.get("worst_redundancy"),
            redundancy_count=p2.get("redundancy_count", 0),
            aggregating_dependencies=p2.get("aggregating_dependencies", []),
        )
        # UX-66: a name Plane 1 never declared is fiction, whatever it
        # ends in. Recommendations are what a reader acts on, so they are
        # what must not be produced; the row still exists in `elements`,
        # labelled, rather than vanishing.
        scaling = element_scaling.project(
            p2,
            analysis.get("total_duration_us"),
            host_logical,
            host_physical,
            host_memory_bytes,
        )
        entry.recommendations = _starved_steps(entry, run_context, memory_envelope, scaling, slots_rank)
        _name_host_cores(entry.recommendations, host_cores)
        _label_upper_bound(entry.recommendations, entry, host_logical, walls.get(element), floor)
        joined.append(entry)

    # Ranked by what Plane 1 says is worth fixing, since that is the
    # question the user arrived with; Plane 2 explains the top of that
    # list rather than reordering it.
    # `elements.fan_in` is published in graph.json order: a tie-break a pseudonym keeps.
    order = {uid: i for i, uid in enumerate((analysis.get("elements") or {}).get("fan_in") or {})}
    joined.sort(key=lambda e: (-e.potential_saving_us, order.get(e.element, len(order)), e.element))

    # UX-71: a metric that is constant over the ranked population does
    # not rank it, and the tie was previously broken by element name and
    # presented as impact order. Detected rather than assumed away: any
    # metric can saturate on some graph, and a reader must be told when
    # theirs did.
    ranked_savings = {e.potential_saving_us for e in joined if e.potential_saving_us > 0}
    ranking_degenerate = len(ranked_savings) == 1 and sum(1 for e in joined if e.potential_saving_us > 0) > 1

    covered = [e for e in joined if e.cores_busy is not None and e.declared]
    plane1_only = [e.element for e in joined if e.cores_busy is None and e.potential_saving_us > 0]

    # UX-56: Plane 2 tags processes with an element name derived from
    # bwrap's `--dir`, which is the element only under BuildStream's
    # default build-root layout. On a real `freedesktop-sdk` capture,
    # 99.4% of 127,630 processes landed in one bucket named
    # `buildstream-build`, so the join key on this side was not an
    # element UID at all and every "joined" row was meaningless. The
    # producer now says so; refuse the join rather than render it.
    attribution = native_report.get("element_attribution") or {}
    # UX-817: nothing rebuilt is not attribution failing - it is nothing
    # for it to attribute. `assess_element_attribution` cannot see Plane
    # 1, so it reports the hook's own note either way; the join is the
    # first place both planes are visible together.
    from .ingest.models import TaskKind

    nothing_rebuilt = native_report.get("process_count") == 0 and not any(
        t.task_key.task_kind == TaskKind.BUILD for t in (tasks or [])
    )
    attribution_unreliable = other or plane2_shape.short_names(native_report, declared)
    if attribution.get("reliable") is False:
        attribution_unreliable = (
            "nothing was rebuilt, so there is nothing to join" if nothing_rebuilt else attribution.get("note")
        )
    # UX-66: a partial attribution is not an unreliable one. When the
    # names present are real but do not cover every process, the join is
    # correct for the elements it names and silent about the rest - so it
    # is rendered with its coverage stated, the way `UX-45` publishes
    # measured CPU time and `UX-63` measured memory. Refusing here is
    # reserved for the case where the names themselves are fiction.
    attribution_partial = (
        attribution.get("note") if attribution.get("reliable") and attribution.get("unattributed_processes") else None
    )

    # UX-82: computed after the per-element rows, rendered before them -
    # a structural conclusion outranks the individual measurements it is
    # drawn from, and those measurements are the ones the producer
    # itself hedges hardest.
    restructuring = (
        []
        if attribution_unreliable
        else find_restructuring_findings(analysis, native_report, tasks, run_context, dependencies)
    )
    # UX-100: the same posture as `restructuring` - a conclusion about the
    # graph's *shape* rather than about any one element's numbers, drawn
    # after the per-element rows and rendered before them.
    granularity = (
        []
        if attribution_unreliable
        else find_granularity_findings(
            analysis,
            native_report,
            cache_logs,
            tasks,
            run_context,
            dependencies=dependencies,
        )
    )

    return {
        # UX-95's rule, applied to the join: a report that names no run
        # cannot be filed, compared, or trusted a week later. Plane 1's
        # analysis already carries both halves - the identity hash that
        # says which runs are comparable, and the instance that says
        # which capture this was - and the join was dropping them.
        "run_id": analysis.get("run_id"),
        "run_instance": analysis.get("run_instance"),
        "elements": [vars(e) for e in joined],
        # UX-260: the two cross-plane quantities whose scale a reader
        # cannot know. Absent rather than null when the plane that
        # measures them was not captured, and absent rather than
        # invented when there are too few payers to have a shape -
        # `UX-259`'s rule, and the same `distribution()`, so the
        # arithmetic cannot drift from the store's or the graph's.
        **_scale_of(cache_logs, native_report),
        # UX-682: absent, not `[]`, when Plane 3 kept no change-frequency
        # log - `_scale_of`'s rule above, applied to the same payload.
        **(
            {"expected_rebuild_cost": expected_rebuild_cost(analysis, cache_logs)}
            if (cache_logs or {}).get("change_frequency")
            else {}
        ),
        # UX-684: the cached-build mirror of the cold verdict, beside the
        # data it is drawn from - absent, not a hedged verdict, on the
        # same two conditions `cached_shape` itself gates on.
        **({"cached_shape": shape} if (shape := cached_shape(analysis, cache_logs, dependencies)) is not None else {}),
        "restructuring": restructuring,
        "granularity": granularity,
        "memory_envelope": memory_envelope,
        "reads_unmeasured": reads_unmeasured(native_report),
        "actionable": ([] if attribution_unreliable else [vars(e) for e in joined if e.recommendations]),
        "attribution_unreliable": attribution_unreliable,
        "attribution_partial": attribution_partial,
        "ranking": {
            "metric": ranking_metric,
            "degenerate": ranking_degenerate,
            "slots_set_the_wall": slots_rank,
            "tied_saving_us": (next(iter(ranked_savings)) if ranking_degenerate else None),
        },
        "coverage": {
            "joined_elements": len(covered),
            "plane1_elements": len(plane1),
            "plane2_elements": len(plane2),
            "plane1_only_with_impact": plane1_only,
            # UX-66: names Plane 2 produced that the declared graph does
            # not contain. Reported rather than silently dropped - a
            # non-empty list here means the sandbox-to-element mapping is
            # producing fiction and is worth investigating on its own.
            "undeclared_plane2_elements": sorted(e.element for e in joined if not e.declared),
            # UX-72: `UX-68` set these aside as unprovable and nothing
            # has looked at them since. Counted here so the filtered
            # population is visible rather than merely absent.
            "aggregating_dependency_pairs": sum(len(e.aggregating_dependencies) for e in joined),
        },
        "note": (
            "Joined on element UID — the only contract between the two planes. "
            "Elements present in Plane 1 but not Plane 2 either ran no build "
            "commands (a `stack`/`import`) or were not traced; they are listed "
            "rather than assumed to be fine. The two planes' timelines are not "
            "merged and cannot be: Plane 2 measures inside one element's sandbox "
            "and shares no horizon with an element-level trace."
        ),
    }


def _chain_order(finding: dict) -> list[str]:
    """The group's elements in dependency order where it is a simple
    chain, and sorted otherwise.

    A chain is what this finding is usually about, and `a -> b -> c`
    says "these are in a line" in a way an alphabetical list does not.
    """
    edges = [tuple(edge) for edge in finding['edges']]
    successors = dict(edges)
    heads = {a for a, _ in edges} - {b for _, b in edges}
    if len(heads) != 1 or len(successors) != len(edges):
        return list(finding['elements'])
    chain = [heads.pop()]
    while chain[-1] in successors:
        nxt = successors[chain[-1]]
        if nxt in chain:  # a cycle cannot be a chain; fall back
            return list(finding['elements'])
        chain.append(nxt)
    return chain if len(chain) == len(finding['elements']) else list(finding['elements'])


def _restructuring_lines(result: dict) -> list[str]:
    """`UX-82`'s block per restructuring.

    `priced_edges` is the text caller's: the edge list a `Next:` step prices, `[]` for none. A saving block
    without a step then says where its edges are (UX-3221).
    """
    priced = result.get("priced_edges")
    lines: list[str] = []
    for finding in result.get("restructuring") or []:
        count = len(finding['edges'])
        was, they = ("was", "It chains") if count == 1 else ("were", "They chain")
        lines.append(
            f"Restructuring opportunity: {_count(count, 'declared build edge')} among "
            f"{_count(len(finding['elements']), 'element')} {was} never read during the build. "
            f"{they} those elements along the critical path"
            f"{_of_the_per_element_total(result, finding)}:"
        )
        lines.append("    " + " -> ".join(_chain_order(finding)))
        projection = finding.get("projection")
        moved = "that edge" if len(finding['edges']) == 1 else "those edges"
        moved = f"with {moved} moved to runtime-depends"
        if projection and projection.get("saving_us"):
            lines.append(
                f"    Replaying this run {moved}, every element still built — same durations, "
                f"same capacity — finishes in "
                f"{qty.duration(projection['projected_us'])} against "
                f"{qty.duration(projection['replayed_baseline_us'])}: "
                f"{qty.duration(projection['saving_us'])} less"
            )
        elif projection:
            longer = projection.get("projected_us", 0) - projection.get("replayed_baseline_us", 0)
            outcome = (
                f"finishes {qty.duration(longer)} later, {qty.duration(projection['projected_us'])} against "
                f"{qty.duration(projection['replayed_baseline_us'])}"
                if longer > 0
                else "changes nothing"
            )
            lines.append(
                f"    Replaying this run {moved}, every element still built, {outcome} — "
                f"the chain is not what binds here"
            )
        unpriced = priced is not None and finding['edges'] != priced and (projection or {}).get("saving_us")
        if count > RESTRUCTURING_EDGES_ON_A_COMMAND or unpriced:
            named = "That edge is" if count == 1 else f"The {count} edges are"
            lines.append(f"    {named} in --format json, under restructuring.")
        lines.append(
            "    Worth checking whether those edges are needed at build time: each "
            f"one is evidence, not a verdict ({_LOOKS_THE_SAME}), and the "
            "projection is a replay of this run's durations, not a re-capture."
        )
        lines.append("")
    return lines


#: `bga capture report`'s own note covers the other case: the opens are there and the project is not.
RECORD_THE_OPENS = "the capture recorded no opened files; `bga snapshot --trace-opens -- <your build>` records them"


def reads_unmeasured(native_report: dict) -> Optional[str]:
    """UX-3701: why this report names no never-read dependency when it measured none; `None` where it did look."""
    declared = native_report.get("declared_vs_used") or {}
    if declared.get("available"):
        return None
    return declared.get("note") or RECORD_THE_OPENS


def format_correlation(result: dict) -> str:
    """Human-readable join, leading with what to do next."""
    lines = ["=" * 60, "Two-Plane Correlation (Plane 1 x Plane 2)", "=" * 60]
    if result.get("run_id"):
        lines.append(f"Run: {result['run_id']}")
    instance = result.get("run_instance") or {}
    if instance.get("started_at"):
        lines.append(
            f"Instance: {instance['started_at']}" + (f"  {instance['run_dir']}" if instance.get("run_dir") else "")
        )
    if len(lines) > 3:
        lines.append("")
    # UX-56: said before the join, because it invalidates it.
    if result.get("attribution_unreliable"):
        if result["attribution_unreliable"].startswith(plane2_shape.OTHER_BUILD):
            lines += ["NO USABLE JOIN: the report is not this run's.", f"  {result['attribution_unreliable']}"]
            lines += ["  Nothing is recommended from this pair of artifacts.", "=" * 60]
            return "\n".join(lines)
        lines.append("NO USABLE JOIN: Plane 2's element attribution is unreliable.")
        lines.append(f"  {result['attribution_unreliable']}")
        lines.append("")
        lines.append(
            "  The join key on the Plane 2 side is not an element UID, so no row "
            "below would mean anything. Nothing is recommended from this pair of "
            "artifacts."
        )
        lines.append("=" * 60)
        return "\n".join(lines)
    # UX-66: stated before the rows, because it scopes them.
    if result.get("attribution_partial"):
        lines.append("PARTIAL ATTRIBUTION — the rows below are correct for the")
        lines.append("elements they name, and say nothing about the rest:")
        lines.append(f"  {result['attribution_partial']}")
        lines.append("")
    coverage = result["coverage"]
    lines.append(
        f"Joined {_count(coverage['joined_elements'], 'element')} on element UID "
        f"({coverage['plane1_elements']} in Plane 1, "
        f"{coverage['plane2_elements']} traced in Plane 2)"
    )
    if coverage["plane1_only_with_impact"]:
        lines.append("  Not traced, but Plane 1 says they matter: " + ", ".join(coverage["plane1_only_with_impact"]))
    # UX-72: `UX-68` filtered these out for good reason - a dependency
    # that stages almost nothing of its own cannot be shown unused by
    # nobody reading it - but a filtered population that is never
    # mentioned is indistinguishable from one that does not exist.
    # UX-66: said before the rows, because it says the mapping produced
    # names that are not elements - which is the failure mode `UX-56`
    # measured and this check exists to stop reaching a reader.
    if coverage.get("undeclared_plane2_elements"):
        names = coverage["undeclared_plane2_elements"]
        lines.append(
            f"  {_count(len(names), 'Plane 2 name')} are not declared elements and are "
            f"excluded from the rows below: {', '.join(names[:5])}"
            + (f" (+{len(names) - 5} more)" if len(names) > 5 else "")
        )
    if coverage.get("aggregating_dependency_pairs"):
        lines.append(
            f"  {_count(coverage['aggregating_dependency_pairs'], 'further dependency pair')} "
            f"set aside as aggregating — they stage almost nothing of "
            f"their own, so 'nobody opened it' says nothing about them; "
            f"see --format json for the list"
        )
    if result.get("reads_unmeasured"):
        lines.append(f"  Which dependencies are never read: not measured, {result['reads_unmeasured'].rstrip('.')}.")
    # UX-104: the whole-build memory answer, once, before the per-element
    # rows that used to tell the reader to work it out themselves.
    envelope = result.get("memory_envelope") or {}
    at_observed = envelope.get("at_observed_builders")
    if at_observed:
        host_gb = envelope["host_memory_bytes"] / GIB
        line = (
            f"  Memory envelope: {at_observed['builders']} builders of this shape "
            f"peak at ~{at_observed['envelope_bytes'] / GIB:.1f} GB of {host_gb:.1f} GB "
            f"({qty.share(at_observed['share_of_host'])})"
        )
        ceiling = envelope.get("first_builders_that_does_not_fit")
        if ceiling:
            line += f"; {ceiling} would not fit"
        else:
            higher = [p for p in envelope["projections"] if p["builders"] > at_observed["builders"]]
            if higher:
                line += f"; {higher[-1]['builders']} would still fit, so memory is not what binds first here"
        lines.append(line)
        lines.append(f"    ({envelope['note']})")
    lines.append("")

    # UX-100: granularity, beside the other whole-graph conclusions.
    # Grouped by the caveat they share: the JSON keeps one entry per
    # element, because that is what a CI consumer keys on, and the text
    # says the shared half once.
    grouped: list[tuple[tuple[str, str, str], list[dict]]] = []
    for finding in result.get("granularity") or []:
        key = (finding['severity'], finding['id'], finding.get('rationale') or '')
        if grouped and grouped[-1][0] == key:
            grouped[-1][1].append(finding)
        else:
            grouped.append((key, [finding]))
    for (severity, finding_id, rationale), group in grouped:
        head, *rest = group
        lines.append(f"[{severity}] {finding_id}: {head['title']}")
        for finding in rest:
            lines.append(f"  ...and {finding['title']}")
        if rationale:
            lines.append(f"  {rationale}")
        lines.append("")

    # UX-82: before the per-element rows. A structural conclusion
    # outranks the individual measurements it is drawn from.
    lines.extend(_restructuring_lines(result))

    actionable = result["actionable"]
    if not actionable:
        lines.append("No element has a finding in both planes worth acting on.")
    else:
        lines.append("What to do next (ranked by Plane 1 impact):")
        # UX-71: said before the rows, because it tells the reader
        # whether the order below means anything.
        ranking = result.get("ranking") or {}
        if ranking.get("slots_set_the_wall"):
            lines.append(
                "  NOTE: slots set this run's wall, so the savings below shorten the path, not the build; "
                "take what to shorten first from `bga analyze`"
            )
        if ranking.get("degenerate"):
            tied = ranking.get("tied_saving_us")
            tied_text = f" ({qty.duration(tied)})" if tied else ""
            lines.append(
                f"  NOTE: every ranked element carries the same Plane 1 "
                f"impact{tied_text}, so the order below is alphabetical, not an "
                f"impact ranking — read the rows, not their positions"
            )
        # Capped with an overflow line, the same house pattern UX-33 uses:
        # a real project produces one of these per element, and a list
        # nobody reads to the end is a list that hid its own first item.
        # UX-89: elements whose finding *sets* are identical share one
        # block. A single-element group renders exactly as it always did,
        # so nothing changes for the case that was never repetitive.
        groups = _grouped_blocks(actionable)
        shown, elements_shown = 0, 0
        for elements, entries, signature in groups:
            if shown >= _SHOWN_MAX:
                break
            shown += 1
            elements_shown += len(entries)
            lines.append(f"  {_group_header(elements, entries)}")
            for index, step in enumerate(entries[0]["recommendations"]):
                if len(entries) == 1:
                    lines.append(f"    - {step['text']}")
                    continue
                grouped = _grouped_line(signature[index], entries, step['text'])
                # A finding whose figures do not generalize keeps the
                # first member's own words rather than being summarized
                # into something the measurement does not say.
                lines.append(f"    - {grouped or step['text']}")
            coverages = [e["cpu_coverage"] for e in entries if e["cpu_coverage"] is not None]
            if coverages and min(coverages) < 1.0:
                span = _collapse_range(coverages, lambda v: f"{v * 100:.0f}", "%")
                scope = "this element's" if len(entries) == 1 else "each element's"
                lines.append(f"    ({span} of {scope} processes were measured)")
        if elements_shown < len(actionable):
            lines.append(
                f"  (+{_count(len(actionable) - elements_shown, 'more element')} with findings, see --format json)"
            )
    lines.append("")
    lines.append(f"({result['note']})")
    lines.append("=" * 60)
    return "\n".join(lines)
