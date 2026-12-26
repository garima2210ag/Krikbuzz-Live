import os
import unittest
from unittest.mock import AsyncMock, patch
from aiohttp.test_utils import TestServer, TestClient

os.environ.update(DB_PATH=":memory:",INTERVAL="3600",AI_KEY="")
import server
import cricket


class Cricket(unittest.TestCase):
    def test_extras_and_rate(self):
        s = cricket.start()
        for seq,v in enumerate(["Wd","Nb",4,1,0,"W",2,6],1):
            b = cricket.deliver(s,seq,v)
            s = b["state"]
        self.assertEqual((s["runs"],s["wickets"],s["overs"],s["rate"]),(15,1,"1.0",15))
        self.assertEqual(b["overRuns"],15)
        self.assertEqual(sum(s["scores"].values()),13)

    def test_points(self):
        self.assertEqual([cricket.points("0-5",v) for v in (5,6,10,11)],[10,3,3,0])

    def test_loop(self):
        s = cricket.start()
        for i in range(30):
            s = cricket.deliver(s,i+1,0)["state"]
        self.assertTrue(s["done"])
        self.assertEqual(cricket.market(s),dict(game=1,innings=2,over=1))
        s = cricket.deliver(s,31,1)["state"]
        self.assertTrue(s["done"])
        self.assertEqual(cricket.market(s),dict(game=2,innings=1,over=1))
        self.assertEqual(cricket.deliver(s,32,1)["game"],2)


class Contract(unittest.IsolatedAsyncioTestCase):
    async def test_flow(self):
        async with TestClient(TestServer(server.app)) as c:
            async def post(path,data,code=200):
                r = await c.post('/api/'+path,json=data,headers=headers)
                self.assertEqual(r.status,code,await r.text())
                return await r.json() if code==200 else None
            headers = {}
            self.assertEqual(await (await c.get('/api/health')).json(),{"status":"ok"})
            path = "matches/demo/"
            await post(path+"chat",{},401)
            cred = dict(name="Test",email="user@example.org",password="testonly42",role="admin")
            fan = await post("auth/signup",cred)
            self.assertEqual(fan["user"]["role"],"fan")
            login = await post("auth/login",cred)
            headers["Authorization"]="Bearer "+login["token"]
            await post(path+"simulate",{},403)
            m = server.latest()["market"]
            pick = dict(**m,bucket="0-5")
            await post(path+"predictions",pick)
            await post(path+"predictions",pick,409)
            await post(path+"predictions",dict(pick,over=1),409)
            with patch("cricket.choice",return_value=0):
                while server.latest()["state"]["legal"]<12:
                    server.tick()
            self.assertEqual(server.board()[0]["points"],10)
            balls = await (await c.get('/api/'+path+'balls?since=1')).json()
            self.assertEqual([b["seq"] for b in balls["balls"]],list(range(2,server.latest()["seq"]+1)))
            await post(path+"chat",{"text":"you idiot"},422)
            for i in range(4):
                await post(path+"chat",{"text":"great shot"})
            await post(path+"chat",{"text":"again"},429)
            with patch.object(server.ai,"generate",AsyncMock(return_value="999 invented")):
                for q in ["who is the top scorer?","predict tomorrow"]:
                    a = await post(path+"ask",dict(question=q))
                    self.assertNotIn("999",a["answer"])
                self.assertIn("can’t",a["answer"])
            with server.db:
                server.db.execute("UPDATE users SET role='admin'")
            await post(path+"simulate",{})


class Gemma(unittest.IsolatedAsyncioTestCase):
    def test_final_only(self):
        ai = server.ai
        parts = [{"thought":True,"text":"draft"},{"text":"final"}]
        payload = {"candidates":[{"finishReason":"STOP","content":{"parts":parts}}]}
        self.assertEqual(ai.final_text(payload),"final")
        parts.pop()
        self.assertEqual(ai.final_text(payload),"")
        self.assertEqual(ai.final_text({}),"")

    async def test_batch(self):
        ai = server.ai
        events = [cricket.deliver(cricket.start(),i,v) for i,v in enumerate([6,4,1,0],1)]
        reply = '{"1":"Six for Ishan!","2":"Six for Ishan!","3":"A single for Ishan.","4":"Draft: 999"}'
        with patch.object(ai,"generate",AsyncMock(return_value=reply)):
            results = await ai.commentary_batch(events)
        self.assertEqual([flag for _,flag in results],[True,False,True,False])
        self.assertEqual(results[1][0],ai.description(events[1]))

    async def test_retry_against_local_stub(self):
        ai = server.ai
        requests = []
        async def stub(request):
            requests.append(await request.json())
            if len(requests)==1:
                return server.web.Response(status=503)
            return server.web.json_response({"candidates":[{"finishReason":"STOP",
                "content":{"parts":[{"thought":True,"text":"draft"},{"text":"SAFE"}]}}]})
        app = server.web.Application()
        app.router.add_post("/model",stub)
        async with TestServer(app) as provider:
            with patch.multiple(ai,KEY="dummy",ENABLED=True,NATIVE=True,
                                ENDPOINT=str(provider.make_url("/model"))):
                self.assertEqual(await ai.generate("Moderate","hi"),"SAFE")
        self.assertEqual(len(requests),2)
        self.assertEqual(requests[0]["generationConfig"]["thinkingConfig"]["thinkingLevel"],"minimal")


class Recovery(unittest.IsolatedAsyncioTestCase):
    @patch("cricket.choice",return_value="Wd")
    async def test_recovery_after_failure(self, _choice):
        import sqlite3
        import asyncio
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE balls(seq INTEGER PRIMARY KEY,body TEXT,line TEXT,generated INT);
            CREATE TABLE pending_lines(seq INTEGER PRIMARY KEY,attempts INTEGER DEFAULT 0);
        """)
        ai = server.ai
        with patch.multiple(server,db=db,resume_at=0,failures=0), patch.object(ai,"ENABLED",True):
            with patch.object(ai,"commentary_batch",AsyncMock(return_value=[("fallback",False)]*4)) as provider:
                for _ in range(4):
                    server.tick()
                await asyncio.gather(*server.tasks)
                self.assertEqual(len(server.pending_batch()),4)
                await server.annotate()
                self.assertEqual(provider.await_count,1)
            server.resume_at = 0
            with patch.object(ai,"commentary_batch",AsyncMock(return_value=[("accepted",True)]*8)):
                for _ in range(4):
                    server.tick()
                await asyncio.gather(*server.tasks)
                self.assertEqual(server.pending_batch(),[])
                self.assertEqual(server.one("SELECT sum(generated) FROM balls")[0],8)
                self.assertEqual(server.latest()["seq"],8)
        db.close()


class CacheTest(unittest.IsolatedAsyncioTestCase):
    async def test_cache_during_outage(self):
        import sqlite3
        import json
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE balls(seq INTEGER PRIMARY KEY,body TEXT,line TEXT,generated INT);
            CREATE TABLE pending_lines(seq INTEGER PRIMARY KEY,attempts INTEGER DEFAULT 0);
        """)
        with patch.multiple(server,db=db,line_cache={},resume_at=float("inf")), \
             patch.object(server.ai,"ENABLED",True), patch("cricket.choice",return_value=6), \
             patch.object(server.ai,"commentary_batch",AsyncMock()) as provider:
            for seq in [1,2]:
                b = cricket.deliver(cricket.start(),seq,6)
                db.execute("INSERT INTO balls VALUES(?,?,?,?)",
                           (seq,json.dumps(b),"Six for Ishan!" if seq==1 else "fallback",int(seq==1)))
            db.execute("INSERT INTO pending_lines(seq) VALUES(2)")
            server.warm_cache()
            await server.annotate()
            self.assertEqual(server.latest()["commentarySource"],"cache")
            self.assertEqual(server.pending_batch(),[])
            self.assertEqual(server.tick()["commentary"],"Six for Ishan!")
            self.assertEqual(server.latest()["commentarySource"],"cache")
            for other in [dict(b,batter="Arjun"),dict(b,outcome=4)]:
                self.assertIsNone(server.cached_line(other))
            provider.assert_not_awaited()
        db.close()


class Moderation(unittest.IsolatedAsyncioTestCase):
    async def test_backup_and_cache(self):
        ai = server.ai
        provider = AsyncMock(side_effect=["","SAFE","BLOCK"])
        with patch.multiple(ai,ENABLED=True,NATIVE=True,generate=provider,decisions={}):
            self.assertTrue(await ai.allowed("What a finish!"))
            self.assertTrue(await ai.allowed("What a finish!"))
            self.assertEqual(provider.await_count,2)
            self.assertEqual(provider.await_args.kwargs["endpoint"],ai.BACKUP)
            self.assertFalse(await ai.allowed("Go away forever"))
            self.assertEqual(provider.await_count,3)

    async def test_unavailable_never_approves(self):
        ai = server.ai
        with patch.multiple(ai,ENABLED=True,NATIVE=True,generate=AsyncMock(return_value=""),decisions={}):
            with self.assertRaises(RuntimeError):
                await ai.allowed("unchecked")
