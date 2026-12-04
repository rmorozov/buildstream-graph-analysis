# UX-1651: a ThinLTO link's backends take their width from the pool, one backend per token

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1483` | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

lld 22 has no jobserver client (`UX-1483`), so the wrapper pins it statically at exec: `--threads=<held + 1>`.
lld >= 21 can instead hand each ThinLTO backend to an external distributor (DTLTO, `--thinlto-distributor=`),
run through `ExecuteAndWait` with lld's environment and fds (`llvm/lib/LTO/LTO.cpp:2596`, 22.x). A distributor
that holds one token per backend makes the width follow the pool. Prototype, `make -j4` beside two CPU burners,
12x400-function fixture, clang/lld 22.1.8 pins:

| arm | peak runnable | distributor width, burners alive / after |
|---|---|---|
| in-process `--thinlto-jobs=all` | 6 on 4 tokens | — |
| static pin at 2 | 4 | 2 / 2 |
| DTLTO, make 4.4 `fifo:` / make 4.3 pipe | 4 (p95) / 4 | 2 / 4 |

Output byte-identical to in-process (`af5e77e6…` both); CPU 40.0 s vs 42.3 s at `-j4`.

## Decomposition

surfaces: a `dtlto` subcommand of `tools/jobserver/client/token.c` (the sandbox has no Python, `UX-918`)
guards: `fifo:` and `R,W` auth; `make -j1` (no auth, serial); no `MAKEFLAGS` (nproc); a failing backend; an
empty `common.args[0]` (direct `ld.lld` with no remote compiler)
track: judgement — a JSON reader for the five-field schema in C, and the slot rule

## Required Fix

`bga-token dtlto [--compiler PATH] JSON`: run job 1 on lld's implicit token; read one token per further job;
a finished job's slot starts the next pending job, and a token goes back only when none is pending; exit non-zero
if any backend failed. `--compiler` fills an empty `common.args[0]`. Ledger each acquire like `run`.

## Out of Scope

Choosing when to use it (`UX-1652`); the reading (`UX-1653`); remote distribution.

## Acceptance Test

Under make 4.4 and make 4.3 at `-j4` with two burners, the distributor's width while they run is <= 2 and the
link's output equals the in-process one byte for byte. Mutations: never return a token (the pool drains, make
reports it); take a token for job 1 too (width 3 beside two burners) — both red.

## Outcome
