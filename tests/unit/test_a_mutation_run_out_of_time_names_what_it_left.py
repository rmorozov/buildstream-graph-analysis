"""UX-3140: a weekly mutation run given less time than its modules need publishes what it read and names the rest."""

import json
import pathlib
import re
import subprocess
import sys
import time

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_mutation

MODULES = [f"tools/m{n}.py" for n in range(6)]


def _run_of(module):
    counts = {"caught": 1, "unread": 0, "survivors": 1}
    survivors = [(f"{module}__mutmut_1", "survived")]
    return {"module": module, "guards": ["tests/unit/test_a.py"], "total": 2, "read": 2, "survivors": survivors, "counts": counts, "red": [], "why": ""}  # fmt: skip


@pytest.fixture
def clock(monkeypatch, tmp_path):
    """Every module takes 20 min of a fake clock; the slice each was given is kept."""
    now, slices = [0.0], []

    def run_module(module, max_children, seconds=None, start=1):
        slices.append(seconds)
        now[0] += 1200
        return _run_of(module)

    monkeypatch.setattr(dev_mutation, "run_module", run_module)
    monkeypatch.setattr(dev_mutation.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(dev_mutation, "LEDGER", tmp_path / "mutation.md")
    for module in MODULES:
        (tmp_path / module).parent.mkdir(exist_ok=True)
        (tmp_path / module).touch()
    monkeypatch.setattr(dev_mutation, "REPO", tmp_path)
    monkeypatch.setattr(dev_mutation, "touched_modules", lambda since: list(MODULES))
    return slices


def test_a_run_short_of_time_writes_a_row_per_finished_module_and_names_the_rest(clock):
    dev_mutation.main(["--since", "x", "--write", "--budget", "60", "--date", "2026-01-04"])
    text = dev_mutation.LEDGER.read_text(encoding="utf-8")
    assert re.findall(r"^\| `(\S+)` \| 2 of 2 ", text, re.M) == MODULES[:3]
    assert dev_mutation.left_over(text) == MODULES[3:]


def test_a_run_that_fits_leaves_nothing(clock):
    dev_mutation.main(["--since", "x", "--write", "--date", "2026-01-04"])
    text = dev_mutation.LEDGER.read_text(encoding="utf-8")
    assert "Left for" not in text and text.count(" 2 of 2 ") == len(MODULES)


def test_a_slice_is_an_even_share_of_what_is_left_and_never_past_the_end(clock):
    dev_mutation.run_all(MODULES[:2], 4, 4800)
    assert clock == [2400, 3600]
    clock.clear()
    dev_mutation.run_all(MODULES, 4, 1500)
    assert clock == [1200], "the floor, and 300 s left start nothing"
    clock.clear()
    dev_mutation.run_all(MODULES, 4, 500)
    assert clock == [500], "a budget under the floor is still the end"


def test_the_next_run_starts_with_what_was_left_even_untouched(clock, monkeypatch):
    dev_mutation.main(["--since", "x", "--write", "--budget", "60", "--date", "2026-01-04"])
    monkeypatch.setattr(dev_mutation, "touched_modules", lambda since: MODULES[:2])
    ledger = dev_mutation.LEDGER.read_text(encoding="utf-8")
    assert dev_mutation.plan(MODULES[:2], ledger) == MODULES[3:] + MODULES[:2]


def test_an_old_section_counts_only_a_module_whose_mutants_ran():
    ledger = (
        "## 2026-12-14\n\n| `tools/big.py` | `tools.big.x_f` (not checked x9, e.g. `a`) | `t` |\n"
        "| `tools/small.py` | `tools.small.x_f` (survived x2, e.g. `b`) | `t` |\n"
    )
    assert dev_mutation.last_run(ledger) == {"tools/small.py": "2026-12-14"}


def test_the_shards_cover_the_plan_once_and_a_cut_one_still_names_its_own(clock, tmp_path):
    files = [tmp_path / f"{n}.json" for n in (1, 2)]
    for n, path in enumerate(files, 1):
        dev_mutation.main(["--since", "x", "--shard", f"{n}/2", "--out", str(path)])
    shards = [json.loads(path.read_text()) for path in files]
    assert sorted(run["module"] for shard in shards for run in shard["runs"]) == MODULES
    assert not dev_mutation.LEDGER.exists(), "a shard writes no section of its own"
    cut = {"planned": MODULES, "runs": shards[1]["runs"][:1]}
    files[1].write_text(json.dumps(cut))
    dev_mutation.main(["--write", "--merge", *map(str, files), "--date", "2026-01-04"])
    assert dev_mutation.left_over(dev_mutation.LEDGER.read_text()) == [MODULES[3], MODULES[5]]


def test_a_shard_that_dies_in_its_first_module_has_kept_its_plan(clock, tmp_path, monkeypatch):
    def cut(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(dev_mutation, "run_module", cut)
    with pytest.raises(KeyboardInterrupt):
        dev_mutation.main(["--since", "x", "--out", str(tmp_path / "1.json")])
    assert dev_mutation.merge([tmp_path / "1.json"]) == ([], MODULES)


def test_the_job_that_merges_needs_no_pytest(tmp_path):
    """It installs nothing, and the plugin's names came with `import pytest`."""
    (tmp_path / "1.json").write_text(json.dumps({"planned": MODULES, "runs": [_run_of(MODULES[0])]}))
    script = f"import sys; sys.modules['pytest'] = None; sys.argv[1:] = ['--merge', {str(tmp_path / '1.json')!r}]"
    script += f"; import runpy; runpy.run_path({str(REPO / 'tools' / 'dev_mutation.py')!r}, run_name='__main__')"
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "Left for the next run: `tools/m1.py`" in done.stdout, done.stderr


def test_a_run_past_its_time_is_stopped_and_what_it_said_is_kept(monkeypatch):
    monkeypatch.setattr(dev_mutation, "GRACE_S", 1)
    script = (
        "import signal, time; signal.signal(signal.SIGINT, signal.SIG_IGN); print('here', flush=True); time.sleep(60)"
    )
    began = time.monotonic()
    said = dev_mutation._mutate([sys.executable, "-c", script], 2)
    assert time.monotonic() - began < 20
    assert said.splitlines()[0] == "here" and "out of its" in said.splitlines()[-1]


def test_a_process_a_guard_left_behind_does_not_hold_the_run(monkeypatch):
    script = "import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])"
    began = time.monotonic()
    assert dev_mutation._mutate([sys.executable, "-c", script], 40) == ""
    assert time.monotonic() - began < 30


def test_the_workflow_measures_inside_its_limit_and_outside_the_records_queue():
    workflow = yaml.safe_load((REPO / ".github/workflows/mutation.yml").read_text(encoding="utf-8"))
    measure, publish = workflow["jobs"]["mutate-touched"], workflow["jobs"]["publish"]
    text = json.dumps(measure)
    budget = int(re.search(r"inputs\.budget \|\| '(\d+)'", text).group(1))
    assert budget + 20 <= measure["timeout-minutes"] <= 360
    assert "concurrency" not in measure and publish["concurrency"] == "records"
    upload = next(step for step in measure["steps"] if "upload-artifact" in step.get("uses", ""))
    assert upload["if"] == "always()" and publish["if"] == "always()"
