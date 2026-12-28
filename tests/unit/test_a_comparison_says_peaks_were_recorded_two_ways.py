"""UX-3043: a pair captured on either side of the change to a command's own peak says that the recording moved it."""

import argparse
import json
import types

import pytest

from bga import cli, producer
from bga.compare import ComparisonResult
from bga.ingest import loader
from bga.report import text

NOW = producer.stamp()
#: What 0.8.0 stamped, and every build of that version until the change.
BEFORE = {"tool": "bga", "version": NOW["version"], "contracts": NOW["contracts"]}


def _delta(tmp_path, monkeypatch, pair, peaks_mb):
    stamps = dict(zip(("baseline", "candidate"), pair))

    def load(run_dir):
        context = types.SimpleNamespace(
            producer=stamps[run_dir.name], max_jobs=1, memory_budget_mb=None, host_memory_mb=64000
        )
        return context, types.SimpleNamespace(elements=[types.SimpleNamespace(uid="a.bst")]), None

    monkeypatch.setattr(loader, "load_all", load)
    args = argparse.Namespace(baseline="baseline", candidate="candidate")
    for label, peak in zip(("baseline", "candidate"), peaks_mb):
        path = tmp_path / f"{label}.json"
        path.write_text(json.dumps({"peak_memory": {"per_element": {"a.bst": {"peak_rss_kb": peak << 10}}}}))
        setattr(args, f"{label}_plane2", str(path))
    return cli._memory_envelope_delta(args)


@pytest.mark.parametrize(
    ("pair", "peaks", "said"),
    [
        ((BEFORE, NOW), (900, 40), "the baseline was"),
        ((None, NOW), (900, 40), "the baseline was"),
        ((NOW, BEFORE), (40, 900), "the candidate was"),
        ((BEFORE, None), (900, 40), None),
        ((NOW, NOW), (900, 40), None),
        ((BEFORE, NOW), (900, 900), None),
    ],
)
def test_the_note_stands_only_where_the_recording_can_have_moved_it(tmp_path, monkeypatch, pair, peaks, said):
    delta = _delta(tmp_path, monkeypatch, pair, peaks)
    assert (delta.get("recorded_differently") or "").startswith(said or "")
    assert ("recorded_differently" in delta) == (said is not None)


@pytest.mark.parametrize(("candidate", "shown"), [(NOW, 1), (BEFORE, 0)])
def test_the_text_says_it_beside_the_figure(tmp_path, monkeypatch, candidate, shown):
    result = ComparisonResult("b", "c", {}, {}, {}, None, None, {}, "no change", False)
    result.memory_envelope_delta = _delta(tmp_path, monkeypatch, (BEFORE, candidate), (900, 40))
    (line,) = (line for line in text.format_compare_text(result).splitlines() if "Memory envelope" in line)
    assert ("may be the recording" in line) == shown
