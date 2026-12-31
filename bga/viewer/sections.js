// `UX-450`: the section walk, split out of `app.js`.
//
// `UX-337` set a 1,500-line ceiling per viewer module and `app.js` sat
// exactly on it, having twice paid for a new line by deleting a
// comment. The seam is the one the file's own header already names:
// **what the page draws** against **what runs it**. Everything here
// turns a payload and a schema into DOM and returns it; nothing here
// touches the document, the URL, storage or an event - that is
// `app.js`, which boots, wires and hands this the payload.
//
// The cut was derived rather than judged (`tools/dev_js_deps.py
// --crossings`). Its first shape was cyclic: `investigateButton` lives
// here and calls `investigate`, which lived there. Moving `investigate`,
// `decisionInvestigation` and `traceUrl` across with it leaves one
// direction only -
//
//     app <- sections    decisionInvestigation investigate
//                        investigateButton render render traceUrl
//
// - which is what `_module_order` needs: a module is inlined after
// everything it imports, so a cycle would make the export's
// concatenation a lie (`UX-199`, which rendered an empty page for
// several rounds).
import { GRADE_EXHIBIT, SERIES_MIN_POINTS, decomposition, interval, strip } from "./drawings.js";
import { resolvePath } from "./element.js";
import {
  COLUMNS, DECOMPOSITION, DISTRIBUTION, INLINE, INTERVAL, KEYED_BY,
  KEYED_BY_BINARY, KEYED_BY_TASK_UID, QUANTITY, SERIES, SEVERITY, TERMS,
  attachBlockDoor, describedTerm, el, guessQuantity, heading, hintsOf,
  keyAsShown, quantity, quantityFor, sectionHead, taskUid, title,
} from "./format.js";
import { plainValue } from "./primitives.js";
import { recordSource } from "./rawjson.js";
import { CONTROLS, classify } from "./shapes.js";
import { LIFTED_SECTION, drawnRecord, filterSection, liftedCriticalPath, mapTable, oneRecord, renderStructured, renderTable } from "./structured.js";
import { drawLevels, renderPairs, taskSignalTable, trustChecks } from "./pairs.js";
import { columnCells } from "./tables.js";
import { joinHash } from "./viewstate.js";
import { PLANE2_NOT_CAPTURED, REST_ABOVE, foldRest, many } from "./views.js";
import { renderFindings, renderVerdict } from "./findings.js";
import { MACHINE_ANSWERS, coresOverTime, sizingCard, stretchCount, stretchesSentence } from "./part_machine.js";
import { TIME_ANSWERS, drawDurations, drawPrograms } from "./part_time.js";
import { ELEMENTS_ANSWERS } from "./part_elements.js";
import { TRUST_ANSWERS } from "./part_trust.js";
import { ARRAY_INLINE_ITEMS, CELL_NEST_LIMIT, OBJECT_INLINE_FIELDS } from "./cells.js";

/**
 * `UX-204`: each finding carries a button that knows *why* it is
 * sending you to Perfetto.
 *
 * `investigate` is passed in rather than reached for, and it is only
 * passed when the run has a timeline behind it - `UX-194`'s dead-button
 * rule. No timeline, no buttons, rather than a row of controls that
 * error.
 */
// The generic dispatch. Note there is no `switch (key)` here: what a
// value is rendered as follows from its *shape* and its hints.
//: `UX-338`: sections the page deliberately does not draw on their
//: own, and where their content went instead. Not a blanket "skip
//: list": each entry is a population that is drawn *somewhere*, and
//: saying where is what stops this becoming a place to hide a section
//: nobody wants to fix.
export const DRAWN_ELSEWHERE = {
  // `UX-822` (styleguide §5b): the header's reader picker already
  // holds this index - one `option` per reader, its `label` the text
  // and its `question` the `title` - and the chosen reader's lead
  // lands in the decision panel's slot (`part_first.js`'s `readerLead`).
  // A table repeating the same five labels 411px below the picker was
  // the same five sentences twice.
  readers: "the header's reader picker (`part_first.js`'s "
    + "`wireReaderControl`) - one `option` per reader, `label` as its "
    + "text and `question` on its `title` - and the chosen one's lead "
    + "in the decision panel (`readerLead`)",
  element_join: "merged into the one element table (`elements`) and the "
    + "element sections beneath it, which is `UX-289`'s rule applied to "
    + "the columns `UX-215` added - it is the same eleven elements, and "
    + "drawing it twice is what `UX-338` was filed for. Every published "
    + "field arrives at one of those two except "
    + "`recommendations[].id`, which is a slug used as a key and never "
    + "shown, the way `next_steps[].id` is not shown",
  attribution_hints: "drawn on the row of the bucket it explains, which "
    + "`attribution` names through `bga:explained_by` (`UX-390`). The two "
    + "keys are the same eight bucket names, so a section each was one "
    + "population in two chapters - the number in one and the sentence "
    + "explaining it in another - which is `UX-288`'s rule at section "
    + "level. Every hint present before the merge is reachable after it, "
    + "on the row it belongs to",
  // `UX-1146`: the panel's `Next` list is the runbook, and the rail
  // reaches it as the decision entry's sub-link (`nav.js`'s `subsections`).
  // `UX-1194`: keyed like the share, so it is that table's Duration column.
  task_durations_us: "the Duration column of the task table (`wall_clock_share_us`, `pairs.js`'s "
    + "`taskSignalTable`), beside each task's share of the window",
  build_over_time: "the decision panel's picture (`part_first.js`'s `renderOverTime`), "
    + "whose table holds the critical path's builds and both series' value as each began",
  next_steps: "the decision panel's numbered list under \"What should I "
    + "run next?\" (`part_first.js`), which the rail links as the decision "
    + "entry's sub-entry - a section whose whole body was a link to it "
    + "was the same answer twice",
};

//: `UX-1146`: the same rule one level down - a field a section does not
//: repeat, and where it is drawn instead. The JSON door keeps it.
export const FIELDS_DRAWN_ELSEWHERE = {
  headline: {
    sentence: "the decision panel's lead sentence (`part_first.js`'s "
      + "`renderDecision`), word for word",
    // `UX-2934`: one ratio, its limit and its base are one row, not three.
    chain_bound_share: "the diagnosis's own rule (`provenance`), beside the chain share it limits",
    chain_share_of: "the diagnosis's own rule (`provenance`), which names the span",
  },
  duration_resolution: {
    note: "the section's lead (`SECTION_ANSWERS`), the same claim in the page's units",
    element_count: "the section's lead, which opens with the count",
  },
  confidence: { ordering_violations: "the hard gates' ordering row (`UX-1163`)" },
  // `UX-1199`: each leaf is a row of the element table, so its fields are that table's Leaves view.
  leaf_analysis: { leaves_detail: "the element table's Leaves view (`_ELEMENT_PRESETS`), keyed by its element" },
};

//: `UX-401`: the fourth destination, and the only silent one allowed.
//: A key reaches a reader as its own section, as a `Run` row (every
//: scalar), through `DRAWN_ELSEWHERE`, or declared here with the reason
//: it stops at the terminal. One entry is the *measurement*: every other
//: key reaches a reader, and the slot exists so the next one that cannot
//: is written down rather than left to the next walk - which is what
//: fourteen Plane 2 blocks were for six rounds. Never drawn by `render`.
export const TERMINAL_ONLY = {
  fingerprint: "`UX-1073`: the sha256 digests and options `bga compare` "
    + "matches a published analysis on before reusing it. A reader has "
    + "no question it answers; `producer` already says which build "
    + "wrote the document",
};

/**
 * `UX-388`: **an empty population is a result, and the page says so.**
 *
 * Six sections vanished between a cold capture and the incremental one
 * beside it - the optimization horizon 5 rows -> `[]`, `latent_heavies`
 * 1 -> `[]`, `joint_saving` an object -> `null`, and three more - and
 * the page went 9,316 px to 3,347 px without a word about any of them.
 * Every one of those was `return null` in this function.
 *
 * (The horizon is named in prose rather than by its key here: `UX-219`
 * guards that this file does not special-case it, by grepping for the
 * key. Tenth time a guard in this repository has found itself.)
 *
 * The reader is left unable to tell three facts the *payload* keeps
 * apart: the analysis ran and found nothing (`[]`, or a `null` the
 * emitter writes when its input set was empty); the key is absent
 * because this version of bga does not compute it; and - the one the
 * page did tell them - there is something here. `UX-107` made that
 * distinction law for Plane 2's coverage blocks; nothing had applied
 * it to a population.
 *
 * Absent stays absent: a key the payload does not carry renders
 * nothing, because nothing was computed and inventing a heading for it
 * would be the opposite error.
 */
function declaresACollection(node) {
  if (!node) return false;
  const type = node.type;
  if (type === "array" || type === "object") return true;
  if (Array.isArray(type)) return type.includes("array") || type.includes("object");
  return Boolean(node.items || node.additionalProperties || node.properties);
}

function isEmptyPopulation(value) {
  if (Array.isArray(value)) return !value.length;
  if (value && typeof value === "object") return !Object.keys(value).length;
  return value === null || value === undefined;
}

/** The heading, the sentence, and the one line that says it is empty. */
function renderEmptySection(key, hint, node, sentence = null) {
  const info = heading(key, hint);
  const section = el("section", {
    "data-section": key, "data-rail": info.rail,
    // The mark the rail reads, so the map of the report matches the
    // report on every run rather than only on the full ones.
    "data-empty": "true",
    // A refusal's own sentence says why there is no answer, which is not a search that found none.
    "data-nothing": sentence ? null : "true",
  }, sectionHead(key, hint));
  section.append(el("p", { class: "empty-population" },
                    sentence ?? "The analysis ran and found none."));
  // **No schema sentence here**, though an empty section is exactly
  // where a reader would want one. `UX-346` made the rule that a
  // description renders beside its value only when the contract
  // declares it inline, and `UX-317` that every described value carries
  // a `?` marker; a `<p class="description">` under a heading satisfies
  // neither, and the first version of this reddened four clauses of
  // those two items. The rule is older and better argued than the
  // convenience, so the sentence stays where the rule puts it.
  return section;
}

/**
 * `UX-1191` (§3d): a task table whose every row is one op says it once.
 * The qualifier each cell would carry is the one-value column §3d makes a
 * sentence; `null` where the ops differ or the rows are too few to be a fact.
 */
function statedOp(cells, hint) {
  const ops = new Set(cells.map((cell) => keyAsShown(cell.getAttribute("data-raw"), hint)?.qualifier));
  return cells.length >= SERIES_MIN_POINTS && ops.size === 1 ? [...ops][0] : null;
}

/** `UX-1207`: the one place a top-level map's two column titles are decided; `buildTable` writes th, each cell's label and Copy from them. */
function mapTitles(key, hint, node) {
  const record = Boolean(node?.properties);
  const measure = hintsOf(node)[QUANTITY] ?? guessQuantity(key) ?? (record ? null : "count");
  // `UX-1184`: a field that names its own quantity titles its column; the bare unit is for the rest.
  const named = Boolean(measure && (Object.hasOwn(TERMS, key) || title(key, measure) !== title(key)));
  return {
    key: hint[KEYED_BY] === KEYED_BY_TASK_UID ? "Task" : title(key.replace(/^by_/, "")),
    value: node?.additionalProperties?.title
      ?? (named ? title(key, measure) : measure ? title(measure, measure) : "Value"),
    measure, named,
  };
}

/** `UX-1199`: a binary the cost table holds links to its rows there. */
function linkCosted(cells, payload) {
  const costed = new Set((payload?.binary_cost ?? []).map((row) => row.binary));
  for (const cell of cells) {
    const raw = cell.getAttribute("data-raw");
    if (!costed.has(raw)) continue;
    const query = `binary:${raw}`;
    const link = el("a", { href: joinHash("binary_cost", new URLSearchParams({ "f.binary_cost": query }).toString()),
                           title: `${raw}'s rows in binary cost` }, raw);
    link.addEventListener?.("click", () => filterSection(document, "binary_cost", query));
    cell.replaceChildren(link);
  }
}

function mapSectionLabels(box, key, hint, node, payload, titles) {
  const table = box.querySelector?.("table");
  if (!table) return box;
  const taskUidKeyed = hint[KEYED_BY] === KEYED_BY_TASK_UID;
  const valueHead = [...table.querySelectorAll("th")].find(
    (th) => th.getAttribute("data-column") === "value");
  if (valueHead) {
    const { measure, named } = titles;
    // `UX-1194`: beside the task's own duration the share is marked, and a bare threshold reads the duration.
    const beside = table.querySelector?.('th[data-column="duration_us"]');
    const share = named && measure === "duration_us";
    if (beside || share) valueHead.setAttribute("data-share", "");
    if (share && !beside) {
      box.prepend(el("p", { class: "section-lead", "data-lead": key },
        "A share of the active window, not a duration: each element's own is in ",
        el("a", { href: "#elements" }, "the element table"), "."));
    }
  }
  const keys = columnCells(table, "key");
  const op = taskUidKeyed ? statedOp(keys, hint) : null;
  if (hint[KEYED_BY] === KEYED_BY_BINARY) linkCosted(keys, payload);
  for (const cell of keys) {
    const raw = cell.getAttribute("data-raw");
    cell.setAttribute("data-key", raw);
    if (!taskUidKeyed) continue;
    const shown = keyAsShown(raw, hint);
    if (!shown) continue;
    // `UX-374`: the element is the label's own first child, the way a
    // `<dt>`'s is - the qualifier is a second, separately-marked node
    // (`renderPairs`'s own `task-qualifier` span), never folded into
    // one string, or the reader's search target stops being a single
    // field of the composite.
    const inspect = cell.querySelector?.("a.inspect");
    cell.textContent = shown.element;
    if (shown.qualifier && !op) {
      cell.append(el("span", { class: "task-qualifier muted" },
                     ` ${shown.qualifier}`));
    }
    if (inspect) cell.append(inspect);
  }
  if (op) {
    // Beside the table's own one-value sentence (`statedOnce`), or as one where it has none.
    const said = box.querySelector?.(".uniform-columns");
    if (said) said.textContent = said.textContent.replace(/\.$/, `, op ${op}.`);
    else {
      const note = el("p", { class: "muted uniform-columns", "data-role": "uniform-columns" }, `Every row: op ${op}.`);
      const copyRows = box.querySelector?.(".copy-rows");
      if (copyRows) copyRows.after(note);
      else table.before?.(note);
    }
  }
  // UX-1192: the strip's outlier is named as its row now reads.
  for (const tip of taskUidKeyed ? box.querySelectorAll?.("[data-outlier] title") ?? [] : []) {
    const raw = tip.parentNode.getAttribute("data-outlier");
    tip.textContent = tip.textContent.replace(raw, taskUid(raw).element);
  }
  return box;
}

export function renderSection(key, value, hint = {}, node = undefined,
                              investigate = null, payload = undefined,
                              root = undefined) {
  if (key in DRAWN_ELSEWHERE) return null;
  const elsewhere = FIELDS_DRAWN_ELSEWHERE[key];
  if (elsewhere && value && typeof value === "object" && !Array.isArray(value)) {
    value = Object.fromEntries(
      Object.entries(value).filter(([name]) => !(name in elsewhere)));
  }
  if (key === "agent_sizing" && value) return sizingCard(value, hint);
  // `UX-536`: **a join with no Plane 2 in it is not a measurement of
  // zero.** The evidence line already says these words on the same
  // condition; the section presenting the zeros said nothing, under a
  // heading that names two planes.
  if (key === "element_join_coverage" && value
      && Number(value.plane2_elements) === 0) {
    return renderEmptySection(key, hint, node,
      `${PLANE2_NOT_CAPTURED} for this run, so the two planes have `
      + `nothing to agree on \u2014 these are not zeros that were measured.`);
  }
  // `UX-388`: empty is rendered, absent is not - and what tells them
  // apart is the *contract*, not the value. A declared collection with
  // nothing in it (or a `null` its emitter writes for an empty input
  // set, which is what `joint_saving` does) is a population that came
  // back empty; anything else that is null is a scalar with no value
  // and has never been a section.
  if (isEmptyPopulation(value)) {
    return declaresACollection(node) ? renderEmptySection(key, hint, node)
                                     : null;
  }
  if (hint[SEVERITY] && Array.isArray(value)) {
    // UX-217: the schema node travels with the value, so the evidence
    // renders in its declared units rather than by name-sniffing.
    return renderFindings(value, investigate, node, root, payload);
  }
  if (Array.isArray(value)) {
    // `UX-302`: §1 again, at section level. Three of its rows reach
    // here and each gets its own control; the fourth outcome is a shape
    // §1 does not name, and `renderStructured` folds and warns.
    //
    // The branch this replaces was `value.join(", ")` for *everything*
    // that was not an array of objects - which is right for a short
    // scalar array, unbounded for a long one, and for an array holding
    // an object renders `[object Object]`: strictly less than the JSON
    // it was meant to be better than (`UX-277` found the same leaf in a
    // table cell).
    const control = classify(value, {
      severity: Boolean(hint[SEVERITY]),
      columns: hintsOf(node)[COLUMNS] ?? null,
      series: hintsOf(node)[SERIES] ?? hint[SERIES] ?? null,
      nestLimit: CELL_NEST_LIMIT,
      inlineFields: OBJECT_INLINE_FIELDS, inlineItems: ARRAY_INLINE_ITEMS,
    });
    if (control === CONTROLS.TABLE
        && value.every((item) => item && typeof item === "object"
                                 && !Array.isArray(item))) {
      if (oneRecord(value, hint, node)) return renderPairs(key, drawnRecord(value[0], hint), hint, node);
      const drawn = renderTable(key, value, hint, node);
      // `UX-1247`: by_binary's rows link to binary_cost, as its map keys did.
      const table = hint[KEYED_BY] === KEYED_BY_BINARY ? drawn.querySelector?.("table") : null;
      if (table) linkCosted(columnCells(table, KEYED_BY_BINARY), payload);
      return drawn;
    }
    const body = control === CONTROLS.INLINE_LIST
      ? el("p", {}, el("code", {}, value.join(", ")))
      : renderStructured(key, value, hint, node, 0, key);
    return el("section", { "data-section": key,
                           "data-rail": heading(key, hint).rail },
                          sectionHead(key, hint), body);
  }
  if (typeof value === "object") {
    // `UX-303`: a section whose whole value is a published distribution
    // is the strip and its sentence, not a definition list of five
    // percentiles - which is what §2 means by "its shape first".
    if ((hintsOf(node)[DISTRIBUTION] ?? hint[DISTRIBUTION])
        && Object.keys(value).length) {
      return el("section", { "data-section": key,
                             "data-rail": heading(key, hint).rail },
                sectionHead(key, hint),
                strip(value, {
                  countKey: String(hintsOf(node)[DISTRIBUTION]
                                   ?? hint[DISTRIBUTION]),
                  grade: GRADE_EXHIBIT, name: title(key, quantityFor(node, key)),
                  format: (n) => quantity(n, quantityFor(node, key)),
                }));
    }
    if (!Object.keys(value).length) return null;
    // `UX-864`: §1's own row - "object map, one key per element" is a
    // table, not a `<dl>` of a thousand rows. A **record** (the
    // schema names its members in `properties`) is the opposite
    // shape - one value per *named* field - and `classify` cannot
    // tell the two apart by looking at the value alone, so the map
    // test is read off the schema, the same way `mapTable`'s own
    // `record` check already is (`UX-407`).
    const isMap = Boolean(node?.additionalProperties) && !node?.properties;
    // `UX-1186` (D2): a population map is a table at any length.
    const control = isMap && hint[KEYED_BY] ? CONTROLS.MAP_TABLE : isMap ? classify(value, {
      nestLimit: CELL_NEST_LIMIT,
      inlineFields: OBJECT_INLINE_FIELDS, inlineItems: ARRAY_INLINE_ITEMS,
    }) : null;
    if (control === CONTROLS.MAP_TABLE) {
      const rows = Object.entries(value).map(
        ([name, member]) => ({ key: name, value: member }));
      const beside = taskSignalTable(rows, hint, payload, root);
      const titles = mapTitles(key, hint, node);
      const box = mapTable(key, rows, hint, node, false, 0, key, false, beside ? [beside] : [], titles);
      return el("section", { "data-section": key,
                             "data-rail": heading(key, hint).rail },
                sectionHead(key, hint), mapSectionLabels(box, key, hint, node, payload, titles));
    }
    // `UX-361` (§2d): a section whose declaration says its numbers are
    // a *total split into parts*, or *values on one axis*, draws that
    // before it lists them. The declaration names published paths and
    // this resolves them - the page chooses nothing, which is the
    // whole of why the shape could be added without becoming a second
    // analyzer (Direction 7).
    const shaped = declaredDrawing(key, hint, node, payload);
    const body = renderPairs(key, value, hint, node, payload, root);
    if (shaped && body) {
      const led = body.children[1]?.getAttribute?.("data-lead") ? 1 : 0;
      body.insertBefore(shaped, body.children[1 + led] ?? null);
    }
    // UX-289: the whole document, because a preset's population is a
    // selection published elsewhere in it - `bottleneck`
    // for the choke points. The section renders its own value; the
    // payload is only ever read for a declared `from` path.
    return body;
  }
  return null;   // scalars belong in the summary, below
}

/**
 * `UX-361`: the drawing a section's own declaration asks for, or `null`.
 *
 * Both hints name published paths in the grammar `resolvePath` walks,
 * and every number the drawing gets comes back from one of them. A
 * path that does not resolve drops its part rather than being guessed
 * at, and a drawing left with nothing to say returns its sentence -
 * which is `strip`'s discipline (`UX-226`) in the two new shapes.
 */
function declaredDrawing(key, hint, node, payload) {
  if (!payload) return null;
  const hints = hintsOf(node);
  const split = hints[DECOMPOSITION] ?? hint[DECOMPOSITION];
  const axis = hints[INTERVAL] ?? hint[INTERVAL];
  const at = (path) => (path ? resolvePath(payload, path) : undefined);

  if (split) {
    const parts = (split.parts ?? []).map((part) => ({
      key: part.key, label: part.label, value: at(part.path),
    })).filter((part) => part.value !== undefined && part.value !== null);
    const mark = split.mark && at(split.mark.path) !== undefined
      ? { key: split.mark.key, label: split.mark.label,
          value: at(split.mark.path) }
      : null;
    return decomposition(parts, {
      total: at(split.total), mark, grade: GRADE_EXHIBIT,
      format: (n) => quantity(n, split.quantity ?? quantityFor(node, key)),
    });
  }
  if (axis) {
    const marks = (axis.marks ?? []).map((one) => ({
      key: one.key, label: one.label, value: at(one.path),
    })).filter((one) => one.value !== undefined && one.value !== null);
    return interval(marks, {
      low: axis.low ?? 0, high: axis.high ?? 1,
      threshold: axis.threshold === undefined ? null : at(axis.threshold),
      thresholdLabel: axis.threshold_label ?? "line",
      grade: GRADE_EXHIBIT,
      format: (n) => quantity(n, axis.quantity ?? quantityFor(node, key)),
    });
  }
  return null;
}

export function renderSummary(payload, hints) {
  const scalars = Object.entries(payload).filter(
    ([, value]) => value === null || typeof value !== "object");
  if (!scalars.length) return null;
  const list = el("dl", { class: "pairs" });
  const doors = [];
  for (const [key, value] of scalars) {
    const kind = hints[key]?.[QUANTITY] ?? guessQuantity(key);
    const { term, describe } = describedTerm(key, hints[key]?.description, {},
                                             hints[key]?.[INLINE], kind);
    doors.push(describe);
    list.append(
      term,
      el("dd", {}, el("span", {
        class: typeof value === "number" ? "num" : null,
        "data-raw": value === null ? "" : String(value),
      }, typeof value === "number" ? quantity(value, kind)
         : plainValue(value)), describe));
  }
  const door = attachBlockDoor(list, doors);
  return el("section", { "data-section": "summary" },
            el("h2", {}, "Run"),
            payload.schema ? el("p", { class: "section-answer", "data-role": "section-answer" },
                                `One run's analysis, written as ${payload.schema}.`) : null, door, list);
}

function foldFigures(section, key, value, payload) {
  const kids = [...(section?.children ?? [])];
  const under = kids.findIndex((node) => node.getAttribute?.("data-role") === "section-answer") + 1;
  if (key === "provenance") {
    if (under && kids.length > under) foldRest(section, kids.slice(under), `All ${many(value.length, "claim")}`);
    return;
  }
  if (key === "confidence") {
    const checks = trustChecks(payload, payload?.run_instance?.started_at && SECTION_ANSWERS.run_instance(payload?.run_instance, payload));
    if (checks) section.insertBefore(checks, kids[under] ?? null);
  }
  if (key === "graph_metrics") {
    const drawn = under && kids.length > under ? drawLevels(payload) : null;
    if (!drawn) return;
    section.insertBefore(drawn, kids[under]);
    foldRest(section, kids.slice(under), "Figures of the graph");
    return;
  }
  if (key === "binary_cost") {
    if (under && kids.length > under) drawPrograms(section, kids.slice(under), payload);
    return;
  }
  const [first, share] = { underutilized_intervals: ["costliest", "underutilized_share"],
                           overcommitted_intervals: ["longest", "overcommitted_share"] }[key] ?? [];
  if (first) {
    const from = kids.findIndex((node) => node.getAttribute?.("data-role") === "section-answer") + 1;
    const count = stretchCount(payload, share), rows = value.length;
    if (from && kids.length > from) foldRest(section, kids.slice(from), count === null ? many(rows, "sample")
      : count > rows ? `The ${rows} ${first} of ${many(count, "stretch", "stretches")}`
        : `${many(rows, "stretch", "stretches")}${rows > 1 ? `, the ${first} first` : ""}`);
    return;
  }
  const said = kids.some((node) => /section-(answer|lead)|exhibit/.test(String(node.className ?? "")));
  const list = kids.find((node) => String(node.tagName).toLowerCase() === "dl");
  const terms = [...(list?.children ?? [])].filter((node) => String(node.tagName).toLowerCase() === "dt").length;
  if (said && (terms > REST_ABOVE || list?.querySelector?.("table"))) {
    const door = kids[kids.indexOf(list) - 1], doored = String(door?.className ?? "").includes("describe");
    // A block's own curve is seen before its figures; its pair keeps the name and the description.
    const at = [...list.children].findIndex((dd) => /\bseries exhibit\b/.test(String(dd.children?.[0]?.className ?? "")));
    if (at > 0) {
      const curve = list.children[at].children[0], name = list.children[at - 1].textContent;
      list.children[at].insertBefore(document.createTextNode("Drawn above."), curve);
      section.insertBefore(el("figure", { class: "curve" }, el("figcaption", { class: "muted" }, name), curve), doored ? door : list);
    }
    const own = doored ? [door, ...kids.slice(kids.indexOf(list))] : kids.slice(kids.indexOf(list));
    foldRest(section, own, `All ${terms} figures`);
  }
  if (key === "element_duration_distribution") drawDurations(section, value, payload);
  const drawn = key === "utilization_envelope" ? coresOverTime(payload) : null;
  if (!drawn) return;
  const after = [...section.children].find((node) => /\brest\b/.test(String(node.className ?? ""))) ?? null;
  section.insertBefore(drawn, after);
  // `UX-4629`: the longest wait of a core is what the drawing's second row is read for.
  const waited = stretchCount(payload, "underutilized_share") === null ? null
    : stretchesSentence(payload.underutilized_intervals, payload, "underutilized_share", () => "A core stood idle with work to do:");
  if (waited) section.insertBefore(el("p", { class: "muted" }, waited.replace(/: (The|One)/, (hit) => hit.toLowerCase())), after);
}

/**
 * `UX-1151`: each Plane 2 section's answer, one sentence read off
 * published fields - a sum or a max over a published column at most.
 * `null` where the fields are not there to say it.
 */
export const SECTION_ANSWERS = {
  ...TIME_ANSWERS, ...MACHINE_ANSWERS, ...ELEMENTS_ANSWERS, ...TRUST_ANSWERS,
};

/** `UX-1261`: the binary the cost answer names links to its own by_binary row, filtered to it. */
function linkAnswerBinary(lead, name) {
  if (typeof name !== "string" || !name) return;
  const text = lead.textContent;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const at = text.search(new RegExp(`(?<![\\w.+-])${escaped}(?![\\w.+-])`));
  if (at < 0) return;
  const query = `binary:${name}`;
  const link = el("a", { href: joinHash("by_binary", new URLSearchParams({ "f.by_binary": query }).toString()),
                         title: `${name}'s row in by binary` }, name);
  link.addEventListener?.("click", () => filterSection(document, "by_binary", query));
  lead.replaceChildren(text.slice(0, at), link, text.slice(at + name.length));
}

//: `UX-4622`: the answers that say a search found nothing.
const FOUND_NOTHING = {
  deferrability: (value) => value.recommended_deferrals?.length === 0,
  batch_opportunities: (value) => value.groups?.length === 0,
  leaf_analysis: (value) => value.deferrable_count === 0,
};

/** The answer as the section's first block; the pairs it restates are dropped. */
function leadWith(section, key, value, payload) {
  // `UX-1156`: a member an answer reads is a member it says.
  const read = new Set();
  const said = SECTION_ANSWERS[key]?.(value?.constructor === Object ? new Proxy(value, {
    get: (object, name) => (read.add(name), object[name]) }) : value, payload);
  const own = (node, tag) => [...(node?.children ?? [])].filter(
    (child) => String(child.tagName).toLowerCase() === tag);
  // UX-1147: `headRow` may have wrapped the heading in its `div.section-head`.
  const head = [...(section?.children ?? [])].find(
    (child) => String(child.className ?? "").split(" ").includes("section-head"))
    ?? [...own(section, "h2"), ...own(section, "h3")][0];
  if (!said || !head) return;
  // A list or a block an answer reads is not said by it, and stays.
  const dropped = [...read].filter((name) => typeof value[name] !== "object");
  const lead = el("p", { class: "section-answer", "data-role": "section-answer",
                         "data-said": dropped.join(" ") }, said);
  section.insertBefore(lead, head.nextSibling ?? null);
  if (FOUND_NOTHING[key]?.(value)) section.setAttribute("data-nothing", "true");
  if (key === "binary_cost") linkAnswerBinary(lead, payload?.by_binary?.[0]?.binary);
  // A pair the lead or a sibling count already says; the census reads `data-said`.
  if (Array.isArray(value?.cpu_disagreements) && !value.cpu_disagreements.length) {
    dropped.push("cpu_disagreements");
  }
  for (const list of own(section, "dl")) {
    for (const name of dropped) {
      const term = own(list, "dt").find((dt) => dt.getAttribute?.("data-key") === name);
      if (!term) continue;
      const kids = [...list.children];
      kids[kids.indexOf(term) + 1]?.remove?.();
      term.remove?.();
    }
    // A door with no sentence left behind it goes, and so does a list with no pair.
    const door = section.children[[...section.children].indexOf(list) - 1];
    if (dropped.length && /\bdescribe\b/.test(String(door?.className ?? ""))
        && ![...list.querySelectorAll('[data-role="description"]')].some((node) => !node.getAttribute("data-inline"))) door.remove?.();
    if (!list.children.length) list.remove?.();
  }
}

export function render(payload, schema, root, investigate = null) {
  const hints = {};
  for (const [key, sub] of Object.entries(schema?.properties ?? {})) {
    const hint = hintsOf(sub);
    if (Object.keys(hint).length) hints[key] = hint;
  }
  const nodes = schema?.properties ?? {};

  root.replaceChildren();
  for (const banner of renderVerdict(payload)) root.append(banner);
  for (const [key, value] of Object.entries(payload)) {
    if (key === "schema" || key in TERMINAL_ONLY) continue;
    // UX-270: the critical path is the one table that grows with *path
    // depth* rather than element count, so it folds by the chain's own
    // numbers. `UX-344` made it a key of the document rather than a row
    // of `signals`, which is what it was already drawn as - this is the
    // fold, kept, now that the section arrives on its own.
    const section = key === LIFTED_SECTION
      ? liftedCriticalPath(payload, schema)
      : renderSection(key, value, hints[key] ?? {}, nodes[key],
                      investigate, payload, schema);
    // `UX-302`: what this section was rendered *from*, so the "view as
    // JSON" toggle has a published value to show rather than a
    // re-serialisation of the DOM. Only the schema-driven sections get
    // one; a section the page composes from several places has no
    // single payload slice, and gets no toggle rather than a misleading
    // one.
    if (section) leadWith(section, key, value, payload);
    if (section) foldFigures(section, key, value, payload);
    if (section) root.append(recordSource(section, value));
  }
  const summary = renderSummary(payload, hints);
  if (summary) {
    root.append(recordSource(summary, Object.fromEntries(
      Object.entries(payload).filter(
        ([, value]) => value === null || typeof value !== "object"))));
  }
  root.setAttribute("aria-busy", "false");
  return root;
}

