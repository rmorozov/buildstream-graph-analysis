"""UX-3293: the opened files' reader cuts a known sandbox's lines without a regex, and holds no spelling of an alias."""

import random
import tracemalloc

from tools import bst_native_build_tracer as tracer


class Counted:
    """The head's expression, and how often it was asked."""

    def __init__(self, expression):
        self.expression, self.asked = expression, 0

    def match(self, line):
        self.asked += 1
        return self.expression.match(line)


class Forgets(dict):
    """A reader's known sandboxes, never remembered: every line takes the general reading."""

    def __setitem__(self, key, value):
        pass


def every_image(reader, lines):
    """`lines`, each START and END read whole first, so none is passed over unread."""
    for line in lines:
        if line.startswith(("START ", "END ")):
            reader._image(line)
        yield line


def read(log, forget=False):
    reader, lines = tracer.OpensReader(), iter(log.splitlines(keepends=True))
    if forget:
        reader._boxes, lines = Forgets(), every_image(reader, lines)
    for _line in reader.divert(lines):
        pass
    running = {key: set(box[1]) for key, box in reader._images.items()}
    cuts = (reader.cut_blocks, reader.unnamed_cuts, reader.sandboxes)
    return (
        running,
        cuts,
        {
            element: {**entry, "paths": set(entry["paths"]), **{key: dict(entry[key]) for key in tracer._BY_PID}}
            for element, entry in reader.finish().items()
        },
    )


def test_a_known_sandbox_is_read_without_the_expression(monkeypatch):
    counted = Counted(tracer._IMAGE_RE)
    monkeypatch.setattr(tracer, "_IMAGE_RE", counted)
    lines = []
    for pid in range(2, 1002):
        head = f"pid={pid} ppid=1 ts={pid}.0 element=e{pid % 3}.bst inv=i{pid % 3}"
        for tail in ("argv=whole", "src=spine"):
            lines.append(f"START {head} start={pid} {tail} cmd=/usr/bin/cc -c a.c\n")
            lines.append(f"END {head} utime=0.1 stime=0.0 start={pid} {tail} cmd=/usr/bin/cc -c a.c\n")
    read("".join(lines))
    assert counted.asked == 3, "one line a sandbox"


#: Heads the writers never put together, each a word the fast cut must not read past.
ODD = [
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i} start={n} argv=whole cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i} start={n} exit=signal:9 src=spine cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i} start={n} exit=0 src=spine cmd={c}",
    "{kind} pid={pid} element={e} inv={i} start={n} cmd={c}",
    "{kind} pid={pid} ppid=1 element={e} inv={i} start={n} cmd={c}",
    "{kind} pid={pid} ppid=1 zz element={e} inv={i} start={n} cmd={c}",
    "{kind} pid={pid} ts={t}.0 ppid=1 element={e} inv={i} start={n} cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 extra=1 element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i}",
    "{kind} pid={pid} ppid=1\t ts={t}.0 element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid=1 ts=1.\x0b0 element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0\xa0element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid= ts={t}.0 element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid=1 ts= element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i}\tstart={n} cmd={c}",
    "{kind} pid={pid}x ppid=1 ts={t}.0 element={e} inv={i} cmd={c}",
    "{kind} pid= ppid=1 ts={t}.0 element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i} argv=whole cmd=sh -c x element=f.bst inv=j start=9 cmd=y",
    "{kind} pid={pid} ppid=1 ts={t}.0 inv={i} element={e} cmd={c}",
    "{kind} pid={pid}  ppid=1 ts={t}.0 element={e} inv={i} cmd={c}",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i} start={n} cmd={c} src=spine",
    "{kind} pid={pid} ppid=1 ts={t}.0 element={e} inv={i} start={n} cmd={c}\r",
]


def test_the_fast_cut_agrees_with_the_expression_on_odd_heads():
    ended = 0
    for seed in range(400):
        rng, lines = random.Random(seed), []
        for _ in range(60):
            shape = ODD[0] if rng.random() < 0.5 else rng.choice(ODD)
            e, i = rng.choice([("a.bst", "1"), ("a.bst", "2"), ("b.bst", "1"), ("é.bst", "none")])
            pid = rng.randrange(2, 9)
            words = {
                "pid": pid,
                "e": e,
                "i": i,
                "n": rng.randrange(3),
                "t": len(lines),
                "c": rng.choice(["ld", "/usr/bin/cc x", ""]),
            }
            lines.append(shape.format(kind=rng.choice(["START", "END"]), **words) + "\n")
            if rng.random() < 0.4:
                opens = f"OPENS pid={pid} element={e} inv={i} unique=1 dropped={rng.randrange(3)} part=0 relative=0"
                lines.append(f"{opens} dirfd=0 img={rng.randrange(3):x} stdio=1\n/usr/lib/lib{rng.randrange(4)}.a\n")
        log = "".join(lines)
        fast = read(log)
        assert fast == read(log, forget=True), seed
        ended += sum(map(len, fast[0].values()))
    assert ended > 1000


def test_a_number_past_64_bits_costs_no_report(tmp_path):
    """A garbled line is one odd process, never an exception that takes the capture's report."""
    huge, line = str(1 << 64), "element=a.bst inv=1"
    log = [
        f"START pid={huge} ppid=1 ts=1.0 {line} argv=whole cmd=cc\n",
        f"OPENS pid={huge} {line} unique=1 dropped={huge} part=0 relative=0 dirfd=0 img={'f' * 40} stdio=1\n/a\n",
        f"START pid={'9' * 4400} ppid=1 ts=1.0 {line} argv=whole cmd=cc\n",
        f"START pid=2 ppid=1 ts=1.0 {line} argv=whole cmd=cc\n",
        f"OPENS pid=2 {line} unique=1 dropped=1 part=0 relative=0 dirfd=0 img=1 stdio=1\n/b\n",
    ]
    (tmp_path / "plane2.log").write_text("".join(log))
    captured = tracer.load_and_summarize(str(tmp_path / "plane2.log"))["opens_captured"]["a.bst"]
    assert (captured["paths"], captured["processes"]) == (2, 2)


def test_a_file_is_found_by_every_tail_of_its_path():
    for seed in range(3000):
        rng = random.Random(seed)

        def some(most, rng=rng):
            return {
                "".join("/" + rng.choice("abc") for _ in range(rng.randrange(1, 6))) for _ in range(rng.randrange(most))
            }

        staged, opened = some(8), some(8)
        opened -= staged
        spelled = {tail for tail in tracer._tails(staged) if tail.count("/") > 1}
        assert tracer._Aliases(staged).among(opened) == spelled & opened, (staged, opened)


def test_the_aliases_of_a_large_dependency_cost_few_bytes_a_file():
    files = {f"/usr/lib/python3/dist-packages/pkg{n % 700}/part{n}/module{n}.py" for n in range(100_000)}
    tracemalloc.start()
    try:
        aliases = tracer._Aliases(files)
        held = tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()
    assert held / len(files) < 16
    assert aliases.among({"/part7/module7.py", "/part7/module8.py"}) == {"/part7/module7.py"}


def test_files_of_one_name_are_read_once_for_all_the_paths_asked():
    """A tree of `lib/index.js`: every file ends alike, and so does every path asked of it."""
    aliases = tracer._Aliases({f"/usr/share/node/m{n}/lib/index.js" for n in range(2000)})
    opened = {f"/other/x{n}/lib/index.js" for n in range(1000)} | {"/m7/lib/index.js"}
    reads = [0]

    class Path(str):
        __slots__ = ()

        def endswith(self, *args):
            reads[0] += 1
            return str.endswith(self, *args)

        def __getitem__(self, at):
            reads[0] += 1
            return str.__getitem__(self, at)

    aliases.files = [Path(path) for path in aliases.files]
    assert aliases.among(opened) == {"/m7/lib/index.js"}
    assert reads[0] <= 10 * len(aliases.files)
