# UX-1911: a relay stopped across its make's death gives its tokens back after the outer pool's refill

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1854 | **Found by:** round 206's breaker, 2026-12-06 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py` (shapes `chain` and `chain-wrap`)

## Motivation

4.4.1 top forcing -j8 (minted pool P1) > wrapper + 4.3 mid forcing -j8 (relay R2, P1 its vault) > 4.4.1 inner.
SIGSTOP R2, SIGKILL mid, SIGCONT R2 two seconds later: R2's give-back lands in P1 after the top relay R1 drained and
refilled it, and top prints `INTERNAL: Exiting with 10 jobserver tokens available; should be 8!` (3 of 3; 9 on one).
Without the stop, 0 of 6 (`race.py`, the breaker's scratchpad `b206`). The never-answering relay of `UX-1798` is the
same pause seen from make's side; this row is the books after it ends.

## Decomposition

surfaces: the attach give-back in `tools/jobserver/client/token.c`, jsgate's stop in `jsgate.c`
guards: the three-level chain, R2 stopped then continued before and after R1's refill
track: judgement — R1's stop waits for, or excludes, a relay below it that still holds P1's tokens

## Decision

Lane B, fourth, a guard row. Its product change is the other rows':

- UX-1798's counted EOF: there is no refill, so nothing counts P1 after top's stop.
- UX-1910's give-home rule: R1 holds P1's tokens while mid's orphans, which hold L1, run. relay_main holds its
  tokens the same way on the wrapper path.

(Revised after breaker pass 1.)

```text
Route:     (revised after pass 1)
           No code of its own.
           - With 1798, top's exit count is its seed whatever R2 writes into P1.
           - With 1910, R1 gives each parent token home once:
             - per copy read back, which covers R2's late give-back while R1 is in its tail;
             - or at L1's POLLHUP, when inner's orphans and any `relay N` wrapper between top and mid are gone.
           - R2 holds no L1, so a stopped R2 never holds R1 up. Whatever R2 writes after R1 has left lands in a P1
             nobody counts.
           This row adds the chain to the walk, with and without the wrapper, and closes on it.
Rejected:  - R1's stop waiting for relays below: it cannot count them, and that wait would be J4's.
           - Excluding R2's write: a pipe or an opened FIFO has no revocation.
           - An epoch marker in P1: pipes have no metadata.
           - R2 dropping its copies at ctl EOF: moot once nothing counts P1.
Files:     - tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (1-15, 31-60, 121-188: shapes `chain` and
             `chain-wrap`)
           - tests/minted_fault.py (278-297: the n-th relay claims the fault; relay kind `held`, which SIGSTOPs at a
             site and SIGCONTs after a named event)
Size:      90
Guard:     The walk's `chain` shape:
           - 4.4.1 top forcing -j8 > `+` line > 4.3 mid by path forcing -j8 > 4.4.1 inner, 8 jobs each;
           - `chain-wrap`: the same with `$BGA_TOKEN relay 8 --` in the `+` line.
           Faults:
           - R2 held stopped from mid's SIGKILL until 2 s after R1 closed done;
           - R2 continued before R1's stop;
           - R1 held across top's stop;
           - the wrapper SIGKILLed;
           - ceiling and adaptive.
           Claims:
           - no INTERNAL;
           - top's rc, and its jobs as plain's less mid's;
           - vault == seed and no open row at quiescence;
           - running + free <= POOL at every sample.
Mutation:  Each of these turns red:
           - the counted EOF off with the width-1 refill restored (top: "Exiting with 10 ... should be 8");
           - R1 giving every token home at its stop;
           - relay_main home at reap (chain-wrap reads 7).
Class:     product (R4)
Invariant: UX-1798's and UX-1910's, across three levels and through a wrapper:
           - top's count equals its seed;
           - each of P1's tokens leaves R1 once;
           - nothing R2 writes after R1 has left is counted.
Proof:     As UX-1798 (g_counted and g_seeded, in top's pid) and UX-1910 (L1's POLLHUP at R1 and at relay_main;
           r.held per relay).
Split:     One track, after UX-1910: sonnet high (tests only). It is red until 1798 and 1910 land.
Question:  none
```

### Pass 1 answered

1. **High.** The chain through the `+` wrapper read 7. Restored: J1 on the wrapper path. relay_main holds its
   tokens on its own lifeline (UX-1910 Route 2). `chain-wrap` is now a guard shape, and "relay_main home at reap" is
   a mutation.

2-6. Held on the prototype. 3 (R1 held) and 5 (wrapper SIGKILLed) are now cells. 6 means the chain needs nothing
   from UX-1856 step 5.

### Pass 2 answered

1. Restored on proto2: 4, vault 3, open 0 in every cell.
2. This inherits UX-1910 pass 2 #1 and is answered by its hand-off. `chain-wrap` gains a cell with `(sleep 20 &)`
   under inner, where top ends within a tick of mid's death.

## Attacks

### Pass 1, on the first Decision

Prototype and harnesses as in UX-1926-attacks.md; `cell2.py SHAPE=chain`: 4.4.1 top -j8 > `+` line > 4.3 mid by
path -j8 > 4.4.1 inner via `$(MAKE)`, 8 jobs, `CHAINWRAP=1` puts `$BGA_TOKEN relay 8 --` in the `+` line.

1. chain through the `+` wrapper line · mid SIGKILLed with inner's jobs running (R2 held or not) · running + free
   <= POOL at every sample. **High**, one root with UX-1910 #1 (relay_main gives home at reap). Prototype and base:
   7 under POOL 4 in every wrapper cell (R2 stopped from 0.4 s to after R1 left; R2 continued at 0.7 s; no stall).
   The guard as written cannot go green until relay_main holds its parent tokens on a lifeline too.
2. chain, `+` line straight to 4.3 by path · R2 SIGSTOPped at 0.4 s, mid SIGKILL at 0.45 s, R2 continued at 0.7 s
   (before R1's stop) or after quiet (after R1 left) · J1, vault == seed, no open row. Held on the prototype: 4,
   vault 3, open 0 (base: 7).
3. chain · R1 SIGSTOPped across mid's SIGKILL and top's stop · one "did not answer" line, J1 4. Held.
4. chain through the wrapper · top SIGKILLed with mid and inner running · J1. Held on the prototype: 4 (base 7).
5. chain through the wrapper · the wrapper itself SIGKILLed · its tokens never come back; R1 waits for L1. Held: 4.
6. a 4.3 mid under a `fifo:` top without UX-1856 step 5: it forces -j8, resets, and never parses the auth: rc 0.
   The chain does not depend on step 5 when mid forces -j.

Not tried: the "counted EOF off, refill restored" mutation; adaptive mode on the chain (ceiling only).

### Pass 2

Prototype `brk-relay/proto2/`, shape `chain` with CHAINWRAP=1, 8 inner jobs of 1.5 s.

1. chain-wrap · these faults:
   - mid SIGKILL;
   - R2 SIGSTOPped across mid's SIGKILL, continued at 0.7 s (before R1's stop) or after quiet (after R1 left);
   - top SIGKILL;
   - the wrapper SIGKILLed.
   Claim: J1, vault == seed, no open row. **Restored**: 4, vault 3 and open 0 in every cell (pass 1: 7). Top now
   ends at 3.03 s, when inner's last orphan does.
2. chain-wrap inherits UX-1910 pass 2 #1. A daemon under mid or inner holds L_w, and after mid's signal death the
   wrapper's recipe waits for it.

No new finding of its own.

## Required Fix

A relay whose vault is a minted pool cannot give back into it after that pool's refill.

## Out of Scope

A relay that never resumes (`UX-1798`).

## Acceptance Test

`python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k chain` (13 cells): the walk cells
`chain` and `chain-wrap`, each clean and with mid (`sub`), top (both shapes) or the wrapper (`chain-wrap` alone: the plain
chain runs no `relay 8 --`) SIGKILLed, and the race (R2 SIGSTOPped at 0.4 s, mid SIGKILLed at 0.45 s, R2 continued at
0.7 s or 4 s; R1 held instead): no INTERNAL line, top's exit count equal to its seed, and every scheduled kill and the
SIGCONT matched a process (`killed[i][2] >= 1` for each).
Mutation: mid's kill pattern in `_timed`
`-f mid.mk` -> `-f nomid.mk`: 6 of 13 red (the six race cells; the committed `killed[0]` check alone: 4 of 12). Mutation:
top's pattern in `KILLS` matching nothing: the 2 `top SIGKILLed` cells red.

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. A relay stopped across its make's death gave its tokens back after the outer pool's refill, and the chain through a `+` wrapper read 7.

### The gap, measured

Recorded in the task file: the chain through the `+` wrapper read 7; relay_main home at reap gives chain-wrap 7.
Not re-run by the closer on the pre-fix head.

### After

```text
$ python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -q -p no:cacheprovider
190 passed in 266.67s (0:04:26)
```

The counted EOF is in force; the chain and chain-wrap cells, the race (R2 SIGSTOPped, mid SIGKILLed, R2 continued) and the
kills all pass in the file run of 190. The `-k chain` cells are timing-sensitive (UX-2052), so this is one run, not a rate.

### Mutations (recorded by the lane, not re-run by the closer)

| mutation (as the task file records it) | reddened |
|---|---|
| the counted EOF off, with the width-1 refill restored | top: "Exiting with 10 ... should be 8" |
| `R1` giving every token home at its stop | recorded red |
| `relay_main` home at reap | chain-wrap reads 7 |
| mid's kill pattern in `_timed`: `-f mid.mk` to `-f nomid.mk` | 6 of 13 red (the race cells) |
| top's `KILLS` pattern matching nothing | the 2 `top SIGKILLed` cells red |

### Deviation from the Required Fix

None recorded. The counted-EOF mutation of UX-1798 covers this row's cells; the race cells assert every scheduled kill
landed (`cdfc89e68`).
