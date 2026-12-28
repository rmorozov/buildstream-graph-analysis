"""Captures of examples/19-recc-cache-only against real bazel-remotes; one line an arm, from its Plane 2 report.

    PATH=$PATH:VENV/bin python3 docs/audits/data/round-297-recc/arms.py OUT BAZEL_REMOTE ARM...

arms: alone none three far twice dead hang ha-ok ha-mid ha-start ha-back; ha-* run the guide's own HAProxy file."""

import json, os, re, signal, subprocess, sys, threading, time

R = os.path.abspath(__file__).rsplit("/docs/", 1)[0]
X = R + "/examples/19-recc-cache-only"
sys.path[:0] = [X, R]
import shared_cache as s

out = os.path.abspath(sys.argv[1])
os.makedirs(out, exist_ok=True)
B = os.path.abspath(sys.argv[2])
os.chdir(X)


def cap(m, name, extra=()):
    d = f"{m.dir}/{name}"
    os.makedirs(d)
    argv = [
        sys.executable,
        "-m",
        "bga.cli",
        "capture",
        "run",
        "--recc-metrics",
        "redirect",
        "--invocation-log",
        d + "/inv.jsonl",
        "--raw-log",
        d + "/trace.log",
        "--wrapped-log",
        d + "/build.log",
        *extra,
        X,
        d + "/plane2.json",
        "--",
        "bst",
        *m.options,
        "build",
        "giant.bst",
    ]
    t = time.monotonic()
    with open(d + "/out.txt", "w") as h:
        rc = subprocess.call(argv, cwd=R, env={**m.env, "PYTHONPATH": R}, stdout=h, stderr=h)
    took = time.monotonic() - t
    m.bst("artifact", "log", "giant.bst", log=name + "-giant.log")
    r = json.load(open(d + "/plane2.json")) if os.path.exists(d + "/plane2.json") else {}
    g = (r.get("recc") or {}).get("giant.bst") or {}
    warn = [l for l in open(d + "/out.txt") if "nothing compiles" in l]
    print(
        m.name,
        name,
        "rc",
        rc,
        "s",
        round(took, 1),
        "metrics",
        g.get("metrics"),
        g.get("metrics_reason"),
        "net",
        g.get("network"),
        "saved",
        g.get("saved_cpu_us"),
        g.get("priced_by"),
        "server",
        r.get("recc_server"),
        warn,
        flush=True,
    )
    return r


def when(m, pct, fn):
    seen, logs = re.compile(r"\[ *(\d+)%\] Building C object"), f"{m.dir}/cache/buildstream/logs"

    def go():
        while True:
            for root, _, ns in os.walk(logs):
                for n in ns:
                    if "giant" in root and any(
                        int(x) >= pct for x in seen.findall(open(os.path.join(root, n), errors="replace").read())
                    ):
                        fn()
                        return
            time.sleep(0.05)

    threading.Thread(target=go, daemon=True).start()


for arm in sys.argv[3:]:
    up = []
    try:
        if arm == "alone":
            m = s.Machine(out, "alone")
            cap(m, "cold")
            m.bst("artifact", "delete", "giant.bst", log="del.log")
            cap(m, "again")
        elif arm == "three":
            sh = s.Server(B, out, "shared")
            up.append(sh)
            b = s.BLOCK.format(port=sh.grpc, push="true")
            m = s.Machine(out, "first", b)
            cap(m, "cold")
            m = s.Machine(out, "second", b)
            cap(m, "cold")
            m.bst("artifact", "delete", "giant.bst", log="del.log")
            cap(m, "again")
        elif arm == "far":  # a warm cache at three round trips
            sh = s.Server(B, out, "far-s")
            up.append(sh)
            cap(s.Machine(out, "near", s.BLOCK.format(port=sh.grpc, push="true")), "cold")
            for ms in (0, 5, 20):
                port = s.free_port()
                delay = [sys.executable, R + "/docs/audits/data/round-287-recc/delay.py", str(port), str(sh.grpc), str(ms)]
                proxy = subprocess.Popen(delay)
                try:
                    time.sleep(1)
                    cap(s.Machine(out, f"far{2 * ms}", s.BLOCK.format(port=port, push="false")), "cold")
                finally:
                    proxy.terminate()
                    proxy.wait()
        elif arm == "twice":
            sh = s.Server(B, out, "tw")
            up.append(sh)
            m = s.Machine(out, "two", s.BLOCK.format(port=sh.grpc, push="true"), lines="9800")
            when(
                m,
                20,
                lambda: subprocess.call(
                    ["bst", "-o", "recc", "on", "show", "giant.bst"], cwd=X, env=m.env, stdout=-3, stderr=-3
                ),
            )
            cap(m, "cold")
        elif arm == "none":
            cap(s.Machine(out, "none", lines="9800"), "cold")
        elif arm.startswith("ha-"):  # the guide's own file, with this host's ports in it
            sh = s.Server(B, out, arm + "-s")
            up.append(sh)
            fe = s.free_port()
            cfg = re.search(r"```haproxy\n(.*?)```", open(R + "/docs/guides/shared-recc-cache.md").read(), re.S).group(
                1
            )
            for a, b in (
                ("127.0.0.1:9192", f"127.0.0.1:{fe}"),
                ("cache.example:9092", f"127.0.0.1:{sh.grpc}"),
                ("port 8080", f"port {sh.http}"),
            ):
                assert cfg.count(a) == 1, a
                cfg = cfg.replace(a, b)
            open(f"{out}/{arm}.cfg", "w").write(cfg)
            ha = subprocess.Popen(["haproxy", "-db", "-f", f"{out}/{arm}.cfg"], stderr=open(f"{out}/{arm}.log", "w"))
            time.sleep(4)
            try:
                ag = s.Server(B, out, arm + "-a", "--grpc_proxy.url", f"grpc://127.0.0.1:{fe}")
                up.append(ag)
                m = s.Machine(out, arm, s.BLOCK.format(port=ag.grpc, push="false"), lines="9800")
                if arm == "ha-start":
                    sh.process.send_signal(signal.SIGSTOP)

                def fn():
                    sh.process.send_signal(signal.SIGSTOP)
                    if arm == "ha-back":
                        time.sleep(8)
                        sh.process.send_signal(signal.SIGCONT)

                if arm in ("ha-mid", "ha-back"):
                    when(m, 20, fn)
                cap(m, "cold")
            finally:
                ha.terminate()
                ha.wait()
        elif arm in ("hang", "dead"):
            sh = s.Server(B, out, arm + "-s")
            up.append(sh)
            ag = s.Server(B, out, arm + "-a", "--grpc_proxy.url", f"grpc://127.0.0.1:{sh.grpc}")
            up.append(ag)
            m = s.Machine(out, arm, s.BLOCK.format(port=ag.grpc, push="false"), lines="9800")

            def fn():
                sh.process.send_signal(signal.SIGSTOP if arm == "hang" else signal.SIGKILL)
                if arm == "hang":
                    time.sleep(25)
                    sh.process.send_signal(signal.SIGCONT)

            when(m, 20, fn)
            cap(m, "cold")
    finally:
        for x in up:
            x.stop()
