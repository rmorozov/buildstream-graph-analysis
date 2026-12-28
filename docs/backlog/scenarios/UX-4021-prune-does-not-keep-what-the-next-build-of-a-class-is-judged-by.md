# UX-4021: prune does not keep the build that the next one of a class or kind would be judged by

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 338, the verifier of [`UX-4000`](UX-4000-a-class-band-is-built-from-builds-that-failed.md) | **Serves:** R4 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_prune_keeps_what_the_next_build_is_judged_by.py`

**Raises:** `tools/bga_snapshot.py`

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

## Decision

```text
Kept          the last counting run of each class, host and kind, by the rule that judges (`counted.population`)
How long      30 days, or `--older-than`'s days where given: who names an age has said how old is too old
--max-store   still reaches its size: it takes these after everything else; where one goes after all, what then fits stays, last runs first and the newest first
Rejected      for ever: a class that nobody builds pins a capture; a flag of its own: one more number to know
Said          "kept <stamp> - what the next build of its class, kind and host would be judged by", only of a run that a rule had named
```

## Outcome (round 343, 2026-12-28)

**The gap and the close**, the row's store, `prune --keep 2` by `main` at `acd1462e9` and by this branch:

```text
main      deleted 20261223T000000Z  239B
          baseline of the next incremental build: 20261226T000000Z, a cold one, which compare refuses
branch    Nothing to prune: 3 snapshots, 2 of them still referred to by @last/@prev.
          kept 20261223T000000Z - what the next build of its class, kind and host would be judged by
          baseline of the next incremental build: 20261223T000000Z
```

```text
$ python -m pytest -q tests/unit/test_prune_keeps_what_the_next_build_is_judged_by.py
47 passed
```

A dry run over 3,000 planted runs takes 0.6 s, 0.32 s of it for this rule.

**Mutations**, each on that file:

```text
prune as it was               red     a budget never takes it       red     room is not given back        red
--older-than is not asked     red     a budget takes it by age      red     more is given than fits       red
kept for ever                 red     said of one that went         red
a failed run counts           red     said of one nobody named      red
```

**Codex** on PR 589: a last run of a class that fitted beside the others went while an older run stayed. Last runs are given back first now, and random stores hold that nothing goes that fits:
without it 1 failed, with the oldest first 1 or more failed.

**A user will see:** a store with several classes, kinds or hosts keeps up to one run more of each. A store of one is pruned as before.
