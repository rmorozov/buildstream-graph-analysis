# UX-1523: pid namespaces are tested through `unshare`, never through a real bwrap and buildbox sandbox

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** runner:bst-examples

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

Estimate A ~150 lines, B ~60, sonnet. A costs one bst-examples job (620-964s, median 816 s).

## Outcome

Part A only (CI side); part B (partial /proc faults, after UX-1510) is open.

**The gap measured** (at `0be08bf14`):

```text
$ git grep -c "jobserver_ledger\|BST_TRACE_JOBSERVER_LEDGER\|check_leak" 0be08bf14 -- .github/workflows/ci.yml examples
0be08bf14:examples/11-serial-giant/graviton_arms.sh:2          (ci.yml: 0)
$ grep -n "RUNTIME_BINARIES=(" -A1 examples/stage_cpp_toolchain.sh
53:RUNTIME_BINARIES=(
54-  /usr/bin/env /usr/bin/sh /usr/bin/uname /usr/bin/sort /usr/bin/cat
```

No CI step read a jobserver ledger, and the sysroot every example builds in stages no `dd` or `readlink`:
a wrapper there takes no token and records no pid namespace, so an example built on it would have joined nothing.

**The close measured.** `examples/18-jobserver-leak/` (not `12-`: `12-junctioned` is taken): `leak.bst`
(`kind: autotools`, so MAKEFLAGS joins and the wrapper directory leads PATH) runs `run.sh`, which starts
two `mold`s through the shipped wrapper onto a stub on PATH after it - `live` sleeps `LEAK_LIVE_S` (6),
`kill` SIGKILLs `$PPID`, the wrapper that holds its token. `stage_applets.sh` stages dd, timeout, readlink
and date with their libraries (chroot-checked: `dd (coreutils) 9.4`). The `bst-examples` step captures it
under `--jobserver auto` with `BST_TRACE_WRAPPER_CAP=1`, runs `check_leak.py` on the ledger and the
invocation record, and a `::notice` step under `always()` prints what the check observed.

The same `run.sh` and stub in `unshare -p -f`, the audit polling as the controller does:

```text
acquire pid 2  inv 20591 pidns pid:[4026532266] t=...642.58   release pid 2  t=...646.58  (held 4.0s)
acquire pid 26 inv 20591 pidns pid:[4026532266] t=...643.59   leaked  pid 26 t=...643.82  tokens 1
final: pool 3 vault 3 outstanding 0 refills {wrapper_audit: 1} balanced true
check_leak: wrapper rows 2 in pidns ['pid:[4026532266]'] (runner pid:[4026531836]); leaked [(26, 1)]; final balanced=True
```

With `_holder_is_gone` judging by the host: no `leaked` row, `outstanding 1`, the checker exits `UX-1523:
expected one leaked row for (26, ...), saw []`. The CI step run with a fake `bga` and that ledger:

```text
good ledger        exit=0   ::notice ... wrapper rows 2 ... leaked [(26, 1)]; final balanced=True
no wrapper rows    exit=1   UX-1523: expected 2 wrapper acquire rows, saw 0   (and the notice carries it)
no sidecar ledger  exit=1   cp: cannot stat '...plane2.json.jobserver_ledger.jsonl'; notice: ::warning no check line
```

`python3 -m pytest tests/unit/test_the_leak_example_refunds_only_the_dead_holder.py` 14 passed; the 251
files `dev_touching.py --base 0be08bf14` selects, at `-n 2`: 5779 passed, 110 skipped; `make lint`,
`dev_sizes.py --check`, `dev_close_task.py --check` clean. Only CI can say the real bwrap run behaves as the
`unshare` one: that the staged GNU applets run under busybox `sh`, and that the audit's `/proc` scan sees the
sandbox's namespace.

**Mutations** (each reverted from a copy; the guard red, then 14 passed):

| mutation | red |
|---|---|
| `pool.py`: `_holder_is_gone` judges by host `kill(pid, 0)` | the real-namespace test: 1 failed, 12 passed |
| stub `mold kill` does not kill | the real-namespace test: 1 failed, 12 passed |
| `LIVE_INTERVALS = 0` | `test_a_ledger_with_one_fact_wrong_fails[_holding_nothing_long]` |
| the runner's own pidns accepted | `test_a_pid_namespace_that_is_the_runners_own_is_vacuous` |
| the `inv` join dropped | `test_a_sandbox_the_capture_never_recorded_does_not_join` |
| a refund after the live release accepted | `...[_refunded_after_the_live_released]` |
| `outstanding` ignored | `...[_still_outstanding]` |
| `balanced` ignored | `...[_unbalanced]` |
| `AUDIT_INTERVAL_S = 2.0` | `test_the_audit_interval_it_counts_in_is_the_pools` |
| the CI step's `check_leak.py` line dropped | `test_the_ci_step_stages_captures_and_checks_what_it_claims` (first run green on a substring test; now a line match) |
| the notice not under `always()` | `test_the_ci_notice_prints_what_was_observed_and_warns_when_nothing_was` |

**Deviation:** (the orchestrator's)
