"""Run against your own server with synchronized clocks."""
import asyncio
import sys
import time
from aiohttp import ClientSession


async def run(url):
    async with ClientSession() as client:
        async def head():
            r = await client.get(url+'/api/matches')
            return (await r.json())["matches"][0]["latest"]["seq"]

        def connect(since):
            return client.ws_connect(url+'/ws?matchId=demo&since='+str(since))

        async def receive(ws):
            while True:
                event = await ws.receive_json(timeout=8)
                if event["type"]=="ball":
                    return event, time.time()*1000-event["ts"]

        start = await head()
        sockets = await asyncio.gather(*(connect(start) for _ in range(50)))
        boundary = await head()
        times = []
        for seq in range(start+1,boundary+6):
            results = await asyncio.gather(*(receive(ws) for ws in sockets))
            assert all(b["seq"]==seq for b,_ in results), "gap or duplicate"
            if seq>boundary:
                times.extend(ms for _,ms in results)
        await asyncio.gather(*(ws.close() for ws in sockets))
        async with connect(boundary) as ws:
            for seq in range(boundary+1,boundary+7):
                b,_ = await receive(ws)
                assert b["seq"]==seq
        print(f"50 clients, {len(times)} live deliveries, max {max(times):.1f} ms. Replay contiguous.")
        assert min(times)>=-5 and max(times)<1000, "check clocks and latency"


if __name__=="__main__":
    asyncio.run(run(sys.argv[1].rstrip("/") if len(sys.argv)>1 else "http://127.0.0.1:8080"))
