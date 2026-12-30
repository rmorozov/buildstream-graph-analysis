"""UX-229: why `bga` believes what it believes.

Round 24 found the *relationship* layer computed and unpublished, and
`correlate/v1` closed it. This is the same defect one level up, over the
conclusions rather than the facts: the headline says `scheduler_bound`,
and the fields that decided it, the threshold they were compared
against, and the query that would prove it deeper are all real and none
of them travel. A reader who asks *why do you say this* gets a document
to grep.

The chain this module publishes, per claim:

    claim -> evidence (field refs) -> rule -> trace query

**References, not copies.** Each evidence entry is a `path` into the
same `analyze/v1` document plus the `value` found there, so a consumer
can follow it rather than trust it, and a guard can assert that every
path resolves and every quoted value equals the field it cites. The
per-element rows a finding was drawn from already live in its
`evidence` object (`UX-217`) and are not re-published here; what was
missing was never the numbers, it was the *chain*.

**The threshold is read live.** `rule.threshold` is the constant
itself, not a literal copied beside it - change `CHAIN_BOUND_RATIO` and
the published record changes with it, which is the one property that
makes the record evidence rather than documentation.

**One table, four consumers.** The finding -> query mapping lived in
`bga/viewer/trace_context.js`, which made the page the only place that
knew which question deepens which finding; the text report and the CI
comment could not say it at all. It lives here now and the page reads
the published field, the same move `UX-207` made for the diagnosis.

Nothing here computes analysis. Every value is read back out of the
finished document, which is also why `attach` runs at the end of the
report build rather than beside `compute_findings`: the paths are only
meaningful once the document they point into exists.
"""

from typing import Any, Optional

from . import correlate as _correlate
from . import edge_whatif as _edge_whatif
from . import element_scaling as _element_scaling
from . import exposure as _exposure
from . import findings as _findings
from . import host_loss as _host
from . import junction_rollup as _junction_rollup
from . import schemas as _schemas
from . import shown as qty
from .cache_effectiveness import HEALTHY_HIT_RATIO, POOR_HIT_RATIO, TRANSFER_SHARE_NOTABLE

# The module every threshold below is defined in, published so a record
# names where to go and change it rather than only what it is called.
# Which published document every `evidence[].path` below walks.
# `UX-341`: read from `schemas` rather than restated, so a
# version move cannot leave every provenance path resolving
# against a contract this release no longer builds.
ANALYZE_DOCUMENT = _schemas.ANALYZE

RULE_MODULE = "bga/findings.py"
CACHE_RULE_MODULE = "bga/cache_effectiveness.py"

_MISSING = object()


class _Bracket:
    """A `[...]` segment that is not a `key=value` selector.

    Kept as text rather than parsed to an int, because what it means
    depends on what it lands on: a list index, or a key of a map. Maps
    keyed by element uid are the reason - a uid contains dots, so it
    cannot be addressed through the dotted form at all.
    """

    __slots__ = ("text",)

    def __init__(self, text):
        self.text = text

    def __repr__(self):  # pragma: no cover
        return f"[{self.text}]"


class _Unresolved:
    """What a dangling path resolves to. Distinct from `None`, which is
    a real published value on plenty of these fields."""

    def __repr__(self):  # pragma: no cover
        return "<unresolved>"


UNRESOLVED = _Unresolved()


def resolve(document: dict, path: str):
    """Walk `path` through `document`; `UNRESOLVED` if it dangles.

    The grammar is the smallest one that addresses what claims are made
    of: dotted keys, `[i]` for a list index, and `[key=value]` for the
    one list entry whose `key` equals `value`. That last form exists
    because `violations` is a list whose *order* is not a contract -
    `violations[type=build_failed].failed_count` stays correct when a
    second violation is prepended, and `violations[0]` does not.
    """
    node: Any = document
    for segment in _segments(path):
        if isinstance(segment, tuple):
            key, wanted = segment
            if not isinstance(node, list):
                return UNRESOLVED
            node = next(
                (item for item in node if isinstance(item, dict) and str(item.get(key)) == wanted),
                _MISSING,
            )
        elif isinstance(segment, _Bracket):
            # One bracket, two containers. A list takes it as an index;
            # a dict takes it as a key - which is how a map keyed by
            # element uid becomes addressable at all, since a uid
            # contains dots and cannot go through the dotted form.
            if isinstance(node, list):
                index = int(segment.text) if segment.text.lstrip("-").isdigit() else None
                node = node[index] if index is not None and -len(node) <= index < len(node) else _MISSING
            elif isinstance(node, dict):
                node = node.get(segment.text, _MISSING)
            else:
                return UNRESOLVED
        else:
            if not isinstance(node, dict) or segment not in node:
                return UNRESOLVED
            node = node[segment]
        if node is _MISSING:
            return UNRESOLVED
    return node


def _segments(path: str):
    """Scan rather than `split(".")`.

    Element uids contain dots - `layer07/mod084.bst` - so a selector
    written as `[element_uid=core.bst]` splits into nonsense the moment
    the separator is taken literally. Found by `UX-227`, which emits
    exactly those paths from the page.
    """
    name, depth, buffer = "", 0, ""
    for char in path:
        if depth == 0 and char == ".":
            if name:
                yield name
            name = ""
        elif depth == 0 and char == "[":
            if name:
                yield name
            name, depth, buffer = "", 1, ""
        elif depth and char == "]":
            depth = 0
            if "=" in buffer:
                key, _, value = buffer.partition("=")
                yield (key, value)
            else:
                yield _Bracket(buffer)
        elif depth:
            buffer += char
        else:
            name += char
    if name:
        yield name


# Which library question deepens which claim.
#
# Moved out of `bga/viewer/trace_context.js` by this item. Keyed by the
# id `findings.py` assigns, so a renamed finding loses its query rather
# than silently pointing at the wrong one - and the coverage guard
# still asserts both directions, now across the language boundary.
#
# `UX-448`: a **tuple** per claim, and uniformly a tuple even where
# there is one. The table was `{claim: query}` and one claim now offers
# two grains; a dict where nineteen values are strings and one is a
# sequence is a shape the next reader indexes wrongly. `queries_for` is
# how the pipeline reads it, `TRACE_QUERIES[claim][0]` is what the
# Investigate button opens, and the rest are the alternatives it lists
# beside it.
TRACE_QUERIES = {
    # The diagnosis is a claim about the chain, so the query opens it.
    "diagnosis": ("element-time",),
    # Scheduling: the finding says time was spent waiting; the query
    # shows where the gaps are.
    # `UX-469`: `resource-queues` first for both. The finding names the
    # largest wait category and the recommendation names a number to
    # raise, and neither can say *which queue* was the full one - the
    # attribution sums the waiting over all of them. `stalls` stays as
    # the alternative: it answers where the gaps are, once you know
    # which queue you are asking about.
    "wait-category": ("resource-queues", "stalls"),
    # `UX-717`: a third grain. This is the finding that already names
    # `host_cpu_count`, `cores_busy` and the binding constraint, so it
    # is what the host counter-track question hangs off - no finding
    # UX-676 published reaches `findings.py`'s claim mechanism at all.
    "capacity-recommendation": ("resource-queues", "stalls", "were-the-cores-busy"),
    # Execution: the finding names elements; the query opens them.
    #
    # `UX-433`: **which programs**, not which elements. The claim is that
    # a few elements hold most of the time, and the first thing a reader
    # asks next is what those elements were *running* - `cost-by-
    # executable` is that question and nothing could answer it until
    # `debug.exe` existed. "Which elements" is still one click away:
    # `diagnosis` points at `element-time`, which is the same query.
    "time-concentration": ("cost-by-executable",),
    # `UX-312`: `execution-bound` is a claim about how much of the
    # build was *running processes*, so the count is the drill-down and
    # `latent-heavies` keeps the command list - which is the question
    # about which commands, not how many.
    "execution-bound": ("process-storm",),
    # `UX-448`: the claim that carries two grains, and the reason the
    # table is one-to-many at all. `latent-heavies` names elements that
    # are heavy off the critical path; "what is it made of" has two
    # honest answers, and which one helps depends on the element.
    # `element-commands` is one row per invocation - the grain to read
    # when the command lines differ in a way that matters -
    # `executables-in-element` collapses them to programs, which on
    # `examples/06`'s `app.bst` is 70 rows against 5.
    #
    # The alternative considered and rejected was a **new claim** for
    # the pivot to hang off ("this element's time is one program").
    # Measured on every capture in the tree, the top program holds
    # 0.71-1.00 of an element's CPU on 10 of 10 elements - a finding
    # that fires on every element is not a finding.
    "latent-heavies": ("element-commands", "executables-in-element"),
    # Dependencies: the finding is about shape, not speed.
    "criticality": ("dependency-wait",),
    "blast-radius-ranking": ("dependency-wait",),
    "slot-saving-ranking": ("element-commands",),
    "blast-radius-reach": ("dependency-wait",),
    "blast-radius-structural": ("dependency-wait",),
    "fan-in-ranking": ("dependency-wait",),
    "upstream-exposure": ("dependency-wait",),
    "fan-in-structural": ("dependency-wait",),
    "shared-source-blast": ("dependency-wait",),
    "pruning-edge": ("dependency-wait",),
    # Resources: what the processes inside the sandbox cost.
    "memory-envelope": ("peak-rss",),
    "slot-memory": ("peak-rss",),
    "cache-transfer-cost": ("sandbox-tax",),
    # `UX-312`. The vocabulary `UX-308`..`UX-311` put on the trace made
    # seven more questions answerable, and a question no finding points
    # at is a question nobody arrives at - the page is where it lives,
    # a finding is how a reader gets there.
    #
    # `memory-envelope` moved above rather than gaining a second row:
    # it is a claim about *peak* memory, and `peak-rss` reads the same
    # per-process maximum the claim is computed from, where
    # `process-storm` answers a question about counts.
    "build-failed": ("failed-processes",),
    "failed-task-time": ("failed-processes",),
    "efficiency-score": ("cpu-versus-wall",),
    "certified-headroom": ("concurrency-curve",),
    "run-mode-incremental": ("which-run-is-this",),
    "joint-saving": ("waited-on-flow", "time-by-kind"),
    # `UX-380`: the level decomposition, opened from the claim it
    # explains. `mesh-graph` says the graph is near-equal chains whose
    # savings cap each other; `graph-levels` is that statement drawn -
    # which level is wide and quick, which is narrow and slow, and
    # which elements sit in the narrow one. `UX-368`'s rule again: a
    # question no finding points at is a question nobody arrives at.
    "mesh-graph": ("graph-levels",),
    "chain-graph": ("graph-levels",),
    "graph-width": ("graph-levels",),
}


def queries_for(claim_id) -> tuple[str, ...]:
    """Every library question that deepens `claim_id`, best first.

    `UX-448`. The first is what the Investigate button opens; the rest
    are the other grains the same claim can be read at, listed beside
    it. An unknown claim answers `()` rather than `None`, so a caller
    can iterate without asking.
    """
    return tuple(TRACE_QUERIES.get(claim_id) or ())


def _published_queries(claim_id) -> dict:
    """The two published keys for `claim_id`, ready to merge.

    `trace_query` is the first and is unchanged from before this item -
    the field every existing consumer reads. `trace_queries` carries
    the whole list and is **omitted where there is only one**, because
    on nineteen of twenty claims it would restate the field beside it,
    and its absence is the fact "this claim has one grain" (`UX-249`'s
    rule about absence).
    """
    queries = queries_for(claim_id)
    published = {"trace_query": queries[0] if queries else None}
    if len(queries) > 1:
        published["trace_queries"] = list(queries)
    return published


def _rule(name, threshold, comparison, observed_path, sentence, module=RULE_MODULE):
    rule = {
        "name": name,
        "threshold": threshold,
        "comparison": comparison,
        "observed_path": observed_path,
        "sentence": sentence,
        "module": module,
    }
    # `UX-343`: a threshold is in the unit of the field it is compared
    # against, and `observed_path` names that field - so the unit is
    # resolvable rather than a property of the number. Omitted where
    # the rule compares against something no path names, which is a
    # smaller set than it looks: the thresholds without an observed
    # path are floors on a quantity the finding computes rather than
    # publishes.
    if observed_path:
        from . import schemas as _schemas

        quantity = _schemas.quantity_for_path(observed_path, ANALYZE_DOCUMENT)
        if quantity:
            rule["threshold_quantity"] = quantity
    return rule


def _unconditional(sentence):
    """A claim with no threshold. Published as `null` rather than as an
    invented number: "this fires whenever its evidence exists" is a
    different statement from "this fires above 0", and a consumer that
    cannot tell them apart is back to guessing."""
    return _rule(None, None, "present", None, sentence, module=RULE_MODULE)


def _diagnosis_rule(claim, document):
    ratio = resolve(document, "headline.chain_share")
    name = resolve(document, "headline.diagnosis")
    if ratio is UNRESOLVED or ratio is None:
        return _unconditional("Neither branch could be taken: this run did not record both durations the ratio needs.")
    if name == _findings.DIAGNOSIS_CAPACITY_BOUND:
        lb, wall = resolve(document, "floors.lb"), resolve(document, "total_duration_us")
        share = lb / wall if isinstance(lb, (int, float)) and isinstance(wall, (int, float)) and wall else None
        return _rule(
            "CAPACITY_BOUND_SHARE",
            _findings.CAPACITY_BOUND_SHARE,
            ">=",
            None,
            f"The critical path is {qty.share(ratio)} of the task horizon, below the "
            f"{qty.share(_findings.CHAIN_BOUND_RATIO)} chain-bound line, and the resource floor is "
            f"{qty.share(share)} of wall-clock, at or above the "
            f"{qty.share(_findings.CAPACITY_BOUND_SHARE)} line and longer than the critical path, "
            f"so this build is capacity-bound.",
        )
    fired = ">=" if name == _findings.DIAGNOSIS_CHAIN_BOUND else "<"
    # UX-674 (styleguide §4b, extended to sentences): `fired` and `name`
    # stay raw in the *rule* - `comparison` and the diagnosis value are
    # payload fields, read by a consumer, not a reader. The `sentence`
    # a reader sees gets the words instead: "at or above"/"below" is
    # this file's own convention (`_wait_category_rule` et al.), and a
    # hyphenated label reads as prose where the bare enum read as a key.
    above_or_below = "at or above" if fired == ">=" else "below"
    label = name.replace("_", "-") if isinstance(name, str) else "unresolved"
    return _rule(
        "CHAIN_BOUND_RATIO",
        _findings.CHAIN_BOUND_RATIO,
        fired,
        "headline.chain_share",
        f"The critical path is {qty.share(ratio)} of the task horizon (the span "
        f"from the first task's start to the last one's finish, "
        f"excluding BuildStream's own startup), {above_or_below} the "
        f"{qty.share(_findings.CHAIN_BOUND_RATIO)} line at which the chain "
        f"rather than the scheduler is called the constraint, so this "
        f"build is {label}.",
    )


def _wait_category_rule(claim, document):
    share = (claim.get("evidence") or {}).get("share")
    return _rule(
        "OPPORTUNITY_FLOOR_PCT",
        _findings.OPPORTUNITY_FLOOR_PCT / 100,
        ">=",
        None,
        f"The largest non-execution category is {qty.share(share)} of wall-clock, "
        f"at or above the {_findings.OPPORTUNITY_FLOOR_PCT:.0f}% floor below "
        f"which the largest of the remainder is rounding rather than an "
        f"opportunity."
        if isinstance(share, (int, float))
        else "The largest non-execution category cleared the opportunity floor.",
    )


def _cache_hit_rule(claim, document):
    ratio = (claim.get("evidence") or {}).get("hit_share")
    if (claim.get("evidence") or {}).get("run_mode") == "full":
        return _rule(
            None,
            None,
            "present",
            "confidence.run_mode",
            "Caches were off for this run, so the hit ratio is the intent "
            "rather than a finding and no band is applied.",
        )
    if not isinstance(ratio, (int, float)):  # pragma: no cover
        return _unconditional("The cache reported no hit ratio.")
    band = (
        "below POOR_HIT_RATIO"
        if ratio < POOR_HIT_RATIO
        else "below HEALTHY_HIT_RATIO"
        if ratio < HEALTHY_HIT_RATIO
        else "at or above HEALTHY_HIT_RATIO"
    )
    return _rule(
        "POOR_HIT_RATIO/HEALTHY_HIT_RATIO",
        [POOR_HIT_RATIO, HEALTHY_HIT_RATIO],
        "banded",
        "cache.hit_share",
        f"A {qty.share(ratio)} hit ratio is {band} "
        f"({qty.share(POOR_HIT_RATIO)}/{qty.share(HEALTHY_HIT_RATIO)}), which is what sets "
        f"this finding's severity.",
        module=CACHE_RULE_MODULE,
    )


def _confidence_rule(claim, document):
    primary = (claim.get("evidence") or {}).get("primary")
    if not isinstance(primary, (int, float)):  # pragma: no cover
        return _unconditional("This run published no confidence score.")
    return _rule(
        "_CONFIDENCE_HIGH/_CONFIDENCE_MEDIUM",
        [_findings._CONFIDENCE_MEDIUM, _findings._CONFIDENCE_HIGH],
        "banded",
        "confidence.primary",
        f"{primary:.2f} bands as "
        f"{_findings.confidence_band(primary)} against "
        f"{_findings._CONFIDENCE_MEDIUM:.2f}/{_findings._CONFIDENCE_HIGH:.2f}.",
    )


def _efficiency_rule(claim, document):
    score = (claim.get("evidence") or {}).get("efficiency_score")
    if not isinstance(score, (int, float)):  # pragma: no cover
        return _unconditional("This run published no efficiency score.")
    return _rule(
        "_EFFICIENCY_HIGH/_EFFICIENCY_MEDIUM",
        [_findings._EFFICIENCY_MEDIUM, _findings._EFFICIENCY_HIGH],
        "banded",
        "floors.efficiency_score",
        f"{score:.2f} is "
        f"{'at or above' if score >= _findings._EFFICIENCY_HIGH else 'below'} "
        f"{_findings._EFFICIENCY_HIGH:.2f} and "
        f"{'at or above' if score >= _findings._EFFICIENCY_MEDIUM else 'below'} "
        f"{_findings._EFFICIENCY_MEDIUM:.2f}, which is what chooses the "
        f"sentence beside it; the caveat below "
        f"{_findings._CONFIDENCE_HIGH:.1f} confidence is a second rule, not "
        f"this one.",
    )


def _mesh_rule(claim, document):
    density = (claim.get("evidence") or {}).get("zero_slack_share")
    return _rule(
        "MESH_ZERO_SLACK_SHARE",
        _findings.MESH_ZERO_SLACK_SHARE,
        ">=",
        "elements.zero_slack_share",
        f"{qty.share(density)} of built elements have zero slack, at or above the "
        f"{qty.share(_findings.MESH_ZERO_SLACK_SHARE)} at which the graph is called "
        f"a mesh rather than a chain."
        if isinstance(density, (int, float))
        else "The zero-slack share cleared the mesh threshold.",
    )


def _width_rule(claim, document):
    """`UX-478`: the shape's own arithmetic, restated.

    No threshold: any graph with more than one dependency stage has a
    ceiling on how much of it can run at once, and the ceiling is a
    fact rather than a judgement. The one graph this is silent about is
    the one with a single stage, where the widest stage is the whole
    graph and nothing is forbidden.
    """
    evidence = claim.get("evidence") or {}
    stages = evidence.get("dependency_stages")
    widest = evidence.get("widest_stage")
    count = evidence.get("element_count")
    if not all(isinstance(n, int) for n in (count, stages, widest)):
        return _unconditional("Published for any graph whose elements do not all sit in one dependency stage.")
    return _unconditional(
        f"{count:,} elements group into {stages:,} dependency stages by their "
        f"dependencies alone; the widest holds {widest:,}, and nothing in a "
        f"stage can start before the stage above it finishes. Published "
        f"whenever there is more than one stage — with one, the widest "
        f"stage is the whole graph and the shape forbids nothing."
    )


def _chain_rule(claim, document):
    """`UX-475`: the same threshold, the other side of the split.

    `_mesh_rule` names `MESH_ZERO_SLACK_SHARE` because that is what
    decides whether either sentence is printed. What decides *which* is
    the count beside it, so this rule names that instead - a reader
    asking "why does it say chain" is asking about the zero, not about
    the density.
    """
    density = (claim.get("evidence") or {}).get("zero_slack_share")
    return _rule(
        "MESH_ZERO_SLACK_SHARE",
        _findings.MESH_ZERO_SLACK_SHARE,
        ">=",
        "elements.zero_slack_share",
        f"{qty.share(density)} of built elements have zero slack and none is off the critical path, so the graph is one chain."
        if isinstance(density, (int, float))
        else "The zero-slack share cleared the threshold with nothing off the critical path.",
    )


# claim id -> (evidence paths, rule, unpublished inputs)
#
# `evidence` and `rule` may be callables taking `(claim, document)` when
# the fields a claim read depend on the claim - `wait-category` cites
# whichever attribution category won, and a static path would name the
# wrong one on every run but the one it was written against.
#
# `unpublished` names fields a claim was genuinely drawn from that the
# analyze document does not carry. It is deliberately not empty:
# `memory_envelope` is computed, is what its finding asserts, and
# reaches no consumer of this document. Naming it is the honest shape -
# a reference that resolved to nothing would read as a published field,
# and silence would read as no gap at all.
#
# `UX-275` emptied the other one: `capacity_recommendation` is published
# now, so its paths moved up into the evidence they always were.
def _blast_paths(claim: dict, document: dict) -> tuple[str, ...]:
    """`UX-479`: one scalar per element the sentence names.

    Both blast claims used to cite `elements.blast_radius` - the whole
    map - and `record` inlines whatever a path resolves to, so the
    record carried a copy of the entire population beside the one it
    published. Nothing caught it because neither committed fixture ever
    produced a blast finding: both are chain-bound, and the arm that
    published these was closed until this item opened it. Measured the
    moment it opened - `macro_micro`'s provenance grew 4,955 B against
    the finding's own 1,485 B, and fifteen guards reddened, among them
    "every numeric leaf declares a unit" and "no map is keyed by data it
    cannot describe". Both were right: `downstream_count` under a uid
    key is a leaf the schema describes at
    `elements.blast_radius.*.downstream_count` and cannot describe
    under `provenance[].evidence[].value.<uid>`.

    The bracket form is what makes the narrow citation expressible at
    all - a uid contains dots, so `elements.blast_radius[base.bst]`
    addresses it and the dotted form cannot. `UX-227` put that in the
    grammar for the page's own paths.

    One row per named element, in the order the sentence names them, so
    a reader checking the claim reads exactly the numbers it quotes.
    `UX-483` is the general form of this: the builder still inlines
    whatever any path resolves to, and only convention keeps the next
    claim from citing a population.
    """
    return tuple(f"elements.blast_radius[{uid}].downstream_count" for uid in (claim.get("elements") or ()))


def _rebuild_paths(claim: dict, document: dict) -> tuple[str, ...]:
    """`UX-3414`: the same, for the claim that quotes what a change rebuilds."""
    return tuple(f"elements.blast_radius[{uid}].rebuild_count" for uid in (claim.get("elements") or ()))


def _fan_in_paths(claim: dict, document: dict) -> tuple[str, ...]:
    """`UX-681`: the mirror, on the same rule and for the same reason.

    One scalar per element the sentence names, in that order. Citing
    `elements.fan_in` would inline the whole map, which is the defect
    `_blast_paths` above was written to stop.
    """
    return tuple(f"elements.fan_in[{uid}].transitive_count" for uid in (claim.get("elements") or ()))


_CLAIMS = {
    "diagnosis": (
        ("floors.t_infinity_observed", "total_duration_us", "headline.chain_share", "floors.lb"),
        _diagnosis_rule,
        (),
    ),
    "build-failed": (
        ("violations[type=build_failed].failed_count", "violations[type=build_failed].interrupted"),
        _unconditional(
            "Published whenever the run recorded a `build_failed` violation; "
            "there is no threshold — a build that did not finish is not a "
            "matter of degree."
        ),
        (),
    ),
    "failed-task-time": (
        ("confidence.failed_task_us", "confidence.failed_task_count"),
        _rule(
            None,
            0,
            ">",
            "confidence.failed_task_us",
            "Published when any task attempt failed and still cost time.",
        ),
        (),
    ),
    "run-mode-incremental": (
        ("confidence.run_mode",),
        _unconditional(
            "Published when the run recorded `run_mode: incremental`; the "
            "mode is a fact about the capture, not a measurement to band."
        ),
        (),
    ),
    "cache-hit-ratio": (
        ("cache.hit_share", "cache.built_elements", "cache.cached_elements", "confidence.run_mode"),
        _cache_hit_rule,
        (),
    ),
    # `UX-1327`: the gap is computed, not published, so the rule names no observed path.
    "junction-cache-gap": (
        ("by_junction.rows",),
        _rule(
            "HIT_SHARE_GAP",
            float(_junction_rollup.HIT_SHARE_GAP),
            ">=",
            None,
            f"Published on an incremental run when a junction of {_junction_rollup.MIN_ELEMENTS} elements or more "
            f"sits {round(_junction_rollup.HIT_SHARE_GAP * 100)} points or more below the top project's hit share.",
            module="bga/junction_rollup.py",
        ),
        (),
    ),
    # UX-1401: the share is the finding's own evidence, priced by a replay, so no observed path.
    "pruning-edge": (
        (),
        _rule(
            "PRUNING_SHARE_LINE",
            _edge_whatif.PRUNING_SHARE_LINE,
            ">",
            None,
            f"Published for the top {_edge_whatif.PROPOSALS_SHOWN} build edges that prune the target's closure "
            "whose pruned work, replayed gone with every other edge kept, is over this share of the replay; at most "
            f"{_edge_whatif.PRICED_AT_MOST} replays a run, most pruned first where ordering violations void the bound.",
            module="bga/edge_whatif.py",
        ),
        (),
    ),
    # `UX-896`: two claims under one id, and both fire on a recorded
    # fact rather than on a threshold this repository chose - the
    # watermark is BuildStream's own configuration, and the volume is
    # the disk. `_unconditional` is the honest rule shape for that.
    "cache-capacity": (
        (
            "cache.capacity.quota_bytes",
            "cache.capacity.cache_used_bytes",
            "cache.capacity.used_share",
            "cache.capacity.headroom_bytes",
            "cache.capacity.low_watermark_share",
            "cache.capacity.quota_over_volume_bytes",
        ),
        _unconditional(
            "Published when the capture recorded a quota and the cache is "
            "at or past the low watermark BuildStream itself is configured "
            "with, or the quota exceeds what its volume can give. No "
            "threshold of this repository's own: both comparisons are "
            "against numbers the host declared."
        ),
        (),
    ),
    # `UX-907`: one claim on a walked number. No threshold - the row is
    # published whenever a capture walked the CAS, because "which
    # artifact is heaviest" has an answer at every size.
    "artifact-weight": (
        (
            "cache.artifact_weights.walked_bytes",
            "cache.artifact_weights.run_unique_bytes",
            "cache.artifact_weights.shared_bytes",
            "cache.artifact_weights.elements_walked",
        ),
        _unconditional(
            "Published when the capture walked the local CAS for each "
            "element's artifact (`--artifact-weights`). Every byte is that "
            "artifact's own, summed over the distinct blobs under its "
            "`files` tree — not BuildStream's `%{artifact-cas-digest}`, "
            "which renders the root directory proto's own length."
        ),
        (),
    ),
    "cache-transfer-cost": (
        ("cache.transfer_share",),
        _rule(
            "TRANSFER_SHARE_NOTABLE",
            TRANSFER_SHARE_NOTABLE,
            ">=",
            "cache.transfer_share",
            "Artifact transfer took at or above the share of wall-clock at "
            "which moving artifacts is worth saying out loud.",
            module=CACHE_RULE_MODULE,
        ),
        (),
    ),
    "confidence": (
        ("confidence.primary", "confidence.coverage_score", "confidence.task_coverage"),
        _confidence_rule,
        (),
    ),
    "time-concentration": (
        # `UX-345`: this named the same duration twice - once as
        # `signals.critical_path_length`, which held it under a `count`
        # declaration, and once truthfully.
        ("total_duration_us", "floors.t_infinity_observed"),
        _unconditional(
            "Published whenever the critical path has measured elements on "
            "it; which elements, and their share, are the finding's own "
            "evidence rows."
        ),
        (),
    ),
    "mesh-graph": (("elements.zero_slack_share",), _mesh_rule, ()),
    "chain-graph": (("elements.zero_slack_share",), _chain_rule, ()),
    # `UX-478`: **no evidence path**, and deliberately.
    #
    # What this claim reads is `elements.unweighted_depth`, which is a
    # map keyed by element uid - and `record` inlines whatever a path
    # resolves to, so citing it would put a copy of that population in
    # the record. `UX-479` measured what that costs and `UX-483` is the
    # row for the builder that allows it. The three numbers the claim
    # stands on are in the finding's own `evidence`, and the rule below
    # says which they are, which is what a reader checking it needs.
    "graph-width": ((), _width_rule, ()),
    "shared-source-blast": (
        ("resource_blast.element_count",),
        _unconditional("Published whenever the source inventory found a resource more than one element shares."),
        (),
    ),
    "memory-envelope": (
        (),
        _unconditional(
            "Published whenever both halves were measured — the per-element "
            "peaks from Plane 2 and the host's RAM from the capture."
        ),
        (
            "memory_envelope.at_observed_builders.envelope_mb",
            "memory_envelope.host_memory_mb",
            "memory_envelope.first_builders_that_does_not_fit",
        ),
    ),
    "capacity-recommendation": (
        # UX-275: these resolve now. The block was computed, rendered by
        # the text report and dropped by the JSON renderer, so the four
        # fields this finding asserts were listed below as *unpublished*
        # - an honest label for a real gap, and the gap is closed. They
        # are evidence like any other citation, and the `unpublished`
        # tuple is empty rather than carrying paths that resolve.
        # `occupancy.builders` until UX-275, which never resolved: the
        # occupancy block publishes concurrency and idle time and has
        # never carried a builder count. The recommendation does, and
        # now that the recommendation is published the citation can
        # point at a field a reader can actually open.
        (
            "capacity_recommendation.builders",
            "capacity_recommendation.binding_constraint",
            "capacity_recommendation.recommended_builders",
            "capacity_recommendation.cores_busy",
        ),
        _unconditional(
            "Published whenever the four constraints could be intersected; "
            "which one binds is the finding's own `evidence`."
        ),
        (),
    ),
    # `UX-860`: **no evidence path**, `graph-width`'s reason again - the
    # span and page count are read from the analysis's `swapped_windows`
    # and summed into the finding's own `evidence`, and no document
    # field names that sum directly.
    # UX-3041: the job sizes are Plane 2's own rows, so the evidence carries every figure.
    "slot-memory": (
        (),
        _unconditional(
            "Published whenever the host cannot hold any jobs of this build in every slot, at the default slot size."
        ),
        (),
    ),
    "swap-observed": (
        (),
        _unconditional(
            "Published whenever an overcommitted window's own `swapped_out` "
            "count is over zero — the span and the pages are the finding's "
            "own `evidence`."
        ),
        (),
    ),
    "cpu-stolen": (
        ("utilization_envelope.stolen_share", "utilization_envelope.stolen_cores"),
        _rule(
            "LOSS_SHARE_FLOOR",
            _host.LOSS_SHARE_FLOOR,
            ">=",
            "utilization_envelope.stolen_share",
            "Published at 5% of the core time asked for and more, when it is also 0.05 of a core on average.",
            module="bga/host_loss.py",
        ),
        (),
    ),
    "disk-wait": (
        ("utilization_envelope.disk_wait_share", "utilization_envelope.disk_wait_cores"),
        _rule(
            "LOSS_SHARE_FLOOR",
            _host.LOSS_SHARE_FLOOR,
            ">=",
            "utilization_envelope.disk_wait_share",
            "Published at 5% of the core time asked for and more, when it is also 0.05 of a core on average.",
            module="bga/host_loss.py",
        ),
        (),
    ),
    # UX-1255: Plane 2's three cite no path: a citation would serve their sections to R2 in
    # `schemas._SECTION_READERS`, a page-role change; their figures are the finding's own evidence.
    "costliest-binary": (
        (),
        _rule(
            "PLANE2_BINARY_FLOOR_SHARE",
            _findings.PLANE2_BINARY_FLOOR_SHARE,
            ">=",
            None,
            "The costliest binary's share of measured CPU clears Plane 1's opportunity floor.",
        ),
        (),
    ),
    "below-granted-width": (
        (),
        _rule(
            "_WIDTH_UNUSED_SHARE",
            _correlate._WIDTH_UNUSED_SHARE,
            "<",
            None,
            "A critical-path element whose whatif saving is at least _WIDTH_UNUSED_SAVING_SHARE "
            f"({_correlate._WIDTH_UNUSED_SAVING_SHARE:.1%}) of the build kept fewer cores busy than this share "
            "of the width BuildStream granted it; each row names both readings.",
            module="bga/correlate.py",
        ),
        (),
    ),
    "jobs-waiting": (
        (),
        _rule(
            "_COMPUTE_BOUND_CORES",
            _correlate._COMPUTE_BOUND_CORES,
            "<",
            None,
            "An element that asked for more than one job ran under this many cores busy, its own CPU over its own "
            "wall. One that kept 0.8 or more busy, its wait for a free core counted in, is `jobs-serial` instead, unless other work held its cores.",
            module="bga/correlate.py",
        ),
        (),
    ),
    "jobs-serial": (
        (),
        _rule(
            "_ONE_CORE_BUSY",
            _correlate._ONE_CORE_BUSY,
            ">=",
            None,
            "An element that asked for more than one job kept at least this many cores busy and fewer than 1.25, its "
            "own CPU and its wait for a free core over its own wall: about one process ran or was ready to all along.",
            module="bga/correlate.py",
        ),
        (),
    ),
    "jobs-starved": (
        (),
        _rule(
            "_COMPUTE_BOUND_CORES",
            _correlate._COMPUTE_BOUND_CORES,
            "<",
            None,
            "An element that asked for more than one job ran under this many cores busy, and its processes "
            "waited for a free core at least as long as they ran.",
            module="bga/correlate.py",
        ),
        (),
    ),
    "jobs-on-files": (
        (),
        _rule(
            "_FILE_VIEW_FLOOR_CORES",
            _correlate._FILE_VIEW_FLOOR_CORES,
            ">=",
            None,
            "An element that asked for more than one job ran at few cores busy, and buildbox-fuse kept at least this "
            "many busy for it, and at least half of what its own processes left of one core.",
            module="bga/correlate.py",
        ),
        (),
    ),
    "serial-stretch": (
        (),
        _rule(
            "_SERIAL_SHARE_LINE",
            _correlate._SERIAL_SHARE_LINE,
            ">",
            None,
            "An element spent over this share of its sampled wall time at or under 1.25 cores busy (utime+stime "
            "of its sandbox's processes per tick) — the line over which `bga correlate` refuses to call it "
            "already compute-bound.",
            module="bga/correlate.py",
        ),
        (),
    ),
    "host-saturated": (
        (),
        _rule(
            "HOST_BOUND_SHARE",
            _element_scaling.HOST_BOUND_SHARE,
            ">=",
            None,
            "An element longer than half the Plane 1 wall kept at least this share of the host's logical cores busy; "
            "its projection is serial + (CPU - serial CPU) / N, a lower bound.",
            module="bga/element_scaling.py",
        ),
        (),
    ),
    "pool-escape": (
        (),
        _unconditional(
            "Published when a Plane 2 capture's `jobserver_escapes` names a process that left its sandbox's pool: "
            "a process under an auth other than its tree root's, or a make with `-jN` (N > 1) or a bare `-j` beside it."
        ),
        (),
    ),
    "recc-compiled-elsewhere": (
        (),
        _unconditional(
            "Published when a recc block's metrics read `execute_remote` above zero (a count), or its metrics are "
            "absent and `m_only` is above zero (an info-level bound, never a count). Elements that `jobserver_pool.farm` "
            "says lent their compiles are told where those ran, with no advice."
        ),
        (),
    ),
    "recc-cache-worth": (
        (),
        _unconditional(
            "Published when a recc block's `network.lookups` is above zero, or `recc_server.stall_ms` is; medium when a "
            "lookup failed or nothing compiled while recc waited, else info."
        ),
        (),
    ),
    "native-finding-on-every-element": (
        (),
        _unconditional(
            "Published when two or more elements have measured CPU and every one of them carries the same "
            "Plane 2 finding id; the ids are the finding's own `evidence`."
        ),
        (),
    ),
    "configure-share": (
        (),
        _rule(
            "PLANE2_CONFIGURE_SHARE",
            _findings.PLANE2_CONFIGURE_SHARE,
            ">=",
            "configure_phase.configure_share",
            "Configure's share of measured CPU reaches this line.",
        ),
        (),
    ),
    # `UX-680`: **no evidence path**, for `graph-width`'s reason - both
    # halves live in `findings[].evidence.{unbounded_builders,
    # compiler_offload}`, nested under the finding rather than at a
    # document top level `resolve` can cite, and citing the sweep or the
    # `binary_cost` block directly would name a population neither
    # matches (`UX-479`/`UX-483`'s rule for `graph-width`, applied here).
    "remote-execution-whatif": (
        (),
        _unconditional(
            "Published whenever `bga sweep`'s own unbounded-capacity row "
            "priced the builder cap; the compiler-offload half needs a "
            "Plane 2 binary cost too, and is absent without one — both "
            "numbers are the finding's own evidence."
        ),
        (),
    ),
    "execution-bound": (
        ("total_duration_us",),
        _rule(
            "OPPORTUNITY_FLOOR_PCT",
            _findings.OPPORTUNITY_FLOOR_PCT / 100,
            "<",
            None,
            f"No wait category reaches "
            f"{_findings.OPPORTUNITY_FLOOR_PCT:.0f}% of wall-clock, so "
            f"there is no scheduling gap to close and the elements "
            f"themselves are the work.",
        ),
        (),
    ),
    "wait-category": (
        lambda claim, document: (
            "attribution." + str((claim.get("evidence") or {}).get("category")),
            "total_duration_us",
        ),
        _wait_category_rule,
        (),
    ),
    "joint-saving": (
        (
            "joint_saving.joint_saving_us",
            "joint_saving.sum_of_individual_us",
            "joint_saving.savings_add",
            "joint_saving.relation",
            "optimization_horizon[0].makespan_after_us",
            "total_duration_us",
        ),
        _unconditional(
            "Published whenever the top elements have a joint projection; "
            "whether the savings add is the finding, not its gate."
        ),
        (),
    ),
    "latent-heavies": (
        ("latent_heavies[0].duration_us",),
        _unconditional(
            "Published whenever elements off the critical path are heavy "
            "enough to bound how far shortening the chain can go."
        ),
        (),
    ),
    "blast-radius-ranking": (
        ("headline.chain_share",),
        _rule(
            "CHAIN_BOUND_RATIO",
            _findings.CHAIN_BOUND_RATIO,
            "<",
            "headline.chain_share",
            "Who-depends-on-me is ranked only on a build the chain does "
            "not already constrain; above the threshold the ranking that "
            "matters is how long each element takes.",
        ),
        (),
    ),
    "slot-saving-ranking": (
        ("floors.lb",),
        _rule(
            "CAPACITY_BOUND_SHARE",
            _findings.CAPACITY_BOUND_SHARE,
            ">=",
            None,
            "Where the resource floor is the wall, each of the longest builds is made instant in turn and the run "
            "replayed at its own builders; the three that shorten it most are ranked.",
        ),
        (),
    ),
    "blast-radius-reach": (
        _rebuild_paths,
        _unconditional(
            "Published for every non-structural element whose change "
            "rebuilds another. Not a ranking — the "
            "who-depends-on-me ordering is a different claim and stays "
            "on the scheduler-bound arm — but the answer to the "
            "recipe-author's own question, which is true whichever way "
            "the build is bound. Elements whose change rebuilds nothing "
            "are left out rather than listed at zero: a row reading "
            "\"rebuilds 0\" answers the question with a number "
            "meaning nobody."
        ),
        (),
    ),
    "blast-radius-structural": (
        _blast_paths,
        _unconditional(
            "Published when the elements with the widest reach are "
            "structural kinds — a base image, a toolchain, a stack. Their "
            "dependents are the graph's shape rather than a task, which is "
            "why they are reported here instead of ranked as work "
            "(the rule criticality already applies)."
        ),
        (),
    ),
    "fan-in-ranking": (
        _fan_in_paths,
        _unconditional(
            "Published for every graph with something to rank — an "
            "element that pulls in nothing is left out rather than "
            "listed at zero, and a structural kind is reported by the "
            "claim below rather than ranked here. Unlike its "
            "mirror it is not gated on the diagnosis: what an element "
            "is built on is true whichever way the build is bound, and "
            "the claim is a description of the graph rather than an "
            "ordering of work."
        ),
        (),
    ),
    "upstream-exposure": (
        (),
        _unconditional(
            "Published when a measured element that builds has upstream elements that build: the top "
            f"{_exposure.EXPOSURE_SHOWN} by own duration times those upstream elements, stacks not counted "
            "as triggers. The product is the finding's own evidence, so no observed path."
        ),
        (),
    ),
    "fan-in-structural": (
        _fan_in_paths,
        _unconditional(
            "Published when a structural kind — a stack, a base image — "
            "has the widest closure. It depends on everything on "
            "purpose, so the count is the graph's shape and not a "
            "task."
        ),
        (),
    ),
    "blast-radius-foundation": (
        _blast_paths,
        _unconditional(
            "Published when the widest reach is a project-"
            "declared foundation element — a toolchain or base image the "
            "kind-based exemption above misses, because it is an "
            "`autotools`/`manual`/`cmake` element by kind. Excluded from "
            "the ranking on the declaration, not a guess."
        ),
        (),
    ),
    "fan-in-foundation": (
        _fan_in_paths,
        _unconditional(
            "The fan-in mirror — a declared foundation element "
            "has the widest closure on purpose, same rule as the blast "
            "claim above."
        ),
        (),
    ),
    "foundation-candidates": (
        _blast_paths,
        _unconditional(
            "Published when an element at or "
            "above the top p5 fan-out is neither a structural kind nor "
            "already declared foundation — the owner declares, the tool "
            "only proposes."
        ),
        (),
    ),
    "criticality": (
        ("floors.t_infinity_observed",),
        _unconditional(
            "Published when at least one non-structural element has a "
            "non-certain probability of being on the path; a list where "
            "every entry is 1.0 ranks nothing."
        ),
        (),
    ),
    "certified-headroom": (
        ("floors.certified_headroom", "floors.t_infinity_observed", "floors.lb"),
        _rule(
            None,
            0,
            ">",
            "floors.certified_headroom",
            "Published when the certified floor leaves any headroom at "
            "all; zero headroom is a fact the floors section states, not "
            "a finding.",
        ),
        (),
    ),
    "efficiency-score": (("floors.efficiency_score", "confidence.primary"), _efficiency_rule, ()),
}


def claim_ids() -> tuple[str, ...]:
    """Every claim this module can explain - the guard's other direction
    against `findings.py`'s own ids."""
    return tuple(sorted(_CLAIMS))


def record(claim: dict, claim_id: str, kind: str, document: dict) -> dict:
    """The chain behind one claim: evidence refs, rule, trace query."""
    spec = _CLAIMS.get(claim_id)
    if spec is None:
        return {
            "claim": claim_id,
            "kind": kind,
            "document": ANALYZE_DOCUMENT,
            "evidence": [],
            "rule": _unconditional(
                "No rule is recorded for this claim — it is published without one rather than with an invented one."
            ),
            **_published_queries(claim_id),
            "unpublished_inputs": [],
        }
    paths, rule, unpublished = spec
    if callable(paths):
        paths = paths(claim, document)
    if callable(rule):
        rule = rule(claim, document)
    from . import schemas as _schemas

    evidence = []
    for path in paths:
        value = resolve(document, path)
        row = {"path": path, "resolved": value is not UNRESOLVED}
        if isinstance(value, (dict, list)):
            # `UX-483`: **cite, do not copy.** A path is whatever the
            # rule read, and `value` used to be whatever it resolved to
            # - which for a scalar is right and reads better for it,
            # and for a population is a second copy of a document this
            # report already publishes (`UX-288`'s rule, applied to the
            # record beside the finding rather than to the finding).
            #
            # `UX-479` walked into it: two blast claims cited
            # `elements.blast_radius`, the whole map, and the moment the
            # arm that publishes them opened, `macro_micro`'s provenance
            # grew 4,955 B against the finding's own 1,485 and fifteen
            # guards reddened. Those two claims were narrowed to name a
            # scalar each; this is the rule that makes the next one
            # impossible rather than conventional.
            #
            # **Any container, not one over a size.** Measured over
            # every path the claims actually cite: 26 on `macro_micro`
            # and 11 at 1,202 elements, and every one of them resolves
            # to a scalar - 154 B and 91 B if all of them were inlined.
            # So a size threshold would be a constant with no
            # measurement behind it, and there is nothing to lose by
            # refusing the whole class.
            #
            # Thinned rather than refused outright: `paths` can be
            # computed from the run (`_blast_paths`), so a path that
            # resolves to a container on some graph nobody has yet must
            # not raise inside a user's `bga analyze`.
            row["elided"] = f"{type(value).__name__}[{len(value)}]"
        else:
            row["value"] = None if value is UNRESOLVED else value
        # `UX-343`: the unit of `value`, resolved from the `path` beside
        # it. This is the one shape in the report that genuinely cannot
        # declare a unit on the key - `value` is whatever field the rule
        # read - so the row carries the answer instead. Omitted rather
        # than null when the path names something the schema does not
        # describe, which is `UX-249`'s rule about absence: "no unit"
        # and "a unit nobody declared" are different facts.
        quantity = _schemas.quantity_for_path(path, ANALYZE_DOCUMENT)
        if quantity:
            row["quantity"] = quantity
        evidence.append(row)
    return {
        "claim": claim_id,
        "kind": kind,
        # Which document the paths above are relative to. Load-bearing
        # the moment a record travels: `compare/v1` carries the
        # candidate run's diagnosis chain, and its paths resolve
        # against that run's `analyze/v1`, not against the comparison
        # it is quoted inside.
        "document": ANALYZE_DOCUMENT,
        "evidence": evidence,
        "rule": dict(rule),
        **_published_queries(claim_id),
        "unpublished_inputs": list(unpublished),
    }


def attach(document: dict) -> dict:
    """Publish one record per claim in `document`, in place.

    Runs last in the report build, for the reason in the module
    docstring: a reference into a document is only checkable once the
    document exists.

    `UX-344`: **one list, not one copy per claim.** The record used to
    be written into the headline, into every finding, and - as a `see`
    path pointing back at the finding's copy - into every top action,
    which put the document's deepest shape inside the record it
    explains and gave the top action a third spelling of a reference it
    already carried. `headline.top_actions[].finding_id` and
    `findings[].id` are the claim ids; this is what they resolve into.
    """
    records = (
        [record(document["headline"], "diagnosis", "diagnosis", document)]
        if isinstance(document.get("headline"), dict)
        else []
    )
    records += [record(finding, finding.get("id"), "finding", document) for finding in document.get("findings") or []]
    document["provenance"] = records
    # `UX-368`: and on the finding itself, from the same table, in the
    # same pass. The mapping was published only on the record, and
    # `UX-344` moved the records out of the findings into one list -
    # after which `trace_context.js` read `finding.provenance
    # .trace_query` for four rounds against a payload that no longer
    # had it, and every Investigate button in the report was dead.
    #
    # Stamped here rather than in `findings.py` so the table stays in
    # one module and the record and the finding cannot disagree about
    # which query answers a claim.
    for finding in document.get("findings") or []:
        finding.update(_published_queries(finding.get("id")))
    return document


def _finding_by_id(document: dict, finding_id: Optional[str]):
    return next((f for f in document.get("findings") or [] if f.get("id") == finding_id), None)


def unresolved_references(document: dict) -> list[str]:
    """Every published reference that does not resolve - the guard's
    whole job, and a function rather than a test helper because a
    consumer deserves the same check.

    `UX-344`: a claim that resolves into nothing counts too. The list is
    keyed by claim id, so a `finding_id` or a finding with no record is
    the dangling reference the `see` path used to be.
    """
    dangling: list[str] = []
    published = {entry.get("claim") for entry in document.get("provenance") or []}
    for _claim, entry in claims(document):
        for cited in entry.get("evidence") or []:
            if not cited.get("resolved"):
                dangling.append(f"{entry['claim']}: {cited['path']}")
    for action in (document.get("headline") or {}).get("top_actions") or []:
        if action.get("finding_id") and action["finding_id"] not in published:
            dangling.append(f"headline.top_actions: {action['finding_id']} explains nothing")
    for finding in document.get("findings") or []:
        if finding.get("id") and finding["id"] not in published:
            dangling.append(f"findings: {finding['id']} explains nothing")
    return dangling


def for_claim(document: dict, claim_id: Optional[str]) -> Optional[dict]:
    """The published record for one claim id, or `None`.

    The lookup every consumer of a `finding_id` needs since `UX-344`
    stopped writing a copy of the record beside each id.
    """
    if not claim_id:
        return None
    for entry in document.get("provenance") or []:
        if entry.get("claim") == claim_id:
            return entry
    return None


def claims(document: dict):
    """`(claim, provenance)` for every published record, paired with the
    thing it explains, in the order the document lists them."""
    by_id = {"diagnosis": document.get("headline") or {}}
    for finding in document.get("findings") or []:
        by_id[finding.get("id")] = finding
    for entry in document.get("provenance") or []:
        claim = by_id.get(entry.get("claim"))
        if claim is not None:
            yield claim, entry


def render(provenance: dict, indent: str = "    ") -> list[str]:
    """The chain as text lines. One renderer for the terminal, so
    `--explain` and the page cannot word the same chain differently."""
    if not provenance or not provenance.get("rule"):
        return []
    lines = [f"{indent}why: {provenance['rule']['sentence']}"]
    rule = provenance["rule"]
    if rule.get("name"):
        lines.append(f"{indent}rule: {rule['name']} = {rule['threshold']} ({rule['comparison']}, {rule['module']})")
    for entry in provenance.get("evidence") or []:
        mark = "" if entry.get("resolved") else "  [unresolved]"
        lines.append(f"{indent}  {entry['path']} = {entry['value']}{mark}")
    for path in provenance.get("unpublished_inputs") or []:
        lines.append(f"{indent}  {path} = (computed, not published)")
    # `UX-448`: every grain, not only the first. A terminal reader who
    # is told one query exists has no way to learn the second one does.
    deeper = provenance.get("trace_queries") or ([provenance["trace_query"]] if provenance.get("trace_query") else [])
    if deeper:
        named = ", ".join(f"`{query}`" for query in deeper)
        lines.append(f"{indent}deeper: trace {'queries' if len(deeper) > 1 else 'query'} {named}")
    return lines
