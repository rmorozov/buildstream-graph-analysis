# UX-2196: the slow-file guard picks a bst-gated file as its small file

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** PR #422's `bst-tests` re-runs, jobs 152732980556 and 152732980715 (2026-12-15) | **Serves:** R4 | **Topic:** guards | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** test_a_slow_file_says_which_file.py

## Motivation

`_a_small_file` takes the first unlisted unit file whose CI record is under half the medium floor. Round 221 added
`test_a_bare_log_keeps_its_junctioned_target.py`, first in the alphabet; it skips without `bst`, so main's adopt
recorded it as fast. On a `bst-tests` job it runs real `bst`, so the confirm re-run reads 2.0 s alone and
`test_the_same_report_confirmed_clears_it` exits 1, on both runners, on every `bst-tests` job from that adopt on:

```text
tests/unit/test_a_bare_log_keeps_its_junctioned_target.py  2.0s  listed small, measured medium (alone, single process)
FAILED ...::TestItFailsNamingTheFile::test_the_same_report_confirmed_clears_it - AssertionError: assert 1 == 0
```

## Required Fix

The picker skips a file gated on `bst`, whose CI record is taken where it skips.

## Out of Scope

Re-tiering the bst-gated files; their record is a `test` job's, which is the record the tier gate reads.

## Acceptance Test

With a `bst` on PATH that sleeps 2 s, `test_a_slow_file_says_which_file.py` passes (container).

## Outcome (round 222, 2026-12-15)

**Gap measured.** `PATH=<a bst that sleeps 2 s>:$PATH pytest ...::test_the_same_report_confirmed_clears_it`: 1 failed,
`test_a_bare_log_keeps_its_junctioned_target.py 12.2s listed small, measured medium`.

**Close measured.** The picker skips any file whose source holds `which("bst")`; it now returns
`test_a_batch_of_sandbox_exits_reads_the_ledger_once.py`. The file: 155 passed with the slow `bst`, 155 passed without.

| mutation | guard | result |
|---|---|---|
| drop the `which("bst")` skip, slow `bst` on PATH | `test_the_same_report_confirmed_clears_it` | 1 failed |

**Superseded at the catch-up (2026-12-16; this round, 222 when it closed, is 223 since).** The same fix landed first
on main as `UX-2224` (#423, `d9ba9e827`); this row's diff to `test_a_slow_file_says_which_file.py` was dropped for
main's at the merge.
