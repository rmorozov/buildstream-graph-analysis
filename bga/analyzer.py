"""
Main analyzer module.

Orchestrates the complete analysis pipeline as specified in the v9 specification.
"""

import logging
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from . import hostinfo, progress, reused, slot_saving
from . import shown as qty
from .attribution.blame_chain import BlameChainAnalyzer
from .cache_effectiveness import built_elements, compute_cache_accounting
from .diagnostics import analyze_diagnostics
from .exposure import upstream_exposure
from .floors import (
    compute_capacity_lower_bound,
    compute_cold_floor,
    compute_default_capacities,
    compute_exclusive_serialization_bound,
    compute_t_infinity_observed,
)
from .floors.cpu import CAPACITY_SOURCE, priced_cpus
from .floors.cpu import governing_cores as _governing_cores
from .graph.edg import (
    JOINT_SAVING_SET_SIZE,
    analyze_graph,
    compute_element_durations,
    compute_element_stage_durations,
    compute_joint_saving,
    compute_latent_heavies,
    compute_optimization_horizon,
    compute_realizable_savings,
    element_order,
    price_joint_saving,
)
from .graph.waits import gating_dependencies, what_ran
from .ingest.loader import load_all
from .ingest.models import STRUCTURAL_ELEMENT_KINDS, AnalysisResult, Graph, Resource, RunContext, TaskKind, Trace
from .junction_rollup import compute_by_junction
from .junction_rollup import project_name as junction_project_name
from .normalize.timestamps import normalize_trace, spans_below_resolution
from .occupancy.sweep import compute_occupancy_stats, compute_task_horizon
from .plural import plural
from .replay.scheduler import ReplayScheduler
from .run_store import as_typed
from .structural import StructuralAnalyzer
from .structural.models import deferral_risk_for
from .units import s_to_us as _s_to_us
from .utilisation import (
    CPUAccounting,
    UtilizationAnalyzer,
    compute_rebuild_tasks,
    compute_retry_tasks,
)
from .validation import compute_confidence
from .validation.provenance import Advisory, Certified, assemble_floors

logger = logging.getLogger(__name__)

# UX-28: how far past the governing core count a run's *potential*
# concurrent-process demand (`builders x native max-jobs`) may go before
# it is reported as oversubscription. Expressed as a multiple of the real
# governing ceiling, deliberately - the previous bar was BuildStream's
# own unconfigured default (`4 * min(cores, 8)`), which is 4x the cores
# on a 4-core host but only 0.5x on a 64-core one, so the sensitivity of
# the whole check depended on host size rather than on anything physical.
#
# The value is calibrated against UX-09's own real 6-configuration timing
# table on a real 4-core host, which is the only measured evidence this
# repo has:
#
#   4 builders x 4 max-jobs  = 16 procs =  4x cores -> 6.5s, the BEST config
#   4 builders x 16 max-jobs = 64 procs = 16x cores -> 6.4s, ~flat
#   8 builders x 8 max-jobs  = 64 procs = 16x cores -> 7.2s, ~11% SLOWER
#
# So a bar at or below 4x would flag the measured-optimal configuration,
# and the measured harm appears by 16x. 8x sits strictly between the two
# and is host-size-independent. It is an honest interpolation between two
# real data points, not a derived constant - and note the two 16x rows
# disagree with each other, which is exactly why the far sharper
# `builders > cores` dispatch check below exists alongside this one.
_OVERSUBSCRIPTION_DEMAND_RATIO = 8.0


# UX-47: which pipeline stages each report section actually renders.
#
# `P1-14` deliberately made the section subcommands thin aliases over one
# shared pipeline rather than re-deriving shared stages per subcommand,
# and that resolution stands - this does not split the pipeline, it only
# stops an alias paying for stages it discards. At eleven elements the
# difference was unmeasurable; at 1202 `bga graph` cost the same as the
# full `bga analyze` while rendering no attribution at all.
#
# Derived by reading what each section renders in *both* formatters
# (`bga/report/text.py` and `bga/report/json.py`), which agree:
#   - graph        -> structural, plus the GRAPH_SIGNAL_KEYS that are
#                     set inline from graph_analysis (not a stage).
#   - floors/replay-> floors (replay's makespan `t_c` is computed there).
#   - utilisation  -> utilisation.
#   - diagnostics  -> the non-graph signals.
#   - confidence and violations are gated on `section is None` in both
#     formatters, and confidence consumes attribution and floors, so a
#     narrow section must not compute it either.
#
# A section absent from this map (including None) runs everything.
_ALL_STAGES = frozenset({'floors', 'attribution', 'utilisation', 'diagnostics', 'structural', 'confidence'})
_SECTION_STAGES = {
    'graph': frozenset({'structural'}),
    'floors': frozenset({'floors'}),
    'replay': frozenset({'floors'}),
    'utilisation': frozenset({'utilisation'}),
    'diagnostics': frozenset({'diagnostics'}),
}


def _queue_wait(run_context) -> dict:
    """`{queue_wait_us}` where the capture measured one: an absence is not a wait of zero."""
    waited = getattr(run_context, 'queue_wait_us', None)
    return {} if waited is None else {'queue_wait_us': waited}


def _run_instance(run_context, loaded_from) -> dict:
    """UX-95: the facts that distinguish two captures of one identity.

    Deliberately additive and deliberately small. The identity hash says
    "these two runs are comparable"; this says *which* run this is, and
    the two answer different questions - so it is a second line rather
    than a change to the first.

    `started_at` is the run's own wall-clock start, rendered in UTC
    because that is what the field holds and a local rendering of a
    capture taken on a CI runner in another zone would be a fiction.
    Absent fields are omitted rather than filled with placeholders: a
    run directory that records no wall clock has no capture time, and
    printing "unknown" beside a real path is worse than printing the
    path alone.
    """
    instance = {**_queue_wait(run_context), **priced_cpus(run_context)}
    start_us = getattr(run_context, 'wall_start_us', None) if run_context else None
    if start_us:
        instance['started_at_us'] = start_us
        instance['started_at'] = datetime.fromtimestamp(
            start_us / 1e6,
            tz=timezone.utc,
        ).strftime('%Y-%m-%d %H:%M:%S UTC')
    if loaded_from:
        instance['run_dir'] = as_typed(str(loaded_from))
    # UX-186: which machine measured it. Part of *which run this is*, so
    # it rides with the rest of the instance facts rather than becoming
    # a second channel `bga compare` would have to load separately.
    manifest = getattr(run_context, 'host_manifest', None) if run_context else None
    if manifest:
        # UX-341: a capture older than `host/v2` recorded the host's RAM
        # as `memory_mb`, and this republishes the manifest verbatim -
        # so without the normalisation an old snapshot puts a megabyte
        # figure into a document that says everywhere else it is in
        # bytes. Measured: the committed `macro_micro` run does exactly
        # that.
        instance['host_manifest'] = hostinfo.normalised(manifest)
        if manifest.get('cpu_count'):
            physical = getattr(run_context, 'host_physical_cores', None) or manifest.get('physical_cores')
            instance['host_manifest']['cpu_label'] = hostinfo.cpu_label(manifest['cpu_count'], physical)
    # UX-898/UX-903: and what build it was. Rides with the host manifest
    # for the same reason - the comparison class is the pair, so a
    # reader that loaded one and not the other holds half a class.
    # Omitted when nothing was declared, which keeps every document a
    # capture without it produces byte-identical to today's.
    declared = {name: getattr(run_context, name, None) for name in ('build_class', 'release')}
    instance.update({name: value for name, value in declared.items() if value})
    # UX-326: what was asked to be built. Published because the advice
    # block has to *spell* the command that would capture this run
    # again, and `bga snapshot <project>` - which is what it printed
    # before - is not that command: the positional is the build, and the
    # project belongs in `--project`. Read from the run identity, which
    # has carried the targets since UX-07.
    identity = getattr(run_context, 'run_identity', None) if run_context else None
    targets = (identity or {}).get('targets')
    if targets:
        instance['targets'] = list(targets)
    # UX-249: and which build measured it. Rides with the host manifest
    # for the same reason - `bga compare` should not have to load a
    # second channel to answer "are these two even the same tool".
    stamp = getattr(run_context, 'producer', None) if run_context else None
    if stamp:
        instance['producer'] = stamp
    # UX-851: the mode `bga capture` ran the jobserver in, beside the
    # rest of the capture facts. Absent, not defaulted, for a capture
    # that recorded nothing - `bga compare`'s own formatter is where
    # "no record" reads as "off", the same split `plane2_absence` (UX-329)
    # already draws between a fact and its display default.
    jobserver = getattr(run_context, 'jobserver', None) if run_context else None
    if jobserver:
        instance['jobserver'] = jobserver
    # UX-3621: the elements whose times are a cache lookup's, where there are any.
    instance.update(reused.recorded(run_context))
    # UX-202: why this run is not a measurement, if it is not - the one
    # `UX-185` accessor, published rather than left for a consumer to
    # re-derive from `build_outcome`. The evidence header states what
    # the capture can support *before* any number is believed, which is
    # `UX-156`'s tone; it needs the answer in the payload to state it.
    reason = getattr(run_context, 'incomplete_reason', None) if run_context else None
    if reason:
        instance['incomplete_reason'] = reason
    return instance


# UX-110: the share of a task's duration at which the log's read-lag exceeds the 1% noise band.
_RESOLUTION_MATERIAL_SHARE = 0.05

# UX-116 retires the unmodeled clause only where the capacity recommendation ran.
UNMODELED_AXIS_CLAUSE = "native build-system parallelism (--max-jobs) is a separate, currently unmodeled axis."
MODELLED_AXIS_CLAUSE = (
    "native build-system parallelism (--max-jobs) is modelled for this "
    "capture from its own Plane 2 measurements; see the capacity "
    "recommendation below."
)
# UX-1390: where the run's own --max-jobs is unrecorded the modelled value is per element and feeds no check.
MODELLED_AXIS_UNRECORDED_CLAUSE = (
    "native build-system parallelism (--max-jobs) is modelled per element from "
    "this capture's Plane 2 measurements, in the capacity recommendation below; "
    "that is not a recorded --max-jobs, so it does not feed the capacity checks."
)
# UX-1390: unrecorded and no per-element advice either, so there is nothing below to point at.
UNMODELLED_UNRECORDED_CLAUSE = (
    "native build-system parallelism (--max-jobs) is unrecorded for this capture "
    "and has no per-element estimate, so it feeds no capacity check."
)


# UX-259: the deciles a blast-radius count is read against.
#
# Deliberately the *same* statistic `UX-234` uses for the store -
# `store_aggregate.percentile`, nearest-rank - rather than a second
# implementation that rounds differently. Two percentile functions in
# one codebase is the drift this repository fixes more often than
# anything else; the populations differ (elements within one run here,
# runs within a store there), the arithmetic must not.
BLAST_DISTRIBUTION_DECILES = (10, 20, 30, 40, 50, 60, 70, 80, 90)
BLAST_DISTRIBUTION_TAIL = (95, 99)

# Below this a distribution is arithmetic without meaning: deciles over
# four elements are four numbers wearing ten labels. `UX-234`'s
# `MIN_BASELINE_RUNS` is the precedent - refuse rather than compute.
MIN_ELEMENTS_FOR_DISTRIBUTION = 10


# UX-260: which quantities get a distribution, and which do not.
#
# The rule, from Direction 11: **a percentile helps when a reader
# cannot know the scale and the population is comparable.** Applying it
# everywhere would be cargo cult, so the split is a decision recorded
# here rather than whatever happened to be implemented. A `no` with no
# argument invites the next person to add it.
DISTRIBUTED_QUANTITIES = {
    'blast_radius': 'spans 0..n across one graph; "753 downstream" is p99.9 '
    'in a 1,202-element run and unremarkable in 40,000',
    'element_duration': 'spans orders of magnitude; "is 40s slow *here*?" has no answer without the population',
    'sandbox_tax': 'the useful question is literally "is this element\'s sandbox tax unusual"',
    'process_count': 'heavy tails — one element with 40,000 processes *is* the finding',
}
UNDISTRIBUTED_QUANTITIES = {
    'share_of_critical_path': 'already a percentage of a known whole; a '
    'percentile of a percentage is a second scale '
    'for one fact',
    'confidence': 'a run-level singleton with no population to be a percentile of',
    'coverage': 'a run-level singleton with no population to be a percentile of',
    'efficiency_score': 'a run-level singleton with no population to be a percentile of',
    'wall_clock': 'one number per run; the store aggregate is where its distribution across runs already lives',
    'optimization_horizon': 'one number per run, same as wall-clock — and it is\n                             already a projection, so a percentile of it would rank\n                             guesses against each other',
}


def _rank_by_realizable_saving(savings, critical_path_us: int, durations: dict) -> Optional[list[tuple]]:
    """`(uid, share of the finish, saving_us)` from whatif's per-element savings, best first; None when not computed."""
    if savings is None:
        return None
    ranked = sorted(
        ((uid, saving) for uid, saving in savings.items() if saving > 0),
        key=lambda item: (-item[1], -durations.get(item[0], 0)),
    )
    return [(uid, (saving / critical_path_us if critical_path_us else 0.0), saving) for uid, saving in ranked[:10]]


def distribution(values):
    """`{n, deciles, p95, p99, min, max, mean, is_flat}` - or `None`.

    Returns `None` for a population too small to have a shape, so a
    consumer can tell "no distribution" from "a flat one" - `UX-249`'s
    rule about absence, applied to a statistic.

    One function for every quantity in `DISTRIBUTED_QUANTITIES`: the
    populations differ (elements within a run, payers within a capture),
    the arithmetic must not.
    """
    from .store_aggregate import percentile

    numbers = sorted(int(v) for v in values if v is not None)
    if len(numbers) < MIN_ELEMENTS_FOR_DISTRIBUTION:
        return None
    shape = {
        'n': len(numbers),
        'min': numbers[0],
        'max': numbers[-1],
        'deciles': {f'p{p}': percentile(numbers, p) for p in BLAST_DISTRIBUTION_DECILES},
    }
    for p in BLAST_DISTRIBUTION_TAIL:
        shape[f'p{p}'] = percentile(numbers, p)
    # The mean, in the population's own unit; on a heavy tail it is the
    # mark that most needs the median beside it, which is why the
    # sentence stays on the median (styleguide §2f).
    shape['mean'] = int(round(sum(numbers) / len(numbers)))
    # A population where every value is the same has no shape to
    # describe, and ten identical buckets would imply one.
    shape['is_flat'] = numbers[0] == numbers[-1]
    return shape


def _blast_signals(diag_result, kind_by_uid: dict, foundation: frozenset = frozenset()) -> dict:
    """Part 25's four keys, lifted out of `_compute_diagnostics` whole.

    `UX-681`: a move, not a change - the statement budget the baseline
    holds `_compute_diagnostics` to had no room for the fan-in mirror,
    and the block the mirror is modelled on is the one that belongs
    beside it.
    """
    out: dict = {}
    if diag_result.blast_radius:
        out['blast_radius'] = {
            br.element_uid: {
                'downstream_count': br.downstream_count,
                'rebuild_count': br.rebuild_count,
                'weighted_duration_us': br.rebuild_weighted_duration_us,
                'is_leaf': br.is_leaf,
                'risk_score': br.risk_score,
                # P4-12 Direction 1/2 (non-spec, additive, presentation
                # only - never changes downstream_count/risk_score
                # above, which stay the real, directly-observed data).
                'element_kind': kind_by_uid.get(br.element_uid, 'unknown'),
                'is_structural_kind': kind_by_uid.get(br.element_uid) in STRUCTURAL_ELEMENT_KINDS,
                # UX-683: declared, not guessed - `project.conf`'s own
                # `variables.bga-foundation`, validated at extraction.
                'is_foundation': br.element_uid in foundation,
            }
            for br in diag_result.blast_radius
        }
        rebuilding = diag_result.top_blast_radius_elements[:5]  # UX-3414: none where no change rebuilds another
        if rebuilding:
            out['top_blast_radius'] = [br.element_uid for br in rebuilding]
        # UX-259: the shape the counts come from. `753 downstream`
        # is p99.9 in a graph of 1,202 and unremarkable in one of
        # forty thousand, and the *number* is what travels into a
        # ticket while the rank stays behind. Deciles plus the
        # named tail, because ten buckets is a shape a reader takes
        # in at a glance and finer only matters where p95/p99
        # already carry it.
        # Absent, not `null`, when the run is too small for a
        # distribution to mean anything - the same shape `UX-249`
        # settled on for "we do not have this", so a consumer never
        # has to interpret a published null.
        shape = blast_radius_distribution([br.downstream_count for br in diag_result.blast_radius])
        if shape:
            out['blast_radius_distribution'] = shape
        # UX-173: which order the ranking above is in, published
        # rather than inferable - "ranked by cost" and "ranked by
        # count because nothing was measured" are different claims.
        if rebuilding:
            out['blast_radius_ranked_by'] = (
                'measured-rebuild-time'
                if any(br.rebuild_weighted_duration_us for br in rebuilding)
                else 'element-count'
            )
    return out


#: `UX-1159`: a skipped capacity input in a reader's words; `skipped_inputs` keeps the key.
_INPUT_WORDS: dict[str, str] = {
    'native_max_jobs': 'the --max-jobs value',
    'governing core count (host_cpu_count/cpu_budget)': "the host's core count or a CPU budget",
}


def _inputs_said(skipped: list[str], run_context=None) -> str:
    """The skipped inputs in words; one whose near namesake the run context does hold says what that one is (`UX-3776`)."""
    builders = getattr(run_context, 'max_jobs', None)
    given = (getattr(run_context, 'cpu_accounting', None) or {}).get('effective_cpus')
    beside = {}
    if builders:
        beside['native_max_jobs'] = f" (the {builders} that the run context holds is the builder count)"
    if isinstance(given, (int, float)):
        beside['governing core count (host_cpu_count/cpu_budget)'] = (
            f" (the build was given {given:g} of the host's CPUs, and how many it has is not recorded)"
        )
    return ", ".join(_INPUT_WORDS.get(name, name) + beside.get(name, "") for name in skipped)


def _capacity_verdict_sentence(over: bool, under: bool, skipped: list, run_context=None) -> str:
    """`UX-1150`: the capacity verdict's three booleans as the one sentence they answer."""
    if skipped:
        return (
            f"The capacity checks did not run — {_inputs_said(skipped, run_context)} missing — "
            "so neither over- nor undersubscription was tested."
        )
    said = []
    if over:
        said.append("Oversubscribed: the run asked for more parallelism than the host could serve.")
    if under:
        said.append(
            ("Also undersubscribed" if over else "Undersubscribed")
            + ": the host could have served more parallelism than the run asked for."
        )
    return " ".join(said) or "Capacity matched demand: neither over- nor undersubscribed, and both checks ran."


def _fan_in_signals(graph, kinds: dict) -> dict:
    """`UX-681`: the three keys fan-in publishes.

    `reachable_upstream` and `compute_dominators` have run on every
    analysis since `UX-33` and reached no reader; this is the join that
    publishes them. Plane 1 only - the never-read share needs Plane 2,
    so it is a join-row field (`dependency_read_share`) per
    `ELEMENT_PLACEMENT_RULE`.
    """
    from .graph.fan_in import compute_fan_in, top_fan_in

    if not (graph and graph.elements):
        return {}
    rows = compute_fan_in(graph, kinds, STRUCTURAL_ELEMENT_KINDS, graph.foundation)
    out = {'fan_in': rows, 'top_fan_in': top_fan_in(rows)}
    shape = blast_radius_distribution([row['transitive_count'] for row in rows.values()])
    if shape:
        out['fan_in_distribution'] = shape
    return out


def blast_radius_distribution(counts):
    """`UX-259`'s name for `distribution`, kept so nothing that reads it
    has to change."""
    return distribution(counts)


class BuildEfficiencyAnalyzer:
    """
    Main analyzer class implementing the bga v9 specification.

    The analyzer separates three fundamentally different kinds of statements:
    1. Measurement - what actually happened in the trace
    2. Certification - what cannot be beaten given constraints
    3. Estimation/counterfactual modeling - what might happen under different conditions

    Governing principle:
    > Measure what happened. Certify what cannot be improved. Label what is estimated.
      Never mix the three.
    """

    def __init__(
        self,
        run_dir: Optional[Path] = None,
        capacity: Optional[int] = None,
        run_replay: bool = False,
        replay_heuristic: str = 'lpt',
        run_diagnostics: bool = False,
        verbose: bool = False,
        cold: bool = False,
        allow_partial_cold: bool = False,
        historical_runs: Optional[list[tuple[RunContext, Graph, Trace]]] = None,
    ):
        """
        Initialize the analyzer.

        Args:
            run_dir: Path to the run directory containing input files
            capacity: Override system resource capacity (optional)
            run_replay: Whether to run replay scheduling
            replay_heuristic: Heuristic for replay scheduling ('lpt', 'spt', 'fifo', 'depth')
            run_diagnostics: Whether to run advanced diagnostics
            verbose: Enable verbose logging
            cold: Whether to compute the advisory cold structural floor
                T∞,cold (Part 15) - off by default, only meaningful when
                historical_runs is also supplied.
            allow_partial_cold: When True, publish T∞,cold with
                partial=true/confidence=low instead of unavailable when
                some cold-critical-path element has no resolvable
                duration (Part 15.3). Ignored unless cold is also True.
            historical_runs: Optional list of (RunContext, Graph, Trace)
                tuples for prior runs, e.g. from
                bga.ingest.loader.load_historical_runs - the duration
                source for cold-floor resolution (Part 15.2). Fully
                isolated from LB/certified_headroom/primary confidence/
                measured attribution (I12) - see bga.floors.cold.compute_cold_floor.
        """
        self.run_dir = run_dir
        self.capacity_override = capacity
        self.run_replay = run_replay
        self.replay_heuristic = replay_heuristic
        self.run_diagnostics = run_diagnostics
        self.verbose = verbose
        self.cold = cold
        self.allow_partial_cold = allow_partial_cold
        self.historical_runs = historical_runs or []
        self.run_context: Optional[RunContext] = None
        self.loaded_from: Optional[str] = None
        self.graph: Optional[Graph] = None
        self.trace: Optional[Trace] = None
        self.normalized_tasks = []
        self.violations = []
        # UX-29: which capacity-check inputs were missing, when the
        # over/under-subscription and memory guards declined to run.
        # Empty list = they ran. Surfaced in the capacity-model note,
        # not in `violations` - nothing about the build is wrong, the
        # tool simply could not check.
        self.capacity_check_skipped_inputs = []
        self.analysis_result: Optional[AnalysisResult] = None
        self.blame_chain_analyzer: Optional[BlameChainAnalyzer] = None
        self.replay_scheduler: Optional[ReplayScheduler] = None
        self.utilization_analyzer: Optional[UtilizationAnalyzer] = None

    def load(self, run_dir: Optional[Path] = None) -> None:
        """
        Load input data from a run directory.

        Expected structure:
            run_dir/
                run_context.json
                graph.json
                trace.json

        Args:
            run_dir: Path to run directory (uses instance run_dir if not provided)
        """
        path = run_dir or self.run_dir
        if path is None:
            raise ValueError("No run directory specified")

        self.run_context, self.graph, self.trace = load_all(path)
        # UX-95: which run directory this analysis came from. The
        # identity hash is deliberately stable across captures of the
        # same project and targets - that is its job - so it cannot tell
        # two captures apart, and the path is half of what can.
        self.loaded_from = str(path)

    def read(self, run_dir: Path) -> str:
        """`UX-4673`: a run's tasks and its graph, for a page that shows no finding of it; returns the run's id."""
        self.load(run_dir)
        self.normalize()
        return self._run_id()

    def _run_id(self) -> str:
        return ((self.run_context and self.run_context.run_identity) or {}).get('manifest_hash', '') or ''

    def load_from_data(
        self,
        run_context: RunContext,
        graph: Graph,
        trace: Trace,
    ) -> None:
        """
        Load input data directly from objects.

        Args:
            run_context: Run context object
            graph: Dependency graph object
            trace: Trace object
        """
        self.run_context = run_context
        self.graph = graph
        self.trace = trace

    def normalize(self, admission_wait_by_element: Optional[dict] = None) -> None:
        """
        Normalize the trace data.

        Performs:
        - Timestamp quantization to epsilon grid (Part 3.2)
        - Ready time computation (Part 7)
        - Ordering validation (Part 3.3)
        - Start time clamping (Part 3.4)

        `admission_wait_by_element` (UX-1005 track C): `{element:
        wait_us}` read from a Plane 2 capture's admission ledger, so it
        can leave the BUILD span before quantization rather than never
        reach it; `None` when no capture named one, unchanged from
        before this landed.
        """
        if self.trace is None or self.graph is None:
            raise ValueError("Must load data before normalizing")

        epsilon_us = self.run_context.trace_epsilon_us if self.run_context else 50000
        self.graph.ran, self.graph.gating_cache = what_ran(self.trace), None

        self.normalized_tasks, self.violations = normalize_trace(
            self.trace,
            self.graph,
            epsilon_us,
            admission_wait_by_element=admission_wait_by_element,
        )

        # UX-54: a build that failed is still a build `bga` will happily
        # score, and it scores *well* - a real freedesktop-sdk capture in
        # which all four attempted elements failed reported an Efficiency
        # Score of 1.00, because four failed builds are four spans like
        # any other. The failure is recorded in the log and was being
        # dropped at extraction; now that the producer carries it, it is
        # a violation here, so the CI gate this project is meant to
        # support cannot pass a broken build on scheduling grounds.
        failed = self.run_context.failed_elements if self.run_context else []
        interrupted = bool(self.run_context and self.run_context.interrupted)
        # UX-185: the third way to be incomplete, and the one that leaves
        # no other trace. Same violation, so every consumer of
        # `build_failed` - the analyze banner, compare's refusal, the CI
        # gate - handles it without learning about it separately, which
        # is the seam UX-157 established.
        suspension = self.run_context.suspension if self.run_context else None
        if failed or interrupted or suspension:
            # UX-156: carry how far the build got, not just what broke.
            # `AnalysisResult` does not expose `run_context`, so the
            # comparison downstream cannot recover these - and a verdict
            # that refuses without saying "0 of 7 elements built" is
            # refusing without evidence.
            cut = self.run_context.cut_elements if self.run_context else []
            queue = self.run_context.build_queue if self.run_context else {}
            counts = [queue.get('processed'), queue.get('skipped'), queue.get('failed')]
            counts.append(len(cut) if 'cut' in queue else 0)  # UX-4683: without the key `skipped` holds them
            recorded = all(isinstance(value, int) for value in counts)
            self.violations.append(
                {
                    'type': 'build_failed',
                    'failed_count': len(failed),
                    'failed_elements': failed,
                    'cut_elements': cut,
                    'replayed_failures': (getattr(self.run_context, 'build_outcome', None) or {}).get(
                        'replayed_failures', []
                    ),
                    'built_count': queue.get('processed') if recorded else None,
                    'scheduled_count': sum(counts) if recorded else None,
                    # UX-164 item 3: what actually happened to the rest.
                    # `scheduled` alone reads as "seven builds lost" when six
                    # of them were cache hits that never needed to run.
                    'cached_count': queue.get('skipped') if recorded else None,
                    # UX-157: the same violation covers both ways of not
                    # finishing, so every consumer of `build_failed` gets
                    # the interrupted case for free instead of needing to
                    # learn about it separately.
                    'interrupted': interrupted,
                    'suspended': suspension,
                }
            )

        # Initialize blame chain analyzer with normalized tasks
        phase_spans = self.trace.phases if self.trace else []

        # Build active_tasks_at_time for classification (kept for
        # BlameChainAnalyzer's interface stability - unused internally as
        # of P1-31, which derives real occupancy from the task list
        # itself rather than from precomputed per-timestamp snapshots).
        # concurrent_jobs_at_time (a per-start-timestamp task count) was
        # removed here entirely (P1-32) - it measured "how many tasks
        # started at exactly this instant", not true concurrency, and
        # classify_scheduler_wait now computes real concurrency directly
        # from the task list instead.
        active_tasks_at_time: dict[int, set[str]] = defaultdict(set)

        for task in self.normalized_tasks:
            # Mark task as active during its execution [start_us, finish_us)
            active_tasks_at_time[task.start_us].add(str(task.task_key))

        # Resource capacity from run context (run-context/v9's own
        # resource_capacities field, e.g. {"PROCESS": 4} - Part 32.1).
        # P1-31: this previously checked a `run_context.builders`
        # attribute that RunContext has never actually defined (always
        # absent, so hasattr() was always False) - resource_capacity was
        # silently empty `{}` for every real run, structurally disabling
        # classify_resource_wait's capacity check regardless of how
        # correct that check itself was. An unrecognized resource name
        # (outside the Resource enum) is skipped with a warning rather
        # than raising - a run-context.json from a newer schema version
        # naming a resource this build doesn't know about yet shouldn't
        # break analysis of the resources it does recognize.
        resource_capacity = {}
        if self.run_context and self.run_context.resource_capacities:
            for name, capacity in self.run_context.resource_capacities.items():
                try:
                    resource_capacity[Resource(name)] = capacity
                except ValueError:
                    logger.warning(
                        "Ignoring unrecognized resource %r in run_context.resource_capacities",
                        name,
                    )

        max_jobs = self.run_context.max_jobs if self.run_context else None

        self.blame_chain_analyzer = BlameChainAnalyzer(
            self.normalized_tasks,
            self.run_context,
            phase_spans,
            active_tasks_at_time=active_tasks_at_time,
            resource_capacity=resource_capacity,
            max_jobs=max_jobs,
        )

        # Initialize replay scheduler
        self.replay_scheduler = ReplayScheduler(
            self.normalized_tasks,
            self.run_context,
        )

        # Initialize utilization analyzer (M4)
        if self.run_context:
            cpu_accounting = None
            if self.run_context.cpu_accounting:
                cpu_accounting = CPUAccounting(
                    effective_cpus=self.run_context.cpu_accounting.get('effective_cpus'),
                    cgroup_quota_us=self.run_context.cpu_accounting.get('cgroup_quota_us'),
                    cgroup_period_us=self.run_context.cpu_accounting.get('cgroup_period_us'),
                    accounting_method=self.run_context.cpu_accounting.get('accounting_method'),
                )

            wall_clock_us = self.run_context.wall_clock_us or 0

            # host_cpu_count/cpu_budget (UX-12/UX-15), not max_jobs -
            # UX-17: max_jobs here would be RunContext.max_jobs, which
            # per run-context/v9's own schema means `builders` (see
            # _check_process_oversubscription's own docstring), and
            # UtilizationAnalyzer no longer computes its own competing
            # config-oversubscription evidence from it anyway - see
            # UtilizationAnalyzer.__init__'s own docstring.
            self.utilization_analyzer = UtilizationAnalyzer(
                cpu_accounting=cpu_accounting,
                wall_clock_us=wall_clock_us,
                host_cpu_count=self.run_context.host_cpu_count,
                cpu_budget=self.run_context.cpu_budget,
            )

    def _compute_floors(self, graph_analysis: Optional[dict] = None) -> dict:
        """
        Compute certified and advisory floors (Part 14-17).

        Args:
            graph_analysis: Pre-computed analyze_graph(...) result, reused
                from the caller (P1-21) instead of recomputing it here -
                analyze_graph (and the compute_reachability call inside
                it) was previously run 3 separate times per analyze()
                call (here, in _compute_attribution, and in analyze()
                itself) for the exact same deterministic input. Computed
                internally only if not supplied, for standalone callers.

        Returns:
            Dict containing floor metrics including:
            - t_infinity_observed: Critical path length with observed durations
            - t_infinity_cold: Critical path with cold durations (advisory)
            - lb: Lower bound = max(T∞, resource bounds, serialization bounds)
            - certified_headroom: H - LB
            - t_c: Replay makespan (Part 18)
            - model_slack: T_C - LB
            - efficiency_score: LB / horizon_us (UX-02) - scheduling
              efficiency of the observed work, not work-minimality; None
              when horizon_us is 0
        """
        if not self.normalized_tasks:
            return {
                't_infinity_observed': None,
                't_infinity_cold': None,
                'cold_partial': False,
                'cold_confidence': None,
                'cold_duration_sources': {},
                'cold_critical_path_duration_sources': {},
                'lb': None,
                'certified_headroom': None,
                't_c': None,
                'model_slack': None,
                'efficiency_score': None,
            }

        # Get task horizon
        _, _, horizon_us = compute_task_horizon(self.normalized_tasks)

        # Get graph analysis
        if graph_analysis is None:
            graph_analysis = analyze_graph(self.graph, self.normalized_tasks)
        t_infinity_observed = compute_t_infinity_observed(graph_analysis)

        # Capacity lower bound (Part 16): LB = max(T∞,observed,
        # max_p(W_p/C_p), exclusive-serialization bounds). Computing the
        # non-exclusive and exclusive terms as two separate maxes and
        # combining via max() below is equivalent to a single running max
        # over the combined resource set (max is associative/commutative),
        # so this split changes nothing about the resulting value -
        # bga/floors/ (P1-15).
        capacity_lb = compute_capacity_lower_bound(self.normalized_tasks, self.run_context)
        serialization_lb = compute_exclusive_serialization_bound(self.normalized_tasks, self.run_context)
        lb = max(t_infinity_observed, capacity_lb, serialization_lb)

        certified_headroom = max(0, horizon_us - lb)

        # UX-02: efficiency_score = LB / horizon_us - the fraction of the
        # measured span already at the certified floor (equivalently
        # 1 - certified_headroom/horizon_us). `horizon_us` is
        # first-task-start to last-task-finish, deliberately *not*
        # `total_duration_us`, which also contains the untracked head and
        # tail: those belong to no task, so a floor certified against the
        # tasks must not be divided by them. UX-88 found this comment and
        # docs/guides/cli.md both still saying "total duration" - on
        # tests/fixtures/golden/mixed_task_kinds the two give 1.00 and
        # 0.875. Chosen over other candidate
        # ratios (e.g. t_c/horizon_us, which would measure the replay
        # model's own scheduling rather than a proven bound) specifically
        # because LB is a certified, proven-un-improvable quantity - this
        # score inherits that same certainty, not a model-dependent
        # estimate. None when horizon_us is 0 (nothing to divide by) -
        # never fabricated. This measures *scheduling* efficiency of the
        # observed work, not whether that work itself is minimal - a
        # slow-but-perfectly-scheduled critical path still scores near
        # 1.0; Critical Path is what surfaces the "reduce the work
        # itself" opportunity efficiency_score deliberately doesn't.
        efficiency_score = (lb / horizon_us) if horizon_us > 0 else None

        # Compute replay makespan T_C (Part 18)
        t_c = None
        model_slack = None

        if self.replay_scheduler:
            default_caps = compute_default_capacities(self.run_context)
            replay_result = self.replay_scheduler.replay(default_caps)
            t_c = replay_result.makespan_us

            # Model slack = T_C - LB (Part 18)
            model_slack = max(0, t_c - lb)

        # Advisory cold structural floor (Part 15) - fully isolated from
        # everything above (I12): computed independently, from observed
        # durations already finalized (lb/certified_headroom/t_c/model_slack
        # never read cold_floor, and cold_floor never reads them back).
        cold_floor = compute_cold_floor(
            self.graph,
            self.normalized_tasks,
            self.historical_runs,
            self.cold,
            self.allow_partial_cold,
        )

        # P2-08: assemble the final plain floors dict (the existing wire
        # format, unchanged) through a structural certified/advisory
        # checkpoint - wrapping each value in its provenance type right
        # here makes an accidental swap (e.g. a future edit passing
        # cold_floor['t_infinity_cold'] for 'lb') a TypeError at this
        # call site instead of a silently wrong certified number.
        floors = assemble_floors(
            certified={
                't_infinity_observed': Certified(t_infinity_observed),
                'lb': Certified(lb),
                'certified_headroom': Certified(certified_headroom),
                't_c': Certified(t_c) if t_c is not None else None,
                'model_slack': Certified(model_slack) if model_slack is not None else None,
                'efficiency_score': Certified(efficiency_score) if efficiency_score is not None else None,
            },
            advisory={
                't_infinity_cold': Advisory(cold_floor['t_infinity_cold']),
            },
        )
        # UX-27: a second, graph-shape-aware efficiency signal, because
        # `efficiency_score` above structurally cannot be one.
        #
        # Every certified floor is derived from the run's *own observed
        # graph*. A build whose independent elements have been
        # accidentally chained one behind another has a critical path
        # equal to its own total work, so LB == T-infinity == T_C
        # identically, headroom is zero, and efficiency_score is 1.00.
        # Measured on `examples/06-macro-micro-optimization`: three
        # one-line fixes made a real build 30.5% faster while
        # efficiency_score moved 1.00 -> 0.83 and certified headroom
        # 0.00s -> 4.05s. Both moved backwards, correctly, by their own
        # definitions - which is exactly the problem.
        #
        # occupancy_share does not consult the graph at all: it asks how
        # much of the available dispatch-slot-time the run actually used.
        # Chaining work that could have run concurrently lowers it;
        # unchaining raises it. On that same real pair: 25.4% -> 55.9%.
        #
        # Known weakness, stated rather than hidden: the numerator is
        # slot *occupancy*, not CPU time (P1-33/UX-36), so it inflates
        # under contention - the same work costs more occupancy when
        # elements overlap. That makes this an honest directional signal,
        # not a precise one, and is why UX-39's CI gate needs a stated
        # tolerance rather than a hair-trigger threshold.
        floors['occupancy_share'] = self._compute_occupancy_ratio(horizon_us)
        floors['cold_partial'] = cold_floor['cold_partial']
        floors['cold_confidence'] = cold_floor['cold_confidence']
        # P2-06: per-tier duration-source provenance, additive - doesn't
        # change any of the values above.
        floors['cold_duration_sources'] = cold_floor['cold_duration_sources']
        floors['cold_critical_path_duration_sources'] = cold_floor['cold_critical_path_duration_sources']
        return floors

    def _compute_attribution(self, graph_analysis: Optional[dict] = None) -> dict:
        """
        Compute measured attribution using blame chain (Part 11, M2).

        Categories:
        - EXECUTION_ON_CHAIN: Execution on the dependency blame chain
        - DEPENDENCY_WAIT: Time waiting for dependencies
        - RESOURCE_WAIT: Time waiting for resources
        - SCHEDULER_WAIT: Time waiting for scheduler dispatch
        - IDLE: Unexplained idle time
        - RETRY_WAIT: Time due to retry sequencing
        - UNTRACKED_HEAD: Time before first task
        - UNTRACKED_TAIL: Time after last task

        Args:
            graph_analysis: Pre-computed analyze_graph(...) result, reused
                from the caller (P1-21) rather than recomputed here -
                see _compute_floors's docstring for why. Computed
                internally only if not supplied.

        Returns:
            Dict containing attribution by category in microseconds
        """
        if not self.normalized_tasks or not self.blame_chain_analyzer or not self.graph:
            return {
                'execution_on_chain_us': 0,
                'dependency_wait_us': 0,
                'resource_wait_us': 0,
                'scheduler_wait_us': 0,
                'idle_us': 0,
                'retry_wait_us': 0,
                'untracked_head_us': 0,
                'untracked_tail_us': 0,
            }

        # Get graph analysis for depths and predecessors
        if graph_analysis is None:
            graph_analysis = analyze_graph(self.graph, self.normalized_tasks)

        # Build explicit predecessor map from graph, at task granularity.
        #
        # Element-level dependency edges (graph.dependencies) express "this
        # element requires that element's build to have completed" - the
        # real-world semantics of a BuildStream `depends:` edge. The
        # predecessor side is always the specific BUILD task of the upstream
        # element (not just "whichever task happened to match last", which
        # silently produced wrong/overwritten predecessors for any element
        # with more than one task kind - e.g. TRACK/FETCH/BUILD - and fed
        # bogus ready-time lookups downstream). An upstream element with no
        # BUILD task (e.g. a FAILed or TRACK/FETCH-only run) simply
        # contributes no edge, rather than a wrong one.
        #
        # The successor side is *every* task of the downstream element, not
        # just its BUILD task - the same intra-element propagation
        # bga/normalize/timestamps.py's clamp_task_starts gives every task
        # kind of a dependent element access to (via NormalizedTask itself),
        # even though ready-time *gating* (compute_ready_times) is scoped to
        # BUILD only (P1-27). Without this, a TRACK/FETCH task's real
        # cross-element wait had no explicit_predecessors entry, so the
        # blame-chain walk had no way to continue into the actual
        # responsible predecessor once it reached such a task - it just
        # stopped, silently dropping the segment that should have explained
        # the wait.
        #
        # Only build-gating edges are included (P4-11, same filter as
        # compute_ready_times/clamp_task_starts) - an element's own runtime-only
        # dependency has no bearing on when its work can start; a build
        # dependency's has (UX-4561).
        build_task_by_element: dict[str, str] = {}
        tasks_by_element: dict[str, list[str]] = defaultdict(list)
        for task in self.normalized_tasks:
            key_str = str(task.task_key)
            tasks_by_element[task.task_key.element_uid].append(key_str)
            if task.task_key.task_kind == TaskKind.BUILD:
                build_task_by_element[task.task_key.element_uid] = key_str

        explicit_predecessors: dict[str, list[str]] = {}
        for dep in gating_dependencies(self.graph):
            pred_key = build_task_by_element.get(dep.predecessor)
            if not pred_key:
                continue
            for succ_key in tasks_by_element.get(dep.successor, []):
                explicit_predecessors.setdefault(succ_key, []).append(pred_key)

        # Build finish time map
        task_finish_times: dict[str, int] = {str(t.task_key): t.finish_us for t in self.normalized_tasks}

        # Use unweighted depth as proxy for task depths
        task_depths: dict[str, int] = {}
        for task in self.normalized_tasks:
            elem_uid = task.task_key.element_uid
            task_depths[str(task.task_key)] = graph_analysis['unweighted_depth'].get(elem_uid, 0)

        # Identify genuine terminal tasks (P1-04): elements the graph
        # actually has no dependent for, or elements the run explicitly
        # requested as a target - covering the case of several
        # independent requested targets in one run, not just the single
        # element whose own finish happens to be latest. A blame-chain
        # walk is started from each; already_covered (inside
        # compute_full_attribution) prevents double-counting if two
        # terminals' walks converge on shared upstream lineage.
        successor_elements: dict[str, list[str]] = defaultdict(list)
        for dep in self.graph.dependencies:
            successor_elements[dep.predecessor].append(dep.successor)

        terminal_element_uids = {
            elem.uid for elem in self.graph.elements if elem.requested_target or not successor_elements.get(elem.uid)
        }

        terminal_tasks: set[str] = set()
        for elem_uid in terminal_element_uids:
            elem_task_keys = tasks_by_element.get(elem_uid, [])
            if not elem_task_keys:
                continue
            rep_key = build_task_by_element.get(elem_uid)
            if rep_key is None:
                rep_key = max(elem_task_keys, key=lambda k: task_finish_times.get(k, 0))
            terminal_tasks.add(rep_key)
        # UX-4682: a build that stopped short of its target ends where the work did; from the target nothing leads back.
        reached = build_task_by_element.keys() | {
            t.task_key.element_uid for t in self.normalized_tasks if t.task_key.task_kind == TaskKind.PULL
        }
        if any(uid in tasks_by_element and uid not in reached for uid in terminal_element_uids):
            terminal_tasks.update(build_task_by_element.values())

        # Compute full attribution
        blame_chain, task_attributions, segments = self.blame_chain_analyzer.compute_full_attribution(
            explicit_predecessors,
            task_finish_times,
            task_depths,
            terminal_tasks=terminal_tasks or None,
        )

        # Reconcile attribution
        reconciled = self.blame_chain_analyzer.reconcile_attribution(segments)

        # Task-horizon boundaries (Part 13), reused below both for the
        # I4 task-horizon check and for UNTRACKED_HEAD/UNTRACKED_TAIL
        # (Part 11/12.1's full-wall-clock identity).
        min_start_us, max_finish_us, horizon_us = compute_task_horizon(self.normalized_tasks)

        # UNTRACKED_HEAD/UNTRACKED_TAIL (Part 11): the gap between the run's
        # wall-clock bounds and the first/last recognized task activity.
        # Only computable when run-context actually supplies wall-clock
        # bounds (Part 4.3's provenance hierarchy - falls back to 0/0, not
        # an estimate, when unavailable, rather than inventing a value).
        untracked_head_us = 0
        untracked_tail_us = 0
        if (
            self.run_context
            and self.normalized_tasks
            and self.run_context.wall_start_us is not None
            and self.run_context.wall_end_us is not None
        ):
            untracked_head_us = max(0, min_start_us - self.run_context.wall_start_us)
            untracked_tail_us = max(0, self.run_context.wall_end_us - max_finish_us)

        # Build result with all categories
        result = {
            'execution_on_chain_us': reconciled.get('EXECUTION_ON_CHAIN', 0),
            'dependency_wait_us': reconciled.get('DEPENDENCY_WAIT', 0),
            'resource_wait_us': reconciled.get('RESOURCE_WAIT', 0),
            'scheduler_wait_us': reconciled.get('SCHEDULER_WAIT', 0),
            'idle_us': reconciled.get('IDLE', 0),
            'retry_wait_us': reconciled.get('RETRY_WAIT', 0),
            'untracked_head_us': untracked_head_us,
            'untracked_tail_us': untracked_tail_us,
        }

        # I4 reconciliation check (Part 33/34): Sigma attribution must equal
        # the task horizon H exactly. P1-03/P1-04/P1-19/P1-20 closed every
        # known undercounting gap, so this should never fire today - but per
        # the spec's "no silent correction" philosophy (ordering violations
        # are reported, not hidden; resource ambiguity is UNKNOWN, not
        # invented), any future residual must be reported, not silently
        # absorbed. Never pad or truncate to force the sum to match.
        attribution_sum_us = sum(
            result[k]
            for k in (
                'execution_on_chain_us',
                'dependency_wait_us',
                'resource_wait_us',
                'scheduler_wait_us',
                'idle_us',
                'retry_wait_us',
            )
        )
        if attribution_sum_us != horizon_us:
            residual_us = horizon_us - attribution_sum_us
            logger.warning(
                "Attribution reconciliation (I4) failed: Sigma=%dus != H=%dus (residual %dus)",
                attribution_sum_us,
                horizon_us,
                residual_us,
            )
            self.violations.append(
                {
                    'type': 'attribution_reconciliation',
                    'invariant': 'I4',
                    'attribution_sum_us': attribution_sum_us,
                    'horizon_us': horizon_us,
                    'residual_us': residual_us,
                }
            )

        # Store detailed attribution for later use
        self._task_attributions = task_attributions
        self._blame_chain = blame_chain
        self._attribution_segments = segments

        return result

    def _check_process_oversubscription(self) -> None:
        """UX-12: `--builders` (this run's `resource_capacities.PROCESS`)
        and native `--max-jobs` (each element's own internal `make -jN`/
        `ninja` parallelism, `run_context.native_max_jobs`) both consume
        the same physical CPU cores, uncoordinated - confirmed with real
        timing evidence in docs/backlog/scenarios/UX-0009-builders-max-jobs-joint-
        optimization.md (examples/05-cmake-cpp-toolchain: 8 builders x 8
        max-jobs on a real 4-core host measured ~11% slower than
        BuildStream's own 4x4 defaults on that same host).

        UX-15: the *governing* ceiling for this check is the operator's
        declared `cpu_budget` when present, not the raw detected
        `host_cpu_count` - a cgroup CFS CPU quota (what `docker run
        --cpus=N`/Kubernetes CPU limits actually use) throttles CPU time,
        not core affinity, so `os.sched_getaffinity` (host_cpu_count's own
        detection method) cannot see it; an operator may also simply
        intend to reserve headroom. Both values, when known, are kept and
        surfaced separately (never silently discarding the detected
        value) - if the declared budget itself exceeds what the
        environment can actually provide, that is its own real signal
        (`cpu_budget_exceeds_host_capacity`), not something to paper over.

        All of `builders`, `native_max_jobs`, and a governing core count
        (`cpu_budget` or `host_cpu_count`) are best-effort/optional - this
        check only runs when they're actually present.

        Threshold: compares this run's real declared concurrency demand
        (`builders * native_max_jobs`) against what BuildStream's own
        real defaults would produce given the governing core count
        (`builders=4` - confirmed in `buildstream/data/userconfig.yaml`;
        `max_jobs = min(cores, 8)` - confirmed in `buildstream/_context.py`'s
        `effective_build_max_jobs`) - i.e. "did this run ask for
        meaningfully more concurrent process slots than BuildStream would
        have used unconfigured against this ceiling", the exact
        real-world comparison UX-09's own 4x4-vs-8x8 evidence supports,
        rather than an arbitrary constant. This is a coarse, config-level
        signal (declared capacity, not measured achieved concurrency) -
        see UX-14 for why it can't fully replace real per-task profiling.
        """
        if not self.run_context:
            return
        builders = self.run_context.resource_capacities.get('PROCESS')
        native_max_jobs = self.run_context.native_max_jobs
        host_cpu_count = self.run_context.host_cpu_count
        cpu_budget = self.run_context.cpu_budget

        if cpu_budget is not None and host_cpu_count is not None and cpu_budget > host_cpu_count:
            logger.warning(
                "declared cpu_budget=%d exceeds this environment's detected "
                "host_cpu_count=%d — the declared budget itself may be "
                "unrealistic here",
                cpu_budget,
                host_cpu_count,
            )
            self.violations.append(
                {
                    'type': 'cpu_budget_exceeds_host_capacity',
                    'cpu_budget': cpu_budget,
                    'host_cpu_count': host_cpu_count,
                }
            )

        # UX-891: the one derivation, in bga/floors/cpu.py, which the CPU
        # floor divides by - so the floor and this check cannot disagree
        # about which number governs.
        governing_cores, cores_source = _governing_cores(self.run_context)
        capacity_source = CAPACITY_SOURCE[cores_source]
        # UX-16: explicit `is None` checks, not truthiness - `builders`/
        # `native_max_jobs`/`governing_cores` of 0 are real, present data
        # (BuildStream's own documented `--max-jobs 0` sentinel, resolved
        # just below), not "missing." `not 0` is True in Python, so a
        # truthiness check here would silently skip this entire function
        # for exactly the runs most worth checking.
        if builders is None or native_max_jobs is None or governing_cores is None:
            # UX-29: a check that silently declines to run is
            # indistinguishable, in the report, from a check that ran and
            # found nothing. Every capacity guard built across
            # UX-12/15/16/17/21 keys off these three inputs, so say which
            # one was missing rather than returning in silence.
            missing = [
                name
                for name, value in (
                    ('builders', builders),
                    ('native_max_jobs', native_max_jobs),
                    ('governing core count (host_cpu_count/cpu_budget)', governing_cores),
                )
                if value is None
            ]
            logger.info("capacity checks not run — missing: %s", ", ".join(missing))
            # Recorded on the analyzer, not appended to `violations`:
            # nothing about this build is wrong, the tool simply could not
            # check. It surfaces in the capacity-model note (UX-13), which
            # is always printed and is already the place that states what
            # LB/Efficiency Score do and do not certify against.
            self.capacity_check_skipped_inputs = missing
            return

        # BuildStream's own real, documented meaning of `--max-jobs 0`:
        # "let BuildStream choose - up to the available host threads,
        # capped at 8" - the same resolution `default_demand` already
        # applies for BuildStream's own unconfigured behavior below, so
        # `max-jobs: 0` is BuildStream choosing that same behavior, not a
        # different one. Resolved once, explicitly, rather than treating
        # a literal 0 as "zero parallelism" anywhere in the demand math.
        resolved_native_max_jobs = min(governing_cores, 8) if native_max_jobs == 0 else native_max_jobs
        native_max_jobs_was_auto = native_max_jobs == 0

        actual_demand = builders * resolved_native_max_jobs
        # Kept only as *context* in the message now, never as the bar
        # (UX-28): "what BuildStream would do unconfigured" is a moving
        # target that says nothing about this host. `4 * min(cores, 8)`
        # is 4x the cores on a 4-core host but only 0.5x on a 64-core
        # one, so the ratio at which the old check fired collapsed as the
        # host grew - on anything above 8 cores it flagged configurations
        # that were *below* one process per core, while the undersubscription
        # branch just below considers exactly that condition idle capacity.
        default_demand = 4 * min(governing_cores, 8)
        oversubscription_ceiling = governing_cores * _OVERSUBSCRIPTION_DEMAND_RATIO

        if actual_demand > oversubscription_ceiling:
            logger.warning(
                "builders=%d x native max-jobs=%d%s = %d potential concurrent "
                "processes vs a governing ceiling of %d cores (%s) — more than "
                "%gx the cores, past the ratio measured as genuinely "
                "slower on a real host (BuildStream's own unconfigured default "
                "here would be %d)",
                builders,
                resolved_native_max_jobs,
                " (resolved from BuildStream's own max-jobs=0 auto sentinel)" if native_max_jobs_was_auto else "",
                actual_demand,
                governing_cores,
                capacity_source,
                _OVERSUBSCRIPTION_DEMAND_RATIO,
                default_demand,
            )
            self.violations.append(
                {
                    'type': 'resource_oversubscription',
                    'builders': builders,
                    'native_max_jobs': resolved_native_max_jobs,
                    'native_max_jobs_was_auto': native_max_jobs_was_auto,
                    'actual_demand': actual_demand,
                    'governing_cores': governing_cores,
                    'capacity_source': capacity_source,
                    'host_cpu_count': host_cpu_count,
                    'cpu_budget': cpu_budget,
                    'default_demand': default_demand,
                    'oversubscription_ceiling': oversubscription_ceiling,
                    'demand_ratio': actual_demand / governing_cores if governing_cores else None,
                }
            )
        elif actual_demand < governing_cores:
            logger.info(
                "builders=%d x native max-jobs=%d%s = %d potential concurrent "
                "processes vs a governing ceiling of %d cores (%s) — fewer "
                "than one process per core, may be leaving cores idle",
                builders,
                resolved_native_max_jobs,
                " (resolved from BuildStream's own max-jobs=0 auto sentinel)" if native_max_jobs_was_auto else "",
                actual_demand,
                governing_cores,
                capacity_source,
            )
            self.violations.append(
                {
                    'type': 'resource_undersubscription',
                    'builders': builders,
                    'native_max_jobs': resolved_native_max_jobs,
                    'native_max_jobs_was_auto': native_max_jobs_was_auto,
                    'actual_demand': actual_demand,
                    'governing_cores': governing_cores,
                    'capacity_source': capacity_source,
                    'host_cpu_count': host_cpu_count,
                    'cpu_budget': cpu_budget,
                }
            )

        # UX-28: a second, independent and much sharper signal. The
        # product check above is over *potential* demand, which UX-09
        # showed can overstate reality badly - its own 4x16 configuration
        # reached the same 64 potential processes as the 8x8 one and cost
        # nothing, because each element only had two source files, so the
        # extra `make -j` slots were never claimed. `builders` has no
        # such escape hatch: BuildStream really does dispatch that many
        # elements at once, and each one runs at least one process. More
        # concurrently-dispatched elements than cores means the host is
        # oversubscribed even at `--max-jobs 1`.
        #
        # This is also what actually separates UX-09's two same-product
        # configurations: 8x8 (8 builders on 4 cores) measured ~11%
        # slower than the best config; 4x16 (4 builders) did not.
        if builders > governing_cores:
            logger.warning(
                "builders=%d exceeds the governing ceiling of %d cores (%s) — "
                "BuildStream dispatches that many elements concurrently and each "
                "runs at least one process, so the host is oversubscribed even at "
                "--max-jobs 1",
                builders,
                governing_cores,
                capacity_source,
            )
            self.violations.append(
                {
                    'type': 'dispatch_oversubscription',
                    'builders': builders,
                    'governing_cores': governing_cores,
                    'capacity_source': capacity_source,
                    'host_cpu_count': host_cpu_count,
                    'cpu_budget': cpu_budget,
                }
            )

    def _check_memory_oversubscription(self) -> None:
        """UX-21: every concurrently-running build subprocess also
        consumes real memory (compilers, especially C++ ones doing heavy
        template instantiation or LTO, can each use gigabytes) -
        pushing the build host into swap is a qualitatively worse
        failure mode than CPU oversubscription (the whole machine
        thrashes, every process, not just the build slowing down).
        Independent of `_check_process_oversubscription`'s own CPU-core
        check - a config can be memory-oversubscribed while CPU-fine, or
        vice versa - so this is its own, distinct violation type rather
        than folded into `resource_oversubscription`.

        No real per-task memory measurement source exists in this
        ingestion pipeline (mirrors `UX-12`/`UX-15`'s own CPU-side
        honesty, and `P1-33`'s "never fabricate a measurement" rule) -
        this is a coarse, explicitly-labeled *estimate*: `builders x
        native_max_jobs x estimated_job_memory_mb` (both purely
        operator-declared - `RunContext.memory_budget_mb`/
        `estimated_job_memory_mb`) compared against the operator's
        declared memory envelope. All four inputs are best-effort/
        optional - this check only runs when they're all actually
        present.
        """
        if not self.run_context:
            return
        builders = self.run_context.resource_capacities.get('PROCESS')
        native_max_jobs = self.run_context.native_max_jobs
        memory_budget_mb = self.run_context.memory_budget_mb
        estimated_job_memory_mb = self.run_context.estimated_job_memory_mb

        # UX-16: explicit `is None` checks, not truthiness - see
        # _check_process_oversubscription's own comment on this.
        if builders is None or native_max_jobs is None or memory_budget_mb is None or estimated_job_memory_mb is None:
            return

        if native_max_jobs == 0:
            # BuildStream's own real "auto" sentinel (UX-16) - resolving
            # it needs a governing CPU-core count, same as
            # _check_process_oversubscription's own resolution (this is
            # BuildStream's own CPU-core-based behavior, not something
            # specific to the memory dimension). If neither is known,
            # skip rather than silently treat the literal 0 as "no
            # parallelism" - that would understate real memory demand,
            # the exact class of bug UX-16 fixed for the CPU check.
            governing_cores = (
                self.run_context.cpu_budget
                if self.run_context.cpu_budget is not None
                else self.run_context.host_cpu_count
            )
            if governing_cores is None:
                return
            resolved_native_max_jobs = min(governing_cores, 8)
            native_max_jobs_was_auto = True
        else:
            resolved_native_max_jobs = native_max_jobs
            native_max_jobs_was_auto = False

        estimated_demand_mb = builders * resolved_native_max_jobs * estimated_job_memory_mb

        if estimated_demand_mb > memory_budget_mb:
            logger.warning(
                "estimated memory demand: builders=%d x native max-jobs=%d%s x "
                "~%dMB/job = ~%dMB vs a declared memory budget of %dMB — risk of "
                "swap; this is a config-driven estimate, not a "
                "real per-task memory measurement",
                builders,
                resolved_native_max_jobs,
                " (resolved from BuildStream's own max-jobs=0 auto sentinel)" if native_max_jobs_was_auto else "",
                estimated_job_memory_mb,
                estimated_demand_mb,
                memory_budget_mb,
            )
            self.violations.append(
                {
                    'type': 'memory_oversubscription',
                    'builders': builders,
                    'native_max_jobs': resolved_native_max_jobs,
                    'native_max_jobs_was_auto': native_max_jobs_was_auto,
                    'estimated_job_memory_mb': estimated_job_memory_mb,
                    'estimated_demand_mb': estimated_demand_mb,
                    'memory_budget_mb': memory_budget_mb,
                }
            )

    def _compute_occupancy_ratio(self, horizon_us: int) -> Optional[float]:
        """UX-27: sum of real task slot-occupancy over the dispatch
        capacity that was available for the whole run.

        Denominator is `builders` (dispatch slots), not a CPU core count:
        the numerator is slot-time, so this is dimensionally a slot
        utilisation, and `builders` is the one capacity `bga` genuinely
        knows for every run. None - never fabricated - when either input
        is missing.
        """
        if not self.run_context or horizon_us <= 0:
            return None
        builders = self.run_context.resource_capacities.get('PROCESS')
        if not builders or builders <= 0:
            return None
        occupied_us = sum(task.dur_us for task in self.normalized_tasks)
        return occupied_us / (horizon_us * builders)

    def _build_capacity_verdict(self) -> dict:
        """UX-35: a small, already-decided summary of this run's capacity
        situation, for consumers that must not re-derive it.

        `checks_ran` is the load-bearing field: "the checks ran and found
        no oversubscription" and "the checks could not run at all" look
        identical from `violations` alone, and advice conditioned on the
        second as if it were the first is exactly the failure this task
        exists to fix.
        """
        types = {v.get('type') for v in self.violations}
        skipped = list(getattr(self, 'capacity_check_skipped_inputs', []) or [])
        over = bool(types & {'resource_oversubscription', 'dispatch_oversubscription'})
        under = 'resource_undersubscription' in types
        return {
            'verdict': _capacity_verdict_sentence(over, under, skipped, getattr(self, 'run_context', None)),
            'oversubscribed': over,
            'undersubscribed': under,
            'checks_ran': not skipped,
            'skipped_inputs': skipped,
        }

    def _build_duration_resolution(self) -> dict:
        """`UX-740`: the tasks this run's epsilon grid published as zero.

        Absent (`{}`) when none were, which is a fact about the run -
        `underutilized_intervals`' rule. A count of elements rather than
        a share, and the epsilon beside it, because "unmeasurable"
        without the resolution is not a statement.
        """
        epsilon_us = self.run_context.trace_epsilon_us if self.run_context else 50000
        erased = spans_below_resolution(self.trace.spans if self.trace else [], epsilon_us)
        if not erased:
            return {}
        elements = sorted({key.split("|", 1)[0] for key in erased})
        return {
            "epsilon_us": epsilon_us,
            "element_count": len(elements),
            "elements": elements,
            "tasks": sorted(erased),
            "note": (
                f"{plural(len(elements), 'element')} ran for less than half this capture's "
                f"{qty.duration(epsilon_us)} resolution, so every duration and share computed for them "
                f"is published as zero. They are unmeasurable at this epsilon, not instantaneous."
            ),
        }

    def _build_capacity_model_note(self) -> str:
        """UX-13: `LB`/`Efficiency Score` are correctly computed per spec
        Part 16, but only ever certify against this run's *recorded*
        resource capacities (`builders`/`fetchers`/`pushers`) - not real
        host CPU cores. Native build-system parallelism (`--max-jobs`) is
        a separate axis LB's own math does not model (see UX-09's real
        evidence this can matter, and UX-14 for why `bga sweep`/`replay`
        share the same blind spot). Always returns a note - even when
        UX-12's `native_max_jobs`/`host_cpu_count` aren't available, a
        reader still shouldn't assume a high Efficiency Score means no
        further gains exist on this host. Enriched with this run's own
        real numbers when UX-12's `resource_oversubscription` violation
        fired for it, computed here (not in the report formatter) so
        `--format json` and `--format text` both see the same value from
        a single source of truth.
        """
        oversub = next(
            (v for v in self.violations if v.get('type') == 'resource_oversubscription'),
            None,
        )
        if oversub:
            if oversub.get('capacity_source') == 'declared_cpu_budget':
                ceiling_desc = f"your declared CPU budget of {oversub.get('governing_cores')} cores"
            else:
                ceiling_desc = f"a {oversub.get('governing_cores')}-core host"
            return (
                f"This run shows real resource oversubscription (builders="
                f"{oversub.get('builders')} x native max-jobs={oversub.get('native_max_jobs')} "
                f"= {oversub.get('actual_demand')} processes vs {ceiling_desc}) — LB/Efficiency "
                f"Score certify against recorded resource capacities, not real host CPU cores "
                f"(or your declared budget), so Efficiency Score may overstate real efficiency "
                f"here."
            )
        note = (
            "LB/Efficiency Score certify against this run's recorded resource "
            "capacities (builders/fetchers/pushers), not real host CPU cores or any "
            "declared CPU budget — " + UNMODELED_AXIS_CLAUSE
        )
        # UX-29: a capacity guard that declined to run is indistinguishable,
        # in the report, from one that ran and found nothing - and until
        # UX-29 auto-recovered `native_max_jobs` from the wrapped log's own
        # recorded invocation, that was the state of every run the
        # documented pipeline produced. Say it, in the one note that is
        # always printed.
        if getattr(self, 'capacity_check_skipped_inputs', None):
            note += (
                " Capacity checks (over/under-subscription, memory) did not run for "
                "this run — missing: "
                + _inputs_said(self.capacity_check_skipped_inputs, self.run_context)
                + ". They are inert here, not passing; a wrapped log records "
                "--max-jobs on its own first line, or declare the missing "
                "value explicitly at extraction time."
            )
        return note

    def analyze(self, run_dir: Optional[Path] = None, section: Optional[str] = None) -> AnalysisResult:
        """
        Perform complete analysis.

        `section` (UX-47) names the report section the caller is going to
        render, letting the pipeline skip stages that section does not
        consume. Omitting it - the default, and what every programmatic
        caller does - runs every stage, so `analyze`'s own output is
        byte-for-byte what it always was. See `_SECTION_STAGES`.

        Executes the full pipeline:
        1. Trace normalization (M0)
        2. Occupancy analysis (M0)
        3. Graph analysis (M1)
        4. Attribution (M2)
        5. Floors computation (M3)
        6. CPU utilization analysis (M4)
        7. Advanced diagnostics (M5)
        8. Structural analysis (M6)

        Args:
            run_dir: Path to run directory (uses instance run_dir if not provided)

        Returns:
            AnalysisResult with all computed metrics
        """
        # Load data if needed
        if run_dir is not None:
            self.load(run_dir)
        elif self.run_dir is not None and (self.run_context is None or self.graph is None or self.trace is None):
            self.load()

        if self.normalized_tasks is None or len(self.normalized_tasks) == 0:
            self.normalize()

        result = AnalysisResult()

        # Set run_id and total_duration from context/trace. Previously
        # read a `run_id`/`uuid` attribute RunContext has never actually
        # defined (always '' in practice) - now the real run-identity
        # manifest_hash (P1-37), when available.
        result.run_id = self._run_id()
        # UX-95: the run *instance*, beside the run *identity*. Two fdsdk
        # captures taken 100 minutes apart, of different workflow runs
        # and 28 seconds apart in total duration, both print
        # `Run: f12a845e2327de7a...` - because the identity hash is
        # stable across captures of the same project and targets by
        # design (UX-07). Nothing in either report could tell them apart,
        # which is exactly the situation the UX-81 baseline history now
        # creates every week.
        result.run_instance = _run_instance(self.run_context, self.loaded_from)
        # `UX-407`: what the restructuring projection needs. The
        # join in `bga/report/json.py` already runs `correlate()`; it
        # could not compute the *replay* without the normalized tasks
        # and the run context, so the finding reached the document with
        # `projection: null` and its whole point - the prize, replayed
        # rather than guessed - stayed at the terminal.
        #
        # Held on the result rather than passed through, for the reason
        # `plane2_report` is (`UX-215`): the join reads the finished
        # analysis document, which does not exist at this point.
        result.normalized_tasks = self.normalized_tasks
        result.run_context = self.run_context
        vars(result)['dependencies'] = self.graph.dependencies if self.graph else None

        # Compute horizon for total duration
        occupancy_stats = compute_occupancy_stats(self.normalized_tasks)
        horizon_us = occupancy_stats.get('horizon_us', 0)

        # Total Duration (Part 4.3): the spec's own preferred definition
        # is the run's real wall-clock window (run_context.wall_start/
        # wall_end); the tracked-task horizon is explicitly marked
        # "reduced provenance" - a fallback for when wall-clock bounds
        # aren't available, not the primary definition. Using the horizon
        # unconditionally (as before) understated real wall-clock time
        # whenever meaningful pre-task overhead exists (BuildStream's own
        # startup, large sandbox-staging cost) - confirmed via a real run
        # where the reported Total Duration was 4.0s against a real 7.6s
        # wall clock (docs/backlog/scenarios/UX-0010-total-duration-excludes-pre-
        # task-overhead.md). UNTRACKED_HEAD/UNTRACKED_TAIL (computed
        # above in _compute_attribution) are already wall-clock-relative,
        # so this also makes the Attribution Breakdown's percentages
        # (each category / total_duration_us) sum to 100% again, per Part
        # 12's exact identity (UNTRACKED_HEAD + task-horizon attribution
        # + UNTRACKED_TAIL == wall_clock).
        if self.run_context and self.run_context.wall_start_us is not None and self.run_context.wall_end_us is not None:
            wall_clock_us = self.run_context.wall_end_us - self.run_context.wall_start_us
            result.total_duration_us = wall_clock_us
            # Part 13: "wall_clock >= H is a provenance/containment
            # relationship" - a real violation of this (not just an
            # unlikely edge case) is exactly the symptom a corrupted
            # timestamp reconstruction produces (see UX-06's raw-log
            # elapsed-time bug), so it's reported, not silently ignored.
            if wall_clock_us < horizon_us:
                logger.warning(
                    "Wall clock (%dus) is less than task horizon (%dus) — "
                    "this violates Part 13's containment relationship and "
                    "usually indicates corrupted timestamp reconstruction",
                    wall_clock_us,
                    horizon_us,
                )
                self.violations.append(
                    {
                        'type': 'wall_clock_containment',
                        'invariant': 'Part 13',
                        'wall_clock_us': wall_clock_us,
                        'horizon_us': horizon_us,
                    }
                )
        else:
            result.total_duration_us = horizon_us

        self._check_process_oversubscription()
        self._check_memory_oversubscription()

        # Pipeline overhead (P4-14, non-spec additive signal) - see
        # docs/backlog/tasks/P4-14-cache-query-overhead-visibility.md
        result.pipeline_overhead = self._compute_pipeline_overhead(result.total_duration_us)

        # UX-110: the resolution of every duration above, from the run's
        # own two measurements of each task - see
        # docs/backlog/scenarios/UX-0110-plane-1-under-reports-a-task-it-flushed-late.md
        result.timestamp_agreement = self._compute_timestamp_agreement()

        # Element-kind summary (P4-12 Direction 3, non-spec additive
        # signal) - see docs/backlog/tasks/P4-12-element-kind-based-heuristics.md
        result.element_kind_summary = self._compute_element_kind_summary()

        # Occupancy analysis (M0)
        occupancy_stats = compute_occupancy_stats(self.normalized_tasks)
        result.occupancy = {
            'average_concurrency': occupancy_stats['average_concurrency'],
            'peak_concurrency': occupancy_stats['peak_concurrency'],
            'horizon_start_us': occupancy_stats['horizon_start'],
            'horizon_end_us': occupancy_stats['horizon_end'],
            'horizon_us': occupancy_stats['horizon_us'],
            'idle_us': occupancy_stats['idle_us'],
            'resource_occupancy': {str(k): v for k, v in occupancy_stats['resource_occupancy'].items()},
            'peak_resource_occupancy': {str(k): v for k, v in occupancy_stats['peak_resource_occupancy'].items()},
        }

        # Graph analysis (M1) - computed once and reused by _compute_floors/
        # _compute_attribution below (P1-21) instead of each recomputing it
        # independently (previously 3x per analyze() call, tripling the
        # cost of compute_reachability inside it - the single largest
        # remaining hotspot after P1-16's fix).
        graph_analysis = None
        if self.graph:
            graph_analysis = analyze_graph(self.graph, self.normalized_tasks)
            built = built_elements(self.normalized_tasks)
            # UX-1575: cached elements restore in no time, so only built ones can make a mesh; no BUILD task, no claim.
            result.built_uids = frozenset(built)
            built_slack = {u: v for u, v in graph_analysis['slack'].items() if u in built}
            # UX-1578: what each expensive element is a trigger for, over the elements this run built; none built, none ranked.
            result.upstream_exposure = upstream_exposure(
                self.graph,
                {u: d for u, d in compute_element_durations(self.normalized_tasks).items() if u in built},
                self._element_kind_lookup(),
            )
            result.signals = {
                # UX-288: `critical_path` is gone - it was exactly the
                # uids of `critical_path_detail`, in the same order.
                # The detail carries the path and everything about it.
                #
                # UX-345: and `critical_path_length` is gone too. It
                # held `compute_critical_path`'s *weighted* result - a
                # duration in microseconds - under a name and a
                # `count` declaration that both said "elements on the
                # chain", beside a sentence pointing at
                # `floors.t_infinity_observed` as the time. It was that
                # number, byte for byte, and so is
                # `structural.sensitivity.critical_path_us`: one
                # duration published three times, once falsely. The two
                # truthful names remain.
                'critical_path_detail': self._build_critical_path_detail(graph_analysis['critical_path']),
                'downstream_count': graph_analysis['downstream_count'],
                'rebuild_count': {u: graph_analysis['rekeyed'].count(u) for u in graph_analysis['downstream_count']},
                'slack': graph_analysis['slack'],
                # UX-70: is this build a chain or a mesh? The share of
                # elements with zero slack decides whether "optimize the
                # top element" is even meaningful advice - on a real
                # freedesktop-sdk capture it is 77%, and the third-ranked
                # element was worth 3.2% of the build rather than its
                # 17.7% share of the path.
                'zero_slack_share': (
                    sum(1 for v in built_slack.values() if v == 0) / len(built_slack) if built_slack else None
                ),
                'unweighted_depth': graph_analysis['unweighted_depth'],
                # UX-79: every element's measured duration, not just the
                # ones on the critical path. `critical_path_detail`
                # covers the path and `wall_clock_share_us` is amortized, so
                # until now nothing published "how long did this element
                # take" for an element off the path - which is exactly
                # what a marginal, per-element diff between two runs
                # needs, since a well-added element is off the path by
                # construction.
                'element_durations': dict(compute_element_durations(self.normalized_tasks)),
            }
            # UX-260: the same statistic `UX-259` gave blast radius,
            # over the other population a reader cannot know the scale
            # of. "Is 40s slow?" has no answer without it, and it is
            # the question every element section raises. Published
            # beside the durations rather than in `_compute_diagnostics`
            # - that runs before this dict exists.
            duration_shape = distribution(result.signals['element_durations'].values())
            if duration_shape:
                steps = qty.duration_steps(result.signals['element_durations'].values())
                result.signals['element_duration_distribution'] = {**duration_shape, **steps}
            # UX-74: one ~60-minute capture used to yield exactly one
            # finding, on a graph where 77% of elements have zero slack -
            # so the chain re-forms the moment anything shrinks and the
            # second finding cost another full build. The projection
            # below is a bounded handful of longest-path recomputes
            # (0.40 ms each on a real 126-element graph, 17 ms in total)
            # over data already in hand.
            result.signals.update(
                self._build_optimization_outlook(
                    graph_analysis['critical_path'],
                    result.total_duration_us,
                    result.signals['critical_path_detail'],
                )
            )
            vars(result)['joint_alone_us'] = getattr(self, '_joint_alone_us', None)

        # UX-92: what the cache did. Outside the graph-analysis block
        # above because it needs neither a critical path nor
        # `--diagnostics` - BuildStream's own Pipeline Summary carries
        # the counts, and on an incremental build (which round 6
        # established is every real CI build) the cache is the dominant
        # efficiency mechanism while every other signal here describes
        # only the work that was not cached. Absent rather than
        # zero-filled when the capture records no Pipeline Summary.
        # `UX-897`: the host's own interface counters over the build's
        # span, so "40% of this build was transfer" gains the rate that
        # says whether the link was the cause. Absent on any capture
        # without a host-samples series, which is where the clause
        # disappears rather than printing a zero.
        cache_accounting = compute_cache_accounting(
            self.run_context,
            self.graph,
            self.normalized_tasks,
            result.total_duration_us,
            network_bytes=self._network_bytes(),
        )
        if cache_accounting:
            result.signals['cache'] = cache_accounting

        # UX-1327: which junction's elements built, cached and held the path.
        result.by_junction = self._compute_by_junction(result.signals.get('critical_path_detail'))

        # UX-47: which of the stages below this report section actually
        # renders. `section=None` (the `analyze` command, and every
        # programmatic caller) runs all of them, so the full report is
        # unaffected; a narrow subcommand no longer pays for stages it
        # discards. `bga graph` was spending the entire cost of
        # attribution to render a dependency graph.
        stages = _SECTION_STAGES.get(section, _ALL_STAGES)

        # UX-200: the field's report was "bga analyze in bga snapshot
        # work for considerable several minutes, maybe progress here
        # would be great", and the pipeline had no instrumentation at
        # all - UX-183's five tickers all live outside it. `bga
        # snapshot` calls analyze in-process, so stderr is still the
        # user's terminal and these draw.
        #
        # Wrapped around each stage rather than threaded into it: no
        # phase grows an `if` around its own work, and a stage a section
        # skips draws nothing, because the ticker is inside the same
        # branch the work is.
        # Floors (M3)
        if 'floors' in stages:
            with progress.ticker("analyzing: floors") as tick:
                result.floors = self._compute_floors(graph_analysis)
                result.floors['capacity_model_note'] = self._build_capacity_model_note()
                tick.step()

        # Attribution (M2) - `UX-42` documents this one as quadratic per
        # gap, which is where the minutes actually go.
        if 'attribution' in stages:
            with progress.ticker(
                "analyzing: attribution", total=len(self.graph.elements) if self.graph else None
            ) as tick:
                result.attribution = self._compute_attribution(graph_analysis)
                tick.step(len(self.graph.elements) if self.graph else 1)

        # CPU Utilization (M4)
        if 'utilisation' in stages:
            with progress.ticker("analyzing: utilisation") as tick:
                result.utilisation = self._compute_utilization(occupancy_stats)
                tick.step()
            # UX-676: and the same axis read in cores rather than slots.
            # Here rather than beside `memory_envelope` in `cli.py`: the
            # host was sampled on every capture, so gating this on
            # Plane 2 would hide the one series that answers "were the
            # cores busy" on exactly the captures that have nothing else
            # (`UX-675`'s own argument, one layer up).
            envelope = self._compute_utilization_envelope()
            result.utilization_envelope = envelope.get("envelope") or {
                "available": False,
                "absence": envelope.get("absence"),
            }
            result.underutilized_intervals = envelope.get("underutilized_intervals") or []
            result.overcommitted_intervals = envelope.get("overcommitted_intervals") or []
            result.swapped_windows = envelope.get("swapped_windows") or []
            from .utilisation import over_time

            result.build_over_time = over_time.compute(
                self.normalized_tasks,
                (graph_analysis or {}).get('critical_path') or [],
                self.read_host_samples(),
                ((self.run_context and self.run_context.resource_capacities) or {}).get('PROCESS'),
                result.utilization_envelope.get("cores"),
            )

        # Advanced Diagnostics (M5)
        if 'diagnostics' in stages:
            with progress.ticker("analyzing: diagnostics") as tick:
                result.signals.update(self._compute_diagnostics(occupancy_stats, graph_analysis))
                self._keep_rankings(result)
                tick.step()

        # Structural Analysis (M6)
        if 'structural' in stages:
            with progress.ticker("analyzing: structural") as tick:
                result.structural = self._compute_structural_analysis()
                tick.step()

        # Violations
        result.violations = self.violations

        # UX-35: publish the capacity verdict the checks above already
        # reached, so the report layer can condition its next-step hints
        # on it instead of deriving a second, independent capacity
        # formula (UX-17's own resolved rule).
        result.capacity_verdict = self._build_capacity_verdict()

        # `UX-740`: and which durations this run's grid could not express
        # at all. Absent when none - the run had none, not the tool had
        # nothing to say.
        result.duration_resolution = self._build_duration_resolution()

        # Confidence (Part 33) - rendered by the full report only (both
        # formatters gate it on `section is None`), and it consumes
        # attribution and floors, so computing it for a narrow section
        # would reintroduce exactly the cost this gating removes.
        if 'confidence' in stages:
            with progress.ticker("analyzing: confidence") as tick:
                result.confidence = self._compute_confidence(graph_analysis, result.attribution, result.floors)
                tick.step()

        # UX-1401: the full report only - a section renders no findings to carry it.
        if section is None:
            from .edge_whatif import proposals

            ordering = any(isinstance(v, dict) and v.get('type') == 'ordering_violation' for v in self.violations or [])
            result.pruning_edges = proposals(
                self.graph, self.replay_scheduler, "the trace has ordering violations" if ordering else None
            )

            from .findings import DIAGNOSIS_CAPACITY_BOUND, diagnose

            if diagnose(result)['diagnosis'] == DIAGNOSIS_CAPACITY_BOUND:
                blast = (result.signals or {}).get('blast_radius') or {}
                fixed = {u for u, b in blast.items() if b.get('is_foundation') or b.get('is_structural_kind')}
                graph = self.graph
                result.slot_savings = slot_saving.ranking(
                    self.replay_scheduler,
                    graph.dependencies if graph else (),
                    element_order(graph) if graph else {},
                    fixed,
                )

        self.analysis_result = result
        return result

    def _compute_by_junction(self, critical_path_detail) -> Optional[dict]:
        if not self.graph:
            return None
        name = junction_project_name(self.loaded_from)
        return compute_by_junction(self.graph, self.normalized_tasks, critical_path_detail, name)

    def _compute_timestamp_agreement(self) -> dict:
        """UX-110: what the run's two independent measurements of each
        task's duration said, plus the one number a reader needs from
        them - how long the *shortest* task in this run was, against how
        far a duration here can be from the truth.

        A read-lag of a second is nothing on a ten-minute compile and
        everything on a three-second task, so the resolution alone does
        not say whether it matters; the ratio does.
        """
        agreement = getattr(self.run_context, "timestamp_agreement", None) if self.run_context else None
        if not agreement or not agreement.get("tasks_compared"):
            return {}
        resolution_s = self.run_context.plane1_resolution_s
        durations = [span.dur_us / 1e6 for span in (self.trace.spans if self.trace else []) if span.dur_us]
        # The lag is a fixed number of seconds, so whether it matters is
        # a question about each task's own length. Counted at a stated
        # share rather than left for the reader to divide.
        material = [d for d in durations if resolution_s and d and resolution_s / d > _RESOLUTION_MATERIAL_SHARE]
        # UX-341: `run-context.json` records these four in seconds and
        # is an input with its own conventions; the payload is in µs,
        # like every other duration it publishes. The conversion is
        # here, at the boundary, rather than in four readers.
        published = {k: v for k, v in agreement.items() if k not in ("note", "worst_shortfall_s", "worst_excess_s")}
        return {
            **published,
            "worst_shortfall_us": _s_to_us(agreement.get("worst_shortfall_s")),
            "worst_excess_us": _s_to_us(agreement.get("worst_excess_s")),
            "resolution_us": _s_to_us(resolution_s),
            "shortest_task_us": _s_to_us(min(durations)) if durations else None,
            "tasks_measured": len(durations),
            "tasks_where_material": len(material),
            "material_share": _RESOLUTION_MATERIAL_SHARE,
        }

    def _compute_pipeline_overhead(self, horizon_us: int) -> dict:
        """BuildStream's own top-level "main:core activity" pipeline
        phases (Query cache, Resolving elements, Loading elements,
        Initializing remote caches) are real work with a real elapsed
        cost - confirmed material on a real ~2000-element fully-cached
        rebuild (Query cache + Resolving elements together were ~87% of
        total wall time there - see
        docs/backlog/tasks/P4-14-cache-query-overhead-visibility.md's
        Verification Log), but they are not attributable to any
        individual element, only to the pipeline as a whole.
        `tools/bst_extract_run.py` extracts them into
        run-context.json's `pipeline_overhead` field; this is a thin
        pass-through plus a total/fraction-of-horizon summary - a
        deliberately coarse, one-number-per-phase signal, never a
        fabricated per-element breakdown (this codebase's "no silent
        correction" discipline).
        """
        entries = self.run_context.pipeline_overhead if self.run_context else []
        if not entries:
            return {}
        phases = [{'phase': e.get('phase', ''), 'elapsed_us': e.get('elapsed_us', 0)} for e in entries]
        total_us = sum(p['elapsed_us'] for p in phases)
        return {
            'phases': phases,
            'total_us': total_us,
            'fraction_of_horizon': (total_us / horizon_us) if horizon_us else None,
            'note': (
                'Not attributable to individual elements — BuildStream logs '
                'these as pipeline-level operations, not per-element tasks.'
            ),
        }

    def _build_critical_path_detail(self, critical_path: list[str]) -> list[dict]:
        """UX-33: per-element detail for every critical-path element, so
        the text report can name the whole chain instead of printing a
        bare length.

        The path itself (`signals['critical_path']`) was always
        computed and always correct; `bga/report/text.py` simply refused
        to print it above 5 elements - i.e. exactly when a reader cannot
        reconstruct it from memory. Naming what was already computed is
        the same fix `UX-25` applied to coverage-gate violations, and
        this carries the same two facts that fix found useful: the real
        measured duration (so a reader can see *which link* dominates)
        and whether the element is structural (`STRUCTURAL_ELEMENT_KINDS`,
        P4-12 - a `stack`/`import` on the path is real graph structure
        but has no build commands to speed up).

        `share_of_path` is each element's fraction of the summed
        critical-path durations, not of total build time - the path's
        own internal weighting is the question this answers ("where on
        the chain is the time?"). Elements with no measured task
        (structural ones typically) report `duration_us: 0` rather than
        being omitted, so the printed chain is the real chain.
        """
        if not critical_path:
            return []
        duration_by_uid: dict[str, int] = defaultdict(int)
        for task in self.normalized_tasks:
            duration_by_uid[task.task_key.element_uid] += task.dur_us
        kind_by_uid = self._element_kind_lookup()
        path_total_us = sum(duration_by_uid.get(uid, 0) for uid in critical_path)
        # UX-70: share of the path says what the chain is made of; it does
        # not say what changing an element is worth, because it holds the
        # rest of the graph fixed. On a real capture where 77% of elements
        # have zero slack, that assumption fails badly - `python3.bst`
        # holds 17.7% of the path and is worth 3.2% of the build.
        # Evaluated for the heaviest non-structural candidates only, since
        # each costs one longest-path recomputation.
        savings: dict[str, int] = {}
        if self.graph:
            # UX-1362: whatif's own durations, over every measured chain element, so one figure travels.
            whatif_durations = compute_element_durations(self.normalized_tasks)
            candidates = sorted(
                (uid for uid in critical_path if whatif_durations.get(uid)),
                key=lambda u: (kind_by_uid.get(u) in STRUCTURAL_ELEMENT_KINDS, -whatif_durations[u]),
            )
            savings = compute_realizable_savings(self.graph, whatif_durations, candidates)
        self._realizable_savings = savings
        return [
            {
                'element_uid': uid,
                'element_kind': kind_by_uid.get(uid, 'unknown'),
                'is_structural_kind': kind_by_uid.get(uid) in STRUCTURAL_ELEMENT_KINDS,
                'duration_us': duration_by_uid.get(uid, 0),
                'share_of_path': (duration_by_uid.get(uid, 0) / path_total_us if path_total_us else None),
                # None means "not evaluated" (structural, zero-duration, or
                # outside the evaluated candidates), never "no saving".
                'realizable_saving_us': savings.get(uid),
            }
            for uid in critical_path
        ]

    def _build_optimization_outlook(
        self,
        critical_path: list[str],
        total_duration_us: int,
        result_detail: Optional[list[dict]] = None,
    ) -> dict:
        """UX-74: what to do after the first fix, what the set is worth
        together, and what is waiting off the path.

        Three separate questions the report could already answer from one
        capture and did not:

        - **the horizon** - what becomes binding after each fix, so a
          user is not paying a full re-capture per finding;
        - **the joint saving** - whether the recommended set's savings
          add. On a chain they compose, on parallel branches they take a
          maximum, and only the simulation knows which. The report used
          to print three separate percentages and leave the reader to
          guess;
        - **the latent heavies** - elements worth nothing to fix today
          that are among the build's largest. On a real capture the 4th
          and 6th heaviest elements appear in no ranking at all.

        All three are structural projections over *this run's* measured
        durations, sharing `compute_realizable_savings`' convention that
        "fixed" means instant. The report is expected to say so.
        """
        if not self.graph or not critical_path:
            return {}
        durations: dict[str, int] = defaultdict(int)
        for task in self.normalized_tasks:
            durations[task.task_key.element_uid] += task.dur_us
        kind_by_uid = self._element_kind_lookup()
        structural = {uid for uid, kind in kind_by_uid.items() if kind in STRUCTURAL_ELEMENT_KINDS}
        horizon = compute_optimization_horizon(self.graph, dict(durations), excluded=structural)
        # Stashed for `_compute_structural_analysis`, which runs later in
        # the same `analyze()` (UX-74). Only elements whose saving is
        # realizable against *this* run's durations - the later horizon
        # steps are worth something only once the steps above them are
        # done, and feeding those to a batcher that simulates against the
        # baseline would reintroduce exactly the error `UX-44` removed:
        # ranking an element that cannot move the finish.
        self._realizable_candidates = [
            entry['element_uid']
            for entry in sorted(
                (d for d in (result_detail or []) if d.get('realizable_saving_us') and not d.get('is_structural_kind')),
                key=lambda d: -d['realizable_saving_us'],
            )
        ]
        recommended = [step['element_uid'] for step in horizon[:JOINT_SAVING_SET_SIZE]]
        # UX-3420: the terms of `sum_of_individual_us`, for the finding that prints the sum; not published.
        self._joint_alone_us = [compute_joint_saving(self.graph, dict(durations), [uid]) for uid in recommended]
        return {
            'optimization_horizon': horizon,
            'joint_saving': price_joint_saving(self.graph, dict(durations), horizon[:JOINT_SAVING_SET_SIZE])
            if recommended
            else None,
            'latent_heavies': compute_latent_heavies(
                dict(durations),
                critical_path,
                total_duration_us,
                structural,
            ),
        }

    def _element_kind_lookup(self) -> dict[str, str]:
        """uid -> element_kind, defaulting to the explicit "unknown"
        bucket (never silently omitted - P4-12's own Out of Scope: an
        unrecognized/absent kind must never be misclassified, only
        called out as genuinely unknown)."""
        if not self.graph:
            return {}
        return {e.uid: (e.element_kind or "unknown") for e in self.graph.elements}

    def _compute_element_kind_summary(self) -> dict:
        """Aggregate stats grouped by element_kind (P4-12 Direction 3,
        `bga graph --by-kind`) - count, total observed duration, average
        duration, per kind. Purely additive/presentational: reads
        already-computed per-task durations, changes no existing
        computation. See
        docs/backlog/tasks/P4-12-element-kind-based-heuristics.md.
        """
        if not self.graph:
            return {}
        duration_by_uid: dict[str, int] = defaultdict(int)
        for task in self.normalized_tasks:
            duration_by_uid[task.task_key.element_uid] += task.dur_us

        summary: dict[str, dict] = {}
        for elem in self.graph.elements:
            kind = elem.element_kind or "unknown"
            entry = summary.setdefault(kind, {"count": 0, "total_duration_us": 0})
            entry["count"] += 1
            entry["total_duration_us"] += duration_by_uid.get(elem.uid, 0)
        for entry in summary.values():
            entry["avg_duration_us"] = entry["total_duration_us"] / entry["count"] if entry["count"] else 0.0
        return summary

    def _compute_confidence(self, graph_analysis: Optional[dict], attribution: dict, floors: dict) -> dict:
        """
        Compute confidence metrics (Part 33) - see
        bga.validation.invariants.compute_confidence for the full
        computation. Thin orchestrator: appends the hard-gate-failure
        violations that function finds to self.violations (kept as a
        side effect here, at the call site, rather than inside the
        extracted function, so bga.validation.invariants.compute_confidence
        stays a pure function of its inputs - bga/floors/, bga/report/,
        bga/validation/ extraction, P1-15).
        """
        confidence, new_violations = compute_confidence(
            self.normalized_tasks,
            self.run_context,
            self.trace,
            self.graph,
            self.violations,
            getattr(self, '_attribution_segments', []),
            graph_analysis,
            attribution,
            floors,
        )
        self.violations.extend(new_violations)
        # UX-202: the band beside the score. `findings.py` already
        # derived it for its own headline; the evidence header needs it
        # too, and a viewer computing "is 0.87 high?" would be a second
        # copy of the thresholds. Additive, so no version bump
        # (`UX-190`'s rule).
        primary = confidence.get('primary')
        if isinstance(primary, (int, float)):
            from .findings import confidence_band

            confidence['band'] = confidence_band(primary)
        return confidence

    def _network_bytes(self) -> Optional[dict]:
        """`UX-897`: `{rx_bytes, tx_bytes, span_s}` from the run's
        host-samples series, or `None` when there is no series, no
        counters in it, or fewer than two samples carrying them."""
        read = self.read_host_samples()
        if not read:
            return None
        from .tools_dispatch import _import_tool

        tracer = _import_tool("tools.bst_native_build_tracer")
        return tracer.network_bytes(read) or None

    def read_host_samples(self) -> Optional[dict]:
        """`UX-675`'s raw `{header, samples}`, or `None`.

        `host-samples.jsonl` sits beside the run directory rather than
        inside it (`capture-layout/v1`), so the path is the run's
        parent. Shared by `_compute_utilization_envelope` (`UX-676`'s
        capped, ranked tables) and `UX-677`'s advisor, which joins this
        same raw series to each element's span directly rather than
        reading those tables as a proxy for it.
        """
        directory = self.loaded_from or self.run_dir
        if not self.run_context or not self.graph or not directory:
            return None
        from .run_store import HOST_SAMPLES_NAME
        from .tools_dispatch import _import_tool

        path = Path(directory).parent / HOST_SAMPLES_NAME
        if not path.is_file():
            return None
        return _import_tool("tools.bst_native_build_tracer").read_host_samples(str(path))

    def _compute_utilization_envelope(self) -> dict:
        """`UX-676`: the host CPU series, read against this run's caps."""
        from .utilisation import envelope as envelope_module

        read = self.read_host_samples()
        if read is None:
            directory = self.loaded_from or self.run_dir
            if not self.run_context or not self.graph or not directory:
                return {
                    "absence": "this analysis has no run context, graph or run directory to read a host series against"
                }
            return {"absence": "this capture has no host CPU series — it was taken before host sampling was added"}
        tasks = [
            {
                "element": task.task_key.element_uid,
                "start_us": task.start_us,
                "finish_us": task.finish_us,
                "ready_us": task.ready_us,
            }
            for task in self.normalized_tasks
        ]
        successors: dict = {}
        for edge in self.graph.dependencies:
            successors.setdefault(edge.predecessor, []).append(edge.successor)
        return envelope_module.compute(
            read,
            {
                "builders": (self.run_context.resource_capacities or {}).get('PROCESS'),
                "native_max_jobs": self.run_context.native_max_jobs,
                "tasks": tasks,
                "max_jobs": {element.uid: element.max_jobs for element in self.graph.elements},
                "successors": successors,
                "started_us": getattr(self.run_context, "wall_start_us", None),
            },
        )

    def _compute_utilization(self, occupancy_stats: dict) -> dict:
        """
        Compute CPU utilization analysis (M4, Part 30).

        Args:
            occupancy_stats: Occupancy statistics from sweep analysis

        Returns:
            Dict containing utilization metrics including:
            - effective_cpus
            - capacity_cpu_us
            - buckets (useful, idle, wasted, etc.)
            - oversubscription analysis
            - reconciliation error
        """
        if not self.utilization_analyzer or not self.run_context:
            return {}

        # Build task intervals from real, measured wall-clock job-slot
        # occupancy (task.dur_us - how long each task actually held a job
        # slot, real data). This is NOT a CPU-time measurement (P1-33) -
        # UtilizationAnalyzer's bucket totals (useful/wasted-retry/
        # wasted-rebuild) stay meaningful under this honest wall-clock-
        # occupancy interpretation regardless of whether real CPU
        # accounting is available; the capacity-derived metrics that
        # *would* require a genuine CPU measurement (capacity_cpu_us,
        # the *_pct properties, I9 reconciliation, Part 30.3's
        # oversubscription check) are gated on
        # UtilizationResult.cpu_accounting_available instead of
        # computed against this occupancy data as if it were CPU time.
        task_intervals = []
        for task in self.normalized_tasks:
            interval = {
                'task_key': str(task.task_key),
                'start_us': task.start_us,
                'end_us': task.finish_us,
                'cpu_usage_us': task.dur_us,
                # UX-48: `[ready_us, start_us)` is the window in which
                # this task was dependency-ready but had not been
                # dispatched - the evidence that distinguishes idle
                # capacity meaning "nothing could run" from idle
                # capacity meaning "nothing was scheduled". `ready_us`
                # is a real `max(finish(predecessors))` from
                # bga/normalize/timestamps.py, so no new capture or
                # graph plumbing is needed for the split.
                'ready_us': task.ready_us,
                # UX-2846: a fetch overlaps the builds without taking one of their CPUs.
                'holds_cpu': Resource.PROCESS in task.resources,
            }
            task_intervals.append(interval)

        # Convert occupancy segments to format expected by utilization analyzer
        occupancy_segments = []
        if 'segments' in occupancy_stats:
            for seg in occupancy_stats['segments']:
                # Segments are tuples: (start_us, end_us, active_tasks_set, resource_counts_dict)
                if isinstance(seg, tuple):
                    start_us, end_us, active_tasks, _ = seg
                else:
                    start_us = seg.start_us
                    end_us = seg.end_us
                    active_tasks = seg.active_tasks

                occupancy_segments.append(
                    {
                        'start_us': start_us,
                        'end_us': end_us,
                        'active_tasks': list(active_tasks),
                    }
                )

        # Run utilization analysis. UX-17: evidence source 1 (Part 30.3's
        # config-based oversubscription check) delegates to
        # _check_process_oversubscription's (UX-12) own already-computed
        # verdict - self.violations is already populated by the time this
        # runs (_check_process_oversubscription is called early in
        # analyze(), well before _compute_utilization).
        oversubscription_violation = next(
            (v for v in self.violations if v.get('type') == 'resource_oversubscription'),
            None,
        )
        util_result = self.utilization_analyzer.analyze(
            task_intervals=task_intervals,
            occupancy_segments=occupancy_segments,
            retry_tasks=compute_retry_tasks(self.normalized_tasks),
            rebuild_tasks=compute_rebuild_tasks(
                self.graph,
                self.normalized_tasks,
                self.historical_runs,
            ),
            oversubscription_violation=oversubscription_violation,
        )

        # Store result for later access
        self._utilization_result = util_result

        return util_result.to_dict()

    def _keep_rankings(self, result) -> None:
        """UX-3414: what the findings rank by and the payload does not repeat."""
        found = getattr(self, '_diagnostics_result', None)
        if found is None:  # nothing was diagnosed, so nothing to rank
            return
        result.downstream_ranking = [br.element_uid for br in found.top_downstream_elements[:5]]
        result.rebuild_distribution = blast_radius_distribution([br.rebuild_count for br in found.blast_radius])

    def _compute_diagnostics(self, occupancy_stats: dict, graph_analysis: dict) -> dict:
        """
        Compute advanced diagnostics (M5, Parts 20-29).

        Args:
            occupancy_stats: Occupancy statistics from sweep analysis
            graph_analysis: Graph analysis results

        Returns:
            Dict containing diagnostic metrics including:
            - wall_clock_share_us
            - ready_queue
            - blast_radius
            - criticality_probability
            - fetch_build_overlap
            - duration_variability
            - leaf_analysis
        """
        if not self.normalized_tasks or not graph_analysis:
            return {}

        # Get blame chain and critical path from attribution/graph
        blame_chain = None
        if hasattr(self, '_blame_chain'):
            # P1-22: was str(t) - t is a BlameChainNode with no __str__
            # override, so this produced default object-repr strings
            # (e.g. "<BlameChainNode object at 0x...>") that could never
            # match a real task_key string anywhere downstream. Every
            # on_blame_chain check in DiagnosticsAnalyzer was structurally
            # always False as a result.
            blame_chain = [str(t.task_key) for t in self._blame_chain]

        critical_path = graph_analysis.get('critical_path', [])
        slack = graph_analysis.get('slack', {})

        # Convert occupancy segments
        occupancy_segments = []
        if 'segments' in occupancy_stats:
            for seg in occupancy_stats['segments']:
                # Segments are tuples: (start_us, end_us, active_tasks_set, resource_counts_dict)
                if isinstance(seg, tuple):
                    start_us, end_us, active_tasks, _ = seg
                else:
                    start_us = seg.start_us
                    end_us = seg.end_us
                    active_tasks = seg.active_tasks

                occupancy_segments.append(
                    {
                        'start_us': start_us,
                        'end_us': end_us,
                        'active_tasks': list(active_tasks),
                    }
                )

        # Resource capacities
        resource_caps = {}
        if self.run_context:
            resource_caps = self.run_context.resource_capacities or {}

        # Requested targets, from the graph's own requested_target markers.
        # Previously hardcoded to None, which made compute_leaf_analysis's
        # `if not requested_targets: reachable_from_targets = <everything>`
        # fallback fire unconditionally - every element was treated as
        # "required by target" regardless of what the graph actually
        # declared, so no leaf could ever be flagged deferrable (P1-11).
        requested_targets = None
        if self.graph:
            explicit_targets = {elem.uid for elem in self.graph.elements if elem.requested_target}
            requested_targets = explicit_targets or None

        # `UX-565`: Part 29's history, from the store this run was
        # captured into - `None` for a run analysed outside one.
        # Imported here because `store_aggregate` reaches `compare`,
        # which imports this module.
        from .store_aggregate import element_history

        history = element_history(self.loaded_from, compute_element_durations(self.normalized_tasks))
        historical_durations = history["durations"] if history else None

        # Run diagnostics analysis
        diag_result = analyze_diagnostics(
            normalized_tasks=self.normalized_tasks,
            graph_analysis=graph_analysis,
            blame_chain=blame_chain,
            critical_path=critical_path,
            slack=slack,
            occupancy_segments=occupancy_segments,
            resource_capacities=resource_caps,
            requested_targets=requested_targets,
            historical_durations=historical_durations,
        )

        # Store for later access
        self._diagnostics_result = diag_result

        # Convert to signals dict format
        signals = {}
        kind_by_uid = self._element_kind_lookup()
        # UX-288: one task per element, for the deferral-risk rule.
        _task_by_uid = {t.task_key.element_uid: t for t in self.normalized_tasks}

        # Wall-clock share (Part 20)
        if diag_result.wall_clock_shares:
            # UX-345: `wall_clock_share_us` is what the producer calls
            # it and what it is - a task's marginal share of active wall
            # time, *in microseconds*. It was published as
            # `wall_clock_share` and declared a `share`, so the page
            # put 20,433,333.33 through `format.js`'s share branch and
            # printed "2043333333.0%". Found by the guard this item
            # asked for, on its first run.
            signals['wall_clock_share_us'] = {s.task_key: s.wall_clock_share_us for s in diag_result.wall_clock_shares}
            # UX-1194: each task's own duration, so a duration threshold beside the share reads a duration.
            signals['task_durations_us'] = {str(t.task_key): t.dur_us for t in self.normalized_tasks}

        # Ready queue (Part 21)
        if diag_result.ready_queue:
            signals['ready_queue'] = {
                # UX-1273: with no recorded capacities the count is every dependency-ready task.
                'counts': 'builder_free' if resource_caps else 'dependency_ready',
                'average_depth': diag_result.ready_queue.average_depth,
                'peak_depth': diag_result.ready_queue.peak_depth,
                'nonzero_fraction': diag_result.ready_queue.nonzero_fraction,
            }

        signals.update(_blast_signals(diag_result, kind_by_uid, self.graph.foundation if self.graph else frozenset()))

        # `UX-681`: fan-in, the mirror of the blast radius above.
        signals.update(_fan_in_signals(self.graph, kind_by_uid))

        # Criticality probability (Part 26)
        if diag_result.criticality_probabilities:
            signals['criticality_probability'] = {
                cp.element_uid: {
                    'probability': cp.probability,
                    'observed_critical': cp.observed_critical,
                    'slack_us': cp.observed_slack_us,
                    # P4-12 Direction 1/2 (non-spec, additive, presentation
                    # only) - see the blast_radius block above.
                    'element_kind': kind_by_uid.get(cp.element_uid, 'unknown'),
                    'is_structural_kind': kind_by_uid.get(cp.element_uid) in STRUCTURAL_ELEMENT_KINDS,
                }
                for cp in diag_result.criticality_probabilities
            }

        # Fetch/build overlap (Part 28)
        if diag_result.fetch_build_overlap:
            signals['fetch_build_overlap'] = {
                'overlap_us': diag_result.fetch_build_overlap.overlap_us,
                'fetch_prefix_us': diag_result.fetch_build_overlap.fetch_only_prefix_us,
                'build_suffix_us': diag_result.fetch_build_overlap.build_only_suffix_us,
                'fraction': diag_result.fetch_build_overlap.overlap_fraction,
            }

        # Duration variability (Part 29)
        if diag_result.duration_variability:
            signals['duration_variability'] = {
                dv.task_class: {
                    'mean_us': dv.mean_us,
                    # `p50_us` is `median_us` computed a second way and
                    # equal for every n, so it is not published twice.
                    'median_us': dv.median_us,
                    'p75_us': dv.p75_us,
                    'p95_us': dv.p95_us,
                    'coefficient_of_variation': dv.coefficient_of_variation,
                    'samples': dv.sample_count,
                    'high_variability': dv.high_variability_warning,
                    # Which machine's runs these are, on every row: a
                    # sample count with no class is a figure a reader
                    # cannot check against `UX-186`'s refusal.
                    'host_class': history['host_class'],
                }
                for dv in diag_result.duration_variability
            }

        # Leaf analysis (Part 24)
        if diag_result.leaf_analysis:
            # UX-288: `leaves` is gone. It was exactly `leaves_detail`'s
            # keys - measured identical on the 1,202-element run - and a
            # consumer meeting both had nothing telling it which was
            # authoritative if they ever disagreed.
            signals['leaf_analysis'] = {
                'deferrable_count': len(diag_result.deferrable_leaves),
                # P4-12 Direction 2 / P4-15 Direction 2 (linked - see
                # docs/backlog/tasks/P4-12-element-kind-based-heuristics.md's
                # "Related tasks"): per-leaf element_kind, additive, never
                # changes is_leaf/is_potentially_deferrable above (which
                # stay real, directly-observed graph facts) - a `junction`/
                # `stack` leaf's own recorded duration (if any) isn't real
                # compute work, flagged here so a reader can weigh it
                # accordingly rather than bga silently doing so for them.
                'leaves_detail': {
                    la.element_uid: {
                        'element_kind': kind_by_uid.get(la.element_uid, 'unknown'),
                        'is_structural_kind': kind_by_uid.get(la.element_uid) in STRUCTURAL_ELEMENT_KINDS,
                        'is_potentially_deferrable': la.is_potentially_deferrable,
                        # UX-288: the structural analyzer's duration-risk
                        # verdict for this leaf, which it has always
                        # computed and never published (`deferral_risk`
                        # reached the payload with zero keys). It is a
                        # *different* judgement from
                        # `is_potentially_deferrable`, which is a graph
                        # fact: measured on the 1,202-element run they
                        # disagree 8 against 134, by design. Publishing
                        # it here is what lets `structural.deferrability`
                        # stop republishing the leaf membership.
                        # UX-288: the structural analyzer's risk verdict,
                        # from the rule both stages share
                        # (`structural.models.deferral_risk_for`). It is a
                        # *different* judgement from
                        # `is_potentially_deferrable` above, which is a
                        # graph fact: measured on the 1,202-element run
                        # they disagree 8 against 134, by design. One asks
                        # "could this be deferred at all", the other "is
                        # it cheap enough to be worth it".
                        #
                        # Applied here rather than joined from the
                        # structural stage, because reaching across made
                        # the answer depend on which sections were asked
                        # for - `--section diagnostics` produced `None`
                        # where a full run produced `medium`, for the same
                        # leaf of the same run. `test_section_stage_gating`
                        # caught it.
                        'deferral_risk': deferral_risk_for(
                            getattr(_task_by_uid.get(la.element_uid), 'kind', 'BUILD'),
                            getattr(_task_by_uid.get(la.element_uid), 'dur_us', None),
                        ),
                    }
                    for la in diag_result.leaf_analysis
                    if la.is_leaf
                },
            }

        return signals

    def _compute_structural_analysis(self) -> dict:
        """
        Compute structural analysis (M6, Parts 31-39).

        Returns:
            Dict containing structural metrics including:
            - metrics (graph topology, critical path structure, parallelism)
            - bottleneck (choke points, resource contention)
            - parallelism (level-by-level profile)
            - sensitivity (improvement opportunities)
            - deferrability (leaf deferral analysis)
        """
        if not self.graph or len(self.normalized_tasks) == 0:
            return {}

        # Create task dictionary keyed by element UID (extract from task_key)
        #
        # UX-50: this comprehension keeps one task per element, and a real
        # BuildStream element has at least two (FETCH and BUILD) - so
        # whichever arrived last won, and when that was the FETCH the
        # structural analyzer saw a zero-duration element. On a real
        # capture the build's two heaviest elements were both read as
        # 0.00s, which dropped them from the improvement ranking and
        # understated the critical path by 9 seconds. It struck some runs
        # and not others, purely on task ordering.
        #
        # The dict itself is kept (it is the element *set*, and carries
        # `resource_profile` for bottleneck analysis), but durations come
        # from an explicit per-element map passed alongside it, so no path
        # computation depends on which task happened to win.
        #
        # UX-53: that map is `compute_element_durations`, the same one
        # `analyze_graph` feeds to `compute_critical_path`. UX-50 built a
        # second one here by *summing* an element's tasks, which made
        # `structural.sensitivity.critical_path_us` and
        # `floors.t_infinity_observed` two different numbers for the same
        # quantity - 22% apart on this repository's oldest fixture, and on
        # any real capture, where every element has a FETCH as well as a
        # BUILD.
        tasks_dict = {t.task_key.element_uid: t for t in self.normalized_tasks}
        element_durations = compute_element_durations(self.normalized_tasks)
        # UX-60: the same two-stage split `analyze_graph` uses for the
        # floor, so `sensitivity.critical_path_us` and
        # `floors.t_infinity_observed` keep agreeing - which `UX-52`
        # established they must, and which two separate traversals make
        # easy to break.
        stages = compute_element_stage_durations(self.normalized_tasks)
        work_durations = {uid: work for uid, (_head, work) in stages.items()}
        head_durations = {uid: head for uid, (head, _work) in stages.items() if head}

        # Initialize structural analyzer
        from bga.structural.analyzer import build_edg

        edg = build_edg(self.graph)
        structural_analyzer = StructuralAnalyzer(
            edg,
            tasks_dict,
            element_durations={
                uid: work_durations.get(uid, element_durations.get(uid, 0))
                for uid in set(element_durations) | set(work_durations)
            },
            element_head_durations=head_durations,
            built_elements={
                t.task_key.element_uid
                for t in self.normalized_tasks
                if getattr(t.task_key.task_kind, 'value', t.task_key.task_kind) == 'BUILD' and t.dur_us > 0
            },
        )

        # Run full structural analysis
        result = structural_analyzer.run_full_analysis(historical_runs=None)
        # UX-288: stashed the way `_diagnostics_result` is, so
        # `_join_deferral_risk` can reach the per-leaf risk verdict this
        # analyzer computes and the payload used to drop.
        self._structural_result = result

        # Stack-consolidation advisory (P4-15 Direction 1, non-spec
        # additive signal) - purely structural, no timing data used or
        # changed. See docs/backlog/tasks/P4-15-stack-consolidation-heuristic.md.
        from bga.structural.consolidation import find_consolidation_candidates

        consolidation_candidates = find_consolidation_candidates(self.graph)

        # Batch-opportunity map-reduce simulation (UX-20, non-spec
        # additive signal): partitions sensitivity's own top candidates
        # into independently-fixable groups (no ancestor/descendant
        # relationship) and simulates the *combined* effect of fixing
        # each group at once - distinct from sensitivity's own
        # per-element proxy scores, which never simulate a combined
        # effect. See bga/structural/batching.py's own module docstring.
        # UX-34: a `stack` or `import` element has no build commands, so
        # ranking it in a list titled "what to fix first" is not an
        # action a reader can take - and on real projects those two
        # kinds took the top two slots on every run tested, at
        # sensitivity 1.00, because a structural element sitting on the
        # critical path genuinely does have sensitivity 1.00 by the
        # metric's own definition. Key Findings already tags them
        # (`STRUCTURAL_ELEMENT_KINDS`, P4-12; the same tagging `UX-25`
        # applies to coverage violations); this applies it here, in the
        # one list explicitly about what to go and edit.
        #
        # Filtered, not dropped: the omitted entries move to their own
        # key rather than vanishing (`UX-26`'s house pattern), and
        # because `compute_sensitivity` returns ten candidates while
        # only five are published, filtering surfaces the next *real*
        # candidate instead of shortening the list.
        kind_by_uid = self._element_kind_lookup()
        actionable_opportunities = []
        omitted_structural_opportunities = []
        # UX-1362: the ceiling capped every element at the graph's smallest positive slack (1.0 s on
        # fdsdk, held by components/diffutils.bst); the ranking is whatif's realizable saving instead.
        cp_us = result.sensitivity.critical_path_us
        ranked = _rank_by_realizable_saving(
            getattr(self, '_realizable_savings', None), cp_us, compute_element_durations(self.normalized_tasks)
        )
        if ranked is None:
            ranked = [(key, score, int(score * cp_us)) for key, score, _pct in result.sensitivity.top_opportunities]
        for entry in ranked:
            uid = entry[0]
            if kind_by_uid.get(uid) in STRUCTURAL_ELEMENT_KINDS:
                omitted_structural_opportunities.append(
                    {'element': uid, 'element_kind': kind_by_uid.get(uid, 'unknown')}
                )
            elif len(actionable_opportunities) < 5:
                # `UX-343`: a row, not a positional tuple. The schema has
                # declared these columns by name since `UX-290`
                # (`element_uid`, `sensitivity`, `saving_us`) while the
                # payload published `(key, score, score * 100)` - so the
                # third column's name, its declared unit and its value
                # disagreed three ways, and the first two columns were
                # nameless positions a reader had to count.
                #
                # `saving_us` is now what the column says it is: the
                # seconds this element could take off the finish, which
                # is what the text report was computing at its own print
                # site from `score` and the path length.
                actionable_opportunities.append(
                    {
                        'element_uid': entry[0],
                        'sensitivity': entry[1],
                        'saving_us': entry[2],
                    }
                )

        batch_opportunities = {'groups': [], 'omitted_zero_savings_groups': [], 'serialized_pairs': []}
        if self.replay_scheduler is not None:
            from bga.structural.batching import compute_batch_opportunities, serialize_batch_opportunities

            # Same UX-34 reasoning applies transitively to batching and
            # to its `serialized_pairs` byproduct, both of which are
            # derived purely from this candidate list: "fixing" a
            # structural element means eliminating a zero-duration task,
            # which by construction can never change the replayed
            # makespan.
            # UX-74: fed from the horizon's own ranking when it exists.
            # `top_opportunities` scores `min(duration, next_binding_gap)`,
            # which saturates: on a real capture all five candidates
            # scored an identical 0.0316, so this list was five elements
            # of one chain and `compute_batch_opportunities` returned
            # **0 groups and 10 serialized pairs**. The two questions it
            # conflates are separate, and the report now answers them
            # separately: whether savings *add* is `joint_saving`, a
            # simulation in the same longest-path model as
            # `realizable_saving_us`; whether the work can proceed
            # *concurrently* is this module's graph-independence result,
            # which is a fact about people, not about the schedule.
            realizable = getattr(self, '_realizable_candidates', None) or []
            # UX-1362: zero-slack elements worth nothing alone may still batch, so the fallback stays slack's.
            zero_slack = [
                e[0]
                for e in result.sensitivity.top_opportunities
                if kind_by_uid.get(e[0]) not in STRUCTURAL_ELEMENT_KINDS
            ]
            candidates = realizable[:5] or zero_slack[:5]
            element_to_task_key = {t.task_key.element_uid: str(t.task_key) for t in self.normalized_tasks}
            batch_result = compute_batch_opportunities(
                candidates=candidates,
                graph=self.graph,
                replay_scheduler=self.replay_scheduler,
                element_to_task_key=element_to_task_key,
            )
            batch_opportunities = serialize_batch_opportunities(batch_result)

        # Large serialization point detection (UX-22, non-spec additive
        # signal): elements combining a real per-element `max_jobs`
        # override near the full governing core count with a genuinely
        # long measured duration, where the graph shape and `builders`
        # value actually allow more than one such element to dispatch
        # concurrently - a real oversubscription risk
        # _check_process_oversubscription's own single-aggregate-demand
        # check can't see. See bga/structural/serialization_points.py's
        # own module docstring.
        serialization_point_risks = []
        if self.run_context:
            from bga.structural.serialization_points import detect_large_serialization_points

            builders = self.run_context.resource_capacities.get('PROCESS')
            cpu_budget = self.run_context.cpu_budget
            host_cpu_count = self.run_context.host_cpu_count
            governing_cores = cpu_budget if cpu_budget is not None else host_cpu_count
            serialization_analysis = detect_large_serialization_points(
                elements=self.graph.elements,
                tasks=tasks_dict,
                graph=self.graph,
                builders=builders,
                governing_cores=governing_cores,
            )
            serialization_point_risks = [
                {
                    # UX-289: one record per element, not a list plus two
                    # maps keyed by it. The three carried the same
                    # membership three ways - `UX-288`'s defect at one
                    # element per risk, which is why its sweep's
                    # two-element floor did not see it - and the table
                    # they drew was the last one on the page over eight
                    # columns wide.
                    # Named `pinned_elements` rather than `elements`:
                    # the page keys a table's view state by its field
                    # name (`UX-211`), and a second `elements` table
                    # would have shared the joined element table's key.
                    # Thirteen tables already share the key `value` and
                    # that is `UX-292`; adding a fourteenth collision
                    # while fixing a table is not a fix.
                    'pinned_elements': [
                        {
                            'element_uid': uid,
                            'max_jobs': risk.element_max_jobs.get(uid),
                            'duration_us': risk.element_duration_us.get(uid),
                        }
                        for uid in risk.elements
                    ],
                    'builders': risk.builders,
                    'governing_cores': risk.governing_cores,
                    # UX-31
                    'notparallel': risk.notparallel,
                    'typical_max_jobs': risk.typical_max_jobs,
                    'downstream_count': risk.downstream_count,
                    'hint': risk.hint,
                }
                for risk in serialization_analysis.risks
            ]

        # Convert to serializable dict format
        return {
            'metrics': {
                'num_elements': result.metrics.num_elements,
                'num_edges': result.metrics.num_edges,
                'max_depth': result.metrics.max_depth,
                'avg_fanout': result.metrics.avg_fanout,
                'avg_fanin': result.metrics.avg_fanin,
                'critical_path_length': result.metrics.critical_path_length,
                'critical_path_share': result.metrics.critical_path_share,
                'max_parallelism': result.metrics.max_parallelism,
                'avg_parallelism': result.metrics.avg_parallelism,
                'cyclomatic_complexity': result.metrics.cyclomatic_complexity,
                'serialization_share': result.metrics.serialization_share,
            },
            'bottleneck': {
                # UX-288: `choke_points` (ranked uids) and
                # `choke_point_impact` (the same uids, valued) published
                # one membership twice - nine elements each, identical,
                # on the macro/micro run. One ordered list of records
                # carries the rank *and* the value, which is the shape
                # `critical_path_detail` already uses.
                'choke_points': [
                    {'element_uid': uid, 'downstream_count': result.bottleneck.choke_point_impact.get(uid)}
                    for uid in result.bottleneck.choke_points
                ],
                # UX-1377: the choke points this run has no duration for (cached or pulled), beside the list.
                'unpriced_choke_points': list(result.bottleneck.unpriced_choke_points),
                'resource_contention': result.bottleneck.resource_contention,
                'longest_serial_chain': result.bottleneck.longest_serial_chain,
                'serial_chain_length': result.bottleneck.serial_chain_length,
                # UX-830: every chain, ranked by weighted duration -
                # `longest_serial_chain` above keeps its one exhibit
                # byte for byte; this is the table it was missing.
                'serial_chains': [
                    {
                        'rank': c.rank,
                        'members': c.members,
                        'length': c.length,
                        'weighted_duration_us': c.weighted_duration_us,
                        'wall_share': c.wall_share,
                        'best_split': c.best_split,
                    }
                    for c in result.bottleneck.serial_chains
                ],
                # `UX-343`: rows, not positional pairs - the columns
                # have had names since `UX-290` and the payload did not.
                'high_fanin_elements': [
                    {'element_uid': uid, 'fan_in': count} for uid, count in result.bottleneck.high_fanin_elements[:5]
                ],
                'high_fanout_elements': [
                    {'element_uid': uid, 'fan_out': count} for uid, count in result.bottleneck.high_fanout_elements[:5]
                ],
            },
            'parallelism': {
                # `UX-641`: one row per level, naming its members. It
                # published `[0..n-1]` - the row number - until v6.
                'levels': [
                    {'level': row.level, 'width': row.width, 'elements': list(row.elements)}
                    for row in result.parallelism.levels
                ],
                'width_at_level': result.parallelism.width_at_level,
                'max_width': result.parallelism.max_width,
                'min_width': result.parallelism.min_width,
                'mean_width': result.parallelism.mean_width,
                # UX-49: renamed from `parallelism_efficiency`, which is
                # not what this ratio measures - see
                # ParallelismProfile.width_uniformity.
                'width_uniformity': result.parallelism.width_uniformity,
            },
            'sensitivity': {
                # UX-34: structural-kind elements filtered out (see
                # above) and listed separately rather than silently
                # dropped.
                'top_opportunities': actionable_opportunities,
                'omitted_structural_opportunities': omitted_structural_opportunities,
                'total_improvable_time_us': result.sensitivity.total_improvable_time_us,
                'best_case_speedup': result.sensitivity.best_case_speedup,
                'critical_path_us': result.sensitivity.critical_path_us,
            },
            'batch_opportunities': batch_opportunities,
            'serialization_point_risks': serialization_point_risks,
            # UX-288: the two uid lists are gone. Their union was the
            # leaf population, published for the third time; the split
            # itself now travels as `deferral_risk` on each leaf in
            # `signals.leaf_analysis.leaves_detail`, so the partition is
            # still readable and the membership is published once.
            # `recommended_deferrals` stays: it is a *subset* chosen by a
            # further rule, not a partition of everything.
            'deferrability': {
                'recommended_deferrals': result.deferrability.recommended_deferrals,
                'total_deferrable_work_us': result.deferrability.total_deferrable_work_us,
            },
            'summary': result.summary,
            # P4-15 Direction 1 (non-spec, additive, purely structural -
            # no timing data used) - see
            # docs/backlog/tasks/P4-15-stack-consolidation-heuristic.md. For a
            # real, measured comparison of a flagged candidate's actual
            # checkout cost, run the separate tools/bst_checkout_cost.py.
            'consolidation_candidates': consolidation_candidates,
        }

    def get_summary(self) -> str:
        """
        Generate a text summary of the analysis.

        Returns:
            Formatted text summary
        """
        if self.analysis_result is None:
            self.analyze()

        result = self.analysis_result

        lines = [
            "=" * 60,
            "BGA BUILD EFFICIENCY REPORT",
            "=" * 60,
            "",
            "RUN SUMMARY",
            f"  Task horizon: {result.occupancy.get('horizon_us', 0) / 1_000_000:.2f}s",
            f"  Recognized tasks: {len(self.normalized_tasks)}",
            f"  Average concurrency: {result.occupancy.get('average_concurrency', 0):.2f}",
            f"  Peak concurrency: {result.occupancy.get('peak_concurrency', 0)}",
            "",
            "STRUCTURAL FLOORS",
            f"  T∞ observed: {result.floors.get('t_infinity_observed', 0) / 1_000_000:.2f}s",
            f"  Lower bound (LB): {result.floors.get('lb', 0) / 1_000_000:.2f}s",
            f"  Certified headroom: {result.floors.get('certified_headroom', 0) / 1_000_000:.2f}s",
            "",
            "CRITICAL PATH",
        ]

        if result.signals and result.signals.get('critical_path_detail'):
            from . import schemas

            critical_path = schemas.critical_path_uids(result.signals)
            lines.append(f"  Length: {len(critical_path)} elements")
            if critical_path:
                lines.append(f"  Elements: {' -> '.join(critical_path[:5])}")
                if len(critical_path) > 5:
                    lines.append(f"          ... ({len(critical_path) - 5} more)")

        lines.extend(
            [
                "",
                "TRACE QUALITY",
                f"  Ordering violations: {result.confidence.get('ordering_violations', 0)}",
                f"  Confidence: {result.confidence.get('primary', 0):.0%}",
                "",
                "=" * 60,
            ]
        )

        return "\n".join(lines)


def analyze_run(run_dir: Path) -> AnalysisResult:
    """
    Convenience function to analyze a run directory.

    Args:
        run_dir: Path to run directory

    Returns:
        AnalysisResult with all computed metrics
    """
    analyzer = BuildEfficiencyAnalyzer(run_dir)
    analyzer.load()
    return analyzer.analyze()
