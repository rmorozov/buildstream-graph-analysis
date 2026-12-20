# UX-2063: a gated make with stdout or stderr closed, under output sync, lets its children mint

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2059 | **Found by:** round 219 breaker design pass 4, 2026-12-13 (breakE/NOTES4.txt); round 219 breaker build pass 2 on 12aeea926, 2026-12-13: (a) a stale or unclean auth word ahead of ours, e.g. MAKEFLAGS ` --jobserver-auth=fifo:/tmp/gone-GMfifo1 --jobserver-auth=fifo:/proc/self/fd/700`, stops the fill; with fds 1-2 closed, 4.4.1 writes "make: *** ... Error 2" into its pool: tokens 35/3; (b) a make under `bga-token relay` (no preload) with fds 1-2 closed: 4.4.1 peak 12, tokens 35/3, on base too; both pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py, tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py, tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py

## Motivation

A gated make whose fd 1 or 2 is closed mints its own pool onto that fd; output sync (`-Orecurse`) replaces it in
each child, so the children's auth names a log pipe, is refused, and their `-j8` mints. Breaker `h2.py closefds=1`
(or 2) `oj="-j8 -Orecurse" k=2 plus=+ jobs=6 pool=4`, gate verified loaded: 4.3 peaks 12 on main and on lane E's
fix6, for fd 1 and fd 2; 4.2.1 peaks 12 with fd 1 closed. Controls peak 4: 4.4.1, stdio open, gateless, no `-O`.
UX-2059's design fills a closed fd 0 with /dev/null in a gated make (stdin closed: 9 -> 4); filling fds 1 and 2 was
rejected because a recipe's write to a closed stdout would then succeed (rc 0 where plain make gives rc 2).

## Decomposition

surfaces: jsgate.c's constructor (fd filler), the pool's placement in make
input classes: fd 0, 1, 2 closed, singly and together; `-O` none, line, target, recurse; make 4.2.1, 4.3, 4.4.1
guards: closed-stdio cells of the trust-rule walk, gate verified loaded
track: judgement - move make's pool off fds 0-2 without changing what a recipe's own stdio does

## Decision

Lane S, round 233: one design for UX-2063 (both Found by routes) and UX-2290..2296, decided at make's own call.
Revised after the architect review and breaker pass 1. Cells: `laneS-round-233/cells-protoB*.txt` (project files).

```text
Route:     (1) In-make lift (jsgate). The constructor records which of fds 0-2 are closed (g_lift; GNU make images)
               and fills none for that purpose. pipe, pipe2, open, open64, openat, openat64, __open_2, __open64_2
               and dup forward to RTLD_NEXT (the hook, preloaded first, still sees every open); a result on a g_lift
               fd that fstat calls a FIFO moves by dup_from(fd, 3) (never an auth-named fd), FD_CLOEXEC kept, the
               low fd closed. make keeps the number it is handed, so its pool, its 4.4 `fifo:` open and a dup of
               either never sit on stdio, and that stdio fd stays closed. Fails open: no free fd >= 3 leaves plain
               make's placement.
           (2) The gate's own fds: spawn()'s relay-side ends (socketpair, done, st, life) move above 2. With no
               fill they took fd 2, and relay_exec's "a closed 2 gets /dev/null" overwrote ctl (4.4.1 fds 1+2:
               peak 1, the relay never answered).
           (3) make 4.2-4.3's -O recursion: with fds 1 and 2 both closed, any message under -O recurses through
               setup_tmpfile until the stack overflows (plain 4.3 `make -Otarget`, no -j: rc 139). jsgate, for an
               image with no "jobserver-style", gives fd 2 /dev/null opened O_RDONLY, O_CLOEXEC: F_GETFD answers,
               writes fail EBADF. The one flag read left: skipped when any pair word of MAKEFLAGS, GNUMAKEFLAGS or
               argv may name fd 2 (an unclean pair counts; 4.2-4.3 never open a `fifo:` word).
           (4) Ungated makes (token.c stdio_hold: relay_main's child, `as --hold` from bga_make_exec). make 4.4
               opens `fifo:` read end then write end onto the two lowest free fds, so with two of 0-2 closed the
               write end sat on stdio and make's own lines were tokens (Found by (b), UX-2291, breaker pass 1 #1:
               0+1, 0+2). With two or more closed, all but one get /dev/null the wrong way round (0 write-only,
               1-2 read-only), inherited, so make itself holds them; the one left closed is 1, else 2. The read end
               may take it; the write end lands above 2. The same fd 2 ends 4.2-4.3's recursion there (UX-2290,
               and the no -jN `as` route, pass 1 #3). A -jN gated `as` holds nothing: (1)-(3) do; a no -jN one holds first.
           (5) Removed: the UX-2059 fill, stdio_free and clean_auth's `fifo:` walk. 2292, 2294, 2295, 2296 lose
               their surface: nothing reads a `fifo:` word to place a pool.
Rejected:  - Any fill of fds 1-2 decided before main from make's flags: the four round-228 passes.
           - A writable /dev/null on a stdio fd: a recipe's write under -O then succeeds (UX-2293).
           - Read-only /dev/null on fd 1 for ungated makes: close_stdout reports the failed write, rc 0 -> 2 on
             every relayed make that prints with fds 1+2 closed (6 talk cells).
           - stdio_hold on the gated `as`: 4.4.1 fds 1+2 `echo x >&2` under -O rc 2 -> 0; the lift needs none.
           - The relay handing a pair when stdio is closed: plain lines mint (round 228 pass 1).
           - Lifting regular files: tmpfile/mkstemp are libc-internal opens, and plain make puts them there too.
Class:     product (R4 capture correctness), all eight rows.
Split:     C1 UX-2291 + UX-2290 (token.c stdio_hold, wrapper `--hold`); C2 UX-2063 (jsgate: lift, spawn, fd 2,
           fill and predictor out, UX-2059 guards reread); C3 UX-2293; C4-C7 UX-2292, 2294, 2295, 2296, one guard
           cell each, each with its own mutation.
Question:  which state says "this fd is make's pool"? The g_lift bit set at the constructor plus fstat S_ISFIFO at
           the return of make's own call - read after make chose, never before.
Invariant: in a gated GNU make, make's pool (pipe, `fifo:` open, dup of either) never holds fd 0, 1 or 2, and the
           only stdio fd opened for it is fd 2 read-only (4.2-4.3, fds 1+2 closed, no pair word naming 2). In an
           ungated make with two or more of 0-2 closed, the pool's write end never holds 0-2; its read end may.
           The gate's own fds never take 0-2.
Proof:     - Width: protoB vs main, 3 versions x 6 close sets x 3 -O modes x 2 lines, gated (clean, dead word) and
             relayed: every `+` cell and every 4.4.1 cell peaks <= 4, vault +++ back; main: dead-word fd 0 peak 9,
             fds 1|2|1+2 peak 12, 4.4.1 1+2 peak 12, relayed 4.4.1 talk 0+1/0+1+2/0+2 peak 9-12.
           - Crash: relayed and `as` 4.2.1/4.3 fds 1+2 under -O: rc 139/137/-11 -> 0.
           - Recipe: `@echo x;` with fd 1 or 1+2 closed, -O none/target/line/recurse: rc 2, three versions, both
             routes (plain 4.2.1/4.3 `-j4 -O*` gives 0 only because its own pipe takes fd 1). `echo x >&2`:
             gated equals plain on all cells.
           - Spin: 2295, 2296 2.88 s -> 0.07 s CPU (plain 0.06-0.07, "cannot open jobserver" as plain).
           - Unchanged: 4.4.1 1+2 `-Otarget` plain line rc 2 ran 0 (plain too); 4.2.1/4.3 plain-line sub-makes
             mint (no pool reaches a plain line before 4.4).
Files:     - tools/jobserver/client/jsgate.c (fill and stdio_free out; lift + wrappers; spawn; stdio_named;
             header Trust paragraph 27-29)
           - tools/jobserver/client/token.c (stdio_hold before child_flags; relay_main's child; as_main --hold)
           - tools/jobserver/client/wrappers/_common.sh (bga_make_exec: `as --hold`)
           - tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py (the walk)
           - tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (UX-2059 guards: docstrings at
             1129/1209 reworded; FD0_SPELLINGS/FD0_CELLS, 1140 and 1228 cut to one `0,3` and one `3,k` cell)
           - tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py (RLIMIT_NOFILE cells)
Size:      ~220
Guard:     the stdio-closed file: gated (clean, dead word) and relayed, 4.2.1/4.3 `+` and 4.4.1 both lines, fds
           0|1|2|0+1|0+2|1+2|0+1+2 under -O none/target/recurse: peak <= 4, vault back, rc 0; talk cells; recipe
           stdout rc 2 and stderr `echo x >&2` cells under each -O mode; no -jN `as` crash cell; the spin cells
           CPU < 0.5 s, rc as plain; auth `3,2` with fds 1+2 closed on 4.3 (fd 2 untouched); the soft-limit cell.
Mutation:  (1a) pipe/pipe2 return unlifted; (1b) open/openat unlifted; (1c) dup unlifted; (2) spawn keeps sv[1] low;
           (3) drop jsgate's fd 2 open; (3b) drop `!(stdio_named & 4)`; (4) stdio_hold does nothing; (4b) stdio_hold
           keeps fd 0 instead of fd 1; (5) open fd 2 O_WRONLY; (6) restore the fd 1 fill; (7) restore the fd 0 fill.
```

## Attacks

Breaker pass 1 (opus, medium) on protoA, 2026-12-19, notes in `laneS-round-233/attacks.md`: 0 new High.

| # | finding | answer |
|---|---|---|
| 1 | High, pre-existing: relayed 4.4.1 with fds 0+1, 0+2, 0+1+2 closed puts the write end on stdio; make's lines are tokens (peak 9-12) | Route (4): stdio_hold over any two closed; talk2 cells peak 4 |
| 2 | Med, new: relayed 4.4.1 fds 1+2 under -O, `echo x >&2` rc 2 -> 0 (the read-only fd 2 enables sync) | kept, relay only: the alternative (fd 1) costs rc on every printing make; filed UX-2390 |
| 3 | Med, pre-existing: no -jN goes through `as`, 4.2.1/4.3 fds 1+2 -O rc -11 | `as --hold` from bga_make_exec; rc 0 |
| 4 | Low: relayed 4.4.1's read end on fd 1 | Invariant reworded: write end never on 0-2 for ungated makes |
| - | out of lane: a dead pair as the last auth word peaks 8 on every close set | filed UX-2391 |

Architect review: route (4) of protoA still read flags (stdio_named) - stated in (3); lift used raw F_DUPFD - now
dup_from; stdio_free left in - removed; EMFILE - fails open; Class/Split/Question added; per-wrapper mutations.

Breaker build pass (opus, medium) on 0ef09568b, notes in `laneS-round-233/attacks-build.md`: 0 new High.

| # | finding | answer |
|---|---|---|
| 1 | Med, new: `as --hold` (no -jN) 4.4.1 fds 1+2 -Otarget/-Oline, `echo x >&2` rc 2 -> 0 | UX-2390's class; its Motivation names the route |
| 2 | Low, new: `__open_2` called `open` via the PLT; the hook ahead now recorded fortified opens (unique 1 -> 2) | forwards to glibc's `__open64_2`: unique 1 |
| 3 | Low, new: the same skipped fortify's O_CREAT-without-mode abort (rc 134 -> 0) | the same fix: rc 134 |

## Required Fix

A gated make's pool never lands on fds 0-2, on any route that mints it: the jsgate preload, a `bga-token relay` make
with no preload (Found by (b)), and an unsure auth word ahead of ours (Found by (a)); and a recipe writing to a closed
stdout or stderr still fails as with plain make.

## Out of Scope

- A sandbox with no /dev/null: declined, bst always provides one.

## Acceptance Test

The closed-fd-1 and closed-fd-2 cells under `-Orecurse` peak at 4 with the gate verified loaded on 4.2.1 and 4.3, and
a recipe `echo x` with stdout closed ends rc 2 as with plain make.

## Notes

- 2026-12-13 (round 219): UX-2059's fill (131689e68) closes the gated clean-auth cells: peak 12 -> 4, and 4.4.1 tokens
  35/3 -> 3/3, across all close sets and `-O` modes (guard:
  `test_a_gated_make_with_stdio_closed_keeps_its_pools_width`). Both cases in Found by remain; the row stays open.
- 2026-12-18 (round 228, held for a design round): four answers, each attacked by the breaker, each opened a new High,
  because jsgate predicts the path make will open before make has parsed its flags. (1) The relay hands a pair when a
  stdio is closed: relayed plain lines mint, peak 12 (reverted; the -Orecurse fds 1+2 cell is `UX-2291`). (2) A dead
  `fifo:` word kept and filled, the fill undone if a kept path resolves after it (`08c9cfbf4`): fixed the 9 gated
  cells; a relative word under `-C` spun 1.42 s; made unsure, every relative dead word lost the fill (27 of 36 cells).
  (3) The architect's last-word route (`ca78852a9`): getopt's `-o X`, the first-word rule and newlines hide make's
  real last word, 4.4.1 spins. (4) Walk every absolute word (`bfb722356`): a live vault behind `/proc/<pid>/fd` or a
  `-- X=fifo:/dev/stdout` variable undoes the fill, 4.2.1/4.3 peak 12; a blank inside an argv path is missed. The
  guard cells of (2)-(4) are in `bfb722356`'s guard file. Route for the design: decide at make's own `open()` of its
  auth path (jsgate is already in make), not before `main`. Related: `UX-2292`, `UX-2294`..`UX-2296`.

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** held — on b9c799cbc's jsgate a gated make past a dead word with fds 1|2 closed peaks 12, and fds 1+2
under -Otarget ends rc -11; built as the Decision's Route (1)-(3), (5); (4) is UX-2291/UX-2290's commit.

### The gap, measured

jsgate.c at b9c799cbc, this commit's tests (the stdio file and the two soft-limit cells), `--tb=line`:

```text
('gated, dead word', '4.2.1'|'4.3', '+', -Orecurse, fds 1|2|0+1|0+2|1+2|0+1+2)  rc 0, peak 12, ran 12  (12 cells)
('gated, dead word', '4.2.1'|'4.3', '+', -Otarget, fds 1+2|0+1+2)               rc -11, ran 0         (4 cells)
('gated, dead word', '4.4.1', '+'|'', -Orecurse, fds 1+2)                       rc 0, peak 12         (2 cells)
('gated, clean', '4.4.1', '', -Otarget, fds 1+2|0+1+2)  rc 0, ran 12 (plain make: rc 2, no job)
24 gated cells: a wrapped make's probe said `gate 1` ({'gate 0', 'gate 1'})
`echo x >&2`, fds 2|1+2: rc 0 in 12 cells (the writable fd 2 fill; plain make rc 2)
soft limit 64, one fd free: gated 4.3 rc 2 "creating jobs pipe: Too many open files", 4.4.1 rc 2 "init jobserver pipe"
61 failed, 258 passed in 140.11s
```

### After

jsgate: `g_lift` records the stdio fds closed at a GNU make's start; pipe, pipe2, open, open64, openat, openat64,
__open_2, __open64_2 and dup forward to RTLD_NEXT and a FIFO result on a g_lift fd moves by `dup_from(fd, 3)`,
FD_CLOEXEC kept, failing open; spawn's relay-side ends move above 2; 4.2-4.3 with fds 1+2 closed and no pair word
naming 2 get fd 2 read-only on /dev/null. The fill, `stdio_free` and clean_auth's `fifo:` walk are gone. UX-2059's
guards reread: FD0_SPELLINGS cut to one `0,3` cell, `3,K` to `3,1`, two docstrings reworded.

```text
python3 -m pytest -n 3 -q <stdio file> <trust file::soft-limit cells> <minted file: the 7 UX-2059 stdio tests>
355 passed in 160.47s
python3 -m pytest -n 3 -q <trust file> <minted file>       (whole)
424 passed in 257.60s (0:04:17)
```

### Mutations verified red and reverted (11), on the 355-test selection above

| # | mutation | reddened |
|---|---|---|
| (1a) | pipe/pipe2 return unlifted | 112 failed, 243 passed |
| (1b) | open/openat unlifted | 11 failed: gated 4.4.1 -Orecurse/-Otarget fds 1+2, 0+1+2 cells, the stand-in, minted 4.4.1 -Orecurse |
| (1c) | dup unlifted | 4 failed: the stand-in, fds 0, 1, 2, 0+1+2 |
| (2) | spawn keeps sv[1] low | 30 failed: gated fds 0+2 and 1+2 cells peak 1 (the relay never answers) |
| (3) | drop jsgate's fd 2 open | 30 failed: gated 4.2.1/4.3 -O fds 1+2, 0+1+2 rc -11; stderr -O cells; fd 2 cells |
| (3b) | drop `!(stdio_named & 4)` | 1 failed: `3,2` with fds 1+2 closed |
| (5) | fd 2 O_WRONLY | 2 failed: `holds no stdio fd but a read-only fd 2` 4.2.1, 4.3 |
| (6) | restore the fd 1 fill | 11 failed: 4.4.1 plain -Otarget, fds 1+2 cells, `3,1`, the soft-limit pair, stand-in fd 1 |
| (7) | restore the fd 0 fill | 3 failed: `0,3`, the stand-in fds 0 and 0+1+2 |
| open | the lift fails closed (`close(fd); return -1`) | 2 failed: the soft-limit cells with no fd to lift to |
| (8) | `__open_2` back to `open(path, flags)` | 2 failed in `test_jsgates_fortified_open_is_glibcs_own.py`: rc 0, unique=2 |

(1c), (2) and (5) passed the Decision's walk alone (348 passed each): make takes no dup of its pool on these
builds, a relay that never answers leaves peak 1 inside `<= 4`, and a write to fd 2 fails or succeeds into /dev/null
with the same rc. The stand-in, the `peak > 1` bound and the fd-2 flags cell were added for them.

### Deviation from the Required Fix

None in behaviour. The guard adds three cells the Decision's Guard line does not name (stand-in GNU make, make's fd 1-2
table, peak > 1); the test at ~1140 kept with its docstring reworded; gated 4.4.1's plain line under -Otarget with fds
0+1+2 ends rc 2 like fds 1+2 (plain make 0, its own FIFO on fds 0-1).
The Acceptance's clean-route -Orecurse fd 1/2 cells pass on the pre-lift jsgate too (14 passed); the gap is the
dead-word route's (96 failed). UX-2059's FD0_SPELLINGS cut to one `0,3` cell and `3,K` to `3,1` (Files line).
