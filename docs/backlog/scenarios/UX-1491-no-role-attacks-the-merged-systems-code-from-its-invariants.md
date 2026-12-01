# UX-1491: no role attacks the merged systems code from its invariants, so the owner's review does

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1039`, `UX-1040` | **Found by:** the workflow review of 2026-12-01 (Ruslan's thread "Review agentic workflow review escapes") | **Serves:** every round that touches the jobserver, the wrappers, the hook or the tracer | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_systems_code_gets_a_breaker.py`

## Motivation

Rounds 179 and 180 ran 10 verifier runs (sonnet and blind Haiku). The
owner's review of #359 and #362 then found 23 defects in four passes
(7+4, 7+5), each reproduced on real FIFOs and shells:

```text
race at a boundary 5 · injected I/O fault 4 · identity collides 4 · capacity edge 3
test proves the wrong thing 3 · scale 2 · mode not run 1 · double report 1
```

None was held by a verifier; every verifier hold was about a guard
(unguarded clauses, surviving mutants, `dev_sizes`). Each verifier reads
one row against its task file, the integrator reads budgets and seams,
the guard auditor reads tests: no role owns an invariant such as token
conservation on the merged head. Pass 2 on both PRs found defects in the
commits answering pass 1, which no agent read.

## Required Fix

1. A `breaker` reporter on `opus` at `high`: given the invariants, not the
   task files, it tries each fault class at each state transition and
   reports only what it reproduced.
2. `tools/dev_breaker_due.py --base <sha>` says when it is due: a diff
   touching `tools/jobserver/`, `tools/native_trace/` or
   `tools/bst_native_build_tracer.py`.
3. CLAUDE.md's pipeline runs it after the integrator, and again on every
   commit that answers a review finding.

## Out of Scope

Running it on rounds 179-180 retroactively; the invariant line in the
architect's Decision (`UX-1492`); the verifier's brief (`UX-1493`).

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_systems_code_gets_a_breaker.py tests/unit/test_the_agent_configuration_holds.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: the class counts in the Motivation, read from the 23 root inline
comments of `gh api repos/rmorozov/buildstream-graph-analysis/pulls/{359,362}/comments`
against `docs/audits/round-179.md` and round 180's ledger rows, 2026-12-01.

Close:

```text
$ python3 tools/dev_breaker_due.py --base 315cccada --head 52e2c13b      # round 179's range
due: tools/jobserver/ledger.py, tools/jobserver/pool.py, tools/native_trace/wrappers/_common.sh   rc=1
$ python3 tools/dev_breaker_due.py --base origin/main                      # this branch before the commit
not due   rc=0
```

Acceptance Test: 195 passed (the two files).

| mutation | reddened | count |
|---|---|---|
| `tools/native_trace/` dropped from `SYSTEMS` | `test_a_systems_path_makes_it_due` (wrappers, hook) | 2 failed |
| `model: opus` -> `sonnet` | `test_it_runs_on_opus_at_high_and_cannot_edit` | 1 failed |
| `Edit` added to its tools | same, and `test_a_reporting_agent_cannot_edit_the_tree` | 2 failed |
| "a failed write" class renamed | `test_the_brief_names_each_fault_class` | 1 failed |
| "Reproduce before you report" dropped | `test_it_reproduces_before_it_reports_and_reads_invariants_not_rows` | 1 failed |
| renamed `attacker` in its frontmatter | `test_the_name_matches_the_filename` | 1 failed |
| reverted | — | 195 passed |

Deviation: the cost is unmeasured until a round runs it; the ledger row of
its first run is the reading.
