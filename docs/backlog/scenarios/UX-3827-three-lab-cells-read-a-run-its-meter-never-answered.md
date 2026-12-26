# UX-3827: three lab cells read a run that its meter never answered

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on PR 559 (suite 2, job 160643471029, head `de36253c6`), 2026-12-26 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_nothing_the_lab_starts_outlives_it.py`

## Motivation

`test_a_stale_manifest_from_another_pid_is_never_read_and_a_second_lab_on_the_out_is_busy` failed with `KeyError: 'manifest'`; the pull request touches
neither the file nor `tools/vcpu`. A run is refused as `meter` when the meter is silent for 5 s (`UX-3669`), and such a run has no manifest and no checks.
The runner's log does not print the refusal, so that this was the cause is likely and not proven.

## Decomposition

surfaces: `tests/unit/test_nothing_the_lab_starts_outlives_it.py`
inputs: the meter silent on no run, on the first run
track: mechanical

## Required Fix

No cell of the file reads a refused run as if it were judged. `UX-3726` did this for the other lab file.

## Out of Scope

Why the meter is silent (`UX-3727`), and the 5 s wait.

## Acceptance Test

With the meter silent at the end of the first capture, each cell that reads a run passes.

## Outcome (round 328, 2026-12-26)

**Premise:** held for three cells of the file, each red with a `KeyError` when `capture` in `tools/vcpu/lab.py` is given one planted `Silent`:

```text
$ python -m pytest -q -n4 tests/unit/test_nothing_the_lab_starts_outlives_it.py -k "stuck_past or stale_manifest or 300_orph"
main's file    3 failed    KeyError: 'manifest' (CI's), KeyError: 'checks', KeyError: 'outlived'
now            5 passed    each with its first capture silent, two of them with no silence too
```

The stale-manifest cell now reads the meter's own manifest, which is there whether or not the meter answered. The other two make a run whose meter was
silent again, in a new lab, up to three times, and warn; a meter silent on all three reds them by name. The file's other cells read no run.

| # | mutation | reddened |
|---|---|---|
| M1 | `_read_manifest` takes any pid's manifest | the stale-manifest cell, both |
| M2 | `mark` forgets the members the last cgroup kept | the stuck-member cell |
| M3 | `heard` keeps a refused run | the 300 orphans and the stuck member, with the first capture silent |
| M4 | the root marks left on a helper | `test_no_mark_sits_on_a_helper` |

**Codex on PR 567:** right. The first form left the stuck-member cell's `lab_root` and freezer marks on a new helper, so `make test` ran a root cell and the
root step lost it. The marks are back on it, and it is one cell and not two: the root step allows two freezer skips, which CI's runners give.

**Deviation:** `heard` is not `judged` of `UX-3726`: a planter is no build, so the harness refuses each of its runs for other reasons.
