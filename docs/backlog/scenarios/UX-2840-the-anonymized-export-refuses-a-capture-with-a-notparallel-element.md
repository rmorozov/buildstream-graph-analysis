# UX-2840: the anonymized export refuses a capture that holds a `notparallel` element

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_every_parallelism_finding_exports.py`

## Motivation

`bga bundle --export --anonymize` refused run N: 300 generated C++ elements, 4 builders x 4 jobs on 4 cores, cold, and
wrote nothing:

```text
Error: plane2.json: per_element_parallelism[].findings[]: value 'overlap_exceeds_granted_width' is not on its allowlist
```

`bga/plane2.py` publishes four width findings; the `parallelism_finding` vocabulary in `bga/disclosure.py` lists
three. 42 of the 300 elements carried the fourth: any `notparallel` element whose processes overlap. With that one
value added in memory the export wrote 12 members, 6.8 MB, and its residue scan was clean.

## Decomposition

surfaces: `bga/disclosure.py`'s `parallelism_finding`, `bga/plane2.py`'s finding ids
inputs: a pinned element that overlaps, one that does not, an unknown finding id
journey: sharing a capture; extends `UX-2592` and `UX-2710`
gap: a finding id added to Plane 2 reaches the export's list by hand, and the first reader of the gap is the owner at the end of a long build

## Required Fix

The vocabulary is derived from the ids `bga/plane2.py` publishes, or a test holds the two sets equal. An id neither
knows still refuses.

## Out of Scope

The other vocabularies' completeness beyond the ones a reader-visible id feeds.

## Acceptance Test

A capture with an overlapping `notparallel` element exports. Removing one id from the export's side reddens the set
guard; an invented id still refuses.

## Outcome (round 262, 2026-12-23)

Three snapshots of the 300-element project (walk round 5's generated build; `plane2.json` sha256 `e9af795e990ec8d7`,
`f7ee6e5ad007a79d`, `210ec575c15bf407`): cold, one element changed, nothing built. `export.py` calls
`bundle.export_anonymized(snapshot, key, map, out, approve=lambda screen: True)` on each and is kept in
`/mnt/project-files/outsider-walk-2026-12-23/scripts/`. The command itself asks a person at a terminal; that was not
exercised.

```text
$ python3 export.py $S/20261223T062136Z $S/20261223T062830Z $S/20261223T062757Z      # main, d2772dcd3
20261223T062136Z refused: 1 value path the disclosure policy does not clear, so nothing was written:
  plane2.json: per_element_parallelism[].findings[]: value 'overlap_exceeds_granted_width' is not on its allowlist
20261223T062830Z refused: 1 value path the disclosure policy does not clear, so nothing was written:
  plane2.json: per_element_parallelism[].findings[]: value 'overlap_exceeds_granted_width' is not on its allowlist
20261223T062757Z written: 12 members, 46664 bytes
$ python3 export.py ...                                                             # this change
20261223T062136Z written: 13 members, 4500096 bytes
20261223T062830Z written: 13 members, 3245819 bytes
20261223T062757Z written: 12 members, 46664 bytes
```

The export's list is `plane2.WIDTH_FINDINGS` and the one id only the capture tool writes. The capture tool writes its two
ids as literals; the guard reads them from its source and holds both sides equal.

```text
$ python3 -m pytest -q -n0 tests/unit/test_every_parallelism_finding_exports.py
6 passed in 1.18s
```

Each mutation edits the `parallelism_finding` line of `bga/disclosure.py`; the same command then prints:

| mutation | output |
|---|---|
| `overlap_exceeds_granted_width` left out | `FAILED ...exports_and_keeps_it[overlap_exceeds_granted_width]`, `FAILED ...test_the_set_holds_every_id_the_producers_write`; 2 failed, 4 passed |
| `underachieved_requested_jobs` left out | `FAILED ...exports_and_keeps_it[underachieved_requested_jobs]`, `FAILED ...test_the_set_holds_every_id_the_producers_write`; 2 failed, 4 passed |
| `falcon_width`, an invented id, added | `FAILED ...test_an_id_no_producer_writes_refuses`, `FAILED ...test_the_set_holds_every_id_the_producers_write`; 2 failed, 4 passed |
