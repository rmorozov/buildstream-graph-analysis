"""UX-2753: `--no-progress` writes `os.environ`; an in-process `main` left it for every later test of the worker."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

LEAKS = "tests/unit/test_a_failed_copy_ends_no_other_copy.py"
PAIR = "an_analyzed_snapshot_that_lost_a_record or a_batch_per_frame"
READS = "tests/unit/test_no_shelling_phase_is_silent.py::TestTheLineCountsTheBatchesItMakes::test_a_batch_per_frame"


def test_a_snapshot_with_no_progress_leaves_the_next_test_its_line():
    source = (REPO / LEAKS).read_text(encoding="utf-8")
    assert '"--no-progress"' in source and "BGA_NO_PROGRESS" not in source, "the first file no longer leaks by itself"
    env = {key: value for key, value in os.environ.items() if not key.startswith(("PYTEST_", "BGA_NO_PROGRESS"))}
    argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist", "-k", PAIR]
    done = subprocess.run([*argv, LEAKS, READS], cwd=REPO, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout[-2000:]
