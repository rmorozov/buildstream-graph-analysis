# UX-1593: five `plane2.json` jobserver keys shipped in this window have no guide, and no `bga` command reads four of them

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 43, 2026-12-04 | **Serves:** R4 — an operator asking where the pool's tokens were held, waited for or taken | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_pool_key_has_a_guide_row.py`

## Motivation

Checklist item 4, the shape of review 42's `UX-1496`/`UX-1499`: shipped behaviour with no sentence
outside a task file. `UX-1514`, `UX-1515`, `UX-1517`, `UX-1524` and `UX-1542` each published a
key in `plane2.json` (`plane2/v4`, which is written and not printable, so `--schema` lists none):

```text
$ git grep -n "jobserver_holds\|jobserver_rows_rejected\|jobserver_waits\|jobserver_escapes" -- docs README.md ':!docs/backlog' ':!docs/audits' | cut -c1-70
docs/design/jobserver-protocol.md:154:`ninja` on the FIFO is not recorded. The report's `j
docs/design/jobserver-protocol.md:216:`jobserver_escapes` names each per element with its
$ git grep -n "jobserver_holds\|jobserver_waits\|\"decisions\"" -- bga | wc -l
0
$ grep -c "decisions\|jobserver_holds\|jobserver_waits" docs/guides/cli.md   # cli.md:1353 lists conservation, leaks_by_cause, token_seconds
0
```

`jobserver_holds` (hold time per tool and element, `UX-1514`) and `jobserver_rows_rejected` appear
in no document; `jobserver_waits` (`UX-1517`) and `jobserver_escapes` only on the protocol page;
`jobserver_pool.decisions` (`UX-1515`) only there too. `bga/` reads `jobserver_escapes` (the
`pool-escape` finding, `cli.md:821`) and none of the other four (`correlate.py:2235` reads `jobserver_pool`'s ceiling and mode only;
`jobserver_rows_rejected` occurs at `bga/plane2.py:262` and `:329`, where it is written), so a reader asking which
tool held tokens longest has `plane2.json` and the protocol page, and no guide says so.
`CHANGELOG.md`'s Unreleased row names `jobserver_shares`, `jobserver_waits` and
`proxy_empty_s`, which is a delta, not a place to look a key up.

## Decomposition

surfaces: `docs/guides/jobserver.md` (a section on reading the pool's own measurements) or the `--jobserver-pool` entry at `docs/guides/cli.md:1353`
guards: the key list from `tools/jobserver/ledger.py:report_block` and `bga/plane2.py:JOBSERVER_REDUCTIONS`
gap: whether holds and waits belong on the page (a viewer row) or stay a file read — a product call
track: judgement — where a number is published is the reader's call

## Required Fix

One section naming each `jobserver*` key `report_block()` writes, its unit and what an empty value
means, in the guide the operator opens for the pool; or a row that gives holds and waits a reader
in `bga analyze` and says so. Either way `cli.md:1353` points at it.

## Out of Scope

A viewer chapter (`UX-1514` left it out); re-measuring any of the five.

## Acceptance Test

A guard reads the `jobserver*` keys `report_block()` and `JOBSERVER_REDUCTIONS` write against the
chosen document; a key added to one and not the other reddens it. Mutation: add a key to
`report_block` (red).

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held, and wider: the capture writes 18 `jobserver*` keys, and `jobserver_seed`,
`jobserver_seed_bound`, `jobserver_admission_pool`, `jobserver_kinds_read`, `jobserver_wrappers`,
`jobserver_pool_series` and `jobserver_tokens_unmapped` were in no guide either.

### The gap, measured

```text
$ git grep -l "jobserver_holds\|jobserver_rows_rejected" -- docs README.md ':!docs/backlog' ':!docs/audits'   # main 3ca511e7
(no output)
$ python3 -c "<the guard's _published(): report_block, ledger_reductions, the tracer's report[...] =, JOBSERVER_REDUCTIONS>"
18 keys
```

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_every_pool_key_has_a_guide_row.py
2 passed in 0.27s
```

`jobserver.md` gains "Where the pool's own numbers are": one row per key with its unit and what empty means, and
which `bga` reads (holds and waits have no reader). `cli.md`'s `--jobserver-pool` entry links it.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | `block["jobserver_spans"] = {}` added to `report_block` | 1 of 2 |
| M2 | a `"jobserver_probe"` key in `report_block`'s dict literal | 1 of 2 |
| M3 | the `jobserver_holds` row deleted | 1 of 2 |
| M4 | `cli.md`'s pointer removed | 1 of 2 |

The guard's first run named `jobserver_seed_bound`, which the tracer writes outside `report_block`; the table
missed it until then.

### Breaker (round 200)

The breaker reproduced a wrong cell: `jobserver_shares` counts ticks with a core idle (`busy < capacity - 1`), not
under load; the row now says so, as `json-contracts.md` does. Two mutants passed: a tracer
`report.update(jobserver_cgroup_cap=...)` (the guard read only `report["..."] =`; it now reads `update` and
`setdefault` by `ast`), and empty shares `0.0` -> `None` (a third test now checks the four reductions' empty
values against `ledger_reductions([], None)`). M5 and M6 (those mutants) each redden 1 of 3.

### Deviation from the Required Fix

The Required Fix's first option, a guide section; holds and waits stay a file read, since `UX-1514` kept them off
the page and a reader in `bga analyze` is a product call this row does not take. The guard reads the tracer's
`report["jobserver*"] =` writes as well, so a key written outside `report_block` cannot escape it.
