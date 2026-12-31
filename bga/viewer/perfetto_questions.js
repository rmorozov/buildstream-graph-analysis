// `UX-4650`: the questions of the Perfetto page, drawn; `questions.js` holds them as data.
import { identify, labelFor, uniqueId } from "./controls.js";
import { tally, title } from "./format.js";
import { CATEGORIES, ELEMENT_TOKEN, QUESTIONS, WORKED_EXAMPLE, byId, copyButton, inCategory, renderedSql, requirementLine, takesElement } from "./questions.js";

/**
 * `UX-431`: what the dependency graph's edges became, in the section
 * that sends the reader to look for them.
 *
 * The arrows are the answer to "why did this start when it did", and on
 * a mostly-cached build there are none: measured on two real captures of
 * `examples/06`, 34 edges produced 0 flows on the cached build and 10 on
 * the full rebuild. Neither number reached this page, so the reader met
 * an empty timeline and no reason - and the render result's own counter
 * said nothing had been dropped, because it watched one of the two doors.
 *
 * Rendered whenever the run has edges at all, including the run that drew
 * every one of them: a sentence that appears only on loss teaches the
 * reader that its absence means nothing was lost.
 */
function flowAccounting(make, options) {
  const losses = options.flowLosses;
  const edges = Number(losses?.edges) || 0;
  if (!options.hasTimeline || !edges) return null;
  const drawn = Number(losses.drawn) || 0;
  const parts = [`${tally(drawn)} of ${tally(edges)} dependency edges are drawn as `
                 + `arrows in this trace.`];
  for (const [reason, sentence] of Object.entries(LOSS_SENTENCES)) {
    const count = Number(losses[reason]) || 0;
    if (count) parts.push(`${tally(count)} are not: ${sentence}.`);
  }
  const node = make("p", { class: "muted",
                           "data-flow-accounting": String(edges - drawn) });
  node.textContent = parts.join(" ");
  return node;
}

/**
 * One sentence per reason an edge produced no arrow. The keys are
 * `FLOW_LOSS_REASONS` in `tools/bga_timeline.py`, which is what writes
 * them; a key that arrives without a sentence here is simply not named,
 * rather than printed as a bare identifier at the reader.
 */
const LOSS_SENTENCES = {
  no_task: "one end of the edge built nothing in this run, because it "
    + "was cached or built earlier, so there is no span to draw from",
  out_of_order: "the two spans do not begin in the dependency's order, "
    + "so an arrow would point the wrong way",
};

export function renderQuestions(make, options = {}) {
  const section = make("section", { "data-section": "perfetto-questions",
                                    id: "perfetto-questions" });
  section.append(make("h2", {}, "Questions worth asking in Perfetto"));
  // `UX-650`: **unmapped, deliberately.** The library's own titles span
  // every role - per-element time (R1), what one element executed (R2),
  // what ran at each level of the graph (R3), whether the run finished
  // (R4), the peak-memory process (R5). A section that is eighteen
  // readers' questions has no reader, which is why `UX-643` left
  // `findings` alone for the same shape.
  const intro = make("p", { class: "muted" });
  // `UX-364`: what this run's trace actually carries, from
  // `run.trace_planes`, which is the renderer's own answer. This
  // sentence used to open "Both planes of this run land in one trace"
  // unconditionally - on a Plane 1 capture that is a promise of process
  // lanes the reader will not find, three sections from `UX-362`'s
  // absence sentence saying the plane was never captured.
  const planes = options.tracePlanes || [];
  intro.setAttribute("data-planes", planes.join("+") || "none");
  // Three shapes, not two. The first draft branched on the planes and
  // kept the old "lands in this run's trace" opener for the other
  // side - which then told the two fixtures with **no** trace that
  // their element spans were in one. Trading one false claim for
  // another is what a measurement catches and a reading does not.
  // `UX-545`: two absences, and the page said the wrong one. `export()`
  // writes `timeline_recipe` only for a timeline it rendered and
  // refused, so that key is what tells a ceiling apart from a snapshot
  // that never had a build log - and only the second is a reason to
  // capture again.
  const refused = options.hasTimeline ? null : options.timelineRecipe;
  if (refused) {
    intro.setAttribute("data-omitted", "refused");
    intro.textContent =
      `This file has the build log and refused the timeline: `
      + `${options.timelineOmitted}. Capturing again refuses the same `
      + `way; run \`${refused.command}\` instead. ${refused.note} The `
      + `queries below are what to ask it there.`;
  } else if (!options.hasTimeline) {
    intro.textContent =
      "This snapshot carries no build log, so there is no timeline to "
      + "open here — a capture made with `bga capture` records one, and "
      + "`bga timeline` writes the trace. The queries below are what to "
      + "ask it once there is one.";
  } else {
    // One copy of the how-to-open half, so the two trace shapes differ
    // only where they actually differ - and so the button's name stays
    // a contiguous string that `UX-326`'s guard can read out of the
    // source and match against the control `index.html` draws.
    const openIt =
      " Open it with \u201cOpen timeline in Perfetto\u201d at the top of "
      + "this page, then Query (SQL), and paste one of these.";
    intro.textContent = (planes.includes("2")
      ? "Both planes of this run land in one trace: Plane 1's element "
        + "spans and Plane 2's process lanes, on one clock, joined by "
        + "the element uid this report prints."
      : "Plane 1's element spans land in this run's trace — one span "
        + "per task, on the build's own clock. Plane 2 is not in it, so "
        + "the queries below that read process lanes return nothing "
        + "here and the ones scoped to Plane 1 answer.") + openIt;
    // `UX-530`: and *why* it is not in it. The export degrades before
    // it refuses, and a narrowed page that does not say so reads as a
    // Plane 1 capture - which is a fact about the build, not about
    // this file's ceilings.
    if (options.timelineDegraded) {
      intro.setAttribute("data-degraded", "true");
      intro.textContent = `${options.timelineDegraded} ${intro.textContent}`;
    }
  }
  section.append(make("p", { class: "section-answer", "data-role": "section-answer" }, options.hasTimeline
    ? "Queries to copy into this run's timeline." : "Queries to copy. This snapshot has no timeline to open."));
  section.append(intro);
  const accounting = flowAccounting(make, options);
  if (accounting) section.append(accounting);
  // `UX-369`: the element these queries ask about, and the control
  // that swaps it. Before the worked example, because the example is
  // one of the queries the choice applies to.
  const chosen = elementPicker(section, make, options);
  const worked = byId(WORKED_EXAMPLE);
  if (worked) section.append(workedExample(worked, make, chosen, options.tracePlanes));
  const said = new Set();
  for (const category of CATEGORIES) {
    // UX-1147: the worked question is already open above; a fold repeating it is a second heading.
    const entries = inCategory(category).filter((q) => !worked || q.id !== worked.id);
    if (!entries.length) continue;
    // UX-209 item 4: one `<details>` per category, collapsed - with the
    // full SQL still in the DOM, because Ctrl-F must keep finding it
    // and the export must keep carrying it.
    const fold = make("details", { class: "question-group",
                                   "data-category": category,
                                   // UX-211: nameable, so "the query I
                                   // had open" travels in the link.
                                   "data-fold": `questions-${category}` });
    const label = make("summary", { class: "category" });
    label.textContent = `${title(category)} (${entries.length})`;
    fold.append(label);
    section.append(fold);
    for (const question of entries) {
      const heading = make("h4", {});
      heading.setAttribute("data-query-id", question.id);
      heading.textContent = question.title;
      const why = make("p", { class: "muted" });
      why.textContent = question.why;
      const needs = requirementLine(question, make, said, options.tracePlanes);
      fold.append(heading, why, ...(needs ? [needs] : []),
                  ...sqlBlock(question, make, chosen));
    }
  }
  return section;
}

//: `UX-527`: how many of the population the control draws at once.
//: The jump box's own limit (`nav.js`'s `matches`), because this is the
//: same act - type part of a uid, get the few that match.
const PICKER_SHOWN = 8;

/**
 * `UX-369`: which element the three element-scoped queries ask about.
 *
 * The smallest honest query builder: one substitution, over the
 * population the page already holds. `options.elements` is this run's
 * element uids and `options.element` the default - `app.js` reads both
 * from the payload, so `sql.html`, which has no run behind it, gets no
 * control and renders the token instead.
 *
 * `UX-527`: a search box, not a menu. This was the only `<select>` on
 * the page whose options were the project - 4,002 of them on a
 * 4,002-element run, 4,119 of that page's 8,953 DOM elements - and a
 * 4,002-entry dropdown is not a control anyone can use. The population
 * it reaches is unchanged; what it *draws* is the eight that match.
 *
 * Returns the element chosen at render time, so the initial SQL and
 * the re-render agree on where they started.
 */
function elementPicker(section, make, options) {
  const asks = QUESTIONS.filter(takesElement).length;
  const population = (options.elements ?? []).filter(Boolean);
  const chosen = population.includes(options.element)
    ? options.element : (population[0] ?? null);
  if (!asks) return chosen;

  const lead = `${asks} of the queries below ask about one element. `;
  const box = make("div", { class: "query-element",
                            "data-control": "query-element" });
  const note = make("p", { class: "muted" });
  if (!population.length) {
    // No run behind this page. Saying so is the point: the token is
    // visible in the SQL below, and this says what to put there
    // rather than leaving a reader to infer it from zero rows.
    note.textContent = `${lead}Replace ${ELEMENT_TOKEN} with an element `
                     + "uid from your own report.";
    box.append(note);
    section.append(box);
    return null;
  }
  // `labelFor`, not `make("label", { for: ... })`: `format.js`'s `el`
  // assigns any name without a hyphen as a **property**, and a label's
  // reflecting property is `htmlFor` - so `for` lands nowhere and
  // Chromium reports `FormLabelHasNeitherForNorNestedInput`. Measured
  // by `test_the_console_stays_clean.py` on the golden export, which
  // is `UX-317`'s defect one property over. This is also the seam that
  // uniquifies the id, so two runs of the picker in one document
  // cannot collide.
  const label = make("label", {}, "Ask about element");
  const list = make("datalist", {});
  const listId = identify(list, "query-element-list");
  const search = make("input", {
    type: "text", class: "table-filter",
    autocomplete: "off", "data-role": "query-element",
    "data-population": String(population.length),
    "aria-label": "Ask about element",
    placeholder: "type part of an element uid" });
  // `setAttribute`, for `labelFor`'s reason one property over: `el`
  // assigns any unhyphenated name as a property and `input.list` is
  // read-only, so `{ list: id }` throws inside the module and takes the
  // section with it. Measured - the `<code>` blocks stopped rendering.
  search.setAttribute("list", listId);
  search.value = chosen ?? "";
  search.setAttribute("value", chosen ?? "");
  labelFor(label, search, "query-element");
  // `UX-1176`: the note is mounted from the start, so what it says after a keystroke is announced.
  const noteId = uniqueId("query-element-note");
  note.setAttribute("id", noteId);
  note.setAttribute("role", "status");
  search.setAttribute("aria-describedby", noteId);
  // The matched few, redrawn on every keystroke. `includes`, not a
  // prefix: an element is `layer07/mod123.bst` and the part a reader
  // remembers is rarely the layer.
  const fill = (typed) => {
    const needle = String(typed ?? "").trim().toLowerCase();
    for (const node of [...(list.children ?? [])]) node.remove?.();
    const hits = needle
      ? population.filter((uid) => uid.toLowerCase().includes(needle))
      : population;
    for (const uid of hits.slice(0, PICKER_SHOWN)) {
      list.append(make("option", { value: uid }, uid));
    }
    return hits.length;
  };
  fill("");
  note.textContent = `${lead}Type any part of a uid to search this run's `
                   + `${tally(population.length)} elements; the box offers the `
                   + `first ${PICKER_SHOWN} that match. The default is the `
                   + "one the report's first action names.";
  box.append(label, search, list, note);
  section.append(box);
  const told = note.textContent;
  let current = chosen;
  const applyTyped = () => {
    const hits = fill(search.value);
    // Only a uid this run has reaches the query: a half-typed name is a
    // reader still typing, not a request to substitute nothing.
    if (population.includes(search.value)) applyElement(section, current = search.value);
    // `UX-1170`: a box that matches nothing says so, and what the queries still ask about.
    // `UX-1177`: a partial uid several elements share says how many it matched.
    const typed = search.value.trim();
    const says = hits > 1 && typed && !population.includes(search.value)
      ? `${hits.toLocaleString("en-US")} elements match "${typed}"; the box offers the first `
        + `${Math.min(hits, PICKER_SHOWN)}, and the queries still ask about ${current}.`
      : hits ? told
      : `Nothing in this run's ${population.length} elements matches "${search.value.trim()}"; `
        + `the queries still ask about ${current}.`;
    if (note.textContent !== says) note.textContent = says;
  };
  search.addEventListener?.("input", applyTyped);
  search.addEventListener?.("change", applyTyped);
  return chosen;
}

/**
 * `[<pre><code>, <button>]` for one query, aimed at `element`.
 *
 * UX-208 item 3: every rendered SQL block copies, with an
 * acknowledgment - a query you have to select by hand is a query most
 * readers retype wrongly. `UX-369` added the tag both nodes carry:
 * the display and the payload are two places the same query is
 * written, and a picker that moves one is a picker that lies.
 */
function sqlBlock(question, make, element) {
  const block = make("pre", {});
  const code = make("code", { "data-sql-for": question.id });
  code.textContent = renderedSql(question, element);
  block.append(code);
  const copy = copyButton(make, code.textContent, {}, "query", question.title);
  copy.setAttribute("data-sql-for", question.id);
  return [block, copy];
}

/** Re-render every element-scoped query in `section` for `element`.
 *  The `<code>` a reader reads and the `data-copy` a reader pastes,
 *  from the one call, because they are one query. */
function applyElement(section, element) {
  for (const node of section.querySelectorAll?.("[data-sql-for]") ?? []) {
    const entry = byId(node.getAttribute("data-sql-for"));
    if (!entry || !takesElement(entry)) continue;
    const sql = renderedSql(entry, element);
    if (String(node.tagName).toLowerCase() === "button") {
      node.setAttribute("data-copy", sql);
    } else {
      node.textContent = sql;
    }
  }
}

/**
 * `UX-348`: one question, open, with the shape of its answer.
 *
 * Not a `details`: the acceptance is that a reader meets a worked
 * example *before* any fold, and a fold that happens to be open is one
 * click from being the closed thing this item was filed about.
 */
function workedExample(question, make, element = null, planes = null) {
  const box = make("div", { class: "worked-example",
                            "data-worked": question.id });
  box.append(make("p", { class: "worked-lead" },
                  "One of them, worked through:"));
  const heading = make("h3", {});
  heading.setAttribute("data-query-id", question.id);
  heading.textContent = question.title;
  const why = make("p", { class: "muted" });
  why.textContent = question.why;
  const needs = requirementLine(question, make, new Set(), planes);
  box.append(heading, why, ...(needs ? [needs] : []),
             ...sqlBlock(question, make, element));
  const returns = question.returns ?? [];
  if (returns.length) {
    box.append(make("p", { class: "muted" },
                    `What comes back: ${returns.length} columns, one row `
                    + "per element."));
    const list = make("dl", { class: "pairs", "data-role": "answer-shape" });
    for (const [column, sentence] of returns) {
      const term = make("dt", {});
      term.textContent = column;
      const value = make("dd", { class: "muted" });
      value.textContent = sentence;
      list.append(term, value);
    }
    box.append(list);
  }
  return box;
}
