"""UX-3273, UX-3274: what a build took from a shared cache server, and a live word when the build only waits for it.

`Watch` runs beside a build whose BuildStream configuration names a server; with none it reads nothing, starts nothing
and writes nothing. It writes one JSON file, which `recc_cost` carries to the report:

- the results casd holds after the build and did not before, by name; less recc's own, they came from the server;
- the bytes this host moved outside loopback, everybody's, not recc's;
- the longest time the build used no CPU while every recc in flight sat with no compiler under it. recc looks up, fetches
  and uploads with no child, so past `STALL_S` the build is told once which server it waits for.

A recc without `RECC_CACHE_ONLY` may have sent its compile to a farm, where no child is the ordinary case: not judged.
"""

import contextlib
import json
import os
import re
import sys
import threading
import time
from typing import NamedTuple, Optional

from bga import needs
from bga.plural import plural

from .bst_run_wrapped import is_bst_command
from .bst_show_beside import _option_values, _yaml_file
from .cache_servers import _configured, _shown
from .native_trace.recc_worth import SERVER_FILE
from .process_tree import quiet_start
from .sandbox_daemons import CASD

STALL_S = 5.0
IDLE = 0.25  # of a core, over a look: what bst, casd and the waiting reccs themselves use
TICK_S, SHARE = 1.0, 50  # a look that costs more than a fiftieth of a second spaces the next one out
JOIN_S = 5.0
PLACES = {"XDG_CONFIG_HOME": "/.config", "XDG_CACHE_HOME": "/.cache"}  # and where in HOME each is when unset
WAITERS = ("bst", "recc", CASD)


def cache_dir(config: str, environ) -> str:
    """BuildStream's `cachedir`, the configuration's or the default, `XDG_*` as BuildStream sets it first (_context.py 326, 827)."""
    known = {"XDG_CACHE_HOME": os.path.expanduser("~/.cache"), "XDG_CONFIG_HOME": os.path.expanduser("~/.config")}
    known |= {"XDG_DATA_HOME": os.path.expanduser("~/.local/share")}
    known |= {name: value for name, value in environ.items() if value or name not in known}
    try:
        named = _yaml_file(config).get("cachedir")
    except Exception:  # bst is the one to name a configuration it cannot read
        named = None
    named = os.path.expanduser(named) if isinstance(named, str) else "$XDG_CACHE_HOME/buildstream"
    return os.path.realpath(re.sub(r"\$(?:\{([^}]*)\}|(\w+))", lambda at: known.get(at[1] or at[2], at[0]), named))


def results(cache: str) -> Optional[set]:
    """The names of the action results casd holds; none before its first, `None` when a directory is not read."""
    root, names, failed = os.path.join(cache, "actioncache", "objects"), set(), []
    for _dir, _subdirs, files in os.walk(root, onerror=failed.append):
        names.update(files)
    return None if any(not isinstance(error, FileNotFoundError) for error in failed) else names


class Proc(NamedTuple):
    comm: str
    ppid: int
    start: int = 0
    ticks: int = 0  # its CPU and that of the children it reaped
    state: str = "S"


def processes() -> dict:
    """`{pid: Proc}` of the live ones; a process that left while it was read is not in it."""
    found = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat", "rb") as handle:
                head, _, tail = handle.read().rpartition(b")")
            word = tail.split()
            if word[0] not in (b"Z", b"X"):
                comm = head.partition(b"(")[2].decode("utf-8", "replace")
                ticks = sum(map(int, word[11:15]))
                found[int(pid)] = Proc(comm, int(word[1]), int(word[19]), ticks, word[0].decode())
        except (OSError, IndexError, ValueError):
            continue
    return found


def interfaces(skip) -> dict:
    """`{name: (bytes in, bytes out)}` of the host's, less those `skip` begins."""
    with open("/proc/net/dev", encoding="utf-8") as handle:
        rows = [line.partition(":") for line in handle]
    read = {name.strip(): rest.split() for name, _, rest in rows if rest and not name.strip().startswith(skip)}
    return {name: (int(fields[0]), int(fields[8])) for name, fields in read.items()}


def _under(root: int, pid: int, procs: dict) -> bool:
    seen = set()
    while pid in procs and pid not in seen:
        if pid == root:
            return True
        seen.add(pid)
        pid = procs[pid].ppid
    return False


def _words(pid: int, name: str) -> list:
    try:
        with open(f"/proc/{pid}/{name}", "rb") as handle:
            return handle.read().decode("utf-8", "replace").split("\0")
    except OSError:
        return []


def _cache_only(pid: int) -> Optional[bool]:
    """`None` where nothing is read: a process in its exec has its new name before its environment (UX-4260)."""
    words = _words(pid, "environ")
    return any(word.startswith("RECC_CACHE_ONLY=") and len(word) > 16 for word in words) if any(words) else None


def _places(env) -> list:
    return [env.get(name) or env.get("HOME", "") + below for name, below in PLACES.items()]


def _another_config(pid: int, config: str, env: dict) -> bool:
    """A bst that a wrapper gave another configuration or cache than bga read: by `-c`, or by what finds them in `env`."""
    theirs = dict(word.partition("=")[::2] for word in _words(pid, "environ"))
    if any(theirs) and _places(theirs) != _places(env):
        return True
    words = _words(pid, "cmdline")
    at = next((i for i, word in enumerate(words) if os.path.basename(word) == "bst"), len(words))
    split = [
        part for word in words[at:] for part in ((word[:2], word[2:]) if word[:2] == "-c" and word[2:] else (word,))
    ]
    named = _option_values(split, "-c", "--config")
    return bool(named) and os.path.realpath(os.path.join(f"/proc/{pid}/cwd", named[-1])) != os.path.realpath(config)


class Looks:
    """One look a tick over a process table: a build that only waits, and a casd of another build on this cache."""

    def __init__(self, root: int, cache: str, config: str, env: dict, warn):
        self.root, self.cache, self.config, self.env, self.warn = root, cache, config, env, warn
        self.gap = STALL_S  # looks further apart than this were frozen with the build, and what they saw is no wait
        self.waiting: dict = {}  # (recc pid, start) -> when it was first seen with no child
        self.judged: dict = {}  # the same -> whether it only looks up, or `None` until its environment is read
        self.casds: dict = {}  # (pid, start) -> whose: "ours", "other", "elsewhere" for ours on another cache, or ""
        self.reconfigured = False
        self.ticks, self.at = 0, None
        self.idle_since: Optional[float] = None
        self.stall_s, self.stalled = 0.0, 0

    @property
    def others(self) -> int:
        return sum(whose == "other" for whose in self.casds.values())

    @property
    def elsewhere(self) -> bool:
        """The build's own casd serves another cache alone, or its bst was given another configuration."""
        own = set(self.casds.values()) & {"ours", "elsewhere"}
        return self.reconfigured or own == {"elsewhere"}

    def look(self, procs: dict, now: float) -> None:
        ours = {pid: proc for pid, proc in procs.items() if pid != self.root and _under(self.root, pid, procs)}
        self._whose(procs, ours)
        if self.at is not None and now - self.at > self.gap:
            self.at = None
        self._idle(ours.values(), now)
        reccs = {pid: (pid, proc.start) for pid, proc in ours.items() if proc.comm == "recc"}
        busy = {proc.ppid for proc in procs.values()} & set(reccs) | {pid for pid in reccs if procs[pid].state in "Tt"}
        self.judged = {
            key: _cache_only(key[0]) if self.judged.get(key) is None else self.judged[key] for key in reccs.values()
        }
        self.waiting = {key: self.waiting.get(key, now) for pid, key in reccs.items() if pid not in busy}
        if not reccs or busy or self.idle_since is None or self.elsewhere or not all(self.judged.values()):
            return
        waited = now - max(self.idle_since, *self.waiting.values())  # the last to begin says since when
        if waited > self.stall_s:
            first = self.stall_s < STALL_S <= waited
            self.stall_s, self.stalled = waited, len(reccs)
            if first:
                self.warn(len(reccs), waited)

    def _idle(self, ours, now: float) -> None:
        """Since when the whole build has used less than `IDLE` of a core, with nothing that waits for a core or a disk."""
        ticks = sum(proc.ticks for proc in ours)
        starved = any(proc.state in "RD" and not proc.comm.startswith(WAITERS) for proc in ours)
        spent = (ticks - self.ticks) / os.sysconf("SC_CLK_TCK")
        if self.at is not None and not starved and spent < IDLE * (now - self.at):
            self.idle_since = self.at if self.idle_since is None else self.idle_since
        else:
            self.idle_since = None
        self.ticks, self.at = ticks, now

    def _whose(self, procs: dict, ours: dict) -> None:
        for pid, proc in procs.items():
            key = (pid, proc.start)
            if proc.comm == "bst" and pid in ours:
                self.reconfigured = self.reconfigured or _another_config(pid, self.config, self.env)
            if CASD not in proc.comm or key in self.casds:  # one of ours outlives the bst that started it
                continue
            words = _words(pid, "cmdline")
            if not any(words):  # in its exec: the next look asks again
                continue
            here = any(word and os.path.realpath(word) == self.cache for word in words[-2:])
            if pid in ours:
                self.casds[key] = "ours" if here else "elsewhere"
            else:
                self.casds[key] = "other" if here else ""


class Watch:
    def __init__(self, project_dir: str, cmd: list, env: dict, directory: str, skip: tuple):
        self.path, self.skip = os.path.join(directory, SERVER_FILE), skip
        self.config, found = _configured(project_dir, cmd if is_bst_command(cmd) else ["bst"], env)
        self.addresses = sorted({_shown(node["url"]) for _block, node in found})
        self.env = env
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def __enter__(self):
        if self.addresses:
            try:
                self.cache = cache_dir(self.config, self.env)
                self.looks = Looks(os.getpid(), self.cache, self.config, self.env, self._say)
                self.before, self.moved = results(self.cache), interfaces(self.skip)
                self._thread = threading.Thread(target=self._run, name="bga-cache-watch", daemon=True)
                quiet_start(self._thread)
            except Exception:  # what it says is beside the build, never in its way
                self._thread = None
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(JOIN_S)
            with contextlib.suppress(Exception):
                self._write()
        return False

    def _say(self, reccs: int, waited: float) -> None:
        if sys.stderr:
            print(
                f"Warning: nothing compiles: {plural(reccs, 'compile')} waited {waited:.0f} s for the cache at "
                f"{' and '.join(self.addresses)}, or for a server behind it.\n"
                f"  -> {needs.DOCS}guides/shared-recc-cache.md, \"When a server is lost\"",
                file=sys.stderr,
                flush=True,
            )  # fmt: skip

    def _run(self) -> None:
        while not self._stop.is_set():
            began, cpu = time.monotonic(), time.thread_time()
            with contextlib.suppress(Exception):  # one look lost; the next is a new one
                self.looks.look(processes(), began)
            pause = max(TICK_S, SHARE * (time.thread_time() - cpu))
            self.looks.gap = 2 * pause + 1
            self._stop.wait(pause)

    def _write(self) -> None:
        found = os.path.isdir(os.path.join(self.cache, "actioncache", "objects"))
        after, moved, looks = results(self.cache) if found else None, interfaces(self.skip), self.looks
        new = gone = None
        if self.before is not None and after is not None:
            new, gone = len(after - self.before), len(self.before - after)
        row = {
            "addresses": self.addresses,
            "new_results": new,
            "gone_results": gone,
            "other_builds": looks.others,
            "elsewhere": looks.elsewhere,
            "host_rx_bytes": _moved(self.moved, moved, 0),
            "host_tx_bytes": _moved(self.moved, moved, 1),
            "stall_ms": int(1000 * looks.stall_s) if looks.stall_s >= STALL_S else 0,
            "stalled_compiles": looks.stalled if looks.stall_s >= STALL_S else 0,
        }
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as out:
            json.dump(row, out)


def _moved(before: dict, after: dict, way: int) -> Optional[int]:
    """The bytes of every interface; `None` where one left or began again, and took its count with it."""
    if any(name not in after or after[name][way] < was[way] for name, was in before.items()):
        return None
    return sum(now[way] - before.get(name, (0, 0))[way] for name, now in after.items())
