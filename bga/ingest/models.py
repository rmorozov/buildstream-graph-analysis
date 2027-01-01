"""
Data models for bga.

Defines the core data structures used throughout the analyzer.
All timestamps and durations use int64 microseconds.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

# BuildStream plugin kinds (Element.element_kind, P4-08) that are
# typically thin structural/aggregation elements - no real compilation of
# their own (junction: reference to another project; import/filter/compose:
# no-transform passthroughs; stack: BST_ELEMENT_HAS_ARTIFACT=False,
# get_unique_key() returns a constant - BuildStream 2.7.0 and 2.8.2
# source, see docs/backlog/tasks/P4-15-stack-consolidation-heuristic.md). Used
# only to *annotate/flag* diagnostic signal listings (P4-12 Direction 2/
# P4-15 Direction 2) - never to silently exclude or reweight a directly
# observed duration (P4-12's own Out of Scope). Deliberately a closed,
# explicit list, not a heuristic guess: an unrecognized/custom kind (or
# no element_kind at all) is never included here, so it's never flagged
# as "probably not real work" without real grounds to say so.
STRUCTURAL_ELEMENT_KINDS = frozenset({"junction", "import", "filter", "compose", "stack"})


class TaskKind(Enum):
    """Task kinds as defined in Part 5.2."""

    TRACK = "TRACK"
    PULL = "PULL"
    FETCH = "FETCH"
    BUILD = "BUILD"
    PUSH = "PUSH"
    OTHER = "OTHER"


class Resource(Enum):
    """Resources as defined in Part 31.2."""

    PROCESS = "PROCESS"
    DOWNLOAD = "DOWNLOAD"
    UPLOAD = "UPLOAD"
    CACHE = "CACHE"
    OTHER = "OTHER"


class AttributionCategory(Enum):
    """Measured attribution categories from Part 11."""

    EXECUTION_ON_CHAIN = "EXECUTION_ON_CHAIN"
    DEPENDENCY_WAIT = "DEPENDENCY_WAIT"
    RESOURCE_WAIT = "RESOURCE_WAIT"
    SCHEDULER_WAIT = "SCHEDULER_WAIT"
    IDLE = "IDLE"
    RETRY_WAIT = "RETRY_WAIT"
    UNTRACKED_HEAD = "UNTRACKED_HEAD"
    UNTRACKED_TAIL = "UNTRACKED_TAIL"


@dataclass(frozen=True)
class RunContext:
    """
    run-context/v9 schema from Part 32.1.

    Contains metadata about the CI run being analyzed.
    """

    trace_epsilon_us: int = 50000  # Default 50ms
    wall_start_us: Optional[int] = None
    wall_end_us: Optional[int] = None
    host: Optional[str] = None
    resource_capacities: dict[str, int] = field(default_factory=dict)
    max_jobs: Optional[int] = None
    cpu_accounting: Optional[dict] = None
    # Real native `--max-jobs` (per-element internal build-system
    # parallelism, e.g. `make -jN`) and the real host CPU core count at
    # capture time - UX-12. Deliberately separate from `max_jobs` above,
    # which is run-context/v9's own spec-defined field and actually means
    # `builders` (BuildStream's element-dispatch concurrency, a different,
    # unrelated concept - see tools/bst_log_to_chrome_trace.py's
    # get_scheduler_config docstring). Both optional/best-effort: neither
    # is visible in a BuildStream log itself, so extraction tooling can
    # only populate them when told (native_max_jobs) or when the capture
    # environment supports querying it (host_cpu_count).
    native_max_jobs: Optional[int] = None
    # UX-29: where `native_max_jobs` came from -
    # "parsed_from_invocation" (recovered from the wrapper's own
    # `Executing command:` line, the common case now) or
    # "operator_declared" (an explicit --native-max-jobs, which wins).
    # None when `native_max_jobs` itself is absent. Same role as UX-17's
    # `effective_cpus_source`: the capacity guards certify against this
    # number, so where it came from is part of the claim.
    native_max_jobs_source: Optional[str] = None
    host_cpu_count: Optional[int] = None
    # UX-1364: physical cores among the logical CPUs; None in an older run context.
    host_physical_cores: Optional[int] = None
    # Operator-declared CPU budget (UX-15) - the number of cores this
    # build is *intended* to use, as opposed to `host_cpu_count`'s
    # detected value. Not redundant with host_cpu_count: cgroup CFS
    # bandwidth control (cpu.max / cpu.cfs_quota_us+cpu.cfs_period_us -
    # what `docker run --cpus=N`/Kubernetes `resources.limits.cpu`
    # actually use) throttles CPU *time*, not core *identity*, so
    # `os.sched_getaffinity()` (host_cpu_count's own detection method)
    # cannot see it - a container with a 2.5-CPU quota still reports
    # full host affinity. A user may also simply want to reserve
    # headroom on a shared machine, independent of any cgroup at all.
    # When present, this is what `bga`'s own capacity-aware checks
    # (_check_process_oversubscription) treat as the governing ceiling,
    # not host_cpu_count - operator intent over raw hardware detection.
    cpu_budget: Optional[int] = None
    # Memory oversubscription guard (UX-21) - both purely operator-
    # declared, mirroring cpu_budget's own pattern: no real per-task
    # memory measurement source exists in this ingestion pipeline
    # (analogous to P1-33's own CPU-accounting honesty), so this is a
    # coarse, explicitly-labeled *estimate*, not a measurement.
    # memory_budget_mb: the operator's declared memory envelope for this
    # build (analogous to cpu_budget, but memory has no host-detection
    # counterpart here - deliberately scoped out, see UX-21's own
    # doc). estimated_job_memory_mb: a rough, operator-supplied estimate
    # of one concurrent build job's memory footprint (a single constant
    # today, not a per-element_kind heuristic - see UX-21's Required Fix
    # item 1 for why). `_check_memory_oversubscription`
    # (bga/analyzer.py) compares `builders x native_max_jobs x
    # estimated_job_memory_mb` against `memory_budget_mb` - the same
    # shape as `_check_process_oversubscription`'s own CPU check, a
    # genuinely independent resource dimension (a config can be
    # memory-oversubscribed while CPU-fine, or vice versa).
    memory_budget_mb: Optional[int] = None
    # UX-104: the host's own total RAM at capture time, auto-detected by
    # the run-context producers. The denominator that turns Plane 2's
    # measured per-element peaks into an answer about `--builders`.
    # Distinct from `memory_budget_mb`, which is what the operator
    # *intends* to use: a budget is a policy, this is a fact.
    host_memory_mb: Optional[int] = None
    estimated_job_memory_mb: Optional[int] = None
    exclusive_resources: list[str] = field(default_factory=list)  # Part 31.3
    # BuildStream's own top-level, non-element-scoped pipeline phases
    # (e.g. "Query cache", "Resolving elements") - not part of run-context/v9's
    # spec-mandated minimal schema (Part 32.1), an additive extension
    # `tools/bst_extract_run.py` populates from the real log. Each entry:
    # {"phase": str, "elapsed_us": int}. See docs/backlog/tasks/P4-14-cache-query-overhead-visibility.md.
    pipeline_overhead: list[dict] = field(default_factory=list)
    # Run-identity manifest (I8, P1-37) - not part of run-context/v9's
    # spec-mandated schema (the spec states I8's invariant but defines no
    # concrete field/mechanism for it anywhere), an additive extension
    # `tools/bst_extract_run.py` populates: {"manifest_hash": str,
    # "targets": [...], "scheduler": {...}, "project_git_commit":
    # Optional[str], "project_refs_sha256": Optional[str]}. The same
    # manifest_hash is embedded as Graph.run_identity_hash and
    # Trace.run_identity_hash - see bga/ingest/loader.py::load_all's
    # cross-check. See docs/backlog/tasks/P1-37-run-identity-not-captured-or-enforced.md.
    run_identity: Optional[dict] = None
    # UX-186: which machine measured this run - `host/v1`, written by
    # both run-context producers. Distinct from `host` above, which is an
    # operator-supplied *identifier* (`--host ci-runner-1`): that names
    # the machine, this describes it (CPU model and count, memory,
    # kernel, distro, toolchain versions). `None` for every capture taken
    # before this field existed, and those still compare - a tool that
    # refused every baseline older than itself would be telling users to
    # throw away the ones they came with.
    host_manifest: Optional[dict] = None
    # UX-898/UX-903: what the build *was* - `{type, variant}`, declared
    # at capture time. `host_manifest` above says which machine ran it;
    # this says whether it was a nightly or a review build and whether
    # it was under a sanitizer. `None` for every capture that declared
    # neither, which is every capture taken before this field existed,
    # and those compare exactly as they did.
    build_class: Optional[dict] = None
    # `UX-4007`: the release the pipeline declared, `None` where it declared none.
    release: Optional[str] = None
    # `run-context/v9`'s `queue_seam.queue_wait_us`; `None` where the wait was not measured.
    queue_wait_us: Optional[int] = None
    # UX-249: which build of `bga` wrote this run directory, and the
    # contract set it had. Same path and same rule as `host_manifest`
    # above, for the same reason - it is a fact about *which run this
    # is*. `None` for every capture taken before the stamp existed, and
    # `UX-250` treats that absence as a named unknown rather than as
    # agreement: a tool that refused every artifact older than itself
    # would be telling users to throw away the history they came with.
    producer: Optional[dict] = None
    # UX-54: whether the build this run describes actually succeeded -
    # not part of run-context/v9's spec-mandated schema (the spec has no
    # concept of a failed run at all), an additive extension
    # `tools/bst_extract_run.py` populates from the log's own per-element
    # terminal statuses: {"failed_elements": [str], "failed_count": int}.
    # Absent means "not recorded" and is *not* the same as "succeeded":
    # every capture taken before this field existed omits it, and none of
    # them may be presented as a known-good run on that basis.
    build_outcome: Optional[dict] = None
    # UX-55: BuildStream's own closing Pipeline Summary, keyed by queue -
    # `{"build": {"processed": int, "skipped": int, "failed": int}, ...}`, and `cut` after a stop (UX-4683).
    # Another additive run-context/v9 extension. `skipped` is the count
    # of elements that were already cached, and it is the only thing in a
    # capture that distinguishes the two CI scenarios this tool serves: a
    # nightly with caches off (nothing skipped, every signal is about the
    # whole project) from a pre-commit run (most elements skipped, the
    # analysis is only about the few that rebuilt).
    queue_summary: Optional[dict] = None
    # UX-110: each task's duration measured twice - the wrapped log's own
    # timestamps, stamped when the wrapper *read* each line, against
    # BuildStream's `[HH:MM:SS]` elapsed prefix, its own timing truncated
    # to whole seconds. Another additive run-context/v9 extension, and
    # the resolution of every Plane 1 duration in the run:
    # `{"tasks_compared": int, "tasks_shorter_than_bst": int,
    #   "shorter_than_bst": [...], "worst_shortfall_s": float,
    #   "worst_excess_s": float}`. Absent on a raw-format capture, which
    # has no second measurement - and "not compared" must stay
    # distinguishable from "compared and agreed".
    timestamp_agreement: Optional[dict] = None
    # UX-851: the mode `bga capture` ran the jobserver in, and what it
    # weighed to size it. `{"mode": "off"|"auto"|"n", "ceiling":
    # Optional[int], "auth": Optional[str], "project_max_jobs":
    # Optional[int]}`. `None` (not the off-shaped dict) for a capture
    # older than this field - `_run_instance` fills the off default only
    # at publish time, so this stays a genuine absence here, the same
    # convention `host_manifest` above already holds.
    jobserver: Optional[dict] = None
    # UX-896: what the local cache was configured to hold, and what the
    # volume under it can give - `{"cachedir", "quota_declared",
    # "quota_bytes", "reserved_declared", "reserved_bytes",
    # "low_watermark_declared", "volume_total_bytes",
    # "volume_free_bytes", "cache_used_bytes", "cache_used_source"}`.
    # Another additive run-context/v9 extension, and the only thing in a
    # capture that separates a cache too small to hold the project from
    # a cache whose keys move: both rebuild, and before this only the
    # second had a name. `None` for every capture taken before the
    # field existed, and each field inside `None` rather than `0` when
    # unread - a quota of `infinity` is a declared quota with no byte
    # value, not a quota of nothing.
    cache_capacity: Optional[dict] = None

    # `UX-907`: and what each element's artifact weighs inside that
    # cache - `{elements: {uid: {files_bytes, buildtree_bytes, source}},
    # run_unique_bytes, walk_dirs_read}`, from a walk of the CAS the
    # refs point into. `None` for every capture taken without
    # `--artifact-weights`, which is the default.
    artifact_weights: Optional[dict] = None

    # `UX-1807`: and what each element produced, as digests - `{elements:
    # {uid: {weak_key, files, public_data, source}}}`, one ref read per
    # element. `None` for every capture taken before the field existed.
    artifact_outputs: Optional[dict] = None

    # `UX-3621`: `{elements: {uid: {answered, ran}}, logs_read, logs_unread}`, the elements whose commands an action
    # cache answered. `None` for every capture taken before the field existed.
    reused_commands: Optional[dict] = None

    @property
    def plane1_resolution_s(self) -> Optional[float]:
        """UX-110: how far a Plane 1 duration in this run may be from the
        truth, from the run's own two measurements of it. `None` when
        nothing was compared."""
        agreement = self.timestamp_agreement or {}
        if not agreement.get("tasks_compared"):
            return None
        return max(
            abs(agreement.get("worst_shortfall_s") or 0.0),
            abs(agreement.get("worst_excess_s") or 0.0),
        )

    @property
    def build_queue(self) -> dict:
        """The build queue's counts, or `{}` when not recorded."""
        return (self.queue_summary or {}).get("build") or {}

    @property
    def cached_element_count(self) -> Optional[int]:
        """Elements BuildStream skipped because they were already
        cached, or `None` when the capture does not say."""
        skipped = self.build_queue.get("skipped")
        return skipped if isinstance(skipped, int) else None

    @property
    def built_element_count(self) -> Optional[int]:
        """Elements BuildStream actually built, or `None` when the
        capture does not say. This is the checksum for coverage: it must
        equal the number of elements that produced a BUILD task, or the
        extraction lost something real."""
        processed = self.build_queue.get("processed")
        return processed if isinstance(processed, int) else None

    @property
    def run_mode(self) -> str:
        """`'full'`, `'incremental'`, or `'unknown'`.

        The two CI scenarios differ in what the numbers are *about*, not
        in how they are computed. A nightly with caches off builds every
        element, so coverage should be total and every floor certifies
        the whole project. A pre-commit run rebuilds a handful of
        elements on top of a cached base, so most of the graph has no
        task at all - which is correct and expected, and which `bga`
        used to report as lost measurements (`UX-55`).

        `'unknown'` when the capture predates this field or the log had
        no Pipeline Summary; it must not be silently treated as either.
        """
        cached = self.cached_element_count
        if cached is None:
            return "unknown"
        return "incremental" if cached > 0 else "full"

    @property
    def failed_elements(self) -> list[str]:
        """Elements whose task ended in FAILURE, or `[]` when the
        producer recorded no outcome at all. Use `build_outcome is None`
        to distinguish "no failures" from "unknown"."""
        if not self.build_outcome:
            return []
        return list(self.build_outcome.get("failed_elements", []))

    @property
    def cut_elements(self) -> list[str]:
        """`UX-4469`: elements whose task the stop ended; `[]` also where an older capture counts them failed."""
        return list((self.build_outcome or {}).get("cut_elements") or [])

    @property
    def interrupted(self) -> bool:
        """Was this build stopped by the user before it finished?

        `UX-157`. Distinct from `failed_elements`: nothing failed, the
        user pressed Ctrl-C. Both make the run *incomplete*, which is
        what every consumer of this actually cares about, so they are
        answered together by `incomplete_reason` below.
        """
        return bool((self.build_outcome or {}).get("interrupted"))

    @property
    def suspension(self) -> Optional[dict]:
        """Did the machine sleep while this ran, and for how long?

        `{"suspended_seconds": float}`, read from `build_outcome` where
        it lives on disk beside `interrupted` - the same claim, that this
        run did not finish the way a measurement has to.

        `UX-197` deleted a `suspended` *field* that sat one letter from
        this property's name, was never assigned by anything, and would
        have answered `None` for a run that really did sleep. This
        property is the only way to ask.

        `UX-185`. A third way to be incomplete, and the quietest: the
        hook and the spine stamp `CLOCK_MONOTONIC`, which does not
        advance during suspend, while Plane 1 stamps wall clock. So a
        capture that met a laptop lid has one plane counting the sleep
        as build time and the other not - and nothing about the run
        looks wrong.
        """
        return (self.build_outcome or {}).get("suspended") or None

    @property
    def incomplete_reason(self) -> Optional[str]:
        """Why this build is not a measurement, or `None` if it is one.

        `UX-156` refuses to verdict an unfinished build; `UX-157` added
        the second way to be unfinished, `UX-185` the third. One
        accessor so a consumer cannot handle one and forget the others -
        which is what happened between the first two items.
        """
        if self.failed_elements:
            return "failed"
        if self.interrupted:
            return "interrupted"
        if self.suspension:
            return "suspended"
        return None

    @property
    def wall_clock_us(self) -> Optional[int]:
        """Wall clock duration in microseconds."""
        if self.wall_start_us is not None and self.wall_end_us is not None:
            return self.wall_end_us - self.wall_start_us
        return None


@dataclass(frozen=True)
class Element:
    """
    Element from graph/v9 schema (Part 32.2).

    Represents a BuildStream element.
    """

    uid: str
    cache_key: Optional[str] = None
    requested_target: bool = False
    # BuildStream's own plugin kind (e.g. "import", "manual", "junction",
    # "autotools") - not part of graph/v9's spec-mandated minimal schema
    # (Part 32.2), an additive extension `tools/bst_show_to_graph.py`
    # populates from real `bst show`'s `%{kind}` symbol. Not yet read by
    # any analysis consumer - see docs/backlog/tasks/P4-12 for planned heuristics.
    element_kind: Optional[str] = None
    # Real per-element `--max-jobs`-equivalent override (UX-22) - a real
    # BuildStream possibility (`public: bst: max-jobs:`, distinct from
    # `RunContext.native_max_jobs`'s single global value, UX-12) that
    # `tools/bst_show_to_graph.py` captures from `bst show`'s `%{public}`
    # symbol. None (not defaulted) when the element doesn't override it -
    # meaning "use the global native_max_jobs", not "explicitly set to
    # some default". See `bga/structural/serialization_points.py`'s
    # large-serialization-point detection for the one real consumer.
    max_jobs: Optional[int] = None
    # UX-31: BuildStream's real per-element parallelism control
    # (`variables: notparallel: True`), captured from `bst show`'s
    # `%{vars}`. True/False/None (not set) - the cause behind a pinned
    # `max_jobs`, kept separate because "pinned on purpose" and "the
    # project default happens to be low" are different facts.
    notparallel: Optional[bool] = None


@dataclass(frozen=True)
class TaskKey:
    """
    Task identifier as defined in Part 5.2.

    Format: element_uid|task_kind|phase|attempt
    """

    element_uid: str
    task_kind: TaskKind
    phase: str
    attempt: int = 0

    def __str__(self) -> str:
        return f"{self.element_uid}|{self.task_kind.value}|{self.phase}|{self.attempt}"

    @classmethod
    def from_string(cls, s: str) -> 'TaskKey':
        """Parse a task key string."""
        parts = s.split('|')
        if len(parts) < 3:
            raise ValueError(f"Invalid task key format: {s}")

        element_uid = parts[0]
        task_kind = TaskKind(parts[1]) if parts[1] in [k.value for k in TaskKind] else TaskKind.OTHER
        phase = parts[2]
        attempt = int(parts[3]) if len(parts) > 3 else 0

        return cls(element_uid=element_uid, task_kind=task_kind, phase=phase, attempt=attempt)


@dataclass(frozen=True)
class TaskSpan:
    """
    Task span from trace/v9 schema (Part 32.3).

    Represents one task execution interval.
    """

    task_key: TaskKey
    ts_us: int  # Start timestamp in microseconds
    dur_us: int  # Duration in microseconds
    resources: list[Resource] = field(default_factory=list)
    primary_resource: Optional[Resource] = None
    # UX-62: BuildStream's own terminal status for this task attempt
    # ("SUCCESS", "FAILURE", ...). None means the capture did not record
    # it - every capture before UX-62, and any log line whose status the
    # converter could not read. Never defaulted to "SUCCESS": a task that
    # was not observed to succeed and one that did are different claims,
    # which is the same rule `UX-45` applies to unmeasured CPU time.
    status: Optional[str] = None

    @property
    def failed(self) -> bool:
        """Whether this attempt is *known* to have failed. False for an
        unrecorded status, so an old capture keeps today's behaviour."""
        return self.status == "FAILURE"

    @property
    def finish_us(self) -> int:
        """Finish timestamp in microseconds."""
        return self.ts_us + self.dur_us


@dataclass(frozen=True)
class PhaseSpan:
    """
    Phase span from trace/v9 schema (Part 32.3).

    Represents a background phase interval (annotation only).
    """

    name: str
    ts_us: int
    dur_us: int

    @property
    def finish_us(self) -> int:
        """Finish timestamp in microseconds."""
        return self.ts_us + self.dur_us


@dataclass(frozen=True)
class DependencyEdge:
    """
    Dependency edge in the Element Dependency Graph.

    Represents: predecessor -> successor
    """

    predecessor: str  # element uid
    successor: str  # element uid
    dependency_type: str = "build"  # "build" or "runtime"
    also_runtime: Optional[bool] = None  # a "build" edge that is a runtime one too; None: not recorded (UX-1807)


@dataclass
class Graph:
    """
    graph/v9 schema from Part 32.2.

    Contains elements and their dependencies.
    """

    elements: list[Element] = field(default_factory=list)
    dependencies: list[DependencyEdge] = field(default_factory=list)
    # UX-683: the declared foundation tier - uids validated against
    # `elements` at extraction time, never a kind-based guess.
    foundation: frozenset[str] = field(default_factory=frozenset)
    # The build's `bst` options before the subcommand; None where the run records none (UX-2845).
    bst_global_options: Optional[list[str]] = None

    # Derived metrics (computed during analysis)
    in_degree: dict[str, int] = field(default_factory=dict)
    out_degree: dict[str, int] = field(default_factory=dict)
    unweighted_depth: dict[str, int] = field(default_factory=dict)
    reachable_downstream_count: dict[str, int] = field(default_factory=dict)
    # Run-identity manifest hash (I8, P1-37) - see
    # RunContext.run_identity's docstring for what it covers. None for
    # older/hand-built run directories without one.
    run_identity_hash: Optional[str] = None
    # UX-1074: the shared bitset reachability closure, built once and
    # cached here so `compute_reachability`'s five call sites share it -
    # never serialized (excluded from repr/eq).
    reachability_closure_cache: Optional[Any] = field(default=None, repr=False, compare=False)
    # UX-4468: `bga.graph.waits.what_ran` of the run; None where no trace is known, and every build edge gates.
    ran: Optional[Any] = field(default=None, repr=False, compare=False)
    gating_cache: Optional[list] = field(default=None, repr=False, compare=False)


@dataclass
class Trace:
    """
    trace/v9 schema from Part 32.3.

    Contains task spans and phase spans.
    """

    spans: list[TaskSpan] = field(default_factory=list)
    phases: list[PhaseSpan] = field(default_factory=list)
    # Run-identity manifest hash (I8, P1-37) - see RunContext.run_identity.
    run_identity_hash: Optional[str] = None


@dataclass
class NormalizedTask:
    """
    Normalized task after timestamp quantization and clamping.

    Part 3.2-3.4 describe normalization rules.
    """

    task_key: TaskKey
    ready_us: int  # When task became dependency-ready
    start_us: int  # When task actually started (may be clamped)
    finish_us: int  # Immutable finish time
    dependencies: list[str] = field(default_factory=list)  # Predecessor task keys
    resources: list[Resource] = field(default_factory=list)
    primary_resource: Optional[Resource] = None
    # UX-62: carried through from the span, same None-means-unrecorded
    # rule. Attribution deliberately still counts a failed attempt's
    # duration as EXECUTION_ON_CHAIN - changing that moves `I4`'s
    # identity and is a decision with a proof obligation, not a
    # re-bucketing - but the report can now *say* how much of the chain
    # was work that was thrown away.
    status: Optional[str] = None

    @property
    def failed(self) -> bool:
        return self.status == "FAILURE"

    def __post_init__(self):
        """A negative-duration NormalizedTask is never valid (P1-36) -
        finish is immutable (Part 3.4) and start is clamped forward, not
        backward, so start' <= finish' must hold for every real task by
        construction. Enforced here, not just in
        bga/normalize/timestamps.py::clamp_task_starts (the one call site
        that produces these today), so any *future* caller gets the same
        guarantee structurally rather than by convention."""
        if self.finish_us < self.start_us:
            raise ValueError(
                f"NormalizedTask {self.task_key} has finish_us ({self.finish_us}) "
                f"< start_us ({self.start_us}) - negative duration. This must be caught "
                "and reported as a violation before construction, not constructed and "
                "discovered later (see bga/normalize/timestamps.py::clamp_task_starts)."
            )

    @property
    def dur_us(self) -> int:
        """Duration in microseconds (may differ from original due to clamping)."""
        return self.finish_us - self.start_us

    @property
    def wait_us(self) -> int:
        """Wait time (dependency wait) in microseconds."""
        return max(0, self.start_us - self.ready_us)


@dataclass
class OccupancySegment:
    """
    One segment of the occupancy step function (Part 4.1).

    Represents [start_us, end_us) with a specific set of active tasks.
    """

    start_us: int
    end_us: int
    active_tasks: set[str]  # Set of task keys
    active_resources: dict[Resource, int] = field(default_factory=dict)  # resource -> count


@dataclass
class AnalysisResult:
    """
    analysis/v9 schema from Part 32.4.

    The complete output of the analyzer.
    """

    attribution: dict = field(default_factory=dict)
    occupancy: dict = field(default_factory=dict)
    timeline: dict = field(default_factory=dict)
    floors: dict = field(default_factory=dict)
    signals: dict = field(default_factory=dict)
    utilisation: dict = field(default_factory=dict)
    model: dict = field(default_factory=dict)
    confidence: dict = field(default_factory=dict)
    violations: list = field(default_factory=list)
    structural: dict = field(default_factory=dict)
    run_id: str = ""
    # UX-95: which capture this is, as opposed to `run_id`, which says
    # which captures are comparable. `{started_at, started_at_us,
    # run_dir}`, each key present only when the run directory recorded
    # it. Additive - nothing reads `run_id` differently because of it.
    run_instance: dict = field(default_factory=dict)
    # `bga.build_rate`'s declared rate: the text report prices a day with it, and no document publishes it.
    build_rate: Optional[dict] = None
    # UX-104: what this build's measured per-element memory peaks imply
    # for `--builders`, against the host's real RAM. Populated only when
    # a Plane 2 report is supplied and the capture recorded the host's
    # memory - the arithmetic needs both.
    memory_envelope: dict = field(default_factory=dict)
    # UX-3041: `bga.slot_memory.advise`'s answer, or None
    slot_memory: Optional[dict] = None
    # UX-676: cores busy against the capacity the scheduler configured
    # and the cores the host has, plus the windows that violate it.
    # `{available, absence, ...}` - populated from the host CPU series
    # `UX-675` samples, and carrying a named absence rather than `{}`
    # when a capture predates that item. The two tables are top-level
    # beside it because they are populations, not fields of a summary
    # (`UX-288`'s rule), and each is capped at `INTERVALS_MAX`.
    utilization_envelope: dict = field(default_factory=dict)
    underutilized_intervals: list = field(default_factory=list)
    overcommitted_intervals: list = field(default_factory=list)
    # UX-4487: every sample that wrote to swap, uncapped; `swap-observed` reads it and no document carries it.
    swapped_windows: list = field(default_factory=list)
    # UX-4481: elements building, cores busy and the chain on one axis; empty where nothing was built.
    build_over_time: dict = field(default_factory=dict)
    # UX-329: why Plane 2 is absent from this analysis, as the one
    # sentence the terminal, the page and the export all print. `None`
    # when it is not absent.
    plane2_absence: Optional[str] = None
    #: `UX-2855`: the report `--plane2` named, when it is not the one beside the run.
    plane2_passed: Optional[str] = None
    # UX-740: the tasks this run's epsilon grid published as zero -
    # raw finish after raw start, but both endpoints on one grid point.
    # `{"epsilon_us", "element_count", "elements", "tasks", "note"}`,
    # empty when the run had none.
    duration_resolution: dict = field(default_factory=dict)
    total_duration_us: int = 0
    # BuildStream's own top-level pipeline overhead (Query cache, Resolving
    # elements, etc.) - not part of analysis/v9's spec-mandated schema
    # (Part 32.4), an additive, presentation-only signal (P4-14). Shape:
    # {"phases": [{"phase": str, "elapsed_us": int}, ...], "total_us": int,
    # "fraction_of_horizon": Optional[float]}.
    pipeline_overhead: dict = field(default_factory=dict)
    # UX-110: the measured resolution of every duration in this result -
    # the run's own two independent measurements of each task's length,
    # compared. Not spec-mandated, additive and presentational. Shape:
    # `{"tasks_compared": int, "tasks_shorter_than_bst": int,
    #   "shorter_than_bst": [...], "worst_shortfall_s": float,
    #   "worst_excess_s": float, "resolution_s": float,
    #   "shortest_task_s": Optional[float]}`. Empty when the capture has
    # only one measurement (a raw-format log), which is not the same
    # claim as "the two agreed".
    timestamp_agreement: dict = field(default_factory=dict)
    # Aggregate stats grouped by element_kind (P4-12 Direction 3, `bga
    # graph --by-kind`) - not spec-mandated, additive/presentational.
    # Shape: {kind: {"count": int, "total_duration_us": int,
    # "avg_duration_us": float}}. Elements with no element_kind are
    # bucketed under the explicit "unknown" key, never silently dropped.
    element_kind_summary: dict = field(default_factory=dict)
    # UX-35: this run's capacity verdict, as a small dict the report
    # layer can condition on without re-deriving any capacity arithmetic
    # of its own (the exact divergence UX-17 was resolved to avoid).
    # Shape: {"oversubscribed": bool, "undersubscribed": bool,
    # "checks_ran": bool, "skipped_inputs": [str, ...]}. Populated from
    # _check_process_oversubscription's own already-computed verdict.
    capacity_verdict: dict = field(default_factory=dict)
    # UX-83: what Plane 2 knows about whether more builders would help,
    # when a Plane 2 report was supplied for this same run. Empty
    # otherwise, and every consumer must behave exactly as before when
    # it is - the two planes disagreeing is a real finding, but only
    # when both are actually in hand.
    plane2_capacity: dict = field(default_factory=dict)
    # UX-116: the joint (builders x max-jobs) recommendation - the sweep's
    # scheduling knee, Plane 2's cores-busy, UX-104's memory ceiling and
    # the host's cores, intersected, with the binding constraint named.
    # Populated only alongside `plane2_capacity`, on the same bar UX-83
    # uses: a recommendation without a measured `cores_busy` is a guess.
    capacity_recommendation: dict = field(default_factory=dict)
    # UX-1254: builders, cores and memory in one card, read off the sections above.
    agent_sizing: dict = field(default_factory=dict)
    # UX-1005 track A: a builder count and a pool size, each with the
    # reading it came from - builders from the replay's ready-set
    # width, the pool from UX-1004's recorded knee. Set by
    # `cli._builder_pool_recommendation`, read only by `cli.py`'s own
    # text renderer - never published in `--format json`, which is
    # `analyze/v9`'s own schema surface, not this bounded track's.
    builder_pool_recommendation: dict = field(default_factory=dict)
    # `UX-1073`: what this analysis was computed from (`bga/fingerprint.py`).
    fingerprint: Optional[dict] = None
    # UX-171: the resource blast table, set by `cli._attach_resource_blast`
    # only when a source inventory is in hand. `None` - not `{}` - when
    # it was never attempted, same "not looked for" reason `run_instance`
    # is absent rather than empty (UX-697: was set but undeclared).
    resource_blast: Optional[dict] = None
    # UX-1327: the run rolled up by junction prefix; `None` when no element is junctioned.
    by_junction: Optional[dict] = None
    # UX-1575: elements with a BUILD task this run; slack's density and mesh claim are counted over them.
    built_uids: frozenset = frozenset()
    # UX-1578: the top built elements by own duration x upstream elements that build (`bga/exposure.py`).
    upstream_exposure: list = field(default_factory=list)
    # UX-3414: the top elements by what waits on each, and the shape of what each rebuilds; not published.
    downstream_ranking: list = field(default_factory=list)
    rebuild_distribution: Optional[dict] = None
    # UX-1401: the build edges whose removal prunes the closure, priced by work removed; `None` on a section report.
    pruning_edges: Optional[dict] = None
    # UX-2841: on a capacity-bound run, the elements worth most to shorten, replayed at its own builders.
    slot_savings: Optional[dict] = None
    # UX-202: Plane 2's own coverage of this build, set by
    # `cli._attach_plane2_capacity` when a Plane 2 report is in hand.
    # `None` without one (UX-697: was set but undeclared).
    plane2_coverage: Optional[dict] = None
