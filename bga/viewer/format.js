/**
 * UX-337: the vocabulary every renderer speaks, in one module below them.
 *
 * `app.js`'s own first seam was called `format`, and this is that
 * chapter lifted out whole: the 21 `bga:` hint keys this module
 * declares (of the 25 `bga/schemas.py` emits), the readers that pull
 * them off a schema node (`hintsOf`, `childNode`, `quantityFor`), the
 * formatters that turn a number into a printed value under them, and
 * `el` - the one node constructor everything above builds with.
 *
 * The seam was drawn in prose already; what `UX-337` did before cutting
 * was count the symbols crossing it, with comments and string literals
 * stripped by a scanner rather than a regex - a `//` inside a string is
 * not a comment, and the first cut of that analysis, done with regexes,
 * ate 90% of the file and reported a clean split that was not one.
 *
 * Nothing here reaches upward. The one import is `primitives.js`, which
 * imports nothing itself, so the chain below `app.js` is
 * `primitives -> format -> structured` - and the export inlines modules
 * in exactly that order (`UX-199`, where a cycle shipped a report that
 * threw `ReferenceError` in `boot()` and rendered empty).
 */
import { ABSENT, duration, elementAnchor, findingAnchor, headRow } from "./primitives.js";

export const QUANTITY = "bga:quantity";

export const SEVERITY = "bga:severity";

/** What every "saves up to" rests on (`UX-4486`). */
export const CEILING = "How much shorter the critical path is if this element takes no time. A smaller fix shortens it by that or less.";

export const COLUMNS = "bga:columns";

export const DIRECTION = "bga:direction";

// UX-303: the two hints §2 introduces. A value draws as a shape because
// a schema declared it one, never because it looked numeric.
export const SERIES = "bga:series";

export const DISTRIBUTION = "bga:distribution";
//: `UX-669` (§1e): this array is a runbook, not a table.
export const RUNBOOK = "bga:runbook";

// `UX-361` (§2d): the two shapes the vocabulary did not have. Both name
// **published paths**, resolved against the document, so the page lays
// out numbers it was handed rather than choosing parts or an axis.
export const DECOMPOSITION = "bga:decomposition";

export const INTERVAL = "bga:interval";

// UX-209: the question a section answers, and which part of the
// argument it belongs to. UX-208: what a column's values *are*.
export const QUESTION = "bga:question";

// UX-289: the named views over a table, declared in the schema.
export const PRESETS = "bga:presets";

// UX-346: where the schema's sentence lives. The default is the `?`
// door - closed, so the page is this run's numbers rather than the
// contract's glossary. Two classes of value keep the sentence beside
// them, and both are declared here rather than decided per call site:
// `"name"`, a label that invites a reading the value does not have,
// and `"caveat"`, a sentence whose absence changes what a reader would
// *do* with the number.
export const INLINE = "bga:inline";

// UX-1143: the member that is a record section's answer, drawn first as a sentence.
export const LEAD = "bga:lead";

// `UX-391`: what a map's own keys *are*, where they are not names.
//
// `UX-374` made a published key render verbatim, which is right for an
// element uid and a binary name and wrong for a **task** uid:
// `codegen.bst|BUILD|BUILD|0` went to the reader as a row label, so a
// reader searching the page for `codegen.bst` did not match the row and
// a reader reading it had to know the tool's key format to see that
// three of the four fields are `BUILD`, `BUILD`, `0`.
//
// The composite is right as identity - a retry and a fetch of one
// element are different rows - so it stays as the row's `data-key` and
// what changes is only what is shown.
//
// `UX-826`: the same declaration, read for a plain array's *items*
// rather than a map's keys - `duration_resolution.tasks` publishes the
// join key for a machine consumer (the description says so), and a
// reader is shown `taskUid`'s split instead.
export const KEYED_BY = "bga:keyed_by";

/**
 * `UX-390`: the payload key holding this map's per-key advice.
 *
 * Declared, never sniffed. A page that looked for `<key>_hints` would
 * be the name-guessing `UX-201` removed, and the two sentences a bucket
 * carries are different things: the schema's `description` says what
 * the bucket is, this says what to do about it **on this run**.
 */
export const EXPLAINED_BY = "bga:explained_by";

/**
 * `UX-429`: this scalar array is one command line, not a list.
 *
 * `["bga", "blast", "x.bst"]` and `["cmake", "ninja"]` are the same
 * measured shape and §1 draws the second as an inline code list, which
 * is right. Only the schema knows the first is argv - so it says so,
 * and `classify` reads it rather than sniffing for a verb.
 */
export const COMMAND = "bga:command";

// `UX-1166`: this string is a key path into this document; it reads as its steps' labels.
export const KEY_PATH = "bga:key_path";

/**
 * `UX-390`: the run's advice about one key of an explained map.
 *
 * `attribution` and `attribution_hints` were the same eight bucket
 * names in two `<h2>` sections - a number in one chapter, the sentence
 * explaining it in another, and nothing in either saying they were the
 * same eight things (`UX-288`'s rule at section level). The contract
 * names where the advice lives, so the renderer draws it without
 * knowing which map it is looking at, and the hints key is
 * `DRAWN_ELSEWHERE`: one section rather than two.
 *
 * `""` for anything else, so a caller can test it directly.
 */
export function adviceFor(payload, hint, name) {
  const said = (payload?.[hint?.[EXPLAINED_BY]] ?? {})[name];
  return typeof said === "string" ? said : "";
}
export const KEYED_BY_TASK_UID = "task_uid";
// `UX-1186`: a list's `KEYED_BY` names these columns.
export const KEYED_BY_ELEMENT = "element";
export const KEYED_BY_BINARY = "binary";
// `UX-1199`: a list column of element uids that keys its row.
export const KEYED_BY_ELEMENTS = "elements";

/**
 * What a map's key should *show*, given the map's own declaration.
 *
 * `null` where the key is a name already, which is every map but one -
 * so the call site is one branch rather than a rule restated there.
 */
export function keyAsShown(name, hint = {}) {
  return hint[KEYED_BY] === KEYED_BY_TASK_UID ? taskUid(name) : null;
}

/**
 * `UX-826`: a scalar array's own items, shown the way `keyAsShown`
 * shows a map's keys - `null` where the array is not task uids, so the
 * call site is one branch rather than a rule restated there.
 */
export function itemsAsShown(value, hint = {}) {
  if (hint[KEYED_BY] !== KEYED_BY_TASK_UID) return null;
  return value.map((item) => {
    const { element, qualifier } = taskUid(item);
    return qualifier ? `${element} · ${qualifier}` : element;
  });
}

/** `element|kind|phase|attempt` split into a name and a qualifier. */
export function taskUid(key) {
  const parts = String(key).split("|");
  if (parts.length < 4) return { element: String(key), qualifier: null };
  const [element, kind, phase, attempt] = parts;
  // The qualifier says what is *not* the element, and drops what would
  // be noise: `BUILD|BUILD|0` is one BUILD task, first attempt, and
  // printing all three tells the reader nothing they did not have.
  const said = [];
  if (phase && phase !== kind) said.push(phase);
  said.push(kind);
  if (attempt && attempt !== "0") said.push(`attempt ${attempt}`);
  return { element, qualifier: said.join(", ") };
}

const RAIL = "bga:rail";

// `UX-643`: the `R1`-`R5` ids this section serves, declared by the
// producer. Absent is the common case and means no role, not none.
const READERS_SERVED = "bga:readers";


const INSTANT = "bga:instant";

// `UX-2922`: the row keys a table leaves to "View as JSON".
export const UNDRAWN = "bga:undrawn";

// ---------------------------------------------------------------- format

/** `UX-1213`: the one way a count reads - `1,202`, never `1202`. */
export const tally = (value) => Number.isInteger(value) ? value.toLocaleString("en-US")
  : String(Math.round(value * 100) / 100);

/** `bga:instant`: epoch microseconds as a UTC date; an offset from a run's zero stays a duration. */
export function instant(microseconds) {
  if (microseconds === null || microseconds === undefined) return ABSENT;
  if (microseconds < 1e15) return duration(microseconds);
  return new Date(microseconds / 1000).toISOString().slice(0, 19).replace("T", " ") + " UTC";
}

export function bytes(value) {
  if (value === null || value === undefined) return ABSENT;
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  let n = value, i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  return `${i === 0 ? n : n.toFixed(1)} ${units[i]}`;
}

export function quantity(value, kind) {
  if (value === null || value === undefined) return ABSENT;
  switch (kind) {
    case "duration_us": return duration(value);
    case "instant_us": return instant(value);
    case "bytes": return bytes(value);
    case "share": return `${(value * 100).toFixed(1)}%`;
    // UX-341 retired these four from the vocabulary a schema may
    // *declare*: the payload is µs, bytes and 0..1. They stay here as
    // renderer cases, because a value can still arrive carrying one -
    // `guessQuantity` below is a fallback with its own history, and an
    // external consumer may hand this function whatever it holds - and
    // rendering a known unit correctly costs five lines.
    //
    // UX-201: already 0..100. Multiplying again is how a 42% cpu_pct
    // rendered as "4200.0%".
    case "percent": return `${value.toFixed(1)}%`;
    // UX-201: and megabytes are not a byte count - `peak_rss_mb: 512`
    // rendered as "512 B" through the `_mb`-means-bytes guess.
    case "megabytes": return bytes(value * 1024 * 1024);
    // UX-215: and a kilobyte count is not a byte count either. Same
    // error one order down, and `peak_rss_kb: 157200` would have read
    // as "154 KB" where the truth is 153 MB.
    case "kilobytes": return bytes(value * 1024);
    case "seconds": return duration(value * 1e6);
    case "ratio": return `${value.toFixed(2)}×`;
    // UX-613: a rate names its time base in the quantity, so the
    // rendering spells the same base the contract does.
    case "rate_per_day": return `${Math.round(value * 100) / 100}/day`;
    // UX-275: a count is usually whole and renders as itself. The
    // first fractional one published - `cores_busy`, an average over
    // the run - arrived as "1.603977885512677" on the page, fifteen
    // digits of a number measured to two.
    case "count": return tally(value);
    default:
      return typeof value === "number"
        ? String(Math.round(value * 1000) / 1000) : String(value);
  }
}

// A key with no hint still wants a sensible unit. This is a *fallback*,
// not a second vocabulary: the schema wins wherever it speaks, and this
// only runs for keys nested below the top level, which the schemas
// deliberately do not describe (see bga/schemas.py's docstring).
export function guessQuantity(key) {
  if (/_us$/.test(key)) return "duration_us";
  if (/_bytes$/.test(key) || /_mb$/.test(key)) return "bytes";
  if (/(share|ratio_pct|_pct)$/.test(key)) return "share";
  if (/_(seconds|s)$/.test(key)) return "seconds";
  if (/_count$/.test(key)) return "count";
  return null;
}

/**
 * `UX-351`: the suffix a quantity already accounts for, per quantity.
 *
 * Keyed by the *quantity*, not by the suffix, which is the property
 * the item is about: `_us` comes off a `duration_us` and stays on
 * anything else, so a key named like a duration and declared as
 * something else looks as odd as it is instead of being quietly
 * tidied. The retired spellings (`quantity` above keeps rendering
 * them) are here for the same reason they are there - a value can
 * still arrive carrying one.
 *
 * Only the quantities whose *rendered value* spells the unit are
 * listed. A `count` renders as a bare number and a `ratio` as
 * `1.5x`, so "Process count" and "Inefficiency ratio" are telling a
 * reader something the value beside them does not.
 */
const UNIT_SUFFIX = {
  duration_us: /_us$/,
  instant_us: /_us$/,
  seconds: /_seconds$/,
  bytes: /_bytes$/,
  megabytes: /_mb$/,
  kilobytes: /_kb$/,
  share: /_share$/,
  percent: /_pct$/,
  rate_per_day: /_per_day$/,
};

/** `UX-1144`: styleguide §6e.2's keyed concepts - one reader name per data key. */
export const TERMS = {
  t_infinity_observed: "Chain floor T∞", t_infinity_us: "Chain floor T∞", t_infinity_cold: "Chain floor T∞ (cold)",
  lb: "Resource floor LB", lb_us: "Resource floor LB", t_c: "Replay makespan T_C",
  scheduling_gap_us: "Scheduling gap",
  // `UX-1269`: the attribution's parts and the headroom, one name on every surface.
  untracked_head_us: "Before the first task", execution_on_chain_us: "Execution on the chain",
  dependency_wait_us: "Waiting on dependencies", resource_wait_us: "Waiting on resources",
  scheduler_wait_us: "Waiting on the scheduler", retry_wait_us: "Retries", idle_us: "Idle",
  untracked_tail_us: "After the last task",
  certified_headroom: "Certified headroom", certified_headroom_us: "Certified headroom",
  plane2_processes: "Plane 2 processes", cpu_coverage: "Plane 2 coverage",
  // `UX-3414`: what a change re-keys, and what merely waits.
  rebuild_count: "Rebuilds", blast_radius_distribution: "Downstream distribution",
  primary: "Confidence",
  // `UX-1141`: a key whose trimmed title collides with a sibling's.
  category_us: "Time waiting",
  deeper_than_three_share: "Share deeper than three",
  started_at_us: "Started at, since the epoch",
  // `UX-1184`: a task's share of the window, never its duration.
  wall_clock_share_us: "Wall-clock share",
  // `UX-1234`: the reader's word for two columns a card shares.
  probability: "On the path", element_durations: "Element duration",
  // `UX-1275`: trimmed, it collides with `blocked_us`'s "Blocked" on a one-row by_binary card.
  blocked_share: "Blocked share",
  // `UX-2440`: the two sandbox daemons by the names they run under.
  casd_cpu_us: "buildbox-casd CPU", fuse_cpu_us: "buildbox-fuse CPU", fuse_views: "buildbox-fuse views",
  unattributed_fuse_cpu_us: "Unattributed buildbox-fuse CPU",
};

/**
 * `UX-1141` (styleguide §4g.2): the one map from an enum value or gate
 * id the payload publishes *as a value* to the phrase a reader sees.
 * The raw value stays on `data-raw` and in the JSON door.
 */
export const READER_LABELS = {
  chain_bound: "Chain-bound",
  scheduler_bound: "Scheduler-bound",
  capacity_bound: "Capacity-bound",
  task_horizon: "Time tasks were running",
  // `UX-1273`: which ready work the ready queue counted.
  builder_free: "Ready with a builder free", dependency_ready: "Ready on dependencies, builders full or free",
  wall_clock: "Wall clock",
  detected_host_cpu_count: "Detected host cores",
  declared_cpu_budget: "Declared CPU budget",
  host_cpu_count: "Host cores", host_cores: "Host cores",
  cpu_budget: "Declared CPU budget",
  native_max_jobs: "Native build jobs",
  INSUFFICIENT_EVIDENCE: "Not enough evidence",
  HIGH_CPU_UTILIZATION: "High CPU use",
  HIGH_SLOT_OCCUPANCY: "Builder slots full",
  CONCURRENT_TASKS_EXCEED_CPUS: "More tasks at once than cores",
  idle_no_tasks: "Idle, no task ready",
  idle_underparallel: "Idle, work ready",
  wasted_retry: "Wasted on retries",
  wasted_rebuild: "Wasted on rebuilds",
  "governing core count (host_cpu_count/cpu_budget)": "Governing core count",
  pinned_to_one_job: "Pinned to one job", underachieved_requested_jobs: "Fewer jobs than requested",
  overlap_exceeds_granted_width: "More processes than granted", granted_width_unknown: "Granted width unknown",
  ordering_violations_zero: "Ordering: no violations",
  critical_path_coverage_full: "Critical path: fully covered",
  dominator_coverage_full: "Dominators: fully covered",
  blame_chain_coverage_full: "Blame chain: fully covered",
  run_identity_consistent: "Run identity: consistent",
  occupancy_within_capacity: "Occupancy: within capacity",
  untracked_head_us: "Before the first task",
  execution_on_chain_us: "Execution on the chain",
  dependency_wait_us: "Waiting on dependencies",
  resource_wait_us: "Waiting on resources",
  scheduler_wait_us: "Waiting on the scheduler",
  retry_wait_us: "Retries",
  idle_us: "Idle",
  untracked_tail_us: "After the last task",
  useful: "Useful",
  untracked: "Untracked",
  "Resource.PROCESS": "Builders",
  "Resource.DOWNLOAD": "Fetchers",
  "Resource.UPLOAD": "Pushers",
  both: "both runs",
  appeared: "the candidate only",
  disappeared: "the baseline only",
  not_built_in_candidate: "both, built in the baseline only",
  not_built_in_baseline: "both, built in the candidate only",
  improved: "Improved",
  regressed: "Regressed",
  no_significant_change: "No significant change",
  within_observed_range: "Within observed range",
  not_comparable: "Not comparable",
};

/** A published value as the reader's phrase; unmapped values pass. */
export function readerLabel(value) {
  const text = String(value);
  if (Object.hasOwn(READER_LABELS, text)) return READER_LABELS[text];
  // Kebab-case (`blast-radius-ranking`) is a finding id, not a phrase.
  return /^[a-z]+(?:-[a-z]+)+$/.test(text) ? text[0].toUpperCase() + text.slice(1).replace(/-/g, " ") : text;
}

/** A bare `snake_case` or `UPPER_CASE` token - a key, never a phrase. */
export const BARE_KEY = /^(?:[a-z][a-z0-9]*(?:_[a-z0-9]+)+|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)$/;

/**
 * A payload key as a label.
 *
 * `UX-341` made every duration key end `_us` and every memory key end
 * `_bytes`, so the reader met "Execution on chain us  43.2 s" - the
 * suffix answering, in a spelling that is not English, a question the
 * value beside it had already answered. The suffix is for the
 * contract; this is for the reader, and `kind` is what tells the two
 * apart.
 *
 * `kind` is the quantity the *value* is being rendered under - pass
 * what `quantityFor` returned, so declared beats guessed here for the
 * same reason it does there. Without one nothing is trimmed: a label
 * whose value is rendered as a bare number keeps every token it has.
 */
export function title(key, kind = null, published = false) {
  // `UX-374`: a key that is **data** is rendered as it was published.
  //
  // Everything below this line is right for a *schema* key and wrong
  // for a name the tool was given. Measured on `macro_micro`, before:
  //
  // ```text
  //   published                       rendered
  //   codegen.bst|BUILD|BUILD|0       Codegen.bst|BUILD|BUILD|0
  //   cmake                           Cmake
  //   cc1plus                         Cc1plus
  // ```
  //
  // Twenty-two of them, every one renamed. A reader searching the page
  // for `cmake` did not find the row, and a reader copying one pasted
  // a name their project does not have - `UX-326`'s rule about the
  // tool's sentences, applied to the one class of string the tool must
  // never author.
  //
  // The underscore and the unit trim are as wrong as the capital:
  // `a_b.bst` is not "A b.bst", and a binary called `x_us` would lose
  // its tail. So this returns before all three rather than skipping
  // one.
  if (published) return key;
  if (Object.hasOwn(TERMS, key)) return TERMS[key];
  const suffix = UNIT_SUFFIX[kind];
  // Never trim a key down to nothing: `_us` alone is not a label.
  const trimmed = suffix ? key.replace(suffix, "") : key;
  const named = trimmed || key;
  // `UX-1020`: a claim id (`wait-category`) is kebab-case, not a
  // published name - the same word-join `_` already gets.
  // The CPU floor's fields (`lb_cpu_*`) spell the floor's own name.
  // `UX-1151`: one spelling of the planes and of the acronym on every label.
  return named.replace(/[_-]/g, " ").replace(/^./, (c) => c.toUpperCase())
    .replace(/^Lb /, "LB ")
    .replace(/\bplane ?([12])\b/gi, "Plane $1").replace(/\b(cpu|rss)(?=s?\b)/gi, (w) => w.toUpperCase());
}

/**
 * `UX-374`: is `key` a name the *payload* chose, rather than the
 * contract?
 *
 * The schema already draws this line and no new hint is needed:
 * `childNode` has resolved a declared member through `properties` and
 * a data-keyed one through `additionalProperties` since `UX-343` - a
 * map whose keys are element uids or binary names cannot name them in
 * `properties`, so it declares the *value* once underneath. That is
 * the predicate, read off the same node.
 *
 * **False where there is no schema**, which is the status quo rather
 * than a judgement: an undeclared node says nothing about its keys,
 * and guessing that a key is data would rename contract keys the other
 * way. The keys this item is about are all declared.
 */
export function dataKeyed(node, key) {
  if (!node || typeof node !== "object") return false;
  if (node.properties && key in node.properties) return false;
  // An array's items are positional; `childNode` resolves through
  // `items`, and neither branch is a data-keyed map.
  if (node.items) return false;
  return Boolean(node.additionalProperties
                 && typeof node.additionalProperties === "object");
}

/**
 * `UX-209`: the heading is the question the section answers, where the
 * schema declares one - and `title(key)` where it does not.
 *
 * Declared in `bga/schemas.py` rather than here, for the reason every
 * other hint is: the text renderer and the TOC read the same field, so
 * three surfaces cannot name one section three ways.
 */
export function heading(key, hint = {}) {
  const served = hint[READERS_SERVED];
  return { question: hint[QUESTION] ?? null, label: hint[QUESTION] ?? title(key),
           subtitle: hint[QUESTION] ? key : null,
           rail: hint[RAIL] ?? "raw",
           readers: Array.isArray(served) ? served.map(String) : [] };
}

/** `UX-208`: the column that holds element uids, or null. */
/** An element uid as an anchor fragment. Dots are legal in an `id`
 *  but awkward in a selector, so the jump target is normalised once. */
export function cssId(uid) {
  // UX-216: the same spelling `views.js` gives the section it lands
  // on. Delegated rather than duplicated - a link and its target
  // spelling drifting apart *is* the defect this item exists to fix,
  // and two copies of the expression is how that happens again.
  return elementAnchor(uid);
}

// `UX-216`: a finding's element links to its section; `data-element` feeds the cross-reference.
export const elementLink = (uid) => el("a", { href: `#${cssId(uid)}`, "data-element": uid },
  // `UX-1172`: a long name breaks after a `/`, not inside a token.
  el("code", {}, String(uid).split(/(?<=\/)/).flatMap((part, i) => (i ? [el("wbr"), part] : [part]))));

// UX-1249: each element a detail line names becomes its link there, once; `named` collects them.
export function linkNames(line, uids, named) {
  const sorted = [...uids].filter((uid) => uid).sort((a, b) => b.length - a.length);
  if (!sorted.length) return [line];
  const quoted = sorted.map((uid) => uid.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const parts = [];
  let last = 0;
  for (const match of line.matchAll(new RegExp(`(?<![\\w./-])(?:${quoted.join("|")})(?![\\w/-])`, "g"))) {
    if (named.has(match[0])) continue;
    named.add(match[0]);
    parts.push(line.slice(last, match.index), elementLink(match[0]));
    last = match.index + match[0].length;
  }
  parts.push(line.slice(last));
  return parts.filter((part) => part !== "");
}

export function sectionHead(key, hint = {}) {
  const info = heading(key, hint);
  const node = el("h2", {}, info.label);
  // `UX-825` (styleguide §4g.2): the payload key stopped riding beside
  // the question here - `rawjson.js` carries it into the JSON toggle's
  // `title`/`aria-label` instead, the one place it is still contract
  // vocabulary rather than a heading's own text. `data-section` still
  // carries it for the guards.
  // `UX-643`: the tag a promoted block wears, built here because this
  // is the one place a section's head is made - and built **empty**,
  // because `UX-305`'s budget is spent on the sections one chosen role
  // owns, not on all of them. `applyRole` fills it and the stylesheet
  // shows it only while the section is promoted. The declared roles
  // ride on it so nothing has to re-read the schema at click time.
  const row = headRow(node, document);
  if (info.readers.length) {
    row.append(el("span", { class: "reader-tag", "data-reader-tag": "",
                            "data-readers": info.readers.join(" ") }));
  }
  return row;
}

// `UX-391` moved this here from `structured.js`. It is a *label* -
// the term, its sentence and the `?` door - and every other label
// mechanism (`title`, `heading`, `sectionHead`) already lives in this
// module; `structured.js` was at `UX-337`'s 1,500-line ceiling and a
// label branch was the wrong thing to spend the last lines on. Nothing
// about the function changed, and `el`/`title` are both local here, so
// the move adds no import edge (`bga/viewer` stays acyclic).
/**
 * `UX-317` (styleguide §2b.3): **a described value shows its
 * affordance.**
 *
 * `UX-201` sourced the "why does this number matter" sentence from the
 * schema and put it in a `title`, where discovery is hover archaeology:
 * the reader who does not know to hover never learns what
 * `scheduler_wait` means, and the one who does gets a tooltip they
 * cannot keep open while comparing two values.
 *
 * So the term carries a visible `?`, and the sentence opens **beside
 * the value** - which is why the description node is built here and
 * appended to the `<dd>` rather than to the `<dt>`. The `title` stays:
 * it costs nothing, and it is what a screen reader and a keyboard
 * focus already read.
 *
 * `UX-346`: **and the door has to close.** It did not - `.description`
 * sets `display`, which beats `[hidden]`'s UA rule, so the sentence
 * rendered whatever the marker said, and 43% of the golden page's
 * words were the contract's glossary. The CSS closes it; `inline` is the declared
 * exception (`bga:inline`, `name` or `caveat`), which keeps its
 * sentence beside the value and draws no marker at all.
 *
 * Returns `{ term, describe }` - the `<dt>`, and the node to put in the
 * `<dd>`, or `null` when the schema describes nothing.
 */
export function describedTerm(name, description, attrs = {}, inline = null,
                              kind = null, published = false) {
  // `UX-374`: `published` -> the label *is* `data-key`, verbatim.
  const term = el("dt", { ...attrs, "data-key": name,
                          title: description ?? null,
                          "data-described": description ? "true" : null,
                          "data-inline": inline ?? null },
                  title(name, kind, published));
  if (!description) return { term, describe: null };
  // UX-346: a declared exception is not behind a door at all. There is
  // no marker for it either - a `?` beside a sentence already on screen
  // is the duplication this item was filed on.
  if (inline) {
    return { term, describe: el("span", { class: "description",
                                          "data-role": "description",
                                          "data-inline": inline,
                                          "data-describes": name },
                                description) };
  }
  const sentence = el("span", { class: "description",
                                "data-role": "description",
                                "data-describes": name, hidden: "" },
                      description);
  sentence.hidden = true;
  // `UX-1021` (styleguide §2b.3, §4a): the marker moved off the term -
  // one block, not one value, owns the door. `attachBlockDoor` builds
  // it once the block's whole population of `sentence`s is known.
  return { term, describe: sentence };
}

/**
 * `UX-1021`: **one `?` door per block.** `describedTerm` no longer
 * builds a marker; this does, once, for every hidden `.description`
 * node the caller collected while building one block (a `dl`, `table`,
 * `ul` or `ol`). The caller places it just before the block - `UX-1157`:
 * a `dl` holds only `dt`/`dd`. A block that described nothing gets no
 * door - `UX-194`'s dead-control rule.
 */
export function attachBlockDoor(block, descriptions) {
  // `bga:inline` sentences (`describedTerm`'s other branch) draw no
  // door of their own - already on screen, `UX-346` - and stay out of
  // this one's population rather than being hidden behind it.
  const sentences = descriptions.filter(
    (node) => node && !node.getAttribute("data-inline"));
  if (!sentences.length) return null;
  const marker = el("button", {
    type: "button", class: "describe", "data-describe": "block",
    "aria-expanded": "false",
    title: "What these mean",
  }, "?");
  marker.addEventListener?.("click", () => {
    const open = marker.getAttribute("aria-expanded") === "true";
    marker.setAttribute("aria-expanded", open ? "false" : "true");
    for (const sentence of sentences) sentence.hidden = open;
  });
  return marker;
}

/** `UX-4492`: a section's own `?` stands in its head, before the JSON button, and opens the fold its sentences are in. */
export function headDoors(root) {
  for (const section of root.querySelectorAll?.("section[data-section]") ?? []) {
    const kids = [...section.children];
    const named = (nodes, name) => nodes.find((node) => String(node.className ?? "").split(" ").includes(name));
    const head = named(kids, "section-head");
    const fold = named(kids, "rest");
    const own = named(kids, "describe");
    const door = own ?? named([...(fold?.children ?? [])], "describe");
    if (!head || !door) continue;
    head.insertBefore(door, named([...head.children], "json-toggle") ?? null);
    if (!own) door.addEventListener?.("click", () => { if (door.getAttribute("aria-expanded") === "true") fold.open = true; });
  }
}

export function elementColumn(specs = []) {
  const found = specs.find((spec) => spec.role === "element");
  return found ? found.key : null;
}

// ---------------------------------------------------------------- render

/** `UX-1156`: a finding named off its own card - its title to the colon, linked there. */
export const findingLink = ({ id, title }) => el("a", {
  href: `#${findingAnchor(id)}`, "data-finding": id }, String(title ?? id).split(": ")[0]);

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (value === null || value === undefined) continue;
    if (name === "class") node.className = value;
    // `UX-317`: **any hyphenated name is an attribute**, not a
    // property. It was `data-` only, so `el("input", {"aria-label": …})`
    // assigned a JS property a browser reflects nowhere - measured in
    // Chromium 141: `node["aria-label"] = "filter rows"` leaves
    // `getAttribute("aria-label")` at `null`, and a
    // `[aria-expanded="true"]` selector matches nothing. Five
    // `aria-label`s in this file had been invisible to assistive
    // technology and to CSS since they were written; the sixth
    // (`UX-317`'s own `aria-expanded`) is what surfaced it, because it
    // is the first one a *guard* reads back.
    else if (name.includes("-")) node.setAttribute(name, value);
    else node[name] = value;
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child.nodeType ? child : String(child));
  }
  return node;
}

// `UX-1149`: reader text is typeset once, here - a paired backtick span
// is `<code>`, `->` is `→`. Data (a table cell, code) is left verbatim.
const TYPESET_SKIP = "code, pre, kbd, samp, script, style, svg, textarea, select, option, td";
// `UX-1140`: and a number glued to its unit is spaced, as `duration`
// spells it - only before a space, punctuation or the end, so `sdk-1s.bst` stays.
const UNIT_AT = String.raw`(?<![\w.])(\d+(?:\.\d+)?)(ms|s)(?=$|[\s,;:)\]]|\.(?:\s|$))`;
const GLUED_UNIT = new RegExp(UNIT_AT, "g");
const TYPESET_MARK = new RegExp(String.raw`\x60[^\x60\n]+\x60|->|` + UNIT_AT);

// A `td` is data, except a long-text fold: its preview and full text are prose.
function skipped(node) {
  const hit = node?.closest?.(TYPESET_SKIP);
  return Boolean(hit) && !(hit.matches("td") && node.closest("details.long-text"));
}

function typesetNode(node) {
  const parts = node.data.split(/`([^`\n]+)`/);
  const fragment = document.createDocumentFragment();
  parts.forEach((part, index) => {
    if (index % 2) fragment.append(el("code", {}, part));
    else if (part) fragment.append(part.replace(/->/g, "→").replace(GLUED_UNIT, "$1 $2"));
  });
  if (fragment.textContent !== node.data || parts.length > 1) node.replaceWith(fragment);
}

/** `UX-1172`: a name is typeset as its text is - the arrow drawn, no backtick. */
export function spoken(text) {
  return String(text).replace(/->/g, "\u2192").replace(/`/g, "");
}

export function typeset(root) {
  if (!root || typeof document.createTreeWalker !== "function") return;
  if (root.nodeType === 3) root = root.parentNode;
  if (!root || root.nodeType !== 1 || skipped(root)) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const found = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (TYPESET_MARK.test(node.data) && !skipped(node.parentElement)) {
      found.push(node);
    }
  }
  found.forEach(typesetNode);
}

/** `typeset` now, and on every node inserted under `root` later. */
export function typesetAlways(root) {
  typeset(root);
  if (typeof MutationObserver !== "function") return null;
  const observer = new MutationObserver((records) => {
    for (const record of records) {
      if (record.type === "characterData") typeset(record.target);
      for (const added of record.addedNodes ?? []) typeset(added);
    }
  });
  observer.observe(root, { childList: true, subtree: true, characterData: true });
  return observer;
}

/**
 * The hints on one schema node, plus the node itself so a renderer can
 * keep walking.
 *
 * UX-201: hints used to be read from the *top level only*, and every
 * nested value fell to `guessQuantity(key)` name-sniffing. The two
 * systems demonstrably disagreed - `peak_rss_mb: 512` rendered as
 * "512 B" and a 0-100 `cpu_pct` as "4200.0%", both measured. The schema
 * is the authority now, at every depth; the guess is what happens when
 * the schema says nothing, and that is a schema gap rather than a
 * feature.
 */
export function hintsOf(node) {
  const hint = {};
  if (!node || typeof node !== "object") return hint;
  for (const name of [QUANTITY, SEVERITY, COLUMNS, DIRECTION, QUESTION,
                      RAIL, READERS_SERVED, PRESETS, SERIES, DISTRIBUTION,
                      RUNBOOK,
                      INLINE, LEAD, DECOMPOSITION, INTERVAL, KEYED_BY,
                      EXPLAINED_BY, COMMAND, KEY_PATH, INSTANT, UNDRAWN]) {
    if (name in node) hint[name] = node[name];
  }
  if (node.description) hint.description = node.description;
  return hint;
}

/** The schema node describing `key` inside `node`, or undefined. */
export function childNode(node, key) {
  if (!node || typeof node !== "object") return undefined;
  if (node.properties && key in node.properties) return node.properties[key];
  // UX-290: an array's item schema, and then the item's own field if it
  // has one. Returning `items` whole meant a column of a record array
  // resolved to the record rather than to the column, so a declaration
  // on `serialization_point_risks[].pinned_elements` was unreachable
  // while an identical one a level up resolved fine.
  if (node.items) {
    const inside = node.items.properties?.[key];
    return inside ?? node.items;
  }
  // UX-343: a map keyed by *data* - an element uid, a resource name -
  // cannot name its keys in `properties`, so the value's schema is
  // declared once under `additionalProperties`. Seven such maps in
  // `signals` alone put 56 leaves in front of the reader with no unit
  // at all, because there was nowhere to say what they were.
  if (node.additionalProperties &&
      typeof node.additionalProperties === "object") {
    return node.additionalProperties;
  }
  return undefined;
}

/**
 * `UX-1140`: the quantity the schema declares at a published path
 * (`floors.lb`, `elements.blast_radius[uid].downstream_count`); the
 * leaf's guess where the schema says nothing or is absent.
 */
export function quantityAt(schema, path) {
  let node = schema, key = null;
  const above = [];
  for (const part of String(path ?? "").match(/[^.[\]]+|\[[^\]]*\]/g) ?? []) {
    above.push(node);
    if (part.startsWith("[")) node = node?.items ?? node?.additionalProperties;
    else { node = childNode(node, part); key = part; }
  }
  if (key === null) return null;
  // A table column's unit is declared on the row's `bga:columns`, not on a property.
  if (!hintsOf(node)[QUANTITY]) {
    for (const holder of above.slice(-2)) {
      const column = (holder?.[COLUMNS] ?? []).find((c) => c.key === key);
      if (column?.quantity) return column.quantity;
    }
  }
  return quantityFor(node, key);
}

/** `UX-1159`: a published path as a reader's label - the leaf's title, and the element it keys. */
export function pathLabel(schema, path) {
  let node = schema, key = null, row = "";
  for (const part of String(path ?? "").match(/[^.[\]]+|\[[^\]]*\]/g) ?? []) {
    if (part.startsWith("[")) {
      node = node?.items ?? node?.additionalProperties;
      if (!/^\[\d*\]$/.test(part)) row = ` (${part.slice(1, -1)})`;
    } else { node = childNode(node, part); key = part; }
  }
  return key === null ? String(path ?? "")
    : (node?.title ?? title(key, hintsOf(node)[QUANTITY] ?? guessQuantity(key))) + row;
}

/** `UX-1166`: a key path as each named step's label; the path stays on `data-raw`. */
export function pathTrail(schema, path) {
  const steps = String(path).split(".").filter((step) => step && step !== "[]");
  return steps.map((_, at) => pathLabel(schema, steps.slice(0, at + 1).join("."))).join(" › ");
}

/**
 * What a value should be rendered as, schema first.
 *
 * The one place the precedence lives, so "declared beats guessed" is a
 * property of the code rather than of every call site remembering.
 */
export function quantityFor(node, key) {
  const hints = hintsOf(node);
  if (hints[INSTANT]) return "instant_us";
  const declared = hints[QUANTITY];
  if (declared) return declared;
  const guessed = guessQuantity(key);
  if (guessed && typeof console !== "undefined" && globalThis.BGA_STRICT_HINTS) {
    // Dev-mode complaint: an undeclared key the renderer had to guess
    // about is a gap in the published schema, and the schema is what
    // every other consumer reads.
    console.warn(`bga: ${key} has no bga:quantity; guessed ${guessed}`);
  }
  return guessed;
}

//: `UX-4635`: what `violations` holds besides records that disagree: a machine that did not fit the work, and a build that stopped.
const UNFIT = new Set(["cpu_budget_exceeds_host_capacity", "resource_oversubscription", "resource_undersubscription", "dispatch_oversubscription", "memory_oversubscription"]);
export function doubts(payload) {
  const kinds = (payload?.violations ?? []).map((row) => (UNFIT.has(row?.type) ? "unfit" : row?.type === "build_failed" ? "stopped" : "apart"));
  const count = (kind) => kinds.filter((one) => one === kind).length;
  return { apart: count("apart"), unfit: count("unfit"), stopped: count("stopped") };
}
