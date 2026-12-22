# UX-2670: a wide element builds almost serially while others are ready, under the patch

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the 300-element trial before Ruslan's full-project build, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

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

Up to a guaranteed number of builds the scheduler keeps today's hand-over. Past it a finished build's token goes home
before the next harvest, and a ready element starts only on a token no running make takes.

**Invariant:** no core is left idle with an element ready: with the vault readable, a ready element and a builder slot,
a reader or a timer is armed. The books of `UX-2213` are unchanged (held == builds - 1 at every settled step).

## Decision

```text
Route:     floor = max(2, ceiling // 4), from the pool's ceiling (`BGA_BST_PATCH_FLOOR`, popped by bst_patch).
           reserve with running < floor: as today - a kept token, else one read, else the reader.
           reserve with running >= floor: refused unless the vault stayed readable for a grace of 0.1 s; then one read.
           release leaving running >= floor: the token goes home at once (release row, ticket, byte: today's order), not
             to the harvest. Leaving running < floor: kept for the harvest, as today.
           the grace: the reader fires, is removed, and a loop timer looks again after 0.1 s. A readable vault then
             starts one build; an empty one arms the reader again. A blocked make reads a token within microseconds of
             its write, so one resting at both looks had no make waiting for it.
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
Mutation:  no floor; a release past the floor kept for the harvest; the empty look not re-arming; all idle tokens taken
           at one look; the floor from anything but the ceiling. Each must redden one named case
Class:     product
Invariant: V + H == pool as before; held == max(running - 1, 0) once settled; ready, V > 0 and a free builder imply
           an armed reader or a pending timer
Proof:     who owns a freed token past the floor: nobody, it is in the vault (its row and byte as UX-2213 wrote them).
           can bst stall: the build that is running ends and harvests; before that a refusal has armed the reader or a
             timer holds the arming, on the same loop. With no build running the first is free, whatever the floor.
           can a timer outlive its loop: it is bst's loop's own; a new Scheduler.run has a new loop, and _arm reads
             which loop the timer is on.
           can a wide element starve the rest: builds under the floor read the vault without a grace, in competition
             with the makes; the first job that ends in a make is a chance to win a token.
           is an empty core possible with work ready: at most one grace per build started past the floor.
Split:     one track
```
