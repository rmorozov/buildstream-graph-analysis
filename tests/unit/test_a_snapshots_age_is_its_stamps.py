"""UX-4002: `prune --older-than` counts from the stamp, so a copied or restored store is pruned by when it was captured."""

import os
import re
import time
from datetime import datetime, timedelta, timezone

import pytest

from bga import run_store
from tools.bga_snapshot import _prune


def _snapshot(project, name, directory_age_days):
    path = os.path.join(run_store.runs_dir(project), name)
    os.makedirs(os.path.join(path, "run"))
    then = time.time() - directory_age_days * 86400
    os.utime(path, (then, then))
    return path


def _named(name):
    """`{20}` is the stamp of 20 days ago; formatted in the test, so every worker collects the same ids."""
    days = re.match(r"\{(\d+)\}", name)
    if not days:
        return name
    then = datetime.now(timezone.utc) - timedelta(days=int(days[1]))
    return then.strftime("%Y%m%dT%H%M%SZ") + name[days.end() :]


@pytest.mark.parametrize(
    "name, directory_age, goes",
    [
        ("{20}", 0, True),
        ("{20}-01", 0, True),
        ("{2}", 20, False),
        ("by-hand", 20, True),
        ("by-hand", 0, False),
        ("20269999T999999Z", 20, True),
        ("20269999T999999Z", 0, False),
    ],
)
def test_the_stamp_decides_and_a_name_without_one_keeps_the_directorys_date(tmp_path, name, directory_age, goes):
    project = str(tmp_path)
    path = _snapshot(project, _named(name), directory_age)
    for newest in ("zz1", "zz2"):  # @prev and @last
        _snapshot(project, newest, 0)

    _prune(project, keep=None, older_than=5, dry_run=False)

    assert os.path.isdir(path) is not goes


@pytest.mark.parametrize("zone", ["UTC-14", "UTC+11"])
def test_the_stamp_is_utc_wherever_the_reader_is(monkeypatch, zone):
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        assert run_store.stamp_time("19700102T000000Z-01") == 86400.0
    finally:
        monkeypatch.undo()
        time.tzset()
