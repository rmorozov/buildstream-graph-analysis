"""UX-3271: does each cache or farm server this build is configured to use answer?

With a `storage-service` down BuildStream fails every element it builds, one that runs no command too; with an
`execution-service` down, those that run one; with the action cache alone down, compiles wait and miss. `warning` names
such a server before the build; nothing here changes a configuration, refuses or logs in.
With neither block, the ordinary case on one machine, no socket is opened and nothing is said. `artifacts` and `source-caches`
are not asked: BuildStream itself goes on without them. A server answers when it opens HTTP/2 within `DEADLINE_S`: a stopped
process still accepts a connection, in its kernel.
"""

import os
import re
import socket
import sys
import threading
import time
import urllib.parse
from typing import Optional

from bga.plural import plural

from .bst_run_wrapped import is_bst_command
from .bst_show_beside import _config_path, _option_values, _yaml_file
from .process_tree import quiet_start

DEADLINE_S = 2.0
SERVICES = ("execution-service", "storage-service", "action-cache-service")
_PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n" + b"\x00\x00\x00\x04\x00\x00\x00\x00\x00"  # and an empty SETTINGS frame
_SETTINGS = 4
_PORTS = {"http": 80, "https": 443}


def _mapping(node, key) -> dict:
    found = node.get(key) if isinstance(node, dict) else None
    return found if isinstance(found, dict) else {}


def servers(config: dict, project_name: Optional[str] = None) -> list[tuple[str, dict]]:
    """`(block, node)` for each server in use; a project's own block replaces the global one (_context.py 611)."""
    found = [("cache: storage-service", _mapping(_mapping(config, "cache"), "storage-service"))]
    block, own = "remote-execution", _mapping(_mapping(_mapping(config, "projects"), project_name), "remote-execution")
    if own:
        block = f"projects: {project_name}: remote-execution"
    services = own or _mapping(config, "remote-execution")
    found += [(f"{block}: {name}", _mapping(services, name)) for name in SERVICES]
    return [(name, node) for name, node in found if isinstance(node.get("url"), str)]


def _shown(url: str) -> str:
    """The URL without a password: all before its last `@`, and any query."""
    return re.sub(r"(?s)[?#].*$", "", re.sub(r"(?s)^(\w+://)?.*@", r"\1", url))


def _proxied(host: str) -> bool:
    """A proxy the environment names is gRPC's way out too, and gRPC reads the lower-case names alone."""
    if not any(os.environ.get(name) for name in ("grpc_proxy", "https_proxy", "http_proxy")):
        return False
    direct = next(filter(None, (os.environ.get(name) for name in ("no_grpc_proxy", "no_proxy"))), "")
    return not any(host.endswith(name.strip()) for name in direct.split(",") if name.strip())


def _greeting(conn) -> bytes:
    got = b""
    conn.sendall(_PREFACE)
    while len(got) < 9 and (more := conn.recv(9 - len(got))):
        got += more
    return got


def _tls_greeting(raw, host: str) -> bytes:
    """Empty where the server is there and the greeting is not: one that asks for a client's certificate ends it."""
    try:
        import ssl  # a Python may be built without it, and one machine needs none

        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # whether it is there, not who it is
        context.minimum_version = ssl.TLSVersion.TLSv1_2  # gRPC speaks nothing older
        context.set_alpn_protocols(["h2"])
        with context.wrap_socket(raw, server_hostname=host) as conn:
            return _greeting(conn)
    except TimeoutError:
        raise
    except (OSError, ImportError):
        return b""


def _ask(url: str) -> tuple[Optional[bool], str]:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in _PORTS or not parts.hostname:
        return None, "it is no http or https address"
    if _proxied(parts.hostname):
        return None, "it is behind the proxy the environment names"
    with socket.create_connection((parts.hostname, parts.port or _PORTS[parts.scheme]), DEADLINE_S) as raw:
        if parts.scheme == "https":
            got = _tls_greeting(raw, parts.hostname)
            if len(got) < 9:
                return None, "it answers, and this check does not log in"
        else:
            got = _greeting(raw)
    if len(got) < 9:
        return False, "it closed the connection"
    return (True, "") if got[3] == _SETTINGS else (False, "it answers, but not as a gRPC server")


def ask(url: str) -> tuple[Optional[bool], str]:
    """`(True, "")`, `(False, why)`, or `(None, why it cannot be told)`. Never raises."""
    try:
        return _ask(url)
    except TimeoutError:
        return False, f"no answer in {DEADLINE_S:g} s"
    except OSError as error:
        return False, error.strerror or type(error).__name__
    except Exception:  # an address no URL parser takes; its text may hold a password
        return None, "its address cannot be read"


def _project_name(project_dir: str, cmd: list) -> Optional[str]:
    """The name in the nearest `project.conf`, this directory's or a parent's, as bst finds it; else `None`."""
    here = os.path.abspath(os.path.join(project_dir, (_option_values(cmd, "-C", "--directory") or ["."])[-1]))
    while not os.path.isfile(os.path.join(here, "project.conf")):
        if here == os.path.dirname(here):
            return None
        here = os.path.dirname(here)
    try:
        conf = _yaml_file(os.path.join(here, "project.conf"))
    except Exception:  # the global block still counts
        return None
    name = conf.get("name") if isinstance(conf, dict) else None
    return name if isinstance(name, str) else None


def _configured(project_dir: str, cmd: list, environ=None) -> tuple[str, list]:
    """The configuration bst reads and the servers in it. Never raises, and never reads one that can be read only once."""
    config = _config_path(project_dir, cmd, environ)
    try:
        if config is None or not os.path.isfile(config):
            return "", []
        with open(config, "rb") as handle:
            if b"-service" not in handle.read():
                return "", []  # one machine: nothing to parse
        read = _yaml_file(config)
        return config, servers(read, _project_name(project_dir, cmd) if _mapping(read, "projects") else None)
    except Exception:  # bst is the one to name a configuration it cannot read
        return "", []


def no_farm(project_dir: str, cmd: list) -> Optional[str]:
    """UX-3182: the line saying why `--jobserver-farm` does nothing: bst's configuration has no farm recc can use."""
    config, found = _configured(project_dir, cmd)
    named = {block.rsplit(": ", 1)[1] for block, _ in found if "remote-execution" in block}
    lacks = [name for name in ("execution-service", "action-cache-service") if name not in named]
    if not lacks:
        return None
    where = config or "BuildStream's configuration"
    return f"bga: --jobserver-farm does nothing: {where} has no {' and no '.join(lacks)} under remote-execution"


def look(project_dir: str = ".", cmd: Optional[list] = None, environ=None) -> Optional[dict]:
    """`None` with no such server configured; else how many, and `(block, url, why)` for those `down` and `unasked`."""
    cmd = cmd if cmd and is_bst_command(cmd) else ["bst"]  # a wrapper's own `-c` is not bst's
    config, found = _configured(project_dir, cmd, environ)
    if not found:
        return None
    answers: dict = {}

    def one(url):
        answers[url] = ask(url)

    urls = {node["url"] for _, node in found}
    threads = [threading.Thread(target=one, args=(url,), daemon=True) for url in urls]
    for thread in threads:
        quiet_start(thread)
    end = time.monotonic() + DEADLINE_S + 0.5  # a name lookup and a slow writer have none of their own
    for thread in threads:
        thread.join(max(end - time.monotonic(), 0))
    late = (False, f"no answer in {DEADLINE_S:g} s")
    judged = [(block, _shown(node["url"]), *answers.get(node["url"], late)) for block, node in found]
    return {
        "config": config,
        "servers": len(urls),
        "down": [(block, url, why) for block, url, up, why in judged if up is False],
        "unasked": [(block, url, why) for block, url, up, why in judged if up is None],
    }


def remedy(config: str) -> str:
    return (
        f"start the server, or take every `remote-execution` and `storage-service` block out of {config}: "
        "the build then runs on this machine alone, with this machine's own cache"
    )


def effect(down: list) -> str:
    """What BuildStream does while these are down."""
    services = {block.rsplit(" ", 1)[1] for block, _, _ in down}
    if "storage-service" in services:
        return "BuildStream fails every element it builds"
    if "execution-service" in services:
        return "BuildStream fails every element that runs a command"
    return "no compile comes from the shared cache, and each waits for it"


def warning(project_dir: str, cmd: list) -> Optional[str]:
    """What a capture prints before a build whose server is down. The build still starts: a server can come back."""
    found = look(project_dir, cmd)
    if not found or not found["down"]:
        return None
    lines = [f"  {block} ({url}): {why}" for block, url, why in found["down"]]
    said = f"Warning: a configured server does not answer. While it is down, {effect(found['down'])}:"
    return "\n".join([said, *lines, f"  -> {remedy(found['config'])}"])


def say(project_dir: str, cmd: list) -> None:
    """`warning` on stderr, if there is one."""
    said = warning(project_dir, cmd)
    if said and sys.stderr:
        print(said, file=sys.stderr)


def check_cache_servers(project_dir: Optional[str] = None) -> Optional[dict]:
    """`bga doctor`'s check: a configured cache or farm server that does not answer. `None` where none is configured."""
    from .bga_doctor import FAIL, OK, SKIP, WARN, _check  # it imports this module

    found = look(project_dir or ".")
    if found is None:
        return None
    lines = [f"{block} ({url}): {why}" for block, url, why in found["down"] + found["unasked"]]
    if found["down"]:
        does = effect(found["down"])
        status = FAIL if does.startswith("BuildStream fails") else WARN
        summary = f"a configured server does not answer: {does}"
        return _check("cache-servers", status, summary, remedy(found["config"]), lines)
    if found["unasked"]:
        return _check("cache-servers", SKIP, "not every configured cache server could be asked", detail=lines)
    return _check("cache-servers", OK, f"{plural(found['servers'], 'configured cache server')} answered")
