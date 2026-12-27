# UX-2470: the size ledger is a seventh register every lane rewrites

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2413 | **Found by:** UX-2413's Decision item 6 (deferred) and round 237's verifiers | **Serves:** every lane that lands while another is open, and the steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_size_ledger_only_shrinks.py`, `tests/unit/test_two_rounds_close_without_a_shared_line.py`

## Motivation

`tests/quality_reference.json` conflicted in 5 of the 11 catch-ups UX-2413 counted. Round 237 alone rewrote 28 of its
lines with `dev_sizes.py --adopt --force` (`git show fc1c30365 --stat`), and `--adopt` rewrites the `"paths"` key too,
which main carried as `["tools/vcpu/costs.py"]`: two lanes growing any tool files conflict there.

## Decomposition

surfaces: `tools/dev_sizes.py`, `tests/quality_reference.json`, `tests/unit/test_the_size_ledger_only_shrinks.py`, push-check
guards: two lanes each growing a different tool file merge in both orders
gap: a per-file ratchet committed beside every lane's code
track: judgement

## Required Fix

Two lanes growing different files merge with no conflict on the size ledger. The architect's proposed route: `dev_sizes.py
--check` measures the merge-base tree itself, and a forced raise is a `**Raises:**` line in the lane's own task file.

## Out of Scope

The six registers UX-2413 builds; `tests/quality_baseline.json`.

## Acceptance Test

UX-2413's walk gains a step that grows one tool file per lane; both orders merge clean and `dev_sizes.py --check` passes
on each merge. Read in the container; push-check's wall before and after is pasted.

## Outcome (round 342, 2026-12-27) — 🟢 Done

**Premise:** held. The last two catch-ups with main, `d5c1d48a2` and `60ac0e63a`, each wrote `tests/quality_reference.json` again.

### After

`tests/quality_reference.json` is gone. `dev_sizes.py --check` measures the merge-base's tree and this one, and a file of both that grew is red unless a `**Raises:**` line that this
diff adds to a task file names it. On main, and in CI on the merge commit, the base is the first parent. It read its own change first:

```text
$ python3 tools/dev_sizes.py --check --base HEAD~1
grew: tools/dev_sizes.py longest_function 35 -> 37
shrink it, or say why in this task's file, with a header line:
**Raises:** `tools/dev_sizes.py`
```

and that function was shortened. `UX-2413`'s walk has the step: each lane grows a tool file and says so in the row it files. The check after each merge,
printed from `test_two_lanes_that_each_grow_a_tool_file_pass_the_size_check_merged`:

```text
$ git checkout -B try lane-237; git merge --no-edit lane-238; python3 tools/dev_sizes.py --check --root . --base main --paths tools
raised: tools/lane_237.py file_lines 1 -> 2
raised: tools/lane_238.py file_lines 1 -> 2
sizes ok: 3 file(s) measured against main
$ git checkout -B try lane-238; git merge --no-edit lane-237; python3 tools/dev_sizes.py --check --root . --base main --paths tools
raised: tools/lane_237.py file_lines 1 -> 2
raised: tools/lane_238.py file_lines 1 -> 2
sizes ok: 3 file(s) measured against main
```

The step's wall in `make push-check`, one 4-core container:

```text
                              before     after
a lane that changes Python    102 s      122 s
a lane that changes none      102 s      0.1 s
```

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| S1 | a line that the base has still raises | 1 failed, 30 passed |
| S2 | main is held against itself | 1 failed, 30 passed |
| S3 | any raise lifts every file | 1 failed, 30 passed |
| S4 | no raise is read | 2 failed, 29 passed |
| S5 | a growth is printed and passes | 6 failed, 25 passed |
| S6 | the base is this tree | 7 failed, 24 passed |
| S7 | a lane with no Python is measured | 1 failed, 30 passed |

### Deviation from the Required Fix

A raise names the file and not the size it may reach: two lanes that grow one file would each write a number that the merge makes wrong. The check prints both sizes.
What a file measured in the past is in `git log`, and no longer in a file.
