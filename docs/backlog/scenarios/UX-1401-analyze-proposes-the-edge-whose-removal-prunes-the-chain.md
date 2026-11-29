# UX-1401: `analyze` proposes the edge whose removal prunes the chain

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1398 | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `783dba2b-cold-b4j4-45353008659`, `whatif --drop-edge components/doxygen.bst components/libxml2.bst` reads 3.99 → 3.19 h (−20.1%),
the largest single win, but `analyze` only lists libxml2 and doxygen as "pull in the most", unpriced. A reader who does not already
know the edge never types it.

## Decomposition

Surfaces: `bga/findings.py` (a new finding), the drop-edge replay. Input classes: a chain edge that prunes; one that only reorders;
no pruning edge.

## Required Fix

Replay each declared build edge into a critical-path element; print the top three that **prune** chain time over 2% as priced
questions to the recipe author, with the `bga whatif --drop-edge` command. Reorder-only edges are not proposed.

## Out of Scope

Explaining why an edge exists; runtime edges.

## Acceptance Test

`bga analyze` on `783dba2b-cold-b4j4-45353008659` prints the doxygen → libxml2 edge with −20 ± 1% and its command, and not
`openssl → python3`-class reorders; a synthetic guard, and a mutation that admits reorder-only edges reddens it.

## Decision

```text
Route:     candidates are build edges whose removal shrinks the target closure (graph-only); each gets UX-1398's
           removed-only replay; the top three with removed work over 2% of baseline become a `pruning-edge` finding,
           priced, with its `bga whatif --drop-edge` command; reorder-only edges never reach the replay (empty pruned set)
Measured:  cap783: closure pass 0.07 s over 661 build edges, 37 candidates, replays 0.1 s; over 2%: doxygen->libxml2
           20.1%, cmake-stage1->buildsystem-cmake 6.4%; next bison->doxygen 1.3%
Rejected:  every edge into a CP element by total saving (admits openssl-class reorders); rank by moved bound (needs
           Plane 2, ~0 on a saturated host); CP-only (needless at 0.1 s)
Files:     bga/edge_whatif.py (`proposals()`), bga/analyzer.py, bga/findings.py (finding + READERS row ~118),
           bga/provenance.py (~231, ~930), bga/schemas.py if declared, tests/unit/test_analyze_proposes_the_edge_that_prunes_the_chain.py
Guard:     a pruning edge over 2%, a reorder-only edge with replay saving over 2%, a pruning edge under 2%: only the first
           is listed, with its command
Mutation:  drop the closure filter (reorder edge appears); threshold 0 (under-2% edge appears)
Class:     product
Split:     one track, after UX-1398
Question:  none
```

## Outcome

**Gap measured** (base `302ac637`, cap783 = `783dba2b-cold-b4j4-45353008659`): `analyze <cap783>/run | grep -c drop-edge`
printed 0; libxml2 and doxygen appeared only unpriced, under "Elements that pull in the most".

**Close measured** (`ux1401c` on `1be9bea3`):

```text
$ python3 -m bga.cli analyze <cap783>/run
  -20.1% of the replayed build is pulled in by one edge: components/doxygen.bst → components/libxml2.bst
    -> Ask components/libxml2.bst's recipe author whether it needs components/doxygen.bst to build; any other ...
       bga whatif --drop-edge components/doxygen.bst components/libxml2.bst <cap783>/run
    That edge removes 48.2 min, prunes 27 elements
    components/_private/cmake-stage1.bst → components/_private/buildsystem-cmake.bst: removes 15.4 min (-6.4%), ...
    2 of 37 build edges pruning the target's closure replayed; the rest bounded under 2.0% of the 4.0 h replay ...
$ python3 -m bga.cli analyze <A>/run | grep -c 'openssl.bst → components/_private/cmake-stage1'
0          (whatif on it: saving 10.0 min, removed 0, pruned 0 - never a candidate)
$ xlprobe.py <xl_both run, 4,002 elements> [off]      # analyze, pruning pass on / off, replays counted
1ca51b7e  on: analyze 85.2 s; candidates 1352, priced 1352, replays 1352
ux1401c   on: analyze 5.0 s, 5.7 s; candidates 1352, priced 0, replays 0      off: 5.2 s, 5.1 s
scale     on: 1.0 s, 1.1 s; candidates 432, priced 7, replays 7              off: 0.9 s
$ pytest -n 2 --durations=3 tests/unit/test_the_page_has_a_volume_budget.py   # 44-51 s at f5553e35, >380 s at 1ca51b7e
42.68s setup ...[xl_both]   41.78s setup ...[golden]   34 passed, 3 skipped in 45.68s
```

The next edge, bison → doxygen, removes 1.3%: under the line, as the Decision measured. Candidates come off a dominator
tree: on both captures the same 37 edges and pruned sets as one closure per build edge (661, 663 edges).

**Not in the Decision**, for the deviation line:

- The Required Fix's "into a critical-path element" condition is dropped: every build edge whose removal prunes the
  closure is a candidate, as the Decision's Route has it (it rejected CP-only).
- A target's only dependency is never a candidate: dropping it removes the build (macro_micro's app.bst → all.bst read
  -100.0%; its top is now lib-f.bst → app.bst, -9.3%). Refusing every edge into a target would drop cap783's own
  doxygen → libxml2, libxml2 being its requested target, so an edge beside another dependency of the target stays.
- Candidates are replayed best first under a sound bound, the baseline replay less the longer of the longest chain left
  and the busiest resource's work per slot left; both only shrink down the dominator tree, and the chain is computed
  only for a candidate whose resource bound reaches the top. The chain alone left all 1,352 xl candidates over the line
  (85.2 s above). A bound equal to the line or the third row is still replayed, so the list is the exhaustive top three,
  ties by edge name. At most `PRICED_AT_MOST` = 24 replays a run; the detail line names the cap when it binds.
- A run where the bound may not hold is priced most pruned first, under the same cap, and says so: a trace with
  ordering violations; a dependency outside the task set, a cycle or a negative duration (`UNSOUND`); a resource with
  no slots, or a replay under its own longest chain. The last two cover each other and every fixture that reaches them
  trips `UNSOUND` first, so both survive below.
- Severity `info`: `medium` folded `fan-in-ranking` into it on `mixed_task_kinds` (`_said_once`, same two elements).
- Each element is named once outside the step: the title names the top edge, its row says "That edge", a later row
  calls a repeated endpoint "the predecessor above"/"the successor above"; the step carries the one command.
- Evidence drops `removed_share` and `removed_share_line` (derived from `removed_us` and the rule): macro_micro's data
  half 105,679 → 104,518 B under its 105,000 budget, unmoved (102,650 B without the finding).
- Growth, by each file's convention: both committed analyses refreshed (`mixed_task_kinds`' finding now rides
  `blast-radius-reach` as a note); selector ceiling max 225 → 226; `DATA_BUDGETS` 131,400 → 135,300 and 280,000 →
  284,500; README report 104 → 105 lines; `json-contracts.md` 655 → 657 keys and a `pruned_count` row; `pruning_edges`
  in `ANALYSIS_ADDITIONS`; `rendered-strings.json` gains `Pruning edge · # level, # rows` (`--write` also dropped
  `Latent heavies · # level, # row`, no page renders it); `quality_reference.json` `bga/edge_whatif.py` 568 → 635 lines.

**Review (Codex, #354)**: every candidate held its pruned set (2,094,081 members at 2,048 links). `_pruning` keeps the
dominator tree in preorder with subtree spans; the bound reads a subtree's work from prefix sums and its chain from the
span, and only a replayed candidate builds its set. tracemalloc peak of `_pruning` on one chain, before → after: 512
links 11.2 → 0.4 MiB, 1,024 43.6 → 0.7, 2,048 172.5 → 1.4, 4,096 686.3 → 2.7; the whole pass at 4,096 687.3 → 8.2 MiB.
Unchanged: 3,000 fuzz DAGs' sets equal the old ones and per-edge closures, 300 fuzz runs' proposals the old ones, and
cap783, A, scale and xl read the same (doxygen → libxml2 -20.1%). Guard: a 2,048-link chain under 6x the 512 peak.

**Mutation table** (`tests/unit/test_analyze_proposes_the_edge_that_prunes_the_chain.py`, 18 tests; applied to and
restored from copies of `bga/edge_whatif.py`, `bga/analyzer.py`, `bga/findings.py`, `PYTHONDONTWRITEBYTECODE=1`):

| mutation | reddened | run printed |
|---|---|---|
| drop the closure filter (`consumers[p] == {s}`, roots, a target's only dependency) | all but the violated trace | 17 failed, 1 passed |
| a target's only dependency admitted / every edge into a target refused | 12 tests incl. only dependency / only dependency | 12 / 1 failed |
| every pruned set held / a span one short / subtree work not summed | deep chain / 10 tests / bound, cap, said once | 1 / 10 / 3 failed |
| threshold 0 / 0.015 / 0.025; row check `>=` / `removed > 0` | strictly over 2%, reorders alone, bound over the line (p → s at 1.07%) | 7 / 3 / 4; 1 / 2 failed |
| runtime edges admitted / `_meet` replaced by the first consumer | candidates[chain], named, listed / two-consumers, named, tie | 3 / 2-4 failed (hash seed) |
| break at `<=` / the bound never stops a replay / stop after the first replay | tie, cap / bound, ordering, long chain, star / 7 tests | 2 / 4 / 7 failed |
| bound over p's own tasks / busiest-resource term dropped / chain never refined | bound, said once / bound, star / ordering, long chain | 2 / 2 / 2 failed |
| the cap dropped, best first / most pruned first; cap 24 → 30; `replay_cap` never set; not named; names said twice | the cap / said once | 1 failed each |
| ordering-violation reason dropped / soundness check dropped / `sound` ignored | violated, ordering / violated, dropped / dropped | 2 / 2 / 1 failed |
| no-slot resource ignored / replay under its chain ignored / both | - (behind `UNSOUND` on every fixture) | 18 passed |
| most-pruned-first pricing off / severity `medium` | bound, violated, dropped, ordering, cap / listed | 5 / 1 failed |
| no closure filter, priced by the whole saving | every test | 18 failed |
| restored (sha256 of the three files equal to before) | - | 18 passed |
