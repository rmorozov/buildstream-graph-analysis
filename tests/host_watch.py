"""UX-2550: run a program under strace and say what it did to a host that is not its own.

`watch(argv, host)` returns `(CompletedProcess, faults)`. A fault is a sentence naming the path and the process:

* a write, delete or rename, tried or done, outside `host.own` and the temp dir (`touched`);
* a file run, or mapped executable, from the temp dir - a noexec mount refuses both (`ran`);
* a path the program made in the temp dir and left there (`left`);
* a path outside the system, the interpreter and `host` that it looked at and `host.declared` does not name (`asked`).

`/dev/shm` counts as the temp dir. The syscall is read, not the result, so `rm -rf X || true` on a missing X is still a fault.
"""

import dataclasses
import functools
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]

#: Directories any Linux host has; looking there asks nothing of the caller.
SYSTEM = ("/usr", "/lib", "/lib32", "/lib64", "/libx32", "/bin", "/sbin", "/etc", "/proc", "/sys", "/dev", "/selinux")
#: Written by programs with nothing kept: devices, and a process's own /proc entries.
SINKS = re.compile(r"/dev/(null|zero|full|tty|ptmx|pts/\d+|fd/\d+|std(in|out|err))|/proc/(self|thread-self|\d+)/.+")

#: Looked for from the cwd up to `/`: a project's root, and a checkout beside an installed `bga` (`cli.py`).
WALKED = re.compile(r"(/[^/]+)*/(project\.conf|bga/__init__\.py)")

_WRITES = {
    **dict.fromkeys(("mkdir", "mkdirat", "mknod", "mknodat", "truncate", "chmod", "fchmodat", "fchmodat2"), (0,)),
    **dict.fromkeys(("chown", "lchown", "fchownat", "utime", "utimes", "utimensat", "futimesat"), (0,)),
    **dict.fromkeys(("setxattr", "lsetxattr", "removexattr", "lremovexattr", "creat"), (0,)),
    **dict.fromkeys(("unlink", "unlinkat", "rmdir"), (0,)),
    **dict.fromkeys(("rename", "renameat", "renameat2"), (0, 1)),
    **dict.fromkeys(("symlink", "symlinkat", "link", "linkat"), (1,)),
}
#: Calls whose last component is followed when it is a symlink.
_FOLLOWS = frozenset(
    {"open", "openat", "openat2", "creat", "truncate", "chmod", "fchmodat", "chown", "fchownat", "utimensat"}
)
#: Calls on an open descriptor that change its file, however it was opened.
_ON_FD = re.compile(r"\d+<(/(?:[^>\\]|\\.)*)>")
_FD_WRITES = frozenset({"fchmod", "fchown", "fsetxattr", "fremovexattr"})
#: A look at a link itself, not at what it names.
_NOFOLLOW = re.compile(r"\b(AT_SYMLINK_NOFOLLOW|O_NOFOLLOW)\b")
_LINK_LOOKS = frozenset({"lstat", "readlink", "readlinkat", "lgetxattr", "llistxattr"})
_CHILD = re.compile(r"/\* (\d+) in strace's PID NS \*/")
_OPENS = frozenset({"open", "openat", "openat2", "creat"})
_FORKS = frozenset({"clone", "clone3", "fork", "vfork"})
_CALL = re.compile(r"^(\d+) +(\w+)\((.*)$", re.S)
_RESUMED = re.compile(r"^(\d+) +<\.\.\. (\w+) resumed>(.*)$", re.S)
_RESULT = re.compile(r"\)\s+= (-?\d+|0x[0-9a-f]+|\?)(?:<((?:[^>\\]|\\.)*)>)?(?: (E[A-Z0-9]+))?")
_STRING = r'"((?:[^"\\]|\\.)*)"'
#: A path argument with the directory it is relative to, when the call carries one.
_PATH = re.compile(r"(?:(AT_FDCWD|-?\d+)(?:<((?:[^>\\]|\\.)*)>)?, )?(?:" + _STRING + r"|(NULL)(?=[,)]))")


@dataclasses.dataclass
class Host:
    """The caller's machine: their `home` and temp dir, what the program may write, what it says it asks for."""

    home: pathlib.Path
    own: tuple  # the program's own directories
    path: tuple = ()  # directories of the caller's PATH that are not the system's
    declared: tuple = ()  # host paths it may look at
    writes: tuple = ()  # paths outside `own` it may write, each with a reason in the caller's table
    runs: str = ""  # a pattern of what it may run from the temp dir
    tmp: str = dataclasses.field(default_factory=tempfile.gettempdir)


@dataclasses.dataclass(frozen=True)
class Event:
    kind: str  # "write", "look" or "exec"
    call: str
    path: str
    by: str  # the program that made the call
    error: str
    real: str = ""  # `path` through every symlink, one the program made and removed among them


def _text(raw):
    return (
        raw.encode("latin-1", "backslashreplace")
        .decode("unicode_escape")
        .encode("latin-1", "replace")
        .decode("utf-8", "replace")
    )


def _joined(lines):
    """Each call on one line, at the place it began; `clone` keeps its child's pid from the resumed half."""
    out, waiting = [], {}
    for line in lines:
        resumed = _RESUMED.match(line)
        if resumed:
            at = waiting.pop((resumed[1], resumed[2]), None)
            if at is not None:
                out[at] += resumed[3]
            continue
        if line.endswith("<unfinished ...>"):
            line = line[: -len("<unfinished ...>")]
            call = _CALL.match(line)
            if call:
                waiting[call[1], call[2]] = len(out)
        out.append(line)
    return out


def _kind(call, args, error):
    if call in _WRITES:
        return None if call.startswith("mkdir") and error == "EEXIST" else "write"  # `mkdir -p` on what is there
    if call in _OPENS:
        flags = args.rsplit('"', 1)[-1]
        return "write" if re.search(r"O_(WRONLY|RDWR|CREAT|TRUNC|TMPFILE)", flags) else "look"
    if call in ("execve", "execveat"):
        return "look" if error == "ENOENT" else "exec"  # a PATH search tries each directory
    return "look"


def _resolved(path, links, last=True):
    """`path` as the kernel walks it, `..` after a symlink included; `links` holds those the program made."""
    parts, at, hops = path.split("/")[::-1], "/", 0
    while parts:
        part = parts.pop()
        if part in ("", "."):
            continue
        if part == "..":
            at = os.path.dirname(at)
            continue
        step = os.path.join(at, part)
        target = None
        if (last or parts) and hops < 40 and not _under(step, ("/proc", "/dev")):
            target = links.get(step) or (os.readlink(step) if os.path.islink(step) else None)
        if target is None:
            at = step
            continue
        hops += 1
        at = "/" if target.startswith("/") else at
        parts.extend(target.split("/")[::-1])
    return at


def read(text, start):
    """The events of one `strace -f -y -o` file begun in `start`, every path absolute; none from inside a bwrap."""
    cwd, exe, boxed, events, links = {}, {}, set(), [], {}
    for line in _joined(text.splitlines()):
        m = _CALL.match(line)
        if not m:
            continue
        pid, call, args = m.groups()
        here = cwd.setdefault(pid, [str(start)])
        done = (list(_RESULT.finditer(args)) or [None])[-1]  # the last one: a path may hold ") = 0"
        value, real, error = (done[1], done[2], done[3] or "") if done else ("?", None, "")
        if call in _FORKS:  # the child's first line is after this one, `_joined` saw to it
            inner = _CHILD.search(args, done.end()) if done else None  # its own number in a pid namespace is another's
            value = inner[1] if inner else value
            if value.isdigit() and value != "0":
                exe[value] = exe.get(pid, "?")
                shares = "CLONE_FS" in args[: done.start()]  # a thread's chdir is its parent's
                cwd[value] = here if shares else list(here)
                (boxed.add if pid in boxed else boxed.discard)(value)
            continue
        if pid in boxed:
            continue
        if call == "fchdir":
            fd = re.match(r"\d+<((?:[^>\\]|\\.)*)>", args)
            if fd and value == "0":
                here[0] = _text(fd[1])
            continue
        if call in _FD_WRITES:
            fd = _ON_FD.match(args)
            if fd:
                path = _text(fd[1])
                events.append(Event("write", call, path, exe.get(pid, "?"), error, path))
            continue
        if call == "bind":
            sock = re.search(r"sun_path=" + _STRING, args)
            if sock:
                path = os.path.join(here[0], _text(sock[1]))
                events.append(
                    Event("write", call, os.path.normpath(path), exe.get(pid, "?"), error, _resolved(path, links))
                )
            continue
        if call == "mmap":
            mapped = re.search(r"PROT_EXEC.*?, \d+<((?:[^>\\]|\\.)*)>", args)
            if mapped and mapped[1].startswith("/"):
                events.append(Event("exec", call, os.path.normpath(_text(mapped[1])), exe.get(pid, "?"), error))
            continue
        kind, found = _kind(call, args, error), list(_PATH.finditer(args))
        if kind is None or not found:
            continue
        for index in _WRITES.get(call, (0,)):
            if index >= len(found):
                continue
            fd, base, path, _null = found[index].groups()
            base = _text(base) if base else None
            if fd == "AT_FDCWD" and base:
                here[0] = base
            path = _text(path) if path else base
            if path is None or path == base and not base.startswith("/"):
                continue  # a call on an open fd: its open was read, and a pipe has none
            path = os.path.join(base or here[0], path)
            itself = call in _LINK_LOOKS or _NOFOLLOW.search(args)
            at = _resolved(path, links, last=call in _FOLLOWS if kind == "write" else not itself)
            if call in _OPENS and real and real.startswith("/") and " (deleted)" not in real:
                path = at = os.path.normpath(_text(real))  # what a symlink led to
            path = os.path.normpath("/" + path.lstrip("/"))  # normpath keeps a leading `//`
            events.append(Event(kind, call, path, exe.get(pid, "?"), error, at))
        if value == "0" and events:
            if call in ("symlink", "symlinkat"):
                links[events[-1].real] = _text(found[0][3])
            elif call.startswith(("mkdir", "unlink")):
                links.pop(events[-1].real, None)
            elif call.startswith("rename"):
                old, new = events[-2].real, events[-1].real
                moved = {new + at[len(old) :]: links.pop(at) for at in list(links) if _under(at, (old,))}
                links = {at: to for at, to in links.items() if not _under(at, (new,))} | moved
        if call == "chdir" and value == "0" and events:
            here[0] = events[-1].real
        if call in ("execve", "execveat") and value == "0":
            exe[pid] = os.path.basename(events[-1].path)
            if exe[pid] == "bwrap" and _under(events[-1].path, SYSTEM):  # from here on the paths are the sandbox's
                boxed.add(pid)
    return events


def _under(path, roots):
    return any(path == root or path.startswith(root.rstrip("/") + "/") for root in map(str, roots))


def _above(path, roots):
    return any(_under(str(root), [path]) for root in roots)


@functools.cache
def _bare():
    """What this interpreter looks at to start and read `openssl.cnf`, wherever installed: no program asks it."""
    with tempfile.TemporaryDirectory(prefix="bga-watch-") as scratch:
        return frozenset(ev.path for ev in _traced([sys.executable, "-I", "-c", "import hashlib"], scratch)[1])


def faults(events, host):
    """One sentence per path and process that broke a rule, in the order they happened."""
    own = [os.path.realpath(p) for p in host.own]
    python = {sys.prefix, sys.base_prefix, os.path.dirname(sys.executable), *(p for p in sys.path if p), str(REPO)}
    python |= {os.path.realpath(p) for p in python}
    temp = [host.tmp, "/dev/shm"]
    known = [*own, *map(str, host.path), str(host.home), host.tmp, *SYSTEM, *python]
    machine = [*known, *host.declared]
    out, made = {}, {}
    for ev in events:
        at = ev.real or ev.path if ev.kind == "write" else ev.path
        if _under(ev.path, [*own, *temp]) or (ev.kind == "exec" and _under(ev.real or ev.path, temp)):
            at = ev.real or ev.path  # through a link of its own it is still there; a system path's links are the host's
        if _under(at, own) or SINKS.fullmatch(at):
            continue
        if ev.kind != "write" and _under(at, host.path):
            continue
        who = f"{at} ({ev.call} by {ev.by}{', ' + ev.error if ev.error else ''})"
        if ev.kind == "write":
            if _under(at, temp) and at not in temp and not _under(at, [host.home]):
                made.setdefault(at, who)
            elif not _under(at, host.writes):
                out.setdefault(("touched", at), f"touched {who}")
        elif ev.kind == "exec" and _under(at, temp) and not _under(at, [host.home]):
            if not re.fullmatch(host.runs, at):
                out.setdefault(("ran", at), f"ran from the temp dir {who}")
        elif not (WALKED.fullmatch(at) or _under(at, machine) or _above(at, machine) or at in _bare()):
            out.setdefault(("asked", at), f"asked for {who}")
    out.update({("left", at): f"left in the temp dir {who}" for at, who in made.items() if os.path.lexists(at)})
    return list(out.values())


def _traced(argv, cwd, env=None, timeout=300):
    """`argv` run under strace: its result and its events."""
    with tempfile.TemporaryDirectory(prefix="bga-watch-") as scratch:
        log = os.path.join(scratch, "strace")
        trace = "trace=%file,fork,vfork,clone,clone3,fchdir,mmap,fchmod,fchown,fsetxattr,fremovexattr,bind"
        pids = "--decode-pids=pidns"  # a child of a sandbox's own pid namespace, by the number its lines carry
        done = subprocess.run(
            ["strace", "-f", "-y", pids, "--seccomp-bpf", "-qq", "-e", "signal=none", "-e", trace, "-o", log, *argv],
            env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=timeout,
        )  # fmt: skip
        with open(log, encoding="latin-1") as handle:
            return done, read(handle.read(), cwd)


def watch(argv, host, *, env, cwd, timeout=300):
    """`argv` run under strace: `(CompletedProcess, faults, events)`."""
    done, events = _traced(argv, cwd, env, timeout)
    return done, faults(events, host), events


def copy_tracked(root, clone, *paths):
    """The files git tracks under `paths`, as they stand in the working tree; the unit tests stay behind."""
    listed = subprocess.run(["git", "ls-files", "-z", *paths], cwd=root, capture_output=True, text=True, check=True)
    for name in listed.stdout.split("\0"):
        if name and not name.startswith("tests/unit/"):
            (clone / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / name, clone / name, follow_symlinks=False)
