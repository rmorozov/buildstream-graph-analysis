"""`UX-1125`: a junit with a failing file appends `{file, sha, round}`; a green one appends nothing.

`UX-4101`: it reads the red runs of every head the pull request had, not of its last, which is always green."""

import io
import pathlib
import sys

import pytest

from tests import actions_api

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import dev_guard_prices
import dev_red_ledger

JUNIT = """<testsuites><testsuite>
<testcase classname="tests.unit.test_a" name="test_one"/>
<testcase classname="tests.unit.test_b.TestB" name="test_two">{body}</testcase>
</testsuite></testsuites>"""


def _junit(body):
    return io.BytesIO(JUNIT.format(body=body).encode())


def _file_of(classname):
    return "/".join(classname.split(".")[:3]).replace("/TestB", "") + ".py"


def test_a_red_junit_appends_one_entry():
    files = dev_red_ledger.failing_files(_junit('<failure message="x"/>'), file_of=_file_of)
    assert files == ["tests/unit/test_b.py"]
    assert dev_red_ledger.append([], files, "abc", 152) == [
        {"file": "tests/unit/test_b.py", "sha": "abc", "round": 152}
    ]


def test_a_green_junit_appends_none():
    files = dev_red_ledger.failing_files(_junit(""), file_of=_file_of)
    assert files == []
    assert dev_red_ledger.append([], files, "abc", 152) == []


def test_an_error_counts_and_a_repeat_sha_is_not_appended_twice():
    files = dev_red_ledger.failing_files(_junit('<error message="x"/>'), file_of=_file_of)
    once = dev_red_ledger.append([], files, "abc", 152)
    assert dev_red_ledger.append(once, files, "abc", 152) == once


def test_the_last_catch_is_the_latest_round_and_feeds_the_prices():
    ledger = [{"file": "t.py", "sha": "a", "round": 3}, {"file": "t.py", "sha": "b", "round": 9}]
    assert dev_red_ledger.last_catch(ledger) == {"t.py": 9}
    rows = dev_guard_prices.proposals({"t.py": 5.0}, {"t.py": [("UX-1", "named")]}, {"t.py": 9}, 30, 10)
    assert rows[0][4] == "scheduled lane"


def test_an_absent_ledger_reads_unrecorded(monkeypatch):
    def missing(_path):
        raise FileNotFoundError

    monkeypatch.setattr(dev_guard_prices.dev_records, "load", missing)
    assert dev_guard_prices.recorded_catches() == {}


class TestThePullRequestsHeads:
    """`UX-4101`. The pull request is `H1`, `H2`, `H3`, merged at `H3`; `S1` is of the one it was stacked on."""

    PULL = {
        "number": 7,
        "created_at": "2026-01-02T00:00:00Z",
        "head": {"sha": "H3", "ref": "lane", "repo": {"id": 1}},
        "merged_at": "2026-01-05T00:00:00Z",
    }
    RED, GREEN = {"tests.unit.test_a": "failure"}, {"tests.unit.test_a": None}

    @pytest.fixture
    def api(self):
        return actions_api.Api(
            pull=self.PULL, commits=[("S1", "2026-01-01T00:00:00Z"), ("H1", ""), ("H2", ""), ("H3", "")]
        )

    def _catches(self, api):
        found = dev_red_ledger.Runs("o/r", "t", api.get, api.download).catches("S")
        return dev_red_ledger.files_of(found, file_of=_file_of)

    @pytest.mark.parametrize("conclusion", ["failure", "cancelled"])
    @pytest.mark.parametrize("head", ["H1", "S1", "forced away"])
    def test_a_red_on_an_earlier_head_is_read(self, api, head, conclusion):
        api.run(
            1, head, conclusion, [("junit-shard-1", self.RED)], branch="lane" if head == "forced away" else "another"
        )
        api.run(2, "H3", "success", [("junit-shard-1", self.GREEN)])
        assert self._catches(api) == ["tests/unit/test_a.py"]

    def test_a_pull_request_with_no_red_run_has_no_catch(self, api):
        api.run(1, "H1", "success", [("junit-shard-1", self.GREEN)])
        api.run(2, "elsewhere", "failure", [("junit-shard-1", self.RED)], branch="another")
        api.run(4, "a fork's", "failure", [("junit-shard-1", self.RED)], fork=2)  # its branch has the same name
        api.run(5, "the next one's", "failure", [("junit-shard-1", self.RED)], at="2026-01-06T00:00:00Z")
        api.run(3, "before", "failure", [("junit-shard-1", self.RED)], at="2026-01-01T12:00:00Z")
        assert self._catches(api) == []

    def test_an_expired_artifact_and_one_that_is_no_junit_are_left_out(self, api):
        api.run(1, "H1", "failure", [("junit-shard-1", self.RED, True), ("other", self.RED)])
        assert self._catches(api) == []

    def test_every_page_of_a_listing_is_read(self, api):
        for number in range(1, 251):
            api.run(number, "elsewhere", "failure", [], branch="another")
        api.run(251, "H1", "failure", [("junit-shard-1", self.RED)])
        assert self._catches(api) == ["tests/unit/test_a.py"]

    def test_two_red_heads_record_a_file_once(self, api):
        for number, head in ((1, "H1"), (2, "H2")):
            api.run(number, head, "failure", [("junit-shard-1", self.RED)])
        ledger = dev_red_ledger.append([], self._catches(api) * 2, "S", 9)
        assert ledger == [{"file": "tests/unit/test_a.py", "sha": "S", "round": 9}]
