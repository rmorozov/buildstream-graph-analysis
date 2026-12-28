"""UX-2760: while a ready build under the patched scheduler's floor waits for a token, the relays leave it theirs.

bst says so in one byte, `<gate>.waits`, at each refusal, and a relay short of a token, or about to borrow, then reads
no vault. A token left there 50 ms ends that: the relay lowers the byte and does not hear it for 1 s, and a live bst's
next refusal says it again. A relay with no token for 10 s competes for 1 s, the byte left as it is.
"""

import asyncio
import os
import select
import signal
import subprocess
import sys
import time
import types

import pytest

from tests.jobserver_harness import MiniBst
from tests.unit import test_a_relay_offers_its_tokens_to_who_waits as offers
from tests.unit import test_an_attached_relay_feeds_a_pool_it_did_not_make as attached
from tests.unit.test_an_attached_relay_feeds_a_pool_it_did_not_make import helper  # noqa: F401
from tools.jobserver import bst_patch, bst_scheduler

pytestmark = pytest.mark.timeout(90)
YIELD_S, DEAF_S = 0.05, 1.0


class _Bst(MiniBst):
    """A `MiniBst` on a FIFO and a byte of its own; `said` is each value written to the byte."""

    def __init__(self, tmp_path, monkeypatch, tokens=0, floor=3):
        os.mkfifo(tmp_path / "vault")
        self.vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
        os.write(self.vault, b"+" * tokens)
        super().__init__(asyncio.new_event_loop(), 16, self.vault, str(tmp_path / "bst.jsonl"), True, floor=floor)
        self.tokens.waits, self.said = bst_patch.waits_fd({"BST_TRACE_JOBSERVER_GATE": str(tmp_path / "gate")}), []
        real = os.pwrite

        def pwrite(fd, data, at):
            if fd == self.tokens.waits:
                self.said.append(data.decode())
            return real(fd, data, at)

        monkeypatch.setattr(bst_scheduler.os, "pwrite", pwrite)

    def run(self, seconds=0.02, tokens=0):
        os.write(self.vault, b"+" * tokens)
        timer = self.loop.call_later(seconds, self.loop.stop)
        self.loop.run_forever()
        timer.cancel()
        for _ in range(5):  # what a stalled run left queued: a harvest and the byte behind it
            self.loop.call_soon(self.loop.stop)
            self.loop.run_forever()
        return len(self._active_jobs), os.pread(self.tokens.waits, 1, 0)

    def close(self):
        self.loop.close()
        os.close(self.vault)
        os.close(self.tokens.waits)


@pytest.fixture
def bst(tmp_path, monkeypatch):
    made = []

    def start(**kw):
        made.append(_Bst(tmp_path, monkeypatch, **kw))
        return made[-1]

    yield start
    for one in made:
        one.close()


def test_the_byte_is_up_while_a_build_under_the_floor_waits(bst):
    one = bst()
    one.enqueue(5)
    assert one.run() == (1, b"1")
    assert one.run(tokens=1) == (2, b"1"), "the third build still waits"
    assert one.run(tokens=1) == (3, b"0"), "past the floor nobody is to leave a token"
    assert one.said == ["1", "1", "0"], "the byte flapped inside a harvest, or a refusal did not say it"


def test_a_byte_a_relay_lowered_is_said_again_at_the_next_refusal(bst, tmp_path):
    one = bst()
    one.enqueue(5)
    assert one.run() == (1, b"1")
    _waits(tmp_path, "0")
    one._sched()
    assert one.run() == (1, b"1")


def test_a_build_with_no_slot_of_bsts_own_asks_no_token(bst):
    one = bst()
    one.enqueue(3)
    assert one.run() == (1, b"1")
    one.resources.reserve = lambda *_args, **_kw: False  # a job of another queue has the last one
    one._sched()
    assert one.run() == (1, b"0")


def test_a_token_a_release_kept_lowers_the_byte(bst):
    one = bst(tokens=1)
    one.enqueue(3)
    assert one.run() == (2, b"1")
    one.loop.call_soon(one.completed, one._active_jobs[0], "OK")
    assert one.run() == (2, b"0")


def test_a_token_read_before_the_reader_saw_it_lowers_the_byte(bst):
    one = bst()
    one.enqueue(2)
    assert one.run() == (1, b"1")

    def same_pass():  # the write and the harvest in one batch: the vault is empty again at the next select
        one.loop.call_soon(os.write, one.vault, b"+")
        one._sched()

    one.loop.call_soon(same_pass)
    assert one.run() == (2, b"0")


@pytest.mark.parametrize("end", ["the last build ends", "a wake finds nothing ready"])
def test_the_byte_falls_with_nothing_ready(bst, end):
    one = bst()
    one.enqueue(2)
    assert one.run() == (1, b"1")
    one.ready = 0
    if end == "the last build ends":
        one.loop.call_soon(one.completed, one._active_jobs[0], "OK")
        assert one.run() == (0, b"0")
    else:
        assert one.run(tokens=1) == (1, b"0")


def test_while_memory_binds_only_the_named_floor_raises_it(bst, tmp_path):
    one = bst(tokens=1, floor=2)
    (tmp_path / "scarce").write_text("1")
    one.tokens.scarce = os.open(tmp_path / "scarce", os.O_RDONLY)
    one.enqueue(6)
    assert one.run() == (2, b"0")
    os.close(one.tokens.scarce)


def test_the_patch_starts_the_byte_at_zero_beside_the_gate(tmp_path, capsys):
    env = {"BST_TRACE_JOBSERVER_GATE": str(tmp_path / "gate")}
    (tmp_path / "gate.waits").write_text("1")  # an earlier bst's
    fd = bst_patch.waits_fd(env)
    assert (os.pread(fd, 9, 0), len(env), os.get_inheritable(fd)) == (b"0", 1, False)
    os.close(fd)
    assert bst_patch.waits_fd({}) is None and capsys.readouterr().err == ""
    (tmp_path / "gate.waits").unlink()
    (tmp_path / "gate.waits").symlink_to(tmp_path / "elsewhere")
    assert bst_patch.waits_fd(env) is None and not (tmp_path / "elsewhere").exists()
    (tmp_path / "gate.waits").unlink()
    os.mkfifo(tmp_path / "gate.waits")
    before = len(os.listdir("/proc/self/fd"))
    assert bst_patch.waits_fd(env) is None and len(os.listdir("/proc/self/fd")) == before
    assert capsys.readouterr().err.count("the relays are not told") == 2


def test_the_launcher_hands_the_byte_to_every_build_queue(tmp_path, monkeypatch):
    """`main` to `install` to the queue's resources, on a stub of the BuildStream names both read."""

    class Queue:
        def __init__(self, scheduler):
            self._resources = scheduler.resources

    class BuildQueue(Queue):
        pass

    class Job:
        def terminate(self):
            pass

    got = []

    def cli():
        tokens = BuildQueue(types.SimpleNamespace(resources=None))._resources
        got.append((os.fstat(tokens.waits).st_ino, tokens.floor))
        return 0

    for name, module in {
        "": {"__version__": "stub"},
        "._scheduler.queues.buildqueue": {"BuildQueue": BuildQueue},
        "._scheduler.queues.queue": {"Queue": Queue},
        "._scheduler.jobs.job": {"Job": Job},
        ".utils": {"_kill_process_tree": lambda pid: None},
        "._frontend": {"cli": cli},
    }.items():
        monkeypatch.setitem(sys.modules, "buildstream" + name, types.SimpleNamespace(**module))
    os.mkfifo(tmp_path / "vault")
    for name, value in {
        "BGA_BST_PATCH": "jobserver",
        "BGA_BST_PATCH_FLOOR": "4",
        "BST_TRACE_JOBSERVER": str(tmp_path / "vault"),
        "BST_TRACE_JOBSERVER_GATE": str(tmp_path / "gate"),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(bst_patch, "moved", lambda: None)
    monkeypatch.setattr(sys, "argv", ["bst"])
    with pytest.raises(SystemExit) as done:
        bst_patch.main(["build"])
    assert done.value.code == 0 and got == [((tmp_path / "gate.waits").stat().st_ino, 4)]


@pytest.fixture
def make(tmp_path, helper):  # noqa: F811
    """A stand-in make on a relay with 3 tokens; `waits(b)` writes the byte its relay reads."""
    made = []

    def start(mode="ceiling", more=b"+" * 32, at=tmp_path, **env):
        env = {"BST_TRACE_JOBSERVER_GATE": str(at / "gate").replace("{", "{{"), **env}
        one = attached._Make(at, helper, mode, **env)
        made.append(one)
        os.write(one.ctl, b"+" * 3 + more)
        assert one.take_until(3) == 3
        return one

    yield start
    for one in made:
        one.close()


def _waits(tmp_path, value):
    (tmp_path / "gate.waits").write_text(value)


def _rest(one, budget=5.0):
    """Seconds a token stays in the vault before the relay takes it; the make takes the copy."""
    start = time.monotonic()
    os.write(one.vault, b"x")
    while attached._readable(one.vault) and time.monotonic() - start < budget:
        time.sleep(0.0005)
    spent = time.monotonic() - start
    assert spent < budget, "the relay never took the token"
    one.take_until(len(one.held) + 1, settle=0)
    return spent


def test_a_token_is_left_to_the_build_then_taken_and_the_byte_not_heard(tmp_path, make):
    one = make()
    _waits(tmp_path, "1")
    time.sleep(0.05)
    first, lowered = _rest(one), (tmp_path / "gate.waits").read_text()
    _waits(tmp_path, "1")  # a live bst's next refusal
    deaf = [_rest(one) for _ in range(8)]
    time.sleep(DEAF_S + 0.1)
    again = _rest(one)
    assert lowered == "0", "the other relays still heed a byte this one found stale"
    assert first >= YIELD_S * 0.9 and again >= YIELD_S * 0.9, (first, again)
    assert first < 2 and min(deaf) < YIELD_S / 2, f"a byte left behind: {first}, then {deaf}"
    _waits(tmp_path, "0")
    assert min(_rest(one) for _ in range(5)) < YIELD_S / 2


def test_a_reader_that_comes_a_tick_later_wins_every_token(tmp_path, make):
    one, won = make(), 0
    _waits(tmp_path, "1")
    time.sleep(0.05)
    for _ in range(10):
        os.write(one.vault, b"x")
        time.sleep(0.012)
        won += len(one.vault_bytes())
        time.sleep(0.012)
    assert won >= 7, f"the build won {won} of 10 tokens"  # a relay that takes leaves 0 or 1


def test_a_borrow_leaves_the_token_too(tmp_path, make):
    one = make("adaptive", more=b"")  # width 4, 3 held: a further token is borrowed
    _waits(tmp_path, "1")
    (tmp_path / "gate").write_text("green\n")
    time.sleep(0.05)
    os.utime(tmp_path / "gate")
    assert YIELD_S * 0.9 <= _rest(one) < 0.7


def test_a_borrow_after_a_token_that_went_counts_its_own_rest(tmp_path, make):
    one = make("adaptive", more=b"")
    _waits(tmp_path, "1")
    (tmp_path / "gate").write_text("green\n")
    os.write(one.vault, b"x")
    time.sleep(0.02)
    one.vault_bytes()  # the build took it; then a lull
    time.sleep(0.1)
    os.utime(tmp_path / "gate")
    assert YIELD_S * 0.9 <= _rest(one) < 0.7


@pytest.mark.parametrize("stalled", [False, True], ids=["", "stalled"])
@pytest.mark.parametrize("mode, more", [("ceiling", b"+" * 32), ("adaptive", b"")], ids=["short", "borrowing"])
def test_a_relay_that_gets_none_for_ten_seconds_competes_again(tmp_path, make, mode, more, stalled):
    """Tokens that others take within 15 ms never rest long enough to say the byte is stale. A host that stalls either
    side lets one rest: the relay lowers the byte and takes the next, so such a try says nothing of the ten seconds."""
    for tries in range(4):
        (here := tmp_path / str(tries)).mkdir()
        spent = _until_it_competes(here, make(mode, more, at=here), 0.2 if stalled and not tries else 0.015)
        byte = (here / "gate.waits").read_text()
        if spent > 9 or byte == "1":
            break
    assert 9 < spent < 18, f"its next token after {spent:.1f} s, the byte {byte}, try {tries}"
    assert byte == "1", "a byte that may be true was lowered for the others"
    assert not stalled or tries, "a token that rested 0.2 s was left"


def _until_it_competes(at, one, rests):
    """Seconds until the relay takes a token, others taking each of them `rests` after it came."""
    had = 3
    _waits(at, "1")
    time.sleep(3)
    os.write(one.vault, b"x")  # with a token in the vault the relay offers no copy of its own
    time.sleep(0.015)
    os.write(one.w, bytes([one.held.pop()]))  # a job ends with none ready: the ten seconds start after it
    time.sleep(0.03)
    one.held.extend(_copy(one))
    one.vault_bytes()
    assert len(one.held) == had
    start = time.monotonic()
    while len(one.held) == had and time.monotonic() - start < 20:
        (at / "gate").write_text("green\n")
        os.write(one.vault, b"x")
        _copy_within(one, rests)
        one.vault_bytes()
        _copy_within(one, 0.025)  # two of the relay's looks: it sees the vault empty between two tokens
    return time.monotonic() - start


def test_a_throttled_relay_still_finds_the_byte_stale(tmp_path, make):
    """40 ms on the CPU, 60 ms off, as under a cgroup's quota: its own gaps are no sign that it wanted nothing."""
    one, start = make(), time.monotonic()
    _waits(tmp_path, "1")
    os.write(one.vault, b"x")
    while attached._readable(one.vault) and time.monotonic() - start < 10:
        one.relay.send_signal(signal.SIGSTOP)
        time.sleep(0.06)
        one.relay.send_signal(signal.SIGCONT)
        time.sleep(0.04)
    assert attached._readable(one.vault) == 0, "10 s with a token in the vault"


def _copy_within(one, seconds):
    """All of `seconds`, a copy read as it comes: a borrowed one left idle for a tick goes home."""
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        if select.select([one.r], [], [], left)[0]:
            one.held.extend(_copy(one))


def _copy(one):
    try:
        return os.read(one.r, 1)
    except BlockingIOError:
        return b""


def test_a_new_relays_first_take_heeds_the_build(tmp_path, helper):  # noqa: F811
    env, vault, ledger = offers._pool(tmp_path, 3)
    env["BST_TRACE_JOBSERVER_GATE"] = str(tmp_path / "gate")
    took = []
    for byte in ("0", *"11111"):
        _waits(tmp_path, byte)
        before = len(attached._rows(ledger)) if ledger.exists() else 0
        subprocess.run([helper, "relay", "4", "--", "true"], env=env, check=True)
        took.append((len(attached._rows(ledger)) if ledger.exists() else 0) - before)
    os.close(vault)
    assert took[0] == 2 and 0 in took[1:], f"ledger rows of a relay over `true`, byte 0 then 1: {took}"


def test_a_relay_on_another_pool_hears_no_byte(tmp_path, make):
    one = make(BST_TRACE_JOBSERVER_POOL="0:0")
    rests = []
    while len(rests) < 3 and (not rests or rests[-1] >= YIELD_S / 2):
        _waits(tmp_path, "1")
        time.sleep(DEAF_S + 0.1 if rests else 0.05)  # past the second in which no relay would hear it
        rests.append(_rest(one))
    assert min(rests) < YIELD_S / 2, rests


def _relays(tmp_path, helper, count, byte):  # noqa: F811
    env, vault, ledger = offers._pool(tmp_path, 15)
    _waits(tmp_path, byte)
    env["BST_TRACE_JOBSERVER_GATE"] = str(tmp_path / "gate")
    env["BST_TRACE_JOBSERVER_SUBPOOL"] = "ceiling"
    return [offers._real(tmp_path, helper, env, 16) for _ in range(count)], vault, ledger


def _stop(procs, vault):
    for proc in procs:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
    os.close(vault)


def test_builds_under_the_floor_start_beside_four_relays(tmp_path, helper):  # noqa: F811
    procs, vault, ledger = _relays(tmp_path, helper, 4, "0")
    loop, starts = asyncio.new_event_loop(), []
    waits = os.open(tmp_path / "gate.waits", os.O_RDWR)
    try:
        until = time.monotonic() + 10
        while sum(offers._held(ledger).values()) < 15 and time.monotonic() < until:
            time.sleep(0.05)
        time.sleep(1)
        bst = MiniBst(loop, 16, vault, str(tmp_path / "bst.jsonl"), True, floor=4)
        bst.tokens.waits, real, start = waits, bst.harvest_jobs, time.monotonic()

        def harvest():
            jobs = real()
            starts.extend(round(time.monotonic() - start, 2) for _ in jobs)
            if len(starts) >= 4:
                loop.stop()
            return jobs

        bst.harvest_jobs = harvest
        bst.enqueue(16)
        loop.call_later(12, loop.stop)
        loop.run_forever()
    finally:
        loop.close()
        os.close(waits)
        _stop(procs, vault)
    assert len(starts) == 4, f"builds started at {starts} of 12 s"


def test_a_byte_left_up_starves_no_relay(tmp_path, helper):  # noqa: F811
    procs, vault, ledger = _relays(tmp_path, helper, 2, "1")
    top = {}
    try:
        until = time.monotonic() + 20
        while time.monotonic() < until and (len(top) < 2 or min(top.values()) < 4):
            time.sleep(0.1)
            for pid, held in offers._held(ledger).items():
                top[pid] = max(held, top.get(pid, 0))
    finally:
        _stop(procs, vault)
    assert len(top) == 2 and min(top.values()) >= 4, f"the most tokens each relay held: {top}"
