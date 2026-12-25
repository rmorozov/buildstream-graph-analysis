"""UX-3621: what an element's build log says of its sandbox commands: answered from an action cache, or run."""

import contextlib
import itertools
import os
import re
import stat
from typing import Optional

from .runner import MARK

#: `runner.py`'s line, and BuildStream's own under remote execution. A command's own text is indented in the log.
ANSWERED = re.compile(
    r"^(?:bga-reuse: answered [0-9a-f]+ in |\[[^\]]*\] INFO\s.*: Action result found in action cache$)"
)
RAN = re.compile(r"^bga-reuse: ran .* in ")
COMMANDS = re.compile(r"^\[[^\]]*\] START\s+.*: Running commands$")
LOG_FILES = re.compile(r"\bLog Files:\s+(/.*\S)\s*$")
EXECUTION = re.compile(r"\bExecution Service:\s+\S")
HEADING_LINES = 5000


def named_log(root: Optional[str], relative: str) -> Optional[str]:
    """The regular file `relative` inside `root`, else None: a captured log's text names the path."""
    if not root:
        return None
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, relative))
    with contextlib.suppress(OSError):
        if os.path.commonpath([root, path]) == root and stat.S_ISREG(os.stat(path).st_mode):
            return path
    return None


def commands(path: str) -> list[bool]:
    """Per command block of one build log, in order: whether an action cache answered it. An answered command prints nothing,
    so its answer is the first line after its text; the wrapper's own `ran` line overrules one that a script printed."""
    found: list[bool] = []
    first = False
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if COMMANDS.match(line):
                found.append(False)
                first = True
            elif found and line.strip() and not line.startswith("    "):
                if first and ANSWERED.match(line):
                    found[-1] = True
                elif RAN.match(line):
                    found[-1] = False
                first = False
    return found


def heading(plane1_log: Optional[str]) -> tuple[Optional[str], bool]:
    """`(where BuildStream says it writes its element logs, whether it builds remotely)`, from the heading of its own log."""
    root, remote = None, False
    if plane1_log:
        with contextlib.suppress(OSError), open(plane1_log, encoding="utf-8", errors="replace") as handle:
            for line in itertools.islice(handle, HEADING_LINES):
                if found := LOG_FILES.search(line):
                    root = found.group(1)
                remote = remote or EXECUTION.search(line) is not None
    return root, remote


def asked(env=None) -> bool:
    """Whether this process runs under `bga reuse`: its wrapper is on PATH."""
    path = (os.environ if env is None else env).get("PATH", "")
    return any(os.path.exists(os.path.join(folder, MARK)) for folder in path.split(os.pathsep) if folder)


def reused(builds: list, root: Optional[str], sought: bool) -> dict:
    """`builds` is `(element, log named by its BUILD START line)`: each element with an answer, and how many logs were read.
    `sought`: an action cache was asked, so an unread log may hide an answer."""
    elements: dict = {}
    read = unread = 0
    for element, relative in builds:
        path, found = named_log(root, relative), None
        if path:
            with contextlib.suppress(OSError):
                found = commands(path)
        if found is None:
            unread += 1
            continue
        read += 1
        elements.setdefault(element, []).extend(found)
    return {
        "elements": {
            uid: {
                "answered": sum(took),
                "ran": len(took) - sum(took),
                "answered_at": [n for n, t in enumerate(took) if t],
            }
            for uid, took in sorted(elements.items())
            if any(took)
        },
        "asked": sought or any(any(took) for took in elements.values()),
        "logs_read": read,
        "logs_unread": unread,
    }
