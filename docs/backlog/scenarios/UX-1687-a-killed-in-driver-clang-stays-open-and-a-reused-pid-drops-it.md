# UX-1687: a killed in-driver clang stays open, and a reused pid's -cc1 child drops it from the count

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 192 breaker / verifiers, 2026-12-04 | **Serves:** — | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A clang driver that compiles in-process and is killed leaves no END record, so its record stays open. A later `-cc1` child of a reused pid, in the same sandbox, drops that open record from the process count. CPU is unaffected; the process count is wrong.

## Decomposition

Surfaces: `tools/native_trace/source_subtree.py` (`is_compiling_driver`, `-cc1` matching) and the process-count reader that matches the pid. Input classes: a killed in-driver clang with no END; the same pid reused by a `-cc1` child in the same sandbox; no pid reuse.

## Required Fix

A `-cc1` child of a reused pid does not remove an open driver record it did not start. The process count keeps the killed driver.

## Out of Scope

CPU attribution. The END record's emission.

## Acceptance Test

A fixture with a killed in-driver clang and a later `-cc1` child under the same pid, in one sandbox: the process count includes the killed driver. A mutation that drops the open record on the child's match reddens the guard the implementer names here.
