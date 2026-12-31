// `UX-4650`: part A of the page, the length of the build and what to fix first.
import { commandLine, labelFor, shellLine } from "./controls.js";
import { lanes } from "./drawings.js";
import { elementFacts } from "./element.js";
import { CEILING, childNode, el, findingLink, heading, hintsOf, linkNames, quantity, tally } from "./format.js";
import { duration, elementAnchor, findingAnchor } from "./primitives.js";
import { plural } from "./tables.js";
import { fixRow, note } from "./rows.js";
import { compareDelta, renderProvenance, renderSaidOnce, renderWhyRanked } from "./findings.js";

function readerLead(payload, entry) {
  const finding = (payload?.findings ?? [])
    .find((f) => f?.id === entry?.leads_with);
  if (!finding) return null;
  const block = document.createElement("div");
  block.className = "reader-lead";
  block.setAttribute("data-role", "reader-lead");
  block.setAttribute("data-reader", entry.id);
  block.setAttribute("data-finding", finding.id);
  const asked = document.createElement("p");
  asked.className = "muted";
  asked.textContent = entry.question ?? "";
  const said = document.createElement("p");
  const answer = document.createElement("a");
  answer.setAttribute("href", `#${findingAnchor(finding.id)}`);
  answer.textContent = finding.title ?? finding.id;
  said.append(answer);
  block.append(asked, said);
  return block;
}

//: Who may be reading, in the words of the select; a reader the page does not know keeps the payload's own.
const WHO = { "local-optimizer": "Whoever speeds up elements", "recipe-author": "The owner of one recipe",
              "graph-owner": "The owner of the graph", "ci-gatekeeper": "Whoever passes the build", "capacity-operator": "The owner of the machines" };
//: The questions each reads after the finding that leads for them, the first two that this run answers.
const READS = { R1: ["critical-path-drawn", "binary_cost", "findings-machine", "latent_heavies"], R2: ["findings-machine", "resource_blast", "latent_heavies", "rebuilds"],
                R3: ["sensitivity", "graph_metrics", "fan_in_distribution"], R4: ["confidence", "cache", "evidence"], R5: ["capacity_recommendation", "findings-machine", "agent_sizing"] };

/** `UX-668`: who the page answers first, in the header; fewer than two readers is not a choice. `slot` is where the answer lands. */
function wireReaderControl(payload, slot) {
  const readers = (Array.isArray(payload?.readers) ? payload.readers : [])
    .filter((entry) => readerLead(payload, entry));
  const host = document.getElementById("run-producer");
  if (readers.length < 2 || !host) return;
  const select = el("select", { "data-role": "reader" }, el("option", { value: "" }, "Everyone"),
    readers.map((one) => el("option", { value: one.id, title: one.question ?? null }, WHO[one.id] ?? one.label)));
  const label = el("label", {}, "Show first for ");
  labelFor(label, select, "reader");
  select.addEventListener?.("change", () => applyReader(payload, slot, select.value));
  host.append(el("span", { class: "reader-picker" }, label, select));
  host.hidden = false;
}

/** The document the slot sits in, walked rather than looked up. */
function reportRoot(node) {
  let at = node;
  while (at && at.getAttribute?.("id") !== "report") {
    at = at.parentElement ?? at.parentNode ?? at._parent ?? null;
  }
  return at;
}

/** `UX-4655`: the chosen reader's question and three answers in `slot`, or nothing; the rest of the page stays where it is. */
export function applyReader(payload, slot, reader) {
  const entry = (payload?.readers ?? []).find((e) => e?.id === reader);
  const block = entry ? readerLead(payload, entry) : null;
  slot.replaceChildren(...(block ? [block] : []));
  slot.setAttribute("data-reader", reader || "");
  const root = block && reportRoot(slot);
  const rows = root ? (READS[entry.role] ?? []).map((key) => root.querySelector(`[data-section="${key}"]`))
    .filter((section) => section?.querySelector(".section-answer")).slice(0, 2) : [];
  block?.append(...rows.map((section) => el("p", {}, el("a", { href: `#${section.id}` }, section.querySelector("h2, h3, h4").textContent), " ",
    section.querySelector(".section-answer").textContent.replace(section.querySelector(".section-answer .badge")?.textContent ?? "", "").trim())));
  return block;
}

const failure = (payload) => (payload?.violations ?? []).find((one) => one.type === "build_failed") ?? null;

/** `UX-4483`: how long, how much and on what, from published fields; an absent one is left out. */
function buildFacts(payload, options) {
  const { cache = {}, build_over_time: ran = {}, total_duration_us: total } = payload;
  const failed = failure(payload);
  const built = typeof cache.built_elements === "number";
  const machine = [ran.builders ? plural(ran.builders, "builder") : null, ran.cores ? plural(ran.cores, "core") : null].filter(Boolean).join(" on ");
  const facts = [
    failed?.failed_count ? `${plural(failed.failed_count, "element")} failed${built ? `, ${tally(cache.built_elements)} built` : ""}, ${tally(cache.cached_elements ?? 0)} from the cache`
      : built ? `${plural(cache.built_elements, "element")} built, ${tally(cache.cached_elements ?? 0)} from the cache` : null,
    machine || null,
  ].filter(Boolean).join(". ");
  // `UX-1257`: the delta, linking the compare chapter that leads with it and its verdict; drawn once each.
  const delta = "comparison" in options ? compareDelta(options.comparison) : null;
  const first = "comparison" in options && !delta && !options.comparison && !options.refused;
  return el("div", { class: "build-facts" },
    typeof total === "number" ? el("p", { class: "build-length", "data-field": "total_duration_us", "data-raw": String(total) },
                                   failed ? `${failed.failed_count ? "Failed" : "Stopped"} after ` : null, duration(total)) : null,
    facts ? el("p", { class: "muted", "data-role": "build-facts" }, `${facts}.`) : null,
    delta ? el("p", { "data-role": "compare-lead" }, el("a", { href: "#chapter-compare" }, delta))
      : first ? el("p", { class: "muted", "data-role": "compare-lead" }, "No earlier run to compare against.") : null);
}

/** What the cores did, beside the diagnosis: only past a twentieth of the build. */
function coresClause(envelope) {
  if (!envelope?.available) return null;
  const { cores, overcommitted_share: over, underutilized_share: idle } = envelope;
  if (over >= 0.05) return `The ${plural(cores, "core")} had more work than they could run for ${quantity(over, "share")} of the build.`;
  return idle >= 0.05 ? `A core stood idle while there was work to run for ${quantity(idle, "share")} of the build.` : null;
}

/** `UX-4655`: the published diagnosis in plain words, or null where the published sentence is the plain one. */
function plainly(payload) {
  const { headline, build_over_time: ran = {}, floors = {} } = payload;
  const failed = failure(payload);
  if (failed) {
    const [first, ...more] = failed.failed_elements ?? [];
    const how = first ? [`The build stopped at `, toElement(first), more.length ? ` and ${plural(more.length, "more element")}` : null]
      : [`The build was ${failed.interrupted ? "interrupted" : "suspended"}`];
    return [...how, ". Everything below is about the part that ran."];
  }
  const links = ran.chain?.length || payload.critical_path_detail?.length;
  const alone = floors.t_infinity_observed ? duration(floors.t_infinity_observed) : null;
  if (headline.diagnosis === "chain_bound") {
    return [links === 1 ? "One element sets the length of this build. Make it shorter and the build gets shorter; more builders would hardly help."
      : `One chain of ${links ? plural(links, "element") : "elements"} sets the length of this build. Make the chain shorter and the build gets shorter; more builders would hardly help.`];
  }
  if (headline.diagnosis === "capacity_bound") {
    const busy = ran.builders && ran.elements_building_mean ? `: on average ${ran.elements_building_mean.toFixed(1)} of ${tally(ran.builders)} were busy` : "";
    return [`The number of builders sets the length of this build${busy}.${alone ? ` The longest chain of elements alone needs ${alone}.` : ""}`];
  }
  return headline.diagnosis === "scheduler_bound" && alone
    ? [`The longest chain of elements needs ${alone} of this build. The rest of the time it waited on something else, so a shorter chain is only a part of the answer.`] : null;
}

/** `UX-4482`: the chain, the elements building and the cores busy, on one time axis. */
function renderOverTime(ran, { path = true, failed = false } = {}) {
  if (!ran?.elements_building?.length) return null;
  const { span_us: span, builders, cores, busy_cores: busy } = ran;
  const chain = path ? ran.chain ?? [] : [];
  const of = (mean, top, noun) => `${mean.toFixed(1)} of ${plural(top, noun)}`;
  const short = (uid) => uid.split(/[/:]/).pop().replace(/\.bst$/, "");
  const at = (series, us) => series?.[Math.min(series.length - 1, Math.floor(us / span * series.length))] ?? "\u2014";
  const building = builders ? of(ran.elements_building_mean, builders, "builder") : `${ran.elements_building_mean.toFixed(1)} on average`;
  const used = busy ? (cores ? of(ran.busy_cores_mean, cores, "core") : `${ran.busy_cores_mean.toFixed(1)} on average`) : null;
  const rows = [
    chain.length ? { label: "Critical path", note: plural(chain.length, "element"), marks: chain.map((step) => ({
      at: step.start_offset_us / span, wide: step.duration_us / span,
      name: step.element_uid, short: short(step.element_uid), text: duration(step.duration_us) })) } : null,
    { label: "Elements building", note: building, values: ran.elements_building, top: builders, failed },
    busy ? { label: "Cores busy", note: used, values: busy, top: cores, failed } : null,
  ].filter(Boolean);
  const drawn = lanes(rows, {
    ticks: ["0", duration(span / 2), duration(span)],
    sentence: `The build over ${duration(span)}: ${building} building`
      + (used ? `, ${used} busy` : "") + (chain.length ? `, ${plural(chain.length, "element")} on the critical path` : "") + (failed ? ", and then it failed" : "") + ".",
    twin: [["Critical path", "Start", "Took", "Building then", ...(busy ? ["Cores busy then"] : [])],
      (ran.chain ?? []).map((step) => [step.element_uid, duration(step.start_offset_us), duration(step.duration_us),
        at(ran.elements_building, step.start_offset_us), ...(busy ? [at(busy, step.start_offset_us)] : [])])],
  });
  // A press on a piece of the path opens its element; the table under it says the same by keyboard.
  for (const [i, mark] of [...drawn.querySelectorAll?.(".lane-mark") ?? []].entries()) {
    mark.addEventListener?.("click", () => { location.hash = elementAnchor(chain[i].element_uid); });
  }
  return drawn;
}

const toElement = (uid) => el("a", { class: "element", href: `#${elementAnchor(uid)}` }, uid);
//: A step whose id does not read as what to do.
const STEPS = { "check-the-never-read-edges": "Check the dependencies nothing read", "measure-again": "Then capture the build again", "sweep-the-capacity": "Try other builder counts" };
const stepName = ({ id = "", argv = [] }) => (id === "blast-the-top-element" ? `See what changing ${argv[2]} rebuilds` : null) ?? STEPS[id] ?? id.charAt(0).toUpperCase() + id.slice(1).replace(/-/g, " ");

/** The button of a command the page prints elsewhere, or nothing without a clipboard. */
const copyOf = (argv, copy) => {
  const button = argv && commandLine(argv, { copy, label: "Copy" })[1];
  button?.classList?.add("copy-text");
  button?.setAttribute("aria-label", `Copy command: ${button.getAttribute("data-argv")}`);
  return button ?? null;
};
/** Shares of `now`: what is left of the build, and what the fix takes off its end. */
const cut = (after, saving, now) => [{ to: after / now, tone: "rest" }, { from: after / now, to: (after + saving) / now }];
const set = (node, names) => { for (const [name, value] of Object.entries(names)) if (value !== null && value !== undefined) node.setAttribute(name, value); return node; };
/** The card the fixes stand in, with its column heads where a row has a saving. */
function fixCard(lists) {
  const card = el("div", { class: "fix-card" }, lists);
  if (card.querySelector("[data-raw]")) card.prepend(el("div", { class: "fix-line fix-head", "aria-hidden": "true" }, el("span"), el("span"), el("span"), el("span", {}, "saves at most"), el("span", {}, "then"), el("span")));
  return card;
}

export function renderDecision(payload, investigate = null, copy = null,
                               options = {}) {
  const headline = payload?.headline;
  if (!headline || !headline.diagnosis) return null;
  const failed = failure(payload);
  const section = el("section", { class: "decision", "data-section": "decision", id: "decision", "data-diagnosis": headline.diagnosis, "data-failed": failed ? "true" : null });

  const plain = plainly(payload);
  const cores = coresClause(payload.utilization_envelope);
  const published = el("span", { "data-field": "headline.sentence" }, headline.sentence ?? "");
  section.append(buildFacts(payload, options), el("p", { class: "diagnosis" }, plain ? el("span", { "data-role": "plain" }, ...plain) : published,
    cores ? el("span", { "data-field": "utilization_envelope.verdict" }, ` ${cores}`) : null));

  const picture = renderOverTime(payload.build_over_time, { path: headline.diagnosis !== "capacity_bound", failed: Boolean(failed) });
  if (picture) section.append(picture);
  // `UX-372`, `UX-668`: the control is in the header, its answer stands under the picture.
  const slot = el("div", { "data-role": "reader-slot" });
  section.append(slot);
  wireReaderControl(payload, slot);

  section.append(el("h2", {}, "What to fix first"));
  const fix = el("div", { class: "decision-fix" });
  section.append(fix);
  // `UX-4624`: where the path sets the length, its plan is the list; a build that did not finish is promised no saving.
  const plan = headline.diagnosis === "chain_bound" && !failed ? options.plan : null;
  const seats = new Map([...plan?.querySelector("ol.horizon")?.children ?? []].map((row) => [row.getAttribute("data-element"), row]));
  const planned = [...seats.keys()];
  const actions = failed || !Array.isArray(headline.top_actions) ? [] : headline.top_actions;
  const total = payload.total_duration_us;
  const steps = Array.isArray(payload.next_steps) ? payload.next_steps : [];
  const loose = [...steps];
  // `UX-4494`: a published step stands in the row of the fix it runs; two capacity fixes share a finding, so those match by the reason's words.
  const own = (step, action) => (action?.element_uid ? step.argv?.[1] === "blast" && step.argv[2] === action.element_uid
    : Boolean(action?.step) && String(step.reason ?? "").includes(action.step));
  const blast = steps.find((step) => step.argv?.[1] === "blast");
  const list = el("ol", { class: "fix-lines", "data-role": "fixes" });
  const ranked = el("ol", { class: "actions" });
  const facts = elementFacts(payload);
  const namedBy = new Map();
  for (const [index, action] of actions.entries()) {
    for (const finding of facts.get(action?.element_uid)?.findings ?? []) {
      if (!namedBy.has(finding.id)) namedBy.set(finding.id, { finding, ranks: [] });
      namedBy.get(finding.id).ranks.push(index + 1);
    }
  }
  // `UX-1146`: a finding naming two or more of the actions is said once; `UX-371`: so is the rule that ranked them all.
  const common = [...namedBy.values()].filter((entry) => entry.ranks.length > 1);
  const claim = actions[0]?.finding_id;
  const shared = claim && actions.every((a) => a?.finding_id === claim)
    ? (payload.provenance ?? []).find((e) => e?.claim === claim) : null;
  const cpus = payload.run_instance?.priced_cpus;
  const logical = cpus?.count;

  for (const uid of failed?.failed_elements ?? []) {
    const took = payload.elements?.element_durations?.[uid];
    list.append(set(fixRow({ name: el("span", {}, toElement(uid), " failed"), why: took ? `it ran for ${duration(took)}` : null, saves: null }), { "data-element": uid, "data-role": "failed" }));
  }
  for (const [index, action] of actions.entries()) {
    const uid = action?.element_uid;
    const at = loose.findIndex((step) => own(step, action));
    const step = at < 0 ? null : loose.splice(at, 1)[0];
    const argv = step?.argv ?? (blast && uid ? blast.argv.with(2, uid) : null);
    const named = { "data-finding": action.finding_id ?? "", "data-step": step?.id, "data-follows-from": step?.follows_from };
    const seat = seats.get(uid);
    if (seat) set(seat, named); else list.append(set(actionLine(payload, action, step, copyOf(argv, copy)), named));
    // A rule that ranked an earlier one is said there.
    const said = shared || !action.finding_id ? -1 : actions.slice(0, index).findIndex((one) => one?.finding_id === action.finding_id);
    const block = renderWhyRanked(payload, action, { ...options, rank: index + 1,
      ranking: said >= 0 ? action.finding_id : shared && claim,
      said: new Set(common.map((entry) => entry.finding.id)) });
    if (said >= 0) block?.children[0].after(el("p", { class: "why", "data-field": "provenance.rule.sentence" }, `Ranked by the rule of #${said + 1}.`));
    if (index === 0 && logical > 0) {
      block?.append(el("p", { class: "muted" },
        "Core-hours: an estimate, the time saved x " + (cpus.source === "declared"
          ? `the ${tally(logical)} CPUs declared for this build.`
          : `this host's ${tally(logical)} logical CPUs, as if the build had them to itself.`)));
    }
    ranked.append(actionWhy(action, { block, investigate, rate: options.store?.build_rate ?? options.buildRate, cores: logical, step,
                                      from: step && followsFrom(step.follows_from, payload, options.reportSchema), code: argv && commandLine(argv)[0] }));
  }
  for (const [uid, seat] of seats) {
    const button = blast && copyOf(blast.argv.with(2, uid), copy);
    if (button) seat.children[seat.children.length - 1].append(button);
  }

  // `UX-4630`: a step about an element of the plan is behind the plan's one line, for its row already says why; any other is a row.
  const about = (step) => planned.some((uid) => `${step.argv?.join(" ")} ${step.reason}`.includes(uid));
  const held = [];
  for (const step of loose) {
    if (!about(step) && (!failed || step.id === "measure-again")) {
      const said = (payload.findings ?? []).find((one) => one.id === step.follows_from)?.step?.text ?? step.reason;
      list.append(set(fixRow({ name: stepName(step), why: step.id === "measure-again" ? "and compare the two runs" : said, saves: null, copy: copyOf(step.argv, copy) }),
                      { "data-step": step.id ?? "", "data-follows-from": step.follows_from ?? "" }));
      if (step.id !== "measure-again" && said === step.reason) step.said = true;
    }
    held.push(stepWhy(step, payload, options.reportSchema, about(step) || Boolean(failed)));
  }
  if (!failed && !payload.plane2_coverage && !payload.element_join?.length && list.children.length + planned.length) {
    list.append(set(fixRow({ name: "See why they are slow", why: el("span", {}, el("code", {}, "bga snapshot"), " reads the programs inside each element"), saves: null }), { "data-role": "one-plane" }));
  }
  const question = failed ? null : headline.top_question;
  // UX-2848: an edge worth more than every row is asked above them, never ranked as a fix.
  const ask = question ? el("ol", { class: "fix-lines" }, renderAsk(question, copy, options.run, total)) : null;
  if (plan) {
    const card = plan.querySelector(".fix-card");
    if (ask) card.children[0].after(ask);
    if (list.children.length) card.append(list);
    fix.append(plan);
  } else if (ask || list.children.length) fix.append(fixCard([ask, list.children.length ? list : null].filter(Boolean)));
  else fix.append(el("p", { class: "muted" }, "Nothing in this run points at a fix."));

  const runs = steps.some((step) => step.argv?.includes("RUN")) || question;
  const chain = renderProvenance(headline.provenance, { schema: options.reportSchema });
  const why = el("details", { class: "rest plan-why", "data-fold": "rest" }, el("summary", {}, failed ? "Why, and the commands" : "Why this order, and the commands"),
    plain ? el("p", {}, published) : null, chain, ranked.children.length ? ranked : null,
    // What joins the path is why the savings stop adding up, so it is the plan's reason too.
    plan ? [...plan.querySelectorAll("details.rest")] : null, common.length ? renderSaidOnce(common) : null,
    // `UX-1156`: the rule is drawn once, in `#provenance`.
    shared?.rule ? el("p", { "data-role": "ranking-rule", "data-provenance": claim }, el("a", { href: `#provenance-${claim}` }, "How these were ranked")) : null,
    held.length ? el("ol", { class: "actions" }, held) : null,
    // UX-2854: a page that travels names the run by this word, and says what it stands for.
    runs ? el("p", { class: "muted", "data-role": "run-word" }, "RUN in a command stands for this capture's run directory on your machine: ",
              "the one that holds graph.json and trace.json.") : null);
  fix.append(why);
  if (options.plan && !plan) fix.append(el("details", { class: "rest", "data-fold": "rest" }, el("summary", {}, "What if I fix these?"), options.plan));
  // `UX-1146`: the `next_steps` question, asked here once.
  if (steps.length) set(fix, { id: "decision-next", role: "group", "aria-label": "What should I run next?" });
  return section;
}

/** One ranked fix of a build with no plan: what it saves by itself, against the build as it was. */
function actionLine(payload, action, step, copy) {
  const { total_duration_us: total } = payload;
  const { element_uid: uid, saving_us: saving, replayed_delta_us: replayed, downstream_count: reach } = action;
  // A builders step says what to do, then why; one that opens with the why takes its command's name.
  const [, name, rest] = uid ? [] : step && !/^[A-Z]/.test(action.step ?? "") ? [null, stepName(step), action.step.split(" \u2014 ")[0]] : /^(.*?)(?: \u2014 |; |: )(.*)$/s.exec(action.step ?? "") ?? [null, action.step];
  const [field, us] = typeof saving === "number" ? ["saving_us", saving] : typeof replayed === "number" ? ["replayed_delta_us", replayed] : [null, null];
  const why = [uid ? whySlow(payload, uid) : rest, field === "replayed_delta_us" && !/replayed/.test(rest ?? "") ? "replayed, not measured" : null,
    !field && typeof reach === "number" ? `${tally(reach)} downstream` : null].filter(Boolean).join(", ");
  const said = us > 0 ? `\u2212${duration(us)}` : uid ? "no saving" : null;
  return set(fixRow({ name: uid ? toElement(uid) : el("span", {}, name ?? ""), why,
    segments: us > 0 && us <= total ? cut(total - us, us, total) : null,
    saves: said && el("span", { title: field === "saving_us" ? CEILING : null, "data-field": field, "data-raw": field ? String(us) : null }, said), then: us > 0 ? "by itself" : null, copy }),
  { "data-element": uid ?? "", "data-role": "action" });
}

/** `UX-4624`: the one dependency worth more than any fix, above them, with the command that replays the build without it. */
function renderAsk(question, copy, run = "RUN", total = 0) {
  const { element_uid: uid, predecessor, removed_us: us, finding_id: finding } = question;
  const [ask] = question.text.split(/(?<=\?) /);
  return set(fixRow({ check: el("span", { class: "muted", "aria-hidden": "true" }, "?"), name: el("p", {}, ...linkNames(ask, [uid, predecessor], new Set())),
    why: el("span", {}, "Cutting one dependency, replayed on its own. Ask the owner of the recipe. ", el("a", { href: `#${findingAnchor(finding)}` }, "Why")),
    segments: us > 0 && us <= total ? cut(total - us, us, total) : null,
    saves: el("span", { "data-field": "headline.top_question.removed_us", "data-raw": String(us) }, `\u2212${duration(us)}`), then: "by itself",
    copy: copyOf(["bga", "whatif", run, "--drop-edge", predecessor, uid], copy) }),
  { "data-role": "top-question", "data-raw": String(us) });
}

/** `UX-4494`: a published step in full: where it came from, why, and its command. */
function stepWhy(step, payload, reportSchema, whole) {
  return el("li", { "data-step": step.id, "data-follows-from": step.follows_from }, followsFrom(step.follows_from, payload, reportSchema), whole || !step.said ? el("p", { class: "why muted" }, step.reason ?? "") : null, ...commandLine(step.argv));
}

/**
 * `UX-669`: where a step came from, as a link a reader can follow.
 *
 * `follows_from` names either a published section or a finding id. A
 * section is linked by its own question - never its key, which is
 * §4b's rule and the raw `critical_path_detail` a reader met in the
 * table this replaces. A finding links its own card, by its name.
 */
function followsFrom(name, payload, reportSchema) {
  if (!name) return null;
  const link = document.createElement("a");
  link.className = "from";
  if (payload && name in payload) {
    link.setAttribute("href", `#${name}`);
    link.textContent = heading(name, hintsOf(childNode(reportSchema, name))).label;
    return link;
  }
  const finding = (payload?.findings ?? []).find((one) => one.id === name);
  if (!finding) return null;
  // `UX-1156`: the finding named and linked to its card, whose title is its one drawing.
  const named = findingLink(finding);
  named.className = link.className;
  return named;
}

/** `UX-1276`: one build's saving as agent-hours a day at the store's declared rate; null with no rate. */
function agentHours(field, savingUs, rate) {
  if (typeof savingUs !== "number" || typeof rate?.per_day !== "number") return null;
  const hours = savingUs / 1e6 * rate.per_day / 3600;
  return el("span", { class: "worth num", "data-field": `${field}.agent_hours`, "data-raw": String(hours) },
    `≈ ${hours >= 10 ? tally(Math.round(hours)) : Number(hours.toPrecision(2))} agent-hours/day `
    + `(${tally(rate.per_day)} builds/day, ${rate.source})`);
}

/** One build's saving in core-hours, the CPUs it reserves for that long, and a day's at the declared rate. */
function coreHours(field, savingUs, cores, rate) {
  if (typeof savingUs !== "number" || !(cores > 0)) return null;
  const said = (us) => {
    const value = us / 3.6e9 * cores;
    if (value > 0 && value < 0.00005) return "under 0.0001";
    return value >= 100 ? tally(Math.round(value)) : String(Number(Number(value.toPrecision(3)).toFixed(4)));
  };
  const day = typeof rate?.per_day === "number" ? `, ${said(savingUs * rate.per_day)} a day` : "";
  return el("span", { class: "worth num core-hours", "data-field": `${field}.core_hours`, "data-raw": String(savingUs / 3.6e9 * cores) },
    `≈ ${said(savingUs)} core-hours${day}`);
}

/** Why one ranked fix is on the list, what it is worth in core-hours and agents, and its command. */
function actionWhy(action, { block, investigate, rate, cores, step, from, code }) {
  const { element_uid: uid, finding_id: finding, saving_us: saving, replayed_delta_us: replayed } = action;
  const [field, us] = typeof saving === "number" ? ["saving_us", saving] : ["replayed_delta_us", replayed];
  const said = step ? el("p", { class: "why muted" }, step.reason ?? "", from ? " from: " : null, from) : null;
  // `UX-1019`: one "why": the fold that answers it here, or a link to where it is answered.
  if (block) block.children[0].after(...[said, code].filter(Boolean));
  return el("li", { class: "action", "data-step": step?.id, "data-follows-from": step?.follows_from, "data-element": uid ?? "", "data-finding": finding ?? "" }, uid ? toElement(uid) : el("span", { "data-field": "step" }, action.step ?? ""),
    us > 0 ? el("span", { class: "worth num", title: CEILING, "data-field": field, "data-raw": String(us) }, `\u2212${duration(us)}`) : null,
    agentHours(field, us, rate), coreHours(field, us, cores, rate), investigate && uid ? investigate(action) : null,
    block ?? [el("a", { class: "why", href: uid || !finding ? "#findings" : `#${findingAnchor(finding)}` }, "why"), said, code]);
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
  const list = el("ol", { class: "horizon fix-lines" });
  // The critical path as it stands, which the bars below shorten: the run's own length is another figure where capacity binds.
  const now = steps.length ? steps[0].makespan_after_us + steps[0].saving_us : total;
  // On a build whose path sets its length the two read alike, and the sentence says the build.
  const what = payload.headline?.diagnosis !== "capacity_bound" && duration(now) === duration(total) ? "build" : "critical path";
  const alone = new Map((payload?.headline?.top_actions ?? []).map((action) => [action?.element_uid, action?.saving_us]));
  const chosen = new Set(plan);
  const boxes = choices.map((uid, at) => {
    const box = el("input", { type: "checkbox", "data-whatif-element": uid });
    box.checked = chosen.has(uid);
    const row = horizonRow({ box, element: uid, why: whySlow(payload, uid), total: now, makespanUs: steps[at]?.makespan_after_us, saving: steps[at]?.saving_us, alone: alone.get(uid) });
    if (at >= SHORT) row.setAttribute("data-past", "");
    list.append(row);
    return [box, uid, row];
  });
  // `UX-4496`: one tool, so the anchor the choices had lands on its answer.
  const answer = el("p", { id: "whatif", class: "whatif-answer", "data-role": "whatif-answer", "aria-live": "polite" });
  const card = fixCard([list]);
  if (choices.length > SHORT) {
    list.setAttribute("data-short", "");
    const button = el("button", { type: "button", class: "more-lines" }, `Show ${choices.length - SHORT} more ${choices.length === SHORT + 1 ? "fix" : "fixes"}`);
    button.addEventListener?.("click", () => { list.removeAttribute("data-short"); button.remove(); boxes[SHORT][0].focus?.(); });
    card.append(button);
  }
  section.append(answer, card);
  // The first whose saving in the order is not its saving alone shows what the order does.
  const apart = steps.find((step, at) => at && alone.get(step.element_uid) > 0 && duration(alone.get(step.element_uid)) !== duration(step.saving_us));
  if (steps.length > 1) {
    section.append(note(`Each saving counts the fixes above it${apart ? `, so ${apart.element_uid} is worth ${duration(apart.saving_us)} here and ${duration(alone.get(apart.element_uid))} alone` : ""}.`));
  }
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
      answer.replaceChildren(`If the ${selected.length === 1 ? "one" : tally(selected.length)} ticked took no time at all, the ${what} would drop from ${duration(now)} to `, duration(published),
        saving > 0 ? `. That is the most they can save: ${duration(saving)}, ${quantity(saving / total, "share")} of the build.` : ".");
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
  return [typeof took === "number" ? `took ${duration(took)}` : null,
    binary && typeof part === "number" ? `${quantity(part, "share")} of its CPU in ${binary}` : null,
    narrow && granted ? `${joined.cores_busy.toFixed(1)} of ${granted} cores busy` : null].filter(Boolean).join(", ");
}

//: The rows a phone shows before "more fixes".
const SHORT = 3;

/** A step of the plan: its bar is the path that is left and, at its end, what this fix takes off it. One the order does not hold says what it saves alone. */
function horizonRow({ box, element, makespanUs, total, saving, why, alone }) {
  const measured = typeof makespanUs === "number";
  const [field, us, after] = measured ? ["optimization_horizon.saving_us", saving, makespanUs] : ["saving_us", alone, total - alone];
  box.setAttribute("aria-label", `Fix ${element}`);
  return set(fixRow({ check: box, name: toElement(element), why, segments: us >= 0 && us <= total ? cut(after, us, total) : null,
    saves: typeof us === "number" ? el("span", { "data-field": field, "data-raw": String(us), title: CEILING }, us > 0 ? `\u2212${duration(us)}` : "nothing") : "no saving",
    then: measured ? `then ${duration(makespanUs)}` : us > 0 ? "by itself" : null, copy: el("span") }),
  { "data-element": element, "data-makespan-after-us": measured ? String(makespanUs) : null, "data-saving-us": measured ? String(saving) : null });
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
