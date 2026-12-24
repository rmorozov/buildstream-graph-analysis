# UX-3082: one Ctrl-C waits the whole grace under a script that also ignores HUP

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's joint attack on PRs 484 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`bga capture run ... -- ./w.sh`, one SIGINT to the capture, real BuildStream 2.8.2, `w.sh` running `bst ... build all.bst` after its trap:

| trap | grace | ends |
|---|---|---|
| `trap '' INT TERM` | default, 300 s | 18 s, on main `18af04dee`, 484, 485 and the two joined |
| `trap '' INT TERM HUP` | default, 300 s | still about 50 processes at 45 s, when the watch ended: 7 of 7, on the same four |
| `trap '' INT TERM HUP` | 2 s | 32 s, nothing left (joined only) |

So one more ignored signal turns an 18 s stop into one that waits for the grace. `UX-2961` and `UX-2963` show the same wait from
other causes. Not established: which step of the stop relies on HUP.

## Decomposition

surfaces: `_Stop` in `tools/bst_run_wrapped.py`
input classes: each of INT, TERM and HUP ignored or not; a recorded `bst` and one by its path
guards: the seconds from one Ctrl-C to the exit, per class

## Decision

```text
Route:     The owner of an entry started with all three signals ignored is found again: `current` returned a new empty one each time,
           since it knows an owner by its handler, and there was none. So the shim never recorded the `bst` it started,
           and the stop had nobody to tell. `install` lists such an owner, `leave` takes it off.
Rejected:  The shim takes SIGINT back: then what a script ignores on purpose is not ignored. The paths handed to `run_wrapped` one by one:
           the refused log's mark and "a build began" were lost the same way.
Files:     tools/capture_owner.py
Size:      8
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  no list
Class:     product (R4)
Invariant: Each `bst` a shim starts is in the capture's records before the shim reads its first line.
Proof:     "is there an owner": a handler, or the list, which only `install` and `leave` write on the main thread; with no handler
           installed no signal cuts either.
```

## Required Fix

A stop reaches a recorded `bst` whatever its script ignores, without waiting for the grace.

## Out of Scope

A `bst` by its path (`UX-2963`); a stopped shim (`UX-2961`).

## Acceptance Test

The second row of the table ends as the first does, and `bst` gets one SIGINT (container).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held; its cause was in `tools/capture_owner.py`.

### The gap and the close, measured

Real BuildStream 2.8.2, 4 CPUs, three elements building; one SIGINT to the capture, default grace; the script's trap:

```text
                                       main                             here
`trap '' INT TERM`                     18.0 s                           18.0 s
`trap '' INT TERM HUP`                 still running at 45 s            18.0 s
```

The open question of the Motivation: no step relies on HUP. With all three ignored the shim installed no handler, `current()`
gave a new empty owner at each call, and the `bst` it started was never recorded. The 18 s are `bst`'s own: with no bga it takes 15.8 s to
stop there, since its `buildbox-fuse` ignores SIGTERM too.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the owner of a deaf entry not listed | `test_an_entry_that_ignores_all_three_is_found_until_it_leaves` |

**Deviation:** none.
