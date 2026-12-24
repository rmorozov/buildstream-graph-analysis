"""UX-3360, UX-3362: `shared_root.py REPO` - real bwrap 0.9.0 under the shim of REPO (absolute): two makes under one build root, then the cargo of eight crates
in a cargo element, three tokens beside the slot. The host gives bwrap, make 4.3 and cargo; the suite pins make 4.4.1."""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

repo = sys.argv[1]
sys.path.insert(0, repo)
os.chdir(repo)
from tests import jobserver_peak as jp
from tests import shim_stand_in as ss
from tests.unit import test_cargo_takes_its_rustc_jobs_from_the_pool as cg
from tools import bst_native_build_tracer as tr

ROOT = ["--tmpfs", "/"]
for d in ("usr", "etc", "home", "opt", "root", "tmp", "var"):
    ROOT += ["--bind", f"/{d}", f"/{d}"]
for d in ("bin", "lib", "lib64", "sbin"):
    ROOT += ["--symlink", f"usr/{d}", f"/{d}"]


class Cap(ss.Capture):
    def run(self, command, path, root, **c):
        w = [*ROOT, "--dev", "/dev", "--proc", "/proc", "--dir", root, "--clearenv"]
        for n, v in {"PATH": str(path), **c}.items():
            w += ["--setenv", n, v]
        return subprocess.run(
            [sys.executable, "-c", ss.SHIM.format(repo), *w, "sh", "-c", "-e", command],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=100,
        )


def cap(t, **k):
    c = Cap(t / "c", **k)
    c.env["BST_TRACE_REAL_BWRAP"] = "/usr/bin/bwrap"
    return c


def rows(c, t):
    try:
        tr.write_decisions_with_sandbox_make(
            str(c.decisions), str(t / "o"), str(c.fifo)
        ) if tr.write_decisions_with_sandbox_make.__code__.co_argcount == 5 else tr.write_decisions_with_sandbox_make(
            str(c.decisions), str(t / "o")
        )
    except OSError as e:
        print(e)
    return tr.read_jobserver_decisions(str(t / "o"))


M = {"4.3": "/usr/bin/make", "4.4.1": str(jp.client("make"))}
for style in ("fifo", "fd"):
    for order in (("4.3", "4.4.1"), ("4.4.1", "4.3")):
        with tempfile.TemporaryDirectory() as n:
            t = pathlib.Path(n)
            c = cap(t, style=style)
            got = []
            for i, v in enumerate(order):
                d = c.run("env", ss.tool_dir(t / f"b{i}", {"make": M[v]}), "/buildstream-build", JOBS="-j4")
                f = [l for l in d.stdout.splitlines() if l.startswith("MAKEFLAGS=")]
                got.append("path" if f and "fifo:" in f[0] else "pair" if f else f"none rc{d.returncode}")
            c.close()
            print(
                style, "make", *order, "-> handed", got, "rows", [r.get("sandbox_make") for r in rows(c, t)], flush=True
            )
for comp in ({"CARGO_BUILD_JOBS": "1"}, {"CARGO_BUILD_JOBS": "1", "MAXJOBS": "4"}, {"CARGO_BUILD_JOBS": "4"}):
    with tempfile.TemporaryDirectory() as n:
        t = pathlib.Path(n)
        ws = t / "ws"
        ws.mkdir()
        cg._workspace(ws)
        log = t / "l"
        log.write_text("")
        w = t / "w"
        w.write_text(cg.WRAPPER)
        w.chmod(0o755)
        c = cap(t, tokens=3, kinds={"p.bst": "cargo"})
        d = c.run(
            f"cd {ws}; cargo build --offline --workspace",
            ss.tool_dir(t / "b", {"cargo": shutil.which("cargo"), "rustc": shutil.which("rustc"), "make": M["4.4.1"]}),
            "/buildstream/p/p.bst",
            RUSTC_WRAPPER=str(w),
            WIDTHS_LOG=str(log),
            CARGO_HOME=str(t / "h"),
            HOME=str(t),
            RUSTUP_HOME="/root/.rustup",
            **comp,
        )
        print(
            "cargo",
            comp,
            "rc",
            d.returncode,
            "rustc at once",
            jp.peak(log)[0],
            "home",
            c.close(),
            "of 3",
            rows(c, t)[0]["decision"],
            flush=True,
        )
        if d.returncode:
            print(d.stderr[-600:])
