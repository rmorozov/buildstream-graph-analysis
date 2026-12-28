"""UX-2672: a relay whose make always has work still lets another waiter win a token.

make's returned token goes back into the relay's pipe and the next job takes it there, so the vault never saw it: a
ready build beside a relayed or gated `make -j16` waited 9 and 16 s, a second make for ever. Now, with the vault empty,
the relay waits on that pipe as a client would and offers what it wins: home, up to three ticks in the vault. The stand-in make
here (`--attach`, and a child of `relay N`) returns a copy and waits 4 ms before it reads one again, so an offer is won
on its first try. A waiter gets every token in turn, each later than the last as the relay holds fewer; with nobody
waiting the token is back after three, the pause doubles to 1 s and the width is whole; a refused `release` row, audited
or not, keeps the token and its copy. A child of `relay N` whose read end would block gets no offers; a make 4.2 jsgate is
in takes a token gone between its pselect and its read as none, and ends its jobs. A fault
at each step of an offer keeps the books, and a make's exit still ends the relay before its tick. A relay short of a token takes one that rests 3 ms in the vault. Real makes (the host's): two
relays share a pool of 8, and three ready builds under the patched scheduler's floor start beside a `make -j16`.
"""

import asyncio
import fcntl
import json
import os
import signal
import struct
import subprocess
import sys
import termios
import threading
import time

import pytest

from tests.jobserver_harness import MiniBst
from tests.unit import test_a_makes_own_width_is_a_ceiling_inside_the_pool as ceiling
from tests.unit import test_an_attached_relay_feeds_a_pool_it_did_not_make as attached
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, makes  # noqa: F401
from tests.unit.test_an_attached_relay_feeds_a_pool_it_did_not_make import helper  # noqa: F401
from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(60)
WINDOW_S = 0.004  # what the stand-in leaves its returned copy in the pipe before its next job looks for one


class _Busy(attached._Make):
    """A make that never runs out of jobs: at width 8 it holds every copy, and one job ends each turn."""

    def __init__(self, tmp_path, helper, seed=3, **extra):  # noqa: F811
        super().__init__(tmp_path, helper, "ceiling", **extra)
        os.write(self.vault, b"+" * (seed - 3))
        os.write(self.ctl, b"+" * 7)
        assert self.take_until(seed) == seed

    def _nonblock(self, fd):
        try:
            return os.read(fd, 1)
        except BlockingIOError:
            return b""

    def turn(self, takes=False, stall=0.0):
        """One job ends and the next one looks for its token; `takes`: a waiter reads the vault all the while; `stall`:
        after an offer the host keeps make from its pipe until the token is back, and for `stall` s after the job's end."""
        won, until, stalls = b"", time.monotonic() + 1, stall and len(self.held) < 3
        while stalls and not attached._readable(self.r) and time.monotonic() < until:
            time.sleep(0.001)
        self.held.extend(self._nonblock(self.r))  # one copy left by a stall and one returned: the relay sends one home
        if self.held:
            os.write(self.w, bytes([self.held.pop()]))
        time.sleep(stall if stalls else 0)
        start = time.monotonic()
        while (spent := time.monotonic() - start) < (2 if stall else 8) * WINDOW_S:
            won += self._nonblock(self.vault) if takes else b""
            self.held.extend(self._nonblock(self.r) if spent > WINDOW_S else b"")
            time.sleep(0.0005)
        return won


@pytest.fixture
def busy(tmp_path, helper):  # noqa: F811
    made = []

    def start(**kw):
        made.append(_Busy(tmp_path, helper, **kw))
        return made[-1]

    yield start
    for make in made:
        make.close()


def _times(make, event):
    return [row["t"] for row in attached._rows(make.ledger) if row["event"] == event]


def test_a_waiter_wins_every_token_the_later_the_fewer_are_left(busy):
    make, won = busy(seed=7), []
    until = time.monotonic() + 12
    while len(won) < 7 and time.monotonic() < until:
        won.extend(make.turn(takes=True))
    gone = _times(make, "release")
    assert len(won) == 7 and len(gone) == 7, f"{len(won)} of 7 tokens in 12 s, offers at {gone}"
    assert gone[6] - gone[5] > 2 * (gone[1] - gone[0]), f"the last pause is no longer than the first: {gone}"
    assert attached._open(attached._rows(make.ledger)) == 0


def _stop_in_an_offer(make, stop_s, until):
    """The host keeps the relay off the CPU for `stop_s` in one offer after the third: it is stopped, and its byte rests."""
    pid, rests = make.relay.pid, lambda: struct.unpack("i", fcntl.ioctl(make.vault, termios.FIONREAD, b"\0" * 4))[0]
    while time.time() < until:
        if len(_times(make, "release")) < 4 or not rests():
            time.sleep(0.001)
            continue
        os.kill(pid, signal.SIGSTOP)
        try:
            while open(f"/proc/{pid}/stat").read().rpartition(")")[2].split()[0] != "T":
                time.sleep(0.001)
            if rests():  # else it took the byte back before the stop landed: the next offer
                time.sleep(stop_s)
                return
        finally:
            os.kill(pid, signal.SIGCONT)


@pytest.mark.parametrize("stop_s, stall", [(0, 0), (0.27, 0), (0, 0.03)], ids=["runs", "stopped once", "make stalls"])
def test_with_nobody_waiting_the_width_is_whole_and_the_offers_thin_out(busy, stop_s, stall):
    """UX-2763: a busy host may hold the relay off the CPU through one offer, so the usual return is what is bound."""
    make, start, short, turns = busy(), time.time(), 0, 0
    stopper = threading.Thread(target=_stop_in_an_offer, args=(make, stop_s, start + 20), daemon=True)
    if stop_s:
        stopper.start()
    until = start + 6
    while time.time() < until:
        if stopper.is_alive():
            until = max(until, time.time() + 2)  # the offer after the stopped one ends its reading
        make.turn(stall=stall)
        turns += 1
        short += len(make.held) < 3
    span, gone = until - start, [t for t in _times(make, "release") if t > start]
    assert 4 <= len(gone) <= 4 + span, f"{len(gone)} offers in {span:.1f} s"
    assert all(b - a >= 0.8 for a, b in zip(gone[-3:], gone[-2:], strict=False)), f"the pause did not grow: {gone}"
    assert gone[1] - gone[0] < 0.5, f"the first pause is the longest: {gone}"
    back = [min(t for t in _times(make, "acquire") if t >= a) - a for a in gone[:-1]]
    held_off = max(back) / (8 * WINDOW_S)  # the turns one stall of the host costs
    assert short <= 2 * len(gone) + held_off, f"short of a token on {short} of {turns} turns for {len(gone)} offers"
    usual = sorted(back)[len(back) // 2]
    assert usual < 0.05 and min(back) >= 0.029, f"back in the relay after {back} s: a tick is 0.01"
    assert not stop_s or max(back) > 0.2, f"the stop missed its offer: {back}"


@pytest.mark.parametrize("audited", ["1", "0"])
def test_a_refused_release_row_keeps_the_token_and_its_copy(busy, audited):
    make = busy(BST_TRACE_JOBSERVER_AUDITED=audited)
    make.ledger.rename(make.ledger.with_suffix(".was"))
    os.mkfifo(make.ledger)  # no regular file: every append is refused
    lost = b"".join(make.turn(takes=True) for _ in range(100))
    assert lost == b"" and len(make.held) == 3, f"{lost!r} went home with no row; make has {len(make.held)} of 3"
    make.ledger.unlink()
    make.ledger.with_suffix(".was").rename(make.ledger)
    until = time.monotonic() + 5
    while not lost and time.monotonic() < until:
        lost = make.turn(takes=True)
    assert lost, "no offer once the ledger takes rows again"
    make.give_back()
    os.write(make.ctl, b".")
    assert make.settle(2) == 2 and attached._open(attached._rows(make.ledger)) == 0


def test_a_relay_whose_acquire_row_is_refused_looks_once_a_tick(busy):
    """The refused token is back in the vault, which reads ready at once: a watch on it would spin."""
    make = busy()
    os.write(make.ctl, b"+" * 32)
    make.ledger.rename(make.ledger.with_suffix(".was"))
    os.mkfifo(make.ledger)
    os.write(make.vault, b"+")

    def spent():
        return sum(map(int, open(f"/proc/{make.relay.pid}/schedstat").read().split()[:1])) / 1e9

    start = spent()
    time.sleep(1)
    used, until, back = spent() - start, time.monotonic() + 10, b""
    while not back and time.monotonic() < until:  # the relay holds it for a moment in each look (UX-3331)
        back = make._nonblock(make.vault)
    assert back == b"+" and used < 0.3, f"{back!r} in the vault, {used:.2f} s of CPU in 1 s"


def test_a_relay_short_of_a_token_takes_one_that_rests_three_milliseconds(busy):
    """A plain make's returned token rests far less than the relay's 10 ms tick before its next job reads it."""
    make, took = busy(), 0
    os.write(make.ctl, b"+" * 32)  # width 40: short of a token throughout
    for turn in range(20):
        time.sleep(0.007 + turn * 0.0004)  # no beat with the tick
        os.write(make.vault, b"+")
        time.sleep(0.003)
        if not make._nonblock(make.vault):
            took += 1
            make.take_until(len(make.held) + 1, settle=0)
    assert took >= 14, f"{took} of 20 tokens taken"


FAKE = f"""
import os, re, sys, time
r, w = map(int, re.search(r"auth=(\\d+),(\\d+)", os.environ["MAKEFLAGS"]).groups())
held = os.read(r, 1) + os.read(r, 1) + os.read(r, 1)
if "blocks" in sys.argv:
    r = os.open(f"/proc/self/fd/{{r}}", os.O_RDONLY)  # its own description: the pool's stays blocking
os.set_blocking(r, False)
until = time.time() + float(sys.argv[1])
while time.time() < until:
    if held:
        os.write(w, held[:1]); held = held[1:]
    time.sleep({WINDOW_S})
    for _ in range(30):
        try:
            held += os.read(r, 1)
        except BlockingIOError:
            time.sleep(0.001)
os.write(w, held)
"""


@pytest.mark.parametrize("blocks", [[], ["blocks"]])
def test_the_relay_a_wrapped_make_runs_under_offers_too(tmp_path, helper, blocks):  # noqa: F811
    env, vault, ledger = _pool(tmp_path, 3)
    proc = subprocess.Popen(
        [helper, "relay", "4", "--mode", "ceiling", "--", sys.executable, "-c", FAKE, "4", *blocks],
        env=dict(env, MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}"), stderr=subprocess.PIPE, text=True,
    )  # fmt: skip
    until, won = time.monotonic() + 10, b""
    while len(attached._rows(ledger)) < 3 and time.monotonic() < until:
        time.sleep(0.01)
    ends = time.monotonic() + 3
    while time.monotonic() < ends:
        try:
            won += os.read(vault, 1)
        except BlockingIOError:
            time.sleep(0.001)
    err = proc.communicate(timeout=30)[1]
    assert proc.returncode == 0 and not err, err
    os.write(vault, won)
    assert len(os.read(vault, 64)) == 3 and attached._open(attached._rows(ledger)) == 0
    assert len(won) == (0 if blocks else 3), f"a waiter won {len(won)} of 3 tokens in 3 s"


OFFER_FAULTS = [
    (step, kind) for step, kinds in {
        "read other": ("SIGTERM", "SIGKILL"),
        "write ledger release": ("SIGTERM", "SIGKILL", "ENOSPC", "short"),
        "write vault": ("SIGTERM", "SIGKILL", "EAGAIN"),
    }.items() for kind in kinds
]  # fmt: skip


@ceiling.X86
def test_the_stand_ins_first_release_is_an_offer(tmp_path, helper):  # noqa: F811
    run, vault, rows = ceiling._walk(tmp_path, helper, None, cmd=[sys.executable, "-c", FAKE, "1.5"])
    events = [row["event"] for row in rows]
    assert run.returncode == 0 and len(vault) == 3 and ceiling._open(rows) == 0, (vault, rows)
    assert events[events.index("release") + 1] == "acquire" and events.count("release") > 3 + 1, events


@ceiling.X86
@pytest.mark.parametrize(("step", "kind"), OFFER_FAULTS)
def test_a_fault_at_a_step_of_an_offer_keeps_the_books(tmp_path, helper, step, kind):  # noqa: F811
    """`relay 4` over the stand-in for 1.5 s: its first release rows are offers, as its make never leaves two idle."""
    fault = ((step, 0), kind, *(["self"] if kind.startswith("SIG") else []))
    run, vault, rows = ceiling._walk(tmp_path, helper, None, fault, cmd=[sys.executable, "-c", FAKE, "1.5"])
    lost = 1 if kind == "SIGKILL" and step in ceiling.LOSES else 0
    assert run.applied and len(set(vault)) == len(vault) and set(vault) <= set(ceiling.SEED), (vault, rows)
    assert len(vault) + ceiling._open(rows) == len(ceiling.SEED) - lost, (run.returncode, vault, rows)
    if kind != "SIGKILL":
        assert ceiling._open(rows) == 0 and run.returncode == (-signal.SIGTERM if kind == "SIGTERM" else 0), rows


#: Upstream 4.2: O_NONBLOCK never set, a one-byte read's EAGAIN fatal; the first byte pselect reports is gone by then.
THIEF = """#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <sys/select.h>
#include <sys/syscall.h>
#include <unistd.h>
int fcntl(int fd, int cmd, ...)
{
    va_list a;
    va_start(a, cmd);
    long v = va_arg(a, long);
    va_end(a);
    return ((int (*)(int, int, long))dlsym(RTLD_NEXT, "fcntl"))(fd, cmd, cmd == F_SETFL ? v & ~O_NONBLOCK : v);
}
ssize_t read(int fd, void *buf, size_t n)
{
    ssize_t k = ((ssize_t (*)(int, void *, size_t))dlsym(RTLD_NEXT, "read"))(fd, buf, n);
    if (k < 0 && n == 1 && errno == EAGAIN)
        _exit(9);
    return k;
}
typedef int wait(int, fd_set *, fd_set *, fd_set *, const struct timespec *, const sigset_t *);
int pselect(int n, fd_set *r, fd_set *w, fd_set *e, const struct timespec *t, const sigset_t *s)
{
    static int took;
    int k = ((wait *)dlsym(RTLD_NEXT, "pselect"))(n, r, w, e, t, s);
    char c[8];
    if (k > 0 && !took++)
        syscall(SYS_read, n - 1, c, sizeof c);
    return k;
}
"""


def test_a_4_2_whose_token_was_taken_reaps_and_goes_on(tmp_path, makes, gate):  # noqa: F811
    """Its own read would wait on the empty pool for good, the first job unreaped."""
    cc, why = prebuilt.compiler()
    assert cc, why
    (tmp_path / "thief.c").write_text(THIEF)
    subprocess.run([*cc, "-shared", "-fPIC", "-o", tmp_path / "thief.so", tmp_path / "thief.c", "-ldl"], check=True)
    env, vault, _ledger = _pool(tmp_path, 2)
    (tmp_path / "M").write_text("all: a b c d\na b c d: ; @sleep 0.1; echo x >> ran\n")
    pair = os.open(tmp_path / "vault", os.O_RDWR)
    env.update(LD_PRELOAD=f"{tmp_path / 'thief.so'} {gate}", BGA_TOKEN="/bin/true")
    env["MAKEFLAGS"] = f" -j --jobserver-auth={pair},{pair}"
    argv = [makes("4.2.1") / "make", "-f", "M"]
    try:
        proc = subprocess.run(argv, cwd=tmp_path, env=env, pass_fds=(pair,), timeout=20)
        assert (proc.returncode, (tmp_path / "ran").read_text()) == (0, "x\n" * 4)
        assert ceiling._readable(vault) == 0, "the thief took no token"
    finally:
        os.close(pair)
        os.close(vault)


NO_PSELECT = """#include <unistd.h>
const char *const volatile MARKS[] = {"GNU Make", "--jobserver-auth"};
int main(int argc, char **argv)
{
    char c;
    return MARKS[argc - 1] && read(argv[0][0] ? 3 : 0, &c, 1) == 1 ? 0 : 9;
}
"""


def test_a_4_2_built_without_pselect_waits_in_its_own_read(tmp_path, gate):  # noqa: F811
    """It has no other wait for a token: a 0 there is fatal to it."""
    cc, why = prebuilt.compiler()
    assert cc, why
    (tmp_path / "make.c").write_text(NO_PSELECT)
    subprocess.run([*cc, "-o", tmp_path / "make", tmp_path / "make.c"], check=True)
    env, vault, _ledger = _pool(tmp_path, 0)
    pair = os.open(tmp_path / "vault", os.O_RDWR)
    env.update(LD_PRELOAD=gate, BGA_TOKEN="/bin/true", MAKEFLAGS=" -j --jobserver-auth=3,3")
    line = f'exec 3<>/proc/self/fd/{pair}; exec "$0"'
    proc = subprocess.Popen(["bash", "-c", line, tmp_path / "make"], env=env, pass_fds=(pair,))
    time.sleep(0.3)
    early = proc.poll()
    os.write(vault, b"+")
    rc = proc.wait(10)
    os.close(pair)
    os.close(vault)
    assert (early, rc) == (None, 0), "the read came back with no token"


def test_a_makes_exit_ends_its_relay_before_the_tick(tmp_path, helper):  # noqa: F811
    env, vault, _ledger = _pool(tmp_path, 3)
    took = []
    for _ in range(20):
        start = time.monotonic()
        subprocess.run([helper, "relay", "4", "--", "true"], env=env, check=True)
        took.append(time.monotonic() - start)
    os.close(vault)
    assert min(took) < 0.01, f"the shortest of 20 runs of `true` took {min(took):.4f} s: a tick is 0.01"


def _pool(tmp_path, tokens):
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+" * tokens)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BST_TRACE", "MAKE", "BGA_", "LD_PRELOAD"))}
    env.update(
        MAKEFLAGS=f" -j --jobserver-auth=fifo:{tmp_path / 'vault'}",
        BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "ledger.jsonl"),
        BST_TRACE_JOBSERVER_AUDITED="1",
    )
    return env, vault, tmp_path / "ledger.jsonl"


def _real(tmp_path, helper, env, width, gated=None):  # noqa: F811
    """The host's make at `-jN` over jobs of 0.1-0.4 s that never end, relayed, or fed by `gated`'s jsgate.so."""
    names = " ".join(f"t{i}" for i in range(4000))
    if not (tmp_path / "M").exists():  # never under an earlier make still reading it: it would find no targets
        (tmp_path / "M").write_text(f"all: {names}\nt%:\n\t@sleep 0.$$(( ($* * 7) % 4 + 1 ))$*\n")
    argv = ["make", "-s", "-f", "M"]
    if gated:
        env = dict(env, LD_PRELOAD=gated, BGA_TOKEN=helper)
        argv += [f"-j{width}"]
    else:
        argv = [helper, "relay", str(width), "--style", "pair", "--", *argv]
    return subprocess.Popen(argv, cwd=tmp_path, env=env, stderr=subprocess.DEVNULL, start_new_session=True)


def _held(ledger):
    held = {}
    for row in attached._rows(ledger):
        held[row["pid"]] = held.get(row["pid"], 0) + (row["tokens"] if row["event"] == "acquire" else -row["tokens"])
    return held


def test_a_second_relayed_make_gets_a_share_of_the_pool(tmp_path, helper):  # noqa: F811
    env, vault, ledger = _pool(tmp_path, 7)
    procs = [_real(tmp_path, helper, env, 8)]
    try:
        until = time.monotonic() + 10
        while sum(_held(ledger).values()) < 7 and time.monotonic() < until:
            time.sleep(0.05)
        assert list(_held(ledger).values()) == [7]
        procs.append(_real(tmp_path, helper, env, 8))
        until, share = time.monotonic() + 30, []
        while time.monotonic() < until and (not share or max(share) < 3):
            time.sleep(0.2)
            share.append(_held(ledger).get(procs[1].pid, 0))
    finally:
        for proc in procs:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        os.close(vault)
    assert max(share) >= 3, f"the second make held {share[::10]} of 7 tokens"


@pytest.mark.parametrize("route", ["relayed", "gated"])
def test_the_builds_under_the_floor_start_beside_a_wide_make(tmp_path, helper, gate, route):  # noqa: F811
    env, vault, ledger = _pool(tmp_path, 15)
    make = _real(tmp_path, helper, env, 16, gate if route == "gated" else None)
    loop = asyncio.new_event_loop()
    try:
        until = time.monotonic() + 10
        while sum(_held(ledger).values()) < 15 and time.monotonic() < until:
            time.sleep(0.05)
        assert list(_held(ledger).values()) == [15]
        bst = MiniBst(loop, 16, vault, str(tmp_path / "bst.jsonl"), True, floor=4)
        start, starts, real = time.monotonic(), [], bst.harvest_jobs

        def harvest():
            jobs = real()
            starts.extend(round(time.monotonic() - start, 2) for _ in jobs)
            if len(starts) >= 4:
                loop.stop()
            return jobs

        bst.harvest_jobs = harvest
        bst.enqueue(16)
        loop.call_later(20, loop.stop)
        loop.run_forever()
    finally:
        loop.close()
        os.killpg(make.pid, signal.SIGKILL)
        make.wait()
        os.close(vault)
    assert len(starts) == 4, f"builds started at {starts} of 20 s"
    rows = [json.loads(line) for line in (tmp_path / "bst.jsonl").read_text().splitlines() if line]
    assert [row["event"] for row in rows] == ["acquire"] * 3, rows
