"""UX-3621: what an element's build log says of its sandbox commands: answered from an action cache, or run."""

import contextlib
import os
import re
import stat
from typing import Optional

#: `runner.py`'s line, and BuildStream's own under remote execution. A command's own text is indented in the log.
ANSWERED = re.compile(
    r"^(?:bga-reuse: answered [0-9a-f]+ in |\[[^\]]*\] INFO\s.*: Action result found in action cache$)"
)
RAN = re.compile(r"^bga-reuse: ran .* in ")
COMMANDS = re.compile(r"^\[[^\]]*\] START\s+.*: Running commands$")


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


def commands(path: str) -> dict:
    """`{answered, ran}` of one build. The wrapper counts what ran; under remote execution the command blocks do."""
    answered = ran = blocks = 0
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\n")
            answered += bool(ANSWERED.match(line))
            ran += bool(RAN.match(line))
            blocks += bool(COMMANDS.match(line))
    return {"answered": answered, "ran": ran or max(blocks - answered, 0)}


def reused(builds: list, root: Optional[str]) -> dict:
    """`builds` is `(element, log named by its BUILD START line)`: each element with an answer, and how many logs were read."""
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
        total = elements.setdefault(element, {"answered": 0, "ran": 0})
        for name, count in found.items():
            total[name] += count
    return {
        "elements": {uid: found for uid, found in sorted(elements.items()) if found["answered"]},
        "logs_read": read,
        "logs_unread": unread,
    }
