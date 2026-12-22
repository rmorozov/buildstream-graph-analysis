# UX-2712: a private plugin kind refuses the whole anonymized export

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_exported_value_path_declares_what_it_discloses.py::test_a_private_plugin_kind_is_no_gap`

## Motivation

`element_kind` and `source_kind` had no fallback in `bga/disclosure.py`, so a project with one element plugin of its own
got no bundle at all: the kind's name was refused rather than replaced. Design section 6.11 gives a private tool a `b-`
pseudonym, and a kind is the same case.

## Decomposition

surfaces: `bga/disclosure.py`'s two kind vocabularies
input classes: a public kind, a private kind
guards: a private kind is no gap and travels as `b-`

## Required Fix

Both vocabularies fall back to a `b-` pseudonym. A public kind still travels as it is.

## Out of Scope

Telling the reader what a private kind does.

## Acceptance Test

A graph with a private kind exports and the kind's name is not in it; a vocabulary with no fallback reddens it.

## Outcome (round 253, 2026-12-22)

Both kind vocabularies fall back to `b-`. A public kind is kept, a private one is a pseudonym that resolves through the
map like any other. The mutation, a vocabulary with no fallback, reddens the policy guard and the jobserver export.
