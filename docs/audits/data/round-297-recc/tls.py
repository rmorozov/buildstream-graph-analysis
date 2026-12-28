"""HAProxy speaks TLS to the shared server for an agent that does not. In an empty directory with c.pem and k.pem for cache.example."""

import sys, os, subprocess, time, ssl, urllib.request

R = os.path.abspath(__file__).rsplit("/docs/", 1)[0]
X = R + "/examples/19-recc-cache-only"
sys.path[:0] = [X, R]
import shared_cache as s

B = os.path.abspath(sys.argv[1])
g, h, fe = s.free_port(), s.free_port(), s.free_port()
sh = subprocess.Popen(
    [
        B,
        "--dir",
        "sh",
        "--max_size",
        "1",
        "--grpc_address",
        f"127.0.0.1:{g}",
        "--http_address",
        f"127.0.0.1:{h}",
        "--tls_cert_file",
        "c.pem",
        "--tls_key_file",
        "k.pem",
    ],
    stdout=open("sh.log", "w"),
    stderr=-2,
)
open("h.cfg", "w").write(f"""global
  maxconn 2000
defaults
  mode tcp
  timeout connect 2s
  timeout client 1h
  timeout server 1h
frontend recc
  bind 127.0.0.1:{fe}
  default_backend shared
backend shared
  option httpchk GET /status
  timeout check 1s
  default-server inter 1s fastinter 500ms fall 2 rise 2 on-marked-down shutdown-sessions
  server shared 127.0.0.1:{g} ssl alpn h2 ca-file c.pem verifyhost cache.example check port {h} check-ssl check-alpn http/1.1
""")
time.sleep(1)
ha = subprocess.Popen(["haproxy", "-db", "-f", "h.cfg"], stderr=open("h.log", "w"))
time.sleep(4)
up = []
try:
    for n in "ab":
        up.append(s.Server(B, ".", n, "--grpc_proxy.url", f"grpc://127.0.0.1:{fe}"))
    print(up[0].blob(b"tls", put=True))
    time.sleep(1)
    print("other agent reads", up[1].blob(b"tls"))
finally:
    for x in up:
        x.stop()
    ha.terminate()
    sh.terminate()
    ha.wait()
    sh.wait()
