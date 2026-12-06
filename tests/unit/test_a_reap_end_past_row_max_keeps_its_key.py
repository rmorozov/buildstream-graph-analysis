"""UX-1865: a reap END past ROW_MAX is cut as the hook's UX-1564 head is, never dropped, so it closes its child."""

import os
import shutil
import subprocess

import pytest
import token_fault

from tools.bst_native_build_tracer import _HOOK_C, parse_trace_log, stream_records

ROW_MAX = 8192


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cc, helper = shutil.which("cc") or shutil.which("gcc"), token_fault.build_helper()
    if cc is None or helper is None:
        pytest.fail("no C compiler: the hook and this tree's token.c must build here")
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(out), _HOOK_C, "-ldl"], check=True)
    return out, helper


@pytest.mark.parametrize("size", [8000, 8150, 9000])
def test_a_killed_child_of_a_long_element_is_closed_by_reap(built, tmp_path, size):
    hook, helper = built
    log = tmp_path / "plane2.log"
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "BST_TRACE_JOBSERVER_LEDGER")}
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="e" * size, BST_TRACE_INVOCATION="s")
    argv = [helper, "run", "--tool", "t", "--cap", "0", "--budget-ms", "0", "--", "sh", "-c", "kill -9 $$"]
    subprocess.run(argv, env=env, capture_output=True, timeout=60, check=False)
    raw = log.read_bytes()
    lines = raw.split(b"\n")[:-1]
    assert raw.endswith(b"\n") and all(len(line) + 1 <= ROW_MAX for line in lines), [len(x) for x in lines]
    events = parse_trace_log(raw.decode(errors="replace"))
    reaps = [ev for ev in events if ev.get("src") == "reap"]
    assert len(reaps) == 1 and reaps[0]["exit_status"] == "signal:9", [line[-60:] for line in lines]
    (child,) = [r for r in stream_records(iter(events)) if r["pid"] == reaps[0]["pid"]]
    assert not child["open"] and child.get("end_source") == "reap", child
