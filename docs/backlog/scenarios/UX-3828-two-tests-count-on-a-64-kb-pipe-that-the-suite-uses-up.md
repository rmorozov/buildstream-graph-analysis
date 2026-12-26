# UX-3828: two tests count on a 64 KB pipe that the suite itself uses up

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** CI on main (`a2e54dc59`, jobs 160754587848 and 160754587764), 2026-12-26 | **Serves:** R4 | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_fifo_a_test_leaves_open_is_let_go.py`, `tests/unit/test_a_refusal_says_what_to_do.py`

## Motivation

`test_what_a_caller_printed_before_it_takes_its_room` hung for 300 s on Python 3.12 and 3.13, at a write of 61,440 bytes into a new pipe. Linux gives a user
16,384 pages of pipes (`pipe-user-pages-soft`); past that a new pipe has 8,192 bytes, and only root can grow it.

## Decomposition

surfaces: `tests/conftest.py`, `tests/unit/test_a_refusal_says_what_to_do.py`, `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`
inputs: the quota free, the quota spent
track: mechanical

## Required Fix

A test that fills a pipe reads its size first, and the suite does not hold the pipes of tests that have ended.

## Out of Scope

Which of the last merges took the runner past its quota. A pipe with no name that a test leaves open.

## Acceptance Test

The files that use pipes, run as a user that is not root with the quota spent, have no red that the same run with a free quota has not.

## Outcome (round 328, 2026-12-26)

**Premise:** held. A test that ends with its pool's keeper parked leaves that pool's FIFO open in its xdist worker until the run ends. The 45 files that use
`tests/jobserver_harness.py`, run with `python -m pytest -q -n4 -p pipecount`, a plugin that counts each worker's open FIFOs in `/proc/self/fd` after each test:

```text
                 pipes left open per worker    pages, all four    result
main             93, 260, 199, 81              10,144             1207 passed, 1 skipped, 110 s
now              2, 18, 10, 2                  512                1207 passed, 1 skipped, 103 s
```

That is 62% of the runner's quota from these files alone. `pool_fifos` in `tests/conftest.py` puts `/dev/null` in place of each FIFO of a test's own
directory that is still open after it; a plain close would give the number to a later test while a parked thread still reads it.

**Which tests need a large pipe:** the 122 files that name a pipe, a FIFO or the harness, as uid 65534:

```text
$ echo 1 > /proc/sys/fs/pipe-user-pages-soft      # and 49152, this machine's own, for the second column
$ setpriv --reuid=65534 --regid=65534 --clear-groups python -m pytest -q -n4 --timeout 60 -m "not lab_root" <files>
                          quota spent                          quota free
main, 122 files           25 failed, 6289 passed
main, those 25's files    6 failed, 297 passed                 4 failed, 299 passed
now, the 3 files here     367 passed                           367 passed
```

19 of the 25 are `SIGHUP` and tracer cells: the first run was started under `nohup`, which ignores that signal. The same 19 are red with the quota free
under `trap '' HUP`, and pass in the second run. 4 are cargo cells, red with both quotas: that user has no Rust. The other 2 are the one that hung and `test_a_shim_killed_over_output_it_has_not_read_is_a_cut_build`, whose build must
print more than one pipe holds and less than two. Both now take the size from `F_GETPIPE_SZ`, and the first runs with a small pipe on every machine.

| # | mutation | reddened |
|---|---|---|
| M1 | `pool_fifos` lets nothing go | `test_is_let_go_when_it_is_its_own_fifo` |
| M2 | it takes any FIFO | the same, by the wider fixture's FIFO and the pipe's two ends |
| M3 | it closes the number and puts nothing there | the same |
| M4 | main's fixed sizes, the quota spent | the two tests, as above |

**Deviation:** none.
