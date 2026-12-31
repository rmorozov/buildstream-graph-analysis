// UX-211: a link that shows what I was looking at.
//
// `nav.js` sells the section ids as something that "can be pasted into
// an issue", and the promise stopped at the anchor: the filter that cut
// 1,202 rows to nine, the `> 5s` threshold, the sort, the Top-10, the
// sections the reader collapsed - all of it lived in DOM state and
// `localStorage`, so the pasted `#floors` opened the unfiltered wall
// for whoever clicked it.
//
// `localStorage` is the wrong channel for this and stays where it
// belongs: it remembers for *me*, on *this browser*, and an exported
// report opened from `file://` may get no storage at all. The fragment
// travels with the link, needs no server, and works from a downloaded
// file. So: **the hash wins where it speaks, storage remains the
// default where it is silent.**
//
// Nothing here reads or writes analysis. Every value is a control's own
// value, captured from the DOM and put back into it.

// The anchor and the state share the fragment, separated by a `~` - a
// character no section key contains. `#floors` keeps meaning exactly
// what it meant, so every link already pasted into an issue still
// works, and the browser's own scroll-to-id still fires for it.
export const SEPARATOR = "~";

// UX-222 and UX-225 are view state too, and the same rule applies: the
// fragment carries them, so "here is the report, focused on the element
// I want you to look at" and "here is where I got to" are both links.
import { applyFocus, applyMarks, captureFocusAndMarks, clearFocus, DRIVEN,
         parseMarks } from "./focus.js";
import { applyTableFocus, captureTableFocus } from "./tablefocus.js";
import { safeStorage } from "./primitives.js";
import { applyFolds, foldSnapshot } from "./chapters.js";
// UX-318: table focus is view state by the same argument - "look at
// this table, all of it" is a link somebody pastes into an issue.

// UX-642: two attributes name one thing. The fixed folds set
// `data-fold`; every fold `structured.js` builds carries its payload
// path as `data-fold-path` instead, and the capture selector saw
// neither of the two conventions as the other - measured on
// `macro_micro`, 16 `data-fold` against 12 `data-fold-path`, disjoint.
// Both are read, `data-fold` first, so a fold that ever carries both
// keeps the shorter key already pasted into links.
const FOLDS = "details[data-fold],details[data-fold-path]";

// `UX-4486`: a row and a block's figures are folds the page has many of, so each is named by what it opens.
const MANY = new Set(["element", "finding", "rest", "twin"]);
const ROWS = new Set(["element", "finding", "twin"]);
const foldOwner = (node) => node.closest?.("[id]")?.getAttribute("id") ?? "";
const foldKey = (node) => {
  const key = node.getAttribute("data-fold") ?? node.getAttribute("data-fold-path");
  return MANY.has(key) ? `${key}@${foldOwner(node)}` : key;
};

/** `UX-4490`: every open fold by name, and the page put back to no more than those; `UX-4620`: a kept card opens again. */
export const openFolds = (root) => [...(root.querySelectorAll?.(FOLDS) ?? [])].filter((node) => node.open).map(foldKey);
export function shutFolds(root, kept) {
  for (const node of root.querySelectorAll?.(FOLDS) ?? []) {
    const key = foldKey(node), keep = kept.includes(key);
    if (node.open ? !keep : keep && key.startsWith("element@")) node.open = keep;
  }
}

export function splitHash(hash = "") {
  const text = String(hash).replace(/^#/, "");
  const at = text.indexOf(SEPARATOR);
  if (at === -1) return { anchor: text, query: "" };
  let query = text.slice(at + 1);
  // UX-1158: a query holding `=` is a readable one from before the token, and loads as it did.
  try { query = query.includes("=") ? query : atob(query); } catch { query = ""; }
  return { anchor: text.slice(0, at), query };
}

// UX-1158: opaque on purpose - one base64 token, unpadded so no `=` reads it as old.
export function joinHash(anchor, query) {
  if (!query) return anchor ? `#${anchor}` : "";
  return `#${anchor ?? ""}${SEPARATOR}${btoa(query).replace(/=+$/, "")}`;
}

/**
 * The view, read off the document.
 *
 * Keys are short because they end up in a URL somebody pastes: `c` for
 * the collapsed set, then one entry per table for its filter (`f.`),
 * thresholds included (`UX-1191`), sort (`s.`) and preset (`n.`), and `o`
 * for the disclosures a reader opened.
 */
export function captureView(root) {
  const params = new URLSearchParams();
  const sections = [...(root.querySelectorAll?.("section[data-section]") ?? [])];

  const collapsed = sections
    .filter((s) => s.getAttribute("data-collapsed") === "true")
    .map((s) => s.getAttribute("data-section"));
  if (collapsed.length) params.set("c", collapsed.join(","));

  // UX-289: which named view the reader is in. Captured before the
  // per-table controls because choosing a view rebuilds them - "here is
  // the critical path" is the link this whole item exists to make, and
  // it has to survive being pasted.
  for (const select of root.querySelectorAll?.("select.preset-view") ?? []) {
    const key = select.getAttribute("data-table");
    // UX-1158: a control at its opening value says nothing.
    if (key && select.value !== select.children?.[0]?.value) params.set(`v.${key}`, select.value);
  }

  // `UX-4628`: the element asked about, once it is not the one the page opened on.
  const ask = root.querySelector?.("input.reach-ask");
  if (ask && ask.value !== ask.opening) params.set("w", ask.value);

  // `UX-372`: who the reader said they are. View state by the same
  // argument as everything else here - "here is the report, read as
  // the person who owns the machines" is a link somebody pastes.
  // `UX-668`: the control lives in `<header>` now, outside `root`
  // (`#report`) - read off the owning document, the way `wireViewState`
  // already does below, so the move did not silently stop the choice
  // travelling in the link.
  const reader = (root.ownerDocument ?? root)
    .querySelector?.("select[data-role=reader]");
  if (reader?.value) params.set("r", reader.value);

  for (const table of root.querySelectorAll?.("table[data-table]") ?? []) {
    const key = table.getAttribute("data-table");
    const tools = table.parentNode?.querySelector?.(".table-tools");
    const filter = tools?.querySelector?.("input.table-filter");
    // `UX-1198`: a box focus drove says what the reader had; `focus` re-drives it.
    const own = filter && DRIVEN.get(filter)?.drove === filter.value ? DRIVEN.get(filter) : null;
    // `UX-1191`: the thresholds are the box's own text now, so `f.` carries them.
    if (own ? own.value : filter?.value) params.set(`f.${key}`, own ? own.value : filter.value);
    const preset = tools?.querySelector?.("select.top-n");
    // UX-1165: `All rows` too, where the table opened bounded.
    if (preset?.selectedIndex > -1 && preset.value !== (preset.opening ?? "")) params.set(`n.${key}`, preset.value);
    // `UX-1190`: the ranking the preset already names says nothing.
    const ranked = `${(preset?.value || preset?.opening || "").split(":")[1]}:descending`;
    for (const th of table.querySelectorAll?.("th") ?? []) {
      const sorted = `${th.getAttribute("data-column")}:${th.getAttribute("aria-sort")}`;
      if (th.hasAttribute("aria-sort") && sorted !== ranked) params.set(`s.${key}`, sorted);
    }
    // `UX-1185`: where the pager stands, after the filter it is measured against.
    const at = own ? own.offset : tools?.querySelector?.(".table-pager")?.getAttribute?.("data-offset");
    if (at) params.set(`p.${key}`, at);
  }

  const doc = root.ownerDocument ?? root;
  const open = [...(root.querySelectorAll?.(FOLDS) ?? [])]
    // The row the anchor names opens with it.
    .filter((node) => node.open && !(ROWS.has(node.getAttribute("data-fold")) && foldOwner(node) === splitHash(doc.location?.hash).anchor))
    .map(foldKey)
    .filter(Boolean);
  if (open.length) params.set("o", open.join(","));

  // UX-1165: the open chapters, where they are not the first and the anchor's own.
  const home = doc.getElementById?.(splitHash(doc.location?.hash).anchor)?.closest?.("section.chapter");
  const chapters = [...(root.querySelectorAll?.("section.chapter") ?? [])];
  const opened = foldSnapshot(root).join();
  if (opened !== chapters.filter((box) => box === home || !box.querySelector("[data-chapter-open]"))
    .map((box) => box.getAttribute("data-chapter")).join()) params.set("ch", opened);

  captureFocusAndMarks(root, params);
  captureTableFocus(root, params);

  // Once the view says anything, it says what is collapsed - including
  // "nothing". Without this, a reader who expanded everything and then
  // filtered would hand over a link whose collapse set was silent, and
  // silence means "use your own storage": the recipient would open the
  // filtered table inside the sections *they* had collapsed.
  if ([...params.keys()].length && !params.has("c")) params.set("c", "");

  return params.toString();
}

/**
 * Put a captured view back.
 *
 * Every control is driven the way a reader would drive it - set the
 * value, dispatch the event the control already listens for - so there
 * is no second code path that can disagree with the first. A key that
 * names something this document does not have is dropped in silence:
 * a hash from one run opening another run's report applies what it can,
 * which is what the item asks for.
 */
export function applyView(root, query, { dispatch } = {}) {
  const params = new URLSearchParams(query ?? "");
  const fire = dispatch ?? ((node, name) => {
    if (typeof node.dispatchEvent !== "function") return;
    node.dispatchEvent(new Event(name, { bubbles: true }));
  });
  const applied = [];

  // `c` is authoritative only when the fragment carries it. A hash-free
  // load - and a hash that says nothing about collapse - leaves the
  // reader's own remembered state exactly as it was, which is the whole
  // "the hash wins where it speaks" rule.
  if (params.has("c")) {
    const collapsed = new Set((params.get("c") ?? "").split(",").filter(Boolean));
    for (const section of root.querySelectorAll?.("section[data-section]") ?? []) {
      const key = section.getAttribute("data-section");
      const shut = collapsed.has(key);
      const button = section.querySelector?.("button[data-collapse]");
      const isShut = section.getAttribute("data-collapsed") === "true";
      if (button && shut !== isShut) { fire(button, "click"); applied.push(`c:${key}`); }
    }
  }

  // UX-289: the view first. It replaces the table and its tools, so a
  // filter applied before it would be applied to a table that is about
  // to be thrown away.
  for (const select of root.querySelectorAll?.("select.preset-view") ?? []) {
    const key = select.getAttribute("data-table");
    const want = params.get(`v.${key}`);
    if (!want || select.value === want) continue;
    // By property, not by attribute: `<option>`'s `value` is the one
    // IDL attribute in this page that is not a plain reflection, and a
    // check that read `getAttribute("value")` silently matched nothing.
    const offered = [...(select.children ?? [])].some(
      (option) => option.value === want);
    // A view this run does not offer is *not* applied - a link from a
    // run that had choke points must not silently land on a different
    // view of a run that has none.
    if (!offered) continue;
    select.value = want;
    fire(select, "change");
    applied.push(`v:${key}`);
  }

  const ask = root.querySelector?.("input.reach-ask");
  const about = params.get("w") ?? ask?.opening;
  if (ask && ask.value !== about) { ask.value = about; fire(ask, "input"); applied.push("w"); }

  // `UX-372`. A reader this run does not offer is not applied, for the
  // reason the view above gives: a link from a run with capacity
  // numbers must not land on a different answer on a run without them.
  // `UX-668`: read off the owning document - see `captureView`.
  const reader = (root.ownerDocument ?? root)
    .querySelector?.("select[data-role=reader]");
  const wantReader = params.get("r");
  if (reader && wantReader && reader.value !== wantReader
      && [...(reader.children ?? [])].some((o) => o.value === wantReader)) {
    reader.value = wantReader;
    fire(reader, "change");
    applied.push("r");
  }

  for (const table of root.querySelectorAll?.("table[data-table]") ?? []) {
    const key = table.getAttribute("data-table");
    const tools = table.parentNode?.querySelector?.(".table-tools");
    // `UX-349`: the Top-N select before the filter, for the reason
    // `UX-289` gives the view select above - it rewrites the rows the
    // filter is about, and firing it afterwards left the badge saying
    // `25 of 48` on a page whose filter had matched two. Unreachable
    // until this round: it needs a table with **both**, and the filter
    // row used to appear at every length while the preset appears past
    // the row cap, so no table on either fixture had one.
    const preset = params.get(`n.${key}`);
    const select = tools?.querySelector?.("select.top-n");
    // `UX-1197`: an old `Top 10 by <column>` is the bound `Top 10` and that column's sort.
    const [bound, ranked] = (preset ?? "").split(":");
    const offered = [...(select?.children ?? [])].find((option) => option.value === preset)
      ?? [...(select?.children ?? [])].find((option) => bound && option.value.split(":")[0] === bound);
    if (preset !== null && select) {
      select.value = offered?.value ?? preset;
      fire(select, "change");
      applied.push(`n:${key}`);
    }
    // `UX-1191`: a link from before the one grammar folds its `t.<column>` thresholds into the box.
    const legacy = [...params].filter(([name]) => name.startsWith(`t.${key}.`))
      .map(([name, value]) => `${name.slice(key.length + 3)} ${value}`);
    const filter = [params.get(`f.${key}`), ...legacy].filter(Boolean).join(" ");
    const box = tools?.querySelector?.("input.table-filter");
    if (filter && box) { box.value = filter; fire(box, "input"); applied.push(`f:${key}`); }
    const sort = params.get(`s.${key}`) ?? (ranked && offered && offered.value !== preset ? `${ranked}:descending` : null);
    if (sort) {
      const [column, direction] = sort.split(":");
      for (const th of table.querySelectorAll?.("th") ?? []) {
        if (th.getAttribute("data-column") !== column) continue;
        // At most two presses reach either direction (`UX-1190`). Driving the
        // control rather than setting `aria-sort` directly is what keeps
        // the rows in the order the attribute claims.
        if (th.getAttribute("aria-sort") !== direction) fire(th, "click");
        if (th.getAttribute("aria-sort") !== direction) fire(th, "click");
        applied.push(`s:${key}`);
      }
    }
    const at = params.get(`p.${key}`);
    const pager = tools?.querySelector?.(".table-pager");
    if (at && pager) { pager.setAttribute("data-offset", at); fire(pager, "bga:page"); applied.push(`p:${key}`); }
  }

  if (params.has("ch")) applyFolds(root, params.get("ch").split(","));

  const open = new Set((params.get("o") ?? "").split(",").filter(Boolean));
  for (const node of root.querySelectorAll?.(FOLDS) ?? []) {
    const key = foldKey(node);
    if (key && open.has(key)) {
      node.open = true;
      applied.push(`o:${key}`);
    }
  }

  // The marks first, then the focus: focus dims by element and the
  // marks annotate by element, and applying them the other way round
  // would have the dimming pass walk a document the marks then change.
  if (params.has("mk")) {
    applyMarks(root, parseMarks(params.get("mk")));
    applied.push("mk");
  }
  if (params.has("focus")) {
    const uid = params.get("focus");
    if (uid) { applyFocus(root, uid); applied.push(`focus:${uid}`); }
    else { clearFocus(root); }
  }
  // UX-318: the table last. It *moves* a node, and every pass above
  // reads the document by selector - applying it first would have them
  // walk a tree with a section standing somewhere it does not live.
  if (params.has("tf")) {
    const opened = applyTableFocus(root, params);
    if (opened) applied.push(`tf:${opened}`);
  }
  return applied;
}

/**
 * Keep the fragment in step with the document.
 *
 * Every control this touches already fires an event; one delegated
 * listener writes the hash after it. `replaceState` rather than
 * assigning `location.hash`, so investigating a report does not fill
 * the back button with twenty entries - and a plain assignment as the
 * fallback where there is no history object (an export opened as a
 * bare file in some browsers).
 *
 * `UX-647`: the listener is on the document, not on `root` - the rail
 * is the report's sibling (`app.js`) and its links, its collapse-all
 * and its stepper all move this view. Captured from `root` still.
 *
 * `UX-646`: one turn *later*, not on the event, because a `<summary>`
 * flips `open` and an anchor rewrites the fragment after the click
 * that did it. One write per burst - Chrome throttles same-document
 * history ops, and a second write per event spends that budget for
 * nothing. `defer` is the test seam.
 */
export function wireViewState(root, { location: where, history: past,
                                      defer } = {}) {
  const write = () => {
    const query = captureView(root);
    const { anchor } = splitHash(where?.hash ?? "");
    const next = joinHash(anchor, query);
    if ((where?.hash ?? "") === next) return next;
    if (past?.replaceState) past.replaceState(past.state ?? null, "", next || " ");
    else if (where) where.hash = next;
    return next;
  };
  const later = defer ?? ((fn) => setTimeout(fn, 0));
  let queued = false;
  const settle = () => {
    if (queued) return;
    queued = true;
    later(() => { queued = false; write(); });
  };
  const on = root.ownerDocument ?? root;
  for (const name of ["input", "change", "click"]) {
    on.addEventListener?.(name, settle);
  }
  // `toggle` does not bubble: capture is where a root hears one.
  on.addEventListener?.("toggle", settle, true);
  return write;
}

/** The link to hand somebody: this document, at this view. */
export function viewLink(root, where) {
  const base = String(where?.href ?? "").split("#")[0];
  const { anchor } = splitHash(where?.hash ?? "");
  return base + joinHash(anchor, captureView(root));
}

// UX-280: which form the reader last chose, remembered for them alone
// (moved here from `structured.js` at `UX-337`'s ceiling, round 116).
//
// `localStorage` is the right channel and `UX-211` says why: it
// remembers for *me*, on *this* browser, and it is not part of the link
// anybody pastes. An export opened from `file://` may get no storage at
// all, and a page that threw there would lose the report rather than
// the preference - so both sides are guarded and the default is what
// the page did before.
const COPY_FORMAT_KEY = "bga.copy-format";

// `UX-536`, `UX-1189`: what the one page-wide box tells every table's copy control.
export const COPY_FORMAT_MIRROR = "bga:copy-format";

// The box's own state, so a page with no storage still copies what it promises.
let chosen = null;

export function readCopyFormat() {
  if (chosen) return chosen;
  try {
    return safeStorage()?.getItem(COPY_FORMAT_KEY) === "markdown"
      ? "markdown" : "json";
  } catch (error) {
    return "json";
  }
}

export function writeCopyFormat(format) {
  chosen = format;
  try {
    safeStorage()?.setItem(COPY_FORMAT_KEY, format);
  } catch (error) {
    /* a private window, blocked site data, an export from a folder */
  }
}

/** `UX-1189`: one Markdown box for every table's copy, where there was one per table. */
export function copyFormatBox(el) {
  const box = el("input", { type: "checkbox", class: "copy-markdown", id: "bga-copy-markdown" });
  box.checked = readCopyFormat() === "markdown";
  box.addEventListener("change", () => {
    writeCopyFormat(box.checked ? "markdown" : "json");
    document.dispatchEvent(new Event(COPY_FORMAT_MIRROR));
  });
  return el("label", { class: "copy-as" }, box, " Copy tables as Markdown");
}
