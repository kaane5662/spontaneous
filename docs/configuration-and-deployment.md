# Configuration & Deployment

## `settings.json`

| Key | Default | Description |
|---|---|---|
| `h3_resolution` | `8` | Default H3 resolution for place indexing & caching |
| `max_discovery_resolution` | `10` | Maximum subdivision depth when Google Places hits 20 results |
| `neighboring_cell_depth` | `1` | `grid_disk` k-ring radius (1 = 7 cells) |
| `geographic_cache_expiration_hours` | `8` | Hours before an ingested H3 cell is refreshed |
| `concurrent_provider_requests` | `5` | Max concurrent Places API requests across workers |
| `concurrent_ai_requests` | `5` | Max concurrent OpenAI requests across workers |
| `openai_model` | `"gpt-4o-mini"` | OpenAI model used for `/ai` and vibe classification |
| `pagination` | `10` | Places returned per page in `/search` |
| `polling_interval_seconds` | `2` | Frontend polling interval for `/poll/{job_id}` |
| `presence_expiration_seconds` | `90` | Redis heartbeat TTL for live social presence |

## Environment Variables (`.env.example`)

- `DATABASE_URL` / `DATABASE_SYNC_URL`: PostgreSQL connection strings (asyncpg & psycopg).
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`: Redis endpoints.
- `USE_MOCK_PROVIDERS`: Set `true` for zero-cost local development with realistic mock data, or `false` with real API keys.
- `GOOGLE_PLACES_API_KEY`, `GOOGLE_PLACES_CONTENT_PERSISTENCE_ALLOWED`: Google Places API credentials and licensing persistence guard.
- `OPENAI_API_KEY`: OpenAI API secret.
- `JWT_SECRET_KEY`: Secret for signing social presence JWT tokens.
