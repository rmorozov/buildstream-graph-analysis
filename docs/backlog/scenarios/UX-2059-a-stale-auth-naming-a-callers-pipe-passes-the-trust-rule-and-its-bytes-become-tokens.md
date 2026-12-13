# UX-2059: a stale auth naming a caller's pipe passes the trust rule, and its bytes become tokens

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-1856 | **Found by:** round 213 breaker review-fix pass 2026-12-12 (break-2054 t15, pipe34) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the guard is a stale-auth cell in tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py with BGA_TOKEN set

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

Revised after breaker passes 1 and 2 (H1; L1, L3; the stdin-closed pool). Prototypes: bin/bga-token-fix5 and
jsgate-fix5.so, built from laneE/fix5/tools/jobserver/client.

```text
Route:     tools/jobserver/client/trust.h holds two pure predicates (no libc call, so jsgate's -nostdlib build links
           them):
           - `pool_same(&sr, &sw)`: both FIFO, one inode. Only the attach relay asks this: its `relay --attach` spec
             goes through attach_check (parse, fstat, pool_same), then vault_open's O_RDWR reopen. jsgate names that
             spec from the fd make wrote its seed to, a write end (H1).
           - `pair_trusted(r, w, &sr, &sw, flr, flw)`: r and w > 2, pool_same, neither O_PATH, R not O_WRONLY,
             W not O_RDONLY, and R == W only when O_RDWR. It is used by token_check (new verdict `wrong end`,
             appended to REFUSAL), by jsgate's reopen() and by the UX-2054 mark check.
           prebuilt's stamp and find(), and token_fault's cache key, hash trust.h. pyproject ships client/*.h.
Rejected:  - One predicate for both: H1, every gated make on one slot.
           - jsgate passing the read end: 4.4.1's fifo pool is one fd.
           - The same text in both C files plus a text-equality test.
           - jsgate exec'ing `bga-token check`.
           - Refusing a direct `relay --attach` on a caller's own pipe: the verb is jsgate's, and a caller that runs it
             by hand on its own descriptor has named it as a pool. Residual, as on main.
Files:     tools/jobserver/client/trust.h (new); tools/jobserver/client/token.c (400-440, attach 1146-1150);
             tools/jobserver/client/jsgate.c (209-232, 518-527, header 16-25); tools/native_trace/prebuilt.py
             (296-309, 335); tests/token_fault.py (73); pyproject.toml (184); docs/guides/cli.md (1476);
             docs/design/jobserver-protocol.md (32);
             tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py (t15, pipe34; BGA_TOKEN kept);
             tests/unit/test_the_doctor_names_each_refusal.py (`wrong end`, fd 0, O_PATH);
             tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (gated peak, stdin closed)
Size:      140
Guard:     - Gated wrapped `make -j8` on 4.2.1, 4.3 and 4.4.1, pool 4, 12 jobs of 0.4 s: peak exactly 4 within
             2.5 s, with no "cannot attach" (fix5: 4 in 1.4 s on all three; fix2: 1 in 5.3 s).
           - Stdin closed, gated 4.3, two `+` lines of 6 jobs: peak <= 4, 12/12, vault 3/3 (main: 9 in 3 of 3 runs;
             fix5: 4 in 2 of 2).
           - Absolute 4.3 and 4.2.1 under jsgate, BGA_TOKEN set: t15 keeps the log intact, >= 0.6 s, peak <= 2;
             pipe34 gives rc 0.
           - `bga-token check` says `wrong end` for a write-only R == W, two write ends, a read-only R == W, fd 0 and
             O_PATH, and `trusted` for an O_RDWR FIFO and a pipe's r,w.
           - prebuilt find() returns None when only trust.h changed.
Mutation:  - The attach through pair_trusted: the gated peak reads 1.
           - The fd > 2 clause dropped: the stdin-closed cell reads 9.
           - pair_trusted back to inode-only: t15 reversed, pipe34 rc 2.
           - trust.h dropped from the stamp: the find() cell.
Class:     product
Invariant: lose-not-mint for a caller's descriptors; the mark, the vault and the check never disagree; a gated make
           keeps its pool's width. UX-2012's walk reads every verdict and each gated cell's peak.
Proof:     "may this auth be read as a pool?" -> fstat and the status flags of the inherited description, in jsgate's
           constructor before main (single-threaded) and in the relay before its fork. "Is this make's own pool?" ->
           the inode of the fd jsgate saw make write its seed to. The mechanism by which fd 0 overfeeds the
           stdin-closed cell on main is measured, not traced. Residual: a caller's O_RDWR FIFO (UX-2054).
Split:     track C (opus medium). It merges before track W: W's refused path without this rule reads 12 in the
           stdin-closed cell.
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
- **L1, L3 · Low.** Fd 0 and O_PATH. **Answer:** pair_trusted refuses both.

Breaker design pass 2 (base 3ed646bee, breakE/p2/fix4; breakE/NOTES2.txt):

- **Pre-existing High, fixed here.** A stdin-closed 4.3 mints its pool on `0,3`. Gated, two `+` lines of 6 jobs:
  main peaks at 9 (3 of 3 runs), fix4 at 2 in 2.7 s, and fix5 at 4 in 1.4 s. The fix is jsgate's fd > 2: main's
  wrapper with jsgate-fix5 reads 4, and fix5's wrapper with main's jsgate reads 12. **Answer:** a guard cell, and
  this track merges before track W.
- **Low, pre-existing.** A non-make caller runs `relay --attach lw,lw` on its own log pipe (att2.py): `+++` lands in
  its log, and at the stop 3 log bytes (`MOR`) come back as tokens; vault 3/3. main, fix3, fix4 and fix5 behave the
  same. **Answer:** residual. The verb belongs to jsgate, and a direct caller has named its own descriptor as a pool.
