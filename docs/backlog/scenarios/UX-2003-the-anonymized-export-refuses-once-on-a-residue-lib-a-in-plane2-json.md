# UX-2003: the anonymized export refused once on a residue `lib-a` in `plane2.json`

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the 0.7.0 cut reading main's cells (2026-12-07) | **Serves:** R8 | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** runner: test

**Flake:** tests/unit/test_bundle_export_has_an_anonymize_switch.py

**Guard:** `tests/unit/test_an_export_draws_no_pseudonym_that_spells_a_name.py`

## Motivation

Main `1616ae28` test (3.13): `test_no_approval_writes_nothing[no-tty]` got exit 2 with "Error: the residue scan found original
names in the decoded archive, so nothing was written: capture/plane2.json: lib-a" instead of "did not approve". The scan
refused, so nothing leaked; but the same fixture scans clean on every other run. 30 local runs under `PYTHONHASHSEED=1..30`
gave 0 failures, so it is not set order. The key is `os.urandom` per project: a pseudonym that happens to spell a residue
variant (`liba`, `lib.a`, `lib_a`) is the suspect, not yet reproduced.

## Required Fix

Reproduce with a fixed key that spells it, then either draw pseudonyms that cannot spell a dictionary variant or say why a
refusal is the right answer. Never skip the test.

## Out of Scope

The residue dictionary's public words.

## Acceptance Test

The reproducing key, pinned: the export writes a clean bundle; a mutation that drops the redraw reddens it.

## Outcome (round 253, 2026-12-22)

Reproduced: under a pinned key the anonymized `cmake` line holds the pseudonym `f-liba`, and `liba` is `lib-a` with its
separator stripped. The key was found by exporting `tests/fixtures/macro_micro` under 3,000 fresh keys; it was the one that tripped. The refusal
leaked nothing, but the owner got no bundle.

An export the scan stops is now built once more, and that time no pseudonym may spell a name of the dictionary: the HMAC
is drawn again over a salted value until one is clear. The redraw is in the map, so the next export finds it and a name
keeps one pseudonym. A name the map already holds is looked for through every draw, however many were skipped (Codex on #459). The second archive is scanned in full, so a real name left in still refuses.

The first build is unchanged, so a pseudonym an owner already shared stays the same unless the scan stops a later
capture on it: then that one name gets a second pseudonym, and the map resolves both.

| mutation | reddens |
|---|---|
| no redraw | the pinned key's export |
| no second build | the pinned key's export |
| the first build's draws not forgotten | the pinned key's export |
| only the first redraw looked for | a clean export after two or five skipped draws |
| the redraw not taken from the map | the capture exported again, and a later clean export |
| the second archive not scanned | a name left in |
