"""
Run-to-run comparison (UX-01).

`bga compare BASELINE CANDIDATE` answers the question the iterative-
optimization workflow asks repeatedly: "did that change actually help?"
Compares two independently-analyzed runs (bga/analyzer.py - no new
analysis algorithm here, this is a reporting layer on top of two
already-correct single-run analyses) and reports signed deltas plus a
verdict, gated on confidence and on whether the two runs' graphs are
even the same project.
"""

import heapq
import json
import logging
import os
import statistics
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Optional

from . import buildclass, by_element, counted, hostinfo, producer, schemas
from . import reused as _reused
from . import shift as _shift
from . import shown as qty
from .analyzer import BuildEfficiencyAnalyzer
from .cache_effectiveness import built_elements, compute_cache_churn
from .floors.capacity import compute_default_capacities
from .ingest.models import AnalysisResult, Element
from .plane2 import measured as plane2_measured
from .plural import plural
from .report.text import _CONFIDENCE_HIGH
from .units import US_PER_S

logger = logging.getLogger(__name__)

# "No significant change" band, expressed as a percentage of the
# baseline's total_duration_us rather than an absolute microsecond
# threshold - so a small build and a large build are judged
# consistently. 1% is comfortably above realistic quantization noise
# (Part 3.2's epsilon grid is typically tens of milliseconds against
# builds of seconds-to-minutes) but small enough to catch a genuinely
# small real improvement/regression a user would care about.
_SIGNIFICANCE_PCT = 1

# Floor fields compared, in display order. 'total_duration_us' isn't a
# floors-dict key (it's AnalysisResult's own field - the run's real
# wall-clock duration per Part 4.3, falling back to the tracked-task
# horizon only when wall-clock bounds aren't available - see UX-10) -
# included here as the primary, most user-meaningful "did the build get
# faster" number; the rest are the certified/advisory floors themselves.
_FLOOR_KEYS = (
    'total_duration_us',
    't_infinity_observed',
    'lb',
    'certified_headroom',
    't_c',
    'efficiency_score',
    # UX-27: the graph-shape-aware signal. Included here specifically
    # because the iterative-optimization workflow `bga compare` exists
    # for is where the gap shows: on a real 30.5% improvement every other
    # metric in this list either stayed flat or moved backwards, and this
    # one moved 25% -> 63%.
    'occupancy_share',
)


# UX-59: the fewest baseline runs a band may be derived from. Below this
# a "band" is a restatement of one or two numbers, and the fixed
# percentage is the more honest rule.
MIN_BASELINE_RUNS = 3

# Default width, in scaled-MAD units. 3 is the conventional outlier
# distance and, measured on seven real repeated builds of one unchanged
# commit, contains all seven while still catching a +15% regression.
DEFAULT_BAND_K = 3.0

# UX-899: how far back `--band-from-class` reaches by default. The
# review population the gate is for runs several hundred builds a day
# (the owner, 2026-09-20), so ten runs is under an hour of wall clock -
# far enough to have a band at all, near enough that the runs still
# describe the tree the candidate branched from. Not a measurement: a
# store of real review builds is what would settle it, and the flag
# takes a window so a pipeline can state its own.
DEFAULT_BAND_WINDOW = 10

#: `UX-4005`: how many runs back the page's band and the store's trend judge a run by, where the store has more. Wider than
#: the gate's: over 3,000 equal builds the trend calls 114 faster or slower with 10, 15 with 100 and 8 with all of them.
STORE_BAND_WINDOW = 100


# UX-201 put the sentence and the enum in one branch; UX-214 keeps that
# true while the branch itself moves into `classify_against_band`.
VERDICT_SENTENCES = {
    # Not a verdict about the build: a duration the baseline set itself
    # reached cannot be evidence that something changed.
    "within_observed_range": "within the baseline set's own observed range",
    "no_significant_change": "no significant change",
    "improved": "improved",
    "regressed": "regressed",
    # UX-1323: the total moved only through elements one run built.
    "different_work": "different work",
    # UX-1579, UX-2850: the total moved only as far as the median element did.
    "host_speed": "no change beyond host speed",
}

#: UX-3777: the presences of an element only one run built. One its graph still holds was not built; it did not leave.
BASELINE_ONLY = ('disappeared', _reused.UNNEEDED)
CANDIDATE_ONLY = ('appeared', 'not_built_in_baseline')

# How many element names each side of a different-work line names.
DIFFERENT_WORK_NAMED = 4


def widen_band(band: dict, baseline_total_us: float) -> dict:
    """The band as the verdict is actually judged against it.

    `UX-59`'s widening to the fixed percentage, plus `UX-170`'s
    recomputation of which set edges fall outside the widened band.
    Extracted by `UX-214` so the store's trend and `bga compare` widen
    identically rather than one of them judging against raw edges.
    """
    fixed_half_width = baseline_total_us * _SIGNIFICANCE_PCT / 100
    half_width = max(band['k'] * band['scaled_mad_us'], fixed_half_width)
    low = band['median_us'] - half_width
    high = band['median_us'] + half_width
    widened = dict(band, low_us=low, high_us=high, widened_to_fixed_pct=half_width == fixed_half_width)
    edges = [widened.get('observed_low_us'), widened.get('observed_high_us')]
    outside = [x for x in edges if x is not None and not (low <= x <= high)]
    widened['edges_outside_band'] = len(outside)
    widened.pop('runs_outside_band', None)
    widened['describes_its_own_set'] = not outside
    return widened


def classify_against_band(candidate_us: float, band: dict, delta_us: Optional[float] = None) -> str:
    """**The** verdict chain, for a candidate judged against a band.

    `UX-214`: there were two. `bga compare` ran significance, then
    `UX-170`'s disputed region, then improved/regressed; the store's
    trend classified on band edges alone and emitted `within_band` - a
    value outside `schemas.VERDICT_KINDS` and with no disputed-region
    branch at all. On the exact case the band view exists to teach - a
    run below the band but inside the range the baselines themselves
    reached - the trend coloured **improved** while `bga compare` on the
    same pair answered `within_observed_range` and declined the claim.

    `UX-203`'s log said "the colouring cannot disagree with what `bga
    compare` would say". Only `compute_band` was shared; that sentence
    was an over-claim, and this function is what makes it true.

    Takes a band already through `widen_band`.
    """
    low, high = band['low_us'], band['high_us']
    significant = not (low <= candidate_us <= high)
    edges = [band.get('observed_low_us'), band.get('observed_high_us')]
    outside = [x for x in edges if x is not None and not (low <= x <= high)]
    in_observed_range = edges[0] is not None and edges[0] <= candidate_us <= edges[1]
    if significant and in_observed_range and bool(outside):
        return "within_observed_range"
    if not significant:
        return "no_significant_change"
    # Which *direction* is a different question from whether the band
    # supports a claim at all, and the two callers answer it from
    # different evidence: `bga compare` has a signed delta against a
    # named baseline run, the store's trend has only the set. Passing
    # `delta_us` keeps compare's meaning exactly as it was - `UX-214`
    # unifies the band decision, deliberately not the thresholds.
    if delta_us is not None:
        return "improved" if delta_us < 0 else "regressed"
    return "improved" if candidate_us < band['median_us'] else "regressed"


def above_band(duration_us: float, band: dict) -> bool:
    """Slower than the band's top; `band` already through `widen_band`."""
    return duration_us > band['high_us']


def slower_than_the_rest(durations_us: Sequence[float], index: int) -> bool:
    """`UX-4160`: this one is over the band that the others draw, so it is no baseline. No where they draw none."""
    band = compute_band([*durations_us[:index], *durations_us[index + 1 :]])
    return band is not None and above_band(durations_us[index], widen_band(band, band['median_us']))


def compute_band(durations_us: list[float], k: float = DEFAULT_BAND_K) -> Optional[dict]:
    """Robust noise band for a set of baseline runs: median ± k·(1.4826·MAD).

    Why a band at all: `_SIGNIFICANCE_PCT` is a single constant applied to
    runs of wildly different size. Seven real repeated builds of one
    unchanged `examples/06` commit measured 26.30s … 27.72s — a standard
    deviation of **1.8% of the mean** — so the fixed 1% rule places
    **4 of those 7 identical runs outside the band** and would call them
    regressions or improvements. On a small incremental build the rule is
    at its most trigger-happy exactly where the signal is weakest.

    Why the median and MAD rather than the mean and standard deviation:
    not skew. At n=7 the same data is very nearly symmetric
    ((mean−median)/sd = −0.15), and both bands contain all seven runs.
    The difference is robustness to a *single* contaminated baseline run,
    which in CI means one runner that got a noisy neighbour. Replacing
    the slowest of those seven with a 45s outlier widens the mean±3σ band
    from 3.00s to **40.64s**, at which point it misses a real +15%
    regression outright; the median±3·MAD band is unchanged at 3.29s and
    still catches it.

    Returns None below `MIN_BASELINE_RUNS`. A zero MAD — every baseline
    run identical to the microsecond — would collapse the band to a
    point and make any delta significant, so the caller widens it to the
    fixed percentage rather than this function inventing a floor it has
    no basis for.
    """
    if len(durations_us) < MIN_BASELINE_RUNS:
        return None
    ordered = sorted(durations_us)
    median = statistics.median(ordered)
    mad = statistics.median([abs(x - median) for x in ordered])
    scaled = 1.4826 * mad
    band = {
        "n": len(ordered),
        "median_us": median,
        "scaled_mad_us": scaled,
        "k": k,
        "low_us": median - k * scaled,
        "high_us": median + k * scaled,
    }
    # UX-170: whether the band describes the set it was built from.
    #
    # The median and MAD are chosen for robustness to one contaminated
    # baseline run, and that is still right - see the argument above.
    # What robustness cannot do is tell a contaminated run from a
    # genuinely noisy environment, and at n=5 on real GitHub runners the
    # difference matters: five captures of one fdsdk commit spanned
    # 2712.39s .. 3614.22s, the band came to 2762.79s .. 4048.77s, and
    # the *fastest* run fell below the band its own presence helped
    # compute. `bga compare` then called that same-commit pair
    # `IMPROVED (-25.0%)`.
    #
    # So the band reports it rather than absorbing it. A set with a run
    # outside its own band is one the band does not describe - and the
    # caller withholds the duration verdict instead of issuing one the
    # set's own members contradict. No threshold is introduced: the
    # check is "does this band contain the runs it came from", which the
    # data answers by itself.
    band["observed_low_us"] = ordered[0]
    band["observed_high_us"] = ordered[-1]
    outside = [x for x in ordered if x < band["low_us"] or x > band["high_us"]]
    band["runs_outside_band"] = len(outside)
    band["describes_its_own_set"] = not outside
    return band


class RunsNotComparableError(ValueError):
    """UX-114: the band refused these runs, and that is not a usage error.

    `bga compare` already answers "these two runs are not comparable"
    with exit 6 (`EXIT_CODE_MISMATCHED_RUNS`, UX-78) precisely so a CI job
    can tell "your job is comparing the wrong things" from "your build
    got slower". The same refusal arriving from the *band* - a
    `--baseline-run` whose run_mode differs from the candidate's - was
    raised as a bare `ValueError` and landed in `cmd_compare`'s generic
    handler as exit 2, which a job keying 6 = plumbing and 1/4/5 =
    verdicts reads as a malformed invocation.

    Measured before the fix, feeding the cold fdsdk capture to the
    incremental band via `bga baseline --candidate`: exit 2, with the
    UX-55 message on stderr. Nothing passed wrongly - both codes are
    non-zero - but the exit-code contract is the product here.

    A `ValueError` subclass so any caller that already catches the base
    class keeps working.
    """


@dataclass
class ComparisonResult:
    baseline_run_id: str
    candidate_run_id: str
    baseline_metrics: dict[str, Optional[float]]
    candidate_metrics: dict[str, Optional[float]]
    deltas: dict[str, Optional[float]]
    baseline_confidence: Optional[float]
    candidate_confidence: Optional[float]
    attribution_deltas: dict[str, dict]
    verdict: str
    low_confidence: bool
    # UX-1403: which of confidence, cross_host, build_class made `low_confidence` true.
    low_confidence_reasons: list[str] = field(default_factory=list)
    # UX-201: the verdict as a value, from the same branch as the
    # sentence. `None` means "not recorded" - a result built before this
    # field existed, or by something other than the significance chain -
    # and a consumer must not read that as `not_comparable`.
    verdict_kind: Optional[str] = None
    # UX-229: the candidate's headline claim and its provenance record.
    # `None` on a result built without an analysis to read it from - a
    # refusal, or a hand-constructed one - which is why the CI comment
    # treats its absence as "not recorded" rather than as "no diagnosis".
    candidate_diagnosis: Optional[dict] = None
    comparability_warning: Optional[str] = None
    # UX-78: the same facts as `comparability_warning`, structured, so a
    # caller can refuse and name the check that failed rather than
    # matching on prose. Each entry is `{"check": ..., "message": ...}`;
    # `check` is stable, `message` is not.
    mismatches: list[dict] = field(default_factory=list)
    # UX-186: whether both runs were measured on the same machine.
    # `{"status": same|different|unknown, "differing": [...]}`. `unknown`
    # for a capture taken before the manifest existed, which still
    # compares - with the caveat, and without the refusal.
    host_comparison: Optional[dict] = None
    # UX-898/UX-903: and whether both runs built the same thing.
    # `{"status": same|different|unknown|absent, "differing": [...]}`.
    # `absent` - neither run declared a build class - is every capture
    # taken before the field existed, and renders and refuses nothing.
    build_class_comparison: Optional[dict] = None
    # UX-54: which of the two runs describe a build that did not
    # complete ("baseline" and/or "candidate"). Kept separate from
    # `low_confidence`, which is about a signal being noisy: a failed
    # build is not a noisy signal, it is a definite fact, and the two
    # therefore get opposite gate behaviour - low confidence fails open,
    # a failed build fails closed.
    failed_runs: list[str] = field(default_factory=list)
    # UX-156: one entry per failed run - `{"run", "failed_elements",
    # "built", "scheduled"}` - so the verdict can name the element and
    # the counts instead of only the side. `built`/`scheduled` are None
    # when the capture recorded no queue summary, and the wording drops
    # the clause rather than inventing a number.
    failed_run_details: list[dict] = field(default_factory=list)
    # UX-59: the noise band the verdict was judged against, when
    # enough baseline runs were supplied to derive one. None means
    # the fixed-percentage rule was used, which is what every
    # comparison did before this existed.
    baseline_band: Optional[dict] = None
    # UX-81: `--baseline-run` was given, but fewer runs than a band can
    # honestly be derived from. `baseline_band` is then None and the
    # fixed-percentage rule applies - which is correct, and used to be
    # silent, so a pipeline that asked for a band got the rule it was
    # trying to replace and no way to know. `{supplied, required}`.
    baseline_band_shortfall: Optional[dict] = None
    # UX-899: which runs the band was computed from, in the order they
    # were supplied (`--band-from-class` supplies them newest first) -
    # `{"run", "manifest_hash"}` each. A gate that reports a delta
    # against a band has to be able to say what the band was, or a
    # reviewer cannot tell a wide band from a stale one. Empty when no
    # baseline set was supplied.
    baseline_band_sources: list = field(default_factory=list)
    # `UX-1298`: set by the CLI from `--band-from-class`; `None` when the members were not selected by class.
    baseline_band_origin: Optional[dict] = None
    baseline_band_skipped_for_host: Optional[dict] = None
    # `UX-4000`: the builds that the selection went past, by reason.
    baseline_band_passed_over: Optional[dict] = None
    # `UX-3621`: baseline runs left out of the band, because an action cache answered elements there.
    baseline_band_skipped_for_reuse: int = 0
    #: The two runs as loaded, for the next step after the verdict (UX-3706); not published.
    sides: Optional[tuple] = field(default=None, repr=False, compare=False)
    #: A build inside the band built every element that the candidate built (UX-4160); not published.
    band_did_this_work: bool = field(default=False, repr=False, compare=False)
    # UX-79: what this change added, removed or moved, and how much of
    # the added work landed on the critical path. The whole-build gate is
    # an average and dilutes with project size; these two are marginal.
    element_diff: Optional[dict] = None
    marginal_efficiency: Optional[dict] = None
    # UX-221: which elements the change actually cost, signed and
    # ranked. `element_diff` above covers appearance and removal; this
    # covers the elements present in both runs, which is where the
    # answer to "because of what?" nearly always is.
    element_deltas: Optional[dict] = None
    # `UX-2850`: what the verdict took out of the total as the machine's part, and why, or why not.
    shift_discount: Optional[dict] = None
    # `UX-3621`: the elements one run took stored output for, and the total read without that; None where neither did.
    reused: Optional[dict] = None
    # `UX-3622`: the elements only one run timed, and took stored output for; None where there are none.
    reused_alone: Optional[dict] = None
    # `UX-3416`: both runs built the same elements and every cache key held; read by the `Next:` steps, not published.
    nothing_rekeyed: bool = False
    # `UX-1400`: declared edges removed, added and retyped between the two graphs; None without both graphs.
    edge_diff: Optional[dict] = None
    # Which sides carried no declared edges when one graph was supplied; the text says so, the payload's `edge_diff` is null.
    edge_diff_unread: list = field(default_factory=list)
    # UX-92: rebuilds the candidate did not earn, and the elements whose
    # own cache key changed with nothing above them changing - the roots
    # an invalidation actually started at.
    cache_churn: Optional[dict] = None
    # UX-95: which two captures these are, beside which identity they
    # share. Two same-config fdsdk captures print the same run id by
    # design - that is what the id is for - so without these the report
    # cannot tell them apart.
    baseline_run_instance: dict = field(default_factory=dict)
    candidate_run_instance: dict = field(default_factory=dict)
    # UX-104: whether this change made the build need more memory. Set
    # by the CLI, because it needs a Plane 2 report per run and this
    # module reads run directories only.
    memory_envelope_delta: dict = field(default_factory=dict)
    # UX-87: whether a requested efficiency gate actually ran. Set by the
    # CLI, because whether a gate was *requested* is a flag question this
    # module never sees. Three states, and the distinction is the point:
    # None = no efficiency gate was asked for; True = asked for and
    # evaluated; False = asked for and could not run, because a run had
    # no `occupancy_share`. A CI consumer keying on `false` learns
    # "nothing was checked", which a `0` exit code alone cannot say.
    efficiency_gate_evaluated: Optional[bool] = None
    efficiency_gate_signal: Optional[dict] = None
    # `UX-1277`: which findings are new, persisting or resolved, keyed on finding id.
    findings_diff: Optional[dict] = None
    # `UX-4143`: the build judged by its elements' own earlier times; set by the CLI from `--elements-from-class`.
    element_history: Optional[dict] = None

    def to_dict(self) -> dict:
        document = {
            'baseline_run_id': self.baseline_run_id,
            'candidate_run_id': self.candidate_run_id,
            'host_comparison': self.host_comparison,
            'build_class_comparison': self.build_class_comparison,
            'baseline_band_sources': self.baseline_band_sources,
            'baseline_band_origin': self.baseline_band_origin,
            'baseline_band_skipped_for_host': self.baseline_band_skipped_for_host,
            'baseline_band_passed_over': self.baseline_band_passed_over,
            'baseline_run_instance': self.baseline_run_instance,
            'candidate_run_instance': self.candidate_run_instance,
            'memory_envelope_delta': self.memory_envelope_delta,
            'baseline': self.baseline_metrics,
            'candidate': self.candidate_metrics,
            'deltas': self.deltas,
            # `UX-1257`: the wall delta as a share of the baseline, so a reader never divides.
            'total_duration_delta_share': _delta_share(self.baseline_metrics, self.deltas),
            'baseline_confidence': self.baseline_confidence,
            'candidate_confidence': self.candidate_confidence,
            'attribution_deltas': self.attribution_deltas,
            'verdict': self.verdict,
            'verdict_kind': self.verdict_kind,
            'low_confidence': self.low_confidence,
            'low_confidence_reasons': self.low_confidence_reasons,
            'comparability_warning': self.comparability_warning,
            'mismatches': self.mismatches,
            'baseline_band_shortfall': self.baseline_band_shortfall,
            'element_diff': self.element_diff,
            'element_deltas': self.element_deltas,
            'shift_discount': self.shift_discount,
            'edge_diff': self.edge_diff,
            'marginal_efficiency': self.marginal_efficiency,
            'cache_churn': self.cache_churn,
            'failed_runs': self.failed_runs,
            'failed_run_details': self.failed_run_details,
            'baseline_band': self.baseline_band,
            'efficiency_gate_evaluated': self.efficiency_gate_evaluated,
            'efficiency_gate_signal': self.efficiency_gate_signal,
            # UX-229: why the *candidate run* looks the way it does -
            # the diagnosis claim with its evidence refs, its rule and
            # its threshold, lifted from the candidate's own
            # `analyze/v1`. A reviewer reading the comment asks "why do
            # you say chain-bound"; before this the answer was in a
            # different command's output.
            'candidate_diagnosis': self.candidate_diagnosis,
            'findings_diff': self.findings_diff,
        }
        if self.reused:
            document['reused'] = self.reused
        if self.reused_alone:
            document['reused_alone'] = self.reused_alone
        if self.baseline_band_skipped_for_reuse:
            document['baseline_band_skipped_for_reuse'] = self.baseline_band_skipped_for_reuse
        if self.element_history:
            document['element_history'] = self.element_history
        # `UX-610`: the chain behind the *verdict*, at the top level
        # where the verdict is. Resolved against the document above and
        # then inserted into it, so every `evidence[].path` walks the
        # payload it ships in - and so `verdict_provenance` reading the
        # document back does not recurse.
        document['verdict_provenance'] = verdict_provenance(self, document)
        return document


def _delta_share(baseline: dict, deltas: dict) -> Optional[float]:
    total, delta = (baseline or {}).get('total_duration_us'), (deltas or {}).get('total_duration_us')
    return delta / total if (total and delta is not None) else None


def _numeric_metrics(result: AnalysisResult) -> dict[str, Optional[float]]:
    floors = result.floors or {}
    metrics: dict[str, Optional[float]] = {'total_duration_us': result.total_duration_us}
    for key in _FLOOR_KEYS[1:]:
        metrics[key] = floors.get(key)
    return metrics


def _deltas(baseline: dict[str, Optional[float]], candidate: dict[str, Optional[float]]) -> dict[str, Optional[float]]:
    deltas: dict[str, Optional[float]] = {}
    for key in _FLOOR_KEYS:
        b, c = baseline.get(key), candidate.get(key)
        deltas[key] = (c - b) if (b is not None and c is not None) else None
    return deltas


def _attribution_deltas(
    baseline_attr: dict,
    candidate_attr: dict,
    baseline_total_us: int,
    candidate_total_us: int,
) -> dict[str, dict]:
    """Per-category delta, both absolute (microseconds) and as a share
    of each run's own total - a category that grows in absolute time but
    shrinks as a share of a much-larger total (or vice versa) is a real,
    distinguishable signal worth keeping separate.

    `UX-341`: the shares are 0..1, like every other bounded fraction in
    the payload. They were 0..100 while `occupancy_share` a few keys
    away was 0..1.
    """
    categories = sorted(set(baseline_attr) | set(candidate_attr))
    result: dict[str, dict] = {}
    for cat in categories:
        b_us = baseline_attr.get(cat, 0)
        c_us = candidate_attr.get(cat, 0)
        b_share = (b_us / baseline_total_us) if baseline_total_us > 0 else None
        c_share = (c_us / candidate_total_us) if candidate_total_us > 0 else None
        result[cat] = {
            'baseline_us': b_us,
            'candidate_us': c_us,
            'delta_us': c_us - b_us,
            'baseline_share': b_share,
            'candidate_share': c_share,
            'delta_share': ((c_share - b_share) if (b_share is not None and c_share is not None) else None),
        }
    return result


def _element_durations(result: AnalysisResult) -> dict[str, int]:
    """Per-element measured duration for *every* element (`UX-79`).

    A well-added element is off the critical path by construction, so a
    marginal metric that could only see path members would score every
    good addition as zero added work and have nothing to compare."""
    signals = getattr(result, 'signals', None) or {}
    published = signals.get('element_durations')
    if isinstance(published, dict) and published:
        return dict(published)
    # An analysis from before `UX-79` published only the path. Degrade to
    # that rather than refusing: the marginal metric then sees a
    # well-added element as zero work and declines to judge, which is the
    # safe direction.
    return {
        entry['element_uid']: entry.get('duration_us') or 0
        for entry in signals.get('critical_path_detail') or []
        if entry.get('element_uid')
    }


def _element_diff(
    baseline_result: AnalysisResult,
    candidate_result: AnalysisResult,
    baseline_elements: list[Element],
    candidate_elements: list[Element],
) -> dict:
    """Which elements this change added, removed, or moved (`UX-79`).

    `bga compare` already had both graphs and only ever reported
    whole-build aggregates over them. The diff is what makes a *marginal*
    verdict possible: judging the change rather than the repository.
    """
    baseline_uids = {e.uid for e in baseline_elements}
    candidate_uids = {e.uid for e in candidate_elements}
    baseline_path = set(schemas.critical_path_uids(getattr(baseline_result, 'signals', None) or {}))
    candidate_path = set(schemas.critical_path_uids(getattr(candidate_result, 'signals', None) or {}))
    candidate_durations = _element_durations(candidate_result)
    baseline_durations = _element_durations(baseline_result)

    new = sorted(candidate_uids - baseline_uids)
    removed = sorted(baseline_uids - candidate_uids)
    moved_onto_path = sorted((candidate_path & baseline_uids) - baseline_path)
    return {
        'new': [
            {
                'element_uid': uid,
                'duration_us': candidate_durations.get(uid, 0),
                'on_critical_path': uid in candidate_path,
            }
            for uid in new
        ],
        'removed': removed,
        # An element that existed before and has moved onto the critical
        # path is the other way a change makes a build worse, and the
        # marginal metric below deliberately does not cover it - the
        # whole-build gate does.
        'moved_onto_critical_path': [
            {'element_uid': uid, 'duration_us': candidate_durations.get(uid, 0)} for uid in moved_onto_path
        ],
        'baseline_element_count': len(baseline_uids),
        'candidate_element_count': len(candidate_uids),
        'baseline_path_us': sum(baseline_durations.values()),
        'candidate_path_us': sum(candidate_durations.values()),
    }


def _edge_types(dependencies) -> dict[tuple, str]:
    """`(predecessor, successor)` -> its dependency type(s), `build` / `runtime` / `build+runtime`; a null type is `unknown`."""
    types: dict[tuple, set] = {}
    for edge in dependencies:
        types.setdefault((edge.predecessor, edge.successor), set()).add(edge.dependency_type or "unknown")
    return {pair: "+".join(sorted(kinds)) for pair, kinds in types.items()}


def _edge_diff(baseline_dependencies, candidate_dependencies) -> Optional[dict]:
    """The declared-graph edit between two runs (`UX-1400`): edges removed, added, and retyped.

    None when a side has no graph or no edges: an empty side would report every edge of the other as the edit."""
    if not baseline_dependencies or not candidate_dependencies:
        return None
    before, after = _edge_types(baseline_dependencies), _edge_types(candidate_dependencies)

    def edge(pair: tuple, kind: str) -> dict:
        return {'predecessor': pair[0], 'successor': pair[1], 'dependency_type': kind}

    return {
        'removed': [edge(pair, before[pair]) for pair in sorted(set(before) - set(after))],
        'added': [edge(pair, after[pair]) for pair in sorted(set(after) - set(before))],
        'retyped': [
            {'predecessor': pair[0], 'successor': pair[1], 'baseline_type': before[pair], 'candidate_type': after[pair]}
            for pair in sorted(set(before) & set(after))
            if before[pair] != after[pair]
        ],
        'baseline_edge_count': len(before),
        'candidate_edge_count': len(after),
    }


def _cache_keys(elements: list[Element]) -> dict[str, str]:
    """Each declared element's cache key; one `bst show` could not resolve is question marks, read here as none."""
    return {e.uid: (e.cache_key or '').strip('?') for e in elements}


def _nothing_rekeyed(baseline_elements: list[Element], candidate_elements: list[Element]) -> bool:
    """`UX-3416`: every element either graph declares, built or not, has one known key on both sides."""
    before = _cache_keys(baseline_elements)
    return bool(before) and all(before.values()) and before == _cache_keys(candidate_elements)


def _common_rows(
    baseline_result: AnalysisResult,
    candidate_result: AnalysisResult,
    baseline_elements: list[Element],
    candidate_elements: list[Element],
    aside: set[str],
) -> list[dict]:
    before, after = _element_durations(baseline_result), _element_durations(candidate_result)
    keys, wanted = _cache_keys(baseline_elements), _cache_keys(candidate_elements)
    return [
        {
            'uid': uid,
            'presence': 'both',
            'baseline_us': before[uid],
            'candidate_us': after[uid] or 0,
            'same_key': bool(keys.get(uid)) and keys.get(uid) == wanted.get(uid),
            'new_key': bool(keys.get(uid) and wanted.get(uid)) and keys[uid] != wanted[uid],
        }
        for uid in sorted((set(before) & set(after)) - aside)
    ]


# The log's own resolution: a task later than this after all it waited for was held by something that no run records.
_HELD_US = 1_000_000


class _Builders:
    """When each slot of one resource is free, in the recorded run and in the shortened one, taken in the recorded order."""

    def __init__(self, slots: int, first_us: int):
        self.ends, self.idle = ([first_us] * slots, [first_us] * slots), (0, 0)

    def free(self, side: int) -> int:
        return self.ends[side][0]

    def idle_until(self, start_us: int) -> tuple[int, int]:
        """The last time over `_HELD_US` that a slot stood free, up to `start_us`."""
        return (self.free(0), start_us) if start_us - self.free(0) > _HELD_US else self.idle

    def take(self, start_us: int, ends: tuple[int, int]) -> None:
        self.idle = self.idle_until(start_us)
        for side in (0, 1):
            heapq.heapreplace(self.ends[side], ends[side])


def _shortened(recorded: tuple, took: dict[str, int]) -> int:
    """How much shorter the recorded run is with its tasks at `took`, in the recorded order (`UX-3601`).

    A task moves with the dependency or the builder that it waited for. One that stood ready beside a free builder
    waited for neither, so its start stays where the run put it: the saving is never read off a hold nobody recorded."""
    tasks, capacities = recorded
    done, builders, first = ({}, {}), {}, min((task.start_us for task in tasks), default=0)
    for task in sorted(tasks, key=lambda t: (t.start_us, t.finish_us)):
        names = {r.value for r in task.resources or [task.primary_resource] if r} or {'PROCESS'}
        slots = [builders.setdefault(name, _Builders(capacities.get(name, 1), first)) for name in names]
        ready = [max((done[side].get(str(dep), first) for dep in task.dependencies), default=first) for side in (0, 1)]
        free = [max(ready[side], *(slot.free(side) for slot in slots)) for side in (0, 1)]
        idle = [slot.idle_until(task.start_us) for slot in slots]
        stood_ready = min(until for _, until in idle) - max(ready[0], *(since for since, _ in idle)) > _HELD_US
        held = stood_ready or free[0] - task.start_us > _HELD_US
        start = task.start_us if held else free[1] + task.start_us - free[0]
        key = str(task.task_key)
        done[0][key], done[1][key] = task.finish_us, start + took.get(key, task.dur_us)
        for slot in slots:
            slot.take(task.start_us, (done[0][key], done[1][key]))
    return max(done[0].values(), default=0) - max(done[1].values(), default=0)


def _wall_of(baseline: AnalysisResult, candidate: AnalysisResult) -> Optional[Callable]:
    """How much longer some elements made the candidate than at `ratio` times their baseline, read on a recorded run.

    Slower ones are shortened in the candidate and faster ones in the baseline, for a run that grows would need a dispatcher.
    Task by task, as an element's time is its longest one's; a task that one run did not have keeps its time."""
    before, after = (getattr(result, 'recorded', None) for result in (baseline, candidate))
    if not (before and after):
        return None

    def times(recorded, uids, by):
        return {str(t.task_key): round(t.dur_us * by) for t in recorded[0] if t.task_key.element_uid in uids}

    def longer(uids: set[str], ratio: float, slower: bool) -> int:
        if slower:
            return _shortened(after, times(before, uids, ratio))
        return -round(_shortened(before, times(after, uids, 1 / ratio)) * ratio)

    return longer


def _settings(run_dir: Path) -> tuple:
    """Builders and max-jobs as the run recorded them, each `None` where it did not."""
    from .ingest.loader import load_run_context

    path = Path(run_dir) / 'run-context.json'
    try:
        context = load_run_context(path if path.exists() else Path(run_dir) / 'run_context.json')
    except (OSError, ValueError):
        return None, None
    return (context.resource_capacities or {}).get('PROCESS') or context.max_jobs, context.native_max_jobs


def _settings_withhold(baseline_dir: Path, candidate_dir: Path) -> Optional[str]:
    """Why the runs' settings leave the machine's part unproven: they differ, or a run does not record them."""
    pairs = list(zip(_settings(baseline_dir), _settings(candidate_dir)))
    if any(None not in pair and pair[0] != pair[1] for pair in pairs):
        return 'settings-moved'
    return 'settings-unknown' if any(None in pair for pair in pairs) else None


def _total_kind(
    baseline_total_us: float, candidate_total_us: float, ratio: Optional[float], band: Optional[dict]
) -> str:
    """What the total alone says: against the band or the fixed percentage, with `ratio` taken out of the candidate.

    `UX-59`: enough baseline runs give a measured band, already through `widen_band` (`UX-214`); without one the rule
    is `_SIGNIFICANCE_PCT`. The enum comes from here and the sentence from it (`UX-201`).
    """
    at_baseline_speed = candidate_total_us / (ratio or 1)
    delta_us = at_baseline_speed - baseline_total_us
    if band is not None:
        return classify_against_band(at_baseline_speed, band, delta_us=delta_us)
    if abs(delta_us) * 100 < baseline_total_us * _SIGNIFICANCE_PCT:
        return "no_significant_change"
    return "improved" if delta_us < 0 else "regressed"


def _straddles(
    baseline_total_us: Optional[float], candidate_total_us: Optional[float], shift: dict, band: Optional[dict]
) -> bool:
    """`UX-3415`: the two ends of the control group's range do not give one verdict."""
    if shift.get('ratio_low') is None or baseline_total_us is None or candidate_total_us is None:
        return False
    low, high = (
        _total_kind(baseline_total_us, candidate_total_us, shift[end], band) for end in ('ratio_low', 'ratio_high')
    )
    return low != high


def _rekeyed_settle(kind: str, shift: dict, baseline_total_us: float, candidate_total_us: float) -> bool:
    """`UX-3425`: the re-keyed elements by themselves moved the way that the total at the ratio says, and made half of it at least.

    Read on the build's length, not their summed time (`UX-3601`). Less than half and the unchanged elements' noise made it move."""
    group = shift.get('rekeyed') or {}
    if not group.get('settles') or group['moved'] != {'regressed': 'slower', 'improved': 'faster'}.get(kind):
        return False
    ratio = shift.get('ratio') or 1
    made, needed = (group.get('wall_us') or 0) / ratio, candidate_total_us / ratio - baseline_total_us
    return made * needed > 0 and abs(made) * 2 >= abs(needed)


def _beyond_shift(kind: str, raw: str) -> str:
    """`UX-1579`: a total that moved, and that the machine's ratio brings back into place, moved with the host."""
    return "host_speed" if kind == "no_significant_change" and raw != kind else kind


def _kind_of(totals: tuple[float, float], work: tuple[dict, dict], shift: dict, band: Optional[dict]) -> str:
    """What one pair of totals says. A proven or asked-for shift is taken out first, so it is the one the adjusted total earns."""
    before, after = totals
    kind = _total_kind(before, after, shift['ratio'], band)
    if kind in ("improved", "regressed") and _is_different_work(*work, before, band, shift['ratio']):
        kind = "different_work"
    elif _straddles(before, after, shift, band) and not _rekeyed_settle(kind, shift, before, after):
        kind = "no_significant_change"
    elif kind == "improved" and band and above_band(after / (shift['ratio'] or 1), band):
        kind = "within_observed_range"  # UX-4160: over the band, and the baseline took longer yet
    return _beyond_shift(kind, _total_kind(before, after, None, band))


def _judged(
    ends: tuple[tuple[float, float], tuple[float, float]], work: tuple[dict, dict], shift: dict, band: Optional[dict]
) -> tuple[str, Optional[tuple]]:
    """`UX-3621`: the verdict, and the totals it cites where they are not the measured ones.

    A slowdown has to be one with every saving against it, a speedup with every saving for it."""
    least, most = (_kind_of(totals, work, shift, band) for totals in ends)
    if least == "regressed":
        return least, ends[0]
    if most == "improved":
        return most, ends[1]
    return (least if least == most else "different_work"), None


def judged_totals(comparison) -> tuple:
    """`UX-3621`: `(baseline, candidate)` as the verdict cites them."""
    return _reused.of(comparison)[:2]


def _gate_ends(comparison) -> tuple[tuple, tuple]:
    """`UX-3621`: the totals that a gate reads, and the ones that would be furthest over it."""
    baseline_total, candidate_total = (
        (getattr(comparison, side, None) or {}).get('total_duration_us')
        for side in ('baseline_metrics', 'candidate_metrics')
    )
    block = getattr(comparison, 'reused', None)
    if not block or baseline_total is None or candidate_total is None:
        totals = judged_totals(comparison)
        return totals, totals
    return _reused.ends(block, baseline_total, candidate_total)


def reuse_hides(comparison, threshold_pct: Optional[float] = None, against_band: bool = False) -> Optional[float]:
    """`UX-3621`: the slowdown that a passing gate cannot rule out, with what the gate takes out taken out; None where it can."""
    least, most = _gate_ends(comparison)
    if least == most or not regression_gate_failed(comparison, threshold_pct, against_band, most):
        return None
    ratio, _ = _gate_shift(comparison) or (1, 1)
    return most[1] / ratio / most[0] - 1


def reuse_hides_line(comparison, threshold_pct: Optional[float] = None, against_band: bool = False) -> str:
    """`UX-3621`: `reuse_hides` as every surface of the gate says it; empty where it rules a slowdown out."""
    hidden = reuse_hides(comparison, threshold_pct, against_band)
    if hidden is None:
        return ""
    apart = ", once the machine's part is taken out" if _gate_shift(comparison) else ""
    return (
        f"one run took stored output for elements the other built, so it cannot rule out a slowdown of up to "
        f"{hidden * 100:.0f}%{apart}"
    )


def reused_line(comparison) -> Optional[str]:
    """`UX-3621`: the elements that one run took stored output for, for every surface that prints a total."""
    measured = (side.get('total_duration_us') for side in (comparison.baseline_metrics, comparison.candidate_metrics))
    said = _reused.line(getattr(comparison, 'reused', None), tuple(measured)), reused_alone_line(comparison)
    return '; '.join(filter(None, said)) or None


def reused_alone_line(comparison) -> Optional[str]:
    return _reused.alone_line(getattr(comparison, 'reused_alone', None))


def _one_side_built(counts: dict) -> int:
    """How many elements only one of the runs built."""
    return sum(counts.get(name) or 0 for name in BASELINE_ONLY + CANDIDATE_ONLY)


def different_work_reason(comparison) -> str:
    """Why the built sets differ, as one line; `reused_line` says the elements one run took from a cache."""
    counts = (comparison.element_deltas or {}).get('counts') or {}
    if getattr(comparison, 'reused', None) and not _one_side_built(counts):
        return "One run took stored output for elements that the other built, and what that saved is not known closely enough to name a direction"
    return f"The two runs built different elements: {different_work_line(comparison.element_deltas)}"


def _total_ratio(comparison) -> str:
    baseline_total, candidate_total = judged_totals(comparison)
    return f"total x{candidate_total / baseline_total:.3f}"


def host_speed_line(comparison) -> str:
    """The total ratio beside the shift it was read against, as one line."""
    shift = comparison.shift_discount
    tail = {
        'other-host': "the build moved with the host, not beyond it",
        'same-key': "the build moved with the machine, not beyond it",
    }.get(shift['basis'], "the build moved with that shift, not beyond it")
    before, after = judged_totals(comparison)
    if _straddles(before, after, shift, comparison.baseline_band):
        what = "the total does not show" if shift.get('rekeyed') else "nothing here shows"
        ran = f"the build ran {_shift.moved(after / before)}"
        return f"{_shift.lead(shift, ran)}, so {what} what the change did"
    return f"{_shift.lead(shift, _total_ratio(comparison))} - {tail}"


def gate_rule_line(comparison, failed: bool = True) -> str:
    """`UX-2850`: which rule a gate read, where the verdict and the total disagree; empty otherwise."""
    shift = getattr(comparison, 'shift_discount', None) or {}
    against = (comparison.verdict_kind == 'regressed') != failed
    offer = "--discount-shift=never gates the total"
    if _project_unchanged(comparison) and not failed:
        return f"every element kept its cache key, so no change made the build slower; {offer}"
    if not (gate := _gate_shift(comparison)):
        alone = "the gate reads the total alone unless --discount-shift is passed"
        return alone if shift.get('ratio') and against else ""
    if shift.get('basis') != 'same-key':
        return f"the gate reads what is beyond the x{gate[0]:.3f} shift, as --discount-shift={shift['mode']} asks"
    ran = f"the elements that kept their cache key ran x{gate[0]:.3f}"
    if failed:
        said = f"{ran}, and the gate reads what is beyond that"
        base, total = judged_totals(comparison)
        settled = _straddles(base, total, shift, comparison.baseline_band) and _shift.rekeyed_line(shift)
        return f"{said}; {settled}" if settled else said
    ran += f" ({span} with their scatter)" if (span := _shift.uncertain(shift)) else ""
    return f"{ran}, and the gate fails only what is beyond that; {offer}"


def _hidden_change_line(comparison) -> Optional[str]:
    """`UX-3415`: where the range withholds a verdict, the size of change that could be behind it."""
    shift = comparison.shift_discount or {}
    base, total = judged_totals(comparison)
    band = comparison.baseline_band
    held = comparison.verdict_kind in ('host_speed', 'no_significant_change')
    # `UX-3425`: the re-keyed elements' own line says it, and closer.
    if not (held and base and _straddles(base, total, shift, band)) or shift.get('rekeyed'):
        return None
    edge = base * _SIGNIFICANCE_PCT / 100
    high, low = (band['high_us'], band['low_us']) if band else (base + edge, base - edge)
    if band and band.get('observed_low_us') is not None:  # past the band, their own range withholds the direction too
        high, low = max(high, band['observed_high_us']), min(low, band['observed_low_us'])
    # Each end of the verdict asks its own size of change; a band the baseline sits high in asks more of a faster one.
    size = max(
        high * shift['ratio_high'] / shift['ratio'] / base - 1, 1 - low * shift['ratio_low'] / shift['ratio'] / base
    )
    return f"a change under about {size * 100:.0f}% would not show in these two runs"


def rekeyed_line(comparison) -> Optional[str]:
    """`UX-3425`: what the re-keyed elements did by themselves, for every surface that prints a verdict of the durations."""
    if comparison.verdict_kind == 'not_comparable':
        return None
    return _shift.rekeyed_line(getattr(comparison, 'shift_discount', None) or {})


def shift_share_line(comparison) -> Optional[str]:
    """On one host class: the part of an improved or regressed total that the slowest elements share, not taken out.

    Where the control group's range withheld the verdict instead, what that could hide."""
    if hidden := _hidden_change_line(comparison):
        return hidden
    shift = comparison.shift_discount or {}
    ratio = (comparison.element_deltas or {}).get('even_shift_ratio')
    baseline_total, candidate_total = judged_totals(comparison)
    delta = candidate_total - baseline_total if candidate_total is not None and baseline_total is not None else None
    if comparison.verdict_kind not in ('improved', 'regressed') or shift.get('ratio') or not shift:
        return None
    if shift['withheld'] == 'few-timed' and not shift['judges_gate']:
        return None
    why = _shift.undecided(shift)
    # `UX-3416`: the control group counts timed elements only; "not the project" needs every element's key.
    unchanged = shift['withheld'] == 'nothing-rekeyed' and comparison.nothing_rekeyed
    if shift['withheld'] == 'nothing-rekeyed' and not unchanged:
        why = "every timed element kept its cache key, but the project did change: an element was re-keyed, added or removed"
    if not (ratio and baseline_total and delta) or abs(ratio - 1) * 100 < _SIGNIFICANCE_PCT:
        said = shift['judges_gate'] or shift['withheld'] == 'machine-still' or unchanged
        return why if said else None
    share = f"{(ratio - 1) * 100:+.1f}% shift of the total's {delta / baseline_total * 100:+.1f}%"
    # Nothing reached them where no key moved, so the change is not offered as a cause.
    cause = why if unchanged else f"the machine, or a change that reaches them all ({why})"
    return f"the slowest elements share a {share}: {cause}"


def host_adjusted_line(comparison) -> Optional[str]:
    """An improved/regressed total beside the shift's prediction it was read against."""
    shift = comparison.shift_discount or {}
    baseline_total, candidate_total = judged_totals(comparison)
    if comparison.verdict_kind not in ('improved', 'regressed') or not shift.get('ratio'):
        return None
    if not baseline_total or candidate_total is None:
        return None
    off_s = (candidate_total - shift['ratio'] * baseline_total) / US_PER_S
    what = "the median" if shift['basis'] == 'other-host' else "that"
    return (
        f"{_shift.lead(shift, _total_ratio(comparison))} - "
        f"{abs(off_s):.2f}s {'slower' if off_s > 0 else 'faster'} than {what} predicts"
    )


def _not_both(before: dict, after: dict, aside: dict[str, str], element_diff: dict) -> dict[str, str]:
    """The presence of each timed element that has no delta: one run built it, or took stored output for it."""
    # A side with no declared elements cannot show that one joined or left it.
    joined = {row['element_uid'] for row in element_diff['new']} if element_diff['baseline_element_count'] else set()
    left = set(element_diff['removed']) if element_diff['candidate_element_count'] else set()
    found = dict.fromkeys(aside, _reused.PRESENCE)
    for uid in set(before) | set(after):
        if before.get(uid) is None:
            found[uid] = CANDIDATE_ONLY[uid not in joined]
        elif after.get(uid) is None:
            found[uid] = BASELINE_ONLY[uid not in left]
    return found


def _element_deltas(
    baseline_result: AnalysisResult,
    candidate_result: AnalysisResult,
    run_verdict_kind: Optional[str],
    not_both: dict[str, str],
    untimed: set[str],
) -> dict:
    """Which elements changed, and by how much (`UX-221`).

    `bga compare` answers "this build got slower"; the next question is
    always "because of what?", and until this the payload could not say.
    `_element_diff` above covers the elements a change *added or
    removed* - and, measured, those were the only two cases any element
    appeared in `compare/v1` at all. An element present in both runs
    whose duration tripled appeared nowhere, which is the case the
    question is actually about.

    Two orthogonal fields per row, deliberately:

    `presence` is a fact about the join - `both`, `appeared`,
    `disappeared`, or `not_built_in_*` where the graph of the run that
    did not time it still holds it (`UX-3777`). `verdict_kind` is a judgement, from the closed set
    `UX-214` fixed. An element in only one run has **no delta**, so its
    verdict is `not_comparable` rather than a signed number: treating a
    disappeared element as a delta from zero would read as the largest
    improvement in the run, which is the failure this split exists to
    prevent.

    When the run as a whole declined to call the change - either
    `no_significant_change` or `within_observed_range` - every row
    inherits that verdict rather than being coloured improved or
    regressed. A page that reports "no significant change" and then
    paints five elements as regressions is contradicting itself, and the
    run verdict is the one with a noise band behind it. The signed
    `delta_us` is still published on every such row: the number is a
    measurement and stands, it is the *judgement* that defers.

    Per-element deltas are **not themselves banded** - judging one
    element against a set of runs is a real statistical question and out
    of scope here - and the schema says so where a reader will meet it.
    """
    declined = ('within_observed_range', 'no_significant_change')
    if run_verdict_kind in ('different_work', 'host_speed'):
        # By construction no common element moved (beyond the host), so its rows are uncoloured.
        run_verdict_kind = 'no_significant_change'
    baseline_durations = _element_durations(baseline_result)
    candidate_durations = _element_durations(candidate_result)
    inside_noise = run_verdict_kind in declined

    rows = []
    for uid in sorted(set(baseline_durations) | set(candidate_durations)):
        before = baseline_durations.get(uid)
        after = candidate_durations.get(uid)
        if uid in not_both or before is None or after is None:
            presence, delta, verdict = not_both[uid], None, 'not_comparable'
        else:
            presence, delta = 'both', after - before
            if inside_noise:
                verdict = run_verdict_kind
            elif delta > 0:
                verdict = 'regressed'
            elif delta < 0:
                verdict = 'improved'
            else:
                verdict = 'no_significant_change'
        rows.append(
            {
                'element_uid': uid,
                'baseline_us': before,
                'candidate_us': after,
                'delta_us': delta,
                'presence': presence,
                'verdict_kind': verdict,
            }
        )

    # Ranked by what moved most. A row with no delta cannot be ranked
    # against one that has one, so the rows only one run built sort
    # after the measurable ones rather than being given a stand-in
    # magnitude - the same refusal as the verdict above. Among themselves they go by their own time (UX-2851).
    rows.sort(
        key=lambda row: (
            row['delta_us'] is None,
            -abs(row['delta_us'] or 0),
            -(row['candidate_us'] or row['baseline_us'] or 0) if row['delta_us'] is None else 0,
            row['element_uid'],
        )
    )
    # `UX-1400`: what each element moved beyond the median ratio - an outlier against a uniform host drift.
    of_the_machine = [row for row in rows if row['element_uid'] not in untimed]
    median_ratio, median_ratio_n = _shift.median_ratio(of_the_machine)
    for row in rows:
        both = row['presence'] == 'both' and median_ratio is not None
        row['residual_us'] = round(row['candidate_us'] - median_ratio * row['baseline_us']) if both else None
    even_shift_ratio, even_shift_n = _shift.even_shift(of_the_machine)
    counts: dict[str, int] = dict.fromkeys(('grew', 'shrank', 'unchanged', 'appeared', 'disappeared'), 0)
    for row in rows:
        if row['presence'] != 'both':
            counts[row['presence']] = counts.get(row['presence'], 0) + 1
        elif row['delta_us'] > 0:
            counts['grew'] += 1
        elif row['delta_us'] < 0:
            counts['shrank'] += 1
        else:
            counts['unchanged'] += 1
    return {
        'rows': rows,
        'counts': counts,
        'ranked_by': 'absolute-duration-delta',
        'banded': False,
        'median_ratio': median_ratio,
        'median_ratio_n': median_ratio_n,
        'even_shift_ratio': even_shift_ratio,
        'even_shift_n': even_shift_n,
    }


# UX-79: the share of newly-added work that may land on the critical path
# before the marginal gate fires. Measured on fixtures at two scales: a
# well-added pair scores 0.00 and a serialized pair 1.00, at 11 elements
# and at 1201 - so the threshold sits in a wide, scale-invariant gap
# rather than being tuned to one project's size.
DEFAULT_MAX_ADDITION_STRETCH = 0.5


def compute_marginal_efficiency(element_diff: dict) -> Optional[dict]:
    """How much of the work this change *added* landed on the critical
    path (`UX-79`).

    The whole-build efficiency gate is an average, so its sensitivity is
    inversely proportional to project size: measured on real builds, two
    maximally-mis-added elements moved global occupancy 6.1pp in an
    11-element project - barely past the 5.0pp default - and the same two
    elements added to a 90-element closure would move it under 1pp and
    pass. A gate that gets weaker as the project grows is weakest exactly
    where CI matters most.

    `stretch` is scale-invariant because it mentions only the added
    elements: `added_critical_path_us / added_work_us`, in [0, 1].

    - **0** - the additions are fully absorbed by existing parallelism;
      they cost wall-clock nothing.
    - **1** - every second of added work extended the chain; the
      additions are perfectly serial.

    Returns None when the change added no measured work, which is the
    ordinary case for a change that edits rather than adds - the gate
    then has nothing to say and must not invent a verdict.
    """
    added = element_diff.get('new') or []
    added_work_us = sum(entry['duration_us'] for entry in added)
    if added_work_us <= 0:
        return None
    added_path_us = sum(entry['duration_us'] for entry in added if entry['on_critical_path'])
    return {
        'added_elements': [entry['element_uid'] for entry in added],
        'added_work_us': added_work_us,
        'added_critical_path_us': added_path_us,
        'stretch': added_path_us / added_work_us,
        'on_critical_path': [entry['element_uid'] for entry in added if entry['on_critical_path']],
    }


def _check_comparability(baseline_elements: list[Element], candidate_elements: list[Element]) -> Optional[str]:
    """Flag (don't block) when the two runs' graphs look like they might not even be the same project - less than half
    the element UIDs shared between them. An empty element list on either side means there's nothing to compare
    structurally, so it's silently skipped rather than warned about (a different, already-obvious problem)."""
    baseline_uids = {e.uid for e in baseline_elements}
    candidate_uids = {e.uid for e in candidate_elements}
    if not baseline_uids or not candidate_uids:
        return None
    overlap = baseline_uids & candidate_uids
    overlap_frac = len(overlap) / max(len(baseline_uids), len(candidate_uids))
    if overlap_frac < 0.5:
        return (
            f"baseline has {plural(len(baseline_uids), 'element')}, "
            f"candidate has {len(candidate_uids)} - only shared {plural(len(overlap), 'element UID')} "
            "(less than half) - these runs may not be the same project"
        )
    return None


def _build_failure_detail(name: str, result) -> dict:
    """What failed in this run, and how much of it ran at all.

    `UX-156`. Everything comes off the `build_failed` violation
    (`UX-54`, extended here): `AnalysisResult` carries no `run_context`,
    so the counts have to be recorded by the analyzer, which does have
    one. They come from BuildStream's own closing Pipeline Summary
    (`UX-55`'s `queue_summary`) - the only place that says how many
    elements were *scheduled* rather than how many produced tasks - and
    are `None` on a capture taken before that field existed, where the
    wording drops the clause rather than guessing.
    """
    failed: list[str] = []
    built = scheduled = cached = None
    interrupted = False
    suspended = None
    for violation in result.violations or []:
        if violation.get('type') == 'build_failed':
            failed = list(violation.get('failed_elements') or [])
            built = violation.get('built_count')
            scheduled = violation.get('scheduled_count')
            cached = violation.get('cached_count')
            interrupted = bool(violation.get('interrupted'))
            suspended = violation.get('suspended')
            break
    return {
        'run': name,
        'failed_elements': failed,
        'built': built,
        'scheduled': scheduled,
        'cached': cached,
        'interrupted': interrupted,
        'suspended': suspended,
    }


def _count_clause(detail: dict) -> Optional[str]:
    """How far the build got, without calling cache hits casualties.

    `UX-164` item 3. This said "0 of 7 scheduled elements built" for a
    run whose queue was processed 0, skipped 6, failed 1 - six elements
    were already cached and never needed building, so the sentence
    overstated the damage sevenfold. Say what happened to each.
    """
    built, cached = detail.get('built'), detail.get('cached')
    if built is None:
        return None
    parts = [f"{built} built"]
    if cached:
        parts.append(f"{cached} already cached")
    return ", ".join(parts)


def _describe_build_failures(details: list[dict]) -> str:
    """The verdict's parenthetical: which run died, on what, how far in.

    One sentence, because it replaces IMPROVED/REGRESSED on the line the
    user actually reads.
    """
    parts = []
    for detail in details:
        counted = _count_clause(detail)
        if detail.get('suspended') and not detail['failed_elements'] and not detail.get('interrupted'):
            # UX-185: the durations are not measurements, so there is
            # nothing to verdict - the same refusal, for a third reason.
            slept = detail['suspended'].get('suspended_seconds', 0)
            clause = f"the {detail['run']} capture spans a suspend ({slept:.0f}s of sleep)"
        elif detail.get('interrupted') and not detail['failed_elements']:
            # UX-157: say what happened. "The build failed" is wrong here
            # and would send a user looking for a compile error that does
            # not exist.
            clause = f"the {detail['run']} build was interrupted"
            if counted:
                clause += f" ({counted})"
        else:
            named = ", ".join(detail['failed_elements'][:3]) or "no element named"
            if len(detail['failed_elements']) > 3:
                named += f", +{len(detail['failed_elements']) - 3} more"
            clause = f"the {detail['run']} build failed ({named}"
            clause += f"; {counted})" if counted else ")"
        parts.append(clause)
    return "; ".join(parts) + " - duration deltas of an unfinished build are not a measurement"


def _check_run_modes(baseline_result: AnalysisResult, candidate_result: AnalysisResult) -> Optional[str]:
    """UX-55: flag (don't block) a comparison between a caches-off run
    and an incremental one.

    Returns None when both runs are the same mode, or when either does
    not say - `unknown` must not be guessed into either bucket, and a
    warning on every pre-UX-55 capture would train the reader to ignore
    the field.
    """
    modes = tuple((result.confidence or {}).get('run_mode') for result in (baseline_result, candidate_result))
    if 'unknown' in modes or None in modes or modes[0] == modes[1]:
        return None
    from .findings import a_run

    return (
        f"baseline is {a_run(str(modes[0]))} and candidate is {a_run(str(modes[1]))} - "
        "their durations and floors differ by however much the cache "
        "happened to hold, which says nothing about whether the build got "
        "worse; compare a nightly against a nightly and a pre-commit run "
        "against a pre-commit run"
    )


def _run_mode_next_step(candidate_result: AnalysisResult) -> str:
    """`UX-1323`: what to do after a run_mode refusal; `UX-3224`: the stored run that pairs, by name."""
    from .findings import (
        _store_paths,
        fresh_flags,
        newest_run_of_mode,
        recorded_capture,
        run_token,
        unpaired_note,
    )

    mode = str((candidate_result.confidence or {}).get('run_mode'))
    instance = getattr(candidate_result, 'run_instance', None) or {}
    run_dir = (instance.get('run_dir') or '').strip()
    project, in_store = _store_paths(run_dir)
    project = os.path.abspath(str(project)) if in_store else ''
    targets = [t for t in instance.get('targets') or [] if t]
    stored = run_dir if in_store else None
    flags, build, _ = recorded_capture(stored, targets or ['<target>'])

    def command(fresh: list) -> str:
        return qty.command_line(['bga', 'snapshot', *fresh, *flags, '--', *build])

    capture = command(fresh_flags(stored, mode))
    where = f" — run it in {project}." if in_store else ""
    if any(v.get('type') == 'build_failed' for v in candidate_result.violations or []):
        return (
            "the candidate build did not complete, so no comparison with it is a measurement; "
            f"capture one that completes: {capture}{where}"
        )
    own = os.path.normpath(run_dir).split(os.sep)[-2] if in_store else ''
    if in_store:
        stamp = newest_run_of_mode(project, mode, own)
        if stamp:
            baseline = run_token(os.path.join(project, '.bga', 'runs', stamp, 'run'))
            paired = qty.command_line(['bga', 'compare', baseline, run_token(run_dir)])
            return f"{stamp} is the newest earlier {mode} run that pairs with this one: {paired}{where}"
    if producer.comparison_movement(instance, {'producer': producer.stamp()}):
        return (
            "no new capture pairs with this one, measured under other published contracts; "
            f"capture both sides again: {capture}{where}"
        )
    note = None
    if in_store:
        note = unpaired_note(project, mode, own) or (None if mode == 'incremental' else "no earlier full run is stored")
    if mode == 'incremental':
        said = (
            "the next incremental snapshot pairs with this one; "
            f"for a run that pairs with a full baseline: {command(['--fresh-cache'])}"
        )
    else:
        said = f"for one that pairs with this: {capture}"
    return f"{note}; {said}{where}" if note else f"{said}{where}"


def _candidate_diagnosis(candidate_result: AnalysisResult) -> Optional[dict]:
    """UX-229: the candidate's own headline claim, with its chain.

    Read out of the candidate's `analyze/v1` rather than re-derived
    here - the same object the terminal prints and the page draws, so
    "why do you say chain-bound" has one answer across three surfaces.
    Imported inside the function: `bga.report.json` imports this module
    for its comparison types, and a top-level import back would be a
    cycle.
    """
    from . import provenance as _provenance
    from .report.json import build_document

    try:
        # UX-1073: a published analysis is already this document.
        document = getattr(candidate_result, 'published_document', None) or build_document(candidate_result)
    except Exception:  # pragma: no cover
        # The verdict must not cost a reader the comparison, which is
        # this file's standing rule for every optional enrichment.
        return None
    headline = document.get('headline') or {}
    # `UX-344`: the chain is published once per claim at the top level,
    # so the diagnosis's record is looked up by its claim id rather than
    # read out of the headline it explains. The record still travels
    # *inside* this comparison - a consumer reading `compare/v2` has no
    # second document to resolve it against - which is why `document`
    # names the contract its paths walk.
    record = _provenance.for_claim(document, 'diagnosis')
    if not record:
        return None
    return {'diagnosis': headline.get('diagnosis'), 'sentence': headline.get('sentence'), 'provenance': record}


def within_noise(moved_us: float, baseline_total_us: float, band: Optional[dict]) -> bool:
    """A movement smaller than half the width the total's verdict is judged against."""
    if band is not None:
        return moved_us * 2 < band['high_us'] - band['low_us']
    return moved_us * 100 < baseline_total_us * _SIGNIFICANCE_PCT


def _is_different_work(
    before: dict[str, int],
    after: dict[str, int],
    baseline_total_us: float,
    band: Optional[dict],
    ratio: Optional[float],
) -> bool:
    """`UX-1323`: the built sets differ and the common elements' summed |delta|, past `ratio`, stays inside the band."""
    if set(before) == set(after):
        return False
    moved_us = sum(abs((after[uid] or 0) / (ratio or 1) - (before[uid] or 0)) for uid in set(before) & set(after))
    return within_noise(moved_us, baseline_total_us, band)


def different_work_line(element_deltas: Optional[dict]) -> str:
    """The elements each run built that the other did not, as one line."""
    rows = (element_deltas or {}).get('rows') or []

    def named(presences: tuple) -> str:
        uids = [row['element_uid'] for row in rows if row.get('presence') in presences]  # by their own time
        if not uids:
            return "nothing"
        more = len(uids) - DIFFERENT_WORK_NAMED
        return ", ".join(uids[:DIFFERENT_WORK_NAMED]) + (f" (+{more} more)" if more > 0 else "")

    return f"only the baseline built {named(BASELINE_ONLY)}; only the candidate built {named(CANDIDATE_ONLY)}"


# UX-593: the claim id the run verdict's chain is published under, and
# the module its rule constants live in.
VERDICT_CLAIM = 'verdict'
VERDICT_RULE_MODULE = 'bga/compare.py'

# How many crossing elements the chain cites by name. The *count* of
# every element that crossed is cited beside them as a reference into
# `element_deltas.counts`, so five is five of a stated number rather
# than the whole story - `UX-187`'s named elision, in the record.
VERDICT_CULPRITS_CITED = 5

# Which published count answers "how many elements crossed", per
# verdict. A declined verdict has none: no element is coloured on its
# own when the run itself would not be.
_CROSSING_COUNT = {'regressed': 'grew', 'improved': 'shrank'}


def _host_adjusted(kind: str, document: dict) -> Optional[float]:
    """`UX-1689`: the ratio a shown improved/regressed verdict was read against, else `None`."""
    return (document.get('shift_discount') or {}).get('ratio') if kind in ('improved', 'regressed') else None


def _host_adjusted_culprits(kind: str, median: float, document: dict) -> list[dict]:
    """Elements in both runs on the verdict's side of the median ratio, ranked by seconds beyond its prediction."""
    sign = 1 if kind == 'regressed' else -1
    rows = (document.get('element_deltas') or {}).get('rows') or []
    over = [
        (sign * (row['candidate_us'] - median * row['baseline_us']), row)
        for row in rows
        if row.get('presence') == 'both'
    ]
    return [row for excess, row in sorted(over, key=lambda pair: -pair[0]) if excess > 0]


#: Per basis: why the total is read against a ratio, and what the ratio is over.
_SHIFT_BASIS = {
    'other-host': ("the hosts differ", "the median element ratio"),
    'same-key': (
        "the timed elements that kept their cache key moved too, and the change did not reach them",
        "their ratio in total",
    ),
    'all-elements': ("--discount-shift=always was passed", "the ratio the slowest elements share"),
}


def _shift_basis(document: dict) -> tuple[str, str]:
    return _SHIFT_BASIS[(document.get('shift_discount') or {}).get('basis') or 'other-host']


def _band_rule(band: Optional[dict], shortfall: Optional[dict], left_out: bool = False) -> tuple:
    """`(constant, value, what the total was held against)` for the run's band, or the fixed percentage."""
    if band and not band.get('widened_to_fixed_pct'):
        name, threshold = 'DEFAULT_BAND_K', band.get('k')
        where = f"the noise band from {band.get('n')} baseline runs (median +/- {band.get('k'):g}x scaled MAD)"
    elif band:
        name, threshold = '_SIGNIFICANCE_PCT', _SIGNIFICANCE_PCT
        where = (
            f"the noise band from {band.get('n')} baseline runs, widened "
            f"to the fixed {_SIGNIFICANCE_PCT}% rule because it came out "
            f"narrower than it"
        )
    else:
        name, threshold = '_SIGNIFICANCE_PCT', _SIGNIFICANCE_PCT
        why = (
            f"{plural(shortfall['supplied'], 'baseline run')} {'was' if shortfall['supplied'] == 1 else 'were'} "
            f"{'usable' if left_out else 'supplied'} and a measured band needs {shortfall['required']}"
            if shortfall
            else "no baseline set was supplied, so no measured band was derived"
        )
        where = f"the fixed {_SIGNIFICANCE_PCT}% band around the baseline ({why})"
    return name, threshold, where


def _different_work_sentence(where: str, reused: bool) -> str:
    """Why no direction is claimed."""
    if reused:
        return (
            "but one run took stored output for elements the other built, and what that saved is not known closely enough: "
            "different_work, and no direction is claimed for the build."
        )
    return (
        f"which is outside {where} - but no element present "
        f"in both runs moved by that much between them, so what moved is "
        f"the elements only one run built: different_work, and no "
        f"direction is claimed for the build."
    )


def _verdict_rule(kind: str, document: dict) -> dict:
    """The rule the run verdict actually fired on, read live.

    Three cases, and the third is the one a copied literal would get
    wrong: a band narrower than the fixed percentage is *widened to it*
    by `widen_band`, after which the number the verdict was judged
    against is `_SIGNIFICANCE_PCT` and not the band's `k` at all.
    """
    band = document.get('baseline_band') or None
    baseline_total, candidate_total = _reused.totals(document)
    measured = tuple((document.get(side) or {}).get('total_duration_us') for side in ('baseline', 'candidate'))
    read = (baseline_total, candidate_total) != measured
    pct = (
        ((candidate_total - baseline_total) / baseline_total * 100)
        if (baseline_total and candidate_total is not None)
        else None
    )
    against = (
        f"The candidate{', with the time added that stored output can have saved,' if read else ''} is {pct:+.1f}% against baseline run {document.get('baseline_run_id') or '(no run identity)'}"
        if pct is not None
        else f"The candidate is compared against baseline run {document.get('baseline_run_id') or '(no run identity)'}"
    )
    name, threshold, where = _band_rule(
        band, document.get('baseline_band_shortfall'), bool(document.get('baseline_band_skipped_for_reuse'))
    )
    shift = document.get('shift_discount') or {}
    ratio = shift.get('ratio')
    span = _shift.uncertain(shift)
    # `UX-3415`: the control group's range, not the 1% or the baseline band, is what held this one back.
    held = kind == 'host_speed' and _straddles(baseline_total, candidate_total, shift, band)
    adjusted = (
        f"{against}, and {(candidate_total or 0) / ratio / US_PER_S:.2f}s once the "
        f"x{ratio:.3f} of {_shift_basis(document)[1]} is taken out"
        if ratio
        else against
    )
    crossed = kind in ('regressed', 'improved', 'within_observed_range', 'different_work', 'host_speed')
    if kind == 'different_work':
        counts = (document.get('element_deltas') or {}).get('counts') or {}
        saved = bool(document.get('reused')) and not _one_side_built(counts)
        sentence = f"{adjusted}, {_different_work_sentence(where, saved)}"
    elif held:
        name, threshold, crossed = 'DEFAULT_BAND_K', DEFAULT_BAND_K, False
        sentence = (
            f"{against}, but the elements that did not change ran {_shift.spread(shift['ratio_low'], shift['ratio_high'])}; "
            f"the two ends give different verdicts, so none is claimed: host_speed."
        )
    elif kind == 'host_speed':
        sentence = (
            f"{against}, which is outside {where} - but {_shift_basis(document)[0]} "
            f"and the total sits where {_shift_basis(document)[1]} puts it: host_speed, and "
            f"no direction is claimed for the build."
        )
    elif kind == 'within_observed_range':
        sentence = (
            f"{adjusted}, which is outside {where} but inside the range "
            f"the baseline runs themselves reached - so "
            f"within_observed_range, and the duration verdict is "
            f"withheld rather than issued against the set's own spread"
            + (
                "; a gate by `--band-from-class` can fail all the same, where a faster build did the same work."
                if pct and pct > 0
                else "."
            )
        )
    elif kind == 'no_significant_change':
        sentence = (
            f"{against}, which is inside {where} - so "
            f"no_significant_change, and no element is coloured on "
            f"its own when the run itself was not."
        )
    elif (median := _host_adjusted(kind, document)) is not None:
        baseline_s, candidate_s = ((total or 0) / US_PER_S for total in (baseline_total, candidate_total))
        off_s = candidate_s - median * baseline_s
        culprits = _host_adjusted_culprits(kind, median, document)
        side = 'slower' if kind == 'regressed' else 'faster'
        counts = (document.get('element_deltas') or {}).get('counts') or {}
        if culprits:
            named = ", ".join(
                f"{row['element_uid']} ({(row['candidate_us'] - median * row['baseline_us']) / US_PER_S:+.2f}s)"
                for row in culprits[:VERDICT_CULPRITS_CITED]
            )
            tail = (
                f"{plural(len(culprits), 'element')} present in both runs ran {side} than that ratio predicts; "
                f"largest by excess: {named}"
            )
        elif _one_side_built(counts):
            tail = "No element present in both runs ran beyond that ratio, so what moved is in the elements only one run built"
        else:
            tail = f"No single element ran {side} than that ratio predicts"
        both = f" (uncertain from {span}, and both ends give {kind})" if span else ""
        if _straddles(baseline_total, candidate_total, shift, band):
            alone = _shift.rekeyed_line(shift)
            both = f" (uncertain from {span}, whose ends differ, so the changed elements decide: {alone})"
        sentence = (
            f"{against}, but {_shift_basis(document)[0]}, so the total is read against {_shift_basis(document)[1]} "
            f"x{median:.3f}{both}, which predicts {median * baseline_s:.2f}s from the baseline's {baseline_s:.2f}s; "
            f"the candidate's {candidate_s:.2f}s is {abs(off_s):.2f}s {'slower' if off_s > 0 else 'faster'} "
            f"than that - so {kind}. {tail}."
        )
    else:
        counts = (document.get('element_deltas') or {}).get('counts') or {}
        moved = counts.get(_CROSSING_COUNT.get(kind, ''), 0)
        crossers = (
            f"{plural(moved, 'element')} present in both runs "
            f"{_CROSSING_COUNT.get(kind, 'moved')}, and the "
            f"{min(moved, VERDICT_CULPRITS_CITED)} largest are cited"
            if moved
            else "No element present in both runs "
            f"{_CROSSING_COUNT.get(kind, 'moved')}, so what moved is "
            + ("in the elements only one run built" if _one_side_built(counts) else "outside the elements' own time")
        )
        sentence = f"{against}, which is outside {where} - so {kind}. {crossers}."
    return {
        'name': name,
        'threshold': threshold,
        'comparison': '>' if crossed else '<=',
        # No published field is in the unit either threshold is in -
        # scaled-MAD units and a percentage of the baseline - so the
        # path is null rather than pointed at a duration it is not.
        'observed_path': None,
        'sentence': sentence,
        'module': VERDICT_RULE_MODULE,
    }


def _shift_paths(kind: str, shift: dict) -> list[str]:
    """The control group's range and the re-keyed elements' own reading, where the verdict asked them."""
    paths = []
    if kind in ('host_speed', 'improved', 'regressed') and _shift.uncertain(shift):
        paths += ['shift_discount.ratio_low', 'shift_discount.ratio_high']
    if shift.get('rekeyed'):
        paths += ['shift_discount.rekeyed.ratio', 'shift_discount.rekeyed.beyond_us']
    return paths


def verdict_provenance(comparison, document: Optional[dict] = None) -> Optional[dict]:
    """`UX-593`: the chain behind the **run verdict**.

    `UX-229` gave every `analyze/v5` claim a record - evidence refs, the
    rule that fired, the query that deepens it - and a comparison
    carries the candidate run's diagnosis chain at
    `candidate_diagnosis.provenance`. That answers *why does the
    candidate look like this*, which is not the sentence a contributor
    argues with; `why did you call this REGRESSED` had no published
    answer at all.

    The same object one document over: every `evidence[].path` walks
    `compare/v2` itself, so a reader follows the reference into the
    payload already in front of them rather than into a second command's
    output. The culprits are `UX-221`'s rows, cited by element uid -
    `element_deltas.rows[element_uid=core.bst].delta_us` - because a
    record that copied them would be a second ranking to disagree with
    the first.

    `None` for a refusal: `not_comparable` states its own reason and no
    band arithmetic ran behind it.
    """
    from . import provenance as _provenance

    kind = getattr(comparison, 'verdict_kind', None)
    if kind in (None, 'not_comparable'):
        return None
    document = comparison.to_dict() if document is None else document
    paths = ['baseline_run_id', 'baseline.total_duration_us', 'candidate.total_duration_us', 'deltas.total_duration_us']
    if document.get('baseline_band'):
        paths += ['baseline_band.n', 'baseline_band.low_us', 'baseline_band.high_us']
    crossing = _CROSSING_COUNT.get(kind)
    # `residual_us` is what a row moved beyond the median ratio, so only that basis cites it.
    by_median = (document.get('shift_discount') or {}).get('basis') in (None, 'other-host')
    ratio_path = 'element_deltas.median_ratio' if by_median else 'shift_discount.ratio'
    if document.get('reused'):
        paths += ['reused.baseline_saved_us', 'reused.candidate_saved_us', 'reused.read_total_us']
    if kind == 'different_work':
        counted = (document.get('element_deltas') or {}).get('counts') or {}
        paths += ['element_deltas.counts.appeared', 'element_deltas.counts.disappeared']
        paths += [f'element_deltas.counts.{name}' for name in (BASELINE_ONLY[1], CANDIDATE_ONLY[1]) if name in counted]
    if kind == 'host_speed':
        paths.append(ratio_path)
    paths += _shift_paths(kind, document.get('shift_discount') or {})
    median = _host_adjusted(kind, document)
    if median is not None:
        paths.append(ratio_path)
        paths += [
            f"element_deltas.rows[element_uid={row['element_uid']}].{'residual_us' if by_median else 'delta_us'}"
            for row in _host_adjusted_culprits(kind, median, document)[:VERDICT_CULPRITS_CITED]
        ]
    elif crossing:
        paths.append(f'element_deltas.counts.{crossing}')
        rows = (document.get('element_deltas') or {}).get('rows') or []
        # Already ranked by absolute delta, so the head is the largest.
        culprits = [row for row in rows if row.get('presence') == 'both' and row.get('verdict_kind') == kind]
        paths += [
            f"element_deltas.rows[element_uid={row['element_uid']}].delta_us"
            for row in culprits[:VERDICT_CULPRITS_CITED]
        ]
    evidence = []
    for path in paths:
        value = _provenance.resolve(document, path)
        row = {
            'path': path,
            'resolved': value is not _provenance.UNRESOLVED,
            'value': None if value is _provenance.UNRESOLVED else value,
        }
        quantity = schemas.quantity_for_path(path, schemas.COMPARE)
        if quantity:
            row['quantity'] = quantity
        evidence.append(row)
    return {
        'claim': VERDICT_CLAIM,
        'kind': 'verdict',
        'document': schemas.COMPARE,
        'evidence': evidence,
        'rule': _verdict_rule(kind, document),
        # No library question deepens a two-run verdict: `TRACE_QUERIES`
        # is keyed by the claims of one run's analysis, and pointing at
        # one of those would deepen the candidate, not the comparison.
        'trace_query': None,
        'unpublished_inputs': [],
    }


def _compare_results(
    baseline_result: AnalysisResult,
    candidate_result: AnalysisResult,
    baseline_elements: list[Element],
    candidate_elements: list[Element],
    baseline_band: Optional[dict] = None,
    baseline_band_shortfall: Optional[dict] = None,
    baseline_band_sources: Optional[list] = None,
    candidate_dependencies: Optional[list] = None,
    baseline_dependencies: Optional[list] = None,
    discount_shift: Optional[str] = None,
    settings: Optional[str] = None,
) -> ComparisonResult:
    baseline_metrics = _numeric_metrics(baseline_result)
    candidate_metrics = _numeric_metrics(candidate_result)
    deltas = _deltas(baseline_metrics, candidate_metrics)

    baseline_confidence = (baseline_result.confidence or {}).get('primary')
    candidate_confidence = (candidate_result.confidence or {}).get('primary')
    low_reasons: list[str] = []
    if baseline_confidence is None or baseline_confidence < _CONFIDENCE_HIGH:
        low_reasons.append('baseline_confidence')
    if candidate_confidence is None or candidate_confidence < _CONFIDENCE_HIGH:
        low_reasons.append('candidate_confidence')
    low_confidence = bool(low_reasons)

    # UX-78: both checks are recorded structurally as well as in prose.
    # They used to *only* flag, while README/guide promised a refusal -
    # and a golden fixture against a real run produced
    # `Verdict: REGRESSED (+105668.8%)`, exit 0, and exit 4 under the
    # gate, so a CI artifact-path bug read as "your build got slower".
    # The refusal itself lives in the CLI (it is an exit-code decision);
    # what belongs here is naming which check failed.
    element_diff = _element_diff(
        baseline_result,
        candidate_result,
        baseline_elements,
        candidate_elements,
    )
    marginal_efficiency = compute_marginal_efficiency(element_diff)

    # UX-92 stage 2: which of the candidate's rebuilds were not earned.
    #
    # Reads `signals.element_durations` directly rather than through
    # `_element_durations`, whose pre-UX-79 fallback degrades to the
    # critical path - and a *path membership* list is not a *built*
    # list. That fallback silently reported `toolchain.bst` as churn on
    # a run that built nothing at all, with a wasted time of 0, which is
    # how it was caught. An analysis that does not publish the signal
    # gets no churn block rather than a guessed one: "not measured" and
    # "nothing rebuilt" are different facts and only one of them is an
    # all-clear.
    built_durations = (getattr(candidate_result, 'signals', None) or {}).get('element_durations')
    # UX-93: the baseline's built set and both runs' modes decide whether
    # an unchanged-key rebuild is waste, a cache-retention failure, or
    # simply what a caches-off run does. All three are already computed
    # and sitting in the two results; the round-11 call passed none of
    # them, which is how a deliberate cut came to be reported as 4604
    # seconds that "bought nothing".
    baseline_durations = (getattr(baseline_result, 'signals', None) or {}).get('element_durations')
    candidate_built = getattr(candidate_result, 'built_elements', None)
    baseline_built = getattr(baseline_result, 'built_elements', None)
    cache_churn = (
        compute_cache_churn(
            baseline_elements,
            candidate_elements,
            candidate_dependencies,
            set(built_durations) if candidate_built is None else candidate_built,
            built_durations,
            baseline_built=(
                baseline_built
                if baseline_built is not None
                else (set(baseline_durations) if isinstance(baseline_durations, dict) else None)
            ),
            candidate_run_mode=(candidate_result.confidence or {}).get('run_mode'),
            baseline_run_mode=(baseline_result.confidence or {}).get('run_mode'),
        )
        if isinstance(built_durations, dict)
        else {}
    )

    mismatches: list[dict] = []
    comparability_warning = _check_comparability(baseline_elements, candidate_elements)
    if comparability_warning:
        mismatches.append({'check': 'shared_elements', 'message': comparability_warning})

    # UX-55: the two CI scenarios are not comparable to each other. A
    # caches-off nightly builds everything; a pre-commit run builds
    # whatever the change invalidated. Their total durations, floors and
    # occupancy differ by however much the cache happened to hold, which
    # has nothing to do with whether the build got worse. Flagged with
    # the same weight as "these may not be the same project", because it
    # is the same kind of mistake.
    mode_warning = _check_run_modes(baseline_result, candidate_result)
    if mode_warning:
        mismatches.append({'check': 'run_mode', 'message': mode_warning, 'next': _run_mode_next_step(candidate_result)})
        comparability_warning = f"{comparability_warning}; {mode_warning}" if comparability_warning else mode_warning

    # UX-186: and whether the two were measured on the same machine at
    # all. Before this there was no host check of any kind, so a
    # baseline captured on a laptop gated a candidate from a CI runner
    # with no caveat - the class of not-a-measurement UX-78's refusal
    # grammar exists for, never firing.
    baseline_host = (getattr(baseline_result, 'run_instance', None) or {}).get('host_manifest')
    candidate_host = (getattr(candidate_result, 'run_instance', None) or {}).get('host_manifest')
    host_comparison = hostinfo.classify(baseline_host, candidate_host)
    host_warning = hostinfo.describe(host_comparison, baseline_host, candidate_host)
    if host_comparison['status'] == 'different':
        # UX-186 item 2: capped below "high". Two machines' durations are
        # not one measurement, whatever each run's own analysis thought
        # of its own coverage.
        low_confidence = True
        low_reasons.append('cross_host')
    if host_warning:
        # Deliberately *not* in `mismatches`: that list refuses the whole
        # comparison before it is printed, and a cross-host pair is worth
        # looking at - it just is not worth *gating* on. So the caveat
        # renders with the numbers, and the refusal lives on the
        # `--fail-on-*` gates, where `--allow-cross-host` opts a uniform
        # CI farm back in once, deliberately.
        comparability_warning = f"{comparability_warning}; {host_warning}" if comparability_warning else host_warning

    # UX-898/UX-903: and whether the two runs are even the same build.
    # The machine above is half a comparison class; the declared type
    # and variant are the other half. Unlike the host, this is declared
    # rather than collected, so its absence is the norm rather than an
    # old capture - `absent` therefore says nothing at all, and only a
    # one-sided declaration earns the caveat.
    baseline_class = (getattr(baseline_result, 'run_instance', None) or {}).get('build_class')
    candidate_class = (getattr(candidate_result, 'run_instance', None) or {}).get('build_class')
    build_class_comparison = buildclass.classify(baseline_class, candidate_class)
    class_warning = buildclass.describe(build_class_comparison, baseline_class, candidate_class)
    if build_class_comparison['status'] == 'different':
        # Same cap and the same reason as the cross-host case: a
        # sanitizer build against a release one is not one measurement,
        # whatever each run's own analysis thought of its coverage.
        low_confidence = True
        low_reasons.append('build_class')
    if class_warning:
        # Beside the host caveat rather than in `mismatches`, for the
        # reason stated there: looking at a mixed pair is fine, gating
        # on it is not, and the refusal lives on the gate.
        comparability_warning = f"{comparability_warning}; {class_warning}" if comparability_warning else class_warning

    # UX-250: and whether one tool measured both. The refusal is on
    # *contract movement*, never on the version number - two runs from
    # 0.1.0 and 0.9.0 still compare when every contract a comparison
    # reads is unchanged, and two runs one patch apart refuse when one
    # is not. Refusing on the version would fire on every upgrade,
    # including the twenty-eight rounds that moved no contract at all,
    # and a refusal that fires constantly gets switched off.
    baseline_producer = getattr(baseline_result, 'run_instance', None) or {}
    candidate_producer = getattr(candidate_result, 'run_instance', None) or {}
    contract_movement = producer.comparison_movement(baseline_producer, candidate_producer)
    if contract_movement:
        # In `mismatches`, unlike the host caveat above: a cross-host
        # pair is still worth *looking* at, but two runs whose shared
        # definitions changed underneath them are two different
        # measurements wearing one set of field names.
        mismatches.append(
            {
                'check': 'producer_contracts',
                'message': (
                    "the two runs were measured against different "
                    "published contracts ("
                    + ", ".join(contract_movement)
                    + "), so their numbers do not mean the same thing"
                ),
            }
        )
    producer_note = producer.comparison_note(baseline_producer, candidate_producer)
    if producer_note and not contract_movement:
        # A caveat, not a refusal. Every artifact written before
        # `UX-249` is unstamped, and refusing those would make the
        # stamp's arrival delete the history it was built to protect.
        comparability_warning = f"{comparability_warning}; {producer_note}" if comparability_warning else producer_note

    # UX-54: a run whose build failed is not a candidate for a
    # scheduling verdict at all.
    failed_runs = [
        name
        for name, res in (("baseline", baseline_result), ("candidate", candidate_result))
        if any(v.get('type') == 'build_failed' for v in (res.violations or []))
    ]
    # UX-156: the same fact, with enough detail for the verdict to name
    # what failed. `failed_runs` alone can only say "candidate", and a
    # user returning to a scrolled terminal after three hours needs the
    # element.
    failed_run_details = [
        _build_failure_detail(name, res)
        for name, res in (("baseline", baseline_result), ("candidate", candidate_result))
        if name in failed_runs
    ]

    baseline_total = baseline_metrics['total_duration_us']
    candidate_total = candidate_metrics['total_duration_us']

    before, after = _element_durations(baseline_result), _element_durations(candidate_result)
    aside = _reused.set_aside(baseline_result, candidate_result, before, after)
    touched = set(aside) | set(_reused.skipped(baseline_result, candidate_result, before, after, 1))
    untimed = _reused.untimed(baseline_result, candidate_result, before, after) | touched
    common = _common_rows(baseline_result, candidate_result, baseline_elements, candidate_elements, untimed)
    shift_discount = _shift.decide(
        discount_shift,
        common,
        hosts_differ=host_comparison['status'] == 'different',
        settings=settings,
        k=DEFAULT_BAND_K,
    )
    shift_discount = _shift.on_the_wall(shift_discount, common, _wall_of(baseline_result, candidate_result))
    ratio = shift_discount['ratio']
    saved = _reused.skipped(baseline_result, candidate_result, before, after, ratio or 1)
    reused = _reused.block(aside, saved, before, after)
    skipped_for_reuse, sources = 0, list(baseline_band_sources or [])
    if reused and reused['baseline_saved_us'] and sources:
        # Its runs are on the measured baseline's scale, not on that of a baseline that built them.
        baseline_band, skipped_for_reuse, sources = None, len(sources), []
        baseline_band_shortfall = {'supplied': 0, 'required': MIN_BASELINE_RUNS}
    unread = _reused.UNREAD_LOGS if _reused.logs_unread(baseline_result, candidate_result) else None
    if unread:
        low_confidence = True
        low_reasons.append('reused_logs')

    if failed_run_details:
        # UX-156: before the duration arithmetic, not after it. Round 16
        # reproduced `Verdict: IMPROVED (-65.6%)` on a build where one
        # element failed to compile and four never ran - of course it
        # was faster. The deltas are still rendered below for a reader
        # who wants the partial numbers; what must refuse is the
        # verdict, because that is the line a user reads.
        verdict = f"not comparable ({_describe_build_failures(failed_run_details)})"
        verdict_kind = "not_comparable"
    elif unread:
        verdict, verdict_kind = f"not comparable ({unread})", "not_comparable"
    elif not baseline_total or baseline_total <= 0 or candidate_total is None:
        verdict = "not comparable (baseline has no measurable duration)"
        verdict_kind = "not_comparable"
    else:
        if baseline_band is not None:
            baseline_band = widen_band(baseline_band, baseline_total)
        work = _reused.without(before, touched), _reused.without(after, touched)
        verdict_kind, read = _judged(
            _reused.ends(reused, baseline_total, candidate_total), work, shift_discount, baseline_band
        )
        if reused:
            reused = _reused.read(reused, read or (baseline_total, candidate_total))
        verdict = VERDICT_SENTENCES[verdict_kind]

    attribution_deltas = _attribution_deltas(
        baseline_result.attribution or {},
        candidate_result.attribution or {},
        baseline_total or 0,
        candidate_total or 0,
    )
    # UX-221: computed after the run verdict, because a row inside the
    # run's own noise inherits it rather than being coloured as a
    # regression on its own.
    not_both = _not_both(before, after, aside, element_diff)
    element_deltas = _element_deltas(baseline_result, candidate_result, verdict_kind, not_both, untimed)

    return ComparisonResult(
        candidate_diagnosis=_candidate_diagnosis(candidate_result),
        baseline_run_id=baseline_result.run_id,
        candidate_run_id=candidate_result.run_id,
        host_comparison=host_comparison,
        build_class_comparison=build_class_comparison,
        baseline_run_instance=getattr(baseline_result, 'run_instance', None) or {},
        candidate_run_instance=getattr(candidate_result, 'run_instance', None) or {},
        baseline_metrics=baseline_metrics,
        candidate_metrics=candidate_metrics,
        deltas=deltas,
        baseline_confidence=baseline_confidence,
        candidate_confidence=candidate_confidence,
        attribution_deltas=attribution_deltas,
        verdict=verdict,
        verdict_kind=verdict_kind,
        low_confidence=low_confidence,
        low_confidence_reasons=low_reasons,
        comparability_warning=comparability_warning,
        mismatches=mismatches,
        failed_runs=failed_runs,
        failed_run_details=failed_run_details,
        baseline_band=baseline_band,
        baseline_band_shortfall=baseline_band_shortfall,
        baseline_band_sources=sources,
        baseline_band_skipped_for_reuse=skipped_for_reuse,
        element_diff=element_diff,
        element_deltas=element_deltas,
        shift_discount=shift_discount,
        reused=reused,
        reused_alone=_reused.alone(baseline_result, candidate_result, before, after, not_both),
        nothing_rekeyed=_nothing_rekeyed(baseline_elements, candidate_elements),
        edge_diff=_edge_diff(baseline_dependencies, candidate_dependencies),
        edge_diff_unread=(
            [
                name
                for name, deps in (('baseline', baseline_dependencies), ('candidate', candidate_dependencies))
                if not deps
            ]
            if (baseline_dependencies is not None or candidate_dependencies is not None)
            else []
        ),
        marginal_efficiency=marginal_efficiency,
        cache_churn=cache_churn,
    )


def _band_source(run_dir: Path) -> dict:
    """One band member, as a reviewer would name it.

    `UX-899`: the snapshot directory (which is the capture's stamp) and
    the run id it recorded. Read from the same small file `_band_sample`
    reads, and never the trace.
    """
    path = Path(run_dir)
    # A store run lives at `<stamp>/run`, and the stamp is what a user
    # types and reads; a run directory named anything else is its own
    # name.
    label = path.parent.name if path.name == "run" else path.name
    source = {"run": label or path.name, "manifest_hash": None}
    for name in ("run-context.json", "run_context.json"):
        context_path = path / name
        if not context_path.exists():
            continue
        try:
            context = json.loads(context_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            break
        source["manifest_hash"] = (context.get("run_identity") or {}).get("manifest_hash")
        break
    return source


def _band_sample(run_dir: Path, analyzer_kwargs: dict):
    """One baseline run's `(run_mode, duration_us, what it records of stored output)`, as cheaply as it
    can be had.

    `UX-296`. The band needs those two numbers and nothing else, and a
    captured run carries both in `run-context.json`, which is one small
    file: `run_mode` is what `confidence.run_mode` is derived from
    (`validation/invariants.py`), and the wall span is what the
    analysis reports as `total_duration_us` - measured equal to the
    microsecond on both committed fixtures (46,133,000 and 16,000).
    Loading the run's graph and trace to reach them was the read that
    made a page load O(store), and on a capture whose trace is
    gigabytes it is the read that never returns.

    **The fallback is not optional.** Where a run records no wall
    clock - a synthetic fixture, or a log the reconstruction could not
    bound - `total_duration_us` is the *task horizon*, computed from
    the trace, and there is no cheap way to it. Such a run is analysed
    the old way rather than contributed to the band as `None`, which
    would have made a band over any such sample a `TypeError`.
    """
    from .ingest.loader import load_run_context

    path = Path(run_dir) / 'run-context.json'
    if not path.exists():
        path = Path(run_dir) / 'run_context.json'
    try:
        context = load_run_context(path)
    except (OSError, ValueError):
        context = None
    if context is not None and context.wall_clock_us is not None:
        return (
            context.run_mode,
            context.wall_clock_us,
            _reused.recorded(context),
        )

    analyzer = BuildEfficiencyAnalyzer(**analyzer_kwargs)
    analyzer.load(run_dir)
    result = analyzer.analyze()
    return (result.confidence or {}).get('run_mode'), result.total_duration_us, result.run_instance or {}


def _side_argv(run_dir: Path, plane2: Optional[str], capacity, verbose) -> list[str]:
    """The `bga analyze` one side is analyzed as - the analysis a
    snapshot publishes, so the two fingerprints can agree."""
    argv = ['analyze', str(run_dir)]
    if capacity is not None:
        argv += ['--capacity', str(capacity)]
    # UX-1073: each side with its own Plane 2 report, as `bga analyze`
    # attaches it - passed, or else the sibling `bga analyze` finds.
    if plane2:
        argv += ['--plane2', str(plane2)]
    if verbose:
        argv.append('--verbose')
    return argv


def _published(run_dir: Path) -> Optional[dict]:
    """The `analyze.json` published beside `run_dir`, or None."""
    from .run_store import ANALYSIS_NAME

    path = Path(run_dir).absolute().parent / ANALYSIS_NAME
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return document if isinstance(document, dict) else None


def _from_document(document: dict):
    """The fields `_compare_results` reads, off a published analysis."""
    from types import SimpleNamespace

    signals = dict(document.get('elements') or {})
    if 'critical_path_detail' in document:
        signals['critical_path_detail'] = document['critical_path_detail']
    return SimpleNamespace(
        run_id=document.get('run_id'),
        total_duration_us=document.get('total_duration_us'),
        floors=document.get('floors'),
        confidence=document.get('confidence'),
        attribution=document.get('attribution'),
        violations=document.get('violations'),
        run_instance=document.get('run_instance'),
        signals=signals,
        published_document=document,
    )


def _loaded(run_dir: Path) -> BuildEfficiencyAnalyzer:
    """A run whose analysis was read, not re-run: load and normalize only."""
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(Path(run_dir))
    analyzer.normalize()
    return analyzer


def _attach_tasks(result, analyzer) -> None:
    """What `compare` reads of the tasks: the elements built, and the schedule as recorded."""
    tasks = getattr(analyzer, 'normalized_tasks', None)
    vars(result)['built_elements'] = built_elements(tasks)
    vars(result)['analyzer'] = analyzer
    vars(result)['recorded'] = (tasks, compute_default_capacities(analyzer.run_context)) if tasks else None


def _analyze_side(
    run_dir: Path, plane2: Optional[str], reanalyse: bool, capacity=None, verbose=False
) -> tuple[Any, list, Any]:
    """`(result, elements, dependencies)` for one side of a comparison:
    the published analysis when its fingerprint is this one's, else a
    fresh `cli.analyzed` (UX-1073)."""
    from . import fingerprint
    from .cli import analyzed_with_analyzer, create_parser
    from .ingest.loader import load_graph

    args = create_parser().parse_args(_side_argv(run_dir, plane2, capacity, verbose))
    if not reanalyse:
        document = _published(run_dir)
        wanted = fingerprint.of(args) if document is not None else None
        if document is not None and wanted is not None and document.get(fingerprint.KEY) == wanted:
            graph = load_graph(Path(run_dir) / 'graph.json')
            published = _from_document(document)
            _attach_tasks(published, _loaded(run_dir))
            return published, graph.elements, graph.dependencies
    analyzer, result = analyzed_with_analyzer(args)
    _attach_tasks(result, analyzer)
    graph = analyzer.graph
    if graph is None:
        raise ValueError(f"{run_dir}: the analysis loaded no graph")
    return result, graph.elements, graph.dependencies


def _side_findings(result) -> Optional[list]:
    """One side's published findings, or None when they cannot be had."""
    from .findings import compute_findings

    document = getattr(result, 'published_document', None)
    try:
        found = document.get('findings') if document is not None else compute_findings(result)
    except Exception:  # pragma: no cover - an enrichment never costs the comparison
        return None
    return [f for f in found or [] if isinstance(f, dict) and f.get('id')]


def _planes(result=None, document: Optional[dict] = None) -> tuple:
    """The planes one side recorded: Plane 2 where its analysis attached coverage."""
    document = document if document is not None else getattr(result, 'published_document', None)
    coverage = document.get('plane2_coverage') if document is not None else getattr(result, 'plane2_coverage', None)
    return (1, 2) if plane2_measured(coverage) else (1,)


def _earlier_ids(baseline_dir: Path, baseline_runs: list, planes: tuple) -> Iterator[Optional[set]]:
    """Finding ids of each run older than the baseline, newest first; None where
    the run has no published analysis this bga wrote, or other planes."""
    from . import producer

    label = _band_source(baseline_dir)['run']
    older = sorted(
        (run for run in baseline_runs if _band_source(run)['run'] < label),
        key=lambda run: _band_source(run)['run'],
        reverse=True,
    )
    stamp = producer.stamp()
    for run in older:
        document = _published(run)
        usable = (
            document is not None
            and (document.get('fingerprint') or {}).get('producer') == stamp
            and _planes(document=document) == planes
        )
        if document is None or not usable:
            yield None
            continue
        yield {f.get('id') for f in document.get('findings') or [] if isinstance(f, dict)}


def _more_before(candidate_dir: Path, baseline_dir: Path, given: list) -> bool:
    """`UX-4005`: whether the store of the `given` runs holds one before them, and before the baseline, that may count."""
    from . import run_store

    oldest = Path(min(given, key=lambda run: _band_source(run)['run'])).absolute()
    project = str(oldest.parents[3]) if len(oldest.parents) > 3 else ""  # a tree of bundles has no project.conf
    if os.path.abspath(run_store.runs_dir(project)) != str(oldest.parents[1]):
        return False
    first = min(oldest.parent.name, _band_source(baseline_dir)['run'])
    like = counted.Like.of(str(candidate_dir))
    before = (
        os.path.join(run, run_store.RUN_SUBDIR)
        for run in reversed(run_store.list_runs(project))
        if os.path.basename(run) < first
    )
    return any(like.why_not(run) is None or counted.why_not(run) == counted.UNREADABLE for run in before)


#: `UX-1277`: why a finding on one side only is not called new or resolved.
NOT_COMPARED_PLANES = 'Plane 2 recorded on one side only'


def findings_diff(
    baseline_result, candidate_result, baseline_dir: Path, baseline_runs=None, candidate_dir=None
) -> Optional[dict]:
    """`UX-1277`: new, persisting (with its age in consecutive snapshots) and resolved, by finding id.

    A finding on one side only is `not_compared` when the sides recorded different
    planes; `age_exact` is false when the walk stopped on a run it could not read, or ran out of `baseline_runs`
    where the store holds an older one that `candidate_dir`, or the baseline without it, may be judged by.
    """
    before, after = _side_findings(baseline_result), _side_findings(candidate_result)
    if before is None or after is None:
        return None
    planes = _planes(candidate_result)
    same_planes = _planes(baseline_result) == planes
    held = {f['id'] for f in before}
    now = {f['id'] for f in after}
    age = dict.fromkeys(now & held, 2)
    exact: dict = {}
    alive = set(age)
    for ids in _earlier_ids(Path(baseline_dir), list(baseline_runs or []), planes):
        if ids is None:
            break
        exact.update(dict.fromkeys(alive - ids, True))
        alive &= ids
        for fid in alive:
            age[fid] += 1
        if not alive:
            break
    else:
        # The walk reached the store's start - known only when a history was supplied.
        known = bool(baseline_runs) and not (
            alive and _more_before(Path(candidate_dir or baseline_dir), Path(baseline_dir), baseline_runs)
        )
        exact.update(dict.fromkeys(alive, known))

    def row(finding: dict) -> dict:
        return {'id': finding['id'], 'title': finding.get('title')}

    new = [row(f) for f in after if f['id'] not in held]
    resolved = [row(f) for f in before if f['id'] not in now]
    return {
        'new': new if same_planes else [],
        'persisting': [
            {**row(f), 'age': age[f['id']], 'age_exact': exact.get(f['id'], False)} for f in after if f['id'] in held
        ],
        'resolved': resolved if same_planes else [],
        'not_compared': [] if same_planes else new + resolved,
        'not_compared_reason': None if same_planes else NOT_COMPARED_PLANES,
    }


def compare_runs(
    baseline_dir: Path,
    candidate_dir: Path,
    baseline_runs: Optional[list[Path]] = None,
    band_k: float = DEFAULT_BAND_K,
    **options,
) -> ComparisonResult:
    """Load, analyze, and compare two run directories independently,
    each as `bga analyze` would with its own Plane 2 report
    (`baseline_plane2`/`candidate_plane2`), reading a side's published
    `analyze.json` instead when its fingerprint matches (`UX-1073`;
    `reanalyse=True` never reads it). `capacity` and `verbose` apply to
    both sides symmetrically.
    """
    unknown = set(options) - {
        'capacity',
        'verbose',
        'baseline_plane2',
        'candidate_plane2',
        'reanalyse',
        'discount_shift',
    }
    if unknown:
        raise TypeError(f"compare_runs: unsupported options {sorted(unknown)}")
    reanalyse = bool(options.get('reanalyse'))
    analyzer_kwargs = {key: options[key] for key in ('capacity', 'verbose') if key in options}
    baseline_result, baseline_elements, baseline_dependencies = _analyze_side(
        baseline_dir, options.get('baseline_plane2'), reanalyse, **analyzer_kwargs
    )
    candidate_result, candidate_elements, candidate_dependencies = _analyze_side(
        candidate_dir, options.get('candidate_plane2'), reanalyse, **analyzer_kwargs
    )

    # UX-59: a baseline is a *set* when one is supplied. Each run is
    # analyzed the same way the two principals are, and one that does not
    # share the candidate's run_mode is refused rather than averaged in -
    # UX-55 already established that a nightly and a pre-commit run are
    # not comparable, and a band mixing them is that mistake with extra
    # arithmetic.
    band = None
    band_shortfall = None
    band_sources: list = []
    left_out = 0
    if baseline_runs:
        candidate_mode = (candidate_result.confidence or {}).get('run_mode')
        durations, members = [], []
        for run_dir in baseline_runs:
            # UX-296: a band sample is a duration and the kind of run it
            # came from, and `run-context.json` carries both - the wall
            # clock the analysis reports as `total_duration_us`, and the
            # cached-element count `run_mode` is derived from. This ran
            # a **full analysis per sample** instead, which put N trace
            # parses in front of every `bga view` of a store; on the
            # field's 2 GB capture that is the page load that never
            # finishes. Measured equal on both committed fixtures: the
            # wall span is `total_duration_us` to the microsecond
            # (46,133,000 and 16,000).
            #
            # A run whose context cannot be read is refused rather than
            # skipped, because a band that silently dropped a sample
            # would narrow itself and report a tighter noise floor than
            # the store supports.
            mode, duration, reused = _band_sample(run_dir, analyzer_kwargs)
            if candidate_mode not in (None, 'unknown') and mode not in (None, 'unknown') and mode != candidate_mode:
                raise RunsNotComparableError(
                    f"baseline run {run_dir} is {'an' if mode == 'incremental' else 'a'} {mode} run but the candidate is "
                    f"{candidate_mode} - a noise band may only be built from runs of "
                    "the same kind"
                )
            if not _reused.alike(reused, baseline_result.run_instance or {}):
                left_out += 1
                continue
            durations.append(duration)
            members.append(str(run_dir))
            band_sources.append({**_band_source(run_dir), 'duration_us': duration})
        band = compute_band(durations, k=band_k)
        if band is None:
            # UX-81: name what is missing. The capture infrastructure
            # published one run at a time until this task, so "supply
            # three" was not something a user could act on; now it is,
            # and a silent fallback would hide the one step left.
            band_shortfall = {
                'supplied': len(durations),
                'required': MIN_BASELINE_RUNS,
            }

    comparison = _compare_results(
        baseline_result,
        candidate_result,
        baseline_elements,
        candidate_elements,
        baseline_band=band,
        baseline_band_shortfall=band_shortfall,
        baseline_band_sources=band_sources,
        candidate_dependencies=candidate_dependencies,
        baseline_dependencies=baseline_dependencies,
        discount_shift=options.get('discount_shift'),
        settings=_settings_withhold(baseline_dir, candidate_dir),
    )
    comparison.baseline_band_skipped_for_reuse += left_out
    drawn = comparison.baseline_band
    if drawn and (drawn.get('edges_outside_band') or comparison.verdict_kind == 'within_observed_range'):
        in_band = [run for run, took in zip(members, durations) if not above_band(took, drawn)]
        comparison.band_did_this_work = counted.did_the_work_of(str(candidate_dir), in_band)
    comparison.sides = (baseline_result.analyzer, candidate_result.analyzer)
    if comparison.verdict_kind != 'not_comparable':
        comparison.findings_diff = findings_diff(
            baseline_result, candidate_result, baseline_dir, baseline_runs, candidate_dir
        )
    return comparison


def _gate_shift(comparison) -> Optional[tuple[float, float]]:
    """`(ratio, high end of its range)` that a gate takes out of the total, `None` where it reads the total alone.

    Unasked only where same-key elements measured the machine (`UX-3424`); any other shift where the switch was passed."""
    shift = getattr(comparison, 'shift_discount', None) or {}
    if not (shift.get('judges_gate') and shift.get('ratio')):
        return None
    return shift['ratio'], shift.get('ratio_high') or shift['ratio']


def _hosts_differ(comparison) -> bool:
    return (getattr(comparison, 'host_comparison', None) or {}).get('status') == 'different'


def _same_key_judged(shift: dict) -> bool:
    return shift.get('basis') == 'same-key' or shift.get('withheld') == 'machine-still'


def gate_stop(comparison, allow_cross_host: bool = False, blend: bool = False) -> Optional[str]:
    """Why no gate reads this pair, `None` where they all do; the exit code and the CI comment both ask it.
    `baseline-confidence`: only the gate of `--elements-from-class` does.

    `UX-3560`: a flag that accepts two hosts, or two build classes, accepts the low confidence that follows from them."""
    if comparison.failed_runs:
        return 'failed-build'
    # `UX-4143`: an element's own times count on any machine; `total_withheld` holds back what the total says.
    allow_cross_host = allow_cross_host or getattr(comparison, 'element_history', None) is not None
    if _hosts_differ(comparison) and not allow_cross_host:
        return 'cross-host'
    if (getattr(comparison, 'build_class_comparison', None) or {}).get('status') == 'different' and not blend:
        return 'build-class'
    accepted = {name for name, on in (('cross_host', allow_cross_host), ('build_class', blend)) if on}
    reasons = set(getattr(comparison, 'low_confidence_reasons', None) or [])
    if not comparison.low_confidence or (reasons and reasons <= accepted):
        return None
    # `UX-4341`: the elements are judged by the class's builds, so a coarse baseline stops the other gates alone.
    judged = (getattr(comparison, 'element_history', None) or {'withheld': True})['withheld'] is None
    return 'baseline-confidence' if judged and reasons - accepted == {'baseline_confidence'} else 'low-confidence'


def _project_unchanged(comparison) -> bool:
    """`UX-3424`: every element has one known key in both runs, five or more were timed, and the candidate built no more.

    On two hosts the same elements measure the machine, so `withheld` is not `nothing-rekeyed` there."""
    shift = getattr(comparison, 'shift_discount', None) or {}
    deltas = getattr(comparison, 'element_deltas', None) or {}
    return (
        (shift.get('withheld') == 'nothing-rekeyed' or (_hosts_differ(comparison) and _same_key_judged(shift)))
        and shift['same_key_n'] >= _shift.MIN_N
        and bool(getattr(comparison, 'nothing_rekeyed', False))
        and not any((deltas.get('counts') or {}).get(name) for name in CANDIDATE_ONLY)
    )


def regression_exceeds_threshold(
    comparison: ComparisonResult, threshold_pct: Optional[float] = None, totals: Optional[tuple] = None
) -> bool:
    """UX-03: the single, primary CI-gating question `bga compare
    --fail-on-regression` exists to answer - "did the candidate run's
    real total_duration_us (Part 4.3, UX-10) regress beyond
    threshold_pct% of the baseline's". Kept here (not cli.py) since it's
    comparison semantics, not command-line wiring - the CLI is only
    responsible for deciding what to *do* with the answer (exit code,
    the low-confidence fail-open rule).

    total_duration_us is chosen as the one primary metric (rather than
    an ambiguous multi-metric AND/OR) because it's the same real
    wall-clock number `compare_runs`'s own `verdict` field already
    gates on - "did the build get slower" is the natural top-level
    question a CI regression gate exists to answer.

    **Where the gate and the verdict now diverge** (`UX-180`, correcting
    this docstring's own former claim that they never could). Two later
    features gave the report information this predicate does not read:

    - `UX-59`'s noise band. With `--baseline-run`s supplied, the verdict
      is judged against the band those runs define; this stays on
      `threshold_pct`. A delta inside a wide band reads as no
      significant change in the report and can still trip the gate.
    - `UX-170`'s disputed region. A delta outside the band but inside
      the range the baseline runs themselves reached is withheld as
      `within the baseline set's own observed range` - not a verdict
      about the build - while this predicate, seeing only the
      percentage, would still call a regression there.

    Both divergences are deliberate and neither is silent: the report
    prints which rule it applied, and a pipeline that wants the band's
    judgement should read `verdict` rather than only the exit code.
    Left as-is because changing the gate changes behaviour for every
    existing pipeline; `UX-170`'s own log names it as the open seam.

    **Beyond the machine** (`UX-3424`): where `_gate_shift` gives a range,
    the total has to be over the threshold with the ratio taken out, and
    still over 1%, or a smaller threshold, with the high end taken out -
    or the re-keyed elements by themselves ran slower (`UX-3425`).

    threshold_pct defaults to the same _SIGNIFICANCE_PCT `verdict`
    itself uses in the *no-band* case - an explicit override lets a CI
    pipeline set its own, stricter or looser, bar.
    """
    baseline_total, candidate_total = totals or _gate_ends(comparison)[0]
    if baseline_total is None or baseline_total <= 0 or candidate_total is None:
        return False
    delta_total = candidate_total - baseline_total
    pct = _SIGNIFICANCE_PCT if threshold_pct is None else threshold_pct
    ratio, high = _gate_shift(comparison) or (1, 1)

    def over(taken_out: float, bar: float) -> bool:
        delta = (baseline_total + delta_total) / taken_out - baseline_total
        return delta > 0 and delta * 100 >= baseline_total * bar

    shift = getattr(comparison, 'shift_discount', None) or {}
    slower = _rekeyed_settle('regressed', shift, baseline_total, baseline_total + delta_total)
    return over(ratio, pct) and (slower or over(high, min(pct, _SIGNIFICANCE_PCT)))


def regression_gate_failed(
    comparison: ComparisonResult,
    threshold_pct: Optional[float] = None,
    against_band: bool = False,
    totals: Optional[tuple] = None,
) -> bool:
    """The one predicate the exit code and the CI comment both read.

    `UX-899`: `--band-from-class` is the gate mode that closes the seam
    `UX-180`'s docstring above names and leaves open - the verdict
    judged against the band while the gate judged a percentage, so a
    delta inside a measured band could still fail a pipeline. Closing it
    for every caller would change behaviour under every existing
    `--baseline-run` pipeline, so it is closed for the new flag only:
    ask for the band and the gate is the band, including `UX-170`'s
    disputed region, which is a withheld verdict and therefore not a
    regression - but where a build in the band did the same work
    (`UX-4160`): one as slow before it has then the same reason.

    Without the flag this is `regression_exceeds_threshold`. A project that did not change passes either (`UX-3424`).
    `totals` are the ones to judge: unasked, those where every saving of stored output counts against a slowdown (`UX-3621`).
    """
    if _project_unchanged(comparison):
        return False
    totals = totals or _gate_ends(comparison)[0]
    if against_band and comparison.baseline_band:
        baseline_total, candidate_total = totals
        if comparison.verdict_kind == "not_comparable" or not baseline_total or candidate_total is None:
            return False
        # Not the shown verdict (UX-1323, UX-1579). What regressed at the range's high end did at the ratio too.
        ratio, high = _gate_shift(comparison) or (None, None)
        shift = getattr(comparison, 'shift_discount', None) or {}
        read_at = ratio if _rekeyed_settle('regressed', shift, baseline_total, candidate_total) else high
        if getattr(comparison, 'band_did_this_work', False):
            return above_band(candidate_total / (read_at or 1), comparison.baseline_band)
        return _total_kind(baseline_total, candidate_total, read_at, comparison.baseline_band) == "regressed"
    return regression_exceeds_threshold(comparison, threshold_pct, totals)


#: `UX-4143`: why `--elements-from-class` leaves the total unjudged.
FEW_ALIKE, OTHER_HOST = 'few-alike', 'other-host'


def total_withheld(comparison, allow_cross_host: bool = False) -> Optional[str]:
    """`UX-4143`: why the total is not judged beside the elements, `None` where earlier builds that did the same work drew a band."""
    if _hosts_differ(comparison) and not allow_cross_host:
        return OTHER_HOST
    return None if comparison.baseline_band else FEW_ALIKE


def total_unjudged_line(comparison) -> str:
    """Why the total is not judged, where `--elements-from-class` was passed; empty where it is judged."""
    history = getattr(comparison, 'element_history', None) or {}
    if history.get('total_withheld') == OTHER_HOST:
        return "the baseline was built on another machine"
    if history.get('total_withheld') == FEW_ALIKE:
        return _few_alike_line(history.get('total_alike_n'))
    return ""


def _few_alike_line(found: Optional[int]) -> str:
    """`UX-4222`: how many builds of the same elements there are and how many it takes, the baseline counted in both."""
    needed = MIN_BASELINE_RUNS + 1
    if found is None:
        return "`--band-from-class` was not passed, so no earlier builds of the same elements were looked for"
    said = f"{plural(found, 'earlier build')} on this kind of machine built the same elements"
    if found >= needed:
        return f"{said}, and too few of them took the stored output that the baseline took"
    return f"{said}, {needed} are needed"


def total_place(comparison: ComparisonResult, against_band: bool) -> str:
    """`UX-4144`: where a total that passed its gate lies, and which earlier build excuses one over the band."""
    band = comparison.baseline_band
    baseline_total, candidate_total = _gate_ends(comparison)[0]
    if band is None or not baseline_total or candidate_total is None:
        return "within"
    ratio = (_gate_shift(comparison) or (None,))[0] or 1
    if candidate_total / ratio < band['low_us']:
        return "under"
    if not above_band(candidate_total / ratio, band):
        return "within"
    timed = [source for source in comparison.baseline_band_sources or [] if source.get('duration_us') is not None]
    longest = max(timed, key=lambda source: source['duration_us'], default=None)
    if against_band and longest and longest['duration_us'] >= candidate_total / ratio:
        return f"passes because the earlier build `{longest['run']}` took {longest['duration_us'] / US_PER_S:.1f}s; it is over"
    return "passes, though it is over"


def as_slow_before_line(comparison: ComparisonResult, against_band: bool) -> str:
    """`UX-4160`: why a class's gate fails where the verdict is withheld."""
    if not against_band or comparison.verdict_kind != "within_observed_range" or not comparison.band_did_this_work:
        return ""
    return "an earlier build of its class took as long, which does not excuse this one: a faster one built the same"


def gate_passed_by_shift(
    comparison: ComparisonResult, threshold_pct: Optional[float] = None, against_band: bool = False
) -> bool:
    """`UX-3424`: the total alone fails the gate, and what the machine did takes it out of reach."""
    alone = replace(comparison, shift_discount=None)
    return regression_gate_failed(alone, threshold_pct, against_band) and not regression_gate_failed(
        comparison, threshold_pct, against_band
    )


# UX-39: how far `occupancy_share` (UX-27) may fall, in percentage
# points, before `--fail-on-efficiency-regression` fails a pipeline.
#
# Derived, not guessed. Three repeat captures of an *unchanged* project
# on one real runner (examples/06-macro-micro-optimization/optimized,
# `bst --builders 4 --max-jobs 4`, cache cleared between each):
#
#   run 1: wall 25.98s   occupancy 60.0%
#   run 2: wall 25.94s   occupancy 59.9%
#   run 3: wall 24.07s   occupancy 59.0%
#
# Occupancy spread across three identical builds: 1.0 percentage point.
# Wall-clock spread over the same three: 7.4% - i.e. more than seven
# times `_SIGNIFICANCE_PCT`, which is direct evidence that the existing
# duration gate's own default sits below this runner's noise floor.
#
# 5pp gives roughly 5x headroom over the measured noise while staying
# far below both real signals available: the macro+micro optimization
# moved occupancy 27.8% -> 63.0% (35.2pp), and running the same project
# oversubscribed at 8x8 on 4 cores moved it 63.0% -> 48.6% (14.4pp).
#
# This is one project on one runner and is documented as a starting
# point, not a universal constant - a CI owner should re-derive it the
# same way on their own runner, which is why `--max-efficiency-drop`
# exists.
_EFFICIENCY_DROP_PP = 5.0


def efficiency_signal_status(
    comparison: "ComparisonResult",
    drop_gate_on: bool,
    floor_gate_on: bool,
) -> dict:
    """UX-87: whether the requested efficiency gate(s) could actually be
    evaluated, and which run withheld the signal if not.

    Both gates read `occupancy_share`, and both return False - pass -
    when it is absent. That is a legitimate fail-open policy; a *silent*
    one is not, and this is the identical failure mode `UX-40` was filed
    to eliminate for the confidence interaction, one field over. A
    pipeline that believes it is gating on efficiency and is not should
    be able to see that from stderr and from the JSON.

    The two gates need different things and are reported separately:
    `--min-efficiency` is a statement about the candidate run alone, so a
    baseline with no occupancy does not stop it; only
    `--fail-on-efficiency-regression` needs both.

    Returns `evaluated: None` when neither gate was requested - "not
    asked for" and "asked for and could not run" are different, and only
    the second is a problem.
    """
    baseline = comparison.baseline_metrics.get('occupancy_share')
    candidate = comparison.candidate_metrics.get('occupancy_share')
    missing = [label for label, value in (('baseline', baseline), ('candidate', candidate)) if value is None]
    not_applied = []
    if floor_gate_on and candidate is None:
        not_applied.append('--min-efficiency')
    # `UX-3621`: an element answered from a cache keeps no builder busy, so the drop is not the build's.
    reused = drop_gate_on and bool(getattr(comparison, 'reused', None))
    apart = drop_gate_on and not reused and _occupancy_apart(comparison)
    if reused or apart or (drop_gate_on and (baseline is None or candidate is None)):
        not_applied.append('--fail-on-efficiency-regression')

    evaluated = None if not (drop_gate_on or floor_gate_on) else not not_applied
    return {
        'evaluated': evaluated,
        'missing_occupancy_in': missing,
        'gates_not_applied': not_applied,
        **({'reused': True} if reused else {}),
        **({'apart': apart} if apart else {}),
    }


def _occupancy_apart(comparison) -> Optional[str]:
    """`UX-4142`: why two occupancies are not of one work: one run did not build what the other did and its own graph still holds.

    An element that joined or left the project is the change itself, so it counts against the build as before."""
    if (getattr(comparison, 'element_history', None) or {}).get('total_withheld') == OTHER_HOST:
        return OTHER_HOST
    return 'other-work' if built_apart(comparison) else None


def built_apart(comparison) -> bool:
    """One run built what the other did not, though its own graph still holds it, by over `SAME_WORK_PCT` of its time."""
    rows = (getattr(comparison, 'element_deltas', None) or {}).get('rows') or []
    for side, presence in (('baseline_us', BASELINE_ONLY[1]), ('candidate_us', CANDIDATE_ONLY[1])):
        alone = sum(row[side] or 0 for row in rows if row['presence'] == presence)
        if alone * 100 > sum(row[side] or 0 for row in rows) * by_element.SAME_WORK_PCT:
            return True
    return False


def efficiency_unread(signal: dict) -> str:
    """Why an efficiency gate had nothing to judge, for stderr and the comment."""
    if runs := ' and '.join(signal.get('missing_occupancy_in') or []):
        return f"the {runs} run has no `occupancy_share` signal"
    if signal.get('reused'):
        return (
            "one run took stored output for elements that the other built, so their occupancy is not of the same work"
        )
    if signal.get('apart') == OTHER_HOST:
        return "the baseline was built on another machine"
    return "the two runs built different elements, and occupancy follows which ones are built"


def efficiency_regression_exceeds_threshold(
    comparison: ComparisonResult,
    max_drop_pp: Optional[float] = None,
) -> bool:
    """UX-39: "did this change make the build *less efficient*", as
    distinct from "did it make the build slower".

    Gates on `occupancy_share` (UX-27): adding three well-parallelized
    elements barely moves it, adding three serialized ones moves it
    sharply. It is not invariant to how much is built: a build of four
    elements in a row keeps one builder busy, so a pair that built other
    parts of one project is not judged (`UX-4142`). Wall-clock cannot express that - it moves for
    both - which is why the existing `--fail-on-regression` cannot say
    "new work is fine, new inefficiency is not".

    Expressed in percentage points rather than as a relative percentage:
    a 5% relative drop means something very different at 60% occupancy
    than at 10%, and the measured noise floor this is calibrated against
    is itself an absolute spread.

    Returns False when either run lacks the metric - never fabricates a
    verdict from missing data.
    """
    baseline = comparison.baseline_metrics.get('occupancy_share')
    candidate = comparison.candidate_metrics.get('occupancy_share')
    if baseline is None or candidate is None:
        return False
    if getattr(comparison, 'reused', None) or _occupancy_apart(
        comparison
    ):  # not of the same work (`UX-3621`, `UX-4142`)
        return False
    drop_pp = (baseline - candidate) * 100
    threshold = _EFFICIENCY_DROP_PP if max_drop_pp is None else max_drop_pp
    return drop_pp >= threshold


def efficiency_below_floor(
    comparison: ComparisonResult,
    min_efficiency: Optional[float] = None,
) -> bool:
    """UX-39: an absolute floor on the candidate run's own
    `occupancy_share`, independent of any baseline.

    The delta gate alone ratchets - a slow drift of 2pp per change never
    trips it, and after twenty changes the build is unrecognisable. The
    floor is also what makes "we accept 55%, we do not accept 30%"
    expressible when there is no trustworthy baseline to compare against
    at all, which in CI is the normal case for a first run on a new
    branch.

    No default: a floor is a statement about what *this* project's owner
    considers acceptable, and there is no defensible universal value.
    """
    if min_efficiency is None:
        return False
    candidate = comparison.candidate_metrics.get('occupancy_share')
    if candidate is None:
        return False
    return candidate < min_efficiency
