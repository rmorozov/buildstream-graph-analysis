# UX-3666: a relayed make that built everything ends with rc 1 when the ledger's disk fills while it runs

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1849 | **Found by:** round 313's breaker over the farm and `UX-1849` joined, 2026-12-25, pre-existing (`c46c1e50e`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_good_build_outlives_its_books.py`

## Motivation

A relay whose `release` row is refused keeps the token for the leak audit and turns make's rc 0 into 1 (`relay_main`). So a build whose every
compile succeeded fails, on account of bga's own ledger. 24 compiles, the ledger on a 16 KiB tmpfs filled at 0.4 s, make 4.4.1:

```text
make -j4, relayed, main                                    rc 1, 13.4 to 14.2 s
$(MAKE) -j4 below make -j1, main (a pool of its own)       rc 0, 2.2 s
the same after UX-1849 (it joins the pool)                 rc 2, 13.4 to 15.1 s
the last with no farm loans                                rc 2, 2.2 to 3.0 s
```

stderr has `the release row was refused; 1 token left to the leak audit`. Every token is accounted for. Under the gate rc stays 0. The rest of the
13 s is finished compiles that wait for their lent token until the farm lets them go.

## Decomposition

surfaces: `token.c` `relay_main`'s exit, `lender.py` (the wait of a finished compile)
inputs: the ledger refusing from the start, half way, on and off; loans out and none; relayed and gated
gap: a refusal of bga's own record is the build's failure
track: judgement — whether any caller needs that rc

## Decision

```text
Route:     the client's exit is the command's: `relay_main`, `run` and `attach` return the child's own code, `dtlto` 1 only for a failed job.
           What the ledger refused is said on stderr and stays with the leak audit, as before
Rejected:  rc 1 with a switch to ask for it: no caller reads it (`git grep` over the wrappers and the tracer finds none), and make, ninja and the
           compiler driver take any non-zero as the build's failure
           the token given back with no row: the audit then mints a second one (`UX-1460`)
Files:     tools/jobserver/client/token.c
           tests/unit/test_a_refused_release_row_mints_no_token.py
           tests/unit/test_no_signal_or_fault_splits_a_token_from_its_row.py
           tests/unit/test_a_good_build_outlives_its_books.py (new)
Size:      about 20 lines of C, 80 of tests
Guard:     the new file, its ledger cells: the disk full from the start, half way, and full then free; `run`, `relay`, `dtlto`
Mutation:  each of the three exits put back
Class:     product
Invariant: a token leaves the vault or returns to it only behind its row; the exit code is the command's
Proof:     may the row be lost: yes, it is said, and the bytes it names stay out of the vault, so the audit's sum is right
           may the exit hide a leak: no reader of a leak reads it; the audit reads the vault and the rows
Question:  the merge is the owner's: an exit code changes
```

## Attacks

A breaker's pass over the design and its prototype, 2026-12-26: no new High. "Changed" is the design's answer above.

- 315 cells, `run` and `relay` over seven kinds of stderr, three ledgers and five endings: the exit is the command's - held, but for a command
  that cannot run beside a stderr whose reader is gone (141, on main too): changed, `say()` holds its own SIGPIPE (`UX-3668`)
- the ledger filled midway, 60 runs, and a real make on it, 9: the command's exit, no token minted - held

## Required Fix

A make that succeeded exits 0 whatever its ledger refuses, and stderr still says so.

## Out of Scope

A width of 1 when the ledger refuses the `acquire` (`UX-1933`).

## Acceptance Test

The table's cells: rc 0, the vault or the audit whole. Mutation: the exit left as it is (red).

## Outcome (round 335, 2026-12-26) — 🟢 Done

```text
$ python3 -m pytest -q -n 4 tests/unit/test_a_good_build_outlives_its_books.py
14 passed in 4.03s
$ # mutation: a token owed is the relay's exit 1 again
2 failed, 12 passed in 4.52s
```

**The gap, measured.** The new file on main's `tools/` (`13addcc87`), pytest: `3 failed, 11 passed`. Both relayed makes whose disk fills half way, and the
dtlto link whose backends all succeed, end with 1.

**The close, measured.** 14 passed. A make 4.2.1 and 4.4.1, relayed and gated, with the ledger full from the start, half way, and full then free: rc 0, all 12
targets there, vault plus owed 3 of 3. stderr names the tokens owed exactly when any are. A backend that fails still fails its link.

| mutation | reds |
|---|---|
| relay's exit 1 for a token owed | 2 of 14 |
| dtlto's exit 1 for a token owed | 1 of 14 |
| `run`'s exit 1 for a token owed | 4 of 22, `test_a_refused_release_row_mints_no_token.py` |

Three older files pinned the exit of 1 (`test_a_torn_ledger_row_swallows_no_other_row.py`, `test_a_refused_release_row_mints_no_token.py`, `test_no_signal_or_fault_splits_a_token_from_its_row.py`): they now ask for 0.
`attach` returned 1 too; the gate reads no exit of it, so that change has no guard.

**Deviation from the Required Fix.** One more refusal ends with 0: a token the client cannot write back to the vault (`give_back`, the farm's loans) also set the exit of 1. It is
the same kind of fault, bga's own books, and stderr still says it; no test drives it. An exit code changes, so the merge is the owner's.
