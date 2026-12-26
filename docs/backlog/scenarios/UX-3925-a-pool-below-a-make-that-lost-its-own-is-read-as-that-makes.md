# UX-3925: a pool below a make that lost its own is read as that make's

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 330's breaker on 33700e5f5 (`UX-3921`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

An `alone` or `attached` row carries a pipe's `r,w` word, matched as text. A plain recipe has those fds closed, so a second make that no gate holds gets the same numbers for a pipe of its own,
and its children read as inside. A pool of 3, make 4.3, the top step `BGA_POOL=1:1:/nope env -u MAKEFLAGS make -j8`, its recipe:

```text
gnumake -j8  (make by another name)           6 jobs at once   nothing named; main names the outer make
env -u BGA_TOKEN make, MAKEFLAGS += -j8       6                the sandbox's row alone, at a ceiling of 4
```

It takes a make that lost its pool, a pipe, and an ungated make below it. On 4.4.1, a `+` recipe, and below a make on a live relay the second one is named.

## Decomposition

surfaces: `_foreign`'s `binding[3]`, `relay_bindings`
inputs: the two above; the outer make's own plain recipes, which carry the same word
gap: two pipes with one spelling, and no inode where the fds are closed
track: judgement - the jobs at once below an `alone` make, which has one

## Required Fix

A make that runs more than one job below a make on its own slot is named, or the sandbox is.

## Out of Scope

Holding such a make.

## Acceptance Test

The two inputs are named; the four `ALONE` cells still name nothing. Mutation: the fix undone (red).
