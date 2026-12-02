# UX-1523: pid namespaces are tested through `unshare`, never through a real bwrap and buildbox sandbox

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** runner:bst-examples

**Guard:** none — open, no guard named yet

## Motivation

`UX-1451`'s guard builds its namespaces with `unshare -p -f`; the audit's `(pid, inv, pidns)`
join and `/proc` NSpid scan have never run against the sandboxes BuildStream builds, where
partial `/proc` visibility is what Ruslan's review found mattered.

## Decomposition

surfaces: the `bst-examples` job; a guard on a captured ledger
guards: every wrapper row joins to its sandbox; no refund of a live holder
gap: none
track: bounded

## Required Fix

Under a real bst build with bwrap, kill one wrapper and leave another alive; the audit refunds
only the dead one.

## Out of Scope

None.

## Acceptance Test

The capture's final row balances and names one leak. Mutation: judge liveness by host
`kill(pid, 0)` (red).

## Decision

Architect, 2026-12-02. Split: A (CI, now) below; B extends UX-1510's walk with partial /proc faults (NSpid absent, /proc/<pid>/ns unreadable, hidden members), after UX-1510.

```text
Route:     a bst-examples step builds a new example under real bwrap whose recipe runs two wrapped `mold`s through a stub
           on PATH after the wrapper dir: one SIGKILLs its parent wrapper after acquiring, the other outlives 3 audit
           intervals and exits; a checker reads the ledger
Rejected:  unshare -p -f (the status quo); another container runtime; killing from the host
Files:     examples/12-jobserver-leak/ (new: project.conf, elements, stub mold, check_leak.py); .github/workflows/ci.yml;
           examples/README.md
Guard:     examples/12-jobserver-leak/check_leak.py - every wrapper row's pidns differs from the runner's (else vacuous),
           joins its sandbox by inv; exactly one leaked row, the killed key; none for the live holder; final balanced
Mutation:  _holder_is_gone judges by host kill(pid, 0)
Class:     product (R4)
Invariant: a refund is owned once and only by a dead holder
```

Estimate A ~150 lines, B ~60, sonnet. A costs one bst-examples job (620-964s, median 816 s).

## Outcome
