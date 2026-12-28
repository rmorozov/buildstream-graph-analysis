"""UX-2510: a `project.conf` with no `element-path` names its elements from the project's own directory, as BuildStream does."""

import pytest

from bga import blast, public_names
from tools import bga_doctor
from tools import bst_native_build_tracer as tracer


@pytest.fixture
def project(tmp_path):
    (tmp_path / "project.conf").write_text("name: p\n")
    for path in ("top.bst", "elements/x.bst", ".bst/staged.bst", ".git/ref.bst", "sub/elements/y.bst"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("kind: manual\n")
    (tmp_path / "sub" / "project.conf").write_text("name: nested\n")
    return tmp_path


def test_every_reader_names_elements_from_the_root(project):
    assert tracer.discover_element_names(str(project)) == ["elements/x.bst", "top.bst"]
    assert tracer.read_element_kinds(str(project)) == {"elements/x.bst": "manual", "top.bst": "manual"}
    assert bga_doctor.discover_elements(str(project)) == ["top.bst", "elements/x.bst"]


@pytest.mark.parametrize("declared", ["element-path: .", "element-path: ./"])
def test_a_declared_root_reads_as_the_default(project, declared):
    (project / "project.conf").write_text(f"name: p\n{declared}\n")
    assert tracer.discover_element_names(str(project)) == ["elements/x.bst", "top.bst"]


def test_a_declared_directory_is_relative_to_itself(project):
    (project / "project.conf").write_text("name: p\nelement-path: elements/\n")
    assert tracer.discover_element_names(str(project)) == ["x.bst"]
    assert blast._as_element_name("elements/x.bst", str(project), {"x.bst"}) == "x.bst"


def test_a_directory_that_is_no_project_is_not_walked(tmp_path, capsys):
    (tmp_path / "x.bst").write_text("kind: manual\n")
    assert tracer.discover_element_names(str(tmp_path)) == []
    assert tracer.main(["census", str(tmp_path)]) == 1
    assert "no project.conf" in capsys.readouterr().err


def test_blast_finds_the_element_a_file_is(project, monkeypatch):
    known = {"elements/x.bst", "top.bst"}
    for typed in (str(project / "elements/x.bst"), "./elements/x.bst"):
        assert blast._as_element_name(typed, str(project), known) == "elements/x.bst"
    assert blast._as_element_name("../other.bst", str(project), known) == "../other.bst", "no name bst knows"
    monkeypatch.chdir(project / "elements")
    assert blast._as_element_name("./no.bst", str(project), known) == "./no.bst", "an unknown one comes back as typed"
    assert blast._as_element_name("x.bst", str(project), known) == "elements/x.bst", "a file, typed beside it"
    assert blast._element_file("j.bst", "elements/x.bst", str(project), {"j.bst:elements/x.bst"}) == {
        "j.bst:elements/x.bst"
    }


def test_a_public_checkout_reads_the_same_default(monkeypatch):
    answers = {"rev-parse": "", "show": "name: p\n", "ls-tree": "elements/x.bst\nproject.conf\n"}
    monkeypatch.setattr(public_names, "_git", lambda _checkout, args: answers[args[0]])
    assert public_names.names_for("j.bst", {"checkout": ".", "tag": "v1"}) == {"j.bst:elements/x.bst"}
