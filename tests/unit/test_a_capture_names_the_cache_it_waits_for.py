"""UX-3273, UX-3274: the watch beside a build with a cache server, and its silence without one."""

import json
import os
import subprocess
import sys
import time

import pytest

from tools import cache_watch

CONF = "cache:\n  storage-service:\n    url: http://ci:secret@cache:9092\n"


def _net():
    return {"net_rx_bytes": 0, "net_tx_bytes": 0}


@pytest.fixture
def looks(tmp_path, monkeypatch):
    monkeypatch.setattr(cache_watch, "_cache_only", lambda pid: True)
    said = []
    made = cache_watch.Looks(1, str(tmp_path), lambda *words: said.append(words))
    made.said = said
    return made


TREE = {1: ("python3", 0), 2: ("bst", 1), 3: ("make", 2), 10: ("recc", 3), 11: ("recc", 3)}


def test_reccs_that_all_wait_are_named_once_with_how_long(looks):
    for now in range(0, 12):
        looks.look(TREE, float(now))
    assert looks.said == [(2, 5.0)] and (looks.stall_s, looks.stalled) == (11.0, 2)


def test_a_compiler_under_any_recc_is_a_build_that_moves(looks):
    for now in range(0, 12):
        looks.look({**TREE, 12: ("gcc", 11)}, float(now))
    assert looks.said == [] and looks.stall_s == 0


def test_the_wait_counts_from_the_last_recc_to_begin_one(looks):
    looks.look(TREE, 0.0)
    looks.look({**TREE, 12: ("recc", 3)}, 4.0)
    looks.look({**TREE, 12: ("recc", 3)}, 8.0)
    assert looks.said == [] and looks.stall_s == 4.0


def test_a_recc_that_may_be_on_a_farm_is_not_judged(looks, monkeypatch):
    monkeypatch.setattr(cache_watch, "_cache_only", lambda pid: pid != 11)
    for now in range(0, 12):
        looks.look(TREE, float(now))
    assert looks.said == [] and looks.stall_s == 0


def test_another_program_s_recc_is_not_this_build_s(looks):
    for now in range(0, 12):
        looks.look({**TREE, 10: ("recc", 0), 11: ("recc", 0)}, float(now))
    assert looks.said == []


def test_a_casd_on_this_cache_under_another_program_is_counted_once(looks, monkeypatch, tmp_path):
    words = {20: ["buildbox-casd", "--x", str(tmp_path), ""], 21: ["buildbox-casd", "/elsewhere", ""]}
    monkeypatch.setattr(cache_watch, "_words", lambda pid, name: words.get(pid, []))
    table = {**TREE, 20: ("buildbox-casd", 0), 21: ("buildbox-casd", 0), 22: ("buildbox-casd", 2)}
    looks.look(table, 0.0)
    looks.look(table, 1.0)
    assert looks.others == 1


def test_our_own_casd_that_outlives_its_bst_is_still_ours(looks, monkeypatch, tmp_path):
    monkeypatch.setattr(cache_watch, "_words", lambda pid, name: ["buildbox-casd", str(tmp_path), ""])
    looks.look({**TREE, 20: ("buildbox-casd", 2)}, 0.0)
    looks.look({**TREE, 20: ("buildbox-casd", 0)}, 1.0)
    assert looks.others == 0


def _watch(tmp_path, conf, net=_net):
    (tmp_path / "home").mkdir(exist_ok=True)
    (tmp_path / "home" / "buildstream.conf").write_text(conf)
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "home"), "XDG_CACHE_HOME": str(tmp_path / "c")}
    return cache_watch.Watch(str(tmp_path), ["bst", "build", "a.bst"], env, str(tmp_path / "bind"), net)


def test_with_no_server_nothing_is_read_started_or_written(tmp_path, monkeypatch):
    for name in ("results", "processes", "cache_dir"):
        monkeypatch.setattr(cache_watch, name, lambda *_, name=name: pytest.fail(f"{name} was called"))
    monkeypatch.setattr(cache_watch.threading, "Thread", lambda **_: pytest.fail("a thread was made"))
    with _watch(tmp_path, "build:\n  max-jobs: 2\n", net=lambda: pytest.fail("the network was read")):
        pass
    assert not (tmp_path / "bind").exists()


def test_the_results_new_to_the_cache_are_counted_by_name(tmp_path):
    objects = tmp_path / "c" / "buildstream" / "actioncache" / "objects"
    for name in ("aa/1", "aa/2"):
        (objects / name).parent.mkdir(parents=True, exist_ok=True)
        (objects / name).write_text("")
    counters = iter(({"net_rx_bytes": 5, "net_tx_bytes": 9}, {"net_rx_bytes": 25, "net_tx_bytes": 3}))
    with _watch(tmp_path, CONF, net=lambda: next(counters)):
        (objects / "aa/1").unlink()
        (objects / "bb").mkdir()
        (objects / "bb/3").write_text("")
        (objects / "aa/2").write_text("again")
    row = json.loads((tmp_path / "bind" / "server.json").read_text())
    assert (row["new_results"], row["gone_results"], row["other_builds"]) == (1, 1, 0)
    assert (row["host_rx_bytes"], row["host_tx_bytes"]) == (20, None)
    assert row["addresses"] == ["http://cache:9092"] and "secret" not in json.dumps(row)


def test_the_cache_is_the_one_the_configuration_names(tmp_path):
    conf = tmp_path / "b.conf"
    conf.write_text("cachedir: $WHERE/x\n")
    os.environ["WHERE"] = str(tmp_path)
    try:
        assert cache_watch.cache_dir(str(conf), {}) == os.path.realpath(tmp_path / "x")
    finally:
        del os.environ["WHERE"]


def test_a_real_recc_that_waits_is_told_on_stderr(tmp_path, monkeypatch, capfd):
    """A process named recc, with no child, under this one: what `/proc` shows of a lookup nobody answers."""
    monkeypatch.setattr(cache_watch, "STALL_S", 0.4)
    monkeypatch.setattr(cache_watch, "TICK_S", 0.05)
    os.symlink(sys.executable, tmp_path / "recc")
    env = {**os.environ, "RECC_CACHE_ONLY": "1"}
    with _watch(tmp_path, CONF):
        waits = subprocess.Popen([tmp_path / "recc", "-c", "import time; time.sleep(60)"], env=env)
        try:
            end = time.monotonic() + 20
            while time.monotonic() < end and "nothing compiles" not in (err := capfd.readouterr().err):
                time.sleep(0.05)
        finally:
            waits.kill()
            waits.wait()
    assert "1 compile waited" in err and "http://cache:9092" in err and "secret" not in err
    assert json.loads((tmp_path / "bind" / "server.json").read_text())["stalled_compiles"] == 1
