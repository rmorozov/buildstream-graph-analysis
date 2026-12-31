/**
 * UX-286: the report has chapters.
 *
 * Measured at 1440x900 in Chrome 141, before this landed:
 *
 * ```text
 *                            1,202-element     macro_micro
 * sections                             48              39
 * document                       18.8 scr        20.1 scr
 * median section                 0.24 scr        0.35 scr
 * sections under 0.8 screens           46 (95%)        37 (94%)
 * ```
 *
 * The median section is 216 pixels. The page was not a document with
 * chapters; it was forty-eight fragments read by scrolling past them,
 * and nothing grouped them - so the rail listed thirty-one top-level
 * entries and the reader's only unit of navigation was the fragment.
 *
 * Direction 13 refuses the other half of the proposal on the same
 * measurement: padding every section to one screen adds 31.3 screens of
 * whitespace to the synthetic run. Grouping is free; height is not.
 *
 * **What a chapter is.** A question a reader has, holding the sections
 * that answer it. Every payload section already publishes its own
 * question (`bga:question`), and the chapter titles here are the
 * questions those group into - `findings` ("What did this run
 * conclude?"), `headline` ("What should I fix first, and what is it
 * worth?") and `next_steps` ("What should I run next?") are three
 * spellings of *what should I do*, and they are one chapter.
 *
 * **Why the table is here and not in the schema.** Fourteen of the
 * forty-eight sections on the synthetic run (`UX-286`, round 39) are
 * built by the page and published by no contract at all - the decision
 * panel, the drawn critical path, the blast box, the element blocks. A
 * hint can only name sections the schema has, so a chaptering that
 * lived in `bga:question`'s neighbourhood would leave them unassigned.
 * The published `bga:rail` is still what places a section this table
 * does not name: a new payload key lands in the chapter its *rail*
 * belongs to rather than in a bucket at the end.
 */

import { el, quantity, title } from "./format.js";
import { headRow } from "./primitives.js";
import { CHAPTERS, RAIL_CHAPTER, UNCHAPTERED } from "./outline.js";

/**
 * `UX-347`: **the distance budget, and what a folded chapter says.**
 *
 * Round 52 measured the click budget being met by never folding: 51
 * `details` on the page, 3 open, every *section* permanently expanded,
 * and the document 22.7 screens after `UX-346`'s note removal. Zero
 * clicks to `confidence` - and 19.9 screens of scroll. A click is
 * directed; a screen of scroll is a search past everything the reader
 * did not ask for, and only the first was ever measured.
 *
 * So every chapter but the first opens to its heading, its own
 * question and **one line answering it from published fields**, and
 * expands on demand. `answer` below is that line, per chapter: it
 * reads the payload the page is already rendering, returns `null`
 * when the fields it needs are absent (a first run has no comparison;
 * a Plane-1-only run has no join), and never computes anything the
 * document does not publish - a chapter summary that derived its own
 * numbers would be a second pipeline, disagreeing quietly.
 */
// The focus panel `UX-222` prepends and removes again. It is not part
// of the document - unfocusing must leave the page byte-identical to
// never-focused - so chaptering steps over it rather than filing it.
const TRANSIENT = "focus-investigation";

/** `UX-4651`: a part that has a `draw` gives its chapter's rows, in their order; the `sections` it names are the blocks they replace. */
export function drawParts(root, parts, context) {
  for (const part of parts) {
    if (!part.draw) continue;
    for (const key of part.sections ?? []) [...root.children].find((node) => node.getAttribute("data-section") === key)?.remove();
    for (const node of part.draw(context).filter(Boolean)) {
      node.setAttribute("data-part", part.id);
      root.append(node);
    }
  }
}

/** Which chapter a section belongs to: the table first, then its rail. */
export function chapterFor(key, rail) {
  if (!key) return UNCHAPTERED.id;
  for (const chapter of CHAPTERS) {
    if (chapter.sections.includes(key)) return chapter.id;
    if (chapter.prefix && key.startsWith(chapter.prefix)) return chapter.id;
  }
  return RAIL_CHAPTER[rail] ?? UNCHAPTERED.id;
}

function chapterOf(node) {
  return node.getAttribute?.("data-part") ?? chapterFor(node.getAttribute?.("data-section"),
                    node.getAttribute?.("data-rail"));
}

function isTransient(node) {
  return node.getAttribute?.("data-role") === TRANSIENT;
}

/**
 * Group the document's sections into chapters, in place.
 *
 * Idempotent, and it moves rather than rebuilds: a section keeps its
 * identity, its listeners and its view state, because the alternative -
 * re-rendering into a new tree - would drop everything `UX-211` and
 * `UX-222` wired to the nodes that already exist.
 *
 * Relative order inside a chapter is the order the document already
 * had. This decides which chapter a section is in, not where it sits
 * among its neighbours; those are two separate claims and only the
 * first one is this function's.
 */
export function chapters(root, doc, payload, comparison = null, parts = []) {
  if (!root || !doc) return [];
  const boxes = openBoxes(root);
  const loose = [...(root.children ?? [])].filter(
    (node) => node.getAttribute?.("data-section") && !isTransient(node));

  const held = new Map();
  for (const node of loose) {
    const id = chapterOf(node);
    if (!held.has(id)) held.set(id, []);
    held.get(id).push(node);
  }

  const made = [];
  for (const chapter of [...CHAPTERS, UNCHAPTERED]) {
    const members = ordered(chapter, held.get(chapter.id) ?? []);
    let box = boxes.get(chapter.id);
    if (!members.length && !box) continue;
    if (!box) {
      box = makeBox(chapter, doc, payload, chapter.id === CHAPTERS[0].id, comparison, parts);
      boxes.set(chapter.id, box);
    }
    for (const node of members) {
      node.setAttribute("data-chapter", chapter.id);
      attachBeforematch(node);
      promoteHeadingLevels(node, doc);
      box.append(node);
    }
    // UX-347: the control counts what the chapter holds, and it holds
    // nothing until the loop above - a box labelled at construction
    // said "Show 0 sections" on every chapter, measured on both
    // fixtures before this line existed.
    // `UX-1015`: also the point a newly-arrived section picks up the
    // chapter's own fold state, through the one setter.
    setOpen(box, isOpen(box));
    sayFindings(box, doc);
    root.append(box);
    made.push(box);
  }
  return made;
}

/** `UX-4633`: a shut chapter says how many findings it holds and how bad the worst is; a critical one in its own words. */
export const GRADES = ["critical", "high", "medium", "low", "info"];
function sayFindings(box, doc) {
  // `UX-4656`: some stand in the rows that answer with them; a short list whole on the first page is not a chapter's.
  const cards = [...(box.querySelectorAll?.('article.finding') ?? [])].filter((card) => !card.closest('[data-section="findings"]'));
  if (!cards.length || !doc || [...box.children].some((node) => node.className === "chapter-findings")) return;
  const graded = (one) => cards.filter((card) => card.getAttribute("data-severity") === one);
  const severity = GRADES.find((one) => graded(one).length) ?? "info", worst = graded(severity), id = `findings-${box.getAttribute("data-chapter")}`;
  const line = el("p", { class: "chapter-findings", "data-severity": severity },
    el("span", { class: "badge" }, `${worst.length > 1 && /^(critical|high)$/.test(severity) ? `${worst.length} ` : ""}${severity}`),
    severity === "critical" ? ` ${worst[0]._title}` : null, " \u00b7 ",
    el("a", { href: `#${box.querySelector(`#${id}, [data-section="${id}"]`) ? id : worst[0].id}` }, `${quantity(cards.length, "count")} finding${cards.length === 1 ? "" : "s"}`));
  box.insertBefore(line, [...box.children].find((node) => node.hasAttribute("data-section")));
}

/**
 * UX-1018 (styleguide §6e.1): the section head every renderer built as
 * `h2` is one level below the chapter now holding it, and any nested
 * block heading (`h3`) is one below that - promoted here, in the one
 * place every section passes through regardless of which module built
 * it, rather than at each of the dozen call sites that build one.
 * `data-heading-promoted` guards against a second pass finding an
 * already-promoted node if `chapters()` is ever called twice.
 */
function promoteHeadingLevels(node, doc) {
  if (node.hasAttribute?.("data-heading-promoted")) return;
  node.setAttribute?.("data-heading-promoted", "true");
  const retag = (old, tag) => {
    const replacement = doc.createElement(tag);
    // `old.attributes` (a live `NamedNodeMap`) in a real DOM;
    // `tests/dom_shim.mjs` keeps a plain `attrs` object instead and has
    // no `.attributes` at all (`UX-264`'s shim, not a browser).
    const attrs = old.attributes
      ? [...old.attributes].map((a) => [a.name, a.value])
      : Object.entries(old.attrs ?? {});
    for (const [name, value] of attrs) replacement.setAttribute(name, value);
    // `old.childNodes` in a real DOM interleaves text and elements in
    // order; the shim has no `childNodes`, only `.children` (elements)
    // and a separately-concatenated `._text` - `append` on either
    // target reassembles the right shape.
    const kids = old.childNodes
      ? [...old.childNodes] : [old._text ?? "", ...(old.children ?? [])];
    replacement.append(...kids);
    // Neither target has `replaceWith` - `insertBefore` then `remove`
    // is the one swap both do support.
    (old.parentElement ?? old.parentNode)?.insertBefore?.(replacement, old);
    old.remove?.();
  };
  // `h3` first, into a snapshot: promoting `h2` below would otherwise
  // create new `h3` nodes this same pass would catch a second time.
  for (const old of [...(node.querySelectorAll?.("h3") ?? [])]) {
    retag(old, "h4");
  }
  for (const old of [...(node.querySelectorAll?.("h2") ?? [])]) {
    retag(old, "h3");
  }
}

/**
 * The members of one chapter, in the order the chapter declares.
 *
 * The table is the order, not the document: `resource_blast` is a
 * payload section and the blast control is appended by `boot` five
 * steps later, so document order would put `whatif` between the table
 * and the query over it - which is the pairing `UX-285` measured and
 * fixed. Anything the chapter matched by prefix or by rail has no
 * declared position and keeps the order the document gave it, after
 * the sections that do.
 */
function ordered(chapter, members) {
  const at = (node) => chapter.sections?.indexOf(
    node.getAttribute?.("data-section")) ?? -1;
  const declared = members.filter((node) => at(node) >= 0)
    .sort((one, two) => at(one) - at(two));
  // A drawn part's rows come first, in the order it gave them.
  const drawn = members.filter((node) => node.getAttribute?.("data-part"));
  return [...drawn, ...[...declared, ...members.filter((node) => at(node) < 0)].filter((node) => !drawn.includes(node))];
}

function makeBox(chapter, doc, payload, first, comparison, parts) {
  const box = doc.createElement("section");
  box.className = "chapter";
  box.setAttribute("data-chapter", chapter.id);
  box.setAttribute("id", `chapter-${chapter.id}`);
  // UX-1018 (styleguide §6e.1): a landmark *and* a heading level now -
  // `h2` is the chapter's own, so every section it holds is promoted
  // one level (`promoteHeadingLevels`, in the members loop below)
  // before it lands here, and the outline reads three deep rather than
  // one flat `h2` repeated.
  box.setAttribute("role", "region");
  box.setAttribute("aria-label", chapter.title);
  const title = doc.createElement("h2");
  title.className = "chapter-title";
  title.textContent = chapter.title;
  box.append(title);
  const head = headRow(title, doc, "chapter-head");

  // UX-347: the first chapter is the decision and stays open - a
  // reader who has to open the verdict has been handed nothing. Every
  // other one opens to this much: its question, one line answering it,
  // and a control saying how many sections are behind it.
  box.setAttribute("data-open", String(Boolean(first)));
  const said = safely(parts.find((one) => one.id === chapter.id), payload, comparison);
  if (said) {
    const line = doc.createElement("p");
    line.className = "chapter-answer";
    line.setAttribute("data-chapter-answer", chapter.id);
    line.textContent = said;
    box.append(line);
  }
  if (!first) {
    const toggle = doc.createElement("button");
    toggle.className = "chapter-open";
    toggle.setAttribute("type", "button");
    toggle.setAttribute("data-chapter-open", chapter.id);
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", `chapter-${chapter.id}`);
    toggle.addEventListener?.("click", () => setOpen(box, !isOpen(box)));
    head.append(toggle);
    // The whole row is the press while it is shut.
    box.addEventListener?.("click", (event) => {
      if (!isOpen(box) && !event.target?.closest?.("a, button") && !String(globalThis.getSelection?.() ?? "")) setOpen(box, true);
    });
    labelFold(box);
  }
  return box;
}

/**
 * A chapter's own sentence, or `null`.
 *
 * Wrapped, because a summary that threw would take the chapter's
 * heading with it - `UX-335`'s rule that one bad value costs one
 * section, applied one level up. A chapter with no line is a chapter
 * that says so by saying nothing, which is the honest answer for a
 * payload whose fields are absent.
 */
function safely(part, payload, comparison) {
  if (typeof part?.answer !== "function" || !payload) return null;
  try {
    const said = part.answer({ payload, comparison });
    return typeof said === "string" && said.trim() ? said : null;
  } catch (error) {
    return null;
  }
}

/** Whether a chapter box is open. The first one always is. */
export function isOpen(box) {
  return box?.getAttribute?.("data-open") !== "false";
}

/**
 * `UX-1015` (styleguide §6e.11): every section this module has already
 * placed in a chapter gets exactly one `beforematch` listener, ever - a
 * `WeakSet` rather than a data attribute, so it costs nothing a guard
 * or the export's diff would see.
 */
const HAS_BEFOREMATCH = new WeakSet();

/**
 * Reveal `node`'s chapter when the browser's own find matches inside a
 * folded (`hidden="until-found"`) section - the mechanism `hidden`
 * fires this event for, and the one path (with the rail's and the
 * jump box's controls) that opens a chapter.
 */
function attachBeforematch(node) {
  if (!node?.addEventListener || HAS_BEFOREMATCH.has(node)) return;
  HAS_BEFOREMATCH.add(node);
  node.addEventListener("beforematch", () => revealChapter(node));
}

/**
 * Open or shut one chapter: `data-open`, `hidden="until-found"` on its
 * direct sections and `aria-expanded` on its controls (via `labelFold`)
 * all move together - the one setter `UX-1015` names, so find, a
 * fragment and the fold control can never disagree about which state
 * the chapter is in.
 */
// `UX-4620`: a shut element card is its row in the table, so its chapter opening does not draw it.
const shutCard = (node) => node.hasAttribute?.("data-element") && [...node.children].some((one) => one.className === "element-row" && !one.open);
export function setOpen(box, open) {
  if (!box) return box;
  const wasOpen = Boolean(open);
  box.setAttribute("data-open", String(wasOpen));
  for (const node of box.children ?? []) {
    if (!node.getAttribute?.("data-section")) continue;
    if (wasOpen && !shutCard(node)) node.removeAttribute?.("hidden");
    else node.setAttribute?.("hidden", "until-found");
  }
  labelFold(box);
  return box;
}

/** `UX-1056`: the open chapters by `data-chapter`, for `applyFolds`. */
export function foldSnapshot(root) {
  return [...(root?.querySelectorAll?.("section.chapter") ?? [])]
    .filter(isOpen).map((box) => box.getAttribute("data-chapter"));
}

/** Open exactly the chapters `ids` names; the toggle-less first stays. */
export function applyFolds(root, ids) {
  for (const box of root?.querySelectorAll?.("section.chapter") ?? []) {
    if (!box.querySelector?.("[data-chapter-open]")) continue;
    setOpen(box, ids.includes(box.getAttribute("data-chapter")));
  }
}

/**
 * Open or shut **every** chapter that has a control.
 *
 * `UX-355`: the rail's "Expand all" was built on `collapsible().all()`,
 * which walks *sections* - and `UX-347` moved the document's fold to
 * the chapter. Sections are default-open, so from a fresh load
 * `all(false)` set open what was already open and the page did not
 * move: 3,548 px and 1 of 7 chapters before the press and after it.
 *
 * The first chapter is skipped, and that is not an oversight: it has no
 * toggle, because `UX-347` decided the decision stays open - "a reader
 * who has to open the verdict has been handed nothing". Shutting it
 * from here would make a fold with no way back, which is the defect
 * this function exists to remove rather than move.
 */
export function setAllOpen(root, open) {
  const boxes = [...(root?.querySelectorAll?.("section.chapter") ?? [])];
  for (const box of boxes) {
    if (!box.querySelector?.("[data-chapter-open]")) continue;
    setOpen(box, open);
  }
  return boxes.length;
}

/**
 * The one label painter for a chapter's two controls: the document's fold
 * (`data-open`) and the rail row (`box.__railToggle`, a plain reference
 * because `nav.js` sets it while the rail is still detached). Both say
 * glyph, count and title (`UX-1044`); each glyph follows its own control's
 * disclosure - the fold's `data-open`, the rail row's `data-current`.
 */
export function labelFold(box) {
  const toggle = box?.querySelector?.("[data-chapter-open]");
  const rail = box?.__railToggle ?? null;
  if (!toggle && !rail) return;
  const held = [...box.children].filter((node) => node.hasAttribute?.("data-section") && !node.hasAttribute("data-element")).length;
  const title = box.getAttribute("aria-label");
  const open = isOpen(box);
  if (toggle) {
    toggle.setAttribute("aria-expanded", String(open));
    const said = `Sections · ${held}`;
    // `UX-4623`: a shut chapter is one row, its question and its answer; the count stands in its title.
    toggle.textContent = open ? `${glyph(open)} ${said}` : glyph(open);
    // UX-1169: the name leads with the visible label (WCAG 2.5.3).
    toggle.setAttribute("aria-label", `${said}: ${title}`);
    toggle.setAttribute("title", open
      ? `Fold "${title}" back to its answer` : `Open "${title}", ${held} ${held === 1 ? "section" : "sections"}`);
  }
  if (rail) {
    const current = rail.closest?.("li[data-chapter]")?.getAttribute?.("data-current");
    // `UX-4485`: the count stands apart, at the row's right edge.
    const part = (name, text) => {
      const node = (rail.ownerDocument ?? document).createElement("span");
      node.className = name;
      node.textContent = text;
      return node;
    };
    rail.replaceChildren(part("toc-name", `${glyph(Boolean(current))} ${title}`), " ", part("toc-count", String(held)));
  }
}

/** §6e.13's one disclosure pair. */
function glyph(open) {
  return open ? "▾" : "▸";
}

/** The chapter box a rail row's toggle should share state with - the
 *  one indirection `nav.js` needs so the chapter table stays this
 *  file's business (`UX-199`). */
export function chapterBox(root, id) {
  return root?.querySelector?.(`section.chapter[data-chapter="${id}"]`)
    ?? null;
}

/**
 * `UX-643`: **the role demotes; it never hides.**
 *
 * Nothing is removed, nothing is filtered, and the export's text is
 * untouched - this only drives the two folds the document already has.
 * A section the chosen role serves is expanded and wears its `R1`-`R5`
 * tag; every other section is collapsed into `UX-199`'s own fold, and
 * a chapter with nothing promoted in it is shut. "Anyone" restores the
 * landed page: sections open, chapters shut but the first.
 *
 * 40 of the page's 51 sections declare no role. They stay folded under
 * every role and are reachable under all of them, which is what they
 * do today - the control works over an incomplete map and improves as
 * the map fills.
 */
/** The `R1`-`R5` ids one section declares, off the tag `sectionHead`
 *  built - the document is where the producer's answer already is, so
 *  nothing re-reads the schema at click time. A `section[data-section]`
 *  holds no other one, so the tag found here is its own. */
export function readersOf(section) {
  const tag = section?.querySelector?.("[data-reader-tag]");
  return (tag?.getAttribute?.("data-readers") ?? "").split(/\s+/)
    .filter(Boolean);
}

// `UX-1034` (styleguide §4g.3): the chip prints for a reader, not for
// the author's own `R1`-`R5` index - words off `findings.READERS`'
// uid, the same roster `data-readers` already joins to.
const READER_WORDS = {
  R1: "local optimizer", R2: "recipe author",
  R3: "graph owner", R4: "CI gatekeeper",
  R5: "capacity operator",
};

function readerWords(id) {
  return READER_WORDS[id] ?? id;
}

// The section's own collapse control, pressed rather than reimplemented:
// `collapsible` owns the caret, the `aria-expanded` and the remembered
// state, and a second writer of `data-collapsed` is the second folding
// mechanism this item is not allowed to build.
function foldSection(section, shut) {
  const toggle = section?.querySelector?.("[data-collapse]");
  if (!toggle || (toggle.getAttribute?.("aria-expanded") === "true") === !shut) {
    return false;
  }
  if (typeof toggle.click === "function") toggle.click();
  else toggle.dispatchEvent?.(new Event("click", { bubbles: true }));
  return true;
}

// `UX-1145`: one unbreakable span per reader, so a tag breaks between readers, never inside one.
function chipsInto(tag, words) {
  const doc = tag.ownerDocument;
  if (!doc?.createElement || typeof tag.replaceChildren !== "function") {
    tag.textContent = words.join(", ");
    return;
  }
  tag.replaceChildren(...words.flatMap((word, i) => {
    const chip = doc.createElement("span");
    chip.className = "reader-chip";
    chip.textContent = word;
    return i ? [", ", chip] : [chip];
  }));
}

/** `UX-4490`: a block whose figures the page already draws, and the drawing it stands under. */
export const TWINS = {
  headline: "decision", overview: "critical-path-drawn", attribution: "overview", critical_path_detail: "critical-path-drawn",
  optimization_horizon: "decision", joint_saving: "decision",
};

/** Each twin on the page beside its drawing becomes one shut line: its question, and what is under it. */
export function foldTwins(root, make) {
  for (const [key, drawing] of Object.entries(TWINS)) {
    const section = root.querySelector?.(`[data-section="${key}"]`);
    const heading = section?.querySelector?.("h3");
    if (!heading || !root.querySelector?.(`[data-section="${drawing}"]`) || section.querySelector(".split")) continue;
    const rows = section.querySelector("table")?.getAttribute("data-rows");
    const figures = section.querySelectorAll("dt, .split-key > li").length;
    const many = (n, noun) => `${quantity(n, "count")} ${noun}${n === 1 ? "" : "s"}`;
    const said = rows ? `as a table of ${many(Number(rows), "row")}` : `as ${many(figures, "figure")}`;
    const held = [...section.children];
    const row = make("details", { class: "twin-row", "data-fold": "twin" }, make("summary", {}, heading, " ", make("span", { class: "muted" }, said)));
    row.append(...held.filter((node) => node !== heading));
    section.append(row);
  }
}

/** `UX-4495`: a block with an answer is one row, its question and what this run says; its figures are under it.
 *  A block that carries its chapter's drawing stays open. */
const DRAWN = new Set(["utilization_envelope", "binary_cost", "graph_metrics", "confidence"]);
export function foldAnswers(root, make) {
  for (const section of root.querySelectorAll?.("section.chapter > section[data-section]") ?? []) {
    const heading = section.querySelector("h2, h3");
    const said = [...section.children].find((node) => /^(section-answer|status)$/.test(node.getAttribute("data-role")))
      ?? [...section.children].find((node) => /^section-lead$|\bempty-population\b/.test(node.className));
    if (!heading || !said || (DRAWN.has(section.getAttribute("data-section")) && section.querySelector(".lanes, .programs, .levels, .checks"))) continue;
    const answer = make("span", { class: /empty/.test(said.className) ? "section-answer empty-population" : "section-answer", "data-role": "section-answer", "data-said": said.getAttribute("data-said") });
    // The shim has no `childNodes`.
    if (said.childNodes) answer.append(...said.childNodes); else answer.textContent = said.textContent;
    said.remove();
    const held = [...section.children].filter((node) => node !== heading).flatMap((node) => {
      if (node.className !== "rest") return [node];
      const [label, ...kids] = node.children;
      return /figures$/.test(label.textContent) ? kids : [make("p", { class: "muted" }, label.textContent), ...kids];
    });
    const row = make("details", { class: "twin-row answer-row", "data-fold": "twin" }, make("summary", {}, heading, " ", answer));
    row.append(...held);
    section.replaceChildren(row);
  }
}

/** `UX-4622`: a question and the ones that are parts of it, which stand under it. */
export const PARTS = {
  // A part of a part stands beside it, never under it: a press past its question, not two.
  binary_cost: ["by_binary", "configure_phase", "cpu_time", "peak_memory"],
  cpu_time: ["peak_memory"],
  capacity_recommendation: ["agent_sizing", "capacity_verdict"],
  occupancy: ["ready_queue", "utilisation"],
  utilization_envelope: ["underutilized_intervals", "overcommitted_intervals"],
  graph_metrics: ["parallelism", "blast_radius_distribution", "fan_in_distribution"],
  blast_radius_distribution: ["fan_in_distribution"],
  sensitivity: ["graph_summary"],
  confidence: ["provenance"],
  plane2_coverage: ["element_join_coverage", "resource_pressure"],
  timestamp_agreement: ["duration_resolution"],
  run_instance: ["producer", "summary", "document_shape"],
};
//: What each block looks for, said where it found none.
const SOUGHT = {
  latent_heavies: "long elements off the critical path", restructuring: "dependencies nothing reads", fetch_build_overlap: "fetches that held up a build",
  underutilized_intervals: "windows with an idle core", overcommitted_intervals: "windows past the cores",
  deferrability: "elements to build later", batch_opportunities: "elements to fix together", consolidation_candidates: "elements to merge",
  serialization_point_risks: "points that force one task at a time", leaf_analysis: "leaves to leave out", violations: "records that contradict each other",
};

/** `UX-4626`: the figures behind a drawing are one line under it: the plan's in its "Why this order", the path's in one fold. */
function gatherTwins(sectionOf, why, make) {
  const twin = (key) => [sectionOf(key)].filter((section) => section?.children[0]?.className === "twin-row");
  why?.append(...["headline", "optimization_horizon", "joint_saving"].flatMap(twin));
  const path = sectionOf("critical-path-drawn");
  const held = path ? [...[...path.children].filter((node) => node.className === "rest"), ...["overview", "attribution", "critical_path_detail"].flatMap(twin)] : [];
  if (held.length > 1) path.append(make("details", { class: "rest figures", "data-fold": "rest" }, make("summary", {}, `Figures and tables \u00b7 ${held.length}`), ...held));
}

/** `UX-4628`, `UX-4629`: a chapter that opens on its answer holds the rest of that question in one fold under it. */
function gatherUnder(sectionOf, make) {
  const asked = sectionOf("rebuilds");
  const wider = ["resource_blast", "blast", "blast-tree"].map(sectionOf).filter(Boolean);
  if (asked && wider.length) {
    asked.append(make("details", { class: "rest", "data-fold": "rest" },
      make("summary", {}, sectionOf("resource_blast") ? "Shared sources, and one element in full" : "One element in full"), ...wider));
  }
  // `UX-4635`: the checks say it; the figures of each are in one fold.
  const trust = sectionOf("confidence");
  if (trust?.querySelector(".checks")) {
    const each = [...trust.parentNode.children].filter((node) => node.hasAttribute("data-section") && node !== trust && !node.getAttribute("data-section").startsWith("findings-")
      && (node.getAttribute("data-section") !== "violations" || node.querySelector(".empty-population")));
    const own = [...trust.children].filter((node) => !/\b(section-head|trust)\b/.test(node.className) && !/^h/i.test(node.tagName));
    if (each.length + own.length) {
      trust.append(make("details", { class: "rest figures", "data-fold": "rest" }, make("summary", {}, `Every check, and its figures \u00b7 ${each.length + 1}`), ...own, ...each));
    }
  }
  const cores = sectionOf("utilization_envelope");
  if (!cores?.querySelector(".lanes")) return;
  const chapter = cores.parentNode;
  chapter.insertBefore(cores, [...chapter.children].find((node) => node.hasAttribute("data-section")));
  const held = [...cores.children].filter((node) => node.className === "rest" || node.hasAttribute("data-section") || node.getAttribute("data-role") === "section-answer");
  const parts = held.filter((node) => node.hasAttribute("data-section")).length;
  cores.append(make("details", { class: "rest figures", "data-fold": "rest" }, make("summary", {}, `Figures and tables \u00b7 ${parts + 1}`), ...held));
}

/** `UX-4622`: each question once - its parts under it, and a chapter's empty searches on one line. */
export function foldParts(root, make) {
  const sectionOf = (key) => root.querySelector?.(`section.chapter > section[data-section="${key}"]`);
  const row = (section) => [...section.children].find((node) => /\banswer-row\b/.test(node.className));
  for (const box of root.querySelectorAll?.("section.chapter") ?? []) {
    const none = [...box.children].filter((node) => node.hasAttribute("data-nothing") && row(node));
    if (none.length < 2) continue;
    const key = `nothing-${box.getAttribute("data-chapter")}`;
    const said = none.map((node) => SOUGHT[node.getAttribute("data-section")] ?? title(node.getAttribute("data-section")).toLowerCase()).join(" \u00b7 ");
    const section = make("section", { id: key, "data-section": key, "data-chapter": box.getAttribute("data-chapter"), hidden: none[0].getAttribute("hidden") },
      make("details", { class: "twin-row answer-row", "data-fold": "twin" }, make("summary", {}, make("h3", {}, "Checked, and nothing found"), " ",
        make("span", { class: "section-answer", "data-role": "section-answer" }, `${said[0].toUpperCase()}${said.slice(1)}`)), ...none));
    [...box.children].filter((node) => node.getAttribute("data-section") && !node.hasAttribute("data-element")).at(-1).after(section);
  }
  for (const [key, parts] of Object.entries(PARTS)) {
    const lead = sectionOf(key);
    // `UX-4635`: under the checks each stands on its own, for the same reason.
    if (!lead || (["confidence", "run_instance", "plane2_coverage", "timestamp_agreement"].includes(key) && sectionOf("confidence")?.querySelector(".checks"))) continue;
    for (const part of parts.map(sectionOf)) {
      if (!part || !row(part)) continue;
      // A part whose sentence its question already says holds the figures behind it.
      const [whole, own] = [lead, part].map((one) => row(one)?.querySelector(".section-answer"));
      if (whole && own?.textContent && whole.textContent.includes(own.textContent)) own.textContent = "The figures behind it.";
      (row(lead) ?? (DRAWN.has(key) && key !== "utilization_envelope" ? [...lead.children].find((node) => node.className === "rest") : null) ?? lead).append(part);
    }
  }
  gatherTwins(sectionOf, root.querySelector?.(".plan-why"), make);
  gatherUnder(sectionOf, make);
  for (const part of root.querySelectorAll?.("section section section[data-section]") ?? []) {
    if (!part.hasAttribute("data-element")) part.removeAttribute("hidden");
  }
  for (const box of root.querySelectorAll?.("section.chapter") ?? []) labelFold(box);
}

export function applyRole(root, role) {
  const chosen = role || null;
  const sections = [...(root?.querySelectorAll?.("section[data-section]") ?? [])];
  let promoted = 0;
  for (const section of sections) {
    const readers = readersOf(section);
    const owns = Boolean(chosen) && readers.includes(chosen);
    if (owns) {
      promoted += 1;
      section.setAttribute("data-promoted", chosen);
    } else section.removeAttribute?.("data-promoted");
    const tag = section.querySelector?.("[data-reader-tag]");
    // `UX-668`: "anyone" wears every declared role, muted - a reader
    // sees what each one would promote before choosing. A chosen role
    // still marks only what it owns (`UX-305`'s budget).
    if (tag) {
      const words = owns ? [readerWords(chosen)]
        : (!chosen ? readers.map(readerWords) : []);
      chipsInto(tag, words);
    }
    // `UX-668`: the decision panel is never folded - it held the
    // picker before this item moved the control to the header, and it
    // is the page's first-screen answer regardless of who is reading.
    if (section.getAttribute("data-section") === "decision") continue;
    foldSection(section, Boolean(chosen) && !owns);
  }
  for (const box of root?.querySelectorAll?.("section.chapter") ?? []) {
    // The first chapter has no toggle and `UX-347` keeps it open; the
    // same skip `setAllOpen` makes, for the same reason.
    if (!box.querySelector?.("[data-chapter-open]")) continue;
    setOpen(box, Boolean(chosen)
                 && Boolean(box.querySelector?.("[data-promoted]")));
  }
  return { role: chosen, sections: sections.length, promoted,
           folded: chosen ? sections.length - promoted : 0 };
}

/**
 * Open whatever chapter holds `node`, and return it.
 *
 * Every way into a section goes through here: the rail's links, the
 * jump box, a pasted `#anchor`, `hashchange`. A fold that a link
 * cannot open is a section the click budget cannot reach, which is
 * the defect `UX-347` would have introduced rather than fixed.
 */
export function revealChapter(node) {
  let box = node;
  while (box && !(box.classList?.contains?.("chapter")
                  ?? String(box.className ?? "").includes("chapter"))) {
    box = box.parentElement ?? box._parent;
  }
  if (box && !isOpen(box)) setOpen(box, true);
  return box ?? null;
}

/**
 * Open `node`'s chapter, then land on `node` once its real height is in.
 *
 * `UX-670`: `content-visibility: auto` (`UX-399`) estimates the height
 * of a folded chapter's unrendered sections, so the scroll that
 * follows the fold opening runs against the estimate. Measured on
 * `macro_micro` at 1440x900, one fresh load per link, section top
 * against the 104 px a correct landing gives: `whatif` -736,
 * `perfetto-questions` -576, `restructuring` -317,
 * `critical_path_detail` +673.
 *
 * It lands **twice**: once now, which is the only landing the jump
 * box gets (a rail link has the browser's own anchor scroll and the
 * jump box has none), and once more once the opened chapter's rect
 * has stopped moving. Measured on `macro_micro`, the 61 folded
 * section links, section top against the 104 px a correct landing
 * gave before `UX-668`:
 *
 * ```text
 * now only            55 correct     the browser's scroll runs after this
 * one frame later      6 correct     mid-layout: the estimate is still live
 * two frames later    55 correct
 * ```
 *
 * One frame is worse than none. `UX-668`'s header line and decision
 * panel moved the estimate one section further out and a **count** of
 * frames - two, then three - needed hand-retuning each time; `UX-800`
 * replaced the count with the wait it was standing in for: land again
 * once `getBoundingClientRect().top` reads the same on two consecutive
 * frames, so a taller header settles itself rather than waiting on a
 * retune. `scroll-margin-top`, where the sticky header's height lives,
 * is read off the node rather than repeated here.
 *
 * `UX-722`: computed from the rect rather than `node.scrollIntoView`.
 * A wide table (`main table`, UX-254) is a scroll container, and a
 * fold inside one of its cells sits behind it - `scrollIntoView`
 * aligns *that* ancestor to the viewport top, which costs nothing when
 * there is nothing to scroll, and the document scroll that follows
 * runs against the rect that alignment already touched. The document
 * is the only box this ever needed to move.
 */
// `UX-800`: the settle below gives up and lands anyway past this many
// frames, so a rect that never agrees still lands rather than hanging.
const LAND_SETTLE_FRAME_CAP = 12;
const LAND_AGAIN_CAP = 4;
// `UX-4486`: a later landing ends an earlier one that has not settled, or the page goes back to where the reader left.
let landing = 0;

// `at` (`UX-1171`): the viewport top to land `node` on, in place of its scroll margin.
export function revealAndLand(node, behavior, at) {
  const box = revealChapter(node);
  const mine = landing += 1;
  // `UX-1177`: a fold an anchor names is opened, with every fold around it.
  for (let fold = node?.closest?.("details"); fold; fold = fold.parentElement?.closest?.("details")) fold.open = true;
  // `UX-4635`: and a block the reader or a role shut around it.
  for (let shut = node?.parentElement?.closest?.('[data-collapsed="true"]'); shut; shut = shut.parentElement?.closest?.('[data-collapsed="true"]')) foldSection(shut, false);
  // `UX-4484`, `UX-4486`, `UX-4490`: a link to a finding, an element or a twin opens its row.
  const row = (node?.className === "finding" || node?.hasAttribute?.("data-element") || node?.querySelector?.(":scope > details.twin-row")) && node.querySelector?.(":scope > details");
  if (row) row.open = true;
  // `UX-1196`: and a head-and-tail fold whose middle holds it, through the fold's own control.
  const middle = node?.closest?.("tr[data-fold-middle]");
  if (middle?.hidden) {
    // `UX-2924`: several stretches fold, each behind the row before it.
    let stub = middle;
    while (stub && stub.className !== "fold-row") stub = stub.previousElementSibling;
    stub?.querySelector?.("button")?.click?.();
  }
  const view = node?.ownerDocument?.defaultView ?? globalThis;
  let landed = null;
  let landedAt = null;
  // A row lands below its table's sticky tools, which would otherwise cover it.
  const tools = node?.tagName === "TR" ? node.closest?.("table")?.parentNode?.querySelector?.(":scope > .table-tools") : null;
  const clear = () => {
    const style = tools && view.getComputedStyle?.(tools);
    return style?.position === "sticky" ? (parseFloat(style.top) || 0) + tools.offsetHeight : 0;
  };
  // `UX-1221`: an `at` above the viewport stands; only sticky tools floor it.
  const margin = () => Math.max(at ?? (parseFloat(view.getComputedStyle?.(node)?.scrollMarginTop) || 0), clear() || -Infinity);
  const land = () => {
    if (!node?.getBoundingClientRect) return;
    const top = (view.scrollY ?? 0) + node.getBoundingClientRect().top - margin();
    view.scrollTo?.(behavior ? { top, behavior } : { top });
    landed = behavior ? null : view.scrollY;
    landedAt = (view.scrollY ?? 0) + node.getBoundingClientRect().top;
  };
  land();
  const frame = globalThis.requestAnimationFrame;
  if (frame && node?.getBoundingClientRect) {
    // UX-1178: a reader who wheels, touches, types or scrolls first keeps where they went.
    let moved = false;
    const inputs = ["wheel", "touchstart", "keydown"];
    const yieldTo = () => { moved = true; };
    for (const type of inputs) view.addEventListener?.(type, yieldTo, { capture: true, passive: true });
    const release = () => {
      for (const type of inputs) view.removeEventListener?.(type, yieldTo, { capture: true });
    };
    let prev = null;
    let seen = 0;
    let lands = 0;
    const settle = () => frame(() => {
      seen += 1;
      const cur = node.getBoundingClientRect().top;
      const y = view.scrollY ?? 0;
      // A reader's scroll leaves the node where it was in the document; a fold opening above moves it.
      // `UX-4623`: so does a block that settles between a node above the view and the view, which is no reader.
      if (moved || mine !== landing || (!(at < 0) && landed !== null && Math.abs(y - landed) > 1 && Math.abs(y + cur - landedAt) <= 1)) {
        release();
        return;
      }
      if ((prev !== null && cur === prev) || seen >= LAND_SETTLE_FRAME_CAP) {
        // `UX-1177`: a landing renders what `content-visibility` estimated near it, which can move the node again.
        if (Math.abs(cur - margin()) <= 1 || lands >= LAND_AGAIN_CAP) {
          release();
          return;
        }
        land();
        lands += 1;
        seen = 0;
      }
      prev = cur;
      settle();
    });
    // One dead frame before the first read: `land()` just ran
    // synchronously, before this frame's own layout is in, and a
    // `prev` seeded from that same still-stale paint agreed with the
    // next frame's equally-stale read (`blast`, still measured wrong
    // by `UX-800`'s own first cut) before a real, later shift ever ran.
    // The browser's own shift for blocks this landing drew comes in that frame, and is no reader's either.
    frame(() => {
      if (landed !== null) { landed = view.scrollY; landedAt = landed + node.getBoundingClientRect().top; }
      settle();
    });
  }
  return box;
}

/** The chapter boxes already in the document: `id -> box`. */
function openBoxes(root) {
  const boxes = new Map();
  for (const node of root.children ?? []) {
    const id = node.getAttribute?.("data-chapter");
    if (id && !node.getAttribute?.("data-section")) boxes.set(id, node);
  }
  return boxes;
}

/**
 * File one section that arrived after the document was chaptered.
 *
 * `UX-278` builds an element block when its anchor is followed, which
 * is long after `boot` grouped everything. Appended to the root it
 * would land below the last chapter - past the identity block that is
 * supposed to close the page (`UX-285`) - so it joins its chapter
 * instead.
 */
export function fileInChapter(root, node, doc) {
  if (!root || !node) return node;
  const id = chapterOf(node);
  let box = openBoxes(root).get(id);
  if (!box && doc) {
    chapters(root, doc);
    box = openBoxes(root).get(id);
  }
  if (box) {
    node.setAttribute("data-chapter", id);
    attachBeforematch(node);
    box.append(node);
    // `UX-1015`: a section that arrives after the chapter was already
    // folded joins it folded, not visible underneath a shut control.
    if (!isOpen(box)) node.setAttribute("hidden", "until-found");
    // UX-347: the control counts what the chapter holds, and this is
    // the one path that changes that after boot.
    labelFold(box);
  }
  return node;
}
