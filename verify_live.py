"""Krikbuzz smoke test. Creates a disposable fan, one pick and a public chat message."""
import asyncio
import email.utils
import secrets
import sys
import time
from aiohttp import ClientSession, ClientTimeout

ROOT = "https://krikbuzz-g.duckdns.org"
if "--local" in sys.argv:
    ROOT = "http://127.0.0.1:8080"
elif "--live" not in sys.argv:
    sys.exit("Use --local or --live. This creates a fan, a prediction and a public chat message.")

failed = []
def check(label, ok, detail=""):
    print("PASS" if ok else "CHECK", label, detail, flush=True)
    if not ok:
        failed.append(label)

async def main():
    path = "/api/matches/demo/"
    token = None
    async with ClientSession(timeout=ClientTimeout(total=16)) as client:
        async def request(route, data=None):
            headers = {"Authorization":"Bearer "+token} if token else {}
            async with client.request("POST" if data is not None else "GET",ROOT+route,
                                      json=data,headers=headers,allow_redirects=False) as r:
                if r.content_type=="application/json":
                    return r.status, await r.json()
                return r.status, {}
        async def latest():
            _, info = await request("/api/matches")
            return next(m["latest"] for m in info["matches"] if m["id"]=="demo")
        async def post(action,data):
            return await request(path+action,data)

        check("Health",await request("/api/health")== (200,{"status":"ok"}))
        # HTTP Date has one-second resolution. Intersect bounds from timed reads.
        low, high = -1e9, 1e9
        for _ in range(7):
            start = time.time()
            async with client.get(ROOT+"/api/health") as r:
                end = time.time()
                if "Date" in r.headers:
                    stamp = email.utils.parsedate_to_datetime(r.headers["Date"]).timestamp()
                    low,high = max(low,start-stamp-1),min(high,end-stamp)
            await asyncio.sleep(.13)
        if -1e9<low<=high<1e9:
            print(f"INFO Approx laptop minus HTTP clock: {low*1000:.0f} to {high*1000:.0f} ms. No latency adjustment.")
        else:
            print("INFO HTTP clock comparison inconclusive.")
        b = await latest()
        check("Demo match",b["type"]=="ball" and type(b["seq"]) is int)
        since = max(0,b["seq"]-40)
        _,history = await request(path+"balls?since="+str(since))
        rows = history["balls"]
        check("Ordered API replay", bool(rows) and rows[-1]["seq"]>=b["seq"] and
              all(x["seq"]==since+i and x["commentary"] for i,x in enumerate(rows,1)))
        sources = [x.get("commentarySource","unknown") for x in rows]
        print("INFO Recent commentary:",{k:sources.count(k) for k in sorted(set(sources))})
        status,_ = await post("predictions",{})
        check("Anonymous prediction denied",status==401,status)
        cred = dict(email=secrets.token_hex(8)+"@example.invalid",password=secrets.token_hex(16))
        status,user = await request("/api/auth/signup",dict(cred,name="Match check"))
        check("Fan signup", status==200 and user.get("token") and user["user"]["role"]=="fan",status)
        if status!=200: return
        status,login = await request("/api/auth/login",cred)
        token = login.get("token")
        check("Bearer login",token and user["user"]["id"]==login["user"]["id"],status)
        if not token: return
        status,_ = await post("simulate",{})
        check("Fan cannot simulate",status==403,status)

        for q in ("Who is the top scorer?", "Who will win tomorrow?"):
            status,res = await post("ask",dict(question=q))
            answer = res.get("answer","")
            if q.startswith("Who is"):
                seq = res.get("seq",0)
                if not seq:
                    check("Top scorer",False,status)
                    continue
                _,data = await request(path+"balls?since="+str(seq-1))
                state = data["balls"][0]["state"]
                runs = {**(state["first"] or {}).get("scores",{}),**state["scores"]}
                most = max(runs.values())
                names = ", ".join(n for n,v in runs.items() if v==most)
                check("Top scorer vs stored snapshot",answer==f"Top score this game — {names}, {most} runs.",answer)
            else:
                check("Unsupported question refused",status==200 and "stored match data" in answer,answer)

        print("Waiting for a complete prediction window, chat and scoring (up to 4 minutes)...",flush=True)
        # Start at a new innings or the beginning of a non-final over.
        deadline = time.monotonic()+240
        while time.monotonic()<deadline:
            b = await latest()
            if b["innings"]==1 and b["market"] and not b["state"]["done"] and len(b["state"]["current"]) in (1,2,3):
                break
            await asyncio.sleep(1.5)
        else:
            check("Prediction window available",False)
            return
        m = b["market"]
        pick = dict(innings=m["innings"],over=m["over"],bucket="6-10")
        status,_ = await post("predictions",dict(pick,over=b["over"]))
        check("Started over locked",status==409,status)
        status,_ = await post("predictions",pick)
        check("Next over accepted",status==200,status)
        status,_ = await post("predictions",pick)
        check("Duplicate rejected",status==409,status)

        async with client.ws_connect(ROOT+"/ws?matchId=demo&since="+str(b["seq"])) as ws:
            status,msg = await post("chat",dict(text="Good luck to both teams!"))
            check("Friendly chat accepted",status==200,status)
            # Blocked attempts count toward this implementation's 5-in-10s limit.
            results = await asyncio.gather(*(post("chat",dict(text="idiot")) for _ in range(5)))
            codes = sorted(s for s,_ in results)
            check("Blocked attempts and rate limit",codes==[422]*4+[429],codes)
            seen = False
            expected = None
            total = 0
            while time.monotonic()<deadline:
                event = await ws.receive_json(timeout=12)
                if event["type"]=="chat" and event["id"]==msg.get("id"):
                    seen = True
                if event["type"]=="ball":
                    if (event["game"],event["innings"])!=(m["game"],m["innings"]):
                        break
                    if event["over"]==m["over"]:
                        total += event["runs"]
                    if event["over"]==m["over"] and event["complete"]:
                        check("Over total from deliveries",total==event["overRuns"],total)
                        expected = 10 if 6<=total<=10 else 3
                    elif event["state"]["done"]:
                        break
                if event["type"]=="leaderboard" and expected is not None:
                    break
            if status==200:
                check("Chat delivered over WebSocket",seen)
            else:
                print("SKIP Chat delivery because POST failed")
            if expected is None:
                print("INCONCLUSIVE Over unfinished. No leaderboard score verified.")
                failed.append("Scoring inconclusive")
            else:
                _,result = await request(path+"leaderboard")
                def points(rows):
                    return next((r["points"] for r in rows if r["userId"]==user["user"]["id"]),None)
                check("Live and REST leaderboard",points(event.get("leaderboard",[]))==expected==points(result["leaderboard"]),f"expected {expected}")
if __name__=="__main__":
    asyncio.run(main())
    print("Review: "+", ".join(failed) if failed else "All smoke checks passed.")
    sys.exit(bool(failed))
