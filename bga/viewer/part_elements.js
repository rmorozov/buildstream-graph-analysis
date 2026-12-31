// `UX-4650`: part D of the page, the elements and what a change to one rebuilds.
import { commandLine, identify, labelFor } from "./controls.js";
import { el, quantity, tally } from "./format.js";
import { duration, elementAnchor, plainValue } from "./primitives.js";
import { plural } from "./tables.js";
import { declareReaders, largest, many, spread } from "./views.js";
import { graphLevels } from "./pairs.js";

/**
 * `UX-4628`: "what if I change this", answered in place from the counts the payload holds for every element.
 *
 * Opens on the first fix of the report, else on the element that rebuilds most; `null` where no reach was published.
 */
export function renderRebuilds(payload, make) {
  const reach = Object.entries(payload?.elements?.blast_radius ?? {}).filter(([, one]) => typeof one?.rebuild_count === "number");
  if (!reach.length) return null;
  const known = new Map(reach);
  const cost = (us) => (us > 0 ? `${duration(us)} of measured build work` : "");
  const most = reach.reduce((a, b) => (b[1].rebuild_count > a[1].rebuild_count ? b : a));
  const box = make("input", { type: "search", class: "reach-ask", autocomplete: "off", placeholder: "an element" });
  box.setAttribute("list", "rebuilds-names");
  box.setAttribute("spellcheck", "false");
  identify(box, "rebuilds");
  const label = make("label", {}, "If I change");
  labelFor(label, box, "rebuilds");
  const names = make("datalist", { id: "rebuilds-names" });
  const said = make("p", { class: "reach-said", role: "status" });
  const bar = make("div", { class: "reach", "aria-hidden": "true" }, make("span", {}));
  const of = make("p", { class: "muted reach-of" });
  const answer = () => {
    const typed = box.value.trim();
    const like = known.has(typed) ? [typed] : reach.map(([uid]) => uid).filter((uid) => typed && uid.toLowerCase().includes(typed.toLowerCase()));
    const uid = like.length === 1 ? like[0] : null;
    said.setAttribute("data-element", uid ?? "");
    bar.hidden = of.hidden = !uid;
    if (!uid) {
      said.textContent = !typed ? "Type an element's name." : like.length ? `${tally(like.length)} elements have \u201c${typed}\u201d in their name: go on typing, or pick one.`
        : `No element has \u201c${typed}\u201d in its name.`;
      return;
    }
    const { rebuild_count: count, weighted_duration_us: us } = known.get(uid);
    said.replaceChildren(make("strong", { "data-raw": String(count) }, count ? `${plural(count, "other element")} rebuild${count === 1 ? "s" : ""}` : "No other element rebuilds"), count && us > 0 ? `, ${cost(us)}.` : ".");
    bar.children[0].style?.setProperty?.("--w", String(count / known.size));
    of.textContent = `${tally(count)} of ${tally(known.size)}${uid === typed ? "" : `, for ${uid}`}.`;
  };
  box.value = box.opening = payload.headline?.top_actions?.find((one) => known.has(one?.element_uid))?.element_uid ?? most[0];
  answer();
  // A name each only once a reader is at the box: a graph's names are most of its page.
  box.addEventListener("focus", () => { if (!names.children.length) names.append(...reach.map(([uid]) => make("option", { value: uid }))); });
  box.addEventListener("input", answer);
  const row = (what, name, count, us) => make("li", {}, make("span", { class: "muted" }, what), name,
    make("span", { class: "num" }, [tally(count), us > 0 ? duration(us) : null].filter(Boolean).join(" \u00b7 ")));
  const source = payload.resource_blast?.rows?.reduce((a, b) => (b.blast_count > (a?.blast_count ?? 0) ? b : a), null);
  const tied = (all, top) => (all.filter((one) => one === top).length > 1 ? "One of the widest" : "The widest");
  const section = make("section", { "data-section": "rebuilds", "data-toc-label": "Blast radius" },
    make("h2", {}, "What does one element rebuild?"), make("div", { class: "asked" }, label, " ", box, names), said, bar, of,
    make("ul", { class: "reach-most" },
      most[1].rebuild_count ? row(`${tied(reach.map(([, one]) => one.rebuild_count), most[1].rebuild_count)} element`,
        make("a", { href: `#${elementAnchor(most[0])}`, "data-raw": most[0] }, most[0]), most[1].rebuild_count, most[1].weighted_duration_us) : null,
      source?.blast_count ? row(`${tied(payload.resource_blast.rows.map((one) => one.blast_count), source.blast_count)} source`,
        make("span", { "data-raw": source.identity }, source.identity), source.blast_count, source.measured_us) : null));
  declareReaders(section, ["R2"]);
  return section;
}

// ---------------------------------------------------------- blast box
//
// The search box is a *transport*: it hands the target to the server,
// which calls the same function `bga blast` calls. No resolution
// happens here, because a second resolver would be a second answer.

export function renderBlastSearch(onQuery) {
  const wrapper = document.createElement("section");
  wrapper.setAttribute("data-section", "blast");
  // `UX-348`: the rail names the capability. Both shapes of this
  // section carry the same label, because a reader looking for the
  // blast radius is looking for the same thing whether the page is
  // served or exported - what differs is how they get the answer, and
  // that difference is stated inside the section.
  wrapper.setAttribute("data-toc-label", "Blast radius");
  const heading = document.createElement("h2");
  heading.textContent = "What rebuilds if I touch this?";
  const form = document.createElement("form");
  form.setAttribute("data-role", "blast-form");
  const input = document.createElement("input");
  input.setAttribute("data-role", "blast-input");
  identify(input, "blast-query");
  input.setAttribute("aria-label", "What rebuilds if I touch this?");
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
  wrapper.append(heading, form, answer);
  // `UX-650`: R2 - "what does changing my element cost" is R2's own
  // question. Derived support rather than taste: `blast-radius-reach`
  // and `blast-radius-structural` are `recipe-author` in
  // `FINDING_READERS` and reach no join because they compute their
  // evidence paths from the document, and `resource_blast` - the
  // payload section beside this one in the same chapter - joins to R2.
  declareReaders(wrapper, ["R2"]);
  return wrapper;
}

/**
 * `UX-348`: the same capability, in a document with no server behind it.
 *
 * What was here was a heading, one sentence of refusal and
 * `bga blast <target> <run>` - 103 px, a placeholder command with angle
 * brackets, in a chapter called "What if I change this?", under a rail
 * entry that read **"Blast offline"**. The navigation announced the
 * capability as unavailable, and the export could already spell the
 * command with this run's own path: two `next_steps` entries do, with a
 * Copy button.
 *
 * So this reads the published step rather than composing one. Direction
 * 7's boundary: the pipeline decides which element to ask about (the
 * longest thing on the chain, or the first thing to fix), and the page
 * prints what it decided. A run whose pipeline published no blast step
 * has no target to name, and the section says the interactive search
 * needs a server without inventing an element to pass it.
 */
export function renderBlastOffline(payload, copy, make) {
  const section = make("section", { "data-section": "blast",
                                    "data-toc-label": "Blast radius" });
  section.append(make("h2", {}, "Blast radius"));
  // `UX-650`: R2, the same section's other shape and so the same role -
  // the argument is on `renderBlastSearch`. Two shapes declaring two
  // roles would be one section serving two readers by export mode.
  declareReaders(section, ["R2"]);
  const step = (payload?.next_steps ?? []).find(
    (entry) => Array.isArray(entry?.argv) && entry.argv[1] === "blast");
  // `UX-282`'s rule: the difference between this page and a served one
  // is stated *inside* the section, not in its name.
  section.append(make("p", { class: "section-answer", "data-role": "section-answer" }, "Copy a command that asks it of an element."));
  section.append(make("p", { class: "muted" },
    step
      ? "The search box asks a server, and an exported report has none — "
        + "so here is the same answer as a command, for the element this "
        + "run ranks first:"
      : "The search box asks a server, and an exported report has none. "
        + "Run `bga blast` against this run with the element you are "
        + "about to change."));
  if (step) {
    // `UX-429`: the same control the decision panel and the table use;
    // `UX-1156`: the step's reason is the decision panel's, said there.
    section.append(...commandLine(step.argv, { make, copy }));
  }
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
  resource_blast: (value) => value?.headline ?? null,
};

/** The answer that stands beside this part's question while it is shut. */
export const partChange = {
  id: "change",
  // The widest change this graph can absorb, from `elements.blast_radius`
  // - the population the chapter's own first table ranks.
  answer({ payload }) {
    const worst = largest(payload?.elements?.blast_radius, "rebuild_count");
    if (!worst) return null;
    if (!worst.value) return "No element's change rebuilds another.";  // UX-3414
    const cost = worst.row?.weighted_duration_us;
    return `A change to ${worst.key} rebuilds `
      + `${quantity(worst.value, "count")} other element${worst.value === 1 ? "" : "s"}`
      + (typeof cost === "number" ? ` (${duration(cost)} of work)` : "")
      + " — the widest here.";
  },
};

/** The answer that stands beside this part's question while it is shut. */
export const partElements = {
  id: "elements",
  // How many elements, and the one that costs the most - the row a
  // reader opening this chapter is looking for.
  answer({ payload }) {
    const count = payload?.graph_metrics?.num_elements;
    const worst = largest(payload?.elements?.element_durations);
    if (typeof count !== "number") return null;
    const built = payload?.cache?.target_closure?.elements === count ? payload.cache.target_closure.built : null;
    return `${quantity(count, "count")} elements${typeof built === "number" && built < count ? `, ${quantity(built, "count")} of them built` : ""}`
      + (worst ? `; the slowest is ${worst.key} at ${duration(worst.value)}.`
               : ".");
  },
};
