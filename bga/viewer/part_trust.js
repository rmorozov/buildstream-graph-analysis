// `UX-4650`: part F of the page, what each statement rests on.
import { shellLine } from "./controls.js";
import { elementFacts, elementHistory, resolvePath } from "./element.js";
import { TERMS, doubts, el, quantity, tally, title } from "./format.js";
import { elementAnchor } from "./primitives.js";
import { plural } from "./tables.js";
import { declareReaders, many, statusLine } from "./views.js";
import { factText, renderProvenance } from "./findings.js";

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

// ------------------------------------------------- UX-372: the reader

/**
 * What this capture can support, before any number is believed.
 *
 * `UX-156`'s tone, and the place the refusal banners belong: an
 * interrupted or suspended run says so here rather than floating above
 * a report that looks otherwise ordinary.
 */
export function renderEvidence(payload) {
  const confidence = payload?.confidence ?? {};
  const instance = payload?.run_instance ?? {};
  const host = instance.host_manifest ?? {};
  const reason = instance.incomplete_reason;

  const rows = [];
  if (typeof confidence.primary === "number") {
    rows.push(["Confidence",
               `${(confidence.primary * 100).toFixed(0)}%`
               + (confidence.band ? ` (${confidence.band})` : ""),
               "confidence.primary"]);
  }
  if (typeof confidence.task_coverage === "number") {
    rows.push(["Task coverage",
               `${(confidence.task_coverage * 100).toFixed(0)}%`,
               "confidence.task_coverage"]);
  }
  // UX-202: Plane 2's half of "what can this capture support". Absent
  // when `analyze` had no Plane 2 report - and absent is the honest
  // rendering: a "0%" row would claim the hook saw nothing, when the
  // truth is that nobody looked.
  const plane2 = payload?.plane2_coverage;
  if (plane2 && typeof plane2.processes === "number") {
    rows.push([TERMS.plane2_processes,
               `${tally(plane2.processes)} processes`
               + (typeof plane2.opens_coverage === "number"
                  ? `, opens ${(plane2.opens_coverage * 100).toFixed(0)}%` : ""),
               "plane2_coverage.processes"]);
  }
  if (host.cpu_model) {
    rows.push(["Host",
               [host.cpu_model, host.cpu_label,
                host.memory_bytes
                  && `${Math.round(host.memory_bytes / 1024 ** 3)} GiB`]
                 .filter(Boolean).join(" · "),
               "run_instance.host_manifest"]);
  }
  if (instance.started_at) {
    rows.push(["Captured", instance.started_at, "run_instance.started_at"]);
  }
  const reused = Object.keys(instance.reused_commands ?? {}).length;
  if (reused) rows.push(["Reused", `${tally(reused)} element${reused === 1 ? "" : "s"} took stored output`, "run_instance.reused_commands"]);
  if (!rows.length && !reason) return null;

  const section = document.createElement("section");
  section.setAttribute("data-section", "evidence");
  section.setAttribute("id", "evidence");
  const heading = document.createElement("h2");
  heading.textContent = "What this run supports";
  section.append(heading);
  // `UX-650`: R4 - "is this number trustworthy" is R4's question and
  // this section is that question asked before any number is read. Its
  // rows are `confidence.*`, and four of the five findings whose
  // evidence lives there (`confidence`, `efficiency-score`,
  // `cache-hit-ratio`, `run-mode-incremental`) are `ci-gatekeeper`.
  declareReaders(section, ["R4"]);

  // UX-207: **the refusal renders once.** It used to appear here *and*
  // in `renderVerdict`, the same sentence in two banners - measured at
  // two `data-incomplete` nodes on an interrupted fixture. The banner
  // belongs above the decision, not inside a header a reader may have
  // collapsed, so `renderVerdict` keeps it and this stops drawing it.
  //
  // Everything else here compresses to one line: six rows at the top of
  // a page for values that matter only when they are alarming.
  const status = document.createElement("p");
  status.className = "status-line";
  status.setAttribute("data-role", "status");
  status.textContent = statusLine(payload);
  // `UX-2922`: a disagreement about the diagnosis or its recommendation is read before either is acted on.
  const deciding = (payload?.violations ?? []).filter((row) => row?.decides);
  if (deciding.length) {
    const link = el("a", { href: "#violations", "data-role": "disagreements",
      title: "With the diagnosis or its advice" }, deciding.length === 1 ? "1 verdict disagrees" : `${deciding.length} verdicts disagree`);
    status.append(" \u00b7 ", link);
  }
  section.append(status);

  const fold = document.createElement("details");
  fold.className = "evidence-detail";
  fold.setAttribute("data-fold", "evidence");
  // `UX-320` (styleguide §3a.1): this folds **published values** and
  // said only "The numbers behind that" - a rabbit hole whose depth the
  // reader could not see. `UX-318` gave the rule to the value folds
  // `renderStructured` builds; the conformance pass found this one,
  // built by hand here, outside it. One level, `rows.length` rows.
  fold.setAttribute("data-levels", "1");
  fold.setAttribute("data-rows", String(rows.length));
  const summary = document.createElement("summary");
  summary.textContent =
    `The numbers behind that · 1 level, ${plural(rows.length, "row")}`;
  fold.append(summary);

  const list = document.createElement("dl");
  list.className = "pairs";
  for (const [label, value, field] of rows) {
    const term = document.createElement("dt");
    term.textContent = label;
    const detail = document.createElement("dd");
    detail.setAttribute("data-field", field);
    detail.textContent = value;
    list.append(term, detail);
  }
  fold.append(list);
  section.append(fold);
  return section;
}

/** The answer of each block of this part, read off published fields. */
export const TRUST_ANSWERS = {
  provenance: (rows) => (Array.isArray(rows) && rows.length > 1
    ? `This report makes ${many(rows.length, "claim")}. Each has its rule, and the fields it was read from where it names them.` : null),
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
    if (band === "high" && timed === 1 && !apart && !stopped && Object.values(gates ?? { none: false }).every(Boolean)) {
      return "High confidence: every recorded task was timed, and no check failed.";
    }
    return `${band ? `${band[0].toUpperCase()}${band.slice(1)} confidence: ` : ""}${quantity(primary, "share")} of this report resolves to `
      + "this run's own record"
      + (typeof violations === "number" && violations > 0
          ? `, and ${quantity(violations, "count")} recorded orderings `
            + "contradict the graph." : ".");
  },
};
