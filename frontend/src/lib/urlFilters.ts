import {
  VIBE_ATTRIBUTES,
  type AIQueryResponse,
  type FilterState,
  type VibeAttribute,
} from "@/types/spontaneous";

export function aiOutputToSearchParams(
  ai: AIQueryResponse,
  coords: { lat: number; lon: number },
  rawQuery?: string,
  jobId?: string,
): URLSearchParams {
  const params = new URLSearchParams();
  params.set("lat", coords.lat.toFixed(6));
  params.set("lon", coords.lon.toFixed(6));
  if (rawQuery?.trim()) {
    params.set("q", rawQuery.trim());
  }
  if (jobId) {
    params.set("job_id", jobId);
  }
  if (ai.categories && ai.categories.length > 0) {
    params.set("categories", ai.categories.join(","));
  }
  if (ai.min_price_level !== undefined) {
    params.set("min_price", String(ai.min_price_level));
  }
  if (ai.max_price_level !== undefined) {
    params.set("max_price", String(ai.max_price_level));
  }
  if (ai.min_rating !== undefined) {
    params.set("min_rating", String(ai.min_rating));
  }
  if (ai.vibe_targets && Object.keys(ai.vibe_targets).length > 0) {
    params.set("vibes", JSON.stringify(ai.vibe_targets));
  }
  if (ai.vibe_weights && Object.keys(ai.vibe_weights).length > 0) {
    params.set("weights", JSON.stringify(ai.vibe_weights));
  }
  params.set("page", "1");
  return params;
}

export function filtersToSearchParams(filters: FilterState): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.lat !== null && filters.lon !== null) {
    params.set("lat", filters.lat.toFixed(6));
    params.set("lon", filters.lon.toFixed(6));
  }
  if (filters.query.trim()) {
    params.set("q", filters.query.trim());
  }
  if (filters.jobId) {
    params.set("job_id", filters.jobId);
  }
  if (filters.categories.length > 0) {
    params.set("categories", filters.categories.join(","));
  }
  if (filters.minPrice !== null) {
    params.set("min_price", String(filters.minPrice));
  }
  if (filters.maxPrice !== null) {
    params.set("max_price", String(filters.maxPrice));
  }
  if (filters.minRating !== null) {
    params.set("min_rating", String(filters.minRating));
  }
  if (filters.radiusMeters !== null) {
    params.set("radius", String(filters.radiusMeters));
  }
  const activeVibes = Object.entries(filters.vibeTargets).filter(
    ([, val]) => typeof val === "number",
  );
  if (activeVibes.length > 0) {
    params.set("vibes", JSON.stringify(Object.fromEntries(activeVibes)));
    const activeWeights = Object.fromEntries(
      activeVibes
        .map(([k]) => [k, filters.vibeWeights[k as VibeAttribute]])
        .filter(([, w]) => typeof w === "number"),
    );
    if (Object.keys(activeWeights).length > 0) {
      params.set("weights", JSON.stringify(activeWeights));
    }
  }
  params.set("page", String(filters.page));
  return params;
}

export function searchParamsToFilters(sp: URLSearchParams): FilterState {
  const latStr = sp.get("lat");
  const lonStr = sp.get("lon");
  const lat = latStr !== null && !Number.isNaN(Number(latStr)) ? Number(latStr) : null;
  const lon = lonStr !== null && !Number.isNaN(Number(lonStr)) ? Number(lonStr) : null;

  const cats = (sp.get("categories") || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  const minPriceStr = sp.get("min_price");
  const maxPriceStr = sp.get("max_price");
  const minRatingStr = sp.get("min_rating");
  const radiusStr = sp.get("radius");
  const pageStr = sp.get("page");

  let vibeTargets: Partial<Record<VibeAttribute, number>> = {};
  let vibeWeights: Partial<Record<VibeAttribute, number>> = {};

  try {
    const rawVibes = sp.get("vibes");
    if (rawVibes) {
      const parsed = JSON.parse(rawVibes) as Record<string, number>;
      for (const attr of VIBE_ATTRIBUTES) {
        if (typeof parsed[attr] === "number") {
          vibeTargets[attr] = Math.min(1, Math.max(0, parsed[attr]));
        }
      }
    }
  } catch {
    vibeTargets = {};
  }

  try {
    const rawWeights = sp.get("weights");
    if (rawWeights) {
      const parsed = JSON.parse(rawWeights) as Record<string, number>;
      for (const attr of VIBE_ATTRIBUTES) {
        if (typeof parsed[attr] === "number") {
          vibeWeights[attr] = Math.min(5, Math.max(0.1, parsed[attr]));
        }
      }
    }
  } catch {
    vibeWeights = {};
  }

  return {
    lat,
    lon,
    query: sp.get("q") || "",
    categories: cats,
    minPrice: minPriceStr !== null && !Number.isNaN(Number(minPriceStr)) ? Number(minPriceStr) : null,
    maxPrice: maxPriceStr !== null && !Number.isNaN(Number(maxPriceStr)) ? Number(maxPriceStr) : null,
    minRating:
      minRatingStr !== null && !Number.isNaN(Number(minRatingStr)) ? Number(minRatingStr) : null,
    radiusMeters:
      radiusStr !== null && !Number.isNaN(Number(radiusStr)) ? Number(radiusStr) : null,
    vibeTargets,
    vibeWeights,
    page: pageStr !== null && Number(pageStr) >= 1 ? Math.floor(Number(pageStr)) : 1,
    jobId: sp.get("job_id"),
  };
}
