"""UX-470: the capability census, checked against itself.

`tools/dev_plane_capability.py` answers "what could a plane record and
does not". Like `UX-466`'s census and `UX-449`'s probe it is an
instrument, so what it needs is clauses that fail when it stops
discriminating rather than clauses that agree with whatever it says.

The four ways it could go quiet, and the clause for each:

- the `rusage` probe stops moving anything, so every unrecorded field
  reads `unmaintained` and the census reports no gap ever;
- the name map drifts from the record's keys, so a field recorded all
  along is reported as a gap - the failure that would have this census
  file a row about `UX-379`'s own work;
- the record-kind scan reads the `OPENS` path arena as record kinds,
  which is what its first run did;
- one of the verdicts becomes unreachable, so the census has only one
  thing it can say.
"""

import pathlib
import shutil
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools import dev_plane_capability as capability

#: Both halves of this census compile a C source and run it, so a
#: machine without a compiler cannot be asked the question at all.
#: Skipped rather than passed vacuously - the same gate every other
#: module that builds the hook uses.
needs_cc = pytest.mark.skipif(
    shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH"
)

pytestmark = needs_cc


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    """One real census: both planes compiled, run and read."""
    return capability.census(str(tmp_path_factory.mktemp("capability")))


class TestTheProbeReallyMovesWhatItClaims:
    """`unmaintained` means "exercised and still zero", so the exercise
    has to be real. A probe that did nothing would report every
    unrecorded field as unmaintained and the census would never find a
    gap - which is the shape of quiet this instrument is most likely to
    fail into."""

    def test_the_probe_moves_the_fields_the_hook_records(self, tmp_path):
        filled = capability.rusage_probe(str(tmp_path))
        moved = {name for name, value in filled.items() if float(value) > 0}
        # Every one of these is a field the hook records, so the census
        # never judges it - which is exactly why they are the honest
        # test of whether the probe does anything at all.
        assert {"ru_utime", "ru_maxrss", "ru_minflt", "ru_oublock", "ru_nvcsw"} <= moved, sorted(moved)

    def test_the_probe_reaches_the_block_layer(self, tmp_path):
        """`ru_inblock` is the one that needs `O_DIRECT`: a read served
        from the page cache is genuinely zero, so a probe that only
        opened and read the file it had just written would leave it at
        zero and prove nothing."""
        filled = capability.rusage_probe(str(tmp_path))
        assert float(filled["ru_inblock"]) > 0, filled["ru_inblock"]


class TestTheNameMapIsHeldToTheRecord:
    def test_a_map_claiming_a_key_no_record_carries_is_refused(self):
        with pytest.raises(SystemExit) as raised:
            capability._check_map("probe", {"ru_utime": "cpu_seconds"}, {"utime", "stime"})
        assert "cpu_seconds" in str(raised.value)

    def test_the_shipped_map_passes_against_a_real_record(self, report):
        carried = set().union(*report["kinds"].values())
        capability._check_map("plane 2", capability.RUSAGE_KEYS, carried)

    def test_no_recorded_field_is_ever_reported_a_gap(self, report):
        recorded = {f for f, key in capability.RUSAGE_KEYS.items() if key is not None}
        reported = {f for f, verdict, _d in report["plane2"] if verdict == "gap"}
        assert not recorded & reported, sorted(recorded & reported)


class TestTheRecordKindsAreKindsAndNotPaths:
    def test_a_path_line_is_not_a_record_kind(self):
        """The `OPENS` record is followed by the paths it recorded, one
        per line. Reading the first token of every line called 35
        `.pyc` files Plane 2 record kinds on this module's first run."""
        kinds = capability._kinds(
            [
                "START pid=1 element=a.bst cmd=/bin/sh",
                "OPENS pid=1 element=a.bst unique=2 dropped=0 part=0",
                "/usr/lib/python3.11/enum.py",
                "/etc/hostname",
            ]
        )
        assert sorted(kinds) == ["OPENS", "START"]

    def test_the_real_run_finds_the_three_the_hook_writes(self, report):
        assert sorted(report["kinds"]) == ["END", "OPENS", "START"]


class TestBothVerdictsAreReachable:
    """A census that can only say one thing says nothing.

    `UX-470` found six gaps and this class asserted one existed.
    `UX-487` closed four of them and declined two, so **the tree has no
    gaps left** - which is the outcome, and which takes the easy
    version of this clause away with it. What replaces it asks the
    harder question: can the census still *produce* a gap? A field
    stripped from the name map, over the same real run, must come back
    reported rather than quietly recorded.
    """

    def test_the_verdicts_the_tree_earns_are_the_ones_it_reports(self, report):
        verdicts = {v for _f, v, _d in report["plane2"]}
        verdicts |= {v for _n, v, _d in (report["plane3"] or [])}
        assert {"recorded", "unmaintained", "declined"} <= verdicts, verdicts
        assert "gap" not in verdicts, (
            f"a gap is reported again. UX-487 closed the four the spine "
            f"could reach and declined `rchar`/`wchar`, so a new one is "
            f"either a field that stopped being recorded or a plane that "
            f"grew a capability: {verdicts}"
        )

    def test_a_field_that_stops_being_recorded_comes_back_as_a_gap(self, tmp_path, monkeypatch):
        """The discriminating half, and the reason the clause above can
        assert *no* gaps without going quiet. `minflt` is recorded, so
        the census says `recorded`; with the map no longer claiming a
        key for it, the same run has to say `gap`."""
        patched = dict(capability.PROC_KEYS)
        patched[("stat", "minflt")] = None
        monkeypatch.setattr(capability, "PROC_KEYS", patched)
        after = capability.census(str(tmp_path))
        gaps = {name for name, verdict, _d in (after["plane3"] or []) if verdict == "gap"}
        assert gaps == {"/proc/<pid>/stat:minflt"}, (
            f"a field the record no longer carries was not reported as a "
            f"gap, so the census cannot find one at all: {gaps}"
        )

    def test_the_hook_interposes_the_open_family_and_nothing_else(self, report):
        """What the hook can see about a process is what it interposes,
        and it is 26 symbols: the open family with, from `UX-3290`, stdio's and
        the fortified opens, from `UX-1550` the
        exec family it writes the opens window before, and from `UX-1788`
        the `_exit` pair and `daemon` it does too, `fork`, which marks
        its child, and from `UX-1860` `pthread_create`, which marks a threaded process.
        Asserted so that a 27th arriving has to come and change this line - the
        capability side of the census is the half no emitted artifact
        states."""
        exec_family = ["execl", "execle", "execlp", "execv", "execve", "execveat", "execvp", "execvpe", "fexecve"]
        leaving = ["_Exit", "_exit", "daemon", "fork", "pthread_create"]
        stdio = ["fopen", "fopen64", "freopen", "freopen64"]
        fortified = ["__open64_2", "__open_2", "__openat64_2", "__openat_2"]
        expected = sorted(["open", "open64", "openat", "openat64", *stdio, *fortified, *exec_family, *leaving])
        assert report["interposed"] == expected, report["interposed"]
