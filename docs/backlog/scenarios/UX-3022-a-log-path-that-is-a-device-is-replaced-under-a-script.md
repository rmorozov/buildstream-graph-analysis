# UX-3022: a `--wrapped-log` that is a FIFO or a device is replaced under a script

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 272's breaker, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_scripts_log_path_that_is_no_file_is_left_alone.py`

## Motivation

`bga capture run --wrapped-log PATH -- ./script.sh`, PATH a FIFO or a character device (1,3): each was gone after the capture and a regular
file stood there, on main too. `run_wrapper_command` removes what is at the path so that its shim can make the log anew. As root,
`/dev/null` itself would go (read, not run). A directory there ends the capture in a traceback, after the earlier books went.

## Decomposition

surfaces: `run_wrapper_command` in `tools/bst_run_wrapped.py`, the open of the outputs in `tools/bst_native_build_tracer.py`
inputs: a FIFO, a device, a directory, a link to each; `bga capture run` and `python -m tools.bst_run_wrapped`
gap: the removal does not ask what stands there

## Decision

`Route:` refuse it, before anything starts and before an earlier book goes: a script's log at a path that stands and is no regular file, a link to one
read as what it leads to, ends in exit 2 with a line that names the path and what is there. `/dev/null` too: no log is asked for by leaving
the flag out. The removal asks the same question again, so that a path which changes after the check is not taken either.
`Rejected:` write to the FIFO in place: the shim opens the log once for each `bst`, and a reader sees an end of file after the first. Log elsewhere
and say so: a reader blocked on the FIFO would wait for ever.
`Files:` `tools/bst_run_wrapped.py`, `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_scripts_log_path_that_is_no_file_is_left_alone.py`
`Mutation:` drop the check; read a link as itself; keep a link to a regular file; remove whatever stands there; check after the earlier books went
`Class:` product
`Invariant:` a capture removes nothing but a regular file it was named, and a refusal changes nothing on disk
`Proof:` a real FIFO, a directory, a socket, a character device where the container may make one, and a link to each, through both entries

## Attacks

- High: a link to a regular file passes a check that follows it; a removal that asks `lstat` keeps the link, and the shim's exclusive open fails, so the
  earlier build's log is read as this one's. Taken: the removal takes the link itself, as before, when what it leads to is a regular file or nothing.
- Medium: a path that becomes a FIFO after the check. Taken: asked again at the removal, and refused there, before the script starts.
- Medium: `/dev/null` logged elsewhere leaves `--run-dir` and the correlation reading `/dev/null`. Taken: `/dev/null` is refused as any device is; a
  capture that wants no log leaves the flag out.
- Low: an interrupt's own removal. Not needed: it removes only a file whose identity the shim recorded.

## Required Fix

Nothing but a regular file is removed. What a script's capture does with such a path instead, refuse it or log elsewhere, is the Decision.

## Out of Scope

A direct `bst build`, which writes to a FIFO in place.

## Acceptance Test

A FIFO at `--wrapped-log` under a script is still a FIFO afterwards; a mutation that removes it reddens it (container).

## Outcome (round 299, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
--wrapped-log a FIFO, a socket, a device or a link to one, for a script      removed, and a file put in its place
the guard on 5c050cb6e                                                         15 failed, 2 passed
```

### After

```text
the guard here                                                                 17 passed
the capture                                                                    refuses before the build, exit 2, the path untouched
a link to a regular file, or to nothing                                        replaced, as before
```

### Mutations verified red and reverted (5)

| # | mutation | failed |
|---|---|---|
| M1 | no refusal for a script | 7 |
| M2 | the wrapper alone not asked | 8 |
| M3 | a link not followed | 8 |
| M4 | asked after the removal | 15 |
| M5 | a dangling link refused | 2 |

### Deviation from the Required Fix

The tracer half only, as the row was queued. `_clear_given_up` is unchanged: it removes only a file whose identity the shim recorded.
