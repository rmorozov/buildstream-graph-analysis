# UX-2272: a payload charges each compile step's declared virtual seconds, then runs the real tool

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the fake work in front of the real compiler, linker and assembler.

## Decomposition

surfaces: tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py, tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2272    a payload charges each compile step's declared virtual seconds, then runs the real tool
Files:     tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py,
           tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
Size:      ~620 (payload ~220, stage ~150, toolchain_params ~15, guard ~235)
Route:     v4's, with keys per P4-2: lto1 `ltrans<K>` from an input matching *.ltransK.o, `wpa` for lto1 with
           -fwpa or no -o; any kind's key under /tmp/cc* or a CMakeFiles/ component sent as such (the meter
           classes it probe); stage.py writes the staged toolchain's manifest sha for the topology hash
Guard:     v4's, plus, with the host gcc (skipped without): cmake's compiler identification runs to a GNU
           compiler with depfile flags through the payload (no exit 70); a 4-function LTO link at -O2, each
           function noinline and used, with -flto-partition=max sends lto1 `ltrans0`..`ltrans4` (main the
           fifth), as `ltrans0`..`ltrans4` (from /tmp/cc*.ltransK.ltrans.o, matched before the probe rule) and
           one `wpa`
Mutation:  key LTRANS by its -o (every key a fresh /tmp/cc*.s: the ltrans case reds); drop noinline (one LTRANS:
           reds); also v4's
Class:     product
Invariant: none of its own
Proof:     v4's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).
