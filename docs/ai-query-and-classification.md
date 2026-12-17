# AI Query Parsing & Vibe Classification

## Natural-Language Query Parsing (`POST /ai`)

- Converts free-form prompts (e.g., *"Cozy aesthetic cafe for studying under $$"*) into an `AIQueryStructuredOutput` Pydantic schema using `openai_parse_natural_query` (or `mock_parse_natural_query` in development).
- Supported fields:
  - `categories`: subset of the 11 standardized categories (`restaurants`, `cafes`, `bars`, `nightclubs`, `parks`, `museums`, `libraries`, `bookstores`, `landmarks`, `shopping`, `entertainment`).
  - `min_price_level`, `max_price_level` (`0` = Free through `4` = `$$$$`).
  - `min_rating` (`0.0` to `5.0`).
  - `vibe_targets` (`0.0` to `1.0`) and optional `vibe_weights`.
- **Omission Rule**: Unspecified preferences are omitted (`exclude_none=True`) so the frontend only populates URL parameters for explicitly requested constraints.

## Place Vibe Classification (`ingest_h3_cell_task`)

- Executed inside the single `ingest_h3_cell_task` pipeline for places whose `content_hash` (SHA-256 of name, category, editorial summary, up to 5 reviews, rating, and price level) is new or changed since `last_classified_at`.
- Generates a concise grounded `description` and scores the 12 vibe attributes:
  `cozy`, `aesthetic`, `upscale`, `energy`, `crowded`, `romantic`, `social`, `family_friendly`, `productivity`, `entertainment`, `outdoor`, `scenic`.
- **Null-over-Invention Rule**: Attributes lacking supporting evidence in reviews or metadata are stored as `null` rather than invented.
- Protected by `acquire_provider_slot` (`concurrent_ai_requests: 5` in `settings.json`) and Celery automatic retries with exponential backoff.
