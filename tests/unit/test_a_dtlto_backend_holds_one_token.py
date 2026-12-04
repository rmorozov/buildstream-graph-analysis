"""UX-1651: `bga-token dtlto`, lld's ThinLTO distributor, runs one backend per slot lld holds and one per pool
token: under `make -j4` beside two token-holding sleepers its width is 2, and 4 once they exit, on make 4.4's
`fifo:` and make 4.3's pipe. Every token it read goes home behind its `release` row; a real lld 22 link through
it is byte-identical to the in-process one.
"""

import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import time

import pytest
import token_fault

from tests import jobserver_peak
from tools.jobserver import _io
from tools.jobserver.audit import _HolderTail

pytestmark = pytest.mark.timeout(120)
HOLD_S = 1.0  # the sleepers' hold: 16 jobs of 0.3 s at width 2 still leave 8 pending when it ends


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


def _jobs(tmp_path, jobs=16, sleep=0.3, fail=None, first=None):
    """A job file whose backends log `<t> +1` and `<t> -1` around a sleep; job `fail` exits 3."""
    log = tmp_path / "jobs.log"
    script = (
        f'echo "$(date +%s.%N) +1" >> {log}; sleep {sleep}; echo "$(date +%s.%N) -1" >> {log}; '
        f'test "$1" != "{fail}" || exit 3'
    )
    path = tmp_path / "jobs.json"
    common = {"linker_output": "out.so", "args": [first if first is not None else "/bin/sh", "-c", script, "x"]}
    path.write_text(json.dumps({"common": common, "jobs": [{"args": [str(i)], "inputs": []} for i in range(jobs)]}))
    return path, log


def _widths(log, until=None):
    """(peak width over starts before `until`, peak over starts from it on, starts, balance)."""
    events = sorted(
        ((float(t), int(d)) for t, d in (line.split() for line in log.read_text().splitlines())),
        key=lambda event: (event[0], event[1] < 0),
    )
    running = before = after = starts = 0
    for t, delta in events:
        running += delta
        starts += delta > 0
        if delta > 0 and (until is None or t < until):
            before = max(before, running)
        elif delta > 0:
            after = max(after, running)
    return before, after, starts, running


def _pool(tmp_path, tokens):
    path = tmp_path / "pool"
    os.mkfifo(path)
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * tokens)
    return path, fd


def _rows(ledger):
    return [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()] if ledger.exists() else []


def _env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")}
    env.update(extra)
    return env


def _make_beside_sleepers(tmp_path, make, helper, style):
    path, log = _jobs(tmp_path)
    ends, ledger = tmp_path / "ends", tmp_path / "ledger.jsonl"
    (tmp_path / "Makefile").write_text(
        "all: s1 s2 link\n"
        f"s1 s2:\n\tsleep {HOLD_S}; date +%s.%N >> {ends}\n"
        f"link:\n\t+echo \"$$MAKEFLAGS\" > {tmp_path}/flags; {helper} dtlto {path}\n"
        ".PHONY: all s1 s2 link\n"
    )
    argv = [str(make), "-j4", "-C", str(tmp_path)] + ([f"--jobserver-style={style}"] if style else [])
    env = _env(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_INVOCATION="inv-1651")
    proc = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "jobserver" not in proc.stderr, proc.stderr
    first_end = min(float(line) for line in ends.read_text().split())
    auth = re.search(r"--jobserver-auth=(\S+)", (tmp_path / "flags").read_text())
    return _widths(log, first_end), _rows(ledger), auth and auth.group(1)


@pytest.mark.parametrize("arm", ["pinned make 4.4 fifo", "host make pipe"])
def test_beside_two_sleepers_the_width_is_two_then_four(tmp_path, helper, arm):
    if arm == "pinned make 4.4 fifo":
        make, style, form = jobserver_peak.client("make"), "fifo", r"fifo:/\S+"
    else:  # make 4.3 on this container and on CI's runner; a 4.4 is asked for its pipe
        make, form = shutil.which("make"), r"\d+,\d+"
        version = subprocess.run([make, "--version"], capture_output=True, text=True).stdout.split()[2]
        style = "pipe" if tuple(map(int, version.split(".")[:2])) >= (4, 4) else None
    (before, after, starts, balance), rows, auth = _make_beside_sleepers(tmp_path, make, helper, style)
    assert auth and re.fullmatch(form, auth), auth
    assert (starts, balance) == (16, 0)
    assert before == 2, f"{before} backends at once while two sleepers held 2 of make -j4's 3 tokens"
    assert after == 4, f"{after} backends at once once the sleepers exited"
    acquires = [row for row in rows if row["event"] == "acquire"]
    releases = [row for row in rows if row["event"] == "release"]
    assert acquires and all(row["tool"] == "dtlto" and row["tokens"] == 1 for row in acquires + releases), rows
    assert len(acquires) == len(releases), rows
    assert {row["inv"] for row in rows} == {"inv-1651"}


def test_held_slots_start_without_a_token_and_are_never_written(tmp_path, helper):
    path, log = _jobs(tmp_path, jobs=6, sleep=0.2)
    pool, fd = _pool(tmp_path, 0)
    try:
        env = _env(MAKEFLAGS=f"-j4 --jobserver-auth=fifo:{pool}")
        proc = subprocess.run([helper, "dtlto", "--slots=3", str(path)], env=env, capture_output=True, timeout=30)
        assert proc.returncode == 0, proc.stderr
        assert _io._readable_tokens(fd) == 0, "a held slot was written to the pool"
        os.write(fd, b"+")
        log.unlink()
        proc = subprocess.run([helper, "dtlto", "--slots=3", str(path)], env=env, capture_output=True, timeout=30)
        assert proc.returncode == 0, proc.stderr
        assert _widths(log)[0] == 4, "3 held slots and the one token"
        assert _io._readable_tokens(fd) == 1
    finally:
        os.close(fd)


def test_with_no_auth_a_serial_make_runs_the_slots_and_no_make_adds_the_cap(tmp_path, helper):
    path, log = _jobs(tmp_path, jobs=6, sleep=0.2)
    (tmp_path / "Makefile").write_text(f"all:\n\t+{helper} dtlto --slots=2 --cap=3 {path}\n")
    proc = subprocess.run([jobserver_peak.client("make"), "-j1", "-C", str(tmp_path)], env=_env(), timeout=30)
    assert proc.returncode == 0
    assert _widths(log)[0] == 2, "make -j1: the recipe's slots alone"
    log.unlink()
    proc = subprocess.run([helper, "dtlto", "--slots=1", "--cap=2", str(path)], env=_env(), capture_output=True)
    assert proc.returncode == 0 and b"jobserver unavailable" in proc.stderr, proc.stderr
    assert _widths(log)[0] == 3, "outside make: the slots and the cap"


def test_an_empty_compiler_word_needs_compiler(tmp_path, helper):
    path, log = _jobs(tmp_path, jobs=2, sleep=0, first="")
    proc = subprocess.run([helper, "dtlto", str(path)], env=_env(), capture_output=True, text=True)
    assert proc.returncode == 2 and "common.args[0] is empty" in proc.stderr, proc.stderr
    assert not log.exists()
    proc = subprocess.run([helper, "dtlto", "--compiler=/bin/sh", str(path)], env=_env(), capture_output=True)
    assert proc.returncode == 0, proc.stderr
    assert _widths(log)[2] == 2


@pytest.mark.parametrize(
    "text, offset",
    [
        ('{"common": {"args": ["a"]}, "jobs": [}', 37),
        ('{"common": {"args": [1]}, "jobs": []}', 21),
        ('{"common": {"args": ["a\\x"]}, "jobs": []}', 23),
        ('{"common": {"args": ["\\ud800"]}, "jobs": []}', 28),
        ('{"common": {"args": ["a"]}, "jobs": [], "n": 01}', 46),
        ('{"common": {"args": ["a"]}, "jobs": []} x', 40),
        ('{"jobs": []}', 12),
        ('{"common": {"args": ["a"]}, "jobs": [{"args": ["b"]}', 52),
    ],
)
def test_malformed_json_exits_two_naming_the_byte(tmp_path, helper, text, offset):
    path = tmp_path / "bad.json"
    path.write_text(text)
    proc = subprocess.run([helper, "dtlto", str(path)], env=_env(), capture_output=True, text=True)
    assert proc.returncode == 2, proc.stderr
    assert f"malformed at byte {offset}:" in proc.stderr, proc.stderr


def test_a_failing_backend_exits_one_and_every_token_goes_home(tmp_path, helper):
    path, log = _jobs(tmp_path, jobs=8, sleep=0.2, fail=2)
    pool, fd = _pool(tmp_path, 3)
    ledger = tmp_path / "ledger.jsonl"
    try:
        env = _env(MAKEFLAGS=f"--jobserver-auth=fifo:{pool}", BST_TRACE_JOBSERVER_LEDGER=str(ledger))
        proc = subprocess.run([helper, "dtlto", str(path)], env=env, capture_output=True, timeout=30)
        assert proc.returncode == 1, proc.stderr
        assert _io._readable_tokens(fd) == 3, "a token was kept or minted"
    finally:
        os.close(fd)
    before, _, starts, balance = _widths(log)
    assert balance == 0 and before == 4 and starts < 8, "the running ones finish; nothing new starts"
    events = [row["event"] for row in _rows(ledger)]
    assert events.count("acquire") == events.count("release") == 3, events


def test_escapes_and_a_surrogate_pair_reach_argv(tmp_path, helper):
    word = 'a"b\\c/\b\f\n\r\té€\U0001f600'
    out = tmp_path / "out"
    text = json.dumps(
        {"common": {"args": ["/bin/sh", "-c", f'printf %s "$1" > {out}', "x"]}, "jobs": [{"args": [word]}]}
    )
    assert "\\ud83d\\ude00" in text
    (tmp_path / "j.json").write_text(text)
    proc = subprocess.run([helper, "dtlto", str(tmp_path / "j.json")], env=_env(), capture_output=True)
    assert proc.returncode == 0, proc.stderr
    assert out.read_bytes() == word.encode()


def test_a_killed_distributor_leaves_its_tokens_to_the_audit_and_a_signal_returns_them(tmp_path, helper):
    path, log = _jobs(tmp_path, jobs=8, sleep=5)
    pool, fd = _pool(tmp_path, 3)
    ledger = tmp_path / "ledger.jsonl"
    env = _env(MAKEFLAGS=f"--jobserver-auth=fifo:{pool}", BST_TRACE_JOBSERVER_LEDGER=str(ledger))
    env["BST_TRACE_INVOCATION"] = "inv-1651"
    try:
        for sig, held in ((signal.SIGKILL, 3), (signal.SIGTERM, 0)):
            proc = subprocess.Popen([helper, "dtlto", str(path)], env=env, start_new_session=True)
            deadline = time.monotonic() + 10
            while (not log.exists() or len(log.read_text().splitlines()) < 4) and time.monotonic() < deadline:
                time.sleep(0.02)
            assert _io._readable_tokens(fd) == 0, "4 backends: the held slot and all 3 tokens"
            proc.send_signal(sig)
            assert proc.wait(timeout=10) == -sig
            tail = _HolderTail(str(ledger)).refresh()
            assert sum(tokens for _, tokens, _ in tail.values()) == held, tail
            if sig == signal.SIGKILL:
                os.killpg(proc.pid, signal.SIGKILL)  # the orphaned backends
                os.write(fd, b"+++")  # the audit's refill
                ledger.unlink()
                log.unlink()
            else:
                assert _io._readable_tokens(fd) == 3
                assert len(log.read_text().splitlines()) == 4, "a forwarded signal ends the backends; none starts"
    finally:
        os.close(fd)


def _modules(tmp_path, clang, env, count=6, functions=40):
    objs = []
    for m in range(count):
        body = "".join(
            f"unsigned m{m}_f{i}(unsigned x) {{ unsigned a = x; for (int k = 0; k < 64; k++) a = a * {i + 3}u ^ (a >> 3);"
            f" return a + (x ? m{m}_f{(i + 1) % functions}(x - 1) : 0); }}\n"
            for i in range(functions)
        )
        decls = "".join(f"unsigned m{m}_f{i}(unsigned);\n" for i in range(functions))
        (tmp_path / f"m{m}.c").write_text(decls + body + f"unsigned m{m}_entry(unsigned x) {{ return m{m}_f0(x); }}\n")
        subprocess.run([clang, "-O2", "-flto=thin", "-c", f"m{m}.c"], cwd=tmp_path, env=env, check=True)
        objs.append(f"m{m}.o")
    return objs


def test_a_real_lld_link_holds_width_two_beside_sleepers_and_matches_in_process(tmp_path, helper):
    clang, lld, make = (jobserver_peak.client(tool) for tool in ("clang", "ld.lld", "make"))
    env = _env(CLANG_SPAWN_CC1="0")  # the pinned clang runs through its loader: a spawned -cc1 is not clang
    objs = " ".join(_modules(tmp_path, clang, env))
    log, ends = tmp_path / "backends.log", tmp_path / "ends"
    remote = tmp_path / "remote-clang"
    remote.write_text(
        f'#!/bin/sh\necho "$(date +%s.%N) +1" >> {log}\n"{clang}" "$@"; rc=$?\n'
        f'echo "$(date +%s.%N) -1" >> {log}\nexit $rc\n'
    )
    remote.chmod(0o755)
    dtlto = f"--thinlto-distributor={helper} --thinlto-distributor-arg=dtlto --thinlto-remote-compiler={remote}"
    (tmp_path / "Makefile").write_text(
        "all: s1 s2 out.so\n"
        f"s1 s2:\n\tsleep 3; date +%s.%N >> {ends}\n"
        f"out.so:\n\t+{lld} {dtlto} -shared -o $@ {objs}\n"
        ".PHONY: all s1 s2 out.so\n"
    )
    proc = subprocess.run([make, "-j4", "-C", str(tmp_path)], env=env, capture_output=True, text=True, timeout=90)
    assert proc.returncode == 0, proc.stderr
    subprocess.run([lld, "--thinlto-jobs=1", "-shared", "-o", "inproc.so", *objs.split()], cwd=tmp_path, check=True)
    before, after, starts, balance = _widths(log, min(float(line) for line in ends.read_text().split()))
    assert (starts, balance, after) == (6, 0, 0), "every backend ran while the sleepers held their tokens"
    assert before == 2, f"{before} backends at once beside two sleepers under make -j4"
    assert pathlib.Path(tmp_path / "out.so").read_bytes() == (tmp_path / "inproc.so").read_bytes()
