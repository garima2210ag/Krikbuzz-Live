import asyncio
import hashlib
import json
import os
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from pathlib import Path
from aiohttp import web
import cricket
import intelligence as ai

root = Path(__file__).parent / "web"
db = sqlite3.connect(os.getenv("DB_PATH","live.db"))
db.row_factory = sqlite3.Row
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,name TEXT,salt BLOB,password BLOB,role TEXT);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INT,expires INT);
CREATE TABLE IF NOT EXISTS balls(seq INTEGER PRIMARY KEY,body TEXT,line TEXT,generated INT);
CREATE TABLE IF NOT EXISTS picks(game INT,innings INT,over INT,uid INT,bucket TEXT,points INT,
 PRIMARY KEY(game,innings,over,uid));
CREATE TABLE IF NOT EXISTS summaries(seq INTEGER PRIMARY KEY,body TEXT);
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY,uid INT,text TEXT,ts REAL);
""")
clients = set()
tasks = set()
limits = defaultdict(deque)


def one(sql,*args):
    return db.execute(sql,args).fetchone()


def unpack(row):
    b = json.loads(row["body"])
    b.update(commentary=row["line"], generated=bool(row["generated"]))
    return b


def latest():
    row = one("SELECT * FROM balls ORDER BY seq DESC LIMIT 1")
    return unpack(row) if row else None


def board():
    return [dict(r) for r in db.execute("""
        SELECT uid AS userId,name,sum(points) AS points FROM picks JOIN users ON uid=users.id
        WHERE points IS NOT NULL GROUP BY uid ORDER BY points DESC,uid LIMIT 100""")]


def broadcast(event):
    payload = json.dumps(event)
    for queue in clients.copy():
        if queue.full():
            clients.remove(queue)
            queue.sender.cancel()
        else:
            queue.put_nowait(payload)


async def annotate(b):
    line, generated = await ai.commentary(b)
    with db:
        db.execute("UPDATE balls SET line=?,generated=? WHERE seq=?", (line,generated,b["seq"]))
    broadcast(dict(type="commentary",seq=b["seq"],commentary=line,generated=generated))


async def summarize(b):
    rows = db.execute("SELECT * FROM balls WHERE seq<=? ORDER BY seq DESC LIMIT 100",(b["seq"],))
    events = [e for e in map(unpack,rows) if (e["game"],e["innings"])==(b["game"],b["innings"])]
    items, generated = await ai.highlights(events[::-1])
    s = b["state"]
    summary = dict(type="summary",seq=b["seq"],generated=generated,items=items,
                   title=f'Game {s["game"]} · {cricket.TEAMS[s["innings"]-1]} {s["runs"]}/{s["wickets"]} in {s["overs"]}')
    with db:
        db.execute("INSERT INTO summaries VALUES(?,?)",(b["seq"],json.dumps(summary)))
    broadcast(summary)


def tick():
    last = latest()
    b = cricket.deliver(last["state"] if last else cricket.start(),last["seq"]+1 if last else 1)
    b.update(ts=int(time.time()*1000),commentary=ai.description(b),generated=False)
    with db:
        db.execute("INSERT INTO balls VALUES(?,?,?,0)",(b["seq"],json.dumps(b),b["commentary"]))
        if b["complete"]:
            key = b["game"],b["innings"],b["over"]
            for bucket in cricket.BUCKETS:
                db.execute("UPDATE picks SET points=? WHERE game=? AND innings=? AND over=? AND bucket=?",
                           (cricket.points(bucket,b["overRuns"]),*key,bucket))
    broadcast(b)
    if b["complete"]:
        broadcast(dict(type="leaderboard",leaderboard=board()))
    for job in ([annotate, summarize] if b["state"]["done"] else [annotate]):
        task = asyncio.create_task(job(b))
        tasks.add(task)
        task.add_done_callback(tasks.discard)
    return b


async def simulator(app):
    async def loop():
        while True:
            await asyncio.sleep(float(os.getenv("INTERVAL","2.5")))
            tick()
    tick()
    worker = asyncio.create_task(loop())
    yield
    worker.cancel()
    await asyncio.gather(worker,*tasks,return_exceptions=True)


def cursor(r):
    value = r.query.get("since","0")
    if not value.isascii() or not value.isdigit() or len(value)>18:
        raise web.HTTPBadRequest(text="Invalid cursor")
    return int(value)


async def socket(r):
    if r.query.get("matchId")!="demo":
        raise web.HTTPNotFound()
    since = cursor(r)
    ws = web.WebSocketResponse(heartbeat=25)
    await ws.prepare(r)
    queue = asyncio.Queue(256)
    # Register and capture the replay boundary without yielding control.
    clients.add(queue)
    ceiling = one("SELECT max(seq) FROM balls")[0]

    async def send():
        try:
            pos = since
            while pos < ceiling:
                rows = db.execute("SELECT * FROM balls WHERE seq>? AND seq<=? ORDER BY seq LIMIT 100",
                                  (pos,ceiling)).fetchall()
                for row in rows:
                    await ws.send_json(unpack(row))
                    pos = row["seq"]
                await asyncio.sleep(0)
            while True:
                await ws.send_str(await queue.get())
        finally:
            await ws.close()

    queue.sender = asyncio.create_task(send())
    try:
        async for _ in ws:
            pass
    finally:
        clients.discard(queue)
        queue.sender.cancel()
        await asyncio.gather(queue.sender,return_exceptions=True)
    return ws


def throttle(key, count, seconds):
    history = limits[key]
    now = time.monotonic()
    while history and history[0] <= now-seconds:
        history.popleft()
    if len(history)>=count:
        raise web.HTTPTooManyRequests(text="Slow down and try again shortly.")
    history.append(now)


async def body(r):
    try:
        data = await r.json()
        if isinstance(data,dict):
            return data
    except ValueError:
        pass
    raise web.HTTPBadRequest(text="Expected JSON object")


def field(data,key,size):
    value = data.get(key)
    if not isinstance(value,str) or not value.strip() or len(value)>size:
        raise web.HTTPBadRequest(text="Invalid "+key)
    return value.strip()


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


async def auth(r):
    data = await body(r)
    email = field(data,"email",200).lower()
    password = data.get("password")
    if "@" not in email or not isinstance(password,str) or not 8<=len(password)<=256:
        raise web.HTTPBadRequest(text="Use an email and 8–256 character password.")
    throttle(("auth",email),12,60)
    signup = r.path.endswith("signup")
    row = one("SELECT * FROM users WHERE email=?",email)
    salt = secrets.token_bytes(16) if signup or not row else row["salt"]
    hashed = await asyncio.to_thread(hashlib.scrypt,password.encode(),salt=salt,n=2**15,r=8,p=3,maxmem=67108864)
    token = secrets.token_urlsafe(32)
    with db:
        if signup:
            name = field(data,"name",32)
            try:
                db.execute("INSERT INTO users(email,name,salt,password,role) VALUES(?,?,?,?,'fan')",
                           (email,name,salt,hashed))
            except sqlite3.IntegrityError:
                raise web.HTTPConflict(text="Email already registered.")
            row = one("SELECT * FROM users WHERE email=?",email)
        elif not row or not secrets.compare_digest(row["password"],hashed):
            raise web.HTTPUnauthorized(text="Invalid credentials.")
        db.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(token),row["id"],time.time()+86400))
    return web.json_response(dict(token=token,user={k:row[k] for k in ("id","name","email","role")}))


async def api(r):
    action = r.match_info["action"]
    if r.method=="GET":
        if action=="balls":
            pos = cursor(r)
            end = latest()["seq"]
            response = web.StreamResponse(headers={"Content-Type":"application/json"})
            await response.prepare(r)
            await response.write(b'{"balls":[')
            separator = b""
            while pos < end:
                rows = db.execute("SELECT * FROM balls WHERE seq>? AND seq<=? ORDER BY seq LIMIT 100",
                                  (pos,end)).fetchall()
                chunk = ",".join(json.dumps(unpack(row)) for row in rows)
                await response.write(separator+chunk.encode())
                separator = b","
                pos = rows[-1]["seq"]
                await asyncio.sleep(0)
            await response.write_eof(b"]}")
            return response
        if action=="leaderboard":
            return web.json_response({"leaderboard":board()})
        if action=="chat":
            rows = db.execute("SELECT chat.id,name,text,ts FROM chat JOIN users ON users.id=uid ORDER BY chat.id DESC LIMIT 50")
            return web.json_response({"messages":[dict(row) for row in rows][::-1]})
        raise web.HTTPNotFound()
    header = r.headers.get("Authorization","")
    user = one("SELECT users.* FROM users JOIN sessions ON uid=users.id WHERE token=? AND expires>?",
               digest(header[7:]),time.time()) if header.startswith("Bearer ") else None
    if not user:
        raise web.HTTPUnauthorized(text="Sign in to continue.")
    uid = user["id"]
    if action=="simulate":
        if user["role"]!="admin":
            raise web.HTTPForbidden(text="Admin only.")
        throttle(("sim",uid),2,1)
        return web.json_response(tick())
    data = await body(r)
    if action=="predictions":
        bucket = data.get("bucket")
        if bucket not in cricket.BUCKETS or any(type(data.get(k))!=int for k in ("innings","over")):
            raise web.HTTPBadRequest(text="Invalid prediction.")
        m = latest()["market"]
        if not m or any(data.get(k)!=m[k] for k in ("innings","over")) or data.get("game",m["game"])!=m["game"]:
            raise web.HTTPConflict(text="Over locked. Check the next window.")
        try:
            with db:
                db.execute("INSERT INTO picks VALUES(?,?,?,?,?,NULL)",(m["game"],m["innings"],m["over"],uid,bucket))
        except sqlite3.IntegrityError:
            raise web.HTTPConflict(text="You already picked this over.")
        return web.json_response(dict(**m,bucket=bucket))
    if action=="chat":
        text = field(data,"text",280)
        throttle(("chat",uid),5,10)
        try:
            if not await ai.allowed(text):
                raise web.HTTPUnprocessableEntity(text="Keep the chat respectful.")
        except RuntimeError:
            raise web.HTTPServiceUnavailable(text="Moderation temporarily unavailable.")
        ts = time.time()
        with db:
            mid = db.execute("INSERT INTO chat(uid,text,ts) VALUES(?,?,?)",(uid,text,ts)).lastrowid
        msg = dict(type="chat",name=user["name"],text=text,id=mid,ts=ts)
        broadcast(msg)
        return web.json_response(msg)
    if action=="ask":
        throttle(("ask",uid),10,30)
        b = latest()
        return web.json_response(dict(answer=await ai.answer(field(data,"question",240),b),seq=b["seq"]))
    raise web.HTTPNotFound()


async def info(r):
    if r.path.endswith("health"):
        return web.json_response({"status":"ok"})
    summary = one("SELECT body FROM summaries ORDER BY seq DESC LIMIT 1")
    return web.json_response({"matches":[dict(id="demo",summary=json.loads(summary[0]) if summary else None,teams=cricket.TEAMS,latest=latest(),aiConfigured=ai.ENABLED)]})


async def asset(r):
    return web.FileResponse(root/(r.match_info.get("file") or "index.html"))


app = web.Application(client_max_size=8192)
app.cleanup_ctx.append(simulator)
app.router.add_get("/",asset)
app.router.add_get("/{file:app.js|style.css|sw.js|manifest.webmanifest|icon.svg}",asset)
app.router.add_get("/ws",socket)
app.router.add_get("/api/health",info)
app.router.add_get("/api/matches",info)
app.router.add_post("/api/auth/{mode:signup|login}",auth)
for method in ("GET","POST"):
    app.router.add_route(method,"/api/matches/demo/{action}",api)

if __name__=="__main__":
    web.run_app(app,host=os.getenv("HOST","127.0.0.1"),port=int(os.getenv("PORT", "8080")))
