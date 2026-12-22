# UX-2717: a project's own `CMAKE_*` macro name travels in an anonymized command line

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** verifier on UX-2230, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Design section 6.6 keeps public macro names, and `_PUBLIC_MACRO` in `bga/anonymize.py` reads "public" as the prefix `CMAKE_`.
`-DCMAKE_ACMECORP_LICENSE_SERVER=ON` therefore exports by name. On the second build `UX-2710` replaces one that spells a
known name; a codename the dictionary never held still travels, and the review screen does not list the macro names kept.

## Decomposition

surfaces: `bga/anonymize.py`'s `_PUBLIC_MACRO`, the review screen
input classes: a variable CMake documents, one with a config or language suffix, a project's own
journey: `capture` -> `bundle --anonymize`
guards: a macro name CMake does not document is a pseudonym

## Required Fix

Keep a `CMAKE_*` name only when CMake documents it (its variables, with their `<LANG>` and `<CONFIG>` parts).

## Out of Scope

Macro values, which section 6.6's rules already rebuild.

## Acceptance Test

`CMAKE_ACMECORP_LICENSE_SERVER` becomes an `m-` pseudonym and `CMAKE_CXX_FLAGS_RELEASE` stays; keeping by prefix reddens it.
