"""UX-1854: a make that mints its own pool is fed from ours.

`jsgate.so` (this tree's, built by `prebuilt.jsgate_argv`) is preloaded into 4.2.1, 4.3 and 4.4.1 (pins staged
on first use; /usr/bin/make is 4.3). An outer make -j4 of the same version mints the pool of 4 and runs one `+`
recipe: an inner make forcing -j8 by one spelling of design §1, 12 jobs of 0.4 s, each logging its start and end.
Gated, the inner make peaks at 4 (and above 1) where plain peaks 8; rc and the jobs run are plain's; neither make
prints an `INTERNAL` line, so the inner make counted its seed home and the outer every token. A serial recursion
under a forced -j8 top feeds both sub-makes past 1; a make that never asks for a token, a seed after a `$(shell)`
pipe, a remade makefile (make re-execs itself) and a bga vault under the outer make hold the same claims. 4.2.1
mints only on an argv -jN. A relay gone before the stop or inside it still leaves make its seed. A compiled stand-in
for make holds the seed rules (a return needs a read in this process, `__read_chk` included; a process not named
make is left alone; a closed pipe's number is not the pool), and recipes and the relay hold only their own fds.
A 4.4.1 make a SIGINT or SIGHUP kills refills nothing its orphaned sub-make reads (4.3 the control), and a soft
fd limit of 512 still gates.
"""

import os
import pathlib
import resource
import shutil
import signal
import subprocess
import sys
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
}
JOB = 'echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.4; echo "$$(date +%s.%N) -1" >> $(LOG)'
# (make, cell, the inner make's arguments, the inner Makefile's first lines): every spelling plain peaks at 8 on.
CELLS = [
    ("4.2.1", "argv -j8", "-j8", ""),
    ("4.3", "argv -j8", "-j8", ""),
    ("4.3", "UX-1848", "'MAKEFLAGS=-j$$(N)' N=8", ""),
    ("4.3", "UX-1846", "--eval=MAKEFLAGS+=-j8", ""),
    ("4.3", "eval GNUMAKEFLAGS", "--eval=GNUMAKEFLAGS=-j8", ""),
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
        if version == "4.3":
            banner = subprocess.run(["/usr/bin/make", "--version"], capture_output=True, text=True).stdout
            assert banner.startswith("GNU Make 4.3"), banner
            (out / "make").symlink_to("/usr/bin/make")
        else:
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


# A stand-in relay: `gone` exits at once; `handshake` reads ctl to the stop byte and exits unrefilled, a relay
# SIGKILLed inside the stop.
FAKE_RELAY = """#!{python}
import os, sys
ctl = int(sys.argv[sys.argv.index("--ctl") + 1])
while os.environ["FAKE_RELAY"] == "handshake":
    got = os.read(ctl, 64)
    if not got or got.strip(b"+"):
        break
"""


@pytest.mark.parametrize("version", ["4.3", "4.4.1"])
@pytest.mark.parametrize("relay", ["gone", "handshake"])
def test_a_relay_that_dies_leaves_make_its_seed(tmp_path, makes, gate, version, relay):
    fake = tmp_path / "relay"
    fake.write_text(FAKE_RELAY.format(python=sys.executable))
    fake.chmod(0o755)
    extra = {"FAKE_RELAY": relay}
    rc, peak, ran, err = _cell(tmp_path, makes(version), str(fake), gate, "-j8", "", extra=extra)
    assert (rc, ran) == (0, 12), err
    _no_internal(err)


# A make by name: seeds a pipe of its own, reads one token with `__read_chk`, returns it; `fork` has a child
# write one more `+`; then it counts its pool home. `reuse` closes a pipe, then writes `+` to a file at its number.
FAKE_MAKE = r"""
#define _GNU_SOURCE
#include <fcntl.h>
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


@pytest.mark.parametrize("mode", ["read_chk", "fork"])
def test_a_return_needs_a_prior_read_in_this_process(tmp_path, fake_make, helper, gate, mode):
    (byte, count), vault = _fake(tmp_path, fake_make, helper, gate, "make", mode)
    assert byte in "abc", f"make read {byte!r}, not a copy of a vault token"
    assert count == "3", f"make counted {count} home where its seed was 3"
    assert sorted(vault) == sorted(b"abc"), vault


def test_a_process_not_named_make_keeps_its_own_pipe(tmp_path, fake_make, helper, gate):
    (byte, count), vault = _fake(tmp_path, fake_make, helper, gate, "notmake", "read_chk")
    assert (byte, count) == ("+", "3"), "the gate acted in a process not named make"
    assert vault == b"abc"


def test_a_file_at_a_closed_pipes_number_is_not_the_pool(tmp_path, fake_make, helper, gate):
    (landed,), _ = _fake(tmp_path, fake_make, helper, gate, "make", "reuse", str(tmp_path / "file"))
    assert landed == "1" and (tmp_path / "file").read_text() == "+"


def test_recipes_and_the_relay_hold_only_their_own_fds(tmp_path, makes, helper, gate):
    """A recipe of a gated make sees plain's fds; the relay keeps ctl, done, the vault and its two reopens."""
    token = tmp_path / "bga-token"  # its own path, so this test's relay is found by its argv
    shutil.copy(helper, token)
    fds = {}
    for arm in (None, gate):
        work = tmp_path / ("gated" if arm else "plain")
        work.mkdir()
        names = " ".join(f"t{i}" for i in range(6))
        (work / "in.mk").write_text(f"all: {names}\n{names}: ; @ls /proc/self/fd > $@.fds; sleep 0.6\n")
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
        while arm and relay is None and proc.poll() is None:
            relay = next(iter(_relays(token)), None)
            time.sleep(0.02)
        held = _held(relay) if relay else None
        assert proc.wait(timeout=60) == 0, proc.stderr.read()
        fds[bool(arm)] = {p.name: p.read_text().split() for p in work.glob("*.fds")}
    assert fds[True] == fds[False], f"a gated make's recipes hold other fds: {fds}"
    assert held is not None, "no relay was seen"
    named, others = held
    assert len(others) == 2, f"the relay holds {sorted(others)} beyond 0-2, ctl, done and the vault {named}"


def _relays(token):
    for pid in os.listdir("/proc"):
        try:
            argv = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if argv[:2] == [str(token).encode(), b"relay"]:
            yield pid


def _held(pid):
    """(ctl, done, vault fd) as the relay was started, and the fds it holds beyond them and 0-2."""
    argv = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")
    flags = next(
        e for e in pathlib.Path(f"/proc/{pid}/environ").read_bytes().decode().split("\0") if e.startswith("MAKEFLAGS=")
    )
    named = {argv[argv.index("--ctl") + 1], argv[argv.index("--done") + 1], flags.rsplit(",", 1)[1]}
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


def test_a_soft_fd_limit_under_900_still_gates(tmp_path, makes, helper, gate):
    """`F_DUPFD_CLOEXEC` to 900 fails under a soft limit of 512: the gate takes 64 below the limit."""
    limit = (512, 512)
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
    assert proc.stderr.count("this make runs ungated") == 1, f"{cell}: {proc.stderr}"
    _no_internal(proc.stderr)
