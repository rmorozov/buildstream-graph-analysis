"""UX-914: the examples' sysroot says what it is, on both axes.

Two halves, for the same reason `test_the_staged_make_is_the_pinned_one`
has two. The declaration half runs in a clone: every path
`stage_cpp_toolchain.sh` stages is claimed by exactly one declared
package, on exactly one axis, and the pinned rows are read out of
`nix_store_fetch.PINS` rather than typed twice. The staged half runs
the sysroot's own copies and compares what they report against what
this repository declares - so a staging host whose gcc, glibc,
binutils, cmake or coreutils differ cannot change what the examples
measure without reddening here, which is what `make` alone had
(UX-915) and the other five did not.

The script's two axis arrays are parsed out of it rather than copied,
so widening what the examples stage reddens this by itself.
"""

import os
import pathlib
import re

import pytest

from tools import nix_store_fetch, nix_toolchain, sysroot_manifest

REPO = pathlib.Path(__file__).resolve().parents[2]
STAGER = REPO / "examples/stage_cpp_toolchain.sh"
SYSROOT = REPO / "examples/05-cmake-cpp-toolchain/files/toolchain"


def _axis_block(name):
    block = re.search(rf"^{name}=\((.*?)^\)", STAGER.read_text(), re.DOTALL | re.MULTILINE)
    assert block, f"stage_cpp_toolchain.sh no longer declares {name}=(...)"
    return block.group(1)


def _axis_array(name):
    """The absolute paths one `<AXIS>_BINARIES=(...)` array declares."""
    return {word for word in _axis_block(name).split() if word.startswith("/")}


def _axis_helpers(name):
    """The gcc-internal helpers the same array stages as
    `$(gcc -print-prog-name=X)`. These are staged binaries whose path is
    only known on the staging host, so the earlier revision of this file
    dropped them for not starting with `/` - and three staged binaries
    then had no owner while the class below said every one had
    (`rmorozov` on #257). The *name* is literal in the source, so it is
    what the declaration is checked against."""
    return set(re.findall(r"-print-prog-name=([A-Za-z0-9_+.-]+)\)", _axis_block(name)))


class TestTheDeclarationCoversWhatIsStaged:
    def test_every_staged_helper_is_claimed_too(self):
        """The binaries gcc execs rather than resolves through PATH.
        `UX-914` staged them as `$(gcc -print-prog-name=...)` off the
        staging host; `UX-925` gets them inside the pin's own closure,
        so the declaration is the pin's and the stager names none. A
        helper either table adds without a declaration reddens here,
        and one declared but reachable from neither reddens too."""
        staged = _axis_helpers("RUNTIME_BINARIES") | _axis_helpers("TOOLCHAIN_BINARIES")
        pinned = {name for row in nix_toolchain.pins().values() for name in row.get("helpers", ())}
        declared = {name for row in sysroot_manifest.components() for name in row.get("helpers", ())}

        assert pinned, "the pin declares no gcc-internal helper any more"
        assert staged | pinned == declared

    @pytest.mark.bst_job
    def test_a_pinned_helper_is_really_in_the_closure(self):
        """The declaration's other end. A helper named but absent is
        `not staged, or staged more than once` in every version probe,
        which reads as a pin that did not take rather than as a stale
        row."""
        if not os.path.isdir(os.path.join(SYSROOT, "nix", "store")):
            pytest.skip("the toolchain closure isn't staged")
        for name in {one for row in nix_toolchain.pins().values() for one in row.get("helpers", ())}:
            assert sysroot_manifest.helper_path(str(SYSROOT), name), name

    def test_each_helper_names_its_own_flag_and_stream(self):
        """`collect2 --version` prints its own version to stderr and
        then execs `ld --version`, so its *stdout* is binutils' 2.42.
        Reading a helper off whichever stream happened to be non-empty
        would report the linker's version as gcc's."""
        for row in sysroot_manifest.components():
            for name, spec in row.get("helpers", {}).items():
                flag, stream = spec

                assert flag.startswith("-"), (row["name"], name)
                assert stream in ("stdout", "stderr"), (row["name"], name)

    def test_every_staged_path_is_claimed_by_exactly_one_package(self):
        """Both directions. A staged path nobody claims is a component
        this repository does not say the version of; a claimed path
        nothing stages is a stale row, and only the pinned names are
        allowed to be absent from the arrays (the script pins those)."""
        staged = _axis_array("RUNTIME_BINARIES") | _axis_array("TOOLCHAIN_BINARIES")
        claimed = [path for row in sysroot_manifest.components() for path in row["binaries"]]
        pinned = {
            path for row in sysroot_manifest.components() if row["origin"] == "pinned" for path in row["binaries"]
        }

        assert sorted(set(claimed)) == sorted(claimed), "a path is claimed twice"
        assert staged - set(claimed) == set(), "staged but undeclared"
        assert set(claimed) - staged == pinned, "declared but not staged"

    def test_each_scripts_axis_agrees_with_the_axis_declared_for_it(self):
        for array, axis in (("RUNTIME_BINARIES", "runtime"), ("TOOLCHAIN_BINARIES", "toolchain")):
            declared = {
                path for row in sysroot_manifest.components() if row["axis"] == axis for path in row["binaries"]
            }

            assert _axis_array(array) <= declared, array

    def test_both_axes_are_named_and_neither_is_empty(self):
        rows = sysroot_manifest.components()
        axes = {axis: [row["name"] for row in rows if row["axis"] == axis] for axis in sysroot_manifest.AXES}

        assert {row["axis"] for row in rows} == set(sysroot_manifest.AXES)
        assert all(axes.values()), axes

    def test_a_binary_with_no_readable_version_says_why(self):
        """The one honest gap - a binary whose version the sysroot
        cannot state - is recorded rather than left looking checked."""
        for row in sysroot_manifest.components():
            if row.get("unreadable"):
                assert row.get("why"), row["name"]
                assert set(row["unreadable"]) <= set(row["binaries"]), row["name"]
            else:
                assert row["version"], row["name"]

    def test_the_pinned_rows_carry_the_pin_tables_own_versions(self):
        """Two pin tables now, one per axis, and neither is restated
        here: `nix_store_fetch.PINS` carries the runtime's `make`
        (UX-915) and `nix_toolchain.TOOLCHAIN_PINS` the compiler,
        linker and cmake (UX-925). `glibc-pinned` is the closure's own
        glibc, which no table names as a root - it arrives through
        gcc's `References`."""
        pinned = {row["name"]: row for row in sysroot_manifest.components() if row["origin"] == "pinned"}
        paths = nix_store_fetch.host_arch()["paths"]
        toolchain = nix_toolchain.pins()

        assert set(pinned) == set(paths) | set(toolchain) | {"glibc-pinned"}
        for name, pin in paths.items():
            assert pinned[name]["version"] == pin["version"].rsplit(" ", 1)[-1]
            assert pinned[name]["axis"] == "runtime", name
        for name, pin in toolchain.items():
            assert pinned[name]["version"] == pin["version"], name
            assert pinned[name]["axis"] == "toolchain", name
            assert pin["store_path"].startswith("/nix/store/"), name

    def test_no_toolchain_row_is_the_staging_hosts_any_more(self):
        """`UX-925`'s own claim, in one line. A toolchain package
        reappearing as `host` is a staging host deciding what the
        examples compile with, which is what the row closed."""
        origins = {row["name"]: row["origin"] for row in sysroot_manifest.components() if row["axis"] == "toolchain"}

        assert origins, "the toolchain axis has no rows at all"
        assert set(origins.values()) == {"pinned"}, origins

    def test_the_default_make_belongs_to_the_44_pin(self):
        """`/usr/bin/make` is in neither axis array (the script pins it),
        so nothing else would notice it losing an owner."""
        owners = [row["name"] for row in sysroot_manifest.components() if "/usr/bin/make" in row["binaries"]]

        assert owners == ["make-4.4"], owners

    def test_every_staged_binary_is_probed_rather_than_a_sibling(self):
        """Read off `probes` itself, not restated from the table. No
        binary rides on a sibling's version: `env` answering for `cat`
        is a proxy, and one name of a package can be the host's while
        the rest are not - the host `make` over the 4.4 pin is exactly
        that shape, and a one-probe-per-package manifest read 4.4.1 for
        it while `/usr/bin/make` was 4.3."""
        probed = {}
        for row, label in sysroot_manifest.probe_labels():
            probed.setdefault(row["name"], set()).add(label)

        for row in sysroot_manifest.components():
            want = set(row["binaries"]) - set(row.get("unreadable", ()))
            want |= set(row.get("helpers", ()))
            if row.get("lib_probe"):
                want.add(row["lib_probe"])

            assert probed.get(row["name"], set()) == want, row["name"]

    def test_the_version_token_rule_reads_all_six_formats(self):
        lines = {
            "gcc (GCC) 14.3.0": "14.3.0",
            "GNU ld (GNU Binutils) 2.44": "2.44",
            "cmake version 4.1.2": "4.1.2",
            "ld.so (GNU libc) stable release version 2.40.": "2.40",
            "gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0": "13.3.0",
            "cmake version 3.28.3": "3.28.3",
            "GNU ld (GNU Binutils for Ubuntu) 2.42": "2.42",
            "env (GNU coreutils) 9.4": "9.4",
            "GNU C Library (Ubuntu GLIBC 2.39-0ubuntu8.7) stable release version 2.39.": "2.39",
            "GNU Make 4.4.1": "4.4.1",
            "env (uutils coreutils) 0.10.0": "0.10.0",
            "GNU C Library (Ubuntu GLIBC 2.43-2ubuntu2.7) stable release version 2.43.": "2.43",
        }

        read = {line: sysroot_manifest.declared_version_token(line) for line in lines}

        assert read == lines

    def test_the_host_glibc_is_probed_where_it_is_staged_not_beside_the_loader(self, tmp_path):
        """UX-1386: 26.04 stages the loader under `lib/` and `libc.so.6`
        under `usr/lib/`; the probe asked beside the loader and read
        `did not run` on a working sysroot."""
        for path in ("lib/x86_64-linux-gnu/ld-linux-x86-64.so.2", "usr/lib/x86_64-linux-gnu/libc.so.6"):
            (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / path).touch()

        argv = {label: argv for row, label, argv in sysroot_manifest.probes(str(tmp_path)) if row["name"] == "glibc"}

        assert argv == {"libc.so.6": [str(tmp_path / "usr/lib/x86_64-linux-gnu/libc.so.6"), "--version"]}

    @pytest.mark.parametrize(
        ("text", "release"),
        [
            ('ID=ubuntu\nVERSION_ID="24.04"\n', "24.04"),
            ('ID=ubuntu\nVERSION_ID="26.04"\n', "26.04"),
            ('ID=ubuntu\nVERSION_ID="22.04"\n', None),
            ('ID=debian\nVERSION_ID="24.04"\n', None),
        ],
    )
    def test_the_host_rows_follow_the_staging_hosts_release(self, tmp_path, text, release):
        """UX-1386: 24.04 and 26.04 are both declared; anything else is undeclared and warns."""
        (tmp_path / "os-release").write_text(text, encoding="utf-8")

        assert sysroot_manifest.host_release(str(tmp_path / "os-release")) == release


#: A `skipif`, not a `pytest.skip` in a helper, for the reason
#: `test_the_staged_make_is_the_pinned_one.py` states: the sysroot is
#: gitignored and `test_a_guard_reads_only_what_a_clone_has` reads the
#: mark to know this clause does not run in a clone.
@pytest.mark.skipif(
    not os.path.isdir(os.path.join(SYSROOT, "usr", "bin")),
    reason="examples/05-cmake-cpp-toolchain's toolchain isn't staged - run stage_cpp_toolchain.sh first",
)
class TestTheStagedSysrootMatchesItsDeclaration:
    def test_no_component_disagrees_with_what_is_declared_for_it(self):
        assert sysroot_manifest.divergences(str(SYSROOT)) == []

    def test_a_relative_dest_reads_the_same_as_an_absolute_one(self):
        """Every probe runs in a scratch directory, because `cc1
        -version` writes `<stdin>.s` into the cwd. A relative `dest`
        then makes a relative argv that resolves against that scratch
        directory, and all nineteen rows read `did not run`."""
        here = os.path.relpath(SYSROOT, os.getcwd())

        assert sysroot_manifest.measure(here) == sysroot_manifest.measure(str(SYSROOT))

    def test_every_probeable_row_really_ran(self):
        """A probe that cannot exec records its own error string, which
        equals no declared version - so this would fail through the
        clause above too. Named separately because the two failures need
        different fixes."""
        measured = sysroot_manifest.measure(str(SYSROOT))

        assert not [
            name for name, version in measured.items() if "did not run" in version or version.startswith("exit ")
        ], measured
