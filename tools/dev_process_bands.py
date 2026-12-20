"""What the process did to itself, counted from the committed record.

    python tools/dev_process_bands.py
    python tools/dev_process_bands.py --window 40 --json

This repository measures its product obsessively and its process not at
all. Three signals count phrases the Outcome already writes; the fourth
reads the `Premise:` field `dev_close_task.py --outcome` writes, because
the phrase form read 0 % of a round that recorded seven (`UX-586`).

**It reports; it does not verdict.** A band needs a baseline and one
reading is not one (`UX-420`, whose first armed run reported 31 files
on an unchanged suite). The sharper reason is that half these rows are
ambiguous by direction: a rising "found a guard that could not
discriminate" means more bad guards *or* better detection, and a band
would fire on improvement. The falsify rate reads the same from both
ends and is where a band should start. `UX-497` has the argument.
"""

import argparse
import json
import pathlib
import re
import statistics
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
SCENARIOS = REPO / "docs/backlog/scenarios"
#: `UX-666`: the runs band's source. The Outcomes above say what the
#: *process* did; this table says what a *run* cost, and until now
#: nothing read it. `UX-2413`: `LEDGER` is frozen at round 236, `RUNS` holds one fragment per round after.
LEDGER = REPO / "docs/audits/agent-runs.md"
RUNS = REPO / "docs/audits/runs"
sys.path.insert(0, str(REPO))

#: `(key, headline, pattern)`. Every pattern is matched against the
#: **Outcome** only - a Motivation describing somebody else's
#: non-discriminating guard is not this item recording one of its own.
#:
#: The first three are phrases the repository already writes by
#: convention. The fourth is a **declared field** the Outcome skeleton
#: writes, `Premise: held | falsified - <one line>`: the phrase form
#: (`false premise|premise...(was|is) false`) missed "the premise is
#: falsified", "premise was wrong" and "premise is half wrong" and read
#: 0 % of a round that recorded seven - shape 1 of fixing guide SS5,
#: measured in `UX-586`. A metric needing a new ritual does stop being
#: collected, so the ritual is the skeleton's, not the writer's.
#:
#: `falsified` is the **Motivation's** claim not surviving measurement.
#: A Required Fix option that turned out unavailable is a *deviation*,
#: which is the row above; counting it here makes two rows one.
SIGNALS = (
    ("falsified", "recorded a mutation that reddened a new guard", re.compile(r"utations? verified red", re.I)),
    (
        "non_discriminating",
        "found a guard of its own that could not discriminate",
        re.compile(r"(did|does) not discriminate|non-discriminating", re.I),
    ),
    ("deviated", "deviated from its own Required Fix", re.compile(r"^\s*-?\s*\*\*None\.\*\*", re.M)),  # inverted below
    (
        "premise_false",
        "found the premise it was filed on false (of declared)",
        re.compile(r"^\s*\**Premise\**:\**\s*\**falsified\b", re.M | re.I),
    ),
)

#: The same field with either verdict - what `premise_stated` reads, so
#: an Outcome predating `UX-586` is counted neither way rather than
#: silently as "held".
PREMISE_DECLARED = re.compile(r"^\s*\**Premise\**:\**\s*\**(held|falsified)\b", re.M | re.I)


def outcome_of(text):
    """The Outcome section, or None if the item has not been closed."""
    if "## Outcome" not in text:
        return None
    return "## Outcome" + text.split("## Outcome", 1)[1]


def read(path):
    """`{key: bool}` for one task file, or None if it has no Outcome."""
    outcome = outcome_of(path.read_text(encoding="utf-8"))
    if outcome is None:
        return None
    found = {}
    for key, _headline, pattern in SIGNALS:
        hit = bool(pattern.search(outcome))
        # `deviated` is the one signal whose pattern matches the *absence*
        # of the thing being counted: the section is mandatory and says
        # "None." when there was no deviation. A file with no Deviation
        # section at all predates the heading and is not counted either
        # way, which `unstated` records rather than hides.
        if key == "deviated":
            stated = "Deviation from the Required Fix" in outcome
            found["deviation_stated"] = stated
            hit = stated and not hit
        # `premise_false` reads a declared field and not the prose around
        # it, so an Outcome declaring none is counted in neither
        # direction and `premise_stated` says how many can be.
        if key == "premise_false":
            found["premise_stated"] = bool(PREMISE_DECLARED.search(outcome))
        found[key] = hit
    return found


def census(paths):
    """`(rows, totals)` over every closed item, oldest id first."""
    rows = []
    for path in sorted(paths):
        found = read(path)
        if found is not None:
            rows.append((path.name, found))
    totals = {key: sum(1 for _n, f in rows if f[key]) for key, _h, _p in SIGNALS}
    for stated in ("deviation_stated", "premise_stated"):
        totals[stated] = sum(1 for _n, f in rows if f[stated])
    totals["outcomes"] = len(rows)
    return rows, totals


def rate(count, of):
    return 0.0 if not of else count / of


def report(rows, window):
    """The table, as a list of lines."""
    recent = rows[-window:]
    lines = [
        f"{len(rows)} closed item(s) carry an Outcome, of {len(list(SCENARIOS.glob('UX-*.md')))} task file(s).",
        "",
        f"{'':52s}  all     last {window}",
    ]
    for key, headline, _pattern in SIGNALS:
        # The premise row's denominator is the items that declare the
        # field, not every closed item: a rate over rows that cannot
        # answer reads the wrong population (fixing guide §5, shape 4).
        of_all, of_near = rows, recent
        if key == "premise_false":
            of_all = [r for r in rows if r[1]["premise_stated"]]
            of_near = [r for r in recent if r[1]["premise_stated"]]
        whole = rate(sum(1 for _n, f in of_all if f[key]), len(of_all))
        near = rate(sum(1 for _n, f in of_near if f[key]), len(of_near))
        lines.append(f"{headline:52s}  {whole:5.1%}   {near:5.1%}")
    stated = rate(sum(1 for _n, f in rows if f["deviation_stated"]), len(rows))
    declared = sum(1 for _n, f in rows if f["premise_stated"])
    near_declared = sum(1 for _n, f in recent if f["premise_stated"])
    lines += [
        "",
        f"{'states a Deviation section at all':52s}  {stated:5.1%}",
        f"{'declares a Premise field at all':52s}  "
        f"{rate(declared, len(rows)):5.1%}   {rate(near_declared, len(recent)):5.1%}"
        f"    ({declared} item(s) of {len(rows)}, UX-586 on)",
        "",
        "No band is drawn, for two reasons and the second is the",
        "stronger one:",
        "",
        "  1. A band needs a baseline and one reading is not one. See",
        "     UX-420 for what sizing a threshold on a single sample",
        "     cost - its first armed run reported 31 files on a suite",
        "     nobody had touched.",
        "  2. Two of these rows are ambiguous by direction. A rising",
        "     'found a guard that could not discriminate' means either",
        "     more bad guards or better detection, and on this record",
        "     it is the second: the falsify rate rose with it. A band",
        "     on an ambiguous metric fires at improvement.",
        "",
        "So the row to band first is the falsify rate, which is",
        "unambiguous - a new guard nobody mutated is a guard nobody",
        "knows can fail, in every direction.",
    ]
    return lines


#: A ledger cell the writer could not fill. Read as unknown, not zero -
#: a run cut before it reported has no token figure, and averaging it in
#: as 0 is the shape fixing guide SS5 calls reading a proxy.
UNKNOWN = ("—", "-", "", "?")


def _number(cell, suffix):
    """`190k` -> 190000, `88216` -> 88216, `35.4 m` -> 35.4, an unfilled cell -> None."""
    raw = cell.strip()
    text = raw.removesuffix(suffix).strip()
    if text in UNKNOWN:
        return None
    try:
        return float(text) * (1000 if suffix == "k" and raw.endswith("k") else 1)
    except ValueError:
        return None


def _round_of(path):
    return int(re.sub(r"\D", "", path.stem))


def ledger_files(ledger=LEDGER, runs=RUNS):
    """`UX-2413`: the frozen ledger, then each round's fragment in round order."""
    fragments = sorted(runs.glob("round-*.md"), key=_round_of) if runs.is_dir() else []
    return [ledger, *fragments]


def ledger_text(ledger=LEDGER, runs=RUNS):
    """Every ledger file's text, joined: the one reading of the whole ledger."""
    return "\n".join(p.read_text(encoding="utf-8") for p in ledger_files(ledger, runs))


def ledger_runs(path=None):
    """`UX-666`: one dict per ledger row, oldest first; no `path` reads the frozen ledger and every fragment."""
    runs = []
    text = ledger_text() if path is None else path.read_text(encoding="utf-8")
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")[1:-1]]
        # The header and the `|---|` separator split into nine cells
        # too; a round is the only one that is a number.
        if len(cells) not in (9, 10) or not cells[0].isdigit():
            continue
        # `UX-1351`'s cost cell sits after wall; a nine-cell row predates it.
        cost = _number(cells[7].removeprefix("$"), "") if len(cells) == 10 else None
        runs.append(
            {
                "round": cells[0],
                "agent": cells[1],
                "model": cells[2],
                "task": cells[3],
                "tokens": _number(cells[4], "k"),
                "calls": cells[5],
                "wall": _number(cells[6], "m"),
                "cost": cost,
                "outcome": cells[-2],
            }
        )
    return runs


UX_IN_TASK = re.compile(r"UX-(\d+)")


def shape_of(run):
    """`UX-706`'s shape for the task a run names, or None.

    Derived from the task file, never from the row: the row's own text
    says "(bounded)" in prose, and a prose cell is the thing this
    repository keeps finding out of date. A run naming no id - a
    researcher's sweep, a walk - has no shape, which is not "unknown"
    but "the question does not apply".
    """
    from tools import dev_close_task

    found = UX_IN_TASK.search(run["task"])
    if not found:
        return None
    try:
        text = dev_close_task.task_file(f"UX-{found.group(1)}").read_text(encoding="utf-8")
    except (OSError, SystemExit, ValueError):
        return None
    return dev_close_task.derived_shape(text)


def shape_report(runs):
    """`UX-708`: what a track cost, by the shape of what it was given.

    Over the **whole** ledger and not a window: 17 implementer runs is
    already a thin population to read a median from, and a window would
    make it thinner. Reported, not verdicted - the advisory in
    `CLAUDE.md` is the sentence this decides, and it is decided by a
    person reading the rows, not by a threshold here.
    """
    tracks = [r for r in runs if r["agent"] == "implementer"]
    by = {}
    for run in tracks:
        by.setdefault(shape_of(run), []).append(run)
    lines = [
        f"{len(tracks)} implementer run(s), by the shape `dev_close_task.py --shape` derives:",
        "",
        f"{'shape':12s}{'runs':>5s}{'median tokens':>15s}{'median wall':>13s}{'not merged':>12s}",
    ]
    for shape, group in sorted(by.items(), key=lambda kv: str(kv[0])):
        priced = [r["tokens"] for r in group if r["tokens"] is not None]
        walled = [r["wall"] for r in group if r["wall"] is not None]
        stalled = sum(1 for r in group if "merged" not in r["outcome"])
        tokens = f"{round(statistics.median(priced) / 1000)}k" if priced else "—"
        wall = f"{statistics.median(walled):.1f} m" if walled else "—"
        lines.append(f"{str(shape or '(no id)'):12s}{len(group):5d}{tokens:>15s}{wall:>13s}{stalled:>12d}")
    off = disagreements(tracks)
    if off:
        # Not resolved here. A row whose task file is `judgement` can
        # still hand a track a *bounded* slice of it - a burn-down batch
        # is the case - so the derivation is right about the row and
        # wrong about the run, and a reader adjusting the split needs to
        # see which rows (`UX-708`).
        lines += ["", f"the row's own word differs on {len(off)} of {len(tracks)}, each a batch of a larger row:"]
        lines += [f"  {task}: cell says {said}, file derives {derived}" for task, said, derived in off]
    return lines


SHAPE_IN_CELL = re.compile(r"\((mechanical|bounded|judgement)")


def disagreements(tracks):
    """`(task, what the cell says, what the file derives)` where they differ."""
    off = []
    for run in tracks:
        said = SHAPE_IN_CELL.search(run["task"])
        derived = shape_of(run)
        if said and derived and said.group(1) != derived:
            off.append((run["task"], said.group(1), derived))
    return off


def runs_report(runs, window):
    """The runs band, as a list of lines. It reports; it does not verdict -
    the same reason the bands above do not, and one more: the model column
    is what `CLAUDE.md`'s advisory is measured against, and an advisory
    that reads its own band is a loop."""
    recent = runs[-window:]
    lines = [
        f"{len(runs)} run(s) in the ledger; the last {len(recent)} by kind and model.",
        "",
        f"{'kind':14s}{'model':12s}{'runs':>6s}{'median tokens':>15s}{'median wall':>13s}{'median $':>10s}",
    ]
    kinds = {}
    for run in recent:
        kinds.setdefault((run["agent"], run["model"]), []).append(run)
    for (agent, model), group in sorted(kinds.items()):
        priced = [r["tokens"] for r in group if r["tokens"] is not None]
        walled = [r["wall"] for r in group if r["wall"] is not None]
        tokens = f"{round(statistics.median(priced) / 1000)}k" if priced else "—"
        wall = f"{statistics.median(walled):.1f} m" if walled else "—"
        costed = [r["cost"] for r in group if r["cost"] is not None]
        cost = f"${statistics.median(costed):.2f}" if costed else "—"
        lines.append(f"{agent:14s}{model:12s}{len(group):6d}{tokens:>15s}{wall:>13s}{cost:>10s}")
    cut = [r for r in runs if "cut" in r["outcome"].lower()]
    unpriced = [r for r in runs if r["tokens"] is None]
    lines += [
        "",
        f"cut or re-run: {len(cut)} of {len(runs)}"
        + (f" (round {', round '.join(r['round'] for r in cut)})" if cut else ""),
        f"no token figure: {len(unpriced)} of {len(runs)}",
        "",
        "No band is drawn. Two readings of one kind is not a",
        "baseline, and the column a band would fire on - tokens by",
        "model - is the one `CLAUDE.md`'s advisory already sets.",
        "",
    ] + shape_report(runs)
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--window", type=int, default=40, help="how many of the most recent items the second column covers (default 40)"
    )
    parser.add_argument("--json", action="store_true", help="the counts, for a later round to band")
    parser.add_argument(
        "--runs",
        type=int,
        metavar="N",
        help="instead of the Outcome bands: what the last N "
        "runs in docs/audits/agent-runs.md and docs/audits/runs/ cost, by "
        "agent kind and model (UX-666)",
    )
    args = parser.parse_args(argv)
    if args.runs:
        print("\n".join(runs_report(ledger_runs(), args.runs)))
        return 0

    paths = list(SCENARIOS.glob("UX-*.md"))
    if not paths:
        print(f"no task files under {SCENARIOS}", file=sys.stderr)
        return 2
    rows, totals = census(paths)
    if not rows:
        print("no closed item carries an Outcome section", file=sys.stderr)
        return 2
    if args.json:
        print(
            json.dumps(
                {
                    "totals": totals,
                    "window": args.window,
                    "recent": {
                        key: sum(1 for _n, f in rows[-args.window :] if f[key])
                        for key in [k for k, _h, _p in SIGNALS] + ["premise_stated"]
                    },
                },
                indent=2,
            )
        )
        return 0
    print("\n".join(report(rows, args.window)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
