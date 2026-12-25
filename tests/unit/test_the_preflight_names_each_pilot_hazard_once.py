"""UX-1930: `bga doctor PROJECT --jobserver` names each hazard of a project once per element, with its row and flag.

One fixture element per hazard (`tests/fixtures/preflight/hazards/`): its `jobserver-*` id once, its row and its
workaround; an element with a `public: bga: jobserver-auth` override is read as overridden. The clean fixture
carries no hazard, rc 0, and its summary still lists what was not read. The shell reader: `echo make MAKEFLAGS+=-k`,
`MAKEFLAGS+=$(nproc)`, a here-doc and `sh -c` are no finding; `${ARGS}` expands from the element's environment. An
environment MAKEFLAGS is a finding only where the shim keeps it beside the auth. A failed `bst show` is FAIL. RLIM_INFINITY is no limit.
A live `bst show` over stock make, autotools and cmake elements reads clean. UX-1856: `--eval` is retired, and the absolute
make's hazard names the residual the gate leaves (static, renamed, LD_PRELOAD reset). UX-1942: `jobserver-fds` warns
when the soft limit the fit leaves is at or under token.c's SUBPOOL_FD, and skips when token.c defines no number.
"""

import json
import re
import resource
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.unit._bst_env import bst_env
from tools import bga_doctor
from tools import jobserver_preflight as pre
from tools.dev_close_task import render_index
from tools.jobserver import fdlimit

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests/fixtures/preflight"
HOST = {
    "cpus": 8,
    "host_cpus": 8,
    "nofile_soft": 1 << 20,
    "nofile_hard": 1 << 20,
    "memory": 64 << 30,
    "bound_by": "meminfo",
}
EXPECTED = {
    "abs-make": ("jobserver-abs-make", "UX-3660", "--jobserver-auth-override fd:abs-make.bst"),
    "makeflags-reset": ("jobserver-makeflags-reset", "UX-1844", "--jobserver-auth-override off:makeflags-reset.bst"),
    "gnumakeflags": ("jobserver-gnumakeflags", "UX-1845", "--jobserver-auth-override off:gnumakeflags.bst"),
    "eval": ("jobserver-eval", "UX-1846", "--jobserver-auth-override off:eval.bst"),
    "j1-append": ("jobserver-j1-append", "UX-1849", "--jobserver-auth-override off:j1-append.bst"),
    "makeflags-append": ("jobserver-makeflags-append", "UX-1843", "--jobserver-auth-override off:makeflags-append.bst"),
}


def fixture_show(project_dir, cmd):
    """The fixture's elements as `bst show` would give them, read from the YAML as written."""
    elements = []
    for path in sorted(Path(project_dir, "elements").glob("*.bst")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        elements.append(
            {
                "name": path.name,
                "kind": data["kind"],
                "config": data.get("config") or {},
                "env": data.get("environment") or {},
                "public": yaml.safe_dump(data.get("public") or {}),
            }
        )
    return elements, None


def element(commands, env=None, name="e.bst", kind="manual"):
    return {"name": name, "kind": kind, "config": {"build-commands": commands}, "env": env or {}, "public": "{}"}


def run(elements, host=None, cmd=None, baseline=None, project="."):
    return pre.preflight(project, cmd, baseline, show=lambda *_: (elements, None), host=lambda: host or HOST)


def ids(checks):
    return [c["id"] for c in checks if c["id"] in pre.HAZARDS]


def test_each_hazard_element_names_its_id_once_with_row_and_flag():
    checks = pre.preflight(str(FIXTURES / "hazards"), None, show=fixture_show, host=lambda: HOST)
    for name, (hazard, row, flag) in EXPECTED.items():
        named = [c for c in checks if c["element"] == f"{name}.bst" and c["id"].startswith("jobserver-")]
        assert [c["id"] for c in named] == ([hazard] if hazard in pre.HAZARDS else []), (
            name
        )  # retired: one HAZARDS line
        if named:
            assert row in named[0]["row"] and named[0]["remedy"] == flag, name
    assert len(ids(checks)) == len([h for h, _, _ in EXPECTED.values() if h in pre.HAZARDS])


def test_a_public_override_reads_as_already_overridden_and_names_nothing():
    checks = pre.preflight(str(FIXTURES / "hazards"), None, show=fixture_show, host=lambda: HOST)
    named = [c for c in checks if c["element"] == "overridden.bst"]
    assert [(c["id"], c["status"]) for c in named] == [("jobserver-overridden", "ok")]
    assert "already overridden" in named[0]["summary"]


def test_a_clean_project_has_no_hazard_rc_0_and_the_summary_lists_the_unread(monkeypatch, capsys):
    checks = pre.preflight(str(FIXTURES / "clean"), None, show=fixture_show, host=lambda: HOST)
    assert ids(checks) == [] and not [c for c in checks[:-1] if c["status"] in ("fail", "warn")]
    summary = checks[-1]
    assert summary["status"] == "warn"  # it lists unread inputs, so it is never `ok`
    assert summary["id"] == "jobserver-summary" and summary["summary"].startswith(
        "no hazard in 4 elements' command text"
    )
    for unread in pre.UNREAD_ALWAYS:
        assert unread in summary["summary"]
    assert "not a clear" in summary["summary"]
    monkeypatch.setattr(bga_doctor, "run_checks", lambda project_dir=None: [])
    monkeypatch.setattr(pre, "read_show", fixture_show)
    monkeypatch.setattr(pre, "read_host", lambda: HOST)
    assert bga_doctor.main([str(FIXTURES / "clean"), "--jobserver", "-f", "json"]) == 0
    assert "jobserver-summary" in json.loads(capsys.readouterr().out)["checks"][-1]["id"]
    assert bga_doctor.main([str(FIXTURES / "clean"), "--jobserver"]) == 0
    printed = capsys.readouterr().out
    assert "not a clear" in printed and "Everything a capture needs is here" not in printed


def test_a_hazard_project_exits_0_and_a_failed_show_exits_1_with_flag_wording(monkeypatch, capsys):
    monkeypatch.setattr(bga_doctor, "run_checks", lambda project_dir=None: [])
    monkeypatch.setattr(pre, "read_show", fixture_show)
    monkeypatch.setattr(pre, "read_host", lambda: HOST)
    assert bga_doctor.main([str(FIXTURES / "hazards"), "--jobserver"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(pre, "read_show", lambda *_: (None, "no bwrap"))
    assert bga_doctor.main([str(FIXTURES / "hazards"), "--jobserver"]) == 1
    printed = capsys.readouterr().out
    assert "carries its remedy or flag" in printed and "actually fixed" not in printed


@pytest.mark.parametrize(
    "command",
    [
        "echo make MAKEFLAGS+=-k",
        "make MAKEFLAGS+=$(nproc)",
        "make MAKEFLAGS+=`nproc`",
        "make MAKEFLAGS+=$JOBS_UNSET",
        "sh -c 'make MAKEFLAGS+=-k'",
        "bash -c \"make MAKEFLAGS+=-k\"",
        "cat <<EOF\nmake MAKEFLAGS+=-k\nmake MAKEFLAGS+=-s\nEOF",
        "cat <<-'EOF'\n\tmake MAKEFLAGS+=-k\n\tEOF",
        "# make MAKEFLAGS+=-k\ntrue",
        "true # a comment; make MAKEFLAGS+=-k",
        "true # a comment && make MAKEFLAGS+=-k\nfalse",
        "bash -lc 'make MAKEFLAGS+=-k'",
        "sh -ec 'make MAKEFLAGS+=-k'",
        "eval make MAKEFLAGS+=-k",
        "bmake MAKEFLAGS+=-k",
        "make -j1",
        "make -j",
        "make -j4",
        "make install DESTDIR=/x",
        "$(command -v make) MAKEFLAGS+=-k",
    ],
)
def test_a_make_the_reader_cannot_see_is_no_finding(command):
    assert ids(run([element([command])])) == []


@pytest.mark.parametrize(
    "command",
    [
        "make MAKEFLAGS+=-k; make MAKEFLAGS+=-s",
        "if true; then make MAKEFLAGS+=-k; fi",
        "true && make MAKEFLAGS+=-k",
        "env FOO=1 make MAKEFLAGS+=-k",
        "time nice -n 5 make MAKEFLAGS+=-k",
        "exec make MAKEFLAGS+=-k",
        "CC=gcc make \\\n  MAKEFLAGS+=-k",
        "ma\\\nke MAKEFLAGS+=-k",
        "make \\\nMAKEFLAGS+=\\\n-k",
        "make MAKEFLAGS+=-k 2>&1 | tee log",
        "(cd sub && make MAKEFLAGS+=-k)",
        "for d in a b; do\n  make MAKEFLAGS+=-k\ndone",
    ],
)
def test_a_make_in_a_shell_shape_is_read(command):
    assert ids(run([element([command])])) == ["jobserver-makeflags-append"]


def test_a_variable_expands_from_the_elements_own_environment():
    append = ["jobserver-makeflags-append"]
    assert ids(run([element(["make ${ARGS}"], {"ARGS": "MAKEFLAGS+=-k"})])) == append
    assert ids(run([element(["make $ARGS"], {"ARGS": "MAKEFLAGS+=-k"})])) == append
    assert ids(run([element(["make ${ARGS}"], {})])) == []
    assert ids(run([element(["make MAKEFLAGS+=${N}"], {"N": "-k"})])) == append


def test_an_unexpandable_word_is_counted_unread_never_a_width():
    checks = run(
        [element(["make -j$(nproc)", "sh -c 'make -j4'", "bash -lc x", "eval make -j4", "cat <<EOF\nx\nEOF", "bmake"])]
    )
    counted = checks[-1]["summary"].split("counted unread: ")[1]
    assert counted == "1 here-docs, 3 sh -c/eval, 1 unexpandable words, 1 bmake/xargs"


@pytest.mark.parametrize("kind", ["make", "autotools", "manual"])
@pytest.mark.parametrize("value", ["-j8", "-j8 -k", "-j1 -j8", "-k -j3"])
def test_an_environment_makeflags_the_shim_replaces_is_no_finding(kind, value):
    assert ids(run([element([], {"MAKEFLAGS": value}, kind=kind)])) == []


def test_an_environment_makeflags_the_shim_keeps_is_the_append_finding(tmp_path, monkeypatch):
    monkeypatch.delenv("BST_TRACE_JOBSERVER_ENV", raising=False)
    monkeypatch.delenv("BST_TRACE_PROJECT_MAX_JOBS", raising=False)
    (tmp_path / "project.conf").write_text('variables:\n  bga-jobserver-env: "MYJOBS=-j"\n', encoding="utf-8")
    kept = [element([], {"MAKEFLAGS": "-k"}, kind="manual")]
    assert ids(run(kept, project=str(tmp_path))) == ["jobserver-makeflags-append"]
    assert ids(run([element([], {"MAKEFLAGS": "-k"}, kind="make")], project=str(tmp_path))) == []
    assert ids(run([element([], {}, kind="manual")], project=str(tmp_path))) == []
    assert ids(run(kept, cmd=["bst", "--max-jobs", "1", "build", "e.bst"], project=str(tmp_path))) == []
    assert ids(run(kept)) == []  # no declaration: the shim sets nothing for a manual element


def test_a_gnumakeflags_in_the_environment_or_a_recipe_is_named():
    assert ids(run([element([], {"GNUMAKEFLAGS": "-k"})])) == ["jobserver-gnumakeflags"]
    assert ids(run([element(["GNUMAKEFLAGS=-k make"])])) == ["jobserver-gnumakeflags"]
    assert ids(run([element(["export MAKEFLAGS=-k"])])) == ["jobserver-makeflags-reset"]


@pytest.mark.parametrize("command", ["make --eval=x", "make -E x", "make -kE x", "make -j2 -Ex", "make --ev x"])
def test_an_eval_option_is_retired_now_the_gate_feeds_the_pool_it_mints(command):
    assert ids(run([element([command])])) == []  # UX-1856: jobserver-eval retired


@pytest.mark.parametrize(
    "command", ["make -j1 MAKEFLAGS+=-k", "make MAKEFLAGS+=-j1", "make MAKEFLAGS=-j1 MAKEFLAGS+=-k"]
)
def test_an_append_beside_a_j1_is_retired_now_the_wrapper_pins_it(command):
    assert "jobserver-makeflags-append" not in ids(run([element([command])]))  # UX-1849: jobserver-j1-append retired
    assert "jobserver-makeflags-append" in ids(run([element([command.replace("-j1", "-j4")])]))


def test_the_absolute_make_hazard_names_the_residual_the_gate_leaves():
    _, _, what, remedy = pre.HAZARDS["jobserver-abs-make"]
    assert all(w in what for w in ("static", "renamed", "LD_PRELOAD", "rc 2")) and remedy.startswith(
        "--jobserver-auth-override fd:"
    )
    assert "UX-1848" not in pre.HAZARDS["jobserver-makeflags-reset"][1]


def test_a_hazard_in_two_commands_of_one_element_is_one_check():
    checks = run([element(["make MAKEFLAGS+=-k", "make MAKEFLAGS+=-s"])])
    assert ids(checks) == ["jobserver-makeflags-append"] and "x2" in checks[0]["summary"]


def test_a_failed_bst_show_is_a_fail_with_its_stderr_never_an_empty_project():
    done = subprocess.CompletedProcess([], 255, "", "Error instantiating platform: no bwrap")
    elements, error = pre.read_show(".", ["bst"], run=lambda *a, **k: done)
    assert elements is None and "no bwrap" in error
    checks = pre.preflight(".", None, show=lambda *_: (elements, error), host=lambda: HOST)
    assert [(c["id"], c["status"]) for c in checks] == [("jobserver-show", "fail")] and "no bwrap" in checks[0][
        "summary"
    ]


def test_the_show_reads_the_captures_own_global_options_and_targets():
    seen = []
    done = subprocess.CompletedProcess([], 0, "a.bst\x1fmanual\x1f{}\x1f{}\x1f{}\x1e", "")
    pre.read_show(
        ".",
        ["bst", "--config", "c.conf", "-o", "x", "y", "--max-jobs", "3", "build", "t.bst"],
        run=lambda argv, **k: seen.append(argv) or done,
    )
    assert (
        seen[0][:9] == ["bst", "--config", "c.conf", "-o", "x", "y", "--max-jobs", "3", "show"]
        and seen[0][-1] == "t.bst"
    )
    checks = run([element([])], cmd=["bst", "--max-jobs", "3", "build", "t.bst"])
    assert "max-jobs 3 (the capture's)" in checks[-1]["summary"]
    assert "the default" in run([element([])])[-1]["summary"]


def test_an_unlimited_hard_limit_is_silent_and_a_short_one_is_named():
    unlimited = dict(HOST, nofile_hard=resource.RLIM_INFINITY)
    assert not [c for c in run([element([])] * 5000, unlimited) if c["id"] == "jobserver-fds"]
    assert not [c for c in run([element([])] * 5000, dict(HOST, nofile_hard=6000)) if c["id"] == "jobserver-fds"]
    short = [c for c in run([element([])] * 5000, dict(HOST, nofile_hard=5100)) if c["id"] == "jobserver-fds"]
    assert [c["status"] for c in short] == ["fail"] and "lower bound" in short[0]["summary"]
    tiny = [c for c in run([element([])] * 5000, dict(HOST, nofile_hard=100)) if c["id"] == "jobserver-fds"]
    assert [c["status"] for c in tiny] == ["fail"]


def test_a_soft_limit_at_or_under_the_sub_pools_fd_is_named_as_token_c_defines_it(tmp_path, monkeypatch):
    """UX-1942: the soft limit the fit leaves, against token.c's SUBPOOL_FD; `ulimit -Hn` when the hard one binds."""
    monkeypatch.setattr(fdlimit, "open_fd_count", lambda limit=65536: 4)  # a fresh process's, not this worker's

    def fds(count, soft, hard):
        host = dict(HOST, nofile_soft=soft, nofile_hard=hard)
        return [c for c in run([element([])] * count, host) if c["id"] == "jobserver-fds"]

    hard = fds(1, 700, 700)
    assert [c["status"] for c in hard] == ["warn"] and "`ulimit -Hn`" in hard[0]["remedy"], hard
    soft = fds(1, 512, 20000)
    assert [c["status"] for c in soft] == ["warn"] and "`ulimit -n`" in soft[0]["remedy"], soft
    assert "fd 700" in soft[0]["summary"], soft
    assert fds(1, 701, 20000) == []
    # the tracer's fit raises the soft limit only under a plan, which the doctor is not given
    assert [c["status"] for c in fds(1000, 512, 20000)] == ["warn"], "no plan: no raise"
    real = pre.subpool_fd
    for define, verdict in (
        ("", "skip"),
        ("#define SUBPOOL_FD (600 + 100)\n", "skip"),
        ("#define SUBPOOL_FD 800\n", "warn"),
    ):
        (tmp_path / "token.c").write_text(f"int x;\n{define}")
        monkeypatch.setattr(pre, "subpool_fd", lambda: real(tmp_path / "token.c"))
        named = fds(1, 750, 20000)
        assert [c["status"] for c in named] == [verdict], (define, named)
        assert verdict == "warn" and "fd 800" in named[0]["summary"] or "SUBPOOL_FD" in named[0]["summary"], named


def test_fewer_usable_cpus_than_max_jobs_names_the_capacity_flag():
    named = [c for c in run([element([])], dict(HOST, cpus=2)) if c["id"] == "jobserver-cpus"]
    assert len(named) == 1 and "--jobserver-capacity" in named[0]["remedy"] and named[0]["row"] == "UX-1662"
    assert not [c for c in run([element([])]) if c["id"] == "jobserver-cpus"]


def test_memory_is_checked_only_against_a_baselines_peak_and_names_its_bound(tmp_path):
    assert [c["status"] for c in run([element([])]) if c["id"] == "jobserver-memory"] == ["skip"]
    samples = tmp_path / "host-samples.jsonl"
    rows = [{"schema": "x", "mem_total_kb": 1000}, {"mem_available_kb": 700}, {"mem_available_kb": 400}]
    samples.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    assert pre.baseline_peak(str(run_dir)) == 600 * 1024
    with samples.open("a", encoding="utf-8") as torn:
        torn.write('\n{"mem_available_kb": 1')  # an interrupted capture's last line
    assert pre.baseline_peak(str(run_dir)) == 600 * 1024
    tight = dict(HOST, memory=1000 * 1024, bound_by="cgroup")
    [mem] = [c for c in run([element([])], tight, baseline=str(run_dir)) if c["id"] == "jobserver-memory"]
    assert mem["status"] == "warn" and "own cgroup" in mem["summary"]
    [fine] = [
        c
        for c in run([element([])], dict(HOST, memory=2000 * 1024), baseline=str(run_dir))
        if c["id"] == "jobserver-memory"
    ]
    assert fine["status"] == "ok"


def test_every_row_the_findings_name_is_still_open_in_the_index():
    index = render_index()
    rows = {row for _, rows, _, _ in pre.HAZARDS.values() for row in rows.split()}
    assert rows >= {row for hazard, row, _ in EXPECTED.values() if hazard in pre.HAZARDS}
    closed = [row for row in sorted(rows) if not re.search(rf"^\| {row} \|", index, re.M)]
    assert closed == [], f"{closed} closed: re-read the preflight's finding for it"


@pytest.mark.skipif(
    not (shutil.which("bst") and shutil.which("bwrap")),
    reason="the preflight's live bst show needs bst, bwrap and buildstream-plugins",
)
def test_a_live_bst_show_over_stock_make_autotools_and_cmake_reads_clean(tmp_path):
    with bst_env(tmp_path / "home"):
        checks = pre.preflight(
            str(FIXTURES / "clean"), ["bst", "build", "make.bst", "autotools.bst", "cmake.bst"], host=lambda: HOST
        )
    if checks[0]["id"] == "jobserver-show" and "plugin" in checks[0]["summary"].lower():
        pytest.skip("the preflight's live bst show needs bst, bwrap and buildstream-plugins")
    assert [c for c in checks[:-1] if c["status"] in ("fail", "warn")] == []
    assert checks[-1]["summary"].startswith("no hazard in 4 elements' command text")
