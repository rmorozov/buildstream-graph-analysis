# Round 181 - jobserver clients and extremes: six clients guarded, two rows filed

Run on 2026-12-01 on `claude/project-thread-r481zn` (the corner-case scenario doc, Ruslan's thread).
Round 180 belongs to another branch and is not written here, so this round takes 181.

```text
closed        UX-1480 UX-1481 UX-1482 UX-1483 UX-1484 UX-1486
filed         UX-1485 (waits on round 180's pool.py and _common.sh rewrite), UX-1487
index         dev_close_task.py --counts: 1372 scenarios, 12 open, 1360 closed
```

## What closed

- `UX-1480`: GNU make 4.4's `fifo:PATH` pool is shared by the wrappers; 15 passed under a real make 4.4.
- `UX-1481`: ninja 1.13 joins the pool on both fifo and pipe auth; 7 passed under a real make.
- `UX-1482`: cargo takes its rustc jobs from the pool; 5 passed, guarded against make 4.3 and 4.4.
- `UX-1483`: lld 22 has no jobserver client, so the wrapper keeps pinning it; 4 passed. Row 4's premise was
  false: lld 22.1.8 refuses `--thinlto-jobs=jobserver`.
- `UX-1484`: 32 wrapped clients share three tokens; peak holders stay at or under the ceiling and every client
  finishes; 3 passed.
- `UX-1486`: SIGTERM unwinds a capture like Ctrl-C, so no scratch, FIFO, vault or proxy outlives it; the fix is
  in `tools/bst_native_build_tracer.py`; 4 passed.

## Deviations and holds recorded in the rows

- `UX-1484`'s Outcome claimed make 4.4 stayed green under the no-release mutation. Both verifiers reddened it
  3 of 3; corrected in `9864b99b0`.
- `UX-1483`'s row 4 premise (lld 22 accepts the jobserver flag) was false.

- `b0c6fed97` (on this branch after the brief's HEAD, not from this close) closed the verifier's gaps on
  `UX-1482` (a pooled peak floor) and `UX-1486` (the 128+signal status); the verifier's ledger row stays `pending`.

## Filed

- `UX-1485` "a token costs a bounded number of operations": counted, not timed. One bulk read in
  `pool.py`'s `_drain_global` and `note_done`, and a bounded number of helper processes per wrapped tool.
  Starts after round 180's rewrite and stacks on it.
- `UX-1487` "make -j1 leaves a wrapped lld unpinned": found by `UX-1483`. Make 4.4.1 under `-j1` sets no
  `--jobserver-auth`, so `_common.sh`'s no-auth exec runs lld with no `--threads=`. Fix at that branch, pin
  width 1 when `MAKEFLAGS` carries `-j1`. Lands with `UX-1485`, after round 180.

## Tiers

The six guard files are in `MEDIUM` (`tests/tiers.py`), measured one file per process on this branch:

```text
test_gnu_make_4_4_shares_the_fifo_pool.py                    15 passed  10.43s
test_ninja_1_13_joins_the_pool_on_both_auth_styles.py         7 passed  10.15s
test_cargo_takes_its_rustc_jobs_from_the_pool.py              5 passed   7.23s
test_lld_22_stays_pinned_by_the_wrapper.py                    4 passed   4.74s
test_thirty_two_clients_share_three_tokens.py                 3 passed   3.34s
test_an_interrupted_capture_leaves_no_fifo.py                4 passed   2.09s
```

`tests/ci_reference.json` (the CI-measured seconds) is not in this checkout; it lives on the `records` branch,
which CI adopts. Nothing here writes it.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, round 181.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| researcher | sonnet | medium | client claims | complete; 40k | — |
| implementer | sonnet | medium | UX-1480 | complete; 36k | — |
| implementer | sonnet | medium | UX-1481 | complete; 44k | — |
| implementer | sonnet | medium | UX-1482 | complete; 44k | — |
| implementer | sonnet | medium | UX-1483 | complete; 40k; row 4's premise false | — |
| implementer | sonnet | medium | UX-1484 | complete; 51k; Outcome corrected in `9864b99b0` | — |
| implementer | sonnet | medium | UX-1486 | complete; 78k | — |
| verifier | sonnet | high | four rows | complete; 48k; UX-1484 no-release claim reddened 3 of 3 | — |
| verifier | haiku | high | four rows, blind | complete; 50k; UX-1484 no-release claim reddened 3 of 3 | — |
| verifier | sonnet | high | UX-1482, UX-1486 | pending | — |
| closer | haiku | medium | this round's close | complete | — |

Costs are `—`: the brief carries tokens, not dollars.
