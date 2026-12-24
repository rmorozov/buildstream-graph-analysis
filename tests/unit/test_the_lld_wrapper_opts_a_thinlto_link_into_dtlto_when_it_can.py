"""UX-1652: under `BST_TRACE_JOBSERVER_LTO=dtlto` the `ld.lld` wrapper adds `--thinlto-distributor=$BGA_TOKEN
--thinlto-distributor-arg=dtlto --thinlto-distributor-arg=--slots=<width>` to the exec line lld receives, and a
`--thinlto-remote-compiler=` when a `clang` beside lld reports lld's version - only for an ELF lld that names the
flag, with no `thinlto-distributor` anywhere on the line or in its @files. Anything else, and `pin`, execs as before.
"""

import os
import pathlib
import shutil
import subprocess

import pytest

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools.native_trace import bwrap_shim

pytestmark = pytest.mark.timeout(120)
WRAPPERS = jobserver_peak.WRAPPERS
HOLD_S = 60  # the longest either side waits for the other (UX-3185)
SCRUB = (
    "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "BST_TRACE_WRAPPER_CAP", "BST_TRACE_JOBSERVER_LTO",
    "BGA_WRAPPER_TOOL", "BGA_WRAPPER_FORK", "BGA_WRAPPER_DEPTH", "BGA_TOKEN_GRANT",
)  # fmt: skip
PROBE = "for a; do last=$a; done; case \"$last\" in --help|--version) ;; *) printf '%s\\n' \"$@\" > \"{argv}\" ;; esac"


def _farm(tmp_path, lld_version="22.1.8", flag=True, clang_version="22.1.8", names=("ld.lld", "lld", "lld-link")):
    """A directory holding a logging lld (every name in `names`) that reports `lld_version`, and a clang."""
    farm = tmp_path / "farm"
    farm.mkdir()
    log = tmp_path / "argv"
    helptext = "  --thinlto-distributor=<value>\n" if flag else "  --thinlto-jobs=<value>\n"
    for name in names:
        script = farm / name
        script.write_text(
            "#!/bin/sh\n" + PROBE.format(argv=log) + "\n"
            f'case "$last" in --help) printf "{helptext}"; exit 0 ;; --version) echo "Ubuntu LLD {lld_version} (compatible'
            ' with GNU linkers)"; exit 0 ;; esac\n'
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


def _run(tmp_path, farm, args, *, tool="ld.lld", lto="dtlto", pool=True, cap="3"):
    """`sh wrappers/<tool> args` on a pool of 3 tokens at cap `cap` (width 4, or 1 with no pool): the process."""
    extra = {"BST_TRACE_JOBSERVER_LTO": lto} if lto else {}
    fd = None
    if not pool:
        extra.update(MAKELEVEL="1", MAKEFLAGS="w")  # a make -j1 sets no auth: width 1, no token to take
    else:
        path = tmp_path / "pool"
        os.mkfifo(path)
        fd = os.open(path, os.O_RDWR)
        os.write(fd, b"+++")
        os.set_inheritable(fd, True)
        extra.update(MAKEFLAGS=f"--jobserver-auth={fd},{fd}")
        if cap:
            extra["BST_TRACE_WRAPPER_CAP"] = cap
    try:
        return subprocess.run(
            ["sh", str(WRAPPERS / tool), *args], env=_env(farm, extra), pass_fds=(fd,) if pool else (),
            capture_output=True, text=True, timeout=60, cwd=tmp_path,
        )  # fmt: skip
    finally:
        if fd is not None:
            os.close(fd)
            path.unlink()


def _link(tmp_path, args, *, tool="ld.lld", lto="dtlto", pool=True, cap="3", **farm_args):
    """The argv a logging fake lld got, its stderr and its farm."""
    farm, log = _farm(tmp_path, **farm_args)
    proc = _run(tmp_path, farm, args, tool=tool, lto=lto, pool=pool, cap=cap)
    assert proc.returncode == 0, proc.stderr
    return log.read_text().splitlines(), proc.stderr, farm


PIN = ["--threads=4", "--thinlto-jobs=4"]


def _dtlto(farm, remote=True, cap=0):
    token = os.environ["BGA_TOKEN"]
    flags = [f"--thinlto-distributor={token}", "--thinlto-distributor-arg=dtlto", "--thinlto-distributor-arg=--slots=4"]
    flags += [f"--thinlto-distributor-arg=--cap={cap}"] if cap is not None else []
    return flags + ([f"--thinlto-remote-compiler={farm}/clang"] if remote else [])


LINK = ["-shared", "-o", "out.so", "a.o"]


def test_a_matching_clang_opts_in_and_the_pin_stays_for_lld_own_phases(tmp_path):
    argv, err, farm = _link(tmp_path, LINK)
    assert argv == LINK + _dtlto(farm) + PIN, argv
    assert err == ""


@pytest.mark.parametrize("cap, extra", [("3", 0), ("5", 2), ("4", 1), (None, None)])
def test_the_distributor_may_take_only_what_the_wrapper_cap_leaves_it(tmp_path, cap, extra):
    """Width 4 holds 3 tokens: a cap of 5 leaves 2, a cap of 4 leaves 1, an unset cap the distributor's own."""
    argv, _, farm = _link(tmp_path, LINK, cap=cap)
    assert argv == LINK + _dtlto(farm, cap=extra) + PIN, argv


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


DISTRIBUTOR_RSP = '"--thinlto-distributor={d}/userdist.sh" --thinlto-distributor-arg=py\n'


#: Spellings lld's GNU tokenizer reads as `--thinlto-distributor=` and a scan that tokenizes can miss (UX-1652 breaker).
HIDDEN = {
    "space path": '"@sub dir/inner.rsp"\n',
    "backslash": "--thinlto-distri\\butor={d}/userdist.sh\n",
    "quote splice": '--thinlto-"distributor"={d}/userdist.sh\n',
    "escaped path": "@we\\\\ird.rsp\n",  # lld opens `we\ird.rsp`; the stripped `weird.rsp` is a decoy
}


def _own(tmp_path, how, d="/x"):
    """The words that put a distributor of the user's own on the line, written under `tmp_path`."""
    (tmp_path / "opts.rsp").write_text(DISTRIBUTOR_RSP.replace('"', "").format(d=d))
    (tmp_path / "quoted.rsp").write_text(DISTRIBUTOR_RSP.format(d=d))
    (tmp_path / "outer.rsp").write_text(f"-O1 @{tmp_path}/quoted.rsp\n")
    (tmp_path / "quotedref.rsp").write_text(f'"@{tmp_path}/quoted.rsp"\n')
    (tmp_path / "loop.rsp").write_text(f"@{tmp_path}/loop.rsp @{tmp_path}/quoted.rsp\n")
    if how in HIDDEN:
        (tmp_path / "sub dir").mkdir()
        (tmp_path / "sub dir" / "inner.rsp").write_text(DISTRIBUTOR_RSP.format(d=d))
        (tmp_path / "we\\ird.rsp").write_text(DISTRIBUTOR_RSP.format(d=d))
        (tmp_path / "weird.rsp").write_text("-O1\n")  # Codex on #376: the stripped name opens, and is a decoy
        (tmp_path / "hidden.rsp").write_text(HIDDEN[how].format(d=d))
        return ["@hidden.rsp"]
    return {
        "joined": ["--thinlto-distributor=/x/d"],
        "single dash": ["-thinlto-distributor=/x/d"],
        "split": ["--thinlto-distributor", "/x/d"],
        "arg only": ["--thinlto-distributor-arg=--verbose"],
        "rsp": [f"@{tmp_path}/opts.rsp"],
        "quoted rsp": [f"@{tmp_path}/quoted.rsp"],
        "nested rsp": [f"@{tmp_path}/outer.rsp"],
        "nested quoted": [f"@{tmp_path}/quotedref.rsp"],
        "cycle": [f"@{tmp_path}/loop.rsp"],
    }[how]


@pytest.mark.parametrize(
    "how",
    [
        "joined",
        "single dash",
        "split",
        "arg only",
        "rsp",
        "quoted rsp",
        "nested rsp",
        "nested quoted",
        "cycle",
        *HIDDEN,
    ],
)
def test_a_distributor_of_the_users_own_wins_and_the_wrapper_steps_aside(tmp_path, how):
    own = _own(tmp_path, how)
    argv, err, _ = _link(tmp_path, LINK + own)
    assert argv == LINK + own + PIN
    why = "a backslash names another @file" if how == "escaped path" else "thinlto-distributor of its own"
    assert "DTLTO not used" in err and why in err, err


@pytest.mark.parametrize("own, missing", [("@outer.rsp", "@missing.rsp"), ("@nowhere.rsp", "@nowhere.rsp")])
def test_an_rsp_that_cannot_be_opened_keeps_the_pin_and_names_it(tmp_path, own, missing):
    (tmp_path / "outer.rsp").write_text("-O1 @missing.rsp\n")
    argv, err, _ = _link(tmp_path, [*LINK, own])
    assert argv == [*LINK, own, *PIN]
    assert f"DTLTO not used: {missing} cannot be opened" in err, err


def test_an_rsp_cycle_naming_no_distributor_is_read_once_and_opts_in(tmp_path):
    (tmp_path / "a.rsp").write_text(f"-O1 @{tmp_path}/b.rsp\n")
    (tmp_path / "b.rsp").write_text(f'"@{tmp_path}/a.rsp" @{tmp_path}/a.rsp\n')
    own = [f"@{tmp_path}/a.rsp"]
    argv, err, farm = _link(tmp_path, LINK + own)
    assert argv == LINK + own + _dtlto(farm) + PIN and err == "", (argv, err)


def test_a_remote_compiler_on_the_line_is_used_and_not_added_twice(tmp_path):
    own = ["--thinlto-remote-compiler=/x/clang"]
    argv, err, farm = _link(tmp_path, LINK + own, clang_version=None)
    assert argv == LINK + own + _dtlto(farm, remote=False) + PIN
    assert err == ""


def test_a_coff_flavor_is_never_opted_in(tmp_path):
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


def _real_farm(tmp_path, lld, clang, names=("ld.lld",)):
    """A farm whose lld names log their exec line then run pinned lld 22 (as that name), `clang` logging each backend."""
    farm = tmp_path / "farm"
    farm.mkdir()
    argv, backends = tmp_path / "argv", tmp_path / "backends.log"
    shebang, body = pathlib.Path(lld).read_text().split("\n", 1)  # the shim execs lld's loader with `--argv0 "$0"`
    for name in names:
        (farm / name).write_text(f"{shebang}\n{PROBE.format(argv=argv)}\n{body}")
    (farm / "clang").write_text(
        f'#!/bin/sh\ncase "$1" in --version) exec "{clang}" "$@" ;; esac\n'
        f'echo "$(date +%s.%N) +1" >> "{backends}"; "{clang}" "$@"; rc=$?\necho "$(date +%s.%N) -1" >> "{backends}"\nexit $rc\n'
    )
    for path in farm.iterdir():
        path.chmod(0o755)
    return farm, argv, backends


def _clang_env():
    return {
        **os.environ,
        "CLANG_SPAWN_CC1": "0",
    }  # the pinned clang runs through its loader: a spawned -cc1 is not clang


@pytest.mark.parametrize("arm", ["pinned make 4.4 fifo", "host make pipe"])
def test_a_real_thinlto_link_keeps_the_summed_width_at_four_and_matches_in_process(tmp_path, arm):
    clang, lld = (jobserver_peak.client(tool) for tool in ("clang", "ld.lld"))
    if arm == "pinned make 4.4 fifo":
        make, style = jobserver_peak.client("make"), ["--jobserver-style=fifo"]
    else:  # make 4.3 on this container and on CI's runner; a 4.4 is asked for its pipe
        make = shutil.which("make")
        version = subprocess.run([make, "--version"], capture_output=True, text=True).stdout.split()[2]
        style = ["--jobserver-style=pipe"] if tuple(map(int, version.split(".")[:2])) >= (4, 4) else []
    objs = [_compile(tmp_path, clang, _clang_env(), True, f"m{n}") for n in range(6)]
    farm, argv, backends = _real_farm(tmp_path, lld, clang)
    sleepers = tmp_path / "sleepers.log"
    # UX-3185: the link starts once both sleepers run and they end once it has: no clock decides the pool's level.
    wait = f"n=0; until {{}}; do n=$$((n+1)); [ $$n -lt {HOLD_S * 20} ] || exit 1; sleep 0.05; done"
    (tmp_path / "Makefile").write_text(
        "all: s1 s2 out.so\n"
        f"s1 s2:\n\techo \"$$(date +%s.%N) +1\" >> {sleepers}; {wait.format('[ -e linked ]')}; "
        f'echo "$$(date +%s.%N) -1" >> {sleepers}\n'
        f"out.so:\n\t+{wait.format(f'[ $$(cat {sleepers} 2>/dev/null | wc -l) -ge 2 ]')}; "
        f"sh {WRAPPERS}/ld.lld -shared -o $@ {' '.join(objs)}; rc=$$?; touch linked; exit $$rc\n"
        ".PHONY: all s1 s2 out.so\n"
    )
    run_env = jobserver_peak.clean_env([farm])
    run_env.update(CLANG_SPAWN_CC1="0", BST_TRACE_JOBSERVER_LTO="dtlto")
    proc = subprocess.run(
        [make, "-j4", *style, "-C", str(tmp_path)], env=run_env, capture_output=True, text=True, timeout=100
    )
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
    obj = _compile(tmp_path, clang, _clang_env(), False)
    farm, argv, _ = _real_farm(tmp_path, lld, clang)
    out = {}
    for lto in ("pin", "dtlto"):
        proc = _run(tmp_path, farm, ["-shared", "-o", f"{lto}.so", obj], lto=lto)
        assert proc.returncode == 0, proc.stderr
        lines = argv.read_text().splitlines()
        assert lines[-2:] == ["--threads=4", "--thinlto-jobs=4"], lines
        assert any("--slots=4" in line for line in lines) == (lto == "dtlto"), lines
        out[lto] = (tmp_path / f"{lto}.so").read_bytes()
    assert out["pin"] == out["dtlto"]


def test_a_real_lld_driver_opts_in_under_flavor_gnu_and_no_other(tmp_path):
    """`lld` with no `-flavor` prints its generic driver text: the probe must name the flavor it is asked for."""
    clang, lld = (jobserver_peak.client(tool) for tool in ("clang", "ld.lld"))
    objs = [_compile(tmp_path, clang, _clang_env(), True, f"m{n}", functions=4) for n in range(3)]
    farm, argv, _ = _real_farm(tmp_path, lld, clang, names=("ld.lld", "lld"))
    proc = _run(tmp_path, farm, ["-flavor", "gnu", "-shared", "-o", "gnu.so", *objs], tool="lld")
    assert proc.returncode == 0, proc.stderr
    lines = argv.read_text().splitlines()
    assert "--thinlto-distributor-arg=--slots=4" in lines and lines[-2:] == PIN, lines
    subprocess.run([lld, "--thinlto-jobs=1", "-shared", "-o", "inproc.so", *objs], cwd=tmp_path, check=True)
    assert (tmp_path / "gnu.so").read_bytes() == (tmp_path / "inproc.so").read_bytes()
    for flavor in ("wasm", "darwin"):
        _run(
            tmp_path, farm, ["-flavor", flavor, "-o", "x", objs[0]], tool="lld"
        )  # lld refuses the objects: the argv is read
        lines = argv.read_text().splitlines()
        assert not any("thinlto-distributor" in line for line in lines), (flavor, lines)
        assert lines[-2:] == PIN, (flavor, lines)


@pytest.mark.parametrize("how", ["quoted rsp", "nested rsp", *HIDDEN])
def test_a_real_lld_runs_the_users_distributor_from_an_rsp_not_ours(tmp_path, how):
    clang, lld = (jobserver_peak.client(tool) for tool in ("clang", "ld.lld"))
    objs = [_compile(tmp_path, clang, _clang_env(), True, f"m{n}", functions=4) for n in range(2)]
    farm, argv, backends = _real_farm(tmp_path, lld, clang)
    mine = tmp_path / "userdist.log"
    (tmp_path / "userdist.sh").write_text(f'#!/bin/sh\necho "$@" >> {mine}\nexit 7\n')
    (tmp_path / "userdist.sh").chmod(0o755)
    own = _own(tmp_path, how, d=tmp_path)
    proc = _run(tmp_path, farm, ["-shared", "-o", "x.so", *objs, *own])
    assert mine.exists(), f"the user's distributor never ran: {proc.stderr[-300:]}"
    assert proc.returncode != 0 and "dtlto" not in mine.read_text() and "--slots" not in mine.read_text()
    assert not any("--slots" in line for line in argv.read_text().splitlines())
    assert not backends.exists(), "no backend ran through our remote compiler"


def test_a_real_lld_runs_a_remote_compiler_hidden_in_an_rsp_not_ours(tmp_path):
    clang, lld = (jobserver_peak.client(tool) for tool in ("clang", "ld.lld"))
    objs = [_compile(tmp_path, clang, _clang_env(), True, f"m{n}", functions=4) for n in range(2)]
    farm, argv, backends = _real_farm(tmp_path, lld, clang)
    mine = tmp_path / "userclang.log"
    (tmp_path / "userclang").write_text(f'#!/bin/sh\necho "$@" >> {mine}\nexec "{clang}" "$@"\n')
    (tmp_path / "userclang").chmod(0o755)
    (tmp_path / "hidden.rsp").write_text(f'--thinlto-remote-"compiler"={tmp_path}/userclang\n')
    proc = _run(tmp_path, farm, ["-shared", "-o", "x.so", *objs, "@hidden.rsp"])
    assert proc.returncode == 0, proc.stderr
    lines = argv.read_text().splitlines()
    assert "--thinlto-distributor-arg=dtlto" in lines and not [w for w in lines if "remote-compiler" in w], lines
    assert len(mine.read_text().splitlines()) == 2, "each backend ran through the user's remote compiler"
    assert not backends.exists(), "no backend ran through ours"
    subprocess.run([lld, "--thinlto-jobs=1", "-shared", "-o", "inproc.so", *objs], cwd=tmp_path, check=True)
    assert (tmp_path / "x.so").read_bytes() == (tmp_path / "inproc.so").read_bytes()


def test_a_remote_compiler_arg_alone_is_no_remote_compiler(tmp_path):
    own = ["--thinlto-remote-compiler-arg=-O2", "--thinlto-remote-compiler-prepend-arg=-v"]
    argv, err, farm = _link(tmp_path, LINK + own)
    assert argv == LINK + own + _dtlto(farm) + PIN and err == "", (argv, err)


def test_lld_flag_is_parsed_set_in_the_environment_and_handed_to_each_sandbox(tmp_path, monkeypatch):
    class Parsed(Exception):
        pass

    def parse(extra):
        original = tracer.argparse.ArgumentParser.parse_args

        def stop(self, args=None, namespace=None):
            raise Parsed(original(self, args, namespace))

        monkeypatch.setattr(tracer.argparse.ArgumentParser, "parse_args", stop)
        argv = [
            "run",
            "--jobserver",
            "4",
            *extra,
            str(tmp_path),
            str(tmp_path / "r.json"),
            "--",
            "bst",
            "build",
            "a.bst",
        ]
        with pytest.raises(Parsed) as parsed:
            tracer.main(argv)
        return parsed.value.args[0].jobserver_lto

    assert parse([]) == "pin"
    assert parse(["--jobserver-lto", "dtlto"]) == "dtlto"
    with pytest.raises(SystemExit):
        parse(["--jobserver-lto", "all"])

    class Reached(Exception):
        pass

    def reached(*args, **kwargs):
        raise Reached

    monkeypatch.undo()
    monkeypatch.setattr(tracer, "read_jobserver_metadata_for_build", reached)
    for value in ("pin", "dtlto"):
        monkeypatch.setenv("BST_TRACE_JOBSERVER_LTO", "stale")
        argv = ["run", "--jobserver", "4", "--jobserver-lto", value, str(tmp_path), str(tmp_path / "r.json")]
        with pytest.raises(Reached):
            tracer.main([*argv, "--", "bst", "build", "a.bst"])
        assert os.environ["BST_TRACE_JOBSERVER_LTO"] == value
        monkeypatch.setenv("BST_TRACE_JOBSERVER_LTO", value)
        mount = bwrap_shim._wrapper_mount([], "/wrappers", "/bind")
        assert {mount[i + 1]: mount[i + 2] for i, word in enumerate(mount) if word == "--setenv"}[
            "BST_TRACE_JOBSERVER_LTO"
        ] == value
    monkeypatch.delenv("BST_TRACE_JOBSERVER_LTO")
    assert "BST_TRACE_JOBSERVER_LTO" not in bwrap_shim._wrapper_mount([], "/wrappers", "/bind")


@pytest.mark.parametrize("where", ["argv", "rsp"])
def test_a_file_name_holding_the_option_text_is_no_remote_compiler(tmp_path, where):
    """Codex on #376: `-o thinlto-remote-compiler.so` named no compiler, so none was added and the link failed."""
    own = ["-o", "thinlto-remote-compiler.so"]
    if where == "rsp":
        (tmp_path / "names.rsp").write_text("-o thinlto-remote-compiler.so\n")
        own = [f"@{tmp_path}/names.rsp"]
    argv, err, farm = _link(tmp_path, LINK + own)
    assert argv == LINK + own + _dtlto(farm) + PIN and err == "", (argv, err)
