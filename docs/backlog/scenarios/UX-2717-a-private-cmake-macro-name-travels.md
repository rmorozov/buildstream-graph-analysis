# UX-2717: a project's own `CMAKE_*` macro name travels in an anonymized command line

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** verifier on UX-2230, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_cmake_name_is_public_only_when_cmake_documents_it.py`

## Motivation

Design section 6.6 keeps public macro names, and `_PUBLIC_MACRO` in `bga/anonymize.py` reads "public" as the prefix `CMAKE_`.
`-DCMAKE_ACMECORP_LICENSE_SERVER=ON` therefore exports by name. On the second build `UX-2710` replaces one that spells a
known name; a codename the dictionary never held still travels, and the review screen does not list the macro names kept.

## Decomposition

surfaces: `bga/anonymize.py`'s `_PUBLIC_MACRO`, `bga/cmake_names.py` (new)
input classes: a variable CMake documents, one with a config or language suffix, a project's own
journey: `capture` -> `bundle --anonymize`
guards: a macro name CMake does not document is a pseudonym

## Decision

`bga/cmake_names.py` holds CMake 4.5.1's own `cmake --help-variable-list`: 642 of its 659 `CMAKE_*` names, the other 17
having a part the project picks (`<PROJECT-NAME>`), and the ones its modules document, such as `CMAKE_INSTALL_LIBDIR`,
which BuildStream's own cmake element passes. A name a newer CMake adds travels as a pseudonym until the list is
taken again, which hides too much rather than too little.

## Required Fix

Keep a `CMAKE_*` name only when CMake documents it (its variables, with their `<LANG>` and `<CONFIG>` parts).

## Out of Scope

Macro values, which section 6.6's rules already rebuild.

## Acceptance Test

`CMAKE_ACMECORP_LICENSE_SERVER` becomes an `m-` pseudonym and `CMAKE_CXX_FLAGS_RELEASE` stays; keeping by prefix reddens it.

## Outcome (round 253, 2026-12-22)

```text
before   cmake -DCMAKE_ACMECORP_LICENSE_SERVER=ON -> cmake -DCMAKE_ACMECORP_LICENSE_SERVER=ON
after    cmake -DCMAKE_ACMECORP_LICENSE_SERVER=ON -> cmake -Dm-…=ON
```

Mutations: keeping by prefix, `<LANG>` or `CMP<NNNN>` as any letters, and `<CONFIG>` as one build type each redden the guard.
Deviation: none.
