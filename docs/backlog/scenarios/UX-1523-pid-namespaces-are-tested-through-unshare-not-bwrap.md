# UX-1523: pid namespaces are tested through `unshare`, never through a real bwrap and buildbox sandbox

**Priority:** Medium | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** runner:bst-examples

**Guard:** `tests/unit/test_the_leak_example_refunds_only_the_dead_holder.py` (part A; part B's walk is UX-1510's)

## Motivation

`UX-1451`'s guard builds its namespaces with `unshare -p -f`; the audit's `(pid, inv, pidns)`
join and `/proc` NSpid scan have never run against the sandboxes BuildStream builds, where
partial `/proc` visibility is what Ruslan's review found mattered.

## Decomposition

surfaces: the `bst-examples` job; a guard on a captured ledger
guards: every wrapper row joins to its sandbox; no refund of a live holder
gap: none
track: bounded

## Required Fix

Under a real bst build with bwrap, kill one wrapper and leave another alive; the audit refunds
only the dead one.

## Out of Scope

None.

## Acceptance Test

The capture's final row balances and names one leak. Mutation: judge liveness by host
`kill(pid, 0)` (red).

## Decision

Architect, 2026-12-02. Split: A (CI, now) below; B extends UX-1510's walk with partial /proc faults (NSpid absent, /proc/<pid>/ns unreadable, hidden members), after UX-1510.

```text
Route:     a bst-examples step builds a new example under real bwrap whose recipe runs two wrapped `mold`s through a stub
           on PATH after the wrapper dir: one SIGKILLs its parent wrapper after acquiring, the other outlives 3 audit
           intervals and exits; a checker reads the ledger
Rejected:  unshare -p -f (the status quo); another container runtime; killing from the host
Files:     examples/12-jobserver-leak/ (new: project.conf, elements, stub mold, check_leak.py); .github/workflows/ci.yml;
           examples/README.md
Guard:     examples/12-jobserver-leak/check_leak.py - every wrapper row's pidns differs from the runner's (else vacuous),
           joins its sandbox by inv; exactly one leaked row, the killed key; none for the live holder; final balanced
Mutation:  _holder_is_gone judges by host kill(pid, 0)
Class:     product (R4)
Invariant: a refund is owned once and only by a dead holder
```

Note, 2026-12-02 (review): the Files above became `examples/18-jobserver-leak/` (`12-` is taken) with `project.conf`,
`elements/{leak,runtime,all}.bst`, `files/leak/{run.sh,stubbin/mold}`, `files/runtime/bin/.gitkeep`, `stage_applets.sh`,
`.gitignore`, `check_leak.py`, and the guard test file (the `**Guard:**` line).

Estimate A ~150 lines, B ~60, sonnet. A costs one bst-examples job (620-964s, median 816 s).

## Outcome

**The gap measured** (at `0be08bf14`; part A, the CI side - part B, partial /proc faults after UX-1510, is open):

```text
$ git grep -c "jobserver_ledger\|BST_TRACE_JOBSERVER_LEDGER\|check_leak" 0be08bf14 -- .github/workflows/ci.yml examples
0be08bf14:examples/11-serial-giant/graviton_arms.sh:2          (ci.yml: 0)
$ grep -n "RUNTIME_BINARIES=(" -A1 examples/stage_cpp_toolchain.sh
53:RUNTIME_BINARIES=(
54-  /usr/bin/env /usr/bin/sh /usr/bin/uname /usr/bin/sort /usr/bin/cat
```

No CI step read a ledger; the sysroot stages no `dd` or `readlink`, so a wrapper there would join nothing.

**The close measured.** `examples/18-jobserver-leak/`: `leak.bst` (`kind: autotools`, so the wrapper directory
leads PATH) runs `run.sh`: two wrapped `mold`s onto a stub - `live` sleeps `LEAK_LIVE_S` (6), `kill` SIGKILLs its
wrapper. `stage_applets.sh` stages dd, timeout, readlink and date with their libraries. The step captures under
`--jobserver 4`, runs `check_leak.py` on the ledger and invocation record; a notice under `always()` prints it.

The same `run.sh` and stub in `unshare -p -f`, the audit polling as the controller does:

```text
acquire pid 2  inv 20591 pidns pid:[4026532266] t=...642.58   release pid 2  t=...646.58  (held 4.0s)
acquire pid 26 inv 20591 pidns pid:[4026532266] t=...643.59   leaked  pid 26 t=...643.82  tokens 1
final: pool 3 vault 3 outstanding 0 refills {wrapper_audit: 1} balanced true
check_leak: wrapper rows 2 in pidns ['pid:[4026532266]'] (runner pid:[4026531836]); leaked [(26, 1)]; final balanced=True
```

With `_holder_is_gone` judging by the host: no `leaked` row, `outstanding 1`, the checker exits `UX-1523:
expected one leaked row for (26, ...), saw []`. The CI step with a fake `bga`: that ledger exit 0 and a `::notice`;
no wrapper rows exit 1 (`expected 2 wrapper acquire rows, saw 0`); no sidecar ledger exit 1 and `::warning no check line`.
The guard file 20 passed after review; 251 touching files at `-n 2`: 5779 passed, 110 skipped; lint, sizes, close clean.

**Review fix: the outcome no longer depends on the runner's cores.** The tracer's wrapper cap is the pool ceiling;
`--jobserver auto` made it the core count with seed `cores - 1`: on 4 cores live took 3 of 3, killed 0. The step
runs `--jobserver 4` (ceiling 4, seed 3) and `run.sh` exports `BST_TRACE_WRAPPER_CAP=1`. The real-namespace test
runs at 2, 4 and 16 cores from `resolve_jobserver_ceiling` on the step's own `--jobserver`; a test that patched its
own `_host_kill` passed whatever `pool.py` did and was removed. The file is MEDIUM (13.77 / 14.21s single-process).

**CI on PR #365 (round 182): no auditor ran.** The step failed `leaked []; final balanced=None`, the controller's
final row `"unknown": "a broker owns the audit: ..."`, `pool 0, vault 0, holders 1, outstanding 0`, no broker row.
`broker_owns_audit` was `element_kinds and (plan_path or element_deps)`, but a broker starts only with a ranking,
which without `--plan` needs `BGA_ADMISSION=1` (opt-in since `925c1a6f3`): every default `--jobserver` capture of a
graph with a dependency had no auditor. `run_traced_build` replayed (the example's graph, a dead namespaced holder):

```text
before: AUDITED unset, no proxy dir; no leaked row; final controller pool 1 vault 0 outstanding 1 "a broker owns the audit"
after:  AUDITED=1; leaked pid 30 tokens 1; final controller pool 3 vault 3 outstanding 0 balanced True
```

`Pool._open` now sets `broker_owns_audit` to whether it starts a broker. Not fixed, a second cause: the run began
3.5 s after 17-late-peak-giant's 4-way LTO build and the controller withdrew all 3 seed tokens before the sandbox
(`pool 0`; `idle_token_s 0.751` = 2+1 tokens over 0.25 s ticks): both wrappers acquired 0, so none is owed. Replayed
at PSI avg10 40 with the fix: no `leaked` row, final `pool 0 vault 0 holders 1 outstanding 0`, CI's own numbers.
"The bwrap shim was never reached" is separate: the invocation joined (`Sandboxes attributed: 1 of 1`).

**Mutations** (each reverted from a copy; the guard red, then 20 passed):

| mutation | red |
|---|---|
| `pool.py`: `_holder_is_gone` judges by host `kill(pid, 0)` | the real-namespace test at 2, 4, 16 cores: 3 failed, 17 passed (was 1 failed, 13 passed of 14 collected) |
| stub `mold kill` does not kill | the real-namespace test at 2, 4, 16 cores: 3 failed, 17 passed |
| `LIVE_INTERVALS = 0`; a refund after the live release accepted | `test_a_ledger_with_one_fact_wrong_fails[_holding_nothing_long]`; `...[_refunded_after_the_live_released]` |
| the runner's own pidns accepted; the `inv` join dropped | `test_a_pid_namespace_that_is_the_runners_own_is_vacuous`; `test_a_sandbox_the_capture_never_recorded_does_not_join` |
| `outstanding` ignored; `balanced` ignored | `...[_still_outstanding]`; `...[_unbalanced]` |
| `AUDIT_INTERVAL_S = 2.0` | `test_the_audit_interval_it_counts_in_is_the_pools` |
| the CI step's `check_leak.py` line dropped; the notice not under `always()` | `test_the_ci_step_stages_captures_and_checks_what_it_claims` (a line match); `test_the_ci_notice_prints_what_was_observed_and_warns_when_nothing_was` |
| round 182, CI 2: a failure prints no `details`; ticks uncounted; the final's fields dropped; `details` on a pass too | `test_a_failing_check_prints_each_non_tick_row_and_the_ticks_after_its_verdict` (three), `test_a_passing_check_prints_its_summary_alone`: 1 failed, 1 passed each (`-k check_prints`) |
| review: `run.sh` drops the `BST_TRACE_WRAPPER_CAP=1` pin (cap 4, pool 3) | the real-namespace test at 2, 4, 16: 3 failed, 17 passed |
| review: the CI step back to `--jobserver auto` | `test_the_ci_pool_seeds_both_holders_on_any_core_count[1]`, `[2]` and the real-namespace `[2]`: 3 failed, 17 passed |
| review: `BST_TRACE_WRAPPER_CAP=1` back on the CI capture line | `test_the_ci_step_stages_captures_and_checks_what_it_claims`: 1 failed, 19 passed |
| round 182: the base's tracer and `lifecycle.py` (CI's code) | `test_the_capture_audits_the_dead_holder_with_or_without_a_broker[]` (`-k`): 1 failed, 1 passed, `one auditor, never none` |
| round 182: `Pool._open` passes `broker_owns_audit: True` | the same `[]`: 1 failed, 21 passed |
| round 182: `Pool._open` passes `broker_owns_audit: False` (two auditors) | `...[1]`: 1 failed, 21 passed, `one auditor, never none` |
| verifier: `brokered = spec.plan is not None` (0 auditors, `--plan` with no kinds); `bool(spec.elements) and bool(spec.plan)` (2 auditors, kinds with plan `{}`) | `[plan-no-kinds]`, `[plan-missing-with-kinds]`: 1 failed, 3 passed each; `True` / `False` / `bool(spec.elements)`: 2 failed, 2 failed, green (equivalent: no elements without a ranking) |

**Deviation:** `examples/18-jobserver-leak/`, not `12-` (`12-junctioned` exists); `stage_applets.sh` added because the sysroot lacks `dd`, `readlink`, `timeout` and `date`; the capture pinned at `--jobserver 4` and `run.sh` pins the wrapper cap, both after review.
