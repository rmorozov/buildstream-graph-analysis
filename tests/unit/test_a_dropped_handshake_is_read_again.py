"""`UX-2183`: a cache read that loses its TLS handshake is tried again, up to `ATTEMPTS`; a 4xx answer is not."""

import io
import ssl
import urllib.error

import pytest

from tools import nix_closure

EOF_ERR = urllib.error.URLError(ssl.SSLEOFError(8, "[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred"))


def _opener(answers, calls):
    def urlopen(url, timeout):
        calls.append(url)
        answer = answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO(answer)

    return urlopen


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(nix_closure.time, "sleep", lambda s: None)
    return seen


def test_a_dropped_handshake_then_an_answer_reads_the_answer(monkeypatch, calls):
    monkeypatch.setattr(nix_closure.urllib.request, "urlopen", _opener([EOF_ERR, EOF_ERR, b"StorePath: x"], calls))
    assert nix_closure._read("https://cache.example/x.narinfo") == b"StorePath: x"
    assert len(calls) == 3


def test_a_handshake_dropped_every_time_raises_after_the_last_attempt(monkeypatch, calls):
    monkeypatch.setattr(nix_closure.urllib.request, "urlopen", _opener([EOF_ERR] * 9, calls))
    with pytest.raises(urllib.error.URLError):
        nix_closure._read("https://cache.example/x.narinfo")
    assert len(calls) == nix_closure.ATTEMPTS


def test_a_404_is_an_answer_and_read_once(monkeypatch, calls):
    gone = urllib.error.HTTPError("https://cache.example/x.narinfo", 404, "Not Found", {}, None)
    monkeypatch.setattr(nix_closure.urllib.request, "urlopen", _opener([gone, b""], calls))
    with pytest.raises(urllib.error.HTTPError):
        nix_closure._read("https://cache.example/x.narinfo")
    assert len(calls) == 1
