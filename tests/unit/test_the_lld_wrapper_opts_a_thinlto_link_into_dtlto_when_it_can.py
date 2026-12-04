"""UX-1652: under `BST_TRACE_JOBSERVER_LTO=dtlto` the `ld.lld` wrapper adds `--thinlto-distributor=$BGA_TOKEN
--thinlto-distributor-arg=dtlto --thinlto-distributor-arg=--slots=<width>` to the exec line lld receives, and a
`--thinlto-remote-compiler=` when a `clang` beside lld reports lld's version - only for an ELF lld that names the
flag, with no distributor of its own on the line. Anything else, and the default `pin`, execs as before.
"""

import os
import pathlib
import subprocess

import pytest

from tests import jobserver_peak

pytestmark = pytest.mark.timeout(120)
WRAPPERS = jobserver_peak.WRAPPERS
HOLD_S = 3
SCRUB = (
    "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "BST_TRACE_WRAPPER_CAP", "BST_TRACE_JOBSERVER_LTO",
    "BGA_WRAPPER_TOOL", "BGA_WRAPPER_FORK", "BGA_WRAPPER_DEPTH", "BGA_TOKEN_GRANT",
)  # fmt: skip


def _farm(tmp_path, lld_version="22.1.8", flag=True, clang_version="22.1.8", names=("ld.lld", "lld", "lld-link")):
    """A directory holding a logging lld (every name in `names`) that reports `lld_version`, and a clang."""
    farm = tmp_path / "farm"
    farm.mkdir()
    log = tmp_path / "argv"
    helptext = "  --thinlto-distributor=<value>\n" if flag else "  --thinlto-jobs=<value>\n"
    for name in names:
        script = farm / name
        script.write_text(
            "#!/bin/sh\n"
            f'case "$1" in --help) printf "{helptext}"; exit 0 ;; --version) echo "Ubuntu LLD {lld_version} (compatible'
            f' with GNU linkers)"; exit 0 ;; esac\nprintf "%s\\n" "$@" > "{log}"\n'
        )
        script.chmod(0o755)
    if clang_version:
        clang = farm / "clang"
        clang.write_text(f'#!/bin/sh\necho "Ubuntu clang version {clang_version} (1ubuntu1)"\n')
        clang.chmod(0o755)
    return farm, log


def _env(farm, extra):
    env = {**os.environ, "PATH": f"{farm}{os.pathsep}{os.environ['PATH']}", "BGA_WRAPPER_ACQUIRE_MS": "2000"}
    for name in SCRUB:
        env.pop(name, None)
    env.update(extra)
    return env


def _link(tmp_path, args, *, tool="ld.lld", lto="dtlto", pool=True, **farm_args):
    """Run `sh wrappers/<tool> args` on a pool of 3 tokens at cap 3 (width 4): (the argv lld got, stderr)."""
    farm, log = _farm(tmp_path, **farm_args)
    extra = {"BST_TRACE_JOBSERVER_LTO": lto} if lto else {}
    fd = None
    if not pool:
        extra.update(MAKELEVEL="1", MAKEFLAGS="w")  # a make -j1 sets no auth: width 1, no token to take
    if pool:
        path = tmp_path / "pool"
        os.mkfifo(path)
        fd = os.open(path, os.O_RDWR)
        os.write(fd, b"+++")
        os.set_inheritable(fd, True)
        extra.update(MAKEFLAGS=f"--jobserver-auth={fd},{fd}", BST_TRACE_WRAPPER_CAP="3")
    try:
        proc = subprocess.run(
            ["sh", str(WRAPPERS / tool), *args], env=_env(farm, extra), pass_fds=(fd,) if pool else (),
            capture_output=True, text=True, timeout=30,
        )  # fmt: skip
    finally:
        if fd is not None:
            os.close(fd)
    assert proc.returncode == 0, proc.stderr
    return log.read_text().splitlines(), proc.stderr, farm


PIN = ["--threads=4", "--thinlto-jobs=4"]


def _dtlto(farm, remote=True):
    token = os.environ["BGA_TOKEN"]
    flags = [f"--thinlto-distributor={token}", "--thinlto-distributor-arg=dtlto", "--thinlto-distributor-arg=--slots=4"]
    return flags + ([f"--thinlto-remote-compiler={farm}/clang"] if remote else [])


LINK = ["-shared", "-o", "out.so", "a.o"]


def test_a_matching_clang_opts_in_and_the_pin_stays_for_lld_own_phases(tmp_path):
    argv, err, farm = _link(tmp_path, LINK)
    assert argv == LINK + _dtlto(farm) + PIN, argv
    assert err == ""


@pytest.mark.parametrize("lto", ["pin", None, "bogus"])
def test_pin_is_the_default_and_leaves_the_exec_line_as_today(tmp_path, lto):
    argv, _, _ = _link(tmp_path, LINK, lto=lto)
    assert argv == LINK + PIN


def test_an_lld_that_names_no_distributor_keeps_the_pin_and_says_why(tmp_path):
    argv, err, _ = _link(tmp_path, LINK, lld_version="20.1.8", flag=False)
    assert argv == LINK + PIN
    assert "DTLTO not used" in err and "--thinlto-distributor=" in err, err


@pytest.mark.parametrize("beside", ["18.1.3", "22.1.7", None])
def test_no_clang_of_lld_own_version_keeps_the_pin_and_says_why(tmp_path, beside):
    argv, err, _ = _link(tmp_path, LINK, clang_version=beside)
    assert argv == LINK + PIN
    assert "DTLTO not used" in err and "no clang 22.1.8 beside" in err, err


@pytest.mark.parametrize("how", ["joined", "single dash", "split", "rsp"])
def test_a_distributor_of_the_users_own_wins_and_the_wrapper_steps_aside(tmp_path, how):
    own = {
        "joined": ["--thinlto-distributor=/x/d"],
        "single dash": ["-thinlto-distributor=/x/d"],
        "split": ["--thinlto-distributor", "/x/d"],
        "rsp": [f"@{tmp_path}/opts.rsp"],
    }[how]
    (tmp_path / "opts.rsp").write_text("--thinlto-distributor=/x/d --thinlto-distributor-arg=py\n")
    argv, _, _ = _link(tmp_path, LINK + own)
    assert argv == LINK + own + PIN


def test_a_remote_compiler_on_the_line_is_used_and_not_added_twice(tmp_path):
    own = ["--thinlto-remote-compiler=/x/clang"]
    argv, err, farm = _link(tmp_path, LINK + own, clang_version=None)
    assert argv == LINK + own + _dtlto(farm, remote=False) + PIN
    assert err == ""


def test_the_flavor_decides_gnu_opts_in_and_coff_does_not(tmp_path):
    gnu, _, farm = _link(tmp_path, ["-flavor", "gnu", *LINK], tool="lld")
    assert gnu == ["-flavor", "gnu", *LINK] + _dtlto(farm) + PIN
    for n, (tool, args) in enumerate([("lld", ["-flavor", "link"]), ("lld-link", [])]):
        sub = tmp_path / f"coff{n}"
        sub.mkdir()
        coff, _, _ = _link(sub, [*args, "/out:a.exe", "a.obj"], tool=tool)
        assert coff == [*args, "/out:a.exe", "a.obj", "/threads:4", "/opt:lldltojobs=4"]


def test_a_serial_make_holds_no_tokens_and_the_distributor_is_not_added(tmp_path):
    argv, _, _ = _link(tmp_path, LINK, pool=False)
    assert argv == LINK + ["--threads=1", "--thinlto-jobs=1"]


def _compile(tmp_path, clang, env, lto, name="m", functions=30):
    body = "".join(
        f"unsigned {name}_f{i}(unsigned x) {{ unsigned a = x; for (int k = 0; k < 64; k++) a = a * {i + 3}u ^ (a >> 3);"
        f" return a + (x ? {name}_f{(i + 1) % functions}(x - 1) : 0); }}\n"
        for i in range(functions)
    )
    decls = "".join(f"unsigned {name}_f{i}(unsigned);\n" for i in range(functions))
    (tmp_path / f"{name}.c").write_text(
        decls + body + f"unsigned {name}_entry(unsigned x) {{ return {name}_f0(x); }}\n"
    )
    flags = ["-flto=thin"] if lto else []
    subprocess.run([clang, "-O2", *flags, "-fPIC", "-c", f"{name}.c"], cwd=tmp_path, env=env, check=True)
    return f"{name}.o"


def _real_farm(tmp_path, lld, clang):
    """A farm whose `ld.lld` logs its exec line then runs pinned lld 22, and whose `clang` logs each backend."""
    farm = tmp_path / "farm"
    farm.mkdir()
    argv, backends = tmp_path / "argv", tmp_path / "backends.log"
    (farm / "ld.lld").write_text(
        f'#!/bin/sh\ncase "$1" in --help|--version) ;; *) printf "%s\\n" "$@" > "{argv}" ;; esac\nexec "{lld}" "$@"\n'
    )
    (farm / "clang").write_text(
        f'#!/bin/sh\ncase "$1" in --version) exec "{clang}" "$@" ;; esac\n'
        f'echo "$(date +%s.%N) +1" >> "{backends}"; "{clang}" "$@"; rc=$?\necho "$(date +%s.%N) -1" >> "{backends}"\nexit $rc\n'
    )
    for name in ("ld.lld", "clang"):
        (farm / name).chmod(0o755)
    return farm, argv, backends


def test_a_real_thinlto_link_keeps_the_summed_width_at_four_and_matches_in_process(tmp_path):
    clang, lld, make = (jobserver_peak.client(tool) for tool in ("clang", "ld.lld", "make"))
    env = {
        **os.environ,
        "CLANG_SPAWN_CC1": "0",
    }  # the pinned clang runs through its loader: a spawned -cc1 is not clang
    objs = [_compile(tmp_path, clang, env, True, f"m{n}") for n in range(6)]
    farm, argv, backends = _real_farm(tmp_path, lld, clang)
    sleepers = tmp_path / "sleepers.log"
    (tmp_path / "Makefile").write_text(
        "all: s1 s2 out.so\n"
        f"s1 s2:\n\techo \"$$(date +%s.%N) +1\" >> {sleepers}; sleep {HOLD_S}; echo \"$$(date +%s.%N) -1\" >> {sleepers}\n"
        f"out.so:\n\t+sh {WRAPPERS}/ld.lld -shared -o $@ {' '.join(objs)}\n"
        ".PHONY: all s1 s2 out.so\n"
    )
    run_env = jobserver_peak.clean_env([farm])
    run_env.update(CLANG_SPAWN_CC1="0", BST_TRACE_JOBSERVER_LTO="dtlto")
    cmd = [make, "-j4", "--jobserver-style=fifo", "-C", str(tmp_path)]
    proc = subprocess.run(cmd, env=run_env, capture_output=True, text=True, timeout=100)
    assert proc.returncode == 0, proc.stderr
    subprocess.run([lld, "--thinlto-jobs=1", "-shared", "-o", "inproc.so", *objs], cwd=tmp_path, check=True)
    lines = argv.read_text().splitlines()
    assert "--thinlto-distributor-arg=--slots=2" in lines, lines
    assert lines[-2:] == ["--threads=2", "--thinlto-jobs=2"], lines
    both = tmp_path / "both.log"
    both.write_text(sleepers.read_text() + backends.read_text())
    top, _, balance = jobserver_peak.peak(both)
    assert balance == 0
    assert top <= 4, f"{top} running at once (two sleepers and the link's backends) on make -j4's 4"
    beside, _, _ = jobserver_peak.peak(backends)
    assert beside == 2, f"{beside} backends at once: the wrapper's two slots, the pool empty"
    assert len(backends.read_text().splitlines()) == 12
    assert pathlib.Path(tmp_path / "out.so").read_bytes() == (tmp_path / "inproc.so").read_bytes()


def test_a_non_lto_link_under_the_dtlto_arm_keeps_the_pin_and_the_bytes(tmp_path):
    clang, lld = (jobserver_peak.client(tool) for tool in ("clang", "ld.lld"))
    env = {**os.environ, "CLANG_SPAWN_CC1": "0"}
    obj = _compile(tmp_path, clang, env, False)
    farm, argv, _ = _real_farm(tmp_path, lld, clang)
    out = {}
    for lto in ("pin", "dtlto"):
        path = tmp_path / "pool"
        os.mkfifo(path)
        fd = os.open(path, os.O_RDWR)
        os.write(fd, b"+++")
        os.set_inheritable(fd, True)
        try:
            run_env = _env(farm, {"MAKEFLAGS": f"--jobserver-auth={fd},{fd}", "BST_TRACE_WRAPPER_CAP": "3"})
            run_env["BST_TRACE_JOBSERVER_LTO"] = lto
            cmd = ["sh", str(WRAPPERS / "ld.lld"), "-shared", "-o", f"{lto}.so", obj]
            proc = subprocess.run(
                cmd, cwd=tmp_path, env=run_env, pass_fds=(fd,), capture_output=True, text=True, timeout=60
            )
        finally:
            os.close(fd)
            path.unlink()
        assert proc.returncode == 0, proc.stderr
        lines = argv.read_text().splitlines()
        assert lines[-2:] == ["--threads=4", "--thinlto-jobs=4"], lines
        assert any("--slots=4" in line for line in lines) == (lto == "dtlto"), lines
        out[lto] = (tmp_path / f"{lto}.so").read_bytes()
    assert out["pin"] == out["dtlto"]
