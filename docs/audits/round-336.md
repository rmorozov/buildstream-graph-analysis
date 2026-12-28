# Round 336 - what slowed the host

Run on 2026-12-26 on `claude/project-thread-8l7bhg`, base main `13addcc87`. Ruslan chose the batch; this lane took what a build lost to its host and
the detailed report that `analyze` named and did not use.

```text
closed        UX-1680, 3744
filed         UX-3980, from one red of CI on this PR; UX-3981 to UX-3999 unused
review        72, due on the join with main (26 rows closed, bound 25)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user sees

- **`bga analyze RUN` on a published capture prints the detailed findings without `--plane2`**, where the report beside it is this run's. Elsewhere it says why it is not.
  `--no-plane2` declines it, as before. `bga view` does the same.
- A host that waits for its disk, or loses CPU time to another virtual machine, is told so, with the share and what to do.
- Five more host tracks in the timeline: cores stolen, cores idle on a disk, the busiest disk, bytes read and written.

## Checks

- **Whose report**: 40 published freedesktop-sdk captures against each other's reports. Own used 15 of 40, each other one with its reason; foreign used 0 of 1,560.
- **A planted write** of 1,048,576,000 bytes: the kernel counted 1,048,748,032 and so did the series.
- **Mutations**: 36 red, in the two task files.
- **The whole suite** runs in CI. The gate here ran 10,950 tests of it; eight failed on documents and tables that the new fields had not reached, all repaired.
- **Codex** on PR 574: one P1, an element that the report names and does not time passed as covered; and one P2 on the join, two
  junctions' elements of one last name read as one build. Both repaired with their guards.
- **Joined with PR 573** (round 334): the 15 captures that use their own report print the same with and without `--plane2`.
- **Not shown**: stolen time on a real host that loses it, and disk figures of a freedesktop-sdk capture, whose job does not pass `--host-samples`.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · failed-write · hangs · the last host sample waits up to 2 s when the reader of a full pipe has stopped · `--host-samples FIFO`
- low · `bga/plane2.py` · failed-write · message · a wrong-typed block in a report that is this run's ends analyze with exit 2 · `"memory": "x"`
- low · `bga/host_loss.py` · failed-write · message · a string in a new host column ends analyze with exit 2 · `"cpu_stolen_cores": "x"`
- low · `bga/utilisation/envelope.py` · scale · message · a build of 2 to 3 s has one rate and so no envelope, as before this round · `sleep 2.7`
- low · `bga/plane2.py` · identity · message · an element that starts no process and builds for over 5 s refuses the run's own report, 2.5 s being the longest seen · `buildsystem-autotools.bst at 6.0 s`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | - | UX-3744 | on the design: 12 attacks, five broke it and changed it | 50k | 8 | 19.1 m | $0.48 |
| breaker | opus-5-6 | - | UX-3744 | on the built code: one High, another commit's report was used; one Medium, a last sliver of a sample moved the verdict; both repaired | 96k | 20 | 33 m | $1.07 |
| breaker | opus-5-6 | - | UX-1680 | on the repairs: no High; a long build's bound was too wide and the page dropped the reason, both repaired | 88k | 15 | 3.2 m | $0.86 |
| breaker | opus-5-6 | - | UX-1680 | on the join with PR 573: no High; the page blamed a log that was never kept, and swap in memory was called disk traffic, both repaired; two Mediums of round 334 sent to its lane | 153k | 30 | 36.9 m | $1.55 |
| verifier | sonnet-5-6 | - | UX-3744 | both rows held: no test showed that the findings reach a report, and swapping got the wrong advice; repaired | 100k | 28 | 44.2 m | $0.66 |
| session | opus-5-6 | - | UX-1680,UX-3744 | two rows closed | 481k | 110 | 38.5 m | $9.15 |
