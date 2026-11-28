"""UX-1398: a run-context without `host_physical_cores` reads `cpu: N logical, M cores` from the capture-context beside it.

fdsdk's August capture `953683fb-cold-b4j4-36850726112` has `host_cpu_count` 4 and no physical count; its
`capture-context.txt` says `cpu: 4 logical, 2 cores`, and the moved-work bound divides by the 2.
"""

from bga.ingest.loader import load_all
from tests.unit.test_an_edge_what_if_splits_removed_from_moved_work import (
    REORDER,
    REORDER_CPU,
    REORDER_EDGES,
    whatif,
    write_run,
)

LINE = "nproc=4\ncpu: 4 logical, 2 cores, 1 socket, AMD EPYC 7763 64-Core Processor\nbuilders=4\n"


def test_an_older_run_reads_its_cores_from_the_capture_beside_it(tmp_path, capsys):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, REORDER_CPU, physical=None)
    (tmp_path / "capture-context.txt").write_text(LINE)
    assert load_all(run)[0].host_physical_cores == 2
    projected = whatif(capsys, run, ("x.bst", "h.bst"))
    assert (projected["moved_bound_cores"], projected["moved_bound_cores_source"]) == (2, "host_physical_cores")
    assert projected["moved_bound_us"] == 0


def test_the_run_context_s_own_count_wins(tmp_path):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=8, logical=8)
    (tmp_path / "capture-context.txt").write_text(LINE)
    assert load_all(run)[0].host_physical_cores == 8


def test_no_capture_context_leaves_the_count_unknown(tmp_path):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=None)
    (tmp_path / "capture-context.txt").write_text("cpu: unreadable\n")
    assert load_all(run)[0].host_physical_cores is None


def test_a_capture_context_in_the_run_dir_is_read(tmp_path):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=None)
    (run / "capture-context.txt").write_text(LINE)
    assert load_all(run)[0].host_physical_cores == 2


def test_a_run_dir_capture_context_without_a_cpu_line_falls_through_to_the_parent(tmp_path):
    run = write_run(tmp_path, REORDER, REORDER_EDGES, physical=None)
    (run / "capture-context.txt").write_text("nproc=4\n")
    (tmp_path / "capture-context.txt").write_text(LINE)
    assert load_all(run)[0].host_physical_cores == 2
