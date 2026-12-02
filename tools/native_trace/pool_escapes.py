"""UX-1542: the processes that left their sandbox's jobserver pool, read off the hook's START `jsauth=`.

The injected auth is a sandbox root's own (bwrap's `--setenv` hands it to every process). A process is
under a **foreign** auth when its inode differs from the root's (both resolved), else when its word does.
The **escape** is the process that minted that foreign pool (the parent of the outermost foreign process),
or a make whose argv carries `-jN` (N > 1) beside the root's auth. Pure: the tracer feeds it parsed heads.
"""

import os
import re

#: `ld.so(8)`'s options that take a value: a program run through its loader is the word after them.
_LOADER_VALUE_OPTIONS = frozenset(
    {
        "--library-path",
        "--argv0",
        "--preload",
        "--audit",
        "--inhibit-rpath",
        "--glibc-hwcaps-prepend",
        "--glibc-hwcaps-mask",
    }
)
_LOADER = re.compile(r"^ld(-linux)?[-.\w]*\.so(\.\d+)*$")
_MAKES = frozenset({"make", "gmake"})
_JOBS = re.compile(r"^(?:-j|--jobs=)(\d+)$")


_CLOSED = re.compile(r"^-\d+,-\d+$")


def split_auth(field):
    """`word@ino` -> `(word, ino)`; `ino` is None when the hook could not resolve one.

    make 4.4 hands a plain recipe `-2,-2` (its fds closed): no pool at all, so `(None, None)`."""
    word, at, ino = field.rpartition("@")
    word, ino = (word, int(ino)) if at and ino.isdigit() else (field, None)
    return (None, None) if _CLOSED.match(word) else (word, ino)


def program_argv(cmd: str) -> list:
    """The program's own argv: an explicit loader's options dropped, its `--argv0` the program's name."""
    words = cmd.split()
    if not words or not _LOADER.match(os.path.basename(words[0])):
        return words
    at, argv0 = 1, None
    while at < len(words) and words[at].startswith("--"):
        if words[at] in _LOADER_VALUE_OPTIONS and at + 1 < len(words):
            argv0 = words[at + 1] if words[at] == "--argv0" else argv0
            at += 2
        else:
            at += 1
    rest = words[at:]
    return [argv0, *rest[1:]] if argv0 and rest else rest


def width(cmd: str):
    """The N of the last `-jN`/`--jobs=N` (or `-j N`/`--jobs N`) word when over 1, else None: `-j1` mints no pool."""
    found = None
    argv = program_argv(cmd)
    for index, word in enumerate(argv[1:], 1):
        match = _JOBS.match(word)
        if match:
            found = int(match.group(1))
        elif word in ("-j", "--jobs") and index + 1 < len(argv) and argv[index + 1].isdigit():
            found = int(argv[index + 1])
    return found if found and found > 1 else None


def is_make(cmd: str) -> bool:
    argv = program_argv(cmd)
    return bool(argv) and os.path.basename(argv[0]) in _MAKES


class Fold:
    """Process heads in log order -> `{element: [escape, ...]}`; one sandbox's pids are one namespace."""

    def __init__(self):
        self._sandboxes: dict = {}
        self._current: dict = {}
        self.authed = 0

    def start(self, sandbox, head):
        """`head` is `(element, pid, ppid, cmd, jsauth)`; `jsauth` None when the START carried none."""
        element, pid, ppid, cmd, jsauth = head
        key = (sandbox, pid)
        proc = self._current.get(key)
        word, ino = split_auth(jsauth) if jsauth else (None, None)
        self.authed += word is not None
        if proc is not None and not proc["ended"]:  # an exec: the same process, a new image
            proc.update(cmd=cmd, word=word, ino=ino)
            return
        parent = self._current.get((sandbox, ppid))
        proc = {"pid": pid, "element": element, "cmd": cmd, "word": word, "ino": ino, "parent": parent}
        proc.update(ended=False, cpu_us=None)
        self._current[key] = proc
        self._sandboxes.setdefault(sandbox, []).append(proc)

    def end(self, sandbox, pid, cpu_us):
        proc = self._current.get((sandbox, pid))
        if proc is not None and not proc["ended"]:
            proc["ended"], proc["cpu_us"] = True, cpu_us

    def escapes(self) -> dict:
        out: dict = {}
        for procs in self._sandboxes.values():
            for escape in _classify(procs):
                out.setdefault(escape.pop("element"), []).append(escape)
        for rows in out.values():
            rows.sort(key=lambda row: row["pid"])
        return out


def _classify(procs: list) -> list:
    root = next((proc for proc in procs if proc["word"] is not None), None)
    if root is None:
        return []

    def foreign(proc):
        if proc is None or proc["word"] is None:
            return False
        if proc["ino"] is not None and root["ino"] is not None:
            return proc["ino"] != root["ino"]
        return proc["word"] != root["word"]

    minted: dict = {}
    for proc in procs:
        if foreign(proc):
            top = proc
            while foreign(top["parent"]):
                top = top["parent"]
            minter = top["parent"] or top
            minted.setdefault(id(minter), (minter, []))[1].append(proc)
        elif proc["word"] is not None and is_make(proc["cmd"]) and width(proc["cmd"]):
            minted.setdefault(id(proc), (proc, []))
    rows = []
    for minter, under in minted.values():
        parent = minter["parent"]
        cpu = [proc["cpu_us"] for proc in under if proc["cpu_us"] is not None]
        rows.append(
            {
                "element": minter["element"],
                "pid": minter["pid"],
                "cmd": " ".join(program_argv(minter["cmd"])),
                "width": width(minter["cmd"]),
                "parent": {"pid": parent["pid"], "cmd": " ".join(program_argv(parent["cmd"]))} if parent else None,
                "pool_auth": root["word"],
                "foreign_auths": sorted({proc["word"] for proc in under}),
                "descendants": len(under),
                "descendant_cpu_us": sum(cpu) if len(cpu) == len(under) else None,
                "descendant_cpu_measured": len(cpu),
            }
        )
    return rows
