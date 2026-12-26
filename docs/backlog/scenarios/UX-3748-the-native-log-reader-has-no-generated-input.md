# UX-3748: the native trace log's reader is never given generated input

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the quality gates audit of 2026-09-29, draft G1; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`UX-1117` gave the scheduler log's reader property tests over generated lines. It is the only file that uses `hypothesis`. The native log's readers (`parse_trace_lines`,
`parse_open_lines`) take torn, cut and interleaved lines from many processes, and each such shape so far was found by hand, one at a time.

## Decomposition

surfaces: a new test file; `tools/bst_native_build_tracer.py` is read, not changed
inputs: START, END and OPENS records of several processes interleaved, reused pids, a line cut at any byte, two lines joined
track: judgement: which properties hold for a damaged log

## Required Fix

Generated logs hold these: a whole log gives back every process it was made from; a damaged one never raises, never invents a process, and counts what it could not read.

## Out of Scope

Fixing what the test finds: each is a row. The recc and ledger readers.

## Acceptance Test

The file runs in the small tier; a reader that drops a cut line uncounted, and one that joins two processes of one pid, each turn it red.
