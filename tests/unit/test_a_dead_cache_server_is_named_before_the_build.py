"""UX-3271: a configured cache or farm server that does not answer is named before the build; with none, nothing is asked."""

import contextlib
import os
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tools import bga_doctor, cache_servers

REPO = Path(__file__).resolve().parents[2]
SETTINGS = b"\x00\x00\x00\x04\x00\x00\x00\x00\x00"


@contextlib.contextmanager
def server(says=SETTINGS, wrap=None, pause=0.0):
    """A listener on loopback that sends `says`, a byte each `pause`; `None` accepts and stays silent."""
    sock = socket.create_server(("127.0.0.1", 0))
    kept = []

    def serve():
        while True:
            try:
                conn = sock.accept()[0]
            except OSError:
                return
            with contextlib.suppress(OSError):
                conn = wrap(conn) if wrap else conn
                kept.append(conn)
                for byte in says or b"":
                    conn.sendall(bytes([byte]))
                    time.sleep(pause)

    threading.Thread(target=serve, daemon=True).start()
    try:
        yield f"127.0.0.1:{sock.getsockname()[1]}"
    finally:
        sock.close()
        for conn in kept:
            conn.close()


@pytest.fixture
def refused():
    # Bound and not listening: a connection is refused, and `server()` cannot be given the port.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        yield f"127.0.0.1:{sock.getsockname()[1]}"


@pytest.fixture
def project(tmp_path, monkeypatch):
    for name in ("grpc_proxy", "https_proxy", "http_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "project.conf").write_text("name: mine\nmin-version: 2.0\n")

    def configured(text):
        (tmp_path / "buildstream.conf").write_text(text)
        return str(tmp_path)

    return configured


def test_the_dead_servers_port_goes_to_no_live_one(refused):
    host, port = refused.split(":")
    with pytest.raises(ConnectionRefusedError):
        socket.create_connection((host, int(port)), timeout=5)
    with pytest.raises(OSError, match="in use"):
        socket.create_server((host, int(port)))


def block(storage, cache, indent=""):
    lines = ["remote-execution:", f"  storage-service: {{url: 'http://{storage}'}}"]
    lines.append(f"  action-cache-service: {{url: 'http://{cache}', push: true}}")
    return "".join(f"{indent}{line}\n" for line in lines)


class TestOneMachineWithNoServer:
    """Ruslan's condition: a build on one machine is what it is today."""

    @pytest.mark.parametrize(
        "config",
        [
            None,
            "",
            "[a, b]\n",
            "build: {max-jobs: !!bool 2}\n",
            "{",
            "cache: {quota: 3G}\n",
            "artifacts:\n  servers:\n  - url: http://127.0.0.1:1\n",
            "projects: {mine: {}}\n",
        ],
    )
    def test_nothing_is_asked_and_nothing_is_said(self, project, tmp_path, monkeypatch, config):
        where = project(config) if config is not None else str(tmp_path)
        asked = []
        monkeypatch.setattr(cache_servers, "ask", lambda *a: asked.append(a))
        monkeypatch.setattr(cache_servers.socket, "create_connection", lambda *a: asked.append(a))
        assert cache_servers.look(where) is None
        assert cache_servers.warning(where, ["bst", "build", "a.bst"]) is None
        assert "cache-servers" not in [check["id"] for check in bga_doctor.run_checks()]
        assert asked == []

    def test_a_configuration_that_can_be_read_once_is_left_to_bst(self, project, tmp_path):
        where = project("")
        os.mkfifo(tmp_path / "once")
        code = "import sys; from tools import cache_servers as c; assert c.look(sys.argv[1], ['bst', '-c', 'once']) is None"
        subprocess.run([sys.executable, "-c", code, where], cwd=REPO, timeout=30, check=True)  # opening it would wait

    @pytest.mark.parametrize(
        "config",
        [
            "remote-execution: [storage-service]\n",
            "remote-execution: {storage-service: }\nprojects:\n",
            "remote-execution: {storage-service: {url: 7}}\n",
            "remote-execution: {storage-service: {url: !!bool 2}}\n",
            "remote-execution: {storage-service: {url: 'http://x'}\n",
        ],
    )
    def test_a_block_that_bst_refuses_is_left_to_bst(self, project, config):
        assert cache_servers.look(project(config)) is None


class TestAServerThatIsDown:
    def test_a_refusal_is_named_with_its_block_and_the_way_out(self, project, refused):
        where = project(block(refused, refused))
        said = cache_servers.warning(where, ["bst", "build", "a.bst"])
        assert "remote-execution: storage-service" in said and refused in said
        assert "fails every element" in said
        assert f"block out of {where}/buildstream.conf" in said and "this machine alone" in said
        assert bga_doctor.check_cache_servers(where)["status"] == bga_doctor.FAIL

    def test_only_the_one_that_is_down_is_named(self, project, refused):
        with server() as up:
            where = project(block(up, refused))
            found = cache_servers.look(where)
            assert [name for name, _, _ in found["down"]] == ["remote-execution: action-cache-service"]
            check = bga_doctor.check_cache_servers(where)
        assert check["status"] == bga_doctor.WARN and "fails every element" not in check["summary"]

    def test_a_farm_alone_down_fails_what_runs_a_command(self, project, refused):
        with server() as up:
            text = f"remote-execution:\n  storage-service: {{url: 'http://{up}'}}\n"
            check = bga_doctor.check_cache_servers(
                project(text + f"  execution-service: {{url: 'http://{refused}'}}\n")
            )
        assert check["status"] == bga_doctor.FAIL and "every element that runs a command" in check["summary"]

    @pytest.mark.parametrize("says, pause", [(None, 0), (SETTINGS, 0.5)], ids=["silent", "a byte at a time"])
    def test_one_that_hangs_is_named_inside_the_deadline(self, project, says, pause):
        with server(says, pause=pause) as hung:
            start = time.monotonic()
            found = cache_servers.look(project(block(hung, hung)))
            assert time.monotonic() - start < 3
        assert [why for _, _, why in found["down"]] == ["no answer in 2 s"] * 2

    def test_a_name_lookup_that_hangs_does_not_hold_the_build(self, project, monkeypatch):
        monkeypatch.setattr(cache_servers, "DEADLINE_S", 0.1)
        monkeypatch.setattr(cache_servers, "ask", lambda *a: time.sleep(30))
        start = time.monotonic()
        where = project(block("a:1", "b:1"))
        assert len(cache_servers.look(where)["down"]) == 2
        assert time.monotonic() - start < 5
        code = "import sys, time; from tools import cache_servers as c; c.DEADLINE_S, c.ask = 0.1, lambda u: time.sleep(30)"
        subprocess.run([sys.executable, "-c", f"{code}; c.look(sys.argv[1])", where], cwd=REPO, timeout=15, check=True)

    def test_a_web_server_is_not_a_cache(self, project):
        with server(b"HTTP/1.1 400 Bad Request\r\n") as web:
            assert "not as a gRPC server" in cache_servers.look(project(block(web, web)))["down"][0][2]

    @pytest.mark.parametrize("name", ["mine", '"mine"', "mine  # ours"])
    def test_the_projects_name_is_read_as_yaml(self, project, tmp_path, refused, name):
        with server() as up:
            where = project("projects:\n  mine:\n" + block(up, up, "    ") + block(refused, refused))
            (tmp_path / "project.conf").write_text(f"name: {name}\n")
            assert cache_servers.look(where)["down"] == []

    def test_a_project_found_above_or_not_at_all_keeps_its_servers(self, project, tmp_path, refused):
        where = project("projects:\n  mine:\n" + block(refused, refused, "    "))
        (tmp_path / "elements").mkdir()
        assert cache_servers.warning(where, ["bst", "-C", "elements", "build"])
        where = project("projects: {other: {}}\n" + block(refused, refused))
        (tmp_path / "project.conf").unlink()
        assert cache_servers.warning(where, ["bst", "build"])

    def test_the_global_storage_service_and_a_projects_own_block_are_read(self, project, refused):
        text = f"cache:\n  storage-service: {{url: 'http://{refused}'}}\nprojects:\n  mine:\n" + block(
            refused, refused, "    "
        )
        with server() as up:
            found = cache_servers.look(project(text + block(up, up)))
        assert [name for name, _, _ in found["down"]] == [
            "cache: storage-service",
            "projects: mine: remote-execution: storage-service",
            "projects: mine: remote-execution: action-cache-service",
        ]


class TestAServerThatAnswers:
    def test_it_is_ok_and_a_capture_says_nothing(self, project):
        with server() as up:
            where = project(block(up, up))
            assert bga_doctor.check_cache_servers(where)["status"] == bga_doctor.OK
            assert cache_servers.warning(where, ["bst", "build"]) is None

    def test_the_configuration_bst_was_given_is_the_one_read(self, project, tmp_path, refused):
        where = project("")
        (tmp_path / "other.conf").write_text(block(refused, refused))
        assert cache_servers.warning(where, ["bst", "-c", "other.conf", "build"])
        assert cache_servers.warning(where, ["sh", "-c", "other.conf"]) is None

    @pytest.mark.parametrize("asks_who", [False, True])
    def test_one_behind_tls_is_there_whatever_its_certificate(self, project, tmp_path, asks_who):
        key, cert = str(tmp_path / "key.pem"), str(tmp_path / "cert.pem")
        argv = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=other"]
        subprocess.run([*argv, "-keyout", key, "-out", cert], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        if asks_who:
            context.verify_mode = ssl.CERT_REQUIRED
        with server(wrap=lambda conn: context.wrap_socket(conn, server_side=True)) as up:
            found = cache_servers.look(project(f"remote-execution:\n  storage-service: {{url: 'https://{up}'}}\n"))
        assert found["down"] == [] and len(found["unasked"]) == asks_who

    def test_one_that_resets_after_its_handshake_is_not_called_down(self, project, monkeypatch):
        def reset(*_):
            raise ConnectionResetError(104, "Connection reset by peer")

        monkeypatch.setattr(ssl.SSLContext, "wrap_socket", lambda *a, **k: contextlib.nullcontext())
        monkeypatch.setattr(cache_servers, "_greeting", reset)
        with server() as up:
            found = cache_servers.look(project(f"remote-execution:\n  storage-service: {{url: 'https://{up}'}}\n"))
        assert found["down"] == [] and "does not log in" in found["unasked"][0][2]


class TestAServerThatIsNotAsked:
    def test_one_behind_a_proxy_is_not_called_down(self, project, refused, monkeypatch):
        monkeypatch.setenv("http_proxy", "http://proxy.example:3128")
        monkeypatch.setenv("no_proxy", "other.example")
        where = project(block(refused, refused))
        assert cache_servers.warning(where, ["bst", "build"]) is None
        assert bga_doctor.check_cache_servers(where)["status"] == bga_doctor.SKIP
        monkeypatch.setenv("NO_PROXY", "127.0.0.1")  # gRPC reads neither this nor `*`
        monkeypatch.setenv("no_proxy", "*")
        assert cache_servers.warning(where, ["bst", "build"]) is None
        monkeypatch.setenv("no_proxy", "other.example, 127.0.0.1")
        assert cache_servers.warning(where, ["bst", "build"])

    @pytest.mark.parametrize("secret", ["ci:hunter2", "ci:pa@hunter2", "ci:hun/ter2", "ci:hunter2#x"])
    def test_a_password_in_the_url_is_not_printed(self, project, refused, secret):
        said = str(cache_servers.look(project(block(f"{secret}@{refused}", refused))))
        assert "ter2" not in said

    @pytest.mark.parametrize(
        "url", ["ci:hunter2@h:1", "http:ci:hunter2@h", "http://ci:hun\nter2@h", "http://h?t=hunter2"]
    )
    def test_nor_one_in_an_address_that_is_no_url(self, url):
        assert "ter2" not in cache_servers._shown(url) + cache_servers.ask(url)[1] and "h" in cache_servers._shown(url)


NO_SSL = "import runpy, sys; sys.modules['_ssl'] = None; sys.argv = sys.argv[1:]; runpy.run_module(sys.argv[0], run_name='__main__')"


@pytest.mark.parametrize("how", [["-c", NO_SSL, "tools.bga_doctor"], ["tools/bga_doctor.py"]], ids=["no ssl", "a file"])
def test_the_programs_start_as_they_did(how):
    done = subprocess.run(
        [sys.executable, *how, "--help"], cwd=REPO, env={**os.environ, "PYTHONPATH": str(REPO)}, capture_output=True
    )
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("down", [True, False])
def test_a_capture_warns_and_still_starts_the_build(project, refused, tmp_path, down):
    where = project(block(refused, refused) if down else "")
    argv = [sys.executable, "-m", "tools.bst_native_build_tracer", "run", where, str(tmp_path / "out.json")]
    argv += ["--", "sh", "-c", f"touch {tmp_path}/ran"]
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    said = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, text=True, timeout=120).stderr
    assert (tmp_path / "ran").exists(), said
    assert ("a configured server does not answer" in said) == down, said
