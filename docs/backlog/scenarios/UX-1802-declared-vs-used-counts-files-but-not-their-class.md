# UX-1802: declared_vs_used counts a dependency's opened files but not what kind of file, so an interface-only consumer is invisible

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-3290` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_consumer_says_what_it_read_of_a_dependency.py`

## Motivation

A split moves a consumer to `e-abi` only if it reads e's interface and nothing else. `compute_declared_vs_used` (`tools/bst_native_build_tracer.py`) publishes `staged_files` and `opened_files` per (consumer, dependency), counts only. The input to a Split is the class of what was read: headers, `.pc` files, shared libraries, static archives, executables run, data.

## Decomposition

Surfaces: `compute_declared_vs_used`; the Plane 2 opens and execs it already joins; the published row's schema and its contract version. Input classes: a header opened by a compiler; a `.so` opened by `ld` or `collect2`; a `.so` copied by `install` or `cp` (not a link input); an executable exec'd; a `.pc` read by pkg-config; a static archive; a file the classes do not name.

## Decision

Shaped 2026-12-24 by the session.

```text
Route:     `compute_declared_vs_used` splits `opened_files` of each `used` row into `opened_by_class` (header,
           pkg_config, shared_library_linked, static_library_linked, executable_run, directory, other; every key present,
           summing to `opened_files`) and says `interface_only` where every file of them is header or pkg_config and
           nothing says that a read went unnamed. Where something does, `interface_doubt` says what.
Path side: a `.so`, a `.a` and a file under bin, sbin or libexec is never interface, wherever it lies; then `.pc`; then
           header: a C or C++ header suffix anywhere, or any file under an `include` directory. Whoever opened
           them: a header copied is still a header read. A CMake package file is `other`.
Process side: `OpensReader` already passes the START and END lines (`divert`). Per sandbox it keeps each pid's last
           program and the processes (pid and start) with no END. A block's libraries join `linked` when its pid runs a linker (ld and its
           bfd, gold, lld, mold spellings, a cross prefix, a version suffix, collect2). A first window's first path joins
           `ran` when it is under bin, sbin or libexec and its name holds the START's program (`cc` in `x86_64-…-gcc-13`).
First opener: the hook writes a path once per sandbox (UX-1241), so a library that `install` or `strip` opened first and
           `ld` after reads `other`: `linked` and `run` are lower bounds, and the note says so.
Doubts:    a START with no END of the hook's own, or a kill the spine saw (its opens are lost); an opened path none of the
           consumer's dependencies staged that has the name of a library or program this one staged, or that ends as the path of
           any file it staged beside its interface (an alias); an open under a directory fd while a directory above
           such a file, or its alias, was opened.
Rejected:  a hook change that writes a library again for a linker (the hot path, for a figure no decision
           reads: a library in either class already blocks `interface_only`); `.so` by path alone (the copying consumer);
           joining START records from the fold (a second pass over what this pass already sees).
Proof:     a wrong, reused or missing opener pid moves a file between linked, run and other, never into header or
           pkg_config. "Nothing else was read" needs every read seen: UX-3290 closes stdio and the fortified opens, the
           doubts withhold it where a read is known lost or unnamed, and what no open shows (the loader, `dlopen`,
           `stat`) is said in the note. A dropped, cut or unhooked read set stays `uncovered` and has no row.
Contract:  additive keys on `plane2/v4`'s `used` rows; no bump. The anonymizer's disclosure table names each.
Files:     tools/bst_native_build_tracer.py, bga/disclosure.py, docs/guides/json-contracts.md,
           tests/unit/test_a_consumer_says_what_it_read_of_a_dependency.py
Size:      170
Guard:     tests/unit/test_a_consumer_says_what_it_read_of_a_dependency.py - the real hook under a real cc, ld and
           install over one library, plus hand-written logs for each class and each doubt
Mutation:  class a `.so` by path alone; drop the pid from the sandbox key; keep the first START; count a `.cmake` as
           interface; mark interface_only on any header; lose the classes when two sandboxes merge; drop each doubt
Class:     product
Invariant: none, no shared state
Split:     one track, after UX-3290
Question:  none
```

## Attacks

The breaker ran the first design as a prototype over the real hook, gcc, clang, ld and cp. Its `Proof:` borrowed the trust of `used`, which
one read seen makes true; `interface_only` needs every read seen.

| Attack | Read as | Answer |
|---|---|---|
| link with clang, `gcc -fno-use-linker-plugin` or bare `ld`; `ar x`; `objcopy` | interface-only | `UX-3290`: the hook records `fopen` |
| a program built with `-D_FORTIFY_SOURCE=2` opens the `.so` | interface-only | `UX-3290` |
| a link through gcc's default directory, spelled with `..` | interface-only | `UX-3290`: the reader collapses it |
| a `/lib` alias of `/usr/lib` | interface-only | doubt: same name, path no dependency staged |
| `timeout -s KILL` on a process holding the `.so` | interface-only | doubt: START with no END |
| `openat` under a directory fd of the library directory | interface-only | doubt |
| real `pkg-config` on the `.pc` | no `.pc` | `UX-3290` |
| `include/libimpl.so`, `include/bin/tool` | header | library and program are asked first |
| `cat x; cat dep/bin/tool`; a subshell or fork child that reads the tool | run | `ran` needs the START's program name |
| a nested pid namespace, whose ld was pid 2 | linked | accepted: moves a file among non-interface classes |
| `ctypes.CDLL`, `test -f` | interface-only | accepted, and said in the report's note |

The breaker's second pass, over the built code (11 findings, 4 High, and 3 Mediums over their fixes; two of the Highs and one Medium are the hook's, `UX-3290`'s):

| Attack | Read as | Answer |
|---|---|---|
| a kill under `--trace-spine`, whose END is the kernel's | interface-only | only the hook's own END counts; a spine `exit=signal:` is a doubt, a fork child's too |
| `tar -C lib/`, `grep -r x lib/`: a directory with a slash | interface-only | the reader drops it |
| a killed process's pid used again in the sandbox | interface-only | a process is its pid and its start |
| a merged-`/usr` alias of a data file or of a directory | interface-only | doubt: a path one staged path ends as |
| an element the consumer does not depend on stages the alias | interface-only | only the consumer's own dependencies account for a path |
| SIGKILL between a process's END and the block written right after it | interface-only | accepted: it had left `main` by itself, and the window is two writes |
| `opendir`, or a link of another name, then `openat` under it | interface-only | open: `UX-3291` |
| a log saved by a hook older than `UX-3290`, read by this `bga capture report` (Codex, on PR 517) | interface-only | doubt: each block says `stdio=1` now, and one without it withholds the mark |
| two processes of one pid number in two nested namespaces, started in one 10 ms tick, one killed | interface-only | accepted: the START says no more |
| a fork child killed with no spine | interface-only | accepted: the log holds no sign of it |
| a dependency listed as `bst` lists it, its directories beside its files | not interface-only | a staged directory is its own class |
| `/etc/passwd` or `/tmp`, where this dependency stages `/x/etc/passwd` or `/var/tmp` | doubt | only a path no dependency of the consumer staged, of two parts or more |
| a dependency only a killed process read | never read | on main too: `UX-3292` |

## Required Fix

Per (consumer, dependency) publish opened-file counts by class: header, pkg-config, shared library linked, static library, executable run, other. A dependency whose opens are all header and pkg-config is marked interface-only. The class comes from the path and the opening process (a `.so` opened by `ld` is linked, an exec'd file is run), never from the path alone.

## Out of Scope

Reads the hook does not see: the dynamic loader's own opens and `dlopen` (the hook interposes `open*` and `execve` only), and a configure probe inside a statically linked tool. Content digests of the opened files.

## Acceptance Test

On a `bst-examples` capture with a library element and three consumers, one compiling against its headers only, one linking it, and one copying its `.so` with `install`, only the first edge reads interface-only and the third's `.so` reads other. A mutation that classes a `.so` by path alone reddens the copying consumer.

## Outcome

**The gap, measured** on a BuildStream 2.8.1 build of one library and three consumers (gcc 14.3.0 in the sandbox; the project is
this Acceptance Test's): each consumer's row held `staged_files` and `opened_files` and nothing to tell them apart by.

**The close, measured** on the same project, `bga capture run --trace-opens . plane2.json -- bst --builders 2 build all.bst`:

```text
copier.bst {'other': 1} False
header.bst {'header': 1} True
linker.bst {'header': 1, 'shared_library_linked': 1} False
```

(`opened_by_class`, zeros left out, and `interface_only`, of each row whose dependency is `libfoo.bst`.) The text report adds one line:

```text
  1 of them read nothing but headers and .pc files (`interface_only` in the JSON report): such a consumer could depend on an interface element instead
```

A START with no END is rare where nothing is killed: in the first 4,000,000 bytes of the raw log of the `captures/fdsdk-cold-latest` capture, 3,647
STARTs leave 28 open, 27 of them in the last lines before the cut.

### Mutations verified red and reverted (57)

| # | mutation | failed of 61 |
|---|---|---|
| M1 | a `.so` classed by path alone | 6 |
| M2, M3 | a pid not keyed on its sandbox; its first START kept | 2; 1 |
| M4, M5 | a `.cmake` is interface; any header is enough | 3; 2 |
| M6, M7 | two sandboxes merge and lose `linked`; `ran` | 1; 5 |
| M8..M11 | `ran` without the program's name; in any window; outside bin; with no START | 1 each |
| M12, M13 | a library, a program under `include` is a header | 1 each |
| M14..M16 | a killed process ignored; END ignored; another element's counted | 7; 34; 2 |
| M17..M19 | an alias ignored; a sibling's library taken for one; a data file's name taken for one | 3; 2; 3 |
| M20..M23 | a directory fd ignored; counted anywhere; a directory opened by name; a header's directory | 4; 3; 2; 2 |
| M24..M26 | no linker version suffix; an archive counted as shared; no text line | 1 each |
| M27..M29 | the spine's END taken for the hook's; its kill ignored; any END of its a kill | 1 each |
| M30, M31 | a reused pid; one killed process counted twice | 1 each |
| M32..M34 | a data file's alias ignored; a directory's; a stranger's staging accounts for a path | 1 each |
| M35..M37 | a directory is `other`; one alone is interface; one is implementation | 6; 1; 1 |
| M38, M39 | `/tmp` taken for `/var/tmp`; a sibling's data file for this one's | 1; 2 |
| M40..M46 | no `collect2`, `mold`, `gold`; unended not summed, not relabelled; one parent only; `.h` and `.hpp` alone | 1 each |
| M47..M54 | each new line of the anonymizer's policy removed | 1 each |
| M55..M57 | an older hook's log not doubted; one old sandbox of two lost in the merge; the hook not saying `stdio=1` | 1 each |

The opens pass reads 400,000 processes of three paths in 5.1 s of CPU, 3.3 s before (`gen.py 400000 50`, a synthetic log of 50 sandboxes).

### Deviation from the Required Fix

The real copying consumer runs `strip -o`, not `install`: the sandbox's coreutils is static busybox, which the hook cannot see. The guard runs
the host's `install`. `interface_doubt` is new: the row asked for a mark, and the breaker showed what the mark must not cover.
