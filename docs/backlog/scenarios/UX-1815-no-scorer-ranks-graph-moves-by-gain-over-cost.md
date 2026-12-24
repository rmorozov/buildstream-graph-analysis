# UX-1815: no scorer ranks the graph moves (split, decouple, prune, cutoff, weak edge, recc, detached tests) by gain over cost

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1801`, `UX-1803`, `UX-1806`, `UX-1807`, `UX-1808` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_move_is_priced_after_the_ones_before_it.py`

## Motivation

Each move has an evidence row; nothing compares them. Direction 21's frame: gain(m) is the change in expected rebuild cost plus w times the change in critical path, cost(m) is maintenance plus risk (the tax of any element it adds is already a term of the rebuild cost, so it is not counted again); apply the best on paper, re-derive (blasts overlap, gains do not add), repeat until the ratio falls below a floor, then take the top moves to a two-capture A/B.

## Decomposition

Surfaces: the rows it depends on; a ranked output in `bga` beside `whatif`. Input classes: two moves whose blasts overlap; a move adding an element under a wide waist; a move with no measured duration behind it; no candidate above the floor.

## Decision

Shaped 2026-12-24 by the session.

```text
Route:     `bga moves`: `bga churn`'s window replayed over a graph with a set of moves made (`bga/move_replay.py`). Greedy: take the best,
           re-price every other over what it leaves, stop under a floor. A gain is a difference of two replays, never a sum.
Evidence:  decouple from `couplings` (`UX-1806`); prune and split from `declared_vs_used` (`UX-1802`); cutoff from a pair (`UX-1807`);
           recc from the compiler's share of an element's CPU (`UX-1808`). A kind with no reading is a row that says why.
Unread:    Weak needs `UX-1816`, DetachTests `UX-1809` and `UX-1810`, the per-invocation tax `UX-1811`. None is started, and the frame
           stands without them, so this row no longer waits: they are named in the answer, and `UX-3470` adds them.
Ceiling:   the most an early cutoff could save, per element and together, apart from the ranking: nobody has compared an output.
Rejected:  ranking the ceiling beside read evidence (it would lead every list on a guess); an exact best set (exponential; the greedy pick
           and the `[pairs]` assumption say what it misses); a mode of `whatif` (that takes a run, this one a checkout).
Contract:  `moves/v1`, new.
Guard:     tests/unit/test_a_move_is_priced_after_the_ones_before_it.py - hand-worked figures, and 400 random windows against a second model
Mutation:  sum the gains; re-price from today; ignore cost, floor, rate, the run-time half
Class:     product
```

## Required Fix

Rank candidate moves for a project by gain over cost, re-deriving after each pick, each with its evidence row and its assumptions, ending with the moves to A/B.

## Out of Scope

Applying any move. A unit for maintenance cost beyond a declared weight.

## Acceptance Test

On a fixture where two moves overlap fully, the second is scored after the first at near zero gain; a mutation summing gains reddens it.

## Outcome

**The gap, measured.** `bga churn` on freedesktop-sdk lists 159 ties, each priced alone; nothing said which to cut first or what two are worth together.

**The close, measured** on freedesktop-sdk at `cc867253`, 11 s, `bga moves . --since 2025-12-05T08:00:00Z`:

```text
5 moves would take 364 days of changes from 443,985 builds to 414,217 builds (-6.7%), at most.
     saves             alone  what to do
     7,877   1.8%      7,877  decouple: give components/_private/bpf.bst a copy of elements/include/linux.yml and 1 more file
     6,212   1.4%      6,212  decouple: take components/python3-dbus-deviation.bst off components/python3-sphinx.bst, or onto a pinned copy of it
     5,948   1.3%      5,948  decouple: take bootstrap/linux-headers.bst off bootstrap/build/rsync.bst, or onto a pinned copy of it
Worth it alone, and not after the moves above:
  decouple: elements/include/rsync-source.yml
Early cutoff, not measured: [...] Everywhere it is 272,026 builds (61.3%); at these 10 alone, together, 90,915 builds (20.5%)
```

The alone figures are the tie table's in `graph-narrowing.md`, read there by another path. The overlap the row is for shows on a real graph: the rsync include is worth 4,955
alone and is under the floor once `linux-headers` is off rsync.

**The build tools' ceiling is thin.** At the 18 tool elements (`graph-narrowing/cutoff_at_tools.py`) a cutoff spares 10,794 builds (2.4%): an edited tool does come out different. At the 438
elements that build-depend on one it spares 149,096 (33.6%). No single element holds more than 4.3%.

With the one cold capture (`--run`), 13 moves take 530.8 h to 299.4 h (-43.6%), but that run priced 2.3% of the re-keyed builds, and the second line says so.

Overlap in the fixture: a copy of an include and a dropped edge on one path are worth 14 and 12 builds alone; after the first the second is worth 0.

**The verifier held this row** on three things it had read off a real run, all fixed and guarded: a split said that a consumer it knew nothing of had "opened
more"; a copied include was priced with the patch files that share its readers and named alone; and recc never shortened the critical path. Six smaller ones
too: a report of another shape broke the command, and the text left out what `bga churn` says of the window. Its own model found the prices right.

### Mutations verified red and reverted (31)

| mutation | failed of 24, then 36 |
|---|---|
| gains summed: nothing re-priced after a pick | 4 |
| re-priced from today's graph | 3 |
| cost ignored; no floor; full builds not weighed | 5; 1; 1 |
| an unmeasured move not told | 1 |
| recc takes the whole element | 1 |
| a cutoff at an element that was itself edited | 1 |
| a consumer that read more than headers moves | 2 |
| the ceiling's search stops once its list is full | 1 |
| a stable output stops its run-time half too; is ignored | 3; 2 |
| a pruned build edge cuts the run-time one | 1 |
| the interface rate ignored; its build free | 2; 2 |
| the critical path without the run-time closure | 1 |
| recc leaves the critical path; its row says 0 | 2; 1 |
| `together` is everywhere; the shortlist unbounded; ties the other way round | 3; 1; 1 |
| more files, the critical path, another checkout's names, a shallow clone, an unread include unsaid | 1 each |
| a report's block or figure of another type trusted; an empty report taken for none | 2; 1; 1 |
| `saves` without the full builds it was ranked with | 1 |
| a move that only shortens the critical path called unmeasured (Codex on #526) | 1 |

### Deviation from the Required Fix

Of the seven moves the title names, Weak and DetachTests are listed as unread, not scored (`UX-3470`).
