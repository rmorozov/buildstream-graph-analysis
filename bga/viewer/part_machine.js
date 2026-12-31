// `UX-4650`: part C of the page, how the machine was used.
import { lanes } from "./drawings.js";
import { bytes, el, heading, quantity, sectionHead, tally, title } from "./format.js";
import { plural } from "./tables.js";
import { many } from "./views.js";

/** `UX-1254`: each row a published value and a link to the section it was read off. */
export function sizingCard(value, hint) {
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

/** `UX-4487`: how many stretches there were, or `null` where the table lists samples: an analysis from before it
 * published the count. The table is cut at `envelope.INTERVALS_MAX`, so the count can be more than its rows. */
export const stretchCount = (payload, key) => payload?.utilization_envelope?.[key.replace("_share", "_stretches")] ?? null;

/** `UX-4487`: how much of the sampled build the stretches cover, and the longest. */
export function stretchesSentence(rows, payload, key, what) {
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
export function coresOverTime(payload) {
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

/** The answer of each block of this part, read off published fields. */
export const MACHINE_ANSWERS = {
  // `UX-4488`: one for every block of figures that has something to say.
  utilization_envelope: (value) => (value?.available ? value.headline : value?.absence?.replace(/^./, (first) => first.toUpperCase())) ?? null,
  underutilized_intervals: (rows, payload) => stretchesSentence(rows, payload, "underutilized_share",
    (share) => `At least one core stood idle for ${share} of the sampled build while a task ran or was ready.`),
  overcommitted_intervals: (rows, payload) => stretchesSentence(rows, payload, "overcommitted_share",
    (share) => `The host was overcommitted for ${share} of the sampled build: load above its cores, or pages written to swap.`),
  agent_sizing(value) {
    const { builders, cores, memory } = value ?? {};
    if (typeof builders?.recommended !== "number") return null;
    return [many(builders.recommended, "builder"),
      typeof cores?.average === "number" ? `${cores.average.toFixed(1)} cores on average` : null,
      memory?.bound === "upper" && typeof memory.bytes === "number" ? `at most ${bytes(memory.bytes)} of memory` : null,
    ].filter(Boolean).join(", ") + ".";
  },
  occupancy(value, payload) {
    const { average_concurrency: mean, peak_concurrency: peak } = value ?? {};
    return typeof mean === "number" && typeof peak === "number"
      ? [`${mean.toFixed(1)} tasks ran at once on average, ${tally(peak)} at most.`,
        MACHINE_ANSWERS.ready_queue(payload?.ready_queue, payload)].filter(Boolean).join(" ") : null;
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
  resource_pressure(value) {
    const { measured, unmeasured } = value ?? {};
    return typeof measured === "number" && typeof unmeasured === "number"
      ? `The counters were read for ${tally(measured)} of ${many(measured + unmeasured, "process", "processes")}.` : null;
  },
};

/** The answer that stands beside this part's question while it is shut. */
export const partMachine = {
  id: "machine",
  // What the run was given and how much of it was used - the two
  // numbers the chapter's own verdict is computed from.
  // `UX-678`: `sweep_memory_builders`/`sweep_binding` render generically
  // as structured data on this section; naming the memory bound in this
  // sentence is out of this track.
  // `UX-4623`: how its cores went, where the host was sampled.
  answer({ payload }) {
    // `UX-4629`: a yes or a no first, from how long a core stood idle with work to do.
    const { available, overcommitted_share: over, underutilized_share: idle, swapped_bytes: swapped } = payload?.utilization_envelope ?? {};
    const { busy_cores_mean: busy, cores } = payload?.build_over_time ?? {};
    if (available && typeof over === "number" && typeof idle === "number") {
      const said = idle <= WELL_USED ? "Yes" : idle < 0.5 ? "Mostly" : "No";
      const used = typeof busy === "number" && cores ? `${busy.toFixed(1)} of ${quantity(cores, "count")} cores were busy on average` : null;
      const why = said === "Yes" ? (over >= WELL_USED ? "more builders would only wait for one" : null)
        : `a core stood idle with work to do for ${quantity(idle, "share")} of the build`;
      const act = payload.capacity_recommendation?.verdict?.split(": ")[0];
      return `${said}${used || why ? `: ${[used, why].filter(Boolean).join(", and ")}` : ""}.`
        + (swapped > 0 ? ` It moved ${quantity(swapped, "bytes")} to and from swap.` : "") + (act ? ` ${act}.` : "");
    }
    const slots = payload?.capacity_recommendation?.builders
      ?? payload?.utilisation?.effective_cpus;
    const used = payload?.floors?.occupancy_share;
    if (typeof used !== "number") return null;
    return (typeof slots === "number"
      ? `${quantity(slots, "count")} builder slots, ` : "")
      + `${quantity(used, "share")} of their time used.`;
  },
};

// The chapters, in the order the document reads. Each names the
// question it answers, and holds the sections that answer it.
//: `UX-4629`: the share of the build a core may stand idle with work to do and the machine still be well used.
const WELL_USED = 0.1;
