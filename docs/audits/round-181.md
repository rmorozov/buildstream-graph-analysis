# Round 181 - jobserver clients and extremes: six clients guarded, two rows filed

Run on 2026-12-01 on `claude/project-thread-r481zn` (the corner-case scenario doc, Ruslan's thread).
Round 180 belongs to another branch and is not written here, so this round takes 181.

```text
closed        UX-1480 UX-1481 UX-1482 UX-1483 UX-1484 UX-1485 UX-1486 UX-1487
index         dev_close_task.py --counts: 1390 scenarios, 13 open, 1377 closed (at the UX-1485 and UX-1487 close; the round's first close read 1372 / 12 / 1360)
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

- `UX-1485`: a token costs a bounded number of operations. `pool.py`'s `_drain_fd` is one bulk read until EAGAIN,
  behind `Broker.note_done` and both `_drain_global`s; `os.read` calls on the pool fd at 64 tokens went 65 -> 2.
  `_common.sh` was already constant at 10 execs per wrapped tool, so only the guard landed wrapper-side; 15 passed,
  5 mutations redden.
- `UX-1487`: under serial make, a wrapped lld is pinned at width 1 by `bga_serial_pin`; wider make with no auth is
  untouched; 9 passed, 3 mutations redden.

## Deviations and holds recorded in the rows

- `UX-1484`'s Outcome claimed make 4.4 stayed green under the no-release mutation. Both verifiers reddened it
  3 of 3; corrected in #361's 9864b99b0, squashed into `2bcbaed9`.
- `UX-1483`'s row 4 premise (lld 22 accepts the jobserver flag) was false.

- `UX-1487`'s verifier found two things, both answered in its Outcome. A recipe that clears MAKEFLAGS under a wide
  make (`MAKEFLAGS= ninja -j8` under `make -j4`) now reads as serial, `-j8` -> `-j 1`; kept and recorded, since the
  wrapper cannot see the outer `-jN` once MAKEFLAGS is gone and width 1 never oversubscribes. The unguarded
  wide-no-auth arm (`-j2` or wider, no auth, stays unpinned) had no case; `test_a_wide_make_with_no_auth_is_left_alone`
  now reddens 2 of 11 under the same mutation. Closed in #361's fcdc4392c, squashed into `2bcbaed9`.
- `UX-1485`'s Outcome has a `**Deviation:** _closer's line._` placeholder that was never replaced; the close moved
  the row as written (see the Outcome before the next round reads it).
- #361's b0c6fed97, squashed into `2bcbaed9` (on this branch after the brief's HEAD, not from this close) closed the verifier's gaps on
  `UX-1482` (a pooled peak floor) and `UX-1486` (the 128+signal status); the verifier's ledger row stays `pending`.

## Filed

None open from this round. `UX-1485` and `UX-1487` were filed in this round and closed in it, the first after
round 180's `pool.py` and `_common.sh` rewrite was merged in (`merge round 180 into 181`).

## Tiers

The six guard files from `UX-1480`..`UX-1486` are in `MEDIUM` (`tests/tiers.py`), measured one file per process on this branch:

```text
test_gnu_make_4_4_shares_the_fifo_pool.py                    15 passed  10.43s
test_ninja_1_13_joins_the_pool_on_both_auth_styles.py         7 passed  10.15s
test_cargo_takes_its_rustc_jobs_from_the_pool.py              5 passed   7.23s
test_lld_22_stays_pinned_by_the_wrapper.py                    4 passed   4.74s
test_thirty_two_clients_share_three_tokens.py                 3 passed   3.34s
test_an_interrupted_capture_leaves_no_fifo.py                4 passed   2.09s
```

`UX-1485`'s guard is not listed in `MEDIUM`: `python3 -m pytest -q -p no:randomly tests/unit/test_a_token_costs_a_bounded_number_of_operations.py`
measured 0.96s, 0.40s, 0.41s (15 passed), under `MEDIUM_FLOOR_S` (1.0s), so it is `small` by default.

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
| implementer | sonnet | medium | UX-1484 | complete; 51k; Outcome corrected in #361's 9864b99b0, squashed into `2bcbaed9` | — |
| implementer | sonnet | medium | UX-1486 | complete; 78k | — |
| verifier | sonnet | high | four rows | complete; 48k; UX-1484 no-release claim reddened 3 of 3 | — |
| verifier | haiku | high | four rows, blind | complete; 50k; UX-1484 no-release claim reddened 3 of 3 | — |
| verifier | sonnet | high | UX-1482, UX-1486 | pending | — |
| integrator | sonnet | medium | merge round 180 into 181 | complete; 36k | — |
| implementer | sonnet | high | UX-1485 | complete; 62k; helper count already constant, guard only | — |
| implementer | sonnet | medium | UX-1487 | complete; 47k; cleared-MAKEFLAGS narrowing kept, recorded | — |
| verifier | sonnet | high | UX-1485, UX-1487 | complete; 55k; 1 narrowing, 1 unguarded arm | — |
| verifier | haiku | high | UX-1485, UX-1487, blind | complete; 37k | — |
| closer | haiku | medium | this round's close, UX-1485 and UX-1487 | complete | — |

Costs are `—`: the brief carries tokens, not dollars.
