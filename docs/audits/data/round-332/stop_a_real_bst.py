"""One SIGINT, or a closed terminal, to captures of a real BuildStream: how each ends.

    stop_a_real_bst.py TREE CASE [COUNT]

TREE is the checkout of bga to run. CASE is `download` (a source that trickles),
`deaf` (a sandbox that ignores SIGINT and SIGTERM), `push-RATE` (an artifact sent
at RATE bytes a second), `fetch` (60 local sources, signalled as they are fetched,
where bst 2.8.2 deadlocks at times) or `terminal` (a script's `bst`, by its path,
as its terminal closes). COUNT captures run at once. Wants bst, buildbox-casd and
a static busybox; BST_BIN names the directory of bst and BUSYBOX that file, where
they are not on PATH.
"""

import contextlib
import fcntl
import http.server
import os
import pathlib
import pty
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import threading
import time

TREE, CASE = sys.argv[1:3]
COUNT = int(sys.argv[3]) if len(sys.argv) > 3 else 1
RATE = int(CASE.partition("-")[2] or 0)
BIN = pathlib.Path(os.environ.get("BST_BIN") or shutil.which("bst").rpartition("/")[0])


class Trickle(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "99999999")
        self.end_headers()
        try:
            while True:
                self.wfile.write(b"x" * 200)
                self.wfile.flush()
                time.sleep(0.5)
        except OSError:
            pass


def daemon(target, *args):
    threading.Thread(target=target, args=args, daemon=True).start()


def pump(source, sink, rate):
    try:
        while data := source.recv(4096):
            sink.sendall(data)
            if rate:
                time.sleep(len(data) / rate)
    except OSError:
        pass
    for end in (source, sink):
        with contextlib.suppress(OSError):
            end.shutdown(socket.SHUT_RDWR)


def slow_link(real):
    ear = socket.socket()
    ear.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)
    ear.bind(("127.0.0.1", 0))
    ear.listen(64)

    def accept():
        while True:
            near = ear.accept()[0]
            far = socket.create_connection(("127.0.0.1", real))
            daemon(pump, near, far, RATE)
            daemon(pump, far, near, 0)

    daemon(accept)
    return ear.getsockname()[1]


def project(home):
    """The fixture: a busybox base, and the one element the case asks for."""
    root = home / "proj"
    elements, tools = root / "elements", root / "files" / "bin"
    elements.mkdir(parents=True)
    tools.mkdir(parents=True)
    shutil.copy(os.environ.get("BUSYBOX") or shutil.which("busybox"), tools / "busybox")
    for name in ("sh", "sleep", "true", "echo", "cat"):
        (tools / name).symlink_to("busybox")
    conf = "name: stops\nmin-version: 2.0\nelement-path: elements\n"
    (elements / "base.bst").write_text("kind: import\nsources:\n- kind: local\n  path: files\n")
    text = "kind: manual\nbuild-depends: [base.bst]\nconfig:\n  build-commands:\n  - |\n    %s\n"
    servers = []
    if CASE == "download":
        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Trickle)
        daemon(web.serve_forever)
        url = f"http://127.0.0.1:{web.server_port}/{home.name}.tar"
        text = f"kind: import\nsources:\n- kind: tar\n  url: {url}\n  ref: {'0' * 64}\n"
    elif CASE == "deaf":
        text %= "trap '' TERM INT; while true; do sleep 1000 || true; done"
    elif CASE == "terminal":
        text %= "sleep 100"
    elif CASE == "fetch":
        names = []
        for k in range(60):
            (root / "src" / f"s{k}").mkdir(parents=True)
            for j in range(40):
                (root / "src" / f"s{k}" / f"f{j}").write_text(os.urandom(320).hex())
            (elements / f"s{k}.bst").write_text(f"kind: import\nsources:\n- kind: local\n  path: src/s{k}\n")
            names.append(f"s{k}.bst")
        text = f"kind: stack\ndepends: [{', '.join(names)}, base.bst]\n"
    else:
        (root / "big").mkdir()
        (root / "big" / "blob").write_bytes(os.urandom(3_000_000))
        text = "kind: import\nsources:\n- kind: local\n  path: big\n"
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            real = free.getsockname()[1]
        casd = next(BIN.parent.rglob("buildbox-casd"))
        with open(home / "remote.log", "w") as log:
            command = [casd, "--bind", f"127.0.0.1:{real}", home / "remote"]
            servers.append(subprocess.Popen(command, stdout=log, stderr=log))
        conf += f"artifacts:\n- url: http://127.0.0.1:{slow_link(real)}\n  push: true\n"
    (elements / "target.bst").write_text(text)
    (root / "project.conf").write_text(conf)
    return root, servers


class Capture:
    def __init__(self):
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="stops-"))
        root, self.servers = project(self.home)
        self.out, self.master, build = self.home / "out", None, ["bst"]
        env = {**os.environ, "PATH": f"{BIN}:{os.environ['PATH']}", "HOME": str(self.home)}
        env.update(XDG_CACHE_HOME=str(self.home / "cache"), PYTHONPATH=TREE, BGA_NO_PROGRESS="1")
        log = ["--wrapped-log", str(self.home / "log")]
        if CASE == "terminal":
            script = root / "build.sh"
            script.write_text(f'#!/bin/sh\n"{BIN}/bst" --no-colors build target.bst\n')
            script.chmod(0o755)
            build, log = ["./build.sh"], []
        else:
            build += ["--no-colors", "build", "target.bst"]
        command = [sys.executable, "-m", "tools.bst_native_build_tracer", "run", *log]
        command += [str(root), str(self.home / "plane2.json"), "--", *build]
        if CASE == "terminal":
            self.master, slave = pty.openpty()
            streams = dict.fromkeys(("stdin", "stdout", "stderr"), slave)
            own = lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0)
            daemon(self.copy)
        else:
            slave = os.open(self.out, os.O_CREAT | os.O_WRONLY)
            streams, own = {"stdin": subprocess.DEVNULL, "stdout": slave, "stderr": slave}, None
        self.run = subprocess.Popen(command, cwd=TREE, env=env, start_new_session=True, preexec_fn=own, **streams)
        os.close(slave)

    def copy(self):
        with open(self.out, "wb", buffering=0) as out:
            try:
                while True:
                    out.write(os.read(self.master, 65536))
            except OSError:
                pass

    def said(self):
        files = [f for f in (self.out, self.home / "log") if f.exists()]
        return "".join(f.read_text(errors="replace") for f in files)

    def ready(self):
        if CASE.startswith("push"):
            return "Pushing data" in self.said()
        if CASE == "fetch":
            return "START   " in self.said()
        return "target.bst" in self.said().partition("START   ")[2]

    def stop(self):
        self.at = time.monotonic()
        if self.master is None:
            self.run.send_signal(signal.SIGINT)
        else:
            os.close(self.master)

    def clean(self):
        for server in self.servers:
            server.terminate()
            server.wait()
        shutil.rmtree(self.home, ignore_errors=True)


def main():
    captures = [Capture() for _ in range(COUNT)]
    waiting, limit = list(captures), time.monotonic() + 90
    while waiting:
        for one in [c for c in waiting if c.ready()]:
            time.sleep(0.3 if CASE == "fetch" else 2)
            one.stop()
            waiting.remove(one)
        if time.monotonic() > limit:
            sys.exit(f"never began: {waiting[0].said()[-2000:]}")
        time.sleep(0.005)
    left = list(captures)
    while left:
        for one in [c for c in left if c.run.poll() is not None]:
            took, said = time.monotonic() - one.at, one.said()
            stuck = "stuck: said" if "is stuck" in said else "stuck: no"
            print(
                f"{CASE} exit {one.run.returncode} after {took:.1f} s, {stuck}, summary: {'kept' if 'Pipeline Summary' in said else 'none'}"
            )
            left.remove(one)
            one.clean()
        time.sleep(0.05)


main()
