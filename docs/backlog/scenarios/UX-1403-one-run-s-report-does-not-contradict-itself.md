# UX-1403: one run's report does not contradict itself

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R1, R8 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_one_report_does_not_contradict_itself.py`

## Motivation

Three readings, bga 0.6.3: on `dd4b4ece-incremental-b4j4-41294887387` Key Findings calls openssl "worth nothing to fix today" and
also "step 2, 25.8 min, pays off after the step before"; on `783dba2b-cold-b4j4-45353008659` it says "Start with gcc-base" while
Next says "bootstrap/gcc.bst is the first thing to fix"; `compare` of two runs both printed "1.00 (high)" says "at least one run's
confidence is below the 'high' band".

## Decomposition

Surfaces: `bga/findings.py` (off-path and joint-saving findings), `bga/cli.py` Next, `bga/compare.py` caveat. Three classes, one each.

## Required Fix

An element the joint order names is not listed as worth nothing; Next's first fix is the joint order's first; the caveat reads the
same band the printed confidence does.

## Out of Scope

Wording beyond the three lines.

## Acceptance Test

The three readings above no longer disagree; one synthetic guard per class, each reddened by its mutation.

## Decision

```text
Route:     (1) findings.py (~1865) latent-heavies drops the elements the joint-saving finding names; (2) `_top_actions`
           (findings.py:2852) leads with joint['elements'][0] when a joint-saving finding exists, so Next (3108), the
           decision panel and the CI comment agree; (3) `_compare_results` records `low_confidence_reasons` from
           {baseline_confidence, candidate_confidence, cross_host, build_class} (compare.py 1059, 1151, 1175) and one
           `low_confidence_sentence()` words the caveat for text.py:1933, ci_comment.py:472, cli.py:1609
Rejected:  rewording only (two verdicts stay); pruning the latent_heavies signal (a published analyze/v7 population);
           patching Next alone (headline and viewer stay on gcc.bst); uncapping cross-host confidence (moves R4's gate)
Files:     bga/findings.py, bga/compare.py, bga/report/text.py, bga/report/ci_comment.py, bga/cli.py, bga/schemas.py
           (compare/v2 `low_confidence_reasons` additive), tests/unit/test_one_report_does_not_contradict_itself.py
Guard:     that file, one class per reading; golden mixed_task_kinds already has joint first = top_actions[0]
Mutation:  remove the latent filter; restore path order for the first action; map every reason to the confidence
           sentence - each reddens only its class
Class:     product
Split:     track A findings.py (1-2) parallel with everything; track B (3) after UX-1400 track B (shared compare fields)
Question:  none
```

## Outcome

**The gap measured** (`bga analyze`, main checkout before the change):

```text
dd4b4ece: openssl in 'worth nothing to fix today' (line 35) and 'step 2, 25.8 min' (line 26)
783dba2b: 'Start with components/_private/gcc-base.bst' (20) vs 'bootstrap/gcc.bst is the first thing to fix' (211)
compare of two runs printed 1.00 (high): 'at least one run's confidence is below the high band'
```

**The close measured** (same command, this branch):

```text
dd4b4ece: openssl only in the joint order; cmake-stage1 first in Start with and in Next
783dba2b: 'Start with gcc-base' and 'gcc-base is the first thing to fix, worth 37.6 min'
compare, both 1.0, hosts differ: low_confidence_reasons ['cross_host'] -> 'the two runs were measured on different hosts'
```

Golden `mixed_task_kinds` refreshed: its one latent heavy (extra.bst) is in the joint order, so the finding is gone.

**Mutations** (`pytest tests/unit/test_one_report_does_not_contradict_itself.py`, 17 tests; each reverted from a copy):

| Mutation | Reddened |
| --- | --- |
| latent filter removed | 2 failed (class 1) |
| latent filter ignores the `joint_saving_us`/total gate | 1 failed (joint not published, latent stays whole) |
| first action back to path order | 2 failed (class 2) |
| lead action skipped (`if False`) | 3 failed, capacity-bound included |
| every reason mapped to the confidence sentence | 3 failed (class 3) |
| `build_class` reason not recorded | 1 failed |
| baseline label says candidate | 2 failed |
| multi-reason join drops a clause | 1 failed |
| no-reason fallback disabled | 1 failed |
| `Confidence gate FAILED` message at the old wording | 1 failed |
| fail-open warning at the old wording | 1 failed |
| clean | 17 passed |

**Deviation:** surfaces beyond the Decision's Files: `bga/report/_shared.py` (the sentence lives there, `compare.py` imports `report.text`
so it could not live in compare.py), two refreshed goldens (`mixed_task_kinds`, `with_timeline`: their only latent heavy is in the
joint order, so the finding is gone), the README report length (107 to 104 lines), `docs/guides/json-contracts.md` (655 keys),
`docs/design/architecture.md` (compare/v2 row, Verification Log), `docs/guides/cli.md` (three low-confidence definitions) and the
`test_the_loop_stays_fast.py` ceiling (p90 73, max 224). Two touching tests are red and not this task's: `docs/audits/mutation.md`
missing, and three capture flags absent from cli.md.
