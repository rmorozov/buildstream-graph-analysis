"""UX-2592: a capture's documents as the tree under test writes them, each from its own producer.

Every name a build owns is spelled with `falcon` or `osprey`, so a reader can grep an export for it.
"""

import dataclasses
import json
import os
import time

from tools import bst_extract_run
from tools import bst_native_build_tracer as tracer
from tools.jobserver import ledger as ledger_module
from tools.jobserver import report_block
from tools.jobserver.lifecycle import BrokerCounts
from tools.native_trace import bwrap_shim, pool_escapes

ELEMENT, OTHER = "falcon/engine.bst", "sub.bst:osprey-core.bst"
WALL_S = 1_797_967_060.25  # 2026-12-22, a real capture's own second
CEILING = 4
SHIM = 5000  # the pid of ELEMENT's shim

_BARE = (1, 0, "make -C /src/falcon MAKEFLAGS=-j", "3,4@1:1", "whole")
_OWN = [
    (1, 0, "sh -c /src/falcon/build.sh", "3,4@1:1", "whole"),
    (2, 1, "/usr/bin/make -j8 -C /src/falcon osprey", "fifo:/tmp/falcon/pool@1:5", "whole"),
    (3, 2, "cc -c /src/falcon/osprey.c", "fifo:/tmp/falcon/pool@1:5", "whole"),
    (4, 1, "samu -C /src/falcon", "3,4@1:1", "cut"),
    (5, 1, "make -j", "7,7@1:6", None),
]
#: Two makes on the pool, two compiles each: four jobs under a ceiling of 2, and no make named.
_OVER = [
    (1, 0, "sh -c /src/falcon/over.sh", "3,4@1:1", "whole"),
    *((n, 1, f"make -C /src/falcon/{n}", "3,4@1:1", "whole") for n in (2, 3)),
    *((n, n // 2, f"cc /src/osprey/{n}.c", "3,4@1:1", "whole") for n in (4, 5, 6, 7)),
]


def _rows(t: float) -> list:
    wrapper = {"inv": "", "t": t, "element": ELEMENT}
    relay = {"subpool": "1:9", "width": 4, "start": 7, "element": OTHER, "tool": "make-relay"}
    pool = {"busy_cores": 1.0, "reason": "falcon", "vault": 1}
    make = {"tool": "make", "inv": "77", "make": "14:7:9", "element": ELEMENT, "t": t}  # UX-3742
    ended = {"at_ns": 10**9, "end_ns": 3 * 10**9, "held_ns": 2 * 10**9, "held_max": 1, "wait_ns": 10**9}
    return [
        {"t_us": int(t * 1e6), "pool": 3, "action": "hold", "cause": "no_sample", "mono_s": 1.0, **pool},
        {"t_us": int(t * 1e6) + 250_000, "pool": 2, "action": "withdraw", "cause": "cpu_psi", "mono_s": 1.25, **pool},
        {"event": "client", **make, "at_ns": 10**9},
        {"event": "client_end", **make, **ended},
        {"event": "alone", **make},
        {"event": "acquire", "pid": 11, "tokens": 2, "tool": "ninja", "want": 2, "got": 2, "wait_s": 0.5, **wrapper},
        {"event": "acquire", "pid": 12, "tokens": 1, "tool": "falcon-ld", **{**wrapper, "t": 0}},
        {"event": "acquire", "pid": 13, "tokens": 1, "want": 1, "got": 1, "wait_s": 0.1, "inv": "", "t": t, **relay},
        {"event": "release", "pid": 11, "tokens": 2, "tool": "ninja", **{**wrapper, "t": t + 1.5}},
        {"event": "leaked", "pid": 13, "tokens": 1, "cause": "sandbox_exit", "inv": "", "start": 7, "t": t + 2},
        {"event": "admission_wait", "element": ELEMENT, "wait_us": 1200},
        {
            "event": "final",
            "source": "controller",
            "tickets_booked": 1,
            "refills": {"sandbox_exit": 1, "wrapper_audit": 0, "drain_back": 0},
            "idle_token_s": 1.0,
            "vault_empty_s": 0.0,
            "sampled_s": 2.0,
            "proxy_empty_s": {ELEMENT: 0.25},
            **dict.fromkeys(ledger_module.CONSERVATION_KEYS, 1),
            "balanced": None,
            "unknown": "a sentence about /src/falcon",
        },
    ]


def _decisions(scratch) -> str:
    log = scratch / "decisions.jsonl"
    opts = ["--dir", "/buildstream/acme-falcon/falcon/engine.bst", "--setenv", "MAKEFLAGS", "-j4"]
    context = {"element_kind": "falcon_kind", "nonce": "165f5745701d1846"}
    for name, extra in ((ELEMENT, {}), (None, {"forced_auth": ("fifo", "annotation")})):
        assert bwrap_shim.record_jobserver_decision(str(log), opts, name, 4, {**context, **extra})
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert all(row["build_root"] for row in rows), rows
    owners = {tracer.build_root_key(rows[0]["build_root"]): [ELEMENT, OTHER]}
    shared, _counts = tracer.qualify_decisions(rows, owners)
    owned, _counts = tracer.qualify_decisions(rows, {k: [ELEMENT] for k in owners}, {ELEMENT: "make"})
    copies = [{**row, "dir_tag": "falcon/over.bst"} for row in (*shared, *owned)]
    rows = [{**row, "pid": SHIM + n} for n, row in enumerate([*rows, *copies])]  # a sandbox each, one of them ELEMENT's
    rows[-1] |= {"sandbox_make": "GNU Make 4.4.1", "auth_style": "fifo", "refused": "show_lost"}
    log.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return str(log)


def _escapes() -> tuple:
    out: dict = {}
    bare = [_BARE, (2, 1, "make -j9 osprey", "3,4@1:1", None)]
    for name, rows in (("falcon/over.bst", _OVER), (ELEMENT, _OWN), (OTHER, bare)):
        fold = pool_escapes.Fold(ceiling=2, gate="staged")
        for pid, ppid, cmd, auth, framing in rows:
            fold.start("inv", (name, pid, ppid, float(pid), cmd, auth, framing, 100 + pid), inv="inv")
        for pid, *_ in rows:
            fold.end("inv", pid, pid + 10.0, 1000)
        out |= fold.escapes()
        notes = fold.notes()
    return out, notes


def jobserver_block(scratch, t: float = WALL_S) -> dict:
    """What a `--jobserver N --plan --bst-patch jobserver` capture adds to `plane2.json`."""
    paths = {n: scratch / n for n in ("ledger.jsonl", "status.json", "broker.json")}
    paths["ledger.jsonl"].write_text("".join(json.dumps(r) + "\n" for r in _rows(t)), encoding="utf-8")
    paths["status.json"].write_text('{"controller_stopped": true}', encoding="utf-8")
    counts = BrokerCounts(*(1 for _ in dataclasses.fields(BrokerCounts)))
    paths["broker.json"].write_text(json.dumps(dataclasses.asdict(counts)), encoding="utf-8")
    decisions = _decisions(scratch)
    block = report_block(
        {
            "jobserver": CEILING,
            "jobserver_seed": CEILING - 1,
            "jobserver_auth": "fd",
            "jobserver_pool_mode": "dynamic",
            "capacity": CEILING,
            "jobserver_ledger_path": str(paths["ledger.jsonl"]),
            "jobserver_status_path": str(paths["status.json"]),
            "plan_path": "/home/falcon/plan/analyze.json",
            "broker_status_path": str(paths["broker.json"]),
            "element_kinds_present": True,
            "jobserver_decisions_path": decisions,
            "jobserver_wrappers": tracer.probe_jobserver_wrapper_policy(),
            "pid_to_element": {},
            "tool_pids": {ELEMENT: {11, 12}},
            "element_ends": {},
            "psi_withdraw_counter": lambda _path: 0,
            "held_invocations": {ELEMENT: [str(SHIM)]},
        }
    )
    block["jobserver_pool"]["max_jobs"] = {"predicted": 4, "bst": [4]}
    # UX-2611: no new capture writes it; an old one still exports it
    admission = {"pool_size": 4, "wait_total_us": 1200, "ranked_grants": 1, "ranking_source": "structural"}
    escapes, notes = _escapes()
    return {
        **block,
        "jobserver_admission_pool": admission,
        "jobserver_escapes": escapes,
        "jobserver_gate": notes,
        "jobserver_seed_bound": "cgroup",
        "project_max_jobs": 4,
        "bst_patch": "jobserver",
        "bst_patch_version": "2.8.2",
        "cache_key_set": {"sha256": "d2" * 32, "elements": 2},
    }


def cpu_series(monotonic: float = 296.25) -> dict:
    rows = [{"pid": 9, "element": ELEMENT, "t": monotonic + n, "cpu_us": n * 500_000} for n in range(3)]
    return tracer.element_cpu_series(rows)


def fingerprint() -> dict:
    keys = {"sha256": "d2" * 32, "elements": 2}
    return bst_extract_run._graph_fingerprint(keys, [ELEMENT], ["-o", "falcon", "on"], 4, [OTHER])


def host_samples(scratch) -> list:
    path = scratch / "host-samples.jsonl"
    with tracer.HostSampler(str(path), interval_s=0.05) as sampler:
        deadline = time.monotonic() + 10
        while sampler.samples < 3 and time.monotonic() < deadline:
            time.sleep(0.02)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) >= 3 or not os.path.exists("/proc/stat"), rows
    return rows
