# UX-1522: clang's LLVM 22 jobserver, meson/samurai, `cmake --build` and the aarch64 client pins have no guard

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_cmake_build_stays_under_the_ceiling.py`, `tests/unit/test_samurai_under_meson_runs_outside_the_pool.py`, `tests/unit/test_clang_22_has_no_jobserver_client_in_its_driver.py`

## Motivation

Round 181 guarded make 4.4, ninja 1.13, cargo and lld 22 (`UX-1480`..`UX-1484`). LLVM 22's
jobserver client is in clang's driver, which nothing runs; meson's samurai and `cmake --build`
are unguarded; only ninja has an aarch64 pin.

## Decomposition

surfaces: `tools/compat_clients.py` pins; new guards beside `test_ninja_1_13_joins_the_pool_on_both_auth_styles.py`
guards: peak at or under the ceiling, every client finishes
gap: the staging budget (Ruslan: a few minutes per PR)
track: bounded

## Required Fix

Pin and guard each client as round 181 did; measure the staging time against the budget.

## Out of Scope

Writing new wrappers for them.

## Acceptance Test

Each client keeps its peak at or under the ceiling. Mutation: a wrapper that never releases
(red per client).

## Decision

Architect, 2026-12-02. Premise corrections: no client has an aarch64 pin, ninja included (`compat_clients.py`: "x86_64 only"); clang, samurai and cmake are not wrapped, so the guard's mutation is the pool's, not a wrapper's. A researcher first confirms LLVM 22's clang driver reads the jobserver; if not, clang's test is a canary like lld's.

```text
Route:     compat_clients.PINS keyed {arch: {tool: pin}}; x86_64 gains clang 22, meson + samurai, cmake 4.1.2; aarch64 a
           row per tool, read on the Graviton runner; one guard per client in round 181's shape (width-logging shim,
           make 4.4 -jN, peak <= N, every job done); staging seconds per client recorded against the budget
Rejected:  one combined guard (a red names no client); aarch64 in the PR matrix (no runner); new wrappers
Files:     tools/compat_clients.py; tests/jobserver_peak.py; tests/unit/test_clang_22_joins_the_pool.py,
           tests/unit/test_samurai_under_meson_joins_the_pool.py, tests/unit/test_cmake_build_stays_under_the_ceiling.py (new); tests/tiers.py
Guard:     each new test: peak <= ceiling and all jobs done
Mutation:  a pool that never returns a token; strip the auth from MAKEFLAGS
Class:     product (R4)
Invariant: none
```

Estimate ~260 lines, sonnet.

## Outcome

Gap measured: of the three, only `cmake --build` reaches a jobserver client; clang 22's driver
and samurai 1.3 read none (pinned `wm26sna...-clang-22.1.8`, `al31sgr...-samurai-1.3`):

```text
$ clang --offload-jobs=jobserver -ffreestanding -c m.c    # strace -f under make 4.4 -j3 fifo
clang: warning: argument unused during compilation: '--offload-jobs=jobserver'   (fifo opened 0 times)
$ clang -### --offload-jobs=jobserver -x hip --offload-arch=gfx906 --offload-new-driver ...
 "clang-linker-wrapper" ... "--wrapper-jobs=jobserver"     # the only lines naming it
$ clang -### -flto=thin -flto-jobs=jobserver m.c  ->  error: invalid integral value 'jobserver'
$ clang -### -flto=jobserver m.c                  ->  "-flto=full"
$ strings samu | grep -ci makeflags               ->  0
$ make 4.4 -j2: +meson compile (samu backend), 12 x 0.3 s edges  ->  wall 0.92 s, peak 6
```

Close measured (all 12 cases; the shims staged on first use, nothing skipped):

```text
$ python3 -m pytest -p no:xdist -q tests/unit/test_cmake_build_stays_under_the_ceiling.py      6 passed in 10.24s
$ python3 -m pytest -p no:xdist -q tests/unit/test_samurai_under_meson_runs_outside_the_pool.py   3 passed in 5.25s
$ python3 -m pytest -p no:xdist -q tests/unit/test_clang_22_has_no_jobserver_client_in_its_driver.py  3 passed in 0.67s
```

Staging, cold (empty `--dest` and `--cache-dir`, `python3 -m tools.compat_clients`, all eight x86_64 pins):

```text
clang 21.9s  cmake 10.8s  meson 7.6s  samu 0.3s  |  ld.lld 2.2s  ld.gold 1.1s  make 0.5s  ninja 0.4s
wall 44.8 s; 2.8 GB staged, 1.9 GB fetched cache - inside the few-minutes budget
```

aarch64: each row read by narinfo `References` - `kv7zvami...-glibc-2.44-57` (lld, clang, samu,
meson's python) and `jjjpj4p9...-glibc-2.40-224` (make, ninja); `file` on the fetched samu, make
and ninja NARs reads `ARM aarch64`. Not run: no aarch64 host here.

| # | mutation | reddened | count |
|---|---|---|---|
| M1 | `under_make` recipe `+MAKEFLAGS= {recipe}` (strip the auth) | cmake: Makefiles peak 1, Ninja peak 6 | 6 failed, 3 passed |
| M2 | `under_make` adds a sibling that drains the pool and never returns a token | cmake: peak 1, or make's `jobserver tokens` gap | 6 failed, 3 passed |
| M3 | samu canary: `meson compile -C build -j 2` | `2 at once ... samurai joined the pool` | 2 failed, 1 passed |
| M4 | clang under the hook (`hook.c`, `BST_TRACE_OPENS`): a preloaded constructor opens the fifo in clang | `clang pid(s) [...] opened the pool's fifo ...: clang joined the pool` | 1 failed, 2 passed |
| M4b | a wrapper opens the fifo, then runs clang as its child | same message, the wrapper's pid | 1 failed, 2 passed |
| M5 | clang `-###` with `--offload-jobs=2` | the linker-wrapper case | 1 failed, 2 passed |
| M6 | clang `-flto-jobs=2` | the LTO-spelling case | 1 failed, 2 passed |
| M8 | `pins()` returns `PINS` whatever the arch | `test_a_moved_pin_does_not_find_the_old_shim[aarch64]` | 1 failed, 5 passed |
| M7 | `compat_clients` script shim without `PYTHONPATH` (fresh `BGA_COMPAT_DIR`) | `No module named 'mesonbuild'` | 3 failed |

M1 and M2 leave the samu canary green (3 passed): samurai ignores the pool, which is its claim.
A wrapper that opens the fifo and then `exec`s clang stays green (3 passed): `hook.c` writes a
process's opens in its destructor, so an open before `exec` is never recorded.
Verifier hold answered: M4 replaces the warning-text mutation; `pins()` reads `ARCH_PINS[arch]`
(M8); `compat_clients.py` stages make, ninja, lld and gold by default, `--all` all eight.

