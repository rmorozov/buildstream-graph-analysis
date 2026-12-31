// `UX-4650`, `UX-4660`: part F of the page, what each statement rests on, and every figure of the run.
import { shellLine } from "./controls.js";
import { elementFacts, elementHistory, resolvePath } from "./element.js";
import { childNode, doubts, el, hintsOf, pathLabel, pathTrail, quantity, quantityAt, tally, title } from "./format.js";
import { trustChecks } from "./pairs.js";
import { elementAnchor } from "./primitives.js";
import { note } from "./rows.js";
import { sectionOf } from "./sections.js";
import { listTable, renderStructured } from "./structured.js";
import { plural } from "./tables.js";
import { many } from "./views.js";
import { alsoFound, asked, factText, rowsOf, serve, shownValue } from "./findings.js";

/** What was checked of this run, and what to watch for; it stands open, as the chapter is asked for it. */
function checks(context) {
  const { payload } = context;
  const drawn = trustChecks(payload);
  if (!drawn) return null;
  const section = el("section", { "data-section": "confidence", id: "confidence", "data-rail": "prove" }, el("h2", {}, "What was checked?"), drawn);
  // The blocks these lines took the place of are addresses of them.
  section.append(...["violations", "timestamp_agreement", "duration_resolution", "plane2_coverage", "element_join_coverage"]
    .filter((key) => (key === "violations" ? !payload[key]?.length : payload[key]))
    .concat(["hard-gates", "static-census", "elements-unassessable", "host-manifest", "build-class", "producer", "jobserver", "contracts"].map((part) => `confidence--${part}`))
    .map((id) => el("span", { id })));
  return serve(section, ["confidence"], context);
}

/** Records that contradict each other, and the verdicts another reading of the same run does not share. */
function contradictions(context) {
  const { payload, schemas } = context, rows = payload.violations ?? [];
  if (!rows.length) return null;
  const { apart, unfit, stopped } = doubts(payload), deciding = rows.filter((row) => row.decides).length;
  return asked({ id: "violations", question: "What does not agree?", json: ["violations"], findings: ["build-failed", "failed-task-time"], grade: "warning",
    answer: [apart ? plural(apart, "contradiction") : null, unfit ? `${plural(unfit, "warning")} that the machine did not fit the work` : null, stopped ? "the build did not finish" : null,
      deciding ? `${many(deciding, "of them bears", "of them bear")} on the advice above` : null].filter(Boolean).join("; ") + ".",
    body: () => listTable("violations", rows, hintsOf(schemas?.[payload.schema]?.properties?.violations), schemas?.[payload.schema]?.properties?.violations) }, context);
}

/** One statement of the page: its rule in a sentence, its threshold, and the figures it was read from. */
function statement({ claim, rule = {}, evidence = [], unpublished_inputs: hidden = [], document: from }, schema) {
  const read = evidence.map((ref) => `${pathLabel(schema, ref.path)} ${ref.resolved === false ? "(not in this report)" : ref.elided ?? shownValue(ref.value, quantityAt(schema, ref.path))}`);
  const compared = rule.observed_path ? `${pathLabel(schema, rule.observed_path)} ` : "";
  const rests = [rule.name ? `Line: ${compared}${rule.comparison ?? "="} ${[rule.threshold].flat().map((one) => shownValue(one, rule.threshold_quantity)).join(" and ")}.` : compared ? `Needs: ${compared}${rule.comparison}.` : null,
    read.length ? `Read from: ${read.join("; ")}.` : null, hidden.length ? `Also read, not in this report: ${hidden.map((path) => pathLabel(schema, path)).join(", ")}.` : null].filter(Boolean);
  return el("li", { id: `provenance-${claim}`, "data-provenance": claim, "data-document": from, "data-rule": rule.name ?? "", "data-module": rule.module ?? "" },
    el("span", { "data-raw": claim }, title(claim ?? "")), el("span", {}, rule.sentence ?? "Computed, with no rule."), rests.length ? el("small", { title: [rule.observed_path, ...evidence.map((ref) => ref.path), ...hidden].filter(Boolean).join(", ") }, rests.join(" ")) : null);
}

const STATEMENTS_SHOWN = 8;

function statements(context) {
  const { payload, schemas } = context, records = (Array.isArray(payload.provenance) ? payload.provenance : []).filter((one) => one?.rule);
  if (!records.length) return null;
  return asked({ id: "provenance", question: "What is each statement based on?", json: ["provenance"], answer: `${many(records.length, "statement")}, each with its rule.`,
    body: () => {
      const lines = records.map((one) => statement(one, schemas?.[payload.schema]));
      return firstOf(lines, STATEMENTS_SHOWN, "statements");
    } }, context);
}

/** The first `shown` of `lines`, and the rest one press away. */
function firstOf(lines, shown, noun) {
  const list = el("ul", { class: noun }, lines.slice(0, shown));
  if (lines.length <= shown) return list;
  const more = el("button", { type: "button", class: "more-lines", "data-folded": String(lines.length - shown), "data-noun": noun }, `All ${tally(lines.length)} ${noun}`);
  more.addEventListener?.("click", () => { list.append(...lines.slice(shown)); more.remove(); });
  return [list, more];
}

/** Where and how the run was captured, and by what. */
function captured(context) {
  const { payload } = context, { host_manifest: host = {}, started_at: at, reused_commands: reused, run_dir: where, build_class: kind, producer: by } = payload.run_instance ?? {};
  const { producer } = payload, tools = host?.toolchain ?? {}, again = Object.keys(reused ?? {}).length;
  const facts = [host?.cpu_model ? `${host.cpu_model}, ${/physical/.test(host.cpu_label) ? host.cpu_label.replace(/physical$/, "$& cores") : many(host.cpu_count, "core")}` : null, host?.memory_bytes ? quantity(host.memory_bytes, "bytes") : null].filter(Boolean);
  if (!facts.length && !producer && !at) return null;
  const variant = Object.entries(kind?.variant ?? {}).map(([name, value]) => `${name}=${value}`);
  return asked({ id: "run_instance", question: "Where and how was it captured?", also: ["producer", "evidence"], json: ["run_instance", "producer"],
    answer: `${[facts.join(", ") || "The machine is not recorded", by?.version ? `captured by ${by.tool} ${by.version}` : null].filter(Boolean).join("; ")}.`,
    body: () => [at ? note(`It began at ${at}.`) : null, where ? note(`Its files are in ${where}.`) : null, payload.plane2_coverage && payload.plane2_absence ? note(payload.plane2_absence) : null,
      note([tools.bst ? `BuildStream ${tools.bst}` : null, tools.bwrap, tools.cc, host?.kernel_release ? `kernel ${host.kernel_release}` : null, host?.distro_id].filter(Boolean).join(", ").replace(/$/, ".").replace(/^\.$/, "No tool's version was recorded.")),
      kind?.type ? note(`Compared with other builds of the type ${[kind.type, ...variant].join(", ")}.`) : null,
      again ? note(`${many(again, "element")} took stored output.`) : null,
      producer?.version ? note(`This report was written by ${producer.tool} ${producer.version}, as ${payload.schema}.`) : null] }, context);
}

//: A list of values this short is one figure; a longer one, and any list of records, is a table.
const LIST_INLINE = 6;
const plain = (value) => value === null || typeof value !== "object";

/** `UX-4660`: every value of `payload`: `figures` are `{ path, value }` of one value each, `tables` are `{ path, value, node }` of many. */
export function figuresOf(payload, schema) {
  const figures = [], tables = [];
  const walk = (value, node, path) => {
    if (plain(value) || (Array.isArray(value) && value.length <= LIST_INLINE && value.every(plain))) { figures.push({ path, value }); return; }
    // A map keyed by data, and a list, is a population; a record's own fields are figures.
    if (Array.isArray(value) || (node?.additionalProperties && !node.properties)) { tables.push({ path, value, node }); return; }
    if (!Object.keys(value).length) { figures.push({ path, value: null }); return; }
    for (const [key, held] of Object.entries(value)) walk(held, childNode(node, key), path ? `${path}.${key}` : key);
  };
  // `fingerprint` matches one published analysis with another and answers nothing a reader asks; a finding is a card, with what it rests on.
  walk(Object.fromEntries(Object.entries(payload).filter(([key]) => key !== "fingerprint" && key !== "findings")), schema, "");
  return { figures, tables };
}

const sizeOf = (value) => (Array.isArray(value) ? value.length : Object.keys(value).length);
const FIGURES_SHOWN = 12, SAID_UNDER = 10;

function everyFigure(context) {
  const { payload, schemas } = context, schema = schemas?.[payload.schema];
  const { figures, tables } = figuresOf(payload, schema), top = (path) => path.split(".")[0];
  // `UX-536`: with no Plane 2 these are not zeros that were measured.
  const unseen = payload.plane2_coverage ? /^$/ : /^element_join_coverage\./;
  const named = ({ path }) => (path.includes(".") ? [title(top(path)), pathTrail(schema, path).split(" \u203a ").slice(1).join(" \u203a ")] : ["Run", pathLabel(schema, path)]);
  const said = ({ path, value }) => (Array.isArray(value) ? value.map((one) => shownValue(one)).join(", ") || "none" : value === null ? "none" : value === 0 && unseen.test(path) ? "not captured" : shownValue(value, typeof value === "number" ? quantityAt(schema, path) : undefined));
  const about = (path) => path.split(".").reduce((node, key) => childNode(node, key), schema)?.description;
  return asked({ id: "figures", question: "Every figure of this run", also: ["summary", "document_shape", "task_durations_us", "wall_clock_share_us"], answer: `${many(figures.length, "figure")} and ${many(tables.length, "table")}, in one list you can search.`,
    body: () => {
      const box = el("input", { type: "search", class: "table-filter", name: "figures", placeholder: "Search the figures", "aria-label": "Search the figures" });
      const list = el("ul", { class: "figures" }), told = el("p", { class: "note", role: "status" });
      const all = el("button", { type: "button", class: "more-lines", "data-noun": "figures" });
      const line = (one, explain) => {
        const [part, name] = named(one);
        return el("li", { "data-figure": one.path }, el("span", { class: "muted" }, part), el("span", {}, name, explain && about(one.path) ? el("small", {}, ` ${about(one.path)}`) : null),
          el("span", { class: "num", "data-raw": plain(one.value) ? String(one.value) : null }, said(one)));
      };
      const words = figures.map((one) => `${one.path} ${named(one).join(" ")} ${said(one)}`.toLowerCase());
      const fill = (whole = false) => {
        const asks = box.value.trim().toLowerCase().split(/\s+/).filter(Boolean), hits = figures.filter((one, at) => asks.every((ask) => words[at].includes(ask)));
        const shown = whole ? hits : hits.slice(0, FIGURES_SHOWN);
        list.replaceChildren(...shown.map((one) => line(one, asks.length && hits.length <= SAID_UNDER)));
        for (const row of tableLines) row.hidden = !asks.every((ask) => row.getAttribute("data-words").includes(ask));
        told.textContent = asks.length ? `${many(hits.length, "figure")} and ${many(tableLines.filter((row) => !row.hidden).length, "table")} match.` : "";
        all.hidden = shown.length === hits.length;
        all.setAttribute("data-folded", tally(hits.length - shown.length));
        all.textContent = `Show all ${tally(hits.length)}`;
      };
      const tableLines = tables.map(({ path, value, node }) => {
        const words = named({ path }), show = el("button", { type: "button", "data-show": path }, "Show");
        const row = el("li", { id: `table-${path}`, "data-figure": path, "data-words": `${path} ${words.join(" ")}`.toLowerCase() }, el("span", { class: "muted" }, words[0]), el("span", {}, words[1]),
          el("span", { class: "num" }, many(sizeOf(value), "row")), sizeOf(value) ? show : null);
        show.setAttribute("aria-label", `Show: ${words.filter(Boolean).join(", ")}`);
        show.addEventListener?.("click", () => {
          const drawn = (payload[path] && sectionOf(path, payload, schema)) || tableOf(path, value, node), address = document.getElementById(path);
          if (address?.tagName === "SPAN") { address.remove(); drawn.id = path; }
          (drawn.tagName === "TABLE" ? drawn : drawn.querySelector?.("table"))?.setAttribute("aria-label", words.filter(Boolean).join(" \u203a "));
          show.remove();
          row.append(drawn);
        });
        return row;
      });
      box.addEventListener?.("input", () => fill());
      all.addEventListener?.("click", () => fill(true));
      fill();
      return [box, told, list, all, el("ul", { class: "figures tables" }, tableLines)];
    } }, context);
}

/** One population as the table its schema declares. */
function tableOf(path, value, node) {
  const key = path.split(".").at(-1), records = Array.isArray(value) && value.length && value.every((one) => !plain(one) && !Array.isArray(one));
  return records ? listTable(path, value, hintsOf(node), node) : renderStructured(key, value, hintsOf(node), node, 0, path);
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
  // `UX-650`: **unmapped, deliberately.** It draws the context of whichever finding opened the page,
  // so its reader is that finding's, which the finding's own row already names.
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

/** The answer that stands beside this part's question while it is shut. */
export const partTrust = {
  id: "believe",
  // The one number this chapter exists to qualify, and the count
  // that most often explains it.
  answer({ payload }) {
    const primary = payload?.confidence?.primary;
    if (typeof primary !== "number") return null;
    const { ordering_violations: violations, band, task_coverage: timed, hard_gates: gates } = payload.confidence;
    const { apart, stopped } = doubts(payload);
    // `UX-2922`: a disagreement about the diagnosis or its advice is said before the chapter is opened.
    const bear = (payload.violations ?? []).filter((row) => row.decides).length;
    if (band === "high" && timed === 1 && !apart && !stopped && Object.values(gates ?? { none: false }).every(Boolean)) {
      return "High confidence: every recorded task was timed, and no check failed.";
    }
    return `${band ? `${band[0].toUpperCase()}${band.slice(1)} confidence: ` : ""}${quantity(primary, "share")} of this report resolves to `
      + "this run's own record"
      + (typeof violations === "number" && violations > 0
          ? `, and ${quantity(violations, "count")} recorded orderings `
            + "contradict the graph." : ".")
      + (bear ? ` ${bear === 1 ? "1 verdict disagrees" : `${tally(bear)} verdicts disagree`} with the advice above.` : "");
  },
  // The older blocks these rows say in one place each.
  sections: ["confidence", "violations", "evidence", "timestamp_agreement", "duration_resolution", "provenance", "plane2_coverage", "element_join_coverage",
    "summary", "run_instance", "producer", "document_shape"],
  draw(context) {
    return [...rowsOf([checks, contradictions, statements], context), alsoFound("believe", context.payload.findings), ...rowsOf([captured, everyFigure], context)];
  },
};
