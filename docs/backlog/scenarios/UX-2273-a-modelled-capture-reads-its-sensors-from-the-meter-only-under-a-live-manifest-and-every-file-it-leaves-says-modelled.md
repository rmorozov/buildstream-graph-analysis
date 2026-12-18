# UX-2273: a modelled capture reads its sensors from the meter, only under a live manifest, and every file it leaves says modelled

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the controller's sensors swapped at one seam, so no modelled number can pass for a real one.

## Decomposition

surfaces: tools/jobserver/model_sensors.py, tools/vcpu/readers.py, tools/vcpu/wrap.py, tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md, tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py, tests/unit/test_every_core_count_reader_is_named_by_the_model.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2273    a modelled capture reads its sensors from the meter, only under a live manifest, and says so
Files:     tools/jobserver/model_sensors.py, tools/vcpu/readers.py, tools/vcpu/wrap.py,
           tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md,
           tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py,
           tests/unit/test_every_core_count_reader_is_named_by_the_model.py
Size:      ~580
Route:     v3.1's row, with BST_TRACE_LTO_CAP typed N under the flag (readers.py's -flto row now `manifest`);
           v4.3: --model-no-hook drops only the hook from LD_PRELOAD, refused unless the pool mode is off; under
           the flag the bind's jobserver_ledger.jsonl is copied in every pool mode, with the vault's FIONREAD at
           the Pool's close
Guard:     v3.1's cases, plus: under the flag a wrapper's environment carries BST_TRACE_LTO_CAP = N; a fixed
           modelled capture holds the ledger and a close vault count; --model-no-hook on auto exits non-zero
           naming P6-1, and on off leaves the gate preload in LD_PRELOAD and the hook out
Mutation:  v3.1's, plus: leave BST_TRACE_LTO_CAP unset (the wrapper falls to nproc: reds); copy the ledger in
           dynamic only (the fixed case reds); accept --model-no-hook on auto (reds)
Class:     product
Invariant: no token moved by this row's code; controller.py and memory.py byte-identical
Proof:     v3.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Attacks

The lane was attacked as one design in UX-2270's `## Attacks`, passes 1 to 6 (UX-1904); pass 6's
P6-1 (the hook-off mode) and P6-3 (the fixed-arm ledger) land in this row, answered by v4.3.

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).
