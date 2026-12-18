"""UX-1522: clang 22's driver reads no jobserver. Under make 4.4's `fifo:` pool a compile
calls `--offload-jobs=jobserver` unused; on an offload link the driver hands it to
clang-linker-wrapper as `--wrapper-jobs=jobserver` and to nothing else (LLVM's Jobserver.cpp
runs there, for device links only); `-flto-jobs=jobserver` is refused, and `-flto=jobserver`
is GCC's spelling for full LTO. Canary: it reds when a pin's driver takes the pool itself,
and the row to revisit is UX-1522. A compile is one job, so make's own slots bound it.
"""

import shutil
import subprocess

import pytest

from tests import jobserver_peak
from tools.bst_native_build_tracer import _HOOK_C

pytestmark = pytest.mark.timeout(180)
SOURCE = "int f(int x) { return x + 1; }\n"
CLANG = "-clang-22.1.8/"
UNUSED = "argument unused during compilation: '--offload-jobs=jobserver'"


def _clang(tmp_path, *argv, env=None):
    (tmp_path / "m.c").write_text(SOURCE)
    cmd = [jobserver_peak.client("clang"), *argv]
    return subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)


def _opens_by_pid(trace):
    """{pid: (every START cmd, every path its OPENS blocks name)} from the hook's log."""
    seen, lines = {}, trace.splitlines()
    for i, line in enumerate(lines):
        head = line.split(" ", 2)
        if head[0] in ("START", "OPENS"):
            cmds, paths = seen.setdefault(head[1].removeprefix("pid="), ([], set()))
            if head[0] == "START":
                cmds.append(line.split(" cmd=", 1)[-1])
            else:
                unique = int(line.split(" unique=")[1].split()[0])
                paths.update(lines[i + 1 : i + 1 + unique])
    return seen


def test_a_compile_in_a_fifo_pool_never_opens_the_fifo(tmp_path):
    """Run under the LD_PRELOAD hook's open recording: no clang pid opens make 4.4's `fifo:` path."""
    hook, log = tmp_path / "hook.so", tmp_path / "trace.log"
    cc = shutil.which("cc") or shutil.which("gcc")
    assert cc, "no C compiler to build the hook"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), _HOOK_C, "-ldl"], check=True)
    clang = jobserver_peak.client("clang")
    recipe = f'echo "$$MAKEFLAGS" > flags; {clang} --offload-jobs=jobserver -ffreestanding -c m.c -o m.o 2> err'
    (tmp_path / "m.c").write_text(SOURCE)
    (tmp_path / "Makefile").write_text(f"all:\n\t+{recipe}\n")
    env = {**jobserver_peak.clean_env([]), "LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(log)}
    env.update(BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="clang.bst")
    make = [jobserver_peak.client("make"), "-j3", "--jobserver-style=fifo", "-C", str(tmp_path)]
    done = subprocess.run(make, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and (tmp_path / "m.o").exists(), done.stderr
    assert UNUSED in (tmp_path / "err").read_text()
    fifo = (tmp_path / "flags").read_text().split("jobserver-auth=fifo:")[1].split()[0]
    clangs = {
        pid: paths for pid, (cmds, paths) in _opens_by_pid(log.read_text()).items() if any(CLANG in c for c in cmds)
    }
    assert any(str(tmp_path / "m.c") in paths for paths in clangs.values()), "the hook saw no clang open m.c"
    joined = sorted(pid for pid, paths in clangs.items() if fifo in paths)
    assert not joined, f"clang pid(s) {joined} opened the pool's fifo {fifo}: clang joined the pool - revisit UX-1522"


def test_only_the_linker_wrapper_is_handed_the_jobserver(tmp_path):
    hip = ["-###", "--offload-jobs=jobserver", "-x", "hip", "--offload-arch=gfx906", "--offload-new-driver"]
    done = _clang(tmp_path, *hip, "-nogpulib", "-nogpuinc", "m.c")
    jobs = [line for line in done.stderr.splitlines() if "jobserver" in line]
    assert jobs, done.stderr
    assert all(line.lstrip().startswith('"clang-linker-wrapper"') for line in jobs), jobs
    assert all(line.rstrip().endswith('"--wrapper-jobs=jobserver"') for line in jobs), jobs


def test_the_lto_spellings_reach_no_jobserver(tmp_path):
    refused = _clang(tmp_path, "-###", "-flto=thin", "-flto-jobs=jobserver", "-fuse-ld=lld", "m.c")
    assert "invalid integral value 'jobserver' in '-flto-jobs=jobserver'" in refused.stderr, refused.stderr
    full = _clang(tmp_path, "-###", "-flto=jobserver", "-c", "m.c")
    assert '"-flto=full"' in full.stderr and "jobserver" not in full.stderr.replace("-flto=jobserver", ""), full.stderr
