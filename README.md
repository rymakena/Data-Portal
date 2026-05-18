# Data Portal

White-and-blue web app for uploading and analyzing **CSV, JSON, PDF, and images** — with charts, filtering, insights, and export.

## Features

| Type | Capabilities |
|------|----------------|
| **CSV / JSON** | Filter, sort, dedupe, column stats, bar/line/pie/scatter charts, group-by aggregates, JSON export |
| **PDF** | Text extraction, word-frequency chart, characters-per-page chart, page previews |
| **Images** | Dimensions, format, dominant-color doughnut chart, thumbnail preview |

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
5. Attach a disk at `/app/data` so uploads persist across deploys.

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
