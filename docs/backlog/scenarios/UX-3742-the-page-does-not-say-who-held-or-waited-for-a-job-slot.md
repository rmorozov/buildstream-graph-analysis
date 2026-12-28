# UX-3742: the page does not say who held a job slot or who waited for one

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the backlog overview of 2026-12-14; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R1, R5 | **Topic:** viewer | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_slots_an_element_held_are_named.py`, `tests/unit/test_the_page_names_who_held_a_job_slot.py`

## Motivation

`plane2.json` carries `jobserver_holds` (seconds held, by tool and by element) and `jobserver_waits` (seconds waited, by element). Nothing reads them:
`docs/guides/jobserver.md` says that they "have no reader yet" and that "Neither is on the page yet". Who blocks a build on the shared pool is
answered only for a reader of the JSON.

## Decomposition

surfaces: the analysis that joins Plane 2, `bga/viewer/`, `docs/guides/jobserver.md`
inputs: no pool; a pool with no wait; `unreadable` and `unmeasured` sides; an element with holds still open
track: judgement: the element card, the jobserver chapter, or both

## Required Fix

The page and `bga analyze` name the elements that waited longest for a slot and the tools that held slots longest, with what was not measured said beside them.

## Out of Scope

New measurements in the token client, and advice drawn from the figures: the page shows what is already recorded first.

## Acceptance Test

On a jobserver capture with a planted long holder and a planted waiter both are named with their seconds; on a capture without a pool nothing is drawn; an unreadable side reads as unread, never as zero.

## Decision

The row's premise is wrong. `jobserver_holds` and `jobserver_waits` are written by bga's own clients alone: a wrapped linker or compiler, a relay. `make` 4.x and ninja 1.13 read the pool
themselves and write no row, so on four real freedesktop-sdk captures both are empty while 12 of 23 elements ran wider than one job. The source is designed first.

```text
Route:     1. The client counts. `jsgate.so` is loaded in every process of a sandbox and already sees make's reads and writes of the pool. In make, and now in ninja, it adds held tokens over
              time, and the time in the wait itself: make's `pselect` on the pool's fd alone, which it enters only with a job ready and another running; ninja's `ppoll` after a read of
              the pool that found no token, until it closes a pipe: a job ended. A `client` row at the first touch, a `client_end` row with the figures as the process leaves or execs itself.
           2. Only the pool that the shim injected is counted (`BST_TRACE_JOBSERVER_POOL`). A pool that a make minted is fed by a relay, whose `acquire` and `release` rows say what it took;
              the same rows give the wrapped tools. Its make's wait is not known: its own -jN may be what it waits for.
           3. The controller already counts the vault each tick. The count and a monotonic time go into its row (`vault`, `mono_s`), so what left the pool is known beside what was named,
              and what rested is split by whether a client was alive (`UX-3761`'s reading).
           4. One key in plane2.json, `jobserver_slots`: {by_element, unnamed, idle}, each client under the element that `UX-3940` gives its sandbox. `drew` where a client held a token.
Not known: a client that never wrote its end (KILL) is counted in `unread`; make without `pselect` writes `wait_ns` null; cargo and rustc keep no count and are in `held_us` alone; under `--plan` a token
           that left the vault may rest in an element's proxy, so `idle` is null; one client with no end leaves the split of the idle time null. Never zero.
Invariant: over a build of make, ninja and wrapped tools, the sum of `slot_time_us` is `held_us`; a program that is no make or ninja on our pool is never looked into; the gate moves no byte and answers no call otherwise than before for the count; a row that
           cannot be written changes nothing in the build.
Not taken: the trace (attacked below); the hook timing `read()`: a gated make waits in `pselect`, not there, and the hook is loaded before the gate.
Proof:     two makes on one pool of 4 through the shim, h.bst eight jobs of 7 s, w.bst four of 1 s; then nested, twice-parallel, static, minted and wrapped builds, each beside the vault's count.
```

```text
$ python -m tools.bst_native_build_tracer run --jobserver 4 ... -- bst build h.bst
h.bst  slots_peak 3  slot_time_us 41,030,985  wait_us 8,004,047
w.bst  slots_peak 3  slot_time_us  3,011,168  wait_us        42     (w came first and took all three; h waited for them)

build                                     slot-seconds in the rows    token-seconds missing from the vault
make & make in one sandbox, 4 jobs of 2 s   10.0                        9.5
a make over three sub-makes                  9.1                        9.4
two sandboxes, 14 s and 2 s jobs            34.0                       33.8
static jobs                                 12.0                       12.4
an old ninja behind bga's wrapper           24.1                       24.0
make -j8 on a pool of its own               28.0                       28.1
```

**Acceptance, amended:** the elements that held slots longest and those that waited longest are named with their seconds, on the page and by `bga analyze`; without a pool nothing is drawn; a
client that wrote no end, and a ledger that did not count the vault, read as unread, never as zero.

## Attacks

The first design read the trace: jobs of a make alive at once less one, and "one job alone while the vault is empty" as a wait. A breaker pass on it and its prototype (rig: a fake `bst`
with real `bwrap` sandboxes): 5 High, 5 Medium, 6 Low. It was dropped for these:

- High: the wait was called "at most" and was not: a make with two jobs up and a third ready was counted as no wait.
- High: a tick that did not count the vault read as zero tokens, so a wait and an idle time came out of no reading.
- High: a sandbox with no line in the log for long enough was dropped with its open jobs.
- High: `make & make`, a make's own pool and `$(shell ...)` were counted as tokens (two.bst: its second make's free slot is not the pool's).
- High: a sub-make with no child yet holds its parent's token, and none was seen.
- Medium: a killed sandbox kept its jobs open to the end; static programs write no line; a relay holds more than its jobs; a shim pid that came round again named one element for two; two
  tests of the escape reader were red.

The second design and its code, `089f1621a`: 2 High, 6 Medium, 1 Low, each reproduced and fixed in the same change, each with a cell.

- High: `FD_ISSET` ran on every program's `pselect` set, and a fortified build aborts on one wider than 1,024 (rc 134). Only a make on our pool is looked into.
- High: ninja's wait ended at the first line any job printed: 7 us of 3.0 s.
- Medium: a proxy's tokens under `--plan` read as held; a farm's loans did not; under `--jobserver-subpool off` no make wrote a row; a make ended by TERM or HUP wrote none and its element read
  "offered, not drawn"; a relay's one release of three tokens closed one of three; the reader was quadratic in one holder's open rows.
- Low: 0.75 KB kept for each client that ended (771 MB at a million). They are folded by sandbox as they pass.
- It held: cancellation, EINTR and `vfork`; make's re-exec; every token home on the three makes; `/dev/full`; 300 sub-makes in 0.53 s against 0.52 s. Not tried: 32-bit, make 4.0 and 4.1, a clock step.

The second pass, on the repairs (`57ce99ae0`): 0 High, 2 Medium, both fixed. A make that a signal ended wrote no wait for the call it was in (73 us of 2.0 s); an old capture's pin whose sandbox
nothing names still refused the advice to nobody (`UX-3941`). It held: ninja's implicit slot, console pool and a regenerated `build.ninja`; TERM, INT, HUP, QUIT and two of them in a row, one end each
and every token home; 3,000 random spans; a million clients in 52 MB.

The third pass, on the head joined with round 335's gate and wrappers (`2fc65af6a`): 0 High, 0 Medium, 1 Low, fixed: a tool whose last row did not fit on a full disk was reported as killed. It held: 1,104 make
cells and 432 of ninja and signals, slot time within 0.25 token-seconds of the pool; a ledger that refuses rows, a full stderr and a refused pool never failed a build.

A fourth pass, on the reader after Codex's three findings (`00f3492da`): 0 High, 3 Medium, 4 Low, one class: a sum that lacks something read as whole. Fixed by one rule: such a sum is "at least" (`≥`, `at_least`),
or null where nothing was measured. That covers a tool with no end, a gap of the ticks (`pool_uncounted_us`), a token that moved between two ticks and a lost second row, whose clock was used for all.
Left, Low: where a make in a sandbox no one names held slots, the elements that joined can still read "offered, not drawn"; to blank them all for one such make would hide more than it tells.
It held: 4,000 random ledgers against a brute-force integral; a million scheduler rows in 2.0 s and 246 MB (a build has some thousands).

## Outcome (round 334, 2026-12-27)

**The gap.** On two makes sharing a pool of 4, `plane2.json` said nothing of either: `jobserver_holds` and `jobserver_waits` empty, both elements "offered, not drawn".

**The close**, the run in `tests/fixtures/two_makes_one_pool`, `bga analyze`:

```text
  element  joined  peak/max-jobs  verdict             slots  slot-s  slot wait
  h.bst    yes               0/4  drew                    3   42.03      7.00s
  w.bst    yes               0/4  offered, not drawn      0    0.00      3.01s
  Held slots longest: h.bst 42.03 slot-s
  Waited longest for one: h.bst 7.00s, w.bst 3.01s
  Slots unused: 42.55 slot-s, 0.37 of it while a tool that uses the pool ran and 42.19 while none did
```

The vault lacked 40.4 token-seconds in the same run, by ticks of 0.25 s. The page's pool chapter draws the same figures from the schema; no viewer code changed.

| mutation | reddened |
|---|---|
| the gate looks into any program's `pselect` | 3 |
| make's wait not timed; ninja's ends at the first poll | 3, 3 |
| no end written at a signal with tokens out, with none, at exit; the wait that it ended dropped | 3, 3, 15, 3 |
| a sub-make under a minted pool counted; `off` leaves the make no name | 3, 3 |
| a token given back not counted, by make, by ninja | 6, 3 |
| a farm's loans left out; `--plan`'s proxies read as held; the scheduler's tokens as drawn, or as unnamed | 1, 1, 2, 2 |
| a release closes one acquire; a relay's refill is a wait | 3, 4 |
| a client with no end read as ended; the idle split said beside one | 5, 1 |
| the wall clock's lead ignored; far ticks read; spans not joined | 1, 1, 1 |
| the shim's tag before the sandbox's name; a pid of two sandboxes names one | 1, 1 |
| a held token is not `drew`; a killed client reads "offered, not drawn" | 1, 1 |
| the page's list of waits left empty | 1 |
| slot time under a name that is no element taken as named; an unknown wait beside a measured zero read as zero; a wait known in part not said to be | 1, 1, 1 |
| the scheduler's tokens taken off for time no tick counted; what a gap hides told as none | 3, 1 |
| a zero beside a tool that wrote nothing; a sum short of one not said to be; a gap of the ticks unsaid | 1, 1, 1 |
| a tick's lower end for what lay unused; the first tick's clock for all | 2, 1 |
| the report silent on a wait, on time no one counts, on a killed tool | 1, 1, 1 |

**The verifier**, on `6c770bf09`: a run of its own (a fake `bst`, real `bwrap`, a pool of 4) gave 17.01 s held and 4.00 s waited against 1.00 s and 2.00 s, named so in the text and on the page. Its findings, all fixed:
types that pyright refused, two documents and the context map not brought along, "a make or ninja" said of wrapped tools too, slot time printed as plain seconds, and no guard on the page.

**The acceptance run**, then with the mutation: in `jobserver_verdict`, `if held or (peak` is `if (peak`.

```text
$ python -m pytest -q -n0 tests/unit/test_the_slots_an_element_held_are_named.py \
    tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py tests/unit/test_the_page_names_who_held_a_job_slot.py
74 passed in 85.61s
$ python -m pytest -q -n0 --tb=line tests/unit/test_the_slots_an_element_held_are_named.py
E   AssertionError: a held token is drawn, on a pool no wider than max-jobs too
FAILED ...::test_the_report_names_the_holder_and_the_waiter_of_a_real_run
1 failed, 52 passed in 74.72s
```

Codex on PR 576, both fixed: slot time under the shim's tag was told by no line, and a wait measured in part (a make with its own `-jN`) read as the whole. `waits_unread` counts those now.
Its second read, fixed: the scheduler's holds were taken off whole, a gap of the controller's ticks with them. They are taken over the counted time, `gap_us` says the rest, and slot time no element has is null where a gap hides it.

**Deviation:** the row asked for what is recorded to be shown. Nothing was recorded for make and ninja, so they record it now: a new capture is needed. cargo and rustc still keep no count.
