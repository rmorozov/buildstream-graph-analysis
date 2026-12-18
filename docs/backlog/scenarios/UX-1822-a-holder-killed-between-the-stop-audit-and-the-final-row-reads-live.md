# UX-1822: a holder killed between the controller's stop audit and its final row reads live

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1723` | **Found by:** round 202's UX-1723 verifiers (`ux1822_test_zz_verify_after_audit.py`, /mnt/project-files/round-202-filings/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_holder_killed_after_the_stop_audit_never_reads_balanced.py

## Motivation

`UX-1723` makes a final row unknown when the stop audit read nothing. A holder that takes a token, writes its
acquire and is killed after the stop audit's read but before `_write_final` counts the vault still reads balanced:

```text
# the verifier's test, case [PoolController._write_final], fault hook on actor.inside(where); 973fd4d6 and round 202 alike
Violation: a controller final row says balanced, vault 8, pool 9
```

The walk cannot reach it: the world is frozen from shutdown on (`step(world=False)`).

## Decomposition

surfaces: `PoolController.stop` and `_write_final` in `tools/jobserver/controller.py`
guards: the verifier's schedule as a unit test
gap: the final row's read is later than the audit that judged it
track: judgement - audit the final row's own read, or read the books unknown when a holder the audit judged live is gone at the final read

## Required Fix

A controller final row never reads balanced when a holder it books as outstanding died after the audit that judged it.

## Out of Scope

The broker's final row.

## Acceptance Test

The schedule as a unit test: balanced False or None, never True. Mutation: the final row trusts the stop audit's judgement again (red).

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

```text
Route:     `PoolController._write_final`, after its vault count and tail read, judges each booked holder with
           `_judged_at_read` (audit.py: `_holder_is_gone or _restarted`, one namespace scan, none under
           `broker_owns_audit`): gone -> debt; balanced = vault + outstanding == pool and not surplus and not debt.
           A holder not seen alive itself (`_vouched`: a member of its namespace's scan, or a host pid whose stat in
           our own /proc is not Z; never an invocation standing for it) -> balanced None, unknown `_UNVOUCHED`.
Rejected:  a second audit in `_write_final` (moves the vault the row read); balanced None for every dead holder (the
           books are known: owed); the broker widened - its balanced already needs vault == pool and not over, so a
           True row books no holder; prototyped, it moved UX-1586's paid open holds into debt (6 tests red).
Files:     tools/jobserver/controller.py (`_write_final` 503-553); tools/jobserver/audit.py (`_judged_at_read`,
           `_vouched`, `_UNVOUCHED`); tests/unit/test_a_holder_killed_after_the_stop_audit_never_reads_balanced.py (new);
           `_SITES` (`_vouched` os.readlink, os.getpid, open: exempt, "reached by the new file's cells; the walk's
           stop leaves no live holder until UX-1828")
Size:      110 (50 product)
Guard:     /mnt/project-files/round-202-filings/ux1822_test_zz_verify_after_audit.py's schedule at every park of
           `_write_final` and `audit_leaks`; /mnt/project-files/laneC-round-214/rep/final_order.py 1|2|3, /mnt/project-files/laneC-round-214/rep/final_reuse.py stamped|noreuse: never True
           with a dead holder; /mnt/project-files/laneC-round-214/rep/final_vouch.py inv: None; final_vouch zombie under a foreign /proc, /mnt/project-files/laneC-round-214/rep/final_hidden.py
           under hidepid=2, /mnt/project-files/laneC-round-214/rep/final_other_uid.py zombie: None (root; skip without); final_other_uid alive: True;
           /mnt/project-files/laneC-round-214/rep/final_scale2.py 1000: at most one scan. Ported as cells of the new file, which reach `_vouched` both
           ways and the `_UNVOUCHED` branch (P2-4).
Mutation:  `not debt` dropped: final_order 2 True; `_restarted` dropped: final_reuse stamped True; `_vouched` on the
           invocation: final_vouch inv True; on the kill alone: final_vouch zombie True; unsure ignored: final_hidden
           True (v1/v2 trees, measured by brk213).
Class:     product (R4)
Invariant: a controller final row reads balanced only if every holder it books was seen alive, through a read it can
           vouch for, after its vault count. Residual: a reused unstamped pid answers alive (UX-2085).
Proof:     "was this holder alive at the count" -> `_holder_is_gone`/`_restarted`/`_vouched`, read after the count on
           the stopping thread with both controller threads joined; a death is monotone; nothing else writes the tail.
Split:     track B, commit 2 of 2.
Question:  none
```

## Attacks

The lane's two design passes are in UX-1832's `## Attacks` (brk213, 2026-12-11). This row's: pass 1 #1, #3, #4, #10; pass 2 P2-2, P2-3, P2-4; each answered in the Decision above or filed.

## Outcome (round 214, 2026-12-11) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_a_holder_killed_after_the_stop_audit_never_reads_balanced.py   # 7f9703678's tools
13 failed, 6 passed
Violation: a controller final row says balanced, vault 8, pool 9      # the verifier's schedule at _write_final
RESULT True 3                                                          # hidepid=2 /proc: a killed namespaced holder
```

`_write_final` read the books from the stop audit's judgement: a holder dead after that audit, or one no read could
vouch for, counted as `outstanding`, and `vault + outstanding == pool` read balanced.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_holder_killed_after_the_stop_audit_never_reads_balanced.py
19 passed
$ python3 -m tests.jobserver_harness 0 1500 ; 1009 1010       # real 2m0s
0 red of 1500 ; 0 red of 1
$ python3 -I run.py <seed1009 drawonly + this tree's tools> 1009 1010
0 red of 1
```

`_write_final` judges each booked holder after its vault count (`_judged_at_read`: `_holder_is_gone or _restarted`,
one namespace scan, none under `broker_owns_audit`): gone is debt, and `balanced` needs `not debt`; a holder no read
vouches for (`_vouched`: a scan member, or a host pid whose own-`/proc` stat is not `Z`, never an invocation) reads
`balanced None`, `unknown` `_UNVOUCHED`. `_SITES`: `_vouched` `os.readlink`, `os.getpid`, `open` exempt. Touching set
(135 files): 4979 passed, 5 skipped; 2 red, both fixed here (`NOT_THE_BIND` row, skip-reason census).

### Mutations verified red and reverted (11)

| # | mutation | reddened |
|---|---|---|
| A1 | `not debt` dropped | count-2 cell (final_order 2): 1 of 229 |
| A2 | `_restarted` dropped from `_judged_at_read` | start-after-audit cell, real pid reuse cell: 2 |
| A3 | `_vouched` true on the invocation | invocation cell: 1 |
| A4 | `_vouched` on the kill alone | foreign-zombie, foreign-live, other-uid alive cells, `_SITES`: 4 |
| A5 | `unsure` ignored | invocation, foreign zombie, foreign live, EPERM zombie, unscanned, hidepid: 6 |
| A6 | `_judged_at_read` not called | verifier `_write_final` cell, count-1, count-2, start, reuse, invocation, foreign x2, ...: 13 |
| A7 | one scan per holder | 1000-holder own-audit cell: 1 |
| A8 | judged under `broker_owns_audit` | 1000-holder broker cell: 1 |
| A9 | `/proc/self` check dropped in `_vouched` | foreign-live cell, `_SITES`: 2 |
| A10 | a `Z` stat vouched | EPERM zombie cell: 1 |
| A11 | `_vouched`'s unknown clause dropped (`"*"` alone: partial-scan, 1) | unfinished-scan cell (namespace, partial-scan, pid): 3; before it, 0 of 5 namespaced cells |

Not discriminating: the verifier cell at `PoolController.audit_leaks` stays green under A1-A10: the stop audit
refunds a holder killed there, so the row reads balanced; it holds that, and `harness.violations == []`.
The foreign-`/proc` cells patch `/proc/self` in-process (rootless); the real namespace cell is UX-1821's.
The root-only pid-reuse cell restores `ns_last_pid` in a `finally`; the hidepid script kills its namespace's init, not `pkill -f`.

### Deviation from the Required Fix

None. Files beyond the Decision's list: `tests/unit/test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py`
(`NOT_THE_BIND` row for `_vouched`'s stat open, KERNEL).
