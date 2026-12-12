# UX-2047: an auth whose fd is closed on entry lets a sub-make run ungated, and say() cannot see a parent's pool the gate never saw

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_wrapper_refuses_an_auth_it_cannot_trust.py

## Motivation

Under RLIMIT_NOFILE 12 dash leaves a sub-make's fd 2 closed. When that fd is an auth fd, reopen() fails before the
identity check and a 4.2.1 or 4.3 sub-make runs ungated at -j8: peak 6 against 4, the same on main. 4.4.1 holds.
Also: say() cannot see a parent's pool the gate never saw; the gate's line lands there (control: make's own `-j8 forced`
warning does, peak 10).

## Decomposition

surfaces: the wrapper's auth check, say()
guards: the RLIMIT_NOFILE 12 cell on 4.2.1 and 4.3
gap: a reopen failure is read as a pass
track: bounded

## Required Fix

A sub-make that cannot reopen its auth fd refuses it and fails closed. say() names a parent's pool it never saw.

## Out of Scope

Out of scope: 4.4.1, which holds.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_wrapper_refuses_an_auth_it_cannot_trust.py -q` passes with the RLIMIT_NOFILE 12
cell at peak no more than 4 on 4.2.1 and 4.3. Mutation: the reopen failure ignored (peak 6, red).
