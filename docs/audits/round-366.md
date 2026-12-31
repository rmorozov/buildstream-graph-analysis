# Round 366 - a stopped build, and a build that found elements in the cache

Run on 2026-12-30 and 31 on `claude/project-thread-sdbic5`, on top of round 362. Four reports of round 360's freedesktop-sdk builds said what
had not happened. The owner chose them as one of four lanes.

```text
closed        UX-4467, UX-4468, UX-4440 (Medium), UX-4469 (Low)
filed         UX-4560 (Medium by the group's rule): a pull that found nothing and took longer than the build is put behind the dependencies
              UX-4561 (Medium): an element also waits for what its built dependency needs to run, and no figure says so
raised        UX-4580 to Medium: its group has no other row above Low now
unused        UX-4562 to UX-4579
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

- **The critical path of a partly cached build could be longer than the build** (`UX-4468`): 1.216 times on `giants-mixed`. It ran from an element
  through one that the cache had to one that was built at the same time.
- **A stopped build was told as failures** (`UX-4469`): a Ctrl-C with two elements running gave two failed elements.
- **The last elements of a stopped or failed build lost their processes** to an element called by the folder of the build root (`UX-4467`).
- **A process killed after an `exec` counted once for each program** (`UX-4440`).

## What changed

- `bga/graph/waits.py` is new and says which edges a build waited on, by BuildStream's own rule. The path, the floors, the slack, the replay, the
  wait attribution, the Monte-Carlo runs, the structural figures and `bga whatif` all ask it.
- `build_outcome.cut_elements` is new: the elements whose task BuildStream says it stopped. `failed_elements` holds the others.
- A sandbox that nothing names is `unknown` in Plane 2.

```text
                     critical path over the time tasks ran      replay over the lower bound, never under 1
                                      before   after                                     before   after
giants-mixed                           1.216   0.713                                      0.814   1.032
the-rest                               0.968   0.847                                      1.110   1.110
giants-llvm                            1.000   1.000                                      0.874   1.000
above-libxml2, its pool build, giants-rust: the path the same, the replay within 0.011
```

## Checks

- **43 of 43 mutations red**, in the tasks' Outcomes.
- Five real builds of BuildStream 2.8.2 were stopped, by a SIGINT, a SIGTERM, a `kill -9`, a SIGINT after a real failure and
  `--on-error terminate`; the script is `docs/audits/data/round-366/stop_a_build.py`.
- A simulation of BuildStream's rule over 294,997 random graphs found no wait that is not one.
- The breaker found no High. Its two Mediums and one of its two Lows are fixed: `--drop-edge` lost a real saving, a stop was carried into the next
  build of the same log, and a runtime need behind pulls in turn was lost. The other is `UX-4560`, older than this round.
- The verifier found that what a compiler service would save had become impossible, "71.8 min -> 0 ms", because it was summed over the old path, and
  ten mutations that no test caught. All have a test now.
- A second attack, on those fixes alone, found one High and one Medium, both fixed: a fetch before a build was counted as time of the compiler, and
  `--drop-edge` lost a wait that the dropped edge had covered. Of 21,513 dropped edges 24 still differ from a run made without the edge, each by the edges of a pull
  that found nothing (`UX-4560`).
- The heaviest unbranched chain could be longer than the longest path; a test of the whole report found it.
- Joined with rounds 364, 365, 367 and 369. A stopped build whose shell had counted in a child of its own keeps both its name and its CPU:
  `long.bst`, 3 processes, 380,093 us, all in `forks_cpu_us`.
- Review 77 fell due here, at 2,325 closed rows: six statements in the guides said less than the code does, and are put right.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | the built change of all four | 0 High, 2 Medium, 2 Low | 185k | 41 | 13 m | $2.15 |
| verifier | sonnet-5-6 | high | the four task files | 2 passed, 2 held | 192k | 71 | 21 m | $1.85 |
| breaker | opus-5-6 | high | the fixes | 1 High, 1 Medium, 2 Low | 94k | 15 | 5.6 m | $0.95 |
| researcher | sonnet-5-6 | low | architecture review 77, reading half | seven findings, six fixed | 105k | 17 | 1.6 m | $0.46 |
| session | opus-5-6 | - | UX-4440, UX-4467 to UX-4469 | four rows closed, two filed | 871k | 201 | 94.3 m | $16.37 |
