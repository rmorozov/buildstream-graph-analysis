"""Constants shared between bga/report/text.py and bga/report/json.py."""

from typing import Optional

from .. import reused
from ..ingest.models import AttributionCategory
from ..plural import plural

# Section names understood by format_text/format_json's `section`
# parameter, one per P1-14 hybrid subcommand alias (`graph`/`floors`/
# `replay`/`utilisation`/`diagnostics`) plus None for the full `analyze`
# report. Not exhaustive of every AnalysisResult field (e.g. attribution
# has no dedicated subcommand - `--format csv` already serves that slice).
SECTIONS = (None, 'graph', 'floors', 'replay', 'utilisation', 'diagnostics')

# signals keys populated by graph analysis (Part 5/14) vs. by advanced
# diagnostics (Part 20-29, M5) - result.signals mixes both in one flat
# dict, so section filtering needs to know which is which.
GRAPH_SIGNAL_KEYS = frozenset(
    {
        'critical_path',
        'critical_path_detail',
        'downstream_count',
        'rebuild_count',
        'slack',
        'unweighted_depth',
    }
)

# UX-14: a capacity sweep (Part 19) replays every task with its fixed,
# already-observed duration_us regardless of the capacity value being
# swept - real, physical CPU contention as concurrent PROCESS usage
# rises (confirmed with real timing evidence in docs/backlog/scenarios/UX-09-
# builders-max-jobs-joint-optimization.md: 8 builders x 8 max-jobs
# measured ~11% *slower* than 4x4 on the same real 4-core host) is
# structurally invisible to this model - predicted makespan can only
# ever improve or plateau with more capacity, never predict a real
# regression past a point. Spec Part 19 itself says this result is "a
# shape, not an exact runtime prediction" - this string is that same
# caveat, actually shown in the CLI output rather than living only in
# the spec document (bga/report/text.py's format_sweep_text and
# bga/cli.py's JSON sweep output both use this single copy).
SWEEP_CAPACITY_MODEL_CAVEAT = (
    "This sweep replays each task's fixed, already-observed duration — it does not "
    "model real CPU contention as concurrent PROCESS usage rises (see UX-09's real "
    "evidence this can cause an actual slowdown, not just a plateau, past some "
    "capacity). Treat this curve as a shape, not an exact runtime prediction (Part 19)."
)

# `UX-724`: `UX-388`'s rule for the page - a declared collection that
# came back empty renders, it does not vanish - extended to the text
# report and `--format json`. Verbatim from `renderEmptySection` in
# `bga/viewer/sections.js`, so the two formats agree on the words, not
# just the fact (`cli.md:362`'s "cannot disagree").
EMPTY_POPULATION_SENTENCE = "Nothing to report here for this run — the analysis ran and found none."

# `ANALYZE_FULL_KEYS` (bga/schemas.py) declares these structural
# sub-keys always present on a full report. A 0-rebuilt run has no
# tasks to run structural analysis over, so `_compute_structural_
# analysis` returns `{}` - which used to drop all seven rather than
# publish them empty (UX-724).
STRUCTURAL_ALWAYS_PRESENT_KEYS = (
    "metrics",
    "bottleneck",
    "parallelism",
    "sensitivity",
    "deferrability",
    "batch_opportunities",
    "summary",
)


def _attribution_key(category: AttributionCategory) -> str:
    """The lowercase `<category>_us` key `result.attribution` (and
    `--format json`'s `attribution`/`attribution_hints` dicts) actually
    use for a given `AttributionCategory` member - confirmed against
    `bga/analyzer.py`'s `_compute_attribution` (`execution_on_chain_us`,
    `dependency_wait_us`, etc.)."""
    return f"{category.value.lower()}_us"


# UX-04: "Biggest Opportunity" names a category (Part 11) but, before
# this fix, gave no way to know from the report itself what that
# category actually means or what to do about it - three categories
# (RESOURCE_WAIT/SCHEDULER_WAIT/IDLE) look superficially similar ("the
# critical path wasn't running") but have three completely different
# real fixes, each precisely defined in the spec but never surfaced in
# the report. Presentation-only: one static hint string per category,
# no computation change. Keyed by the enum itself (not the string key)
# so a test can enumerate AttributionCategory and assert none are
# missing - a real guard against a future new category silently
# lacking a hint.
# UX-1271: the resource in reader words, and `--capacity` with the command that takes it.
RESOURCE_WAIT_SATURATED = "builder slots, downloads or uploads were saturated"
_RESOURCE_WAIT_ADVICE = "try `bga analyze --capacity N` with a higher N"
_RESOURCE_WAIT_SWEEP = ", or `bga sweep` to find the real knee point"
ATTRIBUTION_CATEGORY_HINTS = {
    AttributionCategory.EXECUTION_ON_CHAIN: (
        "real work on the critical path — the only way to reduce this is to reduce the work itself"
    ),
    AttributionCategory.DEPENDENCY_WAIT: (
        "waiting on an upstream element to finish — shorten or parallelize that dependency chain"
    ),
    AttributionCategory.RESOURCE_WAIT: f"{RESOURCE_WAIT_SATURATED} — {_RESOURCE_WAIT_ADVICE}{_RESOURCE_WAIT_SWEEP}",
    AttributionCategory.SCHEDULER_WAIT: (
        "capacity was available but nothing was dispatched — try a different --heuristic in `bga replay`"
    ),
    AttributionCategory.IDLE: (
        "nothing was dependency-ready at all — likely a critical-path/graph-shape "
        "issue, not a capacity one; check Critical Path"
    ),
    AttributionCategory.RETRY_WAIT: (
        "this element needed a retry — investigate why the first attempt failed/was discarded"
    ),
    AttributionCategory.UNTRACKED_HEAD: (
        "real time before the tracked-task window started (BuildStream startup, "
        "cache query, sandbox staging) — see Pipeline Overhead, not a scheduling issue"
    ),
    AttributionCategory.UNTRACKED_TAIL: (
        "real time after the last tracked task finished — outside per-task tracking, not a scheduling issue"
    ),
}

# The same hints, keyed by the lowercase `<category>_us` string that
# result.attribution/--format json actually use - derived once from the
# enum-keyed dict above so there is exactly one source of truth.
ATTRIBUTION_CATEGORY_HINTS_BY_KEY = {
    _attribution_key(category): hint for category, hint in ATTRIBUTION_CATEGORY_HINTS.items()
}

# UX-35: `RESOURCE_WAIT`'s static hint says "try --capacity N with a
# higher N". That is right on an under-provisioned host and actively
# wrong on a saturated one - and a real run of
# examples/06-macro-micro-optimization/optimized printed it while already
# dispatching up to `builders x max-jobs` = 16 potential concurrent
# processes on 4 cores. The hints were constant strings, chosen by
# attribution category alone, consulting none of the capacity facts the
# tool has.
#
# Only RESOURCE_WAIT is conditioned: it is the one hint whose *direction*
# depends on capacity. The other seven were re-read in the same pass and
# none of them advises a direction that capacity could invert.
_RESOURCE_WAIT_KEY = _attribution_key(AttributionCategory.RESOURCE_WAIT)

_RESOURCE_WAIT_ADVICE_OVERSUBSCRIBED = (
    "but this run is already oversubscribed (see Violations), so raising capacity "
    "will make it worse, not better: the levers here are less native parallelism "
    "per element, fewer builders, or less work"
)
_RESOURCE_WAIT_ADVICE_UNKNOWN_CAPACITY = (
    "whether raising capacity would help depends on how loaded this host already "
    "is, and this run's capacity checks could not run (see the Certified Floors "
    "note), so this hint is unconditioned"
)
_RESOURCE_WAIT_SWEEP_UNKNOWN_CAPACITY = "; `bga sweep` shows the shape of the curve either way"


def _builders_already_cover(pool: Optional[dict]) -> Optional[str]:
    """UX-1580: the Builders line's own proposal, when it is fewer builders and builders x max-jobs already reach the cores."""
    pool = pool or {}
    configured, proposed, cores = pool.get('configured'), pool.get('builders'), pool.get('host_cpu_count')
    builders, jobs = (configured or (None, None))[:2]
    if not (builders and jobs and cores and proposed is not None and proposed < builders and builders * jobs >= cores):
        return None
    return (
        f"builders x max-jobs = {builders * jobs} already covers {plural(cores, 'core')}; "
        f"the Builders line proposes {proposed}, so more builders is not the lever"
    )


def resource_wait_advice(
    capacity_verdict: Optional[dict] = None, builder_pool: Optional[dict] = None
) -> tuple[str, str]:
    """`(advice, sweep clause)` for resource wait under this run's capacity verdict; the clause may be empty."""
    verdict = capacity_verdict or {}
    if verdict.get('oversubscribed'):
        return _RESOURCE_WAIT_ADVICE_OVERSUBSCRIBED, ""
    if covered := _builders_already_cover(builder_pool):
        return covered, ""
    if not verdict.get('checks_ran'):
        return _RESOURCE_WAIT_ADVICE_UNKNOWN_CAPACITY, _RESOURCE_WAIT_SWEEP_UNKNOWN_CAPACITY
    return _RESOURCE_WAIT_ADVICE, _RESOURCE_WAIT_SWEEP


def resource_wait_step(capacity_verdict: Optional[dict] = None, builder_pool: Optional[dict] = None) -> str:
    """The wait-category step's advice: it names `bga sweep`, the command the step hands over, and no other."""
    advice, _ = resource_wait_advice(capacity_verdict, builder_pool)
    if advice == _RESOURCE_WAIT_ADVICE:
        return "replay more builders with bga sweep to find the knee point"
    return f"{advice}; bga sweep shows the shape of the curve either way"


def resolve_attribution_hint(
    key: str, capacity_verdict: Optional[dict] = None, builder_pool: Optional[dict] = None
) -> Optional[str]:
    """UX-35: the next-step hint for one attribution category, given this
    run's own already-decided capacity verdict
    (`AnalysisResult.capacity_verdict`).

    Deliberately consumes that verdict rather than re-deriving one: two
    independently-derived capacity formulas comparing the same real
    inputs is precisely the divergence `UX-17` was resolved to avoid.
    `None`/empty verdict is treated as "unknown", not as "fine".
    """
    if key != _RESOURCE_WAIT_KEY:
        return ATTRIBUTION_CATEGORY_HINTS_BY_KEY.get(key)
    advice, sweep = resource_wait_advice(capacity_verdict, builder_pool)
    return f"{RESOURCE_WAIT_SATURATED} — {advice}{sweep}"


_LOW_CONFIDENCE_CLAUSES = {
    'baseline_confidence': "the baseline run's confidence is below the 'high' band",
    'candidate_confidence': "the candidate run's confidence is below the 'high' band",
    'cross_host': "the two runs were measured on different hosts",
    'build_class': "the two runs declare different build classes",
    'reused': reused.UNREAD,
    'reused_logs': reused.UNREAD_LOGS,
}


def low_confidence_sentence(comparison) -> str:
    """UX-1403: why a comparison is low-confidence, from the reasons recorded - never the confidence band alone."""
    reasons = [r for r in getattr(comparison, 'low_confidence_reasons', None) or [] if r in _LOW_CONFIDENCE_CLAUSES]
    if not reasons:
        return "at least one run's confidence is below the 'high' band"
    clauses = [_LOW_CONFIDENCE_CLAUSES[r] for r in reasons]
    if len(clauses) == 1:
        return clauses[0]
    return ", ".join(clauses[:-1]) + " and " + clauses[-1]
