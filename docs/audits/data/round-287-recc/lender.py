"""UX-3182's loan, a prototype: the capture owns it, the client holds one connection. `python3 lender.py serve|client|run`.

serve DIR FARM: takes `L` (lend) and `R` (return) on DIR/lend.sock over the pool DIR/pool; a connection that closes with its loan out
is owed, and a token of the pool pays it in turn; what a dead element (here a session) owes is written off but one. client DIR WAIT LOCAL: a stand-in recc: WAIT seconds on the farm, LOCAL here.
run DIR FARM JOBS [bwrap|kill|term]: both under a make -j4's pool of 3 tokens. pair DIR FARM JOBS [MODE]: two makes, the first KILLed whole.
"""

import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import time


def address(d):
    """A unix socket's path stops at 107 bytes; one through an open directory does not."""
    return f"/proc/self/fd/{os.open(d, os.O_PATH)}/lend.sock"


def alive(sid):
    """Whether a process of that session still runs."""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            state, _, _, its = open(f"/proc/{pid}/stat").read().rsplit(") ", 1)[1].split()[:4]
        except OSError:
            continue
        if int(its) == sid and state != "Z":
            return True
    return False


def held(make):
    """The tokens a living make holds: one a child past its implicit slot."""
    try:
        return max(len(open(f"/proc/{make}/task/{make}/children").read().split()) - 1, 0)
    except OSError:
        return 0


def answer(conn):
    try:
        conn.send(b"r")
    except OSError:
        pass  # it left as it was answered; its token is home


def serve(d, farm, old=False):
    pool = os.open(f"{d}/pool", os.O_RDWR | os.O_NONBLOCK)
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(address(d))
    srv.listen(1024)
    log = open(f"{d}/ledger", "a", buffering=1)
    want, back, out, conns = [], [], {}, {srv.fileno(): srv}
    loans = 0
    makes, moved = set(), time.monotonic()
    who, owed = {}, {}  # a connection's session; a dead client's loan: its session

    def row(event, key):
        log.write(json.dumps({"event": event, "loan": out[key], "out": len(out), "t": time.monotonic()}) + "\n")

    while True:
        watch = [*conns, *([pool] if back else [])]
        ready = select.select(watch, [], [], 0.2 if back else None)[0]
        for sid in set() if old else {s for s in owed.values() if not alive(s)}:
            theirs = [k for k, s in owed.items() if s == sid]
            for key in theirs[1:]:
                row("written-off", key)
                back.remove(key)
                del out[key], owed[key]
            owed.pop(theirs[0])
        if not old and back and not ready and time.monotonic() - moved > 1:
            lost = 3 + len(out) - sum(map(held, makes))
            if lost > 0:  # nothing moves, so the count of the living is exact
                row("lost", back[0])
                log.write(json.dumps({"event": "refilled", "tokens": lost}) + "\n")
                os.write(pool, b"+" * lost)
        for fd in ready:
            if fd == srv.fileno():
                c, _ = srv.accept()
                conns[c.fileno()] = c
                pid = struct.unpack("3i", c.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
                try:
                    who[c.fileno()] = os.getsid(pid)
                    makes.add(who[c.fileno()])
                except OSError:
                    who[c.fileno()] = 0
            elif fd != pool:
                try:
                    msg = conns[fd].recv(1)
                except OSError:
                    msg = b""
                if msg == b"L":
                    want.append(fd)
                elif msg == b"R" and fd in out:
                    back.append(fd)
                elif msg == b"R":  # still queued for a farm token: nothing was lent
                    want.remove(fd)
                    answer(conns[fd])
                elif not msg:
                    conns.pop(fd).close()
                    want = [w for w in want if w != fd]
                    if fd in out:
                        back = [b for b in back if b != fd]
                        key = f"dead{out[fd]}"
                        out[key] = out.pop(fd)
                        row("owed", key)
                        back.insert(0, key) if old else back.append(key)
                        owed[key] = who[fd]
        while want and len(out) < farm:
            fd = want.pop(0)
            loans += 1
            out[fd] = loans
            row("lent", fd)
            os.write(pool, b"+")
        while back:
            try:
                os.read(pool, 1)
            except BlockingIOError:
                break
            key = back.pop(0)
            moved = time.monotonic()
            row("returned", key)
            del out[key]
            owed.pop(key, None)
            if key in conns:
                answer(conns[key])


def client(d, wait, local):
    c = socket.socket(socket.AF_UNIX)
    c.connect(address(d))
    log = os.open(f"{d}/work", os.O_WRONLY | os.O_APPEND | os.O_CREAT)

    def say(what):
        os.write(log, f"{time.monotonic()} {what} {os.getpid()}\n".encode())

    c.send(b"L")
    say("wait")
    time.sleep(wait)
    say("back")
    c.send(b"R")
    c.recv(1)
    say("local")
    time.sleep(local)
    say("done")


def peak(rows, up, down):
    live = best = 0
    for _, what, _ in rows:
        live += (what == up) - (what == down)
        best = max(best, live)
    return best


def run(d, farm, jobs, fault=""):
    os.makedirs(d)
    os.mkfifo(f"{d}/pool")
    fd = os.open(f"{d}/pool", os.O_RDWR)
    os.write(fd, b"+++")
    me = [sys.executable, os.path.abspath(__file__)]
    lender = subprocess.Popen([*me, "serve", d, str(farm)])
    while not os.path.exists(f"{d}/lend.sock"):
        time.sleep(0.01)
    box = "bwrap --unshare-net --dev-bind / / --" if fault == "bwrap" else ""
    with open(f"{d}/Makefile", "w") as mk:
        names = " ".join(f"j{i}" for i in range(jobs))
        mk.write(f"all: {names}\n{names}:\n\t@{box} {me[0]} {me[1]} client {d} 0.5 0.1\n")
    env = {**os.environ, "MAKEFLAGS": f"-k -j --jobserver-auth={fd},{fd}"}
    start = time.monotonic()
    mk = subprocess.Popen(
        ["make", "-f", f"{d}/Makefile"], env=env, pass_fds=[fd], stderr=subprocess.DEVNULL, start_new_session=True
    )
    if fault in ("kill", "term"):
        time.sleep(0.4)
        pids = [ln.split()[2] for ln in open(f"{d}/work")][:3]
        for pid in pids:
            os.kill(int(pid), signal.SIGKILL if fault == "kill" else signal.SIGTERM)
    rc = mk.wait()
    took = time.monotonic() - start
    time.sleep(0.2)
    os.set_blocking(fd, False)
    try:
        left = len(os.read(fd, 4096))
    except BlockingIOError:
        left = 0
    lender.kill()
    work = [ln.split() for ln in open(f"{d}/work")]
    rows = [json.loads(ln)["event"] for ln in open(f"{d}/ledger")]
    count = {e: rows.count(e) for e in ("lent", "owed", "returned")}
    waits = peak(work, "wait", "back") if fault in ("", "bwrap") else "-"
    print(
        f"{fault or 'plain':6} rc {rc} {took:.1f} s waiting {waits} local {peak(work, 'local', 'done')} pool {left} of 3 {count}"
    )


def pair(d, farm, jobs, mode=""):
    os.makedirs(d)
    os.mkfifo(f"{d}/pool")
    fd = os.open(f"{d}/pool", os.O_RDWR)
    os.write(fd, b"+++")
    me = [sys.executable, os.path.abspath(__file__)]
    lender = subprocess.Popen([*me, "serve", d, str(farm), *([mode] if mode == "old" else [])])
    while not os.path.exists(f"{d}/lend.sock"):
        time.sleep(0.01)
    names = " ".join(f"j{i}" for i in range(jobs))
    with open(f"{d}/Makefile", "w") as mk:
        mk.write(f"all: {names}\n{names}:\n\t@{me[0]} {me[1]} client {d} 0.5 0.1\n")
    env = {**os.environ, "MAKEFLAGS": f"-k -j --jobserver-auth={fd},{fd}"}
    makes = [
        subprocess.Popen(["make", "-f", f"{d}/Makefile"], env=env, pass_fds=[fd], start_new_session=True) for _ in "ab"
    ]
    time.sleep(1)
    os.killpg(makes[0].pid, signal.SIGKILL)
    makes[0].wait()
    start = time.monotonic()
    try:
        makes[1].wait(20)
        end = f"ended {time.monotonic() - start:.1f} s after the kill"
    except subprocess.TimeoutExpired:
        os.killpg(makes[1].pid, signal.SIGKILL)
        end = "still running 20 s after the kill"
    time.sleep(0.5)
    os.set_blocking(fd, False)
    try:
        left = len(os.read(fd, 4096))
    except BlockingIOError:
        left = 0
    lender.kill()
    rows = [json.loads(ln)["event"] for ln in open(f"{d}/ledger")]
    print(f"pair {mode:4} the other make {end}, pool {left} of 3", {e: rows.count(e) for e in dict.fromkeys(rows)})


if __name__ == "__main__":
    mode, d, *rest = sys.argv[1:]
    {
        "serve": lambda: serve(d, int(rest[0]), "old" in rest),
        "client": lambda: client(d, *map(float, rest)),
        "run": lambda: run(d, int(rest[0]), int(rest[1]), *rest[2:]),
        "pair": lambda: pair(d, int(rest[0]), int(rest[1]), *rest[2:]),
    }[mode]()
