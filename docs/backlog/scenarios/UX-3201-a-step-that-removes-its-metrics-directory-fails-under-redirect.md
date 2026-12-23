# UX-3201: a step that removes its recc metrics directory fails under redirect

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's first code pass on round 283, 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/native_trace/bwrap_shim.py` · unrun-mode

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`--recc-metrics redirect` gives a sandbox a bind mount where its `$RECC_METRICS_FILE` points. A mount point cannot be removed and
nothing links out of it, and the file is there before the first recc runs. Three steps that pass without the flag fail with it, on
main before round 283 too:

```text
bw.sh, bwrap 0.9.0                                            off   redirect
rm -rf "$(dirname $RECC_METRICS_FILE)"                        rc 0  rc 1
ln $RECC_METRICS_FILE /tmp/recc/keep                          rc 0  rc 1
test ! -e $RECC_METRICS_FILE                                  rc 0  rc 1
```

## Decomposition

surfaces: `recc_metrics_plan` and `build_shim_argv` in `tools/native_trace/bwrap_shim.py`; `docs/guides/cli.md`
inputs: a step that removes, links or tests the file, or its directory, before and after recc runs
journey: capture a build whose recipe tidies its own recc metrics
gap: the flag changes what a step can do with a path it named
track: judgement

## Required Fix

Either the three steps pass, or the guide says which steps `redirect` breaks.

## Out of Scope

The default, `off`, which touches nothing.

## Acceptance Test

Each of the three commands ends the same with the flag as without, under a real bwrap; or the guide names them and a test holds that.
