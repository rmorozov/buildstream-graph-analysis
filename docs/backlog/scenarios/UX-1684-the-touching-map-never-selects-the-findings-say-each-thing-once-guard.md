# UX-1684: the touching map never selects the findings say-each-thing-once guard

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** guards | **Area:** tools-dev | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`tools/dev_touching.py` never selects `tests/unit/test_findings_say_each_thing_once.py` for a `bga/findings.py` change, because that file imports only `tests.pages` and `tests.browser`. In round 192 a UX-1578 red reached the merged tree past two touching runs.

## Decomposition

Surfaces: the module-to-test map in `tools/dev_touching.py`; the imports at the top of `tests/unit/test_findings_say_each_thing_once.py`. Input classes: a `bga/findings.py` diff; a diff to a module the test imports by name; a diff to a module it does not name.

## Required Fix

A change to `bga/findings.py` selects `tests/unit/test_findings_say_each_thing_once.py`. The smallest change to `dev_touching.py` that does this is the one to make, and the touching selector's other output stays the same.

## Out of Scope

The other touching rows. The guard's assertions.

## Acceptance Test

`dev_touching.py` on a one-line `bga/findings.py` diff lists `tests/unit/test_findings_say_each_thing_once.py`. A mutation that removes the findings entry from the map reddens the guard the implementer names here.
