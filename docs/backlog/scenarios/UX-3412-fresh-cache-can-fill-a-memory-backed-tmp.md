# UX-3412: `--fresh-cache` can fill a memory-backed `/tmp`

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 284 (`docs/audits/round-284.md`, "left"), re-measured on main 5baf534a9 | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga snapshot --fresh-cache` (UX-3223) makes the cache with `tempfile.mkdtemp` (`_fresh_cache`, `tools/bga_snapshot.py`), so it
lands in `TMPDIR`, by default `/tmp`. The cache holds every source and artifact of the build. Several distributions mount `/tmp` as a
tmpfs, half the memory by default: there the cache takes the build's own memory, and a large project fills it. Nothing looks at
where the directory is or at the space it has: `grep -n "disk_usage\|statvfs" tools/bga_snapshot.py` prints nothing.
Read from the code; no build has been seen to fail this way.

## Decomposition

surfaces: `_fresh_cache` in `tools/bga_snapshot.py`, `docs/guides/cli.md`
inputs: `TMPDIR` on a tmpfs, on a disk; a user's `XDG_CACHE_HOME` on a disk; a volume with little free space
journey: R1 follows the measure-again step on a real project
gap: the advised command can exhaust memory, and changes the memory figures it measures

## Required Fix

The fresh cache does not land on a memory-backed filesystem unless the user named it, and the command says where it put the cache
before the build starts.

## Out of Scope

Predicting the cache's size. Deleting old fresh caches.

## Acceptance Test

With `TMPDIR` unset and `/tmp` reported as a tmpfs, the cache is made on another filesystem and the path is printed before the build;
with `TMPDIR` named by the user it is used; making it with a plain `mkdtemp` again reddens it.
