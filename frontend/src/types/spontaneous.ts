export const STANDARD_CATEGORIES = [
  "restaurants",
  "cafes",
  "bars",
  "nightclubs",
  "parks",
  "museums",
  "libraries",
  "bookstores",
  "landmarks",
  "shopping",
  "entertainment",
] as const;

export type StandardCategory = (typeof STANDARD_CATEGORIES)[number];

export const VIBE_ATTRIBUTES = [
  "cozy",
  "aesthetic",
  "upscale",
  "energy",
  "crowded",
  "romantic",
  "social",
  "family_friendly",
  "productivity",
  "entertainment",
  "outdoor",
  "scenic",
] as const;

export type VibeAttribute = (typeof VIBE_ATTRIBUTES)[number];

export const VIBE_LABELS: Record<VibeAttribute, string> = {
  cozy: "Cozy",
  aesthetic: "Aesthetic",
  upscale: "Upscale",
  energy: "Energy",
  crowded: "Crowded",
  romantic: "Romantic",
  social: "Social",
  family_friendly: "Family Friendly",
  productivity: "Productivity",
  entertainment: "Entertainment",
  outdoor: "Outdoor",
  scenic: "Scenic",
};

export interface PlaceSummary {
  id: number;
  external_place_id: string;
  name: string;
  category: string;
  description: string | null;
  maps_url: string | null;
  latitude: number;
  longitude: number;
  h3_index: string;
  rating: number | null;
  review_count: number | null;
  price_level: number | null;
  vibes: Partial<Record<VibeAttribute, number | null>>;
  distance_meters: number | null;
  match_score: number | null;
  compatibility_percent: number | null;
  match_labels: string[];
  last_classified_at: string | null;
}

export interface CreateIngestionResponse {
  job_id: string;
  status: string;
  center_h3_index: string;
  target_cells: string[];
  queued_cells: string[];
  cached_cells: string[];
}

export interface PollJobResponse {
  job_id: string;
  status: "pending" | "processing" | "completed" | "partial" | "failed";
  progress: number;
  total_cells: number;
  completed_cells: string[];
  failed_cells: string[];
  discovered_count: number;
  discovered_places: PlaceSummary[];
  error: string | null;
}

export interface AIQueryResponse {
  categories?: string[];
  min_price_level?: number;
  max_price_level?: number;
  min_rating?: number;
  vibe_targets?: Partial<Record<VibeAttribute, number>>;
  vibe_weights?: Partial<Record<VibeAttribute, number>>;
}

export interface SearchResponse {
  items: PlaceSummary[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  center_h3_index: string | null;
  searched_cells: string[];
}

export interface PresenceUser {
  user_id: string;
  display_name: string;
  h3_index: string;
  approx_lat: number;
  approx_lon: number;
  status_note: string | null;
  selected_place_id: number | null;
  updated_at: string;
}

export interface SessionAuthResponse {
  user_id: string;
  display_name: string;
  access_token: string;
  token_type: string;
}

export interface FilterState {
  lat: number | null;
  lon: number | null;
  query: string;
  categories: string[];
  minPrice: number | null;
  maxPrice: number | null;
  minRating: number | null;
  radiusMeters: number | null;
  vibeTargets: Partial<Record<VibeAttribute, number>>;
  vibeWeights: Partial<Record<VibeAttribute, number>>;
  page: number;
  jobId: string | null;
}
