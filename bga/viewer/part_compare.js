// `UX-4650`: part E of the page, what changed since an earlier run. `UX-4661`: drawn as rows.
import { el, elementLink } from "./format.js";
import { duration, mib } from "./primitives.js";
import { contained, shellLine } from "./controls.js";
import { plural } from "./tables.js";
import { declareReaders, notNullish } from "./views.js";
import { compareLead } from "./findings.js";
import { barList, copyText, key, note, row, track, views } from "./rows.js";

/** A row whose failure, shut or opened, costs that row alone (`UX-335`). */
function safeRow(payload, id, make) {
  return contained(document, id, payload, () => {
    const spec = make();
    return spec && row({ id, ...spec, body: () => contained(document, id, payload, spec.body) });
  });
}

const LISTS = [
  ["slower", "Slower", (one) => one.delta_us > 0],
  ["faster", "Faster", (one) => one.delta_us < 0],
  ["one", "In one build only", (one) => one.presence !== "both"],
];
const KEYS = { slower: [["rest", "in both builds"], ["warn", "added since"]], faster: [["rest", "in both builds"], ["time", "saved since"]], one: [] };
/** What a row in one of the two runs is, by the presence the comparison gives it. */
const ONE_SIDED = {
  appeared: "new", disappeared: "gone", reused: "reused", not_built_in_baseline: "not built last time", not_built_in_candidate: "not built this time",
};

/** `UX-221`: which elements moved, in the order the comparison ranked them; a sort here would be a second comparison. */
export function renderCulprits(compare) {
  // `UX-650`: **unmapped, deliberately.** No verdict and no finding reads `element_deltas.rows`, so whether these are the
  // gatekeeper's follow-up or their owner's is not a question the code answers.
  return safeRow("compare.json", "culprits", () => {
    const { rows = [], counts = {}, banded } = compare?.element_deltas ?? {};
    if (!rows.length) return null;
    const one = Object.keys(ONE_SIDED).filter((presence) => counts[presence]).map((presence) => `${counts[presence].toLocaleString("en-US")} ${ONE_SIDED[presence]}`);
    const said = (count) => (count ?? 0).toLocaleString("en-US");
    const both = counts.grew || counts.shrank ? `${said(counts.grew)} took longer, ${said(counts.shrank)} shorter` : "none took longer or shorter";
    return {
      question: "Which elements took longer?",
      answer: `Of ${plural(rows.length, "element")}, ${[both, ...one].join(", ")}.`,
      body: () => culpritLists(rows, banded),
    };
  });
}

function culpritLists(rows, banded) {
  const seat = el("div"), keys = el("p");
  let list = LISTS.find(([, , holds]) => rows.some(holds)) ?? LISTS[0], typed = "";
  const draw = () => {
    const found = rows.filter((one) => (typed ? one.element_uid.toLowerCase().includes(typed) : list[2](one)));
    const most = Math.max(1, ...found.map((one) => Math.max(one.baseline_us ?? 0, one.candidate_us ?? 0)));
    keys.replaceChildren(...(typed ? [...KEYS.slower, KEYS.faster[1]] : KEYS[list[0]]).map(([tone, text]) => key(tone, text)));
    seat.replaceChildren(found.length ? barList(found.map((one) => culprit(one, most)), { shown: 10, head: ["Element", "Change", "Now"] })
      : note(typed ? `No element's name has "${typed}" in it.` : "None."));
  };
  const box = el("input", { type: "search", id: "culprits-name", name: "culprits-name", placeholder: "Any element by name", "aria-label": "Any element by name" });
  box.addEventListener?.("input", () => { typed = box.value.trim().toLowerCase(); draw(); });
  const pick = views(LISTS.map(([value, label]) => [value, label]), list[0], (value) => {
    list = LISTS.find(([one]) => one === value);
    box.value = typed = "";
    draw();
  }, "Which elements");
  draw();
  return [el("div", { class: "view-line" }, pick, box), keys, seat,
    note(banded ? "Each element is judged against its own usual spread." : "Only the whole build is judged against its usual spread, not each element.")];
}

function culprit(one, most) {
  const before = one.baseline_us ?? 0, now = one.candidate_us ?? 0, both = one.presence === "both";
  const beyond = both && one.residual_us > 0 && one.delta_us > 0 ? `${duration(one.residual_us)} beyond what every element moved` : null;
  return {
    label: elementLink(one.element_uid),
    note: both ? beyond : ONE_SIDED[one.presence],
    segments: both ? [{ to: Math.min(before, now) / most, tone: "rest" }, { from: Math.min(before, now) / most, to: Math.max(before, now) / most, tone: now > before ? "warn" : "time" }]
      : [{ to: Math.max(before, now) / most, tone: "rest" }],
    value: both ? `${one.delta_us > 0 ? "+" : ""}${duration(one.delta_us)}` : "",
    aside: notNullish(one.candidate_us) ? duration(now) : `was ${duration(before)}`,
  };
}

export function bandGeometry(compare) {
  const band = compare.baseline_band;
  if (!band) return null;

  // `UX-4661`: a spread wider than its middle reaches under nothing, and no build does.
  const lowest = band.band_low_us ?? band.low_us ?? band.low;
  const low = typeof lowest === "number" ? Math.max(0, lowest) : lowest;
  const high = band.band_high_us ?? band.high_us ?? band.high;
  const observedLow = band.observed_low_us ?? band.min_us ?? low;
  const observedHigh = band.observed_high_us ?? band.max_us ?? high;
  const candidate = compare.reused?.read_total_us ?? compare.candidate?.total_duration_us;
  if ([low, high, candidate].some((v) => typeof v !== "number")) return null;

  // The axis spans whichever is wider - the band or what was observed -
  // with a margin so a candidate just outside is still on the canvas.
  const lo = Math.min(low, observedLow, candidate);
  const hi = Math.max(high, observedHigh, candidate);
  const pad = (hi - lo) * 0.1 || 1;
  const min = Math.max(0, lo - pad), max = hi + pad;
  const at = (value) => ((value - min) / (max - min)) * 100;

  const inBand = candidate >= low && candidate <= high;
  const inObserved = candidate >= observedLow && candidate <= observedHigh;
  return {
    min, max, at,
    band: { low, high, x: at(low), width: at(high) - at(low) },
    observed: { low: observedLow, high: observedHigh,
                x: at(observedLow), width: at(observedHigh) - at(observedLow) },
    candidate: { value: candidate, x: at(candidate) },
    runs: (band.runs ?? band.baseline_runs ?? [])
      .map((r) => (typeof r === "number" ? r : r.total_duration_us))
      .filter((v) => typeof v === "number")
      .map((value) => ({ value, x: at(value) })),
    // The three-way answer, taken from the payload's own verdict where
    // it has one rather than re-derived from the numbers.
    where: inBand ? "inside the band"
      : inObserved ? "outside the band, inside the observed range"
      : "outside both",
    disputed: !inBand && inObserved,
  };
}

const WHERE = {
  "inside the band": "Yes, it is",
  "outside the band, inside the observed range": "It cannot be said: it is outside the usual range, but earlier builds went as far. It is",
  "outside both": "No, it is outside the usual range:",
};

/** `UX-196`: this build against the usual spread of the builds before it; the lines hold every value the drawing has. */
export function renderBand(compare) {
  const section = safeRow("compare.json", "band", () => {
    const geometry = bandGeometry(compare);
    if (!geometry) return compare?.baseline_band_shortfall ? refusedBand(`${compare.baseline_band_shortfall.supplied} of the ${compare.baseline_band_shortfall.required} earlier builds it needs are here.`) : null;
    const { band, observed, candidate, disputed, runs } = geometry;
    const said = ({ low, high }) => (low > 0 ? `${duration(low)} to ${duration(high)}` : `up to ${duration(high)}`);
    const part = ({ x, width }, tone) => [{ from: x / 100, to: (x + width) / 100, tone }];
    return {
      question: "Is this build's length normal?",
      answer: `${WHERE[geometry.where]} ${duration(candidate.value)}; the usual range is ${said(band)}.`,
      body: () => [
        barList([
          { label: "Usual range", segments: part(band, "rest"), value: "", aside: said(band) },
          { label: "Earlier builds reached", note: runs.length ? runs.map((one) => duration(one.value)).join(", ") : null, segments: part(observed, "rest"), value: "", aside: said(observed) },
          { label: "This build", segments: part({ x: candidate.x - 0.5, width: 1 }, disputed || !geometry.where.startsWith("inside") ? "warn" : "time"), value: "", aside: duration(candidate.value) },
        ]),
        note(`The scale runs from ${duration(geometry.min)} to ${duration(geometry.max)}.`),
        disputed ? note("The earlier builds are too scattered for their own usual range to hold them all, so nothing is claimed from this one.") : null,
      ],
    };
  });
  return section && declareReaders(section, ["R4"]);
}

const refusedBand = (why) => ({ question: "Is this build's length normal?", answer: `It was not judged. ${why}`, body: () => note("A build is judged against the earlier ones of the same kind on the same kind of machine.") });

/** `UX-725`: the comparison's refusal, once, where its answer would be. */
export function renderBandUnavailable(reason) {
  const section = safeRow("run.json", "band", () => refusedBand(reason));
  section.setAttribute("data-empty", "true");
  section.querySelector(".section-answer")?.setAttribute("class", "section-answer empty-population");
  return declareReaders(section, ["R4"]);
}

/** `UX-4662`: the work whose output was already there. The words and hours are `bga cutoff`'s totals; its rows overlap, so nothing is added up here. */
export function renderRebuilt(asked, { served = false } = {}) {
  // `UX-650`: **unmapped, deliberately.** The document is asked for after the page is drawn and no finding reads it,
  // so no published join says whose question it is.
  const body = el("div", {}, note("Reading what the two builds made."));
  const section = row({ id: "rebuilt-for-nothing", question: "What was rebuilt for nothing?", answer: "Comparing the two builds\u2026", body });
  const say = (text) => { section.querySelector("[data-role=section-answer]").textContent = text; };
  section.settled = Promise.resolve(asked).then((document) => {
    const { cutoff, refusals = [], runs = [] } = document ?? {};
    const command = served && runs.length === 2 ? shellLine(["bga", "cutoff", runs[0].run, runs[1].run]) : null;
    if (!cutoff) {
      say(refusals.map((one) => one.sentence).join(" ") || "These two builds could not be compared.");
      body.replaceChildren(note("`bga cutoff` compares what two builds made."));
      return;
    }
    say(!cutoff.rekeyed ? "Nothing: no element was built again because of a change."
      : `${duration(cutoff.saved_us)} of ${duration(cutoff.rekeyed_build_us)} of building made what was already there.`);
    body.replaceChildren(...rebuiltBody(cutoff, command));
  });
  return section;
}

function rebuiltBody(cutoff, command) {
  if (!cutoff.rekeyed) return [note("Every element had the cache key it had last time.")];
  const own = cutoff.elements.filter((one) => one.cause !== "dependency");
  const stops = cutoff.elements.filter((one) => one.verdict === "identical" && one.saved_us > 0);
  const saved = cutoff.rekeyed_build_us ? cutoff.saved_us / cutoff.rekeyed_build_us : 0;
  return [
    el("p", {}, `${plural(cutoff.rekeyed, "element")} got a new cache key. ${cutoff.identical} came out exactly as before. `,
      own.length ? el("span", {}, "What changed itself: ", ...own.slice(0, 3).flatMap((one, i) => [i ? ", " : "", elementLink(one.element)]), own.length > 3 ? ` and ${own.length - 3} more.` : ".") : null),
    track([{ to: 1 - saved, tone: "time" }, { from: 1 - saved, to: 1, tone: "warn" }]),
    el("p", {}, key("time", "work that was needed"), key("warn", `${duration(cutoff.saved_us)} that changed nothing`)),
    stops.length ? el("h4", {}, "Where it could have stopped") : null,
    stops.length ? barList(stops.map((one) => ({ label: elementLink(one.element), segments: [{ to: one.saved_us / stops[0].saved_us, tone: "warn" }], value: duration(one.saved_us) })), { shown: 5, head: ["Came out the same", "Built above it"] }) : null,
    note("BuildStream does not stop by itself when an output comes out the same; a pinned copy of that element would. The rows overlap. It is time of building, not of waiting.",
      cutoff.unknown ? ` ${plural(cutoff.unknown, "element")} could not be compared and count as changed.` : ""),
    command ? copyText("Copy the command", command) : null,
  ].filter(Boolean);
}

/** `20261230T030915Z` as a reader writes it, in the UTC the store keeps. */
export const stampSaid = (stamp) => String(stamp).replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)\d\dZ/, "$1-$2-$3 $4:$5");

/** `UX-196`: the builds before this one, newest first. `UX-203`: their length and verdict, never their size on disk. */
export function renderTrend(store, { aggregate = null, showAll = null, served = false, many = null, current = null } = {}) {
  const section = safeRow("store.json", "store-trend", () => {
    const listed = store?.snapshots ?? [];
    // UX-335: a store cut short can hold a row that is none; it is dropped and counted.
    const builds = listed.filter((one) => one && typeof one === "object");
    if (builds.length < 2) return null;
    const lengths = builds.filter((one) => !one.incomplete_reason && notNullish(one.total_duration_us)).map((one) => one.total_duration_us);
    const lost = listed.length - builds.length;
    const range = lengths.length ? `${duration(Math.min(...lengths))} to ${duration(Math.max(...lengths))}` : "none of them finished";
    const held = Number(store.count) > builds.length ? Number(store.count) : null;
    return {
      question: "How long do builds of this project take?",
      answer: `${held ? `The last ${builds.length} of ${held}` : `All ${builds.length}`}: ${range}.${lost ? ` ${plural(lost, "row")} in this store could not be read and ${lost === 1 ? "is" : "are"} not drawn.` : ""}`,
      body: () => trendBody(builds, { aggregate, showAll, served, many, current, held }),
    };
  });
  if (!section) return null;
  const lost = store.snapshots.filter((one) => !one || typeof one !== "object").length;
  if (lost) section.setAttribute("data-unreadable-rows", String(lost));
  return declareReaders(section, ["R4"]);
}

function trendBody(builds, { aggregate, showAll, served, many, current, held }) {
  const seat = el("div", {}, trendLines(builds, served, current));
  const more = held && showAll ? el("button", { type: "button", "data-role": "store-show-all" }, `Show all ${held} builds`) : null;
  more?.addEventListener?.("click", async () => {
    const all = ((await showAll())?.snapshots ?? []).filter((one) => one && typeof one === "object");
    more.replaceWith(all.length ? "" : note("The whole list could not be read."));
    if (!all.length) return;
    seat.replaceChildren(trendLines(all, served, current, all.length));
    seat.setAttribute("data-store-all", String(all.length));
  });
  const spread = distributionNote(aggregate);
  return [seat,
    spread ? note(spread) : null, more,
    held && !showAll ? note("`bga snapshot --list` prints every build.") : null,
    many ? el("p", {}, el("a", { href: many }, "All builds of this project, by kind and machine")) : null];
}

function trendLines(builds, served, current, shown = 12) {
  const most = Math.max(1, ...builds.map((one) => one.total_duration_us ?? 0));
  return barList([...builds].reverse().map((one) => ({
    label: el(...(served && one.stamp !== current ? ["a", { href: `?run=${encodeURIComponent(one.stamp)}`, title: besideLength(one) }] : ["span", { title: besideLength(one) }]), stampSaid(one.stamp)),
    note: [one.stamp === current ? "this build" : null, one.alias, one.incomplete_reason, tailSaid(one)].filter(Boolean).join(", ") || null,
    segments: [{ to: (one.total_duration_us ?? 0) / most, tone: one.incomplete_reason ? "rest" : "time" }],
    value: notNullish(one.total_duration_us) ? duration(one.total_duration_us) : "",
    aside: one.incomplete_reason ? "not finished" : (one.verdict_kind ?? "").replaceAll("_", " "),
  })), { shown, head: ["Build", "Length", "Verdict"] });
}

/** `UX-203`: what else the row holds, on hover: a detail, and never what the bar is of. */
const besideLength = (one) => [notNullish(one.cache_hit_rate) ? `${(one.cache_hit_rate * 100).toFixed(0)}% from cache` : null, notNullish(one.bytes) ? `${mib(one.bytes)} on disk` : null].filter(Boolean).join(", ") || null;

/** UX-1078: bga's own work after the build, where the row has it. */
const tailSaid = (one) => (notNullish(one.bga_tail_us) ? `then ${duration(one.bga_tail_us)} of bga` : null);

/**
 * UX-234: the one distribution a trend may draw, or null.
 *
 * `blended` is published only when the store holds a single host class,
 * or when the caller passed `--blend` and took the mixed claim
 * themselves. The page never asks, so `mixes > 1` here means somebody
 * stated that claim on a command line, and a drawing is not the place
 * to inherit it.
 */
export function trendDistribution(aggregate) {
  const blended = aggregate?.blended;
  if (!blended || (blended.mixes ?? 1) !== 1) return null;
  const duration = blended.duration_us;
  if (!duration || !notNullish(duration.median) || !notNullish(duration.p95)) return null;
  return duration;
}

/** The sentence under the trend: the distribution, or the refusal. */
export function distributionNote(aggregate) {
  if (!aggregate) return null;
  const shape = trendDistribution(aggregate);
  if (shape) {
    return `Median ${duration(shape.median)} \u00b7 p95 ${duration(shape.p95)}`
      + ` over ${plural(shape.samples, "finished run")}`;
  }
  const classes = aggregate.host_classes?.length ?? 0;
  return classes > 1 ? `These builds are of ${classes} kinds and machines, so no one middle describes them.` : aggregate.refusal?.sentence ?? null;
}

const drawCompare = ({ comparison, run, store, aggregate, served, later }) => {
  const [current] = String(run.run ?? "").split("/").filter(Boolean).slice(-2);
  const here = globalThis.location?.search ?? "";
  return [
    comparison && renderCulprits(comparison),
    (comparison && renderBand(comparison)) || (run.comparison_unavailable && renderBandUnavailable(run.comparison_unavailable)),
    run.payloads?.includes("cutoff") && renderRebuilt(later("cutoff"), { served }),
    store && renderTrend(store, { aggregate, served, current, showAll: () => later("store-all"), many: served && run.payloads?.includes("many") ? `many.html${here}` : null }),
  ];
};

/** The answer that stands beside this part's question while it is shut, and its rows. */
export const partCompare = {
  id: "compare",
  // `UX-1257`: from `compare.json`, never the analyze payload.
  answer: ({ comparison }) => compareLead(comparison),
  draw: drawCompare,
};
