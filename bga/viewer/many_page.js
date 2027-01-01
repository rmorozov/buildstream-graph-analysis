// `UX-4663`: the page for all builds. `many.json` draws it; `year.json` takes seconds to make, so it is asked for after.
import { cssId, el } from "./format.js";
import { duration } from "./primitives.js";
import { contained } from "./controls.js";
import { plural } from "./tables.js";
import { barList, copyText, dots, note, row, views } from "./rows.js";

const whole = (value) => Math.round(value).toLocaleString("en-US");
const percent = (share) => `${Math.round(share * 100)}%`;
/** A year's hours are read whole. */
const hours = (us) => (us < 100 * 3600e6 ? duration(us) : `${whole(us / 3600e6)} h`);
const kindName = (kind) => (kind ? `${kind} build` : "build");
/** `AMD EPYC 7763 64-Core Processor · 4 cores · 16 GiB` as its name and the rest of it. */
const machineName = (host) => {
  const [name, ...rest] = String(host ?? "an unnamed machine").split(" · ");
  return [name.replace(/\((R|TM)\)/gi, "").replace(/ (\d+-Core )?Processor$/i, ""), rest.join(", ")];
};
const buildLink = (stamp, text) => el("a", { href: `index.html?run=${encodeURIComponent(stamp)}` }, text);
const inReport = (uid) => el("a", { href: `index.html${globalThis.location?.search ?? ""}#${cssId(uid)}` }, el("code", {}, uid));
const dayOf = (day) => new Date(`${day}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

/** M1: every build of one kind as a mark, a line for each machine. */
function lengthsOf({ kind, machines, longest }) {
  const most = longest.duration_us;
  return barList(machines.map((one) => {
    const [name, size] = machineName(one.host_class);
    return {
      label: name,
      note: `${size ? `${size}; ` : ""}${plural(one.builds, "build")}`,
      drawing: dots(one.marks.map(({ stamp, duration_us: took }) => ({ at: took / most, label: `${duration(took)}, ${stamp}` })), {
        middle: one.median_us === null ? null : one.median_us / most,
        name: `${plural(one.marks.length, kindName(kind))} on ${name}, up to ${duration(one.longest_us)}`,
      }),
      value: one.median_us === null ? "too few" : duration(one.median_us),
      aside: duration(one.longest_us),
    };
  }), { head: ["Machine", "Middle", "Longest"] });
}

function kindSaid({ kind, builds, shortest, longest, machines }) {
  const middles = machines.filter((one) => one.median_us !== null);
  const [fast, slow] = [middles[0], middles[middles.length - 1]];
  return `${plural(builds, kindName(kind))}, from ${duration(shortest.duration_us)} to ${duration(longest.duration_us)}.`
    + (middles.length > 1 ? ` The middle one took ${duration(fast.median_us)} on ${machineName(fast.host_class)[0]} and ${duration(slow.median_us)} on ${machineName(slow.host_class)[0]}.` : "");
}

export function manyLengths({ builds, left_out: left, since, until, kinds }) {
  const seat = el("div"), said = el("p", { class: "many-said" });
  const draw = (at) => {
    said.textContent = kindSaid(kinds[at]);
    seat.replaceChildren(lengthsOf(kinds[at]));
  };
  draw(0);
  const marks = kinds.some((kind) => kind.machines.some((one) => one.marks.length < one.builds));
  return el("section", { id: "lengths", "data-section": "lengths", class: "many-first" },
    el("h2", {}, plural(builds, "build")),
    el("p", { class: "muted" }, `${since === until ? dayOf(since) : `${dayOf(since)} to ${dayOf(until)}`}.${left.count ? ` ${left.count} more did not finish and ${left.count === 1 ? "is" : "are"} not counted.` : ""}`),
    said,
    el("div", { class: "card" }, kinds.length > 1 ? views(kinds.map(({ kind }, at) => [String(at), `${kind ?? "No kind given"}`]), "0", (at) => draw(Number(at)), "Kind of build") : null,
    seat,
    note(`Each mark is a build, the line is the middle one. A machine is measured on the builds it happened to get, so part of a difference is the work.${marks ? " The newest 60 of a machine are drawn; the figures are over all." : ""}`)));
}

export function manyWorst({ kinds }) {
  const worst = [...kinds].sort((a, b) => b.longest.duration_us - a.longest.duration_us);
  return row({
    id: "worst", question: "How long can a build take at worst?",
    answer: `${worst.slice(0, 3).map(({ kind, longest }) => `${duration(longest.duration_us)} for a ${kindName(kind)}`).join(", ")}.`,
    body: barList(worst.map(({ kind, builds, longest }) => ({
      label: buildLink(longest.stamp, `The longest ${kindName(kind)}`), note: `of ${builds}, on ${machineName(longest.host_class)[0]}`,
      segments: [{ to: longest.duration_us / worst[0].longest.duration_us }], value: duration(longest.duration_us),
    }))),
  });
}

/** M3: `bga snapshot --capacity`'s model at a few rates; the target it was read at is said. */
export function manyFleet({ fleet }) {
  const question = "How many machines do we need?", id = "fleet";
  const target = duration(fleet.target_wait_us);
  if (!fleet.machines.length) return row({ id, question, answer: `It takes ${fleet.needs_runs} finished builds on one kind of machine to say.`, body: note("`bga snapshot --capacity N,RATE` answers from fewer, and says how little it rests on.") });
  const rates = fleet.machines[0].rates.map((one) => one.arrivals_per_day);
  const at = (machine, rate) => machine.rates.find((one) => one.arrivals_per_day === rate);
  const usual = rates[Math.floor(rates.length / 2)];
  const seat = el("div");
  const draw = (rate) => seat.replaceChildren(...fleet.machines.map((machine) => {
    const [name] = machineName(machine.host_class), { builders, rows } = at(machine, rate);
    return el("div", { class: "fleet" }, el("h4", {}, `${name}: ${builders === null ? `more than ${fleet.most_machines} machines` : plural(builders, "machine")}`),
      barList(rows.map((one) => ({
        label: plural(one.builders, "machine"), note: one.builders === builders ? `the first with a wait under ${target}` : null,
        segments: [{ to: Math.min(1, one.utilization), tone: one.wait_us === null ? "bad" : "time" }],
        value: one.wait_us === null ? "never ends" : duration(one.wait_us), aside: percent(one.utilization),
      })), { head: ["", "Average wait", "Time in use"] }),
      builders === null ? null : copyText("Copy the command", `bga snapshot --capacity ${builders},${rate}`, name));
  }));
  draw(usual);
  return row({
    id, question,
    answer: `For ${usual} builds a day: ${fleet.machines.map((one) => `${at(one, usual).builders ?? `more than ${fleet.most_machines}`} of ${machineName(one.host_class)[0]}`).join(", or ")}.`,
    body: [views(rates.map((rate) => [String(rate), `${rate} a day`]), String(usual), (rate) => draw(Number(rate)), "Builds a day"), seat,
      note(`Builds are taken to come at random over the whole day, one to a machine. If they all come in working hours, more are needed. The wait aimed at, ${target}, is assumed here. Only kinds of machine with ${fleet.needs_runs} builds or more are shown.`)],
  });
}

/** M6: the cache by kind of build, and the releases where builds name one. */
export function manyTrend({ kinds, releases }) {
  const cached = kinds.filter((one) => one.cache), worse = cached.filter((one) => one.cache.worse.length);
  const judged = cached.some((one) => one.cache.judged);
  const cache = worse.length ? `Yes, the cache: ${worse.map((one) => one.cache.worse.join("; ")).join("; ")}.`
    : judged ? "The cache holds." : "Too few builds to say for the cache.";
  return row({
    id: "worse", question: "Is it getting worse?", grade: worse.length ? "high" : null,
    answer: `${cache} ${releases.length ? `Releases: ${plural(releases[0].releases.length, "release")} below.` : "No build names both its kind and its release."}`,
    body: [
      cached.length ? barList(cached.map(({ kind, builds, cache: held }) => ({
        label: `Newest ${kindName(kind)}${held.builds < builds ? " with a reading" : ""}`, note: `${percent(held.lowest)} to ${percent(held.highest)} over ${plural(held.builds, "build")}`,
        segments: [{ to: held.newest, tone: held.worse.length ? "bad" : "time" }], value: percent(held.newest),
      })), { head: ["", "From cache"] }) : null,
      ...releases.map(releaseLines),
      releases.length ? null : note("Builds that name both, with BGA_BUILD_TYPE=KIND and BGA_RELEASE=NAME, get a line each here, with the elements that grew."),
    ],
  });
}

function releaseLines({ kind, host_class: host, releases, changes }) {
  const most = Math.max(1, ...releases.map((one) => one.longest_us ?? one.duration_us ?? 0));
  return el("div", {}, el("h4", {}, `${kind ?? "All"} builds on ${machineName(host)[0]}`),
    barList(releases.map((one) => ({
      label: one.release, note: one.read && one.read < one.finished ? `the newest ${one.read} of ${plural(one.finished, "build")}` : plural(one.finished, "build"),
      segments: [{ to: (one.duration_us ?? 0) / most }], value: one.duration_us === null ? "" : duration(one.duration_us), aside: one.longest_us === null ? "" : duration(one.longest_us) })), { head: ["Release", "Middle", "Longest"] }),
    ...changes.map((change) => el("p", {}, `${change.before} to ${change.after}: ${change.duration_change_us === null ? "not compared" : `${change.duration_change_us < 0 ? "" : "+"}${duration(change.duration_change_us)}`}${change.inside_noise ? ", inside the usual spread" : ""}. `,
      ...change.moved.flatMap((one, i) => [i ? ", " : "Most: ", inReport(one.element_uid), one.change_us === null ? ` ${one.presence.replaceAll("_", " ")}` : ` ${one.change_us < 0 ? "" : "+"}${duration(one.change_us)}`]))));
}

/** M4: `bga churn`'s year. */
export function manyYear(year) {
  const { commits } = year, timed = year.build_us !== null;
  const value = (one) => (timed ? one.build_us : one.rekeyed_builds);
  const most = Math.max(1, ...year.causes.map(value));
  return row({
    id: "year", question: "What did a year of changes cost?", grade: "medium",
    answer: `${whole(commits.keying)} of ${whole(commits.replayed)} changes rebuilt something, ${whole(commits.rekeying_half)} of them half of the graph.${commits.not_judged ? ` ${plural(commits.not_judged, "more change")} could not be judged.` : ""}`,
    body: [
      note(timed ? "Time of building, had every change been built by itself on this build's machine. The widest element of a change gets all of it." : `Counted in rebuilds, without their length: ${year.not_priced}`),
      barList(year.causes.map((one) => ({ label: inReport(one.name), segments: [{ to: value(one) / most }], value: !timed ? whole(one.rekeyed_builds) : one.build_us === null ? "not known" : hours(one.build_us), aside: plural(one.commits, "change") })), { head: ["Changed", timed ? "Built" : "Rebuilds", ""] }),
      timed ? note(`${hours(year.build_us)} in all, for the ${whole(year.priced_elements)} elements whose length is known. They are ${percent(year.priced_share)} of the ${whole(commits.rekeyed_builds)} rebuilds.`) : null,
    ],
  });
}

const MOVES = {
  cutoff: "Keep its old output when only something below it changed",
  recc: "Compile it through a compiler cache",
  decouple: "Take the second off the first, or pin a copy of it",
};

/** M5: `bga moves` over the same year. */
export function manyMoves({ moves, moves_found: found, ranked_by: by, before, after }) {
  if (!moves.length) return row({ id: "moves", question: "What should change in the graph first?", answer: "Nothing found that would spare enough rebuilds to matter.", body: note("`bga moves` says what it looked at.") });
  const said = (one) => (by === "build_us" ? hours(one.build_us) : `${whole(one.builds)} rebuilds`);
  const [first] = moves;
  return row({
    id: "moves", question: "What should change in the graph first?", grade: "high",
    answer: `${first.name}: ${(MOVES[first.move] ?? first.does).replace(/^./, (letter) => letter.toLowerCase())}. At most ${said(first)} a year.`,
    body: [
      barList(moves.map((one) => ({ label: el("span", {}, ...one.name.split(" -> ").flatMap((uid, i) => [i ? " \u2192 " : "", inReport(uid)])), note: `${MOVES[one.move] ?? one.does}: ${one.evidence}`, segments: [{ to: one[by] / first[by] }], value: said(one), aside: percent(one.share) })), { head: ["Change", "Saves at most", "Of the year"] }),
      note(`Best first; each is counted after the ones above it. All ${found} together: ${said(before)} becomes ${said(after)}, at most.${by === "build_us" ? " Only elements whose length is known are in it." : ""}`),
    ],
  });
}

/** What stands in place of the two rows of the year until they are made, or after they could not be. */
const yearLine = (text) => el("p", { class: "note", id: "year-line", role: "status" }, text);

async function askFor(name) {
  const response = await fetch(`${name}.json${globalThis.location.search}`);
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error ?? response.status);
  return answer;
}

async function drawMany(root) {
  document.querySelector("[data-home]").href = `index.html${globalThis.location.search}`;
  let offered = [];
  try {
    offered = (await askFor("run")).payloads;
    if (!offered.includes("many")) throw new Error("this project keeps fewer than two builds. A capture keeps one more: bga snapshot.");
    const many = await askFor("many");
    root.replaceChildren(...[manyLengths, manyWorst, manyFleet, manyTrend].map((make) => contained(document, make.name, "many.json", () => make(many))));
  } catch (error) {
    root.replaceChildren(el("p", { class: "note", role: "status" }, `There is nothing to show: ${error.message}`));
  }
  document.documentElement.dataset.bgaBooted = "1";
  if (!offered.includes("year")) return;
  const line = yearLine("Reading a year of changes. It takes a few seconds.");
  root.append(line);
  try {
    const year = await askFor("year");
    line.replaceWith(...[manyYear, manyMoves].map((make) => contained(document, make.name, "year.json", () => make(year))));
  } catch (error) {
    line.textContent = `The year of changes could not be read: ${error.message}`;
  }
}

const seatOfBuilds = globalThis.document?.getElementById?.("builds");
if (seatOfBuilds?.id === "builds") drawMany(seatOfBuilds);
