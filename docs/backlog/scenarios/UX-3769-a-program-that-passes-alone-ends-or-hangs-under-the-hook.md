# UX-3769: a program that passes alone ends or hangs under the hook

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `hook` · stops, `hook` · hangs

**Guard:** none — open, no guard named yet

## Motivation

The hook makes system calls and library calls that the program does not. A filter that kills on one, a name that the program defines itself, a pointer that libc would answer with EFAULT, or a constructor that holds the loader's lock ends or hangs the step. Configure tests that pass a bad pointer on purpose are the likeliest to be met.

The lines that wait with it: `dev_lows.py --group hook stops`, `dev_lows.py --group hook hangs`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-3089`](UX-3089-a-filter-that-kills-close-of-minus-one-ends-the-program.md) a filter that kills `close(-1)` ends the program under capture. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/native_trace/hook.c`: its constructor, `resolve`, the wrappers of `open` and `fopen`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

A traced program ends as it does with no hook. Where the hook cannot do its work without a call that a filter kills, `bga doctor` names the call and its argument.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Every case of the group ends with the status it has with no hook, or is named by the doctor. The bad pointer cells read EFAULT. Mutation: the path read before the call.
