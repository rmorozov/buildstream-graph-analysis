# UX-1880: a SIGINT after admission's stop drain read returned loses the tokens it read

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1644` | **Found by:** the round-205 `UX-1644` track's walk, interrupt after a read | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_each_breaker_find_replays_under_the_harness.py` — the pin, flipped when this lands

## Motivation

`_drain_into_unsent` (`tools/jobserver/_io.py`) reads a proxy into a local, then books it to `unsent`. A SIGINT
whose handler raises after `os.read` returned and before the booking loses every byte read: CPython consumes it
(`UX-1644`'s 400 trials). `AdmissionBroker.stop` runs it under `interrupts.step()`, where the first interrupt raises.
One grant in a.bst's admission proxy, its shim gone, the interrupt after the stop's first drain read:

```text
# test_1880_...'s schedule run bare: probe.py, round-205 scratchpad agent-a7a8748cfecee1747, interrupt lists cut
admission end interrupt -> green
admission end interrupt-after -> books {'V': 2, 'P': 0, 'H': 0, 'U': 0, 'D': 0, 'O': 0, 'X': 0, 'MS': 0} sum to 2, pool 3
$ python3 -m tests.jobserver_harness 0 1000 --release UX-1880
15 red of 1000      # every one `books ... sum to`, each after-interrupt at `_read_tokens < _drain_into_unsent`
```

Each of the 15 sums exactly one token short of `pool + M - S` (seed 938 reads `sum to 10, pool 9` with `MS` 2).

## Decomposition

surfaces: `tools/jobserver/_io.py` (`_drain_into_unsent`)
guards: `test_1880_...` flipped; the walk with this row's keep-out released
gap: the read and its booking are two steps a signal can land between
track: judgement

## Required Fix

`_drain_into_unsent` books what each read took before a signal's handler can raise - the read and its booking one
step, as `_send_home` holds its write and its booking (`_signals_held`, `UX-1650`).

## Out of Scope

`Broker._drain_proxy` (`UX-1881`). An interrupt before the read (already green).

## Acceptance Test

The pin's schedule passes, flipped to assert it does, and `UX-1880` leaves `Harness.kept_out`; `python3 -m
tests.jobserver_harness 0 1000` is 0 red, seed 938 among them. Mutation: the booking after the read again (red).

## Outcome (round 248, 2026-12-23)

Closed by `UX-2611`: `_drain_into_unsent`'s one caller was `AdmissionBroker.stop`, and both are deleted, so the read and
its booking it named no longer exist. The pin, its schedule and the walk's keep-out for this row went with them.
`Broker._drain_proxy`'s twin of it stays open as `UX-1881`.

No mutation of its own: the code is deleted, and `UX-2611` holds the refusal's table.
