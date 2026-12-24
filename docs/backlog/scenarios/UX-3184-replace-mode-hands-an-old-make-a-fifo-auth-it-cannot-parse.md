# UX-3184: `--wrapper-dir-mode replace` hands an old make a `fifo:` auth it cannot parse

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3181`'s second breaker pass, round 282, 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/bwrap_shim.py` · unrun-mode

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

An element with no known kind whose recipe reads `JOBS` or `MAXJOBS` is not probed for its make's version, and the shipped
make wrapper turns `fifo:PATH` into a pair for a make before 4.4 (`UX-1799`). `replace` mounts the operator's directory
only, so with no `make` in it the sandbox's make 4.3 gets the path and the build stops:

```text
augment  fifo  MAXJOBS=4  rc 0  --jobserver-auth=9,9
replace  fifo  MAXJOBS=4  rc 2  make: *** internal error: invalid --jobserver-auth string 'fifo:/tmp/bgt/js.fifo'.  Stop.
replace  fifo  JOBS=-j4   rc 2  the same line
replace  fd    MAXJOBS=4  rc 0  --jobserver-auth=3,3
```

Repro: [`replace_mode.py`](../../audits/data/round-282-recc/replace_mode.py), GNU Make 4.3. It is the second breaker Low in `bwrap_shim.py`'s modes
no test runs, after round 245's two.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` `sandbox_make_auth_style`
inputs: augment, replace with a make and without one; make 4.3 and 4.4.1; a kind that is known and one that is not
gap: the version probe is skipped on the word of a wrapper that `replace` leaves out
track: judgement

## Required Fix

Under `replace`, an element that would hand a make `MAKEFLAGS` is probed whatever its kind, or gets no auth where the probe
cannot run.

## Out of Scope

An operator's own `make` wrapper that mangles the auth ([wrapper-contract.md](../../guides/wrapper-contract.md)).

## Acceptance Test

The four rows above each end 0, on make 4.3 and 4.4.1; the guard reddens with the probe skipped under `replace`.
