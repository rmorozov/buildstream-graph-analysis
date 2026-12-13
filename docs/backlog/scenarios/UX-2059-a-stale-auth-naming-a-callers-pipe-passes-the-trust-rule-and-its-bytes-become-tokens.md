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

Revised after the breaker's design pass 1 (High H1, Lows L1 and L3 below).

```text
Route:     tools/jobserver/client/trust.h holds two pure predicates (no libc call, so jsgate's -nostdlib build links
           them), because two different questions ask about a pair:
           - `pool_same(&sr, &sw)` answers "is this make's own pool?": both FIFO, one inode. Only the attach relay
             asks it: token.c's `relay --attach` spec goes through a new attach_check (parse, fstat, pool_same), then
             vault_open's O_RDWR reopen. jsgate names that spec from the pipe make wrote its seed to, so the access
             mode of the `aw,aw` it passes is the seed's write end and says nothing about trust (H1).
           - `pair_trusted(r, w, &sr, &sw, flr, flw)` answers "may an inherited auth be read as a pool?": r and
             w > 2, pool_same, neither O_PATH, R not O_WRONLY, W not O_RDONLY, and R == W only when O_RDWR. It is
             used by token_check (new verdict `wrong end`, after `unrelated pipe pair`), by jsgate's reopen() and by
             the UX-2054 mark check.
           prebuilt's stamp and find(), and token_fault's cache key, hash trust.h together with the source. pyproject
           ships client/*.h.
Rejected:  - One predicate for both questions: H1. Every gated make runs on one slot, because the attach spec is a
             write-only R == W.
           - jsgate passing the read end for the attach: 4.4.1's fifo pool is one fd, and jsgate knows only the fd
             make wrote to.
           - The same text in both C files plus a text-equality test: a guard for a mistake the header prevents.
           - jsgate exec'ing `bga-token check`: an exec before main in every make.
           - The relay rewriting a refused pair to -2,-2: the wrapper refuses first (UX-2013).
Files:     tools/jobserver/client/trust.h (new); tools/jobserver/client/token.c (400-440, attach 1146-1150);
             tools/jobserver/client/jsgate.c (209-232, 518-527, header 16-25); tools/native_trace/prebuilt.py
             (296-309, 335); tests/token_fault.py (73); pyproject.toml (184); docs/guides/cli.md (1476);
             docs/design/jobserver-protocol.md (32: the attach checks identity only);
             tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py (t15, pipe34; the stale-auth cell
             keeps BGA_TOKEN); tests/unit/test_the_doctor_names_each_refusal.py (`wrong end`, fd 0, O_PATH);
             tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (the gated-peak cell)
Size:      130
Guard:     - The gated peak: a gated wrapped `make -j8` on 4.2.1, 4.3 and 4.4.1, pool 4, 12 jobs of 0.4 s, peaks at
             exactly 4 within 2.5 s, with no "cannot attach" line (fix2: peak 1, 5.3 s; main and fix3: 4, 1.4 s).
             A serialised build now fails it.
           - Absolute 4.3 and 4.2.1 under jsgate, BGA_TOKEN set: t15 keeps the log intact, the six jobs take >= 0.6 s
             and peak <= 2; pipe34 (3,4, two write ends, -j2) ends rc 0.
           - `bga-token check` says `wrong end` for a write-only R == W pipe, two write ends, a read-only R == W, an
             auth on fd 0, and an O_PATH FIFO; it says `trusted` for an O_RDWR FIFO and for a pipe's r,w.
           - prebuilt find() returns None when only trust.h changed.
Mutation:  - The attach through pair_trusted: the gated-peak cell reads 1.
           - pair_trusted back to inode-only: t15 reversed in 0.46 s, pipe34 rc 2, the doctor says trusted.
           - The fd > 2 or the O_PATH clause dropped: its doctor cell says trusted.
           - trust.h dropped from the stamp: the find() cell.
Class:     product
Invariant: lose-not-mint for a caller's descriptors; the mark, the vault and the check never disagree; a gated make
           keeps its pool's width (J5'). UX-2011's walk reads all three verdicts in each cell (bga_trusted,
           `bga-token check`, the probe's g/n) and each gated cell's peak.
Proof:     "may this auth be read as a pool?" -> fstat and the status flags of the inherited description, read in
           jsgate's constructor before main (single-threaded) and in the relay before its fork. "Is this make's own
           pool?" -> the inode of the fd jsgate saw make write its seed to, passed to the attach relay. Residual: a
           caller's FIFO opened O_RDWR (UX-2054 OOS).
Split:     track C (opus medium), parallel with track W
Question:  none
```

## Out of Scope

- A stale `5,5` naming a caller's FIFO opened O_RDWR (`5<>logfifo`) cannot be told from a real vault; declined as a
  residual, named in UX-2054's Out of Scope.

## Acceptance Test

With BGA_TOKEN set, t15 leaves the log intact and the six jobs take at least two slots' time; pipe34 ends rc 0 under a
width; `bga-token check` says untrusted for a write-only pipe. Restoring the inode-only rule reddens each cell.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, prototypes laneE/fix2 and bin/bga-token-fix2; breakE/NOTES.txt):

- **H1 · High.** The rule refuses the gate's own attach. Command: `h.py k=0 mk={4.2.1,4.3,4.4.1} oj=-j8 jobs=12
  pool=4 env=LD_PRELOAD=jsgate.so`. main reads peak 4 in 1.4 s; fix2 reads peak 1 in 5.3-5.4 s, with "bga: make-relay:
  cannot attach to 4,4" and "the gate cannot start; make N runs on its own slot". Isolated: main's wrappers with
  bga-token-fix2 give peak 1. Cause: jsgate.c:695 passes `aw,aw`, make's pipe write end, and token.c:1147 sends it
  through token_check. The 3-level noproc gated sweep also reads peak 1 in every class on fix2 (main 4). And the guard
  "t15 >= 0.6 s" passes on a serialised build. **Answer:** two predicates. The attach asks pool_same (identity),
  inherited auths ask pair_trusted, and a gated-peak cell asserts exactly 4. laneE/fix3 (an identity-only
  attach_check) gives peak 4 in 1.4 s on all three makes.
- **L1 · Low.** An auth naming fd 0 is judged differently by the shell and the helper (UX-2013). **Answer:**
  pair_trusted refuses fds 0-2.
- **L3 · Low, pre-existing.** O_PATH reads as O_RDONLY. **Answer:** pair_trusted refuses O_PATH.
