"""A pytest plugin: what each worker still holds open, by the test file that left it, and a start with files already open.

    PYTHONPATH=docs/audits/data/round-376 FDLOG=DIR python3 -m pytest -p open_files -n 4 -m "not lab_root" tests
    python3 docs/audits/data/round-376/open_files.py DIR
    PYTHONPATH=docs/audits/data/round-376 HELD=1030 python3 -m pytest -p open_files -n0 FILE

DIR exists and is empty. HELD opens that many files on /dev/null in the test process first.
"""

import collections
import json
import os
import pathlib
import re
import sys

LOG, HELD, last = os.environ.get("FDLOG"), [], None


def look():
    out = {}
    for fd in os.listdir("/proc/self/fd"):
        try:
            out[fd] = os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            continue
    return out


def pytest_configure(config):
    HELD.extend(os.open("/dev/null", os.O_RDONLY) for _ in range(int(os.environ.get("HELD", "0"))))


def pytest_runtest_setup(item):
    global last
    last = look() if last is None else last  # None in xdist's controller, which runs no test


def pytest_runtest_logfinish(nodeid):
    global last
    now = look()
    if LOG and last is not None and now != last:
        new = {fd: name for fd, name in now.items() if last.get(fd) != name}
        row = {"test": nodeid, "held": len(now), "new": new, "gone": [fd for fd in last if fd not in now]}
        with open(f"{LOG}/{os.getpid()}", "a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")
    last = now if last is not None else None


def main(directory):
    files, held, most = collections.defaultdict(collections.Counter), [], []
    for path in sorted(pathlib.Path(directory).iterdir()):
        own, rows = {}, [json.loads(line) for line in path.read_text().splitlines()]
        for row in rows:
            for fd in row["gone"]:
                own.pop(fd, None)
            own.update({fd: (row["test"].split("::")[0], name) for fd, name in row["new"].items()})
        held.append(rows[-1]["held"])
        most.append(max(row["held"] for row in rows))
        for file, name in own.values():
            files[file][re.sub(r"[:/]\S*\d\S*", "", name) or "a path"] += 1
    print("held at the end, per worker:", held, "; most:", most)
    for file, kinds in sorted(files.items(), key=lambda one: -one[1].total())[:12]:
        print(f"{kinds.total():5}  {file}  {dict(kinds)}")


if __name__ == "__main__":
    main(sys.argv[1])
