# Data Portal

White-and-blue web app for uploading and analyzing **CSV, JSON, PDF, and images** — with charts, filtering, insights, and export.

## Features

| Type | Capabilities |
|------|----------------|
| **CSV / JSON** | Filter, sort, dedupe, column stats, bar/line/pie/scatter charts, group-by aggregates, JSON export |
| **PDF** | Text extraction, word-frequency chart, characters-per-page chart, page previews |
| **Images** | Dimensions, format, dominant-color doughnut chart, thumbnail preview |
| **Webex bot** | Optional push notifications on upload, analysis complete, and errors |

Demo login (configurable via env):

- Email: `demo@example.com`
- Password: `demo1234`

## Local development

```bash
cd /Users/makbrown/Documents/data-portal
python3 -m pip install -r requirements.txt
python3 app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000)

Sample file: `sample-data/products.csv`

## Webex bot notifications (optional)

Get messages in a Webex space or DM when files are uploaded or analyzed.

1. Go to [developer.webex.com](https://developer.webex.com/my-apps) → **Create a Bot** → copy the **Bot Access Token**.
2. Add the bot to a Webex **space** (for team notifications) or note your email (for DMs).
3. For a space: use the **Room ID** (starts with a path containing `ROOM`), not the bot or app ID. Easiest way: after adding the bot to the space, run `GET https://webexapis.com/v1/rooms` with your bot token and copy the `id` for that space.
4. Copy `.env.example` to `.env` and set:

```bash
WEBEX_BOT_TOKEN=your-bot-token
WEBEX_ROOM_ID=your-room-id          # space notifications
# OR
WEBEX_NOTIFY_EMAIL=you@company.com  # direct message
```

5. Restart the app. Check `GET /health` — `webex_notifications` should be `true`.

Notifications are skipped if these variables are unset (app works normally without Webex).

## Hosted deployment

### Docker (recommended)

```bash
docker compose up --build
```

App runs at [http://localhost:8000](http://localhost:8000)

Set secrets before production:

```bash
export FLASK_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export DEMO_PASSWORD="your-secure-password"
docker compose up --build -d
```

### Render

1. Push this repo to GitHub.
2. In [Render](https://render.com), create a **Web Service** from the repo.
3. Use the included `render.yaml` (Docker) or set:
   - **Build:** `pip install -r requirements.txt`
   - **Start:** `gunicorn --bind 0.0.0.0:$PORT app:app`
4. Add env vars: `FLASK_SECRET_KEY`, `FLASK_ENV=production`, `DEMO_EMAIL`, `DEMO_PASSWORD`.
5. **Disk (paid plan only):** mount at `/app/data` if you need uploads to survive redeploys. Free tier works without a disk; data resets on restart (OK for demos).

Health check: `GET /health`

### Railway / Fly.io / any PaaS

Use the `Dockerfile` or `Procfile` with:

```bash
gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 app:app
```

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `FLASK_SECRET_KEY` | (dev placeholder) | Session signing key — **required in production** |
| `FLASK_ENV` | — | Set to `production` when hosted |
| `DEMO_EMAIL` | `demo@example.com` | Demo account email |
| `DEMO_PASSWORD` | `demo1234` | Demo account password |
| `MAX_UPLOAD_MB` | `15` | Max upload size |
| `PORT` | `5000` (dev) / `8000` (Docker) | HTTP port |
| `WEBEX_BOT_TOKEN` | — | Bot token from developer.webex.com |
| `WEBEX_ROOM_ID` | — | Target space (bot must be in the room) |
| `WEBEX_NOTIFY_EMAIL` | — | DM target (alternative to `WEBEX_ROOM_ID`) |

## Project structure

```
data-portal/
├── app.py                 # Routes and orchestration
├── processors/            # Tabular, PDF, image analysis
├── templates/             # Login + dashboard
├── static/                # CSS, JS (Chart.js)
├── data/uploads/          # Stored files (persistent volume)
├── Dockerfile
├── docker-compose.yml
└── render.yaml
```
