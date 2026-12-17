import type {
  AIQueryResponse,
  CreateIngestionResponse,
  FilterState,
  PollJobResponse,
  PresenceUser,
  SearchResponse,
  SessionAuthResponse,
} from "@/types/spontaneous";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";

export function getWebSocketPresenceUrl(token: string): string {
  const base = WS_URL.replace(/\/$/, "");
  return `${base}/ws/presence?token=${encodeURIComponent(token)}`;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!response.ok) {
    const text = await response.text().catch(() => "");
    throw new Error(text || `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export async function createIngestion(
  latitude: number,
  longitude: number,
): Promise<CreateIngestionResponse> {
  return fetchJson<CreateIngestionResponse>("/create", {
    method: "POST",
    body: JSON.stringify({ latitude, longitude }),
  });
}

export async function pollIngestion(jobId: string): Promise<PollJobResponse> {
  return fetchJson<PollJobResponse>(`/poll/${encodeURIComponent(jobId)}`);
}

export async function parseAIQuery(query: string): Promise<AIQueryResponse> {
  return fetchJson<AIQueryResponse>("/ai", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export async function searchPlaces(filters: FilterState): Promise<SearchResponse> {
  const params = new URLSearchParams();
  if (filters.lat !== null && filters.lon !== null) {
    params.set("lat", String(filters.lat));
    params.set("lon", String(filters.lon));
  }
  if (filters.radiusMeters !== null) {
    params.set("radius_meters", String(filters.radiusMeters));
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
  const activeVibes = Object.entries(filters.vibeTargets).filter(
    ([, val]) => typeof val === "number",
  );
  if (activeVibes.length > 0) {
    params.set("vibe_targets", JSON.stringify(Object.fromEntries(activeVibes)));
    const activeWeights = Object.fromEntries(
      activeVibes.map(([k]) => [k, filters.vibeWeights[k as keyof typeof filters.vibeWeights] ?? 1]),
    );
    params.set("vibe_weights", JSON.stringify(activeWeights));
  }
  params.set("page", String(filters.page));

  return fetchJson<SearchResponse>(`/search?${params.toString()}`);
}

export async function createAuthSession(displayName: string): Promise<SessionAuthResponse> {
  return fetchJson<SessionAuthResponse>("/auth/session", {
    method: "POST",
    body: JSON.stringify({ display_name: displayName }),
  });
}

export async function fetchNearbyPresence(
  lat: number,
  lon: number,
  token: string,
): Promise<PresenceUser[]> {
  return fetchJson<PresenceUser[]>(`/presence/nearby?lat=${lat}&lon=${lon}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export async function blockPresenceUser(blockedUserId: string, token: string): Promise<void> {
  await fetchJson("/presence/block", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ blocked_user_id: blockedUserId }),
  });
}

export async function reportPresenceUser(
  reportedUserId: string,
  reason: string,
  token: string,
): Promise<void> {
  await fetchJson("/presence/report", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify({ reported_user_id: reportedUserId, reason }),
  });
}
