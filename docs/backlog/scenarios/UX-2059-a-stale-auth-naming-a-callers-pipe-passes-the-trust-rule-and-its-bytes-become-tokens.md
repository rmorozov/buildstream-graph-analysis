# UX-2059: a stale auth naming a caller's pipe passes the trust rule, and its bytes become tokens

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1856 | **Found by:** round 213 breaker review-fix pass 2026-12-12 (break-2054 t15, pipe34) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py, tests/unit/test_the_doctor_names_each_refusal.py, tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py, tests/unit/test_a_wheel_carries_its_hook_prebuilt_or_compiles_it.py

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

## Outcome (round 219, 2026-12-13) — 🟢 Done

**Premise:** held. Main's inode-only rule trusts a pipe's write end as a pool. The new cells, run on 2b044134f's
token.c and jsgate.c (gate `.../jsgate.so`, `bga-token gate` yes asserted first in each cell):

### The gap, measured

```text
$ pytest -n 2 <the four guard files> -k '<new cells>'       # base C sources swapped in
check verdicts: write-only R == W, two write ends, read-only R == W, fd 0 a write end as R, O_PATH R -> trusted (want wrong end)
stale auth [two write ends], 4.2.1 and 4.3: rc 2, "3: Bad file descriptor"
t15, 4.2.1 and 4.3: log ['d-t0', 'logged-t1', 'elogged-t2', 'glogged-t3', 'glogged-t4', 'ologged-t5', 'l']
stdin closed, two `+` lines of 6 (3 of 3 runs): 4.2.1 peak 9, 4.3 peak 9, verdicts ['gate 0', 'gate 1']; 4.4.1 peak 4
gated wrapped -j8, pool 4: peak 4, 1.25 s, gate 0, on all three (no gap: H1 is the fix's own risk)
```

The bytes of the caller's log came back as tokens, reversed, and the `-j2` build ran past two at once. With stdin
closed, a 4.3 or 4.2.1 that mints its pool on `0,3` hands its second `+` child a replaced fd 0: gate no, nine jobs.

### After

```text
check verdicts: the five above `wrong end`; O_RDWR FIFO, a pipe's r,w, a real pool on fd 0: trusted
stale auth [file, pipe, two write ends] x 4.2.1, 4.3: rc 0, log "logged"
t15, 4.2.1 and 4.3: six whole lines, peak <= 2
stdin closed (3 of 3 runs): peak 4 on 4.2.1, 4.3 and 4.4.1, verdicts ['gate 0'] x 3, vault b'+++'
gated wrapped -j8 (3 of 3 runs): peak 4, 1.25-1.26 s, ['gate 0'], vault b'+++', on all three
cat copied to make, stdin closed, gated: rc 1 EBADF; a GNU make recipe `cat`: rc 2 EBADF
prebuilt find(): None for bga-token and jsgate.so when only trust.h's hash differs
```

### Mutations verified red and reverted (10)

| # | mutation | reddened |
|---|---|---|
| M1 | `relay --attach` through token_check (pair_trusted), not attach_check | gated wrapped -j8: peak 1 on 4.2.1, 4.3, 4.4.1 - 3 failed |
| M2 | the fd 0 filler dropped | stdin closed: peak 9, ['gate 0', 'gate 1'] on 4.2.1, 4.3 - 2 failed |
| M3 | `r > 2 && w > 2` back in pair_trusted | check: a real pool on fd 0 reads `wrong end` - 1 failed |
| M4 | pair_trusted back to pool_same alone | check (5 classes), stale auth [pipe], [two write ends], t15 x2 - 5 failed |
| M5 | prebuilt find() hashes no include | find() with trust.h changed, bga-token and jsgate.so - 2 failed |
| M6 | the filler without the image scan (pass-4 Low) | cat named make: rc 0 - 1 failed |
| M7 | the filler without O_CLOEXEC | a GNU make recipe's `cat`: rc 0 - 1 failed |
| M8 | the filler names nothing named (`7 & ~named` -> `7`) | 30 fd-0 spellings and both fd-1/2 cells - 32 failed |
| M9 | the filler fills only fd 0 (pass 5's head) | 12 of 12 stdio-closed cells - 12 failed |
| M10 | an unclear auth word read as clean | the 16 new-spelling cells - 16 failed |

Pass 5 (head 0a51fbd35 -> fix, same cells): fds 0-2 closed, `-k` and -Orecurse: 4.2.1, 4.3, 4.4.1 peak 12 -> 4 (4.4.1
tokens 35/3 -> 3/3); fds 1-2 closed: 12 -> 4 (main 12 too). The four new spellings, W = 0, 4.2.1 and 4.3: warning lost
-> warned, 0.01 s CPU. Every earlier fd-0 spelling still 0.01 s, warned. pair_trusted's
`r != w || O_RDWR` clause is kept and unguardable: R not O_WRONLY and W not O_RDONLY already force O_RDWR when R == W
(a FIFO refuses access mode 3). The stdin-closed cell passes under M1 (an unattached gate peaks low), and the gated
-j8 cell under M2; each mutation has its own cell. The t15 cell reads peak <= 2 from a job log, not the Decision's elapsed >= 0.6 s.

### Deviation from the Required Fix

Wrapped t15 and pipe34 are not cells here: the wrapper's bga_trusted is still inode-only (track W's surface), so
wrapped 4.2.1 reads rc 2 (relay `wrong end`, -j2 dropped, make closes fd 5) and wrapped 4.3 rc 0, intact, 1.23 s.
Three fixtures named a pool the rule now refuses, and were made O_RDWR as every producer is (the shim, the relay's
`N`, jsgate's pair): ceiling `_pool("fd")` gave a read-only `r,r` (make itself: "write jobserver: Bad file descriptor"),
and the stand-in relay's `vault`/`done` modes a write end, so `unavailable` ran make at its own 8, not the refusal.

```text
$ python3 -m pytest -n 2 -q tests        # before the fixture change: 22 failed, 19195 passed, 220 skipped (2161 s)
$ python3 -m pytest -n 2 -q <the 5 files that held 20 of them>      408 passed in 532.34s
$ python3 -m pytest -n 2 -q <dev_touching --base 0a51fbd35: 46 files, the descriptor guard among them>
  3112 passed in 763.89s; 910 passed, 4 skipped in 234.39s
$ make lint                               exit 0; dev_sizes --check 0; dev_close_task --check 0
```

On 4.4.1 under `-O` with fd 1 closed, the gated build now passes where plain make fails (rc 2, the recipe's echo to a
closed stdout). Recipe output goes to /dev/null. A recipe that exits 3 still reads rc 2. J3' forbids only the opposite
direction. Plain 4.2.1 hangs and plain 4.3 segfaults with `-Otarget` and fds 0-2 closed; gated reads rc 0.

CI 26.04 (uutils cat): the closed-stdin cells read through a C reader, not cat
