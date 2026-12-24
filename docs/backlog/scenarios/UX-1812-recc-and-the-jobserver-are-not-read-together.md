# UX-1812: recc beside the jobserver has no reading, so the claim that freed cores are lent elsewhere is unmeasured

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1808`, `UX-1970` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:a quiet multi-core host with recc and buildbox-casd

**Guard:** tests/unit/test_the_recc_arms_are_one_reading.py (the reader's refusals and pricing, the script's five arms and KEEP); the table is a container rehearsal, not CI

## Motivation

recc removes compile work and `--jobserver auto` redistributes what is left, so a warm recc should free cores that other elements borrow. recc runs as a child of make and compiles under make's token on a miss; a hit holds the token for a `-M` preprocess. The claim is an argument until three arms are read on one quiet host: recc off, recc cache-only cold, recc cache-only warm, each under `auto`.

## Decomposition

Surfaces: `examples/11-serial-giant/check_jobserver_width.py`'s arms; an example project with a compile-bound element and a parallel neighbour; `UX-1808`'s per-element table. Input classes: off, cold, warm.

## Required Fix

A three-arm reading on one host with the cores busy, the per-element peak width, the token ledger's idle and starved shares, and `UX-1808`'s hit rate per arm.

## Out of Scope

Remote execution, and `RECC_USE_JOBSERVER`, which reads only `fifo:` auth while `auto` relays an fd pair.

## Acceptance Test

The reader refuses a cold arm with hits, a warm arm without, a recc arm with no block, a `js` arm with one, and a
mislabelled mode. The claim - `both-warm`'s neighbour peak above `js`'s by more than the repeat spread, or a lower
tokens-idle share, with `recc-warm` as the no-lending control - is the CodSpeed x86 thread's Outcome (Run A, 8
cores); this lane delivers the arms, the reader and a container rehearsal. The peak and the core count are the
signal, never the wall.

## Decision

A `recc` leg in `examples/11-serial-giant/graviton_arms.sh` that switches `PROJ` to examples/19, like the existing
legs, five builds per repeat: `js` (recc off, `--jobserver auto`), `recc-cold`/`recc-warm` (recc on, jobserver
off), `both-cold`/`both-warm` (recc on, auto). Each recc arm starts from an empty cache; its warm pass sets
`KEEP=1`, which skips `build()`'s `rm -rf ~/.cache/buildstream`, and runs `bst artifact delete giant.bst
neighbour.bst` first. `codspeed-probe.yml` gains `recc` as an arms choice (crosses #377's `runner` input; the
steward sequences). Reader `tools/recc_arms.py`: per arm the per-element peak width and work count, the hit rate and
the ledger's idle and starved shares (`plane2.jobserver_reductions`). Rejected: extending `jobserver_arms.py` (its
claim is an off/auto pair).
Files: examples/11-serial-giant/graviton_arms.sh
    .github/workflows/codspeed-probe.yml
    tools/recc_arms.py
    tests/unit/test_the_recc_arms_are_one_reading.py
Proof: container rehearsal `graviton_arms.sh recc` at `giant_lines 1800`, 1 repeat, the reader's table pasted.
Mutations: drop the cold-hits refusal (contaminated-cold test reds); ignore `KEEP` (the rehearsal's warm arm is
refused); swap the `js` and `recc-*` labels (mode check reds).
Size: 300
Invariant: none
Inputs: js; recc cold and warm; both cold and warm; a contaminated cold; a mislabelled mode.
Class: product.

## Outcome

**Premise:** held - the recc leg builds five arms from one script and one reader refuses every arm that is not one.
The container's numbers below are a rehearsal (4 vCPUs, noisy, one repeat), not the reading: the claim belongs to the
CodSpeed x86 thread's Run A.

### The gap, measured

```text
$ git show 1f48430d7:examples/11-serial-giant/graviton_arms.sh | grep -c recc          # and codspeed-probe.yml
0
0
$ git ls-tree 1f48430d7 tools/recc_arms.py | wc -l
0
```

### After

```text
$ PATH=$PATH:/tmp/bstvenv/bin OUT=$S/arms REPEATS=1 GIANT_LINES=1800 sh examples/11-serial-giant/graviton_arms.sh recc
real 4m44s (5 builds, BuildStream 2.8.2, /usr/bin/bwrap, 4 vCPUs)         # under the 40 minute cut: giant_lines 1800 kept
$ python3 -m tools.recc_arms $S/arms                                       # rc=0
arm        rep giant pk/work neigh pk/work  hits  miss  rate  idle starved  wall s  cost s avoid s*
js           1         2/528         2/528     -     -     -  0.00    0.07      51       -        -
recc-cold    1         4/785         4/528     0   257  0.00     -       -      56    15.5        -
recc-warm    1         4/271         4/528   257     0  1.00     -       -      26    14.8     29.7
both-cold    1         3/785         3/528     0   257  0.00  0.07    0.54      54    15.1        -
both-warm    1         2/271         2/528   257     0  1.00  0.11    0.64      47    14.7     29.7
* priced from the arm's cold pass: cold compile CPU / compile runs x warm hits; cost = recc + deps CPU
```

257 hits warm, 257 misses cold, as UX-1970 read. `both-warm`'s neighbour peak (2) equals `js`'s (2) here: no lending
shows on 4 vCPUs at one repeat, and one repeat has no spread to compare against.

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| M1 | cold-hits refusal dropped | 1 failed (`test_a_cold_arm_with_hits_is_refused`) |
| M2 | `js` and `recc-*` modes swapped in `MODES` | 4 failed (true arms, js with a block, mislabelled mode; verifier recount) |
| M3 | `build()`'s wipe made unconditional (KEEP ignored) | 1 failed (script test); the rehearsal's warm arms refused, above |
| M4 | warm-without-hits refusal dropped | 2 failed |
| M5 | js-with-a-block refusal dropped | 1 failed |
| M6 | recc-arm-with-no-block refusal dropped | 1 failed |
| M7 | jobserver-mode check dropped | 1 failed (`test_a_mislabelled_mode_is_refused_both_ways`) |
| M8 | `artifact delete` removed before the warm pass | 1 failed (script test) |
| M9 | avoided CPU not priced | 1 failed (pricing test) |
| M10 | warm priced from the other pair's cold pass | 1 failed (pricing test) |
| M11 | cost drops the deps runs | 1 failed (pricing test) |
| M12 | a recc capture loses `$RECC_CAPTURE` | 1 failed (script test) |
| M13 | refusal no longer names the reason | 1 failed (no-counters test) |
| M14 | warm-with-misses refusal dropped (verifier hold; Restores: a warm arm is all hits) | 1 failed |
| M15 | reader step's `shell: bash` dropped (verifier hold; Restores: a refusal fails the job) | 1 failed |

### Deviation from the Decision

Five. (1) The reader refuses five things, not four: a recc block with no counters, its `metrics_reason` named, is the
fifth. (2) `codspeed-probe.yml` also gets a step that runs the reader for the `recc` leg, and `recc` joins the default
matrix; `inputs` (#377's block) is untouched. (3) `REPEATS` and `GIANT_LINES` env vars added to the script;
`RECC_CAPTURE` is empty until UX-1808's `--recc-metrics redirect` flag lands (one line). (4) Per the coordinator, a warm
arm's avoided CPU is priced from its own cold pass, because a warm capture has no compile run to price from. (5) The
last script edit (`RECC_CAPTURE`, empty) came after the rehearsal; `sh -n` and the guard cover it.

### The reading (round 282, 2026-12-23)

bga-bench run 51428157906, x64, 8 usable CPUs, `giant_lines 9800`, 3 repeats, `python3 -m tools.recc_arms` ([its rows](../../audits/data/round-282-recc/codspeed.txt)):

```text
arm        giant pk  neighbour pk  neighbour mean  hits  idle       starved  wall s
js              7-8           7-8         3.6-4.0     -  0.10-0.14     0.00  24.43-24.83
recc-cold         8             8             7.2     0  -                -  28.40-28.82
recc-warm         7             8         7.1-7.2   257  -                -  15.70-15.80
both-cold         7           7-8         3.0-3.1     0  0.14-0.16     0.00  28.50-28.82
both-warm       3-4             8             5.6   257  0.21-0.24     0.00  16.79-16.80
```

The claim, as the Acceptance Test words it, does not hold: `both-warm`'s neighbour peak (8) is inside `js`'s (7-8), and its
idle share is higher. The lending it stands for shows in the mean: beside a warm giant the neighbour runs 5.6 wide, beside a
cold one 3.0, and 3.6-4.0 with no recc. `recc-warm` stays 6% ahead of `both-warm` (`UX-3183`).

## Notes

The `KEEP` skip, read off a real build (the script's wipe made unconditional, same fixture):

```text
$ python3 -m tools.recc_arms $S/arms-nokeep                                # rc=1
recc-warm    1         4/785         4/528     0   257  0.00     -       -      49    14.1      0.0
both-warm    1         3/785         3/528     0   257  0.00  0.57    0.02      49    15.0      0.0
NOT AN ARM: recc-warm: warm arm with 0 hits (repeat 1)
NOT AN ARM: both-warm: warm arm with 0 hits (repeat 1)
```

```text
$ python3 -m pytest -q tests/unit/test_the_recc_arms_are_one_reading.py
13 passed
```
