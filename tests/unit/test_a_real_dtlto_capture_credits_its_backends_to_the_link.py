"""UX-1658: on a real hooked capture of a DTLTO link the backend post-pass has both ends of its chain.

holds: `bga-token` is static, so writes no hook record; it writes a `src=reap` END for each child it reaps, which
closes a record still open and is dropped beside the child's own END (since UX-1860, an `_exit` writes one too);
a backend whose distributor has no record is walked from the link its output names. On the recorded 12-module
capture (`tests/fixtures/dtlto_link/`, lld and clang 22.1.8, make -j4, with `start=`) every link closes by its own
END, no status, no record stays open, and the link is the serial owner; peak work concurrency is the backend width 4,
not 5, on all three arms (a direct `ld.lld` with no reaper included: its `_exit` END, UX-1860). The pin arm's peak
is 1, over the link and the wrapper's `--help` probe, a 0 s record. Live: `bga-token run` closes a killed child.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest
import token_fault

from tools.bst_native_build_tracer import (
    _HOOK_C,
    compute_per_element_parallelism,
    compute_process_outcomes,
    count_unmatched_ends,
    load_records,
    parse_trace_log,
    shard_records,
)

FIXTURE = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "dtlto_link"
ELEMENT = "app.bst"
WIDTH = 4  # the capture's make -j4


def _arm(arm):
    records = load_records(str(FIXTURE / f"{arm}.trace"))
    lo = min(r["start_ts"] for r in records)
    hi = max(r["end_ts"] or r["start_ts"] for r in records)
    one_core = [(lo + 0.01 * i, lo + 0.01 * (i + 1), 1.0, 4.0) for i in range(int((hi - lo) / 0.01))]
    (row,) = compute_per_element_parallelism(records, {ELEMENT: one_core})
    return records, row


def _links(records):
    return [r for r in records if r["cmd"].split()[0].endswith("/ld.lld") and "-shared" in r["cmd"]]


def _owners(row):
    return [owner["signature"] for owner in row["serial_owners"]]


def test_the_dtlto_link_closes_and_its_peak_is_the_backend_width_not_one_more():
    records, row = _arm("dtlto")
    (link,) = _links(records)
    assert (link["open"], link.get("end_source"), link.get("exit_status")) == (False, None, None)
    assert not [r for r in records if r["open"]]
    assert row["peak_work_concurrency"] == WIDTH


def test_the_dtlto_link_is_the_serial_owner_not_its_backends():
    _, row = _arm("dtlto")
    owners = _owners(row)
    assert owners[0].startswith("/build/farm/ld.lld -shared")
    assert not [o for o in owners if "-fthinlto-index=" in o], owners


def test_the_pin_arms_link_closes_and_is_one_work_process():
    records, row = _arm("pin")
    (link,) = _links(records)
    assert (link["open"], link.get("end_source"), link.get("exit_status")) == (False, None, None)
    assert not [r for r in records if r["open"]]
    assert (row["work_process_count"], row["peak_work_concurrency"]) == (2, 1)  # the link and its `--help` probe


def test_a_direct_ld_lld_with_no_reaper_is_closed_by_its_own_exit_end_and_owns_the_serial_time():
    records, row = _arm("direct")
    (link,) = _links(records)
    assert (link["open"], link.get("end_source"), link.get("exit_status")) == (False, None, None)
    assert not [r for r in records if r["open"]]
    assert _owners(row)[0].startswith("/build/farm/ld.lld --thinlto-distributor")
    assert (row["work_process_count"], row["peak_work_concurrency"]) == (1 + 12, WIDTH)  # the link and its 12 backends


def _record(pid, ppid, cmd, start, end, invocation="s"):
    return {"open": False, "element": ELEMENT, "invocation": invocation, "start_ts": start, "end_ts": end,
            "cmd": cmd, "pid": pid, "ppid": ppid, "duration_s": end - start}  # fmt: skip


def _static_distributor(link_cmd="/usr/bin/ld.lld -shared -o out.so", link=(0.0, 100.0), invocation="s", outer=None):
    """A link (pid 10) whose distributor (pid 11) wrote no record: 12 backends, all alive 10-90, name pid 10.
    `outer`: pid 10's parent is pid 9 running that command 0-100."""
    rows = [_record(1, 0, "/bin/sh -c build", 0.0, 100.0)]
    if outer:
        rows.append(_record(9, 1, outer, 0.0, 100.0))
    rows.append(_record(10, 9 if outer else 1, link_cmd, *link, invocation=invocation))
    for n in range(12):
        cmd = f"/usr/bin/clang -c -O2 m{n}.o -fthinlto-index=m{n}.{n}.10.native.o.thinlto.bc -o m{n}.{n}.10.native.o"
        rows.append(_record(100 + n, 11, cmd, 10.0, 90.0))
    one_core = {ELEMENT: [(float(i), i + 1.0, 1.0, 4.0) for i in range(100)]}
    (row,) = compute_per_element_parallelism(rows, one_core)
    return row["peak_work_concurrency"], any("-fthinlto-index=" in o for o in _owners(row))


def test_a_backend_under_an_unrecorded_distributor_is_walked_from_the_link_it_names():
    assert _static_distributor() == (12, False)


@pytest.mark.parametrize(
    "case",
    [
        {"link": (0.0, 5.0)},  # the named pid's link had exited: a reused pid
        {"link_cmd": "/usr/bin/clang -c -O2 big.c -o big.o"},  # the named pid is no link
        {"invocation": "other"},  # the named pid is another sandbox's
        {"link": (0.0, 5.0), "outer": "/usr/bin/ld.lld -r -o big.o"},  # exited, under a live link
        {"link_cmd": "/usr/bin/clang -c -O2 big.c -o big.o", "outer": "/usr/bin/ld.lld -r -o big.o"},
    ],
    ids=["exited", "not-a-link", "other-sandbox", "exited-under-a-link", "not-a-link-under-a-link"],
)
def test_a_named_pid_that_is_no_live_link_here_credits_nothing(case):
    peak = 13 - ("link" in case) + ("outer" in case)
    assert _static_distributor(**case) == (peak, True)


_START = "START pid={pid} ppid=1 ts={ts} element=e.bst inv=s argv=whole cmd=/usr/bin/ld.lld -o out\n"
_END = "END pid={pid} ppid=1 ts={ts} element=e.bst inv=s utime=0.1 stime=0.0 argv=whole cmd=/usr/bin/ld.lld -o out\n"
_REAP = "END pid={pid} ppid={ppid} ts={ts} element=e.bst inv=s src=reap exit={exit} argv=unread cmd=\n"


def test_a_reap_end_beside_the_childs_own_end_is_dropped_and_never_unmatched(tmp_path):
    text = _START.format(pid=7, ts=1.0) + _END.format(pid=7, ts=2.0) + _REAP.format(pid=7, ppid=1, ts=2.01, exit=0)
    (tmp_path / "log").write_text(text)
    (record,) = load_records(str(tmp_path / "log"))
    assert (record["end_ts"], record.get("cpu_us"), "end_source" in record) == (2.0, 100000, False)
    assert count_unmatched_ends(parse_trace_log(text)) == {"fork_only": 0, "unmatched": 0}
    assert shard_records(str(tmp_path / "log"))[2] == {"fork_only": 0, "unmatched": 0}


def test_a_reap_end_closes_an_open_record_with_its_status(tmp_path):
    text = _START.format(pid=7, ts=1.0) + _REAP.format(pid=7, ppid=1, ts=3.0, exit="signal:9")
    (tmp_path / "log").write_text(text)
    (record,) = load_records(str(tmp_path / "log"))
    assert (record["open"], record["end_ts"], record["exit_status"]) == (False, 3.0, "signal:9")
    assert count_unmatched_ends(parse_trace_log(text)) == {"fork_only": 0, "unmatched": 0}


def test_a_reap_end_from_another_parent_closes_nothing(tmp_path):
    """A reused pid: the reaper's child is not the process the open START recorded (breaker F1, F2)."""
    text = _START.format(pid=7, ts=1.0) + _REAP.format(pid=7, ppid=5, ts=3.0, exit=3) + _END.format(pid=7, ts=4.0)
    (tmp_path / "log").write_text(text)
    (record,) = load_records(str(tmp_path / "log"))
    assert (record["open"], record["end_ts"], "end_source" in record) == (False, 4.0, False)
    assert count_unmatched_ends(parse_trace_log(text)) == {"fork_only": 0, "unmatched": 0}


def test_a_hook_only_capture_with_reaped_children_reports_outcomes_unavailable(tmp_path):
    """UX-1863: a reaper's status never makes the spine's block claim "none killed" beside a killed, unreaped child."""
    killed = "START pid=8 ppid=1 ts=1.5 element=e.bst inv=s argv=whole cmd=/bin/dash -c kill\n"
    text = _START.format(pid=7, ts=1.0) + _REAP.format(pid=7, ppid=1, ts=2.0, exit=0) + killed
    (tmp_path / "log").write_text(text)
    outcomes = compute_process_outcomes(load_records(str(tmp_path / "log")))
    assert (outcomes["available"], outcomes["unknown"]) == (False, 2)


def test_a_hook_exit_status_from_an_exit_end_never_reaches_the_outcomes_block(tmp_path):
    """UX-1860: the block counts a status only from a spine record; a hook END with exit= (an older hook's) too."""
    killed = "START pid=8 ppid=1 ts=1.5 element=e.bst inv=s argv=whole cmd=/bin/dash -c kill\n"
    own = _END.format(pid=7, ts=2.0).replace(" argv=", " exit=0 argv=")
    (tmp_path / "log").write_text(_START.format(pid=7, ts=1.0) + own + killed)
    records = load_records(str(tmp_path / "log"))
    outcomes = compute_process_outcomes(records)
    assert ({r["pid"]: r.get("exit_status") for r in records}, outcomes["available"], outcomes["unknown"]) == (
        {7: "0", 8: None},
        False,
        2,
    )


@pytest.fixture(scope="module")
def hooked(tmp_path_factory):
    cc, helper = shutil.which("cc") or shutil.which("gcc"), token_fault.build_helper()
    if cc is None or helper is None:
        pytest.fail("no C compiler: the hook and this tree's token.c must build here")
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(out), _HOOK_C, "-ldl"], check=True)
    return out, helper


_KILLED = ["/bin/sh", "-c", "kill -9 $$"]


def _launch(mode, helper, tmp_path):
    """`bga-token <mode>` around one child that writes no END: it `_exit`s, or kills itself."""
    if mode == "run _exit":
        return [helper, "run", "--tool", "ld.lld", "--cap", "0", "--budget-ms", "0", "--", *_EXITS]
    if mode == "run killed":
        return [helper, "run", "--tool", "ld.lld", "--cap", "0", "--budget-ms", "0", "--", *_KILLED]
    if mode == "dtlto killed":
        jobs = tmp_path / "jobs.json"
        jobs.write_text(json.dumps({"common": {"args": [*_KILLED, "x"]}, "jobs": [{"args": [], "inputs": []}]}))
        return [helper, "dtlto", "--slots=1", str(jobs)]
    (tmp_path / "Makefile").write_text(f"all:\n\t+-{helper} relay 2 -- /bin/sh -c 'kill -9 $$$$'\n")
    return [shutil.which("make") or "make", "-s", "-j2", "-C", str(tmp_path)]


_EXITS = [sys.executable, "-c", "import os; os._exit(3)"]


@pytest.mark.parametrize(
    ("mode", "source", "status", "element"),
    [
        ("run _exit", None, None, "e.bst"),  # UX-1860: its own END closes it, no status; the reap END is dropped
        ("run killed", "reap", "signal:9", "e.bst"),
        ("dtlto killed", "reap", "signal:9", "e.bst"),
        ("relay killed", "reap", "signal:9", "e.bst"),
        ("run killed", "reap", "signal:9", ""),  # empty element and invocation key as the hook writes them (breaker F4)
    ],
)
def test_bga_token_closes_a_child_that_writes_no_end(hooked, tmp_path, mode, source, status, element):
    hook, helper = hooked
    log = tmp_path / "plane2.log"
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "BST_TRACE_JOBSERVER_LEDGER")}
    env.update(
        LD_PRELOAD=str(hook),
        BST_TRACE_LOG=str(log),
        BST_TRACE_ELEMENT=element,
        BST_TRACE_INVOCATION="s" if element else "",
    )
    subprocess.run(_launch(mode, helper, tmp_path), env=env, capture_output=True, timeout=60, check=False)
    child = _EXITS if mode == "run _exit" else _KILLED
    records = [r for r in load_records(str(log)) if r["cmd"].startswith(" ".join(child[:2]))]
    assert [(r["open"], r.get("end_source"), r.get("exit_status")) for r in records] == [(False, source, status)]
