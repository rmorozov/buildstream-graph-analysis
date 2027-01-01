// UX-303 (styleguide §2): a value that *is* a shape renders as its
// shape first and its numbers second.
//
// Two drawings live here, and the file imports nothing so that either
// can be driven by a guard with no DOM but the shim and no formatter
// but a stub. Formatting is **injected**: the quantity table lives in
// `app.js`, and a drawing that reached for it would make this module
// depend on the page it is drawn on.
//
// What §2 asks of both, and what the code owes:
//
//   - **geometry from the scale, no axes, no grid.** §2 said "fixed
//     small geometry"; `UX-316` split that into §2a's two grades after
//     the field pass found one size doing two jobs. An *annotation* is
//     the word-sized picture §2 described - beside a table cell, a
//     legend away from being a chart §6 would rather have as a
//     sentence. An *exhibit* is the section's whole answer: container
//     width, the scale's taller box, tick labels, and its table twin.
//     Both come from `SCALE`; neither invents a number.
//   - **one sentence beside it, from published values only.** The
//     drawing says the shape; the sentence says what the shape means,
//     in numbers the payload actually carries.
//   - **fewer than three points is a sentence, not a drawing**
//     (`UX-226`'s rule, now global). Two points joined by a line make
//     a claim about a trend that two points cannot support.
//   - **`n` is always printed beside a distribution.** A strip without
//     its population is a picture of an opinion.
//
// And the boundary that decides what a *self-built* strip may say. A
// strip built from a table column's own `data-raw` values is a reading
// of published values, like sorting - allowed. But it **prints no
// derived number**: its labels are actual row values (the smallest and
// largest rows are rows), and the percentile ticks are geometry only.
// The moment a derived percentile deserves printing it enters the
// payload first, and `strip()` draws it from there.

/** Below this a series is a sentence. Mirrors `schemas.SERIES_MIN_POINTS`. */
export const SERIES_MIN_POINTS = 3;
// UX-1173: the first step's number - `parallelism.levels` publishes roots as level 0.
const SERIES_ORIGIN = { level: 0 };

// UX-316 (styleguide §2a): **two grades, and no third size.**
//
// One geometry used to serve both jobs, and the field pass measured
// what that costs: the blast-radius distribution, the element-duration
// distribution and the graph shape all drew at 20 viewBox units
// because that is what a sparkline beside a table cell wants, and all
// three are the answer their section exists to give. "Very small and I
// don't see anything there" is a size complaint about a drawing that
// was never sized for the job it was doing.
//
// The grade is an **argument**, never a guess from the data (§2a's last
// rule): the renderer knows whether the drawing is the section's
// answer or a mark beside something else, and the data cannot know it.
// Passing neither is an error rather than a default, so a new call site
// has to decide - which is the whole mechanism, because the defect was
// a call site that never chose.
export const GRADE_ANNOTATION = "annotation";
export const GRADE_EXHIBIT = "exhibit";

/**
 * The size scale, in viewBox units.
 *
 * The *rendered* size is CSS (`--draw-*` in `style.css`) - an exhibit
 * takes its container's width, which no constant here can express. What
 * lives here is the drawing's internal coordinate space, and it is a
 * scale rather than a set of per-drawing numbers: a guard holds every
 * drawing in the viewer to it, and the constant that hid in `views.js`
 * (`viewBox: "0 0 100 20"`, written out by hand) is what that guard
 * exists to catch.
 */
export const SCALE = Object.freeze({
  [GRADE_ANNOTATION]: Object.freeze({ width: 100, spark: 20, strip: 8 }),
  // Three times the height, and the room is spent on the same marks
  // drawn further apart rather than on new ones: §2a asks for a size a
  // reader can see, not for a chart with apparatus (§2 still forbids
  // grids and legends). Tick *labels* are the one addition, and they
  // are HTML beside the drawing rather than SVG text - the drawings
  // stretch with `preserveAspectRatio="none"`, which would stretch
  // their letters with them.
  //
  // `figure` is the third **kind**, not a third grade: a composed
  // drawing with lanes (the compare band's strip, extent and marker
  // stacked) is a different shape from a line over an order, the same
  // way a strip is. §2a's "no third size" governs the grades - a
  // drawing is annotation or exhibit and nothing else - and within a
  // grade every height still comes from here rather than from a `const
  // H` beside the drawing, which is the constant this replaces.
  [GRADE_EXHIBIT]: Object.freeze({ width: 100, spark: 60, strip: 26,
                                   figure: 74, lane: 20 }),
});

function scaleFor(grade) {
  const found = SCALE[grade];
  if (!found) {
    throw new Error(
      `bga: a drawing must declare its grade (styleguide §2a): `
      + `"${GRADE_ANNOTATION}" or "${GRADE_EXHIBIT}", got "${String(grade)}"`);
  }
  return found;
}

/** The annotation box, kept as named constants for the §2 geometry guards. */
export const SPARK_HEIGHT = SCALE[GRADE_ANNOTATION].spark;
export const STRIP_HEIGHT = SCALE[GRADE_ANNOTATION].strip;

const SVG_NS = "http://www.w3.org/2000/svg";

function make(doc, tag, attrs = {}, ...children) {
  const node = doc.createElementNS
    ? doc.createElementNS(SVG_NS, tag) : doc.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (value !== null && value !== undefined) node.setAttribute(name, value);
  }
  for (const child of children) if (child) node.append(child);
  return node;
}

function box(doc, tag, attrs = {}, ...children) {
  const node = doc.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (value === null || value === undefined) continue;
    if (name === "class") node.className = value;
    else node.setAttribute(name, value);
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.append(child);
  }
  return node;
}

const numeric = (v) => typeof v === "number" && Number.isFinite(v);

/** UX-1192 (§6e.9): a mark says its value on hover - native, no control. */
export function titled(node, text) {
  const tip = make(node.ownerDocument ?? document, "title");
  tip.textContent = text;
  node.append(tip);
  return node;
}

// `UX-1017` (styleguide §6e.9): an id counter, so two drawings' route
// targets on one page never collide - a run with several density
// strips gives each its own.
let ROUTE_SEQ = 0;

/**
 * A drawing's accessible name is its own sentence, and its route is the
 * node that carries every mark that sentence names - `aria-details`,
 * because "beside it" is a sighted-only direction. `routeNode` is the
 * table twin where one is drawn, and the sentence span itself where it
 * is not: either already carries every published mark with its label.
 */
export function nameDrawing(drawing, sentence, routeNode, name) {
  if (!drawing?.setAttribute) return drawing;
  // UX-1155: led by what it shows, where the caller knows; a range alone names nothing.
  if (sentence) drawing.setAttribute("aria-label", name ? `${name}: ${sentence}` : sentence);
  if (routeNode?.setAttribute) {
    if (!routeNode.getAttribute?.("id")) {
      routeNode.setAttribute("id", `drawing-route-${ROUTE_SEQ++}`);
    }
    const id = routeNode.getAttribute("id");
    drawing.setAttribute("aria-details", id);
    // UX-1162: a twin's toggle is named by its own text, then the drawing it turns.
    const toggle = routeNode.querySelector?.(".twin-toggle");
    if (toggle) {
      drawing.setAttribute("id", `${id}-of`);
      toggle.setAttribute("id", `${id}-as`);
      toggle.setAttribute("aria-labelledby", `${id}-as ${id}-of`);
    }
  }
  return drawing;
}

/**
 * Review #295 (`UX-1017`): an annotation grade draws no twin, and its
 * sentence names only the edges and the extremum - `drawings.js:412-427`
 * routed a five-point sparkline's `aria-details` there, so the other
 * points had no route at all. This is the route for that case: every
 * mark, in `aria-label` rather than a child text node, so
 * `test_the_page_has_a_volume_budget.py`'s `main.textContent` word
 * count (`UX-360`) never sees it - a table twin's cells would have.
 */
export function valueRoute(doc, values, { format = String, names = [], table = null,
                                         column = null } = {}) {
  const node = box(doc, "span", { "data-role": "drawing-values", role: "note" });
  // UX-1202: a value is a number or a [label, number] pair.
  const pairs = values.map((v) => (Array.isArray(v) ? v : [null, v]));
  const said = ([label, v]) => (label === null ? format(v) : `${label} ${format(v)}`);
  const spelled = pairs.map(said).join(", ") + ".";
  if (spelled.length <= VALUE_ROUTE_CHARS) {
    node.setAttribute("aria-label", spelled);
    return node;
  }
  const sorted = pairs.map(([, v], i) => [v, names[i] ?? pairs[i][0]])
    .filter(([v]) => numeric(v)).sort((a, b) => a[0] - b[0]);
  const rank = (p) => sorted[Math.max(0, Math.ceil((p / 100) * sorted.length) - 1)][0];
  const [high, who] = sorted.at(-1);
  const far = high > 10 * rank(90) && who ? ` Far outlier: ${who} ${format(high)}.` : "";
  let where = "";
  if (table?.setAttribute) {
    if (!table.getAttribute?.("id")) table.setAttribute("id", `drawing-table-${ROUTE_SEQ++}`);
    node.setAttribute("aria-details", table.getAttribute("id"));
    where = ` Every value: the ${column ?? "plotted"} column of the table.`;
  }
  node.setAttribute("aria-label", `${sorted.length.toLocaleString("en-US")} values: `
    + [["min", sorted[0][0]], ["p50", rank(50)], ["p90", rank(90)], ["p95", rank(95)],
       ["max", high]].map(([k, v]) => `${k} ${format(v)}`).join(", ") + `.${far}${where}`);
  return node;
}

//: UX-1202: past this many characters a route states its shape and names its table.
export const VALUE_ROUTE_CHARS = 600;

// UX-316: an exhibit's tick labels, and its table twin.
//
// Both are HTML rather than SVG, and both are exhibit-only. §2 forbids
// axes and grids on an annotation because a word-sized picture that
// needs a legend is a chart in the wrong place; an exhibit *is* the
// chart, so its extremes get read rather than hovered.

/**
 * A row of labels under an exhibit, each at the fraction its value sits
 * at. Percent positions, because the drawing above stretches to its
 * container and a viewBox unit is not a pixel.
 */
/**
 * `UX-350`: two marks at one position are one label.
 *
 * On an eleven-element population the 95th percentile **is** the
 * largest value, and the axis printed both at the same offset:
 *
 * ```text
 * 0 ms (min)      3.1 s (p50)                    19.1 s19.1 s (p95)
 *                                                      max
 * ```
 *
 * The sparkline had it too, and on the *smaller* fixture: `golden`'s
 * width series peaks at level 1, so `first` and `peak` shared an
 * offset and their labels overlapped by 42 px. A small `n` is the
 * first run a new reader has, so this is the case the page has to
 * handle rather than the exotic one - which is why the merge lives
 * here, over every exhibit axis, rather than in the strip that
 * happened to be measured first.
 *
 * Which marks landed together is the interesting part, so the merged
 * label names them: identical labels become `19.1 s (p95, max)`, and
 * different ones `level 1 (peak 2)`.
 */
function mergeTicks(ticks) {
  const out = [];
  for (const tick of ticks) {
    if (!tick) continue;
    const at = Number(tick.at.toFixed(2));
    const already = out.find((seen) => Number(seen.at.toFixed(2)) === at);
    if (!already) {
      out.push({ ...tick, names: [tick.name], labels: [tick.label] });
      continue;
    }
    already.names.push(tick.name);
    already.labels.push(tick.label);
  }
  return out.map((tick) => {
    if (tick.names.length === 1) return tick;
    const same = tick.labels.every((one) => one === tick.labels[0]);
    const rest = same
      ? tick.names.slice(1).join(", ")
      : tick.names.slice(1).map((name, i) => `${name} ${tick.labels[i + 1]}`)
                  .join(", ");
    return { ...tick, name: tick.names.join(" "),
             label: `${tick.labels[0]} (${same ? tick.names.join(", ") : rest})` };
  });
}

//: The two mark names a caller uses for the axis's own ends -
//: `sparkline`'s `first`/`last` and a strip's `min`/`max`. `style.css`
//: gives both pairs the same edge anchor.
const EDGE_MARKS = new Set(["first", "last", "min", "max"]);

//: Edge membership read off `mergeTicks`' own components, not the
//: compound `name` a merge produces - `"p95 max"` never matches
//: `EDGE_MARKS.has()` on the string it becomes (`UX-758`).
const isEdgeMark = (tick) => tick.names.some((name) => EDGE_MARKS.has(name));

export function exhibitAxis(doc, ticks) {
  const row = box(doc, "div", { class: "draw-axis", "data-role": "draw-axis" });
  const merged = mergeTicks(ticks).filter(Boolean);
  // `UX-674`: exactly one tick between the two edges lays out in
  // normal flow (`margin-left`, a CSS row's own siblings never
  // overlap) instead of by absolute percentage (`left`, which knows
  // nothing about a neighbour's width). Two or more middle ticks -
  // `decomposition`'s case - keep the original layout;
  // `AXIS_TICK_MIN_SHARE` is what protects that one from the same
  // defect, by dropping a tick rather than moving it.
  const middle = merged.filter((tick) => !isEdgeMark(tick));
  const flow = middle.length === 1
    && merged.some((tick) => tick.names.includes("first") || tick.names.includes("min"))
    && merged.some((tick) => tick.names.includes("last") || tick.names.includes("max"));
  if (flow) row.setAttribute("data-layout", "flow");
  for (const tick of merged) {
    const at = tick.at.toFixed(2);
    const label = box(doc, "span", {
      class: "draw-tick", "data-mark": tick.name, "data-at": at,
    }, tick.label);
    if (tick.lead) label.setAttribute("data-tone", "lead");
    // `left`/`margin-left` are positions, not a colour or a size
    // (§4.5's tokens govern those); a per-mark percentage cannot be a
    // class.
    //
    // UX-334: through the CSSOM, never `style: ...`, which `box` would
    // set as an *attribute*. The server sends `default-src 'self'` with
    // no `style-src`, so a style attribute is inline style and Chrome
    // **refuses to apply it** - measured at 11 `style-src-attr`
    // violations per macro-page boot, with every tick computing
    // `left: 0px` and piling at the exhibit's left edge on served
    // pages. The export has no CSP, so it looked right there and the
    // served page was the broken one. `UX-263` learned this in
    // `views.js:566` and this module reintroduced it; a property
    // assignment is not inline style and is not subject to the policy.
    if (label.style) {
      if (flow && !isEdgeMark(tick)) label.style.marginLeft = `${at}%`;
      else if (!flow) label.style.left = `${at}%`;
      // `UX-1153`: read by `.decomposition .draw-tick`, which shifts a label by its position.
      label.style.setProperty?.("--at", at);
    }
    row.append(label);
  }
  return row;
}

/**
 * The table twin §2a requires of every exhibit.
 *
 * "The drawing never hoards data a reader wants as rows" - so the twin
 * renders **the same published values the drawing was handed**, and
 * nothing else. It is built here rather than through `app.js`'s table
 * machinery for the reason this module states at the top: a drawing
 * that reached for the page it is drawn on could not be driven by a
 * guard with no page. Sorting and filtering are absent on purpose - a
 * twin is four to twelve rows, and §3's machinery is for the tables
 * that need it.
 */
export function exhibitTwin(doc, headers, rows) {
  const wrap = box(doc, "div", { class: "draw-twin" });
  const table = box(doc, "table", { class: "twin-table",
                                    "data-role": "drawing-twin" });
  const head = box(doc, "tr");
  for (const name of headers) head.append(box(doc, "th", {}, name));
  table.append(box(doc, "thead", {}, head));
  const body = box(doc, "tbody");
  for (const cells of rows) {
    const tr = box(doc, "tr");
    for (const cell of cells) tr.append(box(doc, "td", {}, String(cell)));
    body.append(tr);
  }
  table.append(body);
  // `UX-1179`: findable.
  table.hidden = "until-found";
  const button = box(doc, "button", {
    type: "button", class: "twin-toggle", "data-drawing-twin": "closed",
    "aria-expanded": "false",
    // `UX-279`'s rule: a control says what it does before it is
    // pressed, and it says it in a title a reader can reach.
    title: "Show the values this drawing was made from, as a table",
  }, "As table");
  button.addEventListener("click", () => {
    const open = button.getAttribute("data-drawing-twin") === "open";
    button.setAttribute("data-drawing-twin", open ? "closed" : "open");
    button.setAttribute("aria-expanded", open ? "false" : "true");
    button.textContent = open ? "As table" : "As drawing";
    table.hidden = open && "until-found";
  });
  table.addEventListener?.("beforematch", () => button.click());
  wrap.append(button);
  wrap.append(table);
  return wrap;
}

/**
 * An ordered numeric series as a sparkline plus its one sentence.
 *
 * `unit` is what one step along the order *is*, and it comes from the
 * schema's `bga:series` value - the sentence has to name it and a
 * viewer must not invent one.
 */
export function sparkline(values, {
  unit = "step", format = String, doc = document, label = null,
  grade = undefined, marks = [],
} = {}) {
  const origin = SERIES_ORIGIN[unit] ?? 1;
  const size = scaleFor(grade);
  const points = (values ?? []).filter(numeric);
  const wrap = box(doc, "div", {
    class: grade === GRADE_EXHIBIT ? "series exhibit" : "series",
    "data-role": "series", "data-grade": grade,
    "data-points": String(points.length),
    "data-unit": unit,
  });
  if (label) {
    wrap.append(box(doc, "span", { class: "series-label" }, label));
  }
  if (!points.length) {
    wrap.setAttribute("data-drawn", "false");
    wrap.append(box(doc, "span", { class: "series-sentence muted",
                                   "data-role": "series-sentence" },
                    `No ${unit} values recorded.`));
    return wrap;
  }
  if (points.length < SERIES_MIN_POINTS) {
    // The `UX-226` rule, global: state it, do not draw it.
    wrap.setAttribute("data-drawn", "false");
    wrap.append(box(doc, "span", { class: "series-sentence",
                                   "data-role": "series-sentence" },
                    points.length === 1
                      ? `${format(points[0])} at one ${unit}.`
                      : `${format(points[0])} → `
                        + `${format(points[points.length - 1])}`
                        + `, over ${points.length} ${unit}s — too few to`
                        + ` draw a trend.`));
    return wrap;
  }

  wrap.setAttribute("data-drawn", "true");
  const high = Math.max(...points);
  const low = Math.min(...points);
  const span = high - low;
  const x = (i) => (i / (points.length - 1)) * size.width;
  // Flat series sit on the middle line rather than on the floor: a
  // series of identical values is not "all at zero".
  //
  // The inset is a tenth of the height at either grade rather than the
  // two units it was written as, so an exhibit's line is not pinned to
  // its edges - the same drawing, scaled, which is what §2a's "one
  // scale" means.
  const inset = size.spark / 10;
  const y = (v) => span === 0
    ? size.spark / 2
    : (size.spark - inset) - ((v - low) / span) * (size.spark - inset * 2);

  const line = make(doc, "svg", {
    viewBox: `0 0 ${size.width} ${size.spark}`,
    class: "sparkline", preserveAspectRatio: "none",
    role: "img", "data-role": "sparkline",
    // The published values, so a guard asserts the geometry against
    // what was drawn rather than against a second computation of it
    // (`UX-213`'s lesson, applied at birth).
    "data-values": points.join(","),
  });
  line.append(make(doc, "polyline", {
    class: "spark-line", fill: "none",
    points: points.map((v, i) => `${x(i).toFixed(2)},${y(v).toFixed(2)}`)
                  .join(" "),
  }));
  // The endpoints and the extremum, which are the three the reader
  // hovers. Nothing else is marked: a dot per point turns a sparkline
  // into a scatter plot.
  const peak = points.indexOf(high);
  const says = (at) => `${unit} ${at + origin} ${format(points[at])}`;
  // UX-1192: every point, not the three it dots, says its value on hover.
  // Clamped to the viewBox: the end points' half-steps would overhang the sheet.
  const step = size.width / (points.length - 1);
  const edge = (at) => Math.min(Math.max(x(at) + step / 2, 0), size.width);
  points.forEach((v, at) => line.append(titled(make(doc, "rect", {
    x: edge(at - 1).toFixed(2), y: "0", width: (edge(at) - edge(at - 1)).toFixed(2),
    height: String(size.spark), fill: "transparent",
  }), says(at))));
  // A point the sentence beside the drawing names (a knee, this run's count) is dotted too.
  const named = marks.filter((m) => Number.isInteger(m.at) && m.at >= 0 && m.at < points.length);
  for (const [at, role] of [[0, "first"], [points.length - 1, "last"],
                            [peak, "peak"], ...named.map((m) => [m.at, m.role])]) {
    // `UX-4480`: an exhibit stretches to its column, and a circle with it; a round cap on no length stays round.
    const [cx, cy] = [x(at).toFixed(2), y(points[at]).toFixed(2)];
    line.append(titled(make(doc, grade === GRADE_EXHIBIT ? "path" : "circle", {
      ...(grade === GRADE_EXHIBIT ? { d: `M${cx},${cy}h0` } : { cx, cy, r: "1.60" }),
      class: "spark-point", "data-mark": role,
      "data-value": String(points[at]), "data-at": String(at),
    }), says(at)));
  }
  wrap.append(line);
  if (grade === GRADE_EXHIBIT) {
    wrap.append(exhibitAxis(doc, [
      { name: "first", at: 0, label: `${unit} ${origin}` },
      { name: "peak", at: (peak / (points.length - 1)) * 100,
        label: format(high) },
      { name: "last", at: 100, label: `${unit} ${points.length - 1 + origin}` },
    ]));
  }
  const sentenceText = `${points.length} ${unit}s, ${format(points[0])} → `
    + `${format(points[points.length - 1])}`
    + `, peak ${format(high)} at ${unit} ${peak + origin}.`;
  const sentence = box(doc, "span", { class: "series-sentence",
                                      "data-role": "series-sentence" },
                       sentenceText);
  wrap.append(sentence);
  // `UX-1017`: aria-details on the values a sparkline sits beside - the
  // twin where §2a draws one (exhibit grade), every point otherwise
  // (review #295: the sentence alone names only first/last/peak, and a
  // five-point series has two the sentence never reaches).
  let twin = null;
  let route = sentence;
  if (grade === GRADE_EXHIBIT) {
    twin = exhibitTwin(doc, [unit.charAt(0).toUpperCase() + unit.slice(1), "Value"],
                       points.map((v, i) => [i + origin, format(v)]));
    wrap.append(twin);
    route = twin;
  } else {
    route = valueRoute(doc, points.map((v, i) => [`${unit} ${i + origin}`, v]), { format });
    wrap.append(route);
  }
  nameDrawing(line, sentenceText, route);
  return wrap;
}

/**
 * `UX-4482` (§2d): lanes, the fifth instrument - published series on one time axis.
 *
 * A lane is `{label, note, values, top, failed}`, a level per step, or `{label, note, marks}`, where a mark
 * is `{at, wide, name, short, text}` in shares of the axis, `short` where the mark has a name to draw. `ticks` are its evenly spaced labels, `twin` is `[headers, rows]`.
 */
export function lanes(rows, { ticks, sentence, twin, doc = document } = {}) {
  const wrap = box(doc, "div", { class: "lanes", "data-role": "lanes", "data-grade": GRADE_EXHIBIT });
  const plot = box(doc, "div", { class: "lanes-plot", role: "img" });
  const size = SCALE[GRADE_EXHIBIT];
  for (const row of rows) {
    plot.append(box(doc, "div", { class: "lane-label" }, row.label,
                    box(doc, "span", { class: "muted" }, row.note)));
    if (row.marks) {
      const strip = box(doc, "div", { class: "lane lane-marks" });
      for (const mark of row.marks) {
        const node = box(doc, "span", { class: "lane-mark", title: `${mark.name}, ${mark.text}`,
                                        "data-at": String(mark.at), "data-wide": String(mark.wide) },
                         // Under a sixteenth of the lane neither line fits at any width the page has.
                         ...(mark.wide < 1 / 16 ? [] : [mark.short, mark.text].filter(Boolean).map((line) => box(doc, "span", {}, line))));
        if (node.style) {
          node.style.left = `${mark.at * 100}%`;
          node.style.width = `${mark.wide * 100}%`;
        }
        strip.append(node);
      }
      plot.append(strip);
      continue;
    }
    const top = row.top || Math.max(...row.values.filter(numeric)) || 1;
    const step = size.width / row.values.length;
    const y = (v) => (size.lane - Math.min(1, v / top) * size.lane).toFixed(2);
    const line = make(doc, "svg", { class: "lane", viewBox: `0 0 ${size.width} ${size.lane}`,
      preserveAspectRatio: "none", "aria-hidden": "true", "data-values": row.values.join(",") });
    // One outline per measured stretch: a step nobody measured is a hole, not a zero.
    const level = row.values.map((v, i, all) => (!numeric(v) ? ""
      : (numeric(all[i - 1]) ? "" : `M${(i * step).toFixed(2)},${size.lane}`) + `V${y(v)}H${((i + 1) * step).toFixed(2)}`
        + (numeric(all[i + 1]) ? "" : `V${size.lane}Z`))).join("");
    line.append(titled(make(doc, "path", { class: "lane-level", d: level }), `${row.label}: ${row.note}`));
    // Where the build failed, at the end of what ran.
    if (row.failed) line.append(make(doc, "rect", { class: "lane-end", x: size.width * .99, y: 0, width: size.width / 100, height: size.lane }));
    plot.append(line);
  }
  plot.append(box(doc, "div", { class: "lane-axis muted" }, ...ticks.map((tick) => box(doc, "span", {}, tick))));
  wrap.append(plot);
  const table = exhibitTwin(doc, ...twin);
  wrap.append(table);
  nameDrawing(plot, sentence, table);
  return wrap;
}

/**
 * Which keys a published distribution keeps its marks in.
 *
 * Two shapes publish one in this repository - `store-aggregate/v1`'s
 * `{samples, min, median, p95, max}` and `analyze/v2`'s
 * `{n, min, max, deciles: {p50…}, p95}` - and the `bga:distribution`
 * hint names where *this* one counts, which is the only thing the two
 * disagree on that a reader would notice.
 */
export function marksOf(distribution, countKey = "n") {
  if (!distribution || typeof distribution !== "object") return null;
  const deciles = distribution.deciles ?? {};
  const median = numeric(distribution.median) ? distribution.median
    : numeric(deciles.p50) ? deciles.p50 : null;
  const marks = {
    n: numeric(distribution[countKey]) ? distribution[countKey] : null,
    min: numeric(distribution.min) ? distribution.min : null,
    p50: median,
    p95: numeric(distribution.p95) ? distribution.p95 : null,
    max: numeric(distribution.max) ? distribution.max : null,
    // §2f, UX-863: every decile ticks on the strip too now; mean and n
    // are not positions on this axis and reach the twin only.
    deciles: Object.fromEntries(
      Object.entries(deciles).filter(([, v]) => numeric(v))),
    p99: numeric(distribution.p99) ? distribution.p99 : null,
    mean: numeric(distribution.mean) ? distribution.mean : null,
  };
  if (marks.min === null || marks.max === null) return null;
  return marks;
}

/** UX-863: the nine decile steps, once, so the twin and the strip read
 *  the same list rather than two independently-typed copies of it. */
export const STRIP_DECILES = [10, 20, 30, 40, 50, 60, 70, 80, 90];

/** UX-863: p95 and p99 sit beyond where the deciles reach - the tail,
 *  not the shape - so they draw with the second, lighter stroke class. */
const STRIP_OUTER = new Set(["p95", "p99"]);

/** UX-863: of every mark the strip ticks, only these get a text label -
 *  the rest would collide at the strip's width (styleguide §2a's
 *  bound, applied to a fifth label rather than a sixth column). */
const STRIP_LABELED = new Set(["p10", "p50", "p90", "p99"]);

/** A decile's value, `deciles.pNN` first and `marks.p50` as the only
 *  fallback - `marksOf` puts the payload's `median` there when a shape
 *  publishes one but no `deciles.p50`. `null` when the shape has
 *  neither, which is how a guard tells "missing" from "zero". */
function decileValue(marks, step) {
  const value = marks.deciles?.[`p${step}`];
  if (numeric(value)) return value;
  return step === 50 && marks.p50 !== null ? marks.p50 : null;
}

/** §2f: one twin row per published mark - min, the deciles, p95, p99,
 *  max, mean, n - in the population's order, whatever the strip drew. */
export function twinRows(marks, format) {
  const decile = (step) => {
    const value = decileValue(marks, step);
    return value === null ? []
      : [[step === 50 ? "median" : `p${step}`, format(value)]];
  };
  return [
    ["min", format(marks.min)],
    ...STRIP_DECILES.flatMap(decile),
    ...(marks.p95 === null ? [] : [["p95", format(marks.p95)]]),
    ...(marks.p99 === null ? [] : [["p99", format(marks.p99)]]),
    ["max", format(marks.max)],
    ...(marks.mean === null ? [] : [["mean", format(marks.mean)]]),
    ...(marks.n === null ? [] : [["n", marks.n.toLocaleString("en-US")]]),
  ];
}

/** UX-1192: a max past 10x p90 is an outlier - the rest scale to the
 *  break at 90%, and whatever lies past the break sits at the edge. */
function stripScale(marks) {
  const p90 = decileValue(marks, 90) ?? marks.p90;
  const past = p90 > 0 && marks.max > 10 * p90;
  const top = past ? Math.max(...[marks.top, p90, marks.p95, marks.p99]
    .filter((v) => numeric(v) && v <= 10 * p90)) : marks.max;
  const span = top - marks.min;
  return { cut: past ? top : undefined,
           at: (v) => v > top ? 100 : span === 0 ? 50 : ((v - marks.min) / span) * (past ? 90 : 100) };
}

function stripSvg(doc, marks, { printed, size, format }) {
  const { at, cut } = stripScale(marks);
  const strip = make(doc, "svg", {
    viewBox: `0 0 ${size.width} ${size.strip}`, class: "density-strip",
    preserveAspectRatio: "none", role: "img", "data-role": "density-strip",
    "data-min": String(marks.min), "data-max": String(marks.max),
    "data-p50": marks.p50 === null ? "" : String(marks.p50),
    "data-p95": marks.p95 === null ? "" : String(marks.p95),
    // Whether the numbers beside it were published or read off the
    // rows. A self-built strip prints no derived number, and this is
    // what lets a guard tell the two apart on the page.
    "data-printed": printed,
    "data-cut": cut,
  });
  // The range bar is an eighth of the strip's height at either grade,
  // centred - the same drawing, scaled (§2a).
  const bar = size.strip / 4;
  strip.append(make(doc, "rect", {
    class: "density-range", x: "0", y: String(size.strip / 2 - bar / 2),
    width: cut ? "90" : "100", height: String(bar),
  }));
  // UX-863: every mark the twin lists as a percentile - the nine
  // deciles, p95, p99 - not the two this used to hardcode, so a reader
  // who opens the twin sees no mark the strip did not already tick.
  const percentiles = [
    ...STRIP_DECILES.map((step) => [
      step === 50 ? "p50" : `p${step}`, decileValue(marks, step)]),
    ["p95", marks.p95], ["p99", marks.p99],
  ];
  for (const [name, value] of percentiles) {
    // `numeric`, not `!== null`: a self-built strip's `marks` (no
    // `deciles`, no `p99`) reads those keys as `undefined`, which a
    // strict null check let through as a tick at `NaN`.
    if (!numeric(value)) continue;
    strip.append(titled(make(doc, "line", {
      class: `density-tick density-${name}`
        + (STRIP_OUTER.has(name) ? " density-tick-outer" : ""),
      x1: at(value).toFixed(2), x2: at(value).toFixed(2),
      y1: "0", y2: String(size.strip),
      "data-mark": name, "data-value": String(value),
    }), `${name === "p50" ? "median" : name} ${format(value)}`));
  }
  for (const [name, value] of [["min", marks.min], ["max", marks.max]]) {
    const edge = name === "max" && cut;
    strip.append(titled(make(doc, "line", {
      class: "density-end", x1: at(value).toFixed(2), x2: at(value).toFixed(2),
      y1: String(size.strip / 8), y2: String(size.strip - size.strip / 8),
      "data-mark": name, "data-value": String(value),
      "data-outlier": edge ? marks.far ?? "" : undefined,
    }), `${edge && marks.far || name} ${format(value)}`));
  }
  return strip;
}

/**
 * A **published** distribution as a density strip: min → p50 → p95 →
 * max, with `n` printed beside it.
 *
 * Every number this prints came out of the payload, so it prints them
 * all.
 */
export function strip(distribution, {
  countKey = "n", format = String, doc = document, label = null,
  grade = undefined, name,
} = {}) {
  const size = scaleFor(grade);
  const marks = marksOf(distribution, countKey);
  const wrap = box(doc, "div", {
    class: grade === GRADE_EXHIBIT ? "density exhibit" : "density",
    "data-role": "density", "data-grade": grade });
  if (label) wrap.append(box(doc, "span", { class: "density-label" }, label));
  if (!marks) {
    wrap.setAttribute("data-drawn", "false");
    wrap.append(box(doc, "span", { class: "density-sentence muted",
                                   "data-role": "density-sentence" },
                    "No distribution published for this population."));
    return wrap;
  }
  // `UX-350`: the `UX-226` rule reaches the published strip too. It
  // was global for a *series* and enforced in `sparkline` and in
  // `columnStrip`, and a payload's own distribution walked past it -
  // so a two-element build drew a range bar and two ticks over a
  // population that cannot have a shape. The sentence still prints
  // every number the payload published; only the drawing goes.
  if (marks.n !== null && marks.n < SERIES_MIN_POINTS) {
    wrap.setAttribute("data-drawn", "false");
    wrap.append(box(doc, "span", { class: "density-sentence",
                                   "data-role": "density-sentence" },
                    `${format(marks.min)} → ${format(marks.max)}`
                    + ` over ${marks.n} value${marks.n === 1 ? "" : "s"}`
                    + " — too few to have a shape."));
    return wrap;
  }
  wrap.setAttribute("data-drawn", "true");
  wrap.setAttribute("data-n", marks.n === null ? "" : String(marks.n));
  const drawn = stripSvg(doc, marks, { printed: "published", size, format });
  wrap.append(drawn);
  // UX-863: which names `stripTicks` kept a label for - derived, not
  // restated, so the sentence can never name a mark the axis dropped
  // to avoid a collision (`STRIP_LABEL_GAP_PCT_PER_CHAR`, above).
  const axisTicks = stripTicks(marks, format);
  const labelled = new Set(axisTicks.flatMap((tick) => tick.name.split(" ")));
  const parts = [`${format(marks.min)} → ${format(marks.max)}`];
  if (labelled.has("p10")) parts.push(`p10 ${format(decileValue(marks, 10))}`);
  if (labelled.has("p50")) parts.push(`median ${format(marks.p50)}`);
  if (labelled.has("p90")) parts.push(`p90 ${format(decileValue(marks, 90))}`);
  if (labelled.has("p99")) parts.push(`p99 ${format(marks.p99)}`);
  if (grade === GRADE_EXHIBIT) wrap.append(exhibitAxis(doc, axisTicks));
  const sentenceText = `${parts.join(", ")}`
    + (marks.n === null ? "." : ` — n=${marks.n.toLocaleString("en-US")}.`);
  const sentence = box(doc, "span", { class: "density-sentence",
                                      "data-role": "density-sentence" },
                       sentenceText);
  wrap.append(sentence);
  // `UX-1017` (styleguide §6e.9, Rule 9): the strip's name is this
  // sentence, and its route is the table twin beside it where one is
  // drawn (review #295: every mark the twin lists, not the labelled
  // subset the sentence keeps to avoid axis collisions - `stripTicks`
  // drops labels `strip()` still ticks).
  const rows = twinRows(marks, format);
  let twin = null;
  let route = sentence;
  if (grade === GRADE_EXHIBIT) {
    twin = exhibitTwin(doc, ["Mark", "Value"], rows);
    wrap.append(twin);
    route = twin;
  } else {
    route = valueRoute(doc, rows);
    wrap.append(route);
  }
  nameDrawing(drawn, sentenceText, route, name);
  return wrap;
}

//: UX-863: combined character count as a width estimate, in axis
//: percentage points per character - there is no layout to measure a
//: real one at generation time (`UX-257`'s own reason the geometry
//: guards need a real browser at all). Tuned against both committed
//: fixtures' known cases: 1.5 keeps `fan_in_distribution`'s min/p10
//: (short labels, a real 10-point gap) and separates its p90 from a
//: merged p99/max (wide label, the same 10-point gap), and keeps
//: `element_duration_distribution`'s p50/p90 (20 points) while
//: dropping p50 against the wide min/p10 merge (16 points) - a plain
//: percentage bound cannot pass both without seeing the text.
const STRIP_LABEL_GAP_PCT_PER_CHAR = .8;

/** UX-863: where the strip's labelled marks sit, as percentages - the
 *  `STRIP_LABELED` set (min, p10, p50, p90, p99, max), minus whichever
 *  of those collide once `mergeTicks` combines exact duplicates (a
 *  reader who cannot read two labels is better served by one); the
 *  rest of `stripSvg`'s ticks draw with no label regardless. */
function stripTicks(marks, format) {
  const { at } = stripScale(marks);
  const build = (name, value) => value === null ? null
    : { name, at: at(value), label: format(value) };
  const raw = [
    build("min", marks.min),
    ...STRIP_DECILES.map((step) => build(
      step === 50 ? "p50" : `p${step}`, decileValue(marks, step)))
      .filter((tick) => tick && STRIP_LABELED.has(tick.name)),
    build("p99", marks.p99),
    build("max", marks.max),
  ].filter(Boolean);
  const merged = mergeTicks(raw).filter(Boolean);
  // `UX-4492`: a label is drawn with its mark's name, ` (p10)`, which the stylesheet adds.
  const wide = (tick) => tick.label.length + (tick.names.length === 1 ? tick.name.length + 3 : 0);
  const fits = (a, b) => (b.at - a.at) >= (wide(a) + wide(b)) * STRIP_LABEL_GAP_PCT_PER_CHAR;
  const kept = [merged[0]];                      // min (or its merge) stays
  for (let i = 1; i < merged.length - 1; i++) {   // interior candidates
    if (fits(kept[kept.length - 1], merged[i])) kept.push(merged[i]);
  }
  if (merged.length > 1) {
    const edge = merged[merged.length - 1];       // max (or its merge) stays
    if (kept.length > 1 && !fits(kept[kept.length - 1], edge)) kept.pop();
    kept.push(edge);
  }
  const keptNames = new Set();
  for (const tick of kept) for (const one of tick.names) keptNames.add(one);
  return raw.filter((tick) => keptNames.has(tick.name));
}

/**
 * A strip built from a table column's own `data-raw` values.
 *
 * §2's boundary, and the whole reason this is a second function rather
 * than a flag: **it prints no derived number.** The smallest and
 * largest values are *rows*, so they may be named; `n` is a count of
 * rows, so it may be named; the p50 and p95 ticks are positions and
 * nothing else. A percentile worth printing enters the payload first
 * and comes back through `strip()`.
 */
/**
 * `UX-361` (styleguide §2d): a published total, split into its
 * published parts.
 *
 * The third shape, and the argument for a third shape at all: a strip
 * shows a **distribution** and a sparkline shows an **ordered series**,
 * and neither can show a total decomposed. `floors` is the tool's
 * central claim - how much of this build is irreducible and how much
 * is yours to take - and it rendered as eleven labelled durations in a
 * definition list, on both fixtures, with the subtraction left to the
 * reader.
 *
 * **Every segment is a published field and so is the total.** The page
 * does not compute a remainder, does not scale to a maximum it chose,
 * and does not decide what the parts are - `parts` arrive named and
 * measured, and Direction 7's rule is why: a viewer that worked out
 * what was left over would be a second analyzer.
 *
 * A `mark` is an optional published bound drawn as a rule across the
 * bar - `t_infinity_observed` over a wall clock, which is the shape of
 * "this much of it could not have been shorter".
 */
/**
 * `UX-396`: the smallest share of a total that gets its own axis tick.
 *
 * Below it two labels land closer together than either is wide, and
 * an axis of overlapping text says less than no axis at all. The part
 * is still in the sentence and in the twin table.
 */
export const AXIS_TICK_MIN_SHARE = 0.02;

const capital = (text) => String(text).replace(/^./, (c) => c.toUpperCase());

export function decomposition(parts, {
  total = null, format = String, doc = document, label = null,
  grade = undefined, mark = null,
} = {}) {
  const size = scaleFor(grade);
  const wrap = box(doc, "div", {
    class: grade === GRADE_EXHIBIT ? "decomposition exhibit" : "decomposition",
    "data-role": "decomposition", "data-grade": grade });
  if (label) wrap.append(box(doc, "span", { class: "density-label" }, label));

  const named = (parts ?? []).filter(
    (part) => part && Number.isFinite(Number(part.value)));
  const whole = Number(total);
  if (!named.length || !Number.isFinite(whole) || whole <= 0) {
    // `UX-226`'s floor, in this shape's own terms: with no total there
    // is nothing to be a share *of*, and a bar scaled to its own parts
    // would be a picture of an opinion.
    wrap.setAttribute("data-drawn", "false");
    wrap.append(box(doc, "span", { class: "density-sentence muted",
                                   "data-role": "density-sentence" },
                    "No total published for this split, so there is "
                    + "nothing to draw the parts against."));
    return wrap;
  }
  wrap.setAttribute("data-drawn", "true");
  wrap.setAttribute("data-total", String(whole));

  const drawing = make(doc, "svg", {
    viewBox: `0 0 ${size.width} ${size.strip}`,
    preserveAspectRatio: "none", class: "draw decomposition-bar",
    role: "img",
  });
  let at = 0;
  for (const part of named) {
    const width = (Number(part.value) / whole) * size.width;
    drawing.append(titled(make(doc, "rect", {
      x: at.toFixed(3), y: "0", width: Math.max(width, 0).toFixed(3),
      height: String(size.strip), class: `decomposition-part part-${part.key}`,
      "data-part": part.key, "data-raw": String(part.value),
    }), `${part.label} ${format(part.value)}`));
    at += width;
  }
  if (mark && Number.isFinite(Number(mark.value))) {
    const x = (Number(mark.value) / whole) * size.width;
    drawing.append(titled(make(doc, "line", {
      x1: x.toFixed(3), x2: x.toFixed(3), y1: "0", y2: String(size.strip),
      class: "decomposition-mark", "data-mark": mark.key,
      "data-raw": String(mark.value),
    }), `${mark.label} ${format(mark.value)}`));
  }
  wrap.append(drawing);

  // `UX-396`: a tick for every part **the axis has room for**, not for
  // every part. `attribution` publishes eight buckets and on a clean
  // run six of them are `0 ms`, so eight labels stacked at three
  // positions; the two that were left after dropping the zeroes sat
  // 71 px apart carrying 150 px of text each, and
  // `test_the_shape_channel_is_built.py` counted both collisions.
  //
  // The bound is a *share of the total*, because that is what decides
  // how far apart two ticks land. Measured on `macro_micro`: the parts
  // are 93.6%, 5.9% and 0.5%, and 2% is the line that keeps the two a
  // reader can read and drops the one that has nowhere to go.
  //
  // Nothing is lost - a dropped part keeps its place in the sentence
  // below and in the twin table, which is where §2a says the rows a
  // reader wants live - and `at` is still summed over *all* the parts
  // before it, so a tick sits where its part actually starts.
  const ticks = named.map((part, index) => ({
    name: part.key, label: `${part.label} ${format(part.value)}`, lead: index === 0,
    share: Number(part.value) / whole,
    at: (named.slice(0, index).reduce(
      (sum, before) => sum + Number(before.value), 0) / whole) * 100,
  })).filter((tick) => tick.share >= AXIS_TICK_MIN_SHARE);
  wrap.append(exhibitAxis(doc, ticks));
  // `UX-1163`: beside its twin, the sentence says what no tick does.
  const twinned = grade === GRADE_EXHIBIT;
  const rest = named.filter((part) => !twinned || !ticks.some((tick) => tick.name === part.key));
  const sentenceText = `${format(whole)} in total${rest.length ? ": " : ""}`
    + rest.map((part) => `${format(part.value)} ${part.label}`).join(", ")
    + (mark ? `. ${capital(mark.label)} ${format(mark.value)}.` : ".");
  const sentence = box(doc, "span", { class: "density-sentence",
                                      "data-role": "density-sentence" },
                       sentenceText);
  wrap.append(sentence);
  // §2a: the exhibit never hoards data a reader wants as rows.
  let twin = null;
  if (twinned) {
    const rows = named.map((part) => [part.label, format(part.value)]);
    if (mark && Number.isFinite(Number(mark.value))) {
      rows.push([mark.label, format(mark.value)]);
    }
    twin = exhibitTwin(doc, ["Part", "Value"], rows);
    wrap.append(twin);
  }
  // `UX-1017`: name and route, from the same sentence and the same twin.
  nameDrawing(drawing, sentenceText, twin ?? sentence);
  return wrap;
}

/**
 * `UX-361` (styleguide §2d): published values on one axis, against a
 * published threshold.
 *
 * The fourth shape, and the same argument: `confidence` publishes a
 * headline score and five component scores, all in 0..1, and rendered
 * as 28 numbers over 561 px on both fixtures. What a reader wants is
 * whether they agree and where the weak one is - a comparison neither
 * a strip nor a sparkline can make, because these are not a sample of
 * one population and not an order.
 *
 * `marks` are published `(key, label, value)` and `threshold` is a
 * published value or `null`. The axis is `low`..`high`, published or
 * defaulted to 0..1 for a share - the page picks no bounds of its own
 * from the data, so a mark cannot move because another one did.
 */
export function interval(marks, {
  low = 0, high = 1, threshold = null, thresholdLabel = "line",
  format = String, doc = document, label = null, grade = undefined,
} = {}) {
  const size = scaleFor(grade);
  const wrap = box(doc, "div", {
    class: grade === GRADE_EXHIBIT ? "interval exhibit" : "interval",
    "data-role": "interval", "data-grade": grade });
  if (label) wrap.append(box(doc, "span", { class: "density-label" }, label));

  const named = (marks ?? []).filter(
    (one) => one && Number.isFinite(Number(one.value)));
  const span = Number(high) - Number(low);
  // `UX-1153`: marks that all read alike are one value, whatever their count.
  const alike = new Set(named.map((one) => format(one.value))).size;
  if (named.length < 2 || alike < 2 || !Number.isFinite(span) || span <= 0) {
    // One value on an axis is a value, not a comparison. `UX-226`'s
    // floor again: below two marks the sentence says what the numbers
    // are and the drawing goes.
    wrap.setAttribute("data-drawn", "false");
    wrap.append(box(doc, "span", { class: "density-sentence muted",
                                   "data-role": "density-sentence" },
                    named.length
                      ? named.map((one) => `${one.label} ${format(one.value)}`)
                        .join(", ") + (named.length > 1
                          ? " — all one value, so there is nothing to compare."
                          : " — one value is not a comparison.")
                      : "No comparable values published here."));
    return wrap;
  }
  wrap.setAttribute("data-drawn", "true");
  wrap.setAttribute("data-n", String(named.length));

  const radius = Math.max(size.strip / 6, 1);
  // `UX-1153`: the axis is inset by a mark's radius, so a mark at either end stays whole.
  const pad = radius;
  const place = (value) => pad
    + ((Number(value) - Number(low)) / span) * (size.width - 2 * pad);
  const drawing = make(doc, "svg", {
    viewBox: `0 0 ${size.width} ${size.strip}`,
    preserveAspectRatio: "none", class: "draw interval-axis",
    role: "img",
  });
  drawing.append(make(doc, "line", {
    x1: String(pad), x2: String(size.width - pad),
    y1: String(size.strip / 2), y2: String(size.strip / 2),
    class: "interval-rule",
  }));
  if (threshold !== null && Number.isFinite(Number(threshold))) {
    const x = place(threshold);
    drawing.append(titled(make(doc, "line", {
      x1: x.toFixed(3), x2: x.toFixed(3), y1: "0", y2: String(size.strip),
      class: "interval-threshold", "data-mark": "threshold",
      "data-raw": String(threshold),
    }), `${thresholdLabel} ${format(threshold)}`));
  }
  for (const one of named) {
    const mark = make(doc, "circle", {
      cx: place(one.value).toFixed(3), cy: String(size.strip / 2),
      r: String(radius),
      class: `interval-mark mark-${one.key}`,
      "data-mark": one.key, "data-raw": String(one.value),
    });
    // The mark names itself. `<title>` rather than a tick label,
    // deliberately: five scores that agree land within a few percent of
    // each other, and a tick row of five labels three percent apart is
    // five labels on top of each other - which is what `UX-350`'s
    // overlap guard is for, and it caught exactly that here. The
    // reading a tick row would have carried is in the sentence below
    // and in the table twin, both of which name every mark.
    drawing.append(titled(mark, `${one.label} ${format(one.value)}`));
  }
  wrap.append(drawing);
  const sentenceText = named.map((one) => `${one.label} ${format(one.value)}`)
    .join(", ")
    + (threshold !== null && Number.isFinite(Number(threshold))
       ? `, against ${thresholdLabel} ${format(threshold)}.`
       : ".");
  const sentence = box(doc, "span", { class: "density-sentence",
                                      "data-role": "density-sentence" },
                       sentenceText);
  wrap.append(sentence);
  let twin = null;
  if (grade === GRADE_EXHIBIT) {
    twin = exhibitTwin(doc, ["Measure", "Value"],
                       named.map((one) => [one.label, format(one.value)]));
    wrap.append(twin);
  }
  // `UX-1017`: name and route, from the same sentence and the same twin.
  nameDrawing(drawing, sentenceText, twin ?? sentence);
  return wrap;
}

export function columnStrip(values, { format = String, doc = document,
                                      label = null, of, names = [],
                                      grade = GRADE_ANNOTATION, name, table = null } = {}) {
  // `UX-316`: annotation grade by construction and by argument both -
  // a strip drawn beside a table *is* the §2a annotation case, and the
  // parameter exists so the guard reads one rule rather than two.
  const size = scaleFor(grade);
  // UX-1192: each value keeps its row's name, so an outlier can be named.
  const named = (values ?? []).map((v, i) => [v, names[i]])
    .filter(([v]) => numeric(v)).sort((a, b) => a[0] - b[0]);
  const numbers = named.map(([v]) => v);
  const n = of ? `${numbers.length} of ${of}` : numbers.length;
  const count = (v) => v.toLocaleString("en-US");
  const said = of ? `${count(numbers.length)} of ${count(of)}` : count(numbers.length);
  const wrap = box(doc, "div", { class: "density density-self",
                                 "data-role": "density",
                                 "data-grade": grade });
  if (label) wrap.append(box(doc, "span", { class: "density-label" }, label));
  if (numbers.length < SERIES_MIN_POINTS) {
    wrap.setAttribute("data-drawn", "false");
    wrap.append(box(doc, "span", { class: "density-sentence muted",
                                   "data-role": "density-sentence" },
                    `${said} row${n === 1 ? "" : "s"}`
                    + " — too few to have a shape."));
    return wrap;
  }
  // Nearest-rank, the same rule `store_aggregate.percentile` uses, so
  // a self-built tick sits where a published one would.
  const rank = (p) => numbers[Math.max(0, Math.ceil((p / 100) * numbers.length) - 1)];
  const marks = {
    n: numbers.length,
    min: numbers[0], max: numbers[numbers.length - 1],
    p50: rank(50), p95: rank(95), p90: rank(90),
  };
  const past = named.filter(([v]) => v > 10 * marks.p90);
  marks.top = numbers[numbers.length - past.length - 1];
  marks.far = past.at(-1)?.[1];
  wrap.setAttribute("data-drawn", "true");
  wrap.setAttribute("data-n", String(marks.n));
  const drawn = stripSvg(doc, marks, { printed: "rows", size, format });
  wrap.append(drawn);
  // Actual row values and a count. Nothing derived is spelled out.
  const sentenceText = `${format(marks.min)} → ${format(marks.max)} across ${said} rows.`;
  const sentence = box(doc, "span", { class: "density-sentence",
                                      "data-role": "density-sentence" },
                       sentenceText);
  // UX-1162/UX-1202: every row value it plots, or past the bound its shape and its table.
  const route = valueRoute(doc, numbers, { format, names: named.map(([, k]) => k), table,
                                           column: name });
  wrap.append(sentence);
  wrap.append(route);
  nameDrawing(drawn, sentenceText, route, name);
  return wrap;
}
