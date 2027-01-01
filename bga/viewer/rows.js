// `UX-4651`: the shapes every part of the page is drawn in - a question's row, a bar, a list of bars, a fix, a menu.
// Values arrive formatted and shares arrive as shares: nothing here reads a payload or works a number out.
import { el } from "./format.js";

const mark = (grade) => (grade ? el("span", { class: "grade", "data-grade": grade, role: "img", "aria-label": `${grade}:` }) : null);

/**
 * One question of the page: `{ id, question, answer, grade?, menu?, body }`, shut until it is asked for.
 *
 * A section with the shape `foldAnswers` gives a drawn block, so the outline, the rail, a link and paper read both alike.
 * `body` is a node, a list of them, or a function that makes them the first time the row opens.
 */
export function row({ id, question, answer, grade = null, menu = null, body = null }) {
  const fold = el("details", { class: "twin-row answer-row", "data-fold": "twin" },
    el("summary", {}, el("h3", {}, question), " ", el("span", { class: "section-answer", "data-role": "section-answer" }, mark(grade), answer)));
  if (typeof body === "function") {
    fold.setAttribute("data-unread", "");
    fold.addEventListener?.("toggle", () => fill(fold));
    FILLERS.set(fold, body);
  } else fold.append(...[body].flat().filter(Boolean));
  // Its heading is at its level already: `chapters` promotes the blocks drawn an `h2`.
  return el("section", { "data-section": id, id, "data-rail": question, "data-severity": grade, "data-heading-promoted": "true" }, fold, menu?.length ? rowMenu(menu, question) : null);
}

const FILLERS = new WeakMap();

function fill(fold) {
  const body = FILLERS.get(fold);
  if (!body) return;
  FILLERS.delete(fold);
  fold.removeAttribute("data-unread");
  // What stands in the row already, a finding's card, comes after its drawing.
  fold.children[0].after(...[body()].flat().filter(Boolean));
}

/** Make the bodies under `root` that nobody has opened yet: before paper, before everything is opened, before a link lands in one. */
export function fillRows(root) {
  for (const fold of root.querySelectorAll?.("details[data-unread]") ?? []) fill(fold);
}

/** The rest of the bodies once the page has drawn, so the browser's own search and paper meet them all. */
export function fillWhenIdle(root) {
  globalThis.addEventListener?.("beforeprint", () => fillRows(root));
  (globalThis.requestIdleCallback ?? ((go) => go()))(() => fillRows(root));
}

/** What a row can do beside opening: `[{ label, copy? | run? }]` behind one button. */
export function rowMenu(items, of) {
  const list = el("div", { class: "menu-list" }, items.map(({ label, copy, run }) => {
    const button = copy === undefined ? el("button", { type: "button" }, label) : copyText(label, copy);
    if (run) button.addEventListener?.("click", run);
    return button;
  }));
  const menu = el("details", { class: "row-menu", "data-fold": "menu" }, el("summary", { "aria-label": `More on: ${of}` }, "\u22ef"), list);
  menu.addEventListener?.("focusout", (event) => { if (event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false; });
  menu.addEventListener?.("keydown", (event) => {
    if (event.key !== "Escape" || !menu.open) return;
    event.stopPropagation();
    menu.open = false;
    menu.querySelector("summary").focus();
  });
  return menu;
}

/** A button that copies `text` and says that it did; where the browser refuses, the text stands beside it, selected. */
export function copyText(label, text, of = null) {
  const button = el("button", { type: "button", class: "copy-text", "data-copy": text, "aria-label": of ? `${label}: ${of}` : null }, label);
  let shown = null;
  button.addEventListener?.("click", async () => {
    let wrote = false;
    try { wrote = globalThis.navigator?.clipboard?.writeText?.(text); await wrote; } catch { wrote = false; }
    if (!wrote) {
      if (!shown?.isConnected) button.after?.(shown = el("code", { class: "copy-by-hand" }, text));
      globalThis.getSelection?.()?.selectAllChildren(shown);
    }
    button.textContent = wrote ? "Copied" : "Copy the text";
    setTimeout(() => { button.textContent = label; }, 1500);
  });
  return button;
}

/** A bar: `segments` are `{ from, to, tone }`, shares of the track from 0 to 1; `tone` is time, rest, warn or bad. */
export function track(segments, name = null) {
  return el("span", { class: "track", role: name ? "img" : null, "aria-label": name, "aria-hidden": name ? null : "true" }, segments.map(({ from = 0, to, tone = "time" }) => {
    const part = el("span", { "data-tone": tone });
    part.style?.setProperty?.("--from", String(from));
    part.style?.setProperty?.("--w", String(Math.max(0, to - from)));
    return part;
  }));
}

/** One line with a mark per measurement, and a line at its middle: `marks` are `{ at, label }`, `at` and `middle` shares of the line. */
export function dots(marks, { middle = null, name }) {
  const place = (node, at) => { node.style?.setProperty?.("--at", String(at)); return node; };
  return el("span", { class: "dots", role: "img", "aria-label": name },
    marks.map(({ at, label }) => place(el("span", { class: "dot", title: label }), at)),
    middle === null ? null : place(el("span", { class: "dots-middle" }), middle));
}

/** One line of a list of bars: a name, its bar (or the `drawing` given for it), its value and one thing beside it. */
export function barRow({ label, note: said = null, segments, drawing = null, value, aside = null }) {
  return el("li", { class: "bar-line" },
    el("span", { class: "bar-name" }, label, said ? el("small", {}, " ", said) : null), drawing ?? track(segments),
    el("span", { class: "bar-value" }, value), aside === null ? null : el("span", { class: "bar-aside" }, aside));
}

//: `UX-4661`: how many more lines one press adds, the step the tables take too.
const STEP = 60;

/** Bars, the first `shown` in sight and the rest `STEP` a press; `head` names the columns `[name, value, aside]`. */
export function barList(rows, { shown = 8, more = null, head = null } = {}) {
  const lines = rows.map((one) => (one.nodeType ? one : barRow(one)));
  const list = el("ul", { class: "bar-lines" }, lines.slice(0, shown));
  const named = head && el("div", { class: "bar-line bar-head", "aria-hidden": "true" }, el("span", {}, head[0]), el("span"), el("span", {}, head[1]), el("span", {}, head[2] ?? ""));
  if (lines.length <= shown) return el("div", {}, named, list);
  const button = el("button", { type: "button", class: "more-lines", "data-noun": "rows" });
  let drawn = shown;
  const offer = () => {
    if (drawn >= lines.length) return button.remove();
    button.setAttribute("data-folded", String(lines.length - drawn));
    button.textContent = lines.length - drawn > STEP ? `Show ${STEP} more of ${lines.length}` : more ?? `Show all ${lines.length}`;
  };
  button.addEventListener?.("click", () => {
    const first = lines[drawn];
    list.append(...lines.slice(drawn, drawn += STEP));
    offer();
    first.querySelector("a, button")?.focus();
  });
  offer();
  return el("div", {}, named, list, button);
}

/** One fix: a tick to count it, what to fix and why, the bar of what it saves, the saving, the length after it, and its command, as text or as its own button. */
export function fixRow({ check = null, name, why, segments = null, saves, then = null, copy = null }) {
  return el("li", { class: "fix-line" }, el("span", {}, check), el("span", { class: "fix-name" }, name, why ? el("small", {}, why) : null),
    segments ? track(segments) : el("span"), el("span", { class: "fix-saves" }, saves), el("span", { class: "fix-then" }, then),
    copy?.nodeType || typeof copy !== "string" ? copy ?? el("span") : copyText("Copy", copy, typeof name === "string" ? name : name?.textContent));
}

/** One choice of a few, as buttons in a row: `options` are `[value, label]`. */
export function views(options, chosen, onPick, name = "Show") {
  const seat = el("div", { class: "views", role: "group", "aria-label": name });
  const press = (value) => {
    for (const button of seat.children) button.setAttribute("aria-pressed", String(button.getAttribute("data-view") === value));
  };
  seat.append(...options.map(([value, label]) => {
    const button = el("button", { type: "button", "data-view": value }, label);
    button.addEventListener?.("click", () => { press(value); onPick(value); });
    return button;
  }));
  press(chosen);
  return seat;
}

/** A key to a drawing: the colour's `tone` and what it is. */
export const key = (tone, text) => el("span", { class: "key" }, el("span", { class: "key-mark", "data-tone": tone, "aria-hidden": "true" }), text);

/** A sentence under a drawing: what it leaves out, or how it was counted. */
export const note = (...said) => el("p", { class: "note" }, ...said);
