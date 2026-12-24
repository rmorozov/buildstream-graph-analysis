#!/usr/bin/env python3
"""UX-3270: one recc cache for several machines, and the same project on one machine with no server.

    ../stage_cpp_toolchain.sh; python3 shared_cache.py OUT

Each arm has its own BuildStream cache under OUT, so it stands for another machine; the caller's cache is not touched.

    alone     no server configured: a build, then the same compiles again from this machine's own cache
    ci        writes, through a bazel-remote of its own that knows the shared server's password
    reader    `push: false`, through one that does not: every compile comes from the shared server
    refused   a write through the reader's bazel-remote stays on the reader
    lost      the shared server is killed while a reader compiles: the build ends well
"""

import contextlib
import hashlib
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from check_recc import counts

from tools import bazel_remote

UNITS = 257
BLOCK = """remote-execution:
  storage-service:
    url: http://127.0.0.1:{port}
  action-cache-service:
    url: http://127.0.0.1:{port}
    push: {push}
"""
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Server:
    """A bazel-remote in OUT/NAME, up once it answers."""

    def __init__(self, binary, out, name, *extra):
        self.grpc, self.http = free_port(), free_port()
        self.dir = os.path.join(out, name)
        argv = [binary, "--dir", self.dir, "--max_size", "5", *extra]
        argv += ["--grpc_address", f"127.0.0.1:{self.grpc}", "--http_address", f"127.0.0.1:{self.http}"]
        with open(f"{self.dir}.log", "w") as log:
            self.process = subprocess.Popen(argv, stdout=log, stderr=log)
        try:
            for _ in range(100):
                with contextlib.suppress(OSError):
                    if DIRECT.open(f"http://127.0.0.1:{self.http}/status", timeout=1).status == 200:
                        return
                time.sleep(0.1)
        except BaseException:  # a signal while it starts
            self.stop()
            raise
        self.stop()
        raise SystemExit(f"{name}: no bazel-remote; see {self.dir}.log")

    def stop(self):
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGKILL)
        self.process.wait()

    def blob(self, data: bytes, put=False) -> int:
        """The HTTP status of reading, or writing, `data` in the content store."""
        url = f"http://127.0.0.1:{self.http}/cas/{hashlib.sha256(data).hexdigest()}"
        try:
            with DIRECT.open(urllib.request.Request(url, data if put else None, method="PUT" if put else "GET")) as got:
                return got.status
        except urllib.error.HTTPError as error:
            return error.code


class Machine:
    """One BuildStream cache and configuration: the example's own, and a block when there is a server."""

    def __init__(self, out, name, block="", lines="1800"):
        self.dir, self.name = os.path.join(out, name), name
        self.options = ["-o", "recc", "on", "-o", "giant_lines", lines]
        os.makedirs(self.dir)
        with open(os.path.join(HERE, "xdg_config_home", "buildstream.conf")) as handle:
            text = handle.read()
        with open(os.path.join(self.dir, "buildstream.conf"), "w") as handle:
            handle.write(text + block)
        self.env = {**os.environ, "XDG_CONFIG_HOME": self.dir}
        self.env.update(XDG_CACHE_HOME=f"{self.dir}/cache", XDG_DATA_HOME=f"{self.dir}/data")

    def bst(self, *args, log):
        with open(os.path.join(self.dir, log), "w") as handle:
            argv = ["bst", *self.options, *args]
            process = subprocess.Popen(argv, cwd=HERE, env=self.env, stdout=handle, stderr=subprocess.STDOUT)
            try:
                return process.wait()
            except BaseException:  # on an INT BuildStream ends its sandboxes, on a TERM it leaves them
                process.send_signal(signal.SIGINT)
                process.wait()
                raise

    def build(self, log="build.log") -> dict:
        start = time.monotonic()
        rc = self.bst("build", "giant.bst", log=log)
        took = time.monotonic() - start
        self.bst("artifact", "log", "giant.bst", log="giant.log")
        with open(os.path.join(self.dir, "giant.log"), errors="replace") as handle:
            return {**counts(handle.read()), "rc": rc, "seconds": round(took, 1)}


def kill_while_compiling(server, machine, percent=20):
    """SIGKILL `server` once `machine`'s build says it is past `percent` of the compiles."""
    seen, logs = re.compile(r"\[ *(\d+)%\] Building C object"), f"{machine.dir}/cache/buildstream/logs"
    while True:
        for root, _, names in os.walk(logs):
            for name in names:
                with contextlib.suppress(OSError), open(os.path.join(root, name), errors="replace") as handle:
                    if "giant" in root and any(int(done) >= percent for done in seen.findall(handle.read())):
                        server.stop()
                        return
        time.sleep(0.05)


def run(out) -> list:
    """`(arm, figures, what is wrong)` for each arm."""
    rows = []

    def row(arm, got, **want):
        wrong = [f"{key} {got[key]}, want {value}" for key, value in want.items() if got[key] != value]
        rows.append((arm, got, wrong))
        figures = " ".join(f"{key}={value}" for key, value in got.items())
        print(f"{'ok  ' if not wrong else 'FAIL'} {arm:12} {figures}  {'; '.join(wrong)}", flush=True)

    alone = Machine(out, "alone")
    row("alone", alone.build(), rc=0, hits=0, misses=UNITS)
    alone.bst("artifact", "delete", "giant.bst", log="delete.log")
    row("alone again", alone.build("again.log"), rc=0, hits=UNITS, misses=0)

    binary = bazel_remote.stage(os.path.join(out, "bin"))
    hashed = subprocess.run(["openssl", "passwd", "-apr1", "example"], capture_output=True, text=True, check=True)
    with open(os.path.join(out, "htpasswd"), "w") as handle:
        handle.write(f"ci:{hashed.stdout.strip()}\n")
    up = []
    try:
        shared = Server(binary, out, "shared", "--htpasswd_file", f"{out}/htpasswd", "--allow_unauthenticated_reads")
        up.append(shared)
        up.append(Server(binary, out, "ci-agent", "--grpc_proxy.url", f"grpc://ci:example@127.0.0.1:{shared.grpc}"))
        ci = Machine(out, "ci", BLOCK.format(port=up[-1].grpc, push="true"))
        row("ci", ci.build(), rc=0, hits=0, misses=UNITS)

        agent = Server(binary, out, "reader-agent", "--grpc_proxy.url", f"grpc://127.0.0.1:{shared.grpc}")
        up.append(agent)
        reader = BLOCK.format(port=agent.grpc, push="false")
        row("reader", Machine(out, "reader", reader).build(), rc=0, hits=UNITS, misses=0)

        blob = b"a reader's own"
        there = {"put": agent.blob(blob, put=True), "reader": agent.blob(blob)}
        time.sleep(1)  # the upload is made in the background
        row("refused", {**there, "shared": shared.blob(blob)}, put=200, reader=200, shared=404)

        lost = Machine(out, "lost", reader, lines="9800")  # other sources: nothing of it is cached
        threading.Thread(target=kill_while_compiling, args=(shared, lost), daemon=True).start()
        got = lost.build()
        got["killed"] = shared.process.poll() is not None
        row("lost", got, rc=0, units=UNITS, killed=True)
    finally:
        for server in up:
            server.stop()
    return rows


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 0 if args in (["-h"], ["--help"]) else 2
    out = os.path.abspath(args[0])
    if os.path.isdir(out) and os.listdir(out):
        print(f"{out} is not empty", file=sys.stderr)
        return 2
    os.makedirs(out, exist_ok=True)
    # so that the servers and the build are stopped
    before = [(n, signal.signal(n, lambda got, _: sys.exit(128 + got))) for n in (signal.SIGTERM, signal.SIGHUP)]
    try:
        return 1 if any(wrong for _, _, wrong in run(out)) else 0
    finally:
        for number, handler in before:
            signal.signal(number, handler)


if __name__ == "__main__":
    sys.exit(main())
