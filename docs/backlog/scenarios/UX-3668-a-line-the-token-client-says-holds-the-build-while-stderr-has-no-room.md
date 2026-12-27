# UX-3668: a line the token client says holds the build while stderr has no room

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1933 | **Found by:** round 313's breaker, 2026-12-25, pre-existing (`575cab9e8`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_line_of_the_client_waits_a_second_at_most.py`

## Motivation

`UX-1933` made one line's write non-blocking. Every other line of `bga-token` still goes through `say()`, a plain write on fd 2 with the signals
blocked. A relay whose `release` row is refused, beside a stderr pipe nobody reads:

```text
stderr full    in anon_pipe_write past 4 s, TERM not heard
stderr empty   rc 1, "the release row was refused; 1 token left to the leak audit"
```

## Decomposition

surfaces: `token.c` `say()`, `write_now()`
inputs: a full pipe, terminal and socket; a line that must not be lost (a token's fate) and one that may
gap: a diagnostic decides whether the build runs on
track: judgement — which lines may be dropped, and how long the others may wait

## Decision

```text
Route:     every line of the client goes through `say()`, and `say()` through `write_now()`, which never waits: a pipe by RWF_NOWAIT, a socket by
           MSG_DONTWAIT, a terminal or an older kernel's pipe by a description of its own. With no room it asks again each 10 ms, for 1 s in
           all over the life of the process, then drops the line. SIGPIPE and SIGXFSZ are held round it
Bound:     1 s a process, not a line: a relay that says 40 lines to a full stderr holds its make for 1 s, not 40
Lost:      any line may be: what it says of a token is the ledger's row too, or the audit's by the vault's count
Rejected:  O_NONBLOCK on fd 2: the flag is every other writer's of that pipe too
           poll() before a plain write: a pipe's POLLOUT promises one page, and another writer takes it
           a thread or a child that writes: it outlives the client, or holds the sandbox
Files:     tools/jobserver/client/token.c
           tests/unit/test_a_line_of_the_client_waits_a_second_at_most.py (new)
Size:      about 50 lines of C, 120 of tests
Guard:     the new file: every kind of stderr full (pipe, socket, terminal) under each verb that says a line; a reader that comes
           within the second gets it; TERM within it is heard after it
Mutation:  the plain write; the bound a line's own
Class:     product
Invariant: no write of the client's own waits without a bound; the row, then the bytes, then the line
Proof:     may it wait: only in `nanosleep`, and `spent` counts what the clock says that took
           may another writer be changed: no flag of fd 2 is set
Question:  none
```

## Attacks

A breaker's pass over the design and its prototype, 2026-12-26: no new High. "Changed" is the design's answer above.

- the same 315 cells: no flag of fd 2 changed - held; no `/proc` with `pwritev2` refused, 60 runs: 1.02 s at most - held
- a reader after 0.6 s gets the line, a TERM is heard after the wait - held
- a line said once the caller's signals are back, its reader gone: the client's own exit - failed, 141 for 127, on main too; changed (`Route:`)
- the wrappers' own `bga_say` and `jsgate.so`'s line to a full stderr: failed, a plain write holds the tool, on main too; not this row's client: `UX-3960`

## Required Fix

No line of the client holds a build for longer than a stated bound, and a token's fate is said wherever stderr takes it in that time.

## Out of Scope

The rc of a refused `release` row (`UX-3666`).

## Acceptance Test

Each `say()` site with a full stderr: the client ends within the bound, the vault whole. Mutation: the plain write (red).

## Outcome (round 335, 2026-12-26) — 🟢 Done

```text
$ python3 -m pytest -q -n 4 tests/unit/test_a_line_of_the_client_waits_a_second_at_most.py
31 passed in 8.96s
$ # mutation: the plain write
26 failed, 4 passed in 242.34s (0:04:02)
```

**The gap, measured.** With the plain write put back every cell of a full stderr is held until its 30 s deadline: 26 of 30 red.

**The close, measured.** Ten cells that each say a line (`run`, `relay`, `as`, `dtlto`: a refused release, no pool, no such tool, a list cut short),
and six kinds of stderr (a pipe, one before Linux 6.5, one with no `/proc` besides, a socket, a terminal, another user's terminal): each ends within 100 naps of 10 ms, its own exit, 3 of 3
tokens. The breaker's clock: 1.02 s at most in 60 runs.

| mutation | reds |
|---|---|
| the plain write | 26 of 30 |
| the bound a line's own, not the process's | 8 of 30 |
| no wait at all | 26 of 30 |
| no `vmsplice` for a pipe before 6.5 with no `/proc` | 2 of 30 |
| the line's own SIGPIPE let through | 3 of 30 |
| `usage()` past `say()`; a nap of 100 ms, counted as one; a part taken for the whole | 1; 16; 1 of 26 |
| a plain write once another user's terminal said it has room; its child never killed; the caller's timer stopped; no ceiling where each line costs a nap | 2; 2; 1; 1 of 31 |

The ten cells stand for each `say()` site because nothing else in `token.c` writes to stderr, which a guard reads; `usage()` did, and goes through `say()` now. A line a
socket or a terminal takes in parts is written on from where it stopped.

**Codex on PR 575.** A terminal that cannot be opened again, as under `su`, was asked for room and then written to; another writer that filled it between held the client for
ever. A timer of ours round that write lost the caller's own alarm (the breaker, three Mediums), so a child writes there and is killed when the second is spent
(`write_child`): no signal of the caller's is touched, and the child's end sends none.

**Deviation from the Required Fix.** A command that cannot be run now ends with 127 where its stderr's reader is gone; it was 141. The wrappers' and the gate's own
lines are `UX-3960`.
