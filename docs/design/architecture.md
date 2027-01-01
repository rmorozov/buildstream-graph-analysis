# `bga`: Current Architecture — Three Analysis Planes

**Start here to orient in this codebase.** `docs/spec/specification.md` (v9) is the original design document and stays authoritative for full-length invariant/data-contract text — it is *not* wrong, but it describes the tool as originally scoped, and does not know about anything built since. This doc describes what `bga` actually does **today**, as one coherent system, and points at the real file/doc for every claim so you don't have to reconstruct that history yourself from the commit log and the backlog under `docs/backlog/` — run `python3 tools/dev_close_task.py --counts` for the scenario count.

**Want to *use* the tool rather than work on it?** [`docs/guides/real-project.md`](../guides/real-project.md) is the end-to-end walkthrough on a real project, with real output at every step.

## The shape of the tool today

`bga` was designed as a single-plane analyzer: given one real BuildStream run's element-level log, reconstruct the dependency graph, classify every wait gap into one of 8 attribution categories, and report certified/advisory floors — a **whole-project** view. That plane is real, done, and still the tool's core (`docs/spec/specification.md`'s v9 design, unchanged in its fundamentals).

What's changed since: two more planes, each a different **source of evidence** about the same builds, each deliberately kept as its own mechanism with its own horizon rather than folded into the first plane's `Σattribution == H` accounting.

- **Plane 1 (whole-project, spec-native)** answers *"which elements/phases dominate this build's critical path, and where is real scheduling/resource capacity being wasted across the whole run?"*
- **Plane 2 (intra-element, `UX-11`)** answers *"inside this one element's own sandbox, is its native build system actually achieving the parallelism it should, or silently serializing / contending against sibling elements?"*
- **Plane 3 (BuildStream's own persisted logs, `UX-91`)** answers *"what has this project been spending its time on across every build already on this machine — and how much of each element's time never reached the build at all?"*

The three differ in what they cost to obtain, which is most of why there are three:

| | source | needs | horizon | resolution |
|---|---|---|---|---|
| **Plane 1** | one run's element-level log | nothing live — a captured log analyzes anywhere | the whole run | milliseconds, ±1.5s of read-lag (`UX-110`) |
| **Plane 2** | processes inside the sandbox | a live `bst` + `bwrap` build, captured deliberately | one element's sandbox | microseconds, per process |
| **Plane 3** | `~/.cache/buildstream/logs` | **nothing at all** — the logs are already there | every build on the machine | one second, per activity |

No plane subsumes another. Plane 1 sees one START/SUCCESS pair per element and nothing below it. Plane 2 sees everything below it and has no idea what the schedule around it looked like. Plane 3 sees neither the schedule nor the processes — but it is the only one that is **free and retrospective**: it needs no capture, no flags, and no foresight, because BuildStream wrote the logs during builds that already happened.

### Where the planes connect

Plane 1 already tells you *which* elements are worth fixing and by how much (`UX-70`'s realizable saving, `UX-74`'s horizon, `UX-22`'s serialization-point detection). Plane 2 can now tell you, for any *one* of those elements, exactly what its own native build system spent its time on. Running Plane 2 across **multiple** elements of the same project opens a genuinely new class of question neither plane can answer alone: are several elements each independently, redundantly doing the *same* real sub-work inside their own sandboxes — the same expensive `configure` step, the same codegen invocation, the same dependency-resolution pass — that could be shared or cached once instead of paid for by every element separately?

**Confirmed real, not hypothetical, and now automatically detected** (`UX-23`, done): a real, fully-fresh `bst build all.bst` capture of `examples/05-cmake-cpp-toolchain` (6 cmake elements) traced under Plane 2, with real `--dir`-based element tagging, produced **37 redundant-operation findings, every one correctly spanning all 6 real elements** - including the exact CMake compiler-ABI-detection probe this section originally found by hand. Implementing element-tagging also surfaced and fixed a real, previously-latent correctness bug in `UX-11`'s own original design: pairing traced process START/END events by pid alone is unsound once a trace spans multiple elements, since each element gets its own independent `--unshare-pid` namespace and the same small pid number recurs across every element's sandbox. `UX-24` (Chrome Trace export for Plane 2, and a combined two-plane `perfetto.dev` view) is done too: one real single `bst build` invocation now captures both planes at once (`bst_native_build_tracer.py run --wrapped-log`), and a real end-to-end run confirmed the two clocks correlate correctly - Plane 2's earliest event landed exactly on Plane 1's own real build-start timestamp. Closest existing relatives: `UX-20` (batch/map-reduce simulation, but over already-observed element durations, not intra-element operation identity) and `UX-14`'s tier-2 design (PR #58/#61, cross-run calibration, a different but related use of multi-capture comparison).

## Real current CLI surface

Confirmed against `bga/cli.py` directly, not the original spec's Part 37 proposal (which this matches closely — see each subcommand's own `description=` citing its spec Part):

| Command | What it reports | Spec Part |
|---|---|---|
| `bga analyze RUN` | Full report — every section below, in one invocation | all |
| `bga graph RUN [--by-kind]` | Static dependency graph, critical path, structural (M6) metrics | 5, 14.1, M6 |
| `bga floors RUN [--cold] [--allow-partial-cold]` | Certified/advisory floors: `T∞`, `LB`, certified headroom, cold floor | 14–17 |
| `bga replay RUN` | Deterministic replay makespan (`T_C`) | 18 |
| `bga sweep RUN --resource R` | Capacity sweep for one resource — predicted `T_C` curve, knee point | 19 |
| `bga utilisation RUN` | CPU utilisation accounting | 30, M4 |
| `bga diagnostics RUN` | Blast radius, criticality probability, wall-clock shares | 20–29, M5 |
| `bga correlate RUN NATIVE_REPORT` | Joins this run with a Plane 2 native trace of the same build on element UID, and says what to fix. **Not spec-mandated**, `UX-51` | — |
| `bga blast TARGET [RUN]` | What rebuilds if one thing changes, from whichever end the reader has it — a git url (every element sourcing that repository: the monorepo case, where one ref decides them all), a path (the elements whose `local` sources stage it), or an element name (the elements whose cache key it moves). The answer says which reading it used, splits the closure into kinds that build and kinds that assemble, and prices it against the named run. A question, not a gate — exits 0 on any answer, and 2 on a name it cannot find (`UX-2193`). **Not spec-mandated**, `UX-172`/`UX-173`/`UX-182` | — |
| `bga churn [PROJECT] [--since D] [--diff R] [--run RUN]` | How often each element's cache key changes: the project's git log replayed over today's graph, read from the `.bst` files with no `bst` and no run; `--run` prices each commit's re-keyed union in a run's build times (`UX-1801`); `--diff` prints one change set's re-keyed elements as a target list. An upper bound per file. **Not spec-mandated**, `UX-1800` | — |
| `bga moves [PROJECT] [--run RUN] [--pair BASELINE CANDIDATE]` | Which change to the graph to make first: ties to cut, unread dependencies to drop, headers to split off, unchanged outputs to stop at, compiles to reuse, each priced by replaying the git log over the graph the moves above it leave (`bga/moves.py`, `bga/move_replay.py`), and the most an early cutoff could save, per element. A question, not a gate. **Not spec-mandated**, `UX-1815` | — |
| `bga interface-churn REPOSITORY START..END GLOB …` | How often a source repository's interface files change, by commit and by release tag, and which change at every release: version stamps (`bga/interface_churn.py`). Reads no file content. **Not spec-mandated**, `UX-1804` | — |
| `bga whatif [RUN] --element UID …` | What the build drops to if those elements were fixed *together*: one longest-path recompute with each of them zeroed, never a sum of their individual savings — which is wrong the moment two of them share a chain. "Fixed" means instant over this run's measured durations, so the figure is an upper bound and not a forecast; where slots set the wall the same selection is replayed at the run's own builders and printed first, since the path alone says less than it is worth there (`UX-2841`). `--drop-edge PRED SUCC` replays without that edge and prunes what only it pulled into the target's closure (`UX-1357`), and splits the saving into work removed (a second replay with only the pruned elements gone) and work moved alongside, the moved part capped by spare physical cores over the moved chain head's window when a Plane 2 report sits beside the run and unbounded without one or for a head with no measured CPU rate (`UX-1398`). `--split UID` makes one element two, moves the consumers Plane 2 calls `interface_only`, and prices a change to it and the full build over that graph (`UX-1803`). **Not spec-mandated**, `UX-230` | — |
| `bga variant-cost RUN RUN [RUN...]` | `junction-cost` is its old name, kept as an alias (`UX-1327`). N separate builds of one type under different variants, priced against one junctioned invocation: the elements they share by cache key, the pipeline cost paid N times, the union graph's T∞ and a lower bound on the one invocation, each figure citing its assumption. Refused for one run, mixed build types, or runs with no cache keys. **Not spec-mandated**, `UX-904` | — |
| `bga junction-cost RUN RUN [RUN...]` | The old name of `bga variant-cost`, kept as an alias. **Not spec-mandated**, `UX-1327` | — |
| `bga cutoff [BASELINE CANDIDATE]` | Which re-keyed elements came out byte-identical between two builds, and the build time an ideal early cutoff would have saved above them: the skipped set replayed over both builds' real artifacts, not assumed. Defaults to `@prev @last`; a question, not a gate. **Not spec-mandated**, `UX-1807` | — |
| `bga cache-trend RUN...` | Is the cache getting worse? A chronological *series*, not a pair — hit ratio, transfer seconds, churn per step, and a finding when the newest run leaves the band its trailing window describes. **Not spec-mandated**, `UX-103` | — |
| `bga release-trend [--type T] [--bundles DIR]` | What does each release cost to build, and what made it dearer? The last finished builds of each declared release, and per pair of neighbours the elements outside the noise of both (`bga/release_trend.py`, [design](release-cost.md)). **Not spec-mandated**, `UX-4008` | — |
| `bga pilot-results [DIR ...]` | What did the pilot's weeks show, and can it be enforced? Per class of build: judged and not judged, how many would have failed, the overhead against uncaptured builds, and whether the class has its own history (`bga/pilot_results.py`, read from the kit's `builds.tsv` and `verdicts.tsv`). **Not spec-mandated**, `UX-4240` | — |
| `bga compare BASELINE CANDIDATE` | Run-to-run deltas + improved/regressed verdict, and **two independent CI gates** — duration (`--fail-on-regression`, exit 4) and efficiency (`--fail-on-efficiency-regression`/`--min-efficiency`, exit 5); `--baseline-run`/`--band-k` compare against a baseline *set* instead of a fixed threshold, and `--elements-from-class` judges a build by each element's own earlier CPU times, or times by the clock without them (`bga/by_element.py`, `UX-4143`, `UX-4221`). **Not spec-mandated**, `UX-01`/`UX-03`/`UX-39`/`UX-59` | — |
| `bga cache-logs [PROJECT_DIR\|LOG_ROOT]` | **Plane 3** — BuildStream's own persisted element logs: per-element phase breakdown, sandbox tax, configure tax, developer tax. Needs no capture, and takes the project directory a user has rather than the log root they would have to derive (`UX-127`). **Not spec-mandated**, `UX-91`/`UX-99`/`UX-101`/`UX-102` | — |
| `bga wrap PROJECT LOG -- bst build TARGET` | **Plane 1's capture.** Runs a real `bst` command and writes the wrapped-format log every later stage reads - the first command in the README's own quickstart, and what `bga snapshot` calls when it captures for you. **Not spec-mandated**, `UX-67` | — |
| `bga capture run\|report\|census PROJECT` | **Plane 2** — trace processes inside element sandboxes (`--trace-opens`, `--trace-spine`), re-render a saved report, or run the static-binary census with no build at all. After the build, the raw log's copy-out, gzip and sharded parse: [the tail chapter](areas/tools-native_trace.md#after-the-build-the-raw-logs-copy-out-its-gzip-and-the-reports-shards-ux-1430ux-1440). **Not spec-mandated**, `UX-11`/`UX-105`/`UX-106` | — |
| `bga snapshot -- bst build TARGET` | The local loop as one command: `capture run --run-dir` + `analyze` + `compare` against the previous snapshot, into a project-local store (`.bga/runs/`), with `@last`/`@prev`/`@<stamp-prefix>` resolving for every argument that names a run directory. Composes those commands rather than reimplementing them, so it changes no number and keeps every refusal. **Not spec-mandated**, `UX-126` | — |
| `bga bundle --export STAMP \| --load FILE \| --resolve --key-fingerprint FP` | **The capture as one file.** Packs one snapshot's whole capture-layout set - the run directory *and* the Plane 2 report, raw trace, host samples, published analysis and build log beside it - into a single archive to `scp`, and loads one back into a project's store under its own stamp. The member list is derived from the layout contract, so `run/`-only tarring stops losing Plane 2; each member carries its contract version, so a bundle from a newer `bga` is refused rather than half-read. `--no-plane2` trades the large member for a small bundle and records the omission. `--resolve` rewrites pseudonyms read from stdin back to real names using this project's local map, listing any pseudonym-shaped token it cannot map rather than dropping it, and refuses if `--key-fingerprint` does not match this project's own key - nothing leaves this machine. **Not spec-mandated**, `UX-520`/`UX-1064` | — |
| `bga jobserver doctor [--helper PATH]` | Why a pool does not reach a tool: runs the wrappers' own trust check (`bga-token check`, the `token_check` `run` and `relay` call) in the caller's environment and names the auth word, the first refusal or `trusted`, and inside a capture the subpool policy and the memory gate. Takes no token. **Not spec-mandated**, `UX-1516` | — |
| `bga doctor [PROJECT] [--jobserver [-- bst ... build TARGET]]` | Can this machine capture at all (`--jobserver`, `UX-1930`: what `--jobserver auto` will meet in the project's command text and the host, never "clear"): `bst`, a real `bwrap` sandbox, a compiler, Plane 3's log tree, whether the project loads and what it stages — each failure with its own remedy. Read-only; exits non-zero only on a real failure. **Not spec-mandated**, `UX-125` | — |
| `bga baseline --glob REFS -n N` | Assemble a baseline *set* from published capture refs and band-compare against it in one command, refusing a set whose captures are not comparable. **Not spec-mandated**, `UX-96` | — |
| `bga view RUN [--export FILE]` | **The report as a page.** Serves the run on `127.0.0.1` at a kernel-chosen port and opens a browser at it, or writes one self-contained file with `--export`. Renders the *schema*, not the report, from the same payloads the subcommands publish - so it can disagree with the CLI only by being stale. Where the reader stops depends on the question: see [what the viewer answers](../guides/what-the-viewer-answers.md). **Not spec-mandated**, `UX-193`/`UX-195` | — |
| `bga timeline RUN` | **Both planes on one clock.** Emits Perfetto's own TrackEvent protobuf by default (`--format chrome` for the legacy JSON), with Plane 1 element spans and Plane 2 process slices scoped by `slice.category` and joined on the element uid both carry. The trace `bga view`'s Perfetto button hands off, and the thing a reader drops to when the page's aggregates are not enough. **Not spec-mandated**, `UX-188`/`UX-298` | — |
| `bga extract` / `rebuild-set` / `log-to-chrome` / … | The remaining eleven thin aliases dispatching to the programs in `tools/`, which stay independently runnable as `python3 -m tools.<module>` — the workflow reads as one tool without merging the code. Format converters and internal utilities: a reader looking for what `bga` *answers* wants the rows above, not these. **Not spec-mandated**, `UX-67` (`bga/tools_dispatch.py`) | — |

Every conclusion the text report draws is also published by `--format json` as a `findings` array, each entry with a stable `id`, a `severity` and the numbers behind it (`UX-75`). Both renderers consume the same list, so they cannot disagree, and a CI consumer keys on `id` rather than re-deriving a threshold out of the renderer.

**`bga analyze --explain`** is how the provenance chain below is reached from the command line: under each claim it prints the evidence fields it was drawn from, the rule that fired, and the trace query that deepens it (`UX-229`). The mechanism is published in `analyze/v7` either way; the flag is what makes it visible to a reader who has a terminal and not a payload.

## Real package structure (Plane 1)

`bga/` mirrors the spec's own pipeline stages fairly directly:

```text
ingest/       -> load run-context/v9, graph/v9, trace/v9 (Part 32 data contracts)
normalize/    -> timestamp quantization, clamp, violation reporting (Part 3)
occupancy/    -> per-resource interval sweep (Part 4)
graph/        -> EDG, critical path, dominators, depth (Part 5, 14.1)
attribution/  -> blame-chain walk, 8-category wait-gap classification (Part 7-12)
floors/       -> LB/capacity/cold/serialization floors (Part 14-17), and
                 LB_cpu, the one that divides by cores not slots (UX-891)
replay/       -> deterministic scheduler, capacity sweep, duration_overrides hook (Part 18-19)
utilisation/  -> CPU accounting (Part 30, M4)
diagnostics/  -> blast radius, Monte-Carlo criticality, leaf/deferrability (Part 20-29, M5)
structural/   -> M6 graph metrics, batching (UX-20), serialization-point detection (UX-22)
validation/   -> determinism harness, invariant checks, provenance (Part 35, I1-I13)
findings.py   -> every conclusion the report draws, as data (UX-75) - the single
                 place that decides what is worth saying; both renderers read it
correlate.py  -> the two-plane join (UX-51), a third consumer of two finished
                 artifacts that neither plane knows about
tools_dispatch.py -> `bga <alias>` -> tools/ programs, lazily imported (UX-67)
report/       -> text/JSON rendering (presentation only, since UX-75)
```

`tools/` is a separate, deliberately-not-`bga`-internal set of scripts that turn a real `bst` invocation into `bga`-ingestible input (needs a live `bst`+`bwrap` install; `bga` itself never does) — full data-flow diagram in `docs/spec/ingestion-pipeline.md`. `tools/bst_native_build_tracer.py` (+ `tools/native_trace/`) is Plane 2 — see below. Every command in the CLI table above that dispatches into `tools/` runs one of these files:

- `bga wrap` -> `tools/bst_run_wrapped.py` — Plane 1's capture
- `bga extract` -> `tools/bst_extract_run.py` — a log plus a project becomes a run directory
- `bga capture` -> `tools/bst_native_build_tracer.py` — Plane 2's tracer, over `tools/native_trace/bwrap_shim.py` (the shim ahead of the real `bwrap`), `tools/native_trace/hook.c` (the `LD_PRELOAD` hook), `tools/native_trace/spine.c` (the ptrace spine, for static binaries), `tools/jobserver/client/token.c` (`UX-1512`: `bga-token`, the static helper a token-holding wrapper execs), `tools/jobserver/client/jsgate.c` (`UX-1854`: the preload that feeds a make's own pool from the inherited one; built, loaded from `UX-1856`), `tools/native_trace/trackevent.py` (Perfetto's own TrackEvent writer), `tools/native_trace/pool_escapes.py` (`UX-1542`: the processes that left their sandbox's jobserver pool, read off the hook's `jsauth=`), `tools/jobserver/client/wrappers/` (UX-846's jobserver token-holding wrappers), `tools/native_trace/prebuilt.py` (`UX-1373`: the hook and spine a `BGA_HOOK=prebuilt` wheel ships, used while their stamp matches) `tools/native_trace/source_subtree.py` (`UX-1573`: each element's compiler-proper CPU keyed by the source directory it read), `tools/native_trace/recc_statsd.py` and `tools/native_trace/recc_worth.py` (`UX-3272`: recc's own metric lines, and what its cache cost and saved), `tools/native_trace/recc_cost.py` (`UX-1808`: what recc did per element, from its process tree and its statsd file), `tools/native_trace/bazel_clients.py` (`UX-3063`: the bazel clients that build, whose actions the hook cannot see), `tools/native_trace/slot_memory.py` (`UX-3041`: how many jobs ran at each memory size, for the memory a jobserver slot needs) and `tools/jobserver/` (`UX-901`: the token pool and its ledger, behind an import boundary — the tracer is its only caller; detail in `docs/design/areas/tools-native_trace.md`)
- `bga cache-logs` -> `tools/bst_cache_logs.py` — Plane 3's reader
- `bga snapshot` -> `tools/bga_snapshot.py` — the local loop as one command
- `bga timeline` -> `tools/bga_timeline.py` — both planes on one clock
- `bga view` -> `tools/bga_view.py` — the report as a page
- `bga doctor` -> `tools/bga_doctor.py` — can this machine capture at all; `--jobserver` reads the project's commands and the host (`tools/jobserver_preflight.py`, `UX-1930`)
- `bga reuse` -> `tools/reuse/cli.py` — an intervention, not a reading: a build that takes the outputs of identical commands (`UX-3620`)
- `bga baseline` -> `tools/bst_baseline_set.py` — the baseline set and its band

### Where fixtures come from

Nothing in `tools/` above answers *"give me a build of this shape"* —
they all wrap a build somebody already has, or read one. Two things do,
and they split the question rather than competing for it. `UX-463`
settled the split by asking which axes each half can reach:

| | curated fixtures | generated projects |
|---|---|---|
| written by | `tests/fixtures/topologies.py` | `tools/bga_gen_project.py` |
| produces | an ingested triple: `graph.json`, `trace.json`, `run-context.json` | a BuildStream project `bst build` accepts |
| needs `bst` | no | to *build* what it writes, yes |
| owns | graph shape, where the wall-clock sits, run mode, source topology | outcome, sandbox profile, scale |

The line between them is not convenience. A curated triple is
deterministic to the microsecond, and that is the **only** way to build
a fixture whose two longest paths are within a few percent of each
other — a real build cannot be asked for a near-tie critical path, and
`blast_radius_disagrees_with_horizon` and `shared_base_wide`'s
`tie_ratio` both exist because of it. Going the other way, a synthesised
trace can only assert what its author already believed: a process storm
or inode-count staging is something the `LD_PRELOAD` hook and the ptrace
spine *observe*, so **that axis does not exist above `bst`** and no
amount of writing JSON reaches it. A real failed build is the same
argument in one instance — it is the only thing that shows the capture
path survives one (`UX-156`, `UX-148`).

`tools/gen_synthetic_scale_run.py` is the curated half at a scale
nobody hand-writes: a synthetic run directory, by default 1202 elements
over 14 real levels, scheduled onto 16 builders by a real
dependency-respecting greedy pass so the trace satisfies the same
ordering and capacity properties a real capture does. It exists because
the second audit round found four defects invisible at eleven elements
(`UX-41`–`UX-44`), and their acceptance tests all cite this fixture;
running it with the same `--seed` reproduces the directory byte for
byte. Like every curated fixture it exercises the **analysis** side
only — nothing about a synthesised run directory says whether the
capture tools survive a thousand-element build, which is the sentence
`bga_gen_project.py` exists to stop this document from having to
hedge.

Captures are never committed (`UX-189`): every `examples/*/.bga/` is
git-ignored, so a clone carries the fixtures above and no run of a real
build at all. That is why two censuses exist to say what a clone can
actually reach — `tools/dev_finding_coverage.py` for findings and
`tools/dev_trace_coverage.py` for trace carriers. Both are dev
instruments and are listed with the rest in the fixing guide's §6
context map rather than here; this section is about where a *shape*
comes from, and a reader who wants the instrument list is one link
away.

## Plane 2: intra-element native-build-system tracing (`UX-11`)

Rounds 11-73 built how `bga` traces inside one element's own sandbox
— the hook's four measured fields, the element-attribution fix and
what is built on the per-element split. That mechanism prose is in
[`docs/design/areas/tools-native_trace.md`](areas/tools-native_trace.md);
the four `tools/native_trace/` members it names are also named at
"Real package structure" above, where the file-per-command guard
reads them.

## Plane 3: BuildStream's own persisted logs (`UX-91`)

`bga cache-logs PROJECT_DIR` reads BuildStream's own per-element logs
with no capture, no flags and no foresight — what each report buys
and costs, and why nothing it finds may feed a certified floor, is in
[`docs/design/areas/tools.md`](areas/tools.md) (`UX-810`).

## Joining the planes (`UX-51`, `UX-100`)

How Planes 1 and 2 are joined on the element UID by `bga/correlate.py`, why a merged capture would buy nothing, and the four properties that make the join trustworthy, is in [`docs/design/areas/bga.md`](areas/bga.md) (`UX-816`).

## The ingestion path now measures itself (`UX-105`–`UX-110`)

How Plane 1 and Plane 2's own ingestion mechanisms measure their
own blind spots — Plane 2's static-linkage census and optional
ptrace spine, the one joined process list, and Plane 1's own
timestamp-resolution check against BuildStream's elapsed prefix —
is in [`docs/design/areas/tools.md`](areas/tools.md) (`UX-815`).

## What the 2026-08-16 audit round changed structurally

The three ways `UX-27`..`UX-40` changed the shape of what the tool asserts — two efficiency numbers instead of one, a single capacity verdict everything conditions on, and two independent CI gates instead of one threshold — is in [`docs/design/areas/bga.md`](areas/bga.md) (`UX-816`).

## What the real-capture rounds (7–10) changed structurally

What auditing against a real `freedesktop-sdk` capture changed from round 7 — ranking by realizable saving rather than share of path, one capture answering several questions, findings published as data, and the caches-off gap `UX-86`/`UX-170` closed — is in [`docs/design/areas/bga.md`](areas/bga.md) (`UX-816`).

## Core invariants still load-bearing (Plane 1)

The spec's invariants still load-bearing on Plane 1 — I4, I8, I9, I11, I12 — and which guard exercises each, is in [`docs/design/areas/bga.md`](areas/bga.md) (`UX-816`).

## What a projection is, and why it is a bound (`UX-230`, `UX-74`)

`bga whatif` and the page's what-if panel answer one question — *what
would the build drop to if these were fixed together* — and why the
answer is a **bound**, not a forecast, plus what is built on the one
recompute, is in
[`docs/design/areas/bga-replay.md`](areas/bga-replay.md) (`UX-807`);
the non-summing arithmetic worked example below stays here, where
`tests/unit/test_the_whatif_convention_is_one_claim.py` reads it.

**It is one recompute, never a sum.** Whether two savings add is a
property of *this* graph, and it is the opposite of the intuition:

```text
freedesktop-sdk capture, measured by UX-74:
  same chain      cmake-stage1 + openssl + doxygen
                  individually 1569.8s + 522.5s + 513.5s = 2605.8s
                  jointly                                  2605.8s   (adds exactly)
  different chains  cmake-stage1 + git-minimal
                  individually 1569.8s + 547.7s          = 2117.5s
                  jointly                                  1569.8s   (takes the maximum)
```

## Real extensions beyond the original spec

Everything beyond the spec is **additive**, not a spec contradiction — each is clearly marked non-spec in its own code/docstrings.
`UX-01`..`UX-76` shaped the architecture this document describes; they and everything filed since are indexed with their status in
[`docs/backlog/scenarios/README.md`](../backlog/scenarios/README.md), the live list, and each item has its evidence trail in its own file.

## The viewer axis (rounds 21-26)

The three planes above are how `bga` *measures*; rounds 21-26 built how it is *read* into `bga view`, a schema-driven page served with no build step, a strict CSP and one rule that holds the rest together — a viewer that derives a conclusion is a second analyzer, the no-arithmetic boundary. `--export` inlines the same served documents into one self-contained HTML file. The server, the CSP, the presets, the shape-to-control mapping and the no-arithmetic boundary are in [`docs/design/areas/bga-viewer.md`](areas/bga-viewer.md); the chapter count, the value rule and the module map below are read directly by their own guards and stay here.

- **The document has chapters** (`UX-286`, round 39). Forty-eight
  sections averaging 0.24 screens, grouped by nothing, made the fragment
  the reader's only unit of navigation. `bga/viewer/chapters.js` groups
  them into six chapters, each named for a question the reader has -
  and the sections that answer it are the ones whose published
  `bga:question` is a spelling of that question. The table is in the
  viewer rather than the schema because twelve of the forty-eight
  sections are built by the page and published by no contract;
  `bga:rail` is the fallback, so a payload key added later lands in
  the chapter its rail already names. The side list is one button a
  chapter, and the header's search finds the sections (`UX-4654`). Grouping cost no height: 18.51 screens to 18.10 on the
  1,202-element run, because the chapter boundary carries separation
  the sections no longer need between them. Padding every section to
  one screen was refused on the measurement that it adds 31.3 screens
  of whitespace
  ([Direction 13](directions.md#direction-13-chapters-not-slides)).
- **A value is drawn by width, not depth** (`UX-267`, round
  36). The hints above decide what a field is *called* and where it
  sits; this decides what happens to its **value**, and it applies to
  every object- or array-valued field in every published schema without
  a page edit. `renderStructured` picks one of three renderings by how
  wide the value is: narrow objects and short arrays are **inlined**
  into their cell, wider ones become a **bounded table** that scrolls
  inside itself, and only what is wider still **folds** — labelled with
  what it holds, never with the word "object". Long *text* is a
  separate case: a long **value** truncates with the whole thing kept
  behind a fold, and a long **explanation** does not truncate, because
  the sentence is the point.

  The thresholds are exported names in `bga/viewer/cells.js`
  (`OBJECT_INLINE_FIELDS`, `ARRAY_INLINE_ITEMS`, `CELL_TEXT_CAP`) rather
  than numbers repeated here, so a later round moves them in one place.
  Depth is deliberately not the criterion, and that is the whole
  choice: a two-level object of four fields reads fine inline, and a
  flat one of forty does not. The
  rule is [Direction 12](directions.md#direction-12-label-values-never-show-raw-json);
  its argument, and what the page looked like before it, is in
  [`directions-arguments.md`](../audits/directions-arguments.md#direction-12-the-report-is-read-not-decoded-argued-2026-08-24-round-35).

### Which file owns what

`UX-294`. The principles above are written down; the map from a
principle to the file that implements it was not, so a reader opening
`bga/viewer/` had to derive it. One line each — the file is its own
description, and this table's job is only to say which one to open.

| module | owns |
|---|---|
| `app.js` | the boot sequence, the payload fetches, the findings block, and the router that sends a section key to whatever draws it |
| `views.js` | what several parts draw with: the reader tag, the status line, the folded rest of a list and the folded path (`UX-337`, `UX-4650`) |
| `element.js` | the element object — one element's facts and history, and the sections built per element (`UX-216`, `UX-337`) |
| `findings.js` | what bga found: a finding, its evidence, the question it stands under, and the verdict of a comparison (`UX-4650`) |
| `part_first.js` | the first part of the page: how long the build took and what to fix first, with the reader picker and the what-if (`UX-207`, `UX-4650`) |
| `part_time.js` | where the time went: the drawings over time, the critical path and the answers of the time blocks (`UX-4650`) |
| `part_machine.js` | how the machine was used: the sizing card and the answers of its blocks (`UX-4650`) |
| `part_elements.js` | the elements, and what a change to one rebuilds: the blast box and tree (`UX-4650`) |
| `part_compare.js` | what changed since an earlier run: the elements that moved, what was rebuilt for nothing, the usual range and the builds beside it (`UX-4661`) |
| `many_page.js` | the page for all builds, `many.html`: lengths by machine, machines for a day, a year of changes, what to change first (`UX-4663`) |
| `part_trust.js` | what each statement rests on: evidence, provenance and the investigation context (`UX-229`, `UX-4650`) |
| `recipe.js` | the page of one recipe: when it ran, its kinds of work, a trial of less, what it is tied to, and all recipes on one map (`UX-4665`) |
| `perfetto_questions.js` | the query library drawn; `questions.js` holds it as data (`UX-4650`) |
| `cells.js` | what a column is, and how a small value reads inside a cell; split from `structured.js` by `UX-4651` |
| `rows.js` | the shapes every part is drawn in: a question's row and its menu, a bar, a list of bars, a fix, a choice of views (`UX-4651`) |
| `structured.js` | a value becomes a table and the table becomes interrogable — columns, filters, sort, Top-N, presets, folds, the copy control (`UX-201`, `UX-289`, `UX-337`) |
| `pairs.js` | a map drawn as a pair list, and the element-keyed signals lifted out of it into one table with its presets (`UX-268`); split from `structured.js` by `UX-1028` |
| `format.js` | the `bga:` hint keys the page reads (its docstring carries the count, `UX-654`), the readers that pull them off a schema node, the formatters they select, and `el` — the one node constructor (`UX-201`, `UX-337`) |
| `primitives.js` | what everything may use and that uses nothing: the SVG namespace, the bar row, the anchor spelling, and whether this page is served (`UX-337`) |
| `shapes.js` | the styleguide's §1 dispatch table as code: value shape + hint → the one control that draws it (`UX-302`) |
| `tables.js` | the element table, its columns, sorting and the preset filters `bga:presets` declares |
| `nav.js` | the rail, the anchors, section collapse, and the jump box / command palette |
| `outline.js` | the parts of the page in the order it reads, the question each answers and the sections it holds, as data (`UX-286`, `UX-4650`) |
| `chapters.js` | the chapter grouping that turns forty-eight sections into a document (`UX-286`) |
| `viewstate.js` | the URL fragment contract — the working set `UX-211` and `UX-225` publish links against — and the one per-browser preference that stays in storage, the copy format (`UX-280`) |
| `focus.js` | focusing one element and dimming the rest (`UX-222`) |
| `tablefocus.js` | opening one nested or capped table full width, and putting it back (`UX-318`) |
| `drawings.js` | sparklines and density strips: the size scale, the two drawing grades, and the boundary on what one may print (`UX-303`, `UX-316`) |
| `controls.js` | `name`/`id` for every form control the page builds, and `for` on the labels beside them — imports nothing, so `views.js` may use it (`UX-334`) |
| `rawjson.js` | the "view as JSON" toggles, and the record of which section each blob came from (`UX-302`) |
| `questions.js` | the canned SQL library, its categories, and the `why` each question carries (`UX-210`, `UX-312`) |
| `perfetto.js` | the handoff transports: `postMessage`, the `?url=` deep link, and what Perfetto's CSP will fetch (`UX-314`) |
| `perfetto_page.js` | the standalone handoff page `bga view --perfetto` lands on — and, since `UX-373`, the query library under it, which was `sql.js` |
| `trace_context.js` | the finding→query mapping that gives an investigate button its question (`UX-229`) |
| `sections.js` | the section walk: a payload and a schema become DOM — findings, verdicts, the empty-population sentence, the section router and the summary. Draws and returns; never touches the document, the URL or an event, which is `app.js` (`UX-450`) |
| `style.css` | every colour, the two token grades, and dark as the design surface (`UX-304`) |

`tests/unit/test_the_viewer_modules_have_a_home.py` holds this table
and the directory equal in both directions, so a new module that no
one documented reddens rather than joining the eight that once had no
entry here.

## The published contracts

The tool's external surface, one line each. **`--schema` is the source
of truth** - it prints the JSON Schema from `bga/schemas.py`, which the
renderers are built against, so nothing here is a second copy to drift.

| schema | what it is | printed by |
|---|---|---|
| `analyze/v7` | one run's analysis: attribution, floors, the element population, the graph's shape, findings, the headline decision, next steps, who each finding is for (`readers`, `UX-372`), and the provenance behind each claim. **v7** (`UX-1247`) changed `by_binary` from a map of binary to calls to one row per binary — `{binary, cpu_us, wall_us, calls, elements}`, ranked by CPU, summed by `bga.plane2.binary_totals` over `binary_cost`'s pairs; a consumer reading it as a map breaks. `UX-1275` added `blocked_us` and `blocked_share` to those rows, additively: time alive, off CPU and with no child live, and its share of the binary's wall. **v6** (`UX-641`) changed `parallelism.levels` from an array of level *numbers* — always `[0 … n-1]`, the row number under `width_at_level`'s description — to one row per level naming its width and its members, taken from `_compute_level_decomposition` on the **gating** graph; a consumer indexing it as integers breaks. **v5** (`UX-535`) removed `graph_summary.total_elements`, `graph_summary.critical_path_length` and `graph_summary.max_parallelism` — three facts assigned from the same `StructuralMetrics` object `graph_metrics` publishes, so the document carried one number under two spellings in two sections; they are read from `graph_metrics.num_elements`, `graph_metrics.critical_path_length` and `graph_metrics.max_parallelism`. **v4** (`UX-344`) removed the two namespaces — `signals` and `structural` were maps of named tables that held no value of their own, so each table is a top-level key now, `metrics` and `summary` renamed to `graph_metrics` and `graph_summary` and the six element-keyed maps grouped under `elements`; `provenance` is published once per claim at the top level rather than written into every finding, the headline and each top action; and `findings[].evidence.blast_radius` is gone by `UX-288`'s rule, being a slice of a population published in full beside it. Measured on the two fixtures: leaves deeper than three fell from 57% to 40% and from 67% to 53%, and the golden report's deepest path from six levels to five. **v3** (`UX-341`) renamed every key that carried a retired unit — `measured_us`, `peak_rss_bytes`, `useful_share`, `occupancy_share` and the rest — so the payload measures time in µs, memory in bytes and a bounded fraction in 0..1, one spelling each. **v2** (`UX-288`) had removed three fields that republished element membership already published beside them — `signals.critical_path`, `signals.leaf_analysis.leaves`, and `structural.deferrability`'s two uid lists (their names at the time). `UX-345` removed one more on the same rule — `signals.critical_path_length`, which held `floors.t_infinity_observed`'s microseconds under a `count` — and renamed `signals.wall_clock_share` to `wall_clock_share_us`. Two keys a consumer of the ranking reads: `omitted_structural_opportunities`, the structural kinds the what-to-fix ranking filters out (`UX-34`), and each sequence step's `cumulative_saving_us`, the savings so far in fix order - a sequence, not a sum | `bga analyze --schema` |
| `compare/v2` | two runs, their signed deltas, the verdict and its noise band, the per-element culprits, the candidate's diagnosis chain, `verdict_provenance` (`UX-610`) - the chain behind the *verdict* rather than behind the candidate run, `null` on a refusal - `build_class_comparison` (`UX-898`, `UX-903`): whether the two runs declared the same build type and variant, `{"status": "absent"}` where neither declared one, and `baseline_band_sources` (`UX-899`): which runs the band was computed from, `{"run", "manifest_hash"}` each and empty when no baseline set was supplied, and `baseline_band_origin` / `baseline_band_skipped_for_host` (`UX-1298`): the store or `--bundles` tree `--band-from-class` read, `{"kind", "path"}`, and the members it skipped for host, `{"count", "fields"}`, both `null` without the flag, as is `baseline_band_passed_over` (`UX-4000`): the earlier runs that failed, were cut short, built nothing or were of another kind, `{"count", "by_reason"}`, and `low_confidence_reasons` (`UX-1403`): which of `baseline_confidence`, `candidate_confidence`, `cross_host`, `build_class` made `low_confidence` true, and `edge_diff` (`UX-1400`): the declared edges removed, added and retyped with `baseline_edge_count` / `candidate_edge_count`, `null` without both graphs, beside `element_deltas.median_ratio` over `median_ratio_n` elements and each row's `residual_us` beyond it, and `element_history` (`UX-4143`): the build judged by each element's own earlier CPU times, or by the clock where a capture has none (`UX-4221`), absent without `--elements-from-class` | `bga compare --schema` |
| `blast/v2` | what rebuilds if one repository, path or element changes | `bga blast --schema` |
| `churn/v1` | how often each element's key changes (`UX-1800`): the window, what was and was not replayed, one row per element and one per re-keying commit, what they cost by cause (`UX-1801`), the ties a cut would spare builds by (`UX-1806`: `bga/coupling.py`), or with `--diff` one change set's re-keyed elements; every include or condition not read is named | `bga churn --format json` |
| `moves/v1` | the changes to a project's graph, ranked (`UX-1815`): each with its evidence and its gain alone and after the ones above it, what was not read, and the unmeasured ceiling of an early cutoff | `bga moves --format json` |
| `interface-churn/v1` | how often an upstream's interface files change (`UX-1804`): commits and releases touching them, with and without the version stamps, one row per file | `bga interface-churn --format json` |
| `release-trend/v1` | what each release costs to build (`UX-4008`): per machine and kind of build, one row per release and one per pair of neighbours, the moved elements and the rest adding up to the difference | `bga release-trend --format json` |
| `correlate/v2` | the two planes joined on element uid, with the coverage of the join | `bga correlate --schema` |
| `store/v1` | what the run store holds: one row per snapshot, with the alias, the verdict and why a capture is not a measurement - and, per row, `queue_wait_us`, the gap between the instant a build was requested and the instant it started, with `queue_wait_absent_reason` naming why where that is `null` rather than zero (`UX-594`) | `bga snapshot --list --format json` |
| `store-aggregate/v1` | that store as a distribution: min/median/p95/max/MAD per host class, and the refusal when a mix cannot be blended | `bga snapshot --aggregate --format json` |
| `capacity-model/v1` | that same store as a queue (`UX-613`): what a builder count and a declared arrival rate would do to utilization, the wait before a build starts and the number waiting, per host class. A model over the fact base rather than a block inside it - the arrival rate is the operator's, not measured, and every figure carries the assumption ids its own arithmetic used | `bga snapshot --capacity N,RATE --format json` |
| `whatif/v1` | what the build would drop to for a chosen set of fixes - one projection, never a sum | `bga whatif --format json` |
| `junction-cost/v1` | N variant builds against one junctioned invocation (`UX-904`): the elements shared by cache key, the pipeline paid N times against once, the union floor and a lower bound on one invocation - a projection whose figures cite their assumptions, junction staging among them, unmeasured | `bga variant-cost --format json` |
| `cutoff/v1` | two builds of one project (`UX-1807`): per re-keyed element whether its output moved, what re-keyed it, whether an ideal early cutoff would have skipped it, and the build time saved, each skipped element counted once | `bga cutoff --format json` |
| `sweep/v1` | what more capacity would buy: one makespan per capacity tried, the knee past which it buys little, and where the replay model contradicted itself (`UX-339`) | `bga sweep --format json` |
| `refusal/v1` | why a command asked for JSON printed no document of its own (`UX-3703`): `refused`, a code to branch on, `reason`, what stderr says, and `exit_code` | `bga refusal --schema` |
| `tail/v1` | what bga itself cost after the build (`UX-1078`): one row per phase with its wall, peak RSS and `stage` (`before` or `after` the build; only `after` rows sum into the tail) and, on the `Plane 2 report` row, its named `parts` (`UX-1438`), and the build's own wall; rewritten after every phase, `complete: false` when interrupted. No total is stored - `store/v1` rows carry the sum as `bga_tail_us` beside `build_wall_us` | at `tail.json` beside a snapshot |
| `host/v2` | the machine a capture was taken on; written into every run context and read by the cross-host refusal | inside `run-context.json` |
| `sources/v1` | every element's source resources and how each is keyed - the on-disk shape `bga blast` reads | inside `sources.json` |
| `plane2/v4` | Plane 2's report about one build: **run-level measurements, with the per-element reductions among them** - 21 of its 24 top-level blocks answer for the whole run and 3 are keyed by element uid, which is the ratio `bga correlate`'s join and every "what did this build cost" question read from opposite ends of (`UX-386`). `UX-297` retired the per-process record list, which is a statement about what was removed rather than about the shape of what is left | at `plane2.json` beside a run |
| `capture-layout/v1` | the capture directory itself (`UX-381`): every path `.bga/` holds, what writes it, what reads it, whether it is required, conditional or derived, and what an absence means. Specification 32.6, declared as `run_store.CAPTURE_LAYOUT` beside the constants it names | the directory a capture writes |
| `host-samples/v1` | the host's memory, swap, CPU, network and disks while the build ran, one JSON object per line (`UX-378`) - the series that says whether a slow build was an OOM. Written by `tools/bst_native_build_tracer.py`, which `bga.contracts`' package walk cannot see, so `run_store.OWNED` names it (`UX-381`) | at `host-samples.jsonl` beside a run |
| `bundle-manifest/v1` | what is inside a run bundle (`UX-520`): each member's snapshot-relative path, its presence word and its contract version, plus the `bga` that packed it and anything `--no-plane2` left out. Derived from `capture-layout/v1` rather than restated, and the reason the receiving side can refuse a bundle from a newer `bga` instead of half-reading it | inside `bundle.json` in a `bga bundle --export` archive |
| `plane2/v3` | the same report with the raw jobserver ledger embedded - the shape a capture before `UX-1524` wrote: a list as long as the night's ledger, which three reductions now replace. Read, never written | as above, in an older store |
| `plane2/v2` | the same report with the element names of every redundancy finding embedded - the shape a capture before `UX-384` wrote. With the row cap in place that list was the one term still `O(elements)`: 78% of the section at 40 elements and 99% at 1,200. Read, never written | as above, in an older store |
| `plane2/v1` | the same reductions plus every per-process record - the shape a capture before `UX-297` wrote. Read, never written | as above, in an older store |
| `analyze/v6` | what `analyze` wrote before `UX-1247` made `by_binary` ranked rows of CPU, wall, calls and elements - it published a map of binary to calls. Read, never written | in an older store |
| `analyze/v5` | what `analyze` wrote before `UX-641` gave `parallelism.levels` its members - it published `[0 … n-1]`, the row number, under the description belonging to `width_at_level`. Read, never written | in an older store |
| `analyze/v4` | what `analyze` wrote before `UX-535` removed the three graph facts `graph_summary` republished from `graph_metrics`. Read, never written | in an older store |
| `analyze/v3` | what `analyze` wrote before `UX-344` lifted the `signals` and `structural` namespaces and published `provenance` once. Read, never written | in an older store |
| `analyze/v2` | what `analyze` wrote before `UX-341` unified the units - `measured_seconds`, `peak_rss_kb`, `useful_pct`, `occupancy_ratio`. Read, never written | in an older store |
| `compare/v1` | the same, for a comparison. Read, never written | in an older store |
| `blast/v1` | the same, for a blast answer. Read, never written | in an older store |
| `correlate/v1` | the same, for the two-plane join. Read, never written | in an older store |
| `host/v1` | the host manifest with `memory_mb` where `host/v2` has `memory_bytes`. Read - and normalised on the way in, so an old baseline still compares - never written | inside an older `run-context.json` |

**Every artifact says what wrote it** (`UX-249`): a `producer` block —
tool, version, and the contract set the writing build had — rides in
every run directory and every published `analyze/v7` document, because
`bga` reads its own past output as input and until round 30 nothing in
those artifacts said which build produced them. The version there is
*provenance*; compatibility is decided per contract, which is why
`bga compare` refuses on **contract movement** and not on a version gap
(`UX-250`). Which contract states shipped together is
[`CHANGELOG.md`](../../CHANGELOG.md) (`UX-251`).

**The versioning rule**: a rename, a removal, or a key entering
`required` under a live id bumps the version (`UX-629` - the last stops
a document a consumer already wrote from validating). A *permitted*
addition does not and `additionalProperties` is true everywhere, so a
key the emitter always writes lands permitted, named in the schema's
`bga:always_written` and guaranteed against the real payload.

Seven rows are written but not printable — on-disk shapes a run
directory carries rather than documents a subcommand emits. `--schema`
does not know them, and `bga.contracts.unprintable()` says so.
The last twelve go one further: they are read and never written, which
`bga.contracts.superseded()` names, because a store full of captures
taken before `UX-297`, `UX-341`, `UX-344`, `UX-384`, `UX-535`,
`UX-641` and `UX-1247` still has to analyze.

A guard (`tests/unit/test_the_documents_keep_up_with_the_contracts.py`)
asserts this table and the spec's Part 32.5 name every contract in
`bga.contracts.ids()`, and no contract that does not exist. That
inventory is derived from the package rather than kept as a list —
`UX-248` found `sources/v1` written to every run directory and present
in no registry, no guard and no document, because the previous version
unioned the registry with a single hard-coded id. A new payload without documentation
reddens it - which is the only mechanism this repository has found that
keeps two hand-maintained copies of one fact together.

**How far down that goes is to the key**, for keys added from now on
and not retroactively, and it stops at the contracts this tool reads -
specification 32.5 states the population and `UX-628` measured it.

## The contracts it reads

The other half of the surface (`UX-540`): the input shapes `bga` reads
and stamps nothing with. Something else wrote them, `bga analyze`
refuses without all three, and until `UX-540` they were in no registry
at all - so no consumer could ask which input versions a release
accepts.

| schema | what it is | read by |
|---|---|---|
| `run-context/v9` | what the run was: identity, the `host/v2` manifest, scheduler configuration, the resolved `native_max_jobs`, and `requested_at_us` with `requested_at_source` (`UX-612`) - when the build was asked for and which clock said so, both `null` where nothing did | `bga.ingest.load_run_context` |
| `graph/v9` | the declared element graph, from `bst show` | `bga.ingest.load_graph` |
| `trace/v9` | the scheduler's own spans and phases - Plane 1 | `bga.ingest.load_trace` |

`bga.ingest.READS` declares them and `bga.contracts.reads()` walks it,
beside `ids()` for what the tool emits and `superseded()` for what it
still opens. Three accessors because *emits*, *accepts* and *no longer
writes* are three different answers. `analysis/v9` (spec 32.4) is not
one of these: it is the analyzer's in-memory result shape, on no
artifact.

## Navigating the rest of the docs

- **`docs/spec/specification.md`** — original design intent, full formal Part-by-Part text (invariants, data contracts, terminology). Still authoritative for anything not listed as an extension above.
- **`docs/backlog/scenarios/README.md`** + `UX-*.md` — active backlog, full real-evidence trail for every extension above (why it was filed, what was tried, real command output).
- **`docs/backlog/tasks/`** + `docs/backlog/progress-tracker.md` — **closed** historical spec-compliance backlog (P0-P4). Read only for archaeology.
- **`docs/spec/ingestion-pipeline.md`** — real data flow from a `bst` invocation to `bga`-ingestible input.
- **`docs/guides/real-project.md`** — the end-to-end user-facing walkthrough on a real project: capture → read → go inside → join → act → gate, with real output at every step and an explicit list of what the tool refuses to say.
- **`docs/audits/case-study-06-macro-micro.md`** — the harder companion: a real macro-then-micro cycle on `examples/06-macro-micro-optimization`, written up as the case where the tool does *not* guide you, with every command and output pasted.
- **`docs/design/directions.md`** — where the tool should go next: each direction's decision, with its argument in [`directions-arguments.md`](../audits/directions-arguments.md) (`UX-3340`). Reading order: `architecture.md` (what it is) → `real-project.md` (what that felt like) → `directions.md` (what to do about it).
- **`docs/contributing/fixing-guide.md`** — mandatory session-start discipline (verification rules) for either backlog.
- **`docs/guides/jobserver.md`** — when `--jobserver auto` pays: the measured extremes, its cost, and the builder count to pair it with.
- **`docs/design/jobserver-protocol.md`** — the pool's contract (`UX-1518`): its actors, every ledger row kind and its fields, the auth styles, the conservation invariant and what `unknown` means.
- **`docs/guides/cli.md`** — CLI reference/usage examples.

## Verification Log

This log is **append-only below its newest entry**. Each entry is a
dated record of what was re-grounded and against what, so the contract
ids inside it stay as they were written — an id that was live that day
and is superseded now is what the record says, and sweeping it forward
with the tables above destroys the one thing the entry is for
(`UX-653`). The newest entry is the exception: every round that
re-grounds the document rewrites it.

Updated 2027-01-01 (after `UX-4673`, review 79), covering one sentence
of the chapter paragraph and this entry: the side list is one button a
chapter and the header's search finds the sections (`UX-4654`). No contract id moves.
`bga/viewer/` holds **35 modules** (`git ls-files -- 'bga/viewer/*.js' | wc -l`). The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **67 top-level properties**) and `bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-31 (after `UX-4665`), covering two counts in the chapter
paragraph and this entry: how builds changed over time is a page of its
own, so the document has six chapters, and twelve of its sections are
built by the page; one recipe has a page of its own beside them. `bga/viewer/` holds **35 modules**
(`git ls-files -- 'bga/viewer/*.js' | wc -l`). The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **67 top-level properties**) and `bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-31 (after `UX-4651`), covering the module table and this
entry: `rows.js` holds the shapes the parts are drawn in and `cells.js`
what stood in `structured.js` about one column, so `bga/viewer/` holds
**33 modules** (`git ls-files -- 'bga/viewer/*.js' | wc -l`). No contract id
moves. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **67 top-level properties**) and
`bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-31 (after `UX-4650`), covering the module table, one
count in the chapter paragraph and this entry: each part of the page is
a module of its own, `decision.js` is gone, and `bga/viewer/` holds
**31 modules** (`git ls-files -- 'bga/viewer/*.js' | wc -l`). Fourteen
sections are built by the page: the investigation context was in a
module the count did not read. No contract id moves. The figures are
re-grounded in `bga analyze --schema` (`analyze/v7`: **67 top-level properties**)
and `bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-31 (after `UX-4635`), covering one count in the chapter
paragraph and this entry: the document has seven chapters, one fewer,
since which run it is stands with what it can be believed on
(`UX-4635`). No contract id moves. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **67 top-level properties**) and
`bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-31 (after `UX-4628`), covering one count in the chapter
table and this entry: the page builds thirteen of its sections itself,
one more, because the box that says what one element rebuilds is a
section of its own (`UX-4628`). No contract id moves. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **67 top-level properties**) and
`bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-30 (after `UX-4485`), covering one change to this
document, this entry. `analyze/v7` gains the optional
`build_over_time`, which the viewer draws (`UX-4481`, `UX-4482`); no id
moves. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **67 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-30 (after `UX-4381`), covering one change to this
document, this entry. `element_history` in `compare/v2` gains the
`programs` of a named element and the `queue_us` of one that the clock
names (`UX-4301`); no id moves. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-30 (after `UX-4340`), covering two changes to this
document, the second this entry itself. The row of `bga compare` names
`--elements-from-class` and `bga/by_element.py`, which judge a review
(`UX-4143`, `UX-4221`). The release moves no component and no contract.
The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-29 (after `UX-4221`), covering two changes to this
document, the second this entry itself. The `compare/v2` row says that
`element_history` is judged by CPU time where the captures have it; its
new keys move no id. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-29 (after `UX-4200`), covering two changes to this
document, the second this entry itself. The branches that added
`bga pilot-results` and `element_history` met; the tables hold both.
`UX-4200` is a filing and changes no component. The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-29 (after `UX-4143`), covering two changes to this
document, the second this entry itself. The `compare/v2` row names
`element_history`, which `bga compare --elements-from-class` writes from
`bga/by_element.py`; the id does not move. The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-29 (after `UX-4240`), covering two changes to this
document, the second this entry itself. The command table gains a row for
`bga pilot-results` (`bga/pilot_results.py`), which prints text and has no
contract. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-29 (after `UX-4163`), covering two changes to this
document, the second this entry itself. The `host-samples/v1` row said
memory and swap; the samples hold CPU, network and disks too (`UX-675`,
`UX-3744`). The release moves no
component and no contract. The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-27 (after `UX-4040`), covering two changes to this
document, the second this entry itself. The branches that added
`bga release-trend` and `baseline_band_passed_over` met; the tables hold
both. `UX-4040` is a filing and changes no component. The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**35 emitted ids**.

Updated 2026-12-27 (after `UX-4008`), covering two changes to this
document, the second this entry itself. The command table and the contract
table each gain a row for `bga release-trend` (`release-trend/v1`:
`bga/release_trend.py`). The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **35 emitted ids**.

Updated 2026-12-27 (after `UX-4020`), covering two changes to this
document, the second this entry itself. The `compare/v2` row names
`baseline_band_passed_over`, the earlier runs that a class band went past
and why — permitted and always written, so the id does not move
(`UX-4000`). The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**34 emitted ids**.

Updated 2026-12-25 (after `UX-3709`), covering two changes to this
document, the second this entry itself. The two branches that added
`bga reuse` and `refusal/v1` met; the table and the list hold both. No
contract moved. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**34 emitted ids**.

Updated 2026-12-25 (after `UX-3703`), covering two changes to this
document, the second this entry itself. The contract table gains `refusal/v1`,
what a command asked for JSON prints when it cannot answer. The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**34 emitted ids**.

Updated 2026-12-25 (after `UX-3620`), covering two changes to this
document, the second this entry itself. The list of `tools/` programs
gains `bga reuse`. No contract moved. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **33 emitted ids**.

Updated 2026-12-25 (after `UX-2193`), covering two changes to this
document, the second this entry itself. The `bga blast` row says it exits 2
on a name it cannot find, and 0 on any answer. No contract moved. The
figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**33 emitted ids**.

Updated 2026-12-24 (after `UX-3423`), covering three changes to this
document from two lanes, and this entry itself. The `bga blast` row says an
element name is priced as the elements whose cache key it moves (`UX-3414`);
the command and contract tables name `bga moves` and `bga interface-churn`
(`UX-1815`, `UX-1804`). No contract moved since. The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**33 emitted ids**.

Updated 2026-12-24 (after `UX-3414`), covering two changes to this
document, the second this entry itself. The `bga blast` row says an element
name is priced as the elements whose cache key it moves (`UX-3414`), not its
downstream closure. No contract moved. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **33 emitted ids**.

Updated 2026-12-24 (after `UX-1815`), covering two changes to this
document, the second this entry itself. The command table and the contract
table each gain two rows: `bga moves` (`moves/v1`: `bga/moves.py`,
`bga/move_replay.py`) and `bga interface-churn` (`interface-churn/v1`:
`bga/interface_churn.py`, `UX-1804`). The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **33 emitted ids**.

Updated 2026-12-24 (after `UX-3273`), covering two changes to this
document, the second this entry itself. The `bga capture` row names
`tools/native_trace/recc_statsd.py`, split out of `recc_cost.py`, and
`tools/native_trace/recc_worth.py`, which prices recc's cache (`UX-3272`);
the Plane 2 report gains a `recc_server` key and no contract moved.
The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**31 emitted ids**.

Updated 2026-12-24 (after `UX-1803`), covering two changes to this
document, the second this entry itself. The `bga whatif` row names
`--split` (`bga/split_whatif.py`). No contract moved. The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**31 emitted ids**.

Updated 2026-12-24 (after `UX-3294`), covering two changes to this
document, the second this entry itself. The `churn/v1` row names the ties
a cut would spare builds by (`UX-1806`, `bga/coupling.py`). No contract
moved. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**31 emitted ids**.

Updated 2026-12-24 (after `UX-3332`), covering two changes to this
document, the second this entry itself. Two sentences sent a reader to
`directions.md` for an argument; they now name the page that holds it,
`directions-arguments.md`. No contract moved. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **31 emitted ids**.

Updated 2026-12-24 (after `UX-3340`), covering two changes to this
document from two lanes, and this entry itself. The links to Directions 12
and 13 follow their new headings in `directions.md` (`UX-3340`); the
`bga capture` row names `tools/native_trace/slot_memory.py` (`UX-3041`).
No contract moved. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**31 emitted ids**.

Updated 2026-12-23 (after `UX-3041`), covering two changes to this
document, the second this entry itself. The `bga capture` row names
`tools/native_trace/slot_memory.py`, the fold that keeps how many jobs
ran at each memory size (`UX-3041`); the Plane 2 report's `peak_memory` gains `job_sizes`
and no contract moved. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**31 emitted ids**.

Updated 2026-12-23 (after `UX-3067`), covering two changes to this
document from two lanes, and this entry itself. The `bga whatif` row
says slots where it said builder slots (`UX-2822`); the `bga capture` row
names `tools/native_trace/bazel_clients.py`, the fold that counts per
element the bazel clients that build (`UX-3063`). No contract moved. The
figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**31 emitted ids**.

Updated 2026-12-23 (after `UX-3063`), covering two changes to this
document, the second this entry itself. The `bga capture` row names
`tools/native_trace/bazel_clients.py`, the fold that counts per element the
bazel clients that build, those no spine saw and those with no `--jobs`;
the Plane 2 report gains a `bazel` key and no contract moved. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **31 emitted ids**.

Updated 2026-12-23 (after `UX-2822`), covering two changes to this
document, the second this entry itself. The `bga whatif` row says slots
where it said builder slots: a download slot can set the wall too, and
the replay prices every recorded resource (`bga/slot_saving.py`,
`UX-2841`). No contract moved. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **31 emitted ids**.

Updated 2026-12-23 (after `UX-2841`), covering two changes to this
document, the second this entry itself. The `bga whatif` row says that
where builder slots set the wall the selection is replayed at the run's
own builders and printed first (`UX-2841`: `bga/slot_saving.py`,
`bga/edge_whatif.py`); `whatif/v1` gains `projected.at_builders` and no
contract moved. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**31 emitted ids**.

Updated 2026-12-22 (after `UX-2651`), covering three changes to this
document, the third this entry itself. The command table and the
contract table each gain a `bga churn` row (`UX-1800`, `UX-1801`; `churn/v1`: `bga/churn.py`,
`bga/project_graph.py`, `bga/rebuild_cost.py`, `--run`) and a `bga cutoff`
row (`UX-1807`; `cutoff/v1`: which rebuilds came out identical under a new key, read
from `run-context.json`'s `artifact_outputs` block). The figures are
re-grounded in `bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **31 emitted ids**.

Updated 2026-12-07 (after `UX-1990`), covering three changes to this
document, the third this entry itself. The first landed with `UX-1930`
(4e4df9d11), the second with `UX-1808` (1f48430d7) on its own lane. The
`bga doctor` row and its `tools/bga_doctor.py` line name `--jobserver`, which
reads the project's command text through one `bst show` and the host
(`tools/jobserver_preflight.py`, `UX-1930`); the `bga capture` row names
`tools/native_trace/recc_cost.py`, the fold that reads what recc did per
element from its process tree and its statsd file (`UX-1808`); the Plane 2
report gains a `recc` key and no contract moved. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **29 emitted ids**.

Updated 2026-12-06 (after `UX-1808`), covering two changes to this
document, the second this entry itself. The `bga capture` row names
`tools/native_trace/recc_cost.py`, the fold that reads what recc did per
element from its process tree and its statsd file (`UX-1808`); the Plane 2
report gains a `recc` key and no contract moved. The figures are
re-grounded in `bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **29 emitted ids**.

Updated 2026-12-06 (after `UX-1854`), covering two changes to this
document, the second this entry itself. The `bga capture` row names
`tools/jobserver/client/jsgate.c`, the preload that feeds a pool a make mints
from the one it inherited, built and not yet loaded (`UX-1854`); no contract
moved. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**29 emitted ids**.

Updated 2026-12-05 (after `UX-1751`), covering three changes to this
document, the third this entry itself. The `bga capture` row names
`tools/native_trace/source_subtree.py`, each element's compiler-proper CPU
by source directory (`UX-1573`), and links
`docs/design/areas/tools-native_trace.md`'s new tail chapter, which
`tests/unit/test_the_tail_chapter_names_every_phase.py` reads against
`bga/disclosure.py`'s `tail_phase`, `tail_stage` and `tail_part` (`UX-1442`); no
contract moved. The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**29 emitted ids**.

Updated 2026-11-28 (after `UX-1403`), covering four
changes to this document, the fourth this entry itself. The `compare/v2`
row names `edge_diff`, the declared edges removed, added and retyped, and
`element_deltas.median_ratio` with each row's `residual_us` (`UX-1400`).
The `bga whatif` row splits a dropped edge's saving into work removed and
work moved, the moved part bounded by spare physical cores; `whatif/v1`'s
`edges.projected` gains `removed_us`, `moved_us` and `moved_bound_us`
(`UX-1398`). The row names `low_confidence_reasons`, which of `baseline_confidence`, `candidate_confidence`,
`cross_host`, `build_class` made `low_confidence` true (`UX-1403`). All are additions, so no id moves. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **28 emitted ids**.

Updated 2026-11-02 (after `UX-1373`), covering two changes to this
document, the second this entry itself. The `bga capture` row names
`tools/native_trace/prebuilt.py`, the sixth member of Plane 2's
mechanism; no contract moved. The figures are re-grounded in
`bga analyze --schema` (`analyze/v7`: **66 top-level properties**) and
`bga.contracts.ids()`: **28 emitted ids**.

Updated 2026-10-30 (after `UX-1357`), covering two changes to this
document, the second this entry itself. The `bga whatif` row names
`--drop-edge PRED SUCC`, one replay without that edge that prunes what
only it pulled into the target's closure; `whatif/v1` gains the
optional `edges` — an addition, so the id does not move (`UX-1357`).
The figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**28 emitted ids**.

Updated 2026-10-03 (after `UX-1327`), covering two changes to this
document, the second this entry itself. The command table
names `bga variant-cost` and, on its own row, its old name
`bga junction-cost`, kept as an alias; the `junction-cost/v1` row's
emitter reads `bga variant-cost --format json`. `analyze/v7` gains the
optional `by_junction`, the run rolled up by junction prefix — an
addition, so the id does not move (`UX-1327`). The figures are
re-grounded in `bga analyze --schema`
(`analyze/v7`: **66 top-level properties**) and `bga.contracts.ids()`:
**28 emitted ids**.

Updated 2026-10-03 (after `UX-1298`), covering five changes to this
document in round 167, the fifth this entry itself. The `compare/v2`
row names `baseline_band_origin` and `baseline_band_skipped_for_host`,
the store or `--bundles` tree a class band was read from and the
members it skipped for host — permitted and always written, so the id
does not move (`UX-1298`). The status table of Done rows becomes a link to
the backlog index (`UX-1293`); the `analyze/v7` row names
`omitted_structural_opportunities` and `cumulative_saving_us`, which
only that table carried; the retired walkthrough's link points at
`guides/real-project.md` (`UX-1292`). No contract moved. The figures
are re-grounded in `bga analyze --schema`
(`analyze/v7`: **65 top-level properties**) and `bga.contracts.ids()`:
**28 emitted ids**.

Updated 2026-10-02 (after `UX-1278`), covering three changes to this
document in rounds 163 and 165. The contract registry's headline id moves to
`analyze/v7`, and `analyze/v6` joins the rows read and never written:
`by_binary` is ranked rows of CPU, wall, calls and elements
(`UX-1247`); `analyze/v7` also gains `agent_sizing` (`UX-1254`) and
the `by_binary` rows gain `blocked_us` and `blocked_share` (`UX-1275`). The
figures are re-grounded in `bga analyze --schema`
(`analyze/v7`: **65 top-level properties**) and in `python3 -m pytest
$(grep -ln "architecture.md" tests/unit/*.py) -q`, run at this commit:
**28 emitted ids**.

Updated 2026-10-01 (after `UX-1218`), covering no change to this
document in round 159. `analyze/v6` gains `task_durations_us`, the
task table's Duration column (`UX-1194`); no contract moved. The
figures are re-grounded in `bga analyze --schema`
(`analyze/v6`: **64 top-level properties**) and in `python3 -m pytest
$(grep -ln "architecture.md" tests/unit/*.py) -q`, run at this commit:
**27 emitted ids**.

Updated 2026-09-29 (after `UX-1133`), covering two changes to this
document in round 152. The command table and the contract registry gain
`bga junction-cost` and `junction-cost/v1` (`UX-904`); the unprintable
count reads seven, what `bga --schema` prints (`UX-1131`). The figures
are re-grounded in `bga analyze --schema`
(`analyze/v6`: **63 top-level properties**) and in `python3 -m pytest
$(grep -ln "architecture.md" tests/unit/*.py) -q`, run at this commit:
**27 emitted ids**.

Updated 2026-09-29 (after `UX-1123`), covering one change to this
document in round 151. The closed index moves from one `closed.md` to
128-row chunks under `closed/`, read through `closed_rows()`
(`UX-1120`); no contract moved. The figures are re-grounded in `bga
analyze --schema` (`analyze/v6`: **63 top-level properties**) and in
`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`,
run at this commit: **26 emitted ids**.

Updated 2026-09-28 (after `UX-1103`), covering one change to this
document that landed beside round 150's, re-grounded at the merge of
#298 into round 150. The `bga bundle` row gains `--resolve
--key-fingerprint FP` (`UX-1064`), which the `UX-1101` entry's anchor
does not carry; no contract moved. The figures are re-grounded in `bga
analyze --schema` (`analyze/v6`: **63 top-level properties**) and in
`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`,
run at this commit: **26 emitted ids**.

Updated 2026-09-28 (after `UX-1101`), covering one change to this
document and one beside it, re-grounded at round 150's merge of both.
The contract table gains the `tail/v1` row (`UX-1078`), and
`analyze/v6` gains `fingerprint`, an addition, which `bga compare`
matches a published `analyze.json` on before reusing it (`UX-1073`,
`bga/fingerprint.py`). The figures are re-grounded in `bga analyze
--schema` (`analyze/v6`: **63 top-level properties**) and in
`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`,
run at this commit: **26 emitted ids**.

Updated 2026-09-20 (after `UX-898`), covering one change to this
document — the `compare/v2` row in the contract table now names
`build_class_comparison` (`UX-898`, `UX-903`): whether the two runs
declared the same build type and variant, `{"status": "absent"}` where
neither declared one, and in `compare/v2`'s `bga:always_written`
rather than `required` because required under a live id breaks every
document written before it. The row is re-grounded in `bga compare
--schema | jq '."bga:always_written"'` (`["verdict_provenance",
"build_class_comparison", "baseline_band_sources"]`), in `bga/buildclass.py`, which owns the
vocabulary and declares no contract id of its own — the class is two
declared fields inside `run-context/v9`, a permitted addition — and in
`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`,
run at this commit: 438 passed with this guard the only red before
this entry. The two contract tables above are unchanged: **25 emitted
ids**, and `analyze/v6` at **62 top-level properties**.
Updated 2026-09-20 (after `UX-891`), covering one change to this
document — the `floors/` row in the module map now names `LB_cpu`
beside the four certified floors it already listed. `UX-891` publishes
it from `bga/floors/cpu.py`, the fifth module in that package, as
`total_cpu_us // governing_cores`: every other floor divides by builder
slots, so a build that is core-bound inside one slot was outside all of
them. It is published *beside* `lb` and enters no certified term, which
is the whole of the row's argument and what
`tests/unit/test_the_cpu_floor_divides_by_cores.py` holds.

The line is re-grounded in `ls bga/floors` (`__init__.py`,
`capacity.py`, `cold.py`, `cpu.py`, `observed.py`, `serialization.py`),
in `bga analyze --schema` (`analyze/v6`: **62 top-level properties**),
and in `python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py)
-q`, which ran 438 passed with this guard the only red before this
entry.

The contract tables above are unchanged: **25 emitted ids**, and
`bga/viewer/` still **22 modules** (`ls bga/viewer/*.js | wc -l`). The
62 is the point rather than an aside — round 132 added five keys
(`lb_cpu_us`, `lb_cpu_coverage`, `lb_cpu_governing_cores`,
`lb_cpu_cores_source`, `lb_cpu_binds`) and the figure did not move,
because they live under `floors`, which is one of those 62. `UX-909`
is filed against the documentation guard that could not see them for
the same reason.

Updated 2026-09-14 (after `UX-847`), covering two changes to this
document — UX-847's `jobserver` block under `analyze/v6` (the ledger's
two shares and the per-element table, computed in `bga/correlate.py`
and wired in `bga/report/json.py`), and the `bga capture` line under "Real package structure" now
names `tools/native_trace/wrappers/` (UX-846's token-holding wrapper
scripts for the linkers and ninja that read no jobserver pipe), the
fifth member of `tools/native_trace/`; the member-count guard
collapses the directory to one entry so a sixth wrapped tool needs
no edit here. The line is re-grounded in `ls tools/native_trace`
(`__init__.py`, `bwrap_shim.py`, `hook.c`, `spine.c`, `trackevent.py`,
`wrappers/`), in `bga analyze --schema` (`analyze/v6`: **62 top-level properties**),
and in `python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py)
-q`, run at this commit.

Updated 2026-09-13 (after `UX-837`), covering one change to this
document — the `viewstate.js` row in "Which file owns what" now names
the copy-format preference (`UX-280`'s `COPY_FORMAT_KEY`,
`COPY_FORMAT_MIRROR`, `readCopyFormat`, `writeCopyFormat`; 31 lines),
which moved there from `structured.js` when `UX-829`'s sixth preset
put that module at 1,502 lines against `UX-337`'s 1,500 ceiling
(1,472 and 356 lines after; `wc -l`). The move is re-grounded in the
derived seam and the 21 test files naming `architecture.md`:
`python3 tools/dev_js_deps.py --crossings bga/viewer/structured.js`
showed the group needed nothing from the rest and the rest needed
its three names, `--order` stays acyclic with `viewstate.js` inlined
before `structured.js`, and `python3 -m pytest $(grep -ln
"architecture.md" tests/unit/*.py) -q` ran 434 passed with this guard
the only red before this entry. The two contract tables above are
unchanged: **25 emitted ids**, and `analyze/v6` at **62 top-level properties**
(`UX-847` added `jobserver` after this entry was written), and
`bga/viewer/` still **22 modules** (`ls bga/viewer/*.js | wc -l`).
The round published keys under existing sections (`serial_chains`,
`fan_in[].direct`, `price_cost_us`, `start_offset_us`,
`source_kind_map`) and moved none.

Updated 2026-09-12 (after `UX-816`), covering one change to this
document — the `bga` area's five chapters ("Joining the planes", "What
the 2026-08-16 audit round changed structurally", "What the
real-capture rounds (7–10) changed structurally", "Core invariants
still load-bearing (Plane 1)" and "Real extensions beyond the original
spec"; 17, 72, 20, 10 and 86 lines including each heading) moved into a
new hand-written `docs/design/areas/bga.md`, following `UX-815`'s
tools-area move. The move is re-grounded in the 21 test files naming
`architecture.md`: blanking each chapter's body in place and rerunning
all of them before writing the replacement found the fifth chapter's
history table read whole by `test_the_architecture_table_is_read_at_all`
and `test_the_table_status_matches_the_task_files`, so that chapter's
prose and table stay in architecture.md unchanged and the new page
carries only a pointer back to it; the other four chapters had no line
read by any guard and moved wholly, leaving a heading and a
one-paragraph pointer each. `python3 -m pytest $(grep -ln
"architecture.md" tests/unit/*.py) -q` stayed at 437 passed before and
after, and a diff of the removed prose against the new page's body was
empty. The two contract tables above are unchanged since the last
entry: **25 emitted ids, 10 of them superseded, and 3 read and never
written**, 9 printable and 16 not, `analyze/v6` at **61 top-level properties**,
and `bga/viewer/` still **22 modules** (`ls
bga/viewer/*.js | wc -l`). The item published no id and moved no key.

Updated 2026-09-12 (after `UX-815`), covering one change to this
document — "The ingestion path now measures itself" chapter's
mechanism prose moved into `docs/design/areas/tools.md` as its second
section, after `UX-810`'s Plane 3 chapter, leaving the heading and a
one-paragraph pointer in place. The move is re-grounded in the 21 test
files naming `architecture.md`: blanking the chapter body and
rerunning all of them before writing the replacement found no line
inside the chapter string-matched by any guard, so nothing besides the
heading stayed behind.
`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`
stayed at 437 passed before and after, and a diff of the removed prose
against the new section's body was empty. The two contract tables
above are unchanged since the last entry: **25 emitted ids, 10 of them
superseded, and 3 read and never written**, 9 printable and 16 not,
`analyze/v6` at **61 top-level properties**, and `bga/viewer/` still
**22 modules** (`ls bga/viewer/*.js | wc -l`). The item published no
id and moved no key.

Updated 2026-09-12 (after `UX-810`), covering one change to this
document — "Plane 3: BuildStream's own persisted logs" chapter's
mechanism prose moved into `docs/design/areas/tools.md` (the fourth
area, following `UX-807`'s third), leaving the heading and a
one-paragraph pointer in place. The move is re-grounded in the 21 test
files naming `architecture.md`: blanking the chapter body and
rerunning all of them before writing the replacement found no line
inside the chapter string-matched by any guard, so nothing besides the
heading stayed behind.
`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`
stayed at 437 passed before and after, and a diff of the removed prose
against the new page's body was empty. The two contract tables above
are unchanged since the last entry: **25 emitted ids, 10 of them
superseded, and 3 read and never written**, 9 printable and 16 not,
`analyze/v6` at **61 top-level properties**, and `bga/viewer/` still
**22 modules** (`ls bga/viewer/*.js | wc -l`). The item published no
id and moved no key.

Updated 2026-09-12 (after `UX-807`), covering one change to this
document — "What a projection is, and why it is a bound" chapter's
mechanism prose moved into `docs/design/areas/bga-replay.md` (the
third area, following `UX-806`'s second), leaving the heading, a
one-paragraph pointer, and the one guarded paragraph (the non-summing
arithmetic worked example) in place. The chapter is re-grounded in
`tests/unit/test_the_whatif_convention_is_one_claim.py`'s
`TestTheReasoningHasAHome`, which reads the chapter text itself for
"never a sum", "same chain", "different chains", "maximum", "1569.8"
and "2605.8" — all of which stayed, so no other line had to: every
test file naming `architecture.md` stayed at 437 passed before and
after (`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`),
and a diff of the removed prose against the new page's body was
empty. The two contract tables above are unchanged since the last
entry: **25 emitted ids, 10 of them superseded, and 3 read and never
written**, 9 printable and 16 not, `analyze/v6` at **61 top-level properties**,
and `bga/viewer/` still **22 modules**
(`ls bga/viewer/*.js | wc -l`). The item published no id and moved no
key.

Updated 2026-09-08 (after `UX-806`), covering one change to this
document — "Plane 2: intra-element native-build-system tracing"
chapter's mechanism prose moved into
`docs/design/areas/tools-native_trace.md` (the second area, following
`UX-689`'s first), leaving the heading and a one-paragraph pointer;
no bullet here was guarded, so none stayed. The chapter is
re-grounded in `tests/unit/test_docs_links_and_commands.py`'s
`test_the_architecture_lists_every_native_trace_member`, which reads
the whole document rather than the chapter and stayed satisfied by
the members already named at "Real package structure" above: every
test file naming `architecture.md` stayed at 437 passed before and
after (`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`),
and a diff of the removed prose against the new page's body was
empty. The two contract tables above are unchanged since the last
entry: **25 emitted ids, 10 of them superseded, and 3 read and never
written**, 9 printable and 16 not, `analyze/v6` at **61 top-level properties**,
and `bga/viewer/` still **22 modules**
(`ls bga/viewer/*.js | wc -l`). The item published no id and moved no
key.

Updated 2026-09-08 (after `UX-689`), covering one change to this
document — "The viewer axis" chapter's mechanism prose moved into
`docs/design/areas/bga-viewer.md` (track 1 of `UX-689`), leaving the
pointer and the two guarded bullets (chapter count, value rule) and
the module table in place. The chapter is re-grounded in
`tests/unit/test_a_reader_role_demotes.py`,
`test_the_value_rule_has_a_home.py` and
`test_the_viewer_modules_have_a_home.py`: every test file naming
`architecture.md` stayed at 435 passed before and after
(`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`),
and a sentence sweep of the moved chapter found 56 of 56 units in the
new page or the kept skeleton. The two contract tables above are
unchanged since the last entry: **25 emitted ids, 10 of them
superseded, and 3 read and never written**, 9 printable and 16 not,
`analyze/v6` at **61 top-level properties**, and `bga/viewer/` still
**22 modules** (`ls bga/viewer/*.js | wc -l`). The item published no
id and moved no key.

Updated 2026-09-08 (after `UX-777`), covering one change to this
document — "The document has chapters" bullet, which said nine of the
forty-eight page-built sections declare no reader while `_sites()`
(`tests/unit/test_a_reader_role_demotes.py`) counts fourteen: `UX-650`
(round 88) found thirteen, and this item's own grep missed a
fourteenth site, `views.js::renderBandUnavailable`, added since. The
figure is now stated from that guard rather than restated by hand,
re-grounded in the two contract tables above against `bga.contracts`
and `bga/schemas.py`: **25 emitted ids, 10 of them superseded, and 3
read and never written**, 9 printable and 16 not,
`analyze/v6` at **61 top-level properties**, and `bga/viewer/` still
**22 modules** (`ls bga/viewer/*.js | wc -l`). The item published no
id and moved no key.

Updated 2026-09-07 (after `UX-748`), covering one change to this
document — the schema figure in this very entry, which said sixty
top-level properties while the contract had carried sixty-one since
`UX-740` added `duration_resolution`. The prose was copied forward
between entries and no guard read it; `UX-748` gave it one that
derives the count from `bga/schemas.py`, which is why a figure four
entries old was found at all. The entry this replaces credited
`UX-738` and moved only the derived backlog counts. Note the trap
that entry named and this one fell into anyway: correcting a figure
*inside* the newest entry is itself a substantive touch, so the entry
has to be re-dated and re-anchored in the same commit, or the log goes
stale about itself the moment it lands. The document is re-grounded in
the two contract tables above against `bga.contracts` and
`bga/schemas.py`: **25 emitted ids, 10 of them superseded, and 3 read
and never written**, 9 printable and 16 not,
`analyze/v6` at **61 top-level properties**, and `bga/viewer/` still
**22 modules** (`ls bga/viewer/*.js | wc -l`). The item published no
id and moved no key.

Updated 2026-09-04 (after `UX-653`), covering one change to this
document — the paragraph above, which states the rule the log had been
kept to by hand and lost four times — re-grounded in the two contract
tables above against `bga.contracts` and `bga/schemas.py`: **25 emitted
ids, 10 of them superseded, and 3 read and never written**, 9 printable
and 16 not, `analyze/v6` still at **56 top-level properties** and
`bga/viewer/` still **22 modules** with the table naming all of them.
Every figure re-read at this commit and unchanged from the entry below;
this item published no id and moved no key.

Updated 2026-09-04 (after `UX-652`), covering no change to this
document's body — what moved is the currency record itself, which is
now read in commits rather than days — re-grounded in the two contract
tables above against `bga.contracts` and `bga/schemas.py`: **25 emitted
ids, 10 of them superseded, and 3 read and never written**, 9 printable
and 16 not. The headline id is `analyze/v6`, still at **56 top-level
properties**, and `bga/viewer/` is still **22 modules** with the table
naming all of them. Three of those figures had moved under the entry
below, which is the item: `UX-641` published `analyze/v6` and
superseded `analyze/v5` after `UX-629`'s commit — 24 → 25 emitted,
9 → 10 superseded, 15 → 16 unprintable — on the same day, so the date
comparison read a stale line as current.

Updated 2026-09-04 (after `UX-629`), covering one change to this
document — the inventory's **versioning rule** paragraph, which named
only rename and removal and now names a key entering `required` under
a live id as a bump too, with the *permitted-and-always-written* shape
that is the alternative to one — re-grounded in the two contract tables
above against `bga.contracts` and `bga/schemas.py`: **24 emitted ids, 9
of them superseded, and 3 read and never written**, 9 printable and 15
not. `analyze/v5` is still at **56 top-level properties** and
`bga/viewer/` still **22 modules**, the table naming all of them; this
item published no id and added no property. The figure that did move is
`compare/v2`'s required set, **15 back to 14** — `UX-610` took it 14 →
15 under an unmoved id, which stopped a `compare/v2` document written
before it from validating against `compare/v2`, measured as
`'verdict_provenance' is a required property` on a 14-key document.
`verdict_provenance` is declared and permitted now, named in the
schema's `bga:always_written`, so the id did not have to move to
`compare/v3`. `UX-0610`'s task file is annotated with both figures.

Updated 2026-09-04 (after `UX-628`), covering four changes to this
document — the `compare/v2`, `store/v1` and `run-context/v9` rows now
name the five keys that shipped in one window with no document outside
`docs/backlog/` naming any of them (`verdict_provenance`,
`queue_wait_us`, `queue_wait_absent_reason`, `requested_at_us`,
`requested_at_source`), and the inventory chapter now says how far
key-level coverage goes, with the full statement in
`docs/guides/cli.md` where a payload's reader looks — all four
re-grounded in the two contract tables above against `bga.contracts`
and `bga/schemas.py`: **24 emitted ids, 9 of them
superseded, and 3 read and never written**, 9 printable and 15 not, and
`analyze/v5` still at **56 top-level properties**. `bga/viewer/` is
still **22 modules** and the table still names all of them. Every
figure re-read at this commit and unchanged from the entry below;
`UX-628` published no id and moved no key, only the prose beside them.
Newly measured here, and the reason the chapter gained a sentence: the
printable contracts' consumer surface is **199 keys**, of which **84**
were named in no document outside `docs/backlog/` and `docs/audits/` —
so the guard's population is keys against a frozen register of those
84, less the four this commit named. The five keys are not one
contract's accident: `sweep/v1` and `whatif/v1` are the only two of the
nine whose every surface key was already named.

Updated 2026-09-04 (after `UX-622`), covering one change to this
document — the opening sentence now names the population its two
backlog counts are drawn from ("the … files this commit carries"),
which is the index plus untracked and non-ignored, the population
`tools/dev_close_task.py` writes them from and
`tests/unit/test_a_counted_figure_is_derived.py` checks them against —
— and the `capacity-model/v1` row `UX-613` added to the contract
table, re-grounded in the two contract tables above against
`bga.contracts` and `bga.schemas`: **24 emitted ids, 9 of them
superseded, and 3 read and never written**, 9 printable and 15 not,
and `analyze/v5` still at **56 top-level properties**. `bga/viewer/`
is still **22 modules** and the table still names all of them. The
emitted count moved, for the first time in four rounds: `UX-613`
published one id and renamed none, so `schemas.names()` is nine.
Recorded by architecture review 15, whose row is in
[`../audits/architecture-review.md`](../audits/architecture-review.md).

Updated 2026-09-03 (after `UX-569`), covering round 83's three changes
to this document — the opening sentence's two backlog counts, the
`tools/` dispatch list under the layout block, and the two stale `.md`
names in the reading order — re-grounded in the two contract tables
above against `bga.contracts` and against `bga analyze --schema`:
**23 emitted ids, 9 of them superseded, and 3 read and never
written**, 8 printable and 15 not, and `analyze/v5` still at **56
top-level properties**. Every figure re-read and unchanged from the
entry below: round 83 published no new contract id, and the one
commit that touched `bga/schemas.py` added keys under `elements`,
which 32.5's rule makes an addition. `bga/viewer/` is still **22
modules** and the table still names all of them. Recorded by
architecture review 14, whose row is in
[`../audits/architecture-review.md`](../audits/architecture-review.md);
the entry below was true about its own date and named a round older
than the file's last change, which is the half that guard cannot read.

Updated 2026-09-03 (after `UX-549`), covering round 81's three
changes to this document — `UX-540`, `UX-548` and `UX-549` —
re-grounded in the two contract tables above against `bga.contracts` — **23 emitted ids, 9
of them superseded, and 3 read and never written**. The third set is
new: `graph/v9`, `run-context/v9` and `trace/v9` are declared by
`bga.ingest.READS` and answered by `contracts.reads()`, which is the
chapter *The contracts it reads* below the inventory. 8 printable and
15 not; `schemas.schema`'s `analyze/v5` still has **56 top-level
properties**, re-read here and unchanged. The viewer chapter's document
table now names `store-all.json` as its one conditional entry
(`UX-528`), and the `--export` bullet says a document past
`DATA_COMPACT_MIN_B` travels gzip+base64 (`UX-529`).

Updated 2026-09-02 (after `UX-535`), re-grounded in the contracts
table above against `bga.contracts`'s derived inventory — **23 ids, 9
of them marked superseded**, 8 printable and 15 not — and the keys
`bga analyze --schema` prints: **56 top-level properties**, unchanged,
because round 80's move was a removal *and* a re-read, not an addition.

Round 80 changed this document in three places, each the table that
already owned the fact. The CLI table gained `bga bundle` (`UX-520`):
the capture-layout set as one archive, with a manifest that lets the
receiving side refuse a bundle from a newer `bga` rather than half-read
it. The contracts table gained `bundle-manifest/v1` for that manifest,
and moved `analyze` to **v5** (`UX-535`) — `graph_summary` published
three facts it took from the same `StructuralMetrics` object
`graph_metrics` publishes, so three removals, and `analyze/v4` joins
the rows below it that are read and never written. The viewer chapter
is unchanged:
`bga/viewer/` is still **22 modules** and the table still names all of
them, which `test_the_viewer_modules_have_a_home.py` holds both ways.

The round-73 grounding, kept for what it settled:

Updated 2026-09-01 (after `UX-472`), re-grounded in the contracts
table above against `bga.contracts`'s derived inventory — **21 ids, 8
of them marked superseded**, 8 printable and 13 not — and the keys
`bga analyze --schema` actually prints: **56 top-level properties**.
Both figures are unchanged from the round-65 grounding below and from
`UX-450`'s, and are re-read here rather than carried forward.

Round 73 changed this document in one place: the "One script in
`tools/`" sentence became a **Where fixtures come from** section.
`UX-472` filed it because that sentence claimed uniqueness — one script
outside the capture pipeline needing no `bst` — and round 72 shipped
three more tools it cannot hold. What replaces it is `UX-463`'s split
between curated fixtures and generated projects, which was settled in a
backlog row and lived nowhere a reader of the architecture would find
it. The two censuses added in the same round are named but not listed:
they are in the fixing guide's §6 with every other dev instrument, and
`dev_js_deps.py` and `dev_perfetto_queries.py` were already the
precedent for that being their only home.

Round 71 changed this document in one place only, the viewer chapter's
module table, which gained `sections.js`: `UX-450` split the section
walk out of `app.js`, which sat exactly on `UX-337`'s 1,500-line
ceiling. The directory is **22 modules** now and the table names all
of them — `test_the_viewer_modules_have_a_home.py` holds the two equal
in both directions, and is what failed when the row was missing.

The round-65 grounding, kept for what it settled: round 65 changed
this document in one place only, the viewer chapter's document table,
which gained `?run=<stamp>` beside the two endpoints that already took
a parameter (`UX-394` shipped it in round 64 and no document named it;
`UX-416` is that gap).

The paragraph below is round 62's grounding and is kept for what it
records about the v4 move.

Re-grounded 2026-08-29 (after `UX-372`) against eighteen ids, five
superseded, and fifty-two top-level properties, `readers` among them,
with `reader` declared on the findings item. That was an addition and
not a version move — nothing changed meaning and nothing left — so
`analyze` is still at **v4** for the reason it went there: the two
namespaces are gone, `provenance` is published once per claim, and one
evidence key that republished a population went with them — three
removals, which is what a version move is for. The row is checked
against the keys the schema declares, and `ANALYZE_FULL_KEYS` now names
the eighteen tables the namespaces used to hold, with a third list for
the four that depend on what the run has rather than on which planes
were captured.

**What the lift left measurable.** The document publishes its own
shape: `document_shape` carries the leaf count, the deepest path and
the count over three levels, counting itself, so the next round reads
the depth off the document instead of writing a script against two
fixtures — and a guard re-measures and compares, which is the clause
that would catch a level coming back.

**What the two rounds asserted that no guard held before.** `UX-341`
made the vocabulary five members and `DIMENSIONS` state what each
measures, so "no two members measure one dimension" is a property the
suite evaluates rather than a list of retired names a later round could
re-add. `UX-343` made every numeric leaf on the page carry a
declaration — 98% and 99% declared on the two fixtures, from 26% and
24%. `UX-345` closes the third gap the first two structurally cannot
see: a leaf that declares a *valid* member and holds a value that
member cannot be. `signals.critical_path_length` declared `count` and
held 43,200,000 microseconds; the check that a `count` is integral and
a `share` is in 0..1 found two more the same day
(`signals.wall_clock_share`, `confidence.duration_coverage`).

Updated 2026-08-27 (after `UX-337`), re-grounded in `bga/viewer/`, which
is twenty modules rather than fifteen: `app.js` and `views.js` held
5,283 of the viewer's 9,603 lines between them and now hold 2,151, with
`primitives.js`, `format.js`, `structured.js`, `element.js` and
`decision.js` carrying the rest. A pure move — the exported page is
byte-identical but for the two characters of one `?.`, and both
committed fixtures render the same 28 and 40 sections booted in real
Chrome.

**What the round added that no guard held before.** The export
concatenates the modules in the order `tools/bga_view.py::_module_order`
derives from `import` lines, and its premise is that what a module
imported is declared above it. `walk()` adds a module to `seen` *before*
recursing, so a cycle does not hang — it emits an order in which a
module precedes something it imports, and the blob reads a `const` in
its temporal dead zone. That is `UX-199`'s empty report by a new route,
and it was unasserted.
`tests/unit/test_the_viewer_splits_along_its_seams.py` now asserts the
order is a real topological order of the graph, that no module uses a
re-export form `_IMPORT_RE` cannot see (`export * from` is the tidy
shape a future round will reach for, and it produces an export that
never inlines the module at all), that everything inlined is also
served, and that no module is over 1,500 lines.

**The instrument was wrong before it was right.** The symbols crossing
each candidate cut were counted with comments and string literals
stripped — first by regexes, which paired the backtick of a template
holding `${…}` with a later one and ate 90% of `app.js`, reporting a
cleaner split than the real one. The character scanner that replaced it
found three more crossings. The lesson is the repository's own: an
instrument that reports a good answer is not thereby correct, and the
cheapest check is whether it still sees the file.

Updated 2026-08-27 (after `UX-334`), re-grounded in the viewer module
map against the directory it claims to describe: `bga/viewer/` gained
`controls.js`, and `tests/unit/test_the_viewer_modules_have_a_home.py`
holds the table and the directory equal in both directions, so the row
below was not optional. The same round's instrument is
`tests/cdp.mjs --observe` and
`tests/unit/test_the_console_stays_clean.py`, which read what the
*browser* says about the page - the first thing in this repository to
do so, and the reason the served report's exhibit geometry could
disagree with the export's for ten rounds unnoticed.

Updated 2026-08-26 (after `UX-310`), re-grounded in
`tools/native_trace/trackevent.py`'s `counter_track`/`counter`, in
`tools/bga_timeline.py`'s `concurrency_series`, and in
`tests/unit/test_the_counter_the_constant_was_waiting_for.py`. The
Plane 2 bullets now say what the trace graphs and - as load-bearing -
what it declines to graph and why.

**A guard caught the whole round on the way past.**
`examples/06-macro-micro-optimization/.bga/runs/**` is gitignored: it
exists on this machine and not in a clone. Every clause `UX-308`,
`UX-309`, `UX-310` and `UX-311` wrote against it would have passed here
and failed in CI before an assertion ran, and
`test_a_guard_reads_only_what_a_clone_has.py` says so by name. It fired
on this item, where the last committed fixture had just been removed as
an unused import; the same defect was latent in the three before it.
The repository's convention is a skipif, and a skip alone would leave
CI believing something it never ran - so every *property* those clauses
check now has a committed-fixture clause beside it, and only the
*figures* (813 records, 412 past the 120-character name, 538 samples,
836 flows) stay behind the skip. Verified by moving that directory
aside and running the four files as a clone sees them: **61 passed, 17
skipped**, clone guard green.

Six mutations against the committed tree, all discriminating after one
repair, and one rejected:

```text
M1  open records extended to the trace's last stamp          6 red
M2  a tie is resolved start-first                            1 red
M3  the window keeps its close and drops its maximum         2 red
M4  the track claims to be a memory series                   2 red
M5  the counter track forgets it is a counter                2 red
M6  the sweep is walked in reverse                           9 red
--  `open` dropped from the exclusion test               rejected
```

M6 is the one that changed the code. Its first form - removing the
"drop a backwards sample" branch from the series filter - **passed**,
and the reason is that the branch was dead: the construction never
produces a backwards sample, and a filter that silently swallowed one
would *hide* a construction bug rather than fix one. The branch is gone
and the ordering is asserted in the guard instead, where a break in it
fails loudly; reversing the sweep then reddens nine clauses including
that one.

M1's first form was rejected rather than counted. Dropping `open` from
the exclusion test changes nothing, because `_open_record` always sets
`end_ts` to `None` - the two halves of that condition are one fact.
The mutation that is a real defect is the historical one
`compute_max_concurrency`'s own docstring describes: extending an open
record to the trace's last timestamp, which once produced a
`max_concurrency` of 24 for a `-j4` build. That reddens six clauses.

Updated 2026-08-26 (after `UX-311`), re-grounded in
`tools/native_trace/trackevent.py`'s `order_processes_explicitly` and
ranked `process_track`, in `tools/bga_timeline.py`'s `run_identity` /
`identity_annotations` / `identity_track_name`, and in
`tests/unit/test_the_trace_knows_whose_build.py`. The viewer axis now
says what a trace states about its own run, which it could not before
there was anything in it to state.

Six mutations against the committed tree, all discriminating:

```text
M1  the root descriptor never asks for explicit order        1 red
M2  every element lane takes the same rank                   1 red
M3  the incompleteness is an annotation and not the name     3 red
M4  the reason is re-derived from `interrupted` alone        3 red
M5  the lane label drops the element kind                    3 red
M6  the identity forgets which run it is                     3 red
```

M4 is the one worth keeping. `interrupted` alone is the obvious
re-derivation and it is wrong twice over - a failed run and a suspended
one are both incomplete, which is exactly why `UX-156`, `UX-157` and
`UX-185` were joined into one accessor. The guard parametrizes all
three, so the shortcut cannot pass by being right about the case whoever
wrote it had in mind: it reddens on `failed` and on `suspended` and
stays green on the one it remembered.

M1 is the one that would otherwise have been silent. Dropping the root
packet leaves every rank on the wire, every lane in the right order in
the file, and a UI that ignores all of it - a trace that looks correct
and orders nothing. Only a clause that reads the root descriptor can
tell the difference.

Updated 2026-08-26 (after `UX-309`), re-grounded in
`tools/native_trace/trackevent.py`'s flow writer, in
`tools/bga_timeline.py`'s `dependency_edges` / `_plane1_flows` /
`_plane2_flows`, and in `tests/unit/test_the_arrows_say_why_now.py`.
The Plane 2 bullets now say which relations the trace draws as
causation and which it refuses to.

Six mutations against the committed tree, all discriminating:

```text
M1  flow ids written as varints instead of fixed64   1 red, 9 errors
M2  the parent lookup crosses sandboxes                     1 red
M3  a backwards or tied edge is drawn anyway                3 red
M4  one event both starts and ends a flow                   7 red
M5  a half-connected edge is emitted                 1 red, 9 errors
M6  the two planes reuse each other's flow ids              7 red
```

M2 is the one worth keeping. It **passed** the first time: the fixture
ran its two sandboxes ten seconds apart, so a lookup that forgot the
invocation still found the right shell by accident - the other one had
already exited. A parallel build's sandboxes overlap, which is the
whole reason pids collide; the fixture now starts the second shell
50 ms after the first, both are alive when either's children fork, and
the mutation reddens. The fixture was wrong, not the guard, and the
mutation is what said so.

Updated 2026-08-26 (after `UX-308`), re-grounded in
`tools/native_trace/trackevent.py`'s annotation and category writers,
in `tools/bga_timeline.py`'s `PLANE1_ANNOTATIONS` /
`PLANE2_ANNOTATIONS`, and in
`tests/unit/test_the_slice_says_what_bga_knows.py`. The field numbers
were fetched again rather than remembered: `track_event.proto` and
`interned_data.proto` came back **byte-identical** to what `UX-298`
pinned, and `debug_annotation.proto` is recorded beside them with its
own sha256. The Plane 2 bullet now says what a slice carries, which
until this round was only its name.

`UX-298`'s non-vacuity clause - "the table above must cover what the
module pins" - caught all ten new constants the moment they were added,
before any of the work below.

Eight mutations against the committed tree, all discriminating, and a
ninth rejected:

```text
M1  a contract key is emitted under a different name       4 red
M2  a key is documented and never written                  3 red
M3  the failed rule is the first draft's `not in (None,0)` 3 red
M4  an absent field is annotated as zero                   2 red
M5  the annotation is truncated like the name              3 red
M6  the Plane 2 annotations are dropped from the begin     7 red
M7  a wrong field number for `debug_annotations`           1 red
M8  annotation names go into the event-name table       1 red, 12 errors
--  the three interning tables share one iid counter       rejected
```

M7 reddens **only** the schema clause, and that is the point: this
round's own decoder reads the constant it is checking, so a wrong
number is invisible to it and the committed fixture is the only thing
that can see it - which is what `UX-298`'s docstring says and what this
mutation confirms rather than assumes. The rejected one is not a defect:
iids unique across tables are legal, so sharing a counter only wastes
the low ones. It is written down rather than counted.

**A finding the first draft made and the record refuted.** `spine.c`
writes `exit=%d` for a normal exit and `exit=signal:%d` for a killed
one, so `exit_status` is a *string with a vocabulary*, not a number.
The first failed-category rule read `status not in (None, 0)` - which
would have marked **every** process failed, because `"0"` is not `0`.
Success is exactly the string `"0"`, and the constant that says so has
a name and three assertions on it.

Updated 2026-08-26 (after `UX-294` and `UX-295`), re-grounded in the
new `Which file owns what` table above and in `docs/guides/cli.md`'s
`whatif/v1` entry — the two halves of review 3's *does this have a
home* checklist that were still open.

Both were found the same way and both had the same shape: a guard that
was green because it was asking the maintainer's question.
`UX-294`'s acceptance (*named in at least one document under `docs/`*)
had become true of all fifteen viewer modules at `UX-294` (2026-08-26)
by attrition, while the architecture — the document a reader of
`bga/viewer/` opens — named eight; so the guard went on the map
instead. `UX-295`'s contract-home guard checked the spec and this
document, which is where a maintainer
looks, so `whatif/v1` being absent from every *guide* sat under it
unnoticed; the new clause asks the reader's question, scoped to the
printable contracts with the run-directory shapes exempted by name.

Six mutations across the two, all discriminating. Recorded because it
recurred: the first attempt at two of `UX-294`'s measured nothing —
`git checkout -- docs/` reverted the uncommitted map between
mutations, so the guard was asserting against a document with no table
in it. Mutation testing runs against a committed tree.

Updated 2026-08-26 (after `UX-314`'s browser verification), re-grounded
in what the deployed Perfetto UI actually does with the deep link.

The reporter suggested running Perfetto locally, and it worked better
than expected: `ui.perfetto.dev` is refused at CONNECT here, but the
bucket serving it is not, so the whole UI (81 files, `v58.2`) mirrors
byte-for-byte and stamps its own CSP exactly as the live site does -
checked by reading the directive back out of the shipped bundle. Driven
over CDP with the Chromium already installed:

```text
                                   CSP        request     result
A  http://127.0.0.1:41234      REFUSED    never sent    empty Perfetto
B  http://localhost:8080        passed    SENT          CORS: no grant
C  http://localhost:8080        passed    RESPONSE 200  trace loaded
   (+ grant issued)
```

A is the field report reproduced verbatim, down to the console text. B
separates the two layers: on a CSP-legal origin the request is sent and
*then* fails CORS, which is the cleanest demonstration that the
`Access-Control-Allow-Origin` grant is necessary and not sufficient. C
is the handoff working, and it closes `UX-298`'s second recorded
deviation - the one-time UI open - which had assumed the trace would
have to be uploaded to a third party. It did not.

Updated 2026-08-26 (after `UX-312`), re-grounded in
`bga/viewer/questions.js` as it now selects, `tools/bga_timeline.py`'s
three scope categories, and `docs/spec/trace-dictionary.md` - which is
the trace's half of what the styleguide is to the report, and is held
equal to the emitter's own contract in both directions.

The finding is worth the entry. The canned question library was not
thin, it was **dead**: `UX-204` wrote it against the Chrome JSON trace
(`args.<key>`, a `cat` field), `UX-298` made TrackEvent the default
(`debug.<key>`, and `EVENT_CATEGORY_IIDS` unused until `UX-308`), and
nobody re-pointed it. All six questions returned zero rows, in silence,
because `extract_arg` on an absent key is null rather than an error.
Decoded off the wire before the fix: zero categories interned.

Eight mutations, all discriminating; two of them run twice, because the
first attempt at each broke the module rather than the property. Two
existing guards had been asserting the broken shapes and are corrected
rather than deleted.

Updated 2026-08-26 (after `UX-314`), re-grounded in
`bga/viewer/perfetto.js`'s `perfettoCanFetch`, `tools/bga_view.py`'s
`landing_url`, and the two handoff guards that now parametrize the
served origin. The viewer axis gains the rule it was missing: a
transport is only offered where the *other* side's policy permits it.

A field report - `connect-src` in ui.perfetto.dev's console, no trace -
turned out to be Perfetto's own Content-Security-Policy, not this
server's headers. Our `Access-Control-Allow-Origin` grant is necessary
and not sufficient: when `connect-src` refuses, the request never
leaves the browser for CORS to answer. Read from
`ui/src/frontend/index.ts` rather than guessed, over plain `http:`
exactly two origins are fetchable - `127.0.0.1:9001` and
`localhost:8080` - and `bga view` binds an ephemeral port, so the
`?url=` deep link had never worked in served mode. `UX-299` then made
it the only transport above 4 MiB.

Eight mutations, all discriminating:

```text
P1  served implies fetchable (the bug as it shipped)   3 guards red
P2  the host spelling is ignored                       1 red
P3  8080 is named by address again                     3 red
P4  navigate to a link CSP will refuse                 1 red
P5  the save-it-yourself route disappears              1 red
P6  the server stops saying the handoff is limited     1 red
P7  the rule stops saying where it was read from       1 red
P8  the message stops naming the way out               1 red
```

P4 passed on the first run, and that is the finding. The
over-threshold branch was the whole bug and nothing covered it,
because `UX-299`'s harness pinned `location` to a refused origin while
asserting the navigation happened - a guard written entirely from this
side of the boundary. Both halves of the fix are now held to one
answer by a clause that runs the Python spelling through the
JavaScript predicate.

**Not verified against the live site.** Both Perfetto hosts are
refused by this environment's network policy, so this is argued from
Perfetto's source and guarded against it, not confirmed in a browser.

Updated 2026-08-26 (after `UX-297`), re-grounded in
`tools/bst_native_build_tracer.py`'s `stream_trace_events` /
`stream_records` as they now stand, in the three call sites in
`tools/bga_timeline.py`, and in
`tests/unit/test_the_pairing_pass_streams.py`. The Plane 2 bullet now
says extraction holds no events and names what it does hold, which is
the half this document had been leaving to a task file.

Six mutations against the committed tree, all discriminating:

```text
M1  the pass stops counting fork-only exits            1 guard red
M2  `pair_events` stops sorting its output             3 red
M3  `pair_events` stops consuming its input            1 red
M4  the still-open records are dropped                 passed - see below
M5  the analysis builds an event list again            1 red
M6  the timeline builds one again                      1 red
```

M4 is the one worth keeping. Every clause comparing the two entry
points is true *by construction* - they share one implementation, so a
change moves both sides and the comparison stays green; that is the
same hole `UX-297`'s own M2 fell into a round earlier. Four hand-worked
processes replace the argument with an answer - one that pairs, one
still open, a hook END with no START and a spine END with no START -
and M4 reddens now. It was already caught by two clauses elsewhere in
the suite, which is why it was worth finding rather than worth
shipping.

Updated 2026-08-25 (after `UX-306`), re-grounded in the three viewer
bullets round 41 added and in the guards that hold them:
`bga/viewer/shapes.js` against `docs/design/styleguide.md` §1 and
`tests/unit/test_the_mapping_is_law.py`; `bga/viewer/style.css`'s two
token grades against `tests/palette.py`'s measured bands; and
`bga/viewer/drawings.js` against §2's boundary on what a self-built
strip may print. The viewer axis now says what a value renders as,
what may be coloured and what a drawing owes its reader — three
questions this document could not answer before there was a contract
to answer them from.

Updated 2026-08-26 (after `UX-320`), re-grounded in
`bga/viewer/drawings.js`'s `SCALE` and its two grades,
`bga/viewer/tablefocus.js` as it now stands, `bga/viewer/index.html`'s
header and actions group, and `tools/bga_view.py`'s `ASSETS`: the
viewer module map gained `tablefocus.js` and `drawings.js`'s row now
says the size scale is its. Four measurements this round, each taken
rather than argued - the sticky header 172px to 92px at 1440x900 and
284px to 134px at 390x844 with the actions moved out; the click cost of
reaching any section, 1 wide and 2 narrow, unchanged by the round and
recorded because it had never been taken; +44,601 B of checked-in
viewer source, per file; and the exported page measured at 89% code,
which falsified round 41's claim that 175 KB of it was commented
JavaScript and corrected `UX-307`'s motivation accordingly.

Updated 2026-08-25 (after `UX-298`), re-grounded in
`tools/native_trace/trackevent.py`'s pinned field numbers against
`tests/fixtures/perfetto_field_numbers.json`, and in `bga timeline`'s
own `--format` help: the viewer axis now says which trace format the
handoff carries, which it could not before there was a choice.

Updated 2026-08-25 (after `UX-296`), re-grounded in `tools/bga_view.py`'s
`serve`/`payloads` as they now stand, `bga/store_aggregate.py`'s row
build, and the startup measurements in
`tests/unit/test_the_view_parses_nothing.py`: the viewer axis gained the
rule that startup computes nothing large, which is the first thing
Direction 15 asks for and the one the field capture broke.

Updated 2026-08-25 (after `UX-286`), re-grounded in `bga/viewer/`'s
module list, the published schema `bga analyze --schema` prints, and
the `docs/backlog/scenarios/closed/` chunks' round-38 and round-39 rows: the
viewer axis gained the chapters `UX-286` groups the document into, and
the contracts table's `analyze/v2` row is checked against the keys the
schema declares - which `UX-275` added one to. (`analyze/v2` is
superseded now and was live on 2026-08-25, which is what this record
says: four later bumps carried the sentence to `v6` before review 16
restored it - `UX-653`.) The date on this line is
guarded (`UX-247`): a commit that changes this document's prose without
re-grounding it reddens
`tests/unit/test_the_verification_log_is_true.py`.

Updated 2026-08-18 (after `UX-76`), re-grounded in `bga/cli.py`'s real subparser definitions, the current `bga/` and `tools/` directory listings, and `docs/backlog/scenarios/README.md`'s backlog table re-read in full: the extensions table gained `UX-41`–`UX-76`, the Plane 2 and join sections gained what rounds 7–10 measured, and the package listing gained `findings.py`/`correlate.py`/`tools_dispatch.py`. Every figure quoted is from the capture published as `5eda28a` or from the task file that measured it.

Originally written 2026-08-16, grounded directly in `bga/cli.py`'s real subparser definitions, `bga/` and `tools/` directory listings, and `docs/backlog/scenarios/README.md`'s own current backlog table (re-read in full, not from memory) - not written from the original spec or from assumption. No code changed; this is a docs-only addition.
