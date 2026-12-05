# UX-1881: a SIGINT after the broker's stop drain read returned loses the proxy's tokens

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1644` | **Found by:** the round-205 `UX-1644` track, a scripted schedule beside the walk | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_each_breaker_find_replays_under_the_harness.py` — the pin, flipped when this lands

## Motivation

`Broker._drain_proxy` (`tools/jobserver/broker.py`) reads a proxy in bulk into `got`, then books it as `drain_back`
or surplus. A SIGINT whose handler raises after `os.read` returned loses every byte that read took. Broker.stop's
drain runs under `interrupts.step()`, where the first interrupt raises. a.bst's proxy lent 3, its sandbox exited,
the interrupt after the stop's first drain read:

```text
# test_1881_...'s schedule run bare: probe.py, round-205 scratchpad agent-a7a8748cfecee1747, interrupt lists cut
broker end interrupt -> green
broker end interrupt-after -> books {'V': 0, 'P': 0, 'H': 0, 'U': 0, 'D': 0, 'O': 0, 'X': 0, 'MS': 0} sum to 0, pool 3
$ python3 -m tests.jobserver_harness 0 1000 --release UX-1881
0 red of 1000
$ python3 -m tests.jobserver_harness 1000 4000 --release UX-1881
0 red of 3000
```

Released, the walk lands 60 after-interrupts in `_drain_proxy` over seeds 0-999, every one at an empty proxy
(`drainbytes.py`, same scratchpad); the keep-out is by the signature - a drain read whose fd holds bytes - so those
still land.

## Decomposition

surfaces: `tools/jobserver/broker.py` (`Broker._drain_proxy`)
guards: `test_1881_...` flipped; the walk with this row's keep-out released
gap: the read and its booking are two steps a signal can land between
track: judgement

## Required Fix

`_drain_proxy` books what each read took before a signal's handler can raise - the read and its `_move` one step,
as `_send_home` holds its write and its booking (`_signals_held`, `UX-1650`).

## Out of Scope

Admission's drain (`UX-1880`). `_drain_proxy` in a tick, on the broker's own thread, where no SIGINT lands.

## Acceptance Test

The pin's schedule passes, flipped to assert it does, and `UX-1881` leaves `Harness.kept_out`; `python3 -m
tests.jobserver_harness 0 1000` is 0 red. Mutation: the booking after the read again (red).

## Outcome
