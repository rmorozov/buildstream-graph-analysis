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

## When a server is lost

| what | the build |
|---|---|
| the shared server dies while a build runs | ends well; what it had not fetched is compiled |
| the shared server is down when an agent's bazel-remote starts | that one does not start; start it without the shared one's address, or take the block out |
| the agent's bazel-remote is down | every element BuildStream builds fails, one that runs no command too |
| a server accepts connections and answers nothing | the build all but stops (`UX-3274`, open) |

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
and 206 of its 257 units looked up a dead server, which recc counts as neither a hit nor a miss (`UX-3272`).
