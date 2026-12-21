"""UX-1861: a hooked pid that execs the static `bga-token` is closed by the token's own `src=self` END.

holds: the END carries the wrapper START's start and the token's exit; it closes on pid and start alone (a reparented
token), is dropped uncounted with no START (no hook), beside an outer reap END closes once, and never reaches the
spine's outcomes block. A SIGKILLed token writes none; `relay` with no jobserver execs in place and writes none.
"""

import contextlib
import os
import shutil
import signal
import subprocess
import time

import pytest
import token_fault

from tools.bst_native_build_tracer import (
    _HOOK_C,
    compute_process_outcomes,
    count_unmatched_ends,
    parse_trace_log,
    stream_records,
)

_RUN = ["run", "--tool", "t", "--cap", "0", "--budget-ms", "0", "--"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cc, helper = shutil.which("cc") or shutil.which("gcc"), token_fault.build_helper()
    if cc is None or helper is None:
        pytest.fail("no C compiler: the hook and this tree's token.c must build here")
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(out), _HOOK_C, "-ldl"], check=True)
    return out, helper


def _env(built, log):
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "BST_TRACE_JOBSERVER_LEDGER")}
    env.update(LD_PRELOAD=str(built[0]), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="s")
    return env


def _run(built, tmp_path, argv):
    log = tmp_path / "plane2.log"
    done = subprocess.run(argv, env=_env(built, log), capture_output=True, timeout=60, check=False)
    return done.returncode, parse_trace_log(log.read_text(errors="replace"))


def _wrapper(records, events):
    """The record of the pid whose START is the first one in the log."""
    first = next(ev for ev in events if ev["event"] == "START")
    (record,) = [r for r in records if r["pid"] == first["pid"] and r["start_ts"] == first["ts"]]
    return record


def test_a_hooked_sh_that_execs_the_token_is_closed_by_self_with_its_exit(built, tmp_path):
    code, events = _run(built, tmp_path, ["sh", "-c", 'exec "$0" "$@"', built[1], *_RUN, "sh", "-c", "exit 3"])
    records = list(stream_records(iter(events)))
    wrapper = _wrapper(records, events)
    (own,) = [ev for ev in events if ev.get("src") == "self"]
    assert code == 3 and own["start"] and own["start"] == wrapper.get("start", own["start"]), (code, own)
    assert (wrapper["open"], wrapper.get("end_source"), wrapper.get("exit_status")) == (False, "self", "3"), wrapper
    assert not [r for r in records if r["open"]], records
    assert count_unmatched_ends(events) == {"fork_only": 0, "unmatched": 0}
    assert not compute_process_outcomes(records)["available"], "a self exit= counted as the spine's"


def test_a_token_reparented_before_it_exits_still_closes_its_wrapper(built, tmp_path):
    """The wrapper's parent exits at 0.1 s, the token holds to 0.4 s: its END names another ppid, one start."""
    log = tmp_path / "plane2.log"
    inner = 'exec "$0" run --tool t --cap 0 --budget-ms 0 -- sleep 0.4'
    subprocess.run(["sh", "-c", 'sh -c "$1" "$0" & sleep 0.1', built[1], inner], env=_env(built, log), timeout=60)
    deadline = time.monotonic() + 10
    while "src=self" not in (log.read_text() if log.exists() else "") and time.monotonic() < deadline:
        time.sleep(0.05)
    events = parse_trace_log(log.read_text(errors="replace"))
    (own,) = [ev for ev in events if ev.get("src") == "self"]
    (start,) = [ev for ev in events if ev["event"] == "START" and ev["pid"] == own["pid"]]
    assert start["ppid"] != own["ppid"] and start["start"] == own["start"], (start, own)
    (record,) = [r for r in stream_records(iter(events)) if r["pid"] == own["pid"]]
    assert (record["open"], record.get("end_source")) == (False, "self"), record
    assert count_unmatched_ends(events)["unmatched"] == 0


def test_a_sigkilled_token_leaves_its_wrapper_open(built, tmp_path):
    log = tmp_path / "plane2.log"
    argv = ["sh", "-c", 'exec "$0" "$@"', built[1], *_RUN, "sleep", "5"]
    token = subprocess.Popen(argv, env=_env(built, log), stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 10
        while (not log.exists() or log.read_text().count("START ") < 2) and time.monotonic() < deadline:
            time.sleep(0.02)
        token.send_signal(signal.SIGKILL)
        token.wait(timeout=10)
    finally:
        token.kill()
    events = parse_trace_log(log.read_text(errors="replace"))
    child = [ev for ev in events if ev["event"] == "START" and ev["ppid"] == token.pid]
    for ev in child:
        with contextlib.suppress(ProcessLookupError):
            os.kill(ev["pid"], signal.SIGKILL)
    assert len(child) == 1, events
    assert not [ev for ev in events if ev["event"] == "END" and ev["pid"] == token.pid], events
    wrapper = _wrapper(list(stream_records(iter(events))), events)
    assert wrapper["pid"] == token.pid and wrapper["open"], wrapper


def test_a_token_ended_by_a_caught_signal_closes_its_wrapper_with_it(built, tmp_path):
    log = tmp_path / "plane2.log"
    argv = ["sh", "-c", 'exec "$0" "$@"', built[1], *_RUN, "sleep", "5"]
    token = subprocess.Popen(argv, env=_env(built, log), stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 10
        while (not log.exists() or log.read_text().count("START ") < 2) and time.monotonic() < deadline:
            time.sleep(0.02)
        token.send_signal(signal.SIGTERM)
        assert token.wait(timeout=10) == -signal.SIGTERM
    finally:
        token.kill()
    events = parse_trace_log(log.read_text(errors="replace"))
    wrapper = _wrapper(list(stream_records(iter(events))), events)
    assert (wrapper["open"], wrapper.get("end_source"), wrapper.get("exit_status")) == (False, "self", "signal:15")


def test_a_relay_with_no_jobserver_execs_in_place_and_writes_no_self_end(built, tmp_path):
    code, events = _run(built, tmp_path, ["sh", "-c", 'exec "$0" relay 2 -- sh -c "exit 4"', built[1]])
    records = list(stream_records(iter(events)))
    assert code == 4 and not [ev for ev in events if ev.get("src") == "self"], events
    wrapper = _wrapper(records, events)
    # dash's `exit` is `_exit`, alone: its own END closes the chain (UX-1860)
    assert (wrapper["open"], wrapper["exec_chain"], wrapper.get("end_source")) == (False, 2, None), wrapper


def test_a_relay_whose_exec_fails_writes_its_self_end(built, tmp_path):
    code, events = _run(built, tmp_path, ["sh", "-c", 'exec "$0" relay 2 -- /nonexistent/x', built[1]])
    (own,) = [ev for ev in events if ev.get("src") == "self"]
    assert (code, own["exit_status"]) == (127, "127"), own
    assert _wrapper(list(stream_records(iter(events))), events).get("end_source") == "self"


def test_a_token_run_with_no_hook_writes_an_end_that_is_dropped_uncounted(built, tmp_path):
    code, events = _run(built, tmp_path, [built[1], *_RUN, "sh", "-c", "exit 0"])
    assert code == 0 and len([ev for ev in events if ev.get("src") == "self"]) == 1, events
    records = list(stream_records(iter(events)))
    assert [r.get("end_source") for r in records] == [None], records  # the child `_exit`s alone: its own END
    assert count_unmatched_ends(events) == {"fork_only": 0, "unmatched": 0}


def test_an_outer_reap_end_beside_the_self_end_closes_nothing_more(built, tmp_path):
    """An outer token reaps the wrapper the inner token became: two ENDs for one pid, one close."""
    inner = 'exec "$0" run --tool t --cap 0 --budget-ms 0 -- sh -c "exit 5"'
    code, events = _run(built, tmp_path, [built[1], *_RUN, "sh", "-c", inner, built[1]])
    own = [ev for ev in events if ev.get("src") == "self" and ev["event"] == "END"]
    reaped = {ev["pid"] for ev in events if ev.get("src") == "reap"}
    assert code == 5 and len(own) == 2 and {ev["pid"] for ev in own} & reaped, events
    records = list(stream_records(iter(events)))
    closed = [r for r in records if r.get("end_source") == "self"]
    assert len(closed) == 1 and closed[0]["exit_status"] == "5" and not [r for r in records if r["open"]], records
    assert count_unmatched_ends(events) == {"fork_only": 0, "unmatched": 0}
