# UX-1487: make -j1 leaves a wrapped lld unpinned

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1483, UX-1485 | **Found by:** UX-1483, 2026-12-01 | **Serves:** every wrapped lld under `make -j1` | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py`

## Motivation

UX-1483 found that lld 22 has no jobserver client, so the wrapper pins
its width with `--thinlto-jobs=`. Under `make -j1`, GNU make 4.4.1 sets
no `--jobserver-auth` in the sub-environment, so the wrapper takes its
no-auth branch and execs the real tool with no `--threads=`. lld then
uses every core.

## Decomposition

Input classes: `MAKEFLAGS` with `-j1`; with `-j1` and a stale
`--jobserver-auth`; `-j2` or wider with no auth; no `MAKEFLAGS` at all.

## Required Fix

At the no-auth exec branch in `tools/native_trace/wrappers/_common.sh`
(the exec near line 294), when `MAKEFLAGS` carries `-j1`, pass the
pin at width 1. Flip `test_make_j1_hands_the_wrapper_no_jobserver_so_nothing_is_pinned`
in `tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py`, which
currently asserts that nothing is pinned. It lands with UX-1485, after
round 180's rewrite of `_common.sh`.

## Out of Scope

Wider `-jN` without auth, which keeps its present behaviour. The
jobserver protocol itself.

## Acceptance Test

Under `make -j1` with a wrapped lld, the real tool receives the width-1
pin on its command line, and a link with `-j1` uses one thread, with
the command and output pasted.

## Outcome

_Not started._
