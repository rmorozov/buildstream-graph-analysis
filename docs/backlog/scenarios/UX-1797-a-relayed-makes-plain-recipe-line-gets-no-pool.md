# UX-1797: a relayed make's plain recipe line gets no pool, whatever the auth

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1862 | **Found by:** round 206 (`UX-1862`'s track, 2026-12-06) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A make with its own `-jN` runs under the `UX-1543` relay, which hands make a pipe of its own. make 4.4 then gives a
recipe line without `+` `--jobserver-auth=-2,-2`, even where the pool bga injected is a fifo (`UX-1862`'s route
does not reach it). Measured: make 4.4.1 `-j4` under a fifo pool of 4, a wrapped `ld.lld` on a plain line runs at
width 1 ("running on the implicit token").

## Decomposition

surfaces: `relay_main` in `tools/jobserver/client/token.c` (the auth it hands its child)
guards: make 4.4.1 and 4.2.1 under the relay, plain and `+` lines, fifo and fd injected pools
gap: the relay's child pool is always an fd pair
track: judgement — the relay offers its sub-pool as a fifo to a make >= 4.4, or its wrapped children reach it another way inside its ceiling

## Decision

```text
Route:     The wrapper checks `$real --help` once for `jobserver-style` (factored out of `bga_fifo_pair` as
           `bga_reads_fifo`) and then passes `--style fifo` to the relay. `relay_main` makes its sub-pool a 0600 FIFO
           in `mkdtemp("${TMPDIR:-/tmp}/bga-relay.XXXXXX")`, opens it O_RDWR|O_NONBLOCK|O_CLOEXEC as `own`,
           `g_subpool` = fstat(own); writes `--jobserver-auth=fifo:PATH` (`child_flags`, before ` -- `) only in the
           forked child just before execvp, gives make no fd; unlinks node and directory after waitpid and the drain,
           and before re-raising a caught signal. `--style fd`, no `--style` (make < 4.4) and any FIFO failure give
           today's pipe, books unchanged. One extra `make --help` exec per relayed make, measured by the track.
Rejected:  (B) -jN to a make >= 4.4 so jsgate attaches: needs UX-1856 loaded, and a gate whose relay cannot start lets
           make's N run outside the pool (B is the fallback if two breaker passes find a High in A, UX-1905);
           (C) fifo:/proc/<relay pid>/fd/N: a reused pid hands a stranger's fd; (D) make's version read in C: a second
           check beside the wrapper's; (E) adding `+` or rewriting make's grammar: no end to it
Files:     tools/jobserver/client/token.c tools/jobserver/client/wrappers/_common.sh docs/design/jobserver-protocol.md
           tests/token_fault.py tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
           tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py
Size:      180
Guard:     test_a_relayed_makes_plain_line_gets_the_relays_fifo.py: make 4.4.1 -j4 under a fifo pool of 4 and an fd
           pool of 4: a wrapped link on a plain line runs at width > 1, peak <= 4, no bga-relay.* left in TMPDIR;
           make 4.3 under the same relay gets an R,W pair and ends 0.
Mutation:  relay ignores --style fifo (width 1, red); unlink after waitpid dropped (leftover node, red); wrapper always
           passes fifo (make 4.3 exits 2, red)
Class:     product
Invariant: parent bytes read == bytes given back + tokens in open acquire rows (less at most 1 in the two one-syscall
           SIGKILL windows); jobs <= 1 + held <= N; one relay creates and unlinks the node, a SIGKILL leaves at most one.
           Walk: `token_fault.relay_walk` (test_a_seeded_fault_at_a_relay_step_keeps_the_books) for style {pipe, fifo},
           steps added for mkfifo, open, unlink: a catchable signal and a SIGKILL at each, ENOSPC at mkfifo (pipe, books whole).
Proof:     "a token left to give back?" -> `r.held`, its own counter, one thread, signals only via sigtimedwait.
           "is this FIFO the sub-pool?" -> fstat of `own`, opened before fork on the node it made in its own 0700 dir;
           a same-uid path swap shows dev:ino != subpool, an escape row, never a book token. "may the node go?" -> its
           own waitpid on its child (nothing else reaps it); an orphan opening later gets ENOENT: `missing fifo`, the
           implicit token, never a hang. "does this make read a fifo?" -> the wrapper's check of the `$real` the relay
           execs; a swap in between stops make loudly (rc 2), never past N.
Split:     one track, after UX-1850 (both write `bga_run_make` and the relay walk)
Question:  none
```

## Required Fix

A wrapped link on a plain recipe line of a relayed make >= 4.4 gets the relay's sub-pool, inside its ceiling.

## Out of Scope

make 4.2/4.3 (no fifo); a make that mints its own pool (`UX-1854`).

## Acceptance Test

make 4.4.1 `-j4` under a fifo pool of 4, a wrapped link on a plain line: width > 1 and peak <= the relay's width.
Mutation: the relay hands an fd pair (red).
