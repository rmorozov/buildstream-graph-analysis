"""UX-3273, UX-3274: the watch beside a build with a cache server, and its silence without one."""

import ast
import json
import os
import subprocess
import sys
import time

import pytest

from tools import bst_native_build_tracer as tracer
from tools import cache_watch

CONF = "cache:\n  storage-service:\n    url: http://ci:secret@cache:9092\n"


@pytest.fixture
def looks(tmp_path, monkeypatch):
    monkeypatch.setattr(cache_watch, "_cache_only", lambda pid: True)
    said = []
    made = cache_watch.Looks(1, str(tmp_path), "/b.conf", {"HOME": "/h"}, lambda *words: said.append(words))
    made.said = said
    return made


P = cache_watch.Proc
TREE = {1: P("python3", 0), 2: P("bst", 1), 3: P("make", 2), 10: P("recc", 3), 11: P("recc", 3)}
TICKS = os.sysconf("SC_CLK_TCK")


def test_reccs_that_all_wait_are_named_once_with_how_long(looks):
    for now in range(0, 12):
        looks.look(TREE, float(now))
    assert looks.said == [(2, 5.0)] and (looks.stall_s, looks.stalled) == (11.0, 2)


def test_a_compiler_under_any_recc_is_a_build_that_moves(looks):
    for now in range(0, 12):
        looks.look({**TREE, 12: P("gcc", 11)}, float(now))
    assert looks.said == [] and looks.stall_s == 0


def test_the_wait_counts_from_the_last_recc_to_begin_one(looks):
    looks.look(TREE, 0.0)
    looks.look({**TREE, 12: P("recc", 3)}, 4.0)
    looks.look({**TREE, 12: P("recc", 3)}, 8.0)
    assert looks.said == [] and looks.stall_s == 4.0


def test_a_recc_that_may_be_on_a_farm_is_not_judged(looks, monkeypatch):
    monkeypatch.setattr(cache_watch, "_cache_only", lambda pid: pid != 11)
    for now in range(0, 12):
        looks.look(TREE, float(now))
    assert looks.said == [] and looks.stall_s == 0


@pytest.mark.parametrize("busy", ["gcc", "recc", "rustc"])
def test_a_build_that_uses_a_core_is_not_waiting_whatever_it_runs(looks, busy):
    for now in range(0, 12):
        looks.look({**TREE, 12: P(busy, 2, 0, now * TICKS)}, float(now))
    assert looks.said == [] and looks.stall_s == 0


@pytest.mark.parametrize("nothing", [[], [""]], ids=["unreadable", "empty"])
@pytest.mark.parametrize("name", ["environ", "cmdline"])
def test_what_a_process_in_its_exec_does_not_show_yet_is_asked_again(tmp_path, monkeypatch, name, nothing):
    """UX-4260: the kernel gives the new name first, and an answer from an empty file was kept for good."""
    said, asked = [], []
    full = {"environ": ["HOME=/h", "RECC_CACHE_ONLY=1", ""], "cmdline": ["buildbox-casd", str(tmp_path), ""]}

    def words(pid, what):
        first = what == name and (pid, what) not in asked
        asked.append((pid, what))
        return nothing if first else full[what]

    monkeypatch.setattr(cache_watch, "_words", words)
    looks = cache_watch.Looks(1, os.path.realpath(tmp_path), "/b.conf", {"HOME": "/h"}, lambda *a: said.append(a))
    for now in range(0, 12):
        looks.look({**TREE, 20: P(cache_watch.CASD, 2)}, float(now))
    assert said == [(2, 5.0)] and not looks.elsewhere
    assert asked.count((10, "environ")) == (2 if name == "environ" else 1)  # an answer is kept


def test_a_recc_that_compiled_waits_from_the_end_of_its_compile(looks):
    for now in range(0, 9):
        looks.look({**TREE, **({12: P("gcc", 10), 13: P("gcc", 11)} if now < 7 else {})}, float(now))
    assert looks.said == [] and looks.stall_s == 1.0


def test_the_cpu_of_what_bga_runs_beside_is_not_the_build_s(looks):
    for now in range(0, 12):
        looks.look({**TREE, 1: P("python3", 0, 0, now * TICKS), 30: P("gcc", 0, 0, now * TICKS)}, float(now))
    assert len(looks.said) == 1


def test_the_wait_begins_where_the_work_ended(looks):
    for now in range(0, 12):
        looks.look({**TREE, 12: P("rustc", 2, 0, min(now, 4) * TICKS)}, float(now))
    assert looks.stall_s == 7.0


def test_a_stopped_recc_waits_for_no_cache(looks):
    for now in range(0, 12):
        looks.look({**TREE, 10: P("recc", 3, 0, 0, "T")}, float(now))
    assert looks.said == []


def test_a_pid_used_again_begins_a_new_wait(looks):
    for now in range(0, 12):
        looks.look({**TREE, 10: P("recc", 3, now // 3)}, float(now))
    assert looks.said == []


@pytest.mark.parametrize("words", [["-c", "/other.conf"], ["-c/other.conf"], ["--config=/other.conf"]])
def test_a_wrapper_s_bst_on_another_configuration_is_not_judged(looks, monkeypatch, words):
    said = {"cmdline": ["python3", "/v/bin/bst", *words, "build", "a.bst", ""]}
    monkeypatch.setattr(cache_watch, "_words", lambda pid, name: said.get(name, []) if pid == 2 else [])
    for now in range(0, 12):
        looks.look(TREE, float(now))
    assert looks.said == [] and looks.elsewhere


@pytest.mark.parametrize(
    ("words", "elsewhere"),
    [
        (["HOME=/h", "XDG_CONFIG_HOME=", "PWD=/x", ""], False),
        (["HOME=/h", "XDG_CONFIG_HOME=/o", ""], True),
        (["HOME=/h", "XDG_CACHE_HOME=/o", ""], True),
        (["HOME=/o", ""], True),
        (["HOME=/h", "XDG_CONFIG_HOME=/h/.config", ""], False),  # as BuildStream names it for its children
    ],
)
def test_a_wrapper_s_bst_that_finds_its_files_elsewhere_is_not_this_one(looks, monkeypatch, words, elsewhere):
    monkeypatch.setattr(cache_watch, "_words", lambda pid, name: words if name == "environ" else ["bst", "build", ""])
    looks.look(TREE, 0.0)
    assert looks.elsewhere == elsewhere


def test_a_build_frozen_with_its_watch_did_not_wait(looks):
    looks.gap = 3.0
    for now in (0, 1, 21, 22, 23):
        looks.look(TREE, float(now))
    assert looks.said == [] and looks.stall_s == 2.0


@pytest.mark.parametrize("state", ["R", "D"])
def test_a_compiler_that_waits_for_a_core_or_a_disk_is_work(looks, state):
    for now in range(0, 12):
        looks.look({**TREE, 12: P("cc1", 2, 0, 0, state), 13: P("recc", 3, 0, 0, state)}, float(now))
    assert looks.said == [] and looks.stall_s == 0


def test_a_recc_seen_running_for_a_moment_still_waits(looks):
    for now in range(0, 12):
        looks.look({**TREE, 11: P("recc", 3, 0, 0, "R")}, float(now))
    assert len(looks.said) == 1


def test_the_same_configuration_named_by_c_is_this_one(looks, monkeypatch):
    monkeypatch.setattr(
        cache_watch, "_words", lambda pid, name: ["bst", "-c", "/b.conf", "build", ""] if name == "cmdline" else []
    )
    looks.look(TREE, 0.0)
    assert not looks.elsewhere


def test_a_build_whose_casd_serves_another_cache_is_elsewhere(looks, monkeypatch, tmp_path):
    where = {20: "/another"}
    monkeypatch.setattr(
        cache_watch, "_words", lambda pid, name: ["casd", where.get(pid, str(tmp_path)), ""] if pid > 2 else []
    )
    looks.look({**TREE, 20: P("buildbox-casd", 2)}, 0.0)
    assert looks.elsewhere
    looks.look({**TREE, 20: P("buildbox-casd", 2), 21: P("buildbox-casd", 2)}, 1.0)
    assert not looks.elsewhere  # one a build runs in its own sandbox


def test_another_program_s_recc_is_not_this_build_s(looks):
    for now in range(0, 12):
        looks.look({**TREE, 10: P("recc", 0), 11: P("recc", 0)}, float(now))
    assert looks.said == []


def test_a_casd_on_this_cache_under_another_program_is_counted_once(looks, monkeypatch, tmp_path):
    words = {20: ["buildbox-casd", "--x", str(tmp_path), ""], 21: ["buildbox-casd", "/elsewhere", ""]}
    monkeypatch.setattr(cache_watch, "_words", lambda pid, name: words.get(pid, []))
    table = {**TREE, 20: P("buildbox-casd", 0), 21: P("buildbox-casd", 0), 22: P("buildbox-casd", 2)}
    looks.look(table, 0.0)
    looks.look(table, 1.0)
    assert looks.others == 1


def test_our_own_casd_that_outlives_its_bst_is_still_ours(looks, monkeypatch, tmp_path):
    monkeypatch.setattr(cache_watch, "_words", lambda pid, name: ["buildbox-casd", str(tmp_path), ""])
    looks.look({**TREE, 20: P("buildbox-casd", 2)}, 0.0)
    looks.look({**TREE, 20: P("buildbox-casd", 0)}, 1.0)
    assert looks.others == 0


def _watch(tmp_path, conf):
    (tmp_path / "home").mkdir(exist_ok=True)
    (tmp_path / "home" / "buildstream.conf").write_text(conf)
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "home"), "XDG_CACHE_HOME": str(tmp_path / "c")}
    return cache_watch.Watch(str(tmp_path), ["bst", "build", "a.bst"], env, str(tmp_path / "bind"), ("lo",))


def test_with_no_server_nothing_is_read_started_or_written(tmp_path, monkeypatch):
    for name in ("results", "processes", "cache_dir", "interfaces"):
        monkeypatch.setattr(cache_watch, name, lambda *_, name=name: pytest.fail(f"{name} was called"))
    monkeypatch.setattr(cache_watch.threading, "Thread", lambda **_: pytest.fail("a thread was made"))
    with _watch(tmp_path, "build:\n  max-jobs: 2\n"):
        pass
    assert not (tmp_path / "bind").exists()


def test_the_results_new_to_the_cache_are_counted_by_name(tmp_path, monkeypatch):
    objects = tmp_path / "c" / "buildstream" / "actioncache" / "objects"
    for name in ("aa/1", "aa/2"):
        (objects / name).parent.mkdir(parents=True, exist_ok=True)
        (objects / name).write_text("")
    counters = iter(({"eth0": (5, 9)}, {"eth0": (25, 3), "tap": (4, 1)}))
    monkeypatch.setattr(cache_watch, "interfaces", lambda skip: next(counters))
    with _watch(tmp_path, CONF):
        (objects / "aa/1").unlink()
        (objects / "bb").mkdir()
        (objects / "bb/3").write_text("")
        (objects / "aa/2").write_text("again")
    row = json.loads((tmp_path / "bind" / "server.json").read_text())
    assert (row["new_results"], row["gone_results"], row["other_builds"]) == (1, 1, 0)
    assert (row["host_rx_bytes"], row["host_tx_bytes"]) == (24, None)
    assert row["addresses"] == ["http://cache:9092"] and "secret" not in json.dumps(row)


def test_a_short_wait_is_no_stall(tmp_path):
    with _watch(tmp_path, CONF) as watch:
        watch.looks.stall_s, watch.looks.stalled = 3.0, 4
    row = json.loads((tmp_path / "bind" / "server.json").read_text())
    assert (row["stall_ms"], row["stalled_compiles"]) == (0, 0)


@pytest.mark.parametrize("name", ["results", "interfaces", "processes", "cache_dir"])
def test_what_the_watch_cannot_read_ends_no_build(tmp_path, monkeypatch, name):
    def refuse(*_):
        raise OSError(name)

    monkeypatch.setattr(cache_watch, name, refuse)
    with _watch(tmp_path, CONF):
        pass


def test_a_capture_watches_the_build_it_runs():
    source = ast.parse(open(tracer.__file__, encoding="utf-8").read())
    timed = [
        [
            getattr(item.context_expr, "id", getattr(getattr(item.context_expr, "func", None), "attr", ""))
            for item in node.items
        ]
        for node in ast.walk(source)
        if isinstance(node, ast.With)
    ]
    [held] = [names for names in timed if "timed_build" in names]
    made = [
        node.targets[0].id
        for node in ast.walk(source)
        if isinstance(node, ast.Assign) and ast.unparse(node.value).startswith("cache_watch.Watch(")
    ]
    assert len(made) == 1 and made[0] in held


def test_an_interface_that_left_took_its_count_with_it():
    before = {"eth0": (0, 0), "vpn": (100, 100)}
    assert cache_watch._moved(before, {"eth0": (500, 0)}, 0) is None
    assert cache_watch._moved(before, {"eth0": (500, 0), "vpn": (100, 100)}, 0) == 500


def test_loopback_is_not_among_the_interfaces():
    assert "lo" in cache_watch.interfaces(("nothing",)) and "lo" not in cache_watch.interfaces(("lo",))


def test_a_cache_that_was_never_there_is_unread_not_empty(tmp_path):
    with _watch(tmp_path, CONF):
        pass
    assert json.loads((tmp_path / "bind" / "server.json").read_text())["new_results"] is None


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("cachedir: $WHERE/x\n", "/w/x"),
        ("cachedir: ${XDG_CACHE_HOME}/buildstream\n", "~/.cache/buildstream"),  # BuildStream's own default text
        ("cachedir: ~/y\n", "~/y"),
        ("cachedir: /a/$UNSET\n", "/a/$UNSET"),
        ("", "~/.cache/buildstream"),
    ],
)
def test_the_cache_is_the_one_buildstream_would_use(tmp_path, text, want):
    (tmp_path / "b.conf").write_text(text)
    got = cache_watch.cache_dir(str(tmp_path / "b.conf"), {"WHERE": "/w"})
    assert got == os.path.realpath(os.path.expanduser(want))


@pytest.fixture(params=["alone", "a busy child", "a collection in a look"])
def worker(request, monkeypatch):
    """This process as a test worker, with what other tests leave in one (UX-4444)."""
    if request.param == "a busy child":
        child = subprocess.Popen([sys.executable, "-c", "while True: pass"])
        yield
        child.kill()
        child.wait()
        return
    if request.param == "a collection in a look":
        read, costly = cache_watch.processes, [0.45]  # s of CPU, once; 50 times it is past the end of the test

        def processes():
            end = time.thread_time() + (costly.pop() if costly else 0)
            while time.thread_time() < end:
                pass
            return read()

        monkeypatch.setattr(cache_watch, "processes", processes)
    yield


@pytest.mark.usefixtures("worker")
def test_a_real_recc_that_waits_is_told_on_stderr(tmp_path, monkeypatch, capfd):
    """A process named recc, with no child, under this one: what `/proc` shows of a lookup nobody answers."""
    monkeypatch.setattr(cache_watch, "STALL_S", 0.4)
    monkeypatch.setattr(cache_watch, "TICK_S", 0.05)
    monkeypatch.setattr(cache_watch, "SHARE", 1)  # a full collection of a worker's heap in a look costs 0.4 s
    procs, build = cache_watch.processes, {os.getpid()}  # not what else this worker started
    monkeypatch.setattr(cache_watch, "processes", lambda: {pid: p for pid, p in procs().items() if pid in build})
    os.symlink(sys.executable, tmp_path / "recc")
    env = {**os.environ, "RECC_CACHE_ONLY": "1"}
    with _watch(tmp_path, CONF):
        waits = subprocess.Popen([tmp_path / "recc", "-c", "import time; time.sleep(60)"], env=env)
        build.add(waits.pid)
        try:
            end = time.monotonic() + 20
            while time.monotonic() < end and "nothing compiles" not in (err := capfd.readouterr().err):
                time.sleep(0.05)
        finally:
            waits.kill()
            waits.wait()
    assert "1 compile waited" in err and "http://cache:9092" in err and "secret" not in err
    assert json.loads((tmp_path / "bind" / "server.json").read_text())["stalled_compiles"] == 1
