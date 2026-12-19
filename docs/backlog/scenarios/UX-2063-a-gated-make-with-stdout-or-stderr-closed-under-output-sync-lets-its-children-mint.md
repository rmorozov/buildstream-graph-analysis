# UX-2063: a gated make with stdout or stderr closed, under output sync, lets its children mint

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2059 | **Found by:** round 219 breaker design pass 4, 2026-12-13 (breakE/NOTES4.txt); round 219 breaker build pass 2 on 12aeea926, 2026-12-13: (a) a stale or unclean auth word ahead of ours, e.g. MAKEFLAGS ` --jobserver-auth=fifo:/tmp/gone-GMfifo1 --jobserver-auth=fifo:/proc/self/fd/700`, stops the fill; with fds 1-2 closed, 4.4.1 writes "make: *** ... Error 2" into its pool: tokens 35/3; (b) a make under `bga-token relay` (no preload) with fds 1-2 closed: 4.4.1 peak 12, tokens 35/3, on base too; both pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the guard is the closed-stdio cell of the trust-rule walk with every `-O` mode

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

Lane S, round 233: one design for UX-2063 (both Found by routes), UX-2290..2296. Decided at make's own call, never
predicted from its flags. Cells: `laneS-round-233/cells-*.txt` (project files), probe `probe_cells.py`, 482 cells.

```text
Route:     (1) In-make lift (jsgate). The constructor records which of fds 0-2 are closed (g_lift; GNU make
               images only) and fills none of them. pipe, pipe2, open, open64, openat, openat64, __open_2,
               __open64_2 and dup forward to RTLD_NEXT; a result on a g_lift fd that fstat calls a FIFO moves to
               the lowest free fd >= 3 (not an auth-named one, dup_from), FD_CLOEXEC kept, the low fd closed.
               make stores the number it is handed, so the pool, its 4.4 `fifo:` open and its dup never sit on
               stdio, and the stdio fd stays closed: STREAM_OK, a recipe's write and make's diagnostics all see
               EBADF as with no bga.
           (2) The gate's own fds. spawn()'s relay-side ends (socketpair, done, st, life) move above 2: with no
               fill they took fd 2, and relay_exec's "a closed 2 gets /dev/null" overwrote ctl (4.4.1 fds 1+2:
               peak 1, the relay never answered).
           (3) make 4.2-4.3's -O recursion. With fds 1 and 2 both closed, any message under -O recurses through
               setup_tmpfile until the stack overflows (SIGSEGV; plain 4.3 `make -Otarget`, no -j: rc 139;
               with -jN and no message: rc 0). fd 2 then gets /dev/null opened O_RDONLY: F_GETFD answers, so
               check_io_state sees stderr usable, and every write still fails EBADF.
               - jsgate: image 4.2-4.3 (no "jobserver-style"), O_CLOEXEC, skipped when any pair word of
                 MAKEFLAGS, GNUMAKEFLAGS or argv may name fd 2 (an unclean pair counts as naming it; a `fifo:`
                 word is never opened by 4.2-4.3).
               - relay_main's child, before its exec: not O_CLOEXEC (make itself must hold it), any version.
                 For 4.4.1 it also keeps the pool's write end off fd 2: 4.4 opens `fifo:` O_RDONLY then
                 O_WRONLY onto the lowest free fds, so with 1+2 closed the write end sat on fd 2 and make's own
                 stderr lines were tokens (Found by (b), UX-2291).
           (4) Removed: the UX-2059 fill and its predictor (stdio_free, clean_auth's `fifo:` walk). Nothing
               reads make's flags to place a pool, so UX-2292, 2294, 2295, 2296 have no surface left.
Rejected:  - Any fill of fds 1-2 decided before main: the four round-228 passes (make's parse is not jsgate's).
           - A writable /dev/null on fd 1: a recipe's write under -O then succeeds (UX-2293).
           - O_RDONLY /dev/null on fd 1 for the relay: make's close_stdout reports the failed write, rc 0 -> 2
             on every relayed 4.2.1/4.3/4.4.1 make that prints with fds 1+2 closed (6 talk cells).
           - The relay handing a pair when stdio is closed: plain lines mint (round 228 pass 1).
           - Lifting regular files too: tmpfile/mkstemp are libc-internal opens, and plain make puts them there.
Invariant: make's pool (pipe, `fifo:` open, dup of either) never holds fd 0, 1 or 2 in a gated make; a relayed
           make with fds 1+2 closed holds a read-only fd 2; no other stdio fd is opened for make.
Proof:     - "Does the lift reach the width cells?" protoA vs main, 3 versions x 6 close sets x 3 -O modes x 2
             lines, gated by a clean or a dead word: every `+` cell (and every 4.4.1 plain-line cell) peaks <= 4,
             vault +++ back. Main: 4.2.1/4.3 dead-word fd 0 peak 9, fds 1|2|1+2 peak 12; 4.4.1 1+2 peak 12.
           - "Does the relay's fd 2 close 2290/2291/(b)?" relay 4.2.1/4.3 fds 1+2 under -O: rc 139/137 -> 0,
             peak 4; 4.4.1 fds 1+2 -Orecurse peak 12 -> 4; $(info)/$(warning) talk, no -O: peak 12 -> 4, rc 0.
           - "Recipe parity?" `@echo x;` with fd 1 or 1+2 closed, -O none/target/line/recurse: rc 2 on all
             three versions, both routes. Plain 4.2.1/4.3 `-j4 -O*` gives rc 0 only because its own pipe lands
             on fd 1 and enables sync (plain `-Otarget` alone: rc 2).
           - "Spin cells?" UX-2295 (backslash) and UX-2296 (-C sub, relative): 2.88 s CPU -> 0.06-0.07, the
             plain arm's, "cannot open jobserver" as plain; 2292, 2294, `-- X=fifo:`, /proc/<pid>/fd vault: plain.
           - Unchanged by design: 4.4.1 fds 1+2 `-Otarget` plain line rc 2 ran 0, the plain arm's too;
             4.2.1/4.3 plain-line sub-makes mint on main and here (no pool reaches a plain line before 4.4).
Files:     - tools/jobserver/client/jsgate.c (fill 596-610 out; lift + wrappers before same(); spawn 782-800;
             stdio_named beside clean_auth; header Trust paragraph)
           - tools/jobserver/client/token.c (relay_main's child, 1085-1095)
           - tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py (gated + relayed cells)
           - tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (UX-2059 fill guards reread)
Size:      ~160
Guard:     the stdio-closed file: gated (clean and dead word) and relayed, 4.2.1/4.3 `+` and 4.4.1 both lines,
           fds 0|1|2|1+2|0+1+2 under -O none/target/recurse: peak <= 4, vault back, rc 0; recipe rc 2 under each
           -O mode; the talk cell; the four spin cells CPU < 0.5 s with rc equal to plain; the gate's ctl above 2.
Mutation:  (1) lift returns fd unchanged; (2) spawn keeps sv[1] low; (3) drop the fd 2 open in jsgate; (4) drop it
           in relay_main; (5) open fd 2 O_WRONLY instead.
```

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
