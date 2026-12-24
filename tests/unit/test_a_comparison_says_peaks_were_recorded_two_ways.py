"""UX-3043: a pair captured on either side of the change to a command's own peak says that the recording moved it."""

import argparse
import json
import types

import pytest

from bga import cli, producer
from bga.compare import ComparisonResult
from bga.ingest import loader
from bga.report import text


def _delta(tmp_path, monkeypatch, versions, peaks_mb):
    stamps = dict(zip(("baseline", "candidate"), versions))

    def load(run_dir):
        stamp = {"version": stamps[run_dir.name]} if stamps[run_dir.name] else None
        context = types.SimpleNamespace(producer=stamp, max_jobs=1, memory_budget_mb=None, host_memory_mb=64000)
        return context, None, None

    monkeypatch.setattr(loader, "load_all", load)
    args = argparse.Namespace(baseline="baseline", candidate="candidate")
    for label, peak in zip(("baseline", "candidate"), peaks_mb):
        path = tmp_path / f"{label}.json"
        path.write_text(json.dumps({"peak_memory": {"per_element": {"a.bst": {"peak_rss_kb": peak << 10}}}}))
        setattr(args, f"{label}_plane2", str(path))
    return cli._memory_envelope_delta(args)


@pytest.mark.parametrize(
    ("versions", "peaks", "said"),
    [
        (("0.8.0", "0.9.0"), (900, 40), "the baseline was"),
        ((None, "0.9.0"), (900, 40), "the baseline was"),
        (("1.0.0", "0.7.2"), (40, 900), "the candidate was"),
        (("0.8.0", "0.7.2"), (900, 40), None),
        (("0.8.1", "0.9.0"), (900, 40), None),
        (("0.8.0", "0.9.0"), (900, 900), None),
    ],
)
def test_the_note_stands_only_where_the_recording_can_have_moved_it(tmp_path, monkeypatch, versions, peaks, said):
    delta = _delta(tmp_path, monkeypatch, versions, peaks)
    assert (delta.get("recorded_differently") or "").startswith(said or "")
    assert ("recorded_differently" in delta) == (said is not None)


def test_a_version_it_cannot_read_says_nothing():
    odd, new = ({producer.PRODUCER_KEY: {"version": name}} for name in ("local", "0.9.0"))
    assert producer.peak_note(odd, new) is None


@pytest.mark.parametrize(("newer", "shown"), [("0.9.0", 1), ("0.8.0", 0)])
def test_the_text_says_it_under_the_figure(tmp_path, monkeypatch, newer, shown):
    result = ComparisonResult("b", "c", {}, {}, {}, None, None, {}, "no change", False)
    result.memory_envelope_delta = _delta(tmp_path, monkeypatch, ("0.8.0", newer), (900, 40))
    lines = text.format_compare_text(result).splitlines()
    (at,) = (i for i, line in enumerate(lines) if "Memory envelope" in line)
    assert ("may be the recording" in lines[at + 1]) == shown
