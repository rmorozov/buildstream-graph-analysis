# UX-2044: the hook stamps the parent's pool identity into each child's environment, so the classifier binds a relay by pipe identity

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** #380, UX-2018 | **Found by:** round 213, lane B close brief | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py

## Motivation

UX-1856 left a false positive: a 4.3 make re-exec'd on a remade makefile under a forced -j is named although its
relay fed it. Two classifier-only routes failed: matching the fd word gave a false negative, and walking to the
pool-changer gave a false negative through gnumake's symlink.

## Decomposition

surfaces: the hook (fstat of the parent's pool), the classifier
guards: the 4.3 re-exec cell under a forced -j; posix_spawn children
gap: the child carries no pool identity, so the classifier guesses
track: judgement - after #380 and UX-2018

## Decision

One design with [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), whose Decision, Proof and Attacks are this row's: the attached row already binds the image, and the climb past it was the fault, so the hook stamps nothing (part 4).

## Required Fix

The hook stamps the parent's fstat'd pool identity (dev, ino) into each child's environment before exec, including
posix_spawn. The classifier binds a make to its pool by that pipe identity.

## Out of Scope

Out of scope: the two classifier-only routes, which failed and stay failed.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py -q` passes, with the 4.3
re-exec cell naming no escape. Mutation: the climb goes on past an image an attached row binds (the re-exec row returns, red).

## Outcome (round 330, 2026-12-26)

Built with [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), in the classifier: the gap was its climb past an image that an `attached` row already binds. A 4.3 make at `-j8` that remakes an include, gated, hook and ledger read by
`read_jobserver_escapes`: named `own pool` before, nothing now; with that image's own row missing it is named still. Mutation: the climb goes on past a bound image, red (2).

**Deviation:** the hook stamps nothing. The first route needed a write into each child's environment, `posix_spawn` included, to say what the gate's row says already.
