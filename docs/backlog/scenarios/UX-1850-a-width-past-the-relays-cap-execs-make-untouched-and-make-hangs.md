# UX-1850: a width past the relay's cap execs make untouched, and make hangs

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker pass 3 on 1c80b198 (brk-c15 P2, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass3/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_width_past_the_relays_cap_relays_at_the_cap.py; the CAP_MAX walk in tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py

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

## Outcome (round 209, 2026-12-06)

### Gap measured

With the untouched exec restored (mutation 1 below), the new guard's 31 cases: 21 red, 10 green (the 9 spelling cases and
the one `MAKEFLAGS` case the old branch never reached). Each red is make 4.4.1 or the pinned 4.3 at `-j1000000` /
`--jobs=4294967295` / `MAKEFLAGS=-j1000000` under a fifo pool of 4, 8 jobs, killed at the guard's 60 s
(`subprocess.TimeoutExpired`), `widen` and no-helper included. `python3 -m pytest -n 4 -q <guard>`, 244 s.

### Close measured

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_width_past_the_relays_cap_relays_at_the_cap.py
31 passed in 14.44s
$ python3 -m pytest -n 2 -q tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
239 passed in 261.59s (0:04:21)
```

Host make 4.3 (`make --version`), pinned 4.4.1 and `MAKE_43`; each case rc 0, peak <= 4, 8 of 8 jobs, the vault's 3
bytes back, ledger rows all `make-relay` at width 999999, no sub-make handed `1000000` / `4294967295`.
The walk file's seeded fault test now runs at width 4 and 999999 (12 seeds each, `clean_cap` for the sites).

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| 1 | `bga_mw=999999` back to `bga_make_exec "$@"` (the untouched exec) | 21 of 31 (timeouts at 60 s) |
| 2 | `width()` None past RELAY_MAX | `..._read_one_width` 3 of 9 (`-j1000000`, `-j4294967295`, `-j-5`) |
| 3 | `width()` unclamped | the same 3 of 9 |
| 4 | the branch says the message but leaves `bga_mw` at 1000000 | rc 2 (relay refuses), `..._relayed_inside_the_pool[4.4.1-*-ceiling]` red |

### Attacks (Decision's `## Attacks`)

1 sweep: the nine spellings in `SPELLINGS`, wrapper `bga_mw` and `pool_escapes.width` agree. 2: the sub-make test
reads the `MAKEFLAGS` each sub-make is handed (`-j1000000`, `--jobs=4294967295`, the command-line variable). 3: `widen`
and no-helper are in (they drop the width and finish, 4 cases); `off` is out: it execs make untouched at every
width, so make's own hang at `-j1000000` stands as without the wrapper (not run), and `is_relay` reading 999999
where no relay ran is the pre-existing class. The no-helper message prints `-j999999`. 4: adaptive is the default
mode of the relayed cases. 5: no leftover-file assert; each test has its own `tmp_path` and `TMPDIR`.

### Deviations

Files: the Decision's four, plus `docs/backlog/scenarios/UX-1850-*.md` and the row move's `README.md` / `closed/`
(the brief asked for `--move`). `dev_sizes.py --check` ok, nothing adopted. The retired test is
`test_a_width_past_the_relay_is_left_to_make_and_said`. The per-step SIGKILL walk stays at width 4 (the seeded walk
covers CAP_MAX). `tests/pool_escapes_frozen.py` keeps its old `width()` (a frozen copy, unread by this change).

**Since `UX-2042` (2026-12-26)** the command-line `MAKEFLAGS=-j1000000` half holds only where the gate loads: the wrapper rewrites no such word. The option's half stands.
