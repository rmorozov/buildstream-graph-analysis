// `UX-4651`: what a column is and how a small value reads inside a cell; the tables that hold them are in `structured.js`.
import { BARE_KEY, COLUMNS, KEY_PATH, QUANTITY, UNDRAWN, childNode, dataKeyed, el, guessQuantity, hintsOf, quantity, quantityFor, readerLabel, title } from "./format.js";
import { plainValue } from "./primitives.js";

export function columnSpecs(hint, rows, node) {
  const declared = hint[COLUMNS];
  const present = (key) => rows.some((r) => key in (r ?? {}));
  const drawable = (c) => present(c.key) || (c.or && present(c.or));
  const itemNode = node?.items;
  const fallback = () => [...new Set(rows.flatMap((r) => Object.keys(r ?? {})))]
    .filter((key) => !hint[UNDRAWN]?.includes(key))
    .map((key) => ({ key }));
  const specs = declared && declared.length
    ? declared.map((c) => (typeof c === "string" ? { key: c } : { ...c }))
              .filter(drawable)
    : fallback();
  return specs.map((spec) => {
    const child = childNode(itemNode, spec.key);
    const quantityName = spec.quantity ?? hintsOf(child)[QUANTITY]
      ?? guessQuantity(spec.key);
    return {
      ...spec,
      title: spec.title ?? title(spec.key, quantityName),
      quantity: quantityName,
      // Numeric-ness is declared by carrying a quantity, or observed
      // only when nothing declared anything.
      numeric: quantityName
        ? true : rows.some((r) => typeof r?.[spec.key] === "number"),
      sortable: spec.sortable !== false,
      description: spec.description ?? hintsOf(child).description ?? null,
    };
  });
}

// UX-267: how a nested value is drawn, chosen by its measured shape.
//
// Every object and every array that was not an array-of-objects used to
// render as `<details><summary>object</summary><pre>{raw JSON}</pre>`.
// One branch, four complaints: a summary that says `object` so a reader
// clicks each one to find out what it is, a wall of `JSON.stringify`
// behind it, arrays read as JSON, and nothing searchable or bounded.
//
// Measured on a served 44-element run: 34 such cells, 32,393 characters
// of `<pre>`, the largest 8,191 - and `elements.blast_radius` scales to
// ~224,000 characters at 1,202 elements behind a label saying `object`.
//
// **The rule is width, not depth.** The document is 7 levels deep and
// three nodes live at level 7; the mass is at 3-4 and the pain is the
// level-2 maps with one key per element (Direction 12).
//
// **The fold is not the defect.** A spike replaced folds with tables
// and took the document from 13.8 screens to 35.5; row-bounding got it
// to 32.3 and a bounded height to 20.8. Keeping the fold and labelling
// it `Blast radius · 44 entries` gives zero raw JSON at 14.9.
export const OBJECT_INLINE_FIELDS = 4;

export const ARRAY_INLINE_ITEMS = 6;

// `UX-277`: how far the rule recurses *inside a cell*.
//
// The rule is width, not depth - but that governs which of the three
// renderings a value gets, not how many tables may nest inside one
// another. A table cell holding a table holding a table is three sets
// of column headers and three sets of tools for one value, and the
// document this page renders is seven levels deep.
//
// Two is where it stops: a cell may hold a table, and that table's
// cells may hold one more. Past that the value is folded as text -
// still labelled, still bounded, still one click from the whole thing,
// which is what `renderText` already does for a long string.
export const CELL_NEST_LIMIT = 2;

// `UX-1029` (styleguide §3k): `boundedList`'s paging step - a reveal
// mounts at most this many names besides the head and tail it keeps,
// whatever number of times it is pressed.
export const REVEAL_STEP = 60;

/** `{k: v}` as one line - no click, because there is nothing to hide. */
export function inlineObject(value, node) {
  const parts = [];
  for (const [name, member] of Object.entries(value)) {
    const kind = quantityFor(childNode(node, name), name);
    parts.push(el("span", { class: "pair" },
      el("span", { class: "pair-key", "data-key": name },
        `${readerLabel(title(name, kind, dataKeyed(node, name)))} `),
      el("span", { class: typeof member === "number" ? "num" : null,
                   "data-raw": member === null ? "" : String(member) },
         typeof member === "number" ? quantity(member, kind) : plainValue(member))));
  }
  return el("span", { class: "inline-object" }, ...parts);
}

// UX-269: a long value is truncated; a long *sentence* is not.
//
// Measured per field on a 44-element run:
//
//   678 chars  findings[].copy_text
//   572 chars  floors.capacity_model_note
//   393 chars  findings[].copy_text
//   293 chars  attribution_hints.resource_wait_us
//
// Two families that want opposite treatment. `copy_text` is a
// paragraph meant to be copied whole (`UX-224`) - truncating the cell
// is right, truncating what the button yields would break it.
// `capacity_model_note` and the `attribution_hints` strings are
// *explanations*: long because they are careful, and hiding them by
// default is how a reader stops seeing the caveat on a number.
//
// So a flat character cap is the wrong instrument, and the split is
// declared rather than sniffed.
export const CELL_TEXT_CAP = 160;

export const EXPLANATIONS = {
  capacity_model_note: "the caveat on the capacity numbers - hiding it "
    + "by default is how a reader stops seeing it",
  resource_wait_us: "attribution_hints prose: it explains what the "
    + "number does and does not include",
  note: "a field named `note` is an explanation by construction",
  sentence: "UX-220's published sentence for a number - the whole "
    + "point is that the reader sees it without asking",
};

export function isExplanation(name) {
  return Object.prototype.hasOwnProperty.call(EXPLANATIONS, name)
    || name.endsWith("_note") || name.endsWith("_sentence");
}

/**
 * `UX-1141`: a map table's key column names a declared record member
 * by its title, never its key; a data-keyed map's names are data.
 */
export function memberTitle(column, raw, node) {
  // `UX-4660`: a step names the published field it follows from.
  if (BARE_KEY.test(raw) && hintsOf(childNode(node, column))[KEY_PATH]) return title(raw);
  if (column !== "key" || !node || !BARE_KEY.test(raw)) return null;
  if (readerLabel(raw) !== raw || dataKeyed(node, raw)) return null;
  return title(raw, quantityFor(childNode(node, raw), raw));
}
