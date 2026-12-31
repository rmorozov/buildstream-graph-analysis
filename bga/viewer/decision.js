/**
 * UX-337: the decision panel - `UX-207`'s first screen.
 *
 * The last chapter of the old `views.js`, and the one that sits on top
 * of the element object: the derivation found it reaching for exactly
 * four of that chapter's symbols and for nothing else, so the three
 * files are a chain rather than a web -
 * `views.js -> element.js -> decision.js`, with `primitives.js` under
 * all three.
 *
 * A move, asserted as one: see `element.js`'s header.
 */
import { commandLine, identify, labelFor, shellLine } from "./controls.js";
import {
  SVG, svg, duration, mib, bar, OVERVIEW_SHOWN, elementAnchor, findingAnchor, plainValue,
} from "./primitives.js";
import {
  SCALE, GRADE_ANNOTATION, GRADE_EXHIBIT, exhibitAxis, exhibitTwin, lanes,
} from "./drawings.js";
// `UX-669`: the three local `heading` variables below became `head`
// to take this import unaliased - the export concatenates the modules
// into one scope and drops the `import` line, so an alias resolves to
// a name nothing declares.
import { CEILING, READER_LABELS, TERMS, childNode, el, findingLink, heading, hintsOf, linkNames, pathLabel, quantity, quantityAt, tally, title } from "./format.js";
import {
  resolvePath, elementFacts, elementHistory, renderElementHistory,
} from "./element.js";
// `UX-643`: the fold `UX-347` built, driven by the choice this module
// already collects. The role decides what is promoted; `chapters.js`
// owns how a thing folds and this module does not learn a second way.
import { applyRole, compareDelta } from "./chapters.js";
import { plural } from "./tables.js";

// ------------------------------------------------- UX-207: the decision

/**
 * The first screen, and the only one that is not evidence.
 *
 * **Everything here is read.** The diagnosis, the ratio it came from,
 * the opportunity split and the ranked actions are all fields of the
 * published `headline` block - `UX-207`'s rule, and Direction 7's: a
 * viewer that derives the diagnosis is a second analyzer, free to
 * disagree with the report and the CI gate about the same build.
 *
 * No `headline`, no panel. An older payload renders the page it always
 * did rather than a box explaining what is missing.
 */
/**
 * UX-229: the chain behind one claim, rendered from the published
 * record and nothing else.
 *
 * Every string here is a field of `provenance`: the sentence is
 * `rule.sentence`, the threshold is `rule.threshold`, each row is an
 * `evidence[]` entry's own `path` and `value`. The page does not
 * compare anything or decide which rule applies - it draws the object,
 * a number through the element card's formatter (`UX-1140`). That is the property the
 * no-derivation guard asserts, and it is why the record carries a
 * sentence at all: wording the comparison here would make the terminal
 * and the page two explanations of one claim.
 *
 * Folded by default. A reader who believes the finding should not have
 * to scroll past the reason they did not ask for - `UX-209`'s rule for
 * evidence, applied one level up.
 */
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
 * `UX-357`: one provenance block per published claim, under the index.
 *
 * `provenance` renders as a table, because that is what its schema
 * declares - `bga:columns` names `claim` and `kind`, and a table takes
 * the two scalar columns and drops everything nested. Measured on
 * `macro_micro`: the section drew the claim and the numbers, and
 * withheld the four things that make it provenance -
 *
 * ```text
 *   rule.module           0 of 12
 *   rule.name             0 of 5
 *   rule.observed_path    0 of 5
 *   rule.sentence         1 of 12
 *   unpublished_inputs    0 of 3
 *   evidence[].path       7 of 29
 * ```
 *
 * - which is the one section on the page whose whole job it fails by
 * rendering. A provenance section that shows the verdict and hides the
 * rule is an assertion.
 *
 * The shape is the page's own, not a new one: an **index table plus a
 * detail block per row**, which is exactly what `elements` and the
 * element sections are. `UX-338` forbids drawing one population twice
 * as two full renderings; a two-column index over twelve claims and
 * twelve folded records is the relationship that item's own fix left
 * in place.
 */
export function renderProvenanceRecords(payload, root, schema = null) {
  const section = root?.querySelector?.('[data-section="provenance"]');
  if (!section) return 0;
  const records = Array.isArray(payload?.provenance) ? payload.provenance : [];
  let drawn = 0;
  for (const record of records) {
    const block = renderProvenance(record,
      { label: record.claim ? title(record.claim) : "", schema });
    if (!block) continue;
    block.id = `provenance-${record.claim}`;
    (section.querySelector("details.rest") ?? section).append(block);
    drawn += 1;
  }
  return drawn;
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
function renderSaidOnce(common) {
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

function factText(row) {
  return shownValue(row.value, row.kind);
}

// `UX-1140`: a number through the element card's formatter; a key through its reader label (`UX-1246`); anything else verbatim.
function shownValue(value, kind) {
  if (typeof value === "number") return quantity(value, kind);
  const said = plainValue(value);
  return Object.hasOwn(READER_LABELS, said) ? READER_LABELS[said] : said;
}

/**
 * UX-228: focus is an investigation, not a dimmer.
 *
 * `UX-222` built focus as visual state - one element held, the rest
 * dimmed, the document unharmed - and that is still exactly what it
 * does. What the reader actually wanted was "show me the evidence
 * about *this*", and today that evidence is in four places: the
 * element's own section, its blast, its history, the finding that
 * names it.
 *
 * So focusing also *assembles*: why it matters, what evidence exists,
 * what it is connected to, and what to do. Every value is read from a
 * published field and carries the path it came from, exactly as
 * `UX-227`'s fold does - and the panel carries `data-role`, so
 * unfocusing removes it and the document is byte-identical to
 * never-focused.
 *
 * No pane, no drawer, no overlay: round 24's argument stands, and what
 * cannot survive an export or a print does not enter the page. This is
 * a section prepended to the document and removed again.
 */
export function renderInvestigation(payload, uid, options = {}) {
  if (!payload || !uid) return null;
  const section = document.createElement("section");
  section.className = "investigation";
  section.setAttribute("data-role", "focus-investigation");
  section.setAttribute("data-section", "investigation");
  section.setAttribute("data-element", uid);
  const head = document.createElement("h2");
  head.textContent = `Everything about ${uid}`;
  section.append(head);

  const groups = [
    ["why", "Why it matters", investigationWhy(payload, uid, options)],
    ["evidence", "What evidence exists", investigationEvidence(payload, uid,
                                                               options)],
    ["relationships", "What it is connected to",
     investigationRelations(payload, uid)],
    ["actions", "What to do", investigationActions(payload, uid, options)],
  ];
  let any = false;
  for (const [key, title, rows] of groups) {
    if (!rows.length) continue;
    any = true;
    const group = document.createElement("div");
    group.className = "investigation-group";
    group.setAttribute("data-group", key);
    const label = document.createElement("h3");
    label.textContent = title;
    group.append(label);
    const list = document.createElement("dl");
    list.className = "pairs";
    for (const row of rows) {
      const term = document.createElement("dt");
      term.textContent = row.label;
      const value = document.createElement("dd");
      if (row.path) {
        value.setAttribute("data-field", row.path);
        value.setAttribute("data-raw", String(row.raw));
      }
      if (row.source) {
        value.setAttribute("data-source", row.source);
        value.setAttribute("data-present", String(row.present));
      }
      if (row.href) {
        const link = document.createElement("a");
        link.setAttribute("href", row.href);
        link.textContent = row.text;
        value.append(link);
      } else {
        value.textContent = row.text;
      }
      list.append(term, value);
    }
    group.append(list);
    section.append(group);
  }
  return any ? section : null;
}

/** The measured case for this element, from the same rows UX-227 uses. */
function investigationWhy(payload, uid, options) {
  const facts = elementFacts(payload).get(uid);
  const rows = (facts?.rows ?? []).map((row) => ({
    label: row.label, path: row.path, raw: row.value, text: factText(row),
  }));
  for (const finding of facts?.findings ?? []) {
    rows.push({ label: "Finding", text: finding.title ?? finding.id ?? "" });
  }
  return rows;
}

/**
 * Which published documents actually carry this element - present or
 * absent, both stated.
 *
 * "Plane 2 saw nothing here" and "Plane 2 was not run" are different
 * facts, and a list that only showed what exists would collapse them.
 */
function investigationEvidence(payload, uid, options) {
  const rows = [];
  const sources = [
    ["Critical path", `critical_path_detail[element_uid=${uid}]`],
    ["Optimization horizon",
     `optimization_horizon[element_uid=${uid}]`],
    ["Off-path heavies", `latent_heavies[element_uid=${uid}]`],
    ["Plane 2 (sandbox)", `element_join[element=${uid}]`],
  ];
  for (const [label, path] of sources) {
    const found = resolvePath(payload, path);
    // Presence is not a value *read*, so it does not claim to be one:
    // `data-source` names where it was looked for and `data-present`
    // says what was there. Putting a uid in `data-raw` under a path
    // that resolves to an object would have been a traceability claim
    // this row cannot honour.
    rows.push({
      label, source: path, present: found !== undefined,
      text: found !== undefined ? "yes"
        : resolvePath(payload, path.slice(0, path.indexOf("["))) !== undefined
          ? "section present, this element not in it" : "not in this document",
    });
  }
  const named = (payload.findings ?? []).filter(
    (finding) => (finding.elements ?? []).includes(uid));
  rows.push({ label: "Findings naming it", text: String(named.length) });
  if (options.store) {
    const { series, sawASliceAtAll } = elementHistory(options.store, uid);
    rows.push({
      label: "Store history",
      text: series.length ? plural(series.length, "snapshot")
        : sawASliceAtAll ? "not watched in these runs"
                         : "captured before history existed",
    });
  }
  return rows;
}

/** Its neighbours on the chain, and how much depends on it. */
function investigationRelations(payload, uid) {
  const rows = [];
  // `UX-288`: the chain comes from `critical_path_detail`, which is now
  // the one place the path is published. The evidence `path` each row
  // carries has to name a field that *resolves* in the payload -
  // provenance is checkable or it is decoration (`UX-229`) - so it
  // cites the detail entry rather than the bare list that used to
  // duplicate it.
  const detail = payload?.critical_path_detail;
  const chain = Array.isArray(detail)
    ? detail.map((entry) => entry?.element_uid) : null;
  if (chain) {
    const at = chain.indexOf(uid);
    const cite = (i) => `critical_path_detail[${i}].element_uid`;
    if (at > 0) {
      rows.push({ label: "Before it on the critical path", path: cite(at - 1),
                  raw: chain[at - 1], text: chain[at - 1],
                  href: `#${elementAnchor(chain[at - 1])}` });
    }
    if (at !== -1 && at < chain.length - 1) {
      rows.push({ label: "After it on the critical path", path: cite(at + 1),
                  raw: chain[at + 1], text: chain[at + 1],
                  href: `#${elementAnchor(chain[at + 1])}` });
    }
  }
  // UX-1200: "Blocks" is the card's count, one figure wherever it is drawn.
  const blocks = resolvePath(payload, `elements.fan_in[${uid}].dependent_count`);
  if (typeof blocks === "number") {
    rows.push({ label: "Blocks", path: `elements.fan_in[${uid}].dependent_count`,
                raw: blocks, text: plural(blocks, "element") });
  }
  const rebuilds = resolvePath(
    payload, `elements.blast_radius[${uid}].rebuild_count`);
  if (rebuilds) {  // UX-3414: an element that rebuilds nothing gets no row
    rows.push({ label: "Rebuilds if changed",
                path: `elements.blast_radius[${uid}].rebuild_count`,
                raw: rebuilds, text: plural(rebuilds, "other element") });
  }
  return rows;
}

/** The things that already exist to do about it. */
function investigationActions(payload, uid, options) {
  const rows = [
    { label: "Its section", href: `#${elementAnchor(uid)}`,
      text: "open" },
  ];
  const step = (payload.next_steps ?? []).find(
    (entry) => (entry.argv ?? []).includes(uid));
  if (step) {
    rows.push({ label: "Published next step", text: shellLine(step.argv) });
  } else {
    // The command a reader would type anyway, and the one the blast box
    // runs when there is a server. Shown as text rather than as a dead
    // control, which is `UX-194`'s rule.
    rows.push({ label: "What rebuilds if you touch it",
                text: shellLine(["bga", "blast", uid]) });
  }
  return rows;
}

// ------------------------------------------------- UX-372: the reader

/**
 * `UX-372`: **the page had one reader.**
 *
 * It opened "What should I do?" and answered it once, for whoever was
 * looking. Measured on `macro_micro`, the three top actions are the
 * same advice three times - shorten this element, then that one, then
 * the third - which is the right answer for the person who can change
 * `core.bst` and no answer at all for the CI owner, whose lever is
 * `capacity-recommendation`, finding nine of eleven.
 *
 * Nothing here decides anything. `payload.readers` is the producer's
 * index - which reader, their question, and the finding that is their
 * biggest lever on this run - so choosing a reader is a lookup. A page
 * that ranked severities of its own would be a second decision-maker
 * and the CI comment would route differently from the report
 * (Direction 7).
 *
 * **The default answers.** With nobody chosen the chapter is what it
 * was, byte for byte: this must not become a page that says nothing
 * until a form is filled in.
 */
function readerLead(payload, entry) {
  const finding = (payload?.findings ?? [])
    .find((f) => f?.id === entry?.leads_with);
  if (!finding) return null;
  const block = document.createElement("div");
  block.className = "reader-lead";
  block.setAttribute("data-role", "reader-lead");
  block.setAttribute("data-reader", entry.id);
  block.setAttribute("data-finding", finding.id);
  const asked = document.createElement("p");
  asked.className = "muted";
  asked.textContent = entry.question ?? "";
  const said = document.createElement("p");
  const answer = document.createElement("a");
  answer.setAttribute("href", `#${findingAnchor(finding.id)}`);
  answer.textContent = finding.title ?? finding.id;
  said.append(answer);
  block.append(asked, said);
  return block;
}

/** `UX-668`: the picker, over the readers this run has something for -
 *  wired into the header's identity line (styleguide §4 rule 7), not
 *  drawn in the panel. Fewer than two is not a choice, so nothing is
 *  drawn - `UX-194`'s dead-control rule. `slot` is where the answer
 *  still lands, inside the decision panel. */
function wireReaderControl(payload, slot) {
  const readers = (Array.isArray(payload?.readers) ? payload.readers : [])
    .filter((entry) => readerLead(payload, entry));
  const host = document.getElementById("run-producer");
  if (readers.length < 2 || !host) return;
  const select = document.createElement("select");
  select.className = "top-n";
  select.setAttribute("data-role", "reader");
  for (const [value, text, question] of [["", "anyone", null],
      ...readers.map((e) => [e.id, e.label, e.question])]) {
    const option = document.createElement("option");
    option.setAttribute("value", value);
    option.textContent = text;
    // `UX-822` (styleguide §5b): the question the `readers` table used
    // to spell out in its own column, on the option itself - the one
    // copy, where the choice is made.
    if (question) option.title = question;
    select.append(option);
  }
  const label = document.createElement("label");
  label.textContent = "I am ";
  labelFor(label, select, "reader");
  // The question is the chosen role's description, in place - no door,
  // this is one line already.
  const question = document.createElement("span");
  question.className = "muted";
  question.setAttribute("data-role", "reader-question");
  // `UX-1024`: a separator beside an empty node is a mark with nothing
  // to mark - "anyone" (the landed choice) has no question, so the
  // dash hides with it rather than standing alone before an empty span.
  const sep = document.createElement("span");
  sep.textContent = " — ";
  sep.setAttribute("data-role", "reader-sep");
  const questionFor = (value) => readers.find((e) => e.id === value)
    ?.question ?? "";
  const setQuestion = (value) => {
    const text = questionFor(value);
    question.textContent = text;
    // `UX-2927`: the compact header has no room for the question, so the control carries it.
    select.title = text;
    sep.hidden = !text;
  };
  select.addEventListener?.("change", () => {
    applyReader(payload, slot, select.value);
    setQuestion(select.value);
  });
  setQuestion(select.value);
  const wrap = document.createElement("span");
  wrap.className = "reader-picker";
  wrap.append(label, select, sep, question);
  host.append(" ", wrap);
  // `UX-828`: `host` starts `hidden` now that it holds only the picker
  // - the producer stamp that used to unhide it moved to the footer.
  host.hidden = false;
}

/** The document the picker sits in, walked rather than looked up: the
 *  slot is inside `#report` and `applyRole` acts on the whole of it. */
function reportRoot(node) {
  let at = node;
  while (at && at.getAttribute?.("id") !== "report") {
    at = at.parentElement ?? at.parentNode ?? at._parent ?? null;
  }
  return at;
}

/** Put the chosen reader's biggest lever in `slot`, or empty it - and
 *  `UX-643`: promote what that reader reads, fold the rest.
 *
 *  The `R1`-`R5` tag is the published index's own `role`, so the page
 *  spells the reader the same way `findings.READERS` does. */
export function applyReader(payload, slot, reader) {
  const entry = (payload?.readers ?? []).find((e) => e?.id === reader);
  const block = entry ? readerLead(payload, entry) : null;
  slot.replaceChildren(...(block ? [block] : []));
  slot.setAttribute("data-reader", reader || "");
  const root = reportRoot(slot);
  if (root) applyRole(root, entry?.role ?? null);
  return block;
}

/** `UX-4483`: how long, how much and on what, from published fields; an absent one is left out. */
function buildFacts(payload, options) {
  const { cache = {}, build_over_time: ran = {}, total_duration_us: total } = payload;
  const facts = [
    typeof cache.built_elements === "number"
      ? `${plural(cache.built_elements, "element")} built, ${tally(cache.cached_elements ?? 0)} from the cache` : null,
    ran.builders ? plural(ran.builders, "builder") : null,
    ran.cores ? plural(ran.cores, "core") : null,
  ].filter(Boolean).join(" \u00b7 ");
  // `UX-1257`: the delta, linking the compare chapter that leads with it and its verdict; drawn once each.
  const delta = "comparison" in options ? compareDelta(options.comparison) : null;
  const first = "comparison" in options && !delta && !options.comparison && !options.refused;
  return el("div", { class: "build-facts" },
    typeof total === "number" ? el("p", { class: "build-length", "data-field": "total_duration_us", "data-raw": String(total) },
                                   duration(total)) : null,
    facts ? el("p", { class: "muted", "data-role": "build-facts" }, facts) : null,
    delta ? el("p", { "data-role": "compare-lead" }, el("a", { href: "#chapter-compare" }, delta))
      : first ? el("p", { class: "muted", "data-role": "compare-lead" }, "No earlier run to compare against.") : null);
}

/** What the cores did, beside the diagnosis: only past a twentieth of the build. */
function coresClause(envelope) {
  if (!envelope?.available) return null;
  const { cores, overcommitted_share: over, underutilized_share: idle } = envelope;
  if (over >= 0.05) return `The ${plural(cores, "core")} had more work than they could run for ${quantity(over, "share")} of the build.`;
  return idle >= 0.05 ? `A core stood idle while there was work to run for ${quantity(idle, "share")} of the build.` : null;
}

/** `UX-4482`: the chain, the elements building and the cores busy, on one time axis. */
function renderOverTime(ran) {
  if (!ran?.elements_building?.length) return null;
  const { span_us: span, chain = [], builders, cores, busy_cores: busy } = ran;
  const of = (mean, top, noun) => `${mean.toFixed(1)} of ${plural(top, noun)}`;
  const short = (uid) => uid.split(/[/:]/).pop().replace(/\.bst$/, "");
  const at = (series, us) => series?.[Math.min(series.length - 1, Math.floor(us / span * series.length))] ?? "\u2014";
  const building = builders ? of(ran.elements_building_mean, builders, "builder") : `${ran.elements_building_mean.toFixed(1)} on average`;
  const used = busy ? (cores ? of(ran.busy_cores_mean, cores, "core") : `${ran.busy_cores_mean.toFixed(1)} on average`) : null;
  const rows = [
    chain.length ? { label: "Critical path", note: plural(chain.length, "element"), marks: chain.map((step) => ({
      at: step.start_offset_us / span, wide: step.duration_us / span,
      name: step.element_uid, short: short(step.element_uid), text: duration(step.duration_us) })) } : null,
    { label: "Elements building", note: building, values: ran.elements_building, top: builders },
    busy ? { label: "Cores busy", note: used, values: busy, top: cores } : null,
  ].filter(Boolean);
  return lanes(rows, {
    ticks: ["0", duration(span / 2), duration(span)],
    sentence: `The build over ${duration(span)}: ${building} building`
      + (used ? `, ${used} busy` : "") + (chain.length ? `, ${plural(chain.length, "element")} on the critical path` : "") + ".",
    twin: [["Critical path", "Start", "Took", "Building then", ...(busy ? ["Cores busy then"] : [])],
      chain.map((step) => [step.element_uid, duration(step.start_offset_us), duration(step.duration_us),
        at(ran.elements_building, step.start_offset_us), ...(busy ? [at(busy, step.start_offset_us)] : [])])],
  });
}

export function renderDecision(payload, investigate = null, copy = null,
                               options = {}) {
  const headline = payload?.headline;
  if (!headline || !headline.diagnosis) return null;

  const section = document.createElement("section");
  section.className = "decision";
  section.setAttribute("data-section", "decision");
  section.setAttribute("id", "decision");
  section.setAttribute("data-diagnosis", headline.diagnosis);

  section.append(buildFacts(payload, options));
  const cores = coresClause(payload?.utilization_envelope);
  section.append(el("p", { class: "diagnosis" },
    el("span", { "data-field": "headline.sentence" }, headline.sentence ?? ""),
    cores ? el("span", { "data-field": "utilization_envelope.verdict" }, ` ${cores}`) : null));

  // `UX-372`: and, for a reader who says who they are, their own
  // biggest lever. Below the diagnosis, which is true for everyone.
  // `UX-668`: the control that picks the reader is wired into the
  // header now; this slot only holds the answer.
  const slot = document.createElement("div");
  slot.setAttribute("data-role", "reader-slot");
  section.append(slot);
  wireReaderControl(payload, slot);

  // UX-229: and why. Directly under the claim it explains, folded -
  // the panel is a decision, and the chain is what a reader opens
  // after doubting one.
  const chain = renderProvenance(headline.provenance,
                                 { schema: options.reportSchema });
  if (chain) section.append(chain);

  const picture = renderOverTime(payload?.build_over_time);
  if (picture) section.append(picture);

  section.append(el("h2", {}, "What to fix first"));
  const fix = el("div", { class: "decision-fix" });
  section.append(fix);
  // `UX-4624`: the fixes with an element are the plan's rows, and what ranked each is one fold under them.
  // Where the path does not set the length, its plan is a question of its own, under the ranked fixes.
  const plan = headline.diagnosis === "chain_bound" ? options.plan?.querySelector("ol.horizon") : null;
  const seats = new Map([...plan?.children ?? []].map((row) => [row.getAttribute("data-element"), row]));
  const planned = [...seats.keys()];
  const ranked = el("ol", { class: "actions" });
  const why = options.plan && el("details", { class: "rest plan-why", "data-fold": "rest" }, el("summary", {}, plan ? "Why this order" : "What if I fix these?"), plan ? ranked : options.plan);

  // `UX-4494`: one list. A published step stands in the row of the fix it runs; one of its own keeps its place among them.
  const steps = Array.isArray(payload?.next_steps) ? payload.next_steps : [];
  const own = (step, action) => (action?.element_uid ? step.argv?.[1] === "blast" && step.argv[2] === action.element_uid
    // Two capacity fixes share one finding, so the step is matched by the fix its reason states.
    : Boolean(action?.step) && String(step.reason ?? "").includes(action.step));
  const actions = Array.isArray(headline.top_actions) ? headline.top_actions : [];
  const loose = [...steps];
  const ran = new Map(actions.map((action) => {
    const at = loose.findIndex((step) => own(step, action));
    return [action, at < 0 ? undefined : loose.splice(at, 1)[0]];
  }));
  const list = el("ol", { class: "actions" });
  const lead = actions.length ? steps.findIndex((step) => !loose.includes(step)) : 0;
  const alone = (some) => list.append(...some.map((step) => stepRow(step, copy, payload, options.reportSchema)));
  alone(loose.filter((step) => lead > steps.indexOf(step)));
  if (actions.length) {
    // `UX-371`: **the rule that ranked them, once.**
    //
    // `renderWhyRanked` draws the provenance of the finding each
    // action came from, and on every run measured they all come from
    // one finding - so the same record was rendered once per row.
    // Counted on `macro_micro` with everything open: 6 copies of "No
    // named threshold; computed in ..." in this chapter alone, and 3
    // of the finding's title, all of it on the first screen. A reader's
    // first impression of the page was the same two sentences three
    // times.
    //
    // Where the actions come from different findings the rule is not
    // shared and the old per-row placement is right, so this is a
    // branch rather than a move.
    const claim = actions[0]?.finding_id;
    const shared = claim && actions.every((a) => a?.finding_id === claim)
      ? (payload?.provenance ?? []).find((e) => e?.claim === claim)
      : null;
    // `UX-1146`: a finding naming two or more of the actions is said
    // once, under the list, rather than inside each of their folds.
    const facts = elementFacts(payload);
    const namedBy = new Map();
    for (const [index, action] of actions.entries()) {
      for (const finding of facts.get(action?.element_uid)?.findings ?? []) {
        if (!namedBy.has(finding.id)) namedBy.set(finding.id, { finding, ranks: [] });
        namedBy.get(finding.id).ranks.push(index + 1);
      }
    }
    const common = [...namedBy.values()].filter((entry) => entry.ranks.length > 1);
    const blast = steps.find((step) => step.argv?.[1] === "blast");
    const cpus = payload.run_instance?.priced_cpus;
    const logical = cpus?.count;
    const took = payload?.elements?.element_durations ?? {};
    const longest = Math.max(1, ...actions.map((a) => took[a?.element_uid] ?? a?.saving_us ?? 0));
    for (const [index, action] of actions.entries()) {
      // UX-227: the row names the element; the fold under it answers
      // *why this one*, from the same published fields the rest of the
      // document draws.
      const block = renderWhyRanked(
        payload, action,
        { ...options, rank: index + 1, ranking: shared && claim,
          said: new Set(common.map((entry) => entry.finding.id)) });
      // Said once, in the first fold: a line under the list pushes the next step down a phone's screen (UX-3735).
      if (index === 0 && logical > 0) {
        block?.append(el("p", { class: "muted" },
          "Core-hours: an estimate, the time saved x " + (cpus.source === "declared"
            ? `the ${tally(logical)} CPUs declared for this build.`
            : `this host's ${tally(logical)} logical CPUs, as if the build had them to itself.`)));
      }
      const step = ran.get(action);
      const argv = step?.argv ?? (blast && action?.element_uid ? blast.argv.with(2, action.element_uid) : null);
      const command = argv && commandLine(argv, { copy, label: COPY });
      const seat = seats.get(action?.element_uid);
      const from = step && followsFrom(step.follows_from, payload, options.reportSchema);
      const row = actionRow(action, investigate, block, options.store?.build_rate ?? options.buildRate, logical,
                            { took: took[action?.element_uid], longest, step, from, command: seat && command ? [command[0]] : command });
      (seat ? ranked : list).append(row);
      if (!seat) continue;
      const worth = row.querySelector(".worth");
      if (worth && !seat.hasAttribute("data-makespan-after-us")) seat.append(el("span", { class: "worth" }, `${worth.textContent}${/_us$/.test(worth.getAttribute("data-field")) ? ", on its own" : ""}`));
      if (command?.[1]) seat.append(command[1]);
      seats.delete(action.element_uid);
    }
    // A step of the plan nothing ranked: the same command, for its element.
    for (const [uid, seat] of blast ? seats : []) {
      seat.append(...commandLine(blast.argv.with(2, uid), { copy, label: COPY }).slice(1));
    }
    fix.append(...[list, plan && options.plan].filter(Boolean));
    const question = headline.top_question;
    if (question) {
      // UX-2848: an edge worth more than every row is asked beside them, never ranked as a fix.
      fix.prepend(renderAsk(question, copy, options.run));
    }
    if (plan) options.plan.prepend(el("p", {}, `${question || list.children.length ? "Or make" : "Make"} these faster, in this order.`));
    // What joins the path is why the savings stop adding up, so it is the plan's reason too.
    if (plan) why.append(...options.plan.querySelectorAll("details.rest"));
    if (common.length) (plan ? why : fix).append(renderSaidOnce(common));
    // Below the list it explains, not above it: the reader came for
    // the actions. `UX-1156`: the rule is drawn once, in `#provenance`.
    if (shared?.rule) {
      (plan ? why : fix).append(el("p", { "data-role": "ranking-rule", "data-provenance": claim },
                        el("a", { href: `#provenance-${claim}` }, "How these were ranked")));
    }
    if (why) fix.append(why);
  } else if (options.plan) fix.append(options.plan);

  const later = loose.filter((step) => lead <= steps.indexOf(step)).map((step) => stepRow(step, copy, payload, options.reportSchema));
  // `UX-4630`: a step about an element of the plan is behind the plan's one line, for its row already says why; any other stands under it.
  if (plan && actions.length) {
    const about = loose.filter((step) => lead <= steps.indexOf(step)).map((step) => planned.some((uid) => `${step.argv?.join(" ")} ${step.reason}`.includes(uid)));
    for (const [box, some] of [[why, later.filter((_, at) => about[at])], [options.plan, later.filter((_, at) => !about[at])]]) {
      if (some.length) box.append(el("ol", { class: "actions" }, some));
    }
  }
  else list.append(...later);
  if (!list.children.length) list.remove(); else if (!list.parentElement) fix.prepend(list);
  if (steps.length) {
    // `UX-1146`: the `next_steps` question, asked here once; the rail links it as this section's sub-entry.
    const asked = list.parentElement && !plan ? list : fix;
    for (const [name, value] of [["id", "decision-next"], ["data-rail-sub", "next_steps"], ["aria-label", "What should I run next?"], ["role", asked === fix ? "group" : null]]) if (value) asked.setAttribute(name, value);
    const first = fix.querySelector("ol button.copy-step");
    if (first) first.className = "copy-step primary";
    // UX-2854: a page that travels names the run by this word, and says what it stands for.
    if (steps.some((step) => step.argv?.includes("RUN"))) {
      const held = plan && actions.length ? why : null;
      if (held) held.children[0].textContent = "Why this order, and how to run the commands";
      (held ?? fix).append(el("p", { class: "muted", "data-role": "run-word" },
                    "RUN in a command stands for this capture's run directory on your machine: ",
                    "the one that holds graph.json and trace.json."));
    }
  }
  return section;
}

const COPY = "Copy command";

/** `UX-4624`: the one dependency worth more than any fix, above them, with the command that replays the build without it. */
function renderAsk(question, copy, run = "RUN") {
  const [ask, ...rest] = question.text.split(/(?<=\?) /);
  const [, button] = commandLine(["bga", "whatif", run, "--drop-edge", question.predecessor, question.element_uid], { copy, label: COPY });
  return el("div", { class: "ask", "data-role": "top-question", "data-raw": String(question.removed_us) },
    el("p", {}, ...linkNames(ask, [question.element_uid, question.predecessor], new Set())),
    el("span", { class: "worth num", "data-field": "headline.top_question.removed_us", "data-raw": String(question.removed_us) }, `\u2212${duration(question.removed_us)}`), button,
    el("p", { class: "muted" }, `${rest.join(" ")} `, el("a", { href: `#${findingAnchor(question.finding_id)}` }, "Why")));
}

/** `UX-4494`: a published step that runs no listed fix, as a row of its own: where it came from, why, and its command. */
function stepRow(step, copy, payload, reportSchema) {
  const from = followsFrom(step.follows_from, payload, reportSchema);
  const short = (payload.findings ?? []).find((one) => one.id === step.follows_from)?.step?.text;
  const [code, button] = commandLine(step.argv, { copy, label: COPY });
  const reason = el("p", { class: "why muted" }, step.reason ?? "");
  return el("li", { class: "next-step", "data-step": step.id ?? "", "data-follows-from": step.follows_from ?? "" },
    from, short ? el("p", { class: "why muted" }, short) : reason, button,
    short || code ? el("details", { class: "why-ranked", "data-fold": `step-${step.id}` }, el("summary", {}, "Why"), short ? reason : null, code) : null);
}

/**
 * `UX-669`: where a step came from, as a link a reader can follow.
 *
 * `follows_from` names either a published section or a finding id. A
 * section is linked by its own question - never its key, which is
 * §4b's rule and the raw `critical_path_detail` a reader met in the
 * table this replaces. A finding links its own card, by its name.
 */
function followsFrom(name, payload, reportSchema) {
  if (!name) return null;
  const link = document.createElement("a");
  link.className = "from";
  if (payload && name in payload) {
    link.setAttribute("href", `#${name}`);
    link.textContent = heading(name, hintsOf(childNode(reportSchema, name))).label;
    return link;
  }
  const finding = (payload?.findings ?? []).find((one) => one.id === name);
  if (!finding) return null;
  // `UX-1156`: the finding named and linked to its card, whose title is its one drawing.
  const named = findingLink(finding);
  named.className = link.className;
  return named;
}

/** `UX-1276`: one build's saving as agent-hours a day at the store's declared rate; null with no rate. */
function agentHours(field, savingUs, rate) {
  if (typeof savingUs !== "number" || typeof rate?.per_day !== "number") return null;
  const hours = savingUs / 1e6 * rate.per_day / 3600;
  return el("span", { class: "worth num", "data-field": `${field}.agent_hours`, "data-raw": String(hours) },
    `≈ ${hours >= 10 ? tally(Math.round(hours)) : Number(hours.toPrecision(2))} agent-hours/day `
    + `(${tally(rate.per_day)} builds/day, ${rate.source})`);
}

/** One build's saving in core-hours, the CPUs it reserves for that long, and a day's at the declared rate. */
function coreHours(field, savingUs, cores, rate) {
  if (typeof savingUs !== "number" || !(cores > 0)) return null;
  const said = (us) => {
    const value = us / 3.6e9 * cores;
    if (value > 0 && value < 0.00005) return "under 0.0001";
    return value >= 100 ? tally(Math.round(value)) : String(Number(Number(value.toPrecision(3)).toFixed(4)));
  };
  const day = typeof rate?.per_day === "number" ? `, ${said(savingUs * rate.per_day)} a day` : "";
  return el("span", { class: "worth num core-hours", "data-field": `${field}.core_hours`, "data-raw": String(savingUs / 3.6e9 * cores) },
    `≈ ${said(savingUs)} core-hours${day}`);
}

function actionRow(action, investigate, whyBlock = null, rate = null, cores = null, { took, longest, step, from, command } = {}) {
  const row = document.createElement("li");
  row.className = "action";
  if (step) for (const [name, value] of [["data-step", step.id], ["data-follows-from", step.follows_from]]) row.setAttribute(name, value ?? "");
  row.setAttribute("data-element", action.element_uid ?? "");
  row.setAttribute("data-finding", action.finding_id ?? "");

  // UX-216: the decision panel names an element; naming it and not
  // linking it is the gap this item closes.
  if (action.element_uid) {
    row.append(el("a", { href: `#${elementAnchor(action.element_uid)}` }, el("code", {}, action.element_uid)));
  } else if (action.step) {
    // `UX-1244`: a capacity-bound run's builders step names no element.
    row.append(el("span", { "data-field": "step" }, action.step));
  }

  // UX-1274: a replayed gain is said as a replay and priced a day as a saving is; a reach is not priced.
  const [field, text] = typeof action.saving_us === "number" ? ["saving_us", `saves up to ${duration(action.saving_us)}`]
    : typeof action.replayed_delta_us === "number"
      ? ["replayed_delta_us", `replays ${duration(action.replayed_delta_us)} shorter`]
      : typeof action.downstream_count === "number"
        ? ["downstream_count", `${tally(action.downstream_count)} downstream`] : [];
  if (!field && action.element_uid) row.append(el("span", { class: "worth" }, "no saving on its own"));
  if (field) {
    row.append(el("span", { class: "worth num", title: field === "saving_us" ? CEILING : null, "data-field": field, "data-raw": String(action[field]) }, text));
    const share = (us) => `${us / longest * 100}%`;
    if (field === "saving_us" && took > 0 && action[field] <= took) {
      // The saving inside what the element took; the words beside it say both.
      const bar = el("span", { class: "saving-bar", "aria-hidden": "true" }, el("span", {}), el("span", {}));
      bar.children[0].style.width = share(took);
      bar.children[1].style.width = share(action[field]);
      row.append(bar);
      // On the Why's own line, where there is one.
      const line = whyBlock ? whyBlock.children[0] : row;
      if (whyBlock) line.append(" \u00b7 ");
      line.append(el("span", { class: "worth took", "data-field": "elements.element_durations", "data-raw": String(took) },
        action[field] < took ? `of its ${duration(took)}, then another chain is the longest` : `all of its ${duration(took)}`));
    }
    const perDay = field !== "downstream_count" && agentHours(field, action[field], rate);
    if (perDay) row.append(perDay);
    const cost = field !== "downstream_count" && coreHours(field, action[field], cores, rate);
    // `UX-4494`: an estimate, so it is in the Why.
    if (cost) (whyBlock ?? row).append(cost);
  }

  // `UX-1019`: **one "why" control.** `whyBlock` (`renderWhyRanked`)
  // already answers "why this one" in place; the plain link to
  // `#findings` is the fallback for the row it has nothing to say for
  // (`UX-194`'s dead-control rule) - never both.
  if (!whyBlock) {
    const why = document.createElement("a");
    why.className = "why";
    why.setAttribute("href", action.element_uid || !action.finding_id
      ? "#findings" : `#${findingAnchor(action.finding_id)}`);
    why.textContent = "why";
    row.append(why);
  }

  // UX-204's transport, where there is a timeline behind it.
  if (investigate && action.element_uid) {
    const button = investigate(action);
    if (button) row.append(button);
  }
  // `UX-4494`: the copy control in the row, the command and why it is the next one in its fold.
  if (command) {
    const [code, button] = command;
    if (button) row.append(button);
    const said = step ? el("p", { class: "why muted" }, step.reason ?? "", from ? " from: " : null, from) : null;
    if (whyBlock) whyBlock.children[0].after(...[said, code].filter(Boolean)); else row.append(...[said, code].filter(Boolean));
  }
  if (whyBlock) row.append(whyBlock);
  return row;
}

