"""UX-1853: `bga-token relay --attach R,W --ctl FD --done FD --life FD` feeds a pool it was given from the vault.

A FIFO vault of 4 (three bytes, one implicit slot) and a test-made pipe as the pool make minted; this test is
make, taking copies off the pipe. Each `+` on ctl is one seed byte: width 3 holds 2 under `ceiling` (3 under
`adaptive`, which borrows while the vault is idle), width 8 holds 3, never more. A stop byte leaves the pipe
empty with no write end (UX-1798: make's count is its gate's, so nothing is refilled), the vault its seed, every row
closed. UX-1910: on ctl EOF (its writer SIGKILLed) or a caught signal, with 3 copies and the lifeline held, the vault
reads 0 and 3 rows stay open; each copy back is one token home, the lifeline closed is the rest. Width 1 is
never fed, under `adaptive` too. With no vault each `+` passes into the pipe. A pool, ctl or done that is the vault is
refused untouched.
"""

import array
import contextlib
import fcntl
import json
import os
import select
import signal
import subprocess
import sys
import termios
import time

import pytest
import token_fault

pytestmark = pytest.mark.timeout(120)
SEED = b"abc"


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf)
    return buf[0]


def _rows(ledger):
    rows = []
    for line in ledger.read_text().splitlines() if ledger.exists() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return [r for r in rows if r.get("tool") == "make-relay"]


def _open(rows):
    return sum(r["tokens"] if r["event"] == "acquire" else -r["tokens"] for r in rows)


class _Make:
    """The vault, the minted pipe, ctl and done; `relay` attached to the pipe; `held` the copies taken."""

    def __init__(self, tmp_path, helper, mode, ctl_writer=None, vault=True, **extra):
        os.mkfifo(tmp_path / "vault")
        self.vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
        os.write(self.vault, SEED)
        self.r, self.w = os.pipe()
        os.set_blocking(self.r, False)
        st = os.fstat(self.r)
        self.subpool = f"{st.st_dev}:{st.st_ino}"
        ctl_r, self.ctl = os.pipe()
        self.done, done_w = os.pipe()
        life_r, self.life = os.pipe()  # UX-1910: L's write end, which make and every process it forks hold
        self.ledger = tmp_path / "ledger.jsonl"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BST_TRACE", "MAKEFLAGS", "BGA_"))}
        env.update(
            MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}" if vault else "",
            BST_TRACE_JOBSERVER_LEDGER=str(self.ledger),
            BST_TRACE_JOBSERVER_AUDITED="1",
            BST_TRACE_JOBSERVER_SUBPOOL=mode,
        )
        env.update({k: v.format(r=self.r, w=self.w) for k, v in extra.items()})
        self.writer = None
        if ctl_writer is not None:  # ctl's only write end lives in a process the test can SIGKILL
            code = f"import os, time; os.write({self.ctl}, {ctl_writer!r}); time.sleep(300)"
            self.writer = subprocess.Popen([sys.executable, "-c", code], pass_fds=(self.ctl,))
            os.close(self.ctl)
            self.ctl = None
        argv = [helper, "relay", "--attach", f"{self.r},{self.w}", "--ctl", str(ctl_r), "--done", str(done_w)]
        argv += ["--life", str(life_r)]
        fds = (self.r, self.w, ctl_r, done_w, life_r)
        self.relay = subprocess.Popen(argv, env=env, pass_fds=fds, stderr=subprocess.PIPE)
        for fd in (ctl_r, done_w, life_r):
            os.close(fd)
        self.held, self.top = [], 0

    def take_until(self, want, settle=0.4, budget=10.0):
        """Take every copy the pipe offers until `want` are held, then `settle` s more: the most held at once."""
        deadline, until = time.monotonic() + budget, None
        while time.monotonic() < (until or deadline):
            try:
                self.held.extend(os.read(self.r, 1))
            except BlockingIOError:
                time.sleep(0.002)
            self.top = max(self.top, len(self.held))
            if until is None and len(self.held) >= want:
                until = time.monotonic() + settle
        return self.top

    def give_back(self):
        os.write(self.w, bytes(self.held))
        self.held = []
        deadline = time.monotonic() + 5
        while _readable(self.r) > 1 and time.monotonic() < deadline:
            time.sleep(0.01)

    def wait_done(self, budget=5.0):
        start = time.monotonic()
        while time.monotonic() - start < budget:
            ready, _, _ = select.select([self.done], [], [], 0.1)
            if ready and os.read(self.done, 64) == b"":
                return time.monotonic() - start
        raise AssertionError("the done fd never reached EOF")

    def settle(self, want, budget=5.0):
        """The vault's bytes once they read `want`, or at `budget`."""
        deadline = time.monotonic() + budget
        while _readable(self.vault) != want and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.1)  # a token more than `want` would land within a tick
        return _readable(self.vault)

    def vault_bytes(self):
        return os.read(self.vault, 64) if _readable(self.vault) else b""

    def close(self):
        for proc in (self.relay, self.writer):
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()
        for fd in (self.vault, self.r, self.w, self.ctl, self.done, self.life):
            if fd is not None:
                with contextlib.suppress(OSError):
                    os.close(fd)


@pytest.mark.parametrize("mode", ["ceiling", "adaptive"])
def test_a_stop_refills_nothing_and_sends_every_token_home(tmp_path, helper, mode):
    make = _Make(tmp_path, helper, mode)
    try:
        os.write(make.ctl, b"++")  # width 3
        first = make.take_until(2 if mode == "ceiling" else 3)
        assert first == (2 if mode == "ceiling" else 3), f"width 3 under {mode} held {first}"
        os.write(make.ctl, b"+++++")  # width 8: past the pool, which caps it
        top = make.take_until(3, settle=0.6)
        assert top == 3, f"the reader held {top} copies under a pool of 4"
        assert _readable(make.vault) == 0 and _readable(make.r) == 0
        make.give_back()
        os.write(make.ctl, b"-")
        assert make.wait_done() < 2.0
        assert _readable(make.r) == 0, f"the pipe holds {_readable(make.r)} bytes after stop, not 0"
        assert make.relay.wait(timeout=10) == 0, make.relay.stderr.read()  # done closes before the rows
        os.close(make.w)
        make.w = None
        assert os.read(make.r, 64) == b"", "a write end is left open"
        assert sorted(make.vault_bytes()) == sorted(SEED)
        rows = _rows(make.ledger)
        assert sum(r["event"] == "acquire" for r in rows) >= 3, rows
        assert _open(rows) == 0, f"open relay rows after stop: {rows}"
        assert {r["subpool"] for r in rows} == {make.subpool} and rows[-1]["width"] == 8, rows
    finally:
        make.close()


def _home_per_copy_then_at_the_lifeline(make):
    """3 copies out and L held: nothing home; one copy back, one token; L closed, the rest; done EOF at exit."""
    assert make.settle(0, budget=0.5) == 0 and _open(_rows(make.ledger)) == 3, "a token went home while copied"
    os.write(make.w, bytes(make.held[:1]))
    assert make.settle(1) == 1, "a copy read back is one token home"
    assert make.relay.poll() is None and _readable(make.r) == 0
    os.close(make.life)
    make.life = None
    assert make.settle(3) == 3 and make.wait_done() < 2.0
    assert sorted(make.vault_bytes()) == sorted(SEED)
    assert _readable(make.r) == 0, "the stop refilled the pool"
    rows = _rows(make.ledger)
    assert sum(r["event"] == "acquire" for r in rows) == 3 and _open(rows) == 0, rows


def test_ctl_eof_sends_a_token_home_per_copy_back_and_the_rest_at_the_lifeline(tmp_path, helper):
    make = _Make(tmp_path, helper, "ceiling", ctl_writer=b"+" * 7)
    try:
        assert make.take_until(3) == 3
        os.kill(make.writer.pid, signal.SIGKILL)
        make.writer.wait()
        _home_per_copy_then_at_the_lifeline(make)
        assert make.relay.wait(timeout=10) == 0, make.relay.stderr.read()
    finally:
        make.close()


def test_a_pool_that_is_the_vault_is_refused(tmp_path, helper):
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, SEED)
    ctl_r, ctl_w = os.pipe()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BST_TRACE", "MAKEFLAGS"))}
    env["MAKEFLAGS"] = f" --jobserver-auth=fifo:{tmp_path / 'vault'}"
    argv = [helper, "relay", "--attach", f"fifo:{tmp_path / 'vault'}", "--ctl", str(ctl_r), "--life", str(ctl_w)]
    os.write(ctl_w, b"+++++++-")  # before the spawn: a refusal at once closes ctl's read end
    proc = subprocess.Popen(argv, env=env, pass_fds=(ctl_r, ctl_w), stderr=subprocess.PIPE, text=True)
    os.close(ctl_r)
    try:
        assert proc.wait(timeout=10) == 2, proc.stderr.read()
        assert "is the vault" in proc.stderr.read()
        assert _readable(vault) == len(SEED)
    finally:
        os.close(ctl_w)
        os.close(vault)


def test_a_caught_signal_sends_every_token_home_then_re_raises(tmp_path, helper):
    make = _Make(tmp_path, helper, "ceiling")
    try:
        os.write(make.ctl, b"+" * 7)
        assert make.take_until(3) == 3
        make.relay.send_signal(signal.SIGTERM)
        _home_per_copy_then_at_the_lifeline(make)
        assert make.relay.wait(timeout=10) == -signal.SIGTERM
        line = "bga: make-relay: signal 15: feeding stops; 3 tokens held until make's children leave"
        assert line in make.relay.stderr.read().decode(), "the caught signal is said once"
    finally:
        make.close()


def test_width_one_is_never_fed(tmp_path, helper):
    make = _Make(tmp_path, helper, "adaptive")
    try:
        assert make.take_until(1, budget=1.0) == 0, "width 1 borrowed from the vault"
        assert _readable(make.vault) == len(SEED)
    finally:
        make.close()


def test_with_no_vault_each_seed_byte_passes_into_the_pipe(tmp_path, helper):
    make = _Make(tmp_path, helper, "ceiling", vault=False)
    try:
        os.write(make.ctl, b"+++")
        assert make.take_until(3) == 3
        assert _readable(make.vault) == len(SEED), "a vault MAKEFLAGS does not name was read"
        assert [r["event"] for r in _rows(make.ledger)] == ["unavailable"]
    finally:
        make.close()


@pytest.mark.parametrize("which", ["--ctl", "--done"])
def test_a_ctl_or_done_that_is_the_vault_is_refused(tmp_path, helper, which):
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, SEED)
    r, w = os.pipe()
    other_r, other_w = os.pipe()
    fds = {"--ctl": vault, "--done": other_w} if which == "--ctl" else {"--ctl": other_r, "--done": vault}
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BST_TRACE", "MAKEFLAGS"))}
    env["MAKEFLAGS"] = f" --jobserver-auth=fifo:{tmp_path / 'vault'}"
    argv = [helper, "relay", "--attach", f"{r},{w}", "--ctl", str(fds["--ctl"]), "--done", str(fds["--done"])]
    argv += ["--life", str(other_r if which == "--ctl" else other_w)]
    proc = subprocess.Popen(argv, env=env, pass_fds=(r, w, vault, other_r, other_w), stderr=subprocess.PIPE, text=True)
    try:
        assert proc.wait(timeout=10) == 2, proc.stderr.read()
        assert "is the vault" in proc.stderr.read()
        assert _readable(vault) == len(SEED)
    finally:
        for fd in (r, w, vault, other_r, other_w):
            os.close(fd)
