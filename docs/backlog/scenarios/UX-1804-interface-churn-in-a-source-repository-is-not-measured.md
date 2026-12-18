# UX-1804: no reading says how often a repository's interface files change, nor which change at every release

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A split pays only if the interface's output is stable across most of its source's changes. `linux/version.h` (`LINUX_VERSION_CODE`) and glibc's `features.h` (`__GLIBC_MINOR__`) change at every release whatever the declarations do, and the kernel's `headers_install` reads the top `Makefile`, whose `SUBLEVEL` moves every stable release.

## Decomposition

Surfaces: a reader over an upstream git repository and a set of path globs; the same commit walk as `UX-1800`. Input classes: a commit touching only interface globs; one touching none; a release tag; a file that changes at every tag (a stamp); a generated header absent from the tree.

## Required Fix

For a repository, a revision range and interface globs, publish: commits touching the globs against all commits, per file the share of release tags at which it changed, and the files that changed at every tag, marked as version stamps.

## Out of Scope

Cloning upstreams automatically from `.bst` sources. Generated interfaces (syscall tables), which need a build.

## Acceptance Test

On a blobless clone (`--filter=blob:none`) of the GitHub mirror `gregkh/linux` between `v6.18.40` and `v6.18.41` and the tags between them, with `include/uapi/**` and `Makefile` (kernel.org answers 403 through this container's proxy), `Makefile` reads as changed at every tag and is marked a stamp. A fixture repository with a stamp file and a stable header separates them; a mutation that drops the per-tag test reddens it.
