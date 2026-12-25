"""UX-3182's Proof: `bga capture run --bst-patch jobserver --jobserver-farm N` over a stand-in farm on this host.

    ../stage_cpp_toolchain.sh; PATH=$PATH:VENV/bin python3 farm.py OUT ARM...

The farm is a second buildbox-casd on TCP with an empty store, 64 jobs, `sleep 1` before each action. The project is examples/19
with three elements ready at once: `giant.bst` (recc), `relay.bst` (recc under `make -j16`, a relay) and `neighbour.bst` (no
recc). One line an arm; OUT/ARM keeps the logs, the ledger and the report, and loses its caches. `bst-examples` runs `stop`
and reads it with `check_shape_property.py farm-loans` (UX-2278). OUT must share a filesystem with this directory (`cp -al`).

arms: loan        24 farm tokens
      busy        the same beside three processes that only burn CPU
      one         1 farm token
      kill        a waiting client of relay.bst, then its make, are KILLed while loans are out
      make        giant.bst's own make, a plain one, is KILLed
      makeoff     that make alone, KILLed with no farm at all: what the books read today
      stop        the farm fails every action from 60 on; the project falls back
      fault       the same with no fallback, then the build again with the farm up
      refuse      the farm fails every action; the project falls back
      cacheonly   the action cache alone, no execution-service
      noflag      the three services and no --jobserver-farm: whole elements, as bst does today
      aarch64     an element of another ISA beside giant.bst
"""

import collections
import contextlib
import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

X = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(os.path.dirname(X))
sys.path[:0] = [X, R]
import shared_cache

FARM = """remote-execution:
  {execution}
  storage-service: {{url: "http://127.0.0.1:{port}"}}
  action-cache-service: {{url: "http://127.0.0.1:{port}", push: true}}
"""
BUILD = """cache: {quota: 3G, reserved-disk-space: 500M}
build: {max-jobs: 4}
scheduler: {on-error: continue}
"""
EXECUTION = 'execution-service: {{url: "http://127.0.0.1:{port}"}}'


def project(out, fallback):
    """examples/19 with the farm's tree named, no cache-only mode, and relay.bst."""
    where = f"{out}/project-{'fallback' if fallback else 'bare'}"
    if os.path.isdir(where):
        return where
    os.makedirs(where)
    subprocess.run(["cp", "-al", f"{X}/files", f"{X}/project.conf", where], check=True)
    os.makedirs(f"{where}/elements")
    for name in ("toolchain", "recc", "neighbour"):
        shutil.copy(f"{X}/elements/{name}.bst", f"{where}/elements")
    text = open(f"{X}/elements/giant.bst").read()
    for old, new in (
        (
            "depends:\n- filename: toolchain.bst\n  type: build\n",
            "depends:\n- filename: toolchain.bst\n  type: build\n  config:\n"
            "    digest-environment: RECC_REMOTE_PLATFORM_chrootRootDigest\n",
        ),
        ("      RECC_CACHE_ONLY: '1'\n", "      RECC_FALLBACK_TO_LOCAL: '1'\n" if fallback else ""),
        ("      RECC_CACHE_UPLOAD_LOCAL_BUILD: '1'\n", ""),
    ):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    open(f"{where}/elements/giant.bst", "w").write(text)
    relay = text.replace("generate.sh giant 256", "generate.sh relay 128")
    at = "    config:\n      install-commands:\n"
    assert relay.count(at) == 1
    relay = relay.replace(
        at, "    config:\n      build-commands:\n      - make -C %{build-dir} -j16\n      install-commands:\n"
    )
    open(f"{where}/elements/relay.bst", "w").write(relay)
    open(f"{where}/elements/all.bst", "w").write("kind: stack\ndepends:\n- giant.bst\n- relay.bst\n- neighbour.bst\n")
    other = "kind: manual\ndepends:\n- filename: toolchain.bst\n  type: build\nsandbox:\n  build-arch: aarch64\n"
    other += "config:\n  install-commands:\n  - mkdir -p %{install-root}\n"
    open(f"{where}/elements/other.bst", "w").write(other)
    open(f"{where}/elements/two.bst", "w").write("kind: stack\ndepends:\n- giant.bst\n- other.bst\n")
    return where


class Farm:
    def __init__(self, out, box, after=None, sleep="1"):
        self.port, self.dir = shared_cache.free_port(), f"{out}/farm"
        os.makedirs(self.dir)
        self.after = f"{self.dir}/after"
        self.fail_after(after)
        open(f"{self.dir}/actions", "w").close()
        run = f"{self.dir}/run.sh"
        with open(run, "w") as handle:
            handle.write(
                f"""#!/bin/bash
case "$*" in
    *--capabilities* | *--validate*) ;;
    *)
        [ "$(wc -l <{self.dir}/actions)" -ge "$(cat {self.after})" ] && echo failed >>{self.dir}/actions && exit 1
        echo run >>{self.dir}/actions
        sleep {sleep} ;;
esac
exec {box}/buildbox-run "$@"
"""
            )
        os.chmod(run, 0o755)
        argv = [f"{box}/buildbox-casd", f"--bind=127.0.0.1:{self.port}", f"--buildbox-run={run}", "--jobs=64"]
        argv += ["--quota-high=3G", "--reserved=500M", f"{self.dir}/store"]
        self.process = subprocess.Popen(argv, stdout=open(f"{self.dir}/log", "w"), stderr=subprocess.STDOUT)

    def fail_after(self, actions):
        with open(self.after, "w") as handle:
            handle.write(str(10**9 if actions is None else actions))

    def actions(self):
        try:
            return sum(1 for _ in open(f"{self.dir}/actions"))
        except OSError:
            return 0

    def stop(self):
        self.process.terminate()
        self.process.wait()


def processes():
    """pid -> (name, parent, state)."""
    table = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            stat = open(f"/proc/{pid}/stat").read()
        except OSError:
            continue
        rest = stat[stat.rindex(")") + 2 :].split()
        table[int(pid)] = stat[stat.index("(") + 1 : stat.rindex(")")], int(rest[1]), rest[0]
    return table


def above(table, pid):
    while pid in table:
        yield pid, table[pid][0]
        pid = table[pid][1]


class Watch(threading.Thread):
    """20 Hz: compilers outside the farm, those on it, and reccs that run."""

    def __init__(self, farm, me):
        super().__init__(daemon=True)
        self.farm, self.me, self.over, self.peak = farm, me, False, collections.Counter()
        self.start()

    def run(self):
        while not self.over:
            table = processes()
            here = there = reccs = 0
            for pid, (name, _, state) in table.items():
                if state == "Z" or not (name.startswith("cc1") or name == "recc"):
                    continue
                line = {found for found, _ in above(table, pid)}
                if name == "recc":
                    reccs += os.path.basename(_exe(pid)) == "recc"
                elif self.farm in line:
                    there += 1
                elif self.me in line:
                    here += 1
            for key, value in (("compilers here", here), ("on the farm", there), ("reccs", reccs)):
                self.peak[key] = max(self.peak[key], value)
            time.sleep(0.05)


def _exe(pid):
    try:
        return os.readlink(f"/proc/{pid}/exe")
    except OSError:
        return ""


def rows(path):
    found = []
    try:
        for line in open(path):
            with contextlib.suppress(ValueError):
                found.append(json.loads(line))
    except OSError:
        pass
    return found


def capture(out, name, where, conf, target, flags, during=None):
    d = f"{out}/{name}"
    os.makedirs(d + "/xdg", exist_ok=True)
    open(f"{d}/xdg/buildstream.conf", "w").write(conf)
    env = {**os.environ, "PYTHONPATH": R, "XDG_CONFIG_HOME": f"{d}/xdg"}
    env.update(XDG_CACHE_HOME=f"{d}/cache", XDG_DATA_HOME=f"{d}/data")
    options = ["--no-interactive", "-o", "recc", "on"]
    if not os.path.isdir(f"{d}/cache"):  # the toolchain is no part of the reading
        with open(f"{d}/toolchain.log", "w") as log:
            subprocess.run(
                ["bst", *options, "build", "toolchain.bst", "recc.bst"], cwd=where, env=env, stdout=log, stderr=log
            )
    n = sum(entry.startswith("plane2") and entry.endswith(".json") and "." not in entry[:-5] for entry in os.listdir(d))
    report = f"{d}/plane2-{n}.json"
    argv = [
        sys.executable,
        "-m",
        "bga.cli",
        "capture",
        "run",
        "--jobserver",
        "auto",
        *flags,
        "--recc-metrics",
        "redirect",
    ]
    argv += ["--raw-log", f"{d}/trace-{n}.log", "--wrapped-log", f"{d}/build-{n}.log", ".", report]
    argv += ["--", "bst", *options, "build", target]
    began = time.monotonic()
    with open(f"{d}/out-{n}.txt", "w") as log:
        process = subprocess.Popen(argv, cwd=where, env=env, stdout=log, stderr=log)
        watch = Watch(FARMS[-1].process.pid if FARMS else 0, process.pid)
        acted = during(process, watch) if during else None
        rc = process.wait()
    watch.over = True
    watch.join()
    took = time.monotonic() - began
    ledger = rows(report + ".jobserver_ledger.jsonl")
    events = collections.Counter(row.get("event") for row in ledger if row.get("event") in LOANS)
    said = json.load(open(report)) if os.path.exists(report) else {}
    kept = ((said.get("jobserver_pool") or {}).get("conservation")) or {}
    final = [row for row in ledger if row.get("event") == "final"][-1:] or [{}]
    build = open(f"{d}/build-{n}.log", errors="replace").read()
    line = {
        "rc": rc,
        "s": round(took, 1),
        **watch.peak,
        "farm ran": FARMS[-1].actions() if FARMS else 0,
        **events,
        "most out": max((row.get("out", 0) for row in ledger if row.get("event") == "lent"), default=0),
        "balanced": kept.get("balanced"),
        **{key: final[0].get(key) for key in ("pool", "vault", "outstanding", "loans", "extra", "surplus", "unknown")},
        "spans": {
            row["element"]: round(row.get("element_span_s") or 0, 1)
            for row in said.get("per_element_parallelism") or []
        },
        "farm": (said.get("jobserver_pool") or {}).get("farm"),
        **({"did": acted} if acted else {}),
    }
    failed = sorted(
        {
            word
            for l in build.splitlines()
            if "FAILURE" in l
            for word in l.replace("]", " ").split()
            if word.endswith(".bst")
        }
    )
    print(name, json.dumps(line), *(["failed", *failed] if failed else []), flush=True)
    return d


LOANS = ("lent", "returned", "forgiven", "owed", "farm_fault")
FARMS: list = []


def until(what, seconds=300):
    end = time.monotonic() + seconds
    while not (got := what()) and time.monotonic() < end:
        time.sleep(0.02)
    return got


def child_of(table, name, parent):
    """Pids called `name` whose parent is called `parent`."""
    return [
        pid for pid, (n, up, state) in table.items() if n == name and state != "Z" and table.get(up, ("",))[0] == parent
    ]


def in_element(table, pid, word):
    for up, _ in above(table, pid):
        try:
            if word in open(f"/proc/{up}/environ", "rb").read().decode("utf-8", "replace"):
                return True
        except OSError:
            continue
    return False


def killer(kinds, element, reccs=8):
    def act(process, watch):
        done = []
        for kind in kinds:

            def find(kind=kind):
                if process.poll() is not None:
                    return ["over"]
                table = processes()
                if len([p for p in table if os.path.basename(_exe(p)) == "recc"]) < reccs:
                    return []
                found = (
                    child_of(table, "recc", "bga-token")
                    if kind == "client"
                    else [p for p, (n, _, state) in table.items() if n == "make" and state != "Z"]
                )
                found = [p for p in found if in_element(table, p, f"BST_TRACE_ELEMENT={element}")]
                return [table[found[0]][1] if kind == "client" else max(found)] if found else []

            [pid] = until(find) or ["none"]
            if isinstance(pid, int):
                os.kill(pid, signal.SIGKILL)
            done.append([kind, pid])
            time.sleep(1)
        return done

    return act


def main():
    out = os.path.abspath(sys.argv[1])
    os.makedirs(out, exist_ok=True)
    [box] = glob.glob(
        os.path.dirname(shutil.which("bst")) + "/../lib/python3*/site-packages/buildstream/subprojects/buildbox"
    )
    box = os.path.realpath(box)
    os.environ["PATH"] += f":{box}"
    lend = ["--bst-patch", "jobserver", "--jobserver-farm", "24"]
    for arm in sys.argv[2:]:
        here = f"{out}/{arm}"
        os.makedirs(here)
        fall = arm not in ("fault",)
        FARMS.append(Farm(here, box, {"stop": 60, "fault": 60, "refuse": 0}.get(arm)))
        port = FARMS[-1].port
        conf = BUILD + FARM.format(port=port, execution="" if arm == "cacheonly" else EXECUTION.format(port=port))
        where = project(out, fall)
        burn = [subprocess.Popen([sys.executable, "-c", "while 1: pass"]) for _ in range(3 if arm == "busy" else 0)]
        try:
            if arm == "kill":
                capture(out, arm, where, conf, "all.bst", lend, killer(["client", "make"], "relay.bst"))
            elif arm == "make":
                capture(out, arm, where, conf, "all.bst", lend, killer(["make"], "giant.bst"))
            elif arm == "makeoff":
                capture(out, arm, where, BUILD, "giant.bst", lend[:2], killer(["make"], "giant.bst", 4))
            elif arm == "fault":
                capture(out, arm, where, conf, "giant.bst", lend)
                FARMS[-1].fail_after(None)
                capture(out, arm, where, conf, "giant.bst", lend)
            elif arm == "noflag":
                capture(out, arm, where, conf, "all.bst", lend[:2])
            elif arm == "one":
                capture(out, arm, where, conf, "all.bst", [*lend[:3], "1"])
            elif arm == "aarch64":
                capture(out, arm, where, conf, "two.bst", lend)
            else:
                capture(out, arm, where, conf, "all.bst", lend)
        finally:
            for one in burn:
                one.kill()
            FARMS[-1].stop()
            for name in ("farm/store", "cache"):
                shutil.rmtree(f"{here}/{name}", ignore_errors=True)


if __name__ == "__main__":
    main()
