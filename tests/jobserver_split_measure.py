#!/usr/bin/env python3
"""UX-1519's readings, rerunnable: `boundary`, `traces` and `shim` (`python3 tests/jobserver_split_measure.py ...`).

`boundary`: one tick's tracer reach (`read_cpu_sample()` and a 1,000-entry pid map) called in-process vs one
Unix-socket round trip to a forked server, 2,000 ticks each; prints median and p99. `traces FIRST LAST [--repo
DIR]`: each seed's harness walk, its trace (line numbers dropped) and its sites hashed, one JSON line a seed;
`--repo` points at another checkout (`git archive BASE | tar -x`) so two runs `cmp`. `shim BASE`: the shim
`write_bwrap_shim` writes now against `BASE`'s `bwrap_shim.py`, top-level definitions and imports compared.
"""

import ast
import hashlib
import json
import os
import pathlib
import re
import socket
import statistics
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
N, TICKS = 1000, 2000


def boundary() -> None:
    sys.path.insert(0, str(REPO))
    from tools.bst_native_build_tracer import read_cpu_sample

    pid_map = {3000 + i: f"element-{i:04d}.bst" for i in range(N)}

    def recv_exact(sock, size):
        buf = b""
        while len(buf) < size:
            buf += sock.recv(size - len(buf))
        return buf

    def over_socket(sock):
        sock.sendall(b"t")
        reply = json.loads(recv_exact(sock, int.from_bytes(recv_exact(sock, 4), "little")))
        return reply["cpu"], {int(k): v for k, v in reply["pids"].items()}

    def timed(call):
        out = []
        for _ in range(TICKS):
            start = time.perf_counter_ns()
            call()
            out.append(time.perf_counter_ns() - start)
        return statistics.median(out) / 1000, sorted(out)[int(TICKS * 0.99)] / 1000

    client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    if os.fork() == 0:
        client.close()
        while server.recv(16):
            body = json.dumps({"cpu": read_cpu_sample(), "pids": pid_map}).encode()
            server.sendall(len(body).to_bytes(4, "little") + body)
        os._exit(0)
    server.close()
    local = timed(lambda: (read_cpu_sample(), dict(pid_map)))
    remote = timed(lambda: over_socket(client))
    client.close()
    os.wait()
    print(f"in-process call    median {local[0]:8.1f} us  p99 {local[1]:8.1f} us")
    print(f"unix-socket trip   median {remote[0]:8.1f} us  p99 {remote[1]:8.1f} us")
    print(
        f"ratio {remote[0] / local[0]:.1f}x; share of a 250 ms tick: {local[0] / 2500:.3f}% vs {remote[0] / 2500:.3f}%"
    )


def traces(first: int, last: int, repo: pathlib.Path) -> None:
    sys.path.insert(0, str(repo))
    import pytest

    from tests import jobserver_harness

    for seed in range(first, last):
        with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
            try:
                run = jobserver_harness.walk(pathlib.Path(tmp), patch, seed)
            except AssertionError as exc:
                print(json.dumps({"seed": seed, "red": str(exc)[:80]}), flush=True)
                continue
            trace = [re.sub(r":\d+'", "'", str(step).replace(tmp, "TMP")) for step in run.trace]
            sites = sorted((key, sorted(value)) for key, value in run.sites.items())
            digest = {
                name: hashlib.sha256(json.dumps(v).encode()).hexdigest()[:16]
                for name, v in (("trace", trace), ("sites", sites))
            }
            print(json.dumps({"seed": seed, "n": len(trace)} | digest), flush=True)


def _top(source: str) -> tuple[dict, set]:
    tree = ast.parse(source)
    defs, imports = {}, set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.add(ast.dump(node))
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            defs[node.name] = ast.dump(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                for name in ast.walk(target):
                    if isinstance(name, ast.Name):
                        defs[name.id] = ast.dump(node)
    return defs, imports


def shim(base: str) -> None:
    sys.path.insert(0, str(REPO))
    from tools.bst_native_build_tracer import write_bwrap_shim

    old = subprocess.run(
        ["git", "show", f"{base}:tools/native_trace/bwrap_shim.py"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    with tempfile.TemporaryDirectory() as tmp:
        new = pathlib.Path(write_bwrap_shim(tmp)).read_text(encoding="utf-8")
    (old_defs, old_imports), (new_defs, new_imports) = _top(old.stdout), _top(new)
    differ = sorted(name for name in old_defs.keys() & new_defs.keys() if old_defs[name] != new_defs[name])
    print(
        f"defs old/new: {len(old_defs)} {len(new_defs)} same keys: {old_defs.keys() == new_defs.keys()} differing bodies: {differ}"
    )
    print(
        f"only old: {sorted(old_defs.keys() - new_defs.keys())} only new: {sorted(new_defs.keys() - old_defs.keys())}"
    )
    print(f"imports only old: {len(old_imports - new_imports)} only new: {len(new_imports - old_imports)}")


if __name__ == "__main__":
    command, args = sys.argv[1], sys.argv[2:]
    if command == "boundary":
        boundary()
    elif command == "traces":
        traces(int(args[0]), int(args[1]), pathlib.Path(args[3]) if args[2:3] == ["--repo"] else REPO)
    elif command == "shim":
        shim(args[0])
    else:
        sys.exit(f"unknown command {command!r}: boundary | traces FIRST LAST [--repo DIR] | shim BASE")
