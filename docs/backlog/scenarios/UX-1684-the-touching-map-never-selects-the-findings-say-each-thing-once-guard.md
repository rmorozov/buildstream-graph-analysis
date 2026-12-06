# UX-1684: the touching map never selects the findings say-each-thing-once guard

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** guards | **Area:** tools-dev | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_declared_edge_is_selected.py::test_a_findings_change_selects_the_say_once_guard`

## Motivation

`tools/dev_touching.py` never selects `tests/unit/test_findings_say_each_thing_once.py` for a `bga/findings.py` change, because that file imports only `tests.pages` and `tests.browser`. In round 192 a UX-1578 red reached the merged tree past two touching runs.

## Decomposition

Surfaces: the module-to-test map in `tools/dev_touching.py`; the imports at the top of `tests/unit/test_findings_say_each_thing_once.py`. Input classes: a `bga/findings.py` diff; a diff to a module the test imports by name; a diff to a module it does not name.

## Required Fix

A change to `bga/findings.py` selects `tests/unit/test_findings_say_each_thing_once.py`. The smallest change to `dev_touching.py` that does this is the one to make, and the touching selector's other output stays the same.

## Out of Scope

The other touching rows. The guard's assertions.

## Acceptance Test

`dev_touching.py` on a one-line `bga/findings.py` diff lists `tests/unit/test_findings_say_each_thing_once.py`. A mutation that removes the findings entry from the map reddens the guard the implementer names here.

## Outcome (round 199, 2026-12-05) — 🟢 Done

**Premise:** held — the file reaches `bga/findings.py` only through a rendered page, so neither half selects it.

### The gap, measured

```text
$ python3 -c "...dev_touching.select(['bga/findings.py'])"    # main bc0a6583
102 False      # files selected; the say-once guard among them
```

The grep half needs `bga/findings.py`, `bga.findings` or a `from bga import findings` in the file, and it names
only `tests.pages` and `tests.browser`. The coverage map's entry is 219 files, past `MAP_ENTRY_CAP`, so it is dropped.

### After

```text
$ python3 -c "...dev_touching.select(['bga/findings.py'])"
103 True ['declared']
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_declared_edge_is_selected.py
3 passed
```

`DECLARED` in `tools/dev_touching.py` holds one edge, `bga/findings.py` to the say-once guard. A declared file
that no longer exists is skipped by `select()` and reddens `test_every_declared_edge_names_files_that_exist`.
No other module's selection changes.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | `DECLARED = {}` (the defect) | 1 of 3 |
| M2 | the declared loop never runs | 1 of 3 |
| M3 | every declared file selected for any module | 1 of 3 |
| M4 | the declared path misspelt | 2 of 3 |

### Deviation from the Required Fix

None.

