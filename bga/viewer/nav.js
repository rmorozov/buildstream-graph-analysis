// UX-199: getting *between* sections.
//
// Field report: *"navigation in html report is quite poor at the moment
// if explored through the browser."* Round 22's inventory agreed
// precisely - no section ids, so nothing to anchor to or link at; no
// table of contents; no collapse; fourteen sections on a real
// `examples/06` capture, in payload key order, navigated by Ctrl-F.
//
// Everything here is *navigation*, never analysis: nothing in this file
// changes a number, hides a finding, or decides what is worth showing.
// A reader who ignores all of it sees exactly the report they saw
// before, in the same order.

const COLLAPSED_KEY = "bga.collapsed";

// UX-209: the rails, in the order a reader moves through them.
// Mirrors `schemas.RAILS`; the schema decides which rail a
// section is in, this decides what order the groups appear.
export const RAILS = ["decide", "act", "prove", "investigate", "raw"];

// UX-286: and the chapters the rail lists, which are the document's
// grouping rather than a second one written here.
// UX-1046: the rail row goes to its chapter; the fold is the document's.
import { chapterBox, revealAndLand } from "./chapters.js";
import { headRow } from "./primitives.js";
import { el } from "./format.js";
import { rowMenu } from "./rows.js";

/** The sections the page actually rendered, in document order. */
export function sections(root) {
  return [...(root.querySelectorAll?.("section[data-section]") ?? [])];
}

// UX-223: the anchor spelling comes from `views.js`, which imports
// nothing - so this edge adds no cycle. UX-216 made a link and its
// target one expression, and the palette must not reintroduce a
// second spelling of it.
// `UX-337`: `elementAnchor` moved to `primitives.js` with the other
// symbols that were making the chapters cyclic. Named directly
// rather than re-exported through `views.js`: a re-export is
// invisible to the export's `_module_order`, which walks `import`
// lines, so the module would never be inlined.

/** `UX-1173`: an address for each fold a section names, so a link to one keeps landing; one id per fold. */
export function nameFolds(section) {
  const folds = [...(section?.querySelectorAll?.("details.map > summary") ?? [])];
  const bare = (fold) => fold.querySelector?.(".map-name")?.textContent ?? fold.textContent;
  const names = folds.map(bare);
  const taken = new Set();
  for (const fold of folds) {
    const target = fold.parentElement ?? fold;
    const name = names.filter((n) => n === bare(fold)).length > 1 ? `${bare(fold)}${rowOf(target)}` : bare(fold);
    const base = `${section.getAttribute("data-section")}--${String(name).trim().toLowerCase().replace(/[^\w]+/g, "-")}`;
    let id = base;
    for (let n = 2; taken.has(id); n += 1) id = `${base}-${n}`;
    taken.add(id);
    if (!target.getAttribute?.("id")) target.setAttribute?.("id", id);
  }
}

/** UX-1173: " · Level 3" for a fold in a record row - its first cell under its header; a map row's key already names the fold. */
function rowOf(fold) {
  const cell = fold.closest?.("td")?.parentElement?.querySelector?.("td");
  const head = cell?.closest?.("table")?.querySelector?.("th");
  return cell && fold.closest("td") !== cell && cell.getAttribute("data-column") !== "key"
    ? ` · ${head?.textContent ?? ""} ${cell.textContent}` : "";
}

export function label(key) {
  return key.replace(/[-_]/g, " ").replace(/^./, (c) => c.toUpperCase());
}

/**
 * `UX-640`: the label a section's own heading gives it, or `null`.
 *
 * `format.js`'s `heading()` needs the schema hint the rail does not
 * carry, so the rendered `h2` is the authority rather than a second
 * name derived from the key. Its **text nodes** are the label: the
 * collapse control, the key span and the JSON toggle are elements, and
 * subtracting their strings instead takes the wrong `cache` out of
 * "…from the cache?" (the task file has the measurement).
 *
 * `null` under `tests/dom_shim.mjs`, which holds a node's text in one
 * string and has no `childNodes` - so the rail falls back there, and
 * this item's guard is a browser guard.
 */
export function headingLabel(section) {
  // UX-1018: a section's own heading is `h3` after `chapters()`
  // promotes it - a selector list reads either, so this runs the same before
  // or after that pass.
  const head = section?.querySelector?.("h2, h3");
  // `UX-4490`: a twin's heading is in its fold's summary, two levels further in than a plain section's.
  let holder = head?.parentElement ?? head?.parentNode;
  for (let step = 0; step < 3 && holder && holder !== section; step += 1) holder = holder.parentElement ?? holder.parentNode;
  if (!head || holder !== section) return null;
  const own = [...(head.childNodes ?? [])]
    .filter((node) => node.nodeType === 3)
    .map((node) => node.textContent ?? "").join("").trim();
  return own || null;
}

/**
 * `UX-648`: the one name for a section, for every list that names it.
 *
 * The rail asked this in `UX-640` and the palette went on asking
 * `label(key)`, so the two lists disagreed with each other as well as
 * with the page. One function, called from both.
 *
 * UX-216: a section that names itself, then `label(key)` - the right
 * default for a schema key and the wrong one for an element uid, which
 * arrives already sanitised into an id.
 */
export function sectionLabel(section, key) {
  return headingLabel(section)
    || section?.getAttribute?.("data-toc-label")
    || label(key);
}

/**
 * Give every section a stable `id`.
 *
 * The schema key, which is already unique within a document - so a
 * link to `#floors` keeps working as the report grows, and can be
 * pasted into an issue.
 */
export function anchor(root) {
  const named = [];
  for (const section of sections(root)) {
    const key = section.getAttribute("data-section");
    if (!key) continue;
    if (!section.getAttribute("id")) section.setAttribute("id", key);
    named.push(key);
  }
  return named;
}

/** Remembered collapse state. Per viewer, per browser; never shared. */
function readCollapsed(storage) {
  try {
    return new Set(JSON.parse(storage?.getItem(COLLAPSED_KEY) ?? "[]"));
  } catch (error) {
    // A private window, cleared site data, or a browser that throws on
    // access. Every section open is the right answer for all of them.
    return new Set();
  }
}

function writeCollapsed(storage, keys) {
  try {
    storage?.setItem(COLLAPSED_KEY, JSON.stringify([...keys]));
  } catch (error) {
    /* not being able to remember is not a reason to stop working */
  }
}

/**
 * Make each section collapsible, and return the controls.
 *
 * Default-open, always: a report that hid itself on first load would
 * answer the navigation complaint by making the document harder to
 * read, not easier.
 *
 * `enclosing` is the fold layer *outside* the sections, as
 * `(open) => …`. `UX-355`: the document folds at two layers now -
 * `UX-347`'s chapters over `UX-199`'s sections - and a control that
 * says "all" and drives one of them is a control whose label is not
 * true. It is injected rather than imported so this module keeps
 * knowing only about sections, and so `all()` is the one place both
 * layers are named.
 */
export function collapsible(root, { document: doc, storage,
                                    enclosing = null } = {}) {
  const collapsed = readCollapsed(storage);
  const toggles = new Map();

  for (const section of sections(root)) {
    const key = section.getAttribute("data-section");
    const heading = section.querySelector?.("h2, h3");  // UX-1018
    // `UX-4655`: the first screen stays open, as its chapter does.
    if (!heading || key === "decision") continue;
    const named = (heading.textContent || key).trim();
    // A finding card names its own; a nested section comes later and names its own over these.
    for (const door of section.querySelectorAll?.(".describe") ?? []) {
      // A record's door inside a pair also names the term it sits under.
      const term = door.closest?.("dd")?.previousElementSibling?.textContent?.trim();
      if (!door.closest("article")) door.setAttribute("aria-label", `What these mean: ${named}${term ? ` › ${term}` : ""}`);
    }
    // `UX-4486`: an element's card is a row, which folds itself.
    if (heading.parentElement?.tagName === "SUMMARY") continue;

    const button = doc.createElement("button");
    button.className = "collapse";
    // UX-536, UX-1155: named for the heading it folds, and its own `?` doors for what they describe.
    button.setAttribute("type", "button");
    button.setAttribute("aria-label", `Fold ${named}`);
    button.setAttribute("aria-expanded", String(!collapsed.has(key)));
    button.setAttribute("data-collapse", key);
    button.textContent = collapsed.has(key) ? "▸" : "▾";
    const apply = (shut) => {
      section.setAttribute("data-collapsed", String(shut));
      button.setAttribute("aria-expanded", String(!shut));
      button.textContent = shut ? "▸" : "▾";
    };
    apply(collapsed.has(key));
    button.addEventListener("click", () => {
      const shut = button.getAttribute("aria-expanded") === "true";
      apply(shut);
      if (shut) collapsed.add(key); else collapsed.delete(key);
      writeCollapsed(storage, collapsed);
    });
    // Not `heading.prepend?.(button) ?? heading.append(button)`: prepend
    // returns undefined, so `??` falls through and the button is added
    // *twice*. Caught by the collapse guard.
    const row = headRow(heading, doc);
    if (typeof row.prepend === "function") row.prepend(button);
    else row.append(button);
    toggles.set(key, apply);
  }

  // `UX-1219`: a history entry carries the section folds.
  const restore = (keys) => {
    collapsed.clear();
    for (const [key, apply] of toggles) {
      apply(keys.includes(key));
      if (keys.includes(key)) collapsed.add(key);
    }
    writeCollapsed(storage, collapsed);
  };
  return {
    keys: [...toggles.keys()],
    shut: () => [...collapsed],
    restore,
    all(shut) {
      // The enclosing layer first when opening, so the sections it
      // holds are on screen by the time they are told to open; and
      // last either way: a card just opened is seated by it (`UX-4620`).
      if (!shut) enclosing?.(true);
      restore(shut ? [...toggles.keys()] : []);
      for (const card of root.querySelectorAll?.("details:is(.element-row, .twin-row, .topic, .rest)") ?? []) card.open = !shut;
      enclosing?.(!shut);
    },
  };
}

/**
 * `UX-4654`: the side list, the page's questions and nothing else.
 *
 * Made from the chapters the page drew, so a question with nothing to say is not in it.
 * A press is navigation: it opens the question and never shuts it.
 * `UX-271` declined a third column for what is under a question; its own page lists that.
 */
export function toc(root, { document: doc } = {}) {
  anchor(root);
  // Once the parts are in their places, so a fold's id carries the section it is drawn in, as a link to it always did.
  for (const section of sections(root)) if (!section.hasAttribute?.("data-element")) nameFolds(section);
  const boxes = [...(root.querySelectorAll?.("section.chapter") ?? [])];
  if (!boxes.length) return null;
  const list = el("ul", { class: "chapters" }, boxes.map((box) => {
    const id = box.getAttribute("data-chapter");
    const button = el("button", { type: "button", class: "toc-chapter-open", "data-toc-chapter": id }, box.getAttribute("aria-label"));
    const row = el("li", { "data-chapter": id }, button);
    button.addEventListener?.("click", () => {
      currentChapter(row);
      const target = chapterBox(root, id);
      if (target) revealAndLand(target);
    });
    return row;
  }));
  const nav = el("nav", { class: "toc", "aria-label": "Questions" }, list);
  currentChapter(list.children[0]);
  return nav;
}

/** The side list as one control, for a page with no room beside the report: choosing a question is a press on its row. */
export function goTo(nav) {
  const rows = [...nav.querySelectorAll("[data-toc-chapter]")];
  const select = el("select", { id: "go-to", name: "go-to", "aria-label": "Go to a question" },
    rows.map((row) => el("option", { value: row.getAttribute("data-toc-chapter") }, row.textContent)));
  select.addEventListener?.("change", () => rows.find((row) => row.getAttribute("data-toc-chapter") === select.value)?.click());
  return select;
}

/** Move the "you are here" mark to `row`, in the list and in the phone's select. */
export function currentChapter(row) {
  if (!row || row.getAttribute?.("data-current")) return;
  for (const other of row.parentElement?.children ?? []) {
    other.removeAttribute("data-current");
    other.querySelector?.("[data-toc-chapter]")?.removeAttribute("aria-current");
  }
  row.setAttribute("data-current", "true");
  row.querySelector?.("[data-toc-chapter]")?.setAttribute("aria-current", "location");
  const select = row.ownerDocument?.getElementById?.("go-to");
  if (select) select.value = row.getAttribute("data-chapter");
}

/** `UX-4654`: what the page can do beside being read, behind one button: `items` are `rowMenu`'s, `more` the nodes under them. */
export function pageMenu(root, nav, { controls, items = [], more = [] }) {
  const all = (shut) => () => {
    controls.all(shut);
    // UX-1178: the question the list names is the top again once the folds' heights are in.
    const at = nav.querySelector?.("[data-current][data-chapter]")?.getAttribute("data-chapter");
    const box = !shut && at ? chapterBox(root, at) : null;
    if (box) revealAndLand(box);
    menu.open = false;
    menu.querySelector("summary").focus?.({ preventScroll: true });
  };
  const menu = rowMenu([...items, { label: "Open everything", run: all(false) }, { label: "Shut everything", run: all(true) }], "this page");
  const list = menu.children[1];
  for (const button of list.children) {
    if (/everything$/.test(button.textContent)) button.setAttribute("data-all", String(button.textContent.startsWith("Shut")));
  }
  const cap = (key) => el("kbd", {}, key);
  list.append(...more, el("p", { class: "toc-keys", "data-step-keys": "[]" }, "Keys: ", cap("/"), " find, ", cap("["), " and ", cap("]"), " step"));
  menu.ownerDocument?.addEventListener?.("pointerdown", (event) => { if (menu.open && !menu.contains(event.target)) menu.open = false; });
  return menu;
}

/**
 * `UX-394`: **a run selector, in the page.**
 *
 * Round 63 ran the capture cycle twice, so the store held two runs of
 * one project while the report was open, and no control in the page
 * reached the other:
 *
 * ```text
 * runs in the store                        2
 * controls in the page reaching another    0
 * ```
 *
 * `bga view` was a single-run window. The tool already speaks about
 * more than one run - `bga compare`, `@prev`, `@last`, the store's own
 * listing - and all of it was CLI vocabulary, so a reader in a browser
 * had to go back to a terminal and re-invoke.
 *
 * **A navigation, not a re-render.** The page reads its payload once
 * at boot (`UX-296` - it parses nothing), so `?run=<stamp>` *is* the
 * state: choosing a run loads that URL, and sending someone the URL
 * sends them the same view of the same run (`UX-211`'s rule).
 *
 * **Absent, not empty** (`UX-388`). An export carries one run's
 * payload and can reach no other, so it renders no selector rather
 * than a control that fails - which is the Falsification's own
 * "what it must not do". The list comes from `store.json`, which only
 * a served page has.
 *
 * The identity is `UX-95`'s: what the run *is* - its stamp, its alias
 * and what it measured - never a directory name.
 */
export function runSelector(nav, store, { document: doc, current = null, many = false,
                                          location: where = null } = {}) {
  const owner = doc ?? nav?.ownerDocument;
  if (!nav || !owner) return null;
  const runs = ((store ?? {}).snapshots ?? []).filter((row) => row?.has_run);
  // One run is not a choice, and no store is not a page with a broken
  // control on it.
  if (runs.length < 2) return null;

  // The URL a stamp opens, written on the control as well as followed
  // by it. A guard cannot watch a navigation - it takes the page the
  // evaluation is running in with it - so the control says where it
  // goes, and the guard loads that URL itself and checks what comes
  // back. Two halves of one claim, and neither is the other's proof.
  const urlFor = (stamp) => `?run=${encodeURIComponent(stamp)}`;

  const box = owner.createElement("p");
  box.className = "run-picker";
  const label = owner.createElement("label");
  label.textContent = "Run: ";
  label.setAttribute("for", "bga-run");
  const select = owner.createElement("select");
  select.id = "bga-run";
  select.name = "run";
  select.setAttribute("aria-label", "Which run this report is of");
  for (const row of runs) {
    const option = owner.createElement("option");
    option.value = row.stamp;
    option.setAttribute("data-run-url", urlFor(row.stamp));
    // `UX-95`: what the run is. The alias a reader already types at a
    // terminal, then what it measured - never the directory name.
    const seconds = Number(row.total_duration_us);
    option.textContent = row.stamp
      + (row.alias ? ` (${row.alias})` : "")
      + (Number.isFinite(seconds) ? ` \u2014 ${(seconds / 1e6).toFixed(1)}s` : "");
    if (row.stamp === current) option.selected = true;
    select.append(option);
  }
  const go = (stamp) => {
    const target = where ?? owner.defaultView?.location ?? null;
    if (!target || !stamp) return;
    // The hash travels: a reader switching runs is usually looking at
    // one section and wants the same section of the other.
    target.assign(`${urlFor(stamp)}${target.hash || ""}`);
  };
  select.addEventListener("change", () => go(select.value));
  label.append(select);
  box.append(label);

  // The two neighbours, one click each. `@prev` and `@last` are the
  // aliases the store already publishes, so the page offers what the
  // terminal offers rather than inventing a second vocabulary.
  const at = runs.findIndex((row) => row.stamp === current);
  const jump = (text, stamp, name) => {
    if (!stamp || stamp === current) return;
    const button = owner.createElement("button");
    button.setAttribute("type", "button");
    button.setAttribute("data-run-jump", name);
    button.setAttribute("data-run", stamp);
    button.setAttribute("data-run-url", urlFor(stamp));
    button.textContent = text;
    button.addEventListener("click", () => go(stamp));
    box.append(button);
  };
  jump("\u2190 Previous run", at > 0 ? runs[at - 1].stamp : null, "previous");
  jump("Latest run", runs[runs.length - 1].stamp, "latest");

  // `UX-528`: the menu is the last `STORE_WINDOW` runs, so the rest of
  // the store needs a door. A typed stamp is the same `?run=` the menu
  // follows - the server refuses one it does not have, which is the
  // answer a reader who mistyped needs.
  const held = Number(store?.count);
  if (Number.isFinite(held) && held > runs.length) {
    const other = owner.createElement("input");
    other.setAttribute("type", "text");
    other.setAttribute("data-run-typed", "true");
    other.setAttribute("aria-label", "Open a run by its stamp");
    other.setAttribute("placeholder", "or a run id\u2026");
    other.setAttribute("title",
      `The menu lists the last ${runs.length} of ${held}; type any stamp `
      + `\`bga snapshot --list\` prints to open it`);
    other.addEventListener("keydown", (event) => {
      if (event.key === "Enter") go(other.value.trim());
    });
    other.addEventListener("change", () => go(other.value.trim()));
    box.append(other);
  }

  // The page over all of them, where the server says it has one.
  if (many) box.append(el("a", { href: "many.html" }, "All builds, side by side"));
  nav.append(box);
  return { node: box, select, go };
}

/** `UX-393`, `UX-4654`: `[` and `]` step through the questions in the list's order; a step past an end stops there. */
export function stepper(root, nav, { document: doc } = {}) {
  const owner = doc ?? root?.ownerDocument;
  if (!nav || !owner) return null;
  const step = (by) => {
    const rows = [...nav.querySelectorAll("li[data-chapter]")];
    const at = rows.findIndex((row) => row.hasAttribute("data-current"));
    const row = rows[Math.max(0, Math.min(rows.length - 1, at + by))];
    row?.querySelector("[data-toc-chapter]").click?.();
    return row ?? null;
  };
  // Not while the reader is typing.
  owner.addEventListener?.("keydown", (event) => {
    if ((event.key !== "[" && event.key !== "]") || event.metaKey || event.ctrlKey || event.altKey
        || /^(INPUT|TEXTAREA|SELECT)$/.test(event.target?.tagName ?? "")) return;
    event.preventDefault?.();
    step(event.key === "]" ? 1 : -1);
  });
  return { next: () => step(1), previous: () => step(-1) };
}

/**
 * `UX-399`: the list says where the reader is.
 *
 * `data-current` is on one question: the last one that has started above the reading line, or the one
 * a link landed on. Returns the observer, or null where the platform has none.
 */
export function scrollspy(root, nav, { observer } = {}) {
  const Observer = observer ?? (typeof IntersectionObserver === "function" ? IntersectionObserver : null);
  const targets = [...(root.querySelectorAll?.("section.chapter") ?? [])];
  if (!Observer || !nav || !targets.length) return null;
  const view = root.ownerDocument?.defaultView;
  const visible = new Set();
  const READING_LINE = 0.15;
  const here = (on) => {
    const line = (view?.innerHeight ?? 900) * READING_LINE;
    const top = (box) => box.getBoundingClientRect?.().top ?? 0;
    // `UX-4490`: a one-line question ends above the line, so the one a link landed on is here by its place under the header.
    const landed = Math.min(line, parseFloat(view?.getComputedStyle?.(on[0]).scrollMarginTop) || line);
    return on.find((box) => landed < line && Math.abs(top(box) - landed) <= 2) ?? on.filter((box) => top(box) <= line).pop() ?? on[0];
  };
  const atFoot = () => {
    const page = root.ownerDocument?.documentElement;
    return page && view && page.scrollHeight - view.innerHeight - view.scrollY <= 1;
  };
  // `UX-4499`: near the foot the page ends before what was pressed reaches the line, so the address says where "here" is.
  const named = () => {
    const id = view?.location?.hash?.slice(1).split("~")[0];
    return id ? targets.find((box) => box.id === id || box.querySelector(`[id="${CSS.escape(id)}"]`)) : null;
  };
  const mark = () => {
    const on = targets.filter((box) => visible.has(box));
    if (!on.length) return;
    const pressed = atFoot() ? named() : null;
    const id = (on.includes(pressed) ? pressed : here(on)).getAttribute("data-chapter");
    currentChapter(nav.querySelector(`li[data-chapter="${id}"]`));
  };
  // Already there: nothing scrolls, so no observer speaks.
  nav.addEventListener?.("click", (event) => {
    if (event.target?.closest?.("[data-toc-chapter]")) setTimeout(() => { if (atFoot()) mark(); }, 0);
  });
  const watch = new Observer((entries) => {
    for (const entry of entries) visible[entry.isIntersecting ? "add" : "delete"](entry.target);
    mark();
  }, { threshold: 0 });
  // A zero-height root on the reading line: a question's edge crossing it moves the mark while the set on screen stays the same.
  const pct = READING_LINE * 100;
  const line = new Observer(mark, { rootMargin: `-${pct}% 0px -${100 - pct}% 0px` });
  for (const box of targets) {
    watch.observe(box);
    line.observe(box);
  }
  return watch;
}

/**
 * Type-ahead over section names and element uids.
 *
 * Navigation, not analysis: it scrolls to something the page already
 * shows. It never filters the report, and it never asks the server
 * anything - `UX-205` is where finding things *inside* a section
 * lives.
 */
export function jumpTargets(root, payload, uids = []) {
  // `UX-648`: the same label authority the rail asks, so rail, palette
  // and heading carry one string per section.
  const targets = anchor(root).map((key) => [key, root.querySelector?.(`[data-section="${key}"]`)])
    .filter(([, section]) => !section?.hasAttribute?.("data-element"))
    .map(([key, section]) => ({ kind: "section", key, text: sectionLabel(section, key) }));
  // `UX-4654`: and the page's own questions, ahead of the ones under them.
  targets.unshift(...[...(root.querySelectorAll?.("section.chapter") ?? [])]
    .map((box) => ({ kind: "section", key: box.getAttribute("id"), text: box.getAttribute("aria-label") })));
  const next = root.querySelector?.("#decision-next");
  if (next) targets.push({ kind: "section", key: "decision-next", text: next.getAttribute("aria-label") });
  // `UX-1177`: and every fold that has a name, by it and the row it is in.
  const folds = [];
  for (const fold of root.querySelectorAll?.("details.map[id] > summary") ?? []) {
    const own = fold.parentElement;
    // Not one in an element's card, nor one in a row an element's name or a time is all that tells apart.
    const first = own.closest("td")?.parentElement.querySelector("td")?.getAttribute("data-column") ?? "";
    if (own.closest("section[data-element]") || /identity|uid|_us$/.test(first)) continue;
    const name = (fold.querySelector(".map-name") ?? fold).textContent.trim(), row = rowOf(own);
    folds.push([{ kind: "section", key: own.getAttribute("id"), text: name.endsWith(row) ? name : name + row }, own.closest("section")]);
  }
  // Two cells of one table whose folds read alike have no name to be found by.
  targets.push(...folds.filter(([one, at]) => folds.filter(([two, there]) => there === at && two.text === one.text).length === 1).map(([one]) => one));
  // `UX-289`: and every named view of a table, which the answer picks as its reader would.
  for (const option of root.querySelectorAll?.("select.preset-view option") ?? []) {
    const select = option.closest("select"), section = select.closest("section[data-section]");
    if (!option.value || !section) continue;
    targets.push({ kind: "section", key: section.getAttribute("id"), text: option.textContent, pick: () => {
      select.value = option.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
    } });
  }

  const seen = new Set();
  for (const node of root.querySelectorAll?.("[data-element]") ?? []) {
    const uid = node.getAttribute("data-element");
    if (uid && !seen.has(uid)) {
      seen.add(uid);
      targets.push({ kind: "element", key: uid, text: uid });
    }
  }
  // `UX-1179`: every element, mounted or not.
  for (const finding of [...payload?.findings ?? [], { elements: uids }]) {
    for (const uid of finding.elements ?? []) {
      if (!seen.has(uid)) {
        seen.add(uid);
        targets.push({ kind: "element", key: uid, text: uid });
      }
    }
  }
  // `UX-1186`: from the payload; the DOM mounts one page.
  const binaries = new Set();
  // `UX-1225`: a binary's place is the table keyed by it alone, ahead of a pair table that also holds it.
  const alone = (table) => table.getAttribute("data-keyed-by") === "binary";
  for (const table of [...root.querySelectorAll?.("table[data-keyed-by]") ?? []].sort((a, b) => alone(b) - alone(a))) {
    if (!table.getAttribute("data-keyed-by").split(" ").includes("binary")) continue;
    const key = table.getAttribute("data-table");
    const section = table.closest?.("section[data-section]")?.getAttribute("data-section") ?? key;
    const value = payload?.[key];
    const names = Array.isArray(value) ? value.map((row) => row?.binary) : Object.keys(value ?? {});
    for (const name of names) {
      if (typeof name !== "string" || binaries.has(name)) continue;
      binaries.add(name);
      targets.push({ kind: "binary", key: name, text: name, section });
    }
  }
  return targets;
}

export function matches(targets, query, limit = 8) {
  const needle = String(query ?? "").trim().toLowerCase();
  if (!needle) return [];
  return targets
    .filter((t) => t.text.toLowerCase().includes(needle))
    .slice(0, limit);
}

// UX-223: the jump box, as an index over what the page can already do.
//
// `wireJumpBox` searched section names and element uids and scrolled to
// the hit. Useful, and by the time a reader has typed `openssl` the page
// knows six things they might want to do with it and offers one.
//
// Every row below is a link or a control that exists elsewhere in the
// page. This is an index over affordances, not a new capability - which
// is why it is cheap, and why it must not grow into one. No fuzzy
// matching, no ranking heuristic, no search index: substring matching
// over a list the page already holds is what this is.

/** The published numbers for one element, or `null`. Never computed.
 *
 * Named for the palette rather than generically: `views.js` has an
 * `elementFacts` of its own since UX-216, and the export flattens every
 * module into one scope - so a second declaration of that name is a
 * `SyntaxError` in the shipped page, which is UX-199's defect exactly.
 */
export function paletteFacts(payload, uid) {
  const detail = (payload?.critical_path_detail ?? [])
    .find((row) => row.element_uid === uid);
  const durations = payload?.elements?.element_durations ?? {};
  const action = (payload?.headline?.top_actions ?? [])
    .find((row) => row.element_uid === uid);
  const duration = detail?.duration_us ?? durations[uid] ?? null;
  if (duration === null && !action) return null;
  return {
    duration_us: duration,
    share_of_path: detail?.share_of_path ?? null,
    saving_us: action?.saving_us ?? null,
  };
}

/** What the box offers for one query: elements by the time they took, the longest first, then questions, then programs. */
export function paletteResults(targets, query, payload) {
  const of = (kind) => matches(targets.filter((one) => one.kind === kind), query, Infinity);
  const elements = of("element").map((hit) => ({ ...hit, facts: paletteFacts(payload, hit.key) }))
    .sort((a, b) => (b.facts?.duration_us ?? -1) - (a.facts?.duration_us ?? -1));
  const sections = of("section"), binaries = of("binary");
  return { elements: elements.slice(0, 6), sections: sections.slice(0, 4), binaries: binaries.slice(0, 4),
           found: { elements: elements.length, sections: sections.length, binaries: binaries.length } };
}
