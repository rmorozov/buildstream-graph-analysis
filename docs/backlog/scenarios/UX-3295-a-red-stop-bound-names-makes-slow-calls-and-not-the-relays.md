# UX-3295: a red stop bound names make's slow calls and not the relay's

**Priority:** Low | **Status:** 🟢 Done | **Found by:** round 291, CI on #517 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

`UX-2697` moved the ledger and stderr to memory and closed. `J4` has redded once since, with nothing in the message to say why:

```text
job 159365281995, 921a8efba, green on 092c65910:
4.4.1 between seed bytes 4 stall (adaptive): J4, make waited 0.1202 s in the stop, 0.0023 s its own stall,
0.0000 s its tree on a run queue; its calls over 15 ms from there: []
```

Make ran under the hook that #517 changes, but had no slow call; the relay is static, so no hook is in it. 25 runs of the three stall
cells on that head and 25 on main, beside four busy processes: 75 stops each, the longest wait 0.23 ms and 0.24 ms, none red.

**Second sighting**, 2026-12-25, main `aa8cbf58f`, bst-tests on 24.04, job 160264585086: the 4.4.1 chain with a sub-make killed, waited 0.144 s, its slow calls `[]`.
Here 40 of 40 passed, there and on `0e8e0747d`.

## Decomposition

surfaces: `_slow` and the `J4` message in the test; the relay's events in `tests/minted_fault.py`
inputs: a relay held in one call inside the stop; a clean stop
track: judgement

## Required Fix

On a red `J4`, name the relay's state across the wait as make's is named: its calls over 15 ms, or that it was runnable or asleep.

## Out of Scope

The bound itself.

## Acceptance Test

A relay held 100 ms in one call inside the stop reds `J4` and the message names that call; a mutation that drops the relay's part reddens it.

## Outcome (round 328, 2026-12-26)

**Premise:** held. The walk's driver now reads each attach relay every 5 ms while make waits in the gate: its state, its call and the kernel function it
is in. A red `J4` names every one that lasted 15 ms, and says when the driver itself did not run for as long.

```text
J4, make waited 0.1127 s in the stop, 0.0025 s its own stall, 0.0000 s its tree on a run queue; its calls over 15 ms from there: [];
its relays' states as long, while it waited: [('relay 14429', 't in read (ptrace_stop)', 0.1044)]
```

| # | mutation | reddened |
|---|---|---|
| M1 | the relays' part dropped from the message | `test_a_red_stop_bound_names_what_the_relay_was_in`, both cells |
| M2 | the driver reads no relay | the same, both |
| M3 | the driver 30 ms late to its first read and not said | the same, both |

**After the first CI run:** the guard was red once on a loaded runner: the driver missed 0.0192 s, and said so, and the relay's 0.089 s was under the
guard's flat 0.09 s. A driver made 30 ms late reddens that form in both cells. The stall is now 0.3 s, and the relay's time and the driver's named gaps
together cover it but for one unnamed gap under 15 ms at either end: green with the late driver.

**Left:** why the two CI runs waited 0.12 s and 0.14 s. The next red one says it.
