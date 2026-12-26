# Round 258 - a relayed make gives its tokens up, and a make with stdio closed keeps them (lane W)

Run on 2026-12-23 on `claude/project-thread-a6fm34`, base main `c8243efc6`. Lane W of the owner's third robustness batch:
UX-2672, found while round 250 measured wide elements, and four rows left from round 233.

```text
closed        UX-2672 (a relayed or gated make -jN kept a patched bst's ready builds off the pool),
              UX-2391 (a dead last auth word let a gated make run past its pool), UX-2392 (a fortified openat),
              UX-2393 (a held make lost the tokens of a pair naming its closed fd 2), UX-2390 (-O and a closed stderr),
              UX-2761 (the show walk took an interrupt to come after the spawn; filed from this round's CI)
filed         UX-2760 (several relays offer their tokens to one another before bst), UX-2761
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

16 slots, one `make -j16` over 0.3 s jobs, then 16 ready builds under the patched scheduler: the second to fourth start at
0.27, 0.45 and 1.07 s; on main at 9.15 s, 16.44 s and never. A verifier read up to 3.0 s for the fourth. A second
`make -j16` holds 7 or 8 of the 15 tokens where it held none. With nobody waiting the first make keeps all 15. All
readings are this container's, on sleeping or spinning jobs: no real project has been built with it.

## The gates

- **Breaker**: one pass on the design (3 Highs) and five on the code. The first (3 Highs, 1 Medium) and the second (1 High, 2 Mediums) sent
  UX-2393 back to the architect (`UX-1905`): its redirect of returned tokens is gone and make refuses the pair instead. The
  third found 2 Highs and 1 Medium in that, all in `-O` jobs that write to stderr, and it went back once more; the fourth found
  nothing in 1,920 cells of jobs that write to stderr. The fifth read the wait fix below: no High.
- **Verifiers**: the opus one held UX-2393 on the hang the first code pass had also found, and UX-2672 on its 2 s; the
  Acceptance Test's bound is now a reading. The blind one held nothing and named two unguarded branches.
- **Guard auditor**: 7 of 20 guards weak, 2 on a proxy; the thinning of offers and the held sub-make now have cells.
- **CI, first push**: 8 `-O` cells ran the host's make in a re-exec (the image has 4.4.1, this container 4.3): their PATH now
  names the cell's own. The ninth was real: a wait counted from before make returned its token (`UX-2672`'s Deviation).
  A tenth, in the show's seeded walk, is older than this round: `UX-2761`.
- **Not run**: a real project; a 16-core host; a make other than the staged 4.2.1, 4.3 and 4.4.1 and an upstream 4.2.1.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2672, UX-2393 | design pass: 3 Highs | 228k | 68 | 50.6 m | $3.60 |
| breaker | opus-5-6 | high | UX-2672, UX-2391, UX-2393 | code pass 1: 3 Highs, 1 Medium, 4 Lows | 150k | 27 | 10.9 m | $1.76 |
| guard-auditor | haiku-5-5 | high | UX-2672, UX-2390..2393 | 7 of 20 guards weak, 2 read a proxy | 174k | 28 | 9 m | $0.37 |
| verifier-haiku | haiku-5-5 | high | UX-2672, UX-2390..2393 | blind: all five work, 2 branches unguarded | 99k | 38 | 16.7 m | $0.09 |
| verifier | opus-5-6 | medium | UX-2672, UX-2390..2393 | HOLD: a hang at make's exit, the 2 s bound missed in 2 of 15 runs | 227k | 32 | 31.6 m | $1.96 |
| breaker | opus-5-6 | high | UX-2672, UX-2391, UX-2393 | code pass 2: 1 High, 2 Mediums, 1 Low | 165k | 38 | 19.5 m | $2.25 |
| architect | opus-5-6 | high | UX-2393 | redesigned after two passes with a High (UX-1905), and its rule turned round after the third | 408k | 33 | 42 m | $3.18 |
| breaker | opus-5-6 | high | UX-2393 | code pass 3: 2 Highs, 1 Medium in the redesign; pass 4: none | 252k | 46 | 25.9 m | $2.60 |
| breaker | opus-5-6 | high | UX-2672 | code pass 5, the wait reset: no High, 2 Lows | 84k | 16 | 6.1 m | $0.92 |
| session | opus-5-6 | unknown | UX-2672, UX-2390..2393 | designed, built, answered every finding, closed | 929k | 237 | 170.4 m | $20.33 |

This document's commit ran with `BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an uncommitted
document cannot have.

## Breaker Lows

- low · `tools/jobserver/client/token.c` · failed-write · slow · a ledger that refuses and takes rows by turns costs a relay offers, never a token · `flap.py HELPER 2 330`
- low · `tools/jobserver/client/token.c` · capacity · slow · a relay nobody waits for writes about 1.6 ledger rows a second, two an offer · `make -j16 on 16 slots, idle bst`
- low · `tools/jobserver/client/token.c` · ordering · wrong-figure · an offer won from a make with jobs still ready drops the elapsed refill wait from every row · `make -j4, 10 ready jobs, vault of 1`
- low · `tools/jobserver/client/token.c` · ordering · slow · a copy make returns and retakes between two steps never resets the wait, before this round too · `return, immediate retake, refill`
- low · `tools/jobserver/client/wrappers/_common.sh` · identity · over-pool · an abandoned FIFO in an earlier auth word is taken as the live pool; the make runs one job at a time · `--jobserver-auth=fifo:/tmp/GMfifo1 --jobserver-auth=3,4`
- low · `tools/jobserver/client/jsgate.c` · unrun-mode · stops · with fds 0+1+2 closed and -O a recipe's `$(shell)` that writes to stderr fails a later job, before this round too · `x.py, make 4.2.1 and 4.3 -j2 -Otarget`
