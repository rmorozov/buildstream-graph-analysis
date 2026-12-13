"""UX-1651: `bga-token dtlto`, lld's ThinLTO distributor, runs one backend per slot lld holds and one per pool
token: under `make -j4` beside two token-holding sleepers its width is 2, and 4 once they exit, on make 4.4's
`fifo:` and make 4.3's pipe. Every token it read goes home behind its `release` row; a real lld 22 link through
it is byte-identical to the in-process one. No width rests on wall time: backends wait on each other's starts
(`waits`), sleepers on a file a backend or the link writes, each wait bounded so a mutation reads red, not hung.
"""

import contextlib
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
BOUND = 'i=0; while {cond} && [ "$i" -lt 200 ]; do sleep 0.05; i=$((i+1)); done'  # 10 s, then go on


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


def _jobs(tmp_path, jobs=16, sleep=0.1, fail=None, first=None, waits=(), release=None, hold=None, name="jobs"):
    """A job file whose backends log `<t> +1` and `<t> -1` around a sleep; job `fail` exits 3. Each `(lo, hi)` of
    `waits`: jobs lo..hi-1 wait for hi starts. Job `release` writes `release` as it starts; `hold`: all wait for it."""
    log = tmp_path / f"{name}.log"
    script = f'echo "$(date +%s.%N) +1" >> {log}; '
    if release is not None:
        script += f'[ "$1" != {release} ] || : > {tmp_path}/release; '
    if waits:
        arms = " ".join(f"{'|'.join(map(str, range(lo, hi)))}) w={hi};;" for lo, hi in waits)
        script += f'w=0; case "$1" in {arms} esac; ' + BOUND.format(cond=f'[ "$(grep -c + {log})" -lt "$w" ]') + "; "
    if hold:
        script += BOUND.format(cond=f"[ ! -e {hold} ]") + "; "
    script += f'sleep {sleep}; echo "$(date +%s.%N) -1" >> {log}; test "$1" != "{fail}" || exit 3'
    path = tmp_path / f"{name}.json"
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
    path, log = _jobs(tmp_path, waits=((0, 2), (8, 12)), release=6)  # the 7th start frees the sleepers
    ends, ledger = tmp_path / "ends", tmp_path / "ledger.jsonl"
    hold = BOUND.format(cond=f"[ ! -e {tmp_path}/release ]").replace("$", "$$")
    (tmp_path / "Makefile").write_text(
        "all: s1 s2 link\n"
        f"s1 s2:\n\t{hold}; date +%s.%N >> {ends}\n"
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
    path, log = _jobs(tmp_path, jobs=6, waits=((0, 3),))
    pool, fd = _pool(tmp_path, 0)
    try:
        env = _env(MAKEFLAGS=f"-j4 --jobserver-auth=fifo:{pool}")
        proc = subprocess.run([helper, "dtlto", "--slots=3", str(path)], env=env, capture_output=True, timeout=30)
        assert proc.returncode == 0, proc.stderr
        assert _widths(log)[0] == 3
        assert _io._readable_tokens(fd) == 0, "a held slot was written to the pool"
        os.write(fd, b"+")
        path, log = _jobs(tmp_path, jobs=6, waits=((0, 4),), name="one-token")
        proc = subprocess.run([helper, "dtlto", "--slots=3", str(path)], env=env, capture_output=True, timeout=30)
        assert proc.returncode == 0, proc.stderr
        assert _widths(log)[0] == 4, "3 held slots and the one token"
        assert _io._readable_tokens(fd) == 1
    finally:
        os.close(fd)


def test_with_no_auth_a_serial_make_runs_the_slots_and_no_make_adds_the_cap(tmp_path, helper):
    path, log = _jobs(tmp_path, jobs=6, waits=((0, 2),))
    (tmp_path / "Makefile").write_text(f"all:\n\t+{helper} dtlto --slots=2 --cap=3 {path}\n")
    proc = subprocess.run([jobserver_peak.client("make"), "-j1", "-C", str(tmp_path)], env=_env(), timeout=30)
    assert proc.returncode == 0
    assert _widths(log)[0] == 2, "make -j1: the recipe's slots alone"
    path, log = _jobs(tmp_path, jobs=6, waits=((0, 3),), name="no-make")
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
    path, log = _jobs(tmp_path, jobs=8, fail=2, waits=((0, 4),))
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


def test_a_token_stays_out_while_its_backend_runs_with_none_pending(tmp_path, helper):
    go = tmp_path / "go"
    path, log = _jobs(tmp_path, jobs=4, hold=go)
    pool, fd = _pool(tmp_path, 3)
    ledger = tmp_path / "ledger.jsonl"
    env = _env(MAKEFLAGS=f"--jobserver-auth=fifo:{pool}", BST_TRACE_JOBSERVER_LEDGER=str(ledger))
    try:
        proc = subprocess.Popen([helper, "dtlto", str(path)], env=env)
        deadline = time.monotonic() + 10
        while (not log.exists() or len(log.read_text().splitlines()) < 4) and time.monotonic() < deadline:
            time.sleep(0.02)
        time.sleep(0.1)  # the distributor's next step, where an early give-back would land
        events = [row["event"] for row in _rows(ledger)]
        assert (_io._readable_tokens(fd), events.count("release")) == (0, 0), "nothing pending, 4 backends on 3 tokens"
        go.touch()
        assert proc.wait(timeout=20) == 0
        assert _io._readable_tokens(fd) == 3
    finally:
        os.close(fd)


def _mask_and_ignored(argv, env):
    """A backend's own `SigBlk`/`SigIgn`, no shell between: SIGUSR1 blocked and SIGCHLD ignored at entry."""

    def entry():
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1})
        signal.signal(signal.SIGCHLD, signal.SIG_IGN)

    proc = subprocess.run(argv, env=env, capture_output=True, text=True, preexec_fn=entry, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def test_a_backend_gets_the_entry_mask_and_chld_back(tmp_path, helper):
    grep = ["grep", "-E", "^Sig(Blk|Ign)", "/proc/self/status"]
    (tmp_path / "j.json").write_text(json.dumps({"common": {"args": grep}, "jobs": [{"args": []}]}))
    entry = _mask_and_ignored(grep, _env())
    assert "SigBlk:\t0000000000000200" in entry, entry  # SIGUSR1's bit: the control read what it set
    assert _mask_and_ignored([helper, "dtlto", str(tmp_path / "j.json")], _env()) == entry


def test_a_refused_acquire_row_sends_the_token_home(tmp_path, helper):
    path, log = _jobs(tmp_path, jobs=6, sleep=0.3)
    pool, fd = _pool(tmp_path, 3)
    env = _env(MAKEFLAGS=f"--jobserver-auth=fifo:{pool}", BST_TRACE_JOBSERVER_LEDGER="/dev/full")
    env["BST_TRACE_JOBSERVER_AUDITED"] = "1"  # a held token whose release is refused would stay out
    try:
        proc = subprocess.run([helper, "dtlto", str(path)], env=env, capture_output=True, text=True, timeout=30)
        assert proc.returncode == 0, proc.stderr
        assert _io._readable_tokens(fd) == 3, "a token read under a refused row stayed out"
    finally:
        os.close(fd)
    assert _widths(log)[0] == 1, "no row, no token: the held slot alone"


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
    pair = BOUND.format(cond=f'[ "$(grep -c + {log})" -lt 2 ]')  # the first two overlap however slow the box
    remote.write_text(
        f'#!/bin/sh\necho "$(date +%s.%N) +1" >> {log}\n{pair}\n"{clang}" "$@"; rc=$?\n'
        f'echo "$(date +%s.%N) -1" >> {log}\nexit $rc\n'
    )
    remote.chmod(0o755)
    dtlto = f"--thinlto-distributor={helper} --thinlto-distributor-arg=dtlto --thinlto-remote-compiler={remote}"
    (tmp_path / "Makefile").write_text(
        "all: s1 s2 out.so\n"
        f"s1 s2:\n\t{BOUND.format(cond=f'[ ! -e {tmp_path}/out.so ]').replace('$', '$$')}; date +%s.%N >> {ends}\n"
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


def _alive(pid):
    try:
        return pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (FileNotFoundError, ProcessLookupError):
        return False


def test_a_killed_parent_takes_the_distributor_and_its_backends_and_the_pool_is_whole(tmp_path, helper):
    """The distributor's parent (lld) SIGKILLed mid-run under make 4.4 -j4: no backend starts after it, every
    backend and the distributor end, and the pool reads make's 3 tokens again while `s1` still runs."""
    go, done, pids, log = tmp_path / "go", tmp_path / "done", tmp_path / "pids", tmp_path / "jobs.log"
    script = (
        f'echo "$$ $PPID" >> {pids}; echo "$(date +%s.%N) +1" >> {log}; '
        + BOUND.format(cond=f"[ ! -e {go} ]")
        + f'; echo "$(date +%s.%N) -1" >> {log}'
    )
    path = tmp_path / "jobs.json"
    jobs = [{"args": [str(i)], "inputs": []} for i in range(12)]
    path.write_text(json.dumps({"common": {"args": ["/bin/sh", "-c", script, "x"]}, "jobs": jobs}))
    hold = BOUND.format(cond=f"[ ! -e {done} ]").replace("$", "$$")
    (tmp_path / "Makefile").write_text(
        "all: s1 link\n"
        f"s1:\n\t{hold}\n"
        f'link:\n\t+@echo "$$$$ $$MAKEFLAGS" > {tmp_path}/flags; {helper} dtlto {path}; echo end\n'
        ".PHONY: all s1 link\n"
    )
    argv = [str(jobserver_peak.client("make")), "-j4", "--jobserver-style=fifo", "-C", str(tmp_path)]
    mk = subprocess.Popen(
        argv, env=_env(), start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    fd = -1
    try:
        deadline = time.monotonic() + 10
        while (not log.exists() or len(log.read_text().splitlines()) < 3) and time.monotonic() < deadline:  # started
            time.sleep(0.02)
        parent, flags = (tmp_path / "flags").read_text().split(" ", 1)
        fd = os.open(re.search(r"--jobserver-auth=fifo:(\S+)", flags).group(1), os.O_RDWR | os.O_NONBLOCK)
        assert len(pids.read_text().splitlines()) == 3 and _io._readable_tokens(fd) == 0, "s1, a held slot, 2 tokens"
        distributor = int(pids.read_text().split()[1])
        os.kill(int(parent), signal.SIGKILL)
        killed = time.time()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            backends = [int(line.split()[0]) for line in pids.read_text().splitlines()]
            if not any(map(_alive, [*backends, distributor])) and _io._readable_tokens(fd) == 3:
                break
            time.sleep(0.02)
        time.sleep(0.2)  # where an orphan would start the next pending backend on a freed token
        starts = [float(t) for t, d in (line.split() for line in log.read_text().splitlines()) if d == "+1"]
        assert not [t for t in starts if t > killed], f"of {len(starts)} backends, some started after the kill"
        assert not [p for p in [*backends, distributor] if _alive(p)], "a backend or the distributor outlived lld"
        assert _io._readable_tokens(fd) == 3, "make -j4 with s1 alone running: 3 tokens in the pool"
    finally:
        done.touch()
        go.touch()
        if fd >= 0:
            os.close(fd)
        mk.wait(timeout=20)
        with contextlib.suppress(ProcessLookupError):
            os.killpg(mk.pid, signal.SIGKILL)


def test_the_width_series_adds_a_distributors_one_token_rows():
    """Codex on #376: three one-token acquires then three releases read widths 1 2 3 2 1 0, not 1 1 1 0."""
    from tools.bst_native_build_tracer import summarize_jobserver_tokens_by_element

    t0, pid, element = 1_700_000_000.0, 4001, "app.bst"
    rows = [
        {"event": e, "tool": "dtlto", "pid": pid, "tokens": 1, "t": t0 + i}
        for i, e in enumerate(["acquire"] * 3 + ["release"] * 3)
    ]
    by_element, _ = summarize_jobserver_tokens_by_element(
        rows, {pid: element}, {element: {pid}}, {element: int((t0 + 9) * 1e6)}
    )
    assert [w for _, w in by_element[element]["tokens_held_series"]] == [1, 2, 3, 2, 1, 0]
