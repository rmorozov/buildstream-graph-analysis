"""UX-1554: the hook frames argv in `cmd=` and marks a cut one, so the escape classifier reads a make's real words.

The hook writes `argv=whole|cut|unread` before `cmd=` and each byte that is whitespace, a control or `\\` as
`\\xHH`, streamed into its one 8 KB line (a cut never splits an escape; the END record's stack no deeper than
before); a line without `argv=` is an older capture, split on whitespace and said `unframed`. Real make 4.4.1
under the wrapper and relay, pool of 4: `NINJAFLAGS='-v -j8'`, a 4 KB argv before `-j4` and a 9 KB one before
`-j2` are no escape, at most min(N, 4) tools at once. A cut or unread make argv's width is unknown; a process
on a relay's pipe is never an escape; the anonymizer classifies a framed word's pieces as an unframed line's.
"""

import collections
import re
import shutil
import subprocess

import pytest

from bga import anonymize, disclosure, findings
from tests import jobserver_peak
from tests.unit.test_a_makes_own_width_is_a_ceiling_inside_the_pool import (  # noqa: F401
    _env,
    _makefile,
    _pool,
    helper,
    make44,
)
from tools import bst_native_build_tracer as tracer
from tools.native_trace import pool_escapes

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = [
    pytest.mark.usefixtures("pipes_let_go"),
    pytest.mark.timeout(300),
    pytest.mark.skipif(CC is None, reason="no C compiler on PATH"),
]
SPACED = "NINJAFLAGS='-v -j8'"
LONG = " ".join(f"V{i}={'x' * 60}" for i in range(70)) + " -j4"
CUT = " ".join(f"V{i}={'x' * 60}" for i in range(140)) + " -j2"
#: The smallest thread stack the END record ran on at 012d45b36 (glibc x86_64, 256-byte bisection), plus 1 KB.
STACK = 25344 + 1024
_FRAMED = re.compile(r"(?:[^\\]|\\x[0-9a-f]{2})*")


@pytest.fixture(scope="module")
def hook(tmp_path_factory):
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(out), tracer._HOOK_C, "-ldl"], check=True)
    return out


def _program(tmp_path, source):
    (tmp_path / "p.c").write_text(source)
    subprocess.run([CC, "-O2", "-o", str(tmp_path / "p"), str(tmp_path / "p.c"), "-lpthread"], check=True)
    return str(tmp_path / "p")


def _records(log, kind="START "):
    raw = log.read_bytes().split(b"\n")
    return [line.decode("utf-8", "surrogateescape") for line in raw if line.startswith(kind.encode())]


@pytest.mark.parametrize("element", ["e.bst", "e" * 7000], ids=["short", "7 KB element"])
def test_the_hook_frames_each_word_and_cuts_only_between_escapes(tmp_path, hook, element):
    """A word keeps its spaces, tabs, newlines and backslashes; past the 8 KB line, `cut`, every escape whole."""
    argv = ["/bin/echo", "a b", "t\tn\nx", "c\\x20d", "", "z"]
    env = {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(tmp_path / "t.log"), "BST_TRACE_ELEMENT": element}
    spaced = [["/bin/echo", "y" * pad, fill * 3000] for pad in range(4) for fill in (" ", "\\")]  # every alignment
    runs = [argv, ["/bin/echo", "y" * 9000, "-j4"], *spaced]
    for run in runs:
        subprocess.run(run, env=env, capture_output=True)
    lines = _records(tmp_path / "t.log")
    assert len(lines) == len(runs), [line[:60] for line in lines]
    (*_, cmd, _auth, framing), *cuts = [tracer._parse_event_head(line) for line in lines]
    assert framing == "whole" and pool_escapes.words(cmd, framing) == argv, cmd
    for (*_, cut, _, how), line in zip(cuts, lines[1:]):
        assert how == "cut" and len(line) < 8192 and _FRAMED.fullmatch(cut), (how, len(line), cut[-12:])
    shown = [e["cmd"] for e in tracer.stream_trace_events((tmp_path / "t.log").read_text().splitlines())]
    assert shown[0] == " ".join(argv), shown[0]


def test_a_head_that_leaves_no_room_for_argv_writes_no_stack_bytes(tmp_path, hook):
    """Breaker on #365's Codex answers: a head of 8176-8190 B wrote `argv=whole cmd=` over uninitialised stack."""
    env = {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(tmp_path / "t.log")}
    for size in range(7600, 8200, 3):
        subprocess.run(["/bin/true", "xyz"], env={**env, "BST_TRACE_ELEMENT": "e" * size}, check=True)
    raw = (tmp_path / "t.log").read_bytes()
    lines = raw.split(b"\n")
    assert raw.count(b"\0") == 0, [line[-40:] for line in lines if b"\0" in line][:2]
    assert raw.endswith(b"\n") and len(lines) == 2 * 200 + 1, len(lines)
    framings = collections.Counter()
    for line in lines[:-1]:
        assert line.startswith((b"START ", b"END ")) and len(line) < 8192, line[:20]
        head = tracer._parse_event_head(line.decode("utf-8", "surrogateescape"))
        if head is not None and b" cmd=" in line:
            cmd, framing = head[7], head[9]
            framings[framing] += 1
            assert framing in ("cut", "whole") and _FRAMED.fullmatch(cmd), (framing, line[-40:])
            assert framing == "cut" or pool_escapes.words(cmd, framing) == ["/bin/true", "xyz"], line[-40:]
    assert framings["cut"] and framings["whole"], framings


def test_a_cmdline_the_hook_could_not_open_says_unread(tmp_path, hook):
    env = {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(tmp_path / "t.log"), "BST_TRACE_ELEMENT": "e.bst"}
    subprocess.run([_program(tmp_path, READS_REFUSED)], env=env, check=True)
    [end] = _records(tmp_path / "t.log", "END ")
    assert tracer._parse_event_head(end)[7:] == ("", None, "unread"), end
    assert pool_escapes.width("", "unread") is None and pool_escapes.words("", "unread") == []


def test_one_descriptor_left_is_enough_for_a_whole_record(tmp_path, hook):
    """`ulimit -n 32` and all but one taken: the log is opened once the line is composed, not beside it."""
    fill = _program(tmp_path, FDFILL)
    env = {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(tmp_path / "t.log"), "BST_TRACE_ELEMENT": "e.bst"}
    subprocess.run(["sh", "-c", f"ulimit -n 32; exec {fill}"], env=env, check=True)
    [end] = _records(tmp_path / "t.log", "END ")
    assert tracer._parse_event_head(end)[7:] == (str(fill), None, "whole"), end


#: A filter that answers EMFILE to an `openat` for reading alone.
READS_REFUSED = """#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
int main(void) {
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_openat, 0, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args[2])),
        BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, O_WRONLY, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EMFILE),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog all = {6, f};
    return prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &all);
}
"""
FDFILL = "#include <fcntl.h>\n#include <unistd.h>\nint main(void){int l=-1,f;while((f=open(\"/dev/null\",0))>=0)l=f;close(l);return 0;}\n"
THREAD = """#include <pthread.h>
#include <stdlib.h>
static void *run(void *a) { (void)a; exit(0); }
int main(int c, char **v) {
    pthread_attr_t at; pthread_t t;
    pthread_attr_init(&at);
    if (pthread_attr_setstacksize(&at, strtoul(v[1], 0, 0))) return 3;
    pthread_create(&t, &at, run, 0); pthread_join(t, 0); return 1;
}
"""


def test_the_end_record_runs_on_the_thread_stack_it_did_before(tmp_path, hook):
    """A thread that calls `exit` runs the END record on its own stack: framing argv must not deepen it."""
    thread = _program(tmp_path, THREAD)
    env = {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(tmp_path / "t.log"), "BST_TRACE_ELEMENT": "e.bst"}
    done = subprocess.run([thread, str(STACK)], env=env, capture_output=True)
    assert done.returncode == 0 and _records(tmp_path / "t.log", "END "), done


def _relayed(tmp_path, hook, helper, make44, flags, mode="ceiling", top="make -j8", style="fd"):  # noqa: F811
    """`TOP` whose recipe runs `$(MAKE) FLAGS -f Inner.mk` (12 tools), traced: `(log, ledger, tools at once)`."""
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, jobs=12)
    (work / "Inner.mk").write_text((work / "Makefile").read_text())
    (work / "Makefile").write_text(f"all:\n\t+$(MAKE) {flags} -f Inner.mk\n")
    fd, auth, fds = _pool(tmp_path, style)
    env = _env(tmp_path, helper, make44, auth, mode)
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT="relayed.bst")
    proc = subprocess.run(["sh", "-c", top], cwd=work, env=env, pass_fds=fds, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    widths = tmp_path / "widths.log"
    widths.write_text(re.sub(r" ([+-])\d+$", r" \g<1>1", widths.read_text(), flags=re.M))  # one tool, one slot
    return tmp_path / "plane2.log", tmp_path / "ledger.jsonl", jobserver_peak.peak(widths)[0]


def _unframed(log):
    """The same capture as a hook before UX-1554 wrote it: no `argv=`, words joined by spaces."""
    out = log.with_name("unframed.log")
    lines = log.read_text().splitlines(keepends=True)
    hit = re.compile(r" argv=(whole|cut|unread) cmd=(.*)$")
    out.write_text("".join(hit.sub(lambda m: " cmd=" + pool_escapes.display(m[2], m[1]), line) for line in lines))
    return out


@pytest.mark.parametrize(
    "flags, width, style", [(SPACED, 8, "fd"), (LONG, 4, "fd"), (CUT, 2, "fifo")], ids=["spaced", "4 KB", "9 KB cut"]
)
def test_a_relayed_make_is_no_escape_whatever_its_argv_holds(tmp_path, hook, helper, make44, flags, width, style):  # noqa: F811
    """The breaker's fd pool; the 9 KB case on a FIFO, where a make that widened would run 4 under `-j2`."""
    log, ledger, tools = _relayed(tmp_path, hook, helper, make44, flags, style=style)
    escapes = tracer.read_jobserver_escapes(str(log), str(ledger)), tracer.read_jobserver_escapes(str(log))
    assert escapes == ({}, {}), escapes
    assert tools <= min(width, 4), tools


def test_an_older_capture_of_a_relayed_make_is_no_escape_by_its_words(tmp_path, hook, helper, make44):  # noqa: F811
    """Unframed, the make on the relay's pipe reads `-j8`; on that pipe its width is the relay's."""
    log, ledger, _ = _relayed(tmp_path, hook, helper, make44, SPACED)
    assert tracer.read_jobserver_escapes(str(_unframed(log)), str(ledger)) == {}


def test_a_make_that_keeps_the_pool_is_no_escape_and_an_unframed_read_says_so(tmp_path, hook, helper, make44):  # noqa: F811
    """No relay (`off`, no outer `-j`): framed, `NINJAFLAGS='-v -j8'` is one word; unframed, the old reading, labelled."""
    log, ledger, _ = _relayed(tmp_path, hook, helper, make44, SPACED, mode="off", top="make", style="fifo")
    assert tracer.read_jobserver_escapes(str(log), str(ledger)) == {}
    [row] = tracer.read_jobserver_escapes(str(_unframed(log)), str(ledger))["relayed.bst"]
    assert (row["width"], row["argv"]) == (8, "unframed"), row
    assert "width 8, argv read space-split" in findings._escape_line("relayed.bst", row)


def _fold(rows, ledger=()):
    """`ledger`: relay rows, bound by `(inv, pid, start)` to the START of that pid, whose `start=` is 100 + pid."""
    fold = pool_escapes.Fold(pool_escapes.relay_bindings(ledger))
    for pid, ppid, cmd, auth, framing in rows:
        fold.start("inv", ("e.bst", pid, ppid, float(pid), cmd, auth, framing, 100 + pid), inv="inv")
    for pid, *_ in rows:
        fold.end("inv", pid, pid + 10.0, 1000)
    return fold.escapes()


def test_a_cut_make_argv_reads_its_width_as_unknown():
    """`make -j8 V0=...` cut or unread: its last `-j` may be past the cut; named only by the pool it minted."""
    cut = "make -j8 " + " ".join(f"V{i}=x" for i in range(9))
    root = (1, 0, "sh -c make", "3,4@1:1", "whole")
    assert _fold([root, (2, 1, cut, "3,4@1:1", "cut")]) == {}
    [row] = _fold([root, (2, 1, cut, "3,4@1:1", "cut"), (3, 2, "cc", "5,6@1:2", "whole")])["e.bst"]
    assert (row["width"], row["argv"], row["width_used_source"]) == (None, "cut", "observed peak"), row


def test_a_make_on_a_relays_pipe_is_never_an_escape_by_its_words():
    root = (1, 0, "sh -c make", "3,4@1:1", None)
    on_relay = (2, 1, "make NINJAFLAGS=-v -j8 -f Inner.mk", "5,6@1:9", None)
    row = {"event": "acquire", "pid": 1, "start": 101, "inv": "inv", "subpool": "1:9", "width": 8}
    assert _fold([root, on_relay], [row]) == {}
    [row] = _fold([root, (2, 1, on_relay[2], "3,4@1:1", None)])["e.bst"]
    assert (row["width"], row["argv"]) == (8, "unframed"), row


def test_an_escape_whose_argv_is_unread_names_no_make():
    """UX-1561, breaker 185c's one row: an unread argv and bga's nested relay read alike, so no make and no `-jN`."""
    root, unread = (
        (1, 0, "sh -c make", "3,4@1:1", "whole"),
        [(2, 1, "", "3,4@1:1", "unread"), (3, 2, "", "6,7", "unread")],
    )
    escapes = _fold([root, *unread])
    assert [(r["cmd"], r["argv"], r["width"], r["foreign_auths"]) for r in escapes["e.bst"]] == [
        ("", "unread", None, ["6,7"])
    ]
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    said = " ".join([found["title"], *found["detail"], found["step"]["text"]])
    assert "make of their own" not in said and "-jN" not in said and "argv the hook could not read" in said, said
    assert "/proc mounted" in found["step"]["text"] and "file descriptors" in found["step"]["text"], found["step"]


def test_mixed_escapes_count_the_makes_apart_from_the_unread():
    """UX-1561: two elements with only an unread row and one with `make -j8` - one make, two unread, in 100 characters."""
    root = (1, 0, "sh -c make", "3,4@1:1", "whole")
    unread = _fold([root, (2, 1, "", "3,4@1:1", "unread"), (3, 2, "", "6,7", "unread")])["e.bst"]
    named = _fold([root, (2, 1, "make -j8", "3,4@1:1", "whole")])["e.bst"]
    [mixed] = findings._pool_escape_finding({"jobserver_escapes": {"a.bst": unread, "b.bst": named, "c.bst": unread}})
    title = mixed["title"]
    assert title.startswith("3 elements left the jobserver pool: 1 for a make of its own") and len(title) <= 100
    assert title.endswith(", 2 with argv unread") and "-jN b.bst" in mixed["step"]["text"], title
    assert "could not read" in mixed["detail"][0] and "`make -j8` (width 8)" in mixed["detail"][1], mixed


def test_a_pool_started_by_no_make_names_its_program_and_no_jn():
    """Breaker, round 189: `python3 setup.py` minting a pool of its own read "a make of their own", step "-jN"."""
    root = (1, 0, "sh -c build", "5,5@1:1", "whole")
    rows = [root, (2, 1, "python3 setup.py", "5,5@1:1", "whole"), (3, 2, "cc", "7,7@1:5", "whole")]
    [found] = findings._pool_escape_finding({"jobserver_escapes": _fold(rows)})
    said = " ".join([found["title"], *found["detail"], found["step"]["text"]])
    assert "make" not in said and "-jN" not in said, said
    assert "started a pool of its own" in found["title"] and "`python3 setup.py`" in found["step"]["text"], found
    rows[1] = (2, 1, "/usr/bin/gmake -C sub", "5,5@1:1", "whole")
    [made] = findings._pool_escape_finding({"jobserver_escapes": _fold(rows)})
    assert "make of" in made["title"] and "-jN" in made["step"]["text"], made


CURL = "curl -H {} https://example.org/a"


@pytest.mark.parametrize("framing", ["whole", None])
def test_the_anonymizer_drops_a_credential_inside_a_framed_word(tmp_path, framing):
    """Framed, `Authorization: Bearer sekrit123` is one word: its pieces are classified, its boundary kept."""
    header = "Authorization:\\x20Bearer\\x20sekrit123" if framing else "Authorization: Bearer sekrit123"
    mark = f" argv={framing}" if framing else ""
    line = f"START pid=1 ts=1.0{mark} cmd={CURL.format(header)}\n"
    counts: collections.Counter = collections.Counter()
    pmap = anonymize.PseudonymMap(str(tmp_path / "map.json"))
    out = anonymize.tokenize_line(line, b"k" * 32, pmap, disclosure.VOCABULARIES["binary"].allowed, counts=counts)
    cmd = out.rstrip("\n").split(" cmd=", 1)[1]
    assert "sekrit123" not in out and counts["F credential"] == 1, out
    assert len(pool_escapes.words(cmd, framing)) == (4 if framing else 6), cmd
