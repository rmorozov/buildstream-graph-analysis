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

**Close measured.** `move_out` renames: the target keeps the source's
inode. It copies only on `EXDEV`. The step is the phase `raw log
copy-out`.

| mutation | reddened |
|---|---|
| the rename always fails | the inode clause, 1 failed |
| no copy after a failed rename | the cross-device clause, 1 failed |
| the step outside a timed phase | 1 failed |
| no `chmod` before the rename | the private-destination clause, 1 failed |
| the source's own mode for a new path | the umask clause, 1 failed |
| rename over a symlinked destination | the symlink clause, 1 failed |
| no `O_NOFOLLOW` and no regular-file check | the symlinked-source clause, 1 failed |
| no regular-file check | the directory clause, 1 failed |
| no `fchown` to the destination's group | the group clause, 1 failed |
| no xattr copy | the xattr clause, 1 failed |
| rename over another owner's file | the owner clause, 1 failed |

**Deviation.** None.

**Review (#355, 2026-11-29).** The rename replaced an existing private
`--raw-log` with the scratch's `0644`; the source now takes the existing
destination's mode before the rename.

**Second review (#355).** A new path takes `0666` less the caller's
umask, as the copy's `open` did; a symlinked `--raw-log` is copied
through, so the file it names gets the capture.

**Third review (#355).** The scratch is sandbox-writable, so the source
is opened with `O_NOFOLLOW`, must be a regular file, and every change is
made through that descriptor; the renamed inode is checked against it.
The rename happens only when the scratch log can take the destination's
mode, group and xattrs (ACLs are `system.posix_acl_access`) and we own
the destination; otherwise the log is written into the destination's
own inode, as the copy before this row did.
