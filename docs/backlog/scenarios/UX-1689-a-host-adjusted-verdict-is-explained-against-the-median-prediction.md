# UX-1689: a host-adjusted verdict is explained against the median prediction, not the raw deltas

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1579 | **Found by:** Codex on PR 384 (integrated chain), 2026-12-05 | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_cross_host_verdict_reads_against_the_median_ratio.py

## Motivation

UX-1579 reads the total against `median ratio x baseline` across hosts, so the shown verdict can reverse the raw one. `verdict_provenance()` kept explaining it with the raw deltas: on the UX-1579 fixture (five elements at x0.88, one unchanged, hosts differ) the verdict is REGRESSED and `Why:` says "No element present in both runs grew, so what moved is in the elements this change added or removed", though both runs hold the same six elements, and it omits the median ratio that decided it.

## Decomposition

Surface: `_verdict_rule` and `verdict_provenance` in `bga/compare.py`. Input classes: host-adjusted regressed; host-adjusted improved; same host.

## Required Fix

When the shown improved/regressed verdict was read across hosts against a median ratio, the rule sentence names the median ratio, the predicted total and the gap, and names as culprits the elements in both runs on the verdict's side of the median ratio, ranked by seconds beyond the prediction; the evidence cites `element_deltas.median_ratio` and the culprits' `residual_us`. The added/removed sentence appears only when elements were added or removed. The same-host path is unchanged.

## Out of Scope

The `--fail-on-*` gates (they keep the raw direction); the verdict itself; the viewer.

## Acceptance Test

The UX-1579 fixture reads "median element ratio x0.880 ... predicts 21.12s ... e0.bst (+0.48s)" with no "added or removed"; the guard ranks culprits by seconds; the same-host sentence is the old one; a mutation back to the raw explanation reddens it.

## Outcome

Gap measured (`python3 -m bga.cli compare base cand` on the UX-1579 fixture: five elements at x0.88, `e0.bst` unchanged, hosts differ):

```text
Verdict: REGRESSED
  the hosts differ; total x0.900, median element x0.880 - 0.48s slower than the median predicts
  Why: The candidate is -10.0% against baseline run fixture-project, which is outside the fixed 1% band around the baseline (no baseline set was supplied, so no measured band was derived) - so regressed. No element present in both runs grew, so what moved is in the elements this change added or removed.
```

Close measured (same command, after):

```text
Verdict: REGRESSED
  the hosts differ; total x0.900, median element x0.880 - 0.48s slower than the median predicts
  Why: The candidate is -10.0% against baseline run fixture-project, but the hosts differ, so the total is read against the median element ratio x0.880, which predicts 21.12s from the baseline's 24.00s; the candidate's 21.60s is 0.48s slower than that - so regressed. 1 element present in both runs ran slower than that ratio predicts; largest by excess: e0.bst (+0.48s).
```

The evidence cites `element_deltas.median_ratio` and `element_deltas.rows[element_uid=e0.bst].residual_us` in place of `counts.grew`; an improved verdict names the elements faster than the prediction; the same-host sentence is unchanged.

Mutation:

| mutation | reddened | count |
|---|---|---|
| `_host_adjusted` returns `None` (the raw explanation again) | the regressed explanation; the culprit ranking; the improved explanation | 3 failed, 10 passed |

Reverted: 13 passed.
