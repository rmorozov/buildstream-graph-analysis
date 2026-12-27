# UX-3779: a pool that cannot start ends the capture before its build

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `pool` · stops

**Guard:** `tests/unit/test_a_pool_the_host_refuses_costs_no_build.py`

## Motivation

A thread that the host refuses, and an inner capture that asks for the BuildStream patch a second time, each end the capture before any build. `UX-2650` settled the same question for the samplers: the build runs and the report says what is missing.

The lines that wait with it: `dev_lows.py --group pool stops`.

## Decomposition

surfaces: `tools/jobserver/controller.py`, `lifecycle.py`, `tools/jobserver/bst_patch.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Decision

```text
Route:     two answers. A pool the host refuses (a thread, a file, a FIFO: `host_refused`: fourteen errnos, `MemoryError` and "can't start new thread") is closed
           whole, wherever that comes before bst starts: in `Pool.__enter__`, at the show beside bst, at the keeper's pipe. The
           build runs as the capture without `--jobserver` runs it: BuildStream's own argv, no pool variable in its environment, the seeded
           ledger gone. stderr says it before the build, the report in `jobserver_refused` and on its shortfall lines.
           An inner `--bst-patch jobserver` stays refused, before anything is emptied: the refusal names the real `bst` to give after `--`
Lender:    a farm thread refused is the farm's loss, not the pool's: `lender.py` reports it as it does a socket it cannot make
Rejected:  a pool with no controller: nothing would audit a token a killed client held, so the build could stop for ever
           a retry: a pids limit does not lift while the build holds it
           the patch without its pool: the patch asks that pool
Kept:      a width past what the pipe holds is the user's number, so it stays a refusal; a modelled run without its pool answers nothing
Files:     tools/jobserver/lifecycle.py
           tools/jobserver/controller.py
           tools/jobserver/broker.py
           tools/jobserver/lender.py
           tools/jobserver/bst_patch.py
           tools/jobserver/_io.py
           tools/bst_show_beside.py
           tools/bst_native_build_tracer.py
           bga/plane2.py
           bga/schemas.py
           bga/disclosure.py
           tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py
           tests/unit/test_a_pool_the_host_refuses_costs_no_build.py (new)
Size:      about 160 lines, 230 of tests
Guard:     the new file: each pool thread refused, the show's too, EMFILE at the vault, a full disk at a proxy or the show's latch: rc 0, one line, `jobserver_refused`, no pool
           variable in bst's environment, no FIFO left; the same with `--bst-patch`; and the inner capture's sentence
Mutation:  the guard round each start; the environment kept; the patched argv kept; any error taken for a refusal
Class:     product
Invariant: a build runs with a pool that is whole, or with none
Proof:     may a sandbox see half a pool: every variable that names one is dropped before bst starts, and the shim reads only those
           may a thread outlive it: the controller, started first, is stopped and joined by the same close as any pool
           is anything emptied: the refusal of the patch comes before the first book is touched
Question:  the merge is the owner's: a capture that ended now builds
```

## Attacks

A breaker's pass over the design and its prototype, 2026-12-26: no new High. "Changed" is the design's answer above.

- the show's thread refused with the pool up: the build runs - failed, 126 s and a traceback, on main too; changed (`Route:`)
- the show's latch or the keeper's pipe refused: the build runs - failed, on main too; changed (`Route:`)
- a fault of bga's own (EBADF, a thread started twice) out of the start: raises - failed, it read as a refusal; changed (`host_refused`)
- the advice for an inner capture under two others: the real `bst` - failed, it named the other shim; changed: the first pip script on PATH, quoted
- `Thread.start` refused from the k-th call, k 1 to 8, 31 captures: all built but the first line's
- controller, audit, broker, vault, proxy, tickets refused, 9 captures: rc 0, bst's own argv and environment, nothing left - held
- INT, TERM or HUP at seven points of the start and close, 126 captures: nothing left - held
- `analyze`, `compare`, `view` of such a run: none calls it a pool's - held
- a capture that saw no process has no `plane2_coverage`, so only stderr says it there: accepted, a Low

## Required Fix

Decide for each: the build runs without the pool and says so, or the refusal stays and names the way out before anything is emptied.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

`Thread.start` raising under `--jobserver`, and an inner `--bst-patch jobserver`: the build runs, or one sentence names the way out. Mutation: the guard round the start removed.

## Outcome (round 335, 2026-12-26) — 🟢 Done

```text
$ python3 -m pytest -q -n 4 tests/unit/test_a_pool_the_host_refuses_costs_no_build.py
19 passed in 2.75s
$ # mutation: no guard round the show's start
2 failed, 17 passed in 3.57s
```

**The gap, measured.** The new file on main's `tools/`: `14 failed, 3 passed`. Each refusal ends the capture with a traceback and no build; the show's thread refused
does so after 126 s (the breaker's clock).

**The close, measured.** 19 passed in 5 s, whole captures over the fake `bst`: a thread refused to the controller, its audit, the broker or the show, EMFILE at the vault, a full disk
at a proxy or the show's latch, and with the patch the keeper's pipe too. rc 0, bst's own argv, no pool variable in its environment, one line on stderr,
`jobserver_refused` in the report, no FIFO left. The inner `--bst-patch` stops with 2 and the real `bst`'s path, quoted, the earlier report untouched.

| mutation | reds |
|---|---|
| a refused thread is no refusal | 7 of 39 |
| a refused file is no refusal | 6 of 39 |
| no errno of a filesystem without FIFOs; no `MemoryError` | 1; 1 of 19 |
| any error is a refusal | 3 of 17 |
| no guard at the show; at the keeper's pipe | 2; 1 of 17 |
| the thread kept: controller; broker; show; the farm's error raised | 1 each |
| the pool's variables kept | 9 of 17 |
| the patched argv kept | 1 of 17 |
| the report silent | 9 of 17 |
| the inner refusal gone; the first shim alone passed over | 1 each |

`test_the_pool_owns_its_fds_from_open_to_close.py` held that EMFILE ends the capture: its two cells now build, beside two of a refused thread.
The two Lows of the group end as fixed.

**Deviation from the Required Fix.** None. A capture that ended before its build now builds, so the merge is the owner's.
