# UX-2750: the "alone" re-timing of a slow file runs beside the rest of the suite

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `25f6d2875`, test (3.14), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_slow_file_says_which_file.py`

## Motivation

`test_the_same_report_confirmed_clears_it` writes a false 51.0 s for a real small file and expects the shipped re-run to
clear it. That re-run is one process, but inside `make test` the other xdist workers still run beside it. Job
158207919829 redded on it, and the same commit passed on a re-run:

```text
tests/unit/test_a_batch_of_sandbox_exits_reads_the_ledger_once.py  1.6s  listed small, measured medium (alone, single process)
```

The floor is 1.0 s. The file is recorded at 0.22 s and took 0.34 to 0.40 s in a container.

Seen again the same day: main's test (3.12) at `bc803a00b`, job 158350291338, the same file at 1.3 s and nothing else red.

## Decomposition

surfaces: the clause's choice of file, or what its confirmation re-run times
input classes: a quiet host; a host with every core busy; a file that is really slow
gap: a clause that never re-runs a file would pass with the confirmation broken
track: judgement

## Required Fix

The clause's verdict does not depend on what else the host runs, and it still exercises the shipped re-run.

## Out of Scope

The tier gate's own re-run in CI, which starts after the suite has ended.

## Acceptance Test

The clause passes 20 times out of 20 beside a load of twice the host's cores, and reds when the confirmation re-run is skipped.

## Decision

The clause takes the cheapest file on CI's record, not the first in the alphabet under half the floor. The re-run stays the
shipped one. The file it takes now costs 0.00 s of a 1.0 s floor, where the one that redded cost 0.22 s.

## Outcome

```text
$ for i in 1 2 3 4 5 6 7 8; do timeout 300 python3 -c 'while True: pass' & done        (nproc: 4)
$ for i in $(seq 20); do python3 -m pytest -q -n0 -p no:cacheprovider tests/unit/test_a_slow_file_says_which_file.py \
    -k test_the_same_report_confirmed_clears_it >/dev/null && ok=$((ok+1)); done; echo "$ok of 20 green"
20 of 20 green        (78 s in all)
```

| mutation | reddened |
|---|---|
| `confirm` keeps each row without a re-run | this clause, 1 of 155 |
| `confirm` drops each row without a re-run | this clause, 1 of 155 |
| `confirm` takes 0.0 s for every row, no re-run | this clause, 1 of 155 |
