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

Readings: `python3 tests/subpool_measure.py repro MODE N [GATE|none] [VARS]` (FIFO pool of 4, make 4.4.1, 16 jobs
of 0.3 s); `off` is the tree before this row. The peak is the jobs' own start/end log, not the hook.

```text
-j8 off              make: warning: -j8 forced in submake: resetting jobserver mode.  peak 8  vault 3  rows 0
-j8 ceiling CC=gcc   (ae58c3179's relay: auth written after `--`, a variable)          peak 1  vault 3  1/1
20-deep $(MAKE)      (ae58c3179's depth count restored, `old-depth-increment`)  the 20-deep guard: 1 failed
```

### The close, measured

```text
-j8 ceiling                       peak 4  vault 3  acquire/release 3/3
-j2 ceiling                       peak 2  vault 3  1/1
-j8 ceiling / adaptive CC=gcc     peak 4  vault 3  3/3      -- --jobserver-auth=fifo:/gone   peak 4  3/3
-j2 adaptive green | red | amber  peak 4 3/3 | 2 1/1 | 2 1/1
20-deep $(MAKE) through the wrappers: exit 0; a wrapper refound with no make between: 127 at 16
$ python3 -m pytest -n 1 -q tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
70 passed in 350.32s   # 4.4.1 and 4.2.1; 5 variable tails; 20-deep; seeded and SIGKILL walks; gates
$ python3 -m pytest -n 1 -q <81 files naming a touched module>   2 failed, 3639 passed, 22 skipped in 510.95s
# the gate env unclassified as a bind path, subpool_measure.py off the context map: both fixed, 891 + 20 passed
```

The relay drops the parent's auth and `-j` before `--`, writes its own there, and copies the variables verbatim.
`BGA_MAKE_DEPTH` is `MAKELEVEL:n`: n counts only re-entries with no real make between. The gate file is named
only with a controller (`--jobserver-pool dynamic`); a relay reads `green` written within 750 ms (3 ticks) and
holds on red, stale or absent. Under `--jobserver-pool fixed` no gate is named and `adaptive` borrows on idle
parent tokens alone (`jobserver.md`). A `--plan` build's gate reads the plan's peak RSS (3 GB planned on 16 GB
red, 1 GB green). An unknown `BST_TRACE_JOBSERVER_SUBPOOL` is said once and read as `adaptive`.

Lost-token windows, one syscall each, as in `run`: a SIGKILL at the `acquire` row's write (token read, no row)
or at the write home (`release` row written, byte not home) loses that one token; the row on the other side would
mint. Bound: one token per kill. The SIGKILL walk asserts `vault + open rows == seeded - 1` at those two sites
and `== seeded` at every other. A copy the child pipe refuses goes home at once (`release` row, parent write).

Three arms, `python3 tests/subpool_measure.py arms`: `$(MAKE) -j4`, 16 jobs of fixed CPU and 64 MiB, pool of 16
(`idle` 15 tokens, `busy` 3), no gate named; 4-core container, load average 1.6-1.9:

```text
arm       pool  peak  host cores busy  build cores  mem peak   oom  wall
ceiling   idle     4  3.90             2.31          319 MiB    0   8.0 s
widen     idle    16  3.98             2.57         1261 MiB    0   7.1 s
adaptive  idle    16  3.99             2.43         1262 MiB    0   7.5 s
ceiling   busy     4  3.97             2.23          320 MiB    0   8.4 s
widen     busy     4  3.87             2.95          319 MiB    0   6.1 s
adaptive  busy     4  3.91             3.00          319 MiB    0   6.4 s
```

`adaptive` reaches `widen`'s peak idle and `ceiling`'s busy. Build cores rose 2.31 to 2.43 idle (an earlier, louder
reading 1.87 to 2.13); host cores were saturated (3.9+) in every arm, so widening's core gain cannot show on this
host; it costs 4x the memory. The 16-core three-arm reading is a follow-up, filed by the coordinator.

Residuals: a SIGKILLed relay leaves make up to N-1 tokens over the pool until it exits; `--jobserver-subpool` is
hidden from `capture run --help` (72-line cap), documented in `cli.md`; no bst arm.

### Mutations verified red and reverted (22; `python3 tests/subpool_measure.py mutate`)

Each from a copy, its guard at `-n 1 -k`, the file restored from the copy; `MUTATIONS` holds each edit.

```text
adaptive-ignores-gate (3 failed)  no-give-on-copy-fail (1 failed)  no-relay (2 failed)  plan-gate-unarmed (1 failed, 1 passed)
auth-after-dashdash (10 failed)  auth-read-past-dashdash (2 failed, 8 passed)  keep-one-always (1 failed)  no-quiet-floor (1 failed)
classifier-ignores-subpool (1 failed)  no-gate-is-red (1 failed, 1 passed)  shim-drops-subpool (1 failed)
gate-always-green (2 failed, 1 passed)  old-depth-increment (1 failed)  prefill-n-1 (1 failed)  switch-default-ceiling (1 failed)
gate-never-stale (1 failed, 2 passed)  holders-do-not-sum (1 failed)  shim-drops-gate (1 failed)  wrapper-default-ceiling (1 failed)
ledger-in-subtree (4 failed)  refused-acquire-kept (2 failed, 10 passed)  unknown-policy-silent (1 failed)
```

**Breaker, round 184.** A relay is read off its process too (the wrapper's START with `-jN`, its make child's new
pipe): none acquired, rows all refused, or nested is no escape (4 cases; off: 4 failed). Its rows add in the width
series, 1 2 4 5 3 2 1 0 not 1 (set: 2 failed); one `leaked` row closes the holds its tokens cover (one per row: 1
failed); the holder tail keeps a whole last row, a relay's rows sharing their last 64 bytes (64: 1 failed). Pool of
four: at the meter's 2 s acquire two wrapped jobs sat 0.6 s in `poll` on make's slots, peak 3 in 4 of 12 alone (also
at `1f7ff9db5`); at the wrappers' 50 ms, 48 of 48 reached 4.
