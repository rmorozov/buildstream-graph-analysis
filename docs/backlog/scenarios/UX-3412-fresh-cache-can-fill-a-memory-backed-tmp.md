# UX-3412: `--fresh-cache` can fill a memory-backed `/tmp`

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** round 284 (`docs/audits/round-284.md`, "left"), re-measured on main 5baf534a9 | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_fresh_cache_stays_out_of_memory.py`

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

## Decision

The cache goes where the user's `TMPDIR` (or `TEMP`, `TMP`) says, in memory or not. Otherwise it takes the first of these that is not
a tmpfs or ramfs: `/tmp`, the user's `XDG_CACHE_HOME`, `~/.cache`, `/var/tmp`. With none, the capture is refused before the build and the
message names `TMPDIR`. The kernel says which filesystem holds the directory (`/proc/self/mountinfo`, by device number).

## Out of Scope

Predicting the cache's size. Deleting old fresh caches.

## Acceptance Test

With `TMPDIR` unset and `/tmp` reported as a tmpfs, the cache is made on another filesystem and the path is printed before the build;
with `TMPDIR` named by the user it is used; making it with a plain `mkdtemp` again reddens it.

## Outcome

**The close** (a 20 MB tmpfs mounted as the default temporary directory; main puts the cache in it and says nothing before the build):

```text
TMPDIR unset      Fresh cache for this build: /root/.cache/bga-fresh-cache-4x3wr3t7 (59.1G free).
TMPDIR=<tmpfs>    Fresh cache for this build: <tmpfs>/bga-fresh-cache-_h06c7zp (20.0M free, kept in memory).
```

```text
$ python3 -m pytest -q tests/unit/test_a_fresh_cache_stays_out_of_memory.py
9 passed
```

**Mutations**

| mutation | red |
|---|---|
| a memory-backed directory taken, as a plain `mkdtemp` does | 4 failed |
| the user's own tmpfs passed over | 1 failed |
| `tmpfs` not recognised | 1 failed |
| a relative cache home taken | 1 failed |
| a relative `TMPDIR` ignored | 1 failed |
| an interrupt before the build leaves the directory | 1 failed |

**Verifier:** HOLD on lint alone (`S108`, `/var/tmp` as a literal, authorised in the baseline). Its three small points are fixed: the last two
rows above, and `~/.cache` tried after a relative `XDG_CACHE_HOME`.

**Residual:** an overlay whose upper layer is in memory reads as a disk. No real build was run with it.
