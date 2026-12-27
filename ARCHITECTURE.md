# How a ball reaches the screen

```mermaid
flowchart TD
    Clock[2.5 second timer] --> Engine[Pure cricket reducer]
    Admin[Authorized simulation] --> Engine
    Engine --> Commit[SQLite transaction]
    Picks[Authenticated picks] --> Commit
    Commit --> Hub[Per-client queues]
    Commit --> Worker[Async commentary]
    Worker --> Store[Update ball by seq]
    Store --> Hub
    Replay[Ordered SQLite replay] --> Writer[One writer per connection]
    Hub --> Writer
    Writer --> Phone[Browser]
    Phone --> API[Ask and chat]
    API --> Model[Constrained model output]
    Model --> API
    API --> Hub
```

## Read in this order

1. cricket.py — call deliver on a copy of the last state. Follow Wd, 4, W and six legal balls. The rate is 6 × runs / legal deliveries. Overs are a display string. No-ball and wide each award one extra. This simulator omits byes, free hits and runs off no-balls. Each game has two innings ending at 30 legal deliveries, ten wickets or a successful chase.
2. server.py — tick reads the last snapshot, increments seq and writes a delivery and any points together. No await occurs between reading the state and committing. On restart a new tick continues the same sequence. A crash after commit but before fan-out is recovered by replay. Pending commentary IDs survive restarts. In-flight model requests can be lost and retried.
3. socket — register the queue and capture high-water seq H on the same event loop without an await. Send the ordered range (since,H] in chunks of 100, then drain the queue. Only one coroutine writes application frames. A slow consumer exceeding 256 pending events is disconnected and resumes from its own cursor. A client at 41 with H=44 sees 42,43,44 then queued 45. Commentary and chat frames are distinct from ball frames.
4. web/app.js — a new visitor starts with the current snapshot. Returning visitors resume from local storage. A duplicate seq is ignored and a gap triggers reconnect. The feed shows up to 15 recent balls from the current innings. Older data remains available through the API.
5. intelligence.py — only the current delivery fields enter commentary. The server checks the batter, outcome and allowed words before storing a line. Cache keys use the batter and result. A cache miss starts with a factual description. A background update uses the same seq. Each batch can include four recent pending entries and eight older ones. For questions the model can select only a server-rendered fact from one stored snapshot. Unrecognized keys are refused. Intent misclassification and misleading prose remain possible. Test adversarial and ambiguous inputs. The UI includes the snapshot ID.

## Storage and contract

All paths are same-origin. Only match demo exists, so the database represents a single match stream. Add match_id to keys before adding fixtures.

| Table | Key and purpose |
|---|---|
| users | id, unique email, name, random salt, scrypt hash and server role |
| sessions | digest of opaque bearer token, user ID and 24-hour expiry |
| balls | global seq, immutable JSON event with state, separate mutable commentary and generated flag |
| picks | unique game, innings, over, user ID. Bucket and nullable points |
| chat | message ID, user ID, text, timestamp |
| pending_lines | outstanding delivery sequence number and retry count |
| summaries | closing seq and recap JSON |

GET /api/health returns status ok. POST /api/auth/signup takes email, password, name. POST /api/auth/login takes email, password. Both return token and user. Send Authorization Bearer on all match POSTs. GET /api/matches returns matches with latest snapshot and market. GET /api/matches/demo/balls?since=42 streams a JSON object with balls. Connect to /ws?matchId=demo&since=42 for replay and live events.

Under /api/matches/demo/ use POST predictions with innings, over and bucket (0-5, 6-10, 11+). Optional game prevents a stale cross-game submission. GET leaderboard returns leaderboard. POST chat takes text, GET chat returns recent messages. POST ask takes question. POST simulate adds one delivery for admins only.

Over numbers start at 1. The market field tells clients the next open over. A wide locks that over even though the legal count stays unchanged. A completed over can be predicted no longer. The following over is available until its first event. At innings end the next opening over is available until the following tick, about 2.5 seconds. The initial server boot starts immediately. Incomplete final overs stay unscored. Leaderboard totals span games. Chat allows five attempts in a rolling ten seconds per user, including blocked attempts. Limits reset on process restart.

## Timing the public path

The server timestamps each ball before persistence. A health response includes X-Server-Time-Ms. Its timestamp falls between the client request and response, allowing a bounded offset estimate without assuming symmetric network delays. The overlap of multiple samples bounds the inferred one-way delay under stable clocks. A range crossing one second is inconclusive. Direct loopback excludes the HTTPS proxy, internet path and remote client. Test all three separately to locate slow paths.

## What breaks first at 100,000 fans?

Measure socket count, egress, event-loop lag and queue depth. At 1 KB per ball, 100,000 viewers need roughly 100 MB per delivery before framing. Connection memory and outbound fan-out are major risks. A reconnect storm also hits history reads. Full snapshots trade storage for easy recovery. At 34,560 deliveries per day, monitor database growth. Synchronous SQLite, per-process limits and scans of historical picks also have ceilings.

For two or more nodes, move durable events and picks to shared Postgres, elect one simulator, serialize updates per match, and publish committed IDs through a transactional outbox to Redis. Each gateway owns its sockets, deduplicates by seq and fills gaps from durable history. Reconcile periodically in case the last notification is lost. Redis pub/sub alone cannot replay missed messages. Share rate limits, precompute leaderboards, bound model jobs and cache recent history. Load-test failure and restarts before claiming G1.
