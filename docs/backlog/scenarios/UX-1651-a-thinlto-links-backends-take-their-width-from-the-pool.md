# UX-1651: a ThinLTO link's backends take their width from the pool, one backend per token

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1483` | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dtlto_backend_holds_one_token.py`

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

## Decision

The session's, 2026-12-04, after the prototype (`/mnt/project-files/dtlto-2026-12-04/bga_dtlto.py`).

- **Interface.** lld runs `<distributor> <distributor-arg>... <json>`, one argv word per `--thinlto-distributor-arg=`,
  so every option is one `--name=value` word: `bga-token dtlto [--slots=N] [--cap=N] [--compiler=PATH] JSON`.
  `--slots` (default 1) is the slots the caller already holds: lld blocks in `ExecuteAndWait` while this runs, so
  its implicit token, and any tokens a `run` wrapper granted it (`UX-1652`), are this process's to use. `--cap`
  (default `cpus()`) bounds the extra tokens taken. `--compiler` fills an empty `common.args[0]`; an empty one with
  no `--compiler` exits 2 naming it.
- **JSON.** A recursive-descent reader over the whole file: objects, arrays, strings (every escape, `\u` with
  surrogate pairs to UTF-8), numbers, literals. Only `common.args` and `jobs[].args` are kept; the rest is read
  and dropped. Malformed input exits 2 with the byte offset.
- **Pool.** The auth is resolved as `run` resolves it (`last_auth`, `token_check`, `vault_open`). No usable auth:
  `MAKEFLAGS` set means a serial make, width = slots; `MAKEFLAGS` unset means width = slots + cap. An
  `unavailable` row as `run` writes it.
- **Slot rule.** Start up to `slots` jobs on held slots; then, while jobs are pending, take one token at a time
  (non-blocking, polled beside child exits); a finished job's slot, held or taken, starts the next pending job; a
  taken token goes back as soon as nothing is pending. Held slots are never written to the pool.
- **Rows.** One `acquire` and one `release` row per taken token, tool `dtlto`, as `relay` books per token; the
  leak audit (`tools/jobserver/audit.py`) must pair them.
- **Signals and failure.** The same catch set as `run`: a caught signal goes to every running child, nothing new
  starts, all are reaped, tokens go back, then the signal is re-raised. A failed backend stops new starts; the
  running ones finish; exit 1.
- Children get the entry mask and `SIGCHLD` disposition back, and no pool fd (the vault is `O_CLOEXEC`).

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

### The gap, measured

```text
$ cc -static -O2 -o base-token <token.c at 4b56a021d>; base-token dtlto j.json; echo rc=$?
usage: bga-token run --tool T --cap N --budget-ms M -- command [args...]
       ...
       bga-token check
rc=2
```

No distributor existed; in-process lld at `--thinlto-jobs=all` ran 6 runnable on 4 tokens (the Motivation's table).

### The close, measured

Readings: the guard's own helpers (`_make_beside_sleepers`, the real-link test) printed by a scratch script; 16
backends of 0.3 s, two `sleep 1.0` targets holding tokens under `make -j4`; the link: 6 modules x 40 functions,
clang/lld 22.1.8 pins, `make 4.4.1 -j4` beside two `sleep 3` targets, the remote compiler a logging `sh` shim
(the fixture before the review; its timing is below).

```text
make 4.4.1 fifo  auth=fifo: width_while_held=2 width_after=4 backends=16 acquire=3 release=3
make 4.3 pipe    auth=R,W width_while_held=2 width_after=4 backends=16 acquire=3 release=3
lld 22.1.8 out.so     sha256=22df253b80db6332
lld 22.1.8 inproc.so  sha256=22df253b80db6332
lld 22.1.8 dtlto under make 4.4.1 -j4 beside 2 sleepers: width_while_held=2 backends=6
$ python3 -m pytest -n 4 -q tests/unit/test_a_dtlto_backend_holds_one_token.py
17 passed in 5.73s
```

Width with no trusted auth: `make -j1` 2 at `--slots=2 --cap=3`; no `MAKEFLAGS` 3 at `--slots=1 --cap=2`.
A SIGKILLed distributor holding 3 tokens leaves `_HolderTail` owing 3 (sandbox key, `inv` set); SIGTERM: the
4 backends end, none starts, `-15`, all 3 home. `audit.py`'s one-token-a-row rule (a relay's) now also keys
`tool` `dtlto`: before it, the same kill read 1 owed of 3 (`{(pid, 'inv-1651', ...): ('dtlto', 1, '')}`).

### Mutations

`python3 <scratchpad>/mutate.py` - each applied to the tree, the whole guard file (20 tests since the review) run
at `-n 4`, reverted:

| mutation | reddened | count |
|---|---|---|
| M1 never return a token (both give-back loops `r.held--`) | sleepers x2, held slots, failing, kill, none pending | 6 failed, 14 passed |
| M2 take a token for job 1 (`running < slots - 1 + r.held`) | sleepers x2, real link, held slots, serial, failing, kill, ... (bounded waits) | 10 failed, 10 passed |
| M3 one backend past the slots (`<=`: width 3 beside two sleepers) | sleepers x2, real link, held slots, serial, failing, ... | 9 failed, 11 passed |
| M4 `audit.py` keys `dtlto` rows as one holder | kill/signal | 1 failed, 19 passed |
| M5 surrogate pair base `0x1000` | escapes | 1 failed, 19 passed |
| M6 a serial make adds the cap | serial/no-make | 1 failed, 19 passed |
| M7 a failed backend keeps starting | failing backend | 1 failed, 19 passed |
| M8 no signal forwarded | kill/signal | 1 failed, 19 passed |
| M9 give-back loop without `r.held > running - slots` | none pending | 1 failed, 19 passed |
| M10 no `restore(old, chld)` before `execvp` | entry mask and CHLD | 1 failed, 19 passed |
| M11 a refused `acquire` row keeps the token (`== 0 \|\| 1`) | refused row | 1 failed, 19 passed |

### Review answered

The verifier held the code and the guard: M9-M11 stayed green (17 passed) and two readings rested on wall time.

- M9: 4 backends held on a file with none pending; the pool reads 0 and no `release` row until it is removed.
- M10: the backend is `grep` on `/proc/self/status`, no shell; its `SigBlk`/`SigIgn` equal a control `grep`
  run under the same entry (SIGUSR1 blocked, SIGCHLD ignored).
- M11: ledger `/dev/full` under `AUDITED=1`: rc 0, width 1, all 3 tokens home.
- Timing: backends wait on the log's start count (bounded 10 s), the sleepers on a file the 7th backend writes
  or on `out.so`; no reading compares a sleep with a hold. Beside 6 CPU burners on 4 CPUs: 20 passed in 9.79 s,
  7.56 s, 9.74 s; quiet 5.63 s, 5.38 s, 5.21 s.
- Watch 5: the wait polls the vault beside a `signalfd` of the caught set, so a freed slot wakes it at once:
  2000 `/bin/true`, `--cap=3`, dry pool: 20.40 s before, 1.89 s after (`dry.py`, this container).
- Breaker: lld SIGKILLed mid-distribution orphaned the distributor, which took the freed tokens (`p1.py ... SIGKILL`:
  `pool 0 live backends 7`; make 4.4 `p7.py`: peak 7 at `-j4`). Now `PR_SET_PDEATHSIG` = SIGTERM first, and a
  `getppid()` differing from the entry's sends it at once; the catch path ends backends and returns tokens. After:
  `p1.py`: 4 backends started, none after the kill, none alive, pool 3. Guard `..._killed_parent_...`: make 4.4
  `-j4`, `s1` holding a slot, 3 backends held, the recipe shell SIGKILLed: no start after, all gone, pool 3 (3 runs,
  21 passed each). Drop the prctl: `of 4 backends, some started after the kill`, 1 failed, 20 passed. The
  `getppid()` re-check (a parent dead before the prctl) is unguarded: no deterministic way into that window.

Codex on #376: the report's width series (`ledger._held`) still read a distributor's one-token rows as a wrapper's,
`[1, 1, 1, 0]` for three acquires and three releases; its holder key now adds them, `[1, 2, 3, 2, 1, 0]` (red before).
