# UX-3961: a capture stops, or says the wrong thing, just before its build starts and just after it ends

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-3779 | **Found by:** rounds 332 and 335's breakers, 2026-12-26, pre-existing (`13addcc87`) but for the report's null block | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_captures_edges_cost_no_build_and_say_what_is_so.py`

**Lows:** `tracer` · stops · `tracer` · message

**Raises:** `bga/findings.py`, `bga/plane2.py`, `tools/bst_native_build_tracer.py`, `tools/jobserver/lifecycle.py`

## Motivation

Four Lows of the tracer, two and two of one effect (`python3 tools/dev_lows.py --group tracer stops`, and `message`):

```text
RLIMIT_NPROC 5 to 8                    the pool starts, then bst cannot; the plain capture builds
a second capture to /dev/stdout        refused, naming a file neither run writes
--jobserver 4, nothing to build        the refused pool is on stderr only: plane2_coverage is null
Ctrl-C in the report of a log > 64 MiB the report's workers print tracebacks
```

## Decomposition

surfaces: `run_traced_build` (`start_build`, `_claimed`), the output lock, the report's coverage block, `_Workers`
inputs: a process limit and a file limit; `/dev/stdout` twice; a build that starts no process; SIGINT to the group
gap: what the capture needs for itself is not given back, or not told, at the build's edges
track: judgement — whether a pool is dropped and bst tried again is a second start of a build

## Decision

```text
Route:     limits: the pool is given back before bst starts where fewer than 64 files or 64 threads would be left beside it; it is tried, not
           read, because a pids limit has no number a process can ask for. One line says so (`UX-3779`)
           the lock: a report on a device locks only the sidecars this run writes, so the refusal names a file it writes
           coverage: a capture that saw no process says so in `plane2_coverage`, with the refused pool beside it
           Ctrl-C: the report's workers start with INT blocked; the parent answers and kills them. TERM and HUP still end them alone
Rejected:  bst tried a second time without the pool: a build may have begun, and it is the user's command
           `getrlimit`: it says nothing of a cgroup's pids limit or of what the user's other processes hold
Files:     tools/jobserver/lifecycle.py
           tools/bst_native_build_tracer.py
           bga/plane2.py
           bga/cli.py
           bga/findings.py
           bga/compare.py
           tests/unit/test_a_captures_edges_cost_no_build_and_say_what_is_so.py (new)
Size:      about 120 lines, 230 of tests
Guard:     the new file: `RLIMIT_NPROC` 4 to 12 and `RLIMIT_NOFILE` 18 to 29 beside the plain capture; one cell for each of the other three
Mutation:  no room asked for; every sidecar locked; the workers started unblocked; the coverage null
Class:     product
Invariant: a build that the plain capture runs is run with `--jobserver` too, with a pool that is whole or with none
Proof:     may the probe itself cost the build: its files and threads are gone before bst starts, 6 to 8 ms
           may a worker outlive the capture: a terminal's INT raises in the parent, and `close` kills each with KILL
Question:  the merge is the owner's: a pool is dropped where it was tried
```

## Attacks

A breaker's two passes over the design and the code, 2026-12-27: no High. "Changed" is the design's answer above.

- SIGINT as `_signals_blocked` begins: HUP, INT and TERM stay blocked, 9 of 14,177 - failed, changed: 0 of 13,934; with a second thread in the process still 113 of 13,570, and a capture has none there
- TERM or HUP to the group of a caller with no signal owner: the worker runs on - failed, changed
- a capture at `RLIMIT_NOFILE` 30 to 128 and `RLIMIT_NPROC` 14 to 80, 14 values each, beside the plain one: every build ran - held
- the pool alone at 1,024, 256 and 100 files, 1,024 and 100 processes, 400 MiB of address space, a 64 KiB stack: kept - held
- INT, TERM, HUP, INT twice and QUIT with three workers running: the exits of main, no live worker, no traceback - held
- a fork loop of the same user beside 20 pools at `RLIMIT_NPROC` 60 to 68: no fork refused - held

## Required Fix

A build that a plain capture runs is run with `--jobserver` too, and each of the other three says what is so.

## Out of Scope

A host where the plain capture cannot start `bst` either.

## Acceptance Test

`RLIMIT_NPROC` from 4 to 12: each value where the plain capture builds also builds with `--jobserver 4`. One cell for each of the other three.

## Outcome (round 341, 2026-12-27) — 🟢 Done

```text
$ python3 -m pytest -q -n 3 tests/unit/test_a_captures_edges_cost_no_build_and_say_what_is_so.py
18 passed
$ # mutation: no room asked for
4 failed, 14 passed in 26.84s
```

**The gap, measured.** On main, over the fake `bst`: at `RLIMIT_NPROC` 5 to 8 the plain capture builds and `--jobserver 4` ends 1 with `BlockingIOError`; at `RLIMIT_NOFILE` 21, 22, 25 and 27 the same.

**The close, measured.** Each limit at which the plain capture builds builds with `--jobserver 4` too. The pool is refused, with one line, up to `RLIMIT_NPROC` 66 and kept from 68; the breaker's 28 whole
captures between 14 and 128 of either limit all built. The room is asked for in 6 to 8 ms.

| mutation | reds |
|---|---|
| no room asked for | 4 of 18 |
| every sidecar of a device locked | 4 of 18 |
| the workers started unblocked; TERM and HUP kept from them too | 1; 2 of 18 |
| the coverage null; a block of no process taken for a measured one | 2; 3 of 18 |
| `compare` takes any block for Plane 2 | 1 of 18 |
| the signal mask read as it is set | 1 of 18 |

At the lowest limit where the plain capture builds it does so by chance under load (9 of 20 with six burners), so the guard's sweep starts one above.

**The verifier's finding.** The workers kept TERM and HUP blocked, so those of a report made with no owner of its signals outlived it. They take both again as they start.

**Deviation from the Required Fix.** A build that needs more than 64 processes beside the pool, on a host that leaves it just that, still meets its limit: what a build will need cannot be known before it starts, and
it is not started twice. A pool is dropped where it was tried, so the merge is the owner's.
