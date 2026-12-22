"""UX-1828: the walk draws the host's clients `spawn(element=None)` never put on a sandbox's proxy - a host pid on a
running element's proxy FIFO, a second hold of one process, a reused host pid on another FIFO, a stale pid map, a
make's own FIFO, a live holder at a solo stop - every draw from a second stream, so a walk with them off is the old
one but for one fault: the stop's vouch is a paused site now, and `RARE_P` faults it at 0.5 where the old walk, which
parked there too, drew against `FAULT_P`.
"""

import hashlib
import inspect
import json
import re
import textwrap

import pytest

from tests import jobserver_harness
from tests.jobserver_harness import Harness, Violation
from tools.jobserver import broker as _broker

ACTORS = (
    "host client on a proxy",
    "host client on the vault",
    "host client on a foreign fifo",
    "host client on the vault, solo",
    "a second hold of one host process",
    "a reused host pid on another fifo",
    "a stale host pid mapped to another element",
    "host holder at its element's exit",
    "a host holder gives back after its element's exit",
    "live holder at stop",
    "an audit met a dead untagged host holder of a deferred exit",
)

#: Walk seeds a test names, each trace's digest at 7cf0426a0, before any host draw: `_digest` below. 2356, 4516 and 5191
#: re-pinned at UX-1831: where an exit's payment meets a failed read or a late row, it now looks again first.
PINNED = {
    3: "78f598d210b6139d",
    5: "d55ac06d5eee688f",
    94: "6dd64d5f0dd0ba78",
    110: "b2c61579c7a84c56",
    259: "97a3d143c5f0aaca",
    271: "3a7a1a384ff26f1d",
    294: "db574d89054fc672",
    390: "154ffda17895834d",
    415: "d46d99d4b594d3a9",
    575: "7f46e90e713f8d29",
    837: "e4beb4f9b256b6d4",
    974: "846b8964d01049af",
    1009: "89933a68730ac96c",
    1133: "73a7a8717a2d1e84",
    1271: "9715855cac74e57e",
    1613: "da5505bd65a5b6ae",
    1717: "27d08ea184457904",
    1773: "218a39cb7f982363",
    2211: "e270c820e1fa4b68",
    2264: "8f7495bb204719a8",
    2356: "1e86b7a3638f6556",
    2357: "1d620597bd4eaf6c",
    2411: "d524032547444006",
    2573: "1a6c12db43f76fe3",
    4235: "88910d0a5ba58685",
    4516: "5be98bebe048392e",
    4808: "b5c29dd11a00268d",
    4809: "f9203ed3538321a5",
    5191: "1629666b2ac553bb",
    7362: "df5efba1dce2e655",
    10808: "006679b8e63290fa",
    12444: "91d880b96c2f1fe8",
}
#: 4924 is red at 7cf0426a0 (UX-1833's open row): its host draws are off all the same.
OFF = [*PINNED, 4924]


def _digest(harness, tmp_path, read=str):
    trace = [re.sub(r":\d+'", "'", read(str(step)).replace(str(tmp_path), "TMP")) for step in harness.trace]
    return hashlib.sha256(json.dumps(trace).encode()).hexdigest()[:16]


def _the_old_walk(harness, tmp_path):
    """`_digest`, the vouch's fault read as the old walk's `FAULT_P` reads it: none."""
    return _digest(harness, tmp_path, lambda step: re.sub(r"('_vouched:\d+'), 'EIO'", r"\1, None", step))


def _hosts(seed):
    return jobserver_harness.random.Random(seed ^ jobserver_harness.VIA_KEY).random() < jobserver_harness.HOSTS_P


@pytest.mark.parametrize("seed", OFF)
def test_a_walk_a_test_pins_draws_no_host_client(seed):
    assert not _hosts(seed), f"seed {seed} draws host clients: its pinned schedule moved"


@pytest.mark.parametrize("seed", PINNED)
def test_a_pinned_walk_keeps_its_schedule(tmp_path, monkeypatch, seed):
    harness = jobserver_harness.walk(tmp_path, monkeypatch, seed)
    assert (harness.hosts, _digest(harness, tmp_path)) == (False, PINNED[seed])


def test_a_hosts_off_walk_is_the_old_one_but_for_the_vouchs_fault(tmp_path, monkeypatch):
    """Seed 399 reaches the stop's `_vouched` open: 7cf0426a0 draws no fault there, the head's `RARE_P` does."""
    monkeypatch.setattr(jobserver_harness, "HOSTS_P", 0)
    harness = jobserver_harness.walk(tmp_path, monkeypatch, 399)
    assert any(re.fullmatch(r"\('shutdown', 'open', '_vouched:\d+', 'EIO'\)", str(step)) for step in harness.trace)
    assert _the_old_walk(harness, tmp_path) == "d5dc8939ae31a930"  # 7cf0426a0's digest of seed 399


def test_the_vouch_is_faulted_at_the_rare_rate():
    assert jobserver_harness.RARE_P[("_vouched", "open")] == 0.5


def test_every_host_actor_is_drawn_in_the_tiers_seeds(tmp_path, monkeypatch):
    seen = {}
    for seed in range(100):
        with monkeypatch.context() as patch:
            harness = jobserver_harness.walk(tmp_path / str(seed), patch, seed)
        for name, count in harness.drawn.items():
            seen[name] = seen.get(name, 0) + count
        if all(seen.get(name) for name in ACTORS):
            break
    assert [name for name in ACTORS if not seen.get(name)] == []


def test_a_host_draw_takes_nothing_from_the_main_stream(tmp_path, monkeypatch):
    """The main stream's state is the same before and after each host step and each stop-time draw."""
    for name in ("_host_step", "_survives", "_dies_at_the_vouch"):
        real = getattr(Harness, name)

        def watched(self, *args, _real=real, _name=name):
            before = self.rng.getstate()
            try:
                return _real(self, *args)
            finally:
                assert self.rng.getstate() == before, f"{_name} drew from the main stream"

        monkeypatch.setattr(Harness, name, watched)
    drawn = 0
    for seed in range(100):
        if _hosts(seed):
            harness = jobserver_harness.walk(tmp_path / str(seed), monkeypatch, seed)
            drawn += sum(harness.drawn.values())
    assert drawn, "no seed drew a host client"


def _mutated(monkeypatch, method, old, new):
    """`Broker.method` with `old` replaced by `new` in its source, compiled in the module's own globals."""
    source = textwrap.dedent(inspect.getsource(getattr(_broker.Broker, method)))
    assert source.count(old) == 1, f"{old!r} is not once in {method}"
    scope = {}
    exec(compile(source.replace(old, new), _broker.__file__, "exec"), vars(_broker), scope)
    monkeypatch.setattr(_broker.Broker, method, scope[method])


_ELEMENT = 'element = src if kind != "vault" and src in self.running and src in self.proxy_fds else None'
_PAID = 'paid = kind == "proxy" and not (src in self.running and (own or src not in self._exited))'
_FIFO = "if fifo:\n        if fifo in self._fifo_of:"
#: A fix of the lane, reverted: (method, text, replacement, the first seed of 0-2000 it reds, whether it reds there
#: only with host draws on). UX-1832's `_exited` rule (`(own or src not in self._exited)` read as True) reds no seed of
#: 0-2000: its straddle cell stays its guard.
REVERTED = {
    "UX-1832 a running proxy's hold goes to the vault": ("_audit_wrapper_leaks", _ELEMENT, "element = None", 27, True),
    "UX-1832 a foreign run is refunded": (
        "_audit_wrapper_leaks",
        'if kind == "foreign" or paid or',
        "if paid or",
        2,
        True,
    ),
    "UX-1834 one run per scope": ("_runs", "if runs and runs[-1][0] == source:", "if runs:", 612, True),
    "UX-1835 the pid map before the fifo": (
        "_source",
        _FIFO,
        "if fifo and not (key is not None and (self.pid_to_element if pid_map is None else pid_map).get(key[0])):\n"
        "        if fifo in self._fifo_of:",
        57,
        True,
    ),
    "UX-1835 a foreign fifo read as the vault": (
        "_source",
        '("vault", None) if self._vault_id in (None, fifo) else ("foreign", None)',
        '("vault", None)',
        2,
        True,
    ),
    "round 202 an untagged holder of an exited proxy is refunded": (
        "_audit_wrapper_leaks",
        _PAID,
        'paid = kind == "proxy" and bool(own) and not (src in self.running and (own or src not in self._exited))',
        56,
        True,
    ),
}


@pytest.mark.parametrize("fix", REVERTED)
def test_a_seed_reds_for_each_fix_of_the_lane_reverted(tmp_path, monkeypatch, fix):
    method, old, new, seed, only_with_hosts = REVERTED[fix]
    jobserver_harness.walk(tmp_path / "fixed", monkeypatch, seed)
    with monkeypatch.context() as patch:
        _mutated(patch, method, old, new)
        with pytest.raises(Violation):
            jobserver_harness.walk(tmp_path / "reverted", patch, seed)
    if only_with_hosts:
        with monkeypatch.context() as patch:
            patch.setattr(jobserver_harness, "HOSTS_P", 0)  # the old walk: the same seed, no host draw
            _mutated(patch, method, old, new)
            jobserver_harness.walk(tmp_path / "off", patch, seed)


def test_defer_doubles_schedule_is_reached_by_seed_56(tmp_path, monkeypatch):
    """An untagged host holder of a proxy dies while its element's exit is deferred: the audit meets it there."""
    harness = jobserver_harness.walk(tmp_path, monkeypatch, 56)
    assert harness.drawn["an audit met a dead untagged host holder of a deferred exit"] > 0


def test_a_seed_reds_once_the_exit_pays_a_live_holder_again(tmp_path, monkeypatch):
    """UX-2083: with no look at who lives or what landed since, seed 25's exit pays a token its holder still has."""
    jobserver_harness.walk(tmp_path / "fixed", monkeypatch, 25)
    monkeypatch.setattr(_broker, "_holder_lives", lambda key: False)
    monkeypatch.setattr(_broker.Broker, "_rows_of", lambda self, element: ())
    with pytest.raises(Violation, match="'s exit pays 1, a live holder's among them|refunded 1 for"):
        jobserver_harness.walk(tmp_path / "reverted", monkeypatch, 25)


def _solo_stop_with_a_live_holder(tmp_path, monkeypatch, fault=lambda actor: None):
    harness = Harness(tmp_path, monkeypatch, solo=True, ceiling=10, admission=False)
    holder = harness.spawn()
    harness.take(holder, 2)
    harness.acquire(holder)
    harness.stop(fault=fault)
    assert harness.violations == [] and holder.alive
    return harness.final_rows()[-1]


def test_a_live_vouched_holder_at_the_stop_is_outstanding_and_the_books_balance(tmp_path, monkeypatch):
    row = _solo_stop_with_a_live_holder(tmp_path, monkeypatch)
    assert (row["balanced"], row["outstanding"], row["vault"], row["pool"]) == (True, 2, 7, 9)


def test_a_live_holder_the_final_read_cannot_vouch_for_is_no_verdict(tmp_path, monkeypatch):
    row = _solo_stop_with_a_live_holder(
        tmp_path, monkeypatch, lambda actor: "EIO" if actor.key == ("_vouched", "open") else None
    )
    assert (row["balanced"], row["unknown"] is None) == (None, False)


def test_a_live_holder_past_its_elements_exit_reads_open_to_the_holds_report(tmp_path, monkeypatch):
    """UX-2083: the exit leaves the live holder's acquire open: `report_check` names it in every reader."""
    harness = Harness(tmp_path, monkeypatch, elements=("a.bst",), ceiling=4, admission=False)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")
    holder = harness.spawn(None, tagged=False, via="a.bst")
    harness.take(holder, 1)
    harness.acquire(holder)
    harness.clock += 1.0
    harness.exit_sandbox("a.bst")
    for _ in range(4):
        harness.tick("broker")
    assert (holder.alive, holder.held, holder.paid) == (True, 1, 0)
    harness.report_check()


def test_a_make_fifos_tokens_are_no_pool_tokens_to_the_final_rows_ceiling(tmp_path, monkeypatch):
    """A live holder of three tokens from its own FIFO is outstanding in the final row: vault 3 + 3 > ceiling 4."""
    harness = Harness(tmp_path, monkeypatch, elements=("a.bst",), ceiling=4, admission=False)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.tick("broker")
    holder = harness.spawn(None, tagged=False, foreign=True)
    harness.take(holder, 3)
    harness.acquire(holder)
    harness.stop()
    harness.check()
    harness.readers_check()
    harness.drop_foreign()
    assert harness.final_rows()[-1]["outstanding"] == 3
