# UX-1850: a width past the relay's cap execs make untouched, and make hangs

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker pass 3 on 1c80b198 (brk-c15 P2, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass3/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`make -j1000000` is past the relay's `CAP_MAX` of 999999, so the wrapper execs make untouched. make resets and then
hangs writing tokens. It runs 0 jobs and is killed at 20 s (1/1 per cell, make 4.4.1, head and main; the plain
make with no wrapper times out on all three makes). The wrapper's untouched exec is the last one that is not a
refused value.

## Decomposition

surfaces: `bga_run_make` (`_common.sh`)
guards: `-j1000000`, `--jobs=4294967295`, an assignment's width past the cap
gap: the cap exists for the relay's books, not for make
track: judgement — relay at the cap (the pool bounds it anyway)

## Decision

```text
Route:     In `bga_run_make` the `???????*)` branch sets bga_mw=999999 and says on stderr "past the relay's 999999:
           relayed at 999999" instead of exec'ing make untouched; the relay runs as at any width (make gets no -j and
           joins a relay that keeps at most one idle copy). `pool_escapes.width()` reads a digit width past RELAY_MAX
           as RELAY_MAX, so `is_relay` still names the wrapper as a relay.
Rejected:  refuse the width (exit 2: a building project would stop); make's UINT_MAX as untouched (the pool bounds
           both, one branch fewer); raise CAP_MAX (a width-1 buffer is malloc'd, and any cap has widths past it);
           hand make the clamped -j999999 (make filling its own pipe is the hang reported)
Files:     tools/jobserver/client/wrappers/_common.sh tools/native_trace/pool_escapes.py
           tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
           tests/unit/test_a_width_past_the_relays_cap_relays_at_the_cap.py
Size:      50
Guard:     test_a_width_past_the_relays_cap_relays_at_the_cap.py: make 4.4.1 with -j1000000, --jobs=4294967295, and a
           command-line MAKEFLAGS=-j1000000, each under a fifo pool of 4 with 8 jobs: peak <= 4, rc 0, every job run,
           inside 60 s; `pool_escapes.width("make -j1000000") == 999999`.
Mutation:  the untouched exec restored (timeout, red); width() None past RELAY_MAX (red). Retire
           `test_a_width_past_the_relay_is_left_to_make_and_said` (it asserts the untouched exec).
Class:     product
Invariant: the relay's books hold at N = CAP_MAX (r.cap 999998, buffer that wide); at the cap adaptive never borrows
           past N-1, so the pool alone caps. Walk: `token_fault.relay_walk` for width {4, 999999}, every RELAY_STEPS fault.
Proof:     "how wide may make run?" -> `r.held`, private to the relay, never more than the bytes it read from the
           vault. "is the width past the cap?" -> `bga_mw`, a wrapper local from its own argv (make's mod-2^32 reading).
Split:     one track, first; UX-1797 rebases on it
Question:  none
```

## Attacks

Breaker design pass brk208-relay (opus, on the Decisions of UX-1850 and UX-1797; harnesses in /tmp/brk208-relay/).
UX-1850's Decision holds as written. Each line is an input the first guard runs.

1. `pool_escapes.width()` against `bga_mw` · sweep -j4294967298, -j000000002, -j-4294967294 (all 2), -j-5 (999999), -j4294967297 (None) · both readers agree (today: 2, 2, None for 1000000).
2. A command-line `MAKEFLAGS=-j1000000` reaching wrapped sub-makes · no sub-make sees -j1000000 and resets its jobserver.
3. `off` / `widen` / no-helper modes at -j1000000 · `off` still execs untouched and hangs; `is_relay` reads 999999 where no relay ran (pre-existing class); the no-helper message prints -j999999 · the scope is said explicitly.
4. Width 999999 in adaptive mode · `relay_borrows` never reached, the memory gate never read; the 999998-byte buffer malloc'd per nested level · peak <= pool, rc 0.
5. Guard hygiene · any leftover-file assert uses a private TMPDIR per test (xdist workers' live relays, the SIGKILL walk's leftovers).

## Required Fix

A width past the relay's cap relays at the cap.

## Out of Scope

make's own hang without a wrapper.

## Acceptance Test

`-j1000000` under a pool of 4: peak ≤ 4, rc 0. Mutation: the untouched exec restored (red).
