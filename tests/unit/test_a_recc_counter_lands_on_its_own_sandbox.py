"""UX-1973, UX-1974, UX-1976, UX-1980, UX-1987, UX-1988: a recc counter reaches the element whose sandbox wrote it, in
the capture that wrote it, or none: two sandboxes with one shim pid under a `build-root` override, a sidecar write
that fails, a foreign row, a sandbox that swaps its metrics file, and a file a full disk cut short.
"""

import json
import os
import re
import shutil
import subprocess

import pytest

from bga import findings
from tests.unit import test_overlapping_sandboxes_resolve_by_their_commands as overlap
from tests.unit.test_recc_hits_and_misses_are_read_per_element import BLOCK_HIT, BLOCK_MISS, EL, _hit, _invocation, _log
from tools import bst_native_build_tracer as tracer
from tools import recc_arms
from tools.jobserver.memory import follow_sandbox_roots
from tools.native_trace import bwrap_shim, recc_cost

SIZE = "recc.input_size_bytes:531|c\n"
HIT, MISS = BLOCK_HIT, BLOCK_MISS
LINK = "recc.unsupported_command:1|c\nrecc.execute_local_no_action_result:34|ms\n"
ROOT = "buildstream-build"


def _files(tmp_path, **texts):
    made = tmp_path / "recc"
    made.mkdir(exist_ok=True)
    for nonce, text in texts.items():
        own = made / nonce.strip("n").replace("_", "-")
        own.mkdir(exist_ok=True)
        (own / "recc.statsd").write_text(text)
    return str(made)


def _report(tmp_path, procs, inv, **kwargs):
    return tracer.load_and_summarize(_log(tmp_path, procs), invocation_log_path=inv, **kwargs)


# UX-1973


def _collision(tmp_path, tags=(ROOT, ROOT), step=0.0, commands=overlap.COMMANDS, texts=(HIT * 3, HIT * 6)):
    """Shim pid 7 twice: a.bst's sandbox at +10 s with 3 hits, b.bst's at +20 s with 6. The hook's clock is the wall's
    less 1.7e9, and less `step` more from b.bst's on: a suspended host, or a wall clock set."""
    log, logs, spans, rows = overlap._capture(tmp_path, commands)
    origin = spans[0]["start"]
    lines, out = [], []
    sandboxes = ((7, 10.0, 0.4, 3, tags[0], 1.7e9), (7, 20.0, 0.1, 6, tags[1], 1.7e9 + step))
    for inv, at, delay, hits, tag, behind in sandboxes:
        base = origin + at + delay - behind
        procs = [("/bin/sh -c build", 2, 1, base, base + 8.0)]
        for n in range(hits):
            t = base + 0.5 + n
            procs += [
                ("/usr/bin/recc gcc -c a.c -o a.o", 50, 2, t, t + 0.5),
                ("/usr/bin/gcc -c a.c -M", 51, 50, t + 0.1, t + 0.4),
                ("/usr/libexec/gcc/x/13/cc1 -E -quiet -M a.c", 52, 51, t + 0.2, t + 0.3),
            ]
        for cmd, pid, ppid, start, end in procs:
            head = f"pid={pid} ppid={ppid} ts={{:.6f}} element={tag} inv={inv} argv=whole"
            lines.append((start, f"START {head.format(start)} cmd={cmd}"))
            lines.append((end, f"END {head.format(end)} utime=0.01 stime=0.0 cmd={cmd}"))
        out.append({"invocation_id": inv, "started_at": origin + at, "dir_tag": tag, "recc_nonce": f"{inv}-{int(at)}"})
        out[-1].update(recc_metrics="file", started_monotonic=origin + at - behind)
    out[0]["commands_digest"], out[1]["commands_digest"] = (row["commands_digest"] for row in rows)
    trace, inv = tmp_path / "trace.log", tmp_path / "inv.jsonl"
    trace.write_text("".join(line + "\n" for _, line in sorted(lines)))
    inv.write_text("".join(json.dumps(row) + "\n" for row in out))
    made = _files(tmp_path, n7_10=texts[0], n7_20=texts[1])
    recc_cost.write_sidecar(made, str(inv), tracer.regular_file)
    return str(trace), {"invocation_log_path": str(inv), "plane1_log_path": log, "element_logs_dir": logs}


@pytest.mark.parametrize("step", (0.0, 1.5, -30.0))
def test_two_sandboxes_with_one_pid_under_a_build_root_keep_their_own_tree_and_counters(tmp_path, step):
    trace, named = _collision(tmp_path, step=step)
    report = tracer.load_and_summarize(trace, **named)
    read = {el: (block["invocations"], block["metrics"]["hits"]) for el, block in report["recc"].items()}
    assert read == {"a.bst": (3, 3), "b.bst": (6, 6)}
    assert {block["metrics_reason"] for block in report["recc"].values()} == {None}
    assert "recc_metrics_unattributed" not in report


def test_a_reused_pid_its_commands_do_not_name_is_unattributed_never_the_build_root(tmp_path):
    trace, named = _collision(tmp_path, commands=overlap.SAME)  # one digest, two elements
    report = tracer.load_and_summarize(trace, **named)
    assert all(block["metrics"] is None for block in report["recc"].values()), report["recc"]
    assert report["recc_metrics_unattributed"]["hits"] == 9


def test_a_sandbox_cut_short_is_not_made_whole_by_the_other_one_of_its_element(tmp_path):
    """Two sandboxes of one element: one's file lost 2 of 3 blocks and the other's holds 2 its tree does not."""
    trace, named = _collision(tmp_path, tags=("a.bst", "a.bst"), texts=(HIT, HIT * 8))
    block = tracer.load_and_summarize(trace, invocation_log_path=named["invocation_log_path"])["recc"]["a.bst"]
    assert (block["metrics"], block["metrics_reason"], block["metrics_partial"]["blocks"]) == (None, "partial", 9)


def test_a_shared_pid_whose_rows_lack_the_hooks_clock_answers_by_no_window(tmp_path):
    trace, named = _collision(tmp_path)
    rows = [json.loads(line) for line in open(named["invocation_log_path"])]
    with open(named["invocation_log_path"], "w") as out:
        out.writelines(json.dumps({k: v for k, v in row.items() if k != "started_monotonic"}) + "\n" for row in rows)
    report = tracer.load_and_summarize(trace, **named)
    assert {el: block["metrics"] for el, block in report["recc"].items()} == {"unknown": None}
    assert report["recc_metrics_unattributed"]["hits"] == 9


def test_an_old_captures_shared_pid_of_one_element_keeps_its_name_and_its_sum(tmp_path):
    """No `started_monotonic`, and both rows' commands name a.bst: nothing to tell apart."""
    trace, named = _collision(tmp_path)
    [first, second] = [json.loads(line) for line in open(named["invocation_log_path"])]
    second["commands_digest"], second["started_at"] = first["commands_digest"], first["started_at"] + 1
    with open(named["invocation_log_path"], "w") as out:
        for row in (first, second):
            out.write(json.dumps({k: v for k, v in row.items() if k != "started_monotonic"}) + "\n")
    report = tracer.load_and_summarize(trace, **named)
    assert {el: (b["metrics"]["hits"], b["metrics_reason"]) for el, b in report["recc"].items()} == {"a.bst": (9, None)}
    assert report["by_element"] == {"a.bst": 29}


def test_a_reused_pid_with_no_file_says_what_its_own_sandbox_sent_the_metrics_to(tmp_path):
    trace, named = _collision(tmp_path)
    rows = [json.loads(line) for line in open(named["invocation_log_path"])]
    with open(named["invocation_log_path"], "w") as out:
        for row in rows:
            out.write(json.dumps({**row, "recc_metrics": "udp", "recc_nonce": ""}) + "\n")
    recc = tracer.load_and_summarize(trace, **named)["recc"]
    assert {el: block["metrics_reason"] for el, block in recc.items()} == {"a.bst": "udp", "b.bst": "udp"}


def test_a_reused_pid_without_plane_1_answers_by_the_elements_its_own_records_carry(tmp_path):
    trace, named = _collision(tmp_path, tags=("a.bst", "b.bst"))
    report = tracer.load_and_summarize(trace, invocation_log_path=named["invocation_log_path"])
    assert {el: block["metrics"]["hits"] for el, block in report["recc"].items()} == {"a.bst": 3, "b.bst": 6}


def _rewritten(named, *changes):
    rows = [json.loads(line) for line in open(named["invocation_log_path"])]
    with open(named["invocation_log_path"], "w") as out:
        out.writelines(json.dumps({**row, **change}) + "\n" for row, change in zip(rows, changes, strict=True))


def test_a_reused_pid_is_named_by_its_rows_project_where_its_commands_are_not_known(tmp_path):
    trace, named = _collision(tmp_path, tags=("a.bst", "b.bst"))
    own = {"commands_digest": None}
    _rewritten(named, {**own, "project": "sub"}, {**own, "project": "top"})
    report = tracer.load_and_summarize(trace, **named, element_projects={"j.bst:a.bst": "sub", "b.bst": "top"})
    assert {el: (b["metrics"] or {}).get("hits") for el, b in report["recc"].items()} == {"j.bst:a.bst": 3, "b.bst": 6}


def test_a_reused_pid_is_never_named_by_its_timing(tmp_path):
    """Here the first row starts inside a.bst's span alone, and names nothing: the pid's duration is both sandboxes'."""
    trace, named = _collision(tmp_path)
    _rewritten(named, {"commands_digest": None}, {"commands_digest": None})
    log = named["plane1_log_path"]
    lines = open(log).read().splitlines(True)
    with open(log, "w") as out:
        out.writelines(re.sub("10:00:0.", "10:00:19", line) if "[build:b.bst]" in line else line for line in lines)
    first = json.loads(open(named["invocation_log_path"]).readline())
    assert tracer.correlate_invocations([first], tracer.build_spans_from_wrapped_log(log))["resolved"] == {"7": "a.bst"}
    report = tracer.load_and_summarize(trace, **named)
    assert report["recc_metrics_unattributed"]["hits"] == 9 and set(report["recc"]) == {"unknown"}


# UX-1974, UX-1980


def test_a_sidecar_the_directory_will_not_let_go_is_emptied(tmp_path, monkeypatch):
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1")
    recc_cost.write_sidecar(_files(tmp_path, n7_1=HIT * 5), inv, tracer.regular_file)
    monkeypatch.setattr(recc_cost.os, "unlink", lambda path: (_ for _ in ()).throw(PermissionError(path)))
    recc_cost.forget_sidecar(inv)
    assert recc_cost.read_sidecar(inv) == []


def test_an_interrupt_in_the_sidecars_rename_leaves_no_tmp(tmp_path, monkeypatch):
    inv, made = _invocation(tmp_path), _files(tmp_path, n7_1=HIT)
    monkeypatch.setattr(recc_cost.os, "replace", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        recc_cost.write_sidecar(made, inv, tracer.regular_file)
    assert not os.path.exists(recc_cost.sidecar_path(inv) + ".tmp")


def test_a_failed_sidecar_write_leaves_neither_the_last_captures_counters_nor_a_tmp(tmp_path):
    inv, old = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1"), _files(tmp_path, n7_1=HIT * 5)
    side = recc_cost.sidecar_path(inv)
    recc_cost.write_sidecar(old, inv, tracer.regular_file)
    assert os.path.exists(side)
    os.symlink("/dev/full", side + ".tmp")
    tracer._copy_invocation_log(old, shutil.copy(inv, tmp_path / "bound.jsonl"), inv)
    assert not os.path.exists(side) and not os.path.lexists(side + ".tmp")
    block = _report(tmp_path, _hit(100, 1), inv)["recc"][EL]
    assert (block["metrics"], block["metrics_reason"]) == (None, "missing")


def test_a_copy_that_raises_leaves_no_sidecar_of_the_last_capture(tmp_path):
    old, target = _files(tmp_path, n7_1=HIT), tmp_path / "inv.jsonl"
    target.mkdir()
    recc_cost.write_sidecar(old, str(target), tracer.regular_file)
    with pytest.raises(OSError):
        tracer._copy_invocation_log(old, _invocation(tmp_path), str(target))
    assert not os.path.exists(recc_cost.sidecar_path(str(target)))


# UX-1976


@pytest.mark.parametrize(
    "line",
    (
        '{"nonce": "x-1", "hits": "7"}',
        '{"nonce": ["x"], "hits": 1}',
        '{"nonce": "x-1", "hits": 1e400}',
        '{"nonce": "x-1", "hits": true}',
        '{"nonce": "x-1", "hits": -1}',
        "[" * 100_000,
        "[1]",
        '{"nonce": "x-1", "hi',
    ),
)
def test_a_foreign_sidecar_row_is_counted_and_the_report_stays_whole(tmp_path, line):
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1")
    recc_cost.write_sidecar(_files(tmp_path, n7_1=HIT), inv, tracer.regular_file)
    whole = dict.fromkeys(("misses", "execute_local", "execute_remote", "compiler_deps_ms", "unparsed_lines"), 0)
    if line.endswith("}"):
        line = json.dumps({**whole, **json.loads(line)})
    with open(recc_cost.sidecar_path(inv), "a") as side:
        side.write(line + "\n")
    report = _report(tmp_path, _hit(100, 1), inv)
    assert report["recc"][EL]["metrics"]["hits"] == 1
    assert report["recc_metrics_unattributed"] == {**whole, "hits": 0, "unparsed_lines": 1}


@pytest.mark.parametrize("make", (os.mkdir, os.mkfifo))
def test_what_is_no_file_in_the_sidecars_place_is_no_row(tmp_path, make):
    make(recc_cost.sidecar_path(str(tmp_path / "inv.jsonl")))
    assert recc_cost.read_sidecar(str(tmp_path / "inv.jsonl")) == []


def test_the_shims_own_row_is_read_whole(tmp_path):
    log = str(tmp_path / "rows.jsonl")
    fields = {"project": "p", "commands_digest": "d", "recc_metrics": "file", "recc_nonce": "7-1", "recc_keys": "A,B"}
    assert bwrap_shim.record_invocation(log, 7, EL, True, **fields)
    [row], unreadable = tracer.read_sandbox_rows(log)
    assert (row, unreadable) == (json.loads(open(log).read()), 0) and row["started_monotonic"] > 0


@pytest.mark.parametrize("bad", (["x"], {}, "x", True, 1e999, 10**400, None))
def test_a_sandbox_that_writes_its_own_invocation_rows_ends_no_report(tmp_path, bad):
    _log_path, logs, _spans, _rows = overlap._capture(tmp_path)
    fields = (
        "invocation_id",
        "started_at",
        "started_monotonic",
        "project",
        "dir_tag",
        "commands_digest",
        "spine_traced",
        "leavers_read",
    )
    fields += ("recc_nonce", "recc_metrics", "recc_keys")
    good = {"invocation_id": 7, "started_at": 1.0, "started_monotonic": 0.5, "dir_tag": EL}
    inv = tmp_path / "rows.jsonl"
    rows = [good, good, *({**good, field: bad} for field in fields)]
    inv.write_text("".join(json.dumps(row) + "\n" for row in rows) + "[" * 100_000 + "\n")
    plane1 = {"plane1_log_path": _log_path, "element_logs_dir": logs, "element_projects": {EL: "p"}}
    report = _report(tmp_path, _hit(100, 1), str(inv), **plane1)
    assert report["recc"][EL]["invocations"] == 1 and report["unreadable"]["invocation_rows"] == 1
    assert tracer.needs_element_projects(str(inv), str(tmp_path)) in (True, False)


@pytest.mark.parametrize("line", ('{"invocation_id": 1, "dir_tag": ["x"]}', "[" * 100_000))
def test_a_row_a_sandbox_wrote_names_no_root_for_the_live_cpu_sampler(tmp_path, line):
    log = tmp_path / "rows.jsonl"
    log.write_text(line + "\n" + json.dumps({"invocation_id": 7, "dir_tag": EL}) + "\n")
    roots, _offset = follow_sandbox_roots(str(log), 0, "invocation_id", "dir_tag", unnamed="unknown")
    assert roots == {7: EL}


# UX-1987

BASE = ["--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]


def _bwrap():
    found = shutil.which("bwrap")
    if found is None or subprocess.run([found, *BASE, "true"], capture_output=True).returncode:
        pytest.skip("this host has no bwrap that runs")
    return found


def test_no_sandbox_reaches_anothers_metrics_file_and_a_build_may_remove_its_own(tmp_path):
    """The swap brk400b measured with real recc: a sandbox links its path to the other's, then appends. And `rm`, `mv`
    and `sed -i` on the build's own `$RECC_METRICS_FILE` pass, as they do on the path the build named."""
    real, bind, made = _bwrap(), tmp_path / "bind", tmp_path / "recc"
    bind.mkdir()
    made.mkdir()
    env = ["--setenv", "RECC_ENABLE_METRICS", "1", "--setenv", "RECC_METRICS_FILE", "/build/m"]
    plans = [
        bwrap_shim._probe_redirect(bwrap_shim.recc_metrics_plan(env, "/tmp/.t", pid, str(made)))[0] for pid in (1, 2, 3)
    ]
    other = plans[1]["nonce"]
    swap = f"""find /tmp -name recc.statsd | grep -v '^/tmp/.t-recc/recc.statsd$'; find /tmp -name '{other}'
        ln -sf ../{other}/recc.statsd "$RECC_METRICS_FILE"
        (printf %s '{HIT}' >> "$RECC_METRICS_FILE") 2>/dev/null; ls /tmp/.t"""
    own = f"""set -e; f=$RECC_METRICS_FILE; printf %s '{MISS}' >> "$f"; sed -i s/x/x/ "$f"; mv "$f" "$f.1"
        mv "$f.1" "$f"; ls /tmp/.t"""
    gone = """set -e; rm "$RECC_METRICS_FILE"; ls /tmp/.t"""
    for plan, script in zip(plans, (swap, own, gone), strict=True):
        argv = bwrap_shim.build_shim_argv(
            real, [*BASE, *env, "sh", "-c", script], str(bind), "/tmp/.t", "/nonexistent.so", "/tmp/.t/trace.log",
            recc_metrics_file=plan["file"],
        )  # fmt: skip
        done = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        assert (done.returncode, done.stdout) == (0, ""), done
    assert list(bind.iterdir()) == []
    inv = _invocation(tmp_path)
    recc_cost.write_sidecar(str(made), inv, tracer.regular_file)
    rows = {row["nonce"]: (row["hits"], row["misses"]) for row in recc_cost.read_sidecar(inv)}
    assert rows == {other: (0, 1)}


def test_the_capture_reads_the_directory_it_told_the_shim_and_that_is_outside_the_bind(tmp_path, monkeypatch):
    told, read, spawn = {}, [], subprocess.Popen

    def bst(cmd, cwd=None, env=None, **kwargs):
        if not kwargs.get("start_new_session"):
            return spawn(cmd, cwd=cwd, env=env, **kwargs)
        told.update(env)
        return type("P", (), {"wait": lambda self: 0})()

    (tmp_path / "proj").mkdir()
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda _dir: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "write_bwrap_shim", lambda into: os.path.join(into, "bwrap"))
    monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda _path: None)
    monkeypatch.setattr(tracer.subprocess, "Popen", bst)
    monkeypatch.setattr(tracer, "_copy_invocation_log", lambda made, *_: read.append(made))
    tracer.run_traced_build(
        str(tmp_path / "proj"), ["bst", "build", "a.bst"], str(tmp_path / "raw.log"),
        invocation_log_path=str(tmp_path / "inv.jsonl"), recc_metrics="redirect",
    )  # fmt: skip
    assert read == [told["BST_TRACE_RECC_METRICS"]]
    assert os.path.relpath(read[0], told["BST_TRACE_BIND_SRC"]).startswith("..")


# UX-1988


def _thirty(tmp_path, text, extra=()):
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1")
    recc_cost.write_sidecar(_files(tmp_path, n7_1=text), inv, tracer.regular_file)
    procs = [proc for n in range(30) for proc in _hit(100 + 10 * n, 1 + n)]
    return _report(tmp_path, [*procs, *extra], inv)


def test_a_file_a_full_disk_cut_reads_partial_with_no_hit_rate_and_its_blocks_beside_it(tmp_path):
    report = _thirty(tmp_path, HIT * 21 + "recc.action_ca")
    block = report["recc"][EL]
    assert (block["metrics"], block["metrics_reason"], block["avoided_cpu_us"]) == (None, "partial", None)
    partial = block["metrics_partial"]
    assert (partial["hits"], partial["blocks"], partial["invocations"], partial["unparsed_lines"]) == (21, 21, 30, 1)
    [finding] = findings._recc_compiled_elsewhere_finding(report)
    assert "cut short" in "".join(finding["detail"])
    assert recc_arms._counters(report) is None
    assert any("partial" in problem for problem in recc_arms.check("recc-warm", report))


def test_a_whole_file_is_counts_beside_links_killed_and_childless_invocations(tmp_path):
    """recc 1.4.7 writes one block for each command it ran: a link and a probe with no header too, but none when it was
    killed, asked its own `--version`, or named a compiler that is not there."""
    extra = [
        (900, 2, 40.0, 40.5, "/usr/bin/recc gcc a.o -o a", 0.01),
        (901, 900, 40.1, 40.4, "/usr/bin/gcc a.o -o a", 0.01),
        (910, 2, 41.0, None, "/usr/bin/recc gcc -c z.c -o z.o", 0.01),
        (911, 910, 41.1, 41.2, "/usr/bin/gcc -c z.c", 0.01),
        (920, 2, 42.0, 42.1, "/usr/bin/recc --version", 0.01),
    ]
    block = _thirty(tmp_path, HIT * 30 + LINK, extra)["recc"][EL]
    assert (block["metrics"]["hits"], block["metrics_reason"], block["invocations"]) == (30, None, 33)
    assert "blocks" not in block["metrics"] and "metrics_partial" not in block


@pytest.mark.parametrize(("status", "due"), (("0", 1), ("1", 1), (None, 1), ("signal:9", 0)))
def test_a_recc_a_signal_ended_owes_no_block(status, due):
    cost, base = recc_cost.ReccCost(), {"element": EL, "invocation": "7", "end_ts": 2.0}
    cost.add({**base, "pid": 5, "ppid": 2, "start_ts": 1.0, "cmd": "recc gcc -c a.c", "exit_status": status})
    cost.add({**base, "pid": 6, "ppid": 5, "start_ts": 1.1, "cmd": "gcc -c a.c"})
    assert cost.stats()[EL]["blocks_due"] == due


@pytest.mark.parametrize("before", ("mkdir -p o", "gcc --version", "/usr/bin/recc gcc -c b.c"))
@pytest.mark.parametrize("src", ("hook", "spine", "both"))
def test_what_a_shell_ran_before_it_execd_the_recc_is_no_run_of_it(tmp_path, before, src):
    """`bash -c 'mkdir -p o; recc ./gen.sh'`: bash execs its last command, so mkdir is a child of the recc's pid."""
    lines = []
    for by in ("hook", "spine") if src == "both" else (src,):
        for ts, event, pid, ppid, cmd in (
            (1.0, "START", 5, 2, "/bin/bash -c x"),
            (1.1, "START", 6, 5, before),
            (1.2, "END", 6, 5, before),
            (1.3, "START", 5, 2, "/usr/bin/recc ./gen.sh"),
            (1.4, "START", 7, 5, "/bin/sh ./gen.sh"),
            (1.5, "END", 7, 5, "/bin/sh ./gen.sh"),
            (1.6, "END", 5, 2, "/usr/bin/recc ./gen.sh"),
        ):
            used = " utime=0.01 stime=0.0" if event == "END" else ""
            head = f"{event} pid={pid} ppid={ppid} ts={ts} element={EL} inv=7 src={by} argv=whole"
            lines.append(f"{head}{used} cmd={cmd}\n")
    log = tmp_path / "trace.log"
    log.write_text("".join(lines))
    whole, by_shard = recc_cost.ReccCost(start_order=True), recc_cost.ReccCost()
    records = tracer.load_records(str(log))
    for record in records:
        whole.add(record)
    for record in reversed(records):
        by_shard.add(record)
    entry = whole.stats()[EL]
    assert entry == by_shard.stats()[EL] and recc_cost.invariant_holds(entry)
    recc_before = before.startswith("/usr/bin/recc")
    assert (entry["passthrough"], entry["blocks_due"], entry["invocations"]) == (1, 1, 1 + recc_before)


def test_a_file_read_to_its_bound_is_not_judged_short(tmp_path, monkeypatch):
    monkeypatch.setattr(recc_cost, "MAX_STATSD_CHARS", 21 * len(HIT))
    block = _thirty(tmp_path, HIT * 30)["recc"][EL]
    assert block["metrics"]["hits"] == 21 and "disagree" in block["metrics_reason"]


def test_a_recc_that_writes_neither_block_metric_is_not_judged_short(tmp_path):
    assert _thirty(tmp_path, HIT.replace(SIZE, "") * 21)["recc"][EL]["metrics"]["hits"] == 21


def test_a_sidecar_older_than_its_blocks_is_not_judged_short(tmp_path):
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1")
    recc_cost.write_sidecar(_files(tmp_path, n7_1=HIT), inv, tracer.regular_file)
    [row] = recc_cost.read_sidecar(inv)
    del row["blocks"]
    with open(recc_cost.sidecar_path(inv), "w") as side:
        side.write(json.dumps(row))
    report = _report(tmp_path, [*_hit(100, 1), *_hit(110, 2)], inv)
    assert report["recc"][EL]["metrics"]["hits"] == 1


def test_a_sandbox_that_only_linked_reads_zeros_not_missing(tmp_path):
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1")
    recc_cost.write_sidecar(_files(tmp_path, n7_1=LINK), inv, tracer.regular_file)
    link = [(900, 2, 1.0, 1.5, "/usr/bin/recc gcc a.o -o a", 0.01), (901, 900, 1.1, 1.4, "/usr/bin/gcc a.o -o a", 0.01)]
    block = _report(tmp_path, link, inv)["recc"][EL]
    assert (block["metrics"]["hits"], block["metrics_reason"]) == (0, None)


def test_a_file_cut_in_its_first_block_is_partial_though_it_holds_no_block(tmp_path):
    block = _thirty(tmp_path, "recc.action_cache_hit:1|c\nrecc.input_si")["recc"][EL]
    assert (block["metrics"], block["metrics_reason"], block["metrics_partial"]["blocks"]) == (None, "partial", 0)


@pytest.mark.parametrize(
    ("outer", "blocks", "reason"),
    (("/usr/bin/recc", 1, "partial"), ("/usr/bin/recc", 2, None), ("sh /x/recc", 1, None)),
)
def test_a_recc_that_runs_a_recc_is_due_a_block_of_each_and_a_script_named_recc_is_not(tmp_path, outer, blocks, reason):
    """Measured: `recc recc gcc -c a.c` writes two; a script `recc` that execs the real one writes the inner's alone."""
    inv, inner = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1"), _hit(100, 1)
    text = HIT + LINK.splitlines(True)[0] * (blocks - 1)
    recc_cost.write_sidecar(_files(tmp_path, n7_1=text), inv, tracer.regular_file)
    procs = [(90, 2, 0.9, 1.6, f"{outer} recc gcc -c a.c -o a.o", 0.01), (100, 90, *inner[0][2:]), *inner[1:]]
    assert _report(tmp_path, procs, inv)["recc"][EL]["metrics_reason"] == reason
