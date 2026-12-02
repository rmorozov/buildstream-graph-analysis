"""UX-1516: `bga jobserver doctor` runs `bga-token check`, the wrappers' own trust check, and names the first refusal.

Each case is one MAKEFLAGS and the fds beside it, run through the CLI over this tree's `bga-token`: no auth, an
auth only after `--`, a missing `fifo:` path, a regular file both ways, a closed fd, an unrelated pipe pair, a
malformed word; the vault (a FIFO holding three tokens) is trusted by path and as a pair. The vault's readable
count is the same after every case, and after a `check` sent SIGTERM or SIGKILL at each of its syscalls. Parity:
the word `check` judges is the hook's START `jsauth=` word for the same MAKEFLAGS - the last one before `--`.
"""

import array
import fcntl
import os
import shutil
import subprocess
import sys
import termios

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
            assert code == 0 and verdict == f"verdict  trusted: one FIFO {ident}, 3 token(s) idle in it", verdict
        else:
            assert code == 1 and verdict.startswith(f"verdict  refused: {name.replace(' after --', '')} -"), verdict
    assert os.read(fd, 8) == SEED


def test_inside_a_capture_the_doctor_names_the_policy_and_the_gate(tmp_path, helper, vault):
    _fd, path = vault
    flags, ledger = f" --jobserver-auth=fifo:{path}", str(tmp_path / "ledger.jsonl")
    outside = _doctor(helper, flags).stdout
    assert "not inside one" in outside and "subpool  " not in outside
    gate = tmp_path / "gate"
    gate.write_text("green\n")
    said = {}
    for policy, gate_env in (("ceiling", ""), ("bogus", str(gate)), ("widen", str(tmp_path / "nogate"))):
        env = {"BST_TRACE_JOBSERVER_LEDGER": ledger, "BST_TRACE_JOBSERVER_SUBPOOL": policy}
        if gate_env:
            env["BST_TRACE_JOBSERVER_GATE"] = gate_env
        lines = _doctor(helper, flags, **env).stdout.splitlines()
        said[policy] = (lines[2], lines[3])
    assert said["ceiling"][0].startswith("subpool  ceiling") and "none named" in said["ceiling"][1]
    assert said["bogus"][0].startswith("subpool  adaptive ('bogus' is none of") and "green" in said["bogus"][1]
    assert said["widen"][0].startswith("subpool  widen") and said["widen"][1].startswith("gate     missing")
    os.utime(gate, (1, 1))
    lines = _doctor(helper, flags, BST_TRACE_JOBSERVER_LEDGER=ledger, BST_TRACE_JOBSERVER_GATE=str(gate)).stdout
    assert "gate     stale" in lines and "subpool  adaptive  (" in lines, lines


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
    " --jobserver-auth=fifo:{a} --jobserver-auth=",
    " -j4 -- --jobserver-auth=fifo:{a}",
    " --jobserver-auth=fifo:{b} --jobserver-fds={fd},{fd}",
]


@pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH")
def test_check_judges_the_word_the_hook_writes(tmp_path, helper, vault):
    fd, path = vault
    hook = tmp_path / "hook.so"
    cc = shutil.which("cc") or shutil.which("gcc")
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    pair = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    log = tmp_path / "plane2.log"
    for index, template in enumerate(FLAGS):
        flags = template.format(a=tmp_path / "missing", b=path, fd=pair)
        env = jobserver_peak.clean_env([])
        env.update(MAKEFLAGS=flags)
        check = subprocess.run([helper, "check"], env=env, pass_fds=(pair,), capture_output=True, text=True)
        judged = dict(line.split("\t", 1) for line in check.stdout.splitlines())
        env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(log), BST_TRACE_INVOCATION=f"inv-{index}")
        subprocess.run(["sh", "-c", ":"], env=env, pass_fds=(pair,), check=True)
        start = [line for line in log.read_text().splitlines() if f"inv=inv-{index}" in line][0]
        written = next((word[len("jsauth=") :] for word in start.split(" ") if word.startswith("jsauth=")), "")
        word, _, ident = written.partition("@")
        assert word == judged["auth"], (flags, start)
        assert ident == judged.get("fifo", "\t").split("\t")[0], (flags, start, judged)
    os.close(pair)
    assert _readable(fd) == len(SEED)


def test_the_doctor_help_fits_a_screen():
    env = jobserver_peak.clean_env([])
    env["PYTHONPATH"] = REPO
    out = subprocess.run(
        [sys.executable, "-m", "bga.cli", "jobserver", "doctor", "--help"], env=env, capture_output=True, text=True
    )
    assert out.returncode == 0 and len(out.stdout.splitlines()) <= 66, out.stdout
