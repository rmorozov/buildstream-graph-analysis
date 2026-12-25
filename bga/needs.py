"""What each command needs: the one table `bga --help`, each command's `Needs:` line and `docs/guides/cli.md` print.

`UX-3311`. A name of two words is a subcommand whose need differs from its command's.
"""

from typing import Optional

#: Where the documents are read: the installed package holds none.
DOCS = "https://github.com/rmorozov/buildstream-graph-analysis/blob/main/docs/"

#: What "a finished capture" may be, said once; `run_store.resolve` is what makes it true.
CAPTURE = "one finished capture: @last, a snapshot or run folder, or a bundle file"

READ, COMPARE, BEFORE, TAKE, PIECES, MAINTAIN = "read", "compare", "before", "take", "pieces", "maintain"

#: Group -> the heading above its commands, in the order `bga --help` prints them.
GROUPS: dict[str, str] = {
    READ: "read one finished capture (no build; a folder or a bundle needs no project):",
    COMPARE: "compare captures (no build):",
    BEFORE: "with no capture (no build):",
    TAKE: "take a capture (runs your build):",
    PIECES: "one step at a time (the pieces `snapshot` runs, and format converters):",
    MAINTAIN: "maintainer tools (not part of analysing a build):",
}

#: Command -> (group, need). The order inside a group is the order printed.
NEEDS: dict[str, tuple[str, str]] = {
    "analyze": (READ, CAPTURE),
    "view": (READ, CAPTURE),
    "timeline": (READ, "one finished capture with its build log"),
    "correlate": (READ, "one finished capture with its Plane 2 report"),
    "blast": (READ, "one finished capture; with --no-cost and none, just a project"),
    "whatif": (READ, CAPTURE),
    "sweep": (READ, CAPTURE),
    "graph": (READ, CAPTURE),
    "floors": (READ, CAPTURE),
    "replay": (READ, CAPTURE),
    "utilisation": (READ, CAPTURE),
    "diagnostics": (READ, CAPTURE),
    "rebuild-set": (READ, CAPTURE),
    "cross-check": (READ, "one finished capture, and its analysis as JSON"),
    "bundle": (READ, "one snapshot to pack; --load, --resolve and --anonymize need a project"),
    "compare": (COMPARE, "two finished captures; a noise band needs three or more"),
    "cutoff": (COMPARE, "two finished captures"),
    "cache-trend": (COMPARE, "two or more finished captures, oldest first"),
    "variant-cost": (COMPARE, "two or more finished captures, one per variant"),
    "baseline": (COMPARE, "a git remote that holds captures as refs; --candidate, one capture"),
    "doctor": (BEFORE, "nothing, or a project to check too; it says what can be done here"),
    "churn": (BEFORE, "a project in git; no `bst`. --run prices it from one capture"),
    "moves": (BEFORE, "a project in git; no `bst`. --run and --pair add what captures saw"),
    "interface-churn": (BEFORE, "a git repository, a `--filter=blob:none` clone too; no project"),
    "cache-logs": (BEFORE, "the logs BuildStream kept of past builds on this machine"),
    "jobserver": (BEFORE, "nothing; it checks the shell or sandbox it runs in"),
    "gen-synthetic": (BEFORE, "nothing; it writes made-up captures to learn on"),
    "snapshot": (TAKE, "a project and `bst`; --list, --aggregate, --capacity and --prune run no build"),
    "capture": (TAKE, "a project, `bst` and bubblewrap; it runs a build"),
    "reuse": (TAKE, "a project, `bst` and bubblewrap; it runs the build you give it, and takes no capture"),
    "wrap": (PIECES, "a project and `bst`; it runs the command you give it"),
    "extract": (PIECES, "a build's log, its project and `bst`; no build"),
    "run-context": (PIECES, "a build's log, or a finished capture"),
    "graph-from-show": (PIECES, "a project and `bst`; no build"),
    "log-to-chrome": (PIECES, "a build's log, or a finished capture"),
    "chrome-to-trace": (PIECES, "a Chrome trace that `bga log-to-chrome` wrote"),
    "native-to-chrome": (PIECES, "a raw Plane 2 log, or a finished capture"),
    "checkout-cost": (PIECES, "the log of a `bst` checkout"),
    "release-notes": (MAINTAIN, "this repository's own checkout"),
}

#: Switches that make a command answer another group's question: name -> (group, help, need).
SWITCHES: dict[str, tuple[str, str, str]] = {
    "snapshot --capacity N,RATE": (
        COMPARE,
        "How long do builds wait for N machines at RATE builds a day?",
        "three or more finished captures from one class of host",
    ),
}

#: Subcommands that need less than their command does.
SUBCOMMANDS: dict[str, str] = {
    "capture report": "a raw Plane 2 log from an earlier capture; no build, no project",
    "capture census": "a project; no build and no `bst`",
    "capture replay-sandbox": "bubblewrap and a sandbox command an earlier capture recorded",
}


#: A name kept for old scripts -> the command it is.
RENAMED = {"junction-cost": "variant-cost"}


def line(command: str, sub: Optional[str] = None) -> str:
    """`Needs: ...`, the first line of `bga COMMAND --help`."""
    command = RENAMED.get(command, command)
    return f"Needs: {SUBCOMMANDS.get(f'{command} {sub}') or NEEDS[command][1]}."


def listing(described: dict[str, str]) -> str:
    """The commands in `described` (name -> what to print), each group under its heading, its switches last."""
    width = max(map(len, described), default=0)
    lines = []
    for group, heading in GROUPS.items():
        names = [name for name, (g, _need) in NEEDS.items() if g == group and name in described]
        if names:
            lines += [heading, *(f"  {name:<{width}}  {described[name]}" for name in names)]
            lines += [f"  {name}  {said}" for name, (g, said, _need) in SWITCHES.items() if g == group]
    return "\n".join(lines)


def table() -> str:
    """`docs/guides/cli.md`'s table, one row a command under its group."""
    rows = ["| command | needs |", "|---|---|"]
    for group, heading in GROUPS.items():
        rows.append(f"| **{heading.rstrip(':')}** | |")
        rows += [f"| `bga {name}` | {need} |" for name, (g, need) in NEEDS.items() if g == group]
        rows += [f"| `bga {name}` | {need} |" for name, (g, _said, need) in SWITCHES.items() if g == group]
    return "\n".join(rows)
