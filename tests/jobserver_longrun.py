"""UX-1524: the pool's file readers over a long synthetic run - the bytes each takes per tick, and the final row.

A seeded writer appends `rows` rows naming `elements` elements to the four files the pool tails - the wrapper
ledger (an acquire and its release by this live host pid), the decision log, the admission requests (a request
and its withdraw) and the trace log's END lines - one batch per scripted tick. Each tick then calls every reader
once, alone, on the real `Broker`, `AdmissionBroker` and `PoolController`'s `MemoryGate`, counting the bytes its
`open(...)` hands it; `PoolShutdown` writes the final rows. A tick's fault, seeded: `append` (a burst five times
the batch), `truncate` (one file emptied) or `half` (one file's last row cut, its rest written next tick).
`python3 tests/jobserver_longrun.py [rows] [elements] [ticks]` prints the summary; 1,000,000 1,000 1,000 is the
full run."""

import json
import os
import random
import sys
import tempfile
import types

import pytest

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import jobserver_harness
from tools.jobserver import _io, _jsonl, broker, controller, memory, shutdown
from tools.jobserver import admission as admission_mod

CEILING = 8
PROXIES = 8  # elements with a FIFO; the plan and the rows name every element
FAULTS = ("none", "none", "append", "truncate", "half")
FILES = ("ledger", "decisions", "requests", "trace")
# bytes a reader re-reads each tick to know the file is the one it read: `_HolderTail.last_line` (its whole last
# row), `_roots_last`, a `_Cursor`'s `last` (UX-1545)
IDENTITY = {
    "audit": lambda run: len(run.broker._holders.last_line),
    "sandboxes": lambda run: memory._ROW_CHECK,
    "decisions": lambda run: _io._ROW_CHECK,
    "requests": lambda run: _io._ROW_CHECK,
}
# reader -> (the file it tails, how one tick calls it)
READERS = {
    "audit": ("ledger", lambda run: run.broker.tick({})),
    "decisions": ("decisions", lambda run: run.broker._scan_decisions()),
    "requests": ("requests", lambda run: run.admission.tick()),
    "sandboxes": ("decisions", lambda run: run.gate._sandboxes()),
    "finished": ("trace", lambda run: run.gate._read_finished()),
}


class _Counted:
    """A read handle that adds every byte it returns to `counts[path]`."""

    def __init__(self, real, counts, path):
        self._real, self._counts, self._path = real, counts, path

    def _n(self, data):
        self._counts[self._path] = self._counts.get(self._path, 0) + len(data)
        return data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._real.close()

    def __iter__(self):
        return (self._n(line) for line in self._real)

    def read(self, *args):
        return self._n(self._real.read(*args))

    def readline(self, *args):
        return self._n(self._real.readline(*args))

    def readlines(self, *args):
        return [self._n(line) for line in self._real.readlines(*args)]

    def __getattr__(self, name):
        return getattr(self._real, name)


class Run:
    def __init__(self, root, rows, elements, ticks, seed):
        self.root, self.rows, self.ticks, self.rng = root, rows, ticks, random.Random(seed)
        self.elements = [f"e{i:04d}.bst" for i in range(elements)]
        self.paths = {name: os.path.join(root, f"{name}.jsonl") for name in FILES}
        for path in self.paths.values():
            open(path, "wb").close()
        self.clock = 0.0
        self.counts: dict = {}
        self.pending: dict = {}  # file -> the rest of a row cut at the end of a tick
        self.written = 0
        self.pidns = os.readlink("/proc/self/ns/pid")
        _, vault, _ = _io.open_jobserver(CEILING, root)
        self.vault = vault
        plan = {element: i % 97 for i, element in enumerate(self.elements)}
        named = dict.fromkeys(self.elements[:PROXIES], "make")
        self.broker_fds = _io.create_jobserver_proxies(os.path.join(root, "bpx"), named)
        self.admit_fds = _io.create_jobserver_proxies(os.path.join(root, "apx"), named)
        ledger = self.paths["ledger"]
        scratch = {"decisions": self.paths["decisions"]}
        self.broker = broker.Broker(vault, self.broker_fds, plan, ledger_path=ledger, scratch=scratch)
        self.admission = admission_mod.AdmissionBroker(vault, self.admit_fds, plan, self.paths["requests"], ledger)
        paths = {"broker_owns_audit": True, "trace_log": self.paths["trace"], "decisions": self.paths["decisions"]}
        self.controller = controller.PoolController(
            vault, CEILING, capacity=CEILING, ledger_path=ledger, psi_paths=paths
        )
        self.gate = self.controller.memory_gate

    def _row(self, i):
        element, t = self.elements[i % len(self.elements)], self.clock
        kind = FILES[i % 4]
        if kind == "ledger":
            key = {"tool": "cc", "pid": os.getpid(), "inv": "", "pidns": self.pidns, "element": element, "tokens": 1}
            text = "\n".join(json.dumps({"event": ev, **key, "t": t}) for ev in ("acquire", "release"))
        elif kind == "decisions":
            text = json.dumps({"element": element, "decision": "proxy", "max_jobs": 4, "pid": 100000 + i, "t": t})
        elif kind == "requests":
            row = {"element": element, "pid": 200000 + i, "t": t}
            text = json.dumps(row) + "\n" + json.dumps({"event": "withdraw", **row})
        else:
            text = f"END pid={300000 + i} element={element} maxrss_kb={4 + i % 13} cmd=cc"
        return kind, (text + "\n").encode()

    def _write(self, batch, fault, victim):
        out = {name: [self.pending.pop(name, b"")] for name in FILES}
        for i in range(self.written, self.written + batch):
            kind, data = self._row(i)
            out[kind].append(data)
        self.written += batch
        if fault == "half" and len(out[victim]) > 1:
            last = out[victim].pop()
            out[victim].append(last[: len(last) // 2])
            self.pending[victim] = last[len(last) // 2 :]
        for name, parts in out.items():
            with open(self.paths[name], "ab") as handle:
                handle.write(b"".join(parts))

    def _counting(self):
        real = open

        def counted(file, mode="r", *args, **kwargs):
            handle = real(file, mode, *args, **kwargs)
            return _Counted(handle, self.counts, str(file)) if "r" in mode and "+" not in mode else handle

        return counted

    def _tail(self, path):
        """`(size, bytes past the last newline)`: what a reader that read it all leaves for the next tick."""
        with open(path, "rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(0, size - 4096))
            data = handle.read()
        return size, len(data) - data.rfind(b"\n") - 1

    def _roots(self):
        """The gate's map as a whole read of the decision log gives it."""
        roots = {}
        with open(self.paths["decisions"], "rb") as handle:
            data = handle.read()
        for line in data[: data.rfind(b"\n") + 1].split(b"\n"):
            try:
                row = json.loads(line.decode("utf-8", "surrogateescape"))
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("pid"), int) and row.get("element"):
                roots[row["pid"]] = row["element"]
        return roots

    def go(self, check_roots=False):
        """`(table, finals)`: per tick and reader `(bytes read, bytes it may read)` - those appended since its last
        call, its torn last row and `IDENTITY`; `roots_ok` per tick with `check_roots`."""
        batch = max(1, self.rows // self.ticks)
        last = dict.fromkeys(READERS, (0, 0))
        truncated = dict.fromkeys(READERS, False)
        table = []
        clock = types.SimpleNamespace(time=lambda: self.clock, monotonic=lambda: self.clock, sleep=lambda s: None)
        patch = pytest.MonkeyPatch()
        memory.open = counting = self._counting()
        jobserver_harness.patch_actors(patch, "open", counting)
        jobserver_harness.patch_actors(patch, "time", clock)
        try:
            while self.written < self.rows:
                self.clock += 1.0
                fault = self.rng.choice(FAULTS)
                victim = self.rng.choice(FILES)
                if fault == "truncate":
                    with open(self.paths[victim], "ab") as handle:
                        handle.write(self.pending.pop(victim, b""))
                    open(self.paths[victim], "wb").close()
                    truncated.update({r: True for r, (f, _) in READERS.items() if f == victim})
                self._write(min(batch * (5 if fault == "append" else 1), self.rows - self.written), fault, victim)
                row = {"tick": int(self.clock), "fault": fault, "victim": victim}
                for reader, (name, call) in READERS.items():
                    path = self.paths[name]
                    size, tail = self._tail(path)
                    was, torn = (0, 0) if truncated[reader] else last[reader]
                    before, may = (
                        self.counts.get(path, 0),
                        size - was + torn + IDENTITY.get(reader, lambda run: 0)(self),
                    )
                    got = call(self)
                    row[reader] = (self.counts.get(path, 0) - before, may)
                    last[reader], truncated[reader] = (size, tail), False
                    if check_roots and reader == "sandboxes":
                        row["roots_ok"] = got == self._roots()
                table.append(row)
            for name, rest in self.pending.items():
                with open(self.paths[name], "ab") as handle:
                    handle.write(rest)
            self.pending = {}
            shutdown.PoolShutdown(self.controller, self.broker, self.admission).stop()
        finally:
            del memory.open
            patch.undo()
        finals = [row for row in _jsonl.iter_jsonl_rows(self.paths["ledger"]) if row.get("event") == "final"]
        return table, finals

    def close(self):
        for fd in [self.vault, *self.broker_fds.values(), *self.admit_fds.values()]:
            os.close(fd)


def run(root, rows, elements, ticks, seed=0, check_roots=False):
    longrun = Run(root, rows, elements, ticks, seed)
    try:
        table, finals = longrun.go(check_roots)
    finally:
        longrun.close()
    return table, finals


if __name__ == "__main__":
    import resource
    import time

    args = [int(a) for a in sys.argv[1:4]] + [1_000_000, 1_000, 1_000][len(sys.argv[1:4]) :]
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as root:
        table, finals = run(root, *args)
    over = {r: max(t[r][0] - t[r][1] for t in table) for r in READERS}
    print(f"rows {args[0]} elements {args[1]} ticks {len(table)}")
    print("max (read - allowed) per reader, <= 0 holds:", over)
    print("bytes read:", {r: sum(t[r][0] for t in table) for r in READERS})
    print("final:", [(f["source"], f["balanced"], f.get("unknown")) for f in finals])
    print(f"wall {time.monotonic() - start:.1f}s peak rss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB")
