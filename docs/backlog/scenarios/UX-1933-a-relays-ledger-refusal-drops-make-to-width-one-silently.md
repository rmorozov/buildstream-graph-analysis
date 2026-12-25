# UX-1933: a relay whose ledger write hits ENOSPC drops the build to width 1 and says nothing

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 209's breaker code pass on 12cced0a7 (pre-existing; head and base) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_ledger_that_refuses_rows_is_named_once.py`

## Motivation

With the relay's ledger on a full filesystem (an 8 KiB filled tmpfs), a relayed make 4.4.1 under a pool of 4 ends
rc 0 with peak 1 of 4, empty stderr and every vault byte back, at both the lane head (fifo sub-pool) and the base
(pair). The books stay whole by refusing every take, which is right, but a pilot reads a serial build with no reason.

## Decomposition

surfaces: the relay's acquire path in `tools/jobserver/client/token.c`
guards: ENOSPC on the ledger under a relayed make
gap: a refused row is silent
track: judgement — one stderr line per relay on the first refused row

## Decision

```text
Route:     `ledger_row` leaves the errno of a refusal; the first refused `acquire` of a relay, an attach relay or dtlto says one line:
           the ledger's path, the errno and its text, the width now. Takes stay refused, so the books stay whole.
Rejected:  Taking without a row: the exit audit would pay the token twice. A line for each refusal: a tick is 10 ms.
           A line from `run`: it holds its own slot and has no width to lose.
Files:     tools/jobserver/client/token.c
Guard:     tests/unit/test_a_ledger_that_refuses_rows_is_named_once.py: relay, attach and dtlto on a full tmpfs
Mutation:  the line removed; its once-only latch removed; the errno not kept
Class:     product
Invariant: A row refused to a relay or dtlto takes no token and is said once a process; the saying never stalls the build, nor writes
           into the pool. A short write is not said: its cause is the next refusal's.
Proof:     p1849/full.sh: an 8 KiB full tmpfs, make 4.4.1 -j8, relayed and gated: rc 0, one line, errno 28, every byte back.
```

## Attacks

The breaker on the first form (`b63cd1bf3`): the line was a plain blocking write that said the width asked for too.

| # | input | base | first form | now |
|---|---|---|---|---|
| 1 Medium | stderr a full pipe nobody reads, `relay 8 -- sleep 0.3` | 0.3 s | hung, TERM ignored | rc 0, no line |
| 2 Medium | stderr is the vault itself | 3 of 3 bytes | 243 bytes | 3 of 3, no line |
| 3 Low | gated `-j2`, a pool of 8, the ledger fills mid-build | silent | "7 at once, not 2" | "7 at once" |
| 4 Low | gated `-j8`, full ledger | silent | "not 2" in 2 of 34 runs | the width asked is not said |
| 5 Low | `RLIMIT_FSIZE`, 900-byte ledger | silent | errno 28 | the next refusal's errno, 27 |

Held: a missing directory, a directory, a FIFO, a link to `/dev/full` and to the vault, stderr closed, 20 relays at once, a refusal then rows again.
`run` still takes its token with no row, as before.

## Required Fix

The first refused ledger row makes the relay say, once, that it runs at width 1 and why.

## Out of Scope

Writing the ledger elsewhere.

## Acceptance Test

ENOSPC on the ledger: one stderr line naming the ledger and errno 28; books whole. Mutation: the line removed (red).

## Outcome

**The close**, make 4.4.1 `-j8` beside a pool of 4, the ledger on a full 8 KiB tmpfs. Before, stderr was empty; rc 0, one job at a time and the vault's
3 bytes back both times:

```text
bga: make-relay: the ledger .../l.jsonl refuses rows (errno 28: No space left on device), so no token is taken: 1 at once until it accepts one
```

```text
$ python3 -m pytest -q tests/unit/test_a_ledger_that_refuses_rows_is_named_once.py
18 passed
```

**Mutations**

| mutation | red |
|---|---|
| the line removed | 3 failed |
| said at every refusal | 3 failed |
| the errno lost | 3 failed |
| a blocking write to stderr | 3 failed |
| the vault as stderr not asked | 2 failed |
| a socket written as a pipe / a file by a description of its own | 1 / 1 failed |

**Deviation:** the line says the width now, not the width asked (attacks 3 and 4).

**Codex on `69c7e8800` (P2):** another writer can fill the pipe between the poll and the write, and the relay hangs with its signals blocked. The write
itself is non-blocking now. A writer that takes the last room as the line is put together: before, still there after 20 s; after, rc 0.

**Breaker on that fix:** no High. A second open of stderr lost the line under another uid, with no `/proc` or no free fd, and wrote where fd 2 was
read-only. The kernel's own non-blocking write (`RWF_NOWAIT`, pipes from Linux 6.5) goes first now, and a terminal of another uid is asked, then written.
On an older kernel another uid's pipe gets no line. Mutations: the read-only case opened again (1 failed), no such write (4 failed), the terminal not asked (1 failed), a pty's master opened again (1 failed).
