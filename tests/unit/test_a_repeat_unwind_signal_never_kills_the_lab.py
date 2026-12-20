"""A lab unwinding on signal n exits 128 + n whatever repeats of n land after its restore or during exit (UX-2336)."""

import signal
import subprocess
import sys

import pytest

from tools.vcpu import lab

REPO = str(__import__("pathlib").Path(__file__).resolve().parents[2])

STAND_IN = r"""
import os, signal, sys, time
sys.path.insert(0, sys.argv[1])
from tools.vcpu import lab
n, where = int(sys.argv[2]), sys.argv[3]
saved = lab.install_handlers()
SENDER = (  # n at the lab until it is a zombie (os.kill succeeds on one) or 3 s pass
    "import os, sys, time\npid, n, end = int(sys.argv[1]), int(sys.argv[2]), time.monotonic() + 3\n"
    "while time.monotonic() < end:\n"
    "    try:\n        if open(f'/proc/{pid}/stat').read().rpartition(')')[2].split()[0] == 'Z': break\n"
    "        os.kill(pid, n)\n    except OSError:\n        break\n"
)
def repeat():
    for _ in range(3):
        os.kill(os.getpid(), n)
        time.sleep(0.001)
try:
    os.kill(os.getpid(), n)
    time.sleep(5)
finally:
    if where == "after_restore":
        lab.restore_handlers(saved)
        repeat()
    else:  # `drive`'s path, no restore: a sender's repeats straddle the exit, which resets Python handlers to SIG_DFL
        import subprocess
        subprocess.Popen([sys.executable, "-S", "-c", SENDER, str(os.getpid()), str(n)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(0.05)
"""

SIGNALS = [signal.SIGTERM, signal.SIGHUP, signal.SIGRTMIN + 28, signal.SIGQUIT]


def run(number, where):
    return subprocess.run(
        [sys.executable, "-c", STAND_IN, REPO, str(int(number)), where], capture_output=True, text=True, timeout=30
    )


@pytest.mark.parametrize("where", ["after_restore", "during_exit"])
@pytest.mark.parametrize("number", SIGNALS, ids=lambda s: str(int(s)))
def test_a_repeat_after_the_restore_still_exits_128_plus_n(number, where):
    codes = {run(number, where).returncode for _ in range(5)}
    assert codes == {128 + number}, (codes, "a negative code is the default action: the repeat killed the lab")


def test_an_in_process_caller_gets_the_defaults_back_and_a_second_lab_installs_again():
    saved = lab.install_handlers()
    try:
        with pytest.raises(SystemExit) as raised:
            signal.raise_signal(signal.SIGUSR2)
        assert raised.value.code == 128 + signal.SIGUSR2
        assert signal.getsignal(signal.SIGUSR2) is signal.SIG_IGN
    finally:
        lab.restore_handlers(saved)
    assert signal.getsignal(signal.SIGUSR2) is signal.SIG_IGN, "restored mid-unwind: a repeat would kill"
    again = lab.install_handlers()
    try:
        assert signal.SIGUSR2 in again and again[signal.SIGUSR2] is signal.SIG_DFL
    finally:
        lab.restore_handlers(again)
    assert signal.getsignal(signal.SIGUSR2) is signal.SIG_DFL
