# H3 Geographic Ingestion & Shared Caching

## Spatial Grid Strategy

- User coordinates `(latitude, longitude)` are converted to Uber H3 cell IDs at `h3_resolution: 8` (configurable in `settings.json`).
- A k-ring disk (`h3.grid_disk`) with `neighboring_cell_depth: 1` selects the center cell plus its 6 immediate neighbors (7 cells total).
- Each cell's search circle `(center_lat, center_lon, radius_meters)` is calculated from the H3 cell center to its furthest boundary vertex (plus a 5% overlap buffer).

## Shared Coverage & Freshness (`POST /create` & `GET /poll/{job_id}`)

1. `POST /create` inspects `GeolocationIndex` for all target cells.
2. Cells with `status` in `("completed", "partial")` and `last_ingested_at` within `geographic_cache_expiration_hours` (8 hours) are marked cached and reused immediately across all users.
3. Missing, stale (> 8 hours), or `failed` cells are queued onto the Celery `discovery` queue.
4. Existing places remain queryable in PostgreSQL during refreshes.
5. `GET /poll/{job_id}` returns job `status`, percentage `progress`, `completed_cells`, `failed_cells`, and currently discovered `Place` rows so the UI can display partial results immediately and stop polling on terminal states (`completed`, `partial`, `failed`).

## Distributed Locking, Adaptive Subdivision & Deduplication

- **Redis Distributed Lock (`lock:ingest:h3:{h3_index}`)**: Acquired with `SET NX EX` and released via Lua compare-and-delete so concurrent requests for the same hex cell do not trigger duplicate API calls.
- **Adaptive Subdivision**: If `PlacesProvider.nearby_search` hits the 20-result cap and the current cell resolution is below `max_discovery_resolution` (10), the worker subdivides into child cells (`h3.cell_to_children`) and merges results.
- **Deduplication & Exclusions**: Candidates are deduplicated by `external_place_id`. Residential properties, corporate offices, barbers, clinics, and unrelated businesses are excluded via provider `excludedTypes` and keyword checks.
- **Licensing Compliance**: `upsert_place_record` checks `candidate.persistence_allowed` before persisting or classifying any provider content.
