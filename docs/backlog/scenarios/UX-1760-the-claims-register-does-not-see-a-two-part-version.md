# UX-1760: the claims register does not see a two-part version, and two behaviour claims in `tools/` use one

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-1407 | **Found by:** round 199 breaker, 2026-12-05 | **Serves:** the next bump, and the round that trusts the register's per-line completeness | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-1407` widened `VERSIONED` to `bst <X.Y.Z>`; it still needs three parts, so a claim written
`BuildStream 2.8` ages unseen:

```text
$ git grep -nIE '\bBuildStream [0-9]+\.[0-9]+\b' -- 'bga/*.py' 'tools/*.py' | grep -vE 'BuildStream [0-9]+\.[0-9]+\.[0-9]'
tools/bst_extract_run.py:282:    key: BuildStream 2.8's project.conf loader validates top-level keys
tools/bst_extract_run.py:335:# BuildStream 2.8's `cli` group options that change what `show` resolves;
```

Both are behaviour claims, not provenance: each says what a BuildStream source does.

## Decomposition

Input classes: a two-part version naming a behaviour; a two-part version that is provenance; a version
range (`2.7-2.8`).

## Required Fix

`VERSIONED` sees a two-part version; the two lines above are registered claims, read on the pinned wheel
with their `read` sites.

## Out of Scope

Rewording either line.

## Acceptance Test

With the widened pattern the register is complete and green; a new `BuildStream 2.9` line in `tools/`
registered nowhere reds the completeness clause.
