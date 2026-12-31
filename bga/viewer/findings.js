// `UX-4650`: what bga found - a finding, its evidence, its seat under a question, the verdict of a comparison.
import { commandLine, contained } from "./controls.js";
import {
  INLINE, READER_LABELS, attachBlockDoor, childNode, describedTerm, el,
  elementLink, findingLink, heading, hintsOf, linkNames, pathLabel,
  quantity, quantityAt, quantityFor, readerLabel, spoken, title,
} from "./format.js";
import { handOff } from "./perfetto.js";
import { duration, findingAnchor, plainValue } from "./primitives.js";
import { NO_PROCESSES, NO_PROCESS_ROWS, byId, copyButton, lacksProcesses } from "./questions.js";
import { recordSource, sectionJson } from "./rawjson.js";
import { TABLE_OPENS_BOUNDED_ABOVE, foldedList, showTable } from "./structured.js";
import { boundCards, copy, plural } from "./tables.js";
import { GRADES } from "./chapters.js";
import { investigationsFor } from "./trace_context.js";
import { INCOMPLETE } from "./views.js";
import { elementFacts, renderElementHistory } from "./element.js";
import { row } from "./rows.js";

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
  time: ["time-concentration", "joint-saving", "latent-heavies", "criticality", "slot-saving-ranking", "unread-gating-chain",
    "execution-bound", "wait-category", "certified-headroom", "efficiency-score", "costliest-binary", "configure-share", "configure-tax", "cache-hit-ratio", "cache-capacity", "cache-transfer-cost", "cache-trend-regression", "recc-cache-worth", "recc-compiled-elsewhere", "junction-cache-gap", "artifact-weight"],
  machine: ["jobs-starved", "jobs-serial", "jobs-waiting", "jobs-on-files", "serial-stretch", "below-granted-width", "cpu-stolen", "disk-wait", "host-saturated", "pool-escape", "builders-starve-chain", "memory-envelope", "slot-memory",
    "swap-observed", "capacity-recommendation", "remote-execution-whatif"],
  elements: ["blast-radius-reach", "blast-radius-ranking", "blast-radius-foundation", "blast-radius-structural", "shared-source-blast", "upstream-exposure",
    "foundation-candidates", "split-by-co-change", "split-candidate", "pruning-edge", "chain-graph", "mesh-graph", "graph-width", "fan-in-ranking", "fan-in-foundation", "fan-in-structural", "consolidate-by-co-change",
    "merge-candidate", "merge-not-indicated"],
  believe: ["run-mode-incremental", "build-failed", "failed-task-time", "confidence", "native-finding-on-every-element"],
};

const ABOUT = { time: "the time", machine: "the machine", elements: "the graph", believe: "this run" };

const answersIn = (id) => Object.keys(ANSWERS_IN).find((chapter) => ANSWERS_IN[chapter].includes(id)) ?? "believe";

//: `UX-4656`: a card found under its question, not in the short list the first page keeps whole.
const seated = (id) => document.querySelector(`[data-section^="findings-"] > article.finding[data-finding-id="${id}"]`);

/** What one finding says and rests on, for the row that answers with it; null where the page did not find it. */
export function foundCard(id) {
  const card = seated(id);
  if (card) boundFound(card, [card]);
  return card;
}

/** Cards that are written once their row opens, bounded as a list is. */
function boundFound(holder, cards, fold = holder) {
  // UX-921: a card past the bound is a shell until its row opens.
  const write = (all) => cards.forEach((card) => { if (all || !card.hidden) card._hydrate?.(); });
  fold.addEventListener?.("toggle", () => write(false), true);
  // `UX-413`: bounded as the list was; Show all writes the rest.
  boundCards(holder, "article.finding", TABLE_OPENS_BOUNDED_ABOVE, "finding")
    ?.querySelector("button")?.addEventListener("click", () => write(true));
}

/** The readers the blocks behind a row are declared for, on the row (`UX-643`). */
export function serve(node, keys, { payload, schemas }, own = []) {
  const declared = schemas?.[payload?.schema]?.properties ?? {};
  const readers = [...new Set([...own, ...keys.flatMap((key) => heading(key, hintsOf(declared[key])).readers)])];
  if (readers.length) node.setAttribute("data-readers", readers.sort().join(" "));
  return node;
}

/** The menu of a row over `held`, the payload's own values by key: null when there are none. */
const copies = (held) => {
  const keys = Object.keys(held);
  return keys.length ? [{ label: "Copy as JSON", run: () => copy(sectionJson(keys.length === 1 ? held[keys[0]] : held)) }] : null;
};

/**
 * `UX-4658`: a `row` that some findings answer: `{ id, question, answer, findings, also, json, grade, readers, body }`.
 *
 * `findings` are ids: the card of each this run has stands at the foot of the row, which takes the worst grade of them. `also` are
 * the names an older link may use for it. `json` are the payload keys behind it.
 */
export function asked({ id, question, answer, findings = [], also = [], json = [], grade = null, readers = [], body = null }, context) {
  const { payload } = context, held = findings.flatMap((one) => (payload?.findings ?? []).filter((finding) => finding.id === one));
  const kept = json.filter((key) => payload?.[key] !== undefined && payload[key] !== null), worst = held.map((one) => String(one.severity ?? "info").toLowerCase());
  const node = row({ id, question, answer: String(answer).replace(/[^.?!]$/, "$&."), grade: grade ?? GRADES.find((one) => worst.includes(one)) ?? null, body,
    menu: copies({ ...Object.fromEntries(kept.map((key) => [key, payload[key]])), ...(held.length ? { findings: held } : {}) }) });
  // The cards stand under the drawing, which is made when the row opens.
  // A note stays under the card it is on.
  const notes = (id) => [...document.querySelectorAll?.(`article.finding[data-note-of="${id}"]`) ?? []].map((one) => one.getAttribute("data-finding-id"));
  node.children[0].append(...findings.flatMap((one) => [one, ...notes(one)]).map(foundCard).filter(Boolean));
  node.querySelector("h3").append(...also.map((name) => el("span", { id: name })));
  return serve(node, json, context, readers);
}

/** `UX-4658`: a link to a whole table in the list of every figure, which it draws. */
export function wholeTable(key, text) {
  const link = el("a", { href: `#table-${key}` }, text);
  link.addEventListener?.("click", () => showTable(document, key));
  return el("p", { class: "note" }, link);
}

/** A part's rows in order; one that cannot be drawn says so in its place, and the rest stand. */
export const rowsOf = (makes, context) => makes.map((make) => contained(document, make.name, "report.json", () => make(context)));

/** `UX-4651`: what a part found and does not draw, as its last row: `shown` are the ids the part says itself; null when that is all of them. */
export function alsoFound(chapter, findings, shown = []) {
  const seat = document.querySelector(`[data-section="findings-${chapter}"]`);
  const cards = [...(seat?.querySelectorAll("article.finding") ?? [])].filter((card) => !shown.includes(card.getAttribute("data-finding-id")));
  seat?.remove();
  if (!cards.length) return null;
  // A note whose finding stands in a row above is nobody's lead.
  const holder = el("div", { class: "also-found" }, cards), lead = cards.find((card) => !card.getAttribute("data-note-of")) ?? cards[0];
  const made = row({ id: `also-${chapter}`, question: `Also found on ${ABOUT[chapter]}`, grade: lead.getAttribute("data-severity"), answer: `${cards.length} more: ${lead._title}`, body: holder, menu: copies({ findings: cards.map((card) => card._finding) }) });
  boundFound(holder, cards, made);
  // Inside the heading: a link to where they stood opens the row.
  made.querySelector("h3").append(el("span", { id: `findings-${chapter}` }), ...seat.querySelectorAll("#findings"));
  return made;
}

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
    const section = el("section", { "data-section": `findings-${chapter}`, "data-severity": severity },
    el("h2", {}, `Findings on ${ABOUT[chapter]} (${held.length})`),
    el("p", { class: "section-answer", "data-role": "section-answer" }, el("span", { class: "badge" }, title(severity)), ` ${held[0]._title}`), ...held);
    boundFound(section, held);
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

export function markSince(root, comparison) {
  const diff = comparison?.findings_diff;
  // `UX-4633`: one list, or one a chapter; `UX-4656`: or cards under the questions they answer.
  const cards = [...(root?.querySelectorAll?.("article.finding[data-finding-id]") ?? [])];
  const section = root?.querySelector?.('[data-section="findings"]') ?? root?.querySelector?.("#findings")?.closest("[data-section]") ?? cards[0]?.closest("[data-section]");
  if (!diff || !section) return;
  const since = new Map([
    ...(diff.new ?? []).map((row) => [row.id, { since: "new", text: "New since the run before" }]),
    ...(diff.persisting ?? []).map((row) => [row.id, { since: "persisting",
      text: `Still open · ${row.age_exact ? "" : "at least "}${quantity(row.age, "count")} runs` }]),
  ]);
  for (const article of cards) {
    const mark = since.get(article.getAttribute("data-finding-id"));
    if (!mark || article.hasAttribute("data-since")) continue;
    article.setAttribute("data-since", mark.since);
    article.querySelector(".title .badge")?.after(
      el("span", { class: "badge since", "data-since": mark.since }, mark.text));
  }
  // `UX-4633`: a shut chapter says how many of its findings are new.
  for (const link of root.querySelectorAll(".chapter-findings a")) {
    const fresh = link.closest(".chapter").querySelectorAll('article[data-since="new"]').length;
    if (fresh) link.textContent += `, ${fresh} new`;
  }
  const line = (role, lead, rows) => {
    section.querySelector(`[data-role="${role}"]`)?.remove();
    if (rows?.length) (section.querySelector(".also-found") ?? section).append(el("p", { class: "muted", "data-role": role },
      `${lead} (${rows.length}): `,
      ...rows.flatMap((row, i) => [i ? ", " : "",
        el("span", { "data-finding-id": row.id }, row.title ?? row.id)])));
  };
  line("findings-resolved", "Resolved since the run before", diff.resolved);
  line("findings-not-compared", `Not compared, ${diff.not_compared_reason ?? "planes differ"}`,
       diff.not_compared);
}

export function renderProvenance(provenance, options = {}) {
  if (!provenance || !provenance.rule) return null;
  const details = document.createElement("details");
  details.className = "provenance";
  details.setAttribute("data-provenance", provenance.claim ?? "");
  details.setAttribute("data-kind", provenance.kind ?? "");
  if (provenance.trace_query) {
    details.setAttribute("data-query", provenance.trace_query);
  }
  // `UX-448`: the other grains, where the claim reads at more than
  // one. Published only then, so the attribute is absent on the
  // nineteen claims with a single grain rather than repeating
  // `data-query` - which is the shape of the field it draws.
  if (Array.isArray(provenance.trace_queries)
      && provenance.trace_queries.length) {
    details.setAttribute("data-queries", provenance.trace_queries.join(" "));
  }
  // `UX-357` (§3a.1): the fold says how much is behind it. One level -
  // the sentence, the rule, the evidence rows and the unpublished
  // note are all siblings inside it - and the rows are the evidence
  // references, which is the part a reader is deciding whether to
  // open.
  const evidence = Array.isArray(provenance.evidence)
    ? provenance.evidence : [];
  details.setAttribute("data-levels", "1");
  details.setAttribute("data-rows", String(evidence.length));
  const summary = document.createElement("summary");
  // Named by the claim where the caller has twelve of these in one
  // section and "Why" twelve times names nothing; `UX-1025`: never
  // depth and count alone, so an unlabeled fold names its content too.
  // `UX-4491`: a claim that names no figure has no rows to announce.
  summary.textContent = `${options.label || "The rule"}${evidence.length ? ` · 1 level, ${plural(evidence.length, "row")}` : ""}`;
  details.append(summary);

  const why = document.createElement("p");
  why.className = "why";
  why.setAttribute("data-field", "provenance.rule.sentence");
  why.textContent = provenance.rule.sentence ?? "";
  details.append(why);

  // `UX-357`: a name **or** a module. Six of `macro_micro`'s twelve
  // records publish a module and a sentence and no named threshold -
  // the claim is computed rather than gated - and the old condition
  // gated the whole paragraph on the name, so those six said where
  // they came from nowhere. "No named rule" is a fact about the claim,
  // not a reason to withhold the file that made it.
  if (provenance.rule.name || provenance.rule.module) {
    const rule = document.createElement("p");
    rule.className = "rule muted";
    rule.setAttribute("data-rule", provenance.rule.name ?? "");
    rule.setAttribute("data-threshold", String(provenance.rule.threshold));
    rule.setAttribute("data-comparison", provenance.rule.comparison ?? "");
    // And the path the rule *observed*, which is the one address that
    // says which published number it compared. It was published from
    // the first and rendered nowhere.
    if (provenance.rule.observed_path) {
      rule.setAttribute("data-observed", provenance.rule.observed_path);
      rule.setAttribute("title", provenance.rule.observed_path);
    }
    // `UX-1141` (§4g.2): the constant and its file are the producer's -
    // on the attributes and in the JSON door, never in the text.
    rule.setAttribute("data-module", provenance.rule.module ?? "");
    // `UX-1159`: the path is on the hover and `data-observed`; the text says its label.
    const observed = provenance.rule.observed_path
      ? `${pathLabel(options.schema, provenance.rule.observed_path)} ` : "";
    rule.textContent = provenance.rule.name
      ? `Threshold ${observed}${provenance.rule.comparison ?? "="} ${provenance.rule.threshold}`
      : `No named threshold; ${observed ? observed + (provenance.rule.comparison ?? "") : "computed"}`.trim();
    details.append(rule);
  }

  const refs = evidence;
  if (refs.length) {
    const list = document.createElement("dl");
    list.className = "pairs evidence-refs";
    for (const ref of refs) {
      const term = document.createElement("dt");
      term.setAttribute("data-path", ref.path ?? "");
      term.setAttribute("title", ref.path ?? "");
      term.textContent = pathLabel(options.schema, ref.path);
      const value = document.createElement("dd");
      value.setAttribute("data-raw", ref.value === null || ref.value === undefined
        ? "" : String(ref.value));
      value.setAttribute("data-resolved", String(ref.resolved !== false));
      // An unresolved reference says so rather than rendering as a
      // blank cell: "the path is broken" and "the field is null" are
      // different, and the published record already distinguishes them.
      // `UX-483`: a row whose path resolved to a *container* carries
      // its shape and not a copy of it - the record cites this
      // document, and inlining a population would publish it twice.
      // Rendered as what it is rather than as `undefined`, which is
      // what `String(ref.value)` produces for an absent key.
      value.textContent = ref.resolved === false
        ? "unresolved"
        : (ref.elided ? `${ref.elided} — follow the path`
                      : shownValue(ref.value, quantityAt(options.schema, ref.path)));
      list.append(term, value);
    }
    details.append(list);
  }

  // `UX-357`: the document every path above walks - `UX-1159`: on the
  // fold for the copy, not in the reader's text.
  if (provenance.document) details.setAttribute("data-document", provenance.document);

  const unpublished = Array.isArray(provenance.unpublished_inputs)
    ? provenance.unpublished_inputs : [];
  if (unpublished.length) {
    const note = document.createElement("p");
    note.className = "muted unpublished";
    note.setAttribute("title", unpublished.join(", "));
    note.textContent = "Also read, not published here: "
      + unpublished.map((p) => pathLabel(options.schema, p)).join(", ");
    details.append(note);
  }
  return details;
}

/**
 * UX-227: why *this* element is ranked first, as one compact answer.
 *
 * The page could already say `openssl.bst` is worth 522 s, sits at
 * 18.6% of the path, has 14 consumers and moved since the last
 * capture - in five different sections. What it could not do was say
 * them together, as the reason. This gathers them under the question.
 *
 * **Gathering, not deriving.** Every row is a value read out of a
 * published field, and carries the `path` it was read from in
 * `data-field` - a path in the grammar `resolvePath` and
 * `bga/provenance.py` both walk, so a reader (or a guard) follows it
 * back into the payload rather than trusting the number. The reason
 * the claim is ranked at all comes from `UX-229`'s provenance record,
 * looked up by the `finding_id` the action carries: the composition
 * this item was filed with is the interim, and the contract is what it
 * reads now. `UX-344` published those records once, at the top level,
 * so this is a lookup by claim rather than a walk down a `see` path
 * into a copy of the record inside the finding.
 */
export function renderWhyRanked(payload, action, options = {}) {
  const uid = action?.element_uid;
  // `UX-1258`: a step with no element is explained by its finding's own facts.
  const key = uid ?? action?.finding_id;
  if (!key) return null;
  const facts = uid ? elementFacts(payload).get(uid) : stepFacts(payload, action.finding_id);
  const record = (payload?.provenance ?? []).find(
    (entry) => entry?.claim === action?.finding_id) ?? null;
  const history = uid && options.store
    ? renderElementHistory(options.store, uid, options.schema ?? null) : null;
  // `elementFacts` touches a record for every uid a source *names*, so
  // a top action alone produces an empty one. The fold needs something
  // to say: no facts, no rule and no history is no block, which is
  // `UX-194`'s dead-control rule applied to an explanation.
  const rows = facts?.rows ?? [];
  const findings = (facts?.findings ?? []).filter(
    (finding) => !options.said?.has(finding.id));
  const ownRule = record && options.ranking !== action?.finding_id;
  if (!rows.length && !findings.length && !ownRule && !history) return null;
  // A step whose own finding has no facts draws nothing rather than borrowing another's.
  if (!uid && !rows.length) return null;

  const details = el("details", { class: "why-ranked", "data-why": key },
    el("summary", {}, options.rank ? `Why #${options.rank}` : "Why this one"));

  // The rule that ranked it, from the finding's own record - unless
  // every action shares that record, in which case `renderDecision`
  // has already stated it once above the list (`UX-371`).
  if (ownRule) {
    const chain = renderProvenance(record, { schema: options.reportSchema });
    if (chain) {
      chain.setAttribute("open", "");
      details.append(chain);
    }
  }

  // What this run measured about it, each value beside its path.
  if (rows.length) {
    // A row with no label is a second value under the term above it.
    details.append(el("dl", { class: "pairs why-facts" }, rows.flatMap((row) => [row.label ? el("dt", {}, row.label) : null,
      el("dd", { class: "num", "data-field": row.path, "data-raw": String(row.value) }, factText(row))])));
  }

  // The findings that name it - references, not restatements.
  for (const finding of findings) {
    details.append(el("p", { class: "muted why-finding", "data-finding": finding.id ?? "" }, findingLink(finding)));
  }

  if (history) details.append(history);
  return details;
}

/** `UX-1146`: the findings several Why folds share, each said once. */
export function renderSaidOnce(common) {
  // Folded like the Why folds it came out of; the label is its count (§6e.13).
  // `UX-357` (§3a.1): one level, the findings are its rows.
  return el("details", { class: "why-shared", "data-levels": "1", "data-rows": String(common.length) },
    el("summary", {}, `What they share \u00b7 1 level, ${plural(common.length, "row")}`),
    common.map(({ finding, ranks }) => {
      const which = ranks.map((rank) => `#${rank}`);
      return el("p", { class: "muted why-finding", "data-finding": finding.id ?? "", "data-ranks": ranks.join(" ") },
        `${which.slice(0, -1).join(", ")} and ${which.at(-1)}: `, findingLink(finding));
    }));
}

/** One fact, in the unit the source declared it in. */
/** `UX-1258`: a step's facts from its own finding; only the capacity recommendation has any, one term per constraint. */
function stepFacts(payload, findingId) {
  const constraints = findingId === "capacity-recommendation" ? payload?.capacity_recommendation?.constraints : null;
  const rows = (constraints ?? []).flatMap((row) => {
    const at = `capacity_recommendation.constraints[name=${row.name}]`;
    return [{ label: `${shownValue(row.name)} allows`, path: `${at}.allows`, value: row.allows, kind: "count" },
            { label: null, path: `${at}.reason`, value: row.reason }];
  });
  return { rows, findings: [] };
}

export function factText(row) {
  return shownValue(row.value, row.kind);
}

// `UX-1140`: a number through the element card's formatter; a key through its reader label (`UX-1246`); anything else verbatim.
export function shownValue(value, kind) {
  if (typeof value === "number") return quantity(value, kind);
  const said = plainValue(value);
  return Object.hasOwn(READER_LABELS, said) ? READER_LABELS[said] : said;
}

export const BAND = {
  no_significant_change: "inside the noise band",
  within_observed_range: "outside the noise band, inside the baseline runs' range",
  improved: "outside the noise band: improved",
  regressed: "outside the noise band: regressed",
  host_speed: "no change beyond host speed",
};

/** `UX-1257`: the wall delta against the run before, published fields only; the decision panel's link. */
export function compareDelta(comparison) {
  const read = comparison?.reused;  // UX-3621: the totals the verdict cites
  const share = read?.read_delta_share ?? comparison?.total_duration_delta_share;
  const delta = read?.read_delta_us ?? comparison?.deltas?.total_duration_us;
  if (typeof share !== "number" || typeof delta !== "number" || !BAND[comparison?.verdict_kind]) return null;
  const said = `${duration(Math.abs(delta))} ${delta < 0 ? "faster" : "slower"}`;
  // Twice as long or more is another build, not a percentage of this one.
  if (share >= 1) return `${said} than the run before`;
  const pct = (share * 100).toFixed(1).replace(/^-(0\.0)$/, "$1");
  return `${share > 0 && pct !== "0.0" ? "+" : ""}${pct}% (${said}) than the run before`;
}

function hiddenBy({ verdict_kind: kind, shift_discount: shift }) {
  const ends = [shift?.ratio_low, shift?.ratio_high];
  if (shift?.rekeyed) return changedBy(shift.rekeyed);
  if (kind !== "host_speed" || ends.some((end) => typeof end !== "number")) return "";
  const [low, high] = ends.map((end) => Math.round((end - 1) * 100));
  const said = (pct) => (pct ? `${Math.abs(pct)}% ${pct > 0 ? "longer" : "shorter"}` : "the same time");
  return low === high ? "" : `: the elements that did not change ran from ${said(low)} to ${said(high)}, `
    + "and a change smaller than that does not show";
}

/** `UX-3425`: what the elements with a new cache key did by themselves, against what the unchanged ones predict. */
function changedBy({ n, ratio, ratio_high: high, moved }) {
  const pct = Math.abs(Math.round((ratio - 1) * 100));
  const noise = Math.max(1, Math.round((high - ratio) * 100));
  return `; the ${n === 1 ? "one element" : `${n} elements`} with a new cache key ran `
    + (moved ? `${pct}% ${moved === "slower" ? "longer" : "shorter"} than the unchanged ones predict`
      : `within ${noise}% of what the unchanged ones predict, which is noise`);
}

/** `UX-3621`: why no direction is named where one run reused what the other built. */
function reuseRange(comparison) {
  const said = [["baseline", "the run before's"], ["candidate", "this run's"]].flatMap(([side, whose]) => {
    const total = comparison[side]?.total_duration_us, saved = comparison.reused?.[`${side}_saved_us`];
    return total && saved ? [`${whose} ${duration(total)} would be up to ${duration(total + saved)}`] : [];
  });
  return said.length ? `No direction is named: with the reused elements built, ${said.join(" and ")}.` : null;
}

/** `UX-3622`: the elements only one run timed, from stored output: no total has what building them takes. */
function reusedAlone({ elements, partly } = {}) {
  const uids = Object.keys({ ...elements, ...partly });
  if (!uids.length) return null;
  const more = uids.length > 3 ? ` and ${uids.length - 3} more` : "";
  return `Not in either total: what building ${uids.slice(0, 3).join(", ")}${more} takes. Only one run timed `
    + `${uids.length === 1 ? "it" : "them"}, from stored output.`;
}

/** `UX-1257`: the delta and its band verdict, the compare chapter's lead. */
export function compareLead(comparison) {
  return [leadOf(comparison), reusedAlone(comparison?.reused_alone)].filter(Boolean).join(" ") || null;
}

function leadOf(comparison) {
  if (comparison?.verdict_kind === "different_work") return reuseRange(comparison);
  const delta = compareDelta(comparison);
  const aside = Object.keys(comparison?.reused?.elements ?? {}).length;
  const read = aside ? `; ${aside} reused element${aside === 1 ? "" : "s"}` : "";
  return delta && `${delta}, ${BAND[comparison.verdict_kind]}${hiddenBy(comparison)}${read}.`;
}
