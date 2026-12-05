# UX-1539: the seed-walk figures live only in session scratchpads, so the round's seed counts cannot be reproduced from the tree

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-182 close, checking the seed figures against the tree | **Serves:** — | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_seed_walk_names_its_reds_and_its_exclusion.py`

## Motivation

The round's "0 of 3000 seeds" figures come from `walkrange.py` over seeds 0-2999 (the 300-step walk). That script lives in session scratchpads. A later round cannot rerun it from the tree, so the figure cannot be reproduced.

Class: process.

## Decision

- **Route:** a tracked tool, `tools/dev_seed_walk.py`, that runs the 300-step walk over a seed range and asserts the judged invariant per seed.
- **Exclusion:** the known ENOSPC-refused-final case is excluded by name and printed, never silently skipped.
- **Rejected:** keeping the script in scratchpads (not reproducible); counting the exclusion silently (hides the judgement).

## Decomposition

surfaces: `tools/dev_seed_walk.py` (new); the walk it calls
guards: the tool's own run over a fixed range prints the red count and the excluded seeds
gap: the round's seed figures have no tracked source
track: bounded

## Required Fix

Add `tools/dev_seed_walk.py <lo> <hi>`: runs the walk per seed, asserts the judged invariant, prints the red seeds and the excluded ENOSPC seeds by name, and exits nonzero on any red seed outside the exclusion.

## Out of Scope

The walk's harness and the invariant's wording. Fixing the ENOSPC-refused-final case.

## Acceptance Test

`dev_seed_walk.py 0 2999` prints the red count and the excluded seeds for the round's 3000-seed range. Mutation: drop the exclusion list (the excluded seeds go red).

## Outcome

## Outcome (round 205, 2026-12-05) — 🟢 Done

**Premise:** half held. Since UX-1640 the walk has a tracked entry point, `python3 -m tests.jobserver_harness FIRST
LAST`, which nine task files already cite, and the ENOSPC exclusion became `Harness.kept_out`, a set of rows kept out
by signature. What it still lacked: it exited 0 with red seeds, and it never printed what it kept out.

**Route moved:** no `tools/dev_seed_walk.py`. A second entry point would split the citations; the harness's `main()`
now prints `kept out by signature: <rows>` and returns 1 on any red seed.

### The reading, from the tree

```text
$ time python3 -m tests.jobserver_harness 0 3000 --landed     # cd1c38282 + this commit, 4 cores, load ~7
0 red of 3000
close interrupt=855, create decisions=621, create ledger=647, regrow decisions=991, regrow ledger=1290, ...
real 3m40.8s
$ python3 -m tests.jobserver_harness 0 3000 --release UX-1721; echo $?   # the exclusion dropped
12 red of 3000
120 Violation: a broker final row: vault + outstanding 11 > ceiling 10
... (286 365 381 821 1082 1503 1885 1927 1967 2167 2932, the same Violation)
kept out by signature: none
1
```

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| 1 | drop the `kept out by signature` line | `test_a_green_range_exits_0_and_names_every_row_kept_out`, `test_a_released_row_leaves_the_exclusion` |
| 2 | `main` returns 0 on a red seed | `test_a_red_seed_is_printed_and_exits_1` |
| 3 | `--release` no longer removes the row | `test_a_released_row_leaves_the_exclusion` |
| 4 | `__main__` drops `sys.exit` (the verifier's survivor) | `test_the_process_exit_status_is_mains` |

### Deviation

The Decision's new tool is the harness's own `main()`; the ENOSPC-refused-final exclusion is now `kept_out`,
whose one row today is UX-1721, and its 12 seeds are the exclusion's measured weight.

