"""TCP proxy adding a one-way delay each direction: delay.py LISTEN TARGET MS"""
import asyncio,sys
L,T,D=int(sys.argv[1]),int(sys.argv[2]),float(sys.argv[3])/1000
async def pump(r,w):
    q=asyncio.Queue(); loop=asyncio.get_running_loop()
    async def out():
        while True:
            t,b=await q.get()
            if (d:=t-loop.time())>0: await asyncio.sleep(d)
            if not b:
                try: w.close()
                except Exception: pass
                return
            w.write(b)
            try: await w.drain()
            except Exception: return
    asyncio.create_task(out())
    while True:
        try: b=await r.read(65536)
        except Exception: b=b''
        q.put_nowait((loop.time()+D,b))
        if not b: return
async def h(r,w):
    try: r2,w2=await asyncio.open_connection('127.0.0.1',T)
    except OSError: w.close(); return
    await asyncio.gather(pump(r,w2),pump(r2,w))
async def main():
    async with await asyncio.start_server(h,'127.0.0.1',L) as s: await s.serve_forever()
asyncio.run(main())
