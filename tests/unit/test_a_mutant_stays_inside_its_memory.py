"""UX-4100, UX-3381: a mutant that allocates without end ends itself, and a large module is read a part at a time."""

import pathlib
import subprocess
import sys
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_mutation
import process_tree

#: `mutmut` is installed for the weekly run alone; this has the four names the runner uses, as 3.10.0 has them.
FAKE = {
    "__init__.py": "",
    "state.py": "import types\n_state = types.SimpleNamespace(_covered_lines=None)\ndef state():\n    return _state\n",
    "configuration.py": "import pathlib\ndef get_mutants_dir():\n    return pathlib.Path('mutants')\n",
    "__main__.py": """
import sys
from mutmut.state import state
def store_lines_covered_by_tests():
    raise SystemExit("the part was not chosen")
def cli():
    store_lines_covered_by_tests()
    (path, lines), = state()._covered_lines.items()
    print("argv", *sys.argv[1:], "lines", path, min(lines), max(lines), len(lines))
""",
}

#: Takes 100 MB each 10 ms, to 3 GB; `setsid`, so that no group signal reaches it.
LOOPS = (
    "import os, time; os.setsid(); kept = []\nwhile len(kept) < 30:\n  kept.append(b'x' * 100_000_000); time.sleep(.01)"
)


def test_the_lines_reach_mutmuts_own_filter(tmp_path):
    (tmp_path / "mutmut").mkdir()
    for name, text in FAKE.items():
        (tmp_path / "mutmut" / name).write_text(text)
    argv = [sys.executable, str(REPO / "tools" / "dev_mutation_run.py"), "tools/m.py", "11-20", "run", "--max", "2"]
    done = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert done.stdout == f"argv run --max 2 lines {tmp_path / 'mutants' / 'tools' / 'm.py'} 11 20 10\n", done.stderr


def test_a_process_past_its_memory_is_ended_alone_and_named_and_the_run_goes_on(capfd):
    """The mutant that lost the runner's machine: the loop is ended, what is beside and above it is not."""
    run = f"""
import subprocess, sys
beside = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
print("mutant", subprocess.run([sys.executable, "-c", {LOOPS!r}]).returncode, "beside", beside.poll(), flush=True)
"""
    said = dev_mutation._mutate([sys.executable, "-c", run], 60, 400 << 20)
    assert said == "mutant -9 beside None\n"
    told = capfd.readouterr().err
    assert told.count("ended at") == 1 and "of 400: " in told and "kept = []" in told


def test_what_the_run_leaves_behind_ends_with_it_and_what_was_there_before_does_not():
    before = subprocess.Popen(["sleep", "60"])
    try:
        run = "import subprocess; print(subprocess.Popen(['sleep', '61'], start_new_session=True).pid)"
        left = int(dev_mutation._mutate([sys.executable, "-c", run], 30, 1 << 40))
        deadline = time.monotonic() + 5  # a SIGKILL is sent, not waited for
        while process_tree.identity(left) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert process_tree.identity(left) is None
        with pytest.raises(subprocess.TimeoutExpired):
            before.wait(timeout=0.5)
    finally:
        before.kill()
        before.wait()


def test_the_dead_ones_a_guard_leaves_do_not_gather_while_the_run_goes_on():
    """In the first trial with this they did: 82 processes after two minutes, each a zombie."""
    run = """
import os, subprocess, sys, time
me = os.getppid()
for _ in range(20):
    subprocess.run([sys.executable, "-c", "import subprocess; subprocess.Popen(['true'], start_new_session=True)"])
time.sleep(1.5)
kids = open(f"/proc/{me}/task/{me}/children").read().split()
print(sum(") Z " in open(f"/proc/{kid}/stat").read() for kid in kids))
"""
    assert int(dev_mutation._mutate([sys.executable, "-c", run], 60, 1 << 40)) <= 2


@pytest.mark.parametrize(("workers", "large"), [(2, False), (4, True)])
def test_a_module_is_run_under_a_limit_all_workers_fit_in(monkeypatch, tmp_path, workers, large):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "m.py").write_text(SOURCE)
    (tmp_path / "pyproject.toml").write_text("")
    argvs = []
    monkeypatch.setattr(dev_mutation, "REPO", tmp_path)
    monkeypatch.setattr(dev_mutation, "PYPROJECT", tmp_path / "pyproject.toml")
    monkeypatch.setattr(dev_mutation, "MUTANTS_DIR", tmp_path / "mutants")
    monkeypatch.setattr(dev_mutation, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(dev_mutation, "PART_WEIGHT", WEIGHT if large else 1 << 40)
    monkeypatch.setattr(dev_mutation, "guards_for", lambda module: ["tests/unit/test_a.py"])
    monkeypatch.setattr(dev_mutation, "_root_files", list)
    monkeypatch.setattr(dev_mutation, "_mutate", lambda *asked: argvs.append(asked) or "")
    monkeypatch.setattr(dev_mutation, "_run", lambda *_a, **_k: subprocess.CompletedProcess([], 0, stdout=""))
    run = dev_mutation.run_module("tools/m.py", workers, 60)
    ((argv, _seconds, memory),) = argvs
    total = int(next(line.split()[1] for line in open("/proc/meminfo") if line.startswith("MemTotal"))) * 1024
    assert 0 < workers * memory <= total / 2
    if large:
        first, last, _of = run["part"]
        assert argv[1:4] == ["tools/dev_mutation_run.py", "tools/m.py", f"{first}-{last}"]
    else:
        assert run["part"] is None and argv[1:3] == ["-m", "mutmut"]


#: One long function between short ones, a method, and lines in no function.
SOURCE = "import os\n\n\n" + "def a():\n    x = 1\n    return x\n\n\n" * 4
SOURCE += (
    "def long():\n" + "    x = 1\n" * 200 + "\n\nclass C:\n    def m(self):\n" + "        y = 2\n" * 60 + "\nZ = 1\n"
)
WEIGHT = 1_000_000


def _parts(monkeypatch, weight):
    monkeypatch.setattr(dev_mutation, "PART_WEIGHT", weight)
    parts = [dev_mutation.part_of(SOURCE)]
    while parts[-1] and len(parts) < 100 and (part := dev_mutation.part_of(SOURCE, parts[-1][1] + 1))[0] != 1:
        parts.append(part)
    return parts


def test_a_small_module_is_read_whole(monkeypatch):
    assert _parts(monkeypatch, 1 << 40) == [None]


def test_the_parts_cover_a_large_module_in_order_a_long_function_too(monkeypatch):
    parts = _parts(monkeypatch, WEIGHT)
    of = len(SOURCE.splitlines())
    assert [part[0] for part in parts] == [1, *(part[1] + 1 for part in parts[:-1])]
    assert parts[-1][1] == of and {part[2] for part in parts} == {of}
    long = 24 + 200  # its first line, and its body
    assert sum(24 <= first <= long for first, _last, _of in parts) > 2, "a function past the bound alone is not cut"
    whole = sum(len(line) for line in SOURCE.splitlines(keepends=True)[23:long])
    in_long = [last - first + 1 for first, last, _of in parts if first >= 24 and last <= long]
    assert in_long and all(lines * 10 * whole <= WEIGHT for lines in in_long)


def test_a_start_past_the_last_function_begins_again(monkeypatch):
    monkeypatch.setattr(dev_mutation, "PART_WEIGHT", WEIGHT)
    assert dev_mutation.part_of(SOURCE, len(SOURCE.splitlines()))[0] == 1
    assert dev_mutation.part_of(SOURCE, 10_000)[0] == 1


def test_the_row_names_the_part_and_the_next_run_starts_after_it(monkeypatch, tmp_path):
    monkeypatch.setattr(dev_mutation, "LEDGER", tmp_path / "mutation.md")
    monkeypatch.setattr(dev_mutation, "PART_WEIGHT", WEIGHT)
    starts = []

    def run_module(module, _workers, _seconds=None, start=1):
        starts.append(start)
        counts = {"caught": 1, "unread": 0, "survivors": 0}
        run = {"module": module, "guards": ["g"], "total": 2, "read": 2, "survivors": [], "counts": counts}
        return {**run, "part": dev_mutation.part_of(SOURCE, start)}

    monkeypatch.setattr(dev_mutation, "run_module", run_module)
    for date in ("2026-01-04", "2026-01-11"):
        dev_mutation.main(["--module", "tools/m.py", "--write", "--date", date])
    first, second = dev_mutation.part_of(SOURCE), dev_mutation.part_of(SOURCE, starts[1])
    text = dev_mutation.LEDGER.read_text(encoding="utf-8")
    assert starts == [1, first[1] + 1]
    assert f"| `tools/m.py` | lines 1-{first[1]} of {first[2]}: 2 of 2 |" in text
    assert f"| `tools/m.py` | lines {second[0]}-{second[1]} of {second[2]}: 2 of 2 |" in text
    assert dev_mutation.last_run(text) == {"tools/m.py": "2026-01-11"}


def _section(date, reading):
    row = f"| `tools/m.py` | {reading} | 1 | 1 | 1 | 0 | 0 |\n"
    return f"\n## {date}\n\n{row}\n| `tools/m.py` | `tools.m.x_f` (survived, e.g. `a`) | `t` |\n"


def test_a_module_read_in_part_stays_in_the_plan_untouched_until_its_last_line(monkeypatch, tmp_path):
    monkeypatch.setattr(dev_mutation, "REPO", tmp_path)
    ledger = _section("2026-01-04", "lines 1-90 of 200: 2 of 2")
    assert dev_mutation.plan([], ledger) == [], "a module that is gone"
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools/m.py").touch()
    assert dev_mutation.plan([], ledger) == ["tools/m.py"]
    assert dev_mutation.plan([], ledger + _section("2026-01-11", "lines 91-200 of 200: 2 of 2")) == []
    small = ledger + _section("2026-01-11", "2 of 2")
    assert dev_mutation.plan([], small) == [] and dev_mutation.next_lines(small) == {}, "read whole since"
