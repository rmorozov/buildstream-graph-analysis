"""UX-190: the JSON outputs say what shape they are.

Field feedback: *"our analyze schema and other schemas evolved
considerably — maybe it's good idea to update them and have a command
line switch [to] output schemas [the] tool support[s] and produce[s] —
this can be later used to visualize json report."*

Round 20 ground-truthed the asymmetry. The **input** formats are
specified (`run-context/v9`, `graph/v9`, `trace/v9` in the spec's Part
32; `sources/v1` self-declares and is checked on load), and the
**output** JSON of `analyze`, `compare` and `blast` carried no version
field, had no schema anywhere in the repo, and was guarded only by
prose-consistency tests. The drift is not hypothetical: the round-19
range renamed a published compare field (`runs_outside_band` →
`edges_outside_band`) with nothing to signal it to a consumer.

**The rule** (also in the fixing guide): a field *rename or removal*
bumps the version; an *addition* does not. That is the usual contract,
and it is what lets a consumer pin `analyze/v1` and keep working while
the tool grows.

**What these schemas claim, and what they do not.** They pin the top
level: the keys that are always present, their types, and the `schema`
key itself. They deliberately do not describe every nested object -
`findings` alone has a dozen shapes across the analysis, and a schema
that tried to enumerate them would be a second implementation of the
renderer, drifting from the first. `additionalProperties` is true
everywhere, because additions are not breaking changes.

The renderers are built against this module, and a round-trip guard
validates the golden run's real output against the schema this module
produces - so a field removed from the payload without a matching
schema edit fails a test rather than a consumer.
"""

# UX-207: the diagnosis vocabulary is decided in `findings.py`,
# beside the ratio that decides it. Imported rather than restated,
# so the published enum and the value the pipeline emits are the
# same tuple - `UX-201`'s rule about closed sets, applied to the
# set this round adds. No cycle: `findings` reaches only
# `ingest.models` and `cache_effectiveness`, neither of which
# imports this module.
import re
from typing import Optional

from .findings import DIAGNOSES, READERS
from .schema_hints import (
    COLUMNS,
    COMMAND,
    DECOMPOSITION,
    DIRECTION,
    DISTRIBUTION,
    EXPLAINED_BY,
    GROWS,
    INLINE,
    INSTANT,
    INTERVAL,
    KEY_PATH,
    KEYED_BY,
    KEYED_BY_BINARY,
    KEYED_BY_ELEMENT,
    KEYED_BY_ELEMENTS,
    KEYED_BY_TASK_UID,
    LEAD,
    MARKERS,
    PRESETS,
    QUANTITIES,
    QUANTITY,
    QUESTION,
    RAIL,
    READERS_SERVED,
    RUNBOOK,
    SERIES,
    SEVERITY,
    UNDRAWN,
    VERDICT_KINDS,
    VERDICT_MARKERS,
    _check_hint,
    _distribution,
)
from .schema_hints import (
    DIMENSIONS as DIMENSIONS,
)
from .schema_hints import (
    DIRECTIONS as DIRECTIONS,
)
from .schema_hints import (
    INLINE_REASONS as INLINE_REASONS,
)
from .schema_hints import (
    MARKER_SHAPES as MARKER_SHAPES,
)
from .schema_hints import (
    PRESET_COLUMNS_MAX as PRESET_COLUMNS_MAX,
)
from .schema_hints import (
    PRESET_DIRECTIONS as PRESET_DIRECTIONS,
)
from .schema_hints import (
    RAILS as RAILS,
)
from .schema_hints import (
    READER_ROLES as READER_ROLES,
)
from .schema_hints import (
    ROLE as ROLE,
)
from .schema_hints import (
    ROLES as ROLES,
)
from .schema_hints import (
    SERIES_MIN_POINTS as SERIES_MIN_POINTS,
)
from .schema_hints import (
    _check_grows as _check_grows,
)

# UX-288: v2. Three fields were **removed** - `signals.critical_path`,
# `signals.leaf_analysis.leaves` and `structural.deferrability`'s two
# uid lists - each of which republished element membership already
# published beside it. The versioning rule below is explicit that a
# removal moves the version, and this is the case it was written for.
# `UX-341`: v3. Four spellings of three dimensions left the vocabulary
# and the keys that carried them were renamed with the unit they are
# now in - `measured_us`, `peak_rss_bytes`, `useful_share`,
# `occupancy_share`. Renames are removals, so this is a version move by
# the rule below and not an edit.
# `UX-344`: v4, and the largest move of the four. The `signals` and
# `structural` namespaces are **gone** - every table they held is a
# top-level key, `metrics` and `summary` renamed to `graph_metrics` and
# `graph_summary`, and the six element-keyed maps grouped under
# `elements`, the one table they always were. `provenance` is published
# once per claim at the top level instead of three times inside the
# claims that cite it, and `findings[].evidence.blast_radius` - a slice
# of a population published in full beside it - is gone by `UX-288`'s
# rule. Every one of those is a removal or a rename, which is what this
# version move is for.
# `UX-535`: v5, and one removal. `graph_summary` carried
# `total_elements`, `critical_path_length` and `max_parallelism`
# assigned from the same `StructuralMetrics` object `graph_metrics`
# publishes - one fact under two spellings in two sections, equal by
# construction on both fixtures. They are read from `graph_metrics`.
# `UX-641`: v6, and one key changing shape. `parallelism.levels` was an
# array of level *numbers* - always `[0 … n-1]`, the row number - and is
# an array of rows naming each level's members. A consumer indexing it
# as integers breaks, which is what a version move is for.
# `UX-1247`: v7 - `by_binary` is ranked rows of CPU, wall, calls and elements, not a calls map.
ANALYZE = "analyze/v7"
COMPARE = "compare/v2"
BLAST = "blast/v2"
STORE = "store/v1"

# `UX-297`'s convention, one level up: the ids a release still *reads*
# but no longer writes. An old store is full of files stamped with one,
# and the release that can open them has to be able to say so. `bga`
# reads a `v2` analyze document by name - the keys this item renamed
# resolve through `guessQuantity` rather than through a declaration, so
# an old snapshot still renders, with the fallback saying so.
SUPERSEDED = (
    "analyze/v6",
    "analyze/v5",
    "analyze/v4",
    "analyze/v3",
    "analyze/v2",
    "compare/v1",
    "blast/v1",
    "correlate/v1",
)
# UX-234: the store as a distribution rather than as a list. Beside
# `store/v1` rather than inside it: a listing is one row per snapshot
# and this is one row per *host class*, and a consumer wanting the
# trend should not have to skip an aggregate to reach it.
STORE_AGGREGATE = "store-aggregate/v1"
# UX-230: the projected build for a chosen subset of fixes. Its own
# document because it answers a *question a reader asked*, not a
# property of the run - two selections over one run are two answers.
WHATIF = "whatif/v1"

# `UX-339`: the capacity sweep. `UX-328` found it as the one printed
# document with no id at all - and `bga sweep --schema` answering
# `analyze/v2` for a document with **none** of that contract's four
# required keys, which is a confidently wrong answer rather than a
# missing one.
SWEEP = "sweep/v1"
# UX-215: the two-plane join, which `bga correlate --format json` has
# emitted since UX-51 as an unversioned blob. Everything in it was
# already computed and already correct; what it lacked was a contract,
# so `bga view` could not serve it, CI could not gate on it and no
# consumer could validate it.
CORRELATE = "correlate/v2"
# `UX-613`: the queueing model's answer. `UX-595` built it and printed
# it, and refused `--format json` because an unstamped payload is what
# `UX-190` stops. Its own document rather than a block inside
# `store-aggregate/v1`: that one is the store's measured distribution
# and this is a *model over* it, with an operator-declared arrival rate
# and ten named assumptions the fact base does not carry.
CAPACITY_MODEL = "capacity-model/v1"
# UX-1078: bga's own cost after the build, written beside the capture.
TAIL = "tail/v1"
# UX-904: N separate variant builds priced against one junctioned invocation.
JUNCTION_COST = "junction-cost/v1"
# UX-1807: which rebuilds came out identical under a new key, and the build time above them.
CUTOFF = "cutoff/v1"
# UX-1800: how often each element's cache key changes, replayed from the project's git log.
CHURN = "churn/v1"
# UX-1804: how often a source repository's interface files change, and which are version stamps.
INTERFACE_CHURN = "interface-churn/v1"
# UX-1815: the changes to a project's graph, ranked by gain over cost.
MOVES = "moves/v1"
# UX-4008: what each release costs to build, and the elements that moved since the one before.
RELEASE_TREND = "release-trend/v1"
REFUSAL = "refusal/v1"

#: `UX-408`: **what `serialized_pairs` is**, written once.
#:
#: The computation (`bga/structural/batching.py`) collects pairs that
#: are **not** independent - same dependency chain - so a reader can see
#: *why* two elements were not batched. The terminal said exactly that.
#: The schema description the page renders said the opposite:
#:
#:     "Pairs that ran one after the other with nothing forcing the
#:      order."
#:
#: A page reader was told these pairs are unforced serialization - free
#: wins - when the computation selected them *because* the order is
#: forced, and would have gone off to "fix" pairs the tool knows cannot
#: be batched. The viewer and the terminal disagreed about the same rows
#: at the caption level, which is the page's own never-disagree property
#: broken.
#:
#: One string, imported by both, rather than a pinned pair: two copies
#: held equal by a guard can still both be edited, and this one drifted
#: for as long as it existed.
#: Short enough to be a terminal caption and a page description both,
#: which is what keeps it one string rather than two that agree today.
SERIALIZED_PAIRS_MEANING = "Pairs on the same dependency chain, so not independently batchable."

# The key that carries the version, and the first key of every payload -
# a consumer reading a truncated or streamed document sees it before it
# sees anything it would have to interpret.
VERSION_KEY = "schema"


def _document(
    name: str,
    title: str,
    required: dict[str, str],
    description: str,
    optional: Optional[dict[str, str]] = None,
    hints: Optional[dict[str, dict]] = None,
    always_written: tuple[str, ...] = (),
) -> dict:
    """A top-level object schema: `schema` plus the always-present keys.

    `required` maps a key to its JSON Schema type name, or to `""` for a
    key whose type genuinely varies (a metric that is a number when
    measured and `null` when not).

    `hints` maps a key to its view-hints (`UX-193`), merged into that
    key's subschema. They are annotations: JSON Schema ignores keywords
    it does not know, so a hinted document validates exactly as an
    unhinted one did.

    `always_written` is `UX-629`'s third state, published as
    `bga:always_written`: a key the emitter writes on every document but
    that is *not* `required`, because entering `required` under a live
    id stops a document a consumer already wrote from validating. The
    guarantee is the emitter's and is guarded against the real payload;
    the annotation is how `--schema` says so.
    """
    properties: dict[str, dict] = {
        VERSION_KEY: {"const": name, "description": "The shape of this document."},
    }
    for key, kind in {**required, **(optional or {})}.items():
        properties[key] = {} if not kind else {"type": [kind, "null"]}
    for key, hint in (hints or {}).items():
        # A hint for a key the document does not declare is a typo, and
        # a silent one - the renderer would simply never see it.
        if key not in properties:
            raise KeyError(f"{name}: view-hint for unknown key {key!r}")
        _check_hint(name, key, hint)
        properties[key].update(hint)
    for key in always_written:
        # Declared-but-not-required is the whole claim; either mistake
        # makes the annotation a lie the guard would have to catch.
        if key not in properties:
            raise KeyError(f"{name}: always_written names undeclared {key!r}")
        if key in required:
            raise ValueError(
                f"{name}: {key!r} is required, so always_written says nothing — the point of it is a key that is not"
            )
    document = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": title,
        "description": description,
        "type": "object",
        "properties": properties,
        "required": [VERSION_KEY] + list(required),
        # A *permitted* addition is not a breaking change; a key
        # entering `required` under a live id is (`UX-629`).
        "additionalProperties": True,
    }
    if always_written:
        document["bga:always_written"] = list(always_written)
    return document


# `analyze` is the one output with a variable key set: the section
# subcommands (`bga floors`, `bga graph`, ...) emit a *projection* of the
# same document, and `findings` is omitted rather than empty when there
# is nothing to conclude. So the schema requires only what every analyze
# document carries and types the rest as optional.
_ANALYZE_REQUIRED = {
    "run_id": "string",
    "total_duration_us": "",
    # Which projection this is: `null` for the full report, otherwise the
    # section name. Added by UX-190 precisely so a consumer can tell a
    # missing key ("this is `bga floors`") from a missing key ("the field
    # was removed").
    "section": "string",
}

_ANALYZE_OPTIONAL = {
    "findings": "array",
    # `UX-372`: the index over `findings[].reader`.
    "readers": "array",
    "floors": "object",
    "attribution": "object",
    "attribution_hints": "object",
    "occupancy": "object",
    # `UX-344`: what `signals` and `structural` held, each on its own.
    # The order is the order the page reads them in, which is the order
    # a lifted key was declared in inside the namespace it left.
    "elements": "object",
    "element_duration_distribution": "object",
    "blast_radius_distribution": "object",
    "fan_in_distribution": "object",
    "critical_path_detail": "array",
    "optimization_horizon": "array",
    "latent_heavies": "array",
    "wall_clock_share_us": "object",
    "task_durations_us": "object",
    "cache": "object",
    "ready_queue": "object",
    "fetch_build_overlap": "object",
    "joint_saving": "object",
    "leaf_analysis": "object",
    "graph_metrics": "object",
    "graph_summary": "object",
    "deferrability": "object",
    "parallelism": "object",
    "bottleneck": "object",
    "sensitivity": "object",
    "serialization_point_risks": "array",
    "batch_opportunities": "object",
    "consolidation_candidates": "array",
    # `UX-344`: one record per claim, beside the claims that carry ids
    # into it. Optional for the reason `producer` is: a section report
    # is not a full document and carries none.
    "provenance": "array",
    "document_shape": "object",
    "utilisation": "object",
    "confidence": "object",
    "violations": "array",
    "capacity_verdict": "object",
    # UX-275: and what the capacity *should* be, which is the question
    # `UX-09` opened this backlog with. Present only when `--plane2` was
    # given, because the recommendation rests on measured cores-busy and
    # a host core count; an addition, so no version bump (`UX-190`).
    #
    # Here rather than beside `memory_envelope` in `correlate/v1`: that
    # document is the per-element join, one row per element, and a
    # run-level recommendation is not a row of it. This one intersects
    # the Plane 1 sweep with Plane 2's draw, and `capacity_verdict` -
    # "was the capacity right?" - is already here for it to sit beside.
    "capacity_recommendation": "object",
    # UX-1254: on every full report; with one plane it carries its absence sentence.
    "agent_sizing": "object",
    # UX-676: the same axis in cores rather than job slots, and the two
    # populations of window that violate it. Not gated on Plane 2 the
    # way `capacity_recommendation` above is - the host is sampled on
    # every capture (`UX-675`), so gating would hide this on exactly the
    # captures that have nothing else. Optional because a capture taken
    # before `UX-675` has no CPU series, and the section then carries a
    # named `absence` rather than being absent.
    "utilization_envelope": "object",
    "underutilized_intervals": "array",
    "overcommitted_intervals": "array",
    # `UX-4481`: absent where the run built nothing.
    "build_over_time": "object",
    # `UX-740`: the durations this run's epsilon grid could not express.
    # Absent when it expressed all of them - a fact about the run, so it
    # sits with the run-dependent keys below rather than the pinned ones.
    "duration_resolution": "object",
    "run_instance": "object",
    # UX-249: which build of `bga` wrote this document, and the contract
    # set it had. An *addition*, so no version bump - UX-190's rule.
    # Optional rather than required because a section report is not a
    # full document and does not carry it, and because declaring it
    # required would make every pre-UX-249 archived payload fail
    # validation, which is the opposite of what recording provenance is
    # for.
    "producer": "object",
    # `UX-1073`: what the analysis was computed from; `compare` reuses a
    # published one only when it matches. An addition, so no bump.
    "fingerprint": "object",
    "resource_blast": "object",
    # UX-1327: the run by junction prefix - an addition, so `analyze/v7` does not bump.
    "by_junction": "object",
    # UX-193 found these two by serving a *real* capture: both are
    # present on every run with Plane 1 wrapper data, and absent from
    # `tests/fixtures/golden/`, so UX-190's round-trip guard - which
    # runs against the golden fixture - had never seen them. Declared
    # here as an addition (UX-190's rule: additions do not bump the
    # version), and the guard now also validates a real capture.
    "pipeline_overhead": "object",
    "timestamp_agreement": "object",
    # UX-202: present only when a Plane 2 report was in hand.
    "plane2_coverage": "object",
    # UX-329: present only when Plane 2 is *absent*, saying which of the
    # three absences it is. Additive, so `analyze/v2` does not bump.
    "plane2_absence": "string",
    # UX-215: the two-plane join, present when `--plane2` was given.
    # Same rows as `correlate/v1`'s `elements`, from the same function.
    "element_join": "array",
    "element_join_coverage": "object",
    # `UX-370`: what Plane 2 saw the build run, in calls and in CPU.
    # Projected from the Plane 2 report beside the join, so present on
    # exactly the runs the join is - additive, so `analyze/v4` does not
    # bump. `UX-1247` made `by_binary` rows: `analyze/v7`.
    "by_binary": "array",
    "binary_cost": "array",
    "configure_phase": "object",
    # `UX-383`: the run-level halves of the three blocks `UX-370` left
    # in the terminal. Their per-element halves are fields on an
    # `element_join` row, by `UX-382`'s placement rule - which is also
    # what keeps one population from being drawn four times.
    "cpu_time": "object",
    "peak_memory": "object",
    "resource_pressure": "object",
    # `UX-407`: the one paragraph that names a whole restructuring -
    # the never-read edges, the elements they chain, and a replay of
    # this run without them. Computed by the same join as
    # `element_join` and published by `correlate/v2` under this name,
    # in the same shape: two contracts carrying one finding, not two
    # findings. Present on exactly the runs the join is - additive, so
    # `analyze/v4` does not bump (`UX-190`).
    "restructuring": "array",
    # UX-207: what to fix first, and what it is worth.
    "headline": "object",
    "next_steps": "array",
    # UX-847: the pool's own record, present only when `--plane2`'s
    # report carries a mode - additive, so `analyze/v6` does not bump.
    "jobserver": "object",
}

# What a *full* `bga analyze --format json` of a normal run contains.
# Not part of the schema - a projection would fail it - but pinned here
# and asserted against the golden run, because this is the list a field
# rename silently shortens. `edges_outside_band` (renamed from
# `runs_outside_band` one round before this item was filed) is the case
# in point.
# UX-229: the chain behind one claim. One shape, because a consumer that
# learns to read one has learned to read all of them.
#
# `UX-344`: and one *place*. It used to be nested in each of the three
# claims that carry one - the diagnosis, every finding, every top action
# - which put the deepest shape in the document (six levels, 81 leaves
# on `macro_micro`) inside the record it explains, and wrote the top
# action's chain as a `see` path into the finding's copy. This is the
# item schema of the published `provenance` list now: one record per
# claim, and the claim carries the id it already carried.
_PROVENANCE = {
    "description": "Why this claim is made: the published fields it was "
    "read from, the rule that fired, and the trace query "
    "that deepens it. References into this same document "
    "rather than copies, so a reader can follow them.",
    "properties": {
        "claim": {"description": "Which claim this explains — a finding id, or `diagnosis` for the headline."},
        "kind": {
            "description": "Where the claim is published: "
            "`diagnosis` for the headline, `finding` "
            "for a row of `findings`."
        },
        "document": {
            "description": "The schema of the document every "
            "path below walks. Load-bearing the "
            "moment a record travels: "
            "`compare/v1` carries the candidate "
            "run's chain, whose paths resolve "
            "against that run's `analyze/v1`."
        },
        "evidence": {
            GROWS: False,
            "maxItems": 12,
            "description": "Each field this claim was read from, as a "
            "path into this document and the value found "
            "there. A quotation, not a second publication: "
            "where this names a quantity the finding's own "
            "`evidence` also carries, the finding's is the "
            "one to believe, and a guard holds the two "
            "equal.",
            "items": {
                "type": "object",
                "properties": {
                    "path": {
                        "description": "A path into this document: "
                        "dotted keys, `[i]` for a list "
                        "index, `[key=value]` for the "
                        "one list entry matching it."
                    },
                    "quantity": {
                        "enum": list(QUANTITIES),
                        "description": "The unit of `value`, resolved "
                        "from `path`. Here rather than on "
                        "`value` because a provenance row "
                        "carries whatever field the rule "
                        "read, so no single declaration "
                        "on the key could be right. "
                        "Absent where the "
                        "path names something the schema "
                        "does not describe.",
                    },
                    "value": {
                        "description": "What that path held when the "
                        "report was written. Present "
                        "for a scalar only — see "
                        "`elided`."
                    },
                    "elided": {
                        "description": "The shape of what the path held, "
                        "where that was a container — "
                        "`object[1202]`, `array[15]` — and "
                        "`value` is absent. A record cites "
                        "this document; copying a "
                        "population into it would publish "
                        "that population twice — the same "
                        "defect fixed one level up. "
                        "Follow the path instead."
                    },
                    "resolved": {
                        "description": "False where the path did "
                        "not resolve — published "
                        "rather than dropped, so a "
                        "broken reference is "
                        "visible instead of "
                        "absent."
                    },
                },
                "required": ["path", "resolved"],
            },
        },
        "rule": {
            # `UX-610`: three words until this document put the shape at
            # a top level the popover guard walks.
            "description": "What decided this claim: the constant that "
            "fired, its live value, and the comparison "
            "in words.",
            "properties": {
                "name": {
                    "description": "The constant that decided it, or "
                    "null where the claim has no "
                    "threshold — which is a different "
                    "statement from a threshold of "
                    "zero."
                },
                "threshold_quantity": {
                    "enum": list(QUANTITIES),
                    "description": "The unit of `threshold`, resolved from "
                    "the observed field it is compared "
                    "against. Absent where the rule "
                    "compares against a quantity the "
                    "finding computes rather than "
                    "publishes.",
                },
                "threshold": {
                    "description": "That constant's value, read "
                    "live: change the constant and "
                    "this changes with it. A "
                    "two-element `[low, high]` "
                    "list where `comparison` is "
                    "`banded`, a scalar otherwise.",
                    GROWS: False,
                    "maxItems": 2,
                    "items": {},
                },
                "comparison": {
                    "description": "How the observed value was "
                    "compared: `>=`, `<`, `>`, "
                    "`banded`, or `present` for a "
                    "claim with no threshold."
                },
                "observed_path": {"description": "Where the compared value is published, when it is."},
                "sentence": {
                    "description": "The comparison in words — one "
                    "wording, so the terminal, the "
                    "page and the CI comment cannot "
                    "explain one claim three ways."
                },
                "module": {"description": "The file the threshold is defined in."},
            },
            "required": ["comparison", "sentence"],
        },
        "trace_query": {
            "description": "The `questions.js` query id that "
            "deepens this claim in the timeline, "
            "or null where none does."
        },
        # `UX-448`: the other grains, where the claim has any. Omitted
        # rather than restated on the nineteen claims that offer one
        # query - its absence is the fact "this claim has one grain",
        # and publishing `[trace_query]` on every record would be the
        # field beside it spelled twice.
        "trace_queries": {
            "type": "array",
            GROWS: False,
            "maxItems": 4,
            "items": {"type": "string"},
            "description": "Every query that deepens this claim, best "
            "first, when there is more than one. "
            "The first is the one query the claim names. Absent "
            "where the claim offers a single grain.",
        },
        "unpublished_inputs": {
            GROWS: False,
            "maxItems": 8,
            "items": {"type": "string"},
            "description": "Fields this claim was genuinely drawn from "
            "that this document does not carry. Named "
            "rather than omitted: silence would read as "
            "no gap.",
        },
    },
    "required": ["claim", "kind", "document"],
}


_CAPACITY_MODEL_REQUIRED = {
    "project": "string",
    "builders": "integer",
    "arrivals_per_day": "number",
    "excluded_runs": "integer",
    "host_classes": "array",
    # Always written, `null` where nothing was refused - the same rule
    # `queue_seam` landed under: an absent key has to keep meaning "the
    # producer had never heard of this".
    "refusal": "object",
}

_CAPACITY_MODEL_HINTS = {
    "project": {
        "description": "The store this model was read from. "
        "The model and the fact base "
        "(`store-aggregate/v1`) describe the same "
        "snapshots by construction."
    },
    "builders": {
        QUANTITY: "count",
        "description": "Concurrent builds the fleet can serve — the `c` "
        "of the M/G/c queue, and the number this whole "
        "document is a function of.",
    },
    "arrivals_per_day": {
        QUANTITY: "rate_per_day",
        "description": "Builds arriving per day. **Declared, not "
        "measured**: a store records when builds ran, "
        "not when they were asked for, so this is the "
        "operator's own number, and every figure "
        "that rests on it says it was declared.",
    },
    "excluded_runs": {
        QUANTITY: "count",
        "description": "Captures left out of every service time below — "
        "failed, interrupted, suspended or unfinished. "
        "Counted rather than dropped silently, so a "
        "thin model says why it is thin.",
    },
    "host_classes": {
        QUESTION: 'How long would a build wait?',
        RAIL: "act",
        "description": "One entry per host class, never blended: a "
        "queue over two service times is two queues, so "
        "each class is modelled as if it served the "
        "whole arrival stream and no fleet-wide number "
        "is published.",
        "items": {
            "properties": {
                "host_class": {"description": "The machine class these runs were measured on, from the host manifest."},
                "runs": {
                    QUANTITY: "count",
                    "description": "Finished runs on this class — the "
                    "sample the service time below is "
                    "the first two moments of.",
                },
                "service": {
                    "properties": {
                        "samples": {
                            QUANTITY: "count",
                            "description": "How many durations the two moments were computed from.",
                        },
                        "mean_us": {
                            QUANTITY: "duration_us",
                            "description": "The mean service time. The "
                            "*mean*, not the "
                            "median: waiting is a "
                            "function of the mean and "
                            "the spread around it.",
                        },
                        "stdev_us": {
                            QUANTITY: "duration_us",
                            "description": "The sample standard deviation of those durations.",
                        },
                        "cv2": {
                            QUANTITY: "ratio",
                            "description": "The squared coefficient of "
                            "variation — the one shape "
                            "number Allen-Cunneen needs, "
                            "and how far this store sits "
                            "from the exponential "
                            "service M/M/c assumes "
                            "(1.0).",
                        },
                    },
                },
                "answers": {
                    "description": "One figure per question the model "
                    "answers, each carrying the "
                    "assumptions its own arithmetic "
                    "used — recorded where they entered "
                    "the computation, so a number cannot "
                    "acquire one this list does not "
                    "carry.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"description": "Which figure this is: utilization, wait or queue length."},
                            "quantity": {
                                "enum": list(QUANTITIES),
                                "description": "The unit of `value`. "
                                "Here rather than on "
                                "`value` because one "
                                "list carries three "
                                "different quantities, "
                                "so no declaration on "
                                "the key could be right.",
                            },
                            "value": {"description": "The figure, in the unit `quantity` names."},
                            "assumes": {
                                "type": "array",
                                "description": "The assumption ids this "
                                "figure rests on, in the "
                                "order the arithmetic "
                                "touched them.",
                            },
                        },
                        "required": ["name", "quantity", "value", "assumes"],
                    },
                },
                "shortfall": {
                    "description": "Why this class was not modelled at "
                    "all: too few finished runs for a "
                    "service time to mean anything. "
                    "`null` where it was modelled.",
                    "properties": {
                        "have": {QUANTITY: "count", "description": "Finished runs this class has."},
                        "need": {
                            QUANTITY: "count",
                            "description": "Finished runs a service time needs before one is computed.",
                        },
                    },
                },
                "refusal": {
                    "description": "Why a figure this class would "
                    "otherwise carry is absent — an "
                    "unstable queue publishes no wait, "
                    "because a finite one would be a "
                    "number about a system that never "
                    "reaches equilibrium. `null` where "
                    "nothing was refused."
                },
            },
        },
    },
    "refusal": {
        "description": "Why no fleet-wide answer is published: this "
        "store holds more than one host class. `null` "
        "where it holds one.",
        "properties": {
            "check": {"description": "Which check refused, as an id a consumer can key on."},
            "classes": {QUANTITY: "count", "description": "How many host classes the store holds."},
            "sentence": {
                "description": "The refusal in words — one "
                "wording, so the terminal and a "
                "consumer cannot explain it two "
                "ways."
            },
        },
    },
}

_SWEEP_REQUIRED = {
    "resource": "string",
    "sweeps": "array",
    "knee_points": "object",
    "monotonicity_violations": "array",
    "capacity_model_caveat": "string",
    "calibration_capacities": "array",
    # UX-678: always written, `{}` when the sweep had no measured peak
    # RSS and host RAM to check - same convention as `knee_points`.
    "memory_knee_points": "object",
    "binding_constraints": "object",
}

_SWEEP_HINTS = {
    "resource": {
        "description": "The resource whose capacity was swept — "
        "`PROCESS`, `DOWNLOAD` or `UPLOAD`. One "
        "sweep answers about one of them."
    },
    "sweeps": {
        # `prove`: the sweep is the evidence behind a capacity
        # recommendation, not the recommendation itself.
        RAIL: "prove",
        QUESTION: "What does more capacity buy?",
        COLUMNS: [
            {"key": "capacity", "title": "Capacity"},
            {"key": "makespan_us", "title": "Makespan", "quantity": "duration_us"},
            {"key": "normalized_improvement", "title": "Improvement", "quantity": "ratio"},
        ],
        "items": {
            "properties": {
                # The vector itself, keyed by resource name: `UX-404`
                # again, one level in.
                "capacity": {"additionalProperties": {QUANTITY: "count"}},
            },
        },
        "description": "One row per capacity tried: the full capacity "
        "vector at that point, the makespan the replay "
        "produced, and what that capacity bought over the "
        "one before it. The normalized improvement is a "
        "*step* gain, not a total — reading it as a total "
        "is the mistake the column exists to prevent.",
    },
    "knee_points": {
        # `UX-404`: a map keyed by resource name, so its values cannot be
        # named in `properties`. A capacity is a number of concurrent
        # jobs - `count`, the same unit the vector inside a sweep row
        # carries.
        "additionalProperties": {QUANTITY: "count"},
        "description": "Per resource, the capacity past which more buys "
        "little. Absent for a resource with no knee, "
        "which is a different answer from a knee at the "
        "minimum.",
    },
    "monotonicity_violations": {
        "description": "Capacities where the makespan got *worse* as "
        "capacity rose. The replay model says that cannot "
        "happen, so each one is a hole in the model rather "
        "than a finding about the build — published so a "
        "reader can see the model failing rather than "
        "trust a number it produced."
    },
    "capacity_model_caveat": {
        "description": "What this projection does not model, published "
        "with every answer so a figure that travels keeps "
        "its assumption attached: the replay replays each "
        "task's already-observed duration and does not "
        "model CPU contention rising with concurrency."
    },
    "calibration_capacities": {
        "description": "The capacities that had real measurements behind "
        "them, when a contention calibration was supplied. "
        "Empty means every point is a projection — the "
        "difference between a curve with data in it and "
        "one without."
    },
    "memory_knee_points": {
        # Same shape as `knee_points`: a map keyed by resource name, so
        # its values cannot be named in `properties`.
        "additionalProperties": {QUANTITY: "count"},
        "description": "Per resource, the largest swept "
        "capacity whose own replayed schedule's concurrent "
        "elements' peak RSS still fit host RAM — `{}` "
        "unless `--plane2` supplied both a measured peak "
        "RSS per element and a host memory total. `0` is a "
        "real answer (no capacity fits); it is present "
        "then, unlike the graph's knee.",
    },
    "binding_constraints": {
        "description": "Per resource, which of the sweep's own "
        "two capacities — the graph's knee or "
        "the memory knee — is the tighter one, as "
        "`{name, builders}`. `{}` under the same condition "
        "as the memory knee."
    },
}


_CHURN_COUNT = {QUANTITY: "count"}
_CHURN_TIME = {QUANTITY: "duration_us"}

_CHURN_REQUIRED = {
    "head": "string",
    "graph": "object",
    "upper_bound": "string",
    "unreadable": "array",
}

#: A history document carries all but `diff`; `--diff` carries `diff` alone.
_CHURN_OPTIONAL = {
    "window": "object",
    "commits": "object",
    "elements": "array",
    "landings": "array",
    "couplings": "array",
    "rebuild_cost": "object",
    "diff": "object",
}

_CHURN_HINTS = {
    "head": {"description": "The commit checked out, whose `.bst` files the graph is read from."},
    "graph": {
        "description": "Today's graph, applied to the whole window.",
        "properties": {
            "convention": {"description": "Where the graph replayed over the window comes from."},
            "path": {"description": "The project's directory inside its git checkout."},
            "options": {"description": "Each project option as resolved: `--option`, else its default."},
            "targets": {"description": "The elements the population is closed under; empty means every element."},
            "element_count": {
                **_CHURN_COUNT,
                "description": "Elements in the population. Junctions and links are not in it.",
            },
        },
    },
    "upper_bound": {"description": "What the figures count too much of, and why."},
    "unreadable": {
        "description": "Every include, condition, element, source or dependency that could not be read, by name. "
        "A condition that cannot be evaluated is taken as true.",
        "items": {
            "properties": {
                "kind": {"description": "`element`, `include`, `condition`, `source` or `dependency`."},
                "name": {"description": "The file, the condition's text, the element or the reference."},
                "reason": {"description": "Why the reader could not read it."},
            }
        },
    },
    "window": {
        QUESTION: "Which history was replayed?",
        "description": "History only: from `since` to HEAD.",
        "properties": {
            "since": {"description": "The instant the window opens, resolved."},
            "from": {"description": "`default` (365 days before HEAD), `date` or `revision`."},
            "since_commit": {"description": "The revision `--since` named, when it named one."},
            "until": {"description": "When HEAD was committed, where the window ends."},
            "days": {**_CHURN_COUNT, "description": "The window's length in whole days."},
            "truncated": {"description": "A shallow clone's boundary commit was dropped."},
        },
    },
    "commits": {
        "description": "History only: every non-merge commit read, and where it went.",
        "properties": {
            "read": {**_CHURN_COUNT, "description": "Non-merge commits in the window."},
            "merges_skipped": {**_CHURN_COUNT, "description": "Merge commits in the window, not read."},
            "not_judged": {
                **_CHURN_COUNT,
                "description": "Commits set apart: they change keys the changed files do not name.",
            },
            "not_judged_reasons": {
                "description": "The commits set apart, counted by reason.",
                "items": {
                    "properties": {
                        "reason": {"description": "What the commits changed that set them apart."},
                        "commits": {**_CHURN_COUNT, "description": "How many commits, for this reason."},
                    }
                },
            },
            "replayed": {**_CHURN_COUNT, "description": "The commits read, less those set apart."},
            "outside_project": {
                **_CHURN_COUNT,
                "description": "Replayed commits with no file inside the project.",
            },
            "keying_nothing": {**_CHURN_COUNT, "description": "Replayed commits whose files key no element."},
            "keying": {**_CHURN_COUNT, "description": "Replayed commits that re-keyed at least one element."},
            "touching_gone_paths": {
                **_CHURN_COUNT,
                "description": "Replayed commits naming a path today's checkout no longer has.",
            },
            "half": {**_CHURN_COUNT, "description": "Half the population, rounded up."},
            "rekeying_half": {**_CHURN_COUNT, "description": "Commits that re-keyed at least `half` elements."},
            "rekeyed_builds": {**_CHURN_COUNT, "description": "Re-keyed elements summed over the commits."},
        },
    },
    "elements": {
        QUESTION: "How often does each element's key change?",
        "description": "History only: one row per element, by name.",
        "items": {
            "properties": {
                "name": {"description": "The element, as BuildStream names it."},
                "kind": {"description": "The element's BuildStream plugin kind."},
                "direct_commits": {
                    **_CHURN_COUNT,
                    "description": "Commits that changed a file feeding its own key.",
                },
                "rekeyed_commits": {
                    **_CHURN_COUNT,
                    "description": "Commits that re-keyed it, directly or through a dependency.",
                },
                "reach": {
                    **_CHURN_COUNT,
                    "description": "Other elements a change of its own re-keys.",
                },
                "edited_through": {
                    "description": "The other file most of those commits changed, an include it reads or a source it "
                    "stages, with how many of them did. Null where its own file has at least half.",
                    "properties": {
                        "path": {"description": "The file, from the project's root."},
                        "commits": {**_CHURN_COUNT, "description": "How many commits of the range changed it."},
                    },
                },
            }
        },
    },
    "landings": {
        "description": "History only: the commits that re-keyed something, newest first. One commit's full set "
        "is `--diff COMMIT^!`.",
        "items": {
            "properties": {
                "commit": {"description": "The commit that was replayed."},
                "committed": {"description": "When that commit was committed."},
                "keyed": {
                    "description": "The elements whose keys its files feed. A junction or link is named only "
                    "when they feed no element of the population."
                },
                "rekeyed": {**_CHURN_COUNT, "description": "Elements the commit re-keyed in all."},
                "widest": {"description": "The `keyed` entry that reaches most, then the first name."},
            }
        },
    },
    "couplings": {
        QUESTION: "Where does a narrow element's change re-key far more than it needs to?",
        "description": "History only: ties that carry a change further than the element it was made for, most "
        "builds saved first. Each is cut alone and its wide side then never moves, so a saving is an upper bound "
        "and two savings do not add.",
        "items": {
            "properties": {
                "shape": {
                    "description": "A shared file: elements read one file. A build tool: an element build-depends on "
                    "one edited more often than itself. The same source: an element needs, at run time, another "
                    "whose first source is its own repository."
                },
                "paths": {"description": "Shared file: the file, or several with exactly the same readers."},
                "sharers": {"description": "Shared file: the elements that read it."},
                "widest": {"description": "Shared file: the readers given a copy of their own by the cut."},
                "dependency": {"description": "Build tool or same source: the element depended on."},
                "element": {"description": "Build tool or same source: the element whose dependency is cut."},
                "element_commits": {**_CHURN_COUNT, "description": "Commits that keyed the element directly."},
                "commits": {
                    **_CHURN_COUNT,
                    "description": "Commits that changed the shared file, or keyed the dependency directly.",
                },
                "saved_builds": {
                    **_CHURN_COUNT,
                    "description": "Re-keyed builds of the whole window that the cut would have spared: for an edge, "
                    "of every commit that reached the dependency too.",
                },
                "reach": {
                    **_CHURN_COUNT,
                    "description": "Elements one change re-keys: of the file, its readers included; of "
                    "the dependency, itself excluded.",
                },
                "reach_cut": {**_CHURN_COUNT, "description": "The same, with the tie cut."},
            }
        },
    },
    "rebuild_cost": {
        QUESTION: "Whose changes cost the most build time?",
        "description": "History only: per commit the union of what it re-keyed, counted under its widest keyed "
        "element. Time is `--run`'s measured build time and is absent, never 0, where nothing is measured.",
        "properties": {
            "classes_from": {"description": "`default` name rules, or `project.conf`'s `bga-cause-classes`."},
            "not_priced": {"description": "Why there is no time: no run, or nothing re-keyed was built in it."},
            "classes": {
                "description": "The window's cost by cause class of the widest keyed element.",
                "items": {
                    "properties": {
                        "name": {"description": "The class."},
                        "commits": {**_CHURN_COUNT, "description": "Commits counted under the class."},
                        "rekeyed_builds": {**_CHURN_COUNT, "description": "Elements those commits re-keyed."},
                        "priced_builds": {**_CHURN_COUNT, "description": "Of those, the ones the run measured."},
                        "build_us": {**_CHURN_TIME, "description": "Measured build time of the priced ones."},
                    }
                },
            },
            "run": {"description": "The run directory whose build times are replayed."},
            "priced_elements": {**_CHURN_COUNT, "description": "Elements of the population the run built."},
            "priced_builds": {**_CHURN_COUNT, "description": "Re-keyed builds the run measured."},
            "build_us": {**_CHURN_TIME, "description": "Measured build time of the priced builds."},
            "causes": {
                "description": "With `--run`: one row per widest keyed element, most measured time first.",
                "items": {
                    "properties": {
                        "name": {"description": "The element the commits are counted under."},
                        "class": {"description": "Its cause class."},
                        "commits": {**_CHURN_COUNT, "description": "Commits counted under it."},
                        "rekeyed_builds": {**_CHURN_COUNT, "description": "Elements those commits re-keyed."},
                        "priced_builds": {**_CHURN_COUNT, "description": "Of those, the ones the run measured."},
                        "build_us": {**_CHURN_TIME, "description": "Measured build time of the priced ones."},
                    }
                },
            },
            "unpriced": {"description": "Elements the run did not build, re-keyed in most commits first."},
            "absent": {"description": "Elements the run has tasks for that the checkout does not."},
        },
    },
    "diff": {
        QUESTION: "What does this change re-key?",
        "description": "One change set's answer, with `--diff` only.",
        "properties": {
            "range": {"description": "The range asked for, or `-` for paths read from stdin."},
            "judged": {"description": "False when the change cannot be mapped, so every element is listed."},
            "not_judged_reason": {"description": "What the change touched that made it so."},
            "files": {**_CHURN_COUNT, "description": "Changed files read from the range or stdin."},
            "elements": {"description": "The elements the change re-keys, sorted."},
            "ends_at": {"description": "The commit the range ends at when it is not HEAD."},
            "against": {"description": "What a `REV^!` of a merge or of a first commit was compared with."},
            "unmatched": {**_CHURN_COUNT, "description": "Listed paths that match nothing in the project."},
        },
    },
}


_JUNCTION_US = {QUANTITY: "duration_us"}

_CUTOFF_REQUIRED = {
    "runs": "array",
    "convention": "string",
    "assumptions": "array",
    "refusals": "array",
    "cutoff": "object",
}

_CUTOFF_COUNT = {QUANTITY: "count"}

_CUTOFF_HINTS = {
    "runs": {
        "description": "The two builds, baseline first, and how many artifacts of each could be read.",
        "items": {
            "properties": {
                "role": {"description": "`baseline` or `candidate`."},
                "run": {"description": "The run directory read."},
                "run_id": {
                    "description": "Its identity hash. Two builds of one uncommitted tree share it, so it does "
                    "not tell the pair apart."
                },
                "elements": {**_CUTOFF_COUNT, "description": "Elements in its graph."},
                "artifacts_read": {**_CUTOFF_COUNT, "description": "Of those, how many artifacts were read."},
                "artifacts_from": {
                    "description": "`capture`: digests recorded at capture time. `cache`: an older capture's, "
                    "read now from the cache directory it names."
                },
            }
        },
    },
    "convention": {"description": "What `identical` compares, and that this is a replay over two real builds."},
    "assumptions": {
        "description": "Every assumption a figure uses, by id; the text renderer tags each figure with its id.",
        "items": {
            "properties": {
                "id": {"description": "The name a figure cites."},
                "text": {"description": "The assumption in words."},
            }
        },
    },
    "refusals": {
        "description": "Why nothing is priced, when nothing is: one run named twice, no cache keys, no shared "
        "element, or no artifact read on one side.",
        "items": {
            "properties": {
                "check": {"description": "The name a caller matches on, rather than the prose."},
                "sentence": {"description": "The refusal in words."},
            }
        },
    },
    "cutoff": {
        "description": "The priced pair, or null on a refusal.",
        "properties": {
            "rekeyed": {
                **_CUTOFF_COUNT,
                "description": "Candidate elements whose key is not the baseline's, or was not resolved.",
            },
            "identical": {**_CUTOFF_COUNT, "description": "Re-keyed, with the same files tree and public data."},
            "public_data_differs": {
                **_CUTOFF_COUNT,
                "description": "Same files, different public data, which a consumer reads: counted as changed.",
            },
            "different": {**_CUTOFF_COUNT, "description": "Re-keyed, with a different files tree."},
            "unknown": {**_CUTOFF_COUNT, "description": "Re-keyed, and not comparable: counted as changed."},
            "irreproducible": {
                **_CUTOFF_COUNT,
                "description": "Different, although its own inputs and everything in its build scope were the same.",
            },
            "skipped": {**_CUTOFF_COUNT, "description": "Re-keyed elements an ideal cutoff would not have rebuilt."},
            "skipped_not_built": {
                **_CUTOFF_COUNT,
                "description": "Of those, how many have no build in the candidate (pulled, or already cached): they save no time.",
            },
            "build_scopes": {
                "description": "`recorded`: the graph says which build edges are runtime ones too. `widened`: it "
                "predates that, every build edge is taken to be both, and the saving is a lower bound."
            },
            "same_key_different": {
                "description": "Elements whose key did not move and whose recorded output did: not re-keyed, "
                "and counted as changed for whatever stages them."
            },
            "same_key_unread": {
                "description": "Elements whose key did not move and whose output was not read in one build or the other: "
                "counted as changed for whatever stages them."
            },
            "rekeyed_build_us": {**_JUNCTION_US, "description": "Build time the candidate spent on re-keyed elements."},
            "saved_us": {
                **_JUNCTION_US,
                "description": "Of that, the skipped elements' build time, each counted once.",
            },
            "elements": {
                "description": "One row per re-keyed element, the largest saving first.",
                "items": {
                    "properties": {
                        "element": {"description": "The element."},
                        "verdict": {
                            "enum": ["identical", "public_data_differs", "different", "unknown"],
                            "description": "Whether its files tree and its public data came out as before.",
                        },
                        "unknown_reason": {
                            "description": "Which side could not be read and why, that the element is new, "
                            "or that its key was not resolved; null otherwise."
                        },
                        "cause": {
                            "enum": ["own", "dependency", "own_or_dependency", "unknown"],
                            "description": "What re-keyed it: its own inputs, a dependency, or one of the two where "
                            "its key cannot tell them apart (compose, filter, script, a strict edge).",
                        },
                        "skipped": {"description": "Whether an ideal cutoff would have kept the baseline's artifact."},
                        "irreproducible": {"description": "Whether the same inputs gave a different output."},
                        "build_us": {
                            **_JUNCTION_US,
                            "description": "Its build time in the candidate; null when it was not built there.",
                        },
                        "above_us": {
                            **_JUNCTION_US,
                            "description": "Build time of every re-keyed element its key reaches: the most an "
                            "identical output here could save.",
                        },
                        "saved_us": {
                            **_JUNCTION_US,
                            "description": "Build time of the skipped elements its key reaches, for one that was "
                            "rebuilt and came out identical; null otherwise. Rows overlap.",
                        },
                    }
                },
            },
        },
    },
}

_RELEASE_TREND_REQUIRED = {
    "source": "object",
    "captures": "integer",
    "type": "string",
    "classes": "array",
    "ordered_by": "string",
    "window": "integer",
    "needs": "integer",
    "populations": "array",
    "left_out": "object",
}

_TREND_COUNT = {QUANTITY: "count"}
_TREND_TIME = {QUANTITY: "duration_us"}

_RELEASE_TREND_HINTS = {
    "source": {
        "description": "What was read.",
        "properties": {
            "kind": {"enum": ["store", "bundles"], "description": "A project's store, or a tree of bundles."},
            "path": {"description": "The project, or the tree, as given."},
        },
    },
    "captures": {**_TREND_COUNT, "description": "Captures the source holds."},
    "type": {"description": "The build type compared. Null: none was asked for, and nothing is compared."},
    "classes": {
        "description": "The build types the source holds.",
        "items": {
            "properties": {
                "type": {"description": "The declared build type; null for builds that declare none."},
                "builds": {**_TREND_COUNT, "description": "Its captures, finished or not."},
                "undeclared": {**_TREND_COUNT, "description": "Of those, the ones that name no release."},
                "releases": {"description": "The releases they name, in order."},
            }
        },
    },
    "ordered_by": {
        "enum": ["version", "first_capture", None],
        "description": "The order of the releases: by version where every name is dotted numbers, else by first "
        "capture. Null: no release was read.",
    },
    "window": {**_TREND_COUNT, "description": "The most builds of one release that are read, its newest."},
    "needs": {**_TREND_COUNT, "description": "The fewest finished builds a release needs for a figure."},
    "populations": {
        QUESTION: "What does each release cost to build, and what moved?",
        "description": "One entry per machine, variant and kind of build. No figure crosses two.",
        "items": {
            "properties": {
                "host_class": {"description": "The machine, by the fields two runs must share to be compared."},
                "variant": {"description": "The declared variant, by dimension; empty where none was declared."},
                "run_mode": {
                    "enum": ["full", "incremental", "unknown"],
                    "description": "Built from nothing, or on a cache.",
                },
                "releases": {
                    "description": "One row per release, in order. The figures are null under the fewest builds.",
                    "items": {
                        "properties": {
                            "release": {"description": "The name its pipeline declared."},
                            "finished": {**_TREND_COUNT, "description": "Its finished builds here."},
                            "read": {**_TREND_COUNT, "description": "Of those, the newest, which the figures are of."},
                            "duration_us": {**_TREND_TIME, "description": "The median time of a build."},
                            "longest_us": {**_TREND_TIME, "description": "The longest of them."},
                            "elements_us": {
                                **_TREND_TIME,
                                "description": "The sum of each element's median build time, over the elements that "
                                "more than half of the builds built.",
                            },
                            "elements": {**_TREND_COUNT, "description": "How many elements that sum is of."},
                            "seldom_built": {
                                **_TREND_COUNT,
                                "description": "Elements that half of the builds or fewer built: not in the sum.",
                            },
                            "priced_cpus": {
                                "description": "The CPUs a build is priced at. Null where none is recorded or the "
                                "builds differ.",
                                "properties": {
                                    "count": {**_TREND_COUNT, "description": "How many CPUs that is."},
                                    "source": {"description": "Declared for the build, or detected on its host."},
                                },
                            },
                            "core_us": {
                                **_TREND_TIME,
                                "description": "The median time multiplied by those CPUs: an estimate.",
                            },
                        }
                    },
                },
                "changes": {
                    "description": "One entry per release with figures and the one with figures before it.",
                    "items": {
                        "properties": {
                            "before": {"description": "The earlier release."},
                            "after": {"description": "The later one."},
                            "duration_change_us": {**_TREND_TIME, "description": "How far the median time moved."},
                            "duration_ratio": {
                                QUANTITY: "ratio",
                                "description": "The later median time over the earlier one.",
                            },
                            "inside_noise": {
                                "description": "Whether the time stayed inside the noise of one of the two releases."
                            },
                            "elements_change_us": {
                                **_TREND_TIME,
                                "description": "How far the elements' time moved: the rows and the rest, exactly.",
                            },
                            "moved": {
                                "description": "The elements outside the noise of both releases, or built in one of "
                                "them alone, largest change first.",
                                "items": {
                                    "properties": {
                                        "element_uid": {"description": "The element."},
                                        "presence": {
                                            "enum": ["both", "new", "gone", "built_more_often", "built_less_often"],
                                            "description": "New and gone: the other release has no such element. "
                                            "Built more or less often: it has, and at most half of its builds built it.",
                                        },
                                        "before_us": {
                                            **_TREND_TIME,
                                            "description": "Its median time before; null where it does not count.",
                                        },
                                        "after_us": {
                                            **_TREND_TIME,
                                            "description": "Its median time after; null where it does not count.",
                                        },
                                        "change_us": {**_TREND_TIME, "description": "What it adds to the change."},
                                        "built_before": {
                                            **_TREND_COUNT,
                                            "description": "The builds of the earlier release that built it.",
                                        },
                                        "built_after": {
                                            **_TREND_COUNT,
                                            "description": "The builds of the later release that built it.",
                                        },
                                    }
                                },
                            },
                            "rest_us": {
                                **_TREND_TIME,
                                "description": "What all other elements add to the change, each inside its noise.",
                            },
                            "unjudged": {
                                **_TREND_COUNT,
                                "description": "Of those others, the ones built too seldom for a noise of their own.",
                            },
                        }
                    },
                },
            }
        },
    },
    "left_out": {
        "description": "Captures not read, counted by why.",
        "additionalProperties": {"type": "integer", **_TREND_COUNT},
    },
}

_INTERFACE_CHURN_REQUIRED = {
    "range": "object",
    "globs": "array",
    "upper_bound": "string",
    "truncated": "boolean",
    "commits": "object",
    "releases": "object",
    "files": "array",
}

_INTERFACE_CHURN_HINTS = {
    "range": {
        "description": "The history read: every commit END reaches and START does not.",
        "properties": {
            "start": {"description": "The start of the range, as given."},
            "start_commit": {"description": "The commit the start resolved to."},
            "end": {"description": "END as given; HEAD when left out."},
            "end_commit": {"description": "The commit the end resolved to."},
        },
    },
    "globs": {
        "description": "The interface asked about, one row per glob.",
        "items": {
            "properties": {
                "glob": {"description": "The glob as given, from the top of the repository."},
                "files": {
                    **_CHURN_COUNT,
                    "description": "Files it matches at END; 0 may be a header the build generates.",
                },
            }
        },
    },
    "upper_bound": {"description": "What the figures count too much of, and why."},
    "truncated": {"description": "A shallow clone cut the range, and its boundary commit was dropped."},
    "commits": {
        QUESTION: "How often does a commit change the interface?",
        "description": "Non-merge commits of the range.",
        "properties": {
            "read": {**_CHURN_COUNT, "description": "Non-merge commits in the range, a clone's cut edge left out."},
            "touching": {**_CHURN_COUNT, "description": "Of those, the ones that changed an interface file."},
            "touching_besides_stamps": {
                **_CHURN_COUNT,
                "description": "Of those, the ones that changed one that is no version stamp.",
            },
        },
    },
    "releases": {
        QUESTION: "How often does a release change the interface?",
        "description": "Tagged commits of the range, each compared with the nearest tagged commit before it, or START.",
        "properties": {
            "tags": {"description": "The glob the tags were chosen with, or null for all."},
            "compared": {**_CHURN_COUNT, "description": "Releases with one before them. Tags of one commit are one."},
            "touching": {**_CHURN_COUNT, "description": "Of those, the ones that changed an interface file."},
            "touching_besides_stamps": {
                **_CHURN_COUNT,
                "description": "Of those, the ones that changed one that is no version stamp.",
            },
            "without_a_release_before": {"description": "Tags on a line that left before START: not compared."},
            "rows": {
                "description": "One row per release compared, oldest first.",
                "items": {
                    "properties": {
                        "tags": {"description": "The tags on the commit."},
                        "commit": {"description": "The commit released."},
                        "since": {"description": "The release it is compared with."},
                        "files": {
                            **_CHURN_COUNT,
                            "description": "Interface files that differ from the release before.",
                        },
                        "files_besides_stamps": {**_CHURN_COUNT, "description": "Of those, no version stamps."},
                    }
                },
            },
        },
    },
    "files": {
        QUESTION: "Which interface files move, and which only carry the version?",
        "description": "One row per interface file the range changed, the most releases first.",
        "items": {
            "properties": {
                "path": {"description": "The file, from the top of the repository."},
                "commits": {**_CHURN_COUNT, "description": "How many commits of the range changed it."},
                "releases": {**_CHURN_COUNT, "description": "Releases it differs in from the one before."},
                "release_share": {QUANTITY: "share", "description": "Of the releases compared; null with none."},
                "stamp": {
                    "description": "It changed at every release compared. With one release that is every file it changed."
                },
                "present": {"description": "Whether it is still there at END."},
            }
        },
    },
}


def _moves_hints() -> dict:
    count, time_us = {QUANTITY: "count"}, {QUANTITY: "duration_us"}
    saving = {
        "builds": {**count, "description": "Re-keyed builds of the window it spares. A fraction only under a rate."},
        "build_us": {**time_us, "description": "Their measured build time; 0 where the run measured none."},
        "critical_path_us": {**time_us, "description": "What it takes off a full build's critical path."},
    }
    reading = {
        "builds": {**count, "description": "Builds the window's commits re-key."},
        "build_us": {**time_us, "description": "The measured build time of those the run built."},
        "critical_path_us": {
            **time_us,
            "description": "The longest chain of measured build times in a full build; 0 with no run.",
        },
    }
    row = {
        "move": {
            "enum": ["decouple", "prune", "split", "cutoff", "recc"],
            "description": "What is done: a tie cut, an unread build dependency dropped, an interface split off, an "
            "output kept when only dependencies changed, or compiles reused.",
        },
        "name": {"description": "The file, the element, or `dependency -> element`."},
        "does": {"description": "The change in words."},
        "evidence": {"description": "The reading that proposed it."},
        "paths": {"description": "Decouple, a shared file: every file cut, those with the same readers together."},
        "elements": {"description": "The readers given a copy, or the consumers that move to the interface."},
        "dependency": {"description": "An edge: the element depended on."},
        "element": {"description": "The element changed; for an edge, the one that depends."},
        "cost": {QUANTITY: "ratio", "description": "The weight the gain is divided by, 1 unless `--cost` said."},
        **saving,
        "share": {
            QUANTITY: "share",
            "description": "Its gain, of what the window costs in the unit gains are compared in, over the graph the moves "
            "above it leave: the rebuilds, and by time the critical path once for each full build asked for.",
        },
        "score": {QUANTITY: "ratio", "description": "The share over the cost, which orders the moves."},
        "alone": {
            "description": "The same on today's graph, before any other move.",
            "properties": {
                "builds": {**count, "description": "Re-keyed builds it spares."},
                "build_us": {**time_us, "description": "Their measured build time."},
                "critical_path_us": {**time_us, "description": "What it takes off a full build's critical path."},
                "share": {QUANTITY: "share", "description": "The gain as a share of what the window costs."},
            },
        },
    }
    rows = {"items": {"properties": row}}
    saved = {
        "saved_builds": {**count, "description": "Re-keyed builds it would spare."},
        "saved_build_us": {**time_us, "description": "Their measured build time."},
    }
    return {
        **{name: _CHURN_HINTS[name] for name in ("head", "graph", "window", "unreadable")},
        "commits": {
            "description": "The window's non-merge commits, as `churn/v1` counts them.",
            "properties": {
                name: _CHURN_HINTS["commits"]["properties"][name]
                for name in ("read", "not_judged", "replayed", "keying")
            },
        },
        "run": {"description": "The run whose build times and reads were used, or null."},
        "ranked_by": {"enum": ["build_us", "builds"], "description": "The unit gains are compared in."},
        "priced": {
            "description": "How much of the window the run measured.",
            "properties": {
                "builds": {**count, "description": "Re-keyed builds of elements the run built."},
                "elements": {**count, "description": "Elements of the checkout that the run built."},
            },
        },
        "assumed": {
            "description": "The figures no reading gave: the command line's, or a default.",
            "properties": {
                "interface_rate": {
                    QUANTITY: "share",
                    "description": "The share of an element's own changes that touch its interface too.",
                },
                "interface_us": {**time_us, "description": "How long a split's new element builds."},
                "full_builds": {QUANTITY: "ratio", "description": "Full builds the critical path is counted for."},
                "floor": {QUANTITY: "share", "description": "The score, of the window's cost, no move is taken under."},
                "costs": {
                    "additionalProperties": {QUANTITY: "ratio"},
                    "description": "What each kind of move costs beside the others; 1 by default.",
                },
            },
        },
        "assumptions": _CUTOFF_HINTS["assumptions"],
        "evidence": {
            "description": "One row per kind of move: the reading its candidates came from, or why there is none.",
            "items": {
                "properties": {
                    "move": {"description": "The kind of move; weak edges and detached tests have no reading yet."},
                    "from": {"description": "The reading, or null."},
                    "candidates": {**count, "description": "How many moves it proposed."},
                    "elsewhere": {**count, "description": "How many more name something this checkout does not have."},
                    "missing": {"description": "Why there is no reading, or null."},
                }
            },
        },
        "before": {"description": "What the window costs on today's graph.", "properties": reading},
        "after": {"description": "The same, with every move in `moves` made.", "properties": reading},
        "moves": {
            QUESTION: "Which change to the graph would save most rebuilds?",
            "description": "The moves taken, best first, each gain over the graph the ones before it leave.",
            "items": {
                "properties": {
                    **row,
                    "commit": {
                        "description": "For the first ones, to try: the window's newest commit of the change it "
                        "shortens most; null for the rest."
                    },
                }
            },
        },
        "overtaken": {"description": "Over the floor alone, and under it once `moves` are made.", **rows},
        "below_floor": {"description": "Worth something, and under the floor alone.", **rows},
        "untimed": {"description": "By time: moves that spare builds the run did not measure, not ranked.", **rows},
        "not_repriced": {**count, "description": "Smaller moves priced alone and not again after each pick."},
        "saves_nothing": {**count, "description": "Candidates that would spare no build."},
        "cutoff_ceiling": {
            QUESTION: "Where would stopping at an unchanged output pay, were it unchanged?",
            "description": "Not measured: every rebuild that only a dependency caused is taken to come out identical.",
            "properties": {
                "everywhere": {"description": "What stopping at every element would spare.", "properties": saved},
                "together": {"description": "What stopping at all of `elements` would spare.", "properties": saved},
                "elements": {
                    "description": "The elements where it saves most, each alone.",
                    "items": {
                        "properties": {
                            "element": {"description": "The element."},
                            **saved,
                            "seen": {
                                "description": "How the pair saw its output after such a rebuild: a `cutoff/v1` verdict, or null."
                            },
                        }
                    },
                },
            },
        },
        "pair": {
            "description": "With `--pair`: the change between the two builds, or null.",
            "properties": {
                "changed": {"description": "The elements whose own inputs changed."},
                "rekeyed": {**count, "description": "How many elements the second build re-keyed."},
                "skipped": {**count, "description": "Of those, the ones an ideal cutoff would not have rebuilt."},
            },
        },
    }


_MOVES_REQUIRED = {
    "head": "string",
    "graph": "object",
    "window": "object",
    "unreadable": "array",
    "commits": "object",
    "run": "string",
    "ranked_by": "string",
    "priced": "object",
    "assumed": "object",
    "assumptions": "array",
    "evidence": "array",
    "before": "object",
    "after": "object",
    "moves": "array",
    "overtaken": "array",
    "below_floor": "array",
    "untimed": "array",
    "not_repriced": "integer",
    "saves_nothing": "integer",
    "cutoff_ceiling": "object",
    "pair": "object",
}

_JUNCTION_COST_REQUIRED = {
    "runs": "array",
    "convention": "string",
    "assumptions": "array",
    "refusals": "array",
    "projected": "object",
}

_JUNCTION_COST_HINTS = {
    "runs": {
        "description": "The N runs, in the order given: build class, how many elements carry a cache key, and the pipeline overhead each paid.",
        "items": {
            "properties": {
                "run_id": {"description": "The run."},
                "build_class": {"description": "Its declared build type and variant, as a label."},
                "elements": {QUANTITY: "count", "description": "Elements in its graph."},
                "keyed_elements": {
                    QUANTITY: "count",
                    "description": "Of those, how many carry a cache key — the only identity a join can use.",
                },
                "pipeline_overhead_us": {
                    **_JUNCTION_US,
                    "description": "Its pipeline phases summed: paid once per invocation.",
                },
            }
        },
    },
    "convention": {"description": "What the projection is and is not: a re-capture is the ground truth."},
    "assumptions": {
        "description": "Every assumption a figure uses, by id; the text renderer tags each figure with its id.",
        "items": {
            "properties": {
                "id": {"description": "The name a figure cites."},
                "text": {"description": "The assumption in words."},
            }
        },
    },
    "refusals": {
        "description": "Why nothing is projected, when nothing is: a single run, runs of different build types, or a run with no cache keys.",
        "items": {
            "properties": {
                "check": {"description": "The name a caller matches on, rather than the prose."},
                "runs": {"description": "Which runs it fired on."},
                "sentence": {"description": "The refusal in words."},
            }
        },
    },
    "projected": {
        QUESTION: "What would one junctioned invocation cost, and what would it win?",
        "description": "The projection. `null` when anything was refused.",
        "properties": {
            "shared": {
                "description": "Elements whose cache key is identical in two or more runs: built once in one invocation.",
                "items": {
                    "properties": {
                        "cache_key": {"description": "The key the runs share."},
                        "elements": {"description": "The element names that key carried, across the runs."},
                        "duration_us": {
                            **_JUNCTION_US,
                            "description": "The longest of its measured durations.",
                        },
                    }
                },
            },
            "shared_closed_downward": {
                "description": "Whether every dependency of a shared key is shared too; false says the keys do not cover their dependencies."
            },
            "shared_work_saving_us": {
                **_JUNCTION_US,
                "description": "Build work the N runs repeated on shared keys: per key, the sum of its measured durations less the longest.",
            },
            "pipeline": {
                "description": "Per pipeline phase: the N runs' sum, the largest, and the difference.",
                "items": {
                    "properties": {
                        "phase": {"description": "The phase as BuildStream logged it."},
                        "sum_us": {**_JUNCTION_US, "description": "Paid by N separate invocations."},
                        "max_us": {**_JUNCTION_US, "description": "Paid once, at the largest of the N."},
                        "saving_us": {**_JUNCTION_US, "description": "The sum less the largest."},
                    }
                },
            },
            "pipeline_saving_us": {
                **_JUNCTION_US,
                "description": "The pipeline phases' savings summed — an upper bound.",
            },
            "saving_us": {
                **_JUNCTION_US,
                "description": "The pipeline saving plus the shared-work saving — an upper bound.",
            },
            "separate_floors_us": {
                "description": "Each run's own chain floor T∞, in run order.",
                "items": {**_JUNCTION_US, "description": "One run's own T-infinity, unlimited builders."},
            },
            "union_floor_us": {
                **_JUNCTION_US,
                "description": "The chain floor T∞ over the N graphs merged at shared keys — the one invocation's critical path.",
            },
            "one_invocation_lower_bound_us": {
                **_JUNCTION_US,
                "description": "The pipeline paid once plus the union floor: no one invocation is faster, before junction staging.",
            },
            "junction_staging_us": {
                **_JUNCTION_US,
                "description": "Staging the junctioned subprojects: `null`, not measured on this host.",
            },
            "overlap": {"description": "The shared set in one sentence, including when it is empty."},
        },
    },
}


_WHATIF_REQUIRED = {
    "run_id": "string",
    "selected": "array",
    "total_duration_us": "integer",
    "convention": "string",
    "refusals": "array",
    "projected": "object",
}

_EU = (
    ("baseline_makespan_us", "The run replayed over its builders, with the edges."),
    ("makespan_after_us", "The same replay without them and what only they pulled in."),
    ("saving_us", "The difference: the price of the edges, a question rather than a verdict."),
    ("removed_us", "The part of the saving a replay with only the pruned elements gone keeps: work removed."),
    ("moved_us", "The rest: work moved alongside other builds, which the replay prices as free."),
    (
        "moved_bound_us",
        "The moved part capped by spare physical cores over each moved chain head's displacement window; "
        "`null` without Plane 2 or a core count, or when any moved head is unmeasured or overlaps: unbounded by host capacity.",
    ),
)
_EDGE_BOUND = {
    "moved_bound_cores": {"description": "The cores the bound divides by."},
    "moved_bound_cores_source": {
        "description": "Which count the cores are: the host's physical cores, or its logical CPUs when physical are unknown."
    },
    "moved_bound_head": {"description": "The moved chain head whose window gives the bound."},
    "moved_bound_measured_us": {
        "description": "The bound over the measured moved heads alone, present when another head is unmeasured: "
        "a subtotal, not a bound on the moved part."
    },
    "moved_bound_unmeasured": {
        "description": "Moved chain heads with no measured CPU rate: their part has no bound; the bound is "
        "`null` when any head is one."
    },
    "moved_bound_overlap": {
        "description": "Moved chain heads whose windows overlap, so their bounds cannot be summed; the bound is "
        "`null` when any overlap."
    },
    "moved_bound_refusal": {
        "description": "Why a Plane 2 report beside the run was not read: over the size the viewer parses, unreadable, "
        "not JSON, or not an object."
    },
    "cpu_coverage": {
        "description": "Builds with Plane 2 CPU of their own; the rest run at the unresolved "
        "bucket's rate, its CPU over their wall."
    },
}
_REBUILT = {
    "today_us": "What one change to the element builds again today: its own build and every one it re-keys.",
    "implementation_only_us": "After the split, a change that leaves the interface alone.",
    "interface_too_us": "After the split, a change that touches the interface too.",
    "expected_us": "After the split, per change, at the assumed share of changes that touch the interface.",
}
_SPLIT_PATHS = {
    "critical_path_before_us": "The critical path of what this run built, as its graph gates it.",
    "critical_path_after_us": "The same over the split graph.",
    "makespan_before_us": "What this run built, replayed at its own capacities.",
    "makespan_after_us": "The same over the split graph.",
}
_SPLIT_HINTS = {
    "description": "With `--split`: one element as two, the consumers that read only its headers and .pc files "
    "depending on the new one.",
    "properties": {
        "element": {"description": "The element the question splits in two."},
        "interface": {"description": "The name given here to the new element."},
        "convention": {"description": "What the question takes for granted, published with every answer."},
        "assumed": {
            "description": "What the capture does not say, as given or by default.",
            "properties": {
                "interface_duration_us": {
                    QUANTITY: "duration_us",
                    "description": "How long the interface element builds. It is taken to wait for its run-time "
                    "dependencies alone.",
                },
                "interface_rate": {
                    QUANTITY: "share",
                    "description": "The share of the element's changes that touch its interface too.",
                },
                "interface_runtime_deps": {"description": "What the interface needs at run time."},
                "defaults": {"description": "Which of the two figures above nobody gave."},
                "element_runtime_deps": {
                    "description": "What the element itself needs at run time and the interface is taken not to."
                },
            },
        },
        "refusals": {"description": "Why there is no price, when there is none: as the document's own `refusals`."},
        "moved": {"description": "The consumers that move: their whole build read only headers and .pc files."},
        "kept": {
            "description": "The consumers that stay, each with why.",
            "items": {
                "properties": {
                    "element": {"description": "The consumer."},
                    "why": {"description": "What it read, or what the capture could not say."},
                }
            },
        },
        "projected": {
            QUESTION: "What would a split of this element save?",
            "description": "The prices. `null` when anything was refused or nothing moves.",
            "properties": {
                "rebuild": {
                    "description": "Build time one change to the element costs, summed over what it builds again.",
                    "properties": {
                        **{k: {QUANTITY: "duration_us", "description": d} for k, d in _REBUILT.items()},
                        "break_even_rate": {
                            QUANTITY: "share",
                            "description": "The interface rate under which the split saves. Absent where both kinds "
                            "of change cost the same.",
                        },
                        "rebuilt_today": {QUANTITY: "count", "description": "Elements one change builds again."},
                        "rebuilt_implementation_only": {
                            QUANTITY: "count",
                            "description": "The same after the split, for a change that leaves the interface alone.",
                        },
                        "unpriced": {
                            "description": "Of today's, those this run did not build: in no figure, never 0 s."
                        },
                    },
                },
                "still_rekeyed": {
                    "description": "Moved consumers any change to the element still builds again, through another "
                    "build dependency."
                },
                "runtime_half_assumed": {
                    "description": "Moved consumers whose edge does not record whether it is a run-time one too; it "
                    "is taken to be."
                },
                **{k: {QUANTITY: "duration_us", "description": d} for k, d in _SPLIT_PATHS.items()},
            },
        },
    },
}

_LEFT_HINTS = {
    "description": "With `--left`: the run replayed with a share of some kinds of work left, in the selected elements or in "
    "every one, and without the dropped edges.",
    "properties": {
        "kinds": {"description": "Each kind of work asked about, with the share of it that is left, 0 to 1."},
        "every_element": {"description": "Whether the question was asked of every element whose programs were read."},
        "dropped": {"description": "The edges dropped with it, each `[predecessor, successor]`."},
        "refusals": {
            "description": "Why there is no replay, when the kinds of work are not known: as the document's own."
        },
        "projected": {
            QUESTION: "What would the build drop to with less of that work?",
            "description": "The replay. `null` when anything was refused.",
            "properties": {
                "builders": {QUANTITY: "count", "description": "The builders the replay had, the run's own."},
                "baseline_makespan_us": {
                    QUANTITY: "duration_us",
                    "description": "The run replayed at them, nothing changed.",
                },
                "makespan_after_us": {
                    QUANTITY: "duration_us",
                    "description": "The same replay with the shorter elements and without the edges.",
                },
                "saving_us": {
                    QUANTITY: "duration_us",
                    "description": "The difference, signed: a replay can end later when shorter builds change the order.",
                },
                "chain_us": {QUANTITY: "duration_us", "description": "The critical path of the run."},
                "chain_after_us": {QUANTITY: "duration_us", "description": "The critical path after the change."},
                "entering": {
                    "description": "Elements on the critical path after the change that were not on it before."
                },
                "pruned": {"description": "Built elements that nothing needs once the edges are gone."},
                "kept_elements_us": {
                    QUANTITY: "duration_us",
                    "description": "The same replay with the edges as runtime ones, so every element is still built. `null` "
                    "when nothing would be left out.",
                },
                "elements": {
                    "description": "The elements that get shorter, the largest change first.",
                    "items": {
                        "properties": {
                            "element": {"description": "The element."},
                            "duration_us": {QUANTITY: "duration_us", "description": "How long its build took."},
                            "after_us": {QUANTITY: "duration_us", "description": "The part of it that is left."},
                        }
                    },
                },
                "not_read": {
                    QUANTITY: "count",
                    "description": "Built elements whose programs were not read, or reported under half of the CPU the kernel charged; they keep their length.",
                },
            },
        },
    },
}

_WHATIF_HINTS = {
    "run_id": {"description": "The run this projection is over."},
    "selected": {"description": "The elements the caller chose, in the order they were given."},
    "total_duration_us": {
        QUANTITY: "duration_us",
        "description": "This run's wall-clock, for scale. The projection below is over the critical path, "
        "which is a different quantity.",
    },
    "convention": {
        "description": "What \"fixed\" means, published with every answer so a figure that travels keeps "
        "its assumption attached."
    },
    "refusals": {
        "description": "Why no projection is published, when none is: an empty selection, an element the graph "
        "does not know, or one with no measured duration. Each names the check and the elements it fired on.",
        "items": {
            "properties": {
                "check": {"description": "The name a caller matches on, rather than the prose."},
                "elements": {"description": "Which elements failed it."},
                "sentence": {"description": "The refusal in words."},
            }
        },
    },
    "projected": {
        QUESTION: 'What would the build drop to?',
        "description": "The projection, computed by the same joint-saving recompute the report's own horizon "
        "uses. `null` when anything was refused.",
        "properties": {
            "baseline_makespan_us": {
                QUANTITY: "duration_us",
                "description": "The critical path as this run measured it.",
            },
            "joint_saving_us": {
                QUANTITY: "duration_us",
                "description": "What the whole selection is worth together — a longest-path recompute with "
                "every chosen element zeroed, not a sum.",
            },
            "makespan_after_us": {
                QUANTITY: "duration_us",
                "description": "What the chain drops to. Published rather than left as a subtraction, for the "
                "reason the headline's scheduling gap is.",
            },
            "at_builders": {
                "description": "On a capacity-bound run, the same selection replayed at the run's own builders. "
                "Absent on any other: there the critical path is the wall.",
                "properties": {
                    "builders": {"description": "The builders the replay had, the run's own."},
                    "baseline_makespan_us": {
                        QUANTITY: "duration_us",
                        "description": "The run replayed at them, nothing changed.",
                    },
                    "makespan_after_us": {
                        QUANTITY: "duration_us",
                        "description": "The same replay with the selected builds instant.",
                    },
                    "saving_us": {
                        QUANTITY: "duration_us",
                        "description": "What the selection saves at the run's own builders. Negative where the replay "
                        "ends later: it starts the longest ready build first, and a shorter one can worsen that order.",
                    },
                },
            },
            "sum_of_individual_us": {
                QUANTITY: "duration_us",
                "description": "What each element is worth *alone*, added up — published as the wrong answer, "
                "deliberately. On a shared chain it differs from the joint saving, and that difference is why "
                "a page must never add.",
            },
        },
    },
    "split": _SPLIT_HINTS,
    "left": _LEFT_HINTS,
    "edges": {
        "description": "With `--drop-edge`: one replay without the edges, pruning what only they pulled in.",
        "properties": {
            "projected": {
                "properties": {
                    **{k: {QUANTITY: "duration_us", "description": d} for k, d in _EU},
                    **_EDGE_BOUND,
                    "unfixed_makespan_us": {
                        QUANTITY: "duration_us",
                        "description": "With `--element` only: the same replay with nothing fixed and no edge "
                        "dropped. Set against the replay with both, it is what the fixes and the drop save together.",
                    },
                    "kept_elements_us": {
                        QUANTITY: "duration_us",
                        "description": "When something is pruned: the replay with the edges gone and every element "
                        "still built, `correlate`'s restructuring figure for the same edges. Absent for a runtime "
                        "edge, and where moving each edge to runtime-depends would replay to another baseline or "
                        "figure than that one.",
                    },
                    "unlocked_by": {
                        "description": "Only where the drop leaves the makespan unchanged: one probe, the same drop "
                        "with the longest critical-path element not already selected made instant as well.",
                        "properties": {
                            "element": {"description": "The element the probe made instant."},
                            "element_us": {QUANTITY: "duration_us", "description": "How long it took in this run."},
                            "standing": {
                                "description": "How that duration stands on the critical path: `longest`, "
                                "`longest-not-selected`, `tied` or `on-path`."
                            },
                            "kept_us": {
                                QUANTITY: "duration_us",
                                "description": "Where the drop prunes: the same with the pruned elements still built. "
                                "Absent on the terms of the kept figure above.",
                            },
                            "before_us": {
                                QUANTITY: "duration_us",
                                "description": "The replay with it and the selection fixed, the edges kept.",
                            },
                            "after_us": {
                                QUANTITY: "duration_us",
                                "description": "The same without the edges; no shorter than with them when it unlocks nothing.",
                            },
                        },
                    },
                }
            }
        },
    },
}


ANALYZE_FULL_KEYS = (
    "schema",
    "run_id",
    "total_duration_us",
    "section",
    "run_instance",
    # UX-249: which build wrote this. On every full report, beside
    # `run_instance` and for the same reason - both answer "which run,
    # measured by what" rather than anything about the analysis. An
    # addition, so no version bump.
    "producer",
    # UX-207: the decision the run supports. In this list because it is
    # present on every full report - a run with nothing to diagnose
    # still publishes `inconclusive` rather than dropping the key, so a
    # consumer never has to tell "no diagnosis" from "no field".
    "headline",
    # UX-218: what to run next. Present on every full report - a run
    # with nothing to suggest publishes an empty list rather than
    # dropping the key, so "no next step" and "no field" stay
    # distinguishable.
    "next_steps",
    # `UX-372`: and who each finding is for. In this list rather than
    # the conditional one: every finding declares a reader, so a report
    # with findings has readers - the index is a fact about the same
    # list, not about the run. Beside `headline` because it defers to
    # it: the reader who owns the headline's action leads with it.
    "readers",
    "findings",
    "floors",
    "capacity_verdict",
    "attribution",
    "attribution_hints",
    "occupancy",
    # `UX-344`: the tables `signals` and `structural` used to hold. Only
    # the ones a full report of a *normal* run always carries are here.
    # Measured on the golden run, four are not: `cache` and the two
    # distributions need a population to describe and
    # `fetch_build_overlap` needs both phases, so each is a fact about
    # the run rather than a shortened document - which is the
    # distinction this list exists to keep.
    "elements",
    "critical_path_detail",
    "optimization_horizon",
    "latent_heavies",
    "wall_clock_share_us",
    "task_durations_us",
    "ready_queue",
    "joint_saving",
    "leaf_analysis",
    "graph_metrics",
    "graph_summary",
    "deferrability",
    "parallelism",
    "bottleneck",
    "sensitivity",
    "batch_opportunities",
    "provenance",
    "document_shape",
    # `UX-1073`: what `compare` matches a published analysis on.
    "fingerprint",
    "utilisation",
    "confidence",
    "violations",
    # `UX-676`: the same axis in cores. Here rather than in the
    # conditional list because it is present on every full report - a
    # capture with no host CPU series publishes `available: false` and
    # the sentence saying which absence it is, so "the cores were fine"
    # and "nobody measured" stay distinguishable. Its two interval
    # tables are conditional: they are populations, and an empty one is
    # a run with no violating window rather than a shortened document.
    "utilization_envelope",
    # `UX-1254`: on every full report; with one plane it carries its absence sentence.
    "agent_sizing",
)

# UX-215: the keys a full report carries only when `--plane2` was
# given. Kept out of `ANALYZE_FULL_KEYS` because that list is what the
# pin asserts is *always* there, and a run with one plane is still a
# full report.
ANALYZE_PLANE2_KEYS = (
    # `UX-370`: what Plane 2 saw the build *run*, in calls and in CPU.
    "by_binary",
    "binary_cost",
    "configure_phase",
    # `UX-383`: the three that were measured, published in `plane2.json`
    # and read by nothing the page draws.
    "cpu_time",
    "peak_memory",
    "resource_pressure",
    "plane2_coverage",
    "element_join",
    "element_join_coverage",
    # UX-329: the other side of the same conditional. `plane2_absence`
    # is present exactly when the three above are not, so it belongs in
    # the same list for the same reason: a full report is full with
    # either, and the pin must not demand both.
    "plane2_absence",
)

# `UX-344`: keys a full report carries when the run has something to put
# in them. `signals` was always present because *something* in it always
# was; lifted, four of its tables answer questions a given run may not
# raise - there is no cache table without a cache, no duration or blast
# distribution without a population to describe, and no fetch/build
# overlap without both phases. Kept out of `ANALYZE_FULL_KEYS` for the
# reason `ANALYZE_PLANE2_KEYS` is: that list is what the pin asserts is
# *always* there, and a report missing one of these is still full.
ANALYZE_RUN_DEPENDENT_KEYS = (
    "cache",
    "element_duration_distribution",
    "blast_radius_distribution",
    # `UX-681`: and its mirror, absent for the same reason - a graph of
    # leaves has no fan-in population to describe.
    "fan_in_distribution",
    "fetch_build_overlap",
    "consolidation_candidates",
    "serialization_point_risks",
    # `UX-565`: Part 29 needs a store of earlier runs of this run's host
    # class, which a run analysed outside one does not have.
    "duration_variability",
    # `UX-676`: a run whose every sampled window was inside the envelope
    # publishes neither table. Absent means "no window violated it",
    # which is a fact about the run - `utilization_envelope`'s shares
    # carry the same answer as numbers.
    "underutilized_intervals",
    "overcommitted_intervals",
    # `UX-4481`: a run that built nothing has no build to draw.
    "build_over_time",
    # `UX-740`: same rule - a run with no task under half the epsilon
    # has nothing to disclose, and an empty object would read as a
    # disclosure that found nothing.
    "duration_resolution",
)

_COMPARE_REQUIRED = {
    "baseline_run_id": "string",
    "candidate_run_id": "string",
    "baseline": "object",
    "candidate": "object",
    "deltas": "object",
    "verdict": "string",
    # UX-201: the enum beside the sentence.
    "verdict_kind": "string",
    "low_confidence": "boolean",
    "mismatches": "array",
    "failed_runs": "array",
    "attribution_deltas": "object",
    # UX-221: emitted on every comparison, so *required* rather than
    # optional. UX-190's own guard is what said so: a key the payload
    # always carries but the schema only permits is one a consumer could
    # lose without any test noticing.
    "element_deltas": "object",
    # UX-229: the candidate run's headline claim with its chain. Always
    # emitted from a real comparison - both runs are analyzed - so it is
    # required rather than permitted, by the same rule `element_deltas`
    # landed under one round earlier.
    "candidate_diagnosis": "object",
}

# `UX-629`: keys the emitter writes on every document that are declared
# *permitted* rather than required, because entering `required` under a
# live id stops a document a consumer already wrote from validating.
# The guarantee is the emitter's, held against the real payload by
# `tests/unit/test_a_required_set_grew_under_an_unchanged_id.py`.
_COMPARE_ALWAYS_WRITTEN = (
    "verdict_provenance",
    "build_class_comparison",
    "baseline_band_sources",
    "baseline_band_origin",
    "baseline_band_skipped_for_host",
    "baseline_band_passed_over",
    "total_duration_delta_share",
    "findings_diff",
    "edge_diff",
    "shift_discount",
    "low_confidence_reasons",
    "next_steps",
)

# UX-221: `element_diff` has been emitted since UX-79 and declared by
# nothing, so `UX-190`'s contract never covered it and `bga view` had no
# reason to render it. Conditional - it is absent on a refusal - so it
# is declared without being required, which is the distinction
# `test_compares_schema_requires_every_key_it_emits` exists to force.
_COMPARE_OPTIONAL = {
    "element_diff": "object",
    # `UX-404`: three more keys `to_dict` has always written and the
    # contract never declared. Found by extending the unit census past
    # the analyze door - a numeric leaf with no schema node to hang a
    # unit on is the same gap one level up. All three are `None` on a
    # refusal or on a run whose analysis carries no confidence block, so
    # they are declared without being required.
    "baseline_confidence": "number",
    "candidate_confidence": "number",
    "cache_churn": "object",
    # `UX-610`: the chain behind the *verdict* - the sentence a
    # contributor argues with, which `candidate_diagnosis` does not
    # answer. Written on every comparison and `null` on a refusal, so
    # it is `_COMPARE_ALWAYS_WRITTEN` above rather than required
    # (`UX-629`): required would break every document written before it.
    "verdict_provenance": "object",
    # `UX-898`/`UX-903`: whether the two runs declared the same build.
    # Written on every comparison - `{"status": "absent"}` when neither
    # run declared one, which is every capture taken before the field -
    # so `_COMPARE_ALWAYS_WRITTEN` rather than required, the same third
    # state `verdict_provenance` above is in and the same shape
    # `host_comparison` already has.
    "build_class_comparison": "object",
    # `UX-899`: which runs the band was computed from. Written on every
    # comparison and empty when no baseline set was supplied, so
    # `_COMPARE_ALWAYS_WRITTEN` rather than required - the same third
    # state the two keys above are in.
    "baseline_band_sources": "array",
    # `UX-1298`: `{"kind": "store"|"bundles", "path"}` and `{"count", "fields"}`; `null` without `--band-from-class`.
    "baseline_band_origin": "object",
    "baseline_band_skipped_for_host": "object",
    # `UX-4000`: `{"count", "by_reason"}`, the earlier runs of the class that did not count; `null` as above.
    "baseline_band_passed_over": "object",
    # `UX-1257`: the wall delta over the baseline's wall-clock; `null` with no baseline total.
    "total_duration_delta_share": "number",
    # `UX-1277`: findings new, persisting and resolved since the baseline, by id; `null` on a refusal.
    "findings_diff": "object",
    # `UX-1400`: declared edges removed, added and retyped; `null` without both graphs.
    "edge_diff": "object",
    "shift_discount": "object",
    # `UX-3621`: the elements one run took stored output for; absent where neither did.
    "reused": "object",
    # `UX-3622`: the elements only one run timed, and took stored output for; absent where there are none.
    "reused_alone": "object",
    # `UX-4143`: the build judged by its elements' own earlier times; absent without `--elements-from-class`.
    "element_history": "object",
    # `UX-1403`: which of baseline_confidence, candidate_confidence, cross_host, build_class made `low_confidence` true.
    "low_confidence_reasons": "array",
    # `UX-3621`: baseline runs left out of the band, elements of which took stored output; absent where none was.
    "baseline_band_skipped_for_reuse": "number",
}

_BLAST_REQUIRED = {
    "target": "string",
    "resolved_as": "string",
    "also_matched": "array",
    "keying": "string",
    "kind": "string",
    "direct_elements": "array",
    "direct_count": "integer",
    "blast_elements": "array",
    "blast_count": "integer",
    "building_count": "integer",
    "assembling_count": "integer",
    "by_element_kind": "object",
    # UX-206: additive - the closure keyed by depth, kind and cost.
    "blast_tree": "array",
    "measured_us": "",
    "measured_elements": "integer",
    "element_count": "integer",
    "has_inventory": "boolean",
    "element_exists": "boolean",
    "measured": "boolean",
}

# `UX-1321`, `UX-1326`, `UX-1330`: written on every answer, so always-written rather than required (`UX-629`).
_BLAST_OPTIONAL = {
    # The junction the target is, or whose checkout a path is inside; `null` otherwise.
    "junction": "object",
    # `run`; or, where `--no-cost` found no snapshot, `project` (`bst show`) or `files` (the `.bst` files, no `bst`: `UX-3451`).
    "read_from": "string",
    # The targets the graph was read from (`[]`: every element, BuildStream's default); `null` from a run.
    "project_targets": "array",
    "did_you_mean": "array",
    # `UX-2188`: a top-level element's junction-qualified namesakes; `[]` otherwise.
    "namesakes": "array",
    # `UX-1578`: the upstream building elements, beside the downstream split.
    "upstream_building_count": "integer",
    # `UX-2845`: why nothing matched, as one sentence; `null` when something did.
    "miss": "string",
    # `UX-2845`: the options and the gaps an include's readers were found under; `null` where there are none.
    "read_under": "string",
}


# The hints themselves. Kept beside the key lists they annotate, so a
# field and its rendering are edited in one place - `UX-190`'s finding
# was that a payload and a description in two places drift.
# UX-201: severities, as an enum rather than "whatever the renderer
# hard-coded". `renderFindings` matched five field names against a
# `findings` the schema declared as a bare array.
SEVERITIES = ("critical", "high", "warning", "medium", "low", "info")

# The element row's columns, declared once and reused for `actionable`,
# which carries the same shape. `role: "element"` is what earns every
# row `UX-208`'s Inspect with no per-table code.
_JOIN_COLUMNS = [
    {"key": "element", "title": "Element", "role": "element", "sortable": True},
    {"key": "critical_path_share", "title": "Share of path", "quantity": "share", "sortable": True},
    {"key": "potential_saving_us", "title": "Worth fixing", "quantity": "duration_us", "sortable": True},
    {"key": "blast_radius", "title": "Rebuilds", "quantity": "count", "sortable": True},
    {"key": "cores_busy", "title": "Cores busy", "quantity": "ratio", "sortable": True},
    {"key": "requested_jobs", "title": "Jobs asked for", "quantity": "count", "sortable": True},
    {"key": "peak_rss_bytes", "title": "Peak RSS", "quantity": "bytes", "sortable": True},
    # `UX-681`: sortable, because "which element reads least of what it
    # stages" is the ranking `unused_dependencies` could not give.
    {"key": "dependency_read_share", "title": "Dependencies read", "quantity": "share", "sortable": True},
]

_JOIN_ITEM_PROPERTIES = {
    "element": {"type": "string"},
    # `UX-343`: the three nested records a Plane 2 join carries per
    # element, and the count beside them. Thirty-one leaves reaching the
    # reader with no unit, in the block that exists to say what the
    # sandbox did with the cores it was given.
    "redundancy_count": {
        QUANTITY: "count",
        "description": "How many times this element repeated work it had already done.",
    },
    "dominant_binary": {
        "description": "The one binary that took most of this element's measured CPU.",
        "properties": {
            "count": {QUANTITY: "count", "description": "Processes this binary accounted for."},
            "cpu_us": {QUANTITY: "duration_us", "description": "CPU time those processes used between them."},
            "cpu_share": {
                QUANTITY: "share",
                "description": "That CPU over the element's own. High means one binary is the element.",
            },
            "wall_us": {QUANTITY: "duration_us", "description": "Wall-clock those processes spanned."},
        },
    },
    "serial_binary": {
        "description": "The binary whose work ran one process at a time.",
        "properties": {
            "cpu_us": {
                QUANTITY: "duration_us",
                "description": "CPU time this binary used while running one process at a time.",
            },
            "wall_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock it spanned doing so — close to its CPU time is the tell.",
            },
        },
    },
    "serial_stretch": {
        "description": "Sampled wall-clock this element spent at or under one core busy, and who held it; or not "
        "known, and why. Absent when the native report predates the sampled measurement.",
        "properties": {
            "known": {"description": "Whether the CPU samples covered enough of the span to measure it."},
            "reason": {"description": "Why it is unknown: no CPU samples, or too little of the span sampled."},
            "wall_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock of sampled windows at or under the serial line's cores busy.",
            },
            "sampled_us": {QUANTITY: "duration_us", "description": "Wall-clock the CPU sampler's windows covered."},
            "contended_us": {
                QUANTITY: "duration_us",
                "description": "Of that, low windows beside under one idle host core: contention, neither serial nor not.",
            },
            "span_us": {QUANTITY: "duration_us", "description": "The element's own process span it is a part of."},
            "share": {QUANTITY: "share", "description": "That wall-clock over the sampled, uncontended wall-clock."},
            "cores_line": {
                QUANTITY: "ratio",
                "description": "Cores busy (utime+stime per wall second) at or under which a window is serial.",
            },
            "observed_process_concurrency": {
                QUANTITY: "ratio",
                "description": "Processes alive on average inside those windows: alive, not running on a CPU.",
            },
            "jobs_one_us": {
                QUANTITY: "duration_us",
                "description": "Of that wall-clock, the part a live make or ninja -j1 invocation of this element "
                "covered; null when the native report predates it.",
            },
            "owners": {
                GROWS: False,
                "maxItems": 3,
                "description": "The command signatures alive longest inside those stretches, most first.",
                "items": {
                    "properties": {
                        "signature": {"description": "The normalised command line."},
                        "wall_us": {QUANTITY: "duration_us", "description": "Its wall-clock inside the stretches."},
                    }
                },
            },
        },
    },
    "starved": {
        "description": "Sampled wall-clock this element ran below its own uncontended rate while other work held the "
        "cores it lacked; or not known, and why. Absent when the native report predates the measurement.",
        "properties": {
            "known": {
                "description": "Whether CPU samples and 30 s sampled with no other element building were there to "
                "compare."
            },
            "reason": {
                "description": "Why it is unknown: no CPU samples, or under 30 s sampled with no other element building."
            },
            "wall_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock of windows below the uncontended rate while other work held the cores "
                "they lacked (beside under one idle host core when `reference` is null).",
            },
            "lost_us": {
                QUANTITY: "duration_us",
                "description": "The wall-clock that rate gap cost: each window's width times one minus its rate "
                "over the uncontended one.",
            },
            "uncontended_cores": {
                QUANTITY: "ratio",
                "description": "Duration-weighted 75th percentile of cores busy over the sampled time no other "
                "element was building in, whatever the host idle; over its windows with a host core free when "
                "`reference` is null.",
            },
            "reference": {
                "description": "How that rate was taken: over windows where no sibling element ran, or null from a native report that took it "
                "over windows with a host core free."
            },
            "span_us": {QUANTITY: "duration_us", "description": "The element's own process span it is a part of."},
            "sibling_wall_us": {
                QUANTITY: "duration_us",
                "description": "Of that wall-clock, the part another traced element was certainly building in; null when the "
                "report published only the aggregates, so the cause is not attributed.",
            },
            "sibling_lost_us": {
                QUANTITY: "duration_us",
                "description": "Of the rate gap's cost, the part inside that overlap.",
            },
            "unattributed_wall_us": {
                QUANTITY: "duration_us",
                "description": "Of that wall-clock, the part another element may have been building through (a "
                "lost exit, a sampled window no recorded process covers): neither a sibling's nor outside load.",
            },
            "unattributed_lost_us": {
                QUANTITY: "duration_us",
                "description": "Of the rate gap's cost, the part inside that unattributed time.",
            },
            "siblings": {
                GROWS: False,
                "maxItems": 3,
                "description": "The traced elements overlapping the starved windows longest, most first.",
                "items": {
                    "properties": {
                        "element": {"description": "The overlapping element."},
                        "wall_us": {QUANTITY: "duration_us", "description": "Its overlap with the starved windows."},
                    }
                },
            },
        },
    },
    "siblings": {
        "description": "The other Plane 1 builds overlapping this element's build span; absent when none did.",
        "properties": {
            "span_us": {QUANTITY: "duration_us", "description": "This element's Plane 1 build span."},
            "overlap_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock of that span with at least one other build running.",
            },
            "elements": {
                GROWS: False,
                "maxItems": 3,
                "description": "The overlapping builds, longest overlap first.",
                "items": {
                    "properties": {
                        "element": {"description": "The overlapping element."},
                        "overlap_us": {QUANTITY: "duration_us", "description": "Its overlap with this build."},
                    }
                },
            },
        },
    },
    "worst_redundancy": {
        "description": "The repeated work this element paid for most.",
        "properties": {
            "occurrence_count": {QUANTITY: "count", "description": "How many times the repeated work ran."},
            "total_duration_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock the repeated work cost across all its occurrences.",
            },
            "max_element_duration_us": {
                QUANTITY: "duration_us",
                "description": "The longest single occurrence of the repeated work.",
            },
            # `UX-1031`: not in `_ANALYZE_OPTIONAL`/declared before -
            # the styleguide audit's naive walker treated a join row's
            # ~28 own fields as a data-keyed map (its `datakeys()`
            # heuristic fires past 20 keys) and mis-attributed this to
            # a phantom `element_join[]{}.elements` path. The real
            # field is here.
            "elements": {
                GROWS: "elements that repeated the same command as this element's worst redundancy (subset, no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "Every element the repeated command ran under, not only the worst one.",
            },
            "example_cmd": {"description": "One example of the repeated command line."},
            "signature": {"description": "The normalised command the repeats share, redacted of run-specific tokens."},
            "worst_element": {
                "description": "The element this redundancy is "
                "attributed to — the one with the "
                "longest single occurrence."
            },
        },
    },
    "declared": {
        "type": "boolean",
        "description": "Whether Plane 1's declared graph knows this "
        "element. False means Plane 2 produced a name "
        "that looks like an element and is not one, "
        "and nothing may be recommended for "
        "it.",
    },
    "on_critical_path": {
        "type": "boolean",
        "description": "Whether this element is on the chain that sets the "
        "run's finish time. The second of the "
        "join's two denormalised Plane 1 facts, and the one "
        "that hides — it is "
        "the element's observed-critical flag "
        "under a different name, so a "
        "count of attributes appearing in both shapes does "
        "not see it. The map is the authority; the resolved "
        "element record takes it from there.",
    },
    "critical_path_share": {
        QUANTITY: "share",
        "description": "This element's share of the critical path — "
        "what the chain is made of, which is a "
        "different fact from what changing it is "
        "worth.",
    },
    "potential_saving_us": {
        QUANTITY: "duration_us",
        "description": "What removing this element's work entirely "
        "would take off the makespan. Not off the path: "
        "the difference is whatever enters the path "
        "behind it.",
    },
    "saving_share": {
        QUANTITY: "share",
        "description": "What fixing this element would take off the run, as a share of its wall-clock.",
    },
    "blast_radius": {
        QUANTITY: "count",
        "description": "How many elements a change here rebuilds. "
        "the one attribute in both of the entity's shapes, "
        "and a count here where the element's blast radius "
        "is a record — this is that record's own "
        "rebuild count, denormalised so the join table "
        "can sort on it. The map is the authority; the "
        "resolved element record takes it from there.",
    },
    "cores_busy": {
        INLINE: "name",
        QUANTITY: "ratio",
        "description": "CPU-seconds per wall-second inside the "
        "sandbox: 1.0 is one core saturated, 4.0 is "
        "four. Measured by Plane 2, absent without it.",
    },
    "cpu_coverage": {
        QUANTITY: "share",
        "description": "How much of this element's wall-clock Plane 2 "
        "actually observed. A low coverage makes "
        "its cores busy a sample rather than a "
        "measurement.",
    },
    "requested_jobs": {
        QUANTITY: "count",
        "description": "The parallelism the element's own build "
        "commands asked for, read from the observed "
        "argv — not what BuildStream granted.",
    },
    # `UX-894`: what BuildStream granted, which is the number the ratio
    # divides by. Two numbers that can disagree are two fields.
    "resolved_jobs": {
        QUANTITY: "count",
        "description": "The width BuildStream resolved for this "
        "element, from `graph.json`. `notparallel` is a "
        "width of one, not a missing value; an element "
        "with no resolved width gets no ratio.",
    },
    "jobs_denominator": {
        "description": "Which of the two widths the achieved ratio "
        "divided by. `graph` is the resolved width; "
        "absent means no ratio was computed. Achieved "
        "concurrency above the granted width is held at "
        "1.0 and reported as a finding instead."
    },
    "peak_rss_bytes": {
        QUANTITY: "bytes",
        "description": "The largest single process's resident memory, "
        "which is what a builder count has to be "
        "multiplied against. A maximum: adding two "
        "elements' peaks claims they overlapped, which "
        "this cannot say — unlike the counters below, "
        "which are sums and may be added.",
    },
    # `UX-383`: the CPU quantity beside `cores_busy`'s ratio, and
    # `UX-379`'s three pressure axes. All four counters are summed over
    # the element's processes - the opposite of `peak_rss_bytes` above,
    # and the reason each says which it is here rather than leaving a
    # reader to guess from the name.
    "cpu_us": {
        QUANTITY: "duration_us",
        "description": "CPU this element's own processes burned, "
        "by the kernel's count where that is more. "
        "Cores busy is the rate and this is the "
        "quantity: an element can be CPU-bound and "
        "cheap, or idle and enormous, and a reader "
        "chasing one is not chasing the other.",
    },
    "fuse_cpu_us": {
        QUANTITY: "duration_us",
        "description": "CPU of the buildbox-fuse serving this element's sandbox files. It is not part of CPU burned "
        "or cores busy, and grows with the files the sandbox opens and writes. Absent where none was read.",
    },
    "read_bytes": {
        QUANTITY: "bytes",
        "description": "Block-layer reads summed over this element's "
        "processes — what reached the device. Zero is a "
        "measurement rather than a gap: a read served "
        "from the page cache never got there.",
    },
    "runq_us": {
        QUANTITY: "duration_us",
        "description": "Time the element's processes were ready to run with no core free, summed over them. "
        "Beside the CPU of the same processes it tells an element starved by a full host from one that waits on "
        "something else. Null when no process was measured, never 0.",
    },
    "runq_cpu_us": {
        QUANTITY: "duration_us",
        "description": "CPU time of the processes whose wait for a core was measured.",
    },
    "runq_measured": {
        QUANTITY: "count",
        "description": "How many of the element's processes had their wait for a core measured.",
    },
    "runq_unmeasured": {
        QUANTITY: "count",
        "description": "How many of the element's processes have no measured wait for a core.",
    },
    "written_bytes": {
        QUANTITY: "bytes",
        "description": "Block-layer writes summed the same way, which "
        "is what separates an element that was slow "
        "writing from one that was slow computing.",
    },
    "major_faults": {
        QUANTITY: "count",
        "description": "Faults that went to disk, summed — the page "
        "pressure a memory-starved host produces, and "
        "the signal that a build is swapping rather "
        "than working.",
    },
    "involuntary_switches": {
        QUANTITY: "count",
        "description": "The run queue preempting a process that still "
        "had work, summed. It rises with "
        "oversubscription, which is how an element "
        "slowed by its siblings is told from one slowed "
        "by its own work.",
    },
    "native_findings": {
        "type": ["array", "null"],
        GROWS: "finding ids attributed to this element (subset of findings, no cap)",
        "items": {"type": "string"},
    },
    "unused_dependencies": {
        "type": ["array", "null"],
        GROWS: "this element's own declared edges Plane 2 read "
        "nothing from (bounded by that element's own "
        "dependency count, not the full run, no cap seen)",
        "items": {"type": "string", "description": "element uid"},
    },
    "assessed_dependencies": {
        QUANTITY: "count",
        "description": "The dependencies Plane 2 could judge for this "
        "element — the ones it saw opened plus the ones "
        "it saw nothing from. Not the declared edge "
        "count: a dependency with no observed opens at "
        "all is uncovered, and scoring it as unread "
        "would turn a gap in the capture into a "
        "finding.",
    },
    "dependency_read_share": {
        QUANTITY: "share",
        "description": "How many of those were read, as a share, and "
        "so what the unused dependencies are a list *of*. "
        "Absent where Plane 2 assessed nothing — "
        "\"every edge was read\" and \"nobody looked\" "
        "are different claims.",
    },
    "aggregating_dependencies": {
        "type": ["array", "null"],
        GROWS: "dependencies whose measurement this element's own reading includes (subset, no cap seen)",
        "items": {"type": "string", "description": "element uid"},
        "description": "Dependencies this element's own reading aggregates rather than reads independently.",
    },
    "recommendations": {
        "type": ["array", "null"],
        GROWS: "recommendation steps for this element (small, no cap seen)",
        "items": {"type": "object"},
    },
}

# UX-217: every unit a finding's `evidence` can be in, declared rather
# than sniffed from the key's name. Each was checked against a rendered
# value rather than inferred from its suffix - `primary` is 0.875 and a
# share, `cores_busy` is 1.60 and a ratio, `envelope_mb` is 613.7 and
# megabytes - because a guessed unit is exactly the error UX-201
# exists to stop, and `_us` is the only suffix in this vocabulary that
# is safe to read mechanically.
# UX-217 declared what each evidence key *is*; UX-220 makes each say so
# in words too. Quantity and sentence are declared together here so a key
# cannot acquire one without the other - the completeness guard reads
# this table, and a new key with no sentence fails it.
#: `UX-676`: both interval tables are the same row, so the columns are
#: declared once. Two populations of one shape, not two shapes.
#: `UX-677`: the per-element max-jobs advisor's own table, on
#: `capacity_recommendation` rather than a contract of its own.
_MAX_JOBS_ADVICE_COLUMNS = [
    {"key": "element", "title": "Element", "sortable": True},
    {"key": "current_max_jobs", "title": "Current", "quantity": "count", "sortable": True},
    {"key": "recommended_max_jobs", "title": "Recommended", "quantity": "count", "sortable": True},
    {"key": "max_jobs_change", "title": "Change", "quantity": "count", DIRECTION: "higher_is_better", "sortable": True},
    {"key": "local_max_concurrency", "title": "Most seen overlapping", "quantity": "count", "sortable": True},
    {"key": "samples_in_span", "title": "Host samples in span", "quantity": "count", "sortable": True},
    {"key": "refusal", "title": "Refusal"},
    # `UX-831`: flat, not `priced.cost_us` - a nested `priced` object
    # drew its own table per row, four levels deep. `priced` stays on
    # the row (see the array's own description) so a consumer keeps
    # the whole replay record; these two columns are what a reader sees.
    {
        "key": "price_cost_us",
        "title": "Price",
        "quantity": "duration_us",
        DIRECTION: "lower_is_better",
        "sortable": True,
    },
    {
        "key": "price_refusal",
        "title": "Why not priced",
        "description": "Why a changed recommendation was not priced: a "
        "raise this run has no evidence for, or no Plane 2 "
        "binary cost measurement. Absent when `priced` is "
        "set or `refusal` already explains the row.",
    },
]


_INTERVAL_COLUMNS = [
    # `UX-823`: an offset from the run's start; `start_us` stays on the
    # row for the Perfetto bounds and is not a column.
    {"key": "start_offset_us", "title": "From (after the run's start)", "quantity": "duration_us"},
    {"key": "duration_us", "title": "For", "quantity": "duration_us"},
    {"key": "busy_cores", "title": "Cores busy", "quantity": "count", "sortable": True},
    {"key": "capacity_cores", "title": "Of", "quantity": "count"},
    {"key": "busy_share", "title": "Share", "quantity": "share"},
    {"key": "lost_core_seconds", "title": "Lost core-seconds", "quantity": "count", "sortable": True},
    {"key": "load1", "title": "Load", "quantity": "count"},
    # `UX-860`: additive - `overcommitted`'s own test reads this,
    # `_row` only started publishing it.
    {"key": "swapped_out", "title": "Pages swapped out", "quantity": "count", "sortable": True},
    {"key": "building", "title": "Building (with its max-jobs)"},
    {"key": "ready_not_dispatched", "title": "Ready, not dispatched"},
    {"key": "just_finished", "title": "Just finished"},
    {"key": "successors_waiting", "title": "Successors waiting"},
    {"key": "trace_query", "title": "In Perfetto"},
]


_EVIDENCE_FIELDS = {
    # Durations.
    "category_us": ("duration_us", "Wall-clock in the attribution category this finding is about."),
    "certified_headroom_us": (
        "duration_us",
        "What better scheduling alone could recover, from the certified "
        "floor. Zero means the scheduler is not the constraint.",
    ),
    "failed_task_us": (
        "duration_us",
        "Wall-clock spent in tasks that then failed — work the run paid for and did not keep.",
    ),
    "joint_saving_us": (
        "duration_us",
        "The most that fixing the named elements together can save, with them at no time at all. "
        "Less than their sum, because their savings overlap on the path.",
    ),
    "lb_us": (
        "duration_us",
        "The resource lower bound: no schedule of this recorded work on these capacities finishes sooner.",
    ),
    "path_us": ("duration_us", "The critical path's duration — the chain, not the wall-clock."),
    "sum_of_individual_us": (
        "duration_us",
        "Each element's saving priced alone, added up — above the joint "
        "saving when they overlap, below it when they compound. Published "
        "beside the joint saving to show the gap.",
    ),
    "swap_start_offset_us": ("duration_us", "Offset from the run's start where the earliest swapping window opens."),
    "swap_end_offset_us": ("duration_us", "Offset from the run's start where the latest swapping window closes."),
    "t_infinity_us": (
        "duration_us",
        "The critical path with builders unlimited — the floor the graph's shape imposes by itself.",
    ),
    "transfer_us": ("duration_us", "Wall-clock spent moving artifacts rather than building them."),
    # Shares and ratios.
    "criticality_probability": (
        "share",
        "How often this element came out on the critical path across the "
        "schedules considered — not a certainty that it is on it.",
    ),
    "efficiency_score": (
        "share",
        "Makespan against the certified floor. Measured against a bound this run proved, never against an ideal build.",
    ),
    "hit_share": ("share", "Cache hits as a share of lookups."),
    "top_hit_share": ("share", "The top project's own elements restored over its elements, beside a junction's."),
    "largest_wait_share": ("share", "The biggest single wait category, as a share of wall-clock."),
    "primary": ("share", "How much of this run's own record supports the conclusion."),
    "share": ("share", "This finding's quantity as a share of the run's wall-clock."),
    "share_of_host": ("share", "As a share of what the host offers — not of what the build asked for."),
    "share_of_path": ("share", "As a share of the critical path — not of wall-clock."),
    "target_closure_hit_share": (
        "share",
        "Cache hits within the target's own dependency closure, which is the part a change to the target can affect.",
    ),
    "transfer_share": ("share", "Artifact transfer as a share of wall-clock."),
    "zero_slack_share": (
        "share",
        "Elements with no slack, as a share of all of them — how much of the graph sits on a critical path.",
    ),
    # Counts.
    "blast_count": ("count", "Elements a change here rebuilds, transitively."),
    "dependency_stages": (
        "count",
        "Levels the graph's elements group into by their longest "
        "dependency chain — an element sits one level below its deepest "
        "dependency.",
    ),
    "widest_stage": (
        "count",
        "Elements in the largest dependency level — how many share one "
        "depth, not a bound on how many can build at once.",
    ),
    "zero_slack_off_path": (
        "count",
        "Zero-slack elements that are not on the critical path this run "
        "reported — each one is a second path of the same length. Zero "
        "means one chain.",
    ),
    "builders": ("count", "Builder slots this run recorded. BuildStream's scheduler slots, not host cores."),
    "built_elements": ("count", "Elements that actually built, rather than coming from cache."),
    "cached_elements": ("count", "Elements served from cache, whose recorded time is a restore and not work."),
    "critical_path_cached": (
        "count",
        "Critical-path elements that came from cache — each one makes "
        "the path's duration a restore time, not a build time.",
    ),
    "direct_count": ("count", "Immediate consumers only, not the transitive closure."),
    "element_count": ("count", "Elements this finding is about."),
    "elements_measured": ("count", "Elements the process capture measured, which can be fewer than the run built."),
    "failed_count": (
        "count",
        "Elements that failed. The time they spent was paid and not "
        "kept, so it counts against the run without building anything.",
    ),
    "failed_task_count": ("count", "Tasks that failed. Higher than the element count when a task was retried."),
    "first_builders_that_does_not_fit": (
        "count",
        "The smallest builder count whose measured peaks would exceed "
        "the host's memory. A bound from what was measured, not advice.",
    ),
    "host_cpu_count": ("count", "Cores the host reported. Not what the build was allowed to use."),
    "native_max_jobs": (
        "count",
        "The build system's own parallelism inside one element (--max-jobs) — a separate axis from builder count.",
    ),
    "recommended_builders": (
        "count",
        "The builder count this run's evidence supports, bounded by memory wherever memory was measured.",
    ),
    "swap_window_count": ("count", "Overcommitted windows that recorded a page written to swap."),
    # `UX-1359`: below-granted-width's top element and its rule.
    "saving_us": ("duration_us", "What whatif says making this element instant takes off the makespan."),
    "granted_jobs": ("count", "The width BuildStream resolved for the element: the cores its busy figure is out of."),
    "saving_share_floor": ("share", "The least share of the build a saving must be for the line to fire."),
    "width_share_ceiling": ("share", "Cores busy over granted width must be under this for the line to fire."),
    # `UX-1572`: host-saturated's figures.
    "serial_us": (
        "duration_us",
        "Wall-clock the element spent at or under the serial line, which the projection keeps whole.",
    ),
    "projected_wall_us": (
        "duration_us",
        "The element's wall on that many logical cores, a lower bound: ninja's own chain is not modelled.",
    ),
    "swapped_out_pages": ("count", "Pages written to swap across the named windows — `pswpout`'s delta, summed."),
    "violation_count": (
        "count",
        "Ordering violations in the recorded log; each weakens the timings.",
    ),
    # Everything else.
    "envelope_bytes": ("bytes", "Peak resident memory the run would need at the recommended builder count."),
    "host_memory_bytes": ("bytes", "Memory the host reported, which the memory ceiling is computed against."),
    "cores_busy": (
        "ratio",
        "CPU-seconds per wall-second inside the element — how much parallelism its own build actually achieved.",
    ),
    "measured_us": ("duration_us", "Wall-clock actually measured, as opposed to estimated."),
    # `UX-896`: the cache's ceiling. Every one of these is null rather
    # than zero when the capture did not record it.
    "quota_bytes": ("bytes", "The local artifact cache's configured ceiling, resolved against the volume it sits on."),
    "volume_total_bytes": ("bytes", "The size of the filesystem the cache directory is on."),
    "quota_over_volume_bytes": (
        "bytes",
        "How much the quota exceeds what that volume can give after the "
        "reserved share — a ceiling the disk will not let the cache reach.",
    ),
    "cache_used_bytes": ("bytes", "What the CAS occupies, walked at capture time."),
    "used_share": ("share", "What the cache holds over what its quota allows it to."),
    "headroom_bytes": ("bytes", "Quota less what is used; negative is the shortfall."),
    "low_watermark_share": ("share", "The share of the quota BuildStream retains when it cleans up."),
    # `UX-897`: the rate beside the share.
    "transfer_bytes": (
        "bytes",
        "What the host moved while this build ran — its own interface "
        "counters, so an upper bound on what the build moved.",
    ),
    "transfer_rate_bytes_per_s": (
        "bytes",
        "Bytes over the wall-clock the transfers occupied, which is the rate the link actually achieved.",
    ),
    "transfer_window_us": ("duration_us", "The wall-clock the transfers occupied, as a union of their spans."),
}

# `UX-346`: the evidence keys whose sentence stays beside the number,
# by the same two rules the schema nodes use - a label that invites the
# wrong reading, or a caveat that changes what a reader would do. A
# finding is the one place on the page a reader acts from, so a denial
# printed one click away is a denial nobody meets.
_EVIDENCE_INLINE = {
    "share_of_path": "name",  # not of wall-clock
    "share_of_host": "name",  # not of what the build asked for
    "path_us": "name",  # the chain, not the wall-clock
    "criticality_probability": "name",  # not a certainty
    "sum_of_individual_us": "caveat",  # double-counts the overlap
}
# `certified_headroom_us` was a sixth candidate and is deliberately not
# here: `decision.certified_headroom_us` carries a different sentence
# for the same name - "repeated here from `floors`" rather than a
# caveat - and a name that renders inline in one block and behind a
# door in another is the drift `UX-341` forbids under a new heading.
# One name, one treatment, or neither.

EVIDENCE_QUANTITIES: dict[str, dict] = {
    key: (
        {QUANTITY: quantity, "description": sentence}
        | ({INLINE: _EVIDENCE_INLINE[key]} if key in _EVIDENCE_INLINE else {})
    )
    for key, (quantity, sentence) in _EVIDENCE_FIELDS.items()
}

# `UX-343`: the *structured* members of a finding's evidence. The scalars
# above have been declared since `UX-217`; the tables and maps a finding
# carries beside them had nothing, so a finding that showed its rows
# printed durations and shares as bare numbers while the same columns
# rendered correctly one section away.
#
# These mirror the shapes they are drawn from rather than restating
# them: what a finding shows is a slice of a published population, and
# a slice that disagreed with its source about a unit would be worse
# than a slice with no unit at all.
EVIDENCE_QUANTITIES.update(
    {
        # `UX-341`: `change` used to be here as a `share` *and* on
        # `capacity_recommendation` as a count of builders. One name, two
        # dimensions - so the count was renamed for what it counts, and the
        # share went with it, because after the rename nothing emitted a
        # finding key called `change` at all.
        "builders_change": {
            QUANTITY: "count",
            DIRECTION: "higher_is_better",
            INLINE: "name",
            "description": "Recommended builders minus configured builders, signed — "
            "negative means the run asked for more than something "
            "can serve.",
        },
        # `UX-344`: `findings[].evidence.blast_radius` is gone - it was a
        # slice of `elements.blast_radius`, keyed by element uid, published
        # a second time inside the finding that names those elements. What
        # is left of that evidence is the distribution, which is a property
        # of the run and not of any element.
        #
        # `UX-681`: and it was never declared here. `macro_micro` is
        # chain-bound, so `blast-radius-ranking` is not emitted on either
        # committed fixture and the fifteen leaves under it reached no
        # census. The mirror below *is* emitted, which is how the gap was
        # found; both are declared now, from the same helper the top-level
        # sections use, so a slice cannot disagree with its source.
        "blast_radius_distribution": _distribution(
            "count", "blast radius in this graph", "The population this finding's ranking is placed in."
        ),
        "fan_in_distribution": _distribution(
            "count", "fan-in in this graph", "The population this finding's ranking is placed in."
        ),
        "constraints": {
            GROWS: False,
            "maxItems": 3,
            "items": {
                "properties": {
                    "allows": {QUANTITY: "count", "description": "How many builders this particular ceiling permits."},
                    "clamped_from": {
                        QUANTITY: "count",
                        "description": "The CPU figure before it was capped "
                        "to the host's cores — present only when it was.",
                    },
                }
            },
        },
        "rows": {
            GROWS: False,
            "maxItems": 4,  # `TIME_CONCENTRATION_SHOWN_MAX`
            "items": {
                "properties": {
                    "duration_us": {
                        QUANTITY: "duration_us",
                        "description": "How long this row's element took in this run.",
                    },
                    "realizable_saving_us": {
                        QUANTITY: "duration_us",
                        "description": "How much shorter the critical path is with it at no time.",
                    },
                    "share_of_path": {
                        INLINE: "name",
                        QUANTITY: "share",
                        "description": "How much of the chain this row's element accounts for.",
                    },
                }
            },
        },
        # UX-1401: `pruning-edge`'s replay and the edges it priced.
        "baseline_makespan_us": {QUANTITY: "duration_us", "description": "The run replayed over its builders."},
        "candidate_edges": {
            QUANTITY: "count",
            "description": "Build edges whose removal prunes the target's closure.",
        },
        "priced_edges": {
            QUANTITY: "count",
            "description": "Of those, the ones replayed; the rest could not beat the line or the third row "
            "by the baseline less their longest remaining chain or busiest resource, or met the replay cap.",
        },
        "read_edges": {
            QUANTITY: "count",
            "description": "Proposed edges set aside because Plane 2 saw the successor open the predecessor's files.",
        },
        "edges": {
            GROWS: False,
            "maxItems": 3,  # `PROPOSALS_SHOWN`
            "items": {
                "properties": {
                    "removed_us": {
                        QUANTITY: "duration_us",
                        "description": "The replay's drop with only the pruned elements gone: work removed, "
                        "never work moved.",
                    },
                    "pruned_count": {QUANTITY: "count", "description": "Elements only this edge pulled in."},
                }
            },
        },
        "latent_heavies": {
            GROWS: False,
            "maxItems": 2,  # `LATENT_HEAVIES_SHOWN`
            "items": {
                "properties": {
                    "duration_us": {
                        QUANTITY: "duration_us",
                        "description": "This element's duration, off the chain today.",
                    },
                }
            },
        },
        # `UX-1031`: this key's *evidence* value is a map (element -> share),
        # capped at `CRITICALITY_SHOWN` - not the scalar `_EVIDENCE_FIELDS`
        # entry of the same name, which describes a different, genuinely
        # scalar reading elsewhere. The override below wins (`dict.update`).
        "criticality_probability": {
            GROWS: False,
            "maxItems": 3,  # `CRITICALITY_SHOWN`
            "additionalProperties": {QUANTITY: "share"},
            "description": "The top elements by observed criticality, keyed by uid.",
        },
        # `UX-680`: the two `remote-execution-whatif` projections. A nested
        # object each, not a row - there is exactly one of each per finding
        # - so `properties` rather than `items`, the shape `evidence` itself
        # already uses one level up.
        "unbounded_builders": {
            "properties": {
                "wall_us_before": {
                    QUANTITY: "duration_us",
                    "description": "The sweep's own makespan at the configured PROCESS capacity.",
                },
                "wall_us_after": {
                    QUANTITY: "duration_us",
                    "description": "The same sweep's makespan at the task count — "
                    "the chain floor no more builders can beat.",
                },
                "builders_before": {QUANTITY: "count", "description": "The configured PROCESS capacity."},
                "builders_after": {
                    QUANTITY: "count",
                    "description": "The task count — past this, no more work can start whatever the capacity.",
                },
            }
        },
        "compiler_offload": {
            "properties": {
                "wall_us_before": {QUANTITY: "duration_us", "description": "The critical path's own duration."},
                "wall_us_after": {
                    QUANTITY: "duration_us",
                    "description": "The same path with its compiler/linker CPU "
                    "seconds removed — an upper bound, not a "
                    "measurement, on a declared assumption.",
                },
            }
        },
    }
)


# `UX-344`: the views over the one element table, now declared on
# `elements` - the key that holds it - rather than on the namespace
# it used to be a row of.
# UX-289: the views over the one element table.
#
# `UX-268` joined the six element-keyed signals into one row per
# element, and that table then had to serve every question at
# once - 13 columns on the 1,202-element run. These name the
# questions a reader actually arrives with, and each shows the
# four to six columns that answer one.
#
# Every population here is a **filter over a published field**,
# which is what `UX-288` made possible: `from` reads a selection
# the payload already publishes once (and takes its order from
# it), `where` tests a column the element records already carry.
# Nothing here computes a membership the payload does not have -
# Direction 7's boundary, and the reason `UX-288` came first.


def _ranked_by(column: str, *more: str) -> list[str]:
    """The four figures every labelled view has, the one it ranks by beside the element's name."""
    figures = ["realizable_saving_us", "element_durations", "runq_us", "rebuild_count"]
    return ["element", column, *[name for name in figures if name != column], *more]


_ELEMENT_PRESETS = [
    # `UX-4656`: a view with a `label` is a button over the table, the others are in its list; the same figures in each,
    # the one it ranks by first.
    {
        "name": "All elements",
        "label": "What a fix saves",
        "question": "Which element should I look at?",
        "columns": _ranked_by("realizable_saving_us"),
        # `UX-4627`: what fixing it saves, where the path sets the length; then, and elsewhere, what it took.
        "sort": {"column": "realizable_saving_us", "direction": "desc", "then": "element_durations"},
    },
    {
        "name": "Longest",
        "label": "Longest",
        "question": "Which element took the longest?",
        "columns": _ranked_by("element_durations"),
        "requires": ["realizable_saving_us"],
        "sort": {"column": "element_durations", "direction": "desc"},
    },
    {
        "name": "Critical path",
        "label": "On the path",
        "question": "Which elements are on the chain that binds?",
        # In the order the chain runs, which is the order the
        # selection is published in - the page does not need to know
        # what a critical path is to draw it in the right order.
        "from": "critical_path_detail",
        "columns": _ranked_by("element_durations", "unweighted_depth"),
    },
    {
        "name": "Latent heavies",
        "label": "Big, off the path",
        "question": "What is big and off the chain?",
        # UX-1193: the section's population, so one name counts one set.
        "from": "latent_heavies",
        "columns": _ranked_by("element_durations", "slack"),
    },
    {
        "name": "Waited for a core",
        "label": "Waited for a core",
        "question": "Which element waited the longest for a free core?",
        "columns": _ranked_by("runq_us"),
        "requires": ["runq_us"],
        "sort": {"column": "runq_us", "direction": "desc"},
    },
    {
        "name": "Rebuilds the most",
        "label": "Rebuilds the most",
        "question": "Which element rebuilds the most others when it changes?",
        "columns": _ranked_by("rebuild_count"),
        "requires": ["rebuild_count"],
        "sort": {"column": "rebuild_count", "direction": "desc"},
    },
    {
        "name": "Leaves",
        "question": "What could be deferred?",
        "where": {"column": "is_leaf", "equals": True},
        "columns": [
            "element",
            "element_durations",
            "unweighted_depth",
            "downstream_count",
            "element_kind",
            "is_structural_kind",
            "is_potentially_deferrable",
            "deferral_risk",
        ],
        "sort": {"column": "element_durations", "direction": "desc"},
    },
    {
        "name": "Choke points",
        "question": "What does everything wait on?",
        "from": "bottleneck.choke_points",
        "columns": [
            "element",
            "element_durations",
            "unweighted_depth",
            "downstream_count",
            "weighted_duration_us",
            "element_kind",
        ],
    },
    # `UX-829`: the joined fields with no view of their own - measured
    # on the scale export, `unweighted_depth`, `criticality_probability`
    # and `fan_in` reached no column at all, and `slack` and
    # `blast_radius.weighted_duration_us` reached one only by accident
    # of being in a different question's columns.
    # `UX-829`: the name carries no punctuation, matching every other
    # preset here - `test_the_rail_names_every_view_and_links_to_it`
    # only URL-encodes the space, and a `?` would need `%3F` too.
    {
        "name": "What does my element wait on",
        "question": "What does my element wait on?",
        "columns": [
            "element",
            "element_durations",
            "unweighted_depth",
            "slack",
            "probability",
            "direct_count",
            "weighted_duration_us",
        ],
        "sort": {"column": "slack", "direction": "asc"},
    },
    # UX-338: the two-plane join, as a *view* of this table
    # rather than a second table of the same eleven elements.
    # `UX-215` published `element_join` and the page drew it on
    # its own, so every reader of a two-plane snapshot has seen
    # the whole population twice since then - which `UX-289` had
    # already ruled out. The columns are the join's: what the
    # sandbox actually did with the cores it was given.
    #
    # A run with no Plane 2 report carries none of these
    # columns, and `presetTable` drops a preset whose columns
    # are all absent - so this appears exactly when there is
    # something behind it, which is `UX-194`'s dead-control
    # rule at the level of a view.
    {
        "name": "Plane 2 (sandbox)",
        "question": "Compute-bound, or badly built?",
        "columns": [
            "element",
            "element_durations",
            "unweighted_depth",
            "cores_busy",
            "requested_jobs",
            "peak_rss_bytes",
        ],
        # Without these the view is `element_durations` under a
        # heading that promises the sandbox, so it is not offered
        # at all on a run that captured no Plane 2.
        "requires": ["cores_busy", "requested_jobs", "peak_rss_bytes"],
        "sort": {"column": "element_durations", "direction": "desc"},
    },
]

# `UX-344`: the two namespaces, and what stands where they did.
#
# Measured on the emitted `analyze/v3`: 57% of the golden report's
# leaves and 67% of `macro_micro`'s sat deeper than three levels, and
# two of those levels carried nothing at all. `signals` and `structural`
# were maps of *named tables* - neither held a value of its own, and
# both cost every table below them a level. Each table is a top-level
# key now, carrying the `bga:rail` its namespace used to carry for it,
# which is what the reader's rail and `UX-286`'s chapters group by
# anyway.
#
# `metrics` and `summary` are `graph_metrics` and `graph_summary`: at
# the top level they would be two of the most generic names in the
# document, and the page already draws a `summary` section - the run's
# own scalars - that a second one would have collided with.
_STRUCTURAL_TABLES = {
    # `UX-343`: `metrics`, `summary` and `deferrability` said
    # nothing about a single one of their members - twenty-six
    # leaves reaching the reader as bare numbers, in the block
    # whose whole job is to describe the graph's shape.
    "metrics": {
        "description": "The graph's shape as numbers, independent of how long anything took.",
        "properties": {
            "num_elements": {QUANTITY: "count", "description": "How many elements this run's graph holds."},
            "num_edges": {QUANTITY: "count", "description": "How many dependency edges this run's graph holds."},
            "max_depth": {
                QUANTITY: "count",
                "description": "The longest chain of build dependencies, in edges. Runtime ones are left out.",
            },
            "avg_fanin": {
                QUANTITY: "ratio",
                "description": "Direct dependencies per element, averaged; the average fan-out by construction (an edge is one in-edge and one out-edge).",
            },
            "avg_fanout": {
                QUANTITY: "ratio",
                "description": "Direct dependents per element, averaged; the average fan-in by construction (an edge is one in-edge and one out-edge).",
            },
            "max_parallelism": {
                QUANTITY: "count",
                "description": "The most elements at one depth, by build dependencies alone.",
            },
            "avg_parallelism": {
                QUANTITY: "ratio",
                "description": "Elements that could run at once, averaged over the graph's levels.",
            },
            "critical_path_length": {QUANTITY: "count", "description": "Elements on the chain, not its duration."},
            "critical_path_share": {
                QUANTITY: "share",
                "description": "The chain's length over the graph's depth.",
            },
            "serialization_share": {
                QUANTITY: "share",
                "description": "How much of the graph has to run one thing after another.",
            },
            "cyclomatic_complexity": {
                QUANTITY: "count",
                "description": "Edges minus elements plus one — how tangled the graph is.",
            },
        },
    },
    # `UX-535`: `total_elements`, `critical_path_length` and
    # `max_parallelism` were assigned from the same `metrics` object
    # `graph_metrics` publishes, so they are declared only there.
    "summary": {
        "description": "What the shape costs, for a reader who wants the consequence rather than the measurements.",
        "properties": {
            "bottleneck_count": {QUANTITY: "count", "description": "Elements everything funnels through."},
            "deferrable_leaves": {QUANTITY: "count", "description": "Leaf elements nothing downstream is waiting on."},
            "best_case_speedup": {
                QUANTITY: "ratio",
                "description": "How much faster this graph would be with unlimited "
                "capacity and critical-path elements that took no time. "
                "A multiplier, and a ceiling rather than a plan.",
            },
        },
    },
    "deferrability": {
        "properties": {
            "total_deferrable_work_us": {
                QUANTITY: "duration_us",
                "description": "Work that could be moved out of this build without anything waiting for it.",
            },
            "recommended_deferrals": {
                GROWS: "low-risk deferrable leaves (subset of elements, no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "The leaves recommended for deferral — "
                "a subset chosen by risk, not the whole "
                "deferrable population.",
            },
        }
    },
    # UX-303: the graph's width, level by level - an ordered
    # numeric array whose order *is* the axis, which is what
    # `bga:series` says. Drawn as a sparkline with the sentence
    # beside it naming the unit this hint declares; below three
    # levels it is a sentence and no drawing, because two
    # points joined by a line claim a trend two points cannot
    # make.
    "parallelism": {
        "properties": {
            # `UX-343`: the four scalars beside the series, and
            # the series' own values.
            # `UX-641`: one row per level, naming its members. Until
            # `analyze/v6` this was `[0, 1, … n-1]` under the
            # description belonging to `width_at_level` beside it - the
            # row number, published, described as something else.
            #
            # The members are `_compute_level_decomposition`'s, which
            # runs on the **gating** graph (`UX-52`). They are not
            # `elements.unweighted_depth` grouped by depth: that is the
            # full graph, and the two disagree by
            # `[0,-2,0,0,0,0,0,0,+1,0,0,0,+1,0]` on the 1,202-element
            # synthetic run.
            "levels": {
                GROWS: "graph depth (levels), each level's own membership grows with elements",
                "description": "One row per level of the graph, from the roots down: how wide it is and "
                "which elements sit on it.",
                KEYED_BY: KEYED_BY_ELEMENTS,
                COLUMNS: [
                    {
                        "key": "level",
                        "title": "Level",
                        "quantity": "count",
                        "sortable": True,
                        "description": "Longest path in edges from a source. Roots are level 0.",
                    },
                    {
                        "key": "width",
                        "title": "Elements here",
                        "quantity": "count",
                        "sortable": True,
                        "description": "How many elements sit at this level of the graph.",
                    },
                    # No `role: "element"`: this cell is a *list* of
                    # uids, and `elementColumn` would anchor one
                    # Inspect link at the whole JSON string.
                    #
                    # `UX-655`/`UX-1031`: this row is declared by its
                    # `bga:columns` alone (`test_a_row_can_be_declared_
                    # by_its_columns_alone` forbids giving `levels` an
                    # `items`), so this column's own growth claim lives
                    # on the column spec itself, not on a row `items`
                    # this table may not carry.
                    {
                        "key": "elements",
                        "title": "Which elements",
                        GROWS: "elements at that level (subset of "
                        "elements, no cap — drawn by bespoke code, "
                        "not the row cap or fold machinery)",
                        "description": "The elements on this level — what "
                        "could run at once, once "
                        "everything above it is built.",
                    },
                ],
            },
            "min_width": {
                QUANTITY: "count",
                "description": "The narrowest level of the graph — where it is closest to serial.",
            },
            "max_width": {QUANTITY: "count", "description": "The widest level of the graph — its most parallel point."},
            "mean_width": {
                QUANTITY: "ratio",
                "description": "Elements per level of the graph, averaged over the levels.",
            },
            "width_uniformity": {
                QUANTITY: "share",
                "description": "How evenly the width is spread. Low means the graph pinches somewhere.",
            },
            "width_at_level": {
                GROWS: "graph depth (levels), 1:1 with parallelism.levels",
                # `UX-343`: the series declared its axis and not
                # the values on it.
                "items": {QUANTITY: "count", "description": "The graph's width at this level."},
                SERIES: "level",
                "description": "How many elements sit at each "
                "depth of the graph, from the "
                "roots down. The shape of this "
                "series is the shape of what can "
                "run at once.",
            },
        },
    },
    "bottleneck": {
        "description": "Where work funnels through one element, and how much waits behind it.",
        "properties": {
            "serial_chain_length": {
                QUANTITY: "count",
                "description": "The longest run of elements that must go one after another.",
            },
            "longest_serial_chain": {
                GROWS: "elements on the longest chain (subset of elements, no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "The chain itself, in walk order — the one exhibit the serial chain length counts.",
            },
            # UX-830: `longest_serial_chain` keeps one exhibit; a
            # second chain a second shorter than the first moves the
            # critical path there the moment the first is split, and
            # this is where a reader finds it before the next capture.
            "serial_chains": {
                GROWS: False,
                "maxItems": 40,  # `SERIAL_CHAINS_MAX`
                "description": "One row per element to split, with the heaviest non-branching run of elements it "
                "is the longest member of, ranked by how much of the build's duration that run accounts for.",
                QUESTION: "Which chain should I split first?",
                COLUMNS: [
                    {"key": "rank", "title": "Rank", "sortable": True},
                    {
                        "key": "best_split",
                        "title": "Split this first",
                        "role": "element",
                        "sortable": True,
                        "description": "The member whose duration is "
                        "largest — splitting it shortens "
                        "this chain the most.",
                    },
                    {
                        "key": "weighted_duration_us",
                        "title": "Total",
                        "quantity": "duration_us",
                        "sortable": True,
                        "description": "The members' durations, summed.",
                    },
                    {"key": "length", "title": "Length", "quantity": "count", "sortable": True},
                    {
                        "key": "wall_share",
                        "title": "Of longest path",
                        "quantity": "share",
                        "sortable": True,
                        "description": "This chain's duration over the run's longest weighted path.",
                    },
                    {
                        "key": "members",
                        "title": "Members",
                        "sortable": False,
                        "description": "The chain, in walk order.",
                    },
                ],
                "items": {
                    # `_descend`'s row-level fallback reads the row
                    # node's own `bga:columns` - duplicated here so
                    # `rank`/`length`/`weighted_duration_us`/`wall_share`
                    # still resolve now that `members` needs `properties`.
                    COLUMNS: [
                        {"key": "rank", "title": "Rank", "sortable": True},
                        {"key": "length", "title": "Length", "quantity": "count", "sortable": True},
                        {
                            "key": "weighted_duration_us",
                            "title": "Total",
                            "quantity": "duration_us",
                            "sortable": True,
                        },
                        {"key": "wall_share", "title": "Of longest path", "quantity": "share", "sortable": True},
                    ],
                    "properties": {
                        "members": {
                            GROWS: "elements in that chain (subset, no cap)",
                            "items": {"type": "string", "description": "element uid"},
                            "description": "The chain, in walk order.",
                        },
                    },
                },
            },
            # UX-283: the choke points are an element table like
            # any other, so they earn the Inspect route and the
            # sort every other element table has. Before this
            # the whole `structural` section carried **zero**
            # links out of it, measured on the 1,202-element run.
            # UX-1377: the subset of `choke_points` with no duration this run.
            "unpriced_choke_points": {
                GROWS: "elements (subset of choke_points, no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "Choke points with no positive BUILD span this run (cached, "
                "pulled or never started), so not named as bottlenecks.",
            },
            "choke_points": {
                GROWS: "elements (nodes where downstream+ancestor "
                "count == n-1, bounded on the page by "
                "structured.js's table cap, not in the payload)",
                "description": "Elements every other element is "
                "either upstream or downstream of — "
                "the graph's waists, ranked by how "
                "much waits on them.",
                COLUMNS: [
                    {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                    {
                        "key": "downstream_count",
                        "title": "Waiting on it",
                        "quantity": "count",
                        "sortable": True,
                        "description": "How many elements are "
                        "downstream of this one, and "
                        "so cannot start until it "
                        "finishes.",
                    },
                ],
            },
            # UX-290: a tuple is described by naming its members
            # in order. `bga:columns` already says what an array
            # of *objects* holds; for an array of pairs, entry
            # `i` describes position `i`. Before this the page
            # drew them as `#1` and `#2`, which is honest about
            # being a position and says nothing about the
            # measure.
            # UX-719: the edges run predecessor -> successor, so an
            # in-edge is a dependency and an out-edge a dependent -
            # the two blocks had each other's sentence.
            "high_fanin_elements": {
                GROWS: False,
                "maxItems": 5,
                "description": "Elements that depend on many others directly, with how many.",
                COLUMNS: [
                    {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                    {
                        "key": "fan_in",
                        "title": "Direct dependencies",
                        "quantity": "count",
                        "sortable": True,
                        "description": "Dependencies this element names — an in-degree, not a transitive count.",
                    },
                ],
            },
            "high_fanout_elements": {
                GROWS: False,
                "maxItems": 5,
                "description": "Elements many others depend on directly, with how many.",
                COLUMNS: [
                    {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                    {
                        "key": "fan_out",
                        "title": "Direct dependents",
                        "quantity": "count",
                        "sortable": True,
                        "description": "Elements naming this one as "
                        "a dependency — an out-degree, "
                        "not a transitive count.",
                    },
                ],
            },
        },
    },
    "sensitivity": {
        "properties": {
            # `UX-343`: the three scalars beside the list.
            "critical_path_us": {
                QUANTITY: "duration_us",
                "description": "The chain's duration, which the savings below are measured against.",
            },
            "total_improvable_time_us": {
                QUANTITY: "duration_us",
                "description": "How much of the chain sits in elements that could move.",
            },
            "best_case_speedup": {
                QUANTITY: "ratio",
                "description": "How much faster it would be with unlimited capacity and "
                "critical-path elements that took no time. A ceiling, not a plan.",
            },
            "top_opportunities": {
                GROWS: False,
                "maxItems": 10,
                "description": "Elements whose duration the makespan is most sensitive to.",
                COLUMNS: [
                    {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                    {
                        "key": "sensitivity",
                        "title": "Sensitivity",
                        "quantity": "share",
                        "sortable": True,
                        "description": "How much of the makespan moves per unit this element moves.",
                    },
                    {
                        "key": "saving_us",
                        "title": "Worth fixing",
                        "quantity": "duration_us",
                        "sortable": True,
                        "description": "What the makespan would drop by, in seconds, if this element cost nothing.",
                    },
                ],
            },
            "omitted_structural_opportunities": {
                GROWS: False,
                "maxItems": 10,
                "items": {
                    "type": "object",
                    "properties": {
                        "element": {"type": "string", "description": "element uid"},
                        "element_kind": {"type": "string"},
                    },
                },
                "description": "Structural-kind candidates filtered "
                "out of the top opportunities — a "
                "toolchain sitting on the critical path "
                "scores sensitivity 1.00 by the metric's "
                "own definition, and is not a fix. Drawn "
                "from the same capped ten candidates, "
                "never larger.",
            },
        }
    },
    "serialization_point_risks": {
        GROWS: "detected large serialization points (real grower, no "
        "explicit cap in the payload; structured.js's table "
        "bound applies on the page)",
        "items": {
            "properties": {
                # `UX-343`: the record's own scalars, beside the
                # nested element table that was already declared.
                "builders": {
                    INLINE: "name",
                    QUANTITY: "count",
                    "description": "The builder count this risk was measured at.",
                },
                "governing_cores": {QUANTITY: "count", "description": "Cores the pinned elements were competing for."},
                "typical_max_jobs": {
                    QUANTITY: "count",
                    "description": "The `-j` the pinned elements' own builds used.",
                },
                "downstream_count": {QUANTITY: "count", "description": "Elements waiting behind it, over every edge."},
                "pinned_elements": {
                    GROWS: "elements pinned at -j1 for that risk (subset of elements, no cap)",
                    "description": "The elements pinned at this serialization point, and what each one was pinned to.",
                    COLUMNS: [
                        {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                        {
                            "key": "max_jobs",
                            "title": "Native jobs",
                            "quantity": "count",
                            "sortable": True,
                            "description": "The parallelism this element's own build system was allowed.",
                        },
                        {"key": "duration_us", "title": "Duration", "quantity": "duration_us", "sortable": True},
                    ],
                },
            }
        },
    },
    "batch_opportunities": {
        "properties": {
            # `UX-1031`: all three are partitions/pairs over the same
            # capped candidate pool (`realizable[:5]` in
            # `bga/analyzer.py`) - at most 5 candidates, so at most 5
            # groups and `C(5,2)=10` pairs, never run-scaled.
            "groups": {
                GROWS: False,
                "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "elements": {
                            GROWS: False,
                            "maxItems": 5,
                            "items": {"type": "string", "description": "element uid"},
                        },
                    },
                },
                "description": "Candidate groups whose members could be fixed together for a real, simulated saving.",
            },
            "omitted_zero_savings_groups": {
                GROWS: False,
                "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "elements": {
                            GROWS: False,
                            "maxItems": 5,
                            "items": {"type": "string", "description": "element uid"},
                        },
                    },
                },
                "description": "Candidate groups simulated at zero "
                "combined saving — a real result, kept "
                "visible rather than dropped.",
            },
            "serialized_pairs": {
                GROWS: False,
                "maxItems": 10,
                "description": SERIALIZED_PAIRS_MEANING,
                COLUMNS: [
                    {"key": "first", "title": "Ran first", "role": "element", "sortable": True},
                    {"key": "then", "title": "Ran after it", "role": "element", "sortable": True},
                ],
                "items": {"type": "array", GROWS: False, "maxItems": 2, "items": {"type": "string"}},
            },
        }
    },
    # `UX-344`: the one table `structural` carried with no declaration
    # at all. A lifted table with no rail lands in "Everything else",
    # which a guard reddens on - so the lift is what made this a gap
    # rather than a silence.
    "consolidation_candidates": {
        GROWS: "element groups sharing consumers (real grower, no cap "
        "in the payload; structured.js's table bound applies on "
        "the page)",
        "description": "Elements that are always consumed together and could be one element. "
        "Structural: read from the graph's own edges, never from a timing estimate.",
        KEYED_BY: KEYED_BY_ELEMENTS,
        COLUMNS: [
            {"key": "elements", "title": "Could be one element"},
            {"key": "shared_consumers", "title": "Always consumed by"},
        ],
        "items": {
            "type": "object",
            "properties": {
                "elements": {
                    GROWS: "a group's own member elements (subset, no cap)",
                    "items": {"type": "string", "description": "element uid"},
                },
                "shared_consumers": {
                    GROWS: "the group's own shared consumer elements (subset, no cap)",
                    "items": {"type": "string", "description": "element uid"},
                },
            },
        },
    },
}

_STEP_HELD = {
    "from_us": {QUANTITY: "duration_us", "description": "The shortest an element here took."},
    "elements": {QUANTITY: "count", "description": "How many elements took that long."},
    "work_us": {QUANTITY: "duration_us", "description": "The time those elements took, added up."},
    "work_share": {QUANTITY: "share", "description": "That time as a share of what every element took."},
}


def _with_steps(shape: dict) -> dict:
    """`UX-4658`: how many elements took how long, over fixed steps a reader can say."""
    steps = {
        GROWS: False,
        "maxItems": 8,
        "description": "The elements by how long they took, over fixed steps. Absent where no time was recorded.",
        COLUMNS: [
            {"key": "from_us", "title": "Took at least", "quantity": "duration_us", "sortable": True},
            {"key": "to_us", "title": "Less than", "quantity": "duration_us", "sortable": True},
            {"key": "elements", "title": "Elements", "quantity": "count", "sortable": True},
            {"key": "work_us", "title": "Work", "quantity": "duration_us", "sortable": True},
            {"key": "work_share", "title": "Share of work", "quantity": "share", "sortable": True},
        ],
        "items": {
            "properties": {
                **_STEP_HELD,
                "to_us": {
                    QUANTITY: "duration_us",
                    "description": "The step's end, which no element here reached; null on the last.",
                },
            }
        },
    }
    tail = {
        "properties": _STEP_HELD,
        "description": "The longest elements that hold at least half of all the time elements took, cut at a step.",
    }
    return {**shape, "properties": {**shape.get("properties", {}), "steps": steps, "long_tail": tail}}


_SIGNALS_TABLES = {
    # UX-303: the two populations `UX-260` publishes a shape
    # for. Both are `{n, min, max, deciles, p95, p99, is_flat}`,
    # so the hint names `n` as the count and one control draws
    # them and the store aggregate's `samples` shape alike.
    "element_duration_distribution": _with_steps(
        _distribution(
            "duration_us",
            "element duration in this run",
            "How this run's element durations are spread. The answer "
            "to \"is 40s slow *here*?\", which has none without the "
            "population. Nearest-rank percentiles, `null` below the "
            "sample floor.",
        )
    ),
    "blast_radius_distribution": _distribution(
        "count",
        "blast radius in this graph",
        "How many elements sit downstream of each, spread across "
        "this graph. \"753 downstream\" is p99.9 in a "
        "1,202-element run and unremarkable in 40,000.",
    ),
    "critical_path_detail": {
        GROWS: "critical path length (subset of elements, no cap in "
        "the payload; structured.js's table bound applies on "
        "the page)",
        "description": "The chain itself, element by element. "
        "The longest path through the graph as "
        "this run recorded it — a cached element "
        "on it contributes its restore, not its "
        "build.",
        COLUMNS: [
            {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
            {"key": "element_kind", "title": "Kind", "sortable": True},
            {"key": "duration_us", "title": "Duration", "quantity": "duration_us", "sortable": True},
            {"key": "share_of_path", "title": "Share of path", "quantity": "share", "sortable": True},
            {
                "key": "realizable_saving_us",
                "title": "Fixing it shortens the path by",
                "quantity": "duration_us",
                "sortable": True,
                "description": "How much shorter the critical path is with this element at no time. "
                "The build saves it only where the path sets its length.",
            },
        ],
    },
    "optimization_horizon": {
        GROWS: False,
        "maxItems": 5,  # `OPTIMIZATION_HORIZON_STEPS`
        "description": "What fixing the top elements in turn is "
        "worth, in order. The savings stop adding "
        "up because each fix lets other elements "
        "onto the path — which is why this is a "
        "sequence and not a sum, and why the second "
        "entry is the best fix *after* the first "
        "rather than today's second-best. Ranked by "
        "realizable saving at each step, which is a "
        "different question from "
        "the widest blast radius and gives a "
        "different order.",
        COLUMNS: [
            {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
            {"key": "saving_us", "title": "Saving", "quantity": "duration_us", "sortable": True},
            {"key": "makespan_after_us", "title": "Makespan after", "quantity": "duration_us", "sortable": True},
            {"key": "cumulative_saving_us", "title": "Cumulative", "quantity": "duration_us", "sortable": True},
        ],
        "items": {
            # `_descend`'s row-level fallback reads the row node's own
            # `bga:columns`, not the outer table's - duplicated here so
            # `saving_us`/`makespan_after_us`/`cumulative_saving_us`
            # still resolve now that `entering` needs `properties`.
            COLUMNS: [
                {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                {"key": "saving_us", "title": "Saving", "quantity": "duration_us", "sortable": True},
                {"key": "makespan_after_us", "title": "Makespan after", "quantity": "duration_us", "sortable": True},
                {"key": "cumulative_saving_us", "title": "Cumulative", "quantity": "duration_us", "sortable": True},
            ],
            "properties": {
                "entering": {
                    GROWS: "elements newly binding at that step (subset of elements, no cap)",
                    "items": {"type": "string", "description": "element uid"},
                    "description": "Elements not on the previous "
                    "step's critical path and on this "
                    "one — the latent heavies, worth "
                    "nothing today.",
                },
            },
        },
    },
    "latent_heavies": {
        # `bga/graph/edg.py`'s `LATENT_HEAVIES_SHOWN` (=5), not
        # `findings.py`'s own constant of the same name (=2) - that one
        # caps a *finding's* further-trimmed slice of this list, below.
        GROWS: False,
        "maxItems": 5,
        "description": "Heavy elements not on the path today. "
        "They cost nothing now and become the "
        "constraint once what is above them is "
        "fixed.",
        COLUMNS: [
            {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
            {"key": "duration_us", "title": "Duration", "quantity": "duration_us", "sortable": True},
        ],
    },
    # `UX-343`: the element-keyed maps. A map whose keys are
    # *data* - an element uid - cannot name them in
    # `properties`, so the value's schema is declared once under
    # `additionalProperties` and every key resolves to it.
    # Measured through the page's own resolution, these were 56
    # leaves reaching the reader with no unit at all.
    "element_durations": {
        QUANTITY: "duration_us",
        GROWS: "elements",
        "additionalProperties": {
            QUANTITY: "duration_us",
            "description": "How long this element took in this run, restore or build.",
        },
        "description": "Each element's own duration, keyed by uid. A cached element contributes its restore, not its build.",
    },
    "slack": {
        QUANTITY: "duration_us",
        GROWS: "elements",
        "additionalProperties": {
            QUANTITY: "duration_us",
            "description": "How long this element could have been delayed without moving the makespan.",
        },
        "description": "How long each element could have been delayed without moving the makespan. Zero is on the chain.",
    },
    "downstream_count": {
        QUANTITY: "count",
        GROWS: "elements",
        "additionalProperties": {QUANTITY: "count", "description": "Elements downstream of this one."},
        "description": "How many elements sit downstream of each: what waits on it, over every dependency.",
    },
    "rebuild_count": {
        QUANTITY: "count",
        GROWS: "elements",
        "additionalProperties": {QUANTITY: "count", "description": "Elements a change to this one rebuilds."},
        "description": "What a change to each element rebuilds: the cache keys it moves. No runtime-only consumer.",
    },
    "unweighted_depth": {
        QUANTITY: "count",
        GROWS: "elements",
        "additionalProperties": {QUANTITY: "count", "description": "Edges from this element to the root."},
        "description": "Edges from each element to the root, ignoring duration. "
        "The graph's shape rather than this run's timings.",
    },
    "wall_clock_share_us": {
        INLINE: "name",
        QUANTITY: "duration_us",
        # `UX-391`: the keys are task uids, not element names. Declared
        # rather than sniffed - the page cannot tell `a.bst|BUILD|BUILD|0`
        # from a binary called that without being told.
        KEYED_BY: KEYED_BY_TASK_UID,
        GROWS: "tasks",
        "additionalProperties": {
            QUANTITY: "duration_us",
            "description": "The wall-clock this task alone is responsible for — its marginal share of "
            "the active window, as time rather than as a fraction.",
        },
        "description": "How much of the active window each task alone accounts for, in microseconds. "
        "Keyed by the task's own identity, not by element, because one element can run more than one task.",
    },
    "task_durations_us": {
        QUANTITY: "duration_us",
        KEYED_BY: KEYED_BY_TASK_UID,
        GROWS: "tasks",
        "additionalProperties": {QUANTITY: "duration_us", "description": "How long this task ran, start to finish."},
        "description": "How long each task ran, keyed like the share beside it, so a duration threshold reads a duration.",
    },
    "criticality_probability": {
        GROWS: "elements",
        "additionalProperties": {
            "properties": {
                "probability": {
                    QUANTITY: "share",
                    "description": "How often this element lands "
                    "on the critical path under "
                    "the run's own perturbation — "
                    "1.0 is always.",
                },
                "slack_us": {
                    QUANTITY: "duration_us",
                    "description": "How long this element could have been delayed — zero is on the chain.",
                },
            }
        },
        "description": "How reliably each element binds, rather than whether it happened to today.",
    },
    "duration_variability": {
        "additionalProperties": {
            "properties": {
                "mean_us": {
                    QUANTITY: "duration_us",
                    "description": "The average duration of this element's runs on this host class.",
                },
                "median_us": {QUANTITY: "duration_us", "description": "The middle duration of the same series."},
                "p75_us": {QUANTITY: "duration_us", "description": "Three runs in four were at least this fast."},
                "p95_us": {QUANTITY: "duration_us", "description": "The slow end of the same series."},
                "coefficient_of_variation": {
                    QUANTITY: "ratio",
                    "description": "Spread over mean. High means "
                    "a ranking derived from one "
                    "run's durations is less "
                    "trustworthy (Part 29).",
                },
                "samples": {
                    QUANTITY: "count",
                    "description": "Runs of this host class the store measured this element in, this one included.",
                },
                "high_variability": {
                    "description": "Whether the spread crosses the threshold at which the ranking warning applies."
                },
                "host_class": {
                    "description": "The machine these samples "
                    "were measured on. One class "
                    "only — durations are not "
                    "scaled across hosts."
                },
            }
        },
        "description": "How steady each element's duration is across this store's earlier runs on the same machine.",
    },
    "blast_radius": {
        GROWS: "elements",
        "additionalProperties": {
            "properties": {
                "downstream_count": {QUANTITY: "count", "description": "Elements downstream of this one."},
                "rebuild_count": {QUANTITY: "count", "description": "Elements this one's change rebuilds."},
                "weighted_duration_us": {
                    QUANTITY: "duration_us",
                    "description": "What that rebuild costs, summed over the elements it touches.",
                },
                "risk_score": {
                    QUANTITY: "ratio",
                    "description": "Downstream work weighted by "
                    "duration. A ranking, not a "
                    "measurement — comparable "
                    "within a run, not across.",
                },
                "is_foundation": {
                    "description": "Whether the project declared this "
                    "element foundation — "
                    "excluded from the ranking on that "
                    "declaration, not a kind guess."
                },
            }
        },
        "description": "What one element's change rebuilds, and what that costs.",
    },
    "fan_in": {
        GROWS: "elements",
        "additionalProperties": {
            "properties": {
                "direct_count": {
                    QUANTITY: "count",
                    "description": "Dependencies this element names itself. The same number the bottleneck's "
                    "high fan-in list ranks the top five of, over every element rather than five.",
                },
                # `UX-829`, `UX-1214`: `direct_count`'s whole population; the card shows 40 (§3c).
                "direct": {
                    GROWS: "elements",
                    "items": {"type": "string", "description": "element uid"},
                    "description": "Every direct dependency of this element by name: the 40 earliest in graph "
                    "order first, sorted, then the rest, sorted. The card shows the first 40.",
                },
                # UX-1187: the mirror of the two above - what names this one.
                "dependent_count": {
                    QUANTITY: "count",
                    "description": "How many elements name this one as a dependency, its out-degree.",
                },
                "dependents": {
                    GROWS: False,
                    "maxItems": 40,
                    "items": {"type": "string", "description": "element uid"},
                    "description": "Those elements by name, sorted, capped at 40. "
                    "The dependent count is the count whether or not it hit the cap.",
                },
                "transitive_count": {
                    QUANTITY: "count",
                    "description": "Everything it pulls in through those, the closure and not the edge list. "
                    "An element is not one of the things it pulls in.",
                },
                "immediate_dominator": {
                    "description": "The nearest element every path "
                    "from a root passes through: the "
                    "rebuild this one waits on. Not a "
                    "dependency — an element can depend "
                    "on something that dominates "
                    "nothing. Null for a root."
                },
                "is_foundation": {
                    "description": "Whether the project declared this "
                    "element foundation — "
                    "excluded from the ranking on that "
                    "declaration, not a kind guess."
                },
            }
        },
        "description": "What one element pulls in and the rebuild it "
        "waits on. Plane 1 only — whether those edges "
        "were read is the element join's "
        "dependency read share.",
    },
    "top_fan_in": {
        "description": "The widest fan-in, ranked by closure. "
        "Structural kinds are excluded from the ranking "
        "and never from the fan-in map — a stack depends on "
        "everything on purpose."
    },
    "fan_in_distribution": _distribution(
        "count",
        "fan-in in this graph",
        "How many elements each pulls in, spread across this graph. "
        "\"8 upstream\" is unremarkable in a 40,000-element run and "
        "p99 in a graph of forty.",
    ),
    "zero_slack_share": {
        QUANTITY: "share",
        "description": "The share of elements with no slack at all. High means the chain is wide, not long.",
    },
    "cache": {
        "description": "What this run had to build and what it restored.",
        "properties": {
            "built_elements": {QUANTITY: "count", "description": "Elements this run had to build."},
            "cached_elements": {QUANTITY: "count", "description": "Elements this run restored instead of building."},
            "hit_share": {QUANTITY: "share", "description": "Elements restored over elements considered."},
            "fetch": {
                "description": "What this run pulled from a remote cache rather than rebuilding.",
                "properties": {
                    "fetched": {QUANTITY: "count", "description": "Artifacts pulled from a remote."},
                    "already_present": {
                        QUANTITY: "count",
                        "description": "Artifacts already local, so nothing was pulled.",
                    },
                    "hit_share": {
                        QUANTITY: "share",
                        "description": "Artifacts already local over artifacts considered.",
                    },
                },
            },
            # `UX-438`: the two fields `compute_cache_accounting`
            # adds only when the run moved artifacts. Undeclared since
            # they were written, and invisible because **no committed
            # fixture has both a Pipeline Summary and a transfer
            # span** - `golden` has the span and no summary,
            # `macro_micro` the summary and no span. A real capture of
            # `examples/06` said so on the console: `bga:
            # transfer_share has no bga:quantity; guessed share`. The
            # map beside it was worse than guessed - no unit at all.
            "transfer_us": {
                "additionalProperties": {
                    QUANTITY: "duration_us",
                    "description": "Wall-clock this run spent moving artifacts in this direction.",
                },
                "description": "Wall-clock spent moving artifacts "
                "rather than making them, keyed by the "
                "transfer's direction. Summed over task "
                "duration rather than over a resource "
                "timeline, so two concurrent pulls "
                "count twice: the question is how much "
                "pulling this build did, not how long "
                "the pull window was.",
            },
            "transfer_share": {
                QUANTITY: "share",
                "description": "The sum of transfer time over the "
                "run's wall-clock — how much of this "
                "build was moving artifacts.",
            },
            # `UX-897`: the share says how much of the build was
            # transfer and cannot say why. These three make it a rate.
            "transfer_window_us": {
                QUANTITY: "duration_us",
                "description": "The wall-clock the transfers occupied, "
                "as a union of their spans rather than a "
                "sum — the denominator a throughput "
                "needs, where transfer time counts two "
                "concurrent pulls twice.",
            },
            "transfer_bytes": {
                "description": "What the host moved while this build "
                "ran. BuildStream reports no byte count, "
                "per element or per session, so these "
                "are the host's own interface counters "
                "over the build's span: on a shared "
                "machine they are an upper bound on what "
                "the build moved, and loopback is "
                "excluded.",
                "properties": {
                    "rx": {QUANTITY: "bytes", "description": "Bytes the host received."},
                    "tx": {QUANTITY: "bytes", "description": "Bytes the host sent."},
                    "total": {QUANTITY: "bytes", "description": "`rx` and `tx` together."},
                    "source": {
                        "description": "Where the counts came from; the host's own counters are the only source today."
                    },
                },
            },
            "transfer_rate_bytes_per_s": {
                QUANTITY: "bytes",
                "description": "The bytes transferred over the "
                "transfer window — the rate the "
                "link achieved while this build was "
                "transferring, which says whether more "
                "bandwidth would help or the object "
                "count would be slow on any link.",
            },
            # `UX-896`: the cache's ceiling, beside what it did with it.
            # Present only where the capture recorded a capacity block,
            # and every number inside it null rather than zero when
            # unread: a quota of `infinity` is a cache with no ceiling,
            # not a cache with a ceiling of nothing, and a sizing
            # decision taken on the second would be wrong by the whole
            # disk.
            "capacity": {
                "description": "What the local cache was configured to "
                "hold and what the volume under it can "
                "give. Does not carry per-element "
                "artifact size: BuildStream 2.8.0 has no "
                "cheap exact source for it.",
                "properties": {
                    "cachedir": {"description": "The cache directory these numbers are about."},
                    "quota_declared": {
                        "description": "The quota as the configuration spells it — a size, a percentage, or `infinity`."
                    },
                    "quota_bytes": {
                        QUANTITY: "bytes",
                        "description": "The quota resolved against the "
                        "volume, or null where it is "
                        "`infinity` or unparseable.",
                    },
                    "volume_total_bytes": {
                        QUANTITY: "bytes",
                        "description": "The size of the filesystem the cache directory is on.",
                    },
                    "volume_free_bytes": {
                        QUANTITY: "bytes",
                        "description": "Free space on that filesystem at capture time.",
                    },
                    "cache_used_bytes": {
                        QUANTITY: "bytes",
                        "description": "What the CAS occupies, from an "
                        "opt-in walk at capture time; "
                        "null when nobody walked it.",
                    },
                    "cache_used_source": {
                        "description": "How the used bytes were "
                        "obtained: a CAS walk, not walked, "
                        "absent, or over the walk's budget."
                    },
                    "low_watermark_share": {
                        QUANTITY: "share",
                        "description": "The share of the quota BuildStream retains when it cleans up.",
                    },
                    "used_share": {
                        QUANTITY: "share",
                        "description": "What the cache holds over what its quota allows it to.",
                    },
                    "headroom_bytes": {
                        QUANTITY: "bytes",
                        "description": "Quota less what is used. "
                        "Negative is the shortfall — one "
                        "signed field rather than two "
                        "halves of the same "
                        "subtraction.",
                    },
                    "at_low_watermark": {
                        "description": "Whether the cache is at or past "
                        "the watermark, so BuildStream "
                        "is already evicting."
                    },
                    "quota_over_volume_bytes": {
                        QUANTITY: "bytes",
                        "description": "How much the quota exceeds what "
                        "the volume can give after the "
                        "reserved share; absent when it "
                        "does not.",
                    },
                },
            },
            "target_closure": {
                "description": "The same question restricted to what the target actually needs.",
                "properties": {
                    # `UX-438`: emitted since the closure was, and
                    # declared by nothing. A list of names carries no
                    # quantity to guess wrong, so no console message
                    # ever named it - which is why the fix walks every
                    # key the emitter can produce rather than the one
                    # key that warned.
                    "targets": {
                        GROWS: "requested targets (subset of elements, run-specific, no cap)",
                        "items": {"type": "string", "description": "element uid"},
                        "description": "The elements this run was "
                        "asked for, whose closure the "
                        "numbers below are restricted "
                        "to.",
                    },
                    "elements": {QUANTITY: "count", "description": "Elements in the target's closure."},
                    "built": {
                        QUANTITY: "count",
                        "description": "Of the closure's elements, the ones that had to be built.",
                    },
                    "cached": {QUANTITY: "count", "description": "Of those, the ones restored."},
                    "hit_share": {QUANTITY: "share", "description": "Restored over considered, inside the closure."},
                },
            },
        },
    },
    "ready_queue": {
        "description": "How much ready work had not started; Counts says which.",
        "properties": {
            "counts": {
                "enum": ["builder_free", "dependency_ready"],
                "description": "With builder slots recorded, only work with a builder free; a full "
                "builder's wait is resource wait. Without, every dependency-ready task.",
            },
            "average_depth": {
                QUANTITY: "ratio",
                "description": "How many such elements were waiting, averaged over the build.",
            },
            "peak_depth": {QUANTITY: "count", "description": "The most such elements waiting at once."},
            "nonzero_fraction": {
                QUANTITY: "share",
                "description": "The share of the build with any of them waiting, as Counts defines them.",
            },
        },
    },
    "fetch_build_overlap": {
        "properties": {
            "overlap_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock where fetching and building ran at the same time.",
            },
            "fetch_prefix_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock at the start spent fetching with nothing building.",
            },
            "build_suffix_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock at the end spent building with nothing left to fetch.",
            },
            "fraction": {
                QUANTITY: "share",
                "description": "The overlap over the span the two phases covered together.",
            },
        }
    },
    "joint_saving": {
        "properties": {
            "elements": {
                GROWS: False,
                "maxItems": 3,  # `JOINT_SAVING_SET_SIZE`
                "items": {"type": "string", "description": "element uid"},
                "description": "The candidates this simulation fixed together.",
            },
            "joint_saving_us": {
                QUANTITY: "duration_us",
                "description": "The most that fixing the candidates together can "
                "save: simulated with them at no time at all, not "
                "the sum of what each saves alone.",
            },
            "sum_of_individual_us": {
                # `UX-344`: the caveat `_EVIDENCE_INLINE` already puts on
                # this key inside a finding. Lifting `joint_saving` made
                # the number a row of a section rather than a value
                # nested inside one, and a row draws a door - so the
                # sentence a reader must not miss is declared on both
                # carriers rather than on one.
                INLINE: "caveat",
                QUANTITY: "duration_us",
                "description": "What each candidate is worth fixed alone, "
                "added up — published so the difference from "
                "the joint figure is visible "
                "rather than implied.",
            },
            "relation": {
                "type": "string",
                "enum": ["add", "overlap", "compound"],
                "description": "The joint figure against that sum: equal "
                "within 1 ms, below it (one fix makes another worth less), "
                "or above it (one pays off only once another is fixed).",
            },
            "worth_more_after": {
                GROWS: False,
                "maxItems": 3,  # `JOINT_SAVING_SET_SIZE`
                "items": {"type": "string", "description": "element uid"},
                "description": "Candidates worth more at their horizon step "
                "than alone — work them after the ones listed before them.",
            },
        }
    },
    "leaf_analysis": {
        "properties": {
            "deferrable_count": {
                QUANTITY: "count",
                "description": "Leaf elements nothing else waits on, which could be built later or not at all.",
            },
            # `UX-344`: the one map keyed by element uid that declared
            # nothing about its values - found by the clause this item
            # added, not by reading the schema.
            "leaves_detail": {
                GROWS: "leaves (subset of elements, no cap in the "
                "payload; structured.js's table/map bound "
                "applies on the page)",
                "description": "Each leaf, keyed by its element uid.",
                "additionalProperties": {
                    "properties": {
                        "element_kind": {"description": "The kind BuildStream gives this element."},
                        "is_structural_kind": {
                            "description": "Whether its dependents are the graph's shape rather than a task — "
                            "a `stack` or an `import`."
                        },
                        "is_potentially_deferrable": {
                            "description": "Whether no requested target needs it: a leaf outside their "
                            "dependencies, so this build did not have to include it."
                        },
                        "deferral_risk": {"description": "How risky deferring it looks: `low`, `medium` or `high`."},
                    }
                },
            },
        }
    },
}

# `UX-407`: the restructuring synthesis, declared **once** for the two
# contracts that carry it.
#
# `correlate/v2` published it from the day `UX-82` was built and
# `analyze/v4` now does too, from the same join and in the same shape.
# One declaration rather than two, because two copies of a shape a
# guard holds equal can still both be edited in one commit - the
# lesson `UX-408` paid for one round earlier with a caption and a
# description that said opposite things.
#
# Each row is a *group*: a set of elements chained by declared build
# edges that Plane 2 measured never-read, and a replay of this run
# without them. The edges are the table (`from` -> `to`, named by
# `UX-290`'s tuple rule rather than `#1`/`#2`); the projection is the
# sentence.
_RESTRUCTURING_EDGE_COLUMNS = [
    {"key": "from", "title": "Staged by", "role": "element"},
    {"key": "to", "title": "Never read by", "role": "element"},
]

_RESTRUCTURING_ITEM_PROPERTIES = {
    "id": {"type": "string", "description": "Which synthesis this is. One id today — `unread-gating-chain`."},
    "severity": {"type": "string", "enum": list(SEVERITIES)},
    "elements": {
        "type": "array",
        GROWS: "a group's own member elements (subset, no cap)",
        "items": {"type": "string", "description": "element uid"},
        "description": "The elements the unread edges chain together. "
        "Fanning them out is what the projection below "
        "replays.",
    },
    "edges": {
        "type": "array",
        GROWS: "the group's own unread edges (subset, no cap)",
        COLUMNS: _RESTRUCTURING_EDGE_COLUMNS,
        "items": {
            "type": "array",
            GROWS: False,
            "maxItems": 2,
            "items": {"type": "string"},
            "description": "[from, to] — the never-read edge.",
        },
        "description": "Each declared build edge Plane 2 measured "
        "never-read: the second element opened no file "
        "the first staged. Evidence, not a verdict — a "
        "runtime-only dependency looks identical here.",
    },
    "projection": {
        "type": ["object", "null"],
        "properties": {
            "replayed_baseline_us": {
                QUANTITY: "duration_us",
                "description": "This run replayed as it ran, so the "
                "pair below is one replay against "
                "another rather than a replay against "
                "a measurement.",
            },
            "projected_us": {
                QUANTITY: "duration_us",
                "description": "The same replay with those edges moved to runtime-depends — same durations, same capacity.",
            },
            "saving_us": {
                QUANTITY: "duration_us",
                "description": "The difference. A replay of this run's durations, not a re-capture.",
            },
            "capacities": {
                # Keyed by resource name (`PROCESS`, `DOWNLOAD`,
                # `UPLOAD`), so the unit is declared once for the map
                # rather than per key - `UX-343`'s rule for a map keyed
                # by data.
                GROWS: False,
                "maxItems": 6,
                "additionalProperties": {QUANTITY: "count", "description": "Concurrent slots of this resource."},
                "description": "The scheduler capacities the replay "
                "held fixed. Changing them is a different "
                "question, and `bga whatif` is where it "
                "is asked.",
            },
        },
    },
}

_RESTRUCTURING_HINT = {
    QUESTION: 'Which dependency edges are never read?',
    RAIL: "act",
    GROWS: "connected unread-edge groups (real grower, no explicit cap)",
    # `elements` is published and **not** drawn: it is the union of the
    # edge endpoints (`bga/correlate.py` builds it as exactly that), so
    # a column for it is the same population as the edge table beside
    # it - `UX-338`'s rule, and `UX-288`'s sweep says so on the payload
    # too. A consumer that wants the set has the key; a reader has the
    # table it is the endpoints of.
    COLUMNS: [
        {"key": "severity", "title": "Severity"},
        {"key": "edges", "title": "Unread edges"},
        {"key": "projection", "title": "Replayed without them"},
    ],
    "items": {
        "type": "object",
        "properties": _RESTRUCTURING_ITEM_PROPERTIES,
        "required": ["id", "severity", "elements", "edges"],
    },
    "description": "The conclusion the per-element unused dependencies "
    "rows jointly support: these elements form a chain "
    "whose every internal declared edge went unread, so "
    "fanning them out is one change rather than seven. "
    "Worth *checking* whether those edges are needed at "
    "build time — each one is evidence, not a verdict.",
}

# `UX-404`: the capture's identity, declared once.
#
# `analyze/v4` carried all four declarations and `correlate/v2` carried
# `{question, rail}` and nothing under it, so `started_at_us`,
# `cpu_count` and `memory_bytes` reached a reader of the join with no
# unit - the same three fields, the same run, one document over. The
# unit census only ever walked the analyze payload, which is why the
# gap could sit there.
_RUN_INSTANCE_HINT = {
    QUESTION: 'When, and on what machine, was this captured?',
    RAIL: 'raw',
    "properties": {
        "started_at_us": {
            INLINE: "name",
            QUANTITY: "duration_us",
            INSTANT: True,
            "description": "When the capture began, as microseconds "
            "since the epoch. A point in time rather "
            "than a span — the unit is the same and "
            "the reading is not.",
        },
        "queue_wait_us": {
            QUANTITY: "duration_us",
            "description": "From the instant this build was asked for to the instant it started; no part of its "
            "duration. Absent when the capture was not told when it was asked for.",
        },
        "priced_cpus": {
            "description": "The CPUs a build is taken to reserve, which core-hours are time multiplied by: the declared "
            "budget, else every logical CPU the host showed. Absent when neither was recorded.",
            "properties": {
                "count": {QUANTITY: "count", "description": "How many CPUs the core-hours count."},
                "source": {"description": "Whether the count was declared for the capture or detected on its host."},
            },
        },
        "host_manifest": {
            "properties": {
                "cpu_count": {
                    QUANTITY: "count",
                    "description": "Cores the host reported, which the CPU ceiling is computed against.",
                },
                "cpu_label": {
                    "description": "The host's CPU count as the page's Host row says it: logical and physical "
                    "cores when they differ, or that physical is unknown for a capture from before it was recorded.",
                },
                "physical_cores": {
                    QUANTITY: "count",
                    "description": "Physical cores behind the logical CPUs the host reported; absent in a capture from "
                    "before they were recorded.",
                },
                "memory_bytes": {
                    QUANTITY: "bytes",
                    "description": "Memory the host reported, which the memory ceiling is computed against.",
                },
            }
        },
        # UX-898/UX-903: additive, no version bump - absent for a
        # capture that declared neither half of its build class.
        "build_class": {
            "properties": {
                "type": {
                    "description": "What kind of build this was — night, "
                    "review, guard. Free text the pipeline "
                    "declares; two runs declaring different "
                    "types are two populations."
                },
                "variant": {
                    "description": "The named dimensions of what the build "
                    "did — arch, sanitizer, coverage — "
                    "several of which are true at once."
                },
            }
        },
        "release": {
            "description": "The release the pipeline declared this build to belong to; absent where it declared none."
        },
        # `UX-3621`: absent where no command was answered, or by an older capture.
        "reused_commands": {
            "description": "Elements whose commands an action cache answered, so their time is a lookup's.",
            "additionalProperties": {
                "properties": {
                    "answered": {QUANTITY: "count", "description": "Commands that took stored output."},
                    "ran": {QUANTITY: "count", "description": "Commands that ran."},
                    "answered_at": {
                        "description": "Which of its commands were answered, counted from 0 in the order they came."
                    },
                }
            },
        },
        "reused_logs_unread": {
            QUANTITY: "count",
            "description": "Build logs that could not be read in a run that asked an action cache; absent where all were read.",
        },
        # UX-851: additive, no version bump - absent for a capture older
        # than `bga capture --jobserver`.
        "jobserver": {
            "properties": {
                "mode": {"description": "off, auto or n — how bga capture sized this run's jobserver."},
                "ceiling": {
                    QUANTITY: "count",
                    "description": "The pool's capacity: the host's cores "
                    "under auto, the value given under n; "
                    "null when off.",
                },
                "seed": {
                    QUANTITY: "count",
                    "description": "Tokens the FIFO opened holding: "
                    "max(0, ceiling — builders) under auto, "
                    "ceiling — 1 otherwise; null when off.",
                },
                "seed_bound": {
                    "description": "What bounded the seed under auto: the "
                    "target's own max-jobs less one with no plan, the "
                    "host's cores, the build's cgroup memory cap, or a hand-typed seed; "
                    "null otherwise.",
                },
                "auth": {"description": "fd or fifo, the auth style the tracer used; null when the jobserver was off."},
                "project_max_jobs": {
                    QUANTITY: "count",
                    "description": "The target element's own declared "
                    "max-jobs, from `bst show`; null when "
                    "bst was unavailable.",
                },
                "bst_patch": {
                    "description": "`jobserver` when the capture ran bst through the runtime patch (`--bst-patch`); "
                    "absent on a stock capture.",
                },
                "bst_patch_version": {
                    "description": "The BuildStream version the patch's check run named, `unknown` when its line "
                    "named none; absent on a stock capture.",
                },
            }
        },
        "targets": {
            GROWS: "targets",
            "items": {"type": "string", "description": "element uid"},
            "description": "The elements this run was asked to build — the requested targets, not their closure.",
        },
        "producer": {
            "properties": {
                "contracts": {
                    GROWS: False,
                    "maxItems": 64,
                    "items": {"type": "string"},
                    "description": "Every document shape this build "
                    "of bga can read or write, sorted. "
                    "Fixed by the tool's own release, not "
                    "by this run.",
                }
            },
            "description": "What produced the run-context this run "
            "read, if it was captured by a `bga` that "
            "stamped itself.",
        },
    },
}


_BLAST_COUNTS = {
    "direct_count": {
        QUANTITY: "count",
        "description": "Elements that depend on this one directly. The first hop only.",
    },
    "blast_count": {
        QUANTITY: "count",
        "description": "Everything a change here rebuilds, transitively — the "
        "number that makes a small element expensive to touch.",
    },
    "building_count": {QUANTITY: "count", "description": "Of those, the ones that do real build work."},
    "assembling_count": {
        QUANTITY: "count",
        "description": "Of those, the ones that only gather what is below them — they rebuild, but cost little.",
    },
    "upstream_building_count": {
        QUANTITY: "count",
        "description": "Elements below this one that do real build work: each a trigger to rebuild it. "
        "Stacks and other assembling kinds are not counted.",
    },
    "element_count": {
        QUANTITY: "count",
        "description": "Elements in the project, as the denominator for the reach above.",
    },
    "measured_us": {
        QUANTITY: "duration_us",
        "description": "Recorded rebuild time below this element. A sum over the measured elements only, "
        "so it is a lower bound on the real cost.",
    },
}

#: `resource_blast`'s rows: `_BLAST_COUNTS`' quantities, said of a shared resource.
_RESOURCE_COUNTS = {
    k: {QUANTITY: _BLAST_COUNTS.get(k, {QUANTITY: "count"})[QUANTITY], "description": v}
    for k, v in {
        "direct_count": "Elements that source this resource themselves.",
        "blast_count": "Everything a change to this resource rebuilds: its elements and every key they move. Null, as every "
        "count of the row but the first, where the keying is unknown and the reach is not estimated.",
        "building_count": "Of those, the ones that do real build work.",
        "assembling_count": "Of those, the ones that only gather what is below them.",
        "measured_us": "Recorded build time across that set, measured elements only, so a lower bound.",
        "measured_elements": "Of those, the ones with a recorded build time; the rest are counted, never estimated.",
    }.items()
}

_ANALYZE_HINTS = {
    "timestamp_agreement": {
        QUESTION: 'Do the two planes agree about the clock?',
        RAIL: 'prove',
        # `UX-343`: every leaf is a duration or a count, declared so.
        "properties": {
            "resolution_us": {
                QUANTITY: "duration_us",
                "description": "The finest interval the two planes' clocks can tell apart.",
            },
            "shortest_task_us": {
                QUANTITY: "duration_us",
                "description": "The shortest task measured — the case the resolution above matters most for.",
            },
            "worst_excess_us": {
                QUANTITY: "duration_us",
                "description": "The largest amount by which one plane's duration exceeded the other's.",
            },
            "worst_shortfall_us": {
                QUANTITY: "duration_us",
                "description": "The largest amount by which one plane's duration fell short of the other's.",
            },
            "material_share": {
                QUANTITY: "share",
                "description": "The share of tasks where the disagreement is large enough to change a reading.",
            },
            "tasks_compared": {
                QUANTITY: "count",
                "description": "Tasks both planes recorded, so their clocks can be compared.",
            },
            "tasks_measured": {QUANTITY: "count", "description": "Tasks with a duration in both planes."},
            "tasks_shorter_than_bst": {
                QUANTITY: "count",
                "description": "Tasks the sandbox measured as shorter than BuildStream did.",
            },
            "shorter_than_bst": {
                GROWS: "tasks Plane 2 measured shorter than BuildStream's own span (subset of tasks, no cap)",
                # UX-2935: the unit is the cell's, and the two names say whose clock it is.
                "items": {
                    "type": "object",
                    "properties": {
                        "span_s": {"title": "Plane 2 measured"},
                        "bst_elapsed_s": {"title": "BuildStream logged"},
                        "shortfall_s": {"title": "Shorter by"},
                    },
                },
                COLUMNS: [
                    {"key": "element", "title": "Element", "role": "element"},
                    {"key": "action", "title": "Task"},
                    {"key": "span_s", "title": "Plane 2 measured"},
                    {"key": "bst_elapsed_s", "title": "BuildStream logged"},
                    {"key": "shortfall_s", "title": "Shorter by"},
                ],
                "description": "Those tasks themselves, worst first.",
            },
            "tasks_where_material": {
                QUANTITY: "count",
                "description": "Tasks where the disagreement is large enough to matter.",
            },
        },
    },
    "run_instance": _RUN_INSTANCE_HINT,
    "fingerprint": {
        QUESTION: 'What was this analysis computed from?',
        RAIL: 'raw',
        "description": "The producer stamp, a sha256 of every input file "
        "and of the Plane 2 report attached, and each "
        "result-affecting option. `bga compare` reuses "
        "this analysis only when its own is equal.",
    },
    "producer": {
        QUESTION: 'Which build of bga measured this?',
        RAIL: 'raw',
        "properties": {
            "contracts": {
                GROWS: False,
                "maxItems": 64,
                "items": {"type": "string"},
                "description": "Every document shape this build of "
                "bga can read or write, sorted. Fixed by "
                "the tool's own release that wrote this "
                "page, not by this run.",
            }
        },
    },
    "resource_blast": {
        QUESTION: 'What does one shared resource rebuild?',
        RAIL: 'investigate',
        "properties": {
            # UX-833: both empty with no `bga-source-kinds` declaration.
            "source_kind_map": {
                "additionalProperties": {"type": "string"},
                "description": "`project.conf`'s declared `bga-source-kinds`: a custom plugin "
                "kind onto the known kind whose keying it inherits.",
            },
            "unmapped_source_kinds": {
                GROWS: False,
                "maxItems": 32,
                "type": "array",
                "items": {"type": "string"},
                "description": "Kinds this run saw with no keying, sorted — an unmapped custom plugin, "
                "named rather than folded silently into an unestimated blast.",
            },
            "rows": {
                # UX-2925: the answer first, the lists that explain it last.
                COLUMNS: [
                    "identity",
                    "blast_count",
                    "measured_us",
                    "direct_count",
                    "building_count",
                    "assembling_count",
                    "measured_elements",
                    "by_element_kind",
                    "kind",
                    "keying",
                    "build_only_reach",
                    "direct_elements",
                    "blast_elements",
                    "staged_at",
                ],
                GROWS: "resources shared by two or more elements (real grower, no cap in the payload; "
                "structured.js's table bound applies on the page)",
                "items": {
                    "type": "object",
                    "properties": {
                        **_RESOURCE_COUNTS,
                        "by_element_kind": {"additionalProperties": {QUANTITY: "count"}},
                        "build_only_reach": {
                            "description": "True when every dependent of the direct elements takes them through "
                            "build dependencies only. An edge type, not a tool role: the finding keeps its severity.",
                        },
                        "direct_elements": {
                            GROWS: "elements directly sourcing that resource (subset, no cap)",
                            "items": {"type": "string", "description": "element uid"},
                        },
                        "blast_elements": {
                            GROWS: "elements reached transitively (subset, no cap)",
                            "items": {"type": "string", "description": "element uid"},
                        },
                        "staged_at": {
                            GROWS: "distinct staging paths for that resource (small, no cap)",
                            "items": {"type": "string"},
                        },
                    },
                },
                "description": "One row per resource more than one element sources.",
            },
            "element_count": _BLAST_COUNTS["element_count"],
        },
    },
    "by_junction": {
        QUESTION: 'Which junction built, held the path, or rebuilds most when bumped?',
        RAIL: 'investigate',
        "description": "This run rolled up by junction prefix — everything before the last `:` of an element's "
        "full name. Each element counts under its deepest prefix; every ancestor prefix is a row. Absent when "
        "no element is junctioned.",
        "properties": {
            "graph_elements": {
                QUANTITY: "count",
                "description": "Elements in this run's graph, every project together.",
            },
            "critical_path_us": {
                QUANTITY: "duration_us",
                "description": "The critical path's summed element durations, the rows' denominator.",
            },
            "rows": {
                GROWS: "junction prefixes in the graph (one per level, no cap)",
                "items": {
                    "type": "object",
                    "properties": {
                        "prefix": {"description": "The junction prefix; empty for the top project."},
                        "name": {
                            "description": "The prefix, or for the top project the `name:` of the "
                            "`project.conf` enclosing the run directory, else `(top project)`."
                        },
                        "depth": {QUANTITY: "count", "description": "Junction levels below the top project."},
                        "elements": {QUANTITY: "count", "description": "Elements whose deepest prefix this is."},
                        "building": {QUANTITY: "count", "description": "Of those, kinds that run build commands."},
                        "assembling": {
                            QUANTITY: "count",
                            "description": "Of those, kinds that assemble (stack, import, filter, junction, "
                            "compose, link).",
                        },
                        "built": {QUANTITY: "count", "description": "Of those, elements with a BUILD task here."},
                        "cached": {QUANTITY: "count", "description": "Of those, elements with no BUILD task here."},
                        "build_us": {
                            QUANTITY: "duration_us",
                            "description": "Their BUILD tasks' summed durations: work, not wall clock.",
                        },
                        "critical_path_us": {
                            QUANTITY: "duration_us",
                            "description": "Their durations on the critical path.",
                        },
                        "critical_path_share": {
                            QUANTITY: "share",
                            "description": "This row's seconds on the critical path over the whole path's; null on a run with no path.",
                        },
                        "bump_blast_elements": {
                            QUANTITY: "count",
                            "description": "What bumping this junction rebuilds: every element behind the "
                            "prefix, nested ones too, and every element whose key those move. Null for the top project.",
                        },
                    },
                },
            },
        },
    },
    "utilization_envelope": {
        QUESTION: 'Were the cores the binding resource?',
        RAIL: 'act',
        "description": "Cores busy over the build, from the host's own `/proc/stat` series, against the smaller "
        "of what the scheduler was configured to allow and what the machine has. `traced processes running` "
        "cannot answer this: a process blocked on I/O holds a slot and no core.",
        "properties": {
            "available": {
                INLINE: "name",
                "description": "False when this capture has no host CPU "
                "series to read; `absence` then says which "
                "of the reasons it is.",
            },
            "absence": {
                "description": "Why there is no envelope, in the sentence "
                "the terminal and the page both print. Null "
                "when there is one."
            },
            "samples": {
                QUANTITY: "count",
                "description": "Host samples carrying a cores-busy "
                "reading. The first sample of a capture "
                "carries none — a rate needs a gap.",
            },
            "cores": {
                QUANTITY: "count",
                "description": "Cores the host had, counted per sample because a cgroup resize moves it.",
            },
            "configured_capacity_cores": {
                QUANTITY: "count",
                "description": "`builders x max-jobs` — what the scheduler "
                "was allowed to start. Null when the capture "
                "recorded neither.",
            },
            "capacity_cores": {
                QUANTITY: "count",
                "description": "The smaller of the two above: what busy "
                "could actually have reached. Every share "
                "below is against this and not against the "
                "configured number, which a four-core host "
                "can never deliver.",
            },
            "busy_cores_p50": {QUANTITY: "ratio", "description": "Median cores busy, nearest-rank over the intervals."},
            "busy_cores_p95": {
                QUANTITY: "ratio",
                "description": "The peak a reader should act on, rather than the single highest sample.",
            },
            "busy_share_p50": {
                QUANTITY: "share",
                "description": "The median as a share of the capacity that could actually be reached.",
            },
            "busy_share_p95": {QUANTITY: "share", "description": "The same for the peak worth acting on."},
            "underutilized_share": {
                QUANTITY: "share",
                "description": "Share of the sampled build holding at least "
                "one idle core while Plane 1 says there was "
                "work — building or ready and not "
                "dispatched.",
            },
            "overcommitted_share": {
                QUANTITY: "share",
                "description": "Share of it with load above the core count or a page written to swap.",
            },
            "underutilized_stretches": {
                QUANTITY: "count",
                "description": "How many stretches that idle time falls in. The table of them lists 40 at most. "
                "Absent on an analysis whose table lists single samples.",
            },
            "overcommitted_stretches": {
                QUANTITY: "count",
                "description": "The same count for the overcommitted time and its table.",
            },
            "stolen_cores": {
                QUANTITY: "ratio",
                "description": "Cores the hypervisor withheld, on average, while the host had work for them. They are inside "
                "the busy figures above. Null when not measured; a hypervisor that does not report it reads as 0.",
            },
            "stolen_share": {
                QUANTITY: "share",
                "description": "The same as a share of the core time the host's work asked for. Stated as a finding "
                "from 5% and 0.05 of a core.",
            },
            "disk_wait_cores": {
                QUANTITY: "ratio",
                "description": "Cores idle while a read or write they began was not done, on average, where a disk was active. "
                "A core with other work to run is not in it, so it is the least the disk cost. Null when not measured.",
            },
            "disk_wait_share": {
                QUANTITY: "share",
                "description": "The same as a share of the core time the host's work asked for. Stated as a finding "
                "from 5% and 0.05 of a core.",
            },
            "disk_busy_share_p95": {
                QUANTITY: "share",
                "description": "How much of a window the busiest disk had a request open, at the peak worth acting on. "
                "A fast disk can be busy all the time far below what it can do. Null when not measured.",
            },
            "disk_read_bytes": {
                QUANTITY: "bytes",
                "description": "What the host's disks read while the build ran, any program's. Null when not measured.",
            },
            "disk_write_bytes": {
                QUANTITY: "bytes",
                "description": "What reached the host's disks while the build ran, any program's; what was still in memory "
                "is not in it. Null when not measured.",
            },
            "swapped_bytes": {
                QUANTITY: "bytes",
                "description": "What the host moved to and from swap while the build ran, at 4 KiB a page. Null when not measured.",
            },
            "verdict": {
                "description": "Not binding, binding or overcommitted. "
                "Overcommit wins over under-use: a build that "
                "is swapping is past capacity, not short of "
                "it, and the remedy points the other way."
            },
            "headline": {"description": "The one line the CI owner asked for, with the numbers in it."},
        },
    },
    "underutilized_intervals": {
        QUESTION: 'Which windows held an idle core, and what was running?',
        RAIL: 'investigate',
        "description": "One row per stretch of the build with a whole core idle "
        "and work to run, ranked by lost core-seconds and "
        "capped at 40 — more rows than a reader will act on. "
        "Samples that touch are one stretch, its busy cores and load their average. "
        "An element is listed where any sample of the stretch had it there. "
        "The row names what was building and each element's "
        "own `max-jobs`, and what was ready and not "
        "dispatched; deciding between those two is what the per-element max-jobs advice does.",
        COLUMNS: _INTERVAL_COLUMNS,
    },
    "overcommitted_intervals": {
        QUESTION: 'Which windows ran the machine past its cores?',
        RAIL: 'investigate',
        "description": "The mirror: load above the core count, or a page written to swap. The longest stretch first; one that swapped is apart from one that did not.",
        COLUMNS: _INTERVAL_COLUMNS,
    },
    "build_over_time": {
        QUESTION: 'How did the build run over time?',
        RAIL: 'act',
        "description": "How many elements were building and how many cores were busy, in 240 equal steps "
        "from the first task's start to the last one's end, with the critical path's builds on the same axis. "
        "Absent on a run that built nothing.",
        "properties": {
            "span_us": {QUANTITY: "duration_us", "description": "The time the steps divide, first task to last."},
            "builders": {QUANTITY: "count", "description": "The builders this run had. Null when not recorded."},
            "cores": {QUANTITY: "count", "description": "The host's logical cores. Null when not sampled."},
            "elements_building": {
                GROWS: False,
                "maxItems": 240,
                "items": {QUANTITY: "ratio", "description": "Elements building in this step, on average."},
                "description": "Elements building at once, one value a step. Fetches and pulls are not in it.",
            },
            "elements_building_mean": {
                QUANTITY: "ratio",
                "description": "Elements building at once, over the whole span.",
            },
            "busy_cores": {
                "type": ["array", "null"],
                GROWS: False,
                "maxItems": 240,
                "items": {QUANTITY: "count", "description": "Cores busy in this step, on average."},
                "description": "Cores busy, one value a step, whatever program used them. Null when the "
                "host was not sampled; one step is null where no sample covers it.",
            },
            "busy_cores_mean": {
                QUANTITY: "count",
                "description": "The same over the sampled part of the span. Null when the host was not sampled.",
            },
            "chain": {
                GROWS: "critical path length (subset of elements)",
                "description": "Each build on the critical path, in the order they started.",
                COLUMNS: [
                    {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                    {"key": "start_offset_us", "title": "Started", "quantity": "duration_us", "sortable": True},
                    {"key": "duration_us", "title": "Duration", "quantity": "duration_us", "sortable": True},
                ],
            },
        },
    },
    "capacity_recommendation": {
        QUESTION: 'How many builders, and what decides it?',
        RAIL: 'act',
        "description": "The four constraints on `--builders` intersected: "
        "what the graph can use, what the host's cores can "
        "feed, what its memory can hold, and what was "
        "actually set. The smallest is the one that binds, "
        "and it is the only one worth acting on.",
        LEAD: "verdict",
        "properties": {
            "verdict": {
                "type": "string",
                "description": "The recommendation as one sentence: what to "
                "set, which constraint binds and why, and what "
                "the others allow. The rest of this block is its "
                "evidence.",
            },
            "builders": {
                INLINE: "name",
                QUANTITY: "count",
                "description": "The builder count this run was given — what everything below is measured at.",
            },
            "native_max_jobs": {
                QUANTITY: "count",
                "description": "The `-j` each element's own build used, "
                "recovered from the log. Null when "
                "the log did not record it, which is a "
                "different claim from 1.",
            },
            "host_cpu_count": {
                INLINE: "name",
                QUANTITY: "count",
                "description": "Cores the host reported. The ceiling the "
                "CPU constraint is computed against, and "
                "the reason a recommendation is about this "
                "machine rather than about the graph "
                "alone.",
            },
            "cores_busy": {
                INLINE: "name",
                QUANTITY: "ratio",
                "description": "Cores drawn on average across the whole "
                "run, from Plane 2 — CPU-seconds per "
                "wall-second, which is the same measurement "
                "each element's busy-cores figure publishes and "
                "so carries the same unit. An average, not "
                "a peak: during the parallel stretch each "
                "element draws more, so the CPU ceiling "
                "below is optimistic — and, when the raw "
                "figure exceeds the host's own cores, "
                "clamped to them.",
            },
            "constraints": {
                GROWS: False,
                "maxItems": 3,
                "items": {"type": "object"},
                "description": "One record per ceiling that could be "
                "measured. A constraint with no measurement "
                "behind it is absent rather than infinite.",
                COLUMNS: [
                    {
                        "key": "name",
                        "title": "Constraint",
                        "sortable": True,
                        "description": "The graph, the CPU, the host's cores or memory — which of the four inputs "
                        "this ceiling comes from. The host's cores is the CPU figure capped at the core count.",
                    },
                    {"key": "allows", "title": "Builders it allows", "quantity": "count", "sortable": True},
                    {
                        "key": "reason",
                        "title": "Why",
                        "description": "The measurement this ceiling was read off, in the units it was measured in.",
                    },
                    {
                        "key": "clamped_from",
                        "title": "Before clamping",
                        "quantity": "count",
                        "sortable": True,
                        "description": "Present only on the host's cores row, "
                        "and only when the derived figure "
                        "exceeded the host's cores — the "
                        "unclamped value `allows` was capped "
                        "from.",
                    },
                ],
            },
            "binding_constraint": {
                "description": "The name of the smallest constraint. This "
                "is the one that changes what to do: a knee "
                "at 5 on a host already 85% drawn is not "
                "'raise builders to 5'."
            },
            "recommended_builders": {
                INLINE: "caveat",
                QUANTITY: "count",
                "description": "What the binding constraint allows. A "
                "hypothesis to time, not a setting to "
                "apply — see `caveat`.",
            },
            "builders_change": {
                QUANTITY: "count",
                DIRECTION: "higher_is_better",
                INLINE: "name",
                "description": "Recommended builders minus configured builders, "
                "signed — negative means the run asked for "
                "more than something can serve. Named for "
                "what it counts, because a finding's "
                "change is a share and "
                "one name may not mean two things.",
            },
            "pinned_elements": {
                GROWS: "elements pinned to -j1 (subset of elements, no cap)",
                "items": {"type": "object"},
                "description": "Elements whose own build pinned itself to "
                "one core, from Plane 2, and that did not wait for one. Free capacity these "
                "leave is capacity no builder count can "
                "use.",
            },
            "max_jobs_advice": {
                "description": "Per element, `--max-jobs` under a "
                "no-overcommit constraint — the sum of "
                "recommended values for elements building at "
                "once must not exceed the host's cores, and "
                "the sum of their measured peak RSS must not "
                "exceed the host's memory. Evidence is "
                "the host CPU series joined directly "
                "to each element's BUILD span, not "
                "the ranked, capped interval tables. "
                "An element with too few overlapping samples, "
                "or whose overlap already overcommits "
                "memory, carries `refusal` instead of a "
                "number. The joint pricing and its "
                "assumptions price it by replay — "
                "see each row's price below.",
                "properties": {
                    # `UX-831`: the COLUMNS hint moved here, onto the
                    # array the rows live in - it sat on this object
                    # before and drew the whole record (`elements`
                    # included) as one three-table fold.
                    "elements": {
                        "type": "array",
                        COLUMNS: _MAX_JOBS_ADVICE_COLUMNS,
                        "description": "One row per element. Ranked "
                        "priced lowerings first (cheapest "
                        "price first), refusals last. "
                        "The price columns read each row's "
                        "`priced` cost and kind out flat, "
                        "absent where a refusal explains.",
                    },
                    "priced_jointly": {
                        "description": "Every priced, lowered "
                        "recommendation applied together in "
                        "one replay — a recompute, not a "
                        "sum, because prices do not add: "
                        "the replayed baseline, the "
                        "projection, the cost and the elements. "
                        "Absent when nothing was priced."
                    },
                    "pricing_assumptions": {
                        "description": "Two sentences, always "
                        "together — what dispatch order the "
                        "replay assumes, and which way the "
                        "floor errs. Absent only alongside "
                        "an empty `elements`."
                    },
                },
            },
            "caveat": {
                "description": "What this recommendation is not. Read it "
                "before acting: the sweep replays observed "
                "durations and does not model contention, "
                "and one capture went in."
            },
            # UX-1324: present only when the run built fewer elements than builders.
            "withheld": {
                "description": "Why no builders value is recommended: the run built fewer elements than "
                "its builders, so no bound at that count was measured; the recommendation, its binding "
                "constraint and its change are null beside it, and no constraint is listed.",
                "properties": {
                    "built_elements": {QUANTITY: "count", "description": "Elements this run built."},
                    "reason": {"description": "The withheld line, as the report prints it."},
                },
            },
            "sweep_memory_builders": {
                QUANTITY: "count",
                "description": "The largest swept builder count "
                "whose own replayed schedule's concurrent "
                "elements' peak RSS still fit host RAM — "
                "summed over the sweep's real concurrent "
                "set at each step, not `constraints[memory]`'s "
                "top-N sum. Absent unless the sweep had a "
                "measured peak RSS per element and a host "
                "memory total.",
            },
            # UX-1274: the curve the knee is read off, drawn as a series under the recommendation.
            "sweep": {
                GROWS: False,
                "maxItems": 32,
                "items": {QUANTITY: "duration_us", "description": "The replayed wall at this many builders."},
                SERIES: "builder",
                QUANTITY: "duration_us",
                "description": "The replayed wall at 1, 2, … builders, up to the larger of twice the "
                "builders, twice the host's cores and the graph's widest stage, capped at 32. A replay of "
                "observed durations, less the wait for a core below the run's builders; no other contention is in it.",
            },
            "sweep_binding": {
                "description": "Which of the sweep's own two "
                "capacities — the graph's knee or "
                "the sweep's memory ceiling — is the tighter "
                "one, as `{name, builders}`. Present only "
                "alongside that memory ceiling."
            },
        },
    },
    # UX-1254: copied from the sections each field names in `source`, never computed.
    "agent_sizing": {
        QUESTION: 'What does this run want from this host?',
        RAIL: 'act',
        "description": "Builders, cores and memory in one place, each read off the section it links.",
        "properties": {
            "builders": {
                "description": "Recommended, the graph's ceiling, and what this run had.",
                "properties": {
                    "recommended": {
                        QUANTITY: "count",
                        "description": "Builders the capacity recommendation settles on.",
                    },
                    "graph_ceiling": {
                        QUANTITY: "count",
                        "description": "Builders the sweep's knee allows; at the most builders swept, no knee within the range.",
                    },
                    "swept_to": {QUANTITY: "count", "description": "The most builders the sweep replayed."},
                    "observed": {QUANTITY: "count", "description": "Builders this run was given."},
                },
            },
            "cores": {
                "description": "Cores busy on average, and the p95 peak where the host was sampled.",
                "properties": {
                    "average": {QUANTITY: "ratio", "description": "Plane 2's cores busy."},
                    "peak": {QUANTITY: "ratio", "description": "The host series' p95."},
                    "host": {QUANTITY: "count", "description": "Cores the host reports having."},
                },
            },
            "memory": {
                "description": "The largest peak RSS times the builders: at most, from an element's whole peak; "
                "no bound from one process's, since an element runs several at once and their sum is unrecorded.",
                "properties": {
                    "bound": {
                        "description": "Upper for the memory envelope's element peak; none for a single process's."
                    },
                    "basis": {
                        "description": "Envelope when read from the host's memory envelope; process peak when from Plane 2's per-element peaks."
                    },
                    "per_element_bytes": {
                        QUANTITY: "bytes",
                        "description": "The largest element's peak RSS, or the largest single process's.",
                    },
                    "builders": {QUANTITY: "count", "description": "The builders it is multiplied by."},
                    "bytes": {QUANTITY: "bytes", "description": "Per-element peak times the builders."},
                },
            },
            "absence": {"description": "Which of cores and memory this run did not measure, and why."},
        },
    },
    "capacity_verdict": {
        QUESTION: 'Was the capacity right for this run?',
        RAIL: 'prove',
        "description": "Whether this run's capacities suited its work — "
        "and whether the checks could run at all. A check "
        "that did not run is inert, not passing.",
        LEAD: "verdict",
        "properties": {
            "verdict": {
                "type": "string",
                "description": "The three booleans below as one sentence: "
                "whether the capacity matched demand, and whether "
                "the checks could run at all.",
            },
            "oversubscribed": {
                INLINE: "caveat",
                "description": "Whether the run asked for more parallelism "
                "than the host could serve. False also when "
                "the checks did not run — read whether "
                "they ran before reading this.",
            },
            "undersubscribed": {
                INLINE: "caveat",
                "description": "Whether the host could have served more "
                "parallelism than the run asked for. Carries "
                "the same caveat as `oversubscribed`.",
            },
            "checks_ran": {
                INLINE: "caveat",
                "description": "Whether the inputs these checks need were "
                "present. When false the two verdicts above "
                "are silent, not negative.",
            },
            "skipped_inputs": {
                GROWS: False,
                "maxItems": 3,
                "items": {"type": "string"},
                "description": "The missing inputs, named — so a reader can "
                "supply them rather than guess why the check "
                "said nothing.",
            },
        },
    },
    "duration_resolution": {
        QUESTION: 'Which durations could this run not express?',
        RAIL: 'prove',
        "description": "Elements whose span the epsilon grid rounded to "
        "zero width. Their durations and shares publish as "
        "zero: unmeasurable at this resolution, not "
        "instantaneous. Absent when the run had none.",
        "properties": {
            "epsilon_us": {
                QUANTITY: "duration_us",
                "description": "The grid in force — without it \"unmeasurable\" names no threshold.",
            },
            "element_count": {
                QUANTITY: "count",
                "description": "How many elements, not how many tasks: the reader acts on elements.",
            },
            "elements": {
                GROWS: "elements with a below-epsilon span (subset of elements, no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "Which ones, so a figure resting on one is visible.",
            },
            "tasks": {
                # `UX-826`: published verbatim for the join; shown to a
                # reader as `taskUid`'s split (§4g item 3).
                KEYED_BY: KEYED_BY_TASK_UID,
                GROWS: "task uids below resolution (subset of tasks, no cap)",
                "items": {"type": "string"},
                "description": "The task keys behind them, for a consumer joining on the trace.",
            },
            "note": {"description": "The sentence itself, for a consumer that renders nothing else."},
        },
    },
    "violations": {
        QUESTION: 'What did not add up?',
        RAIL: 'prove',
        GROWS: "ordering/clamp violations, one per offending dependency edge or resource check (no cap observed), "
        "and at most one verdict_disagreement per bga.consistency.PAIRS row",
        "items": {"type": "object"},
        # UX-2922: `detail` says a disagreement in the sections' names; its keys stay in the JSON.
        UNDRAWN: ["pair", "left", "right", "decides"],
    },
    # `UX-344`: every claim's chain, once, beside the claims.
    "provenance": {
        QUESTION: 'Why does bga believe this?',
        RAIL: 'prove',
        GROWS: "findings (one record per finding, plus one for the headline diagnosis)",
        "description": "One record per claim this report makes: the "
        "published fields it was read from, the rule that "
        "fired, and the trace query that deepens it. "
        "`claim` is the finding's own id, or `diagnosis` "
        "for the headline.",
        COLUMNS: [
            {"key": "claim", "title": "Claim", "sortable": True},
            {"key": "kind", "title": "Published as", "sortable": True},
        ],
        "items": _PROVENANCE,
    },
    # `UX-344`: what this document's own shape measures, published with
    # it. The depth this item was filed against had to be measured by
    # writing a script against two fixtures; the next round reads it off
    # the document. Counts itself, so a consumer that re-measures gets
    # these numbers back.
    "document_shape": {
        QUESTION: 'How deep is this document?',
        RAIL: 'raw',
        "description": "How deeply this document nests, measured on the "
        "document as published. A container step counts a "
        "level, so a duration in a finding's evidence "
        "rows is six deep.",
        "properties": {
            "leaves": {QUANTITY: "count", "description": "Every value that is not a container."},
            "deepest_depth": {
                QUANTITY: "count",
                "description": "How many levels down the deepest leaf in this document sits.",
            },
            "deepest_path": {KEY_PATH: True, "description": "One path from the top that reaches the deepest leaf."},
            "deeper_than_three": {
                QUANTITY: "count",
                "description": "Leaves more than three levels down — the "
                "count the document's own nesting is "
                "measured by.",
            },
            "deeper_than_three_share": {QUANTITY: "share", "description": "Those leaves as a share of all of them."},
        },
    },
    "occupancy": {
        QUESTION: 'Were the builders busy?',
        RAIL: 'prove',
        "description": "How busy the builder slots were across the run's "
        "horizon. Slot-time, not CPU time: a build of H "
        "seconds on N builders has N*H of it to spend.",
        "properties": {
            "average_concurrency": {
                QUANTITY: "ratio",
                "description": "Tasks running at once, averaged over the "
                "horizon. An average, so it hides a run "
                "that alternated saturation and idleness.",
            },
            "peak_concurrency": {
                QUANTITY: "count",
                "title": "Peak tasks at once",
                "description": "The most tasks that ran at once — a high -water mark, reached perhaps only once.",
            },
            "horizon_start_us": {
                QUANTITY: "duration_us",
                INSTANT: True,
                "description": "Where this accounting starts: the trace's own timestamp, an offset from the run's zero or epoch microseconds.",
            },
            "horizon_end_us": {
                QUANTITY: "duration_us",
                INSTANT: True,
                "description": "Where it ends. Beyond it nothing was scheduled, so nothing is counted.",
            },
            "horizon_us": {
                INLINE: "name",
                QUANTITY: "duration_us",
                "description": "The span the ratios below divide by — the "
                "scheduled window, which can be shorter "
                "than the run's wall-clock.",
            },
            "idle_us": {
                QUANTITY: "duration_us",
                "description": "Slot-time with nothing running at all. "
                "More builders cannot recover this; only a "
                "different graph shape can.",
            },
            "resource_occupancy": {
                # `UX-343`: keyed by resource kind, which is data.
                QUANTITY: "ratio",
                GROWS: False,
                "maxItems": 6,
                "additionalProperties": {
                    QUANTITY: "ratio",
                    "description": "How occupied this resource kind was, averaged over the run.",
                },
                "description": "Occupancy per resource kind, so a "
                "saturated fetcher is not averaged away by "
                "idle builders.",
            },
            "peak_resource_occupancy": {
                QUANTITY: "count",
                GROWS: False,
                "maxItems": 6,
                "additionalProperties": {
                    QUANTITY: "count",
                    "description": "The most of this resource kind in flight at once.",
                },
                "description": "The most in flight at once, per resource kind.",
            },
        },
    },
    "attribution": {
        QUESTION: 'Where did the wall-clock go?',
        RAIL: 'act',
        # `UX-396`: the section that asks where the wall-clock went,
        # drawing where it went. Eight published buckets of one
        # published total, and they sum to it exactly - on
        # `macro_micro`, 43,200,000 + 2,717,000 + 216,000 =
        # 46,133,000 = `total_duration_us` - so the page lays out
        # numbers it was handed rather than working out a remainder.
        # `UX-361`'s instrument, on the section `UX-303` says wants
        # its shape before its rows.
        DECOMPOSITION: {
            "total": "total_duration_us",
            "quantity": "duration_us",
            "parts": [
                {"path": "attribution.execution_on_chain_us", "key": "execution", "label": "execution on the chain"},
                {"path": "attribution.dependency_wait_us", "key": "dependency", "label": "waiting on dependencies"},
                {"path": "attribution.resource_wait_us", "key": "resource", "label": "waiting on resources"},
                {"path": "attribution.scheduler_wait_us", "key": "scheduler", "label": "waiting on the scheduler"},
                {"path": "attribution.idle_us", "key": "idle", "label": "idle"},
                {"path": "attribution.retry_wait_us", "key": "retry", "label": "retries"},
                {"path": "attribution.untracked_head_us", "key": "head", "label": "before the first task"},
                {"path": "attribution.untracked_tail_us", "key": "tail", "label": "after the last task"},
            ],
        },
        # `UX-390`: and the run's advice for each bucket, drawn on the
        # bucket's own row rather than in a second section over the
        # same eight names.
        EXPLAINED_BY: "attribution_hints",
        # `UX-343`: eight durations that rendered correctly only because
        # `guessQuantity` recognised `_us`. A guess that happens to be
        # right is still the gap UX-201 wrote the rule for.
        "properties": {
            "execution_on_chain_us": {
                QUANTITY: "duration_us",
                "description": "Time the chain's own elements spent executing "
                "— the part of the makespan that is work rather "
                "than waiting.",
            },
            "dependency_wait_us": {
                QUANTITY: "duration_us",
                "description": "Time a chain element spent ready but waiting on something it depends on.",
            },
            "scheduler_wait_us": {
                QUANTITY: "duration_us",
                "description": "Time work was ready and the scheduler had not started it.",
            },
            "resource_wait_us": {
                QUANTITY: "duration_us",
                "description": "Time work was ready and the capacity to run it was not free.",
            },
            "retry_wait_us": {
                QUANTITY: "duration_us",
                "description": "Time spent on attempts that were thrown away and run again.",
            },
            "idle_us": {QUANTITY: "duration_us", "description": "Time with nothing running at all."},
            "untracked_head_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock before the first tracked task "
                "started — BuildStream's own startup, outside "
                "per-task tracking.",
            },
            "untracked_tail_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock after the last tracked task finished, outside per-task tracking.",
            },
        },
    },
    # UX-220: a floor is the number in this report most easily read as a
    # prediction, and it is not one. Every member says what it is, what it
    # is not, and what it rests on - and the text report reads these same
    # sentences back out of the schema rather than keeping its own.
    "floors": {
        QUESTION: 'How much faster could this run possibly be?',
        RAIL: 'prove',
        # `UX-361`: the tool's central claim, drawn. Both parts and the
        # total are published fields and they sum to it exactly -
        # 43,200,000 + 2,933,000 = 46,133,000 on `macro_micro` - so the
        # page lays out three numbers it was handed rather than working
        # out what is left over.
        DECOMPOSITION: {
            "total": "total_duration_us",
            "quantity": "duration_us",
            "parts": [
                {"path": "floors.t_infinity_observed", "key": "chain", "label": "chain floor T∞"},
                {"path": "headline.scheduling_gap_us", "key": "gap", "label": "scheduling gap"},
            ],
            "mark": {"path": "floors.lb", "key": "lb", "label": "resource floor LB"},
        },
        "description": "Lower bounds this run certifies: what no schedule "
        "of the same recorded work could have beaten. "
        "Floors, not forecasts — beating one needs the "
        "graph or the work to change, not the scheduler.",
        "properties": {
            "t_infinity_observed": {
                INLINE: "name",
                QUANTITY: "duration_us",
                "description": "The critical path's duration — the floor "
                "the graph's shape imposes on its own, with "
                "builders unlimited. Observed, from this "
                "run's own recorded durations.",
            },
            "lb": {
                QUANTITY: "duration_us",
                "description": "The resource lower bound: no schedule of "
                "this run's recorded work on the capacities "
                "it recorded finishes sooner. A floor this "
                "run proves, not an estimate of a rerun.",
            },
            "certified_headroom": {
                QUANTITY: "duration_us",
                "description": "Makespan minus the lower bound — what "
                "scheduling alone could still recover. Zero "
                "means the scheduler is not the constraint.",
            },
            "t_c": {
                QUANTITY: "duration_us",
                "description": "The makespan a replay of this run's "
                "recorded work produces. A check on the "
                "model behind the floors, not a prediction.",
            },
            "model_slack": {
                QUANTITY: "duration_us",
                "description": "How far the replay sits above the lower "
                "bound — the model's own slack. Published "
                "so it cannot be mistaken for headroom.",
            },
            "efficiency_score": {
                QUANTITY: "share",
                "description": "Makespan against the certified floor. `LB / "
                "horizon`, so it is bounded at 1 — a share "
                "against a bound this run proved, never "
                "against an ideal build.",
            },
            "occupancy_share": {
                QUANTITY: "share",
                "description": "Slot-time used as a share of slot-time "
                "available. Unlike the efficiency score it "
                "falls when independent work is serialized.",
            },
            "t_infinity_cold": {
                INLINE: "caveat",
                QUANTITY: "duration_us",
                "description": "The critical path with cached elements "
                "costed at what building them would take. "
                "Advisory: it rests on other runs' "
                "durations, so it certifies nothing here.",
            },
            "cold_partial": {
                "description": "Whether some elements had no duration to "
                "draw on, making the cold path a partial "
                "figure rather than a complete one."
            },
            "cold_confidence": {
                "description": "How far the cold path can be trusted — it "
                "is only as good as the history it drew "
                "its durations from."
            },
            "cold_duration_sources": {
                "description": "Where each cold duration came from, by "
                "tier, so the figure can be judged rather "
                "than taken."
            },
            "cold_critical_path_duration_sources": {
                "description": "The same provenance, narrowed to the elements actually on the cold path."
            },
            # `UX-891`: the one floor divided by the machine rather than
            # by the scheduler. Additive under `analyze/v6` - published
            # beside `lb`, declared outside `required`, and absent
            # (never zero) on a run with no Plane 2.
            "lb_cpu_us": {
                QUANTITY: "duration_us",
                "description": "The CPU floor: this capture's measured CPU "
                "time over the cores that govern it. No "
                "schedule of the same CPU work on the same "
                "machine finishes sooner. Absent without "
                "Plane 2 or without a governing core count, "
                "and a floor on the measured share only — "
                "see its coverage.",
            },
            "lb_cpu_coverage": {
                QUANTITY: "share",
                "description": "The share of the processes Plane 2 saw "
                "whose CPU time it could measure. The floor "
                "is published rather than corrected for it.",
            },
            "lb_cpu_governing_cores": {
                QUANTITY: "count",
                "description": "The core count the CPU floor divided by — "
                "the whole machine or the whole declared "
                "budget, with no co-tenant modelled.",
            },
            "lb_cpu_cores_source": {
                "description": "Where that count came from: a declared CPU budget, else the host's cores."
            },
            "lb_cpu_binds": {
                "description": "Whether the CPU floor sits above `lb`. "
                "True means the machine's cores, not the "
                "scheduler's builder slots, are the "
                "constraint this run proved."
            },
            "capacity_model_note": {
                "description": "What these floors certify against, in words — and, as importantly, what they do not."
            },
        },
    },
    "total_duration_us": {
        QUANTITY: "duration_us",
        "description": "The run's wall-clock, end to end. The denominator of every share in this document.",
    },
    "pipeline_overhead": {
        QUESTION: 'What did BuildStream spend outside the elements?',
        RAIL: 'investigate',
        COLUMNS: [
            {"key": "phase", "title": "Phase", "sortable": True},
            {"key": "elapsed_us", "title": "Elapsed", "quantity": "duration_us", "sortable": True},
        ],
        "properties": {
            "phases": {
                GROWS: False,
                "maxItems": 8,
                "items": {
                    "type": "object",
                    "properties": {
                        "phase": {"type": "string", "description": "The phase's own name."},
                        "elapsed_us": {QUANTITY: "duration_us", "description": "Wall time this phase took."},
                    },
                },
                "description": "BuildStream's own named pipeline "
                "phases (query cache, resolving "
                "elements, ...) — a closed vocabulary "
                "BuildStream itself declares, not "
                "run-scaled.",
            },
            "total_us": {
                QUANTITY: "duration_us",
                "description": "Time BuildStream spent outside any element — loading, resolving, cache queries.",
            },
            "fraction_of_horizon": {
                QUANTITY: "share",
                "description": "That time as a share of the run. Overhead "
                "no element can be blamed for, and no "
                "builder count reduces.",
            },
        },
    },
    # `UX-372`: who this run has something to say to.
    #
    # The page had one reader. It opened "What should I do?" and
    # answered it once - and on `macro_micro` the three top actions are
    # the same advice three times (shorten this element, then that one,
    # then the third), which serves R1 and nobody else. The CI owner's
    # lever, `capacity-recommendation`, was finding nine of eleven.
    #
    # `leads_with` is the *producer's* decision about a reader's biggest
    # lever, for Direction 7's reason: a page that ranked severities of
    # its own would be a second decision-maker, and the terminal and the
    # CI comment would route differently from the report.
    "readers": {
        QUESTION: 'Who does this run have something to say to?',
        RAIL: 'decide',
        GROWS: False,
        "maxItems": len(READERS),
        COLUMNS: [
            {"key": "label", "title": "Reader", "sortable": False},
            {"key": "question", "title": "Their question", "sortable": False},
            {"key": "leads_with", "title": "Leads with", "sortable": False},
        ],
        "items": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "enum": [uid for uid, _r, _l, _q in READERS],
                    "description": "The reader, by `roles.md` id.",
                },
                "role": {
                    "type": "string",
                    "description": "That reader's role, so the payload "
                    "and the role model share one "
                    "vocabulary rather than two.",
                },
                "label": {
                    "type": "string",
                    "description": "What this reader would say "
                    "about themselves, in the "
                    "first person. The selector's "
                    "option text.",
                },
                "question": {
                    "type": "string",
                    "description": "The question this reader "
                    "came with, which is what "
                    "the page answers when they "
                    "say who they are.",
                },
                "leads_with": {
                    "type": "string",
                    "description": "The id of the finding "
                    "that is this reader's "
                    "biggest lever on this "
                    "run: highest severity, "
                    "then published order.",
                },
                "findings": {
                    "type": "array",
                    GROWS: "findings",
                    "items": {"type": "string"},
                    "description": "Every finding id serving "
                    "this reader, in published "
                    "order. The one it leads with is "
                    "one of these.",
                },
            },
            "required": ["id", "role", "label", "question", "leads_with"],
        },
    },
    "findings": {
        QUESTION: 'What did this run conclude?',
        RAIL: 'decide',
        SEVERITY: "severity",
        GROWS: "findings",
        COLUMNS: ["severity", "title", "detail", "elements"],
        # The item shape, so the semantic renderer reads a declared
        # contract instead of five hardcoded names.
        "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "severity": {"type": "string", "enum": list(SEVERITIES)},
                "title": {"type": "string"},
                "detail": {
                    "type": ["array", "string", "null"],
                    GROWS: "detail sentences this finding's own "
                    "template writes (fixed per finding "
                    "kind, not run-scaled)",
                    "items": {"type": "string"},
                },
                "elements": {
                    "type": ["array", "null"],
                    GROWS: "elements this finding names (each "
                    "finding kind caps its own slice, e.g. "
                    "TOP_ACTIONS_SHOWN, "
                    "TIME_CONCENTRATION_SHOWN_MAX, "
                    "HORIZON_STEPS_SHOWN, "
                    "LATENT_HEAVIES_SHOWN — not run-size, "
                    "but no single cap across every kind)",
                    "items": {"type": "string", "description": "element uid"},
                },
                # UX-217: the numbers a finding was drawn from, and
                # what unit each is in. `renderFindings` read the
                # conclusion and dropped these on the floor - in a tool
                # whose whole proposition is that its conclusions are
                # measured rather than guessed.
                # UX-291: **this is the carrier a consumer should
                # believe.** A number here may also appear in
                # `provenance.evidence[].value` (a quotation of the
                # document at a path) and inside `copy_text` (a
                # rendering for a human). The three are written in one
                # pass from these values and a guard holds them equal;
                # where a consumer must pick one, it is this.
                #
                # Not a projection over `provenance.evidence`, which was
                # the other candidate: measured on the `macro_micro`
                # run, 14 of the finding evidence entries have a
                # citation and the rest are derived ratios with no
                # published path, so a projection would have to drop
                # numbers or invent paths for them.
                "evidence": {"type": ["object", "null"], "properties": EVIDENCE_QUANTITIES},
                # UX-1256: what to do about it, from the hint or next step that already said so.
                "step": {
                    "type": "object",
                    "description": "What to do about this finding: a sentence, "
                    "and the `bga` command line that runs it where one does — or "
                    "why the finding has none.",
                    "properties": {
                        "text": {"type": "string"},
                        "command": {"type": "string"},
                        "why_none": {"type": "string"},
                    },
                    "oneOf": [{"required": ["text"]}, {"required": ["why_none"]}],
                    "additionalProperties": False,
                },
                "copy_text": {
                    "description": "This finding as plain text: its "
                    "title, its evidence in declared "
                    "units, the elements it names, the "
                    "published next step, and the run "
                    "identity. Rendered in the pipeline "
                    "so the page copies it rather than "
                    "wording it — a pasted finding and "
                    "the CI comment cannot then say the "
                    "same thing differently."
                },
                # `UX-368`: the query that shows this finding in the
                # timeline, by id into `questions.js`'s library.
                #
                # Published on the finding rather than left one join
                # away. `UX-229` put the mapping on the provenance
                # record; `UX-344` moved the records out of the
                # findings into one list - and `trace_context.js` went
                # on reading `finding.provenance.trace_query`, a path
                # the payload had stopped having. Measured on
                # `tests/fixtures/with_timeline`, whose handoff works:
                # four findings earn an Investigate button and **zero**
                # were drawn. A field a consumer has to join two lists
                # to reach is a field the consumer stops reaching.
                #
                # Null where no query answers this finding, which is
                # `UX-321`'s rule: the absence is published, not left
                # to be inferred from an empty control.
                # UX-1143: the section drawing this finding's evidence.
                "section": {
                    "type": "string",
                    "description": "The report section that draws this "
                    "finding's evidence, by key. The page's card links "
                    "there instead of repeating it; absent where the "
                    "finding is its evidence's only carrier.",
                },
                "trace_query": {
                    "type": ["string", "null"],
                    "description": "The `questions.js` query id that "
                    "shows this finding in the "
                    "timeline, or null where none "
                    "does. The same mapping "
                    "the claim's provenance "
                    "carries, on the object a reader "
                    "is looking at.",
                },
                # `UX-448`: one claim reads at two grains, and the
                # button opens the first. `latent-heavies` asks what a
                # heavy element is made of; `element-commands` answers
                # per invocation and `executables-in-element` per
                # program, and which one helps depends on whether the
                # command lines differ in a way that matters. Absent
                # where there is one grain, for the reason the
                # provenance record's copy of this key gives.
                "trace_queries": {
                    "type": "array",
                    GROWS: False,
                    "maxItems": 4,
                    "items": {"type": "string"},
                    "description": "Every query that shows this "
                    "finding in the timeline, best "
                    "first, when there is more than "
                    "one. The single query is its "
                    "first entry. Absent where this finding "
                    "offers a single grain.",
                },
                # `UX-372`: which of `docs/design/roles.md`'s readers
                # this finding is for. Declared, never derived: the
                # page routes by lookup, and a consumer asking what
                # this run says to the person who owns the machines
                # gets an answer without re-ranking severities of its
                # own (Direction 7).
                "reader": {
                    "type": ["string", "null"],
                    "enum": [uid for uid, _r, _l, _q in READERS] + [None],
                    "description": "The reader this finding serves, by "
                    "`roles.md` id, or null where the "
                    "finding is for everyone. `readers` "
                    "is the index over these.",
                },
            },
            "required": ["id", "severity", "title"],
        },
    },
    "confidence": {
        QUESTION: 'What was checked?',
        RAIL: 'prove',
        # `UX-361`: five published scores on one axis, so a reader sees
        # which one is the weak leg rather than reading five numbers
        # and holding them in their head. The axis is 0..1 because a
        # share's axis is 0..1, not because of anything in the data -
        # a mark that moved when another one did would be a picture of
        # this run rather than of the scores.
        INTERVAL: {
            "quantity": "share",
            "low": 0,
            "high": 1,
            "marks": [
                {"path": "confidence.primary", "key": "primary", "label": "confidence"},
                {"path": "confidence.provenance_score", "key": "provenance", "label": "provenance"},
                {"path": "confidence.coverage_score", "key": "coverage", "label": "coverage"},
                {"path": "confidence.model_score", "key": "model", "label": "model"},
                {"path": "confidence.attribution_score", "key": "attribution", "label": "attribution"},
            ],
        },
        "properties": {
            # `UX-343`: the scores are shares of a population, and
            # `ordering_violations` is a count of events. Both reached
            # the reader as bare numbers.
            "attribution_score": {
                QUANTITY: "share",
                "description": "How much of the makespan the attribution split accounts for.",
            },
            "model_score": {
                QUANTITY: "share",
                "description": "How closely the replay model reproduced the run it is modelling.",
            },
            "provenance_score": {
                QUANTITY: "share",
                "description": "How much of what this report claims resolves back to a published field.",
            },
            "duration_coverage": {
                QUANTITY: "share",
                "description": "The share of the task time this run "
                "recorded that the normalised timeline "
                "accounts for. A task that began before its "
                "dependencies finished is shortened.",
            },
            "critical_path_coverage": {
                QUANTITY: "share",
                "description": "The share of the chain whose elements carry a measured duration.",
            },
            "critical_path_cached": {
                GROWS: "critical-path elements BuildStream reported cached (subset of the critical path, no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "Which critical-path elements this incremental run restored rather than built.",
            },
            "dominator_coverage": {
                QUANTITY: "share",
                "description": "The share of the graph the dominator analysis could reach.",
            },
            "blame_chain_coverage": {
                QUANTITY: "share",
                "description": "The share of waiting time that resolves to a named cause.",
            },
            "ordering_violations": {
                QUANTITY: "count",
                "description": "Task pairs whose recorded order "
                "contradicts the graph. Nonzero means the "
                "clock, not the graph, is the thing to "
                "distrust.",
            },
            "task_count": {QUANTITY: "count", "description": "How many tasks this run recorded at all."},
            "failed_task_count": {
                QUANTITY: "count",
                "description": "Tasks that failed; a failed run is not a slow one.",
            },
            "failed_task_us": {QUANTITY: "duration_us", "description": "Wall-clock spent on tasks that failed."},
            "explained_untracked_us": {
                QUANTITY: "duration_us",
                "description": "How much of the untracked time this report can account for.",
            },
            "primary": {
                QUANTITY: "share",
                "description": "How much of this run's own record supports the "
                "conclusions above — coverage, provenance and "
                "model fit combined.",
            },
            "band": {"description": "The score as a word, from the same thresholds the report's headline uses."},
            "coverage_score": {
                QUANTITY: "share",
                "description": "How much of the run the record accounts for.",
            },
            "task_coverage": {
                QUANTITY: "share",
                "description": "The share of recorded tasks carrying the timings this analysis needs.",
            },
        },
    },
    # UX-215: the join, rendered by the same machinery as any other
    # table - which is the whole reason it is declared rather than
    # special-cased. `role: "element"` earns every row UX-208's Inspect.
    "element_join": {
        QUESTION: 'What does each element look like from both planes?',
        RAIL: "investigate",
        GROWS: "elements (one row per joined element, real grower, no "
        "cap in the payload; structured.js's table bound "
        "applies on the page)",
        COLUMNS: _JOIN_COLUMNS,
        "description": "Plane 1's place in the graph beside Plane 2's "
        "measurement inside the sandbox, per element. "
        "Present only when `--plane2` supplied a report: "
        "there is no join with one plane.",
        "items": {"type": "object", "properties": _JOIN_ITEM_PROPERTIES, "required": ["element", "declared"]},
    },
    "restructuring": _RESTRUCTURING_HINT,
    "element_join_coverage": {
        QUESTION: 'How much of the build did the two planes agree on?',
        RAIL: "prove",
        "description": "How far the join reaches. The two planes see "
        "different things, and an element only one of them "
        "saw carries only that plane's fields.",
        "properties": {
            "aggregating_dependency_pairs": {
                QUANTITY: "count",
                "description": "Dependency pairs where one element's measurement includes another's.",
            },
            "joined_elements": {
                QUANTITY: "count",
                "description": "Elements both planes saw — the only ones carrying a full row.",
            },
            "plane1_elements": {
                QUANTITY: "count",
                "description": "Elements the scheduling record knows. "
                "Everything the build ran, whether or not "
                "anything looked inside it.",
            },
            "plane2_elements": {
                QUANTITY: "count",
                "description": "Elements the process capture saw inside. Fewer whenever a capture was partial.",
            },
            "plane1_only_with_impact": {
                GROWS: "elements (subset of Plane 1 only, no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "Plane-1-only elements whose absence "
                "from Plane 2 changes a published "
                "figure — named so the gap is checkable.",
            },
            "undeclared_plane2_elements": {
                GROWS: "elements Plane 2 named that the declared graph does not contain (no cap)",
                "items": {"type": "string", "description": "element uid"},
                "description": "Names Plane 2 produced that look like elements and are not — the unreliable-name case.",
            },
        },
    },
    "next_steps": {
        QUESTION: 'What should I run next?',
        RAIL: "decide",
        RUNBOOK: True,
        GROWS: False,
        "maxItems": 8,
        "description": "The next commands, chosen by what this run "
        "measured. Decided in the pipeline rather than "
        "by a consumer, so the terminal, CI and the "
        "page cannot advise differently — and a step "
        "whose precondition this run does not meet is "
        "absent rather than offered and broken.",
        COLUMNS: [
            {"key": "reason", "title": "Why", "sortable": False},
            {"key": "argv", "title": "Run", "sortable": False},
            {"key": "follows_from", "title": "From", "sortable": False},
        ],
        "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "reason": {"type": "string", "description": "Why this step, in terms of the values that chose it."},
                # `UX-429`: a scalar array §1 would otherwise draw as
                # an inline code *list* - `bga, blast, elem.bst, /tmp/x`,
                # which is not a command and does not run. Declared,
                # never guessed: an array is argv because a schema said
                # so, the same rule `bga:series` follows.
                "argv": {
                    "type": "array",
                    COMMAND: "shell",
                    GROWS: "the edges or project options the command repeats (no cap)",
                    "items": {"type": "string"},
                    "description": "The command, with the run and "
                    "the element already "
                    "substituted. Executable as "
                    "spelled.",
                },
                "follows_from": {
                    "type": "string",
                    KEY_PATH: True,
                    "description": "The finding or the "
                    "published field this "
                    "step was chosen by, so "
                    "the advice can be "
                    "checked against the "
                    "number behind it.",
                },
            },
            "required": ["id", "reason", "argv"],
        },
    },
    "headline": {
        QUESTION: 'What should I fix first, and what is it worth?',
        RAIL: 'decide',
        "description": "The decision this run supports: which constraint "
        "binds, what the opportunity is worth, and which "
        "elements to look at first. Decided in the "
        "pipeline so no consumer re-derives it.",
        "properties": {
            "diagnosis": {
                "enum": list(DIAGNOSES),
                "description": "Whether the chain or the "
                "scheduler is the constraint, or "
                "neither where the run did not "
                "record enough to say.",
            },
            "chain_share": {
                QUANTITY: "share",
                "description": "The critical path as a share of the task "
                "horizon — the span from the first task's "
                "start to the last one's finish, which is "
                "the time the graph is responsible for. The "
                "number the diagnosis is decided by.",
            },
            "chain_bound_share": {
                QUANTITY: "share",
                "description": "The threshold the chain share is compared against.",
            },
            "chain_share_of": {
                "enum": ["task_horizon", "wall_clock", None],
                "description": "Which span the chain share is a share of. "
                "The time tasks ran, except on a capture "
                "whose attribution is missing, where the two "
                "are equal anyway — published rather than "
                "assumed, because a share whose denominator "
                "a reader has to guess is not a share the "
                "reader can trust.",
            },
            "certified_headroom_us": {
                QUANTITY: "duration_us",
                "description": "What scheduling alone could still recover, "
                "repeated here from `floors` so the "
                "decision needs no second lookup.",
            },
            "scheduling_gap_us": {
                QUANTITY: "duration_us",
                "description": "Wall-clock beyond the critical path. "
                "Published rather than left as a "
                "subtraction for a consumer to perform.",
            },
            "top_question": {
                "description": "A build edge worth more than every listed action, asked of the recipe's author.",
                "properties": {
                    "removed_us": {QUANTITY: "duration_us", "description": "The replayed build it removes."}
                },
            },
            "top_actions": {
                GROWS: False,
                "maxItems": 3,
                COLUMNS: [
                    # UX-2934: `or` is the key a row carries where it has no first one.
                    {"key": "element_uid", "or": "step", "title": "Fix", "role": "element", "sortable": True},
                    {
                        "key": "saving_us",
                        "or": "replayed_delta_us",
                        "title": "Worth",
                        "quantity": "duration_us",
                        "sortable": True,
                    },
                    {"key": "finding_id", "title": "Reasoning in", "sortable": False},
                ],
                "items": {
                    "properties": {
                        "saving_us": {
                            QUANTITY: "duration_us",
                            "description": "The most that fixing this element can save on its own, "
                            "before any other fix moves the path: a replay "
                            "with it at no time at all.",
                        },
                        "downstream_count": {
                            QUANTITY: "count",
                            "description": "Elements downstream of this one, waiting on it — beside the gain.",
                        },
                        "step": {
                            "description": "A capacity-bound run's fix that is not one element: "
                            "the builders step, or the elements pinned to one job.",
                        },
                        "replayed_delta_us": {
                            QUANTITY: "duration_us",
                            "description": "The builders step's replayed wall at this run's builders minus at "
                            "the count it quotes, capped at the CPU floor; on the pinned elements or an element, the run's replayed wall minus the "
                            "same replay with those builds instant. A replay with no contention, not a measured saving.",
                        },
                    },
                },
            },
        },
    },
    "plane2_absence": {
        QUESTION: 'Why is Plane 2 not in this report?',
        RAIL: 'prove',
        "description": "One sentence (bga/plane2.py): the plane "
        "was never captured, or a native report sits beside the run unattached, or it was captured and its raw "
        "log was not kept, or this analysis was told to "
        "ignore it, or the report shares no element with the run. Absent when Plane 2 is here.",
    },
    # `UX-370`: what the build spent its time **running**.
    #
    # Round 58 asked what cmake configure costs and what generating a
    # test image costs, in calls and in seconds. Plane 2 measures the
    # first; the numbers sat in `plane2.json` beside the run and the
    # page carried the binary *names* and none of the figures. These
    # three are that answer, declared so the generic renderer draws
    # them as quantities rather than as a wall of bare integers.
    "by_binary": {
        QUESTION: 'What did this build actually run, and what did each binary cost?',
        RAIL: 'act',
        KEYED_BY: KEYED_BY_BINARY,
        GROWS: "distinct binaries Plane 2 saw exec (real grower, no "
        "cap in the payload; structured.js's table bound applies "
        "on the page)",
        COLUMNS: [
            "binary",
            {"key": "cpu_us", "title": "CPU"},
            {"key": "blocked_us", "title": "Blocked"},
            {"key": "blocked_share", "title": "Blocked share"},
            {"key": "wall_us", "title": "Wall"},
            {"key": "calls", "title": "Calls in run"},
            {"key": "elements", "title": "Elements"},
        ],
        "description": "Every binary Plane 2 saw exec, ranked by the "
        "CPU it cost the whole run: its CPU and wall summed over "
        "binary cost's rows, how many times the run ran it, and in "
        "how many elements. Binary cost is the per-element "
        "drill-down.",
        "items": {
            "properties": {
                "binary": {"description": "The executable name, as it was exec'd."},
                "cpu_us": {
                    QUANTITY: "duration_us",
                    "description": "CPU across every element's calls: the "
                    "sum of its binary cost rows. Absent when the Plane 2 "
                    "report published only top-5 rankings, or no element "
                    "it measured ran it.",
                },
                "blocked_us": {
                    QUANTITY: "duration_us",
                    "description": "Time its processes were alive, not on CPU, "
                    "and had no child running: what they waited on themselves. "
                    "An upper bound: a child whose parent the capture missed is "
                    "not subtracted from its ancestor; Plane 2's report counts "
                    "those per element. "
                    "Absent when the Plane 2 report did not measure it.",
                },
                "blocked_share": {
                    QUANTITY: "share",
                    "description": "Blocked time as a share of its own wall; absent with blocked.",
                },
                "wall_us": {
                    QUANTITY: "duration_us",
                    "description": "Each call's process lifetime, summed over every call in every "
                    "element: overlapping and nested calls each count, so it can exceed the run's "
                    "wall clock. Absent with CPU.",
                },
                "calls": {QUANTITY: "count", "description": "How many times the whole run ran it."},
                "elements": {QUANTITY: "count", "description": "How many elements ran it; absent with CPU."},
            },
        },
    },
    "binary_cost": {
        QUESTION: 'What was the CPU doing?',
        RAIL: 'act',
        KEYED_BY: [KEYED_BY_ELEMENT, KEYED_BY_BINARY],
        GROWS: "(element, binary) pairs (one row per binary each element "
        "Plane 2 measured ran, no cap in the payload; structured.js's "
        "table bound applies on the page)",
        COLUMNS: [
            "element",
            "binary",
            {"key": "cpu_us", "title": "CPU"},
            {"key": "cpu_share", "title": "Share of CPU"},
            "calls",
            {"key": "wall_us", "title": "Wall"},
        ],
        "description": "One row per element and binary Plane 2 saw it "
        "run: how many calls, and what they cost. Two "
        "questions in one table because they disagree — "
        "a process-storm is many cheap calls and a "
        "compiler is few expensive ones, and a reader "
        "chasing one is not chasing the other. An "
        "element Plane 2 saw no process for contributes "
        "no rows; Plane 2 coverage is where that is "
        "stated.",
        "items": {
            "properties": {
                "element": {"description": "The element that ran it."},
                "binary": {"description": "The executable name, as it was exec'd."},
                "calls": {QUANTITY: "count", "description": "How many times this element ran this binary."},
                "cpu_us": {
                    QUANTITY: "duration_us",
                    "description": "CPU across those calls. Null "
                    "only from a Plane 2 report that "
                    "published two top-5 rankings: a "
                    "binary ranked by count alone.",
                },
                "cpu_share": {QUANTITY: "share", "description": "That CPU as a share of this element's measured CPU."},
                "wall_us": {
                    QUANTITY: "duration_us",
                    "description": "Wall-clock those calls "
                    "spanned. Plane 2 publishes "
                    "it in seconds; converted at "
                    "the boundary, because the "
                    "vocabulary carries one time "
                    "member and it is "
                    "microseconds.",
                },
            },
        },
    },
    "cpu_time": {
        QUESTION: 'What did the whole build cost in CPU?',
        RAIL: 'prove',
        "description": "The run-level totals beside each element's CPU time, "
        "and the sentence that says what a CPU figure "
        "here is and is not.",
        "properties": {
            "available": {
                "description": "Published only when false: no process's CPU was measured, so there are no totals."
            },
            "total_cpu_us": {QUANTITY: "duration_us", "description": "CPU across every measured process in the build."},
            "measured_processes": {QUANTITY: "count", "description": "How many processes that CPU was read from."},
            "unmeasured_processes": {
                QUANTITY: "count",
                "description": "How many it could not be read from — a "
                "signal death or an exec replacement "
                "leaves no rusage behind.",
            },
            "spine_sourced_processes": {
                QUANTITY: "count",
                "description": "Of the measured, how many came from the ptrace spine rather than the hook.",
            },
            # `UX-893`: per-element CPU was read once, at exit, so
            # everything downstream was a total over a span. A build
            # that pinned four cores for seventeen seconds and idled
            # for twenty-six reported the same `cores_busy` as one
            # half-busy throughout.
            "per_element_series": {
                "description": "Each element's CPU rate over time, as "
                "time and cores points sampled on the "
                "host sampler's tick. The totals beside "
                "it are unchanged: this says what shape "
                "a total had. A process shorter than one "
                "tick is in the total and absent from "
                "the curve, and a `/proc` read that "
                "failed ends a series rather than "
                "reading zero. The shim's invocation "
                "log names each sandbox's host root, "
                "so every traced capture samples it."
            },
            "note": {"description": "What a CPU figure here means, in a sentence."},
            # `UX-2440`: its own map - an element with only static processes has no `per_element` entry.
            "sandbox_daemons": {
                "description": "CPU of buildbox-casd and buildbox-fuse, which serve the sandboxes from outside "
                "every element's process tree. In none of the CPU totals beside it, nor in cores busy.",
                "properties": {
                    "available": {"description": "False where neither daemon was measured; `reason` says why."},
                    "reason": {
                        "description": "What was not measured or not joined, and why; null where nothing was. Both "
                        "daemons can be read and no fuse join an element, as on a capture with no invocation record."
                    },
                    "cpu_us": {
                        QUANTITY: "duration_us",
                        "description": "casd's and fuse's own CPU together, a lower bound. Null, never zero, "
                        "where none was read.",
                    },
                    "casd_cpu_us": {
                        QUANTITY: "duration_us",
                        "description": "buildbox-casd's own CPU. One casd serves the session, so no element has it.",
                    },
                    "fuse_cpu_us": {
                        QUANTITY: "duration_us",
                        "description": "CPU the buildbox-fuse processes were last read at, summed.",
                    },
                    "unattributed_fuse_cpu_us": {
                        QUANTITY: "duration_us",
                        "description": "Of the fuse CPU, what no one element's sandbox view accounts for.",
                    },
                    "unread_us": {
                        QUANTITY: "duration_us",
                        "description": "What casd or a fuse reaped from its children beyond the fuse readings, and what "
                        "runs under either by neither daemon's name: bounds what they reaped up to their last read; "
                        "what they reaped later is in no figure. Null where casd was not "
                        "read, or a read failed since.",
                    },
                    "fuse_views": {QUANTITY: "count", "description": "Sandbox views a fuse was seen serving."},
                    "sandboxes": {
                        QUANTITY: "count",
                        "description": "Sandbox views the shim recorded; any beyond the fuse views had no fuse seen.",
                    },
                    "daemon_reads": {QUANTITY: "count", "description": "Reads of the daemons with no fault."},
                    "mean_gap_us": {QUANTITY: "duration_us", "description": "Mean wall-clock between two such reads."},
                    "longest_gap_us": {
                        QUANTITY: "duration_us",
                        "description": "Longest wall-clock with no such read; CPU a daemon spent at its end is unseen.",
                    },
                    "longest_find_gap_us": {
                        QUANTITY: "duration_us",
                        "description": "Longest wall-clock between two searches for new daemons; a casd that lived "
                        "inside one is unseen.",
                    },
                    "read_faults": {QUANTITY: "count", "description": "Reads of /proc that failed."},
                },
            },
        },
    },
    "peak_memory": {
        QUESTION: 'What does a peak-memory figure here mean?',
        RAIL: 'prove',
        "description": "The sentence beside each element's peak memory. It "
        "carries no totals on purpose: there is no "
        "run-level peak to publish, because summing "
        "per-process maxima would state something the "
        "measurement cannot support.",
        "properties": {
            "note": {"description": "What a peak figure is, and what adding two of them would claim."},
        },
    },
    "resource_pressure": {
        QUESTION: 'How much of the build did the pressure counters cover?',
        RAIL: 'prove',
        "description": "The run-level coverage beside "
        "each element's resource pressure, and the sentence "
        "that says what each counter is.",
        "properties": {
            "measured": {QUANTITY: "count", "description": "Processes across the build whose counters were read."},
            "unmeasured": {QUANTITY: "count", "description": "Processes across the build whose counters were not."},
            "note": {"description": "What each counter measures, in a sentence."},
        },
    },
    "configure_phase": {
        QUESTION: 'What does configuring cost, before anything is built?',
        RAIL: 'act',
        "description": "The share of CPU spent in configure work rather "
        "than in building. A floor, for the reason "
        "`note` gives.",
        "properties": {
            "available": {"description": "False where nothing classified as configure work."},
            "configure_cpu_us": {
                QUANTITY: "duration_us",
                "description": "CPU spent in configure work across the "
                "whole run — summed over processes, so "
                "it exceeds wall-clock where they ran "
                "in parallel.",
            },
            "configure_share": {
                QUANTITY: "share",
                "description": "That CPU as a share of all CPU Plane 2 saw. A floor, for the reason `note` gives.",
            },
            "total_cpu_us": {
                QUANTITY: "duration_us",
                "description": "All CPU Plane 2 saw, configure and "
                "build together — the denominator "
                "the configure share is a share of.",
            },
            # `UX-346`: the caveat is the door's sentence, not a
            # paragraph in the middle of the numbers. It is what makes
            # the share a floor rather than a measurement.
            "note": {
                "description": "How a process is classified as "
                "configure work, and why the share is a "
                "floor rather than a total."
            },
        },
    },
    "plane2_coverage": {
        QUESTION: 'How much did Plane 2 see?',
        RAIL: 'prove',
        "properties": {
            # `UX-343`: process counts, every one of them.
            "cpu_reconciled_processes": {QUANTITY: "count", "description": "Processes whose CPU both planes agree on."},
            "cpu_from_spine_only": {QUANTITY: "count", "description": "Processes whose CPU only the ptrace spine saw."},
            "opens_covered_processes": {QUANTITY: "count", "description": "Processes the open-file hook covered."},
            "fork_only_exits": {
                QUANTITY: "count",
                "description": "Exits seen for a process that only ever forked — no exec, so no command to name.",
            },
            "unmatched_ends": {
                INLINE: "caveat",
                QUANTITY: "count",
                "description": "Process ends with no matching start. Non-zero here weakens every per-process figure.",
            },
            "by_coverage": {
                QUANTITY: "count",
                GROWS: False,
                "maxItems": 8,
                "additionalProperties": {QUANTITY: "count", "description": "Processes in this coverage class."},
                "description": "How many processes each coverage class accounts for, keyed by the class.",
            },
            "cpu_disagreements": {
                GROWS: False,
                "maxItems": 8,
                "items": {"type": "object"},
                "description": "The worst processes where the hook and the spine costed CPU differently, worst first.",
            },
            "processes": {
                QUANTITY: "count",
                "title": "Plane 2 processes",
                "description": "Processes Plane 2 saw across both record "
                "streams — the hook and the spine, counted once "
                "each.",
            },
            "opens_coverage": {
                QUANTITY: "share",
                "description": "The share of those processes whose opened "
                "paths were recorded; only the hook can see "
                "them.",
            },
            "cpu_disagreement_count": {
                QUANTITY: "count",
                "description": "Processes the hook and the spine costed "
                "differently. Each one is a place the two "
                "record streams disagree, not an error.",
            },
            "exec_chains_collapsed": {
                QUANTITY: "count",
                "description": "Exec chains billed to one process rather "
                "than counted repeatedly — a shell that "
                "execs a compiler is one process, not two.",
            },
            # `UX-389`: the capture's own identity, carried here
            # rather than left at a terminal. Six blocks that change
            # how every number under them is read - a reader looking
            # at an attribution table had no way to learn that the
            # spine never ran, so those numbers are a floor rather
            # than a measurement.
            "process_count": {
                QUANTITY: "count",
                "description": "Processes the capture traced at all. "
                "The population every per-element "
                "reduction is drawn from.",
            },
            "max_concurrency": {
                QUANTITY: "count",
                "title": "Peak processes at once",
                "description": "The peak number of traced processes "
                "alive at once. A process with no "
                "observed exit is excluded rather than "
                "assumed to run for ever — the "
                "sentence beside this says why.",
            },
            "wall_span_us": {
                QUANTITY: "duration_us",
                "description": "The window the hook was actually "
                "watching. Shorter than the build means "
                "part of it ran uninstrumented.",
            },
            "spine_policy": {
                "description": "Whether the ptrace spine ran, and over "
                "how many sandboxes. With `policy: off` "
                "every CPU figure below is the hook's "
                "alone, which is a floor.",
                "properties": {
                    "policy": {
                        INLINE: "name",
                        "description": "`off`, `on` or `auto` — what the capture was asked for.",
                    },
                    "sandboxes": {QUANTITY: "count", "description": "Sandboxes the build ran."},
                    "spine_traced": {
                        QUANTITY: "count",
                        "description": "How many of them the spine actually attached to.",
                    },
                },
            },
            "static_census": {
                "description": "Which elements could be hiding a "
                "statically-linked binary the hook can "
                "never see. Read from the project's own "
                "sources before anything runs.",
                "properties": {
                    "elements_at_risk": {
                        GROWS: "elements (subset flagged by the static census, no cap observed)",
                        "items": {"type": "string", "description": "element uid"},
                        "description": "Elements whose local sources carry an ELF executable with no PT_INTERP.",
                    },
                    "static_executables": {
                        GROWS: "static executables found under the "
                        "project's sources (no cap observed, "
                        "correlates with elements_at_risk)",
                        "items": {"type": "string", "description": "a discovered static binary's path"},
                        "description": "Every statically-linked executable the census found, across every element.",
                    },
                },
            },
            "lost_records": {
                GROWS: False,
                "maxItems": 12,
                "items": {"type": "string", "description": "A file of the capture."},
                "description": "The capture's own files that a refused write lost or cut short.",
            },
            "jobserver_refused": {
                "type": "string",
                "description": "Why the job pool that was asked for could not start; the build ran without it.",
            },
            "unreadable": {
                "description": "Rows of the capture's files left out because they were cut short or malformed.",
                "properties": {
                    "trace_lines": {QUANTITY: "count", "description": "Process records left out."},
                    "opens_blocks": {QUANTITY: "count", "description": "Blocks of opened paths cut short."},
                    "invocation_rows": {QUANTITY: "count", "description": "Sandbox rows left out."},
                    "decision_rows": {QUANTITY: "count", "description": "Jobserver decision rows left out."},
                },
            },
            "open_records_note": {
                "description": "Why a process may be missing from "
                "the peak — the caveat that "
                "belongs beside the number rather than "
                "at a terminal."
            },
            "static_binary_disclaimer": {
                "description": "What LD_PRELOAD cannot see, in the "
                "capture's own words. The census above "
                "bounds it; this says what is being "
                "bounded."
            },
            # UX-297: which shape of Plane 2 report served these
            # numbers. Not a qualifier on them - both shapes publish
            # the same aggregates - but the answer to "why is this
            # capture's report a gigabyte".
            "source": {
                "description": "Which Plane 2 report shape this run's "
                "numbers came from. `plane2/v4` is a "
                "report about one build — run-level "
                "measurements, with the per-element "
                "reductions among them; the "
                "unstamped `plane2/v1` a capture before "
                "the reductions were added also embeds "
                "every per-process record, which no "
                "published number reads.",
                "properties": {
                    "schema": {"title": "Report shape", "description": "The report's contract id."},
                    "records_embedded": {
                        "title": "Per-process records kept",
                        "description": "Whether the file still carries the per-process record list.",
                    },
                    "records": {
                        QUANTITY: "count",
                        "description": "How many records it carries; zero from `plane2/v2` on.",
                    },
                    "note": {"description": "What that means for this run, in a sentence."},
                },
            },
        },
    },
    "utilisation": {
        QUESTION: 'What did the machine cost to run this?',
        RAIL: 'investigate',
        "description": "Where the run's slot-time went, reconciled against "
        "the capacity it had. Slot-time again, not CPU "
        "time — `bga` does not measure host cores.",
        "properties": {
            # UX-220: these are the keys `_compute_utilization` actually
            # emits. Until this item they were `peak_rss_mb`, `cpu_pct`
            # and `cpu_seconds` - three names no code path has ever put
            # in this object, so UX-201's hints described a shape that
            # did not exist and every real member of it went unhinted.
            # The lesson those three carried is kept where it is live:
            # `element_join[].peak_rss_bytes` is the published
            # peak-memory field (`UX-341` retired `megabytes` and
            # `kilobytes`; the payload is in bytes).
            "cpu_accounting_available": {
                INLINE: "caveat",
                "description": "Whether the run recorded enough to account "
                "for its slot-time at all. When false every "
                "figure below is absent, not zero.",
            },
            "effective_cpus": {
                INLINE: "name",
                QUANTITY: "count",
                "title": "Capacity, one slot a core",
                "description": "The capacity this accounting divides by, in CPUs: measured, a declared CPU budget "
                "or detected host cores, as the source line says.",
            },
            "effective_cpus_source": {
                INLINE: "caveat",
                "description": "How that capacity was established — "
                "measured, declared, or assumed. An assumed "
                "capacity makes every share below assumed.",
            },
            "wall_clock_us": {QUANTITY: "duration_us", "description": "The span this accounting covers."},
            "capacity_cpu_us": {
                QUANTITY: "duration_us",
                "title": "Slot time available",
                "description": "Slot-time available across that span — "
                "wall-clock times the capacity. The "
                "denominator of the percentages below.",
            },
            "buckets": {
                # `UX-343`: the six the shares below are computed from.
                # The object said what it was; its members said nothing,
                # so they printed as raw microsecond integers beside the
                # percentages derived from them.
                QUANTITY: "duration_us",
                "description": "Slot-time split by what it was doing: "
                "useful work, idleness with nothing ready, "
                "idleness with work ready, and "
                "work thrown away by retry or rebuild.",
                "properties": {
                    "useful": {
                        QUANTITY: "duration_us",
                        "description": "Slot-time spent on work that ended up in the result.",
                    },
                    "idle_no_tasks": {
                        QUANTITY: "duration_us",
                        "description": "Slot-time with nothing ready to run. The graph's shape, not the capacity.",
                    },
                    "idle_underparallel": {
                        QUANTITY: "duration_us",
                        "description": "Slot-time with work ready, a slot free and nothing "
                        "dispatched. Not the graph's shape; whether more builders "
                        "would take it is the builders recommendation's answer.",
                    },
                    "wasted_rebuild": {
                        QUANTITY: "duration_us",
                        "description": "Slot-time rebuilding what a cache could have supplied.",
                    },
                    "wasted_retry": {
                        QUANTITY: "duration_us",
                        "description": "Slot-time on attempts that were thrown away and run again.",
                    },
                    "untracked": {
                        QUANTITY: "duration_us",
                        "description": "Slot-time no bucket claimed. A gap in the record rather than a kind of work.",
                    },
                },
            },
            "total_accounted_us": {
                QUANTITY: "duration_us",
                "description": "The buckets summed. Compared against capacity to check the accounting closes.",
            },
            "unaccounted_us": {
                INLINE: "caveat",
                QUANTITY: "duration_us",
                "description": "Slot-time no bucket claimed. Non-zero here "
                "is a gap in the record, and it weakens "
                "every share this object publishes.",
            },
            "reconciliation_error_share": {
                QUANTITY: "share",
                "description": "That gap as a share of capacity. The honesty "
                "check on this whole object: near zero "
                "means the buckets really do cover it.",
            },
            "potential_oversubscription": {
                "description": "Whether the evidence hints the run asked "
                "for more than it could get. A hint from "
                "this accounting, not the capacity verdict."
            },
            "oversubscription_evidence": {
                "description": "What that hint rests on, including the case where there was not enough "
                "to say. Full builder slots alone are no hint; high CPU use needs Plane 2's cores busy."
            },
            "max_observed_concurrency": {
                QUANTITY: "count",
                "title": "Peak tasks at once",
                "description": "The most tasks holding a builder slot at one instant; fetches, pulls and pushes are not counted.",
            },
            "cores_busy_share": {
                QUANTITY: "share",
                "title": "Cores busy",
                "description": "Measured CPU over the host's cores.",
            },
            "useful_share": {
                INLINE: "name",
                QUANTITY: "share",
                "title": "Slot time used",
                "description": "Slot-time that did work kept, as a share of capacity. Not a share of wall-clock.",
            },
            "idle_share": {
                QUANTITY: "share",
                "title": "Slot time idle",
                "description": "Slot-time with nothing to run. Bounded "
                "below by the graph's shape, so it is never "
                "entirely recoverable.",
            },
            "wasted_share": {
                QUANTITY: "share",
                "title": "Slot time wasted",
                "description": "Slot-time spent on work that was then "
                "thrown away — retries and rebuilds. This "
                "is the recoverable share.",
            },
        },
    },
}

# `UX-344`: where each lifted table went, and the question it answers
# now that it has a heading of its own.
#
# A table that was a row of `signals` inherited its namespace's rail and
# question; standing on its own it needs both. The rail is the one its
# namespace carried unless the table is plainly somewhere else - the
# ready queue is about the machine, not about which element to fix - and
# `UX-286`'s chapters place a section by its rail when the chapter table
# does not name it, so this is also what decides where each one lands.
_LIFTED_HINTS = {
    # From `structural`. The graph's shape, whatever the run did with it.
    "graph_metrics": ('investigate', 'What shape is this dependency graph?'),
    "graph_summary": ('investigate', 'What shape is this graph, in one line?'),
    "bottleneck": ('investigate', 'What does everything wait on?'),
    "parallelism": ('investigate', 'How wide can this graph run?'),
    "sensitivity": ('investigate', 'How much faster could this graph go?'),
    "deferrability": ('investigate', 'What could be built later, or not at all?'),
    "batch_opportunities": ('investigate', 'What could be built together?'),
    "consolidation_candidates": ('investigate', 'What could be merged?'),
    "serialization_point_risks": ('investigate', 'What forces this run to serialize?'),
    # From `signals`. What this run's own durations say about the graph.
    "critical_path_detail": ('act', 'Which elements are on the chain that binds?'),
    "optimization_horizon": ('act', 'What is fixing each element in turn worth?'),
    "latent_heavies": ('act', 'What is big and off the chain?'),
    "joint_saving": ('act', 'What is fixing these together worth?'),
    "cache": ('act', 'How much of this run came from the cache?'),
    "fetch_build_overlap": ('act', 'Did fetching wait for building?'),
    "wall_clock_share_us": ('prove', 'How much of the run did each task hold?'),
    "task_durations_us": ('prove', 'How long did each task run?'),
    "ready_queue": ('prove', 'How much ready work had not started?'),
    "leaf_analysis": ('investigate', 'Which elements does nothing wait on?'),
    "element_duration_distribution": ('investigate', "How are this run's element durations spread?"),
    "blast_radius_distribution": ('investigate', 'How far does a change reach?'),
    "fan_in_distribution": ('investigate', 'How are fan-ins spread across this graph?'),
}

# The element population, as one key rather than six.
#
# `UX-268` joined the six element-keyed maps into one row per element
# for the reader and `UX-289` gave that table its views - and to do it
# the page kept **its own list** of which signals were element-keyed,
# because the document did not say. Lifting the six to the top level
# would have published one population as six sections, which is the
# defect `UX-338` was filed against. So the grouping is published: these
# are one table, and the page reads which columns it has rather than
# remembering them.
#
# `zero_slack_share`, `top_blast_radius` and `blast_radius_ranked_by`
# are here for the same reason - each describes the population rather
# than any one element, and a scalar at the top level would be drawn
# into the run-identity summary beside the run id.
ELEMENT_KEYED = (
    "element_durations",
    "slack",
    "downstream_count",
    "rebuild_count",
    "unweighted_depth",
    "blast_radius",
    # `UX-681`: the blast radius's mirror, keyed the same
    # way and belonging to the same element entity.
    "fan_in",
    "criticality_probability",
)

# `UX-382`: the element entity has two shapes, and this is the key that
# joins them. The maps above are keyed by it and `element_join`'s rows
# name it in a field - conventionally the same identifier until this
# said so. `UX-216` made every element one object for the reader; this
# makes it one object for the schema, which is what lets a guard hold
# the two populations against each other.
ELEMENT_KEY = "element"

# And the rule for which shape a new attribute goes in, written beside
# the two declarations it governs rather than in a task file nobody
# reads. It is not scalar-versus-structured - ten of the join's
# eighteen fields are scalars - it is what the attribute needs to
# exist.
ELEMENT_PLACEMENT_RULE = (
    "An attribute the analysis knows from the graph and Plane 1 alone "
    "is a map under `elements`, keyed by the element uid: it is on "
    "every capture, and `additionalProperties` declares its value type "
    "once for a population of any size. An attribute that "
    "needs Plane 2 to exist is a field on an `element_join` row, which "
    "is present only where a capture supplied a Plane 2 report — there "
    "is no join with one plane. A Plane 1 value repeated on a join row "
    "is a denormalisation the join table needs to sort on; it is "
    "declared as one, held equal to the map it came from, and the "
    "resolved element record takes the map's. There are two: "
    "`blast_radius`, which is `elements.blast_radius[<uid>]"
    ".rebuild_count`, and `on_critical_path`, which is "
    "`elements.criticality_probability[<uid>].observed_critical`."
)
# `UX-565`: element-keyed like the six above, and conditional unlike
# them. Part 29 needs a store of earlier runs of this run's host class,
# which a single capture does not have - so it is kept out of
# `ELEMENT_KEYED`, whose members are the maps *every* run carries and
# whose guards read it that way.
ELEMENT_KEYED_OPTIONAL = ("duration_variability",)

ELEMENT_POPULATION = (
    ELEMENT_KEYED
    + ELEMENT_KEYED_OPTIONAL
    + (
        "zero_slack_share",
        "top_blast_radius",
        "blast_radius_ranked_by",
        # `UX-681`: and the fan-in ranking, beside the blast one it mirrors.
        "top_fan_in",
    )
)

_ELEMENTS = {
    QUESTION: 'Which element should I look at?',
    RAIL: 'act',
    PRESETS: _ELEMENT_PRESETS,
    "description": "Every element this run built or restored, with what "
    "the graph and the schedule each say about it. One "
    "row per element; the views below name the columns "
    "that answer one question.",
    "properties": {
        **{name: _SIGNALS_TABLES[name] for name in ELEMENT_KEYED + ELEMENT_KEYED_OPTIONAL if name in _SIGNALS_TABLES},
        "zero_slack_share": _SIGNALS_TABLES["zero_slack_share"],
        # `UX-344`: the two the namespace never declared. A member with
        # no node renders from `guessQuantity`'s name-sniff, which is
        # the gap `UX-343` closed everywhere else - and the census
        # caught both the moment they moved.
        # `UX-440`: and what it is *not*. The two ranked element lists
        # this document publishes answer different questions and give
        # different orders, which a reader meeting one of them has no
        # way to know. Measured: on a graph where `P` has four
        # dependents and a 1s build and `Q` has none and a 100s build,
        # this list ranks `P` above `Q` and `optimization_horizon`
        # ranks `Q` above `P`.
        "top_blast_radius": {
            GROWS: False,
            "maxItems": 5,
            "items": {"type": "string", "description": "element uid"},
            "description": "The elements whose change rebuilds the most, "
            "in that order; one that rebuilds nothing is not ranked. A ranking over the population "
            "below, so the order is the information — the "
            "records themselves are in the blast radius map. "
            "Not the order to fix things in: that is "
            "the optimization horizon, which ranks by what "
            "a fix saves rather than by what a change "
            "costs downstream. The two legitimately "
            "disagree — an element with many dependents "
            "and a short build of its own leads here and "
            "trails there.",
        },
        "blast_radius_ranked_by": {
            "description": "What the ranking above was computed from: "
            "`measured-rebuild-time` weights each "
            "rebuilt element by how long it took in this run, "
            "`element-count` counts them."
        },
        "top_fan_in": {
            GROWS: False,
            "maxItems": 5,
            "items": {"type": "string", "description": "element uid"},
            "description": "The widest fan-in, ranked by closure. "
            "Structural kinds are excluded from the "
            "ranking and never from the fan-in map — a stack "
            "depends on everything on purpose.",
        },
    },
}

# UX-847: `--plane2`'s own record of the mode - a sibling of
# `run_instance.jobserver` (UX-851's `{mode, ceiling, auth,
# project_max_jobs}`, `bga capture`'s own selection) rather than a
# rename of it: this block is what the pool *did*, measured, and is
# absent whenever `run_instance.jobserver` says the mode ran off or the
# capture predates it.
_ANALYZE_HINTS["jobserver"] = {
    QUESTION: 'Did the pool or the graph bind the wall?',
    RAIL: 'act',
    "description": "The dynamic pool's own record: "
    "tokens on offer with nothing "
    "claiming them against tokens everyone waited on, "
    "and which elements actually drew from the shared "
    "pool. Present only when this run's `--plane2` "
    "report carries a mode.",
    "properties": {
        "mode": {
            "description": "fixed or dynamic — whether the pool moved "
            "with busy cores or held its "
            "seeded token count for the whole run."
        },
        "pool_ceiling": {
            QUANTITY: "count",
            "description": "The token count the pool was seeded with (`--jobserver N`'s `N`).",
        },
        "tokens_idle_share": {
            QUANTITY: "share",
            DIRECTION: "lower_is_better",
            "description": "Share of controller ticks with cores idle "
            "and tokens still in the pool — tokens on "
            "offer that nothing took.",
        },
        "tokens_starved_share": {
            QUANTITY: "share",
            DIRECTION: "lower_is_better",
            "description": "Share of controller ticks with cores idle "
            "and the pool empty — the graph, not the "
            "pool, bound the wall at that tick.",
        },
        "pool_empty_share": {
            QUANTITY: "share",
            DIRECTION: "lower_is_better",
            "title": "Time the pool was empty",
            "description": "Share of the build in which the pool had no slot at all, neither free nor lent. "
            "Null when the pool's width was not sampled.",
        },
        "pool_opened_with": {
            QUANTITY: "count",
            "title": "Slots the pool opened with",
            "description": "The slots the pool held when the build began. Zero has several causes: as many builders "
            "as cores, a project's `max-jobs` of 1, a memory limit, or a size of 0 that was asked for.",
        },
        "pool_opening_bound": {
            "title": "What set the pool's first size",
            "description": "The limit that gave the pool its first slots: the CPUs less one for each builder, the project's "
            "own `max-jobs` less one, the memory limit of the build, or `--jobserver-seed`. Null where the capture did not say.",
        },
        "slot_time_unused_us": {
            QUANTITY: "duration_us",
            DIRECTION: "lower_is_better",
            "title": "Slot time unused",
            "description": "Time the pool's slots lay unused, added over the slots. Read from the tokens left at "
            "each controller tick, over the time that was counted; at least that where some was not. Null when the capture "
            "did not count them.",
        },
        "unused_beside_tool_us": {
            QUANTITY: "duration_us",
            DIRECTION: "lower_is_better",
            "title": "Unused beside a tool that uses the pool",
            "description": "The part of it while a make, a ninja or a wrapped linker that uses the pool ran, with no "
            "job ready for the slot. Null when the capture did not count the tokens, or a tool that was killed did "
            "not say when it ended.",
        },
        "unused_with_no_tool_us": {
            QUANTITY: "duration_us",
            DIRECTION: "lower_is_better",
            "title": "Unused with no such tool",
            "description": "The part of it while no such tool ran: configure scripts, installs, serial builds and the "
            "time between elements. Null where the one above is.",
        },
        "pool_uncounted_us": {
            QUANTITY: "duration_us",
            DIRECTION: "lower_is_better",
            "title": "Time the pool was not counted",
            "description": "Time between the controller's first and last tick with no count of the tokens left: a "
            "stopped or starved controller. The unused slot time is at least what is given; null when none was counted.",
        },
        "slot_time_unnamed_us": {
            QUANTITY: "duration_us",
            DIRECTION: "lower_is_better",
            "title": "Slot time no element accounts for",
            "description": "Slot time that left the pool and that no element's row counts: cargo and rustc keep no "
            "count, a tool that was killed or had no room to write it wrote none, and some sandboxes have no element's name. Read from the "
            "tokens left at each controller tick, so a few tenths of a second are the ticks' own error, and it is at "
            "least that where the ticks left a gap; null when the capture did not count them or a gap hides it.",
        },
        "longest_holders": {
            "description": "The elements that held the pool's slots longest, at most three; empty when none did or the "
            "capture does not say.",
            "items": {
                "properties": {
                    "element": {},
                    "slot_time_us": {
                        QUANTITY: "duration_us",
                        "description": "Time it held slots, added over the slots.",
                    },
                    "at_least": {
                        "description": "True where one of its tools wrote no figure, so this is the least it can be.",
                    },
                }
            },
        },
        "longest_waits": {
            "description": "The elements that waited longest for a slot, at most three; empty when "
            "none did or the capture does not say.",
            "items": {
                "properties": {
                    "element": {},
                    "wait_us": {
                        QUANTITY: "duration_us",
                        DIRECTION: "lower_is_better",
                        "description": "Time its makes, ninjas and wrapped tools waited, added over them.",
                    },
                    "at_least": {
                        "description": "True where one of its tools wrote no figure, so this is the least it can be.",
                    },
                }
            },
        },
        "per_element": {
            "description": "Every element Plane 1 saw, and how it met the pool.",
            "additionalProperties": {
                "properties": {
                    "joined": {
                        "description": "yes, pinned, held or "
                        "unknown kind — pinned is "
                        "BuildStream's own `-j1`, held is a wrapper "
                        "tool that kept its tokens "
                        "instead of reading the pipe, unknown kind is "
                        "neither the shim nor a wrapper "
                        "named this element; null where the file that "
                        "says so was lost or unreadable, or where the "
                        "record of a sandbox of the build names no "
                        "element and may be this one's."
                    },
                    "peak_work_concurrency": {
                        QUANTITY: "count",
                        "description": "The most work processes this "
                        "element ran at once, from Plane 2's "
                        "per-element parallelism; null when "
                        "the tracer saw none.",
                    },
                    "max_jobs": {
                        QUANTITY: "count",
                        "description": "The element's own `max-jobs`, "
                        "from the shim's decision row; null "
                        "when the shim wrote none.",
                    },
                    "verdict": {
                        "description": "drew when joined and one of its makes, ninjas or wrapped tools held a slot of "
                        "the pool, or, in a capture that counts no tool, its peak width exceeded `max-jobs`; waited, "
                        "got none when joined and one of them waited for a slot and none held any; offered, "
                        "not drawn when joined and none asked; pinned, held and unknown kind repeat `joined` and never "
                        "read drew; outside the pool when pinned or unknown kind at a peak more than one over "
                        "`max-jobs`, or joined, over `max-jobs`, and it used more CPU than the slots that no tool is "
                        "named for could give it, as far as the pool's samples tell; null when joined and nothing tells: a tool that never wrote what it "
                        "held, slots with no name that may be this element's, or no peak or no `max-jobs`.",
                    },
                    "slots_peak": {
                        QUANTITY: "count",
                        "title": "Most slots at once",
                        "description": "The most slots of the pool that one make, ninja or wrapped tool of the element "
                        "held at once, beside its own free one; at least that where a tool was not counted. Null when none asked "
                        "for a slot or the capture does not say.",
                    },
                    "slot_time_us": {
                        QUANTITY: "duration_us",
                        "title": "Slot time",
                        "description": "Time the element held slots of the pool, added over the slots: two slots for a "
                        "second are two seconds. At least that where a tool was not counted.",
                    },
                    "wait_us": {
                        QUANTITY: "duration_us",
                        DIRECTION: "lower_is_better",
                        "title": "Slot wait",
                        "description": "Time the element's makes and ninjas waited for a slot of the pool with a job "
                        "ready, and its wrapped tools for theirs, added over them; at least that where "
                        "a tool was not counted or its wait is not known. Null when none asked for one or the capture does not say.",
                    },
                    "waits_unread": {
                        QUANTITY: "count",
                        DIRECTION: "lower_is_better",
                        "title": "Tools whose wait is not known",
                        "description": "Tools that wrote what they held and not how long they waited: a make with a "
                        "`-jN` of its own, which its relay speaks for, is one.",
                    },
                    "clients_unread": {
                        QUANTITY: "count",
                        DIRECTION: "lower_is_better",
                        "title": "Tools not counted",
                        "description": "Makes, ninjas and wrapped tools that used the pool and never wrote what they "
                        "held (killed, or no room on the disk): their time is in none of these figures.",
                    },
                    "lone_makes": {
                        QUANTITY: "count",
                        DIRECTION: "lower_is_better",
                        "title": "Makes that lost the pool",
                        "description": "Makes that found their pool gone and ran one job at a time; null or 0 when "
                        "none did.",
                    },
                    "admission_wait_us": {
                        QUANTITY: "duration_us",
                        DIRECTION: "lower_is_better",
                        "description": "Time the shim blocked this element on an admission "
                        "token before its sandbox started; the admission "
                        "token is the element's own slot, not a draw. Null "
                        "when no wait was recorded; only a capture from "
                        "before the mode was removed has one.",
                    },
                    "tokens_held_p50": {
                        QUANTITY: "count",
                        "description": "Median tokens a wrapper tool "
                        "held at once, for this "
                        "element — from the wrapper's own "
                        "acquire rows, joined to this "
                        "element by the pid that "
                        "acquired them; null when the "
                        "element ran no wrapped tool.",
                    },
                    "tokens_held_max": {
                        QUANTITY: "count",
                        "description": "The most tokens a wrapper "
                        "tool held at once, for this "
                        "element — the same join as "
                        "the median tokens held; null when "
                        "the element ran no wrapped "
                        "tool.",
                    },
                    # `UX-892`: the two scalars above cannot tell "four
                    # tokens for two seconds of a ninety-second
                    # element" from "four tokens throughout". The
                    # wrapper stamped every row and the reducer threw
                    # the stamp away.
                    "tokens_held_series": {
                        "description": "This element's held width over "
                        "time, as time and tokens "
                        "steps: an acquire opens an "
                        "interval and a release closes "
                        "one, so a point is the total "
                        "held after that event, not a "
                        "sample. Absent when the "
                        "element ran no wrapped tool."
                    },
                    "tokens_series_coverage": {
                        QUANTITY: "share",
                        "description": "The share of this element's "
                        "token-holding tools that wrote "
                        "the rows the series is built "
                        "from. A real `make` reads the "
                        "pipe itself and logs nothing, "
                        "so below 1.0 the series is the "
                        "wrapped share and not the "
                        "element. Null where the tools "
                        "are unknown.",
                    },
                    "tokens_series_open": {
                        QUANTITY: "count",
                        "description": "Intervals no release ever "
                        "closed — a wrapper killed "
                        "before its trap. "
                        "Closed at the element's span "
                        "end and counted here rather "
                        "than left running.",
                    },
                    "tokens_series_truncated": {
                        "description": "Whether the series hit its "
                        "per-element cap. The raw rows "
                        "stay in the ledger either "
                        "way."
                    },
                }
            },
        },
    },
}

_RENAMED = {"metrics": "graph_metrics", "summary": "graph_summary"}

_ANALYZE_HINTS["elements"] = _ELEMENTS
for _table, _node in list(_STRUCTURAL_TABLES.items()) + list(_SIGNALS_TABLES.items()):
    _key = _RENAMED.get(_table, _table)
    if _key in ELEMENT_POPULATION:
        continue
    # `KeyError` rather than a default: a table added to either block
    # with no question and no rail would land in `UX-286`'s "Everything
    # else", and the guard that asserts that chapter is empty would name
    # the page rather than the contract.
    _rail, _question = _LIFTED_HINTS[_key]
    _ANALYZE_HINTS[_key] = {QUESTION: _question, RAIL: _rail, **_node}

# UX-643: which reader each section serves, as one table.
#
# A map rather than a `READERS:` beside each node, for the reason
# `findings.FINDING_READERS` is one: the assignment is a claim about the
# whole set - "who is left with nothing to read" - and eleven call sites
# each naming their own reader is eleven places for that answer to hide.
#
# **Derived, not judged.** A section is declared for a reader exactly
# when `provenance._CLAIMS` cites a path into it for a finding
# `findings.FINDING_READERS` gives that reader. `bga/findings.py` is the
# authority for both halves and nothing here re-decides either;
# `test_a_reader_role_demotes.py` recomputes the join and holds this
# table equal to it, so a finding that changes reader reddens rather
# than leaving a stale role on the page.
#
# Every other section carries no role. That is the map being incomplete
# rather than a judgement that they serve nobody: an undeclared section
# stays folded under every role and reachable under all of them, which
# is what it does today.
_SECTION_READERS = {
    # `UX-896` adds R5: `cache-capacity` cites `cache.capacity.*`, and
    # how large an agent's cache has to be is a fleet question.
    "cache": ("R2", "R4", "R5"),
    "capacity_recommendation": ("R5",),
    "confidence": ("R1", "R4"),
    "elements": ("R3",),
    "floors": ("R1", "R3", "R4"),
    "headline": ("R1",),
    "joint_saving": ("R1",),
    "latent_heavies": ("R2",),
    "optimization_horizon": ("R1",),
    "resource_blast": ("R2",),
    "utilization_envelope": ("R5",),
    # `UX-1327`: `junction-cache-gap` cites `by_junction.rows`.
    "by_junction": ("R3",),
    "violations": ("R1",),
}
for _key, _roles in _SECTION_READERS.items():
    _ANALYZE_HINTS[_key][READERS_SERVED] = list(_roles)

# `UX-404`: the seven figures a compared run states about itself.
#
# `baseline`, `candidate` and `deltas` publish the same members
# `floors` does, and `compare/v2` declared none of them - so
# `efficiency_score`, `occupancy_share`, `lb`, `t_c`,
# `t_infinity_observed` and `certified_headroom` reached a reader of a
# comparison with no unit, while the identical numbers in `analyze/v4`
# were fully declared. Read off the analyze hints rather than restated,
# because two copies of a unit is how `UX-341` got two units for one
# number.
_COMPARED_SIDE = {
    key: _ANALYZE_HINTS["floors"]["properties"][key]
    for key in ("t_infinity_observed", "lb", "certified_headroom", "t_c", "efficiency_score", "occupancy_share")
}
_COMPARED_SIDE["total_duration_us"] = {
    QUANTITY: "duration_us",
    "description": "This run's wall-clock makespan — the figure every floor beside it is judged against.",
}

#: How sure the verdict is, on each side. A fraction of 1, like every
#: other bounded fraction the tool publishes (`UX-341`).
_CONFIDENCE = {
    QUANTITY: "share",
    "description": "How much of this run the comparison could see — the "
    "share of its elements that carry what the verdict is "
    "computed from. A verdict over a partly-read run is "
    "still a verdict, and says how partly.",
}


_COMPARE_HINTS = {
    "total_duration_delta_share": {
        QUANTITY: "share",
        DIRECTION: "lower_is_better",
        "description": "The wall-clock change as a share of the baseline's wall-clock. Negative is faster.",
    },
    # `UX-610`: the same shape `analyze/v5` publishes a claim's chain
    # in, so a consumer that learned to read one has learned to read
    # this. Its own description, because these paths walk `compare/v2`
    # and not a run's own analysis.
    "verdict_provenance": dict(
        _PROVENANCE,
        description="Why this run was called what it was called: the "
        "published fields the verdict was read from, the "
        "rule that fired, and its threshold. Every path "
        "walks this document, so a gatekeeper defending a "
        "red gate follows them into the payload already in "
        "front of them. `null` on a refusal — "
        "not comparable states its own reason and no "
        "band arithmetic ran behind it.",
    ),
    "reused": {
        "description": "Elements that an action cache answered in one run and not in the other: set aside, and "
        "what that can have saved each run. Absent where there are none.",
        "properties": {
            "elements": {
                "description": "Each such element, and which run took more stored output: `candidate` or `baseline`."
            },
            "partly": {
                "description": "Elements that ran a part of their commands in both runs, and which run took the more stored output. "
                "They stay among the compared elements. Absent where there are none."
            },
            "baseline_us": {QUANTITY: "duration_us", "description": "The summed time of `elements` in the baseline."},
            "candidate_us": {QUANTITY: "duration_us", "description": "The summed time of `elements` in the candidate."},
            "baseline_saved_us": {
                QUANTITY: "duration_us",
                "description": "The most that stored output can have saved the baseline: the time of those elements in the other run.",
            },
            "candidate_saved_us": {
                QUANTITY: "duration_us",
                "description": "The most that stored output can have saved the candidate, read the same way.",
            },
            "read_baseline_us": {
                QUANTITY: "duration_us",
                "description": "The baseline's total that the verdict cites: with all that stored output can have saved it for `regressed`, as measured otherwise.",
            },
            "read_total_us": {
                QUANTITY: "duration_us",
                "description": "The candidate's total that the verdict cites: with all that stored output can have saved it for `improved`, as measured "
                "otherwise. A gate fails only what is a slowdown with that saving added to the baseline's.",
            },
            "read_delta_us": {
                QUANTITY: "duration_us",
                "description": "How much longer the candidate took, between the two totals that the verdict cites.",
            },
            "read_delta_share": {
                QUANTITY: "share",
                "description": "That difference over the baseline's total that the verdict cites.",
            },
        },
    },
    "reused_alone": {
        "description": "Elements that only one run timed and that it took stored output for, whole or in part. What building them "
        "takes was not measured, so it is in no total and no gate judges it. One that the "
        "candidate's graph still has and that it did not need to build is left out. Absent where there are none.",
        "properties": {
            "elements": {
                "description": "Each such element none of whose commands ran, and the run that has it: `candidate` or `baseline`."
            },
            "partly": {
                "description": "Those that ran a part of their commands, and the run that has them. Absent where there are none."
            },
            "baseline_us": {QUANTITY: "duration_us", "description": "The summed time of those that the baseline has."},
            "candidate_us": {
                QUANTITY: "duration_us",
                "description": "The summed time of those that the candidate has.",
            },
        },
    },
    "baseline_band_sources": {
        "description": "The builds the band was drawn from: `run` names it, beside its run identity.",
        "items": {
            "type": "object",
            "properties": {
                "duration_us": {QUANTITY: "duration_us", "description": "The wall clock it put into the band."}
            },
        },
    },
    "element_history": {
        "description": "The build judged by the time of each element it built against that element's own earlier times, with "
        "`--elements-from-class`. Absent without it.",
        "properties": {
            "verdict_kind": {"description": "The verdict over all judged elements; `null` where it was not judged."},
            "judged_by": {
                "description": "The time that the verdict and the figures beside it are of: `cpu`, the elements' CPU time, or "
                "`clock`, their time in build tasks. `null` where it was not judged."
            },
            "cpu_withheld": {
                "description": "Why the clock judged: `no-cpu`, this build has no CPU times; `few-cpu-builds`, too few earlier "
                "ones have; `few-cpu-elements`; or `little-cpu`, those with CPU times took under half of the time. Else `null`."
            },
            "cpu_builds_n": {
                QUANTITY: "count",
                "description": "Earlier builds with CPU times that were measured as this build's were; `null` where not counted.",
            },
            "by_clock": {
                "description": "What the clock says beside a verdict by CPU time. No gate reads it; `null` where the clock judged.",
                "properties": {
                    "ratio": {
                        QUANTITY: "ratio",
                        "description": "The elements' summed time over what their history predicts.",
                    },
                    "limit": {
                        QUANTITY: "ratio",
                        "description": "The ratio over which the gate fails where the clock judges.",
                    },
                    "host_ratio": {QUANTITY: "ratio", "description": "The machine's speed, by the clock."},
                    "slowest_host_ratio": {
                        QUANTITY: "ratio",
                        "description": "The slowest earlier build's, by the clock.",
                    },
                    "elements": {
                        "description": "The elements far over their usual time by the clock, without what their queue for a CPU "
                        "added: they waited or had fewer cores, or used more CPU too. Keyed as the judged ones are.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "queue_us": {
                                    QUANTITY: "duration_us",
                                    "description": "How much of its time its queue for a CPU added over the usual; `null` where "
                                    "the captures do not say, and it may then have been built beside more others.",
                                },
                            },
                        },
                    },
                },
            },
            "withheld": {
                "description": "Why it was not judged: `few-builds`, `few-elements` or `unreadable`; else `null`."
            },
            "builds": {"description": "The earlier builds the times are from, newest first."},
            "builds_n": {QUANTITY: "count", "description": "How many earlier builds were read."},
            "builds_required": {QUANTITY: "count", "description": "How many earlier builds it takes to judge."},
            "builds_left_out": {
                QUANTITY: "count",
                "description": "Builds of the class not read: other settings, other stored output, or no readable trace.",
            },
            "built_n": {QUANTITY: "count", "description": "Elements that took 2 s or more here."},
            "judged_n": {
                QUANTITY: "count",
                "description": "Those of them that an earlier build built; with `few-elements`, that usually took 2 s or more.",
            },
            "judged_required": {QUANTITY: "count", "description": "How many of them it takes to judge."},
            "judged_share": {QUANTITY: "share", "description": "Their share of the clock time of all of those."},
            "host_ratio": {
                QUANTITY: "ratio",
                "description": "The machine's speed: the median element's time over its usual one, taken out before judging.",
            },
            "slowest_host_ratio": {QUANTITY: "ratio", "description": "The slowest earlier build's, read the same way."},
            "ratio": {
                QUANTITY: "ratio",
                "description": "Their summed time over what their history predicts on this machine.",
            },
            "limit": {QUANTITY: "ratio", "description": "The ratio over which the gate fails."},
            "beyond_us": {
                QUANTITY: "duration_us",
                "description": "Their summed time less what their history predicts.",
            },
            "total_withheld": {
                "description": "Why the total is not judged beside them: `few-alike`, fewer than four earlier builds of the "
                "same elements on this kind of machine, the baseline among them, or `other-host`; else `null`."
            },
            "total_alike_n": {
                QUANTITY: "count",
                "description": "With `few-alike`: how many earlier builds of the same elements there are, the baseline among them.",
            },
            "elements": {
                "description": "Each judged element, by the time it added; the time is the one that judged.",
                "items": {
                    "type": "object",
                    "properties": {
                        "candidate_us": {QUANTITY: "duration_us", "description": "The time it took in this build."},
                        "usual_us": {
                            QUANTITY: "duration_us",
                            "description": "Its usual time on this machine; 2 s where it was less.",
                        },
                        "ratio": {
                            QUANTITY: "ratio",
                            "description": "Its time in this build over its usual time.",
                        },
                        "programs": {
                            "description": "Of an element that the comment names by its CPU time: the programs that hold half of "
                            "what it added, or the first three; `null` where the captures do not say. Absent of the others.",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "binary": {
                                        "description": "The program, all its processes in the element together."
                                    },
                                    "candidate_us": {
                                        QUANTITY: "duration_us",
                                        "description": "Its CPU time in this build.",
                                    },
                                    "usual_us": {
                                        QUANTITY: "duration_us",
                                        "description": "Its usual CPU time on this machine; 0 where it did not run before.",
                                    },
                                    "runs_n": {QUANTITY: "count", "description": "How many processes ran it."},
                                    "usual_runs_n": {QUANTITY: "count", "description": "How many usually do."},
                                },
                            },
                        },
                        "builds_n": {QUANTITY: "count", "description": "Earlier builds that built it."},
                        "stands_out": {
                            "description": "True where it is far over its usual time and over each earlier one. No gate reads it."
                        },
                    },
                },
            },
        },
    },
    "shift_discount": {
        "description": "What was taken out of the total as the machine's part before the verdict, or why nothing was.",
        "properties": {
            "mode": {"description": "`proven`, `always` or `never`: the switch, `proven` when it was not passed."},
            "judges_gate": {
                "description": "True when the regression gate reads the total as the verdict does: the switch was "
                "passed, or `same-key` elements measured the machine."
            },
            "basis": {
                "description": "What the ratio is over: `same-key` elements, `all-elements`, or `other-host` where the "
                "machines differ. `null` when nothing was taken out."
            },
            "ratio": {
                QUANTITY: "ratio",
                "description": "Candidate over baseline that the total was read against; over `same-key` elements, their summed "
                "time over their summed baseline. `null` when nothing was taken out.",
            },
            "ratio_low": {
                QUANTITY: "ratio",
                "description": "The low end of what a `same-key` `ratio` can be: it less three standard errors, from the "
                "scatter of the elements and the rounding of whole-second times. `null` for any other basis.",
            },
            "ratio_high": {
                QUANTITY: "ratio",
                "description": "The high end of the same range. A direction is claimed only where both ends give it.",
            },
            "withheld": {
                "description": "Why nothing was taken out: `asked-never`, `few-same-key`, `nothing-rekeyed`, "
                "`settings-moved`, `settings-unknown`, `machine-still`, `few-timed` or `no-shared-shift` (under `always`); `null` when "
                "something was."
            },
            "rekeyed": {
                "description": "The timed elements whose cache key moved, judged by themselves against `same-key` elements. "
                "`null` where those cannot measure the machine, or none was re-keyed.",
                "properties": {
                    "n": {QUANTITY: "count", "description": "How many timed elements have a new cache key."},
                    "ratio": {
                        QUANTITY: "ratio",
                        "description": "Their summed candidate time over what the same-key elements predict for it.",
                    },
                    "ratio_low": {QUANTITY: "ratio", "description": "The low end of what noise leaves that ratio."},
                    "ratio_high": {QUANTITY: "ratio", "description": "The high end of the same range."},
                    "beyond_us": {
                        QUANTITY: "duration_us",
                        "description": "Their summed time beyond that prediction, negative where they ran faster.",
                    },
                    "wall_us": {
                        QUANTITY: "duration_us",
                        "description": "How much longer those elements made the build: the recorded schedule, its order and its delays kept, with them at the other run's time; "
                        "0 where they held nothing up, `null` where `moved` is.",
                    },
                    "moved": {"description": "`slower` or `faster` where the range is clear of x1.0, else `null`."},
                    "settles": {
                        "description": "True on one host class where `moved` is named. The verdict and the gate then take its direction "
                        "where the same-key elements' range leaves theirs open and what they did to the build is half of what the total moved or more."
                    },
                },
            },
            "same_key_ratio": {
                QUANTITY: "ratio",
                "description": "The median over timed elements with the same cache key in both runs; `null` under five.",
            },
            "same_key_min": {
                QUANTITY: "ratio",
                "description": "The smallest candidate over baseline among the same-key elements; `null` under five.",
            },
            "same_key_max": {
                QUANTITY: "ratio",
                "description": "The largest candidate over baseline among the same-key elements.",
            },
            "same_key_n": {QUANTITY: "count", "description": "How many timed elements kept their cache key."},
            "timed_n": {QUANTITY: "count", "description": "Elements in both runs with a baseline of 1 s or more."},
        },
    },
    # UX-221: which elements the run's verdict is actually about.
    "element_deltas": {
        QUESTION: 'Which elements caused this?',
        RAIL: 'act',
        "description": "Every element in either run, with its duration on "
        "each side and the signed change. Ranked by what "
        "moved most. These deltas are **not banded** — "
        "judging one element against a set of runs is a "
        "question this does not answer, so a row states "
        "its change and the run's verdict and no more.",
        "properties": {
            "ranked_by": {
                "description": "What the ordering means, so a consumer "
                "does not re-sort by something else and "
                "call it the same ranking."
            },
            "banded": {
                "description": "Always false, and published rather than "
                "left implicit: no per-element noise band "
                "exists, so no row's verdict rests on one."
            },
            "median_ratio": {
                QUANTITY: "ratio",
                "description": "The median of candidate over baseline across elements in both runs "
                "with a baseline of 1 s or more: the uniform drift a slower or faster host gives every "
                "element. `null` under 5 such elements, where a median is one element or a mean.",
            },
            "median_ratio_n": {QUANTITY: "count", "description": "How many elements the median ratio is over."},
            "even_shift_ratio": {
                QUANTITY: "ratio",
                "description": "The same median over the slowest elements that together hold nine tenths of the time, "
                "where nearly all of them moved one way. `null` where they did not, or where fewer than ten "
                "elements of 1 s or more are in both runs.",
            },
            "even_shift_n": {QUANTITY: "count", "description": "How many elements hold those nine tenths."},
            "counts": {
                # `UX-404`: five counts, none of them declared.
                "additionalProperties": {QUANTITY: "count"},
                "description": "How many elements grew, shrank, stayed "
                "put, appeared and disappeared, and where there are any, how many one run did not "
                "build or reused — the shape "
                "of the change before any single row.",
            },
            "rows": {
                COLUMNS: [
                    {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                    # `UX-1188`: the first quantity is the table's opening Top-N - the culprits.
                    {
                        "key": "delta_us",
                        "title": "Change",
                        "quantity": "duration_us",
                        "sortable": True,
                        "description": "Candidate minus baseline. Absent, "
                        "not zero, where an element is in "
                        "only one of the runs.",
                    },
                    {"key": "baseline_us", "title": "Before", "quantity": "duration_us", "sortable": True},
                    {"key": "candidate_us", "title": "After", "quantity": "duration_us", "sortable": True},
                    {"key": "presence", "title": "In", "sortable": True},
                    {"key": "verdict_kind", "title": "Verdict", "sortable": True},
                ],
                DIRECTION: "lower_is_better",
                "items": {
                    "properties": {
                        "baseline_us": {
                            QUANTITY: "duration_us",
                            "description": "What this element cost in the "
                            "baseline run. Absent if it was "
                            "not built there.",
                        },
                        "candidate_us": {
                            QUANTITY: "duration_us",
                            "description": "What it cost in the candidate run. Absent if it was not built there.",
                        },
                        "delta_us": {
                            QUANTITY: "duration_us",
                            "description": "Candidate minus baseline, so "
                            "negative is faster. Absent "
                            "rather than zero when there is "
                            "nothing to subtract.",
                        },
                        "residual_us": {
                            QUANTITY: "duration_us",
                            "description": "Candidate minus the median ratio times baseline: "
                            "what this element moved beyond the run's uniform drift. Absent "
                            "where the element is in one run only or no median ratio was taken.",
                        },
                        "presence": {
                            "enum": [
                                "both",
                                "appeared",
                                "disappeared",
                                "not_built_in_candidate",
                                "not_built_in_baseline",
                                "reused",
                            ],
                            "description": "Whether both runs built this "
                            "element. `appeared` and `disappeared` where only one run's graph has it; "
                            "`not_built_in_*` where both have it and that run did not build it, in most runs because "
                            "its cache had it; `reused` where one took stored output for it. An element in one run "
                            "only has no delta at all — "
                            "reading it as a change from "
                            "zero would make a removed "
                            "element the run's biggest "
                            "improvement.",
                        },
                        "verdict_kind": {
                            "enum": list(VERDICT_KINDS),
                            MARKERS: VERDICT_MARKERS,
                            "description": "The same closed vocabulary the "
                            "run verdict uses. "
                            "Not comparable where there "
                            "is no delta; the run's own "
                            "kind where the run came out "
                            "inside its observed range, so "
                            "noise is never coloured as a "
                            "regression.",
                        },
                    },
                },
            },
        },
    },
    "baseline": {"properties": _COMPARED_SIDE},
    "candidate": {"properties": _COMPARED_SIDE},
    "baseline_confidence": _CONFIDENCE,
    "candidate_confidence": _CONFIDENCE,
    "findings_diff": {
        "description": "The candidate's findings against the baseline's, by finding id: "
        "new in the candidate, persisting in both, resolved since the baseline.",
        "properties": {
            "new": {"description": "Findings the candidate has and the baseline did not have."},
            "resolved": {"description": "Findings the baseline had and the candidate does not."},
            "persisting": {
                "description": "Findings both runs have, each with its age in snapshots.",
                "items": {
                    "properties": {
                        "age": {
                            QUANTITY: "count",
                            "description": "Consecutive snapshots ending at the candidate that hold "
                            "this finding: 2 is the baseline and the candidate; each earlier "
                            "published analysis holding it adds one.",
                        },
                        "age_exact": {
                            "description": "False when the walk stopped on a run with no usable "
                            "published analysis, so `age` is a floor: at least that many.",
                        },
                    },
                },
            },
            "not_compared": {
                "description": "Findings on one side only that are neither new nor resolved, "
                "because the two runs recorded different planes.",
            },
            "not_compared_reason": {
                "description": "Why some findings were not compared, as one clause the page shows; null when all were.",
            },
        },
    },
    "cache_churn": {
        "properties": {
            "comparable_elements": {
                QUANTITY: "count",
                "description": "Elements present in both runs with a cache "
                "key on each side — the population every "
                "count below is out of.",
            },
            "unchanged_keys": {QUANTITY: "count", "description": "Of those, the ones whose cache key did not move."},
            "changed_keys": {QUANTITY: "count", "description": "Of those, the ones whose cache key did."},
            "rebuilt_in_both_count": {QUANTITY: "count", "description": "Elements that rebuilt in both runs."},
            "rebuilt_in_both_us": {
                QUANTITY: "duration_us",
                "description": "What those rebuilds cost, summed over the candidate run.",
            },
            "churned_count": {
                QUANTITY: "count",
                "description": "Elements that rebuilt in both runs with an "
                "unchanged key — work the cache should have "
                "served.",
            },
            "wasted_rebuild_us": {
                QUANTITY: "duration_us",
                "description": "What that churn cost. The number this block exists to put a figure on.",
            },
        },
    },
    "edge_diff": {
        "description": "The declared graph's edit between the two runs, keyed on "
        "(predecessor, successor): edges removed, added, and kept with a different dependency type "
        "(`unknown` where a graph recorded none). `null` when either run carries no declared edges.",
        "properties": {
            "baseline_edge_count": {QUANTITY: "count", "description": "Declared edges in the baseline's graph."},
            "candidate_edge_count": {QUANTITY: "count", "description": "Declared edges in the candidate's graph."},
        },
    },
    "element_diff": {
        "properties": {
            "baseline_element_count": {
                QUANTITY: "count",
                "description": "Elements the baseline run had, so a change in "
                "the count reads beside the two lists above.",
            },
            "candidate_element_count": {
                QUANTITY: "count",
                "description": "Elements the candidate run had, against which the appeared and removed lists balance.",
            },
            "baseline_path_us": {
                QUANTITY: "duration_us",
                "description": "The baseline's critical path, the duration the candidate's is judged against.",
            },
            "candidate_path_us": {
                QUANTITY: "duration_us",
                "description": "The candidate's, so a path that moved is readable beside the elements that moved it.",
            },
        },
        QUESTION: 'What did this change add or remove?',
        RAIL: 'investigate',
        "description": "The elements this change introduced, removed, or "
        "moved onto the critical path. Complements "
        "the element deltas, which cover the elements both "
        "runs share.",
    },
    # Every delta in this object is a *change*, and for every metric bga
    # compares, smaller is the improvement - duration, contention,
    # serialization. A viewer colours the sign from this without knowing
    # which metric it has.
    "deltas": {
        DIRECTION: "lower_is_better",
        # UX-201: and each member says what it *is*. Before this, a
        # hinted section still formatted its own members by name.
        "properties": {
            "total_duration_us": {
                QUANTITY: "duration_us",
                "description": "Change in wall-clock, candidate minus baseline. Negative is faster.",
            },
            "contention_us": {
                QUANTITY: "duration_us",
                "description": "Change in time lost waiting for a busy resource.",
            },
            "serialization_us": {
                QUANTITY: "duration_us",
                "description": "Change in time independent work spent running one after another.",
            },
            "efficiency_share": {
                QUANTITY: "share",
                "description": "Change in makespan against the certified "
                "floor. Each run is measured against its "
                "own floor, so this compares two ratios "
                "and not two durations.",
            },
            "inefficiency_ratio": {
                QUANTITY: "ratio",
                "description": "Change in the gate's ratio — the figure `--fail-on` thresholds are read against.",
            },
            # `UX-404`: the six that came across from the sides and had
            # no declaration on either. A delta is in the unit of the
            # thing it is a delta of.
            **_COMPARED_SIDE,
        },
    },
    "attribution_deltas": {
        DIRECTION: "lower_is_better",
        # UX-341: declared, and in one unit per dimension. These six
        # were the last numbers in this document with no declaration at
        # all, and three of them were 0..100 while every other bounded
        # fraction the tool publishes is 0..1.
        "additionalProperties": {
            "properties": {
                "baseline_us": {QUANTITY: "duration_us", "description": "What this category cost in the baseline run."},
                "candidate_us": {QUANTITY: "duration_us", "description": "What it cost in the candidate run."},
                "delta_us": {
                    QUANTITY: "duration_us",
                    DIRECTION: "lower_is_better",
                    "description": "Candidate minus baseline, in absolute time — negative is faster.",
                },
                "baseline_share": {
                    QUANTITY: "share",
                    "description": "That baseline cost as a share of the baseline run's own total.",
                },
                "candidate_share": {
                    QUANTITY: "share",
                    "description": "And as a share of the candidate run's own total, which is a different total.",
                },
                "delta_share": {
                    QUANTITY: "share",
                    DIRECTION: "lower_is_better",
                    "description": "The change in that share. A category can "
                    "grow in absolute time and shrink here, "
                    "which is why both are published.",
                },
            }
        },
    },
    "mismatches": {
        COLUMNS: [
            {"key": "field", "title": "Field", "sortable": True},
            {"key": "baseline", "title": "Baseline", "sortable": False},
            {"key": "candidate", "title": "Candidate", "sortable": False},
        ],
    },
    "verdict_kind": {
        # UX-214: the closed set, published. `UX-201` promised external
        # consumers an enum and delivered a Python constant plus a map
        # in the viewer - the two places inside this repository. A
        # consumer reading the schema saw `["string", "null"]` and no
        # vocabulary at all.
        "enum": list(VERDICT_KINDS) + [None],
        "description": "The verdict as a value rather than a sentence, so a "
        "consumer styles from it and a reworded sentence is "
        "not a rendering change.",
    },
}

_BLAST_HINTS = {
    **_BLAST_COUNTS,
    "by_element_kind": {"additionalProperties": {QUANTITY: "count"}},
    "measured_elements": {
        QUANTITY: "count",
        "description": "How many of the affected elements have a recorded "
        "duration. The rest are counted, never estimated.",
    },
    # UX-206: the closure as a hierarchy rather than a flat list. The
    # depth is what an indented tree needs, and deriving it in the
    # viewer would be a graph walk in JavaScript - a second analysis.
    "blast_tree": {
        COLUMNS: [
            {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
            {
                "key": "depth",
                "title": "Depth",
                "quantity": "count",
                "sortable": True,
                "description": "Hops from the direct consumers. Breadth-first, "
                "so an element reachable by two paths is listed "
                "at the shorter one.",
            },
            {"key": "element_kind", "title": "Kind", "sortable": True},
            {"key": "measured_us", "title": "Measured", "quantity": "duration_us", "sortable": True},
        ],
        "items": {
            "properties": {
                "depth": {
                    QUANTITY: "count",
                    "description": "Rebuilt elements from a direct one to this row, fewest first.",
                },
                "measured_us": {
                    QUANTITY: "duration_us",
                    "description": "This element's own recorded duration, not its subtree's.",
                },
            },
        },
    },
}

_STORE_REQUIRED = {
    "project": "string",
    "snapshots": "array",
    "count": "integer",
    # `UX-528`: an addition, not a rename - `additionalProperties: true`
    # is why adding a key does not bump a contract (fixing guide §3.7).
    "shown": "integer",
    "total_bytes": "integer",
}

_STORE_AGGREGATE_REQUIRED = {
    "project": "string",
    "snapshots": "integer",
    "measured": "integer",
    "excluded": "object",
    "contract_composition": "object",
    "host_classes": "array",
    "store_bytes": "object",
    # `""` rather than `"object"`: both are genuinely absent as `null`
    # - no blend was asked for, nothing was refused - and `_document`
    # already makes every declared type nullable, so spelling it here
    # would nest the union.
    "blended": "object",
    "refusal": "object",
}


# UX-234: one distribution's shape. Declared once and referenced from
# every figure, because a reader who has learned `duration_us` has
# learned `cache_hit_rate` too.
def _store_distribution(quantity):
    """One distribution's shape, in the unit of the figure it is over.

    `UX-404`: this object appeared five times per class and five more
    on the blend, and every leaf inside it - `min`, `median`, `p95`,
    `max`, `mad` - reached a reader with no unit at all. There was
    nowhere to say what they were: the unit belongs to the *figure*
    (`duration_us`, `snapshot_bytes`, ...) and the shape is shared, so
    one constant could not carry it. Taking the figure's quantity as an
    argument is what lets the shared shape stay shared.

    `samples` is a count in every one of them, and `mad` is in the same
    unit as the figure - a median absolute deviation of microseconds is
    microseconds.
    """
    return {
        **_DISTRIBUTION,
        "properties": {
            "samples": {
                QUANTITY: "count",
                "description": "Finished runs this distribution was computed from, after exclusions.",
            },
            "min": {
                QUANTITY: quantity,
                "description": "The lowest figure any of those runs "
                "recorded — a value a build really "
                "took, not a fitted bound.",
            },
            "median": {
                QUANTITY: quantity,
                "description": "The middle figure: half the runs came "
                "in under it. The number to quote when "
                "one number is wanted.",
            },
            "p95": {
                QUANTITY: quantity,
                "description": "Nearest-rank 95th percentile — the "
                "value at index ceil(0.95*n)-1 of the "
                "sorted samples, so it is a figure a "
                "build actually took.",
            },
            "max": {
                QUANTITY: quantity,
                "description": "The worst figure recorded. Read with "
                "`samples`: one bad run in three is a "
                "different claim from one in thirty.",
            },
            "mad": {
                QUANTITY: quantity,
                "description": "Median absolute deviation, unscaled — "
                "the robust spread, in the same unit "
                "as the figure itself.",
            },
        },
    }


_DISTRIBUTION = {
    # UX-303: and this *is* a distribution, so it draws as one. The
    # hint names where the sample count lives, which is what lets the
    # density strip read this shape and `analyze/v2`'s (which counts in
    # `n`) with one control.
    DISTRIBUTION: "samples",
    "description": "A distribution over finished runs: `samples` (the "
    "count it was computed from), `min`, `median`, "
    "`p95`, `max` and `mad` (median absolute deviation, "
    "unscaled — the robust spread the band is "
    "built on, without its 1.4826 scaling or its k). "
    "Percentiles are nearest-rank — the value at index "
    "ceil(p*n)-1 of the sorted samples — so every figure "
    "is one a build actually took rather than a point "
    "between two of them. `null` below the sample floor; "
    "incomplete captures are excluded and counted in "
    "`excluded`. The description lives here rather than "
    "on each leaf because this object appears eight "
    "times, and eight copies of one paragraph is weight "
    "the export pays for nothing.",
}

_STORE_AGGREGATE_HINTS = {
    "project": {"description": "The project whose store this describes."},
    "snapshots": {QUANTITY: "count", "description": "Snapshots on disk, finished or not."},
    "measured": {
        QUANTITY: "count",
        "description": "Of those, the ones that finished and recorded a "
        "duration — the only ones any distribution here is "
        "computed from.",
    },
    "excluded": {
        "description": "What was left out and why, counted by reason. "
        "Published rather than dropped: \"we had nine "
        "runs\" and \"we had nine and threw two away\" "
        "are different claims.",
        "properties": {
            "count": {QUANTITY: "count", "description": "Snapshots excluded from every distribution."},
            "by_reason": {"description": "How many were excluded for each distinct reason."},
        },
    },
    "contract_composition": {
        QUESTION: 'Were these runs written under the same definitions?',
        "description": "Which contract sets the aggregated runs were "
        "produced under. A store can hold runs "
        "from several builds of `bga`, and \"we "
        "aggregated thirty runs\" and \"we aggregated "
        "thirty runs written under two different "
        "definitions of the fields\" are different "
        "claims. What decides comparability is movement "
        "in the contracts this document *reads*, never "
        "the package version.",
        "properties": {
            "sets": {"description": "Each distinct contract set found, with how many runs carry it, commonest first."},
            "unstamped_runs": {
                QUANTITY: "count",
                "description": "Runs whose producer recorded no "
                "contracts — every artifact predating "
                "that. An explicit unknown, never "
                "read as agreement.",
            },
            "reads": {
                "description": "The contracts this document "
                "itself reads. A set that moved "
                "one of these makes its runs "
                "unreadable here; a set that moved "
                "anything else does not."
            },
            "mixed": {"description": "Whether more than one contract set is present."},
        },
    },
    "host_classes": {
        QUESTION: 'What does a build cost on each machine?',
        "description": "One entry per host class — the grouping "
        "the compared fields already distinguish. "
        "Durations are never scaled across classes.",
        "items": {
            "properties": {
                "host_class": {
                    "description": "CPU model, core count and "
                    "memory, joined — the label "
                    "two runs must share to be "
                    "aggregated together."
                },
                "host_manifest": {
                    "description": "The full manifest of "
                    "the first run in this "
                    "class, or null where "
                    "the captures predate "
                    "it."
                },
                # UX-898/UX-903: additive - absent for a class whose
                # runs declared no build type or variant, which is
                # every store written before the field existed.
                "build_class": {
                    "description": "The build these runs "
                    "declared themselves to "
                    "be — `{type, variant}`. "
                    "Absent where none was "
                    "declared."
                },
                "runs": {QUANTITY: "count", "description": "Finished runs in this class."},
                "duration_us": _store_distribution("duration_us"),
                "cache_hit_rate": _store_distribution("share"),
                "cores_busy": _store_distribution("count"),
                "peak_rss_bytes": _store_distribution("bytes"),
                "snapshot_bytes": _store_distribution("bytes"),
                # UX-1078: what bga itself cost after each build.
                "bga_tail_us": _store_distribution("duration_us"),
                "total_bytes": {QUANTITY: "bytes", "description": "What this class's snapshots weigh on disk, summed."},
                "stamps": {
                    "description": "Which snapshots these are, so "
                    "a figure can be traced to the "
                    "runs behind it. The most recent "
                    "few of them."
                },
                "stamps_total": {
                    QUANTITY: "count",
                    "description": "How many runs are in this class, which `stamps` lists the last few of.",
                },
                "shortfall": {
                    "description": "Present instead of a distribution "
                    "when the class has fewer than "
                    "the baseline's minimum of finished "
                    "runs. Names what is missing rather "
                    "than publishing a p95 of two "
                    "samples."
                },
                "resource_shortfall": {
                    "properties": {
                        "have": {
                            QUANTITY: "count",
                            "description": "Runs in this class that do "
                            "carry the scalars — zero is "
                            "the case this block exists "
                            "for.",
                        },
                        "runs": {
                            QUANTITY: "count",
                            "description": "Runs in the class, so `have` reads as a fraction of something.",
                        },
                    },
                    "description": "Present instead of cores busy and "
                    "peak RSS when no run in this "
                    "class carries them. The "
                    "scalars are written beside the "
                    "Plane 2 report at capture time, so a "
                    "snapshot older than that sidecar has "
                    "none — and no reader parses a "
                    "gigabyte of capture to find out.",
                },
            },
            "required": ["host_class", "runs"],
        },
    },
    "blended": {
        "description": "One distribution across every class. `null` "
        "unless the store holds a single class, or the "
        "caller passed --blend and took the mixed claim "
        "themselves.",
        "properties": {
            "runs": {QUANTITY: "count", "description": "Finished runs across all classes."},
            "mixes": {QUANTITY: "count", "description": "How many host classes were mixed. 1 means nothing was."},
            "duration_us": _store_distribution("duration_us"),
            "cache_hit_rate": _store_distribution("share"),
            "cores_busy": _store_distribution("count"),
            "peak_rss_bytes": _store_distribution("bytes"),
            "snapshot_bytes": _store_distribution("bytes"),
            "bga_tail_us": _store_distribution("duration_us"),
            "total_bytes": {QUANTITY: "bytes", "description": "What every class's snapshots weigh on disk, summed."},
        },
    },
    "store_bytes": {
        QUESTION: "What is this store costing me?",
        RAIL: "raw",
        "description": "What `.bga/runs` weighs. Published at "
        "the document level rather than inside `blended`, "
        "because a duration measured on two machines is "
        "two populations and a byte is a byte — a reader "
        "asking what their disk holds should not have to "
        "pass --blend to be told.",
        "properties": {
            "total": {
                QUANTITY: "bytes",
                "description": "Every snapshot this store holds, including the "
                "ones excluded from the distributions: a "
                "capture that failed is not a sample, and still "
                "occupies its disk.",
            },
            "snapshots": {
                QUANTITY: "count",
                "description": "How many snapshots that total is spread over, finished or not.",
            },
            "measured_total": {
                QUANTITY: "bytes",
                "description": "The subset that did finish — what the distributions above are computed over.",
            },
            "note": {"description": "What the figures mean, and what recovers the space."},
        },
    },
    "refusal": {
        "description": "Why no blended figure is published, when none "
        "is. Durations are not scaled "
        "across machines, so a mixed distribution is a "
        "claim the tool declines to make on its own.",
        "properties": {
            "check": {"description": "Which check refused — the name a caller matches on rather than the prose."},
            "classes": {QUANTITY: "count", "description": "How many host classes the store holds."},
            "sentence": {"description": "The refusal in words, naming the classes and the flag that overrides it."},
        },
    },
}


_STORE_HINTS = {
    "total_bytes": {QUANTITY: "bytes", "description": "What the stored snapshots occupy on disk, together."},
    # UX-1276: a permitted key (additionalProperties), absent unless `.bga/config` declares `builds_per_day`.
    "build_rate": {
        "description": "Builds a day, as declared, so a saving reads in agent-hours a day. Absent when undeclared.",
        "properties": {
            "per_day": {QUANTITY: "rate_per_day", "description": "Builds of this project a day, as declared."},
            "source": {"description": "Where the rate came from: declared in `.bga/config`, never counted."},
        },
    },
    "count": {
        QUANTITY: "count",
        "description": "Snapshots held. The store's own size, whether or not `snapshots` lists all of them.",
    },
    # `UX-528`: the page is handed the last twelve and says so, and the
    # two numbers together are what lets it say it.
    "shown": {
        QUANTITY: "count",
        "description": "Rows in `snapshots` here. Below `count` when the "
        "reader of this document asked for a window — "
        "`bga view` does, a listing does not.",
    },
    # UX-203: duration leads, because "is this project drifting" is a
    # question about time. Size is still here - it is what the store
    # warning is about - but it stopped being the answer.
    "snapshots": {
        COLUMNS: [
            "stamp",
            "total_duration_us",
            "verdict_kind",
            "cache_hit_rate",
            "bytes",
            "alias",
            "incomplete_reason",
        ],
        "items": {
            "properties": {
                # UX-234: the host each snapshot was measured
                # on, so a trend can mark a point taken on a
                # different machine rather than drawing it as
                # if the series were homogeneous.
                "host_class": {
                    "description": "CPU model, core count and "
                    "memory of the machine this "
                    "snapshot was measured on, "
                    "as the single label "
                    "the compared fields "
                    "reduce to. The label rather "
                    "than the manifest: this row "
                    "is drawn for every snapshot "
                    "on every `bga view`. "
                    "`store-aggregate/v1` "
                    "carries the full manifest "
                    "per class."
                },
                # UX-214: the same closed set as `compare/v1`.
                # These rows used to carry `within_band`, a
                # sixth value that existed only here.
                "verdict_kind": {
                    "enum": list(VERDICT_KINDS) + [None],
                    # UX-212: the shape the trend draws for
                    # each kind. One source, validated to
                    # cover the vocabulary and to give no two
                    # kinds the same shape.
                    MARKERS: VERDICT_MARKERS,
                },
                "total_duration_us": {
                    QUANTITY: "duration_us",
                    "description": "That run's wall-clock. "
                    "Comparable across snapshots "
                    "only as far as the runs "
                    "themselves are comparable.",
                },
                "cache_hit_rate": {
                    QUANTITY: "share",
                    "description": "Cache hits as a share of "
                    "lookups in that run — the "
                    "usual reason two runs of the "
                    "same project differ.",
                },
                # `UX-594`: the half of turnaround that
                # happens before bga's clock starts.
                "queue_wait_us": {
                    QUANTITY: "duration_us",
                    "description": "Between the instant this "
                    "build was requested and "
                    "the instant it started. "
                    "`null` — never zero — "
                    "where that is not a "
                    "measurement; "
                    "the absence reason "
                    "says which of the four "
                    "reasons applies.",
                },
                "queue_wait_absent_reason": {
                    # `UX-612` added the fourth: the start is
                    # the log file's mtime, so there is a
                    # number to subtract from and it is not
                    # an instant.
                    "enum": [
                        "no_request_instant",
                        "no_start_instant",
                        "start_not_an_instant",
                        "request_after_start",
                        None,
                    ],
                    "description": "Why there is no wait: "
                    "nobody published a "
                    "request instant, this "
                    "capture has no start "
                    "instant either, its start "
                    "is the log file's mtime "
                    "rather than an instant, "
                    "or the two disagree about "
                    "their order, which is a "
                    "clock problem rather than "
                    "a queue.",
                },
                "bytes": {QUANTITY: "bytes", "description": "What that snapshot occupies on disk."},
                "in_progress": {
                    "description": "`true` while the command that takes this snapshot still runs, so its "
                    "other figures are not final. Absent otherwise.",
                },
                # UX-1078: bga's own cost beside the build's.
                "bga_tail_us": {
                    QUANTITY: "duration_us",
                    "description": "What bga itself spent after "
                    "the build: the sum of the "
                    "phase rows in that "
                    "snapshot's `tail.json`. "
                    "Absent before that file "
                    "existed.",
                },
                "build_wall_us": {
                    QUANTITY: "duration_us",
                    "description": "The build subprocess's own "
                    "wall, from the same "
                    "`tail.json`: the figure "
                    "bga's tail is a share "
                    "of.",
                },
                # UX-226: a *history*, not an archive. Bounded
                # at capture time to the elements that were
                # worth looking at in that run - the critical
                # path and the top actions - so the store does
                # not become a second copy of every report.
                "elements": {
                    "description": "What this run cost the "
                    "elements worth watching: "
                    "the critical path and the "
                    "top actions, bounded. "
                    "`null` — not an empty list "
                    "— for a snapshot captured "
                    "before this existed, so a "
                    "reader is told there is no "
                    "history rather than shown "
                    "a flat line at zero.",
                    COLUMNS: [
                        {"key": "element_uid", "title": "Element", "role": "element", "sortable": True},
                        {"key": "duration_us", "title": "Duration", "quantity": "duration_us", "sortable": True},
                        {"key": "share_of_path", "title": "Share of path", "quantity": "share", "sortable": True},
                    ],
                    "items": {
                        "properties": {
                            "duration_us": {
                                QUANTITY: "duration_us",
                                "description": "What this element cost in that run.",
                            },
                            "share_of_path": {
                                INLINE: "name",
                                QUANTITY: "share",
                                "description": "Its share of "
                                "that run's "
                                "critical path. "
                                "Absent for an "
                                "element that "
                                "was not on it — "
                                "zero would read "
                                "as on the path "
                                "and costing "
                                "nothing.",
                            },
                            "on_critical_path": {
                                "description": "Whether it was "
                                "on the chain in "
                                "that run. An "
                                "element can "
                                "leave the path "
                                "between runs, "
                                "and that is "
                                "usually the "
                                "answer a reader "
                                "is looking "
                                "for."
                            },
                        },
                    },
                },
            },
        },
    },
}

# UX-215: `correlate/v1`. Every key below is one `bga correlate
# --format json` has emitted since `UX-51`; nothing here is new
# analysis, renamed or reshaped. The document is the join, and the join
# is the only place in this tool where "this element is on the path, is
# worth 12.05s, and was pinned to one job on four cores" is a single
# row.
_CORRELATE_REQUIRED = {
    "run_id": "string",
    "run_instance": "object",
    # One row per element seen by either plane - `ElementJoin`, as
    # `bga/correlate.py` already builds it.
    "elements": "array",
    # The subset the join is willing to recommend on, ranked. Separate
    # from `elements` because `UX-66`'s rule is that an element Plane 2
    # named and Plane 1 never declared may appear, and may never carry
    # a recommendation.
    "actionable": "array",
    "ranking": "object",
    "coverage": "object",
    "note": "string",
}

_CORRELATE_OPTIONAL = {
    "restructuring": "array",
    "granularity": "array",
    # `UX-684`: the cached build's verdict, `bga/correlate.py`'s
    # `cached_shape()` - absent without Plane 3's change history or
    # below its own trust floor (`MIN_CO_REBUILDS`).
    "cached_shape": "object",
    "memory_envelope": "object",
    "attribution_unreliable": "",
    "attribution_partial": "",
    "reads_unmeasured": "string",
    # `UX-598`: `UX-260`'s other two distributions. Published by
    # `_scale_of` since `UX-260` and declared by nothing, so every
    # percentile inside them reached the reader as a bare number -
    # `UX-343`'s defect, in the contract the join emits. Optional
    # because each is absent when its plane was not captured.
    "sandbox_tax_distribution": "object",
    "process_count_distribution": "object",
}

# `UX-404`: one point on the memory envelope - the same three fields
# whether it is the builder count observed or one projected, so the
# declaration is written once and read twice.
_ENVELOPE_POINT = {
    "builders": {QUANTITY: "count", "description": "The builder count this point is computed for."},
    "envelope_bytes": {
        QUANTITY: "bytes",
        "description": "Memory this many concurrent builders would need, "
        "bounded by the elements whose peak was measured.",
    },
    "share_of_host": {
        QUANTITY: "share",
        "description": "That envelope against the memory the host "
        "reported. Above 1 is a projection the host "
        "cannot hold.",
    },
}


_CORRELATE_HINTS = {
    "reads_unmeasured": {
        "description": "Why no element here names a dependency it never reads: which files were opened was "
        "not recorded, or not compared. `null` when it was, and then an empty list means none was found."
    },
    "elements": {
        QUESTION: 'What does each element look like from both planes?',
        RAIL: "investigate",
        COLUMNS: _JOIN_COLUMNS,
        "items": {"type": "object", "properties": _JOIN_ITEM_PROPERTIES, "required": ["element", "declared"]},
    },
    "actionable": {
        QUESTION: 'Which elements is the join willing to act on?',
        RAIL: "act",
        COLUMNS: _JOIN_COLUMNS,
        "items": {"type": "object", "properties": _JOIN_ITEM_PROPERTIES, "required": ["element", "declared"]},
        "description": "Ranked by what a fix is worth. An element Plane "
        "2 named that Plane 1 never declared is in "
        "`elements` and never here.",
    },
    "coverage": {
        QUESTION: 'How much of the build did the two planes agree on?',
        RAIL: "prove",
        "description": "How far the join reaches. The two planes see "
        "different things, and an element only one of them "
        "saw carries only that plane's fields.",
        "properties": {
            "joined_elements": {
                QUANTITY: "count",
                "description": "Elements both planes saw — the only ones carrying a full row.",
            },
            "plane1_elements": {
                QUANTITY: "count",
                "description": "Elements the scheduling record knows. "
                "Everything the build ran, whether or not "
                "anything looked inside it.",
            },
            "plane2_elements": {
                QUANTITY: "count",
                "description": "Elements the process capture saw inside. Fewer whenever a capture was partial.",
            },
            # `UX-404`: `analyze/v4` declared this and the join did not,
            # over the same number.
            "aggregating_dependency_pairs": {
                QUANTITY: "count",
                "description": "Dependency pairs where one element's measurement includes another's.",
            },
        },
    },
    "ranking": {
        RAIL: "prove",
        "properties": {
            "tied_saving_us": {
                QUANTITY: "duration_us",
                "description": "The saving every tied element shares. When "
                "the ranking degenerates this is the one "
                "number it has left.",
            },
            "slots_set_the_wall": {
                "description": "True where every slot was busy, so a saving here shortens the path and not the build.",
            },
        },
        "description": "The metric the ranking used, and whether it "
        "degenerated into a tie — a ranking everything "
        "ties in is not a ranking, and says so rather "
        "than presenting an arbitrary order.",
    },
    "restructuring": _RESTRUCTURING_HINT,
    "granularity": {
        QUESTION: 'Which elements pay more sandbox tax than they build?',
        RAIL: "act",
    },
    "cached_shape": {
        QUESTION: 'Does the graph rebuild the cheapest subgraph?',
        RAIL: "decide",
    },
    "memory_envelope": {
        QUESTION: 'How much memory would more builders need?',
        RAIL: "prove",
        "properties": {
            "host_memory_bytes": {
                QUANTITY: "bytes",
                "description": "Memory the host reported. The ceiling the envelope below is judged against.",
            },
            "builders": {
                INLINE: "name",
                QUANTITY: "count",
                "description": "The builder count this envelope is computed for.",
            },
            "elements_measured": {
                QUANTITY: "count",
                "description": "Elements whose peak memory was actually "
                "measured. The envelope is a bound over "
                "these, and says nothing about the rest.",
            },
            "largest_element_peak_bytes": {
                QUANTITY: "bytes",
                "description": "The heaviest single element measured. One "
                "builder must fit this no matter how few "
                "builders run.",
            },
            # `UX-404`: the envelope's own three numbers, at the builder
            # count this run really used and at each projected one. The
            # block above declared the *inputs* and left the answers
            # undeclared, which is the half a reader actually quotes.
            "at_observed_builders": {"properties": _ENVELOPE_POINT},
            "projections": {"items": {"properties": _ENVELOPE_POINT}},
        },
    },
    "sandbox_tax_distribution": {
        QUESTION: 'How is the sandbox tax spread across the elements that pay it?',
        RAIL: "investigate",
        **_distribution(
            "duration_us",
            "sandbox tax paid by one element",
            "How this capture's sandbox tax is spread. Over every "
            "payer, not the top slice — the useful question is \"is "
            "this element's tax unusual\", which only a population "
            "answers. Nearest-rank percentiles, absent below the "
            "sample floor.",
        ),
    },
    "process_count_distribution": {
        QUESTION: 'How are processes per element spread?',
        RAIL: "investigate",
        **_distribution(
            "count",
            "process count for one element",
            "How many processes each element ran, spread across this "
            "capture. Heavy-tailed: one element with 40,000 processes "
            "is the finding, and the rank alone does not say so.",
        ),
    },
    "run_instance": _RUN_INSTANCE_HINT,
}


def _compare_verdict_list() -> str:
    """The verdict labels `compare.VERDICT_SENTENCES` emits, as prose."""
    from .compare import VERDICT_SENTENCES  # compare imports this module

    labels = [f"`{v}`" for v in VERDICT_SENTENCES.values()]
    return ", ".join(labels[:-1]) + ", or " + labels[-1]


# UX-1078: `tail/v1`, in the one unit per dimension UX-341 settled.
_TAIL_HINTS = {
    "build_wall_us": {
        QUANTITY: "duration_us",
        "description": "The build subprocess's own wall, timed around it "
        "alone. `null` where the build was not run by "
        "this process.",
    },
    "phases": {
        COLUMNS: [
            {"key": "name", "title": "Phase"},
            {"key": "wall_us", "title": "Wall", "quantity": "duration_us"},
            {"key": "peak_rss_bytes", "title": "Peak RSS", "quantity": "bytes"},
        ],
        "description": "One row per phase bga ran around the build, in "
        "order: its name, its wall, its "
        "peak RSS — the process's VmHWM reset at "
        "the phase's start, `null` off Linux — the "
        "`calls` it made to other programs, and its "
        "`stage` (`\"before\"` or `\"after\"` the build) — and, "
        "for the Plane 2 report, `parts`: named sub-phases "
        "inside its wall, never summed into the tail. "
        "Every aggregate (bga's tail, the total line) "
        "sums `\"after\"` rows only; `\"before\"` is "
        "measured and kept but excluded (review, "
        "pull request 300).",
    },
    "complete": {
        "description": "Whether the tail ran to its end. `false` is a tail interrupted after the rows it holds."
    },
}

# `UX-2906`: the steps each command's text ends in, in `analyze`'s own shape; optional, so no contract bumps.
_NEXT_STEPS_TOO = {"next_steps": "array"}
for _optional in (_COMPARE_OPTIONAL, _BLAST_OPTIONAL, _CORRELATE_OPTIONAL):
    _optional.update(_NEXT_STEPS_TOO)
for _hints in (_COMPARE_HINTS, _BLAST_HINTS, _CORRELATE_HINTS, _SWEEP_HINTS, _WHATIF_HINTS):
    _hints["next_steps"] = _ANALYZE_HINTS["next_steps"]

_REFUSAL_REQUIRED = {"refused": "string", "reason": "string", "exit_code": "integer"}
_REFUSAL_HINTS = {
    "refused": {"description": "Why, as a code to branch on: the exit code's name, or a sharper one a command gives."},
    "reason": {"description": "What stderr says, without the usage lines."},
    "exit_code": {"description": "The exit code the command leaves with; `cli.md`'s table says what each means."},
}

_SCHEMAS = {
    ANALYZE: lambda: _document(
        ANALYZE,
        "bga analyze --format json",
        _ANALYZE_REQUIRED,
        "One run's analysis: where the time went, the certified floors, "
        "the efficiency signals and the confidence in all of it. A "
        "section subcommand (`bga floors`, `bga graph`, ...) emits the "
        "same document restricted to its own keys, with `section` "
        "naming the restriction.",
        optional=_ANALYZE_OPTIONAL,
        hints=_ANALYZE_HINTS,
    ),
    COMPARE: lambda: _document(
        COMPARE,
        "bga compare --format json",
        _COMPARE_REQUIRED,
        "Two runs, their signed deltas and the verdict — which is "
        + _compare_verdict_list()
        + "; or a `not comparable (...)` refusal.",
        optional=_COMPARE_OPTIONAL,
        hints=_COMPARE_HINTS,
        always_written=_COMPARE_ALWAYS_WRITTEN,
    ),
    BLAST: lambda: _document(
        BLAST,
        "bga blast --format json",
        _BLAST_REQUIRED,
        "What a change to one resource rebuilds: the direct consumers, "
        "the closure, the split into kinds that build and kinds that "
        "assemble, and the measured cost unless --no-cost was passed.",
        optional=_BLAST_OPTIONAL,
        hints=_BLAST_HINTS,
        always_written=tuple(_BLAST_OPTIONAL),
    ),
    CORRELATE: lambda: _document(
        CORRELATE,
        "bga correlate --format json",
        _CORRELATE_REQUIRED,
        "The two planes joined on element UID: for each element, what "
        "Plane 1 knows about its place in the graph (path share, what "
        "a fix is worth, blast radius) beside what Plane 2 measured "
        "inside its sandbox (cores busy, jobs asked for, peak RSS, the "
        "binary that dominated). Neither plane can say alone whether "
        "the elements that dominate the critical path are "
        "compute-bound or merely badly built.",
        optional=_CORRELATE_OPTIONAL,
        hints=_CORRELATE_HINTS,
    ),
    STORE: lambda: _document(
        STORE,
        "bga snapshot --list --format json",
        _STORE_REQUIRED,
        "What the run store holds: every snapshot with its stamp, size, "
        "the alias `@last`/`@prev` resolution would give it, and why it "
        "is not a measurement if it is not one. Incomplete captures are "
        "listed rather than hidden — they occupy the disk.",
        optional={"build_rate": "object"},
        hints=_STORE_HINTS,
    ),
    STORE_AGGREGATE: lambda: _document(
        STORE_AGGREGATE,
        "bga snapshot --aggregate --format json",
        _STORE_AGGREGATE_REQUIRED,
        "A store as a distribution rather than as a list: what a build "
        "of this project costs, how much it varies, what its p95 is and "
        "what it draws, per host class. Incomplete captures are "
        "excluded and counted; a mix of machines is refused rather than "
        "blended, because durations are not scaled across hosts.",
        hints=_STORE_AGGREGATE_HINTS,
    ),
    CAPACITY_MODEL: lambda: _document(
        CAPACITY_MODEL,
        "bga snapshot --capacity N,RATE --format json",
        _CAPACITY_MODEL_REQUIRED,
        "What a builder count and an arrival rate would do to the "
        "queue: utilization, the wait before a build starts and the "
        "number waiting, per host class, over this store's own measured "
        "service times. A model and not a measurement — every figure "
        "carries the assumptions its arithmetic used, the arrival rate "
        "is declared rather than measured, and an unstable queue "
        "publishes no wait at all.",
        hints=_CAPACITY_MODEL_HINTS,
    ),
    TAIL: lambda: _document(
        TAIL,
        "tail.json, written by bga snapshot",
        {"producer": "object", "build_wall_us": "", "phases": "array", "complete": "boolean"},
        "What bga itself cost after the build: one row per phase it ran "
        "and the build's own wall. Rewritten after every phase, so "
        "`complete: false` is a tail that was interrupted; a phase that "
        "did not run has no row. No total is stored: `bga snapshot "
        "--list` sums the rows.",
        hints=_TAIL_HINTS,
    ),
    SWEEP: lambda: _document(
        SWEEP,
        "bga sweep RUN --format json",
        _SWEEP_REQUIRED,
        "What more capacity would buy: one makespan per capacity tried, "
        "the knee past which more buys little, and the capacities where "
        "the model contradicted itself. A replay over already-observed "
        "durations, so the caveat travels with the numbers rather than "
        "beside them.",
        optional=_NEXT_STEPS_TOO,
        hints=_SWEEP_HINTS,
    ),
    CHURN: lambda: _document(
        CHURN,
        "bga churn [PROJECT] --format json",
        _CHURN_REQUIRED,
        "How often each element's cache key changes: the project's git log replayed over today's graph, "
        "read from the `.bst` files. With `--diff`, one change set's re-keyed elements. An upper bound per "
        "file.",
        optional=_CHURN_OPTIONAL,
        hints=_CHURN_HINTS,
    ),
    JUNCTION_COST: lambda: _document(
        JUNCTION_COST,
        "bga variant-cost RUN RUN [RUN...] --format json",
        _JUNCTION_COST_REQUIRED,
        "N separate builds of one type under different variants, priced "
        "against one junctioned invocation: the elements they share by "
        "cache key, the pipeline cost paid N times, the union graph's "
        "floor and a lower bound on the one invocation. A projection, "
        "each figure citing its assumption; refused for a single run, "
        "mixed build types, or runs with no cache keys.",
        hints=_JUNCTION_COST_HINTS,
    ),
    CUTOFF: lambda: _document(
        CUTOFF,
        "bga cutoff BASELINE CANDIDATE --format json",
        _CUTOFF_REQUIRED,
        "Which re-keyed elements came out byte-identical between two "
        "builds, and the build time an ideal early cutoff would have "
        "saved above them. A replay over two builds that both ran; an "
        "artifact that could not be read counts as changed, so the "
        "saving is a lower bound.",
        hints=_CUTOFF_HINTS,
    ),
    INTERFACE_CHURN: lambda: _document(
        INTERFACE_CHURN,
        "bga interface-churn REPOSITORY START..END GLOB [GLOB...] --format json",
        _INTERFACE_CHURN_REQUIRED,
        "How often a source repository's interface files change, by commit and by release, and which of them "
        "change at every release: version stamps. An upper bound per file.",
        hints=_INTERFACE_CHURN_HINTS,
    ),
    MOVES: lambda: _document(
        MOVES,
        "bga moves [PROJECT] --format json",
        _MOVES_REQUIRED,
        "The changes to a project's graph that readings propose, ranked by the rebuilds they would spare over "
        "what they cost, each priced again after every pick. At most what they save, never a forecast.",
        hints=_moves_hints(),
    ),
    RELEASE_TREND: lambda: _document(
        RELEASE_TREND,
        "bga release-trend --type TYPE --format json",
        _RELEASE_TREND_REQUIRED,
        "What each release of a project costs to build, and which elements moved since the release before: "
        "finished builds of one type, one variant, one kind and one machine at a time.",
        hints=_RELEASE_TREND_HINTS,
    ),
    REFUSAL: lambda: _document(
        REFUSAL,
        "any bga command --format json that has no answer",
        _REFUSAL_REQUIRED,
        "Why a command asked for JSON printed no document of its own: a wrong path, a name that is not there, a usage "
        "error. It leaves with a non-zero exit code; a refusal that is itself an answer stays inside that command's "
        "own document.",
        hints=_REFUSAL_HINTS,
    ),
    WHATIF: lambda: _document(
        WHATIF,
        "bga whatif RUN --element A --element B",
        _WHATIF_REQUIRED,
        "What the build would drop to if a chosen set of elements were fixed together — one longest-path "
        "recompute with each of them zeroed, never a sum of their individual savings — or, with `--drop-edge`, "
        "a replay without those edges. Refused, with the reason, for an empty question or one it cannot project.",
        optional={"edges": "object", "left": "object", "namesakes": "object", "split": "object", **_NEXT_STEPS_TOO},
        hints=_WHATIF_HINTS,
    ),
}


def quantity_for_path(path, document=None):
    """The declared unit of the value a provenance path names, or None.

    `UX-343`: `provenance.evidence[].value` is whatever field the rule
    read, so no single declaration on that key can be right - it was the
    one shape in the report that genuinely could not carry a unit, and
    forty-two of its leaves reached the reader as bare numbers. The
    unit *is* knowable: `path` names the field, and the field is
    declared. So the row carries the answer rather than the key
    pretending to.

    The walk resolves the way the page does - `properties`, then a
    `bga:columns` entry, then `additionalProperties` - because a second
    resolution order would disagree with the renderer about exactly the
    fields that are hardest to check by eye.
    """
    node = schema(document or ANALYZE)
    for segment in _path_segments(path):
        if node is None:
            return None
        node = _descend(node, segment)
    return (node or {}).get(QUANTITY) if isinstance(node, dict) else None


def _path_segments(path: str):
    """`a.b[2].c[id=x].d` -> the names, with subscripts as `None`.

    Scanned rather than split on `.`, because a subscript's contents can
    contain one: `signals.element_durations[app.bst]` is a map keyed by
    an element uid, and splitting first turns that into two nonsense
    segments that resolve to nothing.

    A subscript selects *within* a collection, so it descends through
    whatever the collection says it holds rather than naming a key.
    """
    name, depth = "", 0
    for char in path:
        if char == "[":
            if depth == 0:
                if name:
                    yield name
                name = ""
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                yield None
        elif char == "." and depth == 0:
            if name:
                yield name
            name = ""
        elif depth == 0:
            name += char
    if name:
        yield name


def _descend(node: dict, segment):
    if not isinstance(node, dict):
        return None
    if segment is None:
        # A subscript selects *within* a collection. Three ways a
        # collection says what it holds: `items` for a list of records,
        # `additionalProperties` for a map keyed by data, and - for a
        # table that declares its columns instead - nothing at all, so
        # the row resolves against the same node the columns are on.
        items = node.get("items")
        if isinstance(items, dict):
            return items
        extra = node.get("additionalProperties")
        if isinstance(extra, dict):
            return extra
        return node if node.get(COLUMNS) else None
    properties = node.get("properties")
    if isinstance(properties, dict) and segment in properties:
        return properties[segment]
    for spec in node.get(COLUMNS) or ():
        if isinstance(spec, dict) and spec.get("key") == segment:
            return {QUANTITY: spec["quantity"]} if spec.get("quantity") else {}
    extra = node.get("additionalProperties")
    if isinstance(extra, dict):
        return extra
    items = node.get("items")
    if isinstance(items, dict):
        return _descend(items, segment)
    return None


#: UX-2929: evidence keys whose reader name is not the key's own words; the viewer's `TERMS` holds the same.
EVIDENCE_LABELS = {
    "t_infinity_us": "Chain floor T∞",
    "lb_us": "Resource floor LB",
    "category_us": "Time waiting",
    "primary": "Confidence",
    "certified_headroom_us": "Certified headroom",
    "blocked_share": "Blocked share",
    "rebuild_count": "Rebuilds",
    "blast_radius_distribution": "Downstream distribution",
}
_UNIT_SUFFIXES = {
    "duration_us": "_us",
    "instant_us": "_us",
    "seconds": "_seconds",
    "bytes": "_bytes",
    "megabytes": "_mb",
    "kilobytes": "_kb",
    "share": "_share",
    "percent": "_pct",
    "rate_per_day": "_per_day",
}
#: The published values a finding's evidence holds that are keys, as the page's `READER_LABELS` spells them.
READER_VALUES = {
    "untracked_head_us": "Before the first task",
    "execution_on_chain_us": "Execution on the chain",
    "dependency_wait_us": "Waiting on dependencies",
    "resource_wait_us": "Waiting on resources",
    "scheduler_wait_us": "Waiting on the scheduler",
    "retry_wait_us": "Retries",
    "idle_us": "Idle",
    "untracked_tail_us": "After the last task",
    "host_cores": "Host cores",
}


def evidence_label(key: str, quantity: Optional[str] = None) -> str:
    """An evidence key as the card names it: the viewer's `title()`, in Python."""
    if key in EVIDENCE_LABELS:
        return EVIDENCE_LABELS[key]
    words = (key.removesuffix(_UNIT_SUFFIXES.get(quantity or "", "")) or key).replace("_", " ").replace("-", " ")
    words = words[:1].upper() + words[1:]
    words = re.sub(r"^Lb ", "LB ", words)
    words = re.sub(r"\bplane ?([12])\b", r"Plane \1", words, flags=re.IGNORECASE)
    return re.sub(r"\b(cpu|rss)(?=s?\b)", lambda found: found.group().upper(), words, flags=re.IGNORECASE)


def reader_value(value: str) -> str:
    """A published key as a phrase; any other string as it is."""
    return READER_VALUES.get(value, value)


def names() -> list[str]:
    """Every schema this tool produces, newest contract first."""
    return sorted(_SCHEMAS)


def schema(name: str) -> dict:
    """The JSON Schema for one output, by its `schema` value.

    The lookup and the build are separate statements on purpose. They
    were one - `return _SCHEMAS[name]()` under a single `except
    KeyError` - and a `KeyError` raised *inside* a document's builder
    came back as "unknown schema `sweep/v1` - this tool produces ...,
    `sweep/v1`, ...", which names the thing it says it does not know.
    `UX-339` hit it: a contract whose hints describe a key its required
    map no longer has raises from `_document`, and that is a defect in
    the contract, not a missing one.
    """
    try:
        build = _SCHEMAS[name]
    except KeyError:
        raise KeyError(f"unknown schema {name!r} — this tool produces {', '.join(names())}") from None
    return build()


def critical_path_uids(document: dict) -> list:
    """The run's critical path, in order, from the one place it lives.

    `UX-288`: `signals.critical_path` used to publish exactly this and
    `signals.critical_path_detail` published it again with columns -
    measured identical, order included, on the 1,202-element run. The
    bare list is gone and this is the projection every reader that
    wanted it now shares, so "the path" has one definition rather than
    two that could drift.

    `UX-344`: takes the document, which is where `critical_path_detail`
    lives now. A `signals` block from an `analyze/v3` payload still
    resolves, because the lookup is by key and that block had the same
    one.
    """
    signals = document or {}
    detail = signals.get('critical_path_detail') or []
    if detail:
        return [entry.get('element_uid') for entry in detail if isinstance(entry, dict) and entry.get('element_uid')]
    # An `analyze/v1` document, or a run directory written by one. `bga`
    # reads its own past output (`UX-249`) and `bga compare` reads two
    # runs at once, so a v2 reader that could not read a v1 path would
    # break the loop this tool exists for. The bare list is gone from
    # what v2 *writes*; it is still understood when read.
    return list(signals.get('critical_path') or [])


def choke_point_uids(bottleneck: dict) -> list:
    """The graph's choke points, ranked, from the one place they live.

    `UX-288`: `structural.bottleneck` published `choke_points` (ranked
    uids) and `choke_point_impact` (the same uids, valued) - one
    membership twice, nine elements each on the macro/micro run. `v2`
    publishes one ordered list of records; this reads either that or an
    `analyze/v1` document's bare list, for the same reason
    `critical_path_uids` does.
    """
    entries = (bottleneck or {}).get('choke_points') or []
    return [entry.get('element_uid') if isinstance(entry, dict) else entry for entry in entries]


def measured_bottlenecks(bottleneck: dict) -> tuple[list, list]:
    """`(named, unpriced)`: choke points this run measured, and those it has no duration for.

    `UX-1377`: a cached element is a choke point of the graph, not a bottleneck
    of the run. A document without `unpriced_choke_points` names them all.
    """
    unpriced = set((bottleneck or {}).get('unpriced_choke_points') or [])
    uids = choke_point_uids(bottleneck)
    return [u for u in uids if u not in unpriced], [u for u in uids if u in unpriced]


def stamp(payload: dict, name: str) -> dict:
    """`payload` with its `schema` key first.

    Rebuilt rather than mutated so the version leads: `dict` preserves
    insertion order, `json.dumps` follows it, and a human reading the
    first line of a report should see what they are reading.
    """
    stamped = {VERSION_KEY: name}
    stamped.update(payload)
    return stamped


def description(document: str, path: str) -> str:
    """The published sentence for a dotted `path` inside `document`.

    `UX-220`: the schema is the one place a published number's meaning
    is written down, and this is how everything else reads it. The text
    report and `--help` call this rather than keeping their own wording,
    so a reworded description cannot leave two explanations of the same
    number in the tool.

    `path` walks `properties`; a `[]` segment steps into an array's
    `items` (`"snapshots[].bytes"`). A path that does not resolve, or
    resolves to a node with no description, raises `KeyError` - a
    caller asking for a sentence that does not exist is a typo, and a
    silent one would print nothing at all.
    """
    node = schema(document)
    walked = []
    for part in path.split("."):
        if part.endswith("[]"):
            part, into_items = part[:-2], True
        else:
            into_items = False
        node = (node.get("properties") or {}).get(part)
        walked.append(part)
        if node is None:
            raise KeyError(f"{document}: no such path {'.'.join(walked)!r} (asked for {path!r})")
        if into_items:
            node = node.get("items") or {}
            walked[-1] += "[]"
    sentence = node.get("description")
    if not sentence:
        raise KeyError(f"{document}: {path!r} carries no description")
    return sentence
