"""UX-3620: `bga reuse [options] -- CMD`: CMD's BuildStream takes a sandbox command's earlier output when its inputs are identical.

It puts a `buildbox-run` first on PATH for CMD and everything CMD starts (`runner.py`, which decides per command), runs
CMD, and says at the end how many commands were answered. The exit code is CMD's. Off unless called; nothing
is stored without `--store`, but that casd keeps a copy of what a server answered.
"""

import argparse
import contextlib
import json
import math
import os
import shlex
import signal
import subprocess
import sys
import tempfile
from collections import Counter

from bga.needs import DOCS
from bga.plural import plural

from .runner import EVERY, MARK, NAME, STAYS, folder_name

RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runner.py")
#: Under a Python, the caller is a bst: `runner.py` runs on that interpreter (its argv[0]), whatever venv it is in and
#: however long its path. Any other caller is casd with a nested action: the stock runner, on PATH or beside casd.
SHIM = """#!/bin/sh
caller=$(tr '\\0' '\\n' < "/proc/$PPID/cmdline" | head -n 1)
case ${{caller##*/}} in
  *python*) exec "$caller" {runner} {config} "$@" ;;
esac
IFS=:
set -f
for folder in $PATH "${{caller%/*}}"; do
  if [ -x "$folder/{name}" ] && [ ! -e "$folder/{mark}" ]; then exec "$folder/{name}" "$@"; fi
done
echo "bga-reuse: no {name} but bga's own" >&2
exit 127
"""


class Unusable(Exception):
    """The wrapper cannot be put in place here."""


def install(folder, store, rerun, epoch, wait):
    """The wrapper in `folder`, ready to be first on PATH."""
    config = os.path.join(folder, MARK)
    with open(config, "w", encoding="utf-8") as handle:
        json.dump({"folder": folder, "store": store, "rerun": rerun, "epoch": epoch, "wait": wait}, handle)
    shim = os.path.join(folder, NAME)
    with open(shim, "w", encoding="utf-8") as handle:
        handle.write(SHIM.format(runner=shlex.quote(RUNNER), config=shlex.quote(config), name=NAME, mark=MARK))
    os.chmod(shim, 0o700)
    if not os.access(shim, os.X_OK):
        raise Unusable(f"{folder} does not let programs run (mounted noexec?); set TMPDIR to a folder that does")


def run(cmd, env):
    """CMD in our own process group, so the terminal's keys reach it; TERM and HUP to us go on to it."""
    child, early = None, []

    def forward(number, _frame):
        if number != signal.SIGINT:
            child.send_signal(number) if child is not None else early.append(number)

    wanted = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    # One that the caller ignores (nohup) stays ignored, in CMD too.
    before = {number: signal.signal(number, forward) for number in wanted if signal.getsignal(number) != signal.SIG_IGN}
    try:
        child = subprocess.Popen(cmd, env=env)
        for number in early:
            child.send_signal(number)
        return child.wait()
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def rows(folder):
    """The run's record; a line a full disk cut short is left out."""
    found = []
    with contextlib.suppress(OSError), open(os.path.join(folder, "record.jsonl"), encoding="utf-8") as handle:
        for line in handle:
            with contextlib.suppress(ValueError):
                found.append(json.loads(line))
    return found


def summary(record, store, rerun):
    """What the build took from the cache, in lines for stderr."""
    did = Counter(row["did"] for row in record)
    asked = did["answered"] + did["ran"]
    if not asked:
        return [
            "bga reuse: no sandbox command was looked up: nothing was built, nothing may be reused, or BuildStream ran it elsewhere"
        ]
    lines = [
        f"bga reuse: {did['answered']} of {plural(asked, 'sandbox command')} answered from the cache, {did['ran']} ran"
    ]
    faults = Counter(row["why"] for row in record if row["did"] == "ran" and "the cache " in row.get("why", ""))
    lines += [f"bga reuse: {plural(count, 'command')} ran because {why}" for why, count in faults.most_common()]
    if did["not-stored"]:
        lines.append(f"bga reuse: {plural(did['not-stored'], 'result')} could not be stored")
    if stays := sum(row.get("why", "").startswith(STAYS.strip()) for row in record):
        lines.append(
            f"bga reuse: --rerun could not replace {plural(stays, 'earlier result')}: later builds may still take it"
        )
    if not store and did["ran"]:
        lines.append("bga reuse: nothing was stored for the next build; --store does that")
    seen = {row["element"] for row in record}
    lines += [
        f"bga reuse: --rerun {name}: no command of it ran"
        for name in rerun
        if name != "all" and folder_name(name) not in seen
    ]
    return lines


def seconds(text):
    value = float(text)
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError("must be a number of seconds above 0")
    return value


def parser():
    ask = argparse.ArgumentParser(
        description="Run a BuildStream build that reuses a sandbox command's earlier output\nwhen its inputs are identical.",
        epilog=f"Before a shared cache or a build whose times you compare, read\n{DOCS}guides/reuse.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    ask.add_argument(
        "--store", action="store_true", help="also store what this build runs, for later builds (default: only read)."
    )
    ask.add_argument(
        "--rerun",
        action="append",
        default=[],
        metavar="ELEMENT",
        help="run this element's commands whatever is stored; `all` for every element; repeatable.",
    )
    ask.add_argument(
        "--epoch", default="1", metavar="NAME", help="a separate set of stored results; a new name starts empty."
    )
    ask.add_argument(
        "--wait",
        type=seconds,
        default=10.0,
        metavar="SECONDS",
        help="the longest a lookup may take before the command runs (default: 10).",
    )
    ask.add_argument(
        "cmd",
        nargs=argparse.REMAINDER,
        metavar="-- CMD",
        help="the build and its arguments, as in `-- bst build app.bst`.",
    )
    return ask


def main(argv=None):
    ask = parser()
    args = ask.parse_args(argv)
    cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not cmd:
        ask.error("name the build after --, such as: bga reuse -- bst build app.bst")
    if glob := next((name for name in args.rerun if set(name) & set("*?[")), None):
        ask.error(f"--rerun {glob}: a pattern is not an element; name each one, or `all`")
    with tempfile.TemporaryDirectory(prefix="bga-reuse-") as folder:
        folder = os.path.abspath(folder)
        try:
            install(
                folder, args.store, [EVERY if n == "all" else folder_name(n) for n in args.rerun], args.epoch, args.wait
            )
            code = run(cmd, {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ.get('PATH', os.defpath)}"})
        except Unusable as error:
            print(f"bga reuse: {error}", file=sys.stderr)
            return 2
        except OSError as error:
            print(f"bga reuse: {cmd[0]}: {error.strerror}", file=sys.stderr)
            return 127
        said = "".join(f"{line}\n" for line in summary(rows(folder), args.store, args.rerun))
        # The exit code is the build's, whoever reads this: past Python's buffer, which fails again at exit where the disk is
        # full, and not to stdout where the caller closed stderr (None).
        with contextlib.suppress(OSError, AttributeError):
            os.write(sys.stderr.fileno(), said.encode())
    return 128 - code if code < 0 else code


if __name__ == "__main__":
    sys.exit(main())
