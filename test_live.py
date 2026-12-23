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
