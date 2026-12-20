# UX-2354: a jobserver arm pays a 1.6 s head before bst builds anything

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane Q's reading, bga-bench run 50519651313 (CodSpeed x64, 8 CPUs, 2026-12-19); lane R's run 50434144593 read ~1.8 s for the patched arm | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Every jobserver arm starts building about 1.6 s after an `off` arm does, and on a 45 s graph that head is most of the
gap `UX-2009`'s acceptance reads:

```text
$ graviton_arms.sh mixed   (examples/13, --builders 32, 3 repeats; head = capture start to bst's first build)
off32     wall 45.00 45.33 45.85   head 0.6 0.5 0.5
auto32    wall 48.31 47.44 47.37   head 2.1 2.1 2.2
patched32 wall 49.58 49.59 49.36   head 2.4 2.3 2.4
$ graviton_arms.sh grant   (examples/21)
off       head 0.9 0.5 0.5    auto  head 1.9 2.0 1.9    patched head 2.1 2.2
```

Wall less head, `auto32` reads 45.34 against `off32`'s 44.83 (ranges overlap); with it, +4.7%.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (what the jobserver modes run before bst: `bst show`, the plan, the
preflights), `tools/jobserver/lifecycle.py`
guards: head of an auto arm against an off arm on the same fixture
gap: the jobserver modes run setup serially before bst starts
track: judgement: measure which step costs the head, then overlap it with bst's own startup or skip it when unused

## Required Fix

Name each step of the head with its cost, and cut the head of an `auto` arm to within 0.3 s of `off`'s.

## Out of Scope

The patch check's own cost under `--bst-patch` (`UX-2211`'s lane), if it is what remains.

## Acceptance Test

The `mixed` leg on x64 (3 repeats): `auto32`'s head within 0.3 s of `off32`'s, steps printed per arm.
