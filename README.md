# Krikbuzz Live

[Open the match](https://krikbuzz-g.duckdns.org/) · [Health](https://krikbuzz-g.duckdns.org/api/health) · [Architecture and API](ARCHITECTURE.md)

A five-over Mumbai Tide vs Delhi Blaze simulator. One origin serves the phone UI, API and raw WebSocket. The demo runs even with zero viewers. Python 3.12 and aiohttp are the only direct runtime requirements.

## First run on Windows

Extract the whole folder and open PowerShell there. Use Python 3.12 or 3.13 on PATH. Run

```powershell
.\start.ps1
```

If PowerShell restricts scripts, use these direct commands for local practice mode.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

Visit http://127.0.0.1:8080 in two windows. Watch the delivery ID and score. Sign in → Create an account. Submit a pick, check it locks, then wait for the over to finish. Send chat from one window and look for it in the other. Disconnect briefly, reconnect and inspect WS frames in Network.

Linux or macOS with Python 3.12

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python server.py
```

## Test accounts

Watch without signing in. For an independent test fan, choose **Sign in → Create an account**. Use name `Reviewer`, an unused address such as `reviewer-<unique-number>@example.invalid` and your own temporary password of at least eight characters. Sign out and use those credentials to test login. No email verification is required. Unique accounts avoid collisions on one-pick-per-over and chat limits. No privileged credentials are distributed.

To test admin locally, first register a separate account you control, then run `python admin.py YOUR_REGISTERED_EMAIL` from the server directory, with the same DB_PATH. Log in again. The app has no email verification, so verify account ownership before promotion.

## AI setup

Copy .env.example to .env. For Google Gemma, set AI_KEY only, leaving AI_URL and AI_MODEL empty. Default model is gemma-4-26b-a4b-it. For a different OpenAI-compatible provider set all three explicitly with its matching key. Use unquoted values. start.ps1 and Docker Compose load these. With direct python commands, export all three environment variables in that shell first. Never paste credentials into frontend files, commits, chat or screenshots.

Practice mode is automatic if AI_KEY is absent. It uses deterministic commentary, common question patterns, ranked highlights and a basic chat filter. **Practice mode does not satisfy the AI requirements.** With credentials, verify generated=true on commentary WebSocket frames and summaries. Check model dashboard requests, test ambiguous and abusive chat, and ask a paraphrased question plus an impossible one. Configured status alone proves nothing. Invalid model output triggers fallbacks. Moderation provider failure returns 503. The commentary validator may reject even plausible responses. Measure acceptance before submission.

Each delivery starts with a validated cached model line for the same batter and result, or a factual placeholder. A background worker checks for outstanding lines every fourth delivery and requests up to twelve, including retries. New and revised lines are tagged by source (`model`, `cache`, `fallback`). An outage can delay generated commentary. Chat checks known abuse locally and uses a short-lived decision cache. On the Google configuration it tries Gemma then Gemini Flash Lite when necessary. If neither can give a verdict, the API returns 503. Questions use a snapshot of stored match statistics. Common requests map directly to a fact. For paraphrases the model selects a fact key.

The process caps background requests at 11,000 and interactive requests at 2,900 per rolling day, each at 14 per minute. Counters reset on restart. These limits cannot ensure provider availability, token limits or project-wide usage. Use a free-tier project only. User questions and unfiltered chat can be sent to the configured provider. Disclose that before public use.

## Tests

In a second terminal in this directory, using the virtual environment interpreter

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe load_test.py
.\.venv\Scripts\python.exe load_test.py https://krikbuzz-g.duckdns.org
```

Unit tests use an isolated database. Run `python verify_live.py --local` with a running local server, or `python verify_live.py --live` on the authorized demo. The smoke test creates a disposable fan, makes a prediction and posts a chat message. Allow four minutes. The load test estimates clock offset bounds from timed health requests before and after the test. It requires stable clocks and permission to test the target. It tests five consecutive live balls on 50 sockets, then replays five missed balls and receives the next live one. Repeat remotely over real networks. A local pass says nothing about WAN latency. Check /api/health, /api/matches and the WS upgrade through the public proxy. Test offline reload after a successful online visit, voice on supported phones, keyboard navigation, two signed-in fans and a fresh incognito session. Restart the server and verify the sequence continues.

## Verification on 27 December 2026

At commit `83b3120`, eleven unit and integration tests passed. The public smoke run verified signup, login, rejection of fan simulation, replay, locked and duplicate picks, a ten-run over worth ten points, chat delivery, blocked attempts and throttling. Top scorer matched the stored snapshot and a future prediction was refused. All forty sampled commentary entries were cache hits. This sample does not establish fresh generation for every delivery or exercise every moderation path.

A 50-client public run delivered 500 ordered messages over ten balls. Its estimated maximum delay was 973–1,253 ms. A separate five-ball run exceeded one second. The same ten-ball diagnostic on EC2 loopback delivered 500 ordered messages with a 9 ms upper estimate. The public one-second target remains unverified. These are separate runs.

## Deployment

Use a dedicated always-on host with persistent storage. Keep one replica. On a Linux machine with Docker Compose, create the private .env and run `docker compose up -d --build`. The container binds to host loopback port 8080 and stores SQLite in the scores volume. Run Caddy on the host, add the example site block with your DNS hostname to its configuration, validate and reload it. Point DNS at the host and allow inbound HTTP/HTTPS. Use a separate hostname from existing projects. Check for port conflicts first. Monitor health AND sequence progress, disk space, backups, proxy timeouts, CPU, model errors and quotas through 31 January 2027. Do not remove the volume during updates. Protect auth and AI routes with additional proxy limits before public exposure.

## Feature status

| Area | Current scope |
|---|---|
| M1–4 | Server roles, persistent sessions, legal-ball scoring, ordered replay, unique picks and cumulative leaderboard. Public smoke checks passed. See latency caveat above. |
| M5–6 | Chat, throttling, provider adapters and fallbacks. Provider availability varies. See verification above. |
| M7 | Responsive layout, labeled forms, live regions and status messages. Browser and assistive technology review pending. |
| G1 | Single process. Redis and second instance absent. |
| G2 | Last innings recap with model-selected highlights or deterministic fallback. |
| Bonus | Offline shell and last score, optional speech recognition. Browser checks pending. No push notifications. |

## AI usage log

| Date | AI assistance and validation |
|---|---|
| Dec 23 | OpenAI Codex generated the initial server, simulator, tests, frontend, documentation and mobile update. Local tests and browser checks informed the changes. |
| Dec 25–26 | Codex assisted with Google model integration, output validation, persistent retries and cache reuse after timeouts and HTTP 503 responses. Live logs showed successful batches and recovery as well as intermittent outages. |
| Dec 27 | Codex helped debug deployment, implement moderation failover and improve the latency and scoring tests. The public smoke test passed. Public latency remains a risk. Codex also prepared an optional paced fan-out experiment tested locally. |
