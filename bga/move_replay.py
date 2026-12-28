"""`UX-1815`: the window replayed over a graph with some moves made, for `bga moves`.

One state holds every move made so far, so two that overlap are priced together and never added up. A move is a
rewrite: an edge half gone, a file one element stops reading, an element whose output does not move when only its
dependencies did, an interface beside its element, or a share of an element's build time gone.
"""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from .coupling import _owned_paths
from .graph.edg import _popcount


@dataclass(frozen=True)
class State:
    """The moves made: `(dependency, element)` pairs per half cut, `(path, element)` reads cut, and the rest by element."""

    build_cut: frozenset = frozenset()
    runtime_cut: frozenset = frozenset()
    reads_cut: frozenset = frozenset()
    stable: frozenset = frozenset()
    splits: Mapping = field(default_factory=dict)  # element -> the consumers that move to its interface
    lighter: Mapping = field(default_factory=dict)  # element -> the share of its build time that goes

    def but(self, **more) -> "State":
        return replace(self, **more)


class Reading(NamedTuple):
    """What the window's changes rebuild, and one full build's critical path; time is of measured elements only."""

    builds: float
    build_us: float
    critical_path_us: int


class Replayer:
    def __init__(self, replay, judged: list, build_us: dict, interface_us: int, interface_rate: float):
        self.names = list(replay.closure.topological())
        self.index = {name: at for at, name in enumerate(self.names)}
        self.counted = replay.mask
        self.owners = replay.project.owners
        self.build_us = [build_us.get(name, 0) if replay.mask >> at & 1 else 0 for at, name in enumerate(self.names)]
        self.interface_us, self.rate = interface_us, interface_rate
        halves: dict[tuple, list] = defaultdict(lambda: [False, False])  # (dependency, element) -> build, run time
        for dependency, element, how in replay.project.edges:
            halves[dependency, element][how == "runtime"] = True
        for pair in replay.project.runtime:
            if pair in halves:
                halves[pair][1] = True
        self.halves = {pair: tuple(both) for pair, both in halves.items()}
        self.after = defaultdict(list)
        self.before = defaultdict(list)
        for (dependency, element), (built, ran) in sorted(self.halves.items()):
            at, to = self.index[dependency], self.index[element]
            self.after[at].append((to, (dependency, element), built, ran))
            self.before[to].append((at, (dependency, element), built, ran))
        self.commits: Counter = Counter()  # by what each touched
        self.example: dict[frozenset, str] = {}  # its newest commit
        for commit, files in judged:
            touched = frozenset(_owned_paths(replay.project, files))
            self.commits[touched] += 1
            self.example.setdefault(touched, commit)
        self._tables: dict[tuple, list] = {}

    # What one changed output rebuilds -------------------------------------------------------------------------

    def _reached(self, state: State) -> tuple[list, dict]:
        """Per element, what is rebuilt when its output moves; and the same of each split's interface."""
        reached = [0] * len(self.names)
        passed = [0] * len(self.names)  # nothing for a stable element that only a dependency rebuilt
        stable = {self.index[name] for name in state.stable}
        for at in range(len(self.names) - 1, -1, -1):  # what depends on an element comes later
            mask = 0
            for to, pair, built, ran in self.after.get(at, ()):
                if built and pair not in state.build_cut and pair[1] not in state.splits.get(pair[0], ()):
                    mask |= 1 << to | passed[to]
                if ran and pair not in state.runtime_cut:  # staged wherever the element that needs it is
                    mask |= reached[to]
            reached[at] = mask
            passed[at] = 0 if at in stable else mask
        interfaces = {}
        for element, consumers in state.splits.items():
            mask = 0
            for consumer in consumers:
                if (element, consumer) not in state.build_cut:
                    to = self.index[consumer]
                    mask |= 1 << to | passed[to]
            interfaces[element] = mask
        return reached, interfaces

    def _hit(self, touched: frozenset, cut: Mapping) -> set:
        hit: set = set()
        for path in touched:
            hit |= self.owners[path] - cut.get(path, frozenset())
        return hit

    def _landed(self, state: State):
        """Per distinct change: `(touched, times, rebuilt, rebuilt when the interface moved too, interfaces built)`."""
        reached, interfaces = self._reached(state)
        cut = defaultdict(set)
        for path, name in state.reads_cut:
            cut[path].add(name)
        for touched, times in self.commits.items():
            mask, hit = 0, self._hit(touched, cut)
            for name in hit:
                at = self.index[name]
                mask |= 1 << at | reached[at]
            whole, moved = mask, 0
            if interfaces:
                for name in hit & interfaces.keys():
                    whole |= interfaces[name]
                    moved += 1
            yield touched, times, mask & self.counted, whole & self.counted, moved

    # Prices ---------------------------------------------------------------------------------------------------

    def _weights(self, state: State) -> list:
        return [w - round(w * state.lighter.get(name, 0)) for name, w in zip(self.names, self.build_us)]

    def _table(self, state: State) -> list:
        """Per byte of a mask, the time of each of its values."""
        key = tuple(sorted(state.lighter.items()))
        if key not in self._tables:
            weights = self._weights(state)
            weights += [0] * (-len(weights) % 8)
            tables = []
            for base in range(0, len(weights), 8):
                table = [0] * 256
                for value in range(1, 256):
                    low = (value & -value).bit_length() - 1
                    table[value] = table[value & (value - 1)] + weights[base + low]
                tables.append(table)
            self._tables[key] = tables
        return self._tables[key]

    @staticmethod
    def _time(mask: int, tables: list) -> int:
        data = mask.to_bytes((mask.bit_length() + 7) // 8, "little")
        return sum(tables[at][value] for at, value in enumerate(data) if value)

    def _expected(self, spared: int, touched: int) -> float:
        return spared + self.rate * (touched - spared) if touched != spared else spared

    def read(self, state: State) -> Reading:
        sets: Counter = Counter()  # each distinct set priced once
        wholes: Counter = Counter()
        interfaces = 0
        for _, times, mask, whole, moved in self._landed(state):
            sets[mask] += times
            wholes[whole] += times
            interfaces += times * moved
        tables = self._table(state)

        def total(counted: Counter) -> tuple[int, int]:
            return (
                sum(times * _popcount(mask) for mask, times in counted.items()),
                sum(times * self._time(mask, tables) for mask, times in counted.items()),
            )

        builds, time_us = total(sets)
        more, more_us = total(wholes) if wholes != sets else (builds, time_us)
        return Reading(
            self._expected(builds, more + interfaces),
            self._expected(time_us, more_us + interfaces * self.interface_us),
            self.critical_path(state),
        )

    def saved(self, now: Reading, state: State) -> dict:
        """What `state` costs less than the reading `now`."""
        then = self.read(state)
        return {name: getattr(now, name) - getattr(then, name) for name in Reading._fields}

    def critical_path(self, state: State) -> int:
        """The longest chain of measured build times: an element waits for its build dependencies and all they need."""
        staged = [0] * len(self.names)  # when an element and its run-time closure are all there
        longest, weights = 0, self._weights(state)
        interfaces = defaultdict(int)
        for element, consumers in state.splits.items():
            for consumer in consumers:
                if (element, consumer) not in state.build_cut:
                    interfaces[consumer] = self.interface_us
        for at, name in enumerate(self.names):
            start, there = interfaces.get(name, 0), 0
            for of, pair, built, ran in self.before.get(at, ()):
                if built and pair not in state.build_cut and name not in state.splits.get(pair[0], ()):
                    start = max(start, staged[of])
                if ran and pair not in state.runtime_cut:
                    there = max(there, staged[of])
            finish = start + weights[at]
            staged[at] = max(finish, there)
            longest = max(longest, finish)
        return longest

    def rebuilds(self, state: State) -> list:
        """How many times the window rebuilds each element, expected."""
        spared, touched = [0] * len(self.names), [0] * len(self.names)
        for counts, column in ((spared, 2), (touched, 3)):
            sets: Counter = Counter()
            for row in self._landed(state):
                sets[row[column]] += row[1]
            for mask, times in sets.items():
                while mask:
                    low = mask & -mask
                    counts[low.bit_length() - 1] += times
                    mask ^= low
        return [self._expected(few, more) for few, more in zip(spared, touched)]

    def most_spared(self, before: State, after: State, by_time: bool) -> str:
        """The newest commit of the change one move shortens most: the one to rebuild on both sides of it."""
        was, now = self._table(before), self._table(after)
        best, found = 0, ""
        for old, new in zip(self._landed(before), self._landed(after)):
            if by_time:
                spared = self._time(old[2], was) - self._time(new[2], now)
            else:
                spared = _popcount(old[2]) - _popcount(new[2])
            if spared > best:
                best, found = spared, self.example[old[0]]
        return found
