# Spontaneous

**Spontaneous** is a location-based activity discovery platform that recommends nearby places based on users' preferences, mood, and budget. Users can optionally share their approximate H3 cell-level live location and discover other participating users nearby.

---

## Features

- **H3 Spatial Coverage & Shared Caching**: Indexes areas using Uber H3 (resolution 8 by default, configurable neighbor depth 1) stored in PostgreSQL with B-tree indexes (`GeolocationIndex` & `Place`) and an 8-hour freshness window to minimize redundant external API calls.
- **Natural-Language AI Query Parsing (`POST /ai`)**: Converts free-form mood and budget requests into validated JSON filters (standardized categories, price tiers, minimum rating, vibe targets & weights) while omitting unspecified preferences.
- **Two-Queue Asynchronous Ingestion (Celery + Redis)**:
  - `discovery` queue fetches up to 20 places + 5 reviews per request from Google Places Nearby Search, excludes residential/office/barber/unrelated businesses, adaptively subdivides cells up to resolution 10 when the 20-result cap is reached, and deduplicates across overlapping cells.
  - `classification` queue uses OpenAI structured outputs to generate concise descriptions and 12 vibe scores (`cozy`, `aesthetic`, `upscale`, `energy`, `crowded`, `romantic`, `social`, `family_friendly`, `productivity`, `entertainment`, `outdoor`, `scenic`), returning `null` when evidence is absent.
  - Enforces Redis distributed locks, per-provider distributed concurrency limits (default 5), retries with backoff, content hashing, idempotent upserts, and provider licensing checks.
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
| Queues & Cache | Redis 7, Celery 5 (`discovery` & `classification` queues) |
| Geospatial & AI | Uber H3 v4, Google Places API (New), OpenAI Structured Outputs (plus mock providers for dev) |

---

## Architecture Overview

```text
Next.js Frontend (localhost:3000)
  ├── GET/POST REST ──▶ FastAPI Backend (localhost:8000)
  │                       ├── POST /create ──▶ PostgreSQL (GeolocationIndex) + Redis Locks + Celery [discovery]
  │                       ├── GET /poll/{id} ◀── Redis JobTracker + Partial PostgreSQL Places
  │                       ├── POST /ai ──▶ OpenAI Structured Outputs (or MockAIProvider)
  │                       ├── GET /search ──▶ B-tree H3 Lookup + Haversine + Weighted Ranking
  │                       └── WS /ws/presence ◀──▶ Redis Pub/Sub + Heartbeat TTL (90s)
  │
  └── Celery Workers
        ├── [discovery] ──▶ Google Places Nearby Search ──▶ Upsert Place ──▶ Enqueue [classification]
        └── [classification] ──▶ OpenAI Structured Outputs ──▶ Update 12 Vibe Scores
```

---

## Quick Start

### Option 1: Docker Compose (Recommended)

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
   By default `USE_MOCK_PROVIDERS=true` so the entire platform works immediately without API keys. Set `USE_MOCK_PROVIDERS=false` and provide `GOOGLE_PLACES_API_KEY` and `OPENAI_API_KEY` in `.env` for live APIs.

2. Start all services (PostgreSQL, Redis, FastAPI, Discovery Worker, Classification Worker, Next.js):
   ```bash
   docker compose up --build
   ```

   For **development with live hot reload** (mounts `./backend`, `./frontend`, and `./settings.json`, enables `uvicorn --reload`, `watchfiles` auto-restart for Celery workers, and Next.js Fast Refresh):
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

Start Celery workers (requires Redis running):
```bash
celery -A app.workers.celery_app worker -Q discovery --concurrency=5 --loglevel=info
celery -A app.workers.celery_app worker -Q classification --concurrency=5 --loglevel=info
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
