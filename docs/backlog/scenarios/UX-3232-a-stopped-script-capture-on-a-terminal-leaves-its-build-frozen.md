# UX-3232: a stopped script capture on a terminal leaves its build frozen

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on PR 511, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** `tests/unit/test_a_bst_a_script_runs_by_its_path_stops_cleanly.py`

## Motivation

On a terminal, a script runs `/path/bst build all.bst` in its own group. The stop's SIGINT makes `bst` stop its jobs and ask "(c)ontinue
(q)uit (t)erminate". A SIGTERM to bga, or a Ctrl-C nobody answers, then ends `bst` at the grace, and its buildbox-run, bwrap and sh stay in
state T: 9 processes, on main `3958633f6` (real BuildStream, `TTY=1 r.py main path`, the steward's `joint-507-511-breaker`).
bga names them as left behind and does not end them. A direct `bst` has `_Stop.unanswerable`, which a script's does not reach.

## Decomposition

surfaces: `_Stop.unanswerable`, `_Stop.tree` in `tools/bst_run_wrapped.py`
input classes: SIGINT answered, unanswered and pressed twice; SIGTERM, SIGHUP; `bst` by its path and through the shim
gap: whether a script's `bst` asks is not known, and its stopped jobs are in sessions of their own

## Decision

```text
Route:     while a script's capture stops, what a `bst` by its path in the script's session has stopped (state T), and what is below that, is noted
           every POLL_S (`_Stop.watch`) into `owner.late`, which the sweep ends: it continues, terminates, then kills. The group gets SIGINT as off
           a terminal. Where a signal came that is no SIGINT, a `bst` by its path that is the parent of a stopped job at two looks gets one more
           SIGINT, alone, unless it blocks it: BuildStream's own prompt takes that for "terminate", and prints its summary.
Files:     tools/bst_run_wrapped.py, tests/capture_cells.py, tests/unit/test_a_bst_a_script_runs_by_its_path_stops_cleanly.py
Mutation:  no watch; no second SIGINT; one at a Ctrl-C, at the first look, twice, to a wrapper of its name; all below `bst` noted
Class:     product
Invariant: a capture that has ended leaves no process of its build, and ends none of the user's; a miss is main's behaviour, a hit sends only SIGINT
Proof:     the stopped job's state and parent, by pid and start time: only BuildStream's question stops its jobs
```

This is the architect's, after two passes (`UX-1905`). The first two versions predicted who would ask, from its outputs and arguments, and sent that
one SIGTERM: five of the seven attacks below hit the prediction or the SIGTERM, which also cost the summary.

## Attacks

First pass, on `e72b7c8b2`, each with BuildStream 2.8.2. That version noted all below a `bst`, and made SIGTERM the whole script's first stage.

1. High: a wrapper named `bst` that starts a service (`setsid sleep 77 & exec bst "$@"`) lost it. Only stopped processes are noted now.
2. High: on a terminal a SIGTERM cut a script's next steps, `bst show` and bga's own shim too. No SIGTERM is sent for it now.
3. Medium: after any recorded build no `bst` was told by SIGTERM first. Whether one asks is read off its own jobs now.
4. Suspect: a terminal that cannot be opened (another user's, or held with `TIOCEXCL`) read as none. None is opened now.

Second pass, on `95293eb00`, with BuildStream 2.8.2.

5. Medium: a shell wrapper named `bst` on a terminal got the SIGTERM meant for one that asks, and lost its own next steps. Gone with the SIGTERM.
6. Low: `bst build & wait` lost its summary at a SIGTERM. Its stdin is /dev/null, whose end answers the question at once; it has the summary again.
7. Low, kept: once `bst` has ended bash goes on to the script's next step, as it does off a terminal on main.

Open, from the architect: a `bst` on a terminal with no job running as the SIGTERM comes stops nothing, so it waits out the grace, as on main.

Third pass, on `f952a991d`, with BuildStream 2.8.2: 9 cells of SIGTERM on a terminal end in 0.4 to 1.9 s with the summary, 8 to 14 s on main.

8. Low: a wrapper named `bst` with a stopped child of its own heard the second SIGINT, and lost that child to the sweep. Only the `bst` below it counts now.
9. Low, kept: a stopped service that the real `bst` has below it, as after `exec`, reads as its job, and is ended.
10. Better than main, kept: a capture inside a capture passes a SIGTERM on as SIGINT, so the inner one's question waits out the grace; nothing is left.

The verifier, on `9b1bfbb44`:

11. Low, the claim corrected: a terminal that really closes, its other end gone, holds `bst` for the grace, 8.2 s of 8, as on main with 9 jobs left
    frozen there. Nothing is left here. Filed as `UX-3520`.

CI, on `39a30f2e2`, and main too (1 of 40 runs under load):

12. Low: a wrapper named `bst` that starts a service and then `exec`s bga's shim lost it at the kill step, where shim and capture wait the same 30 s
    after a SIGTERM and the capture was first. It waits 3 s longer for a shim now (`SHIM_LEAD_S`).

## Required Fix

A capture that has ended leaves no process of its build stopped: the question is not asked where nobody can answer, or its jobs are ended.

## Out of Scope

An answered question: `t` ends the build cleanly in 2.3 s.

## Acceptance Test

The script above on a terminal, SIGTERM to bga, and a Ctrl-C without an answer: nothing of the build is left 1 s after the exit (container).

## Outcome (round 304, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

Real BuildStream 2.8.2, 4 CPUs, three elements building; on a terminal, `/path/bst build` in the script's group, a grace of 5 s; processes left in state T
(`TTY=1 ACT=15 GRACE=5 r.py TREE path`, `timeout`, `after`, `svc`, `prep`):

```text
                            main dd13dd959       here
SIGTERM                     7.2 s, 9 left        1.0 s, 0 left, the summary
SIGHUP, by `kill`           -                    1.0 s, 0 left, the summary
SIGTERM, under `timeout`    -                    2.0 s, 0 left, the summary
one Ctrl-C, no answer       7.1 s, 9 left        5.3 s, 0 left
two Ctrl-Cs                 4.8 s, 9 left        2.9 s, 0 left
after a recorded build      8.2 s, 9 left        0.9 s, 0 left, the summary; SIGTERM, a grace of 6 s
`setsid sleep 77` by a wrapper named `bst`       left running on both
a script's `bst show` after SIGTERM              runs on both, and its cleanup
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| nothing noted; no second SIGINT | `test_one_on_a_terminal_leaves_no_job_stopped` |
| all below a `bst` noted; no longer wait for a shim | `test_a_service_a_wrapper_named_bst_started_is_spared` |
| the second one at a Ctrl-C, at the first look, at each look, in the SIGTERM step, to one that blocks it, to a wrapper | `test_the_one_that_stopped_its_jobs_is_told_once_more` |

### Deviation from the Required Fix

None.
