# UX-1482: no guard runs cargo as a jobserver client, so rustc past `-jN` or a closed fd passes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1456, UX-1480 | **Blocks:** — | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every Rust element built under a make-driven pool | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_cargo_takes_its_rustc_jobs_from_the_pool.py`

## Motivation

cargo joins make's pool only when the recipe line keeps the fds (`+`);
without it cargo says so and builds unpooled (cargo 1.97, make 4.3):

```text
warning: failed to connect to jobserver from environment variable `MAKEFLAGS=" -j2 --jobserver-auth=3,4"`: cannot open file descriptor 3 ... Bad file descriptor (os error 9)
```

No guard counted rustc against the ceiling.

## Required Fix

An 8-crate path-dependency workspace (7 leaves, one `app` on all), built
`--offline` with `CARGO_TARGET_DIR`/`CARGO_HOME` in `tmp_path`. A
`RUSTC_WRAPPER` logs each crate compile (`--crate-name`, not cargo's
`___` target probe, which made 9 not 8) in `jobserver_peak`'s format.
Arms: make 4.3 pipe and make 4.4 `fifo:` (`jobserver_peak.client`),
`+cargo build` at `-j2`/`-j3`: peak <= N, rc 0, no `jobserver tokens`
and no cargo warning. Negative: no `+` on 4.3 reads the warning and a
peak past 2.

## Out of Scope

Wiring bga to name cargo outside the pool: `bga/correlate.py`'s
`outside the pool` verdict (UX-1008, `test_a_consumer_outside_the_pool_is_named.py`)
reads sandbox peaks, not rustc. cargo has no skip reason declared in
`tests/conftest.py`, so a host without cargo reds rather than skips.

## Acceptance Test

Four `+` arms hold the peak at N; the no-`+` arm warns and exceeds 2.
Dropping the `+` reddens the pipe arms.

## Outcome (round 181, 2026-12-01) — 🟢 Done

**Premise:** held - unpooled, the 4-core host peaks at 4 rustc under `-j2`.

### After

```text
$ python3 -m pytest -q -p no:randomly tests/unit/test_cargo_takes_its_rustc_jobs_from_the_pool.py tests/unit/test_gnu_make_and_the_wrappers_share_one_ceiling.py
12 passed in 13.42s
```

Peaks measured: pooled `-j2` 2, `-j3` 3 on pipe and fifo; unpooled 4
(`CARGO_BUILD_JOBS=8` pins the negative arm at 7 on any core count).

### Findings

`CARGO_BUILD_JOBS` does not override an inherited jobserver (a `+`
recipe, 8 and 1, pipe and fifo, `-j2`/`-j3`): peak stays at N in all
eight. `cargo build -j8` on the line does not either. make 4.4 without
`+` keeps `fifo:` (opened by name), so only the pipe arms need the `+`.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| M1 | drop the `+` from the recipe | 2 of 5: the pipe arms (fifo stays green) |
| M2 | `cargo build -j8` on the line | 0 of 5: cargo ignores it under the pool |
| M3 | `CARGO_BUILD_JOBS=8` in every arm | 0 of 5: cargo ignores it under the pool |

M2 and M3 are not escapes of the guard but the finding: no flag or env
var lets cargo past the pool. The guard's only discriminating mutation
is M1; it cannot see a regression inside cargo that M1 does not model.

### Deviation from the Required Fix

Mutation (1) of the brief did not redden, measured above; (2) did.

### Review answered (PR #361)

Finding 4: the `make` flavour ran the host make. Both flavours now run the pinned make 4.4, `pipe` and `fifo`
(`--jobserver-style=` named). On 4.4 a plain line on a pipe keeps `--jobserver-auth=3,4 --jobserver-auth=-2,-2` and cargo
builds outside the pool (7 rustc at `-j2`) without printing "failed to connect", which only make 4.3 provoked; the plain-line
case keeps the peak assertion and drops that message; the plus cases read the MAKEFLAGS the rustc wrapper saw, so the style
make spoke is asserted. Mutation: drop the style flag from the argv -> `3 failed, 2 passed`.
