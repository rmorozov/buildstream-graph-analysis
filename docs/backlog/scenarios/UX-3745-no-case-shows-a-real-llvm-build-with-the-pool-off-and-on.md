# UX-3745: no case shows a real LLVM build with the pool off and on

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the owner, 2026-09-20; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R5, R1 | **Topic:** docs | **Area:** tools | **Shape:** judgement | **Reading:** owner:a quiet host of 8 cores or more

**Guard:** none — open, no guard named yet

## Motivation

The owner asked in September for a short, convincing story on an LLVM build of about 40 minutes on 8 cores. `docs/cases/` holds one case,
`serial-giant-jobserver.md`, which calls itself a stand-in: 256 generated C files. No page shows what `--jobserver auto` does to a real LLVM element.

## Decomposition

surfaces: `docs/cases/`, a capture workflow or the owner's host
inputs: two captures of one commit, off and auto, cold caches, one host class, repeats
track: judgement: where it can run for long enough on a quiet host

## Required Fix

A case page from two captures of one LLVM element, pool off and on, by the two-capture rule of `UX-0902`, with the spread of the repeats and the cores kept busy.

## Out of Scope

Changing the pool's default, which is the owner's call. ThinLTO on a farm (`UX-3180`).

## Acceptance Test

The page states both walls, the spread and the busy cores, each with its command and capture; if the pool saves nothing, it says so.
