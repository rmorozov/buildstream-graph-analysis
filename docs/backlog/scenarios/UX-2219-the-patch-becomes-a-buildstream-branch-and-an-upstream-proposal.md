# UX-2219: the patch becomes a BuildStream branch and an answer on upstream #1968

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2216 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** unpayable:needs the owner's word before posting upstream

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

apache/buildstream#1968 (opened 2024-11-13, `enhancement`, no maintainer comment, no PR) asks for this. A runtime
patch is an experiment, not a product; the lasting form is BuildStream joining a pool it was handed
(`scheduler: jobserver: off | host | inherit`), with bga hosting the pool as an instrument.

## Decomposition

surfaces: a branch of BuildStream 2.8.2 built from source, its tests, a comment on #1968
guards: BuildStream's own test suite on the branch; bga's patch cases run against the built wheel
gap: the design lives only in a bga module patching private code
track: after UX-2216's reading; the comment posts only on Ruslan's word

## Required Fix

Port the patch's hooks to a 2.8.2 branch as real code (`_context.py`, `resources.py`/`scheduler.py`,
`_sandboxbuildboxrun.py`, a FIFO host for `host`), build the wheel, run both suites, and draft the #1968 comment
with the readings.

## Out of Scope

Merging upstream.

## Acceptance Test

BuildStream's suite and the bga patch cases pass on the built wheel, and the draft comment is in the Outcome; the
post itself waits on the owner.
