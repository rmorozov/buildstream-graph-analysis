# UX-1443: the interrupt guide says whatever the build completed is analyzed; an interrupt in the raw log's copy-out analyzes nothing

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** review 41 (2026-11-30) | **Serves:** R5 | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_interrupt_guide_names_the_unanalyzed_trace.py`

## Motivation

`docs/guides/real-project.md:91`: "`bga snapshot` exits **130**. Whatever the
build completed is kept and analyzed", and `:99`: an interrupt during the
post-build extraction "is the one case with a next step". `UX-1434` added a
second. A Ctrl-C while `publish_raw_log` moves the log, or a write that fails
there, raises `PublishInterrupted` or `RawLogRefused`; `main` prints
"Interrupted, and no Plane 2 trace can be analyzed: ..." and returns 130
without parsing (`tools/bst_native_build_tracer.py:11254-11256`). The
complete trace stays in the capture's private scratch, `0600`, and the notice
names its path. The guard `test_the_raw_log_is_moved_out_of_the_scratch.py`
holds the behaviour; no guide says it, or what to run next.

## Required Fix

`real-project.md`'s interrupt section names the case, the line the notice
prints, and the next step, checked by running `bga capture report TRACE` on a
kept trace (cli.md:1357) rather than assumed.

## Out of Scope

Changing the refusal or where the trace is kept.

## Acceptance Test

A guard reads the notice's lead words from the tracer's source and finds them
in `real-project.md`; a reworded notice reddens it.

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ grep -c "trace can be analyzed\|kept at" docs/guides/real-project.md        # main 3ca511e7
0
$ sed -n 91,92p docs/guides/real-project.md
`bga snapshot` exits **130**. Whatever the build completed is kept and
analyzed, and the report says the build did not finish — so no figure
```

### After

```text
$ mkdir -p kept/scratch && printf 'START pid=2 ppid=1 ts=1.0 element=a.bst cmd=cc1\nEND pid=2 ppid=1 ts=2.0 element=a.bst cmd=cc1\n...' > kept/scratch/plane2.log && chmod 600 kept/scratch/plane2.log
$ bga capture report kept/scratch/plane2.log | sed -n 4p; echo rc=$?
Processes traced: 2 (2 matched, 0 no observed exit)
rc=0
$ bga capture report --json kept/scratch/plane2.log > plane2.json; python3 -c "import json; print(json.load(open('plane2.json'))['schema'])"
plane2/v4
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_interrupt_guide_names_the_unanalyzed_trace.py
2 passed in 0.45s
```

The interrupt section names the copy-out case, prints the notice's line, and the next step as checked above; the
opening paragraph no longer says every interrupt is analyzed.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | `main`'s notice reworded (", so no Plane 2 trace") | 1 of 2 |
| M2 | `PublishInterrupted`'s reason reworded | 1 of 2 |
| M3 | "the complete trace is kept at" reworded | 1 of 2 |
| M4 | the guide as on main | 2 of 2 |

### Deviation from the Required Fix

The next step was checked on a hand-written owner-only trace, not one a real interrupted copy-out kept: a real one
needs a Ctrl-C inside `move_out`, which this container's `bst` capture cannot time.
