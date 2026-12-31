/**
 * UX-337: the element object - one element, everything known about it.
 *
 * Split out of `views.js`, which was 2,531 lines and where every edit
 * paid a long read. The cut is the chapter rule `views.js` already
 * carried as a comment; what was *derived* rather than assumed is that
 * the chapters are acyclic once `primitives.js` exists, and that this
 * chapter needs exactly three symbols from the one above it.
 *
 * This is a **move**. No rendering behaviour changed with it, and the
 * exported page is asserted byte-for-byte and section-for-section
 * against a capture taken before the split - because `UX-199` is on
 * file for exactly this inlining shipping a report that threw
 * `ReferenceError` in `boot()` and rendered empty for several rounds.
 */
import { identify, labelFor, shellLine } from "./controls.js";
import { CARD_ROW, elementsDrawn, ownBody, plural } from "./tables.js";
import { COLUMNS, READER_LABELS, TERMS, attachBlockDoor, childNode, describedTerm, el, findingLink, hintsOf,
         quantity, title } from "./format.js";
import { buildTable, filterSection } from "./structured.js";
import { elementStandsOut, programRows } from "./pairs.js";
import { joinHash } from "./viewstate.js";
import {
  SVG, svg, duration, mib, bar, OVERVIEW_SHOWN, elementAnchor, plainValue,
} from "./primitives.js";
import {
  SCALE, GRADE_ANNOTATION, GRADE_EXHIBIT, exhibitAxis, exhibitTwin,
  nameDrawing, titled, valueRoute,
} from "./drawings.js";
// The three the derivation named, and the whole of what this chapter
// takes from the one above it. `UX-650` adds the fourth: the tag a
// page-built section declares its reader with, owned there because
// `views.js` inlines above this file (`dev_js_deps.py --order`).
import { declareReaders, renderBand, verdictMarker,
         verdictMarkers } from "./views.js";
import { sectionLabel } from "./nav.js";
import { isOpen } from "./chapters.js";

// -------------------------------------------------- the element object
//
// UX-216. An element uid appears in findings, the critical path, three
// signals tables, the blast tree, the top actions and (since UX-215)
// the two-plane join. A reader who wants "everything about core.bst"
// reads six sections and joins them by hand.
//
// And UX-208 shipped the affordance for exactly this and pointed it at
// nothing: every row's Inspect anchored at `#element-<uid>`, an id
// nothing in the page ever set. Measured on examples/06 before this
// landed: 19 links, 11 distinct targets, 11 of 11 unresolvable. This
// is what they land on, which is why the fix and the object are one
// change rather than two.
//
// Deliberately a *section*, not a drawer. Overlay machinery is the one
// part of this page that would not survive an export opened from a
// downloads folder, a print, `filter: grayscale`, or a pasted anchor -
// and a section is linkable, printable, collapsible and foldable by
// machinery that already exists.

// How many element sections a report renders. The set below is already
// bounded by the analysis (a path, a top-N, a findings list), but a
// 4,000-element report can still produce a long path, and UX-187's rule
// is that an elision names its own count.
export const ELEMENTS_SHOWN = 24;
/** `UX-2933`: how many of those cards paper takes. */
export const ELEMENTS_PRINTED = 5;


/**
 * The uid an anchor was spelled from, or `null`.
 *
 * `elementAnchor` is lossy - `layer00/mod051.bst` and
 * `layer00-mod051-bst` sanitise alike - so the way back is to ask which
 * uid the payload names that spells to this anchor, rather than to try
 * to invert the spelling. Every uid the run has is a key of
 * `element_durations`, with the other element-keyed maps as the
 * fallback for a run that carries no durations.
 */
export function uidForAnchor(payload, id) {
  if (!id || !String(id).startsWith("element-")) return null;
  const seen = new Set();
  const maps = ["elements.element_durations", "elements.blast_radius",
                "elements.criticality_probability",
                "leaf_analysis.leaves_detail"];
  for (const path of maps) {
    const map = path.split(".").reduce((node, key) => node?.[key], payload);
    for (const uid of Object.keys(map ?? {})) {
      if (seen.has(uid)) continue;
      seen.add(uid);
      if (elementAnchor(uid) === id) return uid;
    }
  }
  return null;
}

/**
 * Everything the payload says about each element it discusses.
 *
 * Published fields only, and no arithmetic: a value that is not in the
 * document does not appear here. The order is the report's own ranking
 * - top actions first, then the path, then the horizon - so the
 * sections a reader meets first are the ones the decision named.
 */
/**
 * UX-227: walk a published path, the same grammar `bga/provenance.py`
 * resolves.
 *
 * Dotted keys, `[i]` for a list index, `[key=value]` for the one list
 * entry matching it. Two implementations of one grammar is a risk, and
 * the guard takes it seriously: it resolves every path this page emits
 * through *both* and compares, so a divergence is a failing test rather
 * than a wrong number in a tooltip.
 */
export function resolvePath(document, path) {
  let node = document;
  // Scanned rather than split on ".": element uids contain dots, so
  // `[element_uid=core.bst]` is nonsense the moment the separator is
  // taken literally. `bga/provenance.py` had the same bug and this
  // page is what found it.
  for (const segment of pathSegments(String(path))) {
    if (typeof segment === "string") {
      if (node === null || typeof node !== "object" || !(segment in node)) {
        return undefined;
      }
      node = node[segment];
    } else if (segment.bracket !== undefined) {
      // One bracket, two containers: a list takes it as an index, an
      // object as a key. Maps keyed by element uid are why - a uid
      // contains dots, so the dotted form cannot address one.
      if (Array.isArray(node)) node = node[Number(segment.bracket)];
      else if (node && typeof node === "object") node = node[segment.bracket];
      else return undefined;
    } else {
      if (!Array.isArray(node)) return undefined;
      node = node.find((entry) => entry
        && String(entry[segment.key]) === segment.value);
    }
    if (node === undefined) return undefined;
  }
  return node;
}

function pathSegments(path) {
  const segments = [];
  let name = "", inside = null;
  for (const char of path) {
    if (inside === null && char === ".") {
      if (name) segments.push(name);
      name = "";
    } else if (inside === null && char === "[") {
      if (name) segments.push(name);
      name = ""; inside = "";
    } else if (inside !== null && char === "]") {
      const equals = inside.indexOf("=");
      segments.push(equals === -1
        ? { bracket: inside }
        : { key: inside.slice(0, equals), value: inside.slice(equals + 1) });
      inside = null;
    } else if (inside !== null) {
      inside += char;
    } else {
      name += char;
    }
  }
  if (name) segments.push(name);
  return segments;
}

/**
 * `UX-356`: the join's advice and its nested evidence, onto a record.
 *
 * `recommendations[].text` is the sentence the analyzer wrote for this
 * reader - *"holds 44% of the critical path … remove `notparallel` /
 * raise its job count before touching its sources"* - and the page
 * rendered its `severity` and dropped it. Twenty-three of them on
 * `macro_micro`, reaching no node outside the embedded payload. §1b's
 * second clause: where the payload publishes prose written for this
 * reader, the page prints the prose.
 */
function joinDetail(record, entry) {
  // The wait covers the processes it was read for, so it stands beside their CPU and no other.
  record.queue = { ran: entry.runq_cpu_us, waited: entry.runq_us, of: entry.runq_measured, not: entry.runq_unmeasured };
  for (const advice of entry.recommendations ?? []) {
    if (!advice?.text) continue;
    record.advice.push({
      id: advice.id ?? "",
      severity: String(advice.severity ?? "info").toLowerCase(),
      text: (advice.note ?? advice.text).replace(/^and /i, "").replace(/^./, (c) => c.toUpperCase()),
      path: `element_join[element=${entry.element}].recommendations`,
    });
  }
  record.advice.sort(byGrade); // `UX-4621`: a card starts with what is wrong.
  for (const [key, label, fields] of JOIN_EVIDENCE) {
    const held = entry[key];
    if (!held) continue;
    const rows = [];
    const already = new Set();
    for (const [field, name, kind] of fields) {
      const value = held[field];
      if (value === null || value === undefined || value === "") continue;
      // `UX-349`'s rule, inside a block: a value identical to one
      // already in it is a fact about the block, not a second row.
      // `worst_redundancy.example_cmd` is the case - it equals
      // `signature` unless the normalisation changed something, and
      // where it does differ it is the concrete command and worth its
      // line.
      if (already.has(String(value))) continue;
      already.add(String(value));
      rows.push({ label: name, value, kind, field,
                  path: `element_join[element=${entry.element}].${key}.${field}` });
    }
    if (rows.length) record.evidence.push({ key, label, rows });
  }
  // The two lists the join publishes as bare strings. Not a table:
  // they are names, and `UX-302`'s mapping says a short scalar array
  // is an inline list.
  for (const [key, label] of [["native_findings", "Plane 2 flagged"],
                              ["unused_dependencies", "Depends on, unused"]]) {
    const held = entry[key];
    if (Array.isArray(held) && held.length) {
      record.lists.push({ key, label, items: held.map(String) });
    }
  }
}

const coresOf = (payload) => payload?.run_instance?.host_manifest?.cpu_count ?? null;
const GRADES = ["critical", "high", "medium", "low", "info"];
const byGrade = (one, two) => GRADES.indexOf(one.severity) - GRADES.indexOf(two.severity);
export function elementFacts(payload) {
  const facts = new Map();
  const touch = (uid) => {
    if (!uid) return null;
    if (!facts.has(uid)) {
      facts.set(uid, { element: uid, rows: [], findings: [], entering: [],
                       advice: [], evidence: [], lists: [], binaries: [] });
    }
    return facts.get(uid);
  };

  // Where each fact comes from, declared rather than repeated: the
  // published array, the key that names the element in it, and the
  // fields worth showing with the quantity each is in. Adding a field
  // is a line here, and no new code.
  for (const [array, idKey, fields] of SOURCES) {
    const rows = array.split(".").reduce((node, key) => node?.[key], payload);
    for (const entry of rows ?? []) {
      if (entry[idKey] === undefined) continue;   // a builders action names no element
      const record = facts.has(entry[idKey]) || array !== "element_join"
        ? touch(entry[idKey]) : null;      // the join follows, never leads
      if (!record) continue;
      for (const [field, label, kind, help] of fields) {
        const value = entry[field];
        if (value !== null && value !== undefined) {
          // UX-227: and *where it came from*, as a path a reader (or a
          // guard) can walk back into the payload. Built from the
          // source declaration rather than written per field, so a new
          // entry in SOURCES is still one line.
          record.rows.push({
            label: label ?? title(field, kind), value, kind, field, help,
            path: `${array}[${idKey}=${entry[idKey]}].${field}`,
          });
        }
      }
      if (Array.isArray(entry.entering) && entry.entering.length) {
        record.entering = entry.entering;
      }
      if (array === "element_join") joinDetail(record, entry);
    }
  }
  for (const finding of payload?.findings ?? []) {
    for (const uid of finding.elements ?? []) {
      const record = facts.get(uid);
      if (record) record.findings.push(finding);
    }
  }
  for (const row of payload?.binary_cost ?? []) facts.get(row.element)?.binaries.push(row);
  for (const record of facts.values()) record.cores = coresOf(payload);
  return facts;
}


// UX-278: what the payload knows about an element the ranked sources
// above never mention.
//
// `SOURCES` is the report's own ranking - what the decision named, the
// path, the horizon - so it covers the elements the report *discusses*.
// A reader who clicks Inspect on a choke point, a leaf, or row 900 of
// the element table is asking about an element the ranking never
// reached. Measured on the 1,202-element run before this landed: 24
// detail blocks for 1,202 elements, and two Inspect anchors that
// resolved to nothing at all.
//
// These are the element-keyed maps every run carries. Declared the same
// way `SOURCES` is - published path, field, label, quantity - so adding
// one is a line and no new code, and nothing here derives: a value that
// is not in the document does not appear.
// UX-1226: a null label is the Elements column's title, one name per field.
const ELEMENT_MAPS = [
  ["elements.element_durations", null, null, "duration_us"],
  ["elements.slack", null, null, "duration_us"],
  ["elements.downstream_count", null, null, "count"],
  ["elements.rebuild_count", null, null, "count"],
  ["elements.unweighted_depth", null, null, "count"],
  ["elements.blast_radius", "weighted_duration_us", null, "duration_us"],
  ["elements.blast_radius", "risk_score", null, "count"],
  ["elements.blast_radius", "element_kind", null, null],
  ["elements.blast_radius", "is_leaf", null, null],
  ["elements.criticality_probability", "probability", null, "share"],
  ["elements.criticality_probability", "observed_critical", null, null],
  ["elements.duration_variability", "coefficient_of_variation",
   "Duration spread", "ratio"],
  ["elements.duration_variability", "samples", "Runs measured", "count"],
  ["leaf_analysis.leaves_detail", "deferral_risk", null, null],
  ["leaf_analysis.leaves_detail", "is_potentially_deferrable", null, null],
];

// `UX-829`: `ELEMENT_MAPS`'s list-valued cousin - `fan_in[uid].direct`
// is capped-and-sorted names, not a scalar, so it renders through
// `record.lists` (§3c: no table cell survives forty names).
const ELEMENT_LIST_MAPS = [
  ["elements.fan_in", "direct", "Depends on", "direct_count"],
  // UX-1187: its mirror, and the count past the 40 names.
  ["elements.fan_in", "dependents", "Blocks", "dependent_count"],
];
const FAN_IN_LISTS = new Set(ELEMENT_LIST_MAPS.map(([, field]) => field));

/**
 * One element's record, whether or not the report's ranking reached it.
 *
 * Returns a record with no rows when the run says nothing about this
 * element - which is a different answer from "there is no such
 * element", and the section built from it says so rather than being
 * absent.
 */
// `lists` plus each `ELEMENT_LIST_MAPS` list it does not hold; a new array, so a cached record is untouched.
function listsFor(payload, uid, lists) {
  const out = [...lists], held = new Set(lists.map((l) => l.key));
  for (const [path, field, label, count] of ELEMENT_LIST_MAPS) {
    const map = path.split(".").reduce((node, key) => node?.[key], payload);
    // `UX-1214`: `direct` is whole; a card names 40.
    const items = map?.[uid]?.[field]?.slice?.(0, 40);
    if (!Array.isArray(items) || !items.length || held.has(field)) continue;
    held.add(field);
    out.push({ key: field, label, items: items.map(String), more: (map[uid][count] ?? 0) - items.length });
  }
  return out;
}

/**
 * `UX-369`: every element uid this payload knows, sorted.
 *
 * **The whole population, not `elementFacts`.** The first draft read
 * the facts map, and measuring the synthetic 1,202-element run gave a
 * picker with 26 entries beside a sentence reading "26 in this run":
 * `elementFacts` is built from the *published top-N arrays*, so it
 * knows the elements the report chose to talk about. That is the right
 * population for the element sections and the wrong one for a query
 * picker, whose whole purpose is reaching an element the report did
 * **not** rank - and it is `UX-366`'s defect committed again one
 * control over.
 *
 * `elements.element_durations` is the run's full element list, so it
 * leads; the facts map is unioned in so an element named only by a
 * finding is still reachable. Sorted, because this one is read as an
 * alphabet by someone hunting a name.
 */
export function elementUids(payload) {
  const uids = new Set(
    Object.keys(payload?.elements?.element_durations ?? {}));
  for (const uid of elementFacts(payload).keys()) uids.add(uid);
  return [...uids].filter(Boolean).sort();
}

/**
 * `UX-382`: **the one resolved element record.** Both shapes of the
 * entity, joined on the one key, for every element - which is what a
 * new view asks for instead of discovering where its columns live.
 *
 * The entity has two shapes and `analyze/v5` publishes both: six maps
 * under `elements`, keyed by uid, on every capture; and a wide
 * `element_join` row, present only where Plane 2 supplied a report.
 * `SOURCES` above reads the ranked arrays including the join;
 * `ELEMENT_MAPS` reads the column maps.
 *
 * This function used to return the `SOURCES` record when the report's
 * ranking had reached an element and build from the maps only when it
 * had not - so **no element ever had both**. Measured on the synthetic
 * 1,202-element run before this landed: a ranked element's record
 * carried one field and an unranked one carried ten, so the report's
 * own top twenty-six elements were the ones the page knew least about,
 * and no record on either run could answer "at depth 3, on the
 * critical path, and peaked above a gigabyte".
 *
 * The maps are merged **under** the ranked rows, and a field already
 * present is not written twice - the ranked arrays are the report's
 * own framing of a value and win where both name one. `blast_radius`
 * is the single name in both shapes and is dropped from the join's
 * `SOURCES` line rather than deduplicated here: it is an int where the
 * map's is a record, and the same number `elements.rebuild_count`
 * already carries.
 */
export function elementFactsFor(payload, uid) {
  const known = elementFacts(payload).get(uid);
  const record = known ?? { element: uid, rows: [], findings: [],
                            entering: [], advice: [], evidence: [],
                            lists: [], onDemand: true, cores: coresOf(payload),
                            binaries: (payload?.binary_cost ?? []).filter((row) => row.element === uid) };
  record.rows.push(...mapRows(payload, uid, new Set(record.rows.map((row) => row.field))));
  record.lists = listsFor(payload, uid, record.lists);
  if (known) return record;
  for (const finding of payload?.findings ?? []) {
    if ((finding.elements ?? []).includes(uid)) record.findings.push(finding);
  }
  return record;
}

// `ELEMENT_MAPS`'s rows for `uid`, skipping a field `held` already names.
function mapRows(payload, uid, held) {
  const rows = [];
  for (const [path, field, label, kind] of ELEMENT_MAPS) {
    const map = path.split(".").reduce((node, key) => node?.[key], payload);
    const entry = map?.[uid];
    if (entry === null || entry === undefined) continue;
    const value = field === null ? entry : entry?.[field];
    if (value === null || value === undefined) continue;
    const name = field ?? path.split(".").pop();
    if (held.has(name)) continue;
    held.add(name);
    rows.push({
      label: label ?? title(name, kind), value, kind, field: name,
      // The same walk-back grammar `UX-227` established, and a uid
      // contains dots - so the bracket form, which `resolvePath` reads
      // as a key on an object.
      path: `${path}[${uid}]${field === null ? "" : `.${field}`}`,
    });
  }
  return rows;
}

/**
 * The detail section for `uid`, built on demand if the cap excluded it.
 *
 * Idempotent: an element that already has a section keeps the one it
 * has, so following the same anchor twice is not two blocks. Appended
 * at the end of the report, where every other element section is.
 */
export function ensureElementSection(payload, root, uid, options = {}) {
  if (!uid || !root) return null;
  const id = elementAnchor(uid);
  const existing = root.querySelector?.(`[data-section="${id}"]`)
    ?? root.querySelector?.(`#${id}`);
  if (existing) return existing;
  const { investigate = null, quantity: format = (v) => String(v),
          bounded = null } = options;
  const record = elementFactsFor(payload, uid);
  const places = new Set();
  for (const [named, key] of elementsDrawn(root)) if (named === uid) places.add(key);
  const section = elementSection({ ...record, said: elementStandsOut(payload).get(uid) }, places, investigate, format, bounded);
  section.setAttribute("data-on-demand", "true");
  if (!record.rows.length && !record.findings.length) {
    // UX-278 item 2: an anchor that resolves to a block saying the run
    // knows nothing about this element, rather than to nothing at all.
    const note = document.createElement("p");
    note.className = "muted";
    note.setAttribute("data-empty-element", uid);
    note.textContent =
      "This run names this element but records no measurements for it.";
    cardBody(section).append(note);
  }
  cardBody(section).open = true;
  root.append(section);
  return section;
}

// The report's own ranking decides the order: what the decision named
// first, then the path, then the horizon. `element_join` (UX-215) is
// last and never introduces an element - it is the Plane 2 half of
// elements Plane 1 already put in play, which is what lets the section
// answer "compute-bound, or badly built".
const SOURCES = [
  ["headline.top_actions", "element_uid", [
    ["saving_us", "Worth fixing", "duration_us"],
    ["downstream_count", null, "count"]]],
  ["critical_path_detail", "element_uid", [
    ["share_of_path", null, "share"],
    ["duration_us", null, "duration_us"],
    ["realizable_saving_us", "Fixing it saves", "duration_us"],
    ["element_kind", null, null]]],
  ["optimization_horizon", "element_uid", [
    ["makespan_after_us", null, "duration_us"]]],
  ["latent_heavies", "element_uid", [
    ["duration_us", null, "duration_us"]]],
  ["element_join", "element", [
    ["cores_busy", null, "ratio"],
    ["requested_jobs", null, "count"],
    ["peak_rss_bytes", null, "bytes"],
    // `UX-382`: `blast_radius` was here and is gone. The join's field
    // is an int where `elements.blast_radius[uid]` is a record - it is
    // that record's own `rebuild_count`, denormalised so the join
    // table can sort on it, and `elements.rebuild_count` publishes
    // the same number. Two rows
    // labelled "Blast radius" in one record, one a count and one a
    // duration, is what merging the shapes made visible.
    // `UX-356`: two scalars the projection dropped. `cpu_coverage` is
    // the caveat on `cores_busy` beside it - a low coverage makes that
    // number a sample rather than a measurement - and `saving_share`
    // is `potential_saving_us` as a share of the run, which is the
    // form the decision ranks in.
    ["cpu_coverage", TERMS.cpu_coverage, "share"],
    ["saving_share", "Worth, as a share of the run", "share"],
    // `UX-383`: the quantity beside `cores_busy`'s rate, and `UX-379`'s
    // three pressure axes. `cores_busy` says an element was busy and
    // this says what that cost; the three below say *why* it was slow
    // when it was not busy - it read from the disk, it faulted, or the
    // run queue kept taking its turn away.
    //
    // Summed over the element's processes, unlike `peak_rss_bytes`
    // above, which is a maximum. Each field's own schema sentence says
    // which it is, because that is the door a reader opens before
    // adding two of them.
    ["cpu_us", "CPU burned", "duration_us"],
    ["fuse_cpu_us", null, "duration_us",
      "Not part of CPU burned. Grows with the files the sandbox opens and writes."],
    ["runq_us", "Waited for a free core", "duration_us"],
    ["read_bytes", "Read from disk", "bytes"],
    ["major_faults", "Major faults", "count"],
    ["involuntary_switches", "Preempted", "count"],
    // `UX-681`: what `Depends on, unused` is a list *of*. The count
    // beside it is `assessed_dependencies`, and a share with no
    // denominator in view is the reason that list has been a number
    // without a scale since `UX-407`.
    ["dependency_read_share", "Dependencies read", "share"]]],
];

// `UX-356` (styleguide §1b): the join's **nested** evidence, declared
// the same way its scalars are.
//
// `app.js`'s `DRAWN_ELSEWHERE` said `element_join` was "merged into the
// one element table", and the merge kept four of twenty-eight fields.
// Thirteen reached no rendered node at all - among them the three
// objects below, which are the Plane 2 half of *why* an element is
// slow: which binary took the CPU, which one ran alone, and what work
// was repeated. A projection is allowed; a projection that does not
// say what it dropped is not (§1b).
//
// Adding a field is a line here, exactly as it is in `SOURCES`.
const JOIN_EVIDENCE = [
  ["dominant_binary", "Dominant binary", [
    ["binary", "Binary", null],
    ["count", "Processes", "count"],
    ["cpu_us", "CPU time", "duration_us"],
    ["wall_us", "Wall-clock", "duration_us"],
    ["cpu_share", "Share of this element's CPU", "share"]]],
  ["serial_binary", "Ran one process at a time", [
    ["binary", "Binary", null],
    ["cpu_us", "CPU time", "duration_us"],
    ["wall_us", "Wall-clock", "duration_us"]]],
  ["worst_redundancy", "Repeated work", [
    ["signature", "Command", null],
    // Only where it differs from the signature - which is exactly
    // where the normalisation did something (`cmTC_<id>` against
    // `cmTC_0df0f`), and the concrete one is then the command a reader
    // can go and look for. Where they are identical it is the same
    // string twice, which `UX-349` calls a fact about the block rather
    // than a row; `joinDetail` drops it there.
    ["example_cmd", "One occurrence", null],
    ["occurrence_count", "Times run", "count"],
    ["total_duration_us", "Cost, all occurrences", "duration_us"],
    ["max_element_duration_us", "Worst single element", "duration_us"],
    ["worst_element", "Worst element", null]]],
];
const CLAIMED_BY = { dominant_binary: "cpu-concentration", serial_binary: "serialization-point" };

/**
 * One section per element the report discusses.
 *
 * `where` is the cross-reference and it is read off the *rendered
 * document* rather than from the payload: whatever else the page drew
 * with a `data-element`, the section links back to the part of the page
 * that drew it. So a section added later joins this list with no edit
 * here - the property `UX-193` bought for the sections themselves.
 */
export function renderElementSections(payload, root, options = {}) {
  const { investigate = null, quantity: format = (v) => String(v),
          bounded = null } = options;
  const said = elementStandsOut(payload);
  const facts = elementFacts(payload);
  if (!facts.size) return [];

  const places = new Map();
  for (const [uid, key, owner] of elementsDrawn(root)) {
    if (!facts.has(uid)) continue;
    if (!places.has(uid)) places.set(uid, new Map());
    // `UX-1152`: the link reads the section's own title, the one the rail shows.
    places.get(uid).set(key, sectionLabel(owner, key));
  }

  const sections = [];
  const all = [...facts.values()];
  for (const record of all.slice(0, ELEMENTS_SHOWN)) {
    // UX-1200: a ranked card lists what it blocks and depends on, as the on-demand card does.
    // UX-1267: and the map rows the on-demand card shows, folded.
    const maps = mapRows(payload, record.element, new Set(record.rows.map((row) => row.field)));
    sections.push(elementSection({ ...record, maps, said: said.get(record.element), lists: listsFor(payload, record.element, record.lists) },
                                 places.get(record.element),
                                 investigate, format, bounded));
  }
  // `UX-2933`: paper takes the first cards and says how many the page holds besides.
  const held = sections.slice(ELEMENTS_PRINTED);
  for (const section of held) section.setAttribute("data-print", "held");
  if (held.length) {
    sections[ELEMENTS_PRINTED - 1].append(el("p", { class: "muted print-only", "data-print-held": String(held.length) },
      `${plural(held.length, "more element card")} on the page, not printed.`));
  }
  return sections;
}

const shown = (row, format) => (typeof row.value === "number" ? format(row.value, row.kind) : plainValue(row.value));
// An element's rows as one `dl.pairs`; a Plane 2 row carries its `data-path`. A row with `help` is
// described as any pair is, the block owning the `?` door (`UX-1021`).
//: How many programs a card draws.
const PROGRAMS_SHOWN = 4;
// `UX-4621`: the figures a reader decides by, first in the fold.
const KEY_FIGURES = ["share_of_path", "saving_us", "makespan_after_us", "cores_busy", "cpu_us", "peak_rss_bytes", "rebuild_count",
  "slack", "weighted_duration_us", "downstream_count", "unweighted_depth"];
function pairList(rows, format) {
  const doors = [];
  const list = el("dl", { class: "pairs" }, rows.flatMap((row) => {
    const said = row.help ? describedTerm(row.field, row.help) : null;
    if (said) doors.push(said.describe);
    return [said?.term ?? el("dt", {}, row.label),
      el("dd", { "data-field": row.field, "data-raw": String(row.value), "data-path": row.path,
                 class: typeof row.value === "number" ? "num" : "" }, shown(row, format), said?.describe)];
  }));
  const door = attachBlockDoor(list, doors);
  return door ? [door, list] : [list];
}

// `bounded(key, items)` (UX-1037): §1's folded list or table past the
// table bound, else null - injected, so this chapter imports no `structured.js`.
function elementSection(record, places, investigate, format, bounded = null) {
  const uid = record.element;
  const section = document.createElement("section");
  // `UX-199`'s invariant is that a section's id *is* its key, and this
  // one is the sanitised spelling because a dot in an id is legal and
  // awkward in a selector - so the key is the sanitised spelling too,
  // rather than the two being nearly the same and drifting.
  section.setAttribute("data-section", elementAnchor(uid));
  section.setAttribute("data-element", uid);
  // The id UX-208's anchors have been pointing at since round 23.
  section.setAttribute("id", elementAnchor(uid));
  // ...and the uid is what the contents should say, not the sanitised
  // key mechanically de-hyphenated into "Element core bst".
  section.setAttribute("data-toc-label", uid);
  section.setAttribute("data-rail", "investigate");

  const heading = document.createElement("h2");
  heading.textContent = uid;
  section.append(heading);
  // `UX-650`: **unmapped, deliberately.** R2 owns *one* element and the
  // page cannot tell which, so declaring R2 here promotes all eleven -
  // which is promoting none, and spends `UX-305`'s budget on a quarter
  // of the document. The reader reaches their own through the links
  // `UX-216` put on every uid.

  // UX-222 and UX-225: the two controls that act on *this* element.
  // Plain buttons carrying the element and the intent - `app.js` wires
  // one delegated listener at the root, so a control added to a view
  // later needs no second handler.
  const controls = el("p", { class: "element-controls", "data-role": "element-controls" });
  // `UX-534`: born unpressed (`UX-228`); UX-1155: named for the element it acts on.
  const press = (text, attrs) => controls.append(el("button", {
    type: "button", ...attrs, "aria-pressed": "false", "aria-label": `${text}: ${uid}` }, text));
  press("Focus", { class: "focus-this", "data-focus-element": uid });
  for (const mark of ELEMENT_MARKS) {
    press(ELEMENT_MARK_LABELS[mark],
          { class: "mark-this", "data-mark-element": uid, "data-mark-value": mark });
  }
  // `UX-356` (§1b): the sentence the analyzer wrote for this reader,
  // above the evidence it rests on and above the findings that name
  // the element. It is the finished advice, so it reads at the grade
  // `headline.top_actions` does rather than behind a fold.
  // `UX-4632`: a wait for a core and the program that took the CPU are drawn below, so neither is a line of advice too.
  const figures = [...record.rows, ...record.maps ?? []].filter((one, at, all) => one.field !== "element_durations"
    && all.findIndex((two) => two.field === one.field) === at);
  const read = (field) => figures.find((one) => one.field === field)?.value;
  const { ran, waited, of, not } = record.queue ?? {}, split = ran > 0 && typeof waited === "number";
  const programs = record.binaries.filter((row) => row.cpu_us > 0).sort((one, two) => two.cpu_us - one.cpu_us);
  const drawn = new Set([split && "starved-for-a-core", programs.length && "cpu-concentration"]);
  const advice = (record.advice ?? []).filter((one) => !drawn.has(one.id));
  const advised = bounded?.("recommendations", advice.map(({ severity, text }) => ({ severity, text })));
  if (advised) section.append(advised);
  for (const one of advised ? [] : advice) {
    section.append(el("p", { class: "advice", "data-severity": one.severity, "data-advice": one.id, "data-path": one.path },
      el("span", { class: "badge" }, title(one.severity)), ` ${one.text}`));
  }
  if (split) {
    const full = record.advice?.find((one) => one.id === "starved-for-a-core");
    const bar = el("div", { class: "split", "aria-hidden": "true" }, el("span"), el("span"));
    [...bar.children].forEach((part, at) => { part.style.flexGrow = String([ran, waited][at]); });
    section.append(el("p", { "data-role": "ran-and-waited", "data-advice": full?.id, "data-severity": full?.severity },
      `${not > 0 ? `${format(of, "count")} of its ${format(of + not, "count")} processes` : "Its processes"} ran for ${format(ran, "duration_us")} of CPU and waited ${format(waited, "duration_us")} for a free core.`
      + (full ? " It needs less CPU work or more cores, not another recipe." : "")),
    bar, el("p", { class: "split-ends muted", "aria-hidden": "true" }, el("span", {}, "ran"), el("span", {}, "waited")));
  }
  // UX-1183: its costliest programs; the rest is `binary_cost` filtered to it, in the link and on a press.
  if (programs.length) {
    const top = programs.slice(0, PROGRAMS_SHOWN), more = record.binaries.length - top.length;
    const only = new URLSearchParams({ "f.binary_cost": `element:${uid}` });
    const rest = more > 0 ? el("a", { href: joinHash("binary_cost", only.toString()) }, `+${more} more`) : null;
    rest?.addEventListener?.("click", () => filterSection(document, "binary_cost", only.get("f.binary_cost")));
    section.append(el("div", { "data-role": "what-ran" }, el("p", {}, el("strong", {}, "What ran")),
      programRows(top, (row) => row.cpu_share, (row) => plural(row.calls, "run")), rest && el("p", { class: "muted", "data-more": more }, rest)));
  }

  // `UX-4632`: what a reader places it by, on one line; every figure is in the fold.
  const cores = read("cores_busy"), peak = read("peak_rss_bytes"), slack = read("slack"), after = read("downstream_count");
  const said = [read("share_of_path") > 0 ? `${format(read("share_of_path"), "share")} of the critical path` : slack > 0 ? `${format(slack, "duration_us")} of slack` : null,
    typeof cores !== "number" || advice.some((one) => one.id === "below-granted-width") ? null : record.cores ? `${cores.toFixed(1)} of ${plural(record.cores, "core")} busy` : `${cores.toFixed(1)} cores busy`,
    peak > 0 ? `${format(peak, "bytes")} at its largest` : null,
    after > 0 && !programs.length ? `${plural(after, "element")} downstream` : null].filter(Boolean);
  const named = record.findings.length;
  const inFindings = named ? el("a", { href: `#${elementAnchor(uid)}`, "data-role": "in-findings" }, `in ${plural(named, "finding")}`) : null;
  if (said.length || named) section.append(el("p", { class: "facts muted" }, said.join(" \u00b7 "), said.length && named ? " \u00b7 " : null, inFindings));
  section.append(controls);

  // `UX-1156`: a block whose every pair, as shown, an earlier one shows is a clause on its label.
  const pairs = (block) => block.rows.map((row) => `${row.label}=${shown(row, format)}`);
  const blocks = [];
  for (const block of record.evidence ?? []) {
    const prior = blocks.find((had) => pairs(block).every((pair) => pairs(had).includes(pair)));
    if (prior) {
      prior.label += `, ${block.label.toLowerCase()}`;
      prior.key += ` ${block.key}`;
    } else blocks.push({ ...block });
  }
  // `UX-1163`: a label the card's advice states is not said again.
  const claims = new Set([...drawn, ...advice.map((one) => one.id)]);
  const inOrder = [...KEY_FIGURES.map((field) => figures.find((one) => one.field === field)).filter(Boolean), ...figures.filter((one) => !KEY_FIGURES.includes(one.field))];
  const rows = blocks.reduce((total, block) => total + block.rows.length, inOrder.length);
  const all = rows ? el("details", { "data-fold": "element-maps", "data-levels": "1", "data-rows": rows },
    el("summary", {}, `All figures \u00b7 1 level, ${plural(rows, "row")}`), ...inOrder.length ? pairList(inOrder, format) : [],
    ...blocks.flatMap((block) => [block.key.split(" ").every((key) => claims.has(CLAIMED_BY[key])) ? null
      : el("p", { class: "muted", "data-evidence": block.key }, block.label), ...pairList(block.rows, format)])) : null;

  // `UX-1156`: named and linked; the finding's sentence is drawn once, on its own card.
  const ties = named ? [el("p", { class: "finding-ref muted" }, "Findings: ", record.findings.flatMap((finding, at) => [at ? " \u00b7 " : null, findingLink(finding)]))] : [];
  // `UX-302`'s mapping: a short scalar array is an inline list, not a
  // table and not a `<pre>`.
  for (const named of record.lists ?? []) {
    const line = el("p", { class: "muted", "data-list": named.key }, `${named.label}: `);
    const folded = bounded?.(named.key, named.items);
    ties.push(line);
    if (folded) ties.push(folded);
    // `UX-1159`: a Plane 2 flag reads as its phrase; a name stays copyable; UX-1200: a fan_in uid is a link.
    else line.append(...named.items.flatMap((item) => [", ", FAN_IN_LISTS.has(named.key)
      ? el("a", { href: `#${elementAnchor(item)}`, "data-raw": item }, item)
      : el(READER_LABELS[item] ? "span" : "code", { "data-raw": item }, READER_LABELS[item] ?? item)]).slice(1));
    if (!(named.more > 0)) continue;
    // `UX-1214`: the rest, each one, is the element table filtered.
    const up = named.key === "direct";
    const query = `${up ? "blocks" : "depends_on"}:${uid}`;
    const text = `+${named.more.toLocaleString("en-US")} more`;
    const rest = el("a", { href: joinHash("elements", new URLSearchParams({ "f.elements": query }).toString()),
      "data-more": named.more, "aria-label": `${text}: all ${(named.more + named.items.length).toLocaleString("en-US")} `
        + `${uid} ${up ? "depends on" : "blocks"}, in Elements` }, text);
    rest.addEventListener?.("click", () => {
      const view = document.querySelector?.('select.preset-view[data-table="elements"]');
      if (view?.selectedIndex) { view.selectedIndex = 0; view.dispatchEvent(new Event("change")); }
      // Focus follows the reader to the box that holds the filter just written.
      const box = filterSection(document, "elements", query);
      // UX-1229: a touch keyboard would cover the rows, so a coarse pointer focuses the heading.
      const head = globalThis.matchMedia?.("(pointer: coarse)").matches ? document.getElementById("elements")?.querySelector("h2, h3") : null;
      head?.setAttribute("tabindex", "-1");
      (head || box)?.focus({ preventScroll: true });
    });
    line.append(", ", rest);
  }

  if (record.entering.length) {
    const enters = document.createElement("p");
    enters.className = "muted";
    enters.setAttribute("data-entering", record.entering.join(","));
    const folded = bounded?.("entering", record.entering);
    enters.textContent = `Fixing this puts ${folded
      ? plural(record.entering.length, "element")
      : record.entering.join(", ")} on the critical path.`;
    ties.push(enters);
    if (folded) ties.push(folded);
  }

  // `What ran` is `binary_cost`'s rows for this element; "Also in" does not name it twice.
  const where = [...(places ?? [])].filter((place) => !(programs.length && [place].flat()[0] === "binary_cost"));
  if (where.length) {
    const named = where.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
    ties.push(el("p", { class: "where muted" }, "Also in: ",
      named.flatMap(([key, name], at) => [el("a", { href: `#${key}`, "data-where": key }, name),
                                      at < named.length - 1 ? " · " : ""])));
  }

  // `UX-4621`: what it is tied to, and where else the report names it, behind one press.
  if (ties.length) {
    const lines = ties.filter((node) => node.tagName === "P").length;
    const fold = el("details", { "data-fold": "element-ties", "data-levels": "1", "data-rows": lines }, el("summary", {}, `Connections \u00b7 ${lines}`), ...ties);
    section.append(fold);
    inFindings?.addEventListener?.("click", (event) => { event.preventDefault(); fold.open = true; fold.querySelector("a")?.focus(); });
  }
  if (all) section.append(all);

  if (investigate) {
    const button = investigate(uid);
    if (button) section.append(button);
  }
  // `UX-4486` (§3n): a card is a row - what the element took and what stands out - and its body opens.
  const took = record.rows.find((one) => one.field === "duration_us") ?? record.maps?.find((one) => one.field === "element_durations");
  const [, ...body] = [...section.children];
  const card = el("details", { class: "element-row", "data-fold": "element" }, el("summary", {}, heading,
    el("span", { class: "took num" }, took ? shown(took, format) : null),
    el("span", { class: "why muted" }, record.said ?? null)), ...body);
  section.append(card);
  return section;
}

/** `UX-4486`: where a card's own content goes. */
export const cardBody = (section) => [...(section?.children ?? [])].find((node) => node.className === "element-row") ?? section;

const cardsOf = (root) => [...(root?.querySelectorAll?.("section[data-element]") ?? [])]
  .filter((section) => cardBody(section) !== section);

const PLACE = new WeakMap();
let placed = 0;
/**
 * `UX-4620`: an open card stands under its own row of the element table; one whose row
 * is not drawn, after the table. A shut card is out of sight and find still reaches it.
 * `home` takes every card out of the table, before a view redraws it.
 */
export function seatCards(root, home = false) {
  for (const section of cardsOf(root)) if (!PLACE.has(section)) PLACE.set(section, placed += 1);
  const table = root?.querySelector?.('#elements table[data-table="elements"]');
  const body = ownBody(table);
  const drawn = new Map(ownBody(table) ? [...body.children].filter((tr) => tr.hasAttribute("data-element"))
    .map((tr) => [tr.getAttribute("data-element"), tr]) : []);
  const chapter = root?.querySelector?.('section.chapter[data-chapter="elements"]');
  for (const section of cardsOf(root)) {
    const open = Boolean(cardBody(section).open);
    const row = open && !home ? drawn.get(section.getAttribute("data-element")) : null;
    let seat = section.parentNode?.parentNode?.className === CARD_ROW ? section.parentNode.parentNode : null;
    if (row) {
      seat ??= el("tr", { class: CARD_ROW }, el("td", { colSpan: row.children.length }));
      if (row.nextElementSibling !== seat) row.after(seat);
      if (section.parentNode !== seat.children[0]) seat.children[0].append(section);
      section.removeAttribute("hidden");
      continue;
    }
    if (seat) {
      // Back where it stood among the cards on the shelf, so Focus and back leaves the page as it was.
      const shelf = cardsOf(root).filter((one) => one.parentNode?.parentNode?.className !== CARD_ROW);
      const next = shelf.find((one) => PLACE.get(one) > PLACE.get(section));
      if (next) next.parentNode.insertBefore(section, next);
      else if (shelf.length) shelf.at(-1).after(section);
      else (chapter ?? root).append(section);
      seat.remove();
    }
    if (open && isOpen(chapter)) section.removeAttribute("hidden");
    else section.setAttribute("hidden", "until-found");
  }
  const up = new Set(cardsOf(root).filter((section) => cardBody(section).open).map((section) => section.getAttribute("data-element")));
  for (const [uid, tr] of drawn) {
    const link = tr.querySelector("a.inspect");
    link?.setAttribute("aria-expanded", String(up.has(uid)));
    if (link) link.textContent = up.has(uid) ? "\u25be" : "\u25b8";
  }
}

/** `UX-4620`: a press on an element's name in the element table opens it there and shuts it again, and moves nothing else. The row, or null. */
export function pressedRow(event) {
  const cell = event.target?.closest?.('#elements table[data-table="elements"] > tbody > tr[data-element] > td[data-column="element"]');
  // A name past 160 characters is a fold with a press of its own.
  const own = event.target?.closest?.("details, button, input, select, a:not(.inspect)");
  return !cell || cell.contains(own) || event.ctrlKey || event.metaKey || event.shiftKey || String(globalThis.getSelection?.() ?? "") ? null : cell.parentNode;
}

/** The row an open card stands under, which is where a link to it lands. */
export const seatOf = (section) => (section?.parentNode?.parentNode?.className === CARD_ROW
  ? section.parentNode.parentNode.previousElementSibling : null);

// UX-225's vocabulary, spelled here so `views.js` keeps importing
// nothing. A guard asserts it is the same closed set `focus.js`
// declares, so the two cannot drift apart in silence.
export const ELEMENT_MARKS = ["working", "done", "aside"];
export const ELEMENT_MARK_LABELS = {
  working: "Working", done: "Done", aside: "Set aside",
};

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

// UX-219: the horizon, drawn.
//
// `optimization_horizon` has carried the whole answer, per step,
// since long before this: the saving, the makespan that remains, and -
// the part a table hides - which elements *enter* the critical path once
// that step is taken. That is the honest reason the savings stop adding
// up, and it is what makes this a plan rather than a sum.
//
// Every width is one published `makespan_after_us` over one published
// total. Nothing here adds savings together or projects anything: if the
// payload publishes three steps, the plan has three rows.
/**
 * UX-230: choose the fixes, and see the projected build.
 *
 * The interaction R8 brings to a prioritisation meeting, under the
 * review's own warning: **this must not pretend to simulate.** A page
 * that summed per-element savings would be wrong the moment two fixes
 * share a chain, and `UX-219` measured exactly that on the golden
 * fixture. So:
 *
 * - A **prefix of the published sequence** is already answered by the
 *   payload: `optimization_horizon[i].makespan_after_us` is the
 *   makespan after the first `i+1` fixes, published. That subset is
 *   read, not computed.
 * - **Any other subset** goes to the server, which calls the same
 *   `bga.whatif.project` the CLI does - the transport `bga blast`
 *   established. The page adds nothing.
 * - **Offline** (an export, `file://`) there is no server, so the
 *   command that answers it is shown instead of a control that cannot.
 *   `UX-199`'s honesty shape for the blast box, applied again.
 *
 * There is no third path. A subset the page cannot read and cannot ask
 * about renders the question, never a guess.
 */
export function renderHorizon(payload, ask = null, options = {}) {
  const steps = payload?.optimization_horizon ?? [];
  const total = payload?.total_duration_us;
  // `UX-2931`: the chain's plan in its own order, then a ranked fix it does not hold.
  const ranked = (payload?.headline?.top_actions ?? []).map((action) => action?.element_uid).filter(Boolean);
  const plan = steps.map((step) => step.element_uid);
  const choices = [...new Set([...plan, ...ranked])];
  if (!choices.length || !total) return null;
  const run = options.run ?? "RUN";

  // `UX-4624`: the plan of "What to fix first", which `renderDecision` seats; the address it had still lands on it.
  const section = el("div", { id: "horizon", class: "plan", "data-role": "plan", "data-total-us": String(total) });
  const list = el("ol", { class: "horizon" });
  // The critical path as it stands, which the bars below shorten: the run's own length is another figure where capacity binds.
  const now = steps.length ? steps[0].makespan_after_us + steps[0].saving_us : total;
  const chosen = new Set(plan);
  const boxes = choices.map((uid, at) => {
    const box = el("input", { type: "checkbox", "data-whatif-element": uid });
    box.checked = chosen.has(uid);
    const row = horizonRow({ box, element: uid, why: whySlow(payload, uid), total: now, makespanUs: steps[at]?.makespan_after_us, saving: steps[at]?.saving_us });
    list.append(row);
    return [box, uid, row];
  });
  // `UX-4496`: one tool, so the anchor the choices had lands on its answer.
  const answer = el("p", { id: "whatif", class: "whatif-answer", "data-role": "whatif-answer", "aria-live": "polite" });
  section.append(answer, list);
  if (steps.length) section.append(el("p", { class: "muted" }, "Each bar is the critical path with that fix and every one above it."));
  // Why the savings stop adding up: what each step puts on the path.
  const joins = steps.filter((step) => step.entering?.length);
  if (joins.length) {
    section.append(el("details", { class: "rest", "data-fold": "rest" }, el("summary", {}, "What joins the critical path after each fix"),
      joins.map((step) => el("p", { class: "muted", "data-entering": step.entering.join(",") }, el("span", {}, `after ${step.element_uid}: `),
        options.bounded?.("entering", step.entering) ?? step.entering.flatMap((uid, at) => [at ? ", " : "", el("a", { class: "element", href: `#${elementAnchor(uid)}` }, uid)])))));
  }

  const show = () => {
    const selected = choices.filter((uid) => chosen.has(uid));
    // A bar is that fix on top of every one above it, so one left out leaves the rest of the bars unsaid.
    const out = plan.findIndex((uid) => !chosen.has(uid));
    boxes.forEach(([, , row], at) => row.setAttribute("data-out", String(out >= 0 && at >= out)));
    if (!selected.length) {
      answer.setAttribute("data-source", "none");
      answer.removeAttribute("data-makespan-us");
      answer.textContent = "Nothing selected.";
      return;
    }
    const published = publishedPrefix(payload, selected);
    if (published !== null) {
      const saving = steps[selected.length - 1].cumulative_saving_us;
      answer.setAttribute("data-source", "published");
      answer.setAttribute("data-field",
        `optimization_horizon[${selected.length - 1}].makespan_after_us`);
      answer.setAttribute("data-makespan-us", String(published));
      answer.textContent =
        `If the ticked ones took no time, the critical path would drop from ${duration(now)} to ${duration(published)}${saved(saving)}${saving > 0 ? `, ${quantity(saving / total, "share")} of the build` : ""}.`;
      return;
    }
    if (!ask) {
      // No server: the command, not a control that cannot answer.
      answer.setAttribute("data-source", "command");
      answer.removeAttribute("data-makespan-us");
      answer.textContent = whatIfCommand(run, selected);
      return;
    }
    answer.setAttribute("data-source", "asking");
    answer.textContent = "Asking bga…";
    Promise.resolve(ask(selected)).then(
      (document_) => {
        const projected = document_?.projected;
        if (!projected) {
          answer.setAttribute("data-source", "refused");
          answer.removeAttribute("data-makespan-us");
          answer.textContent = (document_?.refusals ?? [])
            .map((refusal) => refusal.sentence).join(" ")
            || "bga declined to project this selection.";
          return;
        }
        answer.setAttribute("data-source", "server");
        // `UX-2841`: where the builders set the wall, the replay at them is the answer.
        const priced = projected.at_builders ?? projected;
        const { baseline_makespan_us: before, makespan_after_us: after } = priced;
        answer.setAttribute("data-makespan-us", String(after));
        answer.textContent = `If the ticked ones took no time, the ${projected.at_builders ? "replayed build" : "critical path"} would ${after > before ? "rise" : "drop"} to ${duration(after)}${saved(priced.saving_us ?? priced.joint_saving_us)} — computed by bga for this selection`
          + (projected.at_builders ? `, at its ${plural(projected.at_builders.builders, "builder")}.` : ".");
      },
      (error) => {
        answer.setAttribute("data-source", "error");
        answer.textContent = String(error?.message ?? error);
      });
  };

  for (const [box, uid] of boxes) {
    box.addEventListener?.("change", () => {
      if (chosen.has(uid)) chosen.delete(uid);
      else chosen.add(uid);
      show();
    });
  }
  // `UX-2841`: where capacity sets the wall the path's saving is not the build's, and no server is asked before a press.
  if (steps.length && publishedPrefix(payload, plan) === null) {
    answer.setAttribute("data-source", "published");
    answer.textContent = `These would take ${duration(steps.at(-1).cumulative_saving_us)} off the critical path. This build waits on its capacity, `
      + "so the build itself may save less: change a box to price a choice.";
  } else show();
  return section;
}

/** `UX-4630`: what an element took, and what Plane 2 saw it spend that on. */
function whySlow(payload, uid) {
  const took = payload?.elements?.element_durations?.[uid];
  const joined = (payload?.element_join ?? []).find((entry) => entry.element === uid);
  const { binary, cpu_share: part } = joined?.dominant_binary ?? {};
  const narrow = (joined?.recommendations ?? []).some((advice) => advice.id === "below-granted-width");
  const granted = joined?.resolved_jobs ?? joined?.requested_jobs;
  return [typeof took === "number" ? duration(took) : null,
    binary && typeof part === "number" ? `${quantity(part, "share")} of its CPU is ${binary}` : null,
    narrow && granted ? `${joined.cores_busy.toFixed(1)} of ${granted} cores busy` : null].filter(Boolean).join(" \u00b7 ");
}

function horizonRow({ box = null, element = null, makespanUs, total, saving, why }) {
  const measured = typeof makespanUs === "number";
  const row = el("li", { class: "horizon-step", "data-element": element, "data-makespan-after-us": measured ? String(makespanUs) : null,
                         "data-saving-us": typeof saving === "number" ? String(saving) : null });
  const name = el("span", { class: "horizon-label" }, element ? el("a", { class: "element", href: `#${elementAnchor(element)}` }, element) : "now",
    why && el("span", { class: "why-slow muted" }, why));
  if (box) {
    box.setAttribute("aria-label", `Fix ${element}`);
    row.append(box);
  }
  row.append(name);
  if (!measured) return row;
  const bar = el("span", { class: "horizon-bar", "data-role": "bar" });
  // A proportion of a published total; `setProperty`, as a custom property has no CSSOM alias (`UX-263`).
  bar.style.setProperty("--w", `${(makespanUs / total) * 100}%`);
  row.append(el("span", { class: "horizon-track" }, bar), el("span", { class: "horizon-value" }, duration(makespanUs)));
  return row;
}

/** `UX-2931`: the published saving beside the total it leaves; a replay that ends later says so. */
function saved(us) {
  if (typeof us !== "number") return "";
  return us < 0 ? `, ${duration(-us)} longer` : `, saving ${duration(us)}`;
}

/**
 * The published makespan for this selection, or null when the payload
 * does not already answer it.
 *
 * Only a *prefix* of the sequence is published: the horizon is greedy,
 * so step `i`'s makespan assumes steps `0..i-1` were taken. A selection
 * that skips one is a different question and the payload does not hold
 * its answer.
 */
export function publishedPrefix(payload, selected) {
  const steps = payload?.optimization_horizon ?? [];
  if (!selected.length || selected.length > steps.length) return null;
  // `UX-2841`: the horizon prices the chain, and a capacity-bound wall is not the chain.
  if (payload.headline?.diagnosis === "capacity_bound") return null;
  for (let i = 0; i < selected.length; i += 1) {
    if (steps[i].element_uid !== selected[i]) return null;
  }
  const makespan = steps[selected.length - 1].makespan_after_us;
  return typeof makespan === "number" ? makespan : null;
}

/** The command that answers a selection the page cannot. */
export function whatIfCommand(run, selected) {
  return shellLine(["bga", "whatif", run, ...selected.flatMap((uid) => ["--element", uid])]);
}

// UX-1357: price dropping a chain edge; served, bga replays it; offline, the command.
export function renderEdgeWhatIf(payload, ask = null, options = {}) {
  const chain = (payload?.critical_path_detail ?? []).map((entry) => entry.element_uid);
  if (chain.length < 2) return null;
  const select = el("select", { "data-role": "edge-whatif-edge" }, chain.slice(1).map((succ, i) =>
    el("option", { value: String(i) }, `${chain[i]} → ${succ}`)));
  select.value = String(chain.length - 2);
  const label = el("label", {}, "Price dropping the chain edge ");
  labelFor(label, select, "edge-whatif");
  const answer = el("p", { "data-role": "edge-whatif-answer", "data-source": "none", "aria-live": "polite" });
  const pruned = el("p", { "data-role": "edge-whatif-pruned" });
  const settle = (source, text, names = "") => {
    answer.setAttribute("data-source", source);
    answer.textContent = text;
    pruned.textContent = names;
  };
  const show = () => {
    if (!ask) return settle("command", shellLine(["bga", "whatif", options.run ?? "RUN", "--drop-edge", chain[select.value], chain[+select.value + 1]]));
    settle("asking", "Asking bga…");
    Promise.resolve(ask([chain[select.value], chain[+select.value + 1]])).then(({ edges } = {}) => {
      const p = edges?.projected;
      if (!p) return settle("refused", (edges?.refusals ?? []).map((r) => r.sentence).join(" "));
      const at = +select.value;
      const reads = (to) => `the replay reads ${duration(p.baseline_makespan_us)} → ${duration(to)} `
        + `(observed ${duration(payload.total_duration_us)})`;
      const counts = `${p.elements_before} → ${p.elements_after} elements`;
      // UX-3422: where the drop prunes and the edge can move to runtime, that figure first.
      const priced = typeof p.kept_elements_us !== "number"
        ? `${reads(p.makespan_after_us)}, ${counts}.`
        : `${reads(p.kept_elements_us)} with it as a runtime edge, all ${p.elements_before} elements still built. `
          + `Deleted outright: ${duration(p.baseline_makespan_us)} → ${duration(p.makespan_after_us)}, ${counts}.`;
      settle("server", `Without ${chain[at]} → ${chain[at + 1]} ${priced} A priced question for the recipe `
        + "author, not a removal verdict: bga cannot know why the edge exists.",
      p.pruned.length ? `Pruned ${plural(p.pruned.length, "element")}: ${p.pruned.join(", ")}.` : "");
    }, (error) => settle("error", String(error?.message ?? error)));
  };
  const button = el("button", { type: "button" }, ask ? "Price it" : "Show the command");
  button.addEventListener?.("click", show);
  return el("div", { "data-role": "edge-whatif" }, el("p", {}, label, select, " ", button), answer, pruned);
}


// UX-226: what happened to this element since last time.
//
// The loop ends on a question the tool could not answer: *I spent an
// afternoon on core.bst - did it work?* Everything needed was on disk;
// nothing was per element. `store/v1` carried whole-run durations, so
// the trend was a whole-run trend because that is all the store
// published.
//
// It publishes a bounded slice now, and this draws it. Points come
// straight from `snapshots[].elements` - nothing here recomputes a
// duration or infers one from a neighbour.
export const HISTORY_POINTS_MAX = 12;

export function elementHistory(store, uid) {
  const snapshots = store?.snapshots ?? [];
  const series = [];
  let sawASliceAtAll = false;
  let unreadable = 0;
  for (const snapshot of snapshots) {
    // UX-335: the row itself, before its fields. A `null` here read
    // `snapshot.elements` and threw; the throw reached `boot()`'s
    // page-wide catch, and every section in the report was replaced by
    // one sentence about a `TypeError`.
    if (!snapshot || typeof snapshot !== "object") { unreadable += 1; continue; }
    // `null` means "captured before UX-226"; `[]` means "analyzed, and
    // this element was not worth watching in that run". The two are
    // different facts and the drawing must not merge them.
    if (!Array.isArray(snapshot.elements)) continue;
    sawASliceAtAll = true;
    const row = snapshot.elements.find((e) => e.element_uid === uid);
    if (!row) continue;
    series.push({
      stamp: snapshot.stamp,
      duration_us: row.duration_us,
      on_critical_path: row.on_critical_path === true,
      verdict_kind: snapshot.verdict_kind ?? null,
    });
  }
  return { series: series.slice(-HISTORY_POINTS_MAX), sawASliceAtAll,
           unreadable };
}

/**
 * The sparkline and its one sentence, or the absence stated.
 *
 * A single point is not a trend and is drawn as a point, not a line: a
 * line through one value is a claim about change that the data does not
 * make.
 */
export function renderElementHistory(store, uid, schema = null) {
  const { series, sawASliceAtAll, unreadable } = elementHistory(store, uid);
  const block = document.createElement("p");
  block.className = "element-history";
  block.setAttribute("data-role", "element-history");
  block.setAttribute("data-element", uid);
  block.setAttribute("data-points", String(series.length));

  if (unreadable) block.setAttribute("data-unreadable-rows", String(unreadable));
  if (!series.length) {
    block.setAttribute("data-history", "none");
    block.className += " muted";
    // UX-335: three absences, not two. A store whose rows will not read
    // is a different fact from a store that recorded nothing for this
    // element, and telling a reader "it has not been on the critical
    // path" when the truth is "this store is damaged" sends them to
    // look at the wrong thing.
    block.textContent = unreadable && !sawASliceAtAll
      ? `No history for this element: ${unreadable} row`
        + `${unreadable === 1 ? "" : "s"} in this store could not be read, `
        + `and no other snapshot carries per-element history.`
      : sawASliceAtAll
      ? "No history for this element: it has not been on the critical path "
        + "or in the top actions of an earlier run."
      : "No history for this element: the snapshots in this store were "
        + "captured before per-element history was recorded.";
    return block;
  }

  block.setAttribute("data-history", "present");
  const values = series.map((point) => point.duration_us)
                       .filter((v) => typeof v === "number");
  // `UX-1017`: declared outside the block below so the name/route wired
  // in after the sentence exists can still reach it.
  let line = null;
  if (values.length) {
    const high = Math.max(...values, 1);
    // UX-316: **annotation** grade - this sparkline sits beside an
    // element's row and annotates it; it is not the section's answer.
    // Its box used to be written out here as `0 0 100 20`, which is the
    // per-drawing constant §2a's scale replaces: the same numbers, from
    // the one place that holds them, so a guard can hold every drawing
    // to the scale instead of to a grep.
    const size = SCALE[GRADE_ANNOTATION];
    const inset = size.spark / 10;
    line = svg("svg", {
      viewBox: `0 0 ${size.width} ${size.spark}`, class: "sparkline",
      preserveAspectRatio: "none",
      role: "img", "data-role": "sparkline", "data-grade": GRADE_ANNOTATION,
      "data-values": values.join(","),
    });
    series.forEach((point, i) => {
      if (typeof point.duration_us !== "number") return;
      const x = series.length === 1
        ? size.width / 2 : (i / (series.length - 1)) * size.width;
      const y = (size.spark - inset)
                - (point.duration_us / high) * (size.spark - inset * 2);
      // UX-1204 (§6e.9): every point says its run and value on hover.
      line.append(titled(svg("circle", {
        cx: x.toFixed(2), cy: y.toFixed(2), r: 1.6,
        class: "spark-point",
        // UX-212's closed shape vocabulary, so a snapshot's verdict
        // reads the same here as it does in the trend.
        // UX-212's rule, and the first draft of this broke it: the
        // shape comes from the *schema*, so the sparkline draws what
        // the contract assigns each verdict rather than a second map
        // this page keeps. `verdictMarker` falls back to a circle for
        // a snapshot with no verdict at all.
        "data-marker": verdictMarker(point.verdict_kind,
                                     verdictMarkers(schema)),
        "data-stamp": point.stamp,
        "data-value": String(point.duration_us),
        "data-on-path": String(point.on_critical_path),
      }), `${point.stamp} ${duration(point.duration_us)}`));
    });
    block.append(line);
  }

  // One sentence, from the first and last published values. No
  // percentage: two points from two different builds are not a rate.
  const sentence = document.createElement("span");
  sentence.className = "history-sentence";
  sentence.setAttribute("data-role", "history-sentence");
  const first = series[0];
  const last = series[series.length - 1];
  if (series.length === 1) {
    sentence.textContent = `${duration(last.duration_us)} in one recorded run.`;
  } else {
    sentence.textContent =
      `${duration(first.duration_us)} → ${duration(last.duration_us)}`
      + ` over ${series.length} runs.`;
  }
  // The run it left the chain, when it did: that is usually the answer
  // somebody optimising was actually looking for.
  const left = series.find((point, i) =>
    i > 0 && series[i - 1].on_critical_path && !point.on_critical_path);
  if (left) {
    sentence.textContent += ` Off the critical path since ${left.stamp}.`;
  }
  block.append(sentence);
  // `UX-1017` (styleguide §6e.9): the sentence is this sparkline's name.
  // Review #295: its route is every recorded point, not the sentence -
  // the sentence names only the first and last run, and a history of
  // more than two runs has points between them the sentence never
  // reaches. `line` is `null` when there were no numeric values.
  if (line) {
    const route = valueRoute(document,
      series.filter((point) => typeof point.duration_us === "number")
        .map((point) => [point.stamp, point.duration_us]), { format: duration });
    block.append(route);
    nameDrawing(line, sentence.textContent, route);
  }
  return block;
}
