# UX-1854: a make that mints its own pool is fed from ours

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1853 (CLI agreed; merges after it) | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`

## Motivation

However make arrives at a forced width, it builds its pool the same way: 4.2.1 and 4.3 `pipe()`, 4.4.1
`mkfifo("/tmp/GMfifo<pid>")`, then exactly N-1 `write(w, "+", 1)` before its first `pselect` (strace, 6 spellings x 3
versions, design §1). The prototype `proto/jsgate.c` drops that seed and feeds make's pool from ours: peak 8 -> 4 on
every cell, rc 0, 12 of 12 jobs, no `INTERNAL` line.

## Decomposition

surfaces: `tools/jobserver/client/jsgate.c` (new), `tools/native_trace/prebuilt.py` (`SOURCES`), the tracer's compile
step in `tools/bst_native_build_tracer.py`
guards: 4.2.1, 4.3, 4.4.1 under an outer `-j4`; the cells of design §1; a serial recursion under a forced `-j8` top; a
make that never asks for a token
gap: nothing below make sees the pool it mints
track: judgement (opus, systems) - design §3 points 1-4

## Required Fix

`jsgate.c`, as in design §3 points 1-4 (identity, seed, attach at the first swallowed byte, stop), built by
`prebuilt.py` and the tracer's compile step, and not yet loaded by the shim.

## Out of Scope

Loading it in the shim (`UX-1856`); bare `-j` after expansion, which mints no pool.

## Acceptance Test

`tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`: `LD_PRELOAD` into 4.2.1, 4.3 and 4.4.1 under an
outer `-j4`, with the cells from design §1, a serial recursion (`$(MAKE) -C a && $(MAKE) -C b` under a forced `-j8`
top) and a make that never asks for a token: peak <= 4 where plain peaks 8; rc and the jobs run equal plain's; no
`INTERNAL` line from either make; the serial recursion's sub-makes peak above 1. The `UX-1846` and `UX-1848`
Acceptance Tests are cells here. Mutations: let the seed through (peak 8); drop the refill (`INTERNAL` line); spawn at
the first `pselect` (serial recursion peaks at 1).

## Outcome (round 206, 2026-12-06) — 🟢 Done

**Premise:** held — 4.2.1, 4.3 and 4.4.1 ran 8 jobs at once under a pool of 4 on every cell of design §1, plain.

### The gap, measured

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py   # jsgate_init returns first
E   AssertionError: gated 4.3 eval GNUMAKEFLAGS peaked at 8 under a pool of 4
E   AssertionError: gated 4.3: sub-make a peaked at 8, ran 8
======================== 18 failed, 3 passed in 17.74s =========================   # the first 21 cells
```

Nothing below make: every forced cell, both serial recursions' sub-makes and the bga vault peaked at 8. The verifier
then found 4.3's re-exec on a remade makefile escaping the first build: 4.3 closes its pool, the gate closed its
vault, the new image found no auth and minted 8 ungated (M17 below: 6 cells).

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py
============================= 44 passed in 47.59s ==============================
```

14 cells, each plain and after a remade makefile (4.2.1 argv; 4.3 argv, UX-1848, UX-1846, `--eval=GNUMAKEFLAGS`,
Makefile `+=`, `+= $(N)`, after a `$(shell)`; 4.4.1 argv, UX-1848, argv `MAKEFLAGS+=-j8`, Makefile `+=`,
`+= $(N)`, after a `$(shell)`): plain peak 8, gated 2..4, rc 0 and 12 of 12 both ways, no `INTERNAL`. Serial
recursion ×3: sub-makes plain 8, gated 2..4. Never-asks ×3, a fifo vault `abc` (back whole), a relay gone before
the stop and one dying inside it (4.3, 4.4.1): no `INTERNAL`. A compiled make stand-in: a `__read_chk` read and a
forked child's `+` leave the count at 3; named `notmake` it reads `+`; a file at a closed pipe's number gets its
`+`. Recipes' fds equal plain's; the relay holds 2 fds beyond 0-2, ctl, done and the vault.

### Mutations verified red and reverted (18)

| # | mutation | reddened |
|---|---|---|
| A1 | let the seed through | 34 (cells `peaked at 8`/`11`, serial, vault, stand-in) |
| A2 | drop the refill: ctl shut down for the stop byte, no gate refill | 41 (`INTERNAL`) |
| A3 | spawn at the first `pselect` | 22 (serial `peaked at 1`, never-asks, stand-in, `INTERNAL`) |
| A4 | note only the first pipe (design §3.2 as written) | 4 (after a `$(shell)`, plain and remade) |
| M5 | no `getpid() == g_pid` in `write` | 1 (stand-in `fork`: count 4) |
| M6 | stop does not wait for done | 13 |
| M7 | no pass-through while make holds a token | 31 |
| M8 | the gate never refills | 4 (relay gone / inside the stop) |
| M9 | identity ignores the process name | 1 (`notmake` read a vault byte) |
| M10 | the relay keeps every fd | 1 (relay holds more than its own) |
| M11 | a closed write end stays cached | 1 (the file lost its `+`) |
| M12, M13 | vault, ctl fd without `O_CLOEXEC` | 1 each (a recipe saw fd 900+) |
| M14 | `__read_chk` not counted | 2 (stand-in count 4) |
| M15 | refill one byte short | 4 |
| M17 | no vault mark across make's exec | 6 (4.3 remade cells, peak 8) |
| M18 | the stamp's glibc from `hook.so` only | 1 (`2.2.5 == 2.25`, prebuilt test) |

M16 (`BGA_TOKEN` not required) stays green and is equivalent: with no relay to exec, the spawn fails at the first
byte and the gate lets the seed through, as when inert. The verifier's M11 (`g_cand` kept after a pre-seed close)
was equivalent too (the same close clears the fd cache; pools match by inode), so that branch is removed.

### Deviation from the Required Fix

The latest pipe before the seed is the pool, not the first (A4); identity also needs `BGA_TOKEN`; the gate refills
what a relay gone before or inside the stop did not; at stop it leaves the vault open across exec under
`BGA_JSGATE_VAULT=fd:dev:ino`, which the next image of make adopts and unsets (an env mark, since the gate must not
interpose `exec*`, the hook's); `compile_jsgate` is not yet called by a capture (calling it reddened 39 tests that
stub `subprocess`; UX-1856 wires it); the wheel's glibc floor is the higher of `hook.so` and `jsgate.so`.
Undeclared surfaces: five tests listing the prebuilt binaries or `client/*.c`, the §6 map and `architecture.md`.
Not fixed, measured by the verifier: adaptive `-j2` peaks at 4 against plain 2 (the relay widening, UX-1858);
`-j70000` ends `INTERNAL ... 65537`, the refill short at the pipe's 64 KiB; a non-make exec'd as argv0 `make`
spawns relays, harmlessly; a relay that never answers holds make at close (J4, UX-1857).

### Breaker, answered

High, J1: 4.4.1's SIGINT/SIGHUP handler closes its pool with a sub-make alive and the stop refilled it (`sigint_refill.py
m441 1 SIGINT`: running+free 11 against 4). J3: a `waitid` check counted children make never forked (`inherit.py m441 1
"sleep 8 & :"`: `INTERNAL ... should be 8!`, 4.4.1/4.3/4.2.1; make as pid 1). The fatal path is a fatal signal blocked
at stop and not in make's mask at its first seed (a constructor-time mask kept a launcher's block make had cleared:
`BLOCK=SIGINT` 11, SIGHUP 11; now 6 and 6, the rest a separate row): no refill, no mark, ctl EOF ends the relay;
`sleep &`, pid 1: rc 0, peak 4, vault 3. J4: one of ctl/done moved high left that end held and make hung (`LO=900
HI=1021 lowfd2.py 1024`); both move before the relay starts, every end closes on failure, one "runs ungated" line there
and at `--nofile=11`. Red: R1 4 (SIGINT, SIGHUP, each also launcher-blocked), mask saved in the constructor 2, `waitid`
3, ends moved after the clone 1, swallow silent 1, R2 1; A2 44, M6 15, M8 4, M15 4, M17 7 (53 then 55 cells).
