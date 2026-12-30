"""JSON report formatting (Part 32.4/37)."""

import json as _json
from typing import Optional

from .. import producer, provenance, schemas
from ..consistency import verdict_violations
from ..findings import compute_findings, compute_headline, compute_next_steps, finding_copy_text, reader_index
from ..ingest.models import AnalysisResult
from ..plane2 import binary_totals, drop_run_wide, run_wide_findings
from ._shared import (
    ATTRIBUTION_CATEGORY_HINTS_BY_KEY,
    GRAPH_SIGNAL_KEYS,
    STRUCTURAL_ALWAYS_PRESENT_KEYS,
    resolve_attribution_hint,
)

# `UX-344`: `structural.metrics` and `structural.summary` under their
# own names. At the top level `metrics` and `summary` would be two of
# the most generic keys in the document, and the page already draws a
# `summary` section - the run's own scalars - that a second one would
# have collided with.
_STRUCTURAL_RENAMES = {"metrics": "graph_metrics", "summary": "graph_summary"}

# UX-697: distinguishes "attribute absent" from "attribute present but
# None" for `occupancy_stats`, a legacy name no declared field carries.
_MISSING = object()


def _lift(data: dict, block: dict, renames: Optional[dict] = None) -> None:
    """`UX-344`: each named table of a namespace, as a key of its own.

    A collision is a programming error rather than a run-time
    possibility - two tables of one name in one document - so it is
    raised here rather than resolved by whichever block was lifted last.
    """
    for key, value in block.items():
        name = (renames or {}).get(key, key)
        if name in data:
            raise ValueError(f"lifting {key!r} would overwrite the document's {name!r}")
        data[name] = value


def _measure_shape(document: dict) -> tuple[int, int, str, int]:
    """`(leaves, deepest_depth, deepest_path, deeper_than_three)`.

    A container step counts a level, which is how `UX-344` measured the
    depth it was filed against - so `findings[].evidence.rows[]` puts
    its leaves at six and the numbers here are comparable with the ones
    in that item.
    """
    leaves = deeper = 0
    deepest_depth, deepest_path = 0, ""

    def walk(value, path, depth):
        nonlocal leaves, deeper, deepest_depth, deepest_path
        if isinstance(value, dict):
            for key, sub in value.items():
                walk(sub, path + [str(key)], depth + 1)
        elif isinstance(value, (list, tuple)):
            for sub in value:
                walk(sub, path + ["[]"], depth + 1)
        else:
            leaves += 1
            if depth > 3:
                deeper += 1
            if depth > deepest_depth:
                deepest_depth, deepest_path = depth, ".".join(path)

    walk(document, [], 0)
    return leaves, deepest_depth, deepest_path, deeper


#: This block's own leaves (five, all at depth two) plus the `schema`
#: stamp that `UX-190` puts on the front afterwards. Counted rather
#: than ignored: the numbers describe the document a consumer receives.
_SHAPE_OWN_LEAVES = 6


def document_shape(document: dict, adding: int = _SHAPE_OWN_LEAVES) -> dict:
    """How deep this document is, as a block that counts itself.

    `UX-344` had to measure the depth with a script against two
    fixtures to find out that 57% and 67% of their leaves were deeper
    than three. The document says so now - and it says it about the
    finished document, `adding` the leaves that arrive after the walk:
    this block's own five, at depth two, and the `schema` stamp. A
    consumer that re-measures gets these numbers back.
    """
    leaves, depth, path, deeper = _measure_shape(document)
    leaves += adding
    return {
        "leaves": leaves,
        "deepest_depth": depth,
        "deepest_path": path,
        "deeper_than_three": deeper,
        "deeper_than_three_share": (deeper / leaves) if leaves else 0.0,
    }


def _run_level(block, keys):
    """The scalars beside a `per_element` map, and its `note`.

    Kept separate from the rows because they answer a different
    question - "what did the whole run cost" against "which element
    cost it" - and `UX-346`'s door is the block's own sentence, which
    only exists at this level.
    """
    if not isinstance(block, dict) or not (block.get("available") or block.get("sandbox_daemons")):
        return None
    # UX-2440: the daemons are read with no process measured; no total is published then, never a 0.
    keys = keys if block.get("available") else ("sandbox_daemons",)
    out = {key: block[key] for key in keys if key in block}
    if isinstance(out.get("sandbox_daemons"), dict):  # UX-2440: its per-element half is on the join rows
        out["sandbox_daemons"] = {k: v for k, v in out["sandbox_daemons"].items() if k != "per_element"}
        if not block.get("available"):
            out["available"] = False
    if block.get("note"):
        out["note"] = block["note"]
    return out or None


def _wall_us(wall_s):
    return round(wall_s * 1_000_000) if isinstance(wall_s, (int, float)) else None


def _binary_rows(binary_cost):
    """Plane 2's per-element binary costs, as one flat table.

    `UX-370`: the Plane 2 report nests these - element, then two
    rankings, then a row - and projecting that shape verbatim broke
    four of this contract's own rules at once. Measured on
    `macro_micro`:

        deeper than three levels   0.626 of leaves, against a 0.58 bound
        one population, twice      `configure_phase.per_element` and
                                   `binary_cost`, the same 9 elements
        table width                `configure_phase[]` at 9 columns,
                                   against `PRESET_COLUMNS_MAX` of 8

    Four rules saying one thing: this document is flat, publishes each
    population once, and draws tables a reader can read. So the two
    rankings become one row per **(element, binary)** pair - which is
    also the shape the item asked for, "a table with a share column" -
    and `configure_phase.per_element` is dropped rather than published
    as a second copy of the element population. The per-element split
    stays in `plane2.json`, where `bga correlate` reads it.

    `wall_s` becomes `wall_us` on the way: Plane 2 publishes seconds
    and this vocabulary carries one time member, in microseconds
    (`UX-341`). Converting at the boundary is `bga/units.py`'s own
    rule; the alternative is a number the page renders from a guess.
    """
    rows = []
    for element, cost in sorted((binary_cost or {}).items()):
        if not isinstance(cost, dict) or not cost.get('available'):
            continue
        # UX-1183: every binary Plane 2 saw; a report without it keeps the two rankings.
        if cost.get('binaries'):
            measured = cost.get('measured_cpu_us') or 0
            rows.extend(
                {
                    'element': element,
                    'binary': entry.get('binary'),
                    'calls': entry.get('count'),
                    'cpu_us': entry.get('cpu_us'),
                    'cpu_share': (entry['cpu_us'] / measured if measured and entry.get('cpu_us') is not None else None),
                    'wall_us': _wall_us(entry.get('wall_s')),
                }
                for entry in cost['binaries']
            )
            continue
        calls = {entry.get('binary'): entry.get('count') for entry in cost.get('by_count') or []}
        seen = set()
        for entry in cost.get('by_cpu') or []:
            binary = entry.get('binary')
            seen.add(binary)
            wall_s = entry.get('wall_s')
            rows.append(
                {
                    'element': element,
                    'binary': binary,
                    'calls': entry.get('count', calls.get(binary)),
                    'cpu_us': entry.get('cpu_us'),
                    'cpu_share': entry.get('cpu_share'),
                    'wall_us': _wall_us(wall_s),
                }
            )
        # A binary ranked by count and not by CPU is a cheap one that
        # ran often - the process-storm shape, and the half of the
        # question a CPU ranking alone cannot answer.
        for binary, count in calls.items():
            if binary not in seen:
                rows.append(
                    {
                        'element': element,
                        'binary': binary,
                        'calls': count,
                        'cpu_us': None,
                        'cpu_share': None,
                        'wall_us': None,
                    }
                )
    return rows


# UX-695: `build_document` assembled the whole payload in one 365-line
# body; each function below is the one section it used to inline, kept
# in the order `_SECTIONS` walks. Every gate and comment is unmoved -
# only the boundary between sections is now a function call.


#: UX-3705: `section` of `--format json-brief`: the header, headline, readers, findings, floors, next steps, confidence and violations.
BRIEF = 'brief'


def _add_header(data, result, section, by_kind):
    data['run_id'] = result.run_id
    data['total_duration_us'] = result.total_duration_us
    # UX-190: which projection this is. `None` for the full report;
    # a section subcommand names its own restriction, so a consumer
    # can tell "this is `bga floors`" from "the field was removed".
    data['section'] = section
    # UX-95: which capture this is, beside which captures it is
    # comparable with. Additive, and omitted entirely when the run
    # directory recorded nothing to say - an empty object would invite a
    # consumer to render a blank line where there is no fact.
    if getattr(result, 'run_instance', None):
        data['run_instance'] = result.run_instance


def _add_findings(data, result, section, by_kind):
    # UX-75: the report's *conclusions*, not just its numbers. Every
    # other key here is raw measurement; a consumer that wanted to know
    # "is this build chain-bound", "which elements are worth fixing
    # first", "did the run finish" previously had to re-implement the
    # judgement - including four thresholds - out of
    # `bga/report/text.py`. This is the same list the text report
    # renders, so the two cannot disagree. Additive: no existing key
    # changes meaning or moves.
    if section not in (None, BRIEF):
        return
    findings = compute_findings(result)
    if findings:
        data['findings'] = findings
    # UX-207: what to fix first, and what it is worth. Decided in
    # `findings.py` beside the ratio it comes from, so the decision
    # panel reads a field instead of re-deriving a diagnosis the
    # pipeline already made. Passed the findings it references so
    # the ranking is read once.
    data['headline'] = compute_headline(result, findings)
    # `UX-372`: and who is served by what. Every finding already
    # declares its `reader`; this is the index over them, so a
    # consumer asking "what does this run say to the person who
    # owns the machines" has one lookup rather than a scan and a
    # severity ranking of its own. Only readers this run has
    # something for - a report with no capacity numbers offers no
    # capacity reader. After the headline because it defers to it.
    if findings:
        readers = reader_index(findings, data['headline'])
        if readers:
            data['readers'] = readers
    # UX-218: and what to run next, chosen by what this run
    # measured. Decided here for the same reason the diagnosis is:
    # a viewer that picked the next command from `chain_share`
    # would be a second decision-maker, and the terminal and CI
    # would give different advice from the page.
    data['next_steps'] = compute_next_steps(result, data['headline'])
    # UX-224: and the text each finding pastes as. Rendered here,
    # not in the page: the CI comment is Python and the viewer is
    # JavaScript, so the only honest way to have *one* renderer
    # across that boundary is to publish the string and have the
    # page copy it rather than word it.
    if section == BRIEF:
        data['findings'] = findings or []
        return
    for finding in findings or []:
        finding['copy_text'] = finding_copy_text(finding, result, data['next_steps'])


def _add_floors(data, result, section, by_kind):
    if section in (None, 'floors', 'replay', BRIEF):
        data['floors'] = result.floors


def _add_resource_blast(data, result, section, by_kind):
    # UX-171: the resource blast table, same rows the text report
    # renders. Absent - not empty - when the run carries no source
    # inventory or nothing is shared, for the same reason `run_instance`
    # is: an empty list invites a consumer to render "no shared sources"
    # where the truth is "not looked for".
    if section in (None, 'graph') and result.resource_blast:
        blast = result.resource_blast
        # UX-833: an unmapped custom source kind is published even with
        # no shared resource to blast - the whole point is naming it,
        # not waiting for a row to hang it on.
        if blast.get('rows') or blast.get('unmapped_source_kinds'):
            data['resource_blast'] = blast


def _add_by_junction(data, result, section, by_kind):
    # UX-1327: additive; absent, not empty, when no element is junctioned.
    if section in (None, 'graph') and getattr(result, 'by_junction', None):
        data['by_junction'] = result.by_junction


def _add_capacity_verdict(data, result, section, by_kind):
    # UX-35: the already-decided capacity verdict the hints above are
    # conditioned on - published so a consumer can see *why* a hint
    # said what it said, and so `checks_ran: false` is legible rather
    # than indistinguishable from a clean bill of health.
    if section is None and getattr(result, 'capacity_verdict', None):
        data['capacity_verdict'] = result.capacity_verdict


def _add_duration_resolution(data, result, section, by_kind):
    # `UX-740`: and which of this run's durations the grid published as
    # zero. Absent when none were, so "nothing was erased" and "the tool
    # does not check" stay distinguishable by presence.
    if section is None and getattr(result, 'duration_resolution', None):
        data['duration_resolution'] = result.duration_resolution


def _add_capacity_recommendation(data, result, section, by_kind):
    # UX-275: and what the capacity *should* be. Computed since UX-116,
    # rendered in full by the text report, and dropped here - so the
    # tool's answer to the question this backlog opened with (`UX-09`:
    # what should `--builders` and `--max-jobs` be, and which constraint
    # is the reason) was reachable only by a human reading a terminal,
    # and a CI job that wanted it had to parse prose.
    #
    # Absent rather than empty without `--plane2`, like `run_instance`:
    # the recommendation rests on measured cores-busy, and "not measured"
    # must not render as "no constraint".
    if section is None and getattr(result, 'capacity_recommendation', None):
        data['capacity_recommendation'] = result.capacity_recommendation


def _add_agent_sizing(data, result, section, by_kind):
    # UX-1254: published with one plane too - its absence sentence is the Plane 1-only answer.
    if section is None and getattr(result, 'agent_sizing', None):
        data['agent_sizing'] = result.agent_sizing


def _add_utilization_envelope(data, result, section, by_kind):
    # UX-676: the same question in cores. Published whenever the section
    # was computed at all, including when it computed to a named
    # absence - "this capture has no host CPU series" is the answer a
    # reader needs, and dropping it would leave them unable to tell it
    # from "the cores were fine". The two tables are omitted when empty,
    # which is a population saying it found nothing, not an absence.
    if section is None and getattr(result, 'utilization_envelope', None):
        data['utilization_envelope'] = result.utilization_envelope
        for name in ('underutilized_intervals', 'overcommitted_intervals'):
            rows = getattr(result, name, None)
            if rows:
                data[name] = rows
    if section is None and getattr(result, 'build_over_time', None):
        data['build_over_time'] = result.build_over_time


def _add_plane2_coverage(data, result, section, by_kind):
    # UX-202: Plane 2's own coverage of this build, when a Plane 2
    # report was in hand. Absent - not zeroed - without one, for the
    # reason `run_instance` is absent: "not looked at" and "looked at
    # and saw nothing" are different claims.
    if section is None and result.plane2_coverage:
        data['plane2_coverage'] = result.plane2_coverage


def _add_plane2_absence(data, result, section, by_kind):
    # UX-329: and *why* it is absent when it is. `plane2_coverage`
    # missing has meant three different things - not captured, captured
    # with its raw log dropped, captured and declined - and a reader
    # could tell them apart only by looking in the store themselves. The
    # sentence is the same one the page and the export print, from
    # `bga.plane2`, so the three cannot describe one absence differently.
    if section is None and getattr(result, 'plane2_absence', None):
        data['plane2_absence'] = result.plane2_absence


def _add_attribution(data, result, section, by_kind):
    if section is None and hasattr(result, 'attribution') and result.attribution:
        data['attribution'] = result.attribution
        # UX-04: additive sibling key, same category_us keys as
        # `attribution` itself - existing consumers of `attribution`'s
        # field names/values see no change.
        # UX-35: RESOURCE_WAIT's hint is conditioned on this run's own
        # capacity verdict - the static string tells a saturated host to
        # raise capacity, which is the opposite of the fix. Every other
        # category resolves to its unchanged static hint.
        capacity_verdict = getattr(result, 'capacity_verdict', None)
        data['attribution_hints'] = {
            key: resolve_attribution_hint(key, capacity_verdict, getattr(result, 'builder_pool_recommendation', None))
            for key in result.attribution
            if key in ATTRIBUTION_CATEGORY_HINTS_BY_KEY
        }


def _add_occupancy(data, result, section, by_kind):
    # occupancy field - check both occupancy (AnalysisResult field) and occupancy_stats (legacy name)
    if section is None:
        if hasattr(result, 'occupancy') and result.occupancy:
            data['occupancy'] = result.occupancy
        else:
            legacy_occupancy = getattr(result, 'occupancy_stats', _MISSING)
            if legacy_occupancy is not _MISSING:
                data['occupancy'] = legacy_occupancy


def _add_signals(data, result, section, by_kind):
    if section in (None, 'graph', 'diagnostics') and hasattr(result, 'signals') and result.signals:
        # Convert dataclasses to dicts for JSON serialization
        signals_data = {}
        for key, value in result.signals.items():
            if section == 'graph' and key not in GRAPH_SIGNAL_KEYS:
                continue
            if section == 'diagnostics' and key in GRAPH_SIGNAL_KEYS:
                continue
            if isinstance(value, list) and value:
                if hasattr(value[0], '__dict__'):
                    signals_data[key] = [v.__dict__ if hasattr(v, '__dict__') else v for v in value]
                else:
                    signals_data[key] = value
            elif hasattr(value, '__dict__'):
                signals_data[key] = value.__dict__
            else:
                signals_data[key] = value
        if signals_data:
            # `UX-344`: the element population first, because it comes
            # out of the block that is then lifted around it.
            elements = {key: signals_data.pop(key) for key in schemas.ELEMENT_POPULATION if key in signals_data}
            if elements:
                data['elements'] = elements
            _lift(data, signals_data)


def _add_structural(data, result, section, by_kind):
    if section in (None, 'graph') and hasattr(result, 'structural'):
        # `UX-724`: 0 rebuilt means no tasks to run structural analysis
        # over, so this returns `{}` - publish the declared-empty shape
        # `ANALYZE_FULL_KEYS` promises rather than dropping all seven.
        structural = result.structural or {key: {} for key in STRUCTURAL_ALWAYS_PRESENT_KEYS}
        _lift(data, structural, _STRUCTURAL_RENAMES)


def _add_utilisation(data, result, section, by_kind):
    if section in (None, 'utilisation') and hasattr(result, 'utilisation') and result.utilisation:
        data['utilisation'] = result.utilisation


def _add_confidence(data, result, section, by_kind):
    if section in (None, BRIEF) and hasattr(result, 'confidence') and result.confidence:
        data['confidence'] = result.confidence


def _add_violations(data, result, section, by_kind):
    if section in (None, BRIEF) and hasattr(result, 'violations'):
        # Always include, even when empty - an empty list means "checked,
        # none found", which is different from the key being absent.
        # UX-1253: plus the verdicts that contradict each other, a copy so
        # `result.violations` stays the analyzer's.
        data['violations'] = list(result.violations or []) + verdict_violations(result, data.get('headline'))


def _add_model(data, result, section, by_kind):
    if section is None and hasattr(result, 'model') and result.model:
        data['model'] = result.model


def _add_pipeline_overhead(data, result, section, by_kind):
    if section is None and hasattr(result, 'pipeline_overhead') and result.pipeline_overhead:
        data['pipeline_overhead'] = result.pipeline_overhead


def _add_timestamp_agreement(data, result, section, by_kind):
    # UX-110: the resolution of every duration in this report, from the
    # run's own two measurements of each task. Absent when the capture
    # carries only one - which is a different claim from "they agreed".
    if section is None and getattr(result, 'timestamp_agreement', None):
        data['timestamp_agreement'] = result.timestamp_agreement


def _add_element_kind_summary(data, result, section, by_kind):
    if (
        section in (None, 'graph')
        and by_kind
        and hasattr(result, 'element_kind_summary')
        and result.element_kind_summary
    ):
        data['element_kind_summary'] = result.element_kind_summary


def _add_plane2_join(data, result, section, by_kind):
    # UX-215: the two-plane join, in the report rather than only in a
    # second command. Computed by the same `correlate()` the
    # `correlate/v1` document comes from - one join, so `bga analyze
    # --plane2` and `bga correlate` cannot describe the same element
    # differently - and fed the finished analysis dict, which is why
    # this runs here rather than where the Plane 2 report is read.
    #
    # Absent without `--plane2`, for the reason `plane2_coverage` is
    # absent: there is no *join* with one plane, and the Plane 1 half
    # is already published in `signals`. "Not looked at" and "looked at
    # and saw nothing" are different claims.
    native_report = getattr(result, 'plane2_report', None)
    if not (section is None and native_report):
        return

    from bga.correlate import correlate as _correlate

    try:
        # `UX-407`: with the tasks and the run context, so the
        # restructuring finding carries its replay rather than a
        # null projection.
        joined = _correlate(
            data,
            native_report,
            tasks=getattr(result, 'normalized_tasks', None),
            run_context=getattr(result, 'run_context', None),
            dependencies=getattr(result, 'dependencies', None),
        )
    except Exception:  # pragma: no cover
        # A join that cannot be computed must not cost the reader
        # the analysis - `UX-83`'s rule for the Plane 2 path, and
        # the reason `--plane2` is a warning rather than a failure
        # everywhere else it appears.
        joined = None
    if joined:
        data['element_join'] = joined.get('elements') or []
        # UX-1366: a finding every traced element carries is the run-wide finding's, not each row's.
        drop_run_wide(data['element_join'], run_wide_findings((native_report or {}).get('per_element_parallelism')))
        data['element_join_coverage'] = joined.get('coverage') or {}
        # `UX-407`: **the synthesis, not only the crumbs.**
        #
        # `correlate` already computes the one paragraph that names
        # a whole restructuring - the never-read edges, the elements
        # they chain, and a replay of this run without them - and
        # publishes it as `restructuring` in `correlate/v2`. The
        # page renders `analyze/v5` and embeds no other document, so
        # the largest single saving the analysis computes reached a
        # terminal and nothing else: on the round-64 walk, 12.9s
        # against a 6.0s headline card.
        #
        # The page carried the per-element crumbs
        # (`unused_dependencies`, "opened no file staged by 3
        # declared build dependencies"), so a reader had to open
        # seven element folds and re-do the aggregation the tool had
        # already done, projection and all. `UX-82` asked for this
        # finding rounds ago; it existed and never left the
        # terminal.
        #
        # An addition, so no version bump (`UX-190`) - and the same
        # join that already runs here, so no second computation.
        restructuring = joined.get('restructuring')
        if restructuring:
            data['restructuring'] = restructuring
    # `UX-370`: what the build spent its time *running*, which
    # Plane 2 measures and nothing carried out of it. Round 58
    # asked what cmake configure costs and found the answer in
    # `plane2.json` beside the run and nowhere a reader goes: the
    # page had the binary *names* and none of the numbers.
    #
    # A projection, not a computation - each key is copied as the
    # Plane 2 report published it, which is why this sits beside
    # the join rather than in `correlate`. Absent without
    # `--plane2` for the same reason the join is.
    # `UX-1247`: per binary, ranked by CPU; `binary_cost` is the drill-down.
    totals = binary_totals(native_report)
    if totals:
        data['by_binary'] = totals
    rows = _binary_rows(native_report.get('binary_cost'))
    if rows:
        data['binary_cost'] = rows
    phase = native_report.get('configure_phase')
    if phase:
        data['configure_phase'] = {key: value for key, value in phase.items() if key != 'per_element'}

    # `UX-383`: the three blocks `UX-370` left in the terminal.
    #
    # **The per-element halves go on the join row, not into tables
    # of their own.** `UX-382`'s placement rule: an attribute that
    # needs Plane 2 to exist is a field on an `element_join` row.
    # Three new per-element tables would also have drawn one
    # population four times, which is `UX-288`'s rule and what
    # `test_one_table_many_views.py` caught - `element_cpu_time`,
    # `element_peak_memory` and `binary_cost` over the same nine
    # elements. So `bga/correlate.py` carries the fields and this
    # publishes what is genuinely run-level:
    #
    # the totals, and each block's own `note` - which is where the
    # rule that must not be lost lives. `peak_memory` is a
    # per-process maximum that must never be summed and
    # `resource_pressure` is sums that may be; both notes say so,
    # and `UX-346`'s door is what puts a sentence in front of a
    # reader about to add two numbers that cannot be added.
    cpu_keys = ('total_cpu_us', 'measured_processes', 'unmeasured_processes', 'spine_sourced_processes')
    for key, keep in (
        ('cpu_time', (*cpu_keys, 'sandbox_daemons')),
        ('peak_memory', ()),
        ('resource_pressure', ('measured', 'unmeasured')),
    ):
        run_level = _run_level(native_report.get(key), keep)
        if run_level:
            data[key] = run_level


def _add_jobserver_block(data, result, section, by_kind):
    # UX-847: additive, `analyze/v6`'s `jobserver` - present only when
    # `--plane2`'s report carries a mode, same gate `_add_plane2_join`
    # reads `native_report` under. Every element Plane 1 saw, not only
    # the ones the shim wrote a decision for - `compute_jobserver_block`
    # is what turns a missing decision into `unknown_kind` rather than
    # a dropped row.
    if section is not None:
        return
    native_report = getattr(result, 'plane2_report', None)
    if not native_report:
        return
    from bga.correlate import compute_jobserver_block

    elements = sorted({task.task_key.element_uid for task in getattr(result, 'normalized_tasks', None) or []})
    block = compute_jobserver_block(
        native_report, elements, tokens_by_element=native_report.get('jobserver_tokens_by_element')
    )
    if block:
        data['jobserver'] = block


def _add_provenance(data, result, section, by_kind):
    # UX-229: and why every claim above is made. Last, and reading the
    # finished dict, because provenance is *references into this
    # document* - the paths are only checkable once the document they
    # point into exists. Same placement, and the same reason, as the
    # join above.
    #
    # `UX-344`: published as one list keyed by claim rather than written
    # into each claim. The claims carry the ids they already carried.
    if section is None:
        provenance.attach(data)


def _add_fingerprint(data, result, section, by_kind):
    # UX-1073: what this analysis was computed from, so `compare` can reuse it.
    if section is None and getattr(result, 'fingerprint', None):
        data['fingerprint'] = result.fingerprint


def _add_producer_stamp(data, result, section, by_kind):
    # UX-249: which build wrote this. A published payload archived by a
    # CI job is re-read like any stored run, and until this landed
    # nothing in it said which `bga` produced it. The version is
    # provenance, never a compatibility signal - the `contracts` list
    # beside it is what a reader compares (Direction 10).
    producer.add(data)

    # `UX-344`: how deep this document turned out to be, measured on it.
    # After `producer`, so the block describes the document a consumer
    # actually receives - and before the stamp, which adds one more
    # leaf at depth one that `document_shape` counts for itself.
    if section is None:
        data['document_shape'] = document_shape(data)


# UX-695: assembly order for `build_document` - each entry is a section
# it used to inline in place. A reorder changes the document's key
# order and reddens the golden fixture guards (the split's mutation).
_SECTIONS = (
    _add_header,
    _add_findings,
    _add_floors,
    _add_resource_blast,
    _add_by_junction,
    _add_capacity_verdict,
    _add_duration_resolution,
    _add_capacity_recommendation,
    _add_agent_sizing,
    _add_utilization_envelope,
    _add_plane2_coverage,
    _add_plane2_absence,
    _add_attribution,
    _add_occupancy,
    _add_signals,
    _add_structural,
    _add_utilisation,
    _add_confidence,
    _add_violations,
    _add_model,
    _add_pipeline_overhead,
    _add_timestamp_agreement,
    _add_element_kind_summary,
    _add_plane2_join,
    _add_jobserver_block,
    _add_provenance,
    _add_fingerprint,
    _add_producer_stamp,
)


def build_document(result: AnalysisResult, section: Optional[str] = None, by_kind: bool = False) -> dict:
    """
    Format analysis results as JSON.

    Args:
        result: The AnalysisResult object from the analyzer
        section: Restrict output to one report section (see SECTIONS) -
            None (default) produces the full `analyze` report. The
            top-level key shape is unchanged either way (e.g. `floors`
            always lives under a `"floors"` key) - only which top-level
            keys are present differs, so existing `--format json`
            consumers of the full report see no shape change.
        by_kind: Include element_kind_summary (P4-12 Direction 3, `bga
            graph --by-kind`) - opt-in, same gating as the text report.

    Returns:
        The `analyze/v1` document as a dict, stamped with its schema.
    """
    data: dict = {}
    for add_section in _SECTIONS:
        add_section(data, result, section, by_kind)

    # UX-190: the version leads. A consumer reading the first line of a
    # streamed or truncated document sees what it is before it sees
    # anything it would have to interpret.
    return schemas.stamp(data, schemas.ANALYZE)


def format_json(result: AnalysisResult, section: Optional[str] = None, by_kind: bool = False) -> str:
    """The document, serialized.

    `UX-229` split the two: the text renderer's `--explain` needs the
    *object* so that the chain it prints is the one the JSON publishes
    rather than a second assembly of the same fields, and a renderer
    that had to parse its sibling's output to get there would be exactly
    the kind of re-derivation this codebase keeps deleting.
    """
    return _json.dumps(build_document(result, section=section, by_kind=by_kind), indent=2, default=str)
