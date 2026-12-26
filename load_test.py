"""Run against your own server using bounded clock offset samples."""
import asyncio
import sys
import time
from aiohttp import ClientSession


async def run(url):
    async with ClientSession() as client:
        async def clock_bounds():
            # Server timestamp falls between local send and receipt.
            low,high = -float("inf"),float("inf")
            for _ in range(5):
                start = time.time_ns()/1e6
                async with client.get(url+"/api/health") as response:
                    stamp = int(response.headers["X-Server-Time-Ms"])
                    end = time.time_ns()/1e6
                    low = max(low,start-stamp-1)
                    high = min(high,end-stamp)
            return low,high

        before = await clock_bounds()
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
        after = await clock_bounds()
        low,high = max(before[0],after[0]),min(before[1],after[1])
        assert low<=high and min(times)>=low, "Clock changed or inconsistent sample. Rerun."
        lower = max(0,max(times)-high)
        upper = max(times)-low
        print(f"50 clients, {len(times)} live deliveries. Replay contiguous.")
        print(f"Raw max {max(times):.1f} ms. Estimated max range {lower:.1f} to {upper:.1f} ms assuming stable clocks.")
        if upper<1000:
            print("PASS conservative upper estimate under 1 second")
        elif lower>=1000:
            raise SystemExit("FAIL at least one delivery took a second or more")
        else:
            raise SystemExit("INCONCLUSIVE clock uncertainty spans 1 second")


if __name__=="__main__":
    asyncio.run(run(sys.argv[1].rstrip("/") if len(sys.argv)>1 else "http://127.0.0.1:8080"))
