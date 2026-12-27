# UX-4021: prune does not keep the build that the next one of a class or kind would be judged by

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 338, the verifier of [`UX-4000`](UX-4000-a-class-band-is-built-from-builds-that-failed.md) | **Serves:** R4 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga snapshot prune` keeps `@last`, `@prev` and, where neither finished, the newest finished run (`_protected`). Since `UX-4000` a build is judged by the newest one of its own class, host and
kind, and that may be none of them. A store of an incremental build and then two cold ones, before and after `bga snapshot prune --keep 2`:

```text
the next incremental build's baseline   before: 20260901T000000Z     after: none; the newest cold one, and compare refuses the pair
```

While a capture is in progress, prune already keeps the newest finished run of each class, host and kind that started before it (`_baselines_in_use`, `UX-4003`). What is left is a store with no
capture in progress: the store above, pruned between two builds.

## Decomposition

surfaces: `tools/bga_snapshot.py` (`_protected`, `prune`), `docs/guides/cli.md`, `docs/guides/real-project.md`
inputs: two classes; two kinds; a class not built for months; `--older-than` and `--max-store`
track: judgement

## Required Fix

Decide whether prune keeps the newest counting run of each class, host and kind, and for how long: a class that nobody builds any more must not pin a capture for ever.

## Out of Scope

Which builds count (`UX-4000`).

## Acceptance Test

The store above keeps its incremental build, and a class last built before `--older-than` goes. Mutation: `_protected` as it is.
