# UX-1631: a wrapper sources _common.sh under its tool's argv, and bash pays quadratic time for it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1562` | **Found by:** UX-1562's track, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_wrapper_starts_in_linear_time_in_its_argument_count.py`

## Motivation

Every wrapper in `tools/jobserver/client/wrappers/` runs `. "$dir/_common.sh"` at top level, where the positional
parameters are the tool's whole argv. bash 5.2's `.` costs time quadratic in that count; inside a function with no
positional parameters it does not.

```text
bench7.py / bench8.py (UX-1562's scratch), bash 5.2.21, N `-j8` arguments
N=8000   ". ./_common.sh" 0.074 s   ". /dev/null" 0.061 s   "s() { . ./_common.sh; }; s" 0.012 s
N=32000  ". ./_common.sh" 1.096 s   ". /dev/null" 1.020 s   "s() { . ./_common.sh; }; s" 0.020 s
```

It is 1.0 s of UX-1562's 32000-argument bash bound (2.69 s after that item).

## Decomposition

surfaces: the source line of each wrapper script in `tools/jobserver/client/wrappers/` (`make`, `ninja`, `ld.gold`,
`ld.lld`, `lld`, `lld-link`, `mold`, `ctest`, `flto`)
guards: none yet
gap: no test bounds a wrapper's start-up by its argument count
track: judgement (source from a function with no arguments, in nine wrapper scripts)

## Required Fix

A wrapper sources `_common.sh` where no positional parameters are set, so its start-up is linear in its argv.

## Out of Scope

`bga_make_scan` itself (`UX-1562`).

## Acceptance Test

The `make` wrapper with 32000 `-j1` arguments and no auth (exec straight to a stub make) under bash finishes inside a
bound set on the first run, read in `tests/unit/`. Mutation: the top-level source restored (red).

## Outcome (round 194, 2026-12-04) — 🟢 Done

**Premise:** held — bash 5.2.21's `.` at top level costs time quadratic in the wrapper's argv; dash's does not.

### The gap, measured

```text
b1631.py (scratch): CPU seconds, best of 3, no auth, a stub tool; 8000 -> 32000 arguments
bash make -j1  0.075 -> 0.949 (12.7x)   bash ninja x  0.071 -> 0.934 (13.2x)
dash make -j1  0.014 -> 0.023 (1.6x)    dash ninja x  0.016 -> 0.023 (1.5x)
```

Four times the arguments cost bash thirteen times the CPU before the wrapper did anything with them.

### After

```text
b1631b.py (scratch), bash, 8000 -> 32000: make 0.028 -> 0.079 (2.8x), ninja 2.9x, ctest 2.8x, ld.lld 2.4x,
ld.gold 2.7x, lld 2.7x, lld-link 2.3x, mold 2.1x, flto/gcc 2.5x, flto/g++ 2.5x, flto/cc 2.4x, flto/c++ 2.5x
test_a_wrapper_starts_in_linear_time_in_its_argument_count.py: 12 passed in 2.81s
```

Each of the twelve wrapper scripts sources `_common.sh` from `_bga_source`, a function called with the one path, so
`.` runs under one positional parameter. The guard holds all twelve to 8x the CPU at 8000 (quadratic is 16x),
UX-1670's shape, with a 0.05 s floor and a 10 s ceiling.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the `make` wrapper's top-level `. "$(...)/_common.sh"` restored | `make`: 0.079 s at 8000 -> 1.459 s at 32000: 1 failed |

### Deviation from the Required Fix

None.
