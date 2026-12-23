# UX-2715: a string at a path the policy calls a measurement travels unread

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_exported_value_path_declares_what_it_discloses.py`

## Motivation

`bga/disclosure.py` classes a measurement `C`, and `bga/bundle.py` keeps a class C value whatever its type. A producer that
starts to write text at such a path, an error message beside a count for example, sends that text verbatim: the policy
names the path, so nothing refuses, and the residue scan knows only the names already in its dictionary. The value is
listed on the review screen under "kept verbatim". No current producer does this in the six real captures of round 253.

## Decomposition

surfaces: `bga/disclosure.py`'s class C, its paths that hold words
input classes: a number, a boolean, null, a string
journey: `capture` -> `bundle --anonymize`
guards: a string at a class C path is a gap

## Decision

```text
Route:     `_refused` admits only a number, a boolean or null at class C, and the export's `_leaf` refuses a string there
           too. Three kinds of path did hold words: `cache_capacity.*_declared` (`50%`, `infinity`), the invocation ids (`4121`,
           `None`) and `jobs_denominator` (`graph`), each now a class B vocabulary.
Files:     bga/disclosure.py bga/bundle.py
Size:      40
Guard:     test_every_exported_value_path_declares_what_it_discloses.py
Mutation:  admit a string at class C, in either place
Class:     product (R5)
Invariant: none
```

## Required Fix

Class C admits a number, a boolean or null. A path that holds words of a fixed set moves to a class B vocabulary.

## Out of Scope

Class D host strings, kept by the 2026-09-27 decision.

## Acceptance Test

A string at each class C path is a gap; letting one through reddens it.

## Outcome (round 260, 2026-12-23) — 🟢 Done

**Premise:** held for any new producer; three current paths held words of a fixed set, and none held a name.

### The gap and the close, measured

`leaked note` put at each class C path of the declared policy:

```text
main   no gap; the string is exported verbatim, listed under "kept verbatim"
here   a gap at each one, and the export refuses the bundle
```

Three kinds of path did hold words (`50%`, `infinity`; an invocation id `None`; the `graph` of `jobs_denominator`) and are now
class B vocabularies. The policy reads the 38 published captures as before, and two real snapshots, one with a jobserver and
one through a wrapper with cache quotas, export.

CI found the third on this row's own pull request: `test_a_real_snapshot_exports_anonymized.py` failed in both arms, since only
a build whose graph grants a width writes that word, and the two snapshots above had none. Reproduced here on BuildStream
2.8.2 (2 failed, then 2 passed). An AST sweep of `bga/` and `tools/` for a string written under the last name of each of the
449 class C paths names no other producer of one.

### Mutations verified red and reverted

3: a string admitted at class C in the policy's own check, and in the export's; `jobs_denominator` back in class C.

### Deviation from the Required Fix

None.
