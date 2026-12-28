"""UX-3275, its container half: farm.py's arms against BuildGrid and one buildbox-worker, not a second casd.

    BGD=VENV/bin/bgd [WORKER=CLOSURE] [JOBS=64] [SLEEP=1] [KEEP=30] [QUEUE=] python3 docs/audits/data/round-316-grid/grid.py OUT ARM...

arms: farm.py's, and
      lost    of two workers one is KILLed, with what it runs, 40 actions into the build
      full    one worker of 2 jobs, under 24 farm tokens
      none    BuildGrid with no worker, ended by ctrl-C after LIMIT seconds (120)
JOBS is what a worker runs at once, SLEEP the seconds added to an action, KEEP the seconds after
which BuildGrid gives a silent worker up (its own default is 600), QUEUE the seconds after which it fails an action no worker took. PostgreSQL, BuildGrid
and the workers run on this host, each worker with a casd of its own for a cache, as a machine of the farm has; buildbox-worker is
WORKER's, a staged nix closure, or the recc closure's own.
"""

import contextlib
import glob
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

R = os.path.abspath(__file__).rsplit("/docs/", 1)[0]
sys.path.insert(0, f"{R}/examples/19-recc-cache-only")
import farm as F

STORE = os.path.abspath(os.environ.get("WORKER") or f"{F.X}/files/recc") + "/nix/store"
[WORKER] = glob.glob(f"{STORE}/*-buildbox-*/bin/buildbox-worker")
[PG] = glob.glob("/usr/lib/postgresql/*/bin")
CONFIG = """server:
  - !channel
    address: "127.0.0.1:{port}"
    insecure-mode: true
authorization: {{method: none}}
monitoring: {{enabled: false}}
connections:
  - !sql-connection &sql
    connection-string: postgresql://postgres@127.0.0.1:{sql}/postgres
    pool-size: 20
    max-overflow: 20
storages:
  - !disk-storage &blobs
    path: {dir}/blobs
  - !sql-index &index
    storage: *blobs
    sql: *sql
caches:
  - !lru-action-cache &actions
    storage: *index
    max-cached-refs: 4096
    cache-failed-actions: false
    allow-updates: true
schedulers:
  - !sql-scheduler &scheduler
    storage: *index
    sql: *sql
    action-cache: *actions
    bot-session-keepalive-timeout: {keep}
    {queue}
    property-set:
      !dynamic-property-set
      wildcard-property-keys: [chrootRootDigest, unixUID, unixGID, remoteApisSocketPath]
instances:
  - name: ''
    services:
      - !cas {{storage: *index}}
      - !bytestream {{storage: *index}}
      - !action-cache {{cache: *actions}}
      - !execution {{scheduler: *scheduler}}
thread-pool-size: 200
"""
BG: list = []


class Grid(F.Farm):
    """The scheduler, its database and its workers; `process` is their parent, so its tree holds the farm's compilers."""

    def __init__(self, out, box, after=None):
        arm = os.path.basename(out)
        self.port, self.dir, self.box = F.shared_cache.free_port(), f"{out}/farm", box
        os.makedirs(self.dir)
        self.after = f"{self.dir}/after"
        self.fail_after(after)
        open(f"{self.dir}/actions", "w").close()
        self.run = f"{self.dir}/run.sh"
        with open(self.run, "w") as handle:
            handle.write(self.runner(os.environ.get("SLEEP", "1")))
        os.chmod(self.run, 0o755)
        sql = F.shared_cache.free_port()
        base = f"{self.dir}/sql"
        os.makedirs(base)
        subprocess.run(["chown", "postgres", base], check=True)
        subprocess.run(
            ["setpriv", "--reuid=postgres", "--clear-groups", f"{PG}/initdb", "-A", "trust", "-D", base],
            check=True, stdout=subprocess.DEVNULL, cwd="/",
        )  # fmt: skip
        config, age = f"{self.dir}/bgd.yml", os.environ.get("QUEUE")
        queue = (
            f"queue-timeout-job-max-age: {{seconds: {age}}}\n    queue-timeout-period: {{seconds: 5}}" if age else ""
        )
        with open(config, "w") as handle:
            handle.write(
                CONFIG.format(port=self.port, sql=sql, dir=self.dir, keep=os.environ.get("KEEP", "30"), queue=queue)
            )
        self.rest = [
            self.spawn("sql", "setpriv", "--reuid=postgres", "--clear-groups", f"{PG}/postgres", "-D", base, "-p", str(sql),
                       "-k", "", "-c", "fsync=off", "-c", "max_connections=200")
        ]  # fmt: skip
        ready = lambda: subprocess.run([f"{PG}/pg_isready", "-q", "-h", "127.0.0.1", "-p", str(sql)]).returncode == 0
        assert F.until(ready, 30)
        with open(f"{self.dir}/migrate.log", "w") as log:
            subprocess.run(
                [os.environ["BGD"], "migrate", "apply", f"postgresql://postgres@127.0.0.1:{sql}/postgres"],
                check=True,
                stdout=log,
                stderr=log,
            )
        self.rest.append(self.spawn("bgd", os.environ["BGD"], "server", "start", config))
        assert F.until(lambda: listening(self.port), 60), f"{self.dir}/bgd.log"
        jobs = "2" if arm == "full" else os.environ.get("JOBS", "64")
        with open(f"{self.dir}/yard.sh", "w") as handle:
            handle.write(
                "".join(f"{self.worker(n, jobs)} &\n" for n in range({"lost": 2, "none": 0}.get(arm, 1))) + "wait\n"
            )
        self.process = self.spawn("yard", "bash", f"{self.dir}/yard.sh")
        assert arm == "none" or F.until(lambda: self.workers(), 30)
        if arm == "lost":
            threading.Thread(target=self.lose, daemon=True).start()
        if arm == "none":
            threading.Thread(target=self.give_up, daemon=True).start()

    def workers(self):
        table = F.processes()
        return [pid for pid, (name, up, _) in table.items() if up == self.process.pid and name == "bwrap"]

    def give_up(self):
        F.until(lambda: any(name == "recc" for name, *_ in F.processes().values()))
        time.sleep(int(os.environ.get("LIMIT", "120")))
        for pid, (name, up, _) in F.processes().items():
            if up == os.getpid() and name.startswith("python"):
                os.kill(pid, signal.SIGINT)

    def lose(self):
        F.until(lambda: self.actions() >= 40)
        table, first = F.processes(), min(self.workers())
        for pid in table:
            if first in (up for up, _ in F.above(table, pid)):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)

    def runner(self, sleep):
        return f"""#!/bin/bash
case "$*" in
    *--capabilities* | *--validate*) ;;
    *)
        [ "$(wc -l <{self.dir}/actions)" -ge "$(cat {self.after})" ] && echo failed >>{self.dir}/actions && exit 1
        echo run >>{self.dir}/actions
        sleep {sleep} ;;
esac
exec {self.box}/buildbox-run "$@"
"""

    def spawn(self, name, *argv):
        with open(f"{self.dir}/{name}.log", "w") as log:
            return subprocess.Popen(argv, stdout=log, stderr=log, start_new_session=True, cwd="/")

    def worker(self, number, jobs):
        """One machine of the farm: a mount namespace, for casd stages by FUSE mounts the worker's runners must see."""
        port, store = F.shared_cache.free_port(), f"{self.dir}/store{number}"
        casd = f"{self.box}/buildbox-casd --bind=127.0.0.1:{port} --cas-remote=http://127.0.0.1:{self.port} --quota-high=3G --reserved=500M {store}"
        work = (
            f"{WORKER.replace(STORE, '/nix/store')} --bots-remote=http://127.0.0.1:{self.port} --cas-remote=http://127.0.0.1:{port}"
            f" --buildbox-run={self.run} --concurrent-jobs={jobs} --platform OSFamily=linux --platform ISA=x86-64 --max-wait-time=10 worker{number}"
        )
        inner = f"{casd} >{self.dir}/casd{number}.log 2>&1 & until (: </dev/tcp/127.0.0.1/{port}) 2>/dev/null; do sleep 0.1; done; exec {work}"
        return f"bwrap --dev-bind / / --ro-bind {STORE} /nix/store --die-with-parent bash -c '{inner}' >{self.dir}/worker{number}.log 2>&1"

    def stop(self):
        for process in [self.process, *reversed(self.rest)]:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
        for process in [self.process, *reversed(self.rest)]:
            try:
                process.wait(20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        for name in ("store0", "store1", "blobs", "sql"):
            shutil.rmtree(f"{self.dir}/{name}", ignore_errors=True)


def listening(port):
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    F.Farm = Grid
    F.main()
