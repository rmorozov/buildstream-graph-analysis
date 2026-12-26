"""UX-1855: a ledger row names a token of the pool the shim injected, never a copy a make minted.

S1's repro: an injected pool of 4 (three bytes), the broker and controller auditing it, a make whose Makefile
forces `-j8` and whose two recipes run the `ld.lld` wrapper; the wrappers are SIGKILLed holding tokens. A
launcher stands where the shim does: it holds the pool at fds 3,4 (the spelling make 4.3 gives its minted pipe
too) and exports `BST_TRACE_JOBSERVER_POOL` from the shim's own `injected_pool_id`. The copies write no row and
the broker's `final` reads surplus 0, balanced. Without the `-j8` the tool sits on the injected pool: its rows
are written and the dead holder's tokens refunded. The shim exports that `dev:ino` beside the ledger, unsets an
outer one when its auth names no pool, and each of `run`, `relay`, `relay --attach`, `dtlto` books only it.
"""

import contextlib
import json
import os
import pathlib
import select
import shutil
import signal
import subprocess
import sys
import time

import pytest
import token_fault

from tests import jobserver_peak
from tests.unit.test_bwrap_shim import _fake_bwrap_with_make
from tools.jobserver import _io
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.native_trace import bwrap_shim

pytestmark = pytest.mark.timeout(150)
CEILING = 4
REPO = pathlib.Path(__file__).resolve().parents[2]
# The shim's moment: the pool at 3,4, its dev:ino from the shim's helper, then exec make.
LAUNCH = """import fcntl, os, sys
from tools.native_trace.bwrap_shim import injected_pool_id
r, w = int(sys.argv[1]), int(sys.argv[2])
if r >= 0:
    tr, tw = fcntl.fcntl(r, fcntl.F_DUPFD, 10), fcntl.fcntl(w, fcntl.F_DUPFD, 10)
    os.close(r); os.close(w); os.dup2(tr, 3); os.dup2(tw, 4); os.close(tr); os.close(tw)
os.environ["BST_TRACE_JOBSERVER_POOL"] = injected_pool_id(os.environ["MAKEFLAGS"], ("/", "/"))
os.execvp(sys.argv[3], sys.argv[3:])
"""


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


def _rows(ledger):
    out = []
    for line in ledger.read_text().splitlines() if ledger.exists() else []:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _session_tokens(sid):
    """Every `bga-token` process in make's session: the wrappers that took tokens."""
    pids = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            fields = pathlib.Path(f"/proc/{entry}/stat").read_text().rsplit(")", 1)[1].split()
            comm = pathlib.Path(f"/proc/{entry}/comm").read_text().strip()
        except OSError:
            continue
        if int(fields[3]) == sid and comm == "bga-token":
            pids.append(int(entry))
    return pids


def _s1(tmp_path, helper, make, style, copies):
    """S1, its wrappers SIGKILLed holding tokens: (ld.lld rows, the broker's final row, the widths the tools ran at)."""
    pass_fds, rw = (), (-1, -1)
    if style == "fifo":
        path, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
        auth = f"fifo:{path}"
    else:
        r, w = os.pipe()
        os.write(w, b"+" * (CEILING - 1))
        vault = os.open(f"/proc/self/fd/{r}", os.O_RDWR | os.O_NONBLOCK)
        auth, pass_fds, rw = "3,4", (r, w), (r, w)
    ledger, psi = tmp_path / "ledger.jsonl", tmp_path / "psi"
    psi.write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
    pc = controller_mod.PoolController(
        vault, CEILING, CEILING, str(ledger), {"cpu": str(psi), "memory": str(psi), "broker_owns_audit": True}
    )
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    scratch = {"decisions": str(tmp_path / "dec.jsonl"), "proxies_dir": str(tmp_path / "px"), "raw_log_path": "virtual"}
    bk = broker_mod.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger), scratch=scratch)
    pc.stopped = bk.stopped = True  # no worker threads: stop() audits once
    work = tmp_path / "work"
    work.mkdir()
    (work / "Makefile").write_text(
        ("MAKEFLAGS += -j8\n" if copies else "") + "all: t0 t1\nt0 t1:\n\t+ld.lld\n.PHONY: all t0 t1\n"
    )
    widths = tmp_path / "widths.log"
    jobserver_peak.fake_tool(tmp_path / "bin", "ld.lld", widths, sleep=3)
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, tmp_path / "bin"])
    env.update(
        MAKEFLAGS=f" --jobserver-auth={auth}",
        BGA_TOKEN=helper,
        BST_TRACE_JOBSERVER_LEDGER=str(ledger),
        BST_TRACE_JOBSERVER_AUDITED="1",
        BST_TRACE_JOBSERVER_SUBPOOL="ceiling",
        BST_TRACE_INVOCATION="inv-1",
        PYTHONPATH=str(REPO),
    )
    argv = [sys.executable, "-c", LAUNCH, str(rw[0]), str(rw[1]), make]
    proc = subprocess.Popen(
        argv,
        cwd=work,
        env=env,
        pass_fds=pass_fds,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    for fd in pass_fds:
        os.close(fd)
    try:
        deadline, victims = time.monotonic() + 20, []
        while time.monotonic() < deadline and not victims:
            if copies and widths.exists() and len(widths.read_text().splitlines()) >= 2:
                victims = _session_tokens(proc.pid)
            elif not copies:
                victims = [x["pid"] for x in _rows(ledger) if x["event"] == "acquire" and x["tokens"] > 0][:1]
            time.sleep(0.05)
        for pid in victims:
            os.kill(pid, signal.SIGKILL)
        _, err = proc.communicate(timeout=60)
    finally:
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
    pc.stop()
    bk.stop()
    rows = _rows(ledger)
    os.close(vault)
    assert victims, f"no holder found to kill (ledger: {rows}): {err}"
    final = [x for x in rows if x["event"] == "final" and x["source"] == "broker"][-1]
    ran = [int(line.split()[1]) for line in widths.read_text().splitlines() if line.split()[1].startswith("+")]
    return [x for x in rows if x.get("tool") == "ld.lld"], final, ran


def _makes():
    out = [pytest.param(str(jobserver_peak.client("make")), "fifo", id="make-4.4.1-fifo")]
    out.append(pytest.param(str(jobserver_peak.pinned_make(jobserver_peak.MAKE_43)), "fd", id="make-4.3-fd"))
    return out


@pytest.mark.parametrize(("make", "style"), _makes())
def test_a_copy_a_make_minted_books_no_row_and_mints_no_token(tmp_path, helper, make, style):
    rows, final, ran = _s1(tmp_path, helper, make, style, copies=True)
    assert max(ran) > 1, f"the wrappers held no copies, so nothing was at stake: widths {ran}"
    assert rows == [], f"rows for copies of a pool make minted: {rows}"
    assert final["surplus"] == 0 and final["balanced"] is True, final


def test_a_tool_directly_under_the_injected_pool_books_its_rows(tmp_path, helper):
    make = shutil.which("make") or str(jobserver_peak.client("make"))
    rows, final, _ = _s1(tmp_path, helper, make, "fd", copies=False)
    assert any(x["event"] == "acquire" and x["tokens"] > 0 for x in rows), rows
    assert final["surplus"] == 0 and final["balanced"] is True, final


def _shim_argv(tmp_path, monkeypatch, fd):
    bind_src, bind_dst = str(tmp_path / "src"), "/tmp/.bst-native-trace"
    os.makedirs(bind_src, exist_ok=True)
    monkeypatch.setenv("BST_TRACE_JOBSERVER", os.path.join(bind_src, "jobserver"))
    return bwrap_shim.build_shim_argv(
        real_bwrap=_fake_bwrap_with_make(tmp_path / "rb", tmp_path / "m", bind_dst, "4.3"),
        bst_args=["--unshare-pid", "sh", "-c", "make"],
        bind_src=bind_src,
        bind_dst=bind_dst,
        preload_so=f"{bind_dst}/hook.so",
        trace_log=f"{bind_dst}/t.log",
        jobserver_fd=fd,
        element_kind="make",
        wrapper_dir=str(tmp_path / "wrappers"),
    )


def _pool_words(argv, name="BST_TRACE_JOBSERVER_POOL"):
    """Every `--setenv`/`--unsetenv` of the variable, as (flag, value or None)."""
    out = []
    for i, tok in enumerate(argv[:-1]):
        if tok in ("--setenv", "--unsetenv") and argv[i + 1] == name:
            out.append((tok, argv[i + 2] if tok == "--setenv" else None))
    return out


def test_the_shim_exports_the_dev_ino_of_the_auth_it_injects(tmp_path, monkeypatch):
    r, w = os.pipe()
    try:
        argv = _shim_argv(tmp_path, monkeypatch, r)
        st = os.fstat(r)
    finally:
        os.close(r)
        os.close(w)
    assert _pool_words(argv) == [("--setenv", f"{st.st_dev}:{st.st_ino}")], argv


@pytest.mark.parametrize("name", ["jobserver", "..js"])
def test_a_fifo_under_the_bind_is_read_at_its_host_path(tmp_path, name):
    bind_src, bind_dst = str(tmp_path / "src"), "/tmp/.bst-native-trace"
    os.makedirs(bind_src)
    os.mkfifo(os.path.join(bind_src, name))
    host = os.stat(os.path.join(bind_src, name))
    got = bwrap_shim.injected_pool_id(f"-j4 --jobserver-auth=fifo:{bind_dst}/{name}", (bind_src, bind_dst))
    assert got == f"{host.st_dev}:{host.st_ino}"


@pytest.mark.parametrize("handed", ["the bind's", "another"])
def test_the_pool_is_named_by_its_path_only_when_the_path_is_that_pool(tmp_path, monkeypatch, handed):
    """UX-1844, attack 23: the fd the shim hands in and the FIFO in the bind can be two pools (a proxy's and the global)."""
    fifo = tmp_path / "src" / "jobserver"
    fifo.parent.mkdir()
    for path in (fifo, tmp_path / "other"):
        os.mkfifo(path)
    monkeypatch.setenv("BGA_POOL", "1:1:/outer")  # attack 24: a capture in a capture
    fd = os.open(fifo if handed == "the bind's" else tmp_path / "other", os.O_RDWR)
    try:
        argv, st = _shim_argv(tmp_path, monkeypatch, fd), os.fstat(fd)
    finally:
        os.close(fd)
    named = ("--setenv", f"{st.st_dev}:{st.st_ino}:/tmp/.bst-native-trace/jobserver")
    assert _pool_words(argv, "BGA_POOL") == [named if handed == "the bind's" else ("--unsetenv", None)], argv


def test_an_auth_that_names_no_pool_unsets_an_outer_value_and_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BST_TRACE_JOBSERVER_POOL", "1:1")  # an outer sandbox's
    with open(tmp_path / "plain", "w") as plain:
        argv = _shim_argv(tmp_path, monkeypatch, plain.fileno())
    assert _pool_words(argv) == [("--unsetenv", None)], argv
    assert _pool_words(argv, "BGA_POOL") == [("--unsetenv", None)], argv
    assert "BST_TRACE_JOBSERVER_POOL unset" in capsys.readouterr().err


def _site_argv(site, tmp_path, ctl_r, done_w, pipe, life_r):
    if site == "run":
        return ["run", "--tool", "t", "--cap", "2", "--budget-ms", "200", "--", "true"]
    if site == "relay":
        return ["relay", "2", "--mode", "ceiling", "--", "/bin/sh", "-c", "sleep 0.3"]
    if site == "attach":
        attach = ["relay", "--attach", f"{pipe[0]},{pipe[1]}", "--ctl", str(ctl_r), "--done", str(done_w)]
        return [*attach, "--life", str(life_r)]  # UX-1910: its write end closed, as make's and its children's are
    script = "sleep 0.3"
    jobs = {"common": {"args": ["/bin/sh", "-c", script, "x"]}, "jobs": [{"args": [str(i)]} for i in range(4)]}
    (tmp_path / "jobs.json").write_text(json.dumps(jobs))
    return ["dtlto", "--slots=1", "--cap=3", str(tmp_path / "jobs.json")]


BOOKED = {"run": 2, "relay": 2, "attach": 2, "dtlto": 6}  # rows with tokens: one pair per take, one per dtlto token


@pytest.mark.parametrize("matches", [True, False], ids=["injected", "copy"])
@pytest.mark.parametrize("site", ["run", "relay", "attach", "dtlto"])
def test_each_client_books_only_the_injected_pool(tmp_path, helper, site, matches):
    """A FIFO pool of three bytes: rows with tokens booked only when the variable names it, every byte home."""
    os.mkfifo(tmp_path / "pool")
    vault = os.open(tmp_path / "pool", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    other = os.pipe()
    st = os.fstat(vault if matches else other[0])
    ledger = tmp_path / "ledger.jsonl"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BST_TRACE", "MAKEFLAGS", "BGA_"))}
    env.update(
        MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'pool'}",
        BST_TRACE_JOBSERVER_LEDGER=str(ledger),
        BST_TRACE_JOBSERVER_AUDITED="1",
        BST_TRACE_JOBSERVER_SUBPOOL="ceiling",
        BST_TRACE_JOBSERVER_POOL=f"{st.st_dev}:{st.st_ino}",
    )
    pipe, (ctl_r, ctl_w), (done_r, done_w), (life_r, life_w) = os.pipe(), os.pipe(), os.pipe(), os.pipe()
    fds = (*pipe, ctl_r, done_w, life_r)
    try:
        argv = [helper, *_site_argv(site, tmp_path, ctl_r, done_w, pipe, life_r)]
        proc = subprocess.Popen(argv, env=env, pass_fds=fds, stderr=subprocess.PIPE)
        os.close(life_w)
        if site == "attach":
            os.write(ctl_w, b"++")
            deadline = time.monotonic() + 5
            while not select.select([pipe[0]], [], [], 0.05)[0] and time.monotonic() < deadline:
                pass
            os.write(ctl_w, b"-")
        assert proc.wait(timeout=30) == 0, proc.stderr.read()
        left = len(os.read(vault, 64)) if select.select([vault], [], [], 0)[0] else 0
    finally:
        for fd in (vault, *other, *pipe, ctl_r, ctl_w, done_r, done_w, life_r):
            with contextlib.suppress(OSError):
                os.close(fd)
    booked = [x for x in _rows(ledger) if x.get("tokens", 0) > 0]
    assert left == 3, f"{site}: {left} of 3 bytes home"
    if matches:
        assert len(booked) == BOOKED[site] and sum(x["event"] == "acquire" for x in booked) * 2 == len(booked), booked
    else:
        assert booked == [], f"{site} booked a pool the variable does not name: {booked}"


@pytest.mark.parametrize(
    "flags",
    ["--jobserver-auth=fifo:{v} -- --jobserver-auth=fifo:{o}", "--jobserver-auth=fifo:{o} --jobserver-fds=fifo:{v}"],
    ids=["a variable past --", "a later --jobserver-fds"],
)
def test_the_injected_id_reads_the_auth_make_reads(tmp_path, flags):
    for name in ("v", "o"):
        os.mkfifo(tmp_path / name)
    st = os.stat(tmp_path / "v")
    makeflags = flags.format(v=tmp_path / "v", o=tmp_path / "o")
    assert (
        bwrap_shim.injected_pool_id(makeflags, ("/nonexistent-src", "/nonexistent-dst")) == f"{st.st_dev}:{st.st_ino}"
    )
