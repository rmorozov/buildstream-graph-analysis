# UX-3275: the farm route has only met a stand-in on the same host

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-3182` | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:two hosts, one running BuildGrid and buildbox-worker

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-3182`'s figures come from a second buildbox-casd on the same four cores, with 1 s added to each action. It schedules nothing, shares
the host's CPU with the build it helps, and has no network between them. What a farm buys, and the width at which its reccs cost
the host more than they save, are unread.

## Decomposition

surfaces: `tools/recc_arms.py`'s arms, the farm example, `docs/guides/`
inputs: a farm wider than the host; one that is full; one worker lost mid-build; a cold and a warm toolchain tree
journey: does a farm shorten one huge element, such as LLVM
gap: a compile names its toolchain by a property (`chrootRootDigest`) that buildbox's runners read; other farms' workers are unread
track: judgement

## Required Fix

First the same arms in a container against BuildGrid 0.9 with a buildbox-worker, which shows that a real scheduler takes the actions. Then two
hosts, `giant.bst` at 9,800 lines, farm widths 1, 2 and 4 times the host's cores, against no farm and against a warm cache.

## Out of Scope

Choosing the team's farm. ThinLTO backends (`UX-3180`).

## Acceptance Test

A table of the arms, three repeats each, with the pool's books balanced in every one, and the width past which the wall stops falling, or the
reason the farm loses (owner:two hosts).
