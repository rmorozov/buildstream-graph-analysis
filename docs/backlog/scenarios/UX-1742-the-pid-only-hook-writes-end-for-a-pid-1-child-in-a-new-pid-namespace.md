# UX-1742: the pid-only hook writes END for a pid-1 child in a new pid namespace

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's deep breaker on PR 380 (`c68602f59`), 2026-12-04 (`/mnt/project-files/steward-breaker-2026-12-04/brk380/REPORT.md`), item 5 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Without `MADV_WIPEONFORK` (a kernel before 4.14, or `-DHOOK_PID_ONLY`), `UX-1620` tells a fork child by its pid
alone. A process that is pid 1 of its namespace forks after `unshare -p`, and the child is pid 1 of the new
namespace. That child passes the check and writes an END for pid 1. `unshare -pf --mount-proc env
LD_PRELOAD=head_pid.so ./ns`: the pid-only build writes 2 ENDs, the page build 1.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`is_mine`)
guards: none
gap: a pid compared across pid namespaces
track: judgement (also compare `getppid()`, or the pid namespace's inode from `/proc/self/ns/pid`)

## Required Fix

In the pid-only build, a fork child whose pid equals the constructor's pid in another namespace writes no END.

## Out of Scope

The page build, which already tells the two apart.

## Acceptance Test

The `ns` recipe under `-DHOOK_PID_ONLY` reads 1 END. Mutation: the pid compared alone (red).
