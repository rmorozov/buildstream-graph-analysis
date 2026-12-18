# UX-2277: the lab's per-tool cost table reads process accounting

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the owner's "measure every tool impact on full build".

## Decomposition

surfaces: tools/vcpu/costs.py, tests/unit/test_the_tool_cost_table_reads_only_real_tools.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2277    the lab's per-tool cost table reads process accounting
Files:     tools/vcpu/costs.py, tests/unit/test_the_tool_cost_table_reads_only_real_tools.py
Size:      ~500 (costs ~300, guard ~200)
Route:     (c) above: the hook-off run's acct by comm, mapped to elements through the hook-on run; the hook row on -
           off per class on `off`-arm pairs only, `off arm only` under auto and patched (v4.3); bst, casd, tracer and sampler from the sampler's last /proc stat, acct beside; sums with
           count x 20 ms bounds; idle rate and residual or `undefined`; miniature rows apart; wall only for
           no-charge spans; with no acct, gross hook-END rows labelled `hook included`
Guard:     200 acct records of 0 ticks print [0, 4.0 s] and no p50; a comp_t past 81.9 s decodes to its rounded
           value and the bst row prefers the sampler's ticks; make's row equals the hook-off record, and the hook
           row is the on - off difference by comm; no quiet window prints `undefined`; no acct prints gross with
           the label and no hook row; a pair whose control rows differ by more than one token is refused
Mutation:  take the tool rows from the hook-on run (the hook counted in them: reds); also the 10 ms bound (reds),
           a residual from an undefined rate (reds)
Class:     product
Invariant: none (reads files)
Proof:     "whose CPU is this?": the kernel's acct record at that process's exit, or its /proc stat read by the
           sampler before exit
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).
