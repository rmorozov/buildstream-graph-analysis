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
$ grep -n "RUNTIME_BINARIES=(" -A1 examples/stage_cpp_toolchain.sh
53:RUNTIME_BINARIES=(
54-  /usr/bin/env /usr/bin/sh /usr/bin/uname /usr/bin/sort /usr/bin/cat
```

**Part A, the close measured.** `examples/18-jobserver-leak/`: `leak.bst` (`kind: autotools`, the wrapper directory
leads PATH) runs two wrapped `mold`s onto a stub - `live` sleeps 6 s, `kill` SIGKILLs its wrapper; `stage_applets.sh`
stages dd, timeout, readlink and date. The step captures, runs `check_leak.py`, and a notice under `always()` prints
it. The same `run.sh` in `unshare -p -f`, the audit polling as the controller does:

```text
acquire pid 26 inv 20591 pidns pid:[4026532266]   leaked pid 26 tokens 1   release pid 2 (held 4.0s)
final: pool 3 vault 3 outstanding 0 refills {wrapper_audit: 1} balanced true
check_leak: wrapper rows 2 in pidns ['pid:[4026532266]'] (runner pid:[4026531836]); leaked [(26, 1)]; final balanced=True
```

With `_holder_is_gone` judging by the host: no `leaked` row, `outstanding 1`, `expected one leaked row ..., saw []`.
Review: `--jobserver auto` capped the wrapper at the cores (4 cores: live took 3 of 3, killed 0); the step runs
`--jobserver 4` and `run.sh` pins `BST_TRACE_WRAPPER_CAP=1`. A test patching its own `_host_kill` was removed. MEDIUM
(13.77 / 14.21 s). CI on PR #365, reading 1: `leaked []`, no auditor - a broker starts only with a ranking, so
`Pool._open` now sets `broker_owns_audit` to whether it starts one (replayed: `leaked pid 30 tokens 1`, balanced); its
pool was withdrawn under the previous example's PSI (`idle_token_s 0.751`), so the step waits for avg10 < 5. Reading 2
(avg10 4.65): `leaked []; balanced=True`. Replayed on CI's timeline: killed holder 1 token - `leaked [(30, 1)]` t+6.88
after the live release t+6.20 (a namespace the audit cannot inventory is refunded only at its sandbox's exit); 0
tokens - CI's final exactly. The setup failed, not the product: the check names it (`acquired no token`) and prints
the rows and ticks by reason. Guard file 20 passed; 251 touching files at `-n 2`: 5779 passed, 110 skipped.

**Part B, the gap measured** (at `25727897d`): the walk stubbed `_pid_namespace_members`, so `_nspid` and `_scan_one`
never ran. On a virtual /proc (listing, uid, `ns` link, status; faults `nspid`, `EIO`, `EACCES`), `_scan_one` read a
status without NSpid as no member, so pid 1, seen, proved a live holder dead - all 49:

```text
$ python3 -m tests.jobserver_harness 0 3000        # the stub: 2 red (2211, 2573: a broker final row names 0 of a 3/5)
49 red of 3000
6 Violation: _audit_wrapper_leaks refunded (6, '3005', 'pid:[4026532003]') in c.bst: a live holder
```

**Part B, the close measured.** A status without NSpid vouches for nothing (`(ns or "*", None)`); such a holder waits
for its sandbox's exit - a leak, never a mint. The harness models (measured on 6.18): a non-dumpable process keeps its
dir's uid, its `ns` link EACCES (status stays 0444), so the scan reads `*` (`nondumpable`, bwrap's pid 1); a sandbox of
another euid (`foreign`: no member in sight); a killed sandbox client `State: Z` until reaped; `NSpid` of three fields
(`nested`). No live sandbox holder may be refunded, and none read `Z` may be judged alive. `_nspid`'s open,
`_scan_one`'s readlink and the scan's listdir are paused, interleaved and faulted. `test_359_398` ported to `scan_to`.
A live holder of an euid not the pool's is skipped by the uid filter and refunded while pid 1 is seen: pinned in
`test_1523_a_live_holder_of_another_euid_is_refunded` (expects the Violation), to be filed.

```text
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
$ pytest -n 1 tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py tests/unit/test_each_review_reproduction_replays_under_the_harness.py
109 passed in 11.00s
```

**Mutations** (each reverted from a copy; red, then green):

| mutation | red |
|---|---|
| A: host `kill(pid, 0)`; stub `mold kill` does not kill; `run.sh` drops the cap pin; CI back to `--jobserver auto` | real-namespace test at 2, 4, 16 cores: 3 failed, 17 passed each (host kill was 1 failed, 13 passed of 14) |
| A: `LIVE_INTERVALS = 0`; a refund after the live release accepted | `test_a_ledger_with_one_fact_wrong_fails[_holding_nothing_long]`; `[_refunded_after_the_live_released]` |
| A: runner's own pidns accepted; `inv` join dropped; `outstanding` / `balanced` ignored | `..._runners_own_is_vacuous`; `..._never_recorded_does_not_join`; `[_still_outstanding]`; `[_unbalanced]` |
| A: `AUDIT_INTERVAL_S = 2.0`; CI's `check_leak.py` line dropped; notice not under `always()`; the cap pin on CI's line | `test_the_audit_interval_...`; `test_the_ci_step_...` (a line match; the pin 1 failed, 19 passed); `test_the_ci_notice_...` |
| A: no `details`; ticks uncounted; final's fields dropped; `details` on a pass / `acquired no token` branch `if False:`; `is None` | `-k check_prints`: 1 failed, 1 passed each / `..._no_leak_set_up`: 1 failed, 9 passed each |
| A: the base's tracer; `Pool._open` passes `True`; passes `False` | `..._with_or_without_a_broker[]`: 1 failed, 1 passed; `[]`, `[1]`: 1 failed, 21 passed |
| A, verifier: `spec.plan is not None`; `bool(spec.elements) and bool(spec.plan)` | `[plan-no-kinds]`, `[plan-missing-with-kinds]`: 1 failed, 3 passed each; `bool(spec.elements)` green - equivalent, no elements without a ranking |
| B: drop `if pidns in unknown or "*" in unknown: return False` | 13 failed, 96 passed; sweep 209 red |
| B: `KeyError` read as no member (a missing NSpid reads as gone) | 3 failed, 106 passed (`[*-status-nspid]`); sweep 55 red |
| B: `bool(in_ns) and pid not in in_ns` -> `pid not in (in_ns or ())` | `test_1523_a_namespace_with_no_member_in_sight_...[audit]`, `[broker]`: 3 failed, 106 passed; sweep 25 red |
| B: `_nspid` drops its `State: Z` check | 27 failed, 82 passed; sweep 351 red |
| B: `nspid[-1]` -> `nspid[1]` | `[*-three-level]`: 4 failed, 105 passed; sweep 161 red; with nesting unmodelled, green |
| B, harness: stat ignores another euid; readlink ignores non-dumpable; status ignores `nspid` | 3 failed (`..._no_member_...`, the pin); 4 failed (`..._non_dumpable_...`); 2 failed |

**Deviation:** A: `examples/18-` (`12-` taken), `stage_applets.sh`, the capture at `--jobserver 4`. B: a `pool.py` fix;
the other-euid defect pinned; new sites move the walk's draws, so the stub's 2 red host-wrapper seeds do not reproduce.
