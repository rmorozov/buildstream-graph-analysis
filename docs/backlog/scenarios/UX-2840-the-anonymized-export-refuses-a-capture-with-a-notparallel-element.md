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

```text
bundle.export_anonymized on three real snapshots of the 300-element project    main      this change
cold, 42 overlapping elements                                                  refused   written, 13 members, 4.5 MB
one element changed, 27 overlapping                                            refused   written, 13 members, 3.2 MB
nothing built                                                                  written   written
```

The function was called with an approving callback: the command asks a person at a terminal, and that was not exercised.

The export's list is `plane2.WIDTH_FINDINGS` and the one id only the capture tool writes. The capture tool writes its two
ids as literals; the guard reads them from its source and holds both sides equal.

| mutation | reddens |
|---|---|
| the overlap id left off the export's list | the capture that holds it |
| the capture's own id left off | its export, and the set |
| any word allowed | the invented id |
