# UX-1801: the rebuild-cost ranking multiplies reach by duration but not by how often the change lands

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`exposure` ranks own duration × upstream building elements; R3 and R8 ask which waist costs the most hours a month. That is the expected rebuild cost R = Σ over landings of Σ over x in rekey(L) of d(x): reach × rate × duration, with blasts as a union per landing because overlapping blasts do not add. The fdsdk replay attributes each commit to its widest-touched element and classes it (build tools 38.9% of re-keyed builds, libraries 52.5%, toolchain 4.8%, interface 3.8%), but in builds, not hours: durations exist for 126 of 1,102 elements.

## Decomposition

Surfaces: `bga/exposure.py` or a sibling; `UX-1800`'s per-commit sets; durations from a snapshot. Input classes: an element with no measured duration; two commits whose blasts overlap; a commit touching elements of two classes; a window with no durations at all.

## Decision

Shaped 2026-12-22 by the architect, with `UX-1800`'s.

Route:     `bga churn --run RUN` adds an optional `rebuild_cost` block to `churn/v1`; without `--run` it carries class shares in builds and says "not priced: no run given". No new command, no contract bump.
Price:     per landing, `weighted_sum` over the union mask, integer microseconds, by `compute_element_durations` as `blast` does, restricted to `built_elements`: a pulled element is unpriced, a measured 0 (a stack) is priced.
Attribute: to the keyed element with the largest re-keyed count, then name ascending; never set order.
Rank:      by measured seconds. Every row also carries its re-keyed builds and priced share; the first line is the total. Classes print shares in builds and in seconds, so a one-target capture is not read as the project. No threshold hides anything.
Unpriced:  counted, all named in JSON, the top 10 by re-keyed builds in text. No built element in the run is a stated refusal of the seconds column, never 0 s.
Names:     exact uid join. Run uids absent from the checkout are counted and named; behind a junction prefix they are never stripped to match.
Classes:   `variables: {bga-cause-classes: "name=regex;name=regex"}` through `project_conf_variables`; first match wins, the rest is `other`. A bad entry fails naming itself, like `bga-source-kinds`. Default: the prototype's three regexes in its order, else libraries. The output says declared or default.
Rejected:  extending `bga/exposure.py` (one run's own-duration ranking, no landings); filling a missing duration with a median (invents hours); ranking by builds alone (drops the row's question).
Files:     bga/rebuild_cost.py, bga/churn.py, bga/cli.py, bga/schemas.py, tests/unit/test_a_rebuild_cost_is_a_union_per_landing.py, tests/unit/test_every_number_says_what_it_is.py, tests/quality_reference.json, docs/guides/cli.md, docs/guides/json-contracts.md, docs/guides/graph-owner.md, docs/design/architecture.md, docs/contributing/fixing-guide.md, CHANGELOG.md
Size:      220
Guard:     tests/unit/test_a_rebuild_cost_is_a_union_per_landing.py - overlapping blasts priced once; a two-class commit goes to the widest; a tie gives one order under two PYTHONHASHSEEDs; unpriced named; no-run and nothing-built sentences; declared classes
Mutation:  sum per-element blasts; `.get(uid, 0)` without counting unpriced; drop the name tie-break; price a pulled element; swap class order; strip the junction prefix. Each reddens its own test
Class:     product
Invariant: none, no shared state
Split:     serial after `UX-1800`
Question:  none

## Required Fix

Rank the elements whose changes cost the most measured build seconds per window: per landing the union of re-keyed elements weighted by their durations, attributed to the widest-touched element, grouped by a cause class the project declares, defaulting to the prototype's name regex (build tool, library, toolchain, interface). Elements without a duration are counted and named as unpriced, never priced at zero.

## Out of Scope

Batching of landings by a merge queue. Choosing the class regex for every project.

## Acceptance Test

On fdsdk's replay with the cold capture's durations, the output names the share of re-keyed builds it could price (10,369 of 443,985, 2.3%), and the class shares in builds read build tools 39.2%, libraries 52.1%, toolchain 4.9%, interface 3.8% (amended with `UX-1800`'s: the filed shares were of the prototype's 454,547). A two-landing fixture whose blasts overlap prices the overlap once; a mutation that sums per-element blasts reddens it.
