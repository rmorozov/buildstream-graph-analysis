// `UX-4650`: part E of the page, what changed since an earlier run.
import { GRADE_EXHIBIT, SCALE, exhibitAxis, exhibitTwin, nameDrawing, titled } from "./drawings.js";
import { childNode, el, hintsOf } from "./format.js";
import { ABSENT, duration, mib, svg } from "./primitives.js";
import { buildTable } from "./structured.js";
import { plural } from "./tables.js";
import { declareReaders, markerPoint, notNullish, verdictMarker, verdictMarkers } from "./views.js";
import { compareLead } from "./findings.js";

// UX-221: the strip that answers "because of what?".
//
// `renderBand` says the candidate is outside the noise band. It cannot
// say which elements put it there, because until UX-221 the payload had
// no per-element deltas to say it with - `compare/v1` carried whole-run
// floors and per-*category* attribution, and the only elements in it at
// all were the ones a change added or removed.
//
// Read straight off `element_deltas.rows`, in the order the payload
// ranked them. A viewer sorting these itself would be a second
// comparison, disagreeing with `bga compare` the moment either changed -
// UX-214's failure, and the reason this was a payload item first.
export function renderCulprits(compare, schema = null) {
  const deltas = compare?.element_deltas;
  const rows = deltas?.rows ?? [];
  if (!rows.length) return null;

  const section = document.createElement("section");
  section.setAttribute("data-section", "culprits");
  section.setAttribute("data-toc-label", "Which elements changed");
  const heading = document.createElement("h2");
  heading.textContent = "Which elements changed";
  section.append(heading);
  // `UX-650`: **unmapped, deliberately.** `band` declares R4 because it
  // renders `verdict_kind`, the field the exit code gates on; this
  // renders `element_deltas.rows`, which no verdict and no finding
  // reads. Whether the elements behind a regression are the
  // gatekeeper's follow-up or their owner's is not a question the code
  // answers, so it is left where `UX-643` left `decision`.

  // `UX-1188`: how many moved, from `counts`; the lists are this table, opened in the payload's ranking.
  const counts = deltas.counts ?? {};
  section.append(el("p", { "data-role": "delta-counts" },
    `${Object.keys(counts).filter((k) => counts[k]).map((k) => `${counts[k].toLocaleString("en-US")} ${k.replaceAll("_", " ")}`)
      .join(", ")} of ${plural(rows.length, "element")}.`));
  const node = childNode(childNode(schema, "element_deltas"), "rows");
  const { table, tools } = buildTable("element_deltas", rows, hintsOf(node), node);
  section.append(tools, table);

  // The honesty line. A per-element delta is not judged against a noise
  // band - there isn't one - and a strip that coloured rows without
  // saying so would be claiming a verdict it cannot support.
  const caveat = document.createElement("p");
  caveat.className = "muted";
  caveat.setAttribute("data-role", "not-banded");
  caveat.textContent = deltas.banded
    ? "Each row is judged against its own noise band."
    : "These are raw changes, not judged against a noise band — only the "
      + "run as a whole is.";
  section.append(caveat);
  return section;
}

export function bandGeometry(compare) {
  const band = compare.baseline_band;
  if (!band) return null;

  const low = band.band_low_us ?? band.low_us ?? band.low;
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
  const min = lo - pad, max = hi + pad;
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

export function renderBand(compare) {
  const geometry = bandGeometry(compare);
  if (!geometry) return null;

  // UX-316: exhibit grade, and the height is the scale's `figure` - a
  // composed drawing with lanes. The number is what it always was; what
  // changed is that it is now read from one place, so the grade walk can
  // hold it and a fourth drawing cannot invent a fifth height.
  const H = SCALE[GRADE_EXHIBIT].figure;
  const figure = svg("svg", {
    viewBox: `0 0 100 ${H}`, class: "band", preserveAspectRatio: "none",
    role: "img", "data-grade": GRADE_EXHIBIT, "data-where": geometry.where,
    "data-disputed": String(geometry.disputed),
    "data-candidate-x": geometry.candidate.x.toFixed(3),
    "data-band-x": geometry.band.x.toFixed(3),
    "data-band-width": geometry.band.width.toFixed(3),
    "data-observed-x": geometry.observed.x.toFixed(3),
    "data-observed-width": geometry.observed.width.toFixed(3),
  });
  // UX-212: the two rectangles differed by fill alone, and the caption
  // was doing the work the drawing should. The extent is drawn open -
  // a dashed outline around what the baselines *reached* - and the
  // band solid, because the band is the claim and the extent is its
  // context. Presentation attributes, so `filter: grayscale` cannot
  // take them away.
  // UX-1204 (§6e.9): every mark says its value on hover.
  const span = (what, { low, high }) => `${what} ${duration(low)} → ${duration(high)}`;
  figure.append(titled(svg("rect", {
    x: geometry.observed.x, width: geometry.observed.width,
    y: 18, height: 26, class: "observed", "data-role": "observed",
    "data-outline": "dashed", "stroke-dasharray": "2 1.5",
    "stroke-width": 0.6, "fill-opacity": 0.35,
  }), span("observed", geometry.observed)));
  figure.append(titled(svg("rect", {
    x: geometry.band.x, width: geometry.band.width,
    y: 24, height: 14, class: "band-strip", "data-role": "band",
    "data-outline": "solid", "stroke-width": 0.6,
  }), span("band", geometry.band)));
  for (const [i, run] of geometry.runs.entries()) {
    figure.append(titled(svg("circle", {
      cx: run.x, cy: 31, r: 1.4, class: "baseline-dot", "data-role": "run",
      "data-value": run.value,
    }), `baseline ${i + 1} ${duration(run.value)}`));
  }
  figure.append(titled(svg("line", {
    x1: geometry.candidate.x, x2: geometry.candidate.x, y1: 8, y2: 54,
    class: "candidate", "data-role": "candidate",
    "data-value": geometry.candidate.value,
  }), `candidate ${duration(geometry.candidate.value)}`));

  const wrapper = document.createElement("section");
  wrapper.setAttribute("data-section", "band");
  const heading = document.createElement("h2");
  heading.textContent = "The band";
  // UX-209: the answer in one sentence. The long explanation is kept -
  // nothing is removed from the page or the export - but it stops
  // re-teaching `UX-170` at paragraph length on every render, to
  // readers whose comparison is not even disputed.
  const caption = document.createElement("p");
  caption.className = "muted";
  caption.textContent = geometry.disputed
    ? "The candidate is outside the noise band but inside the range the "
      + "baselines themselves spanned, so compare declines to call it."
    : `The candidate is ${geometry.where}.`;
  wrapper.append(heading, figure, caption);
  // `UX-650`: R4 - the band calls this run in or out of the noise, and
  // "is it normal?" is R4's question; `verdict_kind` is the field
  // `_compare_exit_code` gates on and `ci_comment.py` reports.
  declareReaders(wrapper, ["R4"]);
  // UX-316 (§2a): the band's twin. Every row is a published edge of
  // `compare/v1` - the geometry object holds the values beside the
  // positions, so the table and the drawing cannot disagree.
  const twin = exhibitTwin(document, ["Mark", "Value"], [
    ["candidate", String(geometry.candidate.value)],
    ["band low", String(geometry.band.low)],
    ["band high", String(geometry.band.high)],
    ["observed low", String(geometry.observed.low)],
    ["observed high", String(geometry.observed.high)],
    ...geometry.runs.map((run, i) => [`baseline ${i + 1}`, String(run.value)]),
  ]);
  wrapper.append(twin);
  // `UX-1017` (styleguide §6e.9): the caption is this drawing's own
  // sentence, and the twin above is where every value it names lives.
  nameDrawing(figure, caption.textContent, twin);
  if (geometry.disputed) {
    const why = document.createElement("details");
    why.className = "muted";
    why.setAttribute("data-fold", "band-why");
    const summary = document.createElement("summary");
    summary.textContent = "Why this is not a regression";
    const body = document.createElement("p");
    body.textContent =
      "The marker sits between the strip and the dots' extent: the "
      + "baseline set is too scattered for its own band to contain it. "
      + "UX-170 calls this the disputed region - a set that cannot "
      + "support the claim, rather than a run that got worse.";
    why.append(summary, body);
    wrapper.append(why);
  }
  return wrapper;
}

/**
 * `UX-725`: the band's refusal, once, where the band would have been -
 * not the two lines `bga compare` printed internally while `bga view`
 * built it (`ERROR ...` and `Error: ...`, on an export that succeeded).
 * `data-empty` reuses `UX-388`'s rail marker: this section exists and
 * says it has nothing, same as an empty population does.
 */
export function renderBandUnavailable(reason) {
  const wrapper = document.createElement("section");
  wrapper.setAttribute("data-section", "band");
  wrapper.setAttribute("data-empty", "true");
  const heading = document.createElement("h2");
  heading.textContent = "The band";
  const note = document.createElement("p");
  note.className = "empty-population";
  note.textContent = `No comparison band: ${reason}`;
  wrapper.append(heading, note);
  // Same reader as `renderBand`'s: R4 asks "is it normal?", and this is
  // that question's site whichever answer it has - a card, not a band.
  declareReaders(wrapper, ["R4"]);
  return wrapper;
}

export function renderTrend(store, schema = undefined,
                            aggregate = undefined, showAll = null) {
  // UX-335: a row that is not an object is not a snapshot. `store/v1`
  // says every entry is one, and a store written by a half-finished
  // prune or an interrupted snapshot can carry a `null` anyway - at
  // which point `r.total_duration_us` below threw and took the *page*
  // with it, not the trend. Dropped rather than drawn, and counted, so
  // the drawing can say it is speaking for fewer runs than the store
  // holds.
  const all = store?.snapshots ?? [];
  const rows = all.filter((row) => row && typeof row === "object");
  const unreadable = all.length - rows.length;
  if (rows.length < 2) return null;
  const markers = verdictMarkers(schema);

  // UX-316: the store diagram is exhibit grade - it is the section's
  // whole answer, and the field pass read it as "unreadable because
  // everything is very small". Its box comes from the scale's `spark`
  // (a line over an order is what this is), and the marks come from the
  // box: a dot written as `1.3` was a dot sized for a box of 40, and it
  // would have stayed that size while the box grew.
  const W = SCALE[GRADE_EXHIBIT].width, H = SCALE[GRADE_EXHIBIT].spark;
  const dot = H / 30;
  // UX-203: the axis is duration. It was `bytes`, so the trend
  // answered "is this project drifting" with disk usage.
  const sizes = rows.map((r) => r.total_duration_us ?? 0);
  const max = Math.max(...sizes, 1);
  const x = (i) => (rows.length === 1 ? W / 2 : (i / (rows.length - 1)) * W);
  const y = (v) => H - (v / max) * (H - dot * 4.5) - dot * 2.25;

  const figure = svg("svg", {
    viewBox: `0 0 ${W} ${H}`, class: "trend", preserveAspectRatio: "none",
    role: "img", "data-grade": GRADE_EXHIBIT, "data-points": rows.length,
  });
  // UX-234: the distribution the points come from, drawn behind them.
  // Every edge is a published figure of `store-aggregate/v1` - the page
  // picks no percentile and computes none - and nothing is drawn at all
  // when the store mixes host classes, because one band over two
  // machines is exactly the blend the aggregate refuses.
  const shape = trendDistribution(aggregate);
  if (shape) {
    figure.append(titled(svg("rect", {
      x: 0, y: y(shape.p95), width: W,
      height: Math.max(0, y(shape.median) - y(shape.p95)),
      class: "trend-band", "data-band": "median-p95",
      "data-median": shape.median, "data-p95": shape.p95,
    }), `median ${duration(shape.median)} → p95 ${duration(shape.p95)}`));
    figure.append(titled(svg("line", {
      x1: 0, x2: W, y1: y(shape.median), y2: y(shape.median),
      class: "trend-median", "data-median": shape.median,
    }), `median ${duration(shape.median)}`));
  }
  figure.append(svg("polyline", {
    points: rows.map((r, i) => `${x(i)},${y(r.total_duration_us ?? 0)}`).join(" "),
    class: "trend-line", fill: "none",
  }));
  for (const [index, row] of rows.entries()) {
    // Incomplete snapshots are *marked*, not hidden: they occupy the
    // disk, and a trend that quietly dropped them would answer the
    // drift question with a curated subset.
    const reason = row.incomplete_reason;
    // UX-203: the verdict colours the dot - the question the trend is
    // asked is whether this build is drifting, and the verdict is the
    // answer the rest of the tool already gives for one pair.
    const verdict = row.verdict_kind ?? "";
    const point = reason
      ? markerPoint("cross", x(index), y(row.total_duration_us ?? 0), dot, {
          class: "trend-point incomplete",
          "data-stamp": row.stamp, "data-incomplete": reason })
      : markerPoint(verdictMarker(verdict, markers), x(index),
                    y(row.total_duration_us ?? 0), dot, {
          class: `trend-point${row.alias ? " aliased" : ""}`
                 + (verdict ? ` verdict-${verdict}` : ""),
          "data-stamp": row.stamp, "data-alias": row.alias ?? "",
          "data-verdict": verdict });
    // Size is still here, demoted to where it belongs: a detail you can
    // hover for, not the axis the question is answered on.
    const tip = svg("title");
    tip.textContent = [
      row.stamp,
      notNullish(row.total_duration_us) ? duration(row.total_duration_us) : null,
      verdict ? verdict.replace(/_/g, " ") : null,
      notNullish(row.cache_hit_rate)
        ? `${(row.cache_hit_rate * 100).toFixed(0)}% cache hits` : null,
      notNullish(row.bytes) ? mib(row.bytes) : null,
    ].filter(Boolean).join(" · ");
    point.append(tip);
    figure.append(point);
  }

  const wrapper = document.createElement("section");
  wrapper.setAttribute("data-section", "store-trend");
  // `UX-528`: the page is handed the last `STORE_WINDOW` rows and the
  // store's own count beside them, so the heading says which it is
  // drawing. At 100 snapshots the picker drew 100 options and this
  // twin 100 rows; `bga_view.STORE_WINDOW` is where that stopped.
  const held = Number(store?.count);
  const windowed = Number.isFinite(held) && held > rows.length;
  const heading = document.createElement("h2");
  heading.textContent = windowed
    ? `The store (the last ${rows.length} of ${held} snapshots)`
    : `The store (${rows.length} snapshots)`;
  // UX-209: the shape, then one line. The reasons stay behind a fold
  // rather than leaving the page - a reader who wants to know why a
  // cross is a cross is one click away, and a reader who does not is
  // no longer scrolling past it.
  const caption = document.createElement("p");
  caption.className = "muted";
  const incomplete = rows.filter((r) => r.incomplete_reason);
  caption.textContent = incomplete.length
    ? `${rows.length} snapshots \u00b7 ${incomplete.length} not measurements`
    : `${rows.length} snapshots \u00b7 all finished`;
  // UX-335: and how many rows this drawing could not read at all. Said
  // rather than silently dropped - a trend over 3 of 4 snapshots that
  // presents itself as a trend over 4 is the kind of quiet wrong this
  // repository spends its rounds removing.
  if (unreadable) {
    caption.textContent += unreadable === 1
      ? ` \u00b7 1 row in this store could not be read and is not drawn`
      : ` \u00b7 ${unreadable} rows in this store could not be read and `
        + `are not drawn`;
    wrapper.setAttribute("data-unreadable-rows", String(unreadable));
  }
  wrapper.append(heading, figure);
  // `UX-650`: R4 - the same verdict over the stored history, one point
  // per snapshot coloured by `verdict_kind`: "is this normal?" asked of
  // every run before this one.
  declareReaders(wrapper, ["R4"]);
  // UX-316 (§2a): an exhibit's ends are read, not hovered - and it is
  // paired with its table twin, so the drawing never hoards values a
  // reader wants as rows. Both are built from `rows`, which is what the
  // drawing itself was handed: no second reading of the store.
  wrapper.append(exhibitAxis(document, [
    { name: "first", at: 0, label: rows[0].stamp },
    { name: "peak", at: (sizes.indexOf(max) / Math.max(1, rows.length - 1)) * 100,
      label: duration(max) },
    { name: "last", at: 100, label: rows[rows.length - 1].stamp },
  ]));
  wrapper.append(caption);
  // UX-1078: bga's own tail beside the build, only once a row carries it.
  const tailed = rows.some((row) => notNullish(row.bga_tail_us));
  const twinRows = (list) => list.map((row) => [
    row.stamp,
    notNullish(row.total_duration_us) ? duration(row.total_duration_us) : ABSENT,
    row.incomplete_reason ? row.incomplete_reason
      : (row.verdict_kind ?? ABSENT).replace(/_/g, " "),
    ...(tailed ? [tailCell(row)] : []),
  ]);
  const columns = ["Snapshot", "Duration", "Verdict",
                   ...(tailed ? ["bga after the build"] : [])];
  let twin = exhibitTwin(document, columns, twinRows(rows));
  wrapper.append(twin);
  // §3a.1: a window says how deep it goes and where the rest are. The
  // whole listing is a second document the server offers and nothing
  // fetches until this is pressed, so the rest cost the page nothing
  // while they are not wanted.
  if (windowed) {
    const more = document.createElement("p");
    more.className = "muted";
    more.setAttribute("data-role", "store-window");
    more.setAttribute("data-shown", String(rows.length));
    more.setAttribute("data-held", String(held));
    more.textContent = `Drawn from the last ${rows.length} of this `
      + `project's ${held} snapshots. `;
    if (showAll) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "show-all-cards";
      button.setAttribute("data-role", "store-show-all");
      button.title = `Load the other ${held - rows.length} snapshots and `
                     + `list all ${held} as a table`;
      button.textContent = `Show all ${held} snapshots`;
      button.addEventListener("click", async () => {
        const whole = await showAll();
        const all = (whole?.snapshots ?? []).filter(
          (row) => row && typeof row === "object");
        if (!all.length) {
          more.textContent += "The whole listing could not be read.";
          button.hidden = true;
          return;
        }
        const replacement = exhibitTwin(document, columns, twinRows(all));
        twin.replaceWith?.(replacement);
        twin = replacement;
        // UX-1169: the new twin is the route, and its toggle keeps its name.
        nameDrawing(figure, caption.textContent, twin);
        wrapper.setAttribute("data-store-all", String(all.length));
        button.hidden = true;
      });
      more.append(button);
    } else {
      more.textContent += "`bga snapshot --list` prints every row.";
    }
    wrapper.append(more);
  }
  // UX-234: what the band is, or why there is none. A refusal is data:
  // a chart that silently dropped its band would read as a store with
  // nothing to say about itself.
  const note = distributionNote(aggregate);
  if (note) {
    const line = document.createElement("p");
    line.className = "muted trend-distribution";
    line.setAttribute("data-distribution", shape ? "median-p95" : "refused");
    line.textContent = note;
    wrapper.append(line);
  }
  if (incomplete.length) {
    const why = document.createElement("details");
    why.className = "muted";
    why.setAttribute("data-fold", "trend-crosses");
    const summary = document.createElement("summary");
    summary.textContent = "What the crosses are";
    const body = document.createElement("p");
    body.textContent =
      "Snapshots that are not measurements ("
      + `${[...new Set(incomplete.map((r) => r.incomplete_reason))].join(", ")}`
      + "); they are on disk, so they are on the chart.";
    why.append(summary, body);
    wrapper.append(why);
  }
  // `UX-1017` (styleguide §6e.9): the caption is this drawing's own
  // sentence, and the twin is where every value it names lives.
  nameDrawing(figure, caption.textContent, twin);
  return wrapper;
}

/** UX-1078: `5.6 s beside a 34.7 s build`, or none before `tail.json`. */
function tailCell(row) {
  if (!notNullish(row.bga_tail_us)) return ABSENT;
  return notNullish(row.build_wall_us)
    ? `${duration(row.bga_tail_us)} beside a ${duration(row.build_wall_us)} build`
    : duration(row.bga_tail_us);
}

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
  return aggregate.refusal?.sentence ?? null;
}

/** The answer that stands beside this part's question while it is shut. */
export const partCompare = {
  id: "compare",
  // `UX-1257`: from `compare.json`, never the analyze payload.
  answer: ({ comparison }) => compareLead(comparison),
};

