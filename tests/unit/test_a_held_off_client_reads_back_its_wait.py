"""`UX-1517`: a client held off the pool for a known time reads that wait back off its own `acquire` row, on
CLOCK_MONOTONIC whatever the wall clock does; a relay's parent acquire records its refill latency, published
apart from the clients' waits; the report publishes each element's wait p50/p95/max and short-acquire share, and
the broker's `final` row each running element's `proxy_empty_s`, an endpoint estimate no page calls a bound.
"""

import json
import math
import os
import pathlib
import platform
import re
import subprocess
import sys
import time

import pytest
import token_fault

from tools import jobserver
from tools.jobserver import report_block
from tools.jobserver._io import _readable_tokens as pool_readable
from tools.jobserver.ledger import read_jobserver_ledger, summarize_jobserver_books, summarize_jobserver_waits
from tools.native_trace import prebuilt

REPO = pathlib.Path(__file__).resolve().parents[2]
TOKEN_C = REPO / "tools/jobserver/client/token.c"
DEADLINE_MS, REFILL_S, CAP = 300, 0.2, 3
POLL_S = 0.05  # one wrapper poll budget: the slack a loaded host adds to a wake-up
#: The syscall a held-off helper sleeps in (`run`: poll; a relay between steps: poll since UX-2672), by arch.
SLEEPS = {"x86_64": {"run": {"7", "271"}, "relay": {"7", "271"}}, "aarch64": {"run": {"73"}, "relay": {"73"}}}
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
#: CLOCK_MONOTONIC 5 s earlier from the third read on: the take's first two reads, then a clock gone back.
BACK = """#define _GNU_SOURCE
#include <time.h>
static int bga_reads;
static int bga_back(clockid_t id, struct timespec *ts)
{
    int r = clock_gettime(id, ts);
    if (id == CLOCK_MONOTONIC && r == 0 && bga_reads++ > 1)
        ts->tv_sec -= 5;
    return r;
}
#define clock_gettime bga_back
"""
PAST_2038 = 630_720_000  # twenty years
#: Every header `token.c` reads, so a model's `#define` after them reaches its code alone.
HEADERS = """#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
"""
#: `long` as 32 bits, the i686 and armv7l prebuilts' model; CLOCK_MONOTONIC starts 1 s short of 2**31 ns, so a
#: wait read through 32 bits anywhere crosses the wrap, and CLOCK_REALTIME runs `PAST_2038` s on, past 2**31 s.
LONG32 = (
    HEADERS
    + """static int64_t bga_mono_base = -1;
static int bga_monotonic_near_a_wrap(clockid_t id, struct timespec *ts)
{
    int r = clock_gettime(id, ts);
    int64_t ns = (int64_t)ts->tv_sec * 1000000000 + ts->tv_nsec;
    if (id == CLOCK_REALTIME && r == 0)
        ts->tv_sec += 630720000;
    if (id != CLOCK_MONOTONIC || r != 0)
        return r;
    if (bga_mono_base < 0)
        bga_mono_base = ns;
    ns += (INT64_C(1) << 31) - 1000000000 - bga_mono_base; /* a signed 32-bit ns count wraps 1 s after the first read */
    ts->tv_sec = (time_t)(ns / 1000000000);
    ts->tv_nsec = (long)(ns % 1000000000);
    return r;
}
#define clock_gettime bga_monotonic_near_a_wrap
#define long int
"""
)
#: UX-1557: every `stat` and `fstat` reads `st_ino` 2**32 past the kernel's, so a 32-bit print drops a word.
HIGH_INO = """static int bga_high_fstat(int fd, struct stat *st)
{
    int r = fstat(fd, st);
    if (r == 0)
        st->st_ino += (ino_t)1 << 32;
    return r;
}
static int bga_high_stat(const char *path, struct stat *st)
{
    int r = stat(path, st);
    if (r == 0)
        st->st_ino += (ino_t)1 << 32;
    return r;
}
#define fstat(fd, st) bga_high_fstat(fd, st)
#define stat(path, st) bga_high_stat(path, st)
"""
#: `printf`'s side of LONG32: `%ld` reads an `int`'s 32 bits, the 64-bit macros are `ll`; without it a cast to a
#: 32-bit `long` still reaches x86_64's `%lu` as a whole register.
PRINTF32 = """#undef PRId64
#define PRId64 "lld"
#undef PRIu64
#define PRIu64 "llu"
static inline const char *bga_format32(const char *f, char *out, size_t n)
{
    size_t o = 0;
    while (*f && o + 3 < n) {
        char c = *f++;
        out[o++] = c;
        if (c != '%')
            continue;
        if (*f == '%') {
            out[o++] = *f++;
            continue;
        }
        while (*f && strchr("-+ #0123456789.*", *f) && o + 3 < n)
            out[o++] = *f++;
        if (f[0] == 'l' && f[1] == 'l') {
            out[o++] = *f++;
            out[o++] = *f++;
        } else if (f[0] == 'l') {
            f++;
        }
    }
    out[o] = 0;
    return out;
}
static inline int bga_snprintf32(char *s, size_t n, const char *f, ...)
{
    char g[512];
    va_list ap;
    va_start(ap, f);
    int r = vsnprintf(s, n, bga_format32(f, g, sizeof g), ap);
    va_end(ap);
    return r;
}
static inline int bga_printf32(const char *f, ...)
{
    char g[512];
    va_list ap;
    va_start(ap, f);
    int r = vprintf(bga_format32(f, g, sizeof g), ap);
    va_end(ap);
    return r;
}
#define snprintf bga_snprintf32
#define printf bga_printf32
"""
HOOK_C = REPO / "tools/native_trace/hook.c"
#: Every header `hook.c` reads, then `long` as 32 bits and `HIGH_INO`: the hook under the LONG32 model.
HOOK_LONG32 = (
    "#define _GNU_SOURCE\n#include <stdio.h>\n"
    + "".join(line + "\n" for line in HOOK_C.read_text(encoding="utf-8").splitlines() if line.startswith("#include <"))
    + "#define long int\n"
    + PRINTF32
    + HIGH_INO
)
#: `int64_t` and `uint64_t` as `long long`, not `long`, as on i686 and armv7l: a 64-bit value printed `%ld`, or
#: an `(unsigned long)` in a `PRIu64` slot (UX-1557), fails -Wformat.
INT64_LL = (
    HEADERS
    + """#undef PRId64
#define PRId64 "lld"
#undef PRIu64
#define PRIu64 "llu"
#undef PRIx64
#define PRIx64 "llx"
#undef INT64_C
#define INT64_C(c) c##LL
#define int64_t long long
#define uint64_t unsigned long long
"""
)
#: The prebuilt's warnings (`prebuilt.token_argv`), a format mismatch an error.
FORMAT_FLAGS = ["-fsyntax-only", "-Wall", "-Wextra", "-Werror=format"]


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


def _built_with(root, prelude):
    """This tree's `token.c` built with `prelude` included before its first line."""
    header, out = root / "prelude.h", root / "bga-token"
    header.write_text(prelude, encoding="utf-8")
    cc, why = prebuilt.compiler()
    assert cc is not None, why
    built = subprocess.run([*prebuilt.token_argv(cc, str(out)), "-include", str(header)], capture_output=True)
    assert built.returncode == 0, built.stderr.decode(errors="replace")
    return str(out)


@pytest.fixture(scope="module")
def stepped_helper(tmp_path_factory):
    """This tree's `token.c` with every CLOCK_REALTIME read stepped an hour past the one before."""
    return _built_with(tmp_path_factory.mktemp("stepped"), STEPPED)


def _sleeping_in(pid):
    try:
        with open(f"/proc/{pid}/syscall", encoding="ascii") as handle:
            return handle.read().split()[0]
    except (OSError, IndexError):
        return None


def _held_off(tmp_path, argv, mode, refill, after=REFILL_S, preempted=0.0):
    """Run `argv` on an empty vault; once it sleeps waiting, write `refill` tokens `REFILL_S` later (none: never).
    Returns its rows and the seconds from first seeing it wait to just before and just after the refill's write (None
    with no refill): the helper stamps its wait between the two."""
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
            while time.monotonic() < seen + after:
                time.sleep(0.002)
            written = time.monotonic() - seen
            os.write(fd, b"+" * refill)
            if preempted:  # UX-1885: the test descheduled past the helper's stamp, before its clock read
                while True:
                    exited = proc.poll() is not None  # read before the ledger: a row it wrote before exiting is there
                    if b'"acquire"' in (ledger.read_bytes() if ledger.exists() else b""):
                        break
                    assert not exited and time.monotonic() < give_up + 10, "the helper never acquired"
                    time.sleep(0.001)
                time.sleep(preempted)
            held = (written, time.monotonic() - seen)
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
    rows, (written, held) = _held_off(tmp_path, _run(helper), "run", CAP)
    row = _acquire(rows)
    assert (row["want"], row["got"], row["tokens"]) == (CAP, CAP, CAP), row
    assert REFILL_S <= written <= row["wait_s"] <= held + POLL_S, (written, held, row)
    waits = summarize_jobserver_waits(rows)["by_element"]["e.bst"]["waits"]
    assert (waits["max_s"], waits["short"]) == (round(row["wait_s"], 6), 0), waits


def test_a_reader_preempted_after_the_refill_still_reads_a_floor_under_the_wait(tmp_path, helper):
    """UX-1885: the helper stamps its wait as the write lands; a test descheduled before its next clock read sees a
    later time, which only the clock read before the write bounds from below (bst-tests 26.04, 0.4 ms late)."""
    rows, (written, held) = _held_off(tmp_path, _run(helper), "run", CAP, preempted=POLL_S / 2)
    row = next(r for r in rows if r["event"] == "acquire")
    assert held - written >= POLL_S / 2, "the preemption never landed: this guard reads nothing"
    assert REFILL_S <= written <= row["wait_s"] <= held + POLL_S, (written, held, row)


def test_a_client_never_refilled_waits_its_deadline_and_gets_nothing(tmp_path, helper):
    rows, _ = _held_off(tmp_path, _run(helper), "run", 0)
    row = _acquire(rows)
    assert (row["want"], row["got"]) == (CAP, 0), row
    assert DEADLINE_MS / 1000 <= row["wait_s"] <= DEADLINE_MS / 1000 + POLL_S, row
    assert summarize_jobserver_waits(rows)["by_element"]["e.bst"]["waits"]["short_share"] == 1.0


def test_a_wall_clock_step_is_not_a_wait(tmp_path, stepped_helper):
    rows, (written, held) = _held_off(tmp_path, _run(stepped_helper), "run", CAP)
    release = next(row for row in rows if row.get("event") == "release")
    row = _acquire(rows)
    assert release["t"] - row["t"] > 3000, "the wall clock stepped inside the helper"
    assert REFILL_S <= written <= row["wait_s"] <= held + POLL_S, (written, held, row)


def test_a_wait_past_2_15_s_reads_back_where_long_is_32_bits(tmp_path_factory):
    """Breaker, UX-1517: 2.15 s of nanoseconds wraps a 32-bit `long`; the row must still parse and read the wait."""
    root = tmp_path_factory.mktemp("long32")
    helper = _built_with(root, LONG32)
    argv = [helper, "run", "--tool", "cc", "--cap", "1", "--budget-ms", "5000", "--", "true"]
    rows, (written, held) = _held_off(root, argv, "run", 1, after=2.3)
    row = _acquire(rows)
    assert (row["want"], row["got"]) == (1, 1), row
    assert written <= row["wait_s"] <= held + POLL_S, (written, held, row)
    assert abs(row["t"] - time.time() - PAST_2038) < 60, ("a wall time past 2038 truncated", row)


def test_a_gate_49_7_days_old_reads_stale_where_long_is_32_bits(tmp_path_factory):
    """Breaker, UX-1517: 2**32 ms and 300 ms old wrapped a 32-bit age to 300 ms, under the 750 ms freshness."""
    root = tmp_path_factory.mktemp("gate32")
    helper = _built_with(root, LONG32)
    gate = root / "gate"
    gate.write_text("green\n", encoding="utf-8")
    aged = time.time() + PAST_2038 - (2**32 + 300) / 1000
    os.utime(gate, (aged, aged))
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": "-j4", "BST_TRACE_JOBSERVER_GATE": str(gate)}
    out = subprocess.run([helper, "check"], env=env, capture_output=True, text=True, check=False).stdout
    (line,) = [line.split("\t") for line in out.splitlines() if line.startswith("gate\t")]
    assert line[1] == "stale" and abs(int(line[3]) - (2**32 + 300)) < 60_000, out


def test_a_64_bit_inode_prints_whole_in_the_relay_and_the_hook_where_long_is_32_bits(tmp_path):
    """UX-1557: `check`'s fifo, a relay's `subpool` and the hook's `jsauth` print `dev:ino` whole, and agree."""
    (tmp_path / "token").mkdir()
    helper = _built_with(tmp_path / "token", LONG32 + PRINTF32 + HIGH_INO)
    prelude, hook = tmp_path / "hook.h", tmp_path / "hook.so"
    prelude.write_text(HOOK_LONG32, encoding="utf-8")
    cc, why = prebuilt.compiler()
    assert cc is not None, why
    argv = [*cc, "-shared", "-fPIC", "-O2", "-include", str(prelude), "-o", str(hook), str(HOOK_C), "-ldl"]
    built = subprocess.run(argv, capture_output=True)
    assert built.returncode == 0, built.stderr.decode(errors="replace")
    vault, ledger, log = tmp_path / "vault", tmp_path / "ledger.jsonl", tmp_path / "trace.log"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * CAP)
    whole = f"{os.stat(vault).st_dev}:{os.stat(vault).st_ino + 2**32}"
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}", "BST_TRACE_ELEMENT": "e.bst"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_LOG=str(log), LD_PRELOAD=str(hook))
    try:
        checked = subprocess.run([helper, "check"], env=env, capture_output=True, text=True, check=False).stdout
        assert subprocess.run(["/bin/true"], env=env, check=False).returncode == 0
        assert subprocess.run([helper, "relay", "2", "--mode", "ceiling", "--", "/bin/true"], env=env).returncode == 0
    finally:
        os.close(fd)
    assert f"fifo\t{whole}\n" in checked, checked
    auths = re.findall(r" jsauth=(\S+)@(\d+:\d+) ", log.read_text())
    assert (f"fifo:{vault}", whole) in auths, auths
    (subpool,) = {row["subpool"] for row in read_jobserver_ledger(str(ledger)) if "subpool" in row}
    relayed = [ident for word, ident in auths if not word.startswith("fifo:")]
    assert relayed == [subpool] and int(subpool.split(":")[1]) >= 2**32, (relayed, subpool)


def test_a_clock_gone_back_writes_no_wait_rather_than_zero(tmp_path):
    """Breaker, UX-1517: a negative difference is no measurement; the row lands, its wait unmeasured, never 0 s."""
    helper = _built_with(tmp_path, BACK)
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * CAP)
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_ELEMENT="e.bst")
    try:
        assert subprocess.run(_run(helper), env=env, check=False).returncode == 0
        assert pool_readable(fd) == CAP, "every token read went home"
    finally:
        os.close(fd)
    rows = read_jobserver_ledger(str(ledger))
    row = _acquire(rows)
    assert row["tokens"] == CAP and not {"want", "got", "wait_s"} & row.keys(), row
    waits = summarize_jobserver_waits(rows)
    assert (waits["unmeasured"], waits["by_element"]) == (1, {}), waits


@pytest.mark.parametrize("source", [TOKEN_C, HOOK_C], ids=["token", "hook"])
def test_every_64_bit_value_is_printed_as_one_where_int64_is_long_long(tmp_path, source):
    """Breaker, UX-1517: x86_64's `int64_t` is `long`, so `%ld` passes here and misprints on i686 and armv7l."""
    header = tmp_path / "int64ll.h"
    includes = [line for line in source.read_text(encoding="utf-8").splitlines() if line.startswith("#include <")]
    header.write_text("#define _GNU_SOURCE\n" + "\n".join(includes) + "\n" + INT64_LL, encoding="utf-8")
    cc, why = prebuilt.compiler()
    assert cc is not None, why
    checked = subprocess.run([*cc, *FORMAT_FLAGS, "-include", str(header), str(source)], capture_output=True)
    assert checked.returncode == 0, checked.stderr.decode(errors="replace")


def test_a_relays_lookahead_is_refill_latency_not_a_client_wait(tmp_path, helper):
    """The child never asks for a token: the relay's wait is its own pipe's refill, published apart."""
    argv = [helper, "relay", "2", "--mode", "ceiling", "--", "sleep", "1"]
    rows, (written, held) = _held_off(tmp_path, argv, "relay", 1)
    row = _acquire(rows)
    assert (row["tool"], row["want"], row["got"]) == ("make-relay", 1, 1), row
    assert REFILL_S <= written <= row["wait_s"] <= held + POLL_S, (written, held, row)
    published = summarize_jobserver_waits(rows)["by_element"]["e.bst"]
    assert published["waits"] is None and published["refill"]["acquires"] == 1, published


#: A make stand-in: drains the relay's lookahead, hands it back (demand met), drains it again, then waits on `.go`.
_CHILD = """
import os, re, sys, time
marks = sys.argv[1]
rd, wr = map(int, re.search(r"--jobserver-(?:auth|fds)=(\\d+),(\\d+)", os.environ["MAKEFLAGS"]).groups())
os.set_blocking(rd, False)
def take():
    while True:
        try:
            return os.read(rd, 1)
        except BlockingIOError:
            time.sleep(0.002)
token = take()
time.sleep(0.3)
os.write(wr, token)
time.sleep(0.05)
token = take()
open(marks + ".dry", "w").close()
while not os.path.exists(marks + ".go"):
    time.sleep(0.002)
os.write(wr, token)
"""


def test_a_relays_refill_starts_when_its_pipe_last_ran_dry(tmp_path, helper):
    """A token handed back into the pipe meets the demand: the next refill is timed from the second dry pipe, and so
    is the relay's own retake of that token, had it offered it to the vault meanwhile (UX-2672)."""
    vault, ledger, child, marks = tmp_path / "vault", tmp_path / "ledger.jsonl", tmp_path / "child.py", tmp_path / "m"
    child.write_text(_CHILD, encoding="utf-8")
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+")  # the lookahead, read at once
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_ELEMENT="e.bst")
    try:
        proc = subprocess.Popen(
            [helper, "relay", "3", "--mode", "ceiling", "--", sys.executable, child, marks], env=env
        )
        give_up = time.monotonic() + 10
        while not os.path.exists(f"{marks}.dry"):
            assert proc.poll() is None and time.monotonic() < give_up, "the child never drained the pipe twice"
            time.sleep(0.001)
        seen, before = time.monotonic(), ledger.read_bytes().count(b'"acquire"')
        while time.monotonic() < seen + REFILL_S:
            time.sleep(0.002)
        os.write(fd, b"+")
        held = time.monotonic() - seen
        while ledger.read_bytes().count(b'"acquire"') <= before:
            assert proc.poll() is None and time.monotonic() < give_up, "the relay never refilled its pipe"
            time.sleep(0.002)
        pathlib.Path(f"{marks}.go").touch()
        assert proc.wait(timeout=10) == 0
    finally:
        os.close(fd)
    rows = [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "acquire"]
    assert all(row["wait_s"] < REFILL_S for row in rows[:before]), rows
    refill = rows[before]
    assert REFILL_S - POLL_S <= refill["wait_s"] <= held + POLL_S, (held, refill)


def test_a_relays_refused_row_keeps_its_wait_running(tmp_path, helper):
    """Breaker, UX-1517: a refused `acquire` sends the token home with the demand unmet; the landed row's wait
    runs from the first step that wanted it. The ledger path is a directory (every row refused) until removed."""
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    ledger.mkdir()
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+")
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), BST_TRACE_ELEMENT="e.bst")
    calls = SLEEPS.get(platform.machine(), {}).get("relay")
    assert calls, f"no syscall table for {platform.machine()}"
    try:
        proc = subprocess.Popen([helper, "relay", "2", "--mode", "ceiling", "--", "sleep", "1"], env=env)
        give_up = time.monotonic() + 10
        while _sleeping_in(proc.pid) not in calls:
            assert proc.poll() is None and time.monotonic() < give_up, "the relay never reached its loop"
            time.sleep(0.001)
        seen = time.monotonic()
        while time.monotonic() < seen + REFILL_S:
            time.sleep(0.002)
        removed = time.monotonic()
        ledger.rmdir()  # the next row creates the file and lands
        held = time.monotonic() - seen
        assert proc.wait(timeout=10) == 0
    finally:
        os.close(fd)
    row = _acquire(read_jobserver_ledger(str(ledger)))
    # The relay stamps the row before its open succeeds; a preempted test reads `held` later: floor on the rmdir.
    assert removed - seen - POLL_S <= row["wait_s"] <= held + POLL_S, (removed - seen, held, row)


def _acq(wait, got=2, want=2, element="e.bst", **extra):
    row = {"event": "acquire", "tool": "cc", "pid": 7, "tokens": got, "t": 1.0, "inv": "i", "element": element}
    return {**row, "want": want, "got": got, "wait_s": wait, **extra}


#: Each refused by `_wait_row`: a wait no finite non-negative number, a count no int, or counts that disagree.
MALFORMED = {
    "str wait": _acq("0.5"),
    "negative wait": _acq(-1.0),
    "bool wait": _acq(True),
    "inf wait": _acq(math.inf),
    "nan wait": _acq(math.nan),
    "bool want": _acq(0.5, want=True),
    "bool got": _acq(0.5, got=True, want=2, tokens=1),
    "got past want": _acq(0.5, got=3, want=2),
    "want 0": _acq(0.0, got=0, want=0),
    "got not tokens": _acq(0.5, got=2, want=2, tokens=1),
}


def test_the_report_publishes_each_elements_wait_percentiles_and_short_share(tmp_path):
    rows = [_acq(n / 100, got=1 if n % 4 == 0 else 2) for n in range(20, 0, -1)]
    rows += [{k: v for k, v in _acq(0.5).items() if k not in ("want", "got", "wait_s")}]  # a shell's row
    rows += [*MALFORMED.values(), _acq(0.5, element="")]
    rows += [_acq(0.3, got=1, want=1, tokens=1, subpool="15:9", width=2)]  # a relay's refill, apart
    waits = summarize_jobserver_waits(rows)
    clients = {"acquires": 20, "p50_s": 0.105, "p95_s": 0.19, "max_s": 0.2, "short": 5, "short_share": 0.25}
    relay = {"acquires": 1, "p50_s": 0.3, "p95_s": 0.3, "max_s": 0.3, "short": 0, "short_share": 0.0}
    assert waits["by_element"] == {"e.bst": {"waits": clients, "refill": relay}}
    assert (waits["unmeasured"], waits["malformed"], waits["unmapped"]) == (1, len(MALFORMED), 1)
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


@pytest.mark.parametrize("name", sorted(MALFORMED))
def test_a_malformed_wait_is_refused_alone(name):
    waits = summarize_jobserver_waits([MALFORMED[name], _acq(0.1)])
    assert (waits["malformed"], waits["by_element"]["e.bst"]["waits"]["acquires"]) == (1, 1), waits


def test_the_pid_map_names_only_a_row_with_no_invocation():
    """A sandboxed row (`inv` set) is unique only in its namespace: its pid never joins the host's map."""
    rows = [_acq(0.1, element="", pid=8), _acq(0.2, element="", pid=8, inv="")]
    waits = summarize_jobserver_waits(rows, {8: "host.bst"})
    assert waits["unmapped"] == 1 and waits["by_element"]["host.bst"]["waits"]["max_s"] == 0.2, waits


def test_the_broker_counts_a_proxy_empty_at_both_ends_of_a_tick(tmp_path):
    _path, vault, seeded = jobserver.open_jobserver(2, str(tmp_path))
    os.read(vault, seeded)
    proxies = jobserver.create_jobserver_proxies(str(tmp_path / "proxies"), {"a.bst": "make"})
    ledger = tmp_path / "ledger.jsonl"
    broker = jobserver.Broker(vault, proxies, {"a.bst": 0}, ledger_path=str(ledger))
    clock = iter([0.0, 1.0, 2.0, 3.0, 4.0])
    broker.clock = lambda: next(clock)
    broker.note_running("a.bst", 4)
    for _ in range(2):  # 0 to 1 s: the proxy reads empty after both ticks
        broker.tick()
    os.write(vault, b"+")
    broker.tick()  # 2 s: the token lands in the proxy, so 1 to 2 s is not empty at both ends
    assert pool_readable(proxies["a.bst"]) == 1
    os.read(proxies["a.bst"], 1)  # a client takes it
    broker.tick()  # 3 s: empty again, but 2 s read one
    broker.tick()  # 4 s: 3 to 4 s empty at both ends
    os.write(proxies["a.bst"], b"+")  # the client's token home before stop drains the proxy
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
