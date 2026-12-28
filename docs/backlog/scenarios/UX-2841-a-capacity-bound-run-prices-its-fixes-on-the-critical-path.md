# UX-2841: a capacity-bound run prices and ranks its fixes on the critical path

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capacity_bound_run_is_priced_at_its_builders.py`

## Motivation

Run N: 300 generated C++ elements, 4 builders x 4 jobs on 4 cores, cold, reads capacity-bound (T_C 295.25 s, T∞ 168.15
s). `bga whatif`, the page's what-if and the blast ranking still price on T∞. Each element's build span was set to 1
ms in the trace and `bga floors` replayed it at the run's own 4 builders:

```text
shortened to 0      whatif saves    replay at 4 builders saves
m051                 0.0 s          17.65 s
m117                 5.6 s          20.5 s
m021                 5.6 s          12.25 s
five together       18.3 s          82.95 s
```

It errs the other way too: on the 194 s incremental run `whatif --element m068.bst` prints "saves 53.450s" and the
replay gives 8.25 s (196.85 to 188.6). Its docstring calls the number an upper bound; on the cold run it is below what
the replay finds.

"Elements most worth optimizing first, by blast radius: Shorten m014.bst first" names an element whose replay is worth
0.65 s, while m051 is worth 17.65 s. `UX-1244` made the capacity step action 1 and left the rows below it as they
were.

## Decomposition

surfaces: `bga/whatif.py`, `bga/findings.py`'s blast ranking, the page's hero and what-if
inputs: a chain-bound run, a capacity-bound run, a run recorded without builders
journey: the optimize-one-element journey; extends `UX-1244`
gap: the diagnosis changes with the regime and the prices under it do not

## Required Fix

When the run is capacity-bound the saving is the replay at its recorded builders, printed beside the
unlimited-builders figure and named as such, and the ranking follows it. A chain-bound run's figures do not move.

## Out of Scope

Contention: a replay keeps each task's recorded length, and fewer siblings would shorten it. The line says so.

## Acceptance Test

On a planted capacity-bound graph the what-if equals a hand replay at the recorded builders and the ranking's first
row is the element with the largest replayed saving; pricing on T∞ again reddens both. A chain-bound golden is
byte-identical.

## Outcome (round 263, 2026-12-23)

`$R` is `.bga/runs/20261223T062136Z` of the walk's 300-element project (`plane2.json` sha256 `e9af795e990ec8d7`); before is main `d2772dcd3`.

```text
$ bga whatif $R/run --element m051.bst          # before
  Makespan 168.150s -> 168.150s (saves 0.000s)
$ bga whatif $R/run --element m051.bst          # after
  At this run's 4 builders: 295.250s -> 277.600s (saves 17.650s)
  On the chain alone: 168.150s -> 168.150s (saves 0.000s)
$ ... --element m117.bst      At this run's 4 builders: 295.250s -> 274.750s (saves 20.500s)
$ ... --element m021.bst      At this run's 4 builders: 295.250s -> 283.000s (saves 12.250s)
$ ... --element m014.bst      At this run's 4 builders: 295.250s -> 294.600s (saves 0.650s)
$ bga analyze $R/run --plane2 $R/plane2.json
before  Elements most worth optimizing first, by blast radius            (m014.bst first)
after   20.5 s at most from shortening m117.bst, the largest: slots set the wall
```

The three figures the walk replayed by hand (17.65, 20.5 and 12.25 s) are the ones printed.

`slot-saving-ranking` replays the 24 longest builds one by one (4 ms a replay here) and takes `blast-radius-ranking`'s
place on a capacity-bound run only. The page asks the server, or prints the command, where it read the chain's plan.

`python3 -m pytest -q -n0 tests/unit/test_a_capacity_bound_run_is_priced_at_its_builders.py` prints `27 passed`; under each mutation:

| mutation | output |
|---|---|
| `slot_saving.replayed`'s instant run given a million builders | 4 failed: the three what-if rows, the ranking |
| the ranking sorted smallest first | 1 failed: the ranking |
| `_price_at_builders` not called | 3 failed: the three what-if rows |
| `publishedPrefix` answers a capacity-bound page | 1 failed: the page's prefix |
| a run that records no builders is priced at the default four (Codex on #470) | 1 failed: that run |
| a replay that ends later is clamped to a saving of 0 (Codex on #470) | 1 failed: 20 s -> 21 s with one build instant |
| a recorded `CACHE` capacity is dropped from every replay, as on main (Codex on #470) | 1 failed: 109 s -> 100 s read as 100 s |
| downloads or uploads the run did not record are priced at the default two (Codex on #470) | 2 failed: no recorded slot, no price |
| a replay that left a task out is a price | 1 failed: the run with no `CACHE` capacity |
| `joint-saving` and `latent-heavies` still rank the chain beside it (Codex on #470) | 2 failed: the one-first-element test, the team's units |
| the path table still says what a fix saves the build | 1 failed: the one-first-element test |
| the first next command is still the chain's longest element (Codex on #474) | 1 failed: the next command |
| `bga correlate` is offered for that element, which it weighs by the path | 1 failed: the next command |
| the chain's figure is called "With unlimited builders" (Codex on #470) | 4 failed: the run short of downloads, the three what-if rows |

`test_a_full_slots_run_reads_the_same_under_any_name.py` (38 passed) holds the advice under pseudonyms, a new date, three times
the scale and another edge order, over generated runs full of equal lengths. The replay's ties break on the order the run
started its tasks, not on their names (Codex on #470); by name, one of its five places at a time: 15, 1, 19, 30, 5 failed.

Deviation: the ranking covers the 24 longest builds, so a short build that saves more than all of them would be missed.
Contention stays unmodelled and the convention says so.
