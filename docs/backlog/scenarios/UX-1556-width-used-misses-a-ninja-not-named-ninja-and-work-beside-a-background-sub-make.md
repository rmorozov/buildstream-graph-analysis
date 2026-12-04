# UX-1556: width_used misses a ninja not named ninja and work beside a background sub-make

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1542` | **Found by:** the round-184 breaker pass 4 (two failures, one suspect) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the repro below is the reproduction, written as a test when the fix lands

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

## Outcome
