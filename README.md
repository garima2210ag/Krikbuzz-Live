# Krikbuzz Live

A five-over Mumbai Tide vs Delhi Blaze simulator. One origin serves the phone UI, API and raw WebSocket. The demo runs even with zero viewers. Python 3.12 and aiohttp are the only direct runtime requirements.

## First run on Windows

Extract the whole folder and open PowerShell there. Install Python 3.12 with the Python launcher. Run

```powershell
.\start.ps1
```

If PowerShell restricts scripts, use these direct commands for local practice mode.

```powershell
py -3.12 -m venv .venv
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

Signup is open. For a disposable local fan, register fan@example.test with password DemoFan42! and name Fan. These are sample inputs, no account is seeded. For judging, create a dedicated unprivileged disposable fan on the deployment and document the actual test login here. Shared accounts can collide on predictions. Use fresh accounts for independent tests. Never publish an admin password. To test admin locally, first register a separate account you control, then run `python admin.py YOUR_REGISTERED_EMAIL` from the server directory, with the same DB_PATH. Log in again. The app has no email verification, so verify account ownership before promotion.

## AI setup

Copy .env.example to .env. Enter raw values without quotes for AI_URL (full HTTPS OpenAI-compatible chat completions URL), AI_MODEL (model ID), and AI_KEY (private provider key). start.ps1 and Docker Compose load these. With direct python commands, export all three environment variables in that shell first. Never paste credentials into frontend files, commits, chat or screenshots.

Practice mode is automatic if any value is absent. It uses deterministic commentary, common question patterns, ranked highlights and a basic chat filter. **Practice mode does not satisfy the AI requirements.** With credentials, verify generated=true on commentary WebSocket frames and summaries. Check model dashboard requests, test ambiguous and abusive chat, and ask a paraphrased question plus an impossible one. Configured status alone proves nothing. Invalid model output triggers fallbacks. Moderation provider failure returns 503. The template validator may reject even plausible responses. Measure acceptance before submission.

Budget for 24 commentary calls per minute, 34,560 per day plus Q&A, summaries and moderation. Confirm daily quotas, latency, token costs and billing alerts before leaving it on. User questions and unfiltered chat can be sent to the configured provider. Disclose that before public use.

## Tests

In a second terminal in this directory, using the virtual environment interpreter

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe load_test.py
.\.venv\Scripts\python.exe load_test.py https://YOUR_HOSTNAME
```

Tests use an isolated database. The load test requires a running server, synchronized clocks and permission to test the target. It tests five consecutive live balls on 50 sockets, then replays five missed balls and receives the next live one. Repeat remotely over real networks. A local pass says nothing about WAN latency. Check /api/health, /api/matches and the WS upgrade through the public proxy. Test offline reload after a successful online visit, voice on supported phones, keyboard navigation, two signed-in fans and a fresh incognito session. Restart the server and verify the sequence continues.

## Deployment starting point

Use a dedicated always-on host with persistent storage. Keep one replica. On a Linux machine with Docker Compose, create the private .env and run `docker compose up -d --build`. The container binds to host loopback port 8080 and stores SQLite in the scores volume. Run Caddy on the host, add the example site block with your DNS hostname to its configuration, validate and reload it. Point DNS at the host and allow inbound HTTP/HTTPS. Use a separate hostname from existing projects. Check for port conflicts first. Monitor health AND sequence progress, disk space, backups, proxy timeouts, CPU, model errors and quotas through 31 January 2027. Do not remove the volume during updates. Protect auth and AI routes with additional proxy limits before public exposure.

## Feature status

| Area | Current scope |
|---|---|
| M1–4 | Server roles, persistent sessions, legal-ball scoring, ordered replay, unique picks and cumulative leaderboard. Local tests only. |
| M5–6 | Chat, throttling, provider adapters and fallbacks. Live provider quality and availability unverified. |
| M7 | Responsive layout, labeled forms, live regions and status messages. Browser and assistive technology review pending. |
| G1 | Single process. Redis and second instance absent. |
| G2 | Last innings recap with model-selected highlights or deterministic fallback. |
| Bonus | Offline shell and last score, optional speech recognition. Browser checks pending. No push notifications. |

## AI usage log

23 December 2026 — OpenAI Codex produced the initial implementation, tests, deployment examples and documentation from the competition brief. Codex ran local Python tests and socket checks. Browser, live AI and public deployment validation remain outstanding. Record your own reviews, changes, prompts and test outcomes here. Only attest to work you understand and can honestly claim under the rules.
