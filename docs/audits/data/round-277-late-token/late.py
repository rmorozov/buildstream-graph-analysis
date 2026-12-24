"""`late.py TREE RUNS VERSION`: is a token missing as `make -f own.mk quiet` ends late, or lost?

Twelve cells of `UX-2758`'s width-line test at once beside twelve burners, on a pool of three. Each is read as make ends,
then every 0.5 ms for up to 5 s, and once more 0.2 s after that. TREE is the checkout under test; the cell is this one's.
"""

import concurrent.futures
import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import time

TREE, RUNS, VERSION = sys.argv[1], int(sys.argv[2]), sys.argv[3]
AT_ONCE = BURNERS = 12
HERE = pathlib.Path(__file__).resolve().parents[4]
sys.path[:0] = [TREE, f"{TREE}/tests/unit", f"{TREE}/tests"]
del sys.argv[1:]
test = HERE / "tests" / "unit" / "test_a_wrapped_make_ends_as_it_does_with_no_pool.py"
spec = importlib.util.spec_from_file_location("cells", test)
cells = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cells)


def tools(where):
    gate = str(where / "jsgate.so")
    subprocess.run(cells.prebuilt.jsgate_argv(cells.prebuilt.compiler()[0], gate), check=True, capture_output=True)
    shim = pathlib.Path(cells.jobserver_peak.pinned_make(cells.VERSIONS[VERSION]())).read_text()
    (where / "bin").mkdir()
    (where / "bin" / "make").write_text(shim.replace('--argv0 "$0"', "--argv0 make"))
    (where / "bin" / "make").chmod(0o755)
    return where / "bin", (cells.token_fault.build_helper(), gate)


def one(where, make_dir, built, i):
    """(status, tokens as make ended, ms until all three were home, tokens at the end)"""
    cell = cells._Cell(where, f"c{i}", make_dir, built)
    status = cell.start("ulimit -f 20; exec make -f own.mk quiet 2>>err").wait()
    start, first = time.monotonic(), cell.left()
    while cell.left() != 3 and time.monotonic() - start < 5:
        time.sleep(0.0005)
    spent = (time.monotonic() - start) * 1000
    time.sleep(0.2)
    last = cell.left()
    cell.close()
    return status, first, spent, last


with tempfile.TemporaryDirectory() as tmp:
    where = pathlib.Path(tmp)
    make_dir, built = tools(where)
    burners = [subprocess.Popen([sys.executable, "-c", "while 1: pass"]) for _ in range(BURNERS)]
    try:
        with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
            rows = list(pool.map(lambda i: one(where, make_dir, built, i), range(RUNS)))
    finally:
        for burner in burners:
            burner.kill()
            burner.wait()
late = [spent for _, first, spent, _ in rows if first != 3]
print(
    f"make {VERSION}: {RUNS} runs, {len(late)} late, longest {max(late, default=0):.1f} ms,",
    f"{sum(r[3] < 3 for r in rows)} lost, {sum(r[3] > 3 for r in rows)} minted, {sum(r[0] != 0 for r in rows)} not 0",
)
