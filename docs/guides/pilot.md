# Pilot it in your CI, report-only

> **R4's page** — the CI gatekeeper ([the role model](../design/roles.md)),
> for the first two weeks, before the gate may fail anything (`UX-1288`).
> The full wiring is [`ci-comment.md`](ci-comment.md); this page is the kit.

Every default the gate depends on is reasoned, not measured on your
pipeline: the band window of 10 (`UX-899`), the capture overhead (one
shape, `UX-895`), the jobserver's pool size ("uncalibrated", `UX-1005`).
A pilot measures them. Until it has, the kit **never fails a job on a
verdict**: it comments, and records the verdict.

## What you copy

Two files, then three variables:

| file | goes to | what it is |
|---|---|---|
| [`examples/ci/bga-pilot.sh`](../../examples/ci/bga-pilot.sh) | `ci/bga-pilot.sh` | the kit, CI-agnostic: `setup`, `capture`, `report` |
| [`examples/ci/bga-pilot.yml`](../../examples/ci/bga-pilot.yml) | `.github/workflows/bga-pilot.yml` | the GitHub Actions wrapper; every switch below is in its `env:` |

Set `PILOT_BGA_COMMIT` (a full 40-character commit of this repository),
`PILOT_PROJECT` and `PILOT_TARGET`. Everything else has a default.
Another CI system calls the same three subcommands in the same order:

```bash
ci/bga-pilot.sh setup                       # install, then bga doctor
ci/bga-pilot.sh capture                     # the build, under bga
ci/bga-pilot.sh report > bga-comment.md     # the comment; exits 0
```

## The three steps, and what each costs

**`setup`** installs `bga` from a pinned commit, never from PyPI (the
kit refuses anything but a full sha), into an environment of this job's
own (`UX-4120`), then runs `bga doctor` on the project. It needs `python3`
with `pip` and `venv`. A later step of yours finds that `bga` by the path in
the job's folder, not on `PATH`. Doctor checks `bst`, `bwrap` and the C compiler the capture
compiles its hook with (`UX-1287`). A failing doctor fails **this step
only**: `capture` then runs the plain build and says why. Install time
is not measured here.

**`capture`** runs the build under `bga capture run`, declares its class
(`BGA_BUILD_TYPE`, `BGA_BUILD_VARIANT`) and keeps the run as a bundle in
`PILOT_KEEP_DIR/<type>/<variant>/`. Every build, captured or plain,
appends one line to `PILOT_KEEP_DIR/builds.tsv`. The kit sets no
release: export `BGA_RELEASE` in the job and each capture keeps it
([`cli.md`](cli.md), `UX-4007`). The build's own exit
code is the step's, also where `bga` lost a record and exits with its own.
Where the recording cannot begin, the build runs without it (`UX-4120`). Overhead, the one reading there is (`UX-895`,
[`real-project.md`](real-project.md), Step 0:
CodSpeed Graviton, 16 cores, `examples/11-serial-giant`, n=3 per arm):

| arm | wall | host CPU |
|---|---|---|
| the kit's default (no `--trace-opens`, spine off) | +7.1% | +1.9% |
| `PILOT_TRACE_SPINE=on` | +7.1% | +1.9% |
| `PILOT_TRACE_OPENS=on` | +8.9% | +2.9% |
| both on | +9.3% | +3.2% |

Memory differences between arms sat under 50 MB, inside the uncaptured
build's own spread. One shape on one host: your pilot's first number.

**`report`** runs `bga compare @class CANDIDATE --elements-from-class
--band-from-class --bundles` against the kept tree with both regression
gates and `--format ci-comment` (`UX-1286`). It judges a build twice:

- **By what it built** (`UX-4143`). Each element's CPU time is put beside that
  element's own in the last 15 kept builds of the class, on any
  machine, after the machine's speed is taken out. The build fails when its
  elements together took over 1.10 times the CPU time that their history predicts. This
  needs 10 earlier builds of the class that finished, and 3 elements
  that one of them built. Where CPU times are missing the clock judges, over 1.15 times, and the comment
  says so (`UX-4221`). Bundles that the 0.10.0 kit kept hold the CPU times, so they count.
- **By its total**, against the kept builds of this kind of machine that
  built the same elements. Below 4 kept runs of the class before
  this build that did, the total is not judged: the band needs 3 runs
  besides the two it compares, and the baseline is one of the kept.

A reading that has too little to go by says `not applied` and why, and the
fixed 1% rule is never used. One element far over its usual time is named in
the comment even where its elements together pass, and so is one that is slower by the clock alone: it waited, lost its
`-j`, or was built beside more others. A build that failed is kept and judges nothing
([which builds count](ci-comment.md#which-earlier-builds-count)). `report`
prints the comment, appends one line to `PILOT_KEEP_DIR/verdicts.tsv`,
and exits 0 whatever the verdict. With no
kept build that counts, as for the first of a class, the comment says **NOT JUDGED** and why.

The script and the pinned commit go together: when you copy a newer
script, move `PILOT_BGA_COMMIT` too. An older `bga` does not know `--elements-from-class`, and the comment then says NOT JUDGED.

## Machines that run several jobs, or are kept between them

It does not matter to the kit whether a job has a machine to itself (`UX-4120`):

- **Each job works in a folder of its own**, `$TMPDIR/bga-pilot-<uid>/<job>`, with its own `bga`. A job
  is its project directory, so two jobs with two checkouts never meet. Where two jobs build in **one**
  directory at the same time, give each a `PILOT_JOB`; without it the second builds without `bga`, and
  neither gets a comment. Set it too where your three steps are separate jobs that each check out anew:
  the kit takes a new checkout for a new job, and says that `setup` did not pass.
- **`PILOT_KEEP_DIR` may be shared**, between jobs and between machines. A bundle appears there whole, two
  builds that start in one second get two names (`...Z` and `...Z-01`), and an old bundle is not deleted
  while another job reads it: after a minute of waiting the next build deletes it. On a network disk that
  needs `flock` to work there.
- **Nothing piles up.** `report` removes the build's snapshot, and `setup`
  removes the folders that no step used for a day, such as those of cancelled jobs. The install,
  31 MB, stays in the job's folder until then.
- **A cancelled job ends its build.** `capture` ends it on SIGINT, SIGTERM and SIGHUP, exits with 128 plus the
  signal's number, and keeps nothing of that build but its line in `builds.tsv`. Start it so that your CI's signal
  reaches it: `exec ci/bga-pilot.sh capture` where the step is a shell script. A SIGKILL cannot be passed on.
  A build that does not end by itself is killed after 40 s, or in about 4 s once a second signal comes.

## Every switch

Set any of these in the workflow's `env:` (or the job's environment on
another CI). The kit reads nothing else; no task file or `cli.md` table is
needed to find or turn off one.

| switch | default | values | what it does, and what it costs |
|---|---|---|---|
| `PILOT_BGA_COMMIT` | (required) | a full commit sha | the `bga` installed; pinned, so a pilot never changes tool mid-measurement |
| `PILOT_PROJECT` | `.` | a directory | the BuildStream project the build runs in and doctor checks |
| `PILOT_TARGET` | (required) | an element | built as `bst build TARGET`; or pass the command after `capture --` |
| `PILOT_BGA_REPO` | `https://github.com/rmorozov/buildstream-graph-analysis` | a git URL | where the pinned commit is fetched from — a mirror, if your agents have no internet |
| `PILOT_BUILD_TYPE` | `review` | free text | the class's type (`BGA_BUILD_TYPE`); the workflow sets `night` on the schedule. Two types are two populations |
| `PILOT_BUILD_VARIANT` | (empty) | `name=value,...` | the class's variant (`BGA_BUILD_VARIANT`), e.g. `arch=aarch64` |
| `PILOT_REVIEW_SAMPLE` | `25` | 0-100 | percent of `review` builds captured; the rest build plain, `plain` in `builds.tsv`, and are your overhead control. Other types are always captured; the workflow sets 100 on push to main |
| `PILOT_JOBSERVER` | `off` | `off`, `auto`, a token count | `bga capture run --jobserver`. **Off throughout the pilot** — see below |
| `PILOT_ADMISSION` | `off` | `off`, `on` | sandbox admission, removed (`UX-2611`): `on` with `PILOT_JOBSERVER` not `off` exits 2 before any build, and with `off` does nothing |
| `PILOT_TRACE_OPENS` | `off` | `off`, `on` | `--trace-opens`: the comment's "Declared, never read" column. +8.9% wall against +7.1% |
| `PILOT_TRACE_SPINE` | `off` | `off`, `on`, `auto` | `--trace-spine`: the ptrace spine. No measured cost over the capture alone |
| `PILOT_BAND_WINDOW` | `10` | 3-99 | `--band-from-class N`: how many kept runs of the class form the band |
| `PILOT_ELEMENT_WINDOW` | `15` | 10-99 | `--elements-from-class N`: how many kept runs of the class give the elements' usual times |
| `PILOT_CROSS_HOST` | `off` | `off`, `on` | `--allow-cross-host`: band members and baseline from other machines count. Only for a uniform fleet |
| `PILOT_KEEP_DIR` | `bga-pilot-kept` | a directory | the kept bundle tree and its two `.tsv` files; the workflow restores it from a cache, saves it off pull requests, and uploads the `.tsv` files from every run |
| `PILOT_KEEP_LAST` | `30` | a count | bundles kept per class; older ones are deleted at capture |
| `PILOT_JOB` | (empty) | any text | a name that this job's three steps share and no other job that runs now has, such as your CI's job id. Needed where two jobs build in one project directory at the same time, or the steps have a checkout each |
| `PILOT_ENFORCE` | `off` | `off`, `on` | `on` re-applies exit 4 or 5 to the job where earlier builds of the class judged: the switch from report-only to gating |

`capture run`'s own defaults are `--trace-opens` off and the spine off;
`bga snapshot`'s are on and `auto`, sticky in `.bga/config`. The kit
calls `capture run` and passes all three flags, so the table is what
runs.

## The jobserver stays off

Turn it on with `PILOT_JOBSERVER=auto`; off is `PILOT_JOBSERVER=off`.
The pilot keeps it **off** because it changes the build being measured.
On a container agent its memory gate reads the tightest cgroup limit
where that is below the host's `MemAvailable` (`UX-1282`).

What it does when it is on, from [`jobserver.md`](jobserver.md) (16-core
Graviton, cold cache, medians of 3):

| shape | off | auto | wall |
|---|---|---|---|
| one wide element, `max-jobs: 3` | 261.4s | 112.3s | −57% |
| one wide element, `max-jobs` 8 (BuildStream's default) | 139.2s | 112.2s | −19% |
| independent elements that already fill every core | 22.6s | 23.6s | +1.1s |

It costs host CPU +12% to +15%, peak host memory 448 MB → 1611 MB on
the `max-jobs: 3` pair, and about 2.3s per build. On `13-mixed-graph`, 16
cores, off read 143.6s, auto at 32 builders 182s and auto at the safe cap
(8 builders) 118.3s. Sandbox admission was removed (`UX-2611`);
`--bst-patch jobserver` gives one pool over builders and recipe jobs. The full case is
[`serial-giant-jobserver.md`](../cases/serial-giant-jobserver.md).

With it on, one element can still be kept out or given another style.
The kit passes no extra `capture run` flags, so in a pilot that is the
element's own `public: bga: jobserver-auth: off` (or `fd`, `fifo`,
`flto`); every switch is in
[`jobserver.md`](jobserver.md#one-element-not-the-whole-build).

## What the exit codes mean here

From [`cli.md`](cli.md#exit-codes); the kit's `report` exits 0 on every
one unless `PILOT_ENFORCE=on`:

| `bga compare` | means | the kit |
|---|---|---|
| 0 | compared; no gate failed | comments |
| 4 | its elements took over 1.10 times the CPU time that their history predicts, or 1.15 times the time where the clock judges, or the total is over the band and more than the machine explains (`UX-3424`) — stderr names which | comments; fails the job only when enforcing and one of the two judged |
| 5 | less efficient than a baseline that built the same elements (`UX-4142`) | comments; fails the job only when enforcing and one of the two judged |
| 6 | refused: this build did not finish, or the pair is not comparable | comments, with the reason; the job passes |
| 8 | no kept run of the class before this build counts | comments that nothing was judged; the job passes |

## What two weeks measure

One command reads both files (`UX-4240`):

```bash
bga pilot-results bga-pilot-kept
```

For each class it prints how many builds were judged, how many would have failed the job, what the capture cost against
the uncaptured builds, and whether the class has the history to enforce ([an example](cli.md#bga-pilot-results)). It reads the
files of any version of the kit, so a running pilot keeps its `PILOT_BGA_COMMIT`: run a newer `bga` on your own machine.

What it reads:

- **Overhead on your shape**: `builds.tsv` holds one line per build —
  stamp, type, variant, `captured`, `plain` or `unready` (setup failed, or
  the recording could not begin),
  wall seconds, exit code. The `plain` `review` lines, which the sample
  rate supplies, are the control for the `captured` ones.
- **What judged, and its false alarms**: `verdicts.tsv` holds one
  line per report — stamp, type, variant, `elements`, `band` (the total
  alone was read, or it failed and the elements did not) or `none` (neither), exit code. Lines of older scripts can say `rule`.
  An exit 4 on a change your team judges inert is a false alarm.
- **Whether the windows are right**: `PILOT_ELEMENT_WINDOW` and
  `PILOT_BAND_WINDOW` against the same tree, re-run on kept bundles.

Both files sit in `PILOT_KEEP_DIR`. A pull request's cache is scoped to
that pull request, so the workflow saves the cache off pull requests
only, and every run, pull requests included, uploads both files as the
`bga-pilot-lines` artifact. Each artifact repeats the cached lines
before it, and `bga pilot-results` counts a line once. To read them all:

```bash
for run in $(gh run list --workflow bga-pilot.yml --limit 500 --json databaseId --jq '.[].databaseId'); do
    gh run download "$run" --name bga-pilot-lines --dir "lines/$run"
done
bga pilot-results lines
```

The overhead is read from different builds, so on reviews of all sizes its range stays wide. For a figure of a few
percent, build one commit twice on one machine, with `bga` and without.

Five captures of one unchanged freedesktop-sdk commit spanned **33%**
(`UX-899`) — the reason the gate judges by many builds, not the last one.

## From report-only to gating

Set `PILOT_ENFORCE=on` once your false-alarm rate on your own
population is known and accepted. The kit then fails the job on exit 4
or 5, after the comment is written, where earlier builds of the class judged
it by its elements or by its total. Nothing else changes.

Before you enforce, `bga pilot-results` says under `can enforce` whether the last 10 builds of
the class were judged by its own history: a build that was not (`none` in `verdicts.tsv`) is not gated. Agents of several
CPU models share one history of element times, so a class needs 10 kept builds and not 10 on each. The total is judged
only beside builds of its own kind of machine; `PILOT_CROSS_HOST=on` lets the others count.

Three series of real freedesktop-sdk builds say where that is reasonable, judged by CPU time
([round 352](../audits/round-352.md), `UX-4300`):

| class | nothing slowed, yet red | slowed by 50% or more, and red | enforce? |
|---|---|---|---|
| **reviews**, each builds what its change re-keys | 0 of 60, and 6 of 60 by the clock | 9 of 9 | yes, once 10 builds are kept |
| **nightlies**, each builds the same set | 0 of 15 | 2 of 3 | yes, once 10 builds are kept, 4 of them on the same kind of machine |

By the clock a review is called slow with nothing wrong when its elements build beside more
others than usual. CPU time does not have that fault: no false alarm in 60 builds means under one in 20. That is one
project on one kind of runner, so keep your own class report-only for its first 10 builds and read its comments before you turn this on.
The third night was slowed in an element that builds beside others, and took only 9% longer.

What it does not see:

- **An element that waits**, on a network, a lock or a `sleep`, or that lost its `-j` and builds on one core: it
  uses the same CPU time. The comment names it by the clock, where it took 1.75 times its usual time and 5 s more, and no review fails
  for that alone. One that built just what earlier builds built can still fail by its total or its efficiency. The clock
  named it in 8 of 8 such reviews, and in none of 47 reviews with nothing slowed ([round 356](../audits/round-356.md)).
  In a nightly the efficiency gate sees the idle machine.
  The same holds for an element whose CPU time the capture mostly misses, as one that builds with Go.
- **A slowdown of half the elements or more**, such as a slower compiler, reads as
  a slower machine. Only the total can show it, where the class builds the same
  set each time, as a nightly from an empty cache does.
- **One small element** in a large build moves the sum too little. The
  comment names it where it took 1.25 times its usual CPU time and 5 s more.
- **A build of one or two elements** is not judged.

**A class whose builds take under 30 s is not one to enforce** (`UX-4342`). The efficiency gate's limit of 5 points was read on builds
of 24 s and more, and there and in the total a second that comes and goes is over the limit of a build of 8 s: 2 of 17 such
builds were red with nothing slowed. `bga pilot-results` says so under `can enforce`.

## Not in the kit

GitLab and other CI wrappers (the script is CI-agnostic; only the
workflow is GitHub's), a PyPI wheel, and the jobserver during the pilot.

## When a capture recorded zero processes

A kept bundle with `PLANE 2 CAPTURED NOTHING` in its log, or a capture that
stops on `the bwrap shim at ...`, is read in
[`real-project.md`](real-project.md#troubleshooting-plane-2-recorded-zero-processes).
