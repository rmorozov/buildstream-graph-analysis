"""replace_mode.py, from the repository's root: UX-3184's table, the bwrap shim over a real bwrap and the host's make."""

import os
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path.cwd()
SHIM = f"import sys; sys.path.insert(0, {str(REPO)!r}); from tools.native_trace import bwrap_shim; sys.exit(bwrap_shim.main())"
for mode in ("augment", "replace"):
    for auth in ("fifo", "fd"):
        for name, value in (("MAXJOBS", "4"), ("JOBS", "-j4")):
            with tempfile.TemporaryDirectory() as top, tempfile.TemporaryDirectory() as empty:
                os.mkdir(f"{top}/bind")
                fifo = f"{top}/bind/js.fifo"
                os.mkfifo(fifo)
                held = os.open(fifo, os.O_RDWR)
                os.write(held, b"+++")
                pathlib.Path(top, "Makefile").write_text('all:\n\t@echo "flags=$$MAKEFLAGS"\n')
                env = {
                    **os.environ,
                    "BST_TRACE_BIND_SRC": f"{top}/bind",
                    "BST_TRACE_BIND_DST": "/tmp/bgt",
                    "BST_TRACE_PRELOAD_SO": "",
                    "BST_TRACE_LOG_DST": "/tmp/bgt/l",
                    "BST_TRACE_JOBSERVER": fifo,
                    "BST_TRACE_JOBSERVER_AUTH": auth,
                    "BST_TRACE_PROJECT_MAX_JOBS": "4",
                    "BST_TRACE_REAL_BWRAP": "/usr/bin/bwrap",
                    "BST_TRACE_WRAPPER_DIR": str(REPO / "tools/jobserver/client/wrappers"),
                    "BST_TRACE_WRAPPER_DIR_OVERRIDE": empty,
                    "BST_TRACE_WRAPPER_MODE": mode,
                }
                argv = ["--bind", "/", "/", "--tmpfs", "/tmp", "--dev", "/dev", "--proc", "/proc", "--chdir", "/tmp/w"]
                argv += ["--bind", top, "/tmp/w", "--setenv", name, value, "make", "-f", "/tmp/w/Makefile"]
                ran = subprocess.run([sys.executable, "-c", SHIM, *argv], env=env, capture_output=True, text=True)
                os.close(held)
                print(
                    f"{mode:9}{auth:6}{name}={value:4} rc {ran.returncode}  {(ran.stdout + ran.stderr).strip()[-110:]}"
                )
