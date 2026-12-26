# Round 298 - what a second outsider still tripped on

Run on 2026-12-24 on `claude/project-thread-odkxjm`, base main `984364401`, joined with `dd13dd959` and `e727d6603`. A second outsider walk on example 06 found all three
planted faults without opening a guide and stalled eleven times, nine of them on bga's own output. Ruslan chose to fix the
findings and to build no agent skill. The nine are UX-3414 to UX-3422; UX-3423 is the join's own, and
UX-3426 is an old capture defect that CI met here.

```text
closed        UX-3414 (a blast counts what a change rebuilds), UX-3415 (compare's verdict allows for its unchanged elements),
              UX-3416 (the compare step says how it judges), UX-3417 (a short baseline set is named),
              UX-3418 (a pin's worth stops at the CPU floor), UX-3419 (sweep agrees with the Builders line),
              UX-3420 (the joint saving's terms add up), UX-3421 (one first fix), UX-3422 (whatif leads with the runtime edge),
              UX-3423 (one Verification Log entry for the join), UX-3426 (a START line printed late loses its sandbox)
filed         UX-3424 (a gate fails unchanged builds on a slower host), UX-3425 (a few elements' regression drowns in the total),
              UX-3427 (a killed build) and UX-3428 (a short sandbox), both against the same late START line
left          UX-3410 to UX-3413 stay open; `analyze` still says a pin is worth 7.0 s beside correlate's "at most 4.8 s"
              (UX-3418's Outcome); its LB_cpu line divides by a CPU budget that nothing enforced
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`bga blast engine.bst` on the walk's fixed project said 9 of 11 elements and now says 2: the others wait for it at run time only,
and their cache keys do not move. JSON gains `rebuild_count`; `downstream_count` is as it was, `top_blast_radius` and
`weighted_duration_us` now follow the rebuild.

`bga compare` claims IMPROVED or REGRESSED only where both ends of what the unchanged elements did give that verdict. The walk's
two pairs of builds of one change, called improved and regressed, are now "no change beyond host speed", with the size of
change that would not show. A gate's exit code is as it was. The price is a
change missed on short builds. Of 200 random pairs a row, five elements unchanged and two re-keyed, those given a direction:

```text
$ PYTHONPATH=. python3 docs/audits/data/round-298/compare_rates.py 200    # in this tree, and in one of main 984364401
                                     main                         this round
5-15 s, unchanged          improved 66, regressed 65     improved 4, regressed 3
5-15 s, host +15%          improved 53, regressed 122    improved 3
5-15 s, +25%               improved 6, regressed 185     regressed 122
60-180 s, unchanged        improved 55, regressed 61     improved 1, regressed 3
60-180 s, +25%             improved 5, regressed 193     regressed 187
```

`bga whatif --drop-edge` leads with the runtime figure (33.4 s to 13.0 s on the walk's first capture). `sweep`, `correlate` and
`analyze` no longer advise more than the host's cores allow.

## Budgets raised, for the owner's veto

- The xl export's data half: 335,000 to 362,800 B, `rebuild_count` on 4,002 elements
  (`tests/unit/test_the_exports_data_half_has_a_budget.py`).
- Report size: 138,400 B at 60 elements and 294,450 B at 250 (`tests/unit/test_the_invariants_hold_for_any_shape.py`).
- The selector's p90 82 to 83 and max 282 to 289, seven new guards that run the CLI
  (`tests/unit/test_the_loop_stays_fast.py`).

## Checks

Three sonnet verifiers held all three tracks; each hold is in its row's task file. A fourth attacked the joined head, a walker
read its page and a guard-auditor its tests. What they found is fixed: the size that would not show left out the baseline runs'
own range, the page left out the range, a card's detail and step disagreed, a card called an element widest beside a wider one,
two texts still said "downstream" for a rebuild, two guards could not fail, and a threshold was twice its reading.
The walk's commands, repeated on the joined head over its ten stored runs, give one answer on every surface.

The committed simulation is `tests/unit/test_the_range_holds_its_false_share_in_a_seeded_simulation.py` (400 seeded trials a cell).

The advisor, asked by Ruslan, said merge after two text fixes, both made: the changelog says which figures a script sees shrink,
and `cli.md` says that a gate fails unchanged builds on a slower host. It found the width of the range right (three standard
errors) and filed what the range does not solve as UX-3424 and UX-3425. Codex found a division by a zero ratio and a sentence that
read only the elements with a task, then a CPU bound taken from rounded minutes; all three are fixed.

## Breaker Lows

- low · `tools/native_trace_to_chrome_trace.py` · ordering · wrong-figure · `compute_clock_offset_us` takes a START line printed late as the anchor's start, so every Plane 2 slice of the timeline shifts by the lag · `a START read 1.46 s late: slices 1.46 s late`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| walker | sonnet-5-6 | unknown | outsider walk, examples/06 with its fault comments stripped: found UX-3414..UX-3422 | 3 of 3 planted faults, no guide opened, 11 stalls | 90k | 17 | 9.3 m | $0.50 |
| implementer | sonnet-5-6 | unknown | UX-3414 | held and fixed; its first commit redefined `downstream_count` and made the junction rollup quadratic | 1987k | 185 | 196 m | $9.24 |
| implementer | sonnet-5-6 | unknown | UX-3415..UX-3417 | held and fixed; the range estimator was replaced twice | 2176k | 179 | 207.7 m | $10.96 |
| implementer | sonnet-5-6 | unknown | UX-3418..UX-3422 | held and fixed; 423 random joint-saving cards add up, 45 sweep cells agree | 2690k | 251 | 244.8 m | $13.69 |
| verifier | sonnet-5-6 | unknown | UX-3414 | HOLD, all fixed | 522k | 51 | 89 m | $2.27 |
| verifier | sonnet-5-6 | unknown | UX-3415..UX-3417 | HOLD, all fixed | 575k | 54 | 148.4 m | $2.47 |
| verifier | sonnet-5-6 | unknown | UX-3418..UX-3422 | HOLD, all fixed | 1505k | 91 | 181.9 m | $5.30 |
| integrator | sonnet-5-6 | unknown | UX-3414..UX-3422 | joined three tracks; four reds only the join showed, two budgets raised | 887k | 70 | 328.3 m | $3.08 |
| verifier | sonnet-5-6 | unknown | the joined head | three Lows, all fixed; rebuild sets agree over 7,000 random cases | 476k | 71 | 39.3 m | $2.74 |
| walker | sonnet-5-6 | unknown | the page of the joined head | seven points, all fixed | 145k | 36 | 5.4 m | $0.99 |
| guard-auditor | haiku-5-5 | unknown | 31 changed test files | two guards that could not fail and two loose ones, all fixed | 214k | 79 | 16 m | $0.79 |
| researcher | sonnet-5-6 | unknown | architecture review 67 | seven stale or missing sentences | 161k | 38 | 2.2 m | $0.69 |
| advisor | fable-5-2 | unknown | PR 531 | merge after two text fixes; two rows filed from it | 103k | 17 | 10.6 m | $1.82 |
| breaker | opus-5-6 | unknown | UX-3426 | no High; two older defects filed, one Low noted | 79k | 11 | 4.9 m | $0.74 |
| session | opus-5-5 | unknown | UX-3414..UX-3423 | filed, briefed, joined and closed; the transcript's total less round 284's row | 643k | 276 | 515.6 m | $15.75 |
