"""UX-115: the artifact a reviewer actually reads.

`docs/design/directions.md` has carried a sketch of "what a good CI
comment should look like" since round 1. Every ingredient it names now
exists and is verified — the band verdict (`UX-59`/`UX-96`), both
whole-build gates (`UX-39`), the marginal gate and the new/changed
element diff (`UX-79`), cache churn (`UX-92`/`UX-93`), the run instance
(`UX-95`), never-read dependency edges from Plane 2 (`UX-46`). What did
not exist is the last inch: a CI owner got exit codes and a JSON blob,
and the sketch stayed a sketch.

The distinction this module is built on: **a gate that fails with a wall
of JSON gets its threshold loosened; a gate that fails by naming the
element gets the element fixed.**

Render-only, and strictly so. Every number here is read from a `ComparisonResult`
that was already computed, and every verdict is taken from the same predicate `bga
compare`'s exit code calls — never recomputed from a threshold spelled out a second
time. If this file and the exit code ever disagree, that is a bug in this file.
"""

from typing import Optional

from .. import by_element, reused
from ..compare import (
    DEFAULT_MAX_ADDITION_STRETCH,
    as_slow_before_line,
    built_apart,
    efficiency_below_floor,
    efficiency_regression_exceeds_threshold,
    efficiency_unread,
    gate_passed_by_shift,
    gate_rule_line,
    gate_stop,
    regression_gate_failed,
    reuse_hides_line,
    total_place,
    total_unjudged_line,
)
from ..counted import passed_over
from ..plural import plural
from ._shared import low_confidence_sentence

# The handle a CI job greps for to decide between editing its existing
# comment and posting a new one. Stable across versions by contract: a
# marker that moved would orphan every comment already posted, and the
# pipeline would start appending instead of updating.
MARKER = "<!-- bga-ci-comment -->"

# How many added elements the table lists before collapsing the rest into
# a count. A comment is read in a PR sidebar, and a 200-row table is a
# scroll, not a finding.
_MAX_ROWS = 8


def _s(value_us: Optional[float]) -> str:
    if value_us is None:
        return "n/a"
    return f"{value_us / 1e6:.1f}s"


def _signed_s(value_us: Optional[float]) -> str:
    if value_us is None:
        return "n/a"
    return f"{'+' if value_us >= 0 else '-'}{abs(value_us) / 1e6:.1f}s"


def _pct_points(delta: Optional[float]) -> str:
    if delta is None:
        return "n/a"
    return f"{'+' if delta >= 0 else '-'}{abs(delta) * 100:.1f}pp"


#: `UX-3560`: what a gate's row says where `gate_stop` lets no gate read the pair, by its reason.
_STOPPED = {
    'failed-build': ('refused', "a run did not complete, so there is nothing to compare — exit 6"),
    'cross-host': ('refused', "the two runs are from different hosts and `--allow-cross-host` was not passed — exit 6"),
    'build-class': ('refused', "the two runs declare different build classes and `--blend` was not passed — exit 6"),
}


_ELEMENT_GATE = 'Element times'


def _stop(comparison, args) -> Optional[str]:
    return gate_stop(
        comparison,
        allow_cross_host=getattr(args, 'allow_cross_host', False),
        blend=getattr(args, 'blend', False),
    )


def _gate_rows(comparison, args) -> list[dict]:
    """Each gate's row; one that was asked for and that the exit code does not reach says so instead of a verdict."""
    rows = _judged_rows(comparison, args)
    stop = _stop(comparison, args)
    if stop in ('low-confidence', 'baseline-confidence'):
        failing = getattr(args, 'fail_on_low_confidence', False)
        why = f"low confidence: {low_confidence_sentence(comparison)}"
        why += " and `--fail-on-low-confidence` was passed" if failing else " — not a pass, the gate fails open"
        said = ('FAIL' if failing else 'not applied', why)
    elif stop:
        said = _STOPPED[stop]
    else:
        return rows
    # `UX-4341`: the element row keeps its own answer where the elements are what is still read.
    kept = _ELEMENT_GATE if stop == 'baseline-confidence' else None
    return [
        row if row['status'] == 'not requested' or row['gate'] == kept else {**row, 'status': said[0], 'why': said[1]}
        for row in rows
    ]


def _judged_rows(comparison, args) -> list[dict]:
    """`_rows_read`, and beside each pass what the gate could not judge (`UX-3622`)."""
    unjudged = reused.alone_unjudged(getattr(comparison, 'reused_alone', None))
    return [
        {**row, 'why': f"{row['why']}; {unjudged}"} if unjudged and row['status'] == 'pass' else row
        for row in _rows_read(comparison, args)
    ]


def _rows_read(comparison, args) -> list[dict]:
    """One row per gate, in the order `_compare_exit_code` evaluates them.

    A gate the invocation did not ask for is reported as **not
    requested** rather than omitted, and a gate that could not run as
    **not applied**. Neither is a pass, and a comment that quietly showed
    only the gates that fired would read as a clean bill of health from a
    pipeline that checked nothing — the exact failure `UX-87` recorded
    against the efficiency gate itself.
    """
    rows: list[dict] = []

    marginal_on = getattr(args, 'fail_on_inefficient_additions', False)
    marginal = getattr(comparison, 'marginal_efficiency', None)
    limit = getattr(args, 'max_addition_stretch', None) or DEFAULT_MAX_ADDITION_STRETCH
    if not marginal_on:
        rows.append(
            {
                'gate': 'Marginal efficiency',
                'status': 'not requested',
                'why': '`--fail-on-inefficient-additions` not passed',
            }
        )
    elif marginal is None:
        rows.append(
            {
                'gate': 'Marginal efficiency',
                'status': 'not applied',
                'why': 'this change added no elements with measured work, so there is '
                'nothing to judge — an empty check, not a pass',
            }
        )
    elif marginal['stretch'] > limit:
        rows.append(
            {
                'gate': 'Marginal efficiency',
                'status': 'FAIL',
                'why': f"{_s(marginal['added_critical_path_us'])} of the "
                f"{_s(marginal['added_work_us'])} this change added landed on the "
                f"critical path (stretch {marginal['stretch']:.2f} > {limit:.2f})",
            }
        )
    else:
        rows.append(
            {
                'gate': 'Marginal efficiency',
                'status': 'pass',
                'why': f"{_s(marginal['added_work_us'])} added, "
                f"{_s(marginal['added_critical_path_us'])} of it on the critical "
                f"path (stretch {marginal['stretch']:.2f} ≤ {limit:.2f})",
            }
        )

    signal = getattr(comparison, 'efficiency_gate_signal', None) or {}
    drop_on = getattr(args, 'fail_on_efficiency_regression', False)
    floor_on = getattr(args, 'min_efficiency', None) is not None
    if not drop_on and not floor_on:
        rows.append(
            {
                'gate': 'Whole-build efficiency',
                'status': 'not requested',
                'why': 'neither `--fail-on-efficiency-regression` nor `--min-efficiency` passed',
            }
        )
    elif signal.get('gates_not_applied') and not efficiency_below_floor(
        comparison, getattr(args, 'min_efficiency', None)
    ):
        rows.append(
            {
                'gate': 'Whole-build efficiency',
                'status': 'not applied',
                'why': f"{efficiency_unread(signal)}, so there is nothing to gate on — an unevaluated check, not a pass",
            }
        )
    else:
        floor = getattr(args, 'min_efficiency', None)
        below = floor_on and efficiency_below_floor(comparison, floor)
        dropped = drop_on and efficiency_regression_exceeds_threshold(comparison)
        occupancy = (comparison.candidate_metrics or {}).get('occupancy_share')
        delta = (comparison.deltas or {}).get('occupancy_share')
        if below:
            rows.append(
                {
                    'gate': 'Whole-build efficiency',
                    'status': 'FAIL',
                    'why': f"occupancy {occupancy:.0%} is below the {floor:.0%} floor",
                }
            )
        elif dropped:
            rows.append(
                {
                    'gate': 'Whole-build efficiency',
                    'status': 'FAIL',
                    'why': f"occupancy fell {_pct_points(delta)} to {occupancy:.0%}",
                }
            )
        else:
            rows.append(
                {
                    'gate': 'Whole-build efficiency',
                    'status': 'pass',
                    'why': f"occupancy {occupancy:.0%} ({_pct_points(delta)})",
                }
            )

    return rows + _time_rows(comparison, args)


def _time_rows(comparison, args) -> list[dict]:
    """The rows of `--fail-on-regression`: the elements' where they were asked for, and the total's."""
    rows: list[dict] = []
    regression_on = getattr(args, 'fail_on_regression', False)
    history = getattr(comparison, 'element_history', None)
    if history:
        rows.append(_element_row(history, regression_on))
    if regression_on and (unjudged := total_unjudged_line(comparison)):
        rows.append({'gate': 'Wall-clock regression', 'status': 'not applied', 'why': unjudged})
    elif not regression_on:
        rows.append(
            {'gate': 'Wall-clock regression', 'status': 'not requested', 'why': '`--fail-on-regression` not passed'}
        )
    else:
        threshold = getattr(args, 'regression_threshold', None)
        against_band = bool(getattr(args, 'band_from_class', None))
        failed = regression_gate_failed(comparison, threshold, against_band=against_band)
        # `UX-3424`: a total over the limit that passes is not within it.
        excused = gate_passed_by_shift(comparison, threshold, against_band=against_band)
        hidden = "" if failed else reuse_hides_line(comparison, threshold, against_band)
        baseline_total, _, delta = reused.of(comparison)
        pct = (delta / baseline_total * 100) if (baseline_total and delta is not None) else None
        # The band itself is stated once, above the table. Repeating it
        # here would cost a row and say nothing new; what belongs in the
        # cell is which side of it this build landed on.
        rows.append(
            {
                'gate': 'Wall-clock regression',
                'status': 'FAIL' if failed else 'pass',
                'why': (f"{_signed_s(delta)}" + (f" ({pct:+.1f}%)" if pct is not None else ""))
                + (
                    " — outside "
                    if failed
                    else " — the total alone is outside "
                    if excused
                    else f" — {total_place(comparison, against_band)} "
                )
                + _band_name(comparison)
                + (f"; {hidden}" if hidden else "")
                + (f"; {again}" if failed and (again := as_slow_before_line(comparison, against_band)) else "")
                + (f"; {rule}" if (rule := gate_rule_line(comparison, failed)) else ""),
            }
        )
    return rows


def _element_row(history: dict, regression_on: bool) -> dict:
    """`UX-4143`: the row of `--elements-from-class`, off the block that the exit code reads."""
    if not regression_on:
        status = 'not requested'
    elif history['withheld']:
        status = 'not applied'
    else:
        status = 'FAIL' if by_element.failed(history) else 'pass'
    if not regression_on:
        why = '`--fail-on-regression` not passed'
    else:
        why = by_element.why_not(history) if history['withheld'] else by_element.gate_line(history)
    return {'gate': _ELEMENT_GATE, 'status': status, 'why': why}


def _by_element_block(comparison) -> list[str]:
    """`UX-4143`: what the elements say, first, where the total is not of the same work as the baseline's."""
    history = comparison.element_history
    baseline_total, candidate_total, _ = reused.of(comparison)
    why = by_element.why_not(history) if history['withheld'] else by_element.line(history)
    lines = [f"**{by_element.headline(history)}** — {why}", ""]
    said = f"Wall-clock {_s(candidate_total)}, baseline {_s(baseline_total)}"
    return [*lines, f"{said}. The total is not judged: {total_unjudged_line(comparison)}.", ""]


def _band_name(comparison) -> str:
    band = comparison.baseline_band
    if not band or band.get('widened_to_fixed_pct'):
        return "the fixed 1% rule"
    return f"the band from baseline {plural(band['n'], 'run')}"


def _band_reason(comparison) -> str:
    band = comparison.baseline_band
    if not band:
        shortfall = getattr(comparison, 'baseline_band_shortfall', None)
        if shortfall:
            had = 'usable' if getattr(comparison, 'baseline_band_skipped_for_reuse', 0) else 'supplied'
            return (
                f"judged against the fixed 1% rule — "
                f"baseline {plural(shortfall['supplied'], 'run')} {had}, "
                f"{shortfall['required']} required for a measured band"
            )
        return "judged against the fixed 1% rule (no baseline set supplied)"
    if band.get('widened_to_fixed_pct'):
        return (
            f"band from baseline {plural(band['n'], 'run')}, widened to the fixed 1% "
            f"rule: {_s(band['low_us'])} .. {_s(band['high_us'])}" + _band_members(comparison)
        )
    return (
        f"band from baseline {plural(band['n'], 'run')}: {_s(band['low_us'])} .. "
        f"{_s(band['high_us'])} (median ±{band['k']:g}× scaled MAD)" + _band_members(comparison)
    )


def _history_members(history: dict) -> str:
    """Which builds the elements' times were read from, as `_band_members` says it of a band."""
    if not history['builds']:
        return ""
    left_out = history['builds_left_out']
    return (
        f"The elements' times are from {plural(len(history['builds']), 'earlier build')} of the class, on any machine: "
        + ", ".join(f"`{run}`" for run in history['builds'])
        + (f"; {left_out} left out, with other settings, other stored output or no readable trace" if left_out else "")
    )


def _band_members(comparison) -> str:
    """`UX-899`: which runs the band was computed from.

    A reviewer reads the comment to decide whether to believe a seconds
    claim, and "band from 10 runs" does not say *which* ten - a window
    that reached back across a toolchain bump is the failure the number
    cannot show by itself. Named, so the selection is auditable from the
    comment alone. Empty when no baseline set was supplied - there is
    then no selection to audit, and the fixed-rule sentence above says so.
    """
    sources = getattr(comparison, 'baseline_band_sources', None) or []
    if not sources:
        return ""
    names = ", ".join(f"`{source['run']}`" for source in sources)
    return f" — from {names}"


def _band_selection(comparison) -> str:
    """Where `--band-from-class` read its members and how many it skipped for host, off `compare/v2` (`UX-1298`)."""
    text = ""
    origin = getattr(comparison, 'baseline_band_origin', None) or {}
    if origin.get('kind') == 'bundles':
        text += f" — read from the bundles under `{origin['path']}`"
    skipped = (getattr(comparison, 'baseline_band_skipped_for_host', None) or {}).get('count') or 0
    if skipped:
        text += f" — {plural(skipped, 'run')} of this class skipped, measured on another host"
    if over := passed_over((getattr(comparison, 'baseline_band_passed_over', None) or {}).get('by_reason') or {}):
        text += f" — {over}"
    if left_out := getattr(comparison, 'baseline_band_skipped_for_reuse', 0):
        text += f" — {plural(left_out, 'baseline run')} left out: they, the baseline and the candidate did not all take the same stored output"
    return text


def _never_read_by_element(native_report: Optional[dict]) -> Optional[dict]:
    """`{element: [dependency, ...]}` from Plane 2's declared-vs-used.

    `None` — not the empty dict — when there is no Plane 2 data, because
    "nothing was staged and never read" and "nobody looked" are different
    claims and the table must render them differently.
    """
    if not native_report:
        return None
    declared = native_report.get('declared_vs_used') or {}
    if not declared.get('available'):
        return None
    by_element: dict = {}
    for entry in declared.get('unused_candidates') or []:
        by_element.setdefault(entry['element'], []).append(entry['dependency'])
    return by_element


def _element_table(comparison, never_read: Optional[dict]) -> list[str]:
    diff = comparison.element_diff or {}
    added = diff.get('new') or []
    # `UX-4380`: the path of a pair that built different elements follows what was built.
    apart = built_apart(comparison) or bool(getattr(comparison, 'reused', None))
    moved = [] if apart else diff.get('moved_onto_critical_path') or []
    aside = (
        "The two runs did not build the same elements, so the critical paths are not compared"
        if apart
        else "None moved onto the critical path"
    )
    if not added and not moved:
        return [f"**Elements** — none was added to the project since the baseline. {aside}."]

    lines = [f"**Elements added{' or moved' if moved else ''} since the baseline**", ""]
    header = "| Element | Duration | Critical path |"
    divider = "| --- | ---: | --- |"
    if never_read is not None:
        header += " Declared, never read |"
        divider += " --- |"
    lines += [header, divider]

    rows = [
        (
            e['element_uid'],
            e['duration_us'],
            'yes — new on the path' if e['on_critical_path'] else 'no — absorbed by existing parallelism',
            'new',
        )
        for e in added
    ] + [(e['element_uid'], e['duration_us'], 'yes — moved onto the path', 'moved') for e in moved]
    for uid, duration_us, path, _kind in rows[:_MAX_ROWS]:
        row = f"| `{uid}` | {_s(duration_us)} | {path} |"
        if never_read is not None:
            deps = never_read.get(uid) or []
            row += f" {', '.join(f'`{d}`' for d in deps) if deps else '—'} |"
        lines.append(row)
    if len(rows) > _MAX_ROWS:
        lines.append(f"| … {len(rows) - _MAX_ROWS} more | | |" + (" |" if never_read is not None else ""))

    lines.append("")
    if never_read is None:
        lines.append(
            "_No column for dependencies that are declared and never read: this comparison was given no record of the files that the "
            "candidate opened._"
        )
    return lines


def _why_block(comparison) -> list[str]:
    """UX-229: the candidate run's diagnosis, with the chain behind it.

    The comment states verdicts; a reviewer's first question is *why do
    you say that*, and until this the answer lived in another command's
    output. Cited, not re-derived: every line here is a field of the
    published `candidate_diagnosis.provenance` record, which the
    terminal and the page render from too - so three surfaces cannot
    explain one claim three ways.

    Folded into a `<details>` because a comment is read in a sidebar
    and the reviewer who believes the verdict should not scroll past
    the reason they did not ask for.
    """
    diagnosis = getattr(comparison, 'candidate_diagnosis', None) or {}
    record = diagnosis.get('provenance') or {}
    rule = record.get('rule') or {}
    if not rule.get('sentence'):
        return []
    lines = ["<details><summary>Why the candidate looks like this</summary>", ""]
    lines.append(rule['sentence'])
    lines.append("")
    if rule.get("name"):
        lines.append(f"Rule `{rule['name']}` = `{rule['threshold']}` ({rule.get('module', '')}).")
        lines.append("")
    refs = [entry for entry in (record.get("evidence") or []) if entry.get("resolved")]
    if refs:
        lines += ["| Field | Value |", "| --- | --- |"]
        for entry in refs:
            lines.append(f"| `{entry['path']}` | {entry['value']} |")
        lines.append("")
        lines.append(
            f"<sub>Paths are into the candidate run's "
            f"`{record.get('document', 'analyze/v1')}`; "
            f"`bga analyze RUN --explain` prints the same chain.</sub>"
        )
        lines.append("")
    lines += ["</details>", ""]
    return lines


def _verdict_why_block(comparison) -> list[str]:
    """UX-593: the chain behind the **verdict**, beside the one behind
    the candidate.

    `_why_block` above cites `candidate_diagnosis.provenance` - why the
    candidate run looks the way it does. The line a contributor argues
    with is the one at the top of this comment, and it published no
    grounds at all: the baseline it was measured against, the band or
    rule it crossed, and which elements crossed it were three greps
    away in a document nobody opens to defend a red gate.

    Cited, not re-derived, and folded for `_why_block`'s reason.

    **One line of references, where `_why_block` uses a table.** The
    comment's total length is capped at 60 lines because folded material
    a reviewer opens is still material they read, and a second table put
    the large-addition case at 65. A row per reference is unbounded -
    the band adds three and the culprits five - so the refs render as
    one bounded line and the block costs ten lines whatever it cites.
    """
    from ..compare import verdict_provenance

    record = verdict_provenance(comparison)
    if not record:
        return []
    rule = record.get('rule') or {}
    lines = [
        f"<details><summary>Why the verdict is {(comparison.verdict_kind or '').upper()}</summary>",
        "",
        rule.get('sentence', ''),
        "",
    ]
    if rule.get('name'):
        lines += [
            f"Rule `{rule['name']}` = `{rule['threshold']}` "
            f"({rule.get('module', '')}). Paths are into this "
            f"comparison's own `{record.get('document', 'compare/v2')}`:",
            "",
        ]
    refs = [entry for entry in (record.get('evidence') or []) if entry.get('resolved')]
    if refs:
        lines += [" · ".join(f"`{entry['path']}` = {entry['value']}" for entry in refs), ""]
    lines += ["</details>", ""]
    return lines


def _cache_line(comparison) -> list[str]:
    churn = getattr(comparison, 'cache_churn', None) or {}
    if not churn.get('applicable'):
        # UX-93: not applicable is a reason, and the reason is the useful
        # half. Silence here would read as "the cache was fine".
        explanation = churn.get('explanation')
        if not explanation:
            return []
        return [f"**Cache** — churn not measured: {explanation}."]
    churned = churn.get('churned_count') or 0
    rebuilt = churn.get('rebuilt_in_both_count') or 0
    changed = churn.get('changed_keys') or 0
    said = [f"{plural(changed, 'element') if changed else 'no element'} changed cache key between the two runs"]
    if churned:
        wasted = churn.get('wasted_rebuild_us')
        said.append(
            f"{plural(churned, 'element')} rebuilt with an unchanged key that the baseline had cached"
            + (f", {_s(wasted)} that bought nothing" if wasted else "")
        )
    if rebuilt:
        said.append(
            f"{rebuilt} with an unchanged key rebuilt in both runs, which is the cache's retention, not this change"
        )
    return [f"**Cache** — {'; '.join(said)}."]


def _instance_stamp(comparison) -> str:
    """UX-95: which *runs* these numbers came from, not which identity.

    Two pushes produce two comments with identical identity hashes and
    different instants, and a reader who cannot tell them apart cannot
    tell a stale comment from a fresh one.
    """
    parts = []
    for label, key in (("baseline", 'baseline_run_instance'), ("candidate", 'candidate_run_instance')):
        instance = getattr(comparison, key, None) or {}
        started = instance.get('started_at')
        parts.append(f"{label} {started}" if started else f"{label} (no start time)")
    return " · ".join(parts)


def _total_block(comparison) -> list[str]:
    """The verdict on the total, the rule it was judged by, and what the machine and stored output had to do with it."""
    from ..compare import (
        different_work_reason,
        host_adjusted_line,
        host_speed_line,
        rekeyed_line,
        reused_line,
        shift_share_line,
    )

    baseline_total, candidate_total, delta_total = reused.of(comparison)
    pct = (delta_total / baseline_total * 100) if (baseline_total and delta_total is not None) else None
    headline = f"**{comparison.verdict.upper()}** — wall-clock {_s(baseline_total)} → {_s(candidate_total)}"
    if delta_total is not None:
        headline += f" ({_signed_s(delta_total)}"
        headline += f", {pct:+.1f}%)" if pct is not None else ")"
    lines = [headline, "", _band_reason(comparison) + _band_selection(comparison), ""]
    for said in (
        different_work_reason(comparison) if comparison.verdict_kind == 'different_work' else None,
        host_speed_line(comparison) if comparison.verdict_kind == 'host_speed' else None,
        reused_line(comparison),
        host_adjusted_line(comparison) or shift_share_line(comparison),
        rekeyed_line(comparison),
    ):
        lines += [f"{said}.", ""] if said else []
    return lines


def render_ci_comment(comparison, args, native_report: Optional[dict] = None) -> str:
    """The markdown a CI job posts. Deterministic given its inputs."""
    # The blank line after the marker is load-bearing, not cosmetic:
    # MD022 wants a heading surrounded by blank lines, and a CI owner who
    # pastes this comment into a document should not import a lint error.
    lines = [MARKER, "", "### Build efficiency", ""]

    history = getattr(comparison, 'element_history', None)
    unjudged = bool(total_unjudged_line(comparison)) and not comparison.failed_runs
    lines += _by_element_block(comparison) if unjudged else _total_block(comparison)
    if history:
        lines += [part for one in by_element.lines(history) for part in (f"{one}.", "")]
    if comparison.failed_runs:
        lines += [
            f"> **The {' and '.join(comparison.failed_runs)} run did not complete** — "
            "one or more elements ended in FAILURE, so no scheduling verdict below "
            "is meaningful for it.",
            "",
        ]
    if comparison.low_confidence:
        lines += [
            f"> Low confidence: {low_confidence_sentence(comparison)}, "
            + {
                None: "which the flags passed accept, so the gates apply.",
                'low-confidence': "so the gates fail open unless `--fail-on-low-confidence` was passed.",
                'baseline-confidence': "so only the elements are judged, by their own history; the other gates fail open "
                "unless `--fail-on-low-confidence` was passed.",
            }.get(_stop(comparison, args), "so no gate reads this pair."),
            "",
        ]

    lines += ["| Gate | Result | Why |", "| --- | --- | --- |"]
    for row in _gate_rows(comparison, args):
        lines.append(f"| {row['gate']} | {row['status']} | {row['why']} |")
    lines.append("")

    lines += _element_table(comparison, _never_read_by_element(native_report))
    lines.append("")
    lines += [] if unjudged else _verdict_why_block(comparison)
    lines += _why_block(comparison)
    if history and (members := _history_members(history)):
        lines += [f"{members}.", ""]
    lines += _cache_line(comparison)
    lines += ["", f"<sub>{_instance_stamp(comparison)}</sub>"]

    # A trailing blank line is what a `gh pr comment --body-file` writes
    # anyway; collapsing the doubles keeps the rendering stable whether or
    # not an optional block was present.
    out: list[str] = []
    for line in lines:
        if line == "" and out and out[-1] == "":
            continue
        out.append(line)
    return "\n".join(out).rstrip() + "\n"
