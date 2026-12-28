# UX-2964: a signal that a helper thread took waits for the main thread's poll

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** #496's CI, twice, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · signal

**Guard:** `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`

## Motivation

The kernel may give a process's signal to any thread that does not block it, and after a SIGSTOP and a SIGCONT it is the first to run.
Python runs the handler on the main thread alone, which hears of it when its poll ends (`POLL_S`, 0.25 s). Two Ctrl-Cs 1.0 to 1.25 s apart
are then under `PAIR_S` and count as one; a third works. A fake `bst` that ignores SIGINT, two presses, the first sent with `tgkill`:

```text
main thread   gap 1.2   second press not counted 0 of 36   handler late by at most 0.000 s
other thread  gap 1.2   second press not counted 9 of 58   handler late by at most 0.245 s
other thread  gap 1.45  second press not counted 0 of 68   handler late by at most 0.250 s
```

A process stopped with a SIGINT queued, whose main thread polls for 1.5 s: the handler was late in 7 of 12 runs with three other
threads, and in 0 of 36 with SIGINT blocked while they start.

## Decomposition

surfaces: every `threading.Thread` a capture starts, in `tools/bst_native_build_tracer.py`, `tools/bga_snapshot.py` and `tools/jobserver`
inputs: a thread that starts a child, which inherits its mask; a signal that comes while a thread starts
gap: a helper thread blocks none of the owner's signals

## Decision

`Route:` a thread takes the mask of the one that starts it, so the starter blocks SIGHUP, SIGINT and SIGTERM, starts it and puts its own mask back: one
helper, `quiet_start(thread)`, used at every thread of a capture. A signal that comes in between is pending and delivered to the main thread at the
restore. A child gets the mask of the thread that starts it, so a helper thread starts one through a launcher that
gives the three back and execs: the pid, its start time and its session are the child's own.
`Rejected:` blocking in the thread's first line: a signal can come before it. `preexec_fn`: it is not safe beside threads. Giving the mask back around the `Popen`: the first attack below.
`Files:` `tools/process_tree.py`, `tools/jobserver/_io.py`, `tools/bst_native_build_tracer.py`, `tools/bga_snapshot.py`, `tools/sandbox_daemons.py`,
`tools/cache_servers.py`, `tools/cache_watch.py`, `tools/bst_show_beside.py`, `tools/jobserver/controller.py`, `tools/jobserver/broker.py`
`Guard:` `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`: a stopped capture's SIGINT 50 of 50, every live thread's `SigBlk`, a helper's
child's `SigBlk`, and a sweep that no `Thread(...).start()` stands outside the helper
`Mutation:` start one thread plainly; do not restore; start the show without the launcher
`Class:` product
`Invariant:` while a capture runs only its main thread can take the three; the main thread's mask is the same after a start as before it, whether or
not the start raised; no child inherits the block
`Proof:` the fake `bst` harness: SIGSTOP, SIGINT, SIGCONT, 50 times, and `/proc/self/task/*/status` of a real capture

## Attacks

- High: a helper that gives the three back around its `Popen` can be handed one there: 4 of 50 late, by 0.210 s at most, with a helper that starts children
  in a loop; 0 of 50 with the mask kept. Taken: the mask is kept, and the child is started through a launcher that gives the three back to itself and
  execs.
- Medium: a handler that raises at the restore, before the caller stored the thread. Taken where a caller joins it; a sampler's is a daemon the process takes with it.
- Low: a sweep for `Thread(...).start()` misses the lists. Taken: the sweep reads every `Thread(` a capture can reach, by AST.

## Required Fix

A capture's helper threads block SIGHUP, SIGINT and SIGTERM, and what they start does not inherit that mask.

## Out of Scope

`PAIR_S` itself.

## Acceptance Test

A capture stopped, sent a SIGINT and continued handles it within 0.1 s, 50 of 50, and a child that a helper thread starts blocks none of the
three. A mutation that leaves one thread's mask as it was reddens the first (container).

## Outcome (round 299, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
a SIGHUP while a helper thread is awake     the kernel may hand it to that thread; the main one sleeps on until its poll
threads a capture starts with nothing blocked   the RSS and CPU samplers, the log's gzip, the pool's two, the broker, casd's reader, the cache probe, the unmount
```

### After

```text
each such thread                            starts with every catchable signal blocked, so the main thread is the only taker
a child one of them starts                  gets its mask, SIGPIPE and SIGXFSZ back through `process_tree.unblocked`
a sweep of `tools/`                         finds every thread made started through `quiet_start`, file by file
the guard on 5c050cb6e                      fails at import: no `quiet_start`
```

### Mutations verified red and reverted (7)

| # | mutation | failed |
|---|---|---|
| M1 | one plain thread | 3 |
| M2 | nothing blocked | 3 |
| M3 | the pool's threads plain | 2 |
| M4 | the mask not restored | 4 |
| M5 | restored only after a start that worked | 1 |
| M6 | `bst show` without the launcher | 1 |
| M7 | the launcher leaves SIGPIPE ignored | 1 |

### Deviation from the Required Fix

None. Two older cells sent a signal to the capture's own helper with `tgkill`; none takes it now, so `OPEN_THREAD` gives them a thread that does,
as a library's would, and the poll they guard is still guarded.
