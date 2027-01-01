# The web report's visual contract

Written 2026-08-25 (round 41), from the user's brainstorm, while
Direction 15 is executed. This is the style guide for `bga view` and
its export: what a value renders as, what may be colored, what earns
emphasis, and what a drawing owes its reader. It exists for the same
reason the schemas do — so that consistency is a property of rules,
not of whoever wrote the last section.

**Scope, and its sibling** (`UX-306`). This document governs the
**web report**. The repository's *documents* have their own guide —
[`contributing/style-guide.md`](../contributing/style-guide.md) —
and the two do not overlap: nothing here decides a paragraph, and
nothing there decides a pixel. The checklist that routes a change to
whichever applies is item 6 of
[`contributing/fixing-guide.md`](../contributing/fixing-guide.md) §2.

Two standing constraints inherited from Direction 7 and never
suspended here: **the schema decides what things are** (a control is
chosen by declared shape and hints, not by which section is being
rendered), and **everything must survive the export** — a print, a
`file://` open, `filter: grayscale`, a pasted anchor. A pattern that
needs a server or a hover to mean anything is a served-mode
enhancement, never the meaning itself.

## Rules at a glance

The sections below are numbered in the order they were written, and
tests cite those numbers, so they stay. This is the reading order: one
line per section, the rule only; the section holds its measurement and
history, and §7 names its guard. *Binding* is law the page is held to;
*proposed* is not law until accepted and its row filed. A §6e rule is
listed under its topic as `§6e.N`; since round 142 every one is binding.

| topic | § | the rule | status |
|---|---|---|---|
| **What a value renders as** | §1 | a control is chosen by the value's declared shape; raw JSON only in the labeled fold and the JSON toggle | binding |
| | §1a | every schema hint is listed once, here, and nowhere else | binding |
| | §1b | every published field reaches a reader, or the page names the ones that do not | binding |
| | §1d | a command is one monospace line with a copy control, never a list of its words | binding |
| | §1e | an ordered `{reason, command}` array is a runbook, rendered once, never a table; the rail links it, no section repeats it (`UX-1146`) | binding |
| **Drawings** | §2 | a series is a sparkline, a distribution a density strip, each with one sentence and its `n` | binding |
| | §2a | two grades only: annotation beside something, exhibit as the answer, sizes from tokens | binding |
| | §2c | every published distribution draws its strip | binding |
| | §2d | a drawing answers a question; five instruments, and a sixth only where none can | binding |
| | §2e | a ranked map is a sortable table, not a drawing | binding |
| | §2f | a distribution's table twin has one row per published mark | binding |
| | §6 | a drawing carries its sentence, then the drawing, then its `n` | binding |
| | §6e.9 | a drawing's accessible name is its sentence, with a route to its values; a mark says its value, a strip names its outliers | binding |
| **Tables and folds** | §3 | tables open bounded, numbers right, one tool row, folds labeled with a count | binding |
| | §3a | depth is announced; deeper than one level opens in table focus | binding |
| | §3d | table tools appear at the row cap; a one-value column is a sentence; the tools say the count once (`UX-1163`); a link that filters moves focus to its box; an entry naming no View is at the opening View (`UX-1231`) | binding |
| | §3j | a fold bounds its hidden controls, not only its visible rows | binding |
| | §3k | every population opens at a named bound, and the step past it is bounded too | binding |
| **Navigation** | §3b | any section is at most two interactions from the rail | binding |
| | §3c | every chapter question is within reach of the top; chapters fold; total height is §3e's bound | binding |
| | §3h | the side list is the page's questions, one button each, and nothing else; search and every tool stand in the header (`UX-4654`) | binding |
| | §3m | a finding opens as one row: severity, title, next step; its body opens under it | binding |
| | §3n | an element opens as one row, and a block of figures folds under the sentence that answers its question | binding |
| | §3o | a repeat is one line under what it repeats, a table opens on ten rows with the sorted column drawn, and a section's head is one quiet row | binding |
| | §3l | pointer travel is a budget — a control class sits at one place, a journey's travel is bounded | binding |
| | §6e.11 | find-in-page reaches folded content | binding |
| | §6e.10 | two size classes, regular (≥ 60rem) and compact; budgets measured in both; compact stacks pairs and sticks only the header | binding |
| **Budgets** | §3e | landed distance and opened volume are both bounded, per size class | binding |
| | §3f | a bound is enforced at the largest size and in the mode people use | binding |
| | §3g | a budget counts the unit its consumer spends | binding |
| | §5a | repeated text is bounded; distinct blocks may not fall; on the landed page no sentence of eight words or more is said twice - a shared one is said once, under the list (`UX-1146`); with every fold open neither, and a finding or rule drawn elsewhere is named and linked (`UX-1156`) | binding |
| **Header** | §2b | a control's explanation lives with the control; a described value shows its `?` | binding |
| | §3i | the header is at most 72 px: wordmark, run alias and instant, reader picker | binding |
| | §5b | what the header's picker already lists is not drawn again | binding |
| **Colour, type, emphasis** | §4 | no categorical hues; one accent; status tone never alone; one emphasis per block | binding |
| | §4f | four type sizes, and a fifth for the build's length alone; prose lines at most 72 characters | binding |
| | §6e.1 | one outline: one `h1` the run, `h2` chapter at `--font-h1` (the one allowed tie), `h3` section, `h4` block, no level skipped; no two headings ask one question, and a heading holds only its question - fold, chip and JSON toggle sit beside it in its row (`UX-1147`) | binding |
| | §6e.6 | spacing comes from a 4px scale of tokens | binding |
| | §5 | dark is the design surface; light and print carry the same tokens | binding |
| **Controls** | §4c | a control acts on the scope its label names, and acknowledges the press | binding |
| | §6d | every control is one of five resting grades | binding |
| | §6e.4 | one `?` door per block, opening every description in it | binding |
| | §6e.5 | no control is filled with the accent | binding |
| | §6e.7 | a hit area is at least 24x24 px, 44x44 under a coarse pointer | binding |
| | §6e.8 | one focus ring on every focusable element; Tab follows reading order | binding |
| | §6e.13 | one disclosure glyph pair; a fold's label names its content and count | binding |
| **Words** | §1c | a superlative is a measurement | binding |
| | §4a | a description sits behind its `?`; only a declared name or caveat stays inline | binding |
| | §4b | a label drops the payload's unit suffix | binding |
| | §4g | no task id, payload key or producer word in anything a reader sees | binding |
| | §4g.9 | a finding title is at most 100 characters and opens with its number; the because-clause and URL go to its detail | binding |
| | §6e.2 | one concept, one word, on every bga surface (the terminology matrix) | binding |
| | §6e.3 | sentence case everywhere, finding titles included - no trailing colon, no shouted word (`UX-1147`); a plural follows its count | binding |
| | §6e.12 | an absence is one sentence; no separator beside an empty value; a run of zero rows is one sentence; a count carries its separator | binding |
| **Handoffs** | §4d | a handed-over query or command carries this run's values | binding |
| | §4e | a handoff states what it could not carry | binding |
| **Dependencies** | §6b | a library is admitted only on a measured cost | binding |
| | §6c | the browser's primitives come first | binding |
| **Borrowed from Apple** | §6a | the borrowings, what each costs, and what is refused | binding |
| | §6e | the HIG's foundations as thirteen rules, each listed under its topic above | binding |
| **Enforcement** | §7 | every section names its guard, or says why it has none | binding |

## 1. The mapping: published shape → control

The user's rule, adopted whole: **raw JSON on the page is a defect
unless it is deliberate.** What replaces it is this table — the
single dispatch every rendered node goes through. The left side is
what the schema (plus measured shape) says a value is; the right
side is the only control that may render it.

| published shape (+ hint) | control | notes |
|---|---|---|
| scalar + `bga:quantity` | formatted value with `data-raw` | unit per the quantity table; never a bare number |
| scalar enum (declared) | badge | text + tone; tone never alone (§4) |
| boolean / nullable presence | a sentence | "not captured" ≠ "zero" — absence is stated, never drawn; a section's boolean group reads through its `bga:lead` sentence, a lone boolean reads `yes`/`no`, never `true`/`false`, and a null value cell reads `none`, never `—` (`UX-1150`) |
| scalar + `description` | value, and its block's `?` door | the schema's sentence, on demand, beside the value (§2b.3, §6e.4) |
| array of objects | table (§3) | declared columns; distribution strip when §2 applies |
| array of objects + `bga:runbook` | **a runbook** — `ol` of *why, command, citation* | `UX-669` (§1e); rendered once, in the decision panel, and the section is a link to it |
| array of arrays | table of positional columns | `UX-290`; declared `bga:columns` name them, otherwise `#1`/`#2` |
| short scalar array (≤ inline cap) | inline `code` list | existing rule, kept |
| scalar array + `bga:command` | **one monospace command line + copy** | `UX-429`; the same measured shape as the row above, and only the schema knows which it is — a joined-by-comma argv does not run |
| long scalar array | count + folded list | count visible, fold labeled |
| object map, one key per element | table of key/value rows | Direction 12's rule — never a `<pre>` |
| object map or array + `bga:keyed_by` (elements, tasks, binaries) | **table with a declared, linked key column**, whatever its length | `UX-1186` (D2): every row carries `data-element` with its Inspect link, or `data-binary`; Focus dims its other rows and never folds it; the jump box lists its keys from the payload; on an array the hint names the key columns; never unrolled into a `dl` |
| small keyed object | definition list | the `pairs` pattern: at most `TABLE_OPENS_BOUNDED_ABOVE` (40) scalar pairs about one subject (`UX-1186`, D2) |
| ordered numeric series (`bga:series`) | **sparkline + one sentence** | §2; the hint's value names the unit of one step, so the sentence can say it (`UX-303`) |
| percentile/distribution object (`bga:distribution`) | **density strip + stated n** | §2; the hint's value names the key holding the sample count (`UX-303`) |
| published total and its parts (`bga:decomposition`) | **decomposition bar + one sentence** | §2d; each part named by its path |
| published values on one axis (`bga:interval`) | **interval + one sentence** | §2d; each value named by its path |
| the build over time (`build_over_time`) | **lanes on one time axis** | §2d; the decision's picture, no hint selects it |
| signed delta + `bga:direction` | signed value, tone by direction | existing, kept |
| severity list (`bga:severity`) | one row a finding - severity, title, next step - whose body opens (`UX-4484`) | §3m |
| verdict + `verdict_kind` | banner, tone from enum | existing, kept |
| anything past the nesting cap | **the labeled fold** — count + label + JSON behind a click | the first of the two deliberate raw-JSON sites (`UX-277`), kept as the escape hatch |
| a section, on request | "view as JSON" toggle | deliberate, per section, for debugging and issue-pasting — this is the "on purpose" the rule allows |
| a **mixed** array (objects and scalars together) | *no control* — the labeled fold, and a console warning | `UX-302`: deliberately not a row. The old code improvised one, and rendered `[object Object], 2` |

Two consequences. A schema addition whose shape is in this table
renders correctly with **zero viewer changes** — that property
(UX-193) is the reason the mapping is by shape, not by key. And a
shape *not* in this table is a design task, not an improvisation:
it lands here first, with its control, then in the code.

**Where the drawings live** (`UX-303`). `bga/viewer/drawings.js`
holds §2's two controls — `sparkline()` and the two strips — and it
imports nothing and takes its formatter, so a guard can drive it with
no page. `bga:series` and `bga:distribution` are declared in
`bga/schemas.py`; `tests/unit/test_the_shape_before_the_rows.py`
asserts every drawing's geometry against the values it was handed.

**Where the table lives** (`UX-302`). `bga/viewer/shapes.js` is this
table as code: `classify(value, …)` returns the control's name, and
every render path asks it rather than testing shapes itself. A shape
it cannot place returns `UNMAPPED`, which renders as the labeled fold
*and* warns on the console naming the payload path — the gap is
visible without the reader being shown nothing. The two deliberate
raw-JSON sites are the fold's `<p class="full-text">` and the
per-section "view as JSON" toggle's `data-raw-json`;
`tests/unit/test_the_mapping_is_law.py` boots the golden and
`macro_micro` pages, walks every text node, and fails on a third.

## 1a. The hint vocabulary

Twenty-five hints, and this table is the one place they are all written
down (`UX-306`). Each names what a schema *declares* about a value;
§1 above is what the page does with it — except the last row, which
declares something about the *contract* and is read by a consumer
rather than by the page. A hint the schemas emit and
this table does not name is a hint whose meaning lives only in code,
which is the drift `UX-214` and `UX-273` both exist to prevent —
`tests/unit/test_the_contract_names_its_vocabulary.py` holds the two
sets equal in both directions.

| hint | what the schema declares | read by |
|---|---|---|
| `bga:quantity` | the unit a number is in, so it formats and a threshold parses | every value, every column, `parseThreshold` |
| `bga:question` | the question a section answers, in the reader's words | the heading, the rail, the chapter table |
| `bga:rail` | which part of the argument a section belongs to | the rail's fallback grouping (`chapters.js` decides first) |
| `bga:role` | that a column holds element uids | the generic Inspect link on every row |
| `bga:markers` | the shape vocabulary a verdict enum draws with | the trend, the history sparkline (§4.3's non-colour channel) |
| `bga:severity` | that an array carries findings | the findings, one row each |
| `bga:columns` | which columns an array of objects has, in what order | every table, and `UX-290`'s named tuples |
| `bga:direction` | what the sign of a delta means | the delta's marker and tone |
| `bga:presets` | a named view over one table — rows, columns, order, bound | the view selector and the rail's sub-entries |
| `bga:series` | that an array is an ordered series, and the unit of one step | the sparkline and its sentence (§2) |
| `bga:distribution` | that an object publishes percentiles, and where it counts | the density strip and its stated `n` (§2) |
| `bga:inline` | that this value's sentence stays beside it rather than behind its `?` — `name` or `caveat` (§4a) | `describedTerm`, which then draws no door |
| `bga:lead` | which member of a record section is its **answer**, a published sentence — the rest is the evidence under it | `p.section-lead` first under the heading, not a pair; the section's booleans read only through it (`UX-1143`, `UX-1150`) |
| `bga:decomposition` | that a section's numbers are a published total split into published parts, each named by its path | the decomposition bar and its sentence (§2d) |
| `bga:interval` | that a set of published values compare on one axis, each named by its path | the interval and its sentence (§2d) |
| `bga:keyed_by` | what a map's own **keys** are, where they are not names — `task_uid` today | the row's label (the element) and its `data-key` (the composite), `UX-391` |
| `bga:explained_by` | the payload key holding this map's **per-key advice for this run** — computed, so not a `description` | the advice on the row of the key it explains, and no second section over the same names, `UX-390` |
| `bga:undrawn` | the row keys a list leaves to "View as JSON", because a drawn column already says them in reader words | no column and no pair for those keys, `UX-2922` |
| `bga:readers` | which of `findings.READERS` a section serves, by their `R1`-`R5` ids — silent means no role, which is a map that is incomplete rather than a section that serves nobody (`UX-643`) | the reader picker, which promotes and expands a served section and folds the rest |
| `bga:command` | that a scalar array is one command line rather than a list of values — the shell it is spelled for | `classify`, which returns §1's command control for it (`UX-429`) |
| `bga:key_path` | that a string is a key path into this document, `[]` for a list step | `renderPairs`, which prints each named step's label joined by `›` and keeps the path on `data-raw` (`UX-1166`) |
| `bga:instant` | that a `duration_us` is a point in time — epoch microseconds, not a span (`UX-1180`) | `quantityFor`, which renders it a UTC date; an offset from the run's zero stays a duration |
| `bga:runbook` | that an ordered array of `{reason, command, citation}` is a runbook and not a population — three steps a reader runs, not rows to compare (`UX-669`) | `renderSection`, which draws the link to the decision panel and no table |
| `bga:always_written` | that a key is **not** `required` and yet written on every document — the third state `UX-629` needed, because entering `required` under a live id breaks documents already written | a consumer asking *may be here* or *is always here*; the emitter guarantee is held by `test_a_required_set_grew_under_an_unchanged_id.py`, not by the page |
| `bga:grows` | whether a container's population grows with the run, and with what — a string names it, `False` pairs with `maxItems` for one that does not | `test_every_payload_sequence_is_declared.py`'s walk, and a reader asking whether a table's row count is bounded by the schema or only by the page (`UX-1031`) |

Two properties this table is here to keep. **A hint is a declaration,
never a guess**: the page reads what the schema says a value is and
falls back to name-sniffing only where the schema says nothing, which
is a schema gap rather than a feature (`UX-201`). And **a vocabulary
kept twice diverges**: the shapes, the rails and the verdict markers
are all declared in `bga/schemas.py` and read by the viewer, never
re-listed in JavaScript.

JSON Schema's own `title` is not a hint and is not in the table: on a
property it is that pair's label, where the key alone would name two
measures alike (`UX-1151`: "Peak processes at once" and "Peak tasks at
once", both once "Max concurrency"), and in `bga:columns` it names a
column.

## 2. Sparklines and density strips

Adopted, and widened from the user's proposal: any published value
that *is* a distribution or a series renders as its shape first and
its numbers second.

**Sparkline** — for ordered series (a metric over snapshots, a
history, a trend): fixed small geometry (the `UX-226` component is
the reference), no axes, no grid; endpoints and the extremum
hoverable; **one sentence beside it stating what it says** ("42
snapshots, drifting up since @2026-08-20"), from published values
only. Fewer than three points is a sentence, not a drawing — the
`UX-226` rule, now global.

**Density strip** — for distributions (percentiles over a
population): a horizontal strip with min → p50 → p95 → max marked,
`n` always printed beside it. Where the pipeline publishes the
percentiles (`store-aggregate/v1`, the element populations), the
strip renders them. Where a table's quantity column has no
published aggregate, the strip may be built **from the column's own
published `data-raw` values** — geometry is a reading of published
values, like sorting — under one boundary: **a self-built strip
prints no derived number.** Its labels are actual row values (min
and max are rows; hover names rows); percentile *positions* are
geometry only. The moment a derived percentile deserves printing,
it enters the published payload first, and the strip upgrades.

**At exhibit grade** (§2a), the strip ticks every mark its table twin
lists as a percentile — the nine deciles, p95, p99 — not only p50 and
p95; p95 and p99 draw lighter (a second stroke class, being the tail
beyond the deciles), and only p10, p50, p90 and p99 are candidates for
a text label — a candidate too close to its kept neighbour (measured
by combined character count, there being no layout to measure at
generation time) loses the label and keeps the tick. The sentence
beneath the strip names exactly the labels the axis kept (`UX-863`).

**The strip beside the table** (the user's fourth item, adopted):
every table longer than the row cap (§3) whose primary column is a
quantity carries the strip in its header region — the reader sees
the shape of 1,202 rows before scrolling any of them, and clicking
a region of the strip sets the column's threshold filter (served
mode; in the export the strip is static). This is the aggregate
the user asked to have "somewhere near the table", placed where
the eye already is.

## 2a. Drawing grades and the size scale (round 44)

The field found §2's "fixed small geometry" over-applied: one size
served both the sparkline beside a table cell and the drawing that
*is* a section's whole answer, and at annotation size the answers
were invisible — the blast-radius distribution, the store diagram
and the element-duration distribution all drew at 20 viewBox units
and said nothing. The token lesson (§4.5) again: one grade cannot do
two jobs.

- **Annotation grade** — a drawing beside something else (a history
  sparkline in an element section, a strip in a table header): the
  §2 small geometry, unchanged. Its reading is "shape at a glance";
  its numbers are one hover away.
- **Exhibit grade** — a drawing that is the section's answer (a
  distribution the section exists to show, the store diagram, the
  graph shape): container width, height from the size scale,
  readable tick labels, and **always paired with its table twin** —
  an "as table" toggle rendering the same published values as a §3
  table, so the drawing never hoards data a reader wants as rows.
- **The size scale**: drawing heights and type sizes come from a
  small token scale in `style.css`, not from per-drawing constants
  — the normalization instrument. A drawing is annotation grade or
  exhibit grade; there is no third size, and a guard holds geometry
  to the scale.
- The grade is declared where the drawing is placed (the renderer
  knows whether it is the section's answer), never guessed from
  data.

## 2b. Apparatus in its place (round 44)

Three placement rules the field pass earned:

1. **A control's explanation lives with the control.** The
   save-the-trace sentence belongs inside the Perfetto action
   group, not in the header two blocks above it. Nothing explains
   a control from under a different heading.
2. **The header carries identity only**, and §3i says which: the
   run's alias and start instant, within a stated vertical budget.
   The verdict is the decision chapter's. Actions and their apparatus live in the actions
   group; prose lives in sections. One exception: `UX-668`'s reader
   selector is a *whole-page* control, not apparatus for a block below
   it, and stays on the identity line it names who is reading.
3. **A described value shows its affordance.** §1 gave described
   values a popover; discovery was hover archaeology. A block holding
   a value whose schema carries a `description` renders one visible
   marker (the `?`, §6e.4 — one per block, not one per value), and
   each description opens *beside its value* — to its
   right where the row has room, below it where it does not. In
   export the marker survives; print drops it with every other control
   and its label, opens every `details` with no fold marker and wraps
   code inside the sheet (`UX-1154`, `UX-1161`: paper has no click), and
   every description prints below its value, opened or not. Hover is
   never the only door (§4.3's rule, applied to prose).

## 3. Tables

The existing machinery (declared columns, sorting, text filter,
unit-aware thresholds, presets, top-N, copy, per-row Inspect,
nesting cap) is kept and this guide adds the reading rules:

- **Row cap by default.** A table renders its first N rows with
  "N of 1,202" and the step past them §3k bounds — the page never silently renders four
  thousand rows again, and never silently hides any either. The
  threshold a table has to pass to open bounded is
  `TABLE_OPENS_BOUNDED_ABOVE` in `bga/viewer/structured.js` and the
  bound it opens at is `openingBound` in `bga/viewer/tables.js`; both
  carry the argument for their value, and this sentence does not
  restate it. The strip (§2) is what makes the cap honest: the shape
  of the whole is visible before the fold.
- Numbers right-aligned, text left, units per cell (magnitude
  varies too much per column for header units), `data-raw` always.
- One tool row per table: the text filter, presets, top-N, copy — no
  per-table inventions; a new tool enters the guide first. A column's
  threshold (§3d) is not a second row and not a header input: it is
  the filter box's own grammar (`UX-1191`).
- Folding inside cells follows the nesting cap and is always
  labeled with a count — the `UX-277` rule, restated as law.

### 3a. The depth budget and table focus (round 44)

The field report: tables nest several levels deep, the reader
cannot tell how deep the rabbit hole goes, and a nested table's own
scroll does not work inside a scrolling parent. Three rules:

1. **Depth is announced.** A cell that folds deeper content states
   what is below it — "2 levels, 34 rows" — before any click. The
   unknown-depth rabbit hole is the defect; the count is the fix.
2. **One nested level renders inline.** Deeper than that, the fold
   does not open in place: it opens in **table focus** — the
   nested table takes the content column's full width as a plain
   in-flow section (its breadcrumb naming the path back), and the
   parent collapses behind it. One mechanism, deliberately not an
   overlay or drawer (round 24's export-survivability argument
   stands): focus is served-mode state like `UX-222`'s, the export
   renders folds with counts, and nothing about the meaning needs
   the mechanism.
3. **Every capped or nested table offers focus explicitly** — the
   user's enlarge affordance: one control, "expand this table",
   entering the same focus state. Nested scrollboxes are abolished
   rather than fixed: a table scrolls only when it is the widest
   thing on screen, which in focus it always is.

### 3b. The click budget (round 44)

Navigation cost is measured, not felt: from a chapter's rail entry,
any section's content is reachable in **at most two interactions**
(press the chapter's rail row, follow the section's link — §3h), and the walk that measures the worst
path is a guard, not an aspiration. A structure change that pushes
a third click into the common path reddens before a reader meets
it. Folds inside content (the labeled fold, the chain's middle) do
not count against the budget — they are depth, not navigation — but
their counts must be visible (§3a.1), so the reader spends clicks
knowingly. A part of a question and an element's card (§3q) are such
depth, one press past what holds them.

## 4. Color and emphasis: the budget

Grounded by running the palette validator on the current tokens
(round 41, transcripts in the round doc): the **dark set fails the
mark-lightness band** — three of four tokens are text-grade doing
fill work — and **amber↔green fails CVD separation in light mode**
(ΔE 3.6 protan, adjacent) while no ordering of four status hues
passes as adjacent categorical marks at all. The rules follow from
the measurements:

1. **bga's drawings have no categorical series.** Identity is text,
   magnitude is length, state is status tone. A drawing that wants
   multi-hue series must amend this guide first (and will be asked
   what a legend would say that direct labels cannot).
2. **One accent, seven jobs.** One hue does every job below, in rule
   5's two grades: `--accent` for text-grade jobs, `--accent-mark` for
   fills. A job not in this table is a defect, and so is a second accent;
   `test_the_accent_does_only_its_listed_jobs.py` reads `style.css` and
   the booted page against it.

   | job | grade | channel | selectors |
   |---|---|---|---|
   | 1 links and text controls | accent | color | `a` `button.fold-more` `.more-lines` `.fix-line .copy-text` `.names button` |
   | 1 links and text controls | accent | accent-color | `.work-left > input` |
   | 2 hover | accent | border | `button:hover` `.investigate button:hover` `.chip:hover` |
   | 3 a toggle that is on | accent | border, box-shadow | `button[aria-pressed="true"]` |
   | 4 the current focus (§6e.8) | accent | outline | `a:focus-visible` `button:focus-visible` `input:focus-visible` `select:focus-visible` `summary:focus-visible` `[tabindex]:focus-visible` `code.next-command:focus-visible` `section[data-jumped="true"]` `[data-jumped="true"]` `.jump-hits li[data-active="true"] > button` |
   | 4 the current focus | accent | border | `.focus-bar` `.mark-summary` |
   | 5 decision and promotion (rule 7) | accent | border | `section[data-promoted]` |
   | 6 info and low severity | accent | border | `.finding[data-severity="info"]` `.finding[data-severity="low"]` `.advice[data-severity="info"]` `.advice[data-severity="low"]` |
   | 7 drawing marks | accent-mark | fill | `.spark-point` `.decomposition-part:first-of-type` `.interval-mark` `.lane-level` |
   | 7 drawing marks | accent-mark | stroke | `.spark-line` `.density-tick` `.series.exhibit .spark-point` |
   | 7 drawing marks | accent-mark | background | `.wf-fill` `.lane-mark` `td[data-bar]` `.finding-row .title > .badge:first-child::before` `.split > span:first-child` `.chapter-findings .badge::before` `[data-section^="findings-"] .answer-row > summary .badge::before` `.levels-plot > span` `.levels-key > [data-kind="built"]::before` `.grade` `.track > span` `.fix-line > .track > [data-tone="rest"]` `.key-mark` `.dot` `.map-dot[data-tone="time"]` |
   | 7 drawing marks | accent-mark | border | `.decomposition .draw-tick[data-tone="lead"]` |
3. **Status tones are reserved and never alone.** good/warn/bad
   carry a shape, marker or label in the same element, always —
   `UX-212`'s rule, promoted from the trend dots to the whole page.
   The measured CVD numbers are *why*: adjacent status hues are
   indistinguishable to some readers by construction.
4. **Text wears ink, never status tone.** Two ink tokens — `--fg`
   for content, `--muted` for apparatus — and weight, not a third
   colour, for the current answer. Values stay ink-colored; the tone lives in the
   badge/border/marker beside them.
5. **Two token grades.** Text-grade tokens (contrast against
   surface for reading) and mark-grade tokens (inside the mark
   lightness band for fills) — the validator failure that motivated
   the split. No hex outside `style.css`; a new color is a token
   with a stated job or it does not exist.
6. **Emphasis is budgeted: one emphasized element per block.** The
   headline number is large once; a finding bolds its subject once;
   everything else is regular or muted. If two things in one block
   demand emphasis, the block is two blocks.
7. **A reader is a shape, not a hue** (`UX-668`). Five roles are past
   what §4.1 lets a drawing carry as a series and §4.2's one accent is
   already spent on rule 2's seven jobs — a
   fifth hue for "which role am I" would be a second accent and the
   CVD numbers §5 validates against were never budgeted for it. A
   promoted section wears rule 2's accent on a border, not a fill;
   fills belong to rule 3's status tones
   and the drawings' marks (accent-mark) — plus the existing muted
   chip. "Anyone" wears every declared role's chip, muted — a
   reader sees what each role would promote before choosing one.

## 5. Dark first

Adopted: **dark becomes the design surface** — `:root` carries the
dark tokens, tuned first, and light becomes the override. Two
boundaries, challenged and kept deliberately:

- **Dark-first, not dark-only.** The export is attached, opened on
  unknown machines, and *printed* — a print stylesheet renders the
  light tokens on white with the drawings' non-color channels
  doing the work (§4.3 is what makes this free). A report that is
  only legible on one theme is evidence that stops at a screen.
- Both palettes hold the same token names and the same jobs; the
  themes differ in values, never in structure — and mark-grade
  tokens are validated per surface, not flipped automatically.

**Where the tokens live, and how to re-run the validation**
(`UX-304`). `bga/viewer/style.css` holds every color the product
has — `:root` is the dark set, `@media (prefers-color-scheme: light)`
the override (it also matches a reader who expressed no preference,
so an unset browser is unchanged), and `@media print` the light
tokens on white. `tests/palette.py` is the validator: WCAG luminance
and contrast, CIE L*, ΔE2000, and the Viénot/Brettel/Mollon
dichromat projection, no dependencies.
`tests/unit/test_the_palette_is_validated.py` runs it and pins the
bands — mark-grade at ≥3:1 and L* 45–70 on dark, 35–60 on light;
text-grade at ≥4.5:1 — checks that fills name mark tokens and text
names text tokens, refuses a hex literal anywhere outside the
stylesheet, and holds every status-toned rule against a list naming
its non-color channel.

## 6. What a drawing owes its reader

Every visual element on the page carries, in order: **its answer as
one sentence** (from published values), the drawing, and its `n`.
No axes clutter on small multiples; no legend where direct text
does it; absence stated, never drawn as zero. A drawing whose
sentence cannot be written from published fields is a drawing the
pipeline is not ready for — publish first.

## 3c. The distance budget (round 52)

§3b's click budget is measured and met, and the round-52 census found
what it does not see. Clicks from first paint to each thing a reader
comes for, on `macro_micro`:

```text
                              clicks   screens down
the verdict sentence               0            0.3
a Perfetto query                   1            5.9
the element table                  0            6.8
confidence                         0           18.3
the run identity                   0           19.6
```

Zero clicks, because almost nothing is folded — 51 `details`, 3 open,
and every *section* permanently expanded. The budget was satisfied by
converting navigation into an 18,148 px scroll.

**So distance is a budget too.** A click is directed: the reader names
what they want and arrives. A screen of scroll is a search: they do not
know how far, and pass everything they did not ask for. A structure
change may spend one currency to buy the other, and the guard has to
see both or it will keep buying the invisible one.

The rule, with the numbers `UX-347` set against the page as it stands
after §4a's note removal. Total landed height is a **volume** bound and
lives once, at §3e; the two below are **distance** and stay here, in
screens, per size class (§6e.10; `UX-1049`):

- the document a reader lands on: see §3e's landed-height budget - one
  bound, in px, and not restated here;
- every chapter's question sits within **9 screens at 1440x900** and
  **13 screens at 390x844** of the top;
- and a chapter's first section begins within **half a screen** of its
  own heading.

Both distance clauses are asserted in the same guard that holds the
click budget, so a trade shows up on the side it was paid from, and the
guard's failure message publishes the walk to all eight destinations
in *both* currencies.

**The lever is folding by chapter.** Every chapter but the first opens
to its question, one line answering it from published fields, and a
control naming how many sections are behind it; the first chapter is
the decision and stays open. Measured: the document went 11.6 → 4.1
screens (golden) and 22.7 → 6.6 (macro_micro), `confidence` from 18.3
screens down to 6.3, the run identity from 19.6 to 6.7 — and no walk
grew a click, because every way into a section opens the chapter
holding it.

A chapter's one-line answer is **read from what the document already
publishes** (`chapters.js`'s `answer`), never computed beside it: a
summary that derived its own numbers would be a second pipeline,
disagreeing quietly. A chapter whose fields are absent folds with its
question and its count and no sentence, which is the honest answer for
a run that cannot support one.

## 4a. Where a sentence lives (round 52)

`UX-220` gave every declared quantity a sentence from the contract.
Round 52 measured where they ended up: **43% of the golden page's words
and 37% of `macro_micro`'s** are those sentences, printed beside every
value on every run, while the same sentence sits behind a `?` door on
the same line.

(The round's first figure was 67-72%. It counted `.pairs dd` whole —
the value cell, so every number on the page counted as prose. The
figures above count `[data-role="description"]` and are the ones
`UX-346` was verified against. The instrument was the defect, twice in
one round: see `UX-343`'s census.)

A description is **reference**, and §2b already decided where reference
goes: on demand, near what it explains, not in the reading path. The
sentence lives on the door.

**And the door has to close.** `UX-317` built the door in round 41 and
it never shut: `[hidden]` is a UA rule at specificity (0,0,0) and
`.description { display: block }` beats it, so the sentence rendered
whatever the `?` said. A control whose state nothing renders is not a
control — before trusting a disclosure, measure the *computed style and
the box*, never the attribute you set.

Two exceptions stay inline, declared in the contract as `bga:inline`
(`name` or `caveat`) so the page cannot decide case by case:

- a value whose *name* invites a reading it does not have —
  `useful_share` is a share of capacity, not of wall-clock — or invites
  none at all, like `t_infinity_observed`;
- a **caveat** rather than a description: the "this is a ranking, not a
  measurement" class (`UX-129`, `UX-275`), a `false` that means "not
  measured" rather than "no", a non-zero that weakens every figure
  beside it. A warning belongs where the number is, because a reader
  who skips the door must still meet it.

The test for which one you have: a description answers *what is this?*
and a caveat answers *what may I not conclude from it?* A value with a
declared exception is left out of its block's `?` door (§6e.4) — a
door opening a sentence already on screen is the duplication this rule
removes.

Measured after: 11% and 9% of the two pages' words, 12 and 18 inline
sentences of 86 and 146 described values.

## 4b. A label is for the reader; the suffix is for the contract

`UX-341` gave every payload key a unit suffix — `_us`, `_bytes`,
`_share` — so the contract says what a number is without a renderer's
help. That is a rule about the **payload**. The label a reader sees is
derived from it, and derivation includes dropping what the value
already says:

```text
wrong    Execution on chain us    43.2 s
right    Execution on chain       43.2 s
```

The suffix is dropped only where the declared quantity accounts for it,
read from the schema rather than from a list of suffixes — a key ending
`_us` that is not a duration keeps its suffix and looks as wrong as it
is (`UX-351`).

## 3d. Table tools scale with the table (round 52)

Measured in round 52: 26 of `macro_micro`'s 38 tables are twelve rows
or shorter and carry a threshold filter per column anyway — most of the
page's 120 inputs — and one of them sits under a boolean column with
the placeholder `> 10`.

- **Filters appear at the row cap**, not below it. Under it the reader
  scans; a filter is a control with nothing to do.
- **A column with one distinct value is a sentence above the table**,
  not a column. "All eleven are `cmake`, none is a leaf" costs one
  line; the column costs eleven repetitions and a sixth of the width.
- **A filter's placeholder is derived from the column's declared
  quantity.** `> 10` under a boolean is the tell that a default was
  chosen where a declaration was available.
- **A key column filters exactly, and a threshold is the same box's
  grammar** (`UX-1191`): `binary:ld` matches that column's value
  exactly and `binary:ld*` its start, `cpu > 1s` keeps rows past a
  threshold (a bare `> 1s` reads the first quantity column), and any
  other word is a substring. A threshold the box cannot read says so
  on the page and filters nothing; a task table whose every row is
  one op says it once ("Every row: op BUILD."), not per row. The
  grammar reads what the page shows (`UX-1195`): a column said once
  above the table still answers (`binary:cc`, `calls = 1`), a clause
  matches the published value or the word the cell shows
  (`is_leaf:yes`), a column answers to its name's singular
  (`duration > 5s`) and `binary: make` reads as `binary:make`; a word
  naming no column applies nothing and names the columns there are.
  A column's whole shown name, of any number of words, is that column
  (`wall-clock share > 2s`); a name no column has takes the words
  before it, so nothing of a clause said back as not applied filters;
  a bare threshold on a table whose one quantity is a share says so
  (`UX-1206`); words of a column's name before one word of it
  (`is a leaf:yes`) are said back too, and a field reads one title on
  its card and over its column (`Is leaf`).
  `test_a_key_column_matches_exactly.py`,
  `test_op_and_duration_meet_on_durations.py`.
- **A table's tools say its count once** (`UX-1163`): `Copy N rows` at
  rest, the badge only as `N of M`, the one-value sentence as "Every
  row:", and a short table left one column draws no header. At two rows
  or fewer no self-built strip is drawn: the rows are the values —
  filtered to them too (`UX-1170`). A bound over a filter reads
  `25 of 112 matched`, one population (`UX-1195`), and a filter keeping no
  more than the window `10 matched` (`UX-1213`), one keeping every row `10 of 1,202 matched`
  or `all 12 matched`, never the unfiltered text (`test_a_value_is_what_it_names.py`); a
  threshold that empties the table hides
  the copy tools as the text box does. A name that stands alone in the
  rail or the accessibility tree may repeat its cell's label (`UX-1177`). The rail lists a
  cell's fold only where its row has a name; a time is not one (`UX-4489`).
- **A link that filters a table moves focus to that table's filter box,
  and an entry naming no View is at the opening View** (`UX-1231`): Enter
  on a card's "+N more" leaves focus in the box holding the filter; Back
  returns the reader's own View, Forward the link's, and a history entry
  that names none is at the View the page opened in (`test_a_card_s_more_reaches_every_dependency_both_ways.py`).

Sorting is exempt from all of this: it costs no ink and helps at every
length.

## 2c. The shape channel is a promise, and promises are enforced

§2 specifies sparklines and density strips at length, including a strip
beside every table longer than the row cap. Round 52 counted what the
page actually draws: **one sparkline, zero strips, three SVG elements
in twenty screens**, and the element table §2 names by name carries no
strip.

A written-and-unbuilt section of this document is worse than an absent
one — it lets a reviewer believe the channel exists. So §2 joins §7's
enforcement: **every published distribution renders its strip**,
asserted against the payload rather than a list, and coincident marks
merge into one label rather than overlapping (`19.1 s (p95, max)`, not
`19.1 s19.1 s` printed over `max`). See `UX-350`.

## 1b. Every published field reaches a reader, or the page names the ones that do not (round 55)

`UX-338` gave the page `DRAWN_ELSEWHERE`: a population the page
deliberately does not draw on its own, together with a sentence saying
where it went instead. `element_join`'s entry says

> merged into the one element table (`elements`)

Round 55 measured that merge field by field. Of `element_join`'s **28
published fields, 13 reach no rendered node** — among them twenty-three
recommendation sentences the analyzer wrote for exactly this reader:

```text
holds 44% of the critical path and fixing it is worth 12.1s (26.1% of
the build), but runs at only 0.90 cores busy - it is waiting, not
computing, and its native build asked for -j1: remove `notparallel` /
raise its job count before touching its sources
```

`severity` is drawn for all twenty-three. `text` is drawn for none: the
sentence exists only inside `<script type="application/json"
id="bga-report">`. So three clauses, all of them about the same
distinction between a *promise* and a *projection*:

- **"Drawn elsewhere" means every field arrives elsewhere.** A merge
  that keeps four of twenty-eight columns is a projection, and a
  projection says what it dropped, in the sentence, where the next
  reviewer reads it.
- **A published sentence outranks a published number.** Where the
  payload carries prose written for this reader, the page prints the
  prose. A severity chip beside a withheld sentence is that ordering
  inverted.
- **The embedded payload is not a reader.** `#bga-report` exists so the
  export can boot from `file://`. A value that reaches only it has
  reached nobody, and a coverage instrument that reads the file rather
  than the DOM will say it arrived.

The same measurement over `provenance` — `UX-229`'s "why bga believes
what it believes" — found the claim drawn and the rule withheld:
`rule.module` 0 of 12, `rule.name` 0 of 5, `rule.observed_path` 0 of 5,
`rule.sentence` 1 of 12, `unpublished_inputs` 0 of 3. A provenance
section that shows the conclusion and not the rule is the one section
on the page whose whole job it fails.

## 2d. A drawing per question; the vocabulary grows when a question needs a shape (round 55)

`UX-350` built §2 and the census moved: 1 sparkline and 0 strips became
1 sparkline and 5 strips on `golden`, 15 on `macro_micro`. The channel
exists. What it does not yet have is *range*: the page's whole visual
vocabulary is **two shapes**, the density strip and one sparkline, and
19 of `golden`'s 43 sections and 29 of `macro_micro`'s 58 carry six or
more numbers with nothing drawn at all.

The rule is not "draw more". It is:

- **A drawing answers a question, not a table.** The test is whether a
  reader can state the question the shape answers before reading the
  caption. `producer`'s 74 numbers are provenance and want no drawing;
  `floors`' 11 are the tool's central claim — *how much of this build
  is irreducible* — and want one badly.
- **The vocabulary grows only where an existing shape cannot make the
  comparison.** A strip shows a distribution; a sparkline shows an
  ordered series. Neither shows a *decomposition* (wall-clock split
  into chain, waiting and slack) or an *interval* (a confidence range
  against a threshold). Those are the two shapes the payload is asking
  for, and they are the only two this round proposes.
- **A shape that is added is added to §1's table**, with the published
  shape that selects it, so a schema addition of that shape draws with
  no viewer edit — `UX-193`'s property, applied to drawings.

**How the two draw** (`UX-361`). A **decomposition** is one bar at the
exhibit strip height, its parts left to right in declared order, every
part labelled directly. §4.1 still holds: the first part — the one the
claim is about — carries the accent and the rest are `--line`, so the
bar has one emphasis and no categorical hues; a published bound is a
rule across it. An **interval** is one axis with a mark per published
value, all one weight, and a threshold as a dashed rule: which value is
low is the reading, so no mark gets a colour of its own.

**Lanes, the fifth instrument** (`UX-4482`). "What ran when, and was the
machine full then" compares several series at one instant. A sparkline
draws one series on an order of its own, so two of them share no axis.
Lanes do: one label and one mean beside each, one time axis under all.
A lane holds a level per step, or marks with a place and a width; a step
nobody measured is a gap, not a zero; on hover a level says its mean. Levels and marks both wear the
accent's mark grade. A mark too narrow for its name says it on hover and
in the table, which has one row a mark. An exhibit's line and dots are
strokes in screen pixels, since its box is stretched (`UX-4480`).

## 3e. Volume is a budget, not only distance (round 55)

`UX-347` bought the distance budget with chapters that fold, and it
worked: the page a reader lands on went from 11,286 px to 3,548
(`golden`) and 18,148 to 5,588 (`macro_micro`), −69%. Opened, the same
two pages are **13,844 px and 24,689** — 23% and 36% *larger* than the
pages the distance complaint was filed against.

Folding moved the cost; it did not remove it, and nothing measured the
part that moved. So the distance budget gains a sibling:

- **Landed distance and total volume are two budgets and both are
  bound.** Words, controls and height, measured with every chapter
  open, on the page an export actually produces.
- **A fold is not a licence.** "It is behind a chapter" answers the
  distance budget and says nothing about the volume one.
- **The bound is set against a measured page and moves only with a
  filed reason** — the discipline §3c already uses for distance.

Measured on the finished page at 1440x900, and the bounds set from it
with roughly a fifth of headroom on the largest run in each class.
Round 59 (`UX-367`) added the third row and split the bounds by size;
the readings below are round 66's, taken after `UX-419`, with the words
column re-read in round 73:

```text
                 elements   landed   opened    words   controls    nodes
golden                  4    3,800   15,618    7,144        427    2,498
macro_micro            11    5,965   31,804   12,002        750    5,686
budget, to 50 elts             2,800    5,300   10,900        620    5,250

scale               1,202    4,763   26,242   36,542      1,941   24,294
budget, to 4,000 elts          7,000   32,000   41,000      2,300   27,500
```

`UX-681` moved the small class's two height bounds, and only that
class: `macro_micro` measures 7,018 landed and 34,678 opened once
fan-in ships. The 18 px is the element table's new "Dependencies read"
column wrapping one header row; the 678 is the `fan_in` columns, the
`fan_in_distribution` strip beside the blast one it mirrors, and two
findings. The class above is untouched at 7,000 / 32,000, which is what
says the page still gets *denser* with scale rather than the budget
being loosened for everyone.

`UX-526` measured the large class at its **top** — the same seeded
generator at `--layers 20 --width 200`, 4,002 elements — and every one
of the four opened bounds was past: 107,352 words, 4,774 controls and
73,075 DOM elements against 41,000 / 2,300 / 27,500. A class asserted
only at its bottom is `UX-367`'s own defect one size up. The rows and
pairs a bound does not show now leave the document instead of staying
in it hidden, and the class is bounded at both ends:

```text
                 elements   landed   opened    words   controls    nodes
scale               1,202    5,007   26,584    8,259        787    4,732
xl                  4,002    4,937   27,230    8,275        812    4,960
budget, to 4,100 elts          2,800    5,000   11,000        650    5,500
```

Height does not move at all — a bounded row costs no pixels, which is
`UX-419`'s finding — and the other three fall by an order of magnitude,
because at 4,002 elements 96,065 of the page's 107,352 words were the
hidden half of one `dl`. The nodes bound came down again one item
later: `UX-527` replaced the Perfetto picker's one-`<option>`-per-element
`<select>` with a search box drawing eight, 4,119 DOM elements to 126,
and `test_the_budgets_are_not_slack` is what asked for the restatement.

`UX-740` moved the 4,100 class's words bound 9,100 -> 9,200: its
`duration_resolution` section is published only on a run whose grid
erased a span, so both committed fixtures are unmoved and the two
generated ones pay 93 words. Described at the 30-character floor
`test_every_description_is_a_sentence_worth_showing` reads, the
section cannot also fit 9,100 - and the budget is the one that gives.

`UX-717` moved the small class's words bound 12,600 -> 12,700 and the
4,100 class's 9,000 -> 9,100: the eighteenth canned question is words
and nothing else, measured 12,644 (+44) and 9,013 (+13) with every
other column unmoved.

`UX-674` moved the small class's height bound 35,000 -> 35,900: §4f's
type scale put every small/quiet control on `--font-small` (13px),
`button.describe` (126 of `macro_micro`'s controls) among them, up
from an 11.2px `.7rem`. Measured 35,813, words/controls/nodes
unmoved; the 4,100 class stays at 32,000, so the overhead is fixed
rather than scaling with element count.

The small class's words bound moved 12,000 -> 12,600 in round 73, and
only that one:

```text
                golden   macro_micro
before round     6,882        11,616
after UX-479     7,121        11,979   (+239, +363)
after UX-475     7,144        12,002   (+23,  +23)
```

`UX-479` added a finding the recipe-author had no answer without, and
a finding is not one sentence — it is the sentence, its provenance
record, its row in the reader's block and its copy text, which is why
one claim is 363 words on an eleven-element page. `UX-475` made the
graph-shape sentence carry the count that tells a mesh from a chain,
and replaced a claim rather than adding one, which is why it is 23.
Height, controls and nodes did not move at all — two sentences are not
a table. The trimming that came first, and what is left of the
headroom, are in the note above `BUDGETS`.

**`nodes` is the fifth column because the other four are blind to a
table.** `UX-366` lifted the element table's cap, putting 1,177 more
rows in the DOM: height did not move (a hidden row occupies none),
controls moved by three, and *words* moved by 1,167 — because the cells
carry no whitespace between them, so `textContent` renders a whole
six-column row as `layer00/mod023.bst9.0 s645falsecmakefalse`, one
"word". The DOM element count is the measure that saw it, 12,305 →
22,977. A budget that cannot see the page's largest population double
is not measuring volume.

**Landed height is one number for every class**, and that is the
result rather than a shortcut: at 1,202 elements the page a reader
lands on is 4,763 px — *shorter* than the 11-element fixture's 5,965.
`UX-347`'s fold scales.

The opened budgets were stated per class because they did not, and
`UX-419` is why they now nearly do. A map (`dl`) had no bound at all,
so at 1,202 elements every one of them drew every pair and the opened
page was 55,998 px; bounded, it is 26,242 — *below* the 11-element
page's 31,804. The large class's opened bound came down 66,000 →
32,000 with that as its reason, and the two rows are kept apart anyway:
`words` and `nodes` still grow with the run by 3.3x and 4.3x, which is
the growth the split was for.

Words and controls are one number rather than two, and that is a fact
about the mechanism rather than a simplification: the chapters hide
their sections with CSS, so every word and every control is in the
document from the first byte. Folding changed how far a reader scrolls
past them and nothing else — which is precisely the cost this budget
exists to keep visible.

`UX-683` moved the 4,100 class's words bound 9,200 -> 9,300: the `xl`
fixture declares no foundation tier, so `foundation-candidates` fires
where the two `*-foundation` findings (published only when the project
declared one) do not - measured 9,200 -> 9,269, +69. The 50-element
class is unmoved; neither `macro_micro` nor `golden` is large enough
to trip the top-p5 fan-out threshold the candidate finding reads.

`UX-680` moved the small class's landed bound 7,100 -> 7,300, its
height bound 35,900 -> 36,300 and its words bound 12,700 -> 12,800, and
the 4,100 class's words bound 9,300 -> 9,400: `remote-execution-whatif`
fires on every run with a sweep, a title and two or three detail lines
in the first chapter - measured 7,182 landed, 36,193 opened and 12,731
words on `macro_micro` and 9,349 words on `xl` once its text was cut
from 128 to 81 words. A finding is the block a reader lands on, which
is what the landed budget prices.

`UX-827` moved the small class's height bound 36,300 -> 36,900: the
distribution twin draws every mark the JSON carries, fifteen rows
where it drew nine - measured 35,900 -> 36,822 opened on `macro_micro`
at the twin's commit, 36,815 at the round's head; words, controls and
nodes unmoved.

`UX-830` moved the small class's height bound 36,900 -> 38,200, and the
4,100 class's height 32,000 -> 36,500, words 9,400 -> 9,600 and nodes
5,500 -> 6,000: `bottleneck.serial_chains` is a new ranked table on
every run, measured `opened` with and without it (returning `[]` from
`_find_serial_chains`) - macro_micro 36,842 -> 37,719 px, scale 30,420
-> 32,869 px / 5,052 -> 5,453 nodes, xl 31,376 -> 35,646 px / 5,346 ->
5,782 nodes. Caught by `make test`, not `make test-touching` - the same
miss `UX-717`'s note names, one commit later than the change that
caused it.
Re-measured on the round's merged tree: macro_micro 37,743 px and
12,769 words, xl 35,669 px, 9,456 words and 5,785 nodes - 457, 31 and
831, 144, 215 of headroom.

`UX-1185` (D1) moved the small class's height bound 38,200 -> 38,400:
a table of 80 rows or fewer opened whole until `UX-4491`, and `macro_micro`'s 71-row
`binary_cost` unrolls - measured 38,226 px opened.

Round 158 moved the 4,100 class's height 43,500 -> 44,629, exactly
D1's unrolls on `xl_both` (+1,129 px, `consolidation_candidates` 40 ->
75 rows; 43,158 px without them), and its controls 900 -> 1,020: one
page-wide Markdown box (`UX-1189`), then the measured 1,006 plus 10,
rounded up - the owner's "consolidate + raise".

`UX-1200` (the owner's 05:49 decision) gave every ranked card its Blocks
and Depends on lists, open, as links. The bounds they push over moved by
exactly the measured delta: the small class's height 38,400 -> 39,188 and
controls 800 -> 868 (`macro_micro` +788, +68); the 4,100 class's height
44,629 -> 46,822 and controls 1,020 -> 1,192 (`xl_both` +2,193, +172);
its nodes bound stayed 7,500 then (that merged round read 7,284).

`UX-1254`'s sizing card moved the small class's controls 868 -> 872:
its rail link, fold, JSON door and three source links, +6 on
`macro_micro`'s 866 - pending the owner's call.

`UX-1267` folded the map rows into every ranked card: the 4,100 class's
words 13,200 -> 13,600 and nodes 7,500 -> 7,800 (`xl_both` 13,540 words,
7,799 nodes) - the owner-call default, reversible.

Round 165's merge, five tracks each under alone: the small class's words
13,500 -> 13,700 and controls 872 -> 874 (`macro_micro` 13,697, 874); the
4,100 class's words 13,600 -> 14,100, nodes 7,800 -> 8,080 and controls
1,192 -> 1,195 (`xl_both` 14,099 words; 8,079 nodes and 1,195 controls with
`UX-1271`'s step copy controls) - the owner-call default, reversible. The
walk's sweep dots (knee, configured builders) take nodes to 8,085
(`xl_both` 8,082).

Round 175, the freedesktop-sdk field-test rows (owner card, ~2% over
each reading): the small class's words 13,700 -> 14,200 (`macro_micro`
13,922) and the 4,100 class's nodes 8,085 -> 8,450 (`xl_both` 8,295).
Their review rework, by the same rule: the small class's controls 874 ->
908 (`macro_micro` 890) and the 4,100 class's words 14,100 -> 14,550
and controls 1,195 -> 1,220 (`xl_both` 14,265, 1,197) - the owner-call
default, reversible. `UX-2841`'s slot-saving card and its provenance claim
take that class's words to 14,850 (`xl_both` 14,692), the same default; round 268 to 15,050 (14,899),
and its controls to 1,235 (1,222).

`UX-1152`'s card links read section titles, not ids; alone they took
`macro_micro` to 38,201 px and 13,441 words. Round 154's merged tree,
with `UX-1146`/`UX-1147`'s cuts, reads 37,847 px and 13,113 words -
353 and 87 of headroom under the unmoved bounds.

`UX-1050` moved the 4,100 class's height 36,500 -> 43,500, words 9,600
-> 13,200 and nodes 6,000 -> 7,500: `xl_both`, the 4,002-element run
with Plane 2 and a store, reads 42,982 px, 12,872 words, 7,209 nodes,
and Plane 2's cost is flat (12,633 words at 74 elements). Landed and
controls do not move; `UX-1053` bounded the finding list that grew them.

The UI batch (`UX-1022`, `UX-1018`) moved the one landed bound 7,300 ->
7,600: `macro_micro` 6,859 at babba3e5, 7,471 merged - `UX-1022`'s
24 px targets and `UX-1018`'s chapter scale +268, `UX-1021`'s doors +165.
Spacing, not new blocks; 129 of headroom.

`UX-4484` moved it to 5,300: findings land as rows, and the pages read
2,670 (`golden`) to 5,098 px (`xl_both`). The compact bounds below went to
4,650 and 5,500 with it, on 4,444 and 5,305. Nodes of the 4,100 class went
8,450 -> 8,750 for the picture and a row round each finding (8,592).

`UX-4490` to `UX-4492` moved it to 3,600: five findings and ten rows a
table, 2,108 (`golden`) to 3,395 px (`xl_both`). The compact bounds went to
3,600 and 3,900, on 3,544 and 3,699, and the opened heights to 15,000
(14,091) and 18,000 (16,872).

`UX-4494` to `UX-4497` moved it to 2,800 (`xl_both` 2,579 in CI's font): one
list of fixes and steps, and a still-open finding on one line. A row a block
took the 4,100 class's opened height to 10,000 (8,882); the rows' answers
took its words to 15,200 (15,052).

`UX-4620` to `UX-4623`: an element opens in its table and a part of a question
stands shut under it, so the small class's opened height went to 8,000
(`macro_micro` 7,224). What stands out of a row and the shut chapters' answers
took the 4,100 class's words to 15,500 (`xl_both` 15,353).

`UX-1023` (§6e.10) split the landed bound itself by size class: at
390x844 the compact class measures 8,308 px (`golden`) and 11,193
(`macro_micro`), bounded at 8,500 and 11,400 - the same
fifth-of-headroom convention, per class rather than shared, because a
narrow viewport does not fold the same content into the same pixels.
`UX-1145` stacks a pair's term above its value in compact; round 154's
merged tree reads 8,433 and 10,704 - 67 and 696 under the unmoved bounds.

`tests/unit/test_the_page_has_a_volume_budget.py` asserts both budgets
in **one** guard, so a change trading one for the other has to say so.
It also holds the bounds to being reachable: the largest run in each
class must sit within a factor of two of every one of them, because a
bound nothing can reach is not a bound. That clause is what forces a
budget *down* when a later item makes the page smaller — `UX-366` is
the next one due to.

## 4c. A control acts on the scope its label names, and it acknowledges the press (round 55)

Every control class on the page was pressed, on the page a user gets,
in the state a user lands in. Twelve classes; two of them do not keep
the promise their label makes.

**"Expand all" expanded nothing.** The pair was built on
`collapsible().all()`, which walks *sections*. `UX-347` moved the fold
to the *chapter*. Sections are default-open, so from a fresh load
`all(false)` set open what was already open:

```text
                          height   chapters open   sections data-collapsed=true
landed                    3,548              1/7                             0
after "Expand all"        3,548              1/7                             0
after opening each
  chapter by hand        13,844              7/7                             0
```

"Collapse all" worked, because sections were the layer it shut — so the
pair was not symmetric: one half acted on the fold the reader sees and
the other on a fold that is already open. A reader who wanted the whole
document clicked six chapter headings. `UX-355` gave `collapsible` an
`enclosing` layer, injected rather than imported, so both halves drive
both folds and "Expand all" now reaches 13,844 px in one press.

**"Copy 11 rows" said nothing.** Of four copy controls, `copy-step`,
`copy-sql` and `copy-view` change their own label on success; the most
numerous one — 13 of them on `golden`, 23 on `macro_micro` — wrote to
the clipboard and left no trace on the page at all. It now restores its
label through the function that builds it rather than a string captured
at build time, because the count that label carries follows the filter
and the bound.

- **A control's label names its scope, and the scope is the layer the
  reader is looking at.** When a fold moves to a new layer, every
  control that names "all" moves with it.
- **A repeated control's accessible name says what it acts on**
  (`UX-1155`): its visible label first, then the thing - "What these
  mean: <heading>", "Fold <heading>", "Focus: <uid>", "Copy command:
  <argv>". A table's tools end with the table ("Copy 5 rows: <table>",
  "Rows shown: <table>"), a copy control with what it copies ("Copy
  query: <question>"), and a twin's toggle is labelled by its own text
  and its drawing (`UX-1162`). Two controls of one kind share a name
  only when they act on the same thing; a name is never the heading it
  sits under.
- **Every action is acknowledged where the finger is.** A clipboard
  write is invisible by construction, so the control says so itself.
  `UX-279` made every copy control say *what* it copies; this makes it
  say *that it did*.
- **A control is exercised in the state a reader meets it in.**
  `UX-194` forbade dead controls and was satisfied by a listener being
  attached. A listener that runs and changes nothing is the same defect
  with a passing guard.
- **Copy states and copies the population it names** (`UX-1189`).
  Under a filter a table's copy takes every matched row, up to
  `ALL_ROWS_CEILING`, and says so ("Copy 60 matched rows", "Copy first
  200 of 600 matched rows"); unfiltered it takes the rows shown. A
  boolean copies as a JSON boolean, and the format is one page-wide
  "Copy tables as Markdown" box, not one per table.
- **A copy the browser refuses says so** and puts the text beside the
  button, selected (`UX-4651`). "Copied" is read off the write, not the press.

## 6a. What this borrows from Apple, and what each borrowing costs (round 55)

The user's standing reference for "considered". Five rules taken from
Apple's human-interface tradition, each with the measurement that says
what it would cost here, and one the page already gets right.

| borrowed rule | measured here | what it costs |
|---|---|---|
| **Deference** — chrome recedes so content leads | the `?` door is 121 of `golden`'s 257 buttons (47%) and 175 of 381 (46%) | one door per *block* instead of per value; §4a already moved the sentence, this bounds the door |
| **Symmetry** — every gesture has an inverse of equal cost | "Collapse all" shuts six sections; "Expand all" is a no-op | §4c |
| **Feedback** — an action reports, at the point of action | 3 of 4 copy controls acknowledge; the most numerous does not | §4c |
| **One primary action per view** | the emphasis budget (§4) bounds *color* per block and nothing bounds *actions* | extend §4's budget from tone to affordance: one emphasised action per block |
| **The default state is a complete answer** | the landed page is 3,548 px, one chapter, and it does answer "what should I do?" — verdict, three ranked elements, a runnable command | nothing; this is the property §3e's volume budget exists to protect |

And the one the page already borrowed well: **progressive disclosure
that discloses**. A chapter heading reads "Where did the time go? **Show
10 sections**" — the fold names its own weight before it is opened,
which is the rule `UX-318`'s depth budget was filed for and the model
the `?` door should be rebuilt on.

Two rows above were written as costs and decided in round 142:
*Deference*'s one door per block is §6e.4 (`UX-1021`), and *one primary
action* is §6e.5's fifth control grade, one per chapter (`UX-1027`).

Two Apple rules are deliberately **not** borrowed. *Consistency across
a platform* is a rule for a platform vendor; consistency across bga's
own surfaces — this page, its Perfetto and SQL pages, the CLI's
`describe()` — is not refused, since they print the same sentences
(§4e). *Delight* — motion, easing, ornament — is refused because the
page is printed and exported, and §6d asserts zero transitions; the
export constraint forbids motion *as meaning*, which is a narrower
refusal than this one.

## 3f. A budget is measured at the size the page is used at (round 58)

`UX-360` gave the page a volume budget and a guard that holds it. The
guard runs over the two committed fixtures, which are **11-element**
runs. Measured on the seeded 1,202-element run — the size
`gen-synthetic` exists to probe:

```text
                    budget   macro_micro (11)   scale (1,202)
opened height       34,000            28,257          54,968
words               12,000             9,883          33,864
controls               800               660           1,922
```

Every bound is exceeded 1.6-2.8x where no guard looks. So the rule the
budget needs is one level up from the numbers:

**A bound is stated together with the size it was measured at, and it is
enforced at the largest size the tool tells people to use.** A budget
measured only where the page is small has never met the page. And in
the mode people use it in: `UX-1050` measures the 4,100 class with both
planes and a store (`xl_both`), which no guard met past 11 elements.

This is `UX-363`'s lesson about the tier budget, in the other document:
there, one measurement was compared against the number that made it look
sized. Here, one *population* is.

`UX-367` is the item, and closing it taught the rule its own second
half. **The filing's own scale figures were measured wrong**: it
reported 70,577 px for the scale page against 28,213 for
`macro_micro`, but the first was measured with every `<details>`
forced open and the second with them closed. One row, two instruments.
Same instrument both ways, the overrun is 1.6x and not 2.1x — real,
and smaller than the number that argued for the item.

So: **a comparison is made with one instrument, and the instrument is
part of the measurement.** A budget stated at the size the page is used
at is worth nothing if the two sizes were not measured the same way,
and a table whose rows disagree about what was opened is the same class
of error as a bound nobody enforces.

## 1c. A superlative is a measurement, not an adjective (round 58)

`UX-326` made the tool's sentences contracts. Round 58 found the
strongest form of that rule being broken by a label:

```text
wait-category   "Biggest Opportunity: 5.9% of wall-clock (2.72s)"
joint-saving    "the top 3 are worth 23.1s (50% of the build)"
```

The finding that carries the word is 8.5x smaller than the one that does
not, and `headline.top_actions` agrees with the second.

**A word that asserts a maximum — biggest, largest, worst, top — is a
claim about every other candidate, and is only written where the tool
has compared them.** Where it has not, the sentence says what it
measured and stops. This is `UX-362`'s rule ("say what you own") applied
to comparatives rather than to planes.

The corollary the same round found: **the order a list is published in
is a claim too.** `findings[0]` and `findings[1]` are `info`, and the
first says of itself that it is "the intent rather than a finding". A
reader who reads top-down spends their first two entries on non-actions,
while the page's own first screen leads correctly. Two surfaces, one
payload, and only one of them ordered.

`UX-365` is the item.

## 4d. A handoff hands over this run's values (round 58)

The query library ships thirteen queries; three carry an `{element}`
placeholder, and the page fills all three with the literal `core.bst` —
a real element **of one fixture**, compiled into a library shipped for
every project.

```javascript
return question.sql.split("{element}").join(question.example ?? "");
```

The page knows this run's elements. It draws them in a table and names
three in `headline.top_actions`. The substitution reads none of them.

**Where the page hands the reader something to run elsewhere — a query,
a command, a link — every value in it comes from this run, or the page
says which value the reader must supply.** A pasted query that returns
zero rows because it names somebody else's element teaches the reader
that the handoff does not work.

`UX-218` already applied this to commands (`bga blast <this element>`);
this is the same rule reaching the SQL.

`UX-369` and `UX-368` are the items.

## 5a. Repetition is spent from the volume budget (round 58)

Counted over rendered blocks — `p`, `li`, `summary`, `td`, `h3`, `h4`,
longer than 40 characters — on `macro_micro` fully opened:

```text
138 distinct blocks, 17 repeated
repeated text: 4,742 of 21,914 block characters = 21.6%
x9  "No named threshold; computed in bga/findings.py"
x7  "Where the time is: 4 element(s) are 71.9% of the 43.2s critical path…"
```

Every repeat is individually defensible — `UX-229` says a claim carries
its provenance. **The total is nobody's, which is how it reached a
fifth of the page.** Three of the repeats are visible on the first
screen at once, because the decision chapter draws three top actions and
each carries the same provenance sentence.

The measurement rule matters as much as the bound: **count what a reader
sees as a unit.** Splitting `textContent` into sentences found *zero*
duplicates on the same page, because the repeated blocks sit inside
different surrounding text.

`UX-371` is the item.

Round 59 set the bound. Measured over every `p`, `li`, `summary`,
`td`, `h3`, `h4` longer than 40 characters, with every chapter and
every `details` open, after this item's own reduction:

```text
                     blocks  distinct  repeated chars  of total  share
golden      before       81        61           1,876    11,048  17.0%
            after        77        61           1,434     9,730  14.7%
macro_micro before      180       138           4,769    26,919  17.7%
            after       176       138           4,401    25,681  17.1%
budget                                                           21%
```

Both readings come from one instrument. Round 58's 21.6% above was
taken over a different block population and is not comparable with
either column — the repeated character count agrees to within 27 B,
the denominator does not.

**The reduction, and why it was the right one.** Every repeat is
individually defensible — a claim cited twice is cited twice — so the
question is where a repeat is *not* a citation. The decision chapter
drew three top actions and rendered the ranking rule under each: three
copies of one record, on the first screen, saying nothing about the
row they sat under. The rule is a property of the ranking, so it is
stated once below the list it ranked — the reader came for the actions
— and each fold says what differs. Where the actions come from
different findings the rule is not shared and the per-row placement
stands, so this is a branch and not a move.

The budget has a second half, and it is the one that makes it mean
anything: **the count of distinct blocks may not fall**. The cheapest
way to drive a repetition ratio down is to say less, and losing a
claim is not deduplicating it.

`UX-1156` carries the sentence rule into every open fold: a sentence
has one drawing, and every other place **names and links** it - a
finding off its own card by its title to the colon, the ranking rule
by its `#provenance` block. A lead's `data-said` members leave its
pairs. A link, a command and a stock absence line are not sentences
(`test_each_sentence_is_drawn_once.py`). `UX-1163` carries it to labels:
an evidence label the card's advice states leaves, and an exhibit's
sentence says only what no tick does.

## 6b. What this page may depend on (round 65)

The standing question `UX-397` filed — *has this page reached the point
of needing a table library?* — is answered here as a **rule**, because
the next candidate will arrive with the same argument and deserves the
same arithmetic rather than the same debate.

**A JS dependency is admitted only when both hold:**

1. the behaviour **cannot** be met by the table factory plus a platform
   primitive inside the volume budget (§3e), shown by a measured
   before/after of the export's *page* half — the `UX-382` split, not
   the total; and
2. the library's wiring-plus-conformance cost **measurably undercuts**
   the in-house cost, counting the work of making its DOM pass §1's
   mapping, §2a's grades and §7's walks.

The named prior is `tools/native_trace/trackevent.py`: a protobuf
writer written here rather than a protobuf dependency taken, for
exactly these two reasons.

**Why condition 1 is harder to meet than it looks.** The argument for a
library is normally *this behaviour would otherwise be re-implemented
in every module*. Measured, that premise is false here:

Round 65, when this was written:

```text
$ grep -ln 'renderTable\|buildTable' bga/viewer/*.js
bga/viewer/app.js          the one caller outside the factory
bga/viewer/primitives.js   the factory's parts
bga/viewer/structured.js   the factory

$ grep -rn 'el("table"' bga/viewer/*.js
bga/viewer/structured.js:435    one <table> is constructed in the viewer
```

The two counts are derived rather than restated (`UX-582`): the
paragraph below had aged by one module before anything read it.
`test_the_styleguide_names_its_guards.py` re-runs both:

```text
$ git ls-files -- 'bga/viewer/*.js' | wc -l
35                                  viewer modules
$ git grep -l 'el("table"' -- 'bga/viewer/*.js' | wc -l
1                                   modules that construct a table
```

Every table on the page — 31 of them on the round-63 export — is built
by `buildTable`/`renderTable` in `structured.js`, which already owns the
declared column specs, declared-not-sampled sorting (§3, `UX-284`), the
preset menus (`presetColumns`), Top-N and fold-the-middle, the density
strip, the copy control and `interrogable`'s filter bar. Every other
module *consumes* the factory; none hands one. So a behaviour
wanted on all 31 tables is **one change to one function**, and every
future table inherits it — which is the economics a library is adopted
for, already owned.

**And what condition 2 has to beat.** For the concrete candidate
(Tabulator, ~400 KB) on the export this rule was written against:

```text
bga view tests/fixtures/macro_micro/run --export
  export total   417,859 B
    page half    269,531 B
    data half    148,328 B
```

A 400 KB dependency is 1.5x the entire page half. Beyond the bytes it
imports three costs the filing did not price: **the styleguide is law
over this DOM**, so a library's markup either fails §1/§2a/§7's walks or
gets wrapped until the visual contract is re-implemented on top of it;
**the console guard** (`UX-334`) holds every served page to zero CSP
violations, and table libraries write inline style attributes as a
matter of course; and **there is no toolchain to carry it** — no npm, no
bundler, no lockfile — so one runtime dependency imports the whole
supply-chain and upgrade question `UX-296` was decided to avoid.

The rule prices candidates; it does not blacklist them. What it forbids
is adopting one on an impression.

## 6c. The browser is the library (round 65)

§6b says a dependency is admitted only when the factory *plus a
platform primitive* cannot do the job. This is the list of primitives,
so "can the platform do it" is a question with an answer rather than a
shrug. It is the living copy: a widget that wants a library checks here
first.

| primitive | what it replaces | state here |
|---|---|---|
| `content-visibility: auto` + `contain-intrinsic-size` | virtual scrolling — offscreen sections stop costing layout | **used** (`style.css`, sections inside a chapter) |
| `hidden="until-found"` | a fold reachable by find-in-page, without a `display` rule that also hides its text from `Ctrl+F` | **used** since `UX-1015` (`chapters.js` `setOpen`, the fold's one state setter) |
| `IntersectionObserver` | a scroll handler that reads layout every frame; scrollspy | **used** (`nav.js scrollspy`) |
| `scroll-margin-top` | anchors landing behind sticky chrome | **used** since `UX-317` |
| `popover` / `<dialog>` | overlay plumbing for the `?` apparatus (table focus is in-flow by §3a.2, never an overlay) | not used — §2b's mechanism is hand-rolled and works; a rewrite needs its own filing |
| `@container` | resize listeners for density adaptation | not used — §2a's grades are viewport-wide today |
| `:target` | selecting the jumped-to section without JS | not used |

**What `content-visibility: auto` bought, measured.** The page fully
expanded — every chapter open, every fold open, which is the state a
reader who opens the report is in — with the optimisation forced off
and on in the same browser, median of 25 forced reflows:

```text
fixture       DOM nodes    off                     on
scale (1,202)    23,040    70,932 px  25.9 ms      41,669 px   2.2 ms
macro_micro       5,366    48,224 px  12.9 ms      42,777 px   2.3 ms
golden            2,441    23,863 px   6.4 ms      27,214 px   1.9 ms
```

The number that matters is not the ratio at any one size — it is that
**layout cost stops tracking the document**. Off, it is 6.4 → 25.9 ms
as the run grows from 2,441 to 23,040 nodes; on, it is ~2 ms at every
size, because the browser lays out the viewport rather than the report.
That is the property `UX-397` was going to buy with 400 KB.

**And what it costs, also measured.** `scrollHeight` becomes an
estimate until a section has been rendered once: −41% at scale, +14% on
`golden`, from the 600px placeholder being smaller than a scale
section and larger than a golden one. `auto` in `contain-intrinsic-size`
is what makes it converge — a section keeps its real size once seen —
but a reader dragging the scrollbar before scrolling gets an estimate.
The page's own volume guards therefore force the optimisation **off**
before measuring: volume is a question about content, not about paint.
Turning it off there would hide its removal, so
`test_the_browser_is_the_library.py` holds the other half — the shipped
stylesheet really does carry it.

**Where the mark goes.** The rail's "you are here" is weight plus a
marker, never a tone: §4's emphasis budget is spent on findings, and
orientation is not severity. `aria-current="location"` carries the same
fact to a screen reader.

## 6d. Every control has a resting appearance (round 70)

`style.css` had **no base `button` rule**. Controls were styled where a
section happened to need one and everything else got the browser's
default. Counted over the booted export at 1440x900:

| | before | after |
|---|---|---|
| buttons (`macro_micro`) | 429 | 429 |
| distinct computed looks | 11 | 3 |
| on the UA's beveled grey | 52 | 0 |
| distinct looks at 1,202 elements | — | 4 |

`2px outset` on `rgb(239,239,239)` is the 1995 UA button, inside a page
that otherwise runs on a declared token palette. That is not a matter of
taste: it is a control no rule in this repository has ever described.

**The five grades**, keyed on the part of the appearance that carries
them — background, border style, radius, colour. A control is one of these or
it is a defect, and
`tests/unit/test_every_control_has_a_resting_appearance.py` reads them
out of a real browser rather than out of this file.

| grade | look | what it is for |
|---|---|---|
| **standing** | `--muted-bg`, solid, 8px | a control you press on purpose — copy, investigate, the rail's steps |
| **quiet** | transparent, solid, 8px | an inline toggle beside something it must not compete with — a fold, a chapter, a JSON door |
| **text** | transparent, solid, 8px, **`--accent` words** | shows more of what is already here, or copies one line: `fold-more`, `more-lines`, `copy-text` (`UX-4652`; dashed until then) |
| **door** | transparent, solid, **50%** | `UX-317`'s circular `?` |
| **form-control** | `--muted-bg`, solid, 8px | every `select` and text `input` at rest — the query builder, the view picker, the run picker (`UX-1051`) |

The **quiet** grade declares no weight: it inherits its context's, 400 in body text and 700 in an `h2`/`h3`, and the guard reads the declared weight, not a comparison with the parent's.

A grade is the look **at rest**. Hover, `aria-pressed="true"`,
`aria-expanded="true"` and `aria-current` are states drawn over a grade,
not grades: the rail's "you are here" (`aria-current="location"`, weight
and `--fg`, on the current chapter row and its section link alike) is
one such state, and the guard reads each button with it lifted.

`UX-436` asked for three. There were four, because **text** (dashed, and named reveal, until `UX-4652`) is a real
distinction, and
deleting it to reach a number would be the number driving the design;
§6e.5 added the fifth.

Two things this section does **not** do. It spends nothing on motion or
ornament: §6a refuses those on the export constraint and that refusal
stands — zero transitions, zero shadows, both asserted. And it is not
§4's emphasis budget, which bounds *tone* per block and says nothing
about whether a control has a resting appearance at all; a button can be
entirely un-emphasised and still not be the browser's.

## 6e. Rules from Apple's Human Interface Guidelines (round 142)

§6a borrowed five principles and priced them. This section turns the
HIG's foundations — hierarchy, harmony, consistency, clarity,
deference, accessibility — into rules for this page, each with the gap
it closes. **Every rule here is binding** since round 142: each was
proposed in round 141, accepted, and closed with the guard §7 names. The
rows: rule 11 is `UX-1015`, 8 `UX-1016`, 9 `UX-1017`, 1
`UX-1018`, 2 `UX-1019`, 3 `UX-1020`, 4 `UX-1021`, 7 `UX-1022`, 10
`UX-1023`, 12 `UX-1024`, 13 `UX-1025`, 6 `UX-1026` and 5 `UX-1027`.
**Priority** was the filing's order, by how visibly a reader fails
without the rule.

Measured on `main` at `98ab850`, on the landed page (no fold opened):

- **fixtures and export**: `python3 -m tools.bga_view <copy of
  tests/fixtures/macro_micro/run> --export mm.html` and the same for
  `tests/fixtures/golden/mixed_task_kinds`;
- **browser**: Chromium 1194 (`/opt/pw-browsers/chromium-1194`) through
  Playwright, `file://`, 1440x900 and 390x844, the light scheme, 800 ms
  after load;
- **counting**: *rendered* is an element whose `getBoundingClientRect()`
  has a non-zero width and height — on the landed page, not only the
  first screen; font sizes and families are `getComputedStyle` over every
  rendered element; doors are `button.describe`, their block the nearest
  `dl, table, section[data-section], ul, ol`; drawings are
  `svg[role=img]` with neither `aria-label` nor a `<title>` child;
- **style counts**: every `margin`, `padding` and `gap` length in
  `bga/viewer/style.css`, deduplicated after dropping a leading `0`.

These are the figures before round 142, kept as the baseline each
guard was falsified against; the guards hold today's readings.

```text
                                        macro_micro    golden
computed font sizes (§4f allows 4)                5         5    13.333px: UA default on <input>
chapter title vs section title               h2 17px/700 both    h1 is the wordmark
`?` doors / blocks holding them              191 / 39  127 / 29  43% of all buttons
rendered buttons under 24px in a dimension   73 of 77  54 of 58  of 446 / 294 in the DOM
drawings with role=img and no name           20 of 23   8 of 11
capitalisation conventions                          4          4  sentence, lower, UPPER, Capitalised
distinct margin/padding/gap lengths                23 in style.css
```

| # | HIG principle | the rule | closes | priority | guard it would take |
|---|---|---|---|---|---|
| 1 | **Hierarchy** | one outline: one `h1` (the run), `h2` a chapter at `--font-h1`, `h3` a section at `--font-h2`, `h4` a block at body weight 600, no level skipped; a reader tells a chapter from its section without reading either | chapter and section both `h2` 17px | 2 | the outline, below |
| 2 | **Consistency** | one concept, one word, one control, one place, on every bga surface — this page, its Perfetto and SQL pages, `describe()`; the reader's nouns (run, element, task, chain) are listed once, in this guide | two "why" controls per top action; three disclosure glyphs | 2 | the terminology matrix, below |
| 3 | **Writing** | sentence case for every heading, label, button and rail entry — no `text-transform` on words; a plural follows its count, never `(s)` | four conventions; `element(s)`, `core(s)` | 2 | a rendered-string inventory first, below |
| 4 | **Deference** | one `?` door per block, opening every description in it as one list | 191 doors in 39 blocks | 2 | booted: doors per block ≤ 1 |
| 5 | **One primary action** | no control is filled with the accent: the fixes are rows of one kind, each with its own text-grade Copy (`UX-4655`; `UX-1027`'s one `primary` a chapter until then) | §6a's row, never decided | 3 | the scope, below |
| 6 | **Harmony** | spacing comes from a scale on a 4px grid (`--space-1` 4px to `--space-8` 32px); no bare length in `margin`, `padding` or `gap` | 23 distinct lengths | 3 | source: every spacing value is a token |
| 7 | **Accessibility: targets** | every control's hit area is at least 24x24 CSS px with a fine pointer and 44x44 with a coarse one — stricter than WCAG 2.2 AA, below; a small glyph takes padding, not a bigger glyph | door 14x14px | 2 | both pointers, links included, below |
| 8 | **Accessibility: keyboard** | one focus ring, 2px accent, on every focusable element; Tab follows reading order; Escape leaves table focus; a sortable header is a button that shows its resting direction, sorts a quantity largest first on its first press, and ranks the whole population before any bound (`UX-1190`); a table of 10 rows or fewer has no sort, save a listing whose order is a claim - the critical path - which sorts at any length (`UX-1196`) | a designed ring on `button` only | 1 | the keyboard journey, below |
| 9 | **Charts** | a drawing's accessible name is its sentence (§6), and every drawing shape has an accessible route to its labelled values | 20 of 23 unnamed | 1 | the name and the route, below |
| 10 | **Adaptivity** | two size classes, regular (≥ 60rem) and compact; the budgets (§3c, §3e) are measured in both, and compact draws no empty chrome; in compact a term stacks above its value, a chip is one line, and only the header sticks (`UX-1145`) | budgets at 1440x900 only; an empty band under "Sections" at 390px | 2 | the volume guard gains a compact column |
| 11 | **Search** | find-in-page reaches folded content: a folded chapter's sections are `hidden="until-found"`, and the reveal goes through the same state setter as the chapter's control; a twin table and an SQL paste are `until-found` too, and a row a bound detaches is reachable through Jump, which indexes every element the payload has, as the bounded table's filter placeholder says (`UX-1179`); a head-and-tail fold's middle rows print and copy and its stub does neither, and a link to a folded row opens the fold first - Ctrl+F does not reach one, since a `tr` ignores `until-found` (`UX-1196`) | 5 of 6 chapters are `display: none` to Ctrl+F | 1 | find, fragments, controls and print, below; `test_print_and_find_reach_the_content.py` |
| 12 | **Clarity** | an absence is one sentence: what is missing, why, and the command that fills it; no punctuation around an empty value; two or more absent values in one block are one sentence naming them ("Not recorded: A, B."), two or more zeros another ("Zero: C, D."), a boolean and a row carrying the run's advice keep their rows and the JSON view keeps every field; every count in reader text carries the group separator; an absence names the series its question reads; a quantity in prose uses the format its row uses; a separator never ends a line alone (`UX-1252`, `UX-1270`) | the header's orphan "—" with the reader "anyone" | 2 | booted: no separator beside an empty node; no two absent or two zero rows running, no false folded, no dt "None", and the rail's separator on its link's line (`test_an_all_clear_run_is_one_sentence.py`); no bare four-digit count and no raw seconds in prose (`test_a_quantity_is_formatted_where_it_is_shown.py`) |
| 13 | **Progressive disclosure** | one glyph pair, ▸ closed and ▾ open, at the start of the label; the label names the content and its count first; a nested fold then adds §3a.1's depth after it ("inputs: 2 rows, 1 level"), never the depth alone; a fold name two rows share takes its row ("Elements · Level 3"), since the rail, the tree and Jump read it alone - it may repeat its cell's label (`UX-1177`) | "1 level, 2 rows" | 2 | booted: one glyph pair; no label is depth and count alone (`test_one_disclosure_glyph_pair.py`); level folds read apart (`test_jump_finds_what_the_rail_lists.py`) |

**Rule 1, the outline.** `chapters.js` makes both the chapter title and
the section title an `h2` today, and the viewer's CSS and JS select on
that level (`section[data-section][data-collapsed="true"] > *:not(h2)`
would hide a section's own heading once it is an `h3`). The row that
implements this re-derives every selector that names a heading level.
Its guard walks the rendered outline: exactly one `h1`, no level more
than one below the heading before it, every rail link landing on a
heading of its entry's level, and sizes strictly decreasing by level
below `h2` - `h1` ties `h2` at `--font-h1` (`UX-1047`), the outline's
one allowed exception, and never falls under it.

**Rule 2, the terminology matrix.** "One word, one control, one place"
cannot be applied literally across four surfaces with different jobs,
so the rule is a matrix: one row per reader concept (run, element,
task, critical path, chain, capture, finding, next step), one column
per surface (this report, the Perfetto page, the SQL page,
`describe()`), each cell the word that surface prints. Words must agree
across a row; controls and placement may differ, and a differing cell
records why. The guard reads the rendered strings of each surface
against the matrix, so a new word for an old concept reddens.

### 6e.2. The terminology matrix

Measured on `main` at `98ab850`, booted on `golden`/`macro_micro`: two
"why" affordances on every top action (a plain `a.why` link to
`#findings` and `renderWhyRanked`'s disclosure); `bga/viewer/part_trust.js`'s
"What this **capture** supports" heading against "Could not load this
**run**", "This **run** names this element..." elsewhere on the same
page; `bga/schemas.py` (651 `"description"` fields feeding the `?`
door) says "the **build**"/"this **capture**" 49 times where the
subject is the run as a whole.

One row per reader concept the page, `perfetto.html`, `sql.html` and
the schema's own `description` fields (the `?` door's "describe()")
name; the word that wins, and the rejected synonym found in rendered
text. A row with no measured drift keeps its one word for completeness.

| concept | word | rejected synonym | measured on |
|---|---|---|---|
| the whole thing analyzed | run | build, capture | this report's headings/banners; 49 schema descriptions still say "build"/"capture" - not swept this round, `UX-1019` |
| a BuildStream recipe | element | — | this report; `element\|KIND\|KIND\|n` is register (§4g item 3), not this row - a scheduler task (one fetch or build attempt on an element) is a different, kept concept, not a synonym for the element it acts on |
| the longest dependency path | critical path | — | most prose already says "critical path" (`element.js`, `questions.js`, 20+ schema descriptions); four `part_first.js`/`part_time.js` labels still say "chain", found but not fixed - renaming them costs 6 words, over §3e's `macro_micro` volume budget by 6 (`test_the_page_has_a_volume_budget.py`), so the guard does not yet enforce this row rather than trading one guard's red for another's |
| an answer the page ranks | finding | — | this report |
| the runbook step a reader takes | next step | — | this report |
| the cap of builders at the host's cores (`UX-861`), as a binding constraint | host cores | — | the 2,402-element two-plane page read "Binding constraint: CPU" while 0.86 of 4 cores were busy (`UX-1246`); "CPU" stays the word for a CPU figure that binds unclamped, so it is not a rejected synonym here |
| a task's share of the active window | wall-clock share | — | its column read "Duration" beside the element table's own on the 1,202-element page (`UX-1184`): a column named for a quantity is that quantity, titled from its field; "Duration" is an element's or task's own - `test_a_column_is_named_for_its_field.py` |

The guard reads this table's `word`/`rejected synonym` columns and
reds on a rejected synonym inside a rendered `h2`/`h3` — the surface
the one measured defect above was on; the schema-description surface
is named, not swept, and is `UX-1019`'s one open deviation. One
heading keeps "build" outside this row's meaning - "Which build of
bga measured this?" names the analyzer's own software build, never
the run - and the guard excepts that one string rather than widen
the rule to a sense it does not name.

#### 6e.2.1. Keyed concepts (UX-1144)

A value the page labels on several surfaces takes one reader name,
read off `TERMS` in `bga/viewer/format.js`, or off the field's schema
`title` in `bga/schemas.py` where `TERMS` has no key for it (Peak
tasks at once, `UX-1151`); schema drawing labels repeat it. A data key is a `dt`'s `data-key`, a `dd`'s or waterfall
row's `data-field` suffix, or a drawing tick's `data-mark`. Measured
on the two-plane synthetic page before: 3 names for the floors, 3 for
the gap, 1 name for 2 coverages.

A floor keeps its symbol and every label names it beside the symbol
("Chain floor T∞"), so the first use teaches it; a sentence after it
may say the symbol alone (`UX-1159`, a default open to the owner).

| concept | data keys | word | rejected spelling |
|---|---|---|---|
| the critical-path floor | `t_infinity_observed`, `t_infinity_us`, `chain` | Chain floor T∞ | T∞ (observed), T infinity observed, T infinity, critical path |
| the cold critical-path floor | `t_infinity_cold` | Chain floor T∞ (cold) | T infinity cold |
| the resource floor | `lb`, `lb_us` | Resource floor LB | Lb, certified lower bound |
| the replay makespan | `t_c` | Replay makespan T_C | T c |
| wall clock beyond the critical path | `scheduling_gap_us`, `gap` | Scheduling gap | Beyond the chain, off the path |
| the processes Plane 2 saw | `plane2_coverage.processes` | Plane 2 processes | Plane 2 coverage |
| an element's CPU share Plane 2 attributed | `cpu_coverage` | Plane 2 coverage | — |
| the headline confidence score | `primary` | Confidence | Primary |
| the most tasks running at once | `peak_concurrency`, `max_observed_concurrency` | Peak tasks at once | Peak concurrency, Max observed concurrency |

`tests/unit/test_one_concept_has_one_label.py` reads this table,
collects each concept's labels by data key on the two-plane page,
`golden` and `macro_micro`, and reds on more than one (first letter folded);
it also reds a word that is neither a `TERMS` value nor a schema `title`.
Values - `1.00` against `100%` - are §6e's number format, not this row.

**Rule 8, the keyboard journey.** A computed `:focus-visible` outline
shows a ring exists, not that the page is operable. The guard drives
one journey with the keyboard alone and asserts each landing: Tab to
the rail, open a chapter from its rail row, Tab into that chapter's
first table's tools, enter table focus, Escape out of it, and find focus
returned to the control that entered it. Every stop shows the ring, and
Tab order never leaves the reading order.

**Rule 3, the inventory comes first.** A source check for
`text-transform` and a grep for `(s)` pass most generated labels
unread. The row first collects every heading, button, `summary`, rail
entry, `th` and `option` rendered on `golden`, `macro_micro`, the
1,202-element run, and the served page with its Perfetto and SQL
pages. The case rule and its exceptions (code, units, product names,
acronyms) are then written from that inventory, and the guard reads it.

**Rule 5, the scope.** Every chapter, open or shut. The first screen
ranks its fixes by order and by a bar, so a filled button would say a
second time which one is first. The guard counts `button.primary` with
every chapter open and finds none.

**Rule 7, the standard and this project's choice.** WCAG 2.2's 2.5.8
(AA) asks for 24x24 CSS px but excepts a smaller target with enough
spacing around it, an inline target in a sentence, an equivalent
control, and a few others (<https://www.w3.org/TR/WCAG22/#target-size-minimum>).
bga keeps only the inline exception — a link inside running prose — and
drops the spacing one, because a table cell's controls sit closer than
the spacing rule assumes. The guard measures every visible `button`,
`a`, `input`, `select` and `summary` outside running prose, once with a
fine pointer and once under touch emulation (`hasTouch`,
`pointer: coarse`).
A checkbox inside its wrapping `<label>` is measured by the label's box,
which activates it and is its target, so the box keeps its text's size
(`UX-1209`, `tests/unit/test_controls_meet_the_target_size.py`).

**Rule 9, the name and the route.** A sentence names the image; it does
not make its marks, values or threshold readable. A sentence that is only
a range and a count ("0 ms → 8.1 min across 6 rows") names no image, so
a column strip's name leads with its column ("Buckets: 0 ms → …", `UX-1155`),
a published strip's with its key, and a column strip's route is every row
value it plots, never a range (`UX-1162`) - up to 600 characters; past
that a route states its count, min, p50, p90, p95, max and far outlier,
and its `aria-details` names the table (`UX-1202`,
`test_a_status_is_announced.py`). Each drawing shape
names its route: the density strip, decomposition and interval draw
their table twin (§2a, §2f) behind a control in the same figure, and an
annotation-grade drawing points at the table or values it sits beside
with `aria-details`. The two exhibit drawings in `part_compare.js`, the
comparison band and the store trend, have no twin named here, so the
row that lands this rule draws one for each. The guard asserts, per
`svg[role=img]`, a non-empty name and a route that resolves to a node
carrying every published mark with its label - a node the accessibility
tree exposes, never a `hidden` one (`UX-1169`). A mark says its own
value on hover: every mark carries a `<title>` with its value, and a
sparkline gives every point one, not only the points it dots. A strip
names its outliers: past 10x its p90, the rest scale to a break at 90%
of its width and the max sits at the edge, named by its row where the
strip is a column's (`UX-1192`).

**Rule 11, the mechanism.** A `hidden="until-found"` element that CSS
also gives `display: none` is not revealed by find
(<https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Global_attributes/hidden>),
so the change is in three places:

- `style.css`: the rule
  `section.chapter[data-open="false"] > section[data-section] { display: none; }`
  goes; the fold is the attribute alone. The `content-visibility: auto`
  rule on `section.chapter > section[data-section]` (§6c) must exclude
  `[hidden]`, or it overrides the browser's `content-visibility: hidden`
  and shows the folded section. Print keeps opening everything, by a
  print rule on `[hidden="until-found"]`.
- `chapters.js`: `setOpen(box, open)` stays the one state setter — it
  writes `data-open`, adds or removes `hidden="until-found"` on the
  chapter's sections, and `labelFold` updates `aria-expanded` on the
  chapter control and the count on the rail row. Each folded section listens for
  `beforematch` and calls `revealChapter`, so find, fragment navigation
  (which also fires `beforematch`) and the controls take one path.
- A browser without `until-found` treats the attribute as `hidden`, so
  find misses the fold exactly as it does today.

The guard, booted: a folded section computes `content-visibility:
hidden` and a `display` other than `none`; a dispatched `beforematch`
opens its chapter and sets `aria-expanded` on both controls; navigating
to a folded section's fragment does the same; the chapter control and
"Expand all" still round-trip; and print media shows every section.
Find itself is not scriptable, so these are its preconditions.

**What stays refused** (§6a): motion, translucency and shadow. Depth
marks only what floats, and nothing on this page floats.

## 2e. A ranked map is a table's question, not a fifth shape (round 65)

§2d says the vocabulary grows *only where an existing shape cannot make
the comparison*. `UX-411` is the first time that rule was applied to
refuse one, and the refusal is worth writing down beside the rule.

`UX-396`'s census found two sections publishing a **ranked map** — one
measure over many data keys, with no order the schema declares:

```text
by_binary            11 values, all count          one call count per binary
wall_clock_share_us  11 values, all duration_us    one duration per task uid
```

None of the four instruments draws it. A series is ordered, a
distribution is a percentile record, a decomposition is a published
total in published parts, an interval is a value on an axis. So the
question §2d asks is whether the comparison can be made without a new
shape, and it can:

- **The page already answers "which is biggest", and not with a
  drawing.** Sort a column, choose `Top N by <column>`, type in the
  filter box, read `columnStrip` beside the header (§3d, §2a). That
  mechanism is general and every table has it. §4's emphasis budget
  spends emphasis once per block; a fifth instrument would be a second
  answer to a question already answered.
- **A ranked map grows with the payload, not with the run** — one key
  per binary, per task uid. A bar per key is unbounded by
  construction, which is what §3e's volume budget exists to stop.
- **`UX-193`: the page chooses nothing.** Drawing a ranking asserts an
  order the schema does not declare.

The decision is recorded where the census reads it, in
`tests/unit/test_a_shapeable_population_is_drawn.py`'s `RANKED_MAP`,
and `test_the_four_instruments_are_the_four_that_exist` is its guard: a
fifth name appearing there means this reasoning was revisited.

**This is a refusal of a drawing, not of the bound.** Measured at 120
keys, both sections draw every pair and no table — `UX-413`'s defect in
the shape its sweep cannot see, filed as `UX-419`.

## 1d. A command is a shape, and the shape is one line (round 69)

The page's "What should I run next?" control is a table whose middle
column is headed `Run`. Probed in the booted export of a 1,202-element
run, at 1440x900:

```text
mono=False code=False btn=False  bga, blast, layer08/mod073.bst, /tmp/…
```

not monospace, no `code` element, no copy control. Behind it:

```json
"argv": ["bga", "blast", "layer08/mod073.bst", "/tmp/…/run"]
```

**The same field renders correctly two other places.** `part_trust.js`
and `part_first.js` both do `argv.join(" ")` and attach a copy control.
The third site declares it a table column (`bga/schemas.py:3134`) and
gets the generic array path.

The generic path is not misbehaving. `["bga", "blast", …]` is a *short
scalar array*, and §1 says a short scalar array renders as the inline
`code` list — values, separated by commas. **The mapping is being
followed. The mapping has no row for a command.**

So the rule is one level up from the bug:

**A value the reader is meant to paste into a shell is one string, not
a list of its words.** It renders as a single line, monospace, with the
copy affordance §4c requires, and its separator is the shell's — never
the comma a list-rendering control supplies. A command is a *shape*, so
it lands in §1's table with a hint that declares it, rather than each
site joining the array itself and one site forgetting.

This is `§4d`'s failure wearing different clothes. There, a query was
handed over filled with somebody else's element; here, a command is
handed over punctuated so it cannot run. Both look complete. Neither
works when pasted, which is the only test either one has.

The general form, and the reason this sits in §1 rather than in a
bug report: **where one payload field is rendered by more than one
site, the shape is what they must agree on.** Two sites knowing a
private fact about a field — that its elements join with a space — is
the drift the shape-dispatch exists to prevent, and the third site is
not the defect so much as the proof.

`UX-429` is the item. Its row in §1's table and its hint in §1a land
together with the schema change, because
`tests/unit/test_the_contract_names_its_vocabulary.py` holds §1a and
`bga/schemas.py` equal in both directions: a documented hint nothing
emits reddens exactly as an undocumented one does.

## 1e. A runbook is a shape (round 97)

The next steps rendered **twice** in chapter 1. Measured on
`macro_micro`, exported and booted at 1440x900:

```text
(a) decision panel     ol.next-steps > li.next-step[data-step]   3 steps
(b) section next_steps <table data-table="next_steps">  Why | Run | From
    Run cell     bga blast core.bst /tmp/.../run   wrapped over 3 lines
    From cell    critical_path_detail               a raw key (§4b)
```

§1 sends "array of objects" to a table and that is right for a
population — rows a reader compares, sorts, filters. This array is not
a population. It is three commands in order, each with the reason it
was chosen and the section it was chosen from, and a table renders the
one thing a reader came for — the command — wrapped across three lines
in a 310 px cell.

**An array of objects with a `bga:command` member and a `reason` is a
runbook, never a table.**

```html
<ol class="next-steps"><li class="next-step" data-step>
  <p class="why">…</p>
  {command line, §1d}
  <a class="from" href="#critical_path_detail">from: {section question}</a>
</li></ol>
```

Three properties, each of which the table broke:

- **Rendered once.** The panel keeps it — a reader who has just been
  told what is wrong is standing there — and the section becomes one
  link to it. Two copies of the same three commands was §5a's
  repeated-text budget spent on a duplicate.
- **The citation is a question, not a key.** `follows_from` names a
  published section, so it links to it and is labelled with what that
  section asks. §4b's rule; the `From` column printed
  `critical_path_detail`. A step that follows a *finding* has no
  anchor of its own, so it links the findings list and carries the
  finding's own claim.
- **Declared, not sniffed.** `bga:runbook` is on the `next_steps`
  declaration (§1a), the way every other shape here is. `constraints`
  and `findings[].evidence` are the payload's other `{reason, …}`
  arrays and neither is ordered or runnable, so a sniffing rule would
  have caught both.

`UX-669` is the item and
`tests/unit/test_a_runbook_is_not_a_table.py` is the guard. Ten
mutations, each reddening a named clause; the one that found a vacuous
clause is the tenth — *every array of objects becomes a runbook* — which
stayed green against a control counting `critical_path_detail`, a
section this branch never draws.

## 3g. A budget counts what its consumer spends (round 69)

`tools/bga_view.py` carried **one** bound on the Perfetto handoff when
this section was written:

```python
TRACE_BUDGET_B = 4 * 1024 * 1024
```

Measured on a 1,202-element run with both planes, 14,424 traced
processes:

```text
                      measured        bound
trace bytes            795,371    4,194,304    19.0% of it
slices                  14,446            -
tracks                  15,650            -    nothing bounds this
```

The trace sits at a fifth of its byte budget and carries **more tracks
than slices** — one process track per element, one thread track per
traced pid. Perfetto draws a row per track, so the reported freeze is a
drawing cost. Bytes are what the budget counts; tracks are what the
consumer spends.

**A budget is stated in the unit its consumer actually spends, and a
bound on a proxy for that unit is not a bound.** §3f gave the budget
family its first half — a bound is enforced at the largest size the
tool tells people to use. This is the second: measured in the right
currency. A capture can pass this budget with room to spare and be
unopenable.

What makes this one hard to see, and worth a section rather than a
fix: **the byte figure is not wrong.** It is real, cheap to obtain,
honestly reported, and it correctly bounds the thing it was written
for — transfer, and whether the export inlines. It simply is not a
measurement of what the reader is complaining about. That is the
fixing guide's §5 arriving on the design side, where the tell is not a
bad number but a good number answering an unasked question.

**Closed, and where.** `UX-430` added `TRACE_TRACK_BUDGET`, the bound
in the unit above; `UX-446` put all three in
the ceilings table (now in [`viewer.md`](../guides/viewer.md)) and derived that table
from `bga_view.CEILINGS`, so a fourth bound in a fourth unit reddens a
guard rather than waiting for a reader to be stuck. What is still open
is the bound's *value*: `UX-445` measured the emitter's curve, could
not reach Perfetto's UI to measure the drawing cost, and left the
number where it was rather than re-siting it on the wrong evidence -
which is this section's own rule, applied to its own fix.

The test to apply to any bound on this page: *name the thing that goes
wrong when it is exceeded, then check the budget counts that thing.*
Here the thing that goes wrong is Perfetto not drawing, and nothing in
the budget's units appears in that sentence.

`UX-430` is the item.

**And a page has modes, not only sizes.** `#actions-group`, the Perfetto
handoff in the rail, measured on the same capture in both:

```text
                 group      share of rail    visible paragraphs
export           208x39px          4.9%              1 of 3
served          208x157px         19.5%              2 of 3
```

Four times the height in the mode `bga view` opens by default — the
export hides two of the three paragraphs, so a guard whose fixture is
the export reports a box the reader never has. Its fixture says the
choice out loud, and reasonably: "the header, its budget and the room
rule are identical in both". They are. The handoff group is not, and it
is the thing being measured.

So §3f's rule has a second dimension. **A bound is enforced at the
largest size the tool tells people to use, and in the mode people use
it in.** `UX-435` is the item.

## 3h. The rail is a source list (round 90)

Round 90's design review, on a capture with every plane:

```text
nav.toc                          240 × 804 px · scrollHeight 1,902 (2.4 rail-screens)
entries                           82 (67 sections + 14 sub-entries + 1 store)
disclosure elements                0 - a flat <ul> per chapter
visible without scrolling the rail    16 of 82
scrollspy                        marks aria-current - rail.scrollTop stays 0
```

§3b's click budget and §3c's distance budget hold; the rail spends the
reader's own distance budget on itself, and "you are here" never comes
into view. A source list is grouped, discloses, and has one selection -
this rail had the groups and the mark and no disclosure.

Since `UX-4654` the side list is one button a chapter, with no counts and no
sections; the jump box and the tools are in the header. Until then:

**The rail shows every chapter, and only the sections of the chapter
the reader is in; the rail row goes to its chapter, and the fold is the
document's.** `data-current` on one `li[data-chapter]` follows the
scrollspy mark; a row press moves it, opens the chapter and lands on
its head, and never shuts anything (`UX-1046`). `nav.toc > ul.chapters >
li[data-chapter][data-current] > button[aria-current="location"] "▾ <title> · <n>" >
ul.sections > li > a[aria-current]`. The scrollspy mark calls
`scrollIntoView({block: "nearest"})` on every update, so the current
entry is always inside the rail's own viewport rather than merely
marked off-screen. `investigate`'s per-element list, previously the one
rail scroll `UX-254` bounded with `max-height: 12rem; overflow-y:
auto` (the shape §3a.3 already abolished for tables), needs no scrollbox
of its own once disclosure bounds what is drawn.

`UX-271` refused a *JSON-shaped* tree; this is the chapter grouping,
already the rail's own, made foldable - a different object, and the
content per chapter is unchanged (`UX-640`'s label authority).

**The map leads and the tools follow** (`UX-4485`). The jump box is the
first control, then the run picker and the handoff where there are any,
then the chapters, then Prev and Next, the folds and the copy tools. A
chapter row has no box at rest: its count stands at the right edge, and
its sections hang from one line, muted, with the current one in ink.

`UX-667` is the item.

## 4e. A handoff says what it could not carry (round 69)

Same capture. `run/graph.json` holds 3,500 dependency edges; the
emitter reported:

```json
{"flows": 19, "flows_dropped": 0}
```

3,481 edges reached no arrow, and the counter that exists to report
loss read zero. `_plane1_flows` has two skip paths and counts one — the
uncounted one means "one end of this edge produced no task", which is
what a cached element is, and therefore what most edges of an
incremental build are.

**A handoff that drops part of what it was given states how much and
why, and a counter that names one reason for loss reports every
reason.** §4d says a handoff hands over this run's values; this is its
converse — where it cannot, it says so rather than handing over a
smaller thing silently.

The sharp edge is the zero. A zero meaning "nothing was lost" and a
zero meaning "this counter does not watch that door" are
indistinguishable to the reader, and the second is strictly worse than
no counter at all: **it converts an absence the reader might have
questioned into an assurance.** A reader who sees 19 arrows and no
count wonders. A reader who sees 19 arrows and `dropped: 0` concludes
the graph really is that sparse, and stops.

So the rule has a second clause: **a count of what went wrong is
reported to the reader, not only to the caller.** `flows_dropped` rides
the render result and is asserted in a guard; `describe()` never prints
it and nothing under `bga/viewer/` reads it. A number that only a test
can see is not a report.

`UX-431` is the item.

**Closed in round 70.** `flows_dropped` is now `flow_losses` - the edge
count, how many became arrows, and one key per named reason for the
rest, with the invariant that they sum. `describe()` prints it on every
run that had edges, including the run that drew them all, and
`questions.js` renders the same sentence on the handoff page. The
served page is the half still missing (`UX-443`): `UX-296` moved the
render off the startup path on purpose, so `run.json` is written before
anything has counted an edge.

## 4f. The type scale (round 82)

**The fifth step** (`UX-4483`). `--font-hero` at 34px is for one line on
the page: how long the build took. The four steps below are for reading;
this one is the answer the page opens with. A second element at that
size is a defect.

Measured on the booted golden export at 1440x900, before this item:
**18 distinct `getComputedStyle(...).fontSize` values**, from `body/td`
at 15px to an unstyled `h3` at 17.55px - the browser's own `1.17em`
default, sitting *above* the 16.8px `h2` it renders under
(`python3 -m pytest tests/unit/test_the_type_scale_is_four_steps.py`,
before this item's fix, reproduces both). Three prose lines measured
alongside it, each read against `p.diagnosis`'s unclamped 983px box at
15/16.32px: ~122 characters (the verdict), ~133 (a finding title),
~127 (a next-step reason) - `p, li > p, dd` had no `max-width` at all.

Color and emphasis have budgets (§4, §4.5); type had none, so every
section that wanted a slightly different weight of "small" wrote its
own `rem`, and nesting compounded them - `.decision .diagnosis`'s
`1.02rem` inside a page whose `h2` was `1.05rem` is two numbers a
reader was never meant to tell apart.

**The scale is four steps, named, never a bare `rem`/`em`/`px`:**

```text
--font-h1:    21px
--font-h2:    17px
--font-body:  15px
--font-small: 13px
```

The outline maps onto the steps (§6e.1, `UX-1018`, `UX-1047`): `h1` the
run at `--font-h1`, `h2` a chapter at `--font-h1` too - the one allowed
tie - `h3` a section at `--font-h2`, `h4` a block at `--font-body`
weight 600 - so no level below `h2` is a fifth size a reader has to
learn, and each is mechanically smaller than the one above it rather
than smaller by convention. `p, li > p, dd { max-width: 72ch }` bounds
the line regardless of the viewport underneath it.

**§4b extended to sentences: a task id or a payload key is never bare
in prose a reader sees.** §4b already said a *citation* is a question,
not a key (`UX-669`); this is the same rule applied past the citation
label to the sentence around it. Three examples, measured before and
after:

```text
before (265 chars, provenance, `bga/provenance.py`)
  The critical path is 100.0% of the task horizon - the span from the
  first task's start to the last one's finish, which excludes
  BuildStream's own startup - and that is >= the 90% at which the chain
  rather than the scheduler is called the constraint, so chain_bound.

after (275 chars)
  The critical path is 100.0% of the task horizon (the span from the
  first task's start to the last one's finish, excluding BuildStream's
  own startup), at or above the 90% line at which the chain rather than
  the scheduler is called the constraint, so this build is chain-bound.
```

The raw `>=` (a `rule.comparison` payload field) and the bare
`chain_bound` (a `headline.diagnosis` payload value) read as code to a
reader who is not the schema; `at or above` and the hyphenated
`chain-bound` are this file's own existing convention for the same
fact (`_wait_category_rule` and `DIAGNOSIS_SENTENCES`), just not yet
applied here.

```text
before (157 chars, the capacity note, `bga/analyzer.py`)
  native build-system parallelism (--max-jobs) is modelled for this
  capture from its own Plane 2 measurements - see the capacity
  recommendation below (UX-116).

after (158 chars)
  native build-system parallelism (--max-jobs) is modelled for this
  capture from its own Plane 2 measurements; see the capacity
  recommendation below (`UX-116`).
```

A bare `UX-116` reads as a word in the sentence rather than a citation;
backticking it is the same move `` `UX-669` `` and every other citation
in this document already make.

```text
before (240 chars, the max-jobs advisor, `bga/findings.py`)
  core.bst asked its native build for -j1 while the rest of this
  build asked for more: remove `notparallel` / raise that element's job
  count first. That is capacity you already have, and unlike --builders
  it cannot contend with itself (UX-83)

after (246 chars)
  core.bst asked its native build for -j1 while the rest of this
  build asked for more: remove `notparallel` or raise that element's
  job count first. That is capacity you already have, and unlike
  `--builders` it cannot contend with itself (`UX-83`).
```

The `/` stood in for the word "or" - a slash-alternative reads as a
regex to a reader mid-sentence - and `--builders` and `(UX-83)` were
the same bare-payload/bare-citation defect the other two examples have.
None of the three changed what they claim; the `Verification Log` and
the golden/`with_timeline` fixtures carry the after text.

**Guard**: `tests/unit/test_the_type_scale_is_four_steps.py`, on a real
browser (`tests/browser.py`) against the golden and `macro_micro`
exports: distinct computed sizes <= 4, every `h3` strictly smaller than
every `h2`, and no `p`/`li > p`/`dd` box wider than 72 widths of its
own font's `0` glyph (a canvas 2D measurement, not a re-read of the
declared `max-width` - a rule widened to `130ch` would still agree with
itself). Two source-level clauses hold the tokens and the `max-width`
declaration are actually in `style.css`, independent of any render.

`UX-674` is the item.

## 2f. A distribution twin draws every mark it publishes (round 115)

Measured on the 1,202-element synthetic export, `blast_radius_distribution`:

```text
payload   n, min, max, deciles p10..p90, p95, p99, is_flat        16 marks
sentence  "0 → 1201, median 30, p95 575 — n=1202."
twin      min 0 · median 30 · p95 575 · max 1201 · n 1202          5 rows
mean      not published
```

§2a says a drawing carries its table twin; the twin is the drawing's
data, not a second sentence. **A distribution's twin is one row per
published mark, in the population's order — min, the deciles, p95,
p99, max, mean, n — and the sentence stays on the median and p95.**
The mean joins the shape as a declared quantity; on a heavy tail it is
the mark that most needs the median beside it, which is why the
sentence does not move to it. A flat population keeps its one line.

`UX-827` is the item.

## 3m. A finding is a row (round 361)

Measured on a build of 131 elements at 1440 px, before: 17 open finding
cards, 5,133 of the landed page's 8,083 px, each with its evidence, its
commands and its copy control. A reader looking for the one that matters
read all of them.

**A finding opens as one row - severity as a mark and a word, the title,
the next step - and its body opens under it.** The row is a `details`,
so find-in-page, print and a link to the finding all open it. Only High
titles are bold. A finding with no step is behind "Also noted" already,
and stands open there: a fold in a fold is a second press for one answer.

`UX-4484` is the item.

## 3n. An answer first, and what it rests on one press under it (round 362)

Measured on the same build at 1440 px with every chapter open: 61,108 px,
of it 19,533 in 24 element cards, and 22 of 56 sections began with a list
of up to 20 figures and no sentence.

**An element's card opens as one row** - its name, what it took, what
fixing it is worth, its gravest advice (`UX-4486`). It is a `details`, as a
finding is: a link, focus, Expand all, find-in-page and paper open it.

**A block of figures says its answer in one sentence read off published
fields (`SECTION_ANSWERS`), and more than four figures, or any table among
them, fold under it as "All N figures"** (`UX-4488`). A drawing with its
own sentence is an answer. A block with nothing to say stays open: a fold
under no answer hides the only thing there.

The cores over time stand in the machine chapter as lanes (§2d,
`UX-4487`), on the decision's own axis.

## 3o. Say each thing once, and ten rows of it (round 363)

Measured on the same build with every chapter open: 25,576 px at 1440 and
39,147 at 390, of it 3,748 and 7,027 on the first screen. The fixes were
listed four times, 13 findings stood open, and a table opened on 40 rows.

**A section that holds the figures of a drawing, or a list the decision
has already drawn, is one line under it** (`TWINS`, `UX-4490`): its
question and "as a table of N rows". It stays a section: its link, its
JSON door, find-in-page and paper reach it. Expand all opens every fold of
these kinds, and Back shuts what it opened. Up to five findings are a list;
more stand in the chapters they answer (§3u).

**A table opens on ten rows, and at twelve or fewer it opens whole**
(`UX-4491`). "Show N more rows" under it is the next step where the table has
200 or fewer. The column it is sorted by carries a bar in each row, the
row's figure against the column's largest. The tools stand in one line,
and the range strip only where rows are held back. The critical path
keeps its own bound: whole at 80, folded in its middle past that.

**A section's head is one row** (`UX-4492`): arrow, question, readers, then
`?` and `{ }` at its right edge, with no border until they are pointed at
or focused. A section with nothing to say is one line.

**What a fix saves is one figure wherever it is said** (`UX-4670`): the first
screen's. A figure of the critical path says that it is one, and a fix that
was not priced says so.

## 3p. A chapter is questions with their answers (round 368)

Measured on the same build with every chapter open: 17,327 px at 1440 and
26,701 at 390, most of it blocks of a head, a line and a fold.

**The decision is one list** (`UX-4494`). A published step stands in the row
of the fix it runs; one that runs no listed fix keeps its place as a row of
its own. A row holds the copy control of its own command, the first of them
filled, and the command itself is in the row's *Why*. The page writes a
command for a fix only in the shape of a step the payload publishes.

**A block with an answer is one row**: its question, then what this run
says, beside it at 1440 and under it at 390 (`foldAnswers`, `UX-4495`). The
figures are under the row. A block with no answer to give stands open, and
so does the one that carries its chapter's drawing (`DRAWN`). A sentence in
`SECTION_ANSWERS` is read off published fields; where one is absent there
is no sentence, a tie is said as a tie, and none is said as none.

**A drawing shows a comparison or it is not drawn** (`UX-4496`). The build's
time is one bar, split by the published buckets, longest first, with a key
that holds each figure. The plan and the choice of fixes are one tool: each
bar is the critical path with that fix and every one above it, so a box left
out dims the bars from it on. Element durations are counted over fixed
steps, from the first step that holds one to the last.

## 3q. One list of elements, and each question once (round 371)

Measured on the same build with every chapter open: 45 questions, eleven of
them answered "none", and each element twice, in a table and in a list of
cards under it.

**An element opens inside its table** (`UX-4620`). Its row is the head of its
card, and a press on the name opens the card under the row and shuts it
again; the page does not move and the browser's history gains nothing. A
card moves with its row through a sort, a page or another view, and stands
after the table while its row is not drawn. The main view draws four columns:
the element, what fixing it saves, what it took and what it rebuilds (§3s).
A column that only another view draws still answers the filter box.

**A card says what is wrong first** (`UX-4621`): its advice, gravest first,
then where its time went (§3t), its buttons, and the rest in folds.

**A question stands once** (`UX-4622`). A question that is part of another
stands under it (`PARTS`), out of the rail and found by *Jump to*. Two or
more searches of one chapter that found nothing are one line, *Checked, and
nothing found*, which says what was looked for.

**A shut chapter is one row** (`UX-4623`): its question and an answer worth
reading without opening it; the row is the press. The critical path is drawn
in the order it ran, each bar to scale from where the one before it ended,
with the short ones between two long ones as one row. From an hour up a
duration is said in hours and minutes, on the page and in a finding.

## 3r. One plan, findings in topics (round 372)

Measured on round 371's page of the same build: the fixes stood on the
first screen and again, in another order, with their boxes and bars in the
time chapter; the dependency worth twice any of them came after them; 26
findings read as one list; and a bar of the wall clock was one colour from
end to end.

**The fixes are the plan** (`UX-4624`). Where the critical path sets the
build's length, *What to fix first* is the published plan: a box, the
element, a bar and the length the path is left with, and the copy control of
the fix's command. The sentence over them says what the ticked ones leave,
from and to. A dependency worth more than any fix is asked above them, with
the command that replays the build without it. What ranked the fixes, what
each saves alone, and the plan's tables are one fold, *Why this order*.
Where the path does not set the length the ranked list leads as before, and
the plan is a fold under it, *What if I fix these?*.

**Past five, findings stand in groups** (`UX-4625`), each a row with its
gravest severity, the words of its first finding and how many it holds. The
groups were topics of their own; §3u seats them in the chapters.

**A bar of one colour is a sentence** (`UX-4626`). The chapter's
sentence says every part of the wall clock, and no bar repeats it (`UX-4658`). The figures and tables behind the path are one line under
it.

## 3s. An order that answers, a question with a box, a verdict (round 373)

Measured on round 372's page of the same build: six of the first ten rows of
*Which element should I look at?* were off the critical path, under five bands
of controls; *What if I change this?* gave a command to copy though the page
held every element's reach; and *Was the machine used well?* said
"overcommitted" four times and neither yes nor no.

**The element table stands by what a fix saves** (`UX-4627`). Where the
critical path sets the build's length, the main view draws the element, what
fixing it saves at most, what it took and what it rebuilds, the largest saving
first; an element whose fix saves nothing says *none*. A line under the rows
says how many built elements those are, with a way to see them by time.
Elsewhere no saving is claimed and the order is time. What an element's
advice is, its card says.

**A table with a box has one line of tools** in the element views: the view,
the box, the count, the pager and **⋯**, which holds Copy, the column's shape,
the number of rows and what the box reads.

**A question about one element has a box** (`UX-4628`, `renderRebuilds`). It
opens on the first fix, else on the element that rebuilds most, and answers
from published counts: how many others rebuild and what that work took here.
A name that is none or many says so. The widest element and source stand under
it, and the rest of the question is one fold.

**A chapter that asks yes or no answers it** (`UX-4629`, `WELL_USED`). The
share of the build a core stood idle with work to do is the measure: *Yes* to
a tenth, *No* from a half, *Mostly* between. The drawing stands first, then
the longest wait of a core, and the figures and stretches are one line.

## 3t. Why it is slow, beside what to do (round 374)

Measured on round 373's page of the same build: the plan named six elements
and gave no reason for any; the 5.8 hours of CPU stood as one line and a
table of 3,628 rows; and an opened element gave two sentences, six figures
and four folds before a reader could say what it had spent its time on.

**A row of the plan says why it is slow** (`UX-4630`, `whySlow`): what the
element took, the program that took most of its CPU, and the cores it kept
busy where it kept under half of what it was granted. A step about an element
of the plan is behind the plan's one line, with what ranked the fixes and what
*RUN* stands for; a step about anything else stays in sight.

**The CPU stands by program** (`UX-4631`, `drawPrograms`): six rows and the
others together, the bar against the first, the share of all CPU, and the
element that spent most of it. A program is said in plain words where
`PROGRAMS` knows it and by its name alone where it does not. The sentence
names the ones that took half, up to three. How long elements took is a row
with its answer.

**An opened element says where its time went** (`UX-4632`): what its
processes ran and waited for a core, as a sentence and one bar in two parts;
its four costliest programs; and one line that places it. Advice either
drawing states is not a line too. Every figure is in *All figures*, and what
it is tied to, its findings included, in *Connections*. What the capture did
not measure is left out, never said as nothing.

## 3u. Findings with their question, the graph, what was checked (round 375)

Measured on round 374's page of the same build: 26 findings stood in five
topics of the first chapter, away from the questions they answer; the graph's
shape was seven figures and no drawing, and gave 70 levels where the
element table gave 84; and whether to believe the report was four blocks in
three chapters.

**A finding stands in the chapter whose question it answers** (`UX-4633`,
`ANSWERS_IN`, `seatFindings`), past five of them. Each chapter has one row,
*Findings*, worst first. While the chapter is shut its row says how grave the
worst is and how many there are; a critical one is said in its own words. The
new ones since the run before are counted there. A finding the table does not
hold stands with *How much of this can I believe?*. `#findings`, in an older
link, opens the worst row.

**A graph of eight levels or more is drawn** (`UX-4634`, `drawLevels`): a bar
a level, as tall as the elements in it, the built part in the accent, a mark
under each level the critical path stands on. Past 120 levels the bars are
shared and say so. A level counts every dependency, as the element table does;
the figures that count build dependencies alone are in the fold and say it.

**One list says what was checked** (`UX-4635`, `trustChecks`): the tasks
timed, the processes read, whether the records agree, and each reason for
doubt, a mark and a sentence a row. The chapter's sentence says *High
confidence* only where every recorded task was timed and no check failed. When,
where and by what the run was captured is one line under it, and the rest is
one fold.

## 3v. The shapes every part is drawn in (round 379)

Nine rounds drew four kinds of row: a question, a finding, a fix, an element,
each with a mark, a bar and buttons of its own.

**A part is drawn in the shapes of `rows.js`** (`UX-4651`) and builds no fold,
bar or menu itself: `row` is a question with its answer beside it; `barList`
is bars, eight in sight and the rest one press away; `fixRow` is what to fix,
what it saves and its command; `views` is a choice of a few; what a row can do
besides opening is behind one menu; `alsoFound` is a part's last row, the
findings it does not draw. A shape takes words and shares and works nothing
out. A body that is a function is made when its row opens, or once the page is
idle, so the browser's search and paper meet every row. A table of ten rows or
fewer has no tools (`listTable`).

**A chapter is a card on the ground, a well stands in a card** (`UX-4652`).
Blue is only what can be pressed (§4.2); measured time is teal; a field has
one look and a button one of five (§6d). The styles travel in the modules'
gzip, and the page's ground and ink are inline, so nothing flashes white.

## 3i. The header budget (round 115)

Measured at 1440×900 on the walk capture and the synthetic export:

```text
header     128.5 px · position: sticky · pinned after scrollTo(0, 2000)     14.3% of the viewport
line 2     the run's absolute path, 149 characters, wrapping to two lines
contents   title · path · "measured by … — analysed here by …" · the reader picker
```

The picker is the one control the header holds that a reader uses
(§4 rule 7); the path is `run_instance`'s fact (`UX-285`: identity is
reference, and reference goes last), drawn first and largest on every
load. **The header is at most 72 px and sticky. It holds a wordmark
on the left - text, not a heading - the run's name as the page's one
`h1`, and its start instant in the middle beside the picker, and
nothing else.** (`UX-1047`: route (a) of §6e.1, above - the run is the
outline's `h1`, and the wordmark drops out of it.) The path lives in
`run_instance` and on the h1's `title` attribute; the version line is
the footer's.
Run navigation and the Perfetto handoff stay in the rail, as
disclosures whose resting state is closed (§3h).

`UX-828` is the item.

The `h1` of a run nobody named is `Build of` its first target
(`UX-4483`): every bundle's run directory is called `run`, and a stamp
repeats the instant beside it.

## 4g. Reader-facing strings (round 115)

§4a puts a description behind a door, §4b says a citation is a
question, §4f extends that to the sentence around it. Three rules in
three places, and no guard reads the page for any of them. Measured
on `document.body.innerText`:

```text
synthetic export   bare task ids   UX-478, UX-478, UX-345, UX-477
walk capture       UX-14 in a finding's caveat ("does not model contention (UX-14)")
span.section-key   visible on 37 of 47 sections (synthetic), 47 of 47 with every section open
duration_resolution "Tasks?" row   all.bst|FETCH|FETCH|0
underutilized_intervals From      "497003.7 h" — a monotonic base rendered as a duration
```

**The list, for the person writing a sentence the page will show:**

1. No task id. The register is `git log`'s; a reader has no `UX-`.
2. No payload key outside the JSON door — a heading is a question,
   a cell is a value, the key is the toggle's `title` and its name the
   question (`UX-1169`). An enum value
   or gate id reads through one map, `READER_LABELS` in `format.js`,
   as a sentence-case phrase; a rule's constant and source file stay
   in the JSON door (`UX-1141`). A key path is text only where a
   reader copies it — a command, a query, the JSON door, the schema
   drawing; a provenance row says the field's title and keeps the path
   on `data-path`, and a schema `description` names a field by its
   words (`UX-1159`).
3. No internal key — a task is an element and a kind, never
   `element|KIND|KIND|n`.
4. No "payload", "contract", "schema", "Part N" — those are the
   producer's words; the reader's are "this run", "this report".
5. A quantity carries its unit and an instant carries its origin —
   an offset says "+12.4 s", never a raw clock.
6. A superlative is a measurement (§1c) and a label is its effect
   (§4c).
7. No `R1`-`R5` — the author's index for a finding's reader, never the
   reader's own word for themselves.
8. A dash in a sentence is `—`, never a spaced hyphen, and a null
   reads `none`, never a dash (`UX-1166`).
9. **A finding title** is at most 100 characters and opens with its
   measured number. The because-clause, the element names and any URL
   go to the finding's detail; a cross-reference names the section by
   its heading and sets the finding's `section` (`UX-1248`: 14 titles
   measured 29 to 276 characters, seven over 150).

`UX-824` holds it with one guard over both exports; `UX-825` and
`UX-826` are the sentences it found. `UX-1034` adds item 7.

## 5b. What the header already says is not said again (round 115)

Measured on the walk capture:

```text
select[name=reader]   five options: "I own the dependency graph", …
section#readers       five rows, Reader column = the same five labels, 411 px below
```

§5a spends repetition from the volume budget; this is the case where
the repeated thing is a control's own option list. **A section whose
rows are the options of a control the header holds is drawn once, as
the control:** the option carries the question on its `title`, and the
chosen reader's lead lands where the decision is.

`UX-822` is the item.

## 3j. A visual fold also bounds interactive descendants (round 130)

At 120 synthetic findings, the finding fold shows 40 cards but leaves all
120 cards and 121 controls materialised; 80 buttons belong to hidden cards.
The visible distance is bounded while browser, tab-order and accessibility
work still follows the input population.

**A population fold bounds both visible objects and their interactive
descendants.** Objects beyond the opening bound retain a lightweight fragment
target, not live controls. Following that fragment hydrates its object; the
explicit Show all path hydrates the population once and in source order.

`UX-921` is the item; its DOM census will own this row.

## 3k. Every population has a bound, and so does the step past it

The bound rules are spread over six sections — the row cap (§3), the
nesting cap and cell text (§3a), maps (`UX-419`, in §3e's prose), the
rail (§3h), the finding fold (§3j), the picker (§3e) — and each was
written for the shape that broke that round. This section is the one
list. Measured on the 4,002-element run
(`bga gen-synthetic --seed 1 --layers 20 --width 200 --store --runs 30`,
exported, 1440x900, every chapter open, then every step control pressed):

```text
                                   at rest                  every step control pressed
DOM elements, 4,002 elements         7,072                  62,995 (8.9x)
DOM elements, macro_micro            5,863                   6,327 (both planes, 11 elements)
largest table                    40 rows (cap)              4,002 rows ("All rows", elements)
largest reveal ("+N more")       6 + 3 names                3,625 names, one 72,703-character run
largest JSON door                closed                     3,592,666 characters (elements);
                                                            21,967 on macro_micro (findings)
```

`macro_micro` is the fixture with both planes, and at eleven elements
every step stays small — the Plane 2 tables included (`binary_cost`, 71
rows). The violations below are a function of population, which is why
the census runs at the largest class.

| population | bound at rest | the step past it | named in |
|---|---|---|---|
| table rows (§1: array of objects, array of arrays) | opens whole at `UNROLL_AT` rows or fewer, a row holding a fold counted as `FOLD_ROW_WEIGHT` (`UX-2853`), bounded past it (`UX-1185`) | filter, preset, Top-N, table focus; "All rows" under `ALL_ROWS_CEILING`, the paging step past it (`UX-1028`) | `structured.js`, `tables.js` |
| nested cell | `CELL_NEST_LIMIT` levels inline | table focus (§3a) | `cells.js` |
| cell text | `CELL_TEXT_CAP` characters | the labeled fold | `cells.js` |
| long scalar array | count + folded list | not measured here | `shapes.js` |
| map (`dl`), one key per element | bounded pairs (`UX-419`) | the rest leave the document (`UX-526`) | §3e |
| chain and element lists | `PATH_HEAD` + `PATH_TAIL` | "+N more" pages `REVEAL_STEP` names at a time (`UX-1029`) | `views.js`, `cells.js`; `element.js` through `app.js`'s `bounded` (`UX-1037`); a finding's `elements` in `findings.js` (`UX-1053`) |
| a blast answer's elements, served page only | `BLAST_ROWS` rows, nearest first | "‹ Prev" and "Next ›" replace the page (`UX-2940`) | `part_elements.js` |
| findings | 40 cards, the rest as fragment targets | "Show all" hydrates once (§3j) | §3j |
| a list inside a sentence (finding text, a chapter's answer) | the top few by name, the rest as a count | the section or table the sentence cites | the analyzer's sentences |
| evidence, overview | `EVIDENCE_SHOWN`, `OVERVIEW_SHOWN` | not measured here | `sections.js`, `primitives.js`; the culprits are table rows (`UX-1188`) |
| history series | `HISTORY_POINTS_MAX` points | none: the window is the answer | `element.js` |
| side list | one button a chapter (`UX-4654`) | none: a page has at most six | §3h |
| Perfetto element picker | `PICKER_SHOWN` hits | the search box | `questions.js` |
| labeled fold, "view as JSON" | closed | a `JSON_DOOR_CHAR_CAP`-character prefix, the rest as a copy (`UX-1030`) | §1, `rawjson.js` |

**The rule.** Every population the page draws — rows, items, pairs,
points, names, and characters of text — opens at a bound held by a
named constant, and its label states what lies beyond it (§3a.1). **The
step past a bound is bounded too:** it advances by the same bound with
the position shown ("rows 26-50 of 4,002"), **in the order the view
opened on** — a pager continues the ranking, and its position travels
in the fragment (`UX-1185`). **The bound is the page size, and the
rank is the header's sort** (`UX-1197`): the Rows-shown select offers
bounds only (`Top 10 rows`, `Top 25 rows`) and keeps its choice through Next, a
sort and the link; the window and a pressed sort are said in the
table's one live region, and every pager and sort button's name ends
with its table's (`test_a_pager_continues_the_view.py`) — opens table focus, or
narrows (filter, preset, Top-N); no control draws a population whose
size grows with the run in one step. **Paging replaces the mounted
window; it never appends**: after any number of presses a table mounts
at most its bound of rows, and a reveal at most its bound of names
besides the head and tail it keeps. "All" is offered only where the
whole population is under a ceiling the table states. Text is a
population: a JSON door or a text reveal draws at most a stated number
of characters, and past it offers the whole as a copy, not as a node.

**A population is a table** (`UX-1186`, D2). A `dl` holds at most
`TABLE_OPENS_BOUNDED_ABOVE` scalar pairs about one subject; a map keyed
by a population declares `bga:keyed_by` and is a table with a linked key
column whatever its length, so its bound is the table row's above -
`tests/unit/test_a_population_key_is_declared.py`.

**Checked from the schema.** The page's census finds a violation only
after it is drawn; the schema can name every sequence before anything
is. Walking every list and data-keyed map in two `analyze/v6` payloads (an id
since superseded by `analyze/v7`)
— `macro_micro` (both planes, 11 elements) and the 4,002-element run —
and resolving each path in `schemas.schema("analyze/v6")`:

```text
containers in the two payloads                  91
  declared as an array or a map                 38
  a bga: hint but no array/map declaration      12
  no declaration at all                          41 (32 absent, 9 untyped)
growing with the run (4,002 >= 2x 11, > 20)     19
  of those, not declared                          4
```

| path (not declared) | 11 elements | 4,002 elements | drawn as |
|---|---|---|---|
| `resource_blast.rows[].blast_elements` | 0 | 3,634 | the "+N more" reveal above |
| `resource_blast.rows[].direct_elements` | 0 | 572 | the same reveal |
| `parallelism.levels[].elements` | 2 | 208 | a "+N more" reveal per level |
| `optimization_horizon[].entering` | 1 | 20 | not measured here |

The four undeclared growing sequences are the ones drawn by bespoke
code rather than §1's dispatch, and the unbounded reveal is theirs: the
row cap, focus and fold machinery key off a declaration they do not
have. So the rule is one level up from the page:

- **Every list and data-keyed map a payload publishes is declared** —
  `items` or `additionalProperties` — so the schema, not the page, is
  the inventory of sequences.
- **A declaration says whether it grows with the run**, and what with
  (elements, tasks, edges), or states `maxItems`; a growing one is
  drawn only by a §1 control whose bound is named above.
- The guard walks the schema against payloads of every size class and
  both planes, and fails on an undeclared container or a growing one
  with no bound.

**Every growing path the declaration pass left unbounded is named here
(`UX-1037`).** Read off the page: the 4,002-element store snapshot with
`macro_micro`'s Plane 2 containers grafted on, each path below filled
to 300 names in every instance, every fold open, every step pressed ten
times. *Drawn as* is where its names land; the census reads this table
and holds each path to it, both ways.

- **§1 list** — `ARRAY_INLINE_ITEMS` inline, a folded table to
  `TABLE_OPENS_BOUNDED_ABOVE`, then the reveal above: `PATH_HEAD` +
  `PATH_TAIL`, `REVEAL_STEP` per press.
- **§1 table** — a nested table, `TABLE_OPENS_BOUNDED_ABOVE` rows.
- **element list** — the element section's and the horizon's own
  names up to `TABLE_OPENS_BOUNDED_ABOVE`, past it the §1 list or table
  (`app.js`'s `bounded`). Before it: 300 names in one paragraph, 1,500
  links in `horizon`.
- **JSON door** — its section draws no column for it; only the door,
  `JSON_DOOR_CHAR_CAP` characters.
- **not drawn** — `element_join` has no section and no door, and the
  element section draws neither list: bounded by construction.

| path | drawn as | bound |
|---|---|---|
| `bottleneck.longest_serial_chain` | reveal | §1 list |
| `bottleneck.serial_chains[].members` | reveal | §1 list, per row |
| `cache.target_closure.targets` | reveal | §1 list |
| `capacity_recommendation.pinned_elements` | reveal | §1 list |
| `confidence.critical_path_cached` | reveal | §1 list |
| `deferrability.recommended_deferrals` | reveal | §1 list |
| `duration_resolution.elements` | reveal | §1 list |
| `duration_resolution.tasks` | reveal | §1 list |
| `element_join_coverage.plane1_only_with_impact` | reveal | §1 list |
| `element_join_coverage.undeclared_plane2_elements` | reveal | §1 list |
| `parallelism.levels[].elements` | reveal | §1 list, per row |
| `plane2_coverage.static_census.elements_at_risk` | reveal | §1 list |
| `plane2_coverage.static_census.static_executables` | reveal | §1 list |
| `resource_blast.rows[].blast_elements` | reveal | §1 list, per row |
| `resource_blast.rows[].direct_elements` | reveal | §1 list, per row |
| `resource_blast.rows[].staged_at` | reveal | §1 list, per row |
| `timestamp_agreement.shorter_than_bst` | reveal | §1 list |
| `serialization_point_risks[].pinned_elements` | table | §1 table, per row |
| `element_join[].native_findings` | reveal | element list |
| `element_join[].unused_dependencies` | reveal | element list |
| `optimization_horizon[].entering` | reveal | element list, per step |
| `element_join[].recommendations` | table | element list |
| `findings[].evidence.steps[].entering` | JSON door | the menu of the row its finding stands in |
| `restructuring[].elements` | JSON door | `restructuring`'s door |
| `element_join[].aggregating_dependencies` | not drawn | by construction |
| `element_join[].worst_redundancy.elements` | not drawn | by construction |

**Prose is held to the same rule.** A sentence that enumerates names
the first few and counts the rest ("and 3,997 more"), so its length does
not grow with the run. Measured with every fold opened and "Show all"
pressed: the longest finding card is 581 characters at 4,002 elements
and 1,105 on `macro_micro`, and the longest text block of any kind 267
and 217. The large run's sentences are shorter, not longer.

The three violations above were filed as `UX-1028`, `UX-1029` and
`UX-1030`, and closed against the census below: "All rows" on a table
past its ceiling, a reveal that drew every name, and a JSON door that
drew a whole section. The guard is a census at the largest size class
(§3f) that presses every step control, not only one that reads the
page at rest — at rest, all three passed regardless. It holds what is
mounted to ceilings written in the guard itself, never to the
constants it audits, so raising `TABLE_OPENS_BOUNDED_ABOVE` reds it,
and it presses each paging step repeatedly, not once. The census is
`UX-1032`, and declaring every sequence in the schema `UX-1031`.

## 3l. Pointer travel is a budget

§3b counts clicks and §3c screens of scroll; neither sees how far the
pointer moves between the controls a reader uses together. Measured on
`main` at `814a2db8` on three pages carrying **both planes**:
`macro_micro` (11 elements, committed) and two made by
`bga gen-synthetic --store --seed 1` with `bga capture report --json`
writing `plane2.json` beside the run (74 and 1,202 elements), exported
and booted at 1440x900. Every hop runs from one control's centre to the
next; Fitts' index is `log2(D/W + 1)` per hop, `W` the target's smaller
side; wheel is the scroll a hop needed:

```text
journey                                    11 elements        74             1,202
verdict -> first next step's Copy          466 px  4.4 b      534 px  4.5 b  522 px  4.5 b
rail row -> section -> ? -> JSON -> fold   1,041-2,712 px     1,117-3,002    1,117-3,284
                                           13.5-19.8 b        13.9-17.5 b    13.3-17.7 b
open every chapter from the document       684 px  12.8 b     829 px  16.1 b 829 px  16.1 b
  wheel, 1440x900 / 390x844                8,067 / 49,946     8,538 / 50,467 9,521 / 61,039

control x-centre, every chapter open       n    min    max  stdev (the same on all three)
section fold  button.collapse          67-80    337    354    2 px
section door  button.describe             33    341    356    3 px
JSON toggle   button.json-toggle       47-48    414  1,151  126-136 px
chapter fold  button.chapter-open        6-7    556    859  after the title text
```

A section's fold and door sit at its left edge; its JSON toggle trails
the heading text, so the same section's three controls span up to 640 px
and the toggle is somewhere else in every section. Opening chapters
from the document pushes each next control below everything the last
one opened: 50-61 thousand pixels of wheel at 390x844.

**Binding** (`UX-1042`). A control class sits at one place relative to the block
it acts on — its offset within that block varies by at most one
target (24 px) across the page, at each viewport — and the controls one
block offers sit together. Travel
is stated per journey in Fitts bits and wheel pixels, in both size
classes (§6e.10) and on a page with both planes, with the journeys above
as the census; a change that moves a control reports the journeys it
lengthened. Held on `macro_micro` and the two-plane 1,202-element page
at 1440x900 and 390x844: fold, door, JSON toggle and chapter fold at one
place; four journeys at their measured Fitts bits plus 0.5 and wheel
plus 10%, walked with every section drawn - a `content-visibility`
placeholder is 600 px, not the page (`UX-1160`). `button.copy-rows` and `select.top-n` join them at `UX-1055`
(DOM order in `structured.js`, no CSS `order`: dx 0px against
`.table-tools` on every table measured); `UX-1043` and `UX-1044` are
the two placements before it.

## 7. Enforcement

What keeps this true after the commit that lands it: the booted
real page contains **zero raw-JSON text nodes** outside the labeled
fold and the per-section JSON toggle (guard walks the DOM);
`JSON.stringify` in viewer modules is allowlisted to `data-raw`,
the copy path, and the fold; no hex literal outside `style.css`
(grep guard); status-tone class without a shape/marker/label
sibling reddens (booted check); sparkline/strip geometry asserts
against `data-raw` (the UX-196 discipline); and the conformance
checklist — shape in the table? sentence written? budget kept? —
joins the fixing guide for any task that touches the page.

**The ledger below is derived** (`UX-582`).
`tests/unit/test_the_styleguide_names_its_guards.py` reads every
`§N` mention in the files `git ls-files -- 'tests/unit/*.py'` names and
holds this table to them **both ways**: a row naming a guard that does
not cite that section reddens, and a guard citing a section this table
omits reddens. A section with no guard is a row with an empty guard
cell and a reason — which is the state round 55's five were in when
they were written, made visible instead of narrated in a paragraph
that then aged. Before it, §7 said seven sections had no guard and
four of them had one.

**The ids a scan cannot attribute.** `§1`–`§7`, `§4a` and `§6a` are
also headings in [`fixing-guide.md`](../contributing/fixing-guide.md),
and a bare `§5` belongs to whichever document its sentence is about.
Those rows say `named` — held to existing and citing, not to being
the whole set, and a row saying it for an id the scan *can* attribute
is red. The exclusion is read off the fixing guide's own
headings, so a renumber there moves it.

**The population is the page's guards.** Every test that boots a
browser cites the rule it holds as `Styleguide §N`, or is named in the
shrink-only `UNCITED` set in the guard above. A guard that reads no page
(an analyzer, capture, CLI or docs guard, such as
`test_a_sandbox_writes_a_path_once.py`) is not this table's population.

| § | guard | note |
|---|---|---|
| §1 | `test_the_mapping_is_law.py` | named |
| §1a | `test_a_command_renders_as_a_command.py`, `test_a_counted_figure_is_derived.py`, `test_a_new_control_class_lands_declared.py`, `test_the_contract_names_its_vocabulary.py`, `test_the_vocabulary_has_the_shape.py` | |
| §1b | `test_the_page_names_who_held_a_job_slot.py`, `test_the_host_series_names_what_slowed_it.py`, `test_the_merge_carries_every_field.py`, `test_a_finding_says_whether_it_is_new_since_the_baseline.py`, `test_a_traced_elements_binaries_reach_the_page.py`, `test_a_low_cores_busy_chain_element_is_recommended.py`, `test_analyze_finds_the_report_beside_a_capture.py`, `test_physical_cores_are_context_beside_the_logical_denominator.py`, `test_a_build_tool_source_reach_is_expected.py`, `test_every_figure_is_in_one_list.py` |  |
| §1c | `test_the_first_finding_is_an_action.py`, `test_findings_are_listed_by_severity.py`, `test_the_binary_question_has_a_binary_total.py`, `test_the_page_checks_its_verdicts_agree.py`, `test_the_hero_leads_with_the_largest_saving.py` |  |
| §1d | `test_a_next_step_names_the_run_by_its_snapshot.py`, `test_every_finding_publishes_its_step.py`, `test_a_controls_words_fit_and_stand_apart.py` | `UX-429`'s `test_a_command_renders_as_a_command.py` also holds it and cites §1 and §1a, not §1d |
| §1e | `test_a_new_control_class_lands_declared.py`, `test_a_runbook_is_not_a_table.py`, `test_the_decision_is_said_once.py` | |
| §2 | `test_the_shape_before_the_rows.py`, `test_the_shape_channel_is_built.py` | named |
| §2a | `test_a_drawing_is_graded.py`, `test_a_new_control_class_lands_declared.py`, `test_emphasis_is_a_budget.py`, `test_the_page_conforms_to_its_sections.py`, `test_the_report_you_can_attach.py`, `test_the_views_that_draw.py`, `test_the_vocabulary_has_the_shape.py`, `test_a_segment_label_never_overprints_its_neighbour.py` | |
| §2b | `test_a_drawing_is_graded.py`, `test_apparatus_in_its_place.py`, `test_a_new_control_class_lands_declared.py`, `test_the_page_conforms_to_its_sections.py`, `test_the_report_is_read_not_decoded.py`, `test_the_report_you_can_attach.py`, `test_a_printed_filtered_table_states_its_filter.py`, `test_print_fits_the_sheet_and_prints_no_dead_apparatus.py`, `test_print_opens_every_fold_and_drops_its_controls.py` | |
| §2c | | `UX-350`'s `test_the_shape_channel_is_built.py` built the channel and cites §2 |
| §2d | `test_the_vocabulary_has_the_shape.py`, `test_the_builder_sweep_is_drawn.py`, `test_the_build_is_drawn_over_time.py`, `test_the_first_screen_fits_any_build.py`, `test_the_builders_are_read_off_the_sweep.py` | |
| §2e | `test_a_ranked_card_shows_the_map_rows.py` | `UX-1267`: the map rows ride the ranked card, in a closed fold |
| §2f | `test_a_distribution_twin_draws_every_mark.py` | |
| §3 | `test_the_tools_scale_with_the_table.py`, `test_one_click_from_investigation.py` | named |
| §3a | `test_a_level_names_who_is_in_it.py`, `test_a_value_shows_what_it_is.py`, `test_the_chain_folds_and_clicks_are_counted.py`, `test_the_fold_says_how_deep_it_goes.py`, `test_the_max_jobs_advice_is_one_level.py`, `test_the_merge_carries_every_field.py`, `test_the_page_conforms_to_its_sections.py`, `test_the_provenance_names_its_rule.py`, `test_the_report_you_can_attach.py`, `test_the_serial_chains_are_ranked.py`, `test_the_store_section_takes_a_window.py`, `test_why_bga_believes_what_it_believes.py`, `test_a_saving_is_priced_per_day.py`, `test_an_agent_sizing_card_reads_its_sources.py` |  |
| §3b | `test_the_chain_folds_and_clicks_are_counted.py`, `test_the_page_conforms_to_its_sections.py`, `test_the_rail_is_a_source_list.py` | |
| §3c | `test_a_new_control_class_lands_declared.py`, `test_the_chain_folds_and_clicks_are_counted.py`, `test_the_merge_carries_every_field.py`, `test_a_jump_to_a_binary_lands_on_it.py`, `test_back_after_a_card_link_restores_the_card_offset.py` | `UX-665`'s registry names the § each control class belongs to, so the census cites this one for the rail's; §3e's volume budget is still the measured half |
| §3d | `test_a_card_s_more_reaches_every_dependency_both_ways.py`, `test_a_key_column_matches_exactly.py`, `test_a_new_control_class_lands_declared.py`, `test_the_max_jobs_advice_is_one_level.py`, `test_the_merge_carries_every_field.py`, `test_a_downstream_clause_follows_the_closure.py`, `test_an_element_view_answers_whole.py`, `test_op_and_duration_meet_on_durations.py`, `test_the_tools_scale_with_the_table.py` | `UX-349`'s, the last, also cites §3 |
| §3e | `test_the_chain_folds_and_clicks_are_counted.py`, `test_the_page_has_a_volume_budget.py`, `test_the_export_ships_no_indentation.py` |  |
| §3f | `test_the_handoff_box_is_measured_served.py`, `test_the_page_has_a_volume_budget.py`, `test_a_press_at_390_opens_no_keyboard.py`, `test_the_narrow_page_keeps_its_place.py` | `UX-1050`: the 4,100 class with both planes |
| §3g | `test_the_ceilings_reach_a_reader.py`, `test_a_page_half_is_read_once.py`, `test_the_ceilings_table_states_each_bound.py` |  |
| §3h | `test_the_rail_is_a_source_list.py`, `test_jump_finds_what_the_rail_lists.py`, `test_the_narrow_rail_jump_box_keeps_the_place_read.py`, `test_the_rail_mark_follows_the_reading_line.py`, `test_the_rail_mark_is_drawn_where_it_is_seen.py`, `test_a_finding_is_a_row.py`, `test_an_element_card_is_a_row.py`, `test_the_header_holds_the_page_s_tools.py` | |
| §3i | `test_the_header_keeps_its_budget.py`, `test_the_layout_yields_to_what_it_holds.py`, `test_the_header_holds_the_page_s_tools.py` | |
| §3j | `test_a_fold_bounds_its_interactive_descendants.py` | `UX-921` |
| §3k | `test_a_findings_element_list_is_bounded.py`, `test_every_step_past_a_bound_is_bounded.py`, `test_a_pager_continues_the_view.py`, `test_a_population_key_is_declared.py`, `test_a_fold_label_reads_as_its_cell.py`, `test_a_blast_answer_opens_one_page_of_elements.py`, `test_a_new_control_class_lands_declared.py` | `UX-1032`'s census, at the 4,002-element run; `UX-1028`/`UX-1029`/`UX-1030` closed the three violations it found |
| §3m | `test_a_finding_is_a_row.py` | `UX-4484` |
| §3n | `test_an_element_card_is_a_row.py` | `UX-4486`, `UX-4488` |
| §3o | `test_a_page_says_each_thing_once.py`, `test_a_new_control_class_lands_declared.py`, `test_a_fix_saves_one_figure_on_the_page.py` | `UX-4490`, `UX-4491`, `UX-4492`, `UX-4670` |
| §3p | `test_a_chapter_is_questions_and_answers.py` | `UX-4494`, `UX-4495`, `UX-4496` |
| §3q | `test_an_element_opens_inside_its_table.py` | `UX-4620`, `UX-4621`, `UX-4622`, `UX-4623` |
| §3r | `test_the_page_opens_on_one_plan.py` | `UX-4624`, `UX-4625`, `UX-4626` |
| §3s | `test_the_page_answers_what_to_fix_and_change.py` | `UX-4627`, `UX-4628`, `UX-4629` |
| §3t | `test_a_fix_says_why_it_is_slow.py` | `UX-4630`, `UX-4631`, `UX-4632` |
| §3u | `test_findings_stand_with_their_question.py`, `test_every_finding_has_a_seat.py` | `UX-4633`, `UX-4634`, `UX-4635` |
| §3v | `test_every_row_is_one_kind.py`, `test_the_year_loads_after_the_page.py`, `test_an_opened_element_says_what_became_of_it.py`, `test_every_list_of_elements_is_one_table.py`, `test_a_recipe_has_a_page_of_its_own.py` | `UX-4651` |
| §3l | `test_a_chapter_fold_has_one_place_and_one_label.py`, `test_a_sections_controls_sit_together.py`, `test_pointer_travel_is_a_budget.py`, `test_the_rail_tools_and_the_pager_read_as_one_set.py` | `UX-1042`: placement per class and travel per journey; `UX-1055` places copy-rows and top-n, and closes the placement-census gap |
| §4 | `test_emphasis_is_a_budget.py`, `test_the_palette_is_validated.py`, `test_a_drawing_is_graded.py`, `test_apparatus_in_its_place.py`, `test_the_browser_is_the_library.py` | named |
| §4a | | named; `UX-346`'s `test_a_sentence_lives_on_its_door.py` holds it and cites no section |
| §4b | `test_a_runbook_is_not_a_table.py`, `test_the_page_says_it_in_the_readers_words.py` | `UX-351`'s `test_the_label_is_for_the_reader.py` holds it and cites no section; `UX-669`'s clause holds the half that says a citation is a question, never a key |
| §4c | `test_a_new_control_class_lands_declared.py`, `test_a_command_renders_as_a_command.py`, `test_a_control_acts_on_what_it_names.py`, `test_copy_takes_the_matched_population.py`, `test_a_sort_button_names_its_next_press.py`, `test_all_rows_after_top_10_keeps_the_chain_order.py`, `test_an_accessible_name_says_what_it_acts_on.py`, `test_back_after_collapse_all_reopens_what_it_folded.py`, `test_copy_follows_the_order_on_screen.py`, `test_filter_and_back_state_is_kept_and_told.py`, `test_focus_is_one_step_back.py`, `test_escape_folds_the_narrow_sections_list.py`, `test_forward_returns_to_the_offset_it_left.py`, `test_a_page_hands_over_what_it_holds.py` | |
| §4d | `test_a_new_control_class_lands_declared.py`, `test_a_page_names_the_run_where_its_reader_is.py`, `test_a_trial_asks_the_build_on_screen.py`, `test_an_edge_what_if_prunes_the_closure_it_alone_pulled.py` | `UX-665`'s registry names the § each class belongs to, which is how this one first acquired a guard; `UX-368` and `UX-369` are still the filed items |
| §4e | `test_the_ceilings_reach_a_reader.py`, `test_the_served_handoff_counts_its_edges.py` | |
| §4f | `test_the_type_scale_is_four_steps.py`, `test_the_build_is_drawn_over_time.py` | |
| §4g | `test_the_json_toggle_carries_the_key.py`, `test_a_reader_never_sees_the_register.py`, `test_a_reader_sees_labels_not_keys.py`, `test_the_provenance_names_its_rule.py`, `test_a_key_path_stays_where_it_is_copied.py`, `test_a_finding_title_leads_with_its_number.py`, `test_a_quantity_is_formatted_where_it_is_shown.py`, `test_a_value_is_what_it_names.py`, `test_reader_text_has_no_backtick_or_ascii_arrow.py`, `test_the_ready_queue_asks_what_it_counts.py`, `test_the_page_says_it_in_the_readers_words.py` | item 2; items 1-4 in the second file (`UX-824`); item 2 as values, gate ids and the rule's constant in the third and fourth (`UX-1141`); item 2 as key paths in the fifth (`UX-1159`); item 5 is `UX-823`'s, item 6 is §1c/§4c's; item 9 in the sixth (`UX-1248`) |
| §5 | | named; `test_the_palette_is_validated.py`, named in §5's own prose, cites §4.3 and §4.5 only |
| §5a | `test_the_decision_is_said_once.py`, `test_each_sentence_is_drawn_once.py`, `test_findings_say_each_thing_once.py`, `test_repeats_are_not_drawn_twice.py`, `test_the_page_ids_are_unique.py` | `test_the_page_has_a_volume_budget.py`'s `REPEATED_SHARE_MAX` holds it by blocks, the measurement below asks for |
| §5b | `test_the_readers_are_drawn_once.py`, `test_the_page_has_a_reader.py` |  |
| §6 | `test_the_capacity_section_opens_with_its_answer.py`, `test_the_compare_chapter_leads_with_the_delta.py`, `test_the_plane_2_sections_lead_with_their_answer.py` | named; `test_the_numbers_have_a_sentence.py` and `test_the_shape_before_the_rows.py` hold the sentence and the `n`; neither cites §6 |
| §6a | `test_every_control_has_a_resting_appearance.py` | named; §6a's refusal, not a fifth copy of four rules |
| §6b | `test_one_factory_builds_every_table.py`, `test_the_handoff_rides_the_rail.py` | |
| §6c | `test_the_browser_is_the_library.py`, `test_the_report_you_can_attach.py`, `test_find_in_page_reaches_folded_chapters.py` | |
| §6d | `test_every_control_has_a_resting_appearance.py`, `test_a_sortable_header_is_a_button.py` | |
| §6e | `test_a_reader_never_sees_the_register.py`, `test_a_sortable_header_is_a_button.py`, `test_one_concept_has_one_label.py`, `test_an_absence_is_one_sentence.py`, `test_one_disclosure_glyph_pair.py`, `test_one_door_per_block.py`, `test_the_chain_folds_and_clicks_are_counted.py`, `test_the_heading_outline_has_three_levels.py`, `test_spacing_comes_from_a_scale.py`, `test_controls_meet_the_target_size.py`, `test_every_control_has_a_resting_appearance.py`, `test_a_new_control_class_lands_declared.py`, `test_a_keyboard_journey_reaches_every_chapter.py`, `test_every_drawing_has_a_name_and_a_data_route.py`, `test_find_in_page_reaches_folded_chapters.py`, `test_the_page_has_a_volume_budget.py`, `test_a_chapter_fold_has_one_place_and_one_label.py`, `test_the_compact_class_stacks_pairs.py`, `test_a_heading_is_its_question_alone.py`, `test_a_column_is_named_for_its_field.py`, `test_a_mark_says_its_value.py`, `test_an_all_clear_run_is_one_sentence.py`, `test_a_boolean_is_a_verdict.py`, `test_a_card_label_is_its_column_title.py`, `test_a_shared_title_is_the_reader_s_word.py`, `test_a_status_is_announced.py`, `test_a_wait_quantity_has_one_name.py`, `test_every_control_and_drawing_names_what_it_shows.py`, `test_one_name_one_population.py`, `test_print_and_find_reach_the_content.py`, `test_the_compact_page_fits_its_width.py`, `test_the_palette_arrows_start_at_the_ends.py` | binding since round 142; each rule's guard is the one its row (`UX-1015`-`UX-1027`) closed with |
| §7 | `test_emphasis_is_a_budget.py`, `test_the_styleguide_names_its_guards.py` | named |

What the rows with no guard were written from, rounds 58 and 69, kept
because a section written from a measurement is only re-arguable with it:

```text
§1c   "Biggest" on 2.72s against a sibling worth 23.1s          UX-365
§1d   `bga, blast, layer08/…` in the `Run` column, against
      `argv.join(" ")` at two other sites                       UX-429
§3f   70,577 px / 33,835 words at 1,202 elements,
      budget 34,000 / 12,000                                    UX-367
§4d   `core.bst` filled into three queries on every page        UX-369
§5a   21.6% of block characters repeated;
      sentence-splitting says 0%                                UX-371
```

Two of them carry a trap worth keeping until they get a guard.

**§5a's measurement contradicts the obvious one.** Counting duplicate
*sentences* over `textContent` finds nothing on the same page where
counting duplicate *blocks* finds a fifth. A guard for §5a that
measures the easy way will pass forever.

**§3g's trap runs the other way** — 795,371 B against a 4 MiB bound,
on 15,650 tracks nothing bounds. The easy guard reads `TRACE_BUDGET_B`
and checks the trace against it, which is the instrument under
suspicion grading itself. A guard for §3g must count tracks in an
emitted trace and must redden on a mutation that raises the track
count while leaving the bytes alone.

§6a is the argument the other borrowings are drawn from, so its row
names the guard that holds its *refusal* rather than one restating
their clauses — a section that did that would be a fifth copy of four
numbers.
