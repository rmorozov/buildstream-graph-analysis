# UX-2059: a stale auth naming a caller's pipe passes the trust rule, and its bytes become tokens

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1856 | **Found by:** round 213 breaker review-fix pass 2026-12-12 (break-2054 t15, pipe34) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py, tests/unit/test_the_doctor_names_each_refusal.py, tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py, tests/unit/test_a_wheel_carries_its_hook_prebuilt_or_compiles_it.py, tests/unit/test_a_minted_pools_books_hold_under_every_fault.py, tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py

## Motivation

The trust rule (jsgate.c `reopen()`, token.c `token_check`) accepts a named fd pair when both are one FIFO inode. A
pipe is one: a stale `--jobserver-auth=5,5` naming the write end of a caller's log pipe passes. With BGA_TOKEN set
the relay takes that pipe as its vault. Breaker t15 (six 0.2 s jobs, `make -s -j2`, `echo logged-$@ >&5`, a slow
reader) on upstream 4.3 and 4.2.1, 2 of 2 runs: the log reads `-t0 ... logged-t5 deggol` - six bytes taken as tokens
and written back reversed - and the six jobs end in 0.05 s against 0.41 s ungated: six slots minted under `-j2`.
Main 3098c5c0c is byte-for-byte the same, so it predates round 213. `bga-token check` on that fd prints
`verdict trusted` on both. This breaks J1 and lose-not-mint for a caller's own descriptors.

UX-2054's mark check added `R == W` implies `O_RDWR`, which closes the single-fd pipe case for the mark but not
`3,4` naming two write ends of one pipe (`3>&1 4>&1 | cat`): EBADF on 4.2.1/4.3 under a width, rc 0 ungated.

## Decomposition

surfaces: jsgate.c `reopen()` and the UX-2054 mark check; token.c `token_check`
input classes: R == W and R != W; FIFO opened O_RDWR, pipe write end, pipe pair, two write ends of one pipe; BGA_TOKEN set or not; make 4.2.1, 4.3, 4.4.1
guards: t15 and pipe34 as cells; `bga-token check` verdict on each class
track: judgement - one rule in three places, so the mark, the vault and the check cannot disagree

## Required Fix

One trust rule, shared: R readable and W writable by access mode; R == W only when O_RDWR. A caller's pipe is never
read as a pool.

## Decision

Revised after breaker passes 1-3 (H1; L1, L3; pass 3's stdin-closed High). Prototypes, built from
laneE/fix6/tools/jobserver/client: bin/bga-token-fix6 and laneE/fix6g/jsgate.so, a name the `gate` verb accepts.

```text
Route:     tools/jobserver/client/trust.h holds two pure predicates (no libc call, so jsgate's -nostdlib build links
           them):
           - `pool_same(&sr, &sw)`: both FIFO, one inode. Only the attach relay asks this: its `relay --attach` spec
             goes through attach_check (parse, fstat, pool_same), then vault_open's O_RDWR reopen. jsgate names that
             spec from the fd make wrote its seed to, a write end (H1).
           - `pair_trusted(r, w, &sr, &sw, flr, flw)`: pool_same, neither O_PATH, R not O_WRONLY, W not O_RDONLY,
             and R == W only when O_RDWR. No fd number is special: a real pool on 0-2 is trusted. It is used by
             token_check (new verdict `wrong end`, appended to REFUSAL), by jsgate's reopen() and by the UX-2054
             mark check.
           jsgate's constructor, in a GNU make, opens /dev/null O_CLOEXEC onto each closed fd 0-2 (0 read, 1 and 2
           write) first, unless an auth make may read names it or cannot be read cleanly (breaker pass 5). make's
           own pool then lands above stdio: no stdin it hands a child replaces it, no diagnostic of its own writes
           into it. Its children still find those fds closed. prebuilt's stamp and find(), and token_fault's cache key, hash trust.h.
           pyproject ships client/*.h.
Rejected:  - One predicate for both: H1, every gated make on one slot.
           - jsgate passing the read end: 4.4.1's fifo pool is one fd.
           - The same text in both C files plus a text-equality test.
           - jsgate exec'ing `bga-token check`.
           - Refusing fds 0-2 (fix5): the pool make 4.3 mints on `0,3` is refused for its children, which keep -j8
             and mint 8 each: peak 12, pool 4 (pass 3).
           - Filling fd 0 alone (pass 5 overturns the earlier rejection of 1 and 2: O_CLOEXEC, a recipe's `echo` to a
             closed stdout reads rc 2 gated and plain without -O on all three makes; 4.4.1 under -O: see Deviation).
           - Refusing a direct `relay --attach` on a caller's own pipe: the verb is jsgate's, and a caller that runs it
             by hand on its own descriptor has named it as a pool. Residual, as on main.
Files:     tools/jobserver/client/trust.h (new); tools/jobserver/client/token.c (400-440, attach 1146-1150);
             tools/jobserver/client/jsgate.c (209-232, 503-527, header 16-25); tools/native_trace/prebuilt.py
             (296-309, 335); tests/token_fault.py (73); pyproject.toml (184); docs/guides/cli.md (1476);
             docs/design/jobserver-protocol.md (32);
             tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py (t15, pipe34; BGA_TOKEN kept);
             tests/unit/test_the_doctor_names_each_refusal.py (`wrong end`, a real pool on fd 0, O_PATH);
             tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (gated peak, stdin closed)
Size:      150
Guard:     Every gated cell first asserts that `bga-token gate make -- MAKE` exits 0 with the cell's LD_PRELOAD under
           a fifo pool. A misnamed or unbuilt gate fails there, not as a relay reading. Where the wrapper reaches its
           gate branch, the cell also counts its gate verdicts.
           - Gated wrapped `make -j8` on 4.2.1, 4.3 and 4.4.1, pool 4, 12 jobs of 0.4 s: peak exactly 4 within
             2.5 s, gate yes 1/1, no "cannot attach" (fix6: 4 in 1.4 s on all three).
           - Stdin closed, gated, two `+` lines of 6 jobs, 4.2.1, 4.3 and 4.4.1: peak <= 4, 12/12, vault 3/3,
             gate yes 3/3 (fix6: 4 in 3 of 3 runs on each; main: 9 on 4.2.1 and 4.3, gate yes 1, no 1).
           - Absolute and wrapped 4.3 and 4.2.1 under jsgate, BGA_TOKEN set: t15 keeps the log intact in >= 0.6 s;
             pipe34 gives rc 0 (main: t15 reversed in 0.46 s; pipe34 rc 2).
           - `bga-token check` says `wrong end` for a write-only R == W, two write ends, a read-only R == W, fd 0
             a write end as R, and O_PATH; `trusted` for an O_RDWR FIFO, a pipe's r,w, and a real pool on fd 0.
           - prebuilt find() returns None when only trust.h changed.
Mutation:  - The attach through pair_trusted: the gated peak reads 1.
           - The fd 0 filler dropped: the stdin-closed cell reads 9 on 4.2.1 and 4.3 (laneE/mut1g), gate yes 1/2.
           - `r > 2 && w > 2` back in pair_trusted: `check` on a real pool at fd 0 reads `wrong end`, against the
             shell's T (UX-2012's walk).
           - pair_trusted back to inode-only: t15 reversed, pipe34 rc 2.
           - trust.h dropped from the stamp: the find() cell.
Class:     product
Invariant: lose-not-mint for a caller's descriptors; the mark, the vault and the check never disagree; a gated make
           keeps its pool's width. UX-2012's walk reads every verdict and each gated cell's peak.
Proof:     "may this auth be read as a pool?" -> fstat and the status flags of the inherited description, in jsgate's
           constructor before main (single-threaded) and in the relay before its fork. "Is this make's own pool?" ->
           the inode of the fd jsgate saw make write its seed to. "Where does make put its own pool?" -> on the
           lowest free fds at its pipe(). The constructor alone writes fd 0 before main, and only when it is closed.
           Main's 9, traced: the top gated 4.3 mints `0,3`. Its first `+` child inherits fd 0 and is gated. make dups
           its stdin pipe onto the second child's fd 0, so `-ef` fails there, the auth is refused, and -j8 mints 8.
           Residual: a caller's O_RDWR FIFO (UX-2054).
Split:     track C (opus medium). It merges before track W. The stdin-closed cell does not force the order (W alone
           reads 9, as main does), but W's verdicts must match trust.h.
Question:  none
```

Revised under UX-1905 (round 219, breaker pass 2 on 8ac247273: the top relay's held tokens go to /dev/null). The
route moves from jsgate's filler to the token client: no fd a token verb owns may sit on 0-2, whoever exec'd it.
The breaker's design attack (`## Attacks`, pass 6) and pass 7's holds are folded in.

```text
Route:     token.c gets `above_stdio(fd)`: an fd on 0-2 moves up with F_DUPFD_CLOEXEC 3 and the old one closes.
           - vault_open returns through it. That covers attach's own pool and vault, relay_main's vault, run, dtlto
             and check.
           - relay_main's `r.own = open(fdpath)` goes through it too, and so do L's ends when the move to 900
             fails (a soft limit under 901): life[1] and life[0]. L is made before the sub-pool is offered; if
             either end cannot leave 0-2, the relay builds no sub-pool and runs the command uncapped in the parent
             pool (`jobserver unavailable`), never a tail with L lost.
           - relay_main's pipe: when either end's low_fd_moved fails, both ends close (one left on 2 is the child's
             stderr).
           - attach_main moves --ctl, --done and --life through it once attach_check has passed (ar and aw are open,
             so no move lands on them); a -1 returns 2 before `r` is written.
           above_stdio closes the fd it could not move and returns -1; every caller then fails closed.
           After this, quiet_stdio's targets (0-2) name no fd the process owns. say() on fd 2 never writes into a
           pool. jsgate.c is unchanged.
Rejected:  - Layer 1, relay_exec filling 0-2: it covers jsgate's exec alone. The wrapper and a recipe's `run` reach
             the same shape with fd 2 closed: the vault lands on 2 and say() writes its line into the pool (J1,
             read, not measured). It is also a second fix in the -nostdlib file.
           - quiet_stdio skipping owned fds: the pool stays on stdio, where say() and a child's stdio reach it, and
             the skip list must keep step with every verb.
           - One /dev/null fill of 0-2 at main(): check with stdout closed would exit 0, not 3 (an unread verdict).
             A CLOEXEC-less fill would break J3' (a closed stdio stays closed for whatever reads it).
Files:     tools/jobserver/client/token.c (above_stdio by vault_open; vault_open; relay_main's pipe, r.own and L;
             attach_main after its usage checks);
             tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (`_wrapped`'s wait; five cells);
             tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (a `closed` axis, 4 seeds);
             tests/minted_fault.py (the traced child closes the seed's fds)
Size:      45 C + 440 test
Guard:     - Forced fault: wrapped `make -j8 -Orecurse`, two `+` lines of 6, pool 4, 4.2.1, 4.3 and 4.4.1 x closed
             {0,1} and {0,1,2}. Every `relay --attach` in the cell's cwd that holds no fd on the vault inode (the
             sub relays) is SIGSTOPped once a job has started, and SIGCONTed after the top make exits; each cell
             asserts a pid was stopped. 4.4.1 x {0,1,2} with nothing stopped is the control. Expect vault b'+++'.
           - fd placement: each verb is spawned with stdio closed, and the test reads /proc/<pid>/fd 0.4 s in,
             the verb's and its child's (the verb's own image when it exec'd uncapped). Cases: `relay --attach`
             {0,1}, {0,1,2}, and L handed on fd 1; `relay 4 -- sleep` {2}, {0,1,2}, {1,2} at soft 4, {1,2} and
             {0,1,2} at soft 512; `run --cap 2 -- sleep` {2}; attach with ctl on 0 and done on 2. Each closed or
             handed fd 0-2 stays closed or /dev/null, and a child of the verb holds no fd on the vault.
           - L1: `relay 8 --style pair --` whose child's orphan takes one token and holds L 1.5 s, soft 5-8 x {0,1,2},
             {0,1}: at the relay's exit at most 2 tokens are free.
           - L2: `--attach 5,5`, fd 5 closed, 3 and 4 busy, --ctl, --done or --life on fd 0: rc 2, no `r`.
           - Mints: `relay 4 -- true` with fd 2 closed at soft 3, 4 and 5; `relay 4 --style fifo` at 512; attach
             with L on fd 1, a 3 s timeout. Vault == seed.
           - Harness wait: `_wrapped` reads the vault only once no other pid holds its inode (10 s, asserted). Its
             guard is an orphan of a `+` recipe holding one of the top's tokens 1.5 s past make's exit, stdio
             closed, on 4.3 and 4.4.1.
           - Walk: nested 4.2.1 and 4.3 x closed {0,1}, {0,1,2}, the sub relay (`1:`) SIGSTOPped at 0.4 s and
             continued at 4 s. J2: vault + open rows = the seed.
Mutation:  - vault_open without above_stdio: every new cell but the control.
           - L's fallback without above_stdio: placement `relay 4 --` {1,2} and {0,1,2} at 512.
           - A failed move closes one end: placement `relay 4 --` {1,2} at 4.
           - relay_main's r.own unmoved: placement `relay 4 --` {2}, {0,1,2}, and both at 512.
           - attach's --life, --ctl, --done unmoved: placement, L on 1, ctl on 0, done on 2.
           - above_stdio by plain F_DUPFD: the child holds the vault (placement `relay 4 --`, `run`).
           - No fail-closed block for L: L1 at soft 7 and 8.
           - attach moving before attach_check: L2, ctl and life.
           - The one-shot read restored in `_wrapped`: the orphan cell. (Not the forced cell: the top relay's
             tokens are home before SIGCONT, 21/21 green under it.)
Class:     product
Invariant: Restores J2. No token verb's pool, vault, ctl, done or life sits on fds 0-2, so every byte read from the
           vault goes back to the vault's inode. The seeded walk above injects a stopped sub relay at the top's
           stop with stdio closed.
Proof:     - "Is fd k this relay's pool?" The number above_stdio returns, >= 3. This process sets it, single-threaded,
             before its first fork. No other process can renumber its table.
           - "Has every held token left?" r.held, and each give_back to r.vault. No dup2 or dup3 in token.c can
             target r.vault:
             - quiet_stdio and the gate probe write 0-2;
             - the holder writes 3-6, only after it moved its own four to >= 7;
             - relay_main writes SUBPOOL_FD (700), only when it is free or is the inherited auth fd, never the fresh
               r.vault.
           - "Is fd 2 a diagnostic sink?" Yes, for every verb, because no pool can be on it.
           - "Does the child inherit an fd of ours on 0-2?" No: the pipe's ends are >= 3 or both closed, and L's
             write end is >= 900 or above_stdio's, or there is no sub-pool.
           - relay_handoff's hand pipe (pipe2, O_CLOEXEC) may sit on 0-2. The holder moves it to 6 before it reads;
             say() writes there only on the refused-release branch, which sends no `g`; the holder exits on any
             byte but `g` (token.c holder), that branch's own outcome. Benign, left unmoved.
           - Residual: a caller that hands a pool on 0-2 as --ctl or --done names it itself; it moves like the rest.
             A --ctl that a move would put on a closed `ar`/`aw` is refused first: attach_check fails on it (L2).
Split:     one track, opus at medium (token client, teardown). The breaker attacked this Decision before the track.
Question:  none
```

## Out of Scope

- A stale `5,5` naming a caller's FIFO opened O_RDWR (`5<>logfifo`) cannot be told from a real vault; declined as a
  residual, named in UX-2054's Out of Scope.

## Acceptance Test

With BGA_TOKEN set, t15 leaves the log intact and the six jobs take at least two slots' time; pipe34 ends rc 0 under a
width; `bga-token check` says untrusted for a write-only pipe. Restoring the inode-only rule reddens each cell.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, laneE/fix2; breakE/NOTES.txt):

- **H1 · High.** The rule refused the gate's own `relay --attach aw,aw` (jsgate.c:695, token.c:1147), so every gated
  make ran on one slot: peak 1 in 5.3 s, against main's 4 in 1.4 s, on 4.2.1, 4.3 and 4.4.1. The guard "t15 >= 0.6 s"
  passed on a serialised build. **Answer:** pool_same for the attach and a gated-peak cell. Pass 2 measured peak 4 in
  1.4 s on fix3 and fix4; fix5 gives the same on all three makes.
- **L1, L3 · Low.** Fd 0 and O_PATH. **Answer:** pair_trusted refuses O_PATH. Fd 0 is judged by the pair rule
  since pass 3; L1's cause was the shell's own redirect (UX-2013).

Breaker design pass 2 (base 3ed646bee, breakE/p2/fix4; breakE/NOTES2.txt):

- **Pre-existing High.** A stdin-closed 4.3 mints its pool on `0,3`. Gated, two `+` lines of 6 jobs: main peaks
  at 9 (3 of 3 runs). The architect's "fix5 4 in 1.4 s" and "jsgate's fd > 2 is the fix" were relay readings (pass 3
  below). **Answer:** a guard cell; the fix is pass 3's.
- **Low, pre-existing.** A non-make caller runs `relay --attach lw,lw` on its own log pipe (att2.py): `+++` lands in
  its log, and at the stop 3 log bytes (`MOR`) come back as tokens; vault 3/3. main, fix3, fix4 and fix5 behave the
  same. **Answer:** residual. The verb belongs to jsgate, and a direct caller has named its own descriptor as a pool.

Breaker design pass 3 (base 791b852ab, laneE/fix5; breakE/NOTES3.txt):

- **Harness.** token.c:1267 accepts only a preload ending in `/jsgate.so`, so laneE/jsgate-fix5.so failed the probe
  in 8 of 8 rounds. Every "gated" fix5 cell above therefore measured the relay, and "fix5 4 in 2 of 2" was a
  relay reading. **Answer:** fix6's gate is laneE/fix6g/jsgate.so, and every gated cell asserts the verb's yes.
  The gate verb exits 0 for main and fix6 on all three makes; the misnamed copy exits 1.
- **High.** Fds 0-2 were refused and argv kept. With stdin closed, 4.3 mints `0,3`; the children got -2,-2 with -j8
  and minted 8 each: peak 12 against pool 4, on 4.3 and 4.2.1. **Answer:** no fd number is special. The cause of L1
  was bga_ends' own redirect (UX-2013). fix6 with fix5's gate still reads 9, and the trace shows why: make's stdin
  pipe replaces fd 0 in the second child (Proof). The constructor's O_CLOEXEC filler moves the pool to `3,4`. fix6
  reads 4 with gate yes 3/3 in 3 of 3 runs on 4.2.1, 4.3 and 4.4.1. fix5 with a correctly named gate reads 12, and
  main reads 9. The pool-on-0 cell (a real pipe pool on `0,3`, wrapped -j8) reads 4 on fix6 and main, 8 on fix5.
- **Found in pass 3's repro.** The gate's probe dups /dev/null onto its fds 0-2. So a make whose inherited pool sits
  on fd 0 gets `n` and runs under the relay (peak 4, gate no 1/1, as main). Stdout or stderr closed with
  `-Otarget`: gate yes 1, no 2, peak 4, as main. **Answer:** residual. J1 holds; only the gate's coverage is lost.

Breaker design pass 4 (base 0a1d5cd92, laneE/fix6; breakE/NOTES4.txt):

- **Low.** The fd-0 filler keyed on the name `make`/`gmake`, before the image scan; the Decision says "in a GNU make".
  `cat` copied to `make`, fix6g preloaded, stdin closed: rc 0 reading /dev/null (main: rc 1 EBADF). **Answer:** the
  filler acts only once the image scan reads "GNU Make" and "jobserver-auth". The cat cell reads rc 1, EBADF.
- **High, pre-existing.** Stdout or stderr closed under `-Orecurse` (h2 closefds=1|2, k=2 `+` lines of 6, pool 4,
  gated): 4.3 peaks at 12 on main and fix6 alike, 4.2.1 at 12 on fix6; 4.4.1, stdio open, gateless and no `-O` read 4.
  **Answer:** residual, filed as UX-2063. The filler on fd 1 and 2 is rejected above.
- **Low, track W's.** The noproc helper disagrees on `700,2` and `700,1` (W a pipe write end on fd 2 or 1): /proc T,
  noproc F, because the wrapper's `$(... check 2>/dev/null)` replaces fds 1 and 2 in the helper. **Answer:** the
  wrapper's call (UX-2013's surface), not trust.h; the other 22 classes agree across dash, bash and `check`.
- **Held.** A `+` recipe reading a closed stdin under gated -j8: plain make reads 7 `+` from its own pool, main 1,
  fix6 EBADF. Re-exec, t15 and pipe34 gate on and off (intact 0.62 s, rc 0), rendezvous (rc 0 x8), noproc 4.4.1
  (peak 3, gate yes 4/4), fd 9 busy, `cat2` and `sh` named make: as main or better.

Breaker pass 5, on the merged round head 0a51fbd35 (break-219/matrix1.txt, st.txt):

- **High, new (J1/J2).** Fds 0-2 closed, a gated wrapped inner `make -j8`, pool 4: with fd 0 filled, 4.4.1 opens its
  GMfifo R on fd 1 and W on fd 2, so its own stderr (`-k` and a failed job, `output-sync suppressed`) went into the
  pool and the relay forwarded each byte: peak 12, parent tokens 35/3; 4.2.1 and 4.3 peak 12; main 4.
  **Answer:** the filler fills every closed fd 0-2. Fds 0-2 and 1-2 closed, `-k` and UX-2063's -Orecurse shape: peak 4,
  tokens 3/3 on all three. It also closes the pre-existing fds-1-2 case (main 12, 35/3 on 4.4.1) and UX-2063's
  gated cells (`+` lines of 6, -Orecurse, fd 1, 2 or both: main 12 on 4.2.1 and 4.3, fix 4).
- **Medium, new.** names_fd0 missed `5,\ 0`, `5,\<tab>0`, `5,<newline>0` and `5,4294967296`. **Answer:** the rule is
  inverted. Any auth-like word (a getopt prefix of either name, in MAKEFLAGS, GNUMAKEFLAGS or argv) must read as
  `[blanks][+-]digits,[blanks][+-]digits` in int range, or `fifo:PATH` that resolves now, ending at its word's end, or
  no fd is filled; a named stdio fd is never filled. Head: rc 0, no warning; fix: warned, 0.01 s CPU.

Breaker design pass 6, on the revised Decision (the token-client route, base 8ac247273, arch-219b/proto.diff):

- **Medium, route-caused.** With the vault, pool and own moved above 2, L's pipe2 takes fds 0-2. When the
  `F_DUPFD_CLOEXEC 900` move fails (`ulimit -n 512`), life[1] stays there and the child inherits it as stdout or
  stderr: a 70000-byte write blocks, rc 124 (base rc 0). **Answer:** the fallback goes through above_stdio, and so
  does life[0]. Placement `relay 4 --` {1,2} and {0,1,2} at soft 512 reads the child's fds 0-2; the mutation
  reddens both.
- **Low, route-caused.** At `ulimit -n 4` with {1,2} closed, a failed `low_fd_moved(&p[0])` left p[1] on fd 2 for
  the child: rc 141 (base 0). **Answer:** either move failing closes both ends. Placement {1,2} at soft 4; closing
  only p[0] reddens it.
- **Low.** The mutation "one-shot read in `_wrapped`" cannot redden the forced cell: 32/32 green, the top relay
  gives back before SIGCONT. **Answer:** measured again, 21/21 green. The harness wait's guard is a new input that
  delays the tail: a `+` recipe's orphan holds one of the top's tokens 1.5 s past make's exit. The one-shot read
  reads b'++' there (2 failed); the wait reads b'+++'.
- **Low.** The forced cell must assert a stopped pid in each red-capable cell, and label 4.4.1 the control.
  **Answer:** each stopped cell asserts it. 4.4.1's sub-makes do run relays (`--attach 4,4`; the probe's argv
  filter skipped them), and stopped they lose a token on 8ac247273 (b'++' and b'+'), so 4.4.1 {0,1}, {0,1,2} are
  red-capable cells; the control is 4.4.1 {0,1,2} with nothing stopped, which asserts so.
- **Low.** A -1 from above_stdio in attach. **Answer:** checked for ctl, done and life; returns 2 before `r`.
  vault_open's callers and r.own already test < 0; L's ends at -1 run the foreground tail.

Breaker pass 7 and the verifier, on 7938cc2a0 (2,100 fork-storm runs, no loss, no new High):

- **F1 · Medium.** No cell reddened with attach's --ctl or --done left unmoved (`_attach` fixed them on 6 and 8;
  done2.py: done on 2, {0,1} closed, done lost while the relay held tokens). **Answer:** placement cells ctl on 0
  and done on 2; each mutation reddens its own (1 failed each).
- **F2 · Low.** above_stdio by plain F_DUPFD leaked a moved vault into make's children, unguarded. **Answer:** the
  placement cell reads the child's fds and asserts none is on the vault; the mutation reddens 5.
- **F3, F4 · Doc.** The condensed Outcome dropped the -O and -Otarget readings, the unguardable pair_trusted clause,
  the cross-cell note and the per-class readings; the Deviations misnamed minted_fault.py; the fd-2 "did not answer"
  rule and the 4.2.1 walk seeds were undocumented. **Answer:** restored in the Outcome, the walk's docstring names
  the seeds.
- **F5 · Info.** relay_handoff's hand pipe may sit on 0-2. **Answer:** in the Proof, benign.
- **L1 · Low (J1), new.** At soft 7-8 with {0,1,2} or {0,1} closed, above_stdio(life[0]) failed, closed a working L
  and left -1; relay_handoff read "nothing holds a copy" and the tail sent home a token an orphan still held (3 free;
  8ac247273 the same at 5 via pipe2). **Answer:** fail closed. L is made before the sub-pool is offered; with either
  end unplaceable the relay runs the command uncapped in the parent pool. Not rc 2: the make wrapper execs the
  relay, so rc 2 would fail the build, not fall back. Cell at soft 5-8: at most 2 free on every limit (was 3 at 7-8).
- **L2 · Low, new.** `--attach 5,5`, fd 5 closed, 3 and 4 busy, `--ctl 0` or `--life 0`: the move put ctl or L on
  fd 5, so attach_check passed on the relay's own fd; with L, a token lost and the relay hung (8ac247273: rc 2).
  **Answer:** attach_check runs before the moves. rc 2, no `r`, for ctl, done and life.

## Outcome (round 219, 2026-12-13) — 🟢 Done

**Premise:** held. Main's inode-only rule trusts a pipe's write end as a pool. Passes 1-5, 2b044134f's sources
swapped in, `bga-token gate` yes asserted first in each gated cell (before -> after):

```text
check: write-only R == W, two write ends, read-only R == W, fd 0 a write end as R, O_PATH R: trusted -> `wrong end`;
  O_RDWR FIFO, a pipe's r,w, a real pool on fd 0: trusted after
stale auth [file, pipe, two write ends], 4.2.1 and 4.3: rc 2 "3: Bad file descriptor" -> rc 0, log "logged"
t15, 4.2.1 and 4.3: a torn log -> six whole lines, peak <= 2
stdin closed, two `+` lines of 6: 4.2.1, 4.3 peak 9, ['gate 0', 'gate 1'] -> peak 4, ['gate 0'] x 3, b'+++' (3/3 runs)
fds 0-2 or 1-2 closed, `-k` and -Orecurse: 4.2.1, 4.3, 4.4.1 peak 12 -> 4; 4.4.1 tokens 35/3 -> 3/3
fd-0 auth spellings (and pass 5's four new ones): no warning -> warned, 0.01 s CPU
gated wrapped -j8: peak 4, 1.25 s, gate 0, before and after (H1 is the fix's own risk)
cat copied to make, stdin closed: rc 1 EBADF; a GNU make recipe's `cat`: rc 2 EBADF; find(): None on a trust.h change
```

M1-M10, red and reverted: attach through pair_trusted (3 failed); no fd-0 filler (2); `r > 2 && w > 2` (1); pool_same
alone (5); find() hashing no include (2); no image scan (1); no O_CLOEXEC (1); named fds filled (32); fd 0 alone (12);
an unclear auth read as clean (16). Each mutation has its own cell: the stdin-closed cell passes under M1, the gated
-j8 cell under M2. pair_trusted's `r != w || O_RDWR` clause is kept and unguardable (R not O_WRONLY and W not
O_RDONLY already force O_RDWR when R == W). Deviations: wrapped t15 and pipe34 are not cells (the wrapper's
bga_trusted is track W's); three fixtures were made O_RDWR, as every producer is. 4.4.1 under -O with fd 1 closed:
gated passes where plain fails (rc 2, the recipe's echo to a closed stdout); J3' forbids only the opposite. Plain
4.2.1 hangs and plain 4.3 segfaults with -Otarget and fds 0-2 closed; gated reads rc 0. CI 26.04 (uutils cat): the
closed-stdin cells read through a C reader.

### Revisions (UX-1905, breaker passes 6 and 7): no token verb's fds sit on stdio, a failed move fails closed

```text
$ pytest -n 4 <mints file> -k '<36 new cells>'; pytest -n 4 <walk file> -k 'seeded and nested and closed'
8ac247273 -> 7938cc2a0 -> this tree
forced, sub relays stopped, 4.2.1 4.3 4.4.1 x {0,1} {0,1,2}: b'+' or b'++' -> b'+++' -> b'+++'; control b'+++'
orphan holding a token 1.5 s past make's exit, 4.3 and 4.4.1: b'++' -> b'+++' -> b'+++'
attach {0,1}, {0,1,2}: fd 0 make's pool, fd 1 the vault -> closed; L on fd 1: rc None at 3 s, b'' -> rc 0, b'+++'
relay 4 -- {2}, run {2}: fd 2 the vault; {0,1,2}: fd 0 the vault -> closed; the child holds no vault fd
mints, fd 2 closed: relay 4 -- true at soft 3/4/5: 286/190/286 bytes back; fifo at 512: 154 -> b'+++'
walk, nested 4.2.1 and 4.3 x {0,1} {0,1,2}: J2, vault 0 + open rows 0 -> the seed
L1, relay 8 -- orphan holding L, free tokens at the relay's exit: 3 at soft 5 {0,1,2}, 5-6 {0,1} -> 3 at 7-8 -> <= 2
L2, --attach 5,5, fd 5 closed, --ctl 0 / --life 0: rc 2 -> `r`, rc 0 / hangs, b'++' -> rc 2
8ac247273: 27 of 36 failed (L2 refused there), walk 4 failed; 7938cc2a0: 6 failed (4 L1, 2 L2); now 36, 4 passed
```

| # | mutation | reddened |
|---|---|---|
| R1 | vault_open returns `fd`, not `above_stdio(fd)` | 24 of 36 (every J2 cell but the control), the 4 walk seeds |
| R2 | L's fallback keeps life[1] where pipe2 put it | placement `relay 4 --` {1,2} and {0,1,2} at soft 512 - 2 |
| R3 | a failed pipe move closes p[0] alone | placement `relay 4 --` {1,2} at soft 4 - 1 |
| R4 | relay_main's `r.own` not moved | placement `relay 4 --` {2}, {0,1,2}, {1,2} and {0,1,2} at 512 - 4 |
| R5, R6, R7 | attach's --life, --ctl, --done not moved | placement, L on 1 / ctl on 0 / done on 2 - 1 each |
| R8 | above_stdio by plain F_DUPFD | the child holds the vault: `relay 4 --` x4, `run` {2} - 5 |
| R9 | the relay runs on with L lost (no fail-closed block) | L1 at soft 7 and 8, {0,1,2} and {0,1} - 4 |
| R10 | attach moves ctl/done/life before attach_check | L2, --ctl 0 and --life 0 - 2 |
| R11 | `_wrapped` reads the vault once, at make's exit | the orphan cell, b'++' - 2 |
| R12 | the relay-step walk reads at the relay's exit (no wait) | relay-step seeds 5, 6, 10, pipe, width 4 and 999999 - 6 |
| R13 | the holder skips its tail (drops its tokens) | the same 6, the wait in place: the wait hides no loss |

Push-check on 2f4b633db: the relay-step walk (width file) red, seeds 5, 6, 10, pipe - 6 of 24, deterministic. The
fault `(('write other', 2), 'SIGRTMIN+6', 'self')` reads vault b'' and the holder's 3 open on 8ac247273, 7938cc2a0
and 7399da0e6 alike; its rows land 0.1 s later (the holder releases 3 once make's jobs end). 7399da0e6 only made
seeds select it: L's `F_DUPFD_CLOEXEC 900`, labelled "dup subpool", moved before the walk's first site, so the
clean run lost a site and `relay_walk`'s draw changed. A read before quiescence, not a loss: `_walk` now reads
the vault and rows once no other pid holds the vault (10 s, asserted), the walk's own claim. 36/36 on all three.
CI 3.12 at ce4367dbb, 12 red, both harness: a double SIGCONT (ESRCH once reaped; release made idempotent, 6 failed ->
7 passed under a reaping subreaper) and uutils 0.10.0 dd, which never took L1's byte (a C `kid` now, every new cell:
6 failed -> 8 passed as uid 65534, uutils first on PATH; R9 there: 4 failed, "3 tokens free while the orphan holds one").

```text
$ pytest -n 2 <width file, mints, walk, descriptor guard, closed index>     923 passed in 762.43s
$ make lint; dev_sizes --check; dev_close_task --check            exit 0, 0, 0
```

Deviations: 4.4.1 is not the forced cell's control (its sub-makes run relays, which the design probe's argv filter
skipped; stopped they lose 1-2 tokens on 8ac247273); the control is 4.4.1 {0,1,2} with nothing stopped. The one-shot
read cannot redden the forced cell (21/21 green); R11's guard is the orphan cell. Base vault sizes read 286/190/286,
not the breaker's 234/138/234 (say()'s line carries the path). The walk seed with fd 2 closed expects no "did not
answer" line (the sub-make's line goes to fd 2); its 4.2.1 seeds run the gate alone with a pair auth, as 4.3; a
killed-layout seed counts its 7 jobs. L1 fails closed through relay_main's own fallback, not rc 2: the make wrapper
execs the relay, so rc 2 would fail the build; with no L off stdio the relay builds no sub-pool and runs the command
in the parent pool uncapped (`jobserver unavailable`), the path a failed pipe already takes. Attach refuses with rc 2.
