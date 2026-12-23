# UX-3068: a minted-pool cell reads one job too many beside a killed sub-make

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-3065 | **Found by:** main's CI on 5334595fb, 2026-12-23 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

`test (3.13)`, job 158890353541, one of 24,160: `4.4.1-chain, R2 continued before R1's stop` said "running + free reached 5 under 4".
The other three Pythons passed the same commit. The jobs' own peak was 4 or less, or the clause before it had failed.

## Required Fix

The cells count only what the relays did.

## Out of Scope

The pool itself: the excess is plain make's.

## Acceptance Test

The top job made to last 1.5 s: every cell whose sub-make is killed passes, and fails without the fix.

## Outcome (session, 2026-12-23)

**Premise:** held, with two causes. The CI log keeps no samples, so which one it met is not known; each gives its exact line.

```text
$ pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k "chain and continued"   (4 cores)
as it was                                    2 passed   worst 4
20 ms between every 7th read and its stamp   1 failed   5 under 4, in 1 sample: a job started inside the read
the top job t0 lasting 1.5 s                 2 failed   5 under 4, in 22 and 23 samples over 1 s
```

1. The sampler stamped a read after it. A job that took the byte before the stamp was counted beside it.
2. A killed sub-make's orphans run on their `+` line's slot, which the top make has back. While a top job runs too the pool is one
   over. On an idle host that job has ended by then (0.25 s long, the kill at 0.45 s). Plain make 4.3 with no part of ours, `-j4`, the sub-make killed at
   0.45 s: worst 5 in 3 of 3 runs, until the orphans end.

### After

A sample is stamped before and after, and counts the fewest jobs that ran at any instant between. In the cells that kill the sub-make or its
wrapper the sub-make starts once the top job has ended (`sub: | t0`); the clean cells still run both at once.

```text
-k "sub-make or (chain and SIGKILL) or (sub and SIGKILL)", t0 1.5 s    fixed 0 failed, without the order 11 failed
the two "R2 held past R1's exit" cells, six at a time on 4 cores       36 of 36 runs passed
```

Codex's finding on f28ccb9f1: the first form counted starts up to the first stamp and ends up to the second, so a job that did both
inside the read was taken off the others. Real; the fourth case holds it.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| M1 | the sub-make not ordered after the top job | all 13 such cells, on the log's first two lines |
| M2 | the jobs at the stamp after the read alone | "a job started inside the read took the byte" |
| M3 | the jobs at the stamp before it alone | "one ended inside it gave it" |
| M4 | starts up to the first stamp less ends up to the second | "one started and ended inside it hides no job beside it" |
| M5 | the most jobs, not the fewest | three of the four cases |

### Deviation from the Required Fix

None.
