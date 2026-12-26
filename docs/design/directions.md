# Where `bga` is going: the design directions

This page lists the big decisions about what `bga` should do: the problem,
what was decided, the rules that still hold, and what was turned down. Read
[`architecture.md`](architecture.md) for what the tool is today and
[`roles.md`](roles.md) for who the readers R1-R8 are.

The page holds decisions only. The measurements, the alternatives and the
full reasoning are in
[`directions-arguments.md`](../audits/directions-arguments.md), under the
same numbers. A new direction gets a short section here and its argument in
a page of its own, as [`graph-narrowing.md`](graph-narrowing.md) is for
Direction 21.

**The idea behind all of them.** A build can be perfectly scheduled and
still be badly designed. Early `bga` graded only the schedule: how well the
builders were kept busy on the graph they were given. It never asked whether
the graph itself was good. It is like grading a delivery driver on speed
along a route, and never asking whether the route makes sense.

One test project showed how misleading that is. Chaining six independent
libraries by mistake earned a perfect score, and fixing it lowered the score:

| Build | Wall clock | `efficiency_score` | Share of builder time used |
|---|---|---|---|
| six libraries chained by mistake | 39.6 s | 1.00 | 25% |
| three one-line fixes | 27.5 s | 0.83 | 56% |

So `bga` has to judge the graph and the inside of each element, not only the
schedule. Most directions below follow from that.

**Words used here.**

- **Plane 1** is BuildStream's scheduler log: which element ran when.
  **Plane 2** is what happened inside each element's sandbox: its processes,
  CPU and memory. **Plane 3** is the history in BuildStream's kept logs.
- **Blast radius** is everything that rebuilds when one element changes.
- **Critical path** is the longest chain of elements that must wait for each
  other. The build cannot be shorter than this chain.
- **Pinned** means an element is forced to one job (`-j1`).

**All directions on one screen.**

| Theme | Direction | The decision in one line |
|---|---|---|
| Find what to fix | 1 | Name the problem in the report; do not make people read JSON |
| | 3 | Take new findings from data already captured |
| | 6 | Answer "this repository changed, what rebuilds?" |
| | 11 | Rank what to do next, not what is biggest |
| | 17 | Judge a machine by its busy cores over time |
| | 21 | Rebuild only what really depends on the change |
| Trust the numbers | 4 | See every process, including static binaries |
| | 8 | Every claim carries its evidence |
| | 15 | Handle captures bigger than memory |
| Show the answer | 7 | The page only draws what the JSON already says |
| | 12 | Label values; never show raw JSON |
| | 13 | Group the page into chapters, not slides |
| | 14 | One table of elements, many views of it |
| | 16 | One style guide for the page, enforced by tests |
| Serve a team | 2 | A CI gate that allows growth and stops waste |
| | 5 | Shorten the path to what already works |
| | 9 | Answer questions across many builds |
| | 10 | A release records which data formats shipped |
| Speed the build up | 20 | Share the cores between sandboxes with a jobserver |
| Build `bga` well | 18 | Tests check claims; walks check the reader's journey |
| | 19 | Tools hold the numbers; people review the design |

Each direction's status is `landed`, `partial` or `declined`. `partial`
names the backlog rows that are still open.

## Direction 1: a local helper that says what to fix

**Serves:** R1 first, the person in an edit, build, compare loop; then R2 ([roles](roles.md)).

**Status:** landed — `UX-27`..`UX-40`, and `bga correlate` (`UX-51`).

**Commands:** `bga analyze`, `bga correlate`, `bga whatif`.

**Problem.** The analysis was right, but the report hid it. The test project
had three real problems and the text report named none of them. It printed
"Bottlenecks Identified: 5" without saying which five.

**Decision.**

- Every useful signal reaches the text report, with names, ranked by whether
  a person can act on it.
- Plane 2 says, per element, whether its own build ran in parallel. An
  element pinned to one job is a finding by itself.
- `bga correlate` joins the two planes: Plane 1 says which element matters,
  Plane 2 says why it is slow. "Stop looking inside this one" is also a
  useful answer.
- Advice about builders and jobs rests on measured use, not on
  `builders × max-jobs`, which overstates the real demand.

**Not doing.** Merging the two planes into one timeline analysis.
`architecture.md` says why.

## Direction 2: a CI gate that allows growth and stops waste

**Serves:** R4, whose gate this is, and R6, who pays for every false alarm ([roles](roles.md)).

**Status:** landed — the gate (`UX-39`, `UX-40`), the per-element comparison (`UX-79`) and the CI comment (`UX-115`).

**Commands:** `bga compare`, `bga baseline`.

**Problem.** The build owner's rule is: *adding elements and getting slower is
fine; adding them in a wasteful way is not.* A limit on wall clock cannot say
that. It fires on noise and on honest growth alike.

**Decision.** Gate on occupancy, the share of available builder time that did
work. Three well-placed new elements barely move it. Three chained ones drop
it sharply.

- There is a fixed floor (`--min-efficiency`) as well as a comparison with a
  baseline. A comparison alone lets the build decay 2% at a time.
- "Slower" and "less efficient" have different exit codes, so a pipeline can
  warn on one and fail on the other.
- Limits come from repeated builds of an unchanged project, not from a guess.
- The CI comment names the elements that caused the change and what each cost
  ([how to set it up](../guides/ci-comment.md)).

**Known weakness.** Occupancy rises when elements compete for cores, because
the same work then takes longer. CPU time from Plane 2 is the more honest
measure.

## Direction 3: new findings from data we already have

**Serves:** R2 and R3, who ask what is inside an element and what shape the graph has ([roles](roles.md)).

**Status:** partial — five of the six findings landed (`UX-99`..`UX-104`); the cache-effectiveness gate `UX-92` is blocked, because its pinned capture never produces the cache changes it needs.

**Commands:** `bga analyze`, `bga churn`, `bga cache-trend`.

**Problem.** With the first two directions built, what should the tool learn
to see next?

**Decision.** Use up the data already on disk before adding instruments.
Pick what real builds suffer from most often:

1. **Sandbox overhead**: the time spent staging files, and whether elements
   are too small or too big for it.
2. **Developer tax**: how often an element rebuilds times what it costs, so
   the element that costs the team most in a month comes first.
3. **Configure tax**: the share of the build spent re-asking the same
   configure questions.
4. **Remote cache health**: transfer speed over weeks.
5. **Memory limit**: how many builders fit in the host's memory.

## Direction 4: see every process, including static binaries

**Serves:** R2, whose real cost a blind spot hides, and R1, who acts on it ([roles](roles.md)).

**Status:** landed — `UX-105`..`UX-108`.

**Commands:** `bga capture`, `bga snapshot`.

**Problem.** Plane 2 used `LD_PRELOAD`, which only works on dynamically
linked programs. A static binary such as busybox left no record and no
error, so the report was silently incomplete.

**Decision.** Keep the hook and add a second recorder beside it, the *spine*:
a small `ptrace` tracer that sees every process start and end. The hook is a
guest book that only some visitors sign; the spine is the counter at the door.

- The spine follows process events only, never each system call. That keeps
  it cheap.
- If the tracer fails, the build carries on and the capture says so.
- Coverage is a measured number, not a disclaimer.

**Not doing.** eBPF, process accounting, `fanotify` and the kernel's process
events all need extra privileges. Polling `/proc` misses short processes.

## Direction 5: shorten the path to what already works

**Serves:** R4, for the CI comment, then R1 and R2 ([roles](roles.md)).

**Status:** landed — `UX-112`, `UX-113`, `UX-115`, `UX-116` and `UX-125`..`UX-127`.

**Commands:** `bga doctor`, `bga snapshot`.

**Problem.** The numbers were right, but few people would reach them. A
correct answer behind half a day of setup is an answer nobody gets.

**Decision.** Make what exists easy to use before adding more:

- the CI comment shows a verdict where the reviewer already looks;
- one paragraph answers "what should builders and max-jobs be?";
- `--trace-spine=auto` uses the spine only for elements that need it;
- `bga doctor` checks the setup, and one command runs the whole loop.

**Not doing.** Observing remote execution, until a real user of it exists to
measure against. Direction 17 prices it instead.

## Direction 6: "this repository changed, what rebuilds?"

**Serves:** R2, who owns the repository, and R3, who owns what it rebuilds ([roles](roles.md)).

**Status:** landed — `UX-171`..`UX-174`.

**Commands:** `bga blast`.

**Problem.** Blast radius started from an element, but people change a
repository, a directory or a file. It also counted a `stack` that costs
nothing the same as a real build.

**Decision.** Group elements by the source they share, join what each one
rebuilds, and weigh it by kind and by measured time. `bga blast` answers for
an element, a source or a path.

**Why one repository can be so expensive.** BuildStream treats two kinds of
source differently:

- A `git` source is keyed on its commit. Twenty elements using one repository
  all rebuild on any commit to it, even if each uses only one directory.
- A `local` source is keyed on content. Only elements whose own files changed
  rebuild.

`bga` does not pick a layout for you. It shows what the present one costs, so
the choice is a number and not a matter of taste.

## Direction 7: the page only draws what the JSON already says

**Serves:** R1, R2, R3 and R4, everyone who reads a report rather than its data ([roles](roles.md)).

**Status:** landed — `UX-193`..`UX-214`.

**Commands:** `bga view`.

**Problem.** A browser view was needed, without creating a second analyzer
that could disagree with the first.

**Decision.** The published JSON is the page's only input. The page computes
no number of its own.

- To show something new, publish it in the JSON first. The text report, CI
  and other tools then get it too.
- Units, severities and descriptions live in the schema, so most new fields
  appear without any page change.
- The first screen is for the decision. Everything below it is evidence.
- `bga` has no timeline of its own. Perfetto does that, and the trace goes
  from browser tab to browser tab without being uploaded.
- The server uses only the standard library, listens on localhost and writes
  nothing. The page needs no build step.
- `bga view --export` writes the same page as one file you can attach.

**Changed later.** Timelines began as legacy Chrome JSON, with a protobuf
format left for the day traces grew too big. That day came: see Direction 15.

**Not doing.** A drawing of the whole dependency graph, a dashboard of number
cards, or a frontend framework.

## Direction 8: every claim carries its evidence

**Serves:** R4 and R8, who must trust an answer second-hand, and R1 ([roles](roles.md)).

**Status:** landed — `UX-227`..`UX-230` and `UX-593`.

**Commands:** `bga analyze --explain`.

**Problem.** The report said *what* it concluded and never *why*. A reader who
doubted a verdict had nothing to check.

**Decision.** Each finding, diagnosis and suggested action publishes its own
chain:

```text
claim → the fields it read → the rule that fired → a trace query → what to do
```

The page, the text report, the CI comment and any AI assistant all quote the
same chain. An assistant that has it can explain `bga`; one without it has to
guess.

**Not doing.** Turning the report into a workspace with panels. A document can
be exported, printed and linked to; a workspace cannot.

## Direction 9: questions across many builds

**Serves:** R5, R6, R7 and R8, whom the [role model](roles.md) found unserved.

**Status:** landed — `UX-234`, `UX-594`, `UX-595` and `UX-596`.

**Commands:** `bga snapshot --list`, `--aggregate` and `--capacity`; `bga analyze` at a rate the team sets.

**Problem.** `bga` explained one build at a time. Some questions only have
answers across many: how many builds can this machine carry, why did a
12-minute build take 40 minutes to report, what does build time cost us?

**Decision.** A store of captures is already a measured record of how long
builds take, so build on it, in this order:

1. figures over the whole store: typical and worst durations, cache hits;
2. the time a build was *requested*, so waiting in a queue becomes visible;
3. a model of how busy the machines are and how long builds wait;
4. the cost, at rates the team supplies.

The capacity owner wants full machines and the developer wants empty queues.
These are two ends of one curve, so `bga` shows both and takes no side.

**Not doing.** Monitoring, scheduling builds, or a dashboard product.

## Direction 10: a release records which data formats shipped

**Serves:** R4 and R8, who pin a version, and R1 and R7, who compare with older captures ([roles](roles.md)).

**Status:** landed — the changelog, the version rule, the review condition (`UX-241`) and published tags (`UX-597`, `UX-634`).

**Commands:** `bga release-notes`, for a maintainer.

**Problem.** `bga` reads its own old output. If a newer version changes what a
number means, comparing it with an old capture is wrong, and nothing said so.

**Decision.** Every capture records what produced it, and three things stay
separate:

| Level | Question it answers | Changes when |
|---|---|---|
| format version, such as `analyze/v7` | can I read this document? | that document breaks |
| package version | which `bga` made it? | every release |
| changelog row | which formats shipped together? | every release |

- Two captures may be compared when the formats they use match, whatever the
  package versions are.
- The version number is worked out from what changed in the formats. Nobody
  picks it.
- A release needs a recent documentation review; it does not start one.
- Release notes are generated from the closed backlog rows. Only the opening
  paragraph is written by hand.

**Not doing.** Releases on a calendar. The
[release guide](../contributing/release-guide.md) has the steps.

## Direction 11: rank what to do next, not what is biggest

**Serves:** R1 and R3, deciding where to spend a day, and R8, who funds it ([roles](roles.md)).

**Status:** landed — `UX-260`, `UX-303` and `UX-598`.

**Commands:** `bga analyze`, `bga whatif`.

**Problem.** The report said "fix `toolchain.bst` first" because everything
depends on it. True and useless: everything depends on a toolchain on
purpose. It also ranked eleven near-equal elements as if the order meant
something.

**Decision.**

- Base elements describe the graph's shape. They are reported, but not as the
  next task.
- The first view ranks by time on the critical path, then shows how blast
  radius is spread and which elements are unusual for their kind.
- Publish the spread, not just a rank. "753 dependents" means little;
  "more than 99% of elements" means something.

A percentile helps only when the reader cannot know the scale and the items
are comparable:

| quantity | key | percentile? | why |
|---|---|---|---|
| blast radius | `blast_radius` | **yes** | spans three orders of magnitude, and nobody has a feel for the scale |
| element duration | `element_duration` | **yes** | "is 40 s slow here?" needs the other elements to answer |
| share of the critical path | `share_of_critical_path` | **no** | already a percentage of a known whole |
| sandbox overhead (Plane 3) | `sandbox_tax` | **yes** | the question is whether this element is unusual |
| processes per element (Plane 2) | `process_count` | **yes** | one element with 40,000 processes is the finding |
| confidence, coverage, efficiency | `confidence`, `coverage`, `efficiency_score` | **no** | one number per run, with nothing to compare it to |

A test holds this table to the split in `bga/analyzer.py`.

## Direction 12: label values, never show raw JSON

**Serves:** R1 first, and R3, the two who open the page rather than the data ([roles](roles.md)).

**Status:** landed — `UX-263`..`UX-272`.

**Commands:** `bga view`.

**Problem.** Nested values appeared as a fold labelled `object` with a wall of
JSON behind it. One report had 34 of them.

**Decision.**

- A folded value says what it holds, for example "Blast radius, 44 entries".
  Folding was never the problem; the empty label was.
- Small objects are drawn inside the table cell. Long lists get a fixed
  height, a scroll and a search.
- Lists about the same elements become one table with several columns.
- The existing side navigation gets a second level.

**Not doing.** Choosing the layout by how deeply the JSON is nested: the
trouble was wide lists, not deep ones. Nor a side column showing the JSON
structure. The page answers questions; it is not a data browser.

## Direction 13: chapters, not slides

**Serves:** R1 first, and R7, who read the page top to bottom ([roles](roles.md)).

**Status:** landed — `UX-284`..`UX-286`.

**Commands:** `bga view`.

**Problem.** The page had 48 small sections in a row, most of them about a
quarter of a screen tall. Reading it was tiring, and the proposal was to give
each block exactly one screen.

**Decision.** Group the sections into a few chapters, each named after a
question a reader has. The size of each block was never the problem; the
number of ungrouped blocks was.

**Not doing.** One block per screen. It would make the page 2.6 times longer,
and a table of 1,202 rows never fits one screen. Paging would also break
three things people rely on: `Ctrl-F` finds everything, a link opens what it
names, and the page prints.

## Direction 14: one table of elements, many views of it

**Serves:** R1 and R7 first ([roles](roles.md)).

**Status:** landed — `UX-288`, then `UX-289`.

**Commands:** `bga view`.

**Problem.** The page named elements in 19 tables, but there were only 13
different sets of elements. The end elements that nothing depends on (leaves)
were drawn four times. The page was faithful: the JSON itself published the
same list several times.

**Decision.** Fix the data first, then the page.

- Being in a group is a column, not a separate list: `is_leaf`,
  `on_critical_path`. Each element's facts live in one place.
- A view is a named preset of filter, columns, order and row limit.
  "Critical path" and "Leaves" are presets over the same table.

**Not measured, so not promised.** Small charts in place of percentile
columns, sticky column headers, and one name for the element column
everywhere.

## Direction 15: captures bigger than memory

**Serves:** R1 and R2, whose large project hit this, and R5, who multiplies it ([roles](roles.md)).

**Status:** landed — `UX-296`..`UX-300` and `UX-308`..`UX-312`.

**Commands:** `bga view`, `bga timeline`.

**Problem.** A real project produced a 2 GB capture and `bga view` ran out of
memory. Every event sat in one JSON document that had to be loaded whole, like
having to unload the entire truck to find one box. About 95% of it was never
read.

**Decision.** Seven rules:

1. **Capture computes, view serves.** Opening the page does no work that
   grows with the number of events.
2. **Events are a stream, not a document.** They are written and read piece
   by piece.
3. **The event file is Perfetto's own protobuf format**, and uses its features
   in full: details, dependency arrows, counters and the build's identity.
4. **No new dependency for it.** The writer is one small module.
5. **Analysis reads summaries, not events.** Events are summed up once, at
   capture time.
6. **Large traces are handed over by link**, not copied through the browser's
   memory.
7. **Memory has a tested budget**, on a generated run of about a million
   events.

**Not doing.** SQLite, DuckDB or Parquet as the store, or the protobuf
library. The small summary documents stay JSON, because people read them.

## Direction 16: one style guide for the page

**Serves:** every reader of the page; R1 first ([roles](roles.md)).

**Status:** landed — `UX-302`..`UX-306`.

**Commands:** `bga view`.

**Problem.** Each view chose its own way to draw a value and its own colours.

**Decision.** [`styleguide.md`](styleguide.md) decides how each kind of value
is drawn, how much emphasis a screen may carry, and that colour is never the
only signal. Tests enforce it. When a new kind of value appears, the guide is
changed rather than bypassed.

## Direction 17: judge a machine by its busy cores over time

**Serves:** R4, R2, R3 and R5, whose questions seem to conflict but share one measurement ([roles](roles.md)).

**Status:** landed — `UX-675`..`UX-684` and `UX-739`.

**Commands:** `bga analyze`, `bga sweep`, `bga churn`.

**Problem.** Three questions with one root. Is the build agent the bottleneck?
Should this element be split? Does the graph's shape let the build use the
whole machine?

**Decision.** Measure busy cores against available cores over the whole build,
next to memory. Then four corrections to the usual thinking:

1. **"All cores busy" is not the goal.** Linking and staging are
   single-threaded by nature. What matters is idle cores *while work is
   ready*, and overload. `bga` lists both as time intervals.
2. **Share cores instead of tuning `max-jobs` per element.** A tuned value
   fits one graph on one machine. Sharing is Direction 20.
3. **Remote execution can be priced without installing it.** `bga` estimates
   what more builders, or moving compilation away, would save.
4. **Use expected rebuild cost, not a blast radius limit.** That is how often
   an element changes times what it rebuilds. Split an element when its users
   change at different times; merge two that always rebuild together.

Toolchains and base images are a *declared* foundation tier, reported apart
from the ranking.

**Not doing.** A blast radius limit, since it pushes people to split without
end. Nor watching a remote build.

## Direction 18: tests check claims, walks check the journey

**Serves:** R8, deciding when to release, and everyone who changes `bga` ([roles](roles.md)).

**Status:** landed — `UX-685`..`UX-692`.

**Commands:** none; it is how `bga` itself is tested.

**Problem.** The test suite kept growing, and trying the tool by hand still
found problems every time. Each test checks one claim. A reader uses the whole
page in order, on a real capture.

**Decision.**

1. **A walk is a scripted journey with an answer key.** What it finds becomes
   a test, so the next walk starts further on.
2. **A cheaper model drives the walk; a stronger one judges it.**
3. **A release waits for a walk and a design review** made after the last
   format change. Format changes set the pace, not the calendar.
4. **What a change affects is worked out by a tool**, from one page per area
   of the code.
5. **The specification stays as it is.** The architecture document moves to
   the area pages one area at a time, losing no sentence.

**Not doing.** Walks on a calendar, a new tree of task files, or a rewrite of
the specification.

## Direction 19: tools hold the numbers, people review the design

**Serves:** everyone who changes `bga`, and R8, deciding what may land ([roles](roles.md)).

**Status:** landed — `UX-693`..`UX-703` and `UX-705`.

**Commands:** none; it is how `bga` itself is reviewed.

**Problem.** Complexity grew and comments went stale, because nothing measured
either. Reviewers spent their time on what a tool could check.

**Decision.**

1. **Size and complexity are recorded per file and may only shrink.** The
   worst file is next to be refactored.
2. **Stale comments are mostly old counts and old promises.** So code names no
   round, and a count is either dated or derived.
3. **Checks come in three groups.** Some are fixed automatically. For others,
   today's findings are listed one by one and any new one fails. The slow
   ones run only on GitHub.
4. **A small symbol index answers "who calls this?"** CodeQL follows data flow
   and runs only on GitHub.
5. **A reviewer never repeats what a tool checks.** Changes to a format, a
   hook or a skill get a design review; the rest get a self-review.
6. **Self-review uses the existing `REVIEW.md`**, not a second checklist.

## Direction 20: share the cores between sandboxes with a jobserver

**Serves:** R4, who wants shorter builds, and R5, who sizes the machine ([roles](roles.md)).

**Status:** landed — `UX-841`..`UX-852`, `UX-857`..`UX-859` and `UX-905`; it is a capture option, off by default.

**Commands:** `bga snapshot --jobserver auto`, `bga jobserver`.

**Problem.** Every sandbox believes it owns `max-jobs` cores, whatever its
neighbours are doing. Four busy elements overload the machine, and one long
element leaves most of it idle.

**Decision.** One shared pool of tokens, like a shared set of tools in a
workshop: take one to start a job, put it back when done. `bga` can run this
well because it already sits around each sandbox, measures the machine and
knows the graph.

1. **A pin is respected.** An element pinned to `-j1` never joins, because the
   pin may be hiding a defect in its build.
2. **The pool follows the machine.** It grows when cores are idle and shrinks
   when they are overloaded. Load average is too slow a signal for that.
3. **Cache keys never change.** The setting is added outside what BuildStream
   puts in the key, and a test checks it.
4. **Tools that cannot share get a wrapper.** It takes tokens for them and
   limits their threads.
5. **Lost tokens are found and returned**, for example after a killed process.
6. **The graph sets the priority.** With a plan from an earlier capture, the
   element with the least slack goes first, and heavy elements wait for memory.

**What it saves.** Results depend on the project. On four small elements it
was slower (21.6 s to 22.8 s). On one long element it was clearly faster:

| 16-core reading of `examples/11-serial-giant` | Off | Auto | Change |
|---|---|---|---|
| `pairs`: `max-jobs` 8 | 139.3 s | 112.2 s | −19.5% |
| `cap3`: `max-jobs` 3 | 261.1 s | 112.4 s | −57.0% |

The real-core reading (`UX-905`) is run 36103304381 on a CodSpeed Graviton runner, three repeats per arm; `graviton_arms.sh` (legs `pairs` and `cap3`), started by `codspeed-probe.yml`, reproduces it.

The mode counts as a success when the *wall clock* drops, not when more cores
look busy.

## Direction 21: rebuild only what really depends on the change

**Serves:** R3 first, who decides what to split, then R2, R1, R5 and R8 ([roles](roles.md)).

**Status:** partial — open: `UX-1805`, `UX-1809`..`UX-1811` and `UX-1816`; closed: `UX-1800`..`UX-1804`, `UX-1806`..`UX-1808` and `UX-1812`..`UX-1815`.

**Commands:** `bga churn`, `bga interface-churn`, `bga cutoff`, `bga moves`.

**Problem.** A small change can rebuild half the project. The first idea was
to split interfaces, such as kernel headers and libc, into their own elements.

**What the history showed.** In a year of freedesktop-sdk, 226 commits rebuilt
at least half the project. Interfaces caused 13 of them; build tools caused
137.

**Decision.** The real problem is wider than headers: an element's cache key
covers more than its output depends on. The key is like a postmark. Everyone
downstream reacts to a new postmark, even when the parcel inside is the same.
Closing that gap is the goal, and splitting is only one way:

- Elements that share a source share its key, so splitting them saves nothing
  unless each part gets its own ref or content-based key.
- A script that cuts headers out becomes a dependency of everything itself.
  In freedesktop-sdk such a helper caused more rebuilds than the headers did.
- Splitting libc needs tools that do not run on that same libc.
- Every extra element slows down each `bst` command. At equal gain, prefer
  moves that add none, such as removing a dependency or caching compiler
  output.

`bga` supplies the evidence: how often keys change (`bga churn`), what it
costs, how much a rebuild that changed nothing could have saved
(`bga cutoff`), and which change to make first (`bga moves`). [`graph-narrowing.md`](graph-narrowing.md) has the full study,
and [`early-cutoff.md`](early-cutoff.md) says how to collect the unchanged ones.

**Not doing.** Writing recipes, plugins or changes to BuildStream itself.
Those belong to the graph's owner.
