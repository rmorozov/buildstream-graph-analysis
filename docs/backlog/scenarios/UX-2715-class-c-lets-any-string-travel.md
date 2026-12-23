# UX-2715: a string at a path the policy calls a measurement travels unread

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga/disclosure.py` classes a measurement `C`, and `bga/bundle.py` keeps a class C value whatever its type. A producer that
starts to write text at such a path, an error message beside a count for example, sends that text verbatim: the policy
names the path, so nothing refuses, and the residue scan knows only the names already in its dictionary. The value is
listed on the review screen under "kept verbatim". No current producer does this in the six real captures of round 253.

## Decomposition

surfaces: `bga/disclosure.py`'s class C, its paths that hold words
input classes: a number, a boolean, null, a string
journey: `capture` -> `bundle --anonymize`
guards: a string at a class C path is a gap

## Required Fix

Class C admits a number, a boolean or null. A path that holds words of a fixed set moves to a class B vocabulary.

## Out of Scope

Class D host strings, kept by the 2026-09-27 decision.

## Acceptance Test

A string at each class C path is a gap; letting one through reddens it.
