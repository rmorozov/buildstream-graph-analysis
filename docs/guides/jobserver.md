# When `--jobserver auto` pays

`--jobserver auto` lets an element's `make` borrow the cores the other
builders leave idle. It pays when **one wide element sits on the critical
path running below the host's cores**; elsewhere it costs about one
`bst show`. Every number below, except where a host is named, is a pasted reading from one host:
CodSpeed's Graviton runner, 16 Cortex-A72 cores, cold cache, 3 repeats
per arm, `examples/11-serial-giant/graviton_arms.sh`.

## The extremes

| Graph shape | Off | Auto | Wall | Record |
|---|---|---|---|---|
| One wide element, `max-jobs: 3` on 16 cores (the 8-of-40 server shape) | 261.4s | 112.3s | **−57%** | `UX-905`, runs 36095261434, 36103304381 |
| One wide element, BuildStream's default `max-jobs` (8 on 16 cores) | 139.2s | 112.2s | **−19%** | `UX-905`, run 36086044196 |
| One giant plus 25 single-job elements, `--builders 8` (= 16 − the giant's 8) | 143.6s | 118.3s | **−18%** | `UX-1005`, run 36163582462 |
| Independent parallel elements that already fill every core | 22.6s | 23.6s | +1.1s | `UX-1011`, run 36129369038 |
| Serial chain of `-j1` elements | 30.25s | 30.46s | no change | `UX-679` |
| 4-vCPU cloud runner (2 cores with SMT) | 235s | 233s | −1%, inside noise | `UX-1004` |
| The same size of runner, three freedesktop-sdk changes of 39 to 86 elements | 1287s to 3394s | 1302s to 3421s | +2% (0% to +8%) | `UX-4520` |
| 8 usable CPUs of a Ryzen 9950X, the same three changes, 4 builders and `max-jobs: 8` | 655s to 944s | 618s to 901s | −3% (−6% to +1%) | `UX-4524` |

Medians of three except the last four rows: two single pairs, then six pairs and three, each pair on one runner.

## A fast x86 desktop

Ryzen 9 5950X, 16 cores and 32 threads, medians of three (`UX-1280`):

| Graph shape | Off | Auto | Wall |
|---|---|---|---|
| One wide element, `max-jobs: 3` | 98.4s | 79.8s | **−19%** (before `UX-2501`) |
| One wide C++ element, 125 s of the 135 s compiling | 135.4s | 80.3s | **−41%** |
| One wide C element, 17 s of the 26 s compiling | 26.2s | 24.5s | −7%, ranges touch |
| Four wide C elements in a chain | 44.3s | 41.3s | −7% |
| One giant plus 24 single-job elements | 85.8s | 85.7s | no change (before `UX-2501`) |

Auto shortens only the parallel part of an element, so the saving follows how much of the wall is compiling. The width is
not free: the C++ element ran 26 jobs against 8 on average, 3.4 times the width for 1.9 times the speed, and took 70% more
host CPU and 7.5 GB of memory against 1.4.

What each further slot buys on the same C++ element, medians of three (`UX-2502`):

| Slots | Wall | Host CPU | Peak memory |
|---|---|---|---|
| 8 | 139.0s | 1089s | 1.7 GB |
| 16, one a core | 85.8s | 1197s | 4.3 GB |
| 24 | 81.3s | 1602s | 4.9 GB |
| 32, one a thread | 77.9s | 1865s | 7.4 GB |
| no jobserver, `--max-jobs 32` | 74.0s | 1841s | 7.0 GB |

Slots up to the core count are nearly free: −38% for 10% more CPU. The second thread of a core buys another 9% for 56%
more, so on a shared agent `--jobserver N` at the core count is the better trade. One wide element building alone does not
need a jobserver: raising bst's own `--max-jobs` gives the same width without the capture's fixed cost, about 4 s here.

Several wide elements at once are where the pool pays. Four C++ elements of 256, 128, 64 and 32 units, ready together at 4
builders, medians of three (`UX-2503`):

| Setup | Wall | Host CPU | Peak memory |
|---|---|---|---|
| no jobserver, `--max-jobs 8`, bst's default | 164.6s | 2682s | 7.0 GB |
| no jobserver, `--max-jobs 16` | 137.2s | 3398s | 13.5 GB |
| no jobserver, `--max-jobs 32` | 138.5s | 3932s | 25.3 GB |
| auto | 133.8s | 3592s | 6.9 GB |
| `--jobserver 16 --jobserver-pool fixed` | 146.4s | 2423s | 3.7 GB |

No fixed `--max-jobs` beat auto. The wall is close to a tie with 16 (the ranges touch); the memory is half of it, since the
elements share one pool in place of a full `-j` each. The pool held to the core count beats bst's default on wall, CPU and
memory together.

## What to tell a user

If `bga analyze` shows a wide element on the critical path whose peak
width is its `max-jobs` and below the host's cores, set `--builders` to
the host's cores less that element's `max-jobs`, never under two when two
chains are ready together (`UX-2006`), and turn on auto. On 16 cores with
an 8-wide giant:

```text
bga capture run --jobserver auto . run.json -- bst --builders 8 build all.bst
```

`bga analyze --format text` prints the builder count itself (`UX-1005`). Expect
about 20% on BuildStream's defaults and up to about 55% where `max-jobs`
is capped far below the machine.

That rule is for a **fat host**, one with more cores than the critical
path's `max-jobs`. On a **small host** (cores at or below it) the chain
alone fills the machine and auto has nothing to lend: the rule bottoms
out at one builder. On a **serial chain** (`max-jobs` 1) auto has no
width to give. On 4 vCPUs, 2 builders with 4 jobs each took the time of 4 with 4,
with the pool or without it, and `--max-jobs 1` took 21% to 88% longer
(`UX-4520`).

**On 8 cores, turn the pool on for a build of many elements** (`UX-4524`). Three real changes took 5% and 6% less time
with it, and 1% more, against bst's own 4 builders with 8 jobs. It also ends the choice of `max-jobs`: without the pool,
4 jobs in place of 8 took 2% and 1% less time in two changes and 17% more in the third, and with it 4 and 8 took the
same. `bga analyze` proposes `--jobserver auto` on 8 to 15 cores that the chain alone can fill, where its replay
asks for two builders or more (`UX-4525`). A build of one wide element gains nothing from the pool there
(33.4 s without, 34.7 s with), and it keeps `--jobserver off`.

On any other small host and on a serial chain, `bga analyze` proposes `--jobserver off`,
`max-jobs` at most the cores, and the builders its capacity
recommendation reads off this run's replay. It prints every approach
beside the proposed one: off, auto at the cap, BuildStream's defaults
and the configured pair (`UX-1368`). On the freedesktop-sdk
cold capture (4 cores, chain at 4, run 41226762092):

```text
Builders: 3 with --jobserver off, max-jobs 4 - a small host: 4 cores, no more than the critical path's max-jobs=4, ...
    off: --builders 3 --max-jobs 4 - 3.1 h; proposed
    auto: --builders 1 --max-jobs 4 --jobserver auto - 4.8 h; a 4-vCPU (2-core SMT) auto pair read ... -1%, inside noise; ...
```

## What it costs

- **Host CPU +12% to +15%** for identical work (751s → 842s; 729s →
  841s at `max-jobs: 3`) — mostly the compiler running slower with 16
  jobs on the chip (`cc1` 454s → 540s).
- **Peak host memory 448 MB → 1611 MB** on the `max-jobs: 3` pair. The pool
  narrows when memory runs short; [the next section](#when-memory-is-short) says how.
- **About 2.3s fixed** per build: one `bst show` before the build starts
  (`UX-1011`) - unless it runs beside the build (`UX-2354`). It does when
  nothing bst reads can move `max-jobs` past bga's prediction: argv's last
  `--max-jobs`, else the one config file bst reads, else `min(cores, 8)`.
  An option exporting `max-jobs`, an `(@)` include, a junction target, a
  bare `bst build`, `--plan` or `--bst-patch` keep it first. A
  show that reads another `max-jobs` prints a warning, and no sandbox
  joins. Each capture prints one line naming every step it paid first.

A pool that this host refuses (fewer than 64 more threads or open files, `UX-3961`, or a full disk) costs the capture its pool, not the build: the build runs as without `--jobserver`,
and without `--bst-patch`; stderr says why before it starts, and the report in `jobserver_refused` (`UX-3779`). Such a run is no measurement of the pool.

## When memory is short

Without `--plan`, the pool narrows itself when memory runs short. Four times a second it compares what the running jobs hold
with what is free, and moves by at most one token. Free is what the host has available, or what is left under the tightest
cgroup limit above the capture if that is less.

- **It stops widening** while one more job of the largest size seen would not fit, with one job's worth kept free besides.
- **It narrows** when the jobs already allowed do not fit, or when the kernel reports memory pressure (`some avg10` of
  `/proc/pressure/memory` above 10). It takes back a token nobody holds.
- **It waits before it judges.** While a running job is larger than any that finished in its element, its full size is not known.
  The pool then stays as wide as it is, and only pressure narrows it.
- **It widens again** when another job fits and the build has a use for it.

A narrower pool starts fewer new jobs; it never stops a running one. So the first wave of large jobs, or several that outgrow
all before them at once, can still end in an out-of-memory kill. For a build you know has such jobs, set the width by hand: after
one full build `bga analyze --plane2` prints the number, if not all its jobs fit ([below](#buildstreams-builders-through-the-patch)).

`--bst-patch jobserver` does this differently in three ways:

- When every token is held, stock waits for one to be left unread. The patched pool asks for the next one that `bst` or a make gives back.
- It counts a slot at 4 GiB at most (`--jobserver-slot-memory`), with room for one job of the largest size seen. So one huge job that has ended
  does not keep the pool narrow, and jobs above that size are a risk.
- While memory is the limit, a freed token starts the next ready element in place of widening one that is building
  ([why](#how-many-builders-under-the-patch)).

When memory took a token and the pool then stood narrow for a second or more, the capture ends with one line, such as
`bga: memory kept the pool narrow for 108 s: 15 tokens wide before the longest stretch, 1 at the lowest in it; the longest beside llvm/giant.bst (108 s), whose largest job held 6.0 GiB`.
Only checks where memory itself refused to widen or took a token count, for the time and for the lowest width, so a pool that is narrow because the build
wants no more adds nothing. CPU pressure may have taken some of the tokens between. The widths are those of the longest such stretch. The element is the one
whose job the memory check was about: the largest seen, one that outgrew its own finished jobs, or the largest in a shortage of the last minute. The same figures are in the report, for up to
five elements, as `jobserver_pool.memory.narrowed` (`null` when memory took nothing). Kernel pressure alone names no element.
A pool that CPU pressure narrowed and memory then kept from widening has no line, and neither has one whose first memory row was lost to a full disk.

For the reasons one by one, see `jobserver_pool.decisions.by_cause`. The pool
writes one row per check, so a count of 40 is about 10 seconds. These four are the memory ones:

| cause | action | what the pool did |
|---|---|---|
| `rss_over` | `hold` | wanted to widen; one more job would not fit |
| `rss_unsettled` | `hold` | wanted to widen; a running job's full size is not known yet |
| `rss_over_width` | `withdraw`, `withdraw_held` | the jobs already allowed do not fit: took a token back; `withdraw_held`, only with the patch: asked for one |
| `memory_psi` | `withdraw`, `withdraw_held` | the kernel reported pressure: took a token back; `withdraw_held`: every token was held |

```sh
jq '.jobserver_pool.decisions.by_cause' REPORT.json
```

**With `--plan`** the pool does not measure the running jobs, and of the four only `memory_psi` appears. An element gets no token that its planned
peak leaves no room for; the report counts those in `jobserver_pool.memory.withheld` ([`cli.md`](cli.md)). **With `--jobserver-pool fixed`** the pool never
changes its width, for memory or anything else. The exact sums are in [the protocol page](../design/jobserver-protocol.md#the-memory-gates-sums).

## What not to do

**Do not raise `--builders` alone.** On `13-mixed-graph`, 8 builders read
the same 143.6s as 4, and 32 read about 206s (+44%): the 25 single-job
elements start at once and crowd the giant off the cores. Auto at 32
builders recovers part of it (182s); auto at the safe cap, 8 builders,
reads 118.3s. Sandbox admission (`BGA_ADMISSION=1`) was removed
(`UX-2611`), and `1` with a pool exits 2; `--bst-patch jobserver` gives
one pool over builders and recipe jobs.

**Do not pass `--jobserver 0` for off.** `0` and negative widths exit 2
(`UX-1465`); say `off`. And a large project captured with `--plan`
needs one open file per element: when the tracer cannot raise
the limit it refuses up front, naming both numbers and `ulimit -n`
(`UX-1464`, [`cli.md`](cli.md)).

## One element, not the whole build

Four switches decide what one element gets; read top down, the first
that applies wins (`tools/native_trace/bwrap_shim.py`'s
`_jobserver_injection`):

| switch | where it lives | reaches |
|---|---|---|
| `--jobserver off` | the command line | every element: no pool at all |
| `notparallel: True` (its `make` composed `-j1`) | the element's `variables` | pinned: nothing is injected, the element builds serially, whatever the two rows below say |
| `--jobserver-auth-override 'style:glob ...'` | the `bga capture run` or `bga snapshot` command line | one capture |
| `public: bga: jobserver-auth: style` | the element's `.bst`, committed | every capture of the project |

An element none of them names gets `auto`, and what `auto` gives it
depends on its kind: a kind outside the shipped table (`make`,
`autotools`, `cmake`, `meson`, `cargo`, `pyproject`) joins when BuildStream
composes `MAKEFLAGS`, `JOBS` or `MAXJOBS` into its sandbox
(`kind_job_env`). Without one, it joins only if `project.conf`
declares the variable its plugin reads the width from:

```yaml
variables:
  bga-jobserver-env: "MYJOBS=-j"
```

Each `NAME=PREFIX` entry is then set to `PREFIX` followed by the
project's `max-jobs` (`MYJOBS=-j4`), beside the `MAKEFLAGS` auth, and
`jobserver_decisions` reads policy `declared_env`. An element that
already composes any declared `NAME` owns its width: nothing is
injected, no other `NAME` and no auth (`unknown_kind`), and `MYJOBS=-j1`
reads `pinned`; a value off the declared prefix (`--jobs=1` against
`-j`) blocks injection the same way. A composed `MAKEFLAGS` keeps its
contents, with the auth appended. With
no declaration, or the project's `max-jobs` unread or `1`, the element
gets nothing (`unknown_kind`).

The four styles, for the last two rows:

| style | what the element's `make` gets | use it for |
|---|---|---|
| `off` | no `--jobserver-auth`, no wrappers; the recipe's own `-jN` stands | an element that must keep its own width, or misbehaves in the pool |
| `fd` | the raw `--jobserver-auth=R,W`, never rewritten to `fifo:` or scrubbed | an element on a sandbox make below 4.4 that does **not** do LTO |
| `fifo` | the `fifo:` path form | an element whose sandbox make is 4.4 or newer |
| `flto` | `fd`, plus a GCC-driver shim that strips the auth and rewrites `-flto` to a static cap | an LTO element on a make below 4.4 - `fd` there crashes GCC 13 |

```text
bga capture run --jobserver auto \
    --jobserver-auth-override 'off:giant.bst fd:libfoo-*.bst,libbar.bst flto:llvm.bst' \
    . run.json -- bst build all.bst
```

```yaml
# elements/giant.bst
public:
  bga:
    jobserver-auth: off
```

A long list reads from a file, `@PATH` (relative to the cwd, mixable
with inline groups): one group per line, globs comma- or
whitespace-separated, `#` comments and blank lines skipped. A missing file
or a style outside the four exits 2, naming `PATH:LINE`.

```conf
# overrides.conf  ->  --jobserver-auth-override @overrides.conf
off:giant.bst
fd:libfoo-*.bst libbar.bst
flto:llvm/*.bst   # inside a junction: no junction prefix
```

Globs match the element name, the first matching group wins, and the
flag repeats. A style outside the four is ignored, as is a malformed
`public:` block: the element falls through to `auto`.
The annotation works on a junctioned element too, and forces that
project's element only, even when another project ships the same name
(`UX-2187`). A glob matches the element's name inside its own project,
without the junction prefix (`my_recipe.bst`, not
`toolchain.bst:my_recipe.bst`), in every project that ships it: it
cannot pick one. The rules for every command are in
[Working with junctions](real-project.md#working-with-junctions); the
flag's full entry is in [`cli.md`](cli.md#what-each-flag-does-in-full).

To check it took effect, read the capture's summary on stderr: one
`Jobserver auth: giant.bst forced to off by ...` line per element an
override reached, and a `Warning:` per glob that matched no element in
the build, per annotation on an element the build never ran, and per
annotated style outside the four. The report's `jobserver_decisions`
rows carry the same fact: `forced_style` and `forced_by`
(`command_line` or `annotation`), absent when nothing forced the
element or it was pinned.

## Which build systems join

With an auth in the sandbox, measured on 4 cores with a pool of 2:

| build system | under the pool | what bounds it |
|---|---|---|
| make, autotools, cmake, meson, ninja, cargo | joins | the pool |
| ninja or cargo under a wheel (`pyproject`: meson-python, maturin, setuptools-rust) | joins, except an old ninja with no wrapper, or a sandbox make below 4.4, beside which only a ninja joins, and only where the host's make is newer (`UX-3064`) | the pool |
| libtool | nothing to do: it starts one compiler per call | the make above it |
| ninja's `jobserver_pool.py` (GNOME's meson and cmake elements) | its command joins our pool (`UX-3061`); a count below the element's width runs the script and its own pool | the pool, or that count |
| bazel | never: it clears its actions' environment, `MAKEFLAGS` with it | `--jobs`; `auto` tracing records its actions (`UX-3062`) |
| go, scons, waf, samurai | never: no client in them | their own `-j`; `GOFLAGS=-p=N` for go |

A `pyproject` element composes no width, so what it gets follows its sandbox. With a ninja there the auth goes in `MAKEFLAGS`, and a
`make` its `setup.py` starts then runs in parallel too. With none it goes in `CARGO_MAKEFLAGS`, which cargo reads and make does not.
A project that sets `CARGO_BUILD_JOBS: "%{max-jobs}"` for every element shows a `notparallel` one as `1`. A `cargo` element with `1`
and no other width is pinned: it joins nothing. Where the project composes a width for its make too, the make joins and an empty `CARGO_MAKEFLAGS`
keeps cargo at one `rustc` (`UX-3362`). A wheel with `1` and no other width gets nothing. In an element of any other kind that joins, a cargo
told `1` still takes jobs from the pool (`UX-3540`).
Where a shared `build-root` hides the element's name, its commands (the plugin's `python -mbuild` and `python -minstaller`, with no `make` beside them) say what
it is. To keep one out, annotate it `jobserver-auth: off`; under a shared `build-root`, where an annotation counts only if every element there
has it, set `CARGO_BUILD_JOBS: "1"` in its environment if it composes no other width.

A composed `JOBS` that is a bare number stays as it was, because the recipe
writes the flag (`-j ${JOBS}`, `--jobs=${JOBS}`); `-jN` is emptied, and the
flag goes with it (`UX-3060`). To hold bazel to `max-jobs`:

```yaml
environment:
  JOBS: "%{max-jobs}"
environment-nocache:
- JOBS
variables:
  bazel-build-local: "--jobs=${JOBS}"
```

`--jobs=%{max-jobs}` works too, and costs a rebuild on every host with another
width: BuildStream keys the command's text.

## A sub-make's own `-jN`

A recipe's `make -j8` (or `$(MAKE) -j8`) under the pool would otherwise leave it with a pool of its own
(`UX-1542` reports it). The shipped `make` wrapper reads that `-jN` per
`--jobserver-subpool` (`UX-1543`, `bga capture run`'s flag, passed to the tracer):

| policy | what `make -jN` gets | use it for |
|---|---|---|
| `adaptive` (default) | at most N jobs, more while the pool has an idle token and the memory gate is green; borrowed tokens go back first | most builds: the `-jN` is a habit, the pool decides |
| `ceiling` | at most N jobs, all drawn from the pool | a `-jN` that caps memory or a Makefile racy above N |
| `widen` | the `-jN` dropped: make joins the pool uncapped | a `-jN` known to be a habit |
| `off` | the `-jN` stands: a pool of its own beside ours | comparing against the unwrapped build |

The wrapper finds the `-jN` among make's own arguments. It leaves to make a width in a `MAKEFLAGS=` or `GNUMAKEFLAGS=` word
there (`+=` too), except `-j1` in a `MAKEFLAGS` one, which is a pin (below). Make then opens a pool of its own, which the
gate feeds from ours as it does for one a Makefile sets; where the gate cannot load, that pool is reported (both below).

Under `ceiling` and `adaptive` a make the gate's probe proves gated (`bga-token gate`, one `make
--bga-jsgate-probe` answered by `jsgate.so` itself) is handed its own argv instead, `-jN` and every MAKEFLAGS
assignment as written, and the gate feeds the pool it mints from ours (`UX-1859`). Make's own `-jN forced in submake:
resetting jobserver mode.` (4.2.1: `disabling jobserver mode.`) over that pool is left out, as with no capture there is
no pool to reset (`UX-2758`); a make inside another make's pool still prints it. A
make the probe cannot prove (no `jsgate.so` ld.so loads, a static or launcher make, no `/proc`) is relayed, or, when a
`MAKEFLAGS=` or `GNUMAKEFLAGS=` word beside its `-jN` may give a width, runs on its own argv with a pool of its own (`UX-2042`). A handed-off
make whose gate cannot start its relay says `bga: jsgate: the gate cannot start; make PID runs on its own slot` and
runs one job at a time inside the pool, never ungated.
A make whose flags lost the pool finds it by name (`BGA_POOL`, `UX-1844`): below `make MAKEFLAGS=-j3`, in a recipe that strips
`MAKEFLAGS`, under a `-j1` make. The gate feeds it from there, and with no gate a wrapped make with its own `-jN` on argv joins it.
Under a name that is no longer the pool (its relay killed, its path another file) a gated make runs one job and says
`runs on its own slot`; the ledger holds an `alone` row for it, and it is named no escape (`UX-3921`). A gated make with `-jN` on argv and a second word for its flags (`make -j3 MAKEFLAGS+=-k`) would read
the pool again and run with no limit, so the gate takes the pool's word out of its flags first (`UX-3783`), under `off` too.
A pool the trust rule refuses (an auth naming a closed fd, a regular file, `/dev/null`, a socket, a pipe end of the wrong direction or an `O_PATH` FIFO, with or without `/proc`; `UX-2013`) is never read: for a make with its own `-jN`, or a `MAKEFLAGS=` word that may give one, an earlier `fifo:` auth word that names a live pool takes its place (`UX-2391`); with none make is given `--jobserver-auth=-2,-2` and its own argv, so it runs at its own `-j1`, or at its argv `-jN`, as plain make does with those fds closed (`UX-2012`); gated, inside the pool.
`-j1`, on argv or in a `MAKEFLAGS` assignment there, is a pin under every policy: that make gets no auth, whatever it
appends to `MAKEFLAGS`, and a wrapped make below it is as serial, or with its own `-jN` runs inside the pool (`UX-1849`). A bare `-j` joins the pool uncapped, under every policy but
`off`. A relay whose ledger refuses rows takes no token and says so once, naming the ledger, the errno and the width it
is left with, unless its stderr has no room (`UX-1933`). With no `$BGA_TOKEN`,
or a relay that cannot build its pipe (`/proc` unmounted), the `-jN` is dropped as under `widen` and stderr says
the ceiling was not applied (`UX-1560`); `MAKE` is exported so `$(MAKE)` comes back through the wrapper. With no
`$BGA_TOKEN` a make before 4.4 under a FIFO pool, which cannot read it, still runs `-j1`. An idle relay holds
at most one token. A make started with a closed standard stream would open its pool on that stream, where a recipe's output can replace it; the
gate moves the pool above fd 2, and a make without the gate starts through `bga-token as --hold`, which first fills all but one of
the closed streams from `/dev/null` (`UX-2063`). A `MAKEFLAGS += -jN` inside a Makefile is out of the wrapper's reach; under `--jobserver` the gate
(`jsgate.so`) feeds the pool make mints from ours (under every policy but `off`), and a make before 4.4 run by absolute path gets the `fifo:` auth as
a pair on the same FIFO (`UX-1856`). Still reported: a make started with an emptied environment, a static or renamed make, a recipe that resets `LD_PRELOAD` (an
absolute one before 4.4 there still stops with rc 2; `fd:` is the remedy), and a relay killed before its row.
Under `--jobserver-pool dynamic` `adaptive` borrows only while the controller's gate file is fresh (written
in the last 750 ms) and says `green`. Under `--jobserver-pool fixed` there is no controller and no gate:
`adaptive` borrows on the pool's idle tokens alone, the pool's own width the cap.

## A ThinLTO link through DTLTO

lld has no jobserver client, so the `ld.lld` wrapper pins it at the tokens it holds. `bga capture run
--jobserver-lto dtlto` (`UX-1652`; default `pin`) keeps that pin for lld's own phases and adds
`--thinlto-distributor=bga-token --thinlto-distributor-arg=dtlto --thinlto-distributor-arg=--slots=<width>` (and, under
a `BST_TRACE_WRAPPER_CAP`, `--cap=<cap minus the tokens held>`): each ThinLTO backend runs on one of the wrapper's held
tokens, then on one token read per further backend. It applies only when the real lld's `--help` (`-flavor gnu --help`
for `lld`) names `--thinlto-distributor=`, no word of the link line or of an `@file` it reaches contains
`thinlto-distributor` (a user's own wins, quoted or nested too) and a remote compiler is known (the line's own `--thinlto-remote-compiler=`, else the `clang` beside lld whose
`clang version X.Y.Z` equals lld's `LLD X.Y.Z`); otherwise the pin stays and stderr says why. With a build farm the backends can run there:
[below](#a-thinlto-links-backends-on-the-farm).

## With recc, and without it

The jobserver needs no recc. Its tokens are held by the job a make (or ninja, cargo, or lld through DTLTO) starts,
whatever that job runs, so a project with no recc is the plain case, and every reading in this guide was taken
without it unless it says recc. recc changes where a compile runs, never whether its job holds a token:

| recc | the compile | the token |
|---|---|---|
| none | `gcc` inside the sandbox, a child of make's job | held for the compile |
| a cache hit | none: the result comes from the action cache | held for the hit, returned sooner |
| local execution | `gcc` inside the sandbox, under recc | held for the compile |
| no `RECC_CACHE_ONLY` | run by buildbox-casd on this host, outside the sandbox | held while recc waits, so one token is one compile |

Plane 2 cannot tell the last row from a hit by the process tree and reports it as `recc-compiled-elsewhere` (`UX-1813`,
[`cli.md`](cli.md)). recc's own `RECC_USE_JOBSERVER` gives the token back during that wait, and make then starts more
compiles than the host has slots (13 on 4, `UX-3181`), so a sandbox in the pool gets it empty, which is off. The capture
leaves every other `RECC_*` variable alone unless `--recc-metrics redirect` is given (`UX-1808`; default `off`).

BuildStream with an `execution-service` builds whole elements on the farm, where this host's pool has no part. To keep the
elements here and send their compiles there, see [Compiles on a farm](#compiles-on-a-farm).

## Compiles on a farm

`bga capture run --jobserver auto --bst-patch jobserver --jobserver-farm N ... -- bst ...` (`UX-3182`) builds each element on this host and
lets recc send compiles to BuildStream's own `execution-service`, up to N plus the pool's width at once, except for a while after compiles
are killed or one is let go (both below). While a compile runs there, its make's token goes back to the pool, so another job uses the core;
the token comes back before the compile ends, unless that one is let go. There is no default N: it is how many tokens the farm lends this
host. A compile that finds none left waits for the farm on its own slot, hence the pool's width on top.

What it needs, all of it:

- in `buildstream.conf`, a `remote-execution` block with a `storage-service`, an `execution-service` **and** an `action-cache-service`. Without the last
  recc sends nothing. With either of the last two missing, one line says so and the build is what it is without the flag;
- elements set up for recc as in [examples/19](../../examples/19-recc-cache-only/elements/giant.bst), without `RECC_CACHE_ONLY`, and with the
  toolchain's tree named: `digest-environment: RECC_REMOTE_PLATFORM_chrootRootDigest` on the toolchain dependency. The farm is sent
  that tree before the element runs (once: later elements find it there);
- `RECC_FALLBACK_TO_LOCAL: '1'` on the element, if a farm that refuses or stops should end in a local compile. Without it the
  element fails.

The farm itself, as read with BuildGrid 0.9.9 and buildbox-worker ([`UX-3275`](../backlog/scenarios/UX-3275-the-farm-route-has-only-met-a-stand-in.md)):

- its scheduler accepts the property `chrootRootDigest` (BuildGrid: in `wildcard-property-keys`), and its workers are of buildbox 1.4.12 or newer.
  1.4.7 ends at its first compile;
- **N is no more than the farm gives this host.** A worker that ran 2 at once under N = 24 took 312 s where no farm took 52;
- the scheduler gives up soon on what does not come back, since recc waits without end: `bot-session-keepalive-timeout`, by default 600 s,
  for a lost worker, and `queue-timeout-job-max-age` for a compile that no worker takes. With the second and `RECC_FALLBACK_TO_LOCAL` a farm
  with no worker ends in local compiles; without it the build stands still.

An element with a `remote-apis-socket` that fails is **never kept in the cache as failed**, whoever is at fault: nothing a sandbox says is
proof that it was not the farm. The message begins with the element's own, "Command failed" most often, and adds "a compile sent to the farm failed under
build root ..." where bga's wrapper heard of one, else "not kept in the cache, because this build's compiles go to a farm". The price: an
element with an error of its own is built again by the next `bst build`, and there is no failed build tree to open with
`bst shell --build --use-buildtree`. Build it once without the flag to get one. An element with an open workspace whose first builds fail
starts from nothing each time, since BuildStream goes on from the last build it kept. A failure that was cached before the flag stays:
`--retry-failed` builds the element again, and if that fails too the next build reads the old one.

| What | Reading |
|---|---|
| An element of another architecture | this host cannot build it, so it goes to the farm whole, as BuildStream does today; `jobserver_pool.farm.whole` names it and why |
| An element with no recc | builds here and gains nothing itself; `lent_nothing` names it, or `seats_alone` where its link sent backends. So is one whose compiles bga's wrapper does not see: `make -j1`, `notparallel`, `kind: manual`, recc by its full path. They still go to the farm, on their own slot |
| A link, `recc cc --version`, a configure check that runs `sh -c` | runs as without the flag: only a compile with `-c` lends |
| `RECC_CACHE_ONLY`, `RECC_RUNNER_COMMAND`, `RECC_VERIFY`, set in the environment or a `recc.conf` | that compile runs here, so it lends nothing. The client reads the files that recc reads, in its order: `/etc/recc/recc.conf` for a recc in `/usr/bin` (`<prefix>/../etc/recc` for any other), `~/.recc`, `$RECC_CONFIG_DIRECTORY`, `./recc` (`UX-3393`). A recc built with a prefix that is not where it is installed, or with `RECC_CONFIG_PREFIX_DIR`, reads one more place that cannot be seen from outside: set these in the environment there |
| A recipe's own `make -jN` | lends too, through the relay |
| ninja before 1.13 | fixes its width at the tokens it had, so it gains none; other elements use what it lends |
| A killed compile | its loan is closed at once. The token it lent stays with the job that has it until the pool is over-full, so other jobs can run past the width for that long (17 here on a pool of 4 after 12 of one make's compiles were killed) |
| A killed make | its loans are closed, but the pool's tokens the make itself held are lost, as without a farm; the books say so |
| A finished compile that no token comes back for | is let go, or tools that keep their tokens until they exit (ninja before 1.13) would wait for each other for ever: once no loan was paid for 0.5 s, and 4 s for each one more while its token is not back. While the host is busy or cannot be read, or memory has no room, 4 s, and twice as long for each one more, so a build of long compiles stays near its width (11 at once, not 6, after an hour in a model). Each is one job past the pool's width until a token lies unread (5 at once of 4 in a model where the farm stops) |

The report's `jobserver_pool.farm` counts them: `lent`, `returned`, `forgiven`, `owed`, `faults`, `most_out`, `waited_s` (what finished compiles waited
for a token), and stderr says the same in one line. The rows are in [the protocol](../design/jobserver-protocol.md#event-rows).
What it was measured on, and what is not known yet about a real farm:
[recc-cache-and-farm.md](../design/recc-cache-and-farm.md#5-the-farm-single-compiles).

### A ThinLTO link's backends on the farm

With `--jobserver-farm N` **and** `--jobserver-lto dtlto` (`UX-3180`) the backends of a ThinLTO link go there too, each as one action that bga
submits with `trexe`. The link's own first and last phases stay here. While a backend is away it holds none of this host's tokens, so the link
starts others here on its own; each is counted in N, after any compile that waits. With one of the two flags alone nothing changes.

> **The element's whole environment goes to the farm with each backend, and with it any password or token that is in it.** A compiler, or a wrapper
> around one, may read any variable, and one left out can change the object without a word. The farm keeps the action, so whoever can read
> its storage can read them. Left out are only recc's settings (`RECC_*`) and what names this host's pool (`BGA_*`, `BST_TRACE_*`, make's
> flags, bga's preloads). If an element's environment holds a secret, do not use the two flags together.

What it needs beside the list above:

- `trexe` in the directory of the project's own recc; both are in one buildbox release, and an element that stages recc alone has to add it;
- the clang that lld names, at the same path in the tree that `RECC_REMOTE_PLATFORM_chrootRootDigest` names, with what it loads. A clang that the
  element has built itself is not there;
- N no more than the farm gives this host. With more, backends wait in its queue; the link takes the last ones back, one a free slot, but late;
- `RECC_SERVER` and `RECC_FALLBACK_TO_LOCAL` in the element's environment, and no `recc.conf` in any place recc reads.

| What | Reading |
|---|---|
| A setting of recc's that trexe has no option for (`RECC_CACHE_ONLY`, `RECC_REMOTE_ENV_*`, `RECC_PREFIX_MAP` and every name not known), a `recc.conf`, a flag that lld does not write itself (`-gsplit-dwarf`), an `LD_PRELOAD` that is not bga's, an output with an absolute path or `..` or on another filesystem than the link's directory, an input or a build directory with `:` in its path | the whole link is compiled here, and stderr says once why |
| A variable that is not UTF-8, is over 128 KiB, or is there twice; a sandbox that refuses `waitid` | the same |
| The farm fails a backend, cancels it, loses it or returns an empty object | it is compiled here, and the link sends no more |
| A submission with no answer in 30 s | the same. It holds a slot for that long |
| A farm that takes backends and ends none | once nothing is left to start, each free slot compiles one of them here, the last one sent first; the first good result is used and the other is cancelled |
| A compile here fails, or a process of the link cannot start, while the link has a process of the farm's (their threads count in the same `pids.max` and `ulimit -u`, and their memory in the same limit) | not yet the link's failure: it cancels what it sent, sends no more, and tries that backend once more when none of its clients is left; stderr says so. An error in the code is so compiled twice |
| A copy here that ignores a TERM | gets a KILL 2 s after the farm's result is in or the link is ended |
| A cancellation that cannot start, or an operation whose name is over 131059 bytes | the farm runs that backend to its end, and stderr says that it is not cancelled |
| A host with few descriptors left (`ulimit -n`) | fewer backends are sent; the rest are compiled here |
| A link that fails or gets a TERM | what it sent is cancelled, in 2 s at most |
| A link that gets a KILL | cannot cancel: the farm runs what it had. Its directory `bga-dtlto-*` in the build directory goes all the same, and so do the copies that ran here beside the farm's |

The report counts `seats` (backends sent) and `seats_bad` (those compiled again here) in `jobserver_pool.farm`, only where a link sent one, and stderr
says that the CPU of these elements lacks what the farm spent. `seats_alone` names the elements whose link sent backends while no compile lent.

What it is worth, on one link of 326 bitcode files of LLVM 22, with four cores split between the build and a stand-in farm. **Links have met only
this: a stand-in on the same host, with no real scheduler and no network.** On a real one each backend also carries its bitcode and its imports
there and the object back, and waits for a scheduler. The output was the same,
byte for byte, in every arm.

| the build has | alone | with a farm of | |
|---|---|---|---|
| 2 cores | 44 s | 2 cores | 31 to 33 s |
| 2 cores, debug info | 65 s | 2 cores | 44 to 46 s |
| 1 core | 93 s | 3 cores | 41 to 44 s |

The same link on all four cores of this host took 22 s (32 s with debug info), so a farm is worth it where the host's own cores are the limit.

## Where the pool's own numbers are

A `--jobserver` capture writes them into `plane2.json` (`plane2/v4`, not
printable: `--schema` lists none). `bga` reads some of them (the per-element
token table, an older capture's admission waits, the shares, the decisions, the slots and the
`pool-escape` finding); `jobserver_holds` and `jobserver_waits` have no
reader yet and are a file read. The ledger keys are absent with the mode off, and
`null` (or `{}`), with `unreadable` saying which pass, when the ledger could
not be read whole (`UX-1641`).

| key | what, in which unit | empty means |
|---|---|---|
| `jobserver` | the pool's width in tokens | `null`: the mode was off |
| `jobserver_seed` | the tokens the pool opened with; under `--bst-patch` `max(0, capped_width(ceiling, share) - 1)`, whatever `--builders` says | `null`: the mode was off |
| `jobserver_seed_bound` | what bounded the seed: `max_jobs`, `cores`, `typed` or `cgroup` | `null`: the mode was not `auto` |
| `jobserver_auth` | the `--jobserver-auth` style handed to `make` | `null`: the mode was off |
| `jobserver_pool` | the controller's block: mode, ceiling, seed, moves, `decisions`, `conservation`, `leaks_by_cause`, `token_seconds`, and `farm` with [a farm](#compiles-on-a-farm) ([cli.md](cli.md)) | `null`: the mode was off |
| `jobserver_admission_pool` | the admission pool's size and its total wait | `null`: admission never ran; always so in a new capture, the mode being removed (`UX-2611`) |
| `jobserver_kinds_read` | whether the per-kind table was read before the build | `null`: the mode was off |
| `jobserver_decisions` | per element, `{element, max_jobs, decision}` from the shim; keyed by build directory to its full name, with the shim's own spelling in `dir_tag`, or, when several elements share one, to the element whose sandbox it was (`UX-3940`), with `element` null and the owners in `candidates` where nothing says whose (`UX-2187`); a row a sandbox wrote in another shape is left out and counted in `unreadable.decision_rows` | `[]`: no decisions file |
| `jobserver_wrappers` | per wrapped tool, `{tool, version, policy}` from a host-side probe | `null`: the mode was off |
| `jobserver_shares` | the share of controller ticks with a core idle and tokens still in the pool (`tokens_idle_share`), and with a core idle and the pool empty (`tokens_starved_share`); `ticks` | `0.0` with no tick or no capacity |
| `jobserver_admission_wait_by_element` | per element, admission wait in microseconds | `{}`: no admission wait row; always so in a new capture, the mode being removed (`UX-2611`) |
| `jobserver_pool_series` | `[t_us, pool]` at each tick where the pool changed, plus the first and last | `[]`: no tick |
| `jobserver_refused` | why the host refused the pool, so the build ran without one (`UX-3779`) | the key is absent |
| `jobserver_rows_rejected` | counts of `admission_wait` and tick rows refused as malformed | both 0; the `admission_wait` count is 0 in a new capture, the mode being removed (`UX-2611`) |
| `jobserver_tokens_by_element` | per element, tokens the wrapped tools held and their width series | `{}`: no wrapped acquire |
| `jobserver_tokens_unmapped` | acquires credited to no element, those of a name counted below among them (`UX-3088`); under `--bst-patch` each `bst-scheduler` acquire is one (`UX-2222`) | 0 |
| `jobserver_tokens_withheld` | wrapped-tool names whose held tokens no one element could be credited with: carried by two invocations, by one whose process id came round again and whose own sandbox cannot be told (`UX-3088`), by none with a decision row, or onto an element another name already claims (`UX-2187`) | absent: no invocation map |
| `jobserver_holds` | hold seconds per tool and per element: p50, p95, max of completed holds, `audited` and `open` holds as lower bounds (`UX-1514`) | `{}` per side: no acquire |
| `jobserver_waits` | per element, client `waits` and relay `refill` seconds: p50, p95, max and the share that read fewer tokens than wanted (`UX-1517`) | `null` per side: no measured acquire |
| `jobserver_escapes` | per element, each process that left the pool, its width and saving bound (`UX-1542`) — read by the `pool-escape` finding | `{}`: none left; `null`: no `jsauth=` was read |
| `jobserver_gate` | once per capture: the injected `ceiling`, the shim's `gate` state (`staged`: jsgate.so sits in the bind, not proof a make loaded it; or the reason it is not), and the literal bare `-j` MAKEFLAGS assignments read (`bare_j_assigned`, `bare_j_count`), reported and never a row (`UX-1859`) | `null`: no `jobserver_escapes`; `gate` `unrecorded`: no sandbox wrote one |
| `jobserver_slots` | `by_element`: what its makes, ninjas and wrapped tools wrote as they ended: `clients`, the most slots one held at once beside its own (`slots_peak`), the time they held slots, added over the slots (`slot_time_us`), the time they waited for one (`wait_us`), those that never wrote an end (`unread`) or whose wait is not known (`wait_unread`, a make with its own `-jN` among them), and the makes that found their pool gone and ran one job at a time (`lone_makes`, `UX-3923`). `idle`: the pool's unused slot time (`unused_us`), its split into beside such a client and with none, and `held_us`, all that left the pool, a farm's loans with it, over the time the controller counted (`counted_us`; `gap_us` is the rest). `unnamed`: clients that no element's name was found for (`UX-3742`) | absent or `null`: the mode was off, `--jobserver-pool fixed` (it writes no ledger), or a capture from before; a figure `null`: no client wrote it; `idle` `null`: the ledger did not count the pool's tokens, or `--plan` dealt them out to the elements; its split `null`: a tool that was killed did not say when it ended |

`bga analyze` and the page name the elements that held slots longest and those that waited longest for one.
`make` and ninja (1.13 on) read the pool themselves, so the library that `bga` loads into them counts it there: each token read and given back,
and the time in the call that waits for one with a job ready. A figure with `≥` or "at least" is what the tools that wrote one add up to, where another wrote none. cargo and rustc read the pool too and keep no count; what they
held is in the line "Held by tools with no count or no element's name", taken from the tokens the controller counts four times a second.
An element that waited and never held one reads `waited, got none`; `offered, not drawn` is one that never asked. When the pool
had no slot, free or lent, for half of the build or more, a line says so: with as many builders as slots it opens with none.
A waiting element is not one that loses by it: the wait is time in which one more job could have run.

`jobserver_holds` and `jobserver_waits` are the medians and the longest of the tools `bga` wraps (a linker, `lto1`) alone; they are
empty in a build that wraps none, and only the file has them.

## BuildStream's builders, through the patch

`bga capture run --jobserver auto --bst-patch jobserver ... -- bst ...` (and `bga snapshot --bst-patch jobserver`)
starts `bst` in the interpreter its own console script names, through `tools/jobserver/bst_patch.py`. Nothing on
disk changes: not the wheel, not the project, not a cache key. `--bst-patch` is off by default and stock `bst`
runs without it, as does every `bst show` and `bst artifact log` that `bga` itself runs.

Where not all of a full build's jobs fit in memory, `bga analyze --plane2` says how many do, and the flags that hold
the pool to it (`slot-memory`, `UX-3041`); `bga snapshot --jobserver-fit` sets that number itself from earlier
snapshots ([`cli.md`](cli.md#a-pool-sized-from-earlier-snapshots-ux-3042), `UX-3042`).

Use it when `bst --builders N` and the pool's `max-jobs` multiply: unpatched, `N` builders each run `max-jobs`
compile jobs (up to `N x max-jobs`); patched, one pool caps them all at the ceiling, and lower
[while memory is short](#when-memory-is-short).

| What | Reading |
|---|---|
| Versions | the 29 hashes were read on pip 2.8.0 (Python 3.10), 2.8.1 (3.12) and 2.8.2 (3.10, 3.11, 3.12, 3.13): one digest per object on all six; other pairs are not measured |
| A moved source | `bga: bst-patch: refused: <function> moved on BuildStream <version>; nothing patched`, exit 2, before any setattr; a newer release whose 29 sources match runs patched |
| The check | a first run of the same launcher with `BGA_BST_PATCH=check` (30 s), before the pool opens: hashes, loads `bst_scheduler.py`, runs its selftest |
| Ran | run-context `jobserver.bst_patch` (`jobserver`) and `jobserver.bst_patch_version` (the version the check read, `unknown` if its line named none), absent on a stock capture; `capture-context.txt` carries `bst_patch: jobserver <version>` (`UX-2223`) |
| Live | one stderr line: `bga: bst-patch: jobserver live on BuildStream <version>; ...; 29 hooked sources matched` |
| `bst` it refuses | a shell or nix wrapper, an ELF, a shebang with arguments, a script without `from buildstream._frontend import cli`: name the venv's `bin/bst` after `--`. In a capture that runs inside another the first `bst` on `PATH` is the outer one's: the refusal names the real one (`UX-3779`) |
| Also refused | `--jobserver` off, `--jobserver-pool fixed`, `--plan`, a wrapper command, a `/proc` that is not this pid namespace's |
| A dead `bst` | `UX-2220`: `bst` runs under a keeper (`tools/jobserver/keeper.py`, a child subreaper); a `kill -9`, crash or OOM of `bst` has its sandboxes TERMed (casd last, KILL at 15 s) and its tokens refunded only once they are gone; a clean exit ends nothing. A keeper killed, or one giving up after 45 s, leaves `balanced: null`. `UX-2236`: tokens a plain make held when a tree that did not end clean died read `balanced: null` with `unseen: n`, never false |

`UX-2213`: each BuildQueue's builder past the one in flight holds a vault token (`tool` `bst-scheduler` rows in the
ledger), handed to the next build when one ends, up to a quarter of the slots (`UX-2670`, below); [the protocol page's patched-scheduler row](../design/jobserver-protocol.md#actors) is the contract. CI runs
the check on 2.8.0 and 2.8.2 under Python 3.10.

### How many builders under the patch

Pass `--builders` = the host's cores and leave it. Under the patch it is only the most elements in flight, not a
number to size around a wide element (`UX-2670`):

- the first quarter of the pool's slots, never fewer than two builds, starts elements as soon as they are ready;
- past that, a slot a finished element frees is offered to the elements already building. A ready element gets it only
  if no running make took it within 0.05 s.

So wide elements widen first, and narrow ones fill whatever they leave. On 32 slots about 8 elements keep building
whatever the wide ones want, and the wide ones can share the other 24. The rule in [What to tell a user](#what-to-tell-a-user) (the
cores less the wide element's `max-jobs`) is for runs without the patch.

**This order is off while memory is the limit.** A free slot then starts the next ready element and does not widen one
that is building, because that one may be the element whose jobs do not fit. It is the limit when the largest job any
running element has shown, times the slots plus one, is more than the memory there is: on 124 GB and 32 slots, one job
above about 3.75 GB. One large link is enough, and it lasts until that element ends. Memory pressure sets it too, until every element that ran
at the time has ended, and until the slots it took are back or too few builds ran at once for two minutes to bring one
back. In a model of a 316-element build with its large links last it was on for 1 to 8% of the time; of
one whose widest element links early, 75%, with that element and the other wide one as narrow as before `UX-2670` (4.5 jobs
wide for 6.0). The control rows in the pool ledger say how much, one row each 0.25 s:

```sh
grep -c '"scarce":true' REPORT.json.jobserver_ledger.jsonl
```

A build that has started keeps its slot to its end, so an element that becomes wide late waits for others to finish.
A recipe with its own `make -jN` keeps its tokens in its own pool, so it offers one to whoever waits: up to 15 times a
second while they are taken, once a second while they are not (`UX-2672`). Beside a `make -j16` on 16 slots three ready
elements then start within about 1 to 4 s, and two such makes settle near half the slots each. While an
element ready under its floor waits, several such makes leave it the next token instead of offering it to one another: with
four of them, four waiting builds had all started within 0.3 to 3.6 s in ten runs of ten (`UX-2760`).

### Trying it on your own project

On one host, the same target, the same warm cache state for both runs (`N` = the host's cores):

1. `bga capture run --jobserver off PROJECT_DIR OUTPUT -- /venv/bin/bst --builders N build TARGET`: today's run.
2. `bga capture run --jobserver auto --bst-patch jobserver PROJECT_DIR OUTPUT -- /venv/bin/bst --builders N build TARGET`:
   the patched one; `jobserver.bst_patch` in its run-context, or the `jobserver live` line on stderr, says it was.

Read, in this order: the peak of concurrent compile jobs (off can reach `N x max-jobs`; patched holds at the
ceiling), cores busy, `jobserver_pool.conservation` (balanced on a clean exit), then the wall. One pair is one
reading, not a verdict: the wall moves with cache state, so compare walls only across repeated pairs.

What the patch does not cover yet: an element that goes whole to a remote execution service still takes a local token and under-uses it.

## When a tool does not join the pool

Run `bga jobserver doctor` where the tool runs, such as in a recipe line (`+@bga jobserver doctor`), since a pool can be two open files of the make that runs there, which another shell does not have. It makes the check that a wrapper
makes before it takes a token, and says whether the pool can be trusted, whether it is a FIFO or a pipe, how many tokens are idle in it, or why it was refused
([its answers](cli.md#bga-jobserver)).

## Before the first capture

`bga doctor PROJECT --jobserver [-- bst GLOBAL-OPTS build TARGET]` (`UX-1930`) reads the project's command text and the host and names each hazard above once per element with its row and flag; it never answers clear, and its last line lists the Makefiles, generated code, drivers another program starts and sandbox makes it did not read. Add `--baseline RUN` for the memory check.

## Scenario lab (modelled)

`PYTHONPATH=. python3 tools/vcpu/lab.py TOPO_DIR --out DIR --cores 4,13 --arms off,auto --seeds 1,2,3 [--reference R] [--c5] [--hook-off 13] [--kill S,S] [--acct]`
from a checkout builds a generated topology (`tools/vcpu/topology.py`) with the real bst, bga, pool, controller, wrappers,
make, ninja and cmake at N virtual cores. Each compile step charges the topology's declared seconds to the meter
(`tools/vcpu/accountant.py`), then runs the real tool. `DIR/topo-<sha12>/lab.json` (`bga-lab/1`) is stamped
`"modelled": true`; every capture it names ends `.modelled.json`. The output holds no wall, delta or ordering of
builds: it is the token flow of an uncontended N-core build, said beside each observable.

- Reading a verdict: per run, "passed", or "refused" with the check that refused it (lateness, `start_lag`, tick
  spacing, done-to-EOF, `no_sample`, sensor drift, queued share, free runs, exit, records window), else "failed"
  on any check that fails and "unjudged" on any it cannot judge. A refused run
  prints no costs. `start_lag` is the charge's arrival less the payload's own start, `post-exec; spawn queue
  unmeasured`.
- Reaping: each run is born in its own cgroup v2 (`tools/vcpu/runcg.py`); at the capture's exit its members are
  named under `C6` (a leftover fails that run), then `cgroup.kill`, `populated 0` and `rmdir`. A member still there
  after 5 s is `unreaped` and the next `mark` is refused. The lab refuses before any run without a cgroup it may
  make and join (EACCES without delegation; CI runs under `tools/ci_lab_cgroup.sh`); a SIGKILLed lab's cgroups,
  meter and control dir are removed at the next start or by the lab's `--sweep [CGROUP]`.
- `--c5` re-runs each arm at N 13 with the lab's affinity on all, 1/2 and 3/4 of the real CPUs, N and the meter's
  `t_cap` held: a tool whose reading follows one of c, c+1, c+2, 2c at all three is flagged (`C5a`). A tool sized by
  the online count, which affinity cannot move, is only listed as `suspect, online-sized` (`C5b`); `cannot_see`
  names what neither sees.
- `--hook-off N` adds one run with the hook left out of `LD_PRELOAD`, for the cost table. It is `off` only: a plan
  asking it on `auto`, `fixed` or `patched` (`--hook-off-arm`) exits 2 before the capture starts (no hook END lines, no memory gate reading,
  so the controller would hold the pool at its seed).
- `--kill S,S` (`UX-2332`) adds, per value, one run on each pool arm, N and seed whose `bst` the lab SIGKILLs S s
  after its first `cc1`; its exit check reads the kill (`kill run: bst SIGKILLed`, or `the kill never landed`).
- `--acct` (root) takes over the host's process accounting for the run and turns it off after; without it the cost
  table is the hook's gross rows, `acct not requested` ([cli.md](cli.md)).
- The DTLTO route runs `tests/dtlto_arms.py --model`, `BST_TRACE_WRAPPER_CAP` N, popped at C5a's points.

The harness bounds in `tools/vcpu/lab.py` are provisional unless `--reference R` is given: R repeats on `off`
at the smallest N and on the first pool arm at the largest run first, and every later run is judged on twice their
largest readings (the drift share on twice their worst miss, no finer than one row in the rows compared). `lab.json`'s `bounds` names the source and the runs read; a reference
with no completed `off` run refuses the plan. A drift check that compared no control rows reads `n/a`.

## What is not measured yet

One arm64 host with slow cores carries every row of the first table, and one
x86 desktop the tables after it. The memory-bound giant on x86 (`UX-1280`)
and a real project (`UX-1014`) are open.
