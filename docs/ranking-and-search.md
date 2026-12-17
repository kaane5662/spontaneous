# Ranking & Search Engine (`GET /search`)

## Candidate Retrieval & Filtering

1. Maps requested `(lat, lon)` (or `h3_index`) to H3 cells and queries PostgreSQL using the B-tree index `ix_places_h3_index_btree` (`Place.h3_index.in_(searched_cells)`).
2. Applies SQL filters for standardized `categories`, `price_level` / `min_price` / `max_price`, and `min_rating`.
3. When `radius_meters` is specified, computes exact great-circle distance via `haversine_meters` and filters out places beyond the radius.

## Weighted Absolute-Difference Ranking

When one or more vibe targets are active:

```text
match_score = 1 - SUM(weight * ABS(actual - target)) / SUM(weight)
```

- **Missing Attribute Evidence Penalty**: If a place has `null` for a requested vibe attribute, its error term is `MISSING_ATTRIBUTE_PENALTY * weight` (`0.65 * weight`) so places with verified attribute coverage outrank places lacking evidence.
- **Ordering**:
  - With vibe preferences: `match_score` descending, then `rating` descending, then `distance_meters` ascending.
  - Without vibe preferences: `rating` descending, then `distance_meters` ascending.
- **Disabled Vibe Sliders**: Disabled vibe sliders on the frontend are omitted from `vibe_targets` and `vibe_weights` so they never influence ranking.

## Match Labels & Pagination

- `generate_match_labels` mathematically derives up to 4 concise tags (`Strong Match`, `Great for Studying`, `Romantic`, `Cozy`, `Aesthetic`, `Scenic`, `Lively Social`, `Hidden Gem`, `Top Rated`, etc.) from vibe thresholds, rating, and review count.
- Results are paginated at `10` places per page (`settings.json`).
