"""UX-2215/UX-2216: `tools/patched_arms.py` reads a build's slot seconds outside `Running commands` off bst's own
wallclock stamp, and refuses an unstamped log or a `patched` arm that ran stock bst."""

import json

from tools import patched_arms as p

KEY = "[--:--:--][9f01e1a9]"


def _line(clock, element, action, message):
    return f"1.0 [{clock}]{KEY}[   build:{element}          ] {action:<7} {message}"


def _job(element, start, run, ran, end):
    return [
        _line(start, element, "START", f"proj/{element}/9f-build.20261218-094607.log"),
        _line(start, element, "START", "Staging dependencies at: /"),
        _line(run, element, "START", "Running commands"),
        _line(ran, element, "SUCCESS", "Running commands"),
        _line(ran, element, "START", "Caching artifact"),
        _line(end, element, "SUCCESS", f"proj/{element}/9f-build.20261218-094607.log"),
    ]


def test_the_slot_less_the_sandbox_is_the_outside_time():
    log = "\n".join(_job("giant.bst", "10:00:00.000000", "10:00:01.250000", "10:00:05.250000", "10:00:06.500000"))
    spans, stamped = p.held(log)
    assert stamped == 6
    assert spans == {"giant.bst": (6.5, 4.0)}


def test_a_job_across_midnight_is_not_negative():
    log = "\n".join(_job("a.bst", "23:59:59.500000", "23:59:59.750000", "00:00:01.000000", "00:00:01.500000"))
    spans, _ = p.held(log)
    assert spans["a.bst"] == (2.0, 1.25)


def _out(tmp_path, arm, log, live=True):
    (tmp_path / "builds.txt").write_text(
        f"{arm} wall 50.0s head 1.0s tail 2.0s cpu 400s mem 900M giant-peak 8 pool -\n"
    )
    text = ("bga: bst-patch: jobserver live on BuildStream 2.8.2; ...\n" if live else "") + log
    (tmp_path / f"{arm}-1.log").write_text(text)
    (tmp_path / f"{arm}-1.json").write_text(json.dumps({"max_concurrency": 30}))
    return tmp_path


def test_a_patched_arm_without_the_live_line_is_refused(tmp_path):
    log = "\n".join(_job("giant.bst", "10:00:00.000000", "10:00:01.000000", "10:00:09.000000", "10:00:10.000000"))
    reading = p.read(_out(tmp_path, "giant-patched", log, live=False))
    assert any("ran stock bst" in problem for problem in reading["problems"])
    reading = p.read(_out(tmp_path, "giant-patched", log))
    assert reading["problems"] == []
    (row,) = reading["rows"]
    assert (row["example"], row["arm"], row["cores_busy"], row["giant_peak"]) == ("giant", "patched", 8.0, 8)
    assert (row["outside_s"], row["outside_share"]) == (2.0, 0.2)


def test_an_unstamped_log_is_refused(tmp_path):
    reading = p.read(_out(tmp_path, "mixed-off", "[00:00:04][9f01e1a9][   build:a.bst ] SUCCESS Running commands"))
    assert any("wallclock stamp" in problem for problem in reading["problems"])
