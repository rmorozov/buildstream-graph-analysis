"""UX-3380: one guard red in the unmutated copy no longer stops a module's mutation run, and an unrun mutant is unread.

`mutmut` runs the guards twice on the unmutated copy and stops at the first red. The plugin cells run a real pytest over a
three-test tree; the module cells feed `run_module` a `mutmut` that prints what 3.10 prints, since CI installs none.
"""

import os
import pathlib
import subprocess
import sys
import types

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_mutation
import dev_mutation_baseline

GUARDS = "def test_green():\n    pass\n\n\ndef test_red():\n    assert 0\n"


@pytest.fixture
def guards(tmp_path):
    (tmp_path / "tools").mkdir()
    plugin = REPO / "tools" / "dev_mutation_baseline.py"
    (tmp_path / "tools" / plugin.name).write_text(plugin.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "test_a.py").write_text(GUARDS)
    (tmp_path / "test_b.py").write_text("import no_such_module\n")
    red = tmp_path / dev_mutation_baseline.RED

    def run(*args):
        env = {**os.environ, "PYTHONPATH": str(tmp_path)}
        argv = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "tools.dev_mutation_baseline", "--rootdir=.", *args]
        return subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)

    return run, red


def _baseline(workers, seconds=None, run="stats"):
    """The flags `mutmut` is really given, read from the configuration `run_module` writes."""
    config = dev_mutation._mutmut_config("tools/a.py", ["test_a.py"], workers, seconds)
    line = next(line for line in config.splitlines() if line.startswith(f"pytest_add_cli_args_{run}_run"))
    return dev_mutation.json.loads(line.split(" = ", 1)[1])


@pytest.mark.parametrize("workers", [0, 2])
def test_the_baseline_records_every_red_guard_and_exits_zero(guards, workers):
    run, red = guards
    done = run(*_baseline(workers))
    assert done.returncode == 0, done.stdout
    assert red.read_text().splitlines() == ["test_a.py::test_red", "test_b.py"], "a file that fails to import counts"


def test_a_recorded_guard_is_left_out_and_any_other_red_still_fails(guards):
    run, red = guards
    red.write_text("test_a.py::test_red\n")
    assert run("test_a.py").returncode == 0
    red.write_text("test_a.py::test_green\n")
    assert run("test_a.py").returncode == 1, "a mutant is killed by a guard that was green before it"


def test_a_second_baseline_keeps_what_the_first_recorded(guards):
    run, red = guards
    red.write_text("test_a.py::test_other\n")
    run(*_baseline(0))
    assert "test_a.py::test_other" in red.read_text().splitlines()


def test_the_second_run_passes_over_a_file_that_does_not_import(guards):
    run, _ = guards
    done = run(*_baseline(0, run="clean"))
    assert done.returncode == 0 and "2 tests collected" in done.stdout, done.stdout


@pytest.mark.parametrize("workers", [0, 2])
def test_guards_out_of_time_are_listed_and_the_mutants_still_run(guards, workers):
    """A module's 229 guard files took all of its 20 min, and no mutant ran."""
    run, red = guards
    (red.parent / "test_b.py").unlink()
    (red.parent / "test_a.py").write_text("def test_1():\n    assert 0\n\n\ndef test_2():\n    assert 0\n")
    late = red.parent / dev_mutation_baseline.LATE
    assert run(*_baseline(workers, seconds=3600)).returncode == 0 and not late.exists()
    red.unlink()
    done = run(*_baseline(workers, seconds=0.003))
    assert done.returncode in (0, 5), done.stdout
    assert sorted(late.read_text().splitlines()) == ["test_a.py::test_1", "test_a.py::test_2"]
    assert not red.exists(), "neither ran"


def test_the_guards_run_quickest_first(monkeypatch, tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "ci_reference.json").write_text('{"files": {"a": 9, "b": 1}}')
    monkeypatch.setattr(dev_mutation, "REPO", tmp_path)
    assert '["new", "b", "a"]' in dev_mutation._mutmut_config("tools/a.py", ["a", "b", "new"], 2)


def test_the_copy_has_the_files_of_the_tree_s_root(monkeypatch):
    """A copy without the `Makefile` failed a guard at import in five modules of eleven."""
    listing = types.SimpleNamespace(stdout="Makefile\nbga/x.py\npyproject.toml\nsetup.py\n")
    monkeypatch.setattr(dev_mutation, "_run", lambda argv, **_: listing)
    assert 'also_copy = ["Makefile", "setup.py"]' in dev_mutation._mutmut_config("tools/a.py", ["a"], 2)


@pytest.fixture
def module_run(monkeypatch, tmp_path):
    """`run_module` over a `mutmut` whose `run` says `said`, whose `results` say `results`, and that leaves `red` out."""
    monkeypatch.setattr(dev_mutation, "PYPROJECT", tmp_path / "pyproject.toml")
    monkeypatch.setattr(dev_mutation, "MUTANTS_DIR", tmp_path / "mutants")
    monkeypatch.setattr(dev_mutation, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(dev_mutation, "guards_for", lambda module: ["tests/unit/test_a.py"])
    dev_mutation.PYPROJECT.write_text("[project]\n")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "a.py").write_text("def f():\n    return 1\n")
    monkeypatch.setattr(dev_mutation, "REPO", tmp_path)

    def go(said, results, red=(), late=()):
        def mutate(argv, *_):
            (tmp_path / "mutants").mkdir(exist_ok=True)
            for name, tests in ((dev_mutation_baseline.RED, red), (dev_mutation_baseline.LATE, late)):
                if tests:
                    (tmp_path / "mutants" / name).write_text("".join(f"{test}\n" for test in tests))
            return said

        monkeypatch.setattr(dev_mutation, "_mutate", mutate)
        monkeypatch.setattr(dev_mutation, "_run", lambda argv, **_: types.SimpleNamespace(stdout=results))
        got = dev_mutation.run_module("tools/a.py", 2)
        assert dev_mutation.PYPROJECT.read_text() == "[project]\n"
        return got

    return go


def test_an_unrun_mutant_is_unread_and_no_survivor(module_run):
    got = module_run(
        "Running mutation testing\nstopped\n",
        "    tools.a.x_f__mutmut_1: killed\n    tools.a.x_f__mutmut_2: survived\n    tools.a.x_g__mutmut_1: not checked\n",
        red=["tests/unit/test_a.py::test_git"],
    )
    assert got["survivors"] == [("tools.a.x_f__mutmut_2", "survived")]
    assert (got["total"], got["read"], got["red"]) == (3, 2, ["tests/unit/test_a.py::test_git"])
    assert dev_mutation.render_reading(got) == "| `tools/a.py` | 2 of 3 (stopped) | 1 | 1 | 1 | 1 | 0 |\n"


def test_a_module_mutmut_gave_up_on_says_why_instead_of_filing_every_mutant(module_run):
    got = module_run(
        "1 failed\nfailed to collect stats. runner returned 1\n", "    tools.a.x_f__mutmut_1: not checked\n"
    )
    assert got["survivors"] == []
    assert "0 of 1 (failed to collect stats. runner returned 1)" in dev_mutation.render_reading(got)


def test_a_module_no_guard_calls_is_still_all_survivors(module_run):
    said = f"Stopping early, because we {dev_mutation._NO_GUARD_REACHES}. It seems\n"
    got = module_run(said, "    tools.a.x_f__mutmut_1: not checked\n")
    assert got["survivors"] == [("tools.a.x_f__mutmut_1", "no tests")]


def test_no_guard_calls_it_is_not_said_with_guards_not_reached(module_run):
    """A module read 8,466 of 8,466 with none killed: 4,489 of its tests had not started."""
    said = f"Stopping early, because we {dev_mutation._NO_GUARD_REACHES}. It seems\n"
    got = module_run(said, "    tools.a.x_f__mutmut_1: not checked\n", late=["t::a", "t::b"])
    assert (got["survivors"], got["read"], got["why"]) == ([], 0, "2 of its tests not reached")
    results = "    tools.a.x_f__mutmut_1: no tests\n    tools.a.x_g__mutmut_1: killed\n"
    got = module_run("13.24 mutations/second\n", results, late=["t::a"])
    assert (got["survivors"], got["read"]) == ([], 1)


def test_a_row_names_a_few_guards_and_counts_the_rest():
    guards = [f"tests/unit/test_{n}.py" for n in range(200)]
    row = dev_mutation.render_row(
        {"module": "tools/big.py", "guards": guards, "survivors": [("tools.big.x_f__mutmut_1", "survived")]}
    )
    assert "and 195 more" in row and len(row) < 400, row
