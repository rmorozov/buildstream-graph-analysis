# UX-3275: the farm route has only met a stand-in on the same host

**Priority:** Medium | **Status:** 🟡 In Progress — container arms done; the two-host arm is open | **Depends on:** `UX-3182` | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:two hosts, one running BuildGrid and buildbox-worker

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-3182`'s figures come from a second buildbox-casd on the same four cores, with 1 s added to each action. It schedules nothing, shares
the host's CPU with the build it helps, and has no network between them. What a farm buys, and the width at which its reccs cost
the host more than they save, are unread.

## Decomposition

surfaces: `tools/recc_arms.py`'s arms, the farm example, `docs/guides/`
inputs: a farm wider than the host; one that is full; one worker lost mid-build; a cold and a warm toolchain tree
journey: does a farm shorten one huge element, such as LLVM
gap: a compile names its toolchain by a property (`chrootRootDigest`) that buildbox's runners read; other farms' workers are unread
track: judgement

## Required Fix

First the same arms in a container against BuildGrid 0.9 with a buildbox-worker, which shows that a real scheduler takes the actions. Then two
hosts, `giant.bst` at 9,800 lines, farm widths 1, 2 and 4 times the host's cores, against no farm and against a warm cache.

## Out of Scope

Choosing the team's farm. ThinLTO backends (`UX-3180`).

## Acceptance Test

A table of the arms, three repeats each, with the pool's books balanced in every one, and the width past which the wall stops falling, or the
reason the farm loses (owner:two hosts).

## Outcome

### Container arm (this row's first half)

BuildStream 2.8.2, BuildGrid 0.9.9 on PostgreSQL, buildbox-worker 1.4.32 with its own casd, all on one host of 4 vCPUs, 1 s added to each action, 24
farm tokens unless said, `giant.bst` and `relay.bst` (386 compiles) beside `neighbour.bst`. Three repeats, min to max
([commands](../../audits/data/round-316-grid/commands.txt), [lines](../../audits/data/round-316-grid/grid.txt)):

```text
arm                                          wall, s        reccs  compilers here  lent          books
no farm                                      51.7-52.7      4-5    4               none          balanced
24 farm tokens, 64 worker jobs               70.3-75.0      28     3               385-386       balanced
1 farm token                                 237.7-243.0    6      4               244-262       balanced
full: the worker runs 2 at once              312.3-315.5    28     3               386           balanced
full, BuildGrid gives up a wait of 20 s      304.4-309.6    28     3               386           balanced
one of two workers KILLed, given up at 30 s  100.6, 100.6   28-29  3               384-385       balanced
the same, at BuildGrid's default of 600 s    673.6 (once)   28     3               383           balanced
the worker fails every action from 60 on     138.9-148.3    28     4               385-386       balanced
a client, then its make, KILLed              49.8-53.1      32-35  5               261-263       balanced, 4-6 owed
no worker                                    ended at 120   28     3               27-28         no compile ran
no worker, BuildGrid gives up at 20 s        361.5-361.7    28     4               383-384       balanced, all compiled here
```

- **A real scheduler takes the actions**: BuildGrid reads `chrootRootDigest` once its configuration lists it, and buildbox-worker stages that tree.
  buildbox 1.4.7, the version recc is pinned at, cannot be that worker: it ends at its first lease. 1.4.12's source has the repair, 1.4.10's has not.
- **The seconds are no price of a farm**: its compilers ran on the same four cores and each action waited 1 s more.
- **A full farm loses by arithmetic**: 386 actions two at a time. recc has no other place to send a compile, and the lender cannot see
  the farm's queue, so N must not pass what the farm really gives this host.
- **A lost worker costs the scheduler's patience, not the build**: every compile came back, once BuildGrid gave the worker up.
- **A farm with no worker holds the build for ever, unsaid**: filed as `UX-3391`. BuildGrid's `queue-timeout-job-max-age` turns it into local compiles.
- **A failing worker is tried five times** (`max-job-attempts`): 1666 to 1686 starts for 386 compiles before they fell back.
- **A cold toolchain tree**: an action begun before the worker had it took a median of 2.8 s against 1.1 to 1.4 s after (two repeats; in the third
  only 3 began cold, 1.5 s). It is paid once a worker.

Deviation: `farm.py`'s `noflag` (whole elements) failed 3 of 3 for the rig's own configuration and reads nothing.

### Open: two hosts (owner)

`giant.bst` at 9,800 lines, farm widths 1, 2 and 4 times the host's cores, against no farm and a warm cache.
