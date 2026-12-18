# UX-2197: a new flag derives `patch`, because the release state records no flags

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, "let's also prepare 0.8.0 cut as well" (2026-12-16), after #423's `--bst-patch` | **Serves:** R8 | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** test_a_release_records_a_contract_state.py

## Motivation

The release guide's table calls a new flag `extending`, but `derive()` reads only `contracts` and `commands`. #423 added
`bga capture run --bst-patch` after 0.7.2's cut, and the tree's state equals 0.7.2's, so a 0.8.0 row derives `patch`
and `test_the_increment_matches_the_kind` refuses it.

## Required Fix

A state records `flags`: every long option of `bga`'s own parser as `command/--flag`, plus `capture/run/<flag>` for
`CAPTURE_RUN_BGA_FLAGS`. `derive()` reads a removed flag as `breaking` and a new one as `extending`, only between two
rows that both record flags, so every row before 0.7.2 keeps its digest. 0.7.2's row records its flags as they stood at
its cut commit `b0641c456`.

## Out of Scope

The flags of the tool-alias commands (`snapshot`, `capture`'s tracer, `jobserver`): their parsers live under
`tools/`, outside `bga`'s parser.

## Acceptance Test

A synthetic new flag derives `extending` and a removed one `breaking`; the newest row's flags must equal the tree's
(container).

## Outcome (round 223, 2026-12-16)

**Gap measured.** On `bb15f7c85` (main `2346e988` merged in): `derive(0.7.2, tree)` = `patch`; the flag set at
`b0641c456` against the tree's, both read by the new `_flags()` in a detached worktree: 144 at the cut, 145 now,
`added ['capture/run/--bst-patch']`, `gone []`.

**Close measured.** `state_digest` adds `flags` only when a row records it; 0.7.2's block gains its 144 flags. The
newest-row clause reds on the tree's `--bst-patch` until the 0.8.0 row records it (`UX-2198`).

| mutation | guard | result |
|---|---|---|
| drop `or new_flags` from `derive` | `test_a_new_flag_is_extending` | 1 failed |
| drop `or gone_flags` from `derive` | `test_a_removed_flag_is_breaking` | 1 failed |
| `_tree_state` reads no parser flags, on the 0.8.0 cut | `test_the_recorded_state_is_the_real_one_for_the_newest_release` | 1 failed |
