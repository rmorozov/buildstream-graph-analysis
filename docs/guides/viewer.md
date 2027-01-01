# The browser report

What `bga view` draws, chapter by chapter. Every other command is in
[`cli.md`](cli.md); the documents the page reads are
[`json-contracts.md`](json-contracts.md).

## `bga view` — the report in a browser (`UX-193`)

```bash
bga view                 # @last, opens a tab
bga view @prev --no-browser      # prints the url instead
```

A local page over one run's published JSON. `127.0.0.1`, a port the
kernel picks, and a fixed allowlist of documents — nothing else in the
run is reachable, there is no directory listing, and no write method is
answered.

**It moves between runs** (`UX-394`). Three of those documents take a
parameter:

| | |
| --- | --- |
| `blast.json?target=…` | what one element rebuilds |
| `whatif.json?elements=…` | what fixing a set would be worth, or less of one kind of work with `&left=lto%3D0` (`UX-4664`) |
| `?run=<stamp>` | **which snapshot the whole page is of** |

`bga view` is started on one run, but it serves any snapshot in that
project's store: `?run=20260101T000000Z` builds that run's documents on
demand and the page renders them. The header's **⋯** menu holds a picker when the
store holds **two or more** — below that there is no choice to offer,
so there is no control. `?run=` naming a stamp the store does not have
falls back to the run the server was started on, rendered whole rather
than an error page.

The stamp is in the URL, so a link to a run is a link somebody else can
open, and the browser's back button moves between runs.

**The picker is windowed** (`UX-528`). `store.json` carries the last
`STORE_WINDOW = 12` snapshots, not the store: at 100 snapshots the
picker drew 100 options, the store trend 100 rows, and `store.json` was
34,056 B against 4,121 B at 12. The rest is a second document,
`store-all.json`, offered in the manifest and fetched only when a
reader asks for "show all N snapshots" — so a long store costs the page
nothing until it is wanted. A run outside the window is still
reachable: the picker grows a box that takes a stamp, which is the same
`?run=` the menu follows. The window is the same 12 the element
sparklines use (`HISTORY_POINTS_MAX`), because it is the same question
— the last dozen runs of this project.

An **export has no store** — it is one file over one run — so it
renders no picker at all.

**It renders the schema, not the report.** The page asks
`schemas.json` what each key *is* — a duration, a share, a findings
array, a table with these columns — and renders from that. Two things
follow, and both are deliberate:

- A field added to `analyze/v7` appears in the viewer with **no change
  to the viewer**.
- Anything the viewer should show has to enter the published schema
  first, where `--format json`, CI and every external consumer get it
  too.

The page is a handful of files checked into the repository under
`bga/viewer/` — HTML, one stylesheet and a few ES modules — with no
bundler, no npm and no build step. A richer TypeScript app is a welcome *consumer* of these
payloads rather than a replacement: the view-hints below exist so one
can be written without this project blessing a frontend stack.

### Three views that draw (`UX-196`)

The page carries three things a table could not say:

- **The band.** Three bars on one scale: the usual range, what earlier
  builds reached, and this build. In `UX-170`'s **disputed region** the
  last bar ends outside the first and inside the second. `bga view RUN --compare BASELINE` draws it against
  `BASELINE` (an alias, stamp prefix or path) instead of the newest
  earlier run of the same store that
  [counts](ci-comment.md#which-earlier-builds-count) for `RUN`.
- **The store trend.** `--list` made visual. Snapshots that are not
  measurements (failed, interrupted, suspended) have their bar too, and it
  says *not finished*. Every other bar has the build's length and its verdict.
  Each is judged by the last 100 runs of its class, kind and host before
  it, as the band above is (`UX-4005`).
- **The blast explorer.** A box taking a url, a path or an element
  name, answered by `blast.json?target=…`, which calls the same
  function `bga blast` calls. The served answer is byte-identical to
  `bga blast --format json` (`--no-cost`, because a page should not
  block on the full pipeline).

No library is behind the drawings, and nothing is
recomputed in the browser — the payloads already carry the band edges,
the observed extent and the verdict.

```bash
bga snapshot --list --format json     # store/v1, what the trend draws
```

The text listing and this JSON render from the same rows, so the
drawing and the terminal cannot disagree about what is on disk.

### What the capture supports, and where the time went (`UX-202`)

Two things a list of tables could not say:

- **What the capture supports**: *How much of this can I believe?* lists
  what was checked (`UX-4635`) and where and how the run was captured. A failed,
  interrupted or suspended run also says so in a line at the top of
  the page, before any number is read.
- **Where the time went**: *What was lost outside building?*, under *Where
  did the time go?*, has a bar for each part of the time in which no element was building (`UX-4626`),
  and says how much sooner any schedule could finish.

**Every number in both is read from a published field.** Nothing is
computed in the browser but the length of a bar. A gap the JSON does not carry enters `analyze/v7` first, where
`--format json`, CI and every other consumer get it too — which is why
`confidence.band`, `run_instance.incomplete_reason` and
`plane2_coverage` are fields rather than viewer logic.

### Whose analysis the page is showing (`UX-533`)

```bash
bga view @last --reanalyse    # analyse with this build, not the capture's
```

The page serves the analysis the **capture** published, so a run
captured by an older build renders that build's answer. The line at
the foot of the page says which: *analysed at capture by bga X*, *analysed here by
bga X*, or — when the stored file records a contract set this build has
moved past — the same sentence plus how many of `analyze`'s always-published
sections are absent from it, and the command to re-run with.

`--reanalyse` is that command. It analyses the run with this build and
serves that instead; the stored file is **read, never written**, so the
page and the CI comment that quotes the stored analysis do not diverge.
Stale means one of two triggers: the contract set `UX-249` moved
(a build that moved nothing publishes the same set), or the stored
analysis came from another version of bga (`UX-1367`).

### Finding your way around it (`UX-199`)

The side list holds one button for each question of the page, and the search in
the header finds an element, a question, a block, a view of the table or a
program; `/` puts the cursor in it. Every section carries an `id`, and sections collapse (and remember it).
**Show first for** puts first what one role needs, and the **⋯** menu opens
or shuts everything, copies a link to the view, and shows the run as JSON
(`UX-4654`). An exported report keeps all of it, plus the questions
page inlined and the blast search box hidden — it asks a server, and an
export does not have one.

### What the page opens with (`UX-207`)

The first screen is a **decision**, and everything below it is the
evidence for that decision. It says how long the build took, what limits
it and whether the cores had room, then draws the build over its own time:
the critical path, how many elements were building, and how many cores
were busy (`UX-4482`; a run with no host series has the first two). **As
table** holds every build drawn.

Under the drawing is what to fix first (`UX-4624`). A dependency worth more
than any fix is asked about at the top, with the command that replays the
build without it. Then come the fixes: untick one and the sentence over them
says what the rest leave. Each bar is the critical path with that fix and
every one above it. *Why this order* holds what each saves on its own. Where
builders or the scheduler set the length, the ranked fixes lead and the ticks
are under *What if I fix these?*.

`analyze/v7` publishes a `headline` block —
the diagnosis (`chain_bound`, `scheduler_bound` or `inconclusive`), the
ratio it was decided by, what the opportunity is worth, and the three
elements to look at first, each pointing at the finding that reasons
about it. The panel renders that block; it derives nothing, so the
terminal, CI and the page cannot disagree about what should be fixed
first.

### Sections named as questions (`UX-209`)

Sections are titled by the question they answer — *"Where did the
wall-clock go?"*, *"How much faster could this build possibly be?"* —
with the schema key kept as a muted subtitle so an anchor pasted into
an issue still reads. The question is a schema declaration
(`bga:question`), not a viewer table, so it reaches the text renderer
too.

They stand in the page's chapters, each a question too:

```text
What should I do?
Where did the time go?
Was the machine used well?
Which elements, and what if I change one?
How much of this can I believe?
```

A run with an earlier one to compare has one more, *What changed since last time?*. The
schema also names a rail for each section (`decide`, `act`, `prove`,
`investigate`, `raw`), which places one that no chapter names.
A section whose schema declares no rail lands in `raw` — never nowhere.

### One click from investigation (`UX-208`)

- A column can declare that it holds element uids (`role: "element"`),
  and every row of such a table earns the same mark, ⌕: it finds that
  element elsewhere in the report. In the element table the mark is ▸ and
  opens the element under its row. One loop in the renderer, no per-table code.
- Every SQL block has a **Copy** button.
- Tables get a `Top 10 ▾` preset over any declared quantity column; the
  badge still says `10 of 1,202`, because a reader who cannot see the
  denominator cannot tell a filtered table from a small one.

### What to run next (`UX-218`)

The report ends with the next commands, chosen by what this run
measured, with the run path and the element already filled in.

Verbatim from `bga gen-synthetic --store /tmp/bga-demo` then
`cd /tmp/bga-demo && bga analyze @last`, 2026-12-24 (`UX-577`) — the
seed store `UX-330` plants, so this block is **reproducible, not
kept**: the same two commands print the same lines on any
machine. It used to quote a stamp from an `examples/06` store that no
clone has, advising a `compare` that store refused with exit 6.

```text
Next:
  layer02/mod001.bst is the first thing to fix, worth up to 6.6 s: the longest thing on the critical path at 14.4 s, 54.2% of it.
    bga blast layer02/mod001.bst @20260303T091500Z
  Plane 2 measured this run, so the join can say whether layer02/mod001.bst is compute-bound or under-parallelized.
    bga correlate @20260303T091500Z
  Make the change, then capture it again — run it in /tmp/bga-demo.
    bga snapshot -- bst build all.bst
  Whether it helped, read against the elements that did not change where they can say, else a fixed 1%. Three or more runs of one unchanged build, passed as --baseline-run, measure the noise — run it in /tmp/bga-demo.
    bga compare @prev @last
```

Both runs of that store are full runs, which is why the last line is
offered at all: `UX-78` refuses a full baseline against an incremental
candidate with exit 6, so a store whose `@prev` and `@last` differ in
`run_mode` is advised the newest run that *does* pair —
`bga compare @<stamp> @last` — or, where the store holds no such run,
is not advised to compare at all (`UX-577`).

Every line under a reason is a command as `bga` would receive it, and
`UX-326` is why that is worth saying: for six rounds the last two were
not. `bga snapshot <project>` put the project where the *build command*
goes and crashed; `bga compare … --project` named a flag `bga compare`
does not have. Both are now parsed by the parser that would receive
them, in
[`tests/unit/test_the_printed_sentences_are_contracts.py`](../../tests/unit/test_the_printed_sentences_are_contracts.py).

Same list in `--format json` as `next_steps`, and in the page's
decision panel, each in the row of the fix it runs, with a Copy button — one function, so the
terminal, CI and the page cannot advise differently.

**Which** step is right depends on the run, so it is decided in the
pipeline rather than by whatever is reading the report. A chain-bound
build is not told to add builders. A run outside a store is not told to
compare against a previous one it does not have. A run with no Plane 2
report is not told to look inside its elements. Each step names the
published field it follows from, so the advice can be checked against
the number behind it.

### Findings show their evidence (`UX-217`)

A finding is one row: its severity, its title and the next step. Press the
row for the rest (`UX-4484`). A link to a finding opens it, and so does
the browser's own find.

Each finding renders the numbers it was drawn from, in the units the
schema declares them in:

```text
⚠ 12.5% of wall-clock is untracked tail
   category      untracked_tail_us
   category_us   2 ms
   share         12.5%
```

Those are published fields, in published units — `share: 0.125` is a
share and renders as a percentage; `category_us: 2000` is microseconds
and renders as a duration. A finding whose evidence key the schema does
not describe renders it raw rather than guessing at a unit.

More than five findings stand with the question they answer: *Where did the
time go?* holds the ones about the critical path, *Was the machine used well?*
the ones about the cores. A shut chapter says how many it has and how grave the
worst is; press that to read them (`UX-4633`). A section that repeats a
drawing is one line under it, "as a table of N rows".

### A chapter is questions with their answers (`UX-4495`)

Each block of a chapter is one row: its question, and what this run says.
Press it for the figures. A link, **Open everything**, the browser's own find and
print all reach them.

A question that is part of another stands under it, and the searches of a
chapter that found nothing are one line, *Checked, and nothing found*
(`UX-4622`).

### An element opens in its row (`UX-4620`)

Press an element's name in the element table: its card opens under the row,
with what is wrong first, then where its time went. Press it again to shut it.
The filter box reads the columns of every view, so `downstream > 100` works
in the main one.

Where the critical path sets the build's length, the rows stand by
*A fix saves, alone*, the most that it can save, and a line under them says how many built elements
save nothing. An element past the 64 that `bga` prices says *not priced*.
Where it does not, they stand by what they took (`UX-4627`), and an opened
element says what the first screen does of a fix, or that none was priced
(`UX-4670`).
**⋯** holds Copy, the number of rows and what the box reads.

### The shape of the graph (`UX-4634`)

*What shape is this dependency graph?* draws one bar for each level: the first
depends on nothing, and each stands on the one before. A tall bar is work that
can run together; a run of short ones is a chain. The blue part was built in
this run, and the marks under the bars are the critical path.

### What was checked (`UX-4635`)

*How much of this can I believe?* is a list with a mark a row: whether every
task was timed, how many processes were read, whether the records agree, and
what to watch for, such as a build that took some elements from the cache.

### What one change rebuilds (`UX-4628`)

*Which sources rebuild the most?*, under *Which elements, and what if I change one?*,
holds a box. Type an element, a path in the project or a git url, and the page says how many
elements rebuild and how much measured build work that is.

### A page for one recipe (`UX-4665`)

**Open its page**, in an opened element, leads to the recipe's own page: when it ran, where its
CPU went, what it needs and what needs it, and a map of every recipe. A slider for each kind of work, and
a tick for each dependency, answer what the build would take with less of it, which is
[`bga whatif --left`](cli.md#bga-whatif). A saved file asks no server, so it shows the command instead.

### A page for all builds (`UX-4661`, `UX-4663`)

*What changed since last time?* sets this build beside the others: which elements took longer, whether its
length is usual, and what was rebuilt to the same output. **All builds, side by side**, in the **⋯** menu, opens
`many.html`: how long builds take on each kind of machine, how many machines a day needs, what a
year of changes cost and what to change first. An exported report has no store, so it has no such page.

### Why an element is slow (`UX-4630`, `UX-4632`)

With Plane 2, each fix in *What to fix first* says what its element took and
the program that took most of its CPU. An opened element says how long its
processes ran and how long they waited for a free core, then its four costliest
programs. Where a figure was read for a part of the processes, elements or
builds, the page says which part, and never sets it beside the whole. A long wait means the host was full: give it less CPU work or more
cores. *All figures* holds everything measured of it.

### What the CPU was doing (`UX-4631`)

*Where did the time go?* lists the programs that took the most CPU, with what
each one is, such as *lto1, link-time optimization*, and the element that spent
most of it. Every program and every element that ran it are one press under it.

### Whether the machine was used well (`UX-4629`)

Where the host was sampled the chapter opens with a yes or a no: *Yes* where a
core stood idle with work to do for at most 10% of the build, *No* from 50%,
and *Mostly* between them. The cores over time stand first under it.

### Everything about one element, in one place (`UX-216`)

Every element the report discusses has a section of its own, which opens
under its row in the element table (`UX-4620`): what it holds of the critical path, what a fix is worth, what it rebuilds, and —
where Plane 2 saw it — how busy the cores were, how many jobs it asked
for and what it peaked at. The findings that name it are there, and so
is what joins the critical path if you fix it.

Every mention of an element links to it: a table row's ⌕, a
critical-path box, a finding's element list, a top action, a blast-tree
row. A section says where else in the report the element appears, read
from what the page actually drew.

`bga view` before this shipped 19 Inspect affordances on `examples/06`
that resolved to nothing — the anchor scheme and the ids never matched.
The guard now resolves every one of them.

### A link that shows what you were looking at (`UX-211`)

**Copy a link to this view**, in the **⋯** menu. The filter, the
thresholds, the sort, the Top-N, the collapsed sections and the folds
travel in the URL fragment, so what lands in the issue is the view you
built rather than the unfiltered wall. `#floors` still means exactly
what it meant; the state follows a `~`. The hash wins where it speaks
and your own remembered state stands where it is silent — and it works
from an exported `file://` report, where browser storage may not exist
at all.

### Verdicts without the palette (`UX-212`)

Each bar of the trend says its verdict in words, and each bar of the band has its
name, so both survive a grayscale print and a colour-blind reader.

### Interrogating the tables (`UX-205`)

Each table gets a filter box with a row-count badge (`12 of 1,202`) and,
on every quantity column, a threshold typed in that column's own unit.
A table of more than 12 rows opens on ten, but for the critical path's, with a bar in the column it is sorted by;
**Show N more rows** under it shows the rest (`UX-4491`):

```text
> 5s        on a duration column
>= 512mb    on a size column
< 10%       on a share column
```

The unit parses because the schema *declares* what the column is — and
the comparison runs against the published value, never the formatted
text. A cell copies on double-click as its raw value; **Copy N
rows** puts the filtered rows on the clipboard as JSON that parses.

Measured at 4,000 rows: 146 ms to render, 20 ms to filter. There is no
windowed rendering, deliberately — machinery without a measured need is
how a thin viewer stops being one.

### Two drawings, and no DAG viewer (`UX-206`)

- **The chain, drawn** — the critical path in the order it ran, each bar
  from where the one before it ended, on one scale (`UX-4623`). A long chain keeps its
  longest elements, in chain order, in at most eleven rows; the rest
  fold where they stand and open in place (`UX-2924`).
- **The blast tree** — a blast answer as an indented hierarchy, direct
  consumers first, then the closure by depth, each row with its kind
  and measured work. The depth is published in `blast/v2` as
  `blast_tree`; the page does not walk a graph.

A general BuildStream DAG rendering stays deliberately unbuilt — it
answers no question anyone asks. The argument is in
[Direction 7's](../audits/directions-arguments.md#direction-7-the-viewer--a-thin-window-onto-the-json-argued-2026-08-21-round-21).

### The report as one file (`UX-195`)

```bash
bga view @last --export report.html
```

The same page, as an attachment: the run's JSON inlined, the styles and
modules in one packed block, the timeline carried as a `data:` URL. No port, no
server, no network — it opens from a downloads folder, a CI artifact
viewer, or an email.

**A large document travels compacted** (`UX-529`). Past
`DATA_COMPACT_MIN_B` — 200,000 B of JSON — a payload is written as one
gzipped, base64-encoded `application/octet-stream` block instead of
readable JSON text, and the page inflates it on load. Nothing is
refused and nothing is dropped: it is the same document, and a reader
does nothing about it. Measured on the two seeded runs
(`bga gen-synthetic --seed 1`, and the same with `--layers 20
--width 200`):

```text
elements   report.json   gzip+base64   ratio
   1,202       628,335        69,172   0.110
   4,002     2,041,945       193,492   0.095
```

The threshold sits above both committed fixtures (30 KB and 80 KB of
data), so the small exports a person reads in an editor stay readable
and the large ones a person mails stay mailable.

**What it weighs, in three parts.** A report is not "page plus data":
it also carries the JSON Schema for every document in it, so a reader
can ask what a number means with no network. That third part travels
whole whether or not a run has the rows it describes, which is why it
is counted separately (`UX-342`).

Measured in round 65 on a cold two-plane capture of `examples/06`
(38 s, `bga snapshot -- bst build all.bst` against an isolated
`XDG_CACHE_HOME`, then `bga view <run> --export report.html`):

```text
total       520,048 B   508 KiB
  source    283,979 B   54.6%   the modules and the stylesheet
  contract   81,623 B   15.7%   the embedded schemas
  data      154,446 B   29.7%   the payload and the inlined timeline
```

And on the 1,202-element synthetic run
(`bga gen-synthetic /tmp/scale --seed 1`), same round:

```text
total     1,197,665 B  1170 KiB
  source    283,922 B   23.7%
  contract   81,623 B    6.8%
  data      832,120 B   69.5%
```

**Source and contract are the same bytes on both runs** — they are the
page, and a bigger project does not make them bigger. What scales is
the data. On a small project the page is the larger half; on a real one
the data passes it and keeps going, which is the ratio the thinness
rule is about.

Both data figures predate the compaction above: round 80 (`UX-529`)
took the 1,202-element run's data half from 629,385 B to 70,222 B and
the 4,002-element one from 2,042,989 B to 194,536 B. The shape of the
statement is unchanged — the data is still what scales — but the
constant in front of it is an order of magnitude smaller.

> Round 21 measured 638 KiB with the page at 6.0% on the same synthetic
> run, and round 23 measured 158 KiB with the page at 90,611 B on
> `examples/06`. Both are superseded by the figures above — kept
> because a dated measurement is evidence about when the page grew, and
> `UX-132`'s rule is to mark such a figure rather than to rewrite it.
> The page has roughly tripled across rounds 24–64 (the decision panel,
> the rails, the chapters, the table tools, the shape channel, the
> query library) and the embedded contract is new since round 51.

Four ceilings, and they are not all in the same unit. Two are byte
bounds on what is *carried*; one is on what Perfetto has to **draw**,
which is what actually decides whether a big capture opens (`UX-430`);
and one is on the page `bga` itself writes, whatever the run
(`UX-1052`). None is enforced by refusing to write your report — a
report that large is still your report — and each says which one it
was:

| constant | the bound | measured against | when it is the one that bit |
| --- | --- | --- | --- |
| `EXPORT_BUDGET_B` | 8 MiB | the whole written file: source + contract + data | nothing to do; the note says an attachment may not survive it |
| `PAGE_BUDGET_B` | 203,000 B | the **page half**: the file less its data blocks — `index.html`, the stylesheet, and the viewer module gzipped with its loader (`UX-1052`) | nothing; it bounds the viewer `bga` writes, never your run. `--export` prints the page and data halves apart, and a release is held to it |
| `TRACE_BUDGET_B` | 4 MiB | the **gzipped trace** before it is base64-encoded — one part of the data half | the trace is left out and the page names the bound; `bga timeline` renders one beside the snapshot |
| `TRACE_TRACK_BUDGET` | 8,000 tracks | the rows Perfetto opens: one process track per element, one thread track per traced pid — **processes**, not slices, so the spine's second record of one process is not a second row (`UX-406`) | nothing, for an export: it renders again with `--planes 1` and the handoff sentence says it did (`UX-530`). For `bga timeline`, `--planes 1` or `--only-element` narrow what is *drawn* rather than what is carried |

The third is the one a reader is least likely to guess at, because the
byte figure looks fine when it bites: measured on the seeded scale run
at twelve processes an element, the trace is **491 KB against a 4 MiB
bound and 16,832 tracks** (round 83's re-measurement, the same one the
table above carries). `--planes 1` drops the process lanes and is
a 14x reduction there — and 26x at twenty-four processes an element,
since Plane 1's own track count does not move with the process
population (`UX-445`).

`TRACE_TRACK_BUDGET`'s value is one sample and says so — see its
docstring in `tools/bga_view.py`, and `UX-445` for what is still
unmeasured about it.

Since `UX-530` an export **degrades before it refuses**: it renders the
whole timeline, and if that is over either bound it renders again with
`--planes 1` and carries that instead, saying which step it took and
what the whole one would have drawn. Refusal is what is left when every
step `bga timeline` offers is still over. Measured on a capture of the
item's own shape — 8,140 processes over four elements:

```text
both planes    8,152 tracks   8,146 slices     over the 8,000 ceiling
--planes 1         7 tracks       6 slices     carried
```

For CI, put it beside the comment step — see
[`ci-comment.md`](ci-comment.md).

### The Perfetto handoff (`UX-194`)

```bash
bga view --perfetto      # skip the report, hand the timeline straight over
```

`bga view`'s page carries an **Open timeline in Perfetto** button when
the run has one, and `--perfetto` goes there directly. Below 4 MiB the
trace crosses **tab to tab**: the page opens `ui.perfetto.dev`, pings
until it answers, and `postMessage`s the bytes.

**Above 4 MiB compressed, Perfetto fetches it instead** (`UX-299`).
Carrying the trace costs at least two copies of it inside the report
tab — `arrayBuffer()` materialises the whole response and `postMessage`
structured-clones it — before Perfetto decompresses a third in its own;
the `?url=` deep link has none of them. The page finds out which case
it is in with a `HEAD` at the moment you click, because knowing the
size any earlier would mean rendering the trace, which is exactly what
`bga view`'s startup no longer does. The same 4 MiB decides whether
`--export` inlines the trace: above it the exported page says the
trace's size and carries this command instead of the bytes.

**Nothing is uploaded.** It looks exactly like an upload — a public URL
opens and your build data appears in it — so it is worth saying plainly:
ui.perfetto.dev is a static site, the trace is processed in your
browser, and there is nowhere for it to be sent.

The bytes go over gzipped, which Perfetto sniffs itself. Measured on a
real capture of `examples/06` (871 events, both planes merged):

```text
272,964 B  ->  24,782 B   (9.1%, 11x smaller)
```

`--perfetto` needs the server alive while the tab fetches the trace, so
it does not exit the moment the browser launches — Ctrl-C once Perfetto
has it. A run with no build log has no timeline to hand over and
exits **7** rather than opening a page that would 404.

The handoff page also carries a list of **questions worth asking in
Perfetto** (`perfetto.html`, under the button that opens the trace they
ask about) — eighteen paste-ready PerfettoSQL queries, with a control
that swaps in whichever of this run's elements you are asking about.
They are docs, not a feature: the SQL engine is Perfetto's. `UX-373`
merged them in from the separate `sql.html`, whose URL still redirects
here.

**When to press the button.** Beyond the picture at the top, which is 240
steps of the whole build, every number in the report is a total, a
per-element aggregate or a ranking. So a question that needs *when* more
closely, or needs one individual **process** rather than the
element around it, is a question for the trace — and one that does not
is already answered on the page. Ten of the eighteen canned questions
genuinely need the trip; eight are sharper instruments for something
the page has said already.
[`what-the-viewer-answers.md`](what-the-viewer-answers.md) sorts them,
names the three places the report holds the element's answer and the
trace holds the process's, and says which of the eight
[roles](../design/roles.md) the trip actually serves — R1 and R2 only.

**Format**: `bga timeline` writes **Perfetto's own TrackEvent protobuf**
by default, gzipped as a stream, with `--format chrome` for the legacy
Chrome JSON that `chrome://tracing` and any pipeline already parsing it
still want (`UX-298`). Direction 7 argued for the JSON and named its
revisit trigger; `UX-298` is that revisit, so the argument to read now
is the one in `UX-298` rather than the direction that preceded it.

### View-hints v1

Annotations in the JSON Schema, so a renderer does not have to guess
what a number means. JSON Schema ignores keywords it does not know, so
a hinted document validates exactly as before, and `UX-190`'s rule
applies — adding a hint is an addition; changing what one *means* is a
version bump.

| Hint | Says |
| --- | --- |
| `bga:quantity` | `duration_us`, `bytes`, `share`, `count`, `seconds`, `ratio` |
| `bga:severity` | this array is findings; that key carries the severity |
| `bga:columns` | column order for an array of objects |
| `bga:direction` | `lower_is_better` / `higher_is_better` / `neutral`, for signed deltas |

Read them straight out of the tool:

```bash
bga analyze --schema | jq '.properties.total_duration_us'
# { "bga:quantity": "duration_us" }
```

A quantity outside that closed set, or a hint on a key the document
does not declare, is refused when the schema is built — a mistyped hint
is invisible at the point of use, because the renderer just falls
through and prints a plausible-looking raw number.
