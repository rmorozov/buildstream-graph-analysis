"""UX-1808: recc's tree and its metrics file are read per element, and each attack's input is one case here.

The tree half is `tools/native_trace/recc_cost.py`; the metrics half is the statsd file the shim redirects into
the bind dir. Real hook logs of recc 1.4.7 are in `tests/fixtures/recc_logs/` (`t1` a miss, `t2` an argv cut at
8 KB, `t3` a link, a `-E`, a `-M` and a CMake `-MD -MF` compile, `t5` three hits, `reuse` a reused pid; each `.trace` is a raw trace log).
"""

import json
import os
import pathlib

import pytest

from tools import bst_native_build_tracer as tracer
from tools.native_trace import bwrap_shim, recc_cost

LOGS = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "recc_logs"
CC1 = "/usr/libexec/gcc/x86_64-linux-gnu/13/cc1"
EL = "e1.bst"
BLOCK_HIT = (
    "recc.action_cache_hit:1|c\nrecc.input_size_bytes:531|c\nrecc.compiler_deps:9|ms\nrecc.download_blobs:1|ms\n"
    "digest.buildbox_thread_pool_queue_size:0|g\n"
)
BLOCK_MISS = (
    "recc.action_cache_miss:1|c\nrecc.input_size_bytes:531|c\nrecc.compiler_deps:90|ms\n"
    "recc.execute_local_with_action_result:104|ms\ndigest.buildbox_thread_pool_queue_size:0|g\n"
)
BLOCK_REMOTE = (
    "recc.action_cache_miss:1|c\nrecc.input_size_bytes:531|c\nrecc.compiler_deps:68|ms\n"
    "recc.execute_remote_with_action_result:68|ms\n"
)


def _log(tmp_path, procs, name="plane2.log"):
    """`procs`: `(pid, ppid, start, end or None, cmd, cpu s)` in sandbox `7` of `EL`; an END only when `end` is set."""
    events = []
    for pid, ppid, start, end, cmd, cpu in procs:
        head = f"pid={pid} ppid={ppid} ts={{:.6f}} element={EL} inv=7 argv=whole"
        events.append((start, f"START {head.format(start)} cmd={cmd}"))
        if end is not None:
            events.append((end, f"END {head.format(end)} utime={cpu} stime=0.0 cmd={cmd}"))
    path = tmp_path / name
    path.write_text("".join(line + "\n" for _, line in sorted(events, key=lambda e: e[0])))
    return str(path)


def _invocation(tmp_path, **fields):
    path = tmp_path / "invocations.jsonl"
    path.write_text(json.dumps({"invocation_id": 7, "started_at": 1.0, "dir_tag": EL, **fields}) + "\n")
    return str(path)


def _statsd(tmp_path, nonce, text):
    bind = tmp_path / "bind"
    bind.mkdir(exist_ok=True)
    (bind / nonce).mkdir(exist_ok=True)
    (bind / nonce / "recc.statsd").write_text(text)
    return str(bind)


def _hit(pid, at, deps_cpu=0.004):
    return [
        (pid, 2, at, at + 0.5, "/usr/bin/recc gcc -c a.c -o a.o", 0.05),
        (pid + 1, pid, at + 0.1, at + 0.2, "/usr/bin/gcc -c a.c -M", 0.002),
        (pid + 2, pid + 1, at + 0.12, at + 0.19, f"{CC1} -E -quiet -M a.c", deps_cpu),
    ]


def _miss(pid, at):
    return [
        *_hit(pid, at),
        (pid + 3, pid, at + 0.25, at + 0.45, "/usr/bin/gcc -c a.c -o a.o", 0.002),
        (pid + 4, pid + 3, at + 0.26, at + 0.4, f"{CC1} -quiet a.c -o /tmp/x.s", 0.010),
        (pid + 5, pid + 3, at + 0.41, at + 0.44, "as --64 -o a.o /tmp/x.s", 0.003),
    ]


def _recc(path):
    return tracer.summarize(tracer.load_records(str(path)))["recc"]


def _folded(procs, tmp_path, **fields):
    log = _log(tmp_path, procs)
    return tracer.load_and_summarize(log, invocation_log_path=_invocation(tmp_path, **fields) if fields else None)


def test_three_hits_and_a_miss_read_their_counters_and_the_cpu_the_hits_avoided(tmp_path):
    procs = _hit(100, 1) + _hit(200, 3) + _hit(300, 5) + _miss(400, 7)
    bind = _statsd(tmp_path, "7-99", BLOCK_HIT * 3 + BLOCK_MISS)
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-99")
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    report = tracer.load_and_summarize(_log(tmp_path, procs), invocation_log_path=inv)
    block = report["recc"][EL]
    assert (block["metrics"]["hits"], block["metrics"]["misses"], block["metrics"]["execute_local"]) == (3, 1, 1)
    assert block["metrics"]["unparsed_lines"] == 0 and block["metrics_reason"] is None
    assert (block["invocations"], block["deps_runs"], block["compile_runs"], block["m_only"]) == (4, 4, 1, 3)
    assert block["deps_cpu_us"] > 0 and block["compile_cpu_us"] == 15000
    assert block["avoided_cpu_us"] == 3 * 15000
    assert block["recc_cpu_us"] == 4 * 50000 and block["passthrough"] == 0


def test_recc_absent_has_no_block_and_unread_metrics_leave_only_the_tree_half(tmp_path):
    plain = [(10, 2, 1, 2, "/usr/bin/gcc -c b.c -M", 0.01), (11, 10, 1.1, 1.5, f"{CC1} -E -M b.c", 0.01)]
    assert "recc" not in tracer.load_and_summarize(_log(tmp_path, plain))
    block = tracer.load_and_summarize(_log(tmp_path, _miss(100, 1)))["recc"][EL]
    assert block["metrics"] is None and block["metrics_reason"] == "not-collected"
    assert block["avoided_cpu_us"] is None
    assert block["deps_runs"] == 1 and block["compile_runs"] == 1


def test_a_gcc_dash_m_without_a_recc_parent_is_not_a_deps_run(tmp_path):
    procs = [(10, 2, 1, 2, "/usr/bin/gcc -c b.c -M", 0.01), (11, 10, 1.1, 1.5, f"{CC1} -E -M b.c", 0.02)]
    report = tracer.load_and_summarize(_log(tmp_path, procs + _hit(100, 5)))
    assert report["recc"][EL]["invocations"] == 1 and report["recc"][EL]["deps_cpu_us"] == 6000


def test_a_cmake_md_mf_compile_keeps_its_deps_run_and_its_compile_run():
    block = _recc(LOGS / "t3.trace")[EL]
    assert (block["deps_runs"], block["compile_runs"], block["m_only"]) == (2, 1, 1)


def test_the_acceptance_mutation_target_a_compile_is_not_every_child():
    assert _recc(LOGS / "t5.trace")[EL]["compile_runs"] == 0  # three hits: no compile run among their children


def test_recc_behind_the_nix_loader_is_found_in_the_real_log():
    """Attack 2: the fused record's binary is `ld-linux-x86-64.so.2 --library-path .. --argv0 recc .../recc gcc`."""
    block = _recc(LOGS / "t1.trace")[EL]
    assert block["invocations"] == 1 and block["recc_cpu_us"] == 57813
    assert (block["deps_runs"], block["compile_runs"]) == (1, 1)
    assert block["compile_cpu_us"] == 2310 + 13855 + 2817 and block["deps_cpu_us"] == 3104 + 4561


def test_the_loader_is_unwrapped_for_each_of_its_options():
    base = ["/lib/ld-linux-x86-64.so.2"]
    assert recc_cost.is_recc([*base, "--library-path", "/a:/b", "--argv0", "recc", "/x/bin/recc", "gcc"])
    assert recc_cost.is_recc([*base, "--preload", "/p.so", "--audit", "/a.so", "--inhibit-cache", "/x/recc", "cc"])
    assert recc_cost.is_recc(["/bin/sh", "/tmp/stage/recc", "gcc", "-c", "a.c"])
    assert recc_cost.is_recc([*base, "--glibc-hwcaps-mask", "x86-64-v3", "--argv0", "recc", "/x/recc", "cc"])
    assert recc_cost.is_recc([*base, "--argv0", "recc", "--library-path", "/a:/b/very/lo"])  # cut inside the options
    assert not recc_cost.is_recc([*base, "--library-path", "/a", "/bin/true"])
    assert not recc_cost.is_recc(["/usr/bin/gcc", "-c", "recc.c"])


def test_a_link_and_a_dash_e_under_recc_are_passthrough_not_compile_runs():
    """Attack 3: `recc gcc m.c -o prog` is one child with no deps run; its CPU is its own and not `execute_local`."""
    block = _recc(LOGS / "t3.trace")[EL]
    assert block["invocations"] == 4 and block["passthrough"] == 2
    assert block["passthrough_cpu_us"] == 2807 + 10350 + 3012 + 1373 + 15701 + 2756 + 4746
    assert block["compile_runs"] == 1 and block["compile_cpu_us"] == 3014 + 9847 + 2479


def test_three_hits_in_the_real_log_are_three_deps_only_invocations():
    block = _recc(LOGS / "t5.trace")[EL]
    assert (block["invocations"], block["deps_runs"], block["m_only"], block["compile_runs"]) == (3, 3, 3, 0)


def test_an_argv_cut_before_the_dash_m_still_reads_a_deps_run_from_cc1s_dash_e():
    """Attack 5: the 18 KB `-I` list cut every driver line, `-M` gone; cc1's first word `-E` survived."""
    block = _recc(LOGS / "t2.trace")[EL]
    assert (block["deps_runs"], block["compile_runs"]) == (1, 1)
    assert block["deps_cpu_us"] == 6460 + 7391


def test_a_reused_pid_keeps_the_fused_recc_out_of_a_foreign_shells_children():
    """Attack 4, the breaker's 7-line log: pid 50 is a killed recc then `sh`; the pairer fuses them into `sh`."""
    report = tracer.summarize(tracer.load_records(str(LOGS / "reuse.trace")))
    assert "recc" not in report
    stats = recc_cost.ReccCost()
    for record in tracer.load_records(str(LOGS / "reuse.trace")):
        stats.add(record)
    assert all(recc_cost.invariant_holds(entry) for entry in stats.stats().values())


def test_an_open_recc_ends_at_its_pids_next_start_so_a_later_holders_child_is_outside(tmp_path):
    procs = [
        (50, 2, 1, None, "/usr/bin/recc gcc -c a.c", 0.0),
        (51, 50, 2, 3, "/usr/bin/gcc -c a.c -M", 0.01),
        (50, 9, 100, None, "/bin/sh -c gcc", 0.0),
        (60, 50, 101, 102, "/usr/bin/gcc -c z.c", 0.02),
    ]
    stats = recc_cost.ReccCost()
    for record in tracer.load_records(_log(tmp_path, procs)):
        stats.add(record)
    entry = stats.stats()[EL]
    assert entry["invocations"] == 1 and entry["outside_cpu_us"] == 20000 and recc_cost.invariant_holds(entry)


def test_an_odd_named_driver_and_a_shell_shim_are_each_a_run(tmp_path):
    """Attack 11: CMake hands recc `/usr/bin/cc`, projects `c++`, and `toolchain_params` is an `sh` shim."""
    shim = [
        (100, 2, 1, 2, "/usr/bin/recc /opt/toolchain_params g++ -c a.cc", 0.05),
        (101, 100, 1.1, 1.9, "/opt/bin/toolchain_params g++ -c a.cc", 0.001),
        (102, 101, 1.2, 1.8, "/usr/bin/x86_64-linux-gnu-g++-13 -c a.cc", 0.001),
        (103, 102, 1.3, 1.7, "/usr/libexec/gcc/x86_64-linux-gnu/13/cc1plus -quiet a.cc", 0.02),
    ]
    entry = recc_cost.ReccCost()
    for record in tracer.load_records(_log(tmp_path, shim)):
        entry.add(record)
    stats = entry.stats()[EL]
    assert stats["neither"] == 1 and stats["passthrough_cpu_us"] == 22000 and recc_cost.invariant_holds(stats)


def test_a_conftest_link_under_cc_is_a_passthrough_not_a_miss(tmp_path):
    procs = [
        (100, 2, 1, 2, "/usr/bin/recc gcc conftest.c -o conftest", 0.04),
        (101, 100, 1.1, 1.9, "/usr/bin/gcc conftest.c -o conftest", 0.001),
        (102, 101, 1.2, 1.5, f"{CC1} -quiet conftest.c -o /tmp/c.s", 0.01),
    ]
    block = tracer.load_and_summarize(_log(tmp_path, procs))["recc"][EL]
    assert (block["passthrough"], block["compile_runs"], block["deps_runs"]) == (1, 0, 0)


def test_the_metrics_file_is_redirected_only_where_the_sandbox_already_names_one():
    """Attack 1: never add a destination; UDP beside a file exits recc with 100."""
    env = ["--setenv", "RECC_ENABLE_METRICS", "1"]
    plan = bwrap_shim.recc_metrics_plan([*env, "--setenv", "RECC_METRICS_FILE", "/x/m"], "/tmp/.bst", 77, "/run/recc")
    assert plan["mode"] == "file" and plan["file"] == (
        f"/run/recc/{plan['nonce']}/recc.statsd",
        "/tmp/.bst-recc/recc.statsd",
    )
    assert plan["keys"] == "RECC_ENABLE_METRICS,RECC_METRICS_FILE"
    udp = [*env, "--setenv", "RECC_METRICS_FILE", "/x/m", "--setenv", "RECC_METRICS_UDP_SERVER", "127.0.0.1:8125"]
    assert bwrap_shim.recc_metrics_plan(udp, "/tmp/.bst", 77, "/run/recc")["file"] is None
    assert bwrap_shim.recc_metrics_plan(udp, "/tmp/.bst", 77, "/run/recc")["mode"] == "udp"
    stderr = bwrap_shim.recc_metrics_plan(env, "/tmp/.bst", 77, "/run/recc")
    assert stderr["mode"] == "stderr" and stderr["file"] is None
    off = bwrap_shim.recc_metrics_plan(["--setenv", "RECC_METRICS_FILE", "/x/m"], "/tmp/.bst", 77, "/run/recc")
    assert off["mode"] == "off" and off["file"] is None
    assert bwrap_shim.recc_metrics_plan(["--setenv", "PATH", "/bin"], "/tmp/.bst", 77, "/run/recc") == {
        "mode": None, "nonce": None, "file": None, "keys": None
    }  # fmt: skip


def test_the_injected_setenv_comes_after_buildstreams_so_the_capture_path_wins():
    opts = ["--setenv", "RECC_ENABLE_METRICS", "1", "--setenv", "RECC_METRICS_FILE", "/x/m", "/bin/sh", "-c", "true"]
    plan = bwrap_shim.recc_metrics_plan(opts[:6], "/tmp/.bst", 5, "/run/recc")
    argv = bwrap_shim.build_shim_argv(
        "/usr/bin/bwrap", opts, "/tmp/b", "/tmp/.bst", "/tmp/hook.so", "/tmp/.bst/trace.log",
        recc_metrics_file=plan["file"],
    )  # fmt: skip
    last = [i for i, word in enumerate(argv) if word == "RECC_METRICS_FILE"][-1]
    assert argv[last + 1] == plan["file"][1] and argv.index("/bin/sh") > last
    assert argv[last - 4 : last - 1] == ["--bind", *(os.path.dirname(path) for path in plan["file"])]
    bare = bwrap_shim.build_shim_argv("/usr/bin/bwrap", opts[:4] + opts[6:], "/tmp/b", "/tmp/.bst", "/h.so", "/l")
    assert "RECC_METRICS_FILE" not in bare


def test_two_sandboxes_with_one_shim_pid_name_two_files():
    first = bwrap_shim.recc_metrics_plan(
        ["--setenv", "RECC_ENABLE_METRICS", "1", "--setenv", "RECC_METRICS_FILE", "m"], "/b", 9, "/run/recc"
    )
    second = bwrap_shim.recc_metrics_plan(
        ["--setenv", "RECC_ENABLE_METRICS", "1", "--setenv", "RECC_METRICS_FILE", "m"], "/b", 9, "/run/recc"
    )
    assert first["file"] != second["file"] and first["nonce"].startswith("9-")


def test_a_files_attribution_is_its_nonce_not_the_shim_pid(tmp_path):
    """Attack 6: two rows may share an `invocation_id`; the file belongs to the row whose nonce it carries."""
    procs = _hit(100, 1)
    bind = _statsd(tmp_path, "7-222", BLOCK_HIT)
    _statsd(tmp_path, "7-111", BLOCK_MISS * 2)
    inv = tmp_path / "invocations.jsonl"
    inv.write_text(json.dumps({"invocation_id": 7, "recc_metrics": "file", "recc_nonce": "7-222"}) + "\n")
    recc_cost.write_sidecar(bind, str(inv), tracer.regular_file)
    report = tracer.load_and_summarize(_log(tmp_path, procs), invocation_log_path=str(inv))
    assert report["recc"][EL]["metrics"]["hits"] == 1 and report["recc"][EL]["metrics"]["misses"] == 0
    assert report["recc_metrics_unattributed"]["misses"] == 2


def test_a_foreign_file_is_unattributed_and_rewrites_no_elements_reason(tmp_path):
    """Review 9: a file no row claims is published apart; the element whose row asked for one reads `missing`."""
    bind = _statsd(tmp_path, "8-1", BLOCK_HIT)
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1")
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    report = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1)), invocation_log_path=inv)
    assert report["recc"][EL]["metrics"] is None and report["recc"][EL]["metrics_reason"] == "missing"
    assert report["recc_metrics_unattributed"]["hits"] == 1


def test_resolved_overrides_the_fold_s_own_sandbox_element(tmp_path):
    procs = _hit(100, 1)
    cost = recc_cost.ReccCost()
    for record in tracer.load_records(_log(tmp_path, procs)):
        cost.add(record)
    cost.attach(
        [{"invocation_id": 7, "recc_nonce": "7-1", "recc_metrics": "file"}],
        [{"nonce": "7-1", "hits": 1, "misses": 0, "execute_local": 0, "execute_remote": 0, "compiler_deps_ms": 0, "unparsed_lines": 0}],
        {"7": "other.bst"},
    )  # fmt: skip
    blocks = cost.finish()["blocks"]
    assert blocks["other.bst"]["metrics"]["hits"] == 1 and blocks[EL]["metrics"] is None


def test_the_reason_a_metrics_half_is_missing_is_the_sandboxs_mode(tmp_path):
    for fields, reason in (
        ({"recc_metrics": "stderr"}, "stderr"),
        ({"recc_metrics": "udp"}, "udp"),
        ({"recc_metrics": "file"}, "not-collected"),  # the project's own file, left alone
        ({"recc_metrics": "file", "recc_nonce": "7-1"}, "missing"),  # redirected, none arrived
        ({"recc_metrics": "off"}, "off"),
    ):
        report = _folded(_hit(100, 1), tmp_path, **fields)
        assert report["recc"][EL]["metrics_reason"] == reason, fields


def test_a_tagged_statsd_line_counts():
    """Attack 8: `RECC_METRICS_TAG_host=box` writes `recc.action_cache_hit,host=box:1|c`."""
    got = recc_cost.parse_statsd(["recc.action_cache_hit,host=box:1|c\n", "recc.action_cache_miss,a=b,c=d:1|c\n"])
    assert (got["hits"], got["misses"], got["unparsed_lines"]) == (1, 1, 0)


def test_a_cut_block_glued_to_the_next_loses_only_its_torn_line():
    """Attack 9: ENOSPC cut `recc.action_cache_mi` and the next block's first line glued on."""
    got = recc_cost.parse_statsd(["recc.action_cache_hit:1|c\n", "recc.action_cache_mirecc.action_cache_hit:1|c\n"])
    assert (got["hits"], got["misses"], got["unparsed_lines"]) == (2, 0, 1)
    glued = recc_cost.parse_statsd(["recc.action_cache_miss:1|crecc.action_cache_hit:1|c\n"])
    assert (glued["hits"], glued["misses"], glued["unparsed_lines"]) == (1, 1, 0)


def test_a_torn_last_line_is_unparsed_and_a_digest_line_is_not():
    got = recc_cost.parse_statsd(BLOCK_MISS.splitlines(True) + ["recc.compiler_deps:9"])
    assert (got["misses"], got["execute_local"], got["compiler_deps_ms"], got["unparsed_lines"]) == (1, 1, 90, 1)


def test_the_remote_execute_is_read_apart_from_the_local_one():
    got = recc_cost.parse_statsd(BLOCK_REMOTE.splitlines(True))
    assert (got["misses"], got["execute_remote"], got["execute_local"]) == (1, 1, 0)


def test_a_disagreement_between_tree_and_metrics_names_the_recc_keys_in_the_sandbox_env(tmp_path):
    """Attack 12: a hit in the tree (deps only) that the metrics call a miss with no remote execute."""
    bind = _statsd(tmp_path, "7-1", BLOCK_MISS)
    inv = _invocation(
        tmp_path, recc_metrics="file", recc_nonce="7-1", recc_keys="RECC_DEPS_OVERRIDE,RECC_ENABLE_METRICS"
    )
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    block = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1)), invocation_log_path=inv)["recc"][EL]
    assert "disagree" in block["metrics_reason"] and "RECC_DEPS_OVERRIDE" in block["metrics_reason"]
    assert "m_only-hits=1 vs execute_remote=0" in block["metrics_reason"]


def test_a_stale_sidecar_is_removed_when_a_capture_wrote_no_statsd(tmp_path):
    inv = _invocation(tmp_path)
    recc_cost.write_sidecar(_statsd(tmp_path, "7-1", BLOCK_HIT), inv, tracer.regular_file)
    assert os.path.exists(recc_cost.sidecar_path(inv))
    empty = tmp_path / "empty"
    empty.mkdir()
    recc_cost.write_sidecar(str(empty), inv, tracer.regular_file)
    assert not os.path.exists(recc_cost.sidecar_path(inv))


def test_the_record_row_of_a_sandbox_without_recc_is_unchanged(tmp_path):
    log = tmp_path / "inv.jsonl"
    bwrap_shim.record_invocation(str(log), 5, "a.bst", recc_metrics=None, recc_nonce=None, recc_keys=None)
    assert set(json.loads(log.read_text())) == {
        "invocation_id",
        "started_at",
        "started_monotonic",
        "dir_tag",
        "spine_traced",
        "leavers_read",
        "forks_read",
    }


def test_a_report_with_recc_blocks_has_no_disclosure_gaps(tmp_path):
    from bga import disclosure

    bind = _statsd(tmp_path, "7-1", BLOCK_MISS + BLOCK_HIT)
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-1", recc_keys="RECC_ENABLE_METRICS")
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    report = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1) + _miss(200, 3)), invocation_log_path=inv)
    other = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1), "b.log"))
    assert report["recc"][EL]["metrics"] and other["recc"][EL]["metrics"] is None
    recc_cost.write_sidecar(_statsd(tmp_path, "7-1", BLOCK_MISS), inv, tracer.regular_file)
    short = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1) + _miss(200, 3)), invocation_log_path=inv)
    assert short["recc"][EL]["metrics_partial"]
    assert disclosure.gaps("plane2.json", "plane2/v3", [report]) == []
    assert disclosure.gaps("plane2.json", "plane2/v3", [short]) == []
    assert disclosure.gaps("plane2.json", "plane2/v3", [other]) == []


def test_a_compiler_proper_with_dash_m_and_no_dash_e_is_no_deps_run(tmp_path):
    procs = [
        (100, 2, 1, 2, "/usr/bin/recc gcc -c a.c", 0.04),
        (101, 100, 1.1, 1.9, "/usr/bin/gcc -c a.c -o a.o", 0.001),
        (102, 101, 1.2, 1.5, f"{CC1} -quiet -M a.c", 0.01),
    ]
    block = tracer.load_and_summarize(_log(tmp_path, procs))["recc"][EL]
    assert (block["deps_runs"], block["passthrough"]) == (0, 1)


def test_recc_behind_the_loader_with_a_cc_shell_shim_child_reads_hit_and_miss(tmp_path):
    """examples/19's live tree: recc -> `/bin/sh /usr/bin/cc -c unit.c -M` -> gcc -> `cc1 -E ... -M`."""
    loader = "/nix/store/x-glibc/lib/ld-linux-aarch64.so.1 --library-path /a:/b --argv0 recc /nix/store/x/bin/recc cc"

    def invocation(pid, at, compile_run):
        procs = [
            (pid, 2, at, at + 0.9, f"{loader} -c unit.c -o unit.o", 0.05),
            (pid + 1, pid, at + 0.1, at + 0.3, "/bin/sh /usr/bin/cc -c unit.c -M", 0.001),
            (pid + 2, pid + 1, at + 0.11, at + 0.29, "/usr/bin/gcc -c unit.c -M", 0.002),
            (pid + 3, pid + 2, at + 0.12, at + 0.28, f"{CC1} -E -quiet -M unit.c", 0.004),
        ]
        if compile_run:
            procs += [
                (pid + 4, pid, at + 0.4, at + 0.8, "/bin/sh /usr/bin/cc -c unit.c -o unit.o", 0.001),
                (pid + 5, pid + 4, at + 0.41, at + 0.79, "/usr/bin/gcc -c unit.c -o unit.o", 0.002),
                (pid + 6, pid + 5, at + 0.42, at + 0.7, f"{CC1} -quiet unit.c", 0.01),
                (pid + 7, pid + 5, at + 0.71, at + 0.78, "as --64 -o unit.o /tmp/x.s", 0.003),
            ]
        return procs

    block = tracer.load_and_summarize(_log(tmp_path, invocation(100, 1, False) + invocation(200, 3, True)))["recc"][EL]
    assert (block["invocations"], block["deps_runs"], block["compile_runs"], block["m_only"]) == (2, 2, 1, 1)
    assert block["compile_cpu_us"] == 1000 + 2000 + 10000 + 3000 and block["passthrough"] == 0


def test_a_link_or_fifo_in_a_statsd_files_place_is_skipped_not_followed(tmp_path):
    """The directory is the sandbox's: `recc.statsd` may be a link to a host file or a FIFO nobody writes."""
    outside = tmp_path / "host.txt"
    outside.write_text(BLOCK_HIT)
    bind = tmp_path / "bind"
    _statsd(tmp_path, "3-3", BLOCK_MISS)
    (bind / "1-1").mkdir()
    (bind / "1-1" / "recc.statsd").symlink_to(outside)
    (bind / "2-2").mkdir()
    os.mkfifo(bind / "2-2" / "recc.statsd")
    inv = _invocation(tmp_path)
    assert recc_cost.write_sidecar(str(bind), inv, tracer.regular_file) == 1
    assert [row["nonce"] for row in recc_cost.read_sidecar(inv)] == ["3-3"]


def _shim_run(tmp_path, extra_env, metrics_dir=None):
    """The real shim, run against a fake bwrap: the argv it exec'd and the invocation row it wrote."""
    if metrics_dir:
        metrics_dir.mkdir()
    import subprocess
    import sys

    fake = tmp_path / "fake-bwrap"
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(0o755)
    record, rows = tmp_path / "diag.jsonl", tmp_path / "rows.jsonl"
    env = {
        **os.environ,
        "BST_TRACE_REAL_BWRAP": str(fake),
        "BST_TRACE_BIND_SRC": str(tmp_path),
        "BST_TRACE_BIND_DST": "/tmp/.bst-native-trace",
        "BST_TRACE_PRELOAD_SO": "/tmp/.bst-native-trace/hook.so",
        "BST_TRACE_LOG_DST": "/tmp/.bst-native-trace/trace.log",
        "BST_TRACE_DIAGNOSTICS": str(record),
        "BST_TRACE_INVOCATION_LOG": str(rows),
        **extra_env,
    }
    argv = ["--setenv", "RECC_ENABLE_METRICS", "1", "--setenv", "RECC_METRICS_FILE", "/build/recc.statsd", "/bin/true"]
    shim = tracer.write_bwrap_shim(str(tmp_path))
    done = subprocess.run([sys.executable, shim, *argv], capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 0, done.stderr
    [entry] = tracer.read_capture_diagnostics(str(record))
    return entry["exec_argv"], json.loads(rows.read_text())


def test_a_default_capture_leaves_the_builds_recc_metrics_file_unchanged(tmp_path):
    """Review 1: redirecting is opt-in; the project's own RECC_METRICS_FILE reaches the sandbox as it set it."""
    argv, row = _shim_run(tmp_path, {})
    assert [argv[i + 1] for i, word in enumerate(argv) if word == "RECC_METRICS_FILE"] == ["/build/recc.statsd"]
    assert row["recc_metrics"] == "file" and "recc_nonce" not in row
    assert not list(tmp_path.glob("recc-*"))


def test_an_opted_in_capture_binds_the_sandboxs_own_file_under_the_rows_nonce(tmp_path):
    argv, row = _shim_run(tmp_path, {"BST_TRACE_RECC_METRICS": str(tmp_path / "recc")}, tmp_path / "recc")
    last = [argv[i + 1] for i, word in enumerate(argv) if word == "RECC_METRICS_FILE"][-1]
    host, at = tmp_path / "recc" / row["recc_nonce"], argv.index(str(tmp_path / "recc" / row["recc_nonce"]))
    assert last == "/tmp/.bst-native-trace-recc/recc.statsd" and row["recc_metrics"] == "file"
    assert argv[at - 1 : at + 2] == ["--bind", str(host), "/tmp/.bst-native-trace-recc"]
    assert (host / "recc.statsd").read_bytes() == b""  # UX-1979: created before recc runs


def test_clang_runs_cc1_in_process_so_a_trailing_dash_m_is_the_deps_witness():
    """Review 2: the hook's trace of recc over `clang -c a.c -M` has no cc1 child; recc appends `-M` last."""
    [block] = _recc(LOGS / "clang.trace").values()
    assert (block["invocations"], block["deps_runs"], block["compile_runs"], block["m_only"]) == (2, 2, 1, 1)
    assert block["compile_cpu_us"] == 18229 + 7291 and block["deps_cpu_us"] == 23990 + 19427


def test_a_dash_e_driver_with_no_trailing_dash_m_is_passthrough_not_deps(tmp_path):
    procs = [
        (100, 2, 1, 2, "/usr/bin/recc clang -E a.c -o /dev/null", 0.04),
        (101, 100, 1.1, 1.9, "/usr/bin/clang -E a.c -o /dev/null", 0.01),
    ]
    block = tracer.load_and_summarize(_log(tmp_path, procs))["recc"][EL]
    assert (block["deps_runs"], block["passthrough"]) == (0, 1)


def test_a_tag_value_holding_recc_or_a_colon_does_not_move_the_line():
    """Review 3: real recc output with `RECC_METRICS_TAG_host=recc.ci` and `srv=cas:8980`."""
    for path in ("m_recc_ci.txt", "mc.txt"):
        got = recc_cost.parse_statsd((LOGS / path).open())
        assert (got["hits"], got["misses"], got["unparsed_lines"]) == (1, 0, 0), path
        assert got["compiler_deps_ms"] > 0, path
    glued = recc_cost.parse_statsd(["recc.action_cache_mi" + "recc.action_cache_hit,host=recc.ci:1|c\n"])
    assert (glued["hits"], glued["unparsed_lines"]) == (1, 1)


def test_a_wrapper_recc_that_does_not_exec_is_one_invocation_with_its_cpu_in_recc(tmp_path):
    """Review 4: `sh recc` forks the loader-staged recc: two recc-identified processes, one invocation."""
    [block] = _recc(LOGS / "nx.trace").values()
    assert (block["invocations"], block["deps_runs"], block["compile_runs"]) == (1, 1, 1)
    assert block["recc_cpu_us"] >= 38517 + 7703  # the inner recc, plus the wrapper if it ended


def test_two_rows_with_one_shim_pid_and_distinct_nonces_keep_their_files_apart(tmp_path):
    """Review 5: one shim pid came back; each row answers for the element its own sandbox recorded."""
    cost = recc_cost.ReccCost()
    for record in tracer.load_records(str(LOGS / "collide.trace")):
        cost.add(record)
    rows = [
        {"invocation_id": "inv1", "recc_metrics": "file", "recc_nonce": "n1", "dir_tag": "e1.bst"},
        {"invocation_id": "inv1", "recc_metrics": "file", "recc_nonce": "n2", "dir_tag": "e2.bst"},
    ]
    one = dict.fromkeys(("misses", "execute_local", "execute_remote", "compiler_deps_ms", "unparsed_lines"), 0)
    cost.attach(rows, [{"nonce": "n1", "hits": 1, **one}, {"nonce": "n2", "hits": 5, **one}])
    blocks = cost.finish()["blocks"]
    assert (blocks["e1.bst"]["metrics"]["hits"], blocks["e2.bst"]["metrics"]["hits"]) == (1, 5)


def test_a_huge_line_and_a_long_run_of_glued_fragments_neither_recurse_nor_crash():
    """Review 6: parsing is a loop; a 1 MiB line is one unparsed line."""
    assert recc_cost.parse_statsd(["x" * (1 << 20)])["unparsed_lines"] == 1
    got = recc_cost.parse_statsd(["recc.action_cache_hit:1|c" * 3000 + "\n"])
    assert (got["hits"], got["unparsed_lines"]) == (0, 1)  # over the line bound: one unparsed line, no recursion
    short = recc_cost.parse_statsd(["recc.action_cache_hit:1|c" * 100 + "\n"])
    assert short["hits"] == 100 and short["unparsed_lines"] == 0


def test_a_statsd_file_is_read_to_a_bound_and_the_cut_is_counted(tmp_path, monkeypatch):
    monkeypatch.setattr(recc_cost, "MAX_STATSD_CHARS", 1000)
    bind = _statsd(tmp_path, "7-1", BLOCK_HIT * 100)
    inv = _invocation(tmp_path)
    assert recc_cost.write_sidecar(bind, inv, tracer.regular_file) == 1
    [row] = recc_cost.read_sidecar(inv)
    assert row["read_cut"] is True and row["unparsed_lines"] >= 1 and 0 < row["hits"] < 100


def test_the_sidecar_is_written_whole_and_a_torn_line_is_skipped_on_read(tmp_path, monkeypatch):
    """Review 7: a rename, never a half file; a reader keeps the rows before a torn one, and counts it (UX-1976).
    UX-1974: a failed write leaves neither the last capture's sidecar nor, UX-1980, its own `.tmp`."""
    inv = _invocation(tmp_path)
    bind = _statsd(tmp_path, "7-1", BLOCK_HIT)
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    assert os.path.exists(recc_cost.sidecar_path(inv))
    _statsd(tmp_path, "7-2", BLOCK_MISS)
    real = recc_cost.json.dumps
    calls = []

    def dies_on_the_first_row(row, **kwargs):
        calls.append(row)
        if len(calls) == 1:
            raise OSError(28, "No space left on device")
        return real(row, **kwargs)

    monkeypatch.setattr(recc_cost.json, "dumps", dies_on_the_first_row)
    with pytest.raises(OSError):
        recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    monkeypatch.undo()
    assert [p.name for p in tmp_path.iterdir() if "recc-metrics" in p.name] == []
    os.unlink(os.path.join(bind, "7-2", "recc.statsd"))
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    with open(recc_cost.sidecar_path(inv), "a") as torn:
        torn.write('{"nonce": "7-2", "hits": 1')
    assert [(row["nonce"], row["unparsed_lines"]) for row in recc_cost.read_sidecar(inv)] == [("7-1", 0), (None, 1)]


def test_a_full_disk_costs_the_metrics_half_not_the_other_copy_outs(tmp_path, monkeypatch):
    """Review 7: the sidecar write is guarded; an OSError there must not stop the invocation-log copy."""
    captured = tmp_path / "captured.jsonl"
    captured.write_text('{"id": 1}\n')

    def full_disk(*args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(recc_cost, "write_sidecar", full_disk)
    target = str(tmp_path / "invocations.jsonl")
    tracer._copy_invocation_log(str(tmp_path), str(captured), target)
    assert open(target).read() == '{"id": 1}\n'


def test_with_no_invocation_log_the_reason_is_not_collected_never_off(tmp_path):
    """Review 8: no rows say nothing about the env; `off` is the shim's own word."""
    block = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1)))["recc"][EL]
    assert block["metrics_reason"] == "not-collected"
    off = _folded(_hit(100, 1), tmp_path, recc_metrics="off")["recc"][EL]
    assert off["metrics_reason"] == "off"


def test_only_the_redirect_flag_reaches_the_shim_and_a_stale_one_is_cleared(tmp_path):
    env, metrics = {"BST_TRACE_RECC_METRICS": "/stale", "PATH": "/bin"}, tmp_path / "recc"
    recc_cost.set_redirect(env, "off", str(metrics))
    assert env == {"PATH": "/bin"} and not metrics.exists()
    recc_cost.set_redirect(env, "redirect", str(metrics))
    assert env["BST_TRACE_RECC_METRICS"] == str(metrics) and metrics.is_dir()


def test_a_clang_cc1_child_with_dash_e_witnesses_a_deps_run_when_the_driver_argv_is_cut():
    """Review 2: the out-of-process clang frontend is `clang -cc1`; the driver's trailing `-M` is gone with the cut."""
    base = {"element": EL, "invocation": "7", "open": False, "cpu_us": 1000}
    cost = recc_cost.ReccCost()
    for pid, ppid, cmd, extra in (
        (100, 2, "/usr/bin/recc clang -c a.c", {}),
        (101, 100, "/usr/bin/clang -c a.c -I/very/long", {"argv_cut": True}),
        (102, 101, "/usr/bin/clang -cc1 -E -quiet a.c", {"argv_cut": True}),
    ):
        cost.add({**base, "pid": pid, "ppid": ppid, "cmd": cmd, "start_ts": pid / 100, "end_ts": 9.0, **extra})
    entry = cost.stats()[EL]
    assert (entry["deps_runs"], entry["m_only"]) == (1, 1) and recc_cost.invariant_holds(entry)


def test_a_400_digit_counter_is_one_unparsed_line_and_the_copy_out_completes(tmp_path):
    """UX-1977: a counter past a double's range was an OverflowError out of write_sidecar, aborting the copy-out."""
    bind = tmp_path / "bind"
    _statsd(tmp_path, "1-1", "recc.action_cache_hit:" + "9" * 400 + "|c\n" + BLOCK_MISS)
    _statsd(tmp_path, "2-2", BLOCK_HIT)
    captured = bind / "captured.jsonl"
    captured.write_text('{"id": 1}\n')
    target = str(tmp_path / "invocations.jsonl")
    tracer._copy_invocation_log(str(bind), str(captured), target)
    assert open(target).read() == '{"id": 1}\n'
    hostile, whole = recc_cost.read_sidecar(target)
    assert (hostile["nonce"], hostile["hits"], hostile["misses"], hostile["unparsed_lines"]) == ("1-1", 0, 1, 1)
    assert (whole["nonce"], whole["hits"]) == ("2-2", 1)


@pytest.mark.parametrize(
    "error", [OverflowError("inf"), ValueError("bad"), ArithmeticError("x"), MemoryError(), RecursionError()]
)
def test_a_sidecar_error_of_any_parse_kind_costs_the_metrics_half_not_the_copy_out(tmp_path, monkeypatch, error):
    """UX-1978: only OSError was suppressed, so a parse error ended a good build in a traceback."""
    captured = tmp_path / "captured.jsonl"
    captured.write_text('{"id": 1}\n')

    def broken(*args):
        raise error

    monkeypatch.setattr(recc_cost, "write_sidecar", broken)
    target = str(tmp_path / "invocations.jsonl")
    tracer._copy_invocation_log(str(tmp_path), str(captured), target)
    assert open(target).read() == '{"id": 1}\n'


def test_a_teardown_error_that_is_not_an_oserror_names_its_file():
    """UX-1978: `_naming` filled `filename` for OSError only; any other error left teardown's file unnamed."""
    with pytest.raises(RuntimeError) as raised, tracer._naming("/run/x.jsonl"):
        raise RuntimeError("boom")
    assert "while writing /run/x.jsonl" in (raised.value.__notes__ or [])


def test_a_directory_that_cannot_create_the_file_keeps_the_builds_own_path_and_names_the_errno(tmp_path):
    """UX-1979: recc 1.4.7 exits 100 on a RECC_METRICS_FILE it cannot open; brk400 measured it on an inode-full fs."""
    opts = ["--setenv", "RECC_ENABLE_METRICS", "1", "--setenv", "RECC_METRICS_FILE", "/build/r.statsd"]
    kept, refused = bwrap_shim._probe_redirect(bwrap_shim.recc_metrics_plan(opts, "/b", 7, str(tmp_path / "absent")))
    assert (kept["file"], kept["nonce"], refused) == (None, None, "ENOENT")
    plan = bwrap_shim.recc_metrics_plan(opts, "/b", 7, str(tmp_path))
    created, none = bwrap_shim._probe_redirect(plan)
    assert (created, none) == (plan, None) and os.path.exists(plan["file"][0])


def test_an_empty_statsd_file_is_no_row_so_the_element_reads_missing_not_zeros(tmp_path):
    """UX-1979: the shim's own empty file, or recc's on a block-full fs, is not three measured zeros."""
    bind = tmp_path / "bind"
    _statsd(tmp_path, "1-1", "")
    _statsd(tmp_path, "2-2", BLOCK_HIT)
    inv = _invocation(tmp_path)
    assert recc_cost.write_sidecar(str(bind), inv, tracer.regular_file) == 1
    assert [row["nonce"] for row in recc_cost.read_sidecar(inv)] == ["2-2"]


def test_an_interrupt_in_the_sidecar_still_leaves_the_copy_out(tmp_path, monkeypatch):
    """UX-1984: the metrics half suppresses Exception, never BaseException, so an interrupt stays one."""

    def cut(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(recc_cost, "write_sidecar", cut)
    with pytest.raises(KeyboardInterrupt):
        tracer._copy_invocation_log(str(tmp_path), str(tmp_path / "absent.jsonl"), str(tmp_path / "inv.jsonl"))


def test_a_file_of_short_lines_is_parsed_in_memory_bounded_by_a_line_not_the_file(tmp_path):
    """UX-1984: splitlines made one object a line, 517 MiB peak for 16 MiB of `1\\n` (brk400b q5); a line at a time."""
    import tracemalloc

    bind = tmp_path / "bind"
    _statsd(tmp_path, "1-1", "1\n" * 131072)
    inv = _invocation(tmp_path)
    tracemalloc.start()
    try:
        recc_cost.write_sidecar(str(bind), inv, tracer.regular_file)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 1 << 20, peak  # the whole-file read held 256 KiB of text and 131,072 line objects


def test_a_counter_one_past_two_to_the_53_is_unparsed_though_its_float_rounds_back():
    """UX-1985: `float("9007199254740993")` is 2**53, so a float bound read it as in range (brk400b finding 5)."""
    at, past = (recc_cost.parse_statsd([f"recc.action_cache_hit:{v}|c"]) for v in (2**53, 2**53 + 1))
    assert (at["hits"], at["unparsed_lines"]) == (2**53, 0)
    assert (past["hits"], past["unparsed_lines"]) == (0, 1)


@pytest.mark.parametrize("text", ["\n", " ", "recc.action_cache_h", "digest.buildbox_thread_pool_queue_size:0|g\n"])
def test_a_file_no_recc_counter_parsed_from_is_no_row_so_it_reads_missing(tmp_path, text):
    """UX-1986: only a 0-byte file was skipped; a blank, torn or counter-free file published zeros (brk400b q8)."""
    bind = tmp_path / "bind"
    _statsd(tmp_path, "1-1", text)
    _statsd(tmp_path, "2-2", BLOCK_HIT)
    inv = _invocation(tmp_path)
    assert recc_cost.write_sidecar(str(bind), inv, tracer.regular_file) == 1
    assert [sorted(row) for row in recc_cost.read_sidecar(inv)] == [
        sorted((*recc_cost.PUBLISHED, *recc_cost.NETWORK, "blocks", "nonce"))
    ]


def test_a_zero_padded_counter_is_read_by_its_significant_digits():
    """UX-1992 (brk400c): UX-1985's bound measured the text, so a counter of 1 padded to 21 digits was unparsed."""
    got = recc_cost.parse_statsd(["recc.action_cache_hit:" + "0" * 20 + "1|c", "recc.action_cache_miss:000|c"])
    assert (got["hits"], got["misses"], got["unparsed_lines"]) == (1, 0, 0)
