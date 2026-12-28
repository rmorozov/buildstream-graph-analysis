# Round 330 - every make inside the job pool

Run on 2026-12-26 on `claude/project-thread-p8nnb3`, base main `ea7eb28c5` (`UX-2042`). Ruslan raised `UX-1844` to High again and started this lane with three others.
One design carries all six rows; it was measured as a prototype and attacked before the code.

```text
closed        UX-1844, UX-3783, UX-1848, UX-2044, UX-3662, UX-3920 and UX-3921 (filed here)
filed         UX-3920 to UX-3925; UX-3926 to UX-3939 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What the readings said

- **Two causes made six rows.** A make's own flags can hide the pool from the makes below it, or make it read the pool twice. The pool has a name now that no make rewrites, and
  the gate takes the pool's word from a make that would read it a second time. On a pool of 4, where 6 to 10 ran, 4 run, by path and wrapped, on 4.2.1, 4.3 and 4.4.1.
- **The report blamed makes that had paid.** One that restarts itself on a remade makefile, and one that ran on borrowed tokens, were each named a pool escape.
- **A bound with no floor is half a guard.** With the fix taken out every make ran one job, and "4 at most" passed. The guard asks for two at least.
- **The one break of a build was found by an old test that the lane had not run**: its selection went by the files' names of modules, not by what drives the wrapper.

## Checks

- **Changed for the user:** with `--jobserver` and the gate, these makes run fewer jobs than before. A make whose pool is gone runs one job and says so.
- **`bga doctor --jobserver`** drops its three warnings about a write to make's flags: the gate holds such a make, and `off:ELEMENT`, their advice, would take it out of the pool.
- **Advisor**, asked for by Ruslan: merge, no must-fix. 18 plain commands of its own stayed at 4, `env -i` aside. Taken: `UX-3921` fixed here, which Codex asked for too, `UX-3922` to close without more grammar. The capture of a real project it asked for is below.
- **Not held:** a bare `-j`, by the owner's word; a make no gate loads in; `UX-3922`.
- **A real project**: freedesktop-sdk, below: no harm seen. No make there needs the fix, so it shows no gain.

## freedesktop-sdk

`real-project-capture.yml`, `fdsdk_ref=a5eb956a78f2a8f9e48d4c888f38e5456b2f5c8d`, `components/libxml2.bst`, `jobserver=auto`, 4 vCPU. Main is `e9256cf33`, the branch is `4f3c703ef`. Read from
`native-report.json` and its ledger on the runs' `captures/fdsdk/` refs:

```text
run           code     gate   exit   processes   escapes   leaks   alone rows   git-minimal / python3   first to the tokens
51929245489   main     off    0      129,610     2         0       -            539 s / 376 s           python3
51929247306   main     on     0      129,610     1         0       -            537 s / 385 s           python3
51986208117   branch   on     0      129,610     0         0       0            277 s / 481 s           git-minimal
51992599427   branch   on     0      129,610     0         0       0            421 s / 302 s           python3
```

- Main's escapes are "sandbox over the ceiling", 5 slots over 4 for an instant, no CPU priced. That two runs without one are the branch's doing is not shown.
- `git-minimal` and `python3` start in the same second, and the one that takes the pool's three tokens first keeps them for as long as both build. It went both ways on one code,
  so it is chance; the pool stayed at 3 tokens and a slot for each build.
- The walls are not compared: main ran on an EPYC 9V74, the branch on a 9V45.

## Breaker Lows

- low · `tools/jobserver/client/jsgate.c` · identity · over-pool · a script that puts its own pipe on both of a pair's numbers has it read as the pool: 5 jobs over 4, its bytes moved · `exec 7<>own; make -j8 under --jobserver-auth=7,7`
- low · `tools/jobserver_preflight.py` · unrun-mode · over-pool · a bare `-j` in the flags, uncapped by the owner's word, has no warning before the build any more: 6 jobs on a pool of 3 · `make MAKEFLAGS=-j`
- low · `tools/jobserver/client/jsgate.c` · unrun-mode · over-pool · more spellings hand make the auth twice, 10 jobs on a pool of 3, on main too · `make -j3 --eval="export MAKEFLAGS += $MAKEFLAGS"`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-1844 | the design and its prototype: 8 errors in the design, 25 attacks | 194k | 44 | 14.3 m | $2.59 |
| guard-auditor | haiku-5-5 | high | UX-1844 | 13 guards: one proxy, two with proxy cells; missing cases named | 143k | 25 | 6.6 m | $0.20 |
| breaker | opus-5-6 | high | UX-1844 | the code: no High, three Mediums, two Lows | 162k | 36 | 11 m | $1.97 |
| verifier | opus-5-6 | high | UX-1844 | held on a wrapped make below a pin that died with no BGA_POOL | 1367k | 46 | 75 m | $8.17 |
| breaker | opus-5-6 | high | UX-1844 | the fixes: no High, two Mediums (one a crash of make 4.4.1), three Lows | 88k | 17 | 6.2 m | $0.98 |
| breaker | opus-5-6 | high | UX-3921 | the joined head and the `alone` row: no High, two Mediums new, one older | 165k | 42 | 18.4 m | $2.05 |
| advisor | fable-5-2 | - | UX-1844 | merge, no must-fix; four proposals | 203k | 14 | 10.1 m | $3.00 |
| session | opus-5-6 | - | UX-1844 | one design for six rows: the pool by name, one read of it, and a report that names only what was not paid for | 956k | 245 | 251.8 m | $18.81 |
