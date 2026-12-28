# Round 302 - what a command held, and which files it read

Run on 2026-12-24 on `claude/project-thread-hydzdn`, base main `c46febe79`. Ruslan picked this lane, the capture hook, from the backlog overview.

```text
closed        UX-3043, a small command is recorded at its own peak memory
              UX-3291, a file opened under a directory's descriptor is named
              UX-3294, the hook finds libc's functions without the loader
              UX-3292, what a killed process read is no "never read" candidate (a second pull request, after 529)
kept open     UX-3100, a design found, nothing built: no build has been seen to meet it
filed, open   UX-3490, a trapped open answered with 0; UX-3491..UX-3509 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

```text
                                                     main           this round
a 13 MiB child of a 700 MiB parent                   731040 KiB     13812 KiB
`tar -C alias libfoo.so`                             a count        the library's path
a fork child and its sharer, first open, 500 runs    11 hang        0 hang
```

A capture with `--trace-opens` pays for the names: `tar -x` of 20,000 files takes 177 ms for 152 (medians of 8). A directory walk pays nothing, and
is still only counted: named, one `find` over the staged tree made every dependency a used one.

What changes in a report: fewer commands count as large jobs, and more dependencies read `used`, for reads that had no name.
`bga compare` of a capture made before this with a later one says that part of a memory difference may be the recording.

With `UX-3292` an element with a process that ended without saying what it opened loses its unread candidates, with the count and the reason. In a real
build that was the killed shell's element alone; an element that lld links keeps its candidates, and is `interface_only` again.

## Checks

- **Breaker on `UX-3292`**: the design's prototype gave 5 Mediums and Lows and was redesigned; the build gave one Medium, a block without the word that settled a process without a start, fixed.
- **Breaker on `UX-3292` joined with round 298 and PR 532**: 45 real builds, no High, one Low. A sandbox that `UX-3427` gives to a neighbour now takes the neighbour's candidate with it, 2 of 14 killed builds.
- **Breaker on the join with round 299**: 24 torn logs, shared pids, interrupted captures and exports; nothing the join broke.
- **Codex**: one finding, fixed: the note followed the version, which both sides of the change share.
- **CI**: the anonymized export refused the stamp's new word; fixed, with a guard that needs no `bst`.
- **Breaker, four passes** (one on the design, one of 2,592 cases on the last answer): two Highs, both where the hook looks for the loader's list. First a program's own `getauxval` answered; then
  `/proc/self/auxv` named a packer's unmapped stub and every UPX program ended with 139. The list now comes from the stack, by no call. One Medium is accepted: a filter that traps
  `rt_sigprocmask` can end a program that opens under a descriptor with SIGSYS blocked (`UX-3291`, Attack 10).
- **Verifier**: held `UX-3294` (with no log every name asked the loader) and found the walk above. Both fixed.
- **Mutations**: all red on the code as merged, the counts in each Outcome. Three tests had passed under theirs and were changed.
- **Libraries**: glibc 2.23, 2.31, 2.35, 2.39 and 2.43; on musl 1.2.4 the hook asks as main's does.
- **Not measured**: a real build whose advice changes by `UX-3043`; other processors than x86-64.

## Breaker Lows

- low · `tools/native_trace/hook.c` · capacity · wrong-figure · past some 800 supplementary groups `VmHWM:` is beyond the 8 KiB read and the parent's figure stands · `Groups:`
- low · `tools/native_trace/hook.c` · capacity · stops · a name with no end before an unmapped page gives 139 for EFAULT under a descriptor too, as under the cwd on main · `unterm`
- low · `tools/native_trace/hook.c` · identity · lost-data · a directory's name with a newline in it is written as two paths, as an absolute one is on main · `od $'nl\ndir'`
- low · `tools/native_trace/hook.c` · signal · lost-data · after a jump out of the hook's call a thread's opens under a descriptor from deeper frames are counted, not named · `aj`
- low · `tools/native_trace/hook.c` · identity · stops · a constructor that unmaps the program's own header page ends with 139, on main too · `munmap(__ehdr_start)`
- low · `tools/native_trace/hook.c` · signal · wrong-figure · a `daemon` that failed has said that its process leaves, and a kill after it reads as a clean exit · `dfail.c`
- low · `bga/producer.py` · unrun-mode · wrong-figure · an older capture extracted again is stamped `command_peaks: own`, and `bga compare` leaves out its note · `bga extract old.log`
- low · `tools/jobserver/client/wrappers/_common.sh` · unrun-mode · lost-data · with `--jobserver` and `--trace-opens` a ninja element whose sandbox has no `grep` loses its "never read" candidates · `ninja --help | grep -qi jobserver`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3043, UX-3291, UX-3294 design | 1 High, 1 Medium, 3 Lows; the High fixed | 106k | 22 | 12.9 m | $1.52 |
| breaker | opus-5-6 | high | UX-3291, UX-3294 code, three passes | 1 High, 6 Mediums; one accepted, the rest fixed | 410k | 32 | 12.1 m | $3.68 |
| breaker | opus-5-6 | high | UX-3043, UX-3291, UX-3294 joined with round 299 | no High or Medium, 1 Low | 164k | 48 | 14.3 m | $2.18 |
| breaker | opus-5-6 | high | UX-3292 design and prototype | 7 findings, no High; redesigned | 128k | 32 | 8.4 m | $1.78 |
| breaker | opus-5-6 | high | UX-3292 build | 1 Medium, 1 Low; the Medium fixed | 126k | 28 | 8.1 m | $1.50 |
| breaker | opus-5-6 | high | UX-3292 joined with round 298 and PR 532 | no High in the change, 1 Low | 203k | 45 | 13.8 m | $2.76 |
| verifier | sonnet-5-6 | high | UX-3043, UX-3291, UX-3294 | PASS on two, HOLD on one; all fixed | 136k | 40 | 15.6 m | $1.02 |
| session | opus-5-6 | unknown | UX-3043, UX-3291, UX-3292, UX-3294, UX-3100 | designed, built, measured on five glibcs and musl | 962k | 341 | 202 m | $23.20 |
