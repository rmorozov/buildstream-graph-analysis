# UX-1403: one run's report does not contradict itself

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R1, R8 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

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
