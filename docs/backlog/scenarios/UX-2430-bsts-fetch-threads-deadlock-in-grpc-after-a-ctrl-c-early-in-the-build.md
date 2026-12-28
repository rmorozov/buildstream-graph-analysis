# UX-2430: bst's fetch threads deadlock in grpc after a Ctrl-C early in the build

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 235 (lane F), the breaker's signal pass on UX-2354's show-beside head, 2026-12-20 (`/tmp/claude-0/brk235m-s/`, uncommitted) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3773; the guard is that row's

## Motivation

A Ctrl-C about 3 s into a capture, while bst 2.8.2 is still in its fetch queue, leaves bst hung after
`Job.terminate`: a fetch thread holds grpc's channel lock in `CASCache.add_objects` while `channel_spin` waits on it,
and the capture then waits out `BGA_INTERRUPT_GRACE_SECONDS` (300 s) before SIGKILL.

```text
$ sig.sh <tag> INT 3.5   # examples/13 shrunk, cold cache, --jobserver 4, show beside
h1   rc 130  wall 4.0 s
h2   rc 130  wall 63.8 s   leftover buildbox-casd; faulthandler /tmp/claude-0/brk235m-s/fh-h2/28171.txt:
     grpc/_channel.py 1725 channel_spin -> threading.py 304 __enter__
     grpc/_channel.py 1136 _blocking <- cascache.py 437 add_objects <- _elementsources.py 125 stage_and_cache
     <- fetchqueue.py 75 _fetch_not_original <- job.py 350 child_action
$ sig.sh <tag> INT 3   # round 235 review, the same driver
show at nice 0                 3 of 11 hung 303 s    every hang's INT landed in bst's fetch queue (5 of 11 landed there)
show at nice 19 + SCHED_IDLE   3 of 11 hung 303 s    (3 of 11 landed in fetch)
$ ctl.sh <tag> <0.9-1.3>   # plain bst 2.8.2, no bga, SIGINT to its group, 60 s cap (scratchpad, uncommitted)
1 of 11 hung (61 s, KILLed); 2 of 11 landed in fetch
```

Without bga the deadlock reproduces, so it is bst's own; the show only moves how often a Ctrl-C lands in fetch. The
priority change was measured in UX-2354's review and not applied.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`shutdown_build_group`, the grace), the interrupt message
input classes: INT during fetch, during build, after the last job
guards: a capture of a hung fetch says what it waits on
track: judgement - whether bga names the wait (a faulthandler dump, a shorter grace while only fetch jobs ran) or only
reports it

## Required Fix

Decide what bga says while bst waits on its own deadlock (reproduced without bga above).

## Out of Scope

Patching BuildStream or grpc.

## Acceptance Test

A capture interrupted while bst's fetch hangs says so within the grace, measured with `sig.sh` at INT 3 s, 11 runs (container).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3773`](UX-3773-a-ctrl-c-or-a-closed-terminal-is-lost-doubled-or-held-for-the-whole-grace.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
