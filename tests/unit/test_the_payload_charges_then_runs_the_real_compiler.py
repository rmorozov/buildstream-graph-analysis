"""UX-2272: the payload charges a step's virtual seconds first and runs the real tool second.

Installed under a compile tool's own name, `tools/vcpu/payload.c` sends one `charge` line to the
accountant over its unix socket, waits for `done`, then execs `<name>-real`. The accountant is UX-2271's
and is stubbed here with the Decision's wire format: `charge <kind> <element> <key> <width> <t0_ns>`
answered by `done <virtual_ns> <cpu_ns>` or `err <reason>`.

Three layers: the host gcc and cmake run through the payload under `-B` (the cmake-shaped compile, a
4-function LTO link at -O2, cmake's compiler identification); a table of argv rows read against stub
`-real` tools; and `tools/vcpu/stage.py` on a fake tree with a stub driver.
"""

import hashlib
import json
import os
import pathlib
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse

import pytest

from tools import toolchain_params
from tools.vcpu import stage

NO_GCC = "no host gcc to run the payload under"
NO_CMAKE = "no host cmake to identify a compiler through the payload"
HAVE_GCC = shutil.which("gcc") is not None and shutil.which("as") is not None
NAMES = ("cc1", "cc1plus", "as", "collect2", "lto1")
ENV_DROPPED = ("BGA_VCPU_SOCK", "BST_TRACE_LOG", "BST_TRACE_ELEMENT", "TMPDIR", "COMPILER_PATH", "GCC_EXEC_PREFIX")

UNIT = "int u_007_add(int a, int b) { return a + b; }\n"
LTO_FUNCTIONS = "__attribute__((noinline, used)) "
LTO_SOURCE = "".join(f"{LTO_FUNCTIONS}int f{i}(int a) {{ return a * {2 * i + 3} + {i}; }}\n" for i in range(4)) + (
    "int main(int c, char **v) { (void)v; return f0(c) + f1(c) + f2(c) + f3(c) > 0 ? 0 : 1; }\n"
)


class Accountant:
    """The Decision's charge protocol on a short unix socket; `reply` None closes without answering."""

    def __init__(self, reply=b"done 1000000 1000000\n", watch=(), path=None, read=True):
        self.dir = tempfile.mkdtemp(prefix="bga", dir="/tmp")
        self.path = path or os.path.join(self.dir, "s")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.reply, self.watch, self.read, self.charges, self.fields = reply, watch, read, [], []
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(self.path)
        self.server.listen(64)
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        if not self.read:
            conn.close()
            return
        with conn, conn.makefile("rb") as stream:
            line = stream.readline().decode()
            fields = line.rstrip("\n").split(" ")
            self.fields.append(fields)
            if fields[0] == "charge" and len(fields) == 6:
                kind, element, key, width, t0 = fields[1:]
                self.charges.append(
                    {
                        "kind": kind,
                        "element": urllib.parse.unquote(element),
                        "key": urllib.parse.unquote(key),
                        "width": int(width),
                        "t0_ns": int(t0),
                        "seen": {path: os.path.exists(path) for path in self.watch},
                    }
                )
            if self.reply is not None:
                conn.sendall(self.reply)

    def pairs(self, kind=None):
        return [(c["kind"], c["key"]) for c in self.charges if kind in (None, c["kind"])]

    def close(self):
        self.server.close()
        shutil.rmtree(self.dir, ignore_errors=True)


@pytest.fixture
def accountant():
    made = []

    def make(**kwargs):
        made.append(Accountant(**kwargs))
        return made[-1]

    yield make
    for one in made:
        one.close()


def run_env(sock, **extra):
    env = {k: v for k, v in os.environ.items() if k not in ENV_DROPPED}
    env.update(BGA_VCPU_SOCK=sock, BST_TRACE_ELEMENT="e.bst")
    env.update(extra)
    return env


def install(bin_dir, payload, names):
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copy2(payload, bin_dir / name)
    return bin_dir


@pytest.fixture(scope="module")
def host(tmp_path_factory):
    """The payload built against the host gcc's own helpers, and the -B directory that holds it."""
    if not HAVE_GCC:
        pytest.skip(NO_GCC)
    root = tmp_path_factory.mktemp("host")
    real = root / "real"
    real.mkdir()
    for name in ("cc1", "cc1plus", "collect2", "lto1"):
        helper = subprocess.run(["gcc", f"-print-prog-name={name}"], capture_output=True, text=True).stdout.strip()
        (real / f"{name}-real").symlink_to(helper)
    (real / "as-real").symlink_to(shutil.which("as"))
    wrapper = subprocess.run(["gcc", "-print-prog-name=lto-wrapper"], capture_output=True, text=True).stdout.strip()
    (real / "lto-wrapper-real").write_text(f'#!/bin/sh\ntouch "{root}/lto-wrapper.ran"\nexec "{wrapper}" "$@"\n')
    (real / "lto-wrapper-real").chmod(0o755)
    payload = stage.build_payload(str(root / "payload"), str(real))
    return {"b": install(root / "b", payload, NAMES + ("lto-wrapper",)), "root": root}


def gcc(host, work, accountant, *args, env=None, check=True):
    """The host gcc with the payload directory as -B, run in `work`."""
    result = subprocess.run(
        ["gcc", f"-B{host['b']}/", *args], cwd=work, env=env or run_env(accountant.path), capture_output=True, text=True
    )
    if check:
        assert result.returncode == 0, result.stderr
    return result


class TestTheHostCompilerRunsThroughThePayload:
    pytestmark = pytest.mark.skipif(not HAVE_GCC, reason=NO_GCC)

    def test_a_cmake_shaped_compile_charges_each_step_before_it_builds(self, host, tmp_path, accountant):
        (tmp_path / "CMakeFiles/x.dir").mkdir(parents=True)
        (tmp_path / "u_007.c").write_text(UNIT)
        obj = tmp_path / "CMakeFiles/x.dir/u_007.c.o"
        server = accountant(watch=[str(obj)])
        before = time.monotonic_ns()
        gcc(host, tmp_path, server, "-c", "u_007.c", "-o", "CMakeFiles/x.dir/u_007.c.o", "-MD", "-MF", f"{obj}.d")
        after = time.monotonic_ns()
        assert server.pairs() == [("cc1", "u_007.c"), ("as", "u_007.c.o")]
        assert {c["element"] for c in server.charges} == {"e.bst"}
        assert {c["width"] for c in server.charges} == {1}
        assert all(before <= c["t0_ns"] <= after for c in server.charges)
        assert server.charges[1]["seen"][str(obj)] is False
        assert obj.read_bytes()[:4] == b"\x7fELF" and b"u_007_add" in obj.read_bytes()
        assert "u_007.c" in pathlib.Path(f"{obj}.d").read_text()

    def test_a_preprocess_with_dependencies_charges_cpp(self, host, tmp_path, accountant):
        (tmp_path / "u_007.c").write_text(UNIT)
        server = accountant()
        gcc(host, tmp_path, server, "-E", "-M", "u_007.c")
        assert server.pairs() == [("cpp", "u_007.c")]

    def test_a_try_compile_under_cmake_scratch_is_sent_as_its_path(self, host, tmp_path, accountant):
        scratch = tmp_path / "b/CMakeFiles/CMakeScratch/TryCompile-1"
        (scratch / "CMakeFiles/cmTC_1.dir").mkdir(parents=True)
        (scratch / "src.c").write_text("int main(void) { return 0; }\n")
        server = accountant()
        gcc(host, scratch, server, "-c", "src.c", "-o", "CMakeFiles/cmTC_1.dir/src.c.o")
        gcc(host, scratch, server, "CMakeFiles/cmTC_1.dir/src.c.o", "-o", "cmTC_1")
        kinds = [kind for kind, _ in server.pairs()]
        assert kinds == ["cc1", "as", "link"]
        assert all("/CMakeFiles/CMakeScratch/" in key for _, key in server.pairs())

    def test_a_verbose_compile_is_charged(self, host, tmp_path, accountant):
        (tmp_path / "u_007.c").write_text(UNIT)
        server = accountant()
        gcc(host, tmp_path, server, "-v", "-c", "u_007.c")
        assert server.pairs() == [("cc1", "u_007.c"), ("as", "u_007.o")]

    def test_a_one_step_compile_and_link_sends_the_temp_object_as_its_path(self, host, tmp_path, accountant):
        (tmp_path / "m.c").write_text(UNIT + "int main(void) { return u_007_add(1, -1); }\n")
        server = accountant()
        gcc(host, tmp_path, server, "m.c", "-o", "giant")
        assert [kind for kind, _ in server.pairs()] == ["cc1", "as", "link"]
        assert server.pairs("cc1") == [("cc1", "m.c")] and server.pairs("link") == [("link", "giant")]
        temp = server.pairs("as")[0][1]
        assert temp.startswith("/tmp/cc") and temp.endswith(".o")
        assert subprocess.run([str(tmp_path / "giant")]).returncode == 0

    def test_a_temp_directory_from_the_environment_is_a_temp_too(self, host, tmp_path, accountant):
        (tmp_path / "m.c").write_text("int main(void) { return 0; }\n")
        (tmp_path / "t").mkdir()
        server = accountant()
        gcc(host, tmp_path, server, "m.c", "-o", "m", env=run_env(server.path, TMPDIR=str(tmp_path / "t")))
        assert server.pairs("as")[0][1].startswith(f"{tmp_path}/t/cc")

    def test_a_linker_help_query_runs_uncharged(self, host, tmp_path, accountant):
        server = accountant()
        result = gcc(host, tmp_path, server, "-Wl,--help")
        assert "Usage: collect2" in result.stdout and server.charges == []

    def test_a_key_is_escaped_into_one_field(self, host, tmp_path, accountant):
        (tmp_path / "a b%c.c").write_text(UNIT)
        server = accountant()
        gcc(host, tmp_path, server, "-c", "a b%c.c")
        assert server.pairs("cc1") == [("cc1", "a b%c.c")] and {len(f) for f in server.fields} == {6}

    def test_a_four_function_lto_link_charges_five_ltrans_and_one_wpa(self, host, tmp_path, accountant):
        (tmp_path / "l.c").write_text(LTO_SOURCE)
        server = accountant()
        gcc(host, tmp_path, server, "-O2", "-flto", "-c", "l.c", "-o", "l.o")
        gcc(host, tmp_path, server, "-O2", "-flto", "-flto-partition=max", "l.o", "-o", "l.exe")
        ltrans = [f"ltrans{i}" for i in range(5)]
        lto1 = sorted(key for _, key in server.pairs("lto1"))
        assert lto1 == sorted(ltrans + ["wpa"])
        assert sorted(key for _, key in server.pairs("as") if key.startswith("ltrans")) == ltrans
        assert {kind for kind, _ in server.pairs()} == {"cc1", "as", "link", "lto1"}
        assert (host["root"] / "lto-wrapper.ran").exists()
        assert subprocess.run([str(tmp_path / "l.exe")]).returncode == 0


class TestCmakeIdentifiesTheCompilerThroughThePayload:
    pytestmark = [
        pytest.mark.skipif(not HAVE_GCC, reason=NO_GCC),
        pytest.mark.skipif(shutil.which("cmake") is None, reason=NO_CMAKE),
    ]

    def test_cmake_reads_a_gnu_compiler_with_depfile_flags_and_no_step_fails(self, host, tmp_path, accountant):
        (tmp_path / "m.c").write_text("int main(void) { return 0; }\n")
        (tmp_path / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.10)\nproject(t C)\nadd_executable(t m.c)\n"
        )
        wrapper = tmp_path / "gccw"
        wrapper.write_text(f'#!/bin/sh\nexec gcc -B{host["b"]}/ "$@"\n')
        wrapper.chmod(0o755)
        server = accountant()
        env = run_env(server.path)
        configure = subprocess.run(
            ["cmake", f"-DCMAKE_C_COMPILER={wrapper}", "-S", str(tmp_path), "-B", str(tmp_path / "b")],
            capture_output=True,
            text=True,
            env=env,
        )
        assert configure.returncode == 0, configure.stdout + configure.stderr
        assert "compiler identification is GNU" in configure.stdout
        build = subprocess.run(["cmake", "--build", str(tmp_path / "b")], capture_output=True, text=True, env=env)
        assert build.returncode == 0 and "bga-vcpu-payload" not in build.stderr + configure.stderr
        assert "-MD" in (tmp_path / "b/CMakeFiles/t.dir/build.make").read_text()
        assert list((tmp_path / "b").rglob("m.c.o.d"))
        assert server.pairs("cc1")[-1] == ("cc1", "m.c")
        probes = [key for kind, key in server.pairs() if "/CMakeFiles/" in key or key.startswith("/tmp/cc")]
        assert len(probes) >= 6


@pytest.fixture(scope="module")
def stubs(tmp_path_factory):
    """The payload against stub `-real` tools that write their argv to $STUB_OUT, installed under every kind."""
    if not HAVE_GCC:
        pytest.skip(NO_GCC)
    root = tmp_path_factory.mktemp("stubs")
    real = root / "real"
    real.mkdir()
    names = NAMES + ("lto-wrapper", "clang", "ld.lld", "bga-burn")
    for name in names:
        (real / f"{name}-real").write_text(
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$STUB_OUT"\nfor f in /proc/$$/fd/*; do readlink "$f"; done > "$STUB_OUT.fds"\nexit 0\n'
        )
        (real / f"{name}-real").chmod(0o755)
    return install(root / "bin", stage.build_payload(str(root / "payload"), str(real)), names)


def run_tool(stubs, work, server, name, *argv, **env):
    out = work / "stub.out"
    out.unlink(missing_ok=True)
    result = subprocess.run(
        [str(stubs / name), *argv],
        cwd=work,
        env=run_env(server.path, STUB_OUT=str(out), **env),
        capture_output=True,
        text=True,
    )
    return result, out


KEY_TABLE = [
    # name, argv, expected (kind, key, width) or None for uncharged
    (
        "cc1",
        ["-quiet", "u_007.c", "-dumpdir", "CMakeFiles/x.dir/", "-dumpbase", "u_007.c.c", "-o", "/tmp/cc1.s"],
        ("cc1", "u_007.c", 1),
    ),
    ("cc1", ["-E", "-quiet", "src/a.c", "-o", "-"], ("cpp", "a.c", 1)),
    ("cc1", ["-quiet", "-"], ("cc1", "-", 1)),
    ("cc1", ["-imultiarch", "x86_64-linux-gnu", "/abs/dir/b.c", "-o", "/tmp/cc2.s"], ("cc1", "b.c", 1)),
    ("cc1plus", ["-quiet", "x.cpp"], ("cc1", "x.cpp", 1)),
    (
        "cc1",
        ["-quiet", "-dumpdir", "/w/CMakeFiles/CMakeScratch/T/CMakeFiles/c.dir/", "/w/s.c"],
        ("cc1", "/w/CMakeFiles/CMakeScratch/T/CMakeFiles/c.dir/", 1),
    ),
    ("as", ["-v", "--64", "-o", "/w/CMakeFiles/t.dir/u.c.o", "/tmp/ccA.s"], ("as", "u.c.o", 1)),
    ("as", ["-o", "/tmp/ccAb12.o", "/tmp/ccAb12.s"], ("as", "/tmp/ccAb12.o", 1)),
    ("as", ["-o", "/tmp/ccXX.ltrans3.ltrans.o", "/tmp/ccYY.s"], ("as", "ltrans3", 1)),
    ("as", ["-o", "/tmp/ccXX.ltrans12.ltrans.o", "/tmp/ccYY.s"], ("as", "ltrans12", 1)),
    ("as", ["-o", "/tmp/ccXX.ltrans.o", "/tmp/ccYY.s"], ("as", "/tmp/ccXX.ltrans.o", 1)),
    ("collect2", ["-o", "giant", "a.o"], ("link", "giant", 1)),
    (
        "collect2",
        ["-o", "/w/CMakeFiles/CMakeScratch/T/cmTC_1", "x.o"],
        ("link", "/w/CMakeFiles/CMakeScratch/T/cmTC_1", 1),
    ),
    ("collect2", ["x.o"], ("link", "a.out", 1)),
    ("collect2", ["--help"], None),
    ("lto1", ["-quiet", "-fltrans", "/tmp/ccA.ltrans7.o", "-o", "/tmp/ccB.s"], ("lto1", "ltrans7", 1)),
    ("lto1", ["-quiet", "-fltrans", "@RSP", "-o", "/tmp/ccB.s"], ("lto1", "ltrans0", 1)),
    ("lto1", ["-quiet", "-fwpa", "@RSP", "-fltrans-output-list=/tmp/ccC.out"], ("lto1", "wpa", 1)),
    ("lto1", ["-quiet", "/tmp/ccA.o"], ("lto1", "wpa", 1)),
    ("lto1", ["-quiet", "/tmp/ccA.o", "-o", "/tmp/ccB.s"], ("lto1", "/tmp/ccB.s", 1)),
    ("lto-wrapper", ["-fresolution=/tmp/ccA.res", "l.o"], None),
    ("clang", ["-v"], None),
    ("clang", ["-c", "-x", "ir", "f.bc", "-o", "f.o"], ("backend", "f.bc", 1)),
    ("ld.lld", ["--version"], None),
    ("ld.lld", ["-o", "out", "--thinlto-jobs=6"], ("lld", "out", 6)),
    ("ld.lld", ["-o", "out"], ("lld", "out", 0)),
    ("ld.lld", ["-o", "out", "--thinlto-distributor=/d", "--thinlto-jobs=6"], ("lld-serial", "out", 1)),
    ("bga-burn", ["2"], ("burn", "2", 1)),
]


class TestEveryKindIsKeyedByItsArgv:
    @pytest.mark.parametrize(
        "name, argv, expected", KEY_TABLE, ids=[f"{n}-{i}" for i, (n, _, _) in enumerate(KEY_TABLE)]
    )
    def test_a_row(self, stubs, tmp_path, accountant, name, argv, expected):
        (tmp_path / "rsp").write_text("/tmp/ccA.ltrans0.o\n")
        argv = [f"@{tmp_path / 'rsp'}" if a == "@RSP" else a for a in argv]
        server = accountant()
        result, out = run_tool(stubs, tmp_path, server, name, *argv)
        assert result.returncode == 0, result.stderr
        assert out.exists(), "the real tool never ran"
        got = [(c["kind"], c["key"], c["width"]) for c in server.charges]
        assert got == ([] if expected is None else [expected])
        assert out.read_text().splitlines() == argv

    def test_a_response_file_with_an_escaped_space_and_a_quote_is_read(self, stubs, tmp_path, accountant):
        (tmp_path / "rsp").write_text('-o "/w/CMakeFiles/CMakeScratch/a b/o"\n')
        server = accountant()
        result, _ = run_tool(stubs, tmp_path, server, "as", f"@{tmp_path / 'rsp'}")
        assert result.returncode == 0 and server.pairs() == [("as", "/w/CMakeFiles/CMakeScratch/a b/o")]

    def test_the_element_is_a_dash_when_none_is_named(self, stubs, tmp_path, accountant):
        server = accountant()
        env = {k: v for k, v in run_env(server.path).items() if k != "BST_TRACE_ELEMENT"}
        subprocess.run(
            [str(stubs / "as"), "-o", "o.o"], cwd=tmp_path, env=dict(env, STUB_OUT=str(tmp_path / "o")), check=True
        )
        assert [c["element"] for c in server.charges] == ["-"]

    def test_the_socket_defaults_to_the_trace_log_directory(self, stubs, tmp_path, accountant):
        base = tempfile.mkdtemp(prefix="bga", dir="/tmp")
        try:
            server = accountant(path=f"{base}/model/vcpu.sock")
            env = {k: v for k, v in run_env("", STUB_OUT=str(tmp_path / "o")).items() if k != "BGA_VCPU_SOCK"}
            env["BST_TRACE_LOG"] = f"{base}/trace.log"
            subprocess.run([str(stubs / "as"), "-o", "o.o"], cwd=tmp_path, env=env, check=True)
            assert server.pairs() == [("as", "o.o")]
        finally:
            shutil.rmtree(base, ignore_errors=True)


class TestAStepThatCannotBeChargedFailsWithSeventy:
    @pytest.mark.parametrize("case", ["no socket named", "nothing listening", "closed without done", "err nokind"])
    def test_the_real_tool_never_runs(self, stubs, tmp_path, accountant, case):
        server = accountant(reply=b"err nokind\n" if case == "err nokind" else None)
        env = run_env(server.path, STUB_OUT=str(tmp_path / "out"))
        if case == "no socket named":
            del env["BGA_VCPU_SOCK"]
        if case == "nothing listening":
            env["BGA_VCPU_SOCK"] = str(tmp_path / "absent.sock")
        result = subprocess.run([str(stubs / "as"), "-o", "o.o"], cwd=tmp_path, env=env, capture_output=True, text=True)
        assert result.returncode == 70
        assert result.stderr.startswith("bga-vcpu-payload:") and not (tmp_path / "out").exists()
        if case == "err nokind":
            assert "nokind" in result.stderr

    def test_a_missing_real_tool_fails_with_seventy_after_the_charge(self, stubs, tmp_path, accountant):
        shutil.copy2(stubs / "as", tmp_path / "nosuchtool")
        server = accountant()
        result = subprocess.run(
            [str(tmp_path / "nosuchtool")], cwd=tmp_path, env=run_env(server.path), capture_output=True, text=True
        )
        assert result.returncode == 70 and "cannot exec" in result.stderr
        assert [c["kind"] for c in server.charges] == ["nosuchtool"]

    def test_a_peer_that_closes_before_the_charge_is_written_exits_seventy_not_by_signal(self, stubs, tmp_path):
        """A preloaded connect() that waits 300 ms lets the peer close first, so the write meets a dead socket."""
        (tmp_path / "slow.c").write_text(
            "#define _GNU_SOURCE\n#include <dlfcn.h>\n#include <unistd.h>\n#include <sys/socket.h>\n"
            "int connect(int fd, const struct sockaddr *a, socklen_t n) {\n"
            "  int (*real)(int, const struct sockaddr *, socklen_t) = dlsym(RTLD_NEXT, \"connect\");\n"
            "  int r = real(fd, a, n); usleep(300000); return r; }\n"
        )
        subprocess.run(
            ["gcc", "-shared", "-fPIC", "-o", str(tmp_path / "slow.so"), str(tmp_path / "slow.c"), "-ldl"], check=True
        )
        server = accountant_closing = Accountant(reply=None, read=False)
        try:
            env = run_env(server.path, STUB_OUT=str(tmp_path / "out"), LD_PRELOAD=str(tmp_path / "slow.so"))
            result = subprocess.run(
                [str(stubs / "as"), "-o", "o.o"], cwd=tmp_path, env=env, capture_output=True, text=True
            )
        finally:
            accountant_closing.close()
        assert result.returncode == 70, result.returncode
        assert not (tmp_path / "out").exists()

    def test_the_real_tool_inherits_no_socket(self, stubs, tmp_path, accountant):
        server = accountant()
        result, out = run_tool(stubs, tmp_path, server, "as", "-o", "o.o")
        assert result.returncode == 0 and out.exists()
        held = (tmp_path / "stub.out.fds").read_text().split()
        assert held and not [fd for fd in held if fd.startswith("socket:")]


def _asan_payload(root, real):
    """payload.c built under AddressSanitizer against `real`, or None when this compiler cannot run one."""
    probe = root / "probe.c"
    probe.write_text("int main(void) { return 0; }\n")
    built = subprocess.run(["cc", "-fsanitize=address", "-o", str(root / "probe"), str(probe)], capture_output=True)
    if built.returncode or subprocess.run([str(root / "probe")], capture_output=True).returncode:
        return None
    out = root / "as"
    flags = ["-O1", "-g", "-fsanitize=address", "-fno-omit-frame-pointer", f'-DREAL_DIR="{real}"']
    subprocess.run(["cc", *flags, "-o", str(out), stage.PAYLOAD_C], check=True, timeout=120)
    return out


class TestAResponseFileExpandsWithoutOverrunningItsArray:
    """The breaker's heap overflow: plain args after an @file were pushed past `argc + 1` slots."""

    @pytest.fixture
    def asan(self, stubs, tmp_path_factory):
        root = tmp_path_factory.mktemp("asan")
        payload = _asan_payload(root, stubs.parent / "real")
        if payload is None:
            pytest.skip("this compiler cannot build and run an -fsanitize=address program")
        return install(root / "bin", payload, ("as",))

    @pytest.mark.parametrize("tokens, trailing", [(3, 6), (1, 5), (0, 4), (40, 3), (200, 0)])
    def test_trailing_arguments_after_an_at_file_fit(self, asan, tmp_path, accountant, tokens, trailing):
        (tmp_path / "a.rsp").write_text("-o /tmp/ccA.o " + " ".join(f"t{i}" for i in range(tokens)) + "\n")
        (tmp_path / "b.rsp").write_text("-v --64\n")
        server = accountant()
        argv = ["@a.rsp", "@b.rsp", *[f"p{i}" for i in range(trailing)]]
        result, out = run_tool(asan, tmp_path, server, "as", *argv, ASAN_OPTIONS="detect_leaks=0")
        assert "AddressSanitizer" not in result.stderr, result.stderr[:600]
        assert result.returncode == 0 and out.read_text().splitlines() == argv
        assert server.pairs() == [("as", "/tmp/ccA.o")]

    def test_an_expansion_that_fills_the_array_exactly_still_fits_its_terminator(self, asan, tmp_path, accountant):
        (tmp_path / "a.rsp").write_text("-o /tmp/ccA.o\n")  # argc 2 holds 3 slots: as, -o, path, and no room for NULL
        server = accountant()
        result, out = run_tool(asan, tmp_path, server, "as", "@a.rsp", ASAN_OPTIONS="detect_leaks=0")
        assert "AddressSanitizer" not in result.stderr, result.stderr[:600]
        assert result.returncode == 0 and server.pairs() == [("as", "/tmp/ccA.o")]

    def test_a_response_file_past_64_kib_is_read_whole(self, stubs, tmp_path, accountant):
        (tmp_path / "big.rsp").write_text("-DPAD=1 " * 12000 + "-o /tmp/ccBig.o\n")  # 96000 bytes, the key last
        assert (tmp_path / "big.rsp").stat().st_size > 65536
        server = accountant()
        result, _ = run_tool(stubs, tmp_path, server, "as", "@big.rsp")
        assert result.returncode == 0 and server.pairs() == [("as", "/tmp/ccBig.o")]

    def test_a_response_file_of_exactly_the_hard_cap_is_read_whole(self, stubs, tmp_path, accountant):
        tail = b" -o /tmp/ccCap.o\n"
        (tmp_path / "cap.rsp").write_bytes(b" " * ((64 << 20) - len(tail)) + tail)
        server = accountant()
        result, _ = run_tool(stubs, tmp_path, server, "as", "@cap.rsp")
        assert result.returncode == 0 and server.pairs() == [("as", "/tmp/ccCap.o")], result.stderr

    def test_a_response_file_past_the_hard_cap_exits_seventy_naming_it_and_charges_nothing(
        self, stubs, tmp_path, accountant
    ):
        with open(tmp_path / "huge.rsp", "wb") as handle:
            handle.truncate((64 << 20) + 1)
        server = accountant()
        result, out = run_tool(stubs, tmp_path, server, "as", "@huge.rsp")
        assert result.returncode == 70 and "huge.rsp" in result.stderr, result.stderr
        assert not server.charges and not out.exists()


def fake_tree(root, driver_body):
    """A tree with gcc's helpers, as, ninja, the four driver shims and a stub driver."""
    libexec = root / "usr/libexec/gcc/x86_64-linux-gnu/13"
    libexec.mkdir(parents=True)
    for name in ("cc1", "cc1plus", "collect2", "lto1"):
        (libexec / name).write_text("#!/bin/sh\n")
        (libexec / name).chmod(0o755)
    (root / "usr/lib/gcc/x86_64-linux-gnu/13").mkdir(parents=True)
    (root / "usr/lib/gcc/x86_64-linux-gnu/13/libgcc.a").write_text("")
    (root / "usr/lib/x86_64-linux-gnu").mkdir(parents=True)
    (root / "usr/lib/x86_64-linux-gnu/crt1.o").write_text("")
    (root / "usr/bin").mkdir(parents=True)
    for tool in ("as", "ninja"):
        (root / "usr/bin" / tool).write_text("#!/bin/sh\n")
        (root / "usr/bin" / tool).chmod(0o755)
    for name in ("gcc", "g++", "cc", "c++"):
        (root / "usr/bin" / name).write_text(f"#!/bin/sh\nexec '/usr/bin/{name}-real' '-B/old/' \"$@\"\n")
    driver = root.parent / f"{root.name}-driver"
    driver.write_text(driver_body)
    driver.chmod(0o755)
    return driver


STUB_DRIVER = """#!/bin/sh
want=""
for a in "$@"; do case "$a" in -print-prog-name=*) want="${a#-print-prog-name=}";; esac; done
case " $STUB_ELSEWHERE " in *" $want "*) echo "/elsewhere/$want"; exit 0;; esac
for a in "$@"; do case "$a" in -B*) p="${a#-B}"; [ -e "$p$want" ] && { echo "$p$want"; exit 0; };; esac; done
echo "/usr/libexec/gcc/x86_64-linux-gnu/13/$want"
"""


@pytest.fixture
def tree(tmp_path):
    if not HAVE_GCC:
        pytest.skip(NO_GCC)
    root = tmp_path / "t"
    return root, fake_tree(root, STUB_DRIVER)


class TestTheStagerPutsThePayloadAheadOfTheRealHelpers:
    def test_the_five_helpers_are_payloads_beside_relative_real_links(self, tree):
        root, driver = tree
        done = stage.stage(str(root), driver=[str(driver)])
        libexec = root / "bga-model/libexec"
        for name in NAMES:
            assert (libexec / name).stat().st_size == (libexec / "cc1").stat().st_size > 1000
            link = libexec / f"{name}-real"
            assert not os.path.isabs(os.readlink(link)) and link.resolve().is_file()
        assert (libexec / "as-real").resolve() == (root / "usr/bin/as").resolve()
        assert done["folded"] == [] and not (libexec / "lto-wrapper").exists()

    def test_the_shims_name_the_payload_directory_first(self, tree):
        root, driver = tree
        stage.stage(str(root), driver=[str(driver)])
        for name in ("gcc", "g++", "cc", "c++"):
            text = (root / "usr/bin" / name).read_text()
            assert text.splitlines()[-1].startswith("exec '/usr/bin/" + name + "-real' '-B/bga-model/libexec/' '-B")

    def test_the_manifest_sha_is_stamped_and_the_same_on_a_second_stage(self, tree):
        root, driver = tree
        first = stage.stage(str(root), driver=[str(driver)])
        text = (root / stage.MANIFEST).read_text()
        assert (root / stage.STAMP).read_text().strip() == hashlib.sha256(text.encode()).hexdigest() == first["sha256"]
        assert json.loads(text)["ninja"] == "usr/bin/ninja"
        assert stage.stage(str(root), driver=[str(driver)])["sha256"] == first["sha256"]

    def test_a_helper_the_driver_answers_elsewhere_is_refused_naming_it(self, tree, monkeypatch, capsys):
        root, driver = tree
        monkeypatch.setenv("STUB_ELSEWHERE", "cc1")
        with pytest.raises(stage.StageError, match="cc1"):
            stage.stage(str(root), driver=[str(driver)])

    def test_an_assembler_answered_elsewhere_is_folded_and_changes_the_sha(self, tree, monkeypatch):
        root, driver = tree
        plain = stage.stage(str(root), driver=[str(driver)])["sha256"]
        monkeypatch.setenv("STUB_ELSEWHERE", "as")
        done = stage.stage(str(root), driver=[str(driver)])
        assert done["folded"] == ["as"] and done["sha256"] != plain
        assert not (root / "bga-model/libexec/as").exists()
        assert json.loads((root / stage.MANIFEST).read_text())["folded"] == ["as"]

    def test_a_toolchain_without_ninja_exits_two_and_changes_nothing(self, tree, capsys):
        root, driver = tree
        (root / "usr/bin/ninja").unlink()
        assert stage.main([str(root)]) == 2
        assert "ninja" in capsys.readouterr().err and not (root / "bga-model").exists()

    def test_staging_a_hardlinked_clone_leaves_the_source_untouched(self, tree, tmp_path):
        root, driver = tree

        def snapshot(base):
            return {
                str(p.relative_to(base)): (p.lstat().st_ino, hashlib.sha256(p.read_bytes()).hexdigest())
                for p in sorted(base.rglob("*"))
                if p.is_file() and not p.is_symlink()
            }

        before = snapshot(root)
        stage.clone(str(root), str(tmp_path / "c"))
        stage.stage(str(tmp_path / "c"), driver=[str(driver)])
        assert snapshot(root) == before
        assert "-B/bga-model/libexec/" in (tmp_path / "c/usr/bin/gcc").read_text()

    def test_the_shim_flag_puts_an_extra_prefix_ahead_of_the_pins(self):
        params = {"prefixes": {"a": "/p/", "b": None}, "sysroot": "/s", "root": "/"}
        assert toolchain_params.flags_for(params, ["/x/"])[:2] == ["-B/x/", "-B/p/"]
        assert toolchain_params.flags_for(params) == ["-B/p/", "--sysroot=/s"]
