"""Human-readable text/CSV report formatting (Part 37)."""

from typing import Optional

from .. import by_element, provenance, reused, schemas, sources
from .. import findings as findings_mod
from .. import shown as qty
from ..consistency import verdict_violations
from ..counted import passed_over
from ..findings import READERS, compute_findings, compute_headline, compute_next_steps, reader_index, render_findings
from ..floors.cpu import ASSUMPTIONS as cpu_floor_assumptions
from ..ingest.models import AnalysisResult
from ..plural import cut_clause, named_some, plural
from ..replayed_failure import replayed_failure_sentence
from ..units import GIB, US_PER_S
from . import rate
from ._shared import (
    EMPTY_POPULATION_SENTENCE,
    GRAPH_SIGNAL_KEYS,
    SWEEP_CAPACITY_MODEL_CAVEAT,
    low_confidence_sentence,
)
from .ready_work import ready_work_lever

# Confidence-band labels for the Key Findings headline (P4-02) - a
# presentation-only heuristic, not a spec-defined threshold (Part 33
# defines the confidence *computation*, not a label banding on top of
# it). Picked so a passing analysis with no gate failures (confidence
# 1.0) reads "high" and a genuinely degraded one reads "low" - not a
# claim of statistical significance.
# UX-75: these live in `bga/findings.py` now, with everything else that
# decides *what is worth saying*. Re-exported under their historic names
# because they are a stable surface for tests and callers, and because a
# rename would say something changed when nothing did.
_CONFIDENCE_HIGH = findings_mod._CONFIDENCE_HIGH
_CONFIDENCE_MEDIUM = findings_mod._CONFIDENCE_MEDIUM
_EFFICIENCY_HIGH = findings_mod._EFFICIENCY_HIGH
_EFFICIENCY_MEDIUM = findings_mod._EFFICIENCY_MEDIUM
_OPPORTUNITY_FLOOR_PCT = findings_mod.OPPORTUNITY_FLOOR_PCT
_CHAIN_BOUND_RATIO = findings_mod.CHAIN_BOUND_RATIO
_confidence_band = findings_mod.confidence_band
_efficiency_band = findings_mod.efficiency_band
_structural_kind_tag = findings_mod.structural_kind_tag
_heaviest_on_path = findings_mod.heaviest_on_path
_path_elements_by_duration = findings_mod.path_elements_by_duration

_CRITICAL_PATH_INLINE_MAX = 5

# UX-187: how much of a list-shaped section may scroll before the rest
# is folded behind a flag. Measured rather than guessed: on a 402-element
# chain the critical path rendered **405 of the report's 498 lines** -
# 81% of everything - and the four sections a reader actually acts on
# were below it. The numbers here are what a terminal shows without
# scrolling, split head and tail because a chain's two ends are the two
# places an optimizer starts.
#
# Nothing is truncated silently: every elision names its own count and
# the flag that undoes it (`UX-160`'s standing lesson - a reader cannot
# act on a number they do not know is missing).
_PATH_HEAD = 12
_PATH_TAIL = 8
_SHARED_SOURCE_ROWS = 10


def _elision(hidden: int, flag: str, what: str = "element") -> str:
    return f"    ... {plural(hidden, f'more {what}')} ({flag} to print all)"


def _head_and_tail(items, head: int, tail: int, full: bool = False):
    """`(items_to_render, index_the_elision_goes_before)`.

    A chain's two ends are where an optimizer starts - the root that
    everything waits on, and the last link before the build finishes -
    so the middle is what folds. Returns `(items, None)` unchanged when
    the list already fits or the caller asked for all of it, so the
    common case pays nothing.
    """
    if full or len(items) <= head + tail:
        return list(items), None
    return list(items[:head]) + list(items[-tail:]), head


# UX-92: an invalidation with twenty independent roots is a different
# problem from one with a single root, and the reader needs to see that
# it is - but not twenty lines of it.
_INVALIDATION_ROOTS_SHOWN = 3
_CHOKE_POINTS_SHOWN_MAX = 8


def _format_instance(instance: dict) -> str:
    """UX-95: one line naming a capture, from whichever facts it kept.

    Both halves are optional and the renderer says only what it has - a
    run directory with no wall clock genuinely has no capture time, and
    "unknown" beside a real path reads worse than the path alone.
    """
    return "  ".join(instance[key] for key in ('started_at', 'run_dir') if instance.get(key))


def _format_queue_wait(instance: dict) -> list[str]:
    """The wait before the build began, where the capture was told when it was asked for."""
    waited = instance.get('queue_wait_us')
    if waited is None:
        return []
    return [f"Queue Wait: {waited / 1e6:.1f}s from the request to the start, before the duration above"]


def _format_build_class(instance: dict) -> Optional[str]:
    """UX-898/UX-903: `Build class: review · sanitizer=address`, or None.

    `None` rather than "undeclared" when the capture declared nothing:
    that is every capture taken before the field existed, and a line
    saying so on all of them is noise on the one screen a reader reads.
    """
    from ..buildclass import label

    declared = label(instance.get('build_class'))
    return f"Build class: {declared}" if declared else None


def _format_jobserver_mode(instance: dict) -> str:
    """UX-851: `jobserver off` / `jobserver auto (ceiling 7)` / `jobserver
    n (ceiling 4)` - always renders, unlike `_format_instance` above,
    because a run that recorded nothing is exactly the `off` case
    `bga compare`'s header names (a snapshot older than this field reads
    the same as one that genuinely ran without a jobserver)."""
    job = instance.get('jobserver') or {}
    mode = job.get('mode') or 'off'
    if mode == 'off':
        return "jobserver off"
    ceiling = job.get('ceiling')
    return f"jobserver {mode}" + (f" (ceiling {ceiling})" if ceiling is not None else "")


def _format_violation_summary(violation: dict) -> str:
    """One-line, human-readable summary for a single violation dict -
    every `type` currently produced anywhere in bga/ (P4-02's own
    required "one-line-per-violation summary"). Falls back to a generic
    dump for an unrecognized future type rather than silently omitting
    it (this codebase's "no silent correction" philosophy)."""
    vtype = violation.get('type', 'unknown')
    if vtype == 'ordering_violation':
        return (
            f"ordering: {violation.get('predecessor')} finished after "
            f"{violation.get('successor')} started "
            f"(gap {violation.get('gap_us', 0) / 1e6:.3f}s)"
        )
    if vtype == 'attribution_reconciliation':
        return (
            f"attribution (I4) mismatch: residual "
            f"{violation.get('residual_us', 0) / 1e6:.3f}s "
            f"(sum {violation.get('attribution_sum_us', 0) / 1e6:.3f}s vs. "
            f"horizon {violation.get('horizon_us', 0) / 1e6:.3f}s)"
        )
    if vtype == 'hard_gate_failed':
        base = f"hard gate failed: {violation.get('gate')} = {violation.get('value')}"
        detail = violation.get('detail')
        if detail:
            # UX-25: name the specific missing element(s), and the real
            # reason where the existing structural-kind heuristic
            # already explains it (P4-12) - never just the bare ratio.
            parts = []
            for d in detail:
                if d.get('is_structural_kind'):
                    reason = f"kind: {d.get('element_kind')}, structural - may not have a real compute task"
                else:
                    reason = "no matching task found - genuine coverage gap, worth investigating"
                parts.append(f"{d.get('element_uid')} ({reason})")
            base += " - missing: " + "; ".join(parts)
        return base
    if vtype == 'resource_oversubscription':
        ratio = violation.get('demand_ratio')
        ratio_text = f" ({ratio:.1f}x the cores)" if ratio else ""
        return (
            f"oversubscription: builders={violation.get('builders')} x "
            f"native max-jobs={violation.get('native_max_jobs')}{_auto_note(violation)} = "
            f"{violation.get('actual_demand')} potential concurrent processes "
            f"vs {_ceiling_desc(violation)}{ratio_text} - past the ratio "
            f"measured as genuinely slower on a real host; real CPU contention "
            f"may be slowing individual tasks down (BuildStream's own "
            f"unconfigured default here would be {violation.get('default_demand')})"
        )
    if vtype == 'dispatch_oversubscription':
        # UX-28: distinct from the product check above, and sharper -
        # `builders` really are dispatched concurrently, whereas
        # `max-jobs` slots may never be claimed if an element has too
        # little parallel work to claim them.
        return (
            f"dispatch oversubscription: builders={violation.get('builders')} vs "
            f"{_ceiling_desc(violation)} - BuildStream dispatches that many "
            f"elements at once and each runs at least one process, so the host "
            f"is oversubscribed even at --max-jobs 1"
        )
    if vtype == 'resource_undersubscription':
        return (
            f"undersubscription: builders={violation.get('builders')} x "
            f"native max-jobs={violation.get('native_max_jobs')}{_auto_note(violation)} = "
            f"{violation.get('actual_demand')} potential concurrent processes "
            f"vs {_ceiling_desc(violation)} - fewer than one process per core, "
            f"may be leaving cores idle"
        )
    if vtype == 'cpu_budget_exceeds_host_capacity':
        return (
            f"declared cpu_budget={violation.get('cpu_budget')} exceeds this "
            f"environment's detected host_cpu_count={violation.get('host_cpu_count')} "
            f"- the declared budget itself may be unrealistic here"
        )
    if vtype == 'memory_oversubscription':
        return (
            f"estimated memory oversubscription: builders={violation.get('builders')} x "
            f"native max-jobs={violation.get('native_max_jobs')}{_auto_note(violation)} x "
            f"~{violation.get('estimated_job_memory_mb')}MB/job (config-driven estimate, "
            f"not a real measurement) = ~{violation.get('estimated_demand_mb')}MB vs a "
            f"declared memory budget of {violation.get('memory_budget_mb')}MB - risk of "
            f"swap, a qualitatively worse failure mode than CPU contention"
        )
    if vtype == 'verdict_disagreement':
        return f"verdicts disagree: {violation.get('detail')}"
    if vtype == 'floor_below_longest_task':
        return (
            f"I3 violated: T-infinity,observed "
            f"{violation.get('t_infinity_observed_us', 0) / 1e6:.3f}s is shorter "
            f"than the longest single observed task "
            f"({violation.get('longest_task_us', 0) / 1e6:.3f}s) - "
            f"{violation.get('detail')}"
        )
    return f"{vtype}: {violation}"


def _auto_note(violation: dict) -> str:
    """UX-16: a `resource_(over|under)subscription` violation's
    `native_max_jobs` field always holds the *resolved* value used in
    the demand math - when the operator actually declared BuildStream's
    own `--max-jobs 0` auto sentinel, say so, so the reader doesn't read
    "native max-jobs=4" as a literal `--max-jobs 4` the operator typed."""
    if violation.get('native_max_jobs_was_auto'):
        return " (resolved from --max-jobs=0's own auto sentinel)"
    return ""


def _ceiling_desc(violation: dict) -> str:
    """UX-15: the governing capacity ceiling a resource_(over|under)
    subscription violation was checked against - either the operator's
    declared cpu_budget or the environment's detected host_cpu_count,
    named accurately rather than always saying "host" (which would be
    wrong when a declared budget, not real hardware, is what governed
    the check)."""
    governing_cores = violation.get('governing_cores')
    if violation.get('capacity_source') == 'declared_cpu_budget':
        return f"a declared CPU budget of {governing_cores} cores"
    return f"a {governing_cores}-core host"


def _format_capacity_model_note(result: AnalysisResult) -> str:
    """UX-13: renders `AnalysisResult.floors['capacity_model_note']`
    (computed once in `BuildEfficiencyAnalyzer._build_capacity_model_note`
    - a single source of truth shared with `--format json`) as a report
    line. Always present - see that method's own docstring for why."""
    note = (result.floors or {}).get('capacity_model_note') or ""
    return f"  Note: {note}"


def _format_key_findings(result: AnalysisResult, explain: bool = False) -> list[str]:
    """Synthesized "what to look at first" summary (P4-02).

    `UX-75`: this used to *be* the synthesis - every conclusion the tool
    draws was computed here, rendered, and thrown away, so a machine
    consumer had to re-derive `_heaviest_on_path`'s structural exclusion
    and four thresholds from this file's source to reach what a human
    read for free. The synthesis moved to `bga/findings.py`, which both
    renderers consume; this decides only how to say it.

    A consequence worth stating: a finding `compute_findings` does not
    produce cannot appear in either format, and one it does produce
    appears in both. That is the property, not a side effect.
    """
    findings = compute_findings(result)
    # UX-207: the diagnosis leads, from the published `headline` field
    # rather than from a clause inside one finding's title. Same string
    # the JSON carries and the decision panel shows, so the three cannot
    # describe one build differently.
    headline = compute_headline(result, findings)
    lines = ["Key Findings:", f"  {headline['sentence']}"]
    if headline.get('top_question'):
        lines.append(f"  Worth asking: {headline['top_question']['text']}")
    if not explain:
        return lines + render_findings(findings) + [""]
    # UX-229: the chain, on demand. Read out of the *published*
    # document rather than re-assembled here - `build_document` is what
    # `--format json` serializes, so the terminal quotes the same field
    # references, the same threshold and the same query the JSON does,
    # and a reader can follow either one to the same place.
    from .json import build_document

    document = build_document(result)
    # `UX-344`: one published list keyed by claim, so the terminal looks
    # each chain up by the id the claim already carries.
    lines.extend(provenance.render(provenance.for_claim(document, "diagnosis") or {}, indent="    "))
    for finding in findings:
        lines.append(f"{finding.get('indent', '  ')}{finding['title']}")
        lines.extend(finding.get('detail') or [])
        record = provenance.for_claim(document, finding.get('id'))
        if record:
            lines.extend(provenance.render(record, indent="    "))
    return lines + [""]


def _action_saving(action: dict) -> Optional[int]:
    """What one fix saves: on the path, or replayed at the run's builders (`UX-2841`) or at another number (`UX-3735`)."""
    saving = action.get("saving_us")
    return action.get("replayed_delta_us") if saving is None else saving


def _action_name(action: dict) -> str:
    """The element, or the step of a fix that names none, said as the replay it is."""
    return action.get("element_uid") or f"{action.get('step')}, replayed"


def _unfinished(result: AnalysisResult) -> Optional[dict]:
    """The violation that says this capture holds a part of a build."""
    return next((v for v in result.violations or [] if v.get('type') == 'build_failed'), None)


def _priced_fixes(result: AnalysisResult, findings) -> list[tuple]:
    """`(what, saving_us)` for every fix this report already prices.

    Never a sum. `UX-230` measured why: two fixes on one chain do not
    add, so the joint number is `joint-saving`'s own published figure or
    it is absent.
    """
    headline = compute_headline(result, findings)
    rows = [
        (_action_name(action), saving)
        for action in headline.get("top_actions") or []
        if (saving := _action_saving(action)) is not None
    ]
    joint = next((f for f in findings if f.get("id") in ("joint-saving", "slot-saving-ranking")), None)
    together = ((joint or {}).get("evidence") or {}).get("joint_saving_us")
    if together and together > 0:
        card = joint or {}
        elements = card.get('elements') or []
        # UX-3420: "the top N" only where each row above is one of them, and the card says so too.
        top = {uid for uid, _ in rows} <= set(elements) and " these " not in card.get('title', '')
        rows.append((f"{'the top' if top else 'these'} {len(elements)} together", together))
    return rows


def _format_compute_cost(result: AnalysisResult, findings) -> list[str]:
    """The build and its fixes in core-hours, and in the unit a supplied rate names (`UX-596`).

    No default rate: core-hours are measured, and any other unit is the reader's.
    """
    supplied, builds = rate.supplied(), getattr(result, "build_rate", None)
    cores = rate.cores_held(getattr(result, "run_instance", None))
    if supplied is None and builds is None and cores is None:
        return []
    lines = ["Compute Cost:"]
    if supplied and supplied.get("error"):
        # Named rather than swallowed: silence would be indistinguishable
        # from having supplied nothing.
        lines.append(f"  not applied: {supplied['error']}")
        supplied = None
        if builds is None and cores is None:
            return [*lines, ""]
    lines += [f"  {said}" for said in rate.preambles(supplied, builds, cores)]
    rows = _priced_fixes(result, findings)
    if not rows:
        lines.append("  this run prices no fix")
    if result.total_duration_us and not _unfinished(result):  # what the rest would have cost is unknown
        rows.insert(0, ("the whole build", result.total_duration_us))
    if not rows:
        return [*lines, ""]
    width = max(len(what) for what, _ in rows)
    shown = max(len(_fmt_us(us)) for _, us in rows)
    for what, us in rows:
        lines.append(f"  {what:<{width}}  {_fmt_us(us):>{shown}} = {rate.priced(us, supplied, builds, cores)}")
    return lines + [""]


def _format_plane2_absence(result: AnalysisResult) -> list[str]:
    """`UX-329`: the absence, stated. Silence is what it replaces.

    A report with no Plane 2 section used to say nothing about why, and
    the three reasons - never captured, captured with the raw log
    dropped, captured and declined - are a broken machine, a fine
    measurement, and a flag the reader passed. `UX-156`'s rule.
    """
    sentence = getattr(result, 'plane2_absence', None)
    if not sentence:
        return []
    return ["Plane 2:", f"  {sentence}", ""]


def _format_next_steps(result: AnalysisResult) -> list[str]:
    """`UX-218`: the loop's next commands, in the terminal too.

    Same list the JSON publishes and the page renders, from the same
    function - the whole point being that the three cannot advise
    differently. Printed last, because it is what the reader leaves
    with.
    """
    steps = compute_next_steps(result)
    if not steps:
        return []
    lines = ["Next:"]
    for step in steps:
        lines.append(f"  {step['reason']}")
        lines.append(f"    {qty.command_line(step['argv'])}")
    return lines + [""]


def _format_confidence_and_violations(result: AnalysisResult, headline: Optional[dict] = None) -> list[str]:
    """Confidence/violations block (P4-02 requirement 1) - previously
    result.confidence/.violations (Part 33's hard/soft gates, P1-13) were
    fully populated but never printed in text output at all, only
    reachable via `--format json`."""
    lines: list[str] = []
    confidence = result.confidence or {}
    if confidence:
        lines.append("Confidence:")
        primary = confidence.get('primary')
        if primary is not None:
            lines.append(f"  Overall: {primary:.2f} ({_confidence_band(primary)})")
        hard_gates = confidence.get('hard_gates') or {}
        failed_gates = [name for name, passed in hard_gates.items() if not passed]
        if failed_gates:
            lines.append(f"  Failed Hard Gates: {', '.join(failed_gates)}")
        lines.append("")

    lines.extend(_format_timestamp_resolution(result))

    violations = list(result.violations or []) + verdict_violations(result, headline)
    if violations:
        lines.append(f"Violations ({len(violations)}):")
        for violation in violations:
            lines.append(f"  - {_format_violation_summary(violation)}")
        lines.append("")

    return lines


def _format_timestamp_resolution(result: AnalysisResult) -> list[str]:
    """UX-110: how far every duration above can be from the truth, when
    that distance is large enough to change a reading.

    Silent on a run whose tasks are long relative to the lag, which is
    every real build - a resolution line on a forty-minute compile is
    furniture. It speaks when a task is short enough for the lag to be a
    material share of it, and always when a task is reported as *shorter*
    than BuildStream's own timing of it, which is not imprecision but a
    duration that provably did not happen.
    """
    agreement = getattr(result, 'timestamp_agreement', None) or {}
    resolution = agreement.get('resolution_us')
    if not resolution:
        return []
    provably_short = agreement.get('tasks_shorter_than_bst') or 0
    material = agreement.get('tasks_where_material') or 0
    if not provably_short and not material:
        return []
    share = (agreement.get('material_share') or 0.05) * 100
    lines = [
        f"  Duration resolution: ±{qty.duration(resolution)}, measured - each task's length "
        f"is in this capture twice (the wrapped log's own timestamps, stamped when "
        f"the wrapper read each line, against BuildStream's own elapsed) and "
        f"{plural(agreement['tasks_compared'], 'task')} were compared",
    ]
    if material:
        lines.append(
            f"    that is more than {share:.0f}% of the duration for "
            f"{material} of {plural(agreement.get('tasks_measured', material), 'measured task')} - "
            f"the shortest is {qty.duration(agreement['shortest_task_us'])}"
        )
    if provably_short:
        worst = (agreement.get('shorter_than_bst') or [{}])[0]
        lines.append(
            f"    {plural(provably_short, 'task')} {'is' if provably_short == 1 else 'are'} reported SHORTER than BuildStream's "
            f"own timing of them"
            + (
                f" - {worst.get('element')} at {worst['span_s']:.3f}s against {worst['bst_elapsed_s']:.0f}s"
                if worst.get('span_s') is not None
                else ""
            )
            + ", which is a duration that did not happen rather than one measured "
            "imprecisely"
        )
    return lines + [""]


def _attribution_label(category: str) -> str:
    """The attribution categories are stored with the `_us` suffix their
    schema field carries. Titled naively that renders as "Execution On
    Chain Us" beside a value printed in *seconds* - a label that names
    one unit next to a number in another. The suffix is dropped here
    rather than in the model, where it is part of the contract."""
    if category.endswith("_us"):
        category = category[: -len("_us")]
    return category.replace("_", " ").title()


def _format_pipeline_overhead(result: AnalysisResult) -> list[str]:
    """Pipeline-level overhead block (P4-14) - BuildStream's own
    top-level "main:core activity" phases (Query cache, Resolving
    elements, etc.) are real work with a real elapsed cost, confirmed
    material on a real large-project rebuild (see
    docs/backlog/tasks/P4-14-cache-query-overhead-visibility.md), but they are
    not attributable to any individual element - only to the pipeline as
    a whole. This is deliberately a coarse, one-number-per-phase signal,
    never a fabricated per-element breakdown: BuildStream's own log
    doesn't provide more precision than this.
    """
    lines: list[str] = []
    overhead = getattr(result, 'pipeline_overhead', None) or {}
    phases = overhead.get('phases') or []
    if not phases:
        return lines

    lines.append("Pipeline Overhead (not attributable to individual elements):")
    for entry in phases:
        lines.append(f"  {entry.get('phase', '?'):25s} {entry.get('elapsed_us', 0) / 1e6:8.2f}s")
    total_us = overhead.get('total_us', 0)
    fraction = overhead.get('fraction_of_horizon')
    if fraction is not None:
        lines.append(f"  Total: {qty.duration(total_us)} ({qty.share(fraction)} of total duration)")
    else:
        lines.append(f"  Total: {qty.duration(total_us)}")
    lines.append("")
    return lines


def _format_by_kind_summary(result: AnalysisResult) -> list[str]:
    """`bga graph --by-kind` (P4-12 Direction 3) - aggregate stats
    grouped by BuildStream element_kind. Opt-in, additive, presentation
    only - see docs/backlog/tasks/P4-12-element-kind-based-heuristics.md.
    """
    lines: list[str] = []
    summary = getattr(result, 'element_kind_summary', None) or {}
    if not summary:
        return lines

    lines.append("By Element Kind:")
    for kind, entry in sorted(summary.items(), key=lambda kv: kv[1].get('total_duration_us', 0), reverse=True):
        lines.append(
            f"  {kind:15s} count={entry.get('count', 0):4d}  "
            f"total={entry.get('total_duration_us', 0) / 1e6:8.2f}s  "
            f"avg={entry.get('avg_duration_us', 0) / 1e6:8.2f}s"
        )
    lines.append("")
    return lines


def _format_resource_blast(result, full_sections=frozenset()) -> list[str]:
    """UX-171: which repository feeds which elements, and what it costs.

    Silent when the run carries no inventory (a capture from before
    UX-171, or one extracted without its project) and when nothing is
    shared - a project of per-element `local` sources has no resource
    row to print, and printing an empty table would suggest it had been
    looked for and found wanting.

    The cost column is *work*, not wall clock: it is the sum of the
    blast elements' own durations, which a build with any parallelism
    at all completes in less. Labelled where it is printed, because a
    number a reader can mistake for wall clock is worse than no number.
    """
    blast = getattr(result, 'resource_blast', None) or {}
    rows = blast.get('rows') or []
    if not rows:
        return []
    total = blast.get('element_count') or 0
    lines = ["Shared Sources (blast radius by resource):", ""]
    lines.append(f"  {'resource':<44}{'direct':>7}{'blast':>9}{'work':>11}")
    # UX-187: rows are already ranked widest-first, so a cap keeps the
    # ones a reader acts on. Four lines each, so twenty repositories is
    # eighty lines of table.
    shown = rows if 'sources' in full_sections else rows[:_SHARED_SOURCE_ROWS]
    hidden_rows = len(rows) - len(shown)
    for row, identity in zip(shown, sources.shared_labels(rows)):
        estimated = row['blast_count'] is not None
        cost = (
            "-"
            if not estimated
            else "unmeasured"
            if row['measured_us'] is None
            else f"{row['measured_us'] / US_PER_S:.0f}s"
        )
        reach = (
            f"{row['blast_count']}/{total}" if estimated and total else str(row['blast_count'] if estimated else "-")
        )
        numbers = f"{row['direct_count']:>7}{reach:>9}{cost:>11}"
        # UX-192: the identity is the join key - `bga blast <identity>`
        # is the next command a reader types - so it is never elided.
        # An identity too wide for the column takes its own line and the
        # numbers keep their alignment underneath; a key you cannot
        # paste is not a key, and the elided form resolved as a *path*
        # and answered "rebuilds nothing here" (the UX-178 defect,
        # reopened for exactly the long forge urls real projects use).
        if len(identity) > 44:
            lines.append(f"  {identity}")
            lines.append(f"  {'':<44}{numbers}")
        else:
            lines.append(f"  {identity:<44}{numbers}")
        lines.append(f"      {sources.keying_clause(row)}")
        kinds = ", ".join(f"{count} {kind}" for kind, count in (row['by_element_kind'] or {}).items())
        if kinds:
            # UX-173: the split first, because it is what the count
            # means; the per-kind detail behind it.
            lines.append(
                f"      rebuilds "
                f"{sources.format_kind_split(row.get('building_count', row['blast_count']), row.get('assembling_count', 0))}"
                f": {kinds}"
            )
        if estimated and row['measured_elements'] < row['blast_count']:
            lines.append(
                f"      measured for {row['measured_elements']} of "
                f"{row['blast_count']} - the rest did not run in this build"
            )
    if hidden_rows:
        # UX-187: named, not silent. The rows are ranked widest-first,
        # so what folds is the tail - but a reader still has to be told
        # it exists.
        lines.append(_elision(hidden_rows, "--full-sources", "resource"))
    unreadable = blast.get('unreadable') or {}
    if unreadable:
        # UX-160's lesson: a reader that silently drops what it cannot
        # parse reports zero and looks like an answer.
        lines.append(f"  ({plural(len(unreadable), 'element')} whose sources could not be read are not counted above)")
    lines += [
        "",
        "  Work is the sum of the named elements' own durations, not wall clock:",
        "  a build with any parallelism completes it in less. \"Assemble\" is a",
        "  kind that runs no build commands (stack, import, filter, junction);",
        "  an unrecognised kind counts as building, which overstates rather",
        "  than understates what a change costs.",
        "",
    ]
    return lines


def _format_blast_ranking(signals: dict) -> list[str]:
    """UX-173: the top blast elements, in the order the ranking used.

    "Ranked by cost" and "ranked by count, because this run measured
    nothing" are different claims and a reader acts on them
    differently, so the line says which one it is showing rather than
    leaving it to be inferred from whether the numbers look plausible.
    """
    top = signals.get('top_blast_radius') or []
    br_data = signals.get('blast_radius') or {}
    if not top:
        # UX-3414: said once, where the ranking would be.
        counted = isinstance(br_data, dict) and br_data
        none = counted and not any(row.get('rebuild_count') for row in br_data.values())
        return ["  No element's change rebuilds another."] if none else []
    ranked_by = signals.get('blast_radius_ranked_by') or 'element-count'
    if ranked_by == 'measured-rebuild-time':
        label = "measured rebuild time"
    elif any((signals.get('element_durations') or {}).values()):
        label = "elements rebuilt (none of those rebuilt has a measured duration)"
    else:
        label = "elements rebuilt (this run measured no durations)"
    lines = [f"  Widest blast radius, by {label}:"]
    for uid in top[:5]:
        entry = br_data.get(uid) if isinstance(br_data, dict) else None
        if not isinstance(entry, dict):
            lines.append(f"    {uid}")
            continue
        cost = entry.get('weighted_duration_us') or 0
        kind = entry.get('element_kind') or 'unknown'
        suffix = f", {qty.duration(cost)} of rebuilding below it" if cost else ""
        assembles = "" if sources.is_building_kind(kind) else " - assembles, does not build"
        rebuilds = plural(entry.get('rebuild_count', 0), 'other element')
        lines.append(f"    {uid} ({kind}): rebuilds {rebuilds}{suffix}{assembles}")
    return lines


def _render_header_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Title, run identity, duration, and the build-failed notice - always shown."""
    lines = []
    lines.append("=" * 60)
    lines.append("Build Efficiency Report")
    lines.append("=" * 60)
    lines.append(f"Run: {result.run_id}")
    # UX-95: the identity hash above says which runs are comparable; it
    # is stable across captures of the same project and targets by
    # design, so on its own it cannot say *which* capture this is.
    instance = getattr(result, 'run_instance', None) or {}
    if instance:
        lines.append(f"Instance: {_format_instance(instance)}")
    # UX-903: and which build these durations describe. A reader who
    # opens a capture has no other way to know the numbers in front of
    # them are a sanitizer's. Nothing when nothing was declared, so a
    # report from a capture without it is byte-identical to today's.
    declared = _format_build_class(instance)
    if declared:
        lines.append(declared)
    if instance.get('release'):
        lines.append(f"Release: {instance['release']}")
    lines.extend(reused.said(instance))
    lines.append(f"Total Duration: {result.total_duration_us / 1e6:.1f}s")
    lines.extend(_format_queue_wait(instance))
    # UX-156 item 2: before any efficiency number, because every one of
    # them describes a build that stopped early. `_format_key_findings`
    # already carries the same fact (UX-54), but it is a dozen lines
    # down a report a user scrolls past - and the figures above it are
    # the ones that get quoted.
    if violation := _unfinished(result):
        # UX-164 item 3: cache hits are not casualties.
        built, cached = violation.get('built_count'), violation.get('cached_count')
        counts = ""
        if built is not None:
            counts = f", {built} built"
            if cached:
                counts += f", {cached} already cached"
        if violation.get('suspended') and not violation.get('failed_elements') and not violation.get('interrupted'):
            # UX-185: neither a failure nor an interrupt - the build ran
            # to the end, and the machine was asleep for part of it. The
            # sentence names the fix, because the reader has a capture
            # they cannot use and the next question is what to do
            # differently.
            from ..suspend import describe as _describe_suspension

            lines.append(_describe_suspension(violation['suspended']))
            what = "the machine slept while it ran"
        elif violation.get('interrupted') and not violation.get('failed_elements'):
            # UX-157: an interrupt is not a failure, and saying it is
            # sends the reader hunting for a compile error.
            what = "it was interrupted before it finished"
        else:
            named = ", ".join(violation.get('failed_elements') or []) or "unnamed element"
            what = f"{plural(violation.get('failed_count'), 'element')} ended in FAILURE ({named})"
            if lead := replayed_failure_sentence(
                violation.get('failed_elements') or [], violation.get('replayed_failures')
            ):
                lines.append(lead)
        what += cut_clause(violation.get('cut_elements'))
        lines.append(f"THIS BUILD DID NOT FINISH: {what}{counts}. Every figure below describes a partial build.")
    lines.append("")
    return lines


def _render_key_findings_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Key Findings (P4-02) - synthesized summary, full report only."""
    lines = []
    # (matches format_json's own confidence/violations gating: section is
    # None). Subcommand-specific outputs (graph/floors/replay/
    # utilisation/diagnostics) stay exactly as they were.
    if section is None:
        lines.extend(_format_key_findings(result, explain=explain))
        # UX-596: beside the savings it converts, and only when a rate
        # was supplied.
        findings = compute_findings(result)
        lines.extend(_format_compute_cost(result, findings))
        lines.extend(_format_confidence_and_violations(result, compute_headline(result, findings)))
    return lines


def _render_resource_blast_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """UX-171: with the graph, a fact about the graph's inputs, not this run's scheduling."""
    lines = []
    if section in (None, 'graph'):
        lines.extend(_format_resource_blast(result, full_sections))
    return lines


_JUNCTION_NAME_WIDTH = 48


def _format_by_junction(result) -> list[str]:
    """UX-1327: per junction prefix, what built, what was cached, what held the path, what a bump rebuilds."""
    block = getattr(result, 'by_junction', None) or {}
    rows = block.get('rows') or []
    if not rows:
        return []
    width = min(_JUNCTION_NAME_WIDTH, max(len("  " * row['depth'] + row['name']) for row in rows))
    width = max(width, len("project / junction"))
    total = block.get('graph_elements') or 0
    lines = ["By Junction:", ""]
    lines.append(
        f"  {'project / junction':<{width}}{'elements':>9}{'build+asm':>10}{'built':>7}{'cached':>7}"
        f"{'build':>9}{'on path':>9}{'of path':>8}{'bump':>8}"
    )
    for row in rows:
        name = "  " * row['depth'] + row['name']
        bump = "-" if row['bump_blast_elements'] is None else f"{row['bump_blast_elements']}/{total}"
        numbers = (
            f"{row['elements']:>9}{str(row['building']) + '+' + str(row['assembling']):>10}"
            f"{row['built']:>7}{row['cached']:>7}{qty.duration(row['build_us']):>9}"
            f"{qty.duration(row['critical_path_us']):>9}{qty.share(row['critical_path_share']):>8}{bump:>8}"
        )
        if len(name) > width:
            lines.append(f"  {name}")
            lines.append(f"  {'':<{width}}{numbers}")
        else:
            lines.append(f"  {name:<{width}}{numbers}")
    lines.extend(
        [
            "",
            "  Each element counts under its deepest junction prefix. Built ran a BUILD task in this run;",
            "  cached did not. Build is those tasks' summed time - work, not wall clock. Bump is what",
            "  bumping that junction rebuilds: every element behind it, nested ones too, and every key those move.",
            "",
        ]
    )
    return lines


def _render_by_junction_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """UX-1327: with the shared sources, a grouping of the graph read against this run."""
    return _format_by_junction(result) if section in (None, 'graph') else []


def _render_floors_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Certified Floors (Parts 14-17)."""
    lines = []
    if section in (None, 'floors'):
        lines.append("Certified Floors:")
        floors = result.floors
        t_inf = floors.get('t_infinity_observed') or floors.get('t_infinity_observed_us', 0)
        lb_val = floors.get('lb') or floors.get('lb_us', 0)
        headroom = floors.get('certified_headroom') or floors.get('certified_headroom_us', 0)
        lines.append(f"  T∞ (observed critical path): {qty.duration(t_inf)}")
        lines.append(f"  LB (resource lower bound):   {qty.duration(lb_val)}")
        lines.append(f"  Certified Headroom:          {qty.duration(headroom)}")
        t_replay = floors.get('t_c') or floors.get('t_replay_us')
        if t_replay is not None:
            lines.append(f"  T_C (replay makespan):       {qty.duration(t_replay)}")
        efficiency_score = floors.get('efficiency_score')
        if efficiency_score is not None:
            lines.append(
                f"  Efficiency Score:            {efficiency_score:.2f} ({_efficiency_band(efficiency_score)})"
            )
        # UX-27: the graph-shape-aware companion to the score above.
        occupancy_share = floors.get('occupancy_share')
        if occupancy_share is not None:
            # UX-220: the explanation is the schema's, not a second
            # wording kept here. This line used to carry its own.
            lines.append(
                f"  Dispatch Occupancy:          {occupancy_share * 100:.1f}% "
                f"({schemas.description(schemas.ANALYZE, 'floors.occupancy_share')})"
            )
        # `UX-891`: the floor above divides by builder slots; this one
        # divides the CPU this capture measured by the machine's cores.
        # Its assumptions print with it, the way `bga/capacity_model.py`
        # prints its own - a floor whose caveats live in a task file is
        # a floor a reader takes on trust.
        lb_cpu_us = floors.get('lb_cpu_us')
        if lb_cpu_us is not None:
            coverage = floors.get('lb_cpu_coverage')
            share = f", coverage {coverage:.2f}" if coverage is not None else ""
            lines.append(
                f"  LB_cpu (CPU over cores):     {qty.duration(lb_cpu_us)} "
                f"({floors.get('lb_cpu_governing_cores')} cores from "
                f"{floors.get('lb_cpu_cores_source')}{share})" + (" - binding" if floors.get('lb_cpu_binds') else "")
            )
            for sentence in cpu_floor_assumptions.values():
                lines.append(f"    assumes: {sentence}")
        if floors.get('t_infinity_cold') is not None:
            partial_note = " (partial, confidence=low)" if floors.get('cold_partial') else ""
            lines.append(f"  T∞,cold (advisory):          {qty.duration(floors['t_infinity_cold'])}{partial_note}")
        # P2-06: per-tier duration-source breakdown for the cold critical
        # path specifically - shown whenever cold analysis was attempted
        # at all (including the "unavailable" case, where it's the
        # diagnostic for *why*), not gated on t_infinity_cold being
        # published.
        cp_sources = floors.get('cold_critical_path_duration_sources')
        if cp_sources:
            parts = ", ".join(f"{count} {tier.replace('_', ' ').lower()}" for tier, count in sorted(cp_sources.items()))
            lines.append(f"  Cold critical path sources:  {parts}")
        lines.append(_format_capacity_model_note(result))
        # `UX-740`: the floors above divide by durations, and some of
        # those durations are zero because the grid could not hold them.
        resolution = getattr(result, 'duration_resolution', None) or {}
        if resolution.get('note'):
            lines.append("  " + resolution['note'])
            lines.append(f"  Unmeasurable at this epsilon: {named_some(resolution.get('elements', []), 8)}")
        lines.append("")
    return lines


def _render_attribution_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Attribution (Part 11-12) - full report only; `--format csv` serves this slice for any subcommand."""
    lines = []
    if section is None and hasattr(result, 'attribution') and result.attribution:
        lines.append("Attribution Breakdown:")
        total = result.total_duration_us
        for category, duration_us in result.attribution.items():
            pct = (duration_us / total * 100) if total > 0 else 0
            lines.append(f"  {_attribution_label(category):25s} {duration_us / 1e6:8.2f}s ({pct:5.1f}%)")
        lines.append("")
    return lines


def _render_replay_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Replay (Part 18) - dedicated block for `bga replay RUN`."""
    lines = []
    # The Certified Floors block above already shows T_C for the full report.
    if section == 'replay':
        lines.append("Replay:")
        t_replay = result.floors.get('t_c')
        model_slack = result.floors.get('model_slack')
        if t_replay is not None:
            lines.append(f"  T_C (replay makespan): {qty.duration(t_replay)}")
        if model_slack is not None:
            lines.append(f"  Model Slack (T_C - LB): {qty.duration(model_slack)}")
        lines.append("")
    return lines


def _render_critical_path_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Critical Path (Part 14.1)."""
    lines = []
    # result.signals['critical_path'] is a list of element UIDs
    # (compute_critical_path's return shape), not task objects; the
    # previous version read a nonexistent result.critical_path
    # top-level attribute and an equally nonexistent
    # task_key.element_name, so this block never actually fired for any
    # input - a pre-existing dead-code bug, fixed here since P1-14's new
    # `graph` subcommand's whole purpose depends on this content existing.
    if section in (None, 'graph') and hasattr(result, 'signals') and schemas.critical_path_uids(result.signals):
        critical_path = schemas.critical_path_uids(result.signals)
        lines.append(f"Critical Path Length: {len(critical_path)} elements")
        # UX-33: the path is always printed now. It used to be withheld
        # above 5 elements, which suppressed it exactly when a reader
        # cannot hold it in their head - on a real 10-element chain the
        # report said "Critical Path Length: 10 elements" and nothing
        # else, while the chain itself (the entire finding) sat in the
        # JSON. Short paths keep the one-line arrow form; longer ones
        # get one element per line with its real measured duration and
        # share of the path, which is what answers "which link do I
        # attack first".
        detail = result.signals.get('critical_path_detail') or []
        if len(critical_path) <= _CRITICAL_PATH_INLINE_MAX:
            lines.append(f"  Path: {' → '.join(critical_path)}")
        elif detail:
            lines.append("  Path (chain order, with each element's real measured duration):")
            shown, hidden_at = _head_and_tail(detail, _PATH_HEAD, _PATH_TAIL, full=('path' in full_sections))
            for index, entry in enumerate(shown):
                if index == hidden_at:
                    lines.append(_elision(len(detail) - len(shown), "--full-path"))
                share = entry.get('share_of_path')
                share_text = f"{share * 100:5.1f}% of path" if share is not None else "  n/a"
                structural = (
                    " [structural: {}, no build commands to speed up]".format(entry['element_kind'])
                    if entry.get('is_structural_kind')
                    else ""
                )
                lines.append(
                    f"    {entry['element_uid']:<40s} {entry['duration_us'] / 1e6:7.2f}s ({share_text}){structural}"
                )
        else:
            # No per-element detail available (an older run directory, or
            # a result built without normalized tasks) - print the chain
            # anyway rather than falling back to the bare length.
            lines.append(f"  Path: {' → '.join(critical_path)}")
        lines.append("")
    return lines


def _render_occupancy_stats_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Occupancy Stats (Part 4)."""
    lines = []
    occupancy_stats = getattr(result, 'occupancy_stats', None)
    if occupancy_stats:
        lines.append("Occupancy Statistics:")
        lines.append(f"  Max Parallelism: {occupancy_stats.get('max_parallelism', 0):.1f}x")
        lines.append(f"  Avg Parallelism: {occupancy_stats.get('avg_parallelism', 0):.1f}x")
        lines.append("")
    return lines


def _render_cpu_utilisation_buckets(result: AnalysisResult, util: dict) -> list[str]:
    """The slot-time bucket table and its two idle-cause callouts."""
    lines = []
    buckets = util.get('buckets') or {}
    if buckets:
        # True in every case, measured or not (P1-33): the buckets
        # are built from each task's real job-slot occupancy
        # (task.dur_us), never from a CPU-time measurement. Stated
        # here rather than left to the section heading, because a
        # reader who takes them for CPU seconds draws the opposite
        # conclusion from a real optimization - overlapping tasks
        # that used to run serially raises total occupancy while
        # doing identical work.
        # ...and in *slot*-seconds, which is a different quantity
        # from the wall-clock seconds every other number in this
        # report is printed in: N builders running for the whole
        # build contribute N seconds per second. Printing both as
        # bare `s` let a 3261s build report 8626s of idle, which
        # reads as impossible rather than as a different unit.
        lines.append(
            "  Buckets below are task slot-time (occupancy), not CPU time, and "
            "are measured in slot-seconds - a build of H seconds on N builders "
            "has N*H of them to spend:"
        )
    for bucket_name, bucket_us in buckets.items():
        lines.append(f"  {str(bucket_name).replace('_', ' ').title():20s} {bucket_us / 1e6:8.2f} slot-s")
    # UX-48: the two idle buckets recommend opposite fixes, so
    # whichever one dominates is the actionable part of this block.
    # Naming that here rather than leaving a reader to infer it from
    # two similar-looking numbers.
    underparallel_us = buckets.get('idle_underparallel', 0)
    no_tasks_us = buckets.get('idle_no_tasks', 0)
    if underparallel_us > 0:
        lines.append(
            f"  -> {underparallel_us / 1e6:.2f} slot-s of that idle capacity had work ready, {ready_work_lever(result)}"
        )
    if no_tasks_us > underparallel_us and no_tasks_us > 0:
        lines.append(
            f"  -> {no_tasks_us / 1e6:.2f} slot-s had nothing ready to run at "
            f"all - no amount of extra concurrency helps that; it is a "
            f"dependency-graph shape problem."
        )
    return lines


def _render_cpu_utilisation_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """CPU Utilisation (Part 30, M4)."""
    lines = []
    if section in (None, 'utilisation') and hasattr(result, 'utilisation') and result.utilisation:
        util = result.utilisation
        # UX-36: the bucket totals are task-*occupancy* seconds (how long
        # each task held a dispatch slot), not CPU time. P1-33 established
        # that internally - "it was never actually a CPU-time
        # measurement, just labeled as CPU-microseconds" - and
        # `cpu_accounting_available` correctly gates every genuinely
        # CPU-derived field, but the report kept rendering the section
        # under a CPU heading with an `Effective CPUs` line. Read as CPU
        # time, a real optimization looked like it burned 53% more CPU
        # for identical work; it had simply overlapped tasks that used to
        # run one after another. Same report-honesty fix UX-13 applied to
        # the Certified Floors block: keep the numbers, name them
        # correctly.
        # `cpu_accounting_available` does NOT mean real CPU accounting
        # was present: UX-17 deliberately kept that name while widening
        # it to "some real capacity value is available", including a
        # merely *detected* host core count. `effective_cpus_source ==
        # "measured"` is the real discriminator (a genuine
        # cpu_accounting.effective_cpus or a cgroup quota/period).
        measured_cpu = util.get('effective_cpus_source') == 'measured'
        if measured_cpu:
            lines.append("CPU Utilisation:")
        else:
            lines.append("Dispatch Occupancy (task slots, not CPU: this run recorded no measured CPU capacity):")
        if util.get('effective_cpus') is not None:
            source = util.get('effective_cpus_source')
            # UX-36: `4.0` measured and `4.0` inferred from a detected
            # host core count are different claims and used to render
            # identically. UX-17 already computes the provenance.
            source_text = f" (source: {source})" if source else " (source: unknown)"
            label = "Effective CPUs" if measured_cpu else "Capacity"
            lines.append(f"  {label}: {util['effective_cpus']}{source_text}")
        if measured_cpu and util.get('reconciliation_error_share') is not None:
            lines.append(f"  Reconciliation Error: {util['reconciliation_error_share'] * 100:.2f}%")
        elif not measured_cpu:
            # Previously rendered as `Reconciliation Error: 0.00%`, which
            # implies something was reconciled. Nothing was: I9
            # reconciliation needs a measured capacity, not Plane 2's CPU.
            declared = util.get('effective_cpus_source') == 'declared_cpu_budget'
            found = "this one is declared" if declared else "this one is inferred"
            found = "none was recorded" if util.get('effective_cpus') is None else found
            lines.append(f"  Reconciliation: not performed (it compares against a measured CPU capacity; {found})")
        lines.extend(_render_cpu_utilisation_buckets(result, util))
        lines.append("")
    return lines


def _max_rebuild_line(br_data) -> list[str]:
    """The widest rebuild, from either shape; no line where no change rebuilds another (UX-3414)."""
    widest = 0
    if isinstance(br_data, dict) and br_data:
        widest = max(
            (v.get('rebuild_count', 0) if isinstance(v, dict) else getattr(v, 'blast_count', 0))
            for v in br_data.values()
        )
    elif isinstance(br_data, list) and br_data:
        widest = max((br.blast_count for br in br_data if hasattr(br, 'blast_count')), default=0)
    return [f"  Max Blast Radius: rebuilds {plural(widest, 'other element')}"] if widest else []


def _render_diagnostics_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Diagnostics (Part 20-29, M5)."""
    lines = []
    if section in (None, 'diagnostics') and hasattr(result, 'signals') and result.signals:
        diagnostics_signals = {k: v for k, v in result.signals.items() if k not in GRAPH_SIGNAL_KEYS}
        if diagnostics_signals:
            lines.append("Advanced Diagnostics:")
            has_ranked_population = False
            if 'blast_radius' in diagnostics_signals:
                has_ranked_population = True
                br_data = diagnostics_signals['blast_radius']
                lines += _max_rebuild_line(br_data)
                # UX-173: which order the ranking below is in, and what
                # the elements in it actually are. A blast of 84 where 39
                # are stacks is not a blast of 84 things that build.
                lines.extend(_format_blast_ranking(diagnostics_signals))
            if 'criticality_probability' in diagnostics_signals:
                has_ranked_population = True
                cp_data = diagnostics_signals['criticality_probability']
                # Handle both dict format and dataclass format
                high_crit = 0
                if isinstance(cp_data, dict):
                    high_crit = sum(
                        1
                        for v in cp_data.values()
                        if (isinstance(v, dict) and v.get('probability', 0) > 0.5)
                        or (not isinstance(v, dict) and getattr(v, 'probability', 0) > 0.5)
                    )
                elif isinstance(cp_data, list):
                    high_crit = sum(1 for cp in cp_data if getattr(cp, 'probability', 0) > 0.5)
                lines.append(f"  High Criticality Elements: {high_crit} (>50% probability)")
            if not has_ranked_population:
                # `UX-724`: 0 rebuilt means no blast/criticality ranking
                # to compute - say so, rather than leaving the heading
                # above with nothing under it and no reason given.
                lines.append(f"  {EMPTY_POPULATION_SENTENCE}")
            lines.append("")
    return lines


def _render_structural_overview(metrics: dict, bottleneck: dict, parallelism: dict) -> list[str]:
    """Elements/Edges/Max Depth, named bottlenecks, and the parallelism profile."""
    lines = []
    if metrics:
        lines.append(
            f"  Elements: {metrics.get('num_elements', 0)}, "
            f"Edges: {metrics.get('num_edges', 0)}, "
            f"Max Depth: {metrics.get('max_depth', 0)}"
        )
    # UX-288: records in `analyze/v2`, bare uids in a v1
    # document - `schemas` knows both, this line reads names.
    choke_points, unpriced = schemas.measured_bottlenecks(bottleneck)
    if choke_points or unpriced:
        # UX-33: name them. `Bottlenecks Identified: 5` with the
        # names only in the JSON was, on a real mis-shaped
        # project, the single most actionable output the tool
        # produced - reduced to an integer.
        shown = choke_points[:_CHOKE_POINTS_SHOWN_MAX]
        # UX-1377: no BUILD span is not a cache hit - an unstarted element has none either.
        apart = f" ({len(unpriced)} without measured build time)" if unpriced else ""
        overflow = (
            f" (+{len(choke_points) - len(shown)} more, see --format json)" if len(choke_points) > len(shown) else ""
        )
        lines.append(
            f"  Bottlenecks Identified: {len(choke_points)}"
            + (f" - {', '.join(shown)}" if shown else "")
            + overflow
            + apart
        )
    if parallelism:
        # UX-49: `mean_width` is the number that actually answers
        # "how parallel is this graph" - it is average
        # parallelism, work over depth - and it was the one the
        # line did not show. On the real examples/06 pair it
        # reads 1.1x for the chained baseline against 2.2x for
        # the fan-out, which is exactly the macro improvement
        # that project exists to demonstrate.
        lines.append(
            f"  Parallelism Profile: min={parallelism.get('min_width', 0):.1f}x, "
            f"avg={parallelism.get('mean_width', 0):.1f}x, "
            f"max={parallelism.get('max_width', 0):.1f}x"
        )
    return lines


def _render_structural_consolidation(consolidation_candidates: list) -> list[str]:
    """Stack-consolidation candidates (P4-15)."""
    lines = []
    if consolidation_candidates:
        lines.append(
            f"  Stack-Consolidation Candidates: "
            f"{plural(len(consolidation_candidates), 'group')} of elements always consumed together with no `stack` "
            f"grouping them (P4-15, structural signal only - not a timing "
            f"estimate; see `bga checkout-cost` for real measurement):"
        )
        for candidate in consolidation_candidates[:5]:
            lines.append(f"    - {', '.join(candidate['elements'])}")
    return lines


def _render_structural_sensitivity(sensitivity: dict) -> list[str]:
    """Top improvement opportunities and the structural elements omitted from them."""
    lines = []
    # UX-20: sensitivity.top_opportunities was already computed
    # (Part 34's own docstring citation was stale - see
    # compute_sensitivity's docstring - this is a bga-specific
    # additive heuristic) but never rendered anywhere outside
    # --format json's structural.sensitivity key, making it
    # effectively invisible to a user reading the text report.
    top_opportunities = sensitivity.get('top_opportunities') or []
    if top_opportunities:
        # UX-44: the numbers here used to be derived from a
        # placeholder slack of `duration * 0.5`, which made the
        # ranking an inverted duration sort and rendered a sum
        # over *work* (2828s) as though it were wall-clock on a
        # 362s build, three orders of magnitude away from the
        # `Certified Headroom` line above it. Both quantities
        # are now real, and both are named for what they are:
        # per-element savings in seconds off the finish, and a
        # structural ceiling that is explicitly not the
        # certified one.
        critical_path_us = sensitivity.get('critical_path_us') or 0
        improvable_us = sensitivity.get('total_improvable_time_us', 0)
        speedup = sensitivity.get('best_case_speedup')
        # None means every element is on the critical path, so
        # the ceiling is unbounded rather than 1.0 - see
        # SensitivityResult.best_case_speedup.
        ceiling = f"{speedup:.2f}x" if speedup is not None else "unbounded (every element is on the critical path)"
        lines.append(
            f"  Top Improvement Opportunities (critical path "
            f"{qty.duration(critical_path_us)}; structural ceiling "
            f"{ceiling}, i.e. up to {qty.duration(improvable_us)} off it "
            f"if every critical-path element were free):"
        )
        # `UX-343`: rows with named fields. The saving is read
        # rather than recomputed here - it is published now, and
        # two places deriving one number is how they drift.
        for row in top_opportunities[:5]:
            # A run captured before the producer matched its own
            # declared columns holds `(key, score, impact)`, and
            # a store outlives a release.
            if isinstance(row, dict):
                key, score = row["element_uid"], row["sensitivity"]
                saving_us = row["saving_us"]
            else:
                key, score = row[0], row[1]
                saving_us = score * critical_path_us
            lines.append(
                f"    - {key}: up to {qty.duration(saving_us)} off the finish ({score * 100:.1f}% of the critical path)"
            )
        lines.append(
            "    (graph-only upper bound, not a target: each saving is capped "
            "where the next path becomes critical, and the savings are not "
            "additive. `Certified Headroom` above is the measured, certified "
            "figure - these two answer different questions.)"
        )
    # UX-34: say which candidates were filtered and why, rather
    # than silently shortening the ranking (same discipline as
    # UX-26's omitted-groups line).
    omitted_structural = sensitivity.get('omitted_structural_opportunities') or []
    if omitted_structural:
        lines.append(
            "  (structural {} omitted - no build commands to speed up: {})".format(
                plural(len(omitted_structural), "element"),
                ", ".join(f"{o['element']} [{o['element_kind']}]" for o in omitted_structural[:5]),
            )
        )
    return lines


def _render_structural_batch_opportunities(batch_opportunities: dict) -> list[str]:
    """Independently-workable batches, and the pairs that serialize instead."""
    lines = []
    # UX-20 (map-reduce tier): the real, simulated combined
    # effect of fixing several independent high-sensitivity
    # elements together in one batch, vs. serially discovering
    # and fixing them one bga-analyze iteration at a time - see
    # bga/structural/batching.py's own module docstring for the
    # "fixing = eliminate duration" definition this shares with
    # the sensitivity best-case-speedup figure above.
    batch_groups = batch_opportunities.get('groups') or []
    if batch_groups:
        # UX-74: this answers "can these be worked concurrently"
        # - a fact about the graph, and about people. Whether the
        # savings *add* is `joint_saving` in Key Findings, which
        # is simulated in the same longest-path model as
        # `realizable_saving_us`; the figures below come from the
        # replay scheduler and are not the same quantity.
        lines.append(
            "  Independently workable together (graph-independent elements; "
            "replay-model combined effect, not the longest-path joint saving "
            "in Key Findings):"
        )
        for group in batch_groups:
            lines.append(
                f"    - {', '.join(group['elements'])}: fixing all together -> "
                f"makespan {qty.duration(group['baseline_makespan_us'])} -> "
                f"{qty.duration(group['combined_makespan_us'])} "
                f"(saves {qty.duration(group['combined_savings_us'])} combined, "
                f"vs. {', '.join(f'{k}={qty.duration(v)}' for k, v in group['individual_savings_us'].items())} fixed alone)"
            )
    omitted_zero_savings_groups = batch_opportunities.get('omitted_zero_savings_groups') or []
    if omitted_zero_savings_groups:
        lines.append(
            f"  ({plural(len(omitted_zero_savings_groups), 'further group')} had no "
            f"measurable combined effect, omitted)"
        )
    serialized_pairs = batch_opportunities.get('serialized_pairs') or []
    if serialized_pairs:
        # UX-187: `[:5]` was silent. A reader cannot act on a
        # number they do not know is missing (`UX-160`).
        hidden = len(serialized_pairs) - 5
        # `UX-408`: the caption is the contract's own sentence,
        # imported rather than restated. The two used to be
        # separate strings and said opposite things - the page's
        # said "with nothing forcing the order", which is the
        # negation of what the computation selects for.
        lines.append(
            f"  Serialized ({schemas.SERIALIZED_PAIRS_MEANING[0].lower()}"
            f"{schemas.SERIALIZED_PAIRS_MEANING[1:-1]}): "
            + "; ".join(f"{a} -> {b}" for a, b in serialized_pairs[:5])
            + (f" (+{hidden} more, see --format json)" if hidden > 0 else "")
        )
    return lines


def _render_structural_serialization_risks(serialization_point_risks: list) -> list[str]:
    """Parallelism-pinned elements (UX-31)."""
    lines = []
    # UX-22: real per-element `max-jobs` overrides that combine
    # a long measured duration with a near-full-core setting AND
    # genuine concurrent-dispatch potential under this run's real
    # `builders` value - see
    # bga/structural/serialization_points.py's own module
    # docstring for why this is a distinct risk from
    # _check_process_oversubscription's single-aggregate check.
    if serialization_point_risks:
        lines.append(
            "  Parallelism-Pinned Elements (running fewer native build "
            "jobs than the rest of this build, and expensive enough for it to matter):"
        )
        for risk in serialization_point_risks:
            lines.append(f"    - {risk['hint']}")
    return lines


def _render_structural_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Structural Analysis (M6) - shown alongside 'graph'."""
    lines = []
    # graph-shape metrics (max_depth, parallelism, etc.); the spec's own
    # Part 37 command list has no dedicated `structural` subcommand.
    # result.structural is the actual field (_compute_structural_analysis's
    # return shape: metrics/bottleneck/parallelism/sensitivity/
    # deferrability/summary) - the previous version read a nonexistent
    # result.structural_metrics attribute and mismatched key names
    # ('bottlenecks'/'parallelism_profile' vs. the real 'bottleneck'/
    # 'parallelism'), so this block never actually fired either.
    if section in (None, 'graph') and hasattr(result, 'structural'):
        sm = result.structural or {}
        metrics = sm.get('metrics') or {}
        bottleneck = sm.get('bottleneck') or {}
        parallelism = sm.get('parallelism') or {}
        if metrics or bottleneck or parallelism:
            lines.append("Structural Analysis:")
            lines.extend(_render_structural_overview(metrics, bottleneck, parallelism))
            lines.extend(_render_structural_consolidation(sm.get('consolidation_candidates') or []))
            lines.extend(_render_structural_sensitivity(sm.get('sensitivity') or {}))
            lines.extend(_render_structural_batch_opportunities(sm.get('batch_opportunities') or {}))
            lines.extend(_render_structural_serialization_risks(sm.get('serialization_point_risks') or []))
            lines.append("")
        else:
            # `UX-724`: 0 rebuilt means no tasks to run structural
            # analysis over - say so, rather than dropping the block.
            lines.append("Structural Analysis:")
            lines.append(f"  {EMPTY_POPULATION_SENTENCE}")
            lines.append("")
    return lines


def _render_by_kind_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """P4-12 Direction 3 - opt-in element_kind aggregate summary."""
    lines = []
    if section in (None, 'graph') and by_kind:
        lines.extend(_format_by_kind_summary(result))
    return lines


def _render_pipeline_overhead_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """Pipeline overhead, full report only."""
    lines = []
    if section is None:
        lines.extend(_format_pipeline_overhead(result))
    return lines


# UX-1012: the draws first, then the offers; the rest read as their `joined`.
_JOBSERVER_VERDICT_RANK = (
    "drew",
    "outside the pool",
    "waited, got none",
    "offered, not drawn",
    None,
    "held",
    "pinned",
    "unknown_kind",
)
_JOBSERVER_ROWS = 20
_POOL_EMPTY_SAID = 0.5  # UX-4522: under half of the build the pool did lend, and the rows say to whom
#: UX-4522: why a pool opens with no slot, by the bound the capture recorded; a zero alone does not say.
_POOL_OPENED_EMPTY = {
    "cores": ": the builders are no fewer than the CPUs, and each one's own job takes one",
    "max_jobs": ": the project's own max-jobs is 1",
    "cgroup": ": the build's memory limit leaves room for one job an element",
    "typed": ", as --jobserver-seed asked",
}


def _jobserver_rank(item) -> tuple:
    uid, row = item
    verdict = row.get("verdict")
    rank = (
        _JOBSERVER_VERDICT_RANK.index(verdict) if verdict in _JOBSERVER_VERDICT_RANK else len(_JOBSERVER_VERDICT_RANK)
    )
    return rank, uid


def _jobserver_columns(row: dict) -> tuple:
    def cell(value) -> str:
        return "-" if value is None else str(value)

    def time(key) -> str:
        return "-" if row.get(key) is None else _fmt_us(row[key])

    slot_time = row.get("slot_time_us")
    some = "≥" if row.get("clients_unread") else ""  # one of its tools wrote nothing: what the others did is the least
    some_wait = "≥" if some or row.get("waits_unread") else ""
    return (
        cell(row.get("joined")),
        f"{cell(row.get('peak_work_concurrency'))}/{cell(row.get('max_jobs'))}",
        cell(row.get("verdict")),
        cell(row.get("slots_peak")) if row.get("slots_peak") is None else f"{some}{row['slots_peak']}",
        "-" if slot_time is None else f"{some}{slot_time / 1e6:.2f}",
        "-" if row.get("wait_us") is None else some_wait + time("wait_us"),
        cell(row.get("tokens_held_max")),
        time("admission_wait_us"),
    )


#: Title, alignment, and whether a column that no row fills is left out.
_JOBSERVER_COLUMNS = (
    ("joined", "<", False),
    ("peak/max-jobs", ">", False),
    ("verdict", "<", False),
    ("slots", ">", True),
    ("slot-s", ">", True),
    ("slot wait", ">", True),
    ("tokens held", ">", True),
    ("admission wait", ">", True),
)


def _format_jobserver_table(block: dict) -> list[str]:
    per_element = block.get("per_element") or {}
    rows = sorted(per_element.items(), key=_jobserver_rank)
    if not rows:
        return []
    every = [_jobserver_columns(row) for _uid, row in rows]
    shown = [
        n
        for n, (_t, _a, may_go) in enumerate(_JOBSERVER_COLUMNS)
        if not may_go or any(cells[n] != "-" for cells in every)
    ]
    table = [("element", *(_JOBSERVER_COLUMNS[n][0] for n in shown))]
    table += [(uid, *(cells[n] for n in shown)) for (uid, _row), cells in zip(rows[:_JOBSERVER_ROWS], every)]
    align = ("<", *(_JOBSERVER_COLUMNS[n][1] for n in shown))
    wide = [max(len(line[at]) for line in table) for at in range(len(align))]
    lines = ["Jobserver:"]
    lines += ["  " + "  ".join(f"{c:{a}{w}}" for c, a, w in zip(line, align, wide)).rstrip() for line in table]
    if len(rows) > _JOBSERVER_ROWS:
        lines.append(_elision(len(rows) - _JOBSERVER_ROWS, "--format json"))
    return [*lines, *_pool_empty_line(block), *_jobserver_slot_lines(block, per_element), ""]


def _pool_empty_line(block: dict) -> list[str]:
    empty = block.get("pool_empty_share") or 0
    if empty < _POOL_EMPTY_SAID:
        return []
    why = ""
    if block.get("pool_opened_with") == 0:
        why = " It opened with none" + _POOL_OPENED_EMPTY.get(block.get("pool_opening_bound") or "", "") + "."
    return [f"  The pool had no slot, free or lent, for {empty:.0%} of the build.{why}"]


def _jobserver_slot_lines(block: dict, per_element: dict) -> list[str]:
    """UX-3742: who held the pool's slots longest, who waited longest, what rested; UX-3923: who lost the pool."""

    def slot_s(us: int) -> str:
        return f"{us / 1e6:.2f} slot-s"

    def longest(table, told) -> str:
        return ", ".join(
            f"{row['element']} {'at least ' * row['at_least']}{told(row)}" for row in block.get(table) or []
        )

    lines = []
    if held := longest("longest_holders", lambda row: slot_s(row["slot_time_us"])):
        lines.append(f"  Held slots longest: {held}")
    if waited := longest("longest_waits", lambda row: _fmt_us(row["wait_us"])):
        lines.append(f"  Waited longest for one: {waited}")
    gap = block.get("pool_uncounted_us") or 0
    least = "at least " if gap >= 1_000_000 else ""
    if block.get("slot_time_unused_us") is not None:
        split = (
            ""
            if block.get("unused_beside_tool_us") is None
            else (
                f", {block['unused_beside_tool_us'] / 1e6:.2f} of it while a tool that uses the pool ran and "
                f"{block['unused_with_no_tool_us'] / 1e6:.2f} while none did"
            )
        )
        lines.append(f"  Slots unused: {least}{slot_s(block['slot_time_unused_us'])}{split}")
        if least:
            lines.append(f"  The pool was not counted for {_fmt_us(gap)} of the build")
    held = sum(row.get("slot_time_us") or 0 for row in per_element.values())
    if (lost := block.get("slot_time_unnamed_us") or 0) >= max(1_000_000, held // 10):
        lines.append(
            f"  Held by tools with no count or no element's name (cargo, rustc, a killed one): {least}{slot_s(lost)}"
        )
    for key, what, said in (
        ("lone_makes", "make", "Lost the pool and ran one job at a time"),
        ("clients_unread", "tool", "Not counted, as they wrote no end (killed, or no room to write it)"),
    ):
        some = [f"{uid} ({plural(row[key], what)})" for uid, row in sorted(per_element.items()) if row.get(key)]
        if some:
            more = f", and {len(some) - _JOBSERVER_ROWS} more" if len(some) > _JOBSERVER_ROWS else ""
            lines.append(f"  {said}: {', '.join(some[:_JOBSERVER_ROWS])}{more}")
    return lines


def _render_jobserver_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """UX-1012: which elements drew from the jobserver, not only which were offered it."""
    native_report = getattr(result, "plane2_report", None)
    if section is not None or not native_report:
        return []
    from ..correlate import compute_jobserver_block

    elements = sorted({task.task_key.element_uid for task in getattr(result, "normalized_tasks", None) or []})
    block = compute_jobserver_block(
        native_report, elements, tokens_by_element=native_report.get("jobserver_tokens_by_element")
    )
    return _format_jobserver_table(block) if block else []


def _render_plane2_absence_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """UX-329: why Plane 2 is not in this report, when it is not."""
    lines = []
    # The same sentence `--format json` publishes as `plane2_absence` and
    # the page prints when it cannot offer a timeline - one absence,
    # one wording, three readers.
    if section is None:
        lines.extend(_format_plane2_absence(result))
    return lines


def _render_next_steps_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """UX-218: last, because it is what the reader leaves with."""
    lines = []
    # Inside the `section is None` gate for the same reason every other
    # full-report block is: `bga floors` answers about floors.
    if section is None:
        lines.extend(_format_next_steps(result))
    return lines


def _render_footer_section(result: AnalysisResult, section, by_kind, full_sections, explain) -> list[str]:
    """The closing rule."""
    return ["=" * 60]


# UX-695: each renderer's own heading text, read by the order guard in
# tests/unit/test_report_key_findings.py rather than typed there too.
_render_header_section.heading = "Build Efficiency Report"
_render_key_findings_section.heading = "Key Findings:"
_render_resource_blast_section.heading = "Shared Sources (blast radius by resource):"
_render_by_junction_section.heading = "By Junction:"
_render_floors_section.heading = "Certified Floors:"
_render_attribution_section.heading = "Attribution Breakdown:"
_render_replay_section.heading = "Replay:"
_render_critical_path_section.heading = "Critical Path Length:"
_render_occupancy_stats_section.heading = "Occupancy Statistics:"
_render_cpu_utilisation_section.heading = "CPU Utilisation:"
_render_diagnostics_section.heading = "Advanced Diagnostics:"
_render_structural_section.heading = "Structural Analysis:"
_render_by_kind_section.heading = "By Element Kind:"
_render_pipeline_overhead_section.heading = "Pipeline Overhead (not attributable to individual elements):"
_render_jobserver_section.heading = "Jobserver:"
_render_plane2_absence_section.heading = "Plane 2:"
_render_next_steps_section.heading = "Next:"
_render_footer_section.heading = None

# The report's section order - what `format_text` walks.
_TEXT_REPORT_SECTIONS = [
    _render_header_section,
    _render_key_findings_section,
    _render_resource_blast_section,
    _render_by_junction_section,
    _render_floors_section,
    _render_attribution_section,
    _render_replay_section,
    _render_critical_path_section,
    _render_occupancy_stats_section,
    _render_cpu_utilisation_section,
    _render_diagnostics_section,
    _render_structural_section,
    _render_by_kind_section,
    _render_pipeline_overhead_section,
    _render_jobserver_section,
    _render_plane2_absence_section,
    _render_next_steps_section,
    _render_footer_section,
]


def format_for_reader(result: AnalysisResult, reader: str) -> str:
    """`--reader`: the header, that reader's findings with their biggest lever first, whether to trust them, what is next."""
    findings = compute_findings(result)
    headline = compute_headline(result, findings)
    index = {row["id"]: row for row in reader_index(findings, headline)}
    [(label, question)] = [(label, question) for uid, _role, label, question in READERS if uid == reader]
    lines = _render_header_section(result, None, False, frozenset(), False)
    lines += [f"{question} ({label})", f"  {headline['sentence']}"]
    mine = index.get(reader)
    if mine:
        kept = [f for f in findings if f.get("id") in mine["findings"]]
        lines += render_findings(sorted(kept, key=lambda f: f.get("id") != mine["leads_with"]))
    else:
        kept = []
        lines.append(f"  No finding of this run is for this reader. It has some for: {', '.join(index) or 'nobody'}.")
    if left := len(findings) - len(kept):
        lines.append(f"  Left out: {plural(left, 'finding')} for other readers; without --reader they are printed.")
    lines.append("")
    if reader == "local-optimizer":
        lines += _format_compute_cost(result, findings)
    lines += [*_format_confidence_and_violations(result, headline), *_format_next_steps(result), "=" * 60]
    return "\n".join(lines)


def format_text(
    result: AnalysisResult,
    section: Optional[str] = None,
    by_kind: bool = False,
    full_sections=frozenset(),
    explain: bool = False,
) -> str:
    """
    Format analysis results as human-readable text.

    Args:
        result: The AnalysisResult object from the analyzer
        section: Restrict output to one report section (see SECTIONS) -
            None (default) produces the full `analyze` report.
        by_kind: Show the element_kind aggregate summary (P4-12
            Direction 3, `bga graph --by-kind`) - opt-in, since it's
            extra detail beyond the default graph section.
        explain: Print each claim's provenance chain under it - the
            fields it was read from, the rule that fired, and the trace
            query that deepens it (`UX-229`). Off by default: the
            report is a decision, and the chain is what a reader asks
            for after doubting one.

    Returns:
        Formatted string suitable for terminal display
    """
    lines = []
    for render_section in _TEXT_REPORT_SECTIONS:
        lines.extend(render_section(result, section, by_kind, full_sections, explain))
    return "\n".join(lines)


def format_csv(result: AnalysisResult) -> str:
    """
    Format attribution results as CSV.

    Args:
        result: The AnalysisResult object from the analyzer

    Returns:
        CSV string with attribution breakdown
    """
    lines = ["category,duration_us,duration_s,percent"]
    total = result.total_duration_us

    if hasattr(result, 'attribution') and result.attribution:
        for category, duration_us in result.attribution.items():
            pct = (duration_us / total * 100) if total > 0 else 0
            lines.append(f"{category},{duration_us},{duration_us / 1e6:.6f},{pct:.2f}")

    return "\n".join(lines)


def memory_envelope_direction(delta_bytes: float) -> str:
    """UX-145: the word, gated on the delta the line actually *prints*.

    It read "Memory envelope grew: 0.6 GB -> 0.6 GB (+0.0 GB, +0%)" on a
    real run. A direction the numbers beside it do not show is the kind
    of sentence that teaches a reader to stop believing the others, so
    zero is "unchanged" - and so is anything that rounds to zero at the
    one decimal place of GB this line renders.
    """
    if abs(round(delta_bytes / GIB, 1)) < 0.05:
        return 'unchanged'
    return 'grew' if delta_bytes > 0 else 'shrank'


def _memory_knee_caveat(memory_envelope: Optional[dict], knee) -> list[str]:
    """UX-104: which constraint binds at the knee.

    The sweep's knee is a replay-model answer about *scheduling*, and
    the replay model knows nothing about memory any more than it knows
    about CPU (`UX-09`/`UX-14`). A knee above the memory-feasible
    capacity is not a recommendation, it is a recommendation to swap -
    and swapping is the worst build slowdown there is, with no CPU-side
    signal that predicts it.
    """
    envelope = memory_envelope or {}
    projections = envelope.get('projections') or []
    if knee is None or not projections:
        return []
    # `knee_points` maps a resource name to a plain capacity integer -
    # the same value the line above prints.
    capacity = knee if isinstance(knee, int) else None
    if not capacity:
        return []
    at_knee = next((p for p in projections if p['builders'] == capacity), None)
    host_gb = envelope['host_memory_bytes'] / GIB
    if at_knee is None:
        # The knee sits beyond the measured population - more builders
        # than there are elements with a measured peak - so the envelope
        # has nothing to say rather than an extrapolation to offer.
        return [
            f"  Memory: no envelope at capacity {capacity} - only "
            f"{plural(envelope['elements_measured'], 'element')} have a measured peak, so "
            f"this cannot say whether {host_gb:.1f} GB is enough there."
        ]
    if at_knee['fits']:
        return [
            f"  Memory: capacity {capacity} needs ~{at_knee['envelope_bytes'] / GIB:.1f} GB "
            f"of {host_gb:.1f} GB ({at_knee['share_of_host'] * 100:.0f}%) - memory is "
            f"not what binds at the knee."
        ]
    return [
        f"  MEMORY BINDS BEFORE THE KNEE: capacity {capacity} needs "
        f"~{at_knee['envelope_bytes'] / GIB:.1f} GB against {host_gb:.1f} GB of RAM. The "
        f"knee is a scheduling answer and the replay model does not know about "
        f"memory - building there would swap."
    ]


def _sweep_recommendation_line(binding: dict) -> str:
    """UX-678: which of the sweep's two capacities is the tighter one.

    A pure function of `capacity_sweep`'s own `binding_constraints`
    entry, so the wording a reader sees and the value a JSON consumer
    reads cannot disagree about which constraint bound first.
    """
    if binding.get('name') == 'memory':
        return f"Recommendation: memory-bound at {plural(binding['builders'], 'builder')}"
    return f"Recommendation: builder-bound at {plural(binding['builders'], 'builder')}"


def _plane2_knee_caveat(plane2_capacity: Optional[dict], knee) -> list[str]:
    """What Plane 2 knows about whether the knee is reachable (`UX-83`).

    Measured once on a real dual-plane capture: the sweep put the knee at
    capacity 5 on a 4-core host whose elements were already runnable at
    16 potential compiler processes, while the same capture's `correlate`
    output named a `-j1`-pinned element as the actual fix.
    """
    plane2 = plane2_capacity or {}
    cores_busy, host = plane2.get('cores_busy'), plane2.get('host_cpu_count')
    if cores_busy is None or not host:
        return []
    lines = [
        f"  Plane 2 measured {cores_busy:.2f} of {host} cores busy over this run"
        + (" - the host was already CPU-saturated" if plane2.get('saturated') else "")
    ]
    if plane2.get('saturated'):
        lines.append(
            "  The knee above is a replay-model answer and the replay model does "
            "not know about CPU: raising capacity past what the host "
            "can actually run adds contention, not throughput."
        )
    pinned = plane2.get('pinned_elements') or []
    if pinned:
        more = f" and {plural(len(pinned) - 3, 'more element')}" if len(pinned) > 3 else ""
        names = ", ".join(pinned[:3]) + more
        lines.append(
            f"  {names} asked its native build for -j1; the other elements already use the cores, so a wider build "
            "shares them and gains less than on free ones."
            if plane2.get('saturated')
            else f"  Free capacity you already have: {names} asked its native build for -j1."
        )
    return lines


#: `UX-2844`: the sweep's first rows are all printed; past them only a row that moved the wall by this share.
_SWEEP_FIRST_ROWS, _SWEEP_ROW_MOVES = 16, 0.01


def _sweep_rows_shown(sweeps: list) -> list:
    """The first rows, each later one 1% from the last printed, and the last."""
    shown = sweeps[:_SWEEP_FIRST_ROWS]
    for entry in sweeps[_SWEEP_FIRST_ROWS:]:
        last = shown[-1]['makespan_us']
        if entry is sweeps[-1] or abs(last - entry['makespan_us']) >= last * _SWEEP_ROW_MOVES:
            shown.append(entry)
    return shown


def _sweep_rows_left_out(sweeps: list) -> list[str]:
    left = len(sweeps) - len(_sweep_rows_shown(sweeps))
    return [f"{plural(left, 'capacity', 'capacities')} within 1% of the row above left out; --format json has all"] * (
        left > 0
    )


def format_sweep_text(
    resource: str,
    sweep_result,
    calibration_capacities: Optional[list[int]] = None,
    plane2_capacity: Optional[dict] = None,
    memory_envelope: Optional[dict] = None,
) -> str:
    """Format a capacity_sweep result (Part 19) as human-readable text.

    `calibration_capacities` (UX-14 tier 2, PR #58's approved design):
    the real, distinct capacities the caller's `--calibration-dir` runs
    were captured at, if any were supplied - `None`/empty reproduces
    tier 1's own existing output exactly, unchanged.
    """
    has_contention_model = any('contention_model' in entry for entry in sweep_result.sweeps)
    lines = []
    lines.append("=" * 60)
    lines.append(f"Capacity Sweep: {resource}")
    lines.append("=" * 60)
    if has_contention_model:
        lines.append(f"{'Capacity':>10} {'T_C (s)':>12} {'Improvement':>14} {'Calibrated':>12}")
    else:
        lines.append(f"{'Capacity':>10} {'T_C (s)':>12} {'Improvement':>14}")
    for entry in _sweep_rows_shown(sweep_result.sweeps):
        cap = entry['capacity'].get(resource, '?')
        makespan_s = entry['makespan_us'] / 1e6
        improvement_pct = entry['normalized_improvement'] * 100
        row = f"{cap:>10} {makespan_s:>12.2f} {improvement_pct:>13.1f}%"
        if has_contention_model:
            cm = entry.get('contention_model', {})
            calibrated = cm.get('calibrated_task_count', 0)
            total = cm.get('total_task_count', 0)
            extrapolated = cm.get('extrapolated_task_count', 0)
            suffix = f" ({extrapolated} extrap.)" if extrapolated else ""
            row += f" {f'{calibrated}/{total}':>12}{suffix}"
        lines.append(row)
    lines.extend(_sweep_rows_left_out(sweep_result.sweeps))
    if sweep_result.knee_points:
        lines.append("")
        for res, knee in sweep_result.knee_points.items():
            lines.append(f"Knee point ({res}): capacity {knee} (diminishing returns beyond this)")
            # UX-83: the knee is a property of the replay model, which
            # does not know about CPU. When Plane 2 measured this same
            # run, say what it measured - a knee above a saturated host
            # is a scheduling answer to a contention question.
            for line in _memory_knee_caveat(memory_envelope, knee):
                lines.append(line)
            for line in _plane2_knee_caveat(plane2_capacity, knee):
                lines.append(line)
            # UX-678: memory as a second capacity beside the graph's own
            # knee, checked against the same replayed schedule - which of
            # the two is the tighter ceiling, named.
            binding = (sweep_result.binding_constraints or {}).get(res)
            if binding:
                lines.append(f"  {_sweep_recommendation_line(binding)}")
    if sweep_result.monotonicity_violations:
        lines.append("")
        lines.append("Monotonicity violations:")
        for violation in sweep_result.monotonicity_violations:
            lines.append(f"  {violation}")
    lines.append("")
    lines.append(f"Note: {SWEEP_CAPACITY_MODEL_CAVEAT}")
    if calibration_capacities:
        lines.append(
            f"Note: Contention-aware duration model active - calibrated from real "
            f"captured runs at {resource} capacities {calibration_capacities}. The \"Calibrated\" "
            f"column above shows how many of the run's tasks actually got a real, interpolated "
            f"duration at each swept capacity vs. still using tier 1's fixed, uncalibrated one; "
            f"\"extrap.\" marks capacities outside the calibrated range, where the nearest real "
            f"endpoint's duration was kept rather than projected forward."
        )
    lines.append("=" * 60)
    return "\n".join(lines)


def _fmt_us(value_us: Optional[float]) -> str:
    return f"{value_us / 1e6:.2f}s" if value_us is not None else "n/a"


def _fmt_signed_us(delta_us: Optional[float], pct: Optional[float] = None) -> str:
    if delta_us is None:
        return "n/a"
    sign = "+" if delta_us >= 0 else ""
    text = f"{sign}{delta_us / 1e6:.2f}s"
    if pct is not None:
        text += f", {sign}{pct:.1f}%"
    return text


def _format_invalidation_roots(churn: dict) -> list[str]:
    """UX-92's invalidation roots, one line each.

    Extracted from `format_compare_text` by `UX-173`, which had to
    change the counting: a root that invalidated four stacks and
    three compilers is a different fact from one that invalidated
    seven compilers, and a guard on that wording needs something to
    call.
    """
    lines: list[str] = []
    for root in (churn.get('invalidation_roots') or [])[:_INVALIDATION_ROOTS_SHOWN]:
        total_us = root['duration_us'] + root['downstream_us']
        # UX-173: the split, where there is one to make.
        assembling = root.get('downstream_assembling') or 0
        building = root.get('downstream_building', root['downstream_rebuilt'] - assembling)
        downstream = (
            f" and invalidated {sources.format_kind_split(building, assembling)} below it"
            if root['downstream_rebuilt']
            else " and invalidated nothing below it"
        )
        lines.append(
            f"  Invalidated at {root['element_uid']}: its cache key changed "
            f"({root['baseline_cache_key'][:8]} -> "
            f"{root['candidate_cache_key'][:8]}){downstream}, "
            f"{qty.duration(total_us)} of rebuilding in total. Nothing it depends on "
            f"changed, so the change starts here"
        )
    return lines


# UX-221 + UX-187: how many culprit rows this report shows before naming
# the rest. It lives here rather than in `bga/compare.py` because a cap
# is a *rendering* concern - UX-187's own rule - and the payload carries
# every row, ranked, however many there are.
ELEMENT_DELTAS_SHOWN = 8
#: UX-3777: an element one run's graph holds and that run did not build, in most runs because the cache had it.
_PRESENCE_SAID = {
    'not_built_in_candidate': "not built in the candidate",
    'not_built_in_baseline': "not built in the baseline",
}
EDGE_CHANGES_SHOWN = 8


def _format_edge_diff(edge_diff: Optional[dict], unread: list) -> list[str]:
    """`UX-1400`: the declared-graph edit, capped like the rows below it, or which side had no edges to diff."""
    if not edge_diff:
        if not unread:
            return []
        sides = " and the ".join(unread)
        return [
            f"  Declared graph: not compared - the {sides} {'carries' if len(unread) == 1 else 'carry'} no declared edges"
        ]
    changes = (
        [f"removed {e['predecessor']} -> {e['successor']} ({e['dependency_type']})" for e in edge_diff['removed']]
        + [f"added {e['predecessor']} -> {e['successor']} ({e['dependency_type']})" for e in edge_diff['added']]
        + [
            f"retyped {e['predecessor']} -> {e['successor']} ({e['baseline_type']} -> {e['candidate_type']})"
            for e in edge_diff['retyped']
        ]
    )
    span = f"{edge_diff['baseline_edge_count']} -> {edge_diff['candidate_edge_count']} edges"
    if not changes:
        return [f"  Declared graph: unchanged ({span})"]
    shape = ", ".join(
        f"{len(edge_diff[key])} {word}"
        for key, word in (('removed', 'removed'), ('added', 'added'), ('retyped', 'retyped'))
        if edge_diff[key]
    )
    lines = [f"  Declared graph: {shape} ({span})"]
    lines += [f"    {change}" for change in changes[:EDGE_CHANGES_SHOWN]]
    if len(changes) > EDGE_CHANGES_SHOWN:
        lines.append(f"    ... and {len(changes) - EDGE_CHANGES_SHOWN} more (full list in --format json)")
    return lines


def _format_element_deltas(comparison) -> list[str]:
    """UX-221: the culprit rows, ranked by what moved most.

    Capped here and named, per `UX-187` - the JSON carries every row.
    Elements present in only one run are listed after the measurable
    ones and carry no delta: a removed element read as a change from
    zero would be the largest improvement in the run.
    """
    deltas = getattr(comparison, 'element_deltas', None) or {}
    rows = deltas.get('rows') or []
    edges = _format_edge_diff(
        getattr(comparison, 'edge_diff', None), getattr(comparison, 'edge_diff_unread', None) or []
    )
    if not rows and not edges:
        return []
    counts = deltas.get('counts') or {}
    lines = ["", "Which Elements Changed:", *edges]
    shape = ", ".join(
        f"{counts[name]} {_PRESENCE_SAID.get(name, name)}"
        for name in ("grew", "shrank", "appeared", "disappeared", *_PRESENCE_SAID, "reused")
        if counts.get(name)
    )
    if shape:
        lines.append(f"  {shape} (per-element deltas are not noise-banded)")
    from ..shift import MIN_N

    ratio = deltas.get('median_ratio')
    if ratio is not None:
        # `UX-1400`: ranked by what moved beyond the host's uniform drift, not by the raw delta.
        lines.append(
            f"  Median per-element ratio x{ratio:.3f} over {deltas['median_ratio_n']} elements of 1 s or more in"
            " both runs; ranked by the residual beyond it"
        )
        rows = sorted(rows, key=lambda row: (row.get('residual_us') is None, -abs(row.get('residual_us') or 0)))
    elif 'median_ratio_n' in deltas:
        lines.append(
            f"  Ranked by raw change: {plural(deltas['median_ratio_n'], 'element')} of 1 s or more in both runs,"
            f" under the {MIN_N} a median ratio needs"
        )
    for row in rows[:ELEMENT_DELTAS_SHOWN]:
        if row['presence'] == 'reused':
            lines.append(
                f"  {row['element_uid']}: reused ({_fmt_us(row['baseline_us'])} -> {_fmt_us(row['candidate_us'])}, "
                f"one side is a cache lookup)"
            )
        elif row['delta_us'] is None:
            lines.append(
                f"  {row['element_uid']}: {_PRESENCE_SAID.get(row['presence'], row['presence'])} "
                f"({_fmt_us(row['baseline_us'] if row['candidate_us'] is None else row['candidate_us'])}, "
                f"no delta to compare)"
            )
        else:
            residual = row.get('residual_us')
            lines.append(
                f"  {row['element_uid']}: {_fmt_signed_us(row['delta_us'])} "
                f"({_fmt_us(row['baseline_us'])} -> {_fmt_us(row['candidate_us'])})"
                + (f", residual {_fmt_signed_us(residual)}" if residual is not None else "")
            )
    remaining = len(rows) - ELEMENT_DELTAS_SHOWN
    if remaining > 0:
        lines.append(f"  ... and {remaining} more (full list in --format json)")
    return lines


def _format_verdict_chain(comparison) -> list[str]:
    """UX-593: the verdict's own chain, as the terminal states it.

    The sentence and the rule, from the record `bga/compare.py` builds -
    so the terminal and the CI comment cannot word one verdict two
    ways. The evidence *paths* stay in the CI comment's table and out of
    here: this surface prints field values under human labels, and a
    raw `total_duration_us` beside a number in seconds is the confusion
    UX-121 measured.
    """
    from ..compare import verdict_provenance

    record = verdict_provenance(comparison)
    rule = (record or {}).get('rule') or {}
    if not rule.get('sentence'):
        return []
    lines = [f"  Why: {rule['sentence']}"]
    if rule.get('name'):
        lines.append(f"  Rule: {rule['name']} = {rule['threshold']} ({rule['comparison']}, {rule['module']})")
    return lines


def _format_verdict(comparison) -> list[str]:
    """The verdict and what it was read from. `UX-4143`: the elements' own where the total is not of the same work."""
    from ..compare import (
        different_work_reason,
        host_adjusted_line,
        rekeyed_line,
        reused_line,
        shift_share_line,
        total_unjudged_line,
    )

    lines: list[str] = []
    # `UX-3621`: the total the verdict read, or a regression would stand beside a shorter build.
    baseline_total, candidate_total, delta_total = reused.of(comparison)
    pct = (delta_total / baseline_total * 100) if (baseline_total and delta_total is not None) else None
    # UX-156: a refusal is `not comparable (<why>)`, and the `<why>` is a
    # whole sentence. Shouting it and then appending the very delta it
    # calls meaningless - which is what uppercasing the entire verdict
    # did - reads as a measurement with an angry preamble. The label is
    # the verdict; the reason gets its own line; the numbers follow
    # marked as what they are.
    head, _, reason = comparison.verdict.partition(" (")
    reason = reason[:-1] if reason.endswith(")") else reason
    measurement = (
        (f"total duration {_fmt_signed_us(delta_total, pct)}, {_fmt_us(baseline_total)} -> {_fmt_us(candidate_total)}")
        if pct is not None
        else None
    )
    history = getattr(comparison, 'element_history', None)
    by_elements = [by_element.line(history), *by_element.lines(history)] if history else []
    unjudged = total_unjudged_line(comparison)
    if history and unjudged and not comparison.failed_runs:
        return [
            f"Verdict: {by_element.headline(history)}",
            *(f"  By element: {one}" for one in by_elements),
            f"  The total is not judged: {unjudged}",
            *([f"  Not a verdict, for reference only: {measurement}"] if measurement else []),
        ]
    if comparison.verdict_kind == 'different_work':
        reason = different_work_reason(comparison)
    if comparison.verdict_kind == 'host_speed':
        from ..compare import host_speed_line

        reason = host_speed_line(comparison)
    reason = host_adjusted_line(comparison) or reason
    if reason:
        lines.append(f"Verdict: {head.upper()}")
        lines.append(f"  {reason}")
        if measurement:
            lines.append(f"  Not a verdict, for reference only: {measurement}")
    else:
        verdict_line = f"Verdict: {head.upper()}"
        if measurement:
            verdict_line += f"  ({measurement})"
        lines.append(verdict_line)
    lines.extend(
        f"  {said}"
        for said in (reused_line(comparison), rekeyed_line(comparison), shift_share_line(comparison))
        if said
    )
    lines.extend(f"  By element: {one}" for one in by_elements)
    return lines


def format_compare_text(comparison) -> str:
    """Format a ComparisonResult (UX-01) as human-readable text. Takes
    the dataclass directly (not AnalysisResult) - this is a genuinely
    different report shape (two runs, deltas, a verdict), not a slice of
    one AnalysisResult like every other format_* function here."""
    b = comparison.baseline_metrics
    c = comparison.candidate_metrics
    d = comparison.deltas

    lines = ["=" * 60, "Run Comparison", "=" * 60]
    lines.append(f"Baseline:  {comparison.baseline_run_id or '(no run identity)'}")
    baseline_instance = getattr(comparison, 'baseline_run_instance', None) or {}
    if baseline_instance:
        lines.append(f"           {_format_instance(baseline_instance)}")
    # UX-851: always printed, even when the instance line above is not -
    # a header that names one side's jobserver mode and stays silent on
    # the other would read as "this one had none to say", not "off".
    lines.append(f"           {_format_jobserver_mode(baseline_instance)}")
    lines.append(f"Candidate: {comparison.candidate_run_id or '(no run identity)'}")
    candidate_instance = getattr(comparison, 'candidate_run_instance', None) or {}
    if candidate_instance:
        lines.append(f"           {_format_instance(candidate_instance)}")
    lines.append(f"           {_format_jobserver_mode(candidate_instance)}")
    lines.append("")

    from ..compare import total_unjudged_line

    lines.extend(_format_verdict(comparison))
    # UX-59: a gate that fires must state the band it fired against, or
    # it cannot be argued with.
    band = comparison.baseline_band
    if band:
        width = (
            "widened to the fixed 1% rule"
            if band.get('widened_to_fixed_pct')
            else (
                f"median {_fmt_us(band['median_us'])} +/- {band['k']:g}x{_fmt_us(band['scaled_mad_us'])} (scaled MAD)"
            )
        )
        lines.append(
            f"  Judged against a noise band from baseline {plural(band['n'], 'run')}: "
            f"{_fmt_us(band['low_us'])} .. {_fmt_us(band['high_us'])} - {width}"
        )
    # UX-593: and why that verdict, before the elements it is about.
    if not total_unjudged_line(comparison) or comparison.failed_runs:
        lines.extend(_format_verdict_chain(comparison))
    # UX-221: which elements the verdict is about. Directly under it,
    # because "this got slower" and "this got slower because core.bst
    # tripled" are one line to a reader who only ever sees the first.
    lines.extend(_format_element_deltas(comparison))
    # UX-79: what this change added, and how much of it landed on the
    # chain. Said next to the verdict, because "the build got slower" and
    # "the build got slower *because you serialized the new work*" are
    # the same line to a reader who only sees the first.
    marginal = getattr(comparison, 'marginal_efficiency', None)
    if marginal:
        added = ", ".join(marginal['added_elements'][:4])
        more = f" (+{len(marginal['added_elements']) - 4} more)" if len(marginal['added_elements']) > 4 else ""
        lines.append(
            f"  New this change: {added}{more} - "
            f"{qty.duration(marginal['added_work_us'])} of work added, "
            f"{qty.duration(marginal['added_critical_path_us'])} of it on the critical "
            f"path (stretch {marginal['stretch']:.2f})"
        )
        if marginal['on_critical_path']:
            lines.append("    on the path: " + ", ".join(marginal['on_critical_path'][:4]))

    # UX-92: what the cache did between these two runs. Placed after the
    # marginal block because both answer "what did this change cost",
    # and the cache answer is the one nothing in the tool could give
    # before: every other signal describes the work the build did, so a
    # change that quintuples the work while running efficiently reads as
    # fine everywhere else.
    churn = getattr(comparison, 'cache_churn', None)
    if churn and churn.get('applicable') is False:
        # UX-93: silence would be indistinguishable from an all-clear.
        # One line, and it names the precondition rather than the
        # finding it declined to make.
        lines.append(f"  Cache churn not assessed: {churn['explanation']}")
    elif churn:
        if churn.get('rebuilt_in_both_count'):
            named = ", ".join(churn['rebuilt_in_both_elements'][:4])
            more = f" (+{churn['rebuilt_in_both_count'] - 4} more)" if churn['rebuilt_in_both_count'] > 4 else ""
            lines.append(
                f"  Cache retention: {plural(churn['rebuilt_in_both_count'], 'element')} "
                f"rebuilt in BOTH runs with the same cache key, costing "
                f"{qty.duration(churn['rebuilt_in_both_us'])} here - {named}{more}. The "
                f"artifact is not surviving between runs (deliberate cut, eviction, "
                f"or a remote that is not serving it): a question about the cache, "
                f"not about the project"
            )
        if churn.get('churned_count'):
            named = ", ".join(churn['churned_elements'][:4])
            more = f" (+{churn['churned_count'] - 4} more)" if churn['churned_count'] > 4 else ""
            lines.append(
                f"  Cache churn: {plural(churn['churned_count'], 'element')} rebuilt with an "
                f"unchanged cache key, costing "
                f"{qty.duration(churn['wasted_rebuild_us'])} - {named}{more}. Nothing "
                f"they depend on changed, so that time bought nothing"
            )
        lines.extend(_format_invalidation_roots(churn))
        extra = len(churn.get('invalidation_roots') or []) - _INVALIDATION_ROOTS_SHOWN
        if extra > 0:
            lines.append(f"    (+{plural(extra, 'more independent invalidation root')}, see --format json)")

    # UX-104: did this change make the build need more memory? Placed
    # with the other "what did this change cost" answers.
    memory_delta = getattr(comparison, 'memory_envelope_delta', None) or {}
    if memory_delta:
        share = memory_delta.get('delta_share')
        lines.append(
            f"  Memory envelope {memory_envelope_direction(memory_delta['delta_bytes'])}: "
            f"{memory_delta['baseline_envelope_bytes'] / GIB:.1f} GB -> "
            f"{memory_delta['candidate_envelope_bytes'] / GIB:.1f} GB "
            f"({memory_delta['delta_bytes'] / GIB:+.1f} GB"
            + (f", {share * 100:+.0f}%" if share is not None else "")
            + f") against {memory_delta['host_memory_bytes'] / GIB:.1f} GB of RAM"
            + ("" if memory_delta['candidate_fits'] else " - the candidate does NOT fit")
            + (f" - {memory_delta['recorded_differently']}" if memory_delta.get('recorded_differently') else "")
        )

    # UX-81: a band that could not be built used to be silent, so a
    # pipeline that asked for one got the fixed rule it was trying to
    # replace and no way to know. Name the shortfall and what closes it.
    shortfall = getattr(comparison, 'baseline_band_shortfall', None)
    left_out = getattr(comparison, 'baseline_band_skipped_for_reuse', 0)
    if shortfall and left_out:
        lines.append(
            f"  No noise band: baseline {plural(shortfall['supplied'], 'run')} usable, {shortfall['required']} required"
        )
    elif shortfall:
        lines.append(
            f"  No noise band: baseline {plural(shortfall['supplied'], 'run')} supplied, "
            f"{shortfall['required']} required - "
            f"{shortfall['required'] - shortfall['supplied']} more of the same shape "
            f"would replace the fixed 1% significance rule used here"
        )
    if over := passed_over((getattr(comparison, 'baseline_band_passed_over', None) or {}).get('by_reason') or {}):
        lines.append(f"  Noise band: {over}")
    if left_out:
        lines.append(
            f"  {plural(left_out, 'baseline run')} left out of the noise band: they, the baseline and the candidate did not all take the same stored output"
        )
    if comparison.low_confidence:
        lines.append(f"  Caveat: {low_confidence_sentence(comparison)} - treat this comparison with caution.")
    if comparison.comparability_warning:
        lines.append(f"  Warning: {comparison.comparability_warning}")
        # UX-326: gated on `mismatches`, not on the warning. The comment
        # that used to sit here said "reaching this text at all means
        # `--allow-mismatch` was passed", and that was true of the
        # *refusal* and never of this string: `comparability_warning`
        # also accumulates the cross-host caveat (`UX-186`) and the
        # producer note (`UX-249`), neither of which is a mismatch and
        # neither of which needs a flag. So `bga compare @prev @last`
        # with no flags at all printed a sentence asserting one.
        #
        # `mismatches` is the right condition and is checkable: `bga
        # compare` refuses outright when `mismatches` is non-empty and
        # the flag was not given (`cli.py`), so a comparison that is
        # being printed *with* mismatches is one where it was.
        if comparison.mismatches:
            lines.append("  (--allow-mismatch was given; treat every figure below with real skepticism)")
        else:
            lines.append("  (a caveat, not a refusal - no flag was needed and the figures below still compare)")
    lines.append("")

    lines.append("Certified Floors:")
    floor_labels = [
        ('total_duration_us', 'Total Duration'),
        ('t_infinity_observed', 'T∞ (observed)'),
        ('lb', 'LB'),
        ('certified_headroom', 'Certified Headroom'),
        ('t_c', 'T_C (replay)'),
    ]
    for key, label in floor_labels:
        if b.get(key) is None and c.get(key) is None:
            continue
        lines.append(
            f"  {label:20s} {_fmt_us(b.get(key)):>10s} -> {_fmt_us(c.get(key)):>10s}   ({_fmt_signed_us(d.get(key))})"
        )
    if b.get('efficiency_score') is not None or c.get('efficiency_score') is not None:
        be = b.get('efficiency_score')
        ce = c.get('efficiency_score')
        de = d.get('efficiency_score')
        be_s = f"{be:.2f}" if be is not None else "n/a"
        ce_s = f"{ce:.2f}" if ce is not None else "n/a"
        de_s = f"{'+' if de is not None and de >= 0 else ''}{de:.2f}" if de is not None else "n/a"
        lines.append(f"  {'Efficiency Score':20s} {be_s:>10s} -> {ce_s:>10s}   ({de_s})")
    # UX-27: shown as a percentage, and shown right below Efficiency
    # Score deliberately - on a real optimization the two move in
    # opposite directions, and seeing that side by side is the whole
    # point of publishing a second signal.
    if b.get('occupancy_share') is not None or c.get('occupancy_share') is not None:
        bo = b.get('occupancy_share')
        co = c.get('occupancy_share')
        do = d.get('occupancy_share')
        bo_s = f"{bo * 100:.1f}%" if bo is not None else "n/a"
        co_s = f"{co * 100:.1f}%" if co is not None else "n/a"
        do_s = "n/a"
        if do is not None:
            do_s = f"{'+' if do >= 0 else ''}{do * 100:.1f}pp"
        lines.append(f"  {'Dispatch Occupancy':20s} {bo_s:>10s} -> {co_s:>10s}   ({do_s})")
    lines.append("")

    lines.append("Confidence:")
    bc = comparison.baseline_confidence
    cc = comparison.candidate_confidence
    lines.append(f"  Baseline:  {f'{bc:.2f} ({_confidence_band(bc)})' if bc is not None else 'n/a'}")
    lines.append(f"  Candidate: {f'{cc:.2f} ({_confidence_band(cc)})' if cc is not None else 'n/a'}")
    lines.append("")

    if comparison.attribution_deltas:
        lines.append("Attribution Deltas:")
        for category, entry in comparison.attribution_deltas.items():
            # UX-121: the same label path `analyze` uses. This rendered
            # the raw field name - `Execution On Chain Us` beside a value
            # in seconds - on the one surface a CI reviewer reads most,
            # through UX-111's whole audit, because the guard test
            # asserted the helper rather than any rendered output.
            label = _attribution_label(category)
            # UX-341: the payload carries 0..1; the terminal keeps
            # showing percentage points, which is what a reader of a
            # comparison reads. The unit lives in the document, the
            # presentation lives here.
            b_share, c_share = entry['baseline_share'], entry['candidate_share']
            b_pct = f"{b_share * 100:.1f}%" if b_share is not None else "n/a"
            c_pct = f"{c_share * 100:.1f}%" if c_share is not None else "n/a"
            delta = entry['delta_share']
            delta_pp = None if delta is None else delta * 100
            delta_pp_s = (
                f"{'+' if delta_pp is not None and delta_pp >= 0 else ''}{delta_pp:.1f}pp"
                if delta_pp is not None
                else "n/a"
            )
            lines.append(
                f"  {label:25s} {_fmt_us(entry['baseline_us']):>8s} ({b_pct:>6s}) -> "
                f"{_fmt_us(entry['candidate_us']):>8s} ({c_pct:>6s})   {_fmt_signed_us(entry['delta_us'])} ({delta_pp_s})"
            )
        lines.append("")

    lines.append("=" * 60)
    return "\n".join(lines)
