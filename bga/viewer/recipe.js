// `UX-4665`: the page of one recipe, inside the report so a saved file has it too: when it ran, its kinds of work, a trial of less, what it
// is tied to, and every recipe on one map. Its figures are `recipes.json`, the report's own, and bga's answer to a trial (`UX-193`).
import { commandLine, contained, identify, shellLine } from "./controls.js";
import { nameDrawing } from "./drawings.js";
import { elementFactsFor, uidForAnchor } from "./element.js";
import { cssId, el, quantity } from "./format.js";
import { duration, elementAnchor } from "./primitives.js";
import { barList, barRow, key, note, track, views } from "./rows.js";
import { copy, plural } from "./tables.js";
import { splitHash } from "./viewstate.js";

const RECIPE = "recipe-";
//: How many of what it needs are in sight, how many names the box offers, how many dots the map draws and how many it names.
const NEEDS_SHOWN = 24, OFFERED = 20, DOTS_DRAWN = 200, DOTS_NAMED = 8;
const TRIES = [["No link-time optimization", ["lto"]], ["Compiles from a cache", ["compile", "assemble"]], ["No docs or translations", ["docs"]]];

export const recipeAnchor = (uid) => elementAnchor(uid).replace(/^element-/, RECIPE);
const portion = (value) => `${Math.round(value * 100)}%`;
const lower = (name) => name[0].toLowerCase() + name.slice(1);
const button = (label, press, more = {}) => {
  const made = el("button", { type: "button", ...more }, label);
  made.addEventListener("click", press);
  return made;
};
/** A built one has a page; any other has its card. */
const link = (recipes, uid) => el("a", { href: recipes[uid] ? `#${recipeAnchor(uid)}` : `#${cssId(uid)}` }, uid);

/** What the head says of it, a published figure in each. */
export function recipeSentences({ names, usual }, one, record) {
  const read = (field) => record.rows.find((row) => row.field === field)?.value;
  const kinds = Object.entries(one.work ?? {}), [top] = kinds, more = one.more_than_usual;
  const saves = read("saving_us") ?? read("realizable_saving_us");
  return [
    top ? `${top[1][1] > 0.5 ? "Most" : "The largest part"} of its CPU went to ${lower(names[top[0]])}: ${portion(top[1][1])}${more === top[0] ? `, against ${portion(usual[more])} in the middle recipe` : ""}.` : "Too little of its CPU was read to say what work it did.",
    more && more !== top[0] ? `It spends more on ${lower(names[more])} than most: ${portion(one.work[more][1])}, against ${portion(usual[more])}.` : null,
    record.queue?.waited > 0 ? `${record.queue.not > 0 ? `${record.queue.of} of its ${record.queue.of + record.queue.not} processes` : "Its programs"} waited ${duration(record.queue.waited)} in all for a free core.` : null,
    saves > 0 ? `Made faster, it saves up to ${duration(saves)} of the build.` : read("observed_critical") === false ? "It is off the critical path, so making it faster saves nothing now." : null,
  ].filter(Boolean);
}

/** R2: when it ran, and the three it ran beside the longest. */
function whenItRan(data, uid) {
  const { recipes, span_us: span } = data, one = recipes[uid];
  const line = (label, { start_us: start, duration_us: took }, tone, said) => ({ label, note: said, segments: [{ from: start / span, to: (start + took) / span, tone }], value: duration(took) });
  return el("section", { class: "recipe-when" }, el("h3", {}, "When it ran"),
    barList([line("This recipe", one, "time", `beside ${plural(one.beside.count, "other")}`), ...one.beside.longest.map((other) => line(link(recipes, other), recipes[other], "rest"))]),
    el("div", { class: "bar-line", "aria-hidden": "true" }, el("span"), el("p", { class: "ends" }, el("span", {}, "0"), el("span", {}, duration(span)))));
}

/** The words of a trial's answer: every length is bga's. */
export function trialSentences(answer, uid) {
  const { refusals, left } = answer, trial = left?.projected;
  const refused = [...refusals ?? [], ...left?.refusals ?? []].map((one) => one.sentence);
  if (!trial) return refused.length ? refused : ["bga gave no answer for this run."];
  const named = (all) => all.slice(0, 3).join(", ") + (all.length > 3 ? ` and ${all.length - 3} more` : "");
  const others = trial.elements.filter((one) => one.element !== uid).length;
  const kept = typeof trial.kept_elements_us === "number";
  return [
    // UX-3422: where a need can move to runtime, that figure first.
    kept ? `As a runtime dependency, with everything still built, the build goes from ${duration(trial.baseline_makespan_us)} to ${duration(trial.kept_elements_us)}. Deleted outright, to ${duration(trial.makespan_after_us)}.` : null,
    kept ? null : trial.saving_us > 0 ? `It saves ${duration(trial.saving_us)} of the build.` : trial.saving_us < 0 ? `The build ends ${duration(-trial.saving_us)} later: a shorter recipe lets another in first.` : "The build ends when it did.",
    trial.chain_after_us === trial.chain_us ? "The critical path keeps its length." : `The critical path goes from ${duration(trial.chain_us)} to ${duration(trial.chain_after_us)}.`,
    left.dropped.length ? "bga cannot know why the recipe needs it." : null,
    trial.entering.length ? `It then takes in ${named(trial.entering)}.` : null,
    trial.pruned.length ? `No longer built: ${named(trial.pruned)}.` : null,
    left.every_element && others ? `${plural(others, "other recipe")} would be shorter.` : null,
    left.every_element && trial.not_read && Object.values(left.kinds).some((value) => value < 1) ? `${plural(trial.not_read, "recipe")} had too little of their CPU read, and stay as they were.` : null,
  ].filter(Boolean);
}

/** The command that asks bga the same: `kept` as `kind=share`, `dropped` what `uid` is tried without. */
export const trialCommand = (run, uid, kept, dropped = [], every = false) => shellLine(["bga", "whatif", run ?? "RUN", ...every ? [] : ["--element", uid],
  ...kept.flatMap((value) => ["--left", value]), ...[...dropped].flatMap((need) => ["--drop-edge", need, uid])]);

/** R3 to R5: one trial, asked of bga when a slider is let go, a button is pressed or a need is taken away. */
function trialParts(data, uid, { payload, run, ask }) {
  const { recipes, names, usual } = data, one = recipes[uid], kinds = Object.entries(one.work ?? {});
  const left = {}, dropped = new Set(), sliders = {};
  let every = false, asked = 0;
  const answer = el("p", { "data-role": "trial-answer", "aria-live": "polite" }), said = el("p", { class: "note" }), command = el("p", { class: "note trial-command" });
  const mine = el("p", { class: "trial-length", "data-role": "trial-recipe" }), whole = el("p", { class: "trial-length", "data-role": "trial-build" });
  const lengths = (after = null, trial = null) => {
    const then = (from, to) => (to === null || to === from ? from : `${from} \u2192 ${to}`);
    mine.textContent = then(duration(one.duration_us), after === "" ? "not built" : after === null ? null : duration(after));
    whole.textContent = trial ? then(duration(trial.baseline_makespan_us), duration(trial.kept_elements_us ?? trial.makespan_after_us)) : duration(payload.total_duration_us);
  };
  const changed = () => Object.entries(left).filter(([, value]) => value < 1);
  // With only a need taken away the same replay is asked, all of the work left in it.
  const kept = () => (changed().length ? changed() : [["rest", 1]]).map(([kind, value]) => `${kind}=${value}`);
  const show = (state, sentences) => { answer.setAttribute("data-source", state); answer.textContent = sentences.join(" "); };
  const idle = () => { lengths(); show("none", ["Move a slider, press a button, or take away something it needs."]); command.replaceChildren(); said.textContent = ""; };
  const trial = async () => {
    const at = asked += 1;
    if (!changed().length && !dropped.size) return idle();
    command.replaceChildren(...commandLine(trialCommand(run.command_run, uid, kept(), dropped, every), { copy }));
    show("asking", ["Asking bga\u2026"]);
    try {
      const found = await ask([...every ? [] : [["elements", uid]], ...kept().map((value) => ["left", value]), ...[...dropped].flatMap((need) => [["drop_edge", need], ["drop_edge", uid]])]);
      if (at !== asked) return; // a later trial is on its way
      const projected = found.left?.projected;
      lengths(projected ? projected.pruned.includes(uid) ? "" : projected.elements.find((row) => row.element === uid)?.after_us ?? one.duration_us : null, projected);
      show(projected ? "server" : "refused", trialSentences(found, uid));
      said.textContent = projected ? found.convention : "";
    } catch (error) {
      if (at !== asked) return;
      lengths();
      show("error", [`bga could not answer: ${error?.message ?? error}`]);
    }
    return null;
  };
  const set = (kind, value) => { left[kind] = value; if (sliders[kind]) { sliders[kind].value = String(value * 100); tell(sliders[kind]); } };
  const tell = (slider) => { const text = `${slider.value}% left`; slider.setAttribute("aria-valuetext", text); slider.nextSibling.textContent = text; };
  const line = ([kind, [cpu, part]]) => {
    const bar = track([{ to: part }, ...usual[kind] === undefined ? [] : [{ from: usual[kind], to: usual[kind], tone: "usual" }]]);
    const made = barRow({ label: names[kind], drawing: bar, value: duration(cpu), aside: portion(part) });
    made.setAttribute("data-kind", kind);
    if (!ask) return made;
    const slider = sliders[kind] = el("input", { type: "range", min: "0", max: "100", step: "5", value: "100", "aria-label": `How much of this work is left: ${names[kind]}` });
    identify(slider, `left-${kind}`);
    made.append(el("span", { class: "work-left" }, slider, el("small", {})));
    tell(slider);
    slider.addEventListener("input", () => tell(slider));
    slider.addEventListener("change", () => { left[kind] = slider.value / 100; trial(); });
    return made;
  };
  const again = () => {
    for (const [kind] of kinds) set(kind, 1);
    for (const mark of needs.querySelectorAll("[aria-pressed=true]")) mark.setAttribute("aria-pressed", "false");
    dropped.clear();
    trial();
  };
  const press = (these) => { for (const [kind] of kinds) set(kind, these.includes(kind) ? 0 : 1); trial(); };
  const works = kinds.length ? el("section", { class: "recipe-work" }, el("h3", {}, ask ? "What it did, and what if it did less" : "What it did"),
    note(Object.keys(usual).length ? "The line on a bar is the middle one of the recipes whose programs were read." : "", ask ? " A slider says how much of that work is left; bga answers when you let it go." : "", one.unseen >= 0.01 ? ` ${portion(one.unseen)} of its CPU was in programs the capture did not see; that part always stays.` : ""),
    el("ul", { class: "bar-lines work-lines", "data-tried": ask ? "" : null }, kinds.map(line)),
    ask ? el("div", { class: "view-line" }, TRIES.filter(([, these]) => these.some((kind) => one.work[kind])).map(([label, these]) => button(label, () => press(these))), button("Start again", again),
      views([["one", "In this recipe"], ["every", "In every recipe"]], "one", (value) => { every = value === "every"; trial(); }, "Where there is less of it")) : null) : null;

  const near = payload.elements?.fan_in?.[uid] ?? {}, rebuilds = payload.elements?.rebuild_count?.[uid];
  const need = (name) => el("li", {}, link(recipes, name), ask ? button("\u00d7", ({ currentTarget }) => {
    const out = !dropped.has(name);
    dropped[out ? "add" : "delete"](name);
    currentTarget.setAttribute("aria-pressed", String(out));
    trial();
  }, { "aria-pressed": "false", "aria-label": `Try without ${name}` }) : null);
  const list = (all, make) => {
    const seat = el("ul", { class: "names" }, all.slice(0, NEEDS_SHOWN).map(make));
    const rest = all.length > NEEDS_SHOWN ? button(`Show all ${all.length}`, () => { rest.remove(); seat.append(...all.slice(NEEDS_SHOWN).map(make)); seat.children[NEEDS_SHOWN].querySelector("a").focus(); }) : null;
    return [seat, rest];
  };
  const needs = el("div", {}, el("h3", {}, "Needs"), ask && near.direct?.length ? note("Press \u00d7 to try without one.") : null, near.direct?.length ? list(near.direct, need) : note("Nothing."));
  const by = near.dependents ?? [], past = (near.dependent_count ?? 0) - by.length;
  const tied = el("section", { class: "element-sides" }, needs, el("div", {}, el("h3", {}, "Needed by"),
    typeof rebuilds === "number" ? note(rebuilds ? `A change here rebuilds ${plural(rebuilds, "other")}.` : "A change here rebuilds nothing else.") : null,
    by.length ? list(by, (name) => el("li", {}, link(recipes, name))) : note("Nothing."), past > 0 ? note(`and ${past} more`) : null));

  idle();
  const trialCard = ask ? el("section", { class: "recipe-trial" }, el("div", {}, el("p", { class: "muted" }, "This recipe"), mine), el("div", {}, el("p", { class: "muted" }, "The whole build"), whole), answer, said, command)
    : el("section", { class: "recipe-trial" }, note("A saved page cannot ask bga. This tries it without its costliest work:"), el("p", { class: "trial-command" }, commandLine(trialCommand(run.command_run, uid, [`${kinds[0]?.[0] ?? "rest"}=0`]), { copy })));
  return [works, kinds.length || ask ? trialCard : null, tied];
}

/** An element's wait for a core, where it was read for as many of its processes as not. */
export const mostlyRead = (row) => (row?.runq_measured >= (row?.runq_unmeasured ?? 0) ? row.runq_us : null);

/** What the map can put up its side: `[label, value of a recipe, its words]`. */
function mapSides(data, payload) {
  const joined = new Map((payload.element_join ?? []).map((row) => [row.element, row])), path = new Map((payload.critical_path_detail ?? []).map((row) => [row.element_uid, row]));
  const spent = Object.values(data.recipes).some((one) => one.work);
  return [
    ...spent ? Object.entries(data.names).map(([kind, name]) => [`${name}, share of its CPU`, (uid) => data.recipes[uid].work && (data.recipes[uid].work[kind]?.[1] ?? 0), portion]) : [],
    ...joined.size ? [["Waited for a free core", (uid) => mostlyRead(joined.get(uid)), duration], ["Peak memory", (uid) => joined.get(uid)?.peak_rss_bytes, (value) => quantity(value, "bytes")]] : [],
    ["What a fix saves", (uid) => path.get(uid)?.realizable_saving_us, duration],
    ["What a change there rebuilds", (uid) => payload.elements?.rebuild_count?.[uid], (value) => plural(value, "other")],
  ];
}

const place = (node, x, y) => { node.style.setProperty("--x", String(x)); node.style.setProperty("--y", String(y)); return node; };

/** R6: every recipe, the longest `DOTS_DRAWN` of them, by its length and one more figure. */
function recipeMap(data, uid, payload) {
  const { recipes } = data, sides = mapSides(data, payload), all = Object.keys(recipes), longest = recipes[all[0]].duration_us;
  const path = new Set((payload.critical_path_detail ?? []).map((row) => row.element_uid));
  const pick = el("select", {}, sides.map(([label], at) => el("option", { value: String(at) }, label)));
  const side = el("label", {}, "Up: ", pick), plot = el("div", { class: "recipe-map", role: "img" }), left = el("p", { class: "note" });
  identify(pick, "recipe-map-up");
  // It opens on what this one does more of than most, or most of all.
  const own = recipes[uid].more_than_usual ?? Object.keys(recipes[uid].work ?? {})[0];
  pick.value = String(own ? Object.keys(data.names).indexOf(own) : 0);
  const rows = el("details", { "data-fold": "recipe-list" }, el("summary", {}, "The same as a list"));
  // The root opens up the short ones, where most of them are.
  const across = (us) => Math.sqrt(us / longest);
  let marks = [];
  const draw = () => {
    const [label, value, words] = sides[Number(pick.value)];
    const known = all.filter((one) => typeof value(one) === "number"), drawn = known.slice(0, DOTS_DRAWN);
    if (known.includes(uid) && !drawn.includes(uid)) drawn.push(uid);
    const top = Math.max(...drawn.map(value), 0), of = (one) => (top ? value(one) / top : 0);
    marks = drawn.map((one) => ({ uid: one, x: across(recipes[one].duration_us), y: of(one) }));
    const taken = [];
    const under = ({ x, y }, one) => Math.abs(one.y - y) < 0.05 && (x > 0.6 ? one.x < x && one.x > x - 0.2 : one.x > x && one.x < x + 0.2);
    const named = [...marks].sort((one, two) => (two.uid === uid) - (one.uid === uid) || two.x + two.y - one.x - one.y).filter((mark) => {
      const { x, y } = mark;
      const free = mark.uid === uid || (taken.length < DOTS_NAMED && !marks.some((one) => under(mark, one)) && !taken.some((one) => Math.abs(one.y - y) < 0.07 && Math.abs(one.x - x) < 0.3));
      if (free) taken.push({ x, y });
      return free;
    });
    const minutes = [60, 300, 900, 1800, 3600, 7200].map((s) => s * 1e6).filter((us) => us < longest * 0.8);
    plot.replaceChildren(
      ...marks.map((one) => place(el("span", { class: "map-dot", "data-uid": one.uid, "data-tone": one.uid === uid ? "this" : path.has(one.uid) ? "time" : "rest", title: `${one.uid}: ${duration(recipes[one.uid].duration_us)}, ${words(value(one.uid))}` }), one.x, one.y)),
      ...named.map((one) => place(el("span", { class: "map-name", "data-end": one.x > 0.6 ? "" : null, "data-this": one.uid === uid ? "" : null }, one.uid.split("/").pop().replace(/\.bst$/, "")), one.x, one.y)),
      ...[...minutes, longest].map((us) => place(el("span", { class: "map-tick" }, duration(us)), across(us), 0)),
      el("span", { class: "map-top" }, words(top)));
    nameDrawing(plot, `${plural(drawn.length, "recipe")} by length, up to ${duration(longest)}, and up to ${words(top)}`, rows, label);
    const missing = all.length - known.length;
    left.textContent = [known.length > drawn.length ? `The ${drawn.length} longest of ${plural(known.length, "recipe")} are drawn.` : "", missing ? `${plural(missing, "recipe")} without this figure ${missing === 1 ? "is" : "are"} not drawn.` : ""].filter(Boolean).join(" ");
    if (rows.open) fill();
  };
  const fill = () => {
    const [label, value, words] = sides[Number(pick.value)];
    rows.children[1]?.remove();
    rows.append(barList(all.map((one) => ({ label: link(recipes, one), segments: [{ to: recipes[one].duration_us / longest }], value: duration(recipes[one].duration_us), aside: typeof value(one) === "number" ? words(value(one)) : "no figure" })), { shown: 12, head: ["Recipe", "Length", label.split(",")[0]] }));
  };
  rows.addEventListener("toggle", () => { if (rows.open) fill(); });
  pick.addEventListener("change", draw);
  plot.addEventListener("click", ({ clientX, clientY }) => {
    const box = plot.getBoundingClientRect(), far = (dot) => { const at = dot.getBoundingClientRect(); return Math.hypot(at.x + at.width / 2 - clientX, at.y + at.height / 2 - clientY); };
    if (!box.width) return;
    const near = [...plot.querySelectorAll(".map-dot")].reduce((best, dot) => (far(dot) < far(best) ? dot : best));
    globalThis.location.hash = recipeAnchor(near.dataset.uid);
  });
  draw();
  return el("section", {}, el("h3", {}, "All the recipes at once"), el("div", { class: "view-line" }, side, note("Across: how long it took. Press near a dot to open that recipe.")), plot,
    el("p", {}, key("this", "this recipe"), key("time", "on the critical path"), key("rest", "off it")), left, rows);
}

/** R1: any recipe, one step along by length, or one at random. */
function chooser({ recipes, built }, uid) {
  const all = Object.keys(recipes), at = all.indexOf(uid), go = (one) => { globalThis.location.hash = recipeAnchor(one); };
  const names = el("datalist"), box = el("input", { type: "search", placeholder: `Choose any of ${all.length < built ? "the longest " : "the "}${plural(all.length, "built recipe")}`, "aria-label": "Choose a recipe", autocomplete: "off" });
  identify(box, "recipe-choose");
  identify(names, "recipe-names");
  box.setAttribute("list", names.id);
  box.addEventListener("input", () => {
    const typed = box.value.trim().toLowerCase();
    if (recipes[box.value]) return go(box.value);
    names.replaceChildren(...(typed ? all.filter((one) => one.toLowerCase().includes(typed)).slice(0, OFFERED) : []).map((one) => el("option", { value: one })));
    return null;
  });
  box.addEventListener("keydown", (event) => { if (event.key === "Enter" && names.children[0]) go(names.children[0].value); });
  const step = (to, sign, said) => el("button", { type: "button", disabled: !all[to], "aria-label": said }, sign);
  const longer = step(at - 1, "\u2039", "The next longer recipe"), shorter = step(at + 1, "\u203a", "The next shorter recipe");
  longer.addEventListener("click", () => go(all[at - 1]));
  shorter.addEventListener("click", () => go(all[at + 1]));
  // The clock picks, and never the one already open.
  return el("div", { class: "recipe-choose", role: "search" }, longer, box, names, shorter, button("Pick one", () => go(all[(at + 1 + Date.now() % Math.max(1, all.length - 1)) % all.length])));
}

/** The whole page of `uid`. */
export function renderRecipe(data, uid, context) {
  const { payload } = context, { recipes } = data, one = recipes[uid], all = Object.keys(recipes), at = all.indexOf(uid);
  const record = elementFactsFor(payload, uid), kind = payload.elements?.blast_radius?.[uid]?.element_kind;
  const year = el("span", { "data-role": "recipe-year" });
  context.later("year").then((read) => {
    const seen = read?.elements?.[uid];
    if (seen) year.textContent = ` In a year it was changed ${plural(seen.changes, "time")}, and ${plural(seen.rebuilds, "change")} there or below it meant building it again.`;
  });
  return [
    chooser(data, uid),
    el("p", { class: "note" }, el("a", { href: `#${cssId(uid)}` }, "\u2190 Its card in the build report")),
    el("h2", { tabIndex: -1 }, uid),
    el("div", { class: "build-facts" }, el("p", { class: "build-length" }, duration(one.duration_us)),
      el("p", { class: "muted" }, [at ? `number ${at + 1} of ${data.built} by length` : `the longest of ${data.built}`, kind, one.source].filter(Boolean).join(" \u00b7 "))),
    el("p", { class: "diagnosis" }, recipeSentences(data, one, record).join(" "), year),
    whenItRan(data, uid), ...trialParts(data, uid, context).filter(Boolean), recipeMap(data, uid, payload),
  ];
}

/**
 * The page stands beside `root` and takes its place while the address names a recipe.
 * `{ route, leave }`: `route` reads the address, `leave` shows the report again for a landing that has no address of its own.
 */
export function wireRecipes(context) {
  const { root, payload } = context, { location } = window, page = el("main", { id: "recipe", hidden: true }), title = document.title;
  let shown = null;
  root.after?.(page);
  const leave = () => {
    if (!shown) return;
    shown = null;
    page.hidden = true;
    root.hidden = false;
    page.replaceChildren();
    document.body.removeAttribute("data-page");
    document.title = title;
  };
  const route = async () => {
    const { anchor } = splitHash(location?.hash);
    const uid = anchor?.startsWith(RECIPE) ? uidForAnchor(payload, anchor.replace(RECIPE, "element-")) : null;
    if (!uid) return leave();
    if (shown === uid) return null;
    shown = uid;
    root.hidden = true;
    page.hidden = false;
    document.body.setAttribute("data-page", "recipe");
    document.title = `${uid} \u2014 ${title}`;
    page.replaceChildren(el("p", { role: "status" }, "Reading the recipes\u2026"));
    const data = await context.later("recipes");
    if (shown !== uid) return null; // the reader went on
    const read = data?.recipes?.[uid];
    page.replaceChildren(contained(document, "recipe", "recipes.json", () => el("div", {}, read ? renderRecipe({ ...data, names: data.kinds }, uid, context) : [el("h2", { tabIndex: -1 }, uid),
      el("p", {}, data ? Object.keys(data.recipes).length < data.built ? `This page holds the longest ${Object.keys(data.recipes).length} of ${data.built} recipes, and not this one. ` : "It was not built in this run, so there is no build of it to show. " : "This page holds no recipes. ", el("a", { href: `#${cssId(uid)}` }, "Its card in the build report"))])));
    globalThis.scrollTo?.(0, 0);
    page.querySelector("h2")?.focus({ preventScroll: true });
    return null;
  };
  // The report stands before a link out of here lands in it.
  page.addEventListener?.("click", (event) => {
    const href = event.target.closest?.("a[href^='#']")?.getAttribute("href");
    if (href && !href.startsWith(`#${RECIPE}`)) leave();
  }, true);
  window.addEventListener?.("popstate", route);
  window.addEventListener?.("hashchange", route);
  return { route, leave };
}
