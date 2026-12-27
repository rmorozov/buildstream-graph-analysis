"""Shared run-context/v9 assembly pieces used by both real producer tools
(tools/bst_run_context.py, tools/bst_extract_run.py) - UX-18.

Split out because the two tools' capabilities had silently diverged:
tools/bst_extract_run.py picked up native_max_jobs/host_cpu_count
(UX-12) and cpu_budget (UX-15), but tools/bst_run_context.py - the other
of the two producer paths docs/spec/ingestion-pipeline.md documents as
equally valid - never did, even though both build the exact same
run-context/v9 shape from a real BuildStream log. Centralizing the
shared piece here means a future addition to one reaches both instead of
requiring a second, easy-to-forget edit.
"""

import contextlib
import os
import sys
from datetime import datetime, timezone
from typing import Optional

from .bst_log_to_chrome_trace import START_LOG_TIMESTAMP, START_OPERATOR_DECLARED

# `UX-612`: the sources that are a real instant the run produced. A
# start from anywhere else - the log file's mtime, or a producer old
# enough to publish no source at all - is an anchor, and subtracting
# from it yields a figure wrong by however long the build ran before
# the file was last written. Membership rather than a deny-list, so a
# fourth source added without a decision is refused rather than trusted.
START_INSTANT_SOURCES = (START_LOG_TIMESTAMP, START_OPERATOR_DECLARED)


def host_cpu_count():
    """The real number of CPU cores available to this process (UX-12) -
    `os.sched_getaffinity` where available (Linux only, but correct
    under a cgroup/container CPU-share limit, exactly the kind of
    environment `bga`'s own CI runs in - a plain `os.cpu_count()` would
    report the host's full core count even when this process is
    actually confined to fewer), falling back to `os.cpu_count()`
    elsewhere. Returns None if neither is available (unlikely, but
    honest rather than fabricating a number)."""
    if hasattr(os, "sched_getaffinity"):
        try:
            return len(os.sched_getaffinity(0))
        except OSError:
            pass
    return os.cpu_count()


def cpu_topology_counts(sysfs="/sys/devices/system/cpu", allowed=None):
    """`(logical, physical cores, sockets)` from sysfs, or None where unreadable.

    `allowed` restricts to those cpu numbers (the affinity mask)."""
    cores, sockets, logical = set(), set(), 0
    for name in sorted(os.listdir(sysfs)) if os.path.isdir(sysfs) else []:
        topo = os.path.join(sysfs, name, "topology")
        if not (name.startswith("cpu") and name[3:].isdigit() and os.path.isdir(topo)):
            continue
        if allowed is not None and int(name[3:]) not in allowed:
            continue
        try:
            with open(os.path.join(topo, "physical_package_id"), encoding="ascii") as f:
                package = f.read().strip()
            with open(os.path.join(topo, "core_id"), encoding="ascii") as f:
                core = f.read().strip()
        except OSError:
            return None
        logical += 1
        sockets.add(package)
        cores.add((package, core))
    return (logical, len(cores), len(sockets)) if logical else None


def host_physical_cores():
    """Physical cores among the CPUs this process may run on (UX-1364), or None."""
    allowed = os.sched_getaffinity(0) if hasattr(os, "sched_getaffinity") else None
    counts = cpu_topology_counts(allowed=allowed)
    return counts[1] if counts else None


# UX-29 provenance values for `native_max_jobs_source`. `bga`'s own
# capacity guards certify against this number, so where it came from is
# part of the claim - the same reasoning behind UX-17's
# `effective_cpus_source`.
NATIVE_MAX_JOBS_OPERATOR_DECLARED = "operator_declared"
NATIVE_MAX_JOBS_PARSED_FROM_INVOCATION = "parsed_from_invocation"
# `UX-377`: the third route, and the one every default capture takes.
# `--max-jobs` is a *top-level* `bst` option; it is also settable in
# `$XDG_CONFIG_HOME/buildstream.conf` as `build: max-jobs:`, and its
# default of 0 means the host's core count. Only the first of those
# three reaches a command line, so `parsed_from_invocation` recovered
# the value on exactly the route nobody uses and `None` on the two that
# people do - while `graph.json`, in the same snapshot, held the
# resolved value for every element.
NATIVE_MAX_JOBS_RESOLVED_FROM_GRAPH = "resolved_from_graph"


def typical_resolved_max_jobs(graph: dict) -> Optional[int]:
    """The run's own native `max-jobs`, from the resolved per-element
    values `bst show` reported (`UX-31`).

    **The maximum, not the mean or the mode**, and the same rule
    `bga/structural/serialization_points.py` uses for `typical_max_jobs`
    - deliberately, because the two are the same quantity and having
    them disagree would be the defect. An element carrying
    `notparallel: True` resolves to 1 while its siblings resolve to the
    project value; the run-level figure is what the run *generally*
    gave, and the pinned element is a finding against it rather than a
    reason to lower it.

    `None` where no element reports one, which is a graph extracted from
    a `bst` too old to have `max-jobs` in `%{vars}` - reported as absent
    rather than guessed, as everything in this module is.
    """
    values = [element.get("max_jobs") for element in (graph or {}).get("elements", [])]
    resolved = [value for value in values if isinstance(value, int)]
    return max(resolved) if resolved else None


def add_cpu_capacity_fields(
    run_context: dict,
    native_max_jobs: int = None,
    cpu_budget: int = None,
    parsed_native_max_jobs: int = None,
    graph_native_max_jobs: int = None,
) -> None:
    """Mutates `run_context` in place, adding `native_max_jobs` (UX-12),
    `native_max_jobs_source` (UX-29), `host_cpu_count` (UX-12, always
    auto-detected), and `cpu_budget` (UX-15) - all optional fields
    distinct from run-context/v9's own spec-mandated `max_jobs` (which
    actually means `builders`, see
    tools/bst_log_to_chrome_trace.py's get_scheduler_config docstring).

    `native_max_jobs` was originally documented as purely operator-
    supplied, on the grounds that it is not visible in a BuildStream log.
    That is true of BuildStream's own output but not of a *wrapped* log,
    whose very first line records the real invocation
    (`Executing command: bst --builders 4 --max-jobs 4 build all.bst`) -
    UX-29, filed after finding that the entire UX-12/15/16/17/21 capacity-
    guard chain sat inert on every run the documented pipeline produced,
    because nobody passes a flag to re-declare a value the tool already
    had. `parsed_native_max_jobs` carries that recovered value.

    An explicit operator-supplied `native_max_jobs` always wins over the
    parsed one (an operator overriding what the command line said is
    making a deliberate statement, e.g. correcting for a wrapper script
    that rewrites flags), and the winner is recorded in
    `native_max_jobs_source` so a consumer can tell the two apart.
    `graph_native_max_jobs` (`UX-377`) is the third and last tier: the
    typical resolved `max-jobs` from the graph beside this run context,
    used when the invocation carried no flag - which is every default
    capture and every capture whose value came from a user config.

    None of the three present -> both fields omitted, never a guessed
    default.

    `cpu_budget` stays purely operator-supplied. `host_cpu_count` is
    always queried directly from the extraction environment; omitted only
    if detection itself is unavailable.
    """
    if native_max_jobs is not None:
        run_context["native_max_jobs"] = native_max_jobs
        run_context["native_max_jobs_source"] = NATIVE_MAX_JOBS_OPERATOR_DECLARED
    elif parsed_native_max_jobs is not None:
        run_context["native_max_jobs"] = parsed_native_max_jobs
        run_context["native_max_jobs_source"] = NATIVE_MAX_JOBS_PARSED_FROM_INVOCATION
    elif graph_native_max_jobs is not None:
        # `UX-377`: last, so a value on the command line still wins and
        # `native_max_jobs_source` keeps saying which of the three the
        # published number came from. This is the branch a default
        # `bga snapshot` takes, and before it the whole
        # `UX-12`/`15`/`16`/`17`/`21` capacity chain reported
        # "missing: native_max_jobs" with the number in the next file.
        run_context["native_max_jobs"] = graph_native_max_jobs
        run_context["native_max_jobs_source"] = NATIVE_MAX_JOBS_RESOLVED_FROM_GRAPH
    detected_host_cpu_count = host_cpu_count()
    if detected_host_cpu_count is not None:
        run_context["host_cpu_count"] = detected_host_cpu_count
    physical = host_physical_cores()
    if physical is not None:
        run_context["host_physical_cores"] = physical
    if cpu_budget is not None:
        run_context["cpu_budget"] = cpu_budget


def host_memory_mb():
    """The machine's total RAM in MB, or None where it cannot be read.

    `UX-21` scoped memory auto-detection out on the grounds that "real
    per-task memory measurement has no source in this ingestion
    pipeline". `UX-63` gave it one - Plane 2 records each process's peak
    RSS from `getrusage` - so the reason for that scoping no longer
    holds, and `UX-104` needs the *denominator* to turn measured peaks
    into a builders answer.

    Read from `/proc/meminfo`, which is the machine's own figure. Not
    `os.sysconf`, which reports the host's pages even inside a container
    with a lower cgroup limit - the same class of mistake
    `host_cpu_count` avoids by preferring `sched_getaffinity`. A cgroup
    *memory* limit is a further refinement this does not yet read, and
    the field is named `host_memory_mb` rather than `memory_budget_mb`
    so the two never get confused: the operator's declared budget stays
    separate and still wins where it is set.
    """
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def add_host_manifest(run_context: dict) -> None:
    """UX-186: which machine measured this run.

    `host_cpu_count` and `host_memory_mb` above already described the
    machine in two numbers, which call a laptop and a build runner with
    the same core count the same host. The manifest is the rest of that
    description, under one versioned key, so `bga compare` can say
    whether two runs are even about the same machine - it performed no
    host check of any kind before this.

    Best-effort by construction: every field degrades to `None`, and a
    failure to collect never fails an extraction. A capture that could
    not read its own `/proc` still has a run directory.

    **Not** `host`. `UX-186` asked for the manifest under that key, and
    `--host` has published an operator-supplied *identifier* there since
    `UX-12`; taking it would silently redefine a field consumers already
    read, which is the exact drift `UX-190` was filed about. The two
    coexist: `host` names the machine, `host_manifest` describes it.
    """
    from bga import hostinfo

    with contextlib.suppress(Exception):
        run_context["host_manifest"] = hostinfo.collect()


def add_cache_capacity(run_context: dict, with_usage: bool = False) -> None:
    """UX-896: what BuildStream was configured to hold, and what the
    volume under it can give.

    Same best-effort rule as `add_host_manifest` above - a host whose
    configuration cannot be read still gets a run directory, and every
    field inside degrades to `None` rather than to a zero that reads as
    a measured emptiness.

    `with_usage` gates the one part that costs anything, the walk of
    `<cachedir>/cas`. Off, the block still carries the quota and the
    volume, which is what sizing an agent needs; on, it also carries
    what the cache currently holds.
    """
    from bga import cache_capacity

    with contextlib.suppress(Exception):
        run_context["cache_capacity"] = cache_capacity.collect(with_usage=with_usage)


def add_artifact_weights(run_context: dict, project_name: Optional[str], graph: Optional[dict]) -> None:
    """UX-907: what each element's artifact weighs, exactly.

    Same best-effort rule as `add_cache_capacity` above, and the same
    cachedir: this reads the refs BuildStream wrote under it, so a run
    whose capacity block was not collected has nothing to walk. Skipped
    without a project name, because the ref path is keyed on it and a
    guessed one would silently weigh nothing.
    """
    from bga import artifact_weight

    cachedir = (run_context.get("cache_capacity") or {}).get("cachedir")
    if not cachedir or not project_name or not graph:
        return
    elements = [
        (element.get("uid"), element.get("cache_key")) for element in graph.get("elements") or [] if element.get("uid")
    ]
    if not elements:
        return
    with contextlib.suppress(Exception):
        run_context["artifact_weights"] = artifact_weight.weigh_elements(cachedir, project_name, elements)


def add_artifact_outputs(run_context: dict, project_name: Optional[str], graph: Optional[dict]) -> None:
    """UX-1807: what each element produced, as digests, so a later capture can say which rebuilds changed nothing.

    Always on: one ref of under a kilobyte per element, and no walk.
    """
    from bga import artifact_weight

    cachedir = (run_context.get("cache_capacity") or {}).get("cachedir")
    elements = [(e.get("uid"), e.get("cache_key")) for e in (graph or {}).get("elements") or [] if e.get("uid")]
    if not cachedir or not elements:
        return
    with contextlib.suppress(Exception):
        run_context["artifact_outputs"] = {
            "elements": artifact_weight.read_outputs(cachedir, project_name, elements),
        }


def add_reused_commands(run_context: dict, trace_events: list, log_path: Optional[str] = None) -> None:
    """UX-3621: which elements an action cache answered, from the build log each BUILD START line names."""
    from bga import cache_capacity

    try:
        from .reuse.log import asked, heading, reused
    except ImportError:  # invoked as a script rather than as a package module
        from reuse.log import asked, heading, reused

    builds = []
    for event in trace_events:
        args = event.get("args") or {}
        log = event.get("name", "")[len(args.get("element") or "") + 2 : -1]  # `ELEMENT [LOG]`
        if event.get("ph") == "B" and args.get("action") == "build" and log.endswith(".log"):
            builds.append((args["element"], log))
    if builds:
        with contextlib.suppress(Exception):
            root, remote = heading(log_path)
            found = reused(builds, root or cache_capacity.log_root(), remote or asked())
            if found["asked"]:
                run_context["reused_commands"] = found


#: `UX-898`/`UX-903`: the declaration flags, written once. Both
#: producers take them and must not drift - which is what this module
#: is for (`UX-18`) - and pylint counted the second copy as a
#: duplicate block the moment it landed.
_BUILD_TYPE_HELP = (
    "What kind of build this was - night, review, guard, or whatever else "
    "the pipeline declares. Free text; two runs declaring different types "
    "are not one population. Defaults to $BGA_BUILD_TYPE."
)
_VARIANT_HELP = (
    "A named dimension of what this build did - arch=aarch64, "
    "sanitizer=address, coverage=on. Repeatable, because several are true "
    "at once. Defaults to $BGA_BUILD_VARIANT, which takes the "
    "same pairs comma-separated."
)
_RELEASE_HELP = (
    "The release this build belongs to, such as 27.1.0. Free text, kept with the run; "
    "it does not divide builds into populations. Defaults to $BGA_RELEASE."
)


def add_build_class_arguments(parser) -> None:
    """`--build-type`, `--variant` and `--release` on a run-context producer."""
    parser.add_argument("--build-type", default=None, help=_BUILD_TYPE_HELP)
    parser.add_argument("--variant", action="append", default=None, metavar="NAME=VALUE", help=_VARIANT_HELP)
    parser.add_argument("--release", default=None, metavar="NAME", help=_RELEASE_HELP)


def build_class_from_args(args) -> Optional[tuple]:
    """`(build_type, variant)`, or `None` after naming the bad entry.

    `None` rather than an exception so neither `main` grows the same
    four-line `try` - the duplication the ledger caught.
    """
    from bga import buildclass

    try:
        return args.build_type, buildclass.parse_variant(args.variant)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return None


def add_build_class(run_context: dict, build_type: Optional[str] = None, variant: Optional[dict] = None) -> None:
    """UX-898/UX-903: what this build was - its type and its variant.

    Declared, never guessed. The type says when and why the build ran
    (`night`, `review`, `guard`), the variant what it did
    (`arch=aarch64`, `sanitizer=address`), and the comparison class is
    the pair - `bga/buildclass.py` carries the argument.

    Two declaration paths, the environment behind the argument, because
    `bga snapshot` drives the capture through two more processes and a
    CI job has an environment before it has a command line. Same
    precedent as `BGA_JOBSERVER_MODE` (`UX-851`).

    Omitted entirely when nothing is declared, so a capture that says
    nothing is byte-identical to one taken before this existed.
    """
    from bga import buildclass

    with contextlib.suppress(Exception):
        kind = build_type or os.environ.get("BGA_BUILD_TYPE")
        dimensions = dict(variant or {})
        if not dimensions:
            dimensions = buildclass.parse_variant_env(os.environ.get("BGA_BUILD_VARIANT"))
        declared = buildclass.declare(kind, dimensions)
        if declared:
            run_context["build_class"] = declared


def add_release(run_context: dict, release: Optional[str] = None) -> None:
    """`UX-4007`: the release the pipeline says this build belongs to; no key where it says none.

    Beside `build_class`, not in it: two releases of one class are what a trend compares.
    """
    declared = (release or os.environ.get("BGA_RELEASE") or "").strip()
    if declared:
        run_context["release"] = declared


def add_producer(run_context: dict) -> None:
    """UX-249: which build of `bga` wrote this run directory.

    The same shape and the same best-effort rule as
    `add_host_manifest` above, for the same reason: a run directory is
    re-read months later by a different build, and until this landed
    nothing in it said which build that was.

    It records the whole contract set rather than the subset a run
    directory depends on - see `bga/producer.py` for why - and it makes
    no refusal. `UX-250` owns what to refuse on; this only has to make
    the answer available, and a recording that arrives after the policy
    that reads it is a policy with nothing to read.
    """
    from bga import producer

    producer.add(run_context)


def add_memory_capacity_fields(
    run_context: dict,
    memory_budget_mb: int = None,
    estimated_job_memory_mb: int = None,
) -> None:
    """Mutates `run_context` in place, adding `memory_budget_mb`/
    `estimated_job_memory_mb` (UX-21) - both purely operator-supplied,
    same pattern as `native_max_jobs`/`cpu_budget` above: omitted when
    not given, never defaulted to a guessed value. Unlike `host_cpu_count`,
    there is no auto-detection tier here at all (UX-21's own doc scopes
    that out deliberately) - real per-task memory measurement has no
    source in this ingestion pipeline, so both fields stay a purely
    config-driven, explicitly-labeled estimate.
    """
    # UX-104: the host's own total RAM, always auto-detected, so a
    # capture carries the denominator its measured peaks need. Distinct
    # from `memory_budget_mb` above, which is what the operator *intends*
    # to use and still governs UX-21's oversubscription check.
    detected_host_memory_mb = host_memory_mb()
    if detected_host_memory_mb is not None:
        run_context["host_memory_mb"] = detected_host_memory_mb
    if memory_budget_mb is not None:
        run_context["memory_budget_mb"] = memory_budget_mb
    if estimated_job_memory_mb is not None:
        run_context["estimated_job_memory_mb"] = estimated_job_memory_mb


# `UX-594`: where a requested-at instant may come from, in the order a
# capture tries them. The label names the *variable* and not just the
# system, because "when was this requested" has more than one
# defensible answer per CI system and a reader has to be able to check
# which one a number came from. An environment variable rather than a
# flag: the capture reaches this through four layers, and this is how a
# CI system publishes everything else it knows.
REQUESTED_AT_ENV = (
    ("BGA_REQUESTED_AT", "env:BGA_REQUESTED_AT"),
    ("CI_PIPELINE_CREATED_AT", "gitlab_ci:CI_PIPELINE_CREATED_AT"),
)

# Why there is no wait to publish - named, because "nobody told us" and
# "the clocks disagree" have different remedies and neither is zero.
NO_REQUEST_INSTANT = "no_request_instant"
NO_START_INSTANT = "no_start_instant"
REQUEST_AFTER_START = "request_after_start"
# `UX-612`: the start is an anchor and not an instant, so there is
# nothing to subtract from. Distinct from `no_start_instant`, which is
# a capture with no start at all: this one has a number and refuses it.
START_NOT_AN_INSTANT = "start_not_an_instant"


def add_start_clock_source(run_context: dict, source) -> None:
    """`UX-612`: how `wall_clock.start_us` was obtained.

    `start_us` was two measurements wearing one name - a real instant
    read from a wrapped log, and the log file's mtime on the raw path,
    where there is no instant to read (which is why the mtime is
    there). Nothing published said which, so `UX-594`'s queue wait
    subtracted a request instant from a file's last-write time and
    published the difference as a wait.

    Written inside `wall_clock` rather than beside it: it describes one
    of that record's two fields, and a consumer that has the start has
    the source in the same object. Omitted where there is no
    `wall_clock` - a source for a field that is not there says nothing.
    """
    clock = run_context.get("wall_clock")
    if isinstance(clock, dict) and source is not None:
        clock["start_us_source"] = source


def parse_instant(text) -> Optional[int]:
    """An ISO-8601 instant as epoch microseconds, or `None`.

    A trailing `Z` is rewritten by hand because `fromisoformat` only
    learned to read it in 3.11 and this package supports 3.9 - the form
    every CI system publishes would otherwise parse on a developer's
    machine and not on the runner's. A naive timestamp is read as UTC,
    the rule `_resolve_start_time_us` already applies.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    candidate = text.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp() * 1_000_000)


def requested_at(env=None):
    """The requested-at instant and its source, or `(None, None)`.

    First variable that is both set and parseable wins. An unreadable
    value is skipped rather than raised on: a three-hour capture must
    not fail because its runner published a timestamp bga cannot read.
    """
    environment = os.environ if env is None else env
    for name, source in REQUESTED_AT_ENV:
        instant = parse_instant(environment.get(name))
        if instant is not None:
            return instant, source
    return None, None


def add_queue_seam(run_context: dict, env=None) -> None:
    """`UX-594`: when the build was *requested*, beside when it started.

    bga's clock starts when the build does, so the waiting a
    contributor actually experiences is outside every number it
    publishes. This records the other end of that interval where the CI
    system offers one, and the gap as its own quantity.

    **An absence publishes as an absence.** `queue_wait_us` is `null`
    with a named reason whenever it is not a measurement, never zero -
    zero is a real answer ("started the instant it was asked for") and
    a capture that never learned the request instant has not measured
    it. A request instant *after* the start is a clock disagreement,
    not a queue of negative length, and is refused as one.

    Always written, like `build_outcome`: an absent `queue_seam` has to
    keep meaning "the producer had never heard of this field".

    `UX-612`: and the started-at has to *be* an instant. A start
    carrying `file_mtime` - or no source at all - is refused with
    `start_not_an_instant`, because subtracting from a file's last-write
    time publishes the build's own duration as a queue.

    Call after `wall_clock` and `add_start_clock_source` are set - the
    started-at and its provenance are both read from there, so the two
    instants subtracted here are the two the document publishes.
    """
    instant, source = requested_at(env)
    clock = run_context.get("wall_clock") or {}
    started = clock.get("start_us")
    started_source = clock.get("start_us_source")
    if not isinstance(started, int):
        started = None
    seam = {
        "requested_at_us": instant,
        "requested_at_source": source,
        "started_at_us": started,
        # `UX-612`: which clock the other end of this interval came
        # from, carried beside it so the wait and its provenance are
        # read together.
        "started_at_source": started_source,
        "queue_wait_us": None,
    }
    if instant is None:
        seam["absent_reason"] = NO_REQUEST_INSTANT
    elif started is None:
        seam["absent_reason"] = NO_START_INSTANT
    elif started_source not in START_INSTANT_SOURCES:
        # `UX-612`: before the ordering check, because two instants only
        # one of which is an instant do not disagree about their order -
        # a mtime after a request is the normal case, not a clock fault.
        seam["absent_reason"] = START_NOT_AN_INSTANT
    elif instant > started:
        seam["absent_reason"] = REQUEST_AFTER_START
    else:
        seam["queue_wait_us"] = started - instant
    run_context["queue_seam"] = seam
