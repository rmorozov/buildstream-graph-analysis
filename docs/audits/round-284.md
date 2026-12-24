# Round 284 - bga's own output answers what stalled an outsider

Run on 2026-12-24 on `claude/project-thread-odkxjm`, base main `b52d00810`. An outsider walk on example 06 stalled ten times,
seven of them on bga's own output; Ruslan asked to file and fix them. No agent skill is built. These ten are UX-3220 to UX-3229.

```text
closed        UX-3220 (analyze leads with the restructuring), UX-3221 (correlate prints the command that prices it),
              UX-3222 (whatif and correlate agree on never-read edges), UX-3223 (measure-again pairs with a full run),
              UX-3224 (a refused compare names the run that pairs), UX-3225 (help states the trace defaults),
              UX-3226 (a `notparallel` saving is an upper bound), UX-3227 (a drop that saves nothing names what unlocks it),
              UX-3228 (the report does not deny the CPU accounting it uses), UX-3229 (an element and an edge priced together)
filed         none
left          seen, not filed: the page and `_step` in findings.py join a command's arguments on spaces, so an argument with a space pastes wrong;
              `At this run's N builders` starts from another baseline than `Together` in 2 of 2,695 random cases;
              a stored run-context with a wrong-typed field other than the ones guarded stops `compare` with exit 2;
              `--fresh-cache` under a tmpfs TMPDIR can fill it
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`analyze`'s measure-again step is `bga snapshot --fresh-cache`, with the flags the full run recorded, and it says "the same way"
only when the capture recorded them. A `compare` refused for a pair names the stored run that pairs with it, and the printed
command runs. On `macro_micro`, `analyze` leads with the restructuring, not with `core.bst` at 12.1 s:

```text
Next:
  18 never-read build edges between elements on the critical path are worth 24.1 s: as runtime edges, 43.2 s becomes 19.1 s.
    bga correlate tests/fixtures/macro_micro/run
```

`correlate` prints the `whatif` command that shows the same 19.1 s, and `whatif` prints a `Together:` line when fixes and edges
are both selected. `correlate`'s restructuring replay now waits on runtime closures as `whatif`'s does, so its figures can change
on a graph with runtime dependencies: on the 1,202-element synthetic run, a replay of 353.2 s that fell to 351.1 s
is now one of 357.6 s that falls to 351.5 s.

## Checks

The two sonnet verifiers held six of the ten rows; each hold is fixed in its row's task file:

- UX-3220: an unknown first saving was read as 0, and two groups of edges counted only the largest.
- UX-3222: with a runtime dependency the two commands started from different baselines, so one change had two savings; a pair
  another dependency still needs was dropped from the replay.
- UX-3223: the step dropped `-o arch x86`, `--builders 8` and `--jobserver`, and a full stderr's `ENOSPC` could replace the build's exit code.
- UX-3224: a refusal advised a `compare` that said NOT COMPARABLE, and a malformed `graph.json` exited 2; the re-check found a dropped `--fresh-cache`.
- UX-3227: a drop that ends later was read as saving nothing, and `holds the finish` was not measured.
- UX-3228: a declared CPU budget was called inferred.

The re-check of the joined head held three more, all fixed: a runtime dependency was waited on at its missed pull and not at its
build (11.0 s less where the replay gives 1.0 s), `analyze`'s sentence called 18 edges the path's own when 7 of them join
neighbours on it, and one guard still expected the older sentence.

A blind Haiku verifier passed all five of its rows and ran no mutation. Its sonnet counterpart on the same five found the two
holds it missed.

The 44 unit files whose names mention round, ledger, closed, backlog, register or run_ledger: 4201 passed, 4 skipped
(`python3 -m pytest -q -n 2` over those files). `dev_close_task.py --check`: 0 problems over 2125 backlog rows.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| walker | sonnet-5-6 | unknown | outsider walk, examples/06: found UX-3220..UX-3229 | 2 matches and 1 partial of 3 planted faults, build 43.7% faster, 10 stalls | 90k | 24 | 463.7 m | $0.54 |
| architect | opus-5-6 | unknown | UX-3220..UX-3229 shapes | ten Decisions, four premises corrected | 203k | 34 | 10.3 m | $1.86 |
| implementer | sonnet-5-6 | unknown | UX-3220, 3223, 3224, 3225, 3228 | five rows, three held and fixed; a one-minute sweep over 887 random run stores found two breaks its targeted tests missed | 2294k | 211 | 160.6 m | $11.18 |
| implementer | sonnet-5-6 | unknown | UX-3221, 3222, 3226, 3227, 3229 | five rows, two held and fixed; correlate's replay waited on build edges alone, found by a sweep over random graphs | 1856k | 186 | 177.4 m | $10.05 |
| verifier | haiku-5-5 | unknown | UX-3221, 3222, 3226, 3227, 3229 (blind) | passed all five; ran no mutation and missed both holds the sonnet verifier found | 50k | 20 | 65.6 m | $0.02 |
| verifier | sonnet-5-6 | unknown | UX-3220, 3223, 3224, 3225, 3228 | holds on 3220, 3224, 3228, then one on the re-check, all fixed; a real BuildStream sequence | 542k | 78 | 156.9 m | $3.00 |
| verifier | sonnet-5-6 | unknown | UX-3221, 3222, 3226, 3227, 3229 | holds on 3222 and 3227, then three on the re-check of the joined head, all fixed | 629k | 80 | 203.4 m | $3.42 |
| session | opus-5-5 | unknown | UX-3220..UX-3229 | filed, briefed, joined and closed; the figures cover the whole session since 2026-12-19 | 2121k | 451 | 6667.6 m | $36.41 |
