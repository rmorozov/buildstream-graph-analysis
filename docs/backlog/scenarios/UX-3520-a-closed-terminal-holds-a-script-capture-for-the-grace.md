# UX-3520: a terminal that closes holds a script's capture for the grace

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** round 304, the verifier of UX-3232, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On a terminal a script runs `/path/bst build`. The window closes: the terminal's other end is gone, and SIGHUP comes. BuildStream 2.8.2 asks its
question of a terminal that is no more, and waits with its jobs stopped until the grace ends, 300 s by default:

```text
TTY=1 ACT=X GRACE=8 r.py TREE path     here 8.2 s, 0 left     main dd13dd959 10.2 s, 9 left in state T
kill -HUP, the terminal open           here 0.8 s, 0 left, the summary
```

The second SIGINT of `UX-3232` does not come or does not help there; which was not traced. The rig is `/mnt/project-files/laneD-round-304/r.py`.

## Decomposition

surfaces: `_Stop.watch` in `tools/bst_run_wrapped.py`
inputs: a closed terminal; `bst` by its path, under `timeout`, through the shim, direct

## Required Fix

A capture whose terminal has closed ends its build in seconds, not after the grace.

## Out of Scope

The summary: nobody is there to read it.

## Acceptance Test

The script above, the terminal's other end closed: the capture is over within 10 s of a 30 s grace, and nothing of the build is left (container).
