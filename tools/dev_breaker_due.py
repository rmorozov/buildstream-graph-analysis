"""UX-1491: is a `breaker` due on this diff? Systems code is.

    python3 tools/dev_breaker_due.py --base origin/main [--head HEAD]

Exit 1 and the paths when the diff touches the jobserver, the wrappers,
the hook or the tracer; 0 and "not due" otherwise. Rounds 179-180's 23
review findings all sat in those paths.
"""

import argparse
import subprocess
import sys

SYSTEMS = ("tools/jobserver/", "tools/native_trace/", "tools/bst_native_build_tracer.py")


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
    found = due(out.stdout.split())
    print("due: " + ", ".join(found) if found else "not due")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
