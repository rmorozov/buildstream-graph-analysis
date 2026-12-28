"""The shim over a stand-in bwrap: no namespaces, the sandbox's own environment and command, the bind at its host path.
For what an auth does to a real tool where the CI host has no bwrap (UX-3064, UX-3184)."""

import json
import os
import pathlib
import shutil
import subprocess
import sys

from tests import jobserver_peak

BWRAP = """#!{python}
import os, sys
sys.path.insert(0, {repo!r})
from tools.native_trace.bwrap_shim import split_bwrap_args
opts, cmd = split_bwrap_args(sys.argv[1:])
env = {{}}
for at, word in enumerate(opts):
    if word == "--setenv":
        env[opts[at + 1]] = opts[at + 2]
    elif word == "--unsetenv":
        env.pop(opts[at + 1], None)
    elif word in ("--bind", "--ro-bind") and not os.path.lexists(opts[at + 2]):
        os.symlink(opts[at + 1], opts[at + 2])  # a mount under the bind: the wrapper directories
sys.stdout.flush()
try:
    os.execvpe(cmd[0], cmd, env)
except FileNotFoundError:
    os._exit(127)
"""
SHIM = "import sys; sys.path.insert(0, {!r}); from tools.native_trace import bwrap_shim; sys.exit(bwrap_shim.main())"
COREUTILS = "sh env cat date sleep echo mkdir rm readlink grep sed head tr dirname basename uname od gcc cc ld as"


def tool_dir(where, tools):
    """A PATH of its own: the few host tools a wrapper and a recipe need, and `tools` as `{name: path}`."""
    where = pathlib.Path(where)
    where.mkdir(parents=True)
    for name in COREUTILS.split():
        found = shutil.which(name)
        if found:
            (where / name).symlink_to(found)
    for name, path in tools.items():
        (where / name).symlink_to(path)
    return where


class Capture:
    """One capture's bind, FIFO and shim environment, `tokens` in the pool beside the sandbox's own slot."""

    def __init__(self, top, tokens=1, style="fifo", kinds=None, **env):
        self.bind = pathlib.Path(top) / "bind"
        self.bind.mkdir(parents=True)
        self.fifo = self.bind / "js.fifo"
        os.mkfifo(self.fifo)
        self.held = os.open(self.fifo, os.O_RDWR | os.O_NONBLOCK)
        os.write(self.held, b"+" * tokens)
        real = self.bind / "bwrap"
        real.write_text(BWRAP.format(python=sys.executable, repo=str(jobserver_peak.REPO)))
        real.chmod(0o755)
        (self.bind / "kinds.json").write_text(json.dumps(kinds or {}))
        self.decisions = self.bind / "decisions.jsonl"
        outer = {name: value for name, value in os.environ.items() if not name.startswith(("BST_TRACE_", "BGA_"))}
        self.env = {
            **outer,
            "BST_TRACE_REAL_BWRAP": str(real),
            "BST_TRACE_BIND_SRC": str(self.bind),
            "BST_TRACE_BIND_DST": str(self.bind),
            "BST_TRACE_PRELOAD_SO": "",
            "BST_TRACE_LOG_DST": str(self.bind / "trace.log"),
            "BST_TRACE_JOBSERVER": str(self.fifo),
            "BST_TRACE_JOBSERVER_AUTH": style,
            "BST_TRACE_JOBSERVER_AUTH_REQUESTED": "auto",
            "BST_TRACE_JOBSERVER_DECISIONS": str(self.decisions),
            "BST_TRACE_PROJECT_MAX_JOBS": "4",
            "BST_TRACE_ELEMENT_KINDS": str(self.bind / "kinds.json"),
            "BST_TRACE_WRAPPER_DIR": str(jobserver_peak.WRAPPERS),
            **env,
        }

    def run(self, command, path, root="/buildstream/p/p.bst", timeout=60, **composed):
        """`sh -c command` as BuildStream batches it, in the sandbox of the element at `root`."""
        words = ["--dir", root]
        for name, value in {"PATH": str(path), **composed}.items():
            words += ["--setenv", name, value]
        argv = [sys.executable, "-c", SHIM.format(str(jobserver_peak.REPO)), *words]
        batch = f"(set -ex; sh -c -e '{command}\n') || exit 1"
        return subprocess.run(
            [*argv, "sh", "-c", "-e", batch], env=self.env, capture_output=True, text=True, timeout=timeout
        )

    def policies(self):
        rows = [json.loads(line) for line in self.decisions.read_text().splitlines() if line.strip()]
        return [row["policy"] for row in rows]

    def close(self):
        """The tokens in the pool at the end; the pool is gone after it."""
        try:
            return len(os.read(self.held, 4096))
        except BlockingIOError:
            return 0
        finally:
            os.close(self.held)
