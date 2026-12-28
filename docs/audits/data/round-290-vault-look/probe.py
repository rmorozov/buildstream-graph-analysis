"""How often the vault is empty while the relay's acquire row is refused: `python3 -m pytest -p no:xdist -s THIS`, from the root."""

import fcntl, os, struct, sys, termios, time

sys.path[:0] = [os.getcwd(), os.path.join(os.getcwd(), "tests"), os.path.join(os.getcwd(), "tests/unit")]
from test_a_relay_offers_its_tokens_to_who_waits import busy, helper  # noqa: F401


def test_probe(busy):  # noqa: F811
    make = busy()
    os.write(make.ctl, b"+" * 32)
    make.ledger.rename(make.ledger.with_suffix(".was"))
    os.mkfifo(make.ledger)
    os.write(make.vault, b"+")
    looks = empty = 0
    end = time.monotonic() + 20
    while time.monotonic() < end:
        looks += 1
        empty += not struct.unpack("i", fcntl.ioctl(make.vault, termios.FIONREAD, b"\0" * 4))[0]
    print(f"\n{empty} of {looks} looks found the vault empty")
