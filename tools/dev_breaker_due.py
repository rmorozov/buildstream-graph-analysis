"""UX-1491: is a `breaker` due on this diff? Systems code is.

    python3 tools/dev_breaker_due.py --base origin/main [--head HEAD]
    python3 tools/dev_breaker_due.py --design TASK.md ...   # UX-1904
    python3 tools/dev_breaker_due.py --lows                 # UX-2414

`--design` exits 1 and names each task file whose Decision writes a
systems path but carries no `Proof:` line or no `## Attacks` section:
a systems lane is designed, and its design attacked, before it is built.

`--lows` lists each breaker Low (a `- low · ...` line under `## Breaker
Lows` in a round document) by key and the round documents it appears in;
a key in two needs a task file (`_close_task_checks.low_problems`).

Exit 1 and the paths when the diff touches the jobserver, the wrappers,
the hook or the tracer, or a task file whose Decision names an
`Invariant:` (UX-1492); 0 and "not due" otherwise. Rounds 179-180's 23
review findings all sat in those paths.
"""

import argparse
import pathlib
import posixpath
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dev_bookkeeping

SYSTEMS = ("tools/jobserver/", "tools/native_trace/", "tools/bst_native_build_tracer.py")
TASK = re.compile(r"^docs/backlog/scenarios/UX-\d+-[^/]+\.md$")
REPO = pathlib.Path(__file__).resolve().parents[1]
AUDITS = REPO / "docs" / "audits"
#: breaker.md's seven fault classes, one word each; a Low names one.
LOW_CLASSES = ("signal", "failed-write", "identity", "capacity", "scale", "unrun-mode", "ordering")
LOW_LINE = re.compile(r"^- low · `([^`]+)` · (\S+) · (.+?) · `([^`]*)`\s*$", re.M)
#: A second sighting makes a Low a row (`UX-2414`).
SIGHTINGS_FOR_A_ROW = 2
INVARIANT = re.compile(r"^Invariant:\s*(?!none\b)\S", re.M | re.I)


def names_invariant(text):
    """True when a task file's Decision names an invariant other than none."""
    return bool(INVARIANT.search(decision(text)))


def decision(text):
    """The `## Decision` section's text, or empty."""
    return text.split("## Decision", 1)[1].split("\n## ", 1)[0] if "## Decision" in text else ""


def decision_files(text):
    """The paths on the Decision's `Files:` line and its indented continuations."""
    found = re.search(r"^Files:(.*(?:\n[ \t]+\S.*)*)", decision(text), re.M)
    return re.findall(r"[\w./-]+/[\w./-]+|[\w-]+\.\w+", found.group(1)) if found else []


def design_problems(text):
    """What a systems row's design lacks before an implementer may run (UX-1904)."""
    if not decision(text).strip():
        return ["no ## Decision: nothing says it stays out of systems code"]
    if not due(decision_files(text)):
        return []
    problems = []
    if not re.search(r"^Proof:[ \t]*\S", decision(text), re.M):
        problems.append("no Proof: line in its Decision")
    attacks = text.split("\n## Attacks", 1)[1].split("\n## ", 1)[0] if "\n## Attacks" in text else ""
    if not attacks.strip():
        problems.append("no ## Attacks section from the breaker's design pass")
    return problems


def low_key(path, fault_class):
    """A Low's key: `sha1("path · class")[:7]`, the bookkeeping ledger's own; `./a/../b` keys as `b`."""
    return dev_bookkeeping.derive_key(posixpath.normpath(path.strip()), fault_class)


def _low_sections(audits):
    """`(document name, text of its `## Breaker Lows` section)` for each that has one."""
    for doc in sorted(pathlib.Path(audits).glob("round-*.md")):
        parts = re.split(r"\n## breaker lows[^\n]*", "\n" + doc.read_text(encoding="utf-8"), maxsplit=1, flags=re.I)
        if len(parts) == 2:
            yield doc.name, parts[1].split("\n## ", 1)[0]


def low_malformed(audits=AUDITS):
    """Each `- low` line under `## Breaker Lows` that is not the one-line form or names no closed class."""
    return [
        f"{name}: {line.strip()}"
        for name, section in _low_sections(audits)
        for line in section.splitlines()
        if re.match(r"[-*+]\s*low\b", line.strip(), re.I)
        and not ((m := LOW_LINE.match(line)) and m.group(2) in LOW_CLASSES)
    ]


def low_sightings(audits=AUDITS):
    """`{key: (path, class, [round document names])}` over `## Breaker Lows` lines.

    A document counts once per key however often it repeats the line.
    """
    found = {}
    for name, section in _low_sections(audits):
        for path, fault_class, _what, _input in LOW_LINE.findall(section):
            seen = found.setdefault(low_key(path, fault_class), (path, fault_class, []))[2]
            if name not in seen:
                seen.append(name)
    return found


def due(paths):
    """The systems paths among `paths`."""
    return [p for p in paths if p.startswith(SYSTEMS)]


def report_design(tasks):
    """Print what each task file's design lacks; 1 when any does (`--design`)."""
    bad = [f"{p}: {m}" for p in tasks for m in design_problems(pathlib.Path(p).read_text(encoding="utf-8"))]
    print("\n".join(bad) if bad else "designed")
    return 1 if bad else 0


def list_lows():
    """Print each breaker Low: key, sightings, whether it is a row yet, its documents."""
    for key, (path, fault_class, docs) in sorted(low_sightings(AUDITS).items()):
        row = "row" if len(docs) >= SIGHTINGS_FOR_A_ROW else "line"
        print(f"{key} · {len(docs)} seen ({row}) · `{path}` · {fault_class} · {', '.join(docs)}")
    return 0


def report_due(args):
    """Print the systems paths and invariant task files a diff touches; 1 when any."""
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{args.base}...{args.head}"], capture_output=True, text=True, check=True
    )
    paths = out.stdout.split()
    found = due(paths)
    for path in filter(TASK.match, paths):
        shown = subprocess.run(["git", "show", f"{args.head}:{path}"], capture_output=True, text=True)
        if shown.returncode == 0 and names_invariant(shown.stdout):
            found.append(path + " (Invariant:)")
    print("due: " + ", ".join(found) if found else "not due")
    return 1 if found else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Is a breaker due on this diff?")
    parser.add_argument("--base")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--design", nargs="+", metavar="TASK")
    parser.add_argument("--lows", action="store_true", help="list each breaker Low and its sightings")
    args = parser.parse_args(argv)
    if args.lows:
        return list_lows()
    if args.design:
        return report_design(args.design)
    if not args.base:
        parser.error("--base or --design is required")
    return report_due(args)


if __name__ == "__main__":
    sys.exit(main())
