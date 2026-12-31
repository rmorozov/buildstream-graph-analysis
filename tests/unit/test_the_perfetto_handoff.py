"""UX-194: hand the timeline to ui.perfetto.dev, wholesale.

Direction 7's timeline rule: none of our own, ever. The mechanics are
Perfetto's documented deep-link handshake - open the UI, ping until it
answers `PONG`, post the buffer once - and the whole of it is ~30 lines
that never touch a server.

**It is not an upload**, and the page says so, because it looks exactly
like one: a public URL opens and your build data appears in it. The
bytes cross tab-to-tab through `postMessage`; ui.perfetto.dev is a
static site with nowhere to send a trace to. A guard below asserts the
page keeps saying it.

The handshake is driven by a scripted `window` double under Node, so
what is tested is the shipped `perfetto.js` and CI needs no browser.
"""

import gzip
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import trace_processor

GOLDEN = "tests/fixtures/golden/mixed_task_kinds"
node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

_WRAPPED = """[wrapper][2026-08-21 12:00:00,000] INFO: Executing command: bst build all.bst
[wrapper][2026-08-21 12:00:00,100] INFO: [00:00:00][aaaaaaaa][   build:work-a.bst] START Building
[wrapper][2026-08-21 12:00:03,100] INFO: [00:00:03][aaaaaaaa][   build:work-a.bst] SUCCESS Building
[wrapper][2026-08-21 12:00:03,200] INFO: Return code: 0
"""
_RAW = """START pid=101 ppid=1 ts=1000.000000 element=work-a.bst cmd=cc -c main.c
END pid=101 ppid=1 ts=1002.500000 element=work-a.bst cmd=cc -c main.c
"""


@pytest.fixture
def snapshot(tmp_path):
    """A snapshot with both planes, so there is a timeline to hand over."""
    snap = tmp_path / "20260821T120000Z"
    snap.mkdir()
    (snap / "build.log").write_text(_WRAPPED)
    shutil.copytree(GOLDEN, snap / "run")
    os.remove(snap / "run" / "expected_output.json")
    with gzip.open(snap / "plane2.log.gz", "wt") as handle:
        handle.write(_RAW)
    return snap


@pytest.fixture
def served():
    from tools.bga_view import serve

    made = []

    def start(run, **kwargs):
        httpd, url = serve(str(run), **kwargs)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        made.append(httpd)
        return url

    yield start
    for httpd in made:
        httpd.shutdown()
        httpd.server_close()


def _get(url):
    with urllib.request.urlopen(url, timeout=15) as response:
        return response.status, response.headers, response.read()


class TestTheServedTrace:
    def test_it_is_bga_timelines_output_verbatim(self, snapshot, served):
        """Digest-compared, because "the same trace" is the whole claim:
        the viewer must not acquire a renderer of its own."""
        from tools.bga_timeline import render
        from tools.bga_view import TRACE_NAME

        _, _, body = _get(served(snapshot / "run") + TRACE_NAME)
        scratch = tempfile.mkdtemp()
        try:
            direct = os.path.join(scratch, "t.perfetto-trace.gz")
            render(str(snapshot), direct, quiet=True)
            expected = open(direct, "rb").read()
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

        # `UX-298`: both sides are gzipped now - the writer compresses
        # as it emits - so the comparison is of the *streams*. A gzip
        # header carries a modification time, and comparing the wrappers
        # would fail on a clock rather than on a difference.
        assert (
            hashlib.sha256(gzip.decompress(body)).hexdigest() == hashlib.sha256(gzip.decompress(expected)).hexdigest()
        )

    def test_it_is_served_gzipped_and_stays_that_way(self, snapshot, served):
        """Not `Content-Encoding: gzip`: the page hands the *compressed*
        bytes to Perfetto, which sniffs gzip itself. A transparently
        decoding fetch would undo the win."""
        from tools.bga_view import TRACE_NAME

        _, headers, body = _get(served(snapshot / "run") + TRACE_NAME)
        assert headers["Content-Type"] == "application/gzip"
        assert headers.get("Content-Encoding") is None
        assert body[:2] == b"\x1f\x8b", "not gzip"
        assert len(body) < len(gzip.decompress(body))

    def test_a_run_with_no_timeline_says_so_rather_than_serving_nothing(self, tmp_path, served):
        """An extracted run, a fetched capture, or `--no-keep-raw`."""
        from tools.bga_view import TRACE_NAME

        run = tmp_path / "run"
        shutil.copytree(GOLDEN, run)
        os.remove(run / "expected_output.json")
        url = served(run)

        meta = json.loads(_get(url + "run.json")[2])
        assert meta["has_timeline"] is False
        with pytest.raises(urllib.error.HTTPError) as caught:
            _get(url + TRACE_NAME)
        assert caught.value.code == 404

    def test_the_render_leaves_no_scratch_path_on_stderr(self, snapshot):
        """`UX-197` item 2, one command over. `bga view` renders into a
        temporary directory it deletes; the converter's own "Wrote N
        events to <path>" named that path. Reproduced here before the
        fix as `Wrote 11 trace events to /tmp/bga-view-XXXX/...`."""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys\n"
                "from tools.bga_view import trace_bytes\n"
                "sys.stdout.write(str(len(trace_bytes({!r}) or b'')))".format(str(snapshot / "run")),
            ],
            capture_output=True,
            text=True,
            cwd=os.getcwd(),
        )
        assert result.returncode == 0, result.stderr
        assert int(result.stdout) > 0, "nothing was rendered"
        assert "/tmp/" not in result.stderr, result.stderr
        assert "Wrote" not in result.stderr, result.stderr


@needs_node
class TestTheHandshake:
    """Perfetto's deep-link protocol, driven by a scripted window."""

    def _run(self, script):
        result = subprocess.run(
            [node, "--input-type=module", "-e", _HARNESS % script],
            capture_output=True,
            text=True,
            cwd=os.getcwd(),
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def test_it_pings_until_pong_then_posts_the_buffer_once(self):
        out = self._run("await scenario({ pongAfterPings: 3 });")
        assert out["error"] is None, out["error"]
        assert out["pings"] >= 3, out
        assert len(out["posted"]) == 1, "the trace was posted more than once"
        assert out["posted"][0]["perfetto"]["title"] == "bga timeline"
        assert out["posted"][0]["bytes"] == 5

    def test_the_bytes_arrive_unchanged(self):
        out = self._run("await scenario({ pongAfterPings: 1 });")
        assert out["posted"][0]["contents"] == [1, 2, 3, 4, 5]

    def test_it_stops_pinging_once_it_has_handed_over(self):
        out = self._run("await scenario({ pongAfterPings: 2, settleMs: 40 });")
        assert out["pingsAfterHandover"] == 0, "it kept pinging a tab that already has the trace"

    def test_a_message_from_another_origin_does_not_trigger_the_handover(self):
        """What the origin check actually buys - established by
        falsifying the first version of this test, which stayed green
        with the check deleted.

        It is **not** confidentiality: `tab.postMessage(msg, origin)`
        names Perfetto's origin as the only acceptable target, so the
        bytes cannot be delivered anywhere else whatever answers. What
        the check prevents is firing *early*: a stray `PONG` from any
        other frame would make this post the buffer before Perfetto's
        worker is up, and Perfetto would simply never receive the trace
        - a silent empty tab, which is the failure mode hardest to
        diagnose.

        So: an imposter answers and the real origin never does. Nothing
        may be posted.
        """
        out = self._run("await scenario({ pongAfterPings: null, imposterAfterPings: 2 });")
        assert out["posted"] == [], "a PONG from another origin triggered the handover"
        assert out["error"], "it should still be waiting, then time out"

    def test_a_blocked_popup_is_an_explained_failure(self):
        out = self._run("await scenario({ blockPopup: true });")
        assert out["error"], "a blocked pop-up resolved successfully"
        assert "pop-up" in out["error"]
        assert "ui.perfetto.dev" in out["error"], "the message should name the manual route out"

    def test_a_tab_that_never_answers_times_out_rather_than_hanging(self):
        out = self._run("await scenario({ pongAfterPings: null, runTimeout: true });")
        assert out["error"] and "did not answer" in out["error"]


class TestThePagesSayWhatIsHappening:
    def test_the_handoff_page_says_it_is_not_an_upload(self):
        text = open("bga/viewer/perfetto.html", encoding="utf-8").read()
        assert "Nothing is uploaded" in text
        assert "tab to tab" in text.lower() or "tab-to-tab" in text.lower()

    def test_it_offers_a_way_out_when_the_popup_is_blocked(self):
        text = open("bga/viewer/perfetto.html", encoding="utf-8").read()
        assert "timeline.json.gz" in text, "no download fallback"
        assert "ui.perfetto.dev" in text

    def test_the_module_says_it_too_where_a_maintainer_reads(self):
        text = open("bga/viewer/perfetto.js", encoding="utf-8").read()
        assert "not an upload" in text.lower()


def _questions():
    """The library as `questions.js` declares it, read through node.

    Through the module rather than through `sql.html`: `UX-204` made the
    page render the module, so a test that scrapes the page proves only
    that the renderer ran.
    """
    if node is None:  # pragma: no cover - node gate lives on the class
        pytest.skip("node is not installed")
    script = (
        'const q = await import("./bga/viewer/questions.js");'
        "console.log(JSON.stringify(q.QUESTIONS.map((x) => ({"
        "  id: x.id, title: x.title, why: x.why, category: x.category,"
        "  plane: x.plane, sql: x.sql, reads: x.reads ?? null,"
        "  rendered: q.renderedSql(x), categories: q.CATEGORIES }))));"
    )
    result = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, cwd=os.getcwd(), timeout=60
    )
    assert result.returncode == 0, result.stderr
    questions = json.loads(result.stdout)
    assert questions, "the library is empty"
    return questions


class TestTheCannedSql:
    """Item 3: a docs page served by view, not a feature."""

    def test_every_snippet_is_a_select_that_parses(self):
        """Read from `questions.js`, which is the source since `UX-204`.

        It used to read `sql.html`, where the list was written out a
        second time; the only guard on the two agreeing compared
        *titles*, so a changed query drifted silently. The page renders
        from the module now, and this checks the module."""
        import sqlite3

        for question in _questions():
            query = question["rendered"]
            assert query.strip().lower().startswith("select"), question["id"]
            # PerfettoSQL is SQLite-dialect; `sqlite3.complete_statement`
            # plus an EXPLAIN against the real parser is as far as this
            # can go without trace_processor, and it does catch a typo.
            assert sqlite3.complete_statement(query), question["id"]

    def test_each_one_says_what_it_answers(self):
        questions = _questions()
        assert len(questions) >= 4
        for question in questions:
            assert question["title"].strip().endswith("?"), question["id"]
            assert len(question["why"].strip()) > 40, question["id"]

    # `UX-312` added the third scope `UX-210` had already named. Every
    # slice carries exactly one of the three, so they partition the
    # trace and a scoped query cannot silently miss a class of slice.
    @pytest.mark.parametrize(
        "plane,category", [("Plane 1", "bst-builder"), ("Plane 2", "native-process"), ("run", "bst-invocation")]
    )
    def test_every_query_scopes_itself_to_a_plane(self, plane, category):
        """`UX-210`: the merged trace puts both planes in one `slice`
        table, and four of these six were written as if it had one
        track. Every query constrains `slice.category` now, and the
        plane it declares is the category it uses.

        Measured on a real `examples/06` capture: 11 `bst-builder`
        spans, 663 `native-process` slices, 1 `bst-invocation` - all in
        one table, which is exactly why an unscoped `group by name`
        answers with commands where the reader asked about elements.
        """
        for question in _questions():
            if question["plane"] != plane:
                continue
            if question.get("reads") == "counter":
                # A counter series has no `slice.category` to scope by;
                # its track name is the scope, and the clause below
                # holds it to naming one.
                assert "counter_track" in question["sql"], question["id"]
                continue
            # `UX-312`: matched with `glob`, because a slice may carry
            # a second category (`failed`) and `trace_processor` joins
            # them into one string - so `= 'native-process'` would miss
            # exactly the failures.
            assert f"'*{category}*'" in question["sql"], (
                f"{question['id']} says it reads {plane} and never says so "
                f"in SQL - the answer will be drawn from every scope"
            )

    def test_no_query_is_unscoped(self):
        """The guard the Required Fix asks for: a future question
        cannot ship without saying which plane it reads."""
        for question in _questions():
            assert ".category" in question["sql"] or "t.name" in question["sql"], (
                f"{question['id']} constrains neither slice.category nor a counter track - it reads the whole trace"
            )
            assert question["plane"], f"{question['id']} declares no plane"

    def test_the_planes_are_joined_by_the_uid_both_carry(self):
        """Not by parsing a span's display name, and not by a
        `native: ` prefix - which is a *process* name, not a track
        name, so the old `track.name like 'native:%'` matched nothing
        on a real merged trace."""
        for question in _questions():
            if "native: " in question["sql"]:
                pytest.fail(f"{question['id']} matches a lane by name prefix; `args.element` is carried by both planes")
            if question.get("reads") == "counter":
                # A counter series is selected by track name; there is
                # no arg on a counter row to extract.
                assert "counter_track" in question["sql"], question["id"]
                continue
            if question["plane"] == "Plane 2" or question["id"] == "sandbox-tax":
                assert "extract_arg" in question["sql"], question["id"]

    def test_a_containment_join_is_constrained_to_one_element(self):
        """The acceptance names this mutation separately, and rightly:
        stripping the *containment* scoping leaves `'bst-builder'`
        elsewhere in the query, so a guard that only asks "is the word
        category in here" stays green while the answer goes wrong.

        Containment by time alone subtracts any slice that happens to
        nest - including another element building in parallel - so the
        "unaccounted" figure is wrong the moment two elements overlap,
        which is every real build.
        """
        for question in _questions():
            sql = question["sql"]
            if "n.ts >= e.ts" not in sql:
                continue
            assert "n.element = e.element" in sql, (
                f"{question['id']} nests by time without requiring the same "
                f"element - a parallel build is subtracted from this one"
            )
            # And the nested side is the process plane, not everything.
            native = sql.split("left join", 1)[1].split(") n", 1)[0]
            assert "native-process" in native, f"{question['id']} subtracts slices from any plane"

    def test_each_why_says_which_plane_it_reads(self):
        for question in _questions():
            why = question["why"].lower()
            assert "plane 1" in why or "plane 2" in why or "element plane" in why or "run" in why, (
                f"{question['id']} does not tell the reader which plane its answer comes from"
            )

    def test_every_question_is_in_a_declared_category(self):
        """`UX-204` item 3: the library is categorized, and a question
        filed under a category the page does not render is a question
        nobody sees."""
        for question in _questions():
            assert question["category"] in question["categories"], question["id"]

    def test_the_page_renders_the_module_rather_than_a_copy(self):
        """The drift this closes: the page carried its own copy of
        every query.

        `UX-373` moved the list from `sql.html` into `perfetto.html`,
        under the button that opens the trace it asks about, so this
        reads the merged page and the script it loads."""
        page = open("bga/viewer/perfetto.html", encoding="utf-8").read()
        # `UX-266`: the script moved out of the page into a file,
        # because the server's own `default-src 'self'` refuses an
        # inline one. The property is unchanged; where it is written
        # is not, and a guard still reading the page would pass on
        # markup that no longer runs anything.
        script = open("bga/viewer/perfetto_page.js", encoding="utf-8").read()
        assert 'src="perfetto_page.js"' in page
        assert 'from "./perfetto_questions.js"' in script
        assert "<pre><code>" not in page, (
            "the handoff page has a hand-written query again - it renders the module, or the two drift"
        )

    def test_it_is_reachable_from_the_handoff_page(self, snapshot, served):
        """`UX-373`: it *is* the handoff page. The old URL stays, and
        stays a page rather than a 404 - older exports and anything
        pasted into an issue point at it."""
        base = served(snapshot / "run")
        assert _get(base + "perfetto.html")[0] == 200
        code, _headers, body = _get(base + "sql.html")
        assert code == 200
        assert b"url=perfetto.html" in body, "sql.html no longer says where its content went"

    @pytest.mark.skipif(trace_processor.shell() is None, reason=trace_processor.REASON)
    def test_the_snippets_run_against_a_real_trace(self, snapshot):  # pragma: no cover
        """Local only, deliberately: bundling Perfetto is out of scope,
        and a CI job that downloads it would be a network dependency for
        a docs page."""
        from tools.bga_timeline import render

        scratch = tempfile.mkdtemp()
        trace = os.path.join(scratch, "t.json")
        render(str(snapshot), trace, quiet=True)
        for question in _questions():
            query = question["rendered"]
            result = subprocess.run(
                [trace_processor.shell(), "-q", "/dev/stdin", trace],
                input=query,
                capture_output=True,
                text=True,
                timeout=120,
            )
            assert result.returncode == 0, result.stderr


class TestTheCommandLine:
    def test_perfetto_lands_on_the_handoff_page(self, snapshot, monkeypatch):
        import tools.bga_view as view

        opened = []
        monkeypatch.setattr(view.webbrowser, "open", opened.append)
        monkeypatch.setattr(view.http.server.ThreadingHTTPServer, "serve_forever", lambda self: None)
        code = view.main([str(snapshot / "run"), "--perfetto"])
        assert code == 0
        assert opened and opened[0].endswith("/perfetto.html"), opened

    def test_a_run_with_no_timeline_refuses_with_the_signal_code(self, tmp_path, capsys):
        """Exit 7 - `UX`'s "signal unavailable" - rather than opening a
        page that would say "404" in the browser."""
        import tools.bga_view as view

        run = tmp_path / "run"
        shutil.copytree(GOLDEN, run)
        os.remove(run / "expected_output.json")
        assert view.main([str(run), "--perfetto", "--no-browser"]) == 7
        assert "no timeline" in capsys.readouterr().err

    def test_the_help_is_still_under_the_cap(self):
        result = subprocess.run(
            [sys.executable, "-c", "from bga.cli import main; raise SystemExit(main(['view','--help']))"],
            capture_output=True,
            text=True,
            cwd=os.getcwd(),
        )
        assert len(result.stdout.splitlines()) <= 45, result.stdout


class TestTheFormatDecisionIsWrittenDown:
    """Item 4: the next person reaching for protobuf should find the
    argument, not an accident."""

    def test_direction_7_records_it_with_a_revisit_trigger(self):
        text = open("docs/design/directions.md", encoding="utf-8").read()
        assert "legacy Chrome JSON" in text or "legacy chrome json" in text.lower()
        assert "protobuf" in text.lower()

    def test_the_timeline_docs_point_at_the_argument(self):
        text = open("docs/guides/cli.md", encoding="utf-8").read()
        assert "ui.perfetto.dev" in text


# A scripted `window`: `perfetto.js` takes its whole environment through
# `deps`, so the handshake runs under plain Node with no DOM at all.

# UX-198: a browser grants transient activation on a click and revokes
# it at the first `await`. This models exactly that - `activation` is
# true inside the synchronous part of the click handler and is consumed
# by the first async gap, after which `open()` returns null the way a
# blocked pop-up does. The point is that the *test* can tell the two
# orderings apart; a harness where `open` always succeeds cannot, which
# is why the original bug shipped green.


class TestThePageDoesNotOpenAnythingUninvited:
    """`UX-198` item 1's other half. The `--perfetto` landing page ran
    `go()` at script load, so no user activation had ever existed and
    default-settings Chrome blocked the pop-up **every time**. The
    "Try again" button beneath it was the tell."""

    def test_the_handoff_page_has_no_call_at_script_load(self):
        page = open("bga/viewer/perfetto.html", encoding="utf-8").read()
        script = page.split("<script", 1)[1]
        # A bare `go();` or `handOff();` statement at the top level of
        # the module - what a browser runs with no gesture behind it.
        offenders = [line.strip() for line in script.splitlines() if re.match(r"^\s*(go|handOff)\s*\(", line)]
        assert not offenders, f"the page calls {offenders} at load, with no click behind it"

    def test_it_opens_from_a_click_instead(self):
        page = open("bga/viewer/perfetto.html", encoding="utf-8").read()
        # `UX-266`: the script moved out of the page into a file,
        # because the server's own `default-src 'self'` refuses an
        # inline one. The property is unchanged; where it is written
        # is not, and a guard still reading the page would pass on
        # markup that no longer runs anything.
        script = open("bga/viewer/perfetto_page.js", encoding="utf-8").read()
        assert 'src="perfetto_page.js"' in page
        assert 'addEventListener("click"' in script
        assert 'id="open"' in page, "there is no button to click"

    def test_both_modes_offer_a_way_out_when_nothing_opens(self):
        """Item 3: pop-up policy will change again.

        `UX-435` re-worded the rail's copy of this - the fallback is a
        route on the control's own line now rather than a paragraph of
        prose under it - and this clause was reading for the sentence
        `"Nothing opened?"`, so it went red on a change that kept the
        way out and moved it. It reads for the **route** now: the
        hideable element and the link inside it, which is what "offers
        a way out" actually means and what a re-wording must not break.
        """
        routes = {
            # page: (what holds the fallback, the link inside it)
            "perfetto.html": ("handoff-fallback", 'id="deep"'),
            "index.html": ('id="actions-fallback"', 'id="perfetto-link"'),
        }
        for name, (holder, link) in routes.items():
            page = open(f"bga/viewer/{name}", encoding="utf-8").read()
            assert holder in page, f"{name}: nothing holds the plain link"
            assert link in page, f"{name}: the plain link is gone"


class TestTheDeepLink:
    """Item 2: a plain `<a href>` is immune to pop-up policy, but it
    only works if this server will let Perfetto fetch the trace."""

    def test_it_points_at_perfetto_with_the_trace_url(self):
        result = subprocess.run(
            [
                node,
                "--input-type=module",
                "-e",
                'const { deepLink, PERFETTO_ORIGIN } = '
                'await import("./bga/viewer/perfetto.js");'
                'console.log(deepLink("http://127.0.0.1:8000/timeline.json.gz"));',
            ],
            capture_output=True,
            text=True,
            cwd=os.getcwd(),
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        link = result.stdout.strip()
        assert link.startswith("https://ui.perfetto.dev/#!/?url=")
        assert "127.0.0.1" in urllib.parse.unquote(link)

    def test_the_trace_answers_perfettos_origin(self, snapshot, served):
        from tools.bga_view import PERFETTO_ORIGIN, TRACE_NAME

        url = served(str(snapshot / "run"))
        request = urllib.request.Request(url + TRACE_NAME)
        request.add_header("Origin", PERFETTO_ORIGIN)
        with urllib.request.urlopen(request, timeout=10) as response:
            assert response.headers.get("Access-Control-Allow-Origin") == PERFETTO_ORIGIN

    def test_it_answers_nobody_else(self, snapshot, served):
        from tools.bga_view import TRACE_NAME

        url = served(str(snapshot / "run"))
        for origin in ("https://evil.example", None):
            request = urllib.request.Request(url + TRACE_NAME)
            if origin:
                request.add_header("Origin", origin)
            with urllib.request.urlopen(request, timeout=10) as response:
                assert response.headers.get("Access-Control-Allow-Origin") is None, f"handed the trace to {origin}"

    def test_no_other_document_is_cross_origin_readable(self, snapshot, served):
        """The report and the blast endpoint carry this project's
        element names and paths. Perfetto has no business reading them,
        and `*` would have given them to every page on the internet."""
        from tools.bga_view import PERFETTO_ORIGIN

        url = served(str(snapshot / "run"))
        for path in ("report.json", "schemas.json", "run.json", "blast.json?target=work-a.bst", "trace-status.json"):
            request = urllib.request.Request(url + path)
            request.add_header("Origin", PERFETTO_ORIGIN)
            with urllib.request.urlopen(request, timeout=10) as response:
                assert response.headers.get("Access-Control-Allow-Origin") is None, f"{path} is readable cross-origin"

    def test_the_two_origin_constants_agree(self):
        """One is in Python and one in JavaScript; nothing else would
        notice if they drifted, and the link would silently 404."""
        from tools.bga_view import PERFETTO_ORIGIN as served_origin

        module = open("bga/viewer/perfetto.js", encoding="utf-8").read()
        match = re.search(r'PERFETTO_ORIGIN = "([^"]+)"', module)
        assert match and match.group(1) == served_origin

    # `UX-314`. The old parametrization said "served, therefore shown",
    # which is the rule that produced the bug: it is *Perfetto's*
    # `connect-src` that decides whether it may fetch this URL, and over
    # plain http that is two origins, neither of them the ephemeral port
    # `bga view` binds by default. The reported symptom was a
    # `connect-src` refusal in ui.perfetto.dev's console and no trace.
    #
    # `127.0.0.1:8080` against `localhost:8080` is the pair worth having:
    # same interface, and CSP matches the host *name*, so one is refused
    # and the other is not.
    @needs_node
    @pytest.mark.parametrize(
        "trace,here,shown",
        [
            ("timeline.json.gz", "http://127.0.0.1:8000/index.html", False),
            ("timeline.json.gz", "http://127.0.0.1:41234/index.html", False),
            ("timeline.json.gz", "http://127.0.0.1:8080/index.html", False),
            ("timeline.json.gz", "http://localhost:8080/index.html", True),
            ("timeline.json.gz", "http://127.0.0.1:9001/index.html", True),
            ("timeline.json.gz", "https://reports.example/index.html", True),
            ("data:application/gzip;base64,H4sIAA==", "http://localhost:8080/index.html", False),
        ],
    )
    def test_the_link_appears_only_where_perfetto_may_fetch_it(self, trace, here, shown):
        """A deep link is offered only where it can work.

        Two ways it cannot. There is no server behind an export - the
        trace is inlined as a `data:` URL - so the link would point at
        nothing. And a served origin Perfetto's CSP refuses is worse
        than no link at all: it fails in a console the reader has no
        reason to open, which is exactly how this shipped.

        Driven through the real `wireTheHandoff`. The first version of
        this guard read the exported *file* for the link string and was
        not discriminating at all: the href is set by script at runtime,
        so the static file never contains it either way, and deleting
        the check left the guard green.
        """
        script = _LINK_HARNESS % (json.dumps(trace), json.dumps(here))
        result = subprocess.run(
            [node, "--input-type=module", "-e", script], capture_output=True, text=True, cwd=os.getcwd(), timeout=60
        )
        assert result.returncode == 0, result.stderr
        out = json.loads(result.stdout)
        assert out["fallbackShown"] is shown, out
        if shown:
            assert out["href"].startswith("https://ui.perfetto.dev/#!/?url=")

    @needs_node
    @pytest.mark.parametrize(
        "trace,here,shown",
        [
            ("timeline.json.gz", "http://127.0.0.1:41234/index.html", True),
            ("data:application/gzip;base64,H4sIAA==", "http://127.0.0.1:41234/index.html", False),
        ],
    )
    def test_the_save_it_yourself_route_is_offered_wherever_there_is_a_server(self, trace, here, shown):
        """`UX-314`: the transport nobody can refuse.

        Both other paths can be taken away - the deep link by Perfetto's
        CSP, the tab-to-tab post by `UX-299`'s size threshold - and on
        the ephemeral port that is the default, a big trace had neither.
        Perfetto's own drag-and-drop is refused by no policy, so the
        file is always reachable where there is a server to reach it
        from. An export has the trace inlined already.
        """
        script = _LINK_HARNESS % (json.dumps(trace), json.dumps(here))
        result = subprocess.run(
            [node, "--input-type=module", "-e", script], capture_output=True, text=True, cwd=os.getcwd(), timeout=60
        )
        assert result.returncode == 0, result.stderr
        out = json.loads(result.stdout)
        assert out["downloadShown"] is shown, out
        if shown:
            assert out["downloadHref"].endswith("/timeline.json.gz"), out

    def test_the_csp_rule_is_written_from_perfettos_own_source(self):
        """The rule is a quotation, and it says where from.

        `UX-298` established the procedure for a fact that lives in
        someone else's repository: read it from the schema, record where
        it came from, and never restate it from memory. The CSP is the
        same kind of fact and it decides whether the handoff works at
        all, so the module carries the directive it was read from and
        the file it was read out of.
        """
        module = open("bga/viewer/perfetto.js", encoding="utf-8").read()
        assert "ui/src/frontend/index.ts" in module, "the CSP rule does not say which upstream file it was read from"
        assert "setupContentSecurityPolicy" in module
        for allowed in ("'http://localhost:8080'", "'http://127.0.0.1:9001'", "'https:'"):
            assert allowed in module, (
                f"{allowed} is missing from the quoted connect-src, so the "
                f"rule below it cannot be checked against its source"
            )
        assert "cspAllowAnyWebsocketPort" in module, (
            "the rpc_port escape hatch is not named, so a reader cannot tell why it was not used"
        )


class TestTheServedOriginCanBeFetched:
    """`UX-314`, the serving half.

    Reported from a real run: *"i am again see this problem in
    ui.perfetto.dev console and no capture handed over to it"*. The
    console said `connect-src`, and it was Perfetto's own policy, not
    this server's - our `Access-Control-Allow-Origin` grant is
    necessary and not sufficient, because when `connect-src` refuses,
    the request never leaves the browser for CORS to answer.
    """

    def test_the_default_port_is_named_by_address_and_8080_by_name(self):
        """Same interface, and CSP matches the name."""
        from tools.bga_view import landing_url

        assert landing_url(8080) == "http://localhost:8080/"
        assert landing_url(9001) == "http://127.0.0.1:9001/"
        assert landing_url(41234) == "http://127.0.0.1:41234/"

    @needs_node
    def test_the_two_sides_agree_about_which_origins_work(self):
        """Python decides how to spell the URL and JavaScript decides
        whether to offer the link. They are one fact, and nothing but
        this would notice them disagreeing - the symptom is a console
        error in a tab the reader opened on purpose.
        """
        from tools.bga_view import PERFETTO_FETCHABLE_PORTS, landing_url

        urls = {port: landing_url(port) for port in PERFETTO_FETCHABLE_PORTS}
        urls[41234] = landing_url(41234)
        script = (
            'const { perfettoCanFetch } = '
            'await import("./bga/viewer/perfetto.js");\n'
            f'const urls = {json.dumps(urls)};\n'
            'const out = {};\n'
            'for (const [port, url] of Object.entries(urls)) '
            'out[port] = perfettoCanFetch(url);\n'
            'console.log(JSON.stringify(out));'
        )
        result = subprocess.run(
            [node, "--input-type=module", "-e", script], capture_output=True, text=True, cwd=os.getcwd(), timeout=60
        )
        assert result.returncode == 0, result.stderr
        verdicts = json.loads(result.stdout)
        for port in PERFETTO_FETCHABLE_PORTS:
            assert verdicts[str(port)] is True, (
                f"Python spells port {port} as {urls[port]}, which the viewer says Perfetto may not fetch"
            )
        assert verdicts["41234"] is False, (
            "an ephemeral port is being reported as fetchable, so the deep link would be offered where it cannot work"
        )

    def test_a_default_run_says_the_handoff_is_limited(self, snapshot, capsys):
        """The reader is told at startup, not after a failed click.

        On the default port the size-threshold path has no transport at
        all, and the page cannot say so until the trace has been
        measured - which happens on click. The server knows the port
        before the browser opens.
        """
        import tools.bga_view as view

        argv = [str(snapshot / "run"), "--no-browser", "--port", "8000"]
        started = {}

        def fake_serve_forever(self):
            started["ok"] = True
            raise KeyboardInterrupt

        original = view.http.server.ThreadingHTTPServer.serve_forever
        view.http.server.ThreadingHTTPServer.serve_forever = fake_serve_forever
        try:
            view.main(argv)
        finally:
            view.http.server.ThreadingHTTPServer.serve_forever = original
        assert started.get("ok")
        err = capsys.readouterr().err
        assert "may not fetch from this port" in err, err
        assert "--port 8080" in err, err

    def test_the_friendly_port_does_not_carry_the_warning(self, snapshot, capsys):
        """The one port a reader is told to use says nothing discouraging.

        8080 is asked for by name here, and it is a port a developer
        machine very often already has something on - so whether it is
        free is checked by binding it, not by catching an exception.
        `bga view` *handles* `EADDRINUSE` and prints `Error: [Errno 98]
        Address already in use` rather than raising, so the `except
        OSError` this started as never fired and the guard failed on any
        machine with a busy 8080 instead of skipping. Found by leaving a
        server on it.
        """
        import socket

        import tools.bga_view as view

        probe = socket.socket()
        try:
            probe.bind(("127.0.0.1", 8080))
        except OSError:
            pytest.skip("port 8080 is in use on this machine")
        finally:
            probe.close()

        argv = [str(snapshot / "run"), "--no-browser", "--port", "8080"]

        def fake_serve_forever(self):
            raise KeyboardInterrupt

        original = view.http.server.ThreadingHTTPServer.serve_forever
        view.http.server.ThreadingHTTPServer.serve_forever = fake_serve_forever
        try:
            view.main(argv)
        finally:
            view.http.server.ThreadingHTTPServer.serve_forever = original
        err = capsys.readouterr().err
        assert "Address already in use" not in err, (
            "8080 was free a moment ago and is not now; this guard cannot "
            "say anything about the warning it is checking for"
        )
        assert "may not fetch from this port" not in err, err
        assert "http://localhost:8080/" in err, err


class TestThePreFlightIsAnswered:
    """UX-265: the grant on `GET` is not the whole hand-off.

    Reported from a real project: *"perfetto handover doesn't work in
    latest chrome ... blocked by cors policy, no access control allow
    origin header is present on the requested resource"*.

    The `GET` grant was right and had always been right. What was
    missing is that nothing answered the **pre-flight**:
    `BaseHTTPRequestHandler` replies `501 Unsupported method
    ('OPTIONS')`, and a 501 carries no allow header, so a browser
    reports it as the header being absent from the resource. Measured
    in Chrome 141, with the trace server's allowed origin stood in by a
    second local origin so Chrome's own CORS engine does the work:

    ```text
                       simple GET              pre-flighted GET
    before (501)       ok 200, 415 bytes       FAILED: TypeError: Failed to fetch
    after  (204)       ok 200, 415 bytes       ok 200, 415 bytes
    ```

    and the console line, which is the reported one word for word:

    ```text
    Access to fetch at 'http://127.0.0.1:8512/timeline.json.gz' from
    origin 'http://127.0.0.1:8500' has been blocked by CORS policy:
    Response to preflight request doesn't pass access control check:
    No 'Access-Control-Allow-Origin' header is present on the requested
    resource.
    ```

    Note the first column: a simple cross-origin `GET` works in both.
    Whatever makes Chrome pre-flight this read - Private Network Access
    is the documented reason a public origin fetching `127.0.0.1`
    starts to, and it needs no change on either side to begin - the
    read itself was never the broken half.
    """

    def _options(self, url, origin, extra=None):
        request = urllib.request.Request(url, method="OPTIONS")
        if origin:
            request.add_header("Origin", origin)
        request.add_header("Access-Control-Request-Method", "GET")
        for name, value in (extra or {}).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.headers
        except urllib.error.HTTPError as refused:
            return refused.code, refused.headers

    def test_the_trace_answers_a_pre_flight_from_perfetto(self, snapshot, served):
        from tools.bga_view import PERFETTO_ORIGIN, TRACE_NAME

        url = served(str(snapshot / "run"))
        status, headers = self._options(url + TRACE_NAME, PERFETTO_ORIGIN)
        assert status == 204, status
        assert headers.get("Access-Control-Allow-Origin") == PERFETTO_ORIGIN
        assert "GET" in (headers.get("Access-Control-Allow-Methods") or "")

    def test_it_allows_the_private_network(self, snapshot, served):
        """`ui.perfetto.dev` is a public origin and this server is on
        `127.0.0.1`. Chrome asks for that transition by name, and a
        pre-flight without the answer is refused even when the origin
        matches."""
        from tools.bga_view import PERFETTO_ORIGIN, TRACE_NAME

        url = served(str(snapshot / "run"))
        _, headers = self._options(
            url + TRACE_NAME, PERFETTO_ORIGIN, {"Access-Control-Request-Private-Network": "true"}
        )
        assert headers.get("Access-Control-Allow-Private-Network") == "true"

    def test_it_allows_the_headers_the_reader_asked_for(self, snapshot, served):
        """Naming a fixed list would break the hand-off again the next
        time the other side attaches a header. Echoing does not widen
        *who* may read - the origin and the path are still the grant."""
        from tools.bga_view import PERFETTO_ORIGIN, TRACE_NAME

        url = served(str(snapshot / "run"))
        _, headers = self._options(
            url + TRACE_NAME, PERFETTO_ORIGIN, {"Access-Control-Request-Headers": "range, cache-control"}
        )
        assert headers.get("Access-Control-Allow-Headers") == "range, cache-control"

    def test_a_pre_flight_from_anyone_else_is_refused(self, snapshot, served):
        from tools.bga_view import TRACE_NAME

        url = served(str(snapshot / "run"))
        for origin in ("https://evil.example", None):
            status, headers = self._options(url + TRACE_NAME, origin)
            assert status == 403, f"pre-flight granted to {origin}"
            assert headers.get("Access-Control-Allow-Origin") is None

    def test_no_other_document_answers_a_pre_flight(self, snapshot, served):
        """The same rule the `GET` grant follows. A pre-flight that
        succeeded here would be the first half of a cross-origin read
        of this project's element names."""
        from tools.bga_view import PERFETTO_ORIGIN

        url = served(str(snapshot / "run"))
        for path in ("report.json", "schemas.json", "run.json", "blast.json?target=work-a.bst", "trace-status.json"):
            status, headers = self._options(url + path, PERFETTO_ORIGIN)
            assert status == 404, f"{path} answered a pre-flight with {status}"
            assert headers.get("Access-Control-Allow-Origin") is None

    def test_the_answer_varies_by_origin(self, snapshot, served):
        """Both responses differ by `Origin`, so a cache told otherwise
        could hand Perfetto's grant to a page that was refused one."""
        from tools.bga_view import PERFETTO_ORIGIN, TRACE_NAME

        url = served(str(snapshot / "run"))
        _, preflight = self._options(url + TRACE_NAME, PERFETTO_ORIGIN)
        assert "Origin" in (preflight.get("Vary") or "")
        request = urllib.request.Request(url + TRACE_NAME)
        request.add_header("Origin", PERFETTO_ORIGIN)
        with urllib.request.urlopen(request, timeout=10) as response:
            assert "Origin" in (response.headers.get("Vary") or "")


# UX-198: enough DOM to run `wireTheHandoff` for real. The question is
# whether the fallback link is revealed, which depends on the trace's
# protocol - `http(s):` served, `data:` exported.
_LINK_HARNESS = """
const trace = %s;
const here = %s;

function node(id) {
  return {
    id, hidden: true, href: "", textContent: "", parentElement: null,
    children: [], addEventListener() {},
  };
}
const nodes = {
  actions: node("actions"),
  perfetto: node("perfetto"),
  handoff: node("handoff"),
  "perfetto-link": node("perfetto-link"),
  "actions-fallback": node("actions-fallback"),
  "trace-download": node("trace-download"),
  "actions-download": node("actions-download"),
  "bga-trace": { textContent: trace },
};
nodes["perfetto-link"].parentElement = nodes["actions-fallback"];
nodes["trace-download"].parentElement = nodes["actions-download"];

globalThis._installDocument ??= (await import(process.env.BGA_DOM_SHIM)).installDocument;
_installDocument({ getElementById: (id) => nodes[id] ?? null });
globalThis.location = { href: here };

const { wireTheHandoff } = await import("./tests/viewer.mjs");
wireTheHandoff();

console.log(JSON.stringify({
  fallbackShown: nodes["actions-fallback"].hidden === false,
  href: nodes["perfetto-link"].href,
  downloadShown: nodes["actions-download"].hidden === false,
  downloadHref: nodes["trace-download"].href,
}));
"""

_GESTURE_HARNESS = """
const { handOff, PERFETTO_ORIGIN } = await import("./bga/viewer/perfetto.js");

globalThis.scenario = async function ({ fetchDelayMs = 5 }) {
  const out = { openedDuringActivation: null, opens: 0, posted: 0, error: null };

  let activation = true;
  // Any await gives the event loop a turn; that is where a real browser
  // drops activation. One macrotask hop reproduces it faithfully.
  const dropActivationSoon = () => setTimeout(() => { activation = false; }, 0);

  const listeners = [];
  const tab = {
    postMessage(message, origin) {
      if (message === "PING") {
        listeners.forEach((fn) => fn({ origin: PERFETTO_ORIGIN, data: "PONG" }));
        return;
      }
      out.posted += 1;
    },
    close() { out.closed = true; },
  };

  const deps = {
    open: () => {
      out.opens += 1;
      if (out.openedDuringActivation === null) {
        out.openedDuringActivation = activation;
      }
      return activation ? tab : null;   // a blocked pop-up returns null
    },
    fetch: async () => {
      dropActivationSoon();
      await new Promise((r) => setTimeout(r, fetchDelayMs));
      return {
        ok: true,
        arrayBuffer: async () => {
          await new Promise((r) => setTimeout(r, fetchDelayMs));
          return new Uint8Array([1, 2, 3]).buffer;
        },
      };
    },
    addEventListener: (_n, fn) => listeners.push(fn),
    removeEventListener: (_n, fn) => {
      const i = listeners.indexOf(fn); if (i >= 0) listeners.splice(i, 1);
    },
    setInterval: (fn) => setInterval(fn, 1),
    clearInterval: (id) => clearInterval(id),
    setTimeout: (fn) => setTimeout(fn, 1e9),
    clearTimeout: (id) => clearTimeout(id),
  };

  try {
    // Called the way a click handler calls it: no await before it, so
    // everything up to handOff's own first await runs while activation
    // still holds.
    await Promise.race([
      handOff("timeline.json.gz", "bga timeline", deps),
      new Promise((_, reject) => setTimeout(
        () => reject(new Error("never settled")), 1500)),
    ]);
  } catch (error) {
    out.error = String(error.message ?? error);
  }
  console.log(JSON.stringify(out));
  process.exit(0);
};

%s
"""


@needs_node
class TestTheTabOpensWhileTheClickStillCounts:
    """`UX-198`, the field's own report: *"transition to perfetto works
    bad in latest chrome, I was not able to open my traces in one
    click."*

    Round 22 pinned it: `handOff` fetched the trace and awaited
    `arrayBuffer()` before opening the tab, so by the time `window.open`
    ran the click that authorised it had expired. It survived a 25 KB
    file on a warm cache and failed for everything slower.
    """

    def _gesture(self, script):
        result = subprocess.run(
            [node, "--input-type=module", "-e", _GESTURE_HARNESS % script],
            capture_output=True,
            text=True,
            cwd=os.getcwd(),
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def test_the_tab_opens_before_the_first_await(self):
        out = self._gesture('await scenario({});')
        assert out["openedDuringActivation"] is True, (
            "window.open ran after an await - the click that authorised it "
            "had already expired, which is the reported bug"
        )
        assert out["error"] is None, out["error"]
        assert out["posted"] == 1

    def test_it_still_opens_only_one_tab(self):
        out = self._gesture('await scenario({});')
        assert out["opens"] == 1

    def test_a_slow_fetch_does_not_change_the_answer(self):
        """The discriminating case: the old ordering passed with a fast
        fetch and failed with a slow one, which is why it shipped."""
        out = self._gesture('await scenario({ fetchDelayMs: 40 });')
        assert out["openedDuringActivation"] is True
        assert out["error"] is None, out["error"]


_HARNESS = """
const { openInPerfetto, PERFETTO_ORIGIN } = await import("./bga/viewer/perfetto.js");

globalThis.scenario = async function ({
  pongAfterPings = 1, blockPopup = false, imposterAfterPings = null,
  settleMs = 0, runTimeout = false,
  imposterOrigin = "https://evil.example",
}) {
  const out = { pings: 0, posted: [], pingsAfterHandover: 0, error: null };
  let handedOver = false;
  const listeners = [];

  const tab = {
    postMessage(message, origin) {
      if (message === "PING") {
        out.pings += 1;
        if (handedOver) { out.pingsAfterHandover += 1; return; }
        if (imposterAfterPings !== null && out.pings >= imposterAfterPings) {
          // A frame that is not Perfetto answering the ping.
          listeners.forEach((fn) => fn({ origin: imposterOrigin, data: "PONG" }));
        }
        if (pongAfterPings !== null && out.pings >= pongAfterPings) {
          listeners.forEach((fn) => fn({ origin: PERFETTO_ORIGIN, data: "PONG" }));
        }
        return;
      }
      handedOver = true;
      const view = new Uint8Array(message.perfetto.buffer);
      out.posted.push({ perfetto: { title: message.perfetto.title },
                        bytes: view.length, contents: [...view] });
    },
  };

  const deps = {
    open: () => (blockPopup ? null : tab),
    addEventListener: (_name, fn) => listeners.push(fn),
    removeEventListener: (_name, fn) => {
      const i = listeners.indexOf(fn); if (i >= 0) listeners.splice(i, 1);
    },
    setInterval: (fn) => { const id = setInterval(fn, 1); return id; },
    clearInterval: (id) => clearInterval(id),
    // The real 20s timeout would make this test take 20s.
    setTimeout: (fn) => setTimeout(fn, runTimeout ? 30 : 1e9),
    clearTimeout: (id) => clearTimeout(id),
  };

  try {
    // A wall-clock backstop, separate from the handshake's own timeout:
    // a mutation that removes the `resolve` leaves the promise pending
    // forever, and without this the guard hangs instead of failing.
    // Found exactly that way, falsifying P1.
    await Promise.race([
      openInPerfetto(new Uint8Array([1, 2, 3, 4, 5]).buffer, "bga timeline", deps),
      new Promise((_, reject) => setTimeout(
        () => reject(new Error("the handshake never settled")), 1200)),
    ]);
  } catch (error) {
    out.error = String(error.message ?? error);
  }
  if (settleMs) await new Promise((r) => setTimeout(r, settleMs));
  console.log(JSON.stringify(out));
  // Explicit: in the scenarios where the handshake never settles, its
  // ping interval and long timeout are still pending, and node keeps
  // the event loop alive on them. Without this the guard times out at
  // the subprocess level instead of failing on its assertion.
  process.exit(0);
};

%s
"""


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))


# `UX-819`: the export writes the trace as a JSON string, quotes and all,
# and `traceUrl()` handed the quotes to `fetch` - `file:///…/%22data:…%22`.
_TRACE_URL_HARNESS = """
const text = %s;
const nodes = text === null ? {} : { "bga-trace": { textContent: text } };
globalThis._installDocument ??= (await import(process.env.BGA_DOM_SHIM)).installDocument;
_installDocument({ getElementById: (id) => nodes[id] ?? null });
const { traceUrl } = await import("./tests/viewer.mjs");
console.log(JSON.stringify(traceUrl()));
"""


@needs_node
class TestTheExportsTraceIsABareUri:
    """`UX-819`: `traceUrl()` returns the URI, never its JSON quotes."""

    def _url(self, text):
        script = _TRACE_URL_HARNESS % json.dumps(text)
        result = subprocess.run(
            [node, "--input-type=module", "-e", script], capture_output=True, text=True, cwd=os.getcwd(), timeout=60
        )
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def test_the_export_node_yields_the_bare_data_uri(self):
        uri = "data:application/gzip;base64,H4sIAAAAAAAAA"
        assert self._url(json.dumps(uri)) == uri

    def test_a_bare_path_passes_through(self):
        assert self._url("trace/timeline.json.gz") == "trace/timeline.json.gz"

    def test_no_node_means_the_served_default(self):
        assert self._url(None) == "timeline.json.gz"


class TestThePreFlightEchoesOnlyAHeaderList:
    """`UX-1127`: the requested header list is echoed only when it is tokens and commas."""

    @pytest.mark.parametrize("asked", ["range", "range, cache-control", "x-a,x-b"])
    def test_a_token_list_is_echoed(self, asked):
        from tools.bga_view import _HEADER_LIST

        assert _HEADER_LIST.fullmatch(asked)

    @pytest.mark.parametrize("asked", ["range\r\nSet-Cookie: a=b", "range\r\n cache", "range\n", "a b", ""])
    def test_anything_else_is_not(self, asked):
        from tools.bga_view import _HEADER_LIST

        assert not _HEADER_LIST.fullmatch(asked)

    def test_the_handler_asks_the_pattern_before_it_echoes(self):
        import inspect

        import tools.bga_view as view

        source = inspect.getsource(view)
        echo = source.index('self.send_header("Access-Control-Allow-Headers", asked)')
        assert "_HEADER_LIST.fullmatch(asked)" in source[source.rindex("asked = ", 0, echo) : echo]
