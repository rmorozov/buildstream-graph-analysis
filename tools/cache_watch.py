"""UX-3273, UX-3274: what a build took from a shared cache server, and a live word when the build only waits for it.

`Watch` runs beside a build whose BuildStream configuration names a server; with none it reads nothing, starts nothing
and writes nothing. It writes one JSON file, which `recc_cost` carries to the report:

- the results casd holds after the build and did not before, by name; less recc's own, they came from the server;
- the bytes this host moved outside loopback, everybody's, not recc's;
- the longest time every recc in flight sat with no compiler under it. recc looks up, fetches and uploads with no child,
  so past `STALL_S` the build is told once which server it waits for.

A recc without `RECC_CACHE_ONLY` may have sent its compile to a farm, where no child is the ordinary case: not judged.
"""

import contextlib
import json
import os
import sys
import threading
import time
from typing import Optional

from bga.plural import plural

from .bst_run_wrapped import is_bst_command
from .bst_show_beside import _yaml_file
from .cache_servers import _configured, _shown
from .native_trace.recc_worth import SERVER_FILE
from .sandbox_daemons import CASD

STALL_S = 5.0
TICK_S, SHARE = 1.0, 50  # a look that costs more than a fiftieth of a second spaces the next one out
JOIN_S = 5.0


def cache_dir(config: str, environ) -> str:
    """BuildStream's `cachedir`, the configuration's or the default (_context.py 326)."""
    try:
        named = _yaml_file(config).get("cachedir")
    except Exception:  # bst is the one to name a configuration it cannot read
        named = None
    if isinstance(named, str):
        return os.path.realpath(os.path.expandvars(os.path.expanduser(named)))
    base = environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.realpath(os.path.join(base, "buildstream"))


def results(cache: str) -> Optional[set]:
    """The names of the action results casd holds; none before its first, `None` when a directory is not read."""
    root, names, failed = os.path.join(cache, "actioncache", "objects"), set(), []
    for _dir, _subdirs, files in os.walk(root, onerror=failed.append):
        names.update(files)
    return None if any(not isinstance(error, FileNotFoundError) for error in failed) else names


def processes() -> dict:
    """`{pid: (comm, ppid)}` of the live ones; a process that left while it was read is not in it."""
    found = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat", "rb") as handle:
                head, _, tail = handle.read().rpartition(b")")
            word = tail.split()
            if word[0] not in (b"Z", b"X"):
                found[int(pid)] = (head.partition(b"(")[2].decode("utf-8", "replace"), int(word[1]))
        except (OSError, IndexError, ValueError):
            continue
    return found


def _under(root: int, pid: int, procs: dict) -> bool:
    seen = set()
    while pid in procs and pid not in seen:
        if pid == root:
            return True
        seen.add(pid)
        pid = procs[pid][1]
    return False


def _words(pid: int, name: str) -> list:
    try:
        with open(f"/proc/{pid}/{name}", "rb") as handle:
            return handle.read().decode("utf-8", "replace").split("\0")
    except OSError:
        return []


def _cache_only(pid: int) -> bool:
    return any(word.startswith("RECC_CACHE_ONLY=") and len(word) > 16 for word in _words(pid, "environ"))


class Looks:
    """One look a tick over a process table: the reccs that wait, and a casd of another build on this cache."""

    def __init__(self, root: int, cache: str, warn):
        self.root, self.cache, self.warn = root, cache, warn
        self.waiting: dict = {}  # recc pid -> when it was first seen with no child
        self.judged: dict = {}  # recc pid -> whether it only looks up
        self.ours: set = set()
        self.others = 0
        self.stall_s, self.stalled = 0.0, 0

    def look(self, procs: dict, now: float) -> None:
        self._casds(procs)
        reccs = {pid for pid, (comm, _ppid) in procs.items() if comm == "recc" and _under(self.root, pid, procs)}
        busy = {ppid for _comm, ppid in procs.values()} & reccs
        self.judged = {pid: self.judged[pid] if pid in self.judged else _cache_only(pid) for pid in reccs}
        self.waiting = {pid: self.waiting.get(pid, now) for pid in reccs - busy}
        if not reccs or busy or not all(self.judged.values()):
            return
        waited = now - max(self.waiting.values())  # all of them, so the last to begin says since when
        if waited > self.stall_s:
            first = self.stall_s < STALL_S <= waited
            self.stall_s, self.stalled = waited, len(reccs)
            if first:
                self.warn(len(reccs), waited)

    def _casds(self, procs: dict) -> None:
        for pid, (comm, _ppid) in procs.items():
            if CASD not in comm or pid in self.ours:
                continue
            if _under(self.root, pid, procs):
                self.ours.add(pid)  # it outlives the bst that started it, and its parent is then another
            elif any(word and os.path.realpath(word) == self.cache for word in _words(pid, "cmdline")[-2:]):
                self.others += 1
                self.ours.add(pid)  # counted once


class Watch:
    def __init__(self, project_dir: str, cmd: list, env: dict, directory: str, net):
        self.path, self.net = os.path.join(directory, SERVER_FILE), net
        self.config, found = _configured(project_dir, cmd if is_bst_command(cmd) else ["bst"], env)
        self.addresses = sorted({_shown(node["url"]) for _block, node in found})
        self.env = env
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def __enter__(self):
        if self.addresses:
            try:
                self.cache = cache_dir(self.config, self.env)
                self.looks = Looks(os.getpid(), self.cache, self._say)
                self.before, self.moved = results(self.cache), self.net()
                self._thread = threading.Thread(target=self._run, name="bga-cache-watch", daemon=True)
                self._thread.start()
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
                "  -> docs/guides/shared-recc-cache.md, \"When a server is lost\"",
                file=sys.stderr,
                flush=True,
            )  # fmt: skip

    def _run(self) -> None:
        while not self._stop.is_set():
            began, cpu = time.monotonic(), time.thread_time()
            with contextlib.suppress(Exception):  # one look lost; the next is a new one
                self.looks.look(processes(), began)
            self._stop.wait(max(TICK_S, SHARE * (time.thread_time() - cpu)))

    def _write(self) -> None:
        after, moved, looks = results(self.cache), self.net(), self.looks
        new = gone = None
        if self.before is not None and after is not None:
            new, gone = len(after - self.before), len(self.before - after)
        row = {
            "addresses": self.addresses,
            "new_results": new,
            "gone_results": gone,
            "other_builds": looks.others,
            "host_rx_bytes": _moved(self.moved, moved, "net_rx_bytes"),
            "host_tx_bytes": _moved(self.moved, moved, "net_tx_bytes"),
            "stall_ms": int(1000 * looks.stall_s) if looks.stall_s >= STALL_S else 0,
            "stalled_compiles": looks.stalled if looks.stall_s >= STALL_S else 0,
        }
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as out:
            json.dump(row, out)


def _moved(before: dict, after: dict, key: str) -> Optional[int]:
    if key not in before or key not in after or after[key] < before[key]:
        return None  # an interface that left took its counter with it
    return after[key] - before[key]
