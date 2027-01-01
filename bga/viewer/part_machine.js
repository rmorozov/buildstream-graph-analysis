// `UX-4650`, `UX-4659`: part C of the page, how the machine was used.
import { lanes } from "./drawings.js";
import { bytes, el, elementLink, quantity, tally } from "./format.js";
import { alsoFound, asked, rowsOf, wholeTable } from "./findings.js";
import { duration } from "./primitives.js";
import { barList, key, note } from "./rows.js";
import { renderStructured } from "./structured.js";
import { plural } from "./tables.js";
import { many } from "./views.js";

/** `UX-4487`: how many stretches there were, or `null` where the table lists samples: an analysis from before it
 * published the count. The table is cut at `envelope.INTERVALS_MAX`, so the count can be more than its rows. */
const stretchCount = (payload, key) => payload?.utilization_envelope?.[key.replace("_share", "_stretches")] ?? null;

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

const LIMIT = { CPU: "the cores are", graph: "the dependencies are", memory: "the memory is" };
const ALLOWS = { CPU: ["The cores", "can feed"], graph: ["The dependencies", "can use"], memory: ["The memory", "holds"], host_cores: ["The host's cores", "allow"] };

/** `UX-4659`: the replayed length by number of builders, the run's own marked, up to the count past which nothing more changes. */
function sweepBars({ sweep, builders, sweep_binding: knee }) {
  const last = Math.max(builders ?? 1, knee?.builders ?? sweep.findIndex((us) => us === sweep.at(-1)) + 1), same = last + 1 < sweep.length && sweep.slice(last).every((us) => us === sweep.at(-1)), shown = same ? sweep.slice(0, last + 1) : sweep;
  const most = Math.max(...sweep);
  const rises = shown.some((us, at) => at && us > shown[at - 1]);
  return [el("p", { class: "note" }, "The length of this build, replayed with each number of builders:"),
    barList(shown.map((us, at) => ({ label: `${at + 1}${at === shown.length - 1 && same ? ` to ${tally(sweep.length)}` : ""}`, note: at + 1 === builders ? "as now" : null,
      segments: [{ to: us / most, tone: at + 1 === builders ? "time" : "rest" }], value: duration(us) })), { shown: 40, head: ["Builders", "Replayed", ""] }),
    note(`A replay is not a build: read the differences only. From ${tally(builders)} up it leaves out that elements slow each other down, so more builders look better than they would be.`
      + (rises ? ` Below ${tally(builders)} it takes off the time elements waited for a core, read from this one run, so a row can be longer than the one above it. That is the model, not the machine.` : ""))];
}

function builders(context) {
  const { payload } = context, { capacity_recommendation: advice, agent_sizing: sizing, occupancy, utilisation, capacity_verdict: verdict } = payload;
  if (!advice && !sizing && !occupancy && !verdict) return null;
  const { recommended_builders: use, builders: had, binding_constraint: limit, constraints = [], sweep } = advice ?? {};
  return asked({ id: "capacity_recommendation", question: "How many builders should it have?", also: ["agent_sizing", "capacity_verdict", "occupancy", "ready_queue", "utilisation"],
    json: ["capacity_recommendation", "agent_sizing", "capacity_verdict", "occupancy", "ready_queue", "utilisation"], findings: ["capacity-recommendation", "builders-starve-chain"],
    answer: typeof use === "number" ? `${tally(use)}${use === had ? ", as now" : typeof had === "number" ? `, not ${tally(had)}` : ""}${LIMIT[limit] ? `: ${LIMIT[limit]} the limit` : ""}.`
      : sizing?.absence ?? MACHINE_ANSWERS.occupancy(occupancy, payload) ?? "This run does not say.",
    // UX-1274: a ceiling at the sweep's top is where the range stopped, not a knee.
    body: () => [...constraints.filter((one) => typeof one.allows === "number").map((one) => {
      const [who, does] = ALLOWS[one.name] ?? [one.name, "allows"];
      return el("p", {}, `${who} ${does} ${tally(one.allows)}${one.name === "graph" && one.allows >= sweep?.length ? " or more" : ""}`, el("span", { class: "muted" }, ` ${one.reason}`));
    }), ...(sweep?.length > 1 ? sweepBars(advice) : []),
    // `UX-1254`: what the capture's own verdict and slots say, where no sweep does.
    ...[typeof use === "number" ? sizing?.absence : null, verdict?.verdict, MACHINE_ANSWERS.occupancy(occupancy, payload), MACHINE_ANSWERS.utilisation(utilisation)].filter(Boolean).map((said) => note(said))] }, context);
}

function coresAsked(context) {
  const { payload } = context, joined = Array.isArray(payload.element_join) ? payload.element_join : [], rows = joined.filter((row) => row.runq_us > 0 && row.runq_cpu_us > 0);
  if (!rows.length) return null;
  const starved = payload.findings?.find((finding) => finding.id === "jobs-starved")?.evidence;
  const top = [...rows].sort((a, b) => b.runq_us - a.runq_us).slice(0, 8), all = (row) => row.runq_cpu_us + row.runq_us, most = Math.max(...top.map(all));
  // The CPU beside a wait is of the processes the wait was read for, and what was not read is said.
  const partly = ({ runq_measured: of, runq_unmeasured: not }) => (not > 0 ? `read for ${tally(of)} of ${many(of + not, "process", "processes")}` : null);
  const unread = joined.filter((row) => row.cpu_us > 0 && typeof row.runq_us !== "number").length;
  return asked({ id: "cores-asked", question: "Did elements get the cores they asked for?", json: ["element_join"], findings: ["jobs-starved"],
    answer: starved?.element_count ? `No: ${tally(starved.element_count)} asked for ${many(starved.requested_jobs, "job")} and mostly waited for a free core.`
      : `Mostly: the longest wait for a core was ${duration(top[0].runq_us)}, in ${top[0].element}.`,
    body: () => [el("p", {}, key("time", "ran on a core"), key("rest", "ready, and waiting for one")),
      barList(top.map((row) => ({ label: elementLink(row.element), note: partly(row), segments: [{ to: row.runq_cpu_us / most }, { from: row.runq_cpu_us / most, to: all(row) / most, tone: "rest" }],
        value: duration(row.runq_cpu_us), aside: duration(row.runq_us) })), { head: ["Element", "Ran", "Waited"] }),
      note("Added up over the processes of each element, so it can be longer than the element took.", unread ? ` The wait of ${many(unread, "element")} was not read.` : ""),
      rows.length > top.length ? wholeTable("element_join", `All ${many(rows.length, "element")} that waited`) : null] }, context);
}

function idleCores(context) {
  const { payload } = context, { utilization_envelope: read, underutilized_intervals: idle = [], overcommitted_intervals: over, build_over_time: ran } = payload;
  if (!read) return null;
  const share = read.underutilized_share, count = stretchCount(payload, "underutilized_share"), span = ran?.span_us;
  const rows = [...idle ?? []].sort((a, b) => b.duration_us - a.duration_us);
  const absence = read.absence?.replace(/^./, (first) => first.toUpperCase());
  const beside = ({ building = [], ready_not_dispatched: ready = [] }) => el("span", {}, building.length ? elementLink(building[0].element) : "nothing",
    building.length > 1 ? ` and ${tally(building.length - 1)} more` : "", ready.length ? el("small", {}, ` ${tally(ready.length)} ready`) : null);
  return asked({ id: "utilization_envelope", question: "When did a core stand idle?", also: ["underutilized_intervals", "overcommitted_intervals"],
    json: ["utilization_envelope", "underutilized_intervals", "overcommitted_intervals"], findings: ["host-saturated", "disk-wait", "cpu-stolen"],
    grade: !read.available ? null : share > WELL_USED ? "medium" : null,
    answer: !read.available ? absence ?? "The cores were not sampled in this run." : !rows.length ? "Never, while an element ran or was ready."
      : `${quantity(share, "share")} of the sampled build${count === null ? "" : `, in ${many(count, "stretch", "stretches")}; the longest${count > rows.length ? " listed" : ""} took ${duration(rows[0].duration_us)}`}.`,
    body: () => [coresOverTime(payload), rows.length && span ? barList(rows.slice(0, 8).map((row) => ({ label: beside(row),
      segments: [{ from: row.start_offset_us / span, to: (row.start_offset_us + row.duration_us) / span, tone: "warn" }], value: duration(row.duration_us),
      aside: `${row.busy_cores.toFixed(1)} of ${plural(row.capacity_cores, "core")}` })), { head: ["Building then", "For", "Busy"] }) : null,
    rows.length > 8 ? wholeTable("underutilized_intervals", count > rows.length ? `The ${tally(rows.length)} costliest of ${tally(count)} stretches` : `All ${tally(rows.length)} ${count === null ? "samples" : "stretches"}`) : null,
    over?.length ? note(`For ${quantity(read.overcommitted_share, "share")} of it the host had more to run than cores, or was writing to swap.`) : null] }, context);
}

function memory(context) {
  const { payload } = context, held = payload.findings?.find((finding) => finding.id === "memory-envelope")?.evidence, sized = payload.agent_sizing?.memory;
  const swapped = payload.utilization_envelope?.swapped_bytes, largest = MACHINE_ANSWERS.peak_memory(payload);
  const has = typeof held?.envelope_bytes === "number";
  // UX-1272: one process's peak for each builder bounds nothing, in either direction.
  const said = typeof sized?.bytes !== "number" ? null : sized.bound === "upper" ? `At most ${bytes(sized.bytes)} for ${many(sized.builders, "builder")}.`
    : `${many(sized.builders, "builder")} \u00d7 the largest single process (${bytes(sized.per_element_bytes)}) = ${bytes(sized.bytes)}; not a bound.`;
  if (!has && !largest && !said) return null;
  return asked({ id: "peak_memory", question: "Is there enough memory?", also: ["resource_pressure"], json: ["peak_memory", "resource_pressure"], findings: ["memory-envelope", "slot-memory", "swap-observed"],
    answer: has ? `${held.fits === false ? "No" : "Yes"}: ${many(held.builders, "builder")} peak near ${bytes(held.envelope_bytes)} of ${bytes(held.host_memory_bytes)}.` : largest ?? said,
    body: () => [typeof held?.share_of_host === "number" ? barList([{ label: many(held.builders, "builder"), segments: [{ to: Math.min(1, held.share_of_host), tone: held.fits === false ? "bad" : "time" }],
      value: quantity(held.share_of_host, "share"), aside: "of the memory" }]) : null,
    held?.first_builders_that_does_not_fit ? note(`${many(held.first_builders_that_does_not_fit, "builder")} of this shape would not fit.`) : null,
    held?.elements_measured ? note(`Read from the ${many(held.elements_measured, "element")} whose memory was measured.`) : null,
    has && largest ? note(largest) : null, said && (has ? sized.builders !== held.builders : largest) ? note(said) : null, swapped > 0 ? note(`${bytes(swapped)} went to and from swap.`) : null] }, context);
}

function remote(context) {
  const held = context.payload.findings?.find((finding) => finding.id === "remote-execution-whatif")?.evidence;
  const ways = [["Whole elements sent away", held?.unbounded_builders], ["Compiles sent away", held?.compiler_offload]].filter(([, way]) => typeof way?.wall_us_after === "number");
  if (!ways.length) return null;
  const most = Math.max(...ways.map(([, way]) => way.wall_us_before));
  return asked({ id: "remote-execution", question: "Would remote execution help?", findings: ["remote-execution-whatif"],
    answer: `At most: ${ways.map(([what, way]) => `${duration(way.wall_us_after)} with ${what.toLowerCase()}`).join(", ")}.`,
    body: () => [barList(ways.map(([label, way]) => ({ label, note: way.assumption, segments: [{ to: way.wall_us_after / most }, { from: way.wall_us_after / most, to: way.wall_us_before / most, tone: "rest" }],
      value: duration(way.wall_us_after), aside: `from ${duration(way.wall_us_before)}` })), { head: ["", "At most", ""] })] }, context);
}

function pool(context) {
  const value = context.payload.jobserver;
  if (!value || !Object.keys(value).length) return null;
  const { tokens_idle_share: idle, tokens_starved_share: starved, pool_ceiling: ceiling } = value;
  return asked({ id: "jobserver", question: "Did the shared job slots help?", json: ["jobserver"], findings: ["pool-escape"],
    answer: typeof idle === "number" && typeof starved === "number" ? `${typeof ceiling === "number" ? `Of ${many(ceiling, "slot")}, some` : "Some slots"} lay free beside an idle core for ${quantity(idle, "share")} of the build; none was left for ${quantity(starved, "share")}.`
      : `This run had ${typeof ceiling === "number" ? many(ceiling, "slot") : "a pool"}.`,
    body: () => renderStructured("jobserver", value, {}, context.schemas?.[context.payload.schema]?.properties?.jobserver) }, context);
}

/** The answers a row of this part says as a sentence, read off published fields. */
const MACHINE_ANSWERS = {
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
  ready_queue(value, payload) {
    const { nonzero_fraction: share, peak_depth: peak } = value ?? {};
    if (typeof share !== "number" || payload?.ready_queue?.counts !== "builder_free") return null;
    return share > 0 ? `Ready work waited beside a free slot for ${quantity(share, "share")} of the build, `
      + `${many(peak, "task")} at once at most.` : "Ready work never waited beside a free slot.";
  },
  peak_memory(payload) {
    const rows = (Array.isArray(payload?.element_join) ? payload.element_join : []).filter((row) => typeof row?.peak_rss_bytes === "number");
    if (!rows.length) return null;
    const top = rows.reduce((a, b) => (b.peak_rss_bytes > a.peak_rss_bytes ? b : a));
    return `No process that was measured exceeded ${bytes(top.peak_rss_bytes)}; the largest ran in ${top.element}.`;
  },
};

//: `UX-4629`: the share of the build a core may stand idle with work to do and the machine still be well used.
const WELL_USED = 0.1;

/** The answer that stands beside this part's question while it is shut. */
export const partMachine = {
  id: "machine",
  answer({ payload }) {
    // `UX-4629`: a yes or a no first, from how long a core stood idle with work to do.
    const { available, overcommitted_share: over, underutilized_share: idle, swapped_bytes: swapped } = payload?.utilization_envelope ?? {};
    const { busy_cores_mean: busy, cores } = payload?.build_over_time ?? {};
    if (available && typeof over === "number" && typeof idle === "number") {
      const said = idle <= WELL_USED ? "Yes" : idle < 0.5 ? "Mostly" : "No";
      const used = typeof busy === "number" && cores ? `${busy.toFixed(1)} of ${quantity(cores, "count")} cores were busy on average` : null;
      const why = said === "Yes" ? (over >= WELL_USED ? "more builders would only wait for one" : null)
        : `a core stood idle with work to do for ${quantity(idle, "share")} of the sampled build`;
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
  // The older blocks these rows say in one place each.
  sections: ["capacity_recommendation", "agent_sizing", "occupancy", "utilisation", "capacity_verdict", "ready_queue", "utilization_envelope", "underutilized_intervals",
    "overcommitted_intervals", "jobserver", "peak_memory", "resource_pressure"],
  draw(context) {
    return [...rowsOf([builders, coresAsked, idleCores, memory, remote, pool], context), alsoFound("machine", context.payload.findings)];
  },
};
