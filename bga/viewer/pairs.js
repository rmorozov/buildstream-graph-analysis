/**
 * UX-268: a map drawn as a pair list, and the element-keyed signals
 * lifted out of it into one table with its presets.
 * Points down at `structured.js` for the table factory; nothing there
 * points back.
 */
import { plainValue } from "./primitives.js";
import { COLUMNS, DIRECTION, QUESTION, PRESETS, INLINE, KEYED_BY, KEYED_BY_ELEMENT, KEYED_BY_TASK_UID, KEY_PATH, LEAD,
         CEILING, attachBlockDoor, childNode, dataKeyed, describedTerm, el, guessQuantity, heading,
         hintsOf, adviceFor, keyAsShown, pathTrail, quantity, quantityFor, sectionHead,
         doubts, tally, title } from "./format.js";
import { identify, labelFor } from "./controls.js";
import { applyPreset, boundPairs, plural } from "./tables.js";
import { views } from "./rows.js";
import { TABLE_OPENS_BOUNDED_ABOVE, buildTable, oneRecord, renderStructured,
         renderText } from "./structured.js";

// UX-268: the element-keyed signals are one table, not six.
//
// `signals` carries seven maps that scale with the run. Six are the
// *same element list* seen through different fields - measured on a
// 44-element run, all six carry the identical 44 keys - and the page
// rendered them as six separate folds, so a reader wanting "the
// slowest element with the widest blast radius" had to open two and
// join them by hand.
//
// The seventh is not the same population at all. `wall_clock_share_us` is
// keyed by **task**:
//
//   element-keyed     app.bst
//   wall_clock_share_us  app.bst|BUILD|BUILD|0
//   union 88 keys, intersection 0
//
// It shares no keys with the other six, and nothing on the page said
// so. It stays its own table and says what its key is.
//
// `UX-344`: **the document says which six.** This file kept its own
// list of the element-keyed signals - and a note arguing the seventh
// out of it - because `signals` mixed the element population with
// tables that were not it. `elements` *is* that population: every map
// in it is keyed by element uid, and `wall_clock_share_us` is a key of
// the document beside it, drawn as its own section, saying in its own
// description that its keys are tasks. `top_blast_radius` is a ranking
// over the same population, so it is a member and an array - which is
// why the filter asks for a plain object rather than for an object.
/**
 * One row per element, one column per element-keyed signal.
 *
 * Returns `null` when the run carries none of them, so a payload
 * without the signals renders exactly as it did.
 */
export function elementSignalTable(elements, node, join = null,
                                   joinNode = undefined, saves = null) {
  const present = Object.keys(elements ?? {}).filter(
    (name) => elements[name] && typeof elements[name] === "object"
              && !Array.isArray(elements[name]));
  if (present.length < 2) return null;
  const byElement = new Map();
  // UX-343: a merged column's unit is declared where the field came
  // *from*, not under `signals` - `weighted_duration_us` is declared on
  // `elements.blast_radius`'s value schema and `slack_us` on
  // `element_join`'s item. Resolving every column against the signals
  // node alone found neither, so three columns of the report's central
  // table were rendered from `guessQuantity`'s name-sniff. Found by the
  // console reader, on a real boot, not by reading the payload.
  const origin = new Map();
  for (const name of present) {
    const signalNode = childNode(node, name);
    for (const [uid, value] of Object.entries(elements[name])) {
      const row = byElement.get(uid) ?? { element: uid };
      // A record-valued signal (`blast_radius`) contributes its own
      // fields; a scalar one contributes itself under its name.
      if (value && typeof value === "object" && !Array.isArray(value)) {
        for (const [field, member] of Object.entries(value)) {
          if (member === null || typeof member !== "object") {
            row[field] = member;
            if (!origin.has(field)) {
              origin.set(field, childNode(childNode(signalNode, uid), field));
            }
          }
        }
      } else {
        row[name] = value;
        if (!origin.has(name)) origin.set(name, signalNode);
      }
      byElement.set(uid, row);
    }
  }
  // UX-338: `element_join` is the same population under a second
  // heading. `UX-215` published the two-plane join keyed by `element`,
  // and the page drew it as a table of its own - so every viewer of a
  // two-plane snapshot has seen all eleven elements twice since then.
  // `UX-289` had already settled the rule ("one element table, many
  // presets"); this applies it to the columns `UX-215` added, by
  // merging them into the row that element already has.
  //
  // Only onto rows Plane 1 put in play: the join "never introduces an
  // element" is `views.js`'s own statement of what it is, and a join
  // row for an element the schedule does not carry would be a
  // population this table does not claim to be.
  const joinedIn = [];
  for (const row of Array.isArray(join) ? join : []) {
    const uid = row?.element;
    const existing = uid && byElement.get(uid);
    if (!existing) continue;
    for (const [field, value] of Object.entries(row)) {
      if (field === "element" || value === null
          || typeof value === "object") continue;
      // Plane 1 wins a name collision: this table's other columns are
      // its own, and a join field that shadowed one would change what
      // a column means without changing its heading.
      if (field in existing) continue;
      existing[field] = value;
      if (!origin.has(field)) origin.set(field, childNode(joinNode, field));
      if (!joinedIn.includes(field)) joinedIn.push(field);
    }
  }

  const rows = [...byElement.values()];
  if (!rows.length) return null;
  // `UX-4627`: beside the element's name, so the order the table opens in is the column read first.
  for (const row of rows) {
    if (!saves?.size) break;
    row[SAVES] = saves.get(row.element) || null;
    if (saves.get(row.element) === null) UNPRICED.add(row);
  }
  const columns = [...new Set(rows.flatMap(Object.keys))]
    .filter((name) => name !== "element" && name !== SAVES);
  const hint = {
    [COLUMNS]: [{ key: "element", title: "Element" },
                ...saves?.size ? [{ key: SAVES, title: ALONE, quantity: "duration_us", description: CEILING, absent: (row) => (UNPRICED.has(row) ? "not priced" : null) }] : [],
                ...columns.map((name) => {
                  // `UX-835`: no blanket "count" here - `mapTable`'s
                  // record branch above already learned this default
                  // invents a unit a boolean or categorical join column
                  // never declared, which is what left it unfiltered
                  // and unflagged as exempt.
                  const measure = quantityFor(origin.get(name)
                                              ?? childNode(node, name), name)
                    ?? guessQuantity(name);
                  return { key: name, title: TITLES[name] ?? title(name, measure), called: title(name, measure), absent: name === "element_durations" ? () => "not built" : undefined,
                           quantity: measure };
                })],
    [QUESTION]: "Which element should I look at?",
    [KEYED_BY]: KEYED_BY_ELEMENT,
  };
  // `UX-1214`: undrawn, so `depends_on:<uid>` lists what <uid> blocks and `blocks:<uid>` what it depends on.
  const direct = elements.fan_in;
  const help = "depends_on:X lists every element X blocks, downstream:X through every level, blocks:X every one X depends on";
  if (direct && typeof direct === "object") {
    const blocks = {};
    for (const [uid, fan] of Object.entries(direct)) for (const name of fan?.direct ?? []) (blocks[name] ??= []).push(uid);
    for (const row of rows) Object.assign(row, { depends_on: direct[row.element]?.direct ?? [], blocks: blocks[row.element] ?? [], downstream: null });
    hint[COLUMNS].push({ key: "depends_on", title: "Depends on", drawn: false, help },
                       { key: "blocks", title: "Blocks", drawn: false }, { key: "downstream", drawn: false });
  }
  return { rows, hint, merged: present, joined: joinedIn };
}

const SAVES = "realizable_saving_us";
//: `UX-4656`: what the columns every view has are called over the table.
const TITLES = { element_durations: "Took", runq_us: "Waited for a core" };

//: `UX-4627`: rows of the path past the ones `bga` prices (`REALIZABLE_SAVING_CANDIDATES`): what a fix saves is not known, which is not none.
const UNPRICED = new WeakSet();

/** `UX-4670`: whether the critical path sets the length of the build. Elsewhere what a fix takes off the path is not what it takes off the build. */
const chainSetsIt = (payload) => payload?.headline?.diagnosis === "chain_bound";

const ALONE = "A fix saves, alone";
/** What a card calls the saving of the path: the table's own title where the path is the build, else what it is. */
export const pathSavingTitle = (payload) => (chainSetsIt(payload) ? ALONE : "Fixing it shortens the path by");

/** `UX-4670`: what fixing one element takes off the build, in the one sentence its card and its page both say: the first screen's figure, the path's only
 * where the path sets the length, else that it was not priced. */
export function savingSentence(payload, uid, read, built = true) {
  const chain = chainSetsIt(payload), saves = read("saving_us") ?? read("replayed_delta_us") ?? (chain ? read("realizable_saving_us") : undefined);
  if (saves > 0) return `Made faster, it saves up to ${quantity(saves, "duration_us")}.`;
  if (!built) return null;
  if (!chain) return `What a fix of it saves was not priced: bga whatif RUN --element ${uid} replays one.`;
  return read("observed_critical") === false ? "It is off the critical path, so making it faster saves nothing now." : null;
}

/** `UX-4627`: what fixing each element takes off the build, `null` where it was not priced; empty where the critical path does not set its length. */
function elementSaves(payload) {
  const path = chainSetsIt(payload) ? payload?.critical_path_detail ?? [] : [];
  if (!path.some((one) => one[SAVES] > 0)) return new Map();
  return new Map(path.filter((one) => one.duration_us > 0).map((one) => [one.element_uid, one[SAVES] ?? null]));
}

/** `UX-4620`: what the report says of each element in a few words: what fixing it is worth, its gravest advice, its place on the path. */
export function elementStandsOut(payload) {
  const said = new Map();
  const add = (uid, text) => {
    if (!uid || !text) return;
    const had = said.get(uid);
    said.set(uid, had ? `${had} \u00b7 ${text[0].toLowerCase()}${text.slice(1)}` : `${text[0].toUpperCase()}${text.slice(1)}`);
  };
  const path = payload?.critical_path_detail ?? [];
  // A saving under a hundredth of the path stands out from nothing.
  const least = path.reduce((sum, one) => sum + (one.duration_us ?? 0), 0) / 100;
  for (const [uid, us] of [...(payload?.headline?.top_actions ?? []).map((one) => [one.element_uid, one.saving_us ?? one.replayed_delta_us]),
    ...chainSetsIt(payload) ? path.map((one) => [one.element_uid, one.realizable_saving_us]) : []]) {
    if (us > 0 && us >= least && !said.has(uid)) add(uid, `saves up to ${quantity(us, "duration_us")}`);
  }
  for (const { element, recommendations } of payload?.element_join ?? []) {
    const graded = (grade) => recommendations?.find((one) => one.text && String(one.severity).toLowerCase() === grade);
    const one = graded("high") ?? graded("medium");
    add(element, (one?.note ?? one?.text)?.split(/ \u2014 | \(/)[0].replace(/^(and )?(runs at (only )?)?/i, "").replaceAll("`", ""));
  }
  for (const [uid, { observed_critical: on } = {}] of Object.entries(payload?.elements?.criticality_probability ?? {})) {
    if (on === true && !said.has(uid)) add(uid, "on the critical path");
  }
  const on = new Set(path.map((one) => one.element_uid));
  for (const [uid, us] of Object.entries(payload?.elements?.element_durations ?? {})) {
    if (on.size && !on.has(uid) && us >= least && !said.has(uid)) add(uid, "off the critical path");
  }
  return said;
}

//: `UX-1194`: each task's own duration, drawn as a column of the task table it is keyed like.
export const TASK_DURATIONS = "task_durations_us";

/**
 * `UX-1194`: the task-keyed sibling of `elementSignalTable`.
 *
 * Writes each task's own duration onto its `{key, value}` row and returns
 * the column, so `op:BUILD > 60s` reads a duration rather than a share of
 * the window; `null` where the run publishes none or the map is not task-keyed.
 */
export function taskSignalTable(rows, hint, payload, root) {
  const durations = payload?.[TASK_DURATIONS];
  if (hint[KEYED_BY] !== KEYED_BY_TASK_UID || !durations || typeof durations !== "object") return null;
  for (const row of rows) row.duration_us = durations[row.key] ?? null;
  return { key: "duration_us", title: "Duration",
           quantity: quantityFor(childNode(root, TASK_DURATIONS), TASK_DURATIONS) };
}

/**
 * UX-289: one element table, drawn as the view a reader asked for.
 *
 * The page had bounds and filters and **zero named presets** - measured
 * on the 1,202-element run, no element carried a preset role. So a
 * reader wanting "the critical path" got it as a separate table the
 * payload published separately, and the one table every element is
 * already in had to carry 13 columns because it served every question
 * at once.
 *
 * Each view names its own columns, so the width is a property of the
 * question rather than of the union of all of them. The selector is a
 * `<select>` for the reason `UX-262`'s Top-N is: it is the control the
 * page already teaches, and it round-trips through `UX-211`'s fragment
 * with no new vocabulary.
 *
 * A preset this run cannot support is **not offered** rather than
 * offered empty: "there are no choke points" and "this run does not
 * carry choke points" are different claims, and a view that draws zero
 * rows makes them look alike.
 *
 * `UX-338` extends that from rows to **columns**. `Plane 2 (sandbox)`
 * asks a question only a two-plane run can answer, and on a run with
 * no Plane 2 report every column it names but `element` is absent - so
 * the view rendered as two columns under a heading promising five.
 * Measured on `macro_micro` served without its `plane2.json`, which is
 * how this was found: a control that is present and answers nothing is
 * the dead-button defect `UX-194` removed everywhere else.
 *
 * The preset declares its subject (`requires`), because "which of my
 * columns make me this view" is a question only its author can
 * answer. Inferring it was tried and is wrong: `Plane 2 (sandbox)`
 * also names `element_durations`, which every run carries, so any
 * "some column is present" rule keeps offering it.
 */
export function presetTable(key, rows, presets, hint, node, payload, help = null) {
  const carried = new Set(rows.flatMap(Object.keys));
  // Every column the preset declares as its subject, or it is not
  // offered. A preset with no `requires` is unaffected, which is all of
  // them but one.
  const answerable = (preset) =>
    (preset?.requires ?? []).every((name) => carried.has(name));
  const usable = (presets ?? [])
    .filter(answerable)
    .map((preset) => ({ preset, view: applyPreset(preset, rows, payload) }))
    .filter((entry) => entry.view);
  if (usable.length < 2) return null;
  // Where no fix shortens the build the first view ranks by time, and says so.
  const named = (preset) => (preset.label && preset.sort && !carried.has(preset.sort.column) ? "Longest" : preset.label);

  const slot = el("div", { class: "preset-table", "data-presets":
                           usable.map((e) => e.preset.name).join("|") });
  const select = el("select", { class: "preset-view",
                                "data-table": key,
                                "aria-label": "View" });
  identify(select, `view-${key}`);
  for (const { preset, view } of usable) {
    select.append(el("option", { value: preset.name, title: preset.question ?? null },
                     `${named(preset) ?? preset.name} (${tally(view.total)})`));
  }
  // `UX-4656`: the questions asked most are buttons that press the list, which holds them all; a phone has the list alone.
  const buttons = views(usable.filter(({ preset }) => preset.label).map(({ preset }) => [preset.name, named(preset)]), usable[0].preset.name, (name) => {
    select.value = name;
    select.dispatchEvent?.(new Event("change", { bubbles: true }));
  }, "View");
  const body = el("div", { class: "preset-body" });
  let opened = false;

  const read = new Set((hint[COLUMNS] ?? []).filter((spec) => spec.drawn === false
    || rows.some((row) => (row[spec.key ?? spec] ?? null) !== null && typeof row[spec.key ?? spec] !== "object")));
  const draw = (name) => {
    // `UX-4620`: the cards open in the old table leave it first.
    body.dispatchEvent?.(new Event("bga:redraw", { bubbles: true }));
    const entry = usable.find((e) => e.preset.name === name) ?? usable[0];
    const { preset, view } = entry;
    for (const button of buttons.children) button.setAttribute("aria-pressed", String(button.getAttribute("data-view") === preset.name));
    // The columns this view shows, in the order it names them - and
    // only the ones the run actually carries, so a preset naming a
    // column an older payload lacks degrades to the columns it has
    // rather than to a wall of empty cells.
    const present = new Set(rows.flatMap(Object.keys));
    const columns = preset.columns.filter((column) => present.has(column));
    const place = (spec) => { const at = columns.indexOf(spec.key ?? spec); return at < 0 ? columns.length : at; };
    const viewHint = {
      ...hint,
      // `UX-4620`: a column this view leaves out is still read by the box: `downstream > 100` in any view.
      [COLUMNS]: (hint[COLUMNS] ?? []).filter((spec) => read.has(spec) || columns.includes(spec.key ?? spec)).map((spec) => (spec.drawn === false || columns.includes(spec.key ?? spec) ? spec : { ...spec, drawn: false, elsewhere: true }))
        // In the order the view names them.
        .sort((a, b) => place(a) - place(b)),
      [QUESTION]: preset.question ?? hint[QUESTION],
    };
    const built = buildTable("elements", view.shown, viewHint, node);
    built.table.setAttribute("data-preset", preset.name);
    if (preset.label) built.table.setAttribute("data-labelled", "");
    // `UX-366`: **the caption says how big this view is; the badge
    // says how much of it is shown**. `UX-4627`: a view of every element says neither; its name in the list does.
    const asked = !preset.label && preset.question ? `${preset.question} ` : "";
    const cut = view.total < rows.length ? `${tally(view.total)} of ${tally(rows.length)} elements` : "";
    // `UX-4627`: what a reader needs less often than the rows is one press away, so the tools are one line.
    const { tools } = built;
    const box = tools.querySelector(".table-filter");
    if (box) {
      box.setAttribute("placeholder", `Any of ${tally(rows.length)} by name: what if I change it?`);
      const rest = el("div", { class: "tools-rest", id: `more-${key}`, hidden: !opened },
        help, ...[...tools.children].filter((one) => one.matches?.(".copy-rows, .density, .top-n")));
      const more = el("button", { type: "button", class: "tools-more", "aria-expanded": String(opened), "aria-controls": rest.id,
        "aria-label": `More for this table: ${title(key)}`, title: "Copy the rows, choose how many, and what to type" }, "\u22ef");
      more.addEventListener("click", () => {
        opened = rest.hidden;
        rest.hidden = !opened;
        more.setAttribute("aria-expanded", String(opened));
      });
      tools.append(more, rest);
    }
    const others = entry === usable[0] && tools.querySelector(".top-n") && rows.filter((row) => typeof row.element_durations === "number" && !row[SAVES] && !UNPRICED.has(row)).length;
    const unpriced = rows.filter((row) => UNPRICED.has(row)).length;
    const byTime = others && carried.has(SAVES) ? el("button", { type: "button", class: "link by-time" }, "See them by time") : null;
    byTime?.addEventListener("click", () => built.table.querySelector('th[data-column="element_durations"] button')?.click());
    body.replaceChildren(...[
      tools, asked || cut ? el("p", { class: "muted" }, asked, cut) : null, built.table,
      byTime ? el("p", { class: "muted saves-nothing" }, `${plural(others, "other element")} built: making one faster saves nothing now. `,
        unpriced ? `${tally(unpriced)} more on the critical path ${unpriced === 1 ? "is" : "are"} not priced. ` : null, byTime) : null,
    ].filter(Boolean));
    body.dispatchEvent?.(new Event("bga:rows", { bubbles: true }));
  };
  select.addEventListener("change", () => draw(select.value));
  draw(usable[0].preset.name);
  // UX-334: the label points at the select rather than floating beside
  // it - `<label>` with neither `for` nor a nested control is the
  // second complaint the Issues panel raised on this page.
  const presetLabel = el("label", { class: "preset-label" }, "View: ");
  labelFor(presetLabel, select, `view-${key}`);
  slot.append(el("div", { class: "preset-bar" }, buttons, presetLabel, select), body);
  const add = (preset, figures) => {
    for (const { spec, of } of figures) {
      for (const row of rows) row[spec.key] = of(row.element) ?? null;
      hint[COLUMNS].push(spec);
      read.add(spec);
    }
    const view = applyPreset(preset, rows, payload);
    usable.push({ preset, view });
    select.append(el("option", { value: preset.name }, `${preset.label} (${tally(view.total)})`));
    const button = el("button", { type: "button", "data-view": preset.name, "aria-pressed": "false" }, preset.label);
    button.addEventListener("click", () => { select.value = preset.name; select.dispatchEvent(new Event("change", { bubbles: true })); });
    buttons.append(button);
  };
  LATER.set(select, add);
  return { node: slot, select, draw, presets: usable.map((e) => e.preset) };
}

const LATER = new WeakMap();
/** `UX-4656`: one more view of a table that is on the page, for figures that came after it: `figures` are `{ spec, of(uid) }`. */
export const addView = (select, preset, figures) => LATER.get(select)?.(preset, figures);

/** `UX-1252`: an absent value (none, an empty list or map) or a recorded zero; UX-1270: a boolean answers, never folds. */
const allClear = (value) => (value === 0 ? "zero" : value === null
  || (typeof value === "object" && Object.keys(value).length === 0) ? "absent" : null);
const CLEAR_LABEL = { absent: "Not recorded", zero: "Zero" };

/** The sweep's knee and this run's builders, as 0-based points of `sweep` (1 builder first). */
const seriesMarks = (key, name, object) => (key === "capacity_recommendation" && name === "sweep" ? [
  { at: Math.min((object.constraints ?? []).find((c) => c.name === "graph")?.allows, object.sweep?.length) - 1, role: "knee" },
  { at: object.builders - 1, role: "configured" }] : []);

export function renderPairs(key, object, hint = {}, node = undefined,
                            payload = undefined, root = undefined) {
  const direction = hint[DIRECTION];
  const list = el("dl", { class: "pairs" });
  const doors = [];
  // UX-268: the element-keyed signals leave the pair list and become
  // one table, so they are drawn once rather than six times.
  // `UX-1199`: and `leaves_detail`'s fields, which the Leaves view shows.
  const leaves = Object.entries(payload?.leaf_analysis?.leaves_detail ?? {})
    .map(([element, detail]) => ({ ...detail, element }));
  const joined = key === "elements"
    ? elementSignalTable(object, node, [...(payload?.element_join ?? []), ...leaves],
                         childNode(root, "element_join"), elementSaves(payload))
    : null;
  const merged = new Set(joined?.merged ?? []);
  // `UX-1143`: the declared answer is drawn first, as a sentence, and not again as a pair.
  const leadKey = hintsOf(node)[LEAD] ?? hint[LEAD];
  const lead = typeof object?.[leadKey] === "string" ? object[leadKey] : null;
  const rows = [];
  for (const [name, value] of Object.entries(object)) {
    if (merged.has(name) || (lead !== null && name === leadKey)) continue;
    // `UX-1150`, `UX-1156`: a lead answers its boolean group and its empty lists; the JSON view keeps them.
    if (lead !== null && (typeof value === "boolean" || value?.length === 0)) continue;
    // UX-270: the critical path is its own section, not a row inside
    // this one. It is also the one member that rendered a whole
    // `<section>` into a `<dd>` - the nesting UX-267 removed
    // everywhere else.
    // UX-201: each member resolved against *its own* schema node, not
    // guessed from its name. `deltas` was hinted at the top level and
    // still name-sniffed every member inside it.
    const child = childNode(node, name);
    // UX-343: asked only of a number. `quantityFor` complains under
    // `BGA_STRICT_HINTS` when it had to name-sniff, and asking it about
    // `attribution_hints.idle_us` - a *sentence*, keyed by the metric
    // it explains - produced eight complaints per boot about units no
    // number here needs. A guess nothing renders from is noise in the
    // one channel that is supposed to name real gaps.
    const kind = typeof value === "number" ? quantityFor(child, name) : null;
    const described = hintsOf(child).description;
    let cell;
    // UX-208: a nested array of objects is a *table*, not a JSON dump.
    // `critical_path_detail` rendered as a `<pre>` of raw JSON, so
    // nothing in it was sortable, filterable or one click from
    // investigation. Same renderer, same declarations, one level down.
    if (Array.isArray(value) && value.length
        && value.every((item) => item && typeof item === "object"
                                 && !Array.isArray(item))) {
      // `buildTable`, not `renderTable`: a cell must not contain a
      // `<section>`. This was the last of them (`UX-267`) - measured,
      // three sections still lived inside `<dd>` after the rest moved.
      if (oneRecord(value, hintsOf(child), child)) {
        const record = renderPairs(name, value[0], {}, child);
        // The `dl` alone: its `section` would be a second, stray section inside a `dd`.
        cell = [...record.children].find((n) => String(n.tagName).toUpperCase() === "DL");
        // Its `?` door with it: a described record's sentences are otherwise unreachable.
        const door = cell?.previousElementSibling;
        if (door?.classList?.contains("describe")) cell = [door, cell];
      } else {
        const built = buildTable(name, value, hintsOf(child), child);
        cell = el("div", { class: "map-table", "data-bounded": "map" },
                  built.tools, built.table);
      }
    } else if (value !== null && typeof value === "object") {
      cell = renderStructured(name, value, { ...hintsOf(child), marks: seriesMarks(key, name, object) }, child, 0,
                              `${key}.${name}`);
    } else if (typeof value === "number" && direction) {
      // A signed change, coloured by what the schema says "better" is,
      // without this file knowing which metric it is looking at.
      const better = direction === "lower_is_better" ? value < 0 : value > 0;
      const way = value === 0 ? "" : better ? "better" : "worse";
      // `UX-305` (styleguide §4.4): the *value* stays ink and the tone
      // moves to a marker beside it. Colouring the number was the
      // rule's own example of what not to do, and the marker is also
      // §4.3's non-colour channel - `UX-212`'s triangles, which is the
      // vocabulary the trend and the history already use.
      cell = el("span", {
        class: `num delta ${way}`, "data-raw": String(value),
      }, way ? el("span", { class: "delta-mark", "data-direction": way,
                            "aria-hidden": "true" },
                  better ? "\u25be" : "\u25b4") : null,
         `${value > 0 ? "+" : ""}${quantity(value, kind)}`);
    } else if (typeof value === "number") {
      cell = el("span", { class: "num", "data-raw": String(value) },
                quantity(value, kind));
    } else if (typeof value === "string") {
      cell = renderText(name, value, hintsOf(child)[KEY_PATH] ? pathTrail(root, value) : null);
    } else {
      cell = el("span", { "data-raw": value === null ? "" : String(value) },
                plainValue(value));
    }
    // UX-201: the schema's own `description` is the sentence - the "why
    // does this number matter" answer sourced from the contract, and
    // thence the spec, rather than from prose written beside the
    // renderer where it would drift.
    //
    // UX-317 (§2b.3): and it has a door a reader can see.
    // `UX-391`: a task uid is an identity, not a label - the map says
    // which it is, `data-key` keeps the composite, and the reader sees
    // the element with a muted qualifier.
    const shown = keyAsShown(name, hint);
    const { term, describe } = describedTerm(
      shown ? shown.element : name, described, {}, hintsOf(child)[INLINE],
      kind, shown ? true : dataKeyed(node, name));
    doors.push(describe);
    // `UX-1151`: JSON Schema's own `title` names a field its key would name like another.
    const named = node?.properties?.[name]?.title;
    if (!shown && typeof named === "string") term.textContent = named;
    if (shown) {
      term.setAttribute?.("data-key", name);
      if (shown.qualifier) term.append(
        el("span", { class: "task-qualifier muted" }, ` ${shown.qualifier}`));
    }
    // `UX-390`: and the run's own advice for this bucket, on its row,
    // beside the schema's sentence rather than instead of it.
    const advice = adviceFor(payload, hint, name);
    // A share answers its block (`hit_share`) or checks it (`reconciliation_error_share`): never folded.
    rows.push({ term, describe, empty: !advice && !direction && kind !== "share" && allClear(value),
                dd: el("dd", {}, cell, describe, advice ? el("p", { class: "run-advice" }, advice) : null) });
  }
  // `UX-1252` (styleguide §6e.12): a block's absent values are one sentence and its zeros another, each at its first one's place; JSON keeps each.
  for (const row of rows) {
    const run = rows.filter((r) => r.empty && r.empty === row.empty);
    if (run.length < 2 || !row.empty) { list.append(row.term, row.dd); continue; }
    if (row !== run[0]) continue;
    list.append(el("dt", { "data-none": run.map((r) => r.term.getAttribute("data-key")).join(" "),
                           "data-group": row.empty }, CLEAR_LABEL[row.empty]),
                el("dd", {}, ...run.map(({ term }, at) => el("span", {
                  "data-key": term.getAttribute("data-key"), "data-described": term.getAttribute("data-described"),
                  title: term.getAttribute("title") }, `${term.textContent}${at < run.length - 1 ? ", " : "."}`)),
                   // Opened, each sentence is its own line, labelled by CSS so the word count does not grow.
                   ...run.map(({ term, describe }) => (describe?.setAttribute("data-label", term.textContent), describe))));
  }
  const door = attachBlockDoor(list, doors);
  const parts = [sectionHead(key, hint)];
  if (lead !== null) parts.push(el("p", { class: "section-lead", "data-lead": leadKey }, lead));
  if (joined) {
    // One row per element, before the scalars - it is the thing a
    // reader came for, and `UX-261` put the same argument to the
    // decision block.
    //
    // UX-289: as the *view* the reader asked for, where the schema
    // declares views over it. The unfiltered union is still one of
    // them ("All elements"), so nothing became unreachable - it stopped
    // being the only thing on offer.
    // `UX-829` (styleguide §1b): `fan_in[uid].direct` draws no column; the lead names the filter keys that read it.
    const help = joined.hint[COLUMNS].find((spec) => spec.help)?.help;
    // A filter token is typed as written: drawn as itself, not a label.
    const leadText = [`One row per element, joined from ${joined.merged.length} signals`, help ? "; " : "",
      ...(help ?? "").split(/(\w+:X)/).map((part, i) => (i % 2 ? el("code", { "data-raw": part }, part) : part)), "."];
    const views = presetTable("elements", joined.rows, hint[PRESETS],
                              joined.hint, node, payload, el("p", { class: "muted" }, leadText));
    if (views) {
      parts.push(el("div", { class: "map-table", "data-bounded": "map",
                             "data-joined": joined.merged.join(",") },
                    views.node));
    } else {
      const { table, tools } = buildTable("elements", joined.rows,
                                          joined.hint, node);
      parts.push(el("div", { class: "map-table", "data-bounded": "map",
                             "data-joined": joined.merged.join(",") },
                    el("p", { class: "muted" }, leadText),
                    tools, table));
    }
  }
  // `UX-419`: a map grows with the payload too, and had no bound at all.
  const bound = boundPairs(list, TABLE_OPENS_BOUNDED_ABOVE);
  // `UX-4656`: what ranks the elements is a view of their table, and the row under it.
  if (!joined) parts.push(door, list, bound);
  return el("section", { "data-section": key, "data-rail": heading(key, hint).rail },
                        ...parts);
}

//: `UX-4631`: what a program is, for a reader who does not build compilers; a name not listed is said as it is.
const PROGRAMS = {
  cc1: "C compiler", cc1plus: "C++ compiler", lto1: "link-time optimization", rustc: "Rust compiler", clang: "C and C++ compiler", "clang++": "C++ compiler",
  as: "assembler", ld: "linker", "ld.bfd": "linker", "ld.gold": "linker", "ld.lld": "linker", collect2: "linker driver", javac: "Java compiler", go: "Go tool",
};
export const programIs = (binary) => (Object.hasOwn(PROGRAMS, binary) ? PROGRAMS[binary] : null);

/** `UX-4634`: the graph by depth over every dependency: how many elements each level has, how many were built, whether the critical path stands on it. */
export function graphLevels(payload) {
  const depth = Object.entries(payload?.elements?.unweighted_depth ?? {}), ran = payload?.[TASK_DURATIONS];
  // An element that was only fetched, or whose build failed or was cut, has a duration too.
  const broke = (payload?.violations ?? []).flatMap((row) => [...row?.failed_elements ?? [], ...row?.cut_elements ?? []]);
  const built = new Set(Object.keys(ran ?? {}).map((key) => key.split("|")).filter(([uid, kind]) => kind === "BUILD" && !broke.includes(uid)).map(([uid]) => uid));
  if (!depth.length) return null;
  const levels = [];
  for (const [uid, at] of depth) {
    while (levels.length <= at) levels.push({ all: 0, built: 0, path: false });
    levels[at].all += 1;
    if (built.has(uid)) levels[at].built += 1;
  }
  for (const row of payload.critical_path_detail ?? []) {
    const at = payload.elements.unweighted_depth[row.element_uid];
    if (at !== undefined) levels[at].path = true;
  }
  return levels;
}

//: Fewer levels than this are said in the sentence; more than `LEVEL_BARS` share a bar, which shows the widest of them.
const LEVELS_DRAWN = 8, LEVEL_BARS = 120;
export function drawLevels(payload) {
  const levels = graphLevels(payload);
  if (!levels || levels.length < LEVELS_DRAWN) return null;
  const per = Math.ceil(levels.length / LEVEL_BARS), most = Math.max(...levels.map((one) => one.all));
  const bars = [];
  for (let at = 0; at < levels.length; at += per) {
    const held = levels.slice(at, at + per), widest = held.reduce((a, b) => (b.all > a.all ? b : a));
    const bar = el("span", { "data-level": at + 1, "data-all": widest.all, "data-built": widest.built, "data-on-path": held.some((one) => one.path) ? "true" : null });
    bar.style.setProperty("--all", String(widest.all / most));
    bar.style.setProperty("--built", String(widest.built / most));
    bars.push(bar);
  }
  const all = levels.reduce((sum, one) => sum + one.all, 0), made = levels.reduce((sum, one) => sum + one.built, 0);
  const key = (kind, text) => el("li", { "data-kind": kind }, text);
  return el("figure", { class: "levels" }, el("div", { class: "levels-plot", "aria-hidden": "true" }, bars),
    el("div", { class: "levels-ends muted" }, el("span", {}, "depends on nothing"), el("span", {}, `level ${tally(levels.length)}`)),
    el("ul", { class: "levels-key" }, made ? key("built", `${tally(made)} built`) : null, all > made ? key("rest", `${tally(all - made)} with no finished build recorded`) : null,
      levels.some((one) => one.path) ? key("path", "the critical path") : null, per > 1 ? key("per", `a bar is ${per} levels, as wide as the widest of them`) : null));
}

/** `UX-4635`: what was checked of this run and what to watch for, one a row. */
export function trustChecks(payload) {
  const { task_coverage: timed, task_count: tasks, hard_gates: gates, failed_task_count: failed, run_identity_available: named, run_mode: mode, critical_path_cached: reused } = payload?.confidence ?? {};
  const rows = [], say = (good, text, detail) => rows.push(el("li", { "data-good": String(good) }, el("span", { class: "mark", role: "img", "aria-label": good ? "Good" : "Watch for" }),
    el("span", {}, text), el("span", { class: "muted" }, detail ?? "")));
  if (typeof timed === "number") {
    const { tasks_compared: compared, tasks_shorter_than_bst: short, worst_shortfall_us: worst } = payload.timestamp_agreement ?? {};
    say(timed === 1, timed === 1 && tasks ? `${tasks === 1 ? "The one recorded task was" : `All ${tally(tasks)} recorded tasks were`} timed` : `${quantity(timed, "share")} of recorded tasks were timed`,
      typeof compared !== "number" || typeof short !== "number" ? null : short ? `BuildStream's own clock reads longer on ${tally(short)}${worst ? `, by ${quantity(Math.abs(worst), "duration_us")} at most` : ""}`
        : `BuildStream's own clock never reads longer${compared < tasks ? ` on the ${tally(compared)} compared` : ""}`);
  }
  const { measured_processes: read, unmeasured_processes: lost } = payload?.cpu_time ?? {};
  if (typeof read === "number" && typeof lost === "number" && read + lost > 0) {
    say(read / (read + lost) >= 0.9, `CPU was read for ${quantity(read / (read + lost), "share")} of recorded processes`, `${tally(read)} of ${tally(read + lost)}`);
  } else if (!payload?.plane2_coverage) say(false, "Nothing was read inside the elements", payload?.plane2_absence ?? "This run has no Plane 2, so no program is named");
  const passed = Object.values(gates ?? {}), good = passed.filter(Boolean).length, { apart, unfit, stopped } = doubts(payload);
  if (passed.length) {
    say(good === passed.length && !apart, good < passed.length || apart ? "The records contradict each other" : "The records agree with each other",
      `${tally(good)} of ${plural(passed.length, "check")} passed${apart ? `, ${plural(apart, "contradiction")} found` : ""}${named === false ? "; no run id to compare" : ""}`);
  }
  if (unfit) say(false, "The machine did not fit the work", `${plural(unfit, "warning")}`);
  if (failed > 0) say(false, `${plural(failed, "task")} failed`, "What depends on them may be missing");
  else if (stopped) say(false, "The build did not finish", "What it had not reached is not here");
  if (mode === "incremental") {
    say(false, "It was not a full build", reused?.length ? `${plural(reused.length, "element")} of the critical path came from the cache; a clean build makes ${reused.length === 1 ? "it" : "them"} too`
      : "Some elements came from the cache; a clean build makes them too");
  } else if (mode === "unknown") say(false, "Whether it was a full build is not recorded");
  const { joined_elements: inside, plane2_elements: seen } = payload?.element_join_coverage ?? {}, { element_count: brief, epsilon_us: grid } = payload?.duration_resolution ?? {};
  const built = payload?.cache?.built_elements;
  if (seen > 0 && typeof inside === "number") {
    say(!(built > inside), `Programs were read inside ${plural(inside, "element")}`, built > inside ? `${tally(built)} were built; the others ran none, or none that could be read` : null);
  }
  if (brief > 0) say(false, `${plural(brief, "element")} took less than the clock can tell`, `Under half of ${quantity(grid, "duration_us")}, so ${brief === 1 ? "it reads" : "they read"} as zero`);
  return rows.length ? el("div", { class: "trust" }, el("ul", { class: "checks" }, rows)) : null;
}
