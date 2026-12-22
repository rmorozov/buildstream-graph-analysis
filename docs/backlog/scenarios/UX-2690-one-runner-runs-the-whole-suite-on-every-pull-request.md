# UX-2690: one runner runs the whole suite on every pull request

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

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
