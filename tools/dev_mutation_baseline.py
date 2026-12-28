"""`UX-3380`: the pytest plugin `dev_mutation.py` runs its guards under.

A guard that is red in the unmutated copy under `mutants/` says nothing about a mutant, and one is enough for `mutmut` to
stop before the first. The run before the mutants (`--bga-baseline`) records the red ones and exits 0; every later run leaves
them out.
"""

import time

#: In the copy's own root, which every pytest `mutmut` starts has as its rootdir.
RED = "red-in-the-copy.txt"
#: The tests the run before the mutants had no time for: they reach no function, so no mutant is read with them.
LATE = "not-reached.txt"


def _known(root):
    path = root / RED
    return set(path.read_text(encoding="utf-8").splitlines()) if path.exists() else set()


def pytest_addoption(parser):
    parser.addoption("--bga-baseline", action="store_true", help="record the red tests and exit 0")
    parser.addoption("--bga-seconds", type=float, default=0, help="start no test after this long (0: no limit)")


class _Recorder:
    def __init__(self, root):
        self.root = root
        self.red = set()

    def pytest_runtest_logreport(self, report):
        if report.failed:
            self.red.add(report.nodeid)

    def pytest_collectreport(self, report):
        if report.failed:
            self.red.add(report.nodeid)

    def pytest_sessionfinish(self, session):
        if self.red and int(session.exitstatus) == 1:
            red = sorted(_known(self.root) | self.red)
            (self.root / RED).write_text("".join(f"{n}\n" for n in red), encoding="utf-8")
            session.exitstatus = 0


class _Clock:
    """Registered last, so its hook is asked before pytest's own."""

    def __init__(self, root, seconds):
        self.late = root / LATE
        self.end = time.monotonic() + seconds

    def pytest_runtest_protocol(self, item):
        if time.monotonic() < self.end:
            return None
        with self.late.open("a", encoding="utf-8") as out:
            out.write(f"{item.nodeid}\n")
        return True


def pytest_configure(config):
    if seconds := config.getoption("--bga-seconds"):
        config.pluginmanager.register(_Clock(config.rootpath, seconds), "bga-mutation-clock")
    if config.getoption("--bga-baseline") and not hasattr(config, "workerinput"):
        config.pluginmanager.register(_Recorder(config.rootpath), "bga-mutation-recorder")


def pytest_collection_modifyitems(config, items):
    red = _known(config.rootpath)
    dropped = [i for i in items if i.nodeid in red]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = [i for i in items if i.nodeid not in red]
