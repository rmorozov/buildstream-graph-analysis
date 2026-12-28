"""UX-3451: `bga blast --no-cost` with no snapshot and no `bst` answers from the `.bst` files, as an upper bound."""

import json
import os
import subprocess
import sys

import pytest

from bga import blast_files

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FILES = {
    "project.conf": "name: p\nmin-version: 2.0\nelement-path: elements\n",
    "elements/core.bst": "kind: manual\nsources:\n- kind: local\n  path: files/core\n",
    "elements/alias.bst": "kind: link\nconfig:\n  target: core.bst\n",
    "elements/app.bst": "kind: manual\nbuild-depends:\n- alias.bst\n",
    "elements/tool.bst": "kind: manual\n(@): inc/flags.yml\n",
    "elements/sub.bst": "kind: junction\nsources:\n- kind: local\n  path: sub\n",
    "elements/uses.bst": "kind: stack\ndepends:\n- sub.bst:a.bst\n",
    "inc/flags.yml": "variables:\n  x: y\n",
    "files/core/main.c": "",
    "sub/project.conf": "name: s\nmin-version: 2.0\n",
    "sub/a.bst": "kind: stack\ndepends:\n- b.bst\n",
    "sub/b.bst": "kind: stack\n",
}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def _blast(root, *args, fmt="json", code=0):
    env = {**os.environ, "PYTHONPATH": REPO, "PATH": "/nonexistent"}
    argv = [sys.executable, "-m", "bga.cli", "blast", *args, "--no-cost", "--format", fmt]
    done = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True)
    return done if fmt == "text" or done.returncode != code else json.loads(done.stdout)


@pytest.mark.parametrize(
    "target, rebuilt, resolved",
    [
        ("core.bst", ["app.bst", "core.bst"], "element"),  # through a link
        ("alias.bst", ["app.bst"], "element"),
        ("files/core/main.c", ["app.bst", "core.bst"], "path"),
        ("inc/flags.yml", ["tool.bst"], "include"),
        ("tool.bst", ["tool.bst"], "element"),
        ("sub.bst", ["uses.bst"], "junction"),
        ("sub.bst:b.bst", ["uses.bst"], "junction"),  # `uses` names only a.bst, which needs b.bst
        ("sub/b.bst", ["uses.bst"], "path"),
    ],
)
def test_each_shape_of_target_is_answered_from_the_files(project, target, rebuilt, resolved):
    answer = _blast(project, target)
    assert answer["read_from"] == "files" and answer["measured"] is False
    assert (answer["blast_elements"], answer["resolved_as"]) == (rebuilt, resolved), answer
    assert answer["blast_count"] == len(rebuilt) == answer["building_count"] + answer["assembling_count"]
    assert answer["element_count"] == 4, "a junction and a link are never built, so they are not counted"


CORE = ["app.bst", "core.bst"]


@pytest.mark.parametrize(
    "target, rebuilt",
    [
        ("core.bst", CORE),
        ("alias.bst", ["app.bst"]),
        ("sub.bst", ["uses.bst"]),
        ("sub.bst:b.bst", ["uses.bst"]),
        ("sub.bst:gone.bst", ["uses.bst"]),  # behind a junction nothing is read, so nothing is known to be missing
        ("gone.bst", []),
        ("deep/gone.bst", []),
        ("gone.bst:a.bst", []),
        ("/files/core/main.c", CORE),
        ("/files/core", CORE),
        ("/files", CORE),
        ("/files/core/gone.c", CORE),  # deleted: its element rebuilds
        ("/files/gone", []),
        ("/inc/flags.yml", ["tool.bst"]),
        ("/inc/gone.yml", []),
        ("/sub", ["uses.bst"]),
        ("/sub/b.bst", ["uses.bst"]),
        ("/sub/gone.bst", ["uses.bst"]),
        ("/project.conf", []),
    ],
)
def test_every_spelling_of_a_target_is_one_answer(project, monkeypatch, target, rebuilt):
    """By name, from the root, with a dot, absolute, from inside the project and from outside it."""
    path = target[1:] if target.startswith("/") else f"elements/{target}"
    spellings = [(path, "."), (f"./{path}", "."), (str(project / path), "."), (str(project / path), "/")]
    spellings += [(os.path.relpath(path, where), where) for where in ("files", "files/core", "elements", "sub")]
    if not target.startswith("/"):
        spellings.append((target, "."))
    for spelled, where in spellings:
        monkeypatch.chdir(project / where)
        answer = blast_files.blast_from_files(str(project), spelled)
        assert answer["blast_elements"] == rebuilt, (spelled, where)
        assert bool(answer["miss"]) == (not rebuilt), (spelled, where)


def test_the_text_says_what_was_read_and_that_it_is_a_bound(project):
    said = _blast(project, "core.bst", fmt="text").stdout
    assert "Read from the project's .bst files, not a run" in said and "no `bst` on PATH" in said
    assert "An upper bound" in said and "behind a junction is neither read nor counted" in said
    assert "Cost: not measured" in said


def test_a_project_without_a_junction_is_not_told_about_one(project):
    for name in ("elements/sub.bst", "elements/uses.bst"):
        (project / name).unlink()
    assert "junction" not in _blast(project, "core.bst", fmt="text").stdout


def test_what_could_not_be_read_is_named(project):
    (project / "elements" / "app.bst").write_text("kind: manual\nbuild-depends:\n- gone.bst\n")
    assert "gone.bst" in _blast(project, "core.bst")["read_under"]


def test_the_options_it_was_read_under_are_named(project):
    conf = project / "project.conf"
    conf.write_text(conf.read_text() + "options:\n  dbg:\n    type: bool\n    description: d\n    default: False\n")
    (project / "elements" / "tool.bst").write_text("kind: manual\n(?):\n- dbg:\n    depends:\n    - core.bst\n")
    answer = _blast(project, "core.bst")
    assert "dbg=False" in answer["read_under"] and "tool.bst" not in answer["blast_elements"]


def test_a_target_limits_the_graph_and_a_wrong_one_is_refused(project):
    answer = _blast(project, "core.bst", "--target", "app.bst")
    assert answer["project_targets"] == ["app.bst"] and answer["element_count"] == 2
    refused = _blast(project, "core.bst", "--target", "nope.bst")
    assert refused.returncode == 2 and "nope.bst" in refused.stderr and "Traceback" not in refused.stderr


def test_a_name_that_is_nowhere_is_a_miss_not_a_zero(project):
    answer = _blast(project, "nope.bst", code=2)
    assert answer["blast_count"] == 0 and answer["miss"]


def test_a_file_that_is_gone_is_still_what_read_it(project):
    (project / "elements" / "tool.bst").write_text("kind: manual\nsources:\n- kind: local\n  path: files/gone\n")
    (project / "elements" / "app.bst").write_text("kind: manual\n(@): inc/gone.yml\n")
    (project / "inc" / "gone.yml").write_text("sources:\n- kind: local\n  path: files/gone\n")
    assert _blast(project, "files/gone")["blast_elements"] == ["app.bst", "tool.bst"]


@pytest.mark.parametrize("target", ["up:x.tar", "https://example.invalid/x.tar", "example.invalid/x.tar"])
def test_a_url_is_found_by_its_alias_its_url_and_through_an_include(project, target):
    conf = project / "project.conf"
    conf.write_text(conf.read_text() + "aliases:\n  up: https://example.invalid/\n")
    (project / "elements" / "tool.bst").write_text("kind: manual\nsources:\n- kind: tar\n  url: up:x.tar\n")
    (project / "inc" / "src.yml").write_text("sources:\n- kind: tar\n  url: https://example.invalid/x.tar\n")
    (project / "elements" / "app.bst").write_text("kind: manual\n(@): inc/src.yml\n")
    answer = _blast(project, target)
    assert (answer["blast_elements"], answer["resolved_as"]) == (["app.bst", "tool.bst"], "url")
    assert "an element there can use this url too" in answer["read_under"], "sub.bst is not read"


def test_a_url_nothing_here_uses_is_not_called_harmless(project):
    said = _blast(project, "https://example.invalid/y.tar", fmt="text").stdout
    assert "re-keys no element that could be read" in said and "can use this url too" in said
    assert "upper bound" not in said


def test_a_declared_source_kind_is_keyed_as_the_kind_it_names(project):
    conf = project / "project.conf"
    conf.write_text(conf.read_text() + "variables:\n  bga-source-kinds: mirror=git\n")
    (project / "elements" / "tool.bst").write_text("kind: manual\nsources:\n- kind: mirror\n  url: https://h/r.git\n")
    assert _blast(project, "https://h/r.git")["keying"] == "ref"
    conf.write_text(conf.read_text().replace("mirror=git", "mirror=local"))
    (project / "elements" / "tool.bst").write_text("kind: manual\nsources:\n- kind: mirror\n  path: files/own\n")
    (project / "files" / "own").write_text("x")
    answer = _blast(project, "files/own")
    assert (answer["resolved_as"], answer["blast_elements"]) == ("path", ["tool.bst"])


def test_an_element_behind_a_link_to_a_junction_feeds_every_user_of_the_junction(project):
    (project / "elements" / "lnk.bst").write_text("kind: link\nconfig:\n  target: sub.bst\n")
    (project / "elements" / "tool.bst").write_text("kind: manual\ndepends:\n- lnk.bst:a.bst\n")
    assert _blast(project, "lnk.bst:a.bst")["blast_elements"] == ["tool.bst", "uses.bst"]


def test_a_default_target_behind_a_junction_keeps_what_the_junction_needs(project):
    conf = project / "project.conf"
    conf.write_text(conf.read_text() + "defaults:\n  targets:\n  - app.bst\n  - sub.bst:a.bst\n")
    sub = project / "elements" / "sub.bst"
    sub.write_text(sub.read_text() + "config:\n  overrides:\n    b.bst: tool.bst\n")
    answer = _blast(project, "tool.bst")
    assert answer["project_targets"] == ["app.bst", "sub.bst"] and "tool.bst" in answer["blast_elements"]
    outside = _blast(project, "core.bst", "--target", "sub.bst:a.bst", code=2)  # not in the graph of that target
    assert outside["project_targets"] == ["sub.bst"]


@pytest.mark.parametrize(
    "text",
    [b"kind: manual\n# \xff\n", b"kind: manual\ndescription: 2020-13-45\n", b"a: " + b"[" * 200000],
    ids=["not utf-8", "no such date", "deep"],
)
def test_one_bad_file_is_named_not_a_crash(project, text):
    (project / "elements" / "tool.bst").write_bytes(text)
    answer = _blast(project, "core.bst")
    assert answer["blast_elements"] == ["app.bst", "core.bst"] and "tool.bst" in answer["read_under"]


@pytest.mark.parametrize("target", ["project.conf", "project.refs"])
def test_a_file_that_can_rekey_everything_is_not_a_bound_of_zero(project, target):
    (project / "project.refs").write_text("{}\n")
    answer = _blast(project, target)
    assert "can re-key every element" in answer["miss"] and "upper bound" not in answer["read_under"]


GIT = "- kind: git\n  url: https://h/plug.git\n"
PLUGINS = "plugins:\n- origin: junction\n  junction: sub.bst\n  elements:\n  - mine\n"


@pytest.mark.parametrize("target", ["sub.bst", "sub.bst:a.bst", "sub", "https://h/plug.git"])
@pytest.mark.parametrize("conf", [PLUGINS, "(@):\n- sub.bst:inc.yml\n"], ids=["plugins", "include"])
def test_a_junction_that_project_conf_reads_can_rekey_everything(project, conf, target):
    (project / "project.conf").write_text(FILES["project.conf"] + conf)
    (project / "sub" / "inc.yml").write_text("variables: {}\n")
    if "://" in target:
        (project / "elements" / "sub.bst").write_text("kind: junction\nsources:\n" + GIT)
    answer = _blast(project, target)
    assert "can re-key every element" in answer["miss"] and "upper bound" not in answer["read_under"]


@pytest.mark.parametrize(
    "pattern, read",
    [
        ("*.bst", ["alias.bst", "app.bst", "core.bst", "sub.bst", "tool.bst", "uses.bst"]),
        ("**.bst", ["alias.bst", "app.bst", "core.bst", "deep/leaf.bst", "sub.bst", "tool.bst", "uses.bst"]),
        ("deep/*.bst", ["deep/leaf.bst"]),
        ("?ore.bst", ["core.bst"]),
        ("[ct]*.bst", ["core.bst", "tool.bst"]),
    ],
)
def test_a_target_pattern_is_read_as_buildstream_reads_it(project, pattern, read):
    (project / "elements" / "deep").mkdir()
    (project / "elements" / "deep" / "leaf.bst").write_text("kind: stack\n")
    (project / "project.conf").write_text(FILES["project.conf"] + f"defaults:\n  targets:\n  - '{pattern}'\n")
    code = 0 if "core.bst" in read else 2  # UX-2193: not in the graph the pattern reads
    assert _blast(project, "core.bst", code=code)["project_targets"] == read
    assert _blast(project, "core.bst", "--target", pattern, code=code)["project_targets"] == read


def test_a_default_target_through_a_junction_that_stages_this_project_is_the_element(project):
    conf = "junctions:\n  internal:\n  - self.bst\ndefaults:\n  targets:\n  - self.bst:app.bst\n"
    (project / "project.conf").write_text(FILES["project.conf"] + conf)
    (project / "elements" / "self.bst").write_text("kind: junction\nsources:\n- kind: local\n  path: .\n")
    assert _blast(project, "files/core/main.c")["blast_elements"] == ["app.bst", "core.bst"]


@pytest.mark.parametrize(
    "conf",
    ["defaults:\n  targets:\n  - gone.bst\n", "variables:\n  bga-source-kinds: \"mirror:git\"\n"],
    ids=["default target", "source kinds"],
)
def test_a_project_conf_that_cannot_be_followed_is_refused_by_name(project, conf):
    (project / "project.conf").write_text(FILES["project.conf"] + conf)
    done = _blast(project, "core.bst")
    assert done.returncode == 2 and "Traceback" not in done.stderr
    assert "gone.bst" in done.stderr or "mirror:git" in done.stderr


def test_a_dependency_cycle_is_refused(project):
    (project / "elements" / "core.bst").write_text("kind: manual\ndepends:\n- app.bst\n")
    done = _blast(project, "core.bst")
    assert done.returncode == 2 and "cycle" in done.stderr


def test_a_path_that_an_unknown_source_kind_names_too_is_a_path(project):
    (project / "elements" / "tool.bst").write_text("kind: manual\nsources:\n- kind: odd\n  path: files/core\n")
    answer = _blast(project, "files/core")
    assert (answer["resolved_as"], answer["blast_elements"]) == ("path", ["app.bst", "core.bst", "tool.bst"])


def test_a_url_under_any_key_of_a_source_is_found_and_an_unread_source_is_named(project):
    sources = {
        "core": "- kind: git\n  url: https://h/r.git\n",
        "tool": "- kind: odd\n  repository: https://h/r.git\n",
        "app": "- kind: git\n  url: https://h/q.git\n  submodules:\n    s:\n      url: https://h/r.git\n",
    }
    for name, rows in sources.items():
        (project / "elements" / f"{name}.bst").write_text(f"kind: manual\nsources:\n{rows}")
    answer = _blast(project, "https://h/r.git")
    assert answer["blast_elements"] == ["app.bst", "core.bst", "tool.bst"]
    assert "an element can also be missing (source tool.bst: `odd` source has none of" in answer["read_under"]


def test_a_symlink_in_a_source_is_the_sources_own(project):
    (project / "files" / "core" / "out").symlink_to("../../shared/y")  # still in the project, and staged by nothing
    assert _blast(project, "files/core/out")["blast_elements"] == ["app.bst", "core.bst"]


def test_a_git_url_nothing_uses_is_a_url(project):
    assert _blast(project, "git@h:org/r.git")["resolved_as"] == "url"


def test_the_junction_is_an_object_wherever_it_is_the_reading(project):
    answer = _blast(project, "sub.bst")
    assert answer["junction"]["name"] == "sub.bst" and answer["junction"]["checkout"] == "sub"
    said = _blast(project, "sub.bst", fmt="text").stdout
    assert "Behind junction sub.bst, which is not read" in said and "by 1 element: uses.bst" in said


def test_the_options_are_named_once(project):
    conf = project / "project.conf"
    conf.write_text(conf.read_text() + "options:\n  dbg:\n    type: bool\n    description: d\n    default: True\n")
    assert _blast(project, "files/core/main.c", fmt="text").stdout.count("dbg=True") == 1


def test_a_source_named_with_a_variable_is_said(project):
    (project / "elements" / "tool.bst").write_text("kind: manual\nsources:\n- kind: tar\n  url: \"%{base}/x.tar\"\n")
    assert "with a variable" in _blast(project, "core.bst")["read_under"]
