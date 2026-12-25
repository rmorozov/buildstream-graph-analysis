# UX-1792: `bga correlate --format json` refuses in a `{"refused": ...}` object, and no guide names it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's review pass, 2026-12-05 | **Serves:** a CI job that reads `bga correlate --format json`'s stdout | **Topic:** docs | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** tests/unit/test_a_refusal_says_what_to_do.py

## Motivation

`UX-1376` made a run with no Plane 2 report refuse in JSON under `--format json` (`bga/cli.py:2186`), exit 2, stdout
an object that is deliberately not schema-stamped (its Outcome: "not a correlation document").

```text
$ bga correlate tests/fixtures/golden/mixed_task_kinds --format json 2>/dev/null; echo "rc $?"
{
  "refused": "no_plane2_report",
  "reason": "tests/fixtures/golden/mixed_task_kinds has no Plane 2 report: the run was captured without Plane 2, and correlate joins both planes. Pass a Plane 2 report as the second argument, or point this at a snapshot captured with Plane 2 (`bga correlate @last`)."
}
rc 2
$ grep -c "no_plane2_report\|\"refused\"" docs/guides/cli.md docs/guides/json-contracts.md docs/guides/ci-comment.md README.md
0 in each
```

A reader parsing stdout as `correlate/v1` finds no `schema` key and no sentence saying that is the refusal.

## Decomposition

surfaces: `docs/guides/cli.md` (the `bga correlate` section, `:1374`), `docs/guides/json-contracts.md`
guards: `test_the_documents_keep_up_with_the_contracts.py` reads published ids; this object has none, so it reads nothing
gap: an unstamped JSON shape is outside the contracts guard by design
track: bounded

## Required Fix

One sentence in `docs/guides/cli.md`'s `bga correlate` section: under `--format json` a refusal is `{"refused": <code>, "reason": ...}` on
stdout, exit 2, and carries no `schema`; `no_plane2_report` is its one code.

## Out of Scope

Stamping the object with a schema id; other commands' refusals.

## Acceptance Test

`grep -c "no_plane2_report" docs/guides/cli.md` is 1, and a guard reads the code from `bga/cli.py` and requires it there.
Mutation: the code renamed in `cli.py` (red).

## Outcome (round 318, 2026-12-25)

**Premise:** aged by `UX-3703`: the object carries a `schema` now, so the sentence says that instead. `cli.md`'s `correlate` section names
`no_plane2_report`, exit 2 and `refusal/v1`; `json-contracts.md` holds the shape.

**Mutations:** the code renamed in `cli.py`, 1 failed.

**Deviation:** the row wanted a sentence on an unstamped object; stamping it was `UX-1900`'s other way out.
