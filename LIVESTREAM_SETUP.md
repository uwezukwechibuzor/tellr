# Tellr — Livestream Setup Guide

Everything you need to go from zero to live coaching tips in your Chrome extension.

---

## Prerequisites

| Tool | Min version | Install |
|---|---|---|
| Docker + Docker Compose v2 | 24+ | docker.com |
| Go | 1.23 | go.dev |
| Python + uv | 3.12 | `pip install uv` |
| Node | 22 | nodejs.org |
| pnpm | 9+ | `npm i -g pnpm` |
| ngrok | any | ngrok.com (free account) |

---

## Step 1 — Get API keys

You need three accounts:

| Service | Purpose | Free tier? | Get key at |
|---|---|---|---|
| **Deepgram** | Live speech-to-text | Yes (11,500 hrs free) | console.deepgram.com |
| **Anthropic** | Generates coaching tips | Pay-as-you-go | console.anthropic.com |
| **Recall.ai** | Bot that joins meetings (optional) | Paid | app.recall.ai |

> **No Recall.ai?** Use the Chrome extension's built-in tab capture instead (Step 9B).
> This is completely free and works with Google Meet, Zoom, and Teams in the browser.

---

## Step 2 — Configure environment

```bash
cp .env.example .env
```

Fill in these values in `.env`:

```bash
# Required for real calls
RECALL_API_KEY=your_recall_api_key_here
DEEPGRAM_API_KEY=your_deepgram_api_key_here
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# Must be ≥32 chars — change this
API_JWT_SECRET=my-super-secret-key-change-this-32ch

# Your Recall.ai region (check the Recall.ai dashboard — usually us-east-1)
RECALL_REGION=us-east-1

# Leave blank for now — filled in Step 4
COACH_PUBLIC_WS_URL=
```

---

## Step 3 — Start infrastructure + services

```bash
make dev
```

This starts Postgres, Redis, NATS, MinIO, OTel, Grafana, Tempo, Prometheus,
and all four app services (api, gateway, coach, workers).

Wait for all services to be healthy (~60 s on first run):

```bash
docker compose ps
# All should show "healthy" or "running"
```

Verify:
```bash
curl http://localhost:8080/health   # → {"status":"ok"}
curl http://localhost:8000/health   # → {"status":"ok","active_calls":"0"}
curl http://localhost:8081/health   # → {"status":"ok"}
```

---

## Step 4 — Expose coach to the internet (ngrok)

Recall.ai needs to reach your coach service to stream audio.
In a separate terminal:

```bash
ngrok http 8000
```

Copy the `Forwarding` URL (looks like `https://xxxx.ngrok-free.app`).
Update `.env`:

```bash
COACH_PUBLIC_WS_URL=wss://xxxx.ngrok-free.app
```

Then restart the services so they pick up the new value:

```bash
docker compose restart api coach
```

---

## Step 5 — Load the Chrome extension

1. Open Chrome → `chrome://extensions`
2. Enable **Developer mode** (top-right toggle)
3. Click **Load unpacked**
4. Select: `apps/extension/dist/`

The Tellr icon appears in your toolbar. Click it to open the side panel.

---

## Step 6 — Get a dev token

The web app and API need a JWT. In dev mode, the API issues one directly:

```bash
curl -s -X POST http://localhost:8080/auth/token \
  -H "Content-Type: application/json" \
  -d '{"tenant_id":"your-tenant-uuid","user_id":"your-user-uuid","role":"rep"}' \
  | python3 -m json.tool
```

> **Tip:** Use any UUID strings for local dev, e.g. `00000000-0000-0000-0000-000000000001`

Copy the `token` value.

---

## Step 7 — Open the web dashboard

Navigate to **http://localhost:3100**

Paste your token in the "Set your API token" box and click **Save**.

---

## Step 8 — Configure the extension

The extension needs to know where the gateway and API are:

1. Click the Tellr extension icon → side panel opens
2. The extension auto-connects once a call is active (see Step 9)

For the extension to reach the gateway from Chrome, the gateway
(port 8081) must be accessible. For local dev this works automatically
since Chrome and the services are on the same machine.

---

## Step 9 — Start a call

### Option A — Chrome extension tab capture (free, no Recall.ai)

This captures audio directly from the browser tab — no bot, no ngrok needed.

1. Open your meeting in Chrome (Google Meet, Zoom web, Teams web)
2. Click the Tellr extension icon → side panel opens
3. Expand **Setup ▸** and fill in:
   - **Gateway URL**: `ws://localhost:8081`
   - **API Token**: your token from Step 6
   - Click **Save**
4. Click **▶ Start Coaching**

The extension captures the tab's audio and streams it to the coach service.
Tips appear in the side panel within ~2 seconds of the customer speaking.

> **Important:** You must be on the meeting tab when you click **Start Coaching** —
> the extension captures the currently active tab.

### Option B — Web dashboard + Recall.ai bot

1. Go to **http://localhost:3100**
2. Click **+ Start Call**
3. Paste your Zoom / Google Meet / Teams URL
4. Click **Start Call →**

The bot joins in ~15 seconds. Watch the status change:
`pending` → `bot_dispatched` → `live` / `recording`

Requires `RECALL_API_KEY` and `COACH_PUBLIC_WS_URL` (ngrok) to be set.

### Option C — curl

```bash
TOKEN=eyJ...  # from Step 6

curl -s -X POST http://localhost:8080/api/v1/calls \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"meeting_url":"https://zoom.us/j/YOUR_MEETING_ID"}' \
  | python3 -m json.tool
```

---

## Step 10 — Talk and see tips

**Tab capture flow (Option A):**
1. You're already on the meeting tab with coaching running
2. As the **customer** speaks about pricing, objections, or competitors,
   tips appear in the side panel within ~2 seconds
3. Thumbs up/down on each tip sends feedback
4. Click **■ Stop Coaching** to end the session

**Recall.ai flow (Option B):**
1. Join your Zoom / Meet / Teams call in the same browser window
2. The Recall.ai bot appears (named "Tellr Coach") — it's silent
3. Tips appear in the side panel within ~2 seconds of the customer finishing
4. Thumbs up/down on each tip sends feedback

---

## Monitoring

| Dashboard | URL | What to watch |
|---|---|---|
| Grafana | http://localhost:3000 | latency, tip rate |
| Prometheus | http://localhost:9090 | raw metrics |
| Coach logs | `docker compose logs -f coach` | pipeline events |
| API logs | `docker compose logs -f api` | webhook events |

---

## Stop a call

```bash
# Web: click "Stop" on the call card at http://localhost:3100

# curl:
curl -s -X POST http://localhost:8080/api/v1/calls/CALL_ID/stop \
  -H "Authorization: Bearer $TOKEN"
```

---

## Troubleshooting

### "COACH_PUBLIC_WS_URL not set" in api logs
Recall.ai can't stream audio without a public URL. Run ngrok (Step 4).

### Bot joins but no tips appear
1. Check `docker compose logs -f coach` — look for `"pipeline finished"` or errors
2. Verify `DEEPGRAM_API_KEY` and `ANTHROPIC_API_KEY` are set in `.env`
3. Confirm Deepgram billing is active (free tier sometimes needs a credit card)

### Bot never joins (stays "bot_dispatched")
1. Check `RECALL_REGION` matches your Recall.ai workspace region
2. Check `RECALL_API_KEY` is correct
3. The meeting must be open and accessible before the bot tries to join

### Extension not connecting
1. Check `NEXT_PUBLIC_WS_URL` points to `ws://localhost:8081`
2. Click the extension icon — the side panel must be open
3. Check `docker compose logs -f gateway` for connection attempts

### Tips arrive but word count > 25
The LLM is not following the constraint. Check `COACH_MODEL` and `COACH_FALLBACK_MODEL` are valid Claude model IDs.

---

## Local test without real meeting (replay)

To test the full pipeline without Recall.ai / Deepgram:

```bash
make replay CALL=evals/datasets/calls/golden_001
```

This runs the golden_001 scripted call through the pipeline. If Redis and gateway
are running, the tip will also fan-out to any connected extension.

---

## Architecture recap

```
Option A — Tab capture (free)         Option B — Recall.ai bot (paid)
─────────────────────────────         ───────────────────────────────
Chrome tab (Meet/Zoom/Teams)          Your meeting URL
       │ getUserMedia                         │
Extension side panel                  Recall.ai bot
  → 16 kHz PCM binary WS ──────┐             │ WebSocket (JSON + base64 PCM)
                                ▼             ▼
                        coach:8000/ws/audio/{call_id}
                                   │ PCM audio frames
                              Deepgram STT
                                   │ transcript
                              TriggerEngine
                                   │ trigger fired
                              AnthropicLLM
                                   │ tip JSON
                              RedisPublisher
                                   │ XADD stream
                          gateway:8081/ws
                                   │ WebSocket (tips)
                         Chrome extension (side panel)
                                   │
                             You see the tip ✓
```
