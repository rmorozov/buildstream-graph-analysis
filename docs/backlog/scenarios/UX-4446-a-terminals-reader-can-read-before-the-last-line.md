# UX-4446: a test reads a terminal once, and can read before the last line has crossed it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's run on `f5dd8ecc4`, job 163288795303 (Python 3.12), 2026-12-30 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Flake:** `tests/unit/test_a_ledger_that_refuses_rows_is_named_once.py`

**Guard:** `tests/unit/test_a_ledger_that_refuses_rows_is_named_once.py`

## Motivation

`test_the_line_reaches_each_kind_of_stderr[a terminal's master]` got the relay's line and not the command's `after`. It reads once, as soon as the relay has ended. The kernel moves what is written to a terminal to its other end in the background, so a write can be over before its bytes can be read:

```text
$ cat late_tty.py
import os, pty, select, tty
for name in ("the master is written", "the slave is written"):
    r, w = pty.openpty()
    if "master" in name:
        r, w = w, r
        tty.setraw(r)
    late = 0
    for _ in range(20000):
        os.write(w, b"first\n")
        select.select([r], [], [])
        os.write(w, b"after\n")
        said = os.read(r, 9999)
        late += b"after" not in said
        while b"after" not in said:
            said += os.read(r, 9999)
    print(name, "one read missed the last line", late, "of 20000")
$ python3 late_tty.py
the master is written one read missed the last line 15869 of 20000
the slave is written one read missed the last line 11647 of 20000
```

The test's own red was not reproduced: 213 loaded runs of it passed.

## Decomposition

surfaces: the two cells of the test's file that read a terminal
inputs: a last line that comes after the first read; a pipe, a socket, a file, a terminal from each end
track: bounded

## Required Fix

What a terminal is given is read up to its last line, or to a deadline.

## Out of Scope

`test_it_waits_for_nobody_and_arrives_whole_or_not_at_all[terminal]` reads a terminal as soon as it is written too. 75 runs of its cells beside 8 busy processes passed.

## Acceptance Test

A line written 0.3 s after the first is read. Mutation: one read.

## Outcome (round 359, 2026-12-30) — 🟢 Done

`said_until` reads up to a mark, or 10 s. The cell of another uid's terminal uses it as well.

```text
$ python3 -m pytest -q -n0 tests/unit/test_a_ledger_that_refuses_rows_is_named_once.py
19 passed in 10.72s
```

| mutation | reddened |
|---|---|
| one read, whatever it gives | the new test |

**Deviation from the Required Fix:** none.
