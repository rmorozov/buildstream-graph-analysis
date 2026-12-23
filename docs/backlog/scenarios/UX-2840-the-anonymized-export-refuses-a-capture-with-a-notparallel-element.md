# UX-2840: the anonymized export refuses a capture that holds a `notparallel` element

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
