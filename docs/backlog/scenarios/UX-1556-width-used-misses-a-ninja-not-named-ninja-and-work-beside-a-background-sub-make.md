# UX-1556: width_used misses a ninja not named ninja and work beside a background sub-make

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1542` | **Found by:** the round-184 breaker pass 4 (two failures, one suspect) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_width_used_reads_drivers_by_name_and_work_beside_them.py`

## Motivation

`_jobs_peak` treats `make|gmake|ninja` by argv[0] basename as drivers. Round-184 scratchpad, `breaker4-184.md`,
fixtures under `brk4/mk/`, make 4.4.1 at -j4:

```text
njb   +$(CURDIR)/ninja-build -C nj (8 edges)     width_used 1   tools at once 3
samu  samu -C nj                                 width_used 1   tools at once 4
bgw   +$(MAKE) -f One.mk & w; wait (w unwrapped) width_used 2   tools at once 4
```

CMake's Ninja generator prefers `ninja-build` by full path. Suspect: `_jobs_peak` is cubic in recursion depth
(1.40 s at 300, 9.84 s at 600; 0.01 s and 0.03 s before round 184), from `_last_end` listing a driver's subtree.

## Decomposition

surfaces: `_jobs_peak`, `_DRIVERS`, `_last_end` in `tools/native_trace/pool_escapes.py`
guards: the three fixtures read their true peak; depth 600 under 0.1 s
gap: driver identity by name; tokenless work beside a driver
track: judgement

## Required Fix

Name drivers by what they are (`ninja-build`, `samu`, or a process that inherited an auth and spawned edges), and
count a shell's own children beside its driver.

## Out of Scope

`xargs -P`, `parallel`, `cargo` inside a recipe; `$(shell …)`.

## Acceptance Test

`njb` 3, `samu` 4, `bgw` 4; depth 600 under 0.1 s. Mutations: drivers by `ninja` only (red); the shell uncounted
while its make runs (red).

## Outcome (round 189, 2026-12-04) — 🟢 Done

**Premise:** held — all three shapes read low at `096c0fd03`, and depth 600 took 1.06 s.

### The gap, measured

`_run` in the guard: make 4.4.1 under the hook, one injected FIFO pool, `MAKEFLAGS += -j4` the escape, 8 fake-tool
edges (`ninja-build` is the ninja 1.13 pin by CMake's name, `samu` samurai 1.3, `bgw` two `+$(MAKE) -f One.mk & tool
$@; wait` recipes); `width_used` against the meter's most tools at once. Depth: the guard's 600-deep `make`/`sh` fold.

```text
096c0fd03   bgw width_used 2 tools at once 4 | njb 1 / 4 | samu 1 / 6     depth 300 0.157 s, 600 1.062 s
```

The breaker's 3/4/4 was another machine; here ninja 1.13 takes 4 tokens and samu its own nproc+2 = 6.

### After

```text
now         bgw width_used 4 tools at once 4 | njb 4 / 4 | samu 6 / 6     depth 300 0.006 s, 600 0.006 s
$ python3 -m pytest -n 2 -q <the guard>                      9 passed in 3.03s
```

Drivers are `make gmake ninja ninja-build samu samurai` by program basename. A non-driver's slot is its life less its
driver descendants', and while one runs, its own non-driver children's slots (`_slot_spans`). One bottom-up pass
over the sandbox (`_slots`, parents START first) replaces `_last_end`/`_subtree` per job; minters are a foreign
process's non-foreign parent, no walk.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | `_DRIVERS = _MAKES \| {"ninja"}` | njb, samu real; ninja-build, samu, samurai folds — 5 failed |
| A2 | `_slot_spans` returns `gaps` alone (the shell uncounted while its make runs) | bgw real, the beside fold — 2 failed |
| A3 | the `096c0fd03` classifier | all but `gmake`, depth 600 at 1.06 s — 8 failed |

`gmake -C nj` stays green under A1: gmake was a driver before.

### Deviation from the Required Fix

"A process that inherited an auth and spawned edges" is not a driver: drivers are named by program (the session's
call); an unnamed driver still reads as one job.
The Acceptance Test's `njb` 3, `samu` 4, `bgw` 4 are the breaker's machine's; on this 4-core one ninja 1.13 takes 4
tokens and samu nproc+2 = 6, so the readings are 4, 6, 4, and the guard asserts `width_used` equal to the meter's
most tools at once (and over 2), not the literals.
