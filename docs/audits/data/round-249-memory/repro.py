import json, os, sys, tempfile, pathlib
sys.path.insert(0, os.environ.get("TREE", "/home/user/buildstream-graph-analysis"))
from tools import jobserver
GB=1<<30; MB=1<<20; PAGE=os.sysconf("SC_PAGE_SIZE")
class World:
    """Real PoolController, real FIFOs, scripted /proc, meminfo, decisions, END lines."""
    def __init__(s, ceiling=32, pool=None, avail=118*GB, patched=True, tickets=True):
        s.d=pathlib.Path(tempfile.mkdtemp()); s.proc=s.d/"proc"; s.proc.mkdir()
        s.dec=s.d/"dec.jsonl"; s.dec.write_text(""); s.log=s.d/"trace.log"; s.log.write_text("")
        s.mem=s.d/"meminfo"; s.avail=avail; s.ledger=str(s.d/"ledger.jsonl"); s.roots={}
        s.seed=ceiling-1 if pool is None else pool
        (s.d/"f").mkdir(); _p,s.fd,_=jobserver.open_jobserver(ceiling,str(s.d/"f"),seed=s.seed)
        paths=dict(seed=s.seed,trace_log=str(s.log),decisions=str(s.dec),meminfo=str(s.mem),proc_root=str(s.proc),
            memory=str(s.d/"no"),self_cgroup=str(s.d/"no"),patched=patched)
        s.tk=None
        if patched and tickets:
            os.mkfifo(s.d/"t"); s.tk=os.open(s.d/"t",os.O_RDWR|os.O_NONBLOCK); paths["tickets"]=s.tk
        s.setmem(); s.pc=jobserver.PoolController(s.fd,ceiling,capacity=ceiling,ledger_path=s.ledger,psi_paths=paths)
    def setmem(s): s.mem.write_text(f"MemTotal: {124*GB//1024} kB\nMemAvailable: {s.avail//1024} kB\n")
    def stat(s,pid,ppid,rss,start=5):
        (s.proc/str(pid)).mkdir(exist_ok=True)
        (s.proc/str(pid)/"stat").write_text(f"{pid} (cc1) S {ppid} "+"0 "*17+f"{start} 0 {int(rss)//PAGE} 0 0\n")
    def build(s,name,pid,rss,mj=32,start=5,decision="joined"):
        with open(s.dec,"a") as h: h.write(json.dumps(dict(element=name,pid=pid,start=start,decision=decision,max_jobs=mj))+"\n")
        s.stat(pid,1,PAGE,start); s.job(pid,rss)
    def job(s,pid,rss,k=1): s.stat(pid+k,pid,rss)
    def end(s,name,peak):
        with open(s.log,"a") as h: h.write(f"END pid=7 ppid=1 ts=1.0 element={name} utime=0.1 stime=0.0 maxrss_kb={int(peak)//1024} cmd=cc1 x.c\n")
    def drain(s,n): return len(os.read(s.fd,n))
    def tick(s,busy=None,mem=0.0): return s.pc.tick(busy_cores=busy if busy is not None else 31.5,psi_some10=0.0,psi_mem10=mem)

def show(t,*a): print(f"{t:38}",*a)
# A UX-2610
w=World(8,7,int(11.5*GB))
for i in range(8): w.build(f"e{i}.bst",100+10*i,GB//16); w.end(f"e{i}.bst",GB)
show("A 2610 pool 7 8 live 12G", w.pc.memory_gate.withhold(7), w.pc.memory_gate.over(7))
# D one link
w=World(32,31)
for i in range(16): w.build(f"e{i}.bst",100+10*i,GB); w.end(f"e{i}.bst",GB)
w.end("e0.bst",6*GB); g=w.pc.memory_gate
def fits(unread): return max((p for p in range(32) if g.over(p) in (False,)+(() if unread else ("unread",))),default=None)
show("D 6G link + 15x1G: held, unread fit", fits(False), fits(True))
# B ticket: scheduler holds every token
w=World(32,31,GB//2); w.drain(31)
for i in range(16): w.build(f"e{i}.bst",100+10*i,GB); w.end(f"e{i}.bst",GB)
r=[w.tick() for _ in range(8)]; show("B over, vault empty", w.pc.pool, {(x['action'],x['cause']) for x in r}, "ticket posted", jobserver._io._count_tokens(w.tk))
# C unsettled first run
w=World(32,31,2*GB)
for i in range(16): w.build(f"e{i}.bst",100+10*i,GB); w.end(f"e{i}.bst",GB)
w.job(100,30*GB); show("C live 30G, 2G free, unfinished", "over", w.pc.memory_gate.over(31), w.pc.memory_gate._unsettled)
# E regrow: pool shrank to 10; ample memory; one of 16 elements has a job above its finished peak
w=World(32,10); w.drain(10)
for i in range(16): w.build(f"e{i}.bst",100+10*i,30*MB); w.end(f"e{i}.bst",30*MB)
w.job(100,40*MB); w.pc.memory_gate.clock=lambda:0; w.pc.memory_gate.over(31); r=[]
for k in range(1200): w.pc.memory_gate.clock=lambda k=k:k/4; n=jobserver._io._count_tokens(w.fd); n and w.drain(n); r.append(w.tick(busy=20.0))
import collections
show("E regrow, 118G free, 40M live>30M", w.pc.pool, collections.Counter((x['action'],x['cause']) for x in r))
# F pid reuse
w=World(32,31)
w.build("link.bst",100,GB,start=5); w.end("link.bst",40*GB); w.build("now.bst",300,GB); w.end("now.bst",GB)
w.stat(100,1,PAGE,start=999)  # pid 100 now someone else
show("F stale pid of a 40G element", w.pc.memory_gate.over(31), w.pc.memory_gate.withhold(5))
# G one 2.8 GiB compile over, 28 GiB, tokens unread before the wide phase
w=World(16,15,28*GB); w.drain(1); w.build("e0.bst",100,50*MB); w.end("e0.bst",int(2.8*GB)); [w.tick(busy=15.5) for _ in range(20)]
show("G one 2.8G ended, 28G, 14 unread", w.pc.pool)
