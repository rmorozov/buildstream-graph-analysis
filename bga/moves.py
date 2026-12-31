"""`UX-1815`: `moves/v1`, the changes to a project's graph ranked by what they would save over what they cost.

Every candidate comes from a reading: ties from the git log, unread dependencies and interface-only consumers from a
capture, unchanged outputs from a pair of captures. The best is made on paper, the rest are priced again over the
graph it leaves, and so on down to a floor: a gain is never added to one it overlaps. It ends with what to try.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Optional

from . import schemas
from .churn import Churn, history
from .coupling import SHARED_FILE
from .graph.edg import _popcount
from .move_replay import Reading, Replayer, State
from .plural import named_some, plural
from .project_graph import ProjectError, printable
from .rebuild_cost import _time, run_times

DECOUPLE, PRUNE, SPLIT, CUTOFF, RECC = "decouple", "prune", "split", "cutoff", "recc"
MOVES = (PRUNE, DECOUPLE, SPLIT, CUTOFF, RECC)  # of two that save the same, the first here goes first
UNREAD = {
    "weak_edge": "nothing compares a non-strict build with a strict one yet",
    "detach_tests": "nothing tells what a test read from what the build read yet",
}
FLOOR = 0.01
INTERFACE_US = 1_000_000  # `bga whatif --split`'s default
SHORTLIST = 60  # the best alone are priced again after each pick; the rest are counted
TO_TRY = 3
_TOP = 10
_NAMED = 3

ASSUMPTIONS = {
    "most": "Every gain is the most a move can save: a side that is cut off never moves again, and recc finds every "
    "compile in its cache.",
    "today": "Today's graph is applied to the whole window, and each commit is its own landing.",
    "pairs": "A move that saves something only together with another is not found.",
    "graph_size": "What more elements add to every bst call is not priced.",
    "cost": "A move costs 1 unless --cost says otherwise: what one is to maintain is yours to say.",
}


@dataclass(frozen=True)
class Move:
    kind: str
    name: str
    does: str
    evidence: str
    make: Callable[[State], State]
    where: dict


# Candidates -------------------------------------------------------------------------------------------------------


def _decouple(coupling: dict) -> Move:
    if coupling["shape"] == SHARED_FILE:
        reads = frozenset(
            (path if path != "." else "", name) for path in coupling["paths"] for name in coupling["widest"]
        )
        widest, path, count = named_some(coupling["widest"], _NAMED), coupling["paths"][0], len(coupling["paths"])
        path += f" and {plural(count - 1, 'more file')}" if count > 1 else ""
        return Move(
            DECOUPLE,
            path,
            f"give {widest} a copy of {path}",
            f"{plural(len(coupling['sharers']), 'element')} read {'it, and it' if count == 1 else 'them, and they'} changed in "
            f"{plural(coupling['commits'], 'commit')}",
            lambda state: state.but(reads_cut=state.reads_cut | reads),
            {"paths": coupling["paths"], "elements": coupling["widest"]},
        )
    pair = (coupling["dependency"], coupling["element"])
    return Move(
        DECOUPLE,
        f"{pair[0]} -> {pair[1]}",
        f"take {pair[1]} off {pair[0]}, or onto a pinned copy of it",
        f"{pair[0]} changed in {plural(coupling['commits'], 'commit')}, {pair[1]} in {coupling['element_commits']:,}",
        lambda state: state.but(build_cut=state.build_cut | {pair}, runtime_cut=state.runtime_cut | {pair}),
        {"dependency": pair[0], "element": pair[1]},
    )


def _prune(row: dict) -> Move:
    pair = (row["dependency"], row["element"])
    return Move(
        PRUNE,
        f"{pair[0]} -> {pair[1]}",
        f"drop {pair[0]} from the build dependencies of {pair[1]}",
        str(row.get("evidence") or "no file of it was opened"),
        lambda state: state.but(build_cut=state.build_cut | {pair}),
        {"dependency": pair[0], "element": pair[1]},
    )


def _split(element: str, consumers: list, others: int) -> Move:
    moved = frozenset(consumers)
    return Move(
        SPLIT,
        element,
        f"split the headers of {element} into an element of their own for {named_some(consumers, _NAMED)}",
        f"{plural(len(consumers), 'consumer')} opened only its headers and .pc files; {plural(others, 'other')} would stay on it",
        lambda state: state.but(splits={**state.splits, element: moved}),
        {"element": element, "elements": consumers},
    )


def _cutoff(element: str) -> Move:
    return Move(
        CUTOFF,
        element,
        f"keep the output of {element} when only its dependencies changed (a snapshot import, pinned by content)",
        "its last rebuild came out identical, and only its dependencies had changed",
        lambda state: state.but(stable=state.stable | {element}),
        {"element": element},
    )


def _recc(element: str, share: float) -> Move:
    return Move(
        RECC,
        element,
        f"compile {element} through recc",
        f"{share:.0%} of its CPU is the compiler's",
        lambda state: state.but(lighter={**state.lighter, element: share}),
        {"element": element},
    )


def _dict(value) -> dict:
    """A block of a report, which another version or hand may have written otherwise."""
    return value if isinstance(value, dict) else {}


def _cpu(row, name: str) -> float:
    value = _dict(row).get(name)
    return value if isinstance(value, (int, float)) and value > 0 else 0


def _rows(block, name: str) -> list:
    rows = _dict(block).get(name)
    return [
        row
        for row in (rows if isinstance(rows, list) else [])
        if isinstance(row, dict) and isinstance(row.get("element"), str) and isinstance(row.get("dependency"), str)
    ]


class _Evidence:
    """The candidates each reading yields, and what each reading was or why there is none."""

    def __init__(self, replayer: Replayer, built: dict):
        self.replayer, self.built = replayer, built
        self.moves: list[Move] = []
        self.read: list[dict] = []

    def _add(self, kind: str, moves: list, source: str, elsewhere: int = 0) -> None:
        self.moves += moves
        self.read.append(
            {"move": kind, "from": source, "candidates": len(moves), "elsewhere": elsewhere, "missing": None}
        )

    def _missing(self, kind: str, why: str) -> None:
        self.read.append({"move": kind, "from": None, "candidates": 0, "elsewhere": 0, "missing": why})

    def ties(self, couplings: list) -> None:
        self._add(DECOUPLE, [_decouple(row) for row in couplings if row["saved_builds"]], "the git log")

    def _building(self, row: dict) -> bool:
        """Whether the checkout has this build dependency, between elements of the population."""
        return self.replayer.halves.get((row["dependency"], row["element"]), (False, False))[0]

    def reads(self, report: Optional[dict], why: str) -> None:
        """Unread dependencies and interface-only consumers, from a capture's `declared_vs_used`."""
        verdict = (report or {}).get("declared_vs_used")
        if why or not (isinstance(verdict, dict) and verdict.get("available")):
            why = why or "the capture recorded no opened files (bga snapshot --trace-opens)"
            self._missing(PRUNE, why)
            self._missing(SPLIT, why)
            return
        unread, used = _rows(verdict, "unused_candidates"), _rows(verdict, "used")
        # A build that failed did not show all it reads.
        here = [row for row in unread if self._building(row)]
        self._add(
            PRUNE, [_prune(row) for row in here if row["element"] in self.built], "the capture", len(unread) - len(here)
        )
        if used and not any("interface_only" in row for row in used):
            self._missing(SPLIT, "the capture is older than the classes of opened files: capture again")
            return
        only: dict[str, set] = {}
        for row in used:
            if row.get("interface_only") is True and self._building(row) and row["element"] in self.built:
                only.setdefault(row["dependency"], set()).add(row["element"])
        consumers = Counter(pair[0] for pair, halves in self.replayer.halves.items() if halves[0])
        moves = [_split(name, sorted(only[name]), consumers[name] - len(only[name])) for name in sorted(only)]
        self._add(SPLIT, moves, "the capture")

    def compiles(self, report: Optional[dict], why: str) -> None:
        """The share of each element's CPU that is the compiler proper's, where recc did not run already."""
        compiled = (report or {}).get("compile_cost_by_subtree")
        cpu = _dict((report or {}).get("cpu_time")).get("per_element")
        if why or not (isinstance(compiled, dict) and compiled and isinstance(cpu, dict)):
            self._missing(RECC, why or "the capture has no compiler CPU per element")
            return
        ran, moves = _dict((report or {}).get("recc")), []
        for name in sorted(compiled):
            whole = _cpu(cpu.get(name), "cpu_us")
            compiler = _cpu(compiled[name], "compiler_cpu_us")
            if name in self.built and name in self.replayer.index and whole and compiler and name not in ran:
                moves.append(_recc(name, min(1.0, compiler / whole)))
        self._add(RECC, moves, "the capture", sum(1 for name in compiled if name not in self.replayer.index))

    def outputs(self, pair: Optional[dict]) -> None:
        """The elements a pair of builds saw rebuilt by their dependencies alone, and come out identical."""
        if pair is None:
            self._missing(CUTOFF, "no pair of captures given (--pair BASELINE CANDIDATE)")
        elif not pair["cutoff"]:
            self._missing(CUTOFF, " ".join(refusal["sentence"] for refusal in pair["refusals"]).rstrip("."))
        else:
            same = [
                row["element"]
                for row in pair["cutoff"]["elements"]
                if row["verdict"] == "identical" and row["cause"] == "dependency"
            ]
            here = sorted(name for name in same if name in self.replayer.index)
            self._add(CUTOFF, [_cutoff(name) for name in here], "the pair of captures", len(same) - len(here))


# Ranking ----------------------------------------------------------------------------------------------------------


@dataclass
class _Ranking:
    replayer: Replayer
    by_time: bool
    full_builds: float
    costs: dict
    floor: float
    whole: float = 0.0  # today's

    def value(self, reading: Reading) -> float:
        """What the window costs: its rebuilds, and as many full builds as asked for."""
        if not self.by_time:
            return reading.builds
        return reading.build_us + self.full_builds * reading.critical_path_us

    def _gain(self, move: Move, state: State, now: Reading, rebuilds: list) -> dict:
        if move.kind == RECC:  # it re-keys nothing less, so the window need not be replayed
            element = move.where["element"]
            at = self.replayer.index[element]
            whole = self.replayer.build_us[at]
            saved = {
                "builds": 0,
                "build_us": rebuilds[at] * round(whole * move.make(State()).lighter[element]),
                "critical_path_us": now.critical_path_us - self.replayer.critical_path(move.make(state)),
            }
        else:
            saved = self.replayer.saved(now, move.make(state))
        gain = self.value(Reading(**saved))
        share = gain / self.whole if self.whole else 0.0
        return {**saved, "share": share, "score": share / self.costs[move.kind]}

    def run(self, moves: list) -> dict:
        state, rebuilds = State(), self.replayer.rebuilds(State())
        before = now = self.replayer.read(state)
        self.whole = self.value(before)

        def order(entry: tuple) -> tuple:
            return -entry[1]["score"], -entry[1]["builds"], MOVES.index(entry[0].kind), entry[0].name

        def clears(gain: dict) -> bool:
            return gain["score"] > 0 and gain["score"] >= self.floor

        alone = sorted(((move, self._gain(move, state, now, rebuilds)) for move in moves), key=order)
        first = {id(move): gain for move, gain in alone}
        untimed = [(m, g) for m, g in alone if self.by_time and g["builds"] > 0 and not g["score"]]
        shortlist = [entry for entry in alone if entry[1]["score"] > 0][:SHORTLIST]
        left, picked = shortlist, []
        while left and clears(left[0][1]):
            move, gain = left[0]
            made = move.make(state)
            picked.append({**self._row(move, gain, first), "commit": self._example(state, made, len(picked))})
            state, now = made, self.replayer.read(made)
            rebuilds = self.replayer.rebuilds(state)
            left = sorted(((m, self._gain(m, state, now, rebuilds)) for m, _ in left[1:]), key=order)
        overtaken = [self._row(m, g, first) for m, g in left if clears(first[id(m)])]
        return {
            "before": before,
            "after": now,
            "picked": picked,
            "overtaken": sorted(overtaken, key=lambda row: (-row["alone"]["share"], row["name"])),
            "below": [self._row(m, g, first) for m, g in left if not clears(first[id(m)])],
            "untimed": sorted((self._row(m, g, first) for m, g in untimed), key=lambda r: (-r["builds"], r["name"])),
            "worthless": sum(1 for _, gain in alone if gain["score"] <= 0) - len(untimed),
            "not_repriced": max(0, sum(1 for _, gain in alone if gain["score"] > 0) - SHORTLIST),
        }

    def _example(self, state: State, made: State, rank: int) -> Optional[str]:
        return self.replayer.most_spared(state, made, self.by_time) or None if rank < TO_TRY else None

    def _row(self, move: Move, gain: dict, first: dict) -> dict:
        return {
            "move": move.kind,
            "name": move.name,
            "does": move.does,
            "evidence": move.evidence,
            **move.where,
            "cost": self.costs[move.kind],
            **gain,
            "alone": {name: first[id(move)][name] for name in (*Reading._fields, "share")},
        }


# The cutoff nobody has measured -----------------------------------------------------------------------------------


def _ceiling(replayer: Replayer, by_time: bool, pair: Optional[dict]) -> dict:
    """What stopping at an unchanged output would save: were every rebuild identical, and at each element alone.

    An element alone spares at most what its output reaches, each time the window rebuilds it: with the elements tried
    in that order, the first bound under the last one kept ends the search."""
    today = State()
    before, rebuilds = replayer.read(today), replayer.rebuilds(today)
    reached, tables = replayer._reached(today)[0], replayer._table(today)
    bounds = []
    for at, name in enumerate(replayer.names):
        mask = reached[at] & replayer.counted
        whole = replayer._time(mask, tables) if by_time else _popcount(mask)
        bounds.append((-whole * rebuilds[at], name))
    read = _pair_read(pair)
    verdicts = {row["element"]: row for row in read["elements"]} if read else {}
    unit = "build_us" if by_time else "builds"
    kept: list[dict] = []
    for bound, name in sorted(bounds):
        if len(kept) == _TOP and -bound <= kept[-1][f"saved_{unit}"] or not bound:
            break
        spared = replayer.saved(before, State(stable=frozenset([name])))
        if spared[unit] > 0:
            row = verdicts.get(name)
            seen = row["verdict"] if row and row["cause"] == "dependency" else None
            kept.append(
                {"element": name, "saved_builds": spared["builds"], "saved_build_us": spared["build_us"], "seen": seen}
            )
            kept.sort(key=lambda r: (-r[f"saved_{unit}"], r["element"]))
            del kept[_TOP:]

    def together(names) -> dict:
        spared = replayer.saved(before, State(stable=frozenset(names)))
        return {"saved_builds": spared["builds"], "saved_build_us": spared["build_us"]}

    return {
        "everywhere": together(replayer.names),
        "together": together(row["element"] for row in kept),
        "elements": kept,
    }


def _pair_read(pair: Optional[dict]) -> Optional[dict]:
    return pair["cutoff"] if pair else None


def _pair_summary(pair: Optional[dict]) -> Optional[dict]:
    read = _pair_read(pair)
    if not read:
        return None
    changed = [row["element"] for row in read["elements"] if row["cause"] == "own"]
    return {"changed": sorted(changed), "rekeyed": read["rekeyed"], "skipped": read["skipped"]}


# The document -----------------------------------------------------------------------------------------------------


@dataclass
class Asked:
    """What the command line said beside the window; `pair` is a `cutoff/v1`."""

    run_dir: Optional[str] = None
    pair: Optional[dict] = None
    interface_rate: float = 0.0
    full_builds: float = 0.0
    floor: float = FLOOR
    costs: Optional[dict] = None
    by: Optional[str] = None  # "time" or "builds"; time where there is any
    churn: Optional[Churn] = None  # the window, where it is already replayed


def read(
    project: str,
    since: Optional[str] = None,
    targets=(),
    options: Optional[dict] = None,
    asked: Optional[Asked] = None,
) -> dict:
    """The document: `bga churn`'s window, and the moves ranked over it."""
    from .edge_whatif import native_report_beside

    asked = asked or Asked()
    run_dir, pair = asked.run_dir, asked.pair
    churn = asked.churn or history(project, since, targets, options, run_dir)
    names = {element["name"] for element in churn.document["elements"]}
    built = {uid: us for uid, us in run_times(run_dir)[0].items() if uid in names} if run_dir else {}
    cost = churn.document["rebuild_cost"]
    if asked.by == "time" and "not_priced" in cost:
        raise ProjectError(f"--by time: {cost['not_priced']}.")
    by_time = asked.by != "builds" and "not_priced" not in cost
    if asked.full_builds and not by_time:
        raise ProjectError("--full-builds weighs the critical path in build time: give a --run that measured some.")

    replayer = Replayer(churn.replay, churn.judged or [], built, INTERFACE_US, asked.interface_rate)
    evidence = _Evidence(replayer, built)
    evidence.ties(churn.document["couplings"])
    report = native_report_beside(run_dir, names) if run_dir else None
    why = "no capture given (--run RUN)" if run_dir is None else ""
    if report is not None:
        why = str(report.get("plane2_refusal") or "")
    elif not why:
        why = "the run has no Plane 2 report beside it"
    evidence.reads(report, why)
    evidence.outputs(pair)
    evidence.compiles(report, why)
    if not by_time:
        dropped = [move for move in evidence.moves if move.kind == RECC]
        evidence.moves = [move for move in evidence.moves if move.kind != RECC]
        if dropped:
            row = next(row for row in evidence.read if row["move"] == RECC)
            row.update(candidates=0, missing="it saves time and no rebuild, so it has no rank by builds")
    for kind, reason in UNREAD.items():
        evidence._missing(kind, reason)

    costs = {**dict.fromkeys(MOVES, 1.0), **(asked.costs or {})}
    ranked = _Ranking(replayer, by_time, asked.full_builds, costs, asked.floor).run(evidence.moves)
    before, after = ranked["before"], ranked["after"]
    commits = churn.document["commits"]
    return schemas.stamp(
        {
            **{name: churn.document[name] for name in ("head", "graph", "window", "unreadable")},
            "commits": {name: commits[name] for name in ("read", "not_judged", "replayed", "keying")},
            "run": cost.get("run"),
            "ranked_by": "build_us" if by_time else "builds",
            "priced": {"builds": cost.get("priced_builds", 0), "elements": len(built)},
            "assumed": {
                "interface_rate": asked.interface_rate,
                "interface_us": INTERFACE_US,
                "full_builds": asked.full_builds,
                "floor": asked.floor,
                "costs": costs,
            },
            "assumptions": [{"id": key, "text": text} for key, text in ASSUMPTIONS.items()],
            "evidence": evidence.read,
            "before": before._asdict(),
            "after": after._asdict(),
            "moves": ranked["picked"],
            "overtaken": ranked["overtaken"],
            "below_floor": ranked["below"],
            "untimed": ranked["untimed"],
            "not_repriced": ranked["not_repriced"],
            "saves_nothing": ranked["worthless"],
            "cutoff_ceiling": _ceiling(replayer, by_time, pair),
            "pair": _pair_summary(pair),
        },
        schemas.MOVES,
    )


# Text -------------------------------------------------------------------------------------------------------------


def _percent(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


def _worth(document: dict, row: dict) -> float:
    """What the ranking weighs: builds, or time with the full builds asked for."""
    if document["ranked_by"] == "builds":
        return row["builds"]
    return row["build_us"] + document["assumed"]["full_builds"] * row["critical_path_us"]


def _amount(document: dict, row: dict) -> str:
    worth = round(_worth(document, row))
    return _time(worth) if document["ranked_by"] == "build_us" else f"{worth:,}"


def _head(document: dict) -> list:
    before, after, moves = document["before"], document["after"], document["moves"]
    by_time, days = document["ranked_by"] == "build_us", plural(document["window"]["days"], "day")
    whole, left = _worth(document, before), _worth(document, after)
    if not whole and not moves:
        return [f"No replayed commit re-keyed a build in {days}, so no move has anything to save."]

    def said(value: float) -> str:
        return f"{_time(round(value))} of build time" if by_time else f"{round(value):,} builds"

    if moves:
        first = (
            f"{plural(len(moves), 'move')} would take {days} of changes from {said(whole)} to {said(left)} "
            f"({_percent(left - whole, whole)}), at most."
        )
    else:
        first = (
            f"No move clears the floor of {document['assumed']['floor']:.1%} of the {said(whole)} "
            f"{days} of changes cost."
        )
    lines = [first]
    if by_time:
        lines.append(
            f"Time is of the {document['priced']['elements']:,} elements this run built, "
            f"{_percent(document['priced']['builds'], before['builds'])} of the {round(before['builds']):,} re-keyed "
            "builds; the rest have none. --by builds ranks them all."
        )
        if document["assumed"]["full_builds"]:
            lines.append(
                f"With {document['assumed']['full_builds']:g} full builds in the window as well: every time here but the "
                "cutoff's counts their critical path that many times."
            )
    return lines


def _table(document: dict) -> list:
    rows, by_time = document["moves"], document["ranked_by"] == "build_us"
    if not rows:
        return []
    lines = [
        "",
        "Best first, each priced over the graph the ones above it leave:",
        f"{'saves':>10} {'':>6} {'alone':>10}  what to do",
    ]
    for row in rows:
        alone = _amount(document, row["alone"])
        lines.append(
            f"{_amount(document, row):>10} {row['share']:>6.1%} {alone:>10}  {row['move']}: {printable(row['does'])}"
        )
        lines.append(f"{'':>28}  ({printable(row['evidence'])})")
        if by_time and row["critical_path_us"] > 0:
            lines.append(f"{'':>28}  and {_time(row['critical_path_us'])} off the critical path of a full build")
    return lines


def _others(document: dict) -> list:
    lines = []
    if document["overtaken"]:
        lines += ["", "Worth it alone, and not after the moves above:"]
        lines += [f"  {row['move']}: {printable(row['name'])}" for row in document["overtaken"][:_TOP]]
        if len(document["overtaken"]) > _TOP:
            lines.append(f"  and {len(document['overtaken']) - _TOP:,} more (all in -f json)")
    if document["untimed"]:
        shown = ", ".join(
            f"{printable(row['name'])} ({round(row['builds']):,} builds)" for row in document["untimed"][:_NAMED]
        )
        lines += [
            "",
            f"Not ranked: {plural(len(document['untimed']), 'move')} that would spare builds this run did not measure: {shown}.",
        ]
    below = document["below_floor"]
    if below:
        best = below[0]
        lines += [
            "",
            f"Below the floor of {document['assumed']['floor']:.1%}: {plural(len(below), 'move')}, the best "
            f"{printable(best['name'])} ({_amount(document, best)}).",
        ]
    if document["not_repriced"]:
        lines.append(
            f"{plural(document['not_repriced'], 'smaller move')} beyond the best {SHORTLIST} were priced alone only."
        )
    return lines


def _ceiling_lines(document: dict) -> list:
    ceiling, by_time = document["cutoff_ceiling"], document["ranked_by"] == "build_us"
    unit = "saved_build_us" if by_time else "saved_builds"
    whole, rows = document["before"]["build_us" if by_time else "builds"], ceiling["elements"]
    if not rows:
        return []

    def said(block: dict) -> str:
        amount = round(block[unit])
        return f"{_time(amount) if by_time else f'{amount:,} builds'} ({_percent(block[unit], whole)})"

    lines = [
        "",
        "Early cutoff, not measured: what it would save were an element's output unchanged whenever only its",
        f"dependencies changed. Everywhere it is {said(ceiling['everywhere'])}; at these {len(rows)} alone, together, "
        f"{said(ceiling['together'])}:",
    ]
    seen = {"identical": ": the pair saw it identical", "different": ": the pair saw it change", None: ""}
    lines += [f"  {said(row):>26}  {printable(row['element'])}{seen.get(row['seen'], ': not known')}" for row in rows]
    lines.append(
        "To measure one: capture the builds before and after a change to something it depends on, then `--pair` with the "
        "two runs ranks each element that came out identical."
    )
    pair = document["pair"]
    if pair:
        lines.append(
            f"The pair given: {pair['skipped']:,} of {plural(pair['rekeyed'], 're-keyed element')} would not have been "
            f"rebuilt after a change to {printable(named_some(pair['changed'], _NAMED)) or 'no element of its own'}."
        )
    return lines


def _try_lines(document: dict) -> list:
    first = document["moves"][:TO_TRY]
    if not first:
        return []
    lines = [
        "",
        "Try first, one at a time: from the commit before the one named, on a branch with the move and on one without,",
    ]
    lines.append("build, apply the commit and `bga snapshot` the rebuild; `bga compare` of the two says what it saved.")
    lines += [
        f"  {row['move']}: {printable(row['name'])}" + (f", with commit {row['commit'][:9]}" if row["commit"] else "")
        for row in first
    ]
    return lines


def _window_lines(document: dict) -> list:
    window, commits, unread = document["window"], document["commits"], document["unreadable"]
    lines = [
        f"  {commits['replayed']:,} commits replayed, {commits['not_judged']:,} not judged; `bga churn` names why",
    ]
    if window["truncated"]:
        lines.append("  the clone is shallow, so the window's older commits are missing")
    if unread:
        names = named_some([printable(row["name"]) for row in unread], _NAMED)
        lines.append(f"  not readable, so what they tie together is not seen: {names}")
    return lines


def render(document: dict) -> str:
    lines = [*_head(document), *_table(document), *_others(document), *_ceiling_lines(document), *_try_lines(document)]
    lines += ["", "Read for this:", *_window_lines(document)]
    for row in document["evidence"]:
        said = (
            f"{plural(row['candidates'], 'candidate')} from {row['from']}" if row["missing"] is None else row["missing"]
        )
        if row["elsewhere"]:
            said += f" ({row['elsewhere']:,} more not in this checkout)"
        lines.append(f"  {row['move']}: {printable(said)}")
    lines += [f"  [{assumption['id']}] {assumption['text']}" for assumption in document["assumptions"]]
    if document["assumed"]["interface_rate"] == 0:
        lines.append(
            "  A split assumes no change touches the interface; `bga interface-churn` reads how often one does."
        )
    return "\n".join(lines)
