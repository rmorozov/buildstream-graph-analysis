# UX-2271: the vCPU meter runs N virtual cores by processor sharing, the real running processes counted

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
(a) to (c) of UX-2270's Decision: the accountant every payload charges through.

## Decomposition

surfaces: tools/vcpu/__init__.py, tools/vcpu/accountant.py, tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2271    the vCPU meter runs N virtual cores by processor sharing, the real running processes counted
Files:     tools/vcpu/__init__.py, tools/vcpu/accountant.py,
           tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
Size:      ~560 (accountant ~310, walk and cases ~250)
Route:     v4's, with the lookup of P4-2: (kind, element, key) in bga-topology.json, else the probe class for a
           key under /tmp/cc* or CMakeFiles/, else the kind's default, each miss counted per kind; `err nokind`
           only for an unknown kind; jitter per (seed, kind, element, key) when the plan turns it on
Guard:     v4's, plus: an `as` with key /tmp/ccAb12.o charges probe (0 s) and counts one probe miss; an lto1
           `ltrans3` charges the declared partition seconds; an undeclared cc1 key charges cc1's default and
           counts it; kind `foo` answers `err nokind`
Mutation:  answer `err nokind` on a miss (the /tmp and default cases red); also T uncapped (reds), busy from R +
           B (reds)
Class:     product
Invariant: the Decision's accountant clauses. Seeded walk: this guard
Proof:     v4's
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).
