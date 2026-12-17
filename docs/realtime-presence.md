# Real-Time Geographic Presence (`WS /ws/presence`)

## Privacy-First Design

- **Disabled by Default**: Location sharing is strictly opt-in and separate from location access used for place discovery.
- **Approximate Cell-Level Broadcasts**: Raw GPS coordinates sent in `enable` or `heartbeat` frames are converted immediately to the user's resolution-8 H3 index (`h3_index`) and cell center (`approx_lat`, `approx_lon`). Raw GPS coordinates are never stored in Redis or broadcast to other users.
- **Authentication**: Users authenticate via `POST /auth/session` to obtain a signed JWT bearer token before opening `/ws/presence?token=...`.

## Pub/Sub Channels & Heartbeat Expiration

- On `enable` or `heartbeat`, `enable_or_update_presence`:
  - Stores user presence in Redis (`presence:user:{user_id}`) with TTL = `presence_expiration_seconds` (90 seconds).
  - Subscribes the WebSocket to Redis Pub/Sub channels (`presence:channel:{h3_index}`) covering the user's current and neighboring H3 cells, updating subscriptions automatically as they move.
  - Broadcasts `join` and `update` events to nearby subscribers.
- On `disable` or WebSocket disconnect, presence is immediately deleted from Redis and a `leave` event is broadcast.

## Moderation: Blocking & Reporting

- `POST /presence/block` (and `DELETE /presence/block/{id}`) persists blocks in PostgreSQL (`user_blocks`) and caches them in Redis (`presence:blocks:{user_id}`). Blocking is enforced bidirectionally in both `GET /presence/nearby` and real-time WebSocket Pub/Sub forwarding.
- `POST /presence/report` logs abuse reports in PostgreSQL (`user_reports`) for review.
