# UX-2393: a held make fills a closed stdio fd its own pair names

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 233 (lane S), Codex on #436 (P2, 68f8e79f1) and two breaker passes on its fixes, 2026-12-19 (`laneS-round-233/attacks-codex.md`, `attacks-codex2.md`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

## Motivation

`stdio_hold` (UX-2291) fills all but one closed stdio fd with wrong-way /dev/null so an ungated make 4.4's `fifo:`
write end lands above 2. When the make instead uses a pair whose write fd is one it filled, F_GETFD passes, make
takes tokens and cannot write them back.

```text
as --hold, MAKEFLAGS " -j --jobserver-auth=3,2", fds 1+2 closed, pipe on 3 holding +++:   plain (0, +++)  held (2, drained)
same under GNUMAKEFLAGS, or getopt spellings (--jobserver-a=, --jobserver-auth 3,2, ...):   plain (0, +++)  held (2, drained)
```

The gated route has the same class: jsgate's read-only fd 2 for 4.2/4.3 with fds 1+2 closed skips a fd only when
`stdio_named` reads a pair naming it, and an escaped `--jobserver\-auth=3,2` after a dead fifo word is not read (Codex
on d79414f13: 4.3 rc 0 with `+++` kept before, rc 2 drained after; not re-measured here).

Reached on the `as --hold` route (no -jN, SUBPOOL off/widen) below an unwrapped `-jN` make with fds 1+2 closed.

Two fixes were tried and reverted, each a new High (UX-1905: back to the architect):

| fix | the High it opened |
|---|---|
| any pair word in MAKEFLAGS/GNUMAKEFLAGS/argv keeps its fd closed (42e4e77e2) | a dead `x` or `1,2` ahead of the live fifo word: 4.4.1 peak 12, make's text in the vault; argv 4.2/4.3 rc -11 |
| only MAKEFLAGS' last word (8aacb6d8e) | argv `-j4` makes make ignore the pair: 4.4.1's write end on fd 2, 8 jobs under -j4; 4.2/4.3 -O with fd 2 closed rc -11 |

Whether make uses a pair depends on its own parse (argv -jN, getopt spellings, GNUMAKEFLAGS): the lane W lesson.

## Decomposition

surfaces: `stdio_hold` (`tools/jobserver/client/token.c`), `bga_make_exec` (`wrappers/_common.sh`), jsgate's fd-2 fill
and `stdio_named` (`tools/jobserver/client/jsgate.c`)
input classes: 4.2.1, 4.3, 4.4.1; pair last, dead word ahead, argv -jN, GNUMAKEFLAGS, getopt spellings; -O modes;
fds 1+2, 0+1+2 closed
guards: the stdio-closed walk's held cells; an unwrapped `-jN` top over a held sub-make
track: judgement - decide at make's own call (as jsgate's lift does), not by reading make's flags

## Required Fix

A held make with stdio closed returns every token it takes, keeps a 4.4 `fifo:` write end above fd 2, and does not
crash 4.2/4.3 under -O, whichever auth make actually uses.

## Decision

```text
Route:     decide at make's own call, where jsgate is loaded; hold only where it is not.
           (1) jsgate fills a closed fd 2 for 4.2-4.3 (fds 1+2 closed) with /dev/null, read-only and always close-on-exec,
             whatever any word names, and answers make's `fcntl(2, F_GETFD)` with EBADF, the truth, only where make parses
             a pair: when its previous fcntl was an F_GETFD that succeeded (the pair's first fd), or output_init's lone
             F_GETFD of fd 1 right after its F_SETFL on fd 2 (fd 2 is the pair's first). Everywhere else fd 2 is open, as
             on main. `stdio_named` and its word readers go: no spelling is parsed.
           (2) `as --hold` and `relay` ask the probe before `stdio_hold`, only with two or more of fds 0-2 closed:
             jsgate answers `g` (gated), `l` (loaded in a GNU make, no pool) or `n`. On `g` or `l` nothing is filled,
             the lift and (1) serve make. With no answer (static, musl, preload off) the hold stays as it is.
Rejected:  - UX-2291's two parses, each a new High. - Leave fd 2 closed when unsure: 4.2-4.3 recurse under -O.
           - Built first, two passes with a new High (UX-1905): let the pair pass and send make's `+` on fd 2 back to
             the FIFO. A child has no such redirect, and with no /proc there is no way back. - Built second: fd 2 open
             only right after a closed fd 1. make's lock on fd 2, or a temp file on fd 1, comes between (pass 4).
Files:     tools/jobserver/client/jsgate.c, tools/jobserver/client/token.c, docs/design/jobserver-protocol.md
Size:      about 60 added, 60 removed
Guard:     tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py: the filing's cells
Mutation:  open always; EBADF always; output_init's look unknown; any call between refuses; the filler inherited
Class:     product
Invariant: a 4.2-4.3 with fds 1+2 closed uses a pair only if plain make would; no process but make sees the filler
Proof:     who asks F_GETFD of fd 2 (4.2.1 and 4.3 sources): STREAM_OK(stderr), right after a failed look at fd 1 or a
             temp file's F_SETFD, never a success; the parse, by `||` right after a success on `r,2`, right after
             output_init on `2,w` (no message comes between); the pair's own upkeep, unreached once it is refused.
           is this the filled make: getpid(); a re-exec starts with fd 2 closed and fills again.
           is jsgate in the make about to run: its own answer from that image, as UX-1859.
Residual:  a make jsgate cannot load in keeps today's hold: such a pair then loses its tokens (the filing), and UX-2390.
           A distribution that reorders those calls is not seen: `2,w` then costs CPU, no token.
Split:     one track with UX-2390, UX-2391 and UX-2392: one file
```

## Out of Scope

- jsgate's lift at make's own open, pipe and dup: it fills nothing.

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: the cells of both tables above, and an unwrapped
`-j4` top with fds 1+2 closed over a held `-Orecurse` sub-make, end as plain make with peak at most 4.

## Attacks

### Pass 1, on the Decision (breaker design pass, `8751dc170`)

Drivers in `/mnt/project-files/lane-w-round-258/attacks/`; none in the repo.

1. jsgate.c · the filler is inherited by 4.3's `+` sub-make and by a make that re-execs itself after remaking a makefile;
   fd 2 is then open, nothing is redirected and the tokens are lost (`s1.py`, `plus` and `remake`). **High.** Answered: an
   open read-only pipe on fd 2 with the filler's mark is refilled; `+++` back in all shapes.
2. jsgate.c · fd 3 opened read-only by the shell takes no byte back. **High.** Answered in the build: the FIFO is reopened
   O_RDWR through /proc; with no /proc it stays plain make's loss.
3. jsgate.c · a pair that reads fd 2 (`2,3`, `2,2`) polls /dev/null's end of file and spins. **Medium.** Answered: a pipe
   with its writer kept; 0.02 s of CPU.

### Pass 2, on the built code (breaker, `dfcd7ff5a`)

1. jsgate.c · the FIFO kept open for returns was also make's own pool: at its end an ungated 4.2.1 or 4.3 `-j4` with fds 1+2
   closed read to an end of file that never came (`hang.py`). **High.** Answered: no fd is kept, only the number and
   inode; the return opens it for one write.
2. jsgate.c · under a soft fd limit of 900 or less nothing could be kept, and the tokens were lost (`vaultrun.py`,
   `NOFILE=512`). **High.** Answered by the same, and the filler's writer goes below the limit as every gate fd does.
3. jsgate.c · a live pool on fd 2, named in argv or behind a backslash, was taken for the filler: peak 1, not 4.
   **Medium.** Answered: the filler carries a mark; no word is read.

### Pass 3, on the answers (breaker, `820fa8bb6`), and the redesign

1. jsgate.c · a `+` 4.4.1, or any client that checks its fds, below a filled 4.2.1 or 4.3 took the pair for open and lost
   the pool's tokens (`nest.py`, `cl.py`). **High**, the second pass with one: back to the architect. Answered by (1) above.
2. jsgate.c · with no /proc, or a FIFO of another user's, no token came back (`nest6.py`). **Medium.** Answered by the
   same: make reads none. Attack 2 of pass 1 was wrong that plain make loses them.

The architect's matrix over the new code: 2 versions, 5 pairs, 5 shapes, 4 -O modes, with and without /proc and `-j4`: 800
cells, no token lost, every rc 0, peak 1 without a `-j4` and 4 with it. Plain make ends rc -11 in 500 of them.

### Pass 4, on the redesign (breaker, `af6acfbd1`)

1. jsgate.c · under -O a job after one that wrote to stderr got no stderr and failed: make's output lock is an fcntl on
   fd 2 (`t.py`, `chain`). **High.** 2. With fds 0+1+2 closed the second of two such jobs failed: make's temp file sits on
   fd 1. **High.** 3. A `$(shell)` read while the makefile sits on fd 1 lost its stderr. **Medium.** Back to the
   architect; answered by turning the rule round: EBADF at the parse alone, checked against both sources. `t.py` now
   ends as main in all 24 cells, and the 800 are as before.

Pass 5, on that rule (`8ddabc88b`): nothing new. 1,920 cells of jobs, `$(shell)`, includes and sub-makes writing to stderr
end as on main (`w.py`); every pair naming fd 2 refused; signals and a pause between make's two looks lose no byte.

## Outcome (round 258, 2026-12-23) — 🟢 Done

**Premise:** held, on 4.2.1, 4.3 and 4.4.1.

### The gap and the close, measured

`3,2` with fds 1+2 closed and `+++` on 3, held (`as --hold`) and as is, in MAKEFLAGS, behind a backslash past a dead fifo
word, as a getopt prefix and in GNUMAKEFLAGS: main drains the pool on the held route in every spelling (rc 2); now rc 0
and `+++` untouched in all 24 cells: 4.2.1 and 4.3 refuse the pair, as plain make does. Below them (`nest.py`, `cl.py`):

```text
                     built first           this commit    main, plain make
a `+` 4.4.1          rc 2, 0 of 3 back     rc 0, 3        rc 0, 3
a `+` other client   2 of 3 back           refused, 3     refused, 3
no /proc             rc 2, 0 of 3 back     rc 0, 3        rc 0, 3
-Orecurse, no -jN    rc 0                  rc 0           plain make: 4.3 crashes, 4.2.1 never ends
```

### Mutations verified red and reverted (11)

| mutation | reddened |
|---|---|
| the hold taken whatever the probe says; `l` read as no answer | the held pair cells |
| fd 2 always answers for the filler | the pair cells |
| fd 2 always answers closed; a failed look counted as a success | the -O cells and the held sub-make |
| output_init's look at fd 1 unknown | the pairs that read fd 2: a core spun |
| the lock on fd 2 taken for its flags; any call between refuses | a job under -O keeps its stderr |
| the filler inherited | the client below; a gated make's own fds |
| fd 2 answers closed though nothing filled it | a live pool on fd 2 |
| `fcntl64` not exported | its own cell |

### Deviation

No part of the first build's redirect is left. A make jsgate cannot load in keeps the old hold and its loss, as decided.
