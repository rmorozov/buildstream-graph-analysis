# UX-1801: the rebuild-cost ranking multiplies reach by duration but not by how often the change lands

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_rebuild_cost_is_a_union_per_landing.py`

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

## Outcome

**Gap.** At `21f24879f`: `bga: error: unrecognized arguments: --run`.

**Close.** fdsdk at `cc867253`, a clone, with the cold capture's run (126 built),
wall 1.6 s on 4 cores (lines cut):

```text
$ bga churn fdsdk --since 2025-12-05T08:00:00Z --run cap/x/run
Priced 2.3% of re-keyed builds (10,369 of 443,985; 126 of 1,094 elements): replayed at the times of cap/x/run they would take 530.8 h over 364 days, not hours spent nor the project's cost; 36 commits not judged.
      time  priced re-keyed builds  commits  class        element
    66.5 h    9.2%          13,559       13  build tools  bootstrap/build/python3.bst
    61.5 h    9.5%          12,576       12  build tools  bootstrap/base-sdk/pkg-config.bst
    30.1 h    9.1%           6,252        6  toolchain    bootstrap/build/gcc-stage1.bst
5 of the 10 causes with the most re-keyed builds are not above and have unpriced builds; the largest is components/_private/bpf.bst (12,047 builds, 0.0% priced).
re-keyed builds    time, of the priced 2.3%  class
          39.2%                       60.0%  build tools
          52.1%                       19.2%  libraries
           4.9%                       12.7%  toolchain
           3.8%                        8.2%  interface
Unpriced: 968 of 1,094 elements have no measured build in this run. Re-keyed most (10 shown):
```

The architect's script on the same run gives the same 10,369, 530.8 h, top six
causes and four time shares; its total is 443,401, without `UX-1800`'s
self-junction edges.

`--run` with `--diff` is refused in one sentence. The block is in every history
document: without `--run` it holds the class shares in builds and `not_priced`.
A declared pattern gets 5 s of matching (`SIGALRM`), then is refused by name.
`@last` is PROJECT's snapshot.

| mutation (23 cells) | red | mutation | red |
|---|---|---|---|
| sum per-element blasts | 5 | unpriced priced at 0 | 10 |
| no name tie-break, attribution | 4 | no name tie-break, rank | 3 |
| price a pulled element | 9 | swap class order | 4 |
| strip the junction prefix | 7 | narrowest, not widest | 10 |
| 0 s where unmeasured | 8 | nothing built not refused | 1 |
| absent not named | 2 | unpriced by name | 1 |
| first line without coverage | 1 | last declared rule wins | 5 |
| bad entry not caught | 1 | alarm handler not restored | 1 |
| `--diff` takes `--run` | 1 | broken run file raises | 3 |
| `@last` from the cwd | 1 | | |

The attribution tie-break is two things, `sorted` over the hit set and the name
in the key: either alone keeps the order, so the mutation drops both.

**Second pass**, each cell red without its fix: classes set through a
`project.conf` include are read (the composed node, not
`project_conf_variables`); a failed BUILD is unpriced; a declared `other` is
refused; the first line names the run and the commits left out.

| mutation | red | mutation | red |
|---|---|---|---|
| a `link` to the plugin junction | 1 | this project's options | 2 |
| `config: options:` dropped | 3 | exported variable unresolved | 1 |
| unresolved takes the default | 1 | one reading of a stdin path | 1 |
| both readings counted as files | 1 | raw `project.conf` variables | 1 |
| failed build priced | 1 | declared `other` accepted | 1 |
| builds header, commits header | 1, 1 | no left-out line | 1 |
| run not named | 4 | not-judged count unsaid | 1 |
| time column unnamed | 1 | | |

**Deviation.** `mask_sum` was factored out of `weighted_sum` in `bga/graph/edg.py`; classes read the composed
`project.conf`. The ranking covers what the run built: a whole-project capture is what prices the project.

**Codex** (r5016881044): a fetch longer than its build was the price. Only successful BUILD tasks are priced now; the old
line reds the new cell. The fdsdk figures do not move, here or below.

**Codex, second reading** (r5017229736): `defaults` in an include is not read, as BuildStream 2.8.2 does not (`bst show`
with `targets: [b.bst]` only in an include shows every element; under `(?)` it refuses); a cell pins it. The sweep of raw
`project.conf` reads found one defect: `options` in an include, this project's or a junction's, was undeclared. Also:
the never-ending pattern is `a.*b` (CodeQL), its message cuts a long name, and the fixture starts no git maintenance.

| mutation | red | mutation | red |
|---|---|---|---|
| project options raw | 2 | junction options raw | 1 |
| first reading's memos kept | 2 | `defaults` composed | 1 |
| no budget, maintenance on | 1, 1 | name not cut | 1 |
