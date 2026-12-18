# UX-1493: the verifier checks a row against its task file and attacks it last, at a weaker model than its writer

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1040`, `UX-1491` | **Found by:** the workflow review of 2026-12-01 (Ruslan's thread "Review agentic workflow review escapes") | **Serves:** every round with an implementer track | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_verifier_attacks_before_it_conforms.py`

## Motivation

`verifier.md`'s steps are the Acceptance Test, the touching selector,
`make lint`, `dev_sizes.py --check` and a diff read; "What input makes
this wrong?" is its last question, and "or say you could not find one"
answers it. Round 180's eight verifier runs held guards (unguarded
clauses, a proxy, surviving mutants) and passed every one of the 12
behaviour defects the owner's review found on #362. Two of its four
tracks were written by `opus` and read by `sonnet` and Haiku; round 179's
sonnet verifier ran at `medium` for six rows.

## Required Fix

1. A section before the gates: per state the diff takes and gives back,
   each of the breaker's seven fault classes gets a line - what ran, or
   "not applicable:" with a reason. A blank class is a finding.
2. An `opus` track in systems code is read by this brief at `model: opus`;
   the blind Haiku pass stays.
3. CLAUDE.md's pipeline says so.

## Out of Scope

Dropping the gate steps: `test_the_verifier_runs_dev_sizes_check` (round
140's hand-typed size row) and `test_the_briefs_select_the_way_the_hook_allows`
(`UX-1041`) hold them, so they stay and run second.

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_the_verifier_attacks_before_it_conforms.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: in `verifier.md` at `52e2c13b`, "What input makes this wrong?" is
the fifth of five report bullets and no fault class is named
(`grep -c "/dev/full" .claude/agents/verifier.md` printed 0).

Acceptance Test: 11 passed.

| mutation | reddened | count |
|---|---|---|
| the race class dropped | `test_each_fault_class_is_tried` | 1 failed |
| "A blank class is a finding" dropped | `test_a_skipped_class_needs_its_reason` | 1 failed |
| the opus launch sentence reworded away | `test_an_opus_track_in_systems_code_is_read_by_opus` | 1 failed |
| the breaker's `scale` renamed | `test_the_breaker_and_the_verifier_try_the_same_classes` | 1 failed |
| the attack section moved after the gates | `test_the_attack_comes_before_the_acceptance_test` | 1 failed |
| reverted | — | 11 passed |

Deviation: the review proposed dropping lint, sizes and the selector from
the brief; two guards hold them for measured reasons (Out of Scope), so
the attack moves first instead.
