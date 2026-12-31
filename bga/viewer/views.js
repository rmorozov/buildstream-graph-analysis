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
import { el, quantity, tally } from "./format.js";
import { headRow, svg } from "./primitives.js";
// UX-334: `name`/`id` on every control, and a `<label>` that points at
// one. `controls.js` imports nothing, which is why this module may use
// it where it may not use `app.js` - see the note below.
// `UX-337`: the primitives the chapters share. Extracted because the
// chapters were *not* acyclic without them - see `primitives.js`.

// UX-699: `eqeqeq` disallows `== null`, so a null-or-undefined check is
// its own name rather than a loosened operator.
export const notNullish = (value) => value !== null && value !== undefined;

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
  const head = section.querySelector?.("h2, h3, h4");  // UX-1018
  (head ? headRow(head) : section).append(tag);
  return section;
}

// `UX-337`: this file was 2,531 lines. The element object moved to
// `element.js` and the decision panel to `part_first.js`, along the
// chapter seams this file already carried - see those headers for the
// derivation that says the three are acyclic.
// --------------------------------------------------------------- band
//
// `UX-170`'s disputed region is the case this drawing exists for: a
// candidate outside the noise band but inside the range the baseline
// runs actually spanned. In prose that took a paragraph and still read
// like a paradox. Drawn, the marker simply lands between the strip's
// edge and the dots' extent, and the question answers itself.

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

export const many = (n, noun, plural = `${noun}s`) =>
  `${n.toLocaleString("en-US")} ${n === 1 ? noun : plural}`;

/** `UX-4488`: a block's figures under its answer, one press away; paper and the browser's find open it. */
export const REST_ABOVE = 4;

export function foldRest(section, kids, label) {
  const fold = el("details", { class: "rest", "data-fold": "rest" }, el("summary", {}, label));
  section.insertBefore(fold, kids[0]);
  fold.append(...kids);
}

/** The row with the most of `key`, said by `say(row, its figure, whether another has as much)`; `null` with none measured. */
export function heaviest(rows, key, say) {
  const measured = (Array.isArray(rows) ? rows : []).filter((row) => typeof row?.[key] === "number");
  if (!measured.length) return null;
  const top = measured.reduce((a, b) => (b[key] > a[key] ? b : a));
  return say(top, quantity(top[key], "duration_us"), measured.some((row) => row !== top && row[key] === top[key]));
}

export const spread = (value, say) => (typeof value?.deciles?.p50 === "number" && typeof value.max === "number"
  ? say(tally(value.deciles.p50), tally(value.max)) : null);

export function largest(map, field) {
  let best = null;
  for (const [key, value] of Object.entries(map ?? {})) {
    const at = typeof value === "number" ? value : value?.[field];
    if (typeof at !== "number") continue;
    if (!best || at > best.value) best = { key, value: at, row: value };
  }
  return best;
}

// `UX-2440`: casd and fuse burn CPU outside every element's tree; unread is said as a bound, unmeasured as such.
export function sandboxDaemonsSentence(daemons, more = " more") {
  const who = "BuildStream's sandbox daemons (buildbox-fuse serves each sandbox's files, buildbox-casd the cache)";
  const spent = daemons?.cpu_us, unread = daemons?.unread_us;
  const left = typeof unread === "number" && unread > 0 ? quantity(unread, "duration_us") : null;
  if (typeof spent !== "number") {
    return ` ${who}: CPU not measured, ${daemons?.reason ?? "this report holds no reading of them"}`
      + (left ? `; up to ${left} of it went unread.` : ".");
  }
  const fuse = (typeof daemons.fuse_cpu_us === "number" ? "" : "; no buildbox-fuse CPU was read")
    + (daemons.read_faults > 0 ? "; some reads failed, so it may be more" : "");
  return ` ${who} spent ${quantity(spent, "duration_us")}${more}, in no element's figure${fuse}`
    + (typeof unread !== "number" ? "; what else they spent is not known."
      : left ? `, and up to ${left} more was not read.` : ".");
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
export function markerPoint(marker, cx, cy, r, attrs) {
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
