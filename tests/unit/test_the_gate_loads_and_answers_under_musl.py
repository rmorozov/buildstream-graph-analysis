"""UX-2045: the wheel's `jsgate.so` under musl 1.2.5 leaves a program its opens and answers the probe in a make.

musl answers no `dlsym` for `open64`/`openat64` and hands a constructor no arguments. The programs here are linked
against the pinned musl and run by its own loader, so no container is needed.
"""

import fcntl
import os
import platform
import shutil
import subprocess
import types

import pytest
import token_fault

from tests import jobserver_peak
from tools import compat_clients, nix_closure
from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = [
    pytest.mark.skipif(CC is None, reason="no C compiler on PATH"),
    pytest.mark.skipif(platform.machine() != "x86_64", reason="the pinned musl is x86_64's"),
    pytest.mark.timeout(120),
]
MUSL = "/nix/store/g7zpirs2wrmwpdpfhyvpj5kqd7nr8kr0-musl-1.2.5"
#: Own prototypes: the host's headers are glibc's. Named `make`, it is a GNU make to the gate's image scan.
PROGRAM = r"""
int open(const char *, int, ...), openat(int, const char *, int, ...), printf(const char *, ...);
char *dlerror(void), *getenv(const char *);
long read(int, void *, unsigned long);
static const char *volatile marks[] = {"GNU Make %s\n", "jobserver-auth"};
int main(int argc, char **argv) {
    char c = 0, d = 0;
    if (dlerror()) return 4;
    if (getenv("SHOW")) return printf("%s|%s\n", getenv("MAKEFLAGS"), argv[argc - 1]) < 0;
    if (read(open(argv[argc - 1], 0), &c, 1) != 1 || read(openat(-100, argv[argc - 1], 0), &d, 1) != 1) return 3;
    printf("read %c%c of %d words%s\n", c, d, argc, marks[1] ? "" : marks[0]);
    return 0;
}
"""


@pytest.fixture(scope="module")
def musl(tmp_path_factory):
    dest = os.path.join(compat_clients.default_dir(), "trees", os.path.basename(MUSL))
    lib = dest + MUSL + "/lib"
    os.makedirs(compat_clients.default_dir(), exist_ok=True)
    with open(os.path.join(compat_clients.default_dir(), ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not os.path.exists(lib + "/libc.so"):
            nix_closure.stage_closure(dest, [MUSL], nix_closure.default_cache_dir())
    out = tmp_path_factory.mktemp("musl")
    prebuilt.build(str(out), [CC])
    (out / "p.c").write_text(PROGRAM)
    for name in ("plain", "make"):
        crt = [f"{lib}/{part}" for part in ("crt1.o", "crti.o")]
        subprocess.run(
            [CC, "-O1", "-fno-builtin", "-fno-stack-protector", "-no-pie", "-nostdlib", "-o", str(out / name), *crt]
            + [str(out / "p.c"), f"{lib}/libc.so", f"{lib}/crtn.o", f"-Wl,-dynamic-linker,{lib}/libc.so"],
            check=True,
        )
    return types.SimpleNamespace(dir=out, preload=f"{out}/jsgate.so libdl.so.2")


def _env(musl, **extra):
    env = {k: v for k, v in jobserver_peak.clean_env([]).items() if not k.startswith("BST_TRACE_")}
    return {**env, "LD_PRELOAD": musl.preload, **extra}


def _run(argv, env):
    return subprocess.run([str(a) for a in argv], env=env, capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("name", ["plain", "make"])
def test_a_program_opens_its_files_as_it_does_without_the_gate(musl, tmp_path, name):
    (tmp_path / "f").write_text("x")
    argv = [musl.dir / name, "one", tmp_path / "f"]
    bare = _run(argv, {k: v for k, v in _env(musl).items() if k != "LD_PRELOAD"})
    assert (bare.returncode, bare.stdout) == (0, "read xx of 3 words\n"), bare
    gated = _run(argv, _env(musl))
    assert (gated.returncode, gated.stdout, gated.stderr) == (0, bare.stdout, ""), gated


@pytest.mark.parametrize("flags, answer", [(" --jobserver-auth=fifo:{}/pool", 0), ("", 1)], ids=["pool", "none"])
def test_the_probe_is_answered_where_there_is_a_pool_to_gate(musl, tmp_path, flags, answer):
    helper = token_fault.build_helper()
    assert helper, "this tree's token.c did not build"
    os.mkfifo(tmp_path / "pool")
    env = _env(musl, BGA_TOKEN=helper, MAKEFLAGS=flags.format(tmp_path))
    done = _run([helper, "gate", "make", "--", musl.dir / "make"], env)
    assert done.returncode == answer, done


def test_a_make_with_other_words_takes_the_probes_variable_for_no_probe(musl, tmp_path):
    """The words are read from cmdline here: a last word as long as the probe's, and not it, runs the make."""
    word = "f" * len("--bga-jsgate-probe")
    (tmp_path / word).write_text("y")
    r, w = os.pipe()
    env = _env(musl, BGA_JSGATE_PROBE=f"{w}:{os.getpid()}")
    argv = [str(musl.dir / "make"), "--bga-jsgate-probe", word]
    done = subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30, pass_fds=[w])
    os.close(w)
    said = os.read(r, 9)
    os.close(r)
    assert (done.returncode, done.stdout, said) == (0, "read yy of 3 words\n", b""), done


def test_the_pools_word_is_cut_from_argv_and_the_flags(musl, tmp_path):
    """UX-3783, attack 25: with no argv handed to a constructor the words are found below `environ`."""
    helper = token_fault.build_helper()
    os.mkfifo(tmp_path / "pool")
    st, auth = os.stat(tmp_path / "pool"), f"--jobserver-auth=fifo:{tmp_path}/pool"
    ours = {"BST_TRACE_JOBSERVER_POOL": f"{st.st_dev}:{st.st_ino}"}
    env = _env(musl, BGA_TOKEN=helper, SHOW="1", MAKEFLAGS=f"k {auth}", **ours)
    done = _run([musl.dir / "make", "-j3", f"MAKEFLAGS={auth} -k"], env)
    assert done.stdout == f"k |MAKEFLAGS={' ' * len(auth)} -k\n", done
