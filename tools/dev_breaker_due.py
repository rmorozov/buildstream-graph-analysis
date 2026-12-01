"""UX-1491: is a `breaker` due on this diff? Systems code is.

    python3 tools/dev_breaker_due.py --base origin/main [--head HEAD]

Exit 1 and the paths when the diff touches the jobserver, the wrappers,
the hook or the tracer, or a task file whose Decision names an
`Invariant:` (UX-1492); 0 and "not due" otherwise. Rounds 179-180's 23
review findings all sat in those paths.
"""

import argparse
import re
import subprocess
import sys

SYSTEMS = ("tools/jobserver/", "tools/native_trace/", "tools/bst_native_build_tracer.py")
TASK = re.compile(r"^docs/backlog/scenarios/UX-\d+-[^/]+\.md$")
INVARIANT = re.compile(r"^Invariant:\s*(?!none\b)\S", re.M | re.I)


def names_invariant(text):
    """True when a task file's Decision names an invariant other than none."""
    decision = text.split("## Decision", 1)[1] if "## Decision" in text else ""
    return bool(INVARIANT.search(decision.split("\n## ", 1)[0]))


def due(paths):
    """The systems paths among `paths`."""
    return [p for p in paths if p.startswith(SYSTEMS)]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Is a breaker due on this diff?")
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args(argv)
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


if __name__ == "__main__":
    sys.exit(main())
