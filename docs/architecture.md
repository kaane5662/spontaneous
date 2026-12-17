# Architecture Overview

Spontaneous is built as a modular, cost-efficient spatial discovery platform:

1. **Frontend (`frontend/`)**: Next.js 15 (App Router, TypeScript, Tailwind CSS, Motion, Leaflet). Renders the animated splash screen, location-gated landing page, live ingestion loader, URL-synchronized `/places` filter & map experience, and opt-in WebSocket social presence panel.
2. **Backend API (`backend/app/api/`)**: FastAPI + Pydantic v2 + SQLAlchemy 2 (async). Exposes `/create`, `/poll/{job_id}`, `/ai`, `/search`, `/auth/session`, `/presence/*`, and `/ws/presence`.
3. **Database (`backend/app/db/`)**: PostgreSQL 16 with Alembic migrations (`0001_initial`). Uses standard B-tree indexes (`ix_places_h3_index_btree`) on H3 hex strings rather than PostGIS or a vector database.
4. **Task Queues (`backend/app/workers/`)**: Celery 5 backed by Redis with two separate queues:
   - `discovery`: Fetches nearby places via `PlacesProvider`, adaptively subdivides dense H3 cells, and performs idempotent upserts.
   - `classification`: Calls `AIProvider` structured outputs to generate place descriptions and 12 vibe attributes.
5. **Configuration (`settings.json` & `.env`)**: Operational parameters (H3 resolutions, cache TTL, concurrency limits, pagination, polling interval, presence TTL, design tokens) live in `settings.json`, while secrets (`OPENAI_API_KEY`, `GOOGLE_PLACES_API_KEY`, `JWT_SECRET_KEY`, database URLs) stay in environment variables.
