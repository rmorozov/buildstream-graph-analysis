"""UX-1701: a real `Pool` stopped on the main thread, a SIGINT landing at each check point its stop passes, one per
run, found again by site and hit: the stop and the `__exit__` after it end inside 10 s, and the controller and
the broker each leave a final or an error row - in the stop itself once their step began, else in the `__exit__`."""

import json
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"
)

_WALK = """
import faulthandler, json, os, signal, sys
from tests import checkpoint_walk
from tools.jobserver.lifecycle import Pool, PoolSpec

def callers(signum, _frame):
    raise KeyboardInterrupt(signum)

for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig, callers)
base, elements = sys.argv[1], {f"e{i}.bst": "cmake" for i in range(3)}

def started(name):
    scratch = os.path.join(base, name)
    os.makedirs(scratch)
    ledger = os.path.join(scratch, "ledger.jsonl")
    pool = Pool(PoolSpec(4, scratch, ledger_path=ledger, elements=elements, plan={e: i for i, e in enumerate(elements)}, admission=True))
    pool.__enter__()
    return pool, ledger

def unrecorded(ledger):
    rows = []
    for line in open(ledger, encoding="utf-8"):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    seen = {(row.get("event"), row.get("source") or row.get("loop")) for row in rows if isinstance(row, dict)}
    loops = (("pool", "controller"), ("broker", "broker"))
    return [loop for loop, source in loops if ("final", source) not in seen and ("error", f"{loop}-stop") not in seen]

def closed(pool):
    for _ in range(3):
        try:
            pool.__exit__(None, None, None)
            return
        except BaseException:
            continue

pool, _ = started("points")
points = checkpoint_walk.hits_of(pool.stop)
closed(pool)
wrong = []
for n, ((code, at), k) in enumerate(points):
    where = f"{code.co_qualname} {code.co_filename.rsplit('/', 1)[-1]}:{at} hit {k}"
    print("point", n, where, file=sys.stderr, flush=True)  # a hang's stack follows the point it hung at
    pool, ledger = started(str(n))
    faulthandler.dump_traceback_later(10, exit=True)
    checkpoint_walk.run(pool.stop, checkpoint_walk.at_hit((code, at), k, signal.SIGINT), "thread")
    begun = set(pool._teardown._begun) if pool._teardown is not None else set()
    if late := [loop for loop in unrecorded(ledger) if loop in begun]:
        wrong.append(f"{where}: {late} began their stop and wrote no final or error row in it")
    closed(pool)  # as `with Pool(...)` does: a stop cut before its first step is run again here
    faulthandler.cancel_dump_traceback_later()
    if missing := unrecorded(ledger):
        wrong.append(f"{where}: no final or error row from {missing}")
print(json.dumps({"points": len(points), "wrong": wrong}))
"""


def test_a_sigint_at_any_site_of_pool_stop_still_ends_it_with_each_verdict(tmp_path):
    done = subprocess.run(
        [sys.executable, "-c", _WALK, str(tmp_path)],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-4000:]
    walked = json.loads(done.stdout.splitlines()[-1])
    assert walked["points"] > 300, walked  # the stop's own points, not an early exit
    assert not walked["wrong"], walked["wrong"][:5]
