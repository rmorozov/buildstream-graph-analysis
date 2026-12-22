"""UX-1528 review 3: the sandbox's rw bind holds the shim's files, and a sandbox can swap any of them for a FIFO,
a symlink or a directory. No open of one waits on it, follows it or reads it: every open in the pool package and
the shim goes through a regular-file opener or is named here as no bind path, and every call `run_traced_build`
hands a bind path to is classified. The breaker's `fifo_dec.py` and `fifo_ctl.py` shapes run against the readers
they froze, and the controller runs with its decisions and trace log both FIFOs.
"""

import ast
import json
import os
import pathlib
import threading
import time

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver import _io, memory
from tools.jobserver import controller as controller_mod
from tools.jobserver.ledger import read_jobserver_ledger
from tools.native_trace import bwrap_shim

REPO = pathlib.Path(__file__).resolve().parents[2]
REGULAR = {"regular_file", "_regular_file"}
OPENS = {"open", "os.open", "gzip.open", "io.open"}
HELD = ["tools/jobserver/_jsonl.py", "tools/jobserver/ledger.py", "tools/jobserver/memory.py"]
HELD += [f"tools/jobserver/{name}.py" for name in ("_io", "audit", "controller", "broker", "admission", "shutdown")]
HELD += ["tools/native_trace/bwrap_shim.py"]
KERNEL = "a kernel file under /proc or the cgroup mount"
BEFORE = "writes the bind before any sandbox runs"
FIFO = "a jobserver FIFO, opened as one on purpose"
SHIM = "the shim's, whose every open is held below"
STAT = "a stat, never an open"

#: every open in `HELD` that takes no regular-file opener, and why its path is no file a sandbox swapped
NOT_THE_BIND = {
    ("tools/jobserver/_jsonl.py", "regular_file", "path"): "the opener itself",
    ("tools/jobserver/ledger.py", "_admission_pool_block", "admission_status_path"): "the host's own status file",
    ("tools/jobserver/ledger.py", "_jobserver_pool_block", "broker_status_path"): "the host's own status file",
    ("tools/jobserver/ledger.py", "_jobserver_pool_block", "jobserver_status_path"): "the host's own status file",
    ("tools/jobserver/memory.py", "_read_int", "path"): KERNEL,
    ("tools/jobserver/memory.py", "_working_set", "os.path.join(directory, 'memory.stat')"): KERNEL,
    ("tools/jobserver/memory.py", "_cgroup_caps", "self_cgroup"): KERNEL,
    ("tools/jobserver/memory.py", "opening_share", "meminfo"): KERNEL,
    ("tools/jobserver/memory.py", "read_build_memory", "meminfo"): KERNEL,
    ("tools/jobserver/memory.py", "_proc_table", "os.path.join(proc_root, name, 'stat')"): KERNEL,
    ("tools/jobserver/memory.py", "_task_children", "f'{proc_root}/{pid}/task/{tid}/children'"): KERNEL,
    ("tools/jobserver/_io.py", "open_jobserver", "path"): FIFO,
    ("tools/jobserver/_io.py", "create_jobserver_proxies", "path"): FIFO,
    ("tools/jobserver/audit.py", "_status_fields", "path"): KERNEL,
    ("tools/jobserver/audit.py", "_proc_text", "path"): KERNEL,
    ("tools/jobserver/audit.py", "_mount_options", "proc"): "the /proc mount, an O_PATH handle that reads nothing",
    ("tools/jobserver/_io.py", "read_plan_slack", "path"): "the `--plan` file the user named",
    ("tools/jobserver/_io.py", "read_plan_peak_rss", "path"): "the `--plan` file the user named",
    ("tools/jobserver/_io.py", "read_mem_available_bytes", "path"): KERNEL,
    ("tools/jobserver/_io.py", "read_psi_some_avg10", "path"): KERNEL,
    ("tools/jobserver/audit.py", "_is_zombie", "f'/proc/{pid}/stat'"): KERNEL,
    ("tools/jobserver/audit.py", "_vouched", "f'/proc/{pid}/stat'"): KERNEL,
    ("tools/jobserver/audit.py", "_start_time", "f'{proc}/{pid}/stat'"): KERNEL,
    ("tools/jobserver/audit.py", "_boottime_ticks", "'/proc/self/timens_offsets'"): KERNEL,
    ("tools/jobserver/controller.py", "__init__", "ledger_path"): "truncated as the pool is made: " + BEFORE,
    ("tools/jobserver/controller.py", "__init__", "ledger_path + _ACQUIRES"): "its row count (UX-1643), as the ledger: "
    + BEFORE,
    ("tools/native_trace/bwrap_shim.py", "_regular_file", "path"): "the opener itself",
    ("tools/native_trace/bwrap_shim.py", "run_admitted", "pool_path"): FIFO,
    ("tools/native_trace/bwrap_shim.py", "_probe_redirect", "os.path.join(bind_src, os.path.basename(recc['file']))"): (
        "UX-1979: O_CREAT|O_EXCL - any entry a sandbox placed there fails the create, never opened"
    ),
    ("tools/native_trace/bwrap_shim.py", "record_gate_state", "os.path.join(bind_src, 'jsgate_state')"): (
        "UX-1859: O_CREAT|O_EXCL, written once - any entry a sandbox placed there fails the create, never opened"
    ),
    ("tools/native_trace/bwrap_shim.py", "_open_inheritable_rdwr", "path"): FIFO,
    ("tools/native_trace/bwrap_shim.py", "_admitted_via_broker", "proxy_path"): FIFO,
    ("tools/native_trace/bwrap_shim.py", "record_argv", "f'/proc/{pid}/cmdline'"): KERNEL,
    ("tools/native_trace/bwrap_shim.py", "record_argv", "f'/proc/{pid}/stat'"): KERNEL,
    ("tools/native_trace/bwrap_shim.py", "_own_start_time", "'/proc/self/stat'"): KERNEL,
}

#: every call `run_traced_build` hands a bind path to: the tracer functions that open it (each held to a
#: regular-file opener), or why none waits on what a sandbox put there
CONSUMERS = {
    "PoolSpec": ("_open_regular_log",),  # and the pool package, held whole
    "ElementCpuSampler": (),  # `follow_sandbox_roots`, in the pool package
    "_copy_invocation_log": (),  # its sidecar opens each `recc-*.statsd` through `regular_file`, a link or FIFO skipped
    "_write_pool_status": (),  # `read_jobserver_ledger`, in the pool package
    "read_jobserver_decisions": (),
    "write_decisions_with_sandbox_make": ("_read_make_probe",),
    "lto_preflight_warnings": ("_read_make_probe",),
    "_copy_regular": ("_copy_regular",),
    "_copy_gate_state": (),  # UX-1859: its copy is `_copy_regular`, held above
    "shutil.copytree": "a link copied as a link, a file through `_copy_regular` (its keywords checked)",
    "publish_raw_log": "`move_out` opens O_NOFOLLOW | O_NONBLOCK and moves a regular file only (checked)",
    "interrupts.cut": "UX-1931: the span `publish_raw_log`, above, runs in",
    "compile_hook": BEFORE,
    "compile_spine": BEFORE,
    "compile_token": BEFORE,
    "compile_jsgate": BEFORE,
    "_write_kinds_read": BEFORE,
    "_show_env": BEFORE + " (UX-2354: each table in mode `w`)",
    "os.makedirs": BEFORE,
    "_model_sensors": BEFORE + " (UX-2273: a directory made under the bind, where the meter binds its socket)",
    "model.note_close": "UX-2273: the vault FIFO opened O_NOFOLLOW | O_NONBLOCK, `S_ISFIFO` checked, `FIONREAD` read, never read from",
    "open": BEFORE + " (each in mode `w`, checked)",
    "os.path.exists": STAT,
    "os.path.isdir": STAT,
    "env['BST_TRACE_ARGV_LOG']": SHIM,
    "env['BST_TRACE_BIND_SRC']": SHIM,
    "env['BST_TRACE_DIAGNOSTICS']": SHIM,
    "env['BST_TRACE_INVOCATION_LOG']": SHIM,
    "env['BST_TRACE_JOBSERVER_DECISIONS']": SHIM,
    "env['BST_TRACE_JOBSERVER_GATE']": "a relay's: token.c opens it O_NONBLOCK, reads a regular file only (UX-1543)",
    "env['BGA_BST_PATCH_LEDGER']": "a path bst's own process appends to, host side: no sandbox reads it (UX-2212; UX-2213 opens it)",
}


def _tree(path: str) -> ast.Module:
    return ast.parse((REPO / path).read_text(encoding="utf-8"))


def _owners(tree: ast.Module) -> dict:
    owner: dict = {}
    for node in ast.walk(tree):  # outer defs first, so the innermost names each node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            owner |= {id(sub): node.name for sub in ast.walk(node)}
    return owner


def _opens(tree: ast.Module):
    """`(function, path expression, through a regular-file opener)` for every open call in `tree`."""
    owner = _owners(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func) in OPENS:
            opener = next((ast.unparse(k.value) for k in node.keywords if k.arg == "opener"), "")
            yield owner.get(id(node), "<module>"), ast.unparse(node.args[0]), opener in REGULAR


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)


def _bind_consumers() -> dict:
    """`{callee: [calls]}` for every call in `run_traced_build` given a bind path, and `env[...]` set to one."""
    run, names = (
        _function(_tree("tools/bst_native_build_tracer.py"), "run_traced_build"),
        {"bind_dir", "jobserver_fifo"},
    )

    def holds(expr) -> bool:  # a bind path, or a literal carrying one - never through another call's result
        if isinstance(expr, ast.Name):
            return expr.id in names
        if isinstance(expr, ast.Call):
            return ast.unparse(expr.func) == "os.path.join" and bool(expr.args) and holds(expr.args[0])
        if isinstance(expr, ast.BinOp):
            return holds(expr.left)
        if isinstance(expr, ast.Dict):
            return any(holds(value) for value in expr.values)
        if isinstance(expr, (ast.Tuple, ast.List)):
            return any(holds(item) for item in expr.elts)
        if isinstance(expr, ast.IfExp):
            return holds(expr.body) or holds(expr.orelse)
        return isinstance(expr, ast.Starred) and holds(expr.value)

    while True:  # every name assigned a bind path, to a fixed point
        assigned = [n for n in ast.walk(run) if isinstance(n, ast.Assign) and holds(n.value)]
        grown = {t.id for n in assigned for t in n.targets if isinstance(t, ast.Name)}
        if grown <= names:
            break
        names |= grown
    found: dict = {}
    for node in ast.walk(run):
        arguments = [*node.args, *(k.value for k in node.keywords)] if isinstance(node, ast.Call) else []
        if any(holds(arg) for arg in arguments) and ast.unparse(node.func) != "os.path.join":
            found.setdefault(ast.unparse(node.func), []).append(node)
        if isinstance(node, ast.Assign) and holds(node.value):
            for target in node.targets:
                if isinstance(target, ast.Subscript):
                    found.setdefault(ast.unparse(target), []).append(node)
    return found


@pytest.mark.parametrize("path", HELD)
def test_every_open_in_the_pool_and_the_shim_is_regular_or_named(path):
    loose = [(path, fn, expr) for fn, expr, regular in _opens(_tree(path)) if not regular]
    unnamed = [key for key in loose if key not in NOT_THE_BIND]
    assert not unnamed, f"an open that may name a file in the bind: give it a regular-file opener: {unnamed}"


def test_every_named_open_is_still_there():
    seen = {(path, fn, expr) for path in HELD for fn, expr, _regular in _opens(_tree(path))}
    assert set(NOT_THE_BIND) <= seen, sorted(set(NOT_THE_BIND) - seen)


def test_every_call_handed_a_bind_path_is_classified():
    found = _bind_consumers()
    assert set(found) == set(CONSUMERS), (sorted(set(found) - set(CONSUMERS)), sorted(set(CONSUMERS) - set(found)))
    tree = _tree("tools/bst_native_build_tracer.py")
    for readers in (value for value in CONSUMERS.values() if isinstance(value, tuple)):
        for reader in readers:
            function = _function(tree, reader)  # its first parameter is the bind path
            param = function.args.args[0].arg
            opens = [o for o in _opens(function) if o[1] == param]
            direct = [n for n in ast.walk(function) if isinstance(n, ast.Call) and ast.unparse(n.func) in REGULAR]
            opens += [(reader, param, True) for n in direct if n.args and ast.unparse(n.args[0]) == param]
            assert opens and all(regular for _fn, _expr, regular in opens), (reader, opens)
    for call in found["open"]:
        assert ast.unparse(call.args[1]) == "'w'", ast.unparse(call)
    for call in found["shutil.copytree"]:
        keywords = {k.arg: ast.unparse(k.value) for k in call.keywords}
        assert keywords.get("symlinks") == "True" and keywords.get("copy_function") == "_copy_regular", keywords
    flags = ast.unparse(next(n for n in ast.walk(_function(tree, "move_out")) if isinstance(n, ast.Call)))
    assert "O_NOFOLLOW" in flags and "O_NONBLOCK" in flags, flags


def _bounded(call, timeout=3.0):
    """`call()`'s result, or a failure naming the hang; a reader stuck on the FIFO is a daemon left behind."""
    out: list = []
    worker = threading.Thread(target=lambda: out.append(call()), daemon=True)
    worker.start()
    worker.join(timeout)
    assert not worker.is_alive(), "blocked on what the sandbox put in the bind"
    return out[0]


ROW = {"pid": 5, "element": "x.bst", "invocation_id": 5, "dir_tag": "x", "available": True}


@pytest.fixture(params=["fifo", "symlink", "directory"])
def swapped(request, tmp_path):
    """A path in the bind a sandbox replaced; the symlink names a file whose row a reader following it would keep."""
    path = tmp_path / "bind" / "file"
    path.parent.mkdir()
    if request.param == "fifo":
        os.mkfifo(path)
    elif request.param == "symlink":
        target = tmp_path / "host-file"
        target.write_text(json.dumps(ROW) + "\n")
        path.symlink_to(target)
    else:
        path.mkdir()
    return str(path)


def test_follow_sandbox_roots_reads_nothing(swapped):
    assert _bounded(lambda: memory.follow_sandbox_roots(swapped, 0)) == ({}, 0)


def test_the_memory_gate_reads_nothing(swapped):
    gate = memory.MemoryGate(swapped, swapped, lambda: None)
    assert _bounded(gate._sandboxes) == {}
    _bounded(gate._read_finished)
    assert gate.finished_peak == {} and gate._offset == 0


def test_the_tracers_readers_read_nothing(swapped, tmp_path):
    assert _bounded(lambda: tracer.read_invocations(swapped)) == []
    assert _bounded(lambda: tracer.read_pid_to_element(swapped)) == {}
    assert _bounded(lambda: tracer._read_make_probe(swapped)) == {}
    copied = tmp_path / "copied"
    assert _bounded(lambda: tracer._copy_regular(swapped, str(copied))) is False
    assert not copied.exists()


def test_the_shims_readers_and_writers_touch_nothing(swapped, monkeypatch):
    assert _bounded(lambda: bwrap_shim.record_argv(swapped, ["bwrap"], 5)) is False
    monkeypatch.setenv("BST_TRACE_ELEMENT_KINDS", swapped)
    assert _bounded(lambda: bwrap_shim._element_kind_env("x.bst")) is None
    assert _bounded(lambda: bwrap_shim.probe_make("/bin/false", [], swapped, 1)) == {
        "available": False,
        "version": None,
    }


def test_a_controller_whose_decisions_and_trace_log_are_fifos_ticks_and_stops(tmp_path):
    """The breaker's `fifo_ctl.py`: before, 0 rows in 2.5 s and a stop of 3.25 s that left its worker running."""
    decisions, trace_log, ledger = tmp_path / "decisions.jsonl", tmp_path / "trace.log", tmp_path / "ledger.jsonl"
    os.mkfifo(decisions)
    os.mkfifo(trace_log)
    _fifo, vault, _ = _io.open_jobserver(5, str(tmp_path))
    paths = {"trace_log": str(trace_log), "decisions": str(decisions), "cpu": str(tmp_path / "no-psi")}
    controller = controller_mod.PoolController(vault, 5, None, str(ledger), paths)
    controller.start()
    deadline = time.monotonic() + 10
    while not [row for row in read_jobserver_ledger(str(ledger)) if "action" in row]:
        assert time.monotonic() < deadline, "the controller never ticked"
        time.sleep(0.05)
    started = time.monotonic()
    controller.stop()
    assert controller.stopped and time.monotonic() - started < 3
