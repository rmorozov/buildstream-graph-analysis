# UX-1543: a make's own -j becomes a ceiling inside the pool

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1542`, `UX-1512` | **Found by:** Ruslan's field reports, 2026-12-02 (the round-183 thread) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

`UX-1542` reports a make that leaves the pool with its own `-jN`. Two plain answers are both wrong. Leaving it
oversubscribes the host behind the pool's back. Dropping the `-jN` ignores what the author meant: `-j8` in a
recipe usually says "this part is safe to run at most 8 wide", or caps a step that runs out of memory. A make that
keeps our auth and drops its `-j8` can take the whole pool.

## Decomposition

surfaces: a `make` wrapper in `tools/native_trace/wrappers/`; a relay in `tools/native_trace/token.c`
(`bga-token`); the ledger rows (`docs/design/jobserver-protocol.md`); the `UX-1542` finding
guards: under a pool of P, an element's `make -jN` never runs more than min(N, P) jobs, and the pool's books balance
after a kill
gap: a sub-make with an explicit width under an injected auth
track: judgement, systems (opus, a breaker after it)

## Required Fix

Read `-jN` as a **ceiling inside the pool**, not a pool of its own. A `make` wrapper (on PATH, so `$(MAKE)` in a
recipe reaches it too) finds `-jN` (N > 1) beside an inherited auth. It then runs
`bga-token relay N -- make <argv without -jN>`, with the auth rewritten to the relay's own FIFO. The relay is a
**sub-pool** of N-1 slots backed by the parent pool, with a lookahead of one:

- the child pipe holds at most one idle token; when make takes it (FIONREAD 0), the relay acquires one parent token
  and refills, up to N-1 outstanding;
- a token make returns beyond the lookahead goes straight back to the parent;
- every parent token the relay holds is a ledger row under the element, so a kill is refunded by the existing audit
  (`UX-1512`'s framing).

An idle relay strands at most one token. That bound is the price of a demand signal the jobserver protocol lacks.
`-j1` stays a pin (serial, no relay); a bare `-j` (no number) joins the parent uncapped. `MAKEFLAGS += -jN` in a
Makefile is out of the wrapper's reach: `UX-1542` still reports it.

A hard ceiling can starve a wide make in a wide pool (`-j8` under a pool of 40 with the rest idle). Why `-jN` is
hardcoded decides what widening costs: a memory cap (the memory gate already judges it), a Makefile racy above N
(widening breaks builds), or habit (widening is free). So the width is a policy, not a constant:
`--jobserver-subpool off|ceiling|widen|adaptive`. `ceiling` holds N; `widen` drops `-jN` and joins the parent;
`adaptive` holds N and borrows past it only while the parent has an idle token and the memory gate is green, and
returns borrowed tokens first. **`adaptive` is the default** (Ruslan, 2026-12-02: the jobserver in bst exists to
gain performance, and BuildStream's own `max-jobs` 8 is already careful). The three-arm measurement below still
lands with the row, to show the default costs nothing where `ceiling` would have been right.

Record the decision on the protocol page, Version 4.

## Out of Scope

Makefile-forced widths (reported only, `UX-1542`); load limits (`-l`); a relay for ninja (its wrapper caps already).

## Acceptance Test

A pool of 4 and an element running `make -j8` over 16 one-second jobs: the peak concurrency read from the hook is 4,
never 8, and the element's books close balanced. The same element under `-j2` peaks at 2 with a free pool of 4.
SIGKILL the relay mid-build: the audit refunds every token it held. Mutations: let the relay pre-fill N-1 tokens
(the idle-strand count rises past 1, red); drop the `-jN` without a relay (peak 4 under `-j2`, red).

Three arms, `ceiling`, `widen`, `adaptive`, on an example whose sub-make runs `-j4` over work wide enough for 16, on
the 4-core runner and a 16-core host, read by peak width, cores busy, memory peak and OOM count (never the wall
alone): `adaptive` reaches `widen`'s peak when the pool is idle and `ceiling`'s when it is full. Mutation:
`adaptive` borrows with the memory gate red (red).

## Outcome (round 184, 2026-12-02) — 🟢 Done

**Premise:** held — under a pool of 4 a recipe's `make -j8` ran 8 wide on a pool of its own.

### The gap, measured

```text
$ git show 739cdfd87:tools/native_trace/wrappers/make   -> fatal: ... not in '739cdfd87' (no make wrapper, no relay)
# run.py: FIFO pool of 4 (3 tokens), MAKEFLAGS=" --jobserver-auth=fifo:...", make 4.4.1, 16 jobs of 0.3 s
-j8 off   make: warning: -j8 forced in submake: resetting jobserver mode.   peak 8  vault 3  rows 0
-j2 off   make: warning: -j2 forced in submake: resetting jobserver mode.   peak 2  vault 3  rows 0
```

`off` is the tree before this row: the width make was given is a second pool beside ours, 8 jobs where the pool
allows 4, and nothing in the ledger holds them.

### After

```text
-j8 ceiling            peak 4  vault 3  acquire/release make-relay 3/3  subpool 15:5927351
-j2 ceiling            peak 2  vault 3  1/1
-j2 adaptive (green)   peak 4  vault 3  4/4
-j2 adaptive (red)     peak 2  vault 3  1/1
$ python3 -m pytest -n 1 -q tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
43 passed in 198.28s   # 4.4.1 and 4.2.1, fifo and fd parents; 12 seeded fault-walk runs; argv spellings
$ dev_touching.py --base 739cdfd87 --list | pytest -n 1   (579 files)
5 failed, 11169 passed, 192 skipped in 1884.18s; the 5 fixed (gate opener, two exempt pool sites, help cap,
two env rows) and the 15 files the fixes added, with them: 356 passed in 17.02s
```

A relay holds at most N-1 parent tokens (one row each) and strands at most one; the vault gets its own bytes
back (`abc` in, `abc` out). A SIGKILLed relay leaves 3 open rows; `audit_leaks` refunds 3, once. The relay costs
0.018 s CPU over a 5 s idle wait (100 wakeups/s). The controller writes the gate file each tick; no client-visible
gate signal existed, so `jobserver_memory_gate` is new: `red` on a memory cause, memory PSI over, or
`withhold(pool)`, and an absent file is not green (so `adaptive` under `--jobserver-pool fixed` holds N).

Three arms, 4-core container (load average 6-9 from other sessions), `$(MAKE) -j4` over 16 jobs of fixed CPU
work and 64 MiB each, pool of 16 (`idle`: 15 tokens in the vault; `busy`: 3), gate written `green`:

```text
arm       pool  peak  host cores busy  build cores  mem peak   oom  wall (two readings)
ceiling   idle     4  3.95 / 3.97      1.73 / 2.01   320 MiB    0   12.2 / 9.1 s
widen     idle    16  3.98 / 3.99      2.30 / 1.95  1262 MiB    0    8.4 / 10.0 s
adaptive  idle    16  3.97 / 3.98      2.30 / 1.97  1262 MiB    0    8.0 / 9.7 s
ceiling   busy     4  3.89 / 3.95      2.57 / 1.79   319 MiB    0    7.4 / 11.8 s
widen     busy     4  3.97 / 3.83      2.27 / 2.25   319 MiB    0    8.4 / 8.4 s
adaptive  busy     4  3.99 / 3.88      1.99 / 2.56   319 MiB    0    9.6 / 7.3 s
```

`adaptive` reaches `widen`'s peak on the idle pool and `ceiling`'s on the busy one. On 4 cores widening buys no
core (busy is 4 in every arm) and costs 4x the memory; wall is inside this host's noise (7.3-12.2 s for one
width). The 16-core arm is pending: no such host here.

Residuals: a relay nested under a relay writes no row, so the classifier names it an escape; a SIGKILLed relay
leaves make up to N-1 tokens over the pool until it exits; `ledger._width_series` keys one width per holder, so
a relay's series reads 1, not its sum; `--jobserver-subpool` is hidden from `capture run --help` (at its 72-line
cap), documented in `cli.md`; the bst arm (a real sandbox) is not run here.

### Mutations verified red and reverted (7; `mutate.py`, each from a copy)

| # | mutation | reddened |
|---|---|---|
| A1 | the relay keeps N-1 idle (pre-fill N-1) | strands-at-most-one, 1 of 1 |
| A2 | the wrapper drops `-jN` with no relay | `-j2` peaks at 2, 2 of 2 (4.4.1, 4.2.1) |
| A3 | `BST_TRACE_JOBSERVER_LEDGER` kept in the subtree | pool of four, 4 of 4: `ld.lld` rows appear |
| A4 | adaptive borrows with the gate red | gate red / absent, 2 of 2 |
| M5 | the classifier ignores the relays' `subpool` | classifier, 1 of 1 |
| M6 | the holder tail overwrites a relay's rows (no sum) | SIGKILL audit, 1 of 1 (refunds 1, not 3) |
| M7 | a refused `acquire` row keeps its byte | fault walk, 2 of 12 seeds |

M6 went green with no invocation id (a host pid's rows already sum, `UX-1532`); the guard now runs as a sandbox
holder (`BST_TRACE_INVOCATION`). A first A1 (pre-fill only at start) stayed green: the next tick returned the
extras, so the pre-fill is the lookahead, and A1 mutates that.
