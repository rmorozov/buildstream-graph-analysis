# UX-1523: pid namespaces are tested through `unshare`, never through a real bwrap and buildbox sandbox

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** runner:bst-examples

**Guard:** `tests/unit/test_the_leak_example_refunds_only_the_dead_holder.py` (part A), `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py` (part B)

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

**Part A, the gap measured** (at `0be08bf14`): no CI step read a ledger; the sysroot staged no `dd` or `readlink`.

```text
$ git grep -c "jobserver_ledger\|BST_TRACE_JOBSERVER_LEDGER\|check_leak" 0be08bf14 -- .github/workflows/ci.yml examples
0be08bf14:examples/11-serial-giant/graviton_arms.sh:2          (ci.yml: 0)
```

**Part A, the close measured.** `examples/18-jobserver-leak/`: `leak.bst` (`kind: autotools`, the wrapper directory
leads PATH) runs two wrapped `mold`s onto a stub - `live` sleeps 6 s, `kill` SIGKILLs its wrapper; `stage_applets.sh`
stages dd, timeout, readlink and date. The step captures at `--jobserver 4` (`run.sh` pins `BST_TRACE_WRAPPER_CAP=1`:
the outcome no longer depends on the runner's cores) and runs `check_leak.py`; a notice under `always()` prints it.
The same `run.sh` in `unshare -p -f`, the audit polling as the controller does:

```text
acquire pid 26 inv 20591 pidns pid:[4026532266]   leaked pid 26 tokens 1   release pid 2 (held 4.0s)
final: pool 3 vault 3 outstanding 0 refills {wrapper_audit: 1} balanced true
check_leak: wrapper rows 2 in pidns ['pid:[4026532266]'] (runner pid:[4026531836]); leaked [(26, 1)]; final balanced=True
```

CI on PR #365, reading 1: `leaked []`, no auditor - `broker_owns_audit` assumed a broker wherever kinds existed, but
one starts only with a ranking; `Pool._open` now sets it to whether it starts one (replayed: `leaked pid 30 tokens 1`,
balanced). Reading 2 (PSI avg10 4.65, the step now waits for < 5): `leaked []; balanced=True` - the killed holder
took no token (replayed on CI's timeline: 0 tokens gives exactly CI's final). No product bug: the check names it
(`acquired no token`) and a failure prints the ledger's rows and ticks by reason. Guard file 20 passed; 251 touching
files at `-n 2`: 5779 passed, 110 skipped.

**Part B, the gap measured** (at `25727897d`). The walk's `_pid_namespace_members` was a stub, so `_nspid` and
`_scan_one` never ran; on a virtual /proc the scan reads (status, `ns` link, uid, listing), faults `nspid` (no NSpid
line), `EIO`, `EACCES` and `hidden`:

```text
$ python3 -m tests.jobserver_harness 0 3000        # the stub: 2 red (2211, 2573: a broker final row names 0 of a 3/5)
49 red of 3000
6 Violation: _audit_wrapper_leaks refunded (6, '3005', 'pid:[4026532003]') in c.bst: a live holder
$ pytest -n 1 tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k 1523
FAILED ...[audit-status-nspid]  FAILED ...[broker-status-nspid]       2 failed, 5 passed
```

`_scan_one` read a status with no NSpid (`KeyError`) as no member, so a sandbox whose pid 1 was seen proved the
holder dead: all 49 are that refund of a live holder.

**Part B, the close measured.** `_scan_one`: a status without NSpid vouches for no namespace (`(ns or "*", None)`),
as an unreadable one did. The harness serves `/proc` itself and checks that no live sandbox holder is refunded;
`_nspid`'s open, `_scan_one`'s readlink and the scan's listdir moved from named to paused, interleaved and faulted.

```text
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
$ pytest -n 1 tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
81 passed in 7.65s
```

127 touching files at `-n 1`: 4105 passed, 4 skipped, 1 failed - `test_359_398_...` drove the stub's `members` fault;
ported to `scan_to(..., "EIO")` on the holder's status, red under the first B mutation, green with it reverted.

A hidden live holder - non-dumpable, so its `/proc/<pid>` is root's and the uid filter skips it - is still refunded
while its sandbox's pid 1 is seen: pinned as `test_1523_a_live_holder_the_scan_cannot_see_is_refunded` (expects the
Violation), to be filed. The walk's `hidden` fault hides only a sandbox's pid 1 (setuid bwrap): no false death.

**Mutations** (each reverted from a copy; the guard red, then green):

| mutation | red |
|---|---|
| A: `_holder_is_gone` judges by host `kill(pid, 0)`; the stub `mold kill` does not kill; `run.sh` drops the cap pin | the real-namespace test at 2, 4, 16 cores: 3 failed, 17 passed each |
| A: `LIVE_INTERVALS = 0`; the runner's own pidns accepted; the `inv` join dropped; `outstanding`/`balanced` ignored; `AUDIT_INTERVAL_S = 2.0` | `test_a_ledger_with_one_fact_wrong_fails[...]`, `..._is_vacuous`, `..._does_not_join`, `test_the_audit_interval_...`: each red |
| A: the CI step's `check_leak.py` line dropped; the notice not under `always()`; `--jobserver auto`; the cap pin on the CI line | `test_the_ci_step_...`, `test_the_ci_notice_...`, `..._on_any_core_count[1]`/`[2]`: each red |
| A: `details` dropped or on a pass; the `acquired no token` branch `if False:` | `-k check_prints`: 1 failed, 1 passed each; `..._no_leak_set_up`: 1 failed, 9 passed |
| A: `Pool._open` passes `broker_owns_audit` `True` / `False`; the base's tracer | `..._with_or_without_a_broker[]`/`[1]`: 1 failed each, `one auditor, never none` |
| A, verifier: `brokered = spec.plan is not None`; `bool(spec.elements) and bool(spec.plan)` | `[plan-no-kinds]`, `[plan-missing-with-kinds]`: 1 failed, 3 passed each |
| B: `_holder_is_gone` drops `if pidns in unknown or "*" in unknown: return False` (a partial inventory proves death) | 11 failed, 70 passed (six `[*-status-*]`/`[*-readlink-*]`, walk seeds 2, 6, 7); sweep 220 red of 3000 |
| B: `_scan_one` reads `KeyError` as no member again (a missing NSpid reads as gone) | 6 failed, 75 passed (`[audit-status-nspid]`, `[broker-status-nspid]`, seeds 6, 7); sweep 49 red |
| B: that, and the harness's live-holder check dropped | 6 failed; sweep 44 red (the check alone sees 5 seeds) |
| B: the harness's status ignores the `nspid` fault | 2 failed, 79 passed (`[*-status-nspid]`) |
| B: the harness's stat ignores `root_owned` | `test_1523_a_live_holder_the_scan_cannot_see_is_refunded`: 1 failed, 80 passed |

**Deviation:** A: `examples/18-` (`12-` taken), `stage_applets.sh` added, the capture pinned at `--jobserver 4`. B: a
product fix in `pool.py` (the defect the walk found); the hidden-holder defect pinned, not fixed; the new sites move
the walk's draws, so the stub's 2 red seeds (the host-wrapper class) no longer reproduce on this sweep.
