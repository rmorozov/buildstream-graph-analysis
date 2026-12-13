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

```text
Route:     One predicate in tools/jobserver/client/trust.h: `pair_trusted(r, w, &sr, &sw, flr, flw)`. It is pure, with
           no libc call, so jsgate's -nostdlib build links it. It requires both FIFO, one inode, R not O_WRONLY,
           W not O_RDONLY, and R == W only when O_RDWR. Three callers use it, each with its own fstat and fcntl:
           - token_check, with a new verdict `wrong end` after `unrelated pipe pair`;
           - jsgate's reopen();
           - the UX-2054 mark check.
           prebuilt's stamp and find(), and token_fault's cache key, hash trust.h together with the source. pyproject
           ships client/*.h.
Rejected:  - The same text in both files plus a text-equality test: a guard for a mistake a header makes impossible.
           - jsgate execs `bga-token check` from its constructor: an exec before main in every make.
           - The relay rewrites a refused pair to -2,-2: the wrapper refuses first (UX-2013), and other callers already
             check bga_trusted.
Files:     tools/jobserver/client/trust.h (new); tools/jobserver/client/token.c (400-440);
             tools/jobserver/client/jsgate.c (209-232, 518-527, header 16-25); tools/native_trace/prebuilt.py
             (296-309, 335); tests/token_fault.py (73); pyproject.toml (184); docs/guides/cli.md (1476);
             tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py (t15, pipe34; the stale-auth cell
             keeps BGA_TOKEN); tests/unit/test_the_doctor_names_each_refusal.py (`wrong end`)
Size:      105
Guard:     - Absolute 4.3 and 4.2.1 under jsgate, BGA_TOKEN set: t15 keeps the log intact and the six jobs take
             >= 0.6 s; pipe34 (3,4, two write ends, -j2) ends rc 0.
           - `bga-token check` says `wrong end` for a write-only R == W pipe, two write ends, and a read-only R == W;
             it says `trusted` for an O_RDWR FIFO and for a pipe's r,w.
           - prebuilt find() returns None when only trust.h changed.
Mutation:  set pair_trusted back to inode-only: t15 is reversed in 0.46 s, pipe34 gives rc 2, and the doctor says
           trusted. Drop trust.h from the stamp: the find() cell goes red.
Class:     product
Invariant: lose-not-mint for a caller's descriptors, and the mark, the vault and the check never disagree. UX-2011's
           walk reads all three verdicts in each cell: bga_trusted, `bga-token check`, and the probe's g/n.
Proof:     fstat and O_ACCMODE of the inherited description, read in jsgate's constructor before main
           (single-threaded) and in the relay before its fork. Residual: a caller's FIFO opened O_RDWR (UX-2054 OOS).
Split:     track C, parallel with track W
Question:  none
```

## Out of Scope

- A stale `5,5` naming a caller's FIFO opened O_RDWR (`5<>logfifo`) cannot be told from a real vault; declined as a
  residual, named in UX-2054's Out of Scope.

## Acceptance Test

With BGA_TOKEN set, t15 leaves the log intact and the six jobs take at least two slots' time; pipe34 ends rc 0 under a
width; `bga-token check` says untrusted for a write-only pipe. Restoring the inode-only rule reddens each cell.
