# UX-1700: a signal pending at the teardown's restore leaves a forwarding handler in place

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-193 breaker (`maskstorm.py`, `dense.sh`, /mnt/project-files/round-193-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py

## Motivation

`_given_back` (`tools/jobserver/shutdown.py`) gives the mask back, then restores SIGINT, SIGTERM and SIGHUP in that
order. A SIGINT pending from the block raises at the next `signal.signal` call, so the later signals keep a closed
guard's `_on`, which forwards to the handler it replaced. `maskstorm.py` (caller handler on all three, caller mask
{SIGUSR1}, 300000 guarded blocks, a dense SIGINT-only storm): 81909 of 300000 blocks end with SIGHUP still `_on`
(67653 SIGTERM too). On base 02686548 it was 21094 of 300000, under a different delivery rate (291035 vs 397788
signals). The mask came back exactly in every block, and nothing was lost: each forward reached the caller's handler.

## Decomposition

surfaces: `_given_back` in `tools/jobserver/shutdown.py`
guards: a SIGINT pending, or arriving, while the handlers are restored
gap: the restore stops at the first raise; what it left forwards rather than being the caller's own
track: judgement — mask during the restore, or restore in a `_completed` loop

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6.

```text
Route:     `_given_back` restores with `_on` still recording and SIGINT last (a pending signal runs under the old
           handler before the new one is swapped in), in a `_TRIES` retry loop like `_completed`, and sets
           `closed = True` in its `finally` after the loop; `_signals_held` restores in the same order.
           Measured maskstorm.py/dense.sh INT 20: main 5999 of 50000 left `_on`; prototype 0 of 300000.
Rejected:  restore under a mask (brings back UX-1649's window with a second thread alive); `closed` before the
           restore (today: the first forwarded raise cuts the restore off).
Files:     tools/jobserver/shutdown.py, tools/jobserver/_io.py, UX-1649's walk file; retire two restore tests the walk
           covers.
Guard:     UX-1649's walk: under SIGINT hits each of SIGINT/TERM/HUP ends the caller's handler; under mixed hits no
           open recorder is left installed.
Mutation:  restore in `_DEFERRED` order (SIGINT first); `closed` set before the loop. Each red.
Class:     product
Invariant: after the teardown each deferred signal holds the caller's handler, never a recorder no one reads.
Split:     second commit of the UX-1649 track.
```

## Required Fix

After `_teardown_signals` ends, each of SIGINT, SIGTERM and SIGHUP is the caller's own handler, under any SIGINT
storm on the main thread.

## Out of Scope

A second thread taking the signal (`UX-1649`).

## Acceptance Test

`maskstorm.py` under `dense.sh PID INT 20`: 0 of 300000 blocks end with `_on` installed. Mutation: restore without
the fix (red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held — the restore stops at the first raise; 1939 of 50000 storm blocks on main end with `_on` left.

### The gap, measured

```text
$ R=/mnt/project-files/round-202-breaker/teardown      # README.txt there; ROOT is the tree under test
$ bash $R/runms.sh <ROOT> 50000 INT                  # maskstorm.py (`_teardown_signals`) under dense.sh, nice 10
main 973fd4d6:  {'ok': 48061, 'ok-mask': 1939, 'SIGTERM left as closed guard': 1471, 'SIGHUP left as closed guard': 1939, 'SIGINT left as closed guard': 51}
UX-1649's tip:  {'ok': 44629, 'ok-mask': 5371, 'SIGTERM left as closed guard': 4453, 'SIGHUP left as closed guard': 5371, 'SIGINT left as closed guard': 738}
$ bash $R/runheld.sh <main> 50000 TERM; ... INT     # `_signals_held`: main swaps no handler, so leaves none
{'ok': 49880, ..., 'mask': 120}      {'ok': 49900, ..., 'mask': 100}      (UX-1649's mask)
$ python3 -m pytest -q tests/unit/test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py   # on UX-1649's tip
E   AssertionError: 137 runs: ["main one SIGINT at 107: not the caller's: ['SIGINT', 'SIGTERM', 'SIGHUP']", ...
E   AssertionError: 127 runs: ["thread one SIGTERM at 33: swallowed: ['SIGINT']", ...
10 failed, 10 passed in 2.26s      (64-200 runs per case)
```

A single SIGINT at `_given_back`'s first restore left all three on `_on`; in `_signals_held` one TERM or HUP
during the swap left SIGINT on a recorder no one reads.

### After

```text
$ bash $R/runms.sh <this commit> 300000 INT      # twice
{'ok': 300000, 'raised None': 234832, 'raised KeyboardInterrupt': 65168} delivered {'SIGINT': 77261}
{'ok': 300000, 'raised None': 248559, 'raised KeyboardInterrupt': 51441} delivered {'SIGINT': 59892}
$ bash $R/runheld.sh <this commit> 50000 TERM; ... HUP; ... INT
{'ok': 49980, ..., 'SIGINT left as _Held._on (closed: forwards)': 20, 'SIGHUP left as _Held._on (closed: forwards)': 13}
{'ok': 49995, ..., 'SIGINT left as _Held._on (closed: forwards)': 5}      {'ok': 50000, ...}
$ python3 -m pytest -q tests/unit/test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py
3.12.3: 20 passed in 2.49s    3.13.18: 20 passed in 2.27s    3.14.6: 20 passed in 1.93s
```

`_given_back` restores while `_on` still records, SIGINT last, in a `_TRIES` loop, and sets `closed` in its
`finally`; `_signals_held` swaps in `_Held._on`, which records until `closed` and then forwards to the handler it
replaced, and restores the same way (`_RESTORE_TRIES`). A handler a storm leaves in place is a closed one that
forwards: 0 of 600000 teardown blocks left one, 0 of 150000 held blocks an open one. Named, not held: a raise on
every one of the `_TRIES` restores of one signal leaves the signals after it in the order (SIGINT last) on closed
forwarders, since each try restarts the order; and `_teardown_signals`'s own entry retry, cut after a partial
swap, leaves SIGINT on an open `_on` under a second-thread storm of all three (25 of 191 runs, 26 on main) - so
that storm runs on the main thread for `_teardown_signals`, in both modes for `_signals_held`. 3.12 and 3.14
print `Exception ignored in: <generator object _teardown_signals>` after the summary: generators the walk's runs
dropped, closed by the session's last collection (a full `gc.collect()` per run removes them at 131-200 s).

### Mutations verified red and reverted (11; 3.13.18 and 3.14.6 alike)

| # | mutation | reddened (of 20) |
|---|---|---|
| N1 | `_given_back` restores in `_DEFERRED` order (SIGINT first) | 2: sigint-teardown_signals |
| N2 | `guard.closed = True` before the loop | 4: sigint, mixed teardown_signals |
| N3 | `_given_back`'s retry `range(_TRIES)` -> `range(1)` | 2: mixed-teardown_signals |
| N4 | `_signals_held` restores in `_HELD` order | 2: sigint-signals_held |
| N5 | `_signals_held`'s retry -> `range(1)` | 2: mixed-signals_held |
| N6 | `closed` never set (`finally: pass`) | 2: storm of all three, teardown_signals |
| A15 | `_on`: `if self.stepping:` (a closed guard records) | 2: storm of all three, teardown_signals |
| H1 | `block.closed` never set | 2: storm of all three, signals_held |
| H2 | a `held.append` lambda as the recorder | 2: storm of all three, signals_held |
| H3 | `_Held._on` records when closed | 2: storm of all three, signals_held |
| M3 | (UX-1649) `_signals_held`: `SIG_BLOCK` above `try:` | 4: caller's-mask, signals_held |

Retired from `test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py`, each read on main 973fd4d6:
`test_a_signal_during_the_handler_restore_leaves_no_handler_swapped` and
`test_a_signal_another_thread_took_during_the_restore_still_restores_everything` both redden there under A15 and
under `guard.closed` never set - here A15 and N6, which the walk reddens. On this commit their raise follows
SIGINT's restore, now last: both stay green under N1, N2, N3 and N6.

### Deviation from the Required Fix

`_Held`, not the Decision's lambda: H2 is that lambda, an open recorder under a main-thread storm.

