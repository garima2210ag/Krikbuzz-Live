"""Read-only Krikbuzz fan-out check. Requires aiohttp and Python 3.11+."""
import asyncio
import json
import math
import statistics
import sys
import time
import aiohttp

URL = sys.argv[1].rstrip('/') if len(sys.argv)>1 else 'https://krikbuzz-g.duckdns.org'
FANS, BALLS = 50, 10
now = lambda: time.perf_counter_ns()/1e6


async def measure():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as http:
        async def clock():
            bounds = []
            for _ in range(6):
                sent = now()
                async with http.get(URL+'/api/health') as r:
                    got = now()
                    r.raise_for_status()
                    stamp = int(r.headers['X-Server-Time-Ms'])
                    await r.read()
                bounds.append((sent-stamp-1,got-stamp))
            return max(a for a,b in bounds),min(b for a,b in bounds)

        async def head():
            async with http.get(URL+'/api/matches') as r:
                r.raise_for_status()
                return (await r.json())['matches'][0]['latest']['seq']

        def connect(cursor):
            return http.ws_connect(URL+'/ws?matchId=demo&since='+str(cursor))

        async def receive(ws):
            while True:
                message = await ws.receive(timeout=12)
                arrived = now()
                if message.type != aiohttp.WSMsgType.TEXT:
                    raise RuntimeError('Socket closed or non-text frame')
                event = json.loads(message.data)
                if event['type']=='ball':
                    return event,arrived

        initial = await clock()
        start = await head()
        ready = [asyncio.Event() for _ in range(FANS)]
        boundary = None
        records = [{} for _ in ready]

        async def listen(i):
            # No shared read barrier. Start timing arrivals immediately on each socket.
            async with connect(start) as ws:
                ready[i].set()
                expected = start+1
                while True:
                    b,t = await receive(ws)
                    if b['seq'] != expected:
                        raise RuntimeError(f"Client {i+1}: expected {expected}, got {b['seq']}")
                    records[i][expected] = t-b['ts']
                    if boundary is not None and expected>=boundary+BALLS:
                        return
                    expected += 1

        stalls = []
        async def monitor():
            while True:
                t = now()
                await asyncio.sleep(.05)
                stalls.append(now()-t-50)

        async with asyncio.timeout(100), asyncio.TaskGroup() as group:
            readers = [group.create_task(listen(i)) for i in range(FANS)]
            await asyncio.gather(*(flag.wait() for flag in ready))
            watcher = group.create_task(monitor())
            boundary = await head()
            print(f"Connected {FANS} fans. Measuring {BALLS} balls after #{boundary}...",flush=True)
            await asyncio.gather(*readers)
            watcher.cancel()
        final = await clock()
        low,high = max(initial[0],final[0]),min(initial[1],final[1])
        async with connect(boundary+BALLS-5) as ws:
            for expected in range(boundary+BALLS-4,boundary+BALLS+2):
                b,_ = await receive(ws)
                if b['seq']!=expected:
                    raise RuntimeError('Sequence error on reconnect')
        print('Replay contiguous. Worst laptop event-loop delay %.1f ms'%max(stalls,default=0))
        if low>high:
            raise SystemExit('INCONCLUSIVE clock samples inconsistent')
        print('Milliseconds assuming stable server clock. Spread = last receipt minus first.')
        print('Ball      Fastest-mid  Median-mid  Max range          Spread  Definitely >=1s')
        all_times = []
        for seq in range(boundary+1,boundary+BALLS+1):
            times = [row[seq] for row in records]
            all_times.extend(times)
            mid = (low+high)/2
            print(f'{seq:7} {min(times)-mid:12.1f} {statistics.median(times)-mid:11.1f} '
                  f'{max(0,max(times)-high):8.1f}..{max(times)-low:7.1f} '
                  f'{max(times)-min(times):8.1f} {sum(x-high>=1000 for x in times):5}')
        if min(all_times)<low:
            raise SystemExit('INCONCLUSIVE inconsistent server time')
        p95 = sorted(all_times)[math.ceil(.95*len(all_times))-1]
        print(f'{len(all_times)} ordered deliveries. p95 upper bound {p95-low:.1f} ms. '
              f'Max range {max(0,max(all_times)-high):.1f}..{max(all_times)-low:.1f} ms.')
        if max(all_times)-high>=1000:
            raise SystemExit('FAIL at least one delivery >=1s')
        if max(all_times)-low>=1000:
            raise SystemExit('INCONCLUSIVE timing range crosses 1s')
        print('PASS all upper bounds below 1s')


if __name__=='__main__':
    asyncio.run(measure())
