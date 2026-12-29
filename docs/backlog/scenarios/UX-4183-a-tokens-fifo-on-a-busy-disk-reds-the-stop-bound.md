# UX-4183: a token's FIFO on a busy disk reds the stop bound

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's run 52348273791 on `b969cf718`, job 161909169389, 2026-12-28 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`, `tests/unit/test_a_failed_suite_names_what_failed.py`

## Motivation

One test of 30,706 was red on Python 3.14, the seeded cell `4.4.1-remade`:

```text
J4, make waited 0.0470 s in the stop, 0.0026 s its own stall, 0.0059 s its tree on a run queue;
its calls over 15 ms: [('write', 0.0255), ...]
its relays' states: [('relay 23471', 'D in read (do_get_write_access)', 0.0277), ('the driver', 'did not run', 0.0221)]
```

The relay sat in a read, and `do_get_write_access` is the ext4 journal. A FIFO's write sets its mtime and its read its atime, so on ext4 either may wait for a commit. `UX-2697` moved the ledger and stderr to memory for this reason;
the vault and make's own FIFO stayed in the temp directory. `J4` allows 10 ms.

The same log ended on `the junit could not be read`: a red suite stops the job before the root cells, and the step that names the failures read their report all the same.

## Decomposition

surfaces: `run_cell` and `_held_pool` in the test; `ci.yml` (`The failing tests, named`)
inputs: the vault; make's FIFO, under `TMPDIR` and `MAKE_TMPDIR`; the ledger; stderr; a job that holds the vault; a root report there and not there
gap: `_held_pool` finds the vault by its path, so a moved vault is one it no longer sees
track: bounded

## Required Fix

Every file that a handshake waits on is in memory, where the host has it. The step reads the root cells' report only where there is one.

## Out of Scope

A real build's pool. Its FIFOs are on whatever disk holds the capture, so there too a token may wait for a commit. That is not measured on a build.

## Acceptance Test

The spec that a cell hands to the driver names no path on a disk. Mutations: the vault, `TMPDIR`, `MAKE_TMPDIR` and the whole directory each put back. The step, run with and without a root report.

## Outcome

One byte through a FIFO and back, beside a writer that syncs the disk. The script makes the disk, a loop ext4 inside another whose freezes stall it for 60 ms in every 90, and removes it:

```text
$ sudo bash docs/audits/data/round-346/on_a_stalled_disk.sh 20
/tmp/tmp.TkGEWcMMZu/outer/inner write: 114 of 7388 over 10 ms, the longest 135.9 ms
/tmp/tmp.TkGEWcMMZu/outer/inner read: 0 of 7388 over 10 ms, the longest 0.1 ms
/dev/shm write: 0 of 18287 over 10 ms, the longest 0.1 ms
/dev/shm read: 0 of 18287 over 10 ms, the longest 0.1 ms
```

A read waits too, but seldom: 1 of 7,089 in an earlier run, for 90.7 ms.

The vault and make's FIFO are now beside the ledger in `/dev/shm`. The two files' and the red ledger's tests: 242 passed.

| mutation | reddened |
|---|---|
| the vault in the temp directory | the new test |
| `TMPDIR` there | the new test |
| `MAKE_TMPDIR` there | the new test |
| the whole directory there | the new test |
| `_held_pool` looks for the old path | green at first; the new test, once it writes a job's record that holds the vault |
| the step always reads the root report | the step's test, without one |
| the step never reads it | the step's test, with one |

**Not covered:** a host with no writable `/dev/shm`, as in `UX-2697`. **Deviation:** CI's red itself was not reproduced: the 67 seeded 4.4 cells were green in all of eleven runs with `--basetemp` on such a disk. The cause is read from the red's own message, and the mechanism is measured apart from the test.

**Outside review** of `d9f10891f`, one finding, fixed: the record did not say how the stalled disk was made. The script above makes it, and the figures are its run.
