"""UX-1510: the 16 token-path reproductions from the reviews of PRs #359 and #362, each a named
schedule of the real actors under `tests/jobserver_harness.py`. A test names its review comment as
`<PR>_<pool.py line>`; the harness checks its invariant after every step, so each schedule asserts
only what the comment reported and the harness cannot see on its own.
"""

from tests.jobserver_harness import Harness

A, AB = ("a.bst",), ("a.bst", "b.bst")


def _harness(tmp_path, monkeypatch, elements=A, **kwargs):
    return Harness(tmp_path, monkeypatch, elements=elements, **{"ceiling": 4, "admission": False} | kwargs)


def _run(harness, element, max_jobs=4):
    """`element`'s sandbox starts and the broker's next poll grants it up to `max_jobs - 1`."""
    harness.start_sandbox(element)
    harness.admit(element, via=None, max_jobs=max_jobs)
    harness.tick("broker")


def _final(harness, **stop):
    harness.stop(**stop)
    return harness.final_rows()[-1]


def test_359_258_a_sandbox_exit_and_the_audit_refund_a_grant_once(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, AB, ceiling=5)
    _run(harness, "a.bst")
    holder = harness.spawn("a.bst")
    harness.take(holder, 2)
    harness.acquire(holder)
    harness.exit_sandbox("a.bst")
    _run(harness, "b.bst")  # one poll: a's exit refund, the audit, then b's grant
    harness.tick("broker")
    assert harness.refund == {("E", "a.bst"): 2} and harness.broker.granted["b.bst"] == 3
    harness.exit_sandbox("b.bst")
    assert _final(harness)["balanced"] is True
    harness.close()


def test_359_422_a_wrapper_that_releases_between_the_audits_reads_is_not_refunded(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, solo=True)
    holder = harness.spawn()
    harness.take(holder, 3)
    harness.acquire(holder)
    harness.run_to("audit", "kill")  # the tail read holds its acquire; the liveness test is next
    harness.release(holder)
    harness.give_back(holder)
    harness.tick("audit")
    assert harness.refund == {} and harness.count(harness.vault) == 3
    assert _final(harness)["balanced"] is True
    harness.close()


def test_359_973_a_dead_holder_whose_pid_another_sandbox_reuses_credits_no_other_proxy(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, AB)
    _run(harness, "a.bst", max_jobs=2)
    _run(harness, "b.bst", max_jobs=3)
    holder = harness.spawn("a.bst", tagged=False)  # pid 5 in a's namespace, no element on its rows
    harness.take(holder, 1)
    harness.acquire(holder)
    harness.kill(holder)
    harness.spawn("b.bst")  # b's own pid 5: the trace's map now names b
    harness.clock += 1.0  # the map is re-read once a second
    harness.tick("broker")
    assert (
        harness.count(harness.proxies["a.bst"]) == 1 and harness.count(harness.proxies["b.bst"]) == 2
    )  # UX-1835: by its fifo
    harness.exit_sandbox("a.bst")
    harness.exit_sandbox("b.bst")
    final = _final(harness)  # UX-1721: a's exit closes the untagged hold that read its proxy
    assert (final["pool"], final["vault"], final["outstanding"], final["balanced"]) == (3, 3, 0, True)
    harness.close()


def test_359_422_a_pid_reused_between_the_audits_reads_is_not_refunded(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, solo=True)
    first = harness.spawn()
    harness.take(first, 3)
    harness.acquire(first)
    harness.run_to("audit", "kill")  # the tail read holds its acquire
    harness.finish_client(first)
    harness.reap(first)
    harness.run_to("audit", "open", "refresh")  # no such pid: judged gone; the re-read is next
    second = harness.spawn(pid=first.pid)  # the same key, a new process
    harness.take(second, 2)
    harness.acquire(second)
    harness.tick("audit")
    assert harness.refund == {} and harness.count(harness.vault) == 1
    harness.finish_client(second)
    assert _final(harness)["balanced"] is True
    harness.close()


def test_359_873_an_invocation_with_no_namespace_tag_credits_no_other_proxy(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, AB, unproxied=A)  # a's sandbox binds the vault itself
    _run(harness, "b.bst", max_jobs=2)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    holder = harness.spawn("a.bst", tagged=False, nspid=False)
    harness.take(holder, 1)
    harness.acquire(holder)
    harness.exit_sandbox("a.bst")  # a dead invocation
    harness.spawn("b.bst")  # pid 5 is b's in the trace's map
    harness.clock += 1.0
    harness.tick("broker")
    assert harness.count(harness.proxies["b.bst"]) == 1 and harness.refund == {
        ("c", 0): 1
    }  # UX-1835: the vault it read
    harness.exit_sandbox("b.bst")
    final = _final(harness)
    assert final["balanced"] is True and final["outstanding"] == 0
    harness.close()


def test_359_398_a_namespace_seen_in_part_does_not_prove_its_holder_dead(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, solo=True)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    holder = harness.spawn("a.bst")
    harness.take(holder, 2)
    harness.acquire(holder)
    harness.scan_to("audit", "status", holder, "EIO")  # pid 1 readable, the holder's status not
    harness.tick("audit")
    assert harness.refund == {} and harness.count(harness.vault) == 1
    harness.release(holder)
    harness.give_back(holder)
    harness.exit_sandbox("a.bst")
    assert _final(harness)["balanced"] is True
    harness.close()


def test_362_1490_a_stop_during_an_exit_refund_publishes_no_counts(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    _run(harness, "a.bst")
    harness.exit_sandbox("a.bst")
    harness.run_to("broker", "write")  # the exit refund's vault write, its debt already popped
    final = _final(harness, timeouts={"broker"})
    assert final["source"] == "broker" and final["balanced"] is None and final["unknown"]
    harness.close()  # the write lands after the books, which said unknown


def test_362_1496_a_marker_written_after_the_last_poll_drains_before_the_final_row(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    _run(harness, "a.bst")
    harness.exit_sandbox("a.bst")  # after the poll; no tick follows
    final = _final(harness)
    assert final["balanced"] is True and final["vault"] == 3 and final["lent"] == 0
    harness.close()


def test_362_1704_an_admission_token_owed_at_stop_goes_home_before_the_final_row(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, admission=True)
    harness.start_sandbox("a.bst")
    harness.run_to("admission", "write")  # the grant into a's admission proxy
    harness.run_to("admission", "write", fault="EIO")  # the rest going home is refused
    assert harness.admission.unsent == 2
    harness.admit("a.bst")
    harness.exit_sandbox("a.bst")  # the shim's own token is home
    final = _final(harness)
    assert final["source"] == "broker" and final["balanced"] is True and final["vault"] == 3
    harness.close()


def test_362_1385_a_worker_past_its_join_keeps_its_fds_until_it_exits(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    _run(harness, "a.bst")
    harness.exit_sandbox("a.bst")
    harness.run_to("broker", "read", "_read_tokens")
    while harness.actors["broker"].info["fd"] != harness.proxies["a.bst"]:  # suspended before its read of a's proxy
        harness.run_to("broker", "read", "_read_tokens")
    assert _final(harness, timeouts={"broker"})["balanced"] is None
    harness.close()  # teardown hands it the fds; it reads, refunds, exits and closes them
    assert harness.closed == harness.pool_fds


def test_362_1552_a_controller_past_its_join_withholds_the_counts_when_its_row_is_refused(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    harness.cpu_script[:] = [0.5, 1.5]  # the second sample reads 6 busy cores of 4: withdraw
    harness.tick("controller")
    harness.run_to("controller", "read", "_try_withdraw")

    def refuse_its_row(actor):
        return "ENOSPC" if actor.site == "append" and actor.info.get("source") == "controller" else None

    final = _final(harness, timeouts={"controller"}, fault=refuse_its_row)
    assert final["source"] == "broker" and final["balanced"] is None and final["vault"] is None
    harness.close()  # the withdrawal lands after the books, which said unknown


def test_362_1051_an_exit_refund_refused_past_its_wait_stays_owed_until_it_lands(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    _run(harness, "a.bst")
    harness.exit_sandbox("a.bst")
    harness.run_to("broker", "write", fault="EAGAIN")  # a full vault...
    harness.resume("broker")
    harness.resume("broker", "EAGAIN")  # ...past `_PUT_WAIT_S`: nothing lands
    assert harness.broker.debt == {"a.bst": {"drain_back": 3}} and harness.count(harness.vault) == 0
    harness.tick("broker")  # the same poll's settle retries it, writes restored
    assert harness.broker.debt == {} and harness.count(harness.vault) == 3
    assert _final(harness)["balanced"] is True
    harness.close()


def test_362_1050_an_exit_refund_whose_first_write_fails_stays_owed(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    _run(harness, "a.bst")
    harness.exit_sandbox("a.bst")
    harness.run_to("broker", "write", fault="EIO")
    assert harness.broker.debt == {"a.bst": {"drain_back": 3}} and harness.count(harness.vault) == 0
    harness.tick("broker")
    assert harness.broker.debt == {} and harness.count(harness.vault) == 3
    assert _final(harness)["balanced"] is True
    harness.close()


def test_362_1212_a_partial_leak_refund_into_a_running_proxy_retries_only_the_rest(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    _run(harness, "a.bst")
    holder = harness.spawn("a.bst")
    harness.take(holder, 3)
    harness.acquire(holder)
    harness.kill(holder)
    harness.run_to("broker", "write", fault="short")  # the audit's refund: one byte lands...
    harness.resume("broker", "EIO")  # ...then EIO
    harness.tick("broker")
    assert harness.count(harness.proxies["a.bst"]) == 1
    harness.tick("broker")
    assert harness.count(harness.proxies["a.bst"]) == 3 and harness.refund == {("E", "a.bst"): 3}
    harness.exit_sandbox("a.bst")
    assert _final(harness)["balanced"] is True
    harness.close()


def test_362_1267_a_grant_that_lands_part_way_books_what_landed_and_sends_the_rest_home(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch)
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    harness.run_to("broker", "write", fault="short")  # the grant: one of three lands...
    harness.resume("broker", "EIO")  # ...then EIO
    harness.tick("broker")
    assert harness.broker.granted["a.bst"] == 1 and harness.count(harness.vault) == 2
    harness.exit_sandbox("a.bst")
    assert _final(harness)["balanced"] is True
    harness.close()


def test_362_1049_a_refund_refused_through_stop_never_reads_balanced_without_a_broker(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, solo=True)
    holder = harness.spawn()
    harness.take(holder, 3)
    harness.acquire(holder)
    harness.kill(holder)
    final = _final(harness, fault=lambda actor: "EIO" if actor.site == "write" else None)
    assert final["balanced"] is False and final["debt"] == 3
    harness.close()


def test_362_1049_a_refund_refused_through_stop_is_debt_with_a_broker_too(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, unproxied=A)  # a binds the vault: its dead holder is the audit's
    harness.start_sandbox("a.bst")
    harness.admit("a.bst", via=None)
    holder = harness.spawn("a.bst")
    harness.take(holder, 3)
    harness.acquire(holder)
    harness.kill(holder)
    final = _final(harness, fault=lambda actor: "EIO" if actor.site == "write" else None)
    assert final["source"] == "broker" and final["debt"] == 3 and final["outstanding"] == 0
    harness.close()


def test_362_202_an_admission_proxy_that_cannot_be_read_at_stop_withholds_the_counts(tmp_path, monkeypatch):
    harness = _harness(tmp_path, monkeypatch, admission=True)
    harness.start_sandbox("a.bst")
    harness.tick("admission")  # one token granted into a's admission proxy, never read
    harness.end_build()

    def its_read_fails(actor):
        return "EIO" if actor.site == "read" and actor.where.startswith("_read_tokens") else None

    final = _final(harness, fault=its_read_fails)
    assert final["source"] == "broker" and final["balanced"] is None and final["unknown"]
    harness.close()
