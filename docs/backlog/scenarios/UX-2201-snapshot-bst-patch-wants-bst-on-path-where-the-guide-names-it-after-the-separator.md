# UX-2201: `snapshot --bst-patch` wants `bst` on PATH where the guide names it after the separator

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 11, finding 9 (2026-12-16) | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_snapshot_takes_the_named_bst.py`

## Motivation

`jobserver.md` says to name the venv's `bin/bst` after `--`. `bga snapshot --bst-patch jobserver --jobserver auto --
/venv/bin/bst build all.bst`, with that venv not on PATH, prints "Error: bst is not on PATH, so this build cannot
start", exit 2 (walk seed 11, `bb15f7c8`). `capture run` takes the named path.

## Decomposition

Input classes: the named `bst` on PATH; off PATH; a second `bst` earlier on PATH. Journey: `bga snapshot` with the
patch.

## Required Fix

`snapshot` resolves the `bst` named after `--`, as `capture run` does, or the guide says it needs `bst` on PATH.

## Out of Scope

`snapshot` without `--bst-patch`.

## Acceptance Test

`snapshot --bst-patch` with a venv `bst` off PATH starts that `bst`, or the guide's sentence says otherwise (container).

## Decision

```text
Route:     snapshot's `main` skips `why_the_build_cannot_start` when --bst-patch is set and command[0] names a path:
           the preflight below it resolves and judges that exact file, as `capture run` does; stock snapshot unchanged
Rejected:  `why_the_build_cannot_start` checking any slashed command by path - moves stock snapshot (Out of Scope)
           and UX-150's sibling remedy; a guide sentence requiring PATH - a limit `capture run` does not have
Files:     tools/bga_snapshot.py, tests/unit/test_snapshot_takes_the_named_bst.py
Size:      ~40 (4 code, 35 test)
Guard:     test_snapshot_takes_the_named_bst.py - PATH without the venv, and PATH with another bst first:
           `snapshot --bst-patch jobserver --jobserver auto -- VENV/bin/bst build t.bst` reaches
           `bst_patch_preflight` with VENV/bin/bst (stubbed to refuse: nothing runs) and stderr has no "not on PATH"
Mutation:  remove the skip -> exit 2 "bst is not on PATH" before the preflight
Class:     product
Invariant: none; Proof: none - not systems code
Split:     own track, parallel with track A and UX-2222; before UX-2223 (both write snapshot's `main`)
```

## Outcome

**Gap measured.** `snapshot --bst-patch jobserver --jobserver auto -- VENV/bin/bst build t.bst`, `bst` off PATH, stubbed
preflight: exit 2 before `bst_patch_preflight` (`seen == []`), stderr "not on PATH" (mutation M1, first test red).

**Close measured.**

```text
$ python3 -m pytest -q tests/unit/test_snapshot_takes_the_named_bst.py
7 passed in 0.59s
$ python3 tools/dev_touching.py --base d73bb0cfc --list | grep '^tests' | xargs python3 -m pytest -n 2 -q   (after dev_records.py fetch)
4687 passed, 33 skipped in 287.99s
```

`make lint` clean. `dev_sizes.py --check`: `main`'s longest function 280 -> 281, file 2167 -> 2168; adopted with
`--adopt --force` (two cells of `tests/quality_reference.json`).

The fix: `main` skips `why_the_build_cannot_start` when `--bst-patch` is set and `command[0]` contains a separator;
`bst_patch_preflight` then resolves and judges that exact file. A bare `bst` and stock snapshot keep the doctor's check.
PATH in the guard is the scratch dir plus named dirs only, with `shutil.which("bst") is None` asserted for the off-PATH case.

Relative path: snapshot's preflight reads `./venv/bin/bst` against `project` (`launch(cmd, env, cwd=project)`);
`take_snapshot` passes `capture run` that same `project` as its project-dir, whose preflight reads it against
`args.project_dir`. They agree, from the cwd or a subdirectory of the project (`test_a_relative_path_is_read_against_...`).

**Mutation table.**

| Mutation | Reddened | Count |
|---|---|---|
| M1 remove the skip | off-PATH, real-preflight, relative-path tests | 3 failed, 4 passed |
| M2 skip for any slashed command, patch or not | `test_stock_snapshot_still_judges_the_command_by_path` | 1 failed, 6 passed |
| M3 skip whenever `--bst-patch`, bare `bst` too | `test_a_bare_bst_is_still_judged_by_the_doctor_under_the_patch` | 1 failed, 6 passed |

On-PATH and second-bst-first stay green under M1 (the doctor finds a `bst` either way); they pin that the preflight
gets the named file, not the PATH one.

**Deviation.** The Decision named ~40 lines (4 code, 35 test); landed 2 code, ~110 test (verifier holds added four cases).
