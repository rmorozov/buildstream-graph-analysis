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
import { chapters } from "./chapters.js";
import { commandLine } from "./controls.js";
import { renderProvenance } from "./decision.js";
import { GRADE_EXHIBIT, SERIES_MIN_POINTS, decomposition, interval, lanes, strip } from "./drawings.js";
import { resolvePath } from "./element.js";
import { COLUMNS, DECOMPOSITION, DISTRIBUTION, INLINE, INTERVAL, KEYED_BY, KEYED_BY_BINARY, KEYED_BY_TASK_UID, QUANTITY, SERIES, SEVERITY, attachBlockDoor, bytes, childNode, cssId, describedTerm, el, guessQuantity, heading, hintsOf, keyAsShown, linkNames, elementLink, quantity, quantityFor, readerLabel, sectionHead, spoken, taskUid, TERMS, tally, title } from "./format.js";
import { matches } from "./nav.js";
import { handOff } from "./perfetto.js";
import { duration, elementAnchor, findingAnchor, plainValue, served } from "./primitives.js";
import { NO_PROCESSES, NO_PROCESS_ROWS, byId, copyButton, lacksProcesses } from "./questions.js";
import { recordSource } from "./rawjson.js";
import { CONTROLS, classify } from "./shapes.js";
import { ARRAY_INLINE_ITEMS, CELL_NEST_LIMIT, LIFTED_SECTION, OBJECT_INLINE_FIELDS, TABLE_OPENS_BOUNDED_ABOVE, drawnRecord, filterSection, foldedList, liftedCriticalPath, mapTable, oneRecord, renderStructured, renderTable } from "./structured.js";
import { drawLevels, graphLevels, programIs, programRows, renderPairs, taskSignalTable, trustChecks } from "./pairs.js";
import { boundCards, columnCells, copy, plural } from "./tables.js";
import { investigationsFor } from "./trace_context.js";
import { joinHash } from "./viewstate.js";
import { INCOMPLETE, PLANE2_NOT_CAPTURED, renderEvidence }
  from "./views.js";

/**
 * `UX-204`: each finding carries a button that knows *why* it is
 * sending you to Perfetto.
 *
 * `investigate` is passed in rather than reached for, and it is only
 * passed when the run has a timeline behind it - `UX-194`'s dead-button
 * rule. No timeline, no buttons, rather than a row of controls that
 * error.
 */
export const EVIDENCE_SHOWN = 4;

/**
 * `UX-217`: the numbers a finding was drawn from.
 *
 * Every finding has carried a structured `evidence` dict since the
 * findings became data, and `renderFindings` read `id`, `severity`,
 * `title`, `detail` and `elements` and dropped it. So the page showed
 * the conclusion and hid the measurements it rests on.
 *
 * `node` is the schema's `evidence` node, so a key renders in its
 * declared unit and a key nobody declared renders raw - `UX-201`'s
 * rule one level deeper, and the reason a new finding's evidence
 * formats correctly with no change here. A value that is not a scalar
 * (`rows`, `steps`, `constraints` - the arrays a finding builds its
 * sentence from) is a table in its own right and is left to the
 * section that already draws it.
 */
export function renderFindingEvidence(evidence, node = undefined, said = new Set()) {
  // `UX-1146`: a sentence the card's detail already printed is not evidence twice.
  const scalars = Object.entries(evidence ?? {}).filter(
    ([, value]) => (value === null || typeof value !== "object")
      && !(typeof value === "string" && said.has(value.trim())));
  if (!scalars.length) return null;

  const list = el("dl", { class: "pairs evidence" });
  const doors = [];
  for (const [key, value] of scalars) {
    const kind = quantityFor(childNode(node, key), key);
    // UX-317 (§2b.3): the same marker here. The mechanism is generic -
    // any described value, anywhere - and this list is one of the three
    // places a `<dt>` is built.
    const { term, describe } = describedTerm(
      key, hintsOf(childNode(node, key)).description, {},
      hintsOf(childNode(node, key))[INLINE], kind);
    doors.push(describe);
    list.append(
      term,
      el("dd", { class: typeof value === "number" ? "num" : null,
                 "data-field": key,
                 "data-raw": value === null ? "" : String(value) },
         typeof value === "number" ? quantity(value, kind)
           : readerLabel(plainValue(value)),
         describe));
  }
  const door = attachBlockDoor(list, doors);
  if (scalars.length <= EVIDENCE_SHOWN) return [door, list];
  // UX-209's fold, for the same reason: the evidence is the point, and
  // eight rows of it above the next finding is a wall.
  //
  // `UX-359`: and it announces its depth, like every other value fold
  // (§3a.1). It did not, because it is built by hand here rather than
  // by `renderStructured`, and it only appears on a finding with more
  // than `EVIDENCE_SHOWN` scalars - which only the Plane 2 half of
  // `macro_micro` has, and every guard's `copytree` was dropping it.
  const rows = scalars.length;
  return el("details", { class: "evidence-fold", "data-fold": "evidence",
                         "data-levels": "1", "data-rows": String(rows) },
            el("summary", {},
               `Evidence · 1 level, ${plural(rows, "row")}`),
            door, list);
}

// UX-1249: detail rows that differ only in the one element each names are one row naming them all.
function mergeRows(lines, uids) {
  const out = [], at = new Map();
  for (const line of lines) {
    const own = uids.filter((uid) => uid && new RegExp(
      `(?<![\\w./-])${uid.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w/-])`).test(line));
    const rest = own.length === 1 ? line.replace(own[0], "\u0000").replace(/\s+/g, " ").trim() : null;
    if (rest !== null && at.has(rest)) at.get(rest).names.push(own[0]);
    else if (rest !== null) out.push(at.set(rest, { line, rest, names: [own[0]] }).get(rest));
    else out.push({ line });
  }
  return out.map((row) => (row.names?.length > 1 ? row.rest.replace("\u0000", row.names.join(", ")) : row.line));
}

// UX-1256's `step`, below its sentence on the row: the shared command control (UX-1271, §1d), or why there is none.
function renderStep(step) {
  if (step?.text) return step.command ? el("p", { class: "step step-command" }, ...commandLine(step.command, { copy })) : null;
  return step?.why_none ? el("p", { class: "step muted" }, `No step: ${step.why_none}`) : null;
}

//: `UX-4633`: past this many the findings stand in their chapters.
const FINDINGS_OPEN = 5;

//: `UX-4633`: the chapter whose question each finding answers; one this page has not met is about what the run can be trusted for.
export const ANSWERS_IN = {
  time: ["time-concentration", "joint-saving", "latent-heavies", "pruning-edge", "criticality", "slot-saving-ranking", "unread-gating-chain",
    "execution-bound", "wait-category", "cache-hit-ratio", "cache-capacity", "cache-transfer-cost", "cache-trend-regression", "recc-cache-worth", "recc-compiled-elsewhere", "junction-cache-gap", "artifact-weight"],
  machine: ["jobs-starved", "jobs-serial", "jobs-waiting", "jobs-on-files", "serial-stretch", "below-granted-width", "costliest-binary", "configure-share",
    "configure-tax", "cpu-stolen", "disk-wait", "host-saturated", "pool-escape", "certified-headroom", "builders-starve-chain", "memory-envelope", "slot-memory",
    "swap-observed", "capacity-recommendation", "remote-execution-whatif", "efficiency-score"],
  change: ["blast-radius-reach", "blast-radius-ranking", "blast-radius-foundation", "blast-radius-structural", "shared-source-blast", "upstream-exposure",
    "foundation-candidates", "split-by-co-change", "split-candidate"],
  elements: ["chain-graph", "mesh-graph", "graph-width", "fan-in-ranking", "fan-in-foundation", "fan-in-structural", "consolidate-by-co-change",
    "merge-candidate", "merge-not-indicated"],
  believe: ["run-mode-incremental", "build-failed", "failed-task-time", "confidence", "native-finding-on-every-element"],
};
const ABOUT = { change: "a change", time: "the time", machine: "the machine", elements: "the graph", believe: "this run" };
const answersIn = (id) => Object.keys(ANSWERS_IN).find((chapter) => ANSWERS_IN[chapter].includes(id)) ?? "believe";

/** `UX-4633`: a long list of findings leaves the first page: each stands in the chapter whose question it answers, worst first. */
export function seatFindings(root) {
  const whole = root.querySelector?.('section[data-section="findings"]');
  const cards = [...(whole?.children ?? [])].filter((node) => node.className === "finding");
  if (cards.length <= FINDINGS_OPEN) return;
  const seats = new Map();
  let seat = null;
  for (const card of cards) {
    // A note stands with the card it is on.
    if (!card.getAttribute("data-note-of") || !seat) seat = answersIn(card.getAttribute("data-finding-id"));
    if (!seats.has(seat)) seats.set(seat, []);
    seats.get(seat).push(card);
  }
  for (const [chapter, held] of seats) {
    const severity = held[0].getAttribute("data-severity");
    const alike = /^(critical|high)$/.test(severity) ? held.filter((card) => card.getAttribute("data-severity") === severity).length : 1;
    const section = el("section", { "data-section": `findings-${chapter}`, "data-severity": severity, "data-findings": held.length,
      "data-worst": `${alike > 1 ? `${alike} ` : ""}${severity}` },
    el("h2", {}, `Findings on ${ABOUT[chapter]} (${held.length})`),
    el("p", { class: "section-answer", "data-role": "section-answer" }, el("span", { class: "badge" }, title(severity)), ` ${held[0]._title}`), ...held);
    // UX-921: a card past the bound is a shell until its row opens.
    const write = (all) => held.forEach((card) => { if (all || !card.hidden) card._hydrate?.(); });
    section.addEventListener?.("toggle", () => write(false), true);
    // `UX-413`: bounded as the list was; Show all writes the rest.
    boundCards(section, "article.finding", TABLE_OPENS_BOUNDED_ABOVE, "finding")
      ?.querySelector("button")?.addEventListener("click", () => write(true));
    // `#findings`, in a link kept from before, lands on the worst of them.
    if (chapter === [...seats.keys()][0]) section.children[0].append(el("span", { id: "findings" }));
    root.append(recordSource(section, held.map((card) => card._finding)));
  }
  whole.remove();
}

// UX-1249: an Info finding with no step, its notes with it, folds under "Also noted".
const noted = (finding) => String(finding.severity ?? "info").toLowerCase() === "info"
  && !finding.step?.text;

export function renderFindings(findings, investigate = null, node = undefined,
                               root = undefined, payload = undefined) {
  const section = el("section", { "data-section": "findings" },
    el("h2", {}, `Findings (${findings.length})`));
  const evidenceNode = childNode(node?.items, "evidence");
  const bound = TABLE_OPENS_BOUNDED_ABOVE;
  const said = new Set();
  let ranked = null;
  // `UX-1156`: a detail line `attribution` draws as its bucket's advice is said there.
  const advised = Object.values(payload?.attribution_hints ?? {});
  const groups = [];
  for (const finding of findings) {
    if (finding.indent && groups.length) groups.at(-1).push(finding);
    else groups.push([finding]);
  }
  const quiet = groups.filter((group) => group.every(noted));
  const ordered = [...groups.filter((group) => !group.every(noted)), ...quiet].flat();
  const grouped = findings.length > FINDINGS_OPEN;
  const folded = new Set(grouped ? [] : quiet.flat());
  const also = folded.size
    ? el("details", { class: "also-noted", "data-fold": "also-noted" },
         el("summary", {}, `Also noted · ${folded.size}`))
    : null;
  ordered.forEach((finding, index) => {
    const severity = String(finding.severity ?? "info").toLowerCase();
    // UX-1148: an indented finding is a note on the card above, not a rank of its own.
    const noteOf = finding.indent && ranked ? ranked : null;
    if (!noteOf) ranked = finding.id ?? "";
    // UX-1149: the detail line leads with its sentence, not an arrow.
    const detail = (Array.isArray(finding.detail)
      ? finding.detail : (finding.detail ? [finding.detail] : []))
      .map((line) => String(line).replace(/^\s*->\s*/, ""));
    const article = el("article",
      { class: "finding", id: findingAnchor(finding.id), "data-severity": severity,
        "data-finding-id": finding.id ?? "", "data-note-of": noteOf });
    // UX-4484: a finding is a row, and its step is on it; the body opens. A noted one is behind a fold already.
    const row = !folded.has(finding);
    const head = el(row ? "span" : "p", { class: "title" },
      el("span", { class: "badge" }, title(severity)), finding.title ?? finding.id ?? "");
    const step = finding.step?.text;
    const body = row
      ? el("details", { class: "finding-row", "data-fold": "finding" },
           el("summary", {}, head, step ? el("span", { class: "step-line muted" }, `Next: ${step}`) : null))
      : article;
    article._title = finding.title ?? finding.id ?? "";
    article._finding = finding;
    if (row) article.append(body); else article.append(head);
    // `UX-1143`: a section on this page draws the evidence, so the card links there instead.
    const drawnIn = finding.section && payload?.[finding.section]
      ? finding.section : null;
    // UX-921: `_hydrate` appends the rest once; a second call no-ops.
    article._hydrate = () => {
      // UX-1136: native `append` prints a null child as the text "null"; `el` skips it.
      const named = new Set();
      const linkable = finding.elements?.length > bound ? [] : (finding.elements ?? []);
      const lines = mergeRows((drawnIn ? [] : detail).filter((line) => !advised.includes(line)), linkable)
        .map((line) => el("p", { class: "detail muted" }, ...linkNames(line, linkable, named)));
      const step = renderStep(finding.step);
      const unnamed = linkable.filter((uid) => !named.has(uid));
      body.append(...[
        ...lines,
        drawnIn
          ? el("p", { class: "section-link" }, "The evidence: ",
               el("a", { href: `#${drawnIn}`, "data-section-link": drawnIn },
                  heading(drawnIn, hintsOf(childNode(root, drawnIn))).label))
          : null,
        // UX-216: a finding names elements; each is a link to that
        // element's own section, and carries `data-element` so the
        // cross-reference finds this finding from the other direction.
        // `UX-1053` (§3k, element list): past the table bound, §1's list.
        // Review (#297): the bounded list keeps each shown name a link.
        finding.elements?.length > bound
          ? foldedList("elements", finding.elements, elementLink)
          : unnamed.length
          ? el("p", { class: "muted" },
              ...unnamed.flatMap((uid, i) => [i ? ", " : "", elementLink(uid)]))
          : null,
        step,
        // `UX-1157`: the door and its list are two children, so spread.
        ...[drawnIn ? null : renderFindingEvidence(finding.evidence, evidenceNode,
                                                   new Set(detail.map((line) => line.trim())))].flat(),
        // UX-229: the chain behind this finding, from the published
        // record. `views.js` draws it, so the decision panel and every
        // finding show one shape.
        renderProvenance(finding.provenance),
        investigate ? investigateButton(finding, investigate, said) : null,
        // UX-224: the finding as something you can paste. The text is
        // `findings[].copy_text`, rendered in the pipeline - this button
        // copies a published string and does not word anything, which
        // is the only way one renderer can serve both a Python CI
        // comment and a JavaScript page. Absent, not empty, on a
        // payload that does not carry it.
        finding.copy_text
          ? copyButton(el, finding.copy_text, {}, "finding", finding.title)
          : null,
      ].filter((child) => child !== null && child !== undefined));
      article.querySelector?.(".describe")?.setAttribute("aria-label",
        `What these mean: ${spoken(finding.title)}`);
      article._hydrate = null;
    };
    if (index < bound) article._hydrate();
    (folded.has(finding) ? also : section).append(article);
  });
  if (grouped) return section;
  if (also) section.append(also);
  //: `UX-413`: cards are bounded like rows - see `boundCards`.
  const control = boundCards(section, "article.finding", bound, "finding");
  // UX-921: Show all hydrates every shell too - already-hydrated cards
  // no-op, `_hydrate` having cleared itself.
  control?.querySelector("button")?.addEventListener("click",
    () => section.querySelectorAll("article.finding").forEach((a) => a._hydrate?.()));
  return section;
}

/**
 * The button, and the paste it leaves behind.
 *
 * `UX-204`'s always-works floor: Perfetto's deep-link API takes a trace
 * and a title, and has no documented way to preload the Query pane -
 * so the query is not faked into the URL, it is put one paste away. The
 * button reveals it whether the handoff succeeds or not, because a
 * blocked pop-up is exactly when the reader needs the SQL most.
 */
export function investigateButton(finding, investigate, said = new Set()) {
  const contexts = investigationsFor(finding);
  const context = contexts[0];
  if (!context) return null;
  const wrapper = el("div", { class: "investigate",
                              "data-query-id": context.queryId,
                              "data-element": context.element ?? "" });
  // UX-1155: named for what it investigates.
  const button = el("button", { type: "button", "aria-label":
    `Investigate in Perfetto: ${spoken(context.element || finding.title)}` }, "Investigate in Perfetto");
  // `UX-448`: one paste per grain the claim offers, not one button
  // per grain. The handoff opens one trace into one tab whichever
  // question the reader came with, so a second button would send the
  // same trace twice; a second paste is the second question, which is
  // the thing that actually differs. Labelled only where there is more
  // than one - a lone `<pre>` needs no heading saying which of one it
  // is (`UX-371`, the page's repeated text).
  //
  // `hidden` through `el` lands as a *property* (it is not a
  // `data-` attribute), so it is cleared as one: `removeAttribute`
  // would not touch it, and the paste would never appear.
  const pastes = contexts.map((entry) => el(
    "pre", { class: "query", hidden: "until-found", "data-query-id": entry.queryId },
    contexts.length > 1
      ? el("span", { class: "muted query-grain" }, byId(entry.queryId)?.title
                                                   ?? entry.queryId)
      : null,
    el("code", {}, entry.sql)));
  const status = el("span", { class: "muted handoff" });
  button.addEventListener("click", () => {
    // No `await` before the handoff: the click's transient activation
    // is what opens the tab (`UX-198`), and it is gone by the time one
    // resolves.
    for (const node of pastes) node.hidden = false;
    const sent = investigate(context);
    status.textContent = pastes.length > 1
      ? "opening ui.perfetto.dev — the queries are below…"
      : "opening ui.perfetto.dev — the query is below…";
    Promise.resolve(sent).then(
      ({ bytes } = {}) => {
        const noun = pastes.length > 1 ? "queries" : "query";
        status.textContent = bytes
          ? `sent ${(bytes / 1024).toFixed(1)} KiB — paste the ${noun} below`
          : `paste the ${noun} below`;
      },
      (error) => { status.textContent = String(error.message ?? error); });
  });
  // `UX-2936`: said before the click, which leaves the page.
  const planes = document.body?.getAttribute?.("data-trace-planes")?.split(" ");
  const empty = contexts.filter((entry) => lacksProcesses(byId(entry.queryId), planes));
  if (empty.length) button.setAttribute("title", NO_PROCESSES);
  // One list says it once (`said`); every button keeps the whole sentence as its title.
  const needs = (empty.length && contexts.length > empty.length ? `${byId(empty[0].queryId)?.title}: ` : "") + NO_PROCESS_ROWS;
  const warning = empty.length && !said.has(needs)
    ? el("span", { class: "muted query-needs", "data-needs": "processes", title: NO_PROCESSES }, needs) : null;
  if (warning) said.add(needs);
  wrapper.append(button, ...(warning ? [warning] : []), status, ...pastes);
  return wrapper;
}

// UX-201: the enum decides, and the prose is a fallback for payloads
// written before `verdict_kind` existed. The viewer used to
// string-match the *sentence* - so rewording "improved" would have
// silently restyled the banner, and a `compare/v1` that changed its
// wording was a rendering change nobody would have called one.
const VERDICT_CLASS = {
  improved: "good",
  regressed: "refused",
  not_comparable: "refused",
  no_significant_change: "",
  within_observed_range: "warn",
};

export function verdictClass(text, kind) {
  if (kind && kind in VERDICT_CLASS) return VERDICT_CLASS[kind];
  const value = String(text).toLowerCase();
  if (value.includes("not comparable") || value.includes("regress")) return "refused";
  if (value.includes("improve")) return "good";
  if (value.includes("no significant")) return "";
  return "warn";
}

export function renderVerdict(payload) {
  // Refusals get visual weight because they are the answer, not an
  // error: `UX-156`/`UX-185`'s incomplete runs and `UX-186`'s
  // cross-host pairs are all "bga will not judge this, and here is
  // why".
  const banner = [];
  if (payload.verdict) {
    banner.push(el("div", {
      class: `verdict ${verdictClass(payload.verdict, payload.verdict_kind)}`,
      "data-verdict": String(payload.verdict),
      "data-verdict-kind": payload.verdict_kind ?? null },
      el("h2", {}, "Verdict"), el("p", {}, String(payload.verdict))));
  }
  const outcome = payload.run_instance?.incomplete_reason
    ?? payload.run_instance?.build_outcome?.incomplete_reason;
  if (outcome) {
    // UX-207: the *one* place a refusal is drawn. `renderEvidence` drew
    // a second banner with the same claim in different words - measured
    // at two `data-incomplete` nodes on an interrupted fixture - and the
    // header is also the part a reader may have collapsed, which is the
    // worst place to keep the one sentence they must not miss.
    //
    // The wording comes from `INCOMPLETE`, which is where UX-202 put the
    // three sentences and where the guard against `RunContext`'s reasons
    // still points.
    banner.push(el("div", { class: "verdict refused",
                            "data-incomplete": outcome },
      el("h2", {}, `This run is ${outcome}`),
      el("p", { class: "muted" },
        INCOMPLETE[outcome] ?? "Durations from a run that did not finish "
                               + "are not measurements.")));
  }
  if (payload.comparability_warning) {
    banner.push(el("div", { class: "verdict warn", "data-warning": "1" },
      el("h2", {}, "Comparability"),
      el("p", {}, String(payload.comparability_warning))));
  }
  return banner;
}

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
  // lands in the decision panel's slot (`decision.js`'s `readerLead`).
  // A table repeating the same five labels 411px below the picker was
  // the same five sentences twice.
  readers: "the header's reader picker (`decision.js`'s "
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
  build_over_time: "the decision panel's picture (`decision.js`'s `renderOverTime`), "
    + "whose table holds the critical path's builds and both series' value as each began",
  next_steps: "the decision panel's numbered list under \"What should I "
    + "run next?\" (`decision.js`), which the rail links as the decision "
    + "entry's sub-entry - a section whose whole body was a link to it "
    + "was the same answer twice",
};

//: `UX-1146`: the same rule one level down - a field a section does not
//: repeat, and where it is drawn instead. The JSON door keeps it.
export const FIELDS_DRAWN_ELSEWHERE = {
  headline: {
    sentence: "the decision panel's lead sentence (`decision.js`'s "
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

/** `UX-1254`: each row a published value and a link to the section it was read off. */
function sizingCard(value, hint) {
  const row = (field, said, src) => el("li", { "data-field": field }, said, src ? " \u2014 " : null,
    src ? el("a", { href: `#${src}`, "data-section-link": src }, title(src)) : null);
  const { builders: b = {}, cores: c, memory: m } = value;
  const of = (n, text) => (typeof n === "number" ? text.replace("#", tally(n)) : null);
  // UX-1274: a ceiling at the sweep's top is where the range stopped, not a knee.
  const edge = typeof b.swept_to === "number" && b.graph_ceiling >= b.swept_to;
  return el("section", { "data-section": "agent_sizing", "data-rail": heading("agent_sizing", hint).rail },
    sectionHead("agent_sizing", hint), el("ul", {},
    row("builders", "Builders: " + [of(b.recommended, "# recommended"), of(b.graph_ceiling, edge ? "no knee within #" : "the graph allows #"),
      of(b.observed, "this run had #")].filter(Boolean).join("; "), b.source),
    c ? row("cores", `Cores: ${c.average.toFixed(2)}${typeof c.host === "number" ? ` of ${tally(c.host)}` : ""} busy on average`, c.source) : null,
    c?.peak_source ? row("cores_peak", `Cores: ${c.peak.toFixed(2)} busy at p95`, c.peak_source) : null,
    // UX-1272: an element's envelope peak is a ceiling; one process's peak times builders bounds nothing.
    m ? row("memory", m.bound === "upper"
      ? `Memory: at most ${bytes(m.bytes)}, if all ${tally(m.builders)} builders peak together at `
        + `${bytes(m.per_element_bytes)} (memory envelope)`
      : `Memory: ${tally(m.builders)} builders × the largest single process (${bytes(m.per_element_bytes)}) = `
        + `${bytes(m.bytes)}; not a bound: an element ran several processes at once and their summed memory `
        + `was not recorded`, m.source) : null),
    // The recommendation's caveat is drawn once, in the section the builders row links.
    value.absence ? el("p", { class: "empty-population" }, value.absence) : null);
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

const many = (n, noun, plural = `${noun}s`) =>
  `${n.toLocaleString("en-US")} ${n === 1 ? noun : plural}`;

// `UX-2440`: casd and fuse burn CPU outside every element's tree; unread is said as a bound, unmeasured as such.
function sandboxDaemonsSentence(daemons, more = " more") {
  const who = "BuildStream's sandbox daemons (buildbox-fuse serves each sandbox's files, buildbox-casd the cache)";
  const spent = daemons?.cpu_us, unread = daemons?.unread_us;
  const left = typeof unread === "number" && unread > 0 ? quantity(unread, "duration_us") : null;
  if (typeof spent !== "number") {
    return ` ${who}: CPU not measured, ${daemons?.reason ?? "this report holds no reading of them"}`
      + (left ? `; up to ${left} of it went unread.` : ".");
  }
  const fuse = (typeof daemons.fuse_cpu_us === "number" ? "" : "; no buildbox-fuse CPU was read")
    + (daemons.read_faults > 0 ? "; some reads failed, so it may be more" : "");
  return ` ${who} spent ${quantity(spent, "duration_us")}${more}, in no element's figure${fuse}`
    + (typeof unread !== "number" ? "; what else they spent is not known."
      : left ? `, and up to ${left} more was not read.` : ".");
}

/** `UX-4487`: how many stretches there were, or `null` where the table lists samples: an analysis from before it
 * published the count. The table is cut at `envelope.INTERVALS_MAX`, so the count can be more than its rows. */
const stretchCount = (payload, key) => payload?.utilization_envelope?.[key.replace("_share", "_stretches")] ?? null;

/** `UX-4487`: how much of the sampled build the stretches cover, and the longest. */
function stretchesSentence(rows, payload, key, what) {
  const share = payload?.utilization_envelope?.[key], count = stretchCount(payload, key);
  if (!Array.isArray(rows) || !rows.length || typeof share !== "number") return null;
  const covered = what(quantity(share, "share"));
  if (count === null) return covered;
  const longest = rows.reduce((a, b) => (b.duration_us > a.duration_us ? b : a));
  const tied = rows.filter((row) => row.duration_us === longest.duration_us).length > 1;
  const on = longest.building?.length === 1 ? `, and only ${longest.building[0].element} had a task in it` : "";
  const among = count > rows.length ? ` of the ${rows.length} listed` : "";
  return `${covered} ${tied ? `One of the longest${among || " stretches"}` : `The longest${among || " stretch"}`} took `
    + `${quantity(longest.duration_us, "duration_us")}, from ${quantity(longest.start_offset_us, "duration_us")} on${on}.`;
}

/** `UX-4487`: the busy cores and both kinds of stretch on the build's own time axis. */
function coresOverTime(payload) {
  const { build_over_time: ran, occupancy, utilization_envelope: read } = payload ?? {};
  const from = occupancy?.horizon_start_us, span = ran?.span_us;
  if (!ran?.busy_cores?.length || typeof from !== "number" || !read?.available) return null;
  const took = (us) => quantity(us, "duration_us");
  const lane = (label, rows, key) => (rows?.length ? { label, note: quantity(read[key], "share") + ((stretchCount(payload, key) ?? rows.length) > rows.length ? `, ${rows.length} drawn` : ""), marks: rows.map((row) => {
    const at = Math.max(0, (row.start_us - from) / span);
    return { at, wide: Math.max(0, Math.min(1, (row.end_us - from) / span) - at), name: `from ${took(row.start_offset_us)}`,
             text: took(row.duration_us) };
  }).filter((mark) => mark.wide > 0) } : null);
  const { underutilized_intervals: idle = [], overcommitted_intervals: over = [] } = payload;
  const used = ran.cores ? `${ran.busy_cores_mean.toFixed(1)} of ${plural(ran.cores, "core")}` : `${ran.busy_cores_mean.toFixed(1)} on average`;
  const drawn = [{ label: "Cores busy", note: used, values: ran.busy_cores, top: ran.cores },
    lane("A core idle", idle, "underutilized_share"), lane("Overcommitted", over, "overcommitted_share")].filter(Boolean);
  if (drawn.length < 2) return null;
  const listed = (what, rows) => rows.map((row) => [what, took(row.start_offset_us), took(row.duration_us)]);
  return lanes(drawn, { ticks: ["0", took(span / 2), took(span)],
    sentence: `The cores over ${took(span)}: ${drawn.map((row) => `${row.label.toLowerCase()} ${row.note}`).join(", ")}. The shares are of the sampled build.`,
    twin: [["Stretch", "From", "Took"], [...listed("A core idle", idle), ...listed("Overcommitted", over)]] });
}

/** `UX-4496`: how many elements took how long, over fixed steps a reader can say; the percentiles are under it. */
const STEPS_US = [1e5, 1e6, 1e7, 6e7, 3e8, 9e8, 3.6e9];
function drawDurations(section, value, payload) {
  const took = Object.values(payload?.elements?.element_durations ?? {}).filter((us) => typeof us === "number");
  if (took.length !== value?.n || took.length < SERIES_MIN_POINTS) return;
  const said = (us) => duration(us).replace(".0 ", " ");
  // A step under a two-thousandth of the longest is no step here.
  const steps = STEPS_US.filter((us) => us >= Math.max(...took) / 2000);
  const bins = [0, ...steps].map((from, at) => ({ from, to: steps[at] ?? Infinity,
    name: !from ? `under ${said(steps[0])}` : steps[at] ? `${said(from)} to ${said(steps[at])}` : `${said(from)} or more` }))
    .map((bin) => ({ ...bin, held: took.filter((us) => us >= bin.from && us < bin.to) }));
  const drawn = bins.slice(bins.findIndex((bin) => bin.held.length), bins.findLastIndex((bin) => bin.held.length) + 1);
  if (drawn.length < 2) return;
  const all = took.reduce((a, b) => a + b, 0), most = Math.max(...drawn.map((bin) => bin.held.length));
  const long = drawn.map((bin) => { const held = took.filter((us) => us >= bin.from);
    return { from: bin.from, n: held.length, share: held.reduce((a, b) => a + b, 0) / all }; })
    .reverse().find((tail) => tail.n && tail.share >= 0.5);
  const kids = [...section.children].slice(1);
  if (all && long?.from) {
    section.append(el("p", { class: "section-answer", "data-role": "section-answer" }, `${tally(long.n)} of ${many(took.length, "element")} took ${said(long.from)} or more, `
      + `and that is ${quantity(long.share, "share")} of all the time elements took.`));
  }
  section.append(el("div", { class: "histogram", role: "img", "aria-label": `Elements by how long they took: ${drawn.map((bin) => `${bin.name}, ${bin.held.length}`).join("; ")}.` },
    drawn.map((bin) => {
      const column = el("span", { class: "histogram-bar" });
      column.style.setProperty("--w", String(bin.held.length / most));
      return el("div", { "data-count": String(bin.held.length) }, el("span", { class: "num" }, tally(bin.held.length)), column, el("span", { class: "muted" }, bin.name));
    })));
  const fold = el("details", { class: "rest", "data-fold": "rest" }, el("summary", {}, "As percentiles"), ...kids);
  section.append(fold);
}

/** `UX-4631`: the CPU by program, the costliest first and the others together; the two tables are under it. */
const PROGRAMS_DRAWN = 6;
function drawPrograms(section, kids, payload) {
  const ranked = programsByCpu(payload), all = cpuOf(payload, ranked);
  if (ranked.length < 2 || !all) return;
  const most = new Map();
  for (const row of payload.binary_cost) if (row.cpu_us > (most.get(row.binary)?.cpu_us ?? 0)) most.set(row.binary, row);
  const drawn = ranked.slice(0, PROGRAMS_DRAWN), others = ranked.slice(PROGRAMS_DRAWN), rest = payload.by_binary.length - PROGRAMS_DRAWN;
  if (others.length) drawn.push({ binary: "", name: many(rest, "other"), cpu_us: others.reduce((sum, row) => sum + row.cpu_us, 0) });
  const note = (row) => {
    const top = most.get(row.binary);
    if (!top) return "";
    const name = el("a", { class: "element", href: `#${elementAnchor(top.element)}`, title: top.element }, top.element.split(/[/:]/).pop().replace(/\.bst$/, ""));
    return el("span", {}, row.elements === 1 ? "all in " : `most: ${quantity(top.cpu_us, "duration_us")} in `, name);
  };
  section.insertBefore(programRows(drawn, (row) => row.cpu_us / all, note), kids[0]);
  foldRest(section, kids, `All ${many(payload.by_binary.length, "binary", "binaries")}, and which element ran each`);
}
const programsByCpu = (payload) => (Array.isArray(payload?.by_binary) ? payload.by_binary : []).filter((row) => row.cpu_us > 0).sort((one, two) => two.cpu_us - one.cpu_us);
const cpuOf = (payload, ranked) => Math.max(payload?.cpu_time?.total_cpu_us ?? 0, ranked.reduce((sum, row) => sum + row.cpu_us, 0));

/** `UX-4488`: a block's figures under its answer, one press away; paper and the browser's find open it. */
const REST_ABOVE = 4;
function foldRest(section, kids, label) {
  const fold = el("details", { class: "rest", "data-fold": "rest" }, el("summary", {}, label));
  section.insertBefore(fold, kids[0]);
  fold.append(...kids);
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

/** The row with the most of `key`, said by `say(row, its figure, whether another has as much)`; `null` with none measured. */
function heaviest(rows, key, say) {
  const measured = (Array.isArray(rows) ? rows : []).filter((row) => typeof row?.[key] === "number");
  if (!measured.length) return null;
  const top = measured.reduce((a, b) => (b[key] > a[key] ? b : a));
  return say(top, quantity(top[key], "duration_us"), measured.some((row) => row !== top && row[key] === top[key]));
}
const spread = (value, say) => (typeof value?.deciles?.p50 === "number" && typeof value.max === "number"
  ? say(tally(value.deciles.p50), tally(value.max)) : null);

/**
 * `UX-1151`: each Plane 2 section's answer, one sentence read off
 * published fields - a sum or a max over a published column at most.
 * `null` where the fields are not there to say it.
 */
export const SECTION_ANSWERS = {
  // `UX-4488`: one for every block of figures that has something to say.
  utilization_envelope: (value) => (value?.available ? value.headline : value?.absence?.replace(/^./, (first) => first.toUpperCase())) ?? null,
  underutilized_intervals: (rows, payload) => stretchesSentence(rows, payload, "underutilized_share",
    (share) => `At least one core stood idle for ${share} of the sampled build while a task ran or was ready.`),
  overcommitted_intervals: (rows, payload) => stretchesSentence(rows, payload, "overcommitted_share",
    (share) => `The host was overcommitted for ${share} of the sampled build: load above its cores, or pages written to swap.`),
  provenance: (rows) => (Array.isArray(rows) && rows.length > 1
    ? `This report makes ${many(rows.length, "claim")}. Each has its rule, and the fields it was read from where it names them.` : null),
  // `UX-4495`: and one for each block that opened on its figures alone.
  latent_heavies: (rows) => heaviest(rows, "duration_us", (top, took, tied) => `${tied ? "One of the heaviest" : "The heaviest"}, ${top.element_uid}, took ${took}. It is off the critical path and in no ranking.`),
  wall_clock_share_us(value) {
    const rows = Object.entries({ ...value }).map(([task, us]) => ({ task: task.split("|")[0], us }));
    return heaviest(rows, "us", (top, took, tied) => (top.us > 0 ? `${top.task} held ${tied ? "as much as any" : "the most"}: ${took}, with the time it shared split between the tasks that ran.` : null));
  },
  pipeline_overhead(value) {
    const { total_us: total, fraction_of_horizon: share, phases } = value ?? {};
    if (typeof total !== "number" || typeof share !== "number") return null;
    return `${quantity(total, "duration_us")}, ${quantity(share, "share")} of the run`
      + (heaviest(phases, "elapsed_us", (top, took, tied) => (tied || !top.elapsed_us ? "" : `; the longest part was \u201c${top.phase}\u201d, ${took}`)) ?? "") + ".";
  },
  configure_phase(value) {
    const { available, configure_cpu_us: cpu, configure_share: share } = value ?? {};
    return available && cpu === 0 ? "Plane 2 saw no CPU spent on it."
      : available && typeof cpu === "number" && typeof share === "number"
        ? `At least ${quantity(cpu, "duration_us")} of CPU, ${quantity(share, "share")} of all that Plane 2 saw.` : null;
  },
  by_binary: (rows) => heaviest(rows, "cpu_us", (top, took, tied) => (tied ? null : `${top.binary} took the most CPU: ${took}, in ${many(top.elements, "element")}.`)),
  agent_sizing(value) {
    const { builders, cores, memory } = value ?? {};
    if (typeof builders?.recommended !== "number") return null;
    return [many(builders.recommended, "builder"),
      typeof cores?.average === "number" ? `${cores.average.toFixed(1)} cores on average` : null,
      memory?.bound === "upper" && typeof memory.bytes === "number" ? `at most ${bytes(memory.bytes)} of memory` : null,
    ].filter(Boolean).join(", ") + ".";
  },
  graph_summary(value) {
    const { best_case_speedup: best, bottleneck_count: waists } = value ?? {};
    return typeof best === "number" && typeof waists === "number"
      ? `With unlimited capacity and a critical path that took no time, it would be ${best.toFixed(2)} times as fast; `
        + `everything funnels through ${waists ? many(waists, "element") : "no one element"}.` : null;
  },
  deferrability(value) {
    const { recommended_deferrals: leaves, total_deferrable_work_us: work } = value ?? {};
    if (!Array.isArray(leaves) || typeof work !== "number") return null;
    return leaves.length ? `${many(leaves.length, "element")} recommended for later; all that could wait is ${quantity(work, "duration_us")} of work.`
      : "No element is recommended for later.";
  },
  batch_opportunities(value) {
    if (!Array.isArray(value?.groups)) return null;
    return value.groups.length ? `${many(value.groups.length, "group")} of elements would save time fixed together.`
      : "No group of elements was found that saves time fixed together.";
  },
  consolidation_candidates: (rows) => (rows?.length
    ? `${many(rows.length, "group")} of elements ${rows.length === 1 ? "is" : "are"} always used together, and each could be one element.` : null),
  leaf_analysis(value) {
    const leaves = Object.keys(value?.leaves_detail ?? {}).length, later = value?.deferrable_count;
    return leaves && typeof later === "number"
      ? `${many(leaves, "element")}; ${later ? tally(later) : "none"} of them could be built later or not at all.` : null;
  },
  blast_radius_distribution: (value) => spread(value, (half, most) => `At least half of the elements have ${half} or fewer downstream; the most is ${most}.`),
  fan_in_distribution: (value) => spread(value, (half, most) => `At least half of the elements pull in ${half} or fewer; the most is ${most}.`),
  confidence(value) {
    const { primary, band } = value ?? {};
    return typeof primary === "number" ? `${quantity(primary, "share")} over all${band ? `: ${band}` : ""}.` : null;
  },
  timestamp_agreement(value) {
    const { tasks_compared: all, tasks_shorter_than_bst: short, worst_shortfall_us: worst } = value ?? {};
    if (typeof all !== "number" || typeof short !== "number") return null;
    // The shortfall is published below zero.
    return short ? `The log's own stamps give ${tally(short)} of ${many(all, "task")} less time than BuildStream does`
      + (worst ? `, by ${quantity(Math.abs(worst), "duration_us")} at most.` : ".")
      : `The log's own stamps give none of ${many(all, "task")} less time than BuildStream does.`;
  },
  resource_pressure(value) {
    const { measured, unmeasured } = value ?? {};
    return typeof measured === "number" && typeof unmeasured === "number"
      ? `The counters were read for ${tally(measured)} of ${many(measured + unmeasured, "process", "processes")}.` : null;
  },
  run_instance(value, payload) {
    const { started_at: at, host_manifest: host } = value ?? {};
    return at ? `${at}${host?.cpu_model ? `, on ${host.cpu_model}${host.cpu_count ? ` with ${many(host.cpu_count, "core")}` : ""}` : ""}${payload?.producer?.version ? `, by ${payload.producer.tool} ${payload.producer.version}` : ""}.`
      : Object.keys(value ?? {}).length ? "This capture does not say when it ran." : null;
  },
  producer: (value) => (value?.tool && value.version ? `${value.tool} ${value.version}.` : null),
  document_shape(value) {
    const { leaves, deepest_depth: deep } = value ?? {};
    return typeof leaves === "number" && typeof deep === "number" ? `${many(leaves, "value")}, ${many(deep, "level")} deep at most.` : null;
  },
  occupancy(value, payload) {
    const { average_concurrency: mean, peak_concurrency: peak } = value ?? {};
    return typeof mean === "number" && typeof peak === "number"
      ? [`${mean.toFixed(1)} tasks ran at once on average, ${tally(peak)} at most.`,
        SECTION_ANSWERS.ready_queue(payload?.ready_queue, payload)].filter(Boolean).join(" ") : null;
  },
  utilisation(value) {
    const { useful_share: useful, idle_share: idle, wasted_share: wasted } = value ?? {};
    if (typeof useful !== "number" || typeof idle !== "number") return null;
    // The shares are of capacity, and a running task counts as one core however much CPU it used.
    return `Counting a running task as one core, ${quantity(useful, "share")} of the capacity went on work that was kept`
      + (wasted > 0 ? `, ${quantity(wasted, "share")} on work that was thrown away` : "") + `, and ${quantity(idle, "share")} had no task.`;
  },
  floors(value) {
    const spare = value?.certified_headroom;
    if (typeof spare !== "number") return null;
    return "With every task as long as it was, no schedule on the same resources finishes "
      + (spare > 0 ? `more than ${quantity(spare, "duration_us")} sooner.` : "sooner.");
  },
  ready_queue(value, payload) {
    const { nonzero_fraction: share, peak_depth: peak } = value ?? {};
    if (typeof share !== "number" || payload?.ready_queue?.counts !== "builder_free") return null;
    return share > 0 ? `Ready work waited beside a free slot for ${quantity(share, "share")} of the build, `
      + `${many(peak, "task")} at once at most.` : "Ready work never waited beside a free slot.";
  },
  graph_metrics(value, payload) {
    // `UX-4634`: counted over every dependency, as the drawing, the finding and the element table count.
    const levels = graphLevels(payload);
    if (levels) {
      const on = levels.filter((one) => one.path).length;
      return `${many(value?.num_elements ?? levels.reduce((sum, one) => sum + one.all, 0), "element")} in ${many(levels.length, "level")}, ${tally(Math.max(...levels.map((one) => one.all)))} in the widest.`
        + (on ? ` The critical path stands on ${tally(on)} of the levels.` : "");
    }
    const { num_elements: n, num_edges: edges, max_depth: depth, max_parallelism: wide } = value ?? {};
    return [n, edges, depth, wide].every((v) => typeof v === "number")
      ? `${many(n, "element")} and ${many(edges, "dependency", "dependencies")}, ${tally(depth)} on the longest chain; `
        + `${tally(wide)} in the widest level.` : null;
  },
  bottleneck(value) {
    const top = value?.serial_chains?.[0];
    const waists = Array.isArray(value?.choke_points) ? value.choke_points.length : null;
    if (!top || waists === null) return null;
    const tied = value.serial_chains[1]?.weighted_duration_us === top.weighted_duration_us;
    return `${waists ? `${many(waists, "element")} upstream or downstream of all the others` : "No one element is upstream or downstream of all the others"}; `
      + `${tied ? "one of the heaviest unbranched chains" : "the heaviest unbranched chain"} is ${top.members?.length > 2 ? many(top.members.length, "element") : (top.members ?? []).join(" then ")}, `
      + `${quantity(top.weighted_duration_us, "duration_us")}.`;
  },
  parallelism(value) {
    const { max_width: most, min_width: least, mean_width: mean } = value ?? {};
    return [most, least, mean].every((v) => typeof v === "number")
      ? `A level of the graph holds ${tally(least)} to ${many(most, "element")}, ${mean.toFixed(1)} on average.` : null;
  },
  sensitivity(value) {
    const { critical_path_us: chain, total_improvable_time_us: could } = value ?? {};
    return typeof chain === "number" && typeof could === "number"
      ? `A projection: the critical path takes ${quantity(chain, "duration_us")}; if every element on it, and on any path as long, took no time, the longest path left would be ${quantity(could, "duration_us")} shorter.` : null;
  },
  joint_saving(value) {
    const { elements, joint_saving_us: joint, sum_of_individual_us: apart } = value ?? {};
    if (!elements?.length || typeof joint !== "number" || typeof apart !== "number") return null;
    return `A projection: if ${elements.length === 1 ? "this element" : `these ${tally(elements.length)} elements`} took no time, the critical path would be `
      + `${quantity(joint, "duration_us")} shorter${elements.length === 1 ? "." : `; priced one at a time, their savings add up to ${quantity(apart, "duration_us")}.`}`;
  },
  cache(value) {
    const { built_elements: built, cached_elements: had, hit_share: share } = value ?? {};
    return [built, had, share].every((v) => typeof v === "number")
      ? `${many(built, "element")} built and ${tally(had)} restored from the cache, ${quantity(share, "share")} of the two together.` : null;
  },
  resource_blast: (value) => value?.headline ?? null,
  plane2_coverage(value) {
    const seen = value?.processes;
    if (typeof seen !== "number") return null;
    const alive = value.max_concurrency;
    const span = value.wall_span_us;
    const opened = value.opens_covered_processes;
    const traced = value.process_count;
    return `Plane 2 saw ${many(seen, "process", "processes")}`
      + (typeof alive === "number" ? `, at most ${alive} alive at once` : "")
      + (typeof span === "number" ? ` over ${quantity(span, "duration_us")}` : "")
      + (opened === 0 ? "; the files they opened were not recorded."
        : typeof opened === "number"
          ? `; the files they opened were recorded for ${opened === seen ? "all" : tally(opened)} of them.` : ".")
      + (typeof traced === "number" && traced !== seen
        ? ` The capture traced ${many(traced, "process", "processes")} in all.` : "");
  },
  duration_resolution(value) {
    const count = value?.element_count;
    if (typeof count !== "number") return null;
    const grid = typeof value.epsilon_us === "number"
      ? ` the ${quantity(value.epsilon_us, "duration_us")} grid` : " the grid";
    return `${many(count, "element")} ran for less than half${grid}, `
      + "so their durations publish as zero: unmeasurable, not instantaneous.";
  },
  cpu_time(value, payload) {
    const total = value?.total_cpu_us;
    const measured = value?.measured_processes;
    const daemons = payload?.cpu_time?.sandbox_daemons;
    if (typeof total !== "number" || typeof measured !== "number") {
      return value?.available === false ? `No process's CPU was measured.${sandboxDaemonsSentence(daemons, "")}` : null;
    }
    const lost = value.unmeasured_processes;
    return `The build cost ${quantity(total, "duration_us")} of CPU, read from `
      + `${many(measured, "process", "processes")}`
      + (typeof lost === "number"
        ? (lost === 0 ? "; none went unmeasured." : `; ${tally(lost)} could not be read.`) : ".")
      // Off the payload, not `value`: a member the lead reads is a pair it drops, and the block's details stay drawn.
      + sandboxDaemonsSentence(daemons);
  },
  binary_cost(rows, payload) {
    // UX-1247: the answer is by_binary's first row, the analyzer's own ranking.
    const totals = payload?.by_binary;
    if (!Array.isArray(rows) || !rows.length || !Array.isArray(totals) || !totals.length) return null;
    const top = totals[0];
    const elements = new Set(rows.map((row) => row.element)).size;
    if (typeof top.cpu_us !== "number") {
      return `${many(totals.length, "binary", "binaries")} ran; ${top.binary} ran the most, `
        + `${many(top.calls, "call")}.`;
    }
    const cost = `${many(top.calls, "call")}, ${quantity(top.cpu_us, "duration_us")} of CPU`;
    // `UX-4631`: the few programs that took half the CPU, named for a reader who does not know them.
    const ranked = programsByCpu(payload), all = cpuOf(payload, ranked);
    let held = 0;
    const half = ranked.findIndex((row) => (held += row.cpu_us) >= all / 2) + 1;
    const called = ranked.slice(0, half).map((row) => (programIs(row.binary) ? `${row.binary} (${programIs(row.binary)})` : row.binary));
    if (totals.length > 1 && half && half <= 3) {
      return `${["One binary", "Two binaries", "Three binaries"][half - 1]} took ${quantity(held / all, "share")} of the ${quantity(all, "duration_us")} of CPU: `
        + `${called.length > 1 ? `${called.slice(0, -1).join(", ")} and ` : ""}${called.at(-1)}.`;
    }
    return totals.length === 1
      ? `One binary, ${top.binary}, ran in ${many(top.elements, "element")}: ${cost}.`
      : `${many(totals.length, "binary", "binaries")} ran in `
        + `${many(elements, "element")}; ${top.binary} cost the most, `
        + `${cost} in ${many(top.elements, "element")}.`;
  },
  peak_memory(value, payload) {
    const rows = (Array.isArray(payload?.element_join) ? payload.element_join : [])
      .filter((row) => typeof row?.peak_rss_bytes === "number");
    if (!rows.length) {
      return "No element published a per-process peak, so there is no figure here.";
    }
    const top = rows.reduce(
      (a, b) => (b.peak_rss_bytes > a.peak_rss_bytes ? b : a));
    return `No single process exceeded ${bytes(top.peak_rss_bytes)}; `
      + `the largest ran in ${top.element}.`;
  },
  element_join_coverage(value) {
    const counts = [value?.joined_elements, value?.plane1_elements,
                    value?.plane2_elements];
    if (!counts.every((n) => typeof n === "number") || counts[2] === 0) return null;
    const [joined, one, two] = counts;
    return joined === one && joined === two
      ? `The two planes agree on all ${many(joined, "element")}.`
      : `The two planes agree on ${tally(joined)} of ${many(one, "element")}; `
        + `Plane 2 saw ${tally(two)}.`;
  },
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

// The trace is a data: URL in an export and a served path otherwise.
// `handOff` fetches whichever it is given; `fetch` handles data: URLs,
// so the Perfetto button works from `file://` with no server at all.
/**
 * `UX-204`: hand the timeline over with a title that says why.
 *
 * The title is what Perfetto shows in its tab, so a reader with three
 * of these open can tell them apart - which is the whole point of the
 * context travelling.
 */
export function investigate(context) {
  return handOff(traceUrl(), context.title);
}

/**
 * `UX-207` x `UX-204`: an action's investigate button.
 *
 * The action carries `finding_id`, so the context is built from the
 * finding it references rather than invented here - the same linkage
 * `UX-204` asserts in both directions.
 */
export function decisionInvestigation(action, payload, said) {
  const finding = (payload?.findings ?? []).find(
    (f) => f.id === action.finding_id);
  if (!finding) return null;
  return investigateButton(
    { ...finding, elements: [action.element_uid] }, investigate, said);
}

export function traceUrl() {
  const node = document.getElementById("bga-trace");
  if (!node) return "timeline.json.gz";
  const text = node.textContent.trim();
  // The export writes the URI as a JSON string, quotes and all
  // (`tools/bga_view.py`); a bare path is what the shims and a served
  // page hand over, and it passes through unparsed.
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed === "string") return parsed;
  } catch {
    // not JSON - a bare path
  }
  return text;
}
