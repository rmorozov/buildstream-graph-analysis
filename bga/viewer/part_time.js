// `UX-4650`, `UX-4658`: part B of the page, where the time went.
import { labelFor, shellLine } from "./controls.js";
import { TERMS, el, elementLink, quantity, tally } from "./format.js";
import { alsoFound, asked, rowsOf, wholeTable } from "./findings.js";
import { programIs } from "./pairs.js";
import { questionList } from "./perfetto_questions.js";
import { elementUids } from "./element.js";
import { duration } from "./primitives.js";
import { barList, note, row } from "./rows.js";
import { plural } from "./tables.js";
import { heaviest, largest, many, sandboxDaemonsSentence } from "./views.js";

/** The end of an element's name, for a sentence that has no room for its path; the whole name is on its bar. */
const bare = (uid) => String(uid).split(/[/:]/).pop().replace(/\.bst$/, "");
const list = (names) => (names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0]);

function path(context) {
  const { payload, run, served, ask } = context;
  const rows = [...(payload.critical_path_detail ?? [])], took = rows.filter((row) => row.duration_us > 0);
  if (!rows.length) return null;
  const { chain, span_us: span } = payload.build_over_time ?? {};
  const at = new Map((chain ?? []).map((one) => [one.element_uid ?? one.element, one]));
  // Where the run was not drawn over time, each stands after the one before it.
  const starts = new Map();
  let gone = 0;
  for (const row of rows) { starts.set(row, gone); gone += Math.max(0, row.share_of_path ?? 0); }
  const place = (row) => {
    const one = at.get(row.element_uid);
    return one && span ? { from: one.start_offset_us / span, to: (one.start_offset_us + one.duration_us) / span }
      : { from: starts.get(row), to: starts.get(row) + (row.share_of_path ?? 0) };
  };
  const top = [...took].sort((a, b) => b.duration_us - a.duration_us), still = rows.length - took.length;
  const edge = renderEdgeWhatIf(payload, served ? ask("drop_edge") : null, { run: run?.command_run });
  return asked({ id: "critical_path_detail", readers: ["R1"], question: "What is on the critical path?", also: ["critical-path-drawn"], json: ["critical_path_detail"],
    findings: ["time-concentration", "criticality", "unread-gating-chain"],
    answer: top.length ? `${many(took.length, "element")}; the longest is ${bare(top[0].element_uid)}, ${duration(top[0].duration_us)}.` : `${many(rows.length, "element")}, and none took any time.`,
    body: () => [top.length ? barList(top.map((row) => ({ label: elementLink(row.element_uid), segments: [place(row)], value: duration(row.duration_us),
      aside: typeof row.share_of_path === "number" ? quantity(row.share_of_path, "share") : "" })), { head: ["Element", "Took", "Of the path"] }) : null,
    still && top.length ? note(`A bar stands where the element ran. ${many(still, "more element")} on the path took no time in this run.`) : null,
    edge] }, context);
}

function programs(context) {
  const { payload } = context, rows = Array.isArray(payload.by_binary) ? payload.by_binary : [];
  if (!rows.length && !payload.cpu_time) return null;
  const cost = rows.some((row) => row.cpu_us > 0), size = (row) => (cost ? row.cpu_us : row.calls) ?? 0;
  const top = [...rows].sort((a, b) => size(b) - size(a)).slice(0, 8), first = top[0], all = payload.cpu_time?.total_cpu_us;
  const is = first && programIs(first.binary), where = (row) => (row.elements ? `, in ${many(row.elements, "element")}` : "");
  return asked({ id: "by_binary", question: cost ? "Which programs used the CPU?" : "Which programs ran?", also: ["binary_cost", "cpu_time", "configure_phase"],
    json: ["by_binary", "binary_cost", "cpu_time", "configure_phase"], findings: ["costliest-binary", "configure-share", "configure-tax"],
    answer: !first ? "No program was named in this run." : cost
      ? `${first.binary}${is ? `, ${is}` : ""}: ${duration(first.cpu_us)}${all ? ` of ${duration(all)}` : ""} of CPU${where(first)}.`
      : `${many(rows.length, "program")} ran, ${first.binary} the most: ${many(first.calls, "time")}. ${payload.cpu_time ? "Their CPU was not read one by one." : "No CPU was read."}`,
    body: () => [first ? barList(top.map((row) => ({ label: row.binary, note: `${programIs(row.binary) ?? ""}${where(row)}`.replace(/^, /, ""),
      segments: [{ to: size(row) / (size(first) || 1) }], value: cost ? duration(row.cpu_us) : tally(row.calls), aside: cost ? many(row.calls, "run") : "" })),
    { head: ["Program", cost ? "CPU" : "Runs", ""] }) : null,
    payload.binary_cost?.length ? wholeTable("binary_cost", `All ${many(rows.length, "program")}, and which element ran each`) : null,
    ...["cpu_time", "configure_phase"].map((key) => TIME_ANSWERS[key](payload[key], payload)).filter(Boolean).map((said) => note(said))] }, context);
}

function heavies(context) {
  const rows = context.payload.latent_heavies;
  if (!Array.isArray(rows)) return null;
  const top = [...rows].sort((a, b) => b.duration_us - a.duration_us);
  return asked({ id: "latent_heavies", question: "What is big but off the path?", json: ["latent_heavies"], findings: ["latent-heavies"],
    answer: top.length ? `${bare(top[0].element_uid)}, ${duration(top[0].duration_us)}${top.length > 1 ? `, and ${tally(top.length - 1)} more` : ""}. Worth nothing to fix today.`
      : "Nothing: no long element is off the critical path.",
    body: () => (top.length ? barList(top.map((row) => ({ label: elementLink(row.element_uid), segments: [{ to: row.duration_us / top[0].duration_us, tone: "rest" }], value: duration(row.duration_us) })))
      : note("Such an element would matter only once the path is shorter.")) }, context);
}

function lengths(context) {
  const { n, steps, long_tail: tail, deciles } = context.payload.element_duration_distribution ?? {};
  const said = (us) => (us >= 3.6e9 ? `${us / 3.6e9} h` : us >= 6e7 ? `${us / 6e7} min` : duration(us).replace(".0 ", " ")), drawn = (steps ?? []).filter((step) => step.elements);
  if (!n) return null;
  const name = ({ from_us: from, to_us: to }) => (!from && to ? `under ${said(to)}` : to ? `${said(from)} to ${said(to)}` : from ? `${said(from)} or more` : "any length");
  return asked({ id: "element_duration_distribution", question: "How long does an element take?", json: ["element_duration_distribution"],
    answer: tail?.from_us ? `${tally(tail.elements)} of ${tally(n)} took ${said(tail.from_us)} or more, and they are ${quantity(tail.work_share, "share")} of all the work.`
      : typeof deciles?.p50 === "number" ? `Half of ${many(n, "element")} took ${said(deciles.p50)} or less.` : `${many(n, "element")} were timed.`,
    body: () => [drawn.length ? barList(drawn.map((step) => ({ label: name(step), segments: [{ to: step.work_share }], value: duration(step.work_us), aside: many(step.elements, "element") })),
      { head: ["Each took", "All of them", ""] }) : null, note("A bar is its share of the time all elements took together.")] }, context);
}

/** A length as the run published it, with the field it was read from. */
const figure = (path, us) => el("span", { "data-field": path, "data-raw": String(us) }, duration(us));

//: The parts of the wall clock that no element was building in, by the name each has on every surface.
const LOST = ["resource_wait_us", "scheduler_wait_us", "dependency_wait_us", "retry_wait_us", "untracked_head_us", "idle_us", "untracked_tail_us"];

function lost(context) {
  const { payload } = context, { attribution, floors, attribution_hints: advice } = payload;
  if (!attribution) return null;
  const parts = LOST.map((key) => ({ key, us: attribution[key] })).filter(({ us }) => us > 0).sort((a, b) => b.us - a.us);
  const spare = floors?.certified_headroom, said = ({ key, us }, at) => `${at ? TERMS[key].toLowerCase() : TERMS[key]}, ${duration(us)}`;
  return asked({ id: "attribution", question: "What was lost outside building?", also: ["overview", "pipeline_overhead", "floors"], json: ["attribution", "floors", "pipeline_overhead"],
    findings: ["wait-category", "execution-bound", "certified-headroom", "efficiency-score"],
    answer: parts.length ? `${parts.slice(0, 3).map(said).join("; ")}.` : "Nothing: the critical path was building all the time.",
    body: () => [parts.length ? barList(parts.map(({ key, us }) => ({ label: TERMS[key], note: advice?.[key], segments: [{ to: us / parts[0].us }], value: figure(`attribution.${key}`, us) }))) : null,
      typeof spare === "number" ? note(`With every task as long as it was, no schedule on the same resources finishes `, ...(spare > 0 ? ["more than ", figure("floors.certified_headroom", spare), " "] : []), "sooner.") : null,
      TIME_ANSWERS.pipeline_overhead(payload.pipeline_overhead) ? note("BuildStream's own work before the tasks: ", TIME_ANSWERS.pipeline_overhead(payload.pipeline_overhead)) : null] }, context);
}

const CACHE_FINDINGS = ["cache-hit-ratio", "cache-capacity", "cache-transfer-cost", "cache-trend-regression", "recc-cache-worth", "recc-compiled-elsewhere",
  "junction-cache-gap", "artifact-weight"];

function cached(context) {
  const { payload } = context, { cache, confidence, fetch_build_overlap: overlap } = payload;
  if (!cache && !overlap) return null;
  const { built_elements: built, cached_elements: had, hit_share: share, fetch } = cache ?? {}, reused = confidence?.critical_path_cached;
  const on = Array.isArray(reused) ? reused.length : reused;
  return asked({ id: "cache", question: "What came from the cache?", also: ["fetch_build_overlap"], json: ["cache", "fetch_build_overlap"], findings: CACHE_FINDINGS,
    answer: typeof built !== "number" || typeof had !== "number" ? "This run does not say." : !had ? `Nothing: all ${many(built, "element")} were built.`
      : `${many(had, "element")}; ${tally(built)} ${built === 1 ? "was" : "were"} built.`,
    body: () => [typeof share === "number" ? note(`The cache answered for ${quantity(share, "share")} of the two together.`) : null,
      fetch?.fetched === 0 && fetch.already_present ? note("Nothing was downloaded: every source was already on this machine.")
        : fetch?.fetched ? note(`${many(fetch.fetched, "source")} had to be downloaded.`) : null,
      on > 0 ? note(`${many(on, "element")} of the critical path came from the cache too, so a build from nothing takes longer.`) : null,
      typeof overlap?.overlap_us === "number" ? note(`Downloads and builds ran together for ${duration(overlap.overlap_us)}; ${duration(overlap.fetch_prefix_us)} of downloads came before the first build.`) : null] }, context);
}

/** A saved page has no Perfetto page beside it, so its questions stand in the report. */
function timelineQueries({ payload, run, served }) {
  // `UX-650`: **unmapped, deliberately.** The questions span every role, from a recipe's owner to whoever runs the machines, so the row has no one reader.
  if (served) return null;
  const options = { hasTimeline: Boolean(run?.has_timeline), tracePlanes: run?.trace_planes, flowLosses: run?.trace_flow_losses, timelineDegraded: run?.timeline_degraded,
    timelineOmitted: run?.timeline_omitted, timelineRecipe: run?.timeline_recipe, elements: elementUids(payload),
    element: payload.headline?.top_actions?.find((one) => one?.element_uid)?.element_uid ?? null };
  return row({ id: "perfetto-questions", question: "What can I ask its timeline?", answer: `Queries to copy.${options.hasTimeline ? "" : " This file holds no timeline to open."}`,
    body: () => questionList(el, options) });
}

/** The answers a row of this part says as a sentence, read off published fields. */
export const TIME_ANSWERS = {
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
        ? `At least ${quantity(cpu, "duration_us")} of CPU went on configure steps, ${quantity(share, "share")} of all that Plane 2 saw.` : null;
  },
  joint_saving(value) {
    const { elements, joint_saving_us: joint, sum_of_individual_us: apart } = value ?? {};
    if (!elements?.length || typeof joint !== "number" || typeof apart !== "number") return null;
    return `A projection: if ${elements.length === 1 ? "this element" : `these ${tally(elements.length)} elements`} took no time, the critical path would be `
      + `${quantity(joint, "duration_us")} shorter${elements.length === 1 ? "." : `; priced one at a time, their savings add up to ${quantity(apart, "duration_us")}.`}`;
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
};

/** The answer that stands beside this part's question while it is shut. */
export const partTime = {
  id: "time",
  answer({ payload }) {
    const total = payload?.total_duration_us, share = payload?.headline?.chain_share;
    const worst = largest(Object.fromEntries(Object.entries(payload?.attribution ?? {}).filter(([key]) => key.endsWith("_us"))));
    if (typeof total !== "number" || !worst) return null;
    const held = payload.findings?.find((finding) => finding.id === "time-concentration")?.evidence, names = held?.rows?.map((row) => bare(row.element_uid)) ?? [];
    const chain = worst.key === "execution_on_chain_us";
    const first = chain && typeof share === "number" ? `The critical path is ${quantity(share, "share")} of the time tasks were running.`
      : `${duration(worst.value)} of the ${duration(total)} was ${chain ? "the critical path building" : TERMS[worst.key]?.toLowerCase() ?? "lost"}.`;
    return first + (names.length && typeof held.share_of_path === "number"
      ? ` ${names.length === 1 ? "One element" : `${tally(names.length)} elements`}, ${list(names)}, ${names.length === 1 ? "is" : "are"} ${quantity(held.share_of_path, "share")} of it.` : "");
  },
  // The older blocks these rows say in one place each.
  sections: ["overview", "attribution", "critical-path-drawn", "critical_path_detail", "binary_cost", "by_binary", "cpu_time", "configure_phase", "latent_heavies",
    "cache", "fetch_build_overlap", "wall_clock_share_us", "element_duration_distribution", "pipeline_overhead", "floors", "perfetto-questions"],
  draw(context) {
    return [...rowsOf([path, programs, heavies, lengths, lost, cached], context), alsoFound("time", context.payload.findings), timelineQueries(context)];
  },
};

// UX-1357: price dropping a chain edge; served, bga replays it; offline, the command.
export function renderEdgeWhatIf(payload, ask = null, options = {}) {
  const chain = (payload?.critical_path_detail ?? []).map((entry) => entry.element_uid);
  if (chain.length < 2) return null;
  const select = el("select", { "data-role": "edge-whatif-edge" }, chain.slice(1).map((succ, i) =>
    el("option", { value: String(i) }, `${chain[i]} → ${succ}`)));
  select.value = String(chain.length - 2);
  const label = el("label", {}, "Price dropping the chain edge ");
  labelFor(label, select, "edge-whatif");
  const answer = el("p", { "data-role": "edge-whatif-answer", "data-source": "none", "aria-live": "polite" });
  const pruned = el("p", { "data-role": "edge-whatif-pruned" });
  const settle = (source, text, names = "") => {
    answer.setAttribute("data-source", source);
    answer.textContent = text;
    pruned.textContent = names;
  };
  const show = () => {
    if (!ask) return settle("command", shellLine(["bga", "whatif", options.run ?? "RUN", "--drop-edge", chain[select.value], chain[+select.value + 1]]));
    settle("asking", "Asking bga…");
    Promise.resolve(ask([chain[select.value], chain[+select.value + 1]])).then(({ edges } = {}) => {
      const p = edges?.projected;
      if (!p) return settle("refused", (edges?.refusals ?? []).map((r) => r.sentence).join(" "));
      const at = +select.value;
      const reads = (to) => `the replay reads ${duration(p.baseline_makespan_us)} → ${duration(to)} `
        + `(observed ${duration(payload.total_duration_us)})`;
      const counts = `${p.elements_before} → ${p.elements_after} elements`;
      // UX-3422: where the drop prunes and the edge can move to runtime, that figure first.
      const priced = typeof p.kept_elements_us !== "number"
        ? `${reads(p.makespan_after_us)}, ${counts}.`
        : `${reads(p.kept_elements_us)} with it as a runtime edge, all ${p.elements_before} elements still built. `
          + `Deleted outright: ${duration(p.baseline_makespan_us)} → ${duration(p.makespan_after_us)}, ${counts}.`;
      settle("server", `Without ${chain[at]} → ${chain[at + 1]} ${priced} A priced question for the recipe `
        + "author, not a removal verdict: bga cannot know why the edge exists.",
      p.pruned.length ? `Pruned ${plural(p.pruned.length, "element")}: ${p.pruned.join(", ")}.` : "");
    }, (error) => settle("error", String(error?.message ?? error)));
  };
  const button = el("button", { type: "button" }, ask ? "Price it" : "Show the command");
  button.addEventListener?.("click", show);
  return el("div", { "data-role": "edge-whatif" }, el("p", {}, label, select, " ", button), answer, pruned);
}
