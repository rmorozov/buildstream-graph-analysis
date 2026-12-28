# UX-1900: `bga correlate --format json` refuses a run with no Plane 2 report as `{"refused", "reason"}`, an object with no `schema` stamp that no guide or contract names

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 47, 2026-12-06 | **Serves:** a CI script that reads `bga correlate --format json` and meets a snapshot captured without Plane 2 | **Topic:** contracts | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_refusal_says_what_to_do.py

## Motivation

`UX-1376` (round 201) made the refusal a JSON object under `--format json`. The object is not one of the two published
`correlate` ids and `json-contracts.md`'s correlate section, which says the join "was unversioned until round 25" and is
`correlate/v2` now, does not mention it:

```text
$ python3 -m bga.cli correlate tests/fixtures/golden/mixed_task_kinds --format json 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);print(sorted(d), d['refused'], 'schema' in d)"
['reason', 'refused'] no_plane2_report False       # exit 2; bga/cli.py:2178 `_refuse_without_plane2`
$ grep -c "no_plane2_report" docs/guides/json-contracts.md docs/guides/cli.md README.md
docs/guides/json-contracts.md:0
docs/guides/cli.md:0
README.md:0
$ python3 -c "import bga.contracts as c;print([i for i in c.ids() if 'correlate' in i])"
['correlate/v1', 'correlate/v2']
```

A consumer that branches on `schema` finds none on this one stdout, and `json-contracts.md:642` ("a refusal is a value,
not a gap") describes refusals that sit inside a stamped document, not a bare one.

## Decomposition

surfaces: `bga/cli.py` (`_refuse_without_plane2`), `docs/guides/json-contracts.md` (the two-plane join section), `bga/schemas.py`
guards: `test_correlate.py`; none reads the object against a document
gap: a refusal shape is published by a command and named by nothing
track: judgement — the object is stamped, or it is documented as the one unstamped refusal and why

## Required Fix

Either the refusal carries a `schema` stamp that `schemas.py` and `json-contracts.md` name, or the correlate section
says: exit 2, stdout `{"refused": "no_plane2_report", "reason": ...}`, no `schema`, and stderr says the same in text.
A guard reads each `"refused":` object a command prints against a sentence in the contracts guide.

## Out of Scope

Other commands' refusals (`bga compare` exit 6, the capacity model's `refusal` block).

## Acceptance Test

`grep -c "no_plane2_report" docs/guides/json-contracts.md` reads 1 or more, or the object's `schema` is in
`bga.contracts.ids()`; a mutation that renames the key reddens the guard.

## Outcome (round 318, 2026-12-25)

**Premise:** held. Closed by `UX-3703`: the refusal is a stamped `refusal/v1`, `no_plane2_report` is in `json-contracts.md`'s table, and
`test_the_guide_names_each_code` reads the codes from `bga/cli.py`.

**Mutations:** the stamp dropped 1 failed, the code renamed 1, the code gone from the guide 1.

**Deviation:** none.
