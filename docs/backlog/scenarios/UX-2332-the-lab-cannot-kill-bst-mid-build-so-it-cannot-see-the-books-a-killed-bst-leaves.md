# UX-2332: the lab cannot kill bst mid-build, so it cannot see the books a killed bst leaves

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's payoff bar for the lab (2026-12-19 09:04Z): re-plant UX-2236's late kill and see the lab catch it; the lab had no kill | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_lab_kills_bst_late_and_judges_the_books.py

## Motivation

UX-2236 (a late SIGKILL of the patched bst reads `balanced:false`) was found by CI's single killed-bst step, one kill
per push. The lab runs only builds that finish, so C1's reckoning of a pool after a killed bst never ran, and the
lab could not be checked against a defect known to exist.

## Decomposition

surfaces: `tools/vcpu/lab.py` (`expand`, `run_id`, `capture`, `kill_bst`, `harness_checks`, `--kill`)
guards: the plan holds a kill run per pool arm, N, seed and time; a landed kill excuses the exit and a missed one refuses; bst and its cc1 are found through the process tree
gap: no run kind ends the build early
track: judgement

## Required Fix

`--kill S,S` adds a `kill` run per pool arm, N and seed: S seconds after a cc1 first runs under the run's bst (CI's
UX-2220 shape), the lab SIGKILLs it. The exit check passes only when the kill landed; C1-C4 judge the books as usual.

## Out of Scope

Fixing UX-2236; a kill of anything but bst.

## Acceptance Test

The plan for `--kill 3,20` at N 4 and 13 over `off,patched` holds four kill runs, all `patched`; a kill run's exit
check passes only when the kill landed; `_is_bst`/`_under` find bst and its cc1 in a fake process table.

## Outcome (round 230, 2026-12-19) — 🟢 Done

**Premise:** held. The lab had no run kind that ends a build early.

### The close, measured: the positive control

```text
$ python3 -m tools.vcpu.lab topo-8baf86f4d8d2 --out pc3 --cores 13,32 --arms patched --seeds 1,2 --repeats 1 --kill 4,8,14
normal  4 runs: 3 passed C1-C4, 1 refused (lateness p99 82.6 ms)
kill   12 runs: 8 landed mid-build -> failed C1 ("vault 0 != pool 12: 12 tokens not home"; N32 30-31 of 30-31)
                1 refused at mark (host not quiet), 2 k14 at N32 never landed (build done: exit 0 -> refused)
```

The 8 failures are UX-2236 (its Motivation carries the final row): the lab caught the defect it was built to
re-plant, 8 of 8, with the whole pool lost rather than CI's one token. A landed kill excuses C4's exit; a kill that
never lands refuses the run rather than passing it.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | `off` gets kill runs too | plan test |
| A2 | a missed kill's exit passes | exit test |
| A3 | C4 ignores `killed` | C4 test |
| A4 | summarize folds kill runs into the normal row | summarize test |
| A5 | `_under` always true | process-tree test |

### Deviation from the Required Fix

None.
