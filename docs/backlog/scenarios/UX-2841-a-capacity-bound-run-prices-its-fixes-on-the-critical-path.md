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

The 300-element build at 4 builders x 4 jobs on 4 cores (T_C 295.25 s, T∞ 168.15 s), against the hand replays above:

```text
                      before                         after
whatif m051           saves 0.000s                   17.650s at its 4 builders; unlimited 0.000s
whatif m117           5.600s                         20.500s; unlimited 5.600s
whatif m021           5.600s                         12.250s; unlimited 5.600s
whatif m014           0.000s                         0.650s; unlimited 0.000s
first to shorten      m014.bst, by blast radius      m117.bst 20.5 s, m051.bst 17.6 s, m177.bst 17.2 s; together 50.3 s
```

`slot-saving-ranking` replays the 24 longest builds one by one (4 ms a replay here) and takes `blast-radius-ranking`'s
place on a capacity-bound run only. The page asks the server, or prints the command, where it read the chain's plan.

| mutation | reddens |
|---|---|
| the instant replay given free builders | the what-if's three rows, the ranking |
| the ranking reversed | the ranking |
| `at_builders` left off the answer | the what-if's three rows |
| the page answers a full run from the plan | the page's prefix |

Deviation: the ranking covers the 24 longest builds, so a short build that saves more than all of them would be missed.
Contention stays unmodelled and the convention says so.
