# BuildStream Build Efficiency Analyzer (bga) - CLI Reference

The `bga` command-line interface provides access to the BuildStream Build Efficiency Analyzer, allowing you to analyze build traces, generate efficiency reports, and export data.

This is the reference. If you are pointing `bga` at a real project for the first time, read [`docs/guides/real-project.md`](real-project.md) instead — it walks the whole cycle end to end with real output at every step, and links back here for flags.

This covers the `bga` command itself — the whole-project analysis plane. For real per-process tracing *inside* one element's own sandbox (a separate tool, `tools/bst_native_build_tracer.py`, with its own Chrome Trace export), see [`docs/design/architecture.md`](../design/architecture.md#plane-2-intra-element-native-build-system-tracing-ux-11).

The JSON outputs and their schemas are [`json-contracts.md`](json-contracts.md);
the browser report `bga view` draws is [`viewer.md`](viewer.md).

## Installation

```bash
pip install ./buildstream-graph-analysis   # or the git URL directly
```

That is **user mode**, and it is what the README teaches. `pip install
-e .` from inside a checkout is **contributor** mode — the two differ in
ways that have shipped bugs (`UX-77`, `UX-203`, `UX-325`: an editable
install has the repository root on `sys.path`, a wheel does not), so
this guide names which one it means rather than showing one and
describing the other (`UX-327`).

Add `bga[bst]` for a real BuildStream in the same environment,
`bga[completion]` for tab completion, `bga[all]` for both; `pip install
-e '.[dev]'` is the contributor set that `make test` needs.

## One entry point (`UX-67`)

`bga` dispatches to the producer programs in `tools/` as well as running
its own analysis subcommands, so a session reads as one tool:

```bash
bga doctor  PROJECT                                 # what can I do here: read, capture, both?
bga wrap    PROJECT build.log -- bst build TARGET   # capture a log bga can read
bga extract PROJECT build.log run/                  # log + project -> run directory
bga analyze run/                                    # the analysis
bga capture run PROJECT native.json -- bst build T  # Plane 2, inside the sandboxes
bga correlate run/ native.json                      # join the two planes
bga blast https://…/monorepo.git                    # what rebuilds if I touch this
```

For the local loop specifically, those are the plumbing: `bga snapshot`
runs the capture, the extraction and the analysis together and compares
against the previous one. See
[`bga snapshot`](#bga-snapshot--the-local-loop-ux-126) below.

Before this, the same workflow alternated between `bga <cmd>` and
`python3 -m tools.<module>` at nearly every step — 74 occurrences across  <!-- docs-style: allow-direct-module -->
the docs and CI.

**The tools are still separate programs**, and deliberately so: the
analyzer is a library with a stable contract, and each tool in `tools/`
is independently useful and independently testable. Every one of them
remains runnable directly, unchanged:

```bash
python3 -m tools.bst_extract_run PROJECT build.log run/   # still works (docs-style: allow-direct-module)
```

`bga --help` lists each alias with the module it wraps, so a script that
wants the underlying program can find it. Dispatch is lazy — only the
module actually invoked is imported, so `bga analyze` does not pay to
import the native tracer and the trace converters on every run.

`bga --help` opens with a three-line *Start here* (`UX-1329`) naming `bga doctor .`, `bga snapshot -- bst build TARGET` and `bga view`, in the order a first session runs them.

### What you want to know

Before its commands, `bga --help` lists these questions, one for each reader in [the role model](../design/roles.md) (`UX-3730`):

| you want to know | run |
|---|---|
| why is my build slow, and which fix is worth it? | `analyze @last; whatif --element X` |
| what does my element cost, and what does it rebuild? | `correlate @last; blast X` |
| which dependencies hold the build back? | `floors @last; whatif --drop-edge A B` |
| did this change make the build slower? | `compare @prev @last; add --band-from-class, or --min-efficiency RATIO for a gate` |
| how many builds can these machines carry? | `sweep @last; snapshot --aggregate; snapshot --capacity N,RATE` |
| why am I still waiting for my result? | `snapshot --list; BGA_REQUESTED_AT on the capture records the queue` |
| how long can a build take at worst? | `snapshot --aggregate; snapshot --list, each build's time; release-trend for each release's` |
| what does build time cost, and what is a fix worth? | `analyze @last, in core-hours, and per day with builds_per_day set; whatif --element X` |

The settings no switch names (`BGA_REQUESTED_AT`, `builds_per_day`) end the `--help` of each command they change (`UX-3732`).

### What each command needs

`bga --help` lists the commands in these groups, and each command's
`--help` opens with its `Needs:` line (`UX-3311`, `UX-3312`). A finished
capture is `@last` or another stored snapshot, a snapshot folder or its
`run/`, or a bundle file (`UX-3310`). A folder or a file needs no project;
a bundle is unpacked for the command and deleted when it ends, so
`bga timeline` on one writes its trace to the current directory.

| command | needs |
|---|---|
| **read one finished capture (no build; a folder or a bundle needs no project)** | |
| `bga analyze` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga view` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga timeline` | one finished capture with its build log |
| `bga correlate` | one finished capture with its Plane 2 report |
| `bga blast` | one finished capture; with --no-cost and none, just a project |
| `bga whatif` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga sweep` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga graph` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga floors` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga replay` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga utilisation` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga diagnostics` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga rebuild-set` | one finished capture: @last, a snapshot or run folder, or a bundle file |
| `bga cross-check` | one finished capture, and its analysis as JSON |
| `bga bundle` | one snapshot to pack; --load, --resolve and --anonymize need a project |
| **compare captures (no build)** | |
| `bga compare` | two finished captures; a noise band needs three or more |
| `bga cutoff` | two finished captures |
| `bga cache-trend` | two or more finished captures, oldest first |
| `bga release-trend` | a store or a tree of bundles, three or more builds of each release |
| `bga pilot-results` | the folder that `ci/bga-pilot.sh` keeps, or its CI artifacts |
| `bga variant-cost` | two or more finished captures, one per variant |
| `bga baseline` | a git remote that holds captures as refs; --candidate, one capture |
| `bga snapshot --capacity N,RATE` | three or more finished captures from one class of host |
| **with no capture (no build)** | |
| `bga doctor` | nothing, or a project to check too; it says what can be done here |
| `bga churn` | a project in git; no `bst`. --run prices it from one capture |
| `bga moves` | a project in git; no `bst`. --run and --pair add what captures saw |
| `bga interface-churn` | a git repository, a `--filter=blob:none` clone too; no project |
| `bga cache-logs` | the logs BuildStream kept of past builds on this machine |
| `bga jobserver` | nothing; it checks the shell or sandbox it runs in |
| `bga gen-synthetic` | nothing; it writes made-up captures to learn on |
| **take a capture (runs your build)** | |
| `bga snapshot` | a project and `bst`; --list, --aggregate, --capacity and --prune run no build |
| `bga capture` | a project, `bst` and bubblewrap; it runs a build |
| `bga reuse` | a project, `bst` and bubblewrap; it runs the build you give it, and takes no capture |
| **one step at a time (the pieces `snapshot` runs, and format converters)** | |
| `bga wrap` | a project and `bst`; it runs the command you give it |
| `bga extract` | a build's log, its project and `bst`; no build |
| `bga run-context` | a build's log, or a finished capture |
| `bga graph-from-show` | a project and `bst`; no build |
| `bga log-to-chrome` | a build's log, or a finished capture |
| `bga chrome-to-trace` | a Chrome trace that `bga log-to-chrome` wrote |
| `bga native-to-chrome` | a raw Plane 2 log, or a finished capture |
| `bga checkout-cost` | the log of a `bst` checkout |
| **maintainer tools (not part of analysing a build)** | |
| `bga release-notes` | this repository's own checkout |

`bga capture report` needs a raw Plane 2 log alone, and `bga capture
census` a project alone, with no `bst`.

### Which program each alias wraps

The table below is what `bga --help` prints beside each alias:
[`test_the_alias_table_is_the_help.py`](../../tests/unit/test_the_alias_table_is_the_help.py)
compares the two, in both directions, so a new alias is a red test
rather than a row somebody notices (`UX-552`).

| alias | wraps |
|---|---|
| `bga wrap` | `tools.bst_run_wrapped` |
| `bga extract` | `tools.bst_extract_run` |
| `bga capture` | `tools.bst_native_build_tracer` |
| `bga rebuild-set` | `tools.bst_rebuild_set` |
| `bga checkout-cost` | `tools.bst_checkout_cost` |
| `bga run-context` | `tools.bst_run_context` |
| `bga graph-from-show` | `tools.bst_show_to_graph` |
| `bga timeline` | `tools.bga_timeline` |
| `bga view` | `tools.bga_view` |
| `bga log-to-chrome` | `tools.bst_log_to_chrome_trace` |
| `bga chrome-to-trace` | `tools.chrome_trace_to_bga_trace` |
| `bga native-to-chrome` | `tools.native_trace_to_chrome_trace` |
| `bga cross-check` | `tools.bga_cross_check` |
| `bga release-notes` | `tools.bga_release_notes` |
| `bga gen-synthetic` | `tools.gen_synthetic_scale_run` |
| `bga snapshot` | `tools.bga_snapshot` |
| `bga doctor` | `tools.bga_doctor` |
| `bga cache-logs` | `tools.bst_cache_logs` |
| `bga baseline` | `tools.bst_baseline_set` |

## Tab completion (`UX-191`)

```bash
pip install "bga[completion]"
eval "$(register-python-argcomplete bga)"          # bash/zsh, in your rc
register-python-argcomplete --shell fish bga | source
```

What it completes:

| where | what |
|---|---|
| `bga <TAB>` | every subcommand **and** every `UX-67` alias |
| any run argument — `bga compare @<TAB>` | `@last`, `@prev`, and this project's own snapshot stamps |
| `bga blast <TAB>` | element names, read from the project's `.bst` files |
| any `--flag` with choices | its choices |

Without the shell hook it is completely inert, and without `argcomplete`
installed the import is skipped — the CLI behaves exactly as it did.

**Why not `click`.** The feedback suggested migrating; `argcomplete`
completes an argparse program as it stands, while a rewrite would touch
every subcommand, re-litigate the help formatting `UX-158` measured, and
buy nothing beyond what completion already gives. Recorded as considered
and declined, revisitable if argcomplete cannot complete something users
need.

## The environment `bga` reads (`UX-630`)

`bga --help` cannot list an environment variable — which is the reason
`bga/report/rate.py` gives for choosing one — so this table is the
inventory instead. Its population is derived from `bga/` and `tools/`
rather than from the parser, by
`tests/unit/test_the_environment_surface_is_an_inventory.py`: a name
added tomorrow with no flag beside it appears here, or that guard is
red.

### Switches you set

A pilot sets these through its own switches, one table in
[`pilot.md`](pilot.md#every-switch); the capture's own switches are
flags, not variables (`--trace-opens`, `--trace-spine`, `--jobserver`).

| name | default | how to turn it off | cost | what it changes | where |
|---|---|---|---|---|---|
| `BGA_BUILD_TYPE` | unset: nothing recorded | unset it | none | what kind of build this was — `night`, `review`, `guard`, or whatever else the pipeline declares (`UX-898`). Free text: two runs declaring different types are two populations, and `bga compare`'s gates refuse the pair with exit 6 unless `--blend` is passed. Unset, nothing is recorded and every comparison behaves as it did | `tools/_run_context_common.py` |
| `BGA_BUILD_VARIANT` | unset: nothing recorded | unset it | none | the named dimensions of what the build did, comma-separated — `arch=aarch64,sanitizer=address,coverage=on` (`UX-903`). Several are true at once, which is why it is a map and not a string; the comparison class is the pair with `BGA_BUILD_TYPE`. An entry without `=` is refused naming it | `tools/_run_context_common.py` |
| `BGA_RELEASE` | unset: nothing recorded | unset it | none | the release this build belongs to, free text (`UX-4007`). From a build number `major.minor.fix.build` it is the number without its last part: `BGA_RELEASE="${BUILD_NUMBER%.*}"`. Not part of the comparison class: two releases of one build type still compare, and share a noise band. [`bga release-trend`](#bga-release-trend) reads it | `tools/_run_context_common.py` |
| `CC` | unset: the first of `cc`, `gcc`, `clang` on `PATH` | unset it | none | the C compiler that builds the hook and the spine, at capture or for a `BGA_HOOK=prebuilt` wheel (`UX-1374`), split like a shell word list so `ccache clang` works. Set and not on `PATH`, the capture and `bga doctor` fail naming it rather than falling back to another compiler | `tools/native_trace/prebuilt.py` |
| `BGA_HOOK` | `source` | unset it | the prebuilt wheel is one per machine architecture | read when the **wheel is built**, not at run time (`UX-1373`): `source` builds the pure wheel that compiles the hook and spine at capture, so the capture host needs `cc`; `prebuilt` builds a `py3-none-manylinux_2_<glibc>_<arch>.musllinux_1_1_<arch>` wheel whose preloads link no libc (`UX-2018`; glibc from the build host's headers, musl dropped when the hook names a symbol musl lacks), carrying both, used while their stamp matches the shipped source and the machine. Anything else refuses the build | `setup.py`, `tools/native_trace/prebuilt.py` |
| `BGA_CALIBRATED_CORES` | unset: `host_cpu_count`, labelled uncalibrated | unset it | none | `UX-1004`'s recorded knee (effective cores) for this host, from `calibrate_width.py`'s printed `knee: width N` — sizes `bga analyze`'s pool recommendation (`UX-1005`). Unset, the pool falls back to `host_cpu_count`, labelled uncalibrated | `bga/cli.py` |
| `BGA_ADMISSION` | unset | unset it | none: it is refused | removed (`UX-2611`): sandbox admission could hang and was slower than `--jobserver auto` alone. `1` with a pool asked for exits 2 before anything is written or started; any other value, or no `--jobserver`, does nothing. Without `--plan`, `--bst-patch jobserver` gives one pool over builders and recipe jobs | `tools/bst_native_build_tracer.py` |
| `BGA_INTERRUPT_GRACE_SECONDS` | 300 | cannot: a value of 0 or less is read as 300 | a stopped build waits up to that long | seconds a wrapped `bst` gets to stop by itself after `SIGINT` before `bga` escalates; 300 by default, and raising it is how a big build keeps the `queue_summary` written during that shutdown. A `bst` that does nothing at all for 20 s loses the rest of it, unless it may be asking you what to do: it has a terminal for both outputs, and only Ctrl-C came (`UX-3773`) | `tools/bst_run_wrapped.py` |
| `BGA_NO_PROGRESS` | unset: the line is drawn on a terminal | unset it | none | suppresses the in-phase progress line even on a terminal — the same off-switch as `bga snapshot --no-progress` | `bga/progress.py` |
| `BGA_WRAPPER_ACQUIRE_MS` | 50 | cannot; a wrapper runs only with `--jobserver` on | up to that long per wrapped tool while the pool is empty | how long a jobserver wrapper (`ld.lld`, `lld`, `lld-link`, `ld.gold`, `mold`, `ninja`) waits, through its token helper's `poll`, for a token in the pool; the read that follows is one non-blocking `read`, never cut off. Past the budget the helper takes none and the tool runs on its implicit token (`UX-1512`). Raised by the test suite so an exact-token-count assertion is never also a bet against `make test`'s own xdist contention (`UX-846`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_RATE` | unset: core-hours alone | unset it | none | adds a figure in a unit of your own to the *Compute Cost* block of `bga analyze` and `bga whatif`, at `<amount> <unit>/machine-hour` (or `/build-hour`). The core-hours need no setting: time x the CPUs declared for the build (`cpu_budget`), else all the logical CPUs of its host, as if it had them to itself (`UX-3735`). Malformed, the block says why rather than staying silent | `bga/report/rate.py` |
| `BGA_REQUESTED_AT` | unset: `CI_PIPELINE_CREATED_AT`, else none | unset it | none | the ISO-8601 instant a capture publishes as `requested_at_us`, and the `queue_wait_us` it derives from that. `CI_PIPELINE_CREATED_AT` is the fallback, and the published `requested_at_source` says which was used | `tools/_run_context_common.py` |
| `BGA_TRACE_PROCESSOR` | unset: `PATH`, then the pinned download | unset it | none | the Perfetto `trace_processor_shell` the canned-question runner uses, ahead of `PATH` and ahead of the pinned download | `tests/trace_processor.py` |
| `BGA_COMPAT_DIR` | unset: `~/.cache/bga/compat` | unset it | 2.8 GB on disk, 44.8 s to stage cold (all eight; clang alone 1.6 GB, 21.9 s) | where the jobserver guards stage the pinned make 4.4.1, ninja 1.13.1, lld 22.1.8, gold 1.16 (binutils 2.44), clang 22.1.8, meson 1.12.1, samurai 1.3 and cmake 4.1.2 closures and their shims (`UX-1480`, `UX-1522`), each on first use; `python3 tools/compat_clients.py` stages the first four, `--all` all eight; read only by the test suite | `tools/compat_clients.py` |

### Set by `bga` itself, listed for debugging

`BGA_BASELINE_RUN_DIR`, `BGA_JOBSERVER_MODE` and `BGA_JOBSERVER_SEED_TYPED` are written by
`bga snapshot` and `bga capture` into the child they start.

More names sit in the same namespace and are **not** switches to
use. They are listed because a reader who greps the tree finds them and
deserves an answer:

| name | what it is | where |
|---|---|---|
| `BGA_BASELINE_RUN_DIR` | a previous run directory whose `graph.json` `tools/bst_extract_run.py`'s `extract_run` compares this build's own fingerprint against, reusing it on an exact match instead of a fresh `bst show --deps all` (`UX-1083`) — the same `BGA_JOBSERVER_MODE` shape, set by `bga snapshot` beside the previous healthy snapshot it already picks for the compare. Unset when there isn't one (a first capture) or the tracer's `run` command is invoked directly | `tools/bga_snapshot.py`, `tools/bst_native_build_tracer.py` |
| `BGA_JOBSERVER_MODE` | `off`/`auto`/`n` — `bga capture` sets it beside the `--jobserver N` it already resolves from `--jobserver auto\|N\|off` (`UX-851`), so `tools/bst_native_build_tracer.py run` can record which mode ran without parsing its own argv for the distinction. Unset (read as `off`) when the tracer's `run` command is invoked directly, outside `bga capture` | `tools/bst_native_build_tracer.py` |
| `BGA_JOBSERVER_SEED_TYPED` | `1` when `bga capture run` was handed a `--jobserver-seed` by hand (`UX-1283`), so `tools/bst_native_build_tracer.py run` keeps that seed under `auto` rather than clamping it to the target's `max-jobs` less one. Cleared beside `BGA_JOBSERVER_MODE`; unset when the tracer is invoked directly | `bga/cli.py`, `tools/bst_native_build_tracer.py` |
| `BGA_BST_PATCH` | `jobserver` (or `check`, the preflight's) in the environment of the `bst` that `bga capture run --bst-patch jobserver` and `bga snapshot --bst-patch jobserver` start (`UX-2212`); `tools/jobserver/bst_patch.py` refuses to run without it. `BGA_BST_PATCH_LEDGER` beside it is the capture's jobserver ledger the patched scheduler appends to | `tools/bst_native_build_tracer.py`, `tools/jobserver/bst_patch.py` |
| `BGA_BST_PATCH_LEDGER` | the path of the capture's jobserver ledger, set with `BGA_BST_PATCH` (`UX-2212`) | `tools/bst_native_build_tracer.py`, `tools/jobserver/bst_patch.py` |
| `BGA_BST_PATCH_FARM` | `UX-3182`: the lender's own FIFO, beside the ticket FIFO, on which the patch's one byte says bst has a farm (or `check`, the preflight's); set with `--jobserver-farm` alone, popped by `bst_patch.py` before `cli()`, an inherited one dropped by the tracer | `tools/jobserver/lifecycle.py`, `tools/jobserver/bst_patch.py` |
| `BGA_LEND` | `UX-3182`: in a sandbox with recc, the lender's socket, for `client/farm/recc` and the DTLTO distributor (`UX-3180`); set only while a farm is in use | `tools/native_trace/bwrap_shim.py`, `tools/jobserver/client/token.c` |
| `BGA_BST_PATCH_FLOOR` | `UX-2670`: the builds a patched bst starts without waiting for the running makes, `max(2, ceiling // 4)`; popped by `bst_patch.py` before `cli()`, an inherited one dropped by the tracer | `tools/jobserver/lifecycle.py` |
| `BGA_BST_PATCH_SCARCE` | `UX-2670`: the file whose one byte tells a patched bst that memory is the limit (`0` it is not), beside the ticket FIFO; popped by `bst_patch.py` before `cli()`, an inherited one dropped by the tracer | `tools/jobserver/lifecycle.py`, `tools/jobserver/bst_patch.py` |
| `BGA_BST_PATCH_TICKETS` | `UX-2221`: the withdraw-ticket FIFO the `Pool` makes in a 0700 directory outside the bind when bst is patched; popped by `bst_patch.py` before `cli()`, an inherited one dropped by the tracer | `tools/jobserver/lifecycle.py`, `tools/bst_native_build_tracer.py`, `tools/jobserver/bst_patch.py` |
| `BGA_BST_PATCH_DEATH` | `UX-2233`: set to `1` by the preflight, which starts the `check` run with a parent-death signal as the keeper starts bst; the check refuses an interpreter whose exec cleared it | `tools/jobserver/bst_patch.py` |
| `BGA_KEEPER_ARGV` | `UX-2220`: the count of `BGA_KEEPER_ARGV_<n>` chunks that carry bst's argv (JSON) to its keeper; popped before bst starts | `tools/jobserver/keeper.py` |
| `BGA_KEEPER_CLEAN` | `UX-2220`: `fd:dev:ino` of the pipe bst writes `C` to at a clean, idle exit; popped by `bst_patch.py` before `cli()` | `tools/jobserver/keeper.py`, `tools/jobserver/bst_patch.py` |
| `BGA_FORCE_PROGRESS` | draws the progress line onto a pipe, so a test can compare a run with progress genuinely on against one with it off. Deliberately not a user-facing switch: it writes control characters into a redirected stderr, which is the one thing `UX-183` exists to prevent | `bga/progress.py` |
| `BGA_STRICT_HINTS` | not an environment variable at all — a page global, set from the browser console, that makes the report complain about a number carrying no declared `bga:quantity` | `bga/viewer/format.js` |
| `BGA_TIER_ANY` | set into the child environment by `make test-touching` and by the pre-commit selector, and read by nothing in this tree (`UX-630`) | `tools/dev_touching.py` |
| `BGA_WRAPPER_TOOL` | `tool:PID`, set by a jobserver wrapper on itself; a wrapper whose `$$` equals it was exec'd by a wrapper and refuses, a nested build does not (`UX-846`, `UX-1315`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_WRAPPER_FORK` | `tool:PID`, set only on the commands a wrapper forks (`--help`, `--version`); a wrapper whose `$PPID` equals it was forked by a wrapper and refuses (`UX-1315`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_MAKE_DEPTH` | `MAKELEVEL:n`, set by the `make` wrapper: `n` counts wrappers entered with no real make between them (the same `MAKELEVEL`), and the 17th refuses (exit 127); a `$(MAKE)` recursion restarts it at each level (`UX-1543`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_WRAPPER_DEPTH` | how many wrappers deep this process is; a wrapper at 16 refuses (exit 127), bounding a recursion no marker can tell from a nested build (`UX-1315`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_PIN_AUTH` | set by the make wrapper below a `-j1` make: the pool that make was started beside, for a sub-make that asks for more than one job (`UX-1849`), read only where no `BGA_POOL` is set | `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_POOL` | `dev:ino:path`, the pool by a name no make rewrites: set by the capture on every sandbox whose pool is a FIFO of its own, and by a relay (`bga-token relay N`) to its own pipe; a make whose `MAKEFLAGS` lost the pool is fed from it, and one that opens another file there runs one job (`UX-1844`); plumbing, not a switch | `tools/native_trace/bwrap_shim.py`, `tools/jobserver/client/token.c`, `tools/jobserver/client/jsgate.c`, `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_ATTACHED` | the ledger's path, set by a relay on its subtree, which writes `attached` rows there and no token's (`UX-1844`); plumbing, not a switch | `tools/jobserver/client/token.c` |
| `BGA_TOKEN` | the path of the static jobserver token helper, `bga-token`, set by the capture in every sandbox that mounts a wrapper directory; a token-holding wrapper execs it, and without it runs its tool on the implicit token (`UX-1512`) | `tools/native_trace/bwrap_shim.py`, `tools/jobserver/client/token.c` |
| `BGA_TOKEN_GRANT` | `tool:PID:width`, set by the token helper on the wrapper it forks; the wrapper honours it only when it names its own tool and `$PPID`, and runs the real tool at that width (`UX-1512`) | `tools/jobserver/client/token.c`, `tools/jobserver/client/wrappers/_common.sh` |
| `BGA_TOKEN_START` | `pid:start`, the wrapper's pid and its `/proc/$$/stat` starttime less its boottime offset (the initial time namespace's clock), set by `_common.sh` before it execs the token helper in that pid; the helper writes `start` on its ledger rows only when the pid is its own and the start a number with no leading zero, so a reused pid is another holder (`UX-1534`); plumbing, not a switch | `tools/jobserver/client/wrappers/_common.sh`, `tools/jobserver/client/token.c` |
| `BGA_JSGATE_VAULT` | `fd:dev:ino`, the vault the gate kept open when make closed its own pool; the next image of make adopts it and unsets it, so the gate holds across make's re-exec on a remade makefile (`UX-1854`); plumbing, not a switch | `tools/jobserver/client/jsgate.c` |
| `BGA_JSGATE_MAKE` | `pid:start:t[:r,w]`, the gate's make image (its pid, its `/proc/self/stat` start less the boottime offset, its constructor's `CLOCK_MONOTONIC` ns, and the pipe it minted), set only in the `attach` relay's environment, which writes it on its `attached` row (`UX-1856`); plumbing, not a switch | `tools/jobserver/client/jsgate.c`, `tools/jobserver/client/token.c` |
| `BGA_JSGATE_PROBE` | `fd:pid`, set only in the probe `bga-token gate` forks (`make --bga-jsgate-probe`): jsgate.so's constructor writes `g` or `n` on that fd when the probe's parent is that pid, then exits; a make image unsets it and `as` strips it (`UX-1859`); plumbing, not a switch | `tools/jobserver/client/jsgate.c`, `tools/jobserver/client/token.c` |
| `BGA_TOKEN_RELAY` | `N@dev:ino`, set by a relay (`bga-token relay N`) on the make it runs: its width and the pipe it hands make, so `bga jobserver doctor` inside a relayed recipe names the relay (`UX-1543`) | `tools/jobserver/client/token.c`, `bga/cli.py` |
| `BGA_VCPU_SOCK` | the unix socket path `tools/vcpu/payload.c` sends its `charge` line to; default `model/vcpu.sock` in `BST_TRACE_LOG`'s directory, the modelled capture's listener (`UX-2272`) | `tools/vcpu/payload.c` |
| `BGA_BST_SHIM_RAN` | a shim's directory and pid, set by the shim on the `bst` it starts, under this name and a number for each shim, so that the stop of an interrupted capture knows that `bst` from the wrapper's own services (`UX-1931`, `UX-2531`); plumbing, not a switch | `tools/bst_run_wrapped.py` |
| `BGA_BST_RECORDED` | a shim's directory, set as above on the one `bst` whose log that shim writes, so that this build is ended when its shim was killed (`UX-2683`); plumbing, not a switch | `tools/bst_run_wrapped.py` |
| `BGA_CAPTURED_BY` | the pid of the capture a wrapper script runs under and the directory of its records, set on that script: a capture around this one asks it to stop, wherever the script put it, and one inside it records its sessions there (`UX-2531`); plumbing, not a switch | `tools/bst_run_wrapped.py` |
| `BGA_BST_LOGGED_BY` | the pid of the capture process that logs a `bst` and passes a Ctrl-C on to it, set on that `bst`: a capture around another one neither interrupts it twice nor logs its own lines into the inner log (`UX-2531`); plumbing, not a switch | `tools/bst_run_wrapped.py` |

The capture path's own namespace, `BST_TRACE_*` — how `bga snapshot`
drives the `bwrap` shim, the `LD_PRELOAD` hook and the ptrace spine,
and the failure paths a test forces — is listed in
[`tools-native_trace.md`](../design/areas/tools-native_trace.md#bst_trace--plane-2-and-plane-3-ux-635).

The system variables `bga` merely *consumes* — `TMPDIR`,
`XDG_CACHE_HOME`, `XDG_CONFIG_HOME`, `LD_PRELOAD`, `PATH`,
`PYTHONPATH` — are deliberately not in this table. They are not this
project's names, and a table that listed them would be describing the
platform rather than the tool.

## `bga snapshot` — the local loop (`UX-126`)

```bash
cd /path/to/your/project
bga snapshot -- bst build target.bst   # capture + extract + analyze
# ...edit...
bga snapshot -- bst build target.bst   # ...and compare against the previous one
```

That is the whole local workflow. It replaces three commands and five
paths the user has to invent:

```bash
bga capture run --wrapped-log /tmp/plane1.log --trace-opens \
    /path/to/project /tmp/plane2.json -- bst build target.bst
bga extract --format wrapped /path/to/project /tmp/plane1.log /tmp/run
bga analyze /tmp/run --plane2 /tmp/plane2.json
```

`snapshot` composes exactly those commands — it does not reimplement
them — so every number, every refusal and every hedge is the one the
explicit form produces. In particular a cross-mode pair (a caches-off
run against a caches-on one) is refused with exit 6, as it is when the
paths are typed out (`UX-78`).

Captures go to `.bga/runs/<UTC-stamp>/` under the project, holding
`run/`, `plane2.json`, the wrapped log and a `capture-context.txt` — the
same layout the published capture refs use, so nothing downstream learns
a second shape. `.bga/` gitignores itself.

The command after `--` need not start with `bst` (`UX-1322`): `bga snapshot -- ./build.sh` runs it with a `bst` shim first on `PATH` that execs the real `bst` and records the log of its `build` invocation. A command that ran no `bst build` is refused by name after it exits, leaving no snapshot claiming the build produced no elements. A shim the system will not run (a temp dir mounted `noexec`, under `bga wrap`) is refused before the command starts, since the build would otherwise run unrecorded (`UX-2554`). A capture may run inside another: both hold the build's log, and Plane 2 is the inner one's alone (`UX-2531`).

### Naming runs: `@last`, `@prev`, `@<stamp-prefix>`

Every argument that names a run directory takes one of these instead —
and so does every argument that names a Plane 2 report, since a snapshot
holds both halves of the capture (`UX-134`):

```bash
bga analyze @last
bga compare @prev @last
bga cache-trend @prev @last
bga analyze @20260819                          # by stamp prefix, if unambiguous
bga analyze @last                              # the Plane 2 report beside it is found
bga analyze @last --no-plane2                  # ...unless you say not to
bga compare @prev @last --baseline-plane2 @prev --candidate-plane2 @last
bga cache-logs . --native-report @last
```

**The tools take them too, each naming one file of that snapshot**
(`UX-1385`). A tool parses its own arguments, so each declares
`SNAPSHOT_ARGUMENTS` and resolves through `run_store.resolve_arguments`,
the resolver the commands above share:

| command | argument | `@last` names |
|---|---|---|
| `bga extract . @last out/` | the log | `build.log` — re-extract a capture with a newer `bga` or another flag |
| `bga run-context @last out.json` | the log | `build.log` |
| `bga log-to-chrome @last out.json` | the log | `build.log` |
| `bga rebuild-set @last --cut E` | the graph | `run/graph.json` |
| `bga cross-check @last @last` | the run, the analysis | `run/`, `analyze.json` |
| `bga native-to-chrome standalone @last out.json` | the raw log | `plane2.log.gz`; `combined`'s Plane 1 trace is `run/chrome_trace.json` |

A snapshot without that file is refused by name, exit 2: *"@last
resolves to 20260102T000000Z, which has no build.log"*. Output
arguments take no alias, and neither do `wrap`, `capture`,
`graph-from-show`, `gen-synthetic` and `doctor`, which make a capture
rather than read one, nor `checkout-cost` and `chrome-to-trace`, whose
inputs no snapshot keeps or whose output every snapshot already holds.

`bga analyze` finds the `plane2.json` beside a snapshot on its own
(`UX-329`), as `bga correlate` and `bga view` always have — before that
the same run published `plane2_coverage: null` in the terminal and the
full coverage in the page, which `bga view --help` promises can never
happen. `--plane2` still names a different report; `--no-plane2`
declines the sibling and the report says it declined.

A published capture keeps its report as `native-report.json`, in the run
folder, beside it or one folder up, and nothing in either file names the
other. `bga analyze` and `bga view` use it when it is this run's
(`UX-1680`): the run built every element that the report traced, the report
holds the time of every element that the run built for over 5 seconds, and each
element's time agrees with its build task: within 10 seconds, or 1% up to 20
seconds for a long one. Otherwise the report says why it was not joined. Pass
`--plane2` to use it anyway. Two builds of the same elements that agree that
closely are not told apart.

**When Plane 2 is not in a report, the report says which absence it
is** — never captured, a native report beside the run but not attached,
and why (`bga correlate RUN REPORT` is named, `UX-1365`), captured with its raw
log not kept (so no timeline), declined, or given but sharing no element with the run, so none of it is used
(`UX-1999`). One sentence each in `bga/plane2.py`, printed by
the terminal, published as `plane2_absence`, and shown by the page and
the export, so the three cannot describe one absence differently.

**The host's cores are stated as logical and physical** (`UX-1364`):
`run_instance.host_manifest.physical_cores` is the capture's
`cpu_topology` core count, `cpu_label` is the Host row's text (`4 cpu`,
`4 logical / 2 physical`, or `4 logical / physical unknown` for a
capture from before the field), and the pool line and `bga correlate`'s
cores-busy judgements name both denominators where they differ.

A full stamp written without its `@`, as `--list` prints it, is read as
that alias wherever an alias is accepted by the commands above, unless a
path of that name exists (`UX-3224`); an unknown one is a missing path.

**One alias is one snapshot**, whichever of its files is being asked
for, so `bga correlate @prev @last` means a run from one and a report
from another *because you said so* rather than by accident.

And the join does not need to be told twice at all:

```bash
bga correlate @last          # the report beside that run is the one it came from
```

The Plane 2 report is optional whenever there is one sitting beside the
run directory, which is true of every snapshot and of anything
`bga capture run --run-dir` wrote. That is read off the filesystem, not
off whether an alias was used, so an explicit path to a snapshot's `run/`
behaves identically; the inferred path is printed. Where there is
nothing to infer the argument is still required, and says so.

The store is *resolution* and nothing else: an explicit path means what
it always meant, no run directory format changed, and comparability
rules are untouched. Outside a project an alias fails by name rather
than as a missing path, with exit 2:

```text
Error: @last is a snapshot alias, and there is no BuildStream project here to
resolve it against (no project.conf in this directory or any parent). Run it
from inside a project, or pass a path.
```

`@prev` with only one snapshot on disk gets its own message — *"@prev
needs two snapshots and PROJECT has one"* — because that is a different
problem from a typo'd path. So does an alias whose snapshot recorded
Plane 1 and not Plane 2: *"@prev resolves to 20260819T183424Z, which has
no plane2.json"*, which is a fact about that capture rather than about
your typing.

### Sticky flags

`--trace-opens` and `--trace-spine` are recorded in `.bga/config` and
reused until changed, so they are decided once per project rather than
retyped per capture:

```bash
bga snapshot --trace-spine=off -- bst build target.bst   # and stays off
```

Both are **on by default**: a new project starts at `--trace-opens
--trace-spine=auto`. `--no-trace-opens` and `--trace-spine=off` turn
them off. Measured cost (`UX-895`; CodSpeed Graviton, 16 cores,
`examples/11-serial-giant`, n=3 per arm), wall over the uncaptured
build: the capture alone +7.1%, with opens +8.9%, with the spine `on`
+7.1%, both +9.3% — the table is in
[`pilot.md`](pilot.md#the-three-steps-and-what-each-costs). Stickiness
is safe because every report records what actually ran (`UX-95`,
`UX-113`), so a remembered flag cannot make a capture *claim* something
it did not do.

### The jobserver, as a pair (`UX-856`)

`--jobserver auto|N|off` (default `off`) and `--plan @prev|@last|PATH`
compose into the capture exactly as `bga capture run --jobserver` does
(`resolve_jobserver_ceiling`, `UX-851`) — nothing to invent, one flag
per capture, like `--diagnose` (`UX-146`). `auto`'s ceiling is the
CPUs the build may use (affinity, then the cgroup quota, `UX-2252`) and it opens seeded to `max(0, cores - builders)`, so the
pool can grow to fill the machine rather than stall at a ceiling of 1
(`UX-858`). The comparison a mode's value is read from is the pair
itself:

```bash
bga snapshot --jobserver off -- bst build all.bst    # the baseline
bga snapshot --jobserver auto -- bst build all.bst    # ...and the mode
jobserver: off -> auto (4)                            # the compare header names both
```

| flag | what it does |
|---|---|
| `--list` | List this project's snapshots with their sizes, how long each build took and waited in the queue (`UX-3731`), and which are `@last`/`@prev` |
| `--no-compare` | Take the snapshot and report on it; skip the comparison |
| `--fresh-cache` | Build with an empty cache, so the capture is a full run. Not remembered ([below](#a-full-run-measured-again-ux-3223)) |
| `--project PATH` | Snapshot a project other than the enclosing one |
| `--jobserver auto\|N\|off` | Cap sandbox concurrency for this capture (default `off`) |
| `--jobserver-auth fd\|fifo\|auto` | The `--jobserver-auth` style forwarded to the tracer (default `auto`), as `bga capture run --jobserver-auth` (`UX-841`, `UX-875`); unused when `--jobserver` is off |
| `--plan @prev\|@last\|PATH` | Bias the jobserver by a prior run's own slack; needs `--jobserver auto\|N` |
| `--bst-patch jobserver` | As `bga capture run`'s ([the jobserver guide](jobserver.md#buildstreams-builders-through-the-patch)) |
| `--jobserver-fit` | Size the patched pool from this command's own earlier snapshots ([below](#a-pool-sized-from-earlier-snapshots-ux-3042)); off by default, needs `--bst-patch jobserver` |
| `--jobserver-auth-override`, `--lto-cap`, `--wrapper-dir`, `--wrapper-dir-mode` | As `bga capture run`'s ([in full](#what-each-flag-does-in-full)): set into the capture's environment by `bga.cli.apply_capture_env_flags`, the code `capture run` runs (`UX-1302`) |
| `prune --keep N` / `--older-than DAYS` / `--max-store SIZE` | Delete old snapshots; `--dry-run` says what would go |
| `--prune` | The flag form of the same deletion; needs `--keep`, `--older-than` and/or `--max-store`, and `--keep`, `--older-than`, `--max-store` and `--dry-run` read as "with `--prune`" |

Eleven `bga capture run` flags are `capture run` only (`comm -23` of
the two `--help` outputs). `bga snapshot` writes `--wrapped-log`,
`--run-dir`, `--raw-log` and `--host-samples` itself, into the snapshot
directory (`take_snapshot`), and resolves `--jobserver-seed` from its
own `--jobserver`. `--jobserver-pool`, `--jobserver-capacity`,
`--argv-log`, `--invocation-log`, `--no-invocation-log` and `--json` it
does not take, so a snapshot's capture runs their defaults (a `dynamic`
pool among them): use `bga capture run` to set one.

#### A pool sized from earlier snapshots (`UX-3042`)

`bga snapshot --jobserver auto --bst-patch jobserver --jobserver-fit -- bst build all.bst` reads the snapshots of the same command in
`.bga/runs/`, back to the last full build and at least 20 (100 at most), and gives the pool, as its ceiling, the number of jobs that fit in the memory
free now, whichever of the known jobs meet: the count `slot-memory` advises (`UX-3041`), without typing it. One line on stderr says what
was read and what it gave.

- A full build is one that finished with nothing cached, has a memory size for every large job, and whose trace was read whole with its
  elements told apart. With none, the pool is as without the flag and the line says why. Every other snapshot can only add: for each
  element, its largest jobs in any count. A snapshot whose files are damaged is passed over.
- A job larger than all the memory free is left out, since no pool holds it, and the line names it. The ceiling is at least 1.
- An incremental build gets the ceiling of the full one, since which elements it will build is not known: it can be slower than it need be.
- The flag only ever lowers the ceiling. A job larger than any before is met by the pool's own memory limit, as without the flag.

### A full run, measured again (`UX-3223`)

A second capture on the same cache is incremental, and `bga compare`
refuses to pair it with a full one. `--fresh-cache` sets
`XDG_CACHE_HOME` to a new directory for this capture alone and prints its
path and the space free there before the build. The directory is under
`TMPDIR` where you set it (or `TEMP` or `TMP`). Otherwise it is under `/tmp`, or, where `/tmp` is
kept in memory (a tmpfs), beside your own cache (`XDG_CACHE_HOME`,
`~/.cache`) or under `/var/tmp`; with none of them on a disk the capture is
refused before the build (`UX-3412`). Afterwards the variable is restored and
`Fresh cache: PATH. It is kept; delete it when you are done.` printed, after a
failed or interrupted build too. A capture that kept no snapshot removes the directory. Every
source is fetched again. A remote artifact cache still serves the build,
and a `cachedir` set in your `buildstream.conf`, or a wrapper script that
clears its environment, wins over the flag. The `Next:` blocks of
`analyze` and `whatif` carry it when the analyzed run is full or was
captured with it; `sweep`'s and `floors`'s builder step always does.

Their measure-again step repeats the recorded `bst` argv, `--jobserver`,
`--bst-patch`, `--jobserver-fit` and a `--plan` still on disk, from `capture-context.txt`.
Where that cannot be read back word for word, `analyze` says to capture
it *again* rather than the same way, and `whatif` offers no step. The
per-element wrapper flags are not recorded.

`bga snapshot` exits with **the wrapped build's own exit code**. A
failed build is not a successful snapshot; equally, a comparison verdict
does not change the exit code — the CI gates live on `bga compare`
(`--fail-on-regression` and friends), which is what CI should call.
A build that succeeded while the capture lost one of its records, to a
full disk for example, exits `1`; stderr names the record and says the
build itself succeeded, and the report is written without it (`UX-1827`).

The one thing it will not do is start. If the build command's executable
is not runnable — no `bst` on `PATH` being the case that matters —
`bga snapshot` **refuses before it writes anything**, exits `2` like its
other refusals, and prints one sentence with the remedy and a pointer to
`bga doctor`, which is the command that checks the whole machine
(`UX-324`). No snapshot directory is created on that path, so there is
no debris to describe, resolve or prune afterwards. The check is
`bga doctor`'s own rather than a second copy of it.

Snapshots are build artifacts and `.bga/runs` entries can be deleted at
any time. Every capture now **says what it weighed and what the store
holds** (`UX-300`), and `bga` still warns once the store passes 2 GB.
What `prune` will never delete is `@last`, `@prev`, and — when both of
those record builds that did not finish — the newest *healthy* run,
because that is the baseline the next comparison walks back to
(`UX-167`). A capture in progress and the run it will be compared with stay
too, until its `bga snapshot` ends (`UX-4003`). That run is the last one of its
class, kind and host that finished before the capture started or beside it.
What a capture will turn out to be is not known while it runs, so the last one
of each is kept. If its run is deleted by other means, the comparison takes the
next one. With no capture in progress, the last run of each class, kind and host is kept as well,
since the next build of its sort is judged by it, unless it is over 30 days old
(or `--older-than`'s days, where given): a class that nobody builds any more goes.
`--max-store` takes those too, after everything else (`UX-4021`). `--older-than`
goes by the time in the snapshot's name, not the directory's date (`UX-4002`).

```bash
bga snapshot prune --max-store 20G --dry-run   # oldest-first, under a budget
```

`--max-store` is the question a disk actually asks. Age and count are
proxies for it: a nightly capture that grew from 4 MB to 2 GB makes
`--keep 5` mean something different every month, and `--max-store 20G`
means the same thing forever. Combined with the others it is the
stricter of the two, never an override, and a store it cannot reach
without deleting `@last`/`@prev` says so rather than emptying itself.

`bga snapshot --aggregate` reports what the store weighs as a
distribution — the median capture against the p95 is what names the run
worth looking at — and its total counts *every* snapshot, including
captures excluded from the timing distributions for failing: a failed
run is not a sample, and still occupies its disk. See [the real-project
guide](real-project.md) for the store at big-project scale.

### Carrying a capture to another machine (`UX-520`)

The steps in order, and what each discloses, are
[`sharing-a-capture.md`](sharing-a-capture.md); this is every flag.

**`run/` is not the capture.** It holds Plane 1 — `graph.json`,
`trace.json`, `run-context.json` — and the Plane 2 report, the raw
per-process trace, the host samples, the published analysis and the
build log all sit *beside* it. A `tar` of `run/`, which the analysis
commands also take, arrives with Plane 2 missing; the far side
then says so rather than lying, but that is a poor substitute for
packing the right set:

```bash
bga bundle --export @last -o run.tar.gz
scp run.tar.gz laptop:
ssh laptop 'cd myproject && bga bundle --load run.tar.gz && bga analyze @last'
```

`--export` takes a stamp, `@last`/`@prev`, or a path, and writes one
archive holding every member `capture-layout/v1` names that exists for
that snapshot — derived from the contract, so a member added to the
layout travels without anyone remembering it. Members the contract calls
`derived` are skipped: that word means "absent means nothing; it is
rebuilt on demand", so leaving them out cannot make the far report
quieter.

```console
$ bga bundle --export @last -o run.tar.gz
Wrote run.tar.gz
  snapshot 20260902T101112Z: 7 member(s), 56.3K before compression
  load it with: bga bundle --load run.tar.gz
```

*Kept, not current* — `UX-520`'s measurement, 2026-09-02, on a
seven-member capture that is not in this repository, so nothing here can
re-run it. Cuts: none; the whole of what that command printed is above.

**`--load` unpacks under the bundle's own stamp**, not a new one. The
stamp is the capture's identity, so a run carried from a runner to a
laptop keeps the name it was compared under at home — and `UX-186`'s
host manifest rides inside `run-context.json` untouched, so `bga
compare` on the far machine caps confidence and refuses exactly as it
would have at the other end.

**It refuses rather than half-loads.** Every member carries its contract
version in the bundle's manifest (`bundle-manifest/v1`, inside
`bundle.json`), so a bundle packed by a newer `bga` is recognised and
declined with nothing written:

```console
$ bga bundle --load newer.tar.gz
Error: this bundle carries contract(s) this bga does not read: graph/v10.
It was packed by bga 9.9.9; upgrade to read it. Nothing was written.
```

*Kept, not current* — `UX-520`'s refusal, 2026-09-02, against a bundle
hand-packed as `graph/v10` by a `bga` that does not exist; the guard on
it is `tests/unit/test_a_run_bundle_you_can_carry.py`, not this page.
Cuts: none.

It refuses the same way when the stamp is already in the store and its
contents differ — two different captures cannot share one identity.
Loading the *same* bundle twice is a re-send, not a collision, and
succeeds.

**Everything ships by default.** `--no-plane2` trades the large member
for a small bundle, says what it left out, and records the omission in
the manifest so `--load` says so too — because "why is Plane 2 missing
over there" is a worse question than a large file:

```console
$ bga bundle --export @last --no-plane2 -o small.tar.gz
Wrote small.tar.gz
  snapshot 20260902T101112Z: 6 member(s), 10.8K before compression
  left out (--no-plane2): plane2.json
```

*Kept, not current* — the same 2026-09-02 capture as above, which held
one Plane 2 member. Cuts: the `load it with: bga bundle --load
small.tar.gz` line the command prints after the `left out` line, and the
`left out` list carries **every** `plane2*` member the capture had —
`plane2.json, plane2.log.gz, plane2-resource.json` on a capture holding
all three.

**A directory tree of bundles is a store** (`UX-900`) — the shape CI
keeps them in, one directory per build number. Every file under it
named `*bga-bundle.tar.gz` is a bundle, at any depth; anything else is
ignored. Two ways in, one loader, one refusal:

```console
$ bga snapshot --list --bundles ci
2 snapshots in ci:
  20260901T100000Z       2.0K  @prev
  20260902T100000Z       1.4K  @last
  total                  3.4K
$ bga bundle --load ci
Loaded 2 bundles from ci into /home/me/myproject/.bga/runs
  20260901T100000Z
  20260902T100000Z
  read them with: bga snapshot --list, or in place: bga snapshot --list --bundles ci
```

*Kept, not current* — 2026-09-29, the two `same_build_twice_*` fixture
runs exported into `ci/100/` and `ci/101/` beside a stray `console.log`;
the tree is built by hand, so nothing here re-runs it. Cuts: the
`--load` store path is shortened to a project's. The guard is
`tests/unit/test_a_tree_of_bundles_is_a_store.py`.

`--bundles DIR` goes with `--list`, `--aggregate` or `--capacity`, reads
the tree into a temporary copy and deletes it on exit — nothing is
added to the project's store. `--load DIR` materialises the runs into
the store, and is idempotent: a nightly can run it over a growing tree,
because a stamp already held with the same bytes is a re-send. The
trade is disk against repetition: on `tests/fixtures/same_build_twice_*`
the tree is 1,824 bytes and the store it becomes 3,466, which `--load`
keeps and `--bundles` holds only while it runs, without the raw Plane 2 log
and report, which these answers do not read (`UX-4001`). Every bundle is
checked, so one bad bundle refuses the whole tree, by name:

```console
$ bga snapshot --aggregate --bundles ci
Error: 1 bundle refused, so nothing was written:
  ci/102/20260903T100000Z.bga-bundle.tar.gz is not a readable archive: Compressed file ended before the end-of-stream marker was reached
```

*Kept, not current* — 2026-09-29, the same tree with a 300-byte cut of
one bundle added as `ci/102/`. Cuts: none.

`bga compare --band-from-class [N] --bundles DIR` reads the same tree
the same way (`UX-1286`): the band's members are selected from it, with
the host filter, through a temporary store deleted on exit, so a review
runner needs no `project.conf` and keeps no `.bga`. A principal whose
stamp is also in the tree does not vote on its own band. Every bundle's
manifest is read, then the bundles newest first until the band is full
(`UX-4001`), each checked to its end, and an older one is not opened further.
A bad bundle among those read, or one whose manifest cannot be read, refuses with
exit `2` before anything is judged; one the answer did not reach does not. And
`--bundles` with neither `--band-from-class` nor `@class` as BASELINE is
a usage error. The comment
names the tree as the band's source, and `--format json` carries it as
`baseline_band_origin` — `{"kind": "store"|"bundles", "path"}` — beside
`baseline_band_skipped_for_host`, `{"count", "fields"}`: how many members
were skipped as measured on another host and which host fields differed
(`UX-1298`), and `baseline_band_passed_over`, `{"count", "by_reason"}`: the
earlier builds of the class that did not count (`UX-4000`). All are `null` when the band was not selected by class, and
the comment's sentence is rendered from them.

**`--resolve` rewrites pseudonyms back to real names, on this machine
only** (`UX-1064`) — a fourth mode of the same mutually-exclusive group,
for reading a reply that quotes an anonymized bundle's element names:

```console
$ echo "rebase j-xlqb.bst:d-tbec/d-ozlr/e-gap6.bst plus e-abcdef" | \
    bga bundle --resolve --key-fingerprint <fp>
rebase base.bst:components/gtk/gtk3.bst plus e-abcdef
Unresolved pseudonym-shaped tokens (1 token): e-abcdef
```

*Kept, not current* — the task file's own manual repro (`UX-1064`), not
re-run here. `--key-fingerprint` must match the project's local map or
the command refuses (`Error: map key fingerprint … does not match the
bundle's …`, exit 2) before it touches stdin. Cuts: none.

**`--anonymize` sends a capture out with every name replaced**
(`UX-1295`). It pseudonymizes under the project's key, `.bga/anon/key`,
created 0600 on first use, and records each pseudonym in
`.bga/anon/map.json` beside it, the map `--resolve` reads. Before
writing it shows one review screen and asks; anything but `y` writes
nothing, map included. With no terminal on stdin it prints the review
and refuses, and a name the residue scan finds refuses whatever the
answer. It goes with `--export` alone, not `--no-plane2`:

```console
$ bga bundle --export @last --anonymize -o out.bga-bundle.tar.gz
Anonymized bundle out.bga-bundle.tar.gz: 4 members
  members: run/graph.json, run/trace.json, run/run-context.json, plane2.json
  dropped: none
  values rewritten, per class: A 451 · E 15 · F credential 12 · F dropped 34 · F rebuilt 40 · H 13
  kept verbatim (71): --cyan, --help, --progress-dir, …
  residue scan: clean over 47 dictionary tokens; a tripwire, blind to a name it never held
  the graph's shape alone can identify a project (anonymized-bundle.md 6.5)
  key fingerprint 4dd12723ed46370a; the map stays on this machine
Write this bundle? [y/N] y
Wrote out.bga-bundle.tar.gz
  4 members, 43.6K before compression
  read a reply with: bga bundle --resolve --key-fingerprint 4dd12723ed46370a
```

*Kept, not current*: 2026-10-02, `tests/fixtures/macro_micro` copied
into a scratch project as one snapshot, answered on a pty. Cuts: the
output path shortened, and the `kept verbatim` list after its third
entry. The guard is
`tests/unit/test_bundle_export_has_an_anonymize_switch.py`.

For the CI direction — publishing to a git ref rather than one file —
see `bga baseline` and the capture-ref scheme below.

### The same job in CI

Use published capture refs (`bga baseline`, `UX-96`) rather than the
store. The store is the laptop's analogue of them, and a CI runner has
no persistent project directory to keep one in.

## `.bga/config` — the project's remembered settings (`UX-1303`)

`<project>/.bga/config` is one JSON object (`run_store.write_config`:
indent 2, sorted keys). `bga snapshot` rewrites it on every run and
keeps keys it does not know, so hand-edited keys survive. A file that
is missing, not JSON, or not an object reads as `{}`
(`run_store._json_dict`), and the next snapshot overwrites it.

| key | default | written by | format | what it changes |
|---|---|---|---|---|
| `trace_opens` | `true` | `bga snapshot` (`--trace-opens` / `--no-trace-opens`) | JSON boolean | whether the next capture traces file opens (`take_snapshot` in `tools/bga_snapshot.py`) |
| `trace_spine` | `"auto"` | `bga snapshot` (`--trace-spine=off\|on\|auto`) | JSON string | the ptrace spine policy of the next capture; see [Sticky flags](#sticky-flags) |
| `builds_per_day` | absent | by hand | JSON number > 0; anything else reads as undeclared (`bga/build_rate.py`) | the viewer's decision panel and `bga snapshot --list` carry `build_rate` (`per_day`, `source`), and the panel prices a saving a day in agent-hours (`UX-1276`) and core-hours, as `bga analyze` and `bga whatif` do (`UX-3735`); never counted from snapshot stamps |
| `public_junctions` | `{}` | by hand | `{"<junction>.bst": {"checkout": "<path>", "tag": "<git tag>"}}` | `bga bundle --export --anonymize` passes the element names of that junction's tagged tree through unchanged instead of pseudonymizing them (`public_junctions` in `bga/run_store.py`, `bga/bundle.py`); a checkout or tag it cannot read refuses the export |

```json
{
  "builds_per_day": 40,
  "public_junctions": {"freedesktop-sdk.bst": {"checkout": "../fdo-sdk", "tag": "freedesktop-sdk-24.08"}},
  "trace_opens": true,
  "trace_spine": "auto"
}
```

Every key `bga/` and `tools/` read from this file is a row above;
`tests/unit/test_the_config_section_names_every_key_the_code_reads.py`
collects them from the source.

## `bga doctor` — before anything else (`UX-125`)

```bash
bga doctor                 # what can be done here, and the environment
bga doctor PROJECT_DIR     # and whether this project can be captured
bga doctor --format json   # findings-style ids per check, for scripting
bga doctor PROJECT_DIR --jobserver [--baseline RUN] [-- bst GLOBAL-OPTS build TARGET]   # the pilot's preflight
```

`--jobserver` (`UX-1930`) reads one `bst show --deps all` over the capture's own `bst` options and target (every element at the default `max-jobs` without `--`) and the host, and names each hazard once per element as `jobserver-*` with the row that owns it and the flag that works around it: a make by absolute path the gate may not reach; usable CPUs under `max-jobs`, the hard open-file limit under the proxies' fds (a lower bound), and with `--baseline RUN` the memory free against 3x the run's peak, naming which bound won. It takes no token and starts no build, and never says clear: its last line says `no hazard in N elements' command text` and lists what it did not read.

`bga doctor --capture` goes further (`UX-149`): it runs the whole capture
chain — `bst` → `buildbox-run` → the `$PATH` shim → the rewritten argv →
the recorders inside the sandbox — on a canned one-element build, and
reports per link in chain order. Seconds, and it needs a staged runtime
(`examples/stage_runtimes.sh`); it skips rather than building one. This
is the check to run when a capture fails on a build plain `bst`
completes — the first `FAIL` names the broken link, where `--diagnose`
would need the real failing build to say the same thing.

Read-only, one line per check, and a concrete remedy on every failure. It invents no check — each one fronts a failure that really happened while standing this project up, and the remedy quoted is the one that actually fixed it: a virtualenv for `pluginbase` under a distro-patched setuptools, `buildstream-plugins` for the `cmake` kind, the `apparmor_restrict_unprivileged_userns` sysctl for bwrap's loopback, `build-essential` for the hook and spine compile, `stage_runtimes.sh`/`stage_cpp_toolchain.sh` for a sandbox with no shell.

Details worth knowing:

- **Containers and junctions** (`UX-1328`, `UX-1331`). The `sleep-policy` check reports ok, naming the container, where the host is one. The stage check counts what the project's local junctions stage too, and warns only when nothing in the project or them stages an executable and the project declares no junction or remote source; otherwise it reports what it could not see as info. Its remedy reads "read the error above", and names `examples/stage_*.sh` only inside this repository's example projects.
- **The hook's system calls are listed, not checked** (`UX-3013`). `hook-calls` is always `ok`; its detail names what a build step's own seccomp filter must allow, for one that refuses a call of the hook's can end the step with `SIGSYS`, and no capture can tell from inside.
- **A configured cache or farm server is asked before the build** (`UX-3271`). `cache-servers` reads the `remote-execution` block and `cache: storage-service` of the configuration `bst` would use, and gives each server 2 s to open a gRPC connection. With one down it names the server and its block: a `FAIL` where BuildStream fails elements (all of them without the storage, those that run a command without the farm), a warning where only the action cache is down. It does not log in, and `artifacts` and `source-caches` servers are not asked. `bga capture run` and `bga snapshot` print the same before the build, and still start it. With no server configured the check is absent and nothing is asked. See [`shared-recc-cache.md`](shared-recc-cache.md).
- **bwrap is probed, not just found.** Presence is not the check that matters — bwrap's namespace setup succeeds and then the sandbox fails to bring up loopback, deep inside a build. `doctor` runs the same trivial sandboxed command CI's `bst-smoke` job does.
- **The compiler is the capture's own, and it compiles the real hook** (`UX-1287`). `c-compiler` resolves `$CC`, then the first of `cc`, `gcc`, `clang` on `PATH`, exactly as `compile_hook` does (`native_prebuilt.compiler()`), and compiles `tools/native_trace/hook.c` once into a scratch directory it removes, so a missing compiler and one that cannot build the hook (no libc headers) are both a `FAIL` worded as the capture would raise it, naming `build-essential`. While a wheel's prebuilt hook, spine and token helper match their stamp (`UX-1373`, `UX-1512`) `c-compiler` answers `ok` with no compiler at all. A compiler that cannot link `-static` stays a warning: only `--trace-spine` needs it.
- **"No element plugin registered for kind" gets two different remedies**, because it has two different causes: the package is missing, or the project has not declared it. Telling a user to install what they already have is how a diagnostic loses its reader.
- **A stale `buildbox-casd` is checked before the build, not guessed at afterwards** (`UX-161`). Any plain `bst` command leaves a daemon holding the cache directory, and a capture that starts under one fails in a way the summary could previously only speculate about. `doctor` reads `/proc` for a casd already holding this project's cache — the directory `bst` itself would use, `buildstream2.conf` before `buildstream.conf` (`UX-166`) — and prints the remedy.

The answer opens with three lines, before the checks (`UX-3450`). **Read a finished capture** is yes wherever `bga` itself is whole: it needs no `bst`, project or build. **Take a capture** is yes, or names the checks that failed. The third line is about the place: the newest finished capture of the project given (else of the one around the shell) with each question it cannot answer, why, and the switch or command that would; or, with none yet, what the project's files answer alone. A later snapshot with no finished build is named, and so are switches that nobody wrote down, which are unknown rather than on. For example, in the store `bga gen-synthetic --store` plants, on a machine without `bst`:

```text
  Read a finished capture: yes. A snapshot, run folder or bundle file needs no bst, project or build.
  Take a capture: not yet, 1 check below failed: bst-present.
  Newest finished capture here: 20260303T091500Z. `bga analyze @last` reads it; it cannot answer:
    - the host's memory and CPU while it built: the host was not sampled
    Its switches were not recorded, so more can be missing.
```

`--format json` carries the same under `can`; it is `null` with `--jobserver`, whose preflight answers for one capture's options only. The questions are decided from the snapshot's file names, its `capture-context.txt` and the first bytes of its Plane 2 files, so a large capture costs nothing extra. The command it prints for a report that was never made writes one from the raw log; what only the capture itself knew, such as the census of static programs, is not in it.

Exit `1` only on a failed check, so it says whether a capture can be *taken* here. A static-binary blind spot (`--trace-spine=auto` is the answer) and an empty Plane 3 log tree are **warnings**: facts to read, not broken environments. `bst-tests` runs it as a step, so its checks cannot drift from what CI actually installs.

## `bga analyze` — basic usage

### Analyze a Build Run

The primary command analyzes a directory containing `run-context.json`, `graph.json`, and `trace.json` (the run-context/v9, graph/v9, and trace/v9 schemas, Part 32) - **not** a raw BuildStream cache/artifacts path directly; nothing in a live BuildStream cache is already in this shape.

```bash
bga analyze RUN/
```

To produce a real run directory in this shape from an actual BuildStream project and build log in one step, see `tools/bst_extract_run.py` (`docs/spec/ingestion-pipeline.md`) - or try the CLI right now against a checked-in sample fixture with no BuildStream install needed at all: `bga analyze tests/fixtures/golden/mixed_task_kinds` (see the README's Quick Start).

**Output:**
By default, `bga` prints a human-readable summary to stdout, leading with a synthesized **Key Findings** block (confidence headline, the single largest wait-category opportunity, the top elements by downstream reach/criticality probability when `--diagnostics` ran, and certified headroom in plain language) before the detailed sections:

- **Confidence & Violations**: Overall confidence score, any failed hard gates, and a one-line summary per violation - previously only visible via `--format json`.
- **Certified Floors**: $T_\infty$, Lower Bound ($LB$), Certified Headroom, and an Efficiency Score ($LB$ / **horizon**, 0.0-1.0 — the horizon is first-task-start to last-task-finish, *not* total duration, which also contains the untracked head and tail; on `tests/fixtures/golden/mixed_task_kinds` the two give 1.00 and 0.875) - measures scheduling efficiency of the observed work, not whether that work itself is minimal; see Critical Path for the latter. $LB$/Efficiency Score certify against this run's *recorded* resource capacities (`--builders`/`--fetchers`/`--pushers`), not real host CPU cores - a native build system's own internal parallelism (`--max-jobs`, e.g. `make -jN`) is a separate axis `bga` does not model here, and the two can genuinely compete for the same cores (see `docs/backlog/scenarios/UX-0009-builders-max-jobs-joint-optimization.md`'s real evidence). A one-line note to this effect always accompanies the Certified Floors block, naming this run's own real numbers when a `resource_oversubscription` violation was detected for it (see `docs/backlog/scenarios/UX-0012-capture-native-max-jobs-and-host-cores.md`). When the run declares its own CPU budget (`--cpu-budget` at extraction time, e.g. because a cgroup CPU quota isn't visible to raw host-core detection), that declared budget - not the detected host core count - governs this check (see `docs/backlog/scenarios/UX-0015-declared-cpu-budget-overrides-host-detection.md`).
- **Efficiency Metrics**: Parallelism, Utilization, and Attribution breakdown.
- **Critical Path**: The longest chain of waits, which sets the minimum build time. A build that found an element in the cache did not wait for what that element was made from, so the path passes over it (`UX-4468`).
- **Bottlenecks**: Elements with high blast radius or criticality probability.

The Key Findings/Confidence blocks are shown for the full `analyze` report only - the section subcommands (`graph`/`floors`/`replay`/`utilisation`/`diagnostics`) and `--format csv` do not render them. They are **not** presentation-only: since `UX-75` every conclusion in them is computed once in `bga/findings.py` and published to `--format json` as the `findings` array described below, so the two formats cannot disagree.

### Options

#### The short JSON (`--format json-brief`)

`bga analyze RUN --format json-brief` (`UX-3705`) prints the `analyze/v7` document with only its header, `headline`,
`readers`, `findings`, `floors`, `next_steps`, `confidence` and `violations`, and with `section: "brief"`. The values are those of `--format json`; left out are
the per-element tables and, in each finding, what the page alone uses (`copy_text`, `trace_query`). On a run of 11 elements it is 23 KB against 136 KB, and the
difference grows with the build. `bga analyze --schema` describes both.

#### One reader's findings (`--reader`)

`bga analyze RUN --reader capacity-operator` (`UX-3734`) prints the header, the findings that serve that reader with their biggest lever first,
the confidence and the next steps, and says how many findings it left out. The names are `local-optimizer`, `recipe-author`, `graph-owner`,
`ci-gatekeeper` and `capacity-operator`, the `id`s of `readers` in the JSON. It restricts the text report only: in JSON each finding names its `reader`.

#### Evidence under each claim (`--explain`)

`--explain` prints, under each claim, its evidence fields, the rule that fired and the query that deepens it. Opt-in, and the same flag on `bga analyze`, `graph`, `floors`, `replay`, `utilisation`, `diagnostics` and `bga correlate`.

#### Output Format

Control the output format using `--format` (or `-f`):

- `text` (default): Human-readable summary.
- `json`: Machine-readable JSON object (suitable for piping to `jq`).
- `csv`: Comma-separated values for attribution data.

```bash
bga analyze RUN/ --format json > report.json
```

The JSON carries a **`findings` array** — the same conclusions the text report's `Key Findings` block renders, as data. Each entry has a stable `id` (what a CI gate keys on, and what a run-to-run diff joins on — it does not change when the wording does), a `severity` (`critical`/`high`/`medium`/`info`), the `elements` it concerns, and an `evidence` object with the raw numbers behind the sentence. Both formats render from this one list, so they cannot disagree, and a consumer never has to re-derive a threshold from `bga/report/text.py`:

#### Fields a script often needs

Some fields of `bga analyze --format json` that the text report does not
name (`UX-3340`):

| Field | What it says |
|---|---|
| `elements.element_durations` | each element's own duration, by uid; a cached element shows its restore time |
| `elements.unweighted_depth` | how many edges separate the element from the root, ignoring time |
| `leaf_analysis.leaves_detail` | one entry per leaf, by uid, with the three fields below |
| ... `is_structural_kind` | true for a `stack` or an `import`, which has no build of its own |
| ... `is_potentially_deferrable` | the leaf is outside what the requested targets need, so this build did not have to include it |
| ... `deferral_risk` | how risky it looks to build it later, judged by its kind and duration: `low`, `medium` or `high` |
| `confidence.attribution_score` | how much of the build time the attribution explains; below 1 it explains only part |
| `violations` | ordering or limit problems found in the log; each one weakens the timing conclusions |

#### Declaring a foundation tier (`UX-683`)

A toolchain or base image can have the widest reach in the graph *by
design*, and the kind-based exemption (`blast-radius-structural`,
`fan-in-structural`) only misses it when it is built as an
`autotools`/`manual`/`cmake` element rather than an `import`/`stack`.
`project.conf`'s own `variables: {bga-foundation: "a.bst,b.bst"}` — a
comma-separated string, not a list, and not a top-level `bga:` key: real
`bst show` rejects both — declares it instead. Read at extraction
(`tools/bst_extract_run.py:222-260`) and validated against the graph; a
declared name absent from it is a warning, never a crash.

Declared, the element publishes at `blast-radius-foundation` /
`fan-in-foundation` below — present, separated, never the top row of
`blast-radius-ranking` / `fan-in-ranking` — and its
`expected_rebuild_cost` row sorts last regardless of cost. Undeclared,
`foundation-candidates` proposes it: the owner declares, the tool only
proposes. On `tests/fixtures/foundation_declared` (`sink.bst` is the
sole consumer of four dependencies, and its own `graph.json` declares
it foundation):

```bash
bga analyze tests/fixtures/foundation_declared/run --diagnostics --format json \
  | jq -c '{top_fan_in: .elements.top_fan_in, fan_in_findings: [.findings[] | select(.id | test("fan-in")) | .id]}'
```

```text
{"top_fan_in":[],"fan_in_findings":["fan-in-foundation"]}
```

With the same graph's `"foundation": ["sink.bst"]` key removed (the same
command against a copy):

```text
{"top_fan_in":["sink.bst"],"fan_in_findings":["fan-in-ranking"]}
```

`sink.bst` leads `top_fan_in` and `fan-in-ranking` undeclared, and
neither once declared — the tier, not the graph, moved. One
comma-separated `bga-foundation` line is the whole declaration; nothing
downstream of it needs its own flag.

#### Declaring a custom source kind (`UX-833`)

`bga/blast.py` names a source kind by heuristic over the kinds
BuildStream ships — a project sourcing through a custom plugin (a
Gerrit source, an internal mirror) matches nothing and its blast goes
unreported. The sibling declaration, beside `bga-foundation`:
`variables: {bga-source-kinds: "gerrit=git,mirror=tar"}` — each entry
maps a plugin kind onto a kind `bga/sources.py`'s `KEYING_BY_KIND`
already knows, whose keying (`ref` or `content`) it then inherits.
Read and validated at extraction (`tools/bst_extract_run.py`,
`_read_bga_source_kind_map`): an entry that is not `custom=known`, or
whose right side names no known kind, raises, naming the entry. A kind
still unmapped after resolution stays `unknown` and is named in
`bga analyze --format json`'s `resource_blast.unmapped_source_kinds`,
never silently folded into an unestimated blast.

#### The full `findings[].id` set

`id` is the contract — it does not change when the wording does, so a CI gate keys on it. Every id `bga` can emit, and nothing else:

`bga analyze --format json` → `.findings[].id` (all defined in `bga/findings.py`; the set is test-enforced against this table):

| id | severity | what it says |
|---|---|---|
| `build-failed` | critical | one or more elements ended in FAILURE; every figure below describes an incomplete build |
| `failed-task-time` | high | how much of the measured chain was work that was thrown away |
| `confidence` | varies | the confidence headline and any failed hard gates |
| `run-mode-incremental` | info | this run was incremental, so its durations are not a cold-build baseline |
| `cache-hit-ratio` | varies | how much of the project the cache reused, and for the requested target's own closure. On a caches-off run it reports the fact at `info` rather than banding it (`UX-86`) |
| `junction-cache-gap` | medium | the elements behind one junction were reused far less than the top project's: 50 points or more below its cache hit share, over 5 elements or more. Incremental runs only (`UX-1327`) |
| `cache-capacity` | varies | the local cache is at or past the low watermark it is configured with, or its quota is larger than the volume under it can give - so a rebuild here may be an evicted artifact rather than a moved cache key (`UX-896`) |
| `artifact-weight` | info | which elements' artifacts are the heaviest in the local cache, walked per element from the CAS (`bga extract --artifact-weights`). Each figure is that artifact's whole weight, so the rows overlap where two artifacts share a blob; the finding says by how much (`UX-907`) |
| `cache-transfer-cost` | medium | this build spent a notable share of wall-clock moving artifacts rather than making them |
| `wait-category` | varies | the single largest non-execution wait category, when it clears the 1% floor: `high` from 15% of the wall, `medium` from 5%, `info` below (`UX-2923`) |
| `execution-bound` | info | no wait category clears the floor — the time is in the work itself |
| `certified-headroom` | varies | proven room to improve scheduling without changing any element |
| `efficiency-score` | varies | how close the scheduler got to the certified floor |
| `time-concentration` | varies | which elements the critical path's duration is actually in |
| `mesh-graph` | info | most elements have zero slack **and some are off the critical path** — several chains of equal length, so a saving on one is capped by the next (`UX-475`) |
| `graph-width` | info | how many dependency stages the graph has and how many elements its widest holds — the ceiling on concurrency the shape imposes, read from the dependencies alone and from no duration (`UX-478`) |
| `chain-graph` | info | most elements have zero slack and all of them are on the critical path — one chain, so a saving on any of them is worth its own duration (`UX-475`) |
| `blast-radius-reach` | medium | elements a change to which rebuilds something else, named with how many it rebuilds. Published whatever the diagnosis says — a chain-bound build has a blast radius too (`UX-479`) |
| `blast-radius-ranking` | varies | elements worth fixing first by downstream reach (needs `--diagnostics`) |
| `slot-saving-ranking` | high | on a capacity-bound run, the elements worth most to shorten: each of the longest builds made instant and the run replayed at its own builders (`UX-2841`). It takes `blast-radius-ranking`'s place |
| `blast-radius-structural` | info | elements whose reach is the graph's shape rather than a task — a base image, a toolchain, a stack. Reported, not ranked (`UX-258`) |
| `blast-radius-foundation` | info | a project-declared foundation element with the widest reach — the kind exemption above misses it; the owner's declaration doesn't (`UX-683`) |
| `foundation-candidates` | info | non-structural elements at or above the top p5 fan-out and not declared foundation — [declare or dismiss](#declaring-a-foundation-tier-ux-683) (`UX-683`) |
| `fan-in-ranking` | info | the mirror: elements that *pull in* the most, ranked by upstream closure, with each count placed in the graph's own deciles |
| `fan-in-structural` | info | a stack or a base image whose closure is the widest — it depends on everything on purpose, so the count is shape and not a task |
| `fan-in-foundation` | info | a project-declared foundation element with the widest closure — the fan-in mirror of `blast-radius-foundation` (`UX-683`) |
| `upstream-exposure` | info | the elements whose rebuild is dear and easy to trigger: own build time times the number of upstream elements that build, since a change to any of them rebuilds it. Up to three, over what this run built (`UX-1578`) |
| `pruning-edge` | info | one build edge, printed `dependency → dependent`: how much of the replayed build goes when the dependent no longer needs the dependency, which then leaves with everything only it pulls in. A question for the recipe's author, since the need may be real; an edge whose files Plane 2 saw opened is set aside. Up to three edges, each over 2% of the replay (`UX-1401`) |
| `criticality` | varies | elements most likely to be on the critical path under duration variance (needs `--diagnostics`) |
| `optimization-horizon` | varies | what the build drops to after each of the next few fixes |
| `joint-saving` | varies | whether the recommended set's savings add up or overlap; absent beside `slot-saving-ranking` |
| `latent-heavies` | info | heavy elements off the critical path, worth nothing to fix today; absent beside `slot-saving-ranking` |
| `capacity-recommendation` | varies | the joint `--builders` × `--max-jobs` answer (`UX-116`): the sweep's scheduling knee, Plane 2's measured cores-busy, the `UX-104` memory ceiling and the host's cores, intersected, with the **binding** constraint named and the others shown beneath it. `high` when the run is configured above what its own measurements support, `info` when only the graph is the limit there (`UX-2923`), `medium` when there is room to grow, `info` when it is already at its ceiling. Needs `--plane2` |
| `memory-envelope` | varies | what this build's measured per-element peak RSS implies for `--builders` against the host's RAM — `high` when the current builders count does not fit, `medium` when one more would not, `info` otherwise. Needs `--plane2` and a capture that recorded the host's memory (`UX-104`) |
| `slot-memory` | info | how many of this build's jobs fit in the memory that was free as it began, and the flags that hold the pool to it (`UX-3041`): `--bst-patch jobserver --jobserver N --jobserver-slot-memory GIB`. N is how many of the largest jobs fit together, so any N of the jobs it saw do; it also says how many would fit if the project ran the largest kind one at a time. The ceiling holds in every phase, so a build that finishes without it can take longer with it. Published only where the default would not leave every slot; no flags from an incremental or unfinished build, or where some command's memory is unknown. Needs `--plane2` |
| `swap-observed` | high | pages were written to swap while the host's CPU was oversampled — the window span and the elements building in it, from every sample's own `swapped_out` count, also where `overcommitted_intervals` cut the row (`UX-676`, `UX-860`, `UX-4487`). Needs a capture with a host CPU series that recorded a rising `pswpout` |
| `cpu-stolen` | medium | the hypervisor withheld 5% or more of the CPU time that the host's work asked for, and at least 0.05 of a core on average (`UX-3744`): another virtual machine had it, or this one reached its own CPU limit. Some hypervisors do not report it, and then it reads as 0. Needs a capture with a host CPU series |
| `disk-wait` | medium | 5% or more of the core time asked for was idle, waiting for a disk, and at least 0.05 of a core on average (`UX-3744`). It is the least the disk cost: a core with other work to run is not counted. Needs a capture whose host series holds the disks |
| `costliest-binary` | info | the binary that spent the most CPU, `by_binary[0]`, when its share of measured CPU clears the 1% opportunity floor (`UX-1255`). Needs `--plane2` with per-element binaries |
| `jobs-starved` | medium | elements that asked for more than one job, ran under 1.25 cores busy, and whose processes waited for a free core at least as long as they ran: the host was full, not the recipe (`UX-2570`). Needs `--plane2` |
| `jobs-waiting` | medium | elements that asked for more than one job and ran under 1.25 cores busy, each element's own CPU over its own wall — the line `bga correlate` calls waiting, not computing — counted, with their median (`UX-1255`). From 0.8 cores busy, the wait for a free core counted in (`UX-4464`), they are `jobs-serial`, unless other work held their cores. Needs `--plane2` |
| `jobs-serial` | medium | elements that asked for more than one job and ran at 0.8 to 1.25 cores busy, the wait for a free core counted in (`UX-4464`): they computed, about one core's work on average, and did not wait (`UX-4161`). Its step names the binary that took most of their CPU. Needs `--plane2` |
| `jobs-on-files` | medium | elements as in `jobs-waiting` whose `buildbox-fuse` kept at least half of what they left of one core busy, and at least 0.25 cores: at work on their files, not idle (`UX-2630`). Needs `--plane2` from a capture that read the sandbox daemons |
| `below-granted-width` | medium | critical-path elements whose whatif saving is at least 0.5% of the build and that kept under half their granted cores busy, each named with both readings — `bga correlate`'s `below-granted-width` line per element (`UX-1359`). Needs `--plane2` |
| `native-finding-on-every-element` | info | a Plane 2 finding id that every traced element carries (work processes, scored against a graph width), said once and dropped from each `element_join` row; `evidence.finding_ids` names them (`UX-1366`). Needs `--plane2` |
| `configure-share` | medium | configure is at least 10% of measured CPU, from `configure_phase` (`UX-1255`). Needs `--plane2` |
| `serial-stretch` | medium | elements that spent over 15% of their uncontended sampled time at or under 1.25 cores busy — the line over which `bga correlate` refuses "already compute-bound" — counted, with the longest and the command that held most of it (`UX-1358`). Needs `--plane2` from a capture whose per-element CPU sampler ran |
| `host-saturated` | medium | the longest element over half the Plane 1 wall that kept at least 90% of its host's logical cores busy, with its wall on 8, 16 and 32 logical cores — serial + (CPU - serial CPU) / N, a lower bound, ninja's own chain unmodelled — and jobs x its largest process against host memory, not a bound (`UX-1572`, `UX-1576`). Needs `--plane2` with CPU samples |
| `pool-escape` | medium | elements in which a process left the jobserver pool (`UX-1542`) — under an auth other than its sandbox root's (the hook's `jsauth=`), or with `-jN` beside it — of five kinds: **for a make of their own**; **to a process that started a pool of its own**; **to a build driver with no jobserver client running its own width** (`samu`, `samurai`; the step is ninja 1.13 or later, or a pinned `-j`, `UX-1549`); **through a process whose argv the hook could not read**, which names no make and may be bga's own relay (`UX-1561`). The fifth is **in an over-ceiling sandbox** (`UX-1859`): the element's sandbox ran more job slots than the injected ceiling, the makes alive then listed as candidates, none blamed. With more than one kind present the title counts each. Each escape is named with its width (`-jN`, `unlimited` for a bare `-j`, else unknown), its parent, its subtree's CPU with the heaviest descendant, the useful width (CPU over wall, a lower bound) against the width used, and a saving bound: no schedule beats its **longest single process**, whose span the line prints, so more tokens save at most the wall less that span, idle tokens unknown (`UX-1566`). The line says when argv was cut at 8 KB, unread, or read space-split from a capture before `argv=` framing (`UX-1554`). Needs `--plane2` from a `--jobserver` capture |
| `recc-compiled-elsewhere` | varies | compiles recc ran in buildbox-casd's execution pool (`UX-1813`), outside the sandbox tree Plane 2 hooks (each recc waits on its own token, so the jobserver still bounds them, `UX-2218`); the process tree cannot tell one from a hit, so the count is the `recc` block's `execute_remote` (medium), with `m_only` less hits printed beside it. With no metrics read and `m_only` above zero, an info-level bound ("up to N, hit or escaped") naming the reason, never a count. An element whose compiles were lent to a build farm (`--jobserver-farm`) is told that they ran there and that its CPU here lacks them, with no advice (`UX-3392`). Needs a Plane 2 `recc` block (`UX-1808`) |
| `recc-cache-worth` | varies | what recc's cache was worth (`UX-3272`): lookups that hit, those that failed (medium: recc counts them as neither a hit nor a miss), recc's wait in lookups, fetches and uploads, and the CPU the hits saved less what recc and its `-M` runs spent. An element with a hit and no compile of its own is `unpriced` until `bga capture report --recc-price-from` names an earlier report. With a cache server configured it says which hits this machine did not hold, or why that is not known (`UX-3273`), and it is medium and names the server when nothing compiled for five seconds while recc waited (`UX-3274`). Needs a Plane 2 `recc` block with metrics, or a `recc_server` one with a wait |
| `remote-execution-whatif` | info | what remote execution would buy, priced two ways and never summed (`UX-680`): `bga sweep`'s own unbounded-builder row (BuildStream REAPI moves whole sandboxes, so it removes the builder cap) and Plane 2's compiler/linker CPU on the critical path (compiler-level RE like recc/reclient moves compiles out of the sandbox, so it removes compile seconds from the agent). `evidence.additive` is always `false` - both remove the same critical-path seconds. The compiler-offload half needs `--plane2` and a capture with `binary_cost`; without one, only the builder-cap half publishes |
| `shared-source-blast` | medium | one repository's ref decides most of this build's rebuilds: any commit to it rebuilds N of M elements, because its direct elements key on its ref rather than on the files they stage (`UX-171`). When every dependent takes the direct elements through build dependencies only, the headline says so and nothing else changes: a static library has build-only dependents too, so it is no tool role (`UX-1366`; row key `resource_blast.rows[].build_only_reach`). Needs a run whose `sources.json` the extraction wrote |

`bga correlate --format json` → `.actionable[].recommendations[].id` (19) and `.restructuring[].id` (1):

| id | severity | what it says |
|---|---|---|
| `pinned-to-one-job` | high | waiting, or computing serially, as below, with no wait for a core measured or sampled, and its native build asked for `-j1` |
| `underachieved-requested-jobs` | high | waiting, or computing serially, as below, despite asking for more jobs |
| `starved-for-a-core` | high | its processes waited for a free core at least as long as they ran: the host needs less CPU work or more cores (`UX-2570`) |
| `file-view-work` | high | few cores busy, but `buildbox-fuse`, which serves its sandbox's files, kept at least half of the rest of one core busy, and at least 0.25 cores: look for many small writes or files (`UX-2630`) |
| `waiting-not-computing` | high | waiting rather than computing, cause not named by Plane 2 |
| `computing-serially` | high | 0.8 to 1.25 cores busy, the wait for a free core counted in (`UX-4464`): it computed on about one core on average, with the binary that took most of its CPU (`UX-4161`) |
| `already-compute-bound` | high | a negative result: nothing to gain from its parallelism — only when its CPU was sampled and at most 15% of the uncontended sampled time ran at or under 1.25 cores busy (`UX-1358`) |
| `serial-stretch` | high | over 15% of that time ran at or under 1.25 cores busy (utime+stime of the sandbox's processes per tick, reaped children included): the seconds, the processes alive in it, and the commands that held it (`UX-1358`) |
| `serial-share-unknown` | high | the mean says busy but no serial share was measured — no CPU samples, under half the span sampled, or the host had no idle core beside the low windows — so it is not called compute-bound (`UX-1358`) |
| `below-granted-width` | high | on the chain, worth at least 0.5% of the build, and under half its granted cores busy with no wait for a core measured or sampled — both readings named (`UX-1359`) |
| `builders-starve-chain` | high | the run used more builders than usable CPUs under a jobserver pool, and this chain element kept under 75% of its declared width busy: the builders, the CPUs, both widths and the builders the sizing rule would use; `bga analyze` prints the same line under its builders block (`UX-2015`) |
| `cpu-concentration` | high | one binary is most of its measured CPU |
| `serialization-point` | high | a single process holds a material share of its wall time |
| `peak-memory` | medium | its largest process's peak RSS, and the memory envelope at the builders — or why there is none: no host memory, fewer measured elements than builders (`UX-1576`) |
| `host-saturated` | high | an element over half the Plane 1 wall that kept at least 90% of its host's logical cores busy: its wall on 8, 16 and 32 logical cores, a lower bound (`UX-1572`) |
| `not-host-bound` | info | an element over half the Plane 1 wall under that line: "not host-bound at X of N logical cores busy", no projection; what more cores would buy is unknown where it waited for one (`UX-1572`) |
| `memory-in-element` | medium | jobs x that element's largest process against host memory at the current `-j` and each projected core count, not a bound: one process per job (`UX-1576`) |
| `redundant-operation` | medium | it pays for an operation other elements also run |
| `declared-not-used` | info | opened no file staged by a declared build dependency — evidence, not a verdict |
| `unread-gating-chain` | high | a *group* of never-read edges chains elements along the critical path (`UX-82`) |
| `merge-candidate` | medium | sibling elements spending at least half their time on sandbox toll rather than building — needs `--cache-logs` (`UX-100`) |
| `merge-not-indicated` | info | no element pays more sandbox tax than it builds, and how far the worst one is from the line |
| `split-candidate` | info | an element holding a material share of the critical path with real internal parallelism — evidence, never a projection (`UX-100`) |
| `consolidate-by-co-change` | medium | two elements co-rebuild in ≥ 90% of both their histories and neither is consumed alone — needs `--cache-logs`'s change frequency (`UX-682`) |
| `split-by-co-change` | info | an element's direct consumers split into ≥ 2 groups that never co-rebuild with each other — needs `--cache-logs`'s change frequency (`UX-682`) |

`bga cache-logs --format json` → `.findings[].id` (1), built in `tools/bst_cache_logs.py` rather than `bga/findings.py` because it reads BuildStream's own logs and, optionally, a Plane 2 report — neither of which the run-directory analyzer has:

| id | severity | what it says |
|---|---|---|
| `configure-tax` | varies | how much of this log tree's element time went to the build system configuring itself, who paid the most, and — with `--native-report` — the same figure measured from the traced process tree (`UX-102`) |

`bga cache-trend --format json` → `.findings[].id` (1):

| id | severity | what it says |
|---|---|---|
| `cache-trend-regression` | high | a trended cache metric on the newest run left the band its trailing window describes — the metric, both values and the band are in `evidence` (`UX-103`) |

A finding not in the run's output simply did not fire; ids are never emitted with an empty or placeholder value.

```bash
# Is this build chain-bound, and which elements is its time in?
bga analyze RUN/ --format json \
  | jq '.findings[] | select(.id == "time-concentration") | .evidence'

# Anything critical or high, as a gate condition
bga analyze RUN/ --format json \
  | jq -e '[.findings[] | select(.severity == "critical")] | length == 0'
```

#### Conditioning capacity advice on Plane 2 (`--plane2`) — `UX-83`

```bash
bga analyze RUN/ --plane2 PLANE2.json
bga sweep   RUN/ --resource PROCESS --plane2 PLANE2.json
```

The `RESOURCE WAIT` hint and `sweep`'s knee point are both replay-model answers, and the replay model does not know about CPU (`UX-09`/`UX-14`). Measured once on a real dual-plane capture: `analyze` said *"31.9% of wall-clock is RESOURCE WAIT — try `--capacity N` with a higher N"* and `sweep` put the knee at capacity 5, on a 4-core host — while `correlate` on the **same capture** named the real fix, an element pinned to `-j1`, worth −32.4% and costing no extra capacity.

With `--plane2`, both consult what was actually measured inside the sandboxes:

- a host Plane 2 measured as already CPU-saturated is told **not** to raise capacity, with the measurement quoted;
- an element pinned to `-j1` is named **first**, because intra-element parallelism is capacity you already have; on a host with cores to spare it cannot contend with itself the way `--builders` does, and on a saturated one a wider build shares the cores the other elements use; where the measured CPU over the cores fills the build, no `notparallel` step is advised and no saving is printed (`UX-3418`).

- the four constraints on the joint (`--builders` × `--max-jobs`) choice are **intersected** into one
  recommendation naming the binding one (`UX-116`), instead of four blocks a reader has to reconcile:

```text
Capacity: builders 4 x native max-jobs unrecorded on 4 core(s): CPU binds at 4 (the host's cores bound it, not the raw 7) - at the 4 configured
  graph allows 6: the sweep's knee is at 6 builder(s)
  CPU allows 4: 2.11 of 4 core(s) busy at builders=4, i.e. 0.53 core(s) per concurrent element - 7 before the host's 4 cores bound it
  memory allows 9: the 9-builder envelope fits in 15.7 GB (measured over 9 element peak(s), so it says nothing above 9)
  Free capacity you already have: core.bst asked its native build for -j1 - a builder slot drawing one core.
```

  `native max-jobs unrecorded` reads `native_max_jobs`; `run-context.json`'s `max_jobs` is `--builders`, a different quantity, and is not read for it (`UX-1390`).

  The CPU ceiling is derived, not assumed: `cores_busy / builders`, with the `buildbox-fuse` CPU of the capture added to
  `cores_busy` where it was read (`UX-2630`), is what one concurrently-building element
  actually drew, and the ceiling is how many of those the host's cores can feed - never more builders than
  the host has cores (`UX-861`; the raw figure stays beside it as `clamped_from`). A constraint nothing measured
  is omitted rather than treated as unbounded, and the whole block declines to appear at all when Plane 2 has
  no `cores_busy` — the same bar `UX-83` uses.

Without `--plane2` every line is byte-identical to before — including `UX-09`/`UX-15`'s standing "native
build-system parallelism is a separate, currently unmodeled axis" note, which is retired **only** in captures
where the block above actually ran.

#### Resource Capacity

Override the detected system capacity (useful for simulating different hardware):

```bash
bga analyze RUN/ --capacity 16
```

*Note: This affects the calculation of the Lower Bound ($LB$) and Replay Makespan ($T_C$).*

#### Replay Simulation

Run the deterministic replay scheduler to compute a feasible makespan ($T_C$) under the chosen scheduling heuristic - a counterfactual model for scheduler comparison, capacity sweeps, and model slack (Part 18), not a claim that $T_C$ is the mathematically optimal schedule:

```bash
bga analyze RUN/ --replay
```

You can specify the scheduling heuristic:

- `lpt` (Longest Processing Time first) - Default; a common, reasonable heuristic, not guaranteed optimal.
- `spt` (Shortest Processing Time first).
- `fifo` (First In First Out).
- `depth` (Dependency depth priority).

```bash
bga analyze RUN/ --replay --heuristic lpt
```

#### Diagnostics

Enable advanced diagnostic signals (adds computation time):

```bash
bga analyze RUN/ --diagnostics        # -d is the short form
```

This computes:

- **Blast Radius**: Number of elements a change to each element rebuilds: those whose cache key it moves.
- **Criticality Probability**: Likelihood an element appears on the critical path under duration variance.
- **Wall-Clock Shares**: Attribution of wall-clock time to specific elements.

#### Output File

Save the report to a file instead of stdout:

```bash
bga analyze RUN/ --output report.txt
```

#### Cold Structural Floor (advisory)

Compute the advisory **cold floor** (`T∞,cold`) using prior runs' observed durations as an estimate source. *Two unrelated "cold"s meet here* (`UX-138`): this structural floor, and the **cold capture mode** (caches off) that `run-mode-incremental` above is about. This flag is the floor; nothing here changes how a build was captured. Off by default - never affects `LB`, `certified_headroom`, primary `confidence`, or measured attribution:

```bash
bga analyze RUN/ --cold --history-dir PRIOR-RUN-1/ --history-dir PRIOR-RUN-2/
```

- `--cold` alone (no `--history-dir`) has nothing to estimate from. In `--format json` the cold fields are present and null; the **text report prints no cold line at all** rather than a line saying "unavailable" — absence is the report's way of saying a number was not computed, and it is the same in both formats in the sense that neither fabricates one.
- By default, if any element on the resolved cold critical path has no resolvable historical duration, `T∞,cold` reports as unavailable rather than a misleading partial number.
- `--allow-partial-cold` (only meaningful together with `--cold`; a no-op with a warning if passed alone) instead publishes a value with `partial=true`/`confidence=low` in that case.

#### CPU floor (`UX-891`, needs Plane 2)

Every other certified floor divides by **builder slots**. A build whose
elements each run a native build system under one slot can be core-bound
long before it is slot-bound, and no slot-denominated floor can see it.
When a Plane 2 report is joined in, `analyze` publishes a second floor
that divides total measured CPU time by the governing core count:

```text
  LB_cpu (CPU over cores):     17.45s (4 cores from host_cpu_count, coverage 0.82)
```

It sits **beside** `LB`, never folded into it: `LB` stays the certified
slot-denominated floor, and the capacity-model note says which of the two
binds. In `--format json` the five keys under `floors` are

| key | meaning |
|---|---|
| `lb_cpu_us` | the floor, integer µs; **absent** without Plane 2 or without a governing core count, never `0` |
| `lb_cpu_coverage` | `measured_processes / (measured + unmeasured)` - how much of the seen process population the number rests on |
| `lb_cpu_governing_cores` | the core count it divided by |
| `lb_cpu_cores_source` | `cpu_budget` when the run declared one, otherwise `host_cpu_count` |
| `lb_cpu_binds` | whether `lb_cpu_us` exceeds `lb` |

None of them is in `required` - a run without Plane 2 carries none, which
is the same contract the cold fields keep. The three assumptions the
number rests on are printed under it in the text report, as
`bga/floors/cpu.py` declares them. See section 4c of
`in-step-parallelism.md` for why it stays beside `LB`.

#### The CPU a capture misses (`UX-4320`, needs Plane 2)

An element's `cpu_us` adds up the processes that said their CPU. A static program (Go) and a
`mold` that links in a forked child (`UX-4400`) do not, nor a perl's or a python's own fork, nor what a signal ended. In the native report each `cpu_time.per_element` entry also carries
`kernel_cpu_us`, the kernel's count for the first process of each sandbox and all it waited for, and `missed_cpu_us`,
what `cpu_us` lacks of it. Both are null where that first process was killed or is itself static, where the element
starts a pid namespace of its own, or in a log of an old hook that names no sandbox. The capture's text names the
missed part from a tenth of the whole on. Four freedesktop-sdk builds missed 1.5% to 2.1%; one `go build`
misses 96%, so compare such an element by its time, or capture it with `--trace-spine=on`.

What such a program opened is not known either. So where an element misses 0.25 s of CPU, 5% and over 50 ms, or half, or how much is not known, no
dependency of it is called never read (`UX-4344`): `declared_vs_used.skipped` in the native report names it with the reason.
A static program under those limits is still not noticed, and a `configure` with thousands of shell forks can be over them with none; the spine tells the two apart.

A program with threads whose main thread leaves by `_exit`, as `ld.lld` does, says its CPU as it leaves (`UX-4321`): 12 short
links missed 4% to 5%, about 3 ms each, and all of it up to bga 0.11. One that another thread ends so, or that calls
`quick_exit`, is still missed. `left_cpu_us` is the part of `cpu_us` that came so: 0 where no program did, null in a capture of an
older bga. A review with such an earlier build of an element judges it without that part on both sides, until those builds have
left the window; an element that is mostly such a program was in no CPU verdict then, and stays out until that.
`kernel_by_reading` is there, and true, where `kernel_cpu_us` needed such a figure, because the sandbox's first process left so.

A shell runs `$( )`, `( )` and each side of a pipe in a copy of itself, and a `configure` starts thousands. What such a fork used is
in `cpu_us`, in the shell's row and in the configure phase (`UX-4463`), and in the row of the last program where the shell became
another one by `exec`, as `bash -c` does with its last command. It is counted for a shell alone, and `forks_cpu_us` is that part of it: 0 where none ran, null in
a capture of an older bga. A `configure` and `make` that missed 13% miss 5%; what is left is about 0.1 ms for each process, as it ends
after its last line. A review is judged without that part, by the figures an older version has. A program that such a fork started counts
as configure work where the shell was a `configure` (`UX-4540`).

#### The sandbox daemons' CPU (`UX-2440`, needs Plane 2)

`buildbox-casd` and `buildbox-fuse` serve the sandboxes from outside every element's process tree, so their CPU is in
no element's figure. The capture reads it while the build runs and publishes `cpu_time.sandbox_daemons`: the two
daemons' CPU, what was not read and, where something was not measured or not joined, why. `unread_us` bounds what
`buildbox-casd` or a `buildbox-fuse` reaped up to its last read, with what runs under them by neither daemon's name
(`UX-2685`, `UX-3005`); what they reaped later is in no figure. Each `element_join` row carries
`fuse_cpu_us`, the CPU of the `buildbox-fuse` serving that element's sandbox. A fuse is joined to its element through
the invocation record: a `capture run` with no `--wrapped-log`, `--run-dir` or `--invocation-log` leaves all
`buildbox-fuse` CPU unattributed. A report with no reading says it was not measured, never zero.

#### The wait for a free core (`UX-2283`, `UX-2570`, needs Plane 2)

Each `element_join` row and `bga correlate` element carries `runq_us`, the time its processes were ready to run with no
core free, beside `runq_cpu_us`, the CPU of the same processes. `runq_measured` and `runq_unmeasured` count the
processes read and not read. A wait at least as long as the CPU, over at least half of them, reads as a full host.

A shorter one still counts for whether an element waited: one that ran or was ready to run for at least 0.8 of its span computes
serially, and is not called waiting (`UX-4464`), unless the CPU samples saw a full host for less than half of its time. What it ran is the kernel's count where that is more than its processes said.

## Advanced Commands

### Version

Check the installed version:

```bash
bga --version
```

### Verbose Logging

Enable debug logging to troubleshoot ingestion or normalization issues:

```bash
bga analyze RUN/ --verbose
```

## Section Subcommands

`analyze` is the primary command and produces the full report (every section together). `graph`/`floors`/`replay`/`sweep`/`utilisation`/`diagnostics` are thin aliases over the same analysis pipeline - each restricts output to just its own section, so you don't have to grep a full report or a `jq` filter out of `--format json` for a narrow question. They accept the same relevant `analyze` flags (`--format`/`--output`/`--capacity`/`--verbose`/`--quiet`/`--log-file`, plus each subcommand's own natural options) and the same exit-code contract.

```bash
bga graph RUN/          # static dependency graph, critical path, structural metrics
bga floors RUN/ --cold  # certified/advisory floors (T-infinity, LB, LB_cpu, certified headroom, cold floor)
bga replay RUN/ --heuristic spt   # deterministic replay makespan (T_C)
bga sweep RUN/ --resource PROCESS --min-capacity 1 --max-capacity 16  # capacity sweep (Part 19)
bga utilisation RUN/    # CPU utilisation accounting
bga diagnostics RUN/    # blast radius, criticality probability, wall-clock shares
```

## `bga graph`

Dependency graph, critical path, structural metrics. One of the section subcommands above.

`graph` has its own `--by-kind` flag (P4-12, non-spec additive signal): `bga graph RUN/ --by-kind` also shows aggregate stats (count, total/avg observed duration) grouped by each element's real BuildStream plugin kind (`import`/`manual`/`junction`/`stack`/...) - off by default, since it's extra detail beyond the base graph section.

## `bga floors`

Certified and advisory floors only. One of the section subcommands above.

`floors` accepts the same `--cold`/`--allow-partial-cold`/`--history-dir` flags as `analyze` (matching the spec's own `bga floors RUN --cold` example).

## `bga replay`

Replay makespan (T_C) only. One of the section subcommands above.

`replay` accepts `--heuristic`.

## `bga sweep`

Capacity sweep for one resource. One of the section subcommands above.

`sweep` has its own `--resource`/`--min-capacity`/`--max-capacity`/`--step` flags and isn't a slice of `analyze`'s output at all - it runs a series of replay simulations across a capacity range and reports predicted `T_C`, normalized improvement, and the diminishing-returns "knee" point per capacity value. Every replay/task duration in that sweep is fixed to what was actually observed - the model does not account for real CPU contention as concurrent `PROCESS` usage rises (`docs/backlog/scenarios/UX-0009-builders-max-jobs-joint-optimization.md`'s own real evidence: raising `--builders` can make a real build *slower*, not just plateau, once cores are oversubscribed), so `bga sweep`'s own text/JSON output always carries an explicit caveat to this effect (`docs/backlog/scenarios/UX-0014-sweep-replay-blind-to-contention-slowdown.md`) - treat the predicted curve as a shape, not an exact runtime prediction (Part 19).

**Fewer builders than the run had, with `--plane2` (`UX-1405`).** Four builds that share four cores wait for each other, so each takes longer than it would alone. The sweep takes that wait off each element
below the run's own builders: `runq_us` beside `runq_cpu_us` says how long its processes waited for a core. An element never goes under its CPU over the host's cores, or under the time it did build alone.
Load outside the build keeps its share of the wait: the host's busy cores less the build's own, read from `host-samples.jsonl` beside the run. Without that file every core the build did not use counts as such load, so less comes off.
At and above the run's builders the durations stay as measured. `bga analyze --plane2` prints the same figure on its `Builders:` line. How close it comes is in [round 358](../audits/round-358.md).

The text prints the first 16 capacities, then only one that moves the makespan by 1% from the row above, and the last. `--format json` holds every row (`UX-2844`).

## `bga utilisation`

CPU utilisation accounting only. One of the section subcommands above.

## `bga diagnostics`

Advanced diagnostics only. One of the section subcommands above.

## `bga timeline` — one trace, both planes (`UX-188`, `UX-298`)

```bash
bga timeline @last              # -> <snapshot>/timeline.perfetto-trace.gz
bga timeline @last --format chrome          # -> <snapshot>/timeline.json
bga timeline @last -o /tmp/t.gz --anchor-element components/openssl.bst
bga timeline @last --planes 1               # no process lanes
bga timeline @last --only-element core.bst  # one element's process lanes
```

Plane 1's element schedule always; Plane 2's process lanes underneath it
when the snapshot kept its raw trace log — which `bga snapshot` does by
default (gzipped, **8% of its size**, measured on two real captures).
`--no-keep-raw` opts out.

**The default is Perfetto's own format** (`UX-298`): protobuf
TrackEvent, gzipped, written packet by packet as the records are paired
rather than assembled in memory. That is what [Perfetto](https://ui.perfetto.dev)
and `trace_processor` read natively, and it is a stream — a capture too
big to hold is no longer a capture too big to render. Measured on a
40,000-process trace: 4.83 MB of packets, 1.14 MB gzipped, and bytes on
disk 10,000 slices before the writer closes.

`--format chrome` writes the legacy JSON instead, for `chrome://tracing`
and for a pipeline that already parses it. Both read the same two logs
and align on the same anchor, so the choice is about what will open the
file, not about what is in it.

**When the trace is too big to open** (`UX-430`): Perfetto draws a row
per track, and the process lanes are where that count grows — one per
element plus one per traced pid. Measured on the seeded scale run
(`bga gen-synthetic --seed 1`, 1,202 elements, twelve processes each),
re-measured in round 83, because two earlier rounds published two
different byte figures for this same trace and only one of them can be
current (`UX-578`):

```text
                  tracks   slices     bytes
  both planes     16,832   15,628   491,074
  --planes 1       1,205    1,204    71,752
  --only-element   1,219    1,216    72,694
```

Tracks and slices are exact and repeat; the byte column moves by a few
bytes between runs because the anchor element's name is written into the
trace, so it is quoted to the kilobyte everywhere else.

`--planes 1` leaves the process lanes out; `--only-element` keeps one
element's, and narrows its exec arrows and the concurrency counter with
them, so the lanes and the counter agree about what is being shown. The
byte size never noticed: 491 KB is an eighth of the 4 MiB the handoff
bounds transfer at.

The two planes are aligned on one element that appears in both; without
`--anchor-element` that is the longest-running element **both planes
know** — Plane 2's longest alone can name one Plane 1 never built, and
the merge then refuses a question that should not have been asked.

Without a raw log it renders Plane 1 and **says what is missing** rather
than silently producing half a timeline.

This composes `bga log-to-chrome` and `bga native-to-chrome combined`,
which still work on their own. Feeding either a file with no parseable
trace lines is now a **refusal**, not `Wrote 0 trace events` and exit 0 —
the usual cause is a `plane2.json` report where a raw log belongs. Every
converter's status line goes to stderr; the payload is the file.

## A capture that meets a laptop lid (`UX-185`)

The hook and the spine stamp `CLOCK_MONOTONIC`, which **does not advance
while the machine is suspended**; the Plane 1 wrapper stamps wall clock.
So a suspend mid-capture leaves Plane 2 under-reporting the elements it
crossed and Plane 1 over-reporting them, and nothing about the run looks
wrong.

**Detection is not optional.** Every capture records both clocks at both
ends; wall time running ahead of monotonic time is how long the machine
slept. Past five seconds the run declares itself incomplete, and
`UX-156`'s grammar does the rest — `bga analyze` banners it and `bga
compare` refuses the verdict, with exit 6 under a gate:

```text
This capture spans a suspend: the machine slept for about 45 minutes
while it ran. ... Re-run with `--inhibit`, or on mains power with the
lid open.
```

**Prevention is.** `--inhibit` holds a `systemd-inhibit
--what=sleep:shutdown` lock (and a `gnome-session-inhibit --inhibit idle`
one when present) beside the build, which is not the default because
taking a lock on your power management uninvited is not `bga`'s call:

```bash
bga snapshot --inhibit -- bst build all.bst
```

With neither inhibitor installed, or one that is refused (no session
bus over ssh, say) or gives no answer in 10 s, it says so in one line and
runs anyway.
`bga doctor` warns when the machine has a sleep policy that could fire.

The spans are **not** corrected — which processes were mid-flight at the
suspend is recorded nowhere, so there is nothing to correct them with.
Refusal is the honest output.

## Long reports (`UX-187`)

On a build whose critical path is hundreds of elements, the path alone
used to be **405 of the report's 498 lines** — 81% of it, with every
section a reader acts on below the fold. The list-shaped sections now
render their two ends and fold the middle:

```text
    layer10/mod003.bst                          7.90s (  0.3% of path)
    ... 382 more element(s) (--full-path to print all)
    layer393/mod005.bst                         4.60s (  0.2% of path)
```

A chain's two ends are where an optimizer starts — the root everything
waits on, and the last link before the build finishes — so the middle
is what goes.

| flag | restores |
|---|---|
| `--full-path` | every element of the critical path |
| `--full-sources` | every row of the Shared Sources table |

**Nothing is cut silently**: every elision names its own count and the
flag that undoes it. **JSON never truncates** — the caps are a
text-rendering concern, `--format json` carries the whole thing, and
the `--full-*` flags do not change one byte of it.

## Progress on a long run (`UX-183`)

The phases that take minutes — parsing a 200k-process trace, pairing it,
the census walk, `bst show`, measuring the store — draw a single
self-overwriting line on **stderr**:

```text
  parsing trace: 120000/480000
```

**Only when stderr is a terminal.** Redirect it to a log file or a pipe
and the output is exactly what it was before: `UX-159`'s whole phase
lines, and nothing else. No carriage returns, no partial lines.

**stdout is never touched.** `bga analyze --format json | jq .` produces
the same bytes whether or not anything is being drawn, and there is a
guard asserting exactly that.

Turn it off on a terminal with `BGA_NO_PROGRESS=1`, or
`bga snapshot --no-progress`.

## `bga blast` — what rebuilds if I touch this (`UX-172`)

The blast-radius question from whichever end you have it:

```bash
bga blast https://gitlab.example.com/org/monorepo.git @last   # a repository
bga blast components/lib-a                                    # a path in the project
bga blast lib-a.bst                                           # an element
bga blast gitlab.example.com/org/monorepo --no-cost           # structure only
```

Rebuilt means the element's cache key moves (`UX-3414`): its key holds its
build dependencies and their runtime closure, so a consumer that takes the
target only at runtime waits on it and is not counted.

The run defaults to `@last`. The target is resolved **url, then path,
then element**, and the answer says which reading it used and which
others also matched — a project can name an element after a directory,
and the command picks deterministically rather than silently.

An identity the run's `sources.json` already knows resolves *before*
those heuristics, so the resource cell the `Shared Sources` table
printed can be pasted straight back in (`UX-178`; `UX-192` stopped the
table eliding long identities, which had reopened it).

A **junction** — `junctions/x.bst`, its file `elements/junctions/x.bst`, or
a nested `a.bst:b.bst` — is read before those three: every element behind
its prefix is its source, so the answer is that set plus every element
whose key it moves, the most a bump rebuilds. A path inside a local junction's
checkout is read as the identity the inventory stores for it
(`junctions/x.bst:files/src`), never as "rebuilds nothing" (`UX-1321`).
A top-level element whose name a junction also ships gets one line
naming those namesakes (`UX-2188`).

One file can be several of these at once. With the project beside the run, a path, an element or a junction also gets the
elements whose own files read it, named on their own line, and a file or directory that `project.conf`, a local plugin or
a plugin junction depends on is refused, as `bga churn` refuses it. Reading the files takes about half a second at 1,200 elements.

A file no source stages is looked up in the project beside the run: an
**include** answers with the elements that read it, as the project is now,
and `project.conf` says that it can re-key every element. A run holds neither, so
without the project the answer names `bga churn --diff`; a path that exists
nowhere is reported as not found (`UX-2845`).
Where the project declares options, the answer names the values it read the files under: the build's own `--option` where
the run records them, else `project.conf`'s defaults, with a line saying that another value can give other readers. A project file that could not be read is named there too.

With `--no-cost` and **no snapshot yet**, the graph and the inventory come
from the project itself — `bst show` on `--target`, else the project's
`defaults: targets`, else every element — and the answer says it read the
project, not a run. A project `bst show` cannot load prints `bst`'s error
(`UX-1326`). Where `bst` is not installed, the `.bst` files are read instead,
as `bga churn` reads them, and the answer says that it is an upper bound: what
is behind a junction is neither read nor counted, so a change there counts for
all that uses the junction. What could not be read is named, a source url
written with a variable included, and a junction or file that `project.conf`
itself reads is not judged, as with `bst` (`UX-3451`).

| flag | what it does |
|---|---|
| `--project PATH` | the project a relative path resolves against; defaults to the enclosing BuildStream project |
| `--target ELEMENT` | with `--no-cost` and no snapshot: the element to read the project's graph from (repeatable) |
| `--no-cost` | skip the measured rebuild time. The direct set, the closure and the kind split come from the graph and the inventory alone, which on a project of thousands of elements is the difference between a lookup and a full analysis — **0.10s against 3.22s** on the 1,202-element synthetic run (`UX-182`). The answer then says `Cost: not measured` rather than reporting zero |
| `-f, --format` | `text` or `json` |
| `-o, --output` | write to a file instead of stdout |

**A question, not a gate**: `bga blast` exits 0 on an answer of zero the
same as on an answer of two hundred, and `2` on a name it cannot find
(`UX-2193`). Gating belongs in `bga compare`,
where the refusal grammar already lives.

The work it reports is the **sum of the blast elements' own durations**,
not wall clock — a build with any parallelism completes it in less.

## `bga churn` — how often each element's key changes (`UX-1800`)

`bga blast` says how far a change reaches, never how often one comes. `bga
churn` reads the project's git log and the `.bst` files of the checkout -
no `bst`, no build, no run directory:

```bash
bga churn                                   # the enclosing project, the last 365 days
bga churn PROJECT --since 2025-12-05        # from a date (T00:00:00Z), or a revision (REV..HEAD)
bga churn PROJECT --run @last               # what those changes cost in the last snapshot's build times
bga churn PROJECT --diff HEAD^!             # one commit's re-keyed elements
bga churn PROJECT --diff origin/main...HEAD | xargs -r bst build     # build only what a review re-keys
git -C PROJECT diff --cached --name-only --relative | bga churn PROJECT --diff -
```

**The history.** The first line says how many commits re-keyed an element
and how many re-keyed at least half of them; then the window, what was not
replayed, and the elements edited often and reaching far. Merges are
skipped. A commit that changes `project.conf`, a file it includes,
`project.refs`, `junction.refs`, a local plugin, a plugin junction or over
400 files is counted and set apart.

**`--diff`.** stdout is one element per line, sorted, and nothing else; the
count, the graph and whatever could not be read go to stderr. An empty
answer prints nothing, hence `xargs -r`. A change to `project.conf` or its
includes, `project.refs`, `junction.refs`, a local plugin or a plugin
junction prints **every** element and says so. A range reads tracked files
only: an untracked file is not in it. `REV^!` of a merge compares with its
first parent, of the first commit with nothing, and stderr says which. `-`
takes paths relative to the project or to the git root, quoted as git quotes
them; a path that reads both ways keys both, and stderr counts the ones that
match nothing.

**The graph** is today's, applied to the whole window, read without `bst`:
true `(?)` branches, then `(@)`, then `(<)`, `(>)`, `(=)`, for the
dependencies and sources keys depend on. An include through a junction is
read when the junction's `local` sources hold it, its conditions under that
project's option defaults and the junction's `config: options:`; any other is
named as unreadable. A plugin junction is followed through `link` elements. Options take `project.conf`'s defaults, `arch` the host's,
and `--option NAME VALUE` overrides. A condition it cannot evaluate takes
its branch and is named; nothing in the project is executed. `--target
ELEMENT` (repeatable) counts only that element's closure; by default the
project's `defaults: targets`, else every element. Junction and link
elements never build and are not counted; `x.bst:y` follows `x.bst`, and
this project's `y` when `x` stages this project.

**Quiet couplings (`UX-1806`).** Ties that carry a change further than the
element it was made for, in three shapes: a file several elements read, where
one or two of them reach elements the rest do not; a build tool, named under
`build-depends:`, edited more often than the element it helps build; an element
that needs, at run time, another whose first source is the same repository, as
an interface split from its implementation does by mistake. A tool under a plain
`depends:` is needed at run time too, so only the third shape can name it. Each
is priced by replaying the window with
that one tie cut: a file's widest readers get a copy that never moves again, and
an edge stops carrying what came through it from further up as well. So a saving
is an upper bound and two do not add. A tie that saves little is named with the little it
saves: a bootstrap tool whose runtime twin is itself a build tool, for one. An
edge is judged as written: one that passes through a stack is not followed.
The text shows the top five; `-f json` has them all, with the ties no commit
of the window moved.

**What it costs (`--run`, `UX-1801`).** A replay at the run's build times:
each commit would take the time of the elements it re-keyed, each counted once,
under its widest keyed element; it is not hours anyone spent. The first line
names the run, how much of the window it prices and how many commits were not
judged. Then the costliest widest elements, how many of those that re-key most
are missing for want of a price, the cause classes' share of re-keyed builds and
of priced time, the elements the run did not build, and the run's elements this
checkout does not have. Uids are matched exactly, a junction prefix included; a
pulled or failed build is unpriced, a build measured at 0 s is priced, and
where nothing is measured there is a sentence, not 0 s. Without `--run` the report ends with the class shares in builds.
`--run` prices a window, so it does not go with `--diff`.

A project declares its classes in `project.conf` or a file it includes, first
match wins and the rest is `other`, a name no class may take:

```yaml
variables:
  bga-cause-classes: "interface=linux-headers|glibc;tools=cmake|meson"
```

Without it the name rules are `interface`, `toolchain` and `build tools`, else
`libraries`. A bad entry, or a pattern that runs over 5 s on the element
names, is refused by name.

Every figure is an **upper bound per file**: a comment-only edit counts.
`-f json` is [`churn/v1`](json-contracts.md). Exit 0 on an answer, 2 when
the project, the range or an option cannot be read.

## `bga moves` — which change to the graph to make first (`UX-1815`)

The same replay, asked the other way round: of all the changes to the graph
that some reading proposes, which would have spared the most rebuilds?

```bash
bga moves                                    # ties to cut, from the git log alone, ranked by builds
bga moves PROJECT --run @last                # by that capture's build times, with what it saw opened and compiled
bga moves PROJECT --run @last --pair @prev @last    # and the outputs the last change left unchanged
bga moves PROJECT --cost split 3 --floor 0.02       # a split costs three times the others; stop under 2%
```

**The moves**, and the reading each comes from:

| move | what is done | proposed by |
|---|---|---|
| `decouple` | the widest readers of a shared file get a copy, or an element comes off a build tool | the git log, `bga churn`'s couplings |
| `prune` | a build dependency nobody opened goes | `--run`, captured with `--trace-opens` |
| `split` | headers and `.pc` files get an element of their own, for the consumers that opened nothing else | the same capture |
| `cutoff` | an element's output is pinned by content, so consumers stop at it when it did not move | `--pair`, two captures around a change |
| `recc` | an element's compiles are reused | `--run`: the compiler's share of its CPU |

`weak_edge` and `detach_tests` have no reading yet, and the answer says so
rather than leave them out. So does any reading the command line did not give.

**The order.** The best move is made on paper, everything left is priced again
on the graph it leaves, and so on until nothing clears the floor (1% of what the
window costs, `--floor`). Two moves on one path are like two bridges over one
river: once the first is open, the second saves almost nothing. So `saves` adds
up and `alone` does not, and a move worth it alone that the ones above it made
idle is named as such. `--cost MOVE WEIGHT` divides a kind's gain by what it
costs you to keep; every kind costs 1 until you say.

**By time or by builds.** With a `--run` that measured build times the unit is
time, of the elements that run built and no others; the second line says how
much of the window that is, and moves that would spare unmeasured builds are
listed apart, not ranked as 0. `--by builds` ranks the whole window. `--full-builds
N` also counts what a move takes off the critical path, `N` times, in every time it prints but the cutoff's.

**Early cutoff, not measured.** Apart from the ranking, the answer says what
stopping at an unchanged output could save at the very most: at every element, and at
the ten where it is worth most, each alone and all together. It is a ceiling: it
takes every rebuild that only a dependency caused to come out identical. A `--pair`
says which of them did, for one change, and only those are ranked.

Every gain is the most a move can save, over today's graph. A move that pays
only together with another is not found, and what more elements add to every
`bst` call is not priced ([graph-narrowing.md](../design/graph-narrowing.md#5-scale-the-per-invocation-tax)).
A split assumes no change touches the interface unless `--interface-rate` says
how many do. `-f json` is [`moves/v1`](json-contracts.md#which-change-to-the-graph-first-ux-1815). Exit 0 on an answer, 2
when the project, a capture or an option cannot be read.

## `bga interface-churn` — how often an upstream's headers change (`UX-1804`)

A split pays only while the interface stays the same across most changes. This
reads how often it does, from the source repository itself: commits and trees,
no file content, so a clone without blobs is enough.

```bash
git clone --bare --filter=blob:none https://github.com/gregkh/linux
bga interface-churn linux.git v6.18..v6.18.41 'include/uapi/**' Makefile
```

```text
81 of 10,600 commits in v6.18..v6.18.41 changed an interface file (0.8%), and 41 of 41 releases did (100.0%).
Without the version stamps: 28 commits (0.3%) and 15 releases (36.6%).
An upper bound per file: a comment-only edit counts.

Version stamp: Makefile changed at every release (41 of 41).
```

A file that changed at **every** release is a version stamp: its bytes move
with the version number, whatever its declarations do, so an interface that
holds it never stays the same. A release is a tag in the range, compared with
the nearest release it descends from; `--release-tags 'v*'` keeps other tags out.
With one release compared any changed file reads as a stamp, and the answer
says to start earlier. Globs are from the top of the repository, `*` stays in a
directory and `**` crosses them. A glob that matches nothing is named: a header
the build generates is not in the tree.

The last line gives the figure `--interface-rate` takes, in `bga whatif --split`
and `bga moves`: the commit share for an element that follows the repository's
commits, the release share for one pinned to its releases. `-f json` is
[`interface-churn/v1`](json-contracts.md#how-often-an-upstreams-interface-changes-ux-1804).
Exit 0 on an answer, 2 when the repository, the range or a tag cannot be read.

## `bga compare` — Run-to-Run Comparison

Not a spec-mandated command (`UX-1`) - compares a baseline run against a candidate run and reports signed deltas in certified floors, efficiency score, and attribution, plus a verdict:

```bash
bga compare /path/to/before-run /path/to/after-run
bga compare /path/to/before-run /path/to/after-run --format json | jq '.verdict'
```

The verdict is one of `improved`/`regressed`/`no significant change`/`within the baseline set's own observed range` (`UX-170` — outside the band, but a duration the baseline runs themselves reached, so not evidence of a change)/`no change beyond host speed` (`UX-1579` — the hosts differ and the total sits where the median element ratio puts it; `UX-2850`, where the total is not clear of what the elements that kept their cache key did on their own and the changed ones do not settle it (`UX-3425`), or where `--discount-shift=always` asked)/`different work` (`UX-1323` — the runs built different element sets and no element present in both moved past the threshold, so the total moved only through work one run did; a line names each side's elements, and the exit code is no-change's; the gates still read the total, so `--fail-on-regression` fails a slower different-work pair; or, `UX-3621`, one run took stored output for elements that the other built and [the range](#elements-one-build-reused) names no direction, which that gate passes and says so)/`not comparable (baseline has no measurable duration)` (a >=1% change in total build duration, relative to the baseline, is the significance threshold, or the noise band where one was measured; both are read [with the machine's part taken out](#the-verdict-can-differ-from-the-totals-sign)), always followed by an explicit caveat naming its cause when either run's confidence is below the "high" band, the two runs were measured on different hosts, or they declare different build classes (`UX-1403`; `low_confidence_reasons` in `--format json` names which), and a **refusal** (`UX-78`) when the two runs are not comparable at all — either their graphs share fewer than half their element UIDs (they may not even be the same project) or one is a caches-off run and the other incremental (that refusal adds a `Next:` line: the `bga compare` of the newest earlier stored run of the candidate's mode that is complete and pairs with it, else why the stored one cannot, and the capture that makes one with the recorded `bst` argv (`--fresh-cache` for a full run); a candidate that did not complete is given no comparison, `UX-3224`). A refusal prints the failing check to stderr, prints no comparison, and exits **6** — deliberately not 4 or 5, so a CI job keying on the gates cannot read a wrong-artifact-path bug as a regression. `--allow-mismatch` restores the older behaviour: the warning is printed above the comparison and the exit code is the gates' own. Otherwise the exit code is 0 for a successful comparison regardless of verdict — comparing is not itself a failure condition. `--capacity`, if given, applies symmetrically to both runs.

#### The verdict can differ from the total's sign

Where a ratio stands for the machine, the candidate's total is divided by it before the threshold is read, so the verdict can say
the opposite of the total's own change. The printed durations stay as measured, and the line under the verdict gives both ratios. On two
hosts that ratio is the median element's (`UX-1579`), unless five or more elements kept their cache key and the settings match; with
fewer than five elements of a second or more, nothing is taken out. Here four elements of six ran in 0.88 of their time and two took 1.24:

```text
Verdict: REGRESSED
  the hosts differ; total x1.000, median element x0.880 - 2.88s slower than the median predicts
  Not a verdict, for reference only: total duration +0.00s, +0.0%, 24.00s -> 24.00s
```

**`--fail-on-regression` does not take the median out unless `--discount-shift` is passed.** With `--allow-cross-host` alone, the pair above
passes the gate, and a build that is only 15% slower throughout fails it under `no change beyond host speed`. With `--discount-shift=proven` beside
it the gate follows the verdict in both. Where unchanged elements measured the machine it follows without being asked ([below](#machine-or-change---discount-shift)).

**`@class` as BASELINE** (`UX-4020`) is the newest earlier run that the candidate can be judged by: it finished, and is of the
candidate's own build class, kind (full or incremental) and host. One slower than the band that the others of its class draw is passed over
where a faster one built all that it did (`UX-4160`): beside it a slow change run again is no slower. `@prev` is the run before, whatever became of it. The run comes from
the candidate's store, or from `--bundles DIR`, and stderr names it with what was passed over. With none, exit `8`.
`--band-from-class` draws its members by the same rule ([which builds count](ci-comment.md#which-earlier-builds-count)):

```bash
bga compare @class @last --band-from-class --fail-on-regression
```

`--elements-from-class [N]` (`UX-4143`) judges the build by the time of each element it built, against that element's own times in the last N
builds of the class (15 by default, 10 at least) with the machine's speed taken out. It is for a class whose builds build different elements, as reviews do. `--fail-on-regression` then
exits `4` when they together took over 1.10 times the CPU time that their history predicts (`UX-4221`), or 1.15 times the time by the clock where this build or
its history has no CPU times (`--regression-threshold PCT` states another limit), and
the total is judged only by a band of builds that built the same elements, so `--baseline-run` is refused beside it (exit `1`). [How it judges, and what it cannot see](ci-comment.md#judged-by-what-it-built).

`--band-k K` sets the noise band's width in scaled-MAD units; `bga baseline --band-k K` passes it through to this compare.

Without `--baseline-run` or `--band-from-class`, two runs are judged on a fixed 1% and no store is read. The `Next:`
step passes neither: a store's earlier runs are other versions of the project, not its noise (`UX-3416`). Where every
element of either run, short ones too, is in both with the same cache key and the settings match, an `improved` or
`regressed` verdict says under it that the project did not change.

#### Machine or change: `--discount-shift`

A slower machine makes every element slower by the same ratio. So does a compiler flag that reaches everything, and
durations alone cannot tell the two apart. Cache keys can: an element with the same key in both runs had the same
inputs, so what it moved the change did not do (`UX-2850`).

| mode | the total is judged after taking out | use it when |
|---|---|---|
| `proven` (the default) | what the same-key elements moved, over five or more of them, at both ends of its range | you do not know, or in a script |
| `always` | the shift the slowest elements share, `element_deltas.even_shift_ratio` | you know the change is local to a few elements |
| `never` | nothing | you test a flag, a toolchain or a machine, so the shared shift is the answer |

```bash
bga compare before/run after/run --discount-shift=always
```

Under `proven` the same-key elements give a range, not a number (`UX-3415`). The ratio R is their summed candidate time
over their summed baseline, so a long element weighs what it takes, and the range is R +/- 3 standard errors. Those are
the elements' scatter round R, sqrt(n/(n-1) x sum((c - R x b)^2)) / sum(b), and, added in quadrature, rounding: each
time within 50 ms above a whole second carries 1 s / sqrt(12), and rounding is never counted as more than |R - 1|, the
movement seen. The total is judged at both ends, and reads `improved` or `regressed` only when both ends say so;
otherwise the changed elements are asked (below), and where they do not settle it no direction is claimed and the line says
what the unchanged elements and the build took. A noisy group, or one of short elements, can hide a large change. Elements of one
size that all read the same leave no rounding to allow for, so a change under a second in the rest can read as a
direction. `never` judges the total alone.

**The changed elements are judged by themselves** (`UX-3425`), for a few of them are a few percent of a large build's total. The
timed elements whose cache key moved have a summed time; R predicts it, and a line under the verdict says how far beyond that
they ran and how sure it is:

```text
the 10 timed elements with a new cache key took 25% longer than the unchanged ones predict (18% to 32% longer with noise), 37.1s in all
the 3 timed elements with a new cache key took 4% longer than the unchanged ones predict, inside their noise: a change under about 9% would not show in them
```

The noise is the unchanged elements' scatter carried to the changed ones' lengths, or what whole-second times round off if that is more,
3 standard errors, wider where few measured it; a movement under 1% is never named. Where the total's two ends disagree, the changed elements
settle it: named on the side that the total with R taken out is on, and where the recorded schedule, timed again without their change, shows that they made at least half of its movement, they
make that side the verdict; an element that grew beside the critical path and held nothing up does not (`UX-3601`). They do not where the runs are from two hosts, for unlike processors slow one kind of element more than another. A change that slowed ten elements of 300 is so named under a verdict of no
significant change: the build did not get longer. Elements that only one run built are not in it.

Nothing is taken out where fewer than five timed elements kept their key, where all of them did, where the
runs' builders or max-jobs differ or are not recorded, or where both ends of the range are within 1% of x1.0. The verdict
is then the total's, and a line gives the shared shift and the reason. Runs from two hosts are read the same way (`UX-3560`; there
elements that all kept their key measure the two machines); where fewer than five kept it, or the settings differ, against the median
element ratio, unless `never` is passed. **`--fail-on-regression` reads the same thing** (`UX-3424`): where the same-key elements measured the
machine it fails a total that is over the threshold with R taken out, and either still over 1% (or a smaller threshold) with the high end of
the range taken out, or with the changed elements named slower. With no baseline set and the default threshold that is what the verdict calls `regressed`; with
`--band-from-class` it fails what is outside the band at the high end, though an earlier build of the class took as long where one in the band built all of the same elements (`UX-4160`), or at R with the changed elements named slower. Where every element of the project kept its cache key, five or
more were timed and the candidate built nothing more, it passes: no change made that build slower. When it passes a total that is over the
limit alone it says so on stderr, with the range. The even shift of `always` reaches a gate only when it is passed, and
`--discount-shift=never` gates the total alone.

Of 300 simulated pairs whose change did nothing, on a host 15% slower, none fails at a threshold of 5%; the total alone failed all 300.
At the default 1%, on equal hosts, by the total alone and now: +25% on five elements of 35 failed in 75% and 71% of pairs, on five of 65 that
take about 3 s in 66% and 43%, and builds whose change did nothing in 25% and none. The price is what is left inside the noise: with 2% of it per element
+10% on the five of 35 failed in 57% and 31%, and with 5% and far outliers +25% in 63% and 34%. One unchanged element that swings widely widens the
range and hides more.
`--format json` carries the decision as `shift_discount`: `mode`, `judges_gate` (the gate takes it out too), `basis`
(`same-key`, `all-elements` or `other-host`), `ratio`, `ratio_low` and `ratio_high` (its range, `same-key` only),
`withheld` (why nothing was taken out), `rekeyed` (the changed elements by themselves: `n`, `ratio`, `ratio_low`, `ratio_high`,
`beyond_us`, `wall_us` (how much longer they made the build, by the recorded schedule), `moved` and `settles`), and the control group as
`same_key_ratio`, `same_key_min`, `same_key_max` and `same_key_n` of the `timed_n` elements of 1 s or more. `even_shift_n` counts the slowest elements, those
that together hold nine tenths of the time.

### Elements one build reused

An element whose commands an action cache answered ([`bga reuse`](#bga-reuse), or BuildStream's own remote execution) takes seconds,
whatever it costs to build. Where that is so in one run and not in the other, its missing time would read as a speedup, and hide a slowdown
elsewhere. Such an element is set aside (`UX-3621`): it has no delta and is not among the unchanged or the changed elements above.

What the build would have taken with those elements built was not measured, so `bga compare` gives a range and not a figure: at the least the
measured time, and at the most that and what they took in the other run. A slowdown or a speedup is named only where the whole range says so, and
`--fail-on-regression` fails only on such a slowdown:

```text
Verdict: DIFFERENT WORK  (One run took stored output for elements that the other built, and what that saved is not known closely enough to name a direction)
  the candidate took stored output for 2 elements that the baseline built: a.bst, b.bst; with them built, the candidate's 144.0s would be up to 220.0s
```

A gate that passes such a pair says on stderr, and in the CI comment, what it cannot rule out: `Regression gate passed, but one run took stored output for elements the other
built, so it cannot rule out a slowdown of up to 22%.` Where the gate takes the machine's part out of the total, so does this figure. **The more was reused, the wider the range.** On two freedesktop-sdk updates with half and three
quarters of the work reused, it named no direction. The changed elements' own times are still listed. To judge the whole build, compare two runs without
`bga reuse`, or two that reused the same elements. The most is reached only where nothing ran beside the added work; elements that then share the
machine with it can take longer than they did, which the range does not count.

**An element that only one run has** (`UX-3622`), such as one that a change adds and another build has already stored, has no time in the other run to
set against it. What building it takes is not known, so it widens no range: the report, the CI comment and the page name it, and a gate that passes says so, with the
exit code unchanged. An element that the baseline took from a cache and that the candidate, still having it, did not need to build is not named:

```text
1 gate passed (regression), but the candidate took stored output for 1 element that the baseline did not build, so its build time is in no total: new.bst.
```

`--format json` lists these as `reused_alone`. To judge such a change, build it once without `bga reuse`.

`--format json` has the elements of the range as `reused`; `candidate.total_duration_us` stays what was measured. The floors, the attribution and `--min-efficiency` read each
run as it was; `--fail-on-efficiency-regression` is not applied, and says so, since an answered element keeps no builder busy. A capture from before this
was recorded says nothing of it.

- **An element answered in part keeps its row.** BuildStream runs a dependency's integration commands before the element's own, so the first may be
  answered and the second run. How long the answered ones took is not recorded, so its whole time in the other run widens the range. It is set aside only
  where the candidate skipped more and was over a tenth faster.
- **Build logs that cannot be read** in a build that asked an action cache: the pair is `not comparable`, since an answer may be unseen.
- **The noise band** takes only baseline runs that reused the same commands as the baseline, and says how many it left out
  (`baseline_band_skipped_for_reuse`). Where that leaves `--band-from-class` fewer than three, it refuses (exit 8). A baseline that reused what the candidate built is judged without a band,
  and `--band-from-class` refuses that too. Elements that either run reused say nothing of the machine's speed.

### CI Regression Gate (`--fail-on-regression`)

Not spec-mandated (`UX-3`) - opt-in gating mode for a CI pipeline that wants to actually *fail* on a genuine regression, not just report it:

```bash
bga compare /path/to/baseline-run /path/to/candidate-run --fail-on-regression
```

Exits `4` (a distinct code from 1/2/3, which all mean "`bga` itself failed" - see Exit Codes below) when the candidate run's real total duration (Part 4.3) regressed beyond the threshold - by default, the same >=1% significance rule the verdict uses **when no baseline set was supplied**. With `--baseline-run`s the two can diverge deliberately (`UX-180`): the verdict is judged against the noise band, and `UX-170`'s disputed region withholds a verdict the gate would still fail on. Neither is silent — the report names the rule it applied, and a pipeline that wants the band's judgement should read `verdict`, not only the exit code. What unchanged elements show the machine did is taken out first ([`--discount-shift`](#machine-or-change---discount-shift)). Override the threshold with `--regression-threshold PCT` (e.g. `--regression-threshold 5` to only fail on a regression of 5% or more). `total_duration_us` is the one gating metric of a comparison of two builds; `--elements-from-class` adds a second reading, of the elements against their own history, with a limit of its own (`UX-4143`).

`--format ci-comment` renders the same verdict as markdown for a pull-request comment — the band verdict, every gate with a one-sentence reason, the elements that are new since the baseline or moved onto the critical path (paths are compared only where the two runs built the same elements, `UX-4380`), and (with `--native-report`) which of their declared dependencies nothing read. Render-only: no number in it is computed there, and the gate verdicts come from the same predicates the exit code does. See [`ci-comment.md`](ci-comment.md) for the worked GitHub Actions wiring.

A refused comparison (`--allow-mismatch` not given, exit 6) is checked before any gate, since "these runs are not comparable" is not a verdict about the build. Two hosts or two build classes refuse the gate with exit 6 unless `--allow-cross-host` or `--blend` is passed. A low-confidence comparison (either run's confidence below the "high" band; `UX-1403`) **fails open**: exits `0` with a warning printed to stderr, rather than blocking a pipeline on a possibly-noisy signal. With `--elements-from-class` a low confidence of the baseline alone does not stop the element gate, which does not read the baseline (`UX-4341`). A flag that accepts two hosts or two classes accepts the low confidence that comes with them, so the gates run (`UX-3560`). The comparison report itself is always printed to stdout/`--output` regardless of the gate outcome, so a failing pipeline still shows *why*.

Worked GitHub Actions example - extract two runs and gate on the comparison:

```yaml
- name: Extract baseline and candidate runs
  run: |
    bga extract "$PROJ" baseline-build.log runs/baseline
    bga extract "$PROJ" candidate-build.log runs/candidate

- name: Fail if the candidate build regressed
  run: |
    bga compare runs/baseline runs/candidate --fail-on-regression
```

The job fails (exit `4`) only on a real, high-confidence regression; a genuine improvement, a change within tolerance, or a low-confidence comparison all let the job continue.

Pass `--fail-on-low-confidence` (`UX-40`) to treat "this comparison was too low-confidence to gate on" as a failure rather than failing open - a gate that silently stops gating still reports green, and some pipelines would rather see that.

### CI Efficiency Gate (`--fail-on-efficiency-regression`, `--min-efficiency`)

Not spec-mandated (`UX-39`). The duration gate above answers *"did the build get slower"*. That is the wrong question when a project is legitimately growing: adding three new elements makes the build slower, and a duration gate cannot tell that apart from a real regression. The question a build owner actually wants gated is **"adding work is allowed; adding work *inefficiently* is not."**

```bash
# fail if the build became meaningfully less efficient than the baseline
bga compare runs/baseline runs/candidate --fail-on-efficiency-regression

# ...or state an absolute floor, with no baseline needed at all
bga compare runs/baseline runs/candidate --min-efficiency 0.45
```

Exits `5` - a code distinct from `4`, so a pipeline can warn on "slower" and fail on "less efficient", or vice versa. Gates on **Dispatch Occupancy** (`floors.occupancy_share`, `UX-27`), which is invariant to how much work the build does: adding well-parallelized elements barely moves it, adding serialized ones moves it sharply. It is judged only between two runs that built the same elements (`UX-4142`): where what one alone built, and the other's project still has, is over 1% of a run's work, it is `NOT APPLIED`. An element that joined or left the project still counts.

Real, measured illustration on one project (`examples/06-macro-micro-optimization`), same runner, read before the duration gate took the machine's part out (`UX-3424`):

| change | wall-clock | duration gate | Dispatch Occupancy | efficiency gate |
|---|---|---|---|---|
| two more fan-out libraries added | 25.98s → 26.64s (+2.5%) | **fails** (exit 4) | 60.0% → 73.8% | passes |
| graph serialized + one element pinned to `-j1` | 27.50s → 39.57s | fails | 63.0% → 27.8% | **fails** (exit 5) |
| `--builders 8 --max-jobs 8` on a 4-core host | 27.50s → 32.66s | fails | 63.0% → 48.6% | **fails** (exit 5) |
| nothing changed (repeat capture) | 25.98s → 24.07s | fired on ±1% noise; passes since `UX-3424`, every element having kept its cache key | 60.0% → 59.0% | passes |

Two knobs:

- `--max-efficiency-drop PP` - how many **percentage points** of occupancy may be lost before failing. Default `5.0`, derived rather than guessed: three repeat captures of an unchanged project on one real runner spread **1.0pp** of occupancy (and 7.4% of wall-clock, which is why the duration gate's own 1% default fired on noise until `UX-3424`). Re-derive it the same way on your own runner rather than trusting the default.
- `--min-efficiency RATIO` - an absolute floor (`0.0`-`1.0`) on the candidate run's own occupancy, consulting no baseline. This is what makes *"we accept 55%, we do not accept 30%"* expressible on a first run, and what stops a slow drift that no single delta ever trips. No default: what counts as acceptable is a statement about your project, not a universal constant.

The efficiency gate inherits the same low-confidence fail-open rule as the duration gate, and the same `--fail-on-low-confidence` opt-out.

### What each flag does, in full

Each command's `--help` gives a flag one line; this is the whole entry. `bga capture run --help` ends with the four flags `bga` strips before the tracer parses (`CAPTURE_RUN_BGA_FLAGS`, `bga/cli.py`):

- `bga sweep --calibration-dir DIR` (`UX-14` tier 2) — replaces the sweep's fixed-duration model with a contention-aware one calibrated from real runs in `DIR`. Without it the sweep's own caveat applies: the predicted curve is a shape, not a runtime prediction, because the replay model does not know about CPU, but for the wait for a core that `--plane2` takes off below the run's own builders (`UX-1405`).
- `bga capture run --diagnose` / `--no-inject` (`UX-146`) — what the bwrap shim received and what it exec'd, one JSON line per sandbox, written as `<output>.diagnostics.jsonl` with a summary that **leads with the invocation count**. Zero means the `$PATH` shadow never reached `buildbox-run` and the build ran unmodified, which is a different problem from a sandbox that failed; the two are otherwise the same silence. `--no-inject` runs the build with the shim installed and injecting nothing — it captures nothing and says so, and exists to bisect the argv rewrite against the shadowing itself. Both are on `bga snapshot` too, and neither is sticky.
- `bga capture run --invocation-log PATH` / `--argv-log PATH` / `--raw-log PATH` / `--cpu-samples PATH` — where Plane 2 writes its own capture logs; the CPU samples are scratch unless named (`UX-1681`). A samples file, `--host-samples` too, that the disk refuses is named on stderr and in `lost_records`, and a finished build then exits 1; an old file it could not open is removed where it may be and never read as this build's (`UX-2633`, `UX-2684`). A FIFO there has 2 s to be opened by a reader, two that nobody opens 2 s together, and its reader 2 s to take each row; after that it is refused the same way (`UX-3772`). No file an earlier capture left at any of these paths is touched until this one is about to start its build; from then on each holds this build's rows, or is gone when it wrote none, as an all-cached build writes no invocation row (`UX-2803`, `UX-2802`). While the build runs, what an earlier capture left at each name this one uses, its report, run directory files and sidecars included, stands beside it as `<name>.bga-earlier`: back at its name when no build began, gone once this capture has ended. A capture that was killed leaves them there, and so does a script in which no build was seen but which wrote files of its own, saying so on stderr. So a script that reads the last report before its `bst build` reads it there. An earlier log is emptied instead, and named on stderr, where the disk has less than twice its size free; a file that is the caller's own output (`--wrapped-log /dev/stdout >> ci.log`) is never moved. A second capture that names a file of one still running exits 1 before its build (`UX-3752`). `--invocation-log` defaults to a path beside the report (`UX-80`); `--no-invocation-log` turns it off.
- `bga capture run --jobserver auto|N|off` (`UX-679`'s spike, `UX-851`'s mode; default `off`) — runs a GNU jobserver outside every sandbox and binds its FIFO into each one via the shim, so `make`/`cmake`'s Makefiles generator can join it instead of each sandbox believing it owns `N` cores alone. `N` binds that many tokens and is a positive integer: `0` or a negative width exits 2 before anything runs (`UX-1465`; `0` once meant `off`), the tracer's parser saying `'0' is not a width the pool can honour (a positive integer)` and `bga snapshot` `'0': a width the pool cannot honour (use off, auto or a positive integer)`; `auto` sizes the pool to the CPUs the build may use (`UX-2252`) minus BuildStream's own `--builders` in the wrapped command (or minus 1 when that is not named), floored at 1 — `bga` resolves `auto`/`off` to the tracer's own `--jobserver N`/absent before dispatching, so the tracer's own `--jobserver` takes only the integer; its help line names `auto|N|off`. One element can be kept out or given another style: [`jobserver.md`](jobserver.md#one-element-not-the-whole-build) names every switch. Recorded in the report as `jobserver`, and in the snapshot's `run_instance.jobserver` (below) as the mode actually used. The report also carries `cache_key_set`, a hash of one pre-build `bst show --format '%{name} %{full-key}'`, comparable against a later capture's own field — `bst show` reads the same key with or without the mode, because the shim's injection never passes through BuildStream's own environment composition (`UX-844`); a custom plugin whose own `environment:` declares `JOBS` or `MAKEFLAGS` must nocache them (`environment-nocache`) to keep that promise for itself, the way the shipped kinds already do. A manual-kind recipe that spends BuildStream's own composed `JOBS` (a `cmake --build … ${JOBS}` call inside a `manual` element, say) joins the jobserver too, whatever its kind - `JOBS` set is the recipe's own promise to spend it (`UX-859`). The per-kind table's own read (`bst show --format '%{name} %{kind}'`) carries every global option the wrapped command gave `bst` - `-o`, `--config`, `--directory` included - and on any failure writes `kinds_read.json` beside `element_kinds.json` naming the argv, the exit status and why (`UX-870`).
- `bga capture run --jobserver-auth fd|fifo|auto` (`UX-841`, `UX-876`; default `auto`) — the `--jobserver-auth` style handed to `make`: `auto` always resolves to `fd`, accepted by every GNU Make from 4.2 up, because a recipe can invoke a make below 4.4 by absolute path from inside its own sandbox and there is no way to know that ahead of the build — except that a make or autotools element whose own sandbox `make --version` reads GNU Make 4.4 or newer is handed the FIFO's path (`UX-1862`): make 4.4 hands a recipe line without `+` `--jobserver-auth=-2,-2` under an fd pair, so a wrapped link there ran on its implicit token; an explicit `fd` keeps the pair. `fifo` is the opt-in, for an operator whose whole sandbox toolchain is known to be GNU Make 4.4 or newer (`UX-874` narrows an explicit `fifo` to `fd` per element when the sandbox make it actually runs is older). Recorded in the report as `jobserver_auth`. For the cmake/meson, manual-with-`JOBS`, cargo and `pyproject` elements whose own `MAKEFLAGS` an *unwrapped* native jobserver client reads directly — `gcc -flto`'s lto-wrapper, cargo — a resolved `fd` auth is normalized to a path-based `fifo:`: a raw fd is only valid for a direct child, and the compiler's lto-wrapper is a deep grandchild that cannot use it (`UX-878`, GCC-13 ICE `opts-common.cc:2123`). When a sub-4.4 make shares the recipe and would reject `fifo:` too, what happens next depends on the policy (`UX-913`): a **cmake/meson** element keeps its raw `fd` — its MAKEFLAGS consumer is `make` itself, a direct child — and an element that also drives LTO takes the per-element `flto` override to put `UX-880`'s GCC-driver shims on `PATH`, which are not mounted by default because they shadow the staged `cc`/`gcc` with a script a minimal sandbox cannot source; `jobs_env`, cargo and `pyproject` (`UX-3064`), which have no shim between the client and `MAKEFLAGS`, are dropped entirely and the recipe's own `-jN` stands.
- `bga capture run --jobserver` (with the jobserver active): a one-line preflight note to stderr for every element that is both on a sub-4.4 sandbox make and one of the compiler-driving kinds `UX-878`'s scrub above narrows (cmake/meson, `jobs_env`, cargo, `pyproject`, `declared_env` and the ninja rows). A dropped element reads `Warning: <element> scrubbed to recipe -jN (sandbox make <4.4); move it to make >=4.4 for fifo pool-fill, or force fd/flto (UX-879/880)`; a cmake/meson element, which `UX-913` keeps, reads `Note: <element> keeps its jobserver auth (sandbox make <4.4, cmake_meson); make reads the fd directly. An element that also drives LTO needs the flto override (UX-913)` — silence would leave a reader unable to tell an engaged mode from a warning that stopped firing. Reads the make each sandbox's own decision row names, never re-probes; each line once (`UX-883`, `UX-3360`).
- `bga capture run --jobserver-auth-override 'fd:<glob>[,<glob>] fifo:<glob> off:<glob> flto:<glob>'` (`UX-879`, `flto` added `UX-880`; repeatable, or one value with space-separated groups; an `@PATH` word reads groups from a file, `UX-1312`: one `style:glob[,glob ...]` per line, globs comma- or whitespace-separated, blank lines and `#` comments skipped, resolved against the cwd (a whole value naming a file may hold spaces), mixable with inline groups; a missing file or a style outside the four exits 2 naming `PATH:LINE`; `bga snapshot` takes it too and, like every per-capture flag, does not store it in `.bga/config`) — a per-element override of the style above, resolved by the shim against the element name (`fnmatch`) and taking precedence over the auto/`compiler_safe` decision: `fd` forces the raw, pre-`compiler_safe` auth (no fifo rewrite, no scrub); `fifo` forces the `fifo:` path; `off` scrubs (no `--jobserver-auth`, no wrapper mount, `JOBS` left alone so the recipe's own `-jN` stands); `flto` keeps the raw `fd` auth like `fd` does (`make` still fills the pool) **and** mounts a reference GCC-driver shim (`gcc`/`g++`/`cc`/`c++`) ahead of `PATH` — the shim strips `--jobserver-auth=…` from the `MAKEFLAGS` it hands the real compiler unconditionally, and only when `-flto`/`-flto=jobserver`/`-flto=auto` is already in argv, rewrites it to a static `-flto=$BST_TRACE_LTO_CAP` lto-wrapper can honour without a jobserver; a non-LTO invocation's argv is untouched. First matching glob wins. Translated to `BST_TRACE_JOBSERVER_AUTH_MAP` before the tracer ever sees it, same channel as `--jobserver`'s own `auto`/`N`/`off` resolution. **Caveat**: forcing plain `fd` (not `flto`) on an element that does LTO will still hit the GCC-13 ICE `compiler_safe` exists to avoid — use `flto` for an LTO element on a make ≤4.2.1, `off` for one the shim's static cap is not wanted for.
- `public: { bga: { jobserver-auth: fd|fifo|off|flto } }` (`UX-882`) — an element annotation naming the same four styles, version-controlled in the project instead of the operator's command line. Read from the `%{public}` field of the tracer's one RS/US-delimited `bst show` (`UX-1011` folded the separate call into it) into `BST_TRACE_ELEMENT_AUTH_MAP`. Resolved **after** `--jobserver-auth-override` and before auto — a run's own override still wins over a committed default, and an element with neither falls through to auto unchanged. Advisory input, not a versioned contract: no `bga.contracts` id, no `specification.md` edit; a malformed or absent `public:` block is silently no annotation, never a build failure.
- `bga capture run --model-manifest PATH` and `--model-no-hook` (`UX-2273`, hidden from `--help`: a lab flag, not a capture's) — read a modelled capture's cores, pressure and memory from the meter whose manifest is PATH instead of the host; the output and every log name carry `.modelled.`, the JSON is wrapped, and the pool's width is the manifest's N (a typed `--jobserver-capacity` other than N exits 2). Without the flag a `.modelled.` name exits 2. `--model-no-hook` drops the hook from `LD_PRELOAD` and is refused where a controller runs.
- `PYTHONPATH=. python3 tools/vcpu/lab.py TOPO_DIR --out DIR ... --acct` (`UX-2277`; off by default) — opt-in BSD process accounting for the lab's per-tool cost table. `--acct` is an explicit takeover of the host's process accounting, by design: the lab owns acct for the run (any accton already on, an admin's included, is replaced; lab.json says `acct: taken over` when a known pacct was growing) and leaves it off after; a live lab holding `/run/bga-lab/acct.lock` makes the run `no acct: busy` and gross. Without it the host's acct state is untouched (a root start only turns off a dead lab's own, named by its owner record) and the table prints the hook's gross rows labelled `acct not requested`.
- `bga capture run --lto-cap N` (`UX-880`) — the static `-flto=N` cap the `flto` override's GCC-driver shim rewrites an already-present `-flto` to; default `nproc`, read inside the shim itself. Sets `BST_TRACE_LTO_CAP`, translated before the tracer ever sees the flag.
- `bga capture run --wrapper-dir PATH` / `--wrapper-dir-mode augment|replace` (`UX-881`; default `augment`) — an operator's own wrapper directory, for a custom-prefix toolchain invoked by absolute path or via `toolchain.cmake`'s `CMAKE_C_COMPILER`, which PATH-shadowing cannot reach and which `bga`'s own shipped shims (`tools/jobserver/client/wrappers/`) cannot be edited to add. The directory must satisfy `docs/guides/wrapper-contract.md`'s published contract (`_common.sh`'s `bga_run_wrapped <flag_style> "$@"` entry point). `augment` mounts the operator's directory ahead of the shipped one on `PATH` — the shipped `ninja`/`ld.lld`/… coverage stays; `replace` mounts only the operator's directory, dropping the shipped shims and the shipped `flto/` subdir entirely. Sets `BST_TRACE_WRAPPER_DIR_OVERRIDE`/`BST_TRACE_WRAPPER_MODE`, translated before the tracer ever sees either flag.
- `bga capture run --jobserver-pool fixed|dynamic` (`UX-845`; default `dynamic`) — dynamic runs a `PoolController` daemon that writes or withdraws a token every 250ms from `cpu_busy_cores` and, where present, `/proc/pressure/cpu`'s `some avg10`, rather than leaving the pool at its static seed; `fixed` is `UX-679`/`UX-841`'s prior behaviour. It reads memory too: `/proc/pressure/memory`, and without `--plan` the running jobs' RSS against what is free. No token is added that would not fit, and one is taken back when what runs does not ([when memory is short](jobserver.md#when-memory-is-short)). Recorded in the report as `jobserver_pool`. With `--plan` the report's `jobserver_pool.memory` block (`UX-850`) counts the grants the broker withheld because `MemAvailable` fell under the element's planned peak RSS times the tokens it would hold (`withheld`), whether `/proc/pressure/memory` was present, and the tokens the pool withdrew on its `some avg10` over the same bound the CPU one uses (`psi_memory_withdraws`); an unreadable `/proc/meminfo` withholds nothing. At stop the controller, and the broker after it, append one `final` ledger row; the report carries it as `jobserver_pool.conservation` (`balanced`: the vault's readable tokens plus those lent to proxies plus outstanding wrapper holders equal the pool and no token was minted (`surplus` 0), each number beside it; an exited element's refund the vault refused, or a token the broker read and could not write back, is `debt`, retried every broker tick, and never reads balanced while unpaid; at stop the broker drains every proxy still lent, a sandbox whose `.done` marker was never written, so a token still `lent` at the final row reads unbalanced too; `null` with no row; a `null` verdict in a row always names its `unknown` reason, one of the [protocol's table](../design/jobserver-protocol.md#what-unknown-means), a build a signal ended with tokens still held (`UX-2654`) among them) and `jobserver_pool.leaks_by_cause` (`sandbox_exit`, `wrapper_audit`, `drain_back` tokens) (`UX-1462`). Beside them, `jobserver_pool.token_seconds` estimates from the vault's readable count at each tick, never the controller's `pool`: `idle_token_s` the tokens unread at both ends of an interval times its length, `vault_empty_s` the seconds of intervals with none readable at either end, and `sampled_s` the span read. Both are endpoint estimates: what happens between two samples is unobserved, so every token borrowed and returned within one interval reads idle, and an interval empty in its middle but not at its ends reads not empty - neither figure bounds the true one. Who waits on an empty vault is not observed either, so a saturated build with every token held reads empty too; `vault_empty_s` is never a measure of starvation (`UX-1463`). `jobserver_pool.tickets_booked` is the controller's own count of scheduler-spent withdraw tickets, read off its last `final` row so a refused ticket row never undercounts it; `null` when no ticket FIFO was opened (`--bst-patch` off) or no controller final row landed - unmeasured, never 0; after an `OSError` on the ticket FIFO the count is a lower bound (at most one ticket unbooked) (`UX-2356`). Every other `jobserver*` key, its unit and what an empty value means: [the jobserver guide](jobserver.md#where-the-pools-own-numbers-are).
- `bga capture run --bst-patch jobserver` and `bga snapshot --bst-patch jobserver` (`UX-2212`; default off) — run `bst` through `tools/jobserver/bst_patch.py` in the interpreter of its own pip console script, so BuildStream's `builders` can draw from the pool; stock `bst` runs without it. It hashes the source of the 29 BuildStream functions it reads or replaces against the sources read from pip 2.8.0, 2.8.1 and 2.8.2 and exits 2 naming the first that moved, patching nothing. Refused, exit 2, nothing captured: `--jobserver` off, `--jobserver-pool fixed`, `--plan`, a `/proc` that is not this pid namespace's (`UX-2220`), a command that is not `bst`, and a `bst` that is not a pip console script (a shell or nix wrapper: name the venv's `bin/bst` after `--`). Named once in `capture run --help`'s epilog, and not in `snapshot --help` (at its cap); [the jobserver guide](jobserver.md#buildstreams-builders-through-the-patch) has the rest. `bga snapshot` hands the version its own check read to `capture run` as the hidden `--bst-patch-version`, and the tracer refuses, nothing captured, when its check names another (`UX-2223`). A patched run says so in run-context `jobserver.bst_patch` and `jobserver.bst_patch_version`, and in `capture-context.txt`'s `bst_patch:` line.
- `bga capture run --jobserver-subpool off|ceiling|widen|adaptive` (`UX-1543`; default `adaptive`) — what the shipped `make` wrapper does with a sub-make's own `-jN` beside the pool's auth: `ceiling` runs it through `bga-token`'s relay at most N wide, `adaptive` too but borrowing past N while the pool has an idle token and the controller's gate file is fresh and reads `green` (under `--jobserver-pool fixed`, on the idle token alone), `widen` drops the `-jN`, `off` leaves it (a pool of its own). Not in `--help`, which is at its line cap; [the jobserver guide](jobserver.md#a-sub-makes-own--jn) has the table.
- `bga capture run --jobserver-lto pin|dtlto` (`UX-1652`; default `pin`) — `dtlto` makes the `ld.lld`/`lld -flavor gnu` wrapper hand a ThinLTO link's backends to `bga-token dtlto` (`UX-1651`) on the tokens it holds as the first slots, when the real lld names `--thinlto-distributor=`, the link line has no distributor of its own and a remote compiler is known (its own `--thinlto-remote-compiler=`, else the `clang` beside lld whose version equals lld's); otherwise the pin stays and stderr says why. Sets `BST_TRACE_JOBSERVER_LTO`. With `--jobserver-farm` beside it the backends go to the farm (`UX-3180`), **and the element's whole environment with them**: [what that needs](jobserver.md#a-thinlto-links-backends-on-the-farm).
- `bga capture run --jobserver-slot-memory GIB` (`UX-2667`; default 4; needs `--bst-patch jobserver`) — the most memory the pool sets aside for a slot because of a job that ran before. Room for one job of the largest size seen is kept beside that, and any other running job counts at what it holds. Lower gives more jobs beside a finished large one. Higher is safer: after a large job and a quiet spell, larger jobs, or several at once, can end in an out-of-memory kill at the default. At the size of the build's largest job or above, that added risk is gone, and so is the added width.
- `bga capture run --jobserver-farm N` (`UX-3182`; default none; needs `--bst-patch jobserver`) — build each element here and let recc send compiles to the `execution-service` of BuildStream's configuration, up to N plus the pool's width at once (more for a while after compiles are killed or a finished one is let go), each lending its make's token to the pool while it is away. Needs an `action-cache-service` there too: with either missing one line says so and the flag does nothing. N is 1 to 65536; without `--bst-patch` it exits 2. Not in `--help`, which is at its line cap; [the jobserver guide](jobserver.md#compiles-on-a-farm) has what the project needs and what the report's `jobserver_pool.farm` counts.
- `bga capture run --recc-metrics off|redirect` (`UX-1808`; default `off`) — `redirect` moves a sandbox's own `RECC_METRICS_FILE` into the capture under a per-sandbox nonce, so the Plane 2 report's `recc` block carries hits and misses, or `metrics_reason: partial` where the file holds fewer blocks than its reccs wrote: a full disk cut it, or a command set a metrics path of its own (`UX-1988`); a build step reading that path itself finds nothing. `$RECC_METRICS_FILE` then names a file in a mount of its own that is there before the first recc runs, so a recipe that does something else with it than write or read it can end differently (`UX-3201`): removing or renaming its directory, hard-linking it out of there and testing that it is not there yet all fail. `off` publishes the process-tree half only. With a cache server in `buildstream.conf`, a capture also writes `recc_server` (`UX-3273`): the action results new to BuildStream's cache, `shared_hits` (those recc did not make here, so the server sent them; needs `redirect`) or `unread` with the reason, and the host's own network bytes outside loopback. The server may be this machine's own bazel-remote. `bga snapshot` passes it through.
- `bga capture run --jobserver-capacity N` (`UX-845`) — overrides the core count the dynamic pool compares busy cores against; defaults to the CPUs the build may use (affinity, then the cgroup quota, `UX-2252`).
- `bga capture run --jobserver-seed N` (`UX-858`) — overrides the FIFO's opening token count the resolved ceiling would otherwise seed to (`max(0, ceiling - builders)` under `auto`, `ceiling - 1` otherwise), clamped below the ceiling either way. Recorded in the snapshot's `run_instance.jobserver.seed`.
- `bga capture run --plan analyze.json` (`UX-849`; needs `--jobserver`) — a per-element proxy replaces the shared FIFO's first-come order: the tracer pre-creates one proxy per element in the kinds map, and a `Broker` thread moves the global pool's tokens into the proxy of whichever *running* element has the least slack (`analyze.json`'s own `elements.slack`) first, capped at that element's own `-jK` minus one, and drains a proxy back to the global pool the moment its sandbox ends. An element the plan does not name is treated as the plan's own median slack. Without `--plan` nothing changes — no proxies, the global FIFO as today, byte for byte. Recorded in the report as `jobserver_pool.broker` (`plan`, `grants`, `drains`, `elements_in_plan`, `elements_median_slack`, `leaks`, `tokens_refilled`), present only when a plan actually ran. Each proxy holds one descriptor for the whole build, plus 128 spare and those already open: the tracer raises the soft `RLIMIT_NOFILE` that far, never past the hard limit, and when it cannot it refuses before any FIFO exists with "N elements need M open files for their jobserver proxies but the open-file limit is S (hard H) and cannot be raised: …; raise it with `ulimit -n` or capture fewer elements" (`UX-1464`).
- `bga correlate --cache-logs PLANE3.json` — adds the per-element sandbox tax from a Plane 3 report, which is what the merge half of the granularity findings is computed from (`UX-100`). Without it the split half still runs; the merge half is silent, because the toll is the whole basis for calling an element too small.
- `bga compare --baseline-plane2 A.json --candidate-plane2 B.json` — notes when the candidate's measured memory envelope grew (`UX-104`), and that part of a difference may be the recording where one of the two reports is by an older `bga`, which could count a larger program's memory as a command's own (`UX-3043`). Two flags, because reusing one report for both runs would compare a run against itself. A note, never a gate: peak RSS has no measured noise band.
- `bga compare` analyzes each side as `bga analyze` does, with that side's own Plane 2 report (the flag above, else the snapshot's sibling), and reads a side's published `analyze.json` instead when its `fingerprint` matches (`UX-1073`). `--reanalyse` analyzes both regardless; `bga view --reanalyse` passes it on.
- `bga cache-trend RUN...` — a series, oldest first: per-run hit ratio, transfer seconds and seconds per artifact, churn against the predecessor (with `UX-93`'s labels), and a finding when the newest run leaves the band its trailing window describes (`UX-103`). Refuses a verdict, with exit 6, over a series whose runs are not of the same project and targets — the band would describe neither (`UX-111`). The *commit* is deliberately allowed to vary: a cache-health trend across commits is the only kind there is. The noise model is `bga compare`'s, widened to the fixed rule when the measured band is narrower. Four runs minimum — three trailing plus the one being judged — and it says so rather than trending fewer.
- `bga baseline --glob 'captures/<project>/<commit>-<mode>-b<N>j<M>-*' -n 3 --candidate RUN` — assembles a baseline set from published capture refs and band-compares against it in one command (`UX-96`). Fetches the newest N, untars the refs that predate the uncompressed `run/`, refuses a set whose captures are not comparable (exit 6), and warns when the set was produced by more than one `bga` revision. Absence in a capture's context is read per field (`UX-114`): `trace_spine` and `trace_opens` have a defined default, so a ref published before the field existed is taken under it and mismatches a capture instrumented differently — the assumption is stated either way; `target` and the rest have none, so partial coverage is reported as **unverified** rather than passed over. A band member whose run mode differs from the candidate's is refused with exit 6 too, not the generic exit 2 it used to produce. Every member supplies the band, the newest is also the positional baseline — with three refs that is exactly the `MIN_BASELINE_RUNS` the band needs.
- `bga capture census PROJECT [--json]` — classifies every executable the project's `local` sources stage as static or dynamic, per element, without building anything (`UX-105`). A static ELF has no `PT_INTERP`, never invokes the dynamic linker, and so is invisible to Plane 2's `LD_PRELOAD` hook. `bga capture run` and `bga capture report --project-dir` run the same census and use it to replace the generic static-binary footnote with a named one — or with silence, when there is nothing to name.
- `bga capture report TRACE [--invocations invocations.jsonl] [--plane1-log build.log] [--element-logs DIR] [--cpu-samples PATH]` (`UX-56`, `UX-1399`, `UX-1681`) — re-renders a trace; with the samples `run --cpu-samples` kept, the CPU windows too. `--invocations` is the shim's `invocations.jsonl` and `--plane1-log` the wrapped Plane 1 `build.log`; together they attribute each recorded argv to an element. `--element-logs` is BuildStream's log directory: each element's `Running commands` blocks are digested and matched to the shim's `commands_digest`, which resolves overlapping sandboxes by their commands instead of timing alone (`UX-1399`). `--recc-price-from EARLIER.json` (`UX-3272`) prices the recc hits of an element that compiled nothing from the compiles that earlier Plane 2 report measured; it works on a saved JSON report too, so `--json` with it writes the priced one.
- `bga capture run --trace-spine[=off|on|auto]` (`UX-106`/`UX-108`) — also runs a static ptrace process-event tracer inside the sandbox, which records every process whatever its linkage. It is what makes a static toolchain visible at all: `examples/01-resource-contention` traces **0 processes** without it and **24** with it. Each process then carries `spine+hook`, `spine-only` or `hook-only`, and the coverage line is a counted number rather than a disclaimer (`UX-107`). It costs **0.3–1.1 ms per process** — a measured range, not a constant ([why it is a range, with the raw figures](../design/architecture.md#plane-2-knows-the-size-of-its-own-blind-spot)) — which is below the run-to-run spread on a compile-bound build and plainly visible on a process-dense one. **`auto` is the setting to use** (`UX-113`, and what `bga snapshot` defaults to): it pays that cost only for the elements the pre-build census says the hook is blind for, those whose command runs `bazel` (it starts its actions without `LD_PRELOAD`, so the hook sees only the client, `UX-3062`), plus any it could not assess — no elements on an all-dynamic project, all of them on a busybox one. The hook stays on either way, since opened paths need in-process interposition and the spine deliberately does not do that. Bare `--trace-spine` means `on`; write `--trace-spine=auto` with the `=`, because the value is optional and a following positional would otherwise be eaten by the flag.
- `bga cache-logs [PROJECT_DIR|LOG_ROOT] --graph RUN/graph.json --native-report PLANE2.json` — Plane 3, BuildStream's own persisted element logs (`UX-91`). Needs no capture at all: it reads what BuildStream already wrote, under `$XDG_CACHE_HOME/buildstream/logs`. **Hand it the project directory** (`UX-127`): it reads the name from `project.conf` and resolves the log root itself. A log root still works, `--list` (or a bare invocation) enumerates the tree — projects, log counts, time spans — and `--all` reports over every project at once. Given a project the tree has no logs for, the error names the project it derived, where it looked, and what is actually there. Reports the per-element phase breakdown, the sandbox tax (`UX-99`) and the configure tax (`UX-102`); `--native-report` puts the traced configure measurement beside the build tool's self-reported one, and `--graph` lets the developer-tax ranking (`UX-101`) tell a rebuild caused by an upstream key change from one whose own definition changed — the logs alone carry no dependency edges.

## `bga correlate` — Join the Two Planes

```bash
bga correlate RUN_DIRECTORY NATIVE_REPORT.json
bga correlate RUN_DIRECTORY NATIVE_REPORT.json --format json
```

Joins this run's whole-project analysis (Plane 1) with a native trace report of the *same build* (Plane 2, from `tools/bst_native_build_tracer.py run`) on **element UID** — the only contract between the planes.

On a run captured without Plane 2 it exits `2`; with `--format json` stdout is then a `refusal/v1` whose `refused` is
`no_plane2_report`. On a capture that recorded no opened files it says that never-read dependencies were not measured,
and the command that records them (`UX-3701`; `reads_unmeasured` in JSON).

It answers what neither plane can alone. Plane 1 knows an element dominates the critical path; Plane 2 knows what happened inside it; only the join says what to do:

```text
Joined 9 element(s) on element UID (11 in Plane 1, 9 traced in Plane 2)
  Memory envelope: 4 builders of this shape peak at ~0.6 GB of 15.7 GB (4%);
  9 would still fit, so memory is not what binds first here

What to do next (ranked by Plane 1 impact):
  core.bst:
    - holds 45% of the critical path and fixing it is worth up to 8.0s (20.2% of the build),
      but runs at only 0.89 cores busy - it computes serially, about one core on average,
      82% of its CPU in `cc1plus`, and its native build asked for -j1: remove `notparallel`
      / raise its job count before touching its sources
    - 82% of its measured CPU is one binary, `cc1plus` (10 process(es), 9 CPU s) -
      this element is a `cc1plus` problem, so look there before anywhere else
    (81% of this element's processes were measured)
```

(`examples/06-macro-micro-optimization`, one `bga snapshot`. The
freedesktop-sdk version of the same shape, at 1500× the scale, is in
[`real-project.md`](real-project.md).)

From a snapshot this is one line, because `bga snapshot` captured both
halves and kept them together: `@last` in its project, or its folder or
bundle anywhere (`UX-3310`):

```bash
bga correlate @last
```

Elsewhere, capture both artifacts from one build and name them:

```bash
bga capture run --wrapped-log /tmp/plane1.log --run-dir /tmp/run \
    /path/to/project /tmp/plane2.json -- bst build <target>
bga correlate /tmp/run /tmp/plane2.json
```

`/tmp/run` may be an earlier capture's directory: while the build runs that capture's extracted files stand
beside their names as `<name>.bga-earlier`, and they go when it ends (`UX-3752`); a file of your own stays. An extraction that fails leaves none of its files there (`UX-3020`). When a script runs the `bst`,
`--wrapped-log` must be a regular file or a new one: a FIFO, a device or a directory there is left alone and the capture
exits `2` before it starts anything (`UX-3022`).

Notes on reading it:

- **Ranking is Plane 1's.** Plane 2 explains the top of that list and never reorders it — the question "what should I optimize" is answered by whole-project impact.
- **A restructuring finding comes first, when there is one** (`UX-82`). When a *group* of declared build edges was measured never-read *and* those edges chain elements along the critical path, the join names the chain as one finding and replays this run with those edges moved to runtime-depends, every element still built — same durations, same capacity — to say what that move would be worth. A build behind them still waits for what they reach at runtime, and `whatif --drop-edge` over the same edges prints that figure first, the deletion after it. Five per-element rows saying "`lib-b` never read `lib-a`" are five bricks; this is the wall. The hedge is unchanged: it recommends *checking* the edges, and says the projection is a replay, not a re-capture.
- **Rows are ordered by evidence strength.** A measured CPU concentration or a single-process serialization point leads; the declared-vs-used candidate, which the producer itself calls "evidence, not a verdict", comes last. Dependency pairs `UX-68` set aside as *aggregating* — a `stack` stages almost nothing of its own, so "nobody opened it" says nothing about it — are counted under the coverage line rather than mixed into the findings.
- **The ranking metric is `UX-70`'s realizable saving** — what the build would actually lose if the element became instant, which is the same number `bga analyze` ranks on, so the two commands cannot name different elements first. Share of the critical path is reported beside it because they routinely disagree: an element can hold a large share of a mesh graph and be worth very little to fix. If the metric saturates (every candidate carrying the same value), the report says so rather than presenting the alphabetical tiebreak as an impact order.
- **The `-j1` line's worth is an upper bound** (`UX-3226`). "Fixing it is worth" is the element taking no time, so the `remove notparallel` line says that and gives the floor it cannot beat: the element's measured CPU over the host's logical cores, beside what it takes now. The figure reads `at most` the build's time above its CPU floor where the element's worth is larger, and where that floor fills the build the line prints no saving (`UX-3418`).
- **A negative result is a result.** "Already compute-bound — nothing to gain from its parallelism" tells you to stop looking inside that element.
- **Elements with identical findings share one block** (`UX-89`). Six sibling libraries that are all compute-bound and all `cc1plus`-dominated are one story, not six; the block names them, collapses their figures to ranges, and carries the total worth, while `--format json` still publishes every element separately. A group takes the position of its strongest member, so grouping never reorders what leads, and a finding whose figures do not generalize (peak RSS, a redundant operation's own element list) keeps its own per-element words rather than being averaged into something the measurement does not say.

```text
app.bst, lib-a.bst..lib-f.bst (7 elements, 6-9% of the critical path each, 2.0-3.0s apiece, 19.7s together):
  - already compute-bound at 1.4-1.8 cores busy - nothing to gain from their parallelism;
    shortening them means less work
  - `cc1plus` is 72-78% of each one's measured CPU - they are all the same problem, so look
    there before anywhere else
  (81% of each element's processes were measured)
```

- **A serialization point has to be material** (`UX-89`). `ar` and `ranlib` are single processes by construction, so before this rule had a bar every element that linked a static library earned a "SINGLE process holding 0.2s" line. The bar is `max(1.0s, 1% of the element's realizable saving)` — the same shape the redundancy rule already used — so a 12s `ld` still reports and a 0.2s `ranlib` does not.
- **Coverage is carried through.** A recommendation built on 81% of an element's processes says so (`UX-45`), and elements Plane 1 ranks that Plane 2 never traced are named rather than passed over.
- The two planes' timelines are **not** merged and cannot be — see [`docs/design/architecture.md`](../design/architecture.md). This is a join, and is deliberately named as one.

## `bga whatif`

What would the build drop to if I fixed these? See [its contract and worked example](json-contracts.md#choosing-the-fixes-ux-230).

- `--element UID` — an element to treat as fixed (instant); repeatable. One longest-path recompute with every named element zeroed, never a sum of their individual savings. When slots set the wall, `projected.at_builders` replays the same selection at the run's own builders and is printed first: a long element off the critical path is worth something there and nothing on the path (`UX-2841`).
- `--drop-edge PRED SUCC` — a dependency edge to remove, as two arguments (a junction uid carries `:`, so one `PRED:SUCC` string cannot be split); repeatable, combinable with `--element`. A replay without it, every element only it pulled into the target's closure pruned: makespan, element count and the pruned set (`UX-1357`). Where something is pruned, the first figure says what the edges are worth with every element still built, moved to runtime-depends (`As runtime edges:`, `correlate`'s restructuring figure for the same edges, printed only where the two replays agree, `UX-3222`), and `Deleted outright:` follows with the elements no longer built (`UX-3422`). With `--element` too, a `Together:` line gives what the fixes and the drop save as one change (`UX-3229`), the runtime-edge figure where there is one and `Deleted instead:` after it. A drop that prunes and names a runtime edge says why no runtime figure is given. The page of one recipe leads with the same figure (`UX-4665`). A drop that saves nothing names the longest critical-path element not already selected, and what the same drop is worth with that element instant too, or that it is still nothing (`UX-3227`). A priced question, not a removal verdict.
- `--split UID` — the element as two: a new one holding its headers and `.pc` files, which the consumers that opened nothing else would depend on, and the rest (`UX-1803`). It names who moves and who stays and why, the build time one change to it costs today and after the split, the interface rate under which the split pays, and the full build's critical path. It needs a capture with `--trace-opens`; `bga snapshot` runs the spine too, and a consumer whose sandbox ran static programs then reads as not known and stays. Asked alone, never with `--element` or `--drop-edge`.
- `--left KIND=SHARE` — the elements with only a share of one kind of work left, 0 to 1, rather than instant; repeatable (`UX-4664`). A kind is `compile`, `lto`, `assemble`, `link`, `docs`, `strip` or `rest`, read from the programs Plane 2 timed. An element is taken to shrink with its CPU, and the run is replayed at its own builders in the order it started its elements. Without `--element` it asks of every element whose programs were read; a `--drop-edge` with it is one change. The page of one recipe asks it when a slider is let go. Never with `--split`.
- `--interface-duration SECONDS`, `--interface-rate SHARE`, `--interface-runtime-dep UID` — with `--split`, what no capture can say. The new element is taken to build in 1 s; every change to the element is taken to touch its interface too, so by default the split saves nothing per change and the answer says at which share it would; and the interface is taken to need nothing at run time. A dependency that is the element, or needs it, is refused: it would re-key every consumer as today.

## `bga variant-cost`

N variant builds, or one junctioned invocation? `bga junction-cost` is its old name, kept as an alias (`UX-1327`); a run's own junctions are `bga analyze`'s By Junction section. See [its contract and worked example](json-contracts.md#n-variant-builds-or-one-junctioned-invocation-ux-904).

## `bga reuse`

Runs a build that takes a sandbox command's earlier output when its inputs are identical (`UX-3620`). It changes the build, so nothing else in
`bga` uses it; [Reuse what identical commands built](reuse.md) says when to use it and when not.

```bash
bga reuse --store -- bst build app.bst
```

`--store` keeps the outputs of what runs, `--rerun ELEMENT` runs an element whatever is stored, `--epoch NAME` starts a separate set, and
`--wait SECONDS` bounds one question to the cache. The exit code is the build's.

## `bga cutoff`

**Which rebuilds changed nothing, and what did they cost?** (`UX-1807`) Snapshot the project before and after a change, on the same cache, then:

```bash
bga cutoff                 # @prev against @last
bga cutoff BEFORE/ AFTER/
```

```console
$ bga cutoff tests/fixtures/cutoff_pair/before tests/fixtures/cutoff_pair/comment
Early cutoff: what stopping at an unchanged output would have saved
  baseline tests/fixtures/cutoff_pair/before: 6 of 6 artifacts read from the capture
  candidate tests/fixtures/cutoff_pair/comment: 6 of 6 artifacts read from the capture
  Skipped: 4 of 5 re-keyed elements, 1.1s of 1.1s build time [ideal_cutoff] [work_not_wall]
  Outputs: 5 identical under a new key, 0 different, 0 with only the public data changed, 0 unknown [unread_is_different]
  Came out identical - where a cutoff stops (rows overlap; the total above does not):
         1.1s saved above  base.bst
  [ideal_cutoff] BuildStream has no early cutoff: the saving is what one would have skipped, by a snapshot import or by hashing outputs instead of keys.
  [unread_is_different] An artifact that could not be read on both sides counts as changed, so the saving is a lower bound where artifacts are missing.
  [work_not_wall] Seconds are the skipped elements' own build durations summed, not wall clock.
  [environment_not_compared] A dependency's integration commands run in its declared environment, which is not compared: an edit to that alone reads identical.
  [one_change] One pair of builds prices the change between them, not the project's usual change.
  A replay over two builds that both ran. `identical` compares the files tree a consumer stages and the public data it reads.
```

A comment in `base.bst`'s source moved its key and four keys above it, and the library came out byte for byte the same. BuildStream rebuilds all five; an early cutoff would have stopped after the first. BuildStream has none, so the figure is what a snapshot import (pin the output, re-pin only when its bytes move) at that element is worth.

- **Came out different** lists where nothing could have stopped, with the re-keyed build time above each: the most an identical output there would have saved.
- **Not reproducible** names elements whose inputs were all the same and whose output was not. No hash comparison can stop there until that is fixed.
- **Same key, different output** names elements rebuilt under an unmoved key (an eviction, or two caches) that did not repeat: whatever stages them counts as rebuilt. **Same key, unread output** names those whose output could not be read in one build or the other, which count the same way.
- **Unknown** names what could not be read on one side, and why. It counts as changed, so the saving never includes a guess. The usual cause is a build that pulled its target and never fetched the rest.

One pair prices one change. The element's own edit is told from its dependencies' by BuildStream's weak key; a compose, filter or script hashes its dependencies' weak keys too, so those are counted as rebuilt when a dependency was edited. A refusal is an answer and exits 0; the same run twice exits 2. Every key: [its contract](json-contracts.md#rebuilds-that-changed-nothing-ux-1807).

## `bga junction-cost`

The old name of [`bga variant-cost`](#bga-variant-cost), kept as an alias (`UX-1327`).

## `bga cache-trend`

Is the cache getting worse? A series of runs, not a pair — `bga cache-trend @prev @last`. See [its finding, `cache-trend-regression`](#the-full-findingsid-set).

## `bga release-trend`

What does each release cost to build, and what made it dearer (`UX-4008`)? A release is the name a capture was taken with, `BGA_RELEASE=27.1.0`:

```bash
bga release-trend                                # the build types this store holds, and their releases
bga release-trend --type night                   # their nights, release by release
bga release-trend --type night --bundles nights/ # the same from a tree of bundles
```

```text
What each release costs to build: the median of its last 10 finished builds

night, builds on a cache, on AMD EPYC 9V74 80-Core Processor · 4 cores · 16 GiB
  release  builds      time   longest  elements' time  core-hours  change in time
  27.0.0       10  62.6 min  63.0 min      1 h 36 min        4.17
  27.1.0       10  65.4 min  65.6 min      1 h 41 min        4.36  +2.8 min (+5%), against 27.0.0
  27.1.1        2         -         -               -           -  too few: 3 finished builds are needed
  28.0.0       10  71.2 min  71.6 min      1 h 50 min        4.75  +5.8 min (+9%), against 27.1.0

  27.1.0 -> 28.0.0: elements' time +9.1 min
    +11.6 min  components/rust-stage1.bst  new
     -2.0 min  components/icu.bst  6.7 min -> 4.7 min
      -22.3 s  components/which.bst  gone
      -10.9 s  every other element, inside its noise
```

- **Two times.** `time` is the build's, which a date depends on. `elements' time` is the sum of each element's own median, which is what machines are bought for: an element off the critical path moves only that.
- **What moved** is an element whose median left the noise of both releases. The rows and the last line add up to the difference. With three or four builds a release's noise is a guess, and the answer says so.
- **What is compared**: finished builds of one type, one variant and one machine, and never a build from nothing with one on a cache. The rest is counted under `Left out`. Give `--type` a build that does the same work each time: a review's time says what people worked on.
- **Order** is by version where every name is dotted numbers, else by first capture. A release with fewer than three finished builds is named, and the next is compared with the one before it.
- **Keep the nights.** A store is pruned long before a release ends. A bundle of each night without Plane 2 is about 0.1 MB ([how](ci-comment.md#comparing-like-with-like-ux-898-ux-903)); put them in a tree nobody prunes and read it with `--bundles`.

`-f json` is [`release-trend/v1`](json-contracts.md#what-each-release-costs-to-build-ux-4008). Exit 0 on an answer, too few builds included; 2 where there is no store, no capture or no build of that type.

## `bga pilot-results`

What did the pilot's weeks show, and can it be enforced (`UX-4240`)? It reads the `builds.tsv` and `verdicts.tsv` that [the pilot kit](pilot.md) keeps, of any version of the kit. This is the rehearsal of `UX-4140`, 40 real builds and their uncaptured twins:

```bash
bga pilot-results bga-pilot-kept   # the kit's PILOT_KEEP_DIR, also the default
bga pilot-results lines/           # downloaded bga-pilot-lines artifacts, one folder a run
```

```text
The pilot: 78 builds, 2026-12-28 to 2026-12-28

review, default: 78 builds
  captured     40, 2 of them failed or cancelled and not counted below
  uncaptured   38, left out by the sample
  judged       23 of 38
                 11 by the total time of earlier builds: 8 passed, 3 less efficient
                 12 by the fixed 1% rule, which fails no job: 3 passed, 5 slower, 4 less efficient
  not judged   15 with no verdict, as the first build of a class has none
  would fail   3 with PILOT_ENFORCE=on
                 20261228T205002Z  less efficient
                 20261228T205729Z  less efficient
                 20261228T213907Z  less efficient
  overhead     a captured build took 10% longer (95% range: 23% less to 63% longer); too wide to tell an overhead from none, from 38 captured and 38 uncaptured builds
  can enforce  no: 5 of the last 10 captured builds were judged by the class's own history
               PILOT_ENFORCE=on would let the others pass, whatever they took
               total times are a fair measure only where each build builds the same elements
```

- **`judged`** counts captured builds that finished and got a verdict, by what judged them. A build that failed or was cancelled is no slowdown, whatever its verdict says.
- **`would fail`** is what `PILOT_ENFORCE=on` would have failed: slower or less efficient by the class's own history. A change that your team knows to be harmless is a false alarm there.
- **`overhead`** is the middle ratio of all pairs of a captured and an uncaptured build that finished, with the range that holds the true one 95 times in 100. The two are not the same changes, so a class whose builds are unlike has a wide range. The same 31 pairs, compared build by build, differ by 2.9%.
- **`can enforce`** asks the last 10 captured builds that finished: `yes` where the class's own history judged each of them and their middle time is 30 s or more ([why](pilot.md#from-report-only-to-gating), `UX-4342`). It says that the gate would work, not that its verdicts are right: read `would fail` for that.

Any number of folders is one pilot, and a line that several hold counts once. Exit 0 on an answer; 2 where no folder holds a line of the kit.

## `bga bundle`

Pack a capture into one file, load one, or resolve pseudonyms. See [its modes](#carrying-a-capture-to-another-machine-ux-520), and [`sharing-a-capture.md`](sharing-a-capture.md) for the six steps in order.

## `bga jobserver`

`bga jobserver doctor`: why does a pool not reach a tool? It runs `bga-token check` (`$BGA_TOKEN` inside a capture, else this tree's, built) in the caller's environment, inherited fds included - the same check a wrapper runs before it takes a token - and prints the auth word (the last `--jobserver-auth=`/`--jobserver-fds=` of `MAKEFLAGS` before `--`), `trusted` with the FIFO or the pipe and its idle tokens or the first refusal (`no auth`, `malformed auth`, `missing fifo`, `not a fifo`, `closed fd`, `not a pipe`, `unrelated pipe pair`, `reopen failed`, `auth too long` at 512 bytes, `wrong end`: a pair end not readable or writable by its access mode, `O_PATH`, or one fd not `O_RDWR`, `UX-2059`), and inside a capture the subpool policy and the memory gate. It takes no token. Exit 0 trusted, 1 refused, 2 no verdict or an unwritten answer (`UX-1516`).

## `bga view`

Open a run's report in a browser (`tools.bga_view`). See [the page, chapter by chapter](viewer.md).

- `--perfetto` — skip the report and hand the run's timeline straight to ui.perfetto.dev, tab to tab; nothing is uploaded.
- `--no-browser` — print the URL instead of opening it, for a remote shell or to `curl` the payloads.
- `--port N` — listen on port `N` instead of the ephemeral one the kernel picks (the server stays on 127.0.0.1).
- `--compare BASELINE` — draw the band against `BASELINE` instead of the newest earlier run of the same store that [counts](ci-comment.md#which-earlier-builds-count) for `RUN`; same alias grammar (`@last`, `@prev`, a stamp prefix, a path). Read in `main` as `run_store.resolve(args.compare)`; [the band](viewer.md#three-views-that-draw-ux-196) says what it changes.

## `bga capture`

Plane 2: trace processes inside sandboxes (`tools.bst_native_build_tracer`). See [its flags](#what-each-flag-does-in-full).

- `bga capture run --host-samples PATH` — where to write the host's memory series while the build runs: JSON Lines (`host-samples/v1`), one sample every `HOST_SAMPLE_INTERVAL_S` seconds, of memory, swap, CPU, network and disk (`UX-3744`: bytes read and written since the capture began, the busiest whole disk's share of the interval, and the cores stolen or idle on a disk). A figure that could not be read is left out, never 0. It sits beside the report, not inside it.
- A junctioned element is keyed by its full Plane 1 name (`junctions/platform.bst:pkgs/zlib.bst`): when any sandbox ran outside the top project, `bga capture run` pays one `bst show --format '%{name}<US>%{vars}<US>%{build-deps}'` after the build for each element's `project-name`. A project two junctions reach keeps a `<project>/<element>` key, warned once and listed in the report's `junction_names` (`UX-1320`). A sandbox's tag that is one element's name and the end of another's, from a build root that need not hold the whole name, names neither: its processes are under `unknown`, unless its commands tell (`UX-3582`).

## `bga wrap`

Run a command, writing a log bga can ingest (`tools.bst_run_wrapped`); every flag is in `bga wrap --help`.

## `bga extract`

Turn a log + project into a run directory (`tools.bst_extract_run`); every flag is in `bga extract --help`. The ones no other page names:

- `--format auto|wrapped|raw` — the input log's format, with `bga log-to-chrome`'s semantics.
- `--target NAME` — a target as typed to `bst` (`j.bst:x.bst`), repeatable. Without it the log's `Targets:` line, which prints a junctioned target's short name, is qualified from the log's own `Pipeline` block; a short name two projects ship in one build is refused, naming both, until `--target` says which (`UX-2186`, [Working with junctions](real-project.md#working-with-junctions)).
- `--cpu-budget N` — the CPU cores the build is *intended* to use, the operator's declared envelope as against the detected host core count; it governs the oversubscription check (`UX-15`).
- `--artifact-weights` — walk each element's artifact in the local CAS to record what it weighs (`UX-907`). Off by default: it reads one blob per directory in every artifact.
- `--build-type TYPE` — what kind of build this was (`night`, `review`, `guard`, free text); two runs declaring different types are two populations (`UX-898`). Defaults to `$BGA_BUILD_TYPE`.
- `--variant NAME=VALUE` — a named dimension of what the build did (`arch=aarch64`, `sanitizer=address`); repeatable. Defaults to `$BGA_BUILD_VARIANT`, comma-separated (`UX-903`). Both are in [the environment table](#switches-you-set).
- `--release NAME` — the release this build belongs to, such as `27.1.0` (`UX-4007`). Kept with the run and printed by `bga analyze`; it does not divide builds into populations. Defaults to `$BGA_RELEASE`.
- `--cache-usage` — walk the local CAS and record what the cache currently holds (`UX-896`). Off by default: it is the only part of the capacity block that costs anything; without it the block still carries the configured quota and the volume under it.
- `--memory-budget-mb N` — the memory (MB) the build is *intended* to use, operator-declared. With `--estimated-job-memory-mb` it drives the memory oversubscription check (`UX-21`).
- `--estimated-job-memory-mb N` — a rough, operator-supplied footprint (MB) of one concurrent build job: a constant, not a measurement. Meaningful only with `--memory-budget-mb`.
- `--native-max-jobs N` — override the real `--max-jobs` the build ran with (`make -jN` inside each sandbox, not `--builders`). Without it the value is the wrapped log's recorded invocation (`UX-29`), else the invocation parse, else the graph's resolved `max-jobs` (`UX-377`; `bst_extract_run.py`'s `typical_resolved_max_jobs`); the flag always wins, and the run records which source the published value came from (`native_max_jobs_source`).
- `--trace-epsilon-us N` — quantization epsilon of the trace in microseconds (default 50000, Part 3.2).
- `--start-time ISO8601` — anchor for a raw log's elapsed timestamps; defaults to the log file's mtime.
- `--interrupted` — record that the log's build was interrupted, so the run declares itself unfinished. Needed when re-running from the hint an interrupted capture printed; `bga snapshot` sets it for you.
- `--strict` — fail instead of warning unless the project uses `ref-storage: project.refs` and that file has no uncommitted changes (`P4-13`).
- `--bst-bin PATH` — the `bst` executable to call (default `bst` on `PATH`).

## `bga rebuild-set`

Which elements a change would force a rebuild of (`tools.bst_rebuild_set`); every flag is in `bga rebuild-set --help`.

- `--cut ELEMENT` — required; the element to rebuild, with every element whose cache key covers it: any path up from the cut whose last edge is a build edge. Repeatable.
- `--count-only` — print only the size of the resulting set, not its members.

## `bga checkout-cost`

Measure what checking out an artifact costs (`tools.bst_checkout_cost`); every flag is in `bga checkout-cost --help`.

- `compare --format auto|wrapped|raw` — the log format, as `bga log-to-chrome`'s; `--json` emits JSON instead of the human-readable summary.
- `compare --individual LOG [LOG ...]` — the logs of checking the elements out one invocation each (BuildStream's per-invocation overhead is paid once per log).
- `compare --consolidated LOG` — the log of checking out one `kind: stack` element depending on all of them (one payment of that overhead). Both are required.

## `bga run-context`

Produce run-context.json on its own (`tools.bst_run_context`); every flag is in `bga run-context --help`. It takes the same `--build-type`, `--variant`, `--release`, `--memory-budget-mb`, `--estimated-job-memory-mb`, `--native-max-jobs`, `--trace-epsilon-us` and `--start-time` as [`bga extract`](#bga-extract), with the same meaning, plus `--format` and `--cpu-budget` (same meaning), and:

- `--host NAME` — optional host identifier to record.

## `bga graph-from-show`

Turn `bst show` output into graph.json (`tools.bst_show_to_graph`); every flag is in `bga graph-from-show --help`.

- `--bst-bin PATH` — the `bst` executable to call (default `bst`, resolved via `PATH`).

## `bga log-to-chrome`

Convert a BuildStream log to Chrome Trace JSON (`tools.bst_log_to_chrome_trace`); every flag is in `bga log-to-chrome --help`.

- `--start-time ISO8601` — anchor for raw-format elapsed timestamps (only meaningful with `--format raw` or `auto`'s raw fallback); defaults to the input file's mtime.

## `bga chrome-to-trace`

Convert Chrome Trace JSON to trace/v9 (`tools.chrome_trace_to_bga_trace`); every flag is in `bga chrome-to-trace --help`.

## `bga native-to-chrome`

Plane 2 trace to Chrome Trace JSON (`tools.native_trace_to_chrome_trace`); every flag is in `bga native-to-chrome --help`.

- `--anchor-element ELEMENT` — required; a real element present in both traces, used to put Plane 2's `CLOCK_MONOTONIC` onto Plane 1's wall-clock timeline.

## `bga cache-logs`

What past builds rebuilt, how often and at what cost, from BuildStream's own logs, Plane 3 (`tools.bst_cache_logs`); every flag is in `bga cache-logs --help`. Beyond the prose [above](#what-each-flag-does-in-full):

- `--project NAME` — only this project's logs.
- `bga cache-logs PROJECT_DIR` reads every junction's log tree too (`UX-1325`), resolving each junction's project name from its local checkout's `project.conf`, recursively; element names carry the junction prefix. A junction whose name it cannot resolve is named in one line, with `--project` as the way to add it.
- `--all` — report over every project in the log tree at once (`UX-127`).
- `--list` — list the projects the tree holds, with log counts and time spans, and exit.
- `--graph RUN/graph.json` — a run directory's graph, so a rebuild caused by an upstream key change can be told from one whose own definition changed.
- `--native-report PLANE2.json` — a Plane 2 report from the same build, to put the traced configure measurement beside the self-reported one.
- `-f text|json` / `--format text|json`, `-o PATH` / `--output PATH` — the output format, and a file to write instead of stdout.

## `bga cross-check`

Cross-check an analysis against other figures (`tools.bga_cross_check`); every flag is in `bga cross-check --help`.

## `bga release-notes`

Generate a release body from the closed backlog rows (`tools.bga_release_notes`); every flag is in `bga release-notes --help`.

- `--from START` — required; the closed-row marker of the previous release.
- `--to END` — the closed-row marker of this release; default every row there is now.

## `bga gen-synthetic`

Generate a synthetic run directory at a scale (`tools.gen_synthetic_scale_run`); every flag is in `bga gen-synthetic --help`. Byte-reproducible from `--seed`.

- `--builders N` — the builders count recorded in the run (see `--store` for its store default).
- `--layers N` / `--width N` — the graph's shape: how many layers (default 12), how many elements per layer (default 100). With `--store`, a `--layers`, `--width` or `--builders` left at its default is replaced by the store's small values (3, 4, 4); one you pass still means what it says.
- `--run-id ID` — the `run_identity_hash` written to every file; it must match across the three files or ingestion rejects the directory.
- `--store` — plant a whole store (a project root, two snapshots, and per snapshot the wrapped log, the Plane 2 records and the report made from them, so every command that reads a capture answers) instead of one run directory; the no-BuildStream seed the README's quick start points at. Defaults to a small graph.
- `--runs N` — with `--store`, how many snapshots to plant (default 2, the minimum that makes `@prev`, `compare` and the trend answer).
- `--workload cc|binaries` — with `--store`, Plane 2's population: `cc`, one compiler per element; `binaries`, 8 elements exec'ing 200-500 fake binaries each and the rest 3-10.

## `bga baseline`

Assemble a baseline set and band-compare against it (`tools.bst_baseline_set`); every flag is in `bga baseline --help`. Its CI use: [`ci-comment.md`](ci-comment.md#the-sequence).

- `--glob GLOB` — the ref glob selecting one comparable set, e.g. `'captures/fdsdk/953683fb-incremental-b4j4-*'`. The default takes every incremental capture, which is a set only if one commit is under capture; name the tuple explicitly in CI.
- `--candidate RUN` — a candidate run directory (or snapshot alias). Given one, `baseline` band-compares it against the fetched set and returns that compare's exit code.
- `-f text|json` / `--format text|json` — the output format.
- `-n COUNT` / `--count COUNT` — how many of the newest captures to fetch; default 3.
- `--exclude PATTERN` — drop a capture before the newest N are taken: a run id or a glob over the ref name (`'*-cold-*'`); repeatable. The remedy for a set that differs on `target`, `trace_spine` or `trace_opens`, none of which the ref name carries.
- `--repo DIR` — the checkout to run the remote queries from; default the working directory.
- `--band-k K` — passed through to `bga compare --band-k`.
- `--remote REMOTE` — the remote (name or URL) the captures were published to; default `origin`. Read as `list_capture_refs(args.remote, …)`.
- `--workdir DIR` — where the fetched run directories are materialised; default a temporary directory removed on exit, so pass it to keep them.

## How many builders, and what stops you

Two Plane 2 numbers answer the `--builders` question, and they answer
different halves of it. Both need a Plane 2 report for the *same* run —
`bga snapshot` keeps one beside every capture, and `bga analyze` takes
one with `--plane2`:

```bash
bga analyze .bga/runs/<stamp>/run --plane2 .bga/runs/<stamp>/plane2.json
```

### The capacity recommendation (`UX-116`)

`capacity_recommendation` intersects every constraint on the joint
`--builders` × `--max-jobs` choice. Each one is already a measured
number in a capture; what was missing was the sentence that puts them
together. Below is one `bga snapshot` of
`examples/06-macro-micro-optimization`, committed at
[`tests/fixtures/macro_micro/`](../../tests/fixtures/macro_micro/) so
you can run it from a clone:

```bash
bga analyze tests/fixtures/macro_micro/run \
    --plane2 tests/fixtures/macro_micro/plane2.json
```


```text
  Capacity: builders 4 x native max-jobs unrecorded on 4 cores: graph binds at 2, below the 4 configured - more builders contend rather than overlap here
    graph allows 2: the sweep's knee is at 2 builders
    CPU allows 4: 1.60 of 4 cores busy at builders=4, i.e. 0.40 cores per concurrent element
    memory allows 9: the 9-builder envelope fits in 15.7 GB (measured over 9 element peaks, so it says nothing above 9)
    Free capacity you already have: core.bst asked its native build for -j1 - a builder slot drawing one core. Fix that before raising anything, then re-measure.
```

Three constraints, each with the measurement behind it, and the
**smallest one binds**. Here it is the graph: the capacity sweep's knee
is at 2, so the 4 builders configured are already more than this
dependency shape can use, and adding builders would make them contend
rather than overlap. The CPU ceiling is `host_cores × builders ÷
cores_busy` — measured draw per concurrently-building element, not an
assumption — and the memory ceiling comes from the envelope below.

**Reading it as data.** The block is a key of `analyze/v7`, so a CI job
asks for it the same way it asks for anything else:

```bash
bga analyze tests/fixtures/macro_micro/run \
    --plane2 tests/fixtures/macro_micro/plane2.json --format json \
  | jq '.capacity_recommendation | {binding_constraint, recommended_builders}'
```

```json
{
  "binding_constraint": "graph",
  "recommended_builders": 2
}
```

Absent, not empty, when the block declines — the table below says when
that is. Read `caveat` before acting on `recommended_builders`: it is a
hypothesis to time, not a setting to apply. A run that built fewer
elements than its builders measured no bound at that count, so
`withheld` says so and `recommended_builders` is null (`UX-1324`).

**How it is derived, and what it will not do.** One capture in, one
recommendation out: no configuration is tried. The sweep replays the
durations it observed and does not model contention, except that below the
run's own builders each element loses its wait for a core (`UX-1405`), and
cores-busy is an average over the whole run rather than over the
contended window — both stated in the payload's own `caveat`, because a
recommendation that hides its shape is worse than none.

**When it declines**, and this is the part worth knowing, because a
missing recommendation looks exactly like an absent feature:

| the block is absent when | because |
|---|---|
| no `--plane2` was given | `cores_busy` is a Plane 2 measurement and there is no Plane 1 substitute |
| the capture recorded no host core count | the CPU ceiling is `host_cores × …`; without it there is no ceiling to state |
| the run context has no builders value | every constraint is expressed *per builder*, so there is no baseline to move from |
| the capacity sweep cannot run | the graph constraint is the sweep's knee; the block does not guess one |
| Plane 2 saw no CPU at all | a recommendation resting on a missing `cores_busy` is a guess wearing a measurement's clothes |

It never recommends a value it has no measurement for. `--builders`
advice that clears the CPU check and blows the memory one is advice to
build into swap, which is why the two are computed together and the
binding one is named.

**Per element: `max_jobs_advice` (`UX-677`).** The same document also
carries, per element, a recommended `--max-jobs` under a no-overcommit
constraint: at every instant the recommended values for the elements
building then sum to at most `host_cpu_count`, and their measured peak
RSS sums to at most the host's memory. Evidence is `UX-675`'s raw host
CPU series joined directly to each element's own BUILD span, not the
ranked, 40-row-capped `underutilized_intervals`/`overcommitted_intervals`
tables above.

| key | what it is |
|---|---|
| `current_max_jobs` | the `-j` this element's own build used (`UX-377`) |
| `recommended_max_jobs` | what the no-overcommit constraint allows; `None` when `refusal` is set |
| `max_jobs_change` | `recommended_max_jobs` minus `current_max_jobs`, signed |
| `local_max_concurrency` | the most elements ever seen building at once in a host-sample interval this element's span touches |
| `samples_in_span` | how many host-CPU-sample intervals overlap this element's span; too few and the row refuses rather than guesses |
| `refusal` | why no number was published - thin evidence, or an overlap whose measured peak RSS already exceeds the host's memory |
| `priced` | `UX-739`: this recommendation's own replay price, applied alone - `{replayed_baseline_us, projected_us, cost_us, duration_before_us, duration_floor_us, kind: "floor"}`. Absent for an unchanged/raised/already-refused row |
| `price_cost_us`, `price_kind` | `UX-831`: `priced.cost_us`/`priced.kind`, read out flat - `priced` stayed nested and drew its own table per row; these two are what the page's `elements` table draws as columns |
| `price_refusal` | `UX-739`: why a changed recommendation was not priced - a raise this run has no evidence for, or no Plane 2 `binary_cost` measurement. Absent when `priced` is set or `refusal` already explains the row |

`elements` is ranked (`UX-831`): priced lowerings first, by
`price_cost_us` ascending, then everything else, refusals last - the
order in the JSON is the order the page draws.

**Priced by replay (`UX-739`).** Two replays of this run under
`ReplayScheduler(tasks, run_context).replay(compute_default_capacities
(run_context))` - one baseline, one with a lowered element's BUILD
task duration overridden to a floor,
`max(observed_build_dur_us, binary_cost[element].measured_cpu_us /
recommended)`: an element capped in isolation is no slower than
observed, and cannot finish its measured CPU work faster than that
work spread over the recommended job count. The figure therefore errs
**optimistic** - the real build under these caps is this long or
longer - and the neighbours' benefit (less overcommit) is not
modelled. Dispatch order is re-derived from the graph and the builder
budget by Part 18's LPT rule for both replays rather than kept from
bst's own observed order, so that rule's own distance from real
dispatch cancels to first order between the two. A raised
recommendation is refused outright: this run has no evidence of how
the element scales up. `priced_jointly` (on the document, not the row)
applies every priced, lowered recommendation together in one replay -
a recompute, not a sum - as `{replayed_baseline_us, projected_us,
cost_us, elements}`; `pricing_assumptions` carries the two sentences
above, machine-readable.

**The sweep behind it, as data: `sweep/v1`** (`UX-339`). The graph
constraint above is the *knee* of a capacity sweep, and `bga sweep`
prints that whole curve rather than the one number the recommendation
uses:

```bash
bga sweep tests/fixtures/macro_micro/run --format json | jq '.knee_points'
```

| key | what it is |
|---|---|
| `resource` | which resource was swept — `PROCESS`, `DOWNLOAD` or `UPLOAD`. One sweep answers about one of them |
| `sweeps` | one row per capacity tried: the full capacity vector, the makespan the replay produced, and `normalized_improvement` — a **step** gain over the capacity before it, not a total |
| `knee_points` | per resource, the capacity past which more buys little. A resource with no knee is absent rather than zero |
| `monotonicity_violations` | capacities where the makespan got *worse* as capacity rose. The replay model says that cannot happen, so each is a hole in the model rather than a finding about the build |
| `capacity_model_caveat` | what the projection does not model, carried with the numbers rather than beside them: the replay replays already-observed durations and does not model CPU contention rising with concurrency |
| `calibration_capacities` | the capacities that had real measurements behind them. Empty means every point is a projection — the difference between a curve with data in it and one without |
| `memory_knee_points` (`UX-678`) | per resource, the largest swept capacity whose own replayed schedule's concurrent elements' peak RSS still fit host RAM. `{}` unless `--plane2` supplied both a measured peak RSS per element and a host memory total; `0` is a real answer, unlike an absent `knee_points` entry |
| `binding_constraints` (`UX-678`) | per resource, which of `knee_points` or `memory_knee_points` is the tighter ceiling, as `{name, builders}`. `{}` under the same condition as `memory_knee_points` |

**The same two figures, on `capacity_recommendation` (`UX-678`).** The
block above (`analyze/v7`) runs this same memory-aware sweep for its
own `PROCESS` knee and carries the answer as `sweep_memory_builders`
(the `memory_knee_points` value) and `sweep_binding` (the
`binding_constraints` entry) - absent under the same condition. It sits
beside `constraints[].name == "memory"`, which is a different
computation (the top-N summed peaks of `memory_envelope`'s projections,
not this replay's own concurrent set) and can disagree with it; a
consumer wanting the sweep's own reading, not the envelope's, reads
`sweep_binding`.

It had **no `schema:` key at all** until `UX-339`, and `bga sweep
--schema` answered the analyze contract — one this document has none of
the required keys of. `UX-328` found that while enrolling three others,
said what was true in the meantime, and filed the contract this is.

**Where it appears.** In the text report, under the headline. It is
**not** a key of `analyze/v7` — `bga analyze -f json` does not carry it
(`UX-275`).

### The memory envelope (`UX-104`)

`memory_envelope` is what decides whether `--builders` can go up, and it
is a published key of [`correlate/v2`](json-contracts.md#the-two-plane-join-published-ux-215):

```bash
bga correlate @last -f json | jq .memory_envelope
```

```json
{
  "host_memory_bytes": 16855859200,
  "builders": 4,
  "elements_measured": 9,
  "largest_element_peak_bytes": 160956416,
  "at_observed_builders": {"builders": 4, "envelope_bytes": 643497574,
                           "share_of_host": 0.038, "fits": true},
  "first_builders_that_does_not_fit": null
}
```

Every figure is in **bytes** (`UX-341`: the payload has one spelling
per dimension, and `ru_maxrss` is converted once at the input
boundary), and `share_of_host` is a fraction of `host_memory_bytes`.
The same thing in the text report reads:

```text
  Memory: 4 builders of this shape peak at ~0.6 GB of 15.7 GB (4%); 9 would still fit at ~1.3 GB, so memory is not what binds first here
```

**What it is an envelope of.** The envelope at N builders is the sum of
the **N largest measured per-element peaks**, as if those N elements
built at once *and* peaked at the same instant. That is deliberately a
concurrent peak and not a sum over the whole build: summing every
element's peak would count memory that was never held at the same
moment, and summing only the *observed* concurrency would answer a
question about the run you already have rather than the one you are
considering. Both are upper bounds, and for "is it safe to raise
`--builders`?" an upper bound is the useful direction to be wrong in.

**No safety margin is invented.** `fits` is a strict comparison against
the host's RAM, with nothing reserved for the OS or page cache — so
headroom below 100% is not the same as safe. A reserve would be a
threshold picked from nothing.

**It projects only as far as it measured.** `elements_measured` bounds
the table: N builders can only be N elements building at once, and past
the elements whose peak was measured there is nothing to sum but a
guess. That is why the constraint line above says *"measured over 9
element peak(s), so it says nothing above 9"* rather than reporting a
ceiling it did not reach.

**When it declines.** It is `{}` — and the line simply absent — when
`--plane2` was not given, when Plane 2 recorded no per-element peak RSS,
or when the capture did not record the host's RAM. The arithmetic needs
the peaks and the host together; half of it is not an estimate, it is a
guess. As with the recommendation above, an absent line means *this
capture cannot answer*, not *this tool has no answer*.

## Example Workflows

### CI Marginal Gate (`--fail-on-inefficient-additions`) — `UX-79`

The gate above reads dispatch occupancy, which is a **whole-build average**, so its sensitivity is inversely proportional to project size. Measured on fixtures at two scales, with the *same* two maximally-mis-added elements:

| project size | whole-build occupancy | that gate | marginal stretch |
|---|---|---|---|
| 11 elements | −14.6pp | **fails** | 1.00 |
| 1201 elements | −0.5pp | passes (blind) | **1.00** |

A gate that weakens as the project grows is weakest exactly where CI matters most, and a growing project approaches the blind spot with every element added.

```bash
bga compare runs/baseline runs/candidate --fail-on-inefficient-additions
bga compare runs/baseline runs/candidate --fail-on-inefficient-additions --max-addition-stretch 0.3
```

**Stretch** is `added critical-path time / added work time`, over the elements this change *added* — so it mentions nothing about the rest of the repository and does not dilute:

- **0.0** — the additions were fully absorbed by existing parallelism; they cost wall-clock nothing.
- **1.0** — every second of added work extended the chain; the additions are perfectly serial.

`--max-addition-stretch` defaults to **0.5** — "at most half of what you added may land on the chain" — which sits in the wide, scale-invariant gap the measurement above found between a well-added set (0.00) and a serialized one (1.00). Exit code is `5`, the same "less efficient" family as the gate above.

Two deliberate limits:

- **A change that adds no elements is an empty check, and says so** rather than reporting green. The whole-build gate is what catches an *existing* element that got worse.
- **The per-element diff is published either way**, in `element_diff` (`new`/`removed`/`moved_onto_critical_path`) and `marginal_efficiency`, so a CI comment can render "New this change: … 8.0s added, 8.0s of it on the critical path" without running any gate at all.

### When the efficiency gates cannot run

Both efficiency gates read `occupancy_share`, which needs a
`resource_capacities.PROCESS` in `run-context.json`. Any legacy or
hand-built run directory may have none, and both gates then pass —
correctly, since a verdict must not be fabricated from missing data, but
for a long time silently. A pipeline that believed it was gating on
efficiency saw exit `0`, an empty stderr, and JSON indistinguishable
from a run that had really passed.

Fail-open is still the default. It is no longer silent (`UX-87`):

- stderr carries `Efficiency gate NOT APPLIED: … the baseline run has no
  \`occupancy_share\` signal …`, naming the gate and the run.
- `--format json` publishes `efficiency_gate_evaluated` — `true` (asked
  for and evaluated), `false` (asked for, could not run), or `null`
  (no efficiency gate was requested), plus `efficiency_gate_signal` with
  `missing_occupancy_in` and `gates_not_applied`.
- `--require-efficiency-signal` turns it into a failure, exit `7`, for
  pipelines that would rather break than not gate.

The two gates are reported separately because they need different
things: `--min-efficiency` is a statement about the candidate run alone,
so a baseline with no occupancy does not stop it; only
`--fail-on-efficiency-regression` needs both.

### 1. Quick Efficiency Check

Get a quick overview of build efficiency:

```bash
bga analyze RUN/
```

### 2. Generate JSON Report for CI

Integrate into a CI pipeline to track metrics over time:

```bash
bga analyze RUN/ --format json --output metrics.json
# Then process with jq, e.g. (certified_headroom, not certified_headroom_us -
# confirmed against a real --format json run):
# jq '.floors.certified_headroom' metrics.json
```

### 3. Simulate Hardware Upgrade

Estimate build time improvement if moving from 4 to 16 cores:

```bash
# Current 4-core simulation
bga analyze RUN/ --capacity 4 --replay

# Hypothetical 16-core simulation
bga analyze RUN/ --capacity 16 --replay
```

### 4. Deep Dive into Bottlenecks

Identify which elements to optimize for maximum speedup:

```bash
# criticality_probability is a JSON *object* keyed by element UID
# (confirmed against a real --format json run), not an array - to_entries
# converts it to an array of {key, value} pairs before sorting.
bga analyze @last --diagnostics --format json | \
  jq '.elements.criticality_probability | to_entries | sort_by(.value.probability) | reverse | .[0:10]'
```

## The `Next:` block (`UX-2900`)

The text output of these commands ends in up to a few commands to run next; `--format json` carries the same list as
`next_steps`, each step with its `reason` and its `argv` (`UX-2906`). A step the tool cannot spell exactly is left out,
so a command may end in no block at all, and `next_steps` is then `[]`.

| command | steps |
|---|---|
| `blast`, on an element, path or repository read from a run | `whatif` on the first element rebuilt directly, where it has a measured duration; `churn` on it, where `churn` would accept it |
| `whatif` with a selection | `blast` on each of the first three elements changed, a dropped edge's successor or `--split`'s element among them; in a store, the capture to run after the change |
| `correlate` | `whatif` (where it has a measured duration) and `blast` on the element its ranking names first; `whatif --drop-edge` over every edge of the largest restructuring, first where it saves more than that element, and left out where the command would not print the block's figure or the edges are over 40 (`UX-3221`) |
| `sweep`, `floors` | in a store, on a cold run, a capture at the knee or of the proposed pool (`floors` carries its max-jobs and jobserver) with `--fresh-cache`, then `compare`. `sweep` proposes no more builders than `analyze`'s `Builders:` line says for the run, a host-core cap included, and prints that line's reason under the knee (`UX-3419`) |
| `compare` | regressed: `blast` on the largest grower (beyond the median ratio where there is one), unless what it grew by is inside the noise band of the verdict, and `correlate` on the candidate; different work: a `compare` with an earlier run that pairs. On any verdict, and on a refused pair too: `cutoff` on the same two runs, where both captures recorded their outputs and at least 5% of the re-keyed build work was done again from unchanged inputs (`UX-3706`) |

`analyze` leads its `Next:` with `correlate` where removing the never-read
build edges along the critical path (the restructuring `correlate` names)
replays shorter by more than any action's saving or the unused width's,
and by at least 5% of the build (`UX-3220`). Where the first element's
step prints no saving, it must also beat the longest element's time; where
nothing says what the first action saves, it does not lead. Edges in
several groups are counted together, and the replay is that of the group
worth most. It needs the whole report and a reliably attributed Plane 2
report.

`analyze` also proposes a capture under `--jobserver auto` (`UX-3706`), only where the run measured a use for it: an
element on the critical path, of a kind that joins the pool with nothing declared (`make`, `autotools`, `cmake`, `meson`,
`cargo`, `pyproject`) and worth at least 10% of the build, kept 75% or more of its jobs busy without waiting for a
core; the build, with the sandboxes' file view, used at least one core less than the host has; the run had no jobserver; and the `Builders:` line
proposes `auto` with no memory bound. It is left out where the builders, and not the critical path, set the time. It needs a store, a cold run and a Plane 2 report. On
`examples/11-serial-giant` (4 cores, one pair) the capture it proposed took 11.0 s against 14.2 s.

## Reading the report

- **Confidence** — how much to trust the numbers below (data completeness/quality of this specific trace). Below "high"? Fix the underlying trace before acting on anything else. A build that *failed* is called out even louder, before any efficiency figure.
- **Certified Headroom** — a *proven* lower bound, not a guess: given the work this build actually did, it cannot possibly finish faster than `T∞`/`LB` (whichever is larger) without changing that work. Headroom above zero means real room to improve scheduling *without touching any element's build steps*; zero means rescheduling cannot help at all.
- **Efficiency Score and Dispatch Occupancy** — deliberately two numbers, because one cannot do the job. **Efficiency Score** asks *"did the scheduler pack this graph well?"*, and everything it is built from comes from the graph this run actually had — so a build whose independent elements were accidentally chained scores a perfect 1.00, correctly and uselessly. **Dispatch Occupancy** asks *"how much of the available slot-time did the run actually use?"* and never consults the graph, so serializing work that could have run concurrently pushes it down. Read them together: a high score with low occupancy means the scheduler did fine and the *graph* is the problem. (Real measured pair: three one-line fixes made a build 30.5% faster while Efficiency Score fell 1.00 → 0.83 and Dispatch Occupancy rose 27.8% → 63.0%. See [`UX-27`](../backlog/scenarios/UX-0027-efficiency-score-certifies-the-graph-it-was-given.md).)
- **Where the time is** — on a build the chain constrains, the headline is one table: each heavy element's duration, its share of the critical path, and what fixing it would actually recover. The rows are ordered by duration because that is what "where is the time" means; the fix order is named separately, because on a dense graph the two disagree.
- **What to do after that** — the next few fixes projected from the same capture: what the build drops to after each, whether the recommended set's savings *add*, and which heavy elements sit off the critical path worth nothing to fix today. Without it, finding the second thing to fix costs another full build. ([`UX-74`](../backlog/scenarios/UX-0074-one-capture-one-finding.md))
- **Elements Most Worth Optimizing First** — on a build the *graph* constrains rather than the chain, this ranks by downstream reach instead: fixing a slow element near the root helps every downstream element too. Where slots set the wall, the elements worth most to shorten are named instead, each by a replay at the run's own builders (`UX-2841`).
- **Biggest wait category / Attribution Breakdown** — where wall-clock time went, by category: execution, dependency wait, resource wait, scheduler wait, idle, retries, plus **untracked head and tail** (real wall-clock before the first task started and after the last one finished, which belongs to no task at all). All eight sum to exactly the total build time — nothing is hidden or double-counted, and the two untracked categories are why: on the quick-start fixture above, untracked tail is 12.5% of the build and is the *largest* non-execution category.
- **Critical Path** — the chain that determines total build time, printed in full with each link's duration and share.
- If a hard gate fails (e.g. `critical_path_coverage`), the violation names the specific missing element(s) and whether each is a structural element (`stack`/`import`/…) that never had a real compute task or a genuine gap worth investigating.

Everything in that block is also published as **data**, with a stable `id`, a `severity` and the numbers behind each sentence — so a CI job acts on `.findings[]` rather than re-deriving a threshold or grepping prose:

```bash
bga analyze /tmp/run --format json | jq '.findings[] | select(.id == "time-concentration") | .evidence'
```

```json
{
  "path_us": 3610500000,
  "share_of_path": 0.94035,
  "chain_bound": true,
  "rows": [
    { "element_uid": "components/_private/cmake-stage1.bst", "duration_us": 1569800000,
      "share_of_path": 0.43478, "realizable_saving_us": 1569800000 },
    { "element_uid": "components/python3.bst", "duration_us": 639800000,
      "share_of_path": 0.17720, "realizable_saving_us": 114100000 }
  ]
}
```

The `rows` array is the part a CI comment renders: each heavy element's measured duration, its
share of the chain, and — separately — what fixing it would actually recover, which on a dense
graph is a much smaller number than its share suggests.

## Exit Codes

With `--format json` a command that exits non-zero without a document of its own prints a `refusal/v1` one on stdout:
[`refused`, `reason` and `exit_code`](json-contracts.md#refusalv1) (`UX-3703`). stderr says the same as in text.

Every code below is `bga/exceptions.py`'s `EXIT_CODES`; the two are compared
by `tests/unit/test_the_exit_table_derives_from_the_codes.py`.

- `0`: Success.
- `1`: General error (e.g., invalid arguments, missing files); a capture,
  `bga snapshot` or `bga doctor` that would have exited `0` but whose stdout
  a file or a full disk refused, which stderr names (`UX-1931`), or whose
  own record a full disk refused (`UX-1827`); and
  argparse's own usage errors (unrecognized flag, invalid choice, missing
  positional), which `UX-574` moved here from argparse's default `2` so a CI
  job reading `2` can trust it means the run could not be read.
- `2`: Data ingestion failure (e.g., malformed v9 artifacts), and
  `bga snapshot`'s own refusals — no project here, nothing to run, and
  (`UX-324`) a build command whose executable will not run, which is
  declined before anything is written; and `bga blast` or `bga whatif` asked
  about a name that is not there (`UX-2193`). `whatif` returns it when any one
  of several names, or an edge asked about, is not in the run, and still
  prints what it can answer, and when it is given no name at all; any other
  refusal, such as an element with no measured duration, exits `0`.
- `3`: Analysis failure (e.g., graph cycles detected).
- `4`: **not "slower" alone.** `bga compare` returns it for one of three things, and a CI job that triages it as a duration regression will mis-read two of them:
  - `--fail-on-regression` and the build's total duration really did regress beyond the threshold (`UX-3`) and beyond what unchanged elements show the machine did (`UX-3424`);
  - `--fail-on-regression` with `--elements-from-class`, and the elements that it built together took over what their own history predicts (`UX-4143`, `UX-4221`), however long the build was;
  - `--fail-on-low-confidence` and the comparison is low-confidence: a run's confidence is below the "high" band, the hosts differ, or the build classes differ (`UX-1403`).

  Read the stderr line, which names which of the three fired. All are distinct from 1/2/3, which mean `bga` itself failed to run.
- `5`: `bga compare --fail-on-efficiency-regression`/`--min-efficiency`/`--fail-on-inefficient-additions` only - the build became meaningfully *less efficient*, whether or not it also got slower. Deliberately distinct from `4`: "slower" and "less efficient" are different verdicts and often different teams' problems (`UX-39`). `--fail-on-efficiency-regression` judges only two runs that built the same elements (`UX-4142`): with what one alone built over 1% of a run's work, it prints `Efficiency gate NOT APPLIED` and does not fail.
- `6`: **refused as not comparable** - not a verdict about the build at all, which is why it does not share a code with one. Three commands return it: `bga compare`, when the two runs share fewer than half their element UIDs or one is a caches-off run and the other incremental (`UX-78`; `--allow-mismatch` overrides), or, with any gate asked for, when a run is of a build in which an element FAILED or that was stopped (the build-failure gate, `UX-54`, `UX-156`, `UX-4469`) or, unless it is allowed, of another host or build type (`--allow-cross-host`, `--blend`); `bga cache-trend`, when the series is not all of one project and target set, in which case the per-run rows still print and only the band verdict is withheld (`UX-111`); and `bga baseline`, when the assembled set's captures are not comparable to each other (`UX-96`).
- `7`: `bga compare --require-efficiency-signal` only - an efficiency gate was requested but could not be evaluated, because a run has no `occupancy_share`. Like `6`, not a verdict about the build: `4` would say it got slower and `5` would say it got less efficient, and neither was determined (`UX-87`). Without `--require-efficiency-signal` the same situation exits `0`, prints an `Efficiency gate NOT APPLIED` line to stderr, and publishes `efficiency_gate_evaluated: false`.
- `8`: `bga compare` with `--band-from-class` or `@class` only (with `--elements-from-class`, only where no earlier run counts) - `@class` found no earlier run that counts (`UX-4020`), or a measured band was asked for and this store (or the `--bundles` tree, `UX-1286`) does not hold one, because fewer than three finished runs of the candidate's own class and kind besides the two principals (`UX-898`, `UX-4000`), measured on its host (`UX-1285`: the refusal names how many were skipped for host; `--allow-cross-host` pools them), are in it, or fewer than three of them reused the commands that the baseline reused (`UX-3621`). A refusal to judge, like `6` and `7`, and for the same reason: the alternative is the fixed 1% rule, which five captures of one unchanged `freedesktop-sdk` commit spanned 33% against, so a gate that fell back to it would be gating on the cries-wolf comparison the band exists to replace (`UX-899`). Capture more runs of that class, widen the window, or drop the flag to accept the fixed rule.
- `130`: **interrupted** (`UX-157`, `UX-163`). Ctrl-C during a capture is
  not a failure and not a verdict: whatever the build completed is kept,
  analyzed, and labelled as a build that did not finish. SIGTERM (a CI
  job's cancel, `timeout`) unwinds the same way and exits `143`
  (`UX-1496`), and so does SIGHUP (a closed terminal), which exits `129`;
  the first signal sets the code (`UX-1931`). A comparison
  against that snapshot obeys the same incompleteness rules as any
  unfinished build. Interrupting *before* the build starts leaves
  nothing behind and says so (under a wrapper script it says only that no report was written, since a `bst` run by its
  path is seen by its first sandbox alone, `UX-2800`) — and so does a machine that cannot start
  the build at all, which refuses with `2` before creating a snapshot
  (`UX-324`).

  A Ctrl-C ends the build and every process it left, and bga's own helpers:
  `bst` gets `SIGINT` and up to `BGA_INTERRUPT_GRACE_SECONDS` to stop, a
  second Ctrl-C a second or more later sends it `SIGTERM` at once, and a
  third `SIGKILL`s what remains. The wait ends early where it cannot help: `bga` says that `bst` is stuck and sends the
  `SIGTERM` when it has done nothing at all for 20 s and cannot be asking you what to do, and also when the terminal that `bst` asks its question on is closed
  (`UX-3773`). When the command is a wrapper script, that
  is the wrapper's session and each `bst` it ran, and whatever else it started
  in a session of its own (`setsid service &`) is left running and named on
  stderr (`UX-1931`). A process whose parent had left before the first signal
  is neither ended nor named, a `bst` excepted. A `bst` the wrapper comes to
  after the signal is not started. A capture that script started has the same
  time to stop as a `bst` (`UX-2801`). When bga's own `bst`, which records the
  build under a wrapper, was itself killed (`kill -9`, the kernel's OOM
  killer), that build is stopped when the wrapper ends or at a Ctrl-C, and the
  capture exits `1` if the wrapper exited `0` (`UX-2683`); a build that had
  finished, with its log whole, keeps the wrapper's `0` (`UX-2962`). The capture
  ends with its wrapper: a build that is still running in the wrapper's
  background goes on, and the report has only what was logged by then, so end
  such a wrapper with `wait` (`UX-2960`). A FUSE mount whose server had to
  be killed is unmounted (`UX-3081`). Under `--bst-patch jobserver` the third Ctrl-C
  waits for `bst`'s keeper, which drains the build's tree first (15 s
  measured). A `bst` that writes to your terminal itself (no `--wrapped-log`
  or `--run-dir`) asks what to do at a Ctrl-C, and gets `SIGTERM` instead when
  the terminal closed or a `SIGTERM` came, since nobody is there to answer;
  under `bst --no-interactive` it never asks, and gets `SIGINT` as ever. A
  `bst` that a wrapper runs by its full path asks too: where a `SIGTERM` came bga
  answers with a second `SIGINT`, which ends the build with its summary, and jobs
  that an unanswered question left stopped are ended with the capture
  (`UX-3232`). Off a terminal such a `bst build` is
  told of a Ctrl-C under `timeout` or `set -m` too, where the wrapper's own
  signal does not reach it (`UX-3231`).

This table is `bga`'s own codes; `bga snapshot` does not map into it for
the wrapped build's outcome (line 194 above) — a `bst` that dies at
`255` surfaces `255`, not one of the numbers here. `UX-738`: a non-zero
wrapped exit now also gets one printed sentence naming that code and, if
the wrapped log's tail shows a write failed, the path that could not be
written — the number was always right, only the silence around it changed.

## See Also

- [Project README](../../README.md)
- [Architecture Overview](../design/architecture.md) — both analysis planes, and every extension beyond the original spec
- [v9 Specification](../spec/specification.md)
- [The JSON contracts](json-contracts.md) — every schema id, its keys, and the versioning rule
- [The browser report](viewer.md) — `bga view`, chapter by chapter
