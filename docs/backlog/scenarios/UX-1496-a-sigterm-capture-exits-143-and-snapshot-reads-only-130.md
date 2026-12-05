# UX-1496: a SIGTERM'd capture exits 143, and `bga snapshot`, the interrupt guide and the exit-code table know only 130

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1486 | **Found by:** review 42 (2026-12-01) | **Serves:** a CI job or `timeout` that stops a capture with SIGTERM | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_a_sigterm_snapshot_reads_as_an_interrupt.py

## Motivation

`UX-1486` made SIGTERM unwind a capture like Ctrl-C and its exit status name
the signal (`_interrupt_status`: `128 + signum`, so 143). Three readers of
the status did not move:

```text
$ grep -n "== 130" tools/*.py bga/*.py
tools/bga_snapshot.py:987:    if build_exit == 130:
$ grep -n "130\|143" docs/guides/cli.md docs/guides/real-project.md | grep -v "s CPU\|[0-9]s "
cli.md:1976 `130`: interrupted      real-project.md:91 `bga snapshot` exits **130**
(no 143 in either)
```

`snapshot` prints its "Interrupted. The capture was kept" line, and the
unfinished-build wording, only for 130; a 143 reads as `bst exited 143`.
The tracer's own docstring (`CaptureInterrupted`, `tools/bst_native_build_tracer.py:295`)
names the mistake: an interrupt arriving as an ordinary exit status.
`test_an_interrupted_capture_leaves_no_fifo.py` runs the tracer alone and
never reaches `snapshot`.

## Decomposition

Input classes: SIGINT and SIGTERM to the capture's own process; SIGTERM to
the `bga snapshot` process group; SIGTERM before the build starts; SIGKILL
(no unwind, exit 137). Journey: `bga snapshot -- bst build` stopped with
`kill -TERM`, then the "Interrupted" line, the exit status and `bga view`'s
unfinished-build label.

## Required Fix

`snapshot` treats 130 and 143 as the interrupt, from one constant the tracer
exports; `cli.md`'s exit-code row and `real-project.md`'s interrupt section
name both signals.

## Out of Scope

SIGHUP and SIGQUIT; what a SIGKILL leaves behind (`UX-1486` measured it).

## Acceptance Test

A guard sends SIGTERM to a fake-`bst` `bga snapshot` and finds the
"Interrupted" line and exit 143; mutating the comparison back to `== 130`
reddens it.

## Outcome

### The gap, measured

A real `bga snapshot` process (tracer in-process, fake `bst` sleeping in `build`, hook compile and bwrap stubbed):

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_sigterm_snapshot_reads_as_an_interrupt.py   (on main's `== 130`)
[SIGINT]  passed
[SIGTERM] FAILED: exit 143, stderr "Interrupted (SIGTERM). Analyzing ...", then
          "No run directory was extracted - the build exited 143 ..." and no "Interrupted. The capture was kept" line
```

### The close, measured

`bst_native_build_tracer.INTERRUPT_EXIT_STATUSES` (`128 + SIGINT`, `128 + SIGTERM`); `snapshot` tests membership and
that the status is the one the tracer returned for its own interrupt (`last_interrupt_status`): the breaker pass showed a
fake `bst` exiting 143 by itself read as "Interrupted" on membership alone.

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_sigterm_snapshot_reads_as_an_interrupt.py
4 passed in 2.15s
```

| mutation | result |
|---|---|
| `build_exit in INTERRUPT_EXIT_STATUSES` -> `build_exit == 130` | 1 failed (the SIGTERM case) |
| drop `and build_exit == tracer.last_interrupt_status` | `test_a_bst_that_exits_143_by_itself_is_not_an_interrupt` red |

`cli.md`'s `130` row and `real-project.md`'s interrupt section name 143 and SIGTERM.

### Deviation

SIGTERM before the build starts and to the process group are covered by `UX-1486`'s tracer guard, not re-run here.
