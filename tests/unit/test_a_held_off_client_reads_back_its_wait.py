"""`UX-1517`: a client held off the pool for a known time reads that wait back off its own `acquire` row, on
CLOCK_MONOTONIC whatever the wall clock does; a relay's parent acquire records its wait the same way; the report
publishes each element's wait p50/p95/max and short-acquire share, and the broker's `final` row each running
element's `proxy_empty_s`, an endpoint estimate no page calls a bound.
"""

import json
import os
import pathlib
import platform
import re
import subprocess
import time

import pytest
import token_fault

from tools import jobserver
from tools.jobserver import report_block
from tools.jobserver.ledger import read_jobserver_ledger, summarize_jobserver_books, summarize_jobserver_waits
from tools.jobserver.pool import _readable_tokens as pool_readable
from tools.native_trace import prebuilt

REPO = pathlib.Path(__file__).resolve().parents[2]
DEADLINE_MS, REFILL_S, CAP = 300, 0.2, 3
POLL_S = 0.05  # one wrapper poll budget: the slack a loaded host adds to a wake-up
#: The syscall a held-off helper sleeps in (`run`: poll; a relay between steps: rt_sigtimedwait), by arch.
SLEEPS = {"x86_64": {"run": {"7", "271"}, "relay": {"128"}}, "aarch64": {"run": {"73"}, "relay": {"137"}}}
#: Each wall-clock read an hour past the last: a clock stepped between any two reads.
STEPPED = """#define _GNU_SOURCE
#include <time.h>
static long bga_wall_reads;
static int bga_stepped_clock(clockid_t id, struct timespec *ts)
{
    int r = clock_gettime(id, ts);
    if (id == CLOCK_REALTIME)
        ts->tv_sec += 3600 * bga_wall_reads++;
    return r;
}
#define clock_gettime bga_stepped_clock
"""


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


@pytest.fixture(scope="module")
def stepped_helper(tmp_path_factory):
    """This tree's `token.c` with every CLOCK_REALTIME read stepped an hour past the one before."""
    root = tmp_path_factory.mktemp("stepped")
    header, out = root / "stepped.h", root / "bga-token"
    header.write_text(STEPPED, encoding="utf-8")
    cc, why = prebuilt.compiler()
    assert cc is not None, why
    built = subprocess.run([*prebuilt.token_argv(cc, str(out)), "-include", str(header)], capture_output=True)
    assert built.returncode == 0, built.stderr.decode(errors="replace")
    return str(out)


def _sleeping_in(pid):
    try:
        with open(f"/proc/{pid}/syscall", encoding="ascii") as handle:
            return handle.read().split()[0]
    except (OSError, IndexError):
        return None


def _held_off(tmp_path, argv, mode, refill):
    """Run `argv` on an empty vault; once it sleeps waiting, write `refill` tokens `REFILL_S` later (none: never).
    Returns its rows and the seconds from first seeing it wait to the refill landing (None with no refill)."""
    calls = SLEEPS.get(platform.machine(), {}).get(mode)
    assert calls, f"no syscall table for {platform.machine()}"
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_ELEMENT="e.bst")
    held = None
    try:
        proc = subprocess.Popen(argv, env=env)
        give_up = time.monotonic() + 10
        while _sleeping_in(proc.pid) not in calls:
            assert proc.poll() is None and time.monotonic() < give_up, "the helper never waited on the vault"
            time.sleep(0.001)
        seen = time.monotonic()
        if refill:
            while time.monotonic() < seen + REFILL_S:
                time.sleep(0.002)
            os.write(fd, b"+" * refill)
            held = time.monotonic() - seen
        assert proc.wait(timeout=10) == 0
        assert pool_readable(fd) == refill, "every token read went home"
    finally:
        os.close(fd)
    return read_jobserver_ledger(str(ledger)), held


def _acquire(rows):
    (row,) = [row for row in rows if row.get("event") == "acquire"]
    return row


def _run(helper):
    return [helper, "run", "--tool", "cc", "--cap", str(CAP), "--budget-ms", str(DEADLINE_MS), "--", "true"]


def test_a_client_refilled_at_200ms_reads_back_200ms(tmp_path, helper):
    rows, held = _held_off(tmp_path, _run(helper), "run", CAP)
    row = _acquire(rows)
    assert (row["want"], row["got"], row["tokens"]) == (CAP, CAP, CAP), row
    assert REFILL_S <= held <= row["wait_s"] <= held + POLL_S, (held, row)
    waits = summarize_jobserver_waits(rows)["by_element"]["e.bst"]
    assert (waits["max_s"], waits["short"]) == (round(row["wait_s"], 6), 0), waits


def test_a_client_never_refilled_waits_its_deadline_and_gets_nothing(tmp_path, helper):
    rows, _ = _held_off(tmp_path, _run(helper), "run", 0)
    row = _acquire(rows)
    assert (row["want"], row["got"]) == (CAP, 0), row
    assert DEADLINE_MS / 1000 <= row["wait_s"] <= DEADLINE_MS / 1000 + POLL_S, row
    assert summarize_jobserver_waits(rows)["by_element"]["e.bst"]["short_share"] == 1.0


def test_a_wall_clock_step_is_not_a_wait(tmp_path, stepped_helper):
    rows, held = _held_off(tmp_path, _run(stepped_helper), "run", CAP)
    release = next(row for row in rows if row.get("event") == "release")
    row = _acquire(rows)
    assert release["t"] - row["t"] > 3000, "the wall clock stepped inside the helper"
    assert REFILL_S <= held <= row["wait_s"] <= held + POLL_S, (held, row)


def test_a_relays_parent_acquire_records_its_wait(tmp_path, helper):
    argv = [helper, "relay", "2", "--mode", "ceiling", "--", "sleep", "1"]
    rows, held = _held_off(tmp_path, argv, "relay", 1)
    row = _acquire(rows)
    assert (row["tool"], row["want"], row["got"]) == ("make-relay", 1, 1), row
    assert REFILL_S <= held <= row["wait_s"] <= held + POLL_S, (held, row)


def _acq(wait, got=2, want=2, element="e.bst", **extra):
    row = {"event": "acquire", "tool": "cc", "pid": 7, "tokens": got, "t": 1.0, "inv": "i", "element": element}
    return {**row, "want": want, "got": got, "wait_s": wait, **extra}


def test_the_report_publishes_each_elements_wait_percentiles_and_short_share(tmp_path):
    rows = [_acq(n / 100, got=1 if n % 4 == 0 else 2) for n in range(20, 0, -1)]
    rows += [{k: v for k, v in _acq(0.5).items() if k not in ("want", "got", "wait_s")}]  # a shell's row
    rows += [_acq("0.5"), _acq(-1.0), _acq(0.5, want=True), _acq(0.5, element="")]
    waits = summarize_jobserver_waits(rows)
    assert waits["by_element"] == {
        "e.bst": {"acquires": 20, "p50_s": 0.105, "p95_s": 0.19, "max_s": 0.2, "short": 5, "short_share": 0.25}
    }
    assert (waits["unmeasured"], waits["malformed"], waits["unmapped"]) == (1, 3, 1)
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    capture = {
        "jobserver": 4,
        "jobserver_seed": 3,
        "jobserver_auth": "fd",
        "jobserver_pool_mode": "fixed",
        "capacity": 4,
        "jobserver_ledger_path": str(ledger),
        "jobserver_status_path": None,
        "plan_path": None,
        "broker_status_path": None,
        "element_kinds_present": True,
        "jobserver_decisions_path": None,
        "jobserver_wrappers": [],
    }
    assert report_block(capture)["jobserver_waits"] == waits


def test_the_broker_counts_a_proxy_empty_at_both_ends_of_a_tick(tmp_path):
    _path, vault, seeded = jobserver.open_jobserver(2, str(tmp_path))
    os.read(vault, seeded)
    proxies = jobserver.create_jobserver_proxies(str(tmp_path / "proxies"), {"a.bst": "make"})
    ledger = tmp_path / "ledger.jsonl"
    broker = jobserver.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger))
    clock = iter([0.0, 1.0, 2.0, 3.0])
    broker.clock = lambda: next(clock)
    broker.note_running("a.bst", 4)
    for _ in range(3):  # 0 to 2 s: the proxy reads empty after every tick
        broker.tick()
    os.write(vault, b"+")
    broker.tick()  # 3 s: the token lands in the proxy, so 2 to 3 s is not empty at both ends
    broker.stop()
    final = [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "final"][-1]
    assert final["proxy_empty_s"] == {"a.bst": 2.0}, final
    assert summarize_jobserver_books(str(ledger))["token_seconds"]["proxy_empty_s"] == {"a.bst": 2.0}


#: UX-1463 review's rule, kept for the waits: no bound, however phrased.
BOUND_CLAIM = re.compile(r"(lower|upper) bound|\bat (least|most)\b|\bno (more|less) than\b|within one tick", re.I)


def test_no_page_calls_a_wait_or_a_tick_a_bound():
    protocol = (REPO / "docs/design/jobserver-protocol.md").read_text(encoding="utf-8")
    start = protocol.index("`UX-1517`: an `acquire`")
    described = protocol[start : protocol.index("\n\n", start)]
    assert "unobserved" in described and "proxy_empty_s" in described
    assert not BOUND_CLAIM.search(described), BOUND_CLAIM.search(described)
