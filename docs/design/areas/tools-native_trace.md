# Plane 2: intra-element native-build-system tracing (`UX-11`)

Moved from [`docs/design/architecture.md`](../architecture.md)'s
Plane 2 chapter (`UX-806`); the four `tools/native_trace/` members
stay named there, where their guard reads them.

`tools/bst_native_build_tracer.py` wraps a real `bst build` invocation: a `bwrap` shim placed ahead of the real binary in `$PATH` injects an `LD_PRELOAD` hook (`tools/native_trace/hook.c`) into every dynamically-linked process the sandbox execs, recording real `CLOCK_MONOTONIC` start/end timestamps. Validated end-to-end against a real `cmake`+`make`+`gcc` build (98 real traced processes, reproduced real `-j4` compile concurrency across independent runs). Known, honestly-reported limitation: statically-linked processes are invisible to this mechanism and there is no way to detect that gap from outside — every report carries a fixed disclaimer rather than a false completeness claim. Full design history (five brainstormed options, an external design contribution, a risk-reduction spike, a second external review that was checked and refuted, and the final validated mechanism) is in `docs/backlog/scenarios/UX-0011-native-build-system-profiler-tool.md` — read that only if you need the *why*; this doc is the *what, today*.

The hook records five things per process. The first is what `UX-11` shipped; the rest arrived as later rounds found questions timing alone could not answer:

1. **Lifecycle** (`UX-11`) — `CLOCK_MONOTONIC` START/END, which is what every timing analysis below is built on.
2. **Real CPU time** (`UX-45`) — `getrusage(RUSAGE_SELF)` plus `RUSAGE_CHILDREN` in the destructor, or at `_exit` for a process alone in one thread (`UX-1860`: dash leaves that way), the one place with access to the kernel's own accounting for a process about to exit. The leader of a process with threads writes it at `_exit` too (`UX-4321`: `ld.lld`), as an END with `src=leave`: a reading, void once another thread's exec writes a START after it. A shell's `fork` child that leaves with no program of its own writes an END with `src=fork`, its CPU, and in `of=` and `start=` the process whose program it ran (`UX-4463`: `$( )`; no other program's child does, for the calls would end one behind its own seccomp filter); it has no START and is no process in any count. This is `bga`'s only CPU time of a process, and what a review is judged by (`UX-4221`); the kernel's own count of a whole sandbox stands beside it and says how much it missed (`UX-4320`). Everything in Plane 1 is slot occupancy, and deliberately still says so (see `UX-36` below). Its value is a question Plane 1 structurally cannot answer — *was this element CPU-bound or waiting?* On a real capture, `core.bst` (pinned with `notparallel: True`) runs at **0.87 cores busy** while every sibling runs at ~1.7. Coverage is always reported: a process killed by a signal, one replaced by `exec`, or one with threads that another than its leader ends by `_exit`, or that calls `quick_exit`, writes no reading of its own and is counted as **unmeasured**, never as zero (~19% of processes in a real `examples/06` build).
3. **Peak resident memory** (`UX-63`) — `ru_maxrss` from that same `getrusage` call, or where it is past 512 MiB the kernel's `VmHWM` of the program's own memory, for `ru_maxrss` keeps through an exec what a large parent held, so what a process itself held before its last exec goes too (`UX-3043`); giving a *measured* per-element peak where the memory-oversubscription guard had only ever had operator-declared estimates. Reported as "no single process here exceeded this", never summed: two processes peaking at different moments never held the sum between them.
4. **Opened file paths** (`UX-46`, opt-in via `--trace-opens`) — `open`/`openat` interposition, and stdio's `fopen`/`freopen` and the fortified opens, which glibc serves without the PLT (`UX-3290`), a relative path joined to the opener's cwd, or to the directory its descriptor names, but for a directory opened there, as a walk does (`UX-3291`), deduplicated in-process and written at exit, in the destructor; when the window fills, re-flushed rather than dropped (`UX-57` — the fixed buffer had been losing 70% of a real build's opens); and before an exec or an `_exit` (`UX-1550`, `UX-1740`), since either leaves the image before any destructor runs — `execve`, `execv`, `execvp`, `execvpe`, `fexecve`, `execveat`, `_exit` and `_Exit` each write the opens so far and empty the window, so one process's opens arrive as one set per image, and a failed exec writes none twice. Only the window's owner empties it there; a process leaving a window whose owner has provably left its memory (it said so as it left, a fork child's copy, gone, a zombie with no thread left, another memory by kcmp; no answer is no proof) writes it too, storing nothing, so the second write folds away; and glibc's `daemon`, whose parent leaves by an internal `_exit` past the wrapper, writes the parent's window before it forks (`UX-1788`). And at a fork child's first open (`UX-1613`, `UX-1788`): it installs a fresh window, recorded under its own pid or, where kcmp says it shares its parent's memory, its parent's, and writes the copy it inherited under the identity it was recorded under, storing nothing in it; a window is never handed over or emptied by anyone but its owner, so no process waits on another. A sandbox's processes share a table of the paths already logged, so each is written once (`UX-1241`); a path enters it only after the block that carries it has landed whole, and a block the log refused leaves an empty file (`BST_TRACE_OPENS_REFUSED`), which the sandbox's next block says as a header whose one path never comes, so the reader marks the element cut (`UX-2680`); a refused START or END leaves it too, with opens off as well, and the tracer writes that header for each such file before the scratch goes, which counts once with the sandbox's own (`UX-3001`). The table's blocks are allocated before it is mapped, and a disk with none to give leaves the process without one (`UX-3000`); it lives on a tmpfs of the sandbox's own, for a page of a copy-on-write disk can need a new block at any store (`UX-3004`). Threads share a window under a try-lock: an opener that does not get it writes its path as a block of its own, as does one that opens after the leaving write, so none waits and none is lost (`UX-3003`). So does a signal handler that opens a file while the hook works, and a process on its creator's thread-local storage: the hook keeps no flag that silences an open, nor a cwd of its own, which the kernel is asked for at each relative open (`UX-3010`, `UX-3011`). The hook's own calls are raw, so none is a place where a cancelled thread ends (`UX-3009`). A block is written, its log opened and closed, with the thread's signals held back, but for those a fault or a seccomp trap raises, and takes its own SIGXFSZ away, so `ulimit -f` refuses a record and ends no step (`UX-3002`). Before that each of the block's calls is asked once in a form that does nothing, so a filter that traps one enters its handler under the program's own mask; inside a handler that interrupted a block, none is tried while SIGSYS is blocked, and the loss is counted (`UX-3010`). Every wrapper finds libc's function in the symbol tables of the objects after the hook, whose list the program's own headers lead to, and asks the loader for nothing (`UX-3290`, `UX-3294`); a name the tables do not give is asked of the loader, behind a wait of about 25 ms at most in the life of an image (`UX-3101`). A filter that kills on a call of the hook's ends the step: `bga doctor` lists them (`UX-3013`). No path takes a buffer of the program's stack (`UX-3012`). Opt-in because unlike the others it runs on a genuinely hot path. Matched against `bst artifact list-contents`, this answers *"which of this element's declared build dependencies did its sandbox never read?"* — the last macro-level gap, and the one problem in `examples/06` that no Plane 1 signal could find. It **refuses rather than guesses**: an element with no observed opens (a statically-linked build looks identical to one that used nothing) or with a truncated read set is reported `uncovered`, never as having unused dependencies; and where a process ended without saying what it opened (killed, by SIGPIPE too), each dependency nobody was seen to open is skipped with the count of such processes (`UX-3292`). A process with threads that leaves by `_exit` writes a reading before its last block or no END at all, so that block says that it left.
5. **The wait for a CPU** (`UX-2283`) — `/proc/self/schedstat` at START and END, on END as `run_ns`, `runq_ns`, `span_ns` and `life_runq_ns` (the wait since the fork), all four or none: a process that ran a second thread, or a kernel without the file, is unmeasured. A process alone in its group with no such words says why in `sched=`: `moved` (off the CPU at every try), `unread` or `other` (`UX-3084`). `bga capture report` prints each element's sum.

### Element attribution: the hardest thing in Plane 2

Every traced process is tagged with its owning BuildStream element (`UX-23`, originally parsed from BuildStream's own `--dir` bwrap option). That parse is a *path convention*, and a real project overrides it: on `freedesktop-sdk`, which sets `build-root: /buildstream-build`, **99.4% of 127,630 processes landed in one bucket that is not an element** (`UX-56`), and every per-element figure was a whole-build figure wearing an element's name.

The fix does not guess. Each sandbox is correlated against Plane 1's own BUILD spans, on the sandbox's **end** edge — chosen by measurement, not by argument: requiring the whole interval inside the span resolved 2 of 9 sandboxes with 7 unmatched, because Plane 1 timestamps a line when the wrapper reads it and every sandbox therefore begins *before* its element's logged BUILD START; matching on the end edge resolved 8 of 9 with none unmatched (`UX-64`). Where the shim recorded the sandbox's commands and the element logs name who runs them, those decide first (`UX-1399`): the sandbox's whole run must then lie in that element's span, from 1.5 s before its START line, which `bst` prints on a one-second tick (`UX-3426`), to 1 s after its end. An element still open when the build was killed is a candidate too, unless its log was read and holds other commands (`UX-3427`), and a sandbox that timing leaves between two elements stays nameless, the FAILURE line that ends a job's log ends it as `: Build` does, and one that nothing names is `unknown`, not its folder (`UX-4467`); the elements that may own it are uncovered, not told that a dependency is never read (`UX-3430`). So is an element with a sandbox whose shim row or whose records are missing (`UX-3580`). A sandbox that no element log describes is not given to the one element left over: a plugin may have run it, so it is nameless too (`UX-3581`). The same work removed an unsound elimination pass: a real project runs more than one sandbox per element, so striking a resolved element from every other candidate set could attribute a sandbox to the *wrong* element.

Measured on a real capture, in order: **0.6% → 14.9% → 86.1%** of processes attributed to a named element. The remainder sits in an explicitly unresolved bucket, and every consumer states its coverage rather than folding it in — including `detect_redundant_operations`, which had been counting that bucket as a second element and thereby sourcing **87% of its claimed recoverable time from an element that does not exist** (`UX-73`).

### What is built on the per-element split

`compute_binary_cost` (`UX-69`) reports, per element, where the CPU actually went — binaries ranked by measured CPU rather than by invocation count, with the single-process case called out separately. On a real capture `cc1plus` is **81.3% of the CPU** of the element that is 43.5% of the build, and `dwz` is **one process holding 138.6s**, a serialization point no job count can help. Ranked by count neither is visible: `as` runs twice as often as `cc1plus` for a tenth of the cost.

`compute_per_element_parallelism` (`UX-32`) reports, per element, the parallelism its native build system *actually achieved* against the `-jN` it asked for - splitting real work processes (compilers, assemblers, linkers) from orchestration that spends its life waiting on children, and emitting two findings: `pinned_to_one_job` (this element asked for `-j1` while its siblings asked for more - the `notparallel` case, invisible to any achieved-vs-requested ratio, since a pinned element gets exactly what it asked for) and `underachieved_requested_jobs`. `detect_redundant_operations` (`UX-23`, rescored by `UX-37`) flags real operations repeated independently across multiple elements' own sandboxes, ranked by *recoverable wall-clock* rather than by process time summed across elements that ran concurrently, and excluding both each element's own build driver (identical across elements by construction, entirely different work in each — `UX-37`) and its own top-level command block, which bwrap's PID namespace identifies structurally rather than by string matching (`UX-73`). `tools/native_trace_to_chrome_trace.py` (`UX-24`) exports Plane 2 traces as Chrome Trace JSON, standalone or combined with Plane 1's own real export for the same run — `bst_native_build_tracer.py run --wrapped-log PATH` captures both planes from one single real `bst build` invocation.

### The jobserver: a subtool behind an import boundary (`UX-901`)

`UX-841`..`UX-852` gave the tracer a second, opt-in mechanism: a token
pool it injects into sandboxes, so several elements' native build
systems (`make`/`ninja` and their wrapped tools) can share the host's
real core count rather than each assuming it owns it. Acting on a
sandbox is a different risk class from reading it - round 126's
minimal-sandbox breakage and `UX-878`'s GCC LTO ICE are both on the
record - so `UX-901` moved it behind an import boundary rather than
distributing it through the capture path: `tools/jobserver/` owns the
pool (`open_jobserver`/`close_jobserver`, `PoolController`, `Broker`,
`create_jobserver_proxies`, the plan/PSI/meminfo readers) and the
ledger (the raw-row reader, the per-element/summary reductions,
`jobserver_auth_style`), and `tools/bst_native_build_tracer.py` is its
only caller. `report_block()` is the one function that crosses back:
every `jobserver*` key `analyze/v7` publishes, built from inputs the
tracer already had to read (the wrapper-policy probe reaches
`bga.progress`; the raw log's pid/tool maps need the tracer's own
stream parser) rather than re-read inside the package. The package
imports the stdlib and itself only (`UX-1466`), and BuildStream when it
runs inside `bst` under `--bst-patch` - never the
tracer, never `bga` - so a capture with `--jobserver off` publishes
every key one with the mode on does, minus the ledger the mode itself
writes, and the code can leave for a separate project of BuildStream
helpers without a call-site hunt. Not a plugin system: nothing here is
discovered or loaded dynamically, and `bga` gains no second one for
anything else this way.

### After the build: the raw log's copy-out, its gzip, and the report's shards (`UX-1430`..`UX-1440`)

The tail is what `bga snapshot` spends after `bst` exits; the round 177 and 178 readings are in
[`perf-snapshot-tail-2026-11-29.md`](../../audits/perf-snapshot-tail-2026-11-29.md).

**Copy-out, then gzip.** The hook's log is written inside the capture's private scratch. In the
`raw log copy-out` phase `publish_raw_log` moves it to its destination (a rename, else a copy); only a
complete move calls `progress.raw_log_ready`, and only from then may `RawLogCompressor` (`bga_snapshot.py`,
`UX-1430`) gzip it, on its own thread, beside the report reading the plain file. The gzip lands under its
own name at `finish`, after the report's last read; the `raw log gzip` phase is that wait. A copy-out
interrupted or refused removes the partial copy, keeps the complete trace owner-only in the scratch and
analyzes nothing (`UX-1434`).

**Shards.** A log of at least 64 MB is parsed in sandbox shards (`UX-1432`, `UX-1439`), one worker process
per usable CPU up to 8, unless a sample puts more than two thirds of it in one shard: then one process
parses it all. Every shard reads the whole log and parses the lines of its own sandboxes (`shard_records`: a
CRC32 of the `inv=` sandbox, modulo the shard count; a record with no sandbox goes to shard 0), so a
ppid chain and its START/END pairing stay in one shard. `FoldShards` runs two phases: A parses, pairs and
joins in each worker; B folds once the parent sends what it resolved across shards. The parent merges the
partials (`Plane2Fold.merge`) as integer sums, minima and maxima, and each first-seen order by the least key
any shard noted, so the merged fold equals one serial pass. `JobserverReads` (`UX-1440`) answers the
jobserver's readers from the same pairing: tool pids are a union, ends a maximum, and pid-to-element is
**order-sensitive**, so each answer carries its rank in the serial pass and the merge keeps the last writer.
The pool escapes are read off the same lines in each shard, which reads the whole ledger for it (`UX-3781`); a log parsed by one process,
or one whose shard's worker died, has them read in the `pool escapes` part. A shard answers what one sandbox decides and drops its processes, and
the parent absorbs each partial as it arrives, so its memory follows the elements and not the processes (`UX-3782`:
`tests/unit/test_the_report_fits_a_budget_per_process.py` holds bytes and calls per process).
The opens are read beside the shards, in a worker of their own, by words and not by an expression a line (`UX-3293`).

**Phases.** `tail.json` names each phase with its stage: `before` (`before the build`) or `after`
(`run directory`, `Plane 2 report`, `raw log copy-out`, `raw log gzip`, `analyze`, `element slice`,
`compare`, `store size`, `timeline`). The `Plane 2 report` phase has parts: `records`, `correlation`,
`fold`, `opens wait`, `declared-vs-used`, `jobserver readers`, `pool escapes`.

## `BST_TRACE_*` — Plane 2 and Plane 3 (`UX-635`)

The capture path has a second namespace the same size, and until
`UX-635` [`cli.md`](../../guides/cli.md#the-environment-bga-reads-ux-630)'s table's population was as wide as the one prefix somebody
typed into the guard. These are not `bga`'s own switches in the sense of
that table: they are how `bga snapshot` drives the `bwrap` shim, the
`LD_PRELOAD` hook and the ptrace spine, and most of them are set *for*
you. The three kinds are separated because a reader needs to know which
is which before touching any of them.

**What you may set, driving a capture by hand:**

| name | what it changes | where |
|---|---|---|
| `BST_TRACE_OPENS` | records `open()` as well as `exec`, forwarded into the sandbox by the shim. The `opens` half of Plane 2, and the more expensive half | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_OPENS_SEEN` | the sandbox's table of path hashes already written, so a path its processes repeat is written once (`UX-1241`); set by the shim, a file on a tmpfs of the sandbox's own beside the bind directory (`UX-3004`) | `tools/native_trace/bwrap_shim.py`, `tools/native_trace/hook.c` |
| `BST_TRACE_OPENS_REFUSED` | the empty file that says a record of this sandbox was refused (`UX-2680`, `UX-3001`); set by the shim per invocation, opens traced or not, in the bind directory, for it is read once the sandbox is gone | `tools/native_trace/bwrap_shim.py`, `tools/native_trace/hook.c` |
| `BST_TRACE_RECC_METRICS` | a host directory (set by `--recc-metrics redirect`, default off): the shim points a sandbox's own `RECC_METRICS_FILE` into one of its own under it, which only that sandbox is given, named by a per-sandbox nonce and read at copy-out (`UX-1808`, `UX-1987`), so a build step reading its own literal path finds nothing; unset, a build's `RECC_*` env is never touched | `tools/native_trace/bwrap_shim.py`, `tools/native_trace/recc_cost.py` |
| `BST_TRACE_SPINE` | turns the ptrace spine on for this element — Plane 3, which sees the processes `LD_PRELOAD` cannot | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_SPINE_POLICY` | `auto`, `on` or `off`; `auto` resolves per element against the census below rather than for the whole build; a sandbox that runs bazel is traced whatever it says (`UX-3062`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_SPINE_CENSUS` | the census `auto` consults to decide whether this element is worth the spine's price | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_NO_INJECT` | `=1` runs the shim through to the real `bwrap` injecting nothing, so a refusal can be told from a capture defect. `bga snapshot --no-inject` sets it | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_DIAGNOSTICS` | a path the shim writes `bwrap`'s own stderr to, so a sandbox that refused says what it objected to | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_ARGV_MAX` | with `BST_TRACE_ARGV_LOG` set, the most `bwrap` invocations the shim records into that log; the default is the shim's `DEFAULT_ARGV_RECORD_LIMIT` (32), a non-integer falls back to it, 0 records none | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_WRAPPER_CAP` | the most tokens one jobserver wrapper (`ld.lld`, `lld`, `lld-link`, `ld.gold`, `mold`, `ninja`) may acquire before running its tool — the pool's own ceiling, set only when `--jobserver` is on (`UX-846`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BST_TRACE_LTO_CAP` | the static `-flto=N` cap the GCC-driver shim (`gcc`/`g++`/`cc`/`c++`) rewrites an already-present `-flto`/`-flto=jobserver`/`-flto=auto` to — default `nproc`, the same ceiling `resolve_jobserver_ceiling`'s own `auto` uses; `bga capture run --lto-cap N` sets it (`UX-880`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BST_TRACE_WRAPPER_DIR_OVERRIDE` | an operator's own wrapper directory (`docs/guides/wrapper-contract.md`), mounted alongside or instead of the shipped one; `bga capture run --wrapper-dir PATH` sets it (`UX-881`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_WRAPPER_MODE` | `augment` (default) or `replace` — whether the operator's directory above adds to the shipped mount or takes its place entirely; `bga capture run --wrapper-dir-mode` sets it (`UX-881`) | `tools/native_trace/bwrap_shim.py` |

**What the capture path sets for you.** Setting these by hand does not
configure a capture, it desynchronises one — the tracer writes them
into the child environment and the shim requires them:

| name | what it is | where |
|---|---|---|
| `BST_TRACE_REAL_BWRAP` | the real `bwrap` the shim shadows and finally executes; the tracer sets it to `shutil.which("bwrap")`, and the shim's `set BST_TRACE_REAL_BWRAP` message is read in [`real-project.md`](../../guides/real-project.md#troubleshooting-plane-2-recorded-zero-processes) | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_BIND_SRC` | the host directory holding the hook and the spine | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_BIND_DST` | where that directory is bound inside the sandbox | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_PRELOAD_SO` | the hook's path *inside* the sandbox, for `LD_PRELOAD` | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_LOG_DST` | where the trace log lands inside the sandbox | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_LOG` | the same path as the hook and the spine read it | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_ELEMENT` | the element a record belongs to — the key Plane 1 joins on | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_INVOCATION` | which invocation of that element, so a retry is not merged into its first attempt | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_INVOCATION_LOG` | the host-side file the shim appends one line to per invocation | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_ARGV_LOG` | the host-side `argv` log, written only when argv recording is on | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_JOBSERVER` | the jobserver FIFO's path; `run --jobserver N` sets it, the shim opens it read-write and injects `MAKEFLAGS=--jobserver-auth` (`UX-679`, a spike) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_JOBSERVER_AUTH` | `fd` or `fifo`, resolved from `--jobserver-auth` before the build starts; the shim reads it to choose which `--jobserver-auth` style to inject (`UX-841`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_JOBSERVER_AUTH_MAP` | `bga capture run --jobserver-auth-override`'s own map (`style:glob[,glob];...`, styles `fd`/`fifo`/`off`/`flto`), resolved in `bga/cli.py` and carried unchanged through `tools/bst_native_build_tracer.py`; the shim's `resolve_auth_override` matches it against the element name and forces the style, ahead of the auto/`compiler_safe` path (`UX-879`, `flto` `UX-880`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_PROJECT_MAX_JOBS` | the project's own `max-jobs`, read once from `bst show` before the build; the shim compares it against each sandbox's own `-j` to tell a `notparallel` pin from an element-level cap (`UX-842`) | `tools/jobserver/shim_policy.py` |
| `BST_TRACE_JOBSERVER_DECISIONS` | the host-side path the shim appends one `{element, max_jobs, decision, kind, policy}` line to per sandbox, folded into the report as `jobserver_decisions` (`UX-842`/`UX-843`). An element the shim probed a sandbox `make` for also carries `sandbox_make` (that `make --version`'s first line) and `auth_style` (`fifo` for 4.4 and up, `fd` below it) (`UX-916`); the shim writes the line once that make has answered, just before it starts the sandbox, and keeps the answer nowhere else (`UX-3360`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_ELEMENT_KINDS` | a JSON `{name: kind}` map, read once from `bst show` before the build; the shim looks its own element up in it to pick a row from the per-kind environment table (`UX-843`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_JOBSERVER_ENV` | `project.conf`'s `variables: {bga-jobserver-env: "NAME=PREFIX,..."}`, re-serialized by the tracer's `_declared_jobserver_env`; for a kind outside the table whose sandbox carries no `MAKEFLAGS -jN`/`JOBS`/`MAXJOBS`, `kind_job_env` sets each `NAME` to `PREFIX` + `BST_TRACE_PROJECT_MAX_JOBS` beside the `MAKEFLAGS` auth, policy `declared_env`; any declared `NAME` BuildStream composed blocks every injection (`recipe_promise` reads `DECLARED`; `-j1` pins, via `parse_element_max_jobs`) and a composed `MAKEFLAGS` keeps its contents (`UX-1304`) | `tools/jobserver/shim_policy.py` |
| `BST_TRACE_ELEMENT_AUTH_MAP` | a JSON `{name: style}` map, read once from a *separate* `bst show --format '%{name}<US>%{public}<RS>'` before the build - each element's own `public: bga: jobserver-auth: fd\|fifo\|off\|flto` annotation, version-controlled in the project; the shim falls back to it in `resolve_auth_override or _annotation_style` only when `BST_TRACE_JOBSERVER_AUTH_MAP` (the command-line override) does not match the element (`UX-882`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_ELEMENT_AUTH_BY_ROOT` | a JSON `{build root: style}` table in the capture's `tmp` (no sandbox binds it), set whenever the pre-build `bst show` produced work-directory keys and then read instead of `BST_TRACE_ELEMENT_AUTH_MAP`: the shim looks up its first `--dir` through `build_root_key`, a root maps to a style only when every element owning it declares that style, and an unreadable table, no root or a miss forces nothing; unset, the flat map stands (`UX-2187`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_SHOW_LATCH` | a FIFO in a 0700 directory beside the bind, its one write end the tracer's: set when the jobserver's `bst show` runs beside `bst build`; the shim reads it to EOF before it opens the jobserver, then merges `BST_TRACE_SHOW_READY` (`UX-2354`) | `tools/jobserver/shim_policy.py` |
| `BST_TRACE_SHOW_READY` | the show's `ready.json` beside the latch, written once before the close: `env` (the project's max-jobs and the kind and annotation tables) and `max_jobs_mismatch` (every record whose max-jobs is not the one the pool opened at) (`UX-2354`) | `tools/jobserver/shim_policy.py` |
| `BST_TRACE_JOBSERVER_REFUSED` | set by the shim itself, never by the tracer: `max_jobs_mismatch` or `show_lost` (no `ready.json`) once `await_show` dropped `BST_TRACE_JOBSERVER`; the sandbox's decision row carries it as `refused` (`UX-2354`) | `tools/jobserver/shim_policy.py` |
| `BST_TRACE_WRAPPER_DIR` | the host path of `tools/jobserver/client/wrappers/`, bound read-only at `wrappers/` under the trace bind (`/tmp/.bst-native-trace/wrappers`; the sandbox root is read-only, measured on examples/06) and prepended to `PATH` ahead of BuildStream's own (`UX-846`; also holds the `flto` shim's `gcc`/`g++`/`cc`/`c++` scripts, `UX-880`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_JOBSERVER_LEDGER` | the in-sandbox path a wrapper appends an acquire or release row to — the same file `PoolController`'s own ticks land in, under the existing trace bind (`UX-846`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BST_TRACE_JOBSERVER_AUDITED` | `1` only when a broker or a self-auditing `PoolController` refunds wrapper holders; a token helper whose `release` row is refused withholds its tokens for that refund, and with it unset returns them itself (`UX-1460` review 2); read by the token helper (`UX-1512`) | `tools/jobserver/client/token.c` |
| `BST_TRACE_JOBSERVER_SUBPOOL` | `off`, `ceiling`, `widen` or `adaptive` (the default): what the `make` wrapper does with a sub-make's own `-jN` under the pool, set from `--jobserver-subpool` and carried into each sandbox (`UX-1543`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BST_TRACE_JOBSERVER_LTO` | `pin` (the default) or `dtlto`: whether the lld wrapper opts a ThinLTO link into `bga-token dtlto` where lld and a matching clang allow it, set from `--jobserver-lto` and carried into each sandbox (`UX-1652`) | `tools/jobserver/client/wrappers/_common.sh` |
| `BST_TRACE_JOBSERVER_AUTH_REQUESTED` | `fd`, `fifo` or `auto`: the `--jobserver-auth` request before it resolves; under `auto` the shim hands a make or autotools element whose `make --version` is 4.4 or newer the FIFO's path (`UX-1862`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_JOBSERVER_POOL` | `dev:ino` of the pool the shim injected, set beside the ledger; a token helper writes rows only when its auth resolves to it, unset or empty books every trusted pool (`UX-1855`) | `tools/jobserver/client/token.c` |
| `BST_TRACE_JOBSERVER_GATE` | the file the `PoolController` writes `green` or `red` to each tick, named only when one runs; the memory gate an `adaptive` relay reads before it borrows past N, red when older than 750 ms (`UX-1543`) | `tools/jobserver/client/token.c` |
| `BST_TRACE_JSGATE` | unset (the default) or `off`: whether the tracer builds `jsgate.so` into the bind under `--jobserver`, and so whether the shim loads it after the hook where a sandbox gets `BGA_TOKEN` and `BST_TRACE_JOBSERVER_POOL`; any other value refuses the capture. The tracer's alone, popped from bst's environment (`UX-1856`) | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_FLTO_ACTIVE` | `1` when *this* element's own `--jobserver-auth-override` resolved to `flto` — and only then: `UX-913` keeps a cmake/meson element's auth without the shims, because `flto/` shadows the staged `cc`/`gcc` with a script that opens on `dirname`, which a staged-toolchain sandbox has not got (`examples/06` exit 255) — set only by `_jobserver_injection`, never by hand; the GCC-driver shim gates its entire strip-auth/rewrite-`-flto` transform on it, since the shim scripts sit in the one wrapper directory every jobserver-active sandbox mounts and would otherwise touch every element's compiler, matched or not (`UX-880`, verifier fix) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_PROXY_DIR` | the host directory holding one jobserver proxy FIFO per element, set only when `run --plan` named an `analyze.json`; the shim looks its own element up in it and injects that proxy's auth instead of the global FIFO's when one exists — its path already lands under `BST_TRACE_BIND_DST`, no bind of its own (`UX-849`, `UX-869`) | `tools/native_trace/bwrap_shim.py` |
| `BST_TRACE_ADMISSION_POOL` | read by nothing since `UX-2611`: the tracer pops an inherited one from bst's environment | `tools/bst_native_build_tracer.py` |
| `BST_TRACE_ADMISSION_BROKER_DIR` | as `BST_TRACE_ADMISSION_POOL` | `tools/bst_native_build_tracer.py` |

**What a test sets to reach a failure path.** The spine's degrade and
refusal branches are unreachable on a machine that *has* `ptrace`, so
these exist to reach them; `bwrap_shim.py` passes a fixed list of
`BST_TRACE_*` through and none of these is on it:

| name | what it forces | where |
|---|---|---|
| `BST_TRACE_SPINE_FAIL_SEIZE` | `PTRACE_SEIZE` fails, taking the branch every machine without `ptrace` takes | `tools/native_trace/spine.c` |
| `BST_TRACE_SPINE_FAIL_CONT_AT` | a named restart site fails; the spine lists the known sites when the name is not one | `tools/native_trace/spine.c` |
| `BST_TRACE_SPINE_DEGRADE_AFTER` | degrades after N events, which is `UX-117`'s hang reproduced on purpose | `tools/native_trace/spine.c` |
| `BST_TRACE_SPINE_SELFTEST` | runs one self-test instead of a capture (`detach-signal`) | `tools/native_trace/spine.c` |
