# UX-4461: `bga view --export` writes no page for a project whose elements share one build root

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 360's first real build, three elements of freedesktop-sdk (Actions run 52774285022) | **Serves:** R1, R2 | **Topic:** viewer | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shared_build_root_still_draws_both_planes.py`

**Raises:** `tools/bga_timeline.py`, `tools/bst_native_build_tracer.py` - the read of the report's names, 20 and 13 lines

## Motivation

```text
$ bga view @last --export page.html
Error: no Plane 1 'bst-builder' B event found for element 'meson'
exit 2, no file
```

freedesktop-sdk sets `build-root: /buildstream-build`, so the hook tags a process with that folder's name or, where it runs in a source folder, with `meson`. The report resolves each sandbox to its element by its commands (`UX-56`); the timeline reads the raw log's tags. `choose_anchor` then finds no element in both planes, falls back to the longest tag, and the merge refuses. `bga timeline` fails the same way, and where one tag happens to be right the rest are drawn under names of no element.

## Decomposition

surfaces: `tools/bga_timeline.py`, `tools/native_trace_to_chrome_trace.py`, `tools/bst_native_build_tracer.py`
inputs: both formats; one element asked for; a report that resolved all, none, or was not written
track: judgement: which name wins where two are known

## Required Fix

- The timeline names each process by the report's `invocation_correlation.resolved`, in both formats.
- Planes that share no name draw Plane 1 alone and say why, as a log without any tag does.

## Out of Scope

- A shim pid that two sandboxes had one after another (`UX-3200`): the report's key is then `PID.N`, the log's `PID`, and those keep their tag.
- Declined: `bga native-to-chrome`, because it is given a log and no report to read names from.

## Acceptance Test

The page and both formats are written for a snapshot whose log has one tag, each sandbox under its element; and the same three elements built again export a page.

## Outcome (round 360, 2026-12-30) — 🟢 Done

**Premise:** held: the log's tags are folders under a shared build root, and only the report has the elements.

Three real elements of freedesktop-sdk, before and after, on GitHub's runner:

```text
Actions run 52774285022   bga view --export   exit 2, no file
Actions run 52782862075   bga view --export   exit 0, 459 KiB with the timeline; both planes meet at components/lz4.bst
```

The six long builds started before the repair, and each `--export` failed with this error. Mutations, each red:

| mutation | in |
|---|---|
| the names left out of the merged Chrome trace | `tools/bga_timeline.py` |
| left out of its spans | `tools/bga_timeline.py` |
| left out of the TrackEvent pass | `tools/bga_timeline.py` |
| planes that share no name joined at the longest | `tools/bga_timeline.py` |

A page or trace that was written before is the same where each tag names its element.
