// `UX-4650`: part D of the page, the elements and what a change to one rebuilds.
import { commandLine, identify } from "./controls.js";
import { alsoFound, asked, foundCard } from "./findings.js";
import { el, elementLink, quantity, tally } from "./format.js";
import { duration, elementAnchor, plainValue } from "./primitives.js";
import { barList, note, row } from "./rows.js";
import { copy, plural } from "./tables.js";
import { declareReaders, largest, many, spread } from "./views.js";
import { addView, graphLevels } from "./pairs.js";

// ---------------------------------------------------------- blast box
//
// The search box is a *transport*: it hands the target to the server,
// which calls the same function `bga blast` calls. No resolution
// happens here, because a second resolver would be a second answer.

export function renderBlastSearch(onQuery) {
  const wrapper = blastSection("Ask it of one repository, path or element");
  const form = document.createElement("form");
  form.setAttribute("data-role", "blast-form");
  const input = document.createElement("input");
  input.setAttribute("data-role", "blast-input");
  identify(input, "blast-query");
  input.setAttribute("aria-label", "What rebuilds if I change this?");
  input.placeholder = "a git url, a path in the project, or an element name";
  input.size = 52;
  const button = document.createElement("button");
  button.textContent = "Ask";
  const answer = document.createElement("div");
  answer.setAttribute("data-role", "blast-answer");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    answer.textContent = "asking…";
    try {
      const result = await onQuery(input.value);
      answer.replaceChildren(renderBlastAnswer(result));
    } catch (error) {
      answer.textContent = String(error.message ?? error);
    }
  });
  form.append(input, button);
  wrapper.append(form, answer);
  return wrapper;
}

/** `UX-348`: the same question where no server is behind the page, as the command this run published for it. */
export function renderBlastOffline(payload, copy, make) {
  const step = (payload?.next_steps ?? []).find((entry) => Array.isArray(entry?.argv) && entry.argv[1] === "blast");
  const section = blastSection("Ask it of one element, repository or path");
  section.append(...(step ? commandLine(step.argv, { make, copy })
    : [note("Run ", make("code", {}, "bga blast"), " on this run, with what you are about to change.")]),
    note("A page with a server behind it (", make("code", {}, "bga view"), ") answers here."));
  return section;
}

/** The seat both take; `UX-650`: a recipe author's question. */
function blastSection(asks) {
  const section = el("section", { "data-section": "blast", "data-toc-label": "Blast radius" }, el("h4", {}, asks));
  declareReaders(section, ["R2"]);
  return section;
}

/**
 * `UX-208` item 5: example chips, from the payload's own ranking.
 *
 * A search box with no examples is a box a reader has to already know
 * the answer to use. The chips are the top blast-radius elements the
 * report already published - not a guess, and absent when the ranking
 * is (an empty ranking means no chips, never invented ones).
 */
export function blastChips(payload, onPick, make) {
  const ranked = (payload?.elements?.top_blast_radius) || [];
  if (!ranked.length) return null;
  const row = make("p", { class: "blast-chips" });
  row.append(make("span", { class: "muted" }, "Try: "));
  for (const uid of ranked.slice(0, 4)) {
    const chip = make("button", { type: "button", class: "chip",
                                  "data-element": uid }, uid);
    chip.addEventListener?.("click", () => onPick(uid));
    row.append(chip);
  }
  return row;
}

export function renderBlastAnswer(result) {
  // `UX-2845`: a target nothing matched says why; "Rebuilds 0" beside it read as a measured zero.
  if (result.miss) {
    const said = document.createElement("p");
    said.setAttribute("data-role", "blast-result");
    said.setAttribute("data-field", "miss");
    const meant = result.did_you_mean ?? [];
    said.textContent = [result.miss, result.read_under, meant.length ? `Did you mean ${meant.join(", ")}?` : ""]
      .filter(Boolean).join(" ");
    return said;
  }
  const list = document.createElement("dl");
  list.className = "pairs";
  list.setAttribute("data-role", "blast-result");
  // Straight from `blast/v1`; the sentence about keying is the payload's
  // own, so the page and `bga blast` cannot phrase it differently.
  const rows = [
    ["Resolved as", result.resolved_as],
    ["Keying", result.keying],
    ["Direct", result.direct_count],
    ["Rebuilds", result.blast_count],
    ["Of which build", result.building_count],
    ["…and assemble", result.assembling_count],
    ["Measured", result.measured
      ? `${duration(result.measured_us)} `
        + `over ${plural(result.measured_elements, "element")}`
      : "not measured here: `bga blast` on this run gives the time"],
  ];
  for (const [name, value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = name;
    const dd = document.createElement("dd");
    dd.textContent = typeof value === "number" ? tally(value) : plainValue(value);
    dd.setAttribute("data-key", name.toLowerCase().replace(/\W+/g, "_"));
    list.append(dt, dd);
  }
  // UX-206: and the same answer as a tree, under the summary that
  // counts it. The counts say how much; the tree says what, and at what
  // remove.
  const tree = renderBlastTree(result);
  if (!tree && !result.read_under) return list;
  const wrapper = document.createElement("div");
  wrapper.append(list);
  if (result.read_under) {
    const under = document.createElement("p");
    under.setAttribute("data-field", "read_under");
    under.textContent = result.read_under;
    wrapper.append(under);
  }
  if (tree) wrapper.append(tree);
  return wrapper;
}

// ------------------------------------------------- UX-202: the overview
//
// "Why is my build slow" answered at the top, before the sections.
//
// **The rule this is built under: no viewer arithmetic.** Every number
// below is read from a published field and rendered; none is computed
// here. A gap the JSON does not carry enters `analyze/v1` first, where
// the text renderer, CI and every external consumer get it too - which
// is Direction 7's rule, and the reason the waterfall is a *reading* of
// the report rather than a second opinion about it.

export const BLAST_ROWS = 25;

/**
 * The blast answer as an indented hierarchy: direct consumers, then the
 * closure by depth, each row with its kind badge and measured work.
 *
 * `blast_tree` is the payload `UX-206` assumed `blast/v1` already
 * carried and it did not - the answer had two flat lists and no depth
 * at all, and depth is the whole shape of a tree. It is published now
 * (`bga/blast.py`), so this reads rather than walks a graph.
 */
export function renderBlastTree(payload) {
  const tree = payload?.blast_tree;
  if (!Array.isArray(tree) || !tree.length) return null;

  const section = document.createElement("section");
  section.setAttribute("data-section", "blast-tree");
  section.setAttribute("id", "blast-tree");
  const heading = document.createElement("h2");
  heading.textContent = `What a change to ${payload.target ?? "it"} rebuilds`;
  section.append(heading);
  // `UX-650`: R2 - the blast answer's closure by depth, so the role is
  // the blast section's own; drawn only where a server answered.
  declareReaders(section, ["R2"]);

  const list = document.createElement("div");
  list.className = "blast-tree";
  const drawn = (entry) => {
    const depth = Number(entry.depth) || 0;
    const row = document.createElement("div");
    row.className = "blast-row";
    row.setAttribute("data-element", entry.element_uid ?? "");
    row.setAttribute("data-depth", String(depth));
    // Indentation is the published depth, not a position in the list.
    row.style.paddingLeft = `${depth * 1.4}rem`;
    // UX-216: the blast tree names elements; each is a link to the
    // element's own section where it has one.
    const name = document.createElement("a");
    name.className = "blast-name";
    name.setAttribute("href", `#${elementAnchor(entry.element_uid ?? "")}`);
    name.textContent = entry.element_uid ?? "";
    row.append(name);
    if (entry.element_kind) {
      const badge = document.createElement("span");
      badge.className = "kind";
      badge.setAttribute("data-kind", entry.element_kind);
      badge.textContent = entry.element_kind;
      row.append(badge);
    }
    if (typeof entry.measured_us === "number") {
      const cost = document.createElement("span");
      cost.className = "blast-cost num";
      cost.setAttribute("data-raw", String(entry.measured_us));
      cost.textContent = duration(entry.measured_us);
      row.append(cost);
    }
    return row;
  };
  // `UX-2940` (§3k): one page of rows at a time; a page replaces the last.
  const pager = tree.length > BLAST_ROWS ? document.createElement("p") : null;
  const position = el("span", { role: "status" });
  const show = (from) => {
    const to = Math.min(from + BLAST_ROWS, tree.length);
    list.replaceChildren(...tree.slice(from, to).map(drawn));
    if (!pager) return;
    const step = (text, name, at, off) => {
      const button = el("button", { type: "button", "aria-label": name, "aria-disabled": off ? "true" : null }, text);
      button.addEventListener?.("click", () => {
        if (off) return;
        show(at);
        [...pager.children].find((node) => node.getAttribute("aria-label") === name)?.focus?.();
      });
      return button;
    };
    pager.replaceChildren(
      step("\u2039 Prev", "previous elements", from - BLAST_ROWS, from === 0),
      step("Next \u203a", "next elements", to, to === tree.length), position);
    position.textContent = ` ${tally(from + 1)}-${tally(to)} of ${plural(tree.length, "element")}, nearest first`;
  };
  show(0);
  if (pager) {
    pager.className = "blast-pager";
    section.append(pager);
  }
  section.append(list);
  return section;
}

/** The answer of each block of this part, read off published fields. */
export const ELEMENTS_ANSWERS = {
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
    return value.groups.length ? `${many(value.groups.length, "group")} of the costliest elements would save time fixed together.`
      : "No group of the costliest elements saves time fixed together.";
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
};

const found = (payload, id) => (payload?.findings ?? []).find((one) => one.id === id);
const short = (uid) => String(uid).split("/").at(-1).replace(/\.bst$/, "");
/** D3: the sources two elements or more take, by what a commit to each rebuilds; `ask` is the same question of anything else. */
function sourcesRow(context, ask, figures, door) {
  // UX-650: **unmapped, deliberately.** The row stands in `resource_blast`, whose readers the contract names;
  // what was not read serves the same ones, and a second list of them could disagree.
  const { payload } = context;
  const { rows = [], unreadable = {} } = payload.resource_blast ?? {};
  const counted = rows.filter((one) => typeof one.blast_count === "number").sort((a, b) => b.blast_count - a.blast_count);
  if (!counted.length && !ask) return null;
  const finding = found(payload, "shared-source-blast"), worst = finding?.evidence?.resource ? finding.evidence : null, top = counted[0];
  const most = Math.max(1, top?.blast_count ?? 0), unknown = rows.filter((one) => typeof one.blast_count !== "number"), unread = Object.entries(unreadable);
  const answer = worst ? `Any commit to ${worst.resource} rebuilds ${tally(worst.blast_count)} of ${plural(worst.element_count, "element")}`
    : top ? `A change to ${top.identity} rebuilds ${plural(top.blast_count, "element")}` : !payload.resource_blast ? "This run does not say" : unread.length ? "No source that was read is taken by two elements" : "No source is taken by two elements";
  return asked({ id: "resource_blast", question: "Which sources rebuild the most?", answer, findings: ["shared-source-blast"], json: ["resource_blast"], body: [
    counted.length ? barList(counted.map((one) => ({ label: el("span", { "data-raw": one.identity }, one.identity), 
      note: [one.kind?.replaceAll("_", " "), one.measured_us > 0 ? `${duration(one.measured_us)} of work` : null].filter(Boolean).join(", "),
      segments: [{ to: one.blast_count / most }], value: tally(one.blast_count), aside: "elements" }))) : null,
    unknown.length ? note(`Not counted, for their files are not known: ${unknown.map((one) => one.identity).join(", ")}.`) : null,
    unread.length ? row({ id: "unread-sources", question: "Which sources were not read?", answer: `${plural(unread.length, "element")} ${unread.length === 1 ? "has" : "have"} one`,
      body: el("ul", { class: "names" }, unread.map(([uid, why]) => el("li", {}, elementLink(uid), " ", [why].flat().join("; ").replaceAll("`", "")))) }) : null,
    ask,
    figures && row({ id: "source-figures", question: "All figures", answer: plural(rows.length, "source"), body: [door, figures] })] }, context);
}

/** D4: what the replay takes off the build without each of the dependencies it tried. */
function dependenciesRow(context) {
  const { payload } = context;
  const finding = found(payload, "pruning-edge"), edges = finding?.evidence?.edges ?? [], top = edges[0];
  if (!top) return null;
  return asked({ id: "dependency-costs", question: "Which dependencies cost the most?", answer: `${short(top.predecessor)} before ${short(top.successor)}, ${duration(top.removed_us)}`, findings: ["pruning-edge"], body: [
    barList(edges.map((edge) => ({ label: [elementLink(edge.successor), " needs ", elementLink(edge.predecessor)], segments: [{ to: edge.removed_us / top.removed_us }],
      value: `\u2212${duration(edge.removed_us)}`, aside: `${tally(edge.pruned_count)} fewer` }))),
    note("Replayed without that one dependency. The last column is how many elements then need no build at all.")] }, context);
}

//: How many of the elements that wait for the most are listed.
const WAITERS = 20;

/** D5: the elements with the most before them, the kinds that only gather others aside. */
function waitersRow(context) {
  const { payload } = context;
  const waits = Object.entries(payload.elements?.fan_in ?? {}).filter(([, one]) => one?.transitive_count > 0 && !one.is_structural_kind)
    .sort((a, b) => b[1].transitive_count - a[1].transitive_count).slice(0, WAITERS);
  if (waits.length < 2) return null;
  const most = waits[0][1].transitive_count;
  return asked({ id: "most-before-it", question: "What waits for the most?", answer: `${short(waits[0][0])} waits for ${plural(most, "other")}`, findings: ["fan-in-ranking"],
    body: barList(waits.map(([uid, one]) => ({ label: elementLink(uid), segments: [{ to: one.transitive_count / most }], value: tally(one.transitive_count), aside: "before it" }))) }, context);
}

//: The blocks and chapters that stood where this part stands: a link kept to one of them lands on the elements.
const STOOD = ["change", "chapter-change", "rebuilds", "findings-change"];

/** What each element cost over the year, as one more view: asked for once the table is in sight, for the first answer takes seconds. */
function askForTheYear(table, later) {
  const select = table?.querySelector("select.preset-view");
  if (!select || !later || !globalThis.IntersectionObserver) return;
  const watch = new IntersectionObserver(async (seen) => {
    if (!seen.some((one) => one.isIntersecting)) return;
    watch.disconnect();
    const year = (await later("year"))?.elements;
    if (!Object.values(year ?? {}).some((one) => one.build_us > 0)) return;
    const figures = [["build_us", "In a year", "duration_us"], ["changes", "Changed", "count"]].map(([field, title, quantity]) =>
      ({ spec: { key: `year_${field}`, title, quantity }, of: (uid) => year[uid]?.[field] }));
    addView(select, { name: "Costs most over a year", label: "Costs most over a year", columns: ["element", "year_build_us", "year_changes", "rebuild_count", "element_durations"],
      sort: { column: "year_build_us", direction: "desc" } }, figures);
  });
  watch.observe(select.parentNode);
}

/** `UX-4656`: part D, one table of the elements and the questions about how they connect. */
export const partElements = {
  id: "elements",
  answer({ payload }) {
    const count = payload?.graph_metrics?.num_elements;
    const built = payload?.cache?.target_closure?.elements === count ? payload.cache.target_closure.built : null;
    const many = typeof count === "number" ? `${plural(count, "element")}${typeof built === "number" && built < count ? `, ${quantity(built, "count")} built` : ""}. ` : "";
    return `${many}${widest(payload)}`.trim() || null;
  },
  draw(context) {
    const { payload, served, ask, later } = context;
    const drawn = (key) => document.querySelector(`[data-section="${key}"]`);
    const table = drawn("elements");
    table?.append(...STOOD.map((id) => el("span", { id, class: "was" })));
    askForTheYear(table, later);
    const sources = drawn("resource_blast");
    sources?.remove();
    const rows = [sourcesRow(context, served ? renderBlastSearch(ask("target", "blast")) : renderBlastOffline(payload, copy, el), sources?.querySelector("dl.pairs"), sources?.querySelector("button.describe")), dependenciesRow(context), waitersRow(context)];
    const graph = drawn("graph_metrics"), width = graph && foundCard("graph-width");
    if (width) graph.append(width);
    for (const inner of rows.flatMap((one) => [...one?.querySelectorAll("section") ?? []])) inner.setAttribute("data-chapter", "elements");
    return [table, graph, ...rows, drawn("consolidation_candidates"), drawn("restructuring"), alsoFound("elements", payload.findings)];
  },
};

/** The widest change this graph can absorb; `blast-radius-reach` leaves aside the elements that reach everything by design. */
function widest(payload) {
  const reach = payload.elements?.blast_radius, aside = found(payload, "blast-radius-reach")?.elements?.[0];
  const worst = reach?.[aside] ? { key: aside, value: reach[aside].rebuild_count } : largest(reach, "rebuild_count");
  if (!worst) return "";
  if (!worst.value) return "No element's change rebuilds another.";  // UX-3414
  return `A change to ${worst.key} rebuilds ${plural(worst.value, "other")}, the most${reach?.[aside] ? ", base and structural elements aside" : ""}.`;
}
