# UX-2670: a wide element builds almost serially while others are ready, under the patch

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the 300-element trial before Ruslan's full-project build, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** tests/unit/test_a_ready_build_waits_for_the_running_makes.py

## Motivation

`UX-2213`'s release keeps its token for the same iteration's harvest, so while elements are ready no token a build
holds ever reaches the vault. Once `--builders` builds run, every make in them has its own slot and nothing else. On 300
elements (4 CPUs, `--builders 8`) the scheduler held all 3 tokens for 336 of 344 s and `jobserver_shares` read
`tokens_idle_share` 0.025. `docs/guides/jobserver.md` tells a patched user to pass `--builders` = the cores, which is
that case at any size. A wide element on the critical path then loses the width the jobserver is there to give it.

## Decomposition

surfaces: `tools/jobserver/bst_scheduler.py`, `tools/jobserver/bst_patch.py`, `tools/jobserver/lifecycle.py`,
`docs/design/jobserver-protocol.md`, `docs/guides/jobserver.md`, `tests/jobserver_harness.py`
guards: the seeded walk with a floor and a timer; a real GNU make beside ready builds
gap: a ready element and a running make both want a freed token, and the element always wins
track: this row, a systems lane

## Required Fix

Up to a floor of builds the scheduler keeps today's hand-over. Past it a finished build's token goes home
before the next harvest, and a ready element starts only on a token no running make takes.

**Invariant:** no ready element is forgotten: with the vault readable, a ready element and a builder slot, a reader or a
timer is armed, so a core idles at most two graces. The books of `UX-2213` are unchanged (held == builds - 1 at every settled step).

## Decision

```text
Route:     floor = max(2, ceiling // 4), from the pool's ceiling (`BGA_BST_PATCH_FLOOR`, popped by bst_patch).
           reserve with running < floor: as today - a kept token, else one read, else the reader.
           reserve with running >= floor: refused unless a grace of 0.05 s left tokens in the vault; then one read each,
             for as many as were there at both ends of it (v2).
           release leaving running >= floor: the token goes home at once (release row, ticket, byte: today's order), not
             to the harvest. Leaving running < floor: kept for the harvest, as today.
           the grace: the reader fires, is removed, and a loop timer looks again. What is left starts builds in the
             harvest queued then and no later one; an empty vault arms the reader again. A blocked make reads a token
             within microseconds of its write, so a token resting at both looks rarely had a make waiting for it: a
             make of 0.01 s jobs let 7 builds past the floor in 30 s, one of 0.3 s jobs none (attack 3).
           `--builders` stays the cap on elements in flight. No new flag; `--builders` at the cores stays the advice.
Rejected:  - Lower `--builders` in the guide alone (cores less the wide element's jobs). It needs the wide element
             known beforehand and leaves cores idle while narrow elements run; Ruslan does not set counts by hand.
           - Every freed token to the makes (floor 1). One large element off the critical path then starves every
             other chain until it ends: +44% modelled at 16 slots.
           - Half the ceiling guaranteed. Wide elements keep half at most; modelled 6-9% slower than a quarter.
           - Take tokens back from running builds. A build is one process tree with no slot to give up.
           - Order by critical path. bst's heap is by depth, and the patch does not know durations before the build.
Files:     tools/jobserver/bst_scheduler.py, tools/jobserver/bst_patch.py, tools/jobserver/lifecycle.py,
           docs/design/jobserver-protocol.md, docs/guides/jobserver.md, tests/jobserver_harness.py
Size:      about 60 added, 10 removed, tests aside
Guard:     tests/unit/test_a_ready_build_waits_for_the_running_makes.py, and the seeded walk (a floor per bst, its timer)
Mutation:  no floor; a release past the floor kept for the harvest; the empty look not re-arming; one build a grace; the
           count left for a later harvest; the look alone, not both ends; the floor from anything but the ceiling. Each
           must redden one named case
Class:     product
Invariant: V + H == pool as before; held == max(running - 1, 0) once settled; ready, V > 0 and a free builder imply
           an armed reader or a pending timer
Proof:     who owns a freed token past the floor: nobody, it is in the vault (its row and byte as UX-2213 wrote them).
           can bst stall: the build that is running ends and harvests; before that a refusal has armed the reader or a
             timer holds the arming, on the same loop. With no build running the first is free, whatever the floor.
           can a timer outlive its loop: it is bst's loop's own; a new Scheduler.run has a new loop, and _arm reads
             which loop the timer is on.
           can a wide element starve the rest: builds under the floor read the vault without a grace, in competition
             with the makes. Beside a plain make they had their tokens in 0.02-0.61 s. A relayed `make -jN` gives its
             tokens to its own pipe, not the vault, and can hold a build under the floor off for 20 s and more: so on
             main too, and `UX-2672`'s. The floor is therefore a preference, not a guarantee.
           is an empty core possible with work ready: at most two graces, whatever the number of builds (v2): a token
             that comes home inside one waits for the next.
Split:     one track
```

## Attacks

Two breaker passes (opus, high, round 250), the first on version 1, both on the real 2.8.2 `Scheduler` and loop; version 2 answers it.

```text
1 High    one build a grace: 160 elements of 0.25 s, 16 slots, no make: 2.52 s before, 9.14 s with v1. v2 counts the
          tokens at both ends and halves the grace: 3.02 s; 96 of 1 s 6.01 -> 6.36 s; 640 of 0.5 s on 64, 5.04 -> 5.49 s
2 Medium  a relayed `make -jN` starves builds under the floor. On main too. Proof corrected; filed as UX-2672
3 Low     churn fools the two looks: 7 builds past the floor in 30 s beside 0.01 s jobs, 0 beside 0.3 s. Stated above
4 Low     a look with nothing ready left its pass to a later element. v2 drops the count behind its harvest
5 Low     a SIGCONT finds the grace already spent, so ready builds beat the resumed makes once. Declined: one round
Pass 2    on v2: 0 new Highs; 2929 random runs clean; one Low, the Proof's one grace is two, corrected
Held      1234 random runs on the real loop: no hang, mint or unarmed refusal; a second run(); relays and ninja
```

### Joined

Two more passes, on this row merged with `UX-2610`'s gate (`05111f35d`), found what neither shows alone:

```text
Pass 3  1 High    a token resting for a ready build read as unread. With one large job ended, the gate's sum took it at
                  every tick that saw one, and the pool fell with memory free: 16 slots, 118 GiB, a 40 GiB job, 15 -> 3
        2 Medium  past the floor makes hold the tokens, so `pool + 1` builds never ran at once and none came back (UX-2664)
        3 Low     with short elements a token nearly always rests, and underloaded ticks read `tokens_idle`. Declined:
                  the ticks between two rests add
Pass 4            on a first answer, bst counting its waiting builds for the gate: 2 new Highs. With builds waiting the
                  pool stayed at 15, or came back to it, and past the floor the giant took it: 13 jobs of 10 GiB in
                  118 GiB, 14 runs of 14, where main and either row alone survive
Pass 5            on the route below, against the join as it was: 1 High, declined, the last Residual. 2 Medium: the byte
                  stuck at `1` with the pool's ceiling above the capacity, fixed; and the first Residual, its price.
                  Held: 1500 runs with 67646 flips of the byte, no forgotten wake, no token lost
```

```text
Route:     the other way round. The gate knows when the largest job does not fit at the pool's width; the floor is what
             hands that width to a make. So the controller writes one byte beside the ticket FIFO
             (`BGA_BST_PATCH_SCARCE`), `1` while memory binds, and bst then has no floor: a freed token is the next ready
             build's, as on main, none rests, and `pool + 1` builds run, which is what the return asks.
           memory binds while the gate's sum does not fit; from memory pressure until every element that ran then has
             ended; from a memory withdraw until the pool is as wide as before it, or as the capacity. Unreadable, the
             byte reads `1`: main's rule. An unread token waits one tick.
Rejected:  - The count, whichever way it is read: the pool's size is not the question, who takes the token is.
           - Letting the pool shrink instead (the join as it was): safe, 65 builds where main ends 142.
Residual:  - A wide element that has shown one large job is as narrow as on main while others are ready. On 124 GB and 32
             slots that is one job above about 3.6 GB; the control rows' `scarce` says for how long. In a model of 300
             small elements and two giants, one of them linking early: 75% of the build, both 4.5 wide for 6.0, the
             wall the same. One second of memory pressure while both ran: 69%.
           - A wide element whose large jobs come with none seen before still gets this row's width for them, as with
             this row alone, and on main only once nothing else is ready.
           - As on main, a giant that has linked once takes every token when the ready builds run out, and dies if it
             links on all of them. The join as it was had shrunk the pool by then: 16 runs of 58.
```

```text
$ T=<tree> python3 a1.py 40 118 30 16      builds ended: main 142   joined 69 (pool 15 -> 4)    now 142 (15 throughout)
$ T=<tree> python3 a1.py 6 118 25 32       builds ended: main 243   joined 156 (pool 31 -> 17)  now 243 (31 throughout)
$ TREE=<tree> python3 x2.py 118 16 10 60   least free GiB: main 105   this row alone 77   joined 47   now 105
$ TREE=<tree> python3 x3.py 118 16 10 12 5 99             main 106   this row alone 27   joined 51   now 105
real builds on 4 CPUs, first wide element's span, three each: two wides, main 59-78 s, now 24-32 s; four, main 39-48 s, now 22-25 s
the 1.5 GiB build of `joined/real.sh`, last narrow build ended: main 35.3 s; joined 41.9-48.9 s; now 34.7 and 36.0 s
```

Guard: `tests/unit/test_while_memory_binds_a_token_starts_a_build.py`; 18 mutations of the byte, its writer and its reader, 18 red.
The seeded walk flips the byte at random turns. The drivers are `docs/audits/data/round-250-wide-elements/joined.patch`, run in its
`joined/`; `<tree>` is a checkout. The real build, with `$S` and its venv as under `## Reproduce`: `T=<tree> joined/real.sh NAME`.

## Out of Scope

A relay's hold on the pool (`UX-2672`); critical-path order; a build's own token (`UX-2251`).

## Acceptance Test

`tests/unit/test_a_ready_build_waits_for_the_running_makes.py` and the seeded walk pass; every mutation above reds a
named case. In the container, a real `bst build` with wide elements beside narrow ones: the wide elements' spans fall
against main's and the wall does not rise past the runs' spread (container).

## Outcome

**The gap, measured.** Main `64df99f03`, bst 2.8.2, 4 CPUs, `--jobserver auto --bst-patch jobserver --builders 8`, cold
caches, arms interleaved. `two wides`: two 12-unit C++ elements in a chain beside 20 `notparallel` ones; `four wides`:
four of 8 units beside 10. Spans are each wide element's `Running commands`, in order.

```text
two wides    main   wall 107  97 109   first wide 75 66 73   both 100 92 100
             v2     wall 107 100 102   first wide 33 32 32   both  60 56  56
             main at --builders 2: wall 162, both 56        no patch, builders 2, -j4: wall 97, both 74
four wides   main   wall  88  86  84   first wide 39 42 40   all   84 82  81
             v2     wall  88  75  78   first wide 27 23 23   all   84 72  74
300 elements main   wall 323   C++ span width 1.0 in 22 of 23, m177 79.6 s
(one run)    v2     wall 333   C++ span width 2.17 on average, m177 24.3 s; every one of the 23 shorter
```

**The close.** The wide elements get their width with builders at 8 as with builders at 2, without the 2-builder wall.
The wall follows only where the wide elements are the critical path: median 86 -> 78 s on `four wides`, ranges touching;
the other two graphs always have other work ready, and their walls stay within the spread (`two wides`) or are one pair
(300 elements, +3%). Every run ended balanced.

A token-flow model (a slot is a core; no memory, no SMT; floor 1 to half the slots) picked the quarter: a chain of 12 wide
elements beside 300 narrow, 16 slots: 1902 s handing over, 1638 s at a quarter, 1739 s at half; 32 slots 1132, 975, 1064.
Over 1000 mixed elements every floor is within 2%. A floor of 1 costs 44% when the wide element is off the path.

Beside a real GNU make on 16 slots with 40 builds of 3 s arriving, make's jobs go 16 -> 1 on main and stay at 13 now.

**Mutations**, each on the guard file and the walk's file (62 tests):

| mutation | result |
|---|---|
| no floor | 8 failed |
| a release past the floor kept for the harvest | 1-2 failed |
| the empty look does not re-arm | 1 failed |
| one build a grace (version 1) | 2 failed |
| the count left for a later harvest | 1 failed |
| the look alone, not both ends | 1 failed |
| no grace | 5 failed |
| a build under the floor waits for the timer | 1 failed |
| the floor a constant 4 | 5 failed |
| a refusal keeps bst's own slot | 24 failed |
| the floor named to an unpatched bst | 1 failed |

**Deviations.** The walk's site test runs 40 seeds, not 20: with a floor per bst its rare deaths come later. No reading on
more than 4 CPUs: the 16-core one is Ruslan's full-project pair. The uncountable-refund case runs seeds 178, 217 and 458
for 154, 178 and 244: with a floor per bst the walk meets that fault at other seeds (five in 0-799).
