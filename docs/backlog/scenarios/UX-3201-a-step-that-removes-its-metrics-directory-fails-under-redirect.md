# UX-3201: a step that removes its recc metrics directory fails under redirect

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's first code pass on round 283, 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Low:** `tools/native_trace/bwrap_shim.py` · unrun-mode

**Guard:** `tests/unit/test_the_guide_says_what_redirect_breaks.py`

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

## Decision

`Route:` the guide says it. The mount is what keeps one sandbox's metrics out of another's (`UX-1987`), and a hard link never leaves a
mount, so no path of ours passes all three steps. `docs/guides/cli.md` names the class, a mount of its own that is there before the first recc, and what fails on it: removing the metrics directory,
hard-linking the file, and testing that it is not there yet.
`Files:` `docs/guides/cli.md`, `tests/unit/test_the_guide_says_what_redirect_breaks.py`
`Guard:` `tests/unit/test_the_guide_says_what_redirect_breaks.py` runs the three steps under a real bwrap with and without the flag, and
requires the guide to name each one that differs
`Mutation:` drop one of the three from the guide; let the shim skip the mount
`Class:` product
`Invariant:` each of the three steps, and the class they come from, is in the guide
`Proof:` the Motivation's three rows, each read off a real bwrap by the test.

## Attacks

- Medium: `mkdir` or `mv` of the directory and `rm -rf /tmp/*` differ too, and a write with no `mkdir` passes only with the flag.
  Fixed: the guide names the class, with the three as its examples.

## Required Fix

Either the three steps pass, or the guide says which steps `redirect` breaks.

## Out of Scope

The default, `off`, which touches nothing.

## Acceptance Test

Each of the three commands ends the same with the flag as without, under a real bwrap; or the guide names them and a test holds that.

## Outcome (session, 2026-12-24)

**Premise:** held: under bubblewrap 0.9.0 each of the three steps ends 0 without the flag and 1 with it, read by the guard itself.
`docs/guides/cli.md`'s `--recc-metrics` entry names them and the class they come from.

**Mutations**, each reverted: the guide loses the hard link, 1 failed; the shim skips the mount, 1 failed.

**Deviation:** none: the Required Fix's second half.
