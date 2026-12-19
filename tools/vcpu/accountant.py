"""The vCPU meter: N virtual cores shared by processor sharing among payload charges (UX-2270).

    python3 -m tools.vcpu.accountant --manifest-out DIR --cores N --topology T.json [--seed S
        --jitter SIGMA --tenant JSON --ram-kb K --t-cap C --real-cpus C]

Rate of every payload thread: min(1, N / (R + B + T)); R threads with work left, B the tenant's cores,
T = min(runnable - 1, t_cap) averaged over 100 ms. Busy cores = min(N, R + B + T).
Cost of a charge: (kind, element, key) in the topology, else the probe class (key under /tmp/cc* or a
CMakeFiles/ component), else the kind's default; each miss is counted per kind. `err nokind` only for a
kind outside KINDS. A width-w charge splits its declared seconds over w threads.
Topology file: {"defaults": {kind: s}, "probe_s": 0, "steps": {"<element>.bst": {kind: {key: s}}}} (UX-2274).
Control socket: listen <dir> <nonce> | mark <label> | drop <id> | stop | selftest <K>; <dir> and <label> are
percent-escaped, as an element and a key are; its dir is made under --control-dir (default /tmp). One meter holds
`meter.lock` in its directory for its life. A charge row carries the peer's NSpid vector (host first), its start
ticks and its invocation; every row carries the lifetime's `life`, which the manifest names.
SIGTERM, SIGINT and SIGHUP stop it (INT and HUP unless inherited ignored): the closing row, the socket directory removed.
Charge line: charge <kind> <element> <key> <width> <t0_ns> -> done <virtual_ns> <cpu_ns> | err <reason>.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import errno
import fcntl
import hashlib
import json
import math
import os
import pathlib
import secrets
import selectors
import signal
import socket
import stat
import struct
import sys
import tempfile
import time
import traceback
from urllib.parse import unquote, unquote_to_bytes

HZ = 100
KINDS = ("cc1", "cpp", "as", "link", "lto1", "backend", "lld", "lld-serial", "burn")
MAX_REQ = 16384  # an escaped element and key: three bytes a byte, to 4096 each
TICK, STAT_EVERY, ROW_EVERY, PSI_EVERY, T_WINDOW = 0.010, 0.025, 0.100, 2.0, 10
EPS = 1e-12
PROBE_PREFIX = os.sep + "tmp" + os.sep + "cc"  # a compiler's own temporaries
CONTROL_MAX = 100
GAUSS_MAX = math.sqrt(-2 * math.log(1 / (2**64 + 1)))  # the largest |gauss| `jitter` draws
JITTER_MAX = float(int(math.log(sys.float_info.max) / GAUSS_MAX))  # past it exp() overflows on some key


def check_topology(topology) -> None:
    """ValueError naming the element and key of the first seconds that is not a finite number >= 0."""

    def seconds(where, value):
        try:  # a 400-digit integer is no float: isfinite overflows
            good = (
                isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
            )
        except OverflowError:
            good = False
        if not good:
            raise ValueError(f"topology {where}: seconds {value!r:.60} is not a finite number >= 0")

    def table(where, value):
        if not isinstance(value, dict):
            raise ValueError(f"topology {where} is not an object")
        return value

    table("file", topology)
    seconds("probe_s", topology.get("probe_s", 0))
    for kind, value in table("defaults", topology.get("defaults", {})).items():
        seconds(f"defaults {kind}", value)
    for element, kinds in table("steps", topology.get("steps", {})).items():
        for kind, keys in table(f"steps {element}", kinds).items():
            for key, value in table(f"steps {element} {kind}", keys).items():
                seconds(f"element {element} {kind} key {key}", value)


def check_options(cores, topology, sigma, real_cpus, t_cap) -> tuple:
    """ValueError naming the option that cannot be run; `(real_cpus, t_cap)` once they can."""
    check_topology(topology)
    if not isinstance(cores, int) or cores < 1:
        raise ValueError(f"cores {cores!r} is not a positive integer")
    if not isinstance(sigma, (int, float)) or not math.isfinite(sigma) or not 0 <= sigma <= JITTER_MAX:
        raise ValueError(f"jitter {sigma!r} is not a number in 0..{JITTER_MAX:g}")
    usable = len(os.sched_getaffinity(0))
    if real_cpus is not None and not 1 <= real_cpus <= usable:
        raise ValueError(f"real_cpus {real_cpus} is outside 1..{usable}, the CPUs this process may use")
    rc = real_cpus or usable
    # a held t_cap may exceed rc (P5-2, P6-5), never the host's online CPUs, which the full run's rc was within
    online = max(os.cpu_count() or usable, usable)
    if t_cap is not None and not 0 <= t_cap <= online:
        raise ValueError(f"t_cap {t_cap} is outside 0..{online}, the host's online CPUs")
    return rc, rc if t_cap is None else t_cap


def lookup(topology: dict, kind: str, element: str, key: str) -> tuple[float, str]:
    """Seconds and source (declared, probe, default) for one step."""
    steps = topology.get("steps", {}).get(element, {}).get(kind, {})
    if key in steps:
        return float(steps[key]), "declared"
    if key.startswith(PROBE_PREFIX) or "CMakeFiles" in key.split("/"):
        return float(topology.get("probe_s", 0)), "probe"
    return float(topology.get("defaults", {}).get(kind, 0)), "default"


def jitter(seed, sigma: float, kind: str, element: str, key: str) -> float:
    """exp(gauss(0, sigma)) from a hash of (seed, kind, element, key): deterministic, no PRNG state."""
    if not sigma:
        return 1.0
    h = hashlib.sha256(f"{seed}|{kind}|{element}|{key}".encode()).digest()
    u1, u2 = ((int.from_bytes(h[i : i + 8], "big") + 1) / (2**64 + 1) for i in (0, 8))
    return math.exp(sigma * math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2))


def read_runnable(_t=None):
    """The running field of /proc/loadavg, or None."""
    try:
        with open("/proc/loadavg") as fh:
            return int(fh.read().split()[3].split("/")[0])
    except (OSError, ValueError, IndexError):
        return None


def read_sample(model_dir, now=None):
    """(busy, total) jiffies extrapolated to `now`; None when the stat is older than 0.5 s."""
    now = time.monotonic() if now is None else now
    try:
        with open(os.path.join(model_dir, "stat")) as fh:
            s = json.load(fh)
    except (OSError, ValueError):
        return None
    dt = now - s["mono"]
    if dt > 0.5:
        return None
    dt = max(dt, 0.0)
    return s["cpu_busy_jiffies"] + s["busy_rate"] * dt * HZ, s["cpu_total_jiffies"] + s["cores"] * dt * HZ


def _atomic_write(path: str, text: str, mode: int = 0o644) -> None:
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _append(fd: int, text: str) -> None:
    data = text.encode()
    while data:  # a short write is not a whole row
        data = data[os.write(fd, data) :]


class Conn:
    def __init__(self, sock, listener, quiet=False):
        self.sock, self.listener, self.quiet = sock, listener, quiet
        self.buf = b""
        self.charge: Charge | None = None
        self.closed = False
        try:
            self.peer_pid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
        except (OSError, struct.error):
            self.peer_pid = None
        self.peer_nspid = nspid(self.peer_pid) if self.peer_pid else None
        self.peer_start, self.peer_inv = peer_identity(self.peer_pid) if self.peer_pid else (None, None)


def nspid(pid: int):
    """The peer's pid in each pid namespace, host first (a payload inside bwrap logs the last)."""
    with contextlib.suppress(OSError, ValueError), open(f"/proc/{pid}/status", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("NSpid:"):
                return [int(p) for p in line.split()[1:]]
    return None


def peer_identity(pid: int):
    """(start ticks, BST_TRACE_INVOCATION) of the peer, as its hook logs them: start= and inv= ("" unset); None unread."""
    start = inv = None
    with contextlib.suppress(OSError, ValueError, IndexError), open(f"/proc/{pid}/stat", encoding="utf-8") as fh:
        start = int(fh.read().rpartition(")")[2].split()[19]) or None
    with contextlib.suppress(OSError), open(f"/proc/{pid}/environ", "rb") as fh:
        words = [kv.partition(b"=") for kv in fh.read().split(b"\0")]
        inv = next((v.decode(errors="replace") for k, _, v in words if k == b"BST_TRACE_INVOCATION"), "")
    return start, inv


@dataclasses.dataclass
class Charge:
    cid: int
    conn: Conn
    kind: str
    element: str
    key: str
    width: int
    cost: float
    source: str
    arrive: float
    start_lag_ms: float | None
    rem: float = 0.0  # seconds left per thread
    live: bool = True
    done_t: float = 0.0

    def __post_init__(self):
        self.rem = self.cost / self.width

    def progress(self) -> float:
        return self.cost - self.rem * self.width


OPTS = {
    "seed": 0,
    "jitter_sigma": 0.0,
    "tenant": (),
    "ram_kb": 8 << 20,
    "real_cpus": None,
    "t_cap": None,
    "clock": time.monotonic,
    "wall": time.time,
    "runnable": read_runnable,
    "topology_ref": None,
    "segment_hook": None,
    "control_dir": None,
}


class Meter:
    def __init__(self, model_dir, cores, topology, **opts):
        bad = set(opts) - set(OPTS)
        if bad:
            raise TypeError(f"unknown options {sorted(bad)}")
        o = {**OPTS, **opts}
        seed, jitter_sigma, tenant, ram_kb = o["seed"], o["jitter_sigma"], o["tenant"], o["ram_kb"]
        real_cpus, t_cap, clock = o["real_cpus"], o["t_cap"], o["clock"]
        wall, runnable, topology_ref, segment_hook = o["wall"], o["runnable"], o["topology_ref"], o["segment_hook"]
        self.model_dir, self.N, self.topology = str(model_dir), cores, topology
        self.seed, self.sigma, self.ram_kb = seed, jitter_sigma, ram_kb
        self.tenant = [tuple(w) for w in tenant]
        self.rc, self.t_cap = check_options(cores, topology, jitter_sigma, real_cpus, t_cap)
        self.clock, self.wall, self.runnable, self.hook = clock, wall, runnable, segment_hook
        self.topology_ref = topology_ref or {"path": None, "sha256": None}
        self.mono0 = clock()
        self.t = 0.0
        self.charges: dict[int, Charge] = {}
        self.next_cid = 1
        self.listeners: dict[int, dict] = {}
        self.next_lid = 1
        self.samples: list[int] = []
        self.T = 0.0
        self.last_runnable = 0
        self.busy_j = self.total_j = self.oversub = self.oversub_win = 0.0
        self.progress_ended = 0.0
        self.k = {"tick": 1, "stat": 1, "row": 1, "psi": 1}
        self.cpu_avg10 = 0.0
        self.max_late = 0.0
        self.misses: dict[str, dict[str, int]] = {}
        self.write_errors = self.no_runnable = 0
        self.selftest_cpu_ns = None
        self.stopping = self.closed = False
        self.nonce = secrets.token_hex(16)
        self.life = secrets.token_hex(8)  # each lifetime's rows carry it: records.jsonl outlives a meter
        self.sel = selectors.DefaultSelector()
        self.control_dir = ""
        self.control_root = o["control_dir"] or "/tmp"
        self.control_sock: socket.socket | None = None
        self.rec_fd: int | None = None
        self.lock_fd: int | None = None
        self.row_failed = False
        self.paused: list = []

    def rel(self) -> float:
        return self.clock() - self.mono0

    # --- state -------------------------------------------------------------------------------------
    def R(self) -> int:
        return sum(c.width for c in self.charges.values() if c.live)

    def B(self, t=None) -> float:
        t = self.t if t is None else t
        return sum(w[2] for w in self.tenant if w[0] <= t < w[1])

    def rate(self, R=None, B=None) -> float:
        d = (self.R() if R is None else R) + (self.B() if B is None else B) + self.T
        return min(1.0, self.N / d) if d > 0 else 1.0

    def state(self) -> dict:
        R, B = self.R(), self.B()
        return {
            "R": R,
            "B": B,
            "T": self.T,
            "rate": self.rate(R, B),
            "busy": min(self.N, R + B + self.T),
            "runnable": self.last_runnable,
            "t": self.t,
        }

    def progress_total(self) -> float:
        return self.progress_ended + sum(c.progress() for c in self.charges.values() if c.live)

    # --- time --------------------------------------------------------------------------------------
    def _edges(self):
        return sorted({e for w in self.tenant for e in w[:2] if e > self.t})

    def _next_event(self):
        cands = [
            (self.k["tick"] * TICK, "tick"),
            (self.k["stat"] * STAT_EVERY, "stat"),
            (self.k["row"] * ROW_EVERY, "row"),
            (self.k["psi"] * PSI_EVERY, "psi"),
        ]
        edges = self._edges()
        if edges:
            cands.append((edges[0], "tenant"))
        live = [c for c in self.charges.values() if c.live]
        if live:
            cands.append((self.t + min(c.rem for c in live) / self.rate(), "done"))
        return min(cands, key=lambda c: c[0])

    def next_deadline(self) -> float:
        return self._next_event()[0]

    def run_until(self, t: float) -> None:
        t = max(t, self.t)
        while True:
            te, what = self._next_event()
            if te > t:
                break
            self._advance(te)
            self._fire(what, t - te)
        self._advance(t)

    def _advance(self, te: float) -> None:
        dt = te - self.t
        if dt <= 0:
            return
        R, B = self.R(), self.B()
        rate, busy = self.rate(R, B), min(self.N, R + B + self.T)
        for c in self.charges.values():
            if c.live:
                c.rem -= rate * dt
        self.busy_j += busy * dt * HZ
        self.total_j += self.N * dt * HZ
        if R + B + self.T > self.N + EPS:
            self.oversub += dt
            self.oversub_win += dt
        if self.hook:
            self.hook(self.t, te, R, B, self.T, rate, busy)
        self.t = te

    def _fire(self, what: str, late: float) -> None:
        if what == "done":
            live = [c for c in self.charges.values() if c.live]
            low = min(live, key=lambda c: c.rem)
            low.rem = 0.0
            for c in live:
                if c.rem <= EPS:
                    self._end(c, "done")
        elif what == "tick":
            self.k["tick"] += 1
            self.max_late = max(self.max_late, late)
            r = self.runnable(self.mono0 + self.t)
            if r is None:
                self.no_runnable += 1
                return
            self.last_runnable = r
            self.samples = (self.samples + [min(max(r - 1, 0), self.t_cap)])[-T_WINDOW:]
            new = sum(self.samples) / len(self.samples)
            if new != self.T:
                self.T = new
                self._write_stat()
        elif what == "stat":
            self.k["stat"] += 1
            self._write_stat()
        elif what == "row":
            self.k["row"] += 1
            st = self.state()
            self._row(
                {
                    "row": "tick",
                    "mono": self.mono0 + self.t,
                    "wall": self.wall(),
                    "R": st["R"],
                    "B": st["B"],
                    "T": st["T"],
                    "runnable": st["runnable"],
                    "busy": st["busy"],
                    "real_cpus": self.rc,
                    "lateness_ms": self.max_late * 1000,
                }
            )
            self.max_late = 0.0
        elif what == "psi":
            self.k["psi"] += 1
            pct = 100.0 * self.oversub_win / PSI_EVERY
            self.oversub_win = 0.0
            self.cpu_avg10 = self.cpu_avg10 * math.exp(-0.2) + pct * (1 - math.exp(-0.2))
            self._write_pressure()
        else:
            self._write_stat()

    # --- files -------------------------------------------------------------------------------------
    def _write(self, path, text, mode=0o644):
        try:
            _atomic_write(path, text, mode)
        except OSError:
            self.write_errors += 1

    def _row(self, d: dict) -> None:
        if self.rec_fd is None or (self.closed and d.get("row") != "closing"):
            return  # nothing follows the closing row
        if self.row_failed:
            if d.get("row") == "closing":
                print(json.dumps(d), file=sys.stderr)  # the file is torn: the closing row goes where it can
            return
        try:
            _append(self.rec_fd, json.dumps({**d, "life": self.life}) + "\n")
        except OSError:
            self.write_errors += 1
            self.row_failed = True  # no row follows a torn one; serve() exits 1
            if d.get("row") == "closing":
                print(json.dumps(d), file=sys.stderr)

    def _write_stat(self) -> None:
        st = self.state()
        self._write(
            os.path.join(self.model_dir, "stat"),
            json.dumps(
                {
                    "cpu_busy_jiffies": self.busy_j,
                    "cpu_total_jiffies": self.total_j,
                    "busy_rate": st["busy"],
                    "cores": self.N,
                    "mono": self.mono0 + self.t,
                }
            ),
        )

    def _write_pressure(self) -> None:
        mem = max([w[3] for w in self.tenant if w[0] <= self.t < w[1]] or [0.0])
        cpu = (
            f"some avg10={self.cpu_avg10:.2f} avg60=0.00 avg300=0.00 total={int(self.oversub * 1e6)}\n"
            "full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n"
        )
        m = f"avg10={mem:.2f} avg60=0.00 avg300=0.00 total=0\n"
        pdir = os.path.join(self.model_dir, "pressure")
        self._write(os.path.join(pdir, "cpu"), cpu)
        self._write(os.path.join(pdir, "memory"), f"some {m}full {m}")

    def start(self) -> None:
        """Create the control socket and every file the manifest promises, then the manifest."""
        d = self.model_dir
        os.makedirs(d, exist_ok=True)
        self._lock(os.path.join(d, "meter.lock"))
        os.makedirs(os.path.join(d, "pressure"), exist_ok=True)
        os.makedirs(os.path.join(d, "cgroup"), exist_ok=True)
        self.control_dir = tempfile.mkdtemp(prefix="bga-vcpu-", dir=self.control_root)
        path = os.path.join(self.control_dir, "c.sock")
        if len(path.encode()) > CONTROL_MAX:
            self.close()
            raise SystemExit(2)
        self.control_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        self.control_sock.bind(path)
        self.control_sock.listen(16)
        self.control_sock.setblocking(False)
        self.sel.register(self.control_sock, selectors.EVENT_READ, ("ctl", None))
        self._write_stat()
        self._write_pressure()
        self._write(os.path.join(d, "meminfo"), f"MemTotal: {self.ram_kb} kB\nMemAvailable: {self.ram_kb} kB\n")
        self._write(os.path.join(d, "self_cgroup"), "0::/\n")
        self.rec_fd = os.open(os.path.join(d, "records.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        self._write(
            os.path.join(d, "manifest.json"),
            json.dumps(
                {
                    "schema": "bga-vcpu-manifest/4",
                    "cores": self.N,
                    "ram_kb": self.ram_kb,
                    "seed": self.seed,
                    "jitter": self.sigma,
                    "scale": 1,
                    "tenant": [list(w) for w in self.tenant],
                    "t_cap": self.t_cap,
                    "real_cpus": self.rc,
                    "profile": self.topology_ref,
                    "control": path,
                    "nonce": self.nonce,
                    "life": self.life,
                    "dir": d,
                    "mono0": self.mono0,
                    "pid": os.getpid(),
                }
            ),
            0o600,
        )

    def _lock(self, path: str) -> None:
        """An exclusive flock for the meter's life: a second meter on this directory is refused, not overwritten."""
        try:  # never block on a FIFO or follow a link planted at the lock's name
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW, 0o600)
        except OSError as error:
            raise OSError(error.errno, f"{path} cannot be the meter's lock: {error.strerror}") from error
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL, f"{path} cannot be the meter's lock: not a regular file")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            os.close(fd)
            if error.errno in (errno.EAGAIN, errno.EACCES):
                raise OSError(errno.EBUSY, f"another meter holds {path}: one meter per directory") from error
            raise
        self.lock_fd = fd

    # --- connections -------------------------------------------------------------------------------
    def attach(self, sock, listener, quiet=False) -> Conn:
        sock.setblocking(False)
        conn = Conn(sock, listener, quiet)
        if listener is not None:
            self.listeners[listener]["conns"].add(conn)
        self.sel.register(sock, selectors.EVENT_READ, ("conn", conn))
        return conn

    def on_acceptable(self, kind, listener):
        if kind == "ctl":
            sock = self.control_sock
        else:
            lst = self.listeners.get(listener)
            sock = lst["sock"] if lst else None
        if sock is None or sock.fileno() < 0:
            return  # dropped or stopped earlier in the same select batch
        try:
            s, _ = sock.accept()
        except OSError as e:
            if e.errno in (errno.EMFILE, errno.ENFILE):
                self._pause(sock, (kind, listener))
            return
        self.attach(s, None if kind == "ctl" else listener)

    def _pause(self, sock, data) -> None:
        """Out of fds: the backlog stays readable, so stop selecting the socket for 100 ms."""
        with contextlib.suppress(KeyError, ValueError):
            self.sel.unregister(sock)
        self.paused.append((self.rel() + 0.1, sock, data))

    def resume_paused(self) -> None:
        now, keep = self.rel(), []
        for t, sock, data in self.paused:
            if t > now:
                keep.append((t, sock, data))
            elif sock.fileno() >= 0 and (data[0] == "ctl" or data[1] in self.listeners):
                self.sel.register(sock, selectors.EVENT_READ, data)
        self.paused = keep

    def on_readable(self, conn: Conn) -> None:
        if conn.closed:
            return
        self.run_until(self.rel())
        try:
            data = conn.sock.recv(8192)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self._close(conn, "eof")
            return
        conn.buf += data
        while not conn.closed:
            i = conn.buf.find(b"\n")
            if i < 0 and len(conn.buf) < MAX_REQ or 0 <= i < MAX_REQ:
                if i < 0:
                    return
                line, conn.buf = conn.buf[:i], conn.buf[i + 1 :]
                self._request(conn, line.decode("utf-8", "replace"))
            else:
                self._send(conn, "err long\n")
                self._close(conn, "eof")

    def _send(self, conn: Conn, text: str) -> None:
        try:
            conn.sock.send(text.encode())
        except OSError:
            self.write_errors += 1

    def _close(self, conn: Conn, how: str) -> None:
        if conn.closed:
            return
        conn.closed = True
        c = conn.charge
        if c is not None and c.live:
            self._end(c, how)
        elif c is not None and not conn.quiet:
            self._row({"row": "closed", "charge": c.cid, "done_to_eof_ms": (self.t - c.done_t) * 1000})
        with contextlib.suppress(KeyError, ValueError):
            self.sel.unregister(conn.sock)
        conn.sock.close()
        if conn.listener is not None and conn.listener in self.listeners:
            self.listeners[conn.listener]["conns"].discard(conn)

    def _end(self, c: Charge, how: str) -> None:
        c.live = False
        c.done_t = self.t
        self.charges.pop(c.cid, None)
        self.progress_ended += c.cost if how == "done" else c.progress()
        conn = c.conn
        if how == "done":
            self._send(conn, f"done {round((self.t - c.arrive) * 1e9)} {round(c.cost * 1e9)}\n")
        if conn.quiet:
            return
        self._row(
            {
                "row": "charge",
                "kind": c.kind,
                "element": c.element,
                "key": c.key,
                "width": c.width,
                "cost_s": c.cost,
                "source": c.source,
                "listener": conn.listener,
                "arrive": self.mono0 + c.arrive,
                how: self.mono0 + self.t,
                "virtual_s": self.t - c.arrive,
                "cpu_s": c.progress() if how != "done" else c.cost,
                "start_lag_ms": c.start_lag_ms,
                "peer_pid": conn.peer_pid,
                "peer_nspid": conn.peer_nspid,
                "peer_start": conn.peer_start,
                "peer_inv": conn.peer_inv,
            }
        )
        self._write_stat()

    # --- requests ----------------------------------------------------------------------------------
    def _request(self, conn: Conn, line: str) -> None:
        f = line.split(" ")
        if conn.listener is None:
            self._send(conn, self.control(f) + "\n")
        elif f[0] == "charge":
            self._charge(conn, f)
        else:
            self._send(conn, "err cmd\n")

    def _charge(self, conn: Conn, f: list, cost=None) -> None:
        if len(f) != 6:
            return self._send(conn, "err fields\n")
        kind, element, key = f[1], unquote(f[2]), unquote(f[3])
        if kind not in KINDS:
            return self._send(conn, "err nokind\n")
        try:
            width, t0_ns = int(f[4]), int(f[5])
        except ValueError:
            return self._send(conn, "err fields\n")
        if not 0 <= width <= 4096:
            return self._send(conn, "err width\n")
        if conn.charge is not None:
            return self._send(conn, "err busy\n")
        width = width or int(self.N)
        if cost is None:
            seconds, source = lookup(self.topology, kind, element, key)
            if source != "declared":
                self.misses.setdefault(kind, {}).setdefault(source, 0)
                self.misses[kind][source] += 1
            if source != "probe":
                seconds *= jitter(self.seed, self.sigma, kind, element, key)
        else:
            seconds, source = cost, "declared"
        lag = (round((self.mono0 + self.t) * 1e9) - t0_ns) / 1e6 if t0_ns else None
        c = Charge(self.next_cid, conn, kind, element, key, width, seconds, source, self.t, lag)
        self.next_cid += 1
        conn.charge = c
        self.charges[c.cid] = c
        if seconds <= EPS:
            c.rem = 0.0
            self._end(c, "done")
        else:
            self._write_stat()

    def control(self, f: list) -> str:
        cmd = f[0]
        if cmd == "listen" and len(f) == 3:
            return self._listen(os.fsdecode(unquote_to_bytes(f[1])), f[2])
        if cmd == "mark" and len(f) >= 2:
            if self.listeners:
                lid = min(self.listeners)
                return f"err live {lid} {sum(1 for c in self.charges.values() if c.live and c.conn.listener == lid)}"
            self._row({"row": "mark", "label": unquote(f[1]), "mono": self.mono0 + self.t, "T": self.T})
            return "ok"
        if cmd == "drop" and len(f) == 2 and f[1].isdigit():
            return self._drop(int(f[1]))
        if cmd == "stop":
            self.stopping = True
            for lid in list(self.listeners):
                self._drop(lid)
            self.close_row()
            return "ok"
        if cmd == "selftest" and len(f) == 2 and f[1].isdigit():
            return f"ok {self.selftest(int(f[1]))}"
        return "err cmd"

    def _listen(self, d: str, nonce: str) -> str:
        if nonce != self.nonce:
            return "err nonce"
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        cwd = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
        try:
            fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fchdir(fd)
                sock.bind("vcpu.sock")
                made = os.stat("vcpu.sock")
            finally:
                os.fchdir(cwd)
                os.close(fd)
            sock.listen(128)
        except OSError as e:
            sock.close()
            return f"err bind {e.errno}"
        finally:
            os.close(cwd)
        sock.setblocking(False)
        lid = self.next_lid
        self.next_lid += 1
        self.listeners[lid] = {"sock": sock, "conns": set(), "dir": d, "ident": (made.st_dev, made.st_ino)}
        self.sel.register(sock, selectors.EVENT_READ, ("lst", lid))
        return f"ok {lid} {self.nonce}"

    def _drop(self, lid: int) -> str:
        lst = self.listeners.get(lid)
        if lst is None:
            return "err id"
        n = len(lst["conns"])
        for conn in list(lst["conns"]):
            self._close(conn, "drop")
        with contextlib.suppress(KeyError, ValueError):
            self.sel.unregister(lst["sock"])
        lst["sock"].close()
        with contextlib.suppress(OSError):
            dfd = os.open(lst["dir"], os.O_RDONLY | os.O_DIRECTORY)
            try:
                now = os.stat("vcpu.sock", dir_fd=dfd, follow_symlinks=False)
                if (now.st_dev, now.st_ino) == lst["ident"]:  # the socket this listener bound, not a successor
                    os.unlink("vcpu.sock", dir_fd=dfd)
            finally:
                os.close(dfd)
        del self.listeners[lid]
        self._row({"row": "drop", "listener": lid, "conns": n, "mono": self.mono0 + self.t})
        return f"ok {n}"

    def selftest(self, k: int) -> int:
        """Run k zero-second charges through a socketpair; return the meter's CPU ns per charge."""
        a, b = socket.socketpair()
        conn = self.attach(a, None, quiet=True)
        conn.listener = -1
        t0 = time.process_time()
        for _ in range(k):
            conn.charge = None
            self._charge(conn, ["charge", "burn", "selftest", "zero", "1", "0"], cost=0.0)
            b.recv(256)
        per = round((time.process_time() - t0) * 1e9 / max(k, 1))
        self._close(conn, "eof")
        b.close()
        self.selftest_cpu_ns = per
        return per

    # --- the loop ----------------------------------------------------------------------------------
    def serve(self) -> int:
        try:
            while not self.stopping:
                self.resume_paused()
                timeout = max(0.0, self.next_deadline() - self.rel())
                for key, _ in self.sel.select(timeout):
                    kind, obj = key.data
                    if kind == "conn":
                        self.on_readable(obj)
                    else:
                        self.on_acceptable(kind, obj)
                self.run_until(self.rel())
        finally:
            self.close()  # on an error too: the socket directory and the lock go with the meter
        return 1 if self.row_failed else 0

    def stop_on_signals(self) -> None:
        """TERM always; INT and HUP unless the parent left them ignored (nohup, a background job)."""
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            if number == signal.SIGTERM or signal.getsignal(number) is not signal.SIG_IGN:
                signal.signal(number, lambda *_: setattr(self, "stopping", True))

    def close_row(self) -> None:
        if self.closed:
            return
        self.run_until(self.rel())
        self.closed = True
        self._row(
            {
                "row": "closing",
                "mono": self.mono0 + self.t,
                "cpu_s": time.process_time(),
                "busy_jiffies": self.busy_j,
                "total_jiffies": self.total_j,
                "misses": self.misses,
                "write_errors": self.write_errors,
                "no_runnable": self.no_runnable,
                "selftest_cpu_ns": self.selftest_cpu_ns,
            }
        )

    def close(self) -> None:
        try:
            for lid in list(self.listeners):
                self._drop(lid)
            self.close_row()
            for key in list(self.sel.get_map().values()):
                if key.data[0] == "conn":
                    self._close(key.data[1], "eof")
        finally:
            self._release()  # a closing row whose print raised (a full disk, a dead stderr) leaves nothing behind

    def _release(self) -> None:
        if self.control_sock is not None:
            self.control_sock.close()
        if self.control_dir:
            for p in (os.path.join(self.control_dir, "c.sock"), self.control_dir):
                with contextlib.suppress(OSError):
                    os.rmdir(p) if os.path.isdir(p) else os.unlink(p)
        if self.rec_fd is not None:
            os.close(self.rec_fd)
            self.rec_fd = None
        if self.lock_fd is not None:
            os.close(self.lock_fd)
            self.lock_fd = None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools.vcpu.accountant")
    ap.add_argument("--manifest-out", required=True)
    ap.add_argument("--cores", type=int, required=True)
    ap.add_argument("--topology", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--jitter", type=float, default=0.0)
    ap.add_argument("--tenant", default="[]")
    ap.add_argument("--ram-kb", type=int, default=8 << 20)
    ap.add_argument("--t-cap", type=int, default=None)
    ap.add_argument("--real-cpus", type=int, default=None)
    ap.add_argument("--control-dir", default=None)
    a = ap.parse_args(argv)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, signal.valid_signals())  # against a parent that masked them
    try:
        raw = pathlib.Path(a.topology).read_bytes()
        topology = json.loads(raw)
        tenant = json.loads(a.tenant)
    except (OSError, ValueError) as e:
        print(f"accountant: {e}", file=sys.stderr)
        return 2
    ref = {"path": os.path.abspath(a.topology), "sha256": hashlib.sha256(raw).hexdigest()}
    try:
        m = Meter(
            a.manifest_out,
            a.cores,
            topology,
            seed=a.seed,
            jitter_sigma=a.jitter,
            tenant=tenant,
            ram_kb=a.ram_kb,
            real_cpus=a.real_cpus,
            t_cap=a.t_cap,
            topology_ref=ref,
            control_dir=a.control_dir,
        )
    except ValueError as e:
        print(f"accountant: {e}", file=sys.stderr)
        return 2
    m.stop_on_signals()  # before start(): a signal during it stops the meter after, with its closing row
    try:
        m.start()
    except BaseException as e:
        m.close()
        if not isinstance(e, OSError):
            raise
        print(f"accountant: {e.strerror or e}", file=sys.stderr)
        return 2
    return m.serve()


def run(argv=None) -> None:
    """`main`, then a guarded flush and `os._exit`: a stream that cannot flush never turns the exit code into 120."""
    try:
        code = main(argv)
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else int(stop.code is not None)
    except BaseException:  # the meter has released in its own finally; only the traceback is left to print
        with contextlib.suppress(Exception):
            traceback.print_exc()
        code = 1
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.flush()
    os._exit(code)


if __name__ == "__main__":
    run()
