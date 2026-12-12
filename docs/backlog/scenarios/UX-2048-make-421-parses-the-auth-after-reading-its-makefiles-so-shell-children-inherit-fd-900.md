# UX-2048: make 4.2.1 parses the auth after reading its makefiles, so `$(shell)` children inherit fd 900

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py

## Motivation

On make 4.2.1 the auth is parsed after the makefiles are read, so `$(shell)` children inherit fd 900. Reasoned, not
run: non-GNU make and GNU make at or below 4.1 keep N open into recipes; musl constructors get no argc.

## Decomposition

surfaces: the auth open order (tools/jobserver/client)
guards: a 4.2.1 `$(shell)` cell reading its children's fds
gap: the auth fd is open before the makefile read
track: bounded - measure the three reasoned claims before any fix

## Required Fix

Measure the three reasoned claims on their makes, then close the fd for `$(shell)` children on 4.2.1.

## Out of Scope

Out of scope: the 4.4.1 path, which holds.

## Acceptance Test

A 4.2.1 `$(shell)` child's fd list names no 900. Mutation: the auth opened before the makefile read (red).
