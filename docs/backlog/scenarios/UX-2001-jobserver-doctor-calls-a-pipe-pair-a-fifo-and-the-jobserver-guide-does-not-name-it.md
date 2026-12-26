# UX-2001: `bga jobserver doctor` calls a pipe pair a FIFO, and the jobserver guide does not name it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 8 (2026-12-07) | **Serves:** R4 | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3778; the guard is that row's

## Motivation

Under GNU Make 4.3, `all:\n\t+@bga jobserver doctor` with `make -j3` prints `auth 3,4` and "verdict trusted: one FIFO 15:63263,
2 tokens idle in it": an anonymous pipe pair reported as a FIFO. `docs/guides/cli.md` documents the command;
`docs/guides/jobserver.md`, where a pilot reader looks first, has no section on it.

## Required Fix

The verdict names a pipe pair as one; `jobserver.md` points to the doctor.

## Out of Scope

The doctor's checks.

## Acceptance Test

The make 4.3 run above prints a pipe-pair verdict; `jobserver.md` links the command. A mutation back to "FIFO" reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3778`](UX-3778-four-shipped-answers-and-switches-are-in-no-guide.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): GNU Make 4.3, make -j3 running python3 -m bga.cli jobserver doctor; grep jobserver.md.

```text
auth     3,4
verdict  trusted: one FIFO 15:80988, 2 tokens idle in it
grep 'jobserver doctor' docs/guides/jobserver.md -> nothing
```
