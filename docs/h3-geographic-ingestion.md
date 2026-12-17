# H3 Geographic Ingestion & Shared Caching

## Spatial Grid Strategy

- User coordinates `(latitude, longitude)` are converted to Uber H3 cell IDs at `h3_resolution: 8` (configurable in `settings.json`).
- A k-ring disk (`h3.grid_disk`) with `neighboring_cell_depth: 1` selects the center cell plus its 6 immediate neighbors (7 cells total).
- Each cell's search circle `(center_lat, center_lon, radius_meters)` is calculated from the H3 cell center to its furthest boundary vertex (plus a 5% overlap buffer).

## Shared Coverage & Locking (`POST /create` & `GET /poll/{job_id}`)

For each `h3_index` in the neighbor disk, `POST /create`:
1. Acquires a per-cell Redis lock (`lock:ingest:h3:dispatch:{h3_index}`) before querying PostgreSQL to prevent race conditions across concurrent requests.
2. Checks `GeolocationIndex`:
   - If `status` is `completed`/`partial` and `last_ingested_at` is within `geographic_cache_expiration_hours` (`8` hours in `settings.json`), the cell is marked cached and reused.
   - If already `pending` or `processing` (in-flight), duplicate queuing is skipped.
   - If missing, expired, or `failed`, `GeolocationIndex` is upserted with `status = "pending"` and `(job_id, h3_index, h3_center_lon, h3_center_lat, h3_center_radius)` is enqueued onto `ingest_h3_cell_task`.
3. `GET /poll/{job_id}` returns `status`, `progress`, `completed_cells`, `failed_cells`, and discovered `Place` rows so partial results are available immediately.

## Single-Task Ingestion (`ingest_h3_cell_task`)

1. Marks `GeolocationIndex` as `processing`.
2. Calls `search_fn(h3_center_lat, h3_center_lon, h3_center_radius, 20)` (Google Places Nearby Search or mock) with residential/office/barber exclusions.
3. For each new or content-changed place (when provider licensing allows persistence), runs OpenAI structured classification (`classify_fn`) using the place details and reviews to populate `description` and the 12 vibe scores on `Place`.
4. Upserts the `Place` row into PostgreSQL.
5. Updates `GeolocationIndex` to `completed` (with `last_ingested_at`) or `failed`, and updates Redis job progress.
