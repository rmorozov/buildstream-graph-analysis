# UX-3746: no answer says how build cost moved across releases

**Priority:** Medium | **Status:** 🟢 Done — the Decision is written and the owner chose the declared name | **Depends on:** — | **Found by:** the state overview of 2026-11-22; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R7, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — a design; its first slice's is in `UX-4007`

## Motivation

A manager asks whether builds became dearer since the last release, and in what. `bga cache-trend` reads the caches of the runs it is given and `bga snapshot --aggregate`
weighs what the store holds; neither compares one release with another or says which elements moved.

## Decision

[`release-cost.md`](../../design/release-cost.md) holds the argument, the sample answer and what was turned down.

```text
Mark:      a name the pipeline declares, BGA_RELEASE or --release, kept as `release` in run-context/v9 beside build_class and not in it. Chosen by the owner on 2026-12-27; dates, a git
           tag and a variant dimension were the others. On the owner's numbers (major.minor.fix.build, 2026-12-27) it is the number without its last part.
Order:     by version where every mark is dotted numbers, else by first capture: a fix for 27.1 can be built after 28.0.0 has begun.
Compared:  one class (build type, variant) on one host; finished builds of one kind; the last 10 of each release, none under 3, which is no base either; undeclared runs counted and left out.
Reported:  per release the median and longest time and the sum of the elements' median times; per pair of neighbours the change against the earlier noise, and the elements new,
           gone or outside their own noise, which with the rest add up to the difference.
Command:   `bga release-trend [--type T] [--bundles DIR] [--format json]`, a contract of its own, not an extension of --aggregate.
First:     the mark alone, since a capture without it can never be read for this.
Guard:     tests/unit/test_a_capture_names_its_release.py - the flag and the variable reach run-context.json, an undeclared capture is byte-identical to today's, two runs that differ
           only in release are one class for `compare`, the band and the aggregate, and the name survives a bundle and is replaced in an anonymized one.
Mutation:  put the name in build_class (the band empties at a new release); drop it from the bundle's rewriting (it leaves under its own name).
```

## Decomposition

surfaces: a design page first; then `bga/run_store.py`, the CLI, the page
inputs: a store with several releases; mixed build types, variants and host classes; a release with too few runs
track: judgement: one Decision before any code, after the role work of round 322

## Required Fix

A Decision: what marks a release in a store, which runs may be compared (the class is host class and build type), what is reported, and whether it extends `--aggregate` or is a command of its own.

## Out of Scope

The implementation, filed from the Decision. Comparing projects: a store holds one.

## Acceptance Test

The Decision answers those four with a sample output drawn from a synthetic store of three releases, and names the guard for the first slice.

## Outcome (round 337, 2026-12-27)

**Premise:** held. No command compares two releases, and no capture says which one it is of.

**Decided:** the owner chose the declared name, and gave the numbers it is cut from: `major.minor.fix.build`, a night that is released (`27.0.0.986`), critical fixes (`27.1.1.35`), reviews
(`27.1.999.6005`). So the mark is the number without its last part. They found a fault in the first design: it ordered releases by their first capture, and a fix for 27.1 built after 28.0.0
had begun would have been compared with 28.0.0. The order is now the version's, and a release with fewer than three nights is no base.

**Sample:** [`release_trend_proto.py`](../../audits/data/round-337/release_trend_proto.py) on 132 captures, 27.1.1 built last with two nights: it stands third, without a figure, and 28.0.0 is
compared with 27.1.0. The four planted changes are named and nothing else.

**Filed:** `UX-4007`, the mark; `UX-4008`, the command. No code changed here, so no mutation.
