"""UX-1512 review 2: every writer frames a row `\\n{...}\\n` in one write and reads nothing first; a row is
written iff the write got through its `}`. So a refused row never parses, a written one always does, and no
row glues onto another. End to end with the real static `bga-token`: a torn row before a holder's release
(the first review's glue), an acquire and a release cut at their last byte and the one before it (the
second review's mint and loss), and a torn row landing while a holder sits at its release write (the
second review's race), and a shim request cut the same ways. Beside them, two properties over random cuts and polls: the Python writer, with a
foreign torn row landing between its open and its write, and every reader against the written rows.
"""

import json
import os
import platform
import random
import resource
import shutil
import subprocess
import sys
import time

import pytest
import token_fault

from tests import jobserver_harness
from tools.jobserver import _io, memory
from tools.jobserver import audit as audit_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver._jsonl import iter_jsonl_rows
from tools.jobserver.ledger import read_jobserver_ledger
from tools.native_trace import bwrap_shim

WIDTH = 5  # the vault holds WIDTH - 1
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
X86_ONLY = "the ptrace fault walk reads x86_64 registers"


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


def _controller(tmp_path):
    fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": False}
    return fifo, vault, ledger, controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)


def _env(fifo, ledger) -> dict:
    env = {**os.environ, "MAKEFLAGS": f"-j{WIDTH} --jobserver-auth=fifo:{fifo}", "BST_TRACE_ELEMENT": "e.bst"}
    return env | {"BST_TRACE_JOBSERVER_LEDGER": str(ledger), "BST_TRACE_JOBSERVER_AUDITED": "1"}


def _books(ledger, vault) -> tuple:
    """The vault read now and the last `final` row's verdict; the controller is never started, so its only
    rows are stop's (audit, then final) - nothing of Python's lands between the helpers' rows."""
    final = [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "final"][-1]
    return _io._readable_tokens(vault), final["vault"], final["surplus"], final["balanced"]


def _wait_for(ledger, needle: bytes, proc) -> None:
    deadline = time.monotonic() + 10
    while needle not in (ledger.read_bytes() if ledger.exists() else b""):
        assert time.monotonic() < deadline and proc.poll() is None, f"never wrote {needle!r}"
        time.sleep(0.005)


def _wait_len(tokens: int) -> int:
    """UX-1517: an acquire's `want`/`got`/`wait_s` (a wait under 10 s), which its release does not carry."""
    return len(f',"want":{tokens},"got":{tokens},"wait_s":0.000000000')


def _frame_len(tool: str, pid: int, tokens: int, fifo: str, element: str = "e.bst") -> int:
    """`token.c`'s frame for this row: `t` is ten digits, a dot and nine, whatever the second."""
    ns = os.readlink("/proc/self/ns/pid")
    body = {"event": "acquire", "tool": tool, "pid": pid, "tokens": tokens, "t": 0, "inv": "", "pidns": ns}
    body["fifo"] = "{0.st_dev}:{0.st_ino}".format(os.stat(fifo))  # UX-1721: the FIFO its vault read
    row = json.dumps({**body, "element": element}, separators=(",", ":"), ensure_ascii=False)
    return len(row.encode()) + 2 - 1 + len("1796000000.000000000") + _wait_len(tokens)


def test_a_holders_release_after_a_torn_row_still_closes_it(tmp_path, helper):
    fifo, vault, ledger, controller = _controller(tmp_path)
    env = _env(fifo, ledger)
    holder = subprocess.Popen([helper, "run", "--tool", "B", "--cap", "2", "--", "sleep", "0.3"], env=env)
    _wait_for(ledger, b'"acquire"', holder)
    limit = ledger.stat().st_size + 40

    def torn():
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    torn_run = subprocess.run([helper, "run", "--tool", "A", "--cap", "1", "--", "true"], env=env, preexec_fn=torn)
    assert torn_run.returncode == 0 and ledger.stat().st_size == limit, "the second helper's row was not torn"
    assert holder.wait(10) == 0
    controller.stop()
    releases = [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "release"]
    assert [row["tool"] for row in releases] == ["B"], ledger.read_text()
    assert _books(ledger, vault) == (WIDTH - 1, WIDTH - 1, 0, True), ledger.read_text()


@pytest.mark.parametrize("short", [1, 2], ids=["cut-at-its-newline", "cut-at-its-brace"])
def test_an_acquire_cut_at_its_end_is_refunded_exactly_once(tmp_path, helper, short):
    """Short 1: written, its release refused at the limit, so the audit refunds; short 2: refused, so the helper
    returns its bytes and the audit has no holder. Either way the vault ends at the pool, never above it."""
    fifo, vault, ledger, controller = _controller(tmp_path)
    ledger.write_bytes(b"")

    def limited():
        limit = _frame_len("A", os.getpid(), 2, fifo) - short
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    argv = [helper, "run", "--tool", "A", "--cap", "2", "--", "true"]
    run = subprocess.run(argv, env=_env(fifo, ledger), preexec_fn=limited, capture_output=True, text=True)
    assert run.returncode == (1 if short == 1 else 0), run.stderr
    assert ledger.read_bytes().endswith(b'"}' if short == 1 else b'"'), ledger.read_bytes()
    controller.stop()
    assert _books(ledger, vault) == (WIDTH - 1, WIDTH - 1, 0, True), ledger.read_text()


@pytest.mark.parametrize("short", [1, 2], ids=["cut-at-its-newline", "cut-at-its-brace"])
def test_a_release_cut_at_its_end_loses_no_token(tmp_path, helper, short):
    """Short 1: written, so the helper returns its bytes and the audit refunds nothing; short 2: refused, so the
    helper keeps them and the audit refunds. Either way the vault ends at the pool, never below it."""
    fifo, vault, ledger, controller = _controller(tmp_path)
    argv = [helper, "run", "--tool", "A", "--cap", "2", "--", "sleep", "0.5"]
    proc = subprocess.Popen(argv, env=_env(fifo, ledger), stderr=subprocess.PIPE, text=True)
    _wait_for(ledger, b'"acquire"', proc)
    size = ledger.stat().st_size
    limit = (
        size + size - _wait_len(2) - short
    )  # the release frames as the acquire less its wait ("release" is 7 bytes too)
    resource.prlimit(proc.pid, resource.RLIMIT_FSIZE, (limit, limit))
    assert proc.wait(10) == (0 if short == 1 else 1), proc.stderr.read() if proc.stderr else ""
    controller.stop()
    assert _books(ledger, vault) == (WIDTH - 1, WIDTH - 1, 0, True), ledger.read_text()


@pytest.mark.skipif(platform.machine() != "x86_64", reason=X86_ONLY)
def test_a_torn_row_landing_while_a_holder_writes_its_release_glues_nothing(tmp_path, helper):
    """The holder sits at its release `write` (ptrace) while a second helper tears its acquire; a writer that
    read the ledger's last byte before that `write` would glue its release onto the torn row."""
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+++")
    env = {"PATH": os.environ["PATH"], "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}"}
    env |= {"BST_TRACE_JOBSERVER_LEDGER": str(ledger), "BST_TRACE_ELEMENT": "e.bst"}
    names = {os.path.realpath(vault): "vault", os.path.realpath(ledger): "ledger"}
    argv = [helper, "run", "--tool", "A", "--cap", "2", "--budget-ms", "200", "--", "true"]
    clean = token_fault.trace(argv, env, names, None)
    ledger.write_bytes(b"")
    site = clean.sites.index("write ledger release")

    def tear(_run):
        limit = ledger.stat().st_size + 30

        def torn():
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

        subprocess.run([helper, "run", "--tool", "B", "--cap", "1", "--", "true"], env=env, preexec_fn=torn)
        assert ledger.stat().st_size == limit, "the second helper's row was not torn"

    try:
        run = token_fault.trace(argv, env, names, (site, "pause"), 0.25, ready=tear, cwd=tmp_path)
    finally:
        os.close(fd)
    assert run.applied and run.sites[site] == "write ledger release", run.sites
    events = [(row["event"], row["tool"]) for row in read_jobserver_ledger(str(ledger))]
    assert events == [("acquire", "A"), ("release", "A")], ledger.read_bytes()


def _acquire(pid: int) -> dict:
    return {"event": "acquire", "tool": "t", "pid": pid, "tokens": 1, "t": float(pid)}


@pytest.mark.parametrize("seed", range(40))
def test_the_python_writer_lands_each_row_it_says_it_wrote(tmp_path, monkeypatch, seed):
    """A foreign row, cut anywhere, lands between `_append_row`'s open and its write; every row it reports
    written parses once, in order, and no foreign refused row does."""
    rng, ledger, written = random.Random(seed), tmp_path / "ledger.jsonl", []
    real_open, foreign = open, []

    class Late:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return self.handle.__exit__(*exc)

        def __getattr__(self, name):
            return getattr(self.handle, name)

        def write(self, data):
            if foreign:
                with real_open(ledger, "ab") as other:
                    other.write(foreign.pop())
            return self.handle.write(data)

    def late_open(path, mode="r", *args, **kwargs):
        handle = real_open(path, mode, *args, **kwargs)
        return Late(handle) if str(path) == str(ledger) and "a" in mode else handle

    jobserver_harness.patch_actors(monkeypatch, "open", late_open)
    for pid in range(1, rng.randint(2, 12)):
        if rng.random() < 0.5:
            frame = _io._ledger_frame(_acquire(1000 + pid))
            cut = rng.choice([len(frame) - 1, len(frame) - 2, rng.randrange(1, len(frame) - 1)])
            foreign.append(frame[:cut])
            written += [_acquire(1000 + pid)] if _io._landed(cut, len(frame)) else []
        if _io._append_row(str(ledger), _acquire(pid)):
            written.append(_acquire(pid))
    assert list(iter_jsonl_rows(str(ledger))) == written, ledger.read_bytes()


@pytest.mark.parametrize("seed", range(60))
def test_every_reader_reads_the_written_rows_once_wherever_it_polls(tmp_path, seed):
    """Frames cut at random lengths (the last byte, the brace, anywhere), each appended in two parts with a poll
    between and after; the tail, the shim-file scan and the stream each read exactly the written rows."""
    rng, ledger = random.Random(seed), tmp_path / "ledger.jsonl"
    ledger.write_bytes(b"")
    tail, offset, scanned, written, frames = audit_mod._HolderTail(str(ledger)), _io._START, [], [], []
    for pid in range(1, rng.randint(2, 14)):
        frame = _io._ledger_frame(_acquire(pid))
        n = len(frame)
        cut = rng.choice([n, n, n - 1, n - 2, rng.randrange(0, n)])
        frames.append((frame[:cut], _io._landed(cut, n)))
        written += [_acquire(pid)] if _io._landed(cut, n) else []
        split = rng.randrange(0, cut + 1)
        for part in (frame[:split], frame[split:cut]):
            with open(ledger, "ab") as handle:
                handle.write(part)
            assert tail.refresh() is not None
            rows, offset = _io._complete_rows(str(ledger), offset)
            scanned += rows
    torn_then_ended = sum(
        1
        for i, (part, landed) in enumerate(frames)
        if not landed and part.strip() and any(f[:1] for f, _ in frames[i + 1 :])
    )
    assert list(iter_jsonl_rows(str(ledger))) == written, ledger.read_bytes()
    assert [row for row in scanned if row is not None] == written, ledger.read_bytes()
    assert scanned.count(None) == torn_then_ended, (scanned, ledger.read_bytes())
    assert set(tail.outstanding) == {(row["pid"], "", "") for row in written}, ledger.read_bytes()


def test_a_python_row_after_a_torn_line_parses(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_bytes(b'{"event":"acquire","tool":"A","pid":10')
    row = {"event": "release", "tool": "B", "pid": 7, "tokens": 2, "t": 1.0}
    assert _io._append_row(str(ledger), row)
    assert read_jobserver_ledger(str(ledger)) == [row], ledger.read_bytes()
    assert json.loads(ledger.read_bytes().splitlines()[-1]) == row


def test_a_final_row_that_reads_the_vault_above_the_pool_states_the_surplus(tmp_path):
    _fifo, vault, ledger, controller = _controller(tmp_path)
    os.write(vault, b"++")  # minted, and no tick ran to see it
    controller.stop()
    final = [row for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "final"][-1]
    assert (final["vault"], final["pool"], final["surplus"], final["balanced"]) == (WIDTH + 1, WIDTH - 1, 2, False)


TORN_SHIM_ROW = """import resource, sys
from tools.native_trace import bwrap_shim
resource.setrlimit(resource.RLIMIT_FSIZE, (int(sys.argv[2]), int(sys.argv[2])))
print(bwrap_shim._append_request(sys.argv[1], {"event": "withdraw", "element": "x.bst", "pid": 11, "t": 1.0}))
"""


@pytest.mark.parametrize("short", [1, 2, 30])
def test_a_shim_request_cut_short_is_read_iff_the_shim_says_it_was_written(tmp_path, short):
    """The admission shim's `requests.jsonl` (the second review's torn `withdraw`): framed as the ledger is."""
    requests = tmp_path / "requests.jsonl"
    first = {"element": "x.bst", "pid": 11, "t": 0.5}
    assert bwrap_shim._append_request(str(requests), first)
    size = requests.stat().st_size
    limit = size + size + len('"event": "withdraw", ') - short  # the withdraw's frame, `sort_keys` and all
    argv = [sys.executable, "-c", TORN_SHIM_ROW, str(requests), str(limit)]
    landed = subprocess.run(argv, capture_output=True, text=True, check=True, cwd=REPO).stdout.strip() == "True"
    later = {"element": "y.bst", "pid": 22, "t": 2.0}
    assert bwrap_shim._append_request(str(requests), later)
    rows, _offset = _io._complete_rows(str(requests), _io._START)
    withdraw = [{"element": "x.bst", "event": "withdraw", "pid": 11, "t": 1.0}] if landed else []
    assert landed is (short == 1) and [row for row in rows if row] == [first, *withdraw, later], requests.read_bytes()


def test_a_helper_row_torn_inside_a_utf8_character_stops_no_reader(tmp_path, helper):
    """The third review's `e2e_utf8`: `token.c` writes an element's bytes as they are, so a row cut inside `é`
    is one malformed line; stop reads past it, refunds nothing twice and writes its final row."""
    fifo, vault, ledger, controller = _controller(tmp_path)
    ledger.write_bytes(b"")
    element = "caf\u00e9.bst"

    def limited():
        limit = _frame_len("A", os.getpid(), 2, fifo, element) - len('\u00e9.bst"}\n'.encode()) + 1
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    argv = [helper, "run", "--tool", "A", "--cap", "2", "--", "true"]
    env = _env(fifo, ledger) | {"BST_TRACE_ELEMENT": element}
    run = subprocess.run(argv, env=env, preexec_fn=limited, capture_output=True, text=True)
    assert run.returncode == 0 and ledger.read_bytes().endswith(b"caf\xc3"), (run.stderr, ledger.read_bytes())
    controller.stop()
    assert _books(ledger, vault) == (WIDTH - 1, WIDTH - 1, 0, True), ledger.read_bytes()


def test_a_line_torn_inside_a_utf8_character_is_one_malformed_row(tmp_path):
    """The third review's `utf8tear`: every reader skips the line, none raises, and the scan counts it."""
    ledger = tmp_path / "ledger.jsonl"
    rows = [_acquire(1), {**_acquire(2), "element": "caf\u00e9.bst"}, {**_acquire(1), "event": "release"}]
    frames = [b"\n" + json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in rows]
    torn = frames[1][: frames[1].index(b"\xc3") + 1]
    final = {"event": "final", "tokens": 9}
    ledger.write_bytes(frames[0] + torn + frames[2] + _io._ledger_frame(final))
    kept = [rows[0], rows[2], final]
    assert list(iter_jsonl_rows(str(ledger))) == kept
    assert read_jobserver_ledger(str(ledger)) == kept
    assert audit_mod._refills_by_cause(str(ledger))[1] == final
    assert _io._complete_rows(str(ledger), _io._START)[0] == [rows[0], None, rows[2], final]
    assert audit_mod._HolderTail(str(ledger)).refresh() == {}


ODD = ['a"b\\c', "t\tab", "n\nl", "caf\u00e9.bst", "", '\\"\\']


@pytest.mark.parametrize("shell", ["dash", "bash"])
def test_a_shell_row_escapes_what_json_must(tmp_path, shell):
    """`bga_ledger` writes `inv` and `element` from the environment: a quote or a backslash is escaped, a
    control character written as `?`, so every row parses and keeps its fields."""
    if not shutil.which(shell):
        pytest.skip("this shell is not installed on the host")
    ledger, common = tmp_path / "ledger.jsonl", os.path.join(REPO, "tools/jobserver/client/wrappers/_common.sh")
    for name in ODD:
        env = {**os.environ, "BST_TRACE_JOBSERVER_LEDGER": str(ledger), "BST_TRACE_ELEMENT": name}
        script = f". {common}; bga_tool='m\"k'; bga_ledger unavailable"
        subprocess.run([shell, "-c", script], env=env | {"BST_TRACE_INVOCATION": name}, check=True)
    rows = list(iter_jsonl_rows(str(ledger)))
    expected = [name.replace("\t", "?").replace("\n", "?") for name in ODD]
    assert [(row["element"], row["inv"], row["tool"]) for row in rows] == [(e, e, 'm"k') for e in expected]


@pytest.mark.skipif(not shutil.which("strace"), reason="strace holds the shell between its row's writes")
@pytest.mark.parametrize("shell", ["dash", "bash"])
def test_a_helper_row_landing_inside_a_shell_row_glues_nothing(tmp_path, helper, shell):
    """The third review's `glue.py`: bash writes a row's leading newline alone, so a helper's acquire cut at its
    newline lands between that and the body; both rows are read, and the holder is refunded once."""
    if not shutil.which(shell):
        pytest.skip("this shell is not installed on the host")
    fifo, vault, ledger, controller = _controller(tmp_path)
    ledger.write_bytes(b"")
    env, common = _env(fifo, ledger), os.path.join(REPO, "tools/jobserver/client/wrappers/_common.sh")
    hold = ["strace", "-o", os.devnull, "-e", "trace=write", "-e", "inject=write:delay_exit=2000000:when=1"]
    shell_row = subprocess.Popen([*hold, shell, "-c", f". {common}; bga_tool=make; bga_ledger unavailable"], env=env)
    _wait_for(ledger, b"\n", shell_row)
    size = ledger.stat().st_size

    def limited():
        limit = size + _frame_len("A", os.getpid(), 2, fifo) - 1
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    run = subprocess.run([helper, "run", "--tool", "A", "--cap", "2", "--", "true"], env=env, preexec_fn=limited)
    assert shell_row.wait(10) == 0 and run.returncode == 1, ledger.read_bytes()
    events = [(row["event"], row["tool"]) for row in read_jobserver_ledger(str(ledger)) if "tool" in row]
    assert sorted(events) == [("acquire", "A"), ("unavailable", "make")], ledger.read_bytes()
    controller.stop()
    assert _books(ledger, vault) == (WIDTH - 1, WIDTH - 1, 0, True), ledger.read_bytes()


def test_rows_a_split_write_put_on_one_line_are_each_read(tmp_path):
    """Read at once and across two polls: a row cut at its newline, then another writer's body with no newline
    before it; every reader reads both, and the tail holds the first."""
    ledger = tmp_path / "ledger.jsonl"
    first, second = _io._ledger_frame(_acquire(1)), _io._ledger_frame({**_acquire(2), "event": "unavailable"})
    ledger.write_bytes(b"\n" + first[:-1])
    tail, (scanned, offset) = audit_mod._HolderTail(str(ledger)), _io._complete_rows(str(ledger), _io._START)
    assert tail.refresh() == {(1, "", ""): ("t", 1, "")} and scanned == [_acquire(1)]
    with open(ledger, "ab") as handle:
        handle.write(second[1:])
    later, _offset = _io._complete_rows(str(ledger), offset)
    rows = [_acquire(1), {**_acquire(2), "event": "unavailable"}]
    assert list(iter_jsonl_rows(str(ledger))) == rows and scanned + later == rows, ledger.read_bytes()
    assert _io._complete_rows(str(ledger), _io._START)[0] == rows
    assert tail.refresh() == audit_mod._HolderTail(str(ledger)).refresh() == {(1, "", ""): ("t", 1, "")}


RAW = os.fsdecode(b"caf\xff.bst")  # not UTF-8: the build sets `BST_TRACE_ELEMENT`, and its bytes reach the row


@pytest.mark.parametrize("release", ["written", "refused"])
def test_a_raw_byte_in_an_element_hides_no_row(tmp_path, helper, release):
    """The fourth review's `badutf8.py`: `token.c` writes `caf\\xff.bst` as it is. Every reader reads its rows, the
    tail joins acquire and release on one key, and a refused release (ENOSPC's shape) is refunded once."""
    fifo, vault, ledger, controller = _controller(tmp_path)
    argv = [helper, "run", "--tool", "A", "--cap", "2", "--", "sleep", "0.5"]
    proc = subprocess.Popen(argv, env=_env(fifo, ledger) | {"BST_TRACE_ELEMENT": RAW}, stderr=subprocess.PIPE)
    _wait_for(ledger, b'"acquire"', proc)
    if release == "refused":
        size = ledger.stat().st_size
        resource.prlimit(proc.pid, resource.RLIMIT_FSIZE, (size, size))
    assert proc.wait(10) == (0 if release == "written" else 1), proc.stderr.read() if proc.stderr else ""
    events = [row["event"] for row in read_jobserver_ledger(str(ledger)) if row.get("tool") == "A"]
    assert events == (["acquire", "release"] if release == "written" else ["acquire"]), ledger.read_bytes()
    assert {held[2] for held in audit_mod._HolderTail(str(ledger)).refresh().values()} == (
        set() if release == "written" else {RAW}
    )
    controller.stop()
    leaked = [row["tokens"] for row in read_jobserver_ledger(str(ledger)) if row.get("event") == "leaked"]
    assert leaked == ([] if release == "written" else [2]), ledger.read_bytes()
    assert _books(ledger, vault) == (WIDTH - 1, WIDTH - 1, 0, True), ledger.read_bytes()


@pytest.mark.parametrize("shell", ["dash", "bash"])
def test_a_shell_row_with_a_raw_byte_is_read(tmp_path, shell):
    """`bga_ledger` writes a raw byte as it is, as `token.c` does; the readers read the row, the byte escaped."""
    if not shutil.which(shell):
        pytest.skip("this shell is not installed on the host")
    ledger, common = tmp_path / "ledger.jsonl", os.path.join(REPO, "tools/jobserver/client/wrappers/_common.sh")
    env = {**os.environ, "BST_TRACE_JOBSERVER_LEDGER": str(ledger), "BST_TRACE_ELEMENT": RAW}
    subprocess.run([shell, "-c", f". {common}; bga_tool=make; bga_ledger unavailable"], env=env, check=True)
    assert b"caf\xff.bst" in ledger.read_bytes()
    assert [row["element"] for row in iter_jsonl_rows(str(ledger))] == [RAW]
    assert [row["element"] for row in _io._complete_rows(str(ledger), _io._START)[0]] == [RAW]


def test_the_memory_gate_reads_a_decision_row_with_a_raw_byte(tmp_path):
    """The memory gate's own two readers of the decisions file take the same rule."""
    decisions = tmp_path / "decisions.jsonl"
    decisions.write_bytes(b'{"pid": 5, "element": "caf\\xff.bst"}\n'.replace(b"\\xff", b"\xff"))
    gate = memory.MemoryGate(str(tmp_path / "trace.log"), str(decisions), lambda: None)
    assert gate._sandboxes() == memory.follow_sandbox_roots(str(decisions), 0)[0] == {5: RAW}
