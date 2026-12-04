# UX-1565: the escape reader holds every finished process until the log ends

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1542` | **Found by:** Codex on #365 at `6e801915f`, 2026-12-04 ([thread](https://github.com/rmorozov/buildstream-graph-analysis/pull/365#discussion_r4793468558)) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_escape_reader_folds_finished_subtrees.py`

## Motivation

`read_jobserver_escapes` (`tools/native_trace/pool_escapes.py`, the `Fold` around `:234`) keeps every process's
dictionary, command and parent link until the whole log is read. An END only marks a node ended; nothing releases a
finished subtree, even when nothing in it escaped. Codex measured a synthetic trace of 200,000 finished children under
one inherited auth: the reader returned `{}` and added 208,140 KiB to peak RSS. Report assembly calls this reader on
every jobserver capture, so a long build pays a process-count peak the streaming analysis had removed.

## Decomposition

surfaces: `pool_escapes.Fold` (`start`, `end`, `escapes`), `read_jobserver_escapes`
guards: none yet; the Acceptance Test names one
gap: no test bounds the reader's peak memory by live processes rather than all processes
track: judgement (when a finished subtree can be folded to its escape summary)

## Required Fix

A subtree whose root and descendants have all ended is reduced to what `escapes()` needs (its escape rows, or
nothing) and released. Peak memory follows the live process count, not the run's.

## Out of Scope

The saving bound (`UX-1566`); the argv framing (`UX-1554`).

## Acceptance Test

200,000 finished children under one inherited auth: the reader's peak RSS growth stays under a fixed bound (figure set
on the first run and pasted), and 10x the children moves it under 2x. Mutation: keep finished nodes (red).

## Outcome (round 189, 2026-12-04) — 🟢 Done

**Premise:** held — the reader's peak RSS grew with every finished process; the verifier's hold on `bf8343552`
(a live process pinned every finished one, a stale-pid END made a false root) held too.

### The gap, measured

The guard's `READER` (N finished `cc` children under `5,5@9:100`; `flat` under the root, `live make` under a make
that ENDs last, `pinned` beside a child with no END), own subprocess; peak `sys.getallocatedblocks()` over
`read_jobserver_escapes`, sampled every 1,000th END. `6ff6dabb3` by peak RSS: 26,880 KiB at 20,000, 313,892 at
200,000. `bf8343552` (`git archive` to scratch), and the verifier's reproducers:

```text
blocks at 20,000 / 200,000   flat 20,122 / 20,987   live make 84,206 / 803,308   pinned 82,204 / 802,537
40,000 tools beside an unended child (samu): 59.4 s, frozen 0.42 s
stale-pid END (bash, 300 recipes, then make -C sub -j4): a false escape row; make -j8's 607 descendants read 602
```

### After

```text
blocks at 20,000 / 200,000   flat 22,111 / 22,111   live make 22,132 / 22,133   pinned 22,129 / 22,128
one int kept per finished child (mutant)        flat 39,837 / 220,113   (bound 50,000 and 2x)
read 200,000 (flat): 5.75 6.16 5.92 s, bf8343552 3.71 3.76 s; Fold alone 3.75 s, bf8343552 2.00 s
40,000 tools beside an unended child: 0.77 s (frozen 0.43), 10,000: 0.19 s; depth 600: 0.011 s
stale-pid END: one row, make -j8, 607 descendants (the frozen classifier's)
flush twin: 0 diffs; log 6,007 STARTs/569 escapes, STARTs-first 6,242/576, exec after children 5,850/534, 6,100/550
streaming twin (SLACK, log order, 300 trees): 11 trees / 15 of 1,113 rows differ; exec after children 17 / 20 of 1,088
$ python3 -m pytest -n 4 -q <the 7 pool-escape files>                          248 passed in 129.84s
```

Each sandbox pushes births, deaths, execs and checks on a heap swept `slack` (1 s, the reader's) behind its newest
line; a `Fold` with none sweeps at `escapes`, the whole log known, which the twin holds to the frozen classifier.
Live counters: a non-driver's slot (`1` alive with no driver under it, else its children's), a driver cover count
up to the first ancestor it changes, and per non-foreign ancestor a jobs and a leaves `_Level` whose peak is
committed per instant (frozen's ENDs before STARTs). A process the log has not decided (no END, no descendant's
END known; a childless one's leafhood until its END) is a `_Mark` segment per ancestor level, settled alive (+1 to
its segment and the later ones, a suffix add) or dead. An unended process is checked at its subtree's last END:
dead, or (log open) pending while an unended child may still END. A dead complete subtree goes into its parent's
`_Stats`; an escape is held to `escapes`; a released parent is a 10-field ghost, by pid, for a late child (UX-1620's
stale END) or its own late END (CPU to the nearest unreleased ancestor). An exec into a driver after its START was
swept moves its children's slots into its ancestors' jobs.

### Mutations verified red and reverted (17)

| # | mutation | reddened |
|---|---|---|
| D1 | keep finished nodes (`_KEPT.append(proc)` at release) | memory, all 3 shapes, 3,388,020 blocks — 3 failed |
| D2 | one int kept per finished child (`_Stats.own`) | memory, all 3 shapes, 220,133 blocks — 3 failed |
| D3 | `SLACK = 0.0` | lines logged 0.0, 0.5, 0.9 s late — 3 failed |
| D4 | `box.dirty` never cleared (every commit walks all) | 40,000 tools beside an unended child, timeout 300 s — 1 failed |
| D5 | no ghost kept | the stale-pid END's late sub-make — 1 failed |
| D6 | `_exec` returns at once | an exec into a driver past the slack — 1 failed |
| D7 | a pending job settles dead at its END | jobs running past the slack (first of 3, `-x`) — 1 failed |
| D8 | a leaf settles dead at its END | leaves running past the slack — 1 failed |
| D9 | a pending shell settles dead at its check | dash shells that never END — 1 failed |
| D10 | `_covering` always False | random trees, 3 arms (`-x` off) — 3 failed |
| A1' | `_DRIVERS = _MAKES \| {"ninja"}` (UX-1556's) | njb, samu real, the named-driver folds — 3 failed |
| A2' | `_slot` covered reads 0 (UX-1556's shell uncounted) | the beside fold — 1 failed |
| B3' | `_NO_CLIENT` without `samu` (UX-1549's) | the meson canary — 1 failed |
| D11 | ghosts uncapped | memory, `parents`, 1,238,760 blocks — 1 failed |
| D12 | no sandbox retired (`range(0)`) | memory, `sandboxes`, 10,799,546 blocks — 1 failed |
| D13 | a retired root keeps its self-reference | memory, `sandboxes`, 114,509 blocks (gc-timed) — 1 failed |
| D14 | an exec's ghost not looked up (Codex, PR 371) | a released shell's exec: 4 descendants, CPU None — 1 failed |

Breaker on `953e2d438`: a shell per child held 1,836,067 blocks at 200,000, a sandbox per child 10,599,925. Ghosts
are now a 4,096 LRU per sandbox; an idle sandbox is read to its end and dropped, rows kept: `parents` 69,720 / 69,719
blocks at 20,000 / 200,000, `sandboxes` 13,984 / 13,989 (bound 100,000; D2 is why blocks, not peak RSS).

### Deviation from the Required Fix

The twin fixes one frozen bug: `_gaps` opened a negative gap when a driver started after the process's END (an
orphan), lowering the peak; the twin patches it, the streaming counters never had it. The frozen twin feeds no reused
pid in STARTs-first order (an END then binds to the successor, END < START) and no auth change in an exec after
children (approximation 2, declared). Streaming approximations, declared: a process with no END whose children all
ended reads dead until a child, an exec or its END comes (its slot in the gap is lost); one beside a
driver with no END counts from its first child or END; a line logged past `SLACK` is swept out of order. The 40,000
clause is 2 s and 8x for 4x, not 1 s: 0.77 s here, and CI clocks move 2x. The read is 1.6x `bf8343552`'s.
Declared too: a late child of a parent released over 4,096 ghosts before is a root; a line of a sandbox after it was
retired (1,024 idle lines, all ENDed; 65,536 with an unended process) starts that sandbox afresh.
