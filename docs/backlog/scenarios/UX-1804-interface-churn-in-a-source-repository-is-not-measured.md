# UX-1804: no reading says how often a repository's interface files change, nor which change at every release

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_interface_is_told_from_its_version_stamp.py`

## Motivation

A split pays only if the interface's output is stable across most of its source's changes. `linux/version.h` (`LINUX_VERSION_CODE`) and glibc's `features.h` (`__GLIBC_MINOR__`) change at every release whatever the declarations do, and the kernel's `headers_install` reads the top `Makefile`, whose `SUBLEVEL` moves every stable release.

## Decomposition

Surfaces: a reader over an upstream git repository and a set of path globs; the same commit walk as `UX-1800`. Input classes: a commit touching only interface globs; one touching none; a release tag; a file that changes at every tag (a stamp); a generated header absent from the tree.

## Decision

Shaped 2026-12-24 by the session.

```text
Route:     `bga interface-churn REPOSITORY START..END GLOB...`, git plumbing over commits and trees, no file content, so a blobless
           clone answers offline. A release is a tag in the range; it is compared with the nearest tagged ancestor, START included.
Stamp:     a file changed at every release compared. With one release every changed file is one, and the answer says so.
Rate:      the commit share and the release share, each with and without the stamps: what `--interface-rate` of `whatif --split` takes.
Rejected:  a flag of `bga churn` (its subject is a BuildStream project, this one's any git repository); tags by date or by name (a
           maintenance release would be compared with a newer line's); reading versions out of the files (needs the content).
Contract:  `interface-churn/v1`, new.
Guard:     tests/unit/test_an_interface_is_told_from_its_version_stamp.py - a repository with a stamp, a header and a side branch
Mutation:  drop the per-tag test; read stamps off commits; let git simplify the history; take the nearest tag by name
Class:     product
```

## Required Fix

For a repository, a revision range and interface globs, publish: commits touching the globs against all commits, per file the share of release tags at which it changed, and the files that changed at every tag, marked as version stamps.

## Out of Scope

Cloning upstreams automatically from `.bst` sources. Generated interfaces (syscall tables), which need a build.

## Acceptance Test

On a blobless clone (`--filter=blob:none`) of the GitHub mirror `gregkh/linux` between `v6.18.40` and `v6.18.41` and the tags between them, with `include/uapi/**` and `Makefile` (kernel.org answers 403 through this container's proxy), `Makefile` reads as changed at every tag and is marked a stamp. A fixture repository with a stamp file and a stable header separates them; a mutation that drops the per-tag test reddens it.

## Outcome

**The gap, measured.** `grep -rn "uapi\|stamp file" bga/` on `1f34b7ef1` finds no reader of an upstream; `--interface-rate` was a figure to guess.

**The close, measured** on a blobless clone of `gregkh/linux`, 0.35 s and no blob fetched:

```text
$ bga interface-churn linux v6.18.40..v6.18.41 'include/uapi/**' Makefile
1 of 3 commits in v6.18.40..v6.18.41 changed an interface file (33.3%), and 1 of 1 release did (100.0%).
Without the version stamps: 0 commits (0.0%) and 0 releases (0.0%).
One release was compared, so any file it changed reads as a stamp: start the range earlier.
Version stamp: Makefile changed at every release (1 of 1).
```

That is the Acceptance Test. One release cannot tell a stamp from a coincidence, so the whole line was read too:

```text
$ bga interface-churn linux v6.18..v6.18.41 'include/uapi/**' Makefile
81 of 10,600 commits in v6.18..v6.18.41 changed an interface file (0.8%), and 41 of 41 releases did (100.0%).
Without the version stamps: 28 commits (0.3%) and 15 releases (36.6%).
Version stamp: Makefile changed at every release (41 of 41).
```

`linux-headers` pinned to stable releases keeps its declarations at about two updates of three, if the stamp stays out of its key.

### Mutations verified red and reverted (8 of 9)

| mutation | failed of 25 |
|---|---|
| the per-tag test dropped: any changed file is a stamp | 4 |
| stamps read off commits, not releases | 5 |
| no `--full-history` | 3 |
| the nearest release by name | 1 |
| START is no release | 8 |
| renames followed | 2 |
| merges counted | 2 |
| a tag of a tag dropped, as git before 2.45 leaves it | 1 of 26 |
| every earlier tag asked for its distance, not the nearest of each line | 0: the same answer, with more calls to git |

### Deviation from the Required Fix

None in what is published. `git log` with a pathspec drops a side branch merged without its changes; `--full-history` keeps it, and the guard holds a repository that shows it.
