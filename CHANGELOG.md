# Changelog

What changed between the `bga` you installed and the one you have now.

A release here records a **contract state**, not a date: the
thirty-five published contracts and the command surface as they stood, plus what
moved since the last row. The procedure is
[`docs/contributing/release-guide.md`](docs/contributing/release-guide.md)
and the argument is
[Direction 10](docs/design/directions.md).

Two things a reader should know before using the numbers:

- **The package version is provenance, not compatibility.** It says
  which build wrote an artifact. What decides whether your parser still
  works is the *contract* version — `analyze/v2` — and those move
  independently. A release that bumps the package while every contract
  stays put has broken nothing you pin.
- **Pre-1.0, `breaking` and `extending` both move MINOR**, so the row
  records which it was. The number cannot say it while the major is
  pinned at 0.
- **A row below the newest is frozen.** Its state block carries a
  `digest` of the contracts and commands it recorded, so editing a
  shipped release's state reddens the guard rather than passing
  silently (`UX-550`). The newest row carries none: it is the one the
  tree itself answers for, and when the tree moves past it the answer
  is a new row, not an edit to that one. Between cuts that new row is
  **Unreleased**: no version, the tree's state, and the kind the next
  cut would be (`UX-1078`).

The `commit` column this table used to carry is gone, for the reason
`UX-332` dropped it from the review log: the one hash it held,
`fac9618`, is a real object in the author's clone and **not an
ancestor of `origin/main`**, so it identified a commit on one machine
and nowhere else. A release row also cannot honestly carry its own
commit's hash, because the hash covers the row. The tag is the
identity (`git tag v0.3.0`), and the closed-row marker is what the
derivation actually reads.

| release | date | closed rows | kind |
|---|---|---|---|
| [0.12.0](#0120--a-new-report-page-and-a-critical-path-that-is-the-one-the-build-waited-for-2027-01-01) | 2027-01-01 | 2380 | extending |
| [0.11.0](#0110--a-review-is-judged-by-the-cpu-time-of-what-it-built-2026-12-30) | 2026-12-30 | 2275 | extending |
| [0.10.0](#0100--a-gate-that-judges-like-by-like-and-what-each-release-costs-to-build-2026-12-29) | 2026-12-29 | 2251 | extending |
| [0.9.0](#090--what-a-change-rebuilds-and-which-rebuilds-were-for-nothing-2026-12-25) | 2026-12-25 | 2017 | extending |
| [0.8.0](#080--buildstreams-own-builders-under-the-jobserver-2026-12-16) | 2026-12-16 | 1622 | extending |
| [0.7.2](#072--junctioned-targets-keep-their-project-2026-12-15) | 2026-12-15 | 1615 | patch |
| [0.7.1](#071--the-311-floor-green-again-and-the-jobserver-batch-2026-12-14) | 2026-12-14 | 1610 | patch |
| [0.7.0](#070--a-jobserver-ready-for-a-pilot-and-recc-and-dtlto-read-2026-12-07) | 2026-12-07 | 1567 | breaking |
| [0.6.3](#063--a-stale-analysis-says-so-and-ubuntu-2604-2026-11-27) | 2026-11-27 | 1333 | patch |
| [0.6.2](#062--python-311-again-2026-11-05) | 2026-11-05 | 1313 | patch |
| [0.6.1](#061--a-wheel-that-needs-no-compiler-2026-11-03) | 2026-11-03 | 1311 | patch |
| [0.6.0](#060--findings-that-say-what-to-do-and-a-pool-that-fits-its-cgroup-2026-10-07) | 2026-10-07 | 1280 | breaking |
| [0.5.0](#050--the-tool-prices-its-own-cost-and-the-jobserver-2026-09-29) | 2026-09-29 | 1083 | extending |
| [0.4.1](#041--the-tool-says-what-it-assumes-2026-09-12) | 2026-09-12 | 813 | patch |
| [0.4.0](#040--a-capture-you-can-carry-2026-09-03) | 2026-09-03 | 537 | breaking |
| [0.3.0](#030--every-document-says-what-shape-it-is-2026-08-27) | 2026-08-27 | 332 | breaking |
| [0.2.0](#020--the-build-that-says-what-it-is-2026-08-24) | 2026-08-24 | 243 | initial |

Every row is tagged, and every tag names the commit that set its
version and is reachable from `main`:

```text
v0.2.0  3ebe7e1b5    v0.3.0  bc1593557    v0.4.0  679b9cf87    v0.4.1  8f238642
```

`tests/unit/test_a_release_records_a_contract_state.py` reads them, so
step 8 of the release guide cannot go unexecuted again.

Round 84 recorded `0.2.0` as "never a version anywhere in the tree" and
round 86 first "corrected" that to *a lineage `main` cannot reach*.
Both are wrong: `pyproject.toml` enters this history at `4ace856`
(2026-08-13) and `0.2.0` is an ordinary release. The wrong correction
was read off a shallow clone — `UX-633`, and `UX-637` for the cause.

## 0.12.0 — a new report page, and a critical path that is the one the build waited for (2027-01-01)

0.11.0 plus the 105 rows closed since. Two things a team will notice: `bga view` is a new page, and a figure of an old capture can change, because `bga` now follows what a build waited for more closely.
Each point below has its detail and its rows further down.

- **A new report page.** `bga view` opens on how long the build took, what limited it and what to fix first, with the length left after each fix. The rest is questions with this run's answer in a sentence.
  A recipe has a page of its own, with a slider for each kind of work, and so have all the builds of a project.
- **The critical path is the one the build waited for.** It no longer runs through what a cached element was made from, and it does go through what a dependency needs to run.
- **CPU time that was in no figure is counted**: a threaded linker's, `ld.lld` among them, and that of a shell's own forks, which was most of the 20% to 29% that `configure`-heavy elements lacked.
- **A stopped build is called stopped**, and the elements that it cut short are told neither as failures nor as cached.
- **The comment on a review names the program behind the added CPU time**, and no longer an element that only queued for a CPU: 0 of 47 normal reviews name one, before 10.
- **Advice on builders and the job pool** reads the time measured beside fewer neighbours, and on 8 to 15 cores proposes the pool where two or more builders keep the machine full.

**Contract delta:** no contract bumped or added, and no command or flag removed. One flag (`whatif --left`), which makes the row `extending`. `analyze/v7`, `plane2/v4` and `whatif/v1` gain optional keys.

**Upgrade note:** captures and bundles taken by 0.11.0 are read as before. Their figures can differ, and a script or a gate that reads `bga` should know of these:

- **The critical path, the floors, the slack and the savings.** On a build that took elements from the cache the path is shorter, in one case from 121.6% of the build's task time to 71.3%. Where
  dependencies need others to run it is 2% to 5% longer, in 3 of 10 real captures. Analyse an old build again before you set it beside a new one: `bga analyze` always does, and `bga view` with `--reanalyse`.
- **CPU times of new captures** are higher for an element that links with lld or runs a large `configure`. A review is judged without the added part, so the update fails no review.
- **The recommended builders** can be lower than before, such as "lower to 3" for "keep 4".
- **Text.** A saving is said as "up to", a long duration as `1 h 24 min`, a stopped element is in `cut_elements` and no longer in `failed_elements`, and a sandbox without a name is `unknown`.
- **A run of a stopped build that 0.11.0 took** keeps its count of cached elements, with the stopped ones in it. `bga extract` on its log writes it anew.
- **The pilot kit.** Copy `bga-pilot.sh` and `bga-pilot.yml` again together with `PILOT_BGA_COMMIT`. A class of builds under 30 s is called not ready to enforce.

**Carried findings.** Review 79 (closed-row marker 2376) put 26 statements of the documents right and filed one function that nothing calls (`UX-4681`). Walk seed 15 read the new pages on 18 real builds:
every figure that has a command beside it is that command's. It found two wrong statements about builds that did not finish, both fixed (`UX-4682`, `UX-4683`). Open are: on a build of seconds, or on a machine that was busy before, the first screen can say that the cores had too much
work and that one stood idle, of the same time (`UX-4684`); a recipe's page does not say what its card says is wrong (`UX-4685`); and eight words and looks of the page (`UX-4686`).
**Known limits:** where an element asked a remote cache in vain and that took longer than its build, the critical path can come out too long (`UX-4560`); a program linked by `mold` is in no CPU figure (`UX-4400`).
The proposal of a job pool on 8 cores was read on three changes of one project; what it saves on an x86 host with 16 cores is still to be read (`UX-1280`).

```text state
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 churn/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 cutoff/v1 host-samples/v1 host/v1 host/v2 interface-churn/v1 junction-cost/v1 moves/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 refusal/v1 release-trend/v1 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace churn compare correlate cross-check cutoff diagnostics doctor extract floors gen-synthetic graph graph-from-show interface-churn jobserver junction-cost log-to-chrome moves native-to-chrome pilot-results rebuild-set release-notes release-trend replay reuse run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
flags: --version analyze/--allow-partial-cold analyze/--capacity analyze/--cold analyze/--diagnostics analyze/--explain analyze/--format analyze/--full-path analyze/--full-sources analyze/--heuristic analyze/--history-dir analyze/--log-file analyze/--no-plane2 analyze/--output analyze/--plane2 analyze/--quiet analyze/--reader analyze/--replay analyze/--verbose blast/--format blast/--no-cost blast/--output blast/--project blast/--target bundle/--anonymize bundle/--export bundle/--key-fingerprint bundle/--load bundle/--no-plane2 bundle/--output bundle/--resolve cache-trend/--format cache-trend/--output capture/run/--bst-patch capture/run/--jobserver-auth-override capture/run/--lto-cap capture/run/--wrapper-dir capture/run/--wrapper-dir-mode churn/--diff churn/--format churn/--option churn/--output churn/--run churn/--since churn/--target compare/--allow-cross-host compare/--allow-mismatch compare/--band-from-class compare/--band-k compare/--baseline-plane2 compare/--baseline-run compare/--blend compare/--bundles compare/--candidate-plane2 compare/--capacity compare/--discount-shift compare/--elements-from-class compare/--fail-on-efficiency-regression compare/--fail-on-inefficient-additions compare/--fail-on-low-confidence compare/--fail-on-regression compare/--format compare/--log-file compare/--max-addition-stretch compare/--max-efficiency-drop compare/--min-efficiency compare/--native-report compare/--output compare/--quiet compare/--reanalyse compare/--regression-threshold compare/--require-efficiency-signal compare/--verbose correlate/--cache-logs correlate/--capacity correlate/--explain correlate/--format correlate/--full-path correlate/--full-sources correlate/--log-file correlate/--output correlate/--quiet correlate/--verbose cutoff/--format cutoff/--output diagnostics/--capacity diagnostics/--explain diagnostics/--format diagnostics/--full-path diagnostics/--full-sources diagnostics/--log-file diagnostics/--output diagnostics/--quiet diagnostics/--verbose floors/--allow-partial-cold floors/--capacity floors/--cold floors/--explain floors/--format floors/--full-path floors/--full-sources floors/--history-dir floors/--log-file floors/--output floors/--quiet floors/--verbose graph/--by-kind graph/--capacity graph/--explain graph/--format graph/--full-path graph/--full-sources graph/--log-file graph/--output graph/--quiet graph/--verbose interface-churn/--format interface-churn/--output interface-churn/--release-tags jobserver/doctor/--helper junction-cost/--format junction-cost/--output moves/--by moves/--cost moves/--floor moves/--format moves/--full-builds moves/--interface-rate moves/--option moves/--output moves/--pair moves/--run moves/--since moves/--target release-trend/--bundles release-trend/--format release-trend/--output release-trend/--type replay/--capacity replay/--explain replay/--format replay/--full-path replay/--full-sources replay/--heuristic replay/--log-file replay/--output replay/--quiet replay/--replay replay/--verbose sweep/--calibration-dir sweep/--capacity sweep/--format sweep/--log-file sweep/--max-capacity sweep/--min-capacity sweep/--output sweep/--plane2 sweep/--quiet sweep/--resource sweep/--step sweep/--verbose utilisation/--capacity utilisation/--explain utilisation/--format utilisation/--full-path utilisation/--full-sources utilisation/--log-file utilisation/--output utilisation/--quiet utilisation/--verbose variant-cost/--format variant-cost/--output whatif/--drop-edge whatif/--element whatif/--format whatif/--interface-duration whatif/--interface-rate whatif/--interface-runtime-dep whatif/--left whatif/--output whatif/--split
```

### In detail

- **The critical path no longer runs through what a cached element was made from** (`UX-4468`). A build that finds an element in the cache does not wait for what that element was made from, and `bga` counted it as
  a wait. On a build of six large elements the path was 121.6% of the time tasks ran, and is 71.3%. The path, the floors, the slack and the "fixing it saves" figures of a partly cached build can change;
  a build with nothing cached reads as before, but for what a remote compiler would save: another chain than the critical path can now be what is left.
- **A stopped build is called stopped** (`UX-4469`): the elements that a Ctrl-C or `--on-error terminate` cut short are no longer told as failures to look into. `build_outcome` names them in `cut_elements`,
  and `failed_elements` holds only what failed by itself. A log extracted before still counts them as failed.
- **The last elements of a stopped or failed build keep their processes** (`UX-4467`), where all elements share one `build-root`. A sandbox that nothing names is `unknown` in the Plane 2 report, no longer
  the name of a folder.
- **A process killed after an `exec` is one process** (`UX-4440`), no longer one for each program it ran.
- **A dependency that a static program may have read is no longer called never read** (`UX-4344`). Without the spine nobody sees what such a program opens. Where 0.25 s of an element's CPU, or 5% and over 50 ms, is in no record, its unread
  dependencies are under `declared_vs_used.skipped` with the figure. A static program that uses less than that is still missed (`UX-4580`).
- **`bga pilot-results` calls a class of builds under 30 s not ready to enforce** (`UX-4342`): there a second that comes and goes fails the total or the efficiency gate. No verdict changes.
- **Nine messages say what is so** (`UX-4343`). Where both gates fail, `bga compare` exits 5 as before and names both. The pilot kit comments NOT JUDGED on the first build of a class, says which gate decided, and writes `band`
  in `verdicts.tsv` where the total failed and the elements did not.
- **The cache line of a build of hundreds of targets names three and counts the rest** (`UX-4465`), and **a build system's probe folders are no source subtrees** (`UX-4466`): their CPU is counted as outside the tree.
- **`bga view` opens on the build itself** (`UX-4483`): how long it took, what limited it, and a picture of its critical path, its elements building and its busy cores over time (`UX-4482`).
  Findings are rows that open (`UX-4484`), so the page of a build of 131 elements lands at 3,748 px where it was 8,083. The diagnosis sentence is shorter, in the terminal too.
- **`bga view` is a new page** (`UX-4486` to `UX-4499`, `UX-4620` to `UX-4635`, `UX-4650` to `UX-4660`): six questions, each a card of rows, a row being a smaller question with this
  run's answer in one sentence and the figures under it. The header holds a search over elements, questions and programs, who to show first for, and one menu for the rest.
  - The first screen lists the fixes with the length left after each, why each is slow, and boxes to choose among them. A dependency worth more than any fix is asked first.
  - The time, the machine and the graph are each told once, with their findings under the question they answer; the builders are read off a drawn sweep.
  - An element opens in the table, under its row: what is wrong with it, where its time went, what it needs and what needs it, and what a change to it rebuilds.
  - "How much of this can I believe?" is one list, and every figure and table of the run is in another.
  - From an hour up a duration reads `1 h 24 min`, where it read `83.6 min`, on the page and in the text of a finding.
- **A trial in `bga view` answers for the build on screen** (`UX-4653`); with an older build of the store open it answered for the newest.
- **`bga view` sets a build beside the others** (`UX-4661`): which elements took longer, whether its length is usual, and what was rebuilt to the same output (`UX-4662`).
- **All builds of a project have a page** (`UX-4663`), `many.html` beside the report: how long builds take on each kind of machine, how many machines a day needs, and what a year of changes cost.
- **`underutilized_intervals` and `overcommitted_intervals` hold stretches, not samples** (`UX-4487`): a build overcommitted for 92% of its time listed 40 samples of two seconds,
  all from its first 12 minutes. It has four rows now. The keys are the same; `swap-observed` still counts samples, and now all of them.
  `utilization_envelope` says how many there were before the cap, in two optional keys: `underutilized_stretches` and `overcommitted_stretches`.
- **`analyze/v7` says what ran when** (`UX-4481`): `build_over_time`, an optional key with elements building and cores busy in 240 equal steps, and the start of each build on the critical path.
- **The comment says which program used the added CPU time** (`UX-4381`): "in `libcamera.bst` `cc1plus` +883.9s (244 runs, usually 244)".
- **The comment lists only what the pair shows** (`UX-4380`). Elements that the baseline had only not built are no longer called added or moved by the change, and a build
  judged by its Plane 2 report is no longer told that it has none.
- **An element that only queued for a CPU is not named as slower** (`UX-4301`): 0 of 47 normal reviews name one, before 10. One that waited or lost its `-j` still is.
- **An element that used to take under 2 s is judged** (`UX-4280`) once it takes longer, with its usual time counted as 2 s.
- **The CPU of a threaded linker is counted** (`UX-4321`). `ld.lld`, and any program with threads whose main thread leaves by `_exit`, was in no CPU figure. Its time is now in `cpu_us` and in its
  program's row: 12 short links lack 4% to 5% of the kernel's count where they lacked all of it. So `cpu_us` of an element that links with lld grows in a new capture; `cpu_time.per_element` gains
  `left_cpu_us`, the part that came so, and, where the count of the kernel needed one, `kernel_by_reading`. A review beside builds of an older `bga` is judged without the part, so the update fails no review. `mold`, which links in a forked child, is still missed (`UX-4400`).
- **The page and the timeline are written for a project whose elements share one `build-root`** (`UX-4461`), as freedesktop-sdk's do: `bga view --export` and `bga timeline` ended with "no Plane 1
  'bst-builder' B event found". Each process is drawn under its element, and `cpu_time.per_element_series` of a new report is keyed by element there, where it was by folder (`UX-4462`).
- **The time with fewer builders is no longer the sum of crowded builds** (`UX-1405`). `bga analyze --plane2` and `bga sweep --plane2` replayed a build with 4 builders at 1 builder with the times measured
  beside three others, which came out 45% to 131% too long on four real pairs. They now take off the time each element's processes waited for a core, and come within 10%. The `Builders:` line, the curve under the recommendation on the page and the recommended count can change: "keep 4" can become "lower to 3" or "to 2", which took the same time where it was measured. No field or flag changes.
- **The report on a job pool says when the pool was empty** (`UX-4522`). With as many builders as slots it opens with none to lend; a build of 3.1 h ran so for 84% of its time and nothing said it.
  Three optional keys in `analyze/v7`: `jobserver.pool_empty_share`, `jobserver.pool_opened_with` and `jobserver.pool_opening_bound`. An element that waited for a slot and never got one has the verdict `waited, got none` (`UX-4521`), where it was
  `offered, not drawn`, which is now only one that never asked.
- **An element that shares its cache key with another is no longer dropped from a capture** (`UX-4420`), when both build in the same second.
- **The CPU of a shell's own forks is counted** (`UX-4463`). A `configure` script runs each `$( )` in a copy of its shell, whose time was in no figure: most of the 20% to 29% that elements like bison and
  man-db lacked. It is now in `cpu_us`, in the shell's row and in the configure phase, with the part in `forks_cpu_us`. So `cpu_us` of such an element grows in a new capture; a review is judged without the part, so no
  verdict moves. A program that such a fork started is configure work, not build work (`UX-4540`): the configure share of a small autotools build reads 74% where it read 26%.
- **An element that ran or queued for a core all along is not called waiting** (`UX-4464`), in `bga analyze` and `bga correlate`. In a build of 389 elements 6 were, bison among them. `cores_busy` and `cpu_us` of
  `element_join`, and the cores that the advice on builders calls busy, are by the kernel's count where that is more than the element's processes said: 3.72 of 4 on that build, where it was 3.52.
  So the advice can change for an old capture too.
- **`bga whatif --left KIND=SHARE`** (`UX-4664`): an element, or every one, with less of one kind of work, such as link-time optimization, rather than none at all.
  The run is replayed at its own builders, in the order it started its elements. An optional key of `whatif/v1`, `left`, holds the answer.
- **A recipe has a page of its own in `bga view`** (`UX-4665`): when it ran, where its CPU went, a slider for each kind of work, any dependency to try without, and all recipes on one map.
  The box that priced a dependency under the critical path is gone; the page asks for any one.
- **A build waits for what its dependencies need to run** (`UX-4561`), and `bga` now counts it where the dependency was built too. In 3 of 10 real captures the critical path is 2% to 5% longer than it was told,
  and the time it did not explain is less by as much. The path, the floors, the slack and the savings of an old capture can change. An unread dependency that holds the path back so is named with what it saves.
- **What a fix of an element saves is one figure on the page** (`UX-4670`). Where the builders set the length, an element's card and its recipe's page read the critical path, and could say "saves nothing now" of the first fix on the first screen.
  The column of the critical path that said "Fixing it saves" says "Fixing it shortens the path by".
- **What a fix saves is said as the most it can save** (`UX-4493`), in `bga analyze` and `bga correlate` as on the page: "fixing it saves up to 5.9 min". The figures are the same.
- **A stopped build has no cached element that it did not have** (`UX-4683`). BuildStream counts an element that a stop ended as skipped, and `bga` read that as cached: "2 already cached" with an empty cache.
  A run extracted before keeps its counts; `bga extract` on its log writes them anew, with the stopped elements under a key of their own, `queue_summary.build.cut`.
- **The critical path of a build that did not reach its target is its work, not idle time** (`UX-4682`), and `bga snapshot` no longer says of such a build that it could not run.
- **On 8 to 15 cores `bga analyze` proposes `--jobserver auto`** (`UX-4525`) where its replay asks for two builders or more and the critical path's `max-jobs` fills the cores. It proposed `off`, and three real changes on 8 took
  6% and 5% less time with the pool, and 1% more. On 4 cores, and for one wide element alone, it stays `off`. Only the text report says it.

### What landed

<!-- generated: UX-252 2275→2380 -->
105 scenarios closed (closed-row markers 2275 → 2380).

**contracts**

- [UX-4462](docs/backlog/scenarios/UX-4462-the-cpu-curves-are-named-by-folder.md) — [`cpu_time.per_element_series` names folders, not elements, where a project shares its build root](docs/backlog/scenarios/UX-4462-the-cpu-curves-are-named-by-folder.md)
- [UX-4680](docs/backlog/scenarios/UX-4680-cut-release-0-12-0-extending.md) — [cut release 0.12.0, extending](docs/backlog/scenarios/UX-4680-cut-release-0-12-0-extending.md)

**analysis**

- [UX-1405](docs/backlog/scenarios/UX-1405-the-builders-replay-says-its-durations-were-contended.md) — [the builders replay says when its durations were measured contended](docs/backlog/scenarios/UX-1405-the-builders-replay-says-its-durations-were-contended.md)
- [UX-4344](docs/backlog/scenarios/UX-4344-a-dependency-whose-static-program-ran-is-called-never-read.md) — [a dependency whose static program ran is called never read](docs/backlog/scenarios/UX-4344-a-dependency-whose-static-program-ran-is-called-never-read.md)
- [UX-4464](docs/backlog/scenarios/UX-4464-an-element-that-queued-for-a-core-is-called-waiting.md) — [an element that ran or queued for a core all along is called "waiting, not computing"](docs/backlog/scenarios/UX-4464-an-element-that-queued-for-a-core-is-called-waiting.md)
- [UX-4465](docs/backlog/scenarios/UX-4465-the-cache-line-names-every-element-that-was-asked-for.md) — [`bga analyze` prints one line of 11,451 characters when hundreds of elements were asked for](docs/backlog/scenarios/UX-4465-the-cache-line-names-every-element-that-was-asked-for.md)
- [UX-4468](docs/backlog/scenarios/UX-4468-the-chain-runs-through-elements-the-cache-had.md) — [the critical path runs through cached elements and is longer than the build](docs/backlog/scenarios/UX-4468-the-chain-runs-through-elements-the-cache-had.md)
- [UX-4469](docs/backlog/scenarios/UX-4469-a-build-that-was-stopped-is-told-as-four-failures.md) — [a build stopped by Ctrl-C is reported as one whose elements failed](docs/backlog/scenarios/UX-4469-a-build-that-was-stopped-is-told-as-four-failures.md)
- [UX-4493](docs/backlog/scenarios/UX-4493-the-findings-say-a-ceiling-as-a-saving.md) — [the findings say what a fix saves, and it is a ceiling](docs/backlog/scenarios/UX-4493-the-findings-say-a-ceiling-as-a-saving.md)
- [UX-4521](docs/backlog/scenarios/UX-4521-an-element-that-waited-and-got-no-slot-is-called-offered-not-drawn.md) — [an element that waited minutes for a slot and got none is called "offered, not drawn"](docs/backlog/scenarios/UX-4521-an-element-that-waited-and-got-no-slot-is-called-offered-not-drawn.md)
- [UX-4522](docs/backlog/scenarios/UX-4522-nothing-says-that-the-pool-was-empty.md) — [nothing says that the pool had no slot to lend for most of the build](docs/backlog/scenarios/UX-4522-nothing-says-that-the-pool-was-empty.md)
- [UX-4525](docs/backlog/scenarios/UX-4525-the-advice-turns-the-pool-off-on-8-cores-where-it-saves-time.md) — [the advice turns the pool off on 8 cores, where it saves time](docs/backlog/scenarios/UX-4525-the-advice-turns-the-pool-off-on-8-cores-where-it-saves-time.md)
- [UX-4540](docs/backlog/scenarios/UX-4540-what-a-shells-fork-started-is-counted-as-build-work.md) — [a program that a shell's fork started is counted as build work, not as configure](docs/backlog/scenarios/UX-4540-what-a-shells-fork-started-is-counted-as-build-work.md)
- [UX-4561](docs/backlog/scenarios/UX-4561-what-a-dependency-needs-to-run-is-waited-for-and-not-said.md) — [an element also waits for what its dependency needs to run, and no figure says so](docs/backlog/scenarios/UX-4561-what-a-dependency-needs-to-run-is-waited-for-and-not-said.md)
- [UX-4664](docs/backlog/scenarios/UX-4664-a-trial-can-only-make-an-element-instant.md) — [a trial can only make an element instant](docs/backlog/scenarios/UX-4664-a-trial-can-only-make-an-element-instant.md)
- [UX-4671](docs/backlog/scenarios/UX-4671-a-wait-is-counted-once-for-each-way-to-it.md) — [a wait is counted once for each way to it](docs/backlog/scenarios/UX-4671-a-wait-is-counted-once-for-each-way-to-it.md)
- [UX-4682](docs/backlog/scenarios/UX-4682-the-path-of-a-build-that-did-not-reach-its-target-is-called-idle.md) — [the path of a build that did not reach its target is called idle](docs/backlog/scenarios/UX-4682-the-path-of-a-build-that-did-not-reach-its-target-is-called-idle.md)

**capture**

- [UX-2282](docs/backlog/scenarios/UX-2282-blast-radius-is-checked-against-what-real-bst-rebuilds-after-one-touched-element.md) — [blast radius is checked against what real bst rebuilds after one touched element](docs/backlog/scenarios/UX-2282-blast-radius-is-checked-against-what-real-bst-rebuilds-after-one-touched-element.md)
- [UX-3727](docs/backlog/scenarios/UX-3727-the-labs-meter-is-stuck-in-the-kernel-for-every-attempt.md) — [the lab's meter is stuck in the kernel for every attempt of a test on CI, and nothing says on what](docs/backlog/scenarios/UX-3727-the-labs-meter-is-stuck-in-the-kernel-for-every-attempt.md)
- [UX-4321](docs/backlog/scenarios/UX-4321-a-threaded-linkers-cpu-is-in-no-figure.md) — [the CPU of a threaded linker that leaves by _exit is in no figure](docs/backlog/scenarios/UX-4321-a-threaded-linkers-cpu-is-in-no-figure.md)
- [UX-4420](docs/backlog/scenarios/UX-4420-one-of-two-elements-with-one-key-is-lost-from-the-run.md) — [one of two elements with one cache key is lost from the run](docs/backlog/scenarios/UX-4420-one-of-two-elements-with-one-key-is-lost-from-the-run.md)
- [UX-4440](docs/backlog/scenarios/UX-4440-a-process-killed-after-an-exec-is-counted-once-an-image.md) — [a process killed after an exec is counted once for each program it ran](docs/backlog/scenarios/UX-4440-a-process-killed-after-an-exec-is-counted-once-an-image.md)
- [UX-4445](docs/backlog/scenarios/UX-4445-the-fold-asks-an-empty-table-of-readings-for-each-line.md) — [the fold asks an empty table of readings for each process, and is over its budget on Python 3.11](docs/backlog/scenarios/UX-4445-the-fold-asks-an-empty-table-of-readings-for-each-line.md)
- [UX-4460](docs/backlog/scenarios/UX-4460-no-build-of-a-whole-project-has-been-read.md) — [no build above 131 elements has been read, and most element kinds of a real project never were](docs/backlog/scenarios/UX-4460-no-build-of-a-whole-project-has-been-read.md)
- [UX-4463](docs/backlog/scenarios/UX-4463-a-configure-scripts-own-forks-are-in-no-programs-row.md) — [a quarter of a configure-heavy element's CPU is in no program's row](docs/backlog/scenarios/UX-4463-a-configure-scripts-own-forks-are-in-no-programs-row.md)
- [UX-4466](docs/backlog/scenarios/UX-4466-mesons-scratch-folders-are-called-source-subtrees.md) — [meson's probe folders are reported as the source subtrees of an element](docs/backlog/scenarios/UX-4466-mesons-scratch-folders-are-called-source-subtrees.md)
- [UX-4467](docs/backlog/scenarios/UX-4467-the-last-minutes-of-a-stopped-build-have-no-element.md) — [the elements built in the last minutes of a stopped build are named by their folder](docs/backlog/scenarios/UX-4467-the-last-minutes-of-a-stopped-build-have-no-element.md)
- [UX-4520](docs/backlog/scenarios/UX-4520-the-job-pool-has-no-control-that-costs-nothing.md) — [what the job pool saves on a small host is not known, and nothing free was built beside it](docs/backlog/scenarios/UX-4520-the-job-pool-has-no-control-that-costs-nothing.md)
- [UX-4524](docs/backlog/scenarios/UX-4524-what-the-pool-saves-on-real-builds-with-eight-cores-is-unread.md) — [what the job pool saves on real builds with eight cores is unread](docs/backlog/scenarios/UX-4524-what-the-pool-saves-on-real-builds-with-eight-cores-is-unread.md)
- [UX-4683](docs/backlog/scenarios/UX-4683-an-element-that-a-stop-cut-short-is-counted-as-cached.md) — [an element that a stop cut short is counted as cached](docs/backlog/scenarios/UX-4683-an-element-that-a-stop-cut-short-is-counted-as-cached.md)

**viewer**

- [UX-4461](docs/backlog/scenarios/UX-4461-a-shared-build-root-leaves-the-page-unwritten.md) — [`bga view --export` writes no page for a project whose elements share one build root](docs/backlog/scenarios/UX-4461-a-shared-build-root-leaves-the-page-unwritten.md)
- [UX-4480](docs/backlog/scenarios/UX-4480-an-exhibit-sparkline-is-stretched.md) — [a curve that fills its column has oval dots and an uneven line](docs/backlog/scenarios/UX-4480-an-exhibit-sparkline-is-stretched.md)
- [UX-4481](docs/backlog/scenarios/UX-4481-nothing-publishes-the-build-over-time.md) — [`analyze/v7` says how long everything took and never when](docs/backlog/scenarios/UX-4481-nothing-publishes-the-build-over-time.md)
- [UX-4482](docs/backlog/scenarios/UX-4482-the-page-never-draws-the-build-over-time.md) — [no drawing shows what ran when, or whether the machine was full then](docs/backlog/scenarios/UX-4482-the-page-never-draws-the-build-over-time.md)
- [UX-4483](docs/backlog/scenarios/UX-4483-the-first-screen-never-says-how-long-the-build-took.md) — [the first screen never says how long the build took](docs/backlog/scenarios/UX-4483-the-first-screen-never-says-how-long-the-build-took.md)
- [UX-4484](docs/backlog/scenarios/UX-4484-seventeen-open-cards-hide-the-finding-that-matters.md) — [seventeen open finding cards hide the ones that matter](docs/backlog/scenarios/UX-4484-seventeen-open-cards-hide-the-finding-that-matters.md)
- [UX-4485](docs/backlog/scenarios/UX-4485-the-rail-is-a-stack-of-boxes.md) — [the rail is a stack of boxes with its tools above its map](docs/backlog/scenarios/UX-4485-the-rail-is-a-stack-of-boxes.md)
- [UX-4486](docs/backlog/scenarios/UX-4486-an-element-card-is-a-page-of-its-own.md) — [twenty-four element cards are a third of the open page](docs/backlog/scenarios/UX-4486-an-element-card-is-a-page-of-its-own.md)
- [UX-4487](docs/backlog/scenarios/UX-4487-forty-samples-stand-for-a-whole-build.md) — [the overcommitted windows of a whole build are its first twelve minutes](docs/backlog/scenarios/UX-4487-forty-samples-stand-for-a-whole-build.md)
- [UX-4488](docs/backlog/scenarios/UX-4488-a-section-lists-its-figures-and-never-answers.md) — [twenty-two sections open with figures and no answer](docs/backlog/scenarios/UX-4488-a-section-lists-its-figures-and-never-answers.md)
- [UX-4489](docs/backlog/scenarios/UX-4489-the-rail-maps-table-cells.md) — [the rail lists "Building" eight times](docs/backlog/scenarios/UX-4489-the-rail-maps-table-cells.md)
- [UX-4490](docs/backlog/scenarios/UX-4490-the-page-says-the-same-thing-in-several-places.md) — [the page lists the same fixes and figures in several places](docs/backlog/scenarios/UX-4490-the-page-says-the-same-thing-in-several-places.md)
- [UX-4491](docs/backlog/scenarios/UX-4491-a-table-opens-on-forty-rows.md) — [a table opens on forty rows and its numbers are not drawn](docs/backlog/scenarios/UX-4491-a-table-opens-on-forty-rows.md)
- [UX-4492](docs/backlog/scenarios/UX-4492-every-section-head-is-a-row-of-boxes.md) — [every section head is a row of boxes](docs/backlog/scenarios/UX-4492-every-section-head-is-a-row-of-boxes.md)
- [UX-4494](docs/backlog/scenarios/UX-4494-the-fixes-and-the-next-steps-are-two-lists-of-the-same-elements.md) — [the fixes and the next steps are two lists of the same elements](docs/backlog/scenarios/UX-4494-the-fixes-and-the-next-steps-are-two-lists-of-the-same-elements.md)
- [UX-4495](docs/backlog/scenarios/UX-4495-a-chapter-is-a-stack-of-headings.md) — [a chapter is a stack of headings](docs/backlog/scenarios/UX-4495-a-chapter-is-a-stack-of-headings.md)
- [UX-4496](docs/backlog/scenarios/UX-4496-three-drawings-show-little.md) — [three drawings show little](docs/backlog/scenarios/UX-4496-three-drawings-show-little.md)
- [UX-4497](docs/backlog/scenarios/UX-4497-a-still-open-finding-stands-a-word-a-line.md) — [a still-open finding stands a word a line](docs/backlog/scenarios/UX-4497-a-still-open-finding-stands-a-word-a-line.md)
- [UX-4498](docs/backlog/scenarios/UX-4498-a-tables-tools-stand-over-each-other.md) — [a table's tools stand over each other](docs/backlog/scenarios/UX-4498-a-tables-tools-stand-over-each-other.md)
- [UX-4499](docs/backlog/scenarios/UX-4499-the-rail-marks-the-wrong-section-at-the-foot.md) — [the rail marks the wrong section at the foot of the page](docs/backlog/scenarios/UX-4499-the-rail-marks-the-wrong-section-at-the-foot.md)
- [UX-4620](docs/backlog/scenarios/UX-4620-each-element-stands-twice.md) — [each element stands twice, in a table and in a list of cards](docs/backlog/scenarios/UX-4620-each-element-stands-twice.md)
- [UX-4621](docs/backlog/scenarios/UX-4621-a-card-starts-with-figures.md) — [a card starts with figures and not with what is wrong](docs/backlog/scenarios/UX-4621-a-card-starts-with-figures.md)
- [UX-4622](docs/backlog/scenarios/UX-4622-a-chapter-asks-one-question-in-several-rows.md) — [a chapter asks one question in several rows](docs/backlog/scenarios/UX-4622-a-chapter-asks-one-question-in-several-rows.md)
- [UX-4623](docs/backlog/scenarios/UX-4623-the-foot-and-the-path-say-little.md) — [the page's foot and its critical path say little](docs/backlog/scenarios/UX-4623-the-foot-and-the-path-say-little.md)
- [UX-4624](docs/backlog/scenarios/UX-4624-the-fixes-stand-twice-and-the-larger-one-last.md) — [the fixes stand twice, and the larger one comes last](docs/backlog/scenarios/UX-4624-the-fixes-stand-twice-and-the-larger-one-last.md)
- [UX-4625](docs/backlog/scenarios/UX-4625-twenty-six-findings-read-as-one-list.md) — [twenty-six findings read as one list](docs/backlog/scenarios/UX-4625-twenty-six-findings-read-as-one-list.md)
- [UX-4626](docs/backlog/scenarios/UX-4626-the-time-chapter-opens-on-one-colour.md) — [the time chapter opens on a bar of one colour](docs/backlog/scenarios/UX-4626-the-time-chapter-opens-on-one-colour.md)
- [UX-4627](docs/backlog/scenarios/UX-4627-the-element-table-ranks-by-time-and-not-by-what-a-fix-saves.md) — [the element table ranks by time, not by what a fix saves](docs/backlog/scenarios/UX-4627-the-element-table-ranks-by-time-and-not-by-what-a-fix-saves.md)
- [UX-4628](docs/backlog/scenarios/UX-4628-what-if-i-change-this-gives-a-command-and-no-answer.md) — ["what if I change this" gives a command and no answer](docs/backlog/scenarios/UX-4628-what-if-i-change-this-gives-a-command-and-no-answer.md)
- [UX-4629](docs/backlog/scenarios/UX-4629-the-machine-chapter-asks-yes-or-no-and-says-neither.md) — [the machine's chapter asks yes or no and says neither](docs/backlog/scenarios/UX-4629-the-machine-chapter-asks-yes-or-no-and-says-neither.md)
- [UX-4630](docs/backlog/scenarios/UX-4630-the-plan-names-what-to-fix-and-not-why-it-is-slow.md) — [the plan names what to fix and not why it is slow](docs/backlog/scenarios/UX-4630-the-plan-names-what-to-fix-and-not-why-it-is-slow.md)
- [UX-4631](docs/backlog/scenarios/UX-4631-the-cpu-is-one-line-and-a-table-of-thousands.md) — [the CPU is one line and a table of thousands](docs/backlog/scenarios/UX-4631-the-cpu-is-one-line-and-a-table-of-thousands.md)
- [UX-4632](docs/backlog/scenarios/UX-4632-an-opened-element-lists-figures-before-it-says-anything.md) — [an opened element lists figures before it says anything](docs/backlog/scenarios/UX-4632-an-opened-element-lists-figures-before-it-says-anything.md)
- [UX-4633](docs/backlog/scenarios/UX-4633-findings-stand-away-from-the-question-they-answer.md) — [findings stand away from the question they answer](docs/backlog/scenarios/UX-4633-findings-stand-away-from-the-question-they-answer.md)
- [UX-4634](docs/backlog/scenarios/UX-4634-the-graph-is-seven-figures-and-two-counts-of-its-depth.md) — [the graph is seven figures, and two counts of its depth](docs/backlog/scenarios/UX-4634-the-graph-is-seven-figures-and-two-counts-of-its-depth.md)
- [UX-4635](docs/backlog/scenarios/UX-4635-whether-to-believe-the-report-is-four-blocks-in-three-chapters.md) — [whether to believe the report is four blocks in three chapters](docs/backlog/scenarios/UX-4635-whether-to-believe-the-report-is-four-blocks-in-three-chapters.md)
- [UX-4650](docs/backlog/scenarios/UX-4650-the-page-is-written-in-files-that-are-not-its-parts.md) — [the page is written in files that are not its parts](docs/backlog/scenarios/UX-4650-the-page-is-written-in-files-that-are-not-its-parts.md)
- [UX-4651](docs/backlog/scenarios/UX-4651-every-row-of-the-page-is-built-by-hand.md) — [every row of the page is built by hand](docs/backlog/scenarios/UX-4651-every-row-of-the-page-is-built-by-hand.md)
- [UX-4652](docs/backlog/scenarios/UX-4652-the-page-has-the-look-of-a-tool-for-its-authors.md) — [the page has the look of a tool for its authors](docs/backlog/scenarios/UX-4652-the-page-has-the-look-of-a-tool-for-its-authors.md)
- [UX-4653](docs/backlog/scenarios/UX-4653-a-trial-answers-for-another-build.md) — [a trial answers for another build than the one on screen](docs/backlog/scenarios/UX-4653-a-trial-answers-for-another-build.md)
- [UX-4654](docs/backlog/scenarios/UX-4654-the-side-of-the-page-is-a-second-page.md) — [the side of the page is a second page](docs/backlog/scenarios/UX-4654-the-side-of-the-page-is-a-second-page.md)
- [UX-4655](docs/backlog/scenarios/UX-4655-the-first-screen-answers-in-the-tool-s-words.md) — [the first screen answers in the tool's words](docs/backlog/scenarios/UX-4655-the-first-screen-answers-in-the-tool-s-words.md)
- [UX-4656](docs/backlog/scenarios/UX-4656-what-if-i-change-it-is-asked-in-three-boxes.md) — [what if I change it is asked in three boxes, away from the elements](docs/backlog/scenarios/UX-4656-what-if-i-change-it-is-asked-in-three-boxes.md)
- [UX-4657](docs/backlog/scenarios/UX-4657-an-opened-element-hides-what-it-is-tied-to.md) — [an opened element hides what it is tied to and never says what became of it](docs/backlog/scenarios/UX-4657-an-opened-element-hides-what-it-is-tied-to.md)
- [UX-4658](docs/backlog/scenarios/UX-4658-where-the-time-went-is-four-drawings-of-one-number.md) — [where the time went is told four times, and what was found stands apart from it](docs/backlog/scenarios/UX-4658-where-the-time-went-is-four-drawings-of-one-number.md)
- [UX-4659](docs/backlog/scenarios/UX-4659-how-many-builders-is-asked-of-five-blocks.md) — [how many builders to set is asked of five blocks](docs/backlog/scenarios/UX-4659-how-many-builders-is-asked-of-five-blocks.md)
- [UX-4660](docs/backlog/scenarios/UX-4660-a-figure-is-found-in-one-of-ten-boxes.md) — [a figure is found in one of ten boxes, and the timeline opens on an essay](docs/backlog/scenarios/UX-4660-a-figure-is-found-in-one-of-ten-boxes.md)
- [UX-4661](docs/backlog/scenarios/UX-4661-the-builds-beside-this-one-are-two-pictures-and-a-table.md) — [the builds beside this one are two pictures and a table](docs/backlog/scenarios/UX-4661-the-builds-beside-this-one-are-two-pictures-and-a-table.md)
- [UX-4662](docs/backlog/scenarios/UX-4662-a-build-that-made-nothing-new-does-not-say-so.md) — [a build that made nothing new does not say so](docs/backlog/scenarios/UX-4662-a-build-that-made-nothing-new-does-not-say-so.md)
- [UX-4663](docs/backlog/scenarios/UX-4663-no-page-speaks-for-all-the-builds.md) — [no page speaks for all the builds](docs/backlog/scenarios/UX-4663-no-page-speaks-for-all-the-builds.md)
- [UX-4665](docs/backlog/scenarios/UX-4665-a-recipe-has-no-page-of-its-own.md) — [a recipe has no page of its own](docs/backlog/scenarios/UX-4665-a-recipe-has-no-page-of-its-own.md)
- [UX-4670](docs/backlog/scenarios/UX-4670-the-page-has-two-savings-for-one-fix.md) — [the page has two savings for one fix](docs/backlog/scenarios/UX-4670-the-page-has-two-savings-for-one-fix.md)
- [UX-4673](docs/backlog/scenarios/UX-4673-a-saved-page-analyses-the-build-twice.md) — [a saved page analyses the build twice](docs/backlog/scenarios/UX-4673-a-saved-page-analyses-the-build-twice.md)

**guards**

- [UX-3748](docs/backlog/scenarios/UX-3748-the-native-log-reader-has-no-generated-input.md) — [the native trace log's reader is never given generated input](docs/backlog/scenarios/UX-3748-the-native-log-reader-has-no-generated-input.md)
- [UX-4280](docs/backlog/scenarios/UX-4280-an-element-that-took-under-2-s-is-never-judged-or-named.md) — [an element that used to take under 2 s is neither judged nor named, however long it takes now](docs/backlog/scenarios/UX-4280-an-element-that-took-under-2-s-is-never-judged-or-named.md)
- [UX-4301](docs/backlog/scenarios/UX-4301-the-clock-names-elements-that-only-queued-for-a-cpu.md) — [the clock names an element as much slower that only queued for a CPU](docs/backlog/scenarios/UX-4301-the-clock-names-elements-that-only-queued-for-a-cpu.md)
- [UX-4342](docs/backlog/scenarios/UX-4342-a-class-of-builds-of-seconds-is-called-ready-to-enforce.md) — [a class whose builds take seconds is called ready to enforce, and fails with nothing slowed](docs/backlog/scenarios/UX-4342-a-class-of-builds-of-seconds-is-called-ready-to-enforce.md)
- [UX-4343](docs/backlog/scenarios/UX-4343-small-wrong-words-from-the-0-11-0-walk.md) — [messages that say the wrong thing, from the 0.11.0 walk](docs/backlog/scenarios/UX-4343-small-wrong-words-from-the-0-11-0-walk.md)
- [UX-4380](docs/backlog/scenarios/UX-4380-the-comment-says-what-the-pair-does-not-show.md) — [the comment says that the change moved elements the baseline had only not built, and that a captured build has no capture](docs/backlog/scenarios/UX-4380-the-comment-says-what-the-pair-does-not-show.md)
- [UX-4381](docs/backlog/scenarios/UX-4381-a-slower-element-does-not-say-which-program.md) — [the comment names the element that used more CPU time and not the program that used it](docs/backlog/scenarios/UX-4381-a-slower-element-does-not-say-which-program.md)
- [UX-4421](docs/backlog/scenarios/UX-4421-the-dead-servers-port-is-given-to-a-live-one.md) — [the port of a test's dead server is given to its live one](docs/backlog/scenarios/UX-4421-the-dead-servers-port-is-given-to-a-live-one.md)
- [UX-4443](docs/backlog/scenarios/UX-4443-the-interpreters-table-of-names-grew-inside-the-reports-budget.md) — [the interpreter's own table of names can double inside the report's memory budget](docs/backlog/scenarios/UX-4443-the-interpreters-table-of-names-grew-inside-the-reports-budget.md)
- [UX-4444](docs/backlog/scenarios/UX-4444-the-waiting-recc-test-watches-the-whole-worker.md) — [the test of a hung cache server waits on what else its worker does](docs/backlog/scenarios/UX-4444-the-waiting-recc-test-watches-the-whole-worker.md)
- [UX-4446](docs/backlog/scenarios/UX-4446-a-terminals-reader-can-read-before-the-last-line.md) — [a test reads a terminal once, and can read before the last line has crossed it](docs/backlog/scenarios/UX-4446-a-terminals-reader-can-read-before-the-last-line.md)
- [UX-4523](docs/backlog/scenarios/UX-4523-a-lab-test-counts-a-refused-tries-programs.md) — [a lab test counts the programs of a try that was refused](docs/backlog/scenarios/UX-4523-a-lab-test-counts-a-refused-tries-programs.md)
- [UX-4600](docs/backlog/scenarios/UX-4600-the-hooks-wait-bound-reads-the-disk.md) — [the hook's wait bound reads the disk](docs/backlog/scenarios/UX-4600-the-hooks-wait-bound-reads-the-disk.md)
- [UX-4601](docs/backlog/scenarios/UX-4601-the-relays-deadline-bound-reads-the-runner.md) — [the relay's deadline bound reads the runner](docs/backlog/scenarios/UX-4601-the-relays-deadline-bound-reads-the-runner.md)
- [UX-4602](docs/backlog/scenarios/UX-4602-the-layout-saving-times-its-two-states-apart.md) — [the layout saving times its two states apart](docs/backlog/scenarios/UX-4602-the-layout-saving-times-its-two-states-apart.md)
- [UX-4603](docs/backlog/scenarios/UX-4603-a-cut-install-fails-its-next-tries-on-its-own-lock.md) — [a cut install fails its next tries on its own lock](docs/backlog/scenarios/UX-4603-a-cut-install-fails-its-next-tries-on-its-own-lock.md)
- [UX-4604](docs/backlog/scenarios/UX-4604-the-suites-clean-up-keeps-every-number-it-takes.md) — [the suite's clean-up keeps every number it takes](docs/backlog/scenarios/UX-4604-the-suites-clean-up-keeps-every-number-it-takes.md)
- [UX-4640](docs/backlog/scenarios/UX-4640-the-fast-group-passes-half-its-bound-a-third-time.md) — [the small tier passes half its bound a third time](docs/backlog/scenarios/UX-4640-the-fast-group-passes-half-its-bound-a-third-time.md)
- [UX-4641](docs/backlog/scenarios/UX-4641-a-new-test-file-is-in-the-small-tier-whatever-it-costs.md) — [a new test file is in the small tier whatever it costs](docs/backlog/scenarios/UX-4641-a-new-test-file-is-in-the-small-tier-whatever-it-costs.md)
- [UX-4642](docs/backlog/scenarios/UX-4642-a-stalled-disk-ends-a-lab-test-before-it-starts.md) — [a stalled disk ends a lab test before it starts](docs/backlog/scenarios/UX-4642-a-stalled-disk-ends-a-lab-test-before-it-starts.md)
- [UX-4643](docs/backlog/scenarios/UX-4643-the-shims-ack-takes-a-number-another-thread-holds.md) — [the shim's ack takes a file number another thread holds](docs/backlog/scenarios/UX-4643-the-shims-ack-takes-a-number-another-thread-holds.md)
- [UX-4672](docs/backlog/scenarios/UX-4672-the-daily-timing-run-skips-the-labs-cgroup-cells.md) — [the daily timing run skips the lab's cgroup cells](docs/backlog/scenarios/UX-4672-the-daily-timing-run-skips-the-labs-cgroup-cells.md)

<!-- /generated -->

## 0.11.0 — a review is judged by the CPU time of what it built (2026-12-30)

0.10.0 plus the 24 rows closed since. This is the version to pilot: its gate can be enforced on reviews. Each point below has its detail and its rows further down.

- **A gate for reviews.** Reviews build different elements, so their total time says little. `bga compare --elements-from-class` puts each element beside its own times in earlier builds of
  the class, with the machine's speed taken out, and `--fail-on-regression` fails the build when they together used over 1.10 times the CPU time that this predicts. On three series
  of real freedesktop-sdk reviews, 0 of 60 that nobody had slowed fail (6 by the clock), and all 9 slowed by 50% or more do.
- **CPU time decides, the clock names.** An element that waits, or that lost its `-j`, uses no more CPU time. The comment names it by the clock, in 8 of 8 such reviews, and no review fails for it.
- **The pilot kit judges by elements**, and `bga pilot-results` reads the files that the kit keeps: how many builds were judged, how many would have failed the job, the overhead, and whether
  a class has the history to enforce. Ten kept builds are enough, and those that 0.10.0 kept count.
- **How far to believe a CPU time.** The report says for each element how much CPU its capture missed: about 2% on freedesktop-sdk, 96% or more for a Go build or a threaded `ld.lld`.
- **Fewer false words.** The efficiency gate no longer fails a build for building less, a build over the band is not called "within" it, and `bga correlate` tells an element that computes on one core
  from one that waits.

**Contract delta:** no contract bumped or added, and no command or flag removed. One command (`pilot-results`) and one flag (`compare --elements-from-class`), which makes the row
`extending`. `compare/v2` gains `element_history`, and `plane2/v4` two fields of `cpu_time.per_element`.

**Upgrade note:** captures and bundles taken by 0.10.0 are read as before. If a script or a gate reads `bga`, check these:

- **The pilot kit.** Copy `bga-pilot.sh` and `bga-pilot.yml` again together with `PILOT_BGA_COMMIT`; the new script needs this version. `report` now judges by elements, the fixed 1% rule is gone,
  and `verdicts.tsv` says `elements`, `band` or `none`. `PILOT_ELEMENT_WINDOW` (15) is new.
- **Your own review gate.** `--band-from-class` alone still judges the total. Add `--elements-from-class` on a class whose builds build different elements; `--baseline-run` is refused beside it.
- **Enforcing.** Start report-only, and enforce once 10 builds of the class are kept; nights also need 4 of them on the same kind of machine. [The figures and what the gate does not see](docs/guides/pilot.md#from-report-only-to-gating).
- **Exit codes.** `--fail-on-efficiency-regression` judges only two runs that built the same elements, so it can exit `0` where it exited `5`.
- **Text.** `bga correlate` and `bga analyze` say "computes serially" of an element with 0.8 to 1.25 cores busy, where they said "waiting, not computing".

**Carried findings.** Review 75 (closed-row marker 2273) filed nothing; eleven sentences of the documents were put right. Walk seed 14 made about 60 builds with this version and filed four. The one that let a slow
review pass after a very short one is fixed (`UX-4341`). Open are: builds of seconds, whose total and occupancy move by more than the limits with nothing slowed, so do not enforce on such a class (`UX-4342`);
a dependency whose static program ran is called never read where the spine was off (`UX-4344`); and nine messages that say the wrong thing (`UX-4343`).
**Known limits of the review gate:** in a review of 75 elements or more the comment often names an element that only queued for a CPU, and fails nothing for it (`UX-4301`); an element that used to take under
2 s is neither judged nor named (`UX-4280`); the CPU of a threaded `ld.lld` is in no figure (`UX-4321`). The figures are of one project on one provider's machines.
**Known limits of a capture** are those of 0.10.0 (`UX-3768`, `UX-3769`), and the jobserver's saving on an x86 host with 16 cores is still to be read (`UX-1280`).

```text state
digest: 497586c2ca06
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 churn/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 cutoff/v1 host-samples/v1 host/v1 host/v2 interface-churn/v1 junction-cost/v1 moves/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 refusal/v1 release-trend/v1 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace churn compare correlate cross-check cutoff diagnostics doctor extract floors gen-synthetic graph graph-from-show interface-churn jobserver junction-cost log-to-chrome moves native-to-chrome pilot-results rebuild-set release-notes release-trend replay reuse run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
flags: --version analyze/--allow-partial-cold analyze/--capacity analyze/--cold analyze/--diagnostics analyze/--explain analyze/--format analyze/--full-path analyze/--full-sources analyze/--heuristic analyze/--history-dir analyze/--log-file analyze/--no-plane2 analyze/--output analyze/--plane2 analyze/--quiet analyze/--reader analyze/--replay analyze/--verbose blast/--format blast/--no-cost blast/--output blast/--project blast/--target bundle/--anonymize bundle/--export bundle/--key-fingerprint bundle/--load bundle/--no-plane2 bundle/--output bundle/--resolve cache-trend/--format cache-trend/--output capture/run/--bst-patch capture/run/--jobserver-auth-override capture/run/--lto-cap capture/run/--wrapper-dir capture/run/--wrapper-dir-mode churn/--diff churn/--format churn/--option churn/--output churn/--run churn/--since churn/--target compare/--allow-cross-host compare/--allow-mismatch compare/--band-from-class compare/--band-k compare/--baseline-plane2 compare/--baseline-run compare/--blend compare/--bundles compare/--candidate-plane2 compare/--capacity compare/--discount-shift compare/--elements-from-class compare/--fail-on-efficiency-regression compare/--fail-on-inefficient-additions compare/--fail-on-low-confidence compare/--fail-on-regression compare/--format compare/--log-file compare/--max-addition-stretch compare/--max-efficiency-drop compare/--min-efficiency compare/--native-report compare/--output compare/--quiet compare/--reanalyse compare/--regression-threshold compare/--require-efficiency-signal compare/--verbose correlate/--cache-logs correlate/--capacity correlate/--explain correlate/--format correlate/--full-path correlate/--full-sources correlate/--log-file correlate/--output correlate/--quiet correlate/--verbose cutoff/--format cutoff/--output diagnostics/--capacity diagnostics/--explain diagnostics/--format diagnostics/--full-path diagnostics/--full-sources diagnostics/--log-file diagnostics/--output diagnostics/--quiet diagnostics/--verbose floors/--allow-partial-cold floors/--capacity floors/--cold floors/--explain floors/--format floors/--full-path floors/--full-sources floors/--history-dir floors/--log-file floors/--output floors/--quiet floors/--verbose graph/--by-kind graph/--capacity graph/--explain graph/--format graph/--full-path graph/--full-sources graph/--log-file graph/--output graph/--quiet graph/--verbose interface-churn/--format interface-churn/--output interface-churn/--release-tags jobserver/doctor/--helper junction-cost/--format junction-cost/--output moves/--by moves/--cost moves/--floor moves/--format moves/--full-builds moves/--interface-rate moves/--option moves/--output moves/--pair moves/--run moves/--since moves/--target release-trend/--bundles release-trend/--format release-trend/--output release-trend/--type replay/--capacity replay/--explain replay/--format replay/--full-path replay/--full-sources replay/--heuristic replay/--log-file replay/--output replay/--quiet replay/--replay replay/--verbose sweep/--calibration-dir sweep/--capacity sweep/--format sweep/--log-file sweep/--max-capacity sweep/--min-capacity sweep/--output sweep/--plane2 sweep/--quiet sweep/--resource sweep/--step sweep/--verbose utilisation/--capacity utilisation/--explain utilisation/--format utilisation/--full-path utilisation/--full-sources utilisation/--log-file utilisation/--output utilisation/--quiet utilisation/--verbose variant-cost/--format variant-cost/--output whatif/--drop-edge whatif/--element whatif/--format whatif/--interface-duration whatif/--interface-rate whatif/--interface-runtime-dep whatif/--output whatif/--split
```

### In detail

- **A review is judged by what it built** (`UX-4143`). `bga compare --elements-from-class` puts each element beside its own times in earlier builds of the class,
  with the machine's speed taken out, and `--fail-on-regression` fails the build when they together took over 1.15 times what that predicts. On the 23 freedesktop-sdk
  reviews that 0.10.0 judged poorly, none of the 16 that nobody had slowed fails, and all 6 slowed by 50% or more do. One element far over its usual time is named even
  where they together pass. The total is then judged only beside builds that built the same elements. `compare/v2` gains `element_history`.
- **CPU time decides, and the clock only names an element** (`UX-4221`). By the clock an element takes longer beside others, so 2 of 24 reviews of two series failed with nothing
  wrong. `--elements-from-class` now judges by the CPU times in the Plane 2 reports, limit x1.10: 0 of those 24 fail and all 9 slowed by 50% or more do. Without CPU times in this
  build or in 10 earlier ones it judges by the clock as before, and says so. An element slower by the clock alone is named and fails nothing. Bundles kept by 0.10.0 count.
- **One short earlier build no longer turns the element gate off** (`UX-4341`): the elements are judged by the class's builds, whatever the confidence of the one baseline.
- **The comment counts the builds that the total needs** (`UX-4222`): "3 earlier builds on this kind of machine built the same elements, 4 are needed".
- **An element says how much CPU its capture missed** (`UX-4320`). `cpu_time.per_element` gains `kernel_cpu_us` and `missed_cpu_us`: about 2% on freedesktop-sdk, 96% or more for a Go build or a
  threaded `ld.lld`. `cpu_us` keeps its meaning. With the spine, a process whose first image is static no longer counts twice (`UX-3770`), and a late first line no longer moves the timeline.
- **The efficiency gate no longer fails a build for building less** (`UX-4142`). `--fail-on-efficiency-regression` judges only two runs that built the same
  elements, and says `NOT APPLIED` for others, so it can exit `0` where it exited `5`.
- **The comment says why a build over the band passed** (`UX-4144`): it names the earlier build that took as long, and no longer says "within the band".
- **The pilot kit judges by elements**, and by the total only where the same elements were built. The fixed 1% rule is gone from it, `verdicts.tsv` says
  `elements`, `band` or `none`, and `PILOT_ELEMENT_WINDOW` is a new switch. Copy `bga-pilot.sh` and `bga-pilot.yml` together with `PILOT_BGA_COMMIT`.
- **One command reads the pilot's files** (`UX-4240`). `bga pilot-results` reads the `builds.tsv` and `verdicts.tsv` that the pilot kit keeps and says, for each class of build, how many were judged,
  how many would have failed the job, the overhead against uncaptured builds, and whether the class has the history to enforce.
- **A wrapper's line waits its whole second for room on stderr** (`UX-4282`), also when the machine's uptime goes from 999.99 to 1000.00 s.

### What landed

<!-- generated: UX-252 2251→2275 -->
24 scenarios closed (closed-row markers 2251 → 2275).

**contracts**

- [UX-4340](docs/backlog/scenarios/UX-4340-cut-release-0-11-0-extending.md) — [cut release 0.11.0, extending](docs/backlog/scenarios/UX-4340-cut-release-0-11-0-extending.md)

**cli**

- [UX-4162](docs/backlog/scenarios/UX-4162-small-wrong-words-from-the-0-10-0-walk.md) — [messages that name the wrong thing, from the 0.10.0 walk](docs/backlog/scenarios/UX-4162-small-wrong-words-from-the-0-10-0-walk.md)

**analysis**

- [UX-4161](docs/backlog/scenarios/UX-4161-correlate-calls-one-busy-core-waiting.md) — [`bga correlate` says "waiting, not computing" of an element that keeps one core busy](docs/backlog/scenarios/UX-4161-correlate-calls-one-busy-core-waiting.md)

**capture**

- [UX-3770](docs/backlog/scenarios/UX-3770-the-report-pairs-records-by-process-id-and-order-so-a-late-cut-or-reused-one-lands-in-the.md) — [the report pairs records by process id and order, so a late, cut or reused one lands in the wrong place](docs/backlog/scenarios/UX-3770-the-report-pairs-records-by-process-id-and-order-so-a-late-cut-or-reused-one-lands-in-the.md)
- [UX-4260](docs/backlog/scenarios/UX-4260-a-compile-first-seen-in-its-exec-is-never-judged.md) — [a compile that is first seen in the moment of its exec never warns of a hung cache server](docs/backlog/scenarios/UX-4260-a-compile-first-seen-in-its-exec-is-never-judged.md)
- [UX-4282](docs/backlog/scenarios/UX-4282-a-wrappers-second-ends-early-when-the-uptime-gains-a-digit.md) — [a wrapper's second ends early when the machine's uptime gains a digit](docs/backlog/scenarios/UX-4282-a-wrappers-second-ends-early-when-the-uptime-gains-a-digit.md)
- [UX-4320](docs/backlog/scenarios/UX-4320-an-elements-cpu-does-not-say-how-much-of-it-was-missed.md) — [an element's CPU does not say how much of it was missed](docs/backlog/scenarios/UX-4320-an-elements-cpu-does-not-say-how-much-of-it-was-missed.md)

**guards**

- [UX-2696](docs/backlog/scenarios/UX-2696-bst-examples-is-the-pull-requests-longest-job.md) — [bst-examples is the pull request's longest job](docs/backlog/scenarios/UX-2696-bst-examples-is-the-pull-requests-longest-job.md)
- [UX-3747](docs/backlog/scenarios/UX-3747-no-shell-script-is-linted.md) — [no shell script is linted, the wrappers in the user's sandbox included](docs/backlog/scenarios/UX-3747-no-shell-script-is-linted.md)
- [UX-4142](docs/backlog/scenarios/UX-4142-a-review-that-builds-less-fails-the-efficiency-gate.md) — [a review that builds less fails the efficiency gate](docs/backlog/scenarios/UX-4142-a-review-that-builds-less-fails-the-efficiency-gate.md)
- [UX-4143](docs/backlog/scenarios/UX-4143-a-review-is-judged-by-its-total-time-whatever-it-built.md) — [a review is judged by its total time, whatever it built](docs/backlog/scenarios/UX-4143-a-review-is-judged-by-its-total-time-whatever-it-built.md)
- [UX-4144](docs/backlog/scenarios/UX-4144-the-comment-says-that-a-build-far-over-the-band-is-within-it.md) — [the comment says that a build far over the band is within it](docs/backlog/scenarios/UX-4144-the-comment-says-that-a-build-far-over-the-band-is-within-it.md)
- [UX-4182](docs/backlog/scenarios/UX-4182-a-dispatched-run-tests-nothing-on-3-13.md) — [a dispatched CI run tests nothing on Python 3.13, and says it passed](docs/backlog/scenarios/UX-4182-a-dispatched-run-tests-nothing-on-3-13.md)
- [UX-4200](docs/backlog/scenarios/UX-4200-the-push-gate-leaves-out-the-guards-of-what-the-diff-writes.md) — [the push gate leaves out cheap guards of the very files a diff changes](docs/backlog/scenarios/UX-4200-the-push-gate-leaves-out-the-guards-of-what-the-diff-writes.md)
- [UX-4220](docs/backlog/scenarios/UX-4220-the-element-limit-was-read-on-one-series-of-builds.md) — [the per-element limit was read on one series of builds, so nothing says whether an enforcing pilot may use it](docs/backlog/scenarios/UX-4220-the-element-limit-was-read-on-one-series-of-builds.md)
- [UX-4221](docs/backlog/scenarios/UX-4221-a-review-is-red-because-its-elements-had-company.md) — [a review is red because its elements built beside more others than usual](docs/backlog/scenarios/UX-4221-a-review-is-red-because-its-elements-had-company.md)
- [UX-4222](docs/backlog/scenarios/UX-4222-the-total-is-refused-for-fewer-than-3-builds-where-there-are-3.md) — [the total is not judged "for fewer than 3 earlier builds" where there are exactly 3](docs/backlog/scenarios/UX-4222-the-total-is-refused-for-fewer-than-3-builds-where-there-are-3.md)
- [UX-4240](docs/backlog/scenarios/UX-4240-the-pilots-files-are-counted-by-hand.md) — [the pilot kit keeps two files that nothing reads](docs/backlog/scenarios/UX-4240-the-pilots-files-are-counted-by-hand.md)
- [UX-4261](docs/backlog/scenarios/UX-4261-a-late-wake-up-reds-the-test-of-who-paid.md) — [a late wake-up reds the test of who paid for whom](docs/backlog/scenarios/UX-4261-a-late-wake-up-reds-the-test-of-who-paid.md)
- [UX-4281](docs/backlog/scenarios/UX-4281-a-busy-host-reds-the-test-of-a-signal-within-the-second.md) — [a busy host reds the test of a signal within a wrapper's second](docs/backlog/scenarios/UX-4281-a-busy-host-reds-the-test-of-a-signal-within-the-second.md)
- [UX-4300](docs/backlog/scenarios/UX-4300-the-cpu-gate-was-read-on-burnt-cpu-alone.md) — [the review gate by CPU time was read on burnt CPU alone, so nothing says what it does with a lost `-j` or a wait](docs/backlog/scenarios/UX-4300-the-cpu-gate-was-read-on-burnt-cpu-alone.md)
- [UX-4302](docs/backlog/scenarios/UX-4302-a-busy-host-reds-the-test-of-lines-within-the-second.md) — [a busy host reds the test of the lines a wrapper says within its second](docs/backlog/scenarios/UX-4302-a-busy-host-reds-the-test-of-lines-within-the-second.md)
- [UX-4341](docs/backlog/scenarios/UX-4341-a-coarse-baseline-turns-the-element-gate-off.md) — [one short earlier build turns the element gate off for the next review](docs/backlog/scenarios/UX-4341-a-coarse-baseline-turns-the-element-gate-off.md)
- [UX-4360](docs/backlog/scenarios/UX-4360-the-suite-is-the-pull-requests-longest-job.md) — [the test suite is the pull request's longest job](docs/backlog/scenarios/UX-4360-the-suite-is-the-pull-requests-longest-job.md)

<!-- /generated -->

## 0.10.0 — a gate that judges like by like, and what each release costs to build (2026-12-29)

0.9.0 plus the 234 rows closed since. This is the version to pilot. Each point below has its detail and its rows further down.

- **A gate that compares a build with its equals.** `bga compare --band-from-class`, `bga compare @class`, the page and the store's trend take an earlier
  build only if it finished, built something, and is of the same build class, kind (full or incremental) and host. They say how many they passed over and why.
  Failed builds no longer hide a slowdown, one cold build no longer stops the gate, and a slow change
  fails each time it is built where an earlier build did the same work faster.
- **What each release costs to build.** A capture keeps the release that its pipeline names in `BGA_RELEASE`, and `bga release-trend --type night` says what each
  release costs and which elements became dearer, cheaper, new or gone.
- **Answers by question and by reader.** `bga --help` opens with eight questions and the commands that answer them. `bga analyze --reader ID` prints the
  findings of one role. Savings are priced in core-hours with no setting, and the wait in the queue is shown where the capture recorded it.
- **A capture does not fail a good build.** A full disk under bga's ledger, a message that nobody reads or a job pool that the host refuses no longer costs the
  build. A second capture that would write another's files is refused before its build, and a stopped one ends sooner.
- **A store that is large and busy.** `bga snapshot prune` spares a capture in use, goes by the capture's own date, and keeps the last run of each build class,
  kind and host, which the next build is judged by.
  Analysis, comparison and page read the last runs of a store and not all of them.
- **A pilot kit for shared machines.** Jobs that overlap on one machine no longer mix up their comments or lose a build, and the kit deletes what it leaves behind.
- **What the host did.** The samples hold the disks' traffic and the CPU time a hypervisor withheld, and `bga analyze` says when either cost the build 5% or more.
- **The jobserver, still off by default.** A make whose flags hide the pool stays inside it, and the report says who held the slots, who waited, and which makes lost
  the pool.

**Contract delta:** no contract bumped, and no command or flag removed. One contract added (`release-trend/v1`), one command (`release-trend`) and five flags
(`analyze --reader` and four of `release-trend`), which makes the row `extending`. `analyze/v7`, `compare/v2`, `store/v1` and `run-context/v9` gain fields.

**Upgrade note:** captures taken by 0.9.0 are read as before. If a script or a gate reads `bga`, check these:

- **Regression gates.** `--fail-on-regression` with `--band-from-class` or `@class` can exit `4` where it passed or refused: failed builds and builds of another
  kind are out of the band, and a build over the band fails though an earlier one took as long, where a build in the band
  built the same elements. `@class` passes over a slower build by the same test.
  After a slowdown that you accept, builds fail until the band has taken it in: about five with the default window of 10.
- **Exit codes.** `bga whatif` with nothing chosen exits `2`, where it exited `0`. A capture whose files another running capture writes, or whose samples nobody reads, exits `1`.
- **Text.** No help, report or message names a task number, so a script that matched one, such as `UX-1004`, has to match the words. The block *In Your Units* is
  *Compute Cost*, and it is there without `BGA_RATE`.
- **More findings from one command.** `bga analyze` and `bga view` use the detailed report that lies beside a published capture when it is this run's. `--no-plane2` leaves it out.
- **`compare/v2`.** `presence` has two more values: an element that one run took from the cache is *not built* there, no longer *disappeared*.
- **`bga snapshot prune`.** `--older-than` goes by the time in the snapshot's name, so a store that was copied or restored loses its old captures at the next prune.
  The last run of a class, kind and host stays until it is 30 days old, or `--older-than`'s days where given; `--max-store` still reaches its size.
- **The store's trend.** A run is judged by the last 100 of its class, kind and host, where all of them were taken.
- **The pilot kit.** Copy `bga-pilot.sh` and `bga-pilot.yml` again together with `PILOT_BGA_COMMIT`; an older script does not work as described with this version.
  `setup` needs `python3` with `venv` and no longer puts `bga` on the machine's `PATH`. The old folder `$TMPDIR/bga-pilot` can be deleted.
  With `PILOT_ENFORCE=on` a job fails only where the class's own band judged the build, no longer by the fixed 1% rule (`UX-4141`).
- **The job pool's table.** `drew` means that the element held a slot. A make with a `MAKEFLAGS=` word on its command line runs outside the pool where the gate cannot
  load, and the report names it.

**Carried findings.** Review 74 (closed-row marker 2250) filed nothing; five sentences of the guides were put right. Walk seed 13 ran eleven builds with this version and filed three. The one that let a slow
change pass the gate is fixed (`UX-4160`); open are `bga correlate`, which says "waiting, not computing" of an element that kept one core busy (`UX-4161`), and
messages that name the wrong thing (`UX-4162`).
**A known limit of the gate:** reviews that build different elements are judged poorly by their total time. In a rehearsal on 23 freedesktop-sdk reviews the time and
efficiency gates together failed 8 of the 16 that nobody had slowed, and passed 3 of the 6 slowed by 50% or 100% (`UX-4140`; open as `UX-4142` and `UX-4143`). Do not enforce the gate on a class whose builds
build different sets; the pilot kit only reports by default.
**Known limits of a capture:** a program that shares its thread storage with another process, or jumps out of a signal handler, can have opens missing from the log
(`UX-3768`), and a program whose system-call filter kills on what the hook does can end or hang (`UX-3769`). No build tool was seen to do either; tell us if a build
that passes alone does not pass under `bga`. The jobserver's saving on an x86 host with 16 cores is still to be read (`UX-1280`).

```text state
digest: 22d531db3529
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 churn/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 cutoff/v1 host-samples/v1 host/v1 host/v2 interface-churn/v1 junction-cost/v1 moves/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 refusal/v1 release-trend/v1 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace churn compare correlate cross-check cutoff diagnostics doctor extract floors gen-synthetic graph graph-from-show interface-churn jobserver junction-cost log-to-chrome moves native-to-chrome rebuild-set release-notes release-trend replay reuse run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
flags: --version analyze/--allow-partial-cold analyze/--capacity analyze/--cold analyze/--diagnostics analyze/--explain analyze/--format analyze/--full-path analyze/--full-sources analyze/--heuristic analyze/--history-dir analyze/--log-file analyze/--no-plane2 analyze/--output analyze/--plane2 analyze/--quiet analyze/--reader analyze/--replay analyze/--verbose blast/--format blast/--no-cost blast/--output blast/--project blast/--target bundle/--anonymize bundle/--export bundle/--key-fingerprint bundle/--load bundle/--no-plane2 bundle/--output bundle/--resolve cache-trend/--format cache-trend/--output capture/run/--bst-patch capture/run/--jobserver-auth-override capture/run/--lto-cap capture/run/--wrapper-dir capture/run/--wrapper-dir-mode churn/--diff churn/--format churn/--option churn/--output churn/--run churn/--since churn/--target compare/--allow-cross-host compare/--allow-mismatch compare/--band-from-class compare/--band-k compare/--baseline-plane2 compare/--baseline-run compare/--blend compare/--bundles compare/--candidate-plane2 compare/--capacity compare/--discount-shift compare/--fail-on-efficiency-regression compare/--fail-on-inefficient-additions compare/--fail-on-low-confidence compare/--fail-on-regression compare/--format compare/--log-file compare/--max-addition-stretch compare/--max-efficiency-drop compare/--min-efficiency compare/--native-report compare/--output compare/--quiet compare/--reanalyse compare/--regression-threshold compare/--require-efficiency-signal compare/--verbose correlate/--cache-logs correlate/--capacity correlate/--explain correlate/--format correlate/--full-path correlate/--full-sources correlate/--log-file correlate/--output correlate/--quiet correlate/--verbose cutoff/--format cutoff/--output diagnostics/--capacity diagnostics/--explain diagnostics/--format diagnostics/--full-path diagnostics/--full-sources diagnostics/--log-file diagnostics/--output diagnostics/--quiet diagnostics/--verbose floors/--allow-partial-cold floors/--capacity floors/--cold floors/--explain floors/--format floors/--full-path floors/--full-sources floors/--history-dir floors/--log-file floors/--output floors/--quiet floors/--verbose graph/--by-kind graph/--capacity graph/--explain graph/--format graph/--full-path graph/--full-sources graph/--log-file graph/--output graph/--quiet graph/--verbose interface-churn/--format interface-churn/--output interface-churn/--release-tags jobserver/doctor/--helper junction-cost/--format junction-cost/--output moves/--by moves/--cost moves/--floor moves/--format moves/--full-builds moves/--interface-rate moves/--option moves/--output moves/--pair moves/--run moves/--since moves/--target release-trend/--bundles release-trend/--format release-trend/--output release-trend/--type replay/--capacity replay/--explain replay/--format replay/--full-path replay/--full-sources replay/--heuristic replay/--log-file replay/--output replay/--quiet replay/--replay replay/--verbose sweep/--calibration-dir sweep/--capacity sweep/--format sweep/--log-file sweep/--max-capacity sweep/--min-capacity sweep/--output sweep/--plane2 sweep/--quiet sweep/--resource sweep/--step sweep/--verbose utilisation/--capacity utilisation/--explain utilisation/--format utilisation/--full-path utilisation/--full-sources utilisation/--log-file utilisation/--output utilisation/--quiet utilisation/--verbose variant-cost/--format variant-cost/--output whatif/--drop-edge whatif/--element whatif/--format whatif/--interface-duration whatif/--interface-rate whatif/--interface-runtime-dep whatif/--output whatif/--split
```

### In detail

`bga --help` lists eight questions first, each with the commands that answer it (`UX-3730`), and the help of `analyze`, `whatif`, `view`,
`snapshot` and `capture run` names the settings that no switch does (`UX-3732`). No help, report or message names a task number (`UX-3733`): a script that
matched one, such as `UX-1004`, has to match the words.

`bga snapshot --list` prints each build's time and its wait in the queue, and `bga analyze` prints `Queue Wait:` where the capture recorded one
(`UX-3731`; `run_instance.queue_wait_us` in `analyze/v7`, an addition).

`bga analyze --reader ID` prints one reader's findings, and `--format json-brief` holds `readers` (`UX-3734`). The terminal and the page price a
saving in core-hours, time x the CPUs declared for the build or else its host's, with no setting, and per day with `builds_per_day` set; the terminal prices
the whole build too (`UX-3735`; `run_instance.priced_cpus` in `analyze/v7`, an addition). The terminal's *In Your Units* block is now *Compute Cost*, `bga whatif`'s `In your units:` line `Compute cost:`, and
both are there without `BGA_RATE`; a rate set there still adds its figure.

With `--jobserver`, a make whose flags hide the pool (`make MAKEFLAGS=-j3`, `make -j3 MAKEFLAGS+=-k`, a recipe that strips `MAKEFLAGS`) stays inside it, where it
ran up to twice the pool's jobs (`UX-1844`, `UX-3783`). One whose pool is gone runs one job and says so. `bga doctor --jobserver` no longer warns of such a make.
A width that a Makefile sets below a `-j1` make is fed from the pool too (`UX-3662`).

A build that succeeded no longer fails for bga's own sake. A make or link under the jobserver exits with its own code when bga's ledger is on a full disk, where it exited 1
(`UX-3666`); a message of the helper that nobody reads holds the build for 1 s at most, not for ever (`UX-3668`); and a capture whose job pool the host refuses (no
threads, no open files, a full disk) builds without it and says so, where it ended before the build (`UX-3779`; `plane2_coverage.jobserver_refused` in `analyze/v7`, an
addition). A make in the pool reads every value of its flags as written, also one that holds `-j3` or a newline (`UX-3661`).

`bga capture run` keeps what an earlier capture left at the names it writes as `<name>.bga-earlier` while its build runs, and puts it back if no build began. A
second capture that names a file of one still running is refused with exit 1 before its build (`UX-3752`). An element is no longer named, or told that a
dependency is never read, on a guess: where a sandbox's record is missing, no log describes it, or two elements share its short name, the report says so
(`UX-3001`, `UX-3580`, `UX-3581`, `UX-3582`).

`bga compare` calls an element that one run took from the cache *not built* there, no longer *disappeared* (`UX-3777`; two values of `presence` in `compare/v2`, an addition), and
suggests `bga blast` for a grower only where it grew by more than the noise.

A stopped capture waits less where waiting cannot help (`UX-3773`): a `bst` that does nothing at all for 20 s after a Ctrl-C, and cannot be asking what to do, gets its `SIGTERM` then, not after
`BGA_INTERRUPT_GRACE_SECONDS`, and so does one whose terminal was closed. A `--cpu-samples` or `--host-samples` FIFO that nobody reads costs 2 s and is named as
a lost record, exit 1; it held the capture for ever (`UX-3772`). `bga view` of a bundle, ended by `SIGTERM` or `SIGHUP`, removes its unpacked copy (`UX-3774`).
What a run already knows, its commands now say. `bga compare` names an element that only one run has and that it took from a cache, since what building it takes is in no
total: in the report, the CI comment, the page and beside every gate that passes, with the exit codes unchanged (`UX-3622`; `reused_alone` in
`compare/v2`, an addition). `bga whatif` with nothing chosen exits `2`, where it exited `0`, and both it and `bga blast` give the names nearest to one they cannot
find (`UX-3776`). `bga extract` quotes BuildStream's own error where the build ended before it began, and a capture says when its
jobserver rows go by an element's name without its junction (`UX-3771`). The page's table of overcommitted windows prints a load, cores
and core-seconds without a times sign.

The job pool's table in `bga analyze --plane2` no longer says "outside the pool" of an element that joined it, where the project gives its elements one `build-root` (`UX-3940`). An
older capture is read right too. An element that only ran `make` no longer reads `held`, and one whose sandbox nothing names reads `-`.

`bga analyze --plane2` and the page say who held the pool's slots longest, who waited longest for one, how much slot time was unused, and which makes lost their pool and ran one job at a time (`UX-3742`, `UX-3923`).
make and ninja 1.13 count it themselves in a new capture, so an older one shows none of it, and neither does one with `--jobserver-pool fixed`. `drew` now means that a make, ninja or wrapped tool of the element held a slot; the peak against `max-jobs` answers
only where none did.

`bga analyze` and `bga view` use the detailed report (`native-report.json`) that lies beside a published capture when its elements and their times are this run's, where they named it and
left it out; otherwise the report says why (`UX-1680`). So the same command can print more findings than it did: `--no-plane2` leaves the report out.

The host's samples hold the disks' traffic and busy time, and the CPU time that the hypervisor withheld. `bga analyze` says when either cost the build 5% or more (`UX-3744`; findings `cpu-stolen` and
`disk-wait`, and eight fields of `utilization_envelope`, additions). A capture made before has none of them.

A tool that ran wider than `max-jobs` beside the pool, such as the half-built ninja that ninja's own build runs, reads "outside the pool", where it read `drew`; where a tool that keeps no count may
have held the slots, it reads `-` (`UX-3943`). An older capture reads as before.

With `--jobserver`, a capture near its limit of processes or open files builds without the pool and says so, where `bst` could not start or lost a job. A capture of a build that ran nothing says that
in its coverage, with the refused pool beside it; a second capture refused on `/dev/stdout` names a file that both write; and a Ctrl-C while the report is made prints no worker's traceback (`UX-3961`).
A line of a wrapper or of the library inside make that nobody reads waits 1 s at most too (`UX-3960`).

`bga bundle --export --anonymize` takes a capture with an element whose CPU time was not measured; it refused (`UX-4009`).

With no gate loaded, a make with a `MAKEFLAGS=` word on its command line runs as plain `make` does, outside the pool, and the report names it (`UX-2042`, `UX-1848`). The report no longer names as a pool
escape a make that restarted itself, ran on borrowed tokens or lost its pool and ran one job (`UX-2044`, `UX-3920`, `UX-3921`). A report of 2 million processes holds 340 MB in its
main process, 1,844 before, and one of 237,059 is ready 14 to 21 s sooner (`UX-3782`, `UX-3293`, `UX-3781`).

A capture keeps the release its pipeline names: `BGA_RELEASE`, or `--release` on `bga extract` and `bga run-context` (`UX-4007`; `release` in `run-context/v9` and `run_instance.release` in `analyze/v7`,
additions). `bga analyze` prints it. It is not part of the build class and changes no comparison; a build that declares none is recorded as before.

`bga release-trend --type night` says what each of those releases costs to build, and which elements became dearer, cheaper, new or gone since the release before (`UX-4008`). It
reads the project's store, or with `--bundles` a tree of bundles, and compares only finished builds of one kind on one machine.

**What a build is judged by changes.** `bga compare --band-from-class`, the page and the store's trend take an earlier build only if it finished, built something, and is of the same
build class, kind (full or incremental) and host, and they say how many they passed over and why (`UX-4000`, `UX-4004`). A slowdown that failed builds hid from
`--fail-on-regression` now exits `4`, and one cold build no longer stops the gate. `bga compare @class` takes the baseline by the same rule, and the pilot kit uses it: a review after a
failed build was not judged and passed, and is judged now (`UX-4020`). Where earlier builds are kept and none can judge this one, the comment says so, and the job passes. The kit's script and `PILOT_BGA_COMMIT` move
together. `baseline_band_passed_over` in `compare/v2` is an addition.

`bga snapshot prune` deletes other things than it did. It keeps a capture, and the run it will be compared with, until its `bga snapshot` ends, not only until its build does (`UX-4003`). What a capture will turn out to be is
not known while it runs, so the last finished run of each build class, kind and host before it is kept. The run compared with is one that started before the capture and has ended, where it was one that had ended
when the capture started. `--older-than` goes
by the time in the snapshot's name, not the directory's date, so a store that was copied or restored loses its old captures at the next prune (`UX-4002`).
`bga snapshot --list` says which captures are still in progress (`UX-4006`; `in_progress` in `store/v1`, an addition).

**A slow change fails each time it is built** (`UX-4160`). With `--band-from-class` a build over the band exits `4` though an earlier build of its class took as long, where
a build inside the band built all of the same elements; it passed, and its comment could say IMPROVED. `@class` passes over a slow build by the same test. After a slowdown that you accept, the
builds that follow fail too until about half the window is as slow. A build that made more than those of the band, as a review can, is excused by one as slow, as before.

**The pilot kit is safe where jobs share a machine, and where a machine is kept** (`UX-4120`). Before, two overlapping reviews could get each other's comment, two that started in one
second cost one its build, nothing was ever deleted, and a newer `PILOT_BGA_COMMIT` of the same version was not installed. Copy the new `bga-pilot.sh` and `bga-pilot.yml`; what changes:

- **Folders.** Each job works in `$TMPDIR/bga-pilot-<uid>/<job>`, not in `$TMPDIR/bga-pilot`, which you can delete. `report` removes the build's snapshot, and `setup` what no step used for a day.
- **The install.** `setup` puts `bga` into an environment of the job's own, no longer into the machine's Python, so a later step does not find it on `PATH`. It needs `python3` with `venv`.
- **The build comes first.** Where the recording cannot begin, the build runs without it (`unready` in `builds.tsv`), and where `bga` loses a record the step still exits with the build's own code.
- **Cancelling.** The kit ends its build on SIGINT, SIGTERM and SIGHUP, exits with 128 plus the number, and keeps no bundle of a cancelled build. The workflow starts it with `exec`, so that the signal reaches it.
- **One new switch**, `PILOT_JOB`, empty by default: a name of the job's own, where two jobs build in one project directory at once, or where the three steps have a checkout each. A second build that starts in one second is `<stamp>-01`.

**`PILOT_ENFORCE=on` fails a job by the band alone** (`UX-4141`). With fewer than 4 earlier builds of the class on this kind of machine, the kit compares against the fixed 1% rule. That verdict used to fail the
job; now the job passes and the comment says so. `verdicts.tsv` names what judged each build: a class whose lines say `rule` is not gated yet.

**`bga snapshot prune` keeps more** (`UX-4021`): the last run of each build class, kind and host, since the next build of its sort is judged by it, until it is 30 days old, or `--older-than`'s days where given.
`--max-store` still reaches its size: it takes those after everything else. A store of one class, kind and host is pruned as before.

**A large store and a tree of bundles answer sooner.** `bga analyze`, `bga compare` and `bga view` read the last runs of a store and not each one (`UX-4005`). The page's band and the store's trend judge a run by the last 100 of
its class, kind and host, where they took all of them, and a finding older than the runs read is "at least" that old; with fewer runs nothing changes. `--bundles` no longer unpacks the whole tree (`UX-4001`):
`bga compare` reads the newest bundles until its band is full, so a damaged bundle that the answer does not reach no longer refuses it with exit `2`. `--list`, `--aggregate`, `--capacity` and `bga release-trend` still check every one.

### What landed

<!-- generated: UX-252 2017→2251 -->
234 scenarios closed (closed-row markers 2017 → 2251).

**contracts**

- [UX-4163](docs/backlog/scenarios/UX-4163-cut-release-0-10-0-extending.md) — [cut release 0.10.0, extending](docs/backlog/scenarios/UX-4163-cut-release-0-10-0-extending.md)

**cli**

- [UX-3731](docs/backlog/scenarios/UX-3731-the-queue-wait-is-only-in-the-store-json.md) — [the wait in the queue is recorded and only `--list --format json` prints it](docs/backlog/scenarios/UX-3731-the-queue-wait-is-only-in-the-store-json.md)
- [UX-3734](docs/backlog/scenarios/UX-3734-the-terminal-has-no-view-for-one-reader.md) — [the page filters by reader, the terminal cannot, and the short JSON leaves the index out](docs/backlog/scenarios/UX-3734-the-terminal-has-no-view-for-one-reader.md)
- [UX-3735](docs/backlog/scenarios/UX-3735-each-rate-is-priced-on-one-surface.md) — [`BGA_RATE` prices the terminal alone and `builds_per_day` the page alone](docs/backlog/scenarios/UX-3735-each-rate-is-priced-on-one-surface.md)

**analysis**

- [UX-1680](docs/backlog/scenarios/UX-1680-analyze-attaches-the-plane-2-report-beside-a-published-capture.md) — [analyze attaches the Plane 2 report beside a published capture instead of only naming it](docs/backlog/scenarios/UX-1680-analyze-attaches-the-plane-2-report-beside-a-published-capture.md)
- [UX-1998](docs/backlog/scenarios/UX-1998-the-capacity-note-says-max-jobs-and-cores-are-missing-beside-a-run-context-that-records-both.md) — [the capacity note says max-jobs and cores are missing beside a run-context that records both](docs/backlog/scenarios/UX-1998-the-capacity-note-says-max-jobs-and-cores-are-missing-beside-a-run-context-that-records-both.md)
- [UX-2908](docs/backlog/scenarios/UX-2908-a-uniform-slowdown-makes-compare-name-a-blast-step-on-noise.md) — [a uniform slowdown makes `compare` name a blast step on noise](docs/backlog/scenarios/UX-2908-a-uniform-slowdown-makes-compare-name-a-blast-step-on-noise.md)
- [UX-3186](docs/backlog/scenarios/UX-3186-the-recc-finding-has-no-words-for-two-of-its-reasons.md) — [`recc-compiled-elsewhere` has no words for two of the reasons a recc block can carry](docs/backlog/scenarios/UX-3186-the-recc-finding-has-no-words-for-two-of-its-reasons.md)
- [UX-3622](docs/backlog/scenarios/UX-3622-a-new-element-taken-from-a-cache-is-read-as-built.md) — [a new element taken from a cache is read as built in no time](docs/backlog/scenarios/UX-3622-a-new-element-taken-from-a-cache-is-read-as-built.md)
- [UX-3721](docs/backlog/scenarios/UX-3721-whatif-with-nothing-selected-refuses-and-exits-0.md) — [`bga whatif` with nothing selected refuses and exits 0](docs/backlog/scenarios/UX-3721-whatif-with-nothing-selected-refuses-and-exits-0.md)
- [UX-3722](docs/backlog/scenarios/UX-3722-a-mistyped-element-gets-no-nearest-name.md) — [`whatif --element` and `blast` offer no nearest name for a mistyped element](docs/backlog/scenarios/UX-3722-a-mistyped-element-gets-no-nearest-name.md)
- [UX-3724](docs/backlog/scenarios/UX-3724-compare-says-a-cached-element-disappeared.md) — [`bga compare` says an element served from the cache disappeared](docs/backlog/scenarios/UX-3724-compare-says-a-cached-element-disappeared.md)
- [UX-3725](docs/backlog/scenarios/UX-3725-one-report-says-lower-builders-and-raise-them.md) — [one `bga analyze` report says to lower `--builders` and to raise build concurrency](docs/backlog/scenarios/UX-3725-one-report-says-lower-builders-and-raise-them.md)
- [UX-3741](docs/backlog/scenarios/UX-3741-the-memory-advice-prints-a-flag-a-scripted-capture-refuses.md) — [the memory advice prints a flag that a capture of a script refuses](docs/backlog/scenarios/UX-3741-the-memory-advice-prints-a-flag-a-scripted-capture-refuses.md)
- [UX-3746](docs/backlog/scenarios/UX-3746-no-answer-says-how-build-cost-moved-across-releases.md) — [no answer says how build cost moved across releases](docs/backlog/scenarios/UX-3746-no-answer-says-how-build-cost-moved-across-releases.md)
- [UX-3776](docs/backlog/scenarios/UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md) — [a command does not say what the run beside it holds, or answers a mistake with silence](docs/backlog/scenarios/UX-3776-a-command-does-not-say-what-the-run-beside-it-holds-or-answers-a-mistake-with-silence.md)
- [UX-3777](docs/backlog/scenarios/UX-3777-a-comparison-tells-noise-a-cache-hit-or-an-unmeasured-part-as-a-result.md) — [a comparison tells noise, a cache hit or an unmeasured part as a result](docs/backlog/scenarios/UX-3777-a-comparison-tells-noise-a-cache-hit-or-an-unmeasured-part-as-a-result.md)
- [UX-3940](docs/backlog/scenarios/UX-3940-elements-that-share-a-build-root-read-as-outside-the-pool.md) — [elements that share a build root read as outside the job pool they joined](docs/backlog/scenarios/UX-3940-elements-that-share-a-build-root-read-as-outside-the-pool.md)
- [UX-3941](docs/backlog/scenarios/UX-3941-a-pin-under-the-shims-tag-refuses-the-advice-to-nobody.md) — [a pin under the shim's tag refuses the advice to nobody](docs/backlog/scenarios/UX-3941-a-pin-under-the-shims-tag-refuses-the-advice-to-nobody.md)
- [UX-3942](docs/backlog/scenarios/UX-3942-an-old-captures-rows-under-one-build-root-are-never-named.md) — [an old capture's rows under one build root are never named](docs/backlog/scenarios/UX-3942-an-old-captures-rows-under-one-build-root-are-never-named.md)
- [UX-3943](docs/backlog/scenarios/UX-3943-an-element-whose-ninja-runs-beside-the-pool-reads-drew.md) — [an element whose ninja runs beside the pool reads "drew"](docs/backlog/scenarios/UX-3943-an-element-whose-ninja-runs-beside-the-pool-reads-drew.md)
- [UX-4000](docs/backlog/scenarios/UX-4000-a-class-band-is-built-from-builds-that-failed.md) — [a class's noise band is built from builds that failed, and one cold build refuses it](docs/backlog/scenarios/UX-4000-a-class-band-is-built-from-builds-that-failed.md)
- [UX-4008](docs/backlog/scenarios/UX-4008-no-command-compares-two-releases.md) — [no command compares two releases](docs/backlog/scenarios/UX-4008-no-command-compares-two-releases.md)
- [UX-4020](docs/backlog/scenarios/UX-4020-a-review-after-a-failed-build-is-not-judged.md) — [the pilot kit does not judge the review that follows a failed build](docs/backlog/scenarios/UX-4020-a-review-after-a-failed-build-is-not-judged.md)
- [UX-4160](docs/backlog/scenarios/UX-4160-a-slow-change-built-twice-passes-the-class-gate.md) — [a slow change built twice passes the class gate, and its comment can say IMPROVED](docs/backlog/scenarios/UX-4160-a-slow-change-built-twice-passes-the-class-gate.md)

**capture**

- [UX-1361](docs/backlog/scenarios/UX-1361-the-weekly-real-project-capture-cannot-go-dark.md) — [the weekly real-project capture cannot go dark without someone hearing](docs/backlog/scenarios/UX-1361-the-weekly-real-project-capture-cannot-go-dark.md)
- [UX-1437](docs/backlog/scenarios/UX-1437-the-fold-derives-each-commands-facts-up-to-four-times.md) — [the fold derives each command's facts up to four times per record](docs/backlog/scenarios/UX-1437-the-fold-derives-each-commands-facts-up-to-four-times.md)
- [UX-1438](docs/backlog/scenarios/UX-1438-the-tail-cannot-say-where-the-plane2-reports-time-goes.md) — [the tail cannot say where the Plane 2 report's time goes](docs/backlog/scenarios/UX-1438-the-tail-cannot-say-where-the-plane2-reports-time-goes.md)
- [UX-1612](docs/backlog/scenarios/UX-1612-an-opens-record-is-not-written-for-a-long-element-name.md) — [an OPENS record is not written for a long element name](docs/backlog/scenarios/UX-1612-an-opens-record-is-not-written-for-a-long-element-name.md)
- [UX-1687](docs/backlog/scenarios/UX-1687-a-killed-in-driver-clang-stays-open-and-a-reused-pid-drops-it.md) — [a killed in-driver clang stays open, and a reused pid's -cc1 child drops it from the count](docs/backlog/scenarios/UX-1687-a-killed-in-driver-clang-stays-open-and-a-reused-pid-drops-it.md)
- [UX-1710](docs/backlog/scenarios/UX-1710-a-command-line-gnumakeflags-or-a-shell-assigned-makeflags-carries-a-width-the-wrapper-does-not-read.md) — [a command-line GNUMAKEFLAGS, or a shell-assigned or conditional MAKEFLAGS, carries a width the wrapper does not read](docs/backlog/scenarios/UX-1710-a-command-line-gnumakeflags-or-a-shell-assigned-makeflags-carries-a-width-the-wrapper-does-not-read.md)
- [UX-1711](docs/backlog/scenarios/UX-1711-a-makeflags-assignment-make-expands-hides-a-width-the-wrapper-cannot-read.md) — [a MAKEFLAGS assignment make expands hides a width the wrapper cannot read](docs/backlog/scenarios/UX-1711-a-makeflags-assignment-make-expands-hides-a-width-the-wrapper-cannot-read.md)
- [UX-1712](docs/backlog/scenarios/UX-1712-bash-5-2-reads-past-an-invalid-utf-8-string-in-a-wrappers-pattern-match.md) — [bash 5.2 reads past an invalid UTF-8 string in a wrapper's pattern match](docs/backlog/scenarios/UX-1712-bash-5-2-reads-past-an-invalid-utf-8-string-in-a-wrappers-pattern-match.md)
- [UX-1713](docs/backlog/scenarios/UX-1713-dash-reads-a-response-file-of-tens-of-thousands-of-words-in-quadratic-time.md) — [dash reads a response file of tens of thousands of words in quadratic time](docs/backlog/scenarios/UX-1713-dash-reads-a-response-file-of-tens-of-thousands-of-words-in-quadratic-time.md)
- [UX-1714](docs/backlog/scenarios/UX-1714-bga-json-is-quadratic-in-the-count-of-tabs-newlines-and-five-other-controls.md) — [bga_json is quadratic in the count of tabs, newlines and five other controls](docs/backlog/scenarios/UX-1714-bga-json-is-quadratic-in-the-count-of-tabs-newlines-and-five-other-controls.md)
- [UX-1741](docs/backlog/scenarios/UX-1741-a-fork-from-a-signal-handler-inside-the-hook-records-nothing-in-the-child.md) — [a fork from a signal handler inside the hook records nothing in the child](docs/backlog/scenarios/UX-1741-a-fork-from-a-signal-handler-inside-the-hook-records-nothing-in-the-child.md)
- [UX-1742](docs/backlog/scenarios/UX-1742-the-pid-only-hook-writes-end-for-a-pid-1-child-in-a-new-pid-namespace.md) — [the pid-only hook writes END for a pid-1 child in a new pid namespace](docs/backlog/scenarios/UX-1742-the-pid-only-hook-writes-end-for-a-pid-1-child-in-a-new-pid-namespace.md)
- [UX-1744](docs/backlog/scenarios/UX-1744-kcmp-blocked-and-a-foreign-proc-reads-a-vfork-child-as-not-shared.md) — [kcmp blocked and a foreign /proc reads a vfork child as not shared](docs/backlog/scenarios/UX-1744-kcmp-blocked-and-a-foreign-proc-reads-a-vfork-child-as-not-shared.md)
- [UX-1745](docs/backlog/scenarios/UX-1745-without-kcmp-every-recorded-fork-child-scans-every-parent-thread.md) — [without kcmp, every fork child scans every parent thread](docs/backlog/scenarios/UX-1745-without-kcmp-every-recorded-fork-child-scans-every-parent-thread.md)
- [UX-1749](docs/backlog/scenarios/UX-1749-concurrent-opens-in-one-memory-lose-paths-from-the-window.md) — [concurrent opens in one memory lose paths from the window](docs/backlog/scenarios/UX-1749-concurrent-opens-in-one-memory-lose-paths-from-the-window.md)
- [UX-1789](docs/backlog/scenarios/UX-1789-without-kcmp-or-the-page-a-take-cannot-tell-whose-memory-it-shares.md) — [without kcmp or the page, a take cannot tell whose memory it shares](docs/backlog/scenarios/UX-1789-without-kcmp-or-the-page-a-take-cannot-tell-whose-memory-it-shares.md)
- [UX-1820](docs/backlog/scenarios/UX-1820-a-sandbox-that-cuts-the-ledger-and-its-count-before-any-tail-read-leaves-no-witness.md) — [a sandbox that cuts the ledger and its acquires count before any tail reads them leaves no witness](docs/backlog/scenarios/UX-1820-a-sandbox-that-cuts-the-ledger-and-its-count-before-any-tail-read-leaves-no-witness.md)
- [UX-1823](docs/backlog/scenarios/UX-1823-a-mint-while-tokens-are-owed-undrained-is-absorbed.md) — [a mint while an element's tokens are owed undrained is absorbed](docs/backlog/scenarios/UX-1823-a-mint-while-tokens-are-owed-undrained-is-absorbed.md)
- [UX-1824](docs/backlog/scenarios/UX-1824-a-three-signal-storm-cuts-the-teardowns-entry-swap-with-a-second-thread-alive.md) — [a three-signal storm cuts the teardown's entry swap with a second thread alive](docs/backlog/scenarios/UX-1824-a-three-signal-storm-cuts-the-teardowns-entry-swap-with-a-second-thread-alive.md)
- [UX-1829](docs/backlog/scenarios/UX-1829-a-held-signal-at-a-refunds-exit-drops-its-ledger-row.md) — [a held signal re-raised at a refund's exit drops its ledger row](docs/backlog/scenarios/UX-1829-a-held-signal-at-a-refunds-exit-drops-its-ledger-row.md)
- [UX-1833](docs/backlog/scenarios/UX-1833-the-erased-count-returns-to-zero-once-one-acquire-regrows-it.md) — [UX-1665's erased count returns to 0 once one acquire regrows the count](docs/backlog/scenarios/UX-1833-the-erased-count-returns-to-zero-once-one-acquire-regrows-it.md)
- [UX-1837](docs/backlog/scenarios/UX-1837-an-abandoned-teardown-guard-resends-a-stale-signal-from-gc.md) — [an abandoned teardown guard re-sends a stale signal from a collection on any thread](docs/backlog/scenarios/UX-1837-an-abandoned-teardown-guard-resends-a-stale-signal-from-gc.md)
- [UX-1840](docs/backlog/scenarios/UX-1840-a-wrappers-strip-of-leading-blanks-before-a-makeflags-name-is-quadratic-in-dash.md) — [a wrapper's strip of leading blanks before a MAKEFLAGS name is quadratic in dash](docs/backlog/scenarios/UX-1840-a-wrappers-strip-of-leading-blanks-before-a-makeflags-name-is-quadratic-in-dash.md)
- [UX-1841](docs/backlog/scenarios/UX-1841-a-makeflags-append-after-a-value-make-keeps-whole-is-read-as-if-make-regenerated-it.md) — [a MAKEFLAGS append after a value make keeps whole is read as if make regenerated it](docs/backlog/scenarios/UX-1841-a-makeflags-append-after-a-value-make-keeps-whole-is-read-as-if-make-regenerated-it.md)
- [UX-1842](docs/backlog/scenarios/UX-1842-bga-json-in-bash-drops-a-001-or-177-under-a-callers-ifs-or-a-later-locale.md) — [bga_json in bash drops a \001 or \177 under a caller's IFS or a later locale](docs/backlog/scenarios/UX-1842-bga-json-in-bash-drops-a-001-or-177-under-a-callers-ifs-or-a-later-locale.md)
- [UX-1843](docs/backlog/scenarios/UX-1843-make-4-3-re-applies-its-inherited-width-past-a-kept-makeflags-append-outside-the-relay.md) — [make 4.3 re-applies its inherited width past a kept MAKEFLAGS append, outside the relay](docs/backlog/scenarios/UX-1843-make-4-3-re-applies-its-inherited-width-past-a-kept-makeflags-append-outside-the-relay.md)
- [UX-1844](docs/backlog/scenarios/UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md) — [a make or a tool below a gated make takes no auth, or the wrong one, and leaves the pool](docs/backlog/scenarios/UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md)
- [UX-1845](docs/backlog/scenarios/UX-1845-an-inactive-gnumakeflags-conditional-holding-a-reference-reads-as-unread.md) — [an inactive GNUMAKEFLAGS conditional holding a reference reads as unread](docs/backlog/scenarios/UX-1845-an-inactive-gnumakeflags-conditional-holding-a-reference-reads-as-unread.md)
- [UX-1846](docs/backlog/scenarios/UX-1846-an-eval-option-carries-a-makeflags-width-the-scan-never-reads.md) — [an eval option carries a MAKEFLAGS width the scan never reads](docs/backlog/scenarios/UX-1846-an-eval-option-carries-a-makeflags-width-the-scan-never-reads.md)
- [UX-1847](docs/backlog/scenarios/UX-1847-an-unread-makeflags-value-beside-an-options-width-is-read-over-the-relay.md) — [an unread MAKEFLAGS value beside an option's width is read over the relay](docs/backlog/scenarios/UX-1847-an-unread-makeflags-value-beside-an-options-width-is-read-over-the-relay.md)
- [UX-1848](docs/backlog/scenarios/UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md) — [where the gate cannot act, a make with a width of its own runs past the pool or stops](docs/backlog/scenarios/UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md)
- [UX-1851](docs/backlog/scenarios/UX-1851-the-make-wrapper-fails-closed-on-a-width-it-cannot-prove.md) — [the make wrapper fails closed on a width it cannot prove](docs/backlog/scenarios/UX-1851-the-make-wrapper-fails-closed-on-a-width-it-cannot-prove.md)
- [UX-1852](docs/backlog/scenarios/UX-1852-a-dropped-makeflags-width-adds-makes-first-word-dash-before-expansion.md) — [a dropped MAKEFLAGS width adds make's first-word dash before expansion](docs/backlog/scenarios/UX-1852-a-dropped-makeflags-width-adds-makes-first-word-dash-before-expansion.md)
- [UX-1858](docs/backlog/scenarios/UX-1858-the-gates-win-read-as-cores-busy-and-peak.md) — [the gate's win, read as cores busy and peak](docs/backlog/scenarios/UX-1858-the-gates-win-read-as-cores-busy-and-peak.md)
- [UX-1913](docs/backlog/scenarios/UX-1913-a-command-line-makeflags-width-is-named-on-4-3-and-4-4-1-and-reads-false-on-4-2-1.md) — [a command-line MAKEFLAGS width is named on 4.3 and 4.4.1 and reads false on 4.2.1](docs/backlog/scenarios/UX-1913-a-command-line-makeflags-width-is-named-on-4-3-and-4-4-1-and-reads-false-on-4-2-1.md)
- [UX-1914](docs/backlog/scenarios/UX-1914-an-unread-makeflags-append-leaves-the-earlier-width-in-the-classifiers-fold.md) — [an unread MAKEFLAGS append leaves the earlier width in the classifier's fold](docs/backlog/scenarios/UX-1914-an-unread-makeflags-append-leaves-the-earlier-width-in-the-classifiers-fold.md)
- [UX-1915](docs/backlog/scenarios/UX-1915-a-gnumakeflags-width-is-named-on-4-2-1-and-a-plus-signed-width-on-4-3-where-make-keeps-the-pool.md) — [a GNUMAKEFLAGS width is named on 4.2.1, and a `-j+8` on 4.3, where make keeps the pool](docs/backlog/scenarios/UX-1915-a-gnumakeflags-width-is-named-on-4-2-1-and-a-plus-signed-width-on-4-3-where-make-keeps-the-pool.md)
- [UX-1916](docs/backlog/scenarios/UX-1916-a-make-escape-in-a-command-line-makeflags-value-is-read-as-a-reference.md) — [a make escape in a command-line MAKEFLAGS value is read as a reference](docs/backlog/scenarios/UX-1916-a-make-escape-in-a-command-line-makeflags-value-is-read-as-a-reference.md)
- [UX-1917](docs/backlog/scenarios/UX-1917-a-reference-in-a-j-value-position-hides-a-width-make-resolves-from-the-same-argv.md) — [a reference in a -j value position hides a width make resolves from the same argv](docs/backlog/scenarios/UX-1917-a-reference-in-a-j-value-position-hides-a-width-make-resolves-from-the-same-argv.md)
- [UX-1918](docs/backlog/scenarios/UX-1918-an-assignment-the-classifier-cannot-read-leaves-the-width-it-replaced.md) — [an assignment the classifier cannot read leaves the width it replaced](docs/backlog/scenarios/UX-1918-an-assignment-the-classifier-cannot-read-leaves-the-width-it-replaced.md)
- [UX-1921](docs/backlog/scenarios/UX-1921-in-the-pid-only-build-with-kcmp-refused-a-raw-clone-fork-childs-opens-are-written-by-no-one.md) — [in the pid-only build with kcmp refused, a raw clone fork child's opens are written by no one](docs/backlog/scenarios/UX-1921-in-the-pid-only-build-with-kcmp-refused-a-raw-clone-fork-childs-opens-are-written-by-no-one.md)
- [UX-1922](docs/backlog/scenarios/UX-1922-an-atfork-child-handlers-open-settles-a-fork-child-into-its-parents-copy-before-the-wrapper-marks-it.md) — [an atfork child handler's open settles a fork child into its parent's copy before the wrapper marks it](docs/backlog/scenarios/UX-1922-an-atfork-child-handlers-open-settles-a-fork-child-into-its-parents-copy-before-the-wrapper-marks-it.md)
- [UX-1923](docs/backlog/scenarios/UX-1923-in-the-pid-only-build-a-daemon-child-records-under-its-parent-once-the-parent-is-gone.md) — [in the pid-only build a daemon child records under its parent once the parent is gone](docs/backlog/scenarios/UX-1923-in-the-pid-only-build-a-daemon-child-records-under-its-parent-once-the-parent-is-gone.md)
- [UX-1924](docs/backlog/scenarios/UX-1924-an-owner-whose-proc-went-unreadable-rewrites-its-whole-window-at-every-leave.md) — [an owner whose /proc went unreadable rewrites its whole window at every leave](docs/backlog/scenarios/UX-1924-an-owner-whose-proc-went-unreadable-rewrites-its-whole-window-at-every-leave.md)
- [UX-1925](docs/backlog/scenarios/UX-1925-a-pid-1-clone-vm-child-that-hides-proc-writes-its-owners-paths-a-second-time.md) — [a pid 1 CLONE_VM child that hides /proc writes its owner's paths a second time](docs/backlog/scenarios/UX-1925-a-pid-1-clone-vm-child-that-hides-proc-writes-its-owners-paths-a-second-time.md)
- [UX-1932](docs/backlog/scenarios/UX-1932-a-relay-that-refuses-its-procfd-auth-runs-make-uncapped.md) — [a relay that refuses a `/proc/self/fd/N` auth still runs make on that pool, with no ceiling](docs/backlog/scenarios/UX-1932-a-relay-that-refuses-its-procfd-auth-runs-make-uncapped.md)
- [UX-1934](docs/backlog/scenarios/UX-1934-the-frozen-escape-classifier-reads-a-wide-make-as-no-escape.md) — [the frozen escape classifier reads a seven-digit make width as no escape, and no twin fixture notices](docs/backlog/scenarios/UX-1934-the-frozen-escape-classifier-reads-a-wide-make-as-no-escape.md)
- [UX-1935](docs/backlog/scenarios/UX-1935-a-status-dump-on-a-full-disk-still-leaves-the-last-runs-file.md) — [a status dump on a nearly full disk can fail where the old write fit, and a later dump still leaves the last run's file](docs/backlog/scenarios/UX-1935-a-status-dump-on-a-full-disk-still-leaves-the-last-runs-file.md)
- [UX-1943](docs/backlog/scenarios/UX-1943-a-status-path-linked-to-dev-stdout-makes-the-dump-raise.md) — [a status path linked to /dev/stdout makes the status dump raise where the old write went into the pipe](docs/backlog/scenarios/UX-1943-a-status-path-linked-to-dev-stdout-makes-the-dump-raise.md)
- [UX-1950](docs/backlog/scenarios/UX-1950-a-signal-after-bga-token-s-own-end-on-a-failed-exec-writes-exit-127-where-the-kernel-says-signal.md) — [a signal after bga-token's own END on a failed exec writes exit=127 where the kernel says signal](docs/backlog/scenarios/UX-1950-a-signal-after-bga-token-s-own-end-on-a-failed-exec-writes-exit-127-where-the-kernel-says-signal.md)
- [UX-1951](docs/backlog/scenarios/UX-1951-a-wrapper-s-zero-second-help-probe-now-counts-as-a-work-process.md) — [a wrapper's zero-second --help probe now counts as a work process](docs/backlog/scenarios/UX-1951-a-wrapper-s-zero-second-help-probe-now-counts-as-a-work-process.md)
- [UX-1952](docs/backlog/scenarios/UX-1952-a-wrapped-lld-that-leaves-by-exit-keeps-no-exit-status.md) — [a wrapped lld that leaves by _exit keeps no exit status](docs/backlog/scenarios/UX-1952-a-wrapped-lld-that-leaves-by-exit-keeps-no-exit-status.md)
- [UX-1955](docs/backlog/scenarios/UX-1955-run-s-own-end-calls-getppid-so-a-filter-that-kills-getppid-sigsys-s-the-token.md) — [run's own END calls getppid, so a filter that kills getppid SIGSYSes the token](docs/backlog/scenarios/UX-1955-run-s-own-end-calls-getppid-so-a-filter-that-kills-getppid-sigsys-s-the-token.md)
- [UX-1956](docs/backlog/scenarios/UX-1956-under-a-close-kill-filter-bga-token-dies-before-its-reap-end-where-main-wrote-one.md) — [under a close KILL filter bga-token dies before its reap END, where main wrote one](docs/backlog/scenarios/UX-1956-under-a-close-kill-filter-bga-token-dies-before-its-reap-end-where-main-wrote-one.md)
- [UX-1971](docs/backlog/scenarios/UX-1971-a-reused-pid-fuses-two-processes-in-the-pairer.md) — [the pairer fuses a START with no END into its pid's next START, so a reused pid joins two processes](docs/backlog/scenarios/UX-1971-a-reused-pid-fuses-two-processes-in-the-pairer.md)
- [UX-2042](docs/backlog/scenarios/UX-2042-the-wrappers-value-reader-bga-make-mf-and-bga-keep-is-deleted-once-the-gates-readings-are-in.md) — [the wrapper's value reader, bga_make_mf and bga_keep, is deleted once the gate's readings are in](docs/backlog/scenarios/UX-2042-the-wrappers-value-reader-bga-make-mf-and-bga-keep-is-deleted-once-the-gates-readings-are-in.md)
- [UX-2044](docs/backlog/scenarios/UX-2044-the-hook-stamps-the-parents-pool-identity-into-each-childs-environment-so-the-classifier-binds-a-relay-by-pipe.md) — [the hook stamps the parent's pool identity into each child's environment, so the classifier binds a relay by pipe identity](docs/backlog/scenarios/UX-2044-the-hook-stamps-the-parents-pool-identity-into-each-childs-environment-so-the-classifier-binds-a-relay-by-pipe.md)
- [UX-2046](docs/backlog/scenarios/UX-2046-poolcontroller-withdraws-only-unread-tokens-so-under-a-saturating-make-the-pool-holds-at-its-seed.md) — [PoolController withdraws only unread tokens, so under a saturating make the pool holds at its seed](docs/backlog/scenarios/UX-2046-poolcontroller-withdraws-only-unread-tokens-so-under-a-saturating-make-the-pool-holds-at-its-seed.md)
- [UX-2047](docs/backlog/scenarios/UX-2047-an-auth-whose-fd-is-closed-on-entry-lets-a-sub-make-run-ungated-and-say-cannot-see-a-parents-pool-the-gate-nev.md) — [an auth whose fd is closed on entry lets a sub-make run ungated, and say() cannot see a parent's pool the gate never saw](docs/backlog/scenarios/UX-2047-an-auth-whose-fd-is-closed-on-entry-lets-a-sub-make-run-ungated-and-say-cannot-see-a-parents-pool-the-gate-nev.md)
- [UX-2048](docs/backlog/scenarios/UX-2048-make-421-parses-the-auth-after-reading-its-makefiles-so-shell-children-inherit-fd-900.md) — [make 4.2.1 parses the auth after reading its makefiles, so `$(shell)` children inherit fd 900](docs/backlog/scenarios/UX-2048-make-421-parses-the-auth-after-reading-its-makefiles-so-shell-children-inherit-fd-900.md)
- [UX-2049](docs/backlog/scenarios/UX-2049-the-attach-relays-tail-lines-vanish-after-quiet-stdio-and-should-go-to-the-ledger.md) — [the attach relay's tail lines vanish after quiet_stdio and should go to the ledger](docs/backlog/scenarios/UX-2049-the-attach-relays-tail-lines-vanish-after-quiet-stdio-and-should-go-to-the-ledger.md)
- [UX-2051](docs/backlog/scenarios/UX-2051-the-probe-hand-off-leaves-residue-a-path-race-an-unreachable-unsetenv-an-unguarded-re-raise-a-silent-nofile-12.md) — [the probe hand-off leaves residue: a path race, an unreachable unsetenv, an unguarded re-raise, a silent nofile-12 loss](docs/backlog/scenarios/UX-2051-the-probe-hand-off-leaves-residue-a-path-race-an-unreachable-unsetenv-an-unguarded-re-raise-a-silent-nofile-12.md)
- [UX-2055](docs/backlog/scenarios/UX-2055-a-make-4-2-1s-shell-child-holds-the-gates-pair-as-it-holds-makes-own-pipe.md) — [a make 4.2.1's `$(shell)` child holds the gate's pair, as it holds make's own pipe](docs/backlog/scenarios/UX-2055-a-make-4-2-1s-shell-child-holds-the-gates-pair-as-it-holds-makes-own-pipe.md)
- [UX-2056](docs/backlog/scenarios/UX-2056-make-makeflags-j2-on-a-4-2-1s-argv-makes-its-sub-make-a-j2-master-whose-plain-lines-hold-900.md) — [`make MAKEFLAGS=-j2` on a 4.2.1's argv makes its sub-make a -j2 master whose plain lines hold 900](docs/backlog/scenarios/UX-2056-make-makeflags-j2-on-a-4-2-1s-argv-makes-its-sub-make-a-j2-master-whose-plain-lines-hold-900.md)
- [UX-2057](docs/backlog/scenarios/UX-2057-on-4-2-and-4-3-the-relays-fifo-proc-self-fd-700-source-reaches-plain-lines-unnamed-after-the-rewrite.md) — [on 4.2 and 4.3 the relay's `fifo:/proc/self/fd/700` source reaches plain lines unnamed after the rewrite](docs/backlog/scenarios/UX-2057-on-4-2-and-4-3-the-relays-fifo-proc-self-fd-700-source-reaches-plain-lines-unnamed-after-the-rewrite.md)
- [UX-2058](docs/backlog/scenarios/UX-2058-bga-token-relay-n-hands-its-child-make-the-top-makes-own-pipe-unnamed.md) — [`bga-token relay N --` hands its child make the top make's own pipe, unnamed](docs/backlog/scenarios/UX-2058-bga-token-relay-n-hands-its-child-make-the-top-makes-own-pipe-unnamed.md)
- [UX-2061](docs/backlog/scenarios/UX-2061-a-sandbox-under-a-ceiling-keeps-every-slot-change-until-it-is-emitted.md) — [a sandbox under a ceiling keeps every slot change until it is emitted](docs/backlog/scenarios/UX-2061-a-sandbox-under-a-ceiling-keeps-every-slot-change-until-it-is-emitted.md)
- [UX-2080](docs/backlog/scenarios/UX-2080-a-tagged-twins-vault-hold-is-closed-unpaid-by-its-elements-exit.md) — [a tagged twin's vault hold is closed unpaid by its element's exit](docs/backlog/scenarios/UX-2080-a-tagged-twins-vault-hold-is-closed-unpaid-by-its-elements-exit.md)
- [UX-2081](docs/backlog/scenarios/UX-2081-a-late-tagged-row-is-refunded-twice.md) — [a late tagged row is refunded twice](docs/backlog/scenarios/UX-2081-a-late-tagged-row-is-refunded-twice.md)
- [UX-2082](docs/backlog/scenarios/UX-2082-the-harnesss-zombie-oracle-is-keyed-by-pid.md) — [the harness's zombie oracle is keyed by pid](docs/backlog/scenarios/UX-2082-the-harnesss-zombie-oracle-is-keyed-by-pid.md)
- [UX-2084](docs/backlog/scenarios/UX-2084-a-refused-closed-row-splits-the-readers.md) — [a refused `closed` row splits the readers](docs/backlog/scenarios/UX-2084-a-refused-closed-row-splits-the-readers.md)
- [UX-2085](docs/backlog/scenarios/UX-2085-an-unstamped-holders-reused-pid-reads-alive-at-the-final-read.md) — [an unstamped holder's reused pid reads alive at the final read](docs/backlog/scenarios/UX-2085-an-unstamped-holders-reused-pid-reads-alive-at-the-final-read.md)
- [UX-2086](docs/backlog/scenarios/UX-2086-an-interrupt-between-the-audits-refund-and-its-booking-refunds-twice.md) — [an interrupt between the audit's refund and its booking refunds twice](docs/backlog/scenarios/UX-2086-an-interrupt-between-the-audits-refund-and-its-booking-refunds-twice.md)
- [UX-2191](docs/backlog/scenarios/UX-2191-the-captures-held-invocations-reach-the-report-under-a-guard.md) — [the capture's held invocations reach the report under a guard](docs/backlog/scenarios/UX-2191-the-captures-held-invocations-reach-the-report-under-a-guard.md)
- [UX-2192](docs/backlog/scenarios/UX-2192-a-capture-with-no-build-roots-says-it-credits-by-short-name.md) — [a capture with no build roots says it credits by short name](docs/backlog/scenarios/UX-2192-a-capture-with-no-build-roots-says-it-credits-by-short-name.md)
- [UX-2350](docs/backlog/scenarios/UX-2350-a-tick-that-outlives-stops-join-books-after-the-final-row.md) — [a tick that outlives stop's join books a move after the final row](docs/backlog/scenarios/UX-2350-a-tick-that-outlives-stops-join-books-after-the-final-row.md)
- [UX-2351](docs/backlog/scenarios/UX-2351-bst-s-children-inherit-the-patch-s-env.md) — [bst's children inherit BGA_BST_PATCH and BGA_BST_PATCH_LEDGER](docs/backlog/scenarios/UX-2351-bst-s-children-inherit-the-patch-s-env.md)
- [UX-2352](docs/backlog/scenarios/UX-2352-a-shim-row-lost-to-a-full-filesystem-leaves-no-unrecorded-mark.md) — [a shim row lost to a full filesystem leaves no unrecorded mark](docs/backlog/scenarios/UX-2352-a-shim-row-lost-to-a-full-filesystem-leaves-no-unrecorded-mark.md)
- [UX-2353](docs/backlog/scenarios/UX-2353-joined-load-re-reads-the-whole-decisions-file-every-tick.md) — [joined_load re-reads the whole decisions file every tick](docs/backlog/scenarios/UX-2353-joined-load-re-reads-the-whole-decisions-file-every-tick.md)
- [UX-2430](docs/backlog/scenarios/UX-2430-bsts-fetch-threads-deadlock-in-grpc-after-a-ctrl-c-early-in-the-build.md) — [bst's fetch threads deadlock in grpc after a Ctrl-C early in the build](docs/backlog/scenarios/UX-2430-bsts-fetch-threads-deadlock-in-grpc-after-a-ctrl-c-early-in-the-build.md)
- [UX-2433](docs/backlog/scenarios/UX-2433-two-pool-books-read-too-softly-a-dropped-put-under-k-and-a-ticket-count-after-an-oserror.md) — [two pool books read too softly: a dropped `_put` under K, and a ticket count after an OSError](docs/backlog/scenarios/UX-2433-two-pool-books-read-too-softly-a-dropped-put-under-k-and-a-ticket-count-after-an-oserror.md)
- [UX-2434](docs/backlog/scenarios/UX-2434-a-show-descendant-that-hops-or-calls-setsid-escapes-the-session-sweep.md) — [a show descendant that hops or calls setsid escapes the session sweep, which has no wall bound](docs/backlog/scenarios/UX-2434-a-show-descendant-that-hops-or-calls-setsid-escapes-the-session-sweep.md)
- [UX-2804](docs/backlog/scenarios/UX-2804-a-ctrl-c-as-a-script-starts-a-step-waits-out-the-grace.md) — [a Ctrl-C as a script starts a long step waits out the grace](docs/backlog/scenarios/UX-2804-a-ctrl-c-as-a-script-starts-a-step-waits-out-the-grace.md)
- [UX-2820](docs/backlog/scenarios/UX-2820-a-bst-that-catches-the-signal-and-exits-by-itself-reads-unbalanced.md) — [a bst that catches the signal and exits by itself still reads unbalanced](docs/backlog/scenarios/UX-2820-a-bst-that-catches-the-signal-and-exits-by-itself-reads-unbalanced.md)
- [UX-2821](docs/backlog/scenarios/UX-2821-a-client-that-takes-between-the-finals-count-and-its-read-counts-twice.md) — [a client that takes between the final row's vault count and its ledger read is counted twice](docs/backlog/scenarios/UX-2821-a-client-that-takes-between-the-finals-count-and-its-read-counts-twice.md)
- [UX-2980](docs/backlog/scenarios/UX-2980-a-token-left-for-a-build-is-withdrawn-while-bst-is-busy.md) — [a token left for a build is withdrawn while bst is busy](docs/backlog/scenarios/UX-2980-a-token-left-for-a-build-is-withdrawn-while-bst-is-busy.md)
- [UX-2981](docs/backlog/scenarios/UX-2981-the-waiting-byte-stays-up-after-bst-terminates.md) — [the waiting byte stays up after bst terminates](docs/backlog/scenarios/UX-2981-the-waiting-byte-stays-up-after-bst-terminates.md)
- [UX-2982](docs/backlog/scenarios/UX-2982-a-relay-competes-late-when-make-returns-a-copy.md) — [a relay competes late when make returns a copy in between](docs/backlog/scenarios/UX-2982-a-relay-competes-late-when-make-returns-a-copy.md)
- [UX-3001](docs/backlog/scenarios/UX-3001-a-refusal-nobody-in-its-sandbox-follows-is-never-said.md) — [a refused record that no later process of its sandbox follows is never said](docs/backlog/scenarios/UX-3001-a-refusal-nobody-in-its-sandbox-follows-is-never-said.md)
- [UX-3066](docs/backlog/scenarios/UX-3066-a-plain-make-a-recipe-interrupts-keeps-its-pool-tokens.md) — [a plain `make` that a recipe interrupts keeps the pool tokens it held](docs/backlog/scenarios/UX-3066-a-plain-make-a-recipe-interrupts-keeps-its-pool-tokens.md)
- [UX-3086](docs/backlog/scenarios/UX-3086-the-doctor-says-auto-traces-the-census-elements-alone.md) — [the doctor says auto pays for ptrace on the census's elements alone](docs/backlog/scenarios/UX-3086-the-doctor-says-auto-traces-the-census-elements-alone.md)
- [UX-3089](docs/backlog/scenarios/UX-3089-a-filter-that-kills-close-of-minus-one-ends-the-program.md) — [a filter that kills `close(-1)` ends the program under capture](docs/backlog/scenarios/UX-3089-a-filter-that-kills-close-of-minus-one-ends-the-program.md)
- [UX-3102](docs/backlog/scenarios/UX-3102-processes-on-one-storage-refuse-each-others-opens.md) — [processes on one storage refuse each other's opens](docs/backlog/scenarios/UX-3102-processes-on-one-storage-refuse-each-others-opens.md)
- [UX-3103](docs/backlog/scenarios/UX-3103-two-jumps-from-deeper-frames-refuse-a-threads-later-blocks.md) — [two jumps from deeper frames refuse a thread's later blocks](docs/backlog/scenarios/UX-3103-two-jumps-from-deeper-frames-refuse-a-threads-later-blocks.md)
- [UX-3160](docs/backlog/scenarios/UX-3160-under-our-pool-script-a-command-starts-with-signals-the-real-one-resets.md) — [under our `jobserver_pool.py` a command starts with signals the real script resets](docs/backlog/scenarios/UX-3160-under-our-pool-script-a-command-starts-with-signals-the-real-one-resets.md)
- [UX-3162](docs/backlog/scenarios/UX-3162-a-tool-ended-by-a-signal-under-bga-token-is-reported-as-an-exit.md) — [a tool ended by a signal under `bga-token run` is reported as an ordinary exit](docs/backlog/scenarios/UX-3162-a-tool-ended-by-a-signal-under-bga-token-is-reported-as-an-exit.md)
- [UX-3293](docs/backlog/scenarios/UX-3293-the-opens-reader-pays-per-process-and-per-staged-file.md) — [the opens reader pays per process and per staged file](docs/backlog/scenarios/UX-3293-the-opens-reader-pays-per-process-and-per-staged-file.md)
- [UX-3390](docs/backlog/scenarios/UX-3390-the-relays-observed-peak-reads-one-under-the-tools.md) — [the observed peak test reads 15 against 16 in a few runs of forty](docs/backlog/scenarios/UX-3390-the-relays-observed-peak-reads-one-under-the-tools.md)
- [UX-3520](docs/backlog/scenarios/UX-3520-a-closed-terminal-holds-a-script-capture-for-the-grace.md) — [a terminal that closes holds a script's capture for the grace](docs/backlog/scenarios/UX-3520-a-closed-terminal-holds-a-script-capture-for-the-grace.md)
- [UX-3540](docs/backlog/scenarios/UX-3540-a-cargo-told-one-job-in-another-kinds-element-is-widened-by-the-pool.md) — [a cargo told one job in another kind's element is widened by the pool](docs/backlog/scenarios/UX-3540-a-cargo-told-one-job-in-another-kinds-element-is-widened-by-the-pool.md)
- [UX-3580](docs/backlog/scenarios/UX-3580-a-sandbox-with-one-record-missing-leaves-a-false-never-read.md) — [a sandbox with its row or its trace missing leaves a dependency "never read"](docs/backlog/scenarios/UX-3580-a-sandbox-with-one-record-missing-leaves-a-false-never-read.md)
- [UX-3581](docs/backlog/scenarios/UX-3581-a-sandbox-no-log-describes-is-named-by-elimination.md) — [a sandbox no log describes is named after the one element whose log was cut](docs/backlog/scenarios/UX-3581-a-sandbox-no-log-describes-is-named-by-elimination.md)
- [UX-3582](docs/backlog/scenarios/UX-3582-a-short-tag-of-two-elements-names-one-of-them.md) — [a short tag that two elements share is taken for the name of one](docs/backlog/scenarios/UX-3582-a-short-tag-of-two-elements-names-one-of-them.md)
- [UX-3660](docs/backlog/scenarios/UX-3660-a-make-by-path-the-gate-cannot-reach-stops-or-runs-past-the-pool.md) — [a make by absolute path the gate cannot reach stops, or runs past the pool](docs/backlog/scenarios/UX-3660-a-make-by-path-the-gate-cannot-reach-stops-or-runs-past-the-pool.md)
- [UX-3661](docs/backlog/scenarios/UX-3661-a-relayed-make-splits-a-value-that-spells-a-switch.md) — [a relayed make splits a MAKEFLAGS value that spells a switch](docs/backlog/scenarios/UX-3661-a-relayed-make-splits-a-value-that-spells-a-switch.md)
- [UX-3662](docs/backlog/scenarios/UX-3662-a-width-in-a-makefile-below-a-j1-make-runs-beside-the-pool.md) — [a width a Makefile sets below a `-j1` make runs beside the pool](docs/backlog/scenarios/UX-3662-a-width-in-a-makefile-below-a-j1-make-runs-beside-the-pool.md)
- [UX-3663](docs/backlog/scenarios/UX-3663-a-width-behind-the-pools-word-outlives-a-j1-on-make-421.md) — [on make 4.2.1 a width behind the pool's word outlives `make MAKEFLAGS=-j1`](docs/backlog/scenarios/UX-3663-a-width-behind-the-pools-word-outlives-a-j1-on-make-421.md)
- [UX-3664](docs/backlog/scenarios/UX-3664-the-gate-misreads-a-make-started-in-a-way-nobody-starts-one.md) — [the gate misreads a make started in a way nobody starts one](docs/backlog/scenarios/UX-3664-the-gate-misreads-a-make-started-in-a-way-nobody-starts-one.md)
- [UX-3665](docs/backlog/scenarios/UX-3665-a-wrapper-takes-another-programs-name-or-descriptor-for-the-pools.md) — [a wrapper takes another program's name or descriptor for the pool's](docs/backlog/scenarios/UX-3665-a-wrapper-takes-another-programs-name-or-descriptor-for-the-pools.md)
- [UX-3666](docs/backlog/scenarios/UX-3666-a-make-fails-when-the-ledgers-disk-fills-while-it-runs.md) — [a relayed make that built everything ends with rc 1 when the ledger's disk fills while it runs](docs/backlog/scenarios/UX-3666-a-make-fails-when-the-ledgers-disk-fills-while-it-runs.md)
- [UX-3667](docs/backlog/scenarios/UX-3667-an-open-was-missing-from-the-log-once-with-two-processes-on-one-storage.md) — [an open was missing from the log once, with two processes on one storage](docs/backlog/scenarios/UX-3667-an-open-was-missing-from-the-log-once-with-two-processes-on-one-storage.md)
- [UX-3668](docs/backlog/scenarios/UX-3668-a-line-the-token-client-says-holds-the-build-while-stderr-has-no-room.md) — [a line the token client says holds the build while stderr has no room](docs/backlog/scenarios/UX-3668-a-line-the-token-client-says-holds-the-build-while-stderr-has-no-room.md)
- [UX-3723](docs/backlog/scenarios/UX-3723-extract-blames-the-log-of-a-build-that-bst-refused.md) — [`bga extract` blames the log of a build that `bst` refused to start](docs/backlog/scenarios/UX-3723-extract-blames-the-log-of-a-build-that-bst-refused.md)
- [UX-3744](docs/backlog/scenarios/UX-3744-the-host-series-has-no-disk-and-no-stolen-time.md) — [the host samples hold no disk activity and no stolen CPU time](docs/backlog/scenarios/UX-3744-the-host-series-has-no-disk-and-no-stolen-time.md)
- [UX-3752](docs/backlog/scenarios/UX-3752-a-capture-that-did-not-finish-leaves-or-mixes-files.md) — [a capture that is refused, stopped or repeated leaves its folder with files of another build](docs/backlog/scenarios/UX-3752-a-capture-that-did-not-finish-leaves-or-mixes-files.md)
- [UX-3771](docs/backlog/scenarios/UX-3771-a-capture-says-nothing-or-the-wrong-thing-about-what-it-did.md) — [a capture says nothing, or the wrong thing, about what it did](docs/backlog/scenarios/UX-3771-a-capture-says-nothing-or-the-wrong-thing-about-what-it-did.md)
- [UX-3772](docs/backlog/scenarios/UX-3772-a-capture-or-a-refusal-waits-for-ever-on-a-file-that-nobody-reads.md) — [a capture or a refusal waits for ever on a file that nobody reads](docs/backlog/scenarios/UX-3772-a-capture-or-a-refusal-waits-for-ever-on-a-file-that-nobody-reads.md)
- [UX-3773](docs/backlog/scenarios/UX-3773-a-ctrl-c-or-a-closed-terminal-is-lost-doubled-or-held-for-the-whole-grace.md) — [a Ctrl-C or a closed terminal is lost, doubled or held for the whole grace](docs/backlog/scenarios/UX-3773-a-ctrl-c-or-a-closed-terminal-is-lost-doubled-or-held-for-the-whole-grace.md)
- [UX-3774](docs/backlog/scenarios/UX-3774-a-signal-leaves-a-directory-a-mount-or-a-process-behind.md) — [a signal leaves a directory, a mount or a process behind](docs/backlog/scenarios/UX-3774-a-signal-leaves-a-directory-a-mount-or-a-process-behind.md)
- [UX-3779](docs/backlog/scenarios/UX-3779-a-pool-that-cannot-start-ends-the-capture-before-its-build.md) — [a pool that cannot start ends the capture before its build](docs/backlog/scenarios/UX-3779-a-pool-that-cannot-start-ends-the-capture-before-its-build.md)
- [UX-3780](docs/backlog/scenarios/UX-3780-the-reports-log-read-slowed-since-round-178.md) — [the report's log read slowed by half since round 178](docs/backlog/scenarios/UX-3780-the-reports-log-read-slowed-since-round-178.md)
- [UX-3781](docs/backlog/scenarios/UX-3781-the-pool-escape-reader-reads-the-whole-raw-log-again.md) — [the pool-escape reader reads the whole raw log again, on one core](docs/backlog/scenarios/UX-3781-the-pool-escape-reader-reads-the-whole-raw-log-again.md)
- [UX-3782](docs/backlog/scenarios/UX-3782-the-reports-memory-at-2m-processes-tripled-since-round-178.md) — [the report's memory at 2M processes nearly tripled since round 178, and nothing watches it](docs/backlog/scenarios/UX-3782-the-reports-memory-at-2m-processes-tripled-since-round-178.md)
- [UX-3783](docs/backlog/scenarios/UX-3783-two-command-line-makeflags-words-run-past-the-pool-with-the-gate-on.md) — [two command-line MAKEFLAGS words run past the pool with the gate loaded](docs/backlog/scenarios/UX-3783-two-command-line-makeflags-words-run-past-the-pool-with-the-gate-on.md)
- [UX-3800](docs/backlog/scenarios/UX-3800-a-script-capture-as-root-takes-the-machines-dev-stdout.md) — [a script's capture with `--wrapped-log /dev/stdout` takes that name from the machine](docs/backlog/scenarios/UX-3800-a-script-capture-as-root-takes-the-machines-dev-stdout.md)
- [UX-3920](docs/backlog/scenarios/UX-3920-a-make-that-borrows-idle-tokens-is-named-a-pool-escape.md) — [a make that borrows idle tokens is named a pool escape](docs/backlog/scenarios/UX-3920-a-make-that-borrows-idle-tokens-is-named-a-pool-escape.md)
- [UX-3921](docs/backlog/scenarios/UX-3921-a-make-that-lost-its-pool-and-ran-one-job-is-named-an-escape.md) — [a make that lost its pool and ran one job is named a pool escape](docs/backlog/scenarios/UX-3921-a-make-that-lost-its-pool-and-ran-one-job-is-named-an-escape.md)
- [UX-3923](docs/backlog/scenarios/UX-3923-the-report-does-not-say-which-makes-lost-the-pool.md) — [the report does not say which makes lost the pool](docs/backlog/scenarios/UX-3923-the-report-does-not-say-which-makes-lost-the-pool.md)
- [UX-3960](docs/backlog/scenarios/UX-3960-a-line-a-wrapper-or-the-gate-says-holds-the-build-while-stderr-has-no-room.md) — [a line a wrapper or the gate says holds the build while stderr has no room](docs/backlog/scenarios/UX-3960-a-line-a-wrapper-or-the-gate-says-holds-the-build-while-stderr-has-no-room.md)
- [UX-3961](docs/backlog/scenarios/UX-3961-a-capture-stops-or-misleads-at-the-edges-of-the-build.md) — [a capture stops, or says the wrong thing, just before its build starts and just after it ends](docs/backlog/scenarios/UX-3961-a-capture-stops-or-misleads-at-the-edges-of-the-build.md)
- [UX-4120](docs/backlog/scenarios/UX-4120-the-pilot-kit-mixes-up-jobs-that-share-a-machine.md) — [the pilot kit mixes up jobs that share a machine](docs/backlog/scenarios/UX-4120-the-pilot-kit-mixes-up-jobs-that-share-a-machine.md)

**viewer**

- [UX-1685](docs/backlog/scenarios/UX-1685-the-viewer-has-no-marker-for-compares-host-speed-and-different-work-verdicts.md) — [the viewer has no marker for compare's host_speed and different_work verdicts](docs/backlog/scenarios/UX-1685-the-viewer-has-no-marker-for-compares-host-speed-and-different-work-verdicts.md)
- [UX-2000](docs/backlog/scenarios/UX-2000-the-page-offers-a-perfetto-hand-off-with-no-timeline-behind-it.md) — [the page offers a Perfetto hand-off with no timeline behind it](docs/backlog/scenarios/UX-2000-the-page-offers-a-perfetto-hand-off-with-no-timeline-behind-it.md)
- [UX-2937](docs/backlog/scenarios/UX-2937-the-perfetto-refusal-blames-a-plane-the-timeline-does-not-need.md) — [the Perfetto refusal blames a plane the timeline does not need](docs/backlog/scenarios/UX-2937-the-perfetto-refusal-blames-a-plane-the-timeline-does-not-need.md)
- [UX-2942](docs/backlog/scenarios/UX-2942-load-and-lost-core-seconds-print-a-times-sign.md) — [load and lost core-seconds print a times sign](docs/backlog/scenarios/UX-2942-load-and-lost-core-seconds-print-a-times-sign.md)
- [UX-3742](docs/backlog/scenarios/UX-3742-the-page-does-not-say-who-held-or-waited-for-a-job-slot.md) — [the page does not say who held a job slot or who waited for one](docs/backlog/scenarios/UX-3742-the-page-does-not-say-who-held-or-waited-for-a-job-slot.md)

**store**

- [UX-3740](docs/backlog/scenarios/UX-3740-a-viewed-bundle-leaves-its-copy-when-the-viewer-is-ended.md) — [`bga view` on a bundle leaves its unpacked copy behind when a signal ends it](docs/backlog/scenarios/UX-3740-a-viewed-bundle-leaves-its-copy-when-the-viewer-is-ended.md)
- [UX-3743](docs/backlog/scenarios/UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md) — [the snapshot store is not read at hundreds of builds a day](docs/backlog/scenarios/UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)
- [UX-4001](docs/backlog/scenarios/UX-4001-a-band-from-bundles-unpacks-every-bundle.md) — [a band read from a tree of bundles unpacks every bundle to use ten](docs/backlog/scenarios/UX-4001-a-band-from-bundles-unpacks-every-bundle.md)
- [UX-4002](docs/backlog/scenarios/UX-4002-older-than-counts-from-the-files-date.md) — [`prune --older-than` counts from the directory's date, not the capture's](docs/backlog/scenarios/UX-4002-older-than-counts-from-the-files-date.md)
- [UX-4003](docs/backlog/scenarios/UX-4003-prune-deletes-a-capture-its-own-command-still-reads.md) — [`prune` deletes a capture, or its baseline, while `bga snapshot` is still reading it](docs/backlog/scenarios/UX-4003-prune-deletes-a-capture-its-own-command-still-reads.md)
- [UX-4004](docs/backlog/scenarios/UX-4004-a-store-with-nights-and-reviews-is-judged-as-one-population.md) — [the trend and an element's history judge nights and reviews as one population](docs/backlog/scenarios/UX-4004-a-store-with-nights-and-reviews-is-judged-as-one-population.md)
- [UX-4005](docs/backlog/scenarios/UX-4005-each-answer-reads-the-whole-store.md) — [every analysis, comparison and page reads each run in the store](docs/backlog/scenarios/UX-4005-each-answer-reads-the-whole-store.md)
- [UX-4006](docs/backlog/scenarios/UX-4006-a-capture-in-progress-is-listed-as-one-that-built-nothing.md) — [a capture in progress is listed as a build that produced nothing](docs/backlog/scenarios/UX-4006-a-capture-in-progress-is-listed-as-one-that-built-nothing.md)
- [UX-4007](docs/backlog/scenarios/UX-4007-a-capture-does-not-say-which-release-it-is-of.md) — [a capture does not say which release it is of](docs/backlog/scenarios/UX-4007-a-capture-does-not-say-which-release-it-is-of.md)
- [UX-4009](docs/backlog/scenarios/UX-4009-an-element-with-no-cpu-time-stops-the-anonymized-export.md) — [an element whose CPU time was not measured stops the anonymized export](docs/backlog/scenarios/UX-4009-an-element-with-no-cpu-time-stops-the-anonymized-export.md)
- [UX-4021](docs/backlog/scenarios/UX-4021-prune-does-not-keep-what-the-next-build-of-a-class-is-judged-by.md) — [prune does not keep the build that the next one of a class or kind would be judged by](docs/backlog/scenarios/UX-4021-prune-does-not-keep-what-the-next-build-of-a-class-is-judged-by.md)

**guards**

- [UX-1383](docs/backlog/scenarios/UX-1383-a-dependabot-pip-pr-arrives-with-its-lock.md) — [a dependabot pip pull request arrives with its lock](docs/backlog/scenarios/UX-1383-a-dependabot-pip-pr-arrives-with-its-lock.md)
- [UX-1686](docs/backlog/scenarios/UX-1686-the-capacity-hint-test-builds-its-pool-by-hand.md) — [the capacity-hint test builds its pool by hand, so it can drift from the cli's](docs/backlog/scenarios/UX-1686-the-capacity-hint-test-builds-its-pool-by-hand.md)
- [UX-1760](docs/backlog/scenarios/UX-1760-the-claims-register-does-not-see-a-two-part-version.md) — [the claims register does not see a two-part version, and two behaviour claims in `tools/` use one](docs/backlog/scenarios/UX-1760-the-claims-register-does-not-see-a-two-part-version.md)
- [UX-1795](docs/backlog/scenarios/UX-1795-codex-reviews-lists-four-of-the-merge-hooks-printing-commands-and-three-of-its-seven-executors.md) — [`codex-reviews.md` lists four of the merge hook's printing commands and three of its seven executors, by hand](docs/backlog/scenarios/UX-1795-codex-reviews-lists-four-of-the-merge-hooks-printing-commands-and-three-of-its-seven-executors.md)
- [UX-1830](docs/backlog/scenarios/UX-1830-dev-env-check-reds-in-every-worktree.md) — [dev_env_check.py reds in every agent worktree because bga resolves to the main checkout](docs/backlog/scenarios/UX-1830-dev-env-check-reds-in-every-worktree.md)
- [UX-1882](docs/backlog/scenarios/UX-1882-the-harness-s-after-write-interrupt-and-its-open-site-requests-fault-have-no-guard-that-reds-when-removed.md) — [the harness's after-write interrupt and its open-site requests fault have no guard that reds when removed](docs/backlog/scenarios/UX-1882-the-harness-s-after-write-interrupt-and-its-open-site-requests-fault-have-no-guard-that-reds-when-removed.md)
- [UX-1883](docs/backlog/scenarios/UX-1883-the-harness-lands-a-before-write-interrupt-inside-send-home-where-production-defers-the-signal-past-the-booking.md) — [the harness lands a before-write interrupt inside `_send_home`, where production defers the signal past the booking](docs/backlog/scenarios/UX-1883-the-harness-lands-a-before-write-interrupt-inside-send-home-where-production-defers-the-signal-past-the-booking.md)
- [UX-2052](docs/backlog/scenarios/UX-2052-five-guard-gaps-from-round-213-a-pid-guard-with-no-cell-a-silent-701-fallback-a-stall-cell-a-timing-sensitive.md) — [five guard gaps from round 213: a pid guard with no cell, a silent 701 fallback, a stall cell, a timing-sensitive chain walk, a wording-only check](docs/backlog/scenarios/UX-2052-five-guard-gaps-from-round-213-a-pid-guard-with-no-cell-a-silent-701-fallback-a-stall-cell-a-timing-sensitive.md)
- [UX-2412](docs/backlog/scenarios/UX-2412-bst-tests-runs-the-whole-suite-twice-more-on-every-pull-request.md) — [bst-tests runs the whole suite twice more on every pull request](docs/backlog/scenarios/UX-2412-bst-tests-runs-the-whole-suite-twice-more-on-every-pull-request.md)
- [UX-2470](docs/backlog/scenarios/UX-2470-the-size-ledger-is-a-seventh-register-every-lane-rewrites.md) — [the size ledger is a seventh register every lane rewrites](docs/backlog/scenarios/UX-2470-the-size-ledger-is-a-seventh-register-every-lane-rewrites.md)
- [UX-2553](docs/backlog/scenarios/UX-2553-fourteen-readers-end-at-no-data-in-the-strangers-guard.md) — [fourteen readers end at "no data" in the stranger's guard](docs/backlog/scenarios/UX-2553-fourteen-readers-end-at-no-data-in-the-strangers-guard.md)
- [UX-3295](docs/backlog/scenarios/UX-3295-a-red-stop-bound-names-makes-slow-calls-and-not-the-relays.md) — [a red stop bound names make's slow calls and not the relay's](docs/backlog/scenarios/UX-3295-a-red-stop-bound-names-makes-slow-calls-and-not-the-relays.md)
- [UX-3330](docs/backlog/scenarios/UX-3330-an-interrupt-between-two-polls-does-not-name-the-stuck-reader.md) — [an interrupt between two polls of a stuck pipe does not name the reader, nor mute the stream](docs/backlog/scenarios/UX-3330-an-interrupt-between-two-polls-does-not-name-the-stuck-reader.md)
- [UX-3381](docs/backlog/scenarios/UX-3381-the-weekly-mutation-run-reads-no-mutant-of-the-largest-modules.md) — [the weekly mutation run reads no mutant of the largest modules](docs/backlog/scenarios/UX-3381-the-weekly-mutation-run-reads-no-mutant-of-the-largest-modules.md)
- [UX-3382](docs/backlog/scenarios/UX-3382-a-lab-cell-asks-for-a-start-lag-under-half-a-second-on-any-host.md) — [a lab cell asks for a start lag under 500 ms, and a loaded runner took 539](docs/backlog/scenarios/UX-3382-a-lab-cell-asks-for-a-start-lag-under-half-a-second-on-any-host.md)
- [UX-3708](docs/backlog/scenarios/UX-3708-the-hand-over-cell-is-red-again-below-five-tokens.md) — [the hand-over cell is red again: the builds held 4 of 7 tokens](docs/backlog/scenarios/UX-3708-the-hand-over-cell-is-red-again-below-five-tokens.md)
- [UX-3726](docs/backlog/scenarios/UX-3726-a-lab-test-judges-a-run-the-harness-refused.md) — [a lab test judges a run that the harness refused, so a stalled meter reads as a shared cache](docs/backlog/scenarios/UX-3726-a-lab-test-judges-a-run-the-harness-refused.md)
- [UX-3749](docs/backlog/scenarios/UX-3749-the-tier-targets-select-tests-that-need-root.md) — [the tier targets select the tests that need root](docs/backlog/scenarios/UX-3749-the-tier-targets-select-tests-that-need-root.md)
- [UX-3750](docs/backlog/scenarios/UX-3750-a-red-main-does-not-name-the-closed-row-its-test-guards.md) — [a red main does not name the closed row whose guard failed](docs/backlog/scenarios/UX-3750-a-red-main-does-not-name-the-closed-row-its-test-guards.md)
- [UX-3751](docs/backlog/scenarios/UX-3751-three-lists-of-waiting-findings-have-no-one-review.md) — [repeated and related Lows are not grouped, and a repeat is promoted only to a Low](docs/backlog/scenarios/UX-3751-three-lists-of-waiting-findings-have-no-one-review.md)
- [UX-3820](docs/backlog/scenarios/UX-3820-the-daily-timing-job-blames-a-file-for-a-build-other-files-share.md) — [the daily timing job blames a file for a build that other files share](docs/backlog/scenarios/UX-3820-the-daily-timing-job-blames-a-file-for-a-build-other-files-share.md)
- [UX-3821](docs/backlog/scenarios/UX-3821-the-small-tier-is-again-at-half-its-bound.md) — [the small tier is again at half its bound](docs/backlog/scenarios/UX-3821-the-small-tier-is-again-at-half-its-bound.md)
- [UX-3826](docs/backlog/scenarios/UX-3826-a-spinners-wait-was-held-against-the-schedulers-share.md) — [the short spinners' wait was held against the scheduler's share](docs/backlog/scenarios/UX-3826-a-spinners-wait-was-held-against-the-schedulers-share.md)
- [UX-3827](docs/backlog/scenarios/UX-3827-three-lab-cells-read-a-run-its-meter-never-answered.md) — [three lab cells read a run that its meter never answered](docs/backlog/scenarios/UX-3827-three-lab-cells-read-a-run-its-meter-never-answered.md)
- [UX-3828](docs/backlog/scenarios/UX-3828-two-tests-count-on-a-64-kb-pipe-that-the-suite-uses-up.md) — [two tests count on a 64 KB pipe that the suite itself uses up](docs/backlog/scenarios/UX-3828-two-tests-count-on-a-64-kb-pipe-that-the-suite-uses-up.md)
- [UX-3980](docs/backlog/scenarios/UX-3980-the-report-budget-read-memory-that-was-not-the-reports-once.md) — [the report's memory budget was read 854 bytes a process too high, once](docs/backlog/scenarios/UX-3980-the-report-budget-read-memory-that-was-not-the-reports-once.md)
- [UX-4040](docs/backlog/scenarios/UX-4040-a-signal-just-before-the-wait-is-heard-at-its-end.md) — [a signal that lands just before a capture's wait is heard at the end of it](docs/backlog/scenarios/UX-4040-a-signal-just-before-the-wait-is-heard-at-its-end.md)
- [UX-4100](docs/backlog/scenarios/UX-4100-one-mutant-that-loops-takes-the-weekly-runs-machine.md) — [one mutant that loops takes the weekly mutation run's machine](docs/backlog/scenarios/UX-4100-one-mutant-that-loops-takes-the-weekly-runs-machine.md)
- [UX-4101](docs/backlog/scenarios/UX-4101-the-red-ledger-has-recorded-no-red-file.md) — [the red ledger has recorded no red file since it was written](docs/backlog/scenarios/UX-4101-the-red-ledger-has-recorded-no-red-file.md)
- [UX-4140](docs/backlog/scenarios/UX-4140-the-pilot-kit-has-not-run-on-a-real-projects-changes.md) — [the pilot kit has not run on a real project's changes, so nothing says when it may fail a job](docs/backlog/scenarios/UX-4140-the-pilot-kit-has-not-run-on-a-real-projects-changes.md)
- [UX-4141](docs/backlog/scenarios/UX-4141-an-enforcing-pilot-fails-a-job-by-the-rule-the-band-refuses-to-fall-back-on.md) — [an enforcing pilot fails a job by the 1% rule that the band refuses to fall back on](docs/backlog/scenarios/UX-4141-an-enforcing-pilot-fails-a-job-by-the-rule-the-band-refuses-to-fall-back-on.md)
- [UX-4180](docs/backlog/scenarios/UX-4180-a-make-signalled-while-it-starts-a-job-aborts.md) — [a test signals make while it starts a job, and make aborts](docs/backlog/scenarios/UX-4180-a-make-signalled-while-it-starts-a-job-aborts.md)
- [UX-4181](docs/backlog/scenarios/UX-4181-a-red-the-same-code-did-not-have-is-not-filed.md) — [a red on main that the same code did not have is not filed as unstable](docs/backlog/scenarios/UX-4181-a-red-the-same-code-did-not-have-is-not-filed.md)
- [UX-4183](docs/backlog/scenarios/UX-4183-a-tokens-fifo-on-a-busy-disk-reds-the-stop-bound.md) — [a token's FIFO on a busy disk reds the stop bound](docs/backlog/scenarios/UX-4183-a-tokens-fifo-on-a-busy-disk-reds-the-stop-bound.md)
- [UX-4184](docs/backlog/scenarios/UX-4184-the-red-ledgers-first-copy-turned-every-run-red.md) — [the red ledger's first copy turned every CI run red](docs/backlog/scenarios/UX-4184-the-red-ledgers-first-copy-turned-every-run-red.md)
- [UX-4185](docs/backlog/scenarios/UX-4185-a-job-without-the-records-runs-the-suite-anyway.md) — [a CI job that cannot fetch the records runs the suite without them](docs/backlog/scenarios/UX-4185-a-job-without-the-records-runs-the-suite-anyway.md)

**docs**

- [UX-1594](docs/backlog/scenarios/UX-1594-the-jobserver-area-chapter-says-the-tracer-is-its-only-caller-and-lists-the-package-before-its-split.md) — [`tools-native_trace.md` and `architecture.md` say the tracer is the jobserver package's only caller and list the pool alone, and `UX-1519` put the client and the shim's policy in it](docs/backlog/scenarios/UX-1594-the-jobserver-area-chapter-says-the-tracer-is-its-only-caller-and-lists-the-package-before-its-split.md)
- [UX-1595](docs/backlog/scenarios/UX-1595-the-wrapper-contract-has-no-entry-for-the-make-wrapper-its-relay-or-the-as-mode.md) — [the wrapper contract names one entry point, and the shipped `make` wrapper, its relay and `bga-token as` are in it nowhere](docs/backlog/scenarios/UX-1595-the-wrapper-contract-has-no-entry-for-the-make-wrapper-its-relay-or-the-as-mode.md)
- [UX-1724](docs/backlog/scenarios/UX-1724-the-protocol-ledger-table-names-the-broker-as-the-only-writer-of-closed-and-sandbox-exit-as-its-only-cause.md) — [`jobserver-protocol.md`'s `closed` row names the `Broker` as its writer and `sandbox_exit` as its only cause, and `UX-1657` writes `dead_holder` from the controller's audit too; its `release` row…](docs/backlog/scenarios/UX-1724-the-protocol-ledger-table-names-the-broker-as-the-only-writer-of-closed-and-sandbox-exit-as-its-only-cause.md)
- [UX-1725](docs/backlog/scenarios/UX-1725-the-protocol-says-an-unclaimed-drain-expires-after-one-decisions-read-and-ux-1656-stops-it-after-a-start-over.md) — [`jobserver-protocol.md`'s `claimed` row says unclaimed tokens become a gone holder's `leaked` after one more decisions read with none live, and `UX-1656` expires nothing once the decisions file…](docs/backlog/scenarios/UX-1725-the-protocol-says-an-unclaimed-drain-expires-after-one-decisions-read-and-ux-1656-stops-it-after-a-start-over.md)
- [UX-1726](docs/backlog/scenarios/UX-1726-the-conservation-bullet-in-cli-md-names-three-unknown-reasons-and-the-protocol-table-has-eight.md) — [`cli.md`'s `jobserver_pool.conservation` entry says a `null` verdict always names its `unknown` reason and lists three; the protocol's table has eight, and `UX-1642`'s and `UX-1643`'s are not among…](docs/backlog/scenarios/UX-1726-the-conservation-bullet-in-cli-md-names-three-unknown-reasons-and-the-protocol-table-has-eight.md)
- [UX-1727](docs/backlog/scenarios/UX-1727-the-protocol-says-the-brokers-final-row-reads-the-vault-equal-to-the-pool-and-ux-1586-adds-outstanding-past-the-pool.md) — [`jobserver-protocol.md` says the broker's `final` row reads `vault == pool` with nothing lent, owed or minted, and `UX-1586` adds that `vault + outstanding` past the pool is never balanced](docs/backlog/scenarios/UX-1727-the-protocol-says-the-brokers-final-row-reads-the-vault-equal-to-the-pool-and-ux-1586-adds-outstanding-past-the-pool.md)
- [UX-1728](docs/backlog/scenarios/UX-1728-the-protocol-escape-sentence-reads-a-makes-last-j-from-its-argv-and-ux-1632-reads-a-command-line-makeflags-assignment-too.md) — [`jobserver-protocol.md` says an escape is a make whose argv carries `-jN`, its last `-j` read as the wrapper reads it, and `UX-1632` reads a command-line `MAKEFLAGS=` or `+=` width too](docs/backlog/scenarios/UX-1728-the-protocol-escape-sentence-reads-a-makes-last-j-from-its-argv-and-ux-1632-reads-a-command-line-makeflags-assignment-too.md)
- [UX-1756](docs/backlog/scenarios/UX-1756-the-round-197-history-row-omits-ux-1747-and-three-closes-have-no-round-document.md) — [`directions-history.md`'s round-197 row closes two rows where `round-197.md` closes three, and `UX-1667`, `UX-1689`, `UX-1746` are in no round document](docs/backlog/scenarios/UX-1756-the-round-197-history-row-omits-ux-1747-and-three-closes-have-no-round-document.md)
- [UX-1791](docs/backlog/scenarios/UX-1791-round-203-counts-seven-ledger-rows-and-four-breaker-passes-where-the-ledger-has-nine-and-six.md) — [`round-203.md` counts seven ledger rows and four breaker passes, and the ledger and its own tables hold nine and six](docs/backlog/scenarios/UX-1791-round-203-counts-seven-ledger-rows-and-four-breaker-passes-where-the-ledger-has-nine-and-six.md)
- [UX-1793](docs/backlog/scenarios/UX-1793-capture-workflow-says-capture-context-names-the-rederive-command-and-only-a-run-over-40-mb-writes-it.md) — [`capture-workflow.md` says `capture-context.txt` names the re-derive command, and only a run whose raw trace exceeds 40 MB writes it](docs/backlog/scenarios/UX-1793-capture-workflow-says-capture-context-names-the-rederive-command-and-only-a-run-over-40-mb-writes-it.md)
- [UX-1794](docs/backlog/scenarios/UX-1794-capture-workflow-pastes-a-rebuild-set-of-25-that-predates-the-cache-key-closure.md) — [`capture-workflow.md` pastes a rebuild set of 25 elements, nine levels and six kinds, drawn before `UX-1688`'s cache-key closure, with no date](docs/backlog/scenarios/UX-1794-capture-workflow-pastes-a-rebuild-set-of-25-that-predates-the-cache-key-closure.md)
- [UX-1901](docs/backlog/scenarios/UX-1901-the-capture-workflow-pastes-a-25-element-rebuild-set-measured-under-the-build-edge-rule.md) — [`capture-workflow.md` and the capture workflow's header paste a 25-element rebuild set counted with `wc -l`, measured under the build-edge rule `UX-1688` replaced](docs/backlog/scenarios/UX-1901-the-capture-workflow-pastes-a-25-element-rebuild-set-measured-under-the-build-edge-rule.md)
- [UX-1902](docs/backlog/scenarios/UX-1902-ux-1863-is-closed-in-round-204s-prose-only-and-ux-1885-is-in-no-round-document.md) — [`UX-1863` is closed in `round-204.md`'s prose and not its `closed` line or the history row, and `UX-1885`, closed by the steward on #395, is in no round document](docs/backlog/scenarios/UX-1902-ux-1863-is-closed-in-round-204s-prose-only-and-ux-1885-is-in-no-round-document.md)
- [UX-1903](docs/backlog/scenarios/UX-1903-the-protocol-names-two-exits-for-unclaimed-tokens-and-ux-1663-adds-a-third-the-drains-read-back.md) — [`jobserver-protocol.md`'s `claimed` row gives unclaimed tokens two ends (a claim, an expiry), and `UX-1663` adds a third: a later drain that reads them back within the proxy's room books them as…](docs/backlog/scenarios/UX-1903-the-protocol-names-two-exits-for-unclaimed-tokens-and-ux-1663-adds-a-third-the-drains-read-back.md)
- [UX-1939](docs/backlog/scenarios/UX-1939-the-decompose-skill-and-the-fixing-guide-still-send-a-track-to-opus-over-150-lines-and-ux-1906-replaced-that.md) — [`decompose` §5 and `fixing-guide.md:32` still launch an implementer on `opus` at 150 lines of code, the rule `UX-1906` replaced](docs/backlog/scenarios/UX-1939-the-decompose-skill-and-the-fixing-guide-still-send-a-track-to-opus-over-150-lines-and-ux-1906-replaced-that.md)
- [UX-1940](docs/backlog/scenarios/UX-1940-cli-md-says-the-dynamic-pools-capacity-defaults-to-os-cpu-count-and-ux-1662-made-it-the-usable-cpus.md) — [`cli.md:1365` says `--jobserver-capacity` defaults to `os.cpu_count()`, and `UX-1662` made the default the CPUs the job may use](docs/backlog/scenarios/UX-1940-cli-md-says-the-dynamic-pools-capacity-defaults-to-os-cpu-count-and-ux-1662-made-it-the-usable-cpus.md)
- [UX-1941](docs/backlog/scenarios/UX-1941-ux-1662-is-closed-in-no-round-document-and-round-207s-history-row-says-round-209-where-the-rule-says-208.md) — [`UX-1662` is closed in no round document, and round 207's history row says the priced ledger starts at round 209 where the rule and its guard say 208](docs/backlog/scenarios/UX-1941-ux-1662-is-closed-in-no-round-document-and-round-207s-history-row-says-round-209-where-the-rule-says-208.md)
- [UX-2001](docs/backlog/scenarios/UX-2001-jobserver-doctor-calls-a-pipe-pair-a-fifo-and-the-jobserver-guide-does-not-name-it.md) — [`bga jobserver doctor` calls a pipe pair a FIFO, and the jobserver guide does not name it](docs/backlog/scenarios/UX-2001-jobserver-doctor-calls-a-pipe-pair-a-fifo-and-the-jobserver-guide-does-not-name-it.md)
- [UX-2288](docs/backlog/scenarios/UX-2288-the-architecture-document-names-none-of-the-patched-pool-the-keeper-or-the-scenario-lab.md) — [the architecture document names none of the patched pool, the keeper or the scenario lab](docs/backlog/scenarios/UX-2288-the-architecture-document-names-none-of-the-patched-pool-the-keeper-or-the-scenario-lab.md)
- [UX-2490](docs/backlog/scenarios/UX-2490-no-guide-or-design-page-names-the-closed-stdio-lift-or-bga-token-as-hold.md) — [no guide or design page names the closed-stdio lift or `bga-token as --hold`](docs/backlog/scenarios/UX-2490-no-guide-or-design-page-names-the-closed-stdio-lift-or-bga-token-as-hold.md)
- [UX-2491](docs/backlog/scenarios/UX-2491-no-guide-names-a-replayed-failures-lead-sentence-or-build-outcome-replayed-failures.md) — [no guide names a replayed failure's lead sentence or `build_outcome.replayed_failures`](docs/backlog/scenarios/UX-2491-no-guide-names-a-replayed-failures-lead-sentence-or-build-outcome-replayed-failures.md)
- [UX-2656](docs/backlog/scenarios/UX-2656-no-design-page-names-the-captures-signal-owner.md) — [no design page names the capture's one signal owner, its stdio sink or its process tree](docs/backlog/scenarios/UX-2656-no-design-page-names-the-captures-signal-owner.md)
- [UX-3730](docs/backlog/scenarios/UX-3730-the-help-never-says-who-an-answer-is-for.md) — [`bga --help` lists commands by what they need, never by what a reader wants to know](docs/backlog/scenarios/UX-3730-the-help-never-says-who-an-answer-is-for.md)
- [UX-3732](docs/backlog/scenarios/UX-3732-three-settings-no-help-names.md) — [`BGA_RATE`, `BGA_REQUESTED_AT` and `builds_per_day` are named by no help page](docs/backlog/scenarios/UX-3732-three-settings-no-help-names.md)
- [UX-3733](docs/backlog/scenarios/UX-3733-what-bga-prints-names-task-numbers.md) — [help and reports print task numbers a user cannot look up, and few Directions name a command](docs/backlog/scenarios/UX-3733-what-bga-prints-names-task-numbers.md)
- [UX-3778](docs/backlog/scenarios/UX-3778-four-shipped-answers-and-switches-are-in-no-guide.md) — [four shipped answers and switches are in no guide](docs/backlog/scenarios/UX-3778-four-shipped-answers-and-switches-are-in-no-guide.md)

<!-- /generated -->

## 0.9.0 — what a change rebuilds, and which rebuilds were for nothing (2026-12-25)

0.8.0 plus the 395 rows closed since. Each point below has its detail and its rows further down.

- **Rebuilds that changed nothing.** `bga cutoff` compares two captures and names the elements that were built again and came out
  identical, with the time above them. `bga reuse -- bst build ...` acts on it: a command whose inputs came out identical takes its earlier
  output instead of running. It changes your build, so only calling it turns it on, and it stores nothing without `--store`
  ([guide](docs/guides/reuse.md)).
- **What a project's git log says.** `bga churn` shows how often each element's cache key changes and which files carry a change
  furthest, `bga moves` ranks the changes to the graph by the rebuilds they would have spared, and `bga interface-churn` reads how often an
  upstream's interface files change. `bga whatif --split` prices an element cut into interface and implementation.
- **A comparison that knows the machine.** `bga compare` takes out of the total what elements with an unchanged cache key show the machine
  did, judges the changed elements by themselves too, and says what size of change it could not have seen. `--fail-on-regression` uses the same rule.
- **Easier to start, easier for scripts and agents.** `bga --help` lists the commands by what they need, every command that reads a capture takes
  its folder or bundle with no project beside it, text output ends in a `Next:` block of commands that run as pasted, and a JSON call that
  cannot answer says why (`refusal/v1`). `bga analyze --format json-brief` is the short document.
- **Captures that survive.** A full disk, a killed recorder, a Ctrl-C or a script around `bst` no longer costs the report of a finished
  build. What was lost is named, and no figure is read from it. An anonymized bundle can be written again.
- **The jobserver, still off by default.** Python, cargo, meson, waf and bazel builds and musl sandboxes now work beside it, a wide make lends its tokens, and one
  pool can cover builders and recipe jobs (`--bst-patch jobserver`). `--jobserver-farm N` sends compiles to a remote-execution service
  through recc, and with `--jobserver-lto dtlto` the backends of a ThinLTO link too. **That sends the element's whole environment to the farm, secrets
  included.** Sandbox admission (`BGA_ADMISSION=1`) is removed.

**Contract delta:** no contract bumped, and no command or flag removed. Five contracts added (`churn/v1`, `cutoff/v1`,
`interface-churn/v1`, `moves/v1`, `refusal/v1`), five commands (`churn`, `cutoff`, `interface-churn`, `moves`, `reuse`) and 29 flags, which makes the
row `extending`. `run-context/v9` gains `artifact_outputs` and `reused_commands`, a comparison `reused`, and a `graph/v9` build edge `also_runtime`.

**Upgrade note:** captures taken by 0.8.0 are read as before. If a script or a gate reads `bga`, check these:

- **JSON refusals.** With `--format json`, a command that cannot answer now prints a `refusal/v1` document where stdout was empty. Read the
  exit code, not an empty stdout.
- **Exit codes.** `bga blast` and `bga whatif` exit `2` on a name they cannot find, where they exited `0`. A capture that lost one of its records, or whose
  stdout a full disk refused, exits `1`, and one whose terminal closed exits `129`.
- **Regression gates.** `--fail-on-regression` takes the machine's part out of the total; `--discount-shift=never` gates the total alone, as
  before. With `--allow-cross-host` or `--blend` the gates now run, where they passed every such pair with a warning, so a build can start to exit `4` or `5`.
- **Severity.** `wait-category` is `high` only from 15% of the wall and `medium` from 5%, where it was always `high`.
- **Blast radius.** `blast_count` and `weighted_duration_us` are smaller on a graph with runtime dependencies: they count the elements a change rebuilds,
  not all that wait for it. Where no change rebuilds another element, `top_blast_radius` and `blast_radius_ranked_by` are absent.
- **Element names.** A `project.conf` without `element-path` is read from the project's own directory, as BuildStream does, so its elements are
  `elements/x.bst` where they were `x.bst`.
- **Admission.** With a jobserver, `BGA_ADMISSION=1` and the pilot kit's `PILOT_ADMISSION=on` exit `2`: unset them.
- **Memory under the pool.** With `--bst-patch jobserver` a slot is taken at 4 GiB at most, so a build whose jobs are larger can be killed for memory where it was
  not; raise it with `--jobserver-slot-memory`. A new capture can also read a lower peak memory than 0.8.0 did for the same build.

**Carried findings.** Review 69 (closed-row marker 2006) filed nothing. Walk seed 12 built example 06 with this version and filed four, all Low: `bga whatif` with nothing
selected refuses and exits `0` (`UX-3721`), a mistyped element is offered no nearest name by `whatif --element` and `blast` (`UX-3722`),
`bga extract` blames the log of a build that `bst` refused to start (`UX-3723`), and `bga compare` says that an element served from the cache
disappeared (`UX-3724`). Still open from earlier walks: `UX-1998`, `UX-2000`, `UX-2001`. **A known limit of `--trace-opens`:** with two
processes on one storage, an open is in rare cases missing from the log (4 of 4,000 in one CI run), so a dependency that was used can read as never opened;
the cause is not known (`UX-3667`). The jobserver's saving on an x86 host with 16 cores is still to be read (`UX-1280`).

```text state
digest: f63585d04a0c
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 churn/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 cutoff/v1 host-samples/v1 host/v1 host/v2 interface-churn/v1 junction-cost/v1 moves/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 refusal/v1 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace churn compare correlate cross-check cutoff diagnostics doctor extract floors gen-synthetic graph graph-from-show interface-churn jobserver junction-cost log-to-chrome moves native-to-chrome rebuild-set release-notes replay reuse run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
flags: --version analyze/--allow-partial-cold analyze/--capacity analyze/--cold analyze/--diagnostics analyze/--explain analyze/--format analyze/--full-path analyze/--full-sources analyze/--heuristic analyze/--history-dir analyze/--log-file analyze/--no-plane2 analyze/--output analyze/--plane2 analyze/--quiet analyze/--replay analyze/--verbose blast/--format blast/--no-cost blast/--output blast/--project blast/--target bundle/--anonymize bundle/--export bundle/--key-fingerprint bundle/--load bundle/--no-plane2 bundle/--output bundle/--resolve cache-trend/--format cache-trend/--output capture/run/--bst-patch capture/run/--jobserver-auth-override capture/run/--lto-cap capture/run/--wrapper-dir capture/run/--wrapper-dir-mode churn/--diff churn/--format churn/--option churn/--output churn/--run churn/--since churn/--target compare/--allow-cross-host compare/--allow-mismatch compare/--band-from-class compare/--band-k compare/--baseline-plane2 compare/--baseline-run compare/--blend compare/--bundles compare/--candidate-plane2 compare/--capacity compare/--discount-shift compare/--fail-on-efficiency-regression compare/--fail-on-inefficient-additions compare/--fail-on-low-confidence compare/--fail-on-regression compare/--format compare/--log-file compare/--max-addition-stretch compare/--max-efficiency-drop compare/--min-efficiency compare/--native-report compare/--output compare/--quiet compare/--reanalyse compare/--regression-threshold compare/--require-efficiency-signal compare/--verbose correlate/--cache-logs correlate/--capacity correlate/--explain correlate/--format correlate/--full-path correlate/--full-sources correlate/--log-file correlate/--output correlate/--quiet correlate/--verbose cutoff/--format cutoff/--output diagnostics/--capacity diagnostics/--explain diagnostics/--format diagnostics/--full-path diagnostics/--full-sources diagnostics/--log-file diagnostics/--output diagnostics/--quiet diagnostics/--verbose floors/--allow-partial-cold floors/--capacity floors/--cold floors/--explain floors/--format floors/--full-path floors/--full-sources floors/--history-dir floors/--log-file floors/--output floors/--quiet floors/--verbose graph/--by-kind graph/--capacity graph/--explain graph/--format graph/--full-path graph/--full-sources graph/--log-file graph/--output graph/--quiet graph/--verbose interface-churn/--format interface-churn/--output interface-churn/--release-tags jobserver/doctor/--helper junction-cost/--format junction-cost/--output moves/--by moves/--cost moves/--floor moves/--format moves/--full-builds moves/--interface-rate moves/--option moves/--output moves/--pair moves/--run moves/--since moves/--target replay/--capacity replay/--explain replay/--format replay/--full-path replay/--full-sources replay/--heuristic replay/--log-file replay/--output replay/--quiet replay/--replay replay/--verbose sweep/--calibration-dir sweep/--capacity sweep/--format sweep/--log-file sweep/--max-capacity sweep/--min-capacity sweep/--output sweep/--plane2 sweep/--quiet sweep/--resource sweep/--step sweep/--verbose utilisation/--capacity utilisation/--explain utilisation/--format utilisation/--full-path utilisation/--full-sources utilisation/--log-file utilisation/--output utilisation/--quiet utilisation/--verbose variant-cost/--format variant-cost/--output whatif/--drop-edge whatif/--element whatif/--format whatif/--interface-duration whatif/--interface-rate whatif/--interface-runtime-dep whatif/--output whatif/--split
```

### In detail

`bga churn` (`UX-1800`) replays a project's git log over today's graph, read from its `.bst` files with no `bst`: how
often each element's cache key changes, and with `--diff` the elements one change set re-keys, as a target list.
With `--run` (`UX-1801`) each commit's re-keyed union is priced in that run's build times and ranked by the widest
element and by cause class (`bga-cause-classes`); the first line says how many of the re-keyed builds were measured.
`patch_queue` sources are now keyed by content, so `bga blast` on a patch directory names the elements that stage it.

`bga doctor`, and a capture before its build, name a server of the `remote-execution` block or `cache: storage-service` that does not
answer (`UX-3271`). With none configured nothing changes. [`shared-recc-cache.md`](docs/guides/shared-recc-cache.md) sets up a recc
cache for several machines (`UX-3270`).

`bga blast` and `bga whatif` exit `2` on a name they cannot find (`UX-2193`), where they exited `0`: a script that ran
them on a typo read it as an answer. What they print is unchanged, and an answer of zero still exits `0`.
A Plane 2 report that shares no element with the run is named on stderr and not used by `correlate`, `analyze` or
`compare`, nor by `whatif --split` and `--drop-edge` (`UX-1999`); `correlate` counted its elements as joined. A `plane2.json` that holds no object costs a
warning, not the whole command (`UX-2907`).

An element whose `buildbox-fuse` was busy serving its files is no longer told it is waiting (`UX-2630`): `correlate`
(`file-view-work`) and `analyze` (`jobs-on-files`) say to look for many small writes. The builders advice counts that
CPU too, so on a capture that read it the recommended number can be lower.

`bga doctor` opens with what can be done here (`UX-3450`): whether a finished capture can be read, whether one can be
taken, and what the newest one cannot answer and why. `bga blast --no-cost` with no snapshot reads the project's `.bst`
files where `bst` is not installed, as an upper bound (`UX-3451`; `read_from: files`). The store `bga gen-synthetic --store`
plants holds the Plane 2 report too, so `bga correlate` answers on it (`UX-3452`).

Sandbox admission (`BGA_ADMISSION=1`) is removed (`UX-2611`): it could hang and was slower than `--jobserver auto`
alone. Without `--plan`, `--bst-patch jobserver` gives one pool over builders and recipe jobs. A capture taken before
keeps its admission waits, and `bga analyze` still subtracts them; it no longer lists an `admission` approach.

Under `--jobserver`, a wide `make -jN` no longer keeps the pool to itself (`UX-2672`): when the pool is empty it offers
the tokens its jobs return, so ready builds under `--bst-patch jobserver` and other makes start beside it. Beside one
make of 16 on 16 slots three waiting builds started within about 1 to 3 s, where they waited 9 s, 16 s and for ever;
beside four such makes four waiting builds had all started within 0.3 to 3.6 s (`UX-2760`). A make that runs next to others is narrower for it.

Under `--bst-patch jobserver`, a large job that has ended no longer keeps the pool narrow after a quiet spell (`UX-2667`):
a slot is taken at 4 GiB at most, with room for one job of the largest size seen. A build whose next jobs are larger, or
several at once, can be killed for memory where it was not before; `--jobserver-slot-memory GIB` raises the 4. `bga analyze --plane2`
says how many of a full build's jobs fit in memory, where not all do, and the flags that hold the pool to it (`UX-3041`).
`bga snapshot --jobserver-fit`, off by default, sets that number itself from the earlier snapshots of the same command (`UX-3042`).

Under `--jobserver`, a recipe that writes `-j${JOBS}` gets its number back (`UX-3060`): an emptied `JOBS` failed GNOME's
meson elements, waf and bazel. Ninja's `jobserver_pool.py` runs its command on bga's pool, not on one of its own
(`UX-3061`). `--trace-spine=auto` traces an element that runs bazel, whose actions the hook cannot see (`UX-3062`), and
the report names the elements where they are missing or where bazel got no `--jobs` (`UX-3063`).

Under `--jobserver`, a Python build (`pyproject`) shares the pool too (`UX-3064`): the ninja or cargo under meson-python,
maturin or setuptools-rust started one job per core and more, whatever else was building. With a ninja in the sandbox, a `make`
that `setup.py` starts runs in parallel as well; `jobserver-auth: off` on the element keeps it out. `--diagnose` no longer fails a
step when its record cannot be written (`UX-3161`), and `--wrapper-dir-mode replace` no longer stops a make older than 4.4 (`UX-3184`).
A `cargo` element with `CARGO_BUILD_JOBS=1` runs one `rustc` at a time again (`UX-3362`). Where a project's own `build-root` gives every
element one name, as in freedesktop-sdk, each sandbox's own make version decides its auth, not the first one's (`UX-3360`).

Under `--jobserver`, `make -j1 'MAKEFLAGS+=-k'` runs one job again (`UX-1849`): it ran every ready job at once on make 4.3 and
later, and `make MAKEFLAGS=-j1` stopped a make before 4.4. A `$(MAKE) -jN` below a `-j1` make now takes its jobs from the pool, not
beside it. The prebuilt wheel's gate no longer crashes programs in a musl sandbox such as Alpine's (`UX-2045`). A build whose token
ledger is on a full disk says why its makes run one job at a time (`UX-1933`).

When memory took tokens from the pool and kept it narrow for a second or more, the capture ends with one line saying for how long,
how low, and beside which element's job (`UX-3040`); the report has it as `jobserver_pool.memory.narrowed`.

A sandbox that joined the pool gets recc's `RECC_USE_JOBSERVER` empty (`UX-3181`): with a project's own `1`, recc gave its
token back while `buildbox-casd` still compiled on the same host, 13 compilers on 4 slots. Outside the pool it is kept.
`recc-compiled-elsewhere` no longer says those compiles are outside the jobserver, and its next step names
`RECC_CACHE_UPLOAD_LOCAL_BUILD` beside `RECC_CACHE_ONLY` (`UX-2218`).
A capture says what recc's cache was worth (`recc-cache-worth`): lookups that failed, the time recc waited for it and the CPU saved,
with `bga capture report --recc-price-from` for an element that compiled nothing (`UX-3272`). With a cache server configured it
also counts the hits that server sent (`UX-3273`) and warns, naming it, when a build only waits for it (`UX-3274`).

`bga capture run --bst-patch jobserver --jobserver-farm N` keeps each element on this host and sends its compiles, through recc, to the
`execution-service` in BuildStream's configuration, up to N plus the pool's width at once (`UX-3182`), except for a while after compiles are
killed or a finished one is let go. A compile lends its make's token while it is away and has it back before it ends, or ends without it
where nobody pays it back for a time; when it or its make is killed the loan is closed all the same, but a killed make loses the tokens it
held, as it does without a farm. An element that fails there is never kept in the cache as failed. `jobserver_pool.farm` counts the loans.
Without the flag nothing changes.
`recc-compiled-elsewhere` says that such compiles ran on the farm, with no advice to bring them back (`UX-3392`). A `cache_only` in
`/etc/recc/recc.conf` is read, so a compile that runs here because of it lends nothing (`UX-3393`).

With `--jobserver-farm N` and `--jobserver-lto dtlto` together the backends of a ThinLTO link run on the farm too (`UX-3180`), by the `trexe`
beside the project's recc: a link of 326 files took 31 to 33 s on 2 cores and a farm of 2 where it took 44 s alone, with no network between them.
**The element's whole environment goes with each backend, secrets too.** What the farm does not do well is compiled here.
`jobserver_pool.farm` counts them in `seats` and `seats_bad`, and `seats_alone` names an element whose compiles lent none. With one of the two flags alone nothing changes.

`bga bundle --export --anonymize` writes a capture taken by this version again, with or without the jobserver (`UX-2592`,
`UX-2230`, `UX-2710`). Before, it refused every one. A private plugin kind becomes a pseudonym (`UX-2712`), times
shift by whole seconds so the reader's `bga analyze` agrees with yours (`UX-2711`), the raw logs no longer keep the real date (`UX-2714`), and a
pseudonym that spells a real name by chance is drawn again instead of refusing the export (`UX-2003`). A
`CMAKE_*` macro keeps its name only when CMake documents it (`UX-2717`), and a version such as `14.3.0` in a path no longer
refuses a capture that measured 1430 (`UX-2718`). A capture with a `notparallel` element whose processes overlap exports
too (`UX-2840`).

A capture keeps its report where bad input lost it. One odd row in the jobserver's log, or one nested a hundred thousand deep, is left out and
counted, not a traceback with no report (`UX-3087`). A script's build whose wrapped log is refused keeps its CPU samples
(`UX-3021`), and a script's `--wrapped-log` that is a FIFO, a socket or a device is refused before the build, not removed (`UX-3022`).
A second build into one `--run-dir` no longer leaves the last build's files as its own (`UX-3020`): they go once a build has
begun, the new ones are renamed into place when all are written, and nothing is written through a link there. A Ctrl-C that a helper
thread would have taken is acted on at once (`UX-2964`), and the out-of-memory note asks for a signal 9 (`UX-3083`).
One Ctrl-C on a capture inside a capture no longer kills, in a rare case, a `bst` that is still ending (`UX-3433`, `UX-3434`).
Where a project sets its own `build-root`, a sandbox whose element's START line `bst` printed a second late keeps its element (`UX-3426`).

A capture of a script that runs `bst` by its full path stops cleanly. With its output in a file or a pipe, under `timeout` or `set -m`
that `bst` now hears it and prints its summary, where it was killed after the whole grace, 300 s by default (`UX-3231`). On a terminal a
Ctrl-C is BuildStream's own question, as before. No job stays frozen after it, and a `SIGTERM` ends the build at once with its summary,
that question answered by bga (`UX-3232`). A stderr that nobody reads holds a stop for seconds, not for ever (`UX-3230`). A build that had
finished keeps exit 0 when its recorder is killed just after (`UX-2962`), and a Ctrl-C that Python drops, in a rare moment, is raised
again (`UX-3432`).

Sandboxes that shared a process id, as on a host whose pids come round again, are reported as the elements they were
(`UX-3200`); one that cannot be told apart is counted as unmapped in the token table and listed as uncovered in declared against used (`UX-3088`).

A command that bga shows or copies runs as it is pasted: a path or name with a space, a quote or a `$` is quoted (`UX-3410`).
`bga snapshot --fresh-cache` no longer puts the cache in memory where `/tmp` is a tmpfs, and prints the path before the build
(`UX-3412`). A `run-context.json` with a member of the wrong type is refused by the file's and the member's name (`UX-3411`). On a
run whose builders set its length, `bga whatif` and `bga analyze` replay the runtime edges too, so one page no longer starts
the same build from two figures (`UX-3413`).

A capture opens where it is: every command that reads one takes a snapshot folder, its `run/` or a bundle file, with
no project beside it, and `bga timeline` takes the `run/` folder too (`UX-3310`). `bga --help` lists the commands by
what they need (`UX-3311`), each command's `--help` opens with a `Needs:` line, and `bga snapshot --help` groups its
switches into those that record, those that change the build and those that run none (`UX-3312`). The README says what
you can run with what you have (`UX-3313`).

On a build whose slots set the wall, savings are replayed at its own builders: `bga analyze` names the elements
worth most to shorten that way instead of by blast radius, and `bga whatif` and the page print that figure first
(`UX-2841`). The first action no longer promises a wall below the CPU this build used over its cores (`UX-2842`).
An element with few cores busy whose processes were waiting for a free core is called that, not "waiting, not
computing" (`UX-2570`). The declared-against-used check reads `build-depends:` too (`UX-2843`). The `max-jobs` lines, the
unmeasurable elements and `bga sweep`'s rows stop growing with the graph; the JSON holds every row (`UX-2844`).

The first screen lists fixes by the saving they print, and a build edge worth more than all of them is asked beside the
list (`UX-2848`). `bga compare` takes a slowdown out of the total where elements with an unchanged cache key show
that the machine did it, says so where it cannot tell, and `--discount-shift` picks the rule for the verdict and the
gate (`UX-2850`), and a run that built nothing is no baseline (`UX-2851`). `bga blast` on an included or project-level file
names what it rebuilds, or says why it cannot (`UX-2845`), and `bga churn` names the include most of an element's
commits changed (`UX-2852`). The page no longer says two of its own verdicts disagree when they answer different
questions (`UX-2846`), a timeline arrow says why now on a run with a crowded start (`UX-2847`), and a shared
repository's headline counts its own row (`UX-2849`). A page's commands name the run where its reader is, `RUN` in an
exported file (`UX-2854`), its fold labels print times (`UX-2853`), and five messages end in a command that works
(`UX-2855`).

Under `--recc-metrics redirect`, the hits and misses of recc land on the element whose compiles wrote them, whatever its
metric tags hold (`UX-1972`) and where two sandboxes had one pid (`UX-1973`), never on the capture before (`UX-1974`). A metrics
file with fewer blocks than its compiles wrote reads `metrics: null` and `metrics_reason: "partial"`, with what it held in
`metrics_partial`, where its short counts were printed as whole (`UX-1988`). In every capture, what a shell ran before it
exec'd recc is no longer counted as recc's.

A capture no longer hangs a program whose plugin waits, while it loads, for a thread that opens a file, forks or runs a program
(`UX-3294`). With `--trace-opens`, a file read through a directory's descriptor, as `tar -C`, `cp -r` and `grep -r` read, is named,
where it was only counted (`UX-3291`). A small command that a large process started is recorded at its own peak memory, where it had the large one's, so the memory advice
no longer counts it as a large job (`UX-3043`). A dependency is no longer listed as never read where a process of the element was killed
before it said what it opened: the pair is skipped, with the count (`UX-3292`).

`bga reuse --store -- bst build app.bst` runs a build in which a command whose inputs came out identical takes its earlier outputs instead of
running (`UX-3620`). It stores nothing without `--store`, and no other command uses it ([guide](docs/guides/reuse.md)). A capture names the elements it answered, as it does those that BuildStream's own remote
execution took from its action cache, and `bga compare` sets an element answered in one run only aside: the verdict and the gates read the total
as a range, and say what slowdown they cannot rule out, where the missing time read as a speedup (`UX-3621`).

`bga extract --artifact-weights` weighs a real capture, where it found no artifact (`UX-2590`).

A capture without the new fields is read as before. A capture, `bga snapshot` or `bga doctor` whose
stdout a full disk refuses exits `1` where it exited `0`, and one whose terminal closes exits `129` with its status
files written (`UX-1931`). A capture made now can read a lower peak
memory than one by 0.8.0 of the same build, and `bga compare` says so (`UX-3043`). A `project.conf` with no `element-path` is read as BuildStream reads it, from the project's
own directory, so its elements are named `elements/x.bst` where they were `x.bst` (`UX-2510`). A capture whose build
finished but which lost one of its records to a full disk now writes its report, names the record in `lost_records`,
reads no figure from it and exits `1` (`UX-1827`); a log cut short is read, `unreadable` counts what was left out, and unused-dependency verdicts it could
make false are withheld (`UX-1611`, `UX-1682`, `UX-2632`). `bga analyze` says both on stderr and in `plane2_coverage`; an
element whose pool reading was in a lost file has a null `joined` and `verdict`.
A disk that fills during the build leaves the report of what had run, its run marked unfinished (`UX-2682`). A build
started as `/path/to/bst` has its Plane 1 figures, where `bga analyze` said `Total Duration: 0.0s` (`UX-2681`).
Under a capture, a build step that writes past its `ulimit -f` ends by SIGXFSZ (`153` in a shell), as it does without one, where
it ended with `1`. A make ended by a signal it catches gives its pool tokens back, and make's `-jN forced in submake` line over the
capture's own pool is not printed (`UX-2758`).
`BGA_ADMISSION=1` with `--jobserver` now exits `2`, and so does the pilot kit's `PILOT_ADMISSION=on` with
`PILOT_JOBSERVER` not `off`; unset them.
`--inhibit` holds the sleep locks beside the build, not around it: Ctrl-C reaches `bst` under GNOME, and a lock the desktop
refuses is one line and a build without it, where the run ended `1` with no build (`UX-2530`). A `--cpu-samples` or
`--host-samples` file that cannot be written is named in `lost_records` and the finished build exits `1`; an old one left
there is not read as this build's (`UX-2633`, `UX-2684`). `bga wrap` exits `2` before the build when nothing runs from the
temp dir (`UX-2554`), and a refused `bga snapshot` leaves no run directory (`UX-2552`).

On a build whose builder slots or cores are the limit, the page, the runbook and `bga analyze` open on the same first action, with
one saving and one command for it (`UX-2920`, `UX-2921`, `UX-2931`, `UX-2934`). `wait-category` is `high` from 15% of the wall and
`medium` from 5%, where it was `high` at any size (`UX-2923`): a gate that keys on severity can change. Above 90 minutes a duration
reads `2 h 17 min` (`UX-2928`). A printed report keeps its first five elements and prints 72 pages, where it was 106 (`UX-2933`).

With `--trace-opens`, a full capture disk no longer ends a build step that would have passed (`UX-3000`, `UX-3004`), and a
block of paths it refuses is counted as cut and its paths logged by the next process that opens them (`UX-2680`). The CPU of
a `buildbox-casd` or `buildbox-fuse` behind a wrapper is read, and what was missed is said (`UX-2752`, `UX-2685`, `UX-3005`);
`unread_us` no longer shrinks when a daemon dies before the ones it started, and is null after a failed read (`UX-3006`, `UX-3120`).

A traced step no longer dies of the capture's own writes under `ulimit -f` (`UX-3002`), of a signal handler that opens a file on a
small stack (`UX-3008`), or hangs when a cancelled thread exits (`UX-3009`); the last two hit traces without `--trace-opens` too.

A program that takes signals, jumps out of a handler or starts processes by a raw `clone` no longer loses its later reads, and a
read that is still lost marks the element untrusted (`UX-3010`, `UX-3011`). `bga doctor` names the calls a step's own filter must
allow (`UX-3013`), and a relative open needs far less of a small signal stack (`UX-3012`).
Paths that threads open at once are all logged (`UX-3003`), so a dependency only a multi-threaded linker reads is no longer called unused.

A traced step no longer hangs when two processes made by a raw `clone` on one storage open their first files at once (`UX-3101`). A process whose wait for a CPU was not read says why in the raw log, `sched=` (`UX-3084`).

On a served page, "What rebuilds if I touch this?" draws 25 elements at a time, nearest first, where an include that
reaches most of a project drew them all (`UX-2940`).

`blast`, `whatif`, `correlate`, `sweep`, `floors` and `compare` end their text output in a `Next:` block of commands to
run (`UX-2900`..`UX-2905`); JSON is unchanged.

A capture whose own `bst` was killed under a wrapper script stops that build, and exits `1` where the script exited `0`
(`UX-2683`). A Ctrl-C before the build no longer reads as a partial build (`UX-2800`), and a capture refused before its
build leaves the earlier capture's files as they were (`UX-2802`, `UX-2803`).

A run whose `buildbox-casd` was slow to stop can be exported with `--anonymize`: the bundle refused the name of that phase
(`UX-3085`).

`bga churn` names the ties that carry a change further than the element it was made for, and prices each by replaying the window
with it cut: a file several elements read, a build tool edited more often than the element it feeds, a run-time edge back to the same
repository (`UX-1806`, `couplings` in the JSON).

The hook records files read through `fopen` and `freopen` and by programs built with `-D_FORTIFY_SOURCE` (`UX-3290`): GNU ld without its LTO plugin,
C++ streams, cmake, ninja and `pkg-config` read that way, so a dependency they used could read as never opened. A new capture may list fewer
candidates. Each `used` row now says what was opened of the dependency by class, and `interface_only` marks a consumer that read headers and
`.pc` files alone (`UX-1802`); a static binary's reads stay unseen, and a log captured before
this version gets no mark.

`bga whatif --split ELEMENT` prices an element cut into its interface and its implementation: which consumers would move, what one
change costs today and after, and the critical path (`UX-1803`).

`bga moves` ranks the changes to a project's graph by the rebuilds they would have spared over its git log (`UX-1815`): ties to cut, and with
captures the unread dependencies, the headers to split off, the unchanged outputs and the compiles to reuse. Each is priced after the ones
above it. It also says, per element, the most an early cutoff there could save.

`bga interface-churn` reads from an upstream's git history how often its interface files change, by commit and by release, and names the files
that change at every release (`UX-1804`): the figure `--interface-rate` takes.

`bga snapshot --fresh-cache` captures with an empty cache, and the measure-again steps of a full run carry it, with
the recorded `bst` options, `--jobserver` and `--jobserver-fit`, so the pair they make is one `bga compare` accepts (`UX-3223`). A
`run_mode` refusal names the stored run that pairs, or says why none does, and a stamp written without its `@`
resolves (`UX-3224`). `bga analyze` leads `Next:` with `correlate` where dropping never-read build edges would save
more than any figure the block states (`UX-3220`). `bga snapshot --help` states the trace flags' defaults
(`UX-3225`), and the report no longer says a run has no CPU accounting where it prints `LB_cpu` (`UX-3228`).

`bga whatif` and `bga correlate` agree on what they print for the same change. With `--element` and `--drop-edge`
together, no "0 ms wall" refusal and a `Together:` line (`UX-3229`); where a drop prunes elements, the figure with them
all still built beside it, `correlate`'s own (`UX-3222`); where a drop saves nothing, the one further fix that makes it
pay, or that the one probed does not (`UX-3227`). `correlate` prints the `bga whatif --drop-edge` command for its
restructuring (`UX-3221`), and labels the worth beside `remove notparallel` an upper bound, with the element's CPU over
the host's cores (`UX-3226`). An hour-long figure in `whatif`'s edge answer reads `2 h 52 min`, not `2.87 h`.
`correlate`'s restructuring replay, and the `analyze` step that leads with it, now move the edges to runtime-depends
under `whatif`'s gates, where they waited on build edges alone: printed figures can change on a graph with runtime
dependencies, or where a build behind a moved edge's successor waits for its predecessor only through it.

`bga blast ELEMENT` counts the elements whose cache key the change moves, not all that wait for it (`UX-3414`), and so do the
reach figures of `analyze` and the page; JSON gains `rebuild_count`, and `top_blast_radius` and `weighted_duration_us` follow it.
Where a graph has runtime edges, a script that reads `blast_count` or `weighted_duration_us` sees smaller numbers than before, and
where no change rebuilds another element, `top_blast_radius` and `blast_radius_ranked_by` are absent.
`bga compare` gives a direction only where the unchanged elements' scatter allows one, and says what size of change would not
show (`UX-3415`): fewer verdicts on short builds. `--fail-on-regression` now takes the machine's part out too, where five or more
unchanged elements measured it (`UX-3424`): a build whose change did nothing no longer exits 4 on a slower host, a regression that a
faster host hid now does; `--discount-shift=never` gates the total alone. The elements with a new cache key are judged by themselves
beside the total, in a line under the verdict and `shift_discount.rekeyed` (`UX-3425`), and settle the verdict and the gate where the unchanged
elements leave the total's direction open and the recorded schedule shows that they made half of its movement (`UX-3601`): in simulation +25% on five elements of 35 fails the default gate in 71% of pairs, where that range
left 32%, and a build whose change did nothing still does not. **For a pipeline that passes `--allow-cross-host` or
`--blend`:** its gates now run, where they passed every such pair with a warning (`UX-3560`), so builds can start to exit 4 or 5. The CI comment's
rows say `refused` or `not applied` where no gate read the pair, and two hosts are read against five or more unchanged elements before the median; its cache line counts the keys that moved, where it
called rebuilds with an unchanged key changed ones (`UX-3600`). The worth of removing `notparallel` stops at
the host's cores (`UX-3418`), `sweep` proposes no more builders than the `Builders:` line (`UX-3419`), and `bga whatif
--drop-edge` leads with the edge as a runtime one, deleting it second (`UX-3422`).

A sandbox is named after an element only when no other element could have run it (`UX-3427`, `UX-3428`): a capture that was killed, or an older one
without command records, names fewer sandboxes and no longer a neighbour. An element that may own a nameless sandbox is listed as uncovered instead of
having its dependencies called never read (`UX-3430`), and jobserver tokens of a name that two sandboxes had are counted as unmapped (`UX-3431`).

A command asked for `--format json` that cannot answer prints a `refusal/v1` document, with a code, the reason and the exit code, where
stdout was empty (`UX-3703`); exit codes and stderr are unchanged, and `bga correlate`'s refusal gains its `schema`. **A script that takes
an empty stdout for a failure should read the exit code instead.** `blast`, `whatif`, `correlate`, `sweep`, `floors` and `compare`
publish the steps of their `Next:` block as `next_steps` (`UX-2906`). A mistyped command is answered with the nearest name and every command,
`snapshot` and `view` included (`UX-3702`). `bga --help` lists `snapshot --capacity` with the commands that need no build
(`UX-3700`), `correlate` says when a capture did not record which files were opened (`UX-3701`), and the help names documents by an
address that opens (`UX-3704`).

`bga analyze --format json-brief` prints the headline, findings, floors, next steps, confidence and violations alone (`UX-3705`), and each command's help names
`--schema`. `bga compare` leads to `bga cutoff` where the pair measured elements built again from unchanged inputs, on a refused pair
too, and `bga analyze` to a capture under `--jobserver auto` where the run had cores to lend and an element that would use them
(`UX-3706`). [`AGENTS.md`](AGENTS.md#using-bga) holds a block that tells a coding agent on your project how to use `bga` (`UX-3707`).

### What landed

<!-- generated: UX-252 1622→2017 -->
395 scenarios closed (closed-row markers 1622 → 2017).

**contracts**

- [UX-1900](docs/backlog/scenarios/UX-1900-correlate-refuses-in-json-with-an-object-no-guide-or-contract-names.md) — [`bga correlate --format json` refuses a run with no Plane 2 report as `{"refused", "reason"}`, an object with no `schema` stamp that no guide or contract names](docs/backlog/scenarios/UX-1900-correlate-refuses-in-json-with-an-object-no-guide-or-contract-names.md)
- [UX-3703](docs/backlog/scenarios/UX-3703-a-failed-json-call-leaves-stdout-empty.md) — [a command asked for `--format json` that cannot answer leaves stdout empty](docs/backlog/scenarios/UX-3703-a-failed-json-call-leaves-stdout-empty.md)
- [UX-3705](docs/backlog/scenarios/UX-3705-the-whole-report-is-the-only-json.md) — [the whole report is the only JSON `analyze` prints, and no help names `--schema`](docs/backlog/scenarios/UX-3705-the-whole-report-is-the-only-json.md)
- [UX-3720](docs/backlog/scenarios/UX-3720-cut-release-0-9-0-extending.md) — [cut release 0.9.0, extending](docs/backlog/scenarios/UX-3720-cut-release-0-9-0-extending.md)

**cli**

- [UX-3416](docs/backlog/scenarios/UX-3416-next-promises-a-noise-check-that-does-not-run.md) — [`Next:` promises a check against the store's noise that does not run](docs/backlog/scenarios/UX-3416-next-promises-a-noise-check-that-does-not-run.md)
- [UX-3417](docs/backlog/scenarios/UX-3417-compare-says-no-baseline-set-when-two-were-given.md) — [`compare` says no baseline set was supplied when two runs were](docs/backlog/scenarios/UX-3417-compare-says-no-baseline-set-when-two-were-given.md)
- [UX-3419](docs/backlog/scenarios/UX-3419-sweep-advises-builders-the-report-advises-against.md) — [`sweep` advises a builder count that the report advises against](docs/backlog/scenarios/UX-3419-sweep-advises-builders-the-report-advises-against.md)
- [UX-3422](docs/backlog/scenarios/UX-3422-whatif-leads-with-deleting-what-the-advice-keeps.md) — [`whatif` leads with deleting edges that the advice moves to runtime](docs/backlog/scenarios/UX-3422-whatif-leads-with-deleting-what-the-advice-keeps.md)
- [UX-3424](docs/backlog/scenarios/UX-3424-a-gate-fails-unchanged-builds-on-a-slower-host.md) — [a gate fails builds that changed nothing when the host was slower](docs/backlog/scenarios/UX-3424-a-gate-fails-unchanged-builds-on-a-slower-host.md)
- [UX-3425](docs/backlog/scenarios/UX-3425-one-elements-regression-drowns-in-the-total.md) — [a regression in a few elements drowns in the build's total](docs/backlog/scenarios/UX-3425-one-elements-regression-drowns-in-the-total.md)
- [UX-3560](docs/backlog/scenarios/UX-3560-allow-cross-host-lets-no-gate-run.md) — [`--allow-cross-host` opens the gates on two hosts, and then none of them runs](docs/backlog/scenarios/UX-3560-allow-cross-host-lets-no-gate-run.md)
- [UX-3600](docs/backlog/scenarios/UX-3600-the-comments-cache-line-calls-unchanged-keys-changed.md) — [the CI comment says "changed cache key" of elements whose key did not change](docs/backlog/scenarios/UX-3600-the-comments-cache-line-calls-unchanged-keys-changed.md)
- [UX-3601](docs/backlog/scenarios/UX-3601-a-change-off-the-critical-path-settles-a-total-it-did-not-lengthen.md) — [a change beside the critical path settles a total that it did not lengthen](docs/backlog/scenarios/UX-3601-a-change-off-the-critical-path-settles-a-total-it-did-not-lengthen.md)
- [UX-3706](docs/backlog/scenarios/UX-3706-a-measured-next-step-is-left-out.md) — [`compare` and `analyze` hold a measured next step and do not print it](docs/backlog/scenarios/UX-3706-a-measured-next-step-is-left-out.md)
- [UX-3709](docs/backlog/scenarios/UX-3709-reuse-help-names-a-file-the-package-lacks.md) — [`bga reuse --help` names a file the package lacks](docs/backlog/scenarios/UX-3709-reuse-help-names-a-file-the-package-lacks.md)

**analysis**

- [UX-1807](docs/backlog/scenarios/UX-1807-identical-artifacts-under-different-keys-are-not-counted.md) — [no reading counts rebuilds whose artifact came out identical under a new key, so early cutoff has no price](docs/backlog/scenarios/UX-1807-identical-artifacts-under-different-keys-are-not-counted.md)
- [UX-1800](docs/backlog/scenarios/UX-1800-no-element-carries-how-often-its-key-changes.md) — [no element carries how often its key changes, so blast is priced as if every element changed equally often](docs/backlog/scenarios/UX-1800-no-element-carries-how-often-its-key-changes.md)
- [UX-1801](docs/backlog/scenarios/UX-1801-the-rebuild-cost-ranking-has-no-rate.md) — [the rebuild-cost ranking multiplies reach by duration but not by how often the change lands](docs/backlog/scenarios/UX-1801-the-rebuild-cost-ranking-has-no-rate.md)
- [UX-2570](docs/backlog/scenarios/UX-2570-the-page-and-analyze-carry-an-elements-wait-for-a-cpu.md) — [the page and analyze carry an element's wait for a CPU](docs/backlog/scenarios/UX-2570-the-page-and-analyze-carry-an-elements-wait-for-a-cpu.md)
- [UX-2841](docs/backlog/scenarios/UX-2841-a-capacity-bound-run-prices-its-fixes-on-the-critical-path.md) — [a capacity-bound run prices and ranks its fixes on the critical path](docs/backlog/scenarios/UX-2841-a-capacity-bound-run-prices-its-fixes-on-the-critical-path.md)
- [UX-2842](docs/backlog/scenarios/UX-2842-the-builders-advice-promises-more-than-the-cpu-floor-allows.md) — [the first action promises a saving below the run's own CPU floor](docs/backlog/scenarios/UX-2842-the-builders-advice-promises-more-than-the-cpu-floor-allows.md)
- [UX-2844](docs/backlog/scenarios/UX-2844-the-capacity-section-and-the-sweep-print-a-row-per-element.md) — [the capacity section and `bga sweep` print a row per element](docs/backlog/scenarios/UX-2844-the-capacity-section-and-the-sweep-print-a-row-per-element.md)
- [UX-1803](docs/backlog/scenarios/UX-1803-there-is-no-what-if-for-splitting-an-element.md) — [the what-if can drop an edge but cannot split an element into interface and implementation](docs/backlog/scenarios/UX-1803-there-is-no-what-if-for-splitting-an-element.md)
- [UX-1804](docs/backlog/scenarios/UX-1804-interface-churn-in-a-source-repository-is-not-measured.md) — [no reading says how often a repository's interface files change, nor which change at every release](docs/backlog/scenarios/UX-1804-interface-churn-in-a-source-repository-is-not-measured.md)
- [UX-1806](docs/backlog/scenarios/UX-1806-no-lint-names-where-a-key-quietly-re-couples.md) — [no lint names a shared include across layers, a cutter inside a waist, or an interface's runtime edge back to its implementation](docs/backlog/scenarios/UX-1806-no-lint-names-where-a-key-quietly-re-couples.md)
- [UX-1815](docs/backlog/scenarios/UX-1815-no-scorer-ranks-graph-moves-by-gain-over-cost.md) — [no scorer ranks the graph moves (split, decouple, prune, cutoff, weak edge, recc, detached tests) by gain over cost](docs/backlog/scenarios/UX-1815-no-scorer-ranks-graph-moves-by-gain-over-cost.md)
- [UX-1999](docs/backlog/scenarios/UX-1999-a-plane-2-report-that-shares-no-element-with-the-run-is-joined-without-a-word.md) — [a Plane 2 report that shares no element with the run is joined without a word](docs/backlog/scenarios/UX-1999-a-plane-2-report-that-shares-no-element-with-the-run-is-joined-without-a-word.md)
- [UX-2193](docs/backlog/scenarios/UX-2193-blast-and-whatif-exit-0-on-an-element-they-refuse.md) — [blast and whatif exit 0 on an element they refuse](docs/backlog/scenarios/UX-2193-blast-and-whatif-exit-0-on-an-element-they-refuse.md)
- [UX-2630](docs/backlog/scenarios/UX-2630-a-write-heavy-element-is-told-it-waits-when-its-file-view-is-computing.md) — [a write-heavy element is told it waits, when its `buildbox-fuse` is computing for it](docs/backlog/scenarios/UX-2630-a-write-heavy-element-is-told-it-waits-when-its-file-view-is-computing.md)
- [UX-2713](docs/backlog/scenarios/UX-2713-the-builders-sweep-breaks-ties-by-element-name.md) — [the builders sweep breaks ties by element name, so a rename changes the recommended builders](docs/backlog/scenarios/UX-2713-the-builders-sweep-breaks-ties-by-element-name.md)
- [UX-2845](docs/backlog/scenarios/UX-2845-blast-says-an-include-file-rebuilds-nothing.md) — [`bga blast` says an include file, `project.conf` or a misspelt path rebuilds nothing](docs/backlog/scenarios/UX-2845-blast-says-an-include-file-rebuilds-nothing.md)
- [UX-2846](docs/backlog/scenarios/UX-2846-an-ordinary-full-cpu-build-reports-four-violations.md) — [an ordinary build that fills its CPUs reports four violations](docs/backlog/scenarios/UX-2846-an-ordinary-full-cpu-build-reports-four-violations.md)
- [UX-2847](docs/backlog/scenarios/UX-2847-the-timeline-drops-the-arrows-of-a-build-that-fetches.md) — [the timeline drops most dependency arrows of a build that fetches](docs/backlog/scenarios/UX-2847-the-timeline-drops-the-arrows-of-a-build-that-fetches.md)
- [UX-2848](docs/backlog/scenarios/UX-2848-the-largest-saving-on-the-page-is-an-info-row.md) — [the largest saving on the page is an info row below three smaller ones](docs/backlog/scenarios/UX-2848-the-largest-saving-on-the-page-is-an-info-row.md)
- [UX-2849](docs/backlog/scenarios/UX-2849-the-shared-source-headline-counts-another-row-than-its-body.md) — [the shared-source headline counts a different row from its own body](docs/backlog/scenarios/UX-2849-the-shared-source-headline-counts-another-row-than-its-body.md)
- [UX-2850](docs/backlog/scenarios/UX-2850-compare-calls-an-even-slowdown-on-one-cpu-model-a-regression.md) — [`bga compare` calls an even slowdown on one CPU model a regression](docs/backlog/scenarios/UX-2850-compare-calls-an-even-slowdown-on-one-cpu-model-a-regression.md)
- [UX-2852](docs/backlog/scenarios/UX-2852-churn-names-the-element-where-the-edits-were-in-its-include.md) — [churn's "Edited often" names the element when the edits were in its include](docs/backlog/scenarios/UX-2852-churn-names-the-element-where-the-edits-were-in-its-include.md)
- [UX-2853](docs/backlog/scenarios/UX-2853-a-page-fold-prints-raw-microseconds-and-one-table-is-forty-rows.md) — [a page fold prints raw microseconds, and one table is forty rows open](docs/backlog/scenarios/UX-2853-a-page-fold-prints-raw-microseconds-and-one-table-is-forty-rows.md)
- [UX-2854](docs/backlog/scenarios/UX-2854-a-published-pages-commands-name-the-capture-hosts-paths.md) — [a published page's commands name the capture host's paths](docs/backlog/scenarios/UX-2854-a-published-pages-commands-name-the-capture-hosts-paths.md)
- [UX-2855](docs/backlog/scenarios/UX-2855-five-dead-ends-where-a-message-does-not-name-the-next-command.md) — [five messages stop the reader without a command that works](docs/backlog/scenarios/UX-2855-five-dead-ends-where-a-message-does-not-name-the-next-command.md)
- [UX-2900](docs/backlog/scenarios/UX-2900-every-analysis-command-ends-in-a-next-step-that-runs.md) — [every analysis command ends in a next step that runs](docs/backlog/scenarios/UX-2900-every-analysis-command-ends-in-a-next-step-that-runs.md)
- [UX-2901](docs/backlog/scenarios/UX-2901-blast-names-what-fixing-and-how-often.md) — [`blast` ends by asking what the fix is worth](docs/backlog/scenarios/UX-2901-blast-names-what-fixing-and-how-often.md)
- [UX-2902](docs/backlog/scenarios/UX-2902-whatif-ends-by-asking-what-the-fix-rebuilds.md) — [`whatif` with a selection ends by asking what the fix rebuilds](docs/backlog/scenarios/UX-2902-whatif-ends-by-asking-what-the-fix-rebuilds.md)
- [UX-2903](docs/backlog/scenarios/UX-2903-correlate-ends-by-pricing-its-top-element.md) — [`correlate` ends by pricing the element it names first](docs/backlog/scenarios/UX-2903-correlate-ends-by-pricing-its-top-element.md)
- [UX-2904](docs/backlog/scenarios/UX-2904-sweep-and-floors-end-in-the-builders-to-try.md) — [`sweep` and `floors` end in the builders value to try](docs/backlog/scenarios/UX-2904-sweep-and-floors-end-in-the-builders-to-try.md)
- [UX-2905](docs/backlog/scenarios/UX-2905-compare-ends-in-a-step-chosen-by-its-verdict.md) — [`compare` ends in a step chosen by its verdict](docs/backlog/scenarios/UX-2905-compare-ends-in-a-step-chosen-by-its-verdict.md)
- [UX-2906](docs/backlog/scenarios/UX-2906-the-command-json-outputs-publish-their-next-steps.md) — [the commands' JSON outputs publish their next steps](docs/backlog/scenarios/UX-2906-the-command-json-outputs-publish-their-next-steps.md)
- [UX-2907](docs/backlog/scenarios/UX-2907-a-sibling-plane2-json-holding-a-list-crashes-analyze-and-compare.md) — [a sibling plane2.json holding a JSON list crashes `analyze` and `compare`](docs/backlog/scenarios/UX-2907-a-sibling-plane2-json-holding-a-list-crashes-analyze-and-compare.md)
- [UX-2920](docs/backlog/scenarios/UX-2920-the-first-action-prints-the-builders-sweeps-saving-beside-a-notparallel-step.md) — [the first action prints the builders sweep's saving beside a `notparallel` step](docs/backlog/scenarios/UX-2920-the-first-action-prints-the-builders-sweeps-saving-beside-a-notparallel-step.md)
- [UX-2921](docs/backlog/scenarios/UX-2921-the-runbook-of-a-capacity-bound-run-opens-on-the-chain-and-a-chain-bound-one-gives-one-command-twice.md) — [the runbook of a capacity-bound run opens on the chain, and a chain-bound one gives one command twice](docs/backlog/scenarios/UX-2921-the-runbook-of-a-capacity-bound-run-opens-on-the-chain-and-a-chain-bound-one-gives-one-command-twice.md)
- [UX-2923](docs/backlog/scenarios/UX-2923-a-wait-finding-is-high-whatever-its-size-so-the-list-opens-on-0-0.md) — [a wait finding is High whatever its size, so the list opens on 0.0%](docs/backlog/scenarios/UX-2923-a-wait-finding-is-high-whatever-its-size-so-the-list-opens-on-0-0.md)
- [UX-2926](docs/backlog/scenarios/UX-2926-the-ranked-serial-chains-are-forty-pairs-of-a-handful-of-elements.md) — [the ranked serial chains are forty pairs of a handful of elements](docs/backlog/scenarios/UX-2926-the-ranked-serial-chains-are-forty-pairs-of-a-handful-of-elements.md)
- [UX-2929](docs/backlog/scenarios/UX-2929-a-copied-finding-leaves-out-its-next-step-and-prints-payload-keys.md) — [a copied finding leaves out its next step and prints payload keys](docs/backlog/scenarios/UX-2929-a-copied-finding-leaves-out-its-next-step-and-prints-payload-keys.md)
- [UX-2930](docs/backlog/scenarios/UX-2930-an-elements-card-repeats-its-lead-and-marks-an-absent-measurement-high.md) — [an element's card repeats its lead and marks an absent measurement High](docs/backlog/scenarios/UX-2930-an-elements-card-repeats-its-lead-and-marks-an-absent-measurement-high.md)
- [UX-2938](docs/backlog/scenarios/UX-2938-a-replay-leaves-out-what-waited-for-a-dropped-task.md) — [a replay leaves out the builds that waited for a dropped task](docs/backlog/scenarios/UX-2938-a-replay-leaves-out-what-waited-for-a-dropped-task.md)
- [UX-3220](docs/backlog/scenarios/UX-3220-analyze-ranks-a-7-s-element-first-where-correlate-holds-an-18-s-restructuring.md) — [`analyze` ranks a 7 s element first where `correlate` holds an 18 s restructuring](docs/backlog/scenarios/UX-3220-analyze-ranks-a-7-s-element-first-where-correlate-holds-an-18-s-restructuring.md)
- [UX-3221](docs/backlog/scenarios/UX-3221-correlate-prints-no-command-to-price-its-restructuring.md) — [`correlate` prints no command to price its restructuring](docs/backlog/scenarios/UX-3221-correlate-prints-no-command-to-price-its-restructuring.md)
- [UX-3222](docs/backlog/scenarios/UX-3222-whatif-and-correlate-disagree-on-the-same-never-read-edges.md) — [`whatif` and `correlate` disagree on the same never-read edges](docs/backlog/scenarios/UX-3222-whatif-and-correlate-disagree-on-the-same-never-read-edges.md)
- [UX-3223](docs/backlog/scenarios/UX-3223-the-measure-again-step-is-refused-on-the-same-cache.md) — [`analyze`'s printed measure-again step is refused on the same cache](docs/backlog/scenarios/UX-3223-the-measure-again-step-is-refused-on-the-same-cache.md)
- [UX-3224](docs/backlog/scenarios/UX-3224-comparing-with-the-earlier-full-run-takes-guessing.md) — [comparing with the earlier full run takes guessing](docs/backlog/scenarios/UX-3224-comparing-with-the-earlier-full-run-takes-guessing.md)
- [UX-3225](docs/backlog/scenarios/UX-3225-snapshot-help-does-not-say-the-trace-defaults.md) — [`snapshot --help` does not say which trace flags are on by default](docs/backlog/scenarios/UX-3225-snapshot-help-does-not-say-the-trace-defaults.md)
- [UX-3226](docs/backlog/scenarios/UX-3226-a-notparallel-fix-is-priced-as-an-instant-element.md) — [a `notparallel` fix is priced as if the element became instant](docs/backlog/scenarios/UX-3226-a-notparallel-fix-is-priced-as-an-instant-element.md)
- [UX-3227](docs/backlog/scenarios/UX-3227-a-codegen-edge-is-priced-at-zero-on-its-own.md) — [a codegen edge drop is priced at zero on its own](docs/backlog/scenarios/UX-3227-a-codegen-edge-is-priced-at-zero-on-its-own.md)
- [UX-3228](docs/backlog/scenarios/UX-3228-the-report-denies-the-cpu-accounting-it-uses.md) — [the report denies the CPU accounting it uses](docs/backlog/scenarios/UX-3228-the-report-denies-the-cpu-accounting-it-uses.md)
- [UX-3229](docs/backlog/scenarios/UX-3229-whatif-refuses-an-element-and-an-edge-on-a-wall-it-zeroed-itself.md) — [`whatif` refuses an element's CPU against a wall it zeroed itself](docs/backlog/scenarios/UX-3229-whatif-refuses-an-element-and-an-edge-on-a-wall-it-zeroed-itself.md)
- [UX-3310](docs/backlog/scenarios/UX-3310-a-capture-opens-by-folder-or-bundle-with-no-project.md) — [a capture opens by its folder or its bundle, with no project](docs/backlog/scenarios/UX-3310-a-capture-opens-by-folder-or-bundle-with-no-project.md)
- [UX-3311](docs/backlog/scenarios/UX-3311-help-groups-the-commands-by-what-they-need.md) — [`bga --help` groups the commands by what they need](docs/backlog/scenarios/UX-3311-help-groups-the-commands-by-what-they-need.md)
- [UX-3312](docs/backlog/scenarios/UX-3312-each-commands-help-opens-with-what-it-needs.md) — [each command's help opens with what it needs](docs/backlog/scenarios/UX-3312-each-commands-help-opens-with-what-it-needs.md)
- [UX-3314](docs/backlog/scenarios/UX-3314-timeline-help-names-the-file-it-writes.md) — [`bga timeline --help` names the file it writes](docs/backlog/scenarios/UX-3314-timeline-help-names-the-file-it-writes.md)
- [UX-3392](docs/backlog/scenarios/UX-3392-the-recc-finding-tells-a-farm-user-to-turn-the-farm-off.md) — [the recc finding tells a farm user to turn the farm off](docs/backlog/scenarios/UX-3392-the-recc-finding-tells-a-farm-user-to-turn-the-farm-off.md)
- [UX-3411](docs/backlog/scenarios/UX-3411-one-wrong-typed-member-of-a-run-context-stops-every-command.md) — [one wrong-typed member of a run context stops every command](docs/backlog/scenarios/UX-3411-one-wrong-typed-member-of-a-run-context-stops-every-command.md)
- [UX-3413](docs/backlog/scenarios/UX-3413-whatif-prints-two-baselines-for-one-run.md) — [`whatif` prints two baselines for one capacity-bound run](docs/backlog/scenarios/UX-3413-whatif-prints-two-baselines-for-one-run.md)
- [UX-3414](docs/backlog/scenarios/UX-3414-blast-counts-runtime-edges-as-rebuilds.md) — [`blast` and the reach figures count runtime edges as rebuilds](docs/backlog/scenarios/UX-3414-blast-counts-runtime-edges-as-rebuilds.md)
- [UX-3415](docs/backlog/scenarios/UX-3415-compare-judges-inside-its-own-control-groups-noise.md) — [`compare` judges a total that its own unchanged elements contradict](docs/backlog/scenarios/UX-3415-compare-judges-inside-its-own-control-groups-noise.md)
- [UX-3418](docs/backlog/scenarios/UX-3418-a-pinned-elements-worth-ignores-a-full-host.md) — [The worth of removing `notparallel` ignores a full host](docs/backlog/scenarios/UX-3418-a-pinned-elements-worth-ignores-a-full-host.md)
- [UX-3420](docs/backlog/scenarios/UX-3420-the-joint-savings-sum-has-no-visible-terms.md) — [The joint saving's `alone` sum has no visible terms](docs/backlog/scenarios/UX-3420-the-joint-savings-sum-has-no-visible-terms.md)
- [UX-3421](docs/backlog/scenarios/UX-3421-the-first-element-to-fix-is-not-the-first-fix.md) — [`the first element to fix` stands under a larger fix](docs/backlog/scenarios/UX-3421-the-first-element-to-fix-is-not-the-first-fix.md)
- [UX-3451](docs/backlog/scenarios/UX-3451-blast-reads-the-files-where-bst-is-missing.md) — [`bga blast --no-cost` reads the `.bst` files where `bst` is missing](docs/backlog/scenarios/UX-3451-blast-reads-the-files-where-bst-is-missing.md)
- [UX-3701](docs/backlog/scenarios/UX-3701-correlate-does-not-say-that-opened-files-were-not-recorded.md) — [`bga correlate` names no never-read dependency and does not say that the capture never looked](docs/backlog/scenarios/UX-3701-correlate-does-not-say-that-opened-files-were-not-recorded.md)

**capture**

- [UX-2225](docs/backlog/scenarios/UX-2225-a-hook-that-needs-a-newer-glibc-than-the-sandbox-fails-every-sandbox.md) — [a hook that needs a newer glibc than the sandbox fails every sandbox](docs/backlog/scenarios/UX-2225-a-hook-that-needs-a-newer-glibc-than-the-sandbox-fails-every-sandbox.md)
- [UX-2271](docs/backlog/scenarios/UX-2271-the-vcpu-meter-runs-n-virtual-cores-by-processor-sharing-the-real-running-processes-counted.md) — [the vCPU meter runs N virtual cores by processor sharing, the real running processes counted](docs/backlog/scenarios/UX-2271-the-vcpu-meter-runs-n-virtual-cores-by-processor-sharing-the-real-running-processes-counted.md)
- [UX-2272](docs/backlog/scenarios/UX-2272-a-payload-charges-each-compile-steps-declared-virtual-seconds-then-runs-the-real-tool.md) — [a payload charges each compile step's declared virtual seconds, then runs the real tool](docs/backlog/scenarios/UX-2272-a-payload-charges-each-compile-steps-declared-virtual-seconds-then-runs-the-real-tool.md)
- [UX-2273](docs/backlog/scenarios/UX-2273-a-modelled-capture-reads-its-sensors-from-the-meter-only-under-a-live-manifest-and-every-file-it-leaves-says-modelled.md) — [a modelled capture reads its sensors from the meter, only under a live manifest, and every file it leaves says modelled](docs/backlog/scenarios/UX-2273-a-modelled-capture-reads-its-sensors-from-the-meter-only-under-a-live-manifest-and-every-file-it-leaves-says-modelled.md)
- [UX-2274](docs/backlog/scenarios/UX-2274-a-seeded-generator-writes-a-buildstream-project-from-named-topology-parameters.md) — [a seeded generator writes a BuildStream project from named topology parameters](docs/backlog/scenarios/UX-2274-a-seeded-generator-writes-a-buildstream-project-from-named-topology-parameters.md)
- [UX-2275](docs/backlog/scenarios/UX-2275-the-lab-builds-a-topology-at-each-n-and-arm-reaps-every-run-and-refuses-a-saturated-harness.md) — [the lab builds a topology at each N and arm, reaps every run, and refuses a saturated harness](docs/backlog/scenarios/UX-2275-the-lab-builds-a-topology-at-each-n-and-arm-reaps-every-run-and-refuses-a-saturated-harness.md)
- [UX-2276](docs/backlog/scenarios/UX-2276-the-invariant-checkers-read-every-modelled-capture.md) — [the invariant checkers read every modelled capture](docs/backlog/scenarios/UX-2276-the-invariant-checkers-read-every-modelled-capture.md)
- [UX-2277](docs/backlog/scenarios/UX-2277-the-labs-per-tool-cost-table-reads-process-accounting.md) — [the lab's per-tool cost table reads process accounting](docs/backlog/scenarios/UX-2277-the-labs-per-tool-cost-table-reads-process-accounting.md)
- [UX-2270](docs/backlog/scenarios/UX-2270-the-jobserver-arms-are-modelled-at-n-virtual-cores-with-real-tools-and-fake-work.md) — [the jobserver arms are modelled at N virtual cores with real tools and fake work](docs/backlog/scenarios/UX-2270-the-jobserver-arms-are-modelled-at-n-virtual-cores-with-real-tools-and-fake-work.md)
- [UX-2065](docs/backlog/scenarios/UX-2065-a-relay-whose-sub-pool-cannot-open-leaks-its-empty-pipe-into-the-command.md) — [a relay whose sub-pool cannot open leaks its empty pipe into the command](docs/backlog/scenarios/UX-2065-a-relay-whose-sub-pool-cannot-open-leaks-its-empty-pipe-into-the-command.md)
- [UX-2062](docs/backlog/scenarios/UX-2062-a-recipe-that-strips-makeflags-below-a-pool-runs-its-make-at-its-own-width.md) — [a recipe that strips MAKEFLAGS below a pool runs its make at its own width](docs/backlog/scenarios/UX-2062-a-recipe-that-strips-makeflags-below-a-pool-runs-its-make-at-its-own-width.md)
- [UX-2011](docs/backlog/scenarios/UX-2011-a-proc-less-middle-make-on-a-plain-line-doubles-mains-overrun.md) — [a /proc-less middle make on a plain line doubles main's overrun](docs/backlog/scenarios/UX-2011-a-proc-less-middle-make-on-a-plain-line-doubles-mains-overrun.md)
- [UX-2311](docs/backlog/scenarios/UX-2311-a-vfork-child-beside-a-leader-still-exiting-rewrites-its-owners-window.md) — [a vfork child beside a leader still exiting rewrites its owner's window](docs/backlog/scenarios/UX-2311-a-vfork-child-beside-a-leader-still-exiting-rewrites-its-owners-window.md)
- [UX-2201](docs/backlog/scenarios/UX-2201-snapshot-bst-patch-wants-bst-on-path-where-the-guide-names-it-after-the-separator.md) — [`snapshot --bst-patch` wants `bst` on PATH where the guide names it after the separator](docs/backlog/scenarios/UX-2201-snapshot-bst-patch-wants-bst-on-path-where-the-guide-names-it-after-the-separator.md)
- [UX-2200](docs/backlog/scenarios/UX-2200-a-shell-wrapper-named-bst-is-refused-for-an-interpreter-that-is-executable.md) — [a shell wrapper named `bst` is refused for an interpreter that is executable](docs/backlog/scenarios/UX-2200-a-shell-wrapper-named-bst-is-refused-for-an-interpreter-that-is-executable.md)
- [UX-2222](docs/backlog/scenarios/UX-2222-the-ledger-never-joins-a-scheduler-row-to-an-element.md) — [the ledger never joins a bst-scheduler row to an element by pid](docs/backlog/scenarios/UX-2222-the-ledger-never-joins-a-scheduler-row-to-an-element.md)
- [UX-2252](docs/backlog/scenarios/UX-2252-the-patched-pool-opens-at-the-hosts-cpus-not-the-usable-ones.md) — [the patched pool opens at the host's CPUs, not the ones the build may use](docs/backlog/scenarios/UX-2252-the-patched-pool-opens-at-the-hosts-cpus-not-the-usable-ones.md)
- [UX-2223](docs/backlog/scenarios/UX-2223-a-patched-capture-says-so-in-its-run-context.md) — [a patched capture says so in its run context](docs/backlog/scenarios/UX-2223-a-patched-capture-says-so-in-its-run-context.md)
- [UX-2220](docs/backlog/scenarios/UX-2220-a-dead-bsts-refund-waits-for-its-own-session-sandboxes.md) — [a dead bst's refund waits for its own-session sandboxes](docs/backlog/scenarios/UX-2220-a-dead-bsts-refund-waits-for-its-own-session-sandboxes.md)
- [UX-2217](docs/backlog/scenarios/UX-2217-the-patch-lane-has-a-guide-section-and-a-protocol-actor.md) — [the patch lane has a guide section and a protocol actor](docs/backlog/scenarios/UX-2217-the-patch-lane-has-a-guide-section-and-a-protocol-actor.md)
- [UX-2235](docs/backlog/scenarios/UX-2235-the-make-relays-books-test-reds-intermittently-in-ci.md) — [the make relay's books test reds intermittently in CI](docs/backlog/scenarios/UX-2235-the-make-relays-books-test-reds-intermittently-in-ci.md)
- [UX-2216](docs/backlog/scenarios/UX-2216-the-patched-single-pool-is-read-against-off-and-todays-auto.md) — [the patched single pool is read against off and today's auto](docs/backlog/scenarios/UX-2216-the-patched-single-pool-is-read-against-off-and-todays-auto.md)
- [UX-2215](docs/backlog/scenarios/UX-2215-the-builder-token-is-held-around-the-sandbox-run-not-staging.md) — [the builder token is held around the sandbox run, not through staging and commit](docs/backlog/scenarios/UX-2215-the-builder-token-is-held-around-the-sandbox-run-not-staging.md)
- [UX-2250](docs/backlog/scenarios/UX-2250-the-owner-reading-carries-the-patched-pool.md) — [the owner's reading carries the patched pool's three arms](docs/backlog/scenarios/UX-2250-the-owner-reading-carries-the-patched-pool.md)
- [UX-2291](docs/backlog/scenarios/UX-2291-a-relayed-make-4-4-with-stdout-and-stderr-closed-under-recursive-output-sync-mints.md) — [a relayed make 4.4 with stdout and stderr closed under recursive output sync mints](docs/backlog/scenarios/UX-2291-a-relayed-make-4-4-with-stdout-and-stderr-closed-under-recursive-output-sync-mints.md)
- [UX-2290](docs/backlog/scenarios/UX-2290-a-relayed-make-before-4-4-with-stdout-and-stderr-closed-under-output-sync-segfaults.md) — [a relayed make before 4.4 with stdout and stderr closed, under output sync, segfaults](docs/backlog/scenarios/UX-2290-a-relayed-make-before-4-4-with-stdout-and-stderr-closed-under-output-sync-segfaults.md)
- [UX-2063](docs/backlog/scenarios/UX-2063-a-gated-make-with-stdout-or-stderr-closed-under-output-sync-lets-its-children-mint.md) — [a gated make with stdout or stderr closed, under output sync, lets its children mint](docs/backlog/scenarios/UX-2063-a-gated-make-with-stdout-or-stderr-closed-under-output-sync-lets-its-children-mint.md)
- [UX-2293](docs/backlog/scenarios/UX-2293-a-recipe-writing-to-a-closed-stdout-under-output-sync-ends-make-rc-0-once-filled.md) — [a recipe writing to a closed stdout under output sync ends make rc 0 once filled](docs/backlog/scenarios/UX-2293-a-recipe-writing-to-a-closed-stdout-under-output-sync-ends-make-rc-0-once-filled.md)
- [UX-2292](docs/backlog/scenarios/UX-2292-a-dead-auth-word-naming-a-filled-stdio-ahead-of-the-live-word-puts-the-pool-on-that-fd.md) — [a dead auth word naming a filled stdio ahead of the live word puts the pool on that fd](docs/backlog/scenarios/UX-2292-a-dead-auth-word-naming-a-filled-stdio-ahead-of-the-live-word-puts-the-pool-on-that-fd.md)
- [UX-2294](docs/backlog/scenarios/UX-2294-more-than-eight-dead-auth-words-leave-a-closed-stdio-unfilled.md) — [more than eight dead auth words leave a closed stdio unfilled](docs/backlog/scenarios/UX-2294-more-than-eight-dead-auth-words-leave-a-closed-stdio-unfilled.md)
- [UX-2295](docs/backlog/scenarios/UX-2295-a-backslashed-auth-option-hides-a-magic-link-word-from-jsgate.md) — [a backslashed auth option hides a magic-link word from jsgate](docs/backlog/scenarios/UX-2295-a-backslashed-auth-option-hides-a-magic-link-word-from-jsgate.md)
- [UX-2296](docs/backlog/scenarios/UX-2296-a-live-relative-auth-word-that-names-a-stdio-after-make-s-chdir-is-filled-into.md) — [a live relative auth word that names a stdio after make's chdir is filled into](docs/backlog/scenarios/UX-2296-a-live-relative-auth-word-that-names-a-stdio-after-make-s-chdir-is-filled-into.md)
- [UX-2370](docs/backlog/scenarios/UX-2370-the-patched-arms-extra-cpu-is-split-by-element-and-process.md) — [the patched arm's extra CPU is split by element and process](docs/backlog/scenarios/UX-2370-the-patched-arms-extra-cpu-is-split-by-element-and-process.md)
- [UX-2221](docs/backlog/scenarios/UX-2221-the-pool-controller-can-withdraw-a-token-the-scheduler-holds.md) — [the PoolController can withdraw a token the patched scheduler holds](docs/backlog/scenarios/UX-2221-the-pool-controller-can-withdraw-a-token-the-scheduler-holds.md)
- [UX-2141](docs/backlog/scenarios/UX-2141-does-grant-order-ever-cost-a-giant-beside-a-wide-sibling.md) — [does grant order ever cost: a giant beside a wide non-critical sibling](docs/backlog/scenarios/UX-2141-does-grant-order-ever-cost-a-giant-beside-a-wide-sibling.md)
- [UX-2313](docs/backlog/scenarios/UX-2313-a-meter-that-closes-without-its-closing-row-settles-its-runs-as-passed-costs-kept.md) — [a meter that closes without its closing row settles its runs as passed, costs kept](docs/backlog/scenarios/UX-2313-a-meter-that-closes-without-its-closing-row-settles-its-runs-as-passed-costs-kept.md)
- [UX-2312](docs/backlog/scenarios/UX-2312-a-folded-assembler-never-reaches-the-topology-so-its-real-as-starts-read-as-free-runs.md) — [a folded assembler never reaches the topology, so its real as STARTs read as free runs](docs/backlog/scenarios/UX-2312-a-folded-assembler-never-reaches-the-topology-so-its-real-as-starts-read-as-free-runs.md)
- [UX-2330](docs/backlog/scenarios/UX-2330-the-lab-s-stager-needs-a-ninja-that-no-pin-names-so-its-real-path-cannot-stage.md) — [the lab's stager needs a ninja that no pin names, so its real path cannot stage](docs/backlog/scenarios/UX-2330-the-lab-s-stager-needs-a-ninja-that-no-pin-names-so-its-real-path-cannot-stage.md)
- [UX-2331](docs/backlog/scenarios/UX-2331-a-generated-recipe-installs-with-mkdir-and-cp-which-the-staged-toolchain-does-not-have.md) — [a generated recipe installs with mkdir and cp, which the staged toolchain does not have](docs/backlog/scenarios/UX-2331-a-generated-recipe-installs-with-mkdir-and-cp-which-the-staged-toolchain-does-not-have.md)
- [UX-2332](docs/backlog/scenarios/UX-2332-the-lab-cannot-kill-bst-mid-build-so-it-cannot-see-the-books-a-killed-bst-leaves.md) — [the lab cannot kill bst mid-build, so it cannot see the books a killed bst leaves](docs/backlog/scenarios/UX-2332-the-lab-cannot-kill-bst-mid-build-so-it-cannot-see-the-books-a-killed-bst-leaves.md)
- [UX-2334](docs/backlog/scenarios/UX-2334-a-generated-make-recipe-passes-jn-on-argv-so-bga-injects-no-pool-and-every-pool-arm-runs-as-off.md) — [a generated make recipe passes -jN on argv, so bga injects no pool and every pool arm runs as off](docs/backlog/scenarios/UX-2334-a-generated-make-recipe-passes-jn-on-argv-so-bga-injects-no-pool-and-every-pool-arm-runs-as-off.md)
- [UX-2356](docs/backlog/scenarios/UX-2356-the-arms-ticket-count-reads-a-field-the-report-dropped.md) — [the arms' ticket count reads a field the report dropped](docs/backlog/scenarios/UX-2356-the-arms-ticket-count-reads-a-field-the-report-dropped.md)
- [UX-2226](docs/backlog/scenarios/UX-2226-a-retried-failed-build-loads-a-stale-hook-from-its-cached-buildtree.md) — [a retried failed build loads a stale hook from its cached buildtree](docs/backlog/scenarios/UX-2226-a-retried-failed-build-loads-a-stale-hook-from-its-cached-buildtree.md)
- [UX-2236](docs/backlog/scenarios/UX-2236-a-late-bst-kill-reads-balanced-false-one-token-short.md) — [a late bst kill reads balanced false, one token short](docs/backlog/scenarios/UX-2236-a-late-bst-kill-reads-balanced-false-one-token-short.md)
- [UX-2336](docs/backlog/scenarios/UX-2336-a-second-unwind-signal-after-the-lab-restores-its-handlers-kills-it-by-the-default-action.md) — [a second unwind signal after the lab restores its handlers kills it by the default action](docs/backlog/scenarios/UX-2336-a-second-unwind-signal-after-the-lab-restores-its-handlers-kills-it-by-the-default-action.md)
- [UX-2335](docs/backlog/scenarios/UX-2335-c3-cannot-judge-a-pool-whose-clients-are-all-plain-make-because-make-writes-no-ledger-rows.md) — [C3 cannot judge a pool whose clients are all plain make, because make writes no ledger rows](docs/backlog/scenarios/UX-2335-c3-cannot-judge-a-pool-whose-clients-are-all-plain-make-because-make-writes-no-ledger-rows.md)
- [UX-2450](docs/backlog/scenarios/UX-2450-one-tick-preempted-between-its-clock-reads-unjudges-c2-and-c4-on-every-n-4-run.md) — [one tick preempted between its clock reads unjudges C2 and C4 on every N 4 run](docs/backlog/scenarios/UX-2450-one-tick-preempted-between-its-clock-reads-unjudges-c2-and-c4-on-every-n-4-run.md)
- [UX-2333](docs/backlog/scenarios/UX-2333-the-lab-s-reference-bounds-are-never-applied-so-every-real-run-is-judged-on-provisional-ones.md) — [the lab's reference bounds are never applied, so every real run is judged on provisional ones](docs/backlog/scenarios/UX-2333-the-lab-s-reference-bounds-are-never-applied-so-every-real-run-is-judged-on-provisional-ones.md)
- [UX-2435](docs/backlog/scenarios/UX-2435-the-proxy-refund-cells-assume-a-16-page-pipe-and-red-on-3-14.md) — [the proxy refund cells assume a 16-page pipe and red on 3.14](docs/backlog/scenarios/UX-2435-the-proxy-refund-cells-assume-a-16-page-pipe-and-red-on-3-14.md)
- [UX-2371](docs/backlog/scenarios/UX-2371-sh-and-buildbox-fuse-cpu-is-attributed-to-no-element.md) — [`sh` and `buildbox-fuse` CPU is attributed to no element](docs/backlog/scenarios/UX-2371-sh-and-buildbox-fuse-cpu-is-attributed-to-no-element.md)
- [UX-1931](docs/backlog/scenarios/UX-1931-the-captures-signals-and-stdio-have-no-single-owner.md) — [the capture's signals and stdio have no single owner, so a hangup or a dead terminal loses the run](docs/backlog/scenarios/UX-1931-the-captures-signals-and-stdio-have-no-single-owner.md)
- [UX-1825](docs/backlog/scenarios/UX-1825-a-sighup-during-the-captures-teardown-kills-the-run.md) — [a SIGHUP during the capture's teardown kills the run before its status files](docs/backlog/scenarios/UX-1825-a-sighup-during-the-captures-teardown-kills-the-run.md)
- [UX-2232](docs/backlog/scenarios/UX-2232-a-sigint-before-bsts-exec-crashes-the-keeper-without-d.md) — [a SIGINT before bst's exec crashes the keeper without D](docs/backlog/scenarios/UX-2232-a-sigint-before-bsts-exec-crashes-the-keeper-without-d.md)
- [UX-2233](docs/backlog/scenarios/UX-2233-a-privileged-launch-binary-clears-the-keepers-death-signal.md) — [a privileged launch binary clears the keeper's death signal](docs/backlog/scenarios/UX-2233-a-privileged-launch-binary-clears-the-keepers-death-signal.md)
- [UX-2234](docs/backlog/scenarios/UX-2234-a-signal-the-keeper-does-not-forward-kills-it-without-d.md) — [a signal the keeper does not forward kills it without D](docs/backlog/scenarios/UX-2234-a-signal-the-keeper-does-not-forward-kills-it-without-d.md)
- [UX-2431](docs/backlog/scenarios/UX-2431-the-builds-buildbox-casd-outlives-the-capture-after-the-grace-escalation.md) — [the build's buildbox-casd outlives the capture after the grace escalation](docs/backlog/scenarios/UX-2431-the-builds-buildbox-casd-outlives-the-capture-after-the-grace-escalation.md)
- [UX-2432](docs/backlog/scenarios/UX-2432-sighup-to-the-tracer-leaves-the-keeper-and-bsts-tree-running.md) — [SIGHUP to the tracer leaves the keeper and bst's tree running](docs/backlog/scenarios/UX-2432-sighup-to-the-tracer-leaves-the-keeper-and-bsts-tree-running.md)
- [UX-2590](docs/backlog/scenarios/UX-2590-artifact-weights-finds-no-artifact-on-a-real-capture.md) — [`--artifact-weights` finds no artifact on a real capture, because the graph carries the abbreviated key](docs/backlog/scenarios/UX-2590-artifact-weights-finds-no-artifact-on-a-real-capture.md)
- [UX-2283](docs/backlog/scenarios/UX-2283-the-hook-splits-each-processs-wall-into-cpu-run-queue-wait-and-blocked-time.md) — [the hook splits each process's wall into CPU, run-queue wait and blocked time](docs/backlog/scenarios/UX-2283-the-hook-splits-each-processs-wall-into-cpu-run-queue-wait-and-blocked-time.md)
- [UX-2500](docs/backlog/scenarios/UX-2500-a-cold-arm-wipes-the-callers-buildstream-cache.md) — [a cold arm wipes the caller's BuildStream cache, and the owner's reading asks for `/nix` and runs from `/tmp`](docs/backlog/scenarios/UX-2500-a-cold-arm-wipes-the-callers-buildstream-cache.md)
- [UX-2501](docs/backlog/scenarios/UX-2501-the-giant-spends-its-wall-writing-its-own-sources.md) — [the giant spends its wall writing its own sources, so the 16-core reading cannot show a saving](docs/backlog/scenarios/UX-2501-the-giant-spends-its-wall-writing-its-own-sources.md)
- [UX-1548](docs/backlog/scenarios/UX-1548-the-16-core-three-arm-subpool-measurement-ceiling-widen-adaptive-is-pending.md) — [the 16-core three-arm subpool measurement (ceiling, widen, adaptive) is pending](docs/backlog/scenarios/UX-1548-the-16-core-three-arm-subpool-measurement-ceiling-widen-adaptive-is-pending.md)
- [UX-1520](docs/backlog/scenarios/UX-1520-no-saving-is-measured-on-the-hardened-jobserver.md) — [no saving or overhead is measured on the hardened jobserver](docs/backlog/scenarios/UX-1520-no-saving-is-measured-on-the-hardened-jobserver.md)
- [UX-2502](docs/backlog/scenarios/UX-2502-what-each-further-slot-buys-is-unmeasured.md) — [what each further jobserver slot buys on a 16-core, 32-thread host is unmeasured](docs/backlog/scenarios/UX-2502-what-each-further-slot-buys-is-unmeasured.md)
- [UX-2504](docs/backlog/scenarios/UX-2504-the-arms-script-fails-obscurely-without-usr-bin-time.md) — [`graviton_arms.sh` fails obscurely on a host without `/usr/bin/time`](docs/backlog/scenarios/UX-2504-the-arms-script-fails-obscurely-without-usr-bin-time.md)
- [UX-2503](docs/backlog/scenarios/UX-2503-several-wide-cxx-elements-at-once-are-unread-against-a-fixed-j.md) — [several wide C++ elements at once are unread against a hand-picked `--max-jobs`](docs/backlog/scenarios/UX-2503-several-wide-cxx-elements-at-once-are-unread-against-a-fixed-j.md)
- [UX-2592](docs/backlog/scenarios/UX-2592-the-anonymized-export-refuses-a-current-capture.md) — [`bga bundle --anonymize` refuses a current capture, on value paths the policy never learned](docs/backlog/scenarios/UX-2592-the-anonymized-export-refuses-a-current-capture.md)
- [UX-2230](docs/backlog/scenarios/UX-2230-a-jobserver-capture-s-plane2-json-is-refused-by-the-export-policy.md) — [a jobserver capture's plane2.json is refused by the export policy](docs/backlog/scenarios/UX-2230-a-jobserver-capture-s-plane2-json-is-refused-by-the-export-policy.md)
- [UX-2710](docs/backlog/scenarios/UX-2710-the-residue-scan-refuses-a-real-capture-on-the-exports-own-words.md) — [the residue scan refuses a real capture on words the export wrote itself](docs/backlog/scenarios/UX-2710-the-residue-scan-refuses-a-real-capture-on-the-exports-own-words.md)
- [UX-2711](docs/backlog/scenarios/UX-2711-a-shift-off-the-grid-changes-what-analyze-reads.md) — [the anonymized export's time shift moves spans off the analyzer's grid](docs/backlog/scenarios/UX-2711-a-shift-off-the-grid-changes-what-analyze-reads.md)
- [UX-2712](docs/backlog/scenarios/UX-2712-a-private-plugin-kind-refuses-the-export.md) — [a private plugin kind refuses the whole anonymized export](docs/backlog/scenarios/UX-2712-a-private-plugin-kind-refuses-the-export.md)
- [UX-2716](docs/backlog/scenarios/UX-2716-a-grep-patterns-capitals-travel-as-task-words.md) — [a grep pattern's capitals travel in an anonymized command line as task words](docs/backlog/scenarios/UX-2716-a-grep-patterns-capitals-travel-as-task-words.md)
- [UX-2717](docs/backlog/scenarios/UX-2717-a-private-cmake-macro-name-travels.md) — [a project's own `CMAKE_*` macro name travels in an anonymized command line](docs/backlog/scenarios/UX-2717-a-private-cmake-macro-name-travels.md)
- [UX-2718](docs/backlog/scenarios/UX-2718-a-version-in-a-path-reads-as-a-measurement.md) — [a version directory refuses the anonymized export when a measurement has the same digits](docs/backlog/scenarios/UX-2718-a-version-in-a-path-reads-as-a-measurement.md)
- [UX-2714](docs/backlog/scenarios/UX-2714-the-raw-logs-keep-the-wall-clock-date.md) — [an anonymized bundle's raw logs keep the real date every other member shifts away](docs/backlog/scenarios/UX-2714-the-raw-logs-keep-the-wall-clock-date.md)
- [UX-2610](docs/backlog/scenarios/UX-2610-the-patched-memory-gate-counts-each-build-twice.md) — [the patched memory gate counts each build twice](docs/backlog/scenarios/UX-2610-the-patched-memory-gate-counts-each-build-twice.md)
- [UX-2660](docs/backlog/scenarios/UX-2660-an-over-memory-patched-pool-asks-the-scheduler-for-a-token.md) — [an over-memory patched pool never asks the scheduler for a token](docs/backlog/scenarios/UX-2660-an-over-memory-patched-pool-asks-the-scheduler-for-a-token.md)
- [UX-2661](docs/backlog/scenarios/UX-2661-an-over-memory-pool-is-seen-while-its-big-process-still-runs.md) — [a pool over its memory is not seen while the big process still runs](docs/backlog/scenarios/UX-2661-an-over-memory-pool-is-seen-while-its-big-process-still-runs.md)
- [UX-2662](docs/backlog/scenarios/UX-2662-one-large-process-does-not-size-every-running-element.md) — [one large process sizes every running element's job](docs/backlog/scenarios/UX-2662-one-large-process-does-not-size-every-running-element.md)
- [UX-2663](docs/backlog/scenarios/UX-2663-a-reused-pid-does-not-bring-back-an-ended-element.md) — [a reused pid brings an ended element back into the memory sum](docs/backlog/scenarios/UX-2663-a-reused-pid-does-not-bring-back-an-ended-element.md)
- [UX-2664](docs/backlog/scenarios/UX-2664-a-shrunk-patched-pool-grows-back-while-a-job-is-unsettled.md) — [a shrunk patched pool cannot grow back while any job is unsettled](docs/backlog/scenarios/UX-2664-a-shrunk-patched-pool-grows-back-while-a-job-is-unsettled.md)
- [UX-2665](docs/backlog/scenarios/UX-2665-a-capped-cgroups-active-page-cache-is-free-memory.md) — [a capped cgroup's active page cache reads as memory in use](docs/backlog/scenarios/UX-2665-a-capped-cgroups-active-page-cache-is-free-memory.md)
- [UX-2666](docs/backlog/scenarios/UX-2666-a-memory-withdraw-waits-for-a-makes-returned-token.md) — [a memory withdraw waits for a make's returned token](docs/backlog/scenarios/UX-2666-a-memory-withdraw-waits-for-a-makes-returned-token.md)
- [UX-1831](docs/backlog/scenarios/UX-1831-one-failed-ledger-read-books-a-real-give-back-as-surplus.md) — [one failed ledger read books a real give-back as surplus](docs/backlog/scenarios/UX-1831-one-failed-ledger-read-books-a-real-give-back-as-surplus.md)
- [UX-2083](docs/backlog/scenarios/UX-2083-an-honest-release-into-an-exited-elements-proxy-reads-as-a-mint.md) — [an honest release into an exited element's proxy reads as a mint](docs/backlog/scenarios/UX-2083-an-honest-release-into-an-exited-elements-proxy-reads-as-a-mint.md)
- [UX-2043](docs/backlog/scenarios/UX-2043-the-leak-audit-pays-a-dead-relays-rows-while-its-makes-sub-makes-still-run-on-copies.md) — [the leak audit pays a dead relay's rows while its make's `+` sub-makes still run on copies](docs/backlog/scenarios/UX-2043-the-leak-audit-pays-a-dead-relays-rows-while-its-makes-sub-makes-still-run-on-copies.md)
- [UX-2551](docs/backlog/scenarios/UX-2551-a-run-meets-a-noexec-temp-dir-as-a-traceback-instead-of-a-finding.md) — [a run meets a noexec temp dir as a traceback instead of a finding](docs/backlog/scenarios/UX-2551-a-run-meets-a-noexec-temp-dir-as-a-traceback-instead-of-a-finding.md)
- [UX-2231](docs/backlog/scenarios/UX-2231-a-refused-patched-snapshot-leaves-a-run-directory-naming-the-version-it-disproved.md) — [a refused patched snapshot leaves a run directory naming the version it disproved](docs/backlog/scenarios/UX-2231-a-refused-patched-snapshot-leaves-a-run-directory-naming-the-version-it-disproved.md)
- [UX-1953](docs/backlog/scenarios/UX-1953-the-namespace-and-time-namespace-guards-skip-on-a-runner-that-refuses-unshare-with-nothing-said.md) — [the namespace and time-namespace guards skip on a runner that refuses unshare, with nothing said](docs/backlog/scenarios/UX-1953-the-namespace-and-time-namespace-guards-skip-on-a-runner-that-refuses-unshare-with-nothing-said.md)
- [UX-2670](docs/backlog/scenarios/UX-2670-a-wide-element-builds-almost-serially-while-others-are-ready-under-the-patch.md) — [a wide element builds almost serially while others are ready, under the patch](docs/backlog/scenarios/UX-2670-a-wide-element-builds-almost-serially-while-others-are-ready-under-the-patch.md)
- [UX-2657](docs/backlog/scenarios/UX-2657-a-second-writer-on-the-logs-fifo-makes-the-capture-deaf.md) — [a second writer on the wrapped log's FIFO makes the capture deaf to every signal](docs/backlog/scenarios/UX-2657-a-second-writer-on-the-logs-fifo-makes-the-capture-deaf.md)
- [UX-2632](docs/backlog/scenarios/UX-2632-a-torn-invocation-row-kills-the-whole-report.md) — [a torn last row in the invocation log kills the whole report](docs/backlog/scenarios/UX-2632-a-torn-invocation-row-kills-the-whole-report.md)
- [UX-1836](docs/backlog/scenarios/UX-1836-a-raw-log-reader-that-fails-to-start-skips-the-later-copies.md) — [a raw-log reader that fails to start skips the copies after it](docs/backlog/scenarios/UX-1836-a-raw-log-reader-that-fails-to-start-skips-the-later-copies.md)
- [UX-1827](docs/backlog/scenarios/UX-1827-a-failed-small-copy-skips-the-copies-after-it.md) — [a failed small copy in the capture's copy-out skips every copy after it](docs/backlog/scenarios/UX-1827-a-failed-small-copy-skips-the-copies-after-it.md)
- [UX-1682](docs/backlog/scenarios/UX-1682-a-non-finite-hook-timestamp-aborts-the-native-report.md) — [a non-finite hook timestamp aborts the native report](docs/backlog/scenarios/UX-1682-a-non-finite-hook-timestamp-aborts-the-native-report.md)
- [UX-1611](docs/backlog/scenarios/UX-1611-the-opens-reader-keeps-a-cut-final-opens-block.md) — [the opens reader keeps a cut final OPENS block](docs/backlog/scenarios/UX-1611-the-opens-reader-keeps-a-cut-final-opens-block.md)
- [UX-1610](docs/backlog/scenarios/UX-1610-a-short-written-record-is-spliced-onto-the-next-and-read-as-one.md) — [a short-written record is spliced onto the next process's record and read as one](docs/backlog/scenarios/UX-1610-a-short-written-record-is-spliced-onto-the-next-and-read-as-one.md)
- [UX-1796](docs/backlog/scenarios/UX-1796-a-flush-cut-by-exit-group-leaves-a-truncated-block.md) — [a flush cut by exit_group leaves a truncated block](docs/backlog/scenarios/UX-1796-a-flush-cut-by-exit-group-leaves-a-truncated-block.md)
- [UX-2650](docs/backlog/scenarios/UX-2650-a-refused-thread-stops-the-build-in-the-cpu-sampler.md) — [a refused sampler thread stops the build](docs/backlog/scenarios/UX-2650-a-refused-thread-stops-the-build-in-the-cpu-sampler.md)
- [UX-2510](docs/backlog/scenarios/UX-2510-element-path-defaults-to-elements-where-buildstream-says-the-project-root.md) — [a project that declares no `element-path` is read as `elements/`, where BuildStream reads the project root](docs/backlog/scenarios/UX-2510-element-path-defaults-to-elements-where-buildstream-says-the-project-root.md)
- [UX-2658](docs/backlog/scenarios/UX-2658-a-few-seconds-of-memory-pressure-keep-the-floor-off-for-the-whole-build.md) — [a few seconds of memory pressure can keep a patched bst's floor off for the rest of the build](docs/backlog/scenarios/UX-2658-a-few-seconds-of-memory-pressure-keep-the-floor-off-for-the-whole-build.md)
- [UX-2681](docs/backlog/scenarios/UX-2681-a-bst-given-by-its-path-leaves-plane-1-empty.md) — [a `bst` given by its path leaves the capture's Plane 1 empty](docs/backlog/scenarios/UX-2681-a-bst-given-by-its-path-leaves-plane-1-empty.md)
- [UX-2682](docs/backlog/scenarios/UX-2682-a-disk-full-of-the-trace-costs-the-report.md) — [a disk that fills during a real build still costs the whole report](docs/backlog/scenarios/UX-2682-a-disk-full-of-the-trace-costs-the-report.md)
- [UX-2440](docs/backlog/scenarios/UX-2440-sandbox-layer-cpu-is-outside-every-element-and-the-page-is-silent.md) — [sandbox-layer CPU is outside every element, and the page is silent](docs/backlog/scenarios/UX-2440-sandbox-layer-cpu-is-outside-every-element-and-the-page-is-silent.md)
- [UX-2843](docs/backlog/scenarios/UX-2843-declared-against-used-never-reads-build-depends.md) — [the declared-against-used check never reads `build-depends:`](docs/backlog/scenarios/UX-2843-declared-against-used-never-reads-build-depends.md)
- [UX-2611](docs/backlog/scenarios/UX-2611-the-sandbox-admission-mode-is-removed.md) — [the sandbox admission mode is removed](docs/backlog/scenarios/UX-2611-the-sandbox-admission-mode-is-removed.md)
- [UX-2211](docs/backlog/scenarios/UX-2211-admission-draws-the-element-s-implicit-slot-from-the-one-vault.md) — [admission draws the element's implicit slot from the one vault](docs/backlog/scenarios/UX-2211-admission-draws-the-element-s-implicit-slot-from-the-one-vault.md)
- [UX-2355](docs/backlog/scenarios/UX-2355-an-admission-arm-hung-82-minutes-on-the-grant-fixture.md) — [an admission arm hung for 82 minutes on the grant fixture](docs/backlog/scenarios/UX-2355-an-admission-arm-hung-82-minutes-on-the-grant-fixture.md)
- [UX-1880](docs/backlog/scenarios/UX-1880-a-sigint-after-admissions-stop-drain-read-returned-loses-the-tokens-it-read.md) — [a SIGINT after admission's stop drain read returned loses the tokens it read](docs/backlog/scenarios/UX-1880-a-sigint-after-admissions-stop-drain-read-returned-loses-the-tokens-it-read.md)
- [UX-2530](docs/backlog/scenarios/UX-2530-under-gnome-session-inhibit-the-pool-stops-while-bst-still-builds.md) — [under gnome-session-inhibit the pool stops while bst still builds](docs/backlog/scenarios/UX-2530-under-gnome-session-inhibit-the-pool-stops-while-bst-still-builds.md)
- [UX-2531](docs/backlog/scenarios/UX-2531-a-wrapped-capture-inside-a-wrapped-capture-never-builds.md) — [a wrapped capture inside a wrapped capture never builds](docs/backlog/scenarios/UX-2531-a-wrapped-capture-inside-a-wrapped-capture-never-builds.md)
- [UX-2554](docs/backlog/scenarios/UX-2554-a-wrapped-script-on-a-noexec-tmp-builds-and-bga-says-it-did-not.md) — [a wrapped script on a noexec /tmp builds, and bga says it did not](docs/backlog/scenarios/UX-2554-a-wrapped-script-on-a-noexec-tmp-builds-and-bga-says-it-did-not.md)
- [UX-2633](docs/backlog/scenarios/UX-2633-an-old-samples-file-is-reported-as-this-builds.md) — [an old samples file that cannot be replaced is reported as this build's](docs/backlog/scenarios/UX-2633-an-old-samples-file-is-reported-as-this-builds.md)
- [UX-2684](docs/backlog/scenarios/UX-2684-a-refused-cpu-samples-file-is-never-named.md) — [a CPU or host samples file refused by a full disk is never named, and the capture exits 0](docs/backlog/scenarios/UX-2684-a-refused-cpu-samples-file-is-never-named.md)
- [UX-2715](docs/backlog/scenarios/UX-2715-class-c-lets-any-string-travel.md) — [a string at a path the policy calls a measurement travels unread](docs/backlog/scenarios/UX-2715-class-c-lets-any-string-travel.md)
- [UX-2552](docs/backlog/scenarios/UX-2552-a-capture-refused-before-its-build-still-leaves-two-files.md) — [a capture refused before its build still leaves two files](docs/backlog/scenarios/UX-2552-a-capture-refused-before-its-build-still-leaves-two-files.md)
- [UX-2840](docs/backlog/scenarios/UX-2840-the-anonymized-export-refuses-a-capture-with-a-notparallel-element.md) — [the anonymized export refuses a capture that holds a `notparallel` element](docs/backlog/scenarios/UX-2840-the-anonymized-export-refuses-a-capture-with-a-notparallel-element.md)
- [UX-2672](docs/backlog/scenarios/UX-2672-a-relayed-make-jn-keeps-a-patched-bsts-ready-builds-off-the-pool.md) — [a relayed `make -jN` keeps a patched bst's ready builds off the pool](docs/backlog/scenarios/UX-2672-a-relayed-make-jn-keeps-a-patched-bsts-ready-builds-off-the-pool.md)
- [UX-2391](docs/backlog/scenarios/UX-2391-a-dead-pair-as-the-last-auth-word-lets-a-gated-make-run-past-its-pool.md) — [a dead pair as the last auth word lets a gated make run past its pool](docs/backlog/scenarios/UX-2391-a-dead-pair-as-the-last-auth-word-lets-a-gated-make-run-past-its-pool.md)
- [UX-2393](docs/backlog/scenarios/UX-2393-a-held-make-fills-a-closed-stdio-fd-its-own-pair-names.md) — [a held make fills a closed stdio fd its own pair names](docs/backlog/scenarios/UX-2393-a-held-make-fills-a-closed-stdio-fd-its-own-pair-names.md)
- [UX-2392](docs/backlog/scenarios/UX-2392-a-fortified-openat-in-make-is-never-lifted-off-a-closed-stdio-fd.md) — [a fortified openat in make is never lifted off a closed stdio fd](docs/backlog/scenarios/UX-2392-a-fortified-openat-in-make-is-never-lifted-off-a-closed-stdio-fd.md)
- [UX-2390](docs/backlog/scenarios/UX-2390-a-relayed-make-4-4-with-stdout-and-stderr-closed-under-output-sync-lets-a-recipe-write-stderr.md) — [a relayed make 4.4 with stdout and stderr closed, under output sync, lets a recipe write stderr](docs/backlog/scenarios/UX-2390-a-relayed-make-4-4-with-stdout-and-stderr-closed-under-output-sync-lets-a-recipe-write-stderr.md)
- [UX-1786](docs/backlog/scenarios/UX-1786-a-clone-vm-child-killed-inside-the-hook-stops-its-creators-recording.md) — [a CLONE_VM child killed inside the hook stops its creator's recording](docs/backlog/scenarios/UX-1786-a-clone-vm-child-killed-inside-the-hook-stops-its-creators-recording.md)
- [UX-1802](docs/backlog/scenarios/UX-1802-declared-vs-used-counts-files-but-not-their-class.md) — [declared_vs_used counts a dependency's opened files but not what kind of file, so an interface-only consumer is invisible](docs/backlog/scenarios/UX-1802-declared-vs-used-counts-files-but-not-their-class.md)
- [UX-1812](docs/backlog/scenarios/UX-1812-recc-and-the-jobserver-are-not-read-together.md) — [recc beside the jobserver has no reading, so the claim that freed cores are lent elsewhere is unmeasured](docs/backlog/scenarios/UX-1812-recc-and-the-jobserver-are-not-read-together.md)
- [UX-1849](docs/backlog/scenarios/UX-1849-a-j1-beside-a-makeflags-append-is-no-pin.md) — [a -j1 beside a MAKEFLAGS append is no pin](docs/backlog/scenarios/UX-1849-a-j1-beside-a-makeflags-append-is-no-pin.md)
- [UX-1933](docs/backlog/scenarios/UX-1933-a-relays-ledger-refusal-drops-make-to-width-one-silently.md) — [a relay whose ledger write hits ENOSPC drops the build to width 1 and says nothing](docs/backlog/scenarios/UX-1933-a-relays-ledger-refusal-drops-make-to-width-one-silently.md)
- [UX-1972](docs/backlog/scenarios/UX-1972-a-recc-tag-value-naming-a-metric-moves-its-counters.md) — [a tag value that names a recc metric moves its counters](docs/backlog/scenarios/UX-1972-a-recc-tag-value-naming-a-metric-moves-its-counters.md)
- [UX-1973](docs/backlog/scenarios/UX-1973-a-build-root-override-collapses-the-recc-file-owner.md) — [a `build-root` override collapses every recc file onto one phantom element](docs/backlog/scenarios/UX-1973-a-build-root-override-collapses-the-recc-file-owner.md)
- [UX-1974](docs/backlog/scenarios/UX-1974-a-failed-sidecar-write-inherits-the-last-captures-counts.md) — [a failed recc sidecar write publishes the previous capture's counters](docs/backlog/scenarios/UX-1974-a-failed-sidecar-write-inherits-the-last-captures-counts.md)
- [UX-1975](docs/backlog/scenarios/UX-1975-hostile-statsd-lines-cost-minutes-at-copy-out.md) — [a hostile recc statsd file in the bind costs half a minute of copy-out per file](docs/backlog/scenarios/UX-1975-hostile-statsd-lines-cost-minutes-at-copy-out.md)
- [UX-1976](docs/backlog/scenarios/UX-1976-a-foreign-sidecar-row-kills-the-whole-report.md) — [a foreign row in the recc sidecar loses the whole Plane 2 report](docs/backlog/scenarios/UX-1976-a-foreign-sidecar-row-kills-the-whole-report.md)
- [UX-1980](docs/backlog/scenarios/UX-1980-a-failed-sidecar-write-leaves-a-torn-tmp.md) — [a failed recc sidecar write leaves a torn `.tmp` in the run dir](docs/backlog/scenarios/UX-1980-a-failed-sidecar-write-leaves-a-torn-tmp.md)
- [UX-1981](docs/backlog/scenarios/UX-1981-recc-counters-accept-negative-and-non-ascii-digits.md) — [recc counters accept a negative value and non-ASCII digits](docs/backlog/scenarios/UX-1981-recc-counters-accept-negative-and-non-ascii-digits.md)
- [UX-1982](docs/backlog/scenarios/UX-1982-an-odd-named-recc-child-depends-on-fold-order.md) — [an odd-named recc child is kept only when its recc was folded first](docs/backlog/scenarios/UX-1982-an-odd-named-recc-child-depends-on-fold-order.md)
- [UX-1987](docs/backlog/scenarios/UX-1987-a-symlink-at-a-recc-nonce-path-moves-counters-across-elements.md) — [a symlink at one sandbox's recc nonce path moves its counters into another element's row](docs/backlog/scenarios/UX-1987-a-symlink-at-a-recc-nonce-path-moves-counters-across-elements.md)
- [UX-1988](docs/backlog/scenarios/UX-1988-a-bind-that-fills-after-the-probe-publishes-partial-recc-counts.md) — [a bind that fills after the redirect probe publishes partial recc counts as counts](docs/backlog/scenarios/UX-1988-a-bind-that-fills-after-the-probe-publishes-partial-recc-counts.md)
- [UX-1993](docs/backlog/scenarios/UX-1993-a-16-mib-statsd-file-of-glued-lines-costs-half-a-minute.md) — [one 16 MiB statsd file of glued counter lines costs about 30 s of teardown](docs/backlog/scenarios/UX-1993-a-16-mib-statsd-file-of-glued-lines-costs-half-a-minute.md)
- [UX-2007](docs/backlog/scenarios/UX-2007-recc-beside-the-jobserver-starves-the-pool-on-a-cold-cache.md) — [recc beside the jobserver starves the pool on a cold cache, 44% slower than recc alone](docs/backlog/scenarios/UX-2007-recc-beside-the-jobserver-starves-the-pool-on-a-cold-cache.md)
- [UX-2045](docs/backlog/scenarios/UX-2045-jsgateso-links-ldl-and-needs-glibc-234-so-a-musl-or-older-glibc-sandbox-may-not-load-the-gate.md) — [jsgate.so links -ldl and needs GLIBC_2.34, so a musl or older-glibc sandbox may not load the gate](docs/backlog/scenarios/UX-2045-jsgateso-links-ldl-and-needs-glibc-234-so-a-musl-or-older-glibc-sandbox-may-not-load-the-gate.md)
- [UX-2195](docs/backlog/scenarios/UX-2195-a-seeded-relay-fault-picks-an-occurrence-the-faulted-walk-never-reaches.md) — [a seeded relay fault picks an occurrence the faulted walk never reaches](docs/backlog/scenarios/UX-2195-a-seeded-relay-fault-picks-an-occurrence-the-faulted-walk-never-reaches.md)
- [UX-2218](docs/backlog/scenarios/UX-2218-casds-nested-execution-pool-sits-outside-the-jobserver.md) — [casd's nested-execution pool sits outside the jobserver](docs/backlog/scenarios/UX-2218-casds-nested-execution-pool-sits-outside-the-jobserver.md)
- [UX-2278](docs/backlog/scenarios/UX-2278-recc-remote-execution-runs-on-a-second-virtual-pool-the-jobserver-does-not-govern.md) — [nothing in CI runs a compile on a farm, so a recc, casd or BuildStream bump can stop the lending unseen](docs/backlog/scenarios/UX-2278-recc-remote-execution-runs-on-a-second-virtual-pool-the-jobserver-does-not-govern.md)
- [UX-2612](docs/backlog/scenarios/UX-2612-a-second-scheduler-run-in-one-bst-process-never-starts-a-build.md) — [a second scheduler run in one bst process never starts a build under the patch](docs/backlog/scenarios/UX-2612-a-second-scheduler-run-in-one-bst-process-never-starts-a-build.md)
- [UX-2613](docs/backlog/scenarios/UX-2613-a-cut-ledger-pays-a-living-holders-tokens-twice.md) — [a cut ledger pays a living holder's tokens twice](docs/backlog/scenarios/UX-2613-a-cut-ledger-pays-a-living-holders-tokens-twice.md)
- [UX-2654](docs/backlog/scenarios/UX-2654-an-interrupted-unpatched-pool-can-say-it-is-unbalanced.md) — [an interrupted unpatched pool can say it is unbalanced](docs/backlog/scenarios/UX-2654-an-interrupted-unpatched-pool-can-say-it-is-unbalanced.md)
- [UX-2667](docs/backlog/scenarios/UX-2667-a-lull-beside-an-ended-large-job-narrows-the-pool.md) — [a lull beside an ended large job narrows the pool until its element ends](docs/backlog/scenarios/UX-2667-a-lull-beside-an-ended-large-job-narrows-the-pool.md)
- [UX-2671](docs/backlog/scenarios/UX-2671-four-of-1600-patched-walk-seeds-red-on-a-dead-bsts-last-count.md) — [four of 1600 patched walk seeds red on a dead bst's last count](docs/backlog/scenarios/UX-2671-four-of-1600-patched-walk-seeds-red-on-a-dead-bsts-last-count.md)
- [UX-2680](docs/backlog/scenarios/UX-2680-a-refused-block-write-marks-its-paths-seen.md) — [a refused block write marks its paths seen, so a later read of them is never logged](docs/backlog/scenarios/UX-2680-a-refused-block-write-marks-its-paths-seen.md)
- [UX-2683](docs/backlog/scenarios/UX-2683-a-killed-shim-leaves-its-build-running.md) — [a `bst` shim killed outright leaves its build running after the capture](docs/backlog/scenarios/UX-2683-a-killed-shim-leaves-its-build-running.md)
- [UX-2685](docs/backlog/scenarios/UX-2685-a-cut-sandbox-row-leaves-fuse-cpu-unattributed-without-a-reason.md) — [a cut sandbox row leaves its fuse CPU unattributed, and no reason is given](docs/backlog/scenarios/UX-2685-a-cut-sandbox-row-leaves-fuse-cpu-unattributed-without-a-reason.md)
- [UX-2730](docs/backlog/scenarios/UX-2730-a-close-left-pending-by-an-outage-takes-the-next-sandboxs-live-hold.md) — [a close left pending by an outage takes the next sandbox's live hold](docs/backlog/scenarios/UX-2730-a-close-left-pending-by-an-outage-takes-the-next-sandboxs-live-hold.md)
- [UX-2752](docs/backlog/scenarios/UX-2752-a-casd-behind-a-wrapper-is-read-only-under-its-exact-name.md) — [a buildbox-casd behind a wrapper is read only under its exact name](docs/backlog/scenarios/UX-2752-a-casd-behind-a-wrapper-is-read-only-under-its-exact-name.md)
- [UX-2758](docs/backlog/scenarios/UX-2758-a-traced-sandbox-starts-with-two-signals-ignored.md) — [a traced sandbox starts with SIGPIPE and SIGXFSZ ignored](docs/backlog/scenarios/UX-2758-a-traced-sandbox-starts-with-two-signals-ignored.md)
- [UX-2760](docs/backlog/scenarios/UX-2760-several-relays-offer-their-tokens-to-one-another-before-bst.md) — [several relays offer their tokens to one another before a ready build gets one](docs/backlog/scenarios/UX-2760-several-relays-offer-their-tokens-to-one-another-before-bst.md)
- [UX-2800](docs/backlog/scenarios/UX-2800-a-ctrl-c-while-a-sleep-lock-is-awaited-is-told-as-a-partial-build.md) — [a Ctrl-C while a sleep lock is awaited is told as a partial build](docs/backlog/scenarios/UX-2800-a-ctrl-c-while-a-sleep-lock-is-awaited-is-told-as-a-partial-build.md)
- [UX-2801](docs/backlog/scenarios/UX-2801-an-inner-capture-nobody-waits-for-gets-two-seconds-to-stop.md) — [an inner capture nobody waits for gets two seconds to stop](docs/backlog/scenarios/UX-2801-an-inner-capture-nobody-waits-for-gets-two-seconds-to-stop.md)
- [UX-2802](docs/backlog/scenarios/UX-2802-a-capture-refused-before-its-build-empties-the-earlier-log.md) — [a capture refused before its build empties the earlier log](docs/backlog/scenarios/UX-2802-a-capture-refused-before-its-build-empties-the-earlier-log.md)
- [UX-2803](docs/backlog/scenarios/UX-2803-an-old-invocation-log-is-reported-as-this-builds.md) — [an old invocation log is reported as this build's](docs/backlog/scenarios/UX-2803-an-old-invocation-log-is-reported-as-this-builds.md)
- [UX-2851](docs/backlog/scenarios/UX-2851-a-build-that-built-nothing-is-the-next-builds-baseline.md) — [a build that built nothing is the next build's baseline and reads as a failed hook](docs/backlog/scenarios/UX-2851-a-build-that-built-nothing-is-the-next-builds-baseline.md)
- [UX-2960](docs/backlog/scenarios/UX-2960-a-script-that-leaves-its-build-behind-is-a-finished-capture.md) — [a script that ends before its `bst build &` is a finished capture](docs/backlog/scenarios/UX-2960-a-script-that-leaves-its-build-behind-is-a-finished-capture.md)
- [UX-2961](docs/backlog/scenarios/UX-2961-a-stopped-shim-holds-a-ctrl-c-for-the-whole-grace.md) — [a stopped shim holds a Ctrl-C for the whole grace](docs/backlog/scenarios/UX-2961-a-stopped-shim-holds-a-ctrl-c-for-the-whole-grace.md)
- [UX-2962](docs/backlog/scenarios/UX-2962-a-shim-killed-as-its-build-ends-gives-a-finished-build-exit-1.md) — [a shim killed as its build ends gives a finished build exit 1](docs/backlog/scenarios/UX-2962-a-shim-killed-as-its-build-ends-gives-a-finished-build-exit-1.md)
- [UX-2963](docs/backlog/scenarios/UX-2963-a-bst-by-its-path-hit-while-it-loads-waits-out-the-grace.md) — [a `bst` by its path, hit while it loads, waits out the grace](docs/backlog/scenarios/UX-2963-a-bst-by-its-path-hit-while-it-loads-waits-out-the-grace.md)
- [UX-2964](docs/backlog/scenarios/UX-2964-a-signal-a-helper-thread-took-waits-for-the-poll.md) — [a signal that a helper thread took waits for the main thread's poll](docs/backlog/scenarios/UX-2964-a-signal-a-helper-thread-took-waits-for-the-poll.md)
- [UX-2965](docs/backlog/scenarios/UX-2965-a-signal-after-the-status-is-decided-replaces-it.md) — [a signal after the status is decided replaces it](docs/backlog/scenarios/UX-2965-a-signal-after-the-status-is-decided-replaces-it.md)
- [UX-3000](docs/backlog/scenarios/UX-3000-a-full-disk-behind-the-shared-path-table-kills-the-build-step.md) — [a full disk behind the shared path table kills the build step](docs/backlog/scenarios/UX-3000-a-full-disk-behind-the-shared-path-table-kills-the-build-step.md)
- [UX-3002](docs/backlog/scenarios/UX-3002-a-file-size-limit-ends-a-traced-step.md) — [a file size limit ends a traced step](docs/backlog/scenarios/UX-3002-a-file-size-limit-ends-a-traced-step.md)
- [UX-3003](docs/backlog/scenarios/UX-3003-threads-that-open-files-at-once-lose-paths-unsaid.md) — [threads that open files at once lose paths unsaid](docs/backlog/scenarios/UX-3003-threads-that-open-files-at-once-lose-paths-unsaid.md)
- [UX-3004](docs/backlog/scenarios/UX-3004-a-full-btrfs-under-the-path-table-kills-the-build-step.md) — [a full btrfs under the path table kills the build step](docs/backlog/scenarios/UX-3004-a-full-btrfs-under-the-path-table-kills-the-build-step.md)
- [UX-3005](docs/backlog/scenarios/UX-3005-a-fuse-behind-a-wrapper-of-its-name-is-neither-read-nor-said.md) — [a buildbox-fuse behind a wrapper of its name is neither read nor said](docs/backlog/scenarios/UX-3005-a-fuse-behind-a-wrapper-of-its-name-is-neither-read-nor-said.md)
- [UX-3006](docs/backlog/scenarios/UX-3006-a-zombie-parent-takes-the-cpu-init-reaped-out-of-the-bound.md) — [a zombie parent takes CPU that init reaped out of the daemons' bound](docs/backlog/scenarios/UX-3006-a-zombie-parent-takes-the-cpu-init-reaped-out-of-the-bound.md)
- [UX-3007](docs/backlog/scenarios/UX-3007-a-daemon-that-leaves-or-changes-name-in-the-last-gap-is-misread.md) — [a daemon that leaves or changes its name in the last gap is misread](docs/backlog/scenarios/UX-3007-a-daemon-that-leaves-or-changes-name-in-the-last-gap-is-misread.md)
- [UX-3008](docs/backlog/scenarios/UX-3008-a-handler-that-opens-a-file-on-a-small-stack-dies-under-the-hook.md) — [a handler that opens a file on a small stack dies under the hook](docs/backlog/scenarios/UX-3008-a-handler-that-opens-a-file-on-a-small-stack-dies-under-the-hook.md)
- [UX-3009](docs/backlog/scenarios/UX-3009-a-thread-cancelled-as-it-leaves-ends-in-the-hook-and-the-program-hangs.md) — [a thread cancelled as it leaves ends in the hook and the program hangs](docs/backlog/scenarios/UX-3009-a-thread-cancelled-as-it-leaves-ends-in-the-hook-and-the-program-hangs.md)
- [UX-3010](docs/backlog/scenarios/UX-3010-a-handler-that-jumps-out-of-the-hook-stops-its-threads-recording.md) — [a handler that jumps out of the hook stops its thread's recording](docs/backlog/scenarios/UX-3010-a-handler-that-jumps-out-of-the-hook-stops-its-threads-recording.md)
- [UX-3011](docs/backlog/scenarios/UX-3011-a-process-beside-its-creator-on-the-same-tls-silences-both.md) — [a process that runs beside its creator on the same TLS silences both](docs/backlog/scenarios/UX-3011-a-process-beside-its-creator-on-the-same-tls-silences-both.md)
- [UX-3012](docs/backlog/scenarios/UX-3012-a-small-signal-stack-or-address-space-still-ends-a-traced-step.md) — [a small signal stack or address space still ends a traced step](docs/backlog/scenarios/UX-3012-a-small-signal-stack-or-address-space-still-ends-a-traced-step.md)
- [UX-3013](docs/backlog/scenarios/UX-3013-a-filter-that-refuses-one-of-the-hooks-calls-ends-the-step.md) — [a filter that refuses one of the hook's calls ends the step](docs/backlog/scenarios/UX-3013-a-filter-that-refuses-one-of-the-hooks-calls-ends-the-step.md)
- [UX-3020](docs/backlog/scenarios/UX-3020-an-old-run-directory-stays-beside-this-builds-report.md) — [an old run directory stays beside this build's report](docs/backlog/scenarios/UX-3020-an-old-run-directory-stays-beside-this-builds-report.md)
- [UX-3021](docs/backlog/scenarios/UX-3021-an-all-cached-bst-run-by-its-path-leaves-no-report.md) — [an all-cached `bst` that a script runs by its path leaves no report](docs/backlog/scenarios/UX-3021-an-all-cached-bst-run-by-its-path-leaves-no-report.md)
- [UX-3022](docs/backlog/scenarios/UX-3022-a-log-path-that-is-a-device-is-replaced-under-a-script.md) — [a `--wrapped-log` that is a FIFO or a device is replaced under a script](docs/backlog/scenarios/UX-3022-a-log-path-that-is-a-device-is-replaced-under-a-script.md)
- [UX-3040](docs/backlog/scenarios/UX-3040-the-report-does-not-say-memory-kept-the-pool-narrow-or-beside-which-job.md) — [the report does not say memory kept the pool narrow, or beside which job](docs/backlog/scenarios/UX-3040-the-report-does-not-say-memory-kept-the-pool-narrow-or-beside-which-job.md)
- [UX-3041](docs/backlog/scenarios/UX-3041-no-advice-says-what-memory-a-slot-needs.md) — [no advice says what memory a slot needs, or how many links fit at once](docs/backlog/scenarios/UX-3041-no-advice-says-what-memory-a-slot-needs.md)
- [UX-3042](docs/backlog/scenarios/UX-3042-a-tuned-memory-size-is-typed-again-for-every-build.md) — [a tuned memory size has to be typed again for every build](docs/backlog/scenarios/UX-3042-a-tuned-memory-size-is-typed-again-for-every-build.md)
- [UX-3043](docs/backlog/scenarios/UX-3043-a-small-command-is-recorded-at-its-parents-peak-memory.md) — [a small command is recorded at its parent's peak memory](docs/backlog/scenarios/UX-3043-a-small-command-is-recorded-at-its-parents-peak-memory.md)
- [UX-3044](docs/backlog/scenarios/UX-3044-a-threaded-lld-link-leaves-no-memory-size.md) — [a threaded lld link leaves no memory size](docs/backlog/scenarios/UX-3044-a-threaded-lld-link-leaves-no-memory-size.md)
- [UX-3060](docs/backlog/scenarios/UX-3060-the-jobserver-empties-a-bare-jobs-a-recipe-spends.md) — [the jobserver empties a bare `JOBS`, and a recipe that writes `-j${JOBS}` fails](docs/backlog/scenarios/UX-3060-the-jobserver-empties-a-bare-jobs-a-recipe-spends.md)
- [UX-3061](docs/backlog/scenarios/UX-3061-gnomes-jobserver-pool-script-opens-a-pool-of-its-own.md) — [`jobserver_pool.py` opens a pool of its own inside every GNOME sandbox](docs/backlog/scenarios/UX-3061-gnomes-jobserver-pool-script-opens-a-pool-of-its-own.md)
- [UX-3062](docs/backlog/scenarios/UX-3062-auto-tracing-is-blind-to-every-bazel-action.md) — [`--trace-spine=auto` leaves bazel's actions unseen](docs/backlog/scenarios/UX-3062-auto-tracing-is-blind-to-every-bazel-action.md)
- [UX-3063](docs/backlog/scenarios/UX-3063-the-report-does-not-say-that-bazel-hid-its-actions.md) — [the report does not say that bazel hid its actions, nor that no job limit reached it](docs/backlog/scenarios/UX-3063-the-report-does-not-say-that-bazel-hid-its-actions.md)
- [UX-3064](docs/backlog/scenarios/UX-3064-a-pyproject-elements-ninja-or-cargo-is-never-offered-the-pool.md) — [a `pyproject` element's ninja or cargo is never offered the pool](docs/backlog/scenarios/UX-3064-a-pyproject-elements-ninja-or-cargo-is-never-offered-the-pool.md)
- [UX-3081](docs/backlog/scenarios/UX-3081-a-swept-build-leaves-its-fuse-mounts-behind.md) — [a build swept under a deaf script leaves its FUSE mounts behind](docs/backlog/scenarios/UX-3081-a-swept-build-leaves-its-fuse-mounts-behind.md)
- [UX-3082](docs/backlog/scenarios/UX-3082-one-ctrl-c-waits-the-whole-grace-under-a-script-deaf-to-hup.md) — [one Ctrl-C waits the whole grace under a script that also ignores HUP](docs/backlog/scenarios/UX-3082-one-ctrl-c-waits-the-whole-grace-under-a-script-deaf-to-hup.md)
- [UX-3083](docs/backlog/scenarios/UX-3083-the-oom-note-prints-for-a-build-bga-stopped.md) — [the note on an OOM kill prints for a build bga stopped itself](docs/backlog/scenarios/UX-3083-the-oom-note-prints-for-a-build-bga-stopped.md)
- [UX-3085](docs/backlog/scenarios/UX-3085-a-slow-casd-stop-refuses-the-bundle.md) — [a daemon slow to stop makes the export refuse the run](docs/backlog/scenarios/UX-3085-a-slow-casd-stop-refuses-the-bundle.md)
- [UX-3087](docs/backlog/scenarios/UX-3087-an-odd-row-in-the-pools-decision-log-costs-the-report.md) — [an odd row in the pool's decision log costs the whole report](docs/backlog/scenarios/UX-3087-an-odd-row-in-the-pools-decision-log-costs-the-report.md)
- [UX-3088](docs/backlog/scenarios/UX-3088-sandboxes-sharing-a-shim-pid-leave-the-reports-tables-unsaid.md) — [sandboxes that share a shim pid leave two of the report's tables, unsaid](docs/backlog/scenarios/UX-3088-sandboxes-sharing-a-shim-pid-leave-the-reports-tables-unsaid.md)
- [UX-3101](docs/backlog/scenarios/UX-3101-two-sharers-first-opens-can-hang-in-the-loaders-lock.md) — [two processes on one storage can hang in the loader's lock at their first open](docs/backlog/scenarios/UX-3101-two-sharers-first-opens-can-hang-in-the-loaders-lock.md)
- [UX-3120](docs/backlog/scenarios/UX-3120-a-child-of-a-sandbox-daemon-that-could-not-be-listed-leaves-the-bound-at-zero.md) — [a child of a sandbox daemon that could not be listed leaves the bound at zero](docs/backlog/scenarios/UX-3120-a-child-of-a-sandbox-daemon-that-could-not-be-listed-leaves-the-bound-at-zero.md)
- [UX-3161](docs/backlog/scenarios/UX-3161-a-diagnose-record-that-cannot-be-written-fails-the-build-step.md) — [a `--diagnose` record that cannot be written fails the build step](docs/backlog/scenarios/UX-3161-a-diagnose-record-that-cannot-be-written-fails-the-build-step.md)
- [UX-3180](docs/backlog/scenarios/UX-3180-a-thinlto-links-backends-cannot-run-on-a-build-farm.md) — [a ThinLTO link's backends cannot run on a build farm](docs/backlog/scenarios/UX-3180-a-thinlto-links-backends-cannot-run-on-a-build-farm.md)
- [UX-3181](docs/backlog/scenarios/UX-3181-recc-gives-its-token-back-while-casd-compiles-on-the-same-host.md) — [recc gives its token back while casd compiles on the same host](docs/backlog/scenarios/UX-3181-recc-gives-its-token-back-while-casd-compiles-on-the-same-host.md)
- [UX-3182](docs/backlog/scenarios/UX-3182-an-element-built-here-cannot-send-its-compiles-to-a-build-farm.md) — [an element built here cannot send its compiles to a build farm](docs/backlog/scenarios/UX-3182-an-element-built-here-cannot-send-its-compiles-to-a-build-farm.md)
- [UX-3184](docs/backlog/scenarios/UX-3184-replace-mode-hands-an-old-make-a-fifo-auth-it-cannot-parse.md) — [`--wrapper-dir-mode replace` hands an old make a `fifo:` auth it cannot parse](docs/backlog/scenarios/UX-3184-replace-mode-hands-an-old-make-a-fifo-auth-it-cannot-parse.md)
- [UX-3200](docs/backlog/scenarios/UX-3200-two-sandboxes-of-one-shim-pid-read-as-one-outside-the-recc-block.md) — [two sandboxes of one shim pid read as one outside the recc block](docs/backlog/scenarios/UX-3200-two-sandboxes-of-one-shim-pid-read-as-one-outside-the-recc-block.md)
- [UX-3201](docs/backlog/scenarios/UX-3201-a-step-that-removes-its-metrics-directory-fails-under-redirect.md) — [a step that removes its recc metrics directory fails under redirect](docs/backlog/scenarios/UX-3201-a-step-that-removes-its-metrics-directory-fails-under-redirect.md)
- [UX-3230](docs/backlog/scenarios/UX-3230-a-stderr-nobody-reads-holds-a-stopped-capture-for-ever.md) — [a stderr that nobody reads holds a stopped capture for ever](docs/backlog/scenarios/UX-3230-a-stderr-nobody-reads-holds-a-stopped-capture-for-ever.md)
- [UX-3231](docs/backlog/scenarios/UX-3231-a-bst-by-its-path-in-a-group-of-its-own-waits-out-the-grace.md) — [a `bst` by its path in a group of its own waits out the grace](docs/backlog/scenarios/UX-3231-a-bst-by-its-path-in-a-group-of-its-own-waits-out-the-grace.md)
- [UX-3232](docs/backlog/scenarios/UX-3232-a-stopped-script-capture-on-a-terminal-leaves-its-build-frozen.md) — [a stopped script capture on a terminal leaves its build frozen](docs/backlog/scenarios/UX-3232-a-stopped-script-capture-on-a-terminal-leaves-its-build-frozen.md)
- [UX-3271](docs/backlog/scenarios/UX-3271-a-dead-cache-server-fails-every-element-and-nothing-says-so-first.md) — [a cache server that is down fails every element, and nothing says so before the build](docs/backlog/scenarios/UX-3271-a-dead-cache-server-fails-every-element-and-nothing-says-so-first.md)
- [UX-3272](docs/backlog/scenarios/UX-3272-the-recc-block-hides-failed-lookups-and-the-time-spent-on-the-network.md) — [the recc block hides failed lookups, the time on the network, and an all-hit element's saving](docs/backlog/scenarios/UX-3272-the-recc-block-hides-failed-lookups-and-the-time-spent-on-the-network.md)
- [UX-3273](docs/backlog/scenarios/UX-3273-a-shared-hit-and-a-local-hit-read-the-same.md) — [a hit from the shared cache and one from this machine read the same](docs/backlog/scenarios/UX-3273-a-shared-hit-and-a-local-hit-read-the-same.md)
- [UX-3274](docs/backlog/scenarios/UX-3274-a-cache-server-that-hangs-stops-the-build.md) — [a cache server that hangs stops the build, with every token held](docs/backlog/scenarios/UX-3274-a-cache-server-that-hangs-stops-the-build.md)
- [UX-3290](docs/backlog/scenarios/UX-3290-a-file-read-through-stdio-is-never-recorded.md) — [the hook misses every file read through stdio, so a linked library reads as never opened](docs/backlog/scenarios/UX-3290-a-file-read-through-stdio-is-never-recorded.md)
- [UX-3291](docs/backlog/scenarios/UX-3291-an-open-under-a-directory-fd-is-counted-and-not-named.md) — [an open under a directory fd is counted and not named, so a read of a library through one goes unsaid](docs/backlog/scenarios/UX-3291-an-open-under-a-directory-fd-is-counted-and-not-named.md)
- [UX-3292](docs/backlog/scenarios/UX-3292-a-dependency-only-a-killed-process-read-looks-unread.md) — [a dependency only a killed process read is a "never read" candidate](docs/backlog/scenarios/UX-3292-a-dependency-only-a-killed-process-read-looks-unread.md)
- [UX-3294](docs/backlog/scenarios/UX-3294-the-hook-asks-the-loader-for-libcs-functions.md) — [the hook still asks the loader for `open`, `fork` and the `exec` family](docs/backlog/scenarios/UX-3294-the-hook-asks-the-loader-for-libcs-functions.md)
- [UX-3360](docs/backlog/scenarios/UX-3360-a-shared-build-root-shares-one-make-version-between-every-element.md) — [a shared `build-root` shares one make version between every element](docs/backlog/scenarios/UX-3360-a-shared-build-root-shares-one-make-version-between-every-element.md)
- [UX-3361](docs/backlog/scenarios/UX-3361-replace-mode-counts-on-a-ninja-wrapper-it-did-not-mount.md) — [`replace` mode counts on a ninja wrapper it did not mount](docs/backlog/scenarios/UX-3361-replace-mode-counts-on-a-ninja-wrapper-it-did-not-mount.md)
- [UX-3362](docs/backlog/scenarios/UX-3362-a-notparallel-cargo-element-is-widened-by-the-pool.md) — [a `notparallel` cargo element is widened by the pool](docs/backlog/scenarios/UX-3362-a-notparallel-cargo-element-is-widened-by-the-pool.md)
- [UX-3393](docs/backlog/scenarios/UX-3393-the-lending-client-reads-the-wrong-recc-conf.md) — [the lending client reads a recc.conf that recc does not](docs/backlog/scenarios/UX-3393-the-lending-client-reads-the-wrong-recc-conf.md)
- [UX-3412](docs/backlog/scenarios/UX-3412-fresh-cache-can-fill-a-memory-backed-tmp.md) — [`--fresh-cache` can fill a memory-backed `/tmp`](docs/backlog/scenarios/UX-3412-fresh-cache-can-fill-a-memory-backed-tmp.md)
- [UX-3426](docs/backlog/scenarios/UX-3426-a-start-line-printed-late-loses-the-sandbox.md) — [a START line printed on BuildStream's tick loses or misnames its sandbox](docs/backlog/scenarios/UX-3426-a-start-line-printed-late-loses-the-sandbox.md)
- [UX-3427](docs/backlog/scenarios/UX-3427-a-killed-build-lets-a-neighbour-take-the-sandbox.md) — [in a build that was killed, a neighbour with the same commands takes the sandbox](docs/backlog/scenarios/UX-3427-a-killed-build-lets-a-neighbour-take-the-sandbox.md)
- [UX-3428](docs/backlog/scenarios/UX-3428-a-short-sandbox-is-named-by-time-after-its-neighbour.md) — [a short sandbox that ends before its START line is printed is named after a neighbour, by timing](docs/backlog/scenarios/UX-3428-a-short-sandbox-is-named-by-time-after-its-neighbour.md)
- [UX-3430](docs/backlog/scenarios/UX-3430-an-unnamed-sandbox-leaves-a-false-never-read.md) — [a sandbox nothing names leaves its element's dependencies "never read"](docs/backlog/scenarios/UX-3430-an-unnamed-sandbox-leaves-a-false-never-read.md)
- [UX-3431](docs/backlog/scenarios/UX-3431-a-sandbox-with-no-record-leaves-its-tokens-to-another.md) — [a sandbox that left no trace record leaves its tokens to another element](docs/backlog/scenarios/UX-3431-a-sandbox-with-no-record-leaves-its-tokens-to-another.md)
- [UX-3432](docs/backlog/scenarios/UX-3432-a-ctrl-c-inside-a-weakref-callback-is-swallowed.md) — [a Ctrl-C that lands inside a weakref callback is swallowed until the next check point](docs/backlog/scenarios/UX-3432-a-ctrl-c-inside-a-weakref-callback-is-swallowed.md)
- [UX-3433](docs/backlog/scenarios/UX-3433-a-sigterm-as-a-grace-runs-out-can-kill-the-build.md) — [an outer capture's SIGTERM, a moment before the inner one notes its own lapse, kills the build](docs/backlog/scenarios/UX-3433-a-sigterm-as-a-grace-runs-out-can-kill-the-build.md)
- [UX-3434](docs/backlog/scenarios/UX-3434-a-stalled-terminal-turns-one-ctrl-c-into-a-kill.md) — [one Ctrl-C kills a build that is ending, when the terminal stops taking output during the grace](docs/backlog/scenarios/UX-3434-a-stalled-terminal-turns-one-ctrl-c-into-a-kill.md)
- [UX-3450](docs/backlog/scenarios/UX-3450-doctor-says-what-can-be-done-here.md) — [`bga doctor` says what can be done here](docs/backlog/scenarios/UX-3450-doctor-says-what-can-be-done-here.md)
- [UX-3452](docs/backlog/scenarios/UX-3452-the-demo-store-holds-the-plane-2-report.md) — [the demo store holds the Plane 2 report](docs/backlog/scenarios/UX-3452-the-demo-store-holds-the-plane-2-report.md)
- [UX-3620](docs/backlog/scenarios/UX-3620-a-rebuild-whose-inputs-came-out-identical-still-runs.md) — [a rebuild whose inputs came out identical still runs](docs/backlog/scenarios/UX-3620-a-rebuild-whose-inputs-came-out-identical-still-runs.md)
- [UX-3621](docs/backlog/scenarios/UX-3621-a-capture-does-not-say-which-elements-an-action-cache-answered.md) — [a capture does not say which elements an action cache answered](docs/backlog/scenarios/UX-3621-a-capture-does-not-say-which-elements-an-action-cache-answered.md)
- [UX-3669](docs/backlog/scenarios/UX-3669-a-lab-run-ends-when-its-meter-answers-later-than-five-seconds.md) — [a lab run ends in a traceback when its meter answers later than 5 s](docs/backlog/scenarios/UX-3669-a-lab-run-ends-when-its-meter-answers-later-than-five-seconds.md)

**viewer**

- [UX-2922](docs/backlog/scenarios/UX-2922-the-page-finds-its-own-verdicts-disagreeing-and-says-so-only-in-its-sixth-chapter.md) — [the page finds its own verdicts disagreeing and says so only in its sixth chapter](docs/backlog/scenarios/UX-2922-the-page-finds-its-own-verdicts-disagreeing-and-says-so-only-in-its-sixth-chapter.md)
- [UX-2924](docs/backlog/scenarios/UX-2924-the-chain-folds-by-position-and-hides-its-second-longest-element.md) — [the chain folds by position and hides its second-longest element](docs/backlog/scenarios/UX-2924-the-chain-folds-by-position-and-hides-its-second-longest-element.md)
- [UX-2925](docs/backlog/scenarios/UX-2925-a-table-inside-a-definition-list-is-held-to-prose-width-and-its-answer-column-is-off-screen.md) — [a table inside a definition list is held to prose width, and its answer column is off screen](docs/backlog/scenarios/UX-2925-a-table-inside-a-definition-list-is-held-to-prose-width-and-its-answer-column-is-off-screen.md)
- [UX-2927](docs/backlog/scenarios/UX-2927-on-a-phone-a-real-runs-header-is-110-px-and-covers-the-title-a-link-lands-on.md) — [on a phone a real run's header is 110 px and covers the title a link lands on](docs/backlog/scenarios/UX-2927-on-a-phone-a-real-runs-header-is-110-px-and-covers-the-title-a-link-lands-on.md)
- [UX-2928](docs/backlog/scenarios/UX-2928-one-duration-reads-in-minutes-in-one-place-and-hours-in-another.md) — [one duration reads in minutes in one place and hours in another](docs/backlog/scenarios/UX-2928-one-duration-reads-in-minutes-in-one-place-and-hours-in-another.md)
- [UX-2931](docs/backlog/scenarios/UX-2931-on-a-capacity-bound-run-the-what-if-offers-the-chains-elements.md) — [on a capacity-bound run the what-if offers the chain's elements](docs/backlog/scenarios/UX-2931-on-a-capacity-bound-run-the-what-if-offers-the-chains-elements.md)
- [UX-2932](docs/backlog/scenarios/UX-2932-slot-time-is-presented-as-cpu-so-an-idle-machine-reads-99-6-useful.md) — [slot time is presented as CPU, so an idle machine reads 99.6% useful](docs/backlog/scenarios/UX-2932-slot-time-is-presented-as-cpu-so-an-idle-machine-reads-99-6-useful.md)
- [UX-2933](docs/backlog/scenarios/UX-2933-the-printed-report-is-106-pages-and-its-first-answer-takes-four.md) — [the printed report is 106 pages and its first answer takes four](docs/backlog/scenarios/UX-2933-the-printed-report-is-106-pages-and-its-first-answer-takes-four.md)
- [UX-2934](docs/backlog/scenarios/UX-2934-the-headline-table-calls-the-first-action-none-and-drops-every-saving.md) — [the headline table calls the first action "none" and drops every saving](docs/backlog/scenarios/UX-2934-the-headline-table-calls-the-first-action-none-and-drops-every-saving.md)
- [UX-2935](docs/backlog/scenarios/UX-2935-eleven-small-text-and-spacing-defects-on-the-two-plane-pages.md) — [eleven small text and spacing defects on the two-plane pages](docs/backlog/scenarios/UX-2935-eleven-small-text-and-spacing-defects-on-the-two-plane-pages.md)
- [UX-2936](docs/backlog/scenarios/UX-2936-investigate-hands-over-a-process-query-the-timeline-cannot-answer.md) — [Investigate hands over a process query the timeline cannot answer](docs/backlog/scenarios/UX-2936-investigate-hands-over-a-process-query-the-timeline-cannot-answer.md)
- [UX-2940](docs/backlog/scenarios/UX-2940-a-blast-answer-draws-every-element-it-rebuilds.md) — [a blast answer draws every element it rebuilds](docs/backlog/scenarios/UX-2940-a-blast-answer-draws-every-element-it-rebuilds.md)
- [UX-2941](docs/backlog/scenarios/UX-2941-a-button-a-note-and-a-sentence-that-do-not-read.md) — [a clipped copy button, a note stuck to its button, and a sentence that repeats itself](docs/backlog/scenarios/UX-2941-a-button-a-note-and-a-sentence-that-do-not-read.md)
- [UX-3410](docs/backlog/scenarios/UX-3410-a-suggested-command-pastes-wrong-when-an-argument-has-a-space.md) — [a suggested command pastes wrong when an argument has a space](docs/backlog/scenarios/UX-3410-a-suggested-command-pastes-wrong-when-an-argument-has-a-space.md)

**guards**

- [UX-2310](docs/backlog/scenarios/UX-2310-the-relay-books-test-s-audit-pays-a-holder-whose-release-lands-after-its-read.md) — [the relay books test's audit pays a holder whose release lands after its read](docs/backlog/scenarios/UX-2310-the-relay-books-test-s-audit-pays-a-holder-whose-release-lands-after-its-read.md)
- [UX-2410](docs/backlog/scenarios/UX-2410-a-test-file-a-pull-request-adds-first-meets-load-and-the-floor-python-on-main.md) — [a test file a pull request adds first meets load and the floor Python on main](docs/backlog/scenarios/UX-2410-a-test-file-a-pull-request-adds-first-meets-load-and-the-floor-python-on-main.md)
- [UX-2413](docs/backlog/scenarios/UX-2413-lanes-collide-on-six-registers-each-of-them-appends-to.md) — [lanes collide on six registers each of them appends to](docs/backlog/scenarios/UX-2413-lanes-collide-on-six-registers-each-of-them-appends-to.md)
- [UX-2414](docs/backlog/scenarios/UX-2414-a-breaker-low-costs-a-task-file-and-lows-close-while-highs-rise.md) — [a breaker Low costs a task file, and Lows close while Highs rise](docs/backlog/scenarios/UX-2414-a-breaker-low-costs-a-task-file-and-lows-close-while-highs-rise.md)
- [UX-2652](docs/backlog/scenarios/UX-2652-the-check-of-a-scratch-backlog-reads-the-real-audits.md) — [`dev_close_task.py --check --scenarios <scratch>` reads this repository's round documents](docs/backlog/scenarios/UX-2652-the-check-of-a-scratch-backlog-reads-the-real-audits.md)
- [UX-2653](docs/backlog/scenarios/UX-2653-the-wide-pool-cells-red-when-the-users-pipe-pages-are-spent.md) — [the wide-pool cells red when the user's pipe pages are spent](docs/backlog/scenarios/UX-2653-the-wide-pool-cells-red-when-the-users-pipe-pages-are-spent.md)
- [UX-2003](docs/backlog/scenarios/UX-2003-the-anonymized-export-refuses-once-on-a-residue-lib-a-in-plane2-json.md) — [the anonymized export refused once on a residue `lib-a` in `plane2.json`](docs/backlog/scenarios/UX-2003-the-anonymized-export-refuses-once-on-a-residue-lib-a-in-plane2-json.md)
- [UX-2690](docs/backlog/scenarios/UX-2690-one-runner-runs-the-whole-suite-on-every-pull-request.md) — [one runner runs the whole suite on every pull request](docs/backlog/scenarios/UX-2690-one-runner-runs-the-whole-suite-on-every-pull-request.md)
- [UX-2691](docs/backlog/scenarios/UX-2691-main-runs-the-small-tier-a-second-time-for-fifty-minutes.md) — [main runs the small tier a second time, for fifty minutes, on every push](docs/backlog/scenarios/UX-2691-main-runs-the-small-tier-a-second-time-for-fifty-minutes.md)
- [UX-2692](docs/backlog/scenarios/UX-2692-a-line-in-conftest-makes-push-check-the-whole-suite.md) — [a line in conftest makes push-check the whole suite](docs/backlog/scenarios/UX-2692-a-line-in-conftest-makes-push-check-the-whole-suite.md)
- [UX-2693](docs/backlog/scenarios/UX-2693-the-new-test-job-would-be-the-next-critical-path.md) — [the new-test job would be the next critical path](docs/backlog/scenarios/UX-2693-the-new-test-job-would-be-the-next-critical-path.md)
- [UX-2694](docs/backlog/scenarios/UX-2694-no-one-check-says-a-pull-request-may-merge.md) — [no one check says a pull request may merge](docs/backlog/scenarios/UX-2694-no-one-check-says-a-pull-request-may-merge.md)
- [UX-2695](docs/backlog/scenarios/UX-2695-two-linear-time-clauses-red-on-a-busy-runner.md) — [two linear-time clauses red on a busy runner](docs/backlog/scenarios/UX-2695-two-linear-time-clauses-red-on-a-busy-runner.md)
- [UX-2550](docs/backlog/scenarios/UX-2550-no-guard-runs-a-shipped-script-as-a-stranger-on-its-own-host.md) — [no guard runs a shipped script as a stranger on their own host](docs/backlog/scenarios/UX-2550-no-guard-runs-a-shipped-script-as-a-stranger-on-its-own-host.md)
- [UX-2060](docs/backlog/scenarios/UX-2060-a-killed-make-leaves-its-fifo-in-the-shared-tmp-and-a-later-make-with-its-pid-stops.md) — [a killed make leaves its fifo in the shared /tmp, and a later make with its pid stops](docs/backlog/scenarios/UX-2060-a-killed-make-leaves-its-fifo-in-the-shared-tmp-and-a-later-make-with-its-pid-stops.md)
- [UX-2555](docs/backlog/scenarios/UX-2555-a-timed-kill-lands-before-its-target-starts-on-a-loaded-host.md) — [a timed kill lands before its target starts on a loaded host](docs/backlog/scenarios/UX-2555-a-timed-kill-lands-before-its-target-starts-on-a-loaded-host.md)
- [UX-2659](docs/backlog/scenarios/UX-2659-a-directory-a-test-makes-reads-as-a-path-it-rests-on.md) — [a directory a test makes in its clone reads as an untracked path it rests on](docs/backlog/scenarios/UX-2659-a-directory-a-test-makes-reads-as-a-path-it-rests-on.md)
- [UX-2634](docs/backlog/scenarios/UX-2634-an-attach-test-fails-when-its-worker-holds-some-twenty-files-open.md) — [the attach tests fail when their pytest worker holds some twenty files open](docs/backlog/scenarios/UX-2634-an-attach-test-fails-when-its-worker-holds-some-twenty-files-open.md)
- [UX-2750](docs/backlog/scenarios/UX-2750-the-alone-re-timing-runs-beside-the-rest-of-the-suite.md) — [the "alone" re-timing of a slow file runs beside the rest of the suite](docs/backlog/scenarios/UX-2750-the-alone-re-timing-runs-beside-the-rest-of-the-suite.md)
- [UX-1884](docs/backlog/scenarios/UX-1884-the-harness-regrows-requests-jsonl-with-fillers-only-never-a-real-request-row-past-the-readers-offset.md) — [the harness regrows requests.jsonl with fillers only, never a real request row past the reader's offset](docs/backlog/scenarios/UX-1884-the-harness-regrows-requests-jsonl-with-fillers-only-never-a-real-request-row-past-the-readers-offset.md)
- [UX-2753](docs/backlog/scenarios/UX-2753-one-tests-no-progress-silences-every-later-test-of-its-worker.md) — [one test's `--no-progress` silences every later test of its worker](docs/backlog/scenarios/UX-2753-one-tests-no-progress-silences-every-later-test-of-its-worker.md)
- [UX-1753](docs/backlog/scenarios/UX-1753-the-findings-table-says-it-is-test-enforced-and-the-guard-sees-8-of-43-ids.md) — [`cli.md`'s findings table says its set is test-enforced, and the guard sees 8 of the 43 ids the code emits; `upstream-exposure` is one of three missing](docs/backlog/scenarios/UX-1753-the-findings-table-says-it-is-test-enforced-and-the-guard-sees-8-of-43-ids.md)
- [UX-2287](docs/backlog/scenarios/UX-2287-a-raise-at-the-restore-loops-back-edge-escapes-signals-held.md) — [a raise at the restore loop's back-edge escapes signals held](docs/backlog/scenarios/UX-2287-a-raise-at-the-restore-loops-back-edge-escapes-signals-held.md)
- [UX-2289](docs/backlog/scenarios/UX-2289-the-labs-real-run-cells-are-refused-under-a-loaded-four-core-host.md) — [the lab's real-run cells are refused under a loaded four-core host](docs/backlog/scenarios/UX-2289-the-labs-real-run-cells-are-refused-under-a-loaded-four-core-host.md)
- [UX-2471](docs/backlog/scenarios/UX-2471-a-closed-chunk-merges-clean-only-where-merge-union-runs.md) — [a closed chunk merges clean only where merge=union runs](docs/backlog/scenarios/UX-2471-a-closed-chunk-merges-clean-only-where-merge-union-runs.md)
- [UX-2697](docs/backlog/scenarios/UX-2697-the-minted-pools-stop-bound-reds-with-the-delay-in-neither-make-nor-its-tree.md) — [the minted pool's stop bound reds with the delay in neither make nor its tree](docs/backlog/scenarios/UX-2697-the-minted-pools-stop-bound-reds-with-the-delay-in-neither-make-nor-its-tree.md)
- [UX-2731](docs/backlog/scenarios/UX-2731-the-seeded-walk-never-asks-whether-a-dead-holders-token-came-home.md) — [the seeded walk never asks whether a dead holder's token came home](docs/backlog/scenarios/UX-2731-the-seeded-walk-never-asks-whether-a-dead-holders-token-came-home.md)
- [UX-2751](docs/backlog/scenarios/UX-2751-a-reader-back-before-the-interrupt-lands-reds-the-stuck-report-cell.md) — [a reader back before the interrupt lands reds the stuck-report cell](docs/backlog/scenarios/UX-2751-a-reader-back-before-the-interrupt-lands-reds-the-stuck-report-cell.md)
- [UX-2754](docs/backlog/scenarios/UX-2754-a-slow-hand-over-of-tokens-reds-the-ready-build-cell.md) — [a slow hand-over of tokens reds the ready-build cell](docs/backlog/scenarios/UX-2754-a-slow-hand-over-of-tokens-reds-the-ready-build-cell.md)
- [UX-2755](docs/backlog/scenarios/UX-2755-walk-cells-that-only-3-11-skips-red-main-and-no-pull-request.md) — [walk cells that only 3.11 skips red main and no pull request](docs/backlog/scenarios/UX-2755-walk-cells-that-only-3-11-skips-red-main-and-no-pull-request.md)
- [UX-2756](docs/backlog/scenarios/UX-2756-a-swept-browser-profile-was-still-there-once.md) — [a swept browser profile was still there, once](docs/backlog/scenarios/UX-2756-a-swept-browser-profile-was-still-there-once.md)
- [UX-2757](docs/backlog/scenarios/UX-2757-the-daily-single-process-small-tier-meets-its-hang-bound.md) — [the daily single-process small tier meets its hang bound](docs/backlog/scenarios/UX-2757-the-daily-single-process-small-tier-meets-its-hang-bound.md)
- [UX-2759](docs/backlog/scenarios/UX-2759-a-ci-job-has-no-time-limit-of-its-own.md) — [a CI job has no time limit of its own](docs/backlog/scenarios/UX-2759-a-ci-job-has-no-time-limit-of-its-own.md)
- [UX-2761](docs/backlog/scenarios/UX-2761-the-show-walk-takes-an-interrupt-to-come-after-the-shows-spawn.md) — [the show walk takes an interrupt to come after the show's spawn](docs/backlog/scenarios/UX-2761-the-show-walk-takes-an-interrupt-to-come-after-the-shows-spawn.md)
- [UX-2762](docs/backlog/scenarios/UX-2762-the-show-walk-reads-the-threads-last-bytecode-as-unfinished-work.md) — [the show walk reads the thread's last bytecode as unfinished work](docs/backlog/scenarios/UX-2762-the-show-walk-reads-the-threads-last-bytecode-as-unfinished-work.md)
- [UX-2763](docs/backlog/scenarios/UX-2763-one-stall-of-the-host-reds-the-thinning-offers-cell.md) — [one stall of the host reds the thinning offers' cell](docs/backlog/scenarios/UX-2763-one-stall-of-the-host-reds-the-thinning-offers-cell.md)
- [UX-3065](docs/backlog/scenarios/UX-3065-a-minted-cell-kills-the-top-make-before-its-recipe-has-run.md) — [a minted-pool cell kills the top make before the recipe it reads has run](docs/backlog/scenarios/UX-3065-a-minted-cell-kills-the-top-make-before-its-recipe-has-run.md)
- [UX-3068](docs/backlog/scenarios/UX-3068-a-minted-cell-reads-one-job-too-many-beside-a-killed-sub-make.md) — [a minted-pool cell reads one job too many beside a killed sub-make](docs/backlog/scenarios/UX-3068-a-minted-cell-reads-one-job-too-many-beside-a-killed-sub-make.md)
- [UX-3080](docs/backlog/scenarios/UX-3080-the-doctors-gate-goes-stale-while-the-doctor-starts.md) — [the doctor's gate cell goes stale while the doctor starts](docs/backlog/scenarios/UX-3080-the-doctors-gate-goes-stale-while-the-doctor-starts.md)
- [UX-3084](docs/backlog/scenarios/UX-3084-one-of-a-hundred-short-spinners-ends-with-no-window.md) — [one of a hundred short spinners ends with no window](docs/backlog/scenarios/UX-3084-one-of-a-hundred-short-spinners-ends-with-no-window.md)
- [UX-3140](docs/backlog/scenarios/UX-3140-the-weekly-mutation-run-no-longer-fits-its-runner.md) — [the weekly mutation run no longer fits its runner](docs/backlog/scenarios/UX-3140-the-weekly-mutation-run-no-longer-fits-its-runner.md)
- [UX-3185](docs/backlog/scenarios/UX-3185-the-dtlto-width-test-assumes-its-sleepers-outlast-a-loaded-hosts-start.md) — [the DTLTO width test assumes its sleepers are still running when the link asks for tokens](docs/backlog/scenarios/UX-3185-the-dtlto-width-test-assumes-its-sleepers-outlast-a-loaded-hosts-start.md)
- [UX-3202](docs/backlog/scenarios/UX-3202-an-interrupt-cell-hangs-where-dash-drops-the-signal.md) — [an interrupt cell hangs for a minute where dash drops the signal](docs/backlog/scenarios/UX-3202-an-interrupt-cell-hangs-where-dash-drops-the-signal.md)
- [UX-3331](docs/backlog/scenarios/UX-3331-one-look-at-the-vault-may-meet-the-relay-holding-its-token.md) — [one look at the vault may meet the relay holding its token](docs/backlog/scenarios/UX-3331-one-look-at-the-vault-may-meet-the-relay-holding-its-token.md)
- [UX-3333](docs/backlog/scenarios/UX-3333-the-shared-cache-example-leaves-its-handlers-in-its-caller.md) — [the shared cache example leaves its signal handlers in its caller](docs/backlog/scenarios/UX-3333-the-shared-cache-example-leaves-its-handlers-in-its-caller.md)
- [UX-3380](docs/backlog/scenarios/UX-3380-a-guard-red-in-the-copy-leaves-its-modules-mutants-unrun.md) — [one guard red in the unmutated copy leaves a module's mutants unrun, and the ledger files them as survivors](docs/backlog/scenarios/UX-3380-a-guard-red-in-the-copy-leaves-its-modules-mutants-unrun.md)
- [UX-3710](docs/backlog/scenarios/UX-3710-the-small-tier-passes-half-its-bound-again.md) — [the small tier takes 1721 s on CI's record, past half its bound](docs/backlog/scenarios/UX-3710-the-small-tier-passes-half-its-bound-again.md)

**docs**

- [UX-2199](docs/backlog/scenarios/UX-2199-the-patched-run-recipe-omits-the-project-and-output-and-its-refusal-blames-the-wrapper.md) — [the patched-run recipe omits the project and output, and its refusal blames the wrapper](docs/backlog/scenarios/UX-2199-the-patched-run-recipe-omits-the-project-and-output-and-its-refusal-blames-the-wrapper.md)
- [UX-2651](docs/backlog/scenarios/UX-2651-the-verification-logs-newest-entry-covers-churn-and-cutoff.md) — [`architecture.md`'s newest Verification Log entry covers `bga churn` or `bga cutoff`, not both](docs/backlog/scenarios/UX-2651-the-verification-logs-newest-entry-covers-churn-and-cutoff.md)
- [UX-1495](docs/backlog/scenarios/UX-1495-four-sentences-the-jobserver-rounds-did-not-restate.md) — [four sentences the jobserver rounds and review 41 did not restate: the wrapper's trap, the package's imports, the run figures, the architecture log's date](docs/backlog/scenarios/UX-1495-four-sentences-the-jobserver-rounds-did-not-restate.md)
- [UX-1754](docs/backlog/scenarios/UX-1754-the-verdict-sentence-keeps-a-one-percent-threshold-and-a-cross-host-total-reads-against-the-median-ratio.md) — [`cli.md`'s verdict says a 1% change in the total is the significance threshold, and `UX-1579` reads a cross-host total against the median element ratio, so a +0.0% total reads REGRESSED](docs/backlog/scenarios/UX-1754-the-verdict-sentence-keeps-a-one-percent-threshold-and-a-cross-host-total-reads-against-the-median-ratio.md)
- [UX-1755](docs/backlog/scenarios/UX-1755-json-contracts-defines-starved-by-the-free-core-rate-and-ux-1571-takes-a-sibling-free-reference.md) — [`json-contracts.md` defines `starved` by the free-core rate, and `UX-1571` takes the reference where no sibling element ran and publishes `starved.reference`](docs/backlog/scenarios/UX-1755-json-contracts-defines-starved-by-the-free-core-rate-and-ux-1571-takes-a-sibling-free-reference.md)
- [UX-1790](docs/backlog/scenarios/UX-1790-the-relay-row-says-every-make-with-a-j-is-relayed-and-the-wrappers-new-make-rules-are-in-no-guide.md) — [`jobserver-protocol.md` says every `make -jN` beside a trusted auth is relayed, and three of round 203's `make` rules are in no guide](docs/backlog/scenarios/UX-1790-the-relay-row-says-every-make-with-a-j-is-relayed-and-the-wrappers-new-make-rules-are-in-no-guide.md)
- [UX-1792](docs/backlog/scenarios/UX-1792-bga-correlate-format-json-refuses-in-an-object-no-guide-names.md) — [`bga correlate --format json` refuses in a `{"refused": ...}` object, and no guide names it](docs/backlog/scenarios/UX-1792-bga-correlate-format-json-refuses-in-an-object-no-guide-names.md)
- [UX-2655](docs/backlog/scenarios/UX-2655-no-guide-says-the-pool-holds-or-narrows-for-memory.md) — [no guide says the pool holds or narrows for memory, or what `--bst-patch` changes in that](docs/backlog/scenarios/UX-2655-no-guide-says-the-pool-holds-or-narrows-for-memory.md)
- [UX-2822](docs/backlog/scenarios/UX-2822-architecture-md-says-only-builder-slots-set-the-wall.md) — [architecture.md says only builder slots set the wall](docs/backlog/scenarios/UX-2822-architecture-md-says-only-builder-slots-set-the-wall.md)
- [UX-3067](docs/backlog/scenarios/UX-3067-the-newest-log-entry-covers-one-lane-of-two.md) — [`architecture.md`'s newest Verification Log entry covers `bazel_clients.py` or `bga whatif`'s slots, not both](docs/backlog/scenarios/UX-3067-the-newest-log-entry-covers-one-lane-of-two.md)
- [UX-3270](docs/backlog/scenarios/UX-3270-no-example-shares-a-recc-cache-between-two-machines.md) — [no example or guide shares a recc cache between two machines](docs/backlog/scenarios/UX-3270-no-example-shares-a-recc-cache-between-two-machines.md)
- [UX-3313](docs/backlog/scenarios/UX-3313-the-documents-open-with-what-you-can-do-with-what-you-have.md) — [the documents say what you can do with what you have](docs/backlog/scenarios/UX-3313-the-documents-open-with-what-you-can-do-with-what-you-have.md)
- [UX-3332](docs/backlog/scenarios/UX-3332-architecture-md-sends-a-reader-to-an-argument-that-moved.md) — [architecture.md sends a reader to directions.md for an argument that moved](docs/backlog/scenarios/UX-3332-architecture-md-sends-a-reader-to-an-argument-that-moved.md)
- [UX-3340](docs/backlog/scenarios/UX-3340-directions-md-is-too-long-to-read.md) — [`design/directions.md` is 20,841 words, so nobody can read what was decided](docs/backlog/scenarios/UX-3340-directions-md-is-too-long-to-read.md)
- [UX-3423](docs/backlog/scenarios/UX-3423-the-newest-log-entry-covers-one-lane-of-two.md) — [`architecture.md`'s newest Verification Log entry covers `bga blast` or `bga moves`, not both](docs/backlog/scenarios/UX-3423-the-newest-log-entry-covers-one-lane-of-two.md)
- [UX-3700](docs/backlog/scenarios/UX-3700-the-help-does-not-say-that-stored-captures-answer-how-many-machines.md) — [`bga --help` does not say that stored captures answer how long builds wait for a machine](docs/backlog/scenarios/UX-3700-the-help-does-not-say-that-stored-captures-answer-how-many-machines.md)
- [UX-3702](docs/backlog/scenarios/UX-3702-an-unknown-command-lists-half-of-the-commands.md) — [a mistyped command is answered with a list that leaves out `snapshot`, `view` and `doctor`](docs/backlog/scenarios/UX-3702-an-unknown-command-lists-half-of-the-commands.md)
- [UX-3704](docs/backlog/scenarios/UX-3704-the-help-names-documents-that-the-package-does-not-hold.md) — [twelve help pages and ten messages name a document by a path that the installed package does not hold](docs/backlog/scenarios/UX-3704-the-help-names-documents-that-the-package-does-not-hold.md)
- [UX-3707](docs/backlog/scenarios/UX-3707-an-agent-that-uses-bga-has-no-page.md) — [an agent that uses `bga` on a project has no page; `AGENTS.md` speaks to one that changes it](docs/backlog/scenarios/UX-3707-an-agent-that-uses-bga-has-no-page.md)

<!-- /generated -->

## 0.8.0 — BuildStream's own builders under the jobserver (2026-12-16)

0.7.2 plus the BuildStream runtime patch (PR #423). `bga capture run --jobserver auto --bst-patch jobserver -- bst ...`
(and `bga snapshot --bst-patch jobserver`) starts pip BuildStream through `tools/jobserver/bst_patch.py`, which changes
nothing on disk: each BuildQueue builder past the one in flight holds a vault token, handed to the next build when one
ends (`UX-2213`), and the pool opens at `cores - 1` whatever `--builders` says (`UX-2211`'s seed slice). The launcher
refuses any BuildStream whose 29 hooked sources do not match the hashes read on 2.8.0-2.8.2, and any wrapper, before it
patches anything (`UX-2212`); the design and its breaker passes are `UX-2210`. It is off by default; stock `bst` runs
as before. Also: the release state now records flags, so a new flag reads `extending` (`UX-2197`).

**The patch is an experiment, not a default.** Admission from the one vault (`UX-2211`'s other half), the sandbox pool
(`UX-2214`), the token held around the sandbox run only (`UX-2215`) and the reading against `off` and today's `auto`
(`UX-2216`) are open; no saving is measured yet.

**Contract delta:** no contract bumped and no command added — the twenty-nine contracts and the command surface are
`0.7.2`'s; one flag added, `capture run --bst-patch` (hidden on `snapshot`), which makes the row `extending`.
`run_instance.jobserver.seed` reads `cores - 1` under `--bst-patch`.

**Upgrade note:** none from 0.7.2; without `--bst-patch` nothing changes.

**Carried findings.** Review 52 (closed-row marker 1620) filed nothing new. Walk seed 11 filed three: the guide's
patched-run recipe omits `PROJECT_DIR OUTPUT` and its refusal blames the wrapper (`UX-2199`), a shell wrapper named
`bst` refused for the wrong reason (`UX-2200`), and `snapshot --bst-patch` wanting `bst` on PATH (`UX-2201`). Still open
from earlier walks: `UX-1998`..`UX-2001` and `UX-2193`.

```text state
digest: b3146fed0d3e
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show jobserver junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
flags: --version analyze/--allow-partial-cold analyze/--capacity analyze/--cold analyze/--diagnostics analyze/--explain analyze/--format analyze/--full-path analyze/--full-sources analyze/--heuristic analyze/--history-dir analyze/--log-file analyze/--no-plane2 analyze/--output analyze/--plane2 analyze/--quiet analyze/--replay analyze/--verbose blast/--format blast/--no-cost blast/--output blast/--project blast/--target bundle/--anonymize bundle/--export bundle/--key-fingerprint bundle/--load bundle/--no-plane2 bundle/--output bundle/--resolve cache-trend/--format cache-trend/--output capture/run/--bst-patch capture/run/--jobserver-auth-override capture/run/--lto-cap capture/run/--wrapper-dir capture/run/--wrapper-dir-mode compare/--allow-cross-host compare/--allow-mismatch compare/--band-from-class compare/--band-k compare/--baseline-plane2 compare/--baseline-run compare/--blend compare/--bundles compare/--candidate-plane2 compare/--capacity compare/--fail-on-efficiency-regression compare/--fail-on-inefficient-additions compare/--fail-on-low-confidence compare/--fail-on-regression compare/--format compare/--log-file compare/--max-addition-stretch compare/--max-efficiency-drop compare/--min-efficiency compare/--native-report compare/--output compare/--quiet compare/--reanalyse compare/--regression-threshold compare/--require-efficiency-signal compare/--verbose correlate/--cache-logs correlate/--capacity correlate/--explain correlate/--format correlate/--full-path correlate/--full-sources correlate/--log-file correlate/--output correlate/--quiet correlate/--verbose diagnostics/--capacity diagnostics/--explain diagnostics/--format diagnostics/--full-path diagnostics/--full-sources diagnostics/--log-file diagnostics/--output diagnostics/--quiet diagnostics/--verbose floors/--allow-partial-cold floors/--capacity floors/--cold floors/--explain floors/--format floors/--full-path floors/--full-sources floors/--history-dir floors/--log-file floors/--output floors/--quiet floors/--verbose graph/--by-kind graph/--capacity graph/--explain graph/--format graph/--full-path graph/--full-sources graph/--log-file graph/--output graph/--quiet graph/--verbose jobserver/doctor/--helper junction-cost/--format junction-cost/--output replay/--capacity replay/--explain replay/--format replay/--full-path replay/--full-sources replay/--heuristic replay/--log-file replay/--output replay/--quiet replay/--replay replay/--verbose sweep/--calibration-dir sweep/--capacity sweep/--format sweep/--log-file sweep/--max-capacity sweep/--min-capacity sweep/--output sweep/--plane2 sweep/--quiet sweep/--resource sweep/--step sweep/--verbose utilisation/--capacity utilisation/--explain utilisation/--format utilisation/--full-path utilisation/--full-sources utilisation/--log-file utilisation/--output utilisation/--quiet utilisation/--verbose variant-cost/--format variant-cost/--output whatif/--drop-edge whatif/--element whatif/--format whatif/--output
```

### What landed

<!-- generated: UX-252 1615→1622 -->
7 scenarios closed (closed-row markers 1615 → 1622).

**contracts**

- [UX-2197](docs/backlog/scenarios/UX-2197-a-new-flag-derives-patch-because-the-release-state-records-no-flags.md) — [a new flag derives `patch`, because the release state records no flags](docs/backlog/scenarios/UX-2197-a-new-flag-derives-patch-because-the-release-state-records-no-flags.md)
- [UX-2198](docs/backlog/scenarios/UX-2198-cut-release-0-8-0-extending.md) — [cut release 0.8.0, extending](docs/backlog/scenarios/UX-2198-cut-release-0-8-0-extending.md)

**capture**

- [UX-2210](docs/backlog/scenarios/UX-2210-the-buildstream-runtime-patch-lane-is-designed-before-it-is-built.md) — [the BuildStream runtime-patch lane is designed before it is built](docs/backlog/scenarios/UX-2210-the-buildstream-runtime-patch-lane-is-designed-before-it-is-built.md)
- [UX-2212](docs/backlog/scenarios/UX-2212-a-bga-switch-runs-bst-through-a-patch-that-refuses-any-other-version.md) — [a bga switch runs bst through a runtime patch that refuses a BuildStream whose hooked code moved](docs/backlog/scenarios/UX-2212-a-bga-switch-runs-bst-through-a-patch-that-refuses-any-other-version.md)
- [UX-2213](docs/backlog/scenarios/UX-2213-a-patched-scheduler-takes-a-builder-slot-as-a-vault-token.md) — [a patched scheduler takes a builder slot as a vault token, in its own queue order](docs/backlog/scenarios/UX-2213-a-patched-scheduler-takes-a-builder-slot-as-a-vault-token.md)

**guards**

- [UX-2196](docs/backlog/scenarios/UX-2196-the-slow-file-guard-picks-a-bst-gated-file-as-its-small-file.md) — [the slow-file guard picks a bst-gated file as its small file](docs/backlog/scenarios/UX-2196-the-slow-file-guard-picks-a-bst-gated-file-as-its-small-file.md)
- [UX-2224](docs/backlog/scenarios/UX-2224-the-small-file-picker-skips-a-bst-gated-file.md) — [the small-file picker skips a bst-gated file](docs/backlog/scenarios/UX-2224-the-small-file-picker-skips-a-bst-gated-file.md)

<!-- /generated -->

## 0.7.2 — junctioned targets keep their project (2026-12-15)

0.7.1 plus round 221's four rows, all about an element a junction ships. BuildStream names it by the path that reaches
it, `junctions/platform.bst:pkgs/zlib.bst`, while its log's `Targets:` line prints the short `pkgs/zlib.bst`, and two
projects can ship the same short name. `bga extract` now qualifies a junctioned target from the log's own `Pipeline`
block and refuses a short name two projects ship until `--target` says which (`UX-2186`). The jobserver's decision,
its annotation and its held tokens keep the element's project, so an annotation applies to its own project's element
only (`UX-2187`). `blast` and `whatif` say when a top-level element has junctioned namesakes (`UX-2188`), and one
Junctions section in `real-project.md` states what a junction changes per command (`UX-2189`).

**The jobserver stays pilot-ready and off by default**, still waiting on the 16-core owner reading for its savings
figure; `UX-2140` (a mixed graph 10.7% slower under `auto`) and `UX-2062` (a recipe that clears MAKEFLAGS runs past
the pool) still ship open.

**Contract delta:** none bumped — the twenty-nine contracts and the command surface are `0.7.1`'s, which makes the row
`patch`; `blast/v2` and `whatif/v1` gain an optional `namesakes` key (permitted, not required, `UX-2188`).

**Upgrade note:** none from 0.7.1. A jobserver annotation that named a junctioned element by its short name now
applies only to the top project's element of that name (`UX-2187`).

**Carried findings.** Review 51 (closed-row marker 1614) filed nothing new. Walk seed 10 filed one: `blast` and
`whatif` exit 0 on an element they refuse, so a CI script cannot tell a typo from an answer (`UX-2193`). Walk seed 8's
four still ship open: `UX-1998`, `UX-1999`, `UX-2000` and `UX-2001`.

```text state
digest: 3a5395ffeeeb
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show jobserver junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
flags: --version analyze/--allow-partial-cold analyze/--capacity analyze/--cold analyze/--diagnostics analyze/--explain analyze/--format analyze/--full-path analyze/--full-sources analyze/--heuristic analyze/--history-dir analyze/--log-file analyze/--no-plane2 analyze/--output analyze/--plane2 analyze/--quiet analyze/--replay analyze/--verbose blast/--format blast/--no-cost blast/--output blast/--project blast/--target bundle/--anonymize bundle/--export bundle/--key-fingerprint bundle/--load bundle/--no-plane2 bundle/--output bundle/--resolve cache-trend/--format cache-trend/--output capture/run/--jobserver-auth-override capture/run/--lto-cap capture/run/--wrapper-dir capture/run/--wrapper-dir-mode compare/--allow-cross-host compare/--allow-mismatch compare/--band-from-class compare/--band-k compare/--baseline-plane2 compare/--baseline-run compare/--blend compare/--bundles compare/--candidate-plane2 compare/--capacity compare/--fail-on-efficiency-regression compare/--fail-on-inefficient-additions compare/--fail-on-low-confidence compare/--fail-on-regression compare/--format compare/--log-file compare/--max-addition-stretch compare/--max-efficiency-drop compare/--min-efficiency compare/--native-report compare/--output compare/--quiet compare/--reanalyse compare/--regression-threshold compare/--require-efficiency-signal compare/--verbose correlate/--cache-logs correlate/--capacity correlate/--explain correlate/--format correlate/--full-path correlate/--full-sources correlate/--log-file correlate/--output correlate/--quiet correlate/--verbose diagnostics/--capacity diagnostics/--explain diagnostics/--format diagnostics/--full-path diagnostics/--full-sources diagnostics/--log-file diagnostics/--output diagnostics/--quiet diagnostics/--verbose floors/--allow-partial-cold floors/--capacity floors/--cold floors/--explain floors/--format floors/--full-path floors/--full-sources floors/--history-dir floors/--log-file floors/--output floors/--quiet floors/--verbose graph/--by-kind graph/--capacity graph/--explain graph/--format graph/--full-path graph/--full-sources graph/--log-file graph/--output graph/--quiet graph/--verbose jobserver/doctor/--helper junction-cost/--format junction-cost/--output replay/--capacity replay/--explain replay/--format replay/--full-path replay/--full-sources replay/--heuristic replay/--log-file replay/--output replay/--quiet replay/--replay replay/--verbose sweep/--calibration-dir sweep/--capacity sweep/--format sweep/--log-file sweep/--max-capacity sweep/--min-capacity sweep/--output sweep/--plane2 sweep/--quiet sweep/--resource sweep/--step sweep/--verbose utilisation/--capacity utilisation/--explain utilisation/--format utilisation/--full-path utilisation/--full-sources utilisation/--log-file utilisation/--output utilisation/--quiet utilisation/--verbose variant-cost/--format variant-cost/--output whatif/--drop-edge whatif/--element whatif/--format whatif/--output
```

### What landed

<!-- generated: UX-252 1610→1615 -->
5 scenarios closed (closed-row markers 1610 → 1615).

**contracts**

- [UX-2194](docs/backlog/scenarios/UX-2194-cut-release-0-7-2-patch.md) — [cut release 0.7.2, patch](docs/backlog/scenarios/UX-2194-cut-release-0-7-2-patch.md)

**analysis**

- [UX-2188](docs/backlog/scenarios/UX-2188-a-short-element-name-with-junctioned-namesakes-says-so.md) — [a short element name with junctioned namesakes says so](docs/backlog/scenarios/UX-2188-a-short-element-name-with-junctioned-namesakes-says-so.md)

**capture**

- [UX-2186](docs/backlog/scenarios/UX-2186-extract-qualifies-a-junctioned-target-from-the-logs-own-pipeline-block.md) — [`bga extract` qualifies a junctioned target from the log's own Pipeline block](docs/backlog/scenarios/UX-2186-extract-qualifies-a-junctioned-target-from-the-logs-own-pipeline-block.md)
- [UX-2187](docs/backlog/scenarios/UX-2187-a-junctioned-elements-jobserver-decision-keeps-its-project.md) — [a junctioned element's jobserver decision and annotation keep its project](docs/backlog/scenarios/UX-2187-a-junctioned-elements-jobserver-decision-keeps-its-project.md)

**docs**

- [UX-2189](docs/backlog/scenarios/UX-2189-one-junctions-section-states-every-restriction.md) — [one Junctions section states every restriction a junction brings](docs/backlog/scenarios/UX-2189-one-junctions-section-states-every-restriction.md)

<!-- /generated -->

## 0.7.1 — the 3.11 floor green again, and the jobserver batch (2026-12-14)

0.7.0 plus the 43 rows closed since, most of them the jobserver batch's. The pool hands a refund to its holder once
however the holder exits (`UX-1832`, `UX-1834`, `UX-1835`, `UX-1838`), judges a zombie or a holder killed mid-audit as
gone (`UX-1821`, `UX-1822`), and follows a live affinity and a cgroup quota when it reads busy cores (`UX-1936`..`UX-1938`).
The gate the jobserver loads keeps a relay's tokens out of an orphan's hands (`UX-1910`, `UX-1911`), holds make's exit
count to its seed (`UX-2040`), and one trust rule judges every descriptor it is handed (`UX-2059`, `UX-2012`,
`UX-2013`); the make wrapper stops rewriting (GNU)MAKEFLAGS values (`UX-1859`). A prebuilt hook loads in any sandbox,
musl 1.1/1.2 and glibc 2.17..2.39, on x86_64 and aarch64 (`UX-2018`). `analyze` and `correlate` say when builders past the cores starve the critical path under `auto`
(`UX-2015`), and `tools/owner_reading.py` is the one script an owner runs on a 16-core host for the savings figure
(`UX-2017`). main's push matrix is green on the 3.11 floor again: a test helper called `os.unshare`, which is 3.12+
(`UX-2181`), and the scheduled Timing run, its load flake and its download flake are closed beside it
(`UX-2182`..`UX-2184`).

**The jobserver stays pilot-ready and off by default.** Still no savings figure: it waits on the 16-core owner reading.
Two known High rows ship open: under `auto` the pool withdraws its tokens for load that is not its own, so a mixed
graph runs 10.7% slower than `off` (`UX-2140`), and a recipe that clears MAKEFLAGS runs its make at its own width
past the pool (`UX-2062`).

**Contract delta:** none — the twenty-nine contracts and the command surface are `0.7.0`'s, which makes the row
`patch`.

**Upgrade note:** none from 0.7.0. 0.6.1's note retires: a prebuilt hook no longer needs glibc 2.34 or newer in the
sandbox (`UX-2018`).

**Carried findings.** Reviews 49 and 50 (closed-row markers 1574 and 1600) filed nothing new. Walk seed 9 filed
nothing; walk seed 8's four still ship open: the capacity Note beside a run-context that records both inputs
(`UX-1998`), a Plane 2 report joined though it shares no element with the run (`UX-1999`), a Perfetto hand-off with
no timeline behind it (`UX-2000`), and `bga jobserver doctor` calling make 4.3's pipe pair a FIFO (`UX-2001`).

```text state
digest: e2ed60915db6
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show jobserver junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
```

### What landed

<!-- generated: UX-252 1567→1610 -->
43 scenarios closed (closed-row markers 1567 → 1610).

**contracts**

- [UX-2185](docs/backlog/scenarios/UX-2185-cut-release-0-7-1-patch.md) — [cut release 0.7.1, patch](docs/backlog/scenarios/UX-2185-cut-release-0-7-1-patch.md)

**analysis**

- [UX-2015](docs/backlog/scenarios/UX-2015-bga-says-when-builders-past-the-cores-under-auto-starve-the-critical-path.md) — [bga says when builders past the cores, under auto, starve the critical path](docs/backlog/scenarios/UX-2015-bga-says-when-builders-past-the-cores-under-auto-starve-the-critical-path.md)

**capture**

- [UX-1835](docs/backlog/scenarios/UX-1835-a-stale-pid-map-outranks-the-rows-fifo.md) — [a stale pid map outranks the acquire row's fifo](docs/backlog/scenarios/UX-1835-a-stale-pid-map-outranks-the-rows-fifo.md)
- [UX-1838](docs/backlog/scenarios/UX-1838-a-tagged-acquire-from-the-vault-shrinks-the-proxys-room.md) — [a tagged acquire that read the vault shrinks the element's proxy room](docs/backlog/scenarios/UX-1838-a-tagged-acquire-from-the-vault-shrinks-the-proxys-room.md)
- [UX-1832](docs/backlog/scenarios/UX-1832-a-claim-after-a-deferred-exit-refunds-an-untagged-holder-twice.md) — [a claim after a deferred exit refunds an untagged host holder twice](docs/backlog/scenarios/UX-1832-a-claim-after-a-deferred-exit-refunds-an-untagged-holder-twice.md)
- [UX-1834](docs/backlog/scenarios/UX-1834-one-untagged-key-on-two-fifos-is-refunded-twice.md) — [one untagged key on two FIFOs is refunded twice](docs/backlog/scenarios/UX-1834-one-untagged-key-on-two-fifos-is-refunded-twice.md)
- [UX-1821](docs/backlog/scenarios/UX-1821-a-zombie-holder-is-judged-alive.md) — [a zombie holder is judged alive](docs/backlog/scenarios/UX-1821-a-zombie-holder-is-judged-alive.md)
- [UX-1822](docs/backlog/scenarios/UX-1822-a-holder-killed-between-the-stop-audit-and-the-final-row-reads-live.md) — [a holder killed between the controller's stop audit and its final row reads live](docs/backlog/scenarios/UX-1822-a-holder-killed-between-the-stop-audit-and-the-final-row-reads-live.md)
- [UX-1828](docs/backlog/scenarios/UX-1828-the-harness-never-runs-a-host-pid-client-on-a-proxy.md) — [the jobserver harness never runs a host-pid client on a proxy FIFO](docs/backlog/scenarios/UX-1828-the-harness-never-runs-a-host-pid-client-on-a-proxy.md)
- [UX-2006](docs/backlog/scenarios/UX-2006-on-a-host-no-wider-than-the-critical-path-the-safe-cap-is-one-builder-and-serializes-two-giants.md) — [on a host no wider than the critical path, the safe cap is one builder and serializes two giants](docs/backlog/scenarios/UX-2006-on-a-host-no-wider-than-the-critical-path-the-safe-cap-is-one-builder-and-serializes-two-giants.md)
- [UX-2008](docs/backlog/scenarios/UX-2008-the-late-peak-fixture-sits-on-its-own-threshold-on-x86.md) — [the late-peak fixture sits on its own threshold on x86, so its shape check passes or fails by rounding](docs/backlog/scenarios/UX-2008-the-late-peak-fixture-sits-on-its-own-threshold-on-x86.md)
- [UX-2017](docs/backlog/scenarios/UX-2017-one-script-the-owner-runs-on-a-16-core-host-returns-one-json.md) — [one script the owner runs on a 16-core host returns one JSON](docs/backlog/scenarios/UX-2017-one-script-the-owner-runs-on-a-16-core-host-returns-one-json.md)
- [UX-2018](docs/backlog/scenarios/UX-2018-a-prebuilt-hook-loads-in-any-sandbox-on-x86-64-and-aarch64.md) — [a prebuilt hook loads in any sandbox, on x86_64 and aarch64](docs/backlog/scenarios/UX-2018-a-prebuilt-hook-loads-in-any-sandbox-on-x86-64-and-aarch64.md)
- [UX-2016](docs/backlog/scenarios/UX-2016-the-pool-grants-a-short-token-to-the-critical-path-first.md) — [the pool grants a short token to the critical path first](docs/backlog/scenarios/UX-2016-the-pool-grants-a-short-token-to-the-critical-path-first.md)
- [UX-1944](docs/backlog/scenarios/UX-1944-the-doctor-reads-max-jobs-with-a-space-but-not-with-an-equals-sign.md) — [the doctor reads `--max-jobs 64` but not `--max-jobs=64`](docs/backlog/scenarios/UX-1944-the-doctor-reads-max-jobs-with-a-space-but-not-with-an-equals-sign.md)
- [UX-2014](docs/backlog/scenarios/UX-2014-the-project-conf-reader-raises-on-a-conf-that-is-not-a-mapping.md) — [the project.conf reader raises on a conf that is not a mapping](docs/backlog/scenarios/UX-2014-the-project-conf-reader-raises-on-a-conf-that-is-not-a-mapping.md)
- [UX-1938](docs/backlog/scenarios/UX-1938-an-affinity-that-changes-every-tick-makes-every-busy-read-none-and-tick-skips-the-psi-withdrawals.md) — [an affinity that changes on every tick makes every busy read None, and tick() then skips the PSI withdrawals too](docs/backlog/scenarios/UX-1938-an-affinity-that-changes-every-tick-makes-every-busy-read-none-and-tick-skips-the-psi-withdrawals.md)
- [UX-1936](docs/backlog/scenarios/UX-1936-under-a-cgroup-cpu-quota-the-pools-capacity-is-the-quota-but-busy-is-read-over-the-affinity-set.md) — [under a cgroup cpu quota the pool's capacity comes from the quota but busy is read over the whole affinity set, so foreign load the quota never charges starves the pool to its floor](docs/backlog/scenarios/UX-1936-under-a-cgroup-cpu-quota-the-pools-capacity-is-the-quota-but-busy-is-read-over-the-affinity-set.md)
- [UX-1937](docs/backlog/scenarios/UX-1937-the-pools-capacity-is-resolved-once-at-start.md) — [the pool's capacity is resolved once at start, while the busy set follows the live affinity](docs/backlog/scenarios/UX-1937-the-pools-capacity-is-resolved-once-at-start.md)
- [UX-1856](docs/backlog/scenarios/UX-1856-the-jobserver-loads-the-gate-and-the-classifier-reads-an-attached-relay-as-inside-the-pool.md) — [the jobserver loads the gate, and the classifier reads an attached relay as inside the pool](docs/backlog/scenarios/UX-1856-the-jobserver-loads-the-gate-and-the-classifier-reads-an-attached-relay-as-inside-the-pool.md)
- [UX-1926](docs/backlog/scenarios/UX-1926-a-relay-that-starts-and-exits-at-once-leaves-make-serial-with-nothing-said.md) — [a relay that starts and exits at once leaves make serial, with nothing said](docs/backlog/scenarios/UX-1926-a-relay-that-starts-and-exits-at-once-leaves-make-serial-with-nothing-said.md)
- [UX-1798](docs/backlog/scenarios/UX-1798-a-relay-that-never-answers-holds-make-at-close.md) — [a relay that never answers holds make at close](docs/backlog/scenarios/UX-1798-a-relay-that-never-answers-holds-make-at-close.md)
- [UX-1942](docs/backlog/scenarios/UX-1942-a-relay-under-a-hard-fd-limit-of-700-or-less-says-width-one-while-plain-lines-run-wide.md) — [a relay under a hard fd limit of 700 or less says plain lines run at width 1 while they run wide, and the doctor reads ready](docs/backlog/scenarios/UX-1942-a-relay-under-a-hard-fd-limit-of-700-or-less-says-width-one-while-plain-lines-run-wide.md)
- [UX-2040](docs/backlog/scenarios/UX-2040-the-gate-leaves-makes-exit-count-equal-to-its-seed-past-the-pipes-capacity-and-on-a-failed-attach.md) — [the gate leaves make's exit count equal to its seed, past the pipe's capacity and on a failed attach](docs/backlog/scenarios/UX-2040-the-gate-leaves-makes-exit-count-equal-to-its-seed-past-the-pipes-capacity-and-on-a-failed-attach.md)
- [UX-1910](docs/backlog/scenarios/UX-1910-an-attached-relay-returns-its-tokens-while-orphans-run-on-copies.md) — [an attached relay returns its tokens while orphaned jobs still run on their copies](docs/backlog/scenarios/UX-1910-an-attached-relay-returns-its-tokens-while-orphans-run-on-copies.md)
- [UX-1911](docs/backlog/scenarios/UX-1911-a-stopped-relay-gives-its-tokens-back-after-the-pools-refill.md) — [a relay stopped across its make's death gives its tokens back after the outer pool's refill](docs/backlog/scenarios/UX-1911-a-stopped-relay-gives-its-tokens-back-after-the-pools-refill.md)
- [UX-1859](docs/backlog/scenarios/UX-1859-the-make-wrapper-stops-rewriting-makeflags-values.md) — [the make wrapper stops rewriting (GNU)MAKEFLAGS values](docs/backlog/scenarios/UX-1859-the-make-wrapper-stops-rewriting-makeflags-values.md)
- [UX-1919](docs/backlog/scenarios/UX-1919-a-reference-can-expand-into-an-option-that-overrides-a-literal-width.md) — [a reference can expand into an option that overrides a literal width](docs/backlog/scenarios/UX-1919-a-reference-can-expand-into-an-option-that-overrides-a-literal-width.md)
- [UX-2054](docs/backlog/scenarios/UX-2054-a-make-4-3-hands-the-gates-pair-to-its-plain-recipes-and-sub-makes.md) — [a make 4.3 hands the gate's pair to its plain recipes and sub-makes](docs/backlog/scenarios/UX-2054-a-make-4-3-hands-the-gates-pair-to-its-plain-recipes-and-sub-makes.md)
- [UX-2059](docs/backlog/scenarios/UX-2059-a-stale-auth-naming-a-callers-pipe-passes-the-trust-rule-and-its-bytes-become-tokens.md) — [a stale auth naming a caller's pipe passes the trust rule, and its bytes become tokens](docs/backlog/scenarios/UX-2059-a-stale-auth-naming-a-callers-pipe-passes-the-trust-rule-and-its-bytes-become-tokens.md)
- [UX-1927](docs/backlog/scenarios/UX-1927-the-fifo-pair-rewrite-forks-once-per-wrapped-make-to-build-its-blank-set.md) — [the fifo-pair rewrite forks once per wrapped make to build its blank set](docs/backlog/scenarios/UX-1927-the-fifo-pair-rewrite-forks-once-per-wrapped-make-to-build-its-blank-set.md)
- [UX-2012](docs/backlog/scenarios/UX-2012-a-regular-file-on-the-relayed-fd-with-no-proc-mints-tokens.md) — [a regular file on the relayed fd, with no /proc, mints tokens](docs/backlog/scenarios/UX-2012-a-regular-file-on-the-relayed-fd-with-no-proc-mints-tokens.md)
- [UX-2013](docs/backlog/scenarios/UX-2013-a-write-only-pipe-on-the-relayed-fd-with-no-proc-stops-the-build.md) — [a write-only pipe on the relayed fd, with no /proc, stops the build](docs/backlog/scenarios/UX-2013-a-write-only-pipe-on-the-relayed-fd-with-no-proc-stops-the-build.md)

**guards**

- [UX-2010](docs/backlog/scenarios/UX-2010-a-browser-guard-reds-when-a-cdp-call-returns-an-error-and-no-result.md) — [a browser guard reds when a CDP call returns an error and no result](docs/backlog/scenarios/UX-2010-a-browser-guard-reds-when-a-cdp-call-returns-an-error-and-no-result.md)
- [UX-2002](docs/backlog/scenarios/UX-2002-the-minted-pool-s-j4-stop-bound-is-one-tick-of-wall-time-and-a-loaded-runner-overshoots-it.md) — [the minted pool's J4 stop bound is one tick of wall time, and a loaded runner overshoots it](docs/backlog/scenarios/UX-2002-the-minted-pool-s-j4-stop-bound-is-one-tick-of-wall-time-and-a-loaded-runner-overshoots-it.md)
- [UX-1996](docs/backlog/scenarios/UX-1996-the-leak-example-test-reds-on-ci-with-eagain-on-read-from-the-seed.md) — [`test_the_leak_example_refunds_only_the_dead_holder` reds on CI with EAGAIN on `os.read` from the seed](docs/backlog/scenarios/UX-1996-the-leak-example-test-reds-on-ci-with-eagain-on-read-from-the-seed.md)
- [UX-2120](docs/backlog/scenarios/UX-2120-a-deleted-test-file-empties-the-touching-sweep.md) — [a deleted test file empties the touching sweep](docs/backlog/scenarios/UX-2120-a-deleted-test-file-empties-the-touching-sweep.md)
- [UX-2181](docs/backlog/scenarios/UX-2181-the-minted-pool-walk-calls-os-unshare-which-the-3-11-floor-does-not-have.md) — [the minted-pool walk calls os.unshare, which the 3.11 floor does not have](docs/backlog/scenarios/UX-2181-the-minted-pool-walk-calls-os-unshare-which-the-3-11-floor-does-not-have.md)
- [UX-2182](docs/backlog/scenarios/UX-2182-the-timing-workflow-runs-the-suite-without-the-user-namespace-sysctl.md) — [the Timing workflow runs the suite without the user-namespace sysctl](docs/backlog/scenarios/UX-2182-the-timing-workflow-runs-the-suite-without-the-user-namespace-sysctl.md)
- [UX-2183](docs/backlog/scenarios/UX-2183-a-dropped-tls-handshake-to-the-nix-cache-fails-the-test-that-staged-it.md) — [a dropped TLS handshake to the nix cache fails the test that staged it](docs/backlog/scenarios/UX-2183-a-dropped-tls-handshake-to-the-nix-cache-fails-the-test-that-staged-it.md)
- [UX-2184](docs/backlog/scenarios/UX-2184-the-minted-pool-s-j4-spawn-bound-is-half-a-second-of-wall-time-and-a-loaded-runner-overshoots-it.md) — [the minted pool's J4 spawn bound is half a second of wall time, and a loaded runner overshoots it](docs/backlog/scenarios/UX-2184-the-minted-pool-s-j4-spawn-bound-is-half-a-second-of-wall-time-and-a-loaded-runner-overshoots-it.md)

**docs**

- [UX-2005](docs/backlog/scenarios/UX-2005-the-jobserver-guide-does-not-say-what-recc-changes-or-that-it-is-not-needed.md) — [the jobserver guide does not say what recc changes, or that it is not needed](docs/backlog/scenarios/UX-2005-the-jobserver-guide-does-not-say-what-recc-changes-or-that-it-is-not-needed.md)
- [UX-2053](docs/backlog/scenarios/UX-2053-a-synthetic-error-response-prices-zero-when-it-bills-nothing.md) — [a `<synthetic>` error response prices at $0 while it bills nothing, so one such response no longer turns a run's cost into a dash](docs/backlog/scenarios/UX-2053-a-synthetic-error-response-prices-zero-when-it-bills-nothing.md)

<!-- /generated -->

## 0.7.0 — a jobserver ready for a pilot, and recc and DTLTO read (2026-12-07)

0.6.3 plus the 234 rows closed since, most of them the jobserver's. The pool, its wrappers and the hook were hardened
against faults found by a breaker that attacks the merged code from its invariants (`UX-1491`) and a harness that
interleaves the pool's actors and injects faults at their syscalls (`UX-1510`, `UX-1640`): GNU make 4.3's pipe and
4.4's `fifo:` auth, ninja and cargo as clients (`UX-1480`..`UX-1482`), and a minted pool's books under every fault
(`UX-1857`). `bga jobserver doctor` checks what the wrapper will check (`UX-1516`), and `bga doctor PROJECT --jobserver`
is a pilot's preflight for the project it will build (`UX-1930`). Plane 2 reports token hold times per tool and element
(`UX-1514`) and the controller's decisions (`UX-1515`). recc's hit rate and preprocess overhead are read per element
(`UX-1808`), and a ThinLTO link's backends take their width from the pool through DTLTO where lld can (`UX-1651`,
`UX-1652`, `UX-1654`). The analysis stops calling an element starved by its siblings compute-bound (`UX-1397`),
proposes the edge whose removal prunes the chain (`UX-1401`), says what 8, 16 and 32 cores would buy an element that
saturates its host (`UX-1572`), and ranks an expensive element's upstream exposure (`UX-1578`); `compare` says what
changed in the graph and what the host did (`UX-1400`).

**The jobserver is pilot-ready and off by default.** No savings figure ships with it: the only readings are one arm64
CI host's on synthetic graphs, and the figure for an x86 host and a real project waits on the CodSpeed x64 reading and
the pilot. Until the capture's signals have one owner (`UX-1931`, `UX-1825`), run a capture under `tmux` or `nohup`: a
hangup during teardown loses the run.

**Contract delta:** `plane2/v4` - `plane2.json` publishes `jobserver_shares`,
`jobserver_admission_wait_by_element` and `jobserver_pool_series` where it carried the raw
`jobserver_ledger` (`UX-1524`), and adds `jobserver_waits`, each element's client waits on the pool and,
apart, its relays' refill latency (not a client's wait), and `jobserver_pool.token_seconds.proxy_empty_s`
(`UX-1517`); `plane2/v3` is read, never written. A bumped contract makes the row `breaking`. **Commands:** `jobserver` (`bga jobserver doctor`, `UX-1516`).

**Upgrade note:** a `plane2.log` START or END line carries `argv=whole|cut|unread` before `cmd=`, its argv
framed: words joined by one space, a byte that is whitespace, a control or `\` written `\xHH` (`UX-1554`);
a START carries `jsauth=`, the jobserver auth it inherited (`UX-1542`). An older `bga` stops at the unknown
key and reads such a line's `cmd` as empty; this one reads a capture without `argv=` as before, its escape
rows saying `argv: unframed`.

**Carried findings.** Review 48 (closed-row marker 1545) filed `UX-1939`..`UX-1941`; walk seed 8 filed four that ship
open: the capacity Note says max-jobs and cores are missing beside a run-context that records both (`UX-1998`), a
Plane 2 report that shares no element with the run is joined without a word and `correlate` counts it joined
(`UX-1999`), the page offers a Perfetto hand-off with no timeline behind it (`UX-2000`), and `bga jobserver doctor`
calls make 4.3's pipe pair a FIFO (`UX-2001`). Walk seed 7's `UX-1376` closed in this window.

```text state
digest: e2ed60915db6
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 plane2/v4 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show jobserver junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
```

### What landed

<!-- generated: UX-252 1333→1567 -->
234 scenarios closed (closed-row markers 1333 → 1567).

**contracts**

- [UX-2004](docs/backlog/scenarios/UX-2004-cut-release-0-7-0-breaking.md) — [cut release 0.7.0, breaking](docs/backlog/scenarios/UX-2004-cut-release-0-7-0-breaking.md)

**cli**

- [UX-1516](docs/backlog/scenarios/UX-1516-there-is-no-jobserver-doctor.md) — [there is no `bga jobserver doctor` that checks what the wrapper will check](docs/backlog/scenarios/UX-1516-there-is-no-jobserver-doctor.md)
- [UX-1376](docs/backlog/scenarios/UX-1376-correlate-without-plane-2-answers-in-its-format.md) — [`correlate` on a run with no Plane 2 answers in the format it was asked for](docs/backlog/scenarios/UX-1376-correlate-without-plane-2-answers-in-its-format.md)

**analysis**

- [UX-1398](docs/backlog/scenarios/UX-1398-an-edge-what-if-says-whether-it-removes-work-or-moves-it.md) — [an edge what-if says whether it removes work or only moves it alongside](docs/backlog/scenarios/UX-1398-an-edge-what-if-says-whether-it-removes-work-or-moves-it.md)
- [UX-1400](docs/backlog/scenarios/UX-1400-compare-says-what-changed-in-the-graph-and-what-the-host-did.md) — [`compare` says what changed in the graph and what the host did](docs/backlog/scenarios/UX-1400-compare-says-what-changed-in-the-graph-and-what-the-host-did.md)
- [UX-1401](docs/backlog/scenarios/UX-1401-analyze-proposes-the-edge-whose-removal-prunes-the-chain.md) — [`analyze` proposes the edge whose removal prunes the chain](docs/backlog/scenarios/UX-1401-analyze-proposes-the-edge-whose-removal-prunes-the-chain.md)
- [UX-1402](docs/backlog/scenarios/UX-1402-a-serial-stretch-is-judged-by-its-minutes-on-the-chain.md) — [a serial stretch is judged by its minutes on the chain as well as its share](docs/backlog/scenarios/UX-1402-a-serial-stretch-is-judged-by-its-minutes-on-the-chain.md)
- [UX-1403](docs/backlog/scenarios/UX-1403-one-run-s-report-does-not-contradict-itself.md) — [one run's report does not contradict itself](docs/backlog/scenarios/UX-1403-one-run-s-report-does-not-contradict-itself.md)
- [UX-1397](docs/backlog/scenarios/UX-1397-an-element-starved-by-its-siblings-is-not-called-compute-bound.md) — [an element starved by its siblings is not called compute-bound](docs/backlog/scenarios/UX-1397-an-element-starved-by-its-siblings-is-not-called-compute-bound.md)
- [UX-1514](docs/backlog/scenarios/UX-1514-the-report-has-no-token-hold-times.md) — [the report has no token hold times per tool and element](docs/backlog/scenarios/UX-1514-the-report-has-no-token-hold-times.md)
- [UX-1515](docs/backlog/scenarios/UX-1515-the-controller-decisions-are-not-summarized.md) — [the controller's decisions are not summarized, so an oscillating pool reads as a working one](docs/backlog/scenarios/UX-1515-the-controller-decisions-are-not-summarized.md)
- [UX-1571](docs/backlog/scenarios/UX-1571-the-starved-reference-is-taken-from-full-width-windows-too.md) — [the starved reference is taken from an element's full-width windows, not only from windows the host left a core idle in](docs/backlog/scenarios/UX-1571-the-starved-reference-is-taken-from-full-width-windows-too.md)
- [UX-1572](docs/backlog/scenarios/UX-1572-a-host-saturating-element-is-projected-onto-bigger-hosts.md) — [an element that saturates its host says what 8, 16 and 32 cores would buy it](docs/backlog/scenarios/UX-1572-a-host-saturating-element-is-projected-onto-bigger-hosts.md)
- [UX-1573](docs/backlog/scenarios/UX-1573-an-elements-compile-cpu-is-split-by-source-subtree.md) — [an element's compiler CPU is split by source subtree beside the split-candidate line](docs/backlog/scenarios/UX-1573-an-elements-compile-cpu-is-split-by-source-subtree.md)
- [UX-1574](docs/backlog/scenarios/UX-1574-the-edge-what-if-does-not-propose-an-edge-plane-2-saw-read.md) — [the pruning-edge proposal does not ask whether a consumer needs an edge Plane 2 saw it read](docs/backlog/scenarios/UX-1574-the-edge-what-if-does-not-propose-an-edge-plane-2-saw-read.md)
- [UX-1575](docs/backlog/scenarios/UX-1575-a-small-rebuild-set-does-not-read-as-a-mesh.md) — [a two-element incremental rebuild does not read as a mesh of near-equal chains](docs/backlog/scenarios/UX-1575-a-small-rebuild-set-does-not-read-as-a-mesh.md)
- [UX-1576](docs/backlog/scenarios/UX-1576-the-memory-answer-covers-jobs-inside-an-element.md) — [the memory answer counts the jobs inside an element and says why an envelope is missing](docs/backlog/scenarios/UX-1576-the-memory-answer-covers-jobs-inside-an-element.md)
- [UX-1577](docs/backlog/scenarios/UX-1577-the-j1-cause-is-tied-to-the-invocation-that-owns-the-stretch.md) — [the serial stretch's -j1 cause names the invocation that owns the stretch, not any -j1 in the element](docs/backlog/scenarios/UX-1577-the-j1-cause-is-tied-to-the-invocation-that-owns-the-stretch.md)
- [UX-1578](docs/backlog/scenarios/UX-1578-an-expensive-elements-upstream-exposure-is-ranked.md) — [an expensive element's upstream exposure is ranked, cost times the building elements that can trigger it](docs/backlog/scenarios/UX-1578-an-expensive-elements-upstream-exposure-is-ranked.md)
- [UX-1579](docs/backlog/scenarios/UX-1579-compares-verdict-across-host-classes-is-against-the-median-ratio.md) — [compare's verdict across host classes is the total against the median element ratio](docs/backlog/scenarios/UX-1579-compares-verdict-across-host-classes-is-against-the-median-ratio.md)
- [UX-1580](docs/backlog/scenarios/UX-1580-the-resource-wait-hint-agrees-with-the-builders-line.md) — [the resource-wait hint does not ask for more builders when the Builders line proposes fewer](docs/backlog/scenarios/UX-1580-the-resource-wait-hint-agrees-with-the-builders-line.md)
- [UX-1689](docs/backlog/scenarios/UX-1689-a-host-adjusted-verdict-is-explained-against-the-median-prediction.md) — [a host-adjusted verdict is explained against the median prediction, not the raw deltas](docs/backlog/scenarios/UX-1689-a-host-adjusted-verdict-is-explained-against-the-median-prediction.md)

**capture**

- [UX-1430](docs/backlog/scenarios/UX-1430-the-raw-log-gzip-waits-for-the-report.md) — [the raw log's gzip waits for the Plane 2 report, and the report for nothing](docs/backlog/scenarios/UX-1430-the-raw-log-gzip-waits-for-the-report.md)
- [UX-1431](docs/backlog/scenarios/UX-1431-the-report-calls-basename-twelve-million-times.md) — [the Plane 2 report calls `os.path.basename` twelve million times on a 1M-process log](docs/backlog/scenarios/UX-1431-the-report-calls-basename-twelve-million-times.md)
- [UX-1433](docs/backlog/scenarios/UX-1433-the-artifact-contents-read-pays-a-project-load-per-200-elements.md) — [the artifact contents read pays a project load per 200 elements, and per element after one bad name](docs/backlog/scenarios/UX-1433-the-artifact-contents-read-pays-a-project-load-per-200-elements.md)
- [UX-1434](docs/backlog/scenarios/UX-1434-the-raw-log-is-copied-out-of-the-scratch-whole.md) — [the raw log is copied out of the capture scratch whole, in no timed phase](docs/backlog/scenarios/UX-1434-the-raw-log-is-copied-out-of-the-scratch-whole.md)
- [UX-1404](docs/backlog/scenarios/UX-1404-the-real-project-capture-takes-its-cuts-as-an-input.md) — [the real-project capture takes its cuts as an input, so a second target can be captured](docs/backlog/scenarios/UX-1404-the-real-project-capture-takes-its-cuts-as-an-input.md)
- [UX-1399](docs/backlog/scenarios/UX-1399-plane-2-attributes-elements-that-build-at-the-same-time.md) — [Plane 2 attributes elements that build at the same time](docs/backlog/scenarios/UX-1399-plane-2-attributes-elements-that-build-at-the-same-time.md)
- [UX-1450](docs/backlog/scenarios/UX-1450-a-signalled-wrapper-returns-its-tokens-twice.md) — [a wrapper hit by SIGTERM, SIGINT or SIGHUP returns its tokens twice and exits 0](docs/backlog/scenarios/UX-1450-a-signalled-wrapper-returns-its-tokens-twice.md)
- [UX-1452](docs/backlog/scenarios/UX-1452-a-wrapper-trusts-the-fd-numbers-in-its-auth.md) — [a token-holding wrapper trusts the fd numbers in its auth, so a closed fd fails the build and a reused one is overwritten](docs/backlog/scenarios/UX-1452-a-wrapper-trusts-the-fd-numbers-in-its-auth.md)
- [UX-1453](docs/backlog/scenarios/UX-1453-a-pool-wider-than-its-pipe-hangs-the-capture.md) — [a jobserver wider than its FIFO's buffer hangs the capture before the build starts](docs/backlog/scenarios/UX-1453-a-pool-wider-than-its-pipe-hangs-the-capture.md)
- [UX-1455](docs/backlog/scenarios/UX-1455-a-sandbox-exit-leak-row-stops-the-broker.md) — [the broker's own sandbox-exit leak row stops the broker on its next tick](docs/backlog/scenarios/UX-1455-a-sandbox-exit-leak-row-stops-the-broker.md)
- [UX-1454](docs/backlog/scenarios/UX-1454-nothing-checks-that-the-pool-conserves-its-tokens.md) — [nothing checks that the pool conserves its tokens, so a client returning more than it took grows the pool for the rest of the run](docs/backlog/scenarios/UX-1454-nothing-checks-that-the-pool-conserves-its-tokens.md)
- [UX-1451](docs/backlog/scenarios/UX-1451-the-leak-audit-reads-a-namespaced-pid-against-the-host.md) — [the leak audit judges a wrapper's namespaced pid against the host's process table, so it refills a live holder](docs/backlog/scenarios/UX-1451-the-leak-audit-reads-a-namespaced-pid-against-the-host.md)
- [UX-1432](docs/backlog/scenarios/UX-1432-the-plane2-report-parses-on-one-core-after-the-build.md) — [the Plane 2 report parses the whole raw log on one core, and only after the build](docs/backlog/scenarios/UX-1432-the-plane2-report-parses-on-one-core-after-the-build.md)
- [UX-1436](docs/backlog/scenarios/UX-1436-the-snapshot-walks-the-merged-records-twice-on-one-core.md) — [the snapshot walks the merged records twice and joins them on one core](docs/backlog/scenarios/UX-1436-the-snapshot-walks-the-merged-records-twice-on-one-core.md)
- [UX-1439](docs/backlog/scenarios/UX-1439-the-fold-runs-on-the-parents-one-core.md) — [the fold runs on the parent's one core, because its sums depend on order](docs/backlog/scenarios/UX-1439-the-fold-runs-on-the-parents-one-core.md)
- [UX-1440](docs/backlog/scenarios/UX-1440-the-jobserver-readers-restream-the-log-after-the-report.md) — [the jobserver's two readers re-stream and re-pair the whole log, serially, after the report](docs/backlog/scenarios/UX-1440-the-jobserver-readers-restream-the-log-after-the-report.md)
- [UX-1457](docs/backlog/scenarios/UX-1457-a-short-token-write-loses-tokens-uncounted.md) — [a short token write loses tokens the pool still counts](docs/backlog/scenarios/UX-1457-a-short-token-write-loses-tokens-uncounted.md)
- [UX-1458](docs/backlog/scenarios/UX-1458-one-failing-tick-kills-a-jobserver-thread.md) — [one failing tick kills a jobserver thread for the rest of the capture](docs/backlog/scenarios/UX-1458-one-failing-tick-kills-a-jobserver-thread.md)
- [UX-1459](docs/backlog/scenarios/UX-1459-the-leak-audit-rereads-the-whole-ledger-every-tick.md) — [the leak audit re-reads the whole ledger every tick](docs/backlog/scenarios/UX-1459-the-leak-audit-rereads-the-whole-ledger-every-tick.md)
- [UX-1464](docs/backlog/scenarios/UX-1464-the-proxy-fifos-run-into-the-open-file-limit-at-500-elements.md) — [the proxy FIFOs run into the open-file limit at about 500 elements, mid-creation](docs/backlog/scenarios/UX-1464-the-proxy-fifos-run-into-the-open-file-limit-at-500-elements.md)
- [UX-1465](docs/backlog/scenarios/UX-1465-a-width-the-pool-cannot-honour-is-run-instead-of-refused.md) — [`--jobserver 0` and `-1` are run, and a bad `BST_TRACE_WRAPPER_CAP` makes a wrapper hold nothing](docs/backlog/scenarios/UX-1465-a-width-the-pool-cannot-honour-is-run-instead-of-refused.md)
- [UX-1466](docs/backlog/scenarios/UX-1466-the-jobserver-package-imports-the-shim-so-it-cannot-stand-alone.md) — [`tools/jobserver/pool.py` imports a name from the bwrap shim, so the package cannot be lifted out alone](docs/backlog/scenarios/UX-1466-the-jobserver-package-imports-the-shim-so-it-cannot-stand-alone.md)
- [UX-1462](docs/backlog/scenarios/UX-1462-the-report-never-says-whether-the-pool-balanced-its-books.md) — [the report never says whether the pool balanced its books, so a minted or lost token reaches it as nothing](docs/backlog/scenarios/UX-1462-the-report-never-says-whether-the-pool-balanced-its-books.md)
- [UX-1463](docs/backlog/scenarios/UX-1463-idle-and-starved-are-read-from-the-pools-counter-not-the-vault.md) — [idle and starved are read from the controller's pool counter, so tokens out with clients read as idle](docs/backlog/scenarios/UX-1463-idle-and-starved-are-read-from-the-pools-counter-not-the-vault.md)
- [UX-1460](docs/backlog/scenarios/UX-1460-a-wrapper-killed-mid-acquire-loses-its-tokens.md) — [a wrapper killed between its read and its trap loses the tokens it took](docs/backlog/scenarios/UX-1460-a-wrapper-killed-mid-acquire-loses-its-tokens.md)
- [UX-1461](docs/backlog/scenarios/UX-1461-a-wrapper-returns-the-bytes-it-read.md) — [a wrapper returns a literal `+` per token, strips a trailing newline, and ignores `--jobserver-fds`](docs/backlog/scenarios/UX-1461-a-wrapper-returns-the-bytes-it-read.md)
- [UX-1485](docs/backlog/scenarios/UX-1485-a-token-costs-a-bounded-number-of-operations.md) — [a token costs a bounded number of operations](docs/backlog/scenarios/UX-1485-a-token-costs-a-bounded-number-of-operations.md)
- [UX-1487](docs/backlog/scenarios/UX-1487-make-j1-leaves-a-wrapped-lld-unpinned.md) — [make -j1 leaves a wrapped lld unpinned](docs/backlog/scenarios/UX-1487-make-j1-leaves-a-wrapped-lld-unpinned.md)
- [UX-1511](docs/backlog/scenarios/UX-1511-the-pool-lifecycle-and-fd-teardown-live-in-the-tracer.md) — [the pool's start, stop and fd teardown live in the tracer, outside the jobserver package](docs/backlog/scenarios/UX-1511-the-pool-lifecycle-and-fd-teardown-live-in-the-tracer.md)
- [UX-1521](docs/backlog/scenarios/UX-1521-the-prebuilt-hook-needs-glibc-2-34.md) — [the prebuilt hook needs glibc 2.34, so a portable bundle cannot carry it](docs/backlog/scenarios/UX-1521-the-prebuilt-hook-needs-glibc-2-34.md)
- [UX-1526](docs/backlog/scenarios/UX-1526-an-interrupt-during-pool-teardown-leaves-workers-running.md) — [an interrupt during pool teardown leaves the controller and broker running](docs/backlog/scenarios/UX-1526-an-interrupt-during-pool-teardown-leaves-workers-running.md)
- [UX-1527](docs/backlog/scenarios/UX-1527-a-timed-out-admission-shim-strands-a-token-in-its-proxy.md) — [a timed-out admission shim strands a token in an unread admission proxy](docs/backlog/scenarios/UX-1527-a-timed-out-admission-shim-strands-a-token-in-its-proxy.md)
- [UX-1528](docs/backlog/scenarios/UX-1528-a-failed-ledger-read-is-treated-as-current.md) — [a failed ledger read is treated as current, so a holder is refunded twice or not at all](docs/backlog/scenarios/UX-1528-a-failed-ledger-read-is-treated-as-current.md)
- [UX-1531](docs/backlog/scenarios/UX-1531-a-torn-decision-row-is-counted-as-read.md) — [a half-written last decision row is counted as read, so that element never runs](docs/backlog/scenarios/UX-1531-a-torn-decision-row-is-counted-as-read.md)
- [UX-1532](docs/backlog/scenarios/UX-1532-a-reused-host-pid-erases-a-dead-holders-tokens.md) — [a reused host pid's `acquire` erases a dead holder's tokens from the books](docs/backlog/scenarios/UX-1532-a-reused-host-pid-erases-a-dead-holders-tokens.md)
- [UX-1512](docs/backlog/scenarios/UX-1512-the-wrappers-acquire-and-release-in-shell-and-a-signal-splits-them.md) — [the wrappers acquire and release in shell, so a signal or a timeout can split the read from its ledger row](docs/backlog/scenarios/UX-1512-the-wrappers-acquire-and-release-in-shell-and-a-signal-splits-them.md)
- [UX-1524](docs/backlog/scenarios/UX-1524-no-test-runs-the-pool-for-hours.md) — [no test runs the pool for hours or past 200,000 ledger rows](docs/backlog/scenarios/UX-1524-no-test-runs-the-pool-for-hours.md)
- [UX-1529](docs/backlog/scenarios/UX-1529-a-sandbox-that-exits-inside-one-poll-is-granted-after-its-exit.md) — [a sandbox that starts and exits inside one broker poll is granted the vault after its exit](docs/backlog/scenarios/UX-1529-a-sandbox-that-exits-inside-one-poll-is-granted-after-its-exit.md)
- [UX-1530](docs/backlog/scenarios/UX-1530-an-elements-second-sandbox-is-never-drained.md) — [an element's second sandbox is never drained, because `_exit_once` accepts one `.done` per element](docs/backlog/scenarios/UX-1530-an-elements-second-sandbox-is-never-drained.md)
- [UX-1523](docs/backlog/scenarios/UX-1523-pid-namespaces-are-tested-through-unshare-not-bwrap.md) — [pid namespaces are tested through `unshare`, never through a real bwrap and buildbox sandbox](docs/backlog/scenarios/UX-1523-pid-namespaces-are-tested-through-unshare-not-bwrap.md)
- [UX-1542](docs/backlog/scenarios/UX-1542-a-make-with-its-own-j-leaves-the-pool-and-no-report-says-so.md) — [a make with its own -j leaves the pool and no report says so](docs/backlog/scenarios/UX-1542-a-make-with-its-own-j-leaves-the-pool-and-no-report-says-so.md)
- [UX-1543](docs/backlog/scenarios/UX-1543-a-make-s-own-j-becomes-a-ceiling-inside-the-pool.md) — [a make's own -j becomes a ceiling inside the pool](docs/backlog/scenarios/UX-1543-a-make-s-own-j-becomes-a-ceiling-inside-the-pool.md)
- [UX-1522](docs/backlog/scenarios/UX-1522-four-jobserver-clients-have-no-guard.md) — [clang's LLVM 22 jobserver, meson/samurai, `cmake --build` and the aarch64 client pins have no guard](docs/backlog/scenarios/UX-1522-four-jobserver-clients-have-no-guard.md)
- [UX-1517](docs/backlog/scenarios/UX-1517-demand-and-grant-latency-are-not-observed.md) — [demand and grant latency are not observed, so starvation cannot be told from an idle pool](docs/backlog/scenarios/UX-1517-demand-and-grant-latency-are-not-observed.md)
- [UX-1519](docs/backlog/scenarios/UX-1519-the-jobserver-boundary-is-an-import-boundary-only.md) — [the jobserver is an import boundary only, with its client outside it and one 1,680-line module inside](docs/backlog/scenarios/UX-1519-the-jobserver-boundary-is-an-import-boundary-only.md)
- [UX-1554](docs/backlog/scenarios/UX-1554-the-escape-classifier-reads-argv-from-a-space-joined-4096-byte-line-so-a-relayed-make-reads-as-an-escape.md) — [the escape classifier reads argv from a space-joined 4096-byte line, so a relayed make reads as an escape](docs/backlog/scenarios/UX-1554-the-escape-classifier-reads-argv-from-a-space-joined-4096-byte-line-so-a-relayed-make-reads-as-an-escape.md)
- [UX-1537](docs/backlog/scenarios/UX-1537-an-interrupt-escaping-the-tracers-pool-stop-skips-the-copy-out-and-the-pool-status-so-the-books-close-in-a-deleted-file.md) — [an interrupt escaping the tracer's pool stop skips the copy-out and the pool status, so the books close in a deleted file](docs/backlog/scenarios/UX-1537-an-interrupt-escaping-the-tracers-pool-stop-skips-the-copy-out-and-the-pool-status-so-the-books-close-in-a-deleted-file.md)
- [UX-1535](docs/backlog/scenarios/UX-1535-a-second-interrupt-during-pool-teardown-leaks-a-worker-or-its-fds.md) — [a second interrupt during pool teardown leaks a worker or its fds](docs/backlog/scenarios/UX-1535-a-second-interrupt-during-pool-teardown-leaks-a-worker-or-its-fds.md)
- [UX-1558](docs/backlog/scenarios/UX-1558-a-sigint-inside-broker-stop-leaves-the-books-with-no-verdict-and-a-reason-naming-a-row-that-never-comes.md) — [a SIGINT inside Broker.stop leaves the books with no verdict and a reason naming a row that never comes](docs/backlog/scenarios/UX-1558-a-sigint-inside-broker-stop-leaves-the-books-with-no-verdict-and-a-reason-naming-a-row-that-never-comes.md)
- [UX-1564](docs/backlog/scenarios/UX-1564-a-trace-record-can-claim-argv-whole-over-a-missing-command.md) — [a trace record can claim argv=whole over a missing command](docs/backlog/scenarios/UX-1564-a-trace-record-can-claim-argv-whole-over-a-missing-command.md)
- [UX-1550](docs/backlog/scenarios/UX-1550-the-hook-writes-a-process-s-opens-only-at-exit-so-opens-made-before-an-exec-are-lost.md) — [the hook writes a process's opens only at exit, so opens made before an exec are lost](docs/backlog/scenarios/UX-1550-the-hook-writes-a-process-s-opens-only-at-exit-so-opens-made-before-an-exec-are-lost.md)
- [UX-1557](docs/backlog/scenarios/UX-1557-the-relay-prints-st-ino-as-unsigned-long-so-a-64-bit-inode-is-cut-on-32-bit-targets.md) — [the relay prints st_ino as unsigned long, so a 64-bit inode is cut on 32-bit targets](docs/backlog/scenarios/UX-1557-the-relay-prints-st-ino-as-unsigned-long-so-a-64-bit-inode-is-cut-on-32-bit-targets.md)
- [UX-1525](docs/backlog/scenarios/UX-1525-the-prebuilt-hook-has-no-musl-build.md) — [the prebuilt hook has no musl build, so an Alpine or musl host cannot load it](docs/backlog/scenarios/UX-1525-the-prebuilt-hook-has-no-musl-build.md)
- [UX-1562](docs/backlog/scenarios/UX-1562-bga-make-scan-is-quadratic-in-a-word-s-length-and-in-the-argument-count.md) — [bga_make_scan is quadratic in a word's length and in the argument count](docs/backlog/scenarios/UX-1562-bga-make-scan-is-quadratic-in-a-word-s-length-and-in-the-argument-count.md)
- [UX-1559](docs/backlog/scenarios/UX-1559-a-j-width-with-leading-whitespace-is-read-by-make-but-neither-relayed-by-the-wrapper-nor-read-by-jobs-word.md) — [a -j width with leading whitespace is read by make but neither relayed by the wrapper nor read by jobs_word](docs/backlog/scenarios/UX-1559-a-j-width-with-leading-whitespace-is-read-by-make-but-neither-relayed-by-the-wrapper-nor-read-by-jobs-word.md)
- [UX-1563](docs/backlog/scenarios/UX-1563-the-wrapper-and-jobs-word-disagree-with-make-on-negative-abbreviated-and-empty-j-spellings.md) — [the wrapper and jobs_word disagree with make on negative, abbreviated and empty -j spellings](docs/backlog/scenarios/UX-1563-the-wrapper-and-jobs-word-disagree-with-make-on-negative-abbreviated-and-empty-j-spellings.md)
- [UX-1560](docs/backlog/scenarios/UX-1560-the-serial-fallback-drops-the-pool-s-auth-so-a-nested-make-mints-its-own-pool.md) — [the serial fallback drops the pool's auth, so a nested make mints its own pool](docs/backlog/scenarios/UX-1560-the-serial-fallback-drops-the-pool-s-auth-so-a-nested-make-mints-its-own-pool.md)
- [UX-1551](docs/backlog/scenarios/UX-1551-the-ninja-auth-append-in-common-sh-pushes-makeflags-past-the-exec-limit-so-wrapped-ninja-exits-126-where-bare-ninja-runs.md) — [the ninja auth append in common.sh pushes MAKEFLAGS past the exec limit, so wrapped ninja exits 126](docs/backlog/scenarios/UX-1551-the-ninja-auth-append-in-common-sh-pushes-makeflags-past-the-exec-limit-so-wrapped-ninja-exits-126-where-bare-ninja-runs.md)
- [UX-1538](docs/backlog/scenarios/UX-1538-the-captures-no-plane-2-diagnosis-says-the-shim-was-never-reached-when-a-static-sysroot-ran-it.md) — [the capture's no-plane-2 diagnosis says the shim was never reached when a static sysroot ran it](docs/backlog/scenarios/UX-1538-the-captures-no-plane-2-diagnosis-says-the-shim-was-never-reached-when-a-static-sysroot-ran-it.md)
- [UX-1566](docs/backlog/scenarios/UX-1566-the-pool-escape-saving-bound-is-read-off-average-utilisation.md) — [the pool-escape saving bound is read off average utilisation](docs/backlog/scenarios/UX-1566-the-pool-escape-saving-bound-is-read-off-average-utilisation.md)
- [UX-1561](docs/backlog/scenarios/UX-1561-is-relay-grants-a-cut-wrapper-but-not-an-unread-one-so-a-nested-relay-s-make-reads-as-an-escape.md) — [is_relay grants a cut wrapper but not an unread one, so a nested relay's make reads as an escape](docs/backlog/scenarios/UX-1561-is-relay-grants-a-cut-wrapper-but-not-an-unread-one-so-a-nested-relay-s-make-reads-as-an-escape.md)
- [UX-1556](docs/backlog/scenarios/UX-1556-width-used-misses-a-ninja-not-named-ninja-and-work-beside-a-background-sub-make.md) — [width_used misses a ninja not named ninja and work beside a background sub-make](docs/backlog/scenarios/UX-1556-width-used-misses-a-ninja-not-named-ninja-and-work-beside-a-background-sub-make.md)
- [UX-1549](docs/backlog/scenarios/UX-1549-samurai-under-meson-has-no-jobserver-client-and-its-children-inherit-the-root-auth.md) — [samurai under meson has no jobserver client, and its children inherit the root auth](docs/backlog/scenarios/UX-1549-samurai-under-meson-has-no-jobserver-client-and-its-children-inherit-the-root-auth.md)
- [UX-1565](docs/backlog/scenarios/UX-1565-the-escape-reader-holds-every-finished-process-until-the-log-ends.md) — [the escape reader holds every finished process until the log ends](docs/backlog/scenarios/UX-1565-the-escape-reader-holds-every-finished-process-until-the-log-ends.md)
- [UX-1536](docs/backlog/scenarios/UX-1536-a-shell-row-glued-behind-a-torn-helper-row-is-lost-and-the-ledger-counts-no-malformed-line.md) — [a shell row glued behind a torn helper row is lost, and the ledger counts no malformed line](docs/backlog/scenarios/UX-1536-a-shell-row-glued-behind-a-torn-helper-row-is-lost-and-the-ledger-counts-no-malformed-line.md)
- [UX-1541](docs/backlog/scenarios/UX-1541-the-holder-tail-is-quadratic-on-a-newline-free-run.md) — [the holder tail is quadratic on a newline-free run](docs/backlog/scenarios/UX-1541-the-holder-tail-is-quadratic-on-a-newline-free-run.md)
- [UX-1545](docs/backlog/scenarios/UX-1545-the-pool-does-not-notice-a-truncated-decisions-file-so-the-broker-skips-rows-written-after-a-truncate.md) — [the pool does not notice a truncated decisions file, so the broker skips rows written after a truncate](docs/backlog/scenarios/UX-1545-the-pool-does-not-notice-a-truncated-decisions-file-so-the-broker-skips-rows-written-after-a-truncate.md)
- [UX-1546](docs/backlog/scenarios/UX-1546-the-tracers-plane-2-readers-decode-with-replace-so-a-raw-byte-element-name-shows-as-two-keys.md) — [the tracer's Plane 2 readers decode with replace, so a raw-byte element name shows as two keys](docs/backlog/scenarios/UX-1546-the-tracers-plane-2-readers-decode-with-replace-so-a-raw-byte-element-name-shows-as-two-keys.md)
- [UX-1553](docs/backlog/scenarios/UX-1553-a-relay-s-hold-stats-read-one-token-per-row-while-it-holds-n-1.md) — [a relay's hold stats read one token per row while it holds N-1](docs/backlog/scenarios/UX-1553-a-relay-s-hold-stats-read-one-token-per-row-while-it-holds-n-1.md)
- [UX-1555](docs/backlog/scenarios/UX-1555-a-ledger-appended-or-rotated-between-the-two-passes-changes-the-hold-pairing.md) — [a ledger appended or rotated between the two passes changes the hold pairing](docs/backlog/scenarios/UX-1555-a-ledger-appended-or-rotated-between-the-two-passes-changes-the-hold-pairing.md)
- [UX-1641](docs/backlog/scenarios/UX-1641-a-report-pass-that-cannot-open-the-ledger-reads-every-completed-holds-peak-as-0.md) — [a report pass that cannot open the ledger reads every completed hold's peak as 0](docs/backlog/scenarios/UX-1641-a-report-pass-that-cannot-open-the-ledger-reads-every-completed-holds-peak-as-0.md)
- [UX-1642](docs/backlog/scenarios/UX-1642-a-ledger-truncated-or-rotated-under-the-audit-drops-a-dead-holder-from-the-final-row.md) — [a ledger truncated or rotated under the audit drops a dead holder from the final row](docs/backlog/scenarios/UX-1642-a-ledger-truncated-or-rotated-under-the-audit-drops-a-dead-holder-from-the-final-row.md)
- [UX-1645](docs/backlog/scenarios/UX-1645-the-admission-brokers-requests-jsonl-reader-does-not-notice-a-truncate-so-a-request-written-after-it-is-never-granted.md) — [the admission broker's requests.jsonl reader does not notice a truncate, so a request written after it is never granted](docs/backlog/scenarios/UX-1645-the-admission-brokers-requests-jsonl-reader-does-not-notice-a-truncate-so-a-request-written-after-it-is-never-granted.md)
- [UX-1646](docs/backlog/scenarios/UX-1646-holdertail-checks-the-files-identity-then-reads-so-a-truncate-and-regrow-between-the-two-loses-an-acquire.md) — [_HolderTail checks the file's identity, then reads, so a truncate and regrow between the two loses an acquire](docs/backlog/scenarios/UX-1646-holdertail-checks-the-files-identity-then-reads-so-a-truncate-and-regrow-between-the-two-loses-an-acquire.md)
- [UX-1533](docs/backlog/scenarios/UX-1533-a-host-pid-reused-while-the-audit-refunds-it-loses-the-new-holder.md) — [a host pid reused while the audit refunds it loses the new holder's tokens](docs/backlog/scenarios/UX-1533-a-host-pid-reused-while-the-audit-refunds-it-loses-the-new-holder.md)
- [UX-1534](docs/backlog/scenarios/UX-1534-a-sandbox-key-reused-whole-loses-a-dead-holders-tokens.md) — [a vault-bound sandbox's holder key reused whole loses the dead holder's tokens](docs/backlog/scenarios/UX-1534-a-sandbox-key-reused-whole-loses-a-dead-holders-tokens.md)
- [UX-1552](docs/backlog/scenarios/UX-1552-a-reused-pid-in-one-sandbox-reads-closed-in-the-holder-tail-and-open-in-the-holds-summary.md) — [a reused pid in one sandbox reads closed in the holder tail and open in the holds summary](docs/backlog/scenarios/UX-1552-a-reused-pid-in-one-sandbox-reads-closed-in-the-holder-tail-and-open-in-the-holds-summary.md)
- [UX-1547](docs/backlog/scenarios/UX-1547-a-live-holder-whose-euid-differs-from-the-pool-s-is-refunded-while-alive.md) — [a live holder whose euid differs from the pool's is refunded while alive](docs/backlog/scenarios/UX-1547-a-live-holder-whose-euid-differs-from-the-pool-s-is-refunded-while-alive.md)
- [UX-1544](docs/backlog/scenarios/UX-1544-a-dead-host-wrapper-s-c-tokens-are-neither-refunded-nor-named-in-the-brokers-final-row.md) — [a dead host wrapper's c-tokens are neither refunded nor named in the broker's final row](docs/backlog/scenarios/UX-1544-a-dead-host-wrapper-s-c-tokens-are-neither-refunded-nor-named-in-the-brokers-final-row.md)
- [UX-1662](docs/backlog/scenarios/UX-1662-the-dynamic-pool-defaults-to-the-hosts-cpu-count-not-the-cpus-the-job-may-use.md) — [the dynamic pool's capacity defaults to `os.cpu_count()`, so an affinity-confined host gets a pool sized for the whole machine](docs/backlog/scenarios/UX-1662-the-dynamic-pool-defaults-to-the-hosts-cpu-count-not-the-cpus-the-job-may-use.md)
- [UX-1654](docs/backlog/scenarios/UX-1654-plane-2-attributes-a-dtlto-backend-compile-to-its-link.md) — [Plane 2 attributes a DTLTO backend compile to the link that spawned it](docs/backlog/scenarios/UX-1654-plane-2-attributes-a-dtlto-backend-compile-to-its-link.md)
- [UX-1651](docs/backlog/scenarios/UX-1651-a-thinlto-links-backends-take-their-width-from-the-pool.md) — [a ThinLTO link's backends take their width from the pool, one backend per token](docs/backlog/scenarios/UX-1651-a-thinlto-links-backends-take-their-width-from-the-pool.md)
- [UX-1652](docs/backlog/scenarios/UX-1652-the-lld-wrapper-opts-a-thinlto-link-into-dtlto.md) — [the lld wrapper opts a ThinLTO link into DTLTO when lld can and a matching clang is known](docs/backlog/scenarios/UX-1652-the-lld-wrapper-opts-a-thinlto-link-into-dtlto.md)
- [UX-1650](docs/backlog/scenarios/UX-1650-a-sigint-between-two-writes-of-put-tokens-leaves-send-home-books-stale.md) — [a SIGINT between two writes of `_put_tokens` leaves `_send_home`'s books stale](docs/backlog/scenarios/UX-1650-a-sigint-between-two-writes-of-put-tokens-leaves-send-home-books-stale.md)
- [UX-1656](docs/backlog/scenarios/UX-1656-a-truncated-decisions-file-lets-the-broker-refund-a-token-a-live-client-holds.md) — [a truncated decisions file lets the broker refund a token a live client holds](docs/backlog/scenarios/UX-1656-a-truncated-decisions-file-lets-the-broker-refund-a-token-a-live-client-holds.md)
- [UX-1657](docs/backlog/scenarios/UX-1657-a-dead-zero-token-holder-is-never-closed.md) — [a dead zero-token holder is never closed](docs/backlog/scenarios/UX-1657-a-dead-zero-token-holder-is-never-closed.md)
- [UX-1655](docs/backlog/scenarios/UX-1655-a-sigint-storm-on-the-main-thread-stops-the-pool-with-no-broker-verdict-and-no-reason.md) — [a SIGINT storm on the main thread stops the pool with no broker verdict and no reason](docs/backlog/scenarios/UX-1655-a-sigint-storm-on-the-main-thread-stops-the-pool-with-no-broker-verdict-and-no-reason.md)
- [UX-1643](docs/backlog/scenarios/UX-1643-a-holder-whose-acquire-row-is-erased-before-any-tail-reads-it-leaves-a-balanced-false-final-row-with-an-unexplained-shortfall-and-no-reason.md) — [a holder whose acquire row is erased before any tail reads it leaves a balanced:False final row with an unexplained shortfall and no reason](docs/backlog/scenarios/UX-1643-a-holder-whose-acquire-row-is-erased-before-any-tail-reads-it-leaves-a-balanced-false-final-row-with-an-unexplained-shortfall-and-no-reason.md)
- [UX-1600](docs/backlog/scenarios/UX-1600-the-shard-parse-decodes-plane-2-element-names-with-ignore-so-a-capture-s-report-still-splits-a-raw-byte-element-into-two-keys.md) — [the shard parse decodes Plane 2 element names with ignore, so a capture's report still splits a raw-byte element into two keys](docs/backlog/scenarios/UX-1600-the-shard-parse-decodes-plane-2-element-names-with-ignore-so-a-capture-s-report-still-splits-a-raw-byte-element-into-two-keys.md)
- [UX-1632](docs/backlog/scenarios/UX-1632-a-command-line-makeflags-assignment-carries-a-width-the-wrapper-does-not-read.md) — [a command-line MAKEFLAGS assignment carries a width the wrapper does not read](docs/backlog/scenarios/UX-1632-a-command-line-makeflags-assignment-carries-a-width-the-wrapper-does-not-read.md)
- [UX-1631](docs/backlog/scenarios/UX-1631-a-wrapper-sources-common-sh-under-its-tools-argv-and-bash-pays-quadratic-time-for-it.md) — [a wrapper sources _common.sh under its tool's argv, and bash pays quadratic time for it](docs/backlog/scenarios/UX-1631-a-wrapper-sources-common-sh-under-its-tools-argv-and-bash-pays-quadratic-time-for-it.md)
- [UX-1635](docs/backlog/scenarios/UX-1635-the-ninja-auth-append-can-pass-arg-max-on-the-whole-environment.md) — [the ninja auth append can pass ARG_MAX on the whole environment](docs/backlog/scenarios/UX-1635-the-ninja-auth-append-can-pass-arg-max-on-the-whole-environment.md)
- [UX-1581](docs/backlog/scenarios/UX-1581-under-hidepid-a-live-holder-of-another-euid-is-refunded.md) — [under `hidepid=2` a live holder of another euid is refunded](docs/backlog/scenarios/UX-1581-under-hidepid-a-live-holder-of-another-euid-is-refunded.md)
- [UX-1582](docs/backlog/scenarios/UX-1582-a-scan-reads-every-other-euid-entry-twice.md) — [a scan reads every other-euid `/proc` entry twice](docs/backlog/scenarios/UX-1582-a-scan-reads-every-other-euid-entry-twice.md)
- [UX-1720](docs/backlog/scenarios/UX-1720-a-process-whose-name-is-not-utf-8-stops-the-namespace-scan.md) — [a process whose name is not UTF-8 stops the namespace scan](docs/backlog/scenarios/UX-1720-a-process-whose-name-is-not-utf-8-stops-the-namespace-scan.md)
- [UX-1583](docs/backlog/scenarios/UX-1583-a-release-on-a-reused-key-closes-the-newest-hold-in-the-tail-and-the-oldest-in-the-summary.md) — [a `release` on a reused key closes the newest hold in the tail and the oldest in the summary](docs/backlog/scenarios/UX-1583-a-release-on-a-reused-key-closes-the-newest-hold-in-the-tail-and-the-oldest-in-the-summary.md)
- [UX-1584](docs/backlog/scenarios/UX-1584-a-relay-row-costs-every-hold-open-on-its-key-in-both-readers.md) — [a relay row costs every hold open on its key, in both readers](docs/backlog/scenarios/UX-1584-a-relay-row-costs-every-hold-open-on-its-key-in-both-readers.md)
- [UX-1586](docs/backlog/scenarios/UX-1586-a-reused-keys-final-row-books-an-exit-paid-hold-as-outstanding.md) — [a reused key's final row books an exit-paid hold as outstanding](docs/backlog/scenarios/UX-1586-a-reused-keys-final-row-books-an-exit-paid-hold-as-outstanding.md)
- [UX-1664](docs/backlog/scenarios/UX-1664-a-planted-acquires-file-hangs-or-truncates-at-controller-init.md) — [a planted acquires file hangs or truncates at controller init](docs/backlog/scenarios/UX-1664-a-planted-acquires-file-hangs-or-truncates-at-controller-init.md)
- [UX-1667](docs/backlog/scenarios/UX-1667-the-600-deep-recursion-guard-reads-a-cpu-bound-a-slow-runner-multiplies.md) — [the 600-deep recursion guard reads a CPU bound a slow runner multiplies](docs/backlog/scenarios/UX-1667-the-600-deep-recursion-guard-reads-a-cpu-bound-a-slow-runner-multiplies.md)
- [UX-1613](docs/backlog/scenarios/UX-1613-a-fork-child-s-opens-are-folded-into-its-parent-by-max-so-one-side-s-are-lost.md) — [a fork child's opens are folded into its parent by max, so one side's are lost](docs/backlog/scenarios/UX-1613-a-fork-child-s-opens-are-folded-into-its-parent-by-max-so-one-side-s-are-lost.md)
- [UX-1620](docs/backlog/scenarios/UX-1620-a-forked-child-that-exits-writes-end-under-its-parents-pid.md) — [a forked child that exits through exit() writes END under its parent's pid](docs/backlog/scenarios/UX-1620-a-forked-child-that-exits-writes-end-under-its-parents-pid.md)
- [UX-1747](docs/backlog/scenarios/UX-1747-without-kcmp-a-vfork-child-can-read-its-caller-before-it-waits-and-take-its-window.md) — [without kcmp, a vfork child can read its caller before it waits and take its window](docs/backlog/scenarios/UX-1747-without-kcmp-a-vfork-child-can-read-its-caller-before-it-waits-and-take-its-window.md)
- [UX-1780](docs/backlog/scenarios/UX-1780-two-threads-vforking-at-once-split-a-shared-window-without-kcmp.md) — [two threads vforking at once split a shared window without kcmp](docs/backlog/scenarios/UX-1780-two-threads-vforking-at-once-split-a-shared-window-without-kcmp.md)
- [UX-1781](docs/backlog/scenarios/UX-1781-the-sharing-tests-reservation-spends-the-programs-address-space-limit.md) — [the sharing test's reservation spends the program's address-space limit](docs/backlog/scenarios/UX-1781-the-sharing-tests-reservation-spends-the-programs-address-space-limit.md)
- [UX-1782](docs/backlog/scenarios/UX-1782-under-a-tight-address-space-limit-a-vfork-child-takes-a-fork-childs-window.md) — [under a tight address-space limit a vfork child takes a fork child's window](docs/backlog/scenarios/UX-1782-under-a-tight-address-space-limit-a-vfork-child-takes-a-fork-childs-window.md)
- [UX-1783](docs/backlog/scenarios/UX-1783-a-parent-that-shrinks-meanwhile-makes-a-fork-child-read-as-shared.md) — [a parent that shrinks meanwhile makes a fork child read as shared](docs/backlog/scenarios/UX-1783-a-parent-that-shrinks-meanwhile-makes-a-fork-child-read-as-shared.md)
- [UX-1784](docs/backlog/scenarios/UX-1784-a-clone-vm-child-reads-as-not-shared-while-its-parent-maps.md) — [a CLONE_VM child reads as not shared while its parent maps](docs/backlog/scenarios/UX-1784-a-clone-vm-child-reads-as-not-shared-while-its-parent-maps.md)
- [UX-1785](docs/backlog/scenarios/UX-1785-a-signal-during-the-sharing-test-leaks-its-reservation-into-the-program.md) — [a signal during the sharing test leaks its reservation into the program](docs/backlog/scenarios/UX-1785-a-signal-during-the-sharing-test-leaks-its-reservation-into-the-program.md)
- [UX-1788](docs/backlog/scenarios/UX-1788-a-sharing-child-asks-the-kernel-inside-the-hook-and-a-fork-childs-vfork-children-take-its-window.md) — [a sharing child asks the kernel inside the hook, and a fork child's vfork children take its window](docs/backlog/scenarios/UX-1788-a-sharing-child-asks-the-kernel-inside-the-hook-and-a-fork-childs-vfork-children-take-its-window.md)
- [UX-1740](docs/backlog/scenarios/UX-1740-a-process-that-leaves-by-exit-never-writes-its-last-opens-window.md) — [a process that leaves by `_exit` never writes its last opens window](docs/backlog/scenarios/UX-1740-a-process-that-leaves-by-exit-never-writes-its-last-opens-window.md)
- [UX-1787](docs/backlog/scenarios/UX-1787-sharing-processes-race-on-the-windows-counters.md) — [sharing processes race on the window's counters](docs/backlog/scenarios/UX-1787-sharing-processes-race-on-the-windows-counters.md)
- [UX-1668](docs/backlog/scenarios/UX-1668-a-command-line-makeflags-rewrite-copies-the-kept-prefix-once-per-word.md) — [a command-line MAKEFLAGS rewrite copies the kept prefix once per word](docs/backlog/scenarios/UX-1668-a-command-line-makeflags-rewrite-copies-the-kept-prefix-once-per-word.md)
- [UX-1630](docs/backlog/scenarios/UX-1630-bga-json-and-bga-chunk-still-copy-the-rest-once-per-special-character.md) — [bga_json and bga_chunk still copy the rest once per special character](docs/backlog/scenarios/UX-1630-bga-json-and-bga-chunk-still-copy-the-rest-once-per-special-character.md)
- [UX-1666](docs/backlog/scenarios/UX-1666-the-adaptive-borrow-width-test-fails-one-in-six-whole-file-runs.md) — [the adaptive borrow width test fails one in six whole-file runs](docs/backlog/scenarios/UX-1666-the-adaptive-borrow-width-test-fails-one-in-six-whole-file-runs.md)
- [UX-1496](docs/backlog/scenarios/UX-1496-a-sigterm-capture-exits-143-and-snapshot-reads-only-130.md) — [a SIGTERM'd capture exits 143, and `bga snapshot`, the interrupt guide and the exit-code table know only 130](docs/backlog/scenarios/UX-1496-a-sigterm-capture-exits-143-and-snapshot-reads-only-130.md)
- [UX-1688](docs/backlog/scenarios/UX-1688-the-rebuild-set-misses-a-build-dependencys-runtime-closure.md) — [the rebuild set closes over build edges only, so it misses a build dependency's runtime closure](docs/backlog/scenarios/UX-1688-the-rebuild-set-misses-a-build-dependencys-runtime-closure.md)
- [UX-1681](docs/backlog/scenarios/UX-1681-a-capture-keeps-its-raw-trace-long-enough-to-re-derive-an-instrument.md) — [a published capture keeps its raw trace long enough to re-derive a tracer-side instrument](docs/backlog/scenarios/UX-1681-a-capture-keeps-its-raw-trace-long-enough-to-re-derive-an-instrument.md)
- [UX-1771](docs/backlog/scenarios/UX-1771-a-source-path-with-a-space-loses-its-subtree.md) — [a source path with a space loses its subtree, because the subtree fold re-splits the display string](docs/backlog/scenarios/UX-1771-a-source-path-with-a-space-loses-its-subtree.md)
- [UX-1658](docs/backlog/scenarios/UX-1658-a-real-capture-of-a-dtlto-link-gives-the-post-pass-no-chain.md) — [a real capture of a DTLTO link gives the backend post-pass no chain to walk](docs/backlog/scenarios/UX-1658-a-real-capture-of-a-dtlto-link-gives-the-post-pass-no-chain.md)
- [UX-1863](docs/backlog/scenarios/UX-1863-a-hook-only-capture-with-reaped-children-claims-none-killed.md) — [a hook-only capture with reaped children claims "none killed"](docs/backlog/scenarios/UX-1863-a-hook-only-capture-with-reaped-children-claims-none-killed.md)
- [UX-1862](docs/backlog/scenarios/UX-1862-under-fd-auth-a-wrapped-link-runs-on-the-implicit-token.md) — [under the default `fd` auth a wrapped link in a non-`+` recipe runs on the implicit token](docs/backlog/scenarios/UX-1862-under-fd-auth-a-wrapped-link-runs-on-the-implicit-token.md)
- [UX-1799](docs/backlog/scenarios/UX-1799-a-make-before-4-4-the-wrapper-execs-stops-on-a-fifo-auth.md) — [a make before 4.4 the wrapper execs past the relay stops on a `fifo:` auth](docs/backlog/scenarios/UX-1799-a-make-before-4-4-the-wrapper-execs-stops-on-a-fifo-auth.md)
- [UX-1853](docs/backlog/scenarios/UX-1853-an-attached-relay-feeds-a-pool-it-did-not-make.md) — [an attached relay feeds a pool it did not make](docs/backlog/scenarios/UX-1853-an-attached-relay-feeds-a-pool-it-did-not-make.md)
- [UX-1855](docs/backlog/scenarios/UX-1855-a-row-names-a-token-of-the-injected-pool-never-a-copy.md) — [a row names a token of the injected pool, never a copy](docs/backlog/scenarios/UX-1855-a-row-names-a-token-of-the-injected-pool-never-a-copy.md)
- [UX-1854](docs/backlog/scenarios/UX-1854-a-make-that-mints-its-own-pool-is-fed-from-ours.md) — [a make that mints its own pool is fed from ours](docs/backlog/scenarios/UX-1854-a-make-that-mints-its-own-pool-is-fed-from-ours.md)
- [UX-1857](docs/backlog/scenarios/UX-1857-the-minted-pools-books-hold-under-every-fault.md) — [the minted pool's books hold under every fault (the seeded walk)](docs/backlog/scenarios/UX-1857-the-minted-pools-books-hold-under-every-fault.md)
- [UX-1912](docs/backlog/scenarios/UX-1912-a-make-that-remakes-its-makefile-under-the-wrapper-exits-127.md) — [a make that remakes its makefile under the make wrapper exits 127](docs/backlog/scenarios/UX-1912-a-make-that-remakes-its-makefile-under-the-wrapper-exits-127.md)
- [UX-1494](docs/backlog/scenarios/UX-1494-the-pools-shutdown-tail-from-the-362-review.md) — [the pool's shutdown tail still reads a failed read as empty, leaks the vault fd on an early raise, and guards two teardown steps by AST alone](docs/backlog/scenarios/UX-1494-the-pools-shutdown-tail-from-the-362-review.md)
- [UX-1590](docs/backlog/scenarios/UX-1590-a-second-interrupt-in-the-tracers-status-write-or-copy-out-loses-the-books.md) — [a second interrupt in the tracer's status write or copy-out loses the books](docs/backlog/scenarios/UX-1590-a-second-interrupt-in-the-tracers-status-write-or-copy-out-loses-the-books.md)
- [UX-1591](docs/backlog/scenarios/UX-1591-opening-the-pool-under-a-signal-storm-once-read-an-empty-seed.md) — [opening the pool under a signal storm once read an empty seed](docs/backlog/scenarios/UX-1591-opening-the-pool-under-a-signal-storm-once-read-an-empty-seed.md)
- [UX-1649](docs/backlog/scenarios/UX-1649-a-sigint-storm-with-a-second-thread-alive-leaves-the-teardowns-mask-blocked.md) — [a SIGINT storm with a second thread alive leaves the teardown's mask blocked](docs/backlog/scenarios/UX-1649-a-sigint-storm-with-a-second-thread-alive-leaves-the-teardowns-mask-blocked.md)
- [UX-1663](docs/backlog/scenarios/UX-1663-a-twin-sandboxs-exit-closes-a-live-holder-after-a-truncated-decisions-file.md) — [a twin sandbox's exit closes a live holder after a truncated decisions file](docs/backlog/scenarios/UX-1663-a-twin-sandboxs-exit-closes-a-live-holder-after-a-truncated-decisions-file.md)
- [UX-1665](docs/backlog/scenarios/UX-1665-truncating-the-ledger-and-its-acquires-count-together-leaves-an-unexplained-false.md) — [truncating the ledger and its acquires count together leaves an unexplained False](docs/backlog/scenarios/UX-1665-truncating-the-ledger-and-its-acquires-count-together-leaves-an-unexplained-false.md)
- [UX-1700](docs/backlog/scenarios/UX-1700-a-signal-pending-at-the-teardowns-restore-leaves-a-forwarding-handler-in-place.md) — [a signal pending at the teardown's restore leaves a forwarding handler in place](docs/backlog/scenarios/UX-1700-a-signal-pending-at-the-teardowns-restore-leaves-a-forwarding-handler-in-place.md)
- [UX-1701](docs/backlog/scenarios/UX-1701-a-sigint-burst-before-pool-stop-can-leave-the-child-running-with-no-stop-row.md) — [a SIGINT burst before pool stop can leave the child running with no stop row](docs/backlog/scenarios/UX-1701-a-sigint-burst-before-pool-stop-can-leave-the-child-running-with-no-stop-row.md)
- [UX-1721](docs/backlog/scenarios/UX-1721-a-sandboxs-exit-refund-cannot-attribute-an-untagged-namespaced-hold.md) — [a sandbox's exit refund cannot attribute an untagged namespaced hold](docs/backlog/scenarios/UX-1721-a-sandboxs-exit-refund-cannot-attribute-an-untagged-namespaced-hold.md)
- [UX-1722](docs/backlog/scenarios/UX-1722-a-wrapper-audits-shortfall-leaves-the-two-readers-apart.md) — [a wrapper audit's shortfall leaves the two readers apart](docs/backlog/scenarios/UX-1722-a-wrapper-audits-shortfall-leaves-the-two-readers-apart.md)
- [UX-1723](docs/backlog/scenarios/UX-1723-a-stop-audit-that-cannot-read-the-ledger-lets-the-controller-book-a-dead-holder-live.md) — [a stop audit that cannot read the ledger lets the controller book a dead holder live](docs/backlog/scenarios/UX-1723-a-stop-audit-that-cannot-read-the-ledger-lets-the-controller-book-a-dead-holder-live.md)
- [UX-1730](docs/backlog/scenarios/UX-1730-walk-seed-2356-books-sum-one-past-the-pool.md) — [walk seed 2356 sums the books one token past the pool](docs/backlog/scenarios/UX-1730-walk-seed-2356-books-sum-one-past-the-pool.md)
- [UX-1970](docs/backlog/scenarios/UX-1970-no-example-stages-recc-so-its-rows-have-nothing-to-read.md) — [no example stages recc beside casd's remote-apis-socket, so the recc rows have nothing to read](docs/backlog/scenarios/UX-1970-no-example-stages-recc-so-its-rows-have-nothing-to-read.md)
- [UX-1813](docs/backlog/scenarios/UX-1813-a-compile-in-casds-execution-pool-is-not-flagged.md) — [a compile that ran in buildbox-casd's execution pool is not flagged, though it escapes the jobserver and Plane 2](docs/backlog/scenarios/UX-1813-a-compile-in-casds-execution-pool-is-not-flagged.md)
- [UX-1808](docs/backlog/scenarios/UX-1808-recc-hit-rate-and-its-cost-are-not-read-per-element.md) — [recc's hit rate and preprocess overhead are not read per element, so its saving is a guess](docs/backlog/scenarios/UX-1808-recc-hit-rate-and-its-cost-are-not-read-per-element.md)
- [UX-1850](docs/backlog/scenarios/UX-1850-a-width-past-the-relays-cap-execs-make-untouched-and-make-hangs.md) — [a width past the relay's cap execs make untouched, and make hangs](docs/backlog/scenarios/UX-1850-a-width-past-the-relays-cap-execs-make-untouched-and-make-hangs.md)
- [UX-1930](docs/backlog/scenarios/UX-1930-a-pilot-has-no-preflight-for-the-project-it-will-build.md) — [a pilot has no preflight for the project it will build, only for the pool it is in](docs/backlog/scenarios/UX-1930-a-pilot-has-no-preflight-for-the-project-it-will-build.md)
- [UX-1826](docs/backlog/scenarios/UX-1826-an-interrupt-in-pool-stop-is-reported-as-nothing-captured.md) — [an interrupt in pool stop is reported as "Interrupted before the build started ... Nothing was captured"](docs/backlog/scenarios/UX-1826-an-interrupt-in-pool-stop-is-reported-as-nothing-captured.md)
- [UX-1797](docs/backlog/scenarios/UX-1797-a-relayed-makes-plain-recipe-line-gets-no-pool.md) — [a relayed make's plain recipe line gets no pool, whatever the auth](docs/backlog/scenarios/UX-1797-a-relayed-makes-plain-recipe-line-gets-no-pool.md)
- [UX-1814](docs/backlog/scenarios/UX-1814-a-thinlto-cache-dies-with-its-sandbox.md) — [the ThinLTO cache directory does not outlive the sandbox, and what persisting it saves a DTLTO relink is not read](docs/backlog/scenarios/UX-1814-a-thinlto-cache-dies-with-its-sandbox.md)
- [UX-1864](docs/backlog/scenarios/UX-1864-a-reused-reaper-pid-merges-two-processes-into-one-record.md) — [a reused reaper pid merges two processes into one record](docs/backlog/scenarios/UX-1864-a-reused-reaper-pid-merges-two-processes-into-one-record.md)
- [UX-1865](docs/backlog/scenarios/UX-1865-a-reap-end-past-row-max-is-dropped-where-the-hook-cuts-its-element.md) — [a reap END past `ROW_MAX` is dropped where the hook cuts its element](docs/backlog/scenarios/UX-1865-a-reap-end-past-row-max-is-dropped-where-the-hook-cuts-its-element.md)
- [UX-1861](docs/backlog/scenarios/UX-1861-a-wrappers-record-never-closes-once-it-execs-bga-token.md) — [a wrapper's record never closes once it execs the static `bga-token`](docs/backlog/scenarios/UX-1861-a-wrappers-record-never-closes-once-it-execs-bga-token.md)
- [UX-1954](docs/backlog/scenarios/UX-1954-a-filter-that-refuses-waitid-hangs-bga-token-s-reap-where-wait4-still-works.md) — [a filter that refuses waitid hangs bga-token's reap where wait4 still works](docs/backlog/scenarios/UX-1954-a-filter-that-refuses-waitid-hangs-bga-token-s-reap-where-wait4-still-works.md)
- [UX-1977](docs/backlog/scenarios/UX-1977-a-400-digit-recc-counter-aborts-the-copy-out.md) — [a 400-digit recc counter aborts the invocation copy-out](docs/backlog/scenarios/UX-1977-a-400-digit-recc-counter-aborts-the-copy-out.md)
- [UX-1978](docs/backlog/scenarios/UX-1978-a-non-oserror-in-the-copy-out-ends-a-good-build.md) — [a teardown error that is not an OSError ends a good build in an unnamed traceback](docs/backlog/scenarios/UX-1978-a-non-oserror-in-the-copy-out-ends-a-good-build.md)
- [UX-1979](docs/backlog/scenarios/UX-1979-a-redirect-the-bind-cannot-create-fails-every-recc-compile.md) — [a redirect the bind cannot create fails every recc compile](docs/backlog/scenarios/UX-1979-a-redirect-the-bind-cannot-create-fails-every-recc-compile.md)
- [UX-1983](docs/backlog/scenarios/UX-1983-recc-arms-pair-cold-and-warm-by-position.md) — [the recc arms reader pairs a warm repeat with a cold one by position, not by repeat id](docs/backlog/scenarios/UX-1983-recc-arms-pair-cold-and-warm-by-position.md)
- [UX-1984](docs/backlog/scenarios/UX-1984-a-memoryerror-from-the-recc-sidecar-fails-a-good-build.md) — [a MemoryError from the recc sidecar fails a build that bst completes](docs/backlog/scenarios/UX-1984-a-memoryerror-from-the-recc-sidecar-fails-a-good-build.md)
- [UX-1985](docs/backlog/scenarios/UX-1985-a-counter-past-2-53-rounds-into-the-recc-bound.md) — [a recc counter one past 2**53 rounds back into the bound and is counted](docs/backlog/scenarios/UX-1985-a-counter-past-2-53-rounds-into-the-recc-bound.md)
- [UX-1986](docs/backlog/scenarios/UX-1986-a-statsd-file-with-no-counter-publishes-zeros.md) — [a recc statsd file with no counter line publishes measured zeros](docs/backlog/scenarios/UX-1986-a-statsd-file-with-no-counter-publishes-zeros.md)
- [UX-1989](docs/backlog/scenarios/UX-1989-the-recc-arms-price-counters-the-tree-disagrees-with.md) — [the recc arms reader prices counters the fold already flagged as incomplete](docs/backlog/scenarios/UX-1989-the-recc-arms-price-counters-the-tree-disagrees-with.md)
- [UX-1991](docs/backlog/scenarios/UX-1991-two-recc-arm-files-with-one-repeat-id-drop-one-silently.md) — [two recc arm files that name one repeat id drop one silently](docs/backlog/scenarios/UX-1991-two-recc-arm-files-with-one-repeat-id-drop-one-silently.md)
- [UX-1992](docs/backlog/scenarios/UX-1992-a-zero-padded-recc-counter-is-unparsed.md) — [a zero-padded recc counter is unparsed](docs/backlog/scenarios/UX-1992-a-zero-padded-recc-counter-is-unparsed.md)
- [UX-1860](docs/backlog/scenarios/UX-1860-a-process-that-leaves-by-exit-writes-no-end.md) — [a process that leaves by `_exit` writes no END, so a link outside a bga wrapper never closes](docs/backlog/scenarios/UX-1860-a-process-that-leaves-by-exit-writes-no-end.md)

**guards**

- [UX-1435](docs/backlog/scenarios/UX-1435-the-390-back-guard-measures-before-the-page-settles.md) — [the 390px Back guard reads its place while the page is still laying out](docs/backlog/scenarios/UX-1435-the-390-back-guard-measures-before-the-page-settles.md)
- [UX-1406](docs/backlog/scenarios/UX-1406-two-pinned-install-sites-are-outside-the-guards-reach.md) — [two pinned install sites are outside the pin guard's reach](docs/backlog/scenarios/UX-1406-two-pinned-install-sites-are-outside-the-guards-reach.md)
- [UX-1456](docs/backlog/scenarios/UX-1456-no-guard-runs-the-wrappers-under-gnu-makes-own-jobserver.md) — [no guard runs the token-holding wrappers under GNU make's own jobserver, so oversubscription and token loss pass](docs/backlog/scenarios/UX-1456-no-guard-runs-the-wrappers-under-gnu-makes-own-jobserver.md)
- [UX-1480](docs/backlog/scenarios/UX-1480-gnu-make-4-4-shares-the-fifo-pool.md) — [no guard runs the token-holding wrappers under GNU make 4.4, whose default auth is `fifo:PATH`](docs/backlog/scenarios/UX-1480-gnu-make-4-4-shares-the-fifo-pool.md)
- [UX-1481](docs/backlog/scenarios/UX-1481-ninja-1-13-joins-the-pool-on-both-auth-styles.md) — [ninja's own client joins on both auth styles, and no guard drives it under a real make](docs/backlog/scenarios/UX-1481-ninja-1-13-joins-the-pool-on-both-auth-styles.md)
- [UX-1482](docs/backlog/scenarios/UX-1482-cargo-takes-its-rustc-jobs-from-the-pool.md) — [no guard runs cargo as a jobserver client, so rustc past `-jN` or a closed fd passes](docs/backlog/scenarios/UX-1482-cargo-takes-its-rustc-jobs-from-the-pool.md)
- [UX-1483](docs/backlog/scenarios/UX-1483-lld-22-has-no-jobserver-client-so-the-wrapper-keeps-pinning-it.md) — [lld 22 has no jobserver client, so the wrapper keeps pinning it](docs/backlog/scenarios/UX-1483-lld-22-has-no-jobserver-client-so-the-wrapper-keeps-pinning-it.md)
- [UX-1484](docs/backlog/scenarios/UX-1484-thirty-two-clients-share-three-tokens.md) — [32 clients share three tokens: peak holders at or under the ceiling; every client finishes](docs/backlog/scenarios/UX-1484-thirty-two-clients-share-three-tokens.md)
- [UX-1486](docs/backlog/scenarios/UX-1486-an-interrupted-capture-leaves-no-fifo.md) — [SIGTERM left the capture's scratch, vault and proxies behind, and nothing named the signal](docs/backlog/scenarios/UX-1486-an-interrupted-capture-leaves-no-fifo.md)
- [UX-1441](docs/backlog/scenarios/UX-1441-a-round-documents-first-commit-is-read-on-the-branch-not-main.md) — [a round document's first commit is read on the branch, not where the squash lands](docs/backlog/scenarios/UX-1441-a-round-documents-first-commit-is-read-on-the-branch-not-main.md)
- [UX-1490](docs/backlog/scenarios/UX-1490-codex-is-never-asked-so-no-round-pr-gets-its-review.md) — [Codex is never asked, so no round PR since #340 got its review](docs/backlog/scenarios/UX-1490-codex-is-never-asked-so-no-round-pr-gets-its-review.md)
- [UX-1491](docs/backlog/scenarios/UX-1491-no-role-attacks-the-merged-systems-code-from-its-invariants.md) — [no role attacks the merged systems code from its invariants, so the owner's review does](docs/backlog/scenarios/UX-1491-no-role-attacks-the-merged-systems-code-from-its-invariants.md)
- [UX-1492](docs/backlog/scenarios/UX-1492-a-row-that-shares-state-names-no-invariant.md) — [a row whose code shares state across processes names no invariant, so its guards test one window each](docs/backlog/scenarios/UX-1492-a-row-that-shares-state-names-no-invariant.md)
- [UX-1493](docs/backlog/scenarios/UX-1493-the-verifier-conforms-and-never-attacks.md) — [the verifier checks a row against its task file and attacks it last, at a weaker model than its writer](docs/backlog/scenarios/UX-1493-the-verifier-conforms-and-never-attacks.md)
- [UX-1513](docs/backlog/scenarios/UX-1513-the-wrapped-tool-is-never-compared-with-the-bare-one.md) — [a wrapped tool is never compared with the bare one, so each linker grammar needs its own test](docs/backlog/scenarios/UX-1513-the-wrapped-tool-is-never-compared-with-the-bare-one.md)
- [UX-1510](docs/backlog/scenarios/UX-1510-no-test-interleaves-the-pool-actors-or-injects-their-faults.md) — [no test interleaves the pool's actors or injects a fault at their syscalls, so review finds what the suite cannot](docs/backlog/scenarios/UX-1510-no-test-interleaves-the-pool-actors-or-injects-their-faults.md)
- [UX-1640](docs/backlog/scenarios/UX-1640-the-harness-injects-no-interrupt-truncate-or-rotation-and-reads-no-report-reader-so-six-breaker-finds-replay-nowhere.md) — [the harness injects no interrupt, truncate or rotation and reads no report reader, so six breaker finds replay nowhere](docs/backlog/scenarios/UX-1640-the-harness-injects-no-interrupt-truncate-or-rotation-and-reads-no-report-reader-so-six-breaker-finds-replay-nowhere.md)
- [UX-1670](docs/backlog/scenarios/UX-1670-two-linear-time-guards-red-under-a-loaded-runner.md) — [two linear-time guards red under a loaded runner](docs/backlog/scenarios/UX-1670-two-linear-time-guards-red-under-a-loaded-runner.md)
- [UX-1648](docs/backlog/scenarios/UX-1648-the-harness-injects-a-keyboardinterrupt-on-a-thread-no-real-signal-reaches.md) — [the harness injects a KeyboardInterrupt on a thread no real signal reaches](docs/backlog/scenarios/UX-1648-the-harness-injects-a-keyboardinterrupt-on-a-thread-no-real-signal-reaches.md)
- [UX-1585](docs/backlog/scenarios/UX-1585-the-harness-never-compares-its-ledger-readers.md) — [the harness never compares its ledger readers](docs/backlog/scenarios/UX-1585-the-harness-never-compares-its-ledger-readers.md)
- [UX-1746](docs/backlog/scenarios/UX-1746-a-clean-codex-review-posts-a-receipt-the-merge-check-cannot-read.md) — [a clean Codex review posts a receipt the merge check cannot read](docs/backlog/scenarios/UX-1746-a-clean-codex-review-posts-a-receipt-the-merge-check-cannot-read.md)
- [UX-1752](docs/backlog/scenarios/UX-1752-the-small-tier-outgrew-the-population-its-ci-figures-were-read-on.md) — [the small tier outgrew the population its CI figures were read on, and its slowest step is 86% of the backstop](docs/backlog/scenarios/UX-1752-the-small-tier-outgrew-the-population-its-ci-figures-were-read-on.md)
- [UX-1498](docs/backlog/scenarios/UX-1498-the-codex-gate-sees-gh-api-put-and-no-other-merge.md) — [the Codex merge gate matches `gh api` PUT on `pulls/<n>/merge`, and `gh pr merge` passes it](docs/backlog/scenarios/UX-1498-the-codex-gate-sees-gh-api-put-and-no-other-merge.md)
- [UX-1500](docs/backlog/scenarios/UX-1500-the-browser-share-drifted-past-its-ledger-with-no-owner.md) — [the browser share drifted to 61.9% under fresh CI records, past its 60.4% ledger, with no open row owning the cut](docs/backlog/scenarios/UX-1500-the-browser-share-drifted-past-its-ledger-with-no-owner.md)
- [UX-1407](docs/backlog/scenarios/UX-1407-the-claims-register-does-not-see-the-short-version-spelling.md) — [the claims register's completeness pattern does not see the short version spelling](docs/backlog/scenarios/UX-1407-the-claims-register-does-not-see-the-short-version-spelling.md)
- [UX-1684](docs/backlog/scenarios/UX-1684-the-touching-map-never-selects-the-findings-say-each-thing-once-guard.md) — [the touching map never selects the findings say-each-thing-once guard](docs/backlog/scenarios/UX-1684-the-touching-map-never-selects-the-findings-say-each-thing-once-guard.md)
- [UX-1647](docs/backlog/scenarios/UX-1647-the-harness-attributes-an-erased-acquire-by-holder-key-so-a-reused-host-pid-signs-a-ux-1643-case-as-ux-1642.md) — [the harness attributes an erased acquire by holder key, so a reused host pid signs a UX-1643 case as UX-1642](docs/backlog/scenarios/UX-1647-the-harness-attributes-an-erased-acquire-by-holder-key-so-a-reused-host-pid-signs-a-ux-1643-case-as-ux-1642.md)
- [UX-1539](docs/backlog/scenarios/UX-1539-the-seed-walk-figures-live-only-in-session-scratchpads-so-the-round-counts-cannot-be-reproduced-from-the-tree.md) — [the seed-walk figures live only in session scratchpads, so the round counts cannot be reproduced from the tree](docs/backlog/scenarios/UX-1539-the-seed-walk-figures-live-only-in-session-scratchpads-so-the-round-counts-cannot-be-reproduced-from-the-tree.md)
- [UX-1644](docs/backlog/scenarios/UX-1644-the-harness-interrupts-only-before-a-syscall-never-after-one-completed-and-faults-no-requests-file-so-a-token-held-in-a-local-when-ctrl-c-lands-and-a-truncated-requests-jsonl-go-unreached.md) — [the harness interrupts only before a syscall, never after one completed, and faults no requests file, so a token held in a local when Ctrl-C lands and a truncated requests.jsonl go unreached](docs/backlog/scenarios/UX-1644-the-harness-interrupts-only-before-a-syscall-never-after-one-completed-and-faults-no-requests-file-so-a-token-held-in-a-local-when-ctrl-c-lands-and-a-truncated-requests-jsonl-go-unreached.md)
- [UX-1540](docs/backlog/scenarios/UX-1540-five-jobserver-tests-fail-once-under-host-load-and-pass-alone-and-no-row-or-ledger-names-them.md) — [five jobserver tests fail once under host load and pass alone, and no row or ledger names them](docs/backlog/scenarios/UX-1540-five-jobserver-tests-fail-once-under-host-load-and-pass-alone-and-no-row-or-ledger-names-them.md)
- [UX-1885](docs/backlog/scenarios/UX-1885-a-held-off-client-test-floors-the-helpers-wait-on-a-clock-read-after-the-refill-so-a-preempted-test-reads-it-late.md) — [a held-off client test floors the helper's wait on a clock read after the refill, so a preempted test reads it late](docs/backlog/scenarios/UX-1885-a-held-off-client-test-floors-the-helpers-wait-on-a-clock-read-after-the-refill-so-a-preempted-test-reads-it-late.md)
- [UX-1904](docs/backlog/scenarios/UX-1904-a-systems-lane-is-built-before-its-design-is-attacked.md) — [a systems lane is built before its design is attacked, so the breaker finds the design's holes one patch at a time](docs/backlog/scenarios/UX-1904-a-systems-lane-is-built-before-its-design-is-attacked.md)
- [UX-1905](docs/backlog/scenarios/UX-1905-a-lane-patches-breaker-highs-without-a-bound.md) — [a lane patches breaker Highs without a bound, and the fourth patch is no likelier to converge than the first](docs/backlog/scenarios/UX-1905-a-lane-patches-breaker-highs-without-a-bound.md)
- [UX-1906](docs/backlog/scenarios/UX-1906-the-implementer-model-follows-the-area-not-the-design.md) — [the implementer's model follows the code's area and size, not how clear its design is](docs/backlog/scenarios/UX-1906-the-implementer-model-follows-the-area-not-the-design.md)
- [UX-1907](docs/backlog/scenarios/UX-1907-a-review-fix-answers-its-finding-not-its-invariant.md) — [a review fix answers its finding, not the invariant behind it, and books its cost somewhere else](docs/backlog/scenarios/UX-1907-a-review-fix-answers-its-finding-not-its-invariant.md)
- [UX-1908](docs/backlog/scenarios/UX-1908-a-ledger-row-has-no-price-and-the-session-has-no-row.md) — [a ledger row has no price and a lane's own session has no row, so a workflow review compares tokens instead of dollars](docs/backlog/scenarios/UX-1908-a-ledger-row-has-no-price-and-the-session-has-no-row.md)
- [UX-1997](docs/backlog/scenarios/UX-1997-main-0d2dbe09-3-12-test-adaptive-is-the-default-reds-once.md) — [main 0d2dbe09's 3.12 run reds on `test_adaptive_is_the_default…` once, then passes on re-run](docs/backlog/scenarios/UX-1997-main-0d2dbe09-3-12-test-adaptive-is-the-default-reds-once.md)

**docs**

- [UX-1518](docs/backlog/scenarios/UX-1518-the-jobserver-protocol-is-written-only-in-code.md) — [the pool's protocol is written only in code and tests](docs/backlog/scenarios/UX-1518-the-jobserver-protocol-is-written-only-in-code.md)
- [UX-1660](docs/backlog/scenarios/UX-1660-the-native-trace-chapter-says-the-hook-flushes-opened-paths-once-at-exit-and-ux-1550-writes-them-before-each-exec.md) — [`tools-native_trace.md` says the hook flushes opened paths once at exit, and `UX-1550` writes them before each exec](docs/backlog/scenarios/UX-1660-the-native-trace-chapter-says-the-hook-flushes-opened-paths-once-at-exit-and-ux-1550-writes-them-before-each-exec.md)
- [UX-1661](docs/backlog/scenarios/UX-1661-the-protocol-page-says-the-shim-files-are-read-from-where-the-last-read-stopped-and-a-truncated-or-replaced-file-is-read-again-from-its-start.md) — [`jobserver-protocol.md` says the shim files are read "from where the last read stopped", and `UX-1545` and `UX-1645` read a truncated or replaced one again from its start](docs/backlog/scenarios/UX-1661-the-protocol-page-says-the-shim-files-are-read-from-where-the-last-read-stopped-and-a-truncated-or-replaced-file-is-read-again-from-its-start.md)
- [UX-1659](docs/backlog/scenarios/UX-1659-the-pool-escape-finding-row-in-cli-md-knows-the-make-and-not-the-driver-the-unread-argv-or-the-longest-job-bound.md) — [`cli.md`'s `pool-escape` finding row names a make with `-jN` and a CPU-over-wall bound, and `UX-1549`, `UX-1561` and `UX-1566` changed what the finding says](docs/backlog/scenarios/UX-1659-the-pool-escape-finding-row-in-cli-md-knows-the-make-and-not-the-driver-the-unread-argv-or-the-longest-job-bound.md)
- [UX-1592](docs/backlog/scenarios/UX-1592-the-examples-readme-counts-six-projects-and-names-two-applets-the-wrapper-no-longer-runs.md) — [`examples/README.md` counts six projects and names two applets the wrapper no longer runs, and its `10-jobserver` section knows four elements of seven](docs/backlog/scenarios/UX-1592-the-examples-readme-counts-six-projects-and-names-two-applets-the-wrapper-no-longer-runs.md)
- [UX-1499](docs/backlog/scenarios/UX-1499-two-jobserver-refusals-name-no-guide.md) — [two jobserver refusals shipped in round 180 and no guide names them: the open-file limit, and a width of 0 or less](docs/backlog/scenarios/UX-1499-two-jobserver-refusals-name-no-guide.md)
- [UX-1593](docs/backlog/scenarios/UX-1593-the-plane2-jobserver-reductions-are-named-by-no-guide.md) — [five `plane2.json` jobserver keys shipped in this window have no guide, and no `bga` command reads four of them](docs/backlog/scenarios/UX-1593-the-plane2-jobserver-reductions-are-named-by-no-guide.md)
- [UX-1443](docs/backlog/scenarios/UX-1443-the-interrupt-guide-says-a-capture-is-always-analyzed.md) — [the interrupt guide says whatever the build completed is analyzed; an interrupt in the raw log's copy-out analyzes nothing](docs/backlog/scenarios/UX-1443-the-interrupt-guide-says-a-capture-is-always-analyzed.md)
- [UX-1442](docs/backlog/scenarios/UX-1442-no-document-names-the-plane2-reports-shard-protocol.md) — [no document names the Plane 2 report's shards, the raw log's copy-out and gzip thread, or the tail's phases](docs/backlog/scenarios/UX-1442-no-document-names-the-plane2-reports-shard-protocol.md)
- [UX-1497](docs/backlog/scenarios/UX-1497-the-rules-card-has-no-row-for-the-breaker-the-invariant-or-the-attack-first-verifier.md) — [the rules card has no row for the `breaker`, the named invariant or the verifier that attacks first](docs/backlog/scenarios/UX-1497-the-rules-card-has-no-row-for-the-breaker-the-invariant-or-the-attack-first-verifier.md)
- [UX-1751](docs/backlog/scenarios/UX-1751-the-verification-logs-newest-entry-does-not-cover-ux-1573s-source-subtree-row.md) — [`architecture.md`'s newest Verification Log entry does not cover `UX-1573`'s `source_subtree.py` row](docs/backlog/scenarios/UX-1751-the-verification-logs-newest-entry-does-not-cover-ux-1573s-source-subtree-row.md)
- [UX-1990](docs/backlog/scenarios/UX-1990-the-verification-logs-newest-entry-does-not-cover-ux-1808s-recc-cost-row.md) — [`architecture.md`'s newest Verification Log entry does not cover `UX-1808`'s `recc_cost.py` row](docs/backlog/scenarios/UX-1990-the-verification-logs-newest-entry-does-not-cover-ux-1808s-recc-cost-row.md)

<!-- /generated -->

## 0.6.3 — a stale analysis says so, and Ubuntu 26.04 (2026-11-27)

0.6.2 plus the nineteen rows closed since. The tools `bga` dispatches take
`@last` and `@prev` like the rest of the surface (`UX-1385`); an
`analyze.json` stored by another `bga` version is marked stale instead of
served as current (`UX-1367`); an incremental run stops listing cached
elements as bottlenecks (`UX-1377`); a dependency whose binary the build ran
counts as read, and one that stages executables nobody opened or ran is
skipped as uncovered rather than called unused (`UX-1360`); an element's
serial stretches are measured, and "already compute-bound" is refused while
they are large (`UX-1358`). The capture's sandbox stages on Ubuntu 24.04 and
26.04 both (`UX-1386`, `UX-1387`). The release's own walk and review found
four more, fixed before the cut: `bga view` draws a Plane 2 report that
arrived beside a run after its analysis was stored (`UX-1389`), the capacity
Note says why a modelled `--max-jobs` does not count (`UX-1390`), and
`viewer.md` and the examples README say what the tree does (`UX-1392`,
`UX-1393`); review of the cut found a release-notes bullet cut inside its
link, which also mends eleven such bullets in 0.5.0's and 0.6.0's notes
(`UX-1394`), and a release tag left on a reverted cut now reds the tag
checks (`UX-1395`). A recorded `--max-jobs 0`, BuildStream's automatic
setting, resolves to `min(cores, 8)` instead of reading as missing
(`UX-1396`). Python 3.11 stays the floor.

**Contract delta:** none — the twenty-eight contracts and the command
surface are `0.6.2`'s, which makes the row `patch`.

**Upgrade note:** none from 0.6.2. An `analyze.json` an older `bga` stored
beside a capture now reads as stale on the page; `bga view RUN --reanalyse`
draws it from the current analysis.
0.6.1's note still holds: a prebuilt hook built on Ubuntu 24.04 needs
**glibc 2.34 or newer** in the sandbox.

**Carried findings.** Review 40 (closed-row marker 1325) filed `UX-1392`
and `UX-1393`, and walk seed 7 filed `UX-1389` and `UX-1390`; all four
closed before the cut. Walk seed 6's `UX-1376` - `correlate` with no Plane 2
answers in a format it was not asked for - ships open.

```text state
digest: 482ae001b0f6
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
```

### What landed

<!-- generated: UX-252 1313→1333 -->
20 scenarios closed (closed-row markers 1313 → 1333).

**contracts**

- [UX-1395](docs/backlog/scenarios/UX-1395-a-tag-on-a-reverted-cut-passes-the-tag-clauses.md) — [a tag on a reverted cut passes the tag clauses](docs/backlog/scenarios/UX-1395-a-tag-on-a-reverted-cut-passes-the-tag-clauses.md)
- [UX-1391](docs/backlog/scenarios/UX-1391-cut-release-0-6-3.md) — [cut release 0.6.3, patch](docs/backlog/scenarios/UX-1391-cut-release-0-6-3.md)

**cli**

- [UX-1385](docs/backlog/scenarios/UX-1385-the-tools-take-the-stores-names.md) — [the tools `bga` dispatches take `@last` and `@prev` too](docs/backlog/scenarios/UX-1385-the-tools-take-the-stores-names.md)
- [UX-1394](docs/backlog/scenarios/UX-1394-the-release-notes-cut-a-linked-title-at-its-semicolon.md) — [`bga release-notes` cuts a linked title at the semicolon inside it](docs/backlog/scenarios/UX-1394-the-release-notes-cut-a-linked-title-at-its-semicolon.md)

**analysis**

- [UX-1377](docs/backlog/scenarios/UX-1377-an-incremental-run-lists-cached-elements-as-bottlenecks.md) — [an incremental run lists cached elements as bottlenecks](docs/backlog/scenarios/UX-1377-an-incremental-run-lists-cached-elements-as-bottlenecks.md)
- [UX-1367](docs/backlog/scenarios/UX-1367-a-stale-analysis-is-not-served-as-current.md) — [an analysis written by an older bga is not served as the current one](docs/backlog/scenarios/UX-1367-a-stale-analysis-is-not-served-as-current.md)
- [UX-1358](docs/backlog/scenarios/UX-1358-serial-stretches-are-measured.md) — [an element's serial stretches are measured, and "already compute-bound" is refused while they are large](docs/backlog/scenarios/UX-1358-serial-stretches-are-measured.md)
- [UX-1390](docs/backlog/scenarios/UX-1390-the-capacity-note-models-and-misses-max-jobs.md) — [one capacity Note says `--max-jobs` is modelled and missing](docs/backlog/scenarios/UX-1390-the-capacity-note-models-and-misses-max-jobs.md)
- [UX-1396](docs/backlog/scenarios/UX-1396-a-recorded-max-jobs-0-is-read-as-missing.md) — [a recorded `--max-jobs 0` is read as missing](docs/backlog/scenarios/UX-1396-a-recorded-max-jobs-0-is-read-as-missing.md)

**capture**

- [UX-1360](docs/backlog/scenarios/UX-1360-a-never-read-edge-counts-execs-and-probes.md) — [a never-read build edge counts executed binaries and probes as reads](docs/backlog/scenarios/UX-1360-a-never-read-edge-counts-execs-and-probes.md)

**viewer**

- [UX-1375](docs/backlog/scenarios/UX-1375-the-back-guard-waits-for-a-settled-page-not-a-fixed-second.md) — [the Back-after-Collapse-all guard waits for a settled page, not a fixed second](docs/backlog/scenarios/UX-1375-the-back-guard-waits-for-a-settled-page-not-a-fixed-second.md)
- [UX-1389](docs/backlog/scenarios/UX-1389-view-says-plane-2-is-beside-and-draws-it-absent.md) — [`bga view` says Plane 2 is beside the run, then draws it absent](docs/backlog/scenarios/UX-1389-view-says-plane-2-is-beside-and-draws-it-absent.md)

**guards**

- [UX-1386](docs/backlog/scenarios/UX-1386-the-bst-fixtures-run-on-ubuntu-26-04.md) — [the bst fixtures and wrapper run on Ubuntu 26.04](docs/backlog/scenarios/UX-1386-the-bst-fixtures-run-on-ubuntu-26-04.md)
- [UX-1387](docs/backlog/scenarios/UX-1387-the-examples-stage-on-24-04-and-26-04.md) — [the examples stage on Ubuntu 24.04 and 26.04 both](docs/backlog/scenarios/UX-1387-the-examples-stage-on-24-04-and-26-04.md)
- [UX-1388](docs/backlog/scenarios/UX-1388-the-codex-review-is-the-code-review-alone.md) — [the Codex review is the code review alone](docs/backlog/scenarios/UX-1388-the-codex-review-is-the-code-review-alone.md)
- [UX-1384](docs/backlog/scenarios/UX-1384-make-lock-resolves-on-the-lock-check-s-python.md) — [`make lock` resolves on the Python the lock check compiles on](docs/backlog/scenarios/UX-1384-make-lock-resolves-on-the-lock-check-s-python.md)

**docs**

- [UX-1380](docs/backlog/scenarios/UX-1380-the-doctor-clause-names-the-old-compiler-order.md) — [the doctor's compiler clause in `cli.md` names the order `UX-1374` replaced](docs/backlog/scenarios/UX-1380-the-doctor-clause-names-the-old-compiler-order.md)
- [UX-1381](docs/backlog/scenarios/UX-1381-the-triager-is-in-no-guide.md) — [the `triager` agent is in no guide and not in `CLAUDE.md`'s pipeline](docs/backlog/scenarios/UX-1381-the-triager-is-in-no-guide.md)
- [UX-1392](docs/backlog/scenarios/UX-1392-viewer-md-says-staleness-is-not-a-version-comparison.md) — [`viewer.md` says staleness is not a version comparison; `UX-1367` made it one](docs/backlog/scenarios/UX-1392-viewer-md-says-staleness-is-not-a-version-comparison.md)
- [UX-1393](docs/backlog/scenarios/UX-1393-examples-readme-names-only-ubuntu-24-04.md) — [the examples README says only Ubuntu 24.04 stages without a warning](docs/backlog/scenarios/UX-1393-examples-readme-names-only-ubuntu-24-04.md)

<!-- /generated -->

## 0.6.2 — Python 3.11 again (2026-11-05)

0.6.1 with one change: `bga` installs and runs on **Python 3.11** again
(`UX-1379`), for a field user who still needs it. `requires-python` is
`>=3.11`, CI's push to `main` runs 3.11 to 3.14, and a pull request still
runs 3.12 alone, so a break only 3.11 sees reds `main` first. Nothing
else moved.

**Contract delta:** none — the twenty-eight contracts and the command
surface are `0.6.1`'s, which makes the row `patch`.

**Upgrade note:** none from 0.6.1. 0.6.1's notes still hold: a prebuilt
hook built on Ubuntu 24.04 needs **glibc 2.34 or newer** in the sandbox,
and nothing checks it yet.

**Carried findings.** Review 39 (closed-row marker 1311) filed `UX-1380` -
`cli.md`'s doctor clause names the compiler order `UX-1374` replaced - and
`UX-1381` - the `triager` agent is in no guide - which ship open, with walk
seed 6's `UX-1376` and `UX-1377`.

```text state
digest: 482ae001b0f6
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
```

### What landed

<!-- generated: UX-252 1311→1313 -->
2 scenarios closed (closed-row markers 1311 → 1313).

**contracts**

- [UX-1382](docs/backlog/scenarios/UX-1382-cut-release-0-6-2.md) — [cut release 0.6.2, patch](docs/backlog/scenarios/UX-1382-cut-release-0-6-2.md)

**guards**

- [UX-1379](docs/backlog/scenarios/UX-1379-bga-supports-python-3-11-again.md) — [bga supports Python 3.11 again, on push to main](docs/backlog/scenarios/UX-1379-bga-supports-python-3-11-again.md)

<!-- /generated -->

## 0.6.1 — a wheel that needs no compiler (2026-11-03)

Named for what most people installing it will notice. `bga` ships a
wheel whose `LD_PRELOAD` hook and ptrace spine are prebuilt, used only
while their stamp matches the shipped source and the machine, and
otherwise compiled at capture time with any C compiler, `$CC` first
(`UX-1373`, `UX-1374`); the wheel carries the jobserver's
`native_trace/wrappers` it was missing (`UX-1347`). On the analysis side
an element's saving is one number in every section (`UX-1362`), the
headline's top three and the work order agree (`UX-1342`), an edge
what-if prices removing a dependency (`UX-1357`), the builders line
reads the run's own sweep and proposes one approach for the host's
regime (`UX-1363`, `UX-1368`), and a junctioned target reaches `bst
show` with its junction (`UX-1356`). Python 3.9-3.11 are dropped
(`UX-1348`).

**Contract delta:** none — the twenty-eight contracts and the command
surface are `0.6.0`'s, which makes the row `patch`.

**Upgrade note:** `bga` now needs **Python 3.12** or newer
(`requires-python = ">=3.12"`); on 3.9-3.11 stay on 0.6.0. A prebuilt
hook built on Ubuntu 24.04 asks for `GLIBC_2.34`, so the sandbox it is
loaded into needs **glibc 2.34 or newer** — the same floor a hook
compiled at capture time on that host has, and nothing checks it yet
(`UX-1373`'s Out of Scope; `objdump -T hook.so` shows it).

**Carried findings.** Review 38 (closed-row marker 1292) filed `UX-1355`,
closed before this cut. Walk seed 6
([`walk-seed-6.md`](docs/audits/walk-seed-6.md), on `ffcb221f`) filed
`UX-1376` - `correlate --format json` on a run with no Plane 2 answers in
text - and `UX-1377` - an incremental run lists cached elements as
bottlenecks - which ship open, with the sandbox glibc check above.

```text state
digest: 482ae001b0f6
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
```

### What landed

<!-- generated: UX-252 1280→1311 -->
31 scenarios closed (closed-row markers 1280 → 1311).

**contracts**

- [UX-1378](docs/backlog/scenarios/UX-1378-cut-release-0-6-1.md) — [cut release 0.6.1, patch](docs/backlog/scenarios/UX-1378-cut-release-0-6-1.md)

**analysis**

- [UX-1342](docs/backlog/scenarios/UX-1342-the-headline-and-the-order-name-two-different-top-threes.md) — [the headline's "top 3" and the work order name two different triples](docs/backlog/scenarios/UX-1342-the-headline-and-the-order-name-two-different-top-threes.md)
- [UX-1357](docs/backlog/scenarios/UX-1357-edge-what-if-prices-removing-a-dependency.md) — [an edge what-if prices removing a dependency, not only zeroing an element](docs/backlog/scenarios/UX-1357-edge-what-if-prices-removing-a-dependency.md)
- [UX-1359](docs/backlog/scenarios/UX-1359-a-low-cores-busy-chain-element-is-recommended.md) — [a critical-path element with low cores busy and a real saving gets a recommendation](docs/backlog/scenarios/UX-1359-a-low-cores-busy-chain-element-is-recommended.md)
- [UX-1362](docs/backlog/scenarios/UX-1362-one-saving-per-element-across-sections.md) — [one element's saving is the same number in every section](docs/backlog/scenarios/UX-1362-one-saving-per-element-across-sections.md)
- [UX-1363](docs/backlog/scenarios/UX-1363-the-builders-line-reads-this-runs-sweep.md) — [the builders recommendation reads this run's own sweep](docs/backlog/scenarios/UX-1363-the-builders-line-reads-this-runs-sweep.md)
- [UX-1364](docs/backlog/scenarios/UX-1364-physical-cores-are-context-beside-the-logical-denominator.md) — [physical cores are context beside the logical denominator](docs/backlog/scenarios/UX-1364-physical-cores-are-context-beside-the-logical-denominator.md)
- [UX-1365](docs/backlog/scenarios/UX-1365-analyze-finds-the-plane-2-report-beside-a-capture.md) — [analyze finds the Plane 2 report beside a published capture](docs/backlog/scenarios/UX-1365-analyze-finds-the-plane-2-report-beside-a-capture.md)
- [UX-1366](docs/backlog/scenarios/UX-1366-build-tool-sources-and-universal-flags.md) — [shared-source findings separate build tools, and a flag on every element is not printed](docs/backlog/scenarios/UX-1366-build-tool-sources-and-universal-flags.md)
- [UX-1368](docs/backlog/scenarios/UX-1368-the-builders-line-sizes-by-host-regime.md) — [the builders line sizes every approach for the host's regime and proposes one](docs/backlog/scenarios/UX-1368-the-builders-line-sizes-by-host-regime.md)

**capture**

- [UX-1309](docs/backlog/scenarios/UX-1309-prune-deletes-a-snapshot-whose-capture-is-still-running.md) — [`--prune` deletes a snapshot whose capture is still running](docs/backlog/scenarios/UX-1309-prune-deletes-a-snapshot-whose-capture-is-still-running.md)
- [UX-1356](docs/backlog/scenarios/UX-1356-a-junctioned-target-reaches-bst-show-without-its-junction.md) — [a junctioned target reaches `bst show` without its junction](docs/backlog/scenarios/UX-1356-a-junctioned-target-reaches-bst-show-without-its-junction.md)
- [UX-1374](docs/backlog/scenarios/UX-1374-the-hook-builds-with-any-available-compiler.md) — [the hook and spine build with any available C compiler, `$CC` first](docs/backlog/scenarios/UX-1374-the-hook-builds-with-any-available-compiler.md)
- [UX-1373](docs/backlog/scenarios/UX-1373-a-wheel-ships-its-hook-prebuilt-or-compiles-it.md) — [a wheel ships its hook prebuilt, or compiles it at capture, by choice](docs/backlog/scenarios/UX-1373-a-wheel-ships-its-hook-prebuilt-or-compiles-it.md)

**guards**

- [UX-1345](docs/backlog/scenarios/UX-1345-the-append-guard-assumes-the-live-chunk-has-room.md) — [the append guard copies the live closed index and assumes its last chunk has room](docs/backlog/scenarios/UX-1345-the-append-guard-assumes-the-live-chunk-has-room.md)
- [UX-1346](docs/backlog/scenarios/UX-1346-four-test-sites-use-zip-strict-which-3-9-lacks.md) — [four test sites call `zip(strict=True)`, which Python 3.9 does not have](docs/backlog/scenarios/UX-1346-four-test-sites-use-zip-strict-which-3-9-lacks.md)
- [UX-1347](docs/backlog/scenarios/UX-1347-the-wheel-ships-no-jobserver-wrappers.md) — [the wheel ships no `native_trace/wrappers`, so `--jobserver auto` dies in bwrap](docs/backlog/scenarios/UX-1347-the-wheel-ships-no-jobserver-wrappers.md)
- [UX-1343](docs/backlog/scenarios/UX-1343-the-pull-request-lane-never-installs-on-the-python-floor.md) — [the pull-request lane never installs on the Python floor, so a 3.9-only break reds main alone](docs/backlog/scenarios/UX-1343-the-pull-request-lane-never-installs-on-the-python-floor.md)
- [UX-1348](docs/backlog/scenarios/UX-1348-bga-supports-python-3-12-to-3-14.md) — [bga supports Python 3.12, 3.13 and 3.14 only](docs/backlog/scenarios/UX-1348-bga-supports-python-3-12-to-3-14.md)
- [UX-1350](docs/backlog/scenarios/UX-1350-the-390-page-depends-on-its-font.md) — [the 390px page depends on its font, so eight guards red where `system-ui` is Inter](docs/backlog/scenarios/UX-1350-the-390-page-depends-on-its-font.md)
- [UX-1351](docs/backlog/scenarios/UX-1351-the-run-ledger-prices-a-run.md) — [the run ledger prices a run, at its model's version and card](docs/backlog/scenarios/UX-1351-the-run-ledger-prices-a-run.md)
- [UX-1353](docs/backlog/scenarios/UX-1353-a-guard-auditor-reads-every-new-test.md) — [a guard auditor reads every new test against what its task says it guards](docs/backlog/scenarios/UX-1353-a-guard-auditor-reads-every-new-test.md)
- [UX-1349](docs/backlog/scenarios/UX-1349-browser-tests-are-59-percent-of-ci-seconds.md) — [browser tests are 59% of CI's test seconds, against UX-690's 40%](docs/backlog/scenarios/UX-1349-browser-tests-are-59-percent-of-ci-seconds.md)
- [UX-1040](docs/backlog/scenarios/UX-1040-a-paired-reading-decides-the-implementers-model.md) — [a paired reading decides the implementers' model, and where Haiku 5.5 reads](docs/backlog/scenarios/UX-1040-a-paired-reading-decides-the-implementers-model.md)
- [UX-1352](docs/backlog/scenarios/UX-1352-a-triager-reads-the-red-logs.md) — [a `triager` reads the red logs so the session reads a table](docs/backlog/scenarios/UX-1352-a-triager-reads-the-red-logs.md)
- [UX-1354](docs/backlog/scenarios/UX-1354-layout-free-browser-checks-read-the-dom-shim-instead-of-chrome.md) — [layout-free browser checks read the DOM shim instead of Chrome](docs/backlog/scenarios/UX-1354-layout-free-browser-checks-read-the-dom-shim-instead-of-chrome.md)
- [UX-1370](docs/backlog/scenarios/UX-1370-a-track-is-verified-whatever-agent-ran-it.md) — [a merged track is verified whatever agent type ran it, and for every row it names](docs/backlog/scenarios/UX-1370-a-track-is-verified-whatever-agent-ran-it.md)
- [UX-1369](docs/backlog/scenarios/UX-1369-codex-reviews-the-round-pr-once.md) — [Codex reviews the round PR once at ready, and its findings are answered like holds](docs/backlog/scenarios/UX-1369-codex-reviews-the-round-pr-once.md)
- [UX-1372](docs/backlog/scenarios/UX-1372-a-grown-budget-and-a-retro-proposal-have-standing-answers.md) — [a budget a row's feature grew, and a retro proposal, have standing answers](docs/backlog/scenarios/UX-1372-a-grown-budget-and-a-retro-proposal-have-standing-answers.md)
- [UX-1371](docs/backlog/scenarios/UX-1371-a-thread-session-loads-the-repos-workflow.md) — [a project-thread session loads the repository's agents, skills and hooks](docs/backlog/scenarios/UX-1371-a-thread-session-loads-the-repos-workflow.md)

**docs**

- [UX-1355](docs/backlog/scenarios/UX-1355-five-sentences-say-all-four-pythons-and-the-matrix-is-three.md) — [five sentences say push to main runs "all four" Pythons, and the matrix is three](docs/backlog/scenarios/UX-1355-five-sentences-say-all-four-pythons-and-the-matrix-is-three.md)

<!-- /generated -->

## 0.6.0 — findings that say what to do, and a pool that fits its cgroup (2026-10-07)

Named for the two halves most of the 197 rows went into. Every finding
now publishes the step that answers it and says whether it is new, still
open or gone since the run before (`UX-1256`, `UX-1277`); five sections
that each publish a bound are checked to agree (`UX-1253`); Plane 2's
processes reach the findings (`UX-1255`); and a binary that waits is told
from one that computes, with a per-binary CPU and wall total behind "which
binaries cost this build its time?" (`UX-1247`, `UX-1275`). The page's review
rounds took it from raw keys and floats to keyboard sort, print and Back
(`UX-1140`..`UX-1279`). On the capture side, `--jobserver
auto` reads the cgroup a container agent is capped at, opens its pool
inside that cap and takes tokens back when the jobs outgrow it (`UX-1282`,
`UX-1283`, `UX-1339`), a patched ninja joins the pool (`UX-1336`), and
junctions are first-class: Plane 2 keys a junctioned element by its full
name, `bga blast` prices a junction bump, `cache-logs` reads every
junctioned project and a run rolls up by junction (`UX-1320`, `UX-1321`,
`UX-1325`, `UX-1327`). `bga snapshot -- ./build.sh` captures a build run
through a wrapper script (`UX-1322`), and a pilot kit runs bga in a team's
CI, report-only (`UX-1288`).

**Contract delta:** `analyze/v7` - `by_binary` is one row per binary,
`{binary, cpu_us, wall_us, calls, elements}` ranked by CPU, where it was
a map of binary to calls (`UX-1247`); `analyze/v6` is read, never
written. `bga junction-cost` is renamed `bga variant-cost`, the old name
kept as an unlisted alias (`UX-1327`). A bumped contract makes this cut
`breaking`.

**Upgrade note:** a parser reading `analyze` output's `by_binary` as a map
of binary to calls reads rows now: `{r["binary"]: r["calls"] for r in
doc["by_binary"]}` gives the old shape back. Artifacts `analyze/v6` wrote
still load. Scripts calling `bga junction-cost` keep working.

**Carried findings.** Review 37 (closed-row marker 1264) filed `UX-1332`..
`UX-1334`, all closed before this cut. Walk seed 5
([`walk-seed-5.md`](docs/audits/walk-seed-5.md), on `3e3657a7`) filed
`UX-1341`, closed here, and `UX-1342` - the headline's "top 3" and the
work order name two different triples - which ships open. `UX-1343` ships
open too: the pull-request lane never installs on Python 3.9, which is
how `main`'s 3.9 cell stayed red from `057bc920` until `UX-1340`.

```text state
digest: 482ae001b0f6
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 analyze/v7 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation variant-cost view whatif wrap
```

### What landed

<!-- generated: UX-252 1083→1280 -->
197 scenarios closed (closed-row markers 1083 → 1280).

**contracts**

- [UX-1100](docs/backlog/scenarios/UX-1100-cut-release-0-5-0.md) — [cut release 0.5.0 once the next features are in](docs/backlog/scenarios/UX-1100-cut-release-0-5-0.md)
- [UX-1218](docs/backlog/scenarios/UX-1218-the-verification-log-re-grounds-at-round-159.md) — [the verification log re-grounds at round 159's merge](docs/backlog/scenarios/UX-1218-the-verification-log-re-grounds-at-round-159.md)
- [UX-1278](docs/backlog/scenarios/UX-1278-the-verification-log-re-grounds-at-round-165.md) — [the verification log re-grounds at round 165's merge](docs/backlog/scenarios/UX-1278-the-verification-log-re-grounds-at-round-165.md)
- [UX-1298](docs/backlog/scenarios/UX-1298-compare-publishes-where-its-band-came-from-and-what-it-skipped.md) — [`compare/v2` publishes where its band was read from and how many members it skipped for host](docs/backlog/scenarios/UX-1298-compare-publishes-where-its-band-came-from-and-what-it-skipped.md)
- [UX-1333](docs/backlog/scenarios/UX-1333-the-compare-contract-and-its-schema-prose-omit-the-different-work-verdict.md) — [the `compare/v2` schema description lists four verdicts and the code emits a fifth, `different work`](docs/backlog/scenarios/UX-1333-the-compare-contract-and-its-schema-prose-omit-the-different-work-verdict.md)
- [UX-1344](docs/backlog/scenarios/UX-1344-cut-release-0-6-0.md) — [cut release 0.6.0, breaking](docs/backlog/scenarios/UX-1344-cut-release-0-6-0.md)

**cli**

- [UX-1286](docs/backlog/scenarios/UX-1286-the-gate-reads-kept-bundles-in-place.md) — [the review gate reads its band from the bundles CI kept, without a store on the runner](docs/backlog/scenarios/UX-1286-the-gate-reads-kept-bundles-in-place.md)
- [UX-1295](docs/backlog/scenarios/UX-1295-bundle-export-has-an-anonymize-switch.md) — [`bga bundle --export` has an `--anonymize` switch, so a pilot can share a capture without a Python call](docs/backlog/scenarios/UX-1295-bundle-export-has-an-anonymize-switch.md)
- [UX-1330](docs/backlog/scenarios/UX-1330-a-short-element-name-is-offered-its-junction-qualified-match.md) — [`whatif --element pkgs/gcc-libs.bst` is refused without offering the junction-qualified element it means](docs/backlog/scenarios/UX-1330-a-short-element-name-is-offered-its-junction-qualified-match.md)

**analysis**

- [UX-1138](docs/backlog/scenarios/UX-1138-pinned-is-the-resolved-width-not-an-argv-j1.md) — [every autotools element reads "pinned to -j1", because its install step says so](docs/backlog/scenarios/UX-1138-pinned-is-the-resolved-width-not-an-argv-j1.md)
- [UX-1139](docs/backlog/scenarios/UX-1139-the-costliest-pins-are-named-first.md) — [the capacity finding names whichever pinned elements sort first by name](docs/backlog/scenarios/UX-1139-the-costliest-pins-are-named-first.md)
- [UX-1244](docs/backlog/scenarios/UX-1244-a-capacity-bound-run-reads-scheduler-bound.md) — [a run whose resource floor is its wall reads "scheduler-bound" and is sent to the blast ranking](docs/backlog/scenarios/UX-1244-a-capacity-bound-run-reads-scheduler-bound.md)
- [UX-1245](docs/backlog/scenarios/UX-1245-oversubscription-evidence-reads-slot-occupancy-as-cpu.md) — [utilisation calls full builder slots "High CPU use", and its peak concurrency is always 1](docs/backlog/scenarios/UX-1245-oversubscription-evidence-reads-slot-occupancy-as-cpu.md)
- [UX-1247](docs/backlog/scenarios/UX-1247-the-binary-question-has-no-binary-total.md) — ["Which binaries cost this build its time?" has no per-binary total to answer with](docs/backlog/scenarios/UX-1247-the-binary-question-has-no-binary-total.md)
- [UX-1253](docs/backlog/scenarios/UX-1253-the-page-checks-its-verdicts-agree.md) — [five sections each publish a bound, and nothing checks that they agree](docs/backlog/scenarios/UX-1253-the-page-checks-its-verdicts-agree.md)
- [UX-1255](docs/backlog/scenarios/UX-1255-plane-2-measurements-reach-the-findings.md) — [39,854 Plane 2 processes produce no finding](docs/backlog/scenarios/UX-1255-plane-2-measurements-reach-the-findings.md)
- [UX-1256](docs/backlog/scenarios/UX-1256-every-finding-publishes-its-step.md) — [findings publish facts, and the steps live only in attribution hints and next steps](docs/backlog/scenarios/UX-1256-every-finding-publishes-its-step.md)
- [UX-1263](docs/backlog/scenarios/UX-1263-a-relative-run-path-drops-the-snapshot-and-compare-steps.md) — [a run passed as a relative path keeps the path and drops the snapshot and compare steps](docs/backlog/scenarios/UX-1263-a-relative-run-path-drops-the-snapshot-and-compare-steps.md)
- [UX-1265](docs/backlog/scenarios/UX-1265-the-graph-width-finding-lost-its-total-and-its-capacity-clause.md) — [the graph-width finding lost the total element count and "whatever the capacity" from its title](docs/backlog/scenarios/UX-1265-the-graph-width-finding-lost-its-total-and-its-capacity-clause.md)
- [UX-1266](docs/backlog/scenarios/UX-1266-joint-saving-and-optimization-horizon-name-the-same-set.md) — [joint-saving and optimization-horizon name the same element set on macro_micro](docs/backlog/scenarios/UX-1266-joint-saving-and-optimization-horizon-name-the-same-set.md)
- [UX-1268](docs/backlog/scenarios/UX-1268-a-capacity-bound-run-reads-capacity-matched-demand.md) — [a capacity-bound run reads "capacity matched demand", and the check does not see it](docs/backlog/scenarios/UX-1268-a-capacity-bound-run-reads-capacity-matched-demand.md)
- [UX-1272](docs/backlog/scenarios/UX-1272-the-sizing-card-memory-bound-counts-one-process-per-builder.md) — [the sizing card calls builders x one process's peak "at most", while an element runs many processes at once](docs/backlog/scenarios/UX-1272-the-sizing-card-memory-bound-counts-one-process-per-builder.md)
- [UX-1274](docs/backlog/scenarios/UX-1274-the-builder-sweep-is-drawn-and-reaches-the-graph-width.md) — ["the graph allows 8" is where the sweep stopped, and the page never shows what more builders would buy](docs/backlog/scenarios/UX-1274-the-builder-sweep-is-drawn-and-reaches-the-graph-width.md)
- [UX-1275](docs/backlog/scenarios/UX-1275-a-binary-that-waits-is-told-from-one-that-computes.md) — [the page says 2,300 elements wait rather than compute, and nothing says what they wait in](docs/backlog/scenarios/UX-1275-a-binary-that-waits-is-told-from-one-that-computes.md)
- [UX-1277](docs/backlog/scenarios/UX-1277-a-finding-says-whether-it-is-new-since-the-baseline.md) — [findings do not say whether they are new, still open or gone since the run before](docs/backlog/scenarios/UX-1277-a-finding-says-whether-it-is-new-since-the-baseline.md)
- [UX-1285](docs/backlog/scenarios/UX-1285-the-band-mixes-runs-from-different-hosts.md) — [the band a review build is judged against mixes runs from different hosts](docs/backlog/scenarios/UX-1285-the-band-mixes-runs-from-different-hosts.md)
- [UX-1321](docs/backlog/scenarios/UX-1321-blast-prices-a-junction-bump.md) — [`bga blast` on a junction, or a path inside a junctioned project, says it rebuilds nothing](docs/backlog/scenarios/UX-1321-blast-prices-a-junction-bump.md)
- [UX-1323](docs/backlog/scenarios/UX-1323-a-comparison-of-different-work-is-not-a-verdict.md) — [`compare` calls two incremental runs that rebuilt different elements IMPROVED, and the cold-then-incremental refusal names no next step](docs/backlog/scenarios/UX-1323-a-comparison-of-different-work-is-not-a-verdict.md)
- [UX-1324](docs/backlog/scenarios/UX-1324-a-builders-recommendation-needs-more-elements-than-builders.md) — [A run that rebuilt one element recommends `--builders 1` because memory binds, while saying memory fits 15.7 GB](docs/backlog/scenarios/UX-1324-a-builders-recommendation-needs-more-elements-than-builders.md)
- [UX-1325](docs/backlog/scenarios/UX-1325-cache-logs-reads-every-project-a-junction-brings-in.md) — [`bga cache-logs PROJECT` reads only the top project's logs and says nothing about the junctioned projects beside them](docs/backlog/scenarios/UX-1325-cache-logs-reads-every-project-a-junction-brings-in.md)
- [UX-1326](docs/backlog/scenarios/UX-1326-the-structural-questions-answer-before-the-first-capture.md) — [`bga blast --no-cost` refuses without a snapshot, though `bst show` holds everything it needs](docs/backlog/scenarios/UX-1326-the-structural-questions-answer-before-the-first-capture.md)
- [UX-1327](docs/backlog/scenarios/UX-1327-a-run-rolls-up-by-junction.md) — [No report section answers which junction's elements cost the most, and `junction-cost` is about variants](docs/backlog/scenarios/UX-1327-a-run-rolls-up-by-junction.md)

**capture**

- [UX-1182](docs/backlog/scenarios/UX-1182-a-synthetic-example-runs-hundreds-of-fake-binaries.md) — [a synthetic example runs hundreds of fake binaries per element, drawn from named distributions](docs/backlog/scenarios/UX-1182-a-synthetic-example-runs-hundreds-of-fake-binaries.md)
- [UX-1183](docs/backlog/scenarios/UX-1183-a-traced-element-s-binaries-reach-the-page.md) — [a traced element's binaries reach the page whole or counted](docs/backlog/scenarios/UX-1183-a-traced-element-s-binaries-reach-the-page.md)
- [UX-1205](docs/backlog/scenarios/UX-1205-a-real-capture-of-fake-sleeping-binaries-under.md) — [a real capture of fake sleeping binaries under the LD_PRELOAD hook](docs/backlog/scenarios/UX-1205-a-real-capture-of-fake-sleeping-binaries-under.md)
- [UX-1240](docs/backlog/scenarios/UX-1240-the-plane2-report-reads-a-large-log-lean.md) — [the Plane 2 report holds a large log's opened paths as strings in sets and parses every record twice over](docs/backlog/scenarios/UX-1240-the-plane2-report-reads-a-large-log-lean.md)
- [UX-1241](docs/backlog/scenarios/UX-1241-a-sandbox-writes-an-opened-path-once.md) — [every process of a sandbox writes every path it opened, so a C++ element's log repeats the same headers hundreds of times](docs/backlog/scenarios/UX-1241-a-sandbox-writes-an-opened-path-once.md)
- [UX-1242](docs/backlog/scenarios/UX-1242-the-process-records-wait-for-the-fold-packed.md) — [the Plane 2 report holds every process record as a dict until the fold, 1,232 bytes each](docs/backlog/scenarios/UX-1242-the-process-records-wait-for-the-fold-packed.md)
- [UX-1134](docs/backlog/scenarios/UX-1134-auto-oom-kills-a-memory-bound-giant-with-no-plan.md) — [`--jobserver auto` with no plan widens a memory-bound giant into the OOM killer](docs/backlog/scenarios/UX-1134-auto-oom-kills-a-memory-bound-giant-with-no-plan.md)
- [UX-1287](docs/backlog/scenarios/UX-1287-doctor-names-the-c-compiler-the-capture-needs.md) — [`bga doctor` names the C compiler the capture compiles its hook with](docs/backlog/scenarios/UX-1287-doctor-names-the-c-compiler-the-capture-needs.md)
- [UX-1301](docs/backlog/scenarios/UX-1301-four-capture-flags-appear-in-no-help-under-a-heading-that-says-they-do.md) — [four capture flags appear in no `--help`, under a heading that says they do](docs/backlog/scenarios/UX-1301-four-capture-flags-appear-in-no-help-under-a-heading-that-says-they-do.md)
- [UX-1302](docs/backlog/scenarios/UX-1302-bga-snapshot-refuses-the-per-element-jobserver-and-capture-log-flags-capture-run.md) — [`bga snapshot` refuses the per-element jobserver and capture-log flags `capture run` takes, and no doc says so](docs/backlog/scenarios/UX-1302-bga-snapshot-refuses-the-per-element-jobserver-and-capture-log-flags-capture-run.md)
- [UX-1304](docs/backlog/scenarios/UX-1304-bga-jobserver-env-is-validated-and-recorded-and-no-sandbox-ever-reads-it.md) — [`bga-jobserver-env` is validated and recorded, and no sandbox ever reads it](docs/backlog/scenarios/UX-1304-bga-jobserver-env-is-validated-and-recorded-and-no-sandbox-ever-reads-it.md)
- [UX-1311](docs/backlog/scenarios/UX-1311-a-junctioned-elements-jobserver-annotation-never-reaches-the-shim.md) — [a junctioned element's jobserver annotation never reaches the shim](docs/backlog/scenarios/UX-1311-a-junctioned-elements-jobserver-annotation-never-reaches-the-shim.md)
- [UX-1312](docs/backlog/scenarios/UX-1312-jobserver-auth-override-reads-its-groups-from-a-file-for-capture-run-and-snapshot.md) — [`--jobserver-auth-override` takes only inline groups, and real element names are long junction-relative paths](docs/backlog/scenarios/UX-1312-jobserver-auth-override-reads-its-groups-from-a-file-for-capture-run-and-snapshot.md)
- [UX-1320](docs/backlog/scenarios/UX-1320-plane-2-keys-a-junctioned-element-by-its-full-name.md) — [Plane 2 keys a junctioned element by its full name, not the short name the shim keeps](docs/backlog/scenarios/UX-1320-plane-2-keys-a-junctioned-element-by-its-full-name.md)
- [UX-1322](docs/backlog/scenarios/UX-1322-a-build-run-through-a-wrapper-script-is-captured.md) — [`bga snapshot -- ./build.sh` ends in a Python traceback; a project built through a wrapper cannot be captured](docs/backlog/scenarios/UX-1322-a-build-run-through-a-wrapper-script-is-captured.md)
- [UX-1328](docs/backlog/scenarios/UX-1328-doctor-counts-what-junctions-stage.md) — [`bga doctor` warns every project whose toolchain arrives through a junction to run bga's own example scripts](docs/backlog/scenarios/UX-1328-doctor-counts-what-junctions-stage.md)
- [UX-1331](docs/backlog/scenarios/UX-1331-doctor-points-at-the-error-where-it-prints-it.md) — [`doctor` says "read the error below" above the error, and warns about suspend inside a container](docs/backlog/scenarios/UX-1331-doctor-points-at-the-error-where-it-prints-it.md)
- [UX-1315](docs/backlog/scenarios/UX-1315-a-nested-build-can-run-the-ninja-wrapper.md) — [a nested build can run the ninja wrapper](docs/backlog/scenarios/UX-1315-a-nested-build-can-run-the-ninja-wrapper.md)
- [UX-1336](docs/backlog/scenarios/UX-1336-a-patched-ninja-joins-the-jobserver.md) — [a patched ninja joins the jobserver](docs/backlog/scenarios/UX-1336-a-patched-ninja-joins-the-jobserver.md)
- [UX-1337](docs/backlog/scenarios/UX-1337-ctest-cannot-unblock-makes-pool.md) — [ctest cannot unblock make's pool](docs/backlog/scenarios/UX-1337-ctest-cannot-unblock-makes-pool.md)
- [UX-1282](docs/backlog/scenarios/UX-1282-the-memory-gate-reads-the-host-not-the-cgroup.md) — [the memory gate reads the host's memory, not the cgroup a container agent is capped at](docs/backlog/scenarios/UX-1282-the-memory-gate-reads-the-host-not-the-cgroup.md)
- [UX-1283](docs/backlog/scenarios/UX-1283-the-pool-seed-is-handed-out-before-the-memory-gate.md) — [the pool's seed tokens are handed out before the memory gate has a say](docs/backlog/scenarios/UX-1283-the-pool-seed-is-handed-out-before-the-memory-gate.md)
- [UX-1284](docs/backlog/scenarios/UX-1284-a-late-memory-peak-is-under-reserved.md) — [a link step that peaks above every compile before it is reserved at the compile's size](docs/backlog/scenarios/UX-1284-a-late-memory-peak-is-under-reserved.md)
- [UX-1310](docs/backlog/scenarios/UX-1310-the-decision-log-says-which-auth-style-each-element-was-forced-to-and-why.md) — [the decision log says which auth style each element was forced to, and by which switch](docs/backlog/scenarios/UX-1310-the-decision-log-says-which-auth-style-each-element-was-forced-to-and-why.md)
- [UX-1314](docs/backlog/scenarios/UX-1314-the-per-element-cpu-curve-samples-the-sandboxs-processes-not-host-pids-that-share-their-number.md) — [the per-element CPU curve samples the sandbox's processes, not host pids that share their number](docs/backlog/scenarios/UX-1314-the-per-element-cpu-curve-samples-the-sandboxs-processes-not-host-pids-that-share-their-number.md)
- [UX-1339](docs/backlog/scenarios/UX-1339-the-opening-seed-can-exceed-a-cgroup-cap.md) — [the pool's opening width can exceed a cgroup cap, and nothing takes tokens back](docs/backlog/scenarios/UX-1339-the-opening-seed-can-exceed-a-cgroup-cap.md)

**viewer**

- [UX-1136](docs/backlog/scenarios/UX-1136-a-finding-card-prints-null.md) — [a finding card prints the word "null" between its parts](docs/backlog/scenarios/UX-1136-a-finding-card-prints-null.md)
- [UX-1137](docs/backlog/scenarios/UX-1137-the-describe-door-shifts-every-pair.md) — [the block's `?` door takes a grid cell and shifts every term one cell over](docs/backlog/scenarios/UX-1137-the-describe-door-shifts-every-pair.md)
- [UX-1140](docs/backlog/scenarios/UX-1140-a-quantity-in-the-decision-panel-and-provenance-prints.md) — [a quantity in the decision panel and provenance prints as a raw float or byte count](docs/backlog/scenarios/UX-1140-a-quantity-in-the-decision-panel-and-provenance-prints.md)
- [UX-1141](docs/backlog/scenarios/UX-1141-payload-keys-and-enum-values-are-shown-to-readers.md) — [payload keys and enum values are shown to readers as the label](docs/backlog/scenarios/UX-1141-payload-keys-and-enum-values-are-shown-to-readers.md)
- [UX-1142](docs/backlog/scenarios/UX-1142-task-ids-and-repository-paths-reach-reader-text-through.md) — [task ids and repository paths reach reader text through descriptions and notes](docs/backlog/scenarios/UX-1142-task-ids-and-repository-paths-reach-reader-text-through.md)
- [UX-1143](docs/backlog/scenarios/UX-1143-the-capacity-recommendation-lists-its-inputs-and-never-says.md) — [the capacity recommendation lists its inputs and never says what to set](docs/backlog/scenarios/UX-1143-the-capacity-recommendation-lists-its-inputs-and-never-says.md)
- [UX-1144](docs/backlog/scenarios/UX-1144-one-concept-carries-several-names-across-the-page.md) — [one concept carries several names across the page](docs/backlog/scenarios/UX-1144-one-concept-carries-several-names-across-the-page.md)
- [UX-1145](docs/backlog/scenarios/UX-1145-pair-lists-reader-chips-and-the-sticky-header-fail.md) — [pair lists, reader chips and the sticky header fail the compact class](docs/backlog/scenarios/UX-1145-pair-lists-reader-chips-and-the-sticky-header-fail.md)
- [UX-1146](docs/backlog/scenarios/UX-1146-the-decision-the-headline-and-next-steps-say-the.md) — [the decision, the headline and next steps say the same thing three times](docs/backlog/scenarios/UX-1146-the-decision-the-headline-and-next-steps-say-the.md)
- [UX-1147](docs/backlog/scenarios/UX-1147-headings-repeat-their-chapters-question-and-finding-titles-break.md) — [headings repeat their chapter's question and finding titles break sentence case](docs/backlog/scenarios/UX-1147-headings-repeat-their-chapters-question-and-finding-titles-break.md)
- [UX-1148](docs/backlog/scenarios/UX-1148-findings-are-not-listed-in-severity-order.md) — [findings are not listed in severity order](docs/backlog/scenarios/UX-1148-findings-are-not-listed-in-severity-order.md)
- [UX-1149](docs/backlog/scenarios/UX-1149-backticks-and-ascii-arrows-show-as-raw-characters.md) — [backticks and ASCII arrows show as raw characters](docs/backlog/scenarios/UX-1149-backticks-and-ascii-arrows-show-as-raw-characters.md)
- [UX-1150](docs/backlog/scenarios/UX-1150-booleans-and-dashes-stand-in-for-a-verdict.md) — [booleans and dashes stand in for a verdict](docs/backlog/scenarios/UX-1150-booleans-and-dashes-stand-in-for-a-verdict.md)
- [UX-1151](docs/backlog/scenarios/UX-1151-the-plane-2-sections-do-not-lead-with-their.md) — [the Plane 2 sections do not lead with their answer](docs/backlog/scenarios/UX-1151-the-plane-2-sections-do-not-lead-with-their.md)
- [UX-1152](docs/backlog/scenarios/UX-1152-folds-table-tools-and-element-card-links-repeat-what.md) — [folds, table tools and element-card links repeat what is already on screen](docs/backlog/scenarios/UX-1152-folds-table-tools-and-element-card-links-repeat-what.md)
- [UX-1153](docs/backlog/scenarios/UX-1153-six-low-impact-layout-and-glyph-defects-from-the.md) — [six low-impact layout and glyph defects from the view UI review](docs/backlog/scenarios/UX-1153-six-low-impact-layout-and-glyph-defects-from-the.md)
- [UX-1154](docs/backlog/scenarios/UX-1154-print-blanks-inner-folds-and-prints-its-controls.md) — [a print blanks inner folds and prints its controls](docs/backlog/scenarios/UX-1154-print-blanks-inner-folds-and-prints-its-controls.md)
- [UX-1155](docs/backlog/scenarios/UX-1155-accessible-names-repeat-or-omit-the-thing-they-name.md) — [accessible names repeat or omit the thing they name](docs/backlog/scenarios/UX-1155-accessible-names-repeat-or-omit-the-thing-they-name.md)
- [UX-1156](docs/backlog/scenarios/UX-1156-text-still-repeats-across-the-page.md) — [text still repeats across the page](docs/backlog/scenarios/UX-1156-text-still-repeats-across-the-page.md)
- [UX-1157](docs/backlog/scenarios/UX-1157-compact-layout-leaves-four-defects-at-390.md) — [compact layout leaves four defects at 390](docs/backlog/scenarios/UX-1157-compact-layout-leaves-four-defects-at-390.md)
- [UX-1158](docs/backlog/scenarios/UX-1158-filter-and-back-navigation-state-is-not-kept-or-told.md) — [filter and back-navigation state is not kept or told](docs/backlog/scenarios/UX-1158-filter-and-back-navigation-state-is-not-kept-or-told.md)
- [UX-1159](docs/backlog/scenarios/UX-1159-key-paths-and-schema-descriptions-reach-reader-text.md) — [key paths and schema descriptions reach reader text](docs/backlog/scenarios/UX-1159-key-paths-and-schema-descriptions-reach-reader-text.md)
- [UX-1160](docs/backlog/scenarios/UX-1160-the-pointer-travel-instrument-reads-a-content-visibility-placeholder.md) — [the pointer-travel instrument reads a content-visibility placeholder, not page geometry](docs/backlog/scenarios/UX-1160-the-pointer-travel-instrument-reads-a-content-visibility-placeholder.md)
- [UX-1161](docs/backlog/scenarios/UX-1161-print-keeps-residue-the-round-155-print-pass.md) — [print keeps residue the round-155 print pass left](docs/backlog/scenarios/UX-1161-print-keeps-residue-the-round-155-print-pass.md)
- [UX-1162](docs/backlog/scenarios/UX-1162-accessible-names-still-repeat-or-omit-what-they.md) — [accessible names still repeat or omit what they name](docs/backlog/scenarios/UX-1162-accessible-names-still-repeat-or-omit-what-they.md)
- [UX-1163](docs/backlog/scenarios/UX-1163-text-the-page-says-more-than-once-round.md) — [text the page says more than once, round 155's residue](docs/backlog/scenarios/UX-1163-text-the-page-says-more-than-once-round.md)
- [UX-1164](docs/backlog/scenarios/UX-1164-layout-residue-at-1440-and-390-after-ux.md) — [layout residue at 1440 and 390 after UX-1157](docs/backlog/scenarios/UX-1164-layout-residue-at-1440-and-390-after-ux.md)
- [UX-1165](docs/backlog/scenarios/UX-1165-filter-and-link-state-residue-after-ux-1158.md) — [filter and link state residue after UX-1158](docs/backlog/scenarios/UX-1165-filter-and-link-state-residue-after-ux-1158.md)
- [UX-1166](docs/backlog/scenarios/UX-1166-key-paths-and-dashes-still-reach-reader-text.md) — [key paths and dashes still reach reader text](docs/backlog/scenarios/UX-1166-key-paths-and-dashes-still-reach-reader-text.md)
- [UX-1168](docs/backlog/scenarios/UX-1168-the-rails-mark-goes-stale-when-no-section-enters-or-leaves.md) — [the rail's mark goes stale when no section enters or leaves](docs/backlog/scenarios/UX-1168-the-rails-mark-goes-stale-when-no-section-enters-or-leaves.md)
- [UX-1169](docs/backlog/scenarios/UX-1169-accessible-names-after-ux-1162-still-miss-the.md) — [accessible names after UX-1162 still miss the drawings' values and three labels](docs/backlog/scenarios/UX-1169-accessible-names-after-ux-1162-still-miss-the.md)
- [UX-1170](docs/backlog/scenarios/UX-1170-filter-residue-after-ux-1165-and-ux-1163.md) — [filter residue after UX-1165 and UX-1163](docs/backlog/scenarios/UX-1170-filter-residue-after-ux-1165-and-ux-1163.md)
- [UX-1171](docs/backlog/scenarios/UX-1171-layout-residue-at-390-and-forward.md) — [layout residue at 390 and Forward](docs/backlog/scenarios/UX-1171-layout-residue-at-390-and-forward.md)
- [UX-1172](docs/backlog/scenarios/UX-1172-text-residue-after-ux-1166.md) — [text residue after UX-1166](docs/backlog/scenarios/UX-1172-text-residue-after-ux-1166.md)
- [UX-1173](docs/backlog/scenarios/UX-1173-the-parallelism-structure-repeats-ids-labels-and-numbers.md) — [the #parallelism structure repeats ids, labels and numbers](docs/backlog/scenarios/UX-1173-the-parallelism-structure-repeats-ids-labels-and-numbers.md)
- [UX-1175](docs/backlog/scenarios/UX-1175-the-exported-page-ships-indentation.md) — [the exported page ships indentation](docs/backlog/scenarios/UX-1175-the-exported-page-ships-indentation.md)
- [UX-1176](docs/backlog/scenarios/UX-1176-announcements-after-ux-1169-and-ux-1170-do.md) — [announcements after UX-1169 and UX-1170 do not reach a screen reader](docs/backlog/scenarios/UX-1176-announcements-after-ux-1169-and-ux-1170-do.md)
- [UX-1177](docs/backlog/scenarios/UX-1177-jump-and-the-rail-disagree-about-what-a.md) — [Jump and the rail disagree about what a level fold and a preset are, after UX-1173](docs/backlog/scenarios/UX-1177-jump-and-the-rail-disagree-about-what-a.md)
- [UX-1178](docs/backlog/scenarios/UX-1178-layout-and-history-residue-at-390-and-after.md) — [layout and history residue at 390 and after Expand all](docs/backlog/scenarios/UX-1178-layout-and-history-residue-at-390-and-after.md)
- [UX-1179](docs/backlog/scenarios/UX-1179-print-and-find-in-page-lose-content-the.md) — [print and find-in-page lose content the page has](docs/backlog/scenarios/UX-1179-print-and-find-in-page-lose-content-the.md)
- [UX-1180](docs/backlog/scenarios/UX-1180-values-and-console-a-zero-length-ratio-an.md) — [values and console: a zero-length ratio, an epoch as hours, a tooltip-only explanation, a spaced hyphen, seven warnings](docs/backlog/scenarios/UX-1180-values-and-console-a-zero-length-ratio-an.md)
- [UX-1184](docs/backlog/scenarios/UX-1184-the-task-table-s-share-column-says-it.md) — [the task table's share column says it is a share, not a duration](docs/backlog/scenarios/UX-1184-the-task-table-s-share-column-says-it.md)
- [UX-1185](docs/backlog/scenarios/UX-1185-paging-continues-the-ranking-and-the-copy-label.md) — [paging continues the ranking, and the copy label follows the page](docs/backlog/scenarios/UX-1185-paging-continues-the-ranking-and-the-copy-label.md)
- [UX-1186](docs/backlog/scenarios/UX-1186-the-element-task-and-binary-tables-join-focus.md) — [the element, task and binary tables join Focus, Inspect and the jump box](docs/backlog/scenarios/UX-1186-the-element-task-and-binary-tables-join-focus.md)
- [UX-1187](docs/backlog/scenarios/UX-1187-every-element-view-carries-duration-and-level-and.md) — [every element view carries duration and level, and the card lists what an element blocks, bounded](docs/backlog/scenarios/UX-1187-every-element-view-carries-duration-and-level-and.md)
- [UX-1188](docs/backlog/scenarios/UX-1188-the-compare-chapter-states-how-many-elements-moved.md) — [the compare chapter states how many elements moved and offers them as a bounded, filterable table](docs/backlog/scenarios/UX-1188-the-compare-chapter-states-how-many-elements-moved.md)
- [UX-1189](docs/backlog/scenarios/UX-1189-copy-exports-the-filtered-population-not-the-page.md) — [Copy exports the filtered population, not the page](docs/backlog/scenarios/UX-1189-copy-exports-the-filtered-population-not-the-page.md)
- [UX-1190](docs/backlog/scenarios/UX-1190-table-sort-is-keyboard-reachable-shows-its-state.md) — [table sort is keyboard-reachable, shows its state, and ranks the whole population](docs/backlog/scenarios/UX-1190-table-sort-is-keyboard-reachable-shows-its-state.md)
- [UX-1191](docs/backlog/scenarios/UX-1191-a-key-column-matches-exactly-and-a-one.md) — [a key column matches exactly, and a one-op task table says its op once](docs/backlog/scenarios/UX-1191-a-key-column-matches-exactly-and-a-one.md)
- [UX-1192](docs/backlog/scenarios/UX-1192-table-strips-and-the-level-profile-say-their.md) — [table strips and the level profile say their values on hover and survive an outlier](docs/backlog/scenarios/UX-1192-table-strips-and-the-level-profile-say-their.md)
- [UX-1193](docs/backlog/scenarios/UX-1193-the-element-preset-and-the-latent-heavies-section.md) — [the element preset and the latent-heavies section use one population or two names](docs/backlog/scenarios/UX-1193-the-element-preset-and-the-latent-heavies-section.md)
- [UX-1194](docs/backlog/scenarios/UX-1194-op-and-a-duration-threshold-meet-on-the.md) — [op: and a duration threshold meet on the table that holds durations](docs/backlog/scenarios/UX-1194-op-and-a-duration-threshold-meet-on-the.md)
- [UX-1195](docs/backlog/scenarios/UX-1195-the-filter-grammar-matches-what-the-page-shows.md) — [the filter grammar matches what the page shows: a constant column, the displayed word, the column's name](docs/backlog/scenarios/UX-1195-the-filter-grammar-matches-what-the-page-shows.md)
- [UX-1196](docs/backlog/scenarios/UX-1196-a-head-and-tail-fold-prints-copies-and.md) — [a head-and-tail fold prints, copies and jumps to every row it holds, and a short table keeps its sort](docs/backlog/scenarios/UX-1196-a-head-and-tail-fold-prints-copies-and.md)
- [UX-1197](docs/backlog/scenarios/UX-1197-the-rows-shown-bound-holds-across-next-sort.md) — [the Rows-shown bound holds across Next, sort and the link, and a page step and a sort are announced and named](docs/backlog/scenarios/UX-1197-the-rows-shown-bound-holds-across-next-sort.md)
- [UX-1198](docs/backlog/scenarios/UX-1198-focus-shows-the-focused-element-s-row-in.md) — [Focus shows the focused element's row in each keyed table, and a focus link restores the bar](docs/backlog/scenarios/UX-1198-focus-shows-the-focused-element-s-row-in.md)
- [UX-1199](docs/backlog/scenarios/UX-1199-the-element-keyed-tables-declare-their-key-and.md) — [the element-keyed tables declare their key, and by_binary, binary_cost and serial_chains rank and name their quantity](docs/backlog/scenarios/UX-1199-the-element-keyed-tables-declare-their-key-and.md)
- [UX-1200](docs/backlog/scenarios/UX-1200-every-element-card-lists-what-it-blocks-as.md) — [every element card lists what it blocks, as links, with one count](docs/backlog/scenarios/UX-1200-every-element-card-lists-what-it-blocks-as.md)
- [UX-1201](docs/backlog/scenarios/UX-1201-the-compare-table-says-both-in-words-and.md) — [the compare table says 'both' in words and scales negative durations](docs/backlog/scenarios/UX-1201-the-compare-table-says-both-in-words-and.md)
- [UX-1202](docs/backlog/scenarios/UX-1202-plotted-values-reach-a-reader-as-bounded-text.md) — [plotted values reach a reader as bounded text, and an empty status is not mounted at rest](docs/backlog/scenarios/UX-1202-plotted-values-reach-a-reader-as-bounded-text.md)
- [UX-1203](docs/backlog/scenarios/UX-1203-the-rail-s-tools-and-the-pager-read.md) — [the rail's tools and the pager read as one set, and rail Next, Back and the card folds keep their order](docs/backlog/scenarios/UX-1203-the-rail-s-tools-and-the-pager-read.md)
- [UX-1204](docs/backlog/scenarios/UX-1204-the-element-view-uid-box-and-an-opened.md) — [the element-view uid box and an opened SQL paste fit at 390, and views.js and element.js drawings carry titles](docs/backlog/scenarios/UX-1204-the-element-view-uid-box-and-an-opened.md)
- [UX-1206](docs/backlog/scenarios/UX-1206-a-column-s-whole-displayed-name-reads-as.md) — [a column's whole displayed name reads as that column, and a clause not applied says the column is a share](docs/backlog/scenarios/UX-1206-a-column-s-whole-displayed-name-reads-as.md)
- [UX-1207](docs/backlog/scenarios/UX-1207-every-map-table-s-key-column-has-one.md) — [every map table's key column has one name across header, cell label and Copy](docs/backlog/scenarios/UX-1207-every-map-table-s-key-column-has-one.md)
- [UX-1208](docs/backlog/scenarios/UX-1208-at-390-a-rail-link-and-expand-all.md) — [at 390 a rail link and Expand all keep the reader's place for Back](docs/backlog/scenarios/UX-1208-at-390-a-rail-link-and-expand-all.md)
- [UX-1209](docs/backlog/scenarios/UX-1209-the-rail-s-markdown-checkbox-matches-its-13.md) — [the rail's Markdown checkbox matches its 13 px tools](docs/backlog/scenarios/UX-1209-the-rail-s-markdown-checkbox-matches-its-13.md)
- [UX-1210](docs/backlog/scenarios/UX-1210-the-critical-path-s-head-and-tail-stub.md) — [the critical path's head-and-tail stub never sorts, counts or outlives a bound, and the chain drawing shows no stale More](docs/backlog/scenarios/UX-1210-the-critical-path-s-head-and-tail-stub.md)
- [UX-1211](docs/backlog/scenarios/UX-1211-copy-follows-the-order-on-screen.md) — [Copy follows the order on screen](docs/backlog/scenarios/UX-1211-copy-follows-the-order-on-screen.md)
- [UX-1212](docs/backlog/scenarios/UX-1212-focus-heads-its-investigation-and-names-what-the.md) — [Focus heads its investigation and names what the document holds](docs/backlog/scenarios/UX-1212-focus-heads-its-investigation-and-names-what-the.md)
- [UX-1213](docs/backlog/scenarios/UX-1213-a-value-reads-the-same-in-a-card.md) — [a value reads the same in a card, a table, a badge and a sentence](docs/backlog/scenarios/UX-1213-a-value-reads-the-same-in-a-card.md)
- [UX-1214](docs/backlog/scenarios/UX-1214-a-card-s-n-more-blocks-reach-every.md) — [a card's +N more Blocks reach every element it counts](docs/backlog/scenarios/UX-1214-a-card-s-n-more-blocks-reach-every.md)
- [UX-1219](docs/backlog/scenarios/UX-1219-back-after-collapse-all-reopens-what-it-folded.md) — [Back after Collapse all reopens what it folded](docs/backlog/scenarios/UX-1219-back-after-collapse-all-reopens-what-it-folded.md)
- [UX-1220](docs/backlog/scenarios/UX-1220-the-narrow-rail-jump-box-keeps-the-place-read-for.md) — [the narrow rail jump box keeps the place read for Back, as its links do](docs/backlog/scenarios/UX-1220-the-narrow-rail-jump-box-keeps-the-place-read-for.md)
- [UX-1221](docs/backlog/scenarios/UX-1221-back-after-a-card-link-restores-the-card-offset.md) — [Back after a card link restores the card offset](docs/backlog/scenarios/UX-1221-back-after-a-card-link-restores-the-card-offset.md)
- [UX-1222](docs/backlog/scenarios/UX-1222-focus-is-one-step-back.md) — [Focus is one step Back](docs/backlog/scenarios/UX-1222-focus-is-one-step-back.md)
- [UX-1223](docs/backlog/scenarios/UX-1223-returning-to-all-rows-restores-the-chain-order-or.md) — [returning to All rows restores the chain order, or the badge says sorted](docs/backlog/scenarios/UX-1223-returning-to-all-rows-restores-the-chain-order-or.md)
- [UX-1224](docs/backlog/scenarios/UX-1224-a-printed-filtered-table-states-its-filter.md) — [a printed filtered table states its filter](docs/backlog/scenarios/UX-1224-a-printed-filtered-table-states-its-filter.md)
- [UX-1225](docs/backlog/scenarios/UX-1225-a-jump-to-a-binary-lands-on-the-filtered-by-binary.md) — [a jump to a binary lands on the filtered by_binary list](docs/backlog/scenarios/UX-1225-a-jump-to-a-binary-lands-on-the-filtered-by-binary.md)
- [UX-1226](docs/backlog/scenarios/UX-1226-a-card-label-reads-as-its-column-title.md) — [a card label reads as its column title](docs/backlog/scenarios/UX-1226-a-card-label-reads-as-its-column-title.md)
- [UX-1227](docs/backlog/scenarios/UX-1227-the-palette-s-first-arrowdown-lands-on-its-first.md) — [the palette's first ArrowDown lands on its first row](docs/backlog/scenarios/UX-1227-the-palette-s-first-arrowdown-lands-on-its-first.md)
- [UX-1228](docs/backlog/scenarios/UX-1228-a-transitive-downstream-clause-filters-the-elements.md) — [a transitive downstream: clause filters the elements an element blocks, through every level](docs/backlog/scenarios/UX-1228-a-transitive-downstream-clause-filters-the-elements.md)
- [UX-1229](docs/backlog/scenarios/UX-1229-focusing-the-elements-filter-box-after-n-more-is.md) — [focusing the Elements filter box after +N more is measured at 390 for the touch keyboard](docs/backlog/scenarios/UX-1229-focusing-the-elements-filter-box-after-n-more-is.md)
- [UX-1234](docs/backlog/scenarios/UX-1234-a-column-title-a-card-shares-reads-as-the-reader-s-word.md) — [a column title the card shares reads as the reader's word](docs/backlog/scenarios/UX-1234-a-column-title-a-card-shares-reads-as-the-reader-s-word.md)
- [UX-1236](docs/backlog/scenarios/UX-1236-a-bare-downstream-comparison-says-what-it-read.md) — [a bare `downstream > N` says what it read, and `downstream_count > N` is guarded](docs/backlog/scenarios/UX-1236-a-bare-downstream-comparison-says-what-it-read.md)
- [UX-1246](docs/backlog/scenarios/UX-1246-the-capacity-recommendation-names-a-policy-cap-as-cpu.md) — [the capacity recommendation names the host-core cap "CPU" while CPU does not bind](docs/backlog/scenarios/UX-1246-the-capacity-recommendation-names-a-policy-cap-as-cpu.md)
- [UX-1248](docs/backlog/scenarios/UX-1248-a-finding-title-leads-with-its-number-and-stays-short.md) — [finding titles run to 276 characters and bury the number they lead with](docs/backlog/scenarios/UX-1248-a-finding-title-leads-with-its-number-and-stays-short.md)
- [UX-1249](docs/backlog/scenarios/UX-1249-findings-say-each-thing-once-and-info-without-action-folds.md) — [findings name the same elements twice and ten Info findings carry no step](docs/backlog/scenarios/UX-1249-findings-say-each-thing-once-and-info-without-action-folds.md)
- [UX-1250](docs/backlog/scenarios/UX-1250-a-next-step-command-names-the-run-by-its-snapshot.md) — [next-step commands carry a 100-character absolute run path](docs/backlog/scenarios/UX-1250-a-next-step-command-names-the-run-by-its-snapshot.md)
- [UX-1251](docs/backlog/scenarios/UX-1251-the-floors-drawing-labels-collide-on-a-narrow-segment.md) — [the floors drawing's labels overprint each other when the chain segment is narrow](docs/backlog/scenarios/UX-1251-the-floors-drawing-labels-collide-on-a-narrow-segment.md)
- [UX-1252](docs/backlog/scenarios/UX-1252-all-clear-counters-are-one-sentence-and-values-keep-separators.md) — [zero counters take a row each, counts lose their separators, and an absence names the wrong series](docs/backlog/scenarios/UX-1252-all-clear-counters-are-one-sentence-and-values-keep-separators.md)
- [UX-1254](docs/backlog/scenarios/UX-1254-an-agent-sizing-card-for-the-capacity-operator.md) — [the capacity operator assembles a sizing answer from five sections](docs/backlog/scenarios/UX-1254-an-agent-sizing-card-for-the-capacity-operator.md)
- [UX-1257](docs/backlog/scenarios/UX-1257-the-compare-chapter-leads-with-the-delta.md) — ["What changed since last time?" has an empty lead, and the first screen never says the delta](docs/backlog/scenarios/UX-1257-the-compare-chapter-leads-with-the-delta.md)
- [UX-1258](docs/backlog/scenarios/UX-1258-the-capacity-bound-first-action-has-no-why-disclosure.md) — [the capacity-bound first action row has no numbered "Why #1" disclosure](docs/backlog/scenarios/UX-1258-the-capacity-bound-first-action-has-no-why-disclosure.md)
- [UX-1261](docs/backlog/scenarios/UX-1261-the-binary-cost-answer-names-a-binary-its-first-page-does-not-show.md) — [#binary_cost's answer sentence names `make` over a pair table whose first page does not show make](docs/backlog/scenarios/UX-1261-the-binary-cost-answer-names-a-binary-its-first-page-does-not-show.md)
- [UX-1267](docs/backlog/scenarios/UX-1267-ranked-element-cards-never-show-the-map-rows.md) — [ranked element cards never show the map rows ("On the path")](docs/backlog/scenarios/UX-1267-ranked-element-cards-never-show-the-map-rows.md)
- [UX-1269](docs/backlog/scenarios/UX-1269-one-quantity-under-four-names-on-the-capacity-page.md) — [one wait quantity carries four names, and two glosses contradict their source](docs/backlog/scenarios/UX-1269-one-quantity-under-four-names-on-the-capacity-page.md)
- [UX-1270](docs/backlog/scenarios/UX-1270-an-all-clear-group-keeps-a-no-that-answers.md) — [the all-clear group is labelled "None" and swallows a "no" or a 0 ms that answers the question](docs/backlog/scenarios/UX-1270-an-all-clear-group-keeps-a-no-that-answers.md)
- [UX-1271](docs/backlog/scenarios/UX-1271-a-finding-step-hands-its-command-over-as-a-command.md) — [a finding's Next line runs its command into prose, with no copy control, and the High step names enum words](docs/backlog/scenarios/UX-1271-a-finding-step-hands-its-command-over-as-a-command.md)
- [UX-1273](docs/backlog/scenarios/UX-1273-the-ready-queue-question-asks-what-it-does-not-count.md) — ["How much work was waiting to start?" excludes work waiting for a builder, so a capacity-bound run reads 1% queued](docs/backlog/scenarios/UX-1273-the-ready-queue-question-asks-what-it-does-not-count.md)
- [UX-1276](docs/backlog/scenarios/UX-1276-a-saving-is-priced-in-agent-hours-a-day.md) — [every saving is in build seconds, and the lead asks what it is worth to the team](docs/backlog/scenarios/UX-1276-a-saving-is-priced-in-agent-hours-a-day.md)
- [UX-1279](docs/backlog/scenarios/UX-1279-a-sort-button-names-what-pressing-it-does.md) — [a sort button's name says what pressing it does, not "sort: By binary"](docs/backlog/scenarios/UX-1279-a-sort-button-names-what-pressing-it-does.md)

**guards**

- [UX-1167](docs/backlog/scenarios/UX-1167-the-page-has-255-b-of-its-150.md) — [the page has 255 B of its 150,000 B budget left, and every viewer row now pays with cuts](docs/backlog/scenarios/UX-1167-the-page-has-255-b-of-its-150.md)
- [UX-1174](docs/backlog/scenarios/UX-1174-the-page-size-guard-subtracts-the-embedded-data.md) — [the page-size guard subtracts the embedded data's characters, not its bytes](docs/backlog/scenarios/UX-1174-the-page-size-guard-subtracts-the-embedded-data.md)
- [UX-1181](docs/backlog/scenarios/UX-1181-two-page-half-instruments-disagree-by-169-b.md) — [two page-half instruments disagree by 169 B, and two tests still count characters](docs/backlog/scenarios/UX-1181-two-page-half-instruments-disagree-by-169-b.md)
- [UX-1215](docs/backlog/scenarios/UX-1215-a-back-pushing-browser-guard-runs-on-a.md) — [a Back-pushing browser guard runs on a fresh history](docs/backlog/scenarios/UX-1215-a-back-pushing-browser-guard-runs-on-a.md)
- [UX-1216](docs/backlog/scenarios/UX-1216-the-store-trend-comparison-band-and-element-history.md) — [the store trend, comparison band and element history drawings are on a built test page](docs/backlog/scenarios/UX-1216-the-store-trend-comparison-band-and-element-history.md)
- [UX-1217](docs/backlog/scenarios/UX-1217-a-browser-guard-leaves-no-preference-behind-in.md) — [a browser guard leaves no preference behind in the worker's shared Chrome](docs/backlog/scenarios/UX-1217-a-browser-guard-leaves-no-preference-behind-in.md)
- [UX-1230](docs/backlog/scenarios/UX-1230-the-badge-s-all-n-matched-arm-and-the-said-back.md) — [the badge's all-N-matched arm and the said-back clause's owned-words rule have a mutation that reddens them](docs/backlog/scenarios/UX-1230-the-badge-s-all-n-matched-arm-and-the-said-back.md)
- [UX-1232](docs/backlog/scenarios/UX-1232-the-hang-guard-s-sleeper-does-not-take-49-9-s-of.md) — [the hang guard's sleeper does not take 49.9 s of wall at 2.05 s of user](docs/backlog/scenarios/UX-1232-the-hang-guard-s-sleeper-does-not-take-49-9-s-of.md)
- [UX-1233](docs/backlog/scenarios/UX-1233-the-page-budget-is-raised-to-165-000-b.md) — [the page budget is raised to 165,000 B for round 161's eleven viewer rows](docs/backlog/scenarios/UX-1233-the-page-budget-is-raised-to-165-000-b.md)
- [UX-1235](docs/backlog/scenarios/UX-1235-a-binary-jump-lands-below-the-stuck-tools-at-every-width.md) — [a binary jump lands below the stuck tools, at every width, with the rail open](docs/backlog/scenarios/UX-1235-a-binary-jump-lands-below-the-stuck-tools-at-every-width.md)
- [UX-1260](docs/backlog/scenarios/UX-1260-the-binary-jump-landing-guard-misses-1440-rail-open.md) — [the binary-jump landing is unguarded at 1440 with the rail open, and UX-1236's several-candidates branch has no page](docs/backlog/scenarios/UX-1260-the-binary-jump-landing-guard-misses-1440-rail-open.md)
- [UX-1262](docs/backlog/scenarios/UX-1262-no-page-guard-has-rendered-a-comparison-from-an-exported-page.md) — [`pages.export_uri` copies only the snapshot, so no page guard has ever rendered a comparison](docs/backlog/scenarios/UX-1262-no-page-guard-has-rendered-a-comparison-from-an-exported-page.md)
- [UX-1264](docs/backlog/scenarios/UX-1264-no-fixture-has-resource-wait-as-its-biggest-wait-category.md) — [no fixture has resource_wait as its biggest wait category, so wait-category's step is unexercised](docs/backlog/scenarios/UX-1264-no-fixture-has-resource-wait-as-its-biggest-wait-category.md)
- [UX-1313](docs/backlog/scenarios/UX-1313-the-dangling-help-scan-reads-a-scratch-file-another-guard-deletes.md) — [the dangling-help scan reads a scratch file another guard deletes mid-run](docs/backlog/scenarios/UX-1313-the-dangling-help-scan-reads-a-scratch-file-another-guard-deletes.md)
- [UX-1338](docs/backlog/scenarios/UX-1338-no-progress-leaks-into-the-next-test.md) — [two snapshot tests leak `BGA_NO_PROGRESS` into whichever test runs next](docs/backlog/scenarios/UX-1338-no-progress-leaks-into-the-next-test.md)
- [UX-1340](docs/backlog/scenarios/UX-1340-the-dev-extra-pins-a-hypothesis-the-3-9-cell-cannot-install.md) — [the dev extra pins a hypothesis the 3.9 cell cannot install, and main has been red since](docs/backlog/scenarios/UX-1340-the-dev-extra-pins-a-hypothesis-the-3-9-cell-cannot-install.md)

**docs**

- [UX-1231](docs/backlog/scenarios/UX-1231-the-styleguide-states-two-rules-a-filtering-link.md) — [the styleguide states two rules: a filtering link moves focus to its filter, an entry naming no View is at the opening View](docs/backlog/scenarios/UX-1231-the-styleguide-states-two-rules-a-filtering-link.md)
- [UX-902](docs/backlog/scenarios/UX-0902-the-showcase-case-file-and-its-two-capture-rule.md) — [a showcase case is two captures, and there is nowhere to put one](docs/backlog/scenarios/UX-0902-the-showcase-case-file-and-its-two-capture-rule.md)
- [UX-1294](docs/backlog/scenarios/UX-1294-changelog-links-resolve-from-the-repo-root.md) — [the CHANGELOG's task links resolve from the repository root](docs/backlog/scenarios/UX-1294-changelog-links-resolve-from-the-repo-root.md)
- [UX-1288](docs/backlog/scenarios/UX-1288-a-pilot-kit-runs-bga-in-a-teams-ci-in-report-only-mode.md) — [a pilot kit runs bga in a team's CI, report-only, from one script](docs/backlog/scenarios/UX-1288-a-pilot-kit-runs-bga-in-a-teams-ci-in-report-only-mode.md)
- [UX-1292](docs/backlog/scenarios/UX-1292-stale-and-retired-doc-pages-are-corrected.md) — [the stale claims the docs audit found are corrected, and the retired stub is removed](docs/backlog/scenarios/UX-1292-stale-and-retired-doc-pages-are-corrected.md)
- [UX-1289](docs/backlog/scenarios/UX-1289-docs-front-door-is-a-router-not-a-round-log.md) — [`docs/README.md` is a one-screen router by job, and the round log moves under `audits/`](docs/backlog/scenarios/UX-1289-docs-front-door-is-a-router-not-a-round-log.md)
- [UX-1293](docs/backlog/scenarios/UX-1293-design-directions-holds-directions-not-round-history.md) — [`design/directions.md` holds the directions in order, and its round history moves to `audits/`](docs/backlog/scenarios/UX-1293-design-directions-holds-directions-not-round-history.md)
- [UX-1299](docs/backlog/scenarios/UX-1299-three-pointers-name-where-the-audit-history-used-to-be.md) — [three pointers name a place in the audit and design history that is no longer there](docs/backlog/scenarios/UX-1299-three-pointers-name-where-the-audit-history-used-to-be.md)
- [UX-1296](docs/backlog/scenarios/UX-1296-the-pilot-guide-states-a-band-threshold-and-an-exit-6-the-kit-does-not-have.md) — [`pilot.md` states a band threshold and an exit-6 behaviour the kit does not have](docs/backlog/scenarios/UX-1296-the-pilot-guide-states-a-band-threshold-and-an-exit-6-the-kit-does-not-have.md)
- [UX-1297](docs/backlog/scenarios/UX-1297-the-pilot-workflow-keeps-no-pull-request-verdict.md) — [the pilot's workflow keeps no pull request's verdict, and its overhead control is in no file](docs/backlog/scenarios/UX-1297-the-pilot-workflow-keeps-no-pull-request-verdict.md)
- [UX-1290](docs/backlog/scenarios/UX-1290-cli-md-is-split-into-commands-contracts-and-viewer.md) — [`cli.md` is split into a command reference, a contracts page and a viewer page, and user switches are separated from internal variables](docs/backlog/scenarios/UX-1290-cli-md-is-split-into-commands-contracts-and-viewer.md)
- [UX-1291](docs/backlog/scenarios/UX-1291-a-sharing-a-capture-guide.md) — [one guide says how to keep, share, anonymise and reload a capture](docs/backlog/scenarios/UX-1291-a-sharing-a-capture-guide.md)
- [UX-1300](docs/backlog/scenarios/UX-1300-the-jobserver-guide-names-every-per-element-switch.md) — [the jobserver guide names every way to keep one element out of `auto` or force its style](docs/backlog/scenarios/UX-1300-the-jobserver-guide-names-every-per-element-switch.md)
- [UX-1303](docs/backlog/scenarios/UX-1303-bga-config-s-hand-edited-keys-have-no-section-saying-what-each-one-does.md) — [`.bga/config`'s hand-edited keys have no section saying what each one does](docs/backlog/scenarios/UX-1303-bga-config-s-hand-edited-keys-have-no-section-saying-what-each-one-does.md)
- [UX-1308](docs/backlog/scenarios/UX-1308-the-graph-owner-has-no-end-to-end-guide.md) — [the graph owner has no end-to-end guide](docs/backlog/scenarios/UX-1308-the-graph-owner-has-no-end-to-end-guide.md)
- [UX-1307](docs/backlog/scenarios/UX-1307-about-twenty-user-facing-flags-are-named-by-no-doc-at-all.md) — [about twenty user-facing flags are named by no doc at all](docs/backlog/scenarios/UX-1307-about-twenty-user-facing-flags-are-named-by-no-doc-at-all.md)
- [UX-1305](docs/backlog/scenarios/UX-1305-a-capture-that-recorded-zero-processes-has-no-troubleshooting-guide.md) — [a capture that recorded zero processes has no troubleshooting guide](docs/backlog/scenarios/UX-1305-a-capture-that-recorded-zero-processes-has-no-troubleshooting-guide.md)
- [UX-1306](docs/backlog/scenarios/UX-1306-no-guide-says-the-run-store-grows-or-how-to-prune-it.md) — [no guide says the run store grows, or how to prune it](docs/backlog/scenarios/UX-1306-no-guide-says-the-run-store-grows-or-how-to-prune-it.md)
- [UX-1329](docs/backlog/scenarios/UX-1329-the-first-commands-are-the-first-thing-help-shows.md) — [The README's real-project install line installs the user's project, and `bga --help` buries doctor, snapshot and view](docs/backlog/scenarios/UX-1329-the-first-commands-are-the-first-thing-help-shows.md)
- [UX-1332](docs/backlog/scenarios/UX-1332-json-contracts-and-the-schema-name-the-old-command-for-variant-cost.md) — [`json-contracts.md` and the `junction-cost/v1` schema still name `bga junction-cost` as the emitter](docs/backlog/scenarios/UX-1332-json-contracts-and-the-schema-name-the-old-command-for-variant-cost.md)
- [UX-1334](docs/backlog/scenarios/UX-1334-four-junction-round-changes-no-guide-names.md) — [wrapper-script capture, `cache-logs` across junctions, doctor's junction check and help's start block are in no guide](docs/backlog/scenarios/UX-1334-four-junction-round-changes-no-guide-names.md)
- [UX-1341](docs/backlog/scenarios/UX-1341-the-release-guide-spells-release-notes-with-positional-markers.md) — [the release guide spells `bga release-notes` with positional markers the CLI refuses](docs/backlog/scenarios/UX-1341-the-release-guide-spells-release-notes-with-positional-markers.md)

<!-- /generated -->

## 0.5.0 — the tool prices its own cost and the jobserver (2026-09-29)

Named for what the tree now says about itself. The snapshot records what
`bga` itself cost after the build (`tail/v1`, `UX-1078`); `bga compare`
and `bga view` read each side's published analysis instead of analysing
both runs again, and `--reanalyse` forces the old path (`UX-1073`).
Round 152's jobserver work is what a user meets first: `bga analyze`
now recommends a builder count and a pool size from a capture, with the
next token going to the critical path (`UX-1005`), and qualifies its
`--jobserver auto` advice by the capture's memory, because widening a
memory-bound giant on the default kills it in the OOM killer
(`UX-1134`). `bga junction-cost` prices N separate CI builds against one
junctioned invocation (`UX-904`), and `bga bundle --load` takes a
directory tree of bundles, all or none, so a store can be rebuilt from
what CI kept (`UX-900`).

**Contract delta:** two new contracts, `tail/v1` - what bga itself
costs after the build, written beside each snapshot (`UX-1078`) - and
`junction-cost/v1` - N variant builds priced against one junctioned
invocation, printed by the new `bga junction-cost` (`UX-904`) - which
makes this cut `extending`.

**Upgrade note:** none. `tail/v1` and `junction-cost/v1` are new files
beside the old ones; `--reanalyse` and `bundle --load DIR` are new
spellings, nothing was removed or renamed.

**Carried findings.** Review 28 (closed-row marker 982) filed two
bookkeeping lines and no task file, so it leaves no open row. Walk
seed 4 ([`walk-seed-4.md`](docs/audits/walk-seed-4.md), on `74aa14f2`)
filed `UX-1135`, closed before this cut, and six bookkeeping lines.
`UX-1134`'s memory gate ships with its Graviton reading still open.

```text state
digest: 6157b7b8d5e4
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 junction-cost/v1 plane2/v1 plane2/v2 plane2/v3 sources/v1 store-aggregate/v1 store/v1 sweep/v1 tail/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show junction-cost log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation view whatif wrap
```

### What landed

<!-- generated: UX-252 813→1083 -->
270 scenarios closed (closed-row markers 813 → 1083).

**contracts**

- [UX-838](docs/backlog/scenarios/UX-0838-fan-in-direct-ships-with-no-prose-and-no-guard-can-see-it.md) — [`fan_in[].direct` ships with no prose, and no guard can see it](docs/backlog/scenarios/UX-0838-fan-in-direct-ships-with-no-prose-and-no-guard-can-see-it.md)
- [UX-851](docs/backlog/scenarios/UX-0851-the-jobserver-is-a-capture-option-and-a-snapshot-fact.md) — [the jobserver is a capture option and a snapshot fact](docs/backlog/scenarios/UX-0851-the-jobserver-is-a-capture-option-and-a-snapshot-fact.md)
- [UX-898](docs/backlog/scenarios/UX-0898-a-comparison-class-is-the-host-and-the-build-type.md) — [a comparison class is the host class and the build type together](docs/backlog/scenarios/UX-0898-a-comparison-class-is-the-host-and-the-build-type.md)
- [UX-903](docs/backlog/scenarios/UX-0903-a-variant-is-a-second-axis-under-the-build-type.md) — [a variant is a second axis under the build type, and nothing records it](docs/backlog/scenarios/UX-0903-a-variant-is-a-second-axis-under-the-build-type.md)
- [UX-1031](docs/backlog/scenarios/UX-1031-every-growing-sequence-is-declared-in-the-schema.md) — [every list and data-keyed map in the payload is declared, with whether it grows](docs/backlog/scenarios/UX-1031-every-growing-sequence-is-declared-in-the-schema.md)
- [UX-1101](docs/backlog/scenarios/UX-1101-the-verification-log-is-re-grounded-at-a-shared-merge.md) — [the verification log is re-grounded at a shared merge](docs/backlog/scenarios/UX-1101-the-verification-log-is-re-grounded-at-a-shared-merge.md)
- [UX-1060](docs/backlog/scenarios/UX-1060-every-exported-value-path-declares-what-it-discloses.md) — [every exported value path declares what it discloses](docs/backlog/scenarios/UX-1060-every-exported-value-path-declares-what-it-discloses.md)
- [UX-1070](docs/backlog/scenarios/UX-1070-the-disclosure-policy-names-what-the-producer-writes.md) — [the disclosure policy names what the producer writes](docs/backlog/scenarios/UX-1070-the-disclosure-policy-names-what-the-producer-writes.md)
- [UX-1103](docs/backlog/scenarios/UX-1103-the-verification-log-and-the-loop-ceiling-re-ground-at-the-298-300-merge.md) — [the verification log and the loop ceiling re-ground at the #298/#300 merge](docs/backlog/scenarios/UX-1103-the-verification-log-and-the-loop-ceiling-re-ground-at-the-298-300-merge.md)
- [UX-1123](docs/backlog/scenarios/UX-1123-the-verification-log-re-grounds-at-round-151.md) — [the verification log re-grounds at round 151's merge](docs/backlog/scenarios/UX-1123-the-verification-log-re-grounds-at-round-151.md)
- [UX-1131](docs/backlog/scenarios/UX-1131-the-schema-count-says-ten-and-bga-schema-prints-nine.md) — [`docs/README.md` counts ten printable contracts and `bga --schema` prints nine](docs/backlog/scenarios/UX-1131-the-schema-count-says-ten-and-bga-schema-prints-nine.md)
- [UX-1133](docs/backlog/scenarios/UX-1133-the-verification-log-re-grounds-at-round-152.md) — [round 152's architecture.md edits get their verification-log entry](docs/backlog/scenarios/UX-1133-the-verification-log-re-grounds-at-round-152.md)

**cli**

- [UX-1036](docs/backlog/scenarios/UX-1036-the-export-message-prints-a-double-period.md) — [`bga view --export` prints a double period before its timeline hint](docs/backlog/scenarios/UX-1036-the-export-message-prints-a-double-period.md)
- [UX-1038](docs/backlog/scenarios/UX-1038-cli-output-prints-parenthesised-plurals.md) — [CLI output prints `(s)` plurals where the count is known](docs/backlog/scenarios/UX-1038-cli-output-prints-parenthesised-plurals.md)
- [UX-1077](docs/backlog/scenarios/UX-1077-the-tail-and-the-view-say-what-they-are-doing.md) — [the snapshot tail and bga view run minutes of work with no progress and no timing](docs/backlog/scenarios/UX-1077-the-tail-and-the-view-say-what-they-are-doing.md)
- [UX-1064](docs/backlog/scenarios/UX-1064-a-pseudonym-in-any-text-resolves-back-to-the-real-name.md) — [a pseudonym in any text resolves back to the real name](docs/backlog/scenarios/UX-1064-a-pseudonym-in-any-text-resolves-back-to-the-real-name.md)

**analysis**

- [UX-827](docs/backlog/scenarios/UX-0827-the-distribution-twin-draws-five-of-sixteen-published-marks-and-no-mean.md) — [the distribution twin draws five of sixteen published marks, and no mean](docs/backlog/scenarios/UX-0827-the-distribution-twin-draws-five-of-sixteen-published-marks-and-no-mean.md)
- [UX-826](docs/backlog/scenarios/UX-0826-five-bare-task-ids-and-a-pipe-delimited-task-key-reach-the-reader.md) — [five bare task ids and a pipe-delimited task key reach the reader](docs/backlog/scenarios/UX-0826-five-bare-task-ids-and-a-pipe-delimited-task-key-reach-the-reader.md)
- [UX-823](docs/backlog/scenarios/UX-0823-the-intervals-from-column-renders-a-monotonic-epoch-as-a-duration.md) — [the intervals' From column renders a monotonic epoch as a duration](docs/backlog/scenarios/UX-0823-the-intervals-from-column-renders-a-monotonic-epoch-as-a-duration.md)
- [UX-817](docs/backlog/scenarios/UX-0817-the-join-calls-a-zero-rebuilt-run-an-attribution-failure.md) — [the join calls a zero-rebuilt run an attribution failure](docs/backlog/scenarios/UX-0817-the-join-calls-a-zero-rebuilt-run-an-attribution-failure.md)
- [UX-833](docs/backlog/scenarios/UX-0833-a-declared-source-kind-map-for-custom-source-plugins.md) — [a declared source-kind map for custom source plugins](docs/backlog/scenarios/UX-0833-a-declared-source-kind-map-for-custom-source-plugins.md)
- [UX-830](docs/backlog/scenarios/UX-0830-the-serial-chains-ranked-not-the-longest-one.md) — [the serial chains, ranked, not the longest one](docs/backlog/scenarios/UX-0830-the-serial-chains-ranked-not-the-longest-one.md)
- [UX-847](docs/backlog/scenarios/UX-0847-the-token-ledger-lands-in-plane-2-and-the-page.md) — [the token ledger lands in Plane 2 and the page](docs/backlog/scenarios/UX-0847-the-token-ledger-lands-in-plane-2-and-the-page.md)
- [UX-861](docs/backlog/scenarios/UX-0861-a-builder-count-above-the-hosts-cores-is-never-recommended-verbatim.md) — [a builder count above the host's cores is never recommended verbatim](docs/backlog/scenarios/UX-0861-a-builder-count-above-the-hosts-cores-is-never-recommended-verbatim.md)
- [UX-860](docs/backlog/scenarios/UX-0860-swap-is-a-finding-not-a-word-in-a-cpu-sentence.md) — [swap is a finding, not a word in a CPU sentence](docs/backlog/scenarios/UX-0860-swap-is-a-finding-not-a-word-in-a-cpu-sentence.md)
- [UX-891](docs/backlog/scenarios/UX-0891-the-certified-floors-never-divide-by-the-machines-cores.md) — [the certified floors never divide by the machine's cores](docs/backlog/scenarios/UX-0891-the-certified-floors-never-divide-by-the-machines-cores.md)
- [UX-899](docs/backlog/scenarios/UX-0899-the-seconds-slower-gate-needs-a-band-not-a-pair.md) — ["this PR made the build N seconds slower" needs a band, not a pair](docs/backlog/scenarios/UX-0899-the-seconds-slower-gate-needs-a-band-not-a-pair.md)
- [UX-1073](docs/backlog/scenarios/UX-1073-compare-reads-the-published-analyses.md) — [compare reads each side's published analysis instead of analyzing both runs again](docs/backlog/scenarios/UX-1073-compare-reads-the-published-analyses.md)
- [UX-1074](docs/backlog/scenarios/UX-1074-reachability-is-one-bitset-closure-per-graph.md) — [graph reachability is materialised as sets, five times per analysis](docs/backlog/scenarios/UX-1074-reachability-is-one-bitset-closure-per-graph.md)
- [UX-1106](docs/backlog/scenarios/UX-1106-blast-radius-sums-durations-off-the-bitset.md) — [blast radius decodes every element's downstream set to sum durations over it](docs/backlog/scenarios/UX-1106-blast-radius-sums-durations-off-the-bitset.md)
- [UX-1012](docs/backlog/scenarios/UX-1012-the-report-says-which-elements-drew-from-the-jobserver.md) — [the report says which elements drew from the jobserver, not only which were offered it](docs/backlog/scenarios/UX-1012-the-report-says-which-elements-drew-from-the-jobserver.md)
- [UX-1008](docs/backlog/scenarios/UX-1008-a-consumer-with-no-width-promise-is-named.md) — [a consumer with no width promise is named, not silently oversubscribing](docs/backlog/scenarios/UX-1008-a-consumer-with-no-width-promise-is-named.md)
- [UX-904](docs/backlog/scenarios/UX-0904-separate-invocations-or-one-junctioned-build.md) — [nothing prices N separate CI builds against one junctioned invocation](docs/backlog/scenarios/UX-0904-separate-invocations-or-one-junctioned-build.md)
- [UX-1005](docs/backlog/scenarios/UX-1005-bga-recommends-builders-and-pool-size-from-a-capture.md) — [bga recommends a builder count and a pool size from a capture, and the critical path gets the next token](docs/backlog/scenarios/UX-1005-bga-recommends-builders-and-pool-size-from-a-capture.md)
- [UX-1135](docs/backlog/scenarios/UX-1135-the-joint-saving-compares-against-each-elements-own-saving.md) — [the joint saving compares against each element's own saving, not the horizon's steps](docs/backlog/scenarios/UX-1135-the-joint-saving-compares-against-each-elements-own-saving.md)

**capture**

- [UX-841](docs/backlog/scenarios/UX-0841-the-tracers-fifo-lifecycle-is-guarded-and-the-auth-style-follows-make.md) — [the tracer's FIFO lifecycle is guarded, and the auth style follows `make`](docs/backlog/scenarios/UX-0841-the-tracers-fifo-lifecycle-is-guarded-and-the-auth-style-follows-make.md)
- [UX-845](docs/backlog/scenarios/UX-0845-the-pool-follows-the-machine-not-the-load-average.md) — [the pool follows the machine, not the load average](docs/backlog/scenarios/UX-0845-the-pool-follows-the-machine-not-the-load-average.md)
- [UX-842](docs/backlog/scenarios/UX-0842-a-pinned-element-never-joins-the-jobserver.md) — [a pinned element never joins the jobserver](docs/backlog/scenarios/UX-0842-a-pinned-element-never-joins-the-jobserver.md)
- [UX-843](docs/backlog/scenarios/UX-0843-the-per-kind-environment-table-and-the-ninja-that-cannot-join.md) — [the per-kind environment table, and the ninja that cannot join](docs/backlog/scenarios/UX-0843-the-per-kind-environment-table-and-the-ninja-that-cannot-join.md)
- [UX-848](docs/backlog/scenarios/UX-0848-a-compile-bound-example-is-the-jobservers-evaluation.md) — [a compile-bound example is the jobserver's evaluation](docs/backlog/scenarios/UX-0848-a-compile-bound-example-is-the-jobservers-evaluation.md)
- [UX-846](docs/backlog/scenarios/UX-0846-a-tool-that-will-not-read-the-pipe-holds-tokens-instead.md) — [a tool that will not read the pipe holds tokens instead](docs/backlog/scenarios/UX-0846-a-tool-that-will-not-read-the-pipe-holds-tokens-instead.md)
- [UX-852](docs/backlog/scenarios/UX-0852-outstanding-tokens-are-audited-against-live-processes.md) — [outstanding tokens are audited against live processes](docs/backlog/scenarios/UX-0852-outstanding-tokens-are-audited-against-live-processes.md)
- [UX-849](docs/backlog/scenarios/UX-0849-per-element-proxies-grant-tokens-by-slack.md) — [per-element proxies grant tokens by slack](docs/backlog/scenarios/UX-0849-per-element-proxies-grant-tokens-by-slack.md)
- [UX-850](docs/backlog/scenarios/UX-0850-memory-is-a-second-resource-the-pool-reads.md) — [memory is a second resource the pool reads](docs/backlog/scenarios/UX-0850-memory-is-a-second-resource-the-pool-reads.md)
- [UX-853](docs/backlog/scenarios/UX-0853-the-memory-gate-sums-the-elements-that-run-together.md) — [the memory gate sums the elements that run together](docs/backlog/scenarios/UX-0853-the-memory-gate-sums-the-elements-that-run-together.md)
- [UX-856](docs/backlog/scenarios/UX-0856-the-jobserver-is-a-snapshot-switch.md) — [the jobserver is a snapshot switch](docs/backlog/scenarios/UX-0856-the-jobserver-is-a-snapshot-switch.md)
- [UX-854](docs/backlog/scenarios/UX-0854-a-proxy-token-held-by-a-killed-job-is-audited-too.md) — [a proxy token held by a killed job is audited too](docs/backlog/scenarios/UX-0854-a-proxy-token-held-by-a-killed-job-is-audited-too.md)
- [UX-857](docs/backlog/scenarios/UX-0857-one-long-element-under-a-cap-is-the-servers-shape.md) — [one long element under a cap is the server's shape](docs/backlog/scenarios/UX-0857-one-long-element-under-a-cap-is-the-servers-shape.md)
- [UX-859](docs/backlog/scenarios/UX-0859-a-recipe-that-spends-jobs-joins-the-jobserver-whatever-its-kind.md) — [a recipe that spends `JOBS` joins the jobserver, whatever its kind](docs/backlog/scenarios/UX-0859-a-recipe-that-spends-jobs-joins-the-jobserver-whatever-its-kind.md)
- [UX-865](docs/backlog/scenarios/UX-0865-a-relative-open-is-recorded-against-its-cwd.md) — [a relative open is recorded against its cwd](docs/backlog/scenarios/UX-0865-a-relative-open-is-recorded-against-its-cwd.md)
- [UX-858](docs/backlog/scenarios/UX-0858-the-pool-grows-toward-the-machine-not-its-opening-seed.md) — [the pool grows toward the machine, not its opening seed](docs/backlog/scenarios/UX-0858-the-pool-grows-toward-the-machine-not-its-opening-seed.md)
- [UX-870](docs/backlog/scenarios/UX-0870-the-kinds-read-carries-the-users-own-bst-options-and-says-why-it-failed.md) — [the kinds read carries the user's own bst options and says why it failed](docs/backlog/scenarios/UX-0870-the-kinds-read-carries-the-users-own-bst-options-and-says-why-it-failed.md)
- [UX-871](docs/backlog/scenarios/UX-0871-a-junctioned-element-finds-its-kind.md) — [a junctioned element finds its kind](docs/backlog/scenarios/UX-0871-a-junctioned-element-finds-its-kind.md)
- [UX-869](docs/backlog/scenarios/UX-0869-the-jobserver-fifo-mounts-under-the-bind-destination.md) — [the jobserver FIFO mounts under the bind destination](docs/backlog/scenarios/UX-0869-the-jobserver-fifo-mounts-under-the-bind-destination.md)
- [UX-873](docs/backlog/scenarios/UX-0873-the-target-read-knows-the-subcommands-own-option-arity.md) — [the target read knows the subcommand's own option arity](docs/backlog/scenarios/UX-0873-the-target-read-knows-the-subcommands-own-option-arity.md)
- [UX-872](docs/backlog/scenarios/UX-0872-a-junctioned-example-builds-under-the-mode-in-ci.md) — [a junctioned example builds under the mode in CI](docs/backlog/scenarios/UX-0872-a-junctioned-example-builds-under-the-mode-in-ci.md)
- [UX-875](docs/backlog/scenarios/UX-0875-bga-snapshot-forwards-the-auth-style.md) — [bga snapshot forwards the jobserver auth style](docs/backlog/scenarios/UX-0875-bga-snapshot-forwards-the-auth-style.md)
- [UX-874](docs/backlog/scenarios/UX-0874-the-auth-style-follows-the-make-that-consumes-it.md) — [the jobserver auth style follows the make that consumes it](docs/backlog/scenarios/UX-0874-the-auth-style-follows-the-make-that-consumes-it.md)
- [UX-876](docs/backlog/scenarios/UX-0876-auto-picks-fd-the-style-every-make-accepts.md) — [jobserver auto picks fd, the style every make accepts](docs/backlog/scenarios/UX-0876-auto-picks-fd-the-style-every-make-accepts.md)
- [UX-877](docs/backlog/scenarios/UX-0877-the-downgrade-covers-every-kind-that-injects-makeflags.md) — [the sandbox-make downgrade covers every kind that injects MAKEFLAGS](docs/backlog/scenarios/UX-0877-the-downgrade-covers-every-kind-that-injects-makeflags.md)
- [UX-878](docs/backlog/scenarios/UX-0878-the-lto-link-survives-the-jobserver.md) — the injected jobserver never reaches gcc's lto-wrapper as an fd it can't use
- [UX-879](docs/backlog/scenarios/UX-0879-a-per-element-switch-forces-the-jobserver-auth-style.md) — a per-element switch forces the jobserver auth style, overriding auto
- [UX-880](docs/backlog/scenarios/UX-0880-a-compiler-lto-shim-fills-the-box-without-the-ice.md) — [a compiler-LTO shim fills the box without the gcc-13 ICE](docs/backlog/scenarios/UX-0880-a-compiler-lto-shim-fills-the-box-without-the-ice.md)
- [UX-883](docs/backlog/scenarios/UX-0883-a-preflight-warns-when-lto-meets-a-sub-4-4-make.md) — [a preflight warns when an LTO element meets a sub-4.4 make](docs/backlog/scenarios/UX-0883-a-preflight-warns-when-lto-meets-a-sub-4-4-make.md)
- [UX-881](docs/backlog/scenarios/UX-0881-an-operator-ships-their-own-wrapper-directory.md) — [an operator ships their own wrapper directory for a custom-prefix toolchain](docs/backlog/scenarios/UX-0881-an-operator-ships-their-own-wrapper-directory.md)
- [UX-882](docs/backlog/scenarios/UX-0882-a-public-annotation-sets-the-jobserver-auth-style.md) — [a `public:` annotation sets the jobserver auth style, version-controlled](docs/backlog/scenarios/UX-0882-a-public-annotation-sets-the-jobserver-auth-style.md)
- [UX-888](docs/backlog/scenarios/UX-0888-the-ninja-wrapper-owns-ninjas-j-flag.md) — [the ninja wrapper owns ninja's -j, stripping the recipe's own](docs/backlog/scenarios/UX-0888-the-ninja-wrapper-owns-ninjas-j-flag.md)
- [UX-896](docs/backlog/scenarios/UX-0896-the-caches-capacity-is-invisible-until-it-rebuilds.md) — [the cache's capacity is invisible until it rebuilds](docs/backlog/scenarios/UX-0896-the-caches-capacity-is-invisible-until-it-rebuilds.md)
- [UX-897](docs/backlog/scenarios/UX-0897-transfer-is-seconds-and-never-bytes.md) — [transfer is measured in seconds and never in bytes](docs/backlog/scenarios/UX-0897-transfer-is-seconds-and-never-bytes.md)
- [UX-892](docs/backlog/scenarios/UX-0892-the-per-element-token-record-drops-the-timestamp-it-was-given.md) — [the per-element token record drops the timestamp it was given](docs/backlog/scenarios/UX-0892-the-per-element-token-record-drops-the-timestamp-it-was-given.md)
- [UX-893](docs/backlog/scenarios/UX-0893-cores-busy-is-an-average-over-the-span-not-a-curve.md) — [cores busy is an average over the span, not a curve](docs/backlog/scenarios/UX-0893-cores-busy-is-an-average-over-the-span-not-a-curve.md)
- [UX-894](docs/backlog/scenarios/UX-0894-the-requested-j-is-an-argv-regex-over-three-binaries.md) — [the requested -j is an argv regex over three binaries, not the element's resolved width](docs/backlog/scenarios/UX-0894-the-requested-j-is-an-argv-regex-over-three-binaries.md)
- [UX-907](docs/backlog/scenarios/UX-0907-an-artifacts-weight-has-no-cheap-source.md) — [an artifact's weight has no cheap source](docs/backlog/scenarios/UX-0907-an-artifacts-weight-has-no-cheap-source.md)
- [UX-906](docs/backlog/scenarios/UX-0906-the-jobservers-corner-cases-are-a-register-not-a-memory.md) — [the jobserver's corner cases live in twelve task files and no register](docs/backlog/scenarios/UX-0906-the-jobservers-corner-cases-are-a-register-not-a-memory.md)
- [UX-901](docs/backlog/scenarios/UX-0901-the-jobserver-is-a-subtool-behind-a-boundary.md) — [the jobserver is a subtool behind a boundary](docs/backlog/scenarios/UX-0901-the-jobserver-is-a-subtool-behind-a-boundary.md)
- [UX-1001](docs/backlog/scenarios/UX-1001-ninja-1-13s-client-is-read-by-its-version-not-its-help.md) — [ninja 1.13's jobserver client is read by its version, not its help text](docs/backlog/scenarios/UX-1001-ninja-1-13s-client-is-read-by-its-version-not-its-help.md)
- [UX-1002](docs/backlog/scenarios/UX-1002-a-capture-names-its-physical-cores.md) — [a capture names its physical cores, not only its logical CPUs](docs/backlog/scenarios/UX-1002-a-capture-names-its-physical-cores.md)
- [UX-1003](docs/backlog/scenarios/UX-1003-a-shared-build-root-hides-the-kind-so-make-elements-never-join.md) — [a shared build root hides the element's kind, so fdsdk's make elements never join](docs/backlog/scenarios/UX-1003-a-shared-build-root-hides-the-kind-so-make-elements-never-join.md)
- [UX-1004](docs/backlog/scenarios/UX-1004-the-runner-s-effective-core-count-is-calibrated.md) — [the runner's effective core count is calibrated, not read from nproc](docs/backlog/scenarios/UX-1004-the-runner-s-effective-core-count-is-calibrated.md)
- [UX-1006](docs/backlog/scenarios/UX-1006-a-wrapped-ninja-hands-gcc-a-fifo-not-a-blocking-fd-pair.md) — [a wrapped ninja hands gcc a fifo path, not a blocking fd pair](docs/backlog/scenarios/UX-1006-a-wrapped-ninja-hands-gcc-a-fifo-not-a-blocking-fd-pair.md)
- [UX-884](docs/backlog/scenarios/UX-0884-the-lto-scrub-covers-make-and-autotools-kinds.md) — [the LTO scrub covers make/autotools kinds, not only cmake/meson/cargo](docs/backlog/scenarios/UX-0884-the-lto-scrub-covers-make-and-autotools-kinds.md)
- [UX-1009](docs/backlog/scenarios/UX-1009-the-examples-cannot-stage-their-toolchain-on-aarch64.md) — [the examples cannot stage their toolchain on aarch64](docs/backlog/scenarios/UX-1009-the-examples-cannot-stage-their-toolchain-on-aarch64.md)
- [UX-895](docs/backlog/scenarios/UX-0895-the-captures-own-overhead-is-unmeasured.md) — [the capture's own overhead is unmeasured, so Plane 2 on every build is a guess](docs/backlog/scenarios/UX-0895-the-captures-own-overhead-is-unmeasured.md)
- [UX-905](docs/backlog/scenarios/UX-0905-the-jobserver-has-no-compile-bound-project-at-scale.md) — [the jobserver has no compile-bound project at the scale it is meant for](docs/backlog/scenarios/UX-0905-the-jobserver-has-no-compile-bound-project-at-scale.md)
- [UX-1011](docs/backlog/scenarios/UX-1011-jobserver-auto-pays-three-bst-show-calls-before-the-build.md) — [`--jobserver auto` pays three `bst show` calls before the build](docs/backlog/scenarios/UX-1011-jobserver-auto-pays-three-bst-show-calls-before-the-build.md)
- [UX-1072](docs/backlog/scenarios/UX-1072-the-snapshot-tail-analyzes-the-run-once.md) — [the snapshot tail analyzes the run once, not twice](docs/backlog/scenarios/UX-1072-the-snapshot-tail-analyzes-the-run-once.md)
- [UX-1075](docs/backlog/scenarios/UX-1075-the-raw-log-is-compressed-at-level-six.md) — [the raw Plane 2 log is compressed at gzip level 9, 5x slower than level 6 for 3% size](docs/backlog/scenarios/UX-1075-the-raw-log-is-compressed-at-level-six.md)
- [UX-1076](docs/backlog/scenarios/UX-1076-the-open-paths-are-interned.md) — [the Plane 2 report holds each element's opened paths as separate strings](docs/backlog/scenarios/UX-1076-the-open-paths-are-interned.md)
- [UX-1078](docs/backlog/scenarios/UX-1078-the-snapshot-records-bgas-own-cost.md) — [a snapshot does not record what bga itself cost the build](docs/backlog/scenarios/UX-1078-the-snapshot-records-bgas-own-cost.md)
- [UX-1079](docs/backlog/scenarios/UX-1079-capture-report-reads-opens-from-a-gzipped-log.md) — [`bga capture report` on a gzipped raw log drops every opened path, silently](docs/backlog/scenarios/UX-1079-capture-report-reads-opens-from-a-gzipped-log.md)
- [UX-1080](docs/backlog/scenarios/UX-1080-the-tails-buildstream-calls-are-measured.md) — [the BuildStream calls bga makes around the build have never been timed](docs/backlog/scenarios/UX-1080-the-tails-buildstream-calls-are-measured.md)
- [UX-1082](docs/backlog/scenarios/UX-1082-the-cache-key-set-reads-the-builds-options.md) — [the cache key set is read without the build's own options, and silently](docs/backlog/scenarios/UX-1082-the-cache-key-set-reads-the-builds-options.md)
- [UX-1083](docs/backlog/scenarios/UX-1083-an-equal-key-set-reuses-the-graph.md) — [a build whose key set equals the baseline's reads its graph again](docs/backlog/scenarios/UX-1083-an-equal-key-set-reuses-the-graph.md)
- [UX-1110](docs/backlog/scenarios/UX-1110-the-width-calibration-runs-on-every-pr.md) — [the width calibration runs on every pull request and gates nothing](docs/backlog/scenarios/UX-1110-the-width-calibration-runs-on-every-pr.md)
- [UX-1116](docs/backlog/scenarios/UX-1116-the-hook-is-built-without-warnings.md) — [the LD_PRELOAD hook is built with no warnings and never runs under a sanitizer](docs/backlog/scenarios/UX-1116-the-hook-is-built-without-warnings.md)
- [UX-1117](docs/backlog/scenarios/UX-1117-the-log-parser-has-no-property-tests.md) — [the scheduler-log parser is tested only on the logs someone thought to write](docs/backlog/scenarios/UX-1117-the-log-parser-has-no-property-tests.md)
- [UX-1124](docs/backlog/scenarios/UX-1124-parse-timestamp-reads-the-wrappers-utc-stamp-as-local.md) — [`parse_timestamp` reads the wrapper's UTC stamp as local time](docs/backlog/scenarios/UX-1124-parse-timestamp-reads-the-wrappers-utc-stamp-as-local.md)
- [UX-1007](docs/backlog/scenarios/UX-1007-a-width-promised-through-maxjobs-reads-unknown-kind.md) — [a width promised through MAXJOBS or MAX_JOBS reads unknown_kind](docs/backlog/scenarios/UX-1007-a-width-promised-through-maxjobs-reads-unknown-kind.md)
- [UX-1010](docs/backlog/scenarios/UX-1010-a-second-fixture-for-the-jobservers-breadth-win.md) — [a second fixture for the jobserver's breadth win - one giant, many single-core elements](docs/backlog/scenarios/UX-1010-a-second-fixture-for-the-jobservers-breadth-win.md)
- [UX-1132](docs/backlog/scenarios/UX-1132-new-jobserver-shapes-for-the-default.md) — [three new example shapes and their arm legs test the "safe cap plus auto" default](docs/backlog/scenarios/UX-1132-new-jobserver-shapes-for-the-default.md)
- [UX-1013](docs/backlog/scenarios/UX-1013-admission-ranks-from-buildstreams-own-cached-build-logs.md) — [admission ranks from BuildStream's own cached build logs when bga never captured the project](docs/backlog/scenarios/UX-1013-admission-ranks-from-buildstreams-own-cached-build-logs.md)

**viewer**

- [UX-834](docs/backlog/scenarios/UX-0834-a-disclosure-without-aria-expanded-and-a-link-whose-name-glues-three-values.md) — [a disclosure without aria-expanded, and a link whose name glues three values](docs/backlog/scenarios/UX-0834-a-disclosure-without-aria-expanded-and-a-link-whose-name-glues-three-values.md)
- [UX-825](docs/backlog/scenarios/UX-0825-thirty-seven-raw-section-keys-are-visible-beside-their-headings.md) — [thirty-seven raw section keys are visible beside their headings](docs/backlog/scenarios/UX-0825-thirty-seven-raw-section-keys-are-visible-beside-their-headings.md)
- [UX-822](docs/backlog/scenarios/UX-0822-the-readers-table-repeats-the-header-picker-s-five-labels.md) — [the readers table repeats the header picker's five labels](docs/backlog/scenarios/UX-0822-the-readers-table-repeats-the-header-picker-s-five-labels.md)
- [UX-819](docs/backlog/scenarios/UX-0819-the-export-s-perfetto-handoff-fetches-a-quoted-data-uri.md) — [the export's Perfetto handoff fetches a quoted data: URI](docs/backlog/scenarios/UX-0819-the-export-s-perfetto-handoff-fetches-a-quoted-data-uri.md)
- [UX-828](docs/backlog/scenarios/UX-0828-the-header-spends-14-of-the-viewport-on-a-filesystem-path.md) — [the header spends 14% of the viewport on a filesystem path](docs/backlog/scenarios/UX-0828-the-header-spends-14-of-the-viewport-on-a-filesystem-path.md)
- [UX-831](docs/backlog/scenarios/UX-0831-a-max-jobs-advice-row-is-four-levels-deep.md) — [a max-jobs advice row is four levels deep](docs/backlog/scenarios/UX-0831-a-max-jobs-advice-row-is-four-levels-deep.md)
- [UX-829](docs/backlog/scenarios/UX-0829-five-of-seven-joined-fields-on-the-elements-table-draw-no-column.md) — [five of seven joined fields on the elements table draw no column](docs/backlog/scenarios/UX-0829-five-of-seven-joined-fields-on-the-elements-table-draw-no-column.md)
- [UX-837](docs/backlog/scenarios/UX-0837-structured-js-sits-at-the-ceiling-the-copy-format-preference-moves-out.md) — [structured.js sits at the ceiling; the copy-format preference moves out](docs/backlog/scenarios/UX-0837-structured-js-sits-at-the-ceiling-the-copy-format-preference-moves-out.md)
- [UX-840](docs/backlog/scenarios/UX-0840-the-3e-summary-table-is-one-item-behind-the-bound-it-summarises.md) — [the §3e summary table is one item behind the bound it summarises](docs/backlog/scenarios/UX-0840-the-3e-summary-table-is-one-item-behind-the-bound-it-summarises.md)
- [UX-864](docs/backlog/scenarios/UX-0864-a-one-key-per-item-map-is-a-table-with-filters.md) — [a one-key-per-item map is a table with filters](docs/backlog/scenarios/UX-0864-a-one-key-per-item-map-is-a-table-with-filters.md)
- [UX-862](docs/backlog/scenarios/UX-0862-the-twin-table-hides-on-screen.md) — [the twin table hides on screen](docs/backlog/scenarios/UX-0862-the-twin-table-hides-on-screen.md)
- [UX-863](docs/backlog/scenarios/UX-0863-the-density-strip-ticks-every-mark-its-twin-lists.md) — [the density strip ticks every mark its twin lists](docs/backlog/scenarios/UX-0863-the-density-strip-ticks-every-mark-its-twin-lists.md)
- [UX-868](docs/backlog/scenarios/UX-0868-a-merged-edge-tick-sits-flush-with-its-edge.md) — [a merged edge tick sits flush with its edge](docs/backlog/scenarios/UX-0868-a-merged-edge-tick-sits-flush-with-its-edge.md)
- [UX-921](docs/backlog/scenarios/UX-0921-hidden-findings-keep-live-controls.md) — [hidden findings keep live controls](docs/backlog/scenarios/UX-0921-hidden-findings-keep-live-controls.md)
- [UX-1015](docs/backlog/scenarios/UX-1015-find-in-page-reaches-folded-chapters.md) — [find-in-page reaches text inside a folded chapter](docs/backlog/scenarios/UX-1015-find-in-page-reaches-folded-chapters.md)
- [UX-1016](docs/backlog/scenarios/UX-1016-one-focus-ring-and-a-keyboard-journey.md) — [every focusable control wears one focus ring, and a keyboard journey reaches every chapter](docs/backlog/scenarios/UX-1016-one-focus-ring-and-a-keyboard-journey.md)
- [UX-1017](docs/backlog/scenarios/UX-1017-every-drawing-has-a-name-and-a-data-route.md) — [every drawing has an accessible name and a route to its numbers](docs/backlog/scenarios/UX-1017-every-drawing-has-a-name-and-a-data-route.md)
- [UX-1018](docs/backlog/scenarios/UX-1018-a-chapter-title-outranks-its-section-titles.md) — [a chapter title outranks its section titles in the heading outline](docs/backlog/scenarios/UX-1018-a-chapter-title-outranks-its-section-titles.md)
- [UX-1019](docs/backlog/scenarios/UX-1019-one-concept-one-word-one-control.md) — [one concept is one word and one control on every bga surface](docs/backlog/scenarios/UX-1019-one-concept-one-word-one-control.md)
- [UX-1020](docs/backlog/scenarios/UX-1020-sentence-case-from-a-rendered-string-inventory.md) — [every rendered label is sentence case, and a plural follows its count](docs/backlog/scenarios/UX-1020-sentence-case-from-a-rendered-string-inventory.md)
- [UX-1021](docs/backlog/scenarios/UX-1021-one-door-per-block.md) — [one `?` door per block opens every description in it](docs/backlog/scenarios/UX-1021-one-door-per-block.md)
- [UX-1022](docs/backlog/scenarios/UX-1022-controls-meet-the-target-size.md) — [every control is at least 24x24 CSS px, 44 under a coarse pointer](docs/backlog/scenarios/UX-1022-controls-meet-the-target-size.md)
- [UX-1023](docs/backlog/scenarios/UX-1023-a-compact-size-class.md) — [the page has a compact size class, and compact draws no empty chrome](docs/backlog/scenarios/UX-1023-a-compact-size-class.md)
- [UX-1024](docs/backlog/scenarios/UX-1024-an-absence-is-one-sentence.md) — [an absence is one sentence, and no separator stands beside an empty value](docs/backlog/scenarios/UX-1024-an-absence-is-one-sentence.md)
- [UX-1025](docs/backlog/scenarios/UX-1025-one-disclosure-glyph-pair.md) — [one disclosure glyph pair, and a fold's label names its content](docs/backlog/scenarios/UX-1025-one-disclosure-glyph-pair.md)
- [UX-1026](docs/backlog/scenarios/UX-1026-spacing-comes-from-a-scale.md) — [spacing comes from a 4px scale of tokens](docs/backlog/scenarios/UX-1026-spacing-comes-from-a-scale.md)
- [UX-1027](docs/backlog/scenarios/UX-1027-a-primary-control-grade.md) — [one control per view wears a primary grade](docs/backlog/scenarios/UX-1027-a-primary-control-grade.md)
- [UX-1028](docs/backlog/scenarios/UX-1028-all-rows-draws-past-a-ceiling.md) — ["All rows" draws the whole table past any ceiling](docs/backlog/scenarios/UX-1028-all-rows-draws-past-a-ceiling.md)
- [UX-1029](docs/backlog/scenarios/UX-1029-the-more-reveal-draws-every-name.md) — [the "+N more" reveal draws every name in one run of text](docs/backlog/scenarios/UX-1029-the-more-reveal-draws-every-name.md)
- [UX-1030](docs/backlog/scenarios/UX-1030-a-json-door-draws-a-whole-section.md) — [a "view as JSON" door draws a whole section as one node](docs/backlog/scenarios/UX-1030-a-json-door-draws-a-whole-section.md)
- [UX-1032](docs/backlog/scenarios/UX-1032-the-bound-census-presses-every-step.md) — [the §3k census presses every step control at the largest size class](docs/backlog/scenarios/UX-1032-the-bound-census-presses-every-step.md)
- [UX-1033](docs/backlog/scenarios/UX-1033-form-controls-take-the-type-scale.md) — [form controls take the type scale, not the browser's 13.333px](docs/backlog/scenarios/UX-1033-form-controls-take-the-type-scale.md)
- [UX-1034](docs/backlog/scenarios/UX-1034-reader-chips-print-internal-keys.md) — [reader chips print R1 to R5 inside section headings](docs/backlog/scenarios/UX-1034-reader-chips-print-internal-keys.md)
- [UX-1035](docs/backlog/scenarios/UX-1035-fonts-compute-to-the-two-stacks.md) — [fonts compute to the two declared stacks, not Arial or bare monospace](docs/backlog/scenarios/UX-1035-fonts-compute-to-the-two-stacks.md)
- [UX-1037](docs/backlog/scenarios/UX-1037-a-growing-container-with-no-bounding-control.md) — [26 payload containers grow with the run and no §1 control bounds them](docs/backlog/scenarios/UX-1037-a-growing-container-with-no-bounding-control.md)
- [UX-1042](docs/backlog/scenarios/UX-1042-pointer-travel-is-a-budget.md) — [pointer travel is a budget, measured per journey](docs/backlog/scenarios/UX-1042-pointer-travel-is-a-budget.md)
- [UX-1043](docs/backlog/scenarios/UX-1043-a-sections-controls-sit-together.md) — [a section's fold, door and JSON toggle sit together, at one place](docs/backlog/scenarios/UX-1043-a-sections-controls-sit-together.md)
- [UX-1044](docs/backlog/scenarios/UX-1044-a-chapter-fold-has-one-place-and-one-label.md) — [a chapter's fold sits at one place and says the same thing in the rail and the document](docs/backlog/scenarios/UX-1044-a-chapter-fold-has-one-place-and-one-label.md)
- [UX-1046](docs/backlog/scenarios/UX-1046-the-rail-shows-the-current-chapter-or-every-open-one.md) — [the rail shows the current chapter's sections, or every open chapter's — one rule](docs/backlog/scenarios/UX-1046-the-rail-shows-the-current-chapter-or-every-open-one.md)
- [UX-1047](docs/backlog/scenarios/UX-1047-the-page-h1-names-the-run.md) — [the page's one `h1` is the run, or §6e.1 says it is the wordmark](docs/backlog/scenarios/UX-1047-the-page-h1-names-the-run.md)
- [UX-1048](docs/backlog/scenarios/UX-1048-the-accent-lists-every-job-it-does.md) — [§4 lists every job the accent does, and the fills it takes](docs/backlog/scenarios/UX-1048-the-accent-lists-every-job-it-does.md)
- [UX-1049](docs/backlog/scenarios/UX-1049-one-landed-height-bound-per-size-class.md) — [the landed page has one bound per size class, written once](docs/backlog/scenarios/UX-1049-one-landed-height-bound-per-size-class.md)
- [UX-1050](docs/backlog/scenarios/UX-1050-the-budgets-are-measured-with-both-planes-at-scale.md) — [the volume budgets are measured on a two-plane page at scale](docs/backlog/scenarios/UX-1050-the-budgets-are-measured-with-both-planes-at-scale.md)
- [UX-1051](docs/backlog/scenarios/UX-1051-every-select-wears-a-resting-grade.md) — [every `select` and `input` wears a declared resting appearance](docs/backlog/scenarios/UX-1051-every-select-wears-a-resting-grade.md)
- [UX-1052](docs/backlog/scenarios/UX-1052-the-viewer-js-ships-compressed.md) — [the export carries its viewer JS gzipped, and a guard bounds its bytes](docs/backlog/scenarios/UX-1052-the-viewer-js-ships-compressed.md)
- [UX-1053](docs/backlog/scenarios/UX-1053-a-two-plane-pages-growth-is-bounded-by-section.md) — [a two-plane page's growth with the run is bounded by the section that grows](docs/backlog/scenarios/UX-1053-a-two-plane-pages-growth-is-bounded-by-section.md)
- [UX-1054](docs/backlog/scenarios/UX-1054-the-first-tab-starts-at-the-top.md) — [the first Tab from a fresh load starts at the top of the page](docs/backlog/scenarios/UX-1054-the-first-tab-starts-at-the-top.md)
- [UX-1055](docs/backlog/scenarios/UX-1055-a-tables-copy-and-top-n-sit-in-one-place.md) — [a table's Copy rows and top-N controls sit in one place in its tool row](docs/backlog/scenarios/UX-1055-a-tables-copy-and-top-n-sit-in-one-place.md)
- [UX-1081](docs/backlog/scenarios/UX-1081-the-export-predicts-the-timeline-it-can-carry.md) — [`bga view --export` renders a whole timeline before refusing it and rendering a narrower one](docs/backlog/scenarios/UX-1081-the-export-predicts-the-timeline-it-can-carry.md)
- [UX-1127](docs/backlog/scenarios/UX-1127-codeql-findings-on-the-viewer-server.md) — [the viewer's pre-flight echoes any header list, and CodeQL reads the asset path as the request's](docs/backlog/scenarios/UX-1127-codeql-findings-on-the-viewer-server.md)
- [UX-1107](docs/backlog/scenarios/UX-1107-the-exports-anchor-breaks-a-tie-by-set-order.md) — [the export's anchor breaks a tie by set order](docs/backlog/scenarios/UX-1107-the-exports-anchor-breaks-a-tie-by-set-order.md)
- [UX-1057](docs/backlog/scenarios/UX-1057-the-drawing-routes-twin-table-drops-the-lower-bound-mark.md) — [the decomposition bar's aria-details twin table drops the certified lower-bound mark](docs/backlog/scenarios/UX-1057-the-drawing-routes-twin-table-drops-the-lower-bound-mark.md)
- [UX-1130](docs/backlog/scenarios/UX-1130-the-resting-appearance-guard-reads-weight-against-the-parent.md) — [the resting-appearance guard reads a weight equal to the parent's as inherited](docs/backlog/scenarios/UX-1130-the-resting-appearance-guard-reads-weight-against-the-parent.md)
- [UX-1056](docs/backlog/scenarios/UX-1056-back-after-a-reveal-does-not-re-fold.md) — [navigating back after an in-page reveal does not re-fold the chapter](docs/backlog/scenarios/UX-1056-back-after-a-reveal-does-not-re-fold.md)
- [UX-1058](docs/backlog/scenarios/UX-1058-the-narrow-rail-toggle-is-unreachable-by-keyboard.md) — [the narrow-rail fold toggle is a click-only `<p>`, unreachable by keyboard](docs/backlog/scenarios/UX-1058-the-narrow-rail-toggle-is-unreachable-by-keyboard.md)
- [UX-1045](docs/backlog/scenarios/UX-1045-a-tables-tools-are-one-row.md) — [§3's tool row names the column thresholds §3d attaches to their headers](docs/backlog/scenarios/UX-1045-a-tables-tools-are-one-row.md)

**store**

- [UX-1061](docs/backlog/scenarios/UX-1061-a-pseudonym-is-keyed-stable-and-keeps-the-names-shape.md) — [a pseudonym is keyed, stable, and keeps the name's shape](docs/backlog/scenarios/UX-1061-a-pseudonym-is-keyed-stable-and-keeps-the-names-shape.md)
- [UX-1067](docs/backlog/scenarios/UX-1067-the-archive-and-its-manifest-carry-no-original-metadata.md) — [the archive and its manifest carry no original metadata](docs/backlog/scenarios/UX-1067-the-archive-and-its-manifest-carry-no-original-metadata.md)
- [UX-1062](docs/backlog/scenarios/UX-1062-a-bundle-exports-anonymized-and-refuses-a-leftover-name.md) — [a bundle exports anonymized, and refuses a leftover name](docs/backlog/scenarios/UX-1062-a-bundle-exports-anonymized-and-refuses-a-leftover-name.md)
- [UX-1065](docs/backlog/scenarios/UX-1065-a-declared-public-junction-keeps-its-public-names.md) — [a declared public junction keeps its public names](docs/backlog/scenarios/UX-1065-a-declared-public-junction-keeps-its-public-names.md)
- [UX-1068](docs/backlog/scenarios/UX-1068-a-credential-in-a-command-line-is-dropped-not-kept.md) — [a credential in a command line is dropped, not kept](docs/backlog/scenarios/UX-1068-a-credential-in-a-command-line-is-dropped-not-kept.md)
- [UX-1069](docs/backlog/scenarios/UX-1069-the-anonymized-export-runs-in-bounded-memory.md) — [the anonymized export runs in bounded memory](docs/backlog/scenarios/UX-1069-the-anonymized-export-runs-in-bounded-memory.md)
- [UX-1071](docs/backlog/scenarios/UX-1071-the-residue-scan-reads-a-large-member-in-linear-time.md) — [the residue scan reads a large member in linear time](docs/backlog/scenarios/UX-1071-the-residue-scan-reads-a-large-member-in-linear-time.md)
- [UX-1084](docs/backlog/scenarios/UX-1084-a-short-numeric-credential-still-exports-verbatim.md) — [a short numeric credential still exports verbatim](docs/backlog/scenarios/UX-1084-a-short-numeric-credential-still-exports-verbatim.md)
- [UX-1085](docs/backlog/scenarios/UX-1085-the-residue-scan-misses-non-ascii-identifiers.md) — [the residue scan misses non-ASCII identifiers](docs/backlog/scenarios/UX-1085-the-residue-scan-misses-non-ascii-identifiers.md)
- [UX-1086](docs/backlog/scenarios/UX-1086-the-archive-publishes-before-the-map-is-saved.md) — [the archive publishes before the map is saved](docs/backlog/scenarios/UX-1086-the-archive-publishes-before-the-map-is-saved.md)
- [UX-1087](docs/backlog/scenarios/UX-1087-the-bounded-memory-measurement-holds-identifiers-constant.md) — [the bounded-memory measurement holds identifiers constant](docs/backlog/scenarios/UX-1087-the-bounded-memory-measurement-holds-identifiers-constant.md)
- [UX-1088](docs/backlog/scenarios/UX-1088-an-unrecognized-numeric-value-is-dropped-not-mapped.md) — [an unrecognized numeric value is dropped, not mapped](docs/backlog/scenarios/UX-1088-an-unrecognized-numeric-value-is-dropped-not-mapped.md)
- [UX-1089](docs/backlog/scenarios/UX-1089-a-glued-j-keeps-its-digits-only-on-a-make-like-tool.md) — [a glued -j keeps its digits only on a make-like tool](docs/backlog/scenarios/UX-1089-a-glued-j-keeps-its-digits-only-on-a-make-like-tool.md)
- [UX-1066](docs/backlog/scenarios/UX-1066-raw-logs-travel-tokenized.md) — [raw logs travel tokenized](docs/backlog/scenarios/UX-1066-raw-logs-travel-tokenized.md)
- [UX-900](docs/backlog/scenarios/UX-0900-a-store-is-a-directory-but-ci-keeps-bundles.md) — [a store is a directory, but CI will keep bundles in versioned directories](docs/backlog/scenarios/UX-0900-a-store-is-a-directory-but-ci-keeps-bundles.md)

**guards**

- [UX-821](docs/backlog/scenarios/UX-0821-the-adopt-jobs-run-a-tool-on-a-bare-interpreter.md) — [the adopt jobs run a tool on a bare interpreter](docs/backlog/scenarios/UX-0821-the-adopt-jobs-run-a-tool-on-a-bare-interpreter.md)
- [UX-836](docs/backlog/scenarios/UX-0836-the-page-census-lists-no-tables.md) — [the page census lists no tables](docs/backlog/scenarios/UX-0836-the-page-census-lists-no-tables.md)
- [UX-835](docs/backlog/scenarios/UX-0835-a-capped-table-filters-every-column-it-sorts.md) — [a capped table filters every column it sorts](docs/backlog/scenarios/UX-0835-a-capped-table-filters-every-column-it-sorts.md)
- [UX-818](docs/backlog/scenarios/UX-0818-two-canned-queries-error-when-an-element-is-given.md) — [two canned queries error when an element is given](docs/backlog/scenarios/UX-0818-two-canned-queries-error-when-an-element-is-given.md)
- [UX-824](docs/backlog/scenarios/UX-0824-reader-facing-strings-the-rule-and-a-guard-that-reads-the-page.md) — [reader-facing strings: the rule, and a guard that reads the page](docs/backlog/scenarios/UX-0824-reader-facing-strings-the-rule-and-a-guard-that-reads-the-page.md)
- [UX-844](docs/backlog/scenarios/UX-0844-the-cache-key-is-equal-with-and-without-the-jobserver.md) — [the cache key is equal with and without the jobserver](docs/backlog/scenarios/UX-0844-the-cache-key-is-equal-with-and-without-the-jobserver.md)
- [UX-855](docs/backlog/scenarios/UX-0855-the-ninja-probe-has-its-own-guard.md) — [the ninja probe has its own guard](docs/backlog/scenarios/UX-0855-the-ninja-probe-has-its-own-guard.md)
- [UX-886](docs/backlog/scenarios/UX-0886-the-token-refill-guard-has-a-2s-timing-flake.md) — [the token-refill guard has a 2s SIGKILL-timing flake](docs/backlog/scenarios/UX-0886-the-token-refill-guard-has-a-2s-timing-flake.md)
- [UX-885](docs/backlog/scenarios/UX-0885-the-push-gate-runs-make-lint-not-only-make-test.md) — [the push gate runs `make lint`, not only `make test`](docs/backlog/scenarios/UX-0885-the-push-gate-runs-make-lint-not-only-make-test.md)
- [UX-887](docs/backlog/scenarios/UX-0887-the-implementer-brief-repoints-the-editable-install.md) — [the implementer brief's dev-deps reinstall repoints the shared editable install](docs/backlog/scenarios/UX-0887-the-implementer-brief-repoints-the-editable-install.md)
- [UX-889](docs/backlog/scenarios/UX-0889-the-env-check-pin-checks-ruff-and-nothing-else.md) — [the pre-gate env check pin-checks ruff and nothing else](docs/backlog/scenarios/UX-0889-the-env-check-pin-checks-ruff-and-nothing-else.md)
- [UX-911](docs/backlog/scenarios/UX-0911-the-styleguide-scan-rereads-every-document-once-per-candidate.md) — [the styleguide scan re-reads every tracked document once per candidate](docs/backlog/scenarios/UX-0911-the-styleguide-scan-rereads-every-document-once-per-candidate.md)
- [UX-910](docs/backlog/scenarios/UX-0910-the-serial-giant-gate-asserts-an-unbanded-inequality.md) — [the serial-giant gate asserts an unbanded inequality the jobserver cannot satisfy](docs/backlog/scenarios/UX-0910-the-serial-giant-gate-asserts-an-unbanded-inequality.md)
- [UX-909](docs/backlog/scenarios/UX-0909-the-documentation-guard-cannot-see-a-blocks-own-keys.md) — [the documentation guard cannot see a published block's own keys](docs/backlog/scenarios/UX-0909-the-documentation-guard-cannot-see-a-blocks-own-keys.md)
- [UX-918](docs/backlog/scenarios/UX-0918-the-wrapper-shims-need-coreutils-a-staged-sandbox-has-not-got.md) — [the wrapper shims open on `dirname`, which a staged-toolchain sandbox has not got](docs/backlog/scenarios/UX-0918-the-wrapper-shims-need-coreutils-a-staged-sandbox-has-not-got.md)
- [UX-913](docs/backlog/scenarios/UX-0913-the-jobserver-scrubs-itself-off-every-cmake-element-under-make-43.md) — [the jobserver scrubs itself off every cmake element under a make-4.3 sandbox](docs/backlog/scenarios/UX-0913-the-jobserver-scrubs-itself-off-every-cmake-element-under-make-43.md)
- [UX-915](docs/backlog/scenarios/UX-0915-the-examples-stage-the-hosts-make-so-auto-never-meets-a-4-4.md) — [the examples stage the host's own make, so `--jobserver auto` has never met a make 4.4](docs/backlog/scenarios/UX-0915-the-examples-stage-the-hosts-make-so-auto-never-meets-a-4-4.md)
- [UX-916](docs/backlog/scenarios/UX-0916-only-one-make-is-staged-so-the-version-switch-has-one-live-branch.md) — [only one make is ever staged, so the version switch has one live branch](docs/backlog/scenarios/UX-0916-only-one-make-is-staged-so-the-version-switch-has-one-live-branch.md)
- [UX-914](docs/backlog/scenarios/UX-0914-the-examples-sysroot-is-the-hosts-so-the-examples-measure-the-host.md) — [the examples' sysroot is the host's own /usr/bin](docs/backlog/scenarios/UX-0914-the-examples-sysroot-is-the-hosts-so-the-examples-measure-the-host.md)
- [UX-922](docs/backlog/scenarios/UX-0922-a-squash-merge-redates-a-round-document.md) — [a squash merge redates a round document](docs/backlog/scenarios/UX-0922-a-squash-merge-redates-a-round-document.md)
- [UX-908](docs/backlog/scenarios/UX-0908-the-drawing-grade-guard-excurses-three-times-and-rising.md) — [the drawing-grade guard's excursions are a stale record, not a rising cost](docs/backlog/scenarios/UX-0908-the-drawing-grade-guard-excurses-three-times-and-rising.md)
- [UX-923](docs/backlog/scenarios/UX-0923-the-base-carry-restore-asks-for-a-version-no-save-wrote.md) — [the base-carry restore names a path no save wrote, so its cache version never matches](docs/backlog/scenarios/UX-0923-the-base-carry-restore-asks-for-a-version-no-save-wrote.md)
- [UX-924](docs/backlog/scenarios/UX-0924-the-adopt-route-feeds-the-committed-median-back-to-itself.md) — [the adopt route feeds the committed median back to itself, so a reference entry is write-once](docs/backlog/scenarios/UX-0924-the-adopt-route-feeds-the-committed-median-back-to-itself.md)
- [UX-927](docs/backlog/scenarios/UX-0927-a-pin-is-one-nar-so-a-staged-compiler-reaches-outside-itself.md) — [a pin is one NAR, so a compiler staged that way reaches outside itself, and nothing in the tree says so](docs/backlog/scenarios/UX-0927-a-pin-is-one-nar-so-a-staged-compiler-reaches-outside-itself.md)
- [UX-930](docs/backlog/scenarios/UX-0930-the-toolchain-parameters-are-assumed-not-read-back.md) — [the toolchain's two parameters are assumed rather than read back, and the one that decides which `cc1` runs fails silently](docs/backlog/scenarios/UX-0930-the-toolchain-parameters-are-assumed-not-read-back.md)
- [UX-931](docs/backlog/scenarios/UX-0931-the-pin-verifies-the-wrapper-not-the-store-path.md) — [the pin verifies the compressed wrapper, not the store path, so a cache that re-compresses reds as a broken pin](docs/backlog/scenarios/UX-0931-the-pin-verifies-the-wrapper-not-the-store-path.md)
- [UX-933](docs/backlog/scenarios/UX-0933-a-dev-extra-absent-reds-a-correct-tree.md) — [the `zstd` clauses fail where every other optional prerequisite skips, so a tree without the extra reads as a broken one](docs/backlog/scenarios/UX-0933-a-dev-extra-absent-reds-a-correct-tree.md)
- [UX-939](docs/backlog/scenarios/UX-0939-the-exercised-line-names-an-environment-nothing-can-read.md) — [the exercised line names an environment nothing can read, so a version bump in CI reds every branch](docs/backlog/scenarios/UX-0939-the-exercised-line-names-an-environment-nothing-can-read.md)
- [UX-925](docs/backlog/scenarios/UX-0925-the-toolchain-axis-is-host-gcc-because-gcc-is-not-relocatable.md) — [the toolchain axis is this host's gcc, because gcc's search paths are not relocatable](docs/backlog/scenarios/UX-0925-the-toolchain-axis-is-host-gcc-because-gcc-is-not-relocatable.md)
- [UX-934](docs/backlog/scenarios/UX-0934-the-adopt-jobs-push-with-a-token-that-triggers-no-workflow.md) — [the three adopt jobs push with a token that triggers no workflow, so a commit that reds `main` carries no CI](docs/backlog/scenarios/UX-0934-the-adopt-jobs-push-with-a-token-that-triggers-no-workflow.md)
- [UX-943](docs/backlog/scenarios/UX-0943-the-adopt-jobs-run-on-a-run-whose-suite-failed.md) — [the adopt jobs write to the default branch from a run whose whole suite failed](docs/backlog/scenarios/UX-0943-the-adopt-jobs-run-on-a-run-whose-suite-failed.md)
- [UX-936](docs/backlog/scenarios/UX-0936-a-heavy-fixture-guard-excurses-on-a-record-that-is-not-too-low.md) — [a heavy-fixture guard excurses three times on a record that is not too low, so the ledger is reading the runner](docs/backlog/scenarios/UX-0936-a-heavy-fixture-guard-excurses-on-a-record-that-is-not-too-low.md)
- [UX-890](docs/backlog/scenarios/UX-0890-the-trace-census-guard-has-three-unconfirmed-excursions.md) — [the trace-census guard has three unconfirmed CI excursions and no filing](docs/backlog/scenarios/UX-0890-the-trace-census-guard-has-three-unconfirmed-excursions.md)
- [UX-917](docs/backlog/scenarios/UX-0917-the-fold-depth-guard-has-three-unconfirmed-excursions.md) — [the fold-depth guard has three unconfirmed CI excursions, spread over three weeks](docs/backlog/scenarios/UX-0917-the-fold-depth-guard-has-three-unconfirmed-excursions.md)
- [UX-944](docs/backlog/scenarios/UX-0944-the-sysroot-fixture-clones-910mb-to-read-nine-files.md) — [the sysroot fixture clones 910 MB to read nine files, so its cost has two modes 30x apart and the reference entry is the median of both](docs/backlog/scenarios/UX-0944-the-sysroot-fixture-clones-910mb-to-read-nine-files.md)
- [UX-929](docs/backlog/scenarios/UX-0929-two-population-sized-guards-reach-three-excursions-in-one-run.md) — [population-sized guards reach three excursions in one run, and their records were frozen](docs/backlog/scenarios/UX-0929-two-population-sized-guards-reach-three-excursions-in-one-run.md)
- [UX-912](docs/backlog/scenarios/UX-0912-the-timing-reference-is-unrepresentative-and-branches-pay-for-it.md) — [the timing reference is unrepresentative on four files, and branches pay for it](docs/backlog/scenarios/UX-0912-the-timing-reference-is-unrepresentative-and-branches-pay-for-it.md)
- [UX-935](docs/backlog/scenarios/UX-0935-a-conflicted-path-is-counted-once-per-stage.md) — [a conflicted path is counted once per stage, so `--check --write` bakes a wrong number and calls the tree clean](docs/backlog/scenarios/UX-0935-a-conflicted-path-is-counted-once-per-stage.md)
- [UX-932](docs/backlog/scenarios/UX-0932-a-sandboxed-check-write-escapes-into-the-tree-it-guards.md) — [a sandboxed `--check --write` escapes into the tree it guards, so `make test` is not read-only](docs/backlog/scenarios/UX-0932-a-sandboxed-check-write-escapes-into-the-tree-it-guards.md)
- [UX-920](docs/backlog/scenarios/UX-0920-two-task-files-can-share-one-id-and-nothing-reads-it.md) — [two task files can share one backlog id, and no guard reads ids for uniqueness](docs/backlog/scenarios/UX-0920-two-task-files-can-share-one-id-and-nothing-reads-it.md)
- [UX-937](docs/backlog/scenarios/UX-0937-the-area-vocabulary-cannot-spell-tests.md) — [the area vocabulary is derived by a regex that admits two of the tree's three top-level directories, so no row can declare `tests`](docs/backlog/scenarios/UX-0937-the-area-vocabulary-cannot-spell-tests.md)
- [UX-942](docs/backlog/scenarios/UX-0942-the-selector-misses-a-guard-that-reads-a-record-through-a-tool.md) — [the touching selector misses a guard that reads a record through a tool's constant](docs/backlog/scenarios/UX-0942-the-selector-misses-a-guard-that-reads-a-record-through-a-tool.md)
- [UX-928](docs/backlog/scenarios/UX-0928-the-routing-rule-sends-a-prose-diff-to-a-protocol-that-opens-on-a-page.md) — [the routing rule sends a prose diff to a protocol that opens on a served page](docs/backlog/scenarios/UX-0928-the-routing-rule-sends-a-prose-diff-to-a-protocol-that-opens-on-a-page.md)
- [UX-940](docs/backlog/scenarios/UX-0940-the-versions-the-behaviour-claims-were-confirmed-on-are-three.md) — [the BuildStream behaviour claims are pinned to three versions and nothing says which were re-confirmed](docs/backlog/scenarios/UX-0940-the-versions-the-behaviour-claims-were-confirmed-on-are-three.md)
- [UX-941](docs/backlog/scenarios/UX-0941-the-only-job-that-builds-anything-is-a-population-of-one.md) — [the one job that builds anything real produces a single number per run and records none of them, so no instrument in this repository can read its clock](docs/backlog/scenarios/UX-0941-the-only-job-that-builds-anything-is-a-population-of-one.md)
- [UX-926](docs/backlog/scenarios/UX-0926-a-round-that-leaves-no-trace-is-invisible-to-the-register.md) — [a round that leaves neither a document nor a ledger row is invisible to the register, and so to the guard whose job is to demand its document](docs/backlog/scenarios/UX-0926-a-round-that-leaves-no-trace-is-invisible-to-the-register.md)
- [UX-948](docs/backlog/scenarios/UX-0948-the-push-gate-is-the-whole-suite-and-ci-runs-it-again.md) — [the push gate is the whole suite, and CI runs the same suite again before anything merges](docs/backlog/scenarios/UX-0948-the-push-gate-is-the-whole-suite-and-ci-runs-it-again.md)
- [UX-956](docs/backlog/scenarios/UX-0956-a-docs-only-pull-request-runs-the-whole-matrix.md) — [a docs-only pull request runs the whole matrix, and the selector that could narrow it misses the guards that read documents by glob](docs/backlog/scenarios/UX-0956-a-docs-only-pull-request-runs-the-whole-matrix.md)
- [UX-993](docs/backlog/scenarios/UX-0993-an-architect-shapes-a-row-before-a-round-schedules-it.md) — [an architect shapes a row before a round schedules it](docs/backlog/scenarios/UX-0993-an-architect-shapes-a-row-before-a-round-schedules-it.md)
- [UX-994](docs/backlog/scenarios/UX-0994-a-round-spends-at-most-forty-percent-of-its-rows-on-process.md) — [a round spends at most forty percent of its rows on process](docs/backlog/scenarios/UX-0994-a-round-spends-at-most-forty-percent-of-its-rows-on-process.md)
- [UX-991](docs/backlog/scenarios/UX-0991-the-docs-lanes-first-live-pr-never-ran-green.md) — [UX-956's docs lane never ran green on its first live PR](docs/backlog/scenarios/UX-0991-the-docs-lanes-first-live-pr-never-ran-green.md)
- [UX-996](docs/backlog/scenarios/UX-0996-a-derived-figure-is-computed-where-it-is-read-never-committed.md) — [a derived figure is computed where it is read, never committed](docs/backlog/scenarios/UX-0996-a-derived-figure-is-computed-where-it-is-read-never-committed.md)
- [UX-995](docs/backlog/scenarios/UX-0995-a-pull-request-runs-the-suite-on-the-newest-python-only.md) — [a pull request runs the suite on the newest Python only; main keeps the matrix](docs/backlog/scenarios/UX-0995-a-pull-request-runs-the-suite-on-the-newest-python-only.md)
- [UX-992](docs/backlog/scenarios/UX-0992-the-push-gate-reads-the-main-checkouts-head-from-a-worktree.md) — [the push gate reads the main checkout's `HEAD` from a worktree](docs/backlog/scenarios/UX-0992-the-push-gate-reads-the-main-checkouts-head-from-a-worktree.md)
- [UX-990](docs/backlog/scenarios/UX-0990-the-tools-behaviour-claims-are-outside-the-register.md) — [the BuildStream behaviour claims in `tools/` are outside the register `UX-940` built for `bga/`](docs/backlog/scenarios/UX-0990-the-tools-behaviour-claims-are-outside-the-register.md)
- [UX-998](docs/backlog/scenarios/UX-0998-a-bookkeeping-finding-is-one-line-swept-once-a-round.md) — [a bookkeeping finding is one line in a ledger, swept once a round](docs/backlog/scenarios/UX-0998-a-bookkeeping-finding-is-one-line-swept-once-a-round.md)
- [UX-999](docs/backlog/scenarios/UX-0999-a-weekly-retro-turns-repeated-bookkeeping-into-automation.md) — [a weekly retro turns repeated bookkeeping into automation](docs/backlog/scenarios/UX-0999-a-weekly-retro-turns-repeated-bookkeeping-into-automation.md)
- [UX-979](docs/backlog/scenarios/UX-0979-a-guard-citation-names-a-class-a-rename-retired.md) — [§7a cites a guard class a rename retired, and no guard resolves the part after `::`](docs/backlog/scenarios/UX-0979-a-guard-citation-names-a-class-a-rename-retired.md)
- [UX-977](docs/backlog/scenarios/UX-0977-the-coverage-section-states-the-surface-twice-and-the-guard-reads-one.md) — [the coverage section states the surface twice, and the guard reads one of them](docs/backlog/scenarios/UX-0977-the-coverage-section-states-the-surface-twice-and-the-guard-reads-one.md)
- [UX-945](docs/backlog/scenarios/UX-0945-the-context-map-existence-check-reads-five-typed-top-level-names.md) — [the context map's existence check reads five typed top-level names, so a §6 line under any other directory is never checked against the tree](docs/backlog/scenarios/UX-0945-the-context-map-existence-check-reads-five-typed-top-level-names.md)
- [UX-997](docs/backlog/scenarios/UX-0997-a-record-ci-measures-lives-outside-main.md) — [a record CI measures lives outside main, and main carries only reviewed commits](docs/backlog/scenarios/UX-0997-a-record-ci-measures-lives-outside-main.md)
- [UX-1000](docs/backlog/scenarios/UX-1000-an-area-page-names-each-scenarios-guard-and-ci-publishes-it.md) — [an area page names each scenario's guard, and CI publishes it where it can be read](docs/backlog/scenarios/UX-1000-an-area-page-names-each-scenarios-guard-and-ci-publishes-it.md)
- [UX-1039](docs/backlog/scenarios/UX-1039-every-agent-names-its-model-and-effort.md) — [every agent names its model and effort, and the seams between tracks have owners](docs/backlog/scenarios/UX-1039-every-agent-names-its-model-and-effort.md)
- [UX-938](docs/backlog/scenarios/UX-0938-an-acceptance-clause-can-name-a-reading-no-environment-takes.md) — [an acceptance clause can name a reading that no environment in this project ever takes, and nothing says so until the round that owes it](docs/backlog/scenarios/UX-0938-an-acceptance-clause-can-name-a-reading-no-environment-takes.md)
- [UX-950](docs/backlog/scenarios/UX-0950-the-flake-ledger-counts-a-runner-event-once-per-file.md) — [the flake ledger's excursions cluster by run, and the census counts a runner event once per file](docs/backlog/scenarios/UX-0950-the-flake-ledger-counts-a-runner-event-once-per-file.md)
- [UX-955](docs/backlog/scenarios/UX-0955-a-population-entry-keeps-the-size-its-seconds-no-longer-describe.md) — [a population entry keeps the tree size its seconds no longer describe, so the gate scales the growth twice](docs/backlog/scenarios/UX-0955-a-population-entry-keeps-the-size-its-seconds-no-longer-describe.md)
- [UX-1041](docs/backlog/scenarios/UX-1041-an-agent-cannot-repoint-the-shared-install-or-run-the-sweep.md) — [an agent cannot repoint the shared install or start the touching sweep](docs/backlog/scenarios/UX-1041-an-agent-cannot-repoint-the-shared-install-or-run-the-sweep.md)
- [UX-1090](docs/backlog/scenarios/UX-1090-the-retro-keys-a-ledger-line-by-its-own-class.md) — [the retro keys a ledger line by its own class, and "none reported" is no finding](docs/backlog/scenarios/UX-1090-the-retro-keys-a-ledger-line-by-its-own-class.md)
- [UX-1091](docs/backlog/scenarios/UX-1091-the-records-writers-queue-instead-of-cancelling.md) — [the records writers queue instead of cancelling each other](docs/backlog/scenarios/UX-1091-the-records-writers-queue-instead-of-cancelling.md)
- [UX-1092](docs/backlog/scenarios/UX-1092-a-scenario-declares-its-guard-in-one-field.md) — [a scenario declares its guard in one field, backfilled from the inferred column](docs/backlog/scenarios/UX-1092-a-scenario-declares-its-guard-in-one-field.md)
- [UX-1093](docs/backlog/scenarios/UX-1093-the-enter-on-a-reached-fold-journey-is-intermittent.md) — [the Enter-on-a-reached-fold journey fails intermittently on the older Pythons](docs/backlog/scenarios/UX-1093-the-enter-on-a-reached-fold-journey-is-intermittent.md)
- [UX-1063](docs/backlog/scenarios/UX-1063-analysis-commutes-with-anonymization.md) — [analysis commutes with anonymization](docs/backlog/scenarios/UX-1063-analysis-commutes-with-anonymization.md)
- [UX-1105](docs/backlog/scenarios/UX-1105-a-page-fixture-split-across-workers-is-built-once.md) — [a page fixture split across workers is built once](docs/backlog/scenarios/UX-1105-a-page-fixture-split-across-workers-is-built-once.md)
- [UX-1102](docs/backlog/scenarios/UX-1102-review-the-architecture-after-298-and-300.md) — [the architecture review is due once #298 and #300 have both landed](docs/backlog/scenarios/UX-1102-review-the-architecture-after-298-and-300.md)
- [UX-1108](docs/backlog/scenarios/UX-1108-ci-cancels-a-superseded-pr-run.md) — [a superseded pull request run keeps burning its runner minutes](docs/backlog/scenarios/UX-1108-ci-cancels-a-superseded-pr-run.md)
- [UX-1109](docs/backlog/scenarios/UX-1109-the-bst-jobs-wait-for-the-suite.md) — [the bst jobs wait for the suite and use nothing it produced](docs/backlog/scenarios/UX-1109-the-bst-jobs-wait-for-the-suite.md)
- [UX-1111](docs/backlog/scenarios/UX-1111-the-small-tier-runs-three-times-per-pr.md) — [the small tier runs three times on every pull request](docs/backlog/scenarios/UX-1111-the-small-tier-runs-three-times-per-pr.md)
- [UX-1112](docs/backlog/scenarios/UX-1112-the-push-gate-relints-all-markdown.md) — [the push gate re-lints ten megabytes of markdown the diff never touched](docs/backlog/scenarios/UX-1112-the-push-gate-relints-all-markdown.md)
- [UX-1113](docs/backlog/scenarios/UX-1113-the-gate-runs-the-tools-on-path-not-the-lock.md) — [the gate runs whichever ruff and pyright are first on PATH, not the locked ones](docs/backlog/scenarios/UX-1113-the-gate-runs-the-tools-on-path-not-the-lock.md)
- [UX-1114](docs/backlog/scenarios/UX-1114-a-fresh-session-starts-shallow-and-unlocked.md) — [a fresh session starts shallow and without the locked dependencies](docs/backlog/scenarios/UX-1114-a-fresh-session-starts-shallow-and-unlocked.md)
- [UX-1115](docs/backlog/scenarios/UX-1115-the-area-pages-publish-from-a-red-run.md) — [the area pages publish from a run whose suite failed](docs/backlog/scenarios/UX-1115-the-area-pages-publish-from-a-red-run.md)
- [UX-1119](docs/backlog/scenarios/UX-1119-docstrings-follow-no-convention.md) — [docstrings follow no convention a tool can read](docs/backlog/scenarios/UX-1119-docstrings-follow-no-convention.md)
- [UX-1120](docs/backlog/scenarios/UX-1120-the-closed-index-is-one-large-file.md) — [the closed index is one 729 KB file the markdown lint reads superlinearly](docs/backlog/scenarios/UX-1120-the-closed-index-is-one-large-file.md)
- [UX-1121](docs/backlog/scenarios/UX-1121-timing-gates-red-prs-for-the-runner.md) — [timing gates red pull requests for the runner's speed](docs/backlog/scenarios/UX-1121-timing-gates-red-prs-for-the-runner.md)
- [UX-1122](docs/backlog/scenarios/UX-1122-a-guard-never-retires.md) — [a guard never retires, so every gate is paid on every pull request forever](docs/backlog/scenarios/UX-1122-a-guard-never-retires.md)
- [UX-1118](docs/backlog/scenarios/UX-1118-nothing-formats-the-code.md) — [nothing formats the code, so layout is argued in review](docs/backlog/scenarios/UX-1118-nothing-formats-the-code.md)
- [UX-1126](docs/backlog/scenarios/UX-1126-the-size-ledger-depends-on-the-walk-order.md) — [the size ledger's duplicate count depends on the filesystem's walk order](docs/backlog/scenarios/UX-1126-the-size-ledger-depends-on-the-walk-order.md)
- [UX-1128](docs/backlog/scenarios/UX-1128-the-weekly-lock-check-reds-on-an-upstream-release.md) — [the weekly lock check reds on any upstream release, so the audit never runs](docs/backlog/scenarios/UX-1128-the-weekly-lock-check-reds-on-an-upstream-release.md)
- [UX-1125](docs/backlog/scenarios/UX-1125-a-red-ledger-gives-the-guard-prices-a-last-catch.md) — [a red ledger gives `dev_guard_prices` a last-catch source](docs/backlog/scenarios/UX-1125-a-red-ledger-gives-the-guard-prices-a-last-catch.md)
- [UX-1129](docs/backlog/scenarios/UX-1129-a-union-merge-reopens-swept-bookkeeping-lines.md) — [a union merge reopens swept bookkeeping lines](docs/backlog/scenarios/UX-1129-a-union-merge-reopens-swept-bookkeeping-lines.md)

**docs**

- [UX-832](docs/backlog/scenarios/UX-0832-the-foundation-declaration-is-in-no-guide.md) — [the foundation declaration is in no guide](docs/backlog/scenarios/UX-0832-the-foundation-declaration-is-in-no-guide.md)
- [UX-820](docs/backlog/scenarios/UX-0820-the-generated-release-body-ends-its-list-on-the-closing-marker.md) — [the generated release body ends its list on the closing marker](docs/backlog/scenarios/UX-0820-the-generated-release-body-ends-its-list-on-the-closing-marker.md)
- [UX-839](docs/backlog/scenarios/UX-0839-the-clone-size-claim-is-half-what-a-clone-now-costs.md) — [the clone-size claim is half what a clone now costs](docs/backlog/scenarios/UX-0839-the-clone-size-claim-is-half-what-a-clone-now-costs.md)
- [UX-867](docs/backlog/scenarios/UX-0867-the-context-maps-open-labels-read-the-status-they-name.md) — [the context map's open labels read the status they name](docs/backlog/scenarios/UX-0867-the-context-maps-open-labels-read-the-status-they-name.md)
- [UX-866](docs/backlog/scenarios/UX-0866-a-key-under-a-bare-object-is-still-a-documented-key.md) — [a key under a bare object is still a documented key](docs/backlog/scenarios/UX-0866-a-key-under-a-bare-object-is-still-a-documented-key.md)
- [UX-978](docs/backlog/scenarios/UX-0978-the-serial-giant-readme-describes-an-assertion-ci-no-longer-makes.md) — [the serial-giant README describes an `auto < off` assertion CI no longer makes](docs/backlog/scenarios/UX-0978-the-serial-giant-readme-describes-an-assertion-ci-no-longer-makes.md)
- [UX-975](docs/backlog/scenarios/UX-0975-the-examples-install-a-host-toolchain-the-stager-no-longer-reads.md) — [the examples still install a host toolchain the stager no longer reads, and two CI comments say it copies from one](docs/backlog/scenarios/UX-0975-the-examples-install-a-host-toolchain-the-stager-no-longer-reads.md)
- [UX-976](docs/backlog/scenarios/UX-0976-the-toolchain-closure-is-35-paths-and-the-readme-counts-the-make-pins-into-it.md) — [the toolchain closure is 35 store paths, and the examples README counts the two make pins into it](docs/backlog/scenarios/UX-0976-the-toolchain-closure-is-35-paths-and-the-readme-counts-the-make-pins-into-it.md)

<!-- /generated -->

## 0.4.1 — the tool says what it assumes (2026-09-12)

Named for what every new number in it carries: the assumption it
rests on, stated beside it. The max-jobs advice (`UX-677`) is priced by
replay (`UX-739`) — two runs of the scheduler's own rule, each capped
element's build floored at its measured CPU over the recommended jobs
— and the figure is published as a **floor** that errs optimistic, with
the two sentences that say so rendered under it (`UX-809`). Remote
execution is priced two ways and never summed (`UX-680`); the cached
build gets a verdict with its dominant elements (`UX-684`); memory
joins the capacity sweep (`UX-678`); the utilisation envelope reads
real cores rather than slots (`UX-675`, `UX-676`). A jobserver every
sandbox joins was built and measured (`UX-679`): the under-utilised
share fell fourfold on `examples/06` at an unchanged wall, so it stays
a capture flag, off by default, until a compile-bound capture moves
its wall.

The architecture document's chapters moved into hand-written area
pages beside the derived tables that keep them honest (`UX-689`, six
moves, no sentence lost), the shelf's Dependabot pull requests can merge
again (`UX-811`), and review 22 found the round records holding.

**Contract delta:** none — the twenty-five contracts and the command
surface are `0.4.0`'s, which makes the row `patch`. What moved sits
inside them: `analyze/v6` gained `utilization_envelope`,
`max_jobs_advice` with its `priced` rows and `priced_jointly`,
`cached_shape` and the `remote-execution-whatif` finding; `sweep/v1`
gained `memory_knee_points` and `binding_constraints`; `bga capture run`
gained `--jobserver N`; the guide's key table stands at 263.

**Upgrade note:** none. Every addition is a new key beside the old
ones, and an older reader ignores what it does not name.

**Carried findings.** Review 22 (closed-row marker 808) filed `UX-813`
and `UX-814`, both closed in the same round. Walk seed 3 (2026-09-12,
on this release's candidate commit) filed three, open at this cut and
named here so "we knew" is on the record: `UX-817` — the join names
the wrong absence on a zero-rebuilt run; `UX-818` — two canned Perfetto
questions error under `--element`; `UX-819` — the export's Perfetto
handoff fetches a quoted `data:` URI. They are the three rows open at
the cut.

```text state
digest: 32a915ff3719
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 plane2/v1 plane2/v2 plane2/v3 sources/v1 store-aggregate/v1 store/v1 sweep/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation view whatif wrap
```

### What landed

<!-- generated: UX-252 537→813 -->
276 scenarios closed (closed-row markers 537 → 813).

**contracts**

- [UX-553](docs/backlog/scenarios/UX-0553-the-holder-set-is-mandated-and-unread.md) — [the resource-holder set is spec-mandated and reaches no reader](docs/backlog/scenarios/UX-0553-the-holder-set-is-mandated-and-unread.md)
- [UX-540](docs/backlog/scenarios/UX-0540-the-three-contracts-bga-reads-and-never-registers.md) — [the three contracts `bga` reads and never registers](docs/backlog/scenarios/UX-0540-the-three-contracts-bga-reads-and-never-registers.md)
- [UX-550](docs/backlog/scenarios/UX-0550-the-newest-release-row-records-the-state-now.md) — [the newest release row records the state *now*, not the one it shipped](docs/backlog/scenarios/UX-0550-the-newest-release-row-records-the-state-now.md)
- [UX-602](docs/backlog/scenarios/UX-0602-two-hard-gates-are-published-and-named-nowhere.md) — [two hard gates are published and named nowhere](docs/backlog/scenarios/UX-0602-two-hard-gates-are-published-and-named-nowhere.md)
- [UX-598](docs/backlog/scenarios/UX-0598-two-of-the-four-percentile-rows-publish-no-distribution.md) — [two of the four percentile rows publish no distribution](docs/backlog/scenarios/UX-0598-two-of-the-four-percentile-rows-publish-no-distribution.md)
- [UX-610](docs/backlog/scenarios/UX-0610-the-verdict-record-is-not-a-published-key.md) — [the verdict record is not a published key](docs/backlog/scenarios/UX-0610-the-verdict-record-is-not-a-published-key.md)
- [UX-613](docs/backlog/scenarios/UX-0613-the-capacity-model-emits-no-document.md) — [the capacity model emits no document](docs/backlog/scenarios/UX-0613-the-capacity-model-emits-no-document.md)
- [UX-628](docs/backlog/scenarios/UX-0628-five-published-keys-no-document-names.md) — [five published keys no document names](docs/backlog/scenarios/UX-0628-five-published-keys-no-document-names.md)
- [UX-629](docs/backlog/scenarios/UX-0629-a-required-set-grew-under-an-unchanged-id.md) — [a required set grew under an unchanged id](docs/backlog/scenarios/UX-0629-a-required-set-grew-under-an-unchanged-id.md)
- [UX-637](docs/backlog/scenarios/UX-0637-a-shallow-clone-answers-and-does-not-say-so.md) — [a shallow clone answers, and does not say so](docs/backlog/scenarios/UX-0637-a-shallow-clone-answers-and-does-not-say-so.md)
- [UX-659](docs/backlog/scenarios/UX-0659-two-superseded-ids-sit-on-a-live-line.md) — [two superseded ids sit on a live line of the spec's registry](docs/backlog/scenarios/UX-0659-two-superseded-ids-sit-on-a-live-line.md)

**cli**

- [UX-574](docs/backlog/scenarios/UX-0574-invalid-arguments-exit-2-which-the-table-gives-to-ingestion.md) — ["invalid arguments" exit 2, which the table gives to ingestion](docs/backlog/scenarios/UX-0574-invalid-arguments-exit-2-which-the-table-gives-to-ingestion.md)
- [UX-575](docs/backlog/scenarios/UX-0575-a-documented-pipe-prints-a-traceback.md) — [a documented pipe prints a traceback](docs/backlog/scenarios/UX-0575-a-documented-pipe-prints-a-traceback.md)
- [UX-725](docs/backlog/scenarios/UX-0725-view-export-prints-two-error-lines-and-exits-zero.md) — [`bga view --export` prints two ERROR lines and exits 0](docs/backlog/scenarios/UX-0725-view-export-prints-two-error-lines-and-exits-zero.md)

**analysis**

- [UX-541](docs/backlog/scenarios/UX-0541-the-gap-sweep-is-cut-but-still-quadratic.md) — [the gap sweep is cut and still quadratic, and the reason is a contract](docs/backlog/scenarios/UX-0541-the-gap-sweep-is-cut-but-still-quadratic.md)
- [UX-542](docs/backlog/scenarios/UX-0542-diagnostics-is-now-the-largest-phase.md) — [`_compute_diagnostics` is now the largest phase of `analyze`](docs/backlog/scenarios/UX-0542-diagnostics-is-now-the-largest-phase.md)
- [UX-563](docs/backlog/scenarios/UX-0563-part-8-2-s-unknown-holder-is-a-state-the-code-cannot-reach.md) — [Part 8.2's `UNKNOWN` holder is a state the code cannot reach](docs/backlog/scenarios/UX-0563-part-8-2-s-unknown-holder-is-a-state-the-code-cannot-reach.md)
- [UX-564](docs/backlog/scenarios/UX-0564-parts-23-and-27-exist-in-the-spec-and-nowhere-else.md) — [Parts 23 and 27 exist in the spec and nowhere else](docs/backlog/scenarios/UX-0564-parts-23-and-27-exist-in-the-spec-and-nowhere-else.md)
- [UX-565](docs/backlog/scenarios/UX-0565-part-29-is-wired-to-none-while-the-store-holds-the-series-it-needs.md) — [Part 29 is wired to `None` while the store holds the series it needs](docs/backlog/scenarios/UX-0565-part-29-is-wired-to-none-while-the-store-holds-the-series-it-needs.md)
- [UX-593](docs/backlog/scenarios/UX-0593-the-regression-verdict-carries-no-evidence-chain.md) — [the regression verdict carries no evidence chain](docs/backlog/scenarios/UX-0593-the-regression-verdict-carries-no-evidence-chain.md)
- [UX-596](docs/backlog/scenarios/UX-0596-build-time-in-the-team-s-units.md) — [build time in the team's units](docs/backlog/scenarios/UX-0596-build-time-in-the-team-s-units.md)
- [UX-611](docs/backlog/scenarios/UX-0611-whatifs-saving-is-still-in-build-seconds.md) — [what-if's saving is still in build seconds](docs/backlog/scenarios/UX-0611-whatifs-saving-is-still-in-build-seconds.md)
- [UX-641](docs/backlog/scenarios/UX-0641-the-levels-key-is-the-identity-function.md) — [the levels key is the identity function](docs/backlog/scenarios/UX-0641-the-levels-key-is-the-identity-function.md)
- [UX-676](docs/backlog/scenarios/UX-0676-the-utilization-envelope-and-the-intervals-that-violate-it.md) — [the utilization envelope, and the intervals that violate it](docs/backlog/scenarios/UX-0676-the-utilization-envelope-and-the-intervals-that-violate-it.md)
- [UX-681](docs/backlog/scenarios/UX-0681-fan-in-what-an-element-depends-on-ranked.md) — [fan-in — what an element depends on, ranked](docs/backlog/scenarios/UX-0681-fan-in-what-an-element-depends-on-ranked.md)
- [UX-724](docs/backlog/scenarios/UX-0724-the-diagnostics-blocks-vanish-on-a-fully-cached-run.md) — [the diagnostics blocks vanish on a fully cached run](docs/backlog/scenarios/UX-0724-the-diagnostics-blocks-vanish-on-a-fully-cached-run.md)
- [UX-719](docs/backlog/scenarios/UX-0719-the-bottleneck-fan-in-and-fan-out-labels-are-swapped.md) — [the bottleneck fan-in and fan-out labels are swapped](docs/backlog/scenarios/UX-0719-the-bottleneck-fan-in-and-fan-out-labels-are-swapped.md)
- [UX-733](docs/backlog/scenarios/UX-0733-the-two-fan-averages-are-the-same-number-and-both-described-wrong.md) — [the two fan averages are the same number, and both described wrong](docs/backlog/scenarios/UX-0733-the-two-fan-averages-are-the-same-number-and-both-described-wrong.md)
- [UX-677](docs/backlog/scenarios/UX-0677-the-max-jobs-advisor-per-element-under-a-no-overcommit-constraint.md) — [the max-jobs advisor — per element, under a no-overcommit constraint](docs/backlog/scenarios/UX-0677-the-max-jobs-advisor-per-element-under-a-no-overcommit-constraint.md)
- [UX-740](docs/backlog/scenarios/UX-0740-a-span-under-the-epsilon-grid-becomes-a-zero-width-segment-and-nothing-says-so.md) — [a span under the epsilon grid becomes a zero-width segment, and nothing says so](docs/backlog/scenarios/UX-0740-a-span-under-the-epsilon-grid-becomes-a-zero-width-segment-and-nothing-says-so.md)
- [UX-682](docs/backlog/scenarios/UX-0682-change-frequency-and-co-change-from-the-logs-the-project-already-keeps.md) — [change frequency and co-change, from the logs the project already keeps](docs/backlog/scenarios/UX-0682-change-frequency-and-co-change-from-the-logs-the-project-already-keeps.md)
- [UX-683](docs/backlog/scenarios/UX-0683-the-foundation-tier-is-declared-and-the-kind-based-exemption-misses-it.md) — [the foundation tier is declared, and the kind-based exemption misses it](docs/backlog/scenarios/UX-0683-the-foundation-tier-is-declared-and-the-kind-based-exemption-misses-it.md)
- [UX-678](docs/backlog/scenarios/UX-0678-memory-joins-the-sweep-and-the-queue-model.md) — [memory joins the sweep and the queue model](docs/backlog/scenarios/UX-0678-memory-joins-the-sweep-and-the-queue-model.md)
- [UX-684](docs/backlog/scenarios/UX-0684-the-cached-build-verdict-does-the-graph-rebuild-the-cheapest-subgraph.md) — [the cached-build verdict — does the graph rebuild the cheapest subgraph?](docs/backlog/scenarios/UX-0684-the-cached-build-verdict-does-the-graph-rebuild-the-cheapest-subgraph.md)
- [UX-680](docs/backlog/scenarios/UX-0680-remote-execution-is-priced-not-built.md) — [remote execution is priced, not built](docs/backlog/scenarios/UX-0680-remote-execution-is-priced-not-built.md)
- [UX-808](docs/backlog/scenarios/UX-0808-the-max-jobs-advice-lists-one-row-per-task-not-per-element.md) — [the max-jobs advice lists one row per task, not per element](docs/backlog/scenarios/UX-0808-the-max-jobs-advice-lists-one-row-per-task-not-per-element.md)
- [UX-739](docs/backlog/scenarios/UX-0739-the-max-jobs-advice-is-not-priced-nothing-says-what-the-build-drops-to.md) — [the max-jobs advice is not priced — nothing says what the build drops to](docs/backlog/scenarios/UX-0739-the-max-jobs-advice-is-not-priced-nothing-says-what-the-build-drops-to.md)
- [UX-809](docs/backlog/scenarios/UX-0809-the-price-s-two-assumptions-are-on-the-payload-not-in-the-text.md) — [the price's two assumptions are on the payload, not in the text](docs/backlog/scenarios/UX-0809-the-price-s-two-assumptions-are-on-the-payload-not-in-the-text.md)

**capture**

- [UX-594](docs/backlog/scenarios/UX-0594-a-capture-cannot-say-when-the-build-was-requested.md) — [a capture cannot say when the build was requested](docs/backlog/scenarios/UX-0594-a-capture-cannot-say-when-the-build-was-requested.md)
- [UX-612](docs/backlog/scenarios/UX-0612-the-start-clock-has-no-provenance.md) — [the start clock has no provenance](docs/backlog/scenarios/UX-0612-the-start-clock-has-no-provenance.md)
- [UX-675](docs/backlog/scenarios/UX-0675-the-host-series-has-memory-and-no-cores.md) — [the host series has memory and no cores](docs/backlog/scenarios/UX-0675-the-host-series-has-memory-and-no-cores.md)
- [UX-726](docs/backlog/scenarios/UX-0726-no-flag-omits-plane-2-and-the-empty-one-says-nothing.md) — [no flag omits Plane 2, and the empty one says nothing](docs/backlog/scenarios/UX-0726-no-flag-omits-plane-2-and-the-empty-one-says-nothing.md)
- [UX-738](docs/backlog/scenarios/UX-0738-a-build-that-could-not-write-reports-as-a-clean-run-and-exit-255.md) — [a build that could not write reports as a clean run and exit 255](docs/backlog/scenarios/UX-0738-a-build-that-could-not-write-reports-as-a-clean-run-and-exit-255.md)
- [UX-805](docs/backlog/scenarios/UX-0805-the-doctor-s-chain-probe-drops-the-user-s-cache-config-with-its-home.md) — [the doctor's chain probe drops the user's cache config with its HOME](docs/backlog/scenarios/UX-0805-the-doctor-s-chain-probe-drops-the-user-s-cache-config-with-its-home.md)
- [UX-679](docs/backlog/scenarios/UX-0679-a-jobserver-every-sandbox-joins-the-prototype-bga-can-run.md) — [a jobserver every sandbox joins — the prototype bga can run](docs/backlog/scenarios/UX-0679-a-jobserver-every-sandbox-joins-the-prototype-bga-can-run.md)

**viewer**

- [UX-545](docs/backlog/scenarios/UX-0545-a-refused-timeline-says-the-wrong-thing.md) — [a refused timeline tells the reader the snapshot has no build log](docs/backlog/scenarios/UX-0545-a-refused-timeline-says-the-wrong-thing.md)
- [UX-555](docs/backlog/scenarios/UX-0555-with-trace-false-blames-a-missing-plane-2.md) — [`--no-trace` tells a two-plane run it kept no Plane 2 log](docs/backlog/scenarios/UX-0555-with-trace-false-blames-a-missing-plane-2.md)
- [UX-559](docs/backlog/scenarios/UX-0559-serve-leaks-a-scratch-directory-per-run.md) — [`bga view --serve` leaks a scratch directory per served run](docs/backlog/scenarios/UX-0559-serve-leaks-a-scratch-directory-per-run.md)
- [UX-640](docs/backlog/scenarios/UX-0640-the-rail-names-the-key-the-heading-asks-the-question.md) — [the rail names the key, the heading asks the question](docs/backlog/scenarios/UX-0640-the-rail-names-the-key-the-heading-asks-the-question.md)
- [UX-642](docs/backlog/scenarios/UX-0642-a-structured-fold-forgets-it-was-open.md) — [a structured fold forgets it was open](docs/backlog/scenarios/UX-0642-a-structured-fold-forgets-it-was-open.md)
- [UX-638](docs/backlog/scenarios/UX-0638-table-focus-destroys-the-reading-position.md) — [table focus destroys the reading position](docs/backlog/scenarios/UX-0638-table-focus-destroys-the-reading-position.md)
- [UX-639](docs/backlog/scenarios/UX-0639-the-rail-is-dead-while-a-table-is-focused.md) — [the rail is dead while a table is focused](docs/backlog/scenarios/UX-0639-the-rail-is-dead-while-a-table-is-focused.md)
- [UX-648](docs/backlog/scenarios/UX-0648-the-jump-box-names-sections-the-old-way.md) — [the jump box names sections the old way](docs/backlog/scenarios/UX-0648-the-jump-box-names-sections-the-old-way.md)
- [UX-643](docs/backlog/scenarios/UX-0643-a-reader-role-that-demotes-rather-than-hides.md) — [a reader role that demotes rather than hides](docs/backlog/scenarios/UX-0643-a-reader-role-that-demotes-rather-than-hides.md)
- [UX-647](docs/backlog/scenarios/UX-0647-a-rail-click-never-reaches-the-view-state-writer.md) — [a rail click never reaches the view-state writer](docs/backlog/scenarios/UX-0647-a-rail-click-never-reaches-the-view-state-writer.md)
- [UX-646](docs/backlog/scenarios/UX-0646-the-fragment-is-one-event-behind-the-fold.md) — [the fragment is one event behind the fold](docs/backlog/scenarios/UX-0646-the-fragment-is-one-event-behind-the-fold.md)
- [UX-650](docs/backlog/scenarios/UX-0650-nine-page-built-sections-declare-no-reader.md) — [nine page-built sections declare no reader](docs/backlog/scenarios/UX-0650-nine-page-built-sections-declare-no-reader.md)
- [UX-654](docs/backlog/scenarios/UX-0654-the-vocabulary-module-still-says-nine-hints.md) — [the vocabulary module still says nine hints](docs/backlog/scenarios/UX-0654-the-vocabulary-module-still-says-nine-hints.md)
- [UX-672](docs/backlog/scenarios/UX-0672-a-blocked-pop-up-s-refusal-never-renders.md) — [a blocked pop-up's refusal never renders](docs/backlog/scenarios/UX-0672-a-blocked-pop-up-s-refusal-never-renders.md)
- [UX-673](docs/backlog/scenarios/UX-0673-sixteen-tables-offer-a-top-10-they-cannot-fill.md) — [sixteen tables offer a Top 10 they cannot fill](docs/backlog/scenarios/UX-0673-sixteen-tables-offer-a-top-10-they-cannot-fill.md)
- [UX-669](docs/backlog/scenarios/UX-0669-a-runbook-is-a-shape-the-next-steps-rendered-once-as-steps.md) — [a runbook is a shape — the next steps rendered once, as steps](docs/backlog/scenarios/UX-0669-a-runbook-is-a-shape-the-next-steps-rendered-once-as-steps.md)
- [UX-670](docs/backlog/scenarios/UX-0670-the-first-rail-click-into-a-folded-chapter-lands-687-px-above-its-sect.md) — [the first rail click into a folded chapter lands 687 px above its section](docs/backlog/scenarios/UX-0670-the-first-rail-click-into-a-folded-chapter-lands-687-px-above-its-sect.md)
- [UX-721](docs/backlog/scenarios/UX-0721-an-aliased-import-is-silently-dropped-by-the-export.md) — [an aliased import is silently dropped by the export](docs/backlog/scenarios/UX-0721-an-aliased-import-is-silently-dropped-by-the-export.md)
- [UX-722](docs/backlog/scenarios/UX-0722-a-rail-target-inside-a-scrolling-table-lands-under-the-header.md) — [a rail target inside a scrolling table lands under the header](docs/backlog/scenarios/UX-0722-a-rail-target-inside-a-scrolling-table-lands-under-the-header.md)
- [UX-729](docs/backlog/scenarios/UX-0729-two-modules-declare-one-name-and-the-satellite-bundle-would-take-both.md) — [two modules declare one name, and the satellite bundle would take both](docs/backlog/scenarios/UX-0729-two-modules-declare-one-name-and-the-satellite-bundle-would-take-both.md)
- [UX-717](docs/backlog/scenarios/UX-0717-the-host-series-is-on-the-trace-and-in-no-question.md) — [the host series is on the trace and in no question](docs/backlog/scenarios/UX-0717-the-host-series-is-on-the-trace-and-in-no-question.md)
- [UX-667](docs/backlog/scenarios/UX-0667-the-rail-is-a-source-list-chapters-disclose-and-the-mark-stays-in-view.md) — [the rail is a source list — chapters disclose, and the mark stays in view](docs/backlog/scenarios/UX-0667-the-rail-is-a-source-list-chapters-disclose-and-the-mark-stays-in-view.md)
- [UX-699](docs/backlog/scenarios/UX-0699-the-viewer-linted-as-one-module-graph.md) — [the viewer linted as one module graph](docs/backlog/scenarios/UX-0699-the-viewer-linted-as-one-module-graph.md)
- [UX-674](docs/backlog/scenarios/UX-0674-eighteen-font-sizes-an-h3-larger-than-its-h2-and-130-character-lines.md) — [eighteen font sizes, an h3 larger than its h2, and 130-character lines](docs/backlog/scenarios/UX-0674-eighteen-font-sizes-an-h3-larger-than-its-h2-and-130-character-lines.md)
- [UX-753](docs/backlog/scenarios/UX-0753-the-flow-axis-is-drawn-by-one-row-and-read-by-none.md) — [the flow axis is drawn by one row and read by none](docs/backlog/scenarios/UX-0753-the-flow-axis-is-drawn-by-one-row-and-read-by-none.md)
- [UX-758](docs/backlog/scenarios/UX-0758-the-edge-mark-test-reads-a-merged-name-and-never-matches.md) — [the edge-mark test reads a merged name and never matches](docs/backlog/scenarios/UX-0758-the-edge-mark-test-reads-a-merged-name-and-never-matches.md)
- [UX-668](docs/backlog/scenarios/UX-0668-a-reader-is-a-shape-not-a-hue-and-the-selector-lives-in-the-header.md) — [a reader is a shape, not a hue — and the selector lives in the header](docs/backlog/scenarios/UX-0668-a-reader-is-a-shape-not-a-hue-and-the-selector-lives-in-the-header.md)
- [UX-671](docs/backlog/scenarios/UX-0671-the-rail-acts-on-the-view-and-the-url-does-not-follow.md) — [the rail acts on the view, and the URL does not follow](docs/backlog/scenarios/UX-0671-the-rail-acts-on-the-view-and-the-url-does-not-follow.md)
- [UX-800](docs/backlog/scenarios/UX-0800-the-rail-landing-counts-frames-and-the-count-moved-with-the-header.md) — [the rail landing counts frames, and the count moved with the header](docs/backlog/scenarios/UX-0800-the-rail-landing-counts-frames-and-the-count-moved-with-the-header.md)

**store**

- [UX-577](docs/backlog/scenarios/UX-0577-the-committed-example-s-own-next-step-refuses.md) — [the committed example's own next step refuses](docs/backlog/scenarios/UX-0577-the-committed-example-s-own-next-step-refuses.md)
- [UX-595](docs/backlog/scenarios/UX-0595-the-capacity-model-has-a-fact-base-and-no-model.md) — [the capacity model has a fact base and no model](docs/backlog/scenarios/UX-0595-the-capacity-model-has-a-fact-base-and-no-model.md)

**guards**

- [UX-544](docs/backlog/scenarios/UX-0544-the-node-census-has-a-hole.md) — [the hand-built *node* census has a hole the document census does not](docs/backlog/scenarios/UX-0544-the-node-census-has-a-hole.md)
- [UX-547](docs/backlog/scenarios/UX-0547-the-fixture-differ-cannot-see-key-order.md) — [the fixture differ compares parsed JSON, so key order drifts unseen](docs/backlog/scenarios/UX-0547-the-fixture-differ-cannot-see-key-order.md)
- [UX-554](docs/backlog/scenarios/UX-0554-a-failed-suite-takes-its-junit-with-it.md) — [a failed CI suite takes the record of what failed with it](docs/backlog/scenarios/UX-0554-a-failed-suite-takes-its-junit-with-it.md)
- [UX-543](docs/backlog/scenarios/UX-0543-a-second-ranking-clause-under-contention.md) — [a second clause of the answer key ranks under contention](docs/backlog/scenarios/UX-0543-a-second-ranking-clause-under-contention.md)
- [UX-546](docs/backlog/scenarios/UX-0546-the-fetch-guard-is-flaky-under-load.md) — [the fetch-counting handoff guard is flaky under the full suite](docs/backlog/scenarios/UX-0546-the-fetch-guard-is-flaky-under-load.md)
- [UX-557](docs/backlog/scenarios/UX-0557-the-cause-filter-admits-the-whole-suite.md) — [the drift gate's cause filter admits all 424 files](docs/backlog/scenarios/UX-0557-the-cause-filter-admits-the-whole-suite.md)
- [UX-558](docs/backlog/scenarios/UX-0558-the-failure-name-is-3800-lines-from-the-end.md) — [the failure's name is 3,800 lines from the end of the 3.11 job](docs/backlog/scenarios/UX-0558-the-failure-name-is-3800-lines-from-the-end.md)
- [UX-560](docs/backlog/scenarios/UX-0560-a-worktree-track-starts-from-origin-main.md) — [a worktree track starts from `origin/main`, whatever base its brief names](docs/backlog/scenarios/UX-0560-a-worktree-track-starts-from-origin-main.md)
- [UX-561](docs/backlog/scenarios/UX-0561-a-track-cannot-pass-its-own-commit-hook.md) — [a track that closes an item cannot pass its own pre-commit selector](docs/backlog/scenarios/UX-0561-a-track-cannot-pass-its-own-commit-hook.md)
- [UX-562](docs/backlog/scenarios/UX-0562-the-empty-backlog-reds-its-own-topic-guard.md) — [the guard that reds when the backlog it reads reaches zero open rows](docs/backlog/scenarios/UX-0562-the-empty-backlog-reds-its-own-topic-guard.md)
- [UX-586](docs/backlog/scenarios/UX-0586-the-premise-detector-reads-a-proxy.md) — [the premise detector reads a proxy](docs/backlog/scenarios/UX-0586-the-premise-detector-reads-a-proxy.md)
- [UX-587](docs/backlog/scenarios/UX-0587-the-reference-goes-stale-as-the-backlog-it-walks-grows.md) — [a guard whose cost is the backlog's size drifts past a reference `--adopt` cannot refresh](docs/backlog/scenarios/UX-0587-the-reference-goes-stale-as-the-backlog-it-walks-grows.md)
- [UX-579](docs/backlog/scenarios/UX-0579-the-docs-guard-reads-command-words-not-commands.md) — [the docs guard reads command words, not commands](docs/backlog/scenarios/UX-0579-the-docs-guard-reads-command-words-not-commands.md)
- [UX-588](docs/backlog/scenarios/UX-0588-the-python-floor-is-in-the-matrix-and-in-no-guard.md) — [the Python floor is in the CI matrix and in no guard](docs/backlog/scenarios/UX-0588-the-python-floor-is-in-the-matrix-and-in-no-guard.md)
- [UX-573](docs/backlog/scenarios/UX-0573-the-context-map-cannot-see-below-tools.md) — [the context map cannot see below `tools/`](docs/backlog/scenarios/UX-0573-the-context-map-cannot-see-below-tools.md)
- [UX-592](docs/backlog/scenarios/UX-0592-two-rail-harnesses-press-before-the-mark-they-depend-on.md) — [two rail harnesses press before the mark they depend on](docs/backlog/scenarios/UX-0592-two-rail-harnesses-press-before-the-mark-they-depend-on.md)
- [UX-585](docs/backlog/scenarios/UX-0585-the-card-s-guard-column-is-counted-not-read.md) — [the card's guard column is counted, not read](docs/backlog/scenarios/UX-0585-the-card-s-guard-column-is-counted-not-read.md)
- [UX-567](docs/backlog/scenarios/UX-0567-two-invariants-have-no-guard-and-one-has-no-code.md) — [two invariants have no guard, and one has no code](docs/backlog/scenarios/UX-0567-two-invariants-have-no-guard-and-one-has-no-code.md)
- [UX-568](docs/backlog/scenarios/UX-0568-the-spec-has-no-index-of-which-part-a-guard-holds.md) — [the spec has no index of which Part a guard holds](docs/backlog/scenarios/UX-0568-the-spec-has-no-index-of-which-part-a-guard-holds.md)
- [UX-589](docs/backlog/scenarios/UX-0589-the-namer-reads-a-junit-the-run-did-not-write.md) — [the failure namer reads a junit the run did not write](docs/backlog/scenarios/UX-0589-the-namer-reads-a-junit-the-run-did-not-write.md)
- [UX-605](docs/backlog/scenarios/UX-0605-the-touching-map-adopted-a-selection-that-is-everything.md) — [the touching map adopted a selection that is everything](docs/backlog/scenarios/UX-0605-the-touching-map-adopted-a-selection-that-is-everything.md)
- [UX-599](docs/backlog/scenarios/UX-0599-a-guard-pins-a-contract-version-by-typing-it.md) — [a guard pins a contract version by typing it](docs/backlog/scenarios/UX-0599-a-guard-pins-a-contract-version-by-typing-it.md)
- [UX-600](docs/backlog/scenarios/UX-0600-the-rules-card-has-one-guard-it-cannot-mark.md) — [the rules card has one guard it cannot mark](docs/backlog/scenarios/UX-0600-the-rules-card-has-one-guard-it-cannot-mark.md)
- [UX-590](docs/backlog/scenarios/UX-0590-the-context-map-s-non-path-claims-are-unguarded.md) — [the context map's non-path claims are unguarded](docs/backlog/scenarios/UX-0590-the-context-map-s-non-path-claims-are-unguarded.md)
- [UX-606](docs/backlog/scenarios/UX-0606-the-selectors-bound-is-measured-on-one-module.md) — [the selector's bound is measured on one module](docs/backlog/scenarios/UX-0606-the-selectors-bound-is-measured-on-one-module.md)
- [UX-609](docs/backlog/scenarios/UX-0609-the-invariants-docstring-lists-five-of-six-gates.md) — [the invariants docstring lists five of six gates](docs/backlog/scenarios/UX-0609-the-invariants-docstring-lists-five-of-six-gates.md)
- [UX-604](docs/backlog/scenarios/UX-0604-the-verification-log-clause-reads-the-entry-below.md) — [the verification-log clause reads the entry below it](docs/backlog/scenarios/UX-0604-the-verification-log-clause-reads-the-entry-below.md)
- [UX-618](docs/backlog/scenarios/UX-0618-the-step-that-fails-most-writes-no-record.md) — [the step that fails most writes no record](docs/backlog/scenarios/UX-0618-the-step-that-fails-most-writes-no-record.md)
- [UX-620](docs/backlog/scenarios/UX-0620-a-derived-count-re-dates-the-document-it-grounds.md) — [a derived count re-dates the document it grounds](docs/backlog/scenarios/UX-0620-a-derived-count-re-dates-the-document-it-grounds.md)
- [UX-619](docs/backlog/scenarios/UX-0619-four-small-tier-failures-nobody-can-name.md) — [four small-tier failures nobody can name](docs/backlog/scenarios/UX-0619-four-small-tier-failures-nobody-can-name.md)
- [UX-617](docs/backlog/scenarios/UX-0617-the-derived-count-cannot-see-an-unstaged-row.md) — [the derived count cannot see an unstaged row](docs/backlog/scenarios/UX-0617-the-derived-count-cannot-see-an-unstaged-row.md)
- [UX-614](docs/backlog/scenarios/UX-0614-a-track-starts-on-the-default-branch.md) — [a track starts on the default branch, not the round's](docs/backlog/scenarios/UX-0614-a-track-starts-on-the-default-branch.md)
- [UX-615](docs/backlog/scenarios/UX-0615-the-scratchpad-is-shared-between-tracks.md) — [the scratchpad is shared between tracks](docs/backlog/scenarios/UX-0615-the-scratchpad-is-shared-between-tracks.md)
- [UX-621](docs/backlog/scenarios/UX-0621-a-drift-gate-red-nobody-can-read.md) — [a drift-gate red nobody can read](docs/backlog/scenarios/UX-0621-a-drift-gate-red-nobody-can-read.md)
- [UX-624](docs/backlog/scenarios/UX-0624-the-cap-dropped-a-guard-that-was-not-noise.md) — [the cap dropped a guard that was not noise](docs/backlog/scenarios/UX-0624-the-cap-dropped-a-guard-that-was-not-noise.md)
- [UX-623](docs/backlog/scenarios/UX-0623-a-track-cannot-read-the-tree-it-was-copied-from.md) — [a track cannot read the tree it was copied from](docs/backlog/scenarios/UX-0623-a-track-cannot-read-the-tree-it-was-copied-from.md)
- [UX-626](docs/backlog/scenarios/UX-0626-a-brief-names-a-commit-nobody-resolved.md) — [a brief names a commit nobody resolved](docs/backlog/scenarios/UX-0626-a-brief-names-a-commit-nobody-resolved.md)
- [UX-625](docs/backlog/scenarios/UX-0625-reverting-a-mutation-can-discard-the-work.md) — [reverting a mutation can discard the work](docs/backlog/scenarios/UX-0625-reverting-a-mutation-can-discard-the-work.md)
- [UX-622](docs/backlog/scenarios/UX-0622-the-derived-count-and-its-guard-read-two-populations.md) — [the derived count and its guard read two populations](docs/backlog/scenarios/UX-0622-the-derived-count-and-its-guard-read-two-populations.md)
- [UX-627](docs/backlog/scenarios/UX-0627-closing-a-row-writes-done-open.md) — [closing a row writes `🟢 Done Open`](docs/backlog/scenarios/UX-0627-closing-a-row-writes-done-open.md)
- [UX-644](docs/backlog/scenarios/UX-0644-main-is-red-a-map-entry-under-the-cap-widened-a-module.md) — [main is red — a map entry under the cap widened a module](docs/backlog/scenarios/UX-0644-main-is-red-a-map-entry-under-the-cap-widened-a-module.md)
- [UX-649](docs/backlog/scenarios/UX-0649-the-spread-bound-was-set-on-one-machine.md) — [the spread bound was set on one machine](docs/backlog/scenarios/UX-0649-the-spread-bound-was-set-on-one-machine.md)
- [UX-645](docs/backlog/scenarios/UX-0645-the-census-floor-spends-half-the-width-bound.md) — [the census floor spends half the width bound](docs/backlog/scenarios/UX-0645-the-census-floor-spends-half-the-width-bound.md)
- [UX-656](docs/backlog/scenarios/UX-0656-main-is-red-a-closed-outcome-is-eight-lines-over-the-cap.md) — [main is red: a closed outcome is eight lines over the cap](docs/backlog/scenarios/UX-0656-main-is-red-a-closed-outcome-is-eight-lines-over-the-cap.md)
- [UX-657](docs/backlog/scenarios/UX-0657-the-priority-column-has-no-guard.md) — [the priority column has no guard](docs/backlog/scenarios/UX-0657-the-priority-column-has-no-guard.md)
- [UX-658](docs/backlog/scenarios/UX-0658-a-ninth-topic-exists-that-no-open-row-may-carry.md) — [a ninth topic exists that no open row may carry](docs/backlog/scenarios/UX-0658-a-ninth-topic-exists-that-no-open-row-may-carry.md)
- [UX-704](docs/backlog/scenarios/UX-0704-check-lists-the-backlog-once-per-row.md) — [`--check` lists the backlog once per row](docs/backlog/scenarios/UX-0704-check-lists-the-backlog-once-per-row.md)
- [UX-706](docs/backlog/scenarios/UX-0706-a-task-s-shape-is-derived-from-its-text-and-names-the-model-that-runs-it.md) — [a task's shape is derived from its text, and names the model that runs it](docs/backlog/scenarios/UX-0706-a-task-s-shape-is-derived-from-its-text-and-names-the-model-that-runs-it.md)
- [UX-693](docs/backlog/scenarios/UX-0693-the-lint-rule-set-widened-by-layer-in-one-auto-fix-commit-with-the-too.md) — [the lint rule set widened by layer, in one auto-fix commit, with the tools pinned](docs/backlog/scenarios/UX-0693-the-lint-rule-set-widened-by-layer-in-one-auto-fix-commit-with-the-too.md)
- [UX-700](docs/backlog/scenarios/UX-0700-the-symbol-index-and-codeql-declined-for-navigation.md) — [the symbol index — and CodeQL declined for navigation](docs/backlog/scenarios/UX-0700-the-symbol-index-and-codeql-declined-for-navigation.md)
- [UX-707](docs/backlog/scenarios/UX-0707-the-orchestrator-s-rebuilds-are-counted-and-priced-per-session.md) — [the orchestrator's rebuilds are counted and priced, per session](docs/backlog/scenarios/UX-0707-the-orchestrator-s-rebuilds-are-counted-and-priced-per-session.md)
- [UX-709](docs/backlog/scenarios/UX-0709-close-a-batch-of-ids-in-one-move.md) — [close a batch of ids in one `--move`](docs/backlog/scenarios/UX-0709-close-a-batch-of-ids-in-one-move.md)
- [UX-694](docs/backlog/scenarios/UX-0694-a-finding-baseline-and-a-size-ledger-for-what-has-no-identity.md) — [a finding baseline, and a size ledger for what has no identity](docs/backlog/scenarios/UX-0694-a-finding-baseline-and-a-size-ledger-for-what-has-no-identity.md)
- [UX-662](docs/backlog/scenarios/UX-0662-the-adopted-map-made-the-selector-guard-a-hundred-times-dearer.md) — [the adopted touching map made the selector guard a hundred times dearer](docs/backlog/scenarios/UX-0662-the-adopted-map-made-the-selector-guard-a-hundred-times-dearer.md)
- [UX-661](docs/backlog/scenarios/UX-0661-the-fourth-copy-of-the-topic-set-orders-a-release.md) — [the second copy of the topic set orders a release body](docs/backlog/scenarios/UX-0661-the-fourth-copy-of-the-topic-set-orders-a-release.md)
- [UX-687](docs/backlog/scenarios/UX-0687-the-impact-set-is-derived-by-one-tool-not-five-greps.md) — [the impact set is derived by one tool, not five greps](docs/backlog/scenarios/UX-0687-the-impact-set-is-derived-by-one-tool-not-five-greps.md)
- [UX-718](docs/backlog/scenarios/UX-0718-the-census-omits-the-guard-its-own-docstring-names.md) — [the census omits the guard its own docstring names](docs/backlog/scenarios/UX-0718-the-census-omits-the-guard-its-own-docstring-names.md)
- [UX-665](docs/backlog/scenarios/UX-0665-the-page-s-census-is-a-tool-so-a-walk-reads-it-instead-of-driving-it.md) — [the page's census is a tool, so a walk reads it instead of driving it](docs/backlog/scenarios/UX-0665-the-page-s-census-is-a-tool-so-a-walk-reads-it-instead-of-driving-it.md)
- [UX-685](docs/backlog/scenarios/UX-0685-exploration-is-a-seeded-scenario-and-every-finding-grows-the-answer-ke.md) — [exploration is a seeded scenario, and every finding grows the answer key](docs/backlog/scenarios/UX-0685-exploration-is-a-seeded-scenario-and-every-finding-grows-the-answer-ke.md)
- [UX-723](docs/backlog/scenarios/UX-0723-the-scenario-recipe-prints-commands-that-do-not-run.md) — [the scenario recipe prints commands that do not run](docs/backlog/scenarios/UX-0723-the-scenario-recipe-prints-commands-that-do-not-run.md)
- [UX-727](docs/backlog/scenarios/UX-0727-a-design-review-report-has-no-shape-a-guard-can-read.md) — [a design review report has no shape a guard can read](docs/backlog/scenarios/UX-0727-a-design-review-report-has-no-shape-a-guard-can-read.md)
- [UX-732](docs/backlog/scenarios/UX-0732-the-verification-logs-anchor-cannot-survive-a-merge.md) — [the verification log's anchor cannot survive a merge](docs/backlog/scenarios/UX-0732-the-verification-logs-anchor-cannot-survive-a-merge.md)
- [UX-731](docs/backlog/scenarios/UX-0731-a-ratio-guard-with-a-two-millisecond-denominator.md) — [a ratio guard with a two-millisecond denominator](docs/backlog/scenarios/UX-0731-a-ratio-guard-with-a-two-millisecond-denominator.md)
- [UX-736](docs/backlog/scenarios/UX-0736-the-architectures-status-table-is-a-third-copy-of-a-guarded-fact.md) — [the architecture's status table is a third copy of a guarded fact](docs/backlog/scenarios/UX-0736-the-architectures-status-table-is-a-third-copy-of-a-guarded-fact.md)
- [UX-730](docs/backlog/scenarios/UX-0730-a-derived-figure-over-the-whole-test-tree-has-no-refresh-route.md) — [a derived figure over the whole test tree has no refresh route](docs/backlog/scenarios/UX-0730-a-derived-figure-over-the-whole-test-tree-has-no-refresh-route.md)
- [UX-728](docs/backlog/scenarios/UX-0728-a-tracks-repro-runs-the-sessions-checkout-not-its-worktree.md) — [a track's repro runs the session's checkout, not its worktree](docs/backlog/scenarios/UX-0728-a-tracks-repro-runs-the-sessions-checkout-not-its-worktree.md)
- [UX-737](docs/backlog/scenarios/UX-0737-the-census-detectors-other-half-thirteen-guards-a-subprocess-hides.md) — [the census detector's other half — thirteen guards a subprocess hides](docs/backlog/scenarios/UX-0737-the-census-detectors-other-half-thirteen-guards-a-subprocess-hides.md)
- [UX-716](docs/backlog/scenarios/UX-0716-a-guard-whose-cost-is-its-population-has-no-refresh-route.md) — [a guard whose cost is its population has no refresh route](docs/backlog/scenarios/UX-0716-a-guard-whose-cost-is-its-population-has-no-refresh-route.md)
- [UX-692](docs/backlog/scenarios/UX-0692-the-invariants-hold-for-any-shape-a-seeded-sweep-over-generated-projec.md) — [the invariants hold for any shape — a seeded sweep over generated projects](docs/backlog/scenarios/UX-0692-the-invariants-hold-for-any-shape-a-seeded-sweep-over-generated-projec.md)
- [UX-691](docs/backlog/scenarios/UX-0691-a-flake-ledger-so-an-excursion-is-counted-before-it-is-a-flake.md) — [a flake ledger, so an excursion is counted before it is a flake](docs/backlog/scenarios/UX-0691-a-flake-ledger-so-an-excursion-is-counted-before-it-is-a-flake.md)
- [UX-702](docs/backlog/scenarios/UX-0702-a-performance-ratchet-at-the-gate.md) — [a performance ratchet at the gate](docs/backlog/scenarios/UX-0702-a-performance-ratchet-at-the-gate.md)
- [UX-712](docs/backlog/scenarios/UX-0712-the-size-ledger-for-what-has-no-finding-identity.md) — [the size ledger, for what has no finding identity](docs/backlog/scenarios/UX-0712-the-size-ledger-for-what-has-no-finding-identity.md)
- [UX-703](docs/backlog/scenarios/UX-0703-a-mutation-run-on-the-touched-modules-weekly.md) — [a mutation run on the touched modules, weekly](docs/backlog/scenarios/UX-0703-a-mutation-run-on-the-touched-modules-weekly.md)
- [UX-743](docs/backlog/scenarios/UX-0743-the-small-tier-backstop-was-sized-against-a-suite-half-this-size.md) — [the small tier's backstop was sized against a suite half this size](docs/backlog/scenarios/UX-0743-the-small-tier-backstop-was-sized-against-a-suite-half-this-size.md)
- [UX-696](docs/backlog/scenarios/UX-0696-the-register-s-unguarded-rows-no-round-in-code-a-dated-count-the-commi.md) — [the register's unguarded rows — no round in code, a dated count, the commit body](docs/backlog/scenarios/UX-0696-the-register-s-unguarded-rows-no-round-in-code-a-dated-count-the-commi.md)
- [UX-742](docs/backlog/scenarios/UX-0742-the-viewer-s-dead-exports-need-a-detector-eslint-cannot-be.md) — [the viewer's dead exports need a detector eslint cannot be](docs/backlog/scenarios/UX-0742-the-viewer-s-dead-exports-need-a-detector-eslint-cannot-be.md)
- [UX-705](docs/backlog/scenarios/UX-0705-the-burn-down-runs-on-the-reporters-model-a-batch-a-commit-never-a-supp.md) — [the burn-down runs on the reporters' model — a batch a commit, never a suppression](docs/backlog/scenarios/UX-0705-the-burn-down-runs-on-the-reporters-model-a-batch-a-commit-never-a-supp.md)
- [UX-747](docs/backlog/scenarios/UX-0747-the-derive-skill-s-own-example-crashes-the-tool-it-documents.md) — [the `derive` skill's own example crashes the tool it documents](docs/backlog/scenarios/UX-0747-the-derive-skill-s-own-example-crashes-the-tool-it-documents.md)
- [UX-745](docs/backlog/scenarios/UX-0745-a-track-can-authorise-its-own-baseline-growth-and-did.md) — [a track can authorise its own baseline growth, and did](docs/backlog/scenarios/UX-0745-a-track-can-authorise-its-own-baseline-growth-and-did.md)
- [UX-748](docs/backlog/scenarios/UX-0748-three-guards-read-a-narrower-population-than-the-sentence-they-check.md) — [three guards read a narrower population than the sentence they check](docs/backlog/scenarios/UX-0748-three-guards-read-a-narrower-population-than-the-sentence-they-check.md)
- [UX-752](docs/backlog/scenarios/UX-0752-the-guard-s-spelling-table-ran-out-at-forty.md) — [the guard's spelling table ran out at forty](docs/backlog/scenarios/UX-0752-the-guard-s-spelling-table-ran-out-at-forty.md)
- [UX-754](docs/backlog/scenarios/UX-0754-the-derived-figure-exclusion-cannot-read-a-merge.md) — [the derived-figure exclusion cannot read a merge](docs/backlog/scenarios/UX-0754-the-derived-figure-exclusion-cannot-read-a-merge.md)
- [UX-750](docs/backlog/scenarios/UX-0750-the-map-s-one-count-is-the-one-noun-the-guard-does-not-list.md) — [the map's one count is the one noun the guard does not list](docs/backlog/scenarios/UX-0750-the-map-s-one-count-is-the-one-noun-the-guard-does-not-list.md)
- [UX-751](docs/backlog/scenarios/UX-0751-the-landed-clause-reads-endpoints-where-the-open-clause-reads-the-range.md) — [the landed clause reads endpoints where the open clause reads the range](docs/backlog/scenarios/UX-0751-the-landed-clause-reads-endpoints-where-the-open-clause-reads-the-range.md)
- [UX-755](docs/backlog/scenarios/UX-0755-the-gate-and-ci-disagree-and-the-gate-is-the-one-that-is-wrong.md) — [the gate and CI disagree, and the gate is the one that is wrong](docs/backlog/scenarios/UX-0755-the-gate-and-ci-disagree-and-the-gate-is-the-one-that-is-wrong.md)
- [UX-762](docs/backlog/scenarios/UX-0762-the-gate-binds-to-a-branch-not-to-the-commit-that-is-pushed.md) — [the gate binds to a branch, not to the commit that is pushed](docs/backlog/scenarios/UX-0762-the-gate-binds-to-a-branch-not-to-the-commit-that-is-pushed.md)
- [UX-769](docs/backlog/scenarios/UX-0769-the-count-guard-matches-a-task-id.md) — [the count guard matches a task id, not a count](docs/backlog/scenarios/UX-0769-the-count-guard-matches-a-task-id.md)
- [UX-770](docs/backlog/scenarios/UX-0770-the-cost-row-median-sits-on-a-tie.md) — [the cost row's median sits on a tie, and the population moves under it](docs/backlog/scenarios/UX-0770-the-cost-row-median-sits-on-a-tie.md)
- [UX-768](docs/backlog/scenarios/UX-0768-the-closing-note-is-a-shell-argument-and-its-backticks-run.md) — [the closing note is a shell argument, and its backticks run](docs/backlog/scenarios/UX-0768-the-closing-note-is-a-shell-argument-and-its-backticks-run.md)
- [UX-766](docs/backlog/scenarios/UX-0766-the-forced-baseline-is-loud-only-until-it-is-committed.md) — [the forced baseline is loud only until it is committed](docs/backlog/scenarios/UX-0766-the-forced-baseline-is-loud-only-until-it-is-committed.md)
- [UX-767](docs/backlog/scenarios/UX-0767-the-push-gate-sees-one-channel-and-the-round-used-another.md) — [the push gate sees one channel, and the round used another](docs/backlog/scenarios/UX-0767-the-push-gate-sees-one-channel-and-the-round-used-another.md)
- [UX-759](docs/backlog/scenarios/UX-0759-the-register-s-id-column-loses-a-subset-in-silence.md) — [the register's id column loses a subset in silence](docs/backlog/scenarios/UX-0759-the-register-s-id-column-loses-a-subset-in-silence.md)
- [UX-760](docs/backlog/scenarios/UX-0760-six-more-files-build-against-the-broken-reserve.md) — [six more files build against the broken reserve](docs/backlog/scenarios/UX-0760-six-more-files-build-against-the-broken-reserve.md)
- [UX-776](docs/backlog/scenarios/UX-0776-a-derivation-from-git-history-is-a-property-of-the-clone.md) — [a derivation from git history is a property of the clone](docs/backlog/scenarios/UX-0776-a-derivation-from-git-history-is-a-property-of-the-clone.md)
- [UX-771](docs/backlog/scenarios/UX-0771-two-more-documents-number-sections-and-no-guard-reads-them.md) — [two more documents number sections, and no guard reads them](docs/backlog/scenarios/UX-0771-two-more-documents-number-sections-and-no-guard-reads-them.md)
- [UX-772](docs/backlog/scenarios/UX-0772-the-first-date-in-a-document-is-not-its-dateline.md) — [the first date in a document is not its dateline](docs/backlog/scenarios/UX-0772-the-first-date-in-a-document-is-not-its-dateline.md)
- [UX-773](docs/backlog/scenarios/UX-0773-a-killed-worker-leaks-a-browser-and-its-profile.md) — [a killed worker leaks a browser and its profile](docs/backlog/scenarios/UX-0773-a-killed-worker-leaks-a-browser-and-its-profile.md)
- [UX-781](docs/backlog/scenarios/UX-0781-ci-truncates-the-history-it-just-fetched-in-full.md) — [CI truncates the history it just fetched in full](docs/backlog/scenarios/UX-0781-ci-truncates-the-history-it-just-fetched-in-full.md)
- [UX-783](docs/backlog/scenarios/UX-0783-two-tier-rules-disagree-and-a-sweep-does-not-wait.md) — [two tier rules disagree about one file, and a sweep does not wait for what it killed](docs/backlog/scenarios/UX-0783-two-tier-rules-disagree-and-a-sweep-does-not-wait.md)
- [UX-784](docs/backlog/scenarios/UX-0784-one-fetch-depth-anywhere-satisfied-a-sentence-about-every-job.md) — [one `fetch-depth: 0` anywhere satisfied a sentence about every job](docs/backlog/scenarios/UX-0784-one-fetch-depth-anywhere-satisfied-a-sentence-about-every-job.md)
- [UX-698](docs/backlog/scenarios/UX-0698-the-gate-only-shelf-on-github-code-scanning-a-lockfile-and-audit-depen.md) — [the gate-only shelf on GitHub — code scanning, a lockfile and audit, Dependabot, secret scanning](docs/backlog/scenarios/UX-0698-the-gate-only-shelf-on-github-code-scanning-a-lockfile-and-audit-depen.md)
- [UX-793](docs/backlog/scenarios/UX-0793-a-retrospective-verifier-reads-the-tracks-tip-and-not-the-suite.md) — [a retrospective verifier reads the track's tip, and not the suite](docs/backlog/scenarios/UX-0793-a-retrospective-verifier-reads-the-tracks-tip-and-not-the-suite.md)
- [UX-785](docs/backlog/scenarios/UX-0785-the-flake-census-clears-any-file-a-task-ever-mentioned.md) — [the flake census clears any file a task ever mentioned](docs/backlog/scenarios/UX-0785-the-flake-census-clears-any-file-a-task-ever-mentioned.md)
- [UX-786](docs/backlog/scenarios/UX-0786-the-flake-ledgers-adopt-is-never-run-against-a-non-empty-ledger.md) — [the flake ledger's adopt is never run against a non-empty ledger](docs/backlog/scenarios/UX-0786-the-flake-ledgers-adopt-is-never-run-against-a-non-empty-ledger.md)
- [UX-792](docs/backlog/scenarios/UX-0792-the-perf-carry-key-is-scoped-to-a-branch-by-nothing.md) — [the perf-carry key is scoped to a branch by nothing](docs/backlog/scenarios/UX-0792-the-perf-carry-key-is-scoped-to-a-branch-by-nothing.md)
- [UX-787](docs/backlog/scenarios/UX-0787-the-size-ledger-cannot-record-a-shrink-while-any-cell-grew.md) — [the size ledger cannot record a shrink while any cell grew](docs/backlog/scenarios/UX-0787-the-size-ledger-cannot-record-a-shrink-while-any-cell-grew.md)
- [UX-788](docs/backlog/scenarios/UX-0788-the-size-ledger-trusts-a-broken-pylint.md) — [the size ledger trusts a broken pylint](docs/backlog/scenarios/UX-0788-the-size-ledger-trusts-a-broken-pylint.md)
- [UX-794](docs/backlog/scenarios/UX-0794-the-ledgers-count-word-stopped-at-ninety-nine.md) — [the ledger's count word stopped at ninety-nine](docs/backlog/scenarios/UX-0794-the-ledgers-count-word-stopped-at-ninety-nine.md)
- [UX-697](docs/backlog/scenarios/UX-0697-a-type-error-ratchet-contracts-first.md) — [a type-error ratchet, contracts first](docs/backlog/scenarios/UX-0697-a-type-error-ratchet-contracts-first.md)
- [UX-790](docs/backlog/scenarios/UX-0790-the-mutation-runs-classifier-has-no-fast-guard.md) — [the mutation run's classifier has no fast guard](docs/backlog/scenarios/UX-0790-the-mutation-runs-classifier-has-no-fast-guard.md)
- [UX-764](docs/backlog/scenarios/UX-0764-two-register-caps-are-guarded-and-two-are-honour-system.md) — [two Register caps are guarded and two are honour-system](docs/backlog/scenarios/UX-0764-two-register-caps-are-guarded-and-two-are-honour-system.md)
- [UX-795](docs/backlog/scenarios/UX-0795-the-focus-guard-measures-after-a-fixed-sleep-and-one-runner-was-slower.md) — [the focus guard measures after a fixed sleep, and one runner was slower](docs/backlog/scenarios/UX-0795-the-focus-guard-measures-after-a-fixed-sleep-and-one-runner-was-slower.md)
- [UX-789](docs/backlog/scenarios/UX-0789-a-baseline-entry-carries-a-key-the-tool-never-reads.md) — [a baseline entry carries a key the tool never reads](docs/backlog/scenarios/UX-0789-a-baseline-entry-carries-a-key-the-tool-never-reads.md)
- [UX-775](docs/backlog/scenarios/UX-0775-two-files-still-build-against-the-ambient-home.md) — [two files still build against the ambient HOME](docs/backlog/scenarios/UX-0775-two-files-still-build-against-the-ambient-home.md)
- [UX-741](docs/backlog/scenarios/UX-0741-the-spine-s-ground-truth-reads-wall-clock-and-a-loaded-host-reds-it.md) — [the spine's ground truth reads wall clock, and a loaded host reds it](docs/backlog/scenarios/UX-0741-the-spine-s-ground-truth-reads-wall-clock-and-a-loaded-host-reds-it.md)
- [UX-690](docs/backlog/scenarios/UX-0690-the-suite-has-a-shape-budget-and-a-feature-files-its-test-analysis.md) — [the suite has a shape budget, and a feature files its test analysis](docs/backlog/scenarios/UX-0690-the-suite-has-a-shape-budget-and-a-feature-files-its-test-analysis.md)
- [UX-796](docs/backlog/scenarios/UX-0796-the-host-sampler-claims-more-busy-cores-than-the-host-has-under-load.md) — [the host sampler claims more busy cores than the host has, under load](docs/backlog/scenarios/UX-0796-the-host-sampler-claims-more-busy-cores-than-the-host-has-under-load.md)
- [UX-801](docs/backlog/scenarios/UX-0801-bst-show-writes-the-cas-and-two-files-still-run-it-in-the-ambient-home.md) — [`bst show` writes the CAS, and two files still run it in the ambient HOME](docs/backlog/scenarios/UX-0801-bst-show-writes-the-cas-and-two-files-still-run-it-in-the-ambient-home.md)
- [UX-802](docs/backlog/scenarios/UX-0802-the-baseline-guard-files-spawn-pyright-sixteen-times.md) — [the baseline guard files spawn pyright sixteen times](docs/backlog/scenarios/UX-0802-the-baseline-guard-files-spawn-pyright-sixteen-times.md)
- [UX-803](docs/backlog/scenarios/UX-0803-a-step-change-in-a-file-s-cost-takes-three-main-pushes-to-reach-the-reference.md) — [a step change in a file's cost takes three main pushes to reach the reference](docs/backlog/scenarios/UX-0803-a-step-change-in-a-file-s-cost-takes-three-main-pushes-to-reach-the-reference.md)
- [UX-782](docs/backlog/scenarios/UX-0782-the-register-derives-its-rounds-from-git-log.md) — [the register derives its rounds from `git log`, which is a property of the clone](docs/backlog/scenarios/UX-0782-the-register-derives-its-rounds-from-git-log.md)
- [UX-797](docs/backlog/scenarios/UX-0797-eight-identical-sleeps-spread-past-a-tenth-under-organic-load.md) — [eight identical sleeps spread past a tenth, under organic load](docs/backlog/scenarios/UX-0797-eight-identical-sleeps-spread-past-a-tenth-under-organic-load.md)
- [UX-804](docs/backlog/scenarios/UX-0804-the-diagnostics-performance-guard-is-a-typed-ten-seconds-of-wall-clock.md) — [the diagnostics performance guard is a typed ten seconds of wall clock](docs/backlog/scenarios/UX-0804-the-diagnostics-performance-guard-is-a-typed-ten-seconds-of-wall-clock.md)
- [UX-811](docs/backlog/scenarios/UX-0811-the-commit-body-gate-reads-dependabot-s-generated-bodies.md) — [the commit-body gate reads Dependabot's generated bodies](docs/backlog/scenarios/UX-0811-the-commit-body-gate-reads-dependabot-s-generated-bodies.md)
- [UX-812](docs/backlog/scenarios/UX-0812-the-impact-guard-needs-an-open-analysis-row-to-be-green.md) — [the impact guard needs an open analysis row to be green](docs/backlog/scenarios/UX-0812-the-impact-guard-needs-an-open-analysis-row-to-be-green.md)
- [UX-813](docs/backlog/scenarios/UX-0813-the-history-row-s-count-is-right-because-two-errors-cancel.md) — [the history row's count is right because two errors cancel](docs/backlog/scenarios/UX-0813-the-history-row-s-count-is-right-because-two-errors-cancel.md)

**docs**

- [UX-548](docs/backlog/scenarios/UX-0548-round-80s-viewer-axis-reaches-no-guide.md) — [five mechanisms round 80 shipped, and no guide names one](docs/backlog/scenarios/UX-0548-round-80s-viewer-axis-reaches-no-guide.md)
- [UX-552](docs/backlog/scenarios/UX-0552-the-alias-table-is-two-rows-short.md) — [the CLI guide's alias table is two rows short](docs/backlog/scenarios/UX-0552-the-alias-table-is-two-rows-short.md)
- [UX-549](docs/backlog/scenarios/UX-0549-five-counted-figures-a-reader-reads-as-current.md) — [five counted figures, read as current, wrong](docs/backlog/scenarios/UX-0549-five-counted-figures-a-reader-reads-as-current.md)
- [UX-551](docs/backlog/scenarios/UX-0551-the-loop-is-planned-against-a-suite-that-is-gone.md) — [every session plans its loop against a suite 62% faster than the real one](docs/backlog/scenarios/UX-0551-the-loop-is-planned-against-a-suite-that-is-gone.md)
- [UX-556](docs/backlog/scenarios/UX-0556-the-spec-carries-the-sentence-ux-549-fixed.md) — [the spec still says "the last four are written but not printable"](docs/backlog/scenarios/UX-0556-the-spec-carries-the-sentence-ux-549-fixed.md)
- [UX-566](docs/backlog/scenarios/UX-0566-two-recommended-parts-describe-a-tool-that-was-never-built-that-way.md) — [two "recommended" Parts describe a tool that was never built that way](docs/backlog/scenarios/UX-0566-two-recommended-parts-describe-a-tool-that-was-never-built-that-way.md)
- [UX-576](docs/backlog/scenarios/UX-0576-the-question-count-is-stated-three-ways.md) — [the question count is stated three ways](docs/backlog/scenarios/UX-0576-the-question-count-is-stated-three-ways.md)
- [UX-570](docs/backlog/scenarios/UX-0570-the-capture-workflow-document-describes-a-workflow-that-has-moved-on.md) — [the capture workflow document describes a workflow that has moved on](docs/backlog/scenarios/UX-0570-the-capture-workflow-document-describes-a-workflow-that-has-moved-on.md)
- [UX-572](docs/backlog/scenarios/UX-0572-by-construction-survived-the-construction-it-now-depends-on.md) — ["by construction" survived the construction it now depends on](docs/backlog/scenarios/UX-0572-by-construction-survived-the-construction-it-now-depends-on.md)
- [UX-571](docs/backlog/scenarios/UX-0571-the-ingestion-facts-were-confirmed-on-a-buildstream-this-machine-no-lo.md) — [the ingestion facts were confirmed on a BuildStream this machine no longer has](docs/backlog/scenarios/UX-0571-the-ingestion-facts-were-confirmed-on-a-buildstream-this-machine-no-lo.md)
- [UX-582](docs/backlog/scenarios/UX-0582-the-styleguide-s-ledger-says-seven-sections-have-no-guard.md) — [the styleguide's ledger says seven sections have no guard](docs/backlog/scenarios/UX-0582-the-styleguide-s-ledger-says-seven-sections-have-no-guard.md)
- [UX-583](docs/backlog/scenarios/UX-0583-the-round-history-is-typed-and-three-rounds-are-missing-from-it.md) — [the round history is typed, and three rounds are missing from it](docs/backlog/scenarios/UX-0583-the-round-history-is-typed-and-three-rounds-are-missing-from-it.md)
- [UX-581](docs/backlog/scenarios/UX-0581-a-direction-has-no-status-so-a-tail-goes-silent.md) — [a direction has no status, so a tail goes silent](docs/backlog/scenarios/UX-0581-a-direction-has-no-status-so-a-tail-goes-silent.md)
- [UX-580](docs/backlog/scenarios/UX-0580-the-roles-table-says-nothing-aggregates-across-builds.md) — [the roles table says nothing aggregates across builds](docs/backlog/scenarios/UX-0580-the-roles-table-says-nothing-aggregates-across-builds.md)
- [UX-569](docs/backlog/scenarios/UX-0569-the-architecture-document-s-prose-is-not-what-its-guards-read.md) — [the architecture document's prose is not what its guards read](docs/backlog/scenarios/UX-0569-the-architecture-document-s-prose-is-not-what-its-guards-read.md)
- [UX-578](docs/backlog/scenarios/UX-0578-the-verbatim-blocks-that-are-neither-dated-nor-fresh.md) — [the verbatim blocks that are neither dated nor fresh](docs/backlog/scenarios/UX-0578-the-verbatim-blocks-that-are-neither-dated-nor-fresh.md)
- [UX-584](docs/backlog/scenarios/UX-0584-the-figures-nothing-reads-thirteen-stale-numbers-in-the-process-layer.md) — [the figures nothing reads — thirteen stale numbers in the process layer](docs/backlog/scenarios/UX-0584-the-figures-nothing-reads-thirteen-stale-numbers-in-the-process-layer.md)
- [UX-591](docs/backlog/scenarios/UX-0591-the-architecture-review-log-is-in-no-index.md) — [the architecture review log is in no index](docs/backlog/scenarios/UX-0591-the-architecture-review-log-is-in-no-index.md)
- [UX-603](docs/backlog/scenarios/UX-0603-the-python-floor-reaches-no-reader.md) — [the Python floor reaches no reader](docs/backlog/scenarios/UX-0603-the-python-floor-reaches-no-reader.md)
- [UX-607](docs/backlog/scenarios/UX-0607-a-paragraph-in-the-guide-is-a-two-file-change.md) — [a paragraph in the guide is a two-file change](docs/backlog/scenarios/UX-0607-a-paragraph-in-the-guide-is-a-two-file-change.md)
- [UX-608](docs/backlog/scenarios/UX-0608-fifteen-commands-the-context-map-never-names.md) — [fifteen commands the context map never names](docs/backlog/scenarios/UX-0608-fifteen-commands-the-context-map-never-names.md)
- [UX-601](docs/backlog/scenarios/UX-0601-two-guard-ledgers-of-the-same-kind.md) — [two guard ledgers of the same kind, two mechanisms](docs/backlog/scenarios/UX-0601-two-guard-ledgers-of-the-same-kind.md)
- [UX-616](docs/backlog/scenarios/UX-0616-the-coupling-runs-the-other-way-too.md) — [the coupling runs the other way too](docs/backlog/scenarios/UX-0616-the-coupling-runs-the-other-way-too.md)
- [UX-597](docs/backlog/scenarios/UX-0597-three-release-rows-and-no-tag.md) — [three release rows and no tag](docs/backlog/scenarios/UX-0597-three-release-rows-and-no-tag.md)
- [UX-634](docs/backlog/scenarios/UX-0634-the-tag-is-cut-and-nothing-is-published.md) — [the tag is cut and nothing is published](docs/backlog/scenarios/UX-0634-the-tag-is-cut-and-nothing-is-published.md)
- [UX-633](docs/backlog/scenarios/UX-0633-a-release-tag-names-a-commit-main-cannot-reach.md) — [a release tag names a commit `main` cannot reach](docs/backlog/scenarios/UX-0633-a-release-tag-names-a-commit-main-cannot-reach.md)
- [UX-630](docs/backlog/scenarios/UX-0630-two-environment-variables-no-inventory-sees.md) — [two environment variables no inventory sees](docs/backlog/scenarios/UX-0630-two-environment-variables-no-inventory-sees.md)
- [UX-631](docs/backlog/scenarios/UX-0631-the-context-map-guard-cannot-see-a-package-file.md) — [the context map's guard cannot see a file inside a package](docs/backlog/scenarios/UX-0631-the-context-map-guard-cannot-see-a-package-file.md)
- [UX-632](docs/backlog/scenarios/UX-0632-the-touching-figure-is-the-sample-its-own-round-disproved.md) — [the touching figure is the sample its own round disproved](docs/backlog/scenarios/UX-0632-the-touching-figure-is-the-sample-its-own-round-disproved.md)
- [UX-635](docs/backlog/scenarios/UX-0635-the-inventory-stops-at-one-namespace.md) — [the environment inventory stops at one namespace](docs/backlog/scenarios/UX-0635-the-inventory-stops-at-one-namespace.md)
- [UX-636](docs/backlog/scenarios/UX-0636-eighty-published-keys-no-document-names.md) — [eighty published keys no document names](docs/backlog/scenarios/UX-0636-eighty-published-keys-no-document-names.md)
- [UX-651](docs/backlog/scenarios/UX-0651-the-spec-s-part-32-block-is-two-ids-behind.md) — [the spec's Part 32 block is two ids behind](docs/backlog/scenarios/UX-0651-the-spec-s-part-32-block-is-two-ids-behind.md)
- [UX-652](docs/backlog/scenarios/UX-0652-the-currency-guard-resolves-to-a-day-and-a-day-holds-three-rounds.md) — [the currency guard resolves to a day, and a day holds three rounds](docs/backlog/scenarios/UX-0652-the-currency-guard-resolves-to-a-day-and-a-day-holds-three-rounds.md)
- [UX-653](docs/backlog/scenarios/UX-0653-a-contract-bump-rewrites-the-record-of-what-it-superseded.md) — [a contract bump rewrites the record of what it superseded](docs/backlog/scenarios/UX-0653-a-contract-bump-rewrites-the-record-of-what-it-superseded.md)
- [UX-655](docs/backlog/scenarios/UX-0655-a-contract-bump-landed-one-level-below-the-key-population.md) — [a contract bump landed one level below the key population](docs/backlog/scenarios/UX-0655-a-contract-bump-landed-one-level-below-the-key-population.md)
- [UX-663](docs/backlog/scenarios/UX-0663-reading-and-checking-run-on-a-smaller-model-and-the-frontmatter-says-s.md) — [reading and checking run on a smaller model, and the frontmatter says so](docs/backlog/scenarios/UX-0663-reading-and-checking-run-on-a-smaller-model-and-the-frontmatter-says-s.md)
- [UX-664](docs/backlog/scenarios/UX-0664-the-walk-and-the-design-review-are-protocols-not-prompts.md) — [the walk and the design review are protocols, not prompts](docs/backlog/scenarios/UX-0664-the-walk-and-the-design-review-are-protocols-not-prompts.md)
- [UX-710](docs/backlog/scenarios/UX-0710-a-ledger-row-is-derived-from-the-transcript-not-typed.md) — [a ledger row is derived from the transcript, not typed](docs/backlog/scenarios/UX-0710-a-ledger-row-is-derived-from-the-transcript-not-typed.md)
- [UX-660](docs/backlog/scenarios/UX-0660-one-sentence-two-figures-one-guarded.md) — [one sentence, two line numbers, and only one of them is guarded](docs/backlog/scenarios/UX-0660-one-sentence-two-figures-one-guarded.md)
- [UX-711](docs/backlog/scenarios/UX-0711-a-tool-result-longer-than-a-screen-goes-to-a-file.md) — [a tool result longer than a screen goes to a file](docs/backlog/scenarios/UX-0711-a-tool-result-longer-than-a-screen-goes-to-a-file.md)
- [UX-701](docs/backlog/scenarios/UX-0701-the-self-review-skill-the-existing-policy-on-the-diff-on-the-reporters.md) — [the `self-review` skill — the existing policy on the diff, on the reporters' model](docs/backlog/scenarios/UX-0701-the-self-review-skill-the-existing-policy-on-the-diff-on-the-reporters.md)
- [UX-688](docs/backlog/scenarios/UX-0688-every-task-carries-an-area-and-the-area-pages-are-generated.md) — [every task carries an area, and the area pages are generated](docs/backlog/scenarios/UX-0688-every-task-carries-an-area-and-the-area-pages-are-generated.md)
- [UX-686](docs/backlog/scenarios/UX-0686-a-release-waits-for-the-walk-that-read-its-candidate.md) — [a release waits for the walk that read its candidate](docs/backlog/scenarios/UX-0686-a-release-waits-for-the-walk-that-read-its-candidate.md)
- [UX-713](docs/backlog/scenarios/UX-0713-the-skill-that-runs-the-review-is-named-by-neither-document.md) — [the skill that runs the review is named by neither document](docs/backlog/scenarios/UX-0713-the-skill-that-runs-the-review-is-named-by-neither-document.md)
- [UX-714](docs/backlog/scenarios/UX-0714-the-orchestrators-share-is-a-bare-figure-that-has-moved.md) — [the orchestrator's share is a bare figure that has moved](docs/backlog/scenarios/UX-0714-the-orchestrators-share-is-a-bare-figure-that-has-moved.md)
- [UX-715](docs/backlog/scenarios/UX-0715-fifteen-viewer-modules-in-a-passage-with-no-date.md) — [fifteen viewer modules, in a passage with no date](docs/backlog/scenarios/UX-0715-fifteen-viewer-modules-in-a-passage-with-no-date.md)
- [UX-734](docs/backlog/scenarios/UX-0734-three-counted-figures-in-three-documents-and-no-guard-reads-any.md) — [three counted figures in three documents, and no guard reads any](docs/backlog/scenarios/UX-0734-three-counted-figures-in-three-documents-and-no-guard-reads-any.md)
- [UX-735](docs/backlog/scenarios/UX-0735-the-attachment-guides-export-size-measures-a-capture-not-in-the-tree.md) — [the attachment guide's export size measures a capture not in the tree](docs/backlog/scenarios/UX-0735-the-attachment-guides-export-size-measures-a-capture-not-in-the-tree.md)
- [UX-666](docs/backlog/scenarios/UX-0666-a-subagent-s-cost-is-written-down-and-its-friction-with-it.md) — [a subagent's cost is written down, and its friction with it](docs/backlog/scenarios/UX-0666-a-subagent-s-cost-is-written-down-and-its-friction-with-it.md)
- [UX-708](docs/backlog/scenarios/UX-0708-the-first-batch-under-the-pipeline-priced-per-shape.md) — [the first batch under the pipeline, priced per shape](docs/backlog/scenarios/UX-0708-the-first-batch-under-the-pipeline-priced-per-shape.md)
- [UX-746](docs/backlog/scenarios/UX-0746-four-workflows-are-on-no-map-and-the-map-s-guard-cannot-see-them.md) — [four workflows are on no map, and the map's guard cannot see them](docs/backlog/scenarios/UX-0746-four-workflows-are-on-no-map-and-the-map-s-guard-cannot-see-them.md)
- [UX-749](docs/backlog/scenarios/UX-0749-a-citation-that-looks-like-a-path-and-a-count-of-branches-that-moved.md) — [a citation that looks like a path, and a count of branches that moved](docs/backlog/scenarios/UX-0749-a-citation-that-looks-like-a-path-and-a-count-of-branches-that-moved.md)
- [UX-756](docs/backlog/scenarios/UX-0756-the-spread-rule-names-a-new-file-when-an-import-is-enough.md) — [the spread rule names a new file when an import is enough](docs/backlog/scenarios/UX-0756-the-spread-rule-names-a-new-file-when-an-import-is-enough.md)
- [UX-761](docs/backlog/scenarios/UX-0761-the-verifier-is-mandated-in-the-one-document-the-guide-outranks.md) — [the verifier is mandated in the one document the guide outranks](docs/backlog/scenarios/UX-0761-the-verifier-is-mandated-in-the-one-document-the-guide-outranks.md)
- [UX-757](docs/backlog/scenarios/UX-0757-the-four-rounds-the-register-names-have-no-document.md) — [the four rounds the register names have no document](docs/backlog/scenarios/UX-0757-the-four-rounds-the-register-names-have-no-document.md)
- [UX-763](docs/backlog/scenarios/UX-0763-no-document-says-what-closing-a-round-owes.md) — [no document says what closing a round owes](docs/backlog/scenarios/UX-0763-no-document-says-what-closing-a-round-owes.md)
- [UX-765](docs/backlog/scenarios/UX-0765-two-process-cross-references-point-at-numbers-that-are-not-there.md) — [two process cross-references point at numbers that are not there](docs/backlog/scenarios/UX-0765-two-process-cross-references-point-at-numbers-that-are-not-there.md)
- [UX-791](docs/backlog/scenarios/UX-0791-an-orphan-row-in-the-architecture-table-is-invisible.md) — [an orphan row in the architecture table is invisible](docs/backlog/scenarios/UX-0791-an-orphan-row-in-the-architecture-table-is-invisible.md)
- [UX-778](docs/backlog/scenarios/UX-0778-the-docs-index-counts-two-guards-where-four-fire.md) — [the docs index counts two guards where four fire](docs/backlog/scenarios/UX-0778-the-docs-index-counts-two-guards-where-four-fire.md)
- [UX-744](docs/backlog/scenarios/UX-0744-no-register-says-which-rounds-exist-and-four-records-disagree.md) — [no register says which rounds exist, and four records disagree](docs/backlog/scenarios/UX-0744-no-register-says-which-rounds-exist-and-four-records-disagree.md)
- [UX-779](docs/backlog/scenarios/UX-0779-the-readme-prints-two-wall-clocks-the-guide-says-are-not-the-suites.md) — [the README prints two wall clocks the guide says are not the suite's](docs/backlog/scenarios/UX-0779-the-readme-prints-two-wall-clocks-the-guide-says-are-not-the-suites.md)
- [UX-777](docs/backlog/scenarios/UX-0777-the-nine-page-built-sections-are-thirteen-in-two-documents.md) — [the nine page-built sections are thirteen, in two documents](docs/backlog/scenarios/UX-0777-the-nine-page-built-sections-are-thirteen-in-two-documents.md)
- [UX-780](docs/backlog/scenarios/UX-0780-the-map-says-a-shelf-shipped-and-one-linter-did.md) — [the map says a shelf shipped, and one linter did](docs/backlog/scenarios/UX-0780-the-map-says-a-shelf-shipped-and-one-linter-did.md)
- [UX-774](docs/backlog/scenarios/UX-0774-the-guide-is-at-its-band-ceiling-and-every-round-pays-a-trim.md) — [the guide is at its band ceiling, and every round pays a trim](docs/backlog/scenarios/UX-0774-the-guide-is-at-its-band-ceiling-and-every-round-pays-a-trim.md)
- [UX-798](docs/backlog/scenarios/UX-0798-the-directions-row-counts-a-round-s-closes-by-hand.md) — [the directions row counts a round's closes by hand](docs/backlog/scenarios/UX-0798-the-directions-row-counts-a-round-s-closes-by-hand.md)
- [UX-799](docs/backlog/scenarios/UX-0799-the-map-row-for-the-baseline-tool-names-one-of-its-two-modes.md) — [the map row for the baseline tool names one of its two modes](docs/backlog/scenarios/UX-0799-the-map-row-for-the-baseline-tool-names-one-of-its-two-modes.md)
- [UX-695](docs/backlog/scenarios/UX-0695-the-refactor-stream-takes-the-ledger-s-top-row-renderers-first.md) — [the refactor stream takes the ledger's top row — renderers first](docs/backlog/scenarios/UX-0695-the-refactor-stream-takes-the-ledger-s-top-row-renderers-first.md)
- [UX-806](docs/backlog/scenarios/UX-0806-the-plane-2-chapter-moves-into-the-native-trace-area-page.md) — [the Plane 2 chapter moves into the native-trace area page](docs/backlog/scenarios/UX-0806-the-plane-2-chapter-moves-into-the-native-trace-area-page.md)
- [UX-807](docs/backlog/scenarios/UX-0807-the-projection-chapter-moves-into-the-replay-area-page.md) — [the projection chapter moves into the replay area page](docs/backlog/scenarios/UX-0807-the-projection-chapter-moves-into-the-replay-area-page.md)
- [UX-810](docs/backlog/scenarios/UX-0810-the-plane-3-chapter-moves-into-the-tools-area-page.md) — [the Plane 3 chapter moves into the tools area page](docs/backlog/scenarios/UX-0810-the-plane-3-chapter-moves-into-the-tools-area-page.md)
- [UX-814](docs/backlog/scenarios/UX-0814-the-map-s-commit-body-row-is-behind-the-app-author-skip.md) — [the map's commit-body row is behind the App-author skip](docs/backlog/scenarios/UX-0814-the-map-s-commit-body-row-is-behind-the-app-author-skip.md)
- [UX-815](docs/backlog/scenarios/UX-0815-the-ingestion-path-chapter-moves-into-the-tools-area-page.md) — [the ingestion-path chapter moves into the tools area page](docs/backlog/scenarios/UX-0815-the-ingestion-path-chapter-moves-into-the-tools-area-page.md)
- [UX-816](docs/backlog/scenarios/UX-0816-the-bga-area-s-five-chapters-move-into-its-page.md) — [the bga area's five chapters move into its page](docs/backlog/scenarios/UX-0816-the-bga-area-s-five-chapters-move-into-its-page.md)
- [UX-689](docs/backlog/scenarios/UX-0689-the-architecture-document-moves-into-the-area-pages-one-track-at-a-tim.md) — [the architecture document moves into the area pages, one track at a time](docs/backlog/scenarios/UX-0689-the-architecture-document-moves-into-the-area-pages-one-track-at-a-tim.md)

<!-- /generated -->

## 0.4.0 — a capture you can carry (2026-09-03)

Named for what it makes possible: a capture leaves the machine that
took it. `bga bundle --export` writes an archive with a manifest of
every member's path, presence and contract version; `--load` refuses a
bundle it cannot read in full rather than half-reading it. The two
contracts under that — the capture directory itself, written down as
`capture-layout/v1`, and the host's own memory while the build ran —
are what made the archive derivable rather than a list someone keeps
current.

The state below is also the first one this ledger has recorded
honestly. `0.3.0`'s block was edited five times after it was written,
which is how five contracts that did not exist on 2026-08-27 came to
sit inside a row dated that day. `UX-550` restored it and froze it: a
superseded release row now carries a digest of its own state, and the
guard reddens on an edit instead of accepting it.

**Contract delta:** two bumped and three new, which makes the row
`breaking`. `analyze/v4 → v5` (`UX-535`) removes
`graph_summary.total_elements`, `.critical_path_length` and
`.max_parallelism`, three facts the same document already published
under `graph_metrics`. `plane2/v2 → v3` (`UX-384`) drops the element
names embedded in every redundancy finding — 78% of that section at 40
elements and 99% at 1,200. New: `capture-layout/v1` (`UX-381`, the
capture directory as a contract, specification 32.6),
`host-samples/v1` (`UX-378`, the host's memory and swap while the
build ran) and `bundle-manifest/v1` (`UX-520`). One new command,
`bundle`; none removed or renamed. `analyze/v4` and `plane2/v2` join
the read-never-written set, so an older store still analyzes.
`UX-540` registered the three *input* shapes this tool reads and never
writes — `graph/v9`, `run-context/v9`, `trace/v9` — which
`bga.contracts.reads()` now answers for; they are not in the set
below, because that set is what a release **emits**.

**Upgrade note:** a parser reading `graph_summary.total_elements`,
`graph_summary.critical_path_length` or `graph_summary.max_parallelism`
from `analyze` output reads them from `graph_metrics.num_elements`,
`.critical_path_length` and `.max_parallelism` instead — same numbers,
one carrier. A reader of `plane2.json`'s redundancy findings gets the
count and the row rather than the element list. Nothing else moved.

**Carried findings.** Architecture review 12 (closed-row marker 537)
filed five: `UX-548`, `UX-549`, `UX-550`, `UX-551` and `UX-552`.
`UX-550` is this row. The rest are open at this release and named here
so "we knew" is on the record rather than in someone's memory, along
with the thirteen backlog rows open at the cut.

```text state
digest: 32a915ff3719
contracts: analyze/v2 analyze/v3 analyze/v4 analyze/v5 analyze/v6 blast/v1 blast/v2 bundle-manifest/v1 capacity-model/v1 capture-layout/v1 compare/v1 compare/v2 correlate/v1 correlate/v2 host-samples/v1 host/v1 host/v2 plane2/v1 plane2/v2 plane2/v3 sources/v1 store-aggregate/v1 store/v1 sweep/v1 whatif/v1
commands: analyze baseline blast bundle cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation view whatif wrap
```

### What landed

<!-- generated: UX-252 332→537 -->
205 scenarios closed (closed-row markers 332 → 537).

**contracts**

- [UX-343](docs/backlog/scenarios/UX-0343-seven-in-ten-numbers-carry-no-declared-unit.md) — [half the numbers carry no unit at all](docs/backlog/scenarios/UX-0343-seven-in-ten-numbers-carry-no-declared-unit.md)
- [UX-341](docs/backlog/scenarios/UX-0341-one-unit-per-dimension.md) — [one unit per dimension](docs/backlog/scenarios/UX-0341-one-unit-per-dimension.md)
- [UX-345](docs/backlog/scenarios/UX-0345-the-chains-length-is-a-duration-wearing-a-counts-declaration.md) — [the chain's length is a duration wearing a count's declaration](docs/backlog/scenarios/UX-0345-the-chains-length-is-a-duration-wearing-a-counts-declaration.md)
- [UX-344](docs/backlog/scenarios/UX-0344-the-payload-is-six-deep-and-two-of-them-are-namespaces.md) — [the payload is six deep, and two of them are namespaces](docs/backlog/scenarios/UX-0344-the-payload-is-six-deep-and-two-of-them-are-namespaces.md)
- [UX-354](docs/backlog/scenarios/UX-0354-the-workflow-reads-the-payload-and-no-guard-reads-the-workflow.md) — [the workflow reads the payload, and no guard reads the workflow](docs/backlog/scenarios/UX-0354-the-workflow-reads-the-payload-and-no-guard-reads-the-workflow.md)
- [UX-382](docs/backlog/scenarios/UX-0382-the-element-entity-has-two-shapes-sharing-one-attribute.md) — [the element entity has two shapes, and they share one attribute](docs/backlog/scenarios/UX-0382-the-element-entity-has-two-shapes-sharing-one-attribute.md)
- [UX-381](docs/backlog/scenarios/UX-0381-the-capture-directory-is-a-contract-nothing-writes-down.md) — [the capture directory is a contract nothing writes down](docs/backlog/scenarios/UX-0381-the-capture-directory-is-a-contract-nothing-writes-down.md)
- [UX-384](docs/backlog/scenarios/UX-0384-a-redundancy-finding-still-carries-every-element-it-spans.md) — [a redundancy finding still carries every element it spans](docs/backlog/scenarios/UX-0384-a-redundancy-finding-still-carries-every-element-it-spans.md)
- [UX-386](docs/backlog/scenarios/UX-0386-plane2-v2-is-described-as-per-element-and-is-mostly-not.md) — [`plane2/v2` is described as per-element, and mostly is not](docs/backlog/scenarios/UX-0386-plane2-v2-is-described-as-per-element-and-is-mostly-not.md)
- [UX-408](docs/backlog/scenarios/UX-0408-serialized-pairs-described-as-its-own-opposite.md) — [`serialized_pairs` is described as its own opposite](docs/backlog/scenarios/UX-0408-serialized-pairs-described-as-its-own-opposite.md)
- [UX-431](docs/backlog/scenarios/UX-0431-the-arrow-count-reports-zero-losses-having-dropped-most.md) — [the arrow count reports zero losses, having drawn no arrows](docs/backlog/scenarios/UX-0431-the-arrow-count-reports-zero-losses-having-dropped-most.md)
- [UX-438](docs/backlog/scenarios/UX-0438-the-page-guesses-a-unit-and-says-so.md) — [the page guesses a unit on a real capture, and says so on the console](docs/backlog/scenarios/UX-0438-the-page-guesses-a-unit-and-says-so.md)
- [UX-440](docs/backlog/scenarios/UX-0440-two-rankings-over-one-order.md) — [two rankings over one order, and nothing says why there are two](docs/backlog/scenarios/UX-0440-two-rankings-over-one-order.md)
- [UX-452](docs/backlog/scenarios/UX-0452-the-legacy-chrome-trace-is-written-and-never-read.md) — [every capture writes a legacy Chrome trace that no reader opens](docs/backlog/scenarios/UX-0452-the-legacy-chrome-trace-is-written-and-never-read.md)
- [UX-466](docs/backlog/scenarios/UX-0466-what-the-capture-holds-and-the-trace-drops.md) — [nothing measures which captured field reaches a Perfetto slice](docs/backlog/scenarios/UX-0466-what-the-capture-holds-and-the-trace-drops.md)
- [UX-469](docs/backlog/scenarios/UX-0469-fields-the-capture-holds-and-the-trace-drops.md) — [the resource a task held reaches no Perfetto carrier](docs/backlog/scenarios/UX-0469-fields-the-capture-holds-and-the-trace-drops.md)
- [UX-483](docs/backlog/scenarios/UX-0483-a-provenance-record-inlines-the-whole-population-it-cites.md) — [a provenance record inlines whatever its path resolves to, and only convention keeps that from being a whole population](docs/backlog/scenarios/UX-0483-a-provenance-record-inlines-the-whole-population-it-cites.md)
- [UX-485](docs/backlog/scenarios/UX-0485-the-census-cannot-tell-a-carried-value-from-a-borrowed-one.md) — [the trace census cannot tell a field that arrived from one whose values another field brought](docs/backlog/scenarios/UX-0485-the-census-cannot-tell-a-carried-value-from-a-borrowed-one.md)

**analysis**

- [UX-365](docs/backlog/scenarios/UX-0365-the-finding-that-claims-the-superlative-is-the-small-one.md) — [the finding that claims the superlative is the small one](docs/backlog/scenarios/UX-0365-the-finding-that-claims-the-superlative-is-the-small-one.md)
- [UX-409](docs/backlog/scenarios/UX-0409-the-configure-tax-names-one-payer-twice.md) — [the configure tax names one payer twice](docs/backlog/scenarios/UX-0409-the-configure-tax-names-one-payer-twice.md)
- [UX-407](docs/backlog/scenarios/UX-0407-the-finding-that-is-the-answer-stays-at-the-terminal.md) — [the finding that *is* the answer stays at the terminal](docs/backlog/scenarios/UX-0407-the-finding-that-is-the-answer-stays-at-the-terminal.md)
- [UX-439](docs/backlog/scenarios/UX-0439-the-blast-radius-ranking-ties-and-the-tie-break-is-unstable.md) — [the blast-radius ranking ties, and the tie-break is unstable](docs/backlog/scenarios/UX-0439-the-blast-radius-ranking-ties-and-the-tie-break-is-unstable.md)
- [UX-467](docs/backlog/scenarios/UX-0467-does-the-shape-conclusion-support-a-decision.md) — [the graph-shape conclusions have no negative case](docs/backlog/scenarios/UX-0467-does-the-shape-conclusion-support-a-decision.md)
- [UX-477](docs/backlog/scenarios/UX-0477-the-chain-share-denominator-carries-a-constant.md) — [one graph, two verdicts — the chain-bound line is decided by how long the build is](docs/backlog/scenarios/UX-0477-the-chain-share-denominator-carries-a-constant.md)
- [UX-479](docs/backlog/scenarios/UX-0479-a-chain-bound-build-publishes-no-blast-radius.md) — [a chain-bound build publishes no blast radius, so the recipe-author never learns what their element reaches](docs/backlog/scenarios/UX-0479-a-chain-bound-build-publishes-no-blast-radius.md)
- [UX-475](docs/backlog/scenarios/UX-0475-mesh-graph-calls-a-linear-chain-a-mesh.md) — [`mesh-graph` calls a five-element linear chain "a mesh of near-equal chains"](docs/backlog/scenarios/UX-0475-mesh-graph-calls-a-linear-chain-a-mesh.md)
- [UX-478](docs/backlog/scenarios/UX-0478-the-graph-owner-vanishes-on-a-graph-problem.md) — [the graph-owner is not offered a reader on the one build whose defect is the graph](docs/backlog/scenarios/UX-0478-the-graph-owner-vanishes-on-a-graph-problem.md)
- [UX-474](docs/backlog/scenarios/UX-0474-the-blast-ranking-publishes-a-list-of-zeros.md) — ["Elements Most Worth Optimizing First (by blast radius)" ranks three elements whose blast radius is zero](docs/backlog/scenarios/UX-0474-the-blast-ranking-publishes-a-list-of-zeros.md)
- [UX-481](docs/backlog/scenarios/UX-0481-the-replay-lets-a-build-start-before-its-dependency-is-pulled.md) — [the replay starts a build before the artifacts it consumes have been pulled](docs/backlog/scenarios/UX-0481-the-replay-lets-a-build-start-before-its-dependency-is-pulled.md)
- [UX-531](docs/backlog/scenarios/UX-0531-bga-analyze-is-superlinear-and-the-page-pays.md) — [`bga analyze` is superlinear, and the page pays for it](docs/backlog/scenarios/UX-0531-bga-analyze-is-superlinear-and-the-page-pays.md)
- [UX-539](docs/backlog/scenarios/UX-0539-two-superlinear-terms-analyze-still-has.md) — [the two superlinear terms UX-531 measured and did not take](docs/backlog/scenarios/UX-0539-two-superlinear-terms-analyze-still-has.md)

**capture**

- [UX-333](docs/backlog/scenarios/UX-0333-the-name-is-the-whole-command.md) — [the name is the whole command](docs/backlog/scenarios/UX-0333-the-name-is-the-whole-command.md)
- [UX-379](docs/backlog/scenarios/UX-0379-the-hook-reads-a-rusage-struct-and-publishes-three-fields.md) — [the hook reads a rusage struct and publishes three of its fields](docs/backlog/scenarios/UX-0379-the-hook-reads-a-rusage-struct-and-publishes-three-fields.md)
- [UX-378](docs/backlog/scenarios/UX-0378-the-hosts-memory-is-a-number-from-before-the-build.md) — [the host's memory is a number from before the build, and an OOM leaves no trace](docs/backlog/scenarios/UX-0378-the-hosts-memory-is-a-number-from-before-the-build.md)
- [UX-375](docs/backlog/scenarios/UX-0375-the-plane-2-report-has-one-uncapped-population.md) — [the Plane 2 report has one uncapped population](docs/backlog/scenarios/UX-0375-the-plane-2-report-has-one-uncapped-population.md)
- [UX-377](docs/backlog/scenarios/UX-0377-the-run-and-the-graph-disagree-about-max-jobs.md) — [the run and the graph disagree about max-jobs, and on a default capture neither has it](docs/backlog/scenarios/UX-0377-the-run-and-the-graph-disagree-about-max-jobs.md)
- [UX-376](docs/backlog/scenarios/UX-0376-the-census-cannot-see-a-tool-this-build-produced.md) — [the census cannot see a tool this build produced, and the spine policy believes it](docs/backlog/scenarios/UX-0376-the-census-cannot-see-a-tool-this-build-produced.md)
- [UX-385](docs/backlog/scenarios/UX-0385-a-capture-cannot-detect-the-binary-it-never-saw.md) — [a capture cannot detect the binary it never saw](docs/backlog/scenarios/UX-0385-a-capture-cannot-detect-the-binary-it-never-saw.md)
- [UX-405](docs/backlog/scenarios/UX-0405-a-relative-project-forfeits-plane-2-in-silence.md) — [a relative `--project` forfeits Plane 2 in silence](docs/backlog/scenarios/UX-0405-a-relative-project-forfeits-plane-2-in-silence.md)
- [UX-410](docs/backlog/scenarios/UX-0410-a-project-flag-that-is-not-a-project-builds-one-anyway.md) — [a `--project` that is not a project builds one anyway](docs/backlog/scenarios/UX-0410-a-project-flag-that-is-not-a-project-builds-one-anyway.md)
- [UX-406](docs/backlog/scenarios/UX-0406-the-spine-counts-every-process-twice-in-the-trace.md) — [the spine counts every process twice in the trace](docs/backlog/scenarios/UX-0406-the-spine-counts-every-process-twice-in-the-trace.md)
- [UX-395](docs/backlog/scenarios/UX-0395-format-chrome-silently-drops-the-flows-and-counters.md) — [`--format chrome` silently drops the flows and counters](docs/backlog/scenarios/UX-0395-format-chrome-silently-drops-the-flows-and-counters.md)
- [UX-465](docs/backlog/scenarios/UX-0465-a-project-generator-for-real-builds.md) — [nothing generates a BuildStream project, so axes D, F and G are hand-authored or absent](docs/backlog/scenarios/UX-0465-a-project-generator-for-real-builds.md)
- [UX-470](docs/backlog/scenarios/UX-0470-what-the-planes-could-capture-and-do-not.md) — [nothing compares a plane's capability with the records it writes](docs/backlog/scenarios/UX-0470-what-the-planes-could-capture-and-do-not.md)
- [UX-487](docs/backlog/scenarios/UX-0487-a-spine-only-process-has-no-fault-or-io-counts.md) — [a spine-only process has no fault counts and no I/O, from a /proc read the spine already does](docs/backlog/scenarios/UX-0487-a-spine-only-process-has-no-fault-or-io-counts.md)
- [UX-518](docs/backlog/scenarios/UX-0518-one-buildstream-startup-per-element.md) — [the snapshot's tail pays one BuildStream startup per element](docs/backlog/scenarios/UX-0518-one-buildstream-startup-per-element.md)
- [UX-519](docs/backlog/scenarios/UX-0519-the-snapshot-tail-goes-quiet.md) — [the snapshot's tail goes quiet in the one phase that has no line](docs/backlog/scenarios/UX-0519-the-snapshot-tail-goes-quiet.md)
- [UX-514](docs/backlog/scenarios/UX-0514-the-schedule-can-never-capture-a-second-commit.md) — [the capture schedule can never produce a second commit](docs/backlog/scenarios/UX-0514-the-schedule-can-never-capture-a-second-commit.md)
- [UX-530](docs/backlog/scenarios/UX-0530-a-real-capture-reaches-the-track-ceiling-and-loses-the-timeline.md) — [a real capture reaches the track ceiling, and the timeline is dropped whole](docs/backlog/scenarios/UX-0530-a-real-capture-reaches-the-track-ceiling-and-loses-the-timeline.md)

**viewer**

- [UX-342](docs/backlog/scenarios/UX-0342-the-export-ships-six-schemas-nothing-can-resolve.md) — [the export ships six schemas nothing can resolve](docs/backlog/scenarios/UX-0342-the-export-ships-six-schemas-nothing-can-resolve.md)
- [UX-346](docs/backlog/scenarios/UX-0346-two-thirds-of-the-page-is-the-schemas-own-sentences.md) — [two thirds of the page is the schema's own sentences](docs/backlog/scenarios/UX-0346-two-thirds-of-the-page-is-the-schemas-own-sentences.md)
- [UX-347](docs/backlog/scenarios/UX-0347-the-click-budget-is-satisfied-by-never-folding.md) — [the click budget is satisfied by never folding](docs/backlog/scenarios/UX-0347-the-click-budget-is-satisfied-by-never-folding.md)
- [UX-348](docs/backlog/scenarios/UX-0348-the-two-capabilities-the-tool-is-for-are-a-closed-fold-and-a-stub.md) — [the two capabilities the tool is for are a closed fold and a stub](docs/backlog/scenarios/UX-0348-the-two-capabilities-the-tool-is-for-are-a-closed-fold-and-a-stub.md)
- [UX-351](docs/backlog/scenarios/UX-0351-the-label-prints-the-unit-the-value-already-carries.md) — [the label prints the unit the value already carries](docs/backlog/scenarios/UX-0351-the-label-prints-the-unit-the-value-already-carries.md)
- [UX-350](docs/backlog/scenarios/UX-0350-the-shape-channel-is-written-and-unbuilt.md) — [the shape channel is written and unbuilt](docs/backlog/scenarios/UX-0350-the-shape-channel-is-written-and-unbuilt.md)
- [UX-349](docs/backlog/scenarios/UX-0349-the-table-tools-do-not-scale-with-the-table.md) — [the table tools do not scale with the table](docs/backlog/scenarios/UX-0349-the-table-tools-do-not-scale-with-the-table.md)
- [UX-355](docs/backlog/scenarios/UX-0355-a-fold-that-expands-nothing-and-a-copy-that-says-nothing.md) — [a fold that expands nothing, and a copy that says nothing](docs/backlog/scenarios/UX-0355-a-fold-that-expands-nothing-and-a-copy-that-says-nothing.md)
- [UX-356](docs/backlog/scenarios/UX-0356-the-merge-keeps-four-of-twenty-eight-fields.md) — [the element join is "merged into the element table", and the merge keeps four of its twenty-eight fields](docs/backlog/scenarios/UX-0356-the-merge-keeps-four-of-twenty-eight-fields.md)
- [UX-357](docs/backlog/scenarios/UX-0357-the-provenance-shows-the-claim-and-withholds-the-rule.md) — [the provenance section shows the claim and withholds the rule](docs/backlog/scenarios/UX-0357-the-provenance-shows-the-claim-and-withholds-the-rule.md)
- [UX-361](docs/backlog/scenarios/UX-0361-the-drawing-vocabulary-is-two-shapes.md) — [the drawing vocabulary is two shapes, and the tool's central claim has neither](docs/backlog/scenarios/UX-0361-the-drawing-vocabulary-is-two-shapes.md)
- [UX-360](docs/backlog/scenarios/UX-0360-folding-paid-the-distance-and-the-volume-grew.md) — [folding paid the distance, and the volume grew by a third](docs/backlog/scenarios/UX-0360-folding-paid-the-distance-and-the-volume-grew.md)
- [UX-362](docs/backlog/scenarios/UX-0362-the-absence-sentence-claims-a-plane-it-does-not-own.md) — [the Plane 2 absence sentence claims a timeline it does not own](docs/backlog/scenarios/UX-0362-the-absence-sentence-claims-a-plane-it-does-not-own.md)
- [UX-364](docs/backlog/scenarios/UX-0364-the-perfetto-lead-promises-a-plane-the-trace-does-not-carry.md) — [the Perfetto lead promises a plane the trace does not carry](docs/backlog/scenarios/UX-0364-the-perfetto-lead-promises-a-plane-the-trace-does-not-carry.md)
- [UX-369](docs/backlog/scenarios/UX-0369-the-query-library-substitutes-one-projects-element.md) — [the query library substitutes one project's element name](docs/backlog/scenarios/UX-0369-the-query-library-substitutes-one-projects-element.md)
- [UX-367](docs/backlog/scenarios/UX-0367-the-volume-budget-is-enforced-at-eleven-elements.md) — [the volume budget is enforced at eleven elements](docs/backlog/scenarios/UX-0367-the-volume-budget-is-enforced-at-eleven-elements.md)
- [UX-368](docs/backlog/scenarios/UX-0368-no-finding-carries-a-perfetto-query.md) — [no finding carries a Perfetto query](docs/backlog/scenarios/UX-0368-no-finding-carries-a-perfetto-query.md)
- [UX-366](docs/backlog/scenarios/UX-0366-all-rows-shows-twenty-five-of-twelve-hundred.md) — ["All rows" shows 25 of 1,202](docs/backlog/scenarios/UX-0366-all-rows-shows-twenty-five-of-twelve-hundred.md)
- [UX-370](docs/backlog/scenarios/UX-0370-plane-twos-frequency-and-time-do-not-reach-the-page.md) — [Plane 2's frequency and time do not reach the page](docs/backlog/scenarios/UX-0370-plane-twos-frequency-and-time-do-not-reach-the-page.md)
- [UX-371](docs/backlog/scenarios/UX-0371-a-fifth-of-the-page-is-repeated-text.md) — [a fifth of the page is repeated text](docs/backlog/scenarios/UX-0371-a-fifth-of-the-page-is-repeated-text.md)
- [UX-372](docs/backlog/scenarios/UX-0372-the-page-has-one-reader.md) — [the page has one reader](docs/backlog/scenarios/UX-0372-the-page-has-one-reader.md)
- [UX-373](docs/backlog/scenarios/UX-0373-two-satellite-pages-for-one-handoff.md) — [two satellite pages for one handoff](docs/backlog/scenarios/UX-0373-two-satellite-pages-for-one-handoff.md)
- [UX-374](docs/backlog/scenarios/UX-0374-the-page-renames-the-readers-elements.md) — [the page renames the reader's elements and programs](docs/backlog/scenarios/UX-0374-the-page-renames-the-readers-elements.md)
- [UX-380](docs/backlog/scenarios/UX-0380-the-trace-says-what-an-element-is-never-where-it-sits.md) — [the trace says what an element is, never where it sits](docs/backlog/scenarios/UX-0380-the-trace-says-what-an-element-is-never-where-it-sits.md)
- [UX-383](docs/backlog/scenarios/UX-0383-plane-2s-per-element-blocks-reach-the-terminal-not-the-page.md) — [Plane 2's per-element blocks reach the terminal, not the page](docs/backlog/scenarios/UX-0383-plane-2s-per-element-blocks-reach-the-terminal-not-the-page.md)
- [UX-398](docs/backlog/scenarios/UX-0398-the-library-question-measured-against-the-factory.md) — [the library question, measured against the factory](docs/backlog/scenarios/UX-0398-the-library-question-measured-against-the-factory.md)
- [UX-399](docs/backlog/scenarios/UX-0399-the-browser-is-the-library.md) — [the browser is the library](docs/backlog/scenarios/UX-0399-the-browser-is-the-library.md)
- [UX-388](docs/backlog/scenarios/UX-0388-an-empty-population-disappears-without-a-word.md) — [an empty population disappears without a word](docs/backlog/scenarios/UX-0388-an-empty-population-disappears-without-a-word.md)
- [UX-391](docs/backlog/scenarios/UX-0391-wall-clock-share-shows-the-reader-a-composite-key.md) — [`wall_clock_share_us` shows the reader a composite key](docs/backlog/scenarios/UX-0391-wall-clock-share-shows-the-reader-a-composite-key.md)
- [UX-389](docs/backlog/scenarios/UX-0389-fourteen-plane-two-blocks-reach-no-browser.md) — [fourteen of twenty-five Plane 2 blocks reach no browser](docs/backlog/scenarios/UX-0389-fourteen-plane-two-blocks-reach-no-browser.md)
- [UX-390](docs/backlog/scenarios/UX-0390-attribution-and-its-hints-are-one-population-in-two-sections.md) — [attribution and its hints are one population in two sections](docs/backlog/scenarios/UX-0390-attribution-and-its-hints-are-one-population-in-two-sections.md)
- [UX-392](docs/backlog/scenarios/UX-0392-thirty-one-tables-and-one-search-box.md) — [thirty-one tables, one search box](docs/backlog/scenarios/UX-0392-thirty-one-tables-and-one-search-box.md)
- [UX-393](docs/backlog/scenarios/UX-0393-nothing-moves-to-the-next-section-or-back-to-the-top.md) — [nothing moves to the next section, or back to the top](docs/backlog/scenarios/UX-0393-nothing-moves-to-the-next-section-or-back-to-the-top.md)
- [UX-396](docs/backlog/scenarios/UX-0396-sixteen-of-forty-four-sections-draw-something.md) — [sixteen of forty-four sections draw something](docs/backlog/scenarios/UX-0396-sixteen-of-forty-four-sections-draw-something.md)
- [UX-397](docs/backlog/scenarios/UX-0397-the-perfetto-handoff-sits-outside-the-pinned-rail.md) — [the Perfetto handoff sits outside the pinned rail](docs/backlog/scenarios/UX-0397-the-perfetto-handoff-sits-outside-the-pinned-rail.md)
- [UX-394](docs/backlog/scenarios/UX-0394-nothing-in-the-page-moves-between-runs.md) — [nothing in the page moves between runs](docs/backlog/scenarios/UX-0394-nothing-in-the-page-moves-between-runs.md)
- [UX-413](docs/backlog/scenarios/UX-0413-a-population-with-nothing-to-rank-by-is-never-bounded.md) — [a population with nothing to rank by is never bounded](docs/backlog/scenarios/UX-0413-a-population-with-nothing-to-rank-by-is-never-bounded.md)
- [UX-412](docs/backlog/scenarios/UX-0412-a-table-of-one-says-one-rows.md) — [a table of one says "1 rows"](docs/backlog/scenarios/UX-0412-a-table-of-one-says-one-rows.md)
- [UX-414](docs/backlog/scenarios/UX-0414-two-sections-fall-into-everything-else.md) — [two sections fall into "Everything else", and the guard's fixture cannot see it](docs/backlog/scenarios/UX-0414-two-sections-fall-into-everything-else.md)
- [UX-411](docs/backlog/scenarios/UX-0411-a-ranked-map-has-no-instrument.md) — [a ranked map has no instrument](docs/backlog/scenarios/UX-0411-a-ranked-map-has-no-instrument.md)
- [UX-419](docs/backlog/scenarios/UX-0419-a-map-population-is-bounded-by-nothing.md) — [a map population is bounded by nothing](docs/backlog/scenarios/UX-0419-a-map-population-is-bounded-by-nothing.md)
- [UX-434](docs/backlog/scenarios/UX-0434-the-graph-shape-query-collapses-every-level.md) — [the graph-shape query collapses every level into one row](docs/backlog/scenarios/UX-0434-the-graph-shape-query-collapses-every-level.md)
- [UX-430](docs/backlog/scenarios/UX-0430-the-trace-budget-counts-bytes-and-perfetto-spends-tracks.md) — [the trace budget counts bytes, and Perfetto spends tracks](docs/backlog/scenarios/UX-0430-the-trace-budget-counts-bytes-and-perfetto-spends-tracks.md)
- [UX-433](docs/backlog/scenarios/UX-0433-nothing-pivots-by-executable.md) — [nothing pivots by executable, because no annotation names one](docs/backlog/scenarios/UX-0433-nothing-pivots-by-executable.md)
- [UX-429](docs/backlog/scenarios/UX-0429-a-command-is-rendered-as-a-list-of-its-words.md) — [a command is rendered as a list of its words](docs/backlog/scenarios/UX-0429-a-command-is-rendered-as-a-list-of-its-words.md)
- [UX-436](docs/backlog/scenarios/UX-0436-the-page-has-no-control-style.md) — [forty-four controls are the browser's, not the page's](docs/backlog/scenarios/UX-0436-the-page-has-no-control-style.md)
- [UX-435](docs/backlog/scenarios/UX-0435-the-handoff-box-is-measured-in-the-mode-it-is-smallest.md) — [the handoff box is measured in the mode where it is smallest](docs/backlog/scenarios/UX-0435-the-handoff-box-is-measured-in-the-mode-it-is-smallest.md)
- [UX-437](docs/backlog/scenarios/UX-0437-the-host-series-is-captured-and-read-by-nobody.md) — [the host memory series is captured every run and read by nobody](docs/backlog/scenarios/UX-0437-the-host-series-is-captured-and-read-by-nobody.md)
- [UX-443](docs/backlog/scenarios/UX-0443-the-served-handoff-cannot-count-its-own-edges.md) — [the served handoff cannot count its own edges](docs/backlog/scenarios/UX-0443-the-served-handoff-cannot-count-its-own-edges.md)
- [UX-448](docs/backlog/scenarios/UX-0448-the-element-scoped-pivot-has-no-finding-to-arrive-from.md) — [the element-scoped pivot has no finding to arrive from](docs/backlog/scenarios/UX-0448-the-element-scoped-pivot-has-no-finding-to-arrive-from.md)
- [UX-451](docs/backlog/scenarios/UX-0451-the-handoff-refusal-sentence-has-the-rails-width.md) — [the hand-off's refusal sentence is written into a 208px column](docs/backlog/scenarios/UX-0451-the-handoff-refusal-sentence-has-the-rails-width.md)
- [UX-521](docs/backlog/scenarios/UX-0521-the-handoff-goes-quiet-for-minutes.md) — [the Perfetto handoff goes quiet, and cannot tell working from refused](docs/backlog/scenarios/UX-0521-the-handoff-goes-quiet-for-minutes.md)
- [UX-532](docs/backlog/scenarios/UX-0532-the-table-tools-read-the-nested-tables-rows-as-their-own.md) — [the table tools read the nested tables' rows as their own](docs/backlog/scenarios/UX-0532-the-table-tools-read-the-nested-tables-rows-as-their-own.md)
- [UX-534](docs/backlog/scenarios/UX-0534-focus-answers-far-above-the-button.md) — [Focus answers 25,501 px above the button](docs/backlog/scenarios/UX-0534-focus-answers-far-above-the-button.md)
- [UX-536](docs/backlog/scenarios/UX-0536-four-controls-that-say-less-than-they-do.md) — [four controls that say less than they do](docs/backlog/scenarios/UX-0536-four-controls-that-say-less-than-they-do.md)
- [UX-527](docs/backlog/scenarios/UX-0527-one-control-has-an-option-per-element.md) — [one control has an option per element](docs/backlog/scenarios/UX-0527-one-control-has-an-option-per-element.md)
- [UX-528](docs/backlog/scenarios/UX-0528-the-served-store-section-grows-with-every-snapshot.md) — [the served store section and run picker grow with every snapshot](docs/backlog/scenarios/UX-0528-the-served-store-section-grows-with-every-snapshot.md)
- [UX-535](docs/backlog/scenarios/UX-0535-one-fact-published-twice-drawn-twice-listed-twice.md) — [one fact published twice, drawn twice, listed twice](docs/backlog/scenarios/UX-0535-one-fact-published-twice-drawn-twice-listed-twice.md)
- [UX-533](docs/backlog/scenarios/UX-0533-the-served-page-is-the-capture-time-analysis.md) — [the served page is the capture-time analysis, and cannot say so](docs/backlog/scenarios/UX-0533-the-served-page-is-the-capture-time-analysis.md)
- [UX-529](docs/backlog/scenarios/UX-0529-the-export-data-half-is-unbounded-and-holds-each-row-twice.md) — [the export's data half is unbounded, and holds each row twice](docs/backlog/scenarios/UX-0529-the-export-data-half-is-unbounded-and-holds-each-row-twice.md)

**store**

- [UX-96](docs/backlog/scenarios/UX-0096-the-baseline-set-exists-but-assembling-it-is-a-scavenger-hunt.md) — [the baseline set exists, but assembling it is a scavenger hunt](docs/backlog/scenarios/UX-0096-the-baseline-set-exists-but-assembling-it-is-a-scavenger-hunt.md)
- [UX-92](docs/backlog/scenarios/UX-0092-cache-effectiveness-is-invisible-to-the-tool.md) — [cache effectiveness — hits, misses, churn, trends — is invisible to the tool](docs/backlog/scenarios/UX-0092-cache-effectiveness-is-invisible-to-the-tool.md)
- [UX-520](docs/backlog/scenarios/UX-0520-a-run-bundle-you-can-carry.md) — [a capture you can carry to another machine in one command](docs/backlog/scenarios/UX-0520-a-run-bundle-you-can-carry.md)

**guards**

- [UX-337](docs/backlog/scenarios/UX-0337-the-two-viewer-modules-split-along-their-seams.md) — [the two viewer modules split along their seams](docs/backlog/scenarios/UX-0337-the-two-viewer-modules-split-along-their-seams.md)
- [UX-340](docs/backlog/scenarios/UX-0340-the-graph-was-derived-with-a-broken-instrument.md) — [the graph was derived with a broken instrument](docs/backlog/scenarios/UX-0340-the-graph-was-derived-with-a-broken-instrument.md)
- [UX-359](docs/backlog/scenarios/UX-0359-every-guard-measures-a-plane-2-stripped-page.md) — [every guard measures a page with Plane 2 stripped out of it](docs/backlog/scenarios/UX-0359-every-guard-measures-a-plane-2-stripped-page.md)
- [UX-358](docs/backlog/scenarios/UX-0358-no-fixture-can-render-a-timeline.md) — [no committed fixture can render a timeline, so the handoff the tool is for is never exercised](docs/backlog/scenarios/UX-0358-no-fixture-can-render-a-timeline.md)
- [UX-363](docs/backlog/scenarios/UX-0363-the-small-tier-budget-is-nine-tenths-headroom.md) — [the small tier's budget is nine-tenths headroom](docs/backlog/scenarios/UX-0363-the-small-tier-budget-is-nine-tenths-headroom.md)
- [UX-387](docs/backlog/scenarios/UX-0387-the-close-check-is-blind-to-the-mismatch-it-exists-for.md) — [the close check is blind to the mismatch it exists for](docs/backlog/scenarios/UX-0387-the-close-check-is-blind-to-the-mismatch-it-exists-for.md)
- [UX-400](docs/backlog/scenarios/UX-0400-every-population-is-tested-at-zero-one-and-many.md) — [every population is tested at zero, one and many](docs/backlog/scenarios/UX-0400-every-population-is-tested-at-zero-one-and-many.md)
- [UX-401](docs/backlog/scenarios/UX-0401-no-key-is-terminal-only-in-silence.md) — [no key is terminal-only in silence](docs/backlog/scenarios/UX-0401-no-key-is-terminal-only-in-silence.md)
- [UX-404](docs/backlog/scenarios/UX-0404-the-unit-census-stops-at-the-analyze-door.md) — [the unit census stops at the analyze door](docs/backlog/scenarios/UX-0404-the-unit-census-stops-at-the-analyze-door.md)
- [UX-402](docs/backlog/scenarios/UX-0402-the-journey-is-a-guard-with-an-answer-key.md) — [the journey is a guard with an answer key](docs/backlog/scenarios/UX-0402-the-journey-is-a-guard-with-an-answer-key.md)
- [UX-403](docs/backlog/scenarios/UX-0403-the-guard-census.md) — [the guard census — every guard proves it can fail](docs/backlog/scenarios/UX-0403-the-guard-census.md)
- [UX-415](docs/backlog/scenarios/UX-0415-the-shared-probe-is-always-served.md) — [the shared node probe says `file:` and always measures `http:`](docs/backlog/scenarios/UX-0415-the-shared-probe-is-always-served.md)
- [UX-418](docs/backlog/scenarios/UX-0418-a-slow-file-is-small-until-ci-times-out.md) — [a slow file is small until CI times out](docs/backlog/scenarios/UX-0418-a-slow-file-is-small-until-ci-times-out.md)
- [UX-420](docs/backlog/scenarios/UX-0420-ci-cannot-check-tier-drift-without-its-own-clock.md) — [CI cannot check tier drift without a reference of its own](docs/backlog/scenarios/UX-0420-ci-cannot-check-tier-drift-without-its-own-clock.md)
- [UX-424](docs/backlog/scenarios/UX-0424-the-bulk-add-hook-reads-command-text.md) — [the bulk-add hook matches command text, not command effect](docs/backlog/scenarios/UX-0424-the-bulk-add-hook-reads-command-text.md)
- [UX-423](docs/backlog/scenarios/UX-0423-the-drift-shift-is-a-median-taken-at-the-noise-floor.md) — [the drift shift is a median taken at the noise floor](docs/backlog/scenarios/UX-0423-the-drift-shift-is-a-median-taken-at-the-noise-floor.md)
- [UX-421](docs/backlog/scenarios/UX-0421-the-small-tier-budget-window-is-a-second-wide.md) — [the small tier's budget window is a second wide](docs/backlog/scenarios/UX-0421-the-small-tier-budget-window-is-a-second-wide.md)
- [UX-422](docs/backlog/scenarios/UX-0422-the-layout-ratio-guard-measures-the-runner-too.md) — [the layout-cost guard measures the runner as well as the page](docs/backlog/scenarios/UX-0422-the-layout-ratio-guard-measures-the-runner-too.md)
- [UX-427](docs/backlog/scenarios/UX-0427-the-reference-can-be-recorded-but-never-refreshed.md) — [the CI reference can be recorded but never refreshed](docs/backlog/scenarios/UX-0427-the-reference-can-be-recorded-but-never-refreshed.md)
- [UX-428](docs/backlog/scenarios/UX-0428-the-run-picker-probe-reads-before-the-page-renders.md) — [the run-picker probe reads the page before it has rendered](docs/backlog/scenarios/UX-0428-the-run-picker-probe-reads-before-the-page-renders.md)
- [UX-432](docs/backlog/scenarios/UX-0432-the-question-library-had-never-been-run.md) — [the question library had never been run](docs/backlog/scenarios/UX-0432-the-question-library-had-never-been-run.md)
- [UX-441](docs/backlog/scenarios/UX-0441-the-reference-dump-buries-the-failure-it-follows.md) — [the reference dump buries the failure it follows](docs/backlog/scenarios/UX-0441-the-reference-dump-buries-the-failure-it-follows.md)
- [UX-442](docs/backlog/scenarios/UX-0442-one-slow-sample-reddens-ci.md) — [one slow sample reddens CI, and nothing asks it to repeat](docs/backlog/scenarios/UX-0442-one-slow-sample-reddens-ci.md)
- [UX-444](docs/backlog/scenarios/UX-0444-the-page-budget-and-the-data-ratio-have-converged.md) — [the page budget and the data ratio have converged](docs/backlog/scenarios/UX-0444-the-page-budget-and-the-data-ratio-have-converged.md)
- [UX-445](docs/backlog/scenarios/UX-0445-the-track-bound-is-one-sample.md) — [the track bound is one sample, and nothing has measured the cost it stands for](docs/backlog/scenarios/UX-0445-the-track-bound-is-one-sample.md)
- [UX-453](docs/backlog/scenarios/UX-0453-the-clock-bracket-compares-a-rounded-stamp.md) — [the clock bracket compares a rounded stamp with unrounded readings](docs/backlog/scenarios/UX-0453-the-clock-bracket-compares-a-rounded-stamp.md)
- [UX-454](docs/backlog/scenarios/UX-0454-closing-a-task-twice-doubles-its-status-word.md) — [closing a task twice doubles its status word](docs/backlog/scenarios/UX-0454-closing-a-task-twice-doubles-its-status-word.md)
- [UX-449](docs/backlog/scenarios/UX-0449-a-skip-reason-is-only-checked-where-the-skip-happens.md) — [a skip reason is only checked where the skip happens](docs/backlog/scenarios/UX-0449-a-skip-reason-is-only-checked-where-the-skip-happens.md)
- [UX-450](docs/backlog/scenarios/UX-0450-two-viewer-modules-sit-exactly-on-the-ceiling.md) — [two viewer modules sit exactly on the line-count ceiling](docs/backlog/scenarios/UX-0450-two-viewer-modules-sit-exactly-on-the-ceiling.md)
- [UX-457](docs/backlog/scenarios/UX-0457-the-reference-refresh-artifact-is-unreachable.md) — [the reference can only be refreshed from a host the round cannot reach](docs/backlog/scenarios/UX-0457-the-reference-refresh-artifact-is-unreachable.md)
- [UX-455](docs/backlog/scenarios/UX-0455-two-files-drift-past-their-tier-and-the-parse-is-red.md) — [two files have grown past the tier they are listed in](docs/backlog/scenarios/UX-0455-two-files-drift-past-their-tier-and-the-parse-is-red.md)
- [UX-456](docs/backlog/scenarios/UX-0456-two-bst-gated-guards-are-at-the-noise-floor.md) — [two bst-gated guards fail on the runner and not on the diff](docs/backlog/scenarios/UX-0456-two-bst-gated-guards-are-at-the-noise-floor.md)
- [UX-462](docs/backlog/scenarios/UX-0462-following-the-examples-readme-reddens-the-suite.md) — [following `examples/README.md` reddens the suite](docs/backlog/scenarios/UX-0462-following-the-examples-readme-reddens-the-suite.md)
- [UX-463](docs/backlog/scenarios/UX-0463-which-topologies-do-we-actually-need.md) — [which topologies we actually need, and why that set](docs/backlog/scenarios/UX-0463-which-topologies-do-we-actually-need.md)
- [UX-464](docs/backlog/scenarios/UX-0464-the-curated-covering-set.md) — [the curated covering set — T1, T2, T3 and half of T4](docs/backlog/scenarios/UX-0464-the-curated-covering-set.md)
- [UX-458](docs/backlog/scenarios/UX-0458-the-drift-factor-was-never-sized-from-data.md) — [the drift factor is a starting value nothing has re-measured](docs/backlog/scenarios/UX-0458-the-drift-factor-was-never-sized-from-data.md)
- [UX-480](docs/backlog/scenarios/UX-0480-the-bst-tier-pin-is-written-twice-and-read-once.md) — [the bst-tier pin is written twice and the guard read the half that does not decide](docs/backlog/scenarios/UX-0480-the-bst-tier-pin-is-written-twice-and-read-once.md)
- [UX-482](docs/backlog/scenarios/UX-0482-the-browser-harness-waits-a-duration-not-a-condition.md) — [the browser harness waited a duration where it meant a condition](docs/backlog/scenarios/UX-0482-the-browser-harness-waits-a-duration-not-a-condition.md)
- [UX-459](docs/backlog/scenarios/UX-0459-seven-examples-keep-nothing-analysable.md) — [eight findings are reachable by nothing a clone has](docs/backlog/scenarios/UX-0459-seven-examples-keep-nothing-analysable.md)
- [UX-460](docs/backlog/scenarios/UX-0460-no-guard-says-which-findings-a-fixture-produces.md) — [nothing says which findings the fixtures can actually produce](docs/backlog/scenarios/UX-0460-no-guard-says-which-findings-a-fixture-produces.md)
- [UX-473](docs/backlog/scenarios/UX-0473-ci-never-builds-a-generated-project.md) — [nothing in CI builds a generated project](docs/backlog/scenarios/UX-0473-ci-never-builds-a-generated-project.md)
- [UX-484](docs/backlog/scenarios/UX-0484-the-step-that-must-not-use-set-e-was-given-it-by-the-runner.md) — [the step that must not use `set -e` was given it by the runner, and its guard read the wrong half](docs/backlog/scenarios/UX-0484-the-step-that-must-not-use-set-e-was-given-it-by-the-runner.md)
- [UX-476](docs/backlog/scenarios/UX-0476-an-untouched-file-crossed-on-two-consecutive-runs.md) — [the falsifier `UX-458` named arrived on the very next run](docs/backlog/scenarios/UX-0476-an-untouched-file-crossed-on-two-consecutive-runs.md)
- [UX-486](docs/backlog/scenarios/UX-0486-a-committed-analysis-fixture-drifts-from-the-analyzer.md) — [a committed analysis fixture drifts from the analyzer, and one clause out of many noticed](docs/backlog/scenarios/UX-0486-a-committed-analysis-fixture-drifts-from-the-analyzer.md)
- [UX-488](docs/backlog/scenarios/UX-0488-the-wholesale-re-record-the-drift-rule-change-has-to-follow.md) — [the reference is five hand-appends deep, and the re-record has to come after the rule change](docs/backlog/scenarios/UX-0488-the-wholesale-re-record-the-drift-rule-change-has-to-follow.md)
- [UX-494](docs/backlog/scenarios/UX-0494-the-explanation-filter-names-the-whole-suite.md) — [the drift gate's explanation filter names the whole suite, so it explains nothing](docs/backlog/scenarios/UX-0494-the-explanation-filter-names-the-whole-suite.md)
- [UX-497](docs/backlog/scenarios/UX-0497-the-register-is-a-budget.md) — [the register is a budget, not a preference](docs/backlog/scenarios/UX-0497-the-register-is-a-budget.md)
- [UX-503](docs/backlog/scenarios/UX-0503-a-new-test-file-records-itself.md) — [a new test file records itself in the CI reference](docs/backlog/scenarios/UX-0503-a-new-test-file-records-itself.md)
- [UX-508](docs/backlog/scenarios/UX-0508-a-stale-verdict-fires-on-one-sample.md) — [the whole-runner verdict fires on one sample](docs/backlog/scenarios/UX-0508-a-stale-verdict-fires-on-one-sample.md)
- [UX-504](docs/backlog/scenarios/UX-0504-an-implementer-agent-that-may-edit-in-a-worktree.md) — [an implementer agent that may edit, in a worktree only](docs/backlog/scenarios/UX-0504-an-implementer-agent-that-may-edit-in-a-worktree.md)
- [UX-509](docs/backlog/scenarios/UX-0509-the-agent-worktree-is-inside-the-lint.md) — [a parallel track's worktree is inside the tree that lints it](docs/backlog/scenarios/UX-0509-the-agent-worktree-is-inside-the-lint.md)
- [UX-490](docs/backlog/scenarios/UX-0490-the-clone-guard-cannot-see-an-absolute-path.md) — [the guard against one-machine data cannot see an absolute path](docs/backlog/scenarios/UX-0490-the-clone-guard-cannot-see-an-absolute-path.md)
- [UX-491](docs/backlog/scenarios/UX-0491-the-gate-line-has-no-route-for-a-reader-without-the-log.md) — [the drift gate's own line has no route a reader can reach](docs/backlog/scenarios/UX-0491-the-gate-line-has-no-route-for-a-reader-without-the-log.md)
- [UX-495](docs/backlog/scenarios/UX-0495-three-browser-guards-swing-under-parallel-load.md) — [three browser guards swing 1.5-2.3x under parallel load](docs/backlog/scenarios/UX-0495-three-browser-guards-swing-under-parallel-load.md)
- [UX-496](docs/backlog/scenarios/UX-0496-a-one-run-re-record-bakes-in-one-sample-per-file.md) — [a wholesale re-record samples every file once, and the drift factor has never been sized against that](docs/backlog/scenarios/UX-0496-a-one-run-re-record-bakes-in-one-sample-per-file.md)
- [UX-489](docs/backlog/scenarios/UX-0489-the-answer-key-asserts-a-ranking-with-no-margin.md) — [the answer key asserts a ranking with no margin, on a build it runs for real](docs/backlog/scenarios/UX-0489-the-answer-key-asserts-a-ranking-with-no-margin.md)
- [UX-512](docs/backlog/scenarios/UX-0512-an-exemption-for-a-build-artifact.md) — [a guard is red on any tree whose `__pycache__` was cleared](docs/backlog/scenarios/UX-0512-an-exemption-for-a-build-artifact.md)
- [UX-515](docs/backlog/scenarios/UX-0515-a-guard-that-ci-turns-red-by-adopting.md) — [a guard the reference-adopt commit turns red](docs/backlog/scenarios/UX-0515-a-guard-that-ci-turns-red-by-adopting.md)
- [UX-513](docs/backlog/scenarios/UX-0513-two-guards-are-red-until-you-commit.md) — [two guards are red while a tier edit is uncommitted](docs/backlog/scenarios/UX-0513-two-guards-are-red-until-you-commit.md)
- [UX-510](docs/backlog/scenarios/UX-0510-a-track-starts-from-a-stale-base.md) — [a parallel track starts from a base the orchestrator has left behind](docs/backlog/scenarios/UX-0510-a-track-starts-from-a-stale-base.md)
- [UX-523](docs/backlog/scenarios/UX-0523-forty-files-boot-the-same-page.md) — [forty files boot the same page](docs/backlog/scenarios/UX-0523-forty-files-boot-the-same-page.md)
- [UX-522](docs/backlog/scenarios/UX-0522-the-selector-runs-last-and-carries-the-census.md) — [the selector runs last, and carries the census](docs/backlog/scenarios/UX-0522-the-selector-runs-last-and-carries-the-census.md)
- [UX-524](docs/backlog/scenarios/UX-0524-the-touching-map-is-measured-in-ci.md) — [the touching map is measured in CI, not grepped](docs/backlog/scenarios/UX-0524-the-touching-map-is-measured-in-ci.md)
- [UX-526](docs/backlog/scenarios/UX-0526-the-large-budget-class-is-breached-at-its-top.md) — [the large budget class is measured at its bottom and breached at its top](docs/backlog/scenarios/UX-0526-the-large-budget-class-is-breached-at-its-top.md)
- [UX-538](docs/backlog/scenarios/UX-0538-a-ranking-guard-under-contention.md) — [a guard that ranks a real build's seconds cannot hold under load](docs/backlog/scenarios/UX-0538-a-ranking-guard-under-contention.md)
- [UX-537](docs/backlog/scenarios/UX-0537-forty-eight-documents-and-one-shim.md) — [forty-eight hand-built documents, and the shared shim they were to become](docs/backlog/scenarios/UX-0537-forty-eight-documents-and-one-shim.md)

**docs**

- [UX-331](docs/backlog/scenarios/UX-0331-the-readme-excerpt-and-the-sentence-that-contradicts-itself.md) — [the README excerpt, and the sentence that contradicts itself](docs/backlog/scenarios/UX-0331-the-readme-excerpt-and-the-sentence-that-contradicts-itself.md)
- [UX-330](docs/backlog/scenarios/UX-0330-the-stranger-needs-a-seed.md) — [the stranger needs a seed](docs/backlog/scenarios/UX-0330-the-stranger-needs-a-seed.md)
- [UX-353](docs/backlog/scenarios/UX-0353-the-roles-table-serves-a-contract-nothing-writes.md) — [the roles table serves a contract nothing writes](docs/backlog/scenarios/UX-0353-the-roles-table-serves-a-contract-nothing-writes.md)
- [UX-352](docs/backlog/scenarios/UX-0352-the-architecture-counts-seven-chapters-and-the-page-has-eight.md) — [the architecture counts seven chapters and the page has eight](docs/backlog/scenarios/UX-0352-the-architecture-counts-seven-chapters-and-the-page-has-eight.md)
- [UX-417](docs/backlog/scenarios/UX-0417-the-export-figures-are-four-rounds-stale.md) — [the guide's export figures are stale by 3.2x](docs/backlog/scenarios/UX-0417-the-export-figures-are-four-rounds-stale.md)
- [UX-416](docs/backlog/scenarios/UX-0416-the-page-moves-between-runs-and-no-document-says-so.md) — [the page moves between runs, and no document says so](docs/backlog/scenarios/UX-0416-the-page-moves-between-runs-and-no-document-says-so.md)
- [UX-425](docs/backlog/scenarios/UX-0425-the-proxy-instrument-class-is-in-no-rule-document.md) — [the defect class this repository hits most often is in no rule document](docs/backlog/scenarios/UX-0425-the-proxy-instrument-class-is-in-no-rule-document.md)
- [UX-426](docs/backlog/scenarios/UX-0426-ci-is-the-only-instrument-for-some-claims.md) — [the sessions' loop does not know that CI is sometimes the only instrument](docs/backlog/scenarios/UX-0426-ci-is-the-only-instrument-for-some-claims.md)
- [UX-446](docs/backlog/scenarios/UX-0446-a-third-ceiling-no-reader-facing-document-has.md) — [a third ceiling, and no reader-facing document has it](docs/backlog/scenarios/UX-0446-a-third-ceiling-no-reader-facing-document-has.md)
- [UX-447](docs/backlog/scenarios/UX-0447-the-reference-refresh-route-is-in-no-contributor-document.md) — [the reference-refresh route is in no contributor document](docs/backlog/scenarios/UX-0447-the-reference-refresh-route-is-in-no-contributor-document.md)
- [UX-468](docs/backlog/scenarios/UX-0468-the-guided-walk-against-a-planted-defect.md) — [no walk of the guides has ever started from a defect somebody planted](docs/backlog/scenarios/UX-0468-the-guided-walk-against-a-planted-defect.md)
- [UX-471](docs/backlog/scenarios/UX-0471-the-day-one-summary-counts-421-of-468.md) — [the day-one summary counts 421 task files and the tree has 468](docs/backlog/scenarios/UX-0471-the-day-one-summary-counts-421-of-468.md)
- [UX-472](docs/backlog/scenarios/UX-0472-the-architecture-has-no-paragraph-for-the-generators.md) — [the architecture says one script needs no `bst`, and now three tools do not fit the sentence](docs/backlog/scenarios/UX-0472-the-architecture-has-no-paragraph-for-the-generators.md)
- [UX-498](docs/backlog/scenarios/UX-0498-a-filing-is-decomposed-before-it-is-coded.md) — [a filing is decomposed before it is coded](docs/backlog/scenarios/UX-0498-a-filing-is-decomposed-before-it-is-coded.md)
- [UX-499](docs/backlog/scenarios/UX-0499-where-is-it-costs-one-line-not-one-file.md) — ["where is it" costs one line, not one file](docs/backlog/scenarios/UX-0499-where-is-it-costs-one-line-not-one-file.md)
- [UX-501](docs/backlog/scenarios/UX-0501-the-index-is-derived-not-merged.md) — [the index is derived, not merged](docs/backlog/scenarios/UX-0501-the-index-is-derived-not-merged.md)
- [UX-505](docs/backlog/scenarios/UX-0505-the-rules-card.md) — [the rules card — the guide's rules on one page, its reasons behind it](docs/backlog/scenarios/UX-0505-the-rules-card.md)
- [UX-506](docs/backlog/scenarios/UX-0506-the-outcome-skeleton-fits-the-register.md) — [the Outcome skeleton fits the register](docs/backlog/scenarios/UX-0506-the-outcome-skeleton-fits-the-register.md)
- [UX-502](docs/backlog/scenarios/UX-0502-the-comment-that-tells-the-story.md) — [the comment that tells the story](docs/backlog/scenarios/UX-0502-the-comment-that-tells-the-story.md)
- [UX-492](docs/backlog/scenarios/UX-0492-the-readme-verbatim-block-is-no-longer-verbatim.md) — [the README's "verbatim" real-project block prints a sentence the tool can no longer produce](docs/backlog/scenarios/UX-0492-the-readme-verbatim-block-is-no-longer-verbatim.md)
- [UX-493](docs/backlog/scenarios/UX-0493-a-moved-bound-left-an-earlier-task-file-asserting-the-old-one.md) — [a bound moved and the task file that presents it as current was not annotated](docs/backlog/scenarios/UX-0493-a-moved-bound-left-an-earlier-task-file-asserting-the-old-one.md)
- [UX-511](docs/backlog/scenarios/UX-0511-the-real-project-guide-teaches-a-retired-reading.md) — [the guide the README sends readers to teaches a retired reading as current](docs/backlog/scenarios/UX-0511-the-real-project-guide-teaches-a-retired-reading.md)
- [UX-507](docs/backlog/scenarios/UX-0507-the-unclassified-bucket.md) — [223 closed rows are in no topic](docs/backlog/scenarios/UX-0507-the-unclassified-bucket.md)
- [UX-516](docs/backlog/scenarios/UX-0516-the-ci-owners-page-teaches-a-command-that-exits-6.md) — [the CI owner's page teaches a command that exits 6 on this repository's own refs](docs/backlog/scenarios/UX-0516-the-ci-owners-page-teaches-a-command-that-exits-6.md)
- [UX-517](docs/backlog/scenarios/UX-0517-a-closed-outcome-quotes-a-bucket-that-is-now-empty.md) — [a closed Outcome quotes a bucket that is now empty](docs/backlog/scenarios/UX-0517-a-closed-outcome-quotes-a-bucket-that-is-now-empty.md)
- [UX-525](docs/backlog/scenarios/UX-0525-a-track-costs-tokens-and-nobody-knows-where.md) — [a track costs 81k-131k tokens, and nobody knows where](docs/backlog/scenarios/UX-0525-a-track-costs-tokens-and-nobody-knows-where.md)
- [UX-500](docs/backlog/scenarios/UX-0500-the-batch-gate-measured-against-the-per-item-suite.md) — [the batch gate, measured against the per-item suite](docs/backlog/scenarios/UX-0500-the-batch-gate-measured-against-the-per-item-suite.md)

<!-- /generated -->

## 0.3.0 — every document says what shape it is (2026-08-27)

Named for the rule it finally finishes. `UX-190` said it in round 19:
**every document `bga` writes carries a schema id, and the tool can
print that contract.** Four emitters had outgrown it since, and one of
them answered with a contract its own output did not satisfy.

`bga whatif`, `bga snapshot --list` and `bga snapshot --aggregate`
printed a `schema:` id and answered *"produces no versioned JSON
output"* when asked which — a refusal falsified by their own output
two lines up. `bga sweep` was worse: it printed `analyze/v2` for a
document carrying **zero of that contract's four required keys**. All
four answer now, `sweep/v1` is published, and the set of commands
exempted from the rule is empty.

The half that keeps it that way is structural rather than a second
list, because a list of enrolled commands is exactly what fell behind:
what is *emitted* (each command run over a fixture, the id read from
its own stdout), what is *answerable* (`--schema` really run), and
what is *written into a run directory* must union to the inventory
`bga.contracts` derives from the package. The next emitter either
answers, is declared, or reddens.

**Contract delta:** one new contract, `sweep/v1`, and five bumped —
`analyze/v3`, `compare/v2`, `blast/v2`, `correlate/v2` and `host/v2`
(`UX-341`), which makes the row `breaking` rather than `extending`.
`UX-345` removes one key from `analyze/v3` and renames another
(`signals.critical_path_length`, a duration published under a count's
declaration, and `signals.wall_clock_share` -> `wall_clock_share_us`);
both fold into the same unshipped `v3` rather than a fourth version,
since no release has ever written `v3`.
`UX-344` does **not** fold in: it removes the `signals` and
`structural` namespaces (every table they held is a top-level key,
`metrics` and `summary` renamed `graph_metrics` and `graph_summary`,
the six element-keyed maps grouped under `elements`), publishes
`provenance` once per claim instead of writing it into every finding,
the headline and each top action, and drops
`findings[].evidence.blast_radius`, a slice of a population published
in full beside it. That is `analyze/v4`, and `analyze/v3` joins the
read-never-written set. Measured on the two fixtures: leaves deeper
than three levels fell from 57% to 40% and from 67% to 53%, and the
golden report's deepest path from six levels to five.
The five predecessors stay in the set as **read, never written**: an
older store still analyzes, and `host/v1`'s `memory_mb` is converted
on the way in so an old baseline still compares rather than reading as
a different machine. No command or flag was added, renamed or removed.
Three existing contracts (`store/v1`, `store-aggregate/v1`,
`whatif/v1`) became printable by `--schema`, which changes what the
tool can *say* rather than what it writes.

**Upgrade note:** `bga sweep --format json` now emits a `schema` key
as the first key of its document. A parser that iterates keys or
rejects unknown ones will see it; one that reads the fields it wants
by name is unaffected. Nothing else in any document moved.

**Carried findings.** None from the reviews: all nine findings the
four architecture reviews filed (`UX-245`/`246`/`247`,
`UX-273`/`274`, `UX-294`/`295`, `UX-322`/`323`) are closed. Six
backlog rows are open at this release and named here so "we knew" is
on the record rather than in someone's memory — `UX-92` and `UX-96`
(long-running store items), `UX-330` and `UX-331` (docs), `UX-333`
(the capture name is the whole command) and `UX-337` (the two viewer
modules split along their seams).

```text state
digest: 2b0a95deffe4
contracts: analyze/v2 analyze/v3 analyze/v4 blast/v1 blast/v2 compare/v1 compare/v2 correlate/v1 correlate/v2 host/v1 host/v2 plane2/v1 plane2/v2 sources/v1 store-aggregate/v1 store/v1 sweep/v1 whatif/v1
commands: analyze baseline blast cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation view whatif wrap
```

### What landed

<!-- generated: UX-252 243→332 -->
89 scenarios closed (closed-row markers 243 → 332).

**contracts**

- [UX-259](docs/backlog/scenarios/UX-0259-a-blast-number-has-no-scale.md) — `753 downstream` is p99.9 in a 1,202-element graph and unremarkable in a graph of forty thousand — and the number is what travels into a ticket while the rank stays behind.
- [UX-253](docs/backlog/scenarios/UX-0253-the-aggregate-mixes-contract-sets-without-saying-so.md) — `UX-250` settled the two-run rule and its clause 2 asked for the many-run case, which was deliberately not implemented: with thirty runs there can be three contract sets and the questions that follow…
- [UX-260](docs/backlog/scenarios/UX-0260-the-other-quantities-that-need-a-scale.md) — Where else a percentile belongs, argued per quantity rather than applied everywhere - `UX-259` gave blast radius a scale and the same question stood for duration, sandbox tax and process count
- [UX-288](docs/backlog/scenarios/UX-0288-the-contract-publishes-membership-three-ways.md) — `analyze/v1` published the same leaf membership three times and the same critical path twice, each a subset of the one element table, and no guard said the copies must agree
- [UX-291](docs/backlog/scenarios/UX-0291-a-finding-carries-its-numbers-three-times.md) — twenty-three numbers across nine findings, ten carried a second time in `provenance.evidence[].value` and twenty a third time in `copy_text` - with no rule saying they must agree
- [UX-275](docs/backlog/scenarios/UX-0275-the-capacity-recommendation-is-text-only.md) — the tool's answer to the question this backlog opened with - what should `--builders` be, and which constraint is the reason - was computed, rendered by the text report, and dropped by the JSON…
- [UX-290](docs/backlog/scenarios/UX-0290-the-schema-does-not-describe-its-tuples.md) — `[["app.bst", 8], …]` was described by nothing, so the page named its columns after their *position* - 78 of the report's headers named a place in a data structure rather than a measure
- [UX-328](docs/backlog/scenarios/UX-0328-schema-answers-for-everything-that-emits-one.md) — [--schema answers for everything that emits one](docs/backlog/scenarios/UX-0328-schema-answers-for-everything-that-emits-one.md)
- [UX-339](docs/backlog/scenarios/UX-0339-the-capacity-sweep-has-no-contract.md) — [the capacity sweep has no contract](docs/backlog/scenarios/UX-0339-the-capacity-sweep-has-no-contract.md)

**cli**

- [UX-326](docs/backlog/scenarios/UX-0326-the-tools-own-sentences-are-contracts.md) — the "Next:" block printed `bga snapshot /abs/path/to/project`, which crashed when run verbatim, and `bga compare @prev @last` printed "(--allow-mismatch was given)" with no flags passed

**analysis**

- [UX-258](docs/backlog/scenarios/UX-0258-the-blast-ranking-tells-you-to-optimize-the-base-image.md) — The blast ranking put `toolchain.bst` first — an `import` element with 1,201 dependents, `is_structural_kind: true` on the very entry the ranking ordered.
- [UX-329](docs/backlog/scenarios/UX-0329-the-terminal-and-the-viewer-disagree-about-plane-2.md) — [the terminal and the viewer disagree about Plane 2](docs/backlog/scenarios/UX-0329-the-terminal-and-the-viewer-disagree-about-plane-2.md)

**capture**

- [UX-313](docs/backlog/scenarios/UX-0313-the-record-list-is-the-floor-that-is-left.md) — `UX-297` left the record list as extraction's floor - 185.8 MB of a 221.1 MB peak on a 200,000-process trace - and asked whether a bounded reorder window could replace it, making extraction…
- [UX-324](docs/backlog/scenarios/UX-0324-a-capture-that-cannot-start-says-so-and-leaves-nothing.md) — on a machine without `bst`, `bga snapshot -- bst build all.bst` - the README's own first command - died in a 32-line `FileNotFoundError` traceback and left a debris snapshot behind, while `bga…
- [UX-297](docs/backlog/scenarios/UX-0297-extraction-streams-and-the-monolith-retires.md) — `summarize()` embedded the whole per-process record list in plane2.json - ~95% of a 1.5 GB monolith that no production reader consumed - and extraction then held the whole event list in RAM to…
- [UX-308](docs/backlog/scenarios/UX-0308-a-slice-that-says-what-bga-knows-about-it.md) — a slice said one thing - its name - and for Plane 2 that name is the command truncated to 120 characters, so the argv tail that tells two compiler invocations apart was not in the trace at all, while…
- [UX-310](docs/backlog/scenarios/UX-0310-the-counters-the-reserved-constant-was-waiting-for.md) — UX-298 pinned TYPE_COUNTER with the comment "reserved rather than used", and the three series the capture could fold went undrawn
- [UX-311](docs/backlog/scenarios/UX-0311-a-trace-that-knows-whose-build-it-was.md) — a trace file leaves the machine that made it and carried no identity at all - not which run, not which host, not whether the capture was complete - while the lane order was discovery order
- [UX-309](docs/backlog/scenarios/UX-0309-the-arrows-that-answer-why-now.md) — the dependency question is the one a timeline is *for* - an element ends, another begins, and whether that adjacency is causation is exactly what graph.json knows and the trace did not say;
- [UX-298](docs/backlog/scenarios/UX-0298-the-timeline-speaks-perfetto-natively.md) — the timeline was legacy Chrome JSON - a shape Perfetto tolerates rather than reads - assembled whole in memory and regenerated from the raw log on every handoff;

**viewer**

- [UX-254](docs/backlog/scenarios/UX-0254-the-contents-take-two-thirds-of-the-first-screen.md) — Reported from a real run: the contents occupy most of the first screen and read as content.
- [UX-255](docs/backlog/scenarios/UX-0255-the-heading-is-below-the-navigation.md) — The heading arrived at y=630, *after* the navigation, and carried less than the footer did - two lines of identity and nothing that qualifies the run
- [UX-262](docs/backlog/scenarios/UX-0262-a-long-critical-path-grows-a-section-without-bound.md) — `UX-187` capped the tables that grow with element count;
- [UX-263](docs/backlog/scenarios/UX-0263-the-pages-own-policy-refuses-its-drawings.md) — Reported from a real project: Chrome logs "Refused to apply inline style ...
- [UX-265](docs/backlog/scenarios/UX-0265-the-handoff-answers-the-read-but-not-the-preflight.md) — Reported from a real project: the Perfetto hand-off stopped working in latest Chrome, with "blocked by cors policy, no access control allow origin header is present on the requested resource"
- [UX-261](docs/backlog/scenarios/UX-0261-the-first-view-ranks-what-is-big.md) — The first screen met the reader with eleven near-identical blast counts;
- [UX-266](docs/backlog/scenarios/UX-0266-two-of-three-pages-run-nothing.md) — Reported from a real run: a CSP problem on `sql.html`.
- [UX-267](docs/backlog/scenarios/UX-0267-every-object-is-a-details-called-object.md) — Every object *and every array* rendered as `<details><summary>object</summary><pre>{raw JSON}</pre>` - 34 such cells and 32,393 characters of `<pre>` on a 44-element run, the largest 8,191 and…
- [UX-268](docs/backlog/scenarios/UX-0268-six-maps-are-one-table.md) — Six of the seven wide `signals` maps are the same element list rendered six times;
- [UX-269](docs/backlog/scenarios/UX-0269-a-long-field-shows-all-of-itself.md) — Field contents measured per field: 678 chars of `copy_text`, 572 of `capacity_model_note`, 293 of `attribution_hints.resource_wait_us` - all shown in full, always
- [UX-270](docs/backlog/scenarios/UX-0270-the-critical-path-is-its-own-section.md) — The critical path - the run's most important list - was a row inside a section named after a schema key
- [UX-271](docs/backlog/scenarios/UX-0271-the-rail-is-flat.md) — The rail is one flat list and the report renders 30+ sections;
- [UX-272](docs/backlog/scenarios/UX-0272-the-header-is-four-stacked-paragraphs.md) — The header stacks four block elements and was reported as too long
- [UX-277](docs/backlog/scenarios/UX-0277-every-table-cell-stringifies-its-own-structure.md) — `UX-267`'s width-not-depth rule was wired into `renderPairs` (which draws `<dd>` cells) and never into `buildTable` (which draws every `<td>`), so 6 cells rendered raw JSON, 11 joined arrays, one…
- [UX-289](docs/backlog/scenarios/UX-0289-one-element-table-many-presets.md) — the page drew 19 element tables over 13 populations and the one table every element is in carried 13 columns, because it served every question at once - and it had bounds and filters but **zero named…
- [UX-292](docs/backlog/scenarios/UX-0292-thirteen-tables-share-one-view-state-key.md) — `UX-211` keys a table's view state by the table's name and `renderStructured` named every nested table `value`, so thirteen tables answered to `f.value` - a filter typed into one landed, on the other…
- [UX-278](docs/backlog/scenarios/UX-0278-the-magnifier-opens-nothing-for-most-elements.md) — a magnifier that consumes the click and does nothing: the detail cap excluded 1,178 of 1,202 elements, so the affordance was absent for 98% of the run and dead where it was present
- [UX-279](docs/backlog/scenarios/UX-0279-forty-three-copy-controls-and-no-way-to-know-what-they-copy.md) — 43 copy controls, three vocabularies, `Copy` fourteen times over two different payloads, and not one `title` among them
- [UX-280](docs/backlog/scenarios/UX-0280-copy-as-markdown.md) — JSON pastes into a ticket as a code block somebody has to read
- [UX-284](docs/backlog/scenarios/UX-0284-the-table-tools-are-below-the-table-and-scroll-away.md) — the table tools sat below their table and scrolled away: 28 of 43 inputs started below the table they belong to, all 43 were `position: static`, and the jump box was at y=1236 on a page whose fold is…
- [UX-281](docs/backlog/scenarios/UX-0281-the-satellite-pages-are-dead-ends.md) — both satellite pages were dead ends;
- [UX-282](docs/backlog/scenarios/UX-0282-the-perfetto-fallback-is-below-the-button-that-fails.md) — *"Nothing opened? Use the direct link"* sat three paragraphs under the button it is about, read only by somebody who has just watched that button fail
- [UX-283](docs/backlog/scenarios/UX-0283-the-bottleneck-view-names-elements-you-cannot-reach.md) — the bottleneck block rendered all seven of its members and carried **zero** links out of the entire `structural` section - nine choke points, none clickable
- [UX-286](docs/backlog/scenarios/UX-0286-the-report-is-forty-eight-fragments-with-no-chapters.md) — forty-eight sections averaging 0.24 screens with nothing grouping them: a report read by scrolling past fragments, and a rail of thirty-one top-level entries
- [UX-285](docs/backlog/scenarios/UX-0285-the-identity-blocks-are-split-and-the-blast-box-is-last.md) — three identity blocks answering one question, split across the page - `summary` and `run_instance` at screens 1.4 and 1.6, `producer` at 10.9 of 18.8 - and the blast control, an interactive query, as…
- [UX-296](docs/backlog/scenarios/UX-0296-the-view-that-parses-nothing.md) — `bga view` on a real ~2 GB dual-plane snapshot froze in parsing and died of memory near server start: `serve()` built every payload before the socket existed, running every whole-file load path in…
- [UX-312](docs/backlog/scenarios/UX-0312-questions-for-the-trace-that-can-finally-answer-them.md) — the canned SQL library was track-scoped by `UX-210` and arg-scoped by `UX-204`, both against the legacy Chrome JSON trace;
- [UX-314](docs/backlog/scenarios/UX-0314-the-deep-link-perfetto-refuses-to-follow.md) — the `?url=` deep link was refused by ui.perfetto.dev's own `connect-src` on every port `bga view` binds, so the handoff that `UX-299` made the only transport above 4 MiB failed silently in the field
- [UX-316](docs/backlog/scenarios/UX-0316-exhibits-drawn-at-annotation-size.md) — every drawing shared one geometry - `SPARK_HEIGHT = 20` / `STRIP_HEIGHT = 8`, calibrated for the sparkline beside a table cell - so the three drawings that are their section's whole answer drew at…
- [UX-318](docs/backlog/scenarios/UX-0318-the-rabbit-hole-announces-its-depth.md) — a fold said how *wide* it was and nothing about how deep, and a nested table's own scroll sat inside a scrolling parent - so the reader could neither see the rabbit hole's depth nor reach all the…
- [UX-317](docs/backlog/scenarios/UX-0317-apparatus-in-its-place.md) — the save-the-trace sentence rendered in the sticky header, two blocks above the control it explains and paid for on every screen;
- [UX-319](docs/backlog/scenarios/UX-0319-the-chain-folds-and-the-clicks-are-counted.md) — the critical chain's element listing rendered whole - `UX-187` had folded the text report's chain and `UX-196` the drawn strip, and the third surface got neither - and nobody had ever measured what…
- [UX-321](docs/backlog/scenarios/UX-0321-the-question-that-can-never-answer.md) — `element-commands` filtered Plane 2 slices on `debug.element`, a key only Plane 1 carried, so it returned zero rows on every trace this emitter can write - silently, and the dictionary guard could…
- [UX-320](docs/backlog/scenarios/UX-0320-the-page-conforms-to-its-new-sections.md) — round 44 extended the visual contract with four sections, and the `UX-305` precedent says an extension is not real until the existing page is audited against it and the audit is a guard
- [UX-315](docs/backlog/scenarios/UX-0315-the-canned-why-renders-with-doubled-spaces.md) — every canned question's `why` renders with doubled spaces: the library concatenates each `why` across source lines and the file's convention began every continuation with a space while the previous…
- [UX-307](docs/backlog/scenarios/UX-0307-the-export-ships-the-source-comments.md) — the export inlines every viewer module and this project's modules are commented by design, so the argument for each rule was believed to ride into every attachment - 175 KB of a 196 KB page
- [UX-299](docs/backlog/scenarios/UX-0299-a-handoff-that-does-not-carry-the-trace-in-its-hands.md) — the tab-to-tab handoff fetches the whole trace into the report page, posts it to Perfetto's window and was measured at 25 KB - and it is the same design at 1.5 GB, where the browser tab meets the…
- [UX-305](docs/backlog/scenarios/UX-0305-emphasis-is-a-budget.md) — styleguide §4 budgets emphasis - one emphasized element per block, one accent, text in ink never in status tone - and the page had grown section by section without ever being read against it
- [UX-303](docs/backlog/scenarios/UX-0303-the-shape-before-the-rows.md) — styleguide §2 asks that a value which *is* a shape draws as its shape first;
- [UX-304](docs/backlog/scenarios/UX-0304-dark-first-with-two-grades-of-token.md) — the page was authored light-first with a dark media override and the reader it was built for reads dark;
- [UX-302](docs/backlog/scenarios/UX-0302-the-mapping-made-law.md) — round 41's style guide made §1 a dispatch table on paper;
- [UX-301](docs/backlog/scenarios/UX-0301-the-ordering-authority-moved-and-left-its-old-uniform.md) — round 40 ran `UX-235`'s own acceptance mutation - `root.prepend(decision)` to `append` - and the booted page did not change: `UX-286`'s chapter pass had become the ordering authority, leaving five…
- [UX-334](docs/backlog/scenarios/UX-0334-a-console-the-page-keeps-clean.md) — [a console the page keeps clean](docs/backlog/scenarios/UX-0334-a-console-the-page-keeps-clean.md)
- [UX-335](docs/backlog/scenarios/UX-0335-reading-start-time-of-undefined.md) — [reading 'start_time' of undefined](docs/backlog/scenarios/UX-0335-reading-start-time-of-undefined.md)
- [UX-338](docs/backlog/scenarios/UX-0338-the-page-draws-the-element-population-twice.md) — [the page draws the element population twice](docs/backlog/scenarios/UX-0338-the-page-draws-the-element-population-twice.md)

**store**

- [UX-325](docs/backlog/scenarios/UX-0325-aggregate-crashes-on-every-user-install.md) — `bga snapshot --aggregate` - named in `docs/README.md` as one of the commands to know - died with `ModuleNotFoundError: No module named 'tools'` on every plain `pip install`, so the feature had never…
- [UX-300](docs/backlog/scenarios/UX-0300-what-a-two-gigabyte-snapshot-does-to-a-store.md) — one field snapshot reached ~2 GB and the store's retention thinking dated from kilobyte captures: the raw log kept by default on an 8-12% measurement, pruning that thinks in age and count, and…

**guards**

- [UX-256](docs/backlog/scenarios/UX-0256-the-default-open-state-is-a-policy-nobody-checks.md) — "A checker if everything is really collapsed by default".
- [UX-257](docs/backlog/scenarios/UX-0257-nothing-reads-the-pages-geometry.md) — Every geometric claim about the viewer - "nothing overlaps", "the first content is above the fold" - was measured by hand and then held by nothing, because the shim the guards run on has no layout…
- [UX-264](docs/backlog/scenarios/UX-0264-the-dom-shim-is-copied-twenty-five-times.md) — The DOM shim every viewer guard runs on was written inline **25 times**, so each of three fidelity defects had to be found in the page and then fixed twenty-five times - and `UX-263`'s seven-file fix…
- [UX-274](docs/backlog/scenarios/UX-0274-the-context-map-is-guarded-on-one-half-of-the-tree.md) — the context map's guard globbed `bga/` and `tools/` only, so the `tests/` half had drifted to 5 of 12 entries with every figure stale
- [UX-276](docs/backlog/scenarios/UX-0276-a-guard-can-rest-on-a-path-no-clone-has.md) — round 37's two new guards rested on a `bga snapshot` store that is ignored by design, so they passed on one machine and failed CI on all four Python versions before an assertion ran
- [UX-293](docs/backlog/scenarios/UX-0293-a-ci-check-pins-a-contract-version.md) — `UX-288` moved `analyze/v1` to `analyze/v2` on purpose, the suite was green at 3463 passed and `make lint` clean - and CI went red on a packaging smoke test that pinned the contract literally, in the…
- [UX-287](docs/backlog/scenarios/UX-0287-the-export-ceiling-is-measured-on-a-four-element-run.md) — the export's byte ceiling was asserted against a **four-element** run, so it bounded the one quantity that barely varies while the content that drives the size went unwatched - the committed…
- [UX-336](docs/backlog/scenarios/UX-0336-the-loop-that-got-slow.md) — [the loop that got slow, measured and re-tooled](docs/backlog/scenarios/UX-0336-the-loop-that-got-slow.md)
- [UX-332](docs/backlog/scenarios/UX-0332-the-cascade-beats-the-first-match.md) — [the cascade beats the first match, and two record nits](docs/backlog/scenarios/UX-0332-the-cascade-beats-the-first-match.md)

**docs**

- [UX-242](docs/backlog/scenarios/UX-0242-the-capacity-recommendation-is-documented-nowhere.md) — `bga analyze` computes `capacity_recommendation` and no instructional document named it;
- [UX-243](docs/backlog/scenarios/UX-0243-the-memory-envelope-reaches-no-reader.md) — `memory_envelope` decides whether `--builders` can go up and reached no reader;
- [UX-244](docs/backlog/scenarios/UX-0244-whatifs-convention-lives-in-its-own-docstring.md) — `bga whatif` publishes a projected makespan and what "fixed" means lived only in `whatif.py`'s `CONVENTION`
- [UX-245](docs/backlog/scenarios/UX-0245-the-architectures-cli-table-is-two-commands-behind.md) — the chapter titled "Real current CLI surface" was missing `bga blast` (ten rounds shipped) and `bga whatif`, and named `--explain` nowhere
- [UX-246](docs/backlog/scenarios/UX-0246-the-journey-guide-never-reaches-whatif.md) — the end-to-end journey walks capture → read → go inside → join → act → gate and named `bga whatif` nowhere in the act step
- [UX-273](docs/backlog/scenarios/UX-0273-the-rule-that-draws-a-nested-value-lives-in-one-task-file.md) — the width-not-depth rule governs every nested value in the report and `git grep` found it in exactly one task file
- [UX-247](docs/backlog/scenarios/UX-0247-the-architectures-verification-log-is-stale-about-itself.md) — a document's claim about its own currency, false: the Verification Log said 2026-08-18 while five commits had touched the file since
- [UX-322](docs/backlog/scenarios/UX-0322-the-cli-table-has-lost-the-viewer.md) — the architecture's command table had 18 rows against a tool with 31 commands, and the two a reader looks for first - `bga view`, the entry point for the whole viewer axis, and `bga timeline` - were…
- [UX-323](docs/backlog/scenarios/UX-0323-round-41s-audit-still-asserts-what-round-44-falsified.md) — `docs/audits/round-41.md` still asserted that "175 KB of the 196 KB page is commented JavaScript, because `--export` inlines modules verbatim" - the claim `UX-320` falsified and `UX-307` measured out…
- [UX-327](docs/backlog/scenarios/UX-0327-four-documented-invocations-that-do-not-exist.md) — the guides printed `bga` invocations the tool refuses, and the docs guard checked command *names* only - flags, subcommands and positional meaning were never checked
- [UX-294](docs/backlog/scenarios/UX-0294-eleven-viewer-modules-are-named-in-no-document.md) — review 3 found the viewer's fifteen ES modules named a handful of times in the architecture - `views.js` at 2,400 lines, `nav.js`, and `viewstate.js` at **zero** - so a reader opening `bga/viewer/`…
- [UX-295](docs/backlog/scenarios/UX-0295-whatif-v1-is-in-no-guide.md) — review 3 counted contract homes and found `whatif/v1` named four times across the spec, the architecture and a direction, and **zero** times in `docs/guides/` - the command documented, the document…
- [UX-306](docs/backlog/scenarios/UX-0306-the-guide-joins-the-tree.md) — round 41 wrote the web report's visual contract and left it beside the tree it governs;

<!-- /generated -->

## 0.2.0 — the build that says what it is (2026-08-24)

The first recorded release, and it is named for what it adds rather
than for what it fixes: **an artifact now says which build produced
it.**

`bga` reads its own past output as input — `@last`/`@prev`, the
baseline set, `cache-trend`, `store-aggregate` all open artifacts
written by whatever `bga` was installed at the time. Until this
release, nothing in those artifacts said which build that was:
`__version__` was read in two places, both the `--version` string, and
written into nothing. A run directory from the first week and one from
last week were indistinguishable to the tool reading them both.

**Contract delta:** none. All nine contracts stay at `v1`, and no
command or flag was added, renamed or removed. The version moves
because `0.1.0` had never moved and therefore could not signal that
anything had — and because from here the number is derived from this
recorded state rather than chosen.

**Upgrade note:** none required. Artifacts written by older builds
carry no producer stamp, and that absence reads as `unstamped` — an
explicit unknown, never as agreement. Nothing is rewritten, and no
comparison behaves differently yet; `UX-250` is where the recorded
stamp starts deciding anything.

**Carried findings.** `UX-241`'s first review filed three, all still
open and all documentation: the architecture's CLI table is two
subcommands behind (`UX-245`), the end-to-end guide never reaches
`bga whatif` (`UX-246`), and the architecture's own Verification Log is
stale about its currency (`UX-247`). They are named here rather than
left in the backlog alone, so "we knew" is on the record.

```text state
digest: 5a67b03d07ac
contracts: analyze/v2 blast/v1 compare/v1 correlate/v1 host/v1 plane2/v1 plane2/v2 sources/v1 store-aggregate/v1 store/v1 whatif/v1
commands: analyze baseline blast cache-logs cache-trend capture checkout-cost chrome-to-trace compare correlate cross-check diagnostics doctor extract floors gen-synthetic graph graph-from-show log-to-chrome native-to-chrome rebuild-set release-notes replay run-context snapshot sweep timeline utilisation view whatif wrap
```

### What landed

<!-- generated: UX-252 238→243 -->
5 scenarios closed (closed-row markers 238 → 243).

**contracts**

- [UX-248](docs/backlog/scenarios/UX-0248-there-is-no-authoritative-contract-inventory.md) — `schemas.names()` answers a narrower question than it looks like it does - the documents `bga --schema` can print, not the documents `bga` writes.
- [UX-249](docs/backlog/scenarios/UX-0249-nothing-an-artifact-records-says-which-bga-wrote-it.md) — `bga` reads its own past output as input, and nothing an artifact recorded said which build wrote it.
- [UX-250](docs/backlog/scenarios/UX-0250-comparison-refuses-on-host-and-mode-but-not-on-contract-movement.md) — `bga compare` refuses on host and on cache mode, with an exit code of its own, and had nothing to say about the two runs having been measured by different builds of the tool

**docs**

- [UX-251](docs/backlog/scenarios/UX-0251-a-release-is-a-contract-state-not-a-date.md) — `bga --version` said `0.1.0`, unmoved across 29 rounds and 247 scenarios;
- [UX-252](docs/backlog/scenarios/UX-0252-the-release-notes-should-be-generated-from-the-closed-rows.md) — Hand-writing release notes would make a third copy of facts that already live in the task file's Outcome and the closed row - and two hand-maintained copies of one fact drifting is this repository's…

<!-- /generated -->

Rows 1–238 predate recorded releases: they landed across twenty-nine
rounds under a version that never moved, which is the thing this
release fixes. Their history is
[`docs/backlog/scenarios/closed.md`](docs/backlog/scenarios/closed.md)
and each task file's Outcome, and reprinting 238 of them here would be
a copy of that file rather than a changelog.
