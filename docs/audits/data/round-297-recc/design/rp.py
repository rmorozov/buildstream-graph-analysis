"""UX-3182's third design beside bga's REAL Pool/PoolController/audit. rp.py ARM [farm] [units]"""

import json, os, select, shutil, signal, socket, subprocess, sys, tempfile, threading, time

W = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, W + "/wt")
import tools.bst_native_build_tracer as t
from tools.jobserver import Pool, PoolSpec
from tools.jobserver.audit import _HolderTail
from tools.jobserver import controller as C

BOOKS = os.environ.get("BOOKS", "1") == "1"
MODE = os.environ.get("MODE", "decision")
COUNT = os.environ.get("COUNT", "1") == "1"


def kids(p):
    try:
        return len(open(f"/proc/{p}/task/{p}/children").read().split())
    except OSError:
        return 0


def desc(root):
    out, todo = [], [root]
    while todo:
        p = todo.pop()
        try:
            ch = list(map(int, open(f"/proc/{p}/task/{p}/children").read().split()))
        except OSError:
            ch = []
        out += ch
        todo += ch
    return out


def comm(p):
    try:
        return open(f"/proc/{p}/comm").read().strip()
    except OSError:
        return ""


class Lender(threading.Thread):
    def __init__(s, pool, farm, d):
        super().__init__(daemon=True)
        s.vault = pool._vault
        s.ctl = pool._controller
        s.farm = farm
        s.led = pool.spec.ledger_path
        s.lock = threading.RLock()
        s.out = {}
        s.n = 0
        s.stop_ = False
        s.tail = _HolderTail(s.led)
        s.refills = 0
        s.owed = 0
        s.short = []
        s.srv = socket.socket(socket.AF_UNIX)
        s.srv.bind(d + "/lend.sock")
        s.srv.listen(1024)
        ctl, orig_n, orig_f = s.ctl, s.ctl._note_surplus, s.ctl._write_final

        def wrap(orig):
            def call():
                with s.lock:
                    k = len(s.out) + s.extra if BOOKS else 0
                    ctl.pool += k
                    try:
                        orig()
                    finally:
                        ctl.pool -= k

            return call

        s.extra = s.idle = s.forgiven = 0
        close = ctl._close_tick

        def tick(row, psi):  # MODE=net: the controller's own idle-host rule instead of a count of the living
            with s.lock:
                busy = row["busy_cores"]
                v = C._count_tokens(s.vault)
                s.idle = (
                    s.idle + 1
                    if MODE == "net" and s.back and v == 0 and busy is not None and busy < ctl.capacity - 1
                    else 0
                )
                if s.idle >= 2:
                    k = s.back.pop(0)
                    s.row("forgiven", s.out.pop(k))
                    s.extra += 1
                    s.forgiven += 1
                    if k in s.conns:
                        s.ans(s.conns, k)
                elif s.extra and v and not s.back:
                    os.read(s.vault, 1)
                    s.extra -= 1
            return close(row, psi)

        ctl._close_tick = tick
        ctl._note_surplus, ctl._write_final = wrap(orig_n), wrap(orig_f)

    def row(s, ev, key):
        C._append_row(s.led, {"event": ev, "loan": key, "out": len(s.out), "t": time.time()})

    def run(s):
        want, back, conns, moved, waits = [], [], {s.srv.fileno(): s.srv}, time.monotonic(), {}
        s.wait_s = []
        s.back, s.conns = back, conns
        while not s.stop_:
            ready = select.select([*conns, *([s.vault] if back else [])], [], [], 0.1)[0]
            with s.lock:
                for fd in ready:
                    if fd == s.srv.fileno():
                        c, _ = s.srv.accept()
                        conns[c.fileno()] = c
                    elif fd != s.vault:
                        try:
                            m = conns[fd].recv(1)
                        except OSError:
                            m = b""
                        if m == b"L":
                            want.append(fd)
                        elif m == b"R" and fd in s.out and MODE == "debt":
                            s.out[f"debt{s.out[fd]}"] = s.out[fd]
                            back.append(f"debt{s.out.pop(fd)}")
                            s.ans(conns, fd)
                        elif m == b"R" and fd in s.out:
                            back.insert(sum(isinstance(b, int) for b in back), fd)
                            waits[fd] = time.monotonic()
                        elif m == b"R":
                            if fd in want:
                                want.remove(fd)
                            s.ans(conns, fd)
                        else:
                            conns.pop(fd).close()
                            want = [w for w in want if w != fd]
                            if fd in s.out:
                                back[:] = [b for b in back if b != fd]
                                s.out[f"dead{s.out[fd]}"] = s.out[fd]
                                back.append(f"dead{s.out.pop(fd)}")
                                s.owed += 1
                while want and len(s.out) - (len(back) if MODE != "decision" else 0) < s.farm:
                    fd = want.pop(0)
                    if MODE == "net" and back:  # a loan that starts pays the oldest one that waits: no token moves
                        k = back.pop(0)
                        s.out[fd] = s.out.pop(k)
                        s.wait_s.append(time.monotonic() - waits.pop(k, time.monotonic()))
                        if k in conns:
                            s.ans(conns, k)
                        continue
                    if MODE == "debt" and back:  # a loan starting pays one that ended: no token moves
                        s.out[fd] = s.out.pop(back.pop(0))
                        continue
                    s.n += 1
                    s.out[fd] = s.n
                    s.row("lent", s.n)
                    os.write(s.vault, b"+")
                while back:
                    try:
                        os.read(s.vault, 1)
                    except BlockingIOError:
                        break
                    k = back.pop(0)
                    moved = time.monotonic()
                    s.row("returned", s.out.pop(k))
                    if k in waits:
                        s.wait_s.append(moved - waits.pop(k))
                    if k in conns:
                        s.ans(conns, k)
                if COUNT and back and time.monotonic() - moved > 1:
                    moved = time.monotonic()
                    vault = C._count_tokens(s.vault)
                    rows = sum(sum(h[0] for h in v) if False else v[1] for v in (s.tail.refresh() or {}).values())
                    live = sum(max(kids(p) - 1, 0) for p in desc(os.getpid()) if comm(p) == "make")
                    short = s.ctl.pool + len(s.out) - vault - rows - live
                    s.short.append(
                        dict(pool=s.ctl.pool, loans=len(s.out), vault=vault, rows=rows, makes=live, short=short)
                    )
                    if short > 0:
                        os.write(s.vault, b"+" * short)
                        s.refills += short
                        C._append_row(s.led, {"event": "refilled", "tokens": short, "t": time.time()})

    def ans(s, conns, fd):
        try:
            conns[fd].send(b"r")
        except OSError:
            pass


def peak(rows, up, down):
    n = b = 0
    for _, w, _ in rows:
        n += (w == up) - (w == down)
        b = max(b, n)
    return b


def main():
    arm = sys.argv[1]
    farm = int(sys.argv[2]) if len(sys.argv) > 2 else 24
    units = int(sys.argv[3]) if len(sys.argv) > 3 else 20
    ms = os.environ.get("FARM_MS", "300")
    loc = os.environ.get("LOCAL_MS", "20")
    mode = MODE
    limit = float(os.environ.get("LIMIT", 25))
    d = tempfile.mkdtemp(prefix="rp", dir=W)
    led = d + "/ledger.jsonl"
    t.fit_proxies_under_fd_limit(1100) if hasattr(t, "fit_proxies_under_fd_limit") else None
    spec = PoolSpec(4, d, seed=3, capacity=4, ledger_path=led)
    procs, ln = [], None
    with Pool(spec) as pool:
        env0 = pool.env()
        fifo = pool.fifo
        st = os.stat(fifo)
        ln = Lender(pool, farm, d)
        ln.start()
        rd = os.open(fifo, os.O_RDWR)  # a description of its own, blocking
        env = {
            **os.environ,
            "PATH": f"{W}/wt/tools/jobserver/client/wrappers:" + os.environ["PATH"],
            "BGA_TOKEN": W + "/bin/bga-token",
            "BST_TRACE_JOBSERVER_LEDGER": led,
            "BST_TRACE_JOBSERVER_AUDITED": env0["BGA_JOBSERVER_AUDITED"] if "BGA_JOBSERVER_AUDITED" in env0 else "1",
            "BST_TRACE_JOBSERVER_POOL": f"{st.st_dev}:{st.st_ino}",
            "BST_TRACE_WRAPPER_CAP": "4",
            "MAKEFLAGS": f" -k -j --jobserver-auth={rd},{rd}",
        }
        client = f"{W}/bin/lendc {d}/lend.sock {ms} {loc} {d}/work"

        def nin(name, n):
            p = f"{d}/{name}"
            os.mkdir(p)
            open(p + "/build.ninja", "w").write(
                f"rule cc\n  command = {client}\n"
                + "".join(f"build u{i}: cc\n" for i in range(n))
                + "build all: phony "
                + " ".join(f"u{i}" for i in range(n))
                + "\ndefault all\n"
            )
            return subprocess.Popen(
                ["ninja", "-C", p],
                env=env,
                pass_fds=[rd],
                start_new_session=True,
                stdout=open(p + "/out", "w"),
                stderr=2,
            )

        def mk(name, n, *args, real=False):
            p = f"{d}/{name}"
            os.mkdir(p)
            u = " ".join(f"u{i}" for i in range(n))
            open(p + "/Makefile", "w").write(f"all: {u}\n{u}:\n\t@{client}\n")
            e = {**env, "BST_TRACE_JSGATE": "off"}
            return subprocess.Popen(
                ["/usr/bin/make" if real else "make", "-C", p, *args],
                env=e,
                pass_fds=[rd],
                start_new_session=True,
                stdout=open(p + "/out", "w"),
                stderr=subprocess.STDOUT,
            )

        t0 = time.monotonic()
        if arm == "ninja2":
            procs = [nin("a", units)]
            time.sleep(0.6)
            procs.append(nin("b", units))
        elif arm == "plain":
            procs = [mk("a", units, real=True)]
        elif arm == "relay":
            procs = [mk("a", units, f"-j{os.environ.get('J', '28')}")]
        elif arm in ("deadplain", "deadplain+relay"):
            procs = [
                mk("a", units, real=True),
                mk("b", units, real=True) if arm == "deadplain" else mk("b", units, "-j28"),
            ]
            time.sleep(float(os.environ.get("AT", 0.8)))
            os.killpg(procs[0].pid, 9)
        elif arm == "deadrelay":
            procs = [mk("a", units, "-j28"), mk("b", units, real=True)]
            time.sleep(0.8)
            os.killpg(procs[0].pid, 9)
        elif arm == "deadrelayonly":  # the audit's own refund, nobody waits
            procs = [mk("a", units, "-j28")]
            time.sleep(0.8)
            os.killpg(procs[0].pid, 9)
        elif arm == "links":
            p = d + "/a"
            os.mkdir(p)
            n = units
            u = " ".join(f"u{i}" for i in range(n))
            l = " ".join(f"l{i}" for i in range(n))
            open(p + "/Makefile", "w").write(
                f"all: {u} {l}\n{u}:\n\t@{client}\n{l}:\n\t@{W}/bin/lendc /nosock 0 1000 {d}/work\n"
            )
            procs = [
                subprocess.Popen(
                    ["/usr/bin/make", "-C", p],
                    env=env,
                    pass_fds=[rd],
                    start_new_session=True,
                    stdout=open(p + "/out", "w"),
                    stderr=2,
                )
            ]
        elif arm == "native":  # a jobserver client with no row (cargo, ninja >= 1.13): 4 local jobs of 5 s
            procs = [mk("a", units, real=True)]
            time.sleep(0.02)
            code = f"import os,time\nfd={rd}\nn=[]\nimport select\nwhile len(n)<6:\n  select.select([fd],[],[])\n  try: n.append(os.read(fd,1))\n  except BlockingIOError: pass\nL=os.open('{d}/work',1|1024)\n[os.write(L,b'%f local 0\\n'%time.monotonic()) for _ in n]\ntime.sleep(5)\n[os.write(L,b'%f done 0\\n'%time.monotonic()) for _ in n]\nos.write(fd,b'+'*6)"
            procs.append(subprocess.Popen([sys.executable, "-c", code], pass_fds=[rd]))
        elif arm == "deadbase":
            procs = [mk("a", units, real=True)]
            time.sleep(0.6)
            os.killpg(procs[0].pid, 9)
        ends = []
        for p in procs:
            try:
                p.wait(max(0.1, limit - (time.monotonic() - t0)))
                ends.append(round(time.monotonic() - t0, 1))
            except subprocess.TimeoutExpired:
                ends.append("STUCK")
        stuck = "STUCK" in ends
        state = None
        if stuck:
            with ln.lock:
                state = dict(
                    pool=pool._controller.pool,
                    vault=C._count_tokens(pool._vault),
                    loans=len(ln.out),
                    rows=sum(v[1] for v in (ln.tail.refresh() or {}).values()),
                    makes=[kids(p) for p in desc(os.getpid()) if comm(p) == "make"],
                )
            for p in procs:
                try:
                    os.killpg(p.pid, 9)
                except OSError:
                    pass
        time.sleep(float(os.environ.get("AFTER", 2.5)))
        vault = C._count_tokens(pool._vault)
        base = pool._controller.pool
        ln.stop_ = True
        ln.join(1)
        pool.stop()
    work = [l.split() for l in open(d + "/work")]
    rows = [json.loads(l) for l in open(led) if l.strip()]
    f = [r for r in rows if r.get("event") == "final"][-1]
    ev = {}
    for r in rows:
        ev[r.get("event") or r.get("action")] = ev.get(r.get("event") or r.get("action"), 0) + 1
    w = sorted(ln.wait_s)
    print(
        arm,
        f"farm {farm} units {units}",
        "ends",
        ends,
        "wait",
        peak(work, "wait", "back"),
        "local",
        peak(work, "local", "done"),
        "owed",
        ln.owed,
        "refilled",
        ln.refills,
        "forgiven",
        ln.forgiven,
        "still extra",
        ln.extra,
        "| handback s med/max",
        (round(w[len(w) // 2], 3), round(w[-1], 2)) if w else None,
        "| after: vault",
        vault,
        "pool",
        base,
        "loans",
        len(ln.out),
        "| final",
        {k: f.get(k) for k in ("pool", "vault", "outstanding", "surplus", "balanced", "unknown", "refills")},
        ev,
    )
    if state:
        print("  stuck state", state)
    if ln.short:
        print("  counts", ln.short[:4])
    shutil.rmtree(d, ignore_errors=True)


main()
