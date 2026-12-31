// `UX-4650`: part B of the page, where the time went.
import { SERIES_MIN_POINTS } from "./drawings.js";
import { ONE_COLOUR, TERMS, el, quantity, tally, title } from "./format.js";
import { programIs, programRows } from "./pairs.js";
import { bar, duration, elementAnchor } from "./primitives.js";
import { declareReaders, foldPath, foldRest, foldedLabel, heaviest, largest, many, sandboxDaemonsSentence } from "./views.js";

/** `UX-4496`: how many elements took how long, over fixed steps a reader can say; the percentiles are under it. */
const STEPS_US = [1e5, 1e6, 1e7, 6e7, 3e8, 9e8, 3.6e9];

export function drawDurations(section, value, payload) {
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

export function drawPrograms(section, kids, payload) {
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

export const programsByCpu = (payload) => (Array.isArray(payload?.by_binary) ? payload.by_binary : []).filter((row) => row.cpu_us > 0).sort((one, two) => two.cpu_us - one.cpu_us);

export const cpuOf = (payload, ranked) => Math.max(payload?.cpu_time?.total_cpu_us ?? 0, ranked.reduce((sum, row) => sum + row.cpu_us, 0));

// The waterfall, in the order the time is spent. Each entry names the
// published field it reads; nothing here adds, subtracts or divides.
const WATERFALL = ["untracked_head_us", "execution_on_chain_us", "dependency_wait_us", "resource_wait_us",
  "scheduler_wait_us", "retry_wait_us", "idle_us", "untracked_tail_us"]
  .map((key) => ({ key, label: TERMS[key], from: "attribution" }));

// The certified floors, read the same way.
const FLOORS = ["t_infinity_observed", "lb", "t_c", "certified_headroom"]
  .map((key) => ({ key, label: TERMS[key] }));

export function renderOverview(payload) {
  const total = payload?.total_duration_us;
  const attribution = payload?.attribution;
  if (typeof total !== "number" || !attribution) return null;

  const section = document.createElement("section");
  section.setAttribute("data-section", "overview");
  section.setAttribute("id", "overview");
  const heading = document.createElement("h2");
  heading.textContent = "Where the time went";
  section.append(heading);
  // `UX-650`: **unmapped, deliberately.** This is the whole run's
  // duration split into every published bucket - the index shape
  // `UX-643` refused for `summary`, one level up from a reader's
  // question. `floors` carries R1/R3/R4 in the join, but those are the
  // floors' readers and this draws four of their bars among twelve.

  // `UX-4496`: one bar, a span a published bucket, longest first, and a key that says each - none summed (UX-207).
  const parts = WATERFALL.map((entry) => ({ ...entry, value: attribution[entry.key] }))
    .filter((part) => typeof part.value === "number" && part.value > 0).sort((a, b) => b.value - a.value);
  const drawn = el("div", { class: "split", role: "img",
    "aria-label": `${duration(total)}: ${parts.map((part) => `${part.label} ${duration(part.value)}`).join(", ")}.` });
  for (const part of parts) {
    const span = el("span", { title: `${part.label}: ${duration(part.value)}`, "data-field": `attribution.${part.key}` });
    span.style.flexGrow = String(part.value / total);
    drawn.append(span);
  }
  // `UX-4626`: a bar one part fills to `ONE_COLOUR` says what the chapter's sentence does.
  if (!(parts[0]?.value / total >= ONE_COLOUR)) section.append(drawn);
  section.append(el("ul", { class: "split-key" }, parts.map((part) => el("li", { "data-section-link": "attribution" },
    el("span", { class: "num", "data-field": `attribution.${part.key}`, "data-raw": String(part.value) }, duration(part.value)), " ", el("span", { class: "muted" }, part.label)))));

  const floors = payload?.floors;
  if (floors) {
    const under = [bar("Total duration", total, total, { "data-field": "total_duration_us" })];
    for (const entry of FLOORS) {
      const value = floors[entry.key];
      if (typeof value !== "number") continue;
      under.push(bar(entry.label, value, total, {
        "data-field": `floors.${entry.key}`,
        "data-section-link": "floors",
      }));
    }
    // `UX-1269`: the waits, the chain and the floors' gaps drawn together; folded, as the 390 travel budget is spent.
    const para = (role, text) => el("p", { "data-role": role }, text);
    const relate = el("details", { class: "overview-relation", "data-fold": "overview-relation" },
      el("summary", {}, "The floors underneath it, and how these figures relate"), ...under,
      para("chain-relation", `${TERMS.execution_on_chain_us} is the path that set this finish; `
        + `${TERMS.t_infinity_observed} is the graph's longest.`),
      para("wait-relation", `${TERMS.scheduling_gap_us} is the wall clock beyond ${TERMS.t_infinity_observed}; `
        + `it overlaps ${TERMS.resource_wait_us}.`),
      para("headroom-relation", `${TERMS.certified_headroom} is the wall clock beyond ${TERMS.lb}; `
        + `it overlaps ${TERMS.scheduling_gap_us}.`));
    section.append(relate);
  }
  return section;
}

/**
 * The critical path, drawn: the chain the report already prints as
 * text, as a sequence of boxes sized by their published share.
 *
 * `share_of_path` is a *published field*, so no width here is computed
 * from a duration - the same rule the overview waterfall follows, and
 * the reason the geometry can be asserted from the payload.
 *
 * `UX-187`'s fold, expandable in place: a 1,202-element chain is not a
 * drawing, and the middle is where a reader stops looking anyway.
 */
export function renderCriticalPath(payload) {
  const detail = payload?.critical_path_detail;
  if (!Array.isArray(detail) || !detail.length) return null;

  const section = document.createElement("section");
  section.setAttribute("data-section", "critical-path-drawn");
  section.setAttribute("id", "critical-path-drawn");
  const heading = document.createElement("h2");
  heading.textContent = "The critical path, in order";
  section.append(heading);
  // `UX-650`: R1 - every box carries its `realizable_saving_us` and the
  // strip is ordered by `share_of_path`, so what this draws is "which
  // element should I shorten first", which is R1's question. No finding
  // cites `critical_path_detail`, so the argument is the drawing's own
  // content rather than the join.
  declareReaders(section, ["R1"]);

  const strip = document.createElement("div");
  strip.className = "path-strip";
  strip.setAttribute("data-elements", String(detail.length));

  // `UX-4623`: to scale and in order - a bar starts where the one before it ended, on the published shares.
  const starts = [];
  let gone = 0;
  for (const entry of detail) { starts.push(gone); gone += share(entry); }
  for (const run of foldPath(detail)) {
    if (!run.folded) { strip.append(pathBox(detail[run.at], starts[run.at])); continue; }
    const hidden = run.folded.map((at) => pathBox(detail[at], starts[at]));
    for (const box of hidden) { box.hidden = true; strip.append(box); }
    const more = document.createElement("button");
    more.className = "path-more";
    more.setAttribute("type", "button");
    more.setAttribute("data-folded", String(hidden.length));
    const sum = (read) => run.folded.reduce((total, at) => total + (read(detail[at]) || 0), 0);
    const short = document.createElement("span");
    short.textContent = run.idle ? foldedLabel(run) : `Show ${hidden.length} more`;
    more.append(short, pathBar(starts[run.folded[0]], sum(share)));
    const took = pathTime(sum((entry) => entry.duration_us));
    if (!run.idle) more.append(took);
    more.setAttribute("aria-label", `${short.textContent}${run.idle ? "" : `, ${took.textContent} together`}`);
    // In place: the fold opens between the two ends rather than
    // scrolling the reader somewhere else.
    more.addEventListener("click", () => {
      for (const box of hidden) box.hidden = false;
      more.hidden = true;
    });
    strip.append(more);
  }
  section.append(strip);
  return section;
}

const share = (entry) => Math.max(0, Number(entry?.share_of_path) || 0);

function pathBar(from, width) {
  const track = document.createElement("span");
  track.className = "path-track";
  const bar = document.createElement("span");
  bar.style.setProperty("--from", `${from * 100}%`);
  bar.style.setProperty("--w", `${width * 100}%`);
  track.append(bar);
  return track;
}

function pathTime(us) {
  const time = document.createElement("span");
  time.className = "path-time num";
  time.textContent = duration(us ?? 0);
  return time;
}

function pathBox(entry, from = 0) {
  const box = document.createElement("a");
  box.className = "path-box";
  box.setAttribute("data-element", entry.element_uid ?? "");
  box.setAttribute("data-share", String(entry.share_of_path ?? 0));
  box.setAttribute("data-duration-us", String(entry.duration_us ?? 0));
  // UX-199's anchors: the drawing points back at the section that
  // explains it. UX-216: and that is now the *element's* section
  // rather than the whole signals block - a reader who clicks a box
  // asked about that element, not about the table it came from.
  box.setAttribute("href", `#${elementAnchor(entry.element_uid ?? "")}`);
  const name = document.createElement("span");
  name.className = "path-name";
  // UX-1172: a chain name breaks after a `/`, not inside a token.
  (entry.element_uid ?? "").split(/(?<=\/)/).forEach((part, i) => {
    if (i) name.append(document.createElement("wbr"));
    name.append(part);
  });
  const time = pathTime(entry.duration_us);
  box.append(name, pathBar(from, share(entry)), time);
  // A saving under a hundredth of the path is not worth its words.
  if (entry.realizable_saving_us > 0 && entry.realizable_saving_us * share(entry) >= entry.duration_us / 100) {
    const worth = document.createElement("span");
    worth.className = "path-worth";
    worth.textContent = `saves up to ${duration(entry.realizable_saving_us)}`;
    box.append(worth);
  }

  // UX-208 item 1: the popover, read from the published entry. Every
  // line here is a field - there is no fixture on which a recomputed
  // share would pass, which is what the acceptance asks for.
  const detail = [
    entry.element_uid,
    typeof entry.duration_us === "number" ? duration(entry.duration_us) : null,
    typeof entry.share_of_path === "number"
      ? `${(entry.share_of_path * 100).toFixed(1)}% of the path` : null,
    entry.element_kind ? `kind: ${entry.element_kind}` : null,
    typeof entry.realizable_saving_us === "number"
      ? `fixing it shortens the path by up to ${duration(entry.realizable_saving_us)}` : null,
  ].filter(Boolean).join(" \u00b7 ");
  box.setAttribute("title", detail);
  box.setAttribute("data-popover", detail);
  // UX-834: three stacked spans glue into one run with no separator -
  // the accessible name is the same three values, comma-joined.
  box.setAttribute("aria-label",
    [name.textContent, time.textContent, entry.element_kind]
      .filter(Boolean).join(", "));
  return box;
}

/** The answer of each block of this part, read off published fields. */
export const TIME_ANSWERS = {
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
};

/** The answer that stands beside this part's question while it is shut. */
export const partTime = {
  id: "time",
  // The run's wall-clock and the biggest thing it went on, named by
  // the attribution split rather than by this file's opinion.
  answer({ payload }) {
    const total = payload?.total_duration_us;
    const buckets = Object.fromEntries(
      Object.entries(payload?.attribution ?? {}).filter(
        ([key, value]) => key.endsWith("_us") && typeof value === "number"));
    const worst = largest(buckets);
    if (typeof total !== "number" || !worst) return null;
    return `${quantity(worst.value / total, "share")} of the ${duration(total)} was ${title(worst.key, "duration_us").toLowerCase()}`
      + `${longest(payload?.critical_path_detail)}.`
      + (worst.value / total >= ONE_COLOUR ? theRest(buckets, worst.key) : "");
  },
};

/** `UX-4626`: the parts of the wall clock its longest one leaves, longest first, where no bar is drawn. */
function theRest(buckets, but) {
  const parts = Object.entries(buckets).filter(([key, value]) => key !== but && value > 0).sort((a, b) => b[1] - a[1]);
  return parts.length ? ` The rest: ${parts.map(([key, value]) => `${duration(value)} ${title(key, "duration_us").toLowerCase()}`).join(", ")}.` : "";
}

/** `UX-4623`: the fewest of the path's longest elements that hold half of it, up to four; nothing where that takes more. */
function longest(path) {
  if (!Array.isArray(path) || path.length < 3) return "";
  const rows = [...path].sort((a, b) => (b.share_of_path ?? 0) - (a.share_of_path ?? 0));
  let held = 0, n = 0;
  while (held < .5 && n < rows.length) held += rows[n++].share_of_path ?? 0;
  if (held < .5 || n > 4) return "";
  const names = rows.slice(0, n).map((row) => row.element_uid);
  return `; ${names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)} are` : `${names[0]} is`} ${quantity(held, "share")} of the critical path`;
}
