# Round 313 - a `-j1` make is one job, and the gate loads on musl

Run on 2026-12-25 on `claude/project-thread-34rr7a`, base main `c46c1e50e`. Three small rows of the job pool from the owner's release list.

```text
closed        UX-1849 (-j1 beside MAKEFLAGS+= runs one job), UX-1933 (a refused ledger is said), UX-2045 (the gate in a musl sandbox)
filed         UX-3660 (a make by path the gate cannot reach), UX-3661 (a relayed make splits a value that spells a switch),
              UX-3662 (a Makefile's own width below a -j1 make),
              UX-3663, UX-3664 and UX-3665 (second sightings of three Lows), UX-3666 (a full ledger disk fails a make that built all),
              UX-3667 (an open missing from the log once, seen on another pull request), UX-3668 (the client's other
              lines can hold a build on a full stderr); UX-3669..UX-3679 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What changes for a build

```text
                                                        main                       this round
make -j1 'MAKEFLAGS+=-k', 24 jobs, make 4.3 and 4.4.1   24 at once                 1
make MAKEFLAGS=-j1, make 4.2.1 and 4.3                  stops, rc 2                1
$(MAKE) -j16 below a -j1 make                           16, beside the pool        inside the pool
the token ledger's disk is full                         one job at a time, unsaid  the same, with a line on stderr
the wheel's gate in a musl sandbox                      signal 11 on a file open   loads, and counts its make's tokens
```

All under `--jobserver` only. A build with no pool is untouched.

## Budgets raised, for the owner's veto

- The selector's median 48 to 49: the round's new guards name the token client and its wrappers (`tests/unit/test_the_loop_stays_fast.py`).

## Checks

- **Breaker**, two passes: two Highs in the first `-j1` form, both in how it rewrote MAKEFLAGS; that form was replaced, and the second pass found none.
- **Verifier**: passed two rows, held the third over a leading blank in MAKEFLAGS, now fixed. Widths are read as make 4.2.1, 4.3 and 4.4.1 read them on
  61 spellings, but for the two in the Lows.
- **Guard auditor**: one fixture raced on a cold runner; it stages under a lock now.
- **Not measured**: a BuildStream build in a real Alpine sandbox. The musl cells run the pinned musl's own loader on this host.

## Breaker Lows

- low · `tools/jobserver/client/jsgate.c` · capacity · on musl a make with a command line over 4 KiB, or no `/proc`, leaves the probe unanswered · `make $(yes X=1 | head -2000)`
- low · `tools/jobserver/client/jsgate.c` · unrun-mode · `ld-musl --argv0 make make -B` on 4.2.1 keeps the `fifo:` word and stops · `--argv0`
- low · `tools/jobserver/client/wrappers/_common.sh` · unrun-mode · on 4.2.1 the auth ahead of the environment's own width lets `make MAKEFLAGS=-j1` run that width · `MAKEFLAGS='--jobserver-auth=fifo:V -j8'`
- low · `tools/jobserver/client/wrappers/_common.sh` · identity · a pair a recipe closed and opened again on its own FIFO is read as the pool · `make -j4 on fds of another FIFO, below make -j1`
- low · `tools/jobserver/client/wrappers/_common.sh` · scale · 5,000 escaped `--jobserver-auth=` spellings in one value cost a `-j1` make 1.5 s in dash, 4.8 s in bash · `X=--jobserver-auth=q\ ...`
- low · `tools/jobserver/client/token.c` · identity · a stderr that is a pty's master gets no refusal line: its second open is a new pty · `openpty(), the master as fd 2`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | unknown | UX-1933, UX-2045 | no High; a blocking line and a line into the vault, both fixed | 133k | 29 | 8.4 m | $1.74 |
| breaker | opus-5-6 | unknown | UX-1849, two passes | two Highs in the first form, none in the second | 297k | 42 | 45.8 m | $3.30 |
| verifier | opus-5-6 | medium | all three | PASS on two, HOLD on UX-1849; fixed | 113k | 22 | 10.7 m | $1.07 |
| breaker | opus-5-6 | unknown | UX-1933, the fix of Codex's finding | no High; one Medium and three Lows fixed, UX-3668 filed | 77k | 20 | 9 m | $0.95 |
| guard-auditor | sonnet-5-6 | medium | all three | one fixture staged with no lock; fixed | 64k | 14 | 1.9 m | $0.26 |
| session | opus-5-6 | unknown | all three | designed, built, measured, closed | 825k | 163 | 104.5 m | $14.37 |
