# UX-1631: a wrapper sources _common.sh under its tool's argv, and bash pays quadratic time for it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1562` | **Found by:** UX-1562's track, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Outcome
