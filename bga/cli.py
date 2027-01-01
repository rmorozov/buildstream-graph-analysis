#!/usr/bin/env python3
# PYTHON_ARGCOMPLETE_OK
"""
BuildStream Build Efficiency Analyzer (bga) - Command Line Interface

This module provides the CLI entry point for analyzing BuildStream build traces.
It implements all commands documented in docs/guides/cli.md.

Usage:
    bga analyze <run_directory> [options]
    bga --version
    bga --help

Examples:
    bga analyze /path/to/run-12345
    bga analyze /path/to/run-12345 --format json --output report.json
    bga analyze /path/to/run-12345 --capacity 16 --replay --heuristic lpt
    bga analyze /path/to/run-12345 --diagnostics --format json | jq '.floors'
"""

import argparse
import difflib
import json
import logging
import os
import re
import shutil
import sys
from pathlib import Path
from typing import NoReturn, Optional

from . import (
    __version__,
    build_rate,
    by_element,
    contracts,
    counted,
    hostinfo,
    needs,
    next_steps,
    producer,
    refusal,
    run_store,
    schemas,
    work_kinds,
)
from . import plane2 as plane2_shape
from . import shift as shift_rule
from . import shown as qty
from .analyzer import (
    MODELLED_AXIS_CLAUSE,
    MODELLED_AXIS_UNRECORDED_CLAUSE,
    UNMODELED_AXIS_CLAUSE,
    UNMODELLED_UNRECORDED_CLAUSE,
    BuildEfficiencyAnalyzer,
)
from .compare import (
    _EFFICIENCY_DROP_PP,
    DEFAULT_BAND_K,
    DEFAULT_BAND_WINDOW,
    DEFAULT_MAX_ADDITION_STRETCH,
    FEW_ALIKE,
    MIN_BASELINE_RUNS,
    RunsNotComparableError,
    as_slow_before_line,
    compare_runs,
    efficiency_below_floor,
    efficiency_regression_exceeds_threshold,
    efficiency_signal_status,
    efficiency_unread,
    gate_passed_by_shift,
    gate_rule_line,
    gate_stop,
    judged_totals,
    regression_gate_failed,
    reuse_hides_line,
    reused_alone_line,
    total_unjudged_line,
    total_withheld,
)
from .exceptions import (
    EXIT_BAND_UNAVAILABLE,
    EXIT_EFFICIENCY_REGRESSION,
    EXIT_GENERAL,
    EXIT_INGESTION,
    EXIT_MISMATCHED_RUNS,
    EXIT_OK,
    EXIT_REGRESSION,
    EXIT_SIGNAL_UNAVAILABLE,
    AnalysisError,
    IngestionError,
)
from .findings import READERS
from .floors.cpu import effective_max_jobs
from .help_format import CompactHelp
from .ingest.loader import load_historical_runs
from .logging_config import SAID, configure_logging
from .plural import plural
from .replay.scheduler import build_contention_calibration
from .report import (
    SWEEP_CAPACITY_MODEL_CAVEAT,
    format_compare_text,
    format_csv,
    format_sweep_text,
    format_text,
)
from .report._shared import low_confidence_sentence
from .report.ci_comment import render_ci_comment
from .report.json import BRIEF, build_document
from .report.rate import cores_held
from .report.text import format_for_reader
from .run_store import (
    StoreError,
    as_typed,
    sibling_plane2,
)
from .run_store import resolve as resolve_run_alias
from .units import kb_to_bytes, mb_to_bytes

logger = logging.getLogger(__name__)


def _make_analyzer(args: argparse.Namespace) -> BuildEfficiencyAnalyzer:
    """Build a BuildEfficiencyAnalyzer from parsed CLI args, shared by
    every subcommand that runs the full analysis pipeline (getattr
    defaults handle subcommands whose argparser doesn't define a given
    flag, e.g. `graph`/`utilisation` have no --cold)."""
    historical_runs = []
    if getattr(args, 'cold', False) and getattr(args, 'history_dir', None):
        historical_runs = load_historical_runs([Path(p) for p in args.history_dir])
        logger.info("Loaded historical %s for cold-floor analysis", plural(len(historical_runs), "run"))

    return BuildEfficiencyAnalyzer(
        capacity=args.capacity,
        run_replay=getattr(args, 'replay', False),
        replay_heuristic=getattr(args, 'heuristic', 'lpt'),
        run_diagnostics=getattr(args, 'diagnostics', False),
        verbose=args.verbose,
        cold=getattr(args, 'cold', False),
        allow_partial_cold=getattr(args, 'allow_partial_cold', False),
        historical_runs=historical_runs,
    )


def _attach_resource_blast(run_dir, analyzer, result) -> None:
    """UX-171: the resource blast table, when the run carries an inventory.

    `sources.json` is written by `bga extract`, which is the one moment
    the project directory and the run are both in hand. A run captured
    before UX-171 - or one extracted from a log without its project -
    simply has none, and the section is absent rather than empty.
    """
    from bga import sources as sources_module
    from bga.graph.edg import compute_rekeyed

    inventory = sources_module.load_inventory(Path(run_dir) / 'sources.json')
    if not inventory:
        return
    graph = getattr(analyzer, 'graph', None)
    if graph is None:
        return
    rekeyed = compute_rekeyed(graph)
    element_kinds = {e.uid: (e.element_kind or 'unknown') for e in graph.elements}
    # UX-53's single per-element duration definition. Summed across a
    # blast set this is *work*, not wall clock - the report says so
    # where it prints it. `UX-341`: in microseconds, as published; this
    # divided by 1e6 to feed a `measured_seconds` nothing else spoke.
    from bga.graph.edg import compute_element_durations

    durations = compute_element_durations(getattr(analyzer, 'normalized_tasks', []) or [])
    rows = sources_module.resource_blast(inventory, rekeyed, element_kinds, durations)
    sources_module.mark_build_only_reach(rows, sources_module.build_only_elements(graph.dependencies))
    result.resource_blast = {
        'rows': rows,
        'element_count': len(graph.elements),
        'headline': sources_module.monorepo_headline(rows, len(graph.elements)),
        'unreadable': inventory.get('unreadable') or {},
        # UX-833: the declared map, and the kinds it left unresolved -
        # named, so a custom plugin is reported rather than folded
        # silently into an unestimated blast.
        'source_kind_map': inventory.get('source_kind_map') or {},
        'unmapped_source_kinds': sources_module.unmapped_kinds(inventory),
    }


def _add_cpu_floor(result, native_report: dict, context) -> None:
    """UX-891: `lb_cpu_us` beside `lb`, and the clause saying which binds.

    `macro_micro` certifies four builder slots 29.1% used with zero
    headroom, while 1.60 of its four cores were busy over the same
    span. The second number was already in the same report and divided
    by nothing.
    """
    from bga.floors.cpu import compute_cpu_floor

    floors = getattr(result, 'floors', None)
    if floors is None:
        return
    cpu_floor = compute_cpu_floor(native_report, context, floors.get('lb'))
    if not cpu_floor:
        return
    floors.update(cpu_floor)
    binds = 'the CPU floor' if cpu_floor['lb_cpu_binds'] else 'LB'
    source = 'a declared CPU budget' if cpu_floor['lb_cpu_cores_source'] == 'cpu_budget' else "the host's"
    floors['capacity_model_note'] = (floors.get('capacity_model_note') or '') + (
        f" This run also has a CPU floor, beside LB and not folded into "
        f"it: {qty.duration(cpu_floor['lb_cpu_us'])}, the CPU this capture "
        f"measured over {cpu_floor['lb_cpu_governing_cores']} governing "
        f"cores ({source}) — {binds} is the "
        f"binding one."
    )


def _reread_oversubscription(analyzer, result) -> None:
    """UX-1245: Plane 2's cores busy is the CPU evidence; slot occupancy alone never was."""
    from bga.utilisation import oversubscription_evidence

    util = getattr(result, 'utilisation', None)
    if not util or not util.get('cpu_accounting_available'):
        return
    config = any(v.get('type') == 'resource_oversubscription' for v in getattr(analyzer, 'violations', None) or [])
    util['potential_oversubscription'], util['oversubscription_evidence'] = oversubscription_evidence(
        util.get('useful_share'),
        (result.plane2_capacity or {}).get('cores_busy'),
        util.get('effective_cpus'),
        peak=util.get('max_observed_concurrency') or 0,
        config_violation=config,
    )
    capacity = result.plane2_capacity or {}
    if capacity.get('cores_busy') is not None and capacity.get('host_cpu_count'):
        util['cores_busy_share'] = capacity['cores_busy'] / capacity['host_cpu_count']


def _note_plane2(result, directory, path, native_report) -> None:
    """What the report lacks, on stderr, and that it was passed where no command would find it."""
    for line in plane2_shape.shortfall(native_report):
        print(f"Plane 2: {line}", file=sys.stderr)
    if directory and sibling_plane2(str(directory)) is None:
        # UX-2855: passed, so neither absent here nor found by the next command.
        result.plane2_absence, result.plane2_passed = None, path


def _graph_uids(analyzer) -> list:
    return [element.uid for element in getattr(getattr(analyzer, 'graph', None), 'elements', None) or []]


def _attach_plane2_capacity(args: argparse.Namespace, analyzer, result) -> None:
    """UX-83: let Plane 1's capacity advice consult Plane 2, when Plane 2
    is in hand for the same run.

    Measured on one dual-plane capture, `analyze` said *"31.9% of
    wall-clock is RESOURCE WAIT - try `--capacity N` with a higher N"*
    while `correlate` on the *same* capture named the real fix: an
    element pinned to `-j1`, worth -32.4% and costing no extra capacity.
    Both texts came from one tool reading one build.

    A missing or malformed Plane 2 report is a warning, not a failure:
    the analysis is complete without it and refusing to print it would
    be a worse outcome than printing today's hint.
    """
    directory = getattr(args, 'directory', None)
    declined = bool(getattr(args, 'no_plane2', False))
    path = getattr(args, 'plane2', None)

    # UX-329: why Plane 2 is absent, when it is - set before anything is
    # attached, because it is a fact about the run and the flags rather
    # than about how far this function got. `None` when the plane and
    # its raw log are both there.
    if directory:
        result.plane2_absence = plane2_shape.absence(str(directory), declined)

    if not path:
        # UX-329: find the sibling, exactly as `bga correlate` and `bga
        # view` already did. Before this, `analyze` was the one reader
        # of the three that required `--plane2` and hinted at nothing,
        # so the same snapshot published `plane2_coverage: null` here
        # and the full coverage in the page - against `bga view
        # --help`'s promise that the two can never disagree.
        if declined or not directory:
            return
        path, refusal = plane2_shape.attachable(str(directory))
        if refusal:
            print(refusal, file=sys.stderr)
        if not path:
            return
        print(f"Plane 2: {as_typed(path)}", file=sys.stderr)
    from bga.correlate import compute_memory_envelope, summarize_plane2_capacity

    try:
        native_report = plane2_shape.read_report(path)
    except (OSError, ValueError) as exc:
        print(
            f"Warning: --plane2 {as_typed(str(path))} could not be read ({exc}); continuing without it", file=sys.stderr
        )
        return
    other = plane2_shape.other_build(native_report, _graph_uids(analyzer))
    if other:
        result.plane2_absence = f"{other} It is not used here."
        print(f"Warning: {as_typed(str(path))} is not used. {other}", file=sys.stderr)
        return
    _note_plane2(result, directory, path, native_report)
    context = getattr(analyzer, 'run_context', None)
    host_cpu_count = getattr(context, 'host_cpu_count', None) or getattr(context, 'cpu_budget', None)
    # `UX-894`: score each element against the width BuildStream
    # resolved for it, from the `graph.json` sitting in the same
    # snapshot, rather than against the `-jN` its recipe wrote. Applied
    # at read time as well as at capture time, so a report written
    # before this item stops publishing a ratio over the wrong
    # denominator the moment a graph is in hand.
    run_dir = getattr(analyzer, 'run_dir', None) or directory
    if run_dir:
        plane2_shape.apply_resolved_widths(
            native_report, plane2_shape.resolved_widths(os.path.join(str(run_dir), 'graph.json'))
        )
    result.plane2_capacity = summarize_plane2_capacity(
        native_report, host_cpu_count, getattr(context, 'host_physical_cores', None)
    )
    _reread_oversubscription(analyzer, result)
    # UX-202: how much of the build Plane 2 actually saw, published
    # rather than left in the native report. The evidence header states
    # what a capture can support before any number is believed, and
    # "813 processes, opens coverage 1.00" is the Plane 2 half of that
    # answer; without it the page would have to read a second document
    # or, worse, imply full coverage by saying nothing.
    result.plane2_coverage = plane2_shape.seen(native_report) or None
    # UX-297: and which shape of report that coverage came out of. Both
    # shapes publish the same numbers - the equality is the migration's
    # guard - so this does not qualify the answer; it says why the file
    # is the size it is, which is the question a user of a 1.5 GB
    # capture actually has.
    if result.plane2_coverage:
        result.plane2_coverage = dict(
            result.plane2_coverage,
            source=plane2_shape.provenance(native_report),
            # `UX-389`: and the rest of the capture's own identity.
            # Whether the ptrace spine ran, how many processes were
            # traced, how long the hook was watching, which elements
            # could be hiding a static binary - six blocks that change
            # how every number under them is read, and that reached a
            # terminal and nothing else. They belong here rather than
            # in six sections of their own: this is the block a reader
            # already opens to ask how much of the build Plane 2 saw.
            **plane2_shape.coverage_additions(native_report),
        )
    # UX-215: the report keeps the Plane 2 report itself, so the JSON
    # renderer can publish the per-element join from the same function
    # `bga correlate` calls. Held rather than joined here because the
    # join reads the finished analysis document, which does not exist
    # yet at this point in the pipeline.
    result.plane2_report = native_report
    # UX-891: the one floor in this report divided by the machine's
    # cores rather than by the scheduler's builder slots. Published
    # beside `lb`, never folded into it - Part 16's terms certify
    # against recorded capacities and still do. Here rather than in
    # `_compute_floors` because the CPU it divides is Plane 2's, which
    # is joined at this point in the pipeline and not before.
    _add_cpu_floor(result, native_report, context)
    # UX-104: the memory half of the same question. `--builders` is the
    # knob both halves are about, and advice that clears the CPU check
    # and blows the memory one is advice to build into swap - the worst
    # build slowdown there is, and one no CPU-side signal predicts.
    result.memory_envelope = compute_memory_envelope(
        native_report,
        getattr(context, 'max_jobs', None),
        mb_to_bytes(getattr(context, 'memory_budget_mb', None) or getattr(context, 'host_memory_mb', None)),
    )
    result.slot_memory = _slot_memory(analyzer, native_report, context)
    # UX-116: and the sentence that intersects them. Every constraint on
    # the joint (builders x max-jobs) choice is now a measured number in
    # this one capture; what was missing was the intersection. Run only
    # here, because the knee costs a capacity sweep and the whole block
    # is gated on Plane 2 being in hand anyway.
    result.capacity_recommendation = _capacity_recommendation(analyzer, result, context, native_report)
    _finish_capacity_recommendation(analyzer, result, native_report)
    _price_the_pinned(analyzer, result)


def _attach_restructuring(result) -> None:
    """UX-3220: `correlate`'s never-read restructuring, replayed here so the text report's `Next:` can lead with it."""
    report = getattr(result, 'plane2_report', None)
    if not report or (report.get('element_attribution') or {}).get('reliable') is False:
        return
    from bga.correlate import find_restructuring_findings

    signals = result.signals or {}
    analysis = {'critical_path_detail': signals.get('critical_path_detail'), 'elements': signals}
    try:
        result.restructuring = find_restructuring_findings(
            analysis,
            report,
            tasks=getattr(result, 'normalized_tasks', None),
            run_context=getattr(result, 'run_context', None),
            dependencies=getattr(result, 'dependencies', None),
        )
    except Exception:  # pragma: no cover - a join that cannot be computed costs no report (`UX-83`)
        result.restructuring = None


def _price_the_pinned(analyzer, result) -> None:
    """UX-2920: what the elements pinned to one job can be worth at most, so their step is ranked by its own figure."""
    pinned = (result.capacity_recommendation or {}).get('pinned_elements')
    if pinned and getattr(result, 'slot_savings', None) is not None:
        from bga import slot_saving

        dependencies = analyzer.graph.dependencies if analyzer.graph else ()
        result.slot_savings = {
            **result.slot_savings,
            'pinned': slot_saving.replayed(slot_saving.gated(analyzer.replay_scheduler, dependencies), pinned),
        }


def _finish_capacity_recommendation(analyzer, result, native_report: dict) -> None:
    """UX-116/UX-677: what only runs once the block above exists.

    `result` is a real `AnalysisResult` from `analyze`'s pipeline, or
    `_produce_sweep_output`'s ad-hoc holder - which carries
    `capacity_recommendation` (this function's own gate, set directly
    a line above the call) but never `floors`, a section that pipeline
    never runs. `getattr` rather than `result.floors`: the holder has
    no note to retire and reading it crashed both `bga sweep` formats.
    """
    if not result.capacity_recommendation:
        return
    # UX-677: per-element `max-jobs` on the same document: host CPU series joined to each BUILD span.
    advice = _max_jobs_advice(analyzer, native_report)
    if advice:
        # UX-739: priced by replay, where the normalized tasks (for
        # `ReplayScheduler`) and `run_context` (for its default
        # capacities) are already in hand.
        from bga.correlate import price_max_jobs_advice

        advice = price_max_jobs_advice(
            advice,
            getattr(analyzer, 'normalized_tasks', None) or [],
            getattr(analyzer, 'run_context', None),
            (native_report or {}).get('binary_cost'),
        )
        result.capacity_recommendation['max_jobs_advice'] = advice
    # UX-116 item 3: the "unmodeled axis" clause is retired only where the block ran.
    floors = getattr(result, 'floors', None)
    note = (floors or {}).get('capacity_model_note') or ''
    if floors is not None and UNMODELED_AXIS_CLAUSE in note:
        # UX-1390: the per-element model is claimed only where some advice row yielded an estimate, not a refusal.
        if 'native_max_jobs' not in (getattr(analyzer, 'capacity_check_skipped_inputs', None) or []):
            clause = MODELLED_AXIS_CLAUSE
        else:
            estimated = any(row.get('recommended_max_jobs') is not None for row in (advice or {}).get('elements') or [])
            clause = MODELLED_AXIS_UNRECORDED_CLAUSE if estimated else UNMODELLED_UNRECORDED_CLAUSE
        floors['capacity_model_note'] = note.replace(UNMODELED_AXIS_CLAUSE, clause, 1)


def _peak_rss_and_host_memory(
    host_samples: Optional[dict],
    native_report: Optional[dict],
) -> tuple[Optional[dict], Optional[int]]:
    """UX-677/UX-678's shared inputs: measured peak RSS per element and
    the host's measured RAM (`host-samples`, not an operator-declared
    budget). `(None, None)` when either half is missing.
    """
    per_element = ((native_report or {}).get('peak_memory') or {}).get('per_element') or {}
    peak_rss_bytes = {
        uid: converted
        for uid, entry in per_element.items()
        if (converted := kb_to_bytes(entry.get('peak_rss_kb'))) is not None
    }
    header = (host_samples or {}).get('header', {})
    mem_total_kb = header.get('mem_total_kb')
    if not peak_rss_bytes or not mem_total_kb:
        return None, None
    # UX-1282: a container's cgroup cap, when tighter, is the memory the build had.
    mem_limit_kb = header.get('mem_limit_kb')
    return peak_rss_bytes, kb_to_bytes(min(mem_total_kb, mem_limit_kb) if mem_limit_kb else mem_total_kb)


def _slot_memory(analyzer, native_report: dict, context) -> Optional[dict]:
    """UX-3041: how many of this build's jobs fit in what was free as it began, under a cgroup limit if it had one."""
    from bga import slot_memory

    samples = analyzer.read_host_samples() or {}
    header = samples.get('header') or {}
    # a reading of 0 is a full host, not a missing one
    read = [header.get('mem_headroom_kb'), *(s.get('mem_available_kb') for s in samples.get('samples') or [])]
    free = next((kb for kb in (*read, header.get('mem_total_kb')) if kb is not None), None)
    had = kb_to_bytes(min((kb for kb in (free, header.get('mem_limit_kb')) if kb is not None), default=None))
    had = mb_to_bytes(getattr(context, 'host_memory_mb', None)) if had is None else had
    budget = mb_to_bytes(getattr(context, 'memory_budget_mb', None)) or None
    memory = min((n for n in (had, budget) if n is not None), default=None)
    slots = (native_report.get('jobserver'), header.get('usable_cpus') or getattr(context, 'host_cpu_count', None))
    peaks = native_report.get('peak_memory') or {}
    slots = max((n for n in slots if isinstance(n, int)), default=None)
    advice = slot_memory.advise(peaks.get('job_sizes') or [], memory, slots)
    return advice and advice | {"unsized_binaries": peaks.get('unsized_binaries') or []}


def _max_jobs_advice(analyzer, native_report: dict) -> dict:
    """UX-677/UX-808: the inputs `compute_max_jobs_advice` needs, gathered.

    Host samples are read directly (`UX-675` is on every capture, not
    gated on Plane 2) - only the per-element peak RSS and the host
    memory total, both genuinely Plane 2/host-sample facts, come from
    this call's own arguments.

    BUILD tasks only (`UX-808`) - the same filter `_project_with_reduced_
    durations` applies - so a cold build's FETCH task does not add a
    second, thinly-evidenced row per element and does not count as
    "building" for `_building`'s overlap check.
    """
    from bga.correlate import compute_max_jobs_advice, jobserver_decisions_lost, jobserver_pinned
    from bga.ingest.models import TaskKind

    host_samples = analyzer.read_host_samples()
    graph = getattr(analyzer, 'graph', None)
    if not host_samples or not graph:
        return {}
    tasks = [
        {"element": task.task_key.element_uid, "start_us": task.start_us, "finish_us": task.finish_us}
        for task in getattr(analyzer, 'normalized_tasks', []) or []
        if task.task_key.task_kind == TaskKind.BUILD
    ]
    max_jobs = {element.uid: element.max_jobs for element in graph.elements}
    peak_rss_bytes, host_memory_bytes = _peak_rss_and_host_memory(host_samples, native_report)
    # UX-847: the shim's own pin reading (UX-842), not a re-derivation -
    # a pinned element's advice row refuses rather than guesses a number.
    advice = compute_max_jobs_advice(
        host_samples,
        tasks,
        max_jobs,
        memory=(peak_rss_bytes, host_memory_bytes),
        pinned_elements=jobserver_pinned(native_report),
    )
    if jobserver_decisions_lost(native_report):  # UX-1827: any of them may be pinned
        for row in advice.get("elements") or []:
            row["refusal"] = row.get("refusal") or "the capture lost the record of which elements the project pins"
            row["recommended_max_jobs"] = None
            if "max_jobs_change" in row:
                row["max_jobs_change"] = None
    return advice


def _capacity_recommendation(analyzer, result, context, native_report: Optional[dict] = None) -> dict:
    """UX-116: the knee, the CPU draw, the memory ceiling and the host,
    intersected.

    The sweep is bounded rather than run to its default of one
    configuration per task: this question is about what is settable on
    this host, and a 1200-element project would otherwise pay 1200
    replays to answer it. `knee_range_top` is passed through so the
    recommendation can say "at least" when the knee lands at the ceiling
    of what was swept instead of asserting a number it did not reach.
    """
    from bga import sweep_curve
    from bga.correlate import compute_capacity_recommendation

    plane2 = getattr(result, 'plane2_capacity', None) or {}
    builders = getattr(context, 'max_jobs', None)
    host_cores = plane2.get('host_cpu_count')
    if not plane2.get('cores_busy') or not host_cores or not builders:
        return {}

    top = sweep_curve.sweep_top(builders, host_cores, sweep_curve.graph_width(getattr(result, 'signals', None)))
    # UX-678: the same measured peak RSS and host RAM `_max_jobs_advice`
    # reads, so the sweep can check its own replayed concurrency against
    # memory rather than leave that to `_memory_allows`'s top-N sum.
    peak_rss_bytes, host_memory_bytes = _peak_rss_and_host_memory(analyzer.read_host_samples(), native_report)
    # UX-1405: the same points as the `Builders:` line, so the page's curve and the terminal say one time.
    calibration, _ = _starved_calibration(
        analyzer.replay_scheduler, native_report, builders, _cores_and_load(analyzer, native_report)
    )
    try:
        sweep = analyzer.replay_scheduler.capacity_sweep(
            resource='PROCESS',
            min_capacity=1,
            max_capacity=top,
            step=1,
            contention_calibration=calibration,
            peak_rss_bytes=peak_rss_bytes,
            host_memory_bytes=host_memory_bytes,
        )
    except (AttributeError, ValueError) as exc:
        logger.info("No capacity sweep available (%s)", exc)
        return {}

    recommendation = compute_capacity_recommendation(
        plane2,
        getattr(result, 'memory_envelope', None) or {},
        knee=(sweep.knee_points or {}).get('PROCESS'),
        knee_range_top=top,
        builders=builders,
        native_max_jobs=getattr(context, 'native_max_jobs', None),
        built_elements=((getattr(result, 'signals', None) or {}).get('cache') or {}).get('built_elements'),
    )
    if not recommendation:
        return recommendation
    # UX-1274: the curve the knee was read off, replayed wall per builder count from 1.
    recommendation['sweep'] = sweep_curve.curve(sweep.sweeps)
    if calibration:
        recommendation['caveat'] = (
            _STARVED_SWEEP_NOTE.format(builders=builders) + " One capture in, one recommendation out."
        )
    # UX-678: additive - the sweep's own memory-feasible ceiling (summed
    # over its replay's real concurrent set at each step, not the
    # envelope's top-N peaks) and which of the two capacities is
    # tighter. Absent unless the sweep had both peak RSS and host RAM.
    sweep_memory_cap = (sweep.memory_knee_points or {}).get('PROCESS')
    if sweep_memory_cap is not None:
        recommendation['sweep_memory_builders'] = sweep_memory_cap
        recommendation['sweep_binding'] = (sweep.binding_constraints or {}).get('PROCESS')
    return recommendation


#: UX-1005 track A: `UX-1004`'s recorded knee has no per-capture field
#: (adding one is a `analyze/v9` schema decision, not this track's to
#: take) and a new CLI flag reddens `test_help_output_is_unchanged`'s
#: tight 45-line cap on `bga analyze --help` - so it travels as an
#: environment variable instead, the way an operator pastes in a reading
#: measured once per host, not once per run.
_CALIBRATED_CORES_ENV = 'BGA_CALIBRATED_CORES'


def _builder_pool_recommendation(analyzer, result) -> dict:
    """UX-1005 track A: builders from the replay's ready-set width, the
    pool from UX-1004's recorded knee (`$BGA_CALIBRATED_CORES`), `{}`
    with no scheduler or no host core count to size the pool against.

    Not stored on `AnalysisResult` and not published in `--format json`:
    a declared field there is `analyze/v9`'s own schema surface (Part
    32.4's census, unit and population guards all fire on one), which
    this bounded track does not own.
    """
    from bga.correlate import (
        _plane2_view,
        builders_starve_chain,
        compute_builder_pool_recommendation,
        compute_ready_set_width,
        host_regime,
        jobserver_label,
        size_by_regime,
        with_own_sweep,
    )

    scheduler = getattr(analyzer, 'replay_scheduler', None)
    context = getattr(analyzer, 'run_context', None)
    host_cpu_count = _host_cores(analyzer)
    if scheduler is None or not host_cpu_count:
        return {}
    ready_set_width = compute_ready_set_width(scheduler)
    if not ready_set_width:
        return {}
    # UX-1005: the critical path's own widest `max-jobs` - `element.
    # max_jobs`, the real per-element override (UX-22), falling back to
    # the run's single global `native_max_jobs` for an element that
    # doesn't set one.
    graph = getattr(analyzer, 'graph', None)
    max_jobs_by_uid = {e.uid: e.max_jobs for e in graph.elements} if graph else {}
    native_max_jobs = getattr(context, 'native_max_jobs', None)
    critical_path = schemas.critical_path_uids(getattr(result, 'signals', None) or {})
    chain_widths = [
        effective_max_jobs(
            native_max_jobs if max_jobs_by_uid.get(uid) is None else max_jobs_by_uid[uid], host_cpu_count
        )
        for uid in critical_path
    ]
    critical_path_max_jobs = max((width or 1 for width in chain_widths), default=None)
    calibrated_cores = os.environ.get(_CALIBRATED_CORES_ENV)
    recommendation = compute_builder_pool_recommendation(
        ready_set_width,
        host_cpu_count,
        critical_path_max_jobs,
        calibrated_cores=int(calibrated_cores) if calibrated_cores else None,
        memory=_peak_rss_and_host_memory(analyzer.read_host_samples(), getattr(result, 'plane2_report', None)),
    )
    # UX-1364: the pool reading names logical and physical cores, or says physical is unknown.
    denominators = hostinfo.core_denominators(host_cpu_count, getattr(context, 'host_physical_cores', None), True)
    if recommendation.get('pool_reading', '').startswith(f"host_cpu_count ({host_cpu_count})"):
        recommendation['pool_reading'] = recommendation['pool_reading'].replace(
            f"({host_cpu_count})", f"({denominators})", 1
        )
    builders = getattr(context, 'max_jobs', None) or 1
    native_report = getattr(result, 'plane2_report', None)
    calibration, contention = _starved_calibration(
        scheduler, native_report, builders, _cores_and_load(analyzer, native_report)
    )
    recommendation = with_own_sweep(
        recommendation, _own_sweep(scheduler, result, builders, host_cpu_count, calibration)
    )
    # UX-1368: a chain whose width was never read has no regime, rather than a -j1 one.
    known = critical_path_max_jobs if chain_widths and all(chain_widths) else None
    mode = jobserver_label(getattr(context, 'jobserver', None))
    sized = size_by_regime(
        recommendation,
        host_regime(host_cpu_count, known),
        (builders, native_max_jobs, mode),
        getattr(result, 'capacity_recommendation', None),
    )
    # UX-2015: the run's own builders against its CPUs, when a pool starved a chain element.
    view = _plane2_view(getattr(result, 'plane2_report', None) or {})
    starved = next(
        (
            line
            for uid in critical_path
            if (row := view.get(uid))
            and (line := builders_starve_chain(context, uid, row.get('cores_busy'), row.get('resolved_jobs')))
        ),
        None,
    )
    return dict(sized, sweep_contention=contention, starved_by_builders=starved) if sized else sized


def _host_cores(analyzer) -> Optional[int]:
    context = getattr(analyzer, 'run_context', None)
    return getattr(context, 'host_cpu_count', None) or getattr(context, 'cpu_budget', None)


def _cores_and_load(analyzer, native_report: Optional[dict]) -> tuple[Optional[int], Optional[float]]:
    """UX-1405: the host's cores, and those that load outside the build kept busy, `None` where not sampled."""
    from bga.replay.core_wait import outside_cores

    return _host_cores(analyzer), outside_cores(analyzer.read_host_samples(), native_report)


def _attempt_key(task) -> tuple:
    key = task.task_key
    return (key.element_uid, key.task_kind.value, key.phase, key.attempt)


def _points(task, builders: int, lost: int) -> list[tuple[int, int]]:
    return [(builders, task.dur_us), (1, task.dur_us - lost)]


def _waits_off(builds: list, native_report: Optional[dict], builders: int, host: tuple, known) -> dict:
    """UX-1405: `{task key: us}` waited for a core, for the elements whose starved time is not in `known`."""
    from bga.replay.core_wait import waited_us

    if builders <= 1:
        return {}
    waits = waited_us(builds, native_report, *host)
    return {key: lost for key, lost in waits.items() if key.element_uid not in known}


def _waited_share(waits: dict, elements: int, task_us: int) -> dict:
    if not waits:
        return {}
    who = {key.element_uid for key in waits}
    return {'waited': {'lost_us': sum(waits.values()), 'elements': len(who), 'of': elements, 'task_us': task_us}}


def _starved_calibration(
    scheduler, native_report: Optional[dict], builders: int, host: tuple = (None, None)
) -> tuple[Optional[dict], dict]:
    """UX-1405: per build task with Plane 2's `starved_sibling_lost_s`, else its wait for a core, UX-14 points
    (builders, dur) and (1, dur - lost), beside the contended share the line names, or why it is unmeasured."""
    from bga.ingest.models import TaskKind
    from bga.units import s_to_us

    rows = [row for row in (native_report or {}).get('per_element_parallelism') or [] if row.get('element')]
    known_rows = {
        row['element']: row for row in rows if row.get('starved_lost_s') is not None and not row.get('starved_unknown')
    }
    # Review (Codex, #354): only the part beside a sibling build is a builder count's to remove.
    lost_by_uid = {
        uid: s_to_us(row['starved_sibling_lost_s']) or 0
        for uid, row in known_rows.items()
        if row.get('starved_sibling_lost_s') is not None
    }
    # Review (Codex, #354, third): time a sibling only may have been building through is no builder count's to remove.
    unknown_by_uid = {uid: s_to_us(row.get('starved_unattributed_lost_s')) or 0 for uid, row in known_rows.items()}
    tasks = list(getattr(scheduler, 'tasks', None) or ())
    task_us = sum(task.dur_us for task in tasks)
    attempts: dict[str, list] = {}
    for task in tasks:
        if task.task_key.task_kind == TaskKind.BUILD:
            attempts.setdefault(task.task_key.element_uid, []).append(task)
    measured = [uid for uid in attempts if uid in known_rows]
    builds = [task for theirs in attempts.values() for task in theirs]
    waits = _waits_off(builds, native_report, builders, host, known_rows)
    calibration = {
        _attempt_key(task): _points(task, builders, waits[task.task_key]) for task in builds if task.task_key in waits
    }
    waited = _waited_share(waits, len(attempts), task_us)
    if not measured:
        if native_report is None:
            reason = "no Plane 2 report"
        elif not any('starved_wall_s' in row for row in rows):
            reason = "the Plane 2 report carries no starved time"
        else:
            reason = "no element's starved time is known"
        return calibration or None, {'known': False, 'reason': reason, 'builders': builders, **waited}
    lost_us = 0
    attributed = [uid for uid in measured if uid in lost_by_uid]
    starved_us = {uid: s_to_us(known_rows[uid]['starved_lost_s']) or 0 for uid in measured}
    for uid in attributed:
        # A retried element's starved time splits over its BUILD attempts by duration, counted once.
        spent = sum(task.dur_us for task in attempts[uid])
        for task in attempts[uid]:
            lost = min(round(lost_by_uid[uid] * task.dur_us / spent), task.dur_us) if spent else 0
            if lost <= 0:
                continue
            lost_us += lost
            calibration[_attempt_key(task)] = _points(task, builders, lost)
    contention = {
        'known': True,
        'lost_us': lost_us,
        'starved_us': sum(starved_us.values()),
        'outside_us': sum(max(0, starved_us[uid] - lost_by_uid[uid] - unknown_by_uid[uid]) for uid in attributed),
        'unattributed_us': sum(starved_us[uid] for uid in measured if uid not in lost_by_uid)
        + sum(min(unknown_by_uid[uid], starved_us[uid]) for uid in attributed),
        'task_us': task_us,
        'builders': builders,
        'attributed': len(attributed),
        'measured': len(measured),
        'elements': len(attempts),
        **waited,
    }
    return (calibration if builders > 1 and calibration else None), contention


def _own_sweep(
    scheduler, result, builders: int, host_cpu_count: int, calibration: Optional[dict] = None
) -> Optional[tuple]:
    """UX-1363: `(walls from 1 builder up, knee)` from this run's own replay, `None` when it cannot sweep."""
    from bga import sweep_curve

    top = sweep_curve.sweep_top(builders, host_cpu_count, sweep_curve.graph_width(getattr(result, 'signals', None)))
    try:
        sweep = scheduler.capacity_sweep(
            resource='PROCESS', min_capacity=1, max_capacity=top, step=1, contention_calibration=calibration
        )
    except (AttributeError, ValueError) as exc:
        logger.info("No capacity sweep for the builders line (%s)", exc)
        return None
    walls = sweep_curve.curve(sweep.sweeps)
    knee = (sweep.knee_points or {}).get('PROCESS')
    # UX-1405: a contention-aware sweep with no 5% step still has walls the line must show.
    return (walls, knee) if walls and (knee or calibration) else None


#: UX-680: compiler/linker binaries a compiler-level RE service
#: (recc/reclient/goma) would move out of the sandbox - Plane 2's own
#: `by_binary`/`binary_cost` vocabulary, not a new taxonomy.
_COMPILER_LINKER_BINARIES = frozenset({'cc1plus', 'cc1', 'ld', 'lld', 'gold'})


def _unbounded_builders_projection(analyzer) -> dict:
    """UX-680: what REAPI buys - it moves whole sandboxes to workers, so
    it removes the builder cap; the agent still pays its own staging and
    wait per element, and workers are assumed never to queue.

    Two points of the same `capacity_sweep` `bga sweep` already runs to
    by default (`--max-capacity` defaults to the task count - Part 19's
    own "unlimited", the point past which no more work can start): the
    configured PROCESS capacity, and the task count. Not the full range
    - `_capacity_recommendation` above bounds sweep cost the same way,
    for the same reason: a full one-replay-per-task sweep is not needed
    to answer a two-point question.
    """
    from bga.floors.capacity import compute_default_capacities

    scheduler = getattr(analyzer, 'replay_scheduler', None)
    if scheduler is None or not scheduler.tasks:
        return {}
    current = compute_default_capacities(scheduler.run_context).get('PROCESS') or 1
    unbounded = len(scheduler.tasks)
    if unbounded <= current:
        return {}
    try:
        sweep = scheduler.capacity_sweep(
            resource='PROCESS',
            min_capacity=current,
            max_capacity=unbounded,
            step=unbounded - current,
        )
    except (AttributeError, ValueError) as exc:
        logger.info("No capacity sweep available (%s)", exc)
        return {}
    if not sweep.sweeps:
        return {}
    return {
        # UX-680/UX-351: microseconds, like every other duration this
        # report publishes - `bga:quantity: duration_us` is the payload's
        # one unit for one, and a `_s` key beside `_us` neighbours is the
        # label UX-351 renamed `plane2.wall_span_s` to avoid.
        'wall_us_before': sweep.sweeps[0]['makespan_us'],
        'wall_us_after': sweep.sweeps[-1]['makespan_us'],
        'builders_before': current,
        'builders_after': unbounded,
        'assumption': ("staging and wait per element unchanged, workers never queue"),
    }


def _compiler_offload_projection(result, graph) -> dict:
    """UX-680: what a compiler-level RE service buys - the longest path with the compiler and linker CPU seconds that
    Plane 2 measured off every element. Absent, not zero, without a `binary_cost` for this run (`UX-9`: the tool sees
    nothing of a *remote* build).

    Clamped per element: concurrent compiles draw more CPU-seconds than their element's wall, and must not borrow
    another's. The path is found again, not summed over the old one: past a shorter path another holds the build
    (`UX-4468`: 71.8 min went to 0 ms where the old path's three elements were all compiler).
    """
    from bga.graph.edg import compute_critical_path

    plane2_report = getattr(result, 'plane2_report', None) or {}
    binary_cost = plane2_report.get('binary_cost') or {}
    signals = result.signals or {}
    path = signals.get('critical_path_detail') or []
    path_us = sum(d.get('duration_us') or 0 for d in path)
    if not binary_cost or not path_us or graph is None:
        return {}
    compiler_us = {uid: _compiler_cpu_us(cost) for uid, cost in binary_cost.items()}
    if not any(compiler_us.get(entry.get('element_uid')) for entry in path):
        return {}
    # of the path, each element's fetch or missed pull too, as `wall_us_before` counts them
    durations = {
        **(signals.get('element_durations') or {}),
        **{d['element_uid']: d.get('duration_us') or 0 for d in path},
    }
    left = {uid: max(0, us - compiler_us.get(uid, 0)) for uid, us in durations.items()}
    return {
        'wall_us_before': path_us,
        'wall_us_after': min(path_us, int(compute_critical_path(graph, left)[0])),
        'assumption': ("zero agent wall per remote compile, clamped to each element's own wall — an upper bound"),
    }


def _compiler_cpu_us(cost) -> int:
    """0 of a cost that cannot be read: a damaged report costs this figure and not the analysis."""
    rows = (cost.get('by_cpu') if isinstance(cost, dict) else None) or []
    return sum(row.get('cpu_us') or 0 for row in rows if row.get('binary') in _COMPILER_LINKER_BINARIES)


def _attach_remote_execution_whatif(analyzer, result) -> None:
    """UX-680: two remote-execution mechanisms, priced from what this
    run already measured, held on the result the way `plane2_report`
    is (`UX-215`) so `bga/findings.py` can read it without `analyzer` in
    hand. Never summed - `_remote_execution_findings` is where they meet
    and say why not.
    """
    whatif: dict = {}
    unbounded = _unbounded_builders_projection(analyzer)
    if unbounded:
        whatif['unbounded_builders'] = unbounded
    offload = _compiler_offload_projection(result, getattr(analyzer, 'graph', None))
    if offload:
        whatif['compiler_offload'] = offload
    result.remote_execution_whatif = whatif


def _resolve_admission_wait(args: argparse.Namespace) -> dict:
    """UX-1005 track C: `{element: wait_us}` off the same Plane 2 report
    `_attach_plane2_capacity` reads, resolved here because it has to
    reach `normalize()` before that call runs. A second read of the
    report rather than a shared one - hoisting the whole Plane 2 attach
    ahead of `analyze()` is outside this track's own surface (`pool.py`,
    Decomposition) - `{}` for a run with no report, no `--plane2`, or a
    malformed one, matching `_attach_plane2_capacity`'s own tolerance.
    """
    if getattr(args, 'no_plane2', False):
        return {}
    path = getattr(args, 'plane2', None)
    if not path:
        directory = getattr(args, 'directory', None)
        if not directory:
            return {}
        path, _refusal = plane2_shape.attachable(str(directory))
    if not path:
        return {}
    try:
        native_report = plane2_shape.read_report(path)
    except (OSError, ValueError):
        return {}
    from .plane2 import jobserver_reductions

    return jobserver_reductions(native_report)["jobserver_admission_wait_by_element"]


def analyzed(args: argparse.Namespace, section: Optional[str] = None):
    """The analysis pipeline, once, without rendering it.

    Split out for `UX-296`: `bga snapshot` publishes the JSON payload
    beside the run so that `bga view` never re-derives it, and it must
    not pay for a second analysis to do that - on the field capture
    that is a second 30-second, 4.3 GB pass over the same Plane 2
    document. One analysis, two renderings.
    """
    return analyzed_with_analyzer(args, section)[1]


def analyzed_with_analyzer(args: argparse.Namespace, section: Optional[str] = None):
    """`(analyzer, result)` - `analyzed`, with the graph `compare` also reads."""
    from . import fingerprint

    # UX-1073: taken before the analysis reads its inputs; a section
    # report is not a document `compare` can reuse.
    stamp = fingerprint.of(args) if section is None else None
    run_dir = Path(args.directory)
    analyzer = _make_analyzer(args)
    # UX-47: tell the pipeline which section is going to be rendered so
    # it can skip stages this section does not consume. `analyze` passes
    # None and is unaffected.
    admission_wait = _resolve_admission_wait(args)
    if admission_wait:
        # UX-1005 track C: normalize before `analyze()` so the wait
        # leaves the BUILD span; `analyze()`'s own guards then skip
        # re-loading and re-normalizing what is already in hand.
        analyzer.load(run_dir)
        analyzer.normalize(admission_wait_by_element=admission_wait)
        result = analyzer.analyze(section=section)
    else:
        result = analyzer.analyze(run_dir, section=section)
    _attach_plane2_capacity(args, analyzer, result)
    if section is None:  # the replays are the whole report's alone
        _attach_restructuring(result)
    from bga.correlate import compute_agent_sizing

    # UX-1254: after the recommendation and envelope it reads, never recomputing either.
    result.agent_sizing = compute_agent_sizing(
        result, getattr(getattr(analyzer, 'run_context', None), 'max_jobs', None)
    )
    _attach_resource_blast(run_dir, analyzer, result)
    # UX-680: after Plane 2 is attached, so the compiler-offload half
    # can read `result.plane2_report` when there is one.
    _attach_remote_execution_whatif(analyzer, result)
    # UX-1005 track A: after `signals` (critical path) exists, since the
    # safe builder cap reads the critical path's own widest max-jobs.
    result.builder_pool_recommendation = _builder_pool_recommendation(analyzer, result)
    result.fingerprint = stamp
    result.build_rate = build_rate.of_run(args.directory)
    return analyzer, result


def _refuse_with_reader(args: argparse.Namespace) -> None:
    """`--reader` prints findings alone, so an option that shapes another part of the report would change nothing."""
    if not getattr(args, 'reader', None):
        return
    if args.format != 'text':
        raise ValueError(
            f"--reader restricts the text report. --format {args.format} holds every finding: in JSON each one names "
            f"its `reader`, and `readers` lists them."
        )
    for name in ('explain', 'diagnostics', 'full_path', 'full_sources'):
        if getattr(args, name, False):
            raise ValueError(f"--{name.replace('_', '-')} adds to a part that --reader leaves out; use one of the two.")


def _produce_analysis_output(args: argparse.Namespace, section: Optional[str]) -> str:
    """Run the full analysis pipeline and format one report section (or
    the full report when section is None). This is the single pipeline
    every hybrid subcommand alias (analyze/graph/floors/replay/
    diagnostics/utilisation, P1-14) shares - each just restricts which
    section of the same AnalysisResult gets shown, rather than
    re-deriving shared pipeline stages (ingestion, normalization, graph
    construction) once per subcommand.
    """
    if getattr(args, 'allow_partial_cold', False) and not getattr(args, 'cold', False):
        logger.warning("--allow-partial-cold has no effect without --cold; ignoring")

    _refuse_with_reader(args)
    result = analyzed(args, section)
    by_kind = getattr(args, 'by_kind', False)

    if args.format == 'json':
        # UX-187: the caps are a *text-rendering* concern. The machine
        # format never truncates - a consumer that asked for JSON asked
        # for all of it, and there is a guard.
        document = build_document(result, section=section, by_kind=by_kind)
        if section == 'floors':
            next_steps.publish(document, _floors_steps(args, result))
        return json.dumps(document, indent=2, default=str)
    if args.format == 'json-brief':
        return json.dumps(build_document(result, section=BRIEF), indent=2, default=str)
    if args.format == 'csv':
        return format_csv(result)
    reader = getattr(args, 'reader', None)
    if reader:
        text = format_for_reader(result, reader)
        # The builders and pool lines are an answer to who owns the machines.
        return _with_builder_pool_text(text, result) if reader == 'capacity-operator' else text
    text = format_text(
        result,
        section=section,
        by_kind=by_kind,
        full_sections=_full_sections(args),
        explain=getattr(args, 'explain', False),
    )
    text = _with_builder_pool_text(text, result)
    if section != 'floors':
        return text
    return next_steps.appended(text, _floors_steps(args, result))


def _floors_steps(args: argparse.Namespace, result) -> list:
    return next_steps.floors_steps(result.builder_pool_recommendation, args.directory, result.run_instance)


def _with_builder_pool_text(text: str, result) -> str:
    """UX-1005 track A: appended beside the critical path section
    (`report/text.py`'s own section registry is not a track A surface),
    so this finds `Critical Path Length:` in the rendered text and
    inserts after its trailing blank line - or appends at the end when
    that section did not print (a restricted `--format` section, or no
    critical path). Text only - `--format json`'s section registry
    (`bga/report/json.py`) is not a track A surface either, and every
    number it publishes owes `analyze/v9`'s census, unit and population
    guards a home this track does not have.
    """
    recommendation = getattr(result, 'builder_pool_recommendation', None)
    if not recommendation:
        return text
    lines = text.split("\n")
    block = _builder_pool_text_lines(recommendation)
    anchor = "Critical Path Length:"
    for index, line in enumerate(lines):
        if line.startswith(anchor):
            insert_at = index + 1
            while insert_at < len(lines) and lines[insert_at] != "":
                insert_at += 1
            insert_at += 1
            lines[insert_at:insert_at] = block
            return "\n".join(lines)
    return text + "\n" + "\n".join(block)


def _builder_pool_text_lines(recommendation: dict) -> list[str]:
    """The builder and pool lines, each with the reading it came from;
    the default is the safe cap under `--jobserver auto` (UX-1005)."""
    safe_cap = recommendation.get('safe_builder_cap')
    builders = recommendation.get('builders')
    wide = f"{recommendation['ready_set_width']}, from {recommendation['ready_set_reading']}"
    if recommendation.get('refused'):
        lines = [f"Builders: none proposed - {recommendation['refused']}"]
    elif builders is None:
        lines = [f"Builders (ready-set width): {wide}"]
        contention, walls = recommendation.get('sweep_contention'), recommendation.get('sweep_walls_us')
        if walls and contention and (contention['known'] or contention.get('waited')):
            from bga.replay.scheduler import _KNEE_IMPROVEMENT_THRESHOLD as knee_gain

            lines.append(
                f"  No builders count proposed: no step gains {knee_gain:.0%} - "
                f"{_replay_reading(walls, contention['builders'], contention)}"
            )
    elif recommendation.get('regime') in _BECAUSE:
        lines = _builders_replayed_lines(recommendation)
    else:
        # UX-1363: this run's replay is the evidence; the safe-cap rule is another fixture's, labelled so.
        walls, knee = recommendation['sweep_walls_us'], recommendation['sweep_knee']
        rule = (
            f"the --jobserver auto safe cap (host cores less the critical path's max-jobs="
            f"{recommendation['critical_path_max_jobs']}, at least two ready chains) is {safe_cap}, a rule read on another fixture "
            "(13-mixed-graph, 16 cores: 143.6s -> 118.3s), not on this run"
        )
        what_if = recommendation.get('graph_only_knee')
        reading = _replay_reading(walls, builders, recommendation.get('sweep_contention'))
        lines = [
            f"Builders: {builders} with --jobserver auto - {reading}"
            f"{'' if what_if else f', its knee at {knee}'}; {rule}",
            f"  Ready-set width: {wide}; the safe cap rests on 13-mixed-graph, 16 cores: auto read "
            "182 s at 32 builders, 118.3 s at the cap of 8",
        ]
        if what_if:
            # UX-1363 review 2: the replay holds durations fixed, so its knee is no evidence auto can widen.
            lines.insert(
                1,
                f"  Graph-only what-if (not a recommendation): the replay, which does not model contention, "
                f"keeps shortening to {what_if} builders ({qty.duration(walls[what_if - 1])}); "
                "above the safe cap needs a contention-aware measurement",
            )
    if recommendation.get('approaches'):
        lines += _approach_lines(recommendation)
    bound = recommendation.get('memory_bound')
    if bound:
        gb = 1e9
        fit = bound['fit_jobs']
        lines[0] += (
            f" - memory-bound: {bound['element']} peaks {bound['peak_bytes'] / gb:.1f} GB per job x "
            f"({bound['pool_size']} + {bound['reserve_jobs']} held free) = "
            f"{bound['peak_bytes'] * (bound['pool_size'] + bound['reserve_jobs']) / gb:.1f} GB > "
            f"{bound['host_memory_bytes'] / gb:.0f} GB; auto withholds past {fit} jobs, --jobserver {fit} pins it"
        )
    lines.append(f"Pool size: {recommendation['pool_size']}, from {recommendation['pool_reading']}")
    if recommendation.get('starved_by_builders'):
        lines.append(f"  As run: {recommendation['starved_by_builders']}")
    lines.append("")
    return lines


#: UX-1368: why a regime whose builders come from the replay proposes its jobserver mode, by regime.
_BECAUSE = {
    'crowded': "{host} cores, no more than the critical path's max-jobs={chain}, so elements that build at the same time "
    "crowd them, and one pool holds their jobs to the cores",
    'small': "a small host: {host} cores, no more than the critical path's max-jobs={chain}, so the chain alone "
    "fills them and --jobserver auto has no idle cores to lend",
    'serial': "a serial chain: the critical path builds at max-jobs=1, so --jobserver auto has no width to give it",
}
#: UX-1368: the reading each regime's auto row stands on, never this run's.
_AUTO_READ = {
    'crowded': "three real changes on 8 usable CPUs, at 4 builders, took 6% and 5% less time with it, and 1% more",
    'alone': "one wide element at 8 jobs on 8 CPUs read 33.4 s off, 34.7 s auto",
    'small': "a 4-vCPU (2-core SMT) auto pair read 235 s -> 233 s, -1%, inside noise",
    'serial': "a serial chain of -j1 elements read 30.25 s off, 30.46 s auto",
    'fat': "read on 13-mixed-graph, 16 Graviton cores: 143.6 s -> 118.3 s, not on this run",
}


def _replay_wall(walls: list, count: int) -> Optional[int]:
    """UX-1368 review 2: the replay's wall at `count` builders, `None` past the sweep."""
    return walls[count - 1] if 0 < count <= len(walls) else None


def _replay_reading(walls: list, count: int, contention: Optional[dict] = None) -> str:
    """This run's replay at `count` builders against 1, or that the sweep stopped short of it."""
    at = _replay_wall(walls, count)
    if at is None:
        return f"this run's replay stops at {len(walls)} builders, so {count} is not swept"
    return (
        f"this run's replay puts {count} at {qty.duration(at)}"
        + ("" if count == 1 else f" against {qty.duration(walls[0])} at 1")
        + _contention_note(contention)
    )


def _wait_note(contention: dict) -> str:
    """UX-1405: the elements corrected by their processes' wait for a core, '' for none."""
    waited = contention.get('waited')
    if not waited:
        return ""
    who = "each element" if waited['elements'] == waited['of'] else f"{waited['elements']} of {waited['of']} elements"
    return (
        f"{waited['lost_us'] / waited['task_us']:.1%} of task time, {qty.duration(waited['lost_us'])}, went to waiting "
        f"for a core at {contention['builders']}, taken off {who} below {contention['builders']} builders"
    )


def _contention_note(contention: Optional[dict]) -> str:
    """UX-1405: what the replay's durations stand on - less starved time below the measured builders, or as measured."""
    if not contention:
        return ""
    waited = _wait_note(contention)
    if not contention['known']:
        assumed = f"contention unmeasured: {contention['reason']}, so it assumes durations do not change with builders"
        return f" ({waited or assumed})"
    count, lost, starved = contention['builders'], contention['lost_us'], contention['starved_us']
    share = f"{starved / contention['task_us'] if contention['task_us'] else 0.0:.1%} of task time"
    attributed, measured, elements = contention['attributed'], contention['measured'], contention['elements']
    if not attributed:
        return (
            f" (contention measured, cause not attributed: {share} at {count}, {qty.duration(starved)} starved; "
            f"{waited or 'the replay holds durations as measured'})"
        )
    head = f"{share} measured contended at {count}"
    if measured < elements:
        head = f"{measured} of {elements} elements measured contended at {count}, {share}"
    if count <= 1:
        parts = [f"{qty.duration(starved)} starved, durations held above 1 builder"]
    elif lost:
        who = "each element" if attributed == elements else f"{attributed} of {elements} elements"
        parts = [f"{qty.duration(lost)} starved beside sibling builds, taken off {who} below {count} builders"]
    else:
        parts = ["none of it beside sibling builds, so the replay holds durations as measured"]
    if count > 1 and contention['outside_us']:
        parts.append(f"{qty.duration(contention['outside_us'])} lost to outside load, not recoverable by builders")
    if contention['unattributed_us']:
        parts.append(f"{qty.duration(contention['unattributed_us'])} with no cause attributed, replayed unchanged")
    rest = "the rest replay unchanged" if measured < elements else ""
    parts += filter(None, [waited or rest])
    return f" ({head}: {'; '.join(parts)})"


def _durations_held(recommendation: dict) -> str:
    """UX-1405: the approaches header's account of the replay's durations."""
    contention = recommendation.get('sweep_contention') or {}
    if contention.get('waited'):
        return f"durations less the wait for a core below {contention['builders']} builders"
    if contention.get('lost_us') and contention['builders'] > 1:
        return f"durations less sibling-starved time below {contention['builders']} builders"
    return "durations held fixed"


def _builders_replayed_lines(recommendation: dict) -> list[str]:
    """UX-1368: builders and max-jobs from this run's replay, where no core is idle for a pool to lend."""
    walls, knee, builders = recommendation['sweep_walls_us'], recommendation['sweep_knee'], recommendation['builders']
    at = _replay_wall(walls, builders)
    gain = (at - min(walls)) / at if at else 0.0
    why = _BECAUSE[recommendation['regime']].format(
        host=recommendation['host_cpu_count'], chain=recommendation['critical_path_max_jobs']
    )
    tail = f"; more builders buy {gain:.1%} on the replay, which does not model their contention" if gain else ""
    if recommendation['builders_source'] != 'capacity':
        tail += f"; builders from the {recommendation['builders_source']}"
    return [
        f"Builders: {builders} with --jobserver {recommendation['jobserver']}, max-jobs {recommendation['max_jobs']} - {why}; "
        f"{_replay_reading(walls, builders, recommendation.get('sweep_contention'))}, its knee at {knee}{tail}"
    ]


def _approach_lines(recommendation: dict) -> list[str]:
    """UX-1368: one row per approach, its flags and replay wall, and the reading it stands on."""
    from bga.correlate import CROWDED_HOST_CPUS

    host, chain, regime = (
        recommendation['host_cpu_count'],
        recommendation['critical_path_max_jobs'],
        recommendation['regime'],
    )
    lines = [f"  Approaches sized for {host} cores (replay wall, {_durations_held(recommendation)}):"]
    for approach in recommendation['approaches']:
        name, count, jobs = approach['name'], approach['builders'], approach['max_jobs']
        mode = approach['jobserver']
        if not count:
            lines.append(f"    {name}: none - {recommendation.get('refused')}")
            continue
        flags = f"--builders {count} --max-jobs {jobs}" + ("" if mode in ('off', None) else f" --jobserver {mode}")
        if name == 'off':
            note = (
                "proposed"
                if approach['proposed']
                else "elements crowd the cores"
                if regime == 'crowded'
                else f"the chain stays at {jobs} of {host} cores"
            )
        elif name == 'auto':
            note = (
                ("proposed; " if approach['proposed'] else "")
                + _AUTO_READ['alone' if regime == 'small' and host in CROWDED_HOST_CPUS else regime]
                + (
                    ""
                    if regime in ('fat', 'crowded')
                    else f"; builders = {host} cores less the chain's {chain}, at least two ready chains"
                )
            )
        elif name == 'configured':
            note = "as this run was configured" + ("" if mode else ", its jobserver mode not recorded")
        else:
            note = f"BuildStream's own (max-jobs = min({host} cores, 8)): {count * jobs} jobs on {host} cores"
            note += ", as this run was configured" if tuple(recommendation['configured']) == (count, jobs, mode) else ""
        wall = approach['replay_wall_us']
        swept = len(recommendation['sweep_walls_us'])
        shown = qty.duration(wall) if wall is not None else f"not swept (the replay stops at {swept})"
        lines.append(f"    {name}: {flags} - {shown}; {note}")
    return lines


# UX-187: which long sections a `--full-*` flag un-caps, by the name the
# renderer keys on.
_FULL_SECTION_FLAGS = {
    "full_path": "path",
    "full_sources": "sources",
}


def _full_sections(args: argparse.Namespace) -> frozenset:
    return frozenset(name for attribute, name in _FULL_SECTION_FLAGS.items() if getattr(args, attribute, False))


#: UX-1405: `bga sweep --plane2`'s model note when this capture's starved time is applied.
_STARVED_SWEEP_NOTE = (
    "Below {builders} builders each task starved beside a sibling build (Plane 2) replays its measured duration less "
    "that starved time, or less its processes' wait for a core where no starved time is known - derived from this one capture at {builders} builders, not calibrated from captured runs; "
    "time lost to outside load or with no cause attributed stays in; "
    "at and above {builders} durations are as observed, so contention there is not modelled, and a makespan that "
    "rises with builders is that model's shape."
)


def _path_signals(analyzer) -> dict:
    """UX-3419: the three signals the builder recommendation reads, without the rest of the analysis."""
    from bga.cache_effectiveness import compute_cache_accounting
    from bga.graph.edg import analyze_graph

    found = analyze_graph(analyzer.graph, analyzer.normalized_tasks)
    return {
        'critical_path_detail': [{'element_uid': uid} for uid in found['critical_path']],
        'unweighted_depth': found['unweighted_depth'],
        'cache': compute_cache_accounting(analyzer.run_context, analyzer.graph, analyzer.normalized_tasks, 0),
    }


def _report_builders(args: argparse.Namespace, run_dir: Path, analyzer, plane2: Optional[str]) -> tuple:
    """`(count, said)` off the `Builders:` line `analyze` prints for this run; `()` where it prints no count."""
    asked = argparse.Namespace(directory=str(run_dir), plane2=plane2, no_plane2=plane2 is None)
    wait = _resolve_admission_wait(asked)
    if wait or args.capacity:  # the report's replay, not this sweep's
        analyzer = BuildEfficiencyAnalyzer()
        analyzer.load(run_dir)
        analyzer.normalize(admission_wait_by_element=wait or None)
    holder = argparse.Namespace(signals=_path_signals(analyzer))
    if plane2:
        _attach_plane2_capacity(asked, analyzer, holder)
    recommendation = _builder_pool_recommendation(analyzer, holder)
    if not recommendation:
        return ()
    lines = _builder_pool_text_lines(recommendation)
    if recommendation.get('refused'):
        return 0, lines[0]
    count = recommendation.get('builders')
    if count is None:
        none = [line.strip() for line in lines if line.strip().startswith('No builders count proposed')]
        return (0, none[0]) if none else ()
    capacity = getattr(holder, 'capacity_recommendation', None) or {}
    said = capacity['verdict'] if capacity.get('recommended_builders') == count else f"The report's line: {lines[0]}"
    return count, said


def _sweep_builders_line(args: argparse.Namespace, run_dir: Path, analyzer, attached) -> tuple:
    """UX-3419: the report's builders count, without Plane 2 where its report cannot be used, warned once."""
    given = getattr(args, 'plane2', None)
    if given:  # an unreadable --plane2 was already warned about
        path = given if getattr(attached, 'plane2_report', None) else None
    else:
        path = plane2_shape.attachable(str(run_dir))[0]
    warned = False
    for plane2 in dict.fromkeys((path, None)):
        try:
            return _report_builders(args, run_dir, analyzer, plane2)
        except Exception as exc:  # a malformed file beside the run must not lose the sweep
            if not warned:
                what = f"{as_typed(str(plane2))} could not be used" if plane2 else "could not be computed"
                print(
                    f"Warning: the report's Builders line: {what} ({type(exc).__name__}: {exc}); continuing without it",
                    file=sys.stderr,
                )
            warned = True
    return ()


def _produce_sweep_output(args: argparse.Namespace) -> str:
    """Run a capacity sweep (Part 19) - genuinely different from the
    other subcommands: not a slice of one AnalysisResult, but a series
    of replay runs across a range of capacity values for one resource.
    Reuses ReplayScheduler.capacity_sweep directly (already implemented,
    previously unreachable from anywhere in the CLI or analyzer).
    """
    run_dir = Path(args.directory)

    analyzer = BuildEfficiencyAnalyzer(capacity=args.capacity, verbose=args.verbose)
    analyzer.load(run_dir)
    analyzer.normalize()

    contention_calibration = None
    caveat = SWEEP_CAPACITY_MODEL_CAVEAT
    calibration_capacities: list[int] = []
    if getattr(args, 'calibration_dir', None):
        calibration_runs = load_historical_runs([Path(p) for p in args.calibration_dir])
        logger.info("Loaded calibration %s for contention modeling", plural(len(calibration_runs), "run"))
        contention_calibration = build_contention_calibration(calibration_runs, args.resource)
        raw_capacities = [
            (hist_context.resource_capacities or {}).get(args.resource) for hist_context, _g, _t in calibration_runs
        ]
        calibration_capacities = sorted({cap for cap in raw_capacities if cap is not None})

    # UX-83: the sweep is a replay-model answer and the replay model does
    # not know about CPU. When a Plane 2 report for the same run is
    # supplied, the knee line says what was actually measured - read
    # before the sweep itself runs, so UX-678's memory ceiling can join
    # it as a second capacity rather than caption it afterwards.
    plane2_capacity = {}
    memory_envelope = {}
    peak_rss_bytes, host_memory_bytes = None, None
    holder = None
    if getattr(args, 'plane2', None):
        holder = type('_R', (), {})()
        _attach_plane2_capacity(args, analyzer, holder)
        plane2_capacity = getattr(holder, 'plane2_capacity', {})
        # UX-104: and the memory ceiling, for the same reason - a knee
        # above the memory-feasible capacity is a recommendation to swap.
        memory_envelope = getattr(holder, 'memory_envelope', {})
        peak_rss_bytes, host_memory_bytes = _peak_rss_and_host_memory(
            analyzer.read_host_samples(), getattr(holder, 'plane2_report', None)
        )
        # UX-1405: without calibration runs, the analyze line's points from this run's starved time.
        if contention_calibration is None and args.resource == 'PROCESS':
            builders = getattr(analyzer.run_context, 'max_jobs', None) or 1
            native_report = getattr(holder, 'plane2_report', None)
            contention_calibration, _ = _starved_calibration(
                analyzer.replay_scheduler, native_report, builders, _cores_and_load(analyzer, native_report)
            )
            caveat = _STARVED_SWEEP_NOTE.format(builders=builders) if contention_calibration else caveat

    sweep_result = analyzer.replay_scheduler.capacity_sweep(
        resource=args.resource,
        min_capacity=args.min_capacity,
        max_capacity=args.max_capacity,
        step=args.step,
        contention_calibration=contention_calibration,
        peak_rss_bytes=peak_rss_bytes,
        host_memory_bytes=host_memory_bytes,
    )
    if caveat != SWEEP_CAPACITY_MODEL_CAVEAT:
        # UX-1405: one capture's derived points - no Calibrated column, and a rise with builders is the model.
        for entry in sweep_result.sweeps:
            entry.pop('contention_model', None)
        sweep_result.monotonicity_violations = []

    knee = (sweep_result.knee_points or {}).get('PROCESS')
    line = _sweep_builders_line(args, run_dir, analyzer, holder) if knee else ()
    steps = next_steps.sweep_steps(
        sweep_result.knee_points,
        str(run_dir),
        getattr(analyzer.run_context, 'run_identity', None) or {},
        sweep_result.binding_constraints,
        (memory_envelope, line),
    )
    if args.format == 'json':
        return json.dumps(
            {
                # UX-339: the id, first, like every other document this tool
                # prints. It had none, so a consumer could not version-check
                # the one answer `R5` comes here for.
                'schema': schemas.SWEEP,
                'resource': args.resource,
                'sweeps': sweep_result.sweeps,
                'knee_points': sweep_result.knee_points,
                'monotonicity_violations': sweep_result.monotonicity_violations,
                'capacity_model_caveat': caveat,
                'calibration_capacities': calibration_capacities,
                # UX-678: absent (both `{}`) unless `--plane2` supplied both
                # a measured peak RSS per element and a host memory total.
                'memory_knee_points': sweep_result.memory_knee_points,
                'binding_constraints': sweep_result.binding_constraints,
                'next_steps': steps,
            },
            indent=2,
            default=str,
        )
    text = format_sweep_text(
        args.resource,
        sweep_result,
        calibration_capacities=calibration_capacities,
        plane2_capacity=plane2_capacity,
        memory_envelope=memory_envelope,
    )
    text = text.replace(f"Note: {SWEEP_CAPACITY_MODEL_CAVEAT}", f"Note: {caveat}")
    if kept := next_steps.builders_kept(knee, line):
        text = re.sub(r"(?m)^Knee point \(PROCESS\).*$", lambda found: f"{found[0]}\n  {kept}", text, count=1)
    return next_steps.appended(text, steps)


def _memory_envelope_delta(args: argparse.Namespace) -> dict:
    """UX-104: the two runs' memory envelopes, and whether the
    candidate's grew.

    Needs a Plane 2 report per run, because peak RSS is measured inside
    the sandbox and a run directory does not carry it. Two flags rather
    than one: reusing the candidate's report for both would compare a
    run against itself and always report no growth, which is the kind of
    check that passes because it cannot fail.
    """
    baseline_path = getattr(args, 'baseline_plane2', None)
    candidate_path = getattr(args, 'candidate_plane2', None)
    if not baseline_path or not candidate_path:
        return {}
    from bga.correlate import compute_memory_envelope
    from bga.ingest.loader import load_all

    envelopes = {}
    producers = []
    native_report = None
    for label, plane2_path, run_dir in (
        ('baseline', baseline_path, args.baseline),
        ('candidate', candidate_path, args.candidate),
    ):
        try:
            # UX-297: released *before* the next one is parsed, not
            # after. Rebinding the name on the assignment looks
            # sequential and is not - the previous report stays alive
            # for the whole of the next `json.load`, which is how a
            # store of legacy monoliths came to cost a measured 1.7x a
            # single parse right here, on the machine that had just
            # finished the build.
            native_report = None
            native_report = plane2_shape.read_report(plane2_path)
            run_context, graph, _trace = load_all(Path(run_dir))
            other = plane2_shape.other_build(native_report, [element.uid for element in graph.elements])
            if other:
                raise ValueError(other)
        except (OSError, ValueError) as exc:
            print(
                f"Warning: --{label}-plane2 {plane2_path} could not be used ({exc}); "
                "continuing without the memory note",
                file=sys.stderr,
            )
            return {}
        producers.append({producer.PRODUCER_KEY: getattr(run_context, 'producer', None)})
        envelopes[label] = compute_memory_envelope(
            native_report,
            getattr(run_context, 'max_jobs', None),
            mb_to_bytes(getattr(run_context, 'memory_budget_mb', None) or getattr(run_context, 'host_memory_mb', None)),
        )

    baseline_at = (envelopes['baseline'] or {}).get('at_observed_builders')
    candidate_at = (envelopes['candidate'] or {}).get('at_observed_builders')
    if not baseline_at or not candidate_at:
        return {}
    delta = candidate_at['envelope_bytes'] - baseline_at['envelope_bytes']
    recorded = producer.peak_note(*producers) if delta else None
    return {
        'baseline_envelope_bytes': baseline_at['envelope_bytes'],
        'candidate_envelope_bytes': candidate_at['envelope_bytes'],
        'delta_bytes': delta,
        'delta_share': (delta / baseline_at['envelope_bytes'] if baseline_at['envelope_bytes'] else None),
        'candidate_fits': candidate_at['fits'],
        'host_memory_bytes': envelopes['candidate'].get('host_memory_bytes'),
        'note': (
            "A note, not a gate: peak RSS has no measured noise band, so a grown "
            "envelope is a fact to look at rather than a threshold to fail."
        ),
        **({'recorded_differently': recorded} if recorded else {}),
    }


def _produce_compare_output(args: argparse.Namespace):
    """Run bga compare BASELINE CANDIDATE (UX-01) - two independent
    single-run analyses (bga/analyzer.py, unchanged) plus a comparison/
    verdict layer (bga/compare.py). --capacity, if given, applies to
    both runs symmetrically. Returns (output_str, comparison) - the
    ComparisonResult itself is returned alongside the formatted string
    so _execute_compare_and_write's regression gate (UX-03) can inspect
    it without re-running the whole comparison a second time."""
    comparison = compare_runs(
        Path(args.baseline),
        Path(args.candidate),
        baseline_runs=[Path(p) for p in (getattr(args, 'baseline_run', None) or [])],
        band_k=getattr(args, 'band_k', None) or DEFAULT_BAND_K,
        baseline_plane2=getattr(args, 'baseline_plane2', None),
        candidate_plane2=getattr(args, 'candidate_plane2', None),
        reanalyse=getattr(args, 'reanalyse', False),
        discount_shift=getattr(args, 'discount_shift', None),
        capacity=args.capacity,
        verbose=args.verbose,
    )
    if (runs := getattr(args, 'element_runs', None)) is not None:
        found = by_element.read(
            args.candidate, runs, getattr(args, 'regression_threshold', None), getattr(args, 'candidate_plane2', None)
        )
        withheld = total_withheld(comparison, getattr(args, 'allow_cross_host', False))
        alike = getattr(args, 'total_alike_n', None) if withheld == FEW_ALIKE else None
        comparison.element_history = {**found, 'total_withheld': withheld, 'total_alike_n': alike}
    # UX-87: stamped before serialization so `--format json` carries it -
    # a CI consumer must be able to tell "the efficiency gate passed"
    # from "the efficiency gate did not run".
    signal = efficiency_signal_status(
        comparison,
        drop_gate_on=getattr(args, 'fail_on_efficiency_regression', False),
        floor_gate_on=getattr(args, 'min_efficiency', None) is not None,
    )
    comparison.efficiency_gate_evaluated = signal['evaluated']
    comparison.efficiency_gate_signal = signal

    # UX-104 item 2: did this change make the build need more memory?
    # A note, not a gate - there is no noise band for peak RSS, and this
    # codebase does not gate on a threshold it has not measured.
    comparison.memory_envelope_delta = _memory_envelope_delta(args)
    comparison.baseline_band_origin = getattr(args, 'band_origin', None)
    comparison.baseline_band_skipped_for_host = getattr(args, 'band_skipped_for_host', None)
    comparison.baseline_band_passed_over = getattr(args, 'band_passed_over', None)

    if args.format == 'json':
        document = next_steps.publish(comparison.to_dict(), _compare_steps(args, comparison))
        output = json.dumps(schemas.stamp(document, schemas.COMPARE), indent=2, default=str)
    elif args.format == 'ci-comment':
        # UX-115: render-only. Everything it prints was computed above;
        # the gate verdicts come from the same predicates
        # `_compare_exit_code` calls, so the comment and the exit code
        # cannot disagree.
        output = render_ci_comment(
            comparison,
            args,
            native_report=_load_native_report(getattr(args, 'native_report', None)),
        )
    else:
        output = next_steps.appended(format_compare_text(comparison), _compare_steps(args, comparison))
    return output, comparison


def _compare_steps(args: argparse.Namespace, comparison) -> list:
    report = getattr(args, 'candidate_plane2', None) or getattr(args, 'native_report', None)
    if comparison.mismatches and not getattr(args, 'allow_mismatch', False):
        return []  # refused below, with its own block
    steps = next_steps.compare_steps(comparison, args.candidate, report)
    return steps + next_steps.cutoff_steps(comparison.sides, args.baseline, args.candidate)


def _load_native_report(path: Optional[str]) -> Optional[dict]:
    """The candidate run's Plane 2 report, when the caller has one.

    Absent is a first-class answer, not an error: most projects have no
    Plane 2 capture, and the comment says the never-read column is
    *missing* rather than printing an empty one (UX-115).
    """
    if not path:
        return None
    with open(path) as handle:
        return json.load(handle)


def _print_missing_input_hint(run_dir: Path) -> None:
    """Print an actionable hint for the specific "some but not all of
    run-context.json/graph.json/trace.json are present" case (P4-10) -
    the generic FileNotFoundError message is technically correct but
    doesn't tell a first-time user *how* to get the missing piece from a
    real BuildStream project/build. Only fires when the directory has at
    least one of the three real input files already (so a genuinely empty
    or unrelated directory doesn't get a BuildStream-specific hint that
    doesn't apply to it).
    """
    graph_present = (run_dir / 'graph.json').exists()
    trace_present = (run_dir / 'trace.json').exists()
    run_context_present = (run_dir / 'run-context.json').exists() or (run_dir / 'run_context.json').exists()
    if not (graph_present or trace_present or run_context_present):
        return

    # Every hint here has to be runnable as printed. They used to name
    # `tools/<script>.py` paths, which are not executable (no +x bit) and
    # not on PATH - a user who is already stuck was handed a command that
    # fails with "Permission denied". `bga` has had front-door aliases
    # for all of them since UX-67; those are what a reader can paste.
    missing = []
    if not graph_present:
        missing.append(("graph.json", "bga graph-from-show <project_dir> <targets...> graph.json"))
    if not trace_present:
        missing.append(
            (
                "trace.json",
                "bga log-to-chrome <log> trace-chrome.json && bga chrome-to-trace trace-chrome.json trace.json",
            )
        )
    if not run_context_present:
        missing.append(("run-context.json", "bga run-context <log> run-context.json"))
    if not missing:
        return

    print(
        "Hint: this looks like a partially-populated run directory from a real "
        f"BuildStream project. To produce the missing {plural(len(missing), 'file')} from a real "
        "BuildStream invocation's project directory and log, see:",
        file=sys.stderr,
    )
    for filename, tool_hint in missing:
        print(f"  {filename}: {tool_hint}", file=sys.stderr)
    print(
        "  (or run `bga extract <project_dir> <log> <run_dir>` to produce all three "
        "from one project + log in a single step)",
        file=sys.stderr,
    )


def _execute_and_write(args: argparse.Namespace, produce_output) -> int:
    """Shared directory validation, logging setup, output writing, and
    exception-to-exit-code mapping for every subcommand. produce_output
    is a zero-arg callable that does the actual analysis work and
    returns the formatted output string, or raises.
    """
    configure_logging(verbose=args.verbose, quiet=args.quiet, log_file=args.log_file)

    run_dir = Path(args.directory)

    if not run_dir.exists():
        print(f"Error: Directory does not exist: {run_dir}", file=sys.stderr)
        return 1

    if not run_dir.is_dir():
        print(f"Error: Not a directory: {run_dir}", file=sys.stderr)
        return 1

    try:
        output = produce_output()

        if args.output:
            output_path = Path(args.output)
            output_path.write_text(output)
            if args.verbose:
                print(f"Report written to: {output_path}", file=sys.stderr)
        else:
            print(output)

        return 0

    except BrokenPipeError:
        # UX-575: the reader closed the pipe; main() answers that, not the
        # generic handler below, which would call it an unexpected error.
        raise
    except FileNotFoundError as e:
        # A required input file (run-context.json/graph.json/trace.json) is
        # missing from an otherwise-existing run directory - this is a
        # "missing files" precondition problem (docs/guides/cli.md exit code 1),
        # distinct from malformed *content* in a file that does exist
        # (exit code 2, handled below).
        logger.error("Required input file not found: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: Required input file not found - {as_typed(str(e))}", file=sys.stderr)
        _print_missing_input_hint(run_dir)
        return 1
    except AnalysisError as e:
        # Graph cycles and other analysis-pipeline failures - exit code 3
        # per docs/guides/cli.md. Checked by type, not by string-matching the
        # message, since AnalysisError is now raised specifically for this.
        logger.error("Analysis failed: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: {as_typed(str(e))}", file=sys.stderr)
        return 3
    except (IngestionError, json.JSONDecodeError) as e:
        logger.error("Ingestion failed: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: Malformed input - {as_typed(str(e))}", file=sys.stderr)
        return 2
    except ValueError as e:
        logger.error("Error: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: {as_typed(str(e))}", file=sys.stderr)
        return 2
    except Exception as e:
        logger.exception("Unexpected error")
        if not args.verbose:
            print(f"Error: {as_typed(str(e))}", file=sys.stderr)
        return 2


# Distinct from exit codes 1 (general error)/2 (ingestion failure)/3
# (analysis failure), all of which mean "bga itself broke" - this one
# means the opposite: bga ran successfully and is reporting that the
# *analyzed build* regressed (UX-03). A CI system needs to tell these
# apart to decide whether to re-run/investigate bga itself vs. block a
# PR for a real regression.
EXIT_CODE_REGRESSION = EXIT_REGRESSION
# UX-39: deliberately distinct from EXIT_CODE_REGRESSION. "The build got
# slower" and "the build got less efficient" are different verdicts and
# often different teams' problems - a pipeline must be able to warn on
# the first and fail on the second, which one shared exit code makes
# impossible.
EXIT_CODE_EFFICIENCY_REGRESSION = EXIT_EFFICIENCY_REGRESSION
# UX-78: "these two runs are not comparable" is not a verdict about the
# build, so it must not share an exit code with one. README and the
# real-project guide both promised a refusal here while the code only
# warned; a golden fixture against a real run produced
# `Verdict: REGRESSED (+105668.8%)` and exit 4 under the gate, which in
# CI reads as "your build got slower" when the truth is "your job is
# comparing the wrong things".
EXIT_CODE_MISMATCHED_RUNS = EXIT_MISMATCHED_RUNS
# UX-87: "the gate you asked for could not run" is not a verdict about
# the build either. Reusing 4 would put it in the same bucket as "your
# build got slower", which is the mis-triage `UX-88` already records
# against that code; reusing 5 would assert the build is less efficient,
# which is precisely what could not be determined. Only reachable with
# `--require-efficiency-signal`, which is opt-in: without it the gate
# still fails open, it just says so now.
#
# `--fail-on-low-confidence` (UX-40) keeps returning 4 despite being the
# same shape of flag - it shipped that way and a pipeline may key on it.
EXIT_CODE_SIGNAL_UNAVAILABLE = EXIT_SIGNAL_UNAVAILABLE
# UX-899: and neither is "the band you asked for does not exist yet".
# `--band-from-class` is a request for a *measured* comparison; a store
# with two same-class runs in it cannot answer one, and the three codes
# above would each assert something that was not determined - 4 that the
# build got slower, 6 that the runs are not comparable (they are; there
# are just too few), 7 that a signal is missing from a run. The refusal
# is the deliverable the row asked for: a gate that guesses at n=2 is
# the cries-wolf failure the band exists to remove.
EXIT_CODE_BAND_UNAVAILABLE = EXIT_BAND_UNAVAILABLE


def _band_lost_to_reuse(args: argparse.Namespace, comparison) -> bool:
    """`UX-3621`: the class held enough runs, and too few of them took the stored output that the baseline took."""
    shortfall = comparison.baseline_band_shortfall
    if (
        getattr(args, 'band_from_class', None) is None
        or not shortfall
        or getattr(args, 'element_runs', None) is not None
    ):
        return False
    print(
        f"Band gate REFUSED: {plural(comparison.baseline_band_skipped_for_reuse, 'run')} of the candidate's class left out, "
        f"because they, the baseline and the candidate did not all take the same stored output, and {shortfall['supplied']} left, below the "
        f"{shortfall['required']} a measured band needs. This is a refusal to judge, not a verdict about the build. "
        f"Widen the window, compare against a baseline built without `bga reuse`, or drop the flag to accept the fixed rule.",
        file=sys.stderr,
    )
    return True


def _resolve_band_from_class(args: argparse.Namespace) -> Optional[int]:
    """UX-899: fill `--baseline-run` from the candidate's own class.

    The review gate the rollout asks for says seconds, and a seconds
    claim from one build against one predecessor is a coin toss with a
    decimal point on it - the README's five captures of one unchanged
    `freedesktop-sdk` commit span 33%. The honest instrument is the band
    the tool already has, pointed at the population the candidate
    belongs to: the last N runs of this store that declare the
    candidate's `build_class` (UX-898), newest first, the two principals
    excluded so neither votes on the band it is judged against.

    Returns an exit code when the request cannot be met, `None` when it
    was met or never made. Refusing below `MIN_BASELINE_RUNS` rather
    than falling back to the fixed 1% rule is the point of the flag: a
    pipeline that asked for a measured band and silently got the rule
    that cries wolf would be gating on the thing this row exists to
    replace.
    """
    window = getattr(args, 'band_from_class', None)
    if window is None:
        return None
    if window < MIN_BASELINE_RUNS:
        print(
            f"Error: --band-from-class {window} asks for a band from fewer than "
            f"{MIN_BASELINE_RUNS} runs, which compute_band refuses by "
            f"construction - below that a band is a restatement of one or two "
            f"numbers.",
            file=sys.stderr,
        )
        return EXIT_GENERAL
    if getattr(args, 'baseline_run', None):
        print(
            "Error: --band-from-class and --baseline-run both name the band's "
            "members. Pass one: the flag selects them from the store by class, "
            "the option lists them by path.",
            file=sys.stderr,
        )
        return EXIT_GENERAL

    from .buildclass import label as class_label

    candidate = str(Path(args.candidate).resolve())
    exclude = [candidate, str(Path(args.baseline).resolve())]
    band_store = getattr(args, 'band_store', None)
    project = band_store or run_store.project_root(candidate)
    if project is None:
        print(
            f"Error: --band-from-class needs a run store to select from, and no "
            f"BuildStream project (a directory holding project.conf) encloses "
            f"{candidate}. Point the candidate at a run inside the project's "
            f"`.bga` store, or list the band's members with --baseline-run.",
            file=sys.stderr,
        )
        return EXIT_CODE_BAND_UNAVAILABLE
    if band_store:
        from .compare import _band_source

        # A principal also kept in the tree is excluded by its stamp, as the store excludes it by path.
        exclude += [
            os.path.join(run_store.runs_dir(band_store), _band_source(Path(p))['run'], run_store.RUN_SUBDIR)
            for p in exclude[:2]
        ]

    # UX-1285: members from another machine are skipped unless the caller accepts a cross-host band.
    selected, passed = run_store.runs_of_class(
        project,
        candidate,
        window,
        exclude=tuple(exclude),
        any_host=getattr(args, 'allow_cross_host', False),
        open_run=args.band_tree.read if band_store else None,
    )
    skipped = passed.pop(counted.OTHER_HOST, [])
    by_reason = {reason: len(runs) for reason, runs in passed.items()}
    # `UX-1298`: published on `compare/v2`, so the comment and a JSON consumer read one answer.
    args.band_origin = (
        {'kind': 'bundles', 'path': str(args.bundles)} if band_store else {'kind': 'store', 'path': str(project)}
    )
    args.band_skipped_for_host = {
        'count': len(skipped),
        'fields': _skipped_fields(skipped, run_store.declared_host(candidate)),
    }
    args.band_passed_over = {'count': sum(by_reason.values()), 'by_reason': by_reason}
    if getattr(args, 'element_runs', None) is not None:
        # `UX-4143`: a total is judged beside totals of the same work, and with too few the elements still judge.
        own = by_element.times_of(candidate)
        selected = [run for run in selected if by_element.did_one_work(own, by_element.times_of(run))]
        args.baseline_run = selected if len(selected) >= MIN_BASELINE_RUNS else None
        # `UX-4222`: the baseline is one of the builds that a reader counts.
        baseline = by_element.did_one_work(own, by_element.times_of(str(Path(args.baseline).resolve())))
        args.total_alike_n = len(selected) + baseline
        return None
    if len(selected) < MIN_BASELINE_RUNS:
        holds = f"the bundles under {args.bundles} hold" if band_store else "this store holds"
        print(
            f"Band gate REFUSED: the candidate declares "
            f"{class_label(run_store.declared_class(candidate)) or 'no build class'} "
            f"and {holds} {plural(len(selected), 'other run')} of that class "
            f"within the last {window}"
            + (
                f" on its host ({len(skipped)} skipped for host: "
                f"{', '.join(args.band_skipped_for_host['fields'])}; pass --allow-cross-host to pool them)"
                if skipped
                else ""
            )
            + (f" ({counted.passed_over(by_reason)})" if by_reason else "")
            + f", below the {MIN_BASELINE_RUNS} a measured "
            f"band needs. This is a refusal to judge, not a verdict about the "
            f"build: falling back to the fixed 1% rule is exactly the "
            f"cries-wolf comparison --band-from-class exists to replace. "
            f"Capture more runs of this class, widen the window, or drop the "
            f"flag to accept the fixed rule.",
            file=sys.stderr,
        )
        return EXIT_CODE_BAND_UNAVAILABLE

    args.baseline_run = selected
    return None


def _resolve_elements_from_class(args: argparse.Namespace) -> Optional[int]:
    """`UX-4143`: the earlier builds of the candidate's class, on any machine, whose element times judge its own."""
    window = getattr(args, 'elements_from_class', None)
    if window is None:
        return None
    if getattr(args, 'baseline_run', None):
        print(
            "Error: --elements-from-class and --baseline-run cannot be combined: beside the elements the total is judged only by builds "
            "that built the same ones. Pass --band-from-class, which picks them.",
            file=sys.stderr,
        )
        return EXIT_GENERAL
    if window < by_element.MIN_BUILDS:
        print(
            f"Error: --elements-from-class {window} reads fewer than the {by_element.MIN_BUILDS} builds it needs to judge one.",
            file=sys.stderr,
        )
        return EXIT_GENERAL
    candidate = str(Path(args.candidate).resolve())
    band_store = getattr(args, 'band_store', None)
    project = band_store or run_store.project_root(candidate)
    if project is None:
        print(
            f"Error: --elements-from-class needs a run store to select from, and no BuildStream project encloses {candidate}. "
            f"Pass --bundles DIR.",
            file=sys.stderr,
        )
        return EXIT_CODE_BAND_UNAVAILABLE
    args.element_runs, _ = run_store.runs_of_class(
        project,
        candidate,
        window,
        exclude=(candidate, _own_copy(project, candidate)),
        any_host=True,
        open_run=args.band_tree.read if band_store else None,
    )
    if band_store:
        for run in args.element_runs:
            args.band_tree.read_plane2(os.path.dirname(run))
    return None


def _own_copy(project: str, candidate: str) -> str:
    """The candidate may be in the kept directory too, under its snapshot's name."""
    return os.path.join(run_store.runs_dir(project), os.path.basename(os.path.dirname(candidate)), run_store.RUN_SUBDIR)


#: `UX-4020`: BASELINE spelled as the newest earlier build that the candidate may be judged by.
FROM_CLASS = '@class'


def _newest_as_fast_as_the_rest(selected: list[str]) -> int:
    """`UX-4160`: a slow build is no baseline where a faster one did its work, or a slow change is compared with itself."""
    from .compare import slower_than_the_rest

    # Only what a capture recorded: an old one with no clock is not analyzed for this, and says nothing of the others.
    took = {at: length for at, run in enumerate(selected) if (length := counted.length_of(run)) is not None}
    timed = list(took)
    slow = {at for index, at in enumerate(timed) if slower_than_the_rest(list(took.values()), index)}
    fast = [selected[at] for at in timed if at not in slow]
    return next((at for at, run in enumerate(selected) if at not in slow or not counted.did_the_work_of(run, fast)), 0)


def _resolve_baseline_from_class(args: argparse.Namespace) -> Optional[int]:
    """`UX-4020`: `@class` as the newest earlier build of the candidate's class, kind and host that finished."""
    if args.baseline != FROM_CLASS:
        return None
    candidate = str(Path(args.candidate).resolve())
    band_store = getattr(args, 'band_store', None)
    project = band_store or run_store.project_root(candidate)
    if project is None:
        print(
            f"Error: {FROM_CLASS} needs a run store to select from, and no BuildStream project encloses {candidate}. "
            f"Pass --bundles DIR, or name the baseline.",
            file=sys.stderr,
        )
        return EXIT_CODE_BAND_UNAVAILABLE
    selected, passed = run_store.runs_of_class(
        project,
        candidate,
        getattr(args, 'band_from_class', None) or DEFAULT_BAND_WINDOW,
        exclude=(candidate, _own_copy(project, candidate)),
        any_host=getattr(args, 'allow_cross_host', False),
        open_run=args.band_tree.read if band_store else None,
    )
    if (elements := getattr(args, 'element_runs', None)) is not None:
        # `UX-4143`: one that built the same elements where there is one, and any machine's where this one has none.
        times = by_element.times_of(candidate)
        alike = [run for run in selected if by_element.did_one_work(times, by_element.times_of(run))]
        selected = alike or selected or elements
    over = counted.passed_over({reason: len(runs) for reason, runs in passed.items()})
    if not selected:
        where = f"the bundles under {args.bundles} hold" if band_store else "this store holds"
        print(
            f"Baseline REFUSED: {where} no earlier build that this one can be judged by"
            + (f" ({over})" if over else "")
            + ". A baseline has to have finished, and to be of the candidate's build class, kind and host. This is a "
            "refusal to judge, not a verdict about the build.",
            file=sys.stderr,
        )
        return EXIT_CODE_BAND_UNAVAILABLE
    at = _newest_as_fast_as_the_rest(selected)
    if at:
        passed[counted.SLOWER] = selected[:at]
        over = counted.passed_over({reason: len(runs) for reason, runs in passed.items()})
    chosen = os.path.basename(os.path.dirname(selected[at]))
    # A bundle is opened as one that the user named, so that a printed command names the file and not a deleted copy.
    args.baseline = run_store.resolve(args.band_tree.bundles[chosen]) if band_store else selected[at]
    print(f"Baseline: {chosen}" + (f"; {over}" if over else ""), file=sys.stderr)
    return None


def _skipped_fields(skipped: list, host: Optional[dict]) -> list:
    """Which fields set the skipped members apart, e.g. `cpu_model`."""
    return sorted({f for run in skipped for f in hostinfo.differing_fields(run_store.declared_host(run), host)})


def _compare_exit_code(args: argparse.Namespace, comparison) -> int:
    """UX-03's CI regression gate: only active when --fail-on-regression
    is passed (bga compare's default behavior - matching UX-01's own
    design note - stays "always exit 0 regardless of verdict", since
    comparing is not itself a failure condition). A low-confidence
    comparison fails open (exits 0 with a visible warning) rather than
    block a pipeline on a possibly-noisy signal - the same reasoning
    _CONFIDENCE_HIGH already gates comparison.low_confidence on."""
    efficiency_gate_on = (
        getattr(args, 'fail_on_efficiency_regression', False) or getattr(args, 'min_efficiency', None) is not None
    )
    marginal_gate_on = getattr(args, 'fail_on_inefficient_additions', False)
    if not getattr(args, 'fail_on_regression', False) and not efficiency_gate_on and not marginal_gate_on:
        return 0

    # UX-54: checked before the low-confidence fail-open, and failing
    # *closed*. Failing open exists so a noisy signal cannot block a
    # pipeline; a build that did not complete is not a noisy signal, and
    # a gate that waves it through on scheduling grounds is exactly the
    # hazard this project's CI story is meant to remove. Measured: a real
    # freedesktop-sdk capture in which all four attempted elements failed
    # scored an Efficiency Score of 1.00 at confidence 0.14, so the old
    # order would have failed open and reported green.
    stop = gate_stop(
        comparison,
        allow_cross_host=getattr(args, 'allow_cross_host', False),
        blend=getattr(args, 'blend', False),
    )
    if stop == 'failed-build':
        # UX-156: exit 6, not 4. `UX-54` made this fail closed, which was
        # right, but it borrowed "your build got slower" to say it - and
        # a build that did not finish has not been measured at all, which
        # is exactly what `EXIT_CODE_MISMATCHED_RUNS` already means. A
        # pipeline that blocks on 4 and investigates 6 was being told the
        # wrong one.
        detail = comparison.failed_run_details or []
        named = "; ".join(
            f"{d['run']}: {', '.join(d['failed_elements'][:3]) or ('interrupted' if d.get('interrupted') else 'unnamed element')}"
            + (f" ({d['built']} of {d['scheduled']} scheduled elements built)" if d['scheduled'] is not None else "")
            for d in detail
        ) or " and ".join(comparison.failed_runs)
        print(
            f"Build failure gate FAILED: {named}. That build did not complete, "
            "so no scheduling verdict is meaningful for it - this is a refusal "
            "to compare, not a regression, and fails closed rather than open.",
            file=sys.stderr,
        )
        return EXIT_CODE_MISMATCHED_RUNS

    # UX-186: also before the low-confidence fail-open, and also failing
    # *closed*. Two machines' durations are not one measurement, and
    # unlike a noisy signal that is not a matter of degree - so this is a
    # refusal (exit 6, the not-comparable code) rather than a regression.
    # The comparison itself still printed, with its caveat: looking is
    # fine, gating is not.
    if stop == 'cross-host':
        host_comparison = comparison.host_comparison
        differing = ", ".join(host_comparison.get('differing') or []) or "host"
        print(
            f"Cross-host gate FAILED: baseline and candidate were measured on "
            f"different machines ({differing}). Run-to-run noise on one machine "
            f"already reaches 33%; across machines the difference between "
            f"the two runs is not evidence about the change. Pass "
            f"--allow-cross-host if your runners are uniform and you accept that.",
            file=sys.stderr,
        )
        return EXIT_CODE_MISMATCHED_RUNS

    # UX-898/UX-903: and whether they are the same build at all. The
    # same shape, the same code and the same place in the order as the
    # cross-host gate above, because it is the same kind of refusal: a
    # review build against a nightly, or a sanitizer build against a
    # release one, is two populations however uniform the runners are.
    # The escape hatch is `--blend` rather than a second `--allow-*`
    # spelling: the store aggregate has meant "I take the mixed claim
    # myself" by that word since UX-234, and one word for one act is
    # worth more than symmetry with the flag above.
    if stop == 'build-class':
        baseline_class = (getattr(comparison, 'baseline_run_instance', None) or {}).get('build_class')
        candidate_class = (getattr(comparison, 'candidate_run_instance', None) or {}).get('build_class')
        from .buildclass import label as _class_label

        print(
            f"Mixed build class gate FAILED: baseline declares "
            f"{_class_label(baseline_class)} and candidate declares "
            f"{_class_label(candidate_class)}. A build type says when and why "
            f"a build ran and a variant says what it did, so these are two "
            f"populations and the difference between them is not evidence "
            f"about the change. Pass --blend to state the mixed claim "
            f"yourself.",
            file=sys.stderr,
        )
        return EXIT_CODE_MISMATCHED_RUNS

    elements_read = stop == 'baseline-confidence' and getattr(args, 'fail_on_regression', False)
    if elements_read and by_element.failed(comparison.element_history):
        return _element_gate_failed(comparison.element_history)
    if stop in ('low-confidence', 'baseline-confidence'):
        # UX-40: failing open is the right default (do not block a
        # pipeline on a signal you do not trust), but a gate that
        # silently stops gating reports green while checking nothing, so
        # a pipeline must be able to opt out of it.
        if getattr(args, 'fail_on_low_confidence', False):
            print(
                f"Confidence gate FAILED: {low_confidence_sentence(comparison)} "
                "and --fail-on-low-confidence was requested, so "
                "this comparison is treated as a failure rather than failing open.",
                file=sys.stderr,
            )
            return EXIT_CODE_REGRESSION
        # UX-39: name the gates that were actually requested - the
        # efficiency gate inherits this same fail-open rule, and a
        # message hardcoding "--fail-on-regression" would be wrong for a
        # pipeline that only asked for the efficiency one.
        requested = [
            flag
            for flag, on in (
                (
                    "--fail-on-regression's reading of the total" if elements_read else '--fail-on-regression',
                    getattr(args, 'fail_on_regression', False),
                ),
                ('--fail-on-efficiency-regression', getattr(args, 'fail_on_efficiency_regression', False)),
                ('--min-efficiency', getattr(args, 'min_efficiency', None) is not None),
                ('--fail-on-inefficient-additions', marginal_gate_on),
            )
            if on
        ]
        print(
            f"Warning: {'/'.join(requested)} not applied - "
            f"{low_confidence_sentence(comparison)}, so this comparison is not "
            "reliable enough to gate a pipeline on (failing open, exit 0). "
            "Pass --fail-on-low-confidence to treat this as a failure instead."
            + (" The elements passed against their own history." if elements_read else ""),
            file=sys.stderr,
        )
        return 0

    # UX-79: the marginal gate first, because it is the specific verdict
    # and the two whole-build gates are the general ones - a pipeline
    # that asked for both should be told what the *change* did before
    # being told what the repository looks like.
    if marginal_gate_on:
        marginal = getattr(comparison, 'marginal_efficiency', None)
        limit = getattr(args, 'max_addition_stretch', DEFAULT_MAX_ADDITION_STRETCH)
        if marginal is None:
            # UX-87's lesson applied before it is fixed: a gate that
            # silently stops gating reports green while checking nothing.
            print(
                "Marginal gate not applied: this change added no elements with "
                "measured work, so there is nothing to judge the efficiency of. "
                "(This is not a pass; it is an empty check.)",
                file=sys.stderr,
            )
        elif marginal['stretch'] > limit:
            on_path = ", ".join(marginal['on_critical_path'])
            print(
                f"Marginal efficiency gate FAILED: "
                f"{marginal['added_critical_path_us'] / 1e6:.1f} s of the "
                f"{marginal['added_work_us'] / 1e6:.1f} s this change added landed on "
                f"the critical path (stretch {marginal['stretch']:.2f} > {limit:.2f}); "
                f"on the path: {on_path}. Adding work is allowed; adding it "
                f"serialized is what this gate exists to catch, and unlike the "
                f"whole-build efficiency gate it does not weaken as the project grows.",
                file=sys.stderr,
            )
            return _less_efficient(args, comparison)

    # UX-39: the efficiency gate is checked first and reported on its own
    # exit code. Order matters only for which code a pipeline sees when
    # both fire, and "less efficient" is the more actionable of the two -
    # a build that got slower *and* less efficient should be triaged as
    # the second.
    if efficiency_gate_on:
        # UX-87: a gate that stops gating must say so. Both efficiency
        # gates read `occupancy_share` and both return False - pass -
        # when a run lacks it, so a pipeline that asked for the gate
        # would see exit 0 and nothing on stderr while nothing was
        # checked. Fail-open stays the default (UX-40's precedent: do not
        # block a pipeline on a signal you do not have); it just stops
        # being silent, and `--require-efficiency-signal` turns it into a
        # failure for pipelines that would rather break than not gate.
        signal = getattr(comparison, 'efficiency_gate_signal', None) or efficiency_signal_status(
            comparison,
            drop_gate_on=getattr(args, 'fail_on_efficiency_regression', False),
            floor_gate_on=getattr(args, 'min_efficiency', None) is not None,
        )
        if signal['gates_not_applied']:
            print(
                f"Efficiency gate NOT APPLIED: {'/'.join(signal['gates_not_applied'])} "
                f"was requested, but {efficiency_unread(signal)}, "
                f"so there is nothing to gate on. This is not a pass - it is an "
                f"unevaluated check (`efficiency_gate_evaluated: false` in --format "
                f"json). Pass --require-efficiency-signal to treat this as a failure "
                f"instead.",
                file=sys.stderr,
            )
            if getattr(args, 'require_efficiency_signal', False):
                return EXIT_CODE_SIGNAL_UNAVAILABLE

        if efficiency_below_floor(comparison, getattr(args, 'min_efficiency', None)):
            candidate = comparison.candidate_metrics.get('occupancy_share')
            print(
                f"Efficiency gate FAILED: dispatch occupancy {candidate * 100:.1f}% is below "
                f"the declared floor of {args.min_efficiency * 100:.1f}% "
                f"(--min-efficiency). This is a property of the candidate run alone - "
                f"no baseline comparison was needed.",
                file=sys.stderr,
            )
            return _less_efficient(args, comparison)
        if getattr(args, 'fail_on_efficiency_regression', False) and efficiency_regression_exceeds_threshold(
            comparison, args.max_efficiency_drop
        ):
            baseline = comparison.baseline_metrics.get('occupancy_share')
            candidate = comparison.candidate_metrics.get('occupancy_share')
            threshold_desc = (
                f"{args.max_efficiency_drop}pp"
                if args.max_efficiency_drop is not None
                else f"the default {_EFFICIENCY_DROP_PP}pp"
            )
            print(
                f"Efficiency gate FAILED: dispatch occupancy fell "
                f"{(baseline - candidate) * 100:.1f}pp ({baseline * 100:.1f}% -> "
                f"{candidate * 100:.1f}%), beyond {threshold_desc}. The build may or may "
                f"not be slower - this gate is about whether the work it does is being "
                f"done efficiently.",
                file=sys.stderr,
            )
            return _less_efficient(args, comparison)

    code = _regression_exit_code(args, comparison) if getattr(args, 'fail_on_regression', False) else 0
    return code or _say_what_passed(args, comparison)


def _less_efficient(args: argparse.Namespace, comparison) -> int:
    """UX-4343: an efficiency gate's exit code stands, and stderr says what `--fail-on-regression` read as well."""
    if getattr(args, 'fail_on_regression', False):
        _regression_exit_code(args, comparison)
    return EXIT_CODE_EFFICIENCY_REGRESSION


def _say_what_passed(args: argparse.Namespace, comparison) -> int:
    """UX-3622: the requested gates that ran, beside the elements whose build time none of them judged. All of them passed."""
    drop, floor = (
        getattr(args, 'fail_on_efficiency_regression', False),
        getattr(args, 'min_efficiency', None) is not None,
    )
    applied = int(drop) + int(floor) - len(efficiency_signal_status(comparison, drop, floor)['gates_not_applied'])
    ran = {
        "marginal efficiency": getattr(args, 'fail_on_inefficient_additions', False)
        and getattr(comparison, 'marginal_efficiency', None) is not None,
        "whole-build efficiency": applied,
        "regression": getattr(args, 'fail_on_regression', False)
        and not ((comparison.element_history or {}).get('withheld') and total_unjudged_line(comparison)),
    }
    passed = [gate for gate, did in ran.items() if did]
    if passed and (unjudged := reused_alone_line(comparison)):
        try:
            print(
                f"{plural(len(passed), 'gate')} passed ({', '.join(passed)}), but {unjudged}.",
                file=sys.stderr,
                flush=True,
            )
        except OSError:  # a stderr with no room moves no exit code, at the interpreter's own flush neither
            _stop_writing_to_stdout(sys.stderr)
    return 0


def _element_gate_failed(history: dict) -> int:
    said = '. '.join(filter(None, (by_element.line(history), by_element.named_line(history))))
    print(f"Regression gate FAILED: {said}.", file=sys.stderr)
    return EXIT_CODE_REGRESSION


def _regression_exit_code(args: argparse.Namespace, comparison) -> int:
    """`--fail-on-regression`, last of the gates: its exit code, and the line that says what it read."""
    against_band = bool(getattr(args, 'band_from_class', None))
    if history := getattr(comparison, 'element_history', None):
        if by_element.failed(history):
            return _element_gate_failed(history)
        if history['withheld']:
            print(f"Element gate NOT APPLIED: {by_element.why_not(history)}. This is not a pass.", file=sys.stderr)
        if unjudged := total_unjudged_line(comparison):
            print(
                f"Wall-clock gate NOT APPLIED: {unjudged}, so the total is not judged. This is not a pass.",
                file=sys.stderr,
            )
            return 0
    if regression_gate_failed(comparison, args.regression_threshold, against_band=against_band):
        threshold_desc = (
            # UX-899: the band the gate was actually judged against, not
            # a percentage it did not read.
            f"the band from {plural(comparison.baseline_band['n'], 'run')} of its class"
            if against_band and comparison.baseline_band
            else f"{args.regression_threshold}%"
            if args.regression_threshold is not None
            else "the default significance threshold"
        )
        baseline_total, candidate_total = judged_totals(comparison)
        faster = (candidate_total or 0) <= (baseline_total or 0)
        beyond_machine = ", once the machine's part is taken out," if faster else ""
        print(
            f"Regression gate FAILED: candidate run's total duration regressed{beyond_machine} "
            f"beyond {threshold_desc} (verdict: {'; '.join(filter(None, (comparison.verdict, as_slow_before_line(comparison, against_band), gate_rule_line(comparison), reused_alone_line(comparison))))}).",
            file=sys.stderr,
        )
        return EXIT_CODE_REGRESSION

    if hidden := reuse_hides_line(comparison, args.regression_threshold, against_band):
        print(f"Regression gate passed, but {hidden}.", file=sys.stderr)
        return 0
    if gate_passed_by_shift(comparison, args.regression_threshold, against_band=against_band):
        print(
            f"Regression gate passed, though the total alone is over its limit (verdict: {comparison.verdict}; "
            f"{gate_rule_line(comparison, failed=False)}).",
            file=sys.stderr,
        )
    return 0


def _say_the_pair_does_not_compare(args: argparse.Namespace, comparison) -> None:
    checks = ", ".join(m['check'] for m in comparison.mismatches)
    print(
        f"Refusing to compare these runs ({checks}):",
        file=sys.stderr,
    )
    for mismatch in comparison.mismatches:
        print(f"  - {mismatch['message']}", file=sys.stderr)
        if mismatch.get('next'):
            print(f"    Next: {mismatch['next']}", file=sys.stderr)
    print(
        "Pass --allow-mismatch to compare anyway (the comparison is then printed with the warning above).",
        file=sys.stderr,
    )
    # UX-3706: a full build and the rebuild after an edit do not compare, and are the pair `cutoff` reads.
    steps = next_steps.cutoff_steps(comparison.sides, args.baseline, args.candidate)
    sys.stderr.writelines(f"{line}\n" for line in next_steps.render(steps))


def _execute_compare_and_write(args: argparse.Namespace) -> int:
    """Directory validation, logging setup, output writing, and
    exception-to-exit-code mapping for `bga compare` - a separate
    function from _execute_and_write because compare validates *two*
    directories (baseline/candidate), not the single `args.directory`
    every other subcommand has; the exception-handling shape is
    otherwise identical (same exit-code contract, docs/guides/cli.md)."""
    configure_logging(verbose=args.verbose, quiet=args.quiet, log_file=args.log_file)

    for label, raw_dir in (("candidate", args.candidate), ("baseline", args.baseline)):
        run_dir = Path(raw_dir)
        if label == "baseline" and (refusal := _resolve_elements_from_class(args)) is not None:
            return refusal
        if label == "baseline" and raw_dir == FROM_CLASS and not run_dir.exists():
            refusal = _resolve_baseline_from_class(args)
            if refusal is not None:
                return refusal
            run_dir = Path(args.baseline)
        if not run_dir.exists():
            print(f"Error: {label} directory does not exist: {run_dir}", file=sys.stderr)
            return 1
        if not run_dir.is_dir():
            print(f"Error: {label} path is not a directory: {run_dir}", file=sys.stderr)
            return 1

    # UX-848: a capture pointed at itself (e.g. a CI step's second
    # capture wired to the first's output by mistake) compares a run
    # against itself and reports "no significant change" - correct
    # arithmetic on a question nobody meant to ask. Resolved, not raw,
    # so `run` and `./run` refuse identically.
    if Path(args.baseline).resolve() == Path(args.candidate).resolve():
        print(
            f"Error: baseline and candidate are the same run ({as_typed(str(Path(args.baseline).resolve()))}) - nothing to compare.",
            file=sys.stderr,
        )
        return EXIT_CODE_MISMATCHED_RUNS

    # UX-899: before the comparison, because a refusal here is a refusal
    # to judge - printing a fixed-rule verdict beside it would leave a
    # reader to decide which to believe (UX-78's rule).
    refusal = _resolve_band_from_class(args)
    if refusal is not None:
        return refusal

    try:
        output, comparison = _produce_compare_output(args)

        # UX-78: refuse before the comparison is printed or written. A
        # mismatched pair produces numbers that are arithmetically
        # correct and meaningless, and printing them beside a refusal
        # would leave a reader to decide which to believe.
        if comparison.mismatches and not getattr(args, 'allow_mismatch', False):
            _say_the_pair_does_not_compare(args, comparison)
            return EXIT_CODE_MISMATCHED_RUNS

        if _band_lost_to_reuse(args, comparison):
            return EXIT_CODE_BAND_UNAVAILABLE

        if args.output:
            output_path = Path(args.output)
            output_path.write_text(output)
            if args.verbose:
                print(f"Report written to: {output_path}", file=sys.stderr)
        else:
            print(output)

        return _compare_exit_code(args, comparison)

    except BrokenPipeError:
        # UX-575: as above - the boundary owns this one.
        raise
    except FileNotFoundError as e:
        logger.error("Required input file not found: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: Required input file not found - {as_typed(str(e))}", file=sys.stderr)
        return 1
    except AnalysisError as e:
        logger.error("Analysis failed: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: {as_typed(str(e))}", file=sys.stderr)
        return 3
    except (IngestionError, json.JSONDecodeError) as e:
        logger.error("Ingestion failed: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: Malformed input - {as_typed(str(e))}", file=sys.stderr)
        return 2
    except RunsNotComparableError as e:
        # UX-114: before the generic ValueError handler, because a band
        # that refused a run is the same verdict `--allow-mismatch`
        # guards above and must carry the same code.
        logger.error("Not comparable: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: {as_typed(str(e))}", file=sys.stderr)
        return EXIT_CODE_MISMATCHED_RUNS
    except ValueError as e:
        logger.error("Error: %s", as_typed(str(e)), extra=SAID)
        print(f"Error: {as_typed(str(e))}", file=sys.stderr)
        return 2
    except Exception as e:
        logger.exception("Unexpected error")
        if not args.verbose:
            print(f"Error: {as_typed(str(e))}", file=sys.stderr)
        return 2


def cmd_compare(args: argparse.Namespace) -> int:
    """Execute `bga compare BASELINE CANDIDATE` (UX-01) - compares two
    independently-analyzed runs and reports signed deltas plus a
    verdict (improved/regressed/no significant change), gated on
    confidence and graph comparability. By default exits 0 on a
    successful comparison regardless of verdict - comparing is not
    itself a failure condition. `--fail-on-regression` opts into a
    distinct exit code when the candidate genuinely regressed (UX-03's
    CI gate) - see _compare_exit_code."""
    if getattr(args, 'bundles', None) is None:
        return _execute_compare_and_write(args)
    asked = getattr(args, 'band_from_class', None), getattr(args, 'elements_from_class', None)
    if asked == (None, None) and args.baseline != FROM_CLASS:
        print(
            f"Error: --bundles names where earlier builds are kept; pass --band-from-class to draw the band from "
            f"them, --elements-from-class to judge each element by them, or {FROM_CLASS} as BASELINE.",
            file=sys.stderr,
        )
        return EXIT_GENERAL
    from . import bundle, scratch

    # UX-1286: the tree is read through a store deleted on exit, as `bga snapshot --bundles` reads it.
    # UX-4001: newest first, and no more of it than the answer takes.
    with scratch.directory("bga-bundles-") as args.band_store:
        try:
            args.band_tree = bundle.Tree(args.bundles, args.band_store)
            return _execute_compare_and_write(args)
        except bundle.BundleError as error:
            print(f"Error: {error}", file=sys.stderr)
            return EXIT_INGESTION


def _whatif_examples(run: str, graph, result) -> list[str]:
    """UX-2855: the two questions `whatif` answers, on the run's own longest path element and an edge out of it."""
    from bga.findings import heaviest_on_path

    named = next((row['element_uid'] for row in heaviest_on_path(result)), None)
    if not named:
        return ["  Name one with --element ELEMENT, or a dependency with --drop-edge DEPENDENCY ELEMENT."]
    lines = [f"  Name an element made instant: {qty.command_line(['bga', 'whatif', run, '--element', named])}"]
    edge = next((d for d in graph.dependencies if d.dependency_type != 'runtime' and d.predecessor == named), None)
    if edge:
        dropped = qty.command_line(['bga', 'whatif', run, '--drop-edge', named, edge.successor])
        lines.append(f"  Or a dependency dropped: {dropped}")
    return lines


def _loads(analyzer, run_dir: str) -> bool:
    """`UX-3310`: load the run, or say on stderr that the directory is not one."""
    try:
        analyzer.load(Path(run_dir))
    except (FileNotFoundError, IngestionError, json.JSONDecodeError) as error:
        print(f"Error: {as_typed(str(run_dir))} could not be read as a run - {as_typed(str(error))}", file=sys.stderr)
        return False
    return True


def _no_split(args: argparse.Namespace) -> Optional[str]:
    """Why the split options asked together are no question."""
    about_it = (args.interface_duration, args.interface_rate, args.interface_runtime_dep or None)
    if args.split is None and any(given is not None for given in about_it):
        return "the --interface options describe a split: name its element with --split."
    if args.split == "":
        return "--split needs the name of an element."
    if args.split is not None and (args.element or args.drop_edge or args.left):
        return "--split is a question of its own: ask it without --element, --drop-edge and --left."
    return None


def _split_lines(args: argparse.Namespace, analyzer, document: dict, native_report) -> list[str]:
    """The answer to `--split`, put in `document` too."""
    from bga import split_whatif

    document["refusals"] = [r for r in document["refusals"] if r["check"] != "empty_selection"]
    given = {
        "interface_duration_us": None if args.interface_duration is None else round(args.interface_duration * 1e6),
        "interface_rate": args.interface_rate,
        "interface_runtime_deps": args.interface_runtime_dep,
    }
    document["split"] = split_whatif.answer(analyzer, native_report, args.split, given)
    return split_whatif.render(document["split"])


def cmd_whatif(args: argparse.Namespace) -> int:
    """Execute `bga whatif RUN --element A --drop-edge PRED SUCC` (UX-230, UX-1357).

    Exits 2 where nothing is asked, or an element or an edge asked about is not in the run (UX-2193); any other refusal is an answer, and exits 0.
    `bga.edge_whatif.answer_asked` is the viewer transport's function too, so the page and terminal cannot disagree.
    """
    from bga.edge_whatif import answer_asked, native_report_beside, render, unresolved

    try:
        run_dir = resolve_run_alias(args.run)
    except StoreError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    if not Path(run_dir).is_dir():
        print(f"Error: not a run directory: {run_dir}", file=sys.stderr)
        return 2
    if refused := _no_split(args):
        print(f"Error: {refused}", file=sys.stderr)
        return 2
    analyzer = BuildEfficiencyAnalyzer(verbose=getattr(args, 'verbose', False))
    if not _loads(analyzer, run_dir):
        return 2
    asks_plane2 = args.drop_edge or args.split is not None or args.left
    native_report = native_report_beside(run_dir, _graph_uids(analyzer)) if asks_plane2 else None
    result = analyzer.analyze(Path(run_dir))
    asked = args.element or [], args.drop_edge or [], dict(args.left)
    document = answer_asked(analyzer, result, asked, native_report)
    dependencies = analyzer.graph.dependencies if analyzer.graph else []
    runtime_edges = {(d.predecessor, d.successor) for d in dependencies if d.dependency_type == 'runtime'}
    if args.split is None:
        lines = render(document, runtime_edges, build_rate.of_run(run_dir), cores_held(result.run_instance))
    else:
        lines = _split_lines(args, analyzer, document, native_report)
    if not args.element and not args.drop_edge and args.split is None and not args.left:
        lines += _whatif_examples(args.run, analyzer.graph, result)
    steps = next_steps.whatif_steps(document, run_dir, result.run_instance)
    if args.format == 'json':
        output = json.dumps(next_steps.publish(document, steps), indent=2, default=str)
    else:
        output = next_steps.appended("\n".join(lines), steps)
    if getattr(args, 'output', None):
        with open(args.output, 'w', encoding='utf-8') as handle:
            handle.write(output + "\n")
    else:
        print(output)
    return 2 if unresolved(document) else 0


def _churn_run(args: argparse.Namespace, project: str) -> Optional[str]:
    """`--run`'s directory, refused beside `--diff` and when it is none; `@last` is PROJECT's snapshot."""
    if args.run is None:
        return None
    if getattr(args, 'diff', None) is not None:
        raise RuntimeError("--run prices a window's commits, so it does not go with --diff.")
    run_dir = resolve_run_alias(args.run, project)
    if not Path(run_dir).is_dir():
        raise RuntimeError(f"not a run directory: {run_dir}")
    return run_dir


def cmd_churn(args: argparse.Namespace) -> int:
    """Execute `bga churn [PROJECT]` (UX-1800): how often each element's key changes, from the git log.
    With `--run` (UX-1801), what those changes cost in that run's build times.

    A question: an answer exits 0, a project or a range that cannot be read exits 2.
    """
    from bga.churn import diff, history, printable, render_diff_notes, render_text
    from bga.run_store import project_root

    project = args.project or project_root() or "."
    options = dict(args.option or [])
    try:
        run_dir = _churn_run(args, project)
        if args.diff is None:
            document = history(project, args.since, args.bst_target or (), options, run_dir).document
        else:
            text = ""
            if args.diff == '-':  # path names are bytes, and git does not promise UTF-8
                raw = getattr(sys.stdin, 'buffer', None)
                text = raw.read().decode('utf-8', 'surrogateescape') if raw else sys.stdin.read()
            document = diff(project, args.diff, text, args.bst_target or (), options).document
    except (RuntimeError, StoreError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    if args.format == 'json':
        output = json.dumps(document, indent=2, default=str) + "\n"  # an option may default to a date
    elif args.diff is None:
        output = render_text(document) + "\n"
    else:
        print("\n".join(render_diff_notes(document)), file=sys.stderr)
        output = "".join(f"{printable(name)}\n" for name in document["diff"]["elements"])
    return 0 if _written(output, args.output) else 2


def cmd_junction_cost(args: argparse.Namespace) -> int:
    """Execute `bga variant-cost RUN RUN [RUN...]`, alias `junction-cost` (UX-904): N variants or one invocation.

    A question, not a gate: a refusal is the answer, so it exits 0, bar `same_run`:
    the same run twice is a mistake in the command, so it exits 2.
    """
    from bga.junction_cost import project, render, run_view

    views = []
    for run in args.run_dirs:
        try:
            run_dir = resolve_run_alias(run)
        except StoreError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        if not Path(run_dir).is_dir():
            print(f"Error: not a run directory: {run_dir}", file=sys.stderr)
            return 2
        analyzer = BuildEfficiencyAnalyzer(verbose=getattr(args, 'verbose', False))
        if not _loads(analyzer, run_dir):
            return 2
        views.append(run_view(analyzer.analyze(Path(run_dir)), analyzer.graph))
    document = project(views)
    output = json.dumps(document, indent=2, default=str) if args.format == 'json' else "\n".join(render(document))
    if getattr(args, 'output', None):
        with open(args.output, 'w', encoding='utf-8') as handle:
            handle.write(output + "\n")
    else:
        print(output)
    return 2 if any(r.get("check") == "same_run" for r in document["refusals"]) else 0


def _cutoff_views(runs, verbose: bool, project: Optional[str] = None) -> Optional[list]:
    """Each run as `bga.cutoff` reads it, or None with the reason printed."""
    from bga.cutoff import run_view

    views = []
    for run in runs:
        try:
            run_dir = resolve_run_alias(run, project)
        except StoreError as error:
            print(f"Error: {error}", file=sys.stderr)
            return None
        if not Path(run_dir).is_dir():
            print(f"Error: not a run directory: {run_dir}", file=sys.stderr)
            return None
        analyzer = BuildEfficiencyAnalyzer(verbose=verbose)
        try:
            run_id = analyzer.analyze(Path(run_dir)).run_id
        except (FileNotFoundError, AnalysisError, IngestionError, json.JSONDecodeError) as error:
            print(
                f"Error: {as_typed(str(run_dir))} could not be read as a run - {as_typed(str(error))}", file=sys.stderr
            )
            return None
        views.append({**run_view(analyzer), "run": as_typed(str(run_dir)), "run_id": run_id})
    return views


def cmd_cutoff(args: argparse.Namespace) -> int:
    """Execute `bga cutoff [BASELINE CANDIDATE]` (UX-1807): what early cutoff would have saved between two builds.

    A question, not a gate: a refusal is the answer, so it exits 0, bar `same_run`, which exits 2.
    """
    from bga.cutoff import project, render

    views = _cutoff_views((args.baseline, args.candidate), getattr(args, 'verbose', False))
    if views is None:
        return 2
    document = project(*views)
    output = json.dumps(document, indent=2, default=str) if args.format == 'json' else "\n".join(render(document))
    if not _written(output + "\n", args.output):
        return 2
    return 2 if any(r["check"] == "same_run" for r in document["refusals"]) else 0


def _written(output: str, path: Optional[str]) -> bool:
    """`output` to `path`, or to stdout; False with the reason printed."""
    if not path:
        sys.stdout.write(output)
        return True
    try:
        with open(path, 'w', encoding='utf-8', errors='backslashreplace') as handle:
            handle.write(output)
    except OSError as error:
        print(f"Error: cannot write {path}: {error.strerror}.", file=sys.stderr)
        return False
    return True


def cmd_moves(args: argparse.Namespace) -> int:
    """Execute `bga moves [PROJECT]` (UX-1815): the graph changes ranked by gain over cost.

    A question: an answer exits 0, also when no move is worth it; what cannot be read exits 2.
    """
    from bga.cutoff import project as cutoff_between
    from bga.moves import Asked, read, render
    from bga.run_store import project_root

    project = args.project or project_root() or "."
    pair = None
    if args.pair:
        views = _cutoff_views(args.pair, getattr(args, 'verbose', False), project)
        if views is None:
            return 2
        pair = cutoff_between(*views)
    try:
        asked = Asked(
            run_dir=_churn_run(args, project),
            pair=pair,
            interface_rate=args.interface_rate,
            full_builds=args.full_builds,
            floor=args.floor,
            costs=dict(args.cost or []),
            by=args.by,
        )
        document = read(project, args.since, args.bst_target or (), dict(args.option or []), asked)
    except (RuntimeError, StoreError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    output = json.dumps(document, indent=2, default=str) if args.format == 'json' else render(document)
    return 0 if _written(output + "\n", args.output) else 2


def cmd_interface_churn(args: argparse.Namespace) -> int:
    """Execute `bga interface-churn REPOSITORY START..END GLOB...` (UX-1804): how often an interface changes.

    A question: an answer exits 0; a repository or a range that cannot be read exits 2.
    """
    from bga.interface_churn import read, render

    try:
        document = read(args.repository, args.range, args.globs, args.release_tags)
    except RuntimeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    output = json.dumps(document, indent=2) if args.format == 'json' else render(document)
    return 0 if _written(output + "\n", args.output) else 2


#: `[00:00:01][3f2a…][ main:core activity ] SUCCESS …`: the progress lines of a `bst` log.
_BST_PROGRESS = re.compile(r"\[[-\d:]+\]\[")


def _bst_reason(said: str, shown: int = 3) -> list[str]:
    """UX-2855: what a failed `bst show` gave as its reason: the last lines that are no progress line, never the log."""
    lines = [line.strip() for line in said.splitlines() if line.strip()]
    return [line for line in lines if not _BST_PROGRESS.search(line)][-shown:] or lines[-shown:]


def cmd_blast(args: argparse.Namespace) -> int:
    """Execute `bga blast TARGET` (UX-172) - what rebuilds if I touch this.

    A question rather than a gate, so it exits 0 on an answer of zero
    just as it does on an answer of two hundred, and 2 on a target it
    cannot find (UX-2193): a script must not read a typo as zero.
    """
    from bga.blast import blast, blast_from_project, format_blast_json, format_blast_text
    from bga.run_store import list_runs, project_root

    project = args.project or project_root() or "."
    # UX-1326: the structural half needs no run - with none yet, read the project itself.
    no_snapshot = os.path.isfile(os.path.join(project, 'project.conf')) and not list_runs(project)
    if getattr(args, 'no_cost', False) and args.run == '@last' and no_snapshot:
        if shutil.which('bst') is None:
            return _blast_without_bst(args, project)
        try:
            answer = blast_from_project(project, args.target, targets=args.bst_target or ())
        except (RuntimeError, OSError) as error:
            print("Error: no snapshot here, and `bst show` could not read the project:", file=sys.stderr)
            for line in _bst_reason(str(error)):
                print(f"  {line}", file=sys.stderr)
            if not args.bst_target:
                named = args.target if args.target.endswith('.bst') else 'ELEMENT'
                again = qty.command_line(['bga', 'blast', args.target, '--no-cost', '--target', named])
                print(f"To read the graph from one element instead: {again}", file=sys.stderr)
            return 2
        return _emit_blast(args, answer, format_blast_json, format_blast_text)
    try:
        run_dir = resolve_run_alias(args.run)
    except StoreError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    if not Path(run_dir).is_dir():
        print(f"Error: not a run directory: {run_dir}", file=sys.stderr)
        return 2
    durations: dict = {}
    measure = not getattr(args, 'no_cost', False)
    try:
        answer = blast(run_dir, args.target, project_dir=project, measure=measure, priced=durations)
    except (FileNotFoundError, ValueError) as error:
        # UX-178: an existing directory that is not a run - the likeliest
        # slip is `<snapshot>/` where `<snapshot>/run` was meant - used to
        # be a raw traceback, while `analyze` on the same directory prints
        # a sentence. Same treatment, and the exit code UX-172 documented.
        print(
            f"Error: {as_typed(run_dir)} is not a run directory ({as_typed(str(error))}). A snapshot's run directory is `<snapshot>/run`.",
            file=sys.stderr,
        )
        return 2
    return _emit_blast(args, answer, format_blast_json, format_blast_text, (run_dir, project, durations))


def _blast_without_bst(args: argparse.Namespace, project: str) -> int:
    """UX-3451: no snapshot and no `bst`: the same question, answered from the `.bst` files."""
    from bga.blast import format_blast_json, format_blast_text
    from bga.blast_files import blast_from_files
    from bga.project_graph import ProjectError

    try:
        answer = blast_from_files(project, args.target, targets=args.bst_target or ())
    except (ProjectError, RuntimeError, OSError) as error:
        print(
            f"Error: no snapshot here, no `bst` on PATH, and the project's files could not be read: {error}",
            file=sys.stderr,
        )
        return 2
    return _emit_blast(args, answer, format_blast_json, format_blast_text)


def _emit_blast(args, answer, format_blast_json, format_blast_text, priced=None) -> int:
    from bga.blast import unresolved

    steps = []
    if priced:
        run_dir, project, durations = priced
        steps = next_steps.blast_steps(answer, run_dir, project, args.project, durations)
    if args.format == 'json':
        output = format_blast_json(next_steps.publish(answer, steps))
    else:
        output = next_steps.appended(format_blast_text(answer), steps)
    if getattr(args, 'output', None):
        with open(args.output, 'w', encoding='utf-8') as handle:
            handle.write(output + "\n")
    else:
        print(output)
    return 2 if unresolved(answer) else 0


def cmd_cache_trend(args: argparse.Namespace) -> int:
    """Execute `bga cache-trend RUN...` (UX-103) - is the cache getting
    worse?

    Separate from `compare` for the same reason `correlate` is: it reads
    a *series*, not a pair, and the question it answers - "is the
    infrastructure degrading" - is about the cache rather than about any
    change to the project."""
    from bga.cache_trend import format_trend_text, trend_from_run_dirs

    for run_dir in args.run_dirs:
        if not Path(run_dir).is_dir():
            print(f"Error: not a run directory: {run_dir}", file=sys.stderr)
            return 1
    try:
        trend = trend_from_run_dirs(args.run_dirs)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    output = json.dumps(trend, indent=2) if args.format == 'json' else format_trend_text(trend)
    if getattr(args, 'output', None):
        with open(args.output, 'w', encoding='utf-8') as handle:
            handle.write(output + '\n')
    else:
        print(output)
    # UX-111: the rows still print - unlike `bga compare`, which refuses
    # before printing, because each row here is a real reading of its own
    # run and only the *band* is cross-run. But a CI job that pipes a
    # heterogeneous series must not read a clean exit as a healthy cache,
    # so the not-comparable code is the same one `compare` uses.
    if trend.get('heterogeneous'):
        print(
            f"Refusing a verdict: {trend['heterogeneous']['message']}",
            file=sys.stderr,
        )
        return EXIT_CODE_MISMATCHED_RUNS
    return 0


def cmd_release_trend(args: argparse.Namespace) -> int:
    """Execute `bga release-trend [--type T] [--bundles DIR]` (UX-4008): what each release costs to build, and what moved.

    A question: an answer exits 0, too few builds included; a store that cannot be read or has no such type exits 2.
    """
    from . import bundle, scratch
    from .release_trend import read, render

    def answer(project: str) -> int:
        document = read(project, args.type, args.bundles)
        held = [row['type'] for row in document['classes']]
        if not held or (args.type is not None and args.type not in held):
            where = args.bundles or project
            named = ", ".join(kind for kind in held if kind) or "none"
            said = f"{where} holds no build of type {args.type!r}; its types: {named}."
            print(f"Error: {said if held else f'no capture in {where}.'}", file=sys.stderr)
            return 2
        output = json.dumps(document, indent=2) if args.format == 'json' else render(document)
        return 0 if _written(output + "\n", args.output) else 2

    if args.bundles is None:
        project = run_store.project_root()
        if project is None:
            print(
                "Error: no BuildStream project (a directory holding project.conf) encloses this one. "
                "Run it inside the project, or name a tree of bundles with --bundles.",
                file=sys.stderr,
            )
            return 2
        return answer(project)
    with scratch.directory("bga-bundles-") as unpacked:
        try:
            bundle.Tree(args.bundles, unpacked).read_all()
        except bundle.BundleError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        return answer(unpacked)


def _refuse_without_plane2(args: argparse.Namespace) -> int:
    """UX-1376: what the run lacks first, then what to pass; a JSON caller gets JSON."""
    reason = (
        f"{as_typed(args.directory)} has no Plane 2 report: the run was captured without Plane 2, "
        f"and correlate joins both planes. Pass a Plane 2 report as the second argument, "
        f"or point this at a snapshot captured with Plane 2 (`bga correlate @last`)."
    )
    if args.format == 'json':
        print(json.dumps(refusal.document("no_plane2_report", reason, EXIT_INGESTION), indent=2))
    print(f"Error: {reason}", file=sys.stderr)
    return 2


def _warn_unjoined(path, document: dict) -> None:
    why = document["attribution_unreliable"] or ""
    if why.startswith((plane2_shape.OTHER_BUILD, plane2_shape.SHORT_NAMES)):
        print(f"Warning: {as_typed(str(path))} joins nothing. {why}", file=sys.stderr)


def cmd_correlate(args: argparse.Namespace) -> int:
    """Execute `bga correlate RUN NATIVE_REPORT` (UX-51) - joins a Plane
    1 analysis with a Plane 2 native trace report on element UID, the
    only contract between the two planes, and reports what neither can
    say alone: whether the elements that dominate the critical path are
    compute-bound or merely badly built.

    Deliberately a separate command rather than a section of `analyze`:
    the join reads two finished artifacts and neither plane knows about
    it, so both stay independently replaceable. See bga/correlate.py for
    the evidence behind that choice."""
    from bga.correlate import correlate, format_correlation

    if args.native_report is None:
        # UX-134: inferred from what is on disk, never from how the run
        # directory was spelled - so `@last` and the full path it
        # resolves to behave identically.
        args.native_report = sibling_plane2(args.directory)
        if args.native_report is None:
            return _refuse_without_plane2(args)
        print(f"Plane 2: {as_typed(args.native_report)}", file=sys.stderr)

    try:
        with open(args.native_report, encoding='utf-8') as f:
            native_report = json.load(f)
    except FileNotFoundError:
        print(f"Error: native report not found: {args.native_report}", file=sys.stderr)
        return 1
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"Error: {as_typed(args.native_report)} is not valid JSON - {e}", file=sys.stderr)
        return 2

    if not isinstance(native_report, dict) or 'by_element' not in native_report:
        print(
            f"Error: {as_typed(args.native_report)} does not look like a "
            "`bst_native_build_tracer.py run` report (no `by_element` key). "
            "Pass the JSON report that `run` writes, not a raw trace log.",
            file=sys.stderr,
        )
        return 2
    # UX-1138: the same read-time rescoring `analyze` does, so both publish one pinned set.
    plane2_shape.apply_resolved_widths(
        native_report, plane2_shape.resolved_widths(os.path.join(str(args.directory), 'graph.json'))
    )

    def produce() -> str:
        analyzer = _make_analyzer(args)
        result = analyzer.analyze(Path(args.directory))
        from bga.report.json import format_json

        analysis = json.loads(format_json(result))
        # UX-82: the tasks and run context let the join *replay* the
        # observed run with never-read gating edges removed, instead of
        # only reporting each edge separately and leaving the reader to
        # invent the restructuring themselves.
        # UX-100: Plane 3's toll, when a report for the same project is
        # supplied. Without it the merge half of the granularity findings
        # has no input and is silent, which is correct - the toll is the
        # whole basis for calling an element too small.
        cache_logs = None
        if getattr(args, 'cache_logs', None):
            try:
                with open(args.cache_logs, encoding='utf-8') as handle:
                    cache_logs = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                print(
                    f"Warning: --cache-logs {args.cache_logs} could not be read ({exc}); continuing without it",
                    file=sys.stderr,
                )
        joined = correlate(
            analysis,
            native_report,
            tasks=getattr(analyzer, 'normalized_tasks', None),
            run_context=getattr(analyzer, 'run_context', None),
            cache_logs=cache_logs,
            dependencies=getattr(getattr(analyzer, 'graph', None), 'dependencies', None),
        )
        _warn_unjoined(args.native_report, joined)
        from bga.graph.edg import compute_element_durations

        durations = compute_element_durations(getattr(analyzer, 'normalized_tasks', None) or [])
        steps = next_steps.correlate_steps(
            joined,
            str(args.directory),
            durations,
            getattr(analyzer, 'graph', None),
            getattr(analyzer, 'replay_scheduler', None),
        )
        if args.format == 'json':
            # UX-215: stamped, so the document says what it is - the
            # same treatment the other four outputs have had since
            # UX-190, and what makes `bga view` able to serve it.
            return json.dumps(schemas.stamp(next_steps.publish(joined, steps), schemas.CORRELATE), indent=2)
        priced = any(step['id'] == next_steps.PRICE_THE_RESTRUCTURING for step in steps)
        edges = joined['restructuring'][0]['edges'] if priced else []
        return next_steps.appended(format_correlation({**joined, 'priced_edges': edges}), steps)

    return _execute_and_write(args, produce)


def cmd_analyze(args: argparse.Namespace) -> int:
    """
    Execute the analyze command - the full report (Parts 1-39), every
    section together. This is the primary command; the section-specific
    subcommands below (graph/floors/replay/diagnostics/utilisation) are
    thin aliases over the same pipeline (P1-14 hybrid resolution: keep
    `analyze` as the primary command per the current design, and add
    the spec's Part 37 command list as aliases rather than re-deriving
    shared pipeline stages per subcommand).
    """
    return _execute_and_write(args, lambda: _produce_analysis_output(args, section=None))


def cmd_graph(args: argparse.Namespace) -> int:
    """Execute `bga graph RUN` - static dependency graph (Part 5),
    critical path (Part 14.1), and structural metrics (M6) only."""
    return _execute_and_write(args, lambda: _produce_analysis_output(args, section='graph'))


def cmd_floors(args: argparse.Namespace) -> int:
    """Execute `bga floors RUN [--cold] [--allow-partial-cold]` -
    certified/advisory floors (Parts 14-17) only. Matches spec Part
    37.1's own literal examples (`bga floors RUN --cold`)."""
    return _execute_and_write(args, lambda: _produce_analysis_output(args, section='floors'))


def cmd_replay(args: argparse.Namespace) -> int:
    """Execute `bga replay RUN [--heuristic H]` - deterministic replay
    (Part 18) only. Forces replay on regardless of a bare -r/--replay
    flag, since running replay is the whole point of this subcommand."""
    args.replay = True
    return _execute_and_write(args, lambda: _produce_analysis_output(args, section='replay'))


def cmd_sweep(args: argparse.Namespace) -> int:
    """Execute `bga sweep RUN --resource NAME` - capacity sweep (Part
    19). Unlike the other subcommands, this isn't a slice of one
    AnalysisResult - it's a series of replay runs across a capacity
    range, so it has its own producer function rather than sharing
    _produce_analysis_output."""
    return _execute_and_write(args, lambda: _produce_sweep_output(args))


def cmd_utilisation(args: argparse.Namespace) -> int:
    """Execute `bga utilisation RUN` - CPU utilisation accounting (Part
    30, M4) only."""
    return _execute_and_write(args, lambda: _produce_analysis_output(args, section='utilisation'))


def cmd_diagnostics(args: argparse.Namespace) -> int:
    """Execute `bga diagnostics RUN` - advanced diagnostics (Parts
    20-29, M5) only. Forces diagnostics on regardless of a bare
    -d/--diagnostics flag, since running them is the whole point of
    this subcommand."""
    args.diagnostics = True
    return _execute_and_write(args, lambda: _produce_analysis_output(args, section='diagnostics'))


#: UX-1516: `_common.sh`'s `BST_TRACE_JOBSERVER_SUBPOOL` policies; anything else is said and read as `adaptive`.
_SUBPOOL_POLICIES = ('off', 'ceiling', 'widen', 'adaptive')
_GATE_SAYS = {
    'none': 'none named: no controller, the pool alone caps',
    'green': 'green, {age} ms old: an adaptive relay may borrow',
    'missing': 'missing: {path} reads red',
    'red': 'red, {age} ms old: no borrowing',
    'stale': 'stale, {age} ms old (fresh is 750 ms): reads red',
}


def _token_helper(named: Optional[str]) -> tuple:
    """`--helper`, else the capture's `$BGA_TOKEN`, else this tree's `bga-token` built into a temp dir."""
    for path in (named, os.environ.get('BGA_TOKEN')):
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path, None
    from . import scratch
    from .tools_dispatch import _import_tool

    held = scratch.make('bga-doctor-')
    return _import_tool('tools.bst_native_build_tracer').compile_token(held), held


def cmd_jobserver_doctor(args: argparse.Namespace) -> int:
    """`bga jobserver doctor` (UX-1516): `bga-token check` in this environment, inherited fds and all."""
    import subprocess

    from . import scratch as scratch_dirs

    try:
        helper, scratch = _token_helper(args.helper)
    except Exception as exc:  # TraceError from the build: no compiler, or token.c did not build
        print(f"Error: no bga-token helper: {exc}", file=sys.stderr)
        return 2
    try:
        done = subprocess.run(
            [helper, 'check'], close_fds=False, capture_output=True, text=True, errors='backslashreplace'
        )
    except OSError as exc:  # UX-2551: the temp dir it was built in is mounted noexec
        remedy = " Point TMPDIR at a directory on a mount with exec, or pass --helper." if scratch else ""
        print(f"Error: {helper} would not run: {exc.strerror}.{remedy}", file=sys.stderr)
        return 2
    finally:
        if scratch is not None:
            scratch_dirs.remove(scratch)
    fields: dict = {}
    for line in done.stdout.split('\n'):  # check escapes control bytes; a line it did not write is not read
        key, _, rest = line.partition('\t')
        if key in ('auth', 'verdict', 'fifo', 'idle', 'gate') and key not in fields:
            fields[key] = rest.split('\t')
    if done.returncode not in (0, 1) or 'verdict' not in fields:
        print(f"Error: {helper} check gave no verdict (exit {done.returncode}): {done.stderr.strip()}", file=sys.stderr)
        return 2
    return _say_doctor(fields, done.returncode)


def _pool_kind(auth: str) -> str:
    """`UX-3778`: a pair of numbers can be a make's own unnamed pipe, or a FIFO that a capture opened for it."""
    end = auth.partition(',')[0]
    try:
        path = f'/proc/self/fd/{int(end)}' if end.isdigit() else end.removeprefix('fifo:')
        unnamed = os.readlink(path).startswith('pipe:')
    except OSError:
        unnamed = False
    return "one pipe" if unnamed else "one FIFO"


def _say_doctor(fields: dict, code: int) -> int:
    """The doctor's lines, written at once: a stdout that refuses them (ENOSPC) is exit 2, never a verdict."""

    def get(key: str, n: int = 0) -> str:
        return (fields.get(key, []) + [''] * 3)[n]

    width, _, pipe = (os.environ.get('BGA_TOKEN_RELAY') or '').partition('@')  # set by a relay for its make
    trusted = get('verdict') == 'trusted'
    # A make below the relay may mint its own FIFO and inherit the variable: the relay is this auth's only on its pipe.
    width = width if width.isdigit() and pipe and trusted and get('fifo') == pipe else ''
    lines = [f"auth     {get('auth') or '-'}  (the last --jobserver-auth/-fds word of MAKEFLAGS before `--`)"]
    if trusted:
        idle = get('idle')
        said = plural(int(idle), 'token') if idle.isdigit() else f"{idle or '?'} tokens"
        what = f"a relay's pipe {pipe} of width {width}" if width else f"{_pool_kind(get('auth'))} {get('fifo')}"
        lines.append(f"verdict  trusted: {what}, {said} idle in it")
    else:
        lines.append(f"verdict  refused: {get('verdict')} - a wrapped tool runs on its implicit token")
    if width:  # the relay unset the ledger for its subtree: its own rows count these tokens
        lines.append(
            f"capture  under a relay of width {width} (a make's own -j{width}), which writes this subtree's rows"
        )
    if not width and not os.environ.get('BST_TRACE_JOBSERVER_LEDGER'):
        lines.append("capture  not inside one (no BST_TRACE_JOBSERVER_LEDGER): no subpool policy or gate to read")
    else:
        policy = os.environ.get('BST_TRACE_JOBSERVER_SUBPOOL') or 'adaptive'
        known = policy in _SUBPOOL_POLICIES
        said = policy if known else f"adaptive ({policy!r} is none of {'|'.join(_SUBPOOL_POLICIES)})"
        lines.append(f"subpool  {said}  (a make's own -jN, per BST_TRACE_JOBSERVER_SUBPOOL)")
        state = get('gate')
        lines.append(f"gate     {_GATE_SAYS.get(state, state).format(age=get('gate', 2), path=get('gate', 1))}")
    try:
        sys.stdout.write('\n'.join(lines) + '\n')
        sys.stdout.flush()
    except BrokenPipeError:
        raise
    except OSError as exc:
        _stop_writing_to_stdout()
        print(f"Error: the doctor's answer was not written: {exc}", file=sys.stderr)
        return 2
    return code


def cmd_bundle(args: argparse.Namespace) -> int:
    """Execute `bga bundle --export STAMP` / `--load FILE` / `--resolve`
    (`UX-520`, `UX-1064`).

    The capture, not `run/`: the members come from `UX-381`'s layout
    contract, so a member added there travels by existing.
    """
    from . import bundle as bundle_mod

    if args.anonymize and (not args.export or args.no_plane2):
        print(
            "Error: --anonymize goes with --export alone; it ships what each member's treatment says.", file=sys.stderr
        )
        return 2
    try:
        if args.resolve:
            return _bundle_resolve(args)
        if args.load:
            return _bundle_load(args, bundle_mod)
        return _bundle_export(args, bundle_mod)
    except (bundle_mod.BundleError, StoreError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


def _bundle_export(args: argparse.Namespace, bundle_mod) -> int:
    import os

    from . import run_store

    # A stamp, an alias, or a path. `@last` is what a user has in hand
    # right after a capture, and a bare stamp is what `--list` printed.
    token = args.export
    if bundle_mod.is_bundle(token):
        raise bundle_mod.BundleError(f"{token} is a bundle already; --export packs a snapshot")
    if os.path.isdir(token):
        snapshot = run_store.snapshot_at(token)
    else:
        snapshot = run_store.resolve_snapshot(token if run_store.is_alias(token) else "@" + token.lstrip("@"))
    if args.anonymize:
        return _bundle_export_anonymized(args, bundle_mod, snapshot)
    path, manifest = bundle_mod.export(snapshot, args.output, include_plane2=not args.no_plane2)
    counts = bundle_mod.describe(manifest)
    print(f"Wrote {path}")
    print(
        f"  snapshot {manifest['stamp']}: {plural(counts['members'], 'member')}, "
        f"{run_store.human_bytes(counts['bytes'])} before compression"
    )
    if manifest["excluded"]:
        # The switch says what it left out, and the manifest records it,
        # so `--load` can say so on the far machine too.
        print(f"  left out (--no-plane2): {', '.join(manifest['excluded'])}")
    print(f"  load it with: {qty.command_line(['bga', 'bundle', '--load', path])}")
    return 0


def _bundle_export_anonymized(args: argparse.Namespace, bundle_mod, snapshot: str) -> int:
    """`bga bundle --export STAMP --anonymize` (UX-1295): the key and map
    `--resolve` reads, the review shown, nothing written unless approved."""
    from . import anonymize, run_store

    project = run_store.project_root()
    if project is None:
        print(
            "Error: no BuildStream project here to keep the anonymization key in "
            "(no project.conf in this directory or any parent).",
            file=sys.stderr,
        )
        return 2
    key = anonymize.load_or_create_key(project)
    pmap = anonymize.PseudonymMap.for_project(project)
    path, manifest = bundle_mod.export_anonymized(snapshot, key, pmap, args.output, approve=_review_approver())
    counts = bundle_mod.describe(manifest)
    print(f"Wrote {path}")
    print(f"  {plural(counts['members'], 'member')}, {run_store.human_bytes(counts['bytes'])} before compression")
    print(f"  read a reply with: bga bundle --resolve --key-fingerprint {manifest['key_fingerprint']}")
    return 0


def _review_approver():
    """Who approves the review: the person at a terminal, else no one."""
    # an unattended approval is one more branch here, on its own flag
    return _ask_on_the_terminal if sys.stdin.isatty() else _refuse_without_a_terminal


def _ask_on_the_terminal(screen: str) -> bool:
    print(screen)
    try:
        return input("Write this bundle? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _refuse_without_a_terminal(screen: str) -> bool:
    print(screen)
    print("stdin is not a terminal, so no one can approve the review above.", file=sys.stderr)
    return False


def _bundle_load(args: argparse.Namespace, bundle_mod) -> int:
    from . import run_store

    project = run_store.project_root()
    if project is None:
        print(
            "Error: no BuildStream project here to load into (no project.conf in this directory or any parent)."
            + (
                f" It opens without one: {qty.command_line(['bga', 'analyze', args.load])}"
                if bundle_mod.is_bundle(args.load)
                else ""
            ),
            file=sys.stderr,
        )
        return 2
    if os.path.isdir(args.load):
        # UX-900: a tree of bundles, as CI keeps them; all checked before any is written.
        loaded = bundle_mod.load_tree(args.load, project)
        print(f"Loaded {plural(len(loaded), 'bundle')} from {args.load} into {run_store.runs_dir(project)}")
        for _target, manifest in loaded:
            print(f"  {manifest['stamp']}")
        in_place = qty.command_line(['bga', 'snapshot', '--list', '--bundles', args.load])
        print(f"  read them with: bga snapshot --list, or in place: {in_place}")
        return 0
    target, manifest = bundle_mod.load(args.load, project)
    counts = bundle_mod.describe(manifest)
    print(f"Loaded snapshot {manifest['stamp']} into {target}")
    print(f"  {plural(counts['members'], 'member')}, packed by bga {manifest.get('bga_version', 'unknown')}")
    # `.get`, not `[]`: this manifest came off someone else's machine.
    if manifest.get("excluded"):
        print(f"  packed without: {', '.join(manifest['excluded'])} - sections reading those will say they are absent")
    print("  read it with: bga analyze @last")
    return 0


def _bundle_resolve(args: argparse.Namespace) -> int:
    """`bga bundle --resolve` (UX-1064): rewrite pseudonyms read from
    stdin back to their real names, entirely on this machine."""
    from . import anonymize, run_store

    if not args.key_fingerprint:
        print("Error: --resolve requires --key-fingerprint (the bundle's, from its manifest).", file=sys.stderr)
        return 2
    project = run_store.project_root()
    if project is None:
        print(
            "Error: no BuildStream project here to resolve against (no project.conf in this directory or any parent).",
            file=sys.stderr,
        )
        return 2
    key = anonymize.load_or_create_key(project)
    try:
        anonymize.check_fingerprint(key, args.key_fingerprint)
    except anonymize.FingerprintMismatch as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    pmap = anonymize.PseudonymMap.for_project(project)
    resolved, unknown = anonymize.resolve_text(sys.stdin.read(), pmap)
    print(resolved, end="")
    if unknown:
        print(
            f"\nUnresolved pseudonym-shaped tokens ({plural(len(unknown), 'token')}): {', '.join(unknown)}",
            file=sys.stderr,
        )
    return 0


def _add_common_arguments(
    subparser: argparse.ArgumentParser,
    include_replay: bool = False,
    include_diagnostics: bool = False,
    include_cold: bool = False,
    include_brief: bool = False,
) -> None:
    """
    Add the argument set shared by every subcommand (directory, format,
    output, capacity, verbose/quiet/log-file), plus the optional groups
    each hybrid alias needs (P1-14): `--replay`/`--heuristic` for
    `analyze`/`replay`, `--diagnostics` for `analyze`/`diagnostics`,
    `--cold`/`--allow-partial-cold`/`--history-dir` for `analyze`/`floors`
    (the latter matching spec Part 37.1's own literal `bga floors RUN
    --cold` examples).
    """
    subparser.add_argument(
        'directory',
        type=str,
        help='The run: `@last`, a run or snapshot folder, or a bundle file.',
    )
    # UX-187: the long sections are folded in the middle by default. The
    # flags are on every analyze-shaped command because the sections are:
    # `bga graph` renders the critical path too.
    subparser.add_argument(
        '--full-path', action='store_true', help='Print every element of the critical path, not just its two ends.'
    )
    subparser.add_argument(
        '--full-sources', action='store_true', help='Print every shared-source row, not just the widest.'
    )
    # UX-229: the chain behind each claim, on demand. Off by default
    # because the report is a decision and the chain is what a reader
    # asks for after doubting one - the same reason `--diagnostics` is
    # opt-in.
    subparser.add_argument(
        '--explain',
        action='store_true',
        help='Under each claim, print its evidence fields, the rule that fired and the query that deepens it.',
    )

    subparser.add_argument(
        '-f',
        '--format',
        type=str,
        choices=['text', 'json', *(['json-brief'] if include_brief else []), 'csv'],
        default='text',
        help='Output format: text (human-readable), json (machine-readable),'
        + (' json-brief (its conclusions),' if include_brief else '')
        + ' csv (attribution data). Default: text.',
    )

    subparser.add_argument('-o', '--output', type=str, help='Write output to PATH instead of stdout.')

    subparser.add_argument(
        '-c',
        '--capacity',
        type=int,
        default=None,
        metavar='N',
        help='Override system resource capacity (affects LB and replay calculations). Default: auto-detect from run-context.',
    )

    if include_replay:
        subparser.add_argument(
            '-r',
            '--replay',
            action='store_true',
            help='Replay the run under the chosen heuristic for a feasible makespan (T_C). A counterfactual model, not a claim of optimality.',
        )

        subparser.add_argument(
            '--heuristic',
            type=str,
            choices=['lpt', 'spt', 'fifo', 'depth'],
            default='lpt',
            help='Scheduling heuristic for replay. Options: lpt (Longest Processing Time), spt (Shortest Processing Time), fifo (First In First Out), depth (Dependency Depth). Default: lpt.',
        )

    if include_diagnostics:
        subparser.add_argument(
            '--plane2',
            type=str,
            metavar='NATIVE_REPORT.json',
            help='Plane 2 report for this run. A snapshot\'s is found anyway.',
        )
        # UX-329: the way to decline the sibling, so that "not attached"
        # is something a reader can ask for and see, rather than the
        # silent default it used to be.
        subparser.add_argument(
            '--no-plane2', action='store_true', help='Ignore that report, and say the analysis declined it.'
        )
        subparser.add_argument(
            '-d',
            '--diagnostics',
            action='store_true',
            help='Enable advanced diagnostics (blast radius, criticality probability, wall-clock shares). Adds computation time.',
        )

    if include_cold:
        subparser.add_argument(
            '--cold',
            action='store_true',
            help='Enable the advisory cold structural floor (T-infinity,cold). Requires --history-dir to produce anything but "unavailable".',
        )

        subparser.add_argument(
            '--allow-partial-cold',
            action='store_true',
            help='With --cold: publish a partial, low-confidence cold floor when an element on the cold path has no historical duration, rather than none at all.',
        )

        subparser.add_argument(
            '--history-dir',
            action='append',
            default=[],
            metavar='PATH',
            help='Path to a prior run directory to use as cold-floor duration history. Repeatable. Only consulted with --cold.',
        )

    subparser.add_argument('-v', '--verbose', action='store_true', help='Verbose (DEBUG) logging.')

    subparser.add_argument('-q', '--quiet', action='store_true', help='Errors only.')

    subparser.add_argument('--log-file', type=str, default=None, metavar='PATH', help='Also write logs to PATH.')


class _UsageErrorParser(argparse.ArgumentParser):
    """A parser whose usage errors exit `EXIT_GENERAL`, because argparse's
    own 2 is the code the table gives to ingestion failure (`UX-574`)."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(EXIT_GENERAL, f"{self.prog}: error: {message}\n")


class _CommandListHelp(argparse.RawDescriptionHelpFormatter):
    """`UX-3311`: argparse's own list of commands is left out; the epilog prints it by what each needs."""

    def _iter_indented_subactions(self, action):
        return iter(())


class _CompactSubParser(_UsageErrorParser):
    """A subparser that inherits the compact help layout without every
    `add_parser` call having to remember to pass it (`UX-158`)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("formatter_class", CompactHelp)
        super().__init__(*args, **kwargs)

    def format_help(self) -> str:
        named = self.prog.split()[1:3]
        said = f"{needs.line(*named)}\n{super().format_help()}"
        return f"{said}\n{ends}\n" if (ends := needs.settings(*named)) else said


def _start_here() -> str:
    from .tools_dispatch import START_HERE

    return START_HERE


def _snapshot_completer(prefix, parsed_args, **_kwargs):
    """`@last`, `@prev`, and this project's own snapshot stamps.

    The completion the feedback actually named: *"it will greatly
    improve UX on commands like bga cache-trend"*, where the argument is
    a run and the useful answers are the aliases plus what the store
    holds. Best-effort by construction - a completer that raises leaves
    the user with a dead TAB, so anything unreadable answers nothing.
    """
    try:
        from . import run_store

        project = run_store.project_root()
        if project is None:
            return [alias for alias in ("@last", "@prev") if alias.startswith(prefix)]
        # `os.path.basename` via `Path`: this module does not import
        # `os`, and reaching for it here failed silently inside the
        # broad `except` below - the exact dead-TAB-with-no-explanation
        # this completer's own docstring warns about.
        stamps = ["@" + Path(snapshot).name for snapshot in run_store.list_runs(project)]
        return [candidate for candidate in ["@last", "@prev"] + stamps if candidate.startswith(prefix)]
    except Exception:
        return []


def _element_completer(prefix, parsed_args, **_kwargs):
    """Element names, for `bga blast`, from the project's own files."""
    try:
        from .tools_dispatch import _import_tool

        discover_element_names = _import_tool("tools.bst_native_build_tracer").discover_element_names

        project = getattr(parsed_args, "project", None)
        if project is None:
            from . import run_store

            project = run_store.project_root()
        if project is None:
            return []
        return [name for name in discover_element_names(project) if name.startswith(prefix)]
    except Exception:
        return []


def _attach_run_completers(parser) -> None:
    """Give every run-shaped argument the `@`-alias completer.

    Driven off `_RUN_DIRECTORY_ARGS`/`_RUN_DIRECTORY_LIST_ARGS`/
    `_PLANE2_ARGS` - the same three lists `_resolve_run_aliases` uses -
    so an argument that learns to take an alias gets completion for it
    without a second edit, and the two cannot disagree about which
    arguments those are.
    """
    completable = set(_RUN_DIRECTORY_ARGS) | set(_RUN_DIRECTORY_LIST_ARGS) | set(_PLANE2_ARGS) | {"run"}
    for action in parser._actions:
        if getattr(action, "choices", None) and hasattr(action.choices, "keys"):
            for subparser in action.choices.values():
                if subparser is not None:
                    _attach_run_completers(subparser)
        elif action.dest in completable:
            action.completer = _snapshot_completer
        elif action.dest == "target":
            # `bga blast TARGET` - a url, a path or an element name. The
            # first two have no source of truth to complete from; the
            # third does.
            action.completer = _element_completer


def _command_completer(prefix, parsed_args, **_kwargs):
    """Every name `bga` dispatches: subcommands *and* the aliases.

    The `UX-67` aliases are not argparse subparsers - registering them
    would import every tool to build the parser, on every `bga analyze`,
    which is the cost that design deliberately avoids. So completion
    reads `TOOL_ALIASES` directly and offers both sets, because a user
    types `bga wrap` exactly as often as `bga analyze` and a completion
    that omitted half the tool would be worse than none.
    """
    try:
        return [name for name in _command_names(create_parser()) if name.startswith(prefix)]
    except Exception:
        return []


def _command_names(parser) -> list[str]:
    from .tools_dispatch import TOOL_ALIASES

    names = set(TOOL_ALIASES)
    for action in parser._actions:
        if getattr(action, "choices", None) and hasattr(action.choices, "keys"):
            names |= set(action.choices)
    return sorted(names)


def _refuse_unknown_command(parser, argv: list) -> None:
    """UX-3702: argparse's own refusal lists the native subparsers alone, so `snapshot` was missing from it."""
    if not argv or argv[0].startswith("-") or argv[0] in (names := _command_names(parser)):
        return
    names = [name for name in names if name not in needs.RENAMED]
    near = [f"`bga {name}`" for name in difflib.get_close_matches(argv[0], names, n=2)]
    meant = f" Did you mean {' or '.join(near)}?" if near else ""
    parser.error(
        f"no command {argv[0]!r}.{meant}\nCommands: {', '.join(names)}\n`bga --help` says what each one answers and needs."
    )


def _add_analyze_subcommand(subparsers) -> None:
    # analyze - primary command, full report (every section)
    analyze_parser = subparsers.add_parser(
        'analyze',
        usage='bga analyze [options] RUN_DIR',
        help='Full analysis report.',
        description='Analyze a directory containing BuildStream run artifacts (run-context/v9, graph/v9, trace/v9) and report every section.',
    )
    _add_common_arguments(
        analyze_parser, include_replay=True, include_diagnostics=True, include_cold=True, include_brief=True
    )
    analyze_parser.add_argument(
        '--reader',
        choices=[uid for uid, _role, _label, _question in READERS],
        help='Print only what this run says to one reader, their biggest lever first.',
    )
    analyze_parser.set_defaults(func=cmd_analyze)


def _add_graph_subcommand(subparsers) -> None:
    # graph - static dependency graph + critical path + structural metrics
    graph_parser = subparsers.add_parser(
        'graph',
        help='Dependency graph, critical path, structural metrics.',
        description='Report the static dependency graph, critical path, and structural metrics.',
    )
    _add_common_arguments(graph_parser)
    graph_parser.add_argument(
        '--by-kind',
        action='store_true',
        help='Also show per-kind aggregate stats (count, total and average\n'
        'observed duration), grouped by BuildStream element kind.',
    )
    graph_parser.set_defaults(func=cmd_graph)


def _add_floors_subcommand(subparsers) -> None:
    # floors - certified/advisory floors, matches spec's `bga floors RUN --cold` examples
    floors_parser = subparsers.add_parser(
        'floors',
        help='Certified and advisory floors only.',
        # UX-220: what a floor *is* comes from the schema, so `--help`
        # and the report cannot end up explaining it two ways.
        description='Report certified/advisory floors. ' + schemas.description(schemas.ANALYZE, 'floors'),
    )
    _add_common_arguments(floors_parser, include_cold=True)
    floors_parser.set_defaults(func=cmd_floors)


def _add_replay_subcommand(subparsers) -> None:
    # replay - deterministic replay makespan (T_C)
    replay_parser = subparsers.add_parser(
        'replay',
        help='Replay makespan (T_C) only.',
        description='Run the deterministic replay scheduler and report T_C/model slack only.',
    )
    _add_common_arguments(replay_parser, include_replay=True)
    replay_parser.set_defaults(func=cmd_replay)


def _add_sweep_subcommand(subparsers) -> None:
    # sweep - capacity sweep (Part 19)
    sweep_parser = subparsers.add_parser(
        'sweep',
        help='Capacity sweep for one resource.',
        description='Sweep capacity for one resource across a range and report predicted T_C, normalized improvement, and the knee point.',
    )
    sweep_parser.add_argument(
        'directory', type=str, help='The run: `@last`, a run or snapshot folder, or a bundle file.'
    )
    sweep_parser.add_argument(
        '--plane2',
        type=str,
        metavar='NATIVE_REPORT.json',
        help='Plane 2 report for this same run: the knee line then says how\n'
        'many cores were measured busy, not just how many were asked for.',
    )
    sweep_parser.add_argument(
        '--resource',
        type=str,
        default='PROCESS',
        help='Resource to sweep (e.g. PROCESS, DOWNLOAD, UPLOAD). Default: PROCESS.',
    )
    sweep_parser.add_argument(
        '--min-capacity', type=int, default=1, metavar='N', help='Minimum capacity to test. Default: 1.'
    )
    sweep_parser.add_argument(
        '--max-capacity',
        type=int,
        default=None,
        metavar='N',
        help='Maximum capacity to test. Default: number of tasks.',
    )
    sweep_parser.add_argument(
        '--step', type=int, default=1, metavar='N', help='Increment between tested capacities. Default: 1.'
    )
    sweep_parser.add_argument(
        '--calibration-dir',
        action='append',
        default=[],
        metavar='PATH',
        help='A run directory captured at a different value of the swept\n'
        'resource, for duration calibration. Repeatable; 2+ enables\n'
        'interpolation.',
    )
    sweep_parser.add_argument(
        '-f',
        '--format',
        type=str,
        choices=['text', 'json'],
        default='text',
        help='Output format: text (human-readable), json (machine-readable). Default: text.',
    )
    sweep_parser.add_argument('-o', '--output', type=str, help='Write output to PATH instead of stdout.')
    sweep_parser.add_argument(
        '-c',
        '--capacity',
        type=int,
        default=None,
        metavar='N',
        help='Override system resource capacity for resources not being swept. Default: auto-detect from run-context.',
    )
    sweep_parser.add_argument('-v', '--verbose', action='store_true', help='Verbose (DEBUG) logging.')
    sweep_parser.add_argument('-q', '--quiet', action='store_true', help='Errors only.')
    sweep_parser.add_argument('--log-file', type=str, default=None, metavar='PATH', help='Also write logs to PATH.')
    sweep_parser.set_defaults(func=cmd_sweep)


def _add_utilisation_subcommand(subparsers) -> None:
    # utilisation - CPU utilisation accounting
    utilisation_parser = subparsers.add_parser(
        'utilisation',
        help='CPU utilisation accounting only.',
        description='Report CPU utilisation accounting only.',
    )
    _add_common_arguments(utilisation_parser)
    utilisation_parser.set_defaults(func=cmd_utilisation)


def _add_diagnostics_subcommand(subparsers) -> None:
    # diagnostics - advanced diagnostics
    diagnostics_parser = subparsers.add_parser(
        'diagnostics',
        help='Advanced diagnostics only.',
        description='Report advanced diagnostics only.',
    )
    _add_common_arguments(diagnostics_parser)
    diagnostics_parser.set_defaults(func=cmd_diagnostics)


def _add_correlate_subcommand(subparsers) -> None:
    # compare - run-to-run comparison (UX-01, non-spec additive command)
    correlate_parser = subparsers.add_parser(
        'correlate',
        help="Join a Plane 1 run with a Plane 2 native trace report and say what to fix",
        description='Join this run\'s whole-project analysis with a native (Plane 2) trace report '
        'of the same build, on element UID. Answers what neither plane can alone: '
        'whether the elements dominating the critical path are genuinely compute-bound '
        'or just badly parallelized.',
    )
    # `directory` (Plane 1) comes from _add_common_arguments; only the
    # Plane 2 artifact is specific to this command.
    _add_common_arguments(correlate_parser)
    # UX-88: `correlate` inherits `-f csv` from the shared argument set
    # and had no csv renderer, so it accepted the flag and silently
    # printed text. Narrowed to what it can actually produce - a
    # rejected flag is a better answer than a format that is not the one
    # asked for. (`analyze`'s csv, which is an attribution table, has no
    # meaning for a two-plane join.)
    correlate_parser.set_defaults(format='text')
    for action in correlate_parser._actions:
        if action.dest == 'format':
            action.choices = ['text', 'json']
            action.help = (
                'Output format: text (human-readable), json (machine-readable). '
                'Default: text. No csv - the join has no tabular form.'
            )
    correlate_parser.add_argument(
        '--cache-logs',
        default=None,
        metavar='PATH',
        help="A Plane 3 report (`bga cache-logs --format json`) for the same\n"
        "             project, supplying the per-element sandbox tax.",
    )
    correlate_parser.add_argument(
        'native_report',
        type=str,
        nargs='?',
        default=None,
        help='Path to the JSON report written by `bga capture run` (Plane 2).',
    )
    correlate_parser.set_defaults(func=cmd_correlate)


def _add_blast_subcommand(subparsers) -> None:
    blast_parser = subparsers.add_parser(
        'blast',
        help="What rebuilds if I touch this repository, path or element?",
        description='Answer the blast-radius question from whichever end you have '
        'it: a git url (every element sourcing that repository - the '
        'monorepo case, where one ref decides them all), a file or '
        'directory (the elements whose `local` sources stage it), or an '
        'element name (what a change to it rebuilds). Reports the direct '
        'elements, the closure split into kinds that build and kinds '
        'that assemble, and the measured cost from the named run. '
        'A question, not a gate: exits 0 on any answer, and 2 on a name it cannot find.',
    )
    blast_parser.add_argument(
        'target',
        metavar='TARGET',
        help='A git url, a path in the project, or an element name. Resolved in\n'
        'that order, and the answer says which reading it used.',
    )
    blast_parser.add_argument(
        'run',
        nargs='?',
        default='@last',
        metavar='RUN',
        help='The run to measure against; `@last` by default, same alias grammar\nas every other command.',
    )
    blast_parser.add_argument(
        '--project',
        default=None,
        metavar='PATH',
        help='The project a relative path is resolved against. Defaults to the\nenclosing BuildStream project.',
    )
    blast_parser.add_argument(
        '--no-cost',
        action='store_true',
        help='Skip the measured rebuild time. The rest of the answer comes from\n'
        'the graph and the source inventory alone, which on a large project\n'
        'is the difference between a lookup and a full analysis. With no\n'
        'snapshot yet, it reads the project instead: `bst show`, or the\n'
        '.bst files (an upper bound) where `bst` is not installed.',
    )
    blast_parser.add_argument(
        '--target',
        dest='bst_target',
        action='append',
        default=None,
        metavar='ELEMENT',
        help='With --no-cost and no snapshot: the element to read the project\'s\n'
        'graph from (repeatable). Defaults to the project\'s `defaults: targets`,\n'
        'or every element when it declares none.',
    )
    blast_parser.add_argument(
        '-f',
        '--format',
        choices=['text', 'json'],
        default='text',
        help='Output format: text (human-readable), json (machine-readable).',
    )
    blast_parser.add_argument(
        '-o',
        '--output',
        default=None,
        help='Write output to PATH instead of stdout.',
    )
    blast_parser.set_defaults(func=cmd_blast)


def _add_churn_subcommand(subparsers) -> None:
    churn_parser = subparsers.add_parser(
        'churn',
        help="How often does each element's key change? (git log)",
        description="Replay the project's git log over today's graph, read from the .bst files: per commit the "
        "elements it re-keyed, per element how often. No build and no `bst`. With --diff, one change set's "
        're-keyed elements on stdout, one per line, of tracked files only. With --run, what the changes cost. '
        'An upper bound per file.',
    )
    churn_parser.add_argument(
        'project', nargs='?', metavar='PROJECT', help='The project directory; the enclosing one by default.'
    )
    window = churn_parser.add_mutually_exclusive_group()
    window.add_argument('--since', metavar='DATE|REV', help='Where the history starts. Default: 365 days before HEAD.')
    window.add_argument(
        '--diff', metavar='RANGE|-', help='A `git diff` range, or `-` to read changed paths from stdin.'
    )
    churn_parser.add_argument(
        '--target',
        dest='bst_target',
        action='append',
        metavar='ELEMENT',
        help="Count only this element and what it depends on. Repeatable.\nDefault: the project's `defaults: targets`, else every element.",
    )
    churn_parser.add_argument(
        '--option', nargs=2, action='append', metavar=('NAME', 'VALUE'), help='A project option, as `bst` takes it.'
    )
    churn_parser.add_argument(
        '--run',
        metavar='RUN',
        help="Price the window's re-keyed builds with RUN's build times. `@last` is PROJECT's.",
    )
    churn_parser.add_argument('-f', '--format', choices=['text', 'json'], default='text', help='text or json.')
    churn_parser.add_argument('-o', '--output', metavar='PATH', help='Write output to PATH instead of stdout.')
    churn_parser.set_defaults(func=cmd_churn)


def _at_least_zero(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = float('nan')
    if not 0 <= value <= 1e9:  # a NaN is neither
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds")
    return value


def _a_share(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = float('nan')
    if not 0 <= value <= 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a share from 0 to 1")
    return value


def _more_than_zero(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = float('nan')
    if not 1e-6 <= value <= 1e6:
        raise argparse.ArgumentTypeError(f"{text!r} is not a weight from 0.000001 to 1000000")
    return value


class _MoveCost(argparse.Action):
    """`--cost MOVE WEIGHT`, repeatable."""

    def __call__(self, parser, namespace, values, option_string=None):
        from bga.moves import MOVES

        move, weight = [str(value) for value in values or ()]
        if move not in MOVES:
            parser.error(f"argument --cost: {move!r} is no move: {', '.join(MOVES)}")
        try:
            pair = (move, _more_than_zero(weight))
        except argparse.ArgumentTypeError as error:
            parser.error(f"argument --cost: {error}")
        setattr(namespace, self.dest, [*(getattr(namespace, self.dest) or []), pair])


def _add_moves_subcommand(subparsers) -> None:
    moves_parser = subparsers.add_parser(
        'moves',
        help='Which change to the graph would save most rebuilds?',
        description="Rank the changes to a project's graph by the rebuilds they would have spared over the git log: "
        'ties to cut, unread dependencies to drop, headers to split off, unchanged outputs to stop at, compiles to '
        'reuse. Each pick is made on paper and the rest priced again. No build and no `bst`.',
    )
    moves_parser.add_argument(
        'project', nargs='?', metavar='PROJECT', help='The project directory; the enclosing one by default.'
    )
    moves_parser.add_argument(
        '--since', metavar='DATE|REV', help='Where the history starts. Default: 365 days before HEAD.'
    )
    moves_parser.add_argument(
        '--target',
        dest='bst_target',
        action='append',
        metavar='ELEMENT',
        help='Count only this element and what it depends on. Repeatable. Default: as `bga churn`.',
    )
    moves_parser.add_argument(
        '--option', nargs=2, action='append', metavar=('NAME', 'VALUE'), help='A project option, as `bst` takes it.'
    )
    moves_parser.add_argument(
        '--run',
        metavar='RUN',
        help="A capture: rank by its build times, and read what it opened. `@last` is PROJECT's.",
    )
    moves_parser.add_argument(
        '--pair',
        nargs=2,
        metavar=('BASELINE', 'CANDIDATE'),
        help='Two captures around a change, as `bga cutoff` takes them: which outputs came out unchanged.',
    )
    moves_parser.add_argument(
        '--by', choices=['time', 'builds'], help='What to rank by. Default: time where --run measured any, else builds.'
    )
    moves_parser.add_argument(
        '--interface-rate',
        type=_a_share,
        default=0.0,
        metavar='SHARE',
        help="The share of an element's changes that touch its interface too. Default: 0, the most a split saves.",
    )
    moves_parser.add_argument(
        '--full-builds',
        type=_at_least_zero,
        default=0.0,
        metavar='N',
        help='Count the critical path of N full builds in the window too. Default: 0.',
    )
    moves_parser.add_argument(
        '--cost',
        nargs=2,
        action=_MoveCost,
        metavar=('MOVE', 'WEIGHT'),
        help='What a decouple, prune, split, cutoff or recc costs beside the others. Repeatable. Default: 1 each.',
    )
    moves_parser.add_argument(
        '--floor',
        type=_a_share,
        default=0.01,
        metavar='SHARE',
        help="Take no move whose gain over cost is under this share of the window's cost. Default: 0.01.",
    )
    moves_parser.add_argument('-f', '--format', choices=['text', 'json'], default='text', help='text or json.')
    moves_parser.add_argument('-o', '--output', metavar='PATH', help='Write output to PATH instead of stdout.')
    moves_parser.set_defaults(func=cmd_moves)


def _add_interface_churn_subcommand(subparsers) -> None:
    interface_parser = subparsers.add_parser(
        'interface-churn',
        help="How often do a source repository's headers change?",
        description="How often a source repository's interface files change, by commit and by release tag, and which "
        'change at every release: version stamps. Reads history and no file content.',
    )
    interface_parser.add_argument('repository', metavar='REPOSITORY', help='A clone of the source repository.')
    interface_parser.add_argument('range', metavar='START..END', help='The history to read. END is HEAD when left out.')
    interface_parser.add_argument(
        'globs', nargs='+', metavar='GLOB', help="Interface files, from the top: 'include/uapi/**'. Quote it."
    )
    interface_parser.add_argument(
        '--release-tags', metavar='GLOB', help="Which tags are releases, as 'v*'. Default: every tag."
    )
    interface_parser.add_argument('-f', '--format', choices=['text', 'json'], default='text', help='text or json.')
    interface_parser.add_argument('-o', '--output', metavar='PATH', help='Write output to PATH instead of stdout.')
    interface_parser.set_defaults(func=cmd_interface_churn)


def _add_whatif_subcommand(subparsers) -> None:
    whatif_parser = subparsers.add_parser(
        'whatif',
        help="What would the build drop to if I fixed these?",
        description='Project the build for chosen fixes: one longest-path recompute with each --element zeroed, '
        'never a sum of their savings; or a replay without each --drop-edge, pruning what only it pulled in. '
        'Over this run\'s measured durations - an upper bound, not a forecast. A question: exits 0, or 2 '
        'when nothing is asked, or an element or an edge asked about is not in the run.',
    )
    whatif_parser.add_argument(
        'run', nargs='?', default='@last', metavar='RUN', help='The run to project over; `@last` by default.'
    )
    whatif_parser.add_argument(
        '--element', action='append', default=[], metavar='UID', help='An element to treat as fixed. Repeatable.'
    )
    whatif_parser.add_argument(
        '--drop-edge',
        action='append',
        nargs=2,
        metavar=('PRED', 'SUCC'),
        help='Replay without this dependency edge, pruning what only it pulled in. Repeatable.',
    )
    whatif_parser.add_argument(
        '--left',
        action='append',
        default=[],
        type=work_kinds.asked,
        metavar='KIND=SHARE',
        help='Replay with this share, 0 to 1, of a kind of work left, in each --element, or in every element where none is '
        f'named: {", ".join(work_kinds.NAMES)}. Repeatable. Reads the programs a two-plane capture timed.',
    )
    whatif_parser.add_argument(
        '--split',
        metavar='UID',
        help='Split this element into its interface and the rest: which consumers move, and what a change rebuilds. '
        'Reads the classes of opened files, so capture with --trace-opens.',
    )
    whatif_parser.add_argument(
        '--interface-duration',
        type=_at_least_zero,
        metavar='SECONDS',
        help='With --split: how long the interface element builds. Default: 1.',
    )
    whatif_parser.add_argument(
        '--interface-rate',
        type=_a_share,
        metavar='SHARE',
        help="With --split: the share of the element's changes that touch its interface too, 0 to 1. Default: 1.",
    )
    whatif_parser.add_argument(
        '--interface-runtime-dep',
        action='append',
        default=[],
        metavar='UID',
        help='With --split: an element the interface needs at run time. Repeatable.',
    )
    whatif_parser.add_argument(
        '-f',
        '--format',
        choices=['text', 'json'],
        default='text',
        help='Output format: text (human-readable), json (machine-readable).',
    )
    whatif_parser.add_argument(
        '-o',
        '--output',
        default=None,
        help='Write output to PATH instead of stdout.',
    )
    whatif_parser.set_defaults(func=cmd_whatif)


def _add_junction_cost_subcommand(subparsers) -> None:
    # UX-1327: `variant-cost` is the name; `junction-cost`, its old one, is an alias kept out of the listing.
    for name, listed in (('variant-cost', True), ('junction-cost', False)):
        help_kwargs = {'help': "N variants or one junctioned invocation? (was junction-cost)"} if listed else {}
        junction_parser = subparsers.add_parser(
            name,
            description=('' if listed else 'An alias of `bga variant-cost`, its old name. ')
            + 'Price N separate builds of one type under different '
            'variants against one junctioned invocation: elements shared by '
            'cache key, the pipeline paid N times, the union floor and a '
            'lower bound on one invocation. A projection with its assumptions '
            'stated; refusals are answers, so it always exits 0.',
            **help_kwargs,
        )
        junction_parser.add_argument('run_dirs', nargs='+', metavar='RUN', help='A run of one variant. Two or more.')
        junction_parser.add_argument(
            '-f',
            '--format',
            choices=['text', 'json'],
            default='text',
            help='Output format: text (human-readable), json (machine-readable).',
        )
        junction_parser.add_argument(
            '-o',
            '--output',
            default=None,
            help='Write output to PATH instead of stdout.',
        )
        junction_parser.set_defaults(func=cmd_junction_cost)


def _add_cutoff_subcommand(subparsers) -> None:
    cutoff_parser = subparsers.add_parser(
        'cutoff',
        help='Which rebuilds changed nothing, and what did they cost?',
        description='Which re-keyed elements came out byte-identical between two builds, and the build time an '
        'early cutoff there would have saved above them. A refusal is an answer, so it exits 0.',
    )
    cutoff_parser.add_argument('baseline', nargs='?', default='@prev', help='The build before. Default: @prev.')
    cutoff_parser.add_argument('candidate', nargs='?', default='@last', help='The build after. Default: @last.')
    cutoff_parser.add_argument('-f', '--format', choices=['text', 'json'], default='text', help='Default: text.')
    cutoff_parser.add_argument('-o', '--output', default=None, help='Write output to PATH instead of stdout.')
    cutoff_parser.set_defaults(func=cmd_cutoff)


def _add_cache_trend_subcommand(subparsers) -> None:
    cache_trend_parser = subparsers.add_parser(
        'cache-trend',
        help="Is the cache getting worse? A series of runs, not a pair",
        description='Read a chronological series of run directories and report the '
        'cache reading of each - hit ratio, transfer seconds, churn '
        'against its predecessor - plus a finding when the newest run '
        'leaves the band its trailing window describes. '
        'In CI the '
        'series comes from `bga baseline`. The noise model is the one '
        '`bga compare --baseline-run` uses; there is deliberately not a '
        'second one.',
    )
    cache_trend_parser.add_argument(
        'run_dirs',
        nargs='+',
        metavar='RUN',
        help='Run directories, oldest first. Order is the caller\'s to know:\n'
        'nothing in a run records which build came before it.',
    )
    cache_trend_parser.add_argument(
        '-f',
        '--format',
        choices=['text', 'json'],
        default='text',
        help='Output format: text (human-readable), json (machine-readable).',
    )
    cache_trend_parser.add_argument(
        '-o',
        '--output',
        default=None,
        help='Write output to PATH instead of stdout.',
    )
    cache_trend_parser.set_defaults(func=cmd_cache_trend)


def _add_release_trend_subcommand(subparsers) -> None:
    trend_parser = subparsers.add_parser(
        'release-trend',
        help="Which release made our builds dearer, and in what?",
        description='What each release costs to build, and which elements moved since the release before. A release is '
        'the name a capture was taken with: BGA_RELEASE=27.1.0. Compared are the last finished builds of each, of '
        'one build type, on one machine.',
    )
    trend_parser.add_argument(
        '--type',
        metavar='TYPE',
        help='The build type to compare, as BGA_BUILD_TYPE declared it. Take one that builds the same thing each '
        'time, as night. Without it: the types the store holds.',
    )
    trend_parser.add_argument(
        '--bundles', metavar='DIR', help="Read a tree of bundles in place of the project's store."
    )
    trend_parser.add_argument('-f', '--format', choices=['text', 'json'], default='text', help='text or json.')
    trend_parser.add_argument('-o', '--output', metavar='PATH', help='Write output to PATH instead of stdout.')
    trend_parser.set_defaults(func=cmd_release_trend)


def cmd_pilot_results(args: argparse.Namespace) -> int:
    """Execute `bga pilot-results [DIR ...]` (UX-4240): what the pilot kit's two files say. A question: an answer exits 0."""
    from .pilot_results import Unreadable, read, render

    try:
        pilot = read(args.folders)
    except Unreadable as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(render(pilot) + "\n")
    return 0


def _add_pilot_results_subcommand(subparsers) -> None:
    pilot_parser = subparsers.add_parser(
        'pilot-results',
        help="What did the pilot's weeks show, and can it be enforced?",
        description='For each class of build: how many were judged and how many would have failed, what the capture '
        'cost against uncaptured builds, and whether the class has the history to enforce. Read from the builds.tsv '
        'and verdicts.tsv that ci/bga-pilot.sh keeps, of any version of the kit.',
    )
    pilot_parser.add_argument(
        'folders',
        nargs='*',
        default=['bga-pilot-kept'],
        metavar='DIR',
        help="The kit's PILOT_KEEP_DIR, or a folder of downloaded bga-pilot-lines artifacts; a line that several "
        'hold counts once. Default: bga-pilot-kept.',
    )
    pilot_parser.set_defaults(func=cmd_pilot_results)


def _add_compare_subcommand(subparsers) -> None:
    compare_parser = subparsers.add_parser(
        'compare',
        usage='bga compare [options] BASELINE CANDIDATE',
        help='Compare two runs and report a verdict.',
        description='Compare a baseline run against a candidate run: signed deltas in certified floors, '
        'efficiency score, and attribution, plus an improved/regressed/no-significant-change '
        'verdict gated on confidence and graph comparability.',
    )
    compare_parser.add_argument(
        'baseline',
        type=str,
        help='The run before: `@prev`, a run or snapshot folder, or a bundle file. '
        f'`{FROM_CLASS}`: the newest earlier run that finished, of the candidate\'s own class, kind and host.',
    )
    compare_parser.add_argument(
        'candidate', type=str, help='The run after: `@last`, a run or snapshot folder, or a bundle file.'
    )
    compare_parser.add_argument(
        '-f',
        '--format',
        type=str,
        choices=['text', 'json', 'ci-comment'],
        default='text',
        help='Output format. Default: text.',
    )
    compare_parser.add_argument(
        '--native-report',
        type=str,
        default=None,
        metavar='PATH',
        help='Candidate Plane 2 report (adds unused-dependency detail).',
    )
    compare_parser.add_argument('-o', '--output', type=str, help='Write output to PATH instead of stdout.')
    compare_parser.add_argument(
        '-c', '--capacity', type=int, default=None, metavar='N', help='Override resource capacity for both runs.'
    )
    compare_parser.add_argument(
        '--fail-on-inefficient-additions', action='store_true', help='CI gate: fail on inefficiently added work.'
    )
    compare_parser.add_argument(
        '--max-addition-stretch',
        type=float,
        default=DEFAULT_MAX_ADDITION_STRETCH,
        metavar='RATIO',
        help='Threshold for the addition gate.',
    )
    compare_parser.add_argument(
        '--allow-mismatch', action='store_true', help='Compare even if the runs are not comparable.'
    )
    compare_parser.add_argument(
        '--allow-cross-host',
        action='store_true',
        help='Let the CI gates judge runs measured on different '
        'machines. For a farm of uniform runners, opted into once.',
    )
    compare_parser.add_argument(
        '--discount-shift',
        choices=shift_rule.MODES,
        help='What to take out of the total before judging it. proven (the default): what '
        'elements with the same cache key in both runs moved, which the change did not reach. always: the '
        'shift the slowest elements share, for a change that you know is local. never: nothing, for a '
        'flag or a toolchain. The regression gate follows proven unasked, the others when passed.',
    )
    compare_parser.add_argument(
        '--blend',
        action='store_true',
        help='Let the CI gates judge runs declaring '
        'different build types or variants. The same word `bga '
        'snapshot --aggregate` already uses for taking a mixed claim '
        'yourself.',
    )
    compare_parser.add_argument('-v', '--verbose', action='store_true', help='Verbose (DEBUG) logging.')
    compare_parser.add_argument('-q', '--quiet', action='store_true', help='Errors only.')
    compare_parser.add_argument('--log-file', type=str, default=None, metavar='PATH', help='Also write logs to PATH.')
    compare_parser.add_argument(
        '--fail-on-regression',
        action='store_true',
        help=f'CI gate: exit {EXIT_CODE_REGRESSION} if slower than the machine explains.',
    )
    compare_parser.add_argument(
        '--fail-on-efficiency-regression',
        action='store_true',
        help=f'CI gate: exit {EXIT_CODE_EFFICIENCY_REGRESSION} if less efficient.',
    )
    compare_parser.add_argument(
        '--max-efficiency-drop',
        type=float,
        default=None,
        metavar='PP',
        help='Occupancy drop allowed, in percentage points.',
    )
    compare_parser.add_argument(
        '--min-efficiency',
        type=float,
        default=None,
        metavar='RATIO',
        help=f'CI gate: exit {EXIT_CODE_EFFICIENCY_REGRESSION} below RATIO occupancy.',
    )
    compare_parser.add_argument(
        '--require-efficiency-signal',
        action='store_true',
        help=f'Exit {EXIT_CODE_SIGNAL_UNAVAILABLE} if the signal is missing.',
    )
    compare_parser.add_argument(
        '--baseline-run', action='append', metavar='PATH', help='Extra baseline run; repeat to form a noise band.'
    )
    compare_parser.add_argument(
        '--band-k', type=float, default=DEFAULT_BAND_K, metavar='K', help='Noise-band width, in scaled-MAD units.'
    )
    compare_parser.add_argument(
        '--band-from-class',
        nargs='?',
        type=int,
        default=None,
        const=DEFAULT_BAND_WINDOW,
        metavar='N',
        help=f'Band from the last N (default {DEFAULT_BAND_WINDOW}) store runs '
        f'of the candidate\'s own class; exit {EXIT_CODE_BAND_UNAVAILABLE} '
        f'below {MIN_BASELINE_RUNS}.',
    )
    compare_parser.add_argument(
        '--elements-from-class',
        nargs='?',
        type=int,
        default=None,
        const=by_element.DEFAULT_WINDOW,
        metavar='N',
        help=f'Judge each built element by its own times in the last N (default {by_element.DEFAULT_WINDOW}) runs of '
        f'the class, on any machine: for reviews, which build only what they changed. The total is then judged only '
        f'beside runs that built the same elements. Needs {by_element.MIN_BUILDS} runs.',
    )
    compare_parser.add_argument(
        '--bundles',
        default=None,
        metavar='DIR',
        help='With --band-from-class, --elements-from-class or `@class`, select from the bundles '
        'kept under DIR, read through a temporary store deleted on exit.',
    )
    # UX-104 item 2: a memory *note*, not a gate. Two flags rather than
    # one because the envelope is a fact about a run and the two runs are
    # independent captures - inferring the baseline's Plane 2 report from
    # the candidate's would be comparing a run against itself.
    compare_parser.add_argument(
        '--baseline-plane2', default=None, metavar='PATH', help='Baseline Plane 2 report (adds memory detail).'
    )
    compare_parser.add_argument(
        '--candidate-plane2',
        default=None,
        metavar='PATH',
        help='The candidate run\'s Plane 2 report. See --baseline-plane2.',
    )
    compare_parser.add_argument(
        '--reanalyse', action='store_true', help='Analyze both runs, never reading a published analyze.json.'
    )
    compare_parser.add_argument(
        '--fail-on-low-confidence', action='store_true', help=f'CI gate: exit {EXIT_CODE_REGRESSION} on low confidence.'
    )
    compare_parser.add_argument(
        '--regression-threshold',
        type=float,
        default=None,
        metavar='PCT',
        help='Percentage-point threshold for --fail-on-regression (default: the\n'
        'same 1%% significance rule the verdict uses; '
        f'{by_element.CPU_LIMIT_PCT:g}%% of CPU time, or {by_element.LIMIT_PCT:g}%% by the clock, with --elements-from-class).',
    )
    compare_parser.set_defaults(func=cmd_compare)


def _add_bundle_subcommand(subparsers) -> None:
    # UX-520: the capture as one file. Not `run/` - half of what a
    # reader needs sits beside it, and `UX-381`'s layout says which half.
    # UX-1064: `--resolve` is a fourth mode, not a new command - it
    # never carries anything off this machine, so it stays beside the
    # switches that already read and write a project's own store.
    bundle_parser = subparsers.add_parser(
        'bundle',
        usage='bga bundle --export STAMP [--anonymize] [-o FILE] | --load FILE|DIR | --resolve --key-fingerprint FP',
        help='Pack a capture into one file, load one, or resolve pseudonyms.',
        description='Pack one snapshot\'s whole capture - the run directory and the '
        'Plane 2 report, raw trace, host samples and analysis beside it - '
        'into a single archive to carry to another machine, and load one '
        'back into this project\'s store under its own stamp. Each member '
        'carries its contract version, so a bundle from a newer bga is '
        'refused rather than half-read. --anonymize replaces every name with '
        'a pseudonym and asks before writing; --resolve rewrites pseudonyms '
        'read from stdin back to real names, entirely on this machine.',
    )
    bundle_group = bundle_parser.add_mutually_exclusive_group(required=True)
    bundle_group.add_argument('--export', metavar='STAMP', help='Snapshot to pack: a stamp, @last/@prev, or a path.')
    bundle_group.add_argument(
        '--load',
        metavar='FILE|DIR',
        help='Bundle to unpack into this project\'s store, or a directory\ntree of them: all or none.',
    )
    bundle_group.add_argument(
        '--resolve', action='store_true', help='Rewrite pseudonyms read from stdin back to real names.'
    )
    bundle_parser.add_argument(
        '-o',
        '--output',
        metavar='FILE',
        default=None,
        help='Where to write the bundle. Default: <stamp>.bga-bundle.tar.gz.',
    )
    bundle_parser.add_argument(
        '--no-plane2',
        action='store_true',
        help='Leave the Plane 2 capture out. Says what it omitted, and\nthe manifest records it so --load says so too.',
    )
    bundle_parser.add_argument(
        '--anonymize',
        action='store_true',
        help='With --export: every name pseudonymized under this project\'s\nkey, the review shown, then y/N; refused with no terminal.',
    )
    bundle_parser.add_argument(
        '--key-fingerprint',
        metavar='FP',
        default=None,
        help='With --resolve: the bundle\'s key fingerprint (from its\nmanifest); refused on mismatch.',
    )
    bundle_parser.set_defaults(func=cmd_bundle)


def _add_jobserver_subcommand(subparsers) -> None:
    jobserver_parser = subparsers.add_parser('jobserver', help='Why does a pool not reach a tool? (doctor)')
    actions = jobserver_parser.add_subparsers(dest='jobserver_command', metavar='ACTION', required=True)
    doctor = actions.add_parser(
        'doctor',
        help='Run the wrappers\' trust check here and name the first that fails.',
        description='Run `bga-token check` in this environment, inherited fds included: the auth the '
        'wrappers read from MAKEFLAGS, the first check it fails or `trusted`, and inside a capture '
        'the subpool policy and the memory gate. Takes no token. Exit 0 trusted, 1 refused. '
        'Before a first capture, `bga doctor PROJECT --jobserver` reads the project instead.',
    )
    doctor.add_argument('--helper', metavar='PATH', help='The bga-token to run. Default: $BGA_TOKEN, else built.')
    doctor.set_defaults(func=cmd_jobserver_doctor)


# UX-695: subcommand order, walked by `create_parser`. One function
# per subcommand keeps a single argument change to a single diff hunk.
_SUBCOMMAND_BUILDERS = [
    _add_analyze_subcommand,
    _add_graph_subcommand,
    _add_floors_subcommand,
    _add_replay_subcommand,
    _add_sweep_subcommand,
    _add_utilisation_subcommand,
    _add_diagnostics_subcommand,
    _add_correlate_subcommand,
    _add_blast_subcommand,
    _add_churn_subcommand,
    _add_moves_subcommand,
    _add_interface_churn_subcommand,
    _add_whatif_subcommand,
    _add_junction_cost_subcommand,
    _add_cutoff_subcommand,
    _add_cache_trend_subcommand,
    _add_release_trend_subcommand,
    _add_pilot_results_subcommand,
    _add_compare_subcommand,
    _add_bundle_subcommand,
    _add_jobserver_subcommand,
]


def create_parser() -> argparse.ArgumentParser:
    """
    Create the argument parser with full inline documentation.

    Implements the full spec Part 37 command list as a hybrid (P1-14):
    `analyze` remains the primary command (full report, every section),
    and `graph`/`floors`/`replay`/`sweep`/`utilisation`/`diagnostics` are
    thin aliases sharing the same pipeline - each restricts output to
    its own section rather than re-deriving shared pipeline stages
    (ingestion, normalization, graph construction) per subcommand.

    Returns:
        Configured ArgumentParser instance
    """
    parser = _UsageErrorParser(
        prog='bga',
        description=_start_here()
        + '\nBuildStream Build Efficiency Analyzer - Analyze build traces for efficiency metrics',
        formatter_class=_CommandListHelp,
    )

    parser.add_argument(
        '--version', action='version', version=f'%(prog)s {__version__}', help='Show program version and exit'
    )

    subparsers = parser.add_subparsers(
        dest='command',
        metavar='COMMAND',
        help='One of the commands below, listed by what each needs.',
        parser_class=_CompactSubParser,
    )
    # UX-191: completion offers the aliases too - see
    # `_command_completer`. Attached rather than registered, so the
    # parser stays exactly as cheap to build as it was.
    subparsers.completer = _command_completer

    for _builder in _SUBCOMMAND_BUILDERS:
        _builder(subparsers)
    # UX-67: the aliases are listed here rather than registered, because registering them would
    # import every tool to build the parser - on every `bga analyze`.
    listed = {action.dest: action.help or '' for action in subparsers._choices_actions}
    from .tools_dispatch import format_tool_help

    parser.epilog = (
        f"{needs.asks()}\n{format_tool_help(listed)}\n"
        f"What each needs opens its --help; --schema prints its JSON's shape; tools/ names also run alone "
        f"(`python3 -m MODULE`). Guide, with examples:\n"
        f"{needs.DOCS}guides/cli.md"
    )

    for name, subparser in subparsers.choices.items():
        if name in _SCHEMA_BY_COMMAND:
            for action in subparser._actions:
                if '--format' in action.option_strings:
                    action.help = f"{action.help} `--schema` alone prints its shape."
    # UX-191: after every subparser exists, so the walk sees all of them.
    _attach_run_completers(parser)
    return parser


# UX-126: every positional that names a run directory, so `@last` and
# `@prev` work in all of them rather than in the two the store's author
# happened to think of. Attributes rather than commands, because that is
# what the resolution actually depends on - a new command that reuses
# `directory` gets aliases for free, and one that invents a new name
# does not silently half-work.
_RUN_DIRECTORY_ARGS = ('directory', 'baseline', 'candidate')
_RUN_DIRECTORY_LIST_ARGS = ('run_dirs', 'baseline_run', 'calibration_dir', 'history_dir')

# UX-134: the store holds both halves of a capture, so both halves take
# its names. Kept as a separate tuple because they resolve to a
# different file inside the same snapshot, not because they are a
# different kind of argument.
_PLANE2_ARGS = ('native_report', 'plane2', 'baseline_plane2', 'candidate_plane2')


def _resolve_run_aliases(args: argparse.Namespace) -> Optional[str]:
    """Turn snapshot aliases into paths, in place; the refusal's sentence, or `None`.

    Anything that is not an alias passes through untouched, so an
    explicit path means exactly what it meant before the store existed -
    including a directory that really is called `@last`, which is a path
    the store's grammar deliberately still reaches (`run_store._ALIAS`).
    """
    members: dict[str, str] = {
        **dict.fromkeys(_RUN_DIRECTORY_ARGS + _RUN_DIRECTORY_LIST_ARGS, run_store.RUN_SUBDIR),
        **dict.fromkeys(_PLANE2_ARGS, run_store.PLANE2_NAME),
    }
    return run_store.resolve_arguments(args, members)


# UX-190: which command publishes which output schema.
_SCHEMA_BY_COMMAND = {
    "analyze": schemas.ANALYZE,
    "graph": schemas.ANALYZE,
    "floors": schemas.ANALYZE,
    "replay": schemas.ANALYZE,
    "utilisation": schemas.ANALYZE,
    "diagnostics": schemas.ANALYZE,
    "compare": schemas.COMPARE,
    "blast": schemas.BLAST,
    "churn": schemas.CHURN,
    # UX-215: the join has emitted this JSON since UX-51 and answered
    # "correlate produces no versioned JSON output" when asked what
    # shape it was.
    "correlate": schemas.CORRELATE,
    # UX-328: the same defect, three more times. Each of these prints a
    # document with a `schema:` id in it and answered "produces no
    # versioned JSON output" when asked which - a refusal the tool's own
    # output falsifies two lines later. `UX-190`'s rule did not grow a
    # new exception; three emitters were added without being enrolled,
    # which is why the guard over this table is structural now rather
    # than a second list somebody has to remember.
    # UX-3703: no command of its own; any of them may print it.
    "refusal": schemas.REFUSAL,
    "whatif": schemas.WHATIF,
    "variant-cost": schemas.JUNCTION_COST,
    "junction-cost": schemas.JUNCTION_COST,
    "cutoff": schemas.CUTOFF,
    "moves": schemas.MOVES,
    "interface-churn": schemas.INTERFACE_CHURN,
    "release-trend": schemas.RELEASE_TREND,
    # UX-339: and the capacity sweep, which is `R5`'s command and was
    # the one printed document a consumer could not version-check.
    "sweep": schemas.SWEEP,
}

#: Commands whose JSON carries **no** `schema:` id, with what they emit
#: instead. `--schema` refuses for these and says so, rather than
#: naming a shape the document does not have.
#:
#: Empty since `UX-339`. It held `sweep` for one round: `UX-328` found
#: `bga sweep --schema` printing `analyze/v2` for a document with
#: **none** of that contract's four required keys, de-enrolled it so
#: the tool said what was true, and filed the contract the document
#: wanted. `sweep/v1` landed and it moved to `_SCHEMA_BY_COMMAND`.
#:
#: Kept rather than deleted: the *next* command to print an
#: unversioned document has somewhere honest to be declared while its
#: contract is written, and `UX-328`'s guard reads this to hold the
#: absence.
_EMITS_NO_CONTRACT = {}

#: Commands whose *flag* decides the contract. `bga snapshot` is one
#: command and two documents (`UX-234` added the second), so a single
#: command -> id mapping cannot answer it. First match wins, and the
#: order is the order the flags are declared.
_SCHEMA_BY_FLAG = {
    "snapshot": (
        ("--aggregate", schemas.STORE_AGGREGATE),
        # `UX-613`: three documents now, and the model is the
        # one whose flag carries a value.
        ("--capacity", schemas.CAPACITY_MODEL),
        ("--list", schemas.STORE),
    ),
}


def _checkout_root(start: Path) -> Optional[Path]:
    """Walk up from `start` for a checkout of *this* repository (UX-728).

    Marker: `bga/__init__.py` beside a `pyproject.toml` naming project
    "bga" - a couple of stats per directory, no subprocess, so it does
    not shell out on every startup the way `git rev-parse` would.
    """
    for candidate in (start, *start.parents):
        if not (candidate / "bga" / "__init__.py").is_file():
            continue
        pyproject = candidate / "pyproject.toml"
        try:
            text = pyproject.read_text()
        except OSError:
            continue
        if 'name = "bga"' in text:
            return candidate
    return None


def _maybe_warn_wrong_checkout() -> None:
    """UX-728: warn only when cwd and the imported `bga` disagree.

    Both must resolve to a checkout of this repository first - an
    unrelated directory, or a system/venv install run from anywhere,
    must see nothing.
    """
    cwd_root = _checkout_root(Path.cwd().resolve())
    if cwd_root is None:
        return
    import_root = Path(__file__).resolve().parent.parent
    if import_root == cwd_root:
        return
    print(
        f"bga: imported from {import_root}, but the working directory is "
        f"inside a different checkout of this repository at {cwd_root} - "
        "commands may run against the wrong copy.",
        file=sys.stderr,
    )


def _maybe_complete() -> None:
    """Hand the parser to `argcomplete`, when the shell asked for it.

    Costs one failed import when completion is not installed, and
    nothing at all when the shell hook is not active: `argcomplete`
    returns immediately unless `_ARGCOMPLETE` is in the environment.
    """
    try:
        import argcomplete
    except ImportError:
        return
    argcomplete.autocomplete(create_parser())


def _capture_builders(wrapped_cmd: list) -> Optional[int]:
    """The `--builders N` BuildStream's own argv, inside `bga capture
    run ... -- bst build --builders N ...`'s trailing command - `None`
    when it named none, which `auto` below then reads as "unknown"."""
    for i, tok in enumerate(wrapped_cmd):
        if tok == '--builders' and i + 1 < len(wrapped_cmd):
            try:
                return int(wrapped_cmd[i + 1])
            except ValueError:
                return None
        if tok.startswith('--builders='):
            try:
                return int(tok.split('=', 1)[1])
            except ValueError:
                return None
    return None


def resolve_jobserver_ceiling(
    value: str,
    wrapped_cmd: list,
    cpu_count: Optional[int] = None,
    patched: bool = False,
) -> tuple[Optional[str], Optional[int], Optional[int]]:
    """`bga capture --jobserver auto|N|off` (UX-851) -> `(mode, ceiling,
    seed)`, the tracer's own `--jobserver N` never sees `auto`/`off`.

    UX-858: the ceiling is the pool's *capacity*, not its opening seed -
    `auto` sizes it to the host's cores, floor and all, so a pool can
    always grow to fill the machine. The seed - what the FIFO opens
    holding - is `cores - builders`, or `cores - 1` when `--builders`
    was not named, floored at 0 and capped at `ceiling - 1` (never the
    full ceiling, `PoolController`'s own invariant); with 16 builders on
    16 cores that floors at 0 rather than stalling the ceiling itself at
    1, and `--builders 0` caps at `ceiling - 1` rather than filling the
    FIFO to capacity. This changes the no-`--builders` case: on 4 cores
    the ceiling was 3 seeded 2 before UX-858, is 4 seeded 3 now - a lone
    element now runs 4 jobs on 4 cores, not 3 (examples/11's README).
    `cpu_count` is a parameter (default `usable_cpus()`) so this is
    testable against a fake host rather than the real one.

    UX-2211: `patched` (`--bst-patch`) seeds `auto` at `cores - 1` whatever
    `--builders` says, since the builders' tokens come from the vault.
    """
    if value == 'off':
        return 'off', None, None
    if value == 'auto':
        from .tools_dispatch import _import_tool

        cores = cpu_count if cpu_count is not None else _import_tool('tools.bst_native_build_tracer').usable_cpus()
        builders = _capture_builders(wrapped_cmd)
        headroom = builders if builders is not None and not patched else 1
        return 'auto', cores, min(cores - 1, max(0, cores - headroom))
    try:
        ceiling = int(value)
    except ValueError:
        return None, None, None
    # UX-1465: zero or negative is passed through for the tracer's own parser to refuse (exit 2).
    return ('n', ceiling, max(0, ceiling - 1)) if ceiling > 0 else (None, None, None)


def set_jobserver_mode_env(mode: Optional[str]) -> None:
    """The one place `BGA_JOBSERVER_MODE` is set (UX-856): `None`/absent
    reads as `off`, so a stale value from an earlier in-process call
    cannot claim a mode this capture never ran. Shared by
    `_translate_capture_jobserver` and `tools/bga_snapshot.py`'s
    `take_snapshot`, the two callers that resolve a mode in-process
    before the tracer's `main()` reads it back for `run-context.json`.
    """
    os.environ['BGA_JOBSERVER_MODE'] = mode or 'off'
    os.environ.pop(JOBSERVER_SEED_TYPED_ENV, None)


#: UX-1283: set when the user typed `--jobserver-seed`, so the tracer leaves it unclamped under `auto`.
JOBSERVER_SEED_TYPED_ENV = 'BGA_JOBSERVER_SEED_TYPED'


def _mark_typed_seed(tracer_args: list) -> None:
    """UX-1283: `JOBSERVER_SEED_TYPED_ENV` when `tracer_args` carry a hand-typed `--jobserver-seed`."""
    if any(tok == '--jobserver-seed' or tok.startswith('--jobserver-seed=') for tok in tracer_args):
        os.environ[JOBSERVER_SEED_TYPED_ENV] = '1'


def _jobserver_argv_tokens(mode: Optional[str], ceiling: Optional[int], seed: Optional[int], eq: bool) -> list:
    """UX-858: the `--jobserver`/`--jobserver-seed` tokens a resolved
    mode translates to - `[]` for `off`, `=`-joined when `eq` (the
    `--jobserver=N` spelling). Split out of `_translate_capture_jobserver`
    to keep its own branch count where `dev_baseline.py --check` had it."""
    if mode == 'off':
        return []
    if eq:
        tokens = [f'--jobserver={ceiling}']
        if seed is not None:
            tokens.append(f'--jobserver-seed={seed}')
        return tokens
    tokens = ['--jobserver', str(ceiling)]
    if seed is not None:
        tokens.extend(['--jobserver-seed', str(seed)])
    return tokens


def _bst_patched(tracer_args: list) -> bool:
    """UX-2211: `--bst-patch` among the tracer's own tokens."""
    return any(tok == '--bst-patch' or tok.startswith('--bst-patch=') for tok in tracer_args)


def _model_cores(tracer_args: list) -> Optional[int]:
    """UX-2273: the `cores` of a hidden `--model-manifest PATH`, or `None` (absent or unreadable: the tracer refuses)."""
    path = None
    for i, tok in enumerate(tracer_args):
        if tok == '--model-manifest' and i + 1 < len(tracer_args):
            path = tracer_args[i + 1]
        elif tok.startswith('--model-manifest='):
            path = tok.split('=', 1)[1]
    if path is None:
        return None
    try:
        with open(path, encoding='utf-8') as handle:
            cores = json.load(handle).get('cores')
    except (OSError, ValueError, AttributeError):
        return None
    return cores if isinstance(cores, int) and not isinstance(cores, bool) and cores > 0 else None


def _model_manifest_arity(tok: str) -> int:
    """UX-2273: 2 for a `--model-manifest` token that takes the next one, 1 for `--model-manifest=PATH`, else 0."""
    if tok == '--model-manifest':
        return 2
    return 1 if tok.startswith('--model-manifest=') else 0


def _translate_capture_jobserver(argv: list) -> list:
    """Rewrite `bga capture run ... --jobserver auto|N|off ...` into the
    tracer's own vocabulary (UX-851): an int `--jobserver N`, or no flag
    at all. `tools/bst_native_build_tracer.py`'s `--jobserver` (UX-679)
    and the sibling `--jobserver-auth` (UX-841, merged separately) stay
    untouched - this only ever rewrites the value `bga` itself hands it.

    A value this cannot resolve (not `off`, `auto`, or an integer) is
    passed through unchanged, so the tracer's own argparse reports it -
    two error messages for one bad flag would be worse than one.

    Also sets `BGA_JOBSERVER_MODE` in this process's own environment
    when a mode resolves - `dispatch()` calls the tracer's `main()`
    in-process, never a subprocess, so this is the only channel that
    survives to the point the tracer writes `run-context.json`; the
    tracer has no CLI of its own to parse for the distinction between
    `auto` and an explicit `N` once `bga` has already resolved both to
    the same `--jobserver <int>`.
    """
    if len(argv) < 2 or argv[0] != 'capture' or argv[1] != 'run':
        return argv
    # Absent means off - a stale value from an earlier call in the same
    # process must not name a mode this capture never ran.
    set_jobserver_mode_env('off')
    rest = argv[2:]
    if '--' in rest:
        split = rest.index('--')
        tracer_args, wrapped_cmd = rest[:split], rest[split + 1 :]
        has_sep = True
    else:
        tracer_args, wrapped_cmd = rest, []
        has_sep = False
    out = []
    i = 0
    patched = _bst_patched(tracer_args)
    cores = _model_cores(tracer_args)  # UX-2273: the manifest's N stands in for the host's
    typed_capacity = any(t == '--jobserver-capacity' or t.startswith('--jobserver-capacity=') for t in tracer_args)
    while i < len(tracer_args):
        tok = tracer_args[i]
        if tok == '--jobserver' and i + 1 < len(tracer_args):
            mode, ceiling, seed = resolve_jobserver_ceiling(
                tracer_args[i + 1], wrapped_cmd, cpu_count=cores, patched=patched
            )
            if mode is None:
                out.extend([tok, tracer_args[i + 1]])
            else:
                set_jobserver_mode_env(mode)
                out.extend(_jobserver_argv_tokens(mode, ceiling, seed, eq=False))
            i += 2
            continue
        if tok.startswith('--jobserver='):
            mode, ceiling, seed = resolve_jobserver_ceiling(
                tok.split('=', 1)[1], wrapped_cmd, cpu_count=cores, patched=patched
            )
            if mode is None:
                out.append(tok)
            else:
                set_jobserver_mode_env(mode)
                out.extend(_jobserver_argv_tokens(mode, ceiling, seed, eq=True))
            i += 1
            continue
        out.append(tok)
        i += 1
        arity = _model_manifest_arity(tok)
        if arity and cores and not typed_capacity:
            if arity == 2 and i < len(tracer_args):
                out.append(tracer_args[i])
                i += 1
            out.extend(['--jobserver-capacity', str(cores)])  # UX-2273: N, beside the manifest: before the positionals
    _mark_typed_seed(tracer_args)
    new_rest = out + (['--'] + wrapped_cmd if has_sep else [])
    return argv[:2] + new_rest


#: The shim's `_AUTH_OVERRIDE_STYLES`; a guard holds the two equal.
AUTH_OVERRIDE_STYLES = frozenset({'fd', 'fifo', 'off', 'flto'})


def _auth_override_groups(value: str) -> str:
    """One `--jobserver-auth-override` value -> `;`-joined groups; an `@PATH` word is read as a file (UX-1312).

    File lines are `style:glob[,glob ...]` (globs comma- or whitespace-separated); blank lines
    and `#` comments are skipped; a bad style or a missing file exits 2, naming file and line.
    """
    groups = []
    # A whole value naming a file is one path, so a path may hold spaces.
    words = [value] if value.startswith('@') and os.path.isfile(value[1:]) else value.split()
    for word in words:
        if not word.startswith('@'):
            groups.append(word)
            continue
        path = word[1:]
        try:
            with open(path, encoding='utf-8') as handle:
                lines = handle.read().splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            print(f'bga: error: --jobserver-auth-override: cannot read {path}: {exc}', file=sys.stderr)
            raise SystemExit(2) from exc
        for number, line in enumerate(lines, 1):
            line = line.split('#', 1)[0].strip()
            if not line:
                continue
            style, _, rest = line.partition(':')
            style = style.strip()
            globs = [g for g in re.split(r'[,\s]+', rest) if g]
            if style not in AUTH_OVERRIDE_STYLES or not globs:
                print(
                    f'bga: error: --jobserver-auth-override: {path}:{number}: expected '
                    f'{"|".join(sorted(AUTH_OVERRIDE_STYLES))}:GLOB[,GLOB], got {line!r}',
                    file=sys.stderr,
                )
                raise SystemExit(2)
            groups.append(f'{style}:{",".join(globs)}')
    return ';'.join(groups)


def _translate_capture_jobserver_auth_override(argv: list) -> list:
    """`bga capture run ... --jobserver-auth-override 'fd:<glob>[,<glob>]
    fifo:<glob> off:<glob>' ...` (UX-879; `@PATH` words read a file, UX-1312) -> `BST_TRACE_JOBSERVER_AUTH_MAP`
    in this process's own environment, and the flag stripped from argv -
    the tracer's own argparse never sees it. Repeatable (each occurrence's
    groups join into the one map, `;`-separated) or one value with
    space-separated groups, since a shell hands a quoted string through
    as a single argv token either way.

    Always resolves (or clears) the env var on every `capture run`, the
    same stale-value discipline `set_jobserver_mode_env` documents for
    `BGA_JOBSERVER_MODE` - a prior in-process call's map must not survive
    into a capture that named none.
    """
    if len(argv) < 2 or argv[0] != 'capture' or argv[1] != 'run':
        return argv
    rest = argv[2:]
    if '--' in rest:
        split = rest.index('--')
        tracer_args, wrapped_cmd = rest[:split], rest[split + 1 :]
        has_sep = True
    else:
        tracer_args, wrapped_cmd = rest, []
        has_sep = False
    out = []
    groups = []
    i = 0
    while i < len(tracer_args):
        tok = tracer_args[i]
        if tok == '--jobserver-auth-override' and i + 1 < len(tracer_args):
            groups.append(_auth_override_groups(tracer_args[i + 1]))
            i += 2
            continue
        if tok.startswith('--jobserver-auth-override='):
            groups.append(_auth_override_groups(tok.split('=', 1)[1]))
            i += 1
            continue
        out.append(tok)
        i += 1
    if groups:
        os.environ['BST_TRACE_JOBSERVER_AUTH_MAP'] = ';'.join(groups)
    else:
        os.environ.pop('BST_TRACE_JOBSERVER_AUTH_MAP', None)
    new_rest = out + (['--'] + wrapped_cmd if has_sep else [])
    return argv[:2] + new_rest


def _translate_capture_lto_cap(argv: list) -> list:
    """`bga capture run ... --lto-cap N ...` (UX-880) -> `BST_TRACE_LTO_CAP`
    in this process's own environment, the flag stripped from argv - the
    same channel `--jobserver-auth-override` uses, the tracer's own
    argparse never seeing either. Last occurrence wins; absent clears a
    stale value, the same discipline as the sibling translation above.
    """
    if len(argv) < 2 or argv[0] != 'capture' or argv[1] != 'run':
        return argv
    rest = argv[2:]
    if '--' in rest:
        split = rest.index('--')
        tracer_args, wrapped_cmd = rest[:split], rest[split + 1 :]
        has_sep = True
    else:
        tracer_args, wrapped_cmd = rest, []
        has_sep = False
    out = []
    value = None
    i = 0
    while i < len(tracer_args):
        tok = tracer_args[i]
        if tok == '--lto-cap' and i + 1 < len(tracer_args):
            value = tracer_args[i + 1]
            i += 2
            continue
        if tok.startswith('--lto-cap='):
            value = tok.split('=', 1)[1]
            i += 1
            continue
        out.append(tok)
        i += 1
    if value:
        os.environ['BST_TRACE_LTO_CAP'] = value
    else:
        os.environ.pop('BST_TRACE_LTO_CAP', None)
    new_rest = out + (['--'] + wrapped_cmd if has_sep else [])
    return argv[:2] + new_rest


def _translate_capture_wrapper_dir(argv: list) -> list:
    """`bga capture run ... --wrapper-dir PATH [--wrapper-dir-mode
    augment|replace] ...` (UX-881) -> `BST_TRACE_WRAPPER_DIR_OVERRIDE` /
    `BST_TRACE_WRAPPER_MODE` in this process's own environment, both
    flags stripped from argv - the same channel `--lto-cap` uses.
    `docs/guides/wrapper-contract.md` states what the directory must
    satisfy. Last occurrence of either wins; absent clears a stale
    value, the same discipline as the sibling translations above.
    """
    if len(argv) < 2 or argv[0] != 'capture' or argv[1] != 'run':
        return argv
    rest = argv[2:]
    if '--' in rest:
        split = rest.index('--')
        tracer_args, wrapped_cmd = rest[:split], rest[split + 1 :]
        has_sep = True
    else:
        tracer_args, wrapped_cmd = rest, []
        has_sep = False
    out = []
    wrapper_dir = None
    wrapper_mode = None
    i = 0
    while i < len(tracer_args):
        tok = tracer_args[i]
        if tok == '--wrapper-dir' and i + 1 < len(tracer_args):
            wrapper_dir = tracer_args[i + 1]
            i += 2
            continue
        if tok.startswith('--wrapper-dir='):
            wrapper_dir = tok.split('=', 1)[1]
            i += 1
            continue
        if tok == '--wrapper-dir-mode' and i + 1 < len(tracer_args):
            wrapper_mode = tracer_args[i + 1]
            i += 2
            continue
        if tok.startswith('--wrapper-dir-mode='):
            wrapper_mode = tok.split('=', 1)[1]
            i += 1
            continue
        out.append(tok)
        i += 1
    if wrapper_dir:
        os.environ['BST_TRACE_WRAPPER_DIR_OVERRIDE'] = wrapper_dir
    else:
        os.environ.pop('BST_TRACE_WRAPPER_DIR_OVERRIDE', None)
    if wrapper_mode:
        os.environ['BST_TRACE_WRAPPER_MODE'] = wrapper_mode
    else:
        os.environ.pop('BST_TRACE_WRAPPER_MODE', None)
    new_rest = out + (['--'] + wrapped_cmd if has_sep else [])
    return argv[:2] + new_rest


def apply_capture_env_flags(tokens: list) -> list:
    """UX-1302: set or clear the env the per-element translators own, from `tokens` as `capture run` takes them; returns the rest."""
    argv = ['capture', 'run', *tokens]
    for translate in (
        _translate_capture_jobserver_auth_override,
        _translate_capture_lto_cap,
        _translate_capture_wrapper_dir,
    ):
        argv = translate(argv)
    return argv[2:]


#: UX-1301: the flags the `_translate_capture_*` functions strip before the tracer's argparse, so its `--help` cannot list them.
CAPTURE_RUN_BGA_FLAGS = {
    '--jobserver-auth-override': "'STYLE:GLOB ...' | @PATH  per-element fd|fifo|off|flto, repeatable; @PATH: one group per line",
    '--lto-cap': 'N  the flto shim\'s static -flto=N (default nproc)',
    '--wrapper-dir': 'PATH  an operator\'s own wrapper directory',
    '--wrapper-dir-mode': 'augment|replace  ahead of the shipped shims, or instead',
    '--bst-patch': "jobserver  run pip BuildStream through bga's patch; needs --jobserver",
}


def _asks_capture_run_help(argv: list) -> bool:
    """`bga capture run ... --help`, the flag before any `--`."""
    if argv[:2] != ['capture', 'run']:
        return False
    rest = argv[2:]
    tracer_args = rest[: rest.index('--')] if '--' in rest else rest
    return '--help' in tracer_args or '-h' in tracer_args


def capture_run_epilog() -> str:
    """The lines `bga capture run --help` appends after the tracer's own."""
    lines = ["\nbga's own flags, resolved before the tracer parses:"]
    lines += [f'  {flag} {text}' for flag, text in CAPTURE_RUN_BGA_FLAGS.items()]
    return '\n'.join([*lines, '', needs.settings('capture', 'run') or ''])


def _maybe_print_schema(argv: list) -> Optional[int]:
    """`bga <command> --schema` -> the JSON Schema of its output, exit 0.

    Returns None when this invocation is not a schema request, so the
    normal parse runs.
    """
    if "--schema" not in argv:
        return None
    command = next((arg for arg in argv if not arg.startswith("-")), None)
    name = _schema_for(command, argv)
    if name is None:
        return _refuse_schema(command, argv)
    print(json.dumps(schemas.schema(name), indent=2))
    return 0


def _schema_for(command, argv) -> Optional[str]:
    """The contract `bga <command> [flags] --schema` should print.

    `UX-328`: the flag first, because a command that emits two
    documents emits the one its flags select - answering `bga snapshot
    --aggregate --schema` with `store/v1` would be a confident wrong
    answer rather than a missing one.
    """
    for flag, name in _SCHEMA_BY_FLAG.get(command, ()):
        if flag in argv:
            return name
    if command in _SCHEMA_BY_FLAG:
        # The command is enrolled but no flag selected a document. Its
        # bare form writes a run directory rather than printing JSON, so
        # there is no id to give - and saying which flags have one is
        # the whole of what a reader needs here.
        return None
    return _SCHEMA_BY_COMMAND.get(command)


def _refuse_schema(command, argv) -> int:
    """Say what `--schema` can answer, and what was asked instead."""
    answerable = sorted(_SCHEMA_BY_COMMAND)
    for name, pairs in _SCHEMA_BY_FLAG.items():
        answerable += [f"{name} {flag}" for flag, _ in pairs]
    lines = [f"Error: `--schema` is available on {', '.join(sorted(answerable))}."]
    if command in _SCHEMA_BY_FLAG:
        offered = ", ".join(f"`--{f.lstrip('-')}`" for f, _ in _SCHEMA_BY_FLAG[command])
        lines.append(
            f"  `bga {command}` prints a document only with {offered}; "
            f"without one it writes a run directory and prints a report."
        )
    elif command and contracts.CONTRACT_ID.match(command):
        # UX-328: `bga --schema analyze/v2` is the form `docs/README.md`
        # promised and this tool never had. Saying "analyze/v2 produces
        # no versioned JSON output" about a *contract id* is the same
        # class of false refusal this item was filed for, one level up.
        owner = _command_emitting(command)
        lines.append(
            f"  `{command}` is a contract id, not a command. "
            + (
                f"Ask the command that emits it: `bga {owner} --schema`."
                if owner
                else "It is written into a run directory rather than printed, so no command prints its contract."
            )
        )
    elif command in _EMITS_NO_CONTRACT:
        lines.append(
            f"  `bga {command} --format json` prints "
            f"{_EMITS_NO_CONTRACT[command]}, and that document carries no "
            f"schema id yet - so there is no contract to print."
        )
    else:
        lines.append(f"  {command or 'no command'} produces no versioned JSON output.")
    print("\n".join(lines), file=sys.stderr)
    return 2


def _command_emitting(contract: str) -> Optional[str]:
    """Which `--schema` invocation prints `contract`, if any."""
    for command, name in sorted(_SCHEMA_BY_COMMAND.items()):
        if name == contract:
            return command
    for command, pairs in sorted(_SCHEMA_BY_FLAG.items()):
        for flag, name in pairs:
            if name == contract:
                return f"{command} {flag}"
    return None


def _stop_writing_to_stdout(stream=None) -> None:
    """Point stdout's (or `stream`'s) descriptor at /dev/null after a broken pipe.

    UX-575: catching the error is not the whole handler - every later
    write raises again, including the interpreter's own flush at exit,
    which prints "Exception ignored" to a stderr the contract says is
    untouched. A no-op when stdout has no descriptor (a StringIO under
    test).
    """
    try:
        fd = (stream or sys.stdout).fileno()
    except (AttributeError, ValueError, OSError):
        return
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, fd)
    os.close(devnull)


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point for the bga CLI; returns the exit code.

    UX-575: the one place a broken stdout pipe is answered - the reader
    chose to stop reading, so that is exit 0 and a silent stderr, not a
    traceback. The explicit flush is the handler's other half: stdout is
    block-buffered on a pipe, so a short output raises nothing until the
    interpreter flushes at exit, which is past every `except` in this
    process and costs exit 120 plus "Exception ignored" on stderr.
    """
    try:
        try:
            asked = sys.argv[1:] if argv is None else argv
            code = refusal.run(asked, lambda: _run(argv), _stop_writing_to_stdout)
        finally:
            # In the `finally` because argparse's own SystemExit (--help,
            # --version) leaves by the same door and owes the same flush.
            sys.stdout.flush()
        return code
    except BrokenPipeError:
        _stop_writing_to_stdout()
        return EXIT_OK


def _run(argv: Optional[list[str]] = None) -> int:
    """The CLI body main() wraps: completion, --schema, tools, argparse."""
    # UX-67: one entry point for the whole workflow. Checked before
    # argparse, because a tool's own arguments are its business - `bga
    # extract . build.log run/ --format wrapped` must reach
    # `bst_extract_run` untouched, and letting this parser see them first
    # would mean teaching it every tool's flags.
    raw_argv = list(sys.argv[1:] if argv is None else argv)

    # UX-728: a track's worktree and the editable install it shadows are
    # both checkouts of this repo but not the same one - say so on stderr
    # before anything else runs.
    _maybe_warn_wrong_checkout()

    # UX-190: `--schema` answers about the *shape* of an output, not
    # about a run, so it is checked before argparse insists on the run
    # directory the command would otherwise need - and before the alias
    # dispatch below, which would hand `bga doctor --schema` to a tool
    # that has never heard of the flag. A pre-parse hook rather than a
    # `nargs="?"` positional, because weakening three commands' argument
    # checking to add one switch is the wrong trade.
    # UX-191: shell completion for the argparse program as it stands, via
    # `argcomplete`. Inert without the shell hook - the marker line at the
    # top of this file and this call are the whole integration, and an
    # environment without `argcomplete` installed simply skips it.
    #
    # A `click` migration was considered and declined: it would touch
    # every subcommand, re-render `UX-158`'s help from scratch, and buy
    # nothing argcomplete does not already give. Recorded in UX-191.
    _maybe_complete()

    schema_exit = _maybe_print_schema(raw_argv)
    if schema_exit is not None:
        return schema_exit

    # UX-851: `bga capture --jobserver auto|N|off` is `bga`'s own
    # vocabulary, resolved before the tracer ever sees it - see
    # `_translate_capture_jobserver`.
    raw_argv = _translate_capture_jobserver(raw_argv)
    # UX-879: `--jobserver-auth-override` is `bga`'s own flag too, never
    # the tracer's - see `_translate_capture_jobserver_auth_override`.
    raw_argv = _translate_capture_jobserver_auth_override(raw_argv)
    # UX-880: same shape, one value - see `_translate_capture_lto_cap`.
    raw_argv = _translate_capture_lto_cap(raw_argv)
    # UX-881: an operator's own wrapper directory, augmenting or
    # replacing the shipped one - see `_translate_capture_wrapper_dir`.
    raw_argv = _translate_capture_wrapper_dir(raw_argv)

    from .tools_dispatch import dispatch

    if _asks_capture_run_help(raw_argv):
        try:
            return dispatch(raw_argv) or 0
        finally:
            # argparse exits on --help; the epilog follows its output either way.
            print(capture_run_epilog())

    tool_exit = dispatch(raw_argv)
    if tool_exit is not None:
        return tool_exit

    parser = create_parser()
    _refuse_unknown_command(parser, raw_argv)
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    refused = _resolve_run_aliases(args)
    if refused is not None:
        print(f"Error: {refused}", file=sys.stderr)
        return 2

    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
