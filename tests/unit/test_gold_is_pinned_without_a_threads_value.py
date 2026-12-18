"""UX-1487 (PR #361): gold's `--threads` is a boolean, so `--threads=1` is a
usage error. The wrapper pins gold with `--no-threads` when serial and
`--threads` and every phase's `--thread-count*=W` when pooled, last, so a
recipe's own gold width loses (codex on PR #361: none is dropped). The link
tests run the pinned binutils 2.44 `ld.gold` (UX-1480); strace counts its threads.
"""

import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
START = 'void _start(void){ asm volatile("mov $60,%eax\\n mov $7,%edi\\n syscall"); }\n'

pytestmark = [
    pytest.mark.skipif(not (shutil.which("cc") or shutil.which("gcc")), reason="no C compiler on PATH"),
    pytest.mark.timeout(240),
]


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=200, **kw)


def _stage(tmp_path):
    """An object to link, and a `bin/ld.gold` that logs its argv then runs the real gold."""
    src = tmp_path / "a.c"
    src.write_text(START)
    done = _run([shutil.which("cc") or "gcc", "-c", "-ffreestanding", str(src), "-o", str(tmp_path / "a.o")])
    assert done.returncode == 0, done.stderr
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    argv = tmp_path / "argv.log"
    shim, gold = bin_dir / "ld.gold", jobserver_peak.client("ld.gold")
    shim.write_text(
        f'#!/bin/sh\ncase "$1" in --help|--version) exec "{gold}" "$@" ;; esac\necho "$*" >> "{argv}"\nexec "{gold}" "$@"\n'
    )
    shim.chmod(0o755)
    return bin_dir, argv


def _serial_env(bin_dir):
    return {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": "-j1"}


def test_a_real_gold_link_under_make_j1_links(tmp_path):
    bin_dir, argv = _stage(tmp_path)
    done = _run(["ld.gold", "-o", "out", "-e", "_start", "a.o"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "out").is_file()
    assert argv.read_text().split("\n")[:-1] == ["-o out -e _start a.o --no-threads"]
    assert _run([str(tmp_path / "out")]).returncode == 7


STRACE = shutil.which("strace") is not None and _run(["strace", "-o", "/dev/null", "true"]).returncode == 0


def _clones(log):
    """The `CLONE_THREAD` clones that returned a thread (`-z`) in a process whose last exec ran gold: gold 2.44 calls
    `pthread_create` W-1 times at W, and a clone3 refused or restarted is no thread, nor another process's."""
    gold, lines = set(), []
    for line in log.read_text().splitlines():
        pid = line.split(maxsplit=1)[0]
        if " execve(" in line:
            (gold.add if '/bin/ld.gold"' in line else gold.discard)(pid)
        elif "CLONE_THREAD" in line and pid in gold:
            lines.append(line)
    return lines


def _threads(tmp_path, cmd, env, inject=()):
    """The threads gold starts under `cmd`, its effective width less one; None with no working strace, where the
    argv assertions still run."""
    log = tmp_path / "strace.log"
    trace = ["strace", "-f", "-qq", "-z", "-s", "4096", "-e", "trace=clone,clone3,execve", *inject, "-o", str(log)]
    done = _run([*(trace if STRACE else []), *cmd], cwd=tmp_path, env=env)
    assert done.returncode == 0, done.stderr
    return len(_clones(log)) if STRACE else None


def test_a_refused_clone3_is_not_a_thread(tmp_path):
    """glibc retries a clone3 refused with ENOSYS as clone: two `CLONE_THREAD` lines, one thread; and a thread
    another process in the tree starts is not gold's."""
    if not STRACE:
        return
    _stage(tmp_path)
    cmd = [str(jobserver_peak.client("ld.gold")), "--threads", "--thread-count=3", "-o", "out", "-e", "_start", "a.o"]
    other = [sys.executable, "-c", "import threading; t = threading.Thread(target=int); t.start(); t.join()"]
    both = ["sh", "-c", f"{shlex.join(cmd)} && {shlex.join(other)}"]
    assert _threads(tmp_path, both, jobserver_peak.clean_env([])) == 2
    refused = ("-e", "inject=clone3:error=ENOSYS")
    assert _threads(tmp_path, cmd, jobserver_peak.clean_env([]), refused) == 2
    raw = ["strace", "-f", "-qq", "-e", "trace=clone,clone3", *refused, "-o", "raw.log", *cmd]
    assert _run(raw, cwd=tmp_path).returncode == 0
    assert (tmp_path / "raw.log").read_text().count("CLONE_THREAD") == 3, "the injection no longer reaches clone3"


# Each starts 7 threads bare on one object (gold 1.16, binutils 2.44); a phase's count beats `--thread-count`.
WIDE = ["--threads --thread-count=8", "--threads --thread-count=2 --thread-count-initial=8"]


@pytest.mark.parametrize("given", ["--threads", "--no-threads", "--thread-count=64", "--thread-count 64", *WIDE])
def test_a_recipes_own_gold_width_does_not_beat_the_serial_pin(tmp_path, given):
    """Codex on PR #361: the recipe's width stays (a word dropped as one may be an operand); gold's last wins."""
    bin_dir, argv = _stage(tmp_path)
    cmd = ["ld.gold", *given.split(), "-o", "out", "-e", "_start", "a.o"]
    assert _threads(tmp_path, cmd, _serial_env(bin_dir)) in (0, None)
    assert argv.read_text().split("\n")[:-1] == [f"{given} -o out -e _start a.o --no-threads"]
    if given in WIDE and STRACE:
        bare = {**jobserver_peak.clean_env([bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": "-j1"}
        assert _threads(tmp_path, cmd, bare) == 7, "bare gold must thread, or the case shows no pin"


def _pooled_gold(where, dirs, recipe):
    """make 4.4 -j3 on a pipe runs `recipe` in `where`; returns the threads started."""
    (where / "Makefile").write_text(f"all:\n\t+{recipe}\n")
    make = str(jobserver_peak.client("make"))
    return _threads(where, [make, "-j3", "--jobserver-style=pipe", "-C", str(where)], jobserver_peak.clean_env(dirs))


POOLED = "--thread-count 64 --threads --thread-count-initial=8 --thread-count-middle=8 -o out -e _start a.o"
PHASES = "--thread-count={w} --thread-count-initial={w} --thread-count-middle={w} --thread-count-final={w}"


def test_a_real_gold_link_in_a_pool_never_gets_threads_equals_n(tmp_path):
    """make 4.4 -j3 on a pipe: gold gets `--threads` and every phase's count at W (or `--no-threads` at W=1) last,
    since a recipe's `--thread-count-initial` beats a later `--thread-count`; the bare recipe starts 63 threads."""
    bin_dir, argv = _stage(tmp_path)
    threads = _pooled_gold(tmp_path, [WRAPPERS, bin_dir], f"ld.gold {POOLED}")
    assert (tmp_path / "out").is_file()
    (line,) = argv.read_text().split("\n")[:-1]
    ours = {f"{POOLED} --no-threads": 1} | {f"{POOLED} --threads {PHASES.format(w=w)}": w for w in (2, 3)}
    assert line in ours, line
    assert "--threads=" not in line
    if not STRACE:
        return
    assert threads <= ours[line] - 1, f"{threads} threads at width {ours[line]}: {_clones(tmp_path / 'strace.log')}"
    bare = tmp_path / "bare"
    bare.mkdir()
    (bare / "a.o").write_bytes((tmp_path / "a.o").read_bytes())
    (bare / "ld.gold").symlink_to(jobserver_peak.client("ld.gold"))
    assert _pooled_gold(bare, [bare], f"ld.gold {POOLED}") >= 7, "bare gold must thread, or the case shows no pin"


def test_a_real_gold_link_past_a_double_dash_keeps_its_width_an_option(tmp_path):
    """Past `--` gold reads only files (UX-1487 review 2): the width goes before it, or gold opens `--no-threads`."""
    bin_dir, argv = _stage(tmp_path)
    done = _run(["ld.gold", "-o", "out", "-e", "_start", "--", "a.o"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert argv.read_text().split("\n")[:-1] == ["-o out -e _start --no-threads -- a.o"]
    assert _run([str(tmp_path / "out")]).returncode == 7


@pytest.mark.parametrize("name", ["--threads=8", "--no-threads", "--thread-count", "--version", "--help"])
def test_a_file_named_like_a_width_past_a_double_dash_is_linked(tmp_path, name):
    """Review 3: past `--` gold reads only files, so the wrapper must not drop one named like its option;
    review 4: nor read one named like a probe as a probe (a linker is never exempt: a probe ignores a width)."""
    bin_dir, argv = _stage(tmp_path)
    (tmp_path / "a.o").rename(tmp_path / name)
    done = _run(["ld.gold", "-o", "out", "-e", "_start", "--", name], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert argv.read_text().split("\n")[:-1] == [f"-o out -e _start --no-threads -- {name}"]
    assert _run([str(tmp_path / "out")]).returncode == 7


LLVMGOLD = "no clang, strace, ld.gold or matching LLVMgold.so on the host"


def _llvmgold():
    """The host LLVMgold matching the host clang's major (bitcode reads forward only), or None. Host gold loads it:
    the pinned gold's loader cannot reach the host's `libffi.so.8`."""
    if not (shutil.which("clang") and shutil.which("strace") and shutil.which("ld.gold")):
        return None
    major = _run(["clang", "-dumpversion"]).stdout.split(".")[0]
    plugin = Path(f"/usr/lib/llvm-{major}/lib/LLVMgold.so")
    return plugin if plugin.is_file() and _run(["strace", "-o", "/dev/null", "true"]).returncode == 0 else None


def _backend_threads(tmp_path, env):
    """Threads (`CLONE_THREAD`) a ThinLTO link of five modules starts, with `-plugin-opt=jobs=4` in an @rsp."""
    log = tmp_path / "strace.log"
    argv = ["ld.gold", "-plugin", str(_llvmgold()), "@opts.rsp", "m1.o", "m2.o", "m3.o", "m4.o", "main.o", "-o", "out"]
    done = _run(["strace", "-f", "-qq", "-e", "trace=clone,clone3", "-o", str(log), *argv], cwd=tmp_path, env=env)
    assert done.returncode == 0, done.stderr
    return log.read_text().count("CLONE_THREAD")


@pytest.mark.skipif(_llvmgold() is None, reason=LLVMGOLD)
def test_llvmgold_takes_the_serial_width_over_a_response_files_jobs(tmp_path):
    """Review 4: LLVMgold's last `jobs=` wins (gold-plugin.cpp, the same 18.1.3 to 22.1.8); the wrapper's goes last."""
    for i in range(1, 5):
        (tmp_path / f"m{i}.c").write_text(f"int f{i}(int x){{return x*{i};}}\n")
    (tmp_path / "main.c").write_text("int f1(int);int f2(int);int f3(int);int f4(int);\n" + START)
    for name in ("m1", "m2", "m3", "m4", "main"):
        done = _run(["clang", "-flto=thin", "-O2", "-c", f"{name}.c", "-o", f"{name}.o"], cwd=tmp_path)
        assert done.returncode == 0, done.stderr
    (tmp_path / "opts.rsp").write_text("-plugin-opt=jobs=4\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ld.gold").symlink_to(shutil.which("ld.gold"))
    bare = _backend_threads(tmp_path, {**jobserver_peak.clean_env([bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""})
    assert bare > 1, f"bare LLVMgold ran {bare} backend thread(s): the case cannot show a missing pin"
    assert _backend_threads(tmp_path, _serial_env(bin_dir)) == 1
