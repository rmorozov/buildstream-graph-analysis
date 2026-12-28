"""UX-2714: an anonymized bundle's raw logs carry no real date: every stamp and epoch moves by the wall shift of the
other members, and the residue scan refuses a day that is left."""

import datetime
import gzip
import json
import pathlib
import re

import pytest

from bga import anonymize, bundle, log_dates
from tests.unit.test_a_jobserver_capture_exports_anonymized import _decoded
from tests.unit.test_an_anonymized_bundle_trips_on_a_leftover_name import KEY, _snapshot

START = 1797967058  # 2026-12-22T19:17:38Z
NEW_YEAR = log_dates.CANONICAL_S

#: line -> what the export makes of it, for a capture that starts at START; `f-` stands for any pseudonym.
LINES = {
    "[wrapper][2026-12-22 19:17:41,755] INFO: x.c": "[wrapper][2000-01-01 00:00:03,755] INFO: f-",
    "[wrapper][2027-01-02 19:17:38,000] INFO": "[wrapper][2000-01-12 00:00:00,000] INFO",
    "[wrapper][2026-12-22 19:17:41,755] INFO: bga-clocks start wall=1797967060.75 monotonic=2026.97": (
        "[wrapper][2000-01-01 00:00:03,755] INFO: bga-clocks f- wall=946684802.75 monotonic=2026.97"
    ),
    "START pid=2026 ppid=1 ts=1797967060.5 start=20261222": "START pid=2026 ppid=1 ts=946684802.5 start=20261222",
    "[wrapper][2027-03-02 19:17:38,000] INFO: bga-clocks end wall=1804101458.5": (
        "[wrapper][2000-01-01 19:17:38,000] INFO: bga-clocks f- wall=946684800.5"
    ),
    # what a build prints is not the capture's own: a public date shifted would give the shift away
    "Session Start: Tuesday, 22-12-2026 at 19:17:40": "Session f-: f-, 2000-01-01 f- 19:17:40",
    "wall=1797967060.75 start=1797967058 exit=2026 1797967060:12": (
        "wall=946684800.75 start=946684800 exit=2000 946684800:12"
    ),
    "2026-12-22 19:17:41 1797967060756": "2000-01-01 19:17:41 946684800000",
    "2025-12-30 10:00:00 SOURCE_DATE_EPOCH=1767088800": "2000-01-01 10:00:00 m-=946684800",
    "2019-03-04 10:20:30": "2000-01-01 10:20:30",
    "Tue Dec 22 07:18:04 PM UTC 2026": "2000-01-01 07:18:04 f- f- 2000",
    "Tue 22 Dec 19:18:04 +00 2026": "2000-01-01 19:18:04 +00 2000",
    "DEC 22nd, 2026 December 2026": "2000-01-01, 2000 2000-01-01 2000",
    "root 5 Dec 22 19:18 a.c": "f- 5 2000-01-01 19:18 f-",
    "(2026-12-22) 20261222, 20261222191804 '22.12.2026'": "(2000-01-01) 2000-01-01, 2000-01-01 '2000-01-01'",
    "12-22-2026 12.22.2026 26-12-22 -2026-12-22": "2000-01-01 2000-01-01 2000-01-01 2000-01-01",
    "261222 2612221918 22122026 12222026": "2000-01-01 2000-01-01 2000-01-01 2000-01-01",
    "lib:2026-12-22:x 12.2026 2026 12 22": "f-:2000-01-01:f- 2000-01-01 2000-01-01",
    "built=2026-12-22 start=2026-12-22 2025 2027": "m-=2000-01-01 start=2000-01-01 2000 2000",
}
#: A time since boot, a counter, an id, a version and a duration are no date.
KEPT = [
    "START pid=1797967058 ppid=1 ts=296.314 run_ns=1797967058 maxrss_kb=20261222 minflt=2026",
    "2.8.2 13.3.0 47 00:00:03 1234567890 2048 2612 123456 1.0.0",
    "[00:00:01][        ] SUCCESS Loading elements",
    "[2000-01-01 00:00:03,1] INFO",
]


class _Bare:
    """The export's `line` without a snapshot: the two passes round the tokenizer."""

    def __init__(self, tmp_path, seconds):
        self.dates = log_dates.WallShift(seconds)
        self.pmap = anonymize.PseudonymMap(str(tmp_path / "map.json"))

    def __call__(self, line):
        out = anonymize.tokenize_line(self.dates.shifted(line), KEY, self.pmap, frozenset())
        return re.sub(r"\b([fmd])-[\w-]+(?:\.[\w-]+)?", r"\1-", self.dates.undated(out))


@pytest.mark.parametrize("line", LINES)
def test_a_date_moves_with_the_capture_or_is_replaced(line, tmp_path):
    assert _Bare(tmp_path, START - NEW_YEAR)(line) == LINES[line]


@pytest.mark.parametrize("line", KEPT)
def test_what_is_no_date_stays(line, tmp_path):
    assert _Bare(tmp_path, START - NEW_YEAR)(line) == line


def test_with_no_wall_clock_in_the_capture_every_date_is_replaced(tmp_path):
    line = "[wrapper][2026-12-22 19:17:38,1] INFO: bga-clocks end wall=1797967059.5"
    assert _Bare(tmp_path, None)(line) == "[wrapper][2000-01-01 19:17:38,1] INFO: bga-clocks f- wall=946684800.5"
    assert _Bare(tmp_path, None)("1551694830 2019") == "946684800 2000"


def test_an_extension_that_is_a_year_is_not_kept(tmp_path):
    pmap = _Bare(tmp_path, None).pmap
    names = ["/src/backup.2026", "app.v2026", "app.2026a", "libz.so.6", "x.c"]
    out = [anonymize.pseudonymize_identifier(name, KEY, pmap) for name in names]
    assert [name.rpartition(".")[2] for name in out if "." in name] == ["6", "c"], out


def test_a_name_and_a_command_with_a_date_are_left_to_the_tokenizer():
    dates = log_dates.WallShift(START - NEW_YEAR)
    line = "element=20261222.bst /src/2026-12-22/x cmd=make D=2026-12-22 1797967058"
    assert dates.shifted(line) == line
    assert dates.undated("x cmd=make 2026-12-22") == "x cmd=make 2026-12-22"


def _log(start_s: int) -> dict:
    stamp = datetime.datetime.fromtimestamp(start_s, datetime.timezone.utc)
    tail = "element=lib-a.bst inv=1"
    return {
        "build.log": f"[wrapper][{stamp:%Y-%m-%d %H:%M:%S},000] INFO: bga-clocks start wall={start_s}.250000 monotonic=5.5\n",
        "capture-context.txt": f"captured {stamp:%a %b %d %H:%M:%S} UTC {stamp:%Y} on {stamp:%Y-%m-%d}\n",
        "plane2.log.gz": f"START pid=2 ppid=1 ts={start_s}.500000 {tail} cmd=cc -c x.c\n",
    }


def _export(tmp_path) -> tuple[int, dict, int]:
    """(the seconds the trace moved by, the decoded bundle, the instant the logs name)."""
    snapshot = pathlib.Path(_snapshot(tmp_path / "project", "with_timeline"))
    first_us = min(span["ts_us"] for span in json.loads((snapshot / "run/trace.json").read_text())["spans"])
    for name, text in _log(first_us // 10**6 + 1).items():
        data = text.encode()
        (snapshot / name).write_bytes(gzip.compress(data) if name.endswith(".gz") else data)
    pmap = anonymize.PseudonymMap(str(tmp_path / "anon" / "map.json"))
    out = str(tmp_path / "out.tar.gz")
    members = _decoded(bundle.export_anonymized(str(snapshot), KEY, pmap, out, approve=lambda screen: True)[0])
    trace = next(text for name, text in members.items() if name.endswith("trace.json"))
    return (
        (first_us - min(span["ts_us"] for span in json.loads(trace)["spans"])) // 10**6,
        members,
        first_us // 10**6 + 1,
    )


def test_the_three_raw_logs_move_with_the_trace(tmp_path):
    shift, members, start = _export(tmp_path)
    assert shift > 700_000_000
    texts = {name.split("/", 1)[1]: text for name, text in members.items() if "/" in name}
    assert f"wall={start - shift}.250000 monotonic=5.5" in texts["build.log"]
    assert f"ts={start - shift}.500000" in texts["plane2.log.gz"]
    assert "[wrapper][2000-01-01 " in texts["build.log"] and "2000-01-01" in texts["capture-context.txt"]
    year = str(1970 + start // 31556952)
    for name in ("build.log", "capture-context.txt", "plane2.log.gz"):
        assert year not in texts[name] and str(start)[:6] not in texts[name], texts[name]


def test_a_day_left_in_a_log_refuses_the_export(tmp_path, monkeypatch):
    for step in ("shifted", "undated"):
        monkeypatch.setattr(log_dates.WallShift, step, lambda self, line: line)
    monkeypatch.setattr(anonymize, "tokenize_line", lambda text, *args, **kwargs: text)
    with pytest.raises(bundle.BundleError, match=r"residue scan[\s\S]*20\d\d-\d\d-\d\d"):
        _export(tmp_path)


def test_the_scan_looks_for_every_day_a_long_build_can_reach():
    days = log_dates.WallShift(START - NEW_YEAR).spellings()
    assert {"2026-12-21", "2026-12-22", "2027-01-02", "22-12-2026", "12-22-2026"} <= days
    assert log_dates.WallShift().spellings() == set()
