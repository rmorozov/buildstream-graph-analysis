"""UX-1516: `bga jobserver doctor` runs `bga-token check`, the wrappers' own trust check, and names the first refusal.

Each case is one MAKEFLAGS and the fds beside it, run through the CLI over this tree's `bga-token`: no auth, an
auth only after `--`, a missing `fifo:` path, a regular file both ways, a closed fd, an unrelated pipe pair, a
malformed word; the vault (a FIFO holding three tokens) is trusted by path and as a pair. The vault's readable
count is the same after every case, and after a `check` sent SIGTERM or SIGKILL at each of its syscalls. Parity:
the word `check` judges is the hook's START `jsauth=` word for the same MAKEFLAGS - the last one before `--`.
UX-2059: a pair is judged by access mode, `wrong end` for a write-only, read-only or O_PATH end, fd 0 included.
"""

import array
import contextlib
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import termios
import threading

import pytest
import token_fault

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer

pytestmark = pytest.mark.timeout(120)
REPO = str(jobserver_peak.REPO)
SEED = b"abc"


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture
def vault(tmp_path):
    """A FIFO holding SEED, and the test's own description of it to count by."""
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, SEED)
    yield fd, str(tmp_path / "vault")
    os.close(fd)


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf)
    return buf[0]


def _doctor(helper, flags, fds=(), **extra):
    env = {k: v for k, v in jobserver_peak.clean_env([]).items() if not k.startswith("BST_TRACE_JOBSERVER")}
    env.update(MAKEFLAGS=flags, PYTHONPATH=REPO, **extra)
    argv = [sys.executable, "-m", "bga.cli", "jobserver", "doctor", "--helper", helper]
    return subprocess.run(argv, env=env, pass_fds=fds, capture_output=True, text=True, timeout=60)


def _long_fifo(tmp_path, size):
    """A FIFO whose `fifo:PATH` word is `size` bytes: the hook's 512-byte buffer is the bound both read."""
    base = tmp_path / f"long{size}"
    need, parts = size - len(f"fifo:{base}/"), []
    while need > 200:
        parts.append("d" * 199)  # 199 and its `/`
        need -= 200
    parts.append("f" * need)
    path = base.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(path)
    assert len(f"fifo:{path}") == size
    return path


def _cases(tmp_path, vault_path, vault_fd):
    regular = tmp_path / "regular"
    regular.write_text("+")
    reg = os.open(regular, os.O_RDONLY)
    r1, w1 = os.pipe()
    r2, w2 = os.pipe()
    pair = os.open(vault_path, os.O_RDWR | os.O_NONBLOCK)
    cases = {
        "no auth": (" -j4", ()),
        "no auth after --": (f" -j4 -- X=--jobserver-auth=fifo:{vault_path}", ()),
        "no auth when empty": (f" --jobserver-auth=fifo:{vault_path} --jobserver-auth=", ()),
        "auth too long": (f" --jobserver-auth=fifo:{_long_fifo(tmp_path, 512)}", ()),
        "missing fifo": (f" --jobserver-auth=fifo:{tmp_path / 'gone'}", ()),
        "not a fifo": (f" --jobserver-auth=fifo:{regular}", ()),
        "not a pipe": (f" --jobserver-fds={reg},{reg}", (reg,)),
        "closed fd": (f" --jobserver-auth={r1},{w1}", (r1,)),
        "unrelated pipe pair": (f" --jobserver-auth={r1},{w2}", (r1, w2)),
        "malformed auth": (" --jobserver-auth=x", ()),
        "trusted fifo": (f" --jobserver-auth=fifo:{tmp_path / 'stale'} --jobserver-auth=fifo:{vault_path}", ()),
        "trusted pair": (f" --jobserver-auth={pair},{pair}", (pair,)),
    }
    return cases, (reg, r1, w1, r2, w2, pair)


def test_each_refusal_is_named_and_no_case_takes_a_token(tmp_path, helper, vault):
    fd, path = vault
    cases, opened = _cases(tmp_path, path, fd)
    seen = {}
    for name, (flags, fds) in cases.items():
        before = _readable(fd)
        done = _doctor(helper, flags, fds)
        assert _readable(fd) == before == len(SEED), f"{name}: the check moved the vault's count"
        seen[name] = (done.returncode, done.stdout.splitlines()[1])
    for close in opened:
        os.close(close)
    ident = f"{os.stat(path).st_dev}:{os.stat(path).st_ino}"
    for name, (code, verdict) in seen.items():
        if name.startswith("trusted"):
            assert code == 0 and verdict == f"verdict  trusted: one FIFO {ident}, 3 tokens idle in it", verdict
        else:
            assert code == 1 and verdict.startswith(
                f"verdict  refused: {name.split(' after')[0].split(' when')[0]} -"
            ), verdict
    assert os.read(fd, 8) == SEED


@contextlib.contextmanager
def _ticked(gate):
    """UX-3080: the gate written every 0.25 s, as its controller does; a doctor slower than 750 ms still finds it fresh."""
    done = threading.Event()

    def tick():
        while not done.wait(0.25):
            os.utime(gate)

    ticker = threading.Thread(target=tick, daemon=True)
    os.utime(gate)
    ticker.start()
    try:
        yield
    finally:
        done.set()
        ticker.join()


def test_inside_a_capture_the_doctor_names_the_policy_and_the_gate(tmp_path, helper, vault):
    _fd, path = vault
    flags, ledger = f" --jobserver-auth=fifo:{path}", str(tmp_path / "ledger.jsonl")
    outside = _doctor(helper, flags).stdout
    assert "not inside one" in outside and "subpool  " not in outside
    gate = tmp_path / "gate"
    gate.write_text("green\n")
    said = {}
    (tmp_path / "redgate").write_text("red\n")
    cases = (
        ("ceiling", ""),
        ("bogus", str(gate)),
        ("widen", str(tmp_path / "nogate")),
        ("off", str(tmp_path / "redgate")),
    )
    for policy, gate_env in cases:
        env = {"BST_TRACE_JOBSERVER_LEDGER": ledger, "BST_TRACE_JOBSERVER_SUBPOOL": policy}
        if gate_env:
            env["BST_TRACE_JOBSERVER_GATE"] = gate_env
        with _ticked(gate_env) if os.path.exists(gate_env) else contextlib.nullcontext():
            lines = _doctor(helper, flags, **env).stdout.splitlines()
        said[policy] = (lines[2], lines[3])
    assert said["ceiling"][0].startswith("subpool  ceiling") and "none named" in said["ceiling"][1]
    assert said["bogus"][0].startswith("subpool  adaptive ('bogus' is none of") and "green" in said["bogus"][1]
    assert said["widen"][0].startswith("subpool  widen") and said["widen"][1].startswith("gate     missing")
    assert said["off"][0].startswith("subpool  off") and said["off"][1].startswith("gate     red, "), said["off"]
    os.utime(gate, (1, 1))
    lines = _doctor(helper, flags, BST_TRACE_JOBSERVER_LEDGER=ledger, BST_TRACE_JOBSERVER_GATE=str(gate)).stdout
    assert "gate     stale" in lines and "subpool  adaptive  (" in lines, lines


def test_inside_a_relayed_recipe_the_doctor_names_the_relay_and_its_width(tmp_path, helper, vault):
    """Breaker, round 184: under a relay the ledger is unset and the auth is the relay's pipe - the doctor said
    "not inside one" and "one FIFO". It names the relay, its width and its pipe, which its rows carry."""
    _fd, path = vault
    env = {k: v for k, v in jobserver_peak.clean_env([]).items() if not k.startswith("BST_TRACE_JOBSERVER")}
    env.update(MAKEFLAGS=f" --jobserver-auth=fifo:{path}", PYTHONPATH=REPO, BST_TRACE_JOBSERVER_SUBPOOL="ceiling")
    env["BST_TRACE_JOBSERVER_LEDGER"] = str(tmp_path / "ledger.jsonl")
    doctor = [sys.executable, "-m", "bga.cli", "jobserver", "doctor", "--helper", helper]
    argv = [helper, "relay", "3", "--mode", "ceiling", "--", *doctor]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    [pipe] = {row["subpool"] for row in map(json.loads, (tmp_path / "ledger.jsonl").read_text().split())}
    lines = done.stdout.splitlines()
    assert done.returncode == 0 and re.fullmatch(
        rf"verdict  trusted: a relay's pipe {pipe} of width 3, \d+ tokens? idle in it", lines[1]
    ), done.stdout
    assert lines[2].startswith("capture  under a relay of width 3 (") and lines[3].startswith("subpool  ceiling")


def test_under_a_make_that_minted_its_own_pool_the_doctor_claims_no_relay(tmp_path, helper, vault):
    """Breaker 184b #3: `BGA_TOKEN_RELAY` outlives a make below the relay that mints its own FIFO (`MAKEFLAGS +=
    -j4`); the doctor named that make's pool the relay's. Its auth is not the relay's pipe, so no relay is claimed."""
    _fd, path = vault
    env = {k: v for k, v in jobserver_peak.clean_env([]).items() if not k.startswith("BST_TRACE_JOBSERVER")}
    env.update(MAKEFLAGS=f" --jobserver-auth=fifo:{path}", PYTHONPATH=REPO, BST_TRACE_JOBSERVER_SUBPOOL="ceiling")
    env["BST_TRACE_JOBSERVER_LEDGER"] = str(tmp_path / "ledger.jsonl")
    (tmp_path / "Makefile").write_text(
        f"MAKEFLAGS += -j4\nall:\n\t+@{sys.executable} -m bga.cli jobserver doctor --helper {helper}\n"
    )
    argv = [helper, "relay", "3", "--mode", "ceiling", "--", jobserver_peak.client("make"), "-f", "Makefile"]
    done = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=60)
    lines = done.stdout.splitlines()
    assert done.returncode == 0 and lines[1].startswith("verdict  trusted: one FIFO "), (done.stdout, done.stderr)
    assert "relay" not in done.stdout and lines[2].startswith("capture  not inside one"), done.stdout


def test_an_echoed_value_is_one_line_and_an_unwritten_answer_is_no_verdict(tmp_path, helper, vault):
    _fd, path = vault
    flags, ledger = f" --jobserver-auth=fifo:{path}", str(tmp_path / "ledger.jsonl")
    forged = f"{tmp_path}/g\nverdict\tforged\\"
    done = _doctor(helper, flags, BST_TRACE_JOBSERVER_LEDGER=ledger, BST_TRACE_JOBSERVER_GATE=forged)
    assert done.returncode == 0 and done.stdout.splitlines()[1].startswith("verdict  trusted"), done
    assert done.stdout.splitlines()[3] == f"gate     missing: {tmp_path}/g\\x0averdict\\x09forged\\x5c reads red", done
    with open("/dev/full", "w") as full:
        env = {"MAKEFLAGS": flags, "PATH": os.environ["PATH"]}
        assert subprocess.run([helper, "check"], env=env, stdout=full).returncode == 3
        env.update(PYTHONPATH=REPO)
        argv = [sys.executable, "-m", "bga.cli", "jobserver", "doctor", "--helper", helper]
        done = subprocess.run(argv, env=env, stdout=full, stderr=subprocess.PIPE, text=True)
    assert done.returncode == 2 and "No space left" in done.stderr, done


@pytest.mark.parametrize("kind", ["SIGTERM", "SIGKILL"])
def test_a_signal_at_any_syscall_of_a_check_leaves_the_vault_as_it_was(tmp_path, helper, vault, kind):
    fd, path = vault
    env = {"MAKEFLAGS": f" --jobserver-auth=fifo:{path}", "PATH": os.environ["PATH"]}
    clean = token_fault.trace([helper, "check"], env, {}, begin="")
    assert clean.returncode == 0 and len(clean.sites) > 5, clean.sites
    for site in range(len(clean.sites)):
        run = token_fault.trace([helper, "check"], env, {}, fault=(site, kind), begin="")
        died = run.returncode == -token_fault.signum(kind) or clean.sites[site] == "exit_group"  # past the last look
        assert run.applied and died, (site, clean.sites[site], run.returncode)
        assert _readable(fd) == len(SEED), f"{kind} at {clean.sites[site]} moved the vault"


FLAGS = [
    " -j4 --jobserver-auth=fifo:{a} --jobserver-auth=fifo:{b}",
    " --jobserver-fds={fd},{fd} -- X=--jobserver-auth=fifo:{a}",
    " --jobserver-auth=fifo:{a}\n--jobserver-auth=fifo:{b}",
    " --jobserver-auth=fifo:{a} --eval=X=1\n--jobserver-auth=fifo:{b}",
    " --jobserver-auth=fifo:{b} --eval=X=r\\ --jobserver-auth=fifo:{a}",
    " --jobserver-auth=fifo:{a} --jobserver-auth=",
    " -j4 -- --jobserver-auth=fifo:{a}",
    " --jobserver-auth=fifo:{b} --jobserver-fds={fd},{fd}",
    " --jobserver-auth=",
    " --jobserver-auth={fd},{fd}x",
    " --jobserver-auth=+{fd},+{fd}",
    " --jobserver-auth=fifo:{b} --jobserver-auth=fifo:{l511}",
    " --jobserver-auth=fifo:{b} --jobserver-auth=fifo:{l512}",
    " --jobserver-auth=fifo:{l513}",
]


@pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH")
def test_check_judges_the_word_the_hook_writes(tmp_path, helper, vault):
    fd, path = vault
    hook = tmp_path / "hook.so"
    cc = shutil.which("cc") or shutil.which("gcc")
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    pair = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    log = tmp_path / "plane2.log"
    longs = {f"l{size}": _long_fifo(tmp_path, size) for size in (511, 512, 513)}
    for index, template in enumerate(FLAGS):
        flags = template.format(a=tmp_path / "missing", b=path, fd=pair, **longs)
        env = jobserver_peak.clean_env([])
        env.update(MAKEFLAGS=flags)
        check = subprocess.run([helper, "check"], env=env, pass_fds=(pair,), capture_output=True, text=True)
        judged = dict(line.split("\t", 1) for line in check.stdout.split("\n") if line)
        judged["auth"] = re.sub(r"\\x([0-9a-f]{2})", lambda m: chr(int(m.group(1), 16)), judged["auth"])
        env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(log), BST_TRACE_INVOCATION=f"inv-{index}")
        subprocess.run(["sh", "-c", ":"], env=env, pass_fds=(pair,), check=True)
        start = [line for line in log.read_text().split("\n") if f"inv=inv-{index}" in line][0]
        written = next((word[len("jsauth=") :] for word in start.split(" ") if word.startswith("jsauth=")), "")
        word, _, ident = written.partition("@")
        assert word == judged["auth"], (flags, start)
        assert ident == judged.get("fifo", "\t").split("\t")[0], (flags, start, judged)
    os.close(pair)
    assert _readable(fd) == len(SEED)


def _ends(path):
    """UX-2059: each auth `check` must judge by access mode, as (MAKEFLAGS, fds passed, fd 0, verdict)."""
    r, w = os.pipe()
    pr, pw = os.pipe()
    w2, rw, opath = os.dup(w), os.open(path, os.O_RDWR | os.O_NONBLOCK), os.open(path, os.O_PATH)
    cases = {
        "a write-only R == W": (f"{w},{w}", (w,), None, "wrong end"),
        "two write ends": (f"{w},{w2}", (w, w2), None, "wrong end"),
        "a read-only R == W": (f"{r},{r}", (r,), None, "wrong end"),
        "fd 0 a write end as R": (f"0,{w}", (w,), w2, "wrong end"),
        "an O_PATH R": (f"{opath},{rw}", (opath, rw), None, "wrong end"),
        "an O_RDWR FIFO": (f"{rw},{rw}", (rw,), None, "trusted"),
        "a pipe's r,w": (f"{pr},{pw}", (pr, pw), None, "trusted"),
        "a real pool on fd 0": (f"0,{pw}", (pw,), pr, "trusted"),
    }
    return cases, (r, w, pr, pw, w2, rw, opath)


def test_check_refuses_a_pipe_end_that_cannot_be_read_or_written(tmp_path, helper, vault):
    fd, path = vault
    cases, opened = _ends(path)
    seen = {}
    for name, (auth, fds, stdin, _) in cases.items():
        env = dict(jobserver_peak.clean_env([]), MAKEFLAGS=f" --jobserver-auth={auth}")
        check = subprocess.run([helper, "check"], env=env, pass_fds=fds, stdin=stdin, capture_output=True, text=True)
        seen[name] = dict(line.split("\t", 1) for line in check.stdout.split("\n") if "\t" in line).get("verdict")
    for close in opened:
        os.close(close)
    assert seen == {name: case[3] for name, case in cases.items()}
    assert _readable(fd) == len(SEED)


def test_the_doctor_help_fits_a_screen():
    env = jobserver_peak.clean_env([])
    env["PYTHONPATH"] = REPO
    out = subprocess.run(
        [sys.executable, "-m", "bga.cli", "jobserver", "doctor", "--help"], env=env, capture_output=True, text=True
    )
    assert out.returncode == 0 and len(out.stdout.splitlines()) <= 66, out.stdout
