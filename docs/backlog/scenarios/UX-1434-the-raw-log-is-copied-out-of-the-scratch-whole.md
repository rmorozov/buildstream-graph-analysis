# UX-1434: the raw log is copied out of the capture scratch whole, in no timed phase

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md) (2026-11-29) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_the_raw_log_is_moved_out_of_the_scratch.py

## Motivation

`copy_out` runs `shutil.copyfile` on the raw log from the scratch to
`--raw-log` after the build. The scratch lives under the project's bga
directory, which is usually the snapshot's filesystem. The copy is 2.2 s
for 1.9 GB from page cache here, so about 12 s at 10 GB and more from
disk. It runs before the first timed phase, so `tail.json` charges it to
nothing.

## Decomposition

Input classes: scratch and snapshot on one filesystem, on two, no raw log. Journey: `bga snapshot`'s `tail.json`.

## Required Fix

`os.replace` when both paths are on one filesystem, and the copy only
when they are not. Time the step under its own name either way.

## Out of Scope

The other files `copy_out` moves; they are small.

## Acceptance Test

A capture whose scratch and snapshot share a filesystem keeps the raw
log's inode, and `tail.json` carries a row for the step.

## Outcome (round 177, 2026-11-29) — 🟢 Done

**Gap measured.** `cp` of the audit's 1M-process log (1.89 GB, page
cache): 2.2 s, under no `tail.json` row.

**Close measured.** The step is the phase `raw log copy-out`. The log
is written into the destination's own inode by `copy_file_range`, by
chunks where the kernel refuses: 1.39 / 1.27 s against `copyfile`'s
2.21 / 1.30 s, interleaved, on this container's filesystem (no reflink).
The scratch log is opened `O_NOFOLLOW | O_NONBLOCK` and must be a
regular file; a refused one removes the placeholder and the build
raises `RawLogRefused` after its salvage, so no empty Plane 2 is
published as a capture.

| mutation | reddened |
|---|---|
| a new inode renamed over the destination | inode, private, symlink, xattr, 5 failed |
| no chunked fallback | the kernel-copy clause, 1 failed |
| the step outside a timed phase | 1 failed |
| no `O_NONBLOCK` | the FIFO clause, 1 failed |
| no `O_NOFOLLOW` and no regular-file check | the symlinked-source clause, 1 failed |
| no regular-file check | the directory clause, 1 failed |
| the placeholder kept on refusal | the refusal clause, 1 failed |
| no `RawLogRefused` raised | the build clause, 1 failed |
| chunks retried on any kernel-copy error | `ENOSPC` clauses, 5 failed |
| a write failure not caught | the kept-trace clauses, 4 failed |
| the partial copy left in place | 2 failed |
| the scratch removed whatever it holds | the kept-trace clauses, 4 failed |
| the kept trace not made owner-only | the private clause, 1 failed |
| kept beside the scratch, not in it | cross-filesystem and second-capture clauses, 3 failed |
| Ctrl-C in the copy-out not caught | the Ctrl-C clause, 1 failed |
| Ctrl-C not carried as interrupted | the Ctrl-C clause, 1 failed |
| the scratch kept whole | the prune clause, 1 failed |
| the interrupt drops the refusal | 1 failed |
| `main` parses after an interrupted refusal | 1 failed |
| the interrupt raised before `copy_out` | 1 failed |

**Deviation.** The Required Fix's rename is gone. Four reviews on #355
found what replacing the destination's inode loses: its mode, the
caller's umask, a symlink, its group and ACLs, a hard link. Writing into
it keeps all of them, and costs no more than the base's copy here; the
row keeps the timed phase and the sandbox-safe open, not a speed-up.

**Fifth and sixth reviews (#355).** A kernel copy falls back to chunks
only on `ENOSYS`/`EXDEV`/`EINVAL`/`EOPNOTSUPP`. A write that fails, or a
Ctrl-C during it, removes the partial copy and keeps the complete log
inside the capture's own `mkdtemp` scratch (0700, unique per run, on
whichever filesystem the scratch landed), made 0600; `capture_scratch`
prunes everything else and spares it. The build raises `RawLogRefused`,
or `CaptureInterrupted`, naming the path; `main` exits 130 without
parsing Plane 2.
