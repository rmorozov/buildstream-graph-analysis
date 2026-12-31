"""UX-1854: a make that mints its own pool is fed from ours.

`jsgate.so` (this tree's, built by `prebuilt.jsgate_argv`) is preloaded into 4.2.1, 4.3 and 4.4.1 (pins staged
on first use, 4.3 upstream's `MAKE_43`). An outer make -j4 of the same version mints the pool of 4 and runs one `+`
recipe: an inner make forcing -j8 by one spelling of design §1, 12 jobs of 0.4 s, each logging its start and end.
Gated, the inner make peaks at 4 (and above 1) where plain peaks 8; rc and the jobs run are plain's; neither make
prints an `INTERNAL` line, so the inner make counted its seed home and the outer every token. A serial recursion
under a forced -j8 top feeds both sub-makes past 1; a make that never asks for a token, a seed after a `$(shell)`
pipe, a remade makefile (make re-execs itself) and a bga vault under the outer make hold the same claims. 4.2.1
mints only on an argv -jN. A relay gone before the stop or inside it still leaves make its seed. A compiled stand-in
for make holds the seed rules (a return needs a read in this process, `__read_chk` included; a process not named
make is left alone; a closed pipe's number is not the pool), and recipes and the relay hold only their own fds.
A 4.4.1 make a SIGINT or SIGHUP kills refills nothing its orphaned sub-make reads (4.3 the control), and a soft
fd limit of 512 still gates. Under `BST_TRACE_JOBSERVER_SUBPOOL=off` the gate feeds nothing: the forced -j8
mints a pool of its own beside ours, as plain (UX-1856, Codex on #417). UX-2059: a gated wrapped -j8 peaks at its
pool's 4 on 4.2.1, 4.3 and 4.4.1, and so do two `+` sub-makes under a top whose stdin is closed; each cell first has
`bga-token gate` answer yes, and counts the wrapper's gate verdicts. An auth naming a closed fd 0 keeps it closed.
With stdio closed no token verb's pool, vault, ctl, done or L sits on fds 0-2, so a sub relay stopped across the
top's stop, an orphan's late token and say()'s line under a low fd limit leave the vault its seed (J2).
"""

import array
import contextlib
import fcntl
import os
import pathlib
import resource
import shutil
import signal
import subprocess
import sys
import termios
import threading
import time

import pytest
import token_fault

from tests import jobserver_peak
from tools import compat_clients, nix_store_fetch
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(300)
STAGED = {
    "4.4.1": lambda: compat_clients.PINS["make"][0],
    "4.2.1": lambda: nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"],
    "4.3": lambda: jobserver_peak.MAKE_43,
}
JOB = 'echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.4; echo "$$(date +%s.%N) -1" >> $(LOG)'
# (make, cell, the inner make's arguments, the inner Makefile's first lines): every spelling plain peaks at 8 on.
CELLS = [
    ("4.2.1", "argv -j8", "-j8", ""),
    ("4.3", "argv -j8", "-j8", ""),
    ("4.3", "UX-1848", "'MAKEFLAGS=-j$$(N)' N=8", ""),
    ("4.3", "UX-1846", "--eval=MAKEFLAGS+=-j8", ""),
    ("4.3", "eval GNUMAKEFLAGS", "--eval=GNUMAKEFLAGS=-j8", ""),
    ("4.3", "argv GNUMAKEFLAGS", "GNUMAKEFLAGS=-j8", ""),
    ("4.3", "Makefile +=", "", "MAKEFLAGS += -j8\n"),
    ("4.3", "Makefile += $(N)", "N=8", "MAKEFLAGS += -j$(N)\n"),
    ("4.3", "after a $(shell) pipe", "", "N := $(shell echo 8)\nMAKEFLAGS += -j$(N)\n"),
    ("4.4.1", "argv -j8", "-j8", ""),
    ("4.4.1", "UX-1848", "'MAKEFLAGS=-j$$(N)' N=8", ""),
    ("4.4.1", "argv MAKEFLAGS+=-j8", "MAKEFLAGS+=-j8", ""),
    ("4.4.1", "Makefile +=", "", "MAKEFLAGS += -j8\n"),
    ("4.4.1", "Makefile += $(N)", "N=8", "MAKEFLAGS += -j$(N)\n"),
    ("4.4.1", "after a $(shell) pipe", "", "N := $(shell echo 8)\nMAKEFLAGS += -j$(N)\n"),
]


@pytest.fixture(scope="module")
def gate(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("jsgate") / "jsgate.so"
    built = subprocess.run(prebuilt.jsgate_argv(cc, str(out)), capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return str(out)


def gate_says_yes(make, helper, gate, scratch):
    """`make`, once `bga-token gate make -- MAKE` answers yes under `gate` and a FIFO pool: a gated cell never reads the
    relay instead (UX-2059: the verb takes only a preload named `/jsgate.so`)."""
    fifo = pathlib.Path(scratch) / "gate-probe-pool"
    if not fifo.exists():
        os.mkfifo(fifo)
    env = dict(
        jobserver_peak.clean_env([]), LD_PRELOAD=gate, BGA_TOKEN=helper, MAKEFLAGS=f" --jobserver-auth=fifo:{fifo}"
    )
    env.pop("BST_TRACE_JSGATE", None)
    done = subprocess.run([helper, "gate", "make", "--", str(make)], env=env, capture_output=True, timeout=30)
    assert done.returncode == 0, f"`bga-token gate` says no for {make} under {gate}: the cell would read the relay"
    return str(make)


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module")
def makes(tmp_path_factory):
    """`makes(version)`: a directory whose `make` is that version, argv[0] `make` so `$(MAKE)` finds it on PATH."""
    staged = {}

    def stage(version):
        if version in staged:
            return staged[version]
        out = tmp_path_factory.mktemp(f"make-{version}")
        saved = compat_clients.PINS["make"]
        compat_clients.PINS["make"] = (STAGED[version](), "bin/make")
        try:
            shim = jobserver_peak.client("make")
        finally:
            compat_clients.PINS["make"] = saved
        (out / "make").write_text(pathlib.Path(shim).read_text().replace('--argv0 "$0"', "--argv0 make"))
        (out / "make").chmod(0o755)
        staged[version] = out
        return out

    return stage


def _env(make_dir, helper, gate, flags=None, extra=None):
    env = jobserver_peak.clean_env([make_dir])
    for name in [n for n in env if n.startswith("BST_TRACE_") or n == "LD_PRELOAD"]:
        env.pop(name)
    env["BGA_TOKEN"] = helper  # both arms: the preload is the only difference
    if gate:
        env["LD_PRELOAD"] = gate
    if flags:
        env["MAKEFLAGS"] = flags
    env.update(extra or {})
    return env


def _jobs(path, jobs, top="", tail=""):
    names = " ".join(f"t{i}" for i in range(jobs))
    path.write_text(f"{top}J := {names}\nall: $(J)\n$(J): ; @{JOB}\n.PHONY: all $(J)\n{tail}")


def _make(work, make_dir, env, outer):
    proc = subprocess.run(
        ["make", "-f", "o.mk", *outer],
        executable=str(make_dir / "make"),
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return proc.returncode, proc.stderr


def _peak(log):
    """(peak, jobs run, balance): 0 jobs when none ran."""
    if not log.exists():
        return 0, 0, 0
    top, widths, running = jobserver_peak.peak(log)
    return top, len(widths), running


def _cell(tmp, make_dir, helper, gate, args, top, jobs=12, flags=None, outer=("-j4",), tail="", extra=None, pre=""):
    """One arm: (rc, peak, jobs run, stderr) of the inner make under the outer one."""
    work = tmp / ("gated" if gate else "plain")
    work.mkdir()
    log = work / "jobs.log"
    _jobs(work / "in.mk", jobs, top, tail)
    (work / "o.mk").write_text(f"all: ; +@{pre}$(MAKE) -f in.mk --no-print-directory LOG={log} {args}\n")
    rc, err = _make(work, make_dir, _env(make_dir, helper, gate, flags, extra), outer)
    peak, ran, running = _peak(log)
    assert running == 0, f"a job started and never ended: {err}"
    return rc, peak, ran, err


def _no_internal(*errs):
    for err in errs:
        assert "INTERNAL" not in err, err


@pytest.mark.parametrize("remade", [False, True], ids=["", "remade"])
@pytest.mark.parametrize("version, cell, args, top", CELLS, ids=[f"{v}-{c}" for v, c, _, _ in CELLS])
def test_a_forced_width_peaks_at_the_pool_and_runs_as_plain(
    tmp_path, makes, helper, gate, version, cell, args, top, remade
):
    make_dir = makes(version)
    if remade:  # make re-execs itself on a remade makefile, and the gate must hold across the exec
        top, tail = top + "include inc.mk\n", "inc.mk: ; @echo 'X := 1' > $@\n"
    else:
        tail = ""
    rc, peak, ran, err = _cell(tmp_path, make_dir, helper, None, args, top, tail=tail)
    assert (rc, peak, ran) == (0, 8, 12), f"plain {version} {cell}: the premise, a pool of 8 minted\n{err}"
    g_rc, g_peak, g_ran, g_err = _cell(tmp_path, make_dir, helper, gate, args, top, tail=tail)
    assert 1 < g_peak <= 4, f"gated {version} {cell} peaked at {g_peak} under a pool of 4\n{g_err}"
    assert (g_rc, g_ran) == (rc, ran), g_err
    _no_internal(err, g_err)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_subpool_off_leaves_a_forced_width_its_own_pool(tmp_path, makes, helper, gate, version):
    make_dir = makes(version)
    off = {"BST_TRACE_JOBSERVER_SUBPOOL": "off"}
    rc, peak, ran, err = _cell(tmp_path, make_dir, helper, None, "-j8", "", extra=off)
    assert (rc, peak, ran) == (0, 8, 12), f"plain {version}: the premise, a pool of 8 minted\n{err}"
    g_rc, g_peak, g_ran, g_err = _cell(tmp_path, make_dir, helper, gate, "-j8", "", extra=off)
    assert (g_rc, g_peak, g_ran) == (0, 8, 12), f"gated {version} under subpool off peaked at {g_peak}\n{g_err}"
    _no_internal(err, g_err)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_serial_recursion_under_a_forced_top_feeds_its_sub_makes(tmp_path, makes, helper, gate, version):
    make_dir = makes(version)
    peaks, errs = {}, []
    for arm in (None, gate):
        work = tmp_path / ("gated" if arm else "plain")
        logs = {sub: work / f"{sub}.log" for sub in "ab"}
        for sub, log in logs.items():
            (work / sub).mkdir(parents=True)
            _jobs(work / sub / "Makefile", 8, f"LOG := {log}\n")
        (work / "top.mk").write_text("all: ; $(MAKE) -C a --no-print-directory && $(MAKE) -C b --no-print-directory\n")
        (work / "o.mk").write_text("all: ; +@$(MAKE) -f top.mk --no-print-directory -j8\n")
        rc, err = _make(work, make_dir, _env(make_dir, helper, arm), ("-j4",))
        assert rc == 0, err
        errs.append(err)
        peaks[bool(arm)] = {sub: _peak(log)[:2] for sub, log in logs.items()}
    assert peaks[False] == {"a": (8, 8), "b": (8, 8)}, f"plain {version}: the premise, {peaks[False]}"
    for sub, (peak, ran) in peaks[True].items():
        assert 1 < peak <= 4 and ran == 8, f"gated {version}: sub-make {sub} peaked at {peak}, ran {ran}"
    _no_internal(*errs)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_make_that_never_asks_for_a_token_counts_its_seed_home(tmp_path, makes, helper, gate, version):
    make_dir = makes(version)
    arms = [_cell(tmp_path, make_dir, helper, arm, "-j8", "", jobs=1) for arm in (None, gate)]
    assert [arm[:3] for arm in arms] == [(0, 1, 1), (0, 1, 1)], arms
    _no_internal(*(arm[3] for arm in arms))


def test_a_bga_vault_under_the_outer_make_gets_its_own_bytes_back(tmp_path, makes, helper, gate):
    make_dir = makes("4.4.1")  # 4.3 reads no fifo auth
    for arm in (None, gate):
        vault = tmp_path / f"vault-{bool(arm)}"
        os.mkfifo(vault)
        fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
        try:
            os.write(fd, b"abc")
            flags = f" -j4 --jobserver-auth=fifo:{vault}"
            rc, peak, ran, err = _cell(tmp_path, make_dir, helper, arm, "-j8", "", flags=flags, outer=())
            back = os.read(fd, 64)
        finally:
            os.close(fd)
        assert (rc, ran) == (0, 12), err
        assert sorted(back) == sorted(b"abc"), f"the vault's own bytes, back: {back!r}"
        assert peak == 8 if arm is None else 1 < peak <= 4, f"{'gated' if arm else 'plain'} peak {peak}\n{err}"
        _no_internal(err)


# A stand-in relay. Never `r`: `gone` exits; `held` execs the helper 1.5 s late; `no attach`, `vault` and `done`
# exec it into one of its early refusals. `r`, then: `handshake` reads ctl to the stop byte and exits unrefilled
# (a relay SIGKILLed inside the stop); `answer` exits; `mute` never reads ctl nor closes done until ctl hangs
# up. The helper behind a proxy: `late r` passes its `r` at 1.1 s; `stop after r` SIGSTOPs it at its `r`,
# SIGCONT at 3 s.
FAKE_RELAY = """#!{python}
import os, signal, sys, time
start, mode, argv = time.monotonic(), os.environ["FAKE_RELAY"], sys.argv
ctl, done = int(argv[argv.index("--ctl") + 1]), int(argv[argv.index("--done") + 1])
pool, vault = argv[argv.index("--attach") + 1], int(os.environ["MAKEFLAGS"].rsplit(",", 1)[1])
helper = os.environ.get("FAKE_HELPER", "")
real = [helper, *argv[1:]]
if mode in ("handshake", "answer", "mute"):
    os.write(done, b"r")
while mode == "handshake":
    got = os.read(ctl, 64)
    if not got or got.strip(b"+"):
        break
if mode == "mute":
    import select
    hup = select.poll()
    hup.register(ctl, select.POLLHUP)
    while not any(ev & select.POLLHUP for _, ev in hup.poll(60000)):
        pass
if mode == "held":
    time.sleep(1.5)
if mode == "no attach":
    real[real.index("--attach") + 1] = "fifo:/nonexistent"
if mode in ("vault", "done"):  # a trusted vault (UX-2059: one O_RDWR fd) on the pool's or done's pipe
    same = os.open(f"/proc/self/fd/{{int(pool.split(',')[0]) if mode == 'vault' else done}}", os.O_RDWR)
    os.set_inheritable(same, True)
    os.environ["MAKEFLAGS"] = f" --jobserver-auth={{same}},{{same}}"
if mode in ("held", "no attach", "vault", "done"):
    os.execv(helper, real)
if mode in ("late r", "stop after r"):
    mine, theirs = os.pipe()
    real[real.index("--done") + 1] = str(theirs)
    pid = os.fork()
    if pid == 0:
        os.set_inheritable(theirs, True)
        os.execv(helper, real)
    for fd in {{ctl, vault, int(pool.split(",")[0]), theirs}}:
        os.close(fd)
    said = os.read(mine, 1)
    time.sleep(max(0.0, 1.1 - (time.monotonic() - start)) if mode == "late r" else 0)
    try:
        os.write(done, said)
    except OSError:
        pass
    if mode == "stop after r":
        os.kill(pid, signal.SIGSTOP)
        time.sleep(3)
        os.kill(pid, signal.SIGCONT)
    while os.read(mine, 64):
        pass
    os.waitpid(pid, 0)
"""


def _stand_in(tmp_path, helper, mode):
    """`$BGA_TOKEN` and its environment for one stand-in mode."""
    fake = tmp_path / "relay"
    fake.write_text(FAKE_RELAY.format(python=sys.executable))
    fake.chmod(0o755)
    return str(fake), {"FAKE_RELAY": mode, "FAKE_HELPER": helper}


@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
@pytest.mark.parametrize("relay", ["gone", "handshake"])
def test_a_relay_that_dies_leaves_make_its_seed(tmp_path, makes, helper, gate, version, relay):
    token, extra = _stand_in(tmp_path, helper, relay)
    rc, peak, ran, err = _cell(tmp_path, makes(version), token, gate, "-j8", "", extra=extra)
    assert (rc, ran) == (0, 12), err
    _no_internal(err)


ANSWER_S = 1.0  # jsgate.c's ANSWER_MS
UNANSWERED = ["/bin/false", "no attach", "vault", "done", "held", "late r"]
DEADLINE = ("held", "late r")  # the relay lives past ANSWER_MS; the rest exit, measured 0.003-0.024 s after the parse
EXIT_S = 0.5
SLACK_S = 0.1  # past ANSWER_MS and past what the same start costs beside it with no wait


def _first_start(log):
    return min(float(line.split()[0]) for line in log.read_text().splitlines() if line.endswith("+1"))


def _start(tmp_path, make_dir, gate, token, extra, jobs):
    """((rc, peak, ran, stderr), seconds from make's parse to its first job) of one gated cell."""
    tmp_path.mkdir(exist_ok=True)
    stamp = tmp_path / "t0"
    top = f"T0 := $(shell date +%s.%N > {stamp})\n"  # parsed before the seed
    cell = _cell(tmp_path, make_dir, token, gate, "-j8", top, jobs=jobs, extra=extra)
    return cell, _first_start(tmp_path / "gated" / "jobs.log") - float(stamp.read_text())


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
@pytest.mark.parametrize("relay", UNANSWERED)
def test_a_relay_that_does_not_answer_r_leaves_make_on_its_own_slot_with_one_line(
    tmp_path, makes, helper, gate, version, relay
):
    """UX-1926, UX-1859: no `r` within ANSWER_MS of the spawn, whether the relay exits, refuses, or is held: the gate
    fails closed - the seed swallowed, make on its own slot - one line names the make, and no `attached` row."""
    token, extra = ("/bin/false", {}) if relay == "/bin/false" else _stand_in(tmp_path, helper, relay)
    ledger = tmp_path / "ledger.jsonl"
    extra.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger))
    (rc, peak, ran, err), spawn = _start(tmp_path, makes(version), gate, token, extra, 12)
    assert (rc, ran, peak) == (0, 12, 1), f"{relay}: rc {rc}, {ran} jobs, peak {peak}\n{err}"
    assert err.count("runs on its own slot") == 1, f"{relay}: {err}"
    rows = ledger.read_text().splitlines() if ledger.exists() else []
    assert not [row for row in rows if '"attached"' in row], f"{relay}: an ungated make was named {rows}"
    if relay in DEADLINE:
        _held_to_the_deadline(tmp_path, makes(version), gate, token, extra, spawn)
    else:  # an exit is seen at once, not after ANSWER_MS
        assert spawn < EXIT_S, f"{relay}: the first job started {spawn:.3f} s after the parse (bound {EXIT_S})"
    _no_internal(err)


def _held_to_the_deadline(tmp_path, make_dir, gate, token, extra, spawn):
    """UX-4601: each start is judged by one beside it whose relay exits at once, so a busy runner is in both. A load
    that falls on one alone is read again: it only adds, while a gate that waits too long is late in every pair."""
    pairs = []
    for again in range(3):
        if again:
            _, spawn = _start(tmp_path / f"again-{again}", make_dir, gate, token, extra, 1)
        _, control = _start(tmp_path / f"control-{again}", make_dir, gate, "/bin/false", {}, 1)
        pairs.append((round(spawn, 3), round(control, 3)))
        if spawn - control < ANSWER_S + SLACK_S:
            return
    pytest.fail(f"the first job started over {ANSWER_S + SLACK_S} s later than with no wait, (s, control s): {pairs}")


def _vaulted(tmp_path, make_dir, version, token, gate, width, extra, noproc=False, during=None, makefile=None):
    """The inner make alone under a vault of 3 this test holds: (rc, peak, jobs run, stderr, max(running + free),
    [(time, running + free)]). `noproc`: a fifo auth, /proc masked; `during(log, vault)` runs while make does, `vault`
    this test's own description; `makefile` replaces the 12 jobs."""
    work, vault = tmp_path / "work", tmp_path / "vault"
    work.mkdir()
    log = work / "jobs.log"
    if makefile:
        (work / "in.mk").write_text(makefile)
    else:
        _jobs(work / "in.mk", 12)
    os.mkfifo(vault)
    held = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    pair = os.open(vault, os.O_RDWR) if version != "4.4.1" and not noproc else None
    os.write(held, b"+++")
    flags = f" -j4 --jobserver-auth={f'fifo:{vault}' if pair is None else f'{pair},{pair}'}"
    samples, done = [], threading.Event()

    def sample():
        free = array.array("i", [0])
        while not done.is_set():
            fcntl.ioctl(held, termios.FIONREAD, free)
            samples.append((time.time(), free[0]))
            time.sleep(0.005)

    sampler = threading.Thread(target=sample)
    sampler.start()
    err_file = open(tmp_path / "stderr", "w")  # a file: a stopped relay holds make's stderr open
    try:
        argv = ["make", "-f", "in.mk", "--no-print-directory", f"LOG={log}", width]
        if noproc:  # a tmpfs over /proc in a user namespace of its own: no root needed
            mask = 'mount -t tmpfs none /proc && exec "$@"'
            argv = ["unshare", "-Urm", "sh", "-c", mask, "sh", str(make_dir / "make"), *argv[1:]]
        proc = subprocess.Popen(
            argv,
            executable=None if noproc else str(make_dir / "make"),
            cwd=work,
            env=_env(make_dir, token, gate, flags, extra),
            stdout=subprocess.DEVNULL,
            stderr=err_file,
            pass_fds=() if pair is None else (pair,),
        )
        if during:
            during(log, held)
        proc.wait(timeout=120)
    finally:
        done.set()
        sampler.join()
        err_file.close()
        for fd in (held, pair):
            if fd is not None:
                os.close(fd)
    err = (tmp_path / "stderr").read_text()
    peak, ran, running = _peak(log)
    assert running == 0, err
    events = [(float(a), int(b)) for a, b in (line.split() for line in log.read_text().splitlines())]
    curve = [(at, sum(d for t, d in events if t <= at) + free) for at, free in samples]
    return proc.returncode, peak, ran, err, max(v for _, v in curve), curve


def _job(name, seconds):
    return f"{name}: ; @{JOB.replace('sleep 0.4', f'sleep {seconds}')}\n"


# make runs `a` jobs for 1.2 s, then b1-b4 for 0.8 s: `idle` runs a1 alone, the relay's lookahead copy idle in make's
# pool; `held` runs a1 and a2, one on a copy in make's own hands.
PHASED = {
    shape: f"all: b1 b2 b3 b4\n{_job(a, 1.2)}{_job('b1 b2 b3 b4', 0.8).replace(':', ': ' + a, 1)}.PHONY: all {a} b1 b2 b3 b4\n"
    for shape, a in (("idle", "a1"), ("held", "a1 a2"))
}


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_relay_gone_after_r_leaves_make_inside_the_pool(tmp_path, makes, helper, gate, version):
    """UX-1926: after `r` the gate never ungates. A relay that answers and exits is said once; make runs on."""
    token, extra = _stand_in(tmp_path, helper, "answer")
    rc, peak, ran, err, worst, _ = _vaulted(tmp_path, makes(version), version, token, gate, "-j8", extra)
    assert (rc, ran) == (0, 12) and peak <= 4, f"rc {rc}, {ran} jobs, peak {peak}\n{err}"
    assert err.count(" is gone; make ") == 1 and "runs ungated" not in err, err
    assert worst <= 4, f"running + free reached {worst} under a pool of 4\n{err}"
    _no_internal(err)


@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
@pytest.mark.parametrize("shape", ["idle", "held"])
def test_a_relay_killed_mid_run_leaves_none_of_its_copies_circulating(tmp_path, makes, helper, gate, version, shape):
    """UX-1926: the relay SIGKILLed at 0.6 s and its open rows refunded 0.05 s later, as the leak audit would. Its idle
    copy is drained and make's returns swallowed: running + free stays 4, except while a job runs on a copy make
    held at the kill (`held`: 5 until a1 and a2 end, UX-2043's class)."""
    token, refund = tmp_path / "bga-token", []
    shutil.copy(helper, token)

    def kill(log, vault):
        time.sleep(0.6)
        for pid in _relays(token):
            os.kill(int(pid), signal.SIGKILL)
        time.sleep(0.05)
        free = array.array("i", [0])
        fcntl.ioctl(vault, termios.FIONREAD, free)
        refund.append(3 - free[0])
        os.write(vault, b"+" * refund[0])

    rc, peak, ran, err, worst, curve = _vaulted(
        tmp_path, makes(version), version, str(token), gate, "-j8", {}, during=kill, makefile=PHASED[shape]
    )
    jobs = 5 if shape == "idle" else 6
    assert (rc, ran) == (0, jobs) and refund[0] > 0, f"rc {rc}, {ran} jobs, refunded {refund}\n{err}"
    assert err.count(" is gone; make ") == 1, err
    log = (tmp_path / "work" / "jobs.log").read_text().splitlines()
    a_end = sorted(float(line.split()[0]) for line in log if line.endswith("-1"))[jobs - 5]
    after = max(v for at, v in curve if at > a_end + 0.01)
    assert after <= 4, f"{shape}: running + free reached {after} once the `a` jobs ended\n{err}"
    assert worst <= (4 if shape == "idle" else 5), f"{shape}: running + free reached {worst}\n{err}"
    _no_internal(err)


def _stop_window(work):
    """Seconds from the last job's end to now, make just reaped."""
    ends = [float(line.split()[0]) for line in (work / "jobs.log").read_text().splitlines() if line.endswith("-1")]
    return time.time() - max(ends)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_relay_that_never_answers_the_stop_holds_make_one_answer_ms(tmp_path, makes, helper, gate, version):
    """UX-1798: `mute` answers `r` and then nothing: make waits ANSWER_MS at its stop, says so once, and counts its
    seed home without the relay."""
    token, extra = _stand_in(tmp_path, helper, "mute")
    rc, peak, ran, err = _cell(tmp_path, makes(version), token, gate, "-j8", "", jobs=2, extra=extra)
    window = _stop_window(tmp_path / "gated")
    assert (rc, ran) == (0, 2), err
    assert err.count("did not answer the stop in 1000 ms") == 1, err
    assert window < ANSWER_S + 0.5, f"make ended {window:.3f} s after its last job\n{err}"
    _no_internal(err)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_relay_stopped_across_the_stop_costs_make_one_answer_ms(tmp_path, makes, helper, gate, version):
    """UX-1798's Acceptance Test: the real relay SIGSTOPped once two jobs ran, continued after make exits."""
    token, stopped, ended = tmp_path / "bga-token", [], []
    shutil.copy(helper, token)

    def stop(log, vault):
        while not stopped and (not log.exists() or log.read_text().count("+1") < 2):
            time.sleep(0.01)
        stopped.extend(_relays(token))
        for pid in stopped:
            os.kill(int(pid), signal.SIGSTOP)

    try:
        rc, peak, ran, err, _, _ = _vaulted(tmp_path, makes(version), version, str(token), gate, "-j8", {}, during=stop)
        ended.append(_stop_window(tmp_path / "work"))
    finally:
        for pid in stopped:
            os.kill(int(pid), signal.SIGCONT)
    assert len(stopped) == 1, f"relays {stopped}"
    assert (rc, ran) == (0, 12) and peak <= 4, err
    assert err.count(f"relay {stopped[0]} did not answer the stop in 1000 ms") == 1, err
    assert ended[0] < ANSWER_S + 0.5, f"make ended {ended[0]:.3f} s after its last job\n{err}"
    _no_internal(err)


def _unshares():
    return subprocess.run(["unshare", "-Urm", "true"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _unshares(), reason="this host refuses an unprivileged user namespace (unshare -Urm)")
@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
def test_a_relay_that_cannot_attach_without_proc_leaves_make_on_its_own_slot(tmp_path, makes, helper, gate, version):
    """UX-1926, UX-1859: with /proc unmounted the relay cannot attach make's pool and exits before its `r`: the gate
    fails closed with one line, make on its own slot (peak 1) and no `INTERNAL`."""
    rc, peak, ran, err, _, _ = _vaulted(tmp_path, makes(version), version, helper, gate, "-j8", {}, noproc=True)
    assert (rc, ran, peak) == (0, 12, 1), f"rc {rc}, {ran} jobs, peak {peak}\n{err}"
    assert err.count("runs on its own slot") == 1, err
    _no_internal(err)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_relay_stopped_after_r_never_holds_the_seed(tmp_path, makes, helper, gate, version):
    """UX-1926: 299 seed bytes overfill ctl (278 fit) while the relay is stopped: the rest are owed, never waited on."""
    token, extra = _stand_in(tmp_path, helper, "stop after r")
    stamp = tmp_path / "t0"
    top = f"T0 := $(shell date +%s.%N > {stamp})\n"
    rc, peak, ran, err = _cell(tmp_path, makes(version), token, gate, "-j300", top, extra=extra)
    assert (rc, ran) == (0, 12) and peak <= 4, f"rc {rc}, {ran} jobs, peak {peak}\n{err}"
    spawn = _first_start(tmp_path / "gated" / "jobs.log") - float(stamp.read_text())
    assert spawn < ANSWER_S + 0.1, f"the first job started {spawn:.3f} s after the parse: a seed send waited\n{err}"
    _no_internal(err)


# A make by name: seeds a pipe of its own, reads one token with `__read_chk`, returns it; `fork` has a child
# write one more `+`; `vfork` has a child read a copy, then seeds one more; then it counts its pool home. `reuse` closes a pipe, then writes `+` to a file at its number.
FAKE_MAKE = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
ssize_t __read_chk(int, void *, size_t, size_t);
int main(int argc, char **argv)
{
    int p[2];
    char c = 0, b;
    long n = 0;
    if (pipe(p))
        return 2;
    if (!strcmp(argv[1], "reuse")) {
        close(p[0]);
        close(p[1]);
        int a = open(argv[2], O_WRONLY | O_CREAT | O_TRUNC, 0644), f = open(argv[2], O_WRONLY | O_APPEND);
        printf("%d\n", a == p[0] && f == p[1] && write(f, "+", 1) == 1);
        return 0;
    }
    for (int i = 0; i < 3; i++)
        if (write(p[1], "+", 1) != 1)
            return 2;
    if (__read_chk(p[0], &c, 1, 1) != 1 || write(p[1], "+", 1) != 1)
        return 2;
    if (!strcmp(argv[1], "vfork")) { /* a child's read is not make's: the next `+` is a seed byte */
        struct pollfd q = {p[0], POLLIN, 0};
        poll(&q, 1, 5000);
        pid_t k = vfork();
        if (k == 0)
            _exit(read(p[0], &b, 1) != 1);
        waitpid(k, NULL, 0);
        if (write(p[1], "+", 1) != 1)
            return 2;
    }
    if (!strcmp(argv[1], "fork")) {
        pid_t k = fork();
        if (k == 0)
            _exit(write(p[1], "+", 1) != 1);
        waitpid(k, NULL, 0);
    }
    close(p[1]);
    while (read(p[0], &b, 1) == 1)
        n++;
    printf("%c %ld\n", c, n);
    return 0;
}
"""


READER = """#include <stdio.h>
#include <unistd.h>
int main(void) {
    char b;
    if (read(0, &b, 1) < 0) {
        perror("read");
        return 1;
    }
    return 0;
}
"""


#: `kid take`: one byte from MAKEFLAGS' auth (its R, or `fifo:PATH`) into ./tok, then a child holding every inherited
#: fd 1.5 s before it creates ./gone; `kid sleep`: 1 s; `kid exit`: 0. No stdio, no startup fd: uutils' dd needs both (UX-2059).
KID = r"""#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static void nap(long ms) {
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
    while (nanosleep(&t, &t) != 0)
        ;
}
int main(int argc, char **argv) {
    if (argc > 1 && strcmp(argv[1], "exit") == 0)
        return 0;
    if (argc > 1 && strcmp(argv[1], "sleep") == 0) {
        nap(1000);
        return 0;
    }
    const char *mf = getenv("MAKEFLAGS"), *a = NULL, *k = mf;
    while (k && (k = strstr(k, "--jobserver-auth=")))
        a = k += 17;
    if (!a)
        return 3;
    int fd = atoi(a);
    if (strncmp(a, "fifo:", 5) == 0) {
        char path[512];
        size_t n = strcspn(a + 5, " ");
        if (n >= sizeof path)
            return 3;
        memcpy(path, a + 5, n);
        path[n] = 0;
        fd = open(path, O_RDONLY);
    }
    char b;
    if (fd < 0 || read(fd, &b, 1) != 1)
        return 4;
    int out = open("tok", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (out < 0 || write(out, &b, 1) != 1 || close(out) != 0)
        return 5;
    pid_t pid = fork();
    if (pid == 0) {
        nap(1500);
        close(open("gone", O_WRONLY | O_CREAT, 0644));
        _exit(0);
    }
    return pid < 0 ? 6 : 0;
}
"""


@pytest.fixture(scope="module")
def kid_bin(tmp_path_factory):
    """KID, built here."""
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("kid")
    (out / "kid.c").write_text(KID)
    built = subprocess.run([*cc, "-O0", "-o", str(out / "kid"), str(out / "kid.c")], capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return str(out / "kid")


@pytest.fixture(scope="module")
def reader_bin(tmp_path_factory):
    """A reader of fd 0 that reports EBADF itself, so the cells do not lean on the host's coreutils."""
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("reader")
    (out / "reader.c").write_text(READER)
    built = subprocess.run(
        [*cc, "-O0", "-o", str(out / "reader"), str(out / "reader.c")], capture_output=True, text=True
    )
    assert built.returncode == 0, built.stderr
    return out / "reader"


@pytest.fixture(scope="module")
def fake_make(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("fake")
    (out / "fake.c").write_text(FAKE_MAKE)
    built = subprocess.run([*cc, "-O0", "-o", str(out / "make"), str(out / "fake.c")], capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    os.link(out / "make", out / "notmake")
    return out


def _fake(tmp_path, fake_make, helper, gate, name, *args):
    """The fake under a vault `abc` (fifo): its stdout, and the vault's bytes after."""
    vault = tmp_path / "vault"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(fd, b"abc")
        env = _env(fake_make, helper, gate, flags=f" --jobserver-auth=fifo:{vault}")
        out = subprocess.run(
            [name, *args], executable=str(fake_make / name), env=env, capture_output=True, text=True, timeout=30
        )
        assert out.returncode == 0, out.stderr
        time.sleep(0.05)
        return out.stdout.split(), os.read(fd, 64)
    finally:
        os.close(fd)


@pytest.mark.parametrize("mode", ["read_chk", "fork", "vfork"])
def test_a_return_needs_a_prior_read_in_this_process(tmp_path, fake_make, helper, gate, mode):
    (byte, count), vault = _fake(tmp_path, fake_make, helper, gate, "make", mode)
    seed = 4 if mode == "vfork" else 3  # UX-1926: a vfork child's read held nothing of make's
    assert byte in "abc", f"make read {byte!r}, not a copy of a vault token"
    assert count == str(seed), f"make counted {count} home where its seed was {seed}"
    assert sorted(vault) == sorted(b"abc"), vault


def test_a_process_not_named_make_keeps_its_own_pipe(tmp_path, fake_make, helper, gate):
    (byte, count), vault = _fake(tmp_path, fake_make, helper, gate, "notmake", "read_chk")
    assert (byte, count) == ("+", "3"), "the gate acted in a process not named make"
    assert vault == b"abc"


def test_a_file_at_a_closed_pipes_number_is_not_the_pool(tmp_path, fake_make, helper, gate):
    (landed,), _ = _fake(tmp_path, fake_make, helper, gate, "make", "reuse", str(tmp_path / "file"))
    assert landed == "1" and (tmp_path / "file").read_text() == "+"


@pytest.mark.parametrize("shape", ["plain", "remade"])
def test_recipes_and_the_relay_hold_only_their_own_fds(tmp_path, makes, helper, gate, shape):
    """A recipe of a gated make sees no fd plain's does not but L, one pipe (UX-1910, the owner's); UX-2054: it drops
    the 4.3 parent's pipe that plain's `-j8` sub-make leaks. The relay keeps ctl, done,
    the vault, L's read end and its two reopens. `remade`: make's stop closes its own L, so the image 4.3 re-execs
    into hands its recipes its own L alone."""
    token = tmp_path / "bga-token"  # its own path, so this test's relay is found by its argv
    shutil.copy(helper, token)
    fds = {}
    for arm in (None, gate):
        work = tmp_path / ("gated" if arm else "plain")
        work.mkdir()
        names = " ".join(f"t{i}" for i in range(6))
        remade = "include inc.mk\ninc.mk: ; @echo 'X := 1' > $@\n" if shape == "remade" else ""
        (work / "in.mk").write_text(
            f"all: {names}\n{names}: ; @ls /proc/self/fd > $@.fds; ls -l /proc/self/fd > $@.long; sleep 0.6\n{remade}"
        )
        (work / "o.mk").write_text("all: ; +@$(MAKE) -f in.mk --no-print-directory -j8\n")
        proc = subprocess.Popen(
            ["make", "-f", "o.mk", "-j4"],
            executable=str(makes("4.3") / "make"),
            cwd=work,
            env=_env(makes("4.3"), str(token), arm),
            stderr=subprocess.PIPE,
            text=True,
        )
        relay = None
        while arm and shape == "plain" and relay is None and proc.poll() is None:
            relay = next(iter(_relays(token)), None)
            time.sleep(0.02)
        held = _held(relay) if relay else None
        assert proc.wait(timeout=60) == 0, proc.stderr.read()
        fds[bool(arm)] = {p.name: p.read_text().split() for p in work.glob("*.fds")}
        longs = [p.read_text() for p in work.glob("*.long")]
    extra = {name: sorted(set(fds[True][name]) - set(seen)) for name, seen in fds[False].items()}
    assert len({tuple(e) for e in extra.values()}) == 1, f"recipes hold different extra fds: {extra}"
    leaked = {name: e for name, e in extra.items() if len(e) != 1}
    assert not leaked, f"a gated make's recipes hold fds plain's do not, not L alone: {leaked}"
    (life,) = next(iter(extra.values()))
    ends = {line.split("-> ")[1] for text in longs for line in text.splitlines() if f" {life} -> " in line}
    assert len(ends) == 1 and next(iter(ends)).startswith("pipe:["), f"fd {life} is not one lifeline: {ends}"
    if shape == "remade":
        return
    assert held is not None, "no relay was seen"
    named, others = held
    assert len(others) == 2, f"the relay holds {sorted(others)} beyond 0-2, ctl, done, life and the vault {named}"


def _relays(token):
    for pid in os.listdir("/proc"):
        try:
            argv = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if argv[:2] == [str(token).encode(), b"relay"]:
            yield pid


def _held(pid):
    """(ctl, done, life, vault fd) as the relay was started, and the fds it holds beyond them and 0-2."""
    argv = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")
    flags = next(
        e for e in pathlib.Path(f"/proc/{pid}/environ").read_bytes().decode().split("\0") if e.startswith("MAKEFLAGS=")
    )
    named = {argv[argv.index(flag) + 1] for flag in ("--ctl", "--done", "--life")} | {flags.rsplit(",", 1)[1]}
    time.sleep(0.2)  # past its reopen of both pools
    return named, set(os.listdir(f"/proc/{pid}/fd")) - named - {"0", "1", "2"}


# a launcher that execs make with the signal blocked; make unblocks it at startup
BLOCKED = "import os, signal, sys; signal.pthread_sigmask(signal.SIG_BLOCK, [signal.{}]); os.execvp(sys.argv[1], sys.argv[1:])"
SIGNALS = [("4.4.1", "SIGINT", ""), ("4.4.1", "SIGHUP", ""), ("4.3", "SIGINT", "")]
SIGNALS += [("4.4.1", "SIGINT", "blocked"), ("4.4.1", "SIGHUP", "blocked")]


@pytest.mark.parametrize("version, sig, launcher", SIGNALS, ids=["-".join(filter(None, c)) for c in SIGNALS])
def test_a_make_a_signal_kills_refills_nothing_its_children_read(tmp_path, makes, helper, gate, version, sig, launcher):
    """4.4.1's fatal-signal handler closes its pool with a sub-make still reading it; the gated make's sub-make
    never runs past the pool of 4 after its parent dies, whatever mask it was launched with. 4.3 is the control."""
    make_dir, log = makes(version), tmp_path / "jobs.log"
    names = " ".join(f"t{i}" for i in range(8))
    job = JOB.replace("sleep 0.4", "sleep 1")
    (tmp_path / "in.mk").write_text(f"all: {names}\n{names}: ; @{job}\n.PHONY: all {names}\n")
    (tmp_path / "top.mk").write_text(f"all: ; +@$(MAKE) -f in.mk --no-print-directory LOG={log}\n")
    pre = f"{sys.executable} -c '{BLOCKED.format(sig)}' " if launcher else ""
    (tmp_path / "o.mk").write_text(f"all: ; +@{pre}$(MAKE) -f top.mk --no-print-directory -j8\n")
    env = _env(make_dir, helper, gate)
    proc = subprocess.Popen(
        ["make", "-f", "o.mk", "-j4"],
        executable=str(make_dir / "make"),
        cwd=tmp_path,
        env=env,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and (not log.exists() or log.read_text().count("+1") < 2):
        time.sleep(0.02)
    top = next(pid for pid in _session(proc.pid) if b"top.mk" in _cmdline(pid))
    os.kill(top, getattr(signal, sig))
    proc.wait(timeout=60)
    while time.monotonic() < deadline and _peak(log)[2] != 0:  # the orphaned sub-make runs on
        time.sleep(0.1)
    peak, ran, running = _peak(log)
    assert running == 0 and ran == 8, f"{ran} jobs, {running} unfinished"
    assert peak <= 4, f"{version} {sig}: the orphaned sub-make ran {peak} at once under a pool of 4"


def _cmdline(pid):
    try:
        return pathlib.Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return b""


def _session(sid):
    for pid in os.listdir("/proc"):
        try:
            if pid.isdigit() and os.getsid(int(pid)) == sid:
                yield int(pid)
        except OSError:
            continue


@pytest.mark.parametrize("soft", [512, 901, 902, 903])
def test_a_soft_fd_limit_under_900_still_gates(tmp_path, makes, helper, gate, soft):
    """`F_DUPFD_CLOEXEC` to 900 fails under a soft limit of 512, or runs out of room at 901-903 (UX-1926): the gate
    takes 64 below the limit."""
    limit = (soft, soft)
    make_dir = makes("4.4.1")
    for arm in (None, gate):
        work = tmp_path / ("gated" if arm else "plain")
        work.mkdir()
        log = work / "jobs.log"
        _jobs(work / "in.mk", 12)
        (work / "o.mk").write_text(f"all: ; +@$(MAKE) -f in.mk --no-print-directory LOG={log} -j8\n")
        proc = subprocess.run(
            ["make", "-f", "o.mk", "-j4"],
            executable=str(make_dir / "make"),
            cwd=work,
            env=_env(make_dir, helper, arm),
            capture_output=True,
            text=True,
            timeout=120,
            preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, limit),
        )
        peak, ran, _ = _peak(log)
        assert (proc.returncode, ran) == (0, 12), proc.stderr
        assert peak == 8 if arm is None else 1 < peak <= 4, f"{'gated' if arm else 'plain'} peak {peak}\n{proc.stderr}"
        assert "jsgate" not in proc.stderr, proc.stderr


INHERITED = [
    ("4.3", "argv -j8", "-j8", "", ""),
    ("4.4.1", "argv -j8", "-j8", "", ""),
    ("4.3", "remade, Makefile +=", "", "MAKEFLAGS += -j8\ninclude inc.mk\n", "inc.mk: ; @echo 'X := 1' > $@\n"),
]


@pytest.mark.parametrize("version, cell, args, top, tail", INHERITED, ids=[f"{v}-{c}" for v, c, *_ in INHERITED])
def test_a_child_make_did_not_fork_changes_nothing(tmp_path, makes, helper, gate, version, cell, args, top, tail):
    """A shell that leaves a `sleep` running and execs make: make starts with a child it never forked."""
    pre = "sleep 3 >/dev/null 2>&1 & exec "
    arms = [_cell(tmp_path, makes(version), helper, arm, args, top, tail=tail, pre=pre) for arm in (None, gate)]
    (rc, peak, ran, err), (g_rc, g_peak, g_ran, g_err) = arms
    assert (rc, peak, ran) == (0, 8, 12), f"plain {version} {cell}: the premise\n{err}"
    assert 1 < g_peak <= 4 and (g_rc, g_ran) == (0, 12), f"gated {version} {cell}: peak {g_peak}\n{g_err}"
    _no_internal(err, g_err)


def _limit(limit):
    return lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (limit, limit))


# dup2 after Popen's close_fds: `/dev/null` at fds argv[1]..argv[2], then exec argv[3] as argv[4:].
CROWD = (
    "import os, sys\n"
    "for fd in range(int(sys.argv[1]), int(sys.argv[2]) + 1): os.dup2(0, fd)\n"
    "os.execv(sys.argv[3], sys.argv[4:])\n"
)


# (cell, limit, crowded fds): at 11 the relay's own pipes cannot open; at 1024 with 900-1021 taken, the vault takes
# 1022 and only one of ctl and done can move high.
UNSTARTED = [("limit 11", 11, None, None), ("one high fd left", 1024, 900, 1021)]


@pytest.mark.parametrize("cell, limit, lo, hi", UNSTARTED, ids=[c for c, *_ in UNSTARTED])
def test_a_gate_that_cannot_start_says_so_and_holds_nothing(tmp_path, makes, helper, gate, cell, limit, lo, hi):
    make_dir, log = makes("4.4.1"), tmp_path / "jobs.log"
    _jobs(tmp_path / "in.mk", 12)
    (tmp_path / "o.mk").write_text(f"all: ; +@$(MAKE) -f in.mk --no-print-directory LOG={log} -j8\n")
    argv = [str(make_dir / "make"), "make", "-f", "o.mk", "-j4"]
    proc = subprocess.run(
        [sys.executable, "-c", CROWD, str(lo), str(hi), *argv] if lo else argv[1:],
        executable=None if lo else argv[0],
        stdin=subprocess.DEVNULL,
        cwd=tmp_path,
        env=_env(make_dir, helper, gate),
        capture_output=True,
        text=True,
        timeout=60,  # a held end of the relay's ctl or done would keep make reading its pool past this
        preexec_fn=_limit(limit),
    )
    assert (proc.returncode, _peak(log)[1]) == (0, 12), proc.stderr
    assert proc.stderr.count("runs on its own slot") == 1, f"{cell}: {proc.stderr}"
    _no_internal(proc.stderr)


# make started with fds 0 and 2 closed lands its own pool on them: a diagnostic on fd 2 would be tokens (UX-1859).
CLOSED = 'exec 0<&- 2>&-; exec "$@"'
SERIAL_AFTER = f"all: {' '.join(f'b{i}' for i in range(8))}\n{_job('a1', 1.2)}"
SERIAL_AFTER += f"{_job(' '.join(f'b{i}' for i in range(8)), 0.4).replace(':', ': a1', 1)}"


def _closed_02(tmp_path, make_dir, version, token, gate, extra, makefile=None, during=None):
    """The inner make -j8 alone under a vault of 3 this test holds, fds 0 and 2 closed: (rc, peak, jobs run,
    max(running + free), the vault's bytes once make and its relay are gone)."""
    work, vault = tmp_path / "work", tmp_path / "vault"
    work.mkdir()
    log = work / "jobs.log"
    if makefile:
        (work / "in.mk").write_text(makefile)
    else:
        _jobs(work / "in.mk", 12)
    os.mkfifo(vault)
    held = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    pair = os.open(vault, os.O_RDWR) if version != "4.4.1" else None
    os.write(held, b"+++")
    flags = f" -j4 --jobserver-auth={f'fifo:{vault}' if pair is None else f'{pair},{pair}'}"
    samples, done, free = [], threading.Event(), array.array("i", [0])

    def sample():
        while not done.is_set():
            fcntl.ioctl(held, termios.FIONREAD, free)
            samples.append((time.time(), free[0]))
            time.sleep(0.005)

    sampler = threading.Thread(target=sample)
    sampler.start()
    try:
        argv = ["sh", "-c", CLOSED, "sh", str(make_dir / "make"), "-f", "in.mk", "--no-print-directory", f"LOG={log}"]
        proc = subprocess.Popen(
            [*argv, "-j8"],
            cwd=work,
            env=_env(make_dir, token, gate, flags, extra),
            stdout=subprocess.DEVNULL,
            pass_fds=() if pair is None else (pair,),
        )
        if during:
            during()
        proc.wait(timeout=120)
        time.sleep(ANSWER_S)  # a relay outliving make hands its copies back
    finally:
        done.set()
        sampler.join()
        fcntl.ioctl(held, termios.FIONREAD, free)
        for fd in (held, pair):
            if fd is not None:
                os.close(fd)
    peak, ran, running = _peak(log)
    events = [(float(a), int(b)) for a, b in (line.split() for line in log.read_text().splitlines())]
    worst = max(sum(d for t, d in events if t <= at) + f for at, f in samples)
    return proc.returncode, peak, ran, worst, free[0]


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
@pytest.mark.parametrize("relay", ["held", "no attach", "killed"])
def test_a_make_whose_pool_is_on_fd_2_gets_no_diagnostic_as_tokens(tmp_path, makes, helper, gate, version, relay):
    """UX-1859: the gate's line (`held`: no `r`), the relay's own refusal (`no attach`) and the gate's line for the
    relay SIGKILLed at 0.6 s, its copy idle in make's pool and its open row unrefunded (`killed`: lose, never mint),
    never land in make's pool on fd 2. Make runs on its own slot (peak 1: after the kill, a1 then b0-b7 serial),
    running + free stays 4, and the vault is whole but for the killed relay's one copy."""
    if relay == "killed":
        token, extra = str(tmp_path / "bga-token"), {}
        shutil.copy(helper, token)
    else:
        token, extra = _stand_in(tmp_path, helper, relay)
    killed = []

    def kill():
        time.sleep(0.6)
        for pid in _relays(token):
            os.kill(int(pid), signal.SIGKILL)
            killed.append(pid)

    during, makefile = (kill, SERIAL_AFTER) if relay == "killed" else (None, None)
    rc, peak, ran, worst, back = cell = _closed_02(
        tmp_path, makes(version), version, token, gate, extra, makefile, during
    )
    whole = (0, 9, 1, 2) if relay == "killed" else (0, 12, 1, 3)
    assert (rc, ran, peak, back) == whole and worst <= 4, f"{relay}: {cell}"
    assert bool(killed) == (relay == "killed"), f"{relay}: SIGKILLed {killed}"


def _counted(tmp_path, helper):
    """A BGA_TOKEN that logs each `gate` verdict the wrapper gets, then is the helper: (its path, the log)."""
    log, path = tmp_path / "verdicts", tmp_path / "bga-token"
    path.write_text(
        f'#!/bin/sh\n[ "$1" = gate ] || exec "{helper}" "$@"\n"{helper}" "$@"; rc=$?\necho "gate $rc" >> "{log}"\n'
        "exit $rc\n"
    )
    path.chmod(0o755)
    return str(path), log


def _holders(path):
    """The pids other than this one with an fd on `path`'s inode."""
    st, out = os.stat(path), []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                at = os.stat(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if (at.st_dev, at.st_ino) == (st.st_dev, st.st_ino) and int(pid) != os.getpid():
                out.append(int(pid))
                break
    return out


def _quiet(path, deadline=10.0):
    """Seconds until no other pid holds `path`'s inode (a detached tail's late write home counts)."""
    start = time.monotonic()
    while _holders(path):
        assert time.monotonic() - start < deadline, f"{_holders(path)} still hold the vault after {deadline} s"
        time.sleep(0.02)
    return time.monotonic() - start


def _wrapped(tmp_path, make_dir, helper, gate, top, argv, close=(), after=None):
    """Wrapped `make ARGV` (wrappers first on PATH) of makefile `top` under a FIFO pool of 4, gated, `after()` once
    make exits: (rc, peak, jobs run, seconds, gate verdicts, vault bytes back once no other pid holds it, stderr)."""
    gate_says_yes(make_dir / "make", helper, gate, tmp_path)
    token, verdicts = _counted(tmp_path, helper)
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    env = _env(make_dir, token, gate, f" --jobserver-auth=fifo:{tmp_path / 'vault'}")
    env["PATH"] = f"{jobserver_peak.WRAPPERS}:{env['PATH']}"
    start = time.monotonic()
    try:
        proc = subprocess.run(
            ["make", "-f", top, *argv], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
            preexec_fn=lambda: [os.close(fd) for fd in close],
        )  # fmt: skip
        seconds = time.monotonic() - start
        if after:
            after()
        _quiet(tmp_path / "vault")
        try:
            back = os.read(vault, 64)
        except BlockingIOError:
            back = b""
    finally:
        os.close(vault)
    peak, ran, running = _peak(tmp_path / "jobs.log")
    assert running == 0, f"a job started and never ended: {proc.stderr}"
    said = verdicts.read_text().split("\n")[:-1] if verdicts.exists() else []
    return proc.returncode, peak, ran, seconds, said, back, proc.stderr


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_gated_wrapped_make_keeps_its_pools_width(tmp_path, makes, helper, gate, version):
    """UX-2059 H1: the gate's own `relay --attach` names make's pool by its write end; the attach must take it."""
    _jobs(tmp_path / "in.mk", 12, f"LOG := {tmp_path / 'jobs.log'}\n")
    rc, peak, ran, seconds, said, back, err = _wrapped(tmp_path, makes(version), helper, gate, "in.mk", ["-j8"])
    assert (rc, ran, said, back, peak) == (0, 12, ["gate 0"], b"+++", 4), (peak, said, err)
    assert seconds < 2.5 and "cannot attach" not in err, (seconds, err)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_gated_make_with_stdin_closed_keeps_its_pools_width(tmp_path, makes, helper, gate, version):
    """UX-2059: stdin closed, make's own pool would take fd 0, which the stdin it hands its second `+` child replaces;
    jsgate lifts it above 2 (UX-2063): two `+` lines of 6 jobs each under a wrapped -j8 stay inside the pool of 4."""
    _jobs(tmp_path / "in.mk", 6, f"LOG := {tmp_path / 'jobs.log'}\n")
    (tmp_path / "o.mk").write_text("all: s0 s1\ns0 s1: ; +@make --no-print-directory -f in.mk -j8\n.PHONY: all s0 s1\n")
    got = _wrapped(tmp_path, makes(version), helper, gate, "o.mk", ["-j8"], close=(0,))
    rc, peak, ran, _, said, back, err = got
    assert (rc, ran, said, back, peak <= 4) == (0, 12, ["gate 0"] * 3, b"+++", True), (peak, said, err)


@pytest.mark.parametrize("reader", ["a cat named make", "a recipe under GNU make"])
def test_a_closed_stdin_stays_closed_for_whatever_reads_it(tmp_path, makes, helper, gate, reader_bin, reader):
    """UX-2059, UX-2063: jsgate opens nothing on a closed fd 0: make or its recipe, reading it, finds it closed."""
    if reader == "a cat named make":
        shutil.copy(reader_bin, tmp_path / "make")
        cmd = [str(tmp_path / "make")]
    else:
        (tmp_path / "M").write_text(f"all: ; @{reader_bin}\n")
        cmd = [gate_says_yes(makes("4.3") / "make", helper, gate, tmp_path), "-s", "-f", "M"]
    os.mkfifo(tmp_path / "vault")
    env = _env(tmp_path, helper, gate, f" --jobserver-auth=fifo:{tmp_path / 'vault'}")
    proc = subprocess.run(
        cmd, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60, preexec_fn=lambda: os.close(0)
    )
    assert proc.returncode != 0 and "Bad file descriptor" in proc.stderr, (proc.returncode, proc.stderr)


def test_an_auth_naming_a_closed_fd_0_keeps_it_closed(tmp_path, makes, helper, gate):
    """UX-2059 verifier F3: `0,3` with stdin closed on 4.3 gets no /dev/null on fd 0, so make's FD_OK fails and it warns
    and runs -j1 rather than spinning on EOF (1.5 s CPU, no warning, with a fd 0 fill)."""
    make = gate_says_yes(makes("4.3") / "make", helper, gate, tmp_path)
    (tmp_path / "M").write_text("J := a b c d\nall: $(J)\n$(J): ; @sleep 0.5\n")
    env = _env(tmp_path, helper, gate, " -j --jobserver-auth=0,3")
    env.pop("BGA_TOKEN")
    r, w = os.pipe()
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        proc = subprocess.run(
            ["bash", "-c", f'exec 3>&{w} {w}>&-; exec "$@"', "sh", make, "-s", "-f", "M"],
            cwd=tmp_path, env=env, pass_fds=(w,), capture_output=True, text=True, timeout=60,
            preexec_fn=lambda: os.close(0),
        )  # fmt: skip
    finally:
        os.close(r)
        os.close(w)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    assert cpu < 0.5, f"{cpu:.2f} s CPU: make spun on fd 0's EOF\n{proc.stderr}"
    assert proc.returncode == 0 and "jobserver unavailable" in proc.stderr, proc.stderr


@pytest.mark.parametrize("closed", [(0, 1, 2), (1, 2)], ids=["fds 0-2", "fds 1-2"])
@pytest.mark.parametrize("mode", ["-k", "-Orecurse"])
@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_gated_make_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, gate, version, mode, closed):
    """UX-2059 breaker pass 5: with stdio closed, make's pool may land on fds 1 and 2, where its own diagnostics (a
    failed job under -k, `output-sync suppressed`) become tokens its relay forwards; jsgate lifts it (UX-2063)."""
    log = f"LOG := {tmp_path / 'jobs.log'}\n"
    if mode == "-k":  # one inner make, a failed job's diagnostic on its stderr
        _jobs(tmp_path / "in.mk", 12, log + "all: bad\nbad: ; @false\n")
        (tmp_path / "o.mk").write_text("all: ; +@make --no-print-directory -f in.mk -j8 -k\n")
        outer = []
    else:  # UX-2063's shape: two `+` sub-makes under an -Orecurse top, `output-sync suppressed` on theirs
        _jobs(tmp_path / "in.mk", 6, log)
        (tmp_path / "o.mk").write_text("all: s0 s1\ns0 s1: ; +@make --no-print-directory -f in.mk -j8\n")
        outer = ["-j8", "-Orecurse"]
    got = _wrapped(tmp_path, makes(version), helper, gate, "o.mk", outer, close=closed)
    rc, peak, ran, _, said, back, err = got
    assert (peak <= 4, back, ran) == (True, b"+++", 12), (peak, back, ran, said, err)
    assert said and set(said) == {"gate 0"} and rc == (2 if mode == "-k" else 0), (rc, said, err)


@pytest.mark.parametrize("k", [1])
def test_an_auth_naming_a_closed_fd_1_or_2_keeps_it_closed(tmp_path, makes, helper, gate, k):
    """UX-2059 breaker pass 5: `3,1` naming a closed stdout as W: make's FD_OK fails there and it runs -j1, so the pipe
    on 3 keeps its three tokens (with a fd 1 fill make writes them back to /dev/null); `3,2` is the stdio file's."""
    make = gate_says_yes(makes("4.3") / "make", helper, gate, tmp_path)
    (tmp_path / "M").write_text("J := a b c d\nall: $(J)\n$(J): ; @sleep 0.2\n")
    env = _env(tmp_path, helper, gate, f" -j --jobserver-auth=3,{k}")
    env.pop("BGA_TOKEN")
    r, w = os.pipe()
    os.write(w, b"+++")
    try:
        proc = subprocess.run(
            ["bash", "-c", f'exec 3<&{r} {r}<&- {k}>&-; exec "$@"', "sh", make, "-s", "-f", "M"],
            cwd=tmp_path, env=env, pass_fds=(r,), capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        os.set_blocking(r, False)
        back = os.read(r, 64)
    finally:
        os.close(r)
        os.close(w)
    assert (proc.returncode, back) == (0, b"+++"), (proc.returncode, back, proc.stderr)


#: UX-2059 J2: (make, stdio closed, sub relays stopped); the last, nothing stopped, is the control
FORCED = [(v, c, True) for v in ("4.2.1", "4.3", "4.4.1") for c in ((0, 1), (0, 1, 2))] + [("4.4.1", (0, 1, 2), False)]


class _SubStopper(threading.Thread):
    """SIGSTOPs each `relay --attach` in `work` with no fd on the vault (a sub-make's) once a job has started;
    `release()` SIGCONTs them: the pids it stopped."""

    def __init__(self, work):
        super().__init__(daemon=True)
        self.work, self.stopped, self.held, self.done = str(work), [], [], threading.Event()

    def run(self):
        vault, log = pathlib.Path(self.work) / "vault", pathlib.Path(self.work) / "jobs.log"
        while not self.done.is_set():
            if vault.exists() and log.exists() and log.stat().st_size:
                mine = set(_holders(vault))
                for pid in filter(str.isdigit, os.listdir("/proc")):
                    try:
                        cmd = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes()
                        cwd = os.readlink(f"/proc/{pid}/cwd")
                    except OSError:
                        continue
                    if cwd == self.work and b"relay\0--attach\0" in cmd and int(pid) not in mine | set(self.stopped):
                        os.kill(int(pid), signal.SIGSTOP)
                        self.stopped.append(int(pid))
                        self.held.append(int(pid))
            time.sleep(0.005)

    def release(self):
        self.done.set()
        if self.is_alive():
            self.join()
        while self.held:  # `stopped` keeps every pid; a second call continues none
            with contextlib.suppress(ProcessLookupError):
                os.kill(self.held.pop(), signal.SIGCONT)


@pytest.mark.parametrize(
    "version, closed, stop", FORCED, ids=[f"{v}-{''.join(map(str, c))}{'' if s else '-control'}" for v, c, s in FORCED]
)
def test_a_sub_relay_stopped_across_the_tops_stop_loses_no_token(tmp_path, makes, helper, gate, version, closed, stop):
    """UX-2059 J2: stdio closed, two `+` sub-makes under a wrapped -Orecurse top, each sub relay SIGSTOPped once a job
    runs and continued after the top exits: the top relay's tail holds tokens past its stop, and they come home."""
    _jobs(tmp_path / "in.mk", 6, f"LOG := {tmp_path / 'jobs.log'}\n")
    (tmp_path / "o.mk").write_text("all: s0 s1\ns0 s1: ; +@make --no-print-directory -f in.mk -j8\n.PHONY: all s0 s1\n")
    stopper = _SubStopper(tmp_path)
    if stop:
        stopper.start()
    try:
        got = _wrapped(tmp_path, makes(version), helper, gate, "o.mk", ["-j8", "-Orecurse"], closed, stopper.release)
    finally:
        stopper.release()
    rc, peak, ran, _, said, back, err = got
    assert bool(stopper.stopped) == stop, f"sub relays stopped: {stopper.stopped}"
    assert (rc, ran, back, peak <= 4) == (0, 12, b"+++", True), (rc, ran, back, peak, said, err)
    assert said and set(said) == {"gate 0"}, said


#: a `+` recipe's orphan: one byte out of its make's pool, held HOLD_S past make's exit, then written back
HOLD_S = 1.5
ORPHAN = f"""import os, re, time
auth = re.search(r"--jobserver-auth=(\\S+)", os.environ["MAKEFLAGS"]).group(1)
path = auth[5:] if auth.startswith("fifo:") else f"/proc/self/fd/{{auth.split(',')[1]}}"
pool = os.open(path, os.O_RDWR)
held = os.read(pool, 1)
open("held", "wb").write(held)
time.sleep({HOLD_S})
os.write(pool, held)
"""


@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
def test_a_token_an_orphan_holds_past_makes_exit_comes_home(tmp_path, makes, helper, gate, version):
    """UX-2059 J2: stdio closed, an orphan holds one of the top make's tokens HOLD_S past its exit; the vault is read
    once no other pid holds it, and the byte the relay's tail writes home late counts."""
    _jobs(tmp_path / "in.mk", 6, f"LOG := {tmp_path / 'jobs.log'}\n")
    (tmp_path / "orphan.py").write_text(ORPHAN)
    (tmp_path / "o.mk").write_text(
        f"all: s0 o\ns0: ; +@make --no-print-directory -f in.mk -j8\n"
        f"o: ; +@({sys.executable} orphan.py </dev/null >/dev/null 2>&1 &); sleep 0.3\n.PHONY: all s0 o\n"
    )
    got = _wrapped(tmp_path, makes(version), helper, gate, "o.mk", ["-j8"], (0, 1, 2))
    rc, peak, ran, seconds, said, back, err = got
    assert (tmp_path / "held").read_bytes(), "the orphan held no token"
    assert (rc, ran, back) == (0, 6, b"+++"), (rc, ran, back, peak, said, err)
    assert said and set(said) == {"gate 0"}, said


def _bare_env(flags):
    """No preload, no trace: MAKEFLAGS `flags` alone."""
    env = {
        k: v for k, v in jobserver_peak.clean_env([]).items() if not k.startswith("BST_TRACE_") and k != "LD_PRELOAD"
    }
    return dict(env, MAKEFLAGS=flags)


def _low(pid):
    """{fd: target} for fds 0-2 of `pid`."""
    out = {}
    for fd in range(3):
        with contextlib.suppress(OSError):
            out[fd] = os.readlink(f"/proc/{pid}/fd/{fd}")
    return out


def _verb(tmp_path, argv, closed, limit=None, timeout=10):
    """`bga-token ARGV` under a FIFO vault of 3 with fds `closed` and a soft fd limit: (its fds 0-2 and its child's,
    0.4 s in, rc or None when it outlived `timeout`, the vault's bytes once no other pid holds it, the child's fds on
    the vault: none is inherited unless the verb exec'd the command itself)."""
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    env = _bare_env(f" -j --jobserver-auth=fifo:{tmp_path / 'vault'}")

    def pre():
        for fd in closed:
            os.close(fd)
        if limit:
            resource.setrlimit(resource.RLIMIT_NOFILE, (limit, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))

    try:
        proc = subprocess.Popen(argv, cwd=tmp_path, env=env, preexec_fn=pre, stderr=subprocess.DEVNULL)
        time.sleep(0.4)
        kids = pathlib.Path(f"/proc/{proc.pid}/task/{proc.pid}/children").read_text().split()
        low = (_low(proc.pid), _low(kids[0] if kids else proc.pid))  # no child: the verb exec'd the command
        leaked = _on(kids[0], tmp_path / "vault") if kids else []
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            rc = None
            proc.kill()
            proc.wait()
        _quiet(tmp_path / "vault")
        try:
            back = os.read(vault, 1 << 20)
        except BlockingIOError:
            back = b""
    finally:
        os.close(vault)
    return low, rc, back, leaked


def _on(pid, path):
    """The fds of `pid` on `path`'s inode."""
    st, out = os.stat(path), []
    for fd in os.listdir(f"/proc/{pid}/fd"):
        with contextlib.suppress(OSError):
            at = os.stat(f"/proc/{pid}/fd/{fd}")
            if (at.st_dev, at.st_ino) == (st.st_dev, st.st_ino):
                out.append(int(fd))
    return out


def _attach(tmp_path, helper, closed, life_fd, ctl_fd=6, done_fd=8):
    """`relay --attach` of a make's pool at 4 with ctl, done and L on the fds named, fds `closed`, under a FIFO vault
    of 3: width 4 fed, every copy taken as jobs would, stopped, the copies back, L closed. (its fds 0-2 while it
    feeds, its exit status or None when it outlived 3 s, the vault's bytes once no other pid holds it)."""
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    pr, pw = os.pipe()
    cr, cw = os.pipe()
    dr, dw = os.pipe()
    lr, lw = os.pipe()
    os.write(pw, b"+")  # make's own seed byte
    pool = os.open(f"/proc/self/fd/{pr}", os.O_RDWR | os.O_NONBLOCK)
    env = _bare_env(f" -j4 --jobserver-auth=fifo:{tmp_path / 'vault'}")

    def pre():
        # UX-2634: copies on whatever fds are free, since a worker's pipes may be on any number.
        spare = [fcntl.fcntl(fd, fcntl.F_DUPFD, 40) for fd in (pr, cr, dw, lr)]
        for src, dst in zip(spare, (4, ctl_fd, done_fd, life_fd)):
            os.dup2(src, dst)
        for fd in {pr, pw, cr, cw, dr, dw, lr, lw, *spare} - {4, ctl_fd, done_fd, life_fd}:
            os.close(fd)
        for fd in closed:
            os.close(fd)

    argv = [helper, "relay", "--attach", "4,4", "--ctl", str(ctl_fd), "--done", str(done_fd), "--life", str(life_fd)]
    proc = subprocess.Popen(argv, env=env, preexec_fn=pre, close_fds=False)
    try:
        for fd in (pr, cr, dw, lr):
            os.close(fd)
        assert os.read(dr, 1) == b"r"
        os.write(cw, b"+++")
        time.sleep(0.3)
        taken = b""
        for _ in range(5):
            with contextlib.suppress(BlockingIOError):
                taken += os.read(pool, 16)
            time.sleep(0.05)
        low = _low(proc.pid)
        os.write(cw, b"s")
        time.sleep(0.3)
        os.write(pool, taken)
        time.sleep(0.2)
        os.close(lw)
        try:
            rc = proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            rc = None
            proc.kill()
            proc.wait()
        _quiet(tmp_path / "vault")
        try:
            back = os.read(vault, 64)
        except BlockingIOError:
            back = b""
    finally:
        for fd in (vault, pw, cw, dr, pool):
            os.close(fd)
    return low, rc, back


def _owns_no_stdio(low, closed):
    """Each closed fd 0-2 still closed or /dev/null: no pool, vault, ctl, done or L of the verb's sits there."""
    return all(low.get(fd, "/dev/null") == "/dev/null" for fd in closed)


#: (verb, stdio closed, soft fd limit): `relay 4 --` at 512 runs L's fallback below 900, at 4 its pipe cannot move
PLACED = [
    ("relay 4 --", (2,), None),
    ("relay 4 --", (0, 1, 2), None),
    ("relay 4 --", (1, 2), 4),
    ("relay 4 --", (1, 2), 512),
    ("relay 4 --", (0, 1, 2), 512),
    ("run --cap 2 --", (2,), None),
]


@pytest.mark.parametrize("verb, closed, limit", PLACED, ids=[f"{v} {c} {n or ''}".strip() for v, c, n in PLACED])
def test_no_token_verb_or_its_child_holds_a_pool_on_stdio(tmp_path, helper, kid_bin, verb, closed, limit):
    """UX-2059 J2: with stdio closed, no fd 0-2 of the verb or of the command it runs is its vault, pool or L."""
    (verb_low, child_low), rc, back, leaked = _verb(tmp_path, [helper, *verb.split(), kid_bin, "sleep"], closed, limit)
    assert _owns_no_stdio(verb_low, closed) and _owns_no_stdio(child_low, closed), (verb_low, child_low)
    assert leaked == [], f"the child inherited the vault on {leaked}: a moved fd lost close-on-exec"
    assert (rc, back) == (0, b"+++"), (rc, back)


#: (stdio closed, L, ctl, done): the rest of 0-2 is handed as L, ctl or done
ATTACHED = [((0, 1), 11, 6, 8), ((0, 1, 2), 11, 6, 8), ((0, 2), 1, 6, 8), ((1, 2), 11, 0, 8), ((0, 1), 11, 6, 2)]


@pytest.mark.parametrize("closed, life, ctl, done", ATTACHED, ids=["01", "012", "L on 1", "ctl on 0", "done on 2"])
def test_an_attach_relay_holds_no_pool_ctl_done_or_l_on_stdio(tmp_path, helper, closed, life, ctl, done):
    """UX-2059 J2: `relay --attach` with stdio closed (or L, ctl or done handed on 0-2) holds none of its fds on 0-2,
    and its copies' tokens come home past the stop."""
    low, rc, back = _attach(tmp_path, helper, closed, life, ctl, done)
    assert _owns_no_stdio(low, (*closed, *(fd for fd in (life, ctl, done) if fd < 3))), low
    assert (rc, back) == (0, b"+++"), (rc, back)


@pytest.mark.parametrize("first", [35, 37])
def test_an_attach_starts_whatever_fds_its_worker_has_open(tmp_path, helper, first):
    """UX-2634: with some 20 files open in the worker, the pipes sat on the fds the child was moved through."""
    held = [os.open("/dev/null", os.O_RDONLY)]
    try:
        while held[-1] < first - 1:
            held.append(os.open("/dev/null", os.O_RDONLY))
        _, rc, back = _attach(tmp_path, helper, (0, 1), 11)
    finally:
        for fd in held:
            os.close(fd)
    assert (rc, back) == (0, b"+++"), (rc, back)


#: (argv after the helper, stdio closed, soft fd limit): pre-existing mints the breaker reproduced on 8ac247273
MINTS = [
    *((f"relay 4 -- true at {n}", ["relay", "4", "--", "KID", "exit"], n) for n in (3, 4, 5)),
    ("relay 4 --style fifo at 512", ["relay", "4", "--style", "fifo", "--", "KID", "sleep"], 512),
]


@pytest.mark.parametrize("argv, limit", [m[1:] for m in MINTS], ids=[m[0] for m in MINTS])
def test_a_diagnostic_with_stderr_closed_mints_no_token(tmp_path, helper, kid_bin, argv, limit):
    """UX-2059 J2: stderr closed under a low fd limit, the vault would take fd 2 and say() write its line into it."""
    _, rc, back, _ = _verb(tmp_path, [helper, *(kid_bin if a == "KID" else a for a in argv)], (2,), limit)
    assert back == b"+++", (rc, len(back))


def test_an_attach_relay_handed_l_on_fd_1_ends_with_its_tokens_home(tmp_path, helper):
    """UX-2059 J2: L on fd 1 with fds 0 and 2 closed, the tail's /dev/null over stdio never replaces L: it exits once
    L closes, within 3 s, and the vault holds its seed."""
    _, rc, back = _attach(tmp_path, helper, (0, 2), 1)
    assert (rc, back) == (0, b"+++"), (rc, back)


@pytest.mark.parametrize("handed", ["ctl", "done", "life"])
def test_an_attach_naming_a_closed_pool_fd_refuses_whatever_it_moves(tmp_path, helper, handed):
    """UX-2059 breaker pass 7 L2: `--attach 5,5` with fd 5 closed (3 and 4 busy) and `--HANDED 0`: a move of fd 0
    lands on 5, so the attach is judged before any move, and refused (rc 2, no `r`)."""
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    ends = dict(zip(("ctl", "done", "life"), (os.pipe(), os.pipe(), os.pipe()), strict=True))
    given = {"ctl": ends["ctl"][0], "done": ends["done"][1], "life": ends["life"][0]}
    argv = [helper, "relay", "--attach", "5,5"]
    for i, name in enumerate(given):
        argv += [f"--{name}", "0" if name == handed else str(6 + i)]
    fds = {int(argv[i + 1]): given[argv[i][2:]] for i in range(4, len(argv), 2)}

    def pre():
        for dst, src in fds.items():
            os.dup2(src, 200 + dst)
        os.closerange(3, 200)
        for fd in (0, 1, 2):
            os.close(fd)
        null = os.open("/dev/null", os.O_RDONLY)
        os.dup2(null, 3)
        os.dup2(null, 4)
        os.close(null)
        for dst in fds:
            os.dup2(200 + dst, dst)
            os.close(200 + dst)

    proc = subprocess.Popen(
        argv, env=_bare_env(f" -j4 --jobserver-auth=fifo:{tmp_path / 'vault'}"), preexec_fn=pre, close_fds=False
    )
    kept = {"ctl": ends["ctl"][1], "done": ends["done"][0], "life": ends["life"][1]}
    try:
        for fd in given.values():
            os.close(fd)
        os.set_blocking(kept["done"], False)
        with contextlib.suppress(BrokenPipeError):
            os.write(kept["ctl"], b"+++")
        try:
            rc = proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            rc = None
            proc.kill()
            proc.wait()
        try:
            said = os.read(kept["done"], 8)
        except BlockingIOError:
            said = b""
    finally:
        for fd in kept.values():
            os.close(fd)
        os.close(vault)
    assert (rc, said) == (2, b""), (rc, said)


@pytest.mark.parametrize("closed", [(0, 1, 2), (0, 1)], ids=["012", "01"])
@pytest.mark.parametrize("limit", [5, 6, 7, 8])
def test_a_relay_that_cannot_place_l_off_stdio_never_runs_with_l_lost(tmp_path, helper, kid_bin, limit, closed):
    """UX-2059 breaker pass 7 L1 (J1): at a soft fd limit that leaves L no room above 2, the relay builds no sub-pool;
    it never sends a token home while an orphan holding L still holds that token's copy."""
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")

    def pre():
        resource.setrlimit(resource.RLIMIT_NOFILE, (limit, limit))
        for fd in closed:
            os.close(fd)

    try:
        argv = [helper, "relay", "8", "--style", "pair", "--", kid_bin, "take"]
        env = _bare_env(f" -j4 --jobserver-auth=fifo:{tmp_path / 'vault'}")
        rc = subprocess.run(
            argv, cwd=tmp_path, env=env, preexec_fn=pre, stderr=subprocess.DEVNULL, timeout=10
        ).returncode
        free = _readable(vault)
        alive = not (tmp_path / "gone").exists()
    finally:
        os.close(vault)
    assert (tmp_path / "tok").exists(), f"`kid take` ({kid_bin}) took no token: rc {rc}"
    assert (rc, alive, (tmp_path / "tok").read_bytes()) == (0, True, b"+"), (rc, alive)
    assert free <= 2, f"{free} tokens free while the orphan holds one: J1"


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf)
    return buf[0]
