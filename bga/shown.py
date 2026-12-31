"""UX-1140: a duration, percent or count as the page prints it.

Mirrors `bga/viewer/format.js` `duration` / `quantity`, so a finding's
title and the pair drawn beside it read one string for one value.
"""

import shlex


def command_line(argv) -> str:
    """UX-3410: `argv` as a POSIX shell reads it back; the `<target>` a reader fills in stays bare."""
    return ' '.join(word if word == '<target>' else shlex.quote(word) for word in argv)


def duration(microseconds) -> str:
    """`471 ms`, `78.3 s`, `1.2 min`, `2 h 17 min` - the viewer's `duration`."""
    if microseconds is None:
        return "none"
    if microseconds < 0:
        return "-" + duration(-microseconds)
    s = microseconds / 1e6
    if s < 1:
        return f"{round(microseconds / 1000):.0f} ms"
    if s < 90:
        return f"{s:.1f} s"
    m = s / 60
    if m < 59.95:
        return f"{m:.1f} min"
    hours, minutes = divmod(int(m + 0.5), 60)
    return f"{hours} h {minutes} min" if minutes else f"{hours} h"


_UNIT_US = {'ms': 1_000, 's': 1_000_000, 'min': 60_000_000, 'h': 3_600_000_000}


def as_us(said: str) -> int:
    """A `duration` string back in microseconds, so printed figures can be added and subtracted."""
    words = said.split()
    return sum(round(float(number) * _UNIT_US[unit]) for number, unit in zip(words[::2], words[1::2]))


def seconds(value) -> str:
    """`duration` of a value held in seconds."""
    return "none" if value is None else duration(value * 1e6)


def share(fraction) -> str:
    """`42.4%` for a 0..1 fraction - the viewer's `share`."""
    return "none" if fraction is None else f"{fraction * 100:.1f}%"


def bytes_(value) -> str:
    """`1.9 GiB` for a byte count - the viewer's `bytes`."""
    if value is None:
        return "none"
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    at = 0
    while value >= 1024 and at < len(units) - 1:
        value, at = value / 1024, at + 1
    return f"{value} B" if at == 0 else f"{value:.1f} {units[at]}"


def command(text, limit: int = 60) -> str:
    """A command's first `limit` characters, cut between words and marked as cut."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    kept = text[: limit + 1].rsplit(" ", 1)[0]
    return (kept if limit // 2 < len(kept) <= limit else text[:limit]).rstrip() + " …"
