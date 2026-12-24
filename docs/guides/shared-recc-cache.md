# A recc cache, on one machine or shared

`recc` keeps each compiled object under a key made of its command and inputs, and takes it out instead of compiling it again. The cache is
BuildStream's own on one machine. A server makes it common to several. The project is the same in both cases: only
`buildstream.conf` on each machine differs. [`examples/19-recc-cache-only`](../../examples/README.md) is a project to copy from.

## One machine, no server

Nothing to run and nothing to configure. The project turns recc on (`remote-apis-socket` with `action-cache-enable-update: true`,
`RECC_CACHE_ONLY`, `RECC_CACHE_UPLOAD_LOCAL_BUILD`), and the objects stay in this machine's BuildStream cache. Everything below is an addition
to this, and taking the block out of `buildstream.conf` returns to it.

## Several machines

Two [bazel-remote](https://github.com/buchgr/bazel-remote) processes: one shared, and one on each agent in front of it. BuildStream talks
to the agent's own, so losing the shared one costs misses and not the build.

```bash
# the shared server: anybody reads, and only a known user writes
bazel-remote --dir /srv/recc --max_size 200 --htpasswd_file /etc/recc.htpasswd --allow_unauthenticated_reads

# on an agent that writes (CI builds of the main branch)
# the password is in the environment, since an argument shows in `ps`
export BAZEL_REMOTE_GRPC_PROXY_URL=grpc://ci:PASSWORD@cache.example:9092
bazel-remote --dir /var/cache/recc --max_size 20 --grpc_address 127.0.0.1:9092 --http_address 127.0.0.1:9080

# on an agent that reads (review builds, developers)
bazel-remote --dir /var/cache/recc --max_size 20 --grpc_address 127.0.0.1:9092 --http_address 127.0.0.1:9080 \
  --grpc_proxy.url grpc://cache.example:9092
```

`grpc://` sends the password unencrypted; `grpcs://` with `--tls_cert_file` and `--tls_key_file` on the server does not, and with a private
certificate authority each agent also needs `--grpc_proxy.ca_file`.
`--max_size` is in GiB. Then, in each agent's `buildstream.conf`:

```yaml
remote-execution:
  storage-service:
    url: http://127.0.0.1:9092
  action-cache-service:
    url: http://127.0.0.1:9092
    push: true        # false on an agent that reads
```

**Who writes.** Whoever writes a result changes what everybody links, so the server decides, not the agent: without the password an
upload stays on the agent that made it, whatever its `push:` says.

**Where to put it.** A hit makes about three round trips. In [round 287's readings](../design/recc-cache-and-farm.md) of small C files a warm build
took 5.7 s beside the server, 7.8 s at 10 ms and 13.8 s at 40 ms, against 10.6 s with no server. Those builds asked the server directly. An
agent's own bazel-remote adds to that the first time it fetches a result, since it asks the shared one for each output: 19.4 s at 40 ms. So
keep the shared server within about 10 ms of the agents, or measure first.

## Bound the wait

A shared server that dies costs misses. One that hangs stops the build: it still accepts connections, neither BuildStream nor bazel-remote
gives up on it, and every waiting compile keeps its job slot. So put a proxy that asks the server for its health between each agent's
bazel-remote and the shared one. With [HAProxy](https://www.haproxy.org/) that is one file on each agent:

```haproxy
# /etc/haproxy/haproxy.cfg
global
  maxconn 2000
defaults
  mode tcp
  timeout connect 2s
  timeout client 1h
  timeout server 1h
frontend recc
  bind 127.0.0.1:9192
  default_backend shared
backend shared
  option httpchk GET /status
  timeout check 1s
  default-server inter 1s fastinter 500ms fall 2 rise 2 on-marked-down shutdown-sessions
  server shared cache.example:9092 check port 8080
```

and the agent's bazel-remote is given `127.0.0.1:9192` in place of `cache.example:9092`. Two failed checks, about three seconds, close the
connections to the hung server, and the rest of the build is misses. When the server answers twice again, the next connection reaches it.
A server whose `/status` answers while its gRPC side does not is not caught.

Where the shared server speaks TLS, HAProxy does too, and the agent's bazel-remote keeps `grpc://127.0.0.1:9192`:

```haproxy
  server shared cache.example:9092 ssl alpn h2 ca-file /etc/ssl/certs/ca-certificates.crt verifyhost cache.example check port 8080 check-ssl check-alpn http/1.1
```

## When a server is lost

| what | the build |
|---|---|
| the shared server dies while a build runs | ends well; what it had not fetched is compiled |
| the shared server is down, or hangs, when an agent's bazel-remote starts | that one does not start; start it without the shared one's address, or take the block out |
| the agent's bazel-remote is down | every element BuildStream builds fails, one that runs no command too |
| the shared server accepts connections and answers nothing | with the proxy above, as when it dies; without it, the build all but stops |
| the agent's bazel-remote does the same | the build stops |

`bga capture run` says so while it happens, once, when for five seconds the build has used less than a quarter of a core and no recc has had
a compiler under it:

```text
Warning: nothing compiles: 2 compiles waited 5 s for the cache at http://127.0.0.1:33209, or for a server behind it.
```

It needs `RECC_CACHE_ONLY` in the sandbox, as in the example: without it a recc with no compiler may have one on a farm. With no server
in `buildstream.conf` it does not run.

`bga doctor`, and a capture before its build, name a configured server that does not answer. They see the agent's own bazel-remote, not
the shared one behind it, and they do not log in: a refused certificate or password is BuildStream's to report.

## Check it

```bash
examples/stage_cpp_toolchain.sh
cd examples/19-recc-cache-only && python3 shared_cache.py /tmp/recc-out
```

```text
ok   alone        hits=0 misses=257 units=257 rc=0 seconds=23.0
ok   alone again  hits=257 misses=0 units=257 rc=0 seconds=8.0
ok   ci           hits=0 misses=257 units=257 rc=0 seconds=18.4
ok   reader       hits=257 misses=0 units=257 rc=0 seconds=8.6
ok   refused      put=200 reader=200 shared=404
ok   lost         hits=1 misses=50 units=257 rc=0 seconds=50.6 killed=True
```

Seconds are whole `bst` runs on a 4-core container, 2026-12-24, one run; the counts are what the script checks. `lost` compiles larger files,
and 206 of its 257 units looked up a dead server, which recc counts as neither a hit nor a miss.

## Is it worth it?

Capture a build with `--recc-metrics redirect` and read `recc-cache-worth` in `bga analyze --plane2`. On a second machine, whose first build
this is, with the report of the build that compiled the units to price them:

```bash
bga capture report now.json --json --recc-price-from first.json > priced.json
```

```text
recc's cache answered 257 of 257 lookups and saved 7.3 s of CPU
    giant.bst: 257 of 257 lookups hit; recc waited 0.8 s in lookups, 0.6 s in fetches; CPU saved: 7.3 s
    from the server at http://127.0.0.1:37563: 257 hits this machine did not hold, if only recc writes results to it
    this host's network during the build, every program's: 3.2K in, 20.5K out
```

The third line is the server's worth: hits this machine already held need no server. Here the server is on the same host, so its bytes are
not in the last line, which leaves loopback out.
