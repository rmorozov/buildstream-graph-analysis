# UX-2003: the anonymized export refused once on a residue `lib-a` in `plane2.json`

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the 0.7.0 cut reading main's cells (2026-12-07) | **Serves:** R8 | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** runner: test

**Flake:** tests/unit/test_bundle_export_has_an_anonymize_switch.py

**Guard:** none — open; the Acceptance Test names the guard to write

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
