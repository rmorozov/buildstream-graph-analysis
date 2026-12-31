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


#: `UX-4658`: the lengths a reader can say, in microseconds.
DURATION_STEPS_US = (100_000, 1_000_000, 10_000_000, 60_000_000, 300_000_000, 900_000_000, 3_600_000_000)


def duration_steps(values) -> dict:
    """`{steps, long_tail}`: how many elements took how long, and the share of all their time each step holds.

    `long_tail` is the longest elements that hold at least half of it, cut at a step; absent where no time was recorded.
    """
    took = sorted(int(v) for v in values if v is not None)
    total, longest = sum(took), took[-1] if took else 0
    if not total:
        return {}

    def held(start, end=None):
        some = [us for us in took if us >= start and (end is None or us < end)]
        return {'elements': len(some), 'work_us': sum(some), 'work_share': sum(some) / total}

    # A step under a two-thousandth of the longest is no step here, and an end no element reaches is no step at all.
    edges = [0, *(us for us in DURATION_STEPS_US if longest / 2000 <= us <= longest)]
    steps = [{'from_us': start, 'to_us': end, **held(start, end)} for start, end in zip(edges, [*edges[1:], None])]
    tail = next(
        cut for cut in ({'from_us': start, **held(start)} for start in reversed(edges)) if cut['work_share'] >= 0.5
    )
    return {'steps': steps, 'long_tail': tail}
