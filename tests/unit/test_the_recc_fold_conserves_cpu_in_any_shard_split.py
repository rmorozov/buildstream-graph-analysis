"""UX-1808: the recc fold's Invariant, walked over 200 seeded worlds and 200 seeded statsd files.

Tree: for any split into N shards and any record order, with a reused pid, a missing recc exec and `inv=none`'s
merge putting a recc and its child in different shards, per element `deps + compile + passthrough + recc +
outside == the family's CPU` and `invocations == m_only + with_compile + neither`; the integers equal the ones
the generator drew, a shell shim named for no compiler included (UX-1982). `start_order`, the tracer's, folds
whole sandboxes in start order to the same answer and keeps no record it will not publish.
Metrics: for any interleave of whole blocks, a torn last line and a cut block glued to the next, `hits + misses`
is the whole counter lines and each torn line is one `unparsed_lines`.
"""

import pickle
import random

import pytest

from tools.native_trace import recc_cost

SEEDS = range(200)
CC1 = "/usr/libexec/gcc/x86_64-linux-gnu/13/cc1"
DRIVERS = ("/usr/bin/gcc", "/usr/bin/cc", "/usr/bin/c++", "/usr/bin/x86_64-linux-gnu-g++-13", "/usr/bin/clang")
LOADER = "/nix/store/x-glibc/lib/ld-linux-x86-64.so.2 --library-path /a:/b --argv0 recc /nix/store/x/bin/recc"
KINDS = ("hit", "local", "link", "dash_e", "cut_deps", "empty", "no_exec", "killed")


class World:
    """Records and the integers the generator drew, per element."""

    def __init__(self, rng: random.Random, odd: bool):
        self.rng, self.odd, self.records, self.truth = rng, odd, [], {}
        self.pid, self.clock = 100, 1.0

    def cpu(self, element):
        """A draw that is also family CPU of `element`."""
        value = self.rng.randrange(1, 500)
        self._entry(element)["family_cpu_us"] += value
        return value

    def _entry(self, element):
        return self.truth.setdefault(element, dict.fromkeys(recc_cost._blank(), 0))

    def add(self, sandbox, element, ppid, cmd, cpu, start, end, pid=None, **extra):
        self.pid += 1
        record = {
            "pid": pid or self.pid, "ppid": ppid, "element": element, "invocation": sandbox, "cmd": cmd,
            "start_ts": start, "end_ts": end, "cpu_us": cpu, "open": end is None, **extra,
        }  # fmt: skip
        self.records.append(record)
        return record["pid"]

    def subtree(self, sandbox, element, parent, start, deps, kind, shim=False):
        """A driver, its cc1 and (for a compile) `as`, under a shell shim when asked; returns the subtree's CPU."""
        total = 0
        if shim:
            cpu = self.cpu(element)
            parent = self.add(
                sandbox, element, parent, "/opt/bin/toolchain_params g++ -c a.cc", cpu, start, start + 0.9
            )
            total += cpu
        cpu = self.cpu(element)
        driver = self.rng.choice(DRIVERS) + " -c a.c" + (" -M" if deps and kind != "e" else "")
        driver = self.add(sandbox, element, parent, driver, cpu, start + 0.01, start + 0.8)
        total += cpu
        proper = f"{CC1} -E -quiet a.c" + (" -M" if kind == "dep" else "") if deps else f"{CC1} -quiet a.c"
        cpu = self.cpu(element)
        extra = {"argv_cut": True} if kind == "cut" else {}
        self.add(sandbox, element, driver, proper, cpu, start + 0.02, start + 0.7, **extra)
        total += cpu
        if not deps:
            cpu = self.cpu(element)
            self.add(sandbox, element, driver, "as --64 -o a.o a.s", cpu, start + 0.71, start + 0.75)
            total += cpu
        return total

    def invocation(self, sandbox, element, kind, outer):
        entry, start, rng = self._entry(element), self.clock, self.rng
        self.clock += 2.0
        cmd = (LOADER if rng.random() < 0.5 else "/usr/bin/recc") + " gcc -c a.c -o a.o"
        shim = self.odd and kind != "no_exec" and rng.random() < 0.4
        if kind == "killed":  # open, ended by its pid's next holder, which is no recc: its child is outside
            recc_cpu = self.cpu(element)
            pid = self.add(sandbox, element, outer, cmd, recc_cpu, start, None, end_bound_ts=start + 1.5)
            entry["recc_cpu_us"] += recc_cpu
            entry["invocations"] += 1
            entry["neither"] += 1
            self.add(sandbox, element, 9, "/bin/sh -c gcc", 5, start + 1.5, start + 1.9, pid=pid)
            cpu = self.cpu(element)
            self.add(sandbox, element, pid, "/usr/bin/gcc -c z.c", cpu, start + 1.6, start + 1.7)
            entry["outside_cpu_us"] += cpu
            return
        if kind == "no_exec":  # the recc exec was never recorded: its child names a pid no record holds
            pid = 7777
        else:
            recc_cpu = self.cpu(element)
            pid = self.add(sandbox, element, outer, cmd, recc_cpu, start, start + 1.9)
            entry["recc_cpu_us"] += recc_cpu
            entry["invocations"] += 1
            entry["blocks_due"] += kind != "empty"
        if kind in ("hit", "local", "cut_deps"):
            deps_kind = "cut" if kind == "cut_deps" else "dep"
            entry["deps_cpu_us"] += self.subtree(sandbox, element, pid, start + 0.1, True, deps_kind, shim)
            entry["deps_runs"] += 1
            if kind == "local":
                cpu = self.subtree(sandbox, element, pid, start + 1.0, False, "c", shim)
                entry["compile_cpu_us"] += cpu
                entry["read_runs"] += cpu > 0
                entry["compile_runs"] += 1
                entry["with_compile"] += 1
            else:
                entry["m_only"] += 1
        elif kind in ("link", "dash_e"):
            entry["passthrough_cpu_us"] += self.subtree(sandbox, element, pid, start + 0.1, kind == "dash_e", "e", shim)
            entry["passthrough"] += 1
            entry["neither"] += 1
        elif kind == "empty":
            entry["neither"] += 1
        else:
            entry["outside_cpu_us"] += self.subtree(sandbox, element, pid, start + 0.1, True, "dep")

    def outside(self, sandbox, element):
        make = self.add(sandbox, element, 2, "/usr/bin/make -j4", 3, self.clock, self.clock + 1)
        cpu, inner = self.cpu(element), self.cpu(element)
        top = self.add(sandbox, element, make, "/usr/bin/gcc -c b.c -M", cpu, self.clock, self.clock + 0.5)
        self.add(sandbox, element, top, f"{CC1} -E -M b.c", inner, self.clock + 0.1, self.clock + 0.4)
        self._entry(element)["outside_cpu_us"] += cpu + inner
        self.clock += 1.5


def _world(seed):
    rng = random.Random(seed)
    world = World(rng, odd=seed % 3 == 0)
    elements = [f"e{n}.bst" for n in range(rng.randrange(1, 4))]
    for number in range(rng.randrange(1, 4)):
        sandbox, element = f"inv{number}", rng.choice(elements)
        outer = world.add(sandbox, element, 2, "/bin/sh -c build", 7, world.clock, world.clock + 99)
        for _ in range(rng.randrange(1, 7)):
            world.invocation(sandbox, element, rng.choice(KINDS), outer)
            if rng.random() < 0.4:
                world.outside(sandbox, element)
    return world


def _cost(records, start_order=False):
    cost = recc_cost.ReccCost(start_order)
    for record in records:
        cost.add(dict(record))
    return cost


def test_a_pid_with_two_recc_records_keeps_the_child_of_the_earlier_start():
    """The spine's record, folded first, starts at the last exec; the hook's, not joined to it, at a script named recc."""
    base = {"element": "e.bst", "invocation": "7", "end_ts": 9.0, "cpu_us": 100}
    records = [
        {**base, "pid": 5, "ppid": 2, "start_ts": 1.0, "exec_ts": 5.0, "cmd": "/usr/bin/recc gcc -c a.c"},
        {**base, "pid": 5, "ppid": 2, "start_ts": 3.0, "cmd": "/bin/sh /x/recc gcc -c a.c"},
        {**base, "pid": 6, "ppid": 5, "start_ts": 4.0, "end_ts": 4.1, "cmd": "dirname /x/recc"},
    ]
    ordered, sharded = _cost(records, start_order=True).stats(), _cost(records).stats()
    assert ordered == sharded and ordered["e.bst"]["passthrough"] == 1


def _split(world, seed):
    """`N` shards: any partition in any order."""
    rng, records = random.Random(seed ^ 0x5EED), list(world.records)
    count = rng.randrange(1, 6)
    shards = [[] for _ in range(count)]
    rng.shuffle(records)
    for record in records:
        shards[rng.randrange(count)].append(record)
    parts = [_cost(shard) for shard in shards]
    rng.shuffle(parts)
    merged = pickle.loads(pickle.dumps(parts[0]))
    for part in parts[1:]:
        merged.absorb(pickle.loads(pickle.dumps(part)))
    return merged


@pytest.mark.parametrize("seed", SEEDS)
def test_any_shard_split_conserves_cpu_and_classes_every_invocation(seed):
    world = _world(seed)
    merged = _split(world, seed)
    stats = merged.stats()
    for element, want in world.truth.items():
        got = stats[element]
        assert recc_cost.invariant_holds(got), (element, got)
        assert {key: got[key] for key in want} == want, (element, got)
    in_order = _cost(sorted(world.records, key=lambda r: r["start_ts"]), start_order=True)
    assert merged.finish() == in_order.finish() and not in_order.odd


@pytest.mark.parametrize("seed", SEEDS)
def test_a_block_is_published_exactly_where_recc_ran(seed):
    world = _world(seed)
    blocks = _split(world, seed).finish()["blocks"]
    assert set(blocks) == {element for element, entry in world.truth.items() if entry["invocations"]}


#: One sandbox's `RECC_METRICS_TAG_*` are one list, written on each line of each block; UX-1972's name a metric.
TAGS = (
    "",
    "",
    ",host=box",
    ",job=recc.action_cache_miss",
    ",host=recc.execute_ci,srv=cas:8980",
    ",x=a|b,y=c,d",
    ",z=x:1|c,a2=q",
)


def _block(rng, tag):
    miss = rng.random() < 0.5
    lines = [
        f"recc.action_cache_{'miss' if miss else 'hit'}{tag}:1|c",
        f"recc.compiler_deps{tag}:{rng.randrange(1, 99)}|ms",
    ]
    if miss:
        lines.append(f"recc.execute_{rng.choice(('local', 'remote'))}_with_action_result{tag}:7|ms")
    lines += [f"recc.download_blobs{tag}:1|ms", f"digest.buildbox_thread_pool_queue_size{tag}:0|g"]
    return [line + "\n" for line in lines]


def _expect(line, want):
    name, _, rest = line.rstrip("\n").rpartition(":")
    name = name.split(",")[0]
    key = {
        "recc.action_cache_hit": "hits",
        "recc.action_cache_miss": "misses",
        "recc.execute_local_with_action_result": "execute_local",
        "recc.execute_remote_with_action_result": "execute_remote",
    }.get(name)
    if key:
        want[key] += 1
    elif name == "recc.compiler_deps":
        want["compiler_deps_ms"] += int(rest.split("|")[0])


@pytest.mark.parametrize("seed", SEEDS)
def test_whole_blocks_interleaved_with_a_torn_and_a_cut_block_count_the_whole_lines(seed):
    rng = random.Random(seed)
    tag = rng.choice(TAGS)
    blocks = [_block(rng, tag) for _ in range(rng.randrange(1, 12))]
    pieces, torn, was_cut, in_tags = [], 0, False, False
    want = dict.fromkeys(("hits", "misses", "execute_local", "execute_remote", "compiler_deps_ms"), 0)
    for number, block in enumerate(blocks):
        text = "".join(block)
        last = number == len(blocks) - 1
        cut = rng.randrange(0, len(text)) if (last or rng.random() < 0.25) and not was_cut else None
        was_cut = cut is not None  # two fragments with no `recc.` between them are one line: a lower bound
        taken = 0  # the length of the whole lines the piece holds, a last one without its newline included
        lost, in_tags = in_tags, False  # a cut past the name's `,` takes the line it is glued to with it (UX-1972)
        for line in block:
            if cut is not None and taken + len(line) - 1 > cut:
                in_tags = bool(tag) and line.index(",") < cut - taken and text[:cut][-4:] != ":1|c"  # a whole one
                break
            if not lost:
                _expect(line, want)
            lost = False
            taken = taken + len(line) if cut is None else min(taken + len(line), cut)
        pieces.append(text if cut is None else text[:cut])
        torn += cut is not None and cut > taken
    got = recc_cost.parse_statsd("".join(pieces).splitlines(True))
    assert {key: got[key] for key in want} == want
    assert got["unparsed_lines"] == torn
    assert got["hits"] + got["misses"] == want["hits"] + want["misses"]
