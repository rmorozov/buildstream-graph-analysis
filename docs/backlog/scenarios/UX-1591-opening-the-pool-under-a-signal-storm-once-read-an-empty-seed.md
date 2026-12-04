# UX-1591: opening the pool under a signal storm once read an empty seed

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** none | **Found by:** the round-186 breaker (`poolspam.py`, first version), 1 occurrence; perhaps also CI on #368 at `83aff22a2` (no storm: `test_the_leak_example_refunds_only_the_dead_holder.py::test_the_capture_audits_the_dead_holder_with_or_without_a_broker[1]` read `EAGAIN` from the seed, run 47302281332; green on re-run, same cause unconfirmed) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — suspect, unreproduced

## Motivation

Under SIGINT spam with a handler that does not raise, one `Pool` open failed in `open_jobserver` with
`RuntimeError: jobserver FIFO ... holds 0 readable bytes after seeding 3`. Suspect: `_put_tokens` or `FIONREAD` meets
`EINTR` in a way the seed check reads as zero. Seen once; not chased.

## Decomposition

surfaces: `open_jobserver` and `_put_tokens` in `tools/jobserver/_io.py`
guards: a seed written under a signal storm reads back its own count
gap: unknown until reproduced
track: bounded once reproduced

## Required Fix

Reproduce first (a storm of a non-raising handler around `open_jobserver`, 10,000 opens); then make the seed and
its read-back retry on `EINTR`.

## Out of Scope

A handler that raises: that interrupt is the caller's.

## Acceptance Test

10,000 opens under the storm: 0 `RuntimeError`. Mutation: the read-back without its retry (red).

## Outcome
