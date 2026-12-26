# UX-3800: a script's capture with `--wrapped-log /dev/stdout` takes that name from the machine

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 327's breaker, 2026-12-26, pre-existing | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_scripts_log_path_that_is_no_file_is_left_alone.py`

## Motivation

A script's log is made anew: `run_wrapper_command` removes what is at the path, then the shim of its `bst` writes there. `bga capture run --wrapped-log /dev/stdout ... -- ./ci.sh >> ci.log`
names a link to a regular file, which `UX-3022` lets pass, so the link is removed. As root that is the machine's own `/dev/stdout`: a regular file stands there afterwards and each later
program that opens it writes into that. It happened on the breaker's machine. A user who is not root gets a traceback.

## Decomposition

surfaces: `run_wrapper_command` in `tools/bst_run_wrapped.py`
inputs: a file; a link to one; a link to the caller's own output; `/dev/stdout`
journey: keep a script's build log in the CI job's own log
gap: a name is removed without asking whose it is
track: mechanical

## Decision

`Route:` a path that leads to the file of this process's stdin, stdout or stderr is not removed; the shim's `bst` writes into it. Any other link is replaced, as before.
`Files:` `tools/bst_run_wrapped.py`, `tools/capture_folder.py`
`Guard:` `tests/unit/test_a_scripts_log_path_that_is_no_file_is_left_alone.py`
`Mutation:` remove it as any other
`Class:` product
`Invariant:` a capture removes no name that leads to its caller's own output
`Proof:` a link to the file the capture's stdout goes to

## Required Fix

The link stays, and the build's log is in the file it leads to.

## Out of Scope

A direct build: it writes through the link.

## Acceptance Test

A script's capture whose `--wrapped-log` is a link to the file its stdout goes to leaves the link, and the file holds the build's log. Removing it reddens the test.

## Outcome

Closed in round 327, 2026-12-26. The capture above, main then this row:

```text
the link     replaced by a regular file   -> a link still
its file     no build log                 -> the build's log
```

1 mutation, red over a green baseline: the path is removed whatever it leads to.

Deviation: none.
