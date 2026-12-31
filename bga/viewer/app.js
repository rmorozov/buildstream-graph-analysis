// UX-193: render the schema, not the report.
//
// The load-bearing property is that this file contains no list of the
// report's fields. It asks the schema what a key *is* - a duration, a
// share, a findings array, a table with these columns - and renders
// accordingly. A field added to `analyze/v1` therefore appears here
// with no edit to this file, and a field the schema does not describe
// still renders, generically, rather than vanishing.
//
// The corollary is the constraint Direction 7 wanted: anything the
// viewer should show has to enter the published schema first, where the
// text renderer, CI and every external consumer get it too.

// UX-337: `app.js` keeps the seam it was named for - boot, the handoff,
// the findings block, the section router - and hands the other two to
// modules below it. Each is named symbol by symbol rather than
// re-exported through one file: the export's `_module_order` walks
// `import` lines, and a re-export is a module it would never inline
// (`UX-199`).
import { elementAnchor, served, safeStorage } from "./primitives.js";
import { el, headDoors, quantity, typesetAlways } from "./format.js";
import { handOff, deepLink, tracedSize, openTab, perfettoCanFetch,
         PERFETTO_FRIENDLY_URL } from "./perfetto.js";
import { cardBody, elementUids, ensureElementSection, pressedRow, renderElementHistory, renderElementSections, seatCards, seatOf, uidForAnchor } from "./element.js";
import { anchor, collapsible, currentChapter, jumpTargets, paletteResults, runSelector, scrollspy, stepper, toc } from "./nav.js";
import { applyFolds, applyRole, chapters, drawParts, fileInChapter, foldAnswers, foldParts, foldSnapshot, foldTwins, revealAndLand, setAllOpen } from "./chapters.js";
import { jsonToggles } from "./rawjson.js";
import { contained } from "./controls.js";
import { applyView, joinHash, openFolds, shutFolds, splitHash, viewLink,
         wireViewState, copyFormatBox } from "./viewstate.js";
import { applyFocus, applyMarks, clearFocus, driveFilters, focusedElement, readMarks,
         renderFocusBar, renderMarkSummary } from "./focus.js";
import { copy, elementsDrawn } from "./tables.js";
import { render } from "./sections.js";
import { filterSection, nameTable, renderStructured, TABLE_OPENS_BOUNDED_ABOVE } from "./structured.js";
import { decisionInvestigation, investigate, investigateButton, markSince, seatFindings, traceUrl } from "./findings.js";
import { partCompare, renderBand, renderBandUnavailable, renderCulprits, renderTrend } from "./part_compare.js";
import { partChange, partElements, renderBlastOffline, renderBlastSearch, renderRebuilds } from "./part_elements.js";
import { renderDecision, renderEdgeWhatIf, renderHorizon } from "./part_first.js";
import { partTime, renderCriticalPath, renderOverview } from "./part_time.js";
import { partTrust, renderEvidence, renderInvestigation, renderProvenanceRecords } from "./part_trust.js";
import { renderQuestions } from "./perfetto_questions.js";
import { partMachine } from "./part_machine.js";
import { fillRows, fillWhenIdle } from "./rows.js";

const PAGE_PARTS = [partChange, partCompare, partTime, partMachine, partElements, partTrust];
// `UX-337`: the two chapters that moved out of `views.js`. Named
// directly, one import per file - `views.js` could re-export them, but
// the export's `_module_order` walks `import` lines and a re-export is
// a module it would never inline (`UX-199`).
// UX-302: the second of §1's two deliberate raw-JSON sites - the one
// the reader asks for, per section, because pasting a section into an
// issue is what people do with a report.
// UX-334: `name` and `id` on every control the page builds - see the
// measured counts in the module.

// `UX-1037` (§3k): a bespoke element list past the table bound is §1's own.
const bounded = (key, items) => (items.length > TABLE_OPENS_BOUNDED_ABOVE
  ? renderStructured(key, items) : null);

/** Type-ahead over section names and element uids. Scrolls; never filters. */
/**
 * UX-255: which build measured this run.
 *
 * `UX-249`'s producer stamp. `UX-828` (styleguide §3i) moved it into
 * the footer, off the sticky header it used to cost on every screen.
 *
 * An unstamped run - every artifact written before `UX-249` - says so,
 * because "we do not know which build wrote this" and "this build"
 * must not look alike.
 */
/**
 * `UX-394`/`UX-1047`: what a run is called. `run.json`'s own `name` is
 * the served directory's basename, which is `"run"` both for a stored
 * snapshot (`<store>/<stamp>/run`, where the stamp is what a reader
 * wants) and for a bare `run` dir with no store above it (an export's
 * `into/snapshot/run`, where "snapshot" is only the export's own copy
 * directory) - so that case reads one path segment up only when it is
 * actually a stamp, never on the strength of the basename alone.
 * Shared by the h1 and the run picker's `current`, which used to
 * compute this on its own.
 */
//: `bga/run_store.py`'s `_STAMP` ("%Y%m%dT%H%M%SZ"), the only pattern
//: the store writes a snapshot directory by - plus `new_snapshot_dir`'s
//: own `-NN` disambiguator for two snapshots inside one second.
const _STAMP_RE = /^\d{8}T\d{6}Z(-\d{2})?$/;

export function runDisplayName(run) {
  if (run?.name !== "run") return run?.name;
  const parent = String(run?.run ?? "").split("/").filter(Boolean).slice(-2, -1)[0];
  return _STAMP_RE.test(parent ?? "") ? parent : run.name;
}

/**
 * `UX-828` (styleguide §3i): the header's middle line - the run's
 * alias and, when the capture recorded one, its start instant. The
 * path this used to hold moves to `run_instance` (`UX-285`, already
 * generic-rendered from `payload.run_instance.run_dir`) and onto the
 * h1's `title`, so a reader who wants it still has it.
 *
 * `UX-1047` (styleguide §6e.1): the page's one `h1` is the run, not
 * the wordmark - `#run-name` is now the h1 itself, and an absent
 * `run.json` says so rather than showing nothing.
 */
export function stampIdentity(doc, payload, run) {
  const heading = doc.getElementById("run-name");
  // `UX-4483`: what was built names a run nobody named; its stamp is the instant beside it.
  const [target, ...more] = (run?.name === "run" && payload?.run_instance?.targets) || [];
  if (heading) heading.textContent = target ? `Build of ${target}` + (more.length ? ` and ${more.length} more` : "")
    : runDisplayName(run) || "unnamed run";
  const instant = doc.getElementById("run-instant");
  const started = payload?.run_instance?.started_at;
  if (instant) instant.textContent = started ? ` — ${started}` : "";
  const path = run?.run ?? "";
  const pathSlot = doc.getElementById("run-path");
  if (pathSlot) pathSlot.textContent = path;
  if (heading) {
    if (path) heading.setAttribute("title", path);
    else heading.removeAttribute("title");
  }
}

/** `UX-2927`: `--head` is the header's own height, so an anchor clears it whatever it holds. */
function holdTheHead(doc) {
  const header = doc.querySelector?.("body > header");
  if (!header || typeof ResizeObserver !== "function") return;
  new ResizeObserver(() => doc.body.style.setProperty("--head", `${Math.ceil(header.getBoundingClientRect().height)}px`))
    .observe(header, { box: "border-box" });
}

export function stampHeader(doc, payload, run) {
  const slot = doc.getElementById("version-line");
  if (!slot) return;
  const stamp = payload?.producer;
  const version = typeof stamp?.version === "string" ? stamp.version : null;
  const tool = typeof stamp?.tool === "string" ? stamp.tool : "bga";
  slot.textContent = version
    ? `measured by ${tool} ${version}`
    : "measured by an unrecorded build (written before bga stamped its version)";
  // `UX-533`: and *which* analysis is on this page - the same question
  // one step in, so it goes on the same line rather than in a banner.
  const said = analysisSentence(run?.analysis);
  if (said) {
    slot.append(` \u2014 ${said}`);
    slot.setAttribute("data-analysis-source", run.analysis.source);
    slot.setAttribute("data-analysis-stale",
                      run.analysis.stale ? "true" : "false");
  }
  slot.hidden = false;
}

/**
 * `UX-533`: the page says whose analysis it is showing.
 *
 * `bga view` served `published_analysis(run) or _analyze_now(run)` and
 * the two rendered identically, so every payload key a later round
 * added was missing from every existing run with nothing on the page to
 * say so. The staleness test is `UX-249`'s contract set, computed in
 * `tools/bga_view.py`; this only spells it. `UX-1367`: a version that
 * moved with no contract moving gets its own, shorter sentence.
 */
export function analysisSentence(note) {
  if (!note?.source) return null;
  if (note.source === "view") return `analysed here by bga ${note.this_build}`;
  const by = note.stored_producer && note.stored_producer !== "unstamped"
    ? `by bga ${note.stored_producer}` : "by an unrecorded build";
  if (!note.stale) return `analysed at capture ${by}`;
  const absent = note.sections_absent?.length ?? 0;
  const moved = note.contracts_moved?.length ?? 0;
  if (note.version_moved && !moved) {
    return `analysed at capture ${by}; this is bga ${note.this_build}, `
      + `whose analysis may differ \u2014 re-run with \`${note.reanalyse}\``;
  }
  const why = moved
    ? `${moved} of the contracts it records have moved since`
    : "it records no contract set, so what it is missing cannot be checked";
  return `analysed at capture ${by}; ${why}, and ${absent} of the `
    + `${note.sections_declared} sections this build always publishes are `
    + `absent \u2014 re-run with \`${note.reanalyse}\``;
}

/**
 * UX-254: on a narrow viewport the rail folds to its title.
 *
 * The stylesheet does the hiding - this only owns the state and the
 * click, so a browser that never matches the media query never sees a
 * folded rail. Folded by *default* below the breakpoint, because a
 * phone opening on a table of contents is the same defect this item is
 * about at a different width; expanded above it, because `UX-199`'s
 * point stands when there is room.
 *
 * Guarded rather than assumed: `matchMedia` is absent in the node
 * harness the viewer guards boot the page in, and a missing browser
 * API must not stop the page rendering.
 */
export function foldOnNarrow(nav, doc) {
  const title = nav.querySelector?.(".toc-title");
  if (!title) return;
  const narrow = doc.defaultView?.matchMedia?.("(max-width: 60rem)");
  const apply = (folded) => {
    nav.setAttribute("data-folded", folded ? "true" : "false");
    title.setAttribute?.("aria-expanded", folded ? "false" : "true");
  };
  // Wide, the rail never folds: a disabled button is no dead tab stop.
  const settle = (isNarrow) => {
    apply(isNarrow);
    title.disabled = !isNarrow;
  };
  settle(Boolean(narrow?.matches));
  nav._fold = apply; // `UX-1208`: Back folds the rail as its entry found it.
  title.addEventListener?.("click", () => {
    apply(nav.getAttribute("data-folded") !== "true");
  });
  // UX-1171: a press that lands on a section folds the rail first; a chapter row keeps it open to choose one.
  nav.addEventListener?.("click", (event) => {
    if (narrow?.matches && event.target?.closest?.("a[href^='#'],[data-all],[data-step]")) apply(true);
  }, true);
  // UX-998: Escape folds the narrow list back to its toggle; wide, the rail stays open and the title disabled.
  nav.addEventListener?.("keydown", (event) => {
    if (event.key !== "Escape") return;
    apply(!title.disabled);
    title.focus();
  });
  // `addEventListener` on a MediaQueryList is the modern spelling and
  // the only one worth carrying; a browser without it keeps whatever
  // the first `apply` decided, which is correct for its width.
  narrow?.addEventListener?.("change", (event) => settle(event.matches));
}

export function wireJumpBox(nav, root, payload, context = {}) {
  const targets = jumpTargets(root, payload, nav, elementUids(payload));
  const box = document.createElement("input");
  box.setAttribute("type", "search");
  box.setAttribute("id", "jump");
  // UX-334: an `id` alone satisfies the browser here; the `name` is
  // set anyway so every control this page builds carries both and the
  // guard can say so without an exception list.
  box.setAttribute("name", "jump");
  box.setAttribute("placeholder", "Jump to…");
  box.setAttribute("aria-label", "Jump to a section, element or binary");
  const list = document.createElement("ul");
  list.className = "jump-hits";
  // `UX-1176`: mounted empty, so "Nothing matches" is announced and names the box.
  const none = document.createElement("p");
  none.className = "jump-none muted";
  none.setAttribute("id", "jump-none");
  none.setAttribute("role", "status");
  box.setAttribute("aria-describedby", "jump-none");

  const go = (target) => {
    if (target.kind === "rail") { target.link.click(); return; }
    // `UX-1220`: the rail's navigation step, so Back keeps the place read before the rail opened.
    context.navigate?.(nav, true);
    if (target.kind === "element") {
      // `UX-1179`: an element's place is its card, built, opened and landed as a pasted anchor is.
      history.replaceState(null, "", joinHash(elementAnchor(target.key), splitHash(location.hash).query));
      window.dispatchEvent(new Event("hashchange"));
      return;
    }
    const escaped = CSS?.escape?.(target.key) ?? target.key;
    const row = () => document.getElementById(target.section)?.querySelector(`[data-binary="${escaped}"]`);
    // `UX-1177`, `UX-1225`: a binary's own table is filtered to it, mounted or not, so the jump lands on it.
    if (target.kind === "binary") filterSection(document, target.section, `binary:${target.key}`);
    const node = target.kind === "section"
      ? document.getElementById(target.key)
      : row() ?? document.getElementById(target.section);
    if (!node) return;
    // UX-347: a folded chapter is not a wall. Every way in opens it
    // first - here, on a rail link, and on a pasted `#anchor` - so the
    // fold costs the interaction §3b already budgets and never a
    // section a reader cannot reach.
    // `UX-1177`: no smooth scroll, which the settle re-lands mid-flight, short of a target that moves.
    revealAndLand(node);
    node.setAttribute("data-jumped", "true");
    setTimeout(() => node.removeAttribute("data-jumped"), 1600);
    // UX-671: the jump box has no `<a href>`, so nothing writes the
    // anchor the way a rail link's own navigation does - written here,
    // and `wireViewState`'s delegated "change" recaptures the rest.
    const key = target.kind === "section" ? target.key
      : node.closest?.("[data-section]")?.getAttribute("data-section");
    if (key) {
      history.replaceState(history.state, "", joinHash(key, splitHash(location.hash).query));
      root.dispatchEvent?.(new Event("change", { bubbles: true }));
    }
  };

  // UX-223: the same box, offering what the page can already do with
  // the thing being typed. `rows` is the flat keyboard order over the
  // grouped display, so `ArrowDown` moves through what a reader sees.
  let rows = [];
  let active = -1;
  const clear = () => { box.value = ""; list.replaceChildren(); none.textContent = ""; rows = []; active = -1; };
  const highlight = () => {
    rows.forEach((row, i) => {
      if (i === active) row.node.setAttribute("data-active", "true");
      else row.node.removeAttribute("data-active");
    });
  };
  const run = (row) => {
    if (!row) return;
    if (row.target) go(row.target);
    else if (row.action) act(row.action);
    clear();
  };
  const act = (action) => {
    if (action.focus) {
      context.navigate?.(nav, true);
      applyFocus(root, action.element);
      root.querySelector?.("[data-role=focus-bar]")?.scrollIntoView?.();
      root.dispatchEvent?.(new Event("change", { bubbles: true }));
      return;
    }
    // Everything else is a place in the document; the affordance the
    // action names already exists there, and this navigates to it.
    go({ kind: "element", key: action.element });
  };

  const render = () => {
    const groups = paletteResults(targets, box.value, payload, context);
    list.replaceChildren();
    none.textContent = "";
    rows = [];
    active = -1;
    for (const [name, entries] of [["ELEMENT", groups.elements],
                                   ["ACTIONS", groups.actions],
                                   ["BINARY", groups.binaries],
                                   ["SECTIONS", groups.sections]]) {
      if (!entries.length) continue;
      const heading = document.createElement("li");
      heading.className = "palette-group";
      heading.setAttribute("data-group", name);
      heading.textContent = name;
      list.append(heading);
      for (const entry of entries) {
        const item = document.createElement("li");
        const button = document.createElement("button");
        button.setAttribute("type", "button");
        if (entry.kind) {
          button.textContent = entry.text;
          button.setAttribute("data-jump", entry.key);
          if (entry.facts) {
            // UX-223 clause 4: read, never recomputed.
            const facts = document.createElement("span");
            facts.className = "palette-facts";
            facts.setAttribute("data-duration-us",
                               String(entry.facts.duration_us ?? ""));
            facts.textContent = [
              entry.facts.duration_us !== null
                ? quantity(entry.facts.duration_us, "duration_us") : null,
              entry.facts.share_of_path !== null
                ? `${(entry.facts.share_of_path * 100).toFixed(1)}% path` : null,
              entry.facts.saving_us !== null
                ? `saves up to ${quantity(entry.facts.saving_us, "duration_us")}` : null,
            ].filter(Boolean).join(" · ");
            button.append(facts);
          }
          rows.push({ node: item, target: entry });
        } else {
          button.textContent = entry.label;
          button.setAttribute("data-action", entry.id);
          button.setAttribute("data-element", entry.element);
          rows.push({ node: item, action: entry });
        }
        const row = rows[rows.length - 1];
        button.addEventListener("click", () => run(row));
        item.append(button);
        list.append(item);
      }
    }
    // `UX-1170`: typed and nothing found is said, not an empty list over the rail.
    if (!rows.length && box.value.trim()) none.textContent = `Nothing matches "${box.value.trim()}".`;
  };

  box.addEventListener("input", render);
  box.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (!rows.length) return;
      event.preventDefault?.();
      const step = event.key === "ArrowDown" ? 1 : -1;
      active = active < 0 ? (step > 0 ? 0 : rows.length - 1) : (active + step + rows.length) % rows.length;
      highlight();
      return;
    }
    if (event.key === "Escape") { clear(); return; }
    if (event.key !== "Enter") return;
    run(active >= 0 ? rows[active] : rows[0]);
  });

  // UX-284 item 3: at the top of the rail, not after the section list.
  // The jump box is the page's *coarse* navigation - the control a
  // reader reaches for before they know which section they want - and
  // appending it put it below thirty-odd entries, measured at y=1236 on
  // an 18.8-screen report whose first screen ends at 900.
  const title = nav.querySelector?.(".toc-title");
  if (title && typeof title.after === "function") title.after(box, list, none);
  else nav.prepend?.(list) ?? nav.append(box, list, none);
  if (!box.parentNode) nav.prepend(box, list, none);
  return { targets, box, list, none, render, rowsOf: () => rows };
}

// ------------------------------------------------------------------ boot

//: `UX-521`: how often the page asks the server whether Perfetto has
//: fetched, and for how long. Two seconds is slower than a spinner on
//: purpose - the answer changes at most once - and the ceiling exists
//: because a poll nobody stops is the console noise `UX-334` removed.
export const FETCH_POLL_MS = 2000;
export const FETCH_POLL_LIMIT = 150;   // 5 minutes at the interval above

//: `UX-521`: the route that answers. Kept in step with
//: `tools/bga_view.py`'s `TRACE_STATUS_NAME` by a guard, the way
//: `PERFETTO_ORIGIN` is - nothing else would notice a drift, and the
//: page would quietly go back to saying nothing.
export const TRACE_STATUS_URL = "trace-status.json";

/**
 * Watch this server for Perfetto's own fetch of the trace, and say so.
 *
 * The deep link hands Perfetto a URL and returns, so the page has no
 * callback and no `postMessage` - the only evidence that anything is
 * happening is the `GET` arriving here. Two answers, and they are the
 * two the reader cannot otherwise tell apart:
 *
 * - the fetch has not happened: keep the waiting sentence, because the
 *   tab may still be starting up;
 * - the fetch has completed: say so, and name what is left, which is
 *   Perfetto's parse and not ours to predict.
 *
 * Stops on the first success, on an error, or at the ceiling. It does
 * *not* stop when the tab is hidden: the reader watching Perfetto load
 * is exactly the reader this sentence is for, and the tab they came
 * back to would have stopped asking.
 */
export function watchTheFetch(status, mib, deps = {}) {
  const {
    fetchIt = (u) => fetch(u),
    setLater = setTimeout,
    announce = announceHandoff,
    // Resolved against the document rather than left relative: `fetch`
    // is the one call in this file that would read a bare relative URL
    // differently from the `new URL(..., location.href)` every other
    // route here goes through.
    url = new URL(TRACE_STATUS_URL, location.href).href,
    limit = FETCH_POLL_LIMIT,
    every = FETCH_POLL_MS,
  } = deps;
  let tries = 0;
  const ask = async () => {
    if (tries++ >= limit) return;
    let answered = null;
    try {
      const response = await fetchIt(url);
      answered = await response.json();
    } catch {
      // The server is gone, or the page is being torn down. Neither is
      // worth a console line: the sentence already on screen is still
      // true, and this was only ever going to improve on it.
      return;
    }
    if ((answered?.fetches ?? 0) > 0) {
      announce(status,
        `${mib} MiB — Perfetto has fetched the whole trace from here. ` +
        `It is parsing now; the tab fills in when it finishes.`);
      return;
    }
    setLater(ask, every);
  };
  setLater(ask, every);
  return ask;
}

/**
 * `run` is the `run.json` payload: `UX-299` publishes the size
 * threshold in it, so the page applies the server's number rather than
 * keeping a second copy of it.
 */
/**
 * `UX-451`: where a hand-off state is drawn depends on how long it is.
 *
 * `#handoff` lives inside `#actions-group`, which `app.js` moves into
 * the 240px sticky rail at boot - 208px of column. The short states
 * ("sent 42.1 KiB") belong there, beside the control they are about.
 * The two refusals do not: they are ~300 characters, which is twenty
 * lines in that column, on the screen of the reader who has just had
 * something fail. Measured served on `with_timeline` with the refusal
 * forced, the group went from 106px to **408px** at 1440x900 and from
 * 62px to 248px at 390x844 - 80% of the rail on a phone.
 *
 * So they are drawn in `#handoff-refusal`, a sibling of the group and
 * therefore left behind in the content column when the group travels.
 * `UX-326` makes the sentence a contract: this decides *where* it is
 * drawn and never a word of it. Nothing is split between the two -
 * exactly one of them holds the state at a time, which is why the
 * short path clears the banner and the long path clears the line.
 *
 * The classification is the call site's, not a character count. The
 * code knows which branch is a refusal; a threshold on `length` would
 * be a number nobody could argue.
 */
export function announceHandoff(status, text, { refused = false } = {}) {
  const banner = document.getElementById("handoff-refusal");
  if (!banner) {
    // A page from before this element existed. One line, in the rail,
    // is what it had - a refusal that renders nowhere is worse than a
    // refusal that renders badly.
    status.textContent = text;
    return;
  }
  // UX-1202: an alert while it holds a refusal, no live region at rest.
  if (refused) {
    banner.textContent = text;
    banner.setAttribute("role", "alert");
    banner.hidden = false;
    status.textContent = "";
  } else {
    banner.textContent = "";
    banner.removeAttribute("role");
    banner.hidden = true;
    status.textContent = text;
  }
}

export function wireTheHandoff(run = {}) {
  const actions = document.getElementById("actions");
  const button = document.getElementById("perfetto");
  const status = document.getElementById("handoff");
  const fallback = document.getElementById("perfetto-link");
  if (!actions || !button) return;
  actions.hidden = false;

  // UX-198: the deep link only works when something is serving the
  // trace over http for Perfetto to fetch. An export is a `file://`
  // document with the trace inlined as a data: URL, and nothing can
  // fetch that cross-origin - so the link is shown in served mode and
  // stays hidden in an export, rather than shipping a link that 404s
  // for exactly the readers least able to debug it.
  const url = traceUrl();
  const absolute = new URL(url, location.href);
  const served = absolute.protocol === "http:" || absolute.protocol === "https:";
  // `UX-314`: served is not enough. The deep link makes *Perfetto*
  // fetch this URL, so it is Perfetto's own `connect-src` that decides
  // - and over plain http that allows two origins, neither of which is
  // the ephemeral port `bga view` binds by default. A link that is
  // always refused is worse than no link: it fails in a console the
  // reader has no reason to open.
  const fetchable = served && perfettoCanFetch(absolute.href);
  if (fallback && fetchable) {
    fallback.href = deepLink(absolute.href);
    fallback.parentElement.hidden = false;
  }
  // `UX-314`: the route that needs nobody's permission. Shown whenever
  // there is a server behind the trace, because both other transports
  // can be refused - the deep link by Perfetto's CSP, the tab-to-tab
  // post by the size threshold - and Perfetto's drag-and-drop is
  // refused by neither.
  const download = document.getElementById("trace-download");
  if (download && served) {
    download.href = absolute.href;
    download.parentElement.hidden = false;
  }

  // UX-299: the threshold above which the trace is fetched by Perfetto
  // rather than copied through this page. Published by the server so
  // there is one number with one explanation, not two copies of it.
  const inlineMax = Number(run?.trace_inline_max_bytes ?? Infinity);

  button.addEventListener("click", async () => {
    announceHandoff(
      status, "opening ui.perfetto.dev — sent tab to tab, not uploaded…");
    // `handOff` opens the tab before its first `await` (UX-198), so
    // this must call it without one - no `await` may come first in
    // this handler, or the click's activation is gone before the open.
    // The same rule applies to the deep-link path below: the tab is
    // opened here, synchronously, and only then is the size asked for.
    let tab = null;
    try {
      // `UX-672`: `openTab` throws synchronously on a blocked pop-up,
      // and that throw must land in this `catch` - the only site that
      // announces a refusal - rather than escape the handler uncaught.
      tab = served ? openTab({}) : null;
      if (tab) {
        // UX-299: a `HEAD`, which reads no trace bytes at all. Over the
        // threshold, the deep link is the transport: Perfetto fetches
        // from this server itself, so nothing is materialised in this
        // page and nothing is structured-cloned across the boundary.
        const size = await tracedSize(url, {});
        if (size !== null && size > inlineMax) {
          // `UX-314`: only when Perfetto is actually allowed to fetch
          // it. Navigating the tab to a link its CSP will refuse loses
          // the trace into an empty Perfetto and says nothing - which
          // is the failure this whole path existed to avoid.
          if (fetchable) {
            tab.location = deepLink(absolute.href);
            // Not a refusal: the trace is opening, by the other
            // transport. Short, and it belongs beside the control.
            const mib = (size / 1048576).toFixed(1);
            announceHandoff(
              status,
              `${mib} MiB — over the ` +
              `${(inlineMax / 1048576).toFixed(0)} MiB this page will copy, ` +
              `so Perfetto is fetching it from here directly. A trace this ` +
              `size takes minutes, and its tab stays blank until it has.`);
            // `UX-521`: without this the sentence above is the page's
            // last word, and it reads the same whether Perfetto is
            // parsing gigabytes or never asked.
            watchTheFetch(status, mib);
            return;
          }
          tab.close?.();
          announceHandoff(
            status,
            `${(size / 1048576).toFixed(1)} MiB — over the ` +
            `${(inlineMax / 1048576).toFixed(0)} MiB this page will copy, ` +
            `and ui.perfetto.dev may not fetch ${absolute.origin} ` +
            `(its own connect-src allows https, 127.0.0.1:9001 and ` +
            `localhost:8080 only). Re-run with --port 8080 and open ` +
            `${PERFETTO_FRIENDLY_URL} — or save the trace below and drag ` +
            `it into ui.perfetto.dev.`,
            { refused: true });
          return;
        }
      }
      // The tab opened above is handed over rather than closed and
      // reopened: a second `window.open` after an `await` is the
      // pop-up a browser blocks (`UX-198`).
      const { bytes } = await handOff(url, "bga timeline",
                                      tab ? { tab } : {});
      announceHandoff(status, `sent ${(bytes / 1024).toFixed(1)} KiB`);
    } catch (error) {
      tab?.close?.();
      // A thrown message is whatever threw it - unbounded, and always
      // a failure. It goes where the other refusal goes rather than
      // being sorted by how long it happens to be this time.
      announceHandoff(status, String(error.message ?? error),
                      { refused: true });
    }
  });
}

// UX-195: inline first, fetch second - one code path, so the exported
// file and the served page cannot render differently. `bga view
// --export` writes the same payloads into `<script
// type="application/json">` blocks; everything below is identical
// either way, which is the point.
export function inlined(name) {
  const node = document.getElementById(`bga-${name}`);
  if (!node) return null;
  try {
    return JSON.parse(node.textContent);
  } catch (error) {
    return null;
  }
}

/**
 * `UX-529`: the same payload, compacted.
 *
 * The data half of an export is linear in the element population and
 * `EXPORT_BUDGET_B` was the only bound above it - 628 KB at 1,202
 * elements, 2.0 MB at 4,002. Past `DATA_COMPACT_MIN_B` the export
 * writes one gzip'd, base64'd `application/octet-stream` block
 * instead of JSON text, which is the same document at a tenth of the
 * bytes and is what a per-class budget can be met with.
 *
 * `null`, never a throw: an absent block and an unreadable one are
 * both "not here", which is what `load` below is asking.
 */
export async function inflated(name) {
  const node = document.getElementById(`bga-${name}-gz`);
  const packed = (node?.textContent ?? "").trim();
  if (!packed) return null;
  try {
    const bytes = Uint8Array.from(atob(packed), (c) => c.charCodeAt(0));
    const stream = new Response(bytes).body
      .pipeThrough(new DecompressionStream("gzip"));
    return JSON.parse(await new Response(stream).text());
  } catch (error) {
    return null;
  }
}

/**
 * `UX-334`: does this page have that payload, without asking for it.
 *
 * `compare`, `store` and `store-aggregate` are optional by design -
 * a first run has no predecessor, a run outside a project has no
 * store - and the page used to discover that by fetching each one and
 * catching the 404. Three console errors on every boot of every served
 * report, which is three lines of noise that a real error has to be
 * noticed among. The manifest is published by `bga view` on both sides
 * (`_offered` in `bga_view.py`), so the question is answerable locally.
 *
 * A run document with no `payloads` key predates this and gets the old
 * behaviour: probe, and treat a failure as absence. An export made by
 * an older `bga view` and opened in a newer page still renders.
 */
export function offered(run, name) {
  if (inlined(name) !== null) return true;
  // `UX-529` added a `bga-<name>-gz` branch here and it was dead:
  // `_offered` derives the manifest from the documents being
  // embedded, so a compacted payload is listed exactly as a plain one
  // is, and no mutation of the branch could redden anything.
  const listed = run?.payloads;
  if (!Array.isArray(listed)) return true;
  return listed.includes(name);
}

/**
 * An optional payload: null when the manifest says it is not here, and
 * null when it is here but will not parse. Never a thrown error and
 * never a request the manifest already answered.
 */
export async function optional(run, name) {
  if (!offered(run, name)) return null;
  return load(name, null).catch(() => null);
}

/**
 * `UX-394`: the `?run=` the current URL carries, or `""`.
 *
 * Read from `location` rather than remembered, so a reader who edits
 * the URL, follows a link or presses Back gets the run the URL names -
 * which is what makes the selection shareable at all.
 */
export function runQuery() {
  const search = globalThis.location?.search ?? "";
  const stamp = new URLSearchParams(search).get("run");
  return stamp ? `?run=${encodeURIComponent(stamp)}` : "";
}

export async function load(name, fallback = null) {
  const here = inlined(name);
  if (here !== null) return here;
  try {
    // `UX-529`: before the network, because an export that compacted
    // this document has no network to fall back to.
    const packed = await inflated(name);
    if (packed !== null) return packed;
    // `UX-394`: the run selection travels on every document fetch.
    // `?run=<stamp>` is the page's state (`UX-211`), and a page that
    // asked for `report.json` without it would render the run the
    // server was started on while its own selector said otherwise -
    // two answers to one question, from one URL.
    const response = await fetch(`${name}.json${runQuery()}`);
    if (!response.ok) throw new Error(String(response.status));
    return await response.json();
  } catch (error) {
    if (fallback !== null) return fallback;
    throw error;
  }
}


async function boot() {
  const root = document.getElementById("report");
  typesetAlways(document.body);
  try {
    const [payload, schemas, run] = await Promise.all([
      load("report"),
      load("schemas"),
      load("run", {}),
    ]);
    stampIdentity(document, payload, run);
    // UX-255: what qualifies the run, beside what names it. A report is
    // usually read by someone it was sent to, and "which bga measured
    // this" (UX-249) is the first thing that decides whether the rest
    // is worth reading. Absent on a run written before the stamp
    // existed, and absent is shown as absent rather than guessed.
    stampHeader(document, payload, run);
    document.title = `bga — ${run.name ?? "report"}`;
    // `UX-2936`: every query a card offers reads this before it promises rows.
    if (run.trace_planes) document.body.setAttribute("data-trace-planes", run.trace_planes.join(" "));
    // UX-204: the investigate buttons exist only when there is a
    // timeline to investigate - `UX-194`'s dead-button rule, applied to
    // ten more buttons than it was written for. Passed in rather than
    // reached for, so `render` stays a pure function of what it is
    // given.
    render(payload, schemas[payload.schema], root,
           run.has_timeline ? investigate : null);
    // UX-196: the three views, each only when its payload is there.
    //
    // UX-203: from the *compare* document, which is what `renderBand`
    // has always needed - it reads `baseline_band` and
    // `candidate.total_duration_us`, neither of which an analyze
    // document has. Handing it `payload` meant it returned null every
    // time, so the band had never rendered for any user. `bga view`
    // now serves the comparison against the run before this one.
    const comparison = await optional(run, "compare");
    const band = comparison && contained(
      document, "band", "compare.json", () => renderBand(comparison));
    if (band) {
      root.append(band);
    } else if (run.comparison_unavailable) {
      // `UX-725`: the auto-picked baseline was refused (`UX-55`), not
      // merely absent - the page says so, once, where the band would
      // have been.
      root.append(renderBandUnavailable(run.comparison_unavailable));
    }
    // UX-221: and which elements put the candidate where the band says
    // it is. The band states the verdict, this states the cause, and
    // `chapters.js` is what puts them in that order - see the note on
    // `renderDecision` below.
    const culprits = comparison && contained(
      document, "culprits", "compare.json",
      () => renderCulprits(comparison, schemas[comparison.schema]));
    if (culprits) root.append(culprits);

    // UX-202: the overview above the sections, and the evidence header
    // above even that - what the capture can support, before any
    // number is believed. Prepended in reverse so evidence ends up
    // first.
    // UX-206: the chain drawn, hung off the overview's execution
    // segment - the "where did the time go" spine, as a list with
    // widths rather than a graph layout problem.
    // UX-1357: the chain card prices dropping one of its edges.
    const ask = (query) => async (value) => {
      const response = await fetch(`whatif.json?${query}=${[value].flat().map(encodeURIComponent).join(`&${query}=`)}${runQuery().replace("?", "&")}`);
      const answer = await response.json();
      if (!response.ok) throw new Error(answer.error ?? response.status);
      return answer;
    };
    const chain = contained(document, "critical_path", "report.json", () => {
      const card = renderCriticalPath(payload);
      const edge = card && renderEdgeWhatIf(payload, served() ? ask("drop_edge") : null, { run: run.command_run });
      // `UX-4623`: a question of its own, one press under the path, and a control on paper.
      if (edge) card.append(el("details", { class: "rest", "data-fold": "rest", "data-print": "held" }, el("summary", {}, "What would dropping one dependency on it save?"), edge));
      return card;
    });
    if (chain) root.append(chain);

    // `UX-4496`: the plan as bars with a box each. A prefix of it is published; any other choice is asked of a
    // server, or shown as the command where there is none (`UX-230`, `UX-199`).
    const horizon = contained(document, "horizon", "report.json", () => renderHorizon(payload, served()
      ? (elements) => ask("elements")(elements.join(",")) : null, { run: run.command_run, bounded }));

    // A plan that could not be drawn says so in its chapter, not inside a fold.
    if (horizon && horizon.id !== "horizon") root.append(horizon);
    const overview = contained(document, "overview", "report.json",
                               () => renderOverview(payload));
    if (overview) root.append(overview);
    const evidence = contained(document, "evidence", "report.json",
                               () => renderEvidence(payload));
    if (evidence) root.append(evidence);

    // UX-207: **first screen = decision, everything else = evidence.**
    // The reader knows what deserves attention before reading anything
    // that justifies it.
    //
    // **`chapters.js` is the ordering authority** (`UX-286`, and
    // `UX-301` for why this comment exists). It re-sorts the document
    // after everything here has rendered: a section goes in the chapter
    // that names it, and within a chapter in the order the chapter's
    // own list declares. So the calls in this function are plain
    // appends in source order and decide nothing about where a section
    // lands - five of them used to be `prepend`, and mutating one to
    // `append` changed the booted page not at all, which is how round
    // 40 found this. To move a section, edit `CHAPTERS`; a second
    // ordering mechanism here would be a mechanism nothing reads.
    //
    // The refusal banners `renderVerdict` produced are still above even
    // this; a run that is not a measurement says so before it offers a
    // decision drawn from it.
    // UX-226: the store is loaded before the decision panel now,
    // because `UX-227`'s "why this one" fold ends with what happened
    // to that element across the snapshots - and the element sections
    // below need it for the same reason. A run with no store simply
    // gets no history block, which is the same absence a store with no
    // slices produces. Loading earlier moves no DOM: the panel is
    // still placed by `chapters.js` and the sections still appended.
    const store = await optional(run, "store");
    // UX-234: and what the store says about itself as a distribution.
    // A separate document rather than a key of the listing: one row
    // per snapshot and one row per host class are different shapes,
    // and a page with no aggregate simply draws no band.
    const aggregate = await optional(run, "store-aggregate");
    const said = new Set();
    const decision = contained(document, "decision", "report.json", () =>
      renderDecision(payload,
      run.has_timeline ? (action) => decisionInvestigation(action, payload, said) : null,
      // UX-218: the clipboard helper, passed in so `views.js` keeps
      // having no dependency on `tables.js`.
      copy,
      // UX-227: the store and the schema, for the history line and the
      // verdict shapes inside each "why this one" fold.
      // `UX-669`: and the report's own schema, so a step's
      // `follows_from` renders as the target section's question rather
      // than its key.
      { plan: horizon?.id === "horizon" ? horizon : null, run: run.command_run, store, schema: schemas[store?.schema], comparison, refused: Boolean(run.comparison_unavailable),
        reportSchema: schemas[payload.schema], buildRate: run.build_rate }));
    if (decision) root.append(decision);
    // UX-216: one section per element the report discusses, appended
    // after everything that names an element has been drawn - the
    // cross-reference is read off the rendered document, so a section
    // added later joins it with no edit here.
    for (const node of renderElementSections(payload, root, {
      quantity, bounded,
      investigate: run.has_timeline
        ? (uid) => investigateButton({ title: `bga: ${uid}`, element: uid },
                                     investigate)
        : null,
    })) {
      if (store) {
        const uid = node.getAttribute?.("data-element");
        if (uid) {
          // Per element, so one element's malformed history costs that
          // element's line rather than every element's section.
          cardBody(node).append(contained(
            document, `element_history:${uid}`, "store.json",
            () => renderElementHistory(store, uid, schemas[store.schema])));
        }
      }
      root.append(node);
    }
    // UX-212: the schema, so the trend draws the shape the *contract*
    // assigns each verdict. UX-234: and the distribution the points
    // came from, drawn behind them from published figures only.
    const trend = store && contained(
      document, "store_trend", "store.json",
      // `UX-528`: the loader for the whole listing, injected the way
      // `copy` is - `views.js` imports nothing. The server offers
      // `store-all.json` only when the page's own copy is windowed, so
      // this resolves to `null` on a store the page holds entire.
      () => renderTrend(store, schemas[store.schema], aggregate,
                        () => optional(run, "store-all")));
    if (trend) root.append(trend);
    // UX-199: the blast box is a *transport* - it asks the server. An
    // export is a `file://` document with no server, so the box could
    // never answer there and shipped as a control that always errors.
    // Hidden in that mode, with the command to run instead.
    // UX-285: and placed beside `resource_blast`/`findings` rather than
    // appended, so the control sits where the question is asked.
    const rebuilds = renderRebuilds(payload, el);
    if (rebuilds) root.append(rebuilds);
    if (served()) {
      root.append(renderBlastSearch(async (target) => {
        const response = await fetch(
          `blast.json?target=${encodeURIComponent(target)}${runQuery().replace("?", "&")}`);
        const answer = await response.json();
        if (!response.ok) throw new Error(answer.error ?? response.status);
        return answer;
      }));
    } else {
      // `UX-348`: the same capability as a command this run can run,
      // read from the published `next_steps` - not `<target> <run>`
      // under a rail entry reading "Blast offline". `UX-286` files it
      // beside `resource_blast` in "What if I change this?", which is
      // where the served page offers to compute it.
      root.append(renderBlastOffline(payload, copy, el));
    }

    // UX-199: the export used to strip the link to the questions page
    // and leave nothing behind it - functionality lost rather than
    // moved. They are inlined here instead, from the same module
    // `sql.html` renders, so the two cannot drift.
    if (!served()) {
      // `UX-348`: the section says how to open the timeline, so it has
      // to know whether there is one - the same fact `UX-194`'s
      // dead-control rule gates the header button on.
      root.append(renderQuestions(el, {
        hasTimeline: Boolean(run.has_timeline),
        // UX-364: which planes are in the trace, so the lead names what
        // the reader sees. `UX-431`: and what the edges became.
        tracePlanes: run.trace_planes, flowLosses: run.trace_flow_losses,
        // `UX-530`: and why a plane is missing, when this file narrowed
        // rather than refused.
        timelineDegraded: run.timeline_degraded,
        // `UX-545`: and when it refused outright - what it refused, the
        // ceiling, and the recipe. Without these the page told a
        // refusal it had no build log.
        timelineOmitted: run.timeline_omitted,
        timelineRecipe: run.timeline_recipe,
        // `UX-369`: this run's own elements, and the one the report is
        // already pointing at. The three element-scoped queries used
        // to substitute `macro_micro`'s `core.bst` on every project.
        elements: elementUids(payload),
        element: payload.headline?.top_actions?.find((a) => a?.element_uid)?.element_uid ?? null }));
    }
    // UX-194: only when there is a timeline behind it. A dead button is
    // worse than no button - the run that has no Plane 2 log is exactly
    // the run whose user would spend a minute wondering what broke.
    if (run.has_timeline) wireTheHandoff(run);

    // UX-286: the chapters, over everything that has been appended -
    // the element sections (`UX-216`), the trend, the inlined
    // questions. Grouping is the last thing done to the document and
    // the first thing the rail reads, so the `toc` below lists
    // chapters rather than thirty-one fragments.
    //
    // This is also what puts `UX-285`'s identity blocks at the foot and
    // the blast control beside `resource_blast`: they are chapters
    // ("Which run is this?", "What if I change this?") and the table
    // declares their order. That item shipped `placeIdentityLast` and
    // `placeBlast` a day earlier; both are gone, because two mechanisms
    // deciding one order is how a page ends up with an order nobody can
    // predict.
    // `UX-357`: the provenance index gains a block per claim, before
    // the chapters file the sections. The same relationship `elements`
    // has with the element sections - an index over the population and
    // a detail block per row.
    renderProvenanceRecords(payload, root, schemas[payload.schema]);

    seatFindings(root);
    drawParts(root, PAGE_PARTS, { payload, comparison, schemas, run, store, aggregate, served: served(), later: (name) => optional(run, name), ask });
    chapters(root, document, payload, comparison, PAGE_PARTS);
    fillWhenIdle(root);
    markSince(root, comparison);
    for (const table of root.querySelectorAll?.("table") ?? []) nameTable(table);

    // UX-199: navigation, last, over whatever was rendered. Nothing
    // above changes; a reader who ignores all of it sees the same
    // report in the same order.
    anchor(root);
    // UX-302: before `collapsible`, so the collapse caret ends up first
    // in the heading - `collapsible` prepends and this appends.
    jsonToggles(root, { document });
    headDoors(root);
    foldTwins(root, el);
    foldAnswers(root, el);
    foldParts(root, el);
    // `UX-355`: the rail's pair drives both fold layers. It used to
    // drive only the sections, which are default-open - so "Expand all"
    // did nothing at all from a fresh load, and "Collapse all" shut the
    // sections of the one open chapter and left the rest folded.
    const controls = collapsible(root, {
      document, storage: served() ? safeStorage() : null,
      enclosing: (open) => { setAllOpen(root, open); seatCards(root); } });
    // `UX-668`: "anyone" wears every section's reader chips, muted -
    // run once here, over the folds `collapsible` just set, so it
    // reproduces the landed page (`applyRole(root, null)` already had
    // to, for the picker's own "back to anyone") and only adds the
    // chip text nothing has filled in yet.
    applyRole(root, null);
    const contents = toc(root, { document, controls });
    if (contents) {
      // UX-223: which actions this run can honestly offer. UX-194's
      // rule - an affordance whose precondition is absent is not shown
      // at all, rather than shown and dead.
      wireJumpBox(contents, root, payload, {
        navigate,
        hasTimeline: Boolean(run.has_timeline),
        hasBlast: location.protocol === "http:"
               || location.protocol === "https:",
      });
      // UX-211: the link that shows what I was looking at. Beside the
      // contents, because that is where the reader already goes to
      // reach for a section anchor.
      const share = el("button", { type: "button", class: "copy-view" },
                       "Copy link to this view");
      share.addEventListener("click", () => {
        copy(viewLink(root, location));
        share.textContent = "\u2713 copied";
        setTimeout(() => { share.textContent = "Copy link to this view"; }, 1200);
      });
      contents.append(el("p", { class: "toc-controls" }, share, copyFormatBox(el)));
      // UX-254/UX-255: after the heading, not before it. This used to
      // be `insertBefore(contents, document.body.firstChild)`, which
      // put 573px of navigation above the run's own name - so the page
      // opened on a table of contents and the reader scrolled to find
      // out which build they were looking at. DOM order is the reading
      // order a screen reader and a `Tab` key follow, so it is fixed
      // here rather than only in the grid.
      // `UX-317`: after the actions group, which is now its own block
      // below the header - so the reading order a screen reader and a
      // `Tab` key follow is identity, then how to open the timeline,
      // then the rail, then the report. That is the order this had
      // before the group moved out of the header, kept deliberately.
      const heading = document.querySelector("#actions-group")
        ?? document.querySelector("header");
      if (heading && typeof heading.after === "function") {
        heading.after(contents);
      } else {
        document.body.insertBefore(contents, document.body.firstChild);
      }
      document.body.setAttribute("data-has-toc", "true");
      foldOnNarrow(contents, document);
      holdTheHead(document);
      // `UX-399`: the rail says where the reader is - after it is in
      // the document, so the observer's first callback marks a link
      // that is already on screen. A no-op under the shim, which has no
      // `IntersectionObserver` and no layout to observe.
      scrollspy(root, contents);
      // `UX-393`: and a step through that order, in the rail rather
      // than in a banner - `UX-347`'s budget measures the reading
      // column, and a sticky bar costs it on every screen. After the
      // spy, because "next" is read off the mark the spy writes.
      stepper(root, contents);
      // `UX-394`: and which run this is, with the store's others one
      // choice away. Built from `store.json`, which only a served page
      // has - so an export renders no selector rather than a control
      // that cannot reach what it offers.
      runSelector(contents, store, {
        current: runDisplayName(run) ?? null,
      });
      // `UX-397`: **the handoff moves into the sticky rail.**
      //
      // Measured on the round-63 export: the button sat at y=137 in
      // the header of a 9,316 px page, and the decision to open the
      // trace is almost never made on the first screen - it is made
      // at a finding, four or five screens down, by which time the
      // control is 9,000 px behind the reader. `UX-368` put a query
      // on each finding for exactly that reason; the button that
      // opens the trace to run it did not follow.
      //
      // The whole group moves, not the button: `UX-282`'s rule is
      // that the fallback is not below the button that fails, and
      // `UX-317`'s is that a control's explanation lives with the
      // control. One node, so both hold by construction.
      //
      // At the *head* of the rail, not its foot. The rail scrolls on
      // its own axis (`max-height: 100vh; overflow-y: auto`), so a
      // control appended after 66 entries is only reachable after
      // scrolling the rail - measured at 1,697 px below the viewport
      // with the document scrolled to its end, which is the header's
      // defect moved one column left. Above the chapters it is in
      // view on every screen, which is the whole of what the item
      // asks for.
      const handoff = document.getElementById("actions-group");
      const map = contents.querySelector("ul.chapters");
      if (handoff && map) {
        contents.insertBefore(handoff, map);
      } else if (handoff) {
        contents.append(handoff);
      }
    }

    // UX-278: any element the page can name can be inspected.
    //
    // The detail sections above are capped (`UX-187`), and the cap is
    // right - rendering 1,202 blocks eagerly is what it exists to
    // prevent. What was wrong is that an Inspect anchor pointing past
    // the cap resolved to nothing: measured on the 1,202-element run,
    // 24 blocks for 1,202 elements and two anchors that consumed the
    // click and did nothing. A missing magnifier says "not here"; a
    // dead one says the page is broken.
    //
    // So the block is built when the anchor is followed, from the
    // payload the page already holds - no request, no second analyzer,
    // and Direction 7's boundary untouched, because it renders
    // published values rather than deriving any.
    //
    // Two ways in, because a reader arrives both ways: a click on an
    // Inspect anchor inside the report, and a pasted `#element-…` on a
    // fresh load or a `hashchange`.
    const elementOptions = {
      quantity, bounded,
      investigate: run.has_timeline
        ? (uid) => investigateButton({ title: `bga: ${uid}`, element: uid },
                                     investigate)
        : null,
    };
    const openElement = (id) => {
      if (!id || !id.startsWith("element-")) return null;
      if (root.querySelector(`[data-section="${id}"]`)) return null;
      const uid = uidForAnchor(payload, id);
      if (!uid) return null;
      const built = ensureElementSection(payload, root, uid, elementOptions);
      // UX-286: into its chapter, not onto the end of the document.
      // `UX-278` builds this block when the anchor is followed, which
      // is long after `boot` grouped everything - appended to the root
      // it would land below the chapter that closes the page.
      return built ? fileInChapter(root, built, document) : built;
    };
    root.addEventListener("click", (event) => {
      const row = pressedRow(event);
      if (row) {
        event.preventDefault();
        event.stopPropagation();
        const id = elementAnchor(row.getAttribute("data-element"));
        if (!openElement(id)) {
          const card = cardBody(document.getElementById(id));
          card.open = !card.open;
        }
        seatCards(root);
        return;
      }
      const link = event?.target?.closest?.("a.inspect");
      const href = link?.getAttribute?.("href") ?? "";
      if (href.startsWith("#")) openElement(href.slice(1));
    });
    // A card opened or shut by a fold of its own, Expand all, Focus or Back, and a table laid out again.
    root.addEventListener("toggle", (event) => { if (event.target.className === "element-row") seatCards(root); }, true);
    root.addEventListener("bga:rows", () => seatCards(root));
    root.addEventListener("bga:redraw", () => seatCards(root, true));
    for (const node of root.querySelectorAll?.("section[data-element]") ?? []) {
      node.addEventListener?.("beforematch", () => { cardBody(node).open = true; seatCards(root); });
    }
    seatCards(root);

    // UX-347: an anchor into a folded chapter opens it. One delegated
    // listener on the document rather than a handler per link: the
    // rail is one source of `#section` links, the palette another, the
    // findings' own "next step" a third, and a pasted link is a fourth
    // with no click at all. What they share is the target.
    const revealAnchor = (id) => {
      if (!id) return null;
      const find = () => document.getElementById(id) ?? root.querySelector?.(`[data-section="${id}"]`);
      const node = find() ?? (fillRows(root), find());
      node?._hydrate?.(); // UX-921: a shell's fragment materialises it.
      const card = node?.hasAttribute?.("data-element");
      if (card) cardBody(node).open = true;
      if (card) seatCards(root);
      const row = card ? seatOf(node) : null;
      // `UX-670`: and land again after the fold's real height is in.
      // The browser's own anchor scroll has already run against
      // `content-visibility`'s estimate by the time this fires.
      return node ? revealAndLand(row ?? node, undefined, row ? parseFloat(getComputedStyle(node).scrollMarginTop) || 0 : undefined) : null;
    };
    const fragment = (event) => event?.target?.closest?.("a[href^=\"#\"]")
      ?.getAttribute?.("href");
    // UX-1171: the folds and where the anchor sat, since a scrollY is stale once the folds' estimates settle.
    // UX-1350: and the line read, as its id'd block and the child path down to it: anchoring holds it still.
    const mark = (y = Math.max(0, document.querySelector("body > header")?.getBoundingClientRect().bottom ?? 0)) => {
      for (let i = 1; i < 200; i += 40) { // a gap between blocks names none
        let node = document.elementFromPoint?.(window.innerWidth / 2, y + i);
        if (!node?.closest?.("main [id]")) continue;
        const top = node.getBoundingClientRect().top, path = [];
        for (; !node.id; node = node.parentElement) path.unshift([...node.parentElement.children].indexOf(node));
        return { line: node.id, path, lineTop: top };
      }
    };
    const marked = (at) => at?.path?.reduce((node, i) => node?.children[i], document.getElementById(at.line));
    const here = () => ({ scrollY: window.scrollY, rail: document.querySelector(".toc")?.getAttribute("data-folded"),
      at: document.getElementById(splitHash(location.hash).anchor)?.getBoundingClientRect().top });
    // `UX-1208`: where the reader last stopped below the narrow rail, which they climb to the top to open.
    let read = null;
    let end = null;
    let stop = null;
    window.addEventListener?.("scrollend", () => {
      // A stop above the last one under the same hash is the climb to the rail, which keeps the place read;
      // a scrollY grown under a block that moved down is anchoring's, so still the climb (UX-1350).
      const climbing = read?.[0] === location.hash && end && (window.scrollY < end.scrollY
        || window.scrollY > end.scrollY && marked(end)?.getBoundingClientRect().top > end.lineTop);
      end = { ...here(), ...mark() };
      const place = [location.hash, end, Date.now()];
      if (document.querySelector(".toc")?.getBoundingClientRect().bottom < 0) [stop, read] = climbing ? [place, read] : [null, place];
    });
    // ...unless the reader dwelt there: a wheel's notches lull 600 ms, a reread lasts seconds.
    window.addEventListener?.("scroll", () => {
      if (Date.now() - stop?.[2] > 1000) read = stop;
      stop = null;
    });
    const keepPlace = (railed) => {
      // `UX-1203` follow-up: with no such place, an opened rail's reader is at the anchor.
      const place = !railed ? here() : read?.[0] === location.hash ? read[1] : { scrollY: window.scrollY, at: null };
      window.history.replaceState({ ...window.history.state, folds: foldSnapshot(root), sections: controls.shut(), open: openFolds(root), line: null, path: null,
        chapter: document.querySelector(".toc li[data-chapter][data-current]")?.dataset.chapter, ...place }, "");
    };
    // `UX-1203` follow-up: Chrome fires popstate inside a followed fragment link's click; that is no traversal.
    let following = false;
    // UX-1056: capture phase, so the snapshot precedes nav.js's own reveal.
    // UX-1158: a rail chapter press is navigation too, with an entry of its own.
    document.addEventListener?.("click", (event) => {
      if (pressedRow(event)) return;
      const chapter = event.target?.closest?.("[data-toc-chapter]")?.dataset.tocChapter;
      // `UX-1222`: Focus is one step Back, as Expand all is.
      const all = event.target?.closest?.("[data-all],[data-focus-element]");
      if (fragment(event)?.length > 1) {
        following = true;
        setTimeout(() => { following = false; }, 0);
      }
      if (fragment(event)?.length > 1 || chapter || all) {
        navigate(event.target?.closest?.(".toc"), all);
        if (chapter) {
          const next = joinHash(`chapter-${chapter}`, splitHash(location.hash).query);
          // UX-1178: a press on the entry already current is no new entry.
          window.history[next === location.hash ? "replaceState" : "pushState"](null, "", next);
        }
      }
    }, true);
    // `UX-1220`: one navigation step, for a press and for the jump box, which has no event target.
    function navigate(rail, push) {
      // Chrome's own restore lands after popstate and overrides it.
      window.history.scrollRestoration = "manual";
      keepPlace(rail?.getAttribute("data-folded") === "false"
        && rail.querySelector(".toc-title")?.disabled === false);
      // `UX-1203`: Expand all and Collapse all are one step Back, and Forward restores the entry they made.
      if (push) {
        window.history.pushState(null, "", location.href);
        setTimeout(() => keepPlace(false), 0);
      }
    }
    document.addEventListener?.("click", (event) => {
      const href = fragment(event);
      // `UX-1196`: a card's "Also in" link lands its element's row there, a folded one included.
      const uid = event.target?.closest?.("a[data-where]")?.closest?.("[data-element]")?.getAttribute("data-element");
      const box = uid && href ? document.getElementById(href.slice(1)) : null;
      box?._hydrate?.();
      const drawn = () => box?.querySelector?.(`tr[data-element="${CSS?.escape?.(uid) ?? uid}"]`);
      // `UX-4491`: a row its table holds back is shown through the table's own control, or by its filter past the ceiling.
      const held = box && !drawn() ? elementsDrawn(box).find(([named, , , body]) => body && named === uid)?.[3].parentNode : null;
      const more = held?.nextElementSibling;
      if (more?.matches(".more-rows:not([hidden])")) more.click();
      else if (held) filterSection(document, box.id, uid);
      const row = drawn();
      if (row) {
        event.preventDefault();
        window.history.pushState(null, "", joinHash(href.slice(1), splitHash(location.hash).query));
        // At the section's own margin, so the sticky header does not cover the row.
        revealAndLand(row, undefined, parseFloat(getComputedStyle(box).scrollMarginTop) || 0);
        return;
      }
      if (href && href.length > 1) revealAnchor(href.slice(1));
    });
    window.addEventListener?.("popstate", (event) => {
      if (following) { following = false; return; }
      const saved = event.state;
      // `UX-1203`: the entry's view, and no filter it lacks.
      const query = splitHash(location.hash).query;
      const kept = new URLSearchParams(query ?? "");
      // `UX-1198`: and no focus it lacks, handing the driven boxes back first.
      if (focusedElement(root) && !kept.get("focus")) clearFocus(root);
      // `UX-1214` follow-up: an entry naming no View is at the opening one.
      for (const view of root.querySelectorAll?.("select.preset-view") ?? []) {
        if (view.selectedIndex && !kept.has(`v.${view.dataset.table}`)) { view.selectedIndex = 0; view.dispatchEvent(new Event("change")); }
      }
      for (const table of root.querySelectorAll?.("table[data-table]") ?? []) {
        const box = table.parentNode?.querySelector?.(".table-tools input.table-filter");
        if (box?.value && !kept.has(`f.${table.getAttribute("data-table")}`)) {
          box.value = "";
          box.dispatchEvent(new Event("input", { bubbles: true }));
        }
      }
      applyView(root, query);
      if (!Array.isArray(saved?.folds)) return;
      applyFolds(root, saved.folds);
      if (saved.sections) controls.restore(saved.sections);
      if (saved.open) { shutFolds(root, saved.open); seatCards(root); }
      if (saved.rail) document.querySelector(".toc")?._fold?.(saved.rail === "true");
      // `UX-4499`: on a narrow page the rail stands above the report, as long as the chapter it lists.
      if (saved.chapter) currentChapter(document.querySelector(`.toc li[data-chapter="${saved.chapter}"]`), root);
      window.scrollTo?.(0, saved.scrollY ?? 0);
      const read = marked(saved);
      if (read && !read.closest("[hidden]")) { window.scrollBy?.(0, read.getBoundingClientRect().top - saved.lineTop); return; }
      const at = document.getElementById(splitHash(location.hash).anchor);
      if (saved.at !== undefined && at && !at.closest("[hidden]")) revealAndLand(at, undefined, saved.at);
    });
    window.addEventListener?.("hashchange", () => {
      if (window.history?.state?.folds) return; // popstate restored this entry.
      openElement(splitHash(location.hash).anchor);
      revealAnchor(splitHash(location.hash).anchor);
    });
    openElement(splitHash(location.hash).anchor);
    // A pasted `#confidence` lands on a document whose chapters are
    // folded, and the browser has already tried to scroll before this
    // runs - so the reveal is followed by the scroll it could not do.
    revealAnchor(splitHash(location.hash).anchor);

    // UX-211: the fragment last, over the finished document - it drives
    // the controls the way a reader would, so there is no second path
    // that can disagree with the first. A hash-free load does nothing
    // at all here.
    // UX-222 and UX-225 before the fragment, so a link carrying a
    // focus or a set of marks lands on a document whose controls are
    // already live.
    // UX-228: the payload and the store go in, because focusing an
    // element now assembles the evidence about it rather than only
    // dimming the rest. A served page with neither still focuses -
    // the panel is absent, not broken.
    wireFocusAndMarks(root, document, { payload, store, schema: schemas[store?.schema] });
    applyView(root, splitHash(location.hash).query);
    wireViewState(root, { location, history: window.history });
  } catch (error) {
    // UX-335: this is the *load* failure - a report that will not parse
    // is not a report, and there is nothing to render around. It is
    // marked as such because a section's contained failure wears the
    // same refusal styling: both say "this did not work", and only one
    // of them means the page is empty. A reader's stylesheet and a
    // guard both need to tell them apart, and `.verdict.refused` alone
    // could not.
    root.replaceChildren(el("div", { class: "verdict refused",
                                     "data-page-failed": "true" },
      el("h2", {}, "Could not load this run"),
      el("p", {}, String(error))));
  } finally {
    // `UX-523`: the page says when it has finished booting, because
    // nothing else could. A driver watching `#report` stop growing
    // sees the sections and not the wiring that follows them, and the
    // 1,200ms sleep `UX-482` left in its place was covering that gap
    // rather than the one it named. In the `finally` so the failure
    // page counts as booted too: it is a finished page, not a slow one.
    document.documentElement.dataset.bgaBooted = "1";
  }
}

// `UX-337`: `?.` rather than a bare call. This is the module's only
// top-level statement, and a harness that imports `app.js` for one
// function - which is now every test reaching the formatters and
// the table machinery through one namespace - shims the `document`
// its own assertions need and no more. `served()` is guarded for
// the same reason and says so; a throw here happens at *import*, so
// it takes the test with it rather than one assertion.
if (typeof document !== "undefined" && document.getElementById?.("report")) {
  boot();
}

/**
 * UX-222 and UX-225: one delegated listener for both.
 *
 * Every control is a button carrying the element it acts on, so a view
 * that renders element rows later earns the same behaviour with no
 * second handler - the same reason `data-element` was worth putting
 * everywhere in UX-216.
 *
 * Neither of these filters or re-renders anything. Focus adds
 * `data-dimmed` and `data-unfocused`; marks add `data-mark`. The
 * document underneath is unchanged, which is what keeps Ctrl-F, the
 * export and the anchors honest.
 */
export function wireFocusAndMarks(root, doc, options = {}) {
  const refresh = () => {
    // UX-228 added a third transient node, and it joins the same
    // removal set on purpose: everything focus adds is keyed by
    // `data-role`, so unfocusing leaves the document byte-identical to
    // never-focused. That property is asserted, not assumed.
    for (const stale of [...(root.querySelectorAll?.(
        "[data-role=focus-bar],[data-role=mark-summary],"
        + "[data-role=focus-investigation]") ?? [])]) {
      stale.parentNode?.removeChild?.(stale);
    }
    const uid = focusedElement(root);
    let investigation = null;
    if (uid && options.payload) {
      // UX-228: the evidence about this element, assembled from
      // published objects. Prepended *under* the bar, so the reader
      // sees what they focused and then what is known about it.
      investigation = renderInvestigation(options.payload, uid, options);
      if (investigation) root.prepend?.(investigation);
    }
    let bar = null;
    if (uid) {
      bar = renderFocusBar(uid, { onClear: () => {
        clearFocus(root); notify();
      }});
      root.prepend?.(bar);
    }
    const summary = renderMarkSummary(readMarks(root), { onClear: () => {
      applyMarks(root, {}); refresh(); notify();
    }});
    if (summary) root.prepend?.(summary);
    // `UX-534`: **the state is on the control the hand is on.** Focus
    // and the marks both answer at the top of the document; without
    // this the button a reader just pressed looks exactly as it did.
    const marks = readMarks(root);
    for (const button of root.querySelectorAll?.("[data-focus-element]") ?? []) {
      button.setAttribute?.("aria-pressed",
        String(button.getAttribute("data-focus-element") === uid));
    }
    for (const button of root.querySelectorAll?.("[data-mark-element]") ?? []) {
      button.setAttribute?.("aria-pressed",
        String(marks[button.getAttribute("data-mark-element")]
               === button.getAttribute("data-mark-value")));
    }
    return investigation;
  };
  // The answer is 25,501 px from the button on a card at 26,550 px,
  // and nothing moved. Reveal it only on the click - a page restoring
  // focus from its url has not asked to be scrolled.
  const reveal = () => root.querySelector?.("[data-role=focus-bar]")?.scrollIntoView?.();
  // The fragment listens for these already; firing one event rather
  // than writing the hash here keeps UX-211 the only writer.
  const notify = () => root.dispatchEvent?.(
    new Event("change", { bubbles: true }));

  root.addEventListener?.("click", (event) => {
    const node = event.target?.closest?.("[data-focus-element],[data-mark-element]");
    if (!node) return;
    const focusUid = node.getAttribute("data-focus-element");
    if (focusUid) {
      applyFocus(root, focusedElement(root) === focusUid ? null : focusUid);
      reveal();
      notify();
      return;
    }
    const markUid = node.getAttribute("data-mark-element");
    const value = node.getAttribute("data-mark-value");
    const marks = readMarks(root);
    if (marks[markUid] === value) delete marks[markUid];
    else marks[markUid] = value;
    applyMarks(root, marks);
    refresh();
    notify();
  });

  // Escape clears the focus - and only the focus. The marks are a
  // decision the reader made; a stray keystroke must not discard them.
  doc?.addEventListener?.("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (!focusedElement(root)) return;
    clearFocus(root);
    notify();
  });
  // `UX-1198`: applyFocus and clearFocus announce themselves, so the bar, the investigation and the keyed filters answer every caller.
  root.addEventListener?.("bga:focus", () => {
    driveFilters(root, focusedElement(root));
    refresh();
  });
  return refresh;
}
