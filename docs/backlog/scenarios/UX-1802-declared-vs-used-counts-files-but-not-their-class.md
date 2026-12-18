# UX-1802: declared_vs_used counts a dependency's opened files but not what kind of file, so an interface-only consumer is invisible

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A split moves a consumer to `e-abi` only if it reads e's interface and nothing else. `compute_declared_vs_used` (`tools/bst_native_build_tracer.py`) publishes `staged_files` and `opened_files` per (consumer, dependency), counts only. The input to a Split is the class of what was read: headers, `.pc` files, shared libraries, static archives, executables run, data.

## Decomposition

Surfaces: `compute_declared_vs_used`; the Plane 2 opens and execs it already joins; the published row's schema and its contract version. Input classes: a header opened by a compiler; a `.so` opened by `ld` or `collect2`; a `.so` copied by `install` or `cp` (not a link input); an executable exec'd; a `.pc` read by pkg-config; a static archive; a file the classes do not name.

## Required Fix

Per (consumer, dependency) publish opened-file counts by class: header, pkg-config, shared library linked, static library, executable run, other. A dependency whose opens are all header and pkg-config is marked interface-only. The class comes from the path and the opening process (a `.so` opened by `ld` is linked, an exec'd file is run), never from the path alone.

## Out of Scope

Reads the hook does not see: the dynamic loader's own opens and `dlopen` (the hook interposes `open*` and `execve` only), and a configure probe inside a statically linked tool. Content digests of the opened files.

## Acceptance Test

On a `bst-examples` capture with a library element and three consumers, one compiling against its headers only, one linking it, and one copying its `.so` with `install`, only the first edge reads interface-only and the third's `.so` reads other. A mutation that classes a `.so` by path alone reddens the copying consumer.
