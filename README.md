# Spontaneous

**Spontaneous** is a location-based activity discovery platform that recommends nearby places based on users' preferences, mood, and budget. Users can optionally share their approximate H3 cell-level live location and discover other participating users nearby.

---

## Features

- **H3 Spatial Coverage & Shared Caching**: Indexes areas using Uber H3 (resolution 8 by default, configurable neighbor depth 1) stored in PostgreSQL with B-tree indexes (`GeolocationIndex` & `Place`) and an 8-hour freshness window to minimize redundant external API calls.
- **Natural-Language AI Query Parsing (`POST /ai`)**: Converts free-form mood and budget requests into validated JSON filters (standardized categories, price tiers, minimum rating, vibe targets & weights) while omitting unspecified preferences.
- **Single-Task Asynchronous Ingestion Pipeline (Celery + Redis)**:
  - A single Celery task (`ingest_h3_cell_task`) on one Celery worker container executes the entire per-cell pipeline sequentially: acquires a Redis distributed lock, marks `GeolocationIndex` as `processing`, discovers up to 20 places + 5 reviews per request from Google Places Nearby Search (with adaptive subdivision up to resolution 10 and exclusion filtering), classifies new/changed places via OpenAI structured outputs (`null` when evidence is absent), idempotently upserts places into PostgreSQL, and updates `GeolocationIndex` status to `completed` (or `failed`) alongside Redis job progress.
  - Enforces per-provider distributed concurrency limits (default 5), retries with backoff, SHA-256 content hashing, and provider licensing checks.
- **Functional Backend Design**: Providers (`backend/app/providers/`) and services (`backend/app/services/`) are written as pure, composable functions rather than class hierarchies.
- **Deterministic Vibe Ranking (`GET /search`)**: Ranks candidates using weighted absolute difference with an evidence penalty for missing attributes, Haversine radius filtering, rating/distance tie-breaking, pagination (10 per page), and mathematically generated match labels (`Romantic`, `Cozy`, `Great for Studying`, etc.).
- **Privacy-First Real-Time Social Presence (`WS /ws/presence`)**: Opt-in and disabled by default (separate from discovery location access). Broadcasts only approximate H3 cell-level coordinates over FastAPI WebSockets + Redis Pub/Sub with 90-second heartbeat expiration, blocking, reporting, and immediate removal on disable.
- **Dark-Mode Interactive Frontend**: Next.js App Router + TypeScript + Tailwind CSS + Motion (`#FF3EA5`, `#FFD1E8`, `#2B2B33`, `#6F7280`, `#FFFFFF`) with animated splash screen, live ingestion progress loader with partial results support, URL-synchronized filters and vibe sliders, and a synchronized Leaflet map overlay.

---

## Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js 15, TypeScript, Tailwind CSS, Motion, Leaflet, Lucide Icons |
| Backend API | FastAPI, Pydantic v2, PyJWT, Structlog |
| Database & Migrations | PostgreSQL 16 (B-tree indexes), SQLAlchemy 2, Alembic |
| Queues & Cache | Redis 7, Celery 5 (`ingest_h3_cell_task` single worker) |
| Geospatial & AI | Uber H3 v4, Google Places API (New), OpenAI Structured Outputs (plus mock providers for dev) |

---

## Architecture Overview

```text
Next.js Frontend (localhost:3000)
  ├── GET/POST REST ──▶ FastAPI Backend (localhost:8000)
  │                       ├── POST /create ──▶ PostgreSQL (GeolocationIndex) + Redis Locks + Celery
  │                       ├── GET /poll/{id} ◀── Redis Job State + Partial PostgreSQL Places
  │                       ├── POST /ai ──▶ OpenAI Structured Outputs (or mock_parse_natural_query)
  │                       ├── GET /search ──▶ B-tree H3 Lookup + Haversine + Weighted Ranking
  │                       └── WS /ws/presence ◀──▶ Redis Pub/Sub + Heartbeat TTL (90s)
  │
  └── Single Celery Worker (ingest_h3_cell_task)
        └── Lock H3 Cell ──▶ Map Discovery ──▶ AI Classification ──▶ Upsert Places ──▶ Update GeolocationIndex
```

---

## Quick Start

### Option 1: Docker Compose (Recommended)

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
   By default `USE_MOCK_PROVIDERS=true` so the entire platform works immediately without API keys. Set `USE_MOCK_PROVIDERS=false` and provide `GOOGLE_PLACES_API_KEY` and `OPENAI_API_KEY` in `.env` for live APIs.

2. Start all services (PostgreSQL, Redis, FastAPI, Celery Worker, Next.js):
   ```bash
   docker compose up --build
   ```

   For **development with live hot reload** (mounts `./backend`, `./frontend`, and `./settings.json`, enables `uvicorn --reload`, `watchfiles` auto-restart for the Celery worker, and Next.js Fast Refresh):
   ```bash
   docker compose -f docker-compose.dev.yml up --build
   ```

3. Open the app:
   - Frontend: http://localhost:3000
   - FastAPI Swagger Docs: http://localhost:8000/docs

### Option 2: Local Development

#### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Start the single Celery worker (requires Redis running):
```bash
celery -A app.workers.celery_app worker --concurrency=5 --loglevel=info
```

#### Frontend
```bash
cd frontend
npm install
npm run dev
```

---

## Running Tests

Backend unit and integration tests (uses isolated SQLite + `fakeredis`, no external services needed):
```bash
cd backend
pytest -v
```

Frontend typecheck and production build:
```bash
cd frontend
npm run typecheck
npm run build
```

---

## Documentation

Detailed feature documentation is available in [`docs/`](./docs):
- [Architecture Overview](./docs/architecture.md)
- [H3 Geographic Ingestion & Caching](./docs/h3-geographic-ingestion.md)
- [AI Query Parsing & Vibe Classification](./docs/ai-query-and-classification.md)
- [Ranking & Search Engine](./docs/ranking-and-search.md)
- [Real-Time Geographic Presence](./docs/realtime-presence.md)
- [Frontend & UX](./docs/frontend-and-ux.md)
- [Configuration & Deployment](./docs/configuration-and-deployment.md)
