# UX-3940: elements that share a build root read as outside the job pool they joined

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the overview of 2026-12-26, evening, on the day's freedesktop-sdk captures (Ruslan's choice; round 334) | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py`

## Motivation

A project may give every element one `build-root`, as freedesktop-sdk does. The shim names its decision row by that directory, so `UX-2187` left the row with no name and a list of 119
owners. The job pool's table then has no row for the element and guesses from its width: 11 elements that all joined are "outside the pool". The same report's `invocation_correlation`
already says which sandbox is which element.

```text
$ python3 pool_verdict_repro.py captures/fdsdk/a5eb956a-incremental_jsauto*/native-report.json      (4 captures, the same in each)
  rows 25 without an element 23 named by sandbox 25     decisions {'joined': 25}
  now    outside the pool 11, unknown_kind 10, held 1, offered, not drawn 1
```

A second cause stood behind it. `held` means a wrapped tool that logged the tokens it kept, but was read off any element with a `make` or a `ninja` in it: where every element has a build
root of its own, one that drew from the pool read `held` with no tokens.

## Decomposition

surfaces: `bga/plane2.py`, `bga/correlate.py`, `bga/cli.py` (the pins), the tracer's report, `tools/jobserver/ledger.py`
inputs: one root for all; a root each; a script's or an integration sandbox with no root; a shim pid that came round again; a sandbox nothing names; a capture taken before the fix
track: bounded: the names are in the report

## Decision

```text
Route:     `name_decisions(rows, {sandbox: element}, {pid: sandboxes})` in `bga/plane2.py`. A row that names no element takes its sandbox's, if that is one of the row's owners.
           The capture calls it with the names its own records went by, so `plane2.json` holds them; the analysis calls it on a report written before, with `invocation_correlation`.
           `held` asks for a token count. An element that ran and has no row, where a row nobody could name may be its own, reads null and not `unknown_kind`.
Rejected:  the shim naming its element: it does not know it. A verdict for a row nobody can name.
Files:     bga/plane2.py, bga/correlate.py, bga/cli.py, bga/schemas.py, tools/bst_native_build_tracer.py, tools/jobserver/ledger.py, docs/guides/jobserver.md
Guard:     tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py
Mutation:  the table in the Outcome
Class:     product
```

## Required Fix

Each decision row is named by its sandbox. No element that joined reads as outside the pool, and none reads as holding tokens that it did not log.

## Out of Scope

Who used the slots (`UX-3742`). `drew` still means "ran more than its `max-jobs` at once", which a pool no wider than `max-jobs` never shows.

## Acceptance Test

The four captures read 0 elements outside the pool. Two sandboxes of one root are named in the published rows, by a pid each and by one shared pid; a row nobody can name changes no
verdict but to null. Mutation: the rows left unnamed (red).

## Outcome (round 334, 2026-12-26) — 🟢 Done

**The gap** is the Motivation's block, run again on `13addcc87`: the same in 4 of 4 captures.

**The close**, `compute_jobserver_block` on the same four reports, unchanged on disk:

```text
before, each     outside the pool 11, unknown_kind 10, held 1, offered, not drawn 1
now, 3 of them   drew 12, offered, not drawn 11
now, the first   drew 11, offered, not drawn 12          (run 51929247306: components/expat.bst ran no wider than its max-jobs)
```

- `components/expat.bst` was the `held` one: its ninja read the pool itself and logged nothing.
- A pinned element behind a shared root had every one of its root's owners refused a `max-jobs` advice. Now it alone is, where its sandbox names it.
- Published: a named row has no `candidates`, as a row whose root has one owner never had. A row that stays unnamed has `unplaced: true`, one more optional field of a row.

**The acceptance run**, at `1b7be6908`; `*` is each of the four `a5eb956a-incremental_jsauto*` branches under `captures/fdsdk/`, its `capture.tar.gz` unpacked in a directory of its name:

```text
$ python3 docs/audits/data/round-334/pool_verdicts.py */native-report.json; echo "exit $?"
a5eb956a-incremental_jsauto-b4j4-51929247306: 25 rows joined; drew 11; offered, not drawn 12
a5eb956a-incremental_jsauto-b4j4-51986208117: 25 rows joined; drew 12; offered, not drawn 11
a5eb956a-incremental_jsauto-b4j4-51992599427: 25 rows joined; drew 12; offered, not drawn 11
a5eb956a-incremental_jsauto_nogate-b4j4-51929245489: 25 rows joined; drew 12; offered, not drawn 11
exit 0
$ python -m pytest -q -p no:xdist tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py
19 passed in 0.78s
```

The same command at `13addcc87` prints `outside the pool 11` on each line and `exit 1`.

**The task's mutation**: `jobserver_decisions` in `bga/plane2.py` returns `report.get("jobserver_decisions") or []`, the rows left unnamed:

```text
$ python -m pytest -q -p no:xdist tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py
E   AssertionError: assert {'a.bst': Non...'c.bst': None} == {'a.bst': 'dr...ide the pool'}
FAILED ...::test_elements_of_one_build_root_are_each_told_that_they_joined
6 failed, 13 passed in 0.79s
$ python3 docs/audits/data/round-334/pool_verdicts.py */native-report.json; echo "exit $?"      (first line of four)
a5eb956a-incremental_jsauto-b4j4-51929247306: 25 rows joined; no verdict 21; offered, not drawn 2
exit 1
```

| mutation | reddened |
|---|---|
| the old report's rows are not named | 6 |
| `candidates` kept on a named row | 3 |
| a name outside the row's owners taken | 1 |
| the root's one owner overruled | 1 |
| a reused pid's count ignored | 1 |
| `held` by having run | 1 |
| an untold row reads `unknown_kind` | 1 |
| an element that ran nothing reads untold | 1 |
| the last row speaks, an integration sandbox's too | 1 |
| the advice reads the raw rows; a pin with no owner holds nobody | 1, 1 |
| the capture's records name none; the run hands no names over; the report leaves its rows | 2, 1, 2 |
| `unknown` taken as a name | 1 |
| a row the capture left unnamed not marked, or the mark unread | 1, 1 |
| an integration row speaks for a build no one could place | 3 |
| the shim's tag read as a name, in the rows and in the table | 1, 1 |
| tokens credited by the named rows | 1 |
| the last row speaks to `tools/vcpu/checks.py` | 1 |
| an integration sandbox's pin refuses its element's build the advice; or refuses it where it is the only row | 1, 1 |

**The breaker** on `27d87c230`: 0 High, 5 Medium, 3 Low, each reproduced. All are fixed in the same change: a reader named a row that the capture had refused to
name; an integration row spoke for a build row no one could place (two forms); the naming withheld tokens that an element had really held; with no `bst show` the shim's tag passed for a name; a pin with no owner refused the advice to nobody.
Codex on PR 573: an integration sandbox's pin refused the advice to a build that was not pinned. Fixed.
A row the capture could not name now carries `unplaced`, which an earlier reader ignores.

**Deviation:** none. That `drew` compares with `max-jobs` and not with the pool is `UX-3742`'s.
