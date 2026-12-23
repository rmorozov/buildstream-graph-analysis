# UX-2680: a refused block write marks its paths seen, so a later read of them is never logged

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's breaker (attack 3) and its `exitrace` runs, 2026-12-22, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`write_window` in `tools/native_trace/hook.c` calls `keep_first_in_sandbox`, which marks each path in the sandbox's
shared table, and only then writes the block; the write's result is dropped. On a full disk the block is refused and
its paths stay marked, so the next process that opens them logs `unique=0 dropped=0` and the element's set reads whole
(8 KiB tmpfs, real hook, `cat dep1` twice with space freed between). `UX-2632` withholds the verdicts when a START or
END was cut as well; a disk that fills and clears between two of them is not seen.
START and END writes are dropped unsaid the same way: a tmpfs full for 1.2 s lost whole processes from a report that named
nothing (round 251's fourth pass). `UX-2682` says so only when a record of the capture's own was refused there.

The same function reads `arena_used` while another thread may be refilling the arena: `exitrace s` left a block with its
full `unique=` and one mangled line in 2 of 2,338 runs. No finished path was lost in either.

## Decomposition

surfaces: `write_window`, `keep_first_in_sandbox` in `tools/native_trace/hook.c`
inputs: `writev` refused, short, whole; a second process after space returns; an exit flush beside a refill
gap: paths are published as logged before they are

## Required Fix

A path whose block did not reach the log is logged by the next process that opens it, or the log says a block was lost.

## Out of Scope

The readers (`UX-2632`).

## Acceptance Test

The two `cat dep1` runs on an 8 KiB tmpfs: the second logs the path, or the element's set is marked cut. A mutation that
marks before the write reddens it.
