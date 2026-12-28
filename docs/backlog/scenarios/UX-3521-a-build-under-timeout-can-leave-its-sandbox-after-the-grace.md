# UX-3521: a build under `timeout` on a terminal can leave a running sandbox behind

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 304, the author of UX-3231, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On a terminal a script runs `timeout 600 /path/bst build`. A Ctrl-C does not reach that `bst`, and bga does not tell it, for on a terminal it
would ask (`UX-3231`, attack 10). At the end of the grace SIGTERM comes, `bst` does not always end its jobs in the 2 s it then has, and
buildbox-run and bwrap run on after the capture, until their command ends:

```text
$ DELAY=0.1..0.9 TTY=1 ACT=2 GRACE=1 r.py TREE timeout     real BuildStream 2.8.2, two at a time, 4 CPUs
main dd13dd959   7 of 18 left 3 or 6 processes
round 304        2 of 18 left 3
```

They run, state S, so the watch of `UX-3232` does not note them. The rig is `/mnt/project-files/laneD-round-304/r.py`.

## Decomposition

surfaces: `_Stop.watch`, `_Stop.escalate` in `tools/bst_run_wrapped.py`
inputs: `bst` by its path in its own group and in another; a service the script started, which must stay

## Required Fix

What a `bst` a script runs by its path has below it when the kill step ends that `bst` is ended with it.

## Out of Scope

Telling that `bst` of the Ctrl-C.

## Acceptance Test

The command above, 40 runs on a loaded machine: nothing is left in any; a `setsid sleep 77` of the script still runs (container).
