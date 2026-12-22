# UX-2690: one runner runs the whole suite on every pull request

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_sharded_suite_runs_every_file_once.py`

## Motivation

The 73 green pull-request runs of `ci.yml` from 2026-12-11 to 12-22 took a 42.6 min median (jobs API). Since `UX-2412`
the critical path is one job, medians over 12 to 17 green runs from 2026-12-21:

| job | min |
|---|---|
| `test (3.12)` | 34.3: suite 31.3, `Lint` 1.6, and `make test` lints a second time |
| `bst-examples` | 15.4 |
| `new-tests` | 14.9 |
| `bst-tests`, each image | 5.0 to 5.6 |

`tests/ci_reference.json` sums to 7,401 file-seconds over 1,160 files. Five make-relay files hold 2,307 of them.

## Decomposition

surfaces: `tools/dev_shard.py` (new), `tests/conftest.py`, `Makefile`, `.github/workflows/ci.yml`
inputs: a file CI has not measured; an absent record; a record that moves mid-run; a red, cancelled or missing share
gap: a share that silently lost a file would be a green over a hole
track: judgement

## Required Fix

On a pull request four runners each run one share. The plan is a partition derived from the tree and one pinned record
commit; the shares' reports merge into one only when all four carry the same plan. Lint is its own job.

## Out of Scope

The push matrix; the five files' own cost; `bst-examples` (UX-2696).

## Acceptance Test

A pull-request run's shares hold every test case the single run held, once. Its wall is pasted against the median above.
A missing share, a repeated one, and two plans each red the merge.

## Outcome (round 252, 2026-12-22) — 🟢 Done

**Premise:** held. The median was 42.6 min, 34.3 of it in one job.

### After

Run 51150878654 on #457 at `51cf0a927`, green, from its first job's start to `gate`'s end: **15 min 22 s**.

```text
suite (1..4)        449.83s  660.44s  464.04s  546.86s   21,911 passed, 250 skipped
dev_shard           4 shards, 22161 cases
unsharded collect   22161 cases, the same commit
test (3.12)         110 s    merges the reports, then the root cells and the timing gates
```

Shares level on the ledger's seconds (1,844 each) still end 3.5 min apart: one long file holds its worker to the end.

### Mutations verified red and reverted (14)

| # | mutation | reddened |
|---|---|---|
| S1 | a file left out of the plan | 1 clause |
| S2 | shares by count, not cost | 1; survived until the costs in the test were skewed |
| S3, S4 | a missing share, two plans | 1 each |
| S5 | the hook collects everything | 1 |
| S6, AA | a shard plans without the record; an empty record sha | 1 each |
| S7, S8 | `test` over a red suite; five shares merged as four | 1 each |
| A2 | a file with no case is green | 1 |
| A3, A4 | the merge drops the census; a shard carries none | 2, 1 |
| A5, A6 | the shard stamps no skips; stamps them after the file is written | 1 each |

The first CI run redded at the merge: `dev_shard.py` as a process of its own could not import `tools`, which every test
called inside pytest could. `test_the_merge_runs_as_the_workflow_runs_it` starts the process.

### Deviation from the Required Fix

Two checks the advisor's review added: the census is held to the suite's sum, where each shard alone let up to 24 new
skips by, and a test file with no case in any report is named.
