"""UX-3751: what waits, grouped by part of the tool and effect on the user.

    python3 tools/dev_lows.py                       # the groups, largest first
    python3 tools/dev_lows.py --group hook stops    # one group's findings
    python3 tools/dev_lows.py --end KEY --as "fixed UX-N" --round N
    python3 tools/dev_lows.py --end KEY --as "dropped REASON" --round N

Three kinds wait: a breaker's Low line in a round document, an open line of
`docs/backlog/bookkeeping.md`, an idea in `docs/backlog/parked.md`; the open
Low rows stand beside them. A Low line is

    - low · `path` · <class> · <effect> · <what> · `<input>`

A row carries groups with `**Lows:** `part` · effect` in its header: their
lines wait with it. A line ends in `docs/backlog/low-ends/round-N.md`, one
file for each round that ends any, so its round document never changes.
`problems()` is the check `dev_close_task.py --check` runs: a group seen
twice needs an open row above Low, or any row where no user meets it.
"""

import argparse
import collections
import pathlib
import posixpath
import re
import sys
import textwrap

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dev_bookkeeping

REPO = pathlib.Path(__file__).resolve().parents[1]
AUDITS = REPO / "docs" / "audits"
SCENARIOS = REPO / "docs" / "backlog" / "scenarios"
#: breaker.md's seven fault classes, one word each; a Low names one.
CLASSES = ("signal", "failed-write", "identity", "capacity", "scale", "unrun-mode", "ordering")
#: The effect that no user of bga meets: its rows may stay Low.
OURS = "ours"
#: What the user meets; the last word is for our own tests, tools and history.
EFFECTS = {
    "stops": "a build or step that would have passed fails",
    "hangs": "a wait with no end, or far past its bound",
    "interrupt": "a Ctrl-C or a stop is lost, doubled, late or told wrongly",
    "over-pool": "more jobs than slots run, or the pool is ignored",
    "wrong-figure": "a number or a verdict is wrong",
    "wrong-element": "cost, files or tokens under another element or process",
    "lost-data": "a record or a path is missing",
    "mixed-files": "files lost, left behind or mixed after a capture",
    "slow": "more time, CPU or memory, or idle slots",
    "message": "a wrong or missing message, exit code or user document",
    OURS: "only our tests, tools or round history",
}
#: The first prefix that matches names the part.
PARTS = (
    ("tools/native_trace/hook.c", "hook"),
    ("tools/native_trace/spine.c", "spine"),
    ("tools/native_trace/bwrap_shim.py", "shim"),
    ("tools/native_trace/recc_cost.py", "caches"),
    ("tools/cache_", "caches"),
    ("examples/19-recc-cache-only/", "caches"),
    ("tools/sandbox_daemons.py", "daemons"),
    ("tools/jobserver/client/", "make-client"),
    ("tools/jobserver/", "pool"),
    ("tools/bst_run_wrapped.py", "capture"),
    ("tools/bga_snapshot.py", "capture"),
    ("tools/bga_", "report"),
    ("tools/capture_folder.py", "capture"),
    ("tools/capture_owner.py", "capture"),
    ("tools/process_tree.py", "capture"),
    ("tools/stdio_sink.py", "capture"),
    ("tools/bst_", "tracer"),
    ("tools/native_trace", "tracer"),
    ("tools/vcpu/", "lab"),
    ("bga/viewer/", "page"),
    ("bga/", "report"),
    ("docs/guides/", "guides"),
    ("docs/", "records"),
    ("", "process"),
)
PART_NAMES = tuple(dict.fromkeys(name for _prefix, name in PARTS))
#: A round before this one may leave a line's effect out: lanes were open when the word came in.
EFFECT_FROM = 330
#: A Low row from this id on names its group.
ROW_FROM = 3840
SIGHTINGS_FOR_A_ROW = 2
UNSORTED = "unsorted"
WIDTH = 150

LINE = re.compile(r"^- low · `([^`]+)` · (\S+) · (?:(" + "|".join(EFFECTS) + r") · )?(.+?) · `([^`]*)`\s*$", re.M)
END = re.compile(r"^- ([0-9a-f]{7}) · (fixed UX-(\d+)|dropped \S.*)$")
_HEADER = re.compile(r"^\*\*Lows:\*\*[ \t]*(.*?)[ \t]*$", re.M)
_CLAIM = re.compile(r"`([^`]+)` · ([\w-]+)")
_PRIORITY = re.compile(r"\*\*Priority:\*\*\s*(\w+)")
_OPEN = re.compile(r"\*\*Status:\*\*\s*[🔴🟡]")
_FOUND_BY = re.compile(r"\*\*Found by:\*\*(.*?)(?:\|\s*\*\*|$)", re.M)
_IDEA = re.compile(r"^\| (?!idea \|)([^|]+) \|", re.M)

Low = collections.namedtuple("Low", "key round part fault_class effect path what input")
Row = collections.namedtuple("Row", "uid priority claims title breaker")
Group = collections.namedtuple("Group", "lines rows")
Sources = collections.namedtuple("Sources", "audits scenarios ledger parked")
SOURCES = Sources(AUDITS, SCENARIOS, dev_bookkeeping.LEDGER, REPO / "docs" / "backlog" / "parked.md")


def part_of(path):
    """The part of the tool a path belongs to; `./a/../b` reads as `b`."""
    path = posixpath.normpath(path.strip())
    return next(name for prefix, name in PARTS if path.startswith(prefix))


def _sections(audits):
    """`(round, document name, text)` of each `## Breaker Lows` section."""
    for doc in sorted(pathlib.Path(audits).glob("round-*.md")):
        parts = re.split(r"\n## breaker lows[^\n]*", "\n" + doc.read_text(encoding="utf-8"), maxsplit=1, flags=re.I)
        number = re.match(r"round-(\d+)", doc.name)
        if len(parts) == 2 and number:
            yield int(number.group(1)), doc.name, parts[1].split("\n## ", 1)[0]


def lines(audits=AUDITS):
    """Every breaker Low line, ended or not, once for each round document."""
    found = {}
    for number, _name, section in _sections(audits):
        for path, fault_class, effect, what, given in LINE.findall(section):
            key = dev_bookkeeping.derive_key(posixpath.normpath(path.strip()), f"r{number} · {what}")
            found.setdefault(key, Low(key, number, part_of(path), fault_class, effect or UNSORTED, path, what, given))
    return list(found.values())


def malformed(audits=AUDITS):
    """Each `- low` line that is off the form, names no closed class, or, from `EFFECT_FROM` on, no effect."""
    return [
        f"{name}: {line.strip()}"
        for number, name, section in _sections(audits)
        for line in section.splitlines()
        if re.match(r"[-*+]\s*low\b", line.strip(), re.I)
        and not ((m := LINE.match(line)) and m.group(2) in CLASSES and (m.group(3) or number < EFFECT_FROM))
    ]


def _ends_beside(audits):
    return pathlib.Path(audits).parent / "backlog" / "low-ends"


def ends(folder):
    """`({key: how}, problems)` over `low-ends/round-*.md`."""
    found, problems = {}, []
    for doc in sorted(pathlib.Path(folder).glob("round-*.md")):
        for line in doc.read_text(encoding="utf-8").splitlines():
            if not line.startswith("- "):
                continue
            match = END.match(line)
            if not match:
                problems.append(f"low-ends/{doc.name}: not `- key · fixed UX-N` or `- key · dropped reason`: {line}")
            else:
                found[match.group(1)] = match.group(2)
    return found, problems


def rows(scenarios=SCENARIOS):
    """The open task files, each with the groups its `**Lows:**` header names."""
    found = []
    for path in sorted(pathlib.Path(scenarios).glob("UX-*.md")):
        text = path.read_text(encoding="utf-8")
        head = text.split("\n## ", 1)[0]
        number, priority, by = re.match(r"UX-(\d+)-", path.name), _PRIORITY.search(head), _FOUND_BY.search(head)
        if number and priority and _OPEN.search(head):
            header = _HEADER.search(head)
            title = re.sub(r"^#\s*UX-\d+:\s*", "", head.split("\n", 1)[0])
            claims = _CLAIM.findall(header.group(1)) if header else []
            by_breaker = bool(by and "breaker" in by.group(1).lower())
            found.append(Row(int(number.group(1)), priority.group(1), claims, title, by_breaker))
    return found


def groups(audits=AUDITS, scenarios=SCENARIOS):
    """`{(part, effect): Group}` of the lines with no end and the open rows that name the group."""
    ended, _problems = ends(_ends_beside(audits))
    found = collections.defaultdict(lambda: Group([], []))
    for low in lines(audits):
        if low.key not in ended:
            found[low.part, low.effect].lines.append(low)
    for row in rows(scenarios):
        for claim in row.claims or ([(UNSORTED, UNSORTED)] if row.priority == "Low" else []):
            found[claim].rows.append(row)
    return dict(found)


def sightings(group):
    """How often a group was seen: a round with a waiting line, or a Low row, is one."""
    return len({low.round for low in group.lines}) + sum(row.priority == "Low" for row in group.rows)


def _group_problem(name, group):
    part, effect = name
    seen, carried = sightings(group), [r for r in group.rows if r.priority != "Low" or effect == OURS]
    if UNSORTED in name or seen < SIGHTINGS_FOR_A_ROW or carried:
        return None
    has = "only Low rows: " + ", ".join(f"UX-{r.uid}" for r in group.rows) if group.rows else "no row"
    return (
        f"`{part}` · {effect} was seen {seen} times and has {has} - "
        "one row above Low for the common cause carries it (`dev_lows.py --group`), or its lines end"
    )


def _row_problems(found, scenarios):
    for row in rows(scenarios):
        for part, effect in row.claims:
            if part not in PART_NAMES or effect not in EFFECTS:
                yield f"UX-{row.uid}: **Lows:** `{part}` · {effect} is no known part and effect"
        if row.priority != "Low" or row.uid < ROW_FROM:
            continue
        if not row.claims:
            yield f"UX-{row.uid}: a Low row names no **Lows:** `part` · effect"
        elif row.breaker and all(sightings(found[c]) < SIGHTINGS_FOR_A_ROW for c in row.claims):
            yield f"UX-{row.uid}: a breaker's first-sighting Low is one line in its round document, not a row"


def problems(scenarios=SCENARIOS, audits=AUDITS):
    """What `--check` reds: a line or an end off its form, a repeat with no row above Low, a row off its group."""
    ended, wrong = ends(_ends_beside(audits))
    known, files = {low.key for low in lines(audits)}, {p.name.split("-", 2)[1] for p in scenarios.glob("UX-*.md")}
    found = groups(audits, scenarios)
    wrong += [f"audits/{m}: not `- low · `path` · class · effect · what · `input``" for m in malformed(audits)]
    for key, how in ended.items():
        if key not in known:
            wrong.append(f"low-ends: {key} is no Low line's key")
        if how.startswith("fixed") and how.split("-")[1].zfill(4) not in files:
            wrong.append(f"low-ends: {key} is {how}, and no task file has that id")
    wrong += [p for name in sorted(found) if (p := _group_problem(name, found[name]))]
    return wrong + list(_row_problems(found, scenarios))


def ledger_groups():
    """The bookkeeping ledger's open lines, by part: `{(part, OURS): [entry]}`."""
    found = collections.defaultdict(list)
    for entry, _sweeps in dev_bookkeeping.sweep(dev_bookkeeping.Paths(SOURCES.ledger, REPO)):
        found[part_of(entry.path), OURS].append(entry)
    return found


def ideas():
    """The ideas not filed, one string each."""
    return _IDEA.findall(SOURCES.parked.read_text(encoding="utf-8"))


def render():
    """The groups, largest first, then the ideas as one line."""
    found, ledger = groups(SOURCES.audits, SOURCES.scenarios), ledger_groups()
    size = {
        name: len(getattr(found.get(name), "lines", ()))
        + len(ledger.get(name, ()))
        + sum(r.priority == "Low" for r in getattr(found.get(name), "rows", ()))
        for name in {*found, *ledger}
    }
    out, once = [f"{'part':<12} {'effect':<14} {'Lows':>4} {'rounds':<10} rows"], []
    for name in sorted(filter(size.get, size), key=lambda n: (-size[n], n)):
        group = found.get(name, Group([], []))
        rounds = sorted({low.round for low in group.lines} | {e.filed for e in ledger.get(name, ())})
        if size[name] == 1 and not group.rows:
            once.append(" ".join(name))
            continue
        span = "-" if not rounds else f"r{rounds[0]}" + (f"-{rounds[-1]}" if len(rounds) > 1 else "")
        shown = " ".join(f"UX-{r.uid}({r.priority[0]})" for r in sorted(group.rows, key=lambda r: r.priority == "Low"))
        out.append(f"{name[0]:<12} {name[1]:<14} {size[name]:>4} {span:<10} {shown or 'no row'}"[:WIDTH])
    out += textwrap.wrap("seen once, no row: " + ", ".join(once), WIDTH, subsequent_indent="  ") if once else []
    out.append(
        f"{sum(size.values())} Lows in {sum(map(bool, size.values()))} groups; {len(ideas())} ideas in parked.md"
    )
    return "\n".join(out)


def render_group(name):
    """Every finding of one group: its lines with their keys, its ledger lines, its rows."""
    group = groups(SOURCES.audits, SOURCES.scenarios).get(name, Group([], []))
    out = [
        f"{low.key} r{low.round} `{low.path}` · {low.fault_class} · {low.what} · `{low.input}`" for low in group.lines
    ]
    out += [f"ledger r{e.filed} `{e.path}` · {e.what}" for e in ledger_groups().get(name, ())]
    out += [f"UX-{r.uid} {r.priority}: {r.title}" for r in group.rows]
    return "\n".join(out) or f"nothing waits under {' · '.join(name)}"


def end(key, how, number, audits=AUDITS):
    """Write one end into the round's own file; the line it ends is not touched."""
    line = f"- {key} · {how}"
    if not END.match(line):
        raise ValueError(f"not `fixed UX-N` or `dropped <reason>`: {how!r}")
    if key not in {low.key for low in lines(audits)}:
        raise ValueError(f"{key} is no Low line's key")
    if key in ends(_ends_beside(audits))[0]:
        raise ValueError(f"{key} has an end already")
    doc = _ends_beside(audits) / f"round-{number}.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    text = doc.read_text(encoding="utf-8") if doc.exists() else f"# Low lines ended in round {number}\n\n"
    doc.write_text(text + line + "\n", encoding="utf-8")
    return line


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--group", nargs=2, metavar=("PART", "EFFECT"))
    parser.add_argument("--end", metavar="KEY")
    parser.add_argument("--as", dest="how", metavar="END")
    parser.add_argument("--round", type=int)
    parser.add_argument("--effects", action="store_true", help="print the closed list of effects")
    args = parser.parse_args(argv)
    if args.end and not (args.how and args.round):
        parser.error("--end needs --as and --round")
    try:
        if args.effects:
            print("\n".join(f"{word:<14} {what}" for word, what in EFFECTS.items()))
        elif args.end:
            print(end(args.end, args.how, args.round))
        else:
            print(render_group(tuple(args.group)) if args.group else render())
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
