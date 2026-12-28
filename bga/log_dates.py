"""UX-2714: the real date taken out of a raw log's line, in two passes around its tokenizer.

`shifted` moves what the capture's own writers stamp by the wall shift of the export's other members. The tokenizer then
leaves only numbers, public words and pseudonyms, so `undated` fails closed over the numbers: one that can be a date reads
`2000-01-01`. The counters of the capture's own records, a time since boot and a time of day stay.
"""

import datetime
import functools
import re

CANONICAL_S = 946684800  # 2000-01-01T00:00:00Z
CANONICAL_DATE = "2000-01-01"
_EPOCH = datetime.datetime(1970, 1, 1)
_DAY_S = 86400
#: How far from the capture's start a stamp is the capture's own. A public date further off, such as a compiler's
#: release, would give the shift away if it moved like the rest.
WINDOW_DAYS = (-1, 14)
#: The lines the capture's own writers make: the hook's records, and the wrapper's two clock readings.
_RECORD = re.compile(r"(?:START|END|OPENS) pid=\d+ |\[wrapper\]\[[^]]*\] INFO: bga-clocks \S+ wall=")
_STAMP = re.compile(r"^\[wrapper\]\[(20\d\d-\d\d-\d\d \d\d:\d\d:\d\d)(?!\d)")
_CLOCK = re.compile(r"(?<![\w-])(wall|ts)=(\d{10})(?!\d)")
_NAME = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_DAY = r"(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
#: A date spelled with a month's name, whose words the tokenizer would hide but not its day. `5 Dec 22` is `ls -l`'s
#: size before a date, unless what follows is no day.
_WORDED = re.compile(
    rf"(?<![\w/.-])(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+)?"
    rf"(?:{_NAME}\.?\s+{_DAY}|{_DAY}[\s-]{_NAME}(?!\s+\d\d?(?![\d:]))|{_NAME}(?=,?\s+20\d\d)|20\d\d\s+(?:0?[1-9]|1[0-2])\s+{_DAY})(?![\w/])",
    re.IGNORECASE,
)
#: A command line is rebuilt by the grammar, which keeps no date.
_COMMAND = re.compile(r"(?:^|\s)cmd=")
#: A word of a tokenized line that is a number, or several joined.
_NUMBER = re.compile(r"(?:^|(?<=[\s\[\]()<>,;'\"=:]))[\d:.+-]*\d[\d:.+-]*(?=$|[\s\[\]()<>,;'\":])")
_DIGITS = re.compile(r"\d+")
_COMPACT = re.compile(r"20(?!00)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:\d{4}|\d{6})?")
_COMPACT_FORMS = ("%y%m%d", "%d%m%y", "%m%d%y", "%d%m%Y", "%m%d%Y")
_PAIRS = re.compile(r"(?<![\d.-])(\d\d)([.-])(\d\d)\2(\d\d)(?![\d.-])")


def _date_pairs(match) -> bool:
    first, second, third = int(match[1]), int(match[3]), int(match[4])
    return any(1 <= m <= 12 and 1 <= d <= 31 for m, d in ((second, third), (second, first), (first, second)))


class WallShift:
    """Seconds the export takes off the wall clock; unset, no stamp moves and `undated` hides every one."""

    def __init__(self, seconds=None):
        self.seconds = seconds

    def _within(self, seconds: int, first: int, last: int) -> bool:
        """Whether `seconds` is that many days from the capture's start; every instant is, when it is not known."""
        return self.seconds is None or first * _DAY_S <= seconds - self.seconds - CANONICAL_S < last * _DAY_S

    def _moved(self, seconds: int):
        """`seconds` shifted when it is an instant of the capture's own, else None."""
        return None if self.seconds is None or not self._within(seconds, *WINDOW_DAYS) else seconds - self.seconds

    def _stamp(self, match) -> str:
        try:
            seconds = int((datetime.datetime.strptime(match[1], "%Y-%m-%d %H:%M:%S") - _EPOCH).total_seconds())
        except ValueError:
            seconds = 0
        moved = self._moved(seconds)
        hidden = CANONICAL_DATE + match[1][10:]
        return "[wrapper][" + (
            hidden if moved is None else f"{_EPOCH + datetime.timedelta(seconds=moved):%Y-%m-%d %H:%M:%S}"
        )

    def _clock(self, match) -> str:
        moved = self._moved(int(match[2]))
        return f"{match[1]}={CANONICAL_S if moved is None else moved}"

    def shifted(self, line: str) -> str:
        """`line` before its tokenizer: the writers' stamps moved, a worded date replaced."""
        body, command = _split(line)
        body = _STAMP.sub(self._stamp, body)
        if _RECORD.match(body):
            return _CLOCK.sub(self._clock, body) + command
        return _WORDED.sub(CANONICAL_DATE, body) + command

    def _years(self) -> set:
        """The years no number may spell: the capture's and its neighbours, a number like 2048 being a count."""
        if self.seconds is None:
            return set(range(2001, 2100))
        year = (_EPOCH + datetime.timedelta(seconds=self.seconds + CANONICAL_S)).year
        return {year - 1, year, year + 1}

    @functools.cached_property
    def _compact_days(self) -> frozenset:
        """The capture's days as digits alone, in every order, with and without the century."""
        return frozenset(day.strftime(form) for day in self._days() for form in _COMPACT_FORMS)

    def _group(self, match) -> str:
        """One run of digits: an epoch within a year of the capture, one of its days, or its year replaced."""
        text = match[0]
        if len(text) in (10, 13, 16, 19) and self._within(int(text[:10]), -366, 366):
            return f"{CANONICAL_S}{'0' * (len(text) - 10)}"
        if any(text[:size] in self._compact_days for size in (6, 8) if len(text) in (size, size + 4, size + 6)):
            return CANONICAL_DATE
        return "2000" if len(text) == 4 and int(text) in self._years() else text

    def _number(self, match) -> str:
        word = match[0]
        groups = _DIGITS.findall(word)
        joined = len(groups) > 1 and any(len(g) == 4 and "2001" <= g <= "2099" for g in groups)
        pairs = _PAIRS.search(word)
        if joined or any(_COMPACT.fullmatch(g) for g in groups) or (pairs and _date_pairs(pairs)):
            return CANONICAL_DATE
        return _DIGITS.sub(self._group, word)

    def undated(self, line: str) -> str:
        """A tokenized `line` with no number left that can be a date."""
        body, command = _split(line)
        if not _RECORD.match(body):
            body = _NUMBER.sub(self._number, body)
        return body + command

    def _days(self) -> list:
        if self.seconds is None:
            return []
        start = _EPOCH + datetime.timedelta(seconds=self.seconds + CANONICAL_S)
        return [start + datetime.timedelta(days=day) for day in range(*WINDOW_DAYS)]

    def spellings(self) -> set:
        """The capture's days as text, for the residue scan."""
        return {day.strftime(form) for day in self._days() for form in ("%Y-%m-%d", "%d-%m-%Y", "%m-%d-%Y")}


def _split(line: str) -> tuple[str, str]:
    command = _COMMAND.search(line)
    return (line, "") if command is None else (line[: command.start()], line[command.start() :])
