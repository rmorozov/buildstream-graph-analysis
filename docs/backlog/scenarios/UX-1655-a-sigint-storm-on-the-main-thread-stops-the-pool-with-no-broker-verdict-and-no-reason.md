# UX-1655: a SIGINT storm on the main thread stops the pool with no broker verdict and no reason

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker pass on the integrated round, 2026-12-04 (`poolstorm5.py`, `early.py`, /mnt/project-files/steward-breaker-2026-12-04/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The tracer calls `pool.stop()` on its main thread (`tools/bst_native_build_tracer.py:3216`, the `finally` after the
build's `KeyboardInterrupt`). A SIGINT while `_teardown_signals` is being built is caught as `early`
(`tools/jobserver/shutdown.py:50-69`) and the block runs unguarded; a later one raises in `Broker.stop`, the next out
of `_step`'s except at the error-row append (`shutdown.py:183`). `_begun['broker']` is set, so `Pool.__exit__` never
retries. `poolstorm5.py`: 5 of 136 real storms ended with no broker final row and no reason. `early.py early` (three
real `os.kill`s) reproduces it every run; mode `none` writes both rows. This is the signature `UX-1648` attributed to
an unreachable thread: the stopper is the main thread and a real signal reaches it.

## Decomposition

surfaces: `_teardown_signals`, `PoolShutdown._step` and `Pool.__exit__` in `tools/jobserver/shutdown.py`
guards: SIGINT as the guard is built, in `Broker.stop`, and at the error-row append, on the main thread
gap: an `early` signal leaves the block unguarded and `_begun` blocks the retry
track: judgement — which step owns the retry after a raise at its own error row

## Required Fix

Stop ends in a verdict or a reason under any SIGINT sequence: an `early` signal keeps the block guarded, and a raise
at the error-row append leaves the step retryable by `__exit__`.

## Out of Scope

The mask leak with a second thread alive (`UX-1649`); the tracer's own death before the copy (`UX-1590`).

## Acceptance Test

`early.py early`: the ledger holds the broker's error row and final row. Mutation: drop the `early` guard (red).

## Outcome (round 193, 2026-12-04) — 🟢 Done

**Premise:** held — `early.py early` (three real `os.kill`s on the main thread) ends with no broker row.

### The gap, measured

```text
$ python3 early.py early <tmp>      # /mnt/project-files/steward-breaker-2026-12-04/, main 02686548f
final/error rows [('final', 'controller', 'a broker owns the audit: its final row carries the verdict')]
```

### After

```text
$ python3 early.py early <tmp>; python3 early.py all <tmp>
final/error rows [('final', 'controller', ...), ('error', 'broker-stop', None), ('final', 'broker', "a pool worker's stop() raised: ...")]
final/error rows [('final', 'controller', ...), ('error', 'broker-stop', None), ('final', 'broker', "a pool worker's stop() raised: ...")]
```

There are two layers, and each one alone makes `early.py` green:

- **The guard resumes.** `_swapped_in` builds the guard so that running it again resumes the work: the caller's
  mask is read once, and each handler is saved before it is swapped. `_teardown_signals` runs it up to `_TRIES`
  times and re-raises the first interrupt at the block's end, so an `early` signal no longer leaves the block
  unguarded.
- **The rows are retried.** `_step` keeps `(offset, error)` in `_unrecorded` and writes the rows through
  `_completed(self._record, ...)`. A later `stop()`, the one `Pool.__exit__` runs, writes whatever is still
  unrecorded. `_written_since` checks the ledger first, so each row lands once.

The judgement: the *rows* are what is retried, never `worker.stop`. A second `Broker.stop` would settle twice.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | guard install tried once (`range(1)`) | `test_an_interrupt_as_the_guard_is_built_still_guards_the_block`, 1 |
| A2 | no later record (`elif False:`) | `test_a_raise_at_the_error_rows_append_leaves_the_rows_to_the_next_stop`, 1 |
| A3 | A1 + A2 + no in-step retry | all three, including the real-signal `test_three_real_sigints_...`, 3 |
| A4 | the entry's interrupt not re-raised (`raise early` dropped; the blind verifier's find) | `test_the_interrupt_as_the_guard_is_built_is_raised_once_the_block_ends`, 1 |

The real-signal test alone stays green under A1 or A2 alone, because the other layer covers it. That is why each
layer has its own guard.

### Deviation from the Required Fix

The retry is owned by `PoolShutdown` (`_unrecorded`), not by letting `__exit__` re-run the step.
