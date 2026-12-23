# UX-2682: a disk that fills during a real build still costs the whole report

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1827` | **Found by:** round 251's real builds, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_failed_copy_ends_no_other_copy.py`

## Motivation

`UX-1827` was tried on a disk that filled after the build. During a build of 300 elements the first write refused is the
build log's own: `run_wrapped` stops the build and raises, `BookRefused` never comes, and the capture ends in a traceback
with the trace on disk and no report. With the raw log's target on the same disk there is no room for its second copy
either, and the report is not tried although removing the scratch has just freed two thirds of that disk.

## Decomposition

surfaces: `run_wrapped`, `_Log` in `tools/bst_run_wrapped.py`; `run_traced_build`, `main` in `tools/bst_native_build_tracer.py`;
`shortfall` in `bga/plane2.py`
inputs: the log refused mid build, at its last line, at its open; the raw log refused with the trace kept, with none kept
gap: two refusals that end the capture with the trace whole
track: judgement

## Decision

- A refused build log is one more lost record. The build is stopped, as before: the hook's own writes are refused by the
  same disk, so what it would go on to do is not captured. The log is a prefix; the run extracted from it is marked
  unfinished, so it is no later run's baseline, and its cache keys are not counted.
- A raw log with no room for its copy is read where it was kept.
- A `bst build` in the log with no `Return code:` says by itself that its build is unfinished; so does `run/` with no readable
  `run-context.json`. Neither is a baseline, whoever ended the capture.
- A `bst` under a wrapper has the refusal in the shim's process. The shim renames a file made before the build as soon as
  the refusal comes, which a full disk allows, so the wrapper's exit 0 hides nothing.
- A record refused for space on the trace's own disk makes the trace a lost record too, and withholds the unused
  dependencies: the hook drops a refused line unsaid.
- Rejected: going on with the build and no log. The report would describe hours of build with no record of them.

`Proof:` on a 20 MB and a 30 MB tmpfs, real BuildStream 2.8.2, the capture ends with its report and exits non-zero.

## Attacks

- High: a wrapper deaf to its `bst` made a stopped build a finished one, and the next snapshot compared against it. Fixed.
- High: a signal after a stopped build said "the build itself completed" and gave an extract command that agreed. Fixed.
- High: `run/` cut before `run-context.json` counted as healthy. Fixed.
- Medium: the trace is short as well, and nothing said so. Fixed where a record on its disk was refused; a disk that fills
  and clears unseen is `UX-2680`.
- Medium: a `bst` that exits 0 while being stopped read "The build succeeded, but". Fixed.
- Medium: a signal during the stop, with no room for the copy, gave up the kept trace. Fixed.
- Medium, the fifth pass, no High: a signal while the shim stops lost the refusal; the trace's disk was looked for in the
  project after a fallback to `TMPDIR`; the log's last command of any kind decided "unfinished"; `bga wrap` exited 0 over a
  stopped build; a wrapper's second `bst build` died of the full disk. Fixed, with its three Lows: a log refused at its
  first line, for another reason than space, or never opened, was a traceback or "no build ran".
- Medium, the sixth pass, no High: closing the refused log replaced what had stopped the build; a signal after a log refused
  at its end lost it; the shim's reason was always "no space". Fixed. A shim killed outright is `UX-2683`.
- Accepted, after the Codex fix (`UX-1827`), both on main: a run with only `sources.json` refused stays a baseline, its times
  whole; `capture run` warns and exits 0 when `bst show` itself meets the full disk, which reaches us as its text alone.
- Accepted: a log refused only at its last lines marks a finished build unfinished.

## Required Fix

Either refusal leaves a report of what had run, which names what was lost.

## Out of Scope

A capture killed by SIGKILL: its trace stays in `.bga/tmp` and `bga capture report` reads it.

## Acceptance Test

A log refused by the kernel (`RLIMIT_FSIZE`) mid build and at its last line, and a raw log kept in the scratch: each gives
a report. Mutation: raise as before (red).

## Outcome (round 251, 2026-12-23) — 🟢 Done

**Premise:** held: the first real build on a full disk ended in a traceback on this branch, as on main.

### The gap and the close, measured

BuildStream 2.8.2, 300 elements, `--jobserver auto --bst-patch jobserver --trace-opens`, 4 CPUs:

```text
disk that fills                              before                        here
.bga alone, 20 MB, bga capture run           a traceback, no report        4,143 processes, 4 records named, exit 255
.bga and the report, 30 MB, capture run      no report, the trace kept     6,347 processes, 6 named, 78 build steps, exit 255
.bga and its store, 30 MB, bga snapshot      as above                      6,143 processes, the snapshot analyzed, exit 255
the same, through a script that exits 0      a finished build (breaker)    6,254 processes, unfinished, exit 1
project, cache, scratch, report, 1,150 MB    bst fails first, 18,196       17,997 processes, 207 steps, 3 failed elements, exit 255
```

The next snapshot on that project, given room: "No comparison: the 1 previous snapshot records a build that did not finish".

### Mutations verified red and reverted

59 over a green baseline: the refusal raised as before, `stopped` always and never, the closing error raised, the log not
named, its cache keys read, `kept` or `returncode` dropped, no early return for no trace, the exit left zero, a stopped build extracted as finished, the messages;
then the shim's mark, `Return code:`, `run-context.json`, `bga wrap`, the trace's disk, the kept trace and the last lines, each undone.

### Deviation from the Required Fix

Wider: a build `bga` stopped is extracted as an interrupted one, and `lost_records` says "lost or cut short".
