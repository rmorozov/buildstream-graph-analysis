"""UX-2710: a capture whose files are named `Makefile`, `null` or `include` exports: the residue scan does not
refuse the words an export writes itself, and still finds a name beside them."""

import gzip
import pathlib

import pytest

from bga import anonymize, bundle
from tests.unit.test_a_jobserver_capture_exports_anonymized import _decoded
from tests.unit.test_an_anonymized_bundle_trips_on_a_leftover_name import _snapshot

KEY = bytes(range(32))
#: The words six real captures and a C build put both in a path and in what the export keeps.
LINES = [
    "cmake -B_builddir -H. -GNinja -DCMAKE_VERBOSE_MAKEFILE=ON -DCMAKE_INSTALL_PREFIX:PATH=/usr /src/Makefile",
    "sh -c echo > /dev/null",
    "cc -shared -include /usr/include/linux/version.h -c /src/shared/static/include/export.c",
    "ld -plugin /usr/lib/gcc/13.3.0/plugin -o /src/output/target/install /src/config/build.o",
    "cmake -DCMAKE_AUTOMOC=ON -DCMAKE_FALCON_DIR=/src/x /src/automoc/falcon",
]


def _export(tmp_path, lines, cpu_model=None):
    def context(document):
        document["host_manifest"]["cpu_model"] = cpu_model or document["host_manifest"]["cpu_model"]

    snapshot = pathlib.Path(_snapshot(tmp_path / "project", "macro_micro", {"run-context.json": context}))
    log = "".join(f"START pid={n} ppid=1 ts=1.0 element=lib-a.bst inv=1 cmd={cmd}\n" for n, cmd in enumerate(lines))
    (snapshot / "plane2.log.gz").write_bytes(gzip.compress(log.encode("utf-8")))
    pmap = anonymize.PseudonymMap(str(tmp_path / "anon" / "map.json"))
    # an identifier in the log joins the dictionary
    paths = [w for cmd in lines for w in cmd.replace("=", " ").split() if w.startswith("/")]
    (snapshot / "build.log").write_text("".join(f"{path}\n" for path in paths), encoding="utf-8")
    path, _ = bundle.export_anonymized(
        str(snapshot), KEY, pmap, str(tmp_path / "out.tar.gz"), approve=lambda screen: True
    )
    return _decoded(path)["capture/plane2.log.gz"]


@pytest.mark.parametrize("line", LINES)
def test_an_ordinary_build_line_exports(line, tmp_path):
    out = _export(tmp_path, [line])
    assert "/src" not in out and "cmd=" in out


def test_the_public_cmake_names_stay_and_a_private_one_does_not(tmp_path):
    out = _export(tmp_path, [LINES[0], LINES[4]])
    assert "-DCMAKE_VERBOSE_MAKEFILE=ON" in out and "-DCMAKE_INSTALL_PREFIX:PATH=" in out
    assert "falcon" not in out.lower() and "-Dm-" in out


@pytest.mark.parametrize("model", ["Xeon falcon edition", "Xeon falcon.internal"])
def test_a_name_beside_a_build_word_still_refuses(model, tmp_path):
    with pytest.raises(bundle.BundleError, match="residue scan"):
        _export(tmp_path, ["cc /src/Makefile/falcon/x.c"], cpu_model=model)


def test_the_unscanned_words_hold_no_name_of_a_fixture():
    words = bundle._unscanned_words()
    assert {"makefile", "null", "include", "linux"} <= words
    assert not {"falcon", "apple", "acme", "lib-a", "engine", "app"} & words


def test_a_version_is_unscanned_only_where_the_export_keeps_it():
    names = {"13.3.0", "10.20.30", "lib-a"}
    assert bundle.residue_dictionary(names, {"13.3.0"}) == {"10.20.30", "lib-a"}
    assert bundle.residue_dictionary(names) == names
