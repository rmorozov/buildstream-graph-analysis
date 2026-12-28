"""A pid the sampler first saw as its parent's fork is keyed by the image it execs, never the fork's (UX-2289)."""

from tools.vcpu import lab


def sampled(monkeypatch, frames, element=None):
    """Run the sampler over `frames`: each {pid: (comm, ppid, exe)}; /proc is staged, the element is `planted.bst`."""
    now = {}
    monkeypatch.setattr(lab.runcg, "members", lambda cg: list(now))
    monkeypatch.setattr(lab, "_stat", lambda pid: (now[pid][0], now[pid][1], 0, 0, 100))
    monkeypatch.setattr(lab, "_status", lambda pid: (1, "0-3", [pid]))
    named = element or (lambda pid: now[pid][3] if len(now[pid]) > 3 else "planted.bst")
    monkeypatch.setattr(lab, "_element", named)
    monkeypatch.setattr(lab.os, "readlink", lambda path: now[int(path.split("/")[2])][2])
    sampler = lab.Sampler("cg")
    for frame in frames:
        now.clear()
        now.update(frame)
        sampler._sample()
    return sampler.table()


def test_a_fork_seen_before_its_exec_is_keyed_by_the_tool_it_becomes(monkeypatch):
    fork = {10: ("python3", 1, "/usr/bin/python3.13")}
    tool = {10: ("affine-tool", 1, "/t/affine-tool"), 11: ("affine-tool", 10, "/t/affine-tool")}
    tool |= {12: ("affine-tool", 10, "/t/affine-tool")}
    table = sampled(monkeypatch, [fork, tool])
    assert table["planted.bst|affine-tool"]["children"] == 2, table


def test_a_pid_that_never_execs_keeps_its_first_image(monkeypatch):
    table = sampled(monkeypatch, [{10: ("python3", 1, "/usr/bin/python3.13")}] * 2)
    assert list(table) == ["planted.bst|python3.13"]


def test_a_pid_read_mid_exec_with_the_new_comm_and_the_old_image_is_read_again(monkeypatch):
    """The C5a red beside a suite run: the affine tool's parent stayed `python3.13`, its 3 children read 0 (UX-2289)."""
    torn = {10: ("affine-tool", 1, "/usr/bin/python3.13")}
    tool = {10: ("affine-tool", 1, "/t/affine-tool"), 11: ("affine-tool", 10, "/t/affine-tool")}
    table = sampled(monkeypatch, [torn, tool])
    assert table["planted.bst|affine-tool"]["children"] == 1, table


def test_an_exec_whose_environ_is_not_there_yet_is_asked_for_its_element_again(monkeypatch):
    """`/proc/<pid>/exe` names the new image before `environ` is set up: 8,167 of 51,069 reads in a tight loop."""
    fork = {10: ("python3", 1, "/usr/bin/python3.13", "")}
    early = {10: ("affine-tool", 1, "/t/affine-tool", "")}
    tool = {10: ("affine-tool", 1, "/t/affine-tool"), 11: ("affine-tool", 10, "/t/affine-tool")}
    for frames in ([early, tool], [fork, early, tool]):
        table = sampled(monkeypatch, frames)
        assert table["planted.bst|affine-tool"]["children"] == 1, (frames, table)


def test_a_pid_with_no_element_is_not_asked_for_one_at_every_sample(monkeypatch):
    """300 such pids cost 55 ms of CPU a sample; an exec asks anew."""
    asked, shell = [], {10: ("sh", 1, "/usr/bin/dash", "")}
    tool = {10: ("affine-tool", 1, "/t/affine-tool")}
    monkeypatch.setattr(lab, "_ASKS", 3)
    frames = [shell] * 20
    sampled(monkeypatch, frames, element=lambda pid: asked.append(pid) or "")
    assert len(asked) == 1 + 3
    assert "planted.bst|affine-tool" in sampled(monkeypatch, [*frames, tool])


def test_a_fork_seen_with_its_parents_environ_takes_the_element_its_exec_carries(monkeypatch):
    """The fork has the stub's environ (no BST_TRACE_ELEMENT); the exec's names planted.bst."""
    fork = {10: ("python3", 1, "/usr/bin/python3.13", "")}
    tool = {10: ("affine-tool", 1, "/t/affine-tool"), 11: ("affine-tool", 10, "/t/affine-tool")}
    table = sampled(monkeypatch, [fork, tool])
    assert table["planted.bst|affine-tool"]["children"] == 1, table
