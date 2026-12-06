# UX-1860: a process that leaves by `_exit` writes no END, so a link outside a bga wrapper never closes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1740` | **Found by:** round 204 (`UX-1658`), 2026-12-05 (`tests/fixtures/dtlto_link/direct.trace`) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py`, `tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py`, `tests/unit/test_an_end_closes_only_the_process_it_names.py`

## Motivation

The hook's END is a destructor. lld leaves by `_exit` (`lld::exitLld`), so a link with no `bga-token` above it
(no wrapper, a jobserver off, a build that already runs DTLTO) has a START and no END: on
`tests/fixtures/dtlto_link/direct.trace` the link reads open, `work_process_count` 12 of 13 and serial owners all
backends. `UX-1658` closes it only where `bga-token` reaps it; `UX-1740` writes the opens window at `_exit` and
names this END out of its scope.

## Decomposition

surfaces: `tools/native_trace/hook.c` (an `_exit`/`_Exit` interposer, beside `UX-1740`'s)
guards: a direct `ld.lld` link; a vfork child that `_exit`s (its END is its own, not its parent's); a process whose
own END and a `bga-token` reap END both arrive
track: judgement — one interposer with `UX-1740`; after `PR 380`, which rewrites the hook's exit path

## Required Fix

A process that leaves by `_exit` or `_Exit` writes its END first, with its rusage, as the destructor does.

## Out of Scope

A process killed by a signal: only its reaper can see that (`UX-1658`).

## Acceptance Test

`direct.trace` re-recorded by `tests/fixtures/dtlto_link/capture.py`: the link is closed by its own END, the serial
owner, and peak 4. Mutation: the interposer's END removed (the link open, red).

## Decision

Architect, round 208 (2026-12-06), one identity for UX-1860/1861/1864/1865; revised the same day to absorb the breaker's `## Attacks` (rejections in Rejected).

```text
Route:     `_exit` (and `_Exit`, through it) tests g_trace_log first (leave_window's rule: an inert preload asks the kernel nothing), then is_mine(MARK_PROCESS, g_pid) with my_pidns() == g_first.pidns; past both it blocks every catchable signal (raw rt_sigprocmask) and writes the END the destructor writes, rusage plus `exit=<status&0xff>`, before leave_window and exit_group. Destructor and `_exit` share one `write_end` behind an atomic once flag. A reap END that follows is dropped by UX-1864's `_closes`.
           The tracer's outcomes block (`_ProcessOutcomes.add`, 8631) counts a status only from a spine record (record src `spine`), replacing UX-1863's reap-only exclusion, so no exit= the hook or the token writes (`_exit`, reap, self) reaches it.
Rejected:  the reaper alone (UX-1658): a direct link has no reaper; atexit/on_exit: `_exit` skips them; the spine: optional, off in a hook-only capture; an END from a vfork or fork child: it carries its parent's pid, or has no START (UX-1620); quick_exit, glibc daemon()'s parent and glibc-internal `_exit`: not interposable, out of scope.
           a reap END overriding the own END's exit_status: stream_records yields the record at its own END, so an override would hold every closed record until its reaper's line, and the spine-only outcomes rule already keeps it out of every count; a leading `\n` frame: UX-1610's (see UX-1864).
Files:     tools/native_trace/hook.c tools/bst_native_build_tracer.py tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py tests/unit/test_an_end_closes_only_the_process_it_names.py tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py tests/fixtures/dtlto_link/direct.trace
Size:      ~40 (hook ~35, tracer ~5; plus ~110 of test)
Guard:     A hooked program leaving by `_exit` or `_Exit` writes one END with exit=. Its vfork child's `_exit` writes none; nor does a CLONE_VM|CLONE_NEWPID child of a hooked pid 1. A destructor that runs after the hook's and calls `_exit` still gives one END. With BST_TRACE_LOG unset, `_exit` makes no getpid or /proc call (a seccomp probe). SIGTERM sent while a large opens window flushes: the record's exit= equals the reap END's.
           UX-1863's input with an `_exit` END in place of the reap END reads available False, unknown 2. The dtlto test's `run _exit` param reads (False, None, "3"): the own END closes it and the reap END is dropped. Re-recorded direct.trace: the link closed by its own END, the serial owner, peak 4.
Mutation:  the interposer's END call removed (the link open: red); the once flag removed (two ENDs: red); the outcomes rule back to reap-only (available True: red); the signal block removed (the SIGTERM probe's exit= differs: red). Retire `test_a_direct_ld_lld_with_no_reaper_stays_open_and_no_end_is_invented` into its flipped form; the first mutation reddens the survivor.
Class:     product
Invariant: One hook END per process; when a reap END is beside it, the tracer takes the first. The walk adds the `_exit` END and a signal between the flag's exchange and the write: the END is lost, then the reap END closes it, or the record stays open; never two closes. Residual, named: a handler on another thread that exits between the write and exit_group leaves an exit= the reaper's disagrees with; no count reads it.
Proof:     "Has this process left": its own `_exit` call, in a thread whose getpid() is g_pid, whose pid namespace is the constructor's, and whose WIPEONFORK mark is set: the mark page is private and zero in any fork child, and a vfork or CLONE_VM child sharing it fails the getpid or namespace check. "Is my END written": the once flag, exchanged only by a thread past those checks with its catchable signals blocked, in an image exec replaces.
Split:     After UX-1864 (both edit write_trace_line). Parallel with UX-1865. Before UX-1861 on the tracer: the self END relies on this outcomes rule.
Question:  none
```

## Attacks

Breaker design pass, 2026-12-06 (probes in /tmp/claude-0/ux1904-design/; R = reproduced, r = reasoned).

- **High, R** — an `_exit` END's `exit=` reaches `_ProcessOutcomes.add` (tracer 8631), which excludes only `src=reap`: UX-1863's input with the reap END swapped for an `_exit` END reads `available True, exited_zero 1`. Files gain the tracer. Guard: that input reads available False, unknown 2; mutation: the exclusion removed.
- **Medium, r** — a signal between the END's write and `exit_group` (a SIGTERM the token forwards, a handler's `exit(1)` or `siglongjmp`) makes the written `exit=` false. Route: block catchable signals before the once flag; a reap END for the same identity overrides `exit_status`. Guard: SIGTERM while a large opens window flushes; the record's `exit=` equals the reap END's.
- **Low, R** — ENOSPC short write glues the next line on (4 KiB tmpfs: 96 of 97 bytes, no newline). Frame lines with a leading `\n`, as `ledger_row` does.
- **Low, r** — `is_mine` ignores the pid namespace: a `CLONE_VM|CLONE_NEWPID` child of a hooked pid 1 passes it. Also check `my_pidns() == g_first.pidns`.
- **Low, r** — with `BST_TRACE_LOG` unset the `_exit` path tests `g_trace_log` before `is_mine`'s getpid (hook.c 1192's rule).
- **Low** — `quick_exit`, glibc `daemon()`'s parent and internal `_exit` bypass the interposer: Out of Scope.

## Outcome

**Gap measured** (`bash gap.sh`: the base `5da887cea` hook and this one, each preloaded into `python3 -c 'import os; os._exit(3)'`, the log through `load_records`):

```text
base.so, python3 -c 'os._exit(3)': START
   record open True exit_status None
hook.so, python3 -c 'os._exit(3)': START END exit=3
   record open False exit_status 3
```

**Close measured** (`python3 -m pytest -n 2 -q` on the three guard files):

```text
2 workers [356 items]
======================== 354 passed, 2 skipped in 3.86s ========================
```

`direct.trace` is not re-recorded here (the session's one re-record after `UX-1861`): `test_a_direct_ld_lld_with_no_reaper_stays_open_and_no_end_is_invented` still reads the old capture and flips with it.

**Mutation table** (`mutate.py`, the three guard files at `-n 2`, each reverted from its copy):

| mutation | reddened | run |
|---|---|---|
| `_exit`'s `write_end` call removed | `[exit]`, `[Exit]`, the SIGTERM probe, the dtlto `run _exit` param | 4 failed, 350 passed |
| once flag removed | a destructor after the hook's that calls `_exit` gives one END | 1 failed, 353 passed |
| review fix, flag claimed unconditionally | the one-END test, both two-thread probes | 3 failed, 353 passed |
| review fix, the loser of an `_exit` returns instead of parking | `threads` and `race` (200 runs each: zero runs with no END or an exit= the parent did not reap) | 2 failed, 354 passed |
| review fix, the loser returns at once | `threads` and `race` | 2 failed, 354 passed |
| outcomes back to reap-only | `test_a_hook_exit_status_from_an_exit_end_never_reaches_the_outcomes_block`, the seeded walk | 301 failed, 53 passed |
| signal block removed | the SIGTERM probe (3 of 3 runs) | 1 failed, 353 passed |
| pid namespace check removed | the CLONE_VM\|CLONE_NEWPID child of a hooked pid 1 | 1 failed, 353 passed |
| `g_trace_log` tested after `is_mine` | the seccomp probe (inert `_exit` killed by SIGSYS) | 1 failed, 353 passed |
| `is_mine`'s getpid check removed | the vfork child's `_exit` | 1 failed, 353 passed |


Re-recorded (round 208, `capture.py`, the measure by `load_records` + `compute_per_element_parallelism`): `direct.trace` 14 records, 0 open, the link closed by its own END (exit "0", no `end_source`), serial owner `ld.lld --thinlto-distributor`, peak 4 (was: link open); `dtlto.trace` 29 records, 0 open, owner the link, peak 4; `test_a_direct_ld_lld_with_no_reaper_is_closed_by_its_own_exit_end_and_owns_the_serial_time` reads the flip, red on the old `direct.trace` (`(True, None, None)`).
