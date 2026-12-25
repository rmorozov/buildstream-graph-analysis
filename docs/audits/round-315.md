# Round 315 - a rebuild takes a command's earlier output

Run on 2026-12-25 on `claude/project-thread-8gh4qu`, base main `d681a8ad5` with PR 540 in it. [Round 311](round-311.md) designed it; an advisor would have
measured the owner's project first, and the owner chose to build.

```text
closed        UX-3620 (`bga reuse`), UX-3621 (a capture and a comparison name what was reused)
filed         UX-3622; UX-3623..UX-3639 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

```text
freedesktop-sdk      before the update     built again     the update               outputs equal to a build without the tool
meson                1018 s                40 s            338 s, 45 of 64 taken    210 of 210 read
expat                1310 s                48 s            959 s, 36 of 69 taken    210 of 210 read
```

- `bga reuse -- bst build TARGET` takes a sandbox command's earlier output when its inputs are identical. It reads only; `--store` also stores.
- `bga compare` called both updates `IMPROVED`, by 67% and 27%. It now says which elements were reused and the least and the most the build could have taken.
- **The gate judges less of a build that reuses more**, and says what it cannot rule out: up to 156% and 118% here. Keep full builds for that question.

## The inputs, to run it again

A dispatch of `real-project-capture.yml` as in [round 303](round-303.md#the-inputs-to-run-it-again), list A, with the word `reuse` after the file in `target` and the
builds `before`, `repeat` and `after`: [meson](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51749838378),
[expat](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51749908347). Two dispatches of one branch cancel each other unless `gate` differs.

## Checks

- **Breaker**, three passes: the design, the built code, the fixes. The second found that `--store` failed 7 builds of 10 (gRPC's fork handler); the third
  that an estimated total names wrong directions, which ended the second design of it.
- **Breaker**, on the finished code (`af736ba9a`): an output made under `--wrapper-dir` or `--jobserver` answered a build without them. Such a build asks and stores
  nothing now; the umask and the runner itself are in the key; a rerun that cannot replace an entry says so. The pass on these fixes found no High; the way a build is traced
  went into the key too.
- **Verifier**: held both rows, on guards that could not fail and two false sentences.
- **Mutations**: 119, all red.
- **Codex**, five passes, the last without a find: a crashed rerun that kept the old entry, a warning on the wrong scale, runs reused in part inside the noise band,
  lookups read as the machine's speed, a class band that
  fell back to the 1% rule, a CI comment without the warning, and an efficiency gate that failed while it said that it was not applied; all fixed.
- **Joined with PR 540's gate**: 1,800 random pairs whose changed elements came from the cache; the gate failed 1 of 555 without an effect, 7 where all was built.
- **Filed**: `UX-3622`, a new element that was reused is read as built in no time.
- **Not measured**: the owner's project, a cache shared by more than two machines, and what a year of review builds would save.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3620 | attacked the design before it was built | 163k | 32 | 21.5 m | $2.10 |
| breaker | opus-5-6 | high | UX-3620, UX-3621 | the built code: eleven finds, two of them failed builds | 207k | 60 | 20.1 m | $2.82 |
| verifier | sonnet-5-6 | high | UX-3620, UX-3621 | HOLD on both, answered | 219k | 66 | 25.8 m | $2.09 |
| breaker | opus-5-6 | high | UX-3620, UX-3621 | the fixes: five High, answered | 169k | 40 | 11.4 m | $2.28 |
| breaker | opus-5-6 | high | UX-3620 | the finished code: one High, three Medium, answered | 161k | 42 | 15.2 m | unread |
| breaker | opus-5-6 | high | UX-3620 | those fixes: one Medium, answered | 221k | 17 | 10.6 m | unread |
| session | opus-5-6 | unknown | UX-3620, UX-3621 | built, corrected, measured, closed | 1267k | 353 | 222.6 m | $28.10 |
