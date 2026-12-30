"""UX-3748: properties of the native log's readers over generated logs, whole and damaged.

A write cut short leaves a prefix, and the next append runs on from it. The log is kept here as the
writes it was made of, so what is left of a damaged one is known without the reader under test.
"""

import contextlib
import io
import itertools
import random
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Optional

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tools import bst_native_build_tracer as tracer

PROFILE = settings(
    derandomize=True,
    database=None,
    max_examples=20,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

ELEMENTS = ["a.bst", "lib-c.bst", "junction.bst:a.bst"]
#: Words like the log's own, whitespace, an escape, and characters of several bytes that a cut may fall inside.
WORDS = ["cc", "-c", "/src/x.c", "START", "END", "OPENS", "pid=7", "cmd=x", "a b", "a\\b", "'q'", "", "é\u2028"]
#: ... and a whole head of one, which the spine writes as it is.
WORDS.append("END pid=7 ppid=1 ts=1.000000000 element=x.bst inv=1 cmd=x")
PATHS = ["/usr/include/errno.h", "/usr/include", "/lib/libé.so", "/w/a b", "/w/START", "/w/x pid=3 y", "/e"]


@dataclass(eq=False)
class Life:
    """One process: every START its execs wrote, and its END unless it was killed."""

    inv: int
    element: str
    pid: int
    start: int
    spine: bool
    starts: list = field(default_factory=list)
    end: Optional[float] = None


@dataclass(eq=False)
class Write:
    """One append, and how many of its bytes landed."""

    kind: str
    life: Life
    said: tuple  # a START's or an END's argv, a block's paths
    ts: float
    data: bytes
    landed: int

    @property
    def whole(self):
        return self.landed == len(self.data)

    @property
    def left(self):
        return self.data[: self.landed]


def _framed(argv):
    """`cmd=` as `hook.c`'s `frame_argv` writes it."""
    return " ".join("".join(f"\\x{ord(c):02x}" if c <= " " or c in "\\\x7f" else c for c in word) for word in argv)


def _write(kind, life, said, ts):
    who = f"element={life.element} inv={life.inv}"
    if kind == "OPENS":
        head = f"OPENS pid={life.pid} {who} unique={len(said)} dropped=0 part=0 relative=0 dirfd=0"
        text = f"{head} img={life.start:016x} stdio=1\n" + "".join(f"{path}\n" for path in said)
    else:
        used = " utime=0.250000 stime=0.250000 maxrss_kb=9" if kind == "END" else ""
        head = f"{kind} pid={life.pid} ppid=1 ts={ts:.9f} {who}{used}"
        tail = f"src=spine cmd={' '.join(said)}" if life.spine else f"start={life.start} argv=whole cmd={_framed(said)}"
        text = f"{head} {tail}\n"
    data = text.encode()
    return Write(kind, life, tuple(said), ts, data, len(data))


ARGV = st.lists(st.sampled_from(WORDS), max_size=3).map(lambda words: ["/usr/bin/cc", *words])
BLOCK = st.lists(st.sampled_from(PATHS), max_size=3, unique=True)


@st.composite
def _pid_writes(draw, inv, element, pid):
    """The writes of the processes that had one pid of one sandbox, in order."""
    # the spine says no start time, so a pid it saw twice cannot be told apart (UX-133)
    spine = draw(st.booleans()) and draw(st.booleans())
    out = []
    for nth in range(1 if spine else draw(st.integers(1, 3))):
        life, argv = Life(inv, element, pid, 100 * pid + nth, spine), []
        for _image in range(draw(st.integers(1, 2))):
            argv = draw(ARGV)
            out.append(("START", life, argv))
            if not spine and draw(st.booleans()):
                out.append(("OPENS", life, draw(BLOCK)))
        if draw(st.booleans()):
            out.append(("END", life, argv))
    return out


@st.composite
def logs(draw):
    """A log of several sandboxes at once; only one pid's own writes are in order."""
    queues = []
    for inv in range(1, draw(st.integers(1, 3)) + 1):
        element = draw(st.sampled_from(ELEMENTS))
        queues += [draw(_pid_writes(inv, element, pid)) for pid in range(2, draw(st.integers(3, 4)))]
    # one whose paths no other opens, so what is lost of them shows; half of the time its block ends the log
    alone = Life(9, "alone.bst", 2, 900, False)
    queues.append([("START", alone, ["cc"]), ("OPENS", alone, ["/alone/1", "/alone/2"])])
    order = draw(st.permutations([i for i, queue in enumerate(queues) for _ in queue]))
    if draw(st.booleans()):
        order.sort(key=lambda i: i == len(queues) - 1)
    writes = []
    for at, i in enumerate(order):
        kind, life, said = queues[i].pop(0)
        writes.append(_write(kind, life, said, at + 0.125))
        if kind == "START":
            life.starts.append(at + 0.125)
        elif kind == "END":
            life.end = at + 0.125
    return writes


def _reads_as_argv(write):
    """A START or END cut where the next record reads as its argv (UX-4441): where a word of its `cmd=` may start,

    or inside the element of a head the command quotes."""
    _, said, argv = write.left.decode(errors="ignore").partition(" cmd=")
    return write.kind != "OPENS" and bool(said) and re.search(r"[ '\\]$| element=\S*$", argv) is not None


def _damaged(writes, seed):
    """`writes` again and again, each time some of them cut short: anywhere, in the first fields, between two lines.

    Drawing a log costs several times what reading it does, so each one drawn is damaged several times."""
    rnd = random.Random(seed)
    for _ in range(12):
        out = list(writes)
        for at in {rnd.choice([len(out) - 1, rnd.randrange(len(out))]) for _ in range(rnd.randint(1, 4))}:
            size = len(out[at].data)
            line = out[at].data.rfind(b"\n", 0, size - 1) + 1 or size - 1  # else short of its newline alone
            out[at] = replace(out[at], landed=rnd.choice([line, size - 1, rnd.randint(1, 40), rnd.randrange(1, size)]))
        yield out


def _is_exact(writes):
    """Whether what is left says what was lost: no cut runs on into another, and none reads as argv."""
    beside = any(not (a.whole or b.whole) for a, b in zip(writes, writes[1:]))
    return not beside and not any(not write.whole and _reads_as_argv(write) for write in writes)


def _handle(writes):
    log = b"".join(write.left for write in writes)
    return io.TextIOWrapper(io.BytesIO(log), encoding="utf-8", errors="ignore")


def _processes(writes):
    """What the whole STARTs and ENDs say: `(process, argv, images)`, and how many ENDs have no START."""
    heard = [write for write in writes if write.whole and write.kind != "OPENS"]
    out, unmatched = Counter(), 0
    for life in {write.life: None for write in heard}:
        own = [write for write in heard if write.life is life]
        starts, end = [w for w in own if w.kind == "START"], next((w.ts for w in own if w.kind == "END"), None)
        if not starts:
            unmatched += 1
            continue
        after = heard[heard.index(own[-1]) + 1 :]
        reused = any(w.kind == "START" and (w.life.inv, w.life.pid) == (life.inv, life.pid) for w in after)
        # UX-4440: without an END, and the pid not used again, each image is read as a process of its own
        for images in [starts] if end or reused else [[start] for start in starts]:
            who = (str(life.inv), life.element, life.pid, images[0].ts, end)
            out[who, " ".join(images[-1].said), len(images)] += 1
    return out, unmatched


def _who(record):
    return tuple(record[key] for key in ("invocation", "element", "pid", "start_ts", "end_ts"))


def _records(writes):
    counts = {}
    records = list(tracer.stream_records(tracer.stream_trace_events(_handle(writes), counts=counts), counts))
    return records, counts


def _paths(writes, whole_log):
    """Each element's paths, as the build opened them or as whole lines of them landed."""
    out = {}
    for write in writes:
        lines = len(write.said) if whole_log else write.left.count(b"\n") - 1
        if write.kind == "OPENS" and lines >= 0:
            out.setdefault(write.life.element, set()).update(write.said[:lines])
    return out


def _check(writes):
    """The readers' whole answer against the model's; the cuts are ones `_is_exact` allows."""
    records, counts = _records(writes)
    processes, unmatched = _processes(writes)
    assert Counter((_who(r), r["cmd"], r["exec_chain"]) for r in records) == processes
    cut = [write for write in writes if not write.whole]
    blocks = sum(write.kind == "OPENS" for write in cut)
    assert counts["unreadable"] == len(cut) - blocks
    assert counts["unmatched"] + counts["fork_only"] == unmatched

    reader = tracer.read_opens(_handle(writes))
    assert reader.cut_blocks == blocks
    anyones, read = reader.unnamed_cuts, reader.finish()
    opened, landed = _paths(writes, True), _paths(writes, False)
    for element in opened.keys() | read.keys():
        got = set(read[element]["paths"]) if element in read else set()
        assert got == landed.get(element, set()), element
        assert got == opened[element] or anyones or read[element]["cut"], f"{element} is short and nothing says so"
    quoted = any(WORDS[-1] in write.said and write.life.spine for write in writes)  # may be a cut: no set is trusted
    assert cut or quoted or not (anyones or any(entry["cut"] for entry in read.values()))


def _check_nothing_is_invented(writes):
    records, counts = _records(writes)
    lives = {write.life for write in writes}
    real = {(str(x.inv), x.element, x.pid, ts, end) for x in lives for ts in x.starts for end in (x.end, None)}
    assert {_who(record) for record in records} <= real
    assert counts["unreadable"] <= sum(not write.whole for write in writes)
    opened, reader = _paths(writes, True), tracer.read_opens(_handle(writes))
    tiny = not writes[-1].whole and writes[-2].landed <= 6  # two cuts too short to be named end the log (UX-4441)
    unsaid = tiny or any(map(_reads_as_argv, writes)) or not any(b"\n" in write.left for write in writes)
    unsure, read = reader.unnamed_cuts or unsaid, reader.finish()
    for element in opened.keys() | read.keys():
        got = set(read[element]["paths"]) if element in read else set()
        assert got <= opened.get(element, set()), element
        assert got == opened[element] or unsure or read[element]["cut"], f"{element} is short and nothing says so"


SEED = st.integers(0, 2**32)


@PROFILE
@given(writes=logs())
def test_a_whole_log_gives_back_what_it_was_made_from(writes):
    _check(writes)


@settings(PROFILE, max_examples=60)
@given(writes=logs(), seed=SEED)
def test_a_damaged_log_loses_the_cut_writes_and_counts_each(writes, seed):
    for left in filter(_is_exact, _damaged(writes, seed)):
        _check(left)


@PROFILE
@given(writes=logs(), seed=SEED)
def test_no_damage_invents_a_process_or_a_path(writes, seed):
    """Any cuts, one after another and in the argv too: a process's start and end are one process's own."""
    for left in _damaged(writes, seed):
        _check_nothing_is_invented(left)


@PROFILE
@given(writes=logs(), seed=SEED)
def test_the_shards_of_a_damaged_log_add_up_to_one_pass(tmp_path, writes, seed):
    log = tmp_path / "trace.log"
    for left in itertools.islice(_damaged(writes, seed), 3):
        log.write_bytes(b"".join(write.left for write in left))
        records, counts = _records(left)
        for shards in (1, 3):
            parts = [tracer.shard_records(str(log), shard, shards) for shard in range(shards)]
            assert sum(len(part[0]) for part in parts) == len(records), shards
            assert {key: sum(part[2][key] for part in parts) for key in counts} == counts, shards


#: What a field may turn into, beside random bytes, holes of NULs, and pieces cut out or repeated.
VALUES = [
    b"nan",
    b"inf",
    b"-1",
    b"",
    b"1_0",
    b"0x1",
    b"1e300",
    b"9" * 30,
    b"9" * 5000,
    "\u0663".encode(),
    b"\n",
    b"\xff",
]
FIELDS = [b" unique=", b" start=", b" pid=", b" ts=", b" utime=", b" maxrss_kb=", b" dropped=", b" img="]


def _garbled(rnd, log):
    """`log` with its bytes changed: a piece out, a hole, noise, a piece again; half of the time a field's value."""
    log = bytearray(log)
    for _ in range(rnd.randint(1, 6)):
        at, size = rnd.randrange(len(log)), rnd.choice([1, 3, 20, 200])
        kind = rnd.randrange(8)
        if kind == 0:
            del log[at : at + size]
        elif kind == 1:
            log[at : at + size] = bytes(len(log[at : at + size]))
        elif kind == 2:
            log[at:at] = rnd.randbytes(size)
        elif kind == 3:
            log[at:at] = log[rnd.randrange(len(log)) :][:size]
        else:
            name = rnd.choice(FIELDS)
            at = max(log.find(name, at), log.find(name)) + len(name)
            log[at : at + rnd.choice([0, 1, 30])] = rnd.choice(VALUES)
        log = log or bytearray(b"\n")
    return re.sub(rb"( unique=| start=)[^ \n]{19,}", rb"\g<1>7", log)  # UX-4442: a longer one does raise


@PROFILE
@given(writes=logs(), seed=SEED)
def test_no_bytes_end_the_report(tmp_path, writes, seed):
    """A crashed host leaves holes, and a bad disk anything; the report is of what can be read."""
    log, rnd = tmp_path / "trace.log", random.Random(seed)
    for _ in range(6):
        log.write_bytes(_garbled(rnd, b"".join(write.data for write in writes)))
        with contextlib.suppress(tracer.EmptyTraceError):  # nothing of it is a record, and it says so
            assert tracer._format_text(tracer.load_and_summarize(str(log)))
        tracer.read_jobserver_escapes(str(log))
