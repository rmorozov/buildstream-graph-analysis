# UX-3622: a new element taken from a cache is read as built in no time

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-3621 | **Found by:** round 315, 2026-12-25, beside a review's finds | **Serves:** R4 | **Topic:** analysis | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_new_element_from_a_cache_is_named.py`

## Motivation

`UX-3621` sets aside an element that one run reused and the other built. One that only one run has was not built by the other, so nothing says what
building it takes. The toy pair of `test_reused_elements_are_not_a_speedup.py`, 180 s, with one element added:

```text
new.bst built, 90 s        180 s to 270 s, gate exit 4
new.bst reused, 1 s        180 s to 181 s, gate exit 0, "only the candidate built new.bst", "1.0 s of work added"
```

With a shared cache another build has often stored it before the review build runs, so the gate judges the change by a lookup.

## Decomposition

surfaces: `bga/reused.py` `block`, `bga/compare.py` `compute_marginal_efficiency`, the text report, the CI comment, the gates' stderr
inputs: an element only in the candidate and one only in the baseline, reused whole or in part; beside elements set aside and alone
gap: the time is unknown and has no bound, so neither the range nor the marginal gate can take it in
track: judgement — whether a gate passes and says so, or refuses

## Required Fix

A comparison names the elements that only one run has and that it reused, says that their build time is in no total, and no gate calls such a
pair a pass without saying so.

## Out of Scope

Estimating the time from an older run of the store.

## Acceptance Test

The pair above: the text, the CI comment and the gate each name `new.bst`, and `--format json` lists it. Mutation: the element left out of the list (red).

## Outcome (round 333, 2026-12-26) — 🟢 Done

**Premise:** held, on the pair above at `e9fc7c600` with PRs 556, 559 and 560 merged.

**The gap, measured**, `bga compare base cand --allow-mismatch --fail-on-regression`:

```text
new.bst built, 90 s    exit 4   Regression gate FAILED: ... (verdict: different work)
new.bst reused, 1 s    exit 0   stderr empty, "NO SIGNIFICANT CHANGE (total duration +1.00s, +0.6%)"
```

**The close**, the same two:

```text
new.bst built, 90 s    exit 4   the same line
new.bst reused, 1 s    exit 0   1 gate passed (regression), but the candidate took stored output for 1 element that the baseline did not build, so its build time is in no total: new.bst.
```

- `compare/v2` has `reused_alone`: `elements` and `partly`, each uid with the run that has it, and their time in each run. One that the candidate's graph still has, and did not need to
  build, is left out: a verifier found that it listed them, and an incremental review build has many. `reused` is
  unchanged, so nothing that reads the range moves.
- The report, the CI comment and the page name them beside the totals. The gates that passed say it once on stderr, and each `pass` row of the comment has
  `not judged: the build time of new.bst`. A failed regression names them too.
- **No exit code moved.** Of three answers on a card (pass and say so, fail with a code of its own, pass with a flag that fails) the owner chose the first on 2026-12-26.

No verdict, gate or presence moved, by `docs/audits/data/round-329/old_and_new.py` (`answer <checkout> 150 OUT`, then `differ`) over 150 random
pairs, the tree before against this one: 0 differ in each of the seven fields.

### Mutations verified red and reverted (14)

| mutation | failed |
|---|---|
| the element left out of the list; an element both runs timed put in it; one the candidate did not need | 1; 1; 1 |
| the passed gates silent; the failed regression silent; the comment's rows silent; its failed rows not | 1; 1; 1; 1 |
| an element answered in part left out of the rows; of the page; a gate that did not run called passed | 1; 1; 1 |
| the page silent; the line beside the totals gone | 1; 1 |
| a standard error with no room turns a passed gate's 0 into 1, or into 120 at the interpreter's exit | 1; 1 |

### Deviation from the Required Fix

The efficiency gates read each run's own occupancy, so a new element taken from a cache leaves them applied; they pass with the same sentence.
