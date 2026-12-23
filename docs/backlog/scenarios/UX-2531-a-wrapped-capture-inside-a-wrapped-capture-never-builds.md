# UX-2531: a wrapped capture inside a wrapped capture never builds

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 241's breaker on UX-1931, 2026-12-22 (`nest.py TREE wrap none`, `lp.py`; `8708e2a9f` does the same) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`bga capture run -- wrapper.sh`, where `wrapper.sh` itself runs `bga capture run -- sh -c '... bst build x.bst'`, never
builds and spins with no signal and no message. The inner shim's `find_real_bst` leaves out its own directory alone, so
it finds the outer shim; that one reads the inner `BGA_BST_SHIM_DIR`, finds itself and execs itself for ever: no build
within 60 s, and one pid had recorded itself 56 times after 8 s. An inner direct `bst build` works.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`find_real_bst`, `shim_main`, the shim's environment)
input classes: wrapped in wrapped; direct in wrapped; three deep; two shims' directories in either PATH order
guards: a wrapped capture in a wrapped one builds once, and each log says what it captured

## Decision

```text
Route:     A shim is told everything in its own file (its directory, log and inhibit flag), never by an environment another
           capture may have written. Before it starts or becomes a `bst` it takes its own directory off PATH, so each shim
           is met at most once and the chain ends at the real one. The inner shim therefore meets the outer one, which
           records the same build: one build, and both logs hold it. The mark a started `bst` carries is a variable per
           shim, so an outer shim does not write over the inner one's.
           The `bwrap` shims meet the same way inside each sandbox (found on BuildStream 2.8.2, where even an inner
           direct capture hung): the inner capture passes over another bga's `bwrap` shim, so Plane 2 is the inner's alone
           and the outer says it captured none. A script carries its capture's pid and the directory of its records: an
           inner capture writes each session it starts there, and the outer asks an inner one to stop wherever it is.
Rejected:  Passing over every bga `bst` shim: the outer capture would say no `bst build` ran, after the build. Two Plane 2
           recordings of one sandbox: each capture binds its own hook at the same place in it.
Files:     tools/bst_run_wrapped.py tools/bst_native_build_tracer.py docs/guides/cli.md
Size:      130
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  keep the shim's own directory on PATH; one mark name for every shim; `which` for the real `bwrap`;
           an inner capture in a group of its own not told; an inner session not recorded
Class:     product (R4)
Invariant: The set of shims on PATH shrinks at each step, so a chain of n captures starts one `bst` after n steps.
Proof:     "is this directory mine": the path written into the file, which nobody else writes.
```

## Attacks

Breaker design pass (opus, 2026-12-23), with UX-2530's; no new High.

1. **Medium · replay** - the inner capture's own lines, echoed to stderr, land in the outer log as `bst`'s: two builds in
   one log. A: a capture whose output another logs echoes only `bst`'s lines.
2. **Medium · signal** - both captures find the same `bst` in their shims' records, so one Ctrl-C is two SIGINTs and
   `bst` quits at once. A: a `bst` whose parent logs it and catches SIGINT hears it from that parent alone.
3. **Low · identity** - a pid reused between the two reads. A: the start time is part of the identity.

### Pass 2, on the code

Breaker and two verifiers (2026-12-23, head c03fb69f8), **new Highs: 1**.

4. **High · ordering** - two nested captures reach SIGKILL at once: the outer kills the inner one between its freeze and
   its kill, and the inner's script and locks stay stopped for ever, 5 of 14 runs. A: the outer knows each session an
   inner capture started; 0 of 18.
5. **Medium · signal** - `timeout 600 bga capture run ...` in the script leaves its group, so one Ctrl-C reached nobody.
   A: the outer finds the inner capture above the `bst` and tells it, once.
6. **Medium · signal** - a script step deaf to signals in the inner capture outlived both; main does the same. A: 4's.
7. **Low · signal** - an inner capture that keeps no log marked its `bst` with nothing: two SIGINTs. A: it does.

### Pass 3, on those answers

Breaker (2026-12-23, head cf0accbc9), **new Highs: 0**.

8. **Medium · signal** - an inner session's whole tree was swept: a service its script put in a session of its own. A: the
   session alone, as for a script of ours.
9. **Medium · signal** - that sweep sent SIGTERM to a `bst` the inner capture was still stopping. A: an inner session is
   the outer's to end once its capture is stopped or gone.
10. **Medium · signal** - 5's answer read only the shims' records: a Ctrl-C before the `bst build`, or over a `bst` by its
    path, reached nobody under `timeout`. A: each recorded session names its capture, which is asked.

Declined: `kill -9` of a shim or of the inner capture leaves `bst` building, `UX-2683`.

## Required Fix

A shim never takes another capture's shim for the real `bst`, and never execs itself.

## Out of Scope

What the two captures' numbers mean beside each other.

## Acceptance Test

A wrapped capture of a script that runs a wrapped capture of a fake `bst` ends 0 with one build, within 20 s. Leaving
out only the shim's own directory reddens it (container).

## Outcome (round 260, 2026-12-23) — 🟢 Done

**Premise:** held, and wider: on BuildStream 2.8.2 an inner direct capture hung too, in the two `bwrap` shims.

### The gap and the close, measured

BuildStream 2.8.2, a capture of a script that captures (`in.sh`, `ind.sh`), and two nested captures ended by Ctrl-C (`st.py`):

```text
                                     main                  here
inner capture of a script            no build in 60 s      exit 0 in 5 s, both logs hold the one build
inner capture of `bst build`         no build in 60 s      exit 0 in 5 s, Plane 2 is the inner's, the outer says it has none
Ctrl-C, both reach SIGKILL at once   -                     nothing left, 18 of 18; 5 of 14 left stopped processes before pass 2
```

### Mutations verified red and reverted

19: the shim's directory left on PATH, one mark for every shim, the shim's own lines echoed, `which` for `bwrap`, the inner capture never seen, not
told in a group of its own, or told twice, an inner lock or script not recorded, the records not read, a log-less capture's `bst`
unmarked; an inner session taken with its tree, before its capture is gone, or not when that is stopped or by the sweep; the captures
not asked, a direct `bst` unrecorded, a cut record read. One more stayed green and is equivalent: SIGTERM not passed on, since the inner capture then escalates by itself.

### Deviation from the Required Fix

Wider: the `bwrap` shims, and the end of an interrupted inner capture. `kill -9` of the inner one stays `UX-2683`.
