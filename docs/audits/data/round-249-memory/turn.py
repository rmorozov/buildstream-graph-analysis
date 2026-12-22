"""Builds of `length` ticks turn over: each configures for a third, then compiles jobs of `peak` GiB that grow over `grow`.
A build's token goes: ticket first (destroyed), else to the next build. Makes return theirs to the vault, retaken at once."""
import json, os, pathlib, random, sys, tempfile
sys.path.insert(0, os.environ["TREE"])
from tools import jobserver
from tools.jobserver import controller, memory
GB, MB = 1 << 30, 1 << 20
def run(peak=6,grow=60,length=400,B=16,total=118,ceiling=32,ticks=3000,small=0.0,seed=0,frac=1.0):
    r=random.Random(seed); d=pathlib.Path(tempfile.mkdtemp()); f=lambda n:(os.mkfifo(d/n),os.open(d/n,os.O_RDWR|os.O_NONBLOCK))[1]
    v,t=f("v"),f("t"); os.write(v,b"+"*(ceiling-1)); (d/"mi").write_text("MemAvailable: %d kB\n"%(total<<20)); log=open(d/"log","a"); dec=open(d/"dec","a")
    tab,starts={},{}
    def scan(root,st=None):
        if st is not None: st.update(starts)
        return dict(tab)
    memory._proc_table=controller._proc_table=scan
    pc=jobserver.PoolController(v,ceiling,ceiling,str(d/"led"),dict(seed=ceiling-1,trace_log=str(d/"log"),decisions=str(d/"dec"),meminfo=str(d/"mi"),memory="/no",cpu="/no",self_cgroup="/no",patched=True,tickets=t))
    N=[0]; pc.memory_gate.clock=lambda:N[0]/4
    def rd(fd):
        try: return bool(os.read(fd,1))
        except BlockingIOError: return False
    builds=[]; k=1000; jobs=[]; pid=10**5; done=0; jd=0; low=total*GB; ooms=0; over=0; pools=[]; w=0
    for now in range(ticks):
        N[0]=now
        for j in [j for j in jobs if now-j["t"]>=grow]:
            jobs.remove(j); jd+=1; log.write(f"END pid=1 element={j['b']['e']} maxrss_kb={int(j['p']*GB)//1024} cmd=cc1\n")
            if j["tok"]: os.write(v,b"+")
        log.flush()
        for b in [b for b in builds if now>=b["end"] and not any(j["b"] is b for j in jobs)]:
            builds.remove(b); done+=1; starts.pop(b["pid"],None)
            if builds and not rd(t): os.write(v,b"+")     # the scheduler: ticket first, then home
        while len(builds)<B and (not builds or rd(v)):
            k+=1; q=now if now else -r.randint(0,length); b=dict(e=f"e{k}",pid=k,t=q,end=q+int(length*r.uniform(.6,1.4)),p=peak if r.random()<frac else .3); builds.append(b); starts[k]=k
            dec.write(json.dumps(dict(element=b["e"],pid=k,start=k,decision="joined"))+"\n"); log.write(f"END pid=1 element={b['e']} maxrss_kb=30000 cmd=sh\n")
        dec.flush(); log.flush()
        comp=[b for b in builds if now-b["t"]>length/3 and now<b["end"]]
        for b in comp:
            if not any(j["b"] is b and not j["tok"] for j in jobs): pid+=1; jobs.append(dict(b=b,t=now,p=b["p"],tok=False,pid=pid))
        while comp and rd(v): pid+=1; jobs.append(dict(b=r.choice(comp),t=now,p=0,tok=True,pid=pid)); jobs[-1]["p"]=jobs[-1]["b"]["p"]
        tab.clear()
        for b in builds: tab[b["pid"]]=(1,0); tab[5*10**6+b["pid"]]=(b["pid"],30*MB)
        for j in jobs: tab[j["pid"]]=(j["b"]["pid"],int(min(j["p"],.1+(j["p"]-.1)*(now-j["t"])/grow)*GB)//4096*4096)
        free=total*GB-sum(x[1] for x in tab.values()); low=min(low,free); over+=free<0
        (d/"mi").write_text(f"MemAvailable: {max(free,0)//1024} kB\n"); pools.append(pc.pool)
        row=pc.tick(float(min(ceiling,len(jobs)+len(builds)-len(comp))),0.0,0.0); w+=row["action"]=="withdraw"
    return f"ticks over the memory {over:4} of {ticks}, least free {low/GB:6.1f}, pool mean {sum(pools)/ticks:4.1f} min {min(pools)}, builds {done}, jobs {jd}, withdraws {w}"
if __name__=="__main__":
    T=os.environ["TREE"]
    for a in (dict(peak=2),dict(peak=4),dict(peak=6),dict(peak=6,frac=.3),dict(peak=12,frac=.1),dict(peak=20,frac=.05),dict(peak=5,grow=240,length=1200),dict(peak=1.5,total=28,ceiling=16,B=8),dict(peak=2.8,total=28,ceiling=16,B=8)): print(T,a,run(**a),flush=True)
