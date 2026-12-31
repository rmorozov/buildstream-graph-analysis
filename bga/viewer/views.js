// UX-196: three views where a drawing says what sentences strain to.
//
// The discipline from UX-193 still holds: these render *published*
// payloads, and they draw only where the generic table genuinely cannot
// say it. That is exactly two SVGs - the band strip and the store trend
// - and no library behind either. Everything else here is layout.
//
// Nothing below recomputes anything. `compare/v1` already carries the
// band edges, the observed extent and the verdict; `store/v1` already
// carries the sizes and the incomplete reasons. A viewer that did its
// own arithmetic would be a second implementation of the analysis, and
// the first thing it would do is disagree with the first one.

// UX-316: the size scale, and the two exhibit affordances, from the one
// module that owns them. `drawings.js` imports nothing, so this is not a
// cycle - and the alternative was a second copy of the scale, which is
// the defect §2a exists to end (`viewBox: "0 0 100 20"` was written out
// by hand in this file).
import { SCALE, GRADE_ANNOTATION, GRADE_EXHIBIT, exhibitAxis, exhibitTwin,
  nameDrawing, titled } from "./drawings.js";
// UX-334: `name`/`id` on every control, and a `<label>` that points at
// one. `controls.js` imports nothing, which is why this module may use
// it where it may not use `app.js` - see the note below.
import { commandLine, identify, labelFor } from "./controls.js";
import { ONE_COLOUR, TERMS, el, tally } from "./format.js";
import { plural } from "./tables.js";
// `UX-337`: the primitives the chapters share. Extracted because the
// chapters were *not* acyclic without them - see `primitives.js`.
import {
  ABSENT, SVG, svg, duration, mib, bar, OVERVIEW_SHOWN, elementAnchor, plainValue, headRow,
} from "./primitives.js";

// UX-699: `eqeqeq` disallows `== null`, so a null-or-undefined check is
// its own name rather than a loosened operator.
const notNullish = (value) => value !== null && value !== undefined;

/**
 * `UX-650`: the `R1`-`R5` tag, for a section the **page** builds.
 *
 * `sectionHead` builds it for the eleven payload sections off
 * `bga:readers`, which is the join of `provenance._CLAIMS` with
 * `findings.FINDING_READERS`. A page-built section is in no schema and
 * so in no join: its role is declared at the construction site, and
 * this writes the node `applyRole` already reads - one shape, not a
 * second mechanism. Empty at landing, like the other eleven.
 *
 * The declaration is a weaker source than the join, so each site
 * carries the argument for its role in one line, and a section whose
 * reader the code does not answer stays unmapped rather than guessed.
 */
export function declareReaders(section, roles) {
  const tag = document.createElement("span");
  tag.className = "reader-tag";
  tag.setAttribute("data-reader-tag", "");
  tag.setAttribute("data-readers", roles.join(" "));
  const head = section.querySelector?.("h2, h3");  // UX-1018
  (head ? headRow(head) : section).append(tag);
  return section;
}

// `UX-337`: this file was 2,531 lines. The element object moved to
// `element.js` and the decision panel to `decision.js`, along the
// chapter seams this file already carried - see those headers for the
// derivation that says the three are acyclic.
// --------------------------------------------------------------- band
//
// `UX-170`'s disputed region is the case this drawing exists for: a
// candidate outside the noise band but inside the range the baseline
// runs actually spanned. In prose that took a paragraph and still read
// like a paradox. Drawn, the marker simply lands between the strip's
// edge and the dots' extent, and the question answers itself.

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

// UX-212: a second channel for the verdict.
//
// The trend encoded `verdict_kind` as fill colour alone, so the one
// chart that answers "is this project drifting" said nothing about
// which way under `filter: grayscale`, a monochrome print, or the
// muted palettes some themes produce. The precedent was already in
// this function: an incomplete snapshot is a *cross*, because that
// difference survives anything.
//
// Shape, not colour, and named in a `data-marker` attribute so the
// encoding is something a reader (and a guard) can read off the
// element rather than infer from a stylesheet.
//
// *Which* shape is the schema's answer, not this file's: a map from
// verdict kind to shape lives on `store/v1`'s `verdict_kind` node,
// where it is validated to cover the vocabulary and to give no two
// kinds the same shape. `UX-214` is the reason - a second list of
// verdict kinds in JavaScript is a vocabulary waiting to diverge - and
// it is why nothing here names a verdict.
export function verdictMarkers(schema) {
  return schema?.properties?.snapshots?.items
    ?.properties?.verdict_kind?.["bga:markers"] ?? {};
}

export function verdictMarker(kind, markers = {}) {
  return markers[kind] ?? "circle";
}

/** One trend point, drawn as its verdict's shape. */
function markerPoint(marker, cx, cy, r, attrs) {
  // `data-cy` on every marker, whatever its shape: the y position is
  // the answer the chart gives, and a guard reading it should not have
  // to know whether this verdict happened to draw a circle.
  const shaped = { ...attrs, "data-marker": marker, "data-cy": cy };
  if (marker === "circle" || marker === "circle-open") {
    return svg("circle", {
      cx, cy, r,
      ...(marker === "circle-open"
        ? { "stroke-dasharray": `${(r * 0.9).toFixed(2)} ${(r * 0.6).toFixed(2)}`,
            "stroke-width": 0.7, "fill-opacity": 0.25 }
        : {}),
      ...shaped,
    });
  }
  const points = marker === "triangle-up"
    ? [[cx, cy - r * 1.25], [cx + r * 1.2, cy + r], [cx - r * 1.2, cy + r]]
    : marker === "triangle-down"
      ? [[cx, cy + r * 1.25], [cx + r * 1.2, cy - r], [cx - r * 1.2, cy - r]]
      : marker.startsWith("square")
        ? [[cx - r, cy - r], [cx + r, cy - r], [cx + r, cy + r], [cx - r, cy + r]]
        : marker === "cross"  // no verdict's shape: `square` is one (`UX-3776`)
          ? [[-1, -.5], [-.5, -1], [0, -.5], [.5, -1], [1, -.5], [.5, 0], [1, .5], [.5, 1], [0, .5], [-.5, 1], [-1, .5], [-.5, 0]]
            .map(([dx, dy]) => [cx + dx * r * 1.2, cy + dy * r * 1.2])
          : [[cx, cy - r * 1.4], [cx + r * 1.4, cy], [cx, cy + r * 1.4],
             [cx - r * 1.4, cy]];
  return svg("polygon", {
    ...(marker === "square-open" ? { "stroke-width": 0.7, "fill-opacity": 0.25 } : {}),
    points: points.map(([px, py]) => `${px.toFixed(2)},${py.toFixed(2)}`)
      .join(" "),
    ...shaped,
  });
}


// -------------------------------------------------------------- trend
//
// `--list`, made visual. The question is "is this project drifting",
// and the answer is a shape.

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


/**
 * `✓ high confidence · 100% task coverage · Plane 2 available`
 *
 * Every part read from a published field; a part with no field is
 * simply not said. The tick is the *band*, which `findings.py` decides
 * - the page does not get to call 0.87 high.
 */
export function statusLine(payload) {
  const confidence = payload?.confidence ?? {};
  const parts = [];
  if (confidence.band) {
    const mark = confidence.band === "high" ? "\u2713"
      : confidence.band === "low" ? "\u26a0" : "\u00b7";
    parts.push(`${mark} ${confidence.band} confidence`);
  } else if (typeof confidence.primary === "number") {
    parts.push(`confidence ${(confidence.primary * 100).toFixed(0)}%`);
  }
  if (typeof confidence.task_coverage === "number") {
    parts.push(`${(confidence.task_coverage * 100).toFixed(0)}% task coverage`);
  }
  const plane2 = payload?.plane2_coverage;
  const absence = payload?.plane2_absence;
  const j = /Plane 2 not attached.+/.exec(absence);
  const big = /^Plane 2 is \d/.test(absence) ? "Plane 2 too large to join here" : null;
  const declined = /asked not to read it/.test(absence) ? "Plane 2 not read (--no-plane2)" : null;
  const other = /shares no element/.test(absence) ? "Plane 2 not used (not this run's report)" : null;
  parts.push(plane2 && typeof plane2.processes === "number"
    ? `Plane 2: ${tally(plane2.processes)} processes` : j?.[0] ?? big ?? declined ?? other ?? PLANE2_NOT_CAPTURED);
  return parts.join(" \u00b7 ");
}

// `UX-536`: the evidence line's verdict, exported - a section that
// would otherwise present an empty join as zeros says the same words.
export const PLANE2_NOT_CAPTURED = "Plane 2 not captured";

// The same three sentences the CLI banners use. One source, so the
// page and the terminal cannot describe the same run differently.
export const INCOMPLETE = {
  failed: "This build failed: durations from a run that did not finish "
          + "are not measurements.",
  interrupted: "This capture was interrupted: durations from a run that did "
               + "not finish are not measurements.",
  suspended: "This capture spans a suspend: Plane 1 counts the sleep as "
             + "build time and Plane 2 does not, so the durations here are "
             + "not measurements.",
};


// ------------------------------------------------- UX-206: two graphs

// No general DAG viewer. The external review and Direction 7 arrived at
// that restraint independently: a BuildStream DAG rendering answers no
// question anyone asks, and the temptation to build one loses to the
// two drawings that *are* questions. Neither needs a layout algorithm -
// one is a list with widths, the other is an indented list.


// `UX-319`: exported, because the chain has **two** surfaces - this
// drawing and the element listing `app.js` lifts into its own section -
// and one chain folded at two different places would be two chains.
export const PATH_HEAD = 6;
export const PATH_TAIL = 3;
const PATH_ROWS = PATH_HEAD + PATH_TAIL + 6;

/** `UX-2924`: a chain's runs in chain order - an element drawn at rest, or a stretch folded behind one control.
 *  The longest are drawn, at most `PATH_HEAD + PATH_TAIL`, in at most `PATH_ROWS` rows with their folds. */
export function foldPath(detail) {
  const took = (entry) => Number(entry?.duration_us) || 0;
  if (detail.length <= PATH_HEAD + PATH_TAIL + 1) return detail.map((_, at) => ({ at }));
  const byLength = detail.map((entry, at) => [took(entry), at]).filter(([us]) => us > 0)
    .sort((a, b) => b[0] - a[0] || a[1] - b[1]).map(([, at]) => at);
  const runsOf = (longest) => {
    const runs = [];
    detail.forEach((entry, at) => {
      if (longest.has(at)) return runs.push({ at });
      const idle = !took(entry), last = runs[runs.length - 1];
      if (!last?.folded) return runs.push({ folded: [at], idle });
      last.idle &&= idle;
      return last.folded.push(at);
    });
    // A control in place of one element saves no room, so a stretch of one is drawn.
    return runs.map((run) => run.folded?.length === 1 ? { at: run.folded[0] } : run);
  };
  // Elements that took alike lie scattered, and the gaps between them would be drawn as well: fewer are picked then.
  let kept = PATH_HEAD + PATH_TAIL, runs = runsOf(new Set(byLength.slice(0, kept)));
  while (runs.length > PATH_ROWS && kept > 1) runs = runsOf(new Set(byLength.slice(0, --kept)));
  return runs;
}

/** What a fold's control says: how many, and that they took no time where they did not. */
export const foldedLabel = ({ folded, idle }) => idle ? `${folded.length} took no time` : `+${folded.length} More`;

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


