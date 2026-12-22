"""The real PoolController (patched, ticket FIFO, memory gate always over until pool 4) against 4 real makes, pool 12, no build ending."""
import os,select,subprocess,time,tempfile,sys,types
sys.path.insert(0,os.environ["TREE"])
from tools.jobserver.controller import PoolController
d=tempfile.mkdtemp(); mf=f"{d}/Makefile"
open(mf,"w").write("T=$(shell seq 400)\nall: $(T)\n$(T):\n\t@sleep 0.$$(( $@ % 4 + 2 ))\n.PHONY: all $(T)\n")
os.mkfifo(f"{d}/v"); os.mkfifo(f"{d}/t"); v=os.open(f"{d}/v",os.O_RDWR|os.O_NONBLOCK); t=os.open(f"{d}/t",os.O_RDWR|os.O_NONBLOCK); os.write(v,b"+"*12)
th=os.open(f"{d}/v",os.O_RDWR)
ms=[subprocess.Popen(["make","-s","-f",mf],env=os.environ|{"MAKEFLAGS":f" -j --jobserver-auth={th},{th}"},pass_fds=(th,),stderr=subprocess.DEVNULL) for _ in range(4)]
time.sleep(1); pc=PoolController(v,13,13,f"{d}/led",dict(cpu="/no",memory="/no",seed=12,patched=True,tickets=t)); pc.memory_gate=types.SimpleNamespace(withhold=lambda p:("rss_over","x"),over=lambda p:p>4,tick_table=None)
t0=time.time(); at=[]
while time.time()-t0<15:
    p=pc.pool; pc.tick(12.5,0.0,float(os.environ.get("PSI","0"))); time.sleep(.25)
    if pc.pool!=p: at.append((round(time.time()-t0,1),pc.pool))
[m.kill() for m in ms]; print(os.environ["TREE"],"pool",pc.pool,"moves",at)
