#!/usr/bin/env python3
"""`UX-554`: name the failing tests when the log tail cannot.

`UX-491` made the drift gate's verdict reach a reader who only sees the
end of a CI log. That worked on the path where the gate runs — which is
the path where the suite *passed*. On a failure the later steps are
skipped, the junit is discarded with the runner, and the assertion has
long scrolled out of the log window an API will return.

So this prints, last, what a truncated log still needs: how many failed
and which, most legible first. It reads the junit rather than pytest's
stdout because that is the artifact that survives.

`UX-589`: with a second line saying whose junit it read - its own
totals and its age - because a reader who doubts the names has no
other way to match them against the suite's summary line above.

`UX-3750`: and the rows whose `**Guard:**` or `**Flake:**` line names
each red file, open or closed, there and on the job's summary page.
`UX-4181`: and the main runs that found it unstable before.
"""

import contextlib
import json
import os
import pathlib
import re
import sys
import time

import defusedxml.ElementTree as ET

REPO = pathlib.Path(__file__).resolve().parents[1]
SCENARIOS = REPO / "docs" / "backlog" / "scenarios"
LEDGER = REPO / "tests" / "red_ledger.json"

_TEST_FILE = re.compile(r"\btest_\w+")
_NAMES = re.compile(r"^\*\*(?:Guard|Flake):\*\*(.*)$", re.M)
_ID = re.compile(r"^UX-0*(\d+)-")


def failures(path):
    """`(classname::name, kind, first line of the message)` per failure."""
    root = ET.parse(path).getroot()
    cases = root.iter("testcase")
    out = []
    for case in cases:
        for kind in ("failure", "error"):
            node = case.find(kind)
            if node is None:
                continue
            message = (node.get("message") or "").strip().splitlines()
            where = "::".join(x for x in (case.get("classname"), case.get("name")) if x)
            out.append((where, kind, message[0] if message else ""))
    return out


def totals(path):
    """`tests/failures/errors` as the junit records them, and its age."""
    root = ET.parse(path).getroot()
    counted = dict.fromkeys(("tests", "failures", "errors"), 0)
    for suite in root.iter("testsuite"):
        for key in counted:
            counted[key] += int(suite.get(key) or 0)
    return counted, time.time() - os.path.getmtime(path)


def _age(seconds):
    if seconds < 120:
        return f"{seconds:.0f}s"
    if seconds < 7200:
        return f"{seconds / 60:.0f}m"
    return f"{seconds / 3600:.1f}h"


def provenance(path):
    """The line that says whose junit this is (`UX-589`)."""
    counted, old = totals(path)
    return (
        f"  read from {path}: {counted['tests']} test(s) recorded, "
        f"{counted['failures']} failure(s), {counted['errors']} "
        f"error(s), written {_age(old)} before this read - match that "
        f"against the suite's own summary line above"
    )


def red_files(found):
    """The test files `failures` names, each once: `tests.unit.test_x.TestY::test_z` is `test_x.py`."""
    named = (_TEST_FILE.search(where.split("::")[0]) for where, _kind, _message in found)
    return sorted({match.group() + ".py" for match in named if match})


def rows_naming(files, scenarios=SCENARIOS):
    """`{file: (open ids, closed ids)}` from the header of every task file, the newest id first."""
    rows = {name: ([], []) for name in files}
    tasks = [(int(m.group(1)), path) for path in scenarios.glob("UX-*.md") if (m := _ID.match(path.name))]
    for number, path in sorted(tasks, reverse=True):
        header = path.read_text(encoding="utf-8").split("\n## ", 1)[0]
        said = set(re.findall(r"\btest_\w+\.py\b", " ".join(_NAMES.findall(header))))
        for name in said & rows.keys():
            rows[name]["**Status:** 🟢" in header].append(f"UX-{number}")
    return rows


def unstable_runs(ledger=LEDGER):
    """`{file: the runs of main it was red in while its code was green}` of the ledger `dev_records.py fetch` left, if any."""
    found = {}
    with contextlib.suppress(OSError, ValueError):
        for entry in json.loads(ledger.read_text(encoding="utf-8")):
            if "unstable" in entry:
                found.setdefault(pathlib.PurePath(entry["file"]).name, []).append(str(entry["run"]))
    return found


def said_of(rows, unstable=()):
    """One line a red file: the rows it guards, or that no row names it, and where it was `unstable` before."""
    for name, (still_open, closed) in rows.items():
        parts = [word + ", ".join(ids) for word, ids in (("open: ", still_open), ("closed: ", closed)) if ids]
        parts = parts or ["no row names it"]
        if name in unstable:
            parts.append("unstable before, in run " + ", ".join(dict(unstable)[name]))
        yield f"{name} - " + "; ".join(parts)


def main(argv):
    if len(argv) != 2:
        print("usage: dev_junit_tail.py <junit.xml>", file=sys.stderr)
        return 2
    try:
        found = failures(argv[1])
    except (OSError, ET.ParseError) as exc:
        # Never mask the real failure with one of its own.
        print(f"the junit could not be read ({exc}); the suite's own output above is all there is", file=sys.stderr)
        return 0
    if not found:
        print(
            "the junit records no failure - the suite failed elsewhere "
            "(collection, a plugin, or the make target itself)"
        )
    else:
        print(f"{len(found)} test(s) failed, named here because the log tail above may be truncated (UX-554):")
        for where, kind, message in found:
            print(f"  {kind.upper():7s} {where}")
            if message:
                print(f"          {message[:160]}")
        lines = list(said_of(rows_naming(red_files(found)), unstable_runs()))
        print("the rows that name each red file as their guard or their flake (UX-3750):")
        print("".join(f"  {line}\n" for line in lines), end="")
        if page := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(page, "a", encoding="utf-8") as handle:
                handle.write("### Red test files, and the rows that name them\n\n" + "".join(f"- {x}\n" for x in lines))
    print(provenance(argv[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
