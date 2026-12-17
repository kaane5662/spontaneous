"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Map as MapIcon,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { PlaceCard } from "@/components/PlaceCard";
import { SocialPresencePanel } from "@/components/SocialPresencePanel";
import { parseAIQuery, searchPlaces } from "@/lib/api";
import { aiOutputToSearchParams, filtersToSearchParams, searchParamsToFilters } from "@/lib/urlFilters";
import {
  STANDARD_CATEGORIES,
  VIBE_ATTRIBUTES,
  VIBE_LABELS,
  type FilterState,
  type PlaceSummary,
  type PresenceUser,
  type SearchResponse,
  type VibeAttribute,
} from "@/types/spontaneous";

const MapOverlay = dynamic(() => import("@/components/MapOverlay"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[420px] items-center justify-center rounded-2xl border border-brand-muted/25 bg-brand-surface text-xs text-brand-muted lg:h-[640px]">
      Loading interactive map...
    </div>
  ),
});

const PRICE_TIERS = [
  { label: "Free", value: 0 },
  { label: "$", value: 1 },
  { label: "$$", value: 2 },
  { label: "$$$", value: 3 },
  { label: "$$$$", value: 4 },
];

function PlacesContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const filters = useMemo(
    () => searchParamsToFilters(new URLSearchParams(searchParams.toString())),
    [searchParams],
  );

  const [aiInput, setAiInput] = useState(filters.query);
  const [aiLoading, setAiLoading] = useState(false);

  const [results, setResults] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedPlace, setSelectedPlace] = useState<PlaceSummary | null>(null);
  const [hoveredPlaceId, setHoveredPlaceId] = useState<number | null>(null);
  const [showMap, setShowMap] = useState(true);
  const [showFilters, setShowFilters] = useState(true);
  const [presenceUsers, setPresenceUsers] = useState<PresenceUser[]>([]);

  const updateFilters = useCallback(
    (updater: (prev: FilterState) => FilterState) => {
      const next = updater(filters);
      const nextParams = filtersToSearchParams(next);
      router.replace(`/places?${nextParams.toString()}`, { scroll: false });
    },
    [filters, router],
  );

  useEffect(() => {
    let active = true;
    async function load() {
      if (filters.lat === null || filters.lon === null) {
        setLoading(false);
        setResults(null);
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const data = await searchPlaces(filters);
        if (active) {
          setResults(data);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load places");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [filters]);

  const handleAIRefine = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!aiInput.trim() || filters.lat === null || filters.lon === null) return;
    setAiLoading(true);
    try {
      const parsed = await parseAIQuery(aiInput.trim());
      const nextParams = aiOutputToSearchParams(
        parsed,
        { lat: filters.lat, lon: filters.lon },
        aiInput.trim(),
        filters.jobId || undefined,
      );
      router.replace(`/places?${nextParams.toString()}`, { scroll: false });
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI query failed");
    } finally {
      setAiLoading(false);
    }
  };

  const toggleCategory = (cat: string) => {
    updateFilters((prev) => {
      const exists = prev.categories.includes(cat);
      return {
        ...prev,
        page: 1,
        categories: exists ? prev.categories.filter((c) => c !== cat) : [...prev.categories, cat],
      };
    });
  };

  const toggleVibeSlider = (attr: VibeAttribute) => {
    updateFilters((prev) => {
      const nextTargets = { ...prev.vibeTargets };
      const nextWeights = { ...prev.vibeWeights };
      if (typeof nextTargets[attr] === "number") {
        // Disabled vibe sliders are deleted completely so they do not affect ranking
        delete nextTargets[attr];
        delete nextWeights[attr];
      } else {
        nextTargets[attr] = 0.8;
        nextWeights[attr] = 1.0;
      }
      return {
        ...prev,
        page: 1,
        vibeTargets: nextTargets,
        vibeWeights: nextWeights,
      };
    });
  };

  const setVibeValue = (attr: VibeAttribute, value: number) => {
    updateFilters((prev) => ({
      ...prev,
      page: 1,
      vibeTargets: { ...prev.vibeTargets, [attr]: value },
    }));
  };

  const resetAllFilters = () => {
    updateFilters((prev) => ({
      ...prev,
      query: "",
      categories: [],
      minPrice: null,
      maxPrice: null,
      minRating: null,
      radiusMeters: null,
      vibeTargets: {},
      vibeWeights: {},
      page: 1,
    }));
    setAiInput("");
  };

  if (filters.lat === null || filters.lon === null) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center bg-brand-bg px-6 text-center">
        <div className="max-w-md rounded-3xl border border-brand-muted/25 bg-brand-surface p-8">
          <AlertTriangle className="mx-auto h-10 w-10 text-brand-primary" />
          <h1 className="mt-4 text-xl font-semibold text-brand-text">
            Location coordinates required
          </h1>
          <p className="mt-2 text-sm text-brand-muted">
            Return to the landing page to enable location access or pick a preview city.
          </p>
          <Link
            href="/"
            className="mt-6 inline-flex items-center gap-2 rounded-full bg-brand-primary px-5 py-2.5 text-sm font-semibold text-white"
          >
            <ArrowLeft className="h-4 w-4" />
            Go to Landing Page
          </Link>
        </div>
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-brand-bg text-brand-text">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-brand-muted/20 bg-brand-bg/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-full border border-brand-muted/30 px-3 py-1.5 text-xs text-brand-secondary transition hover:border-brand-primary hover:text-white"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Home
            </Link>
            <span className="text-lg font-bold tracking-tight">
              <span className="text-brand-primary">Spontaneous</span>
            </span>
          </div>

          <form onSubmit={handleAIRefine} className="flex flex-1 items-center gap-2 sm:max-w-md">
            <div className="relative flex-1">
              <Sparkles className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-brand-primary" />
              <input
                type="text"
                value={aiInput}
                onChange={(e) => setAiInput(e.target.value)}
                placeholder="Refine with AI (e.g. quiet cozy spot)..."
                className="w-full rounded-full border border-brand-muted/30 bg-brand-surface py-1.5 pl-9 pr-3 text-xs text-brand-text placeholder:text-brand-muted focus:border-brand-primary focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={aiLoading}
              className="rounded-full bg-brand-primary px-3.5 py-1.5 text-xs font-semibold text-white transition hover:brightness-110 disabled:opacity-50"
            >
              {aiLoading ? "..." : "Apply"}
            </button>
          </form>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowFilters((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full border border-brand-muted/30 bg-brand-surface px-3 py-1.5 text-xs text-brand-secondary hover:border-brand-primary"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Filters
            </button>
            <button
              type="button"
              onClick={() => setShowMap((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition ${
                showMap
                  ? "bg-brand-primary text-white"
                  : "border border-brand-muted/30 bg-brand-surface text-brand-secondary"
              }`}
            >
              <MapIcon className="h-3.5 w-3.5" />
              Map
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {/* Social Presence Panel (opt-in, off by default) */}
        <SocialPresencePanel
          lat={filters.lat}
          lon={filters.lon}
          selectedPlaceId={selectedPlace?.id ?? null}
          onUsersChange={setPresenceUsers}
        />

        {/* Filters & Vibe Sliders */}
        {showFilters && (
          <section className="rounded-2xl border border-brand-muted/25 bg-brand-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-brand-text">
                Filters & Optional Vibe Sliders
              </h2>
              <button
                type="button"
                onClick={resetAllFilters}
                className="inline-flex items-center gap-1 text-xs text-brand-secondary hover:text-brand-primary"
              >
                <RotateCcw className="h-3 w-3" />
                Reset all
              </button>
            </div>

            {/* Categories */}
            <div className="mt-4">
              <p className="mb-2 text-xs font-medium text-brand-muted">Categories</p>
              <div className="flex flex-wrap gap-1.5">
                {STANDARD_CATEGORIES.map((cat) => {
                  const active = filters.categories.includes(cat);
                  return (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => toggleCategory(cat)}
                      className={`rounded-full px-3 py-1 text-xs capitalize transition ${
                        active
                          ? "bg-brand-primary font-semibold text-white"
                          : "bg-brand-bg text-brand-secondary hover:text-white"
                      }`}
                    >
                      {cat}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Price & Rating */}
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div>
                <p className="mb-2 text-xs font-medium text-brand-muted">Max Price</p>
                <div className="flex flex-wrap gap-1.5">
                  {PRICE_TIERS.map((tier) => {
                    const active = filters.maxPrice === tier.value;
                    return (
                      <button
                        key={tier.value}
                        type="button"
                        onClick={() =>
                          updateFilters((prev) => ({
                            ...prev,
                            page: 1,
                            maxPrice: active ? null : tier.value,
                          }))
                        }
                        className={`rounded-full px-3 py-1 text-xs transition ${
                          active
                            ? "bg-brand-primary font-semibold text-white"
                            : "bg-brand-bg text-brand-secondary hover:text-white"
                        }`}
                      >
                        {tier.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <p className="mb-2 text-xs font-medium text-brand-muted">Minimum Rating</p>
                <div className="flex flex-wrap gap-1.5">
                  {[null, 3.5, 4.0, 4.5].map((r) => {
                    const active = filters.minRating === r;
                    return (
                      <button
                        key={String(r)}
                        type="button"
                        onClick={() =>
                          updateFilters((prev) => ({
                            ...prev,
                            page: 1,
                            minRating: r,
                          }))
                        }
                        className={`rounded-full px-3 py-1 text-xs transition ${
                          active
                            ? "bg-brand-primary font-semibold text-white"
                            : "bg-brand-bg text-brand-secondary hover:text-white"
                        }`}
                      >
                        {r === null ? "Any" : `${r.toFixed(1)}+`}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* 12 Optional Vibe Sliders */}
            <div className="mt-5 border-t border-brand-muted/15 pt-4">
              <p className="mb-3 text-xs text-brand-muted">
                Toggle individual vibes to rank by mood. Disabled sliders do not affect ranking.
              </p>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {VIBE_ATTRIBUTES.map((attr) => {
                  const enabled = typeof filters.vibeTargets[attr] === "number";
                  const value = filters.vibeTargets[attr] ?? 0.8;
                  return (
                    <div
                      key={attr}
                      className={`rounded-xl border p-3 transition ${
                        enabled
                          ? "border-brand-primary/50 bg-brand-bg"
                          : "border-brand-muted/15 bg-brand-bg/50 opacity-75"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-brand-text">
                          <input
                            type="checkbox"
                            checked={enabled}
                            onChange={() => toggleVibeSlider(attr)}
                            className="h-3.5 w-3.5 accent-brand-primary"
                          />
                          {VIBE_LABELS[attr]}
                        </label>
                        <span className="font-mono text-[11px] text-brand-secondary">
                          {enabled ? `${Math.round(value * 100)}%` : "Off"}
                        </span>
                      </div>
                      <input
                        type="range"
                        min={0}
                        max={1}
                        step={0.05}
                        disabled={!enabled}
                        value={value}
                        onChange={(e) => setVibeValue(attr, Number(e.target.value))}
                        className="spontaneous-slider mt-2 w-full cursor-pointer disabled:cursor-not-allowed disabled:opacity-40"
                      />
                    </div>
                  );
                })}
              </div>
            </div>
          </section>
        )}

        {/* Results + Map Grid */}
        <div className={`grid gap-6 ${showMap ? "lg:grid-cols-12" : "grid-cols-1"}`}>
          <section className={showMap ? "space-y-4 lg:col-span-7" : "space-y-4"}>
            <div className="flex items-center justify-between text-xs text-brand-muted">
              <span>
                {loading
                  ? "Searching nearby H3 cells..."
                  : `${results?.total ?? 0} places found · Page ${results?.page ?? 1} of ${
                      Math.max(1, results?.total_pages ?? 1)
                    }`}
              </span>
              {results?.center_h3_index && (
                <span className="font-mono text-[11px]">Center H3: {results.center_h3_index}</span>
              )}
            </div>

            {error && (
              <div className="rounded-2xl border border-red-400/30 bg-red-500/10 p-5 text-sm text-red-200">
                <p className="font-semibold">Something went wrong loading places</p>
                <p className="mt-1 text-xs">{error}</p>
              </div>
            )}

            {!loading && !error && results && results.items.length === 0 && (
              <div className="rounded-2xl border border-brand-muted/25 bg-brand-surface p-8 text-center">
                <p className="text-base font-semibold text-brand-text">
                  No places matched your current filters
                </p>
                <p className="mt-1 text-xs text-brand-muted">
                  Try widening your price range, clearing categories, or adjusting vibe sliders.
                </p>
                <button
                  type="button"
                  onClick={resetAllFilters}
                  className="mt-4 rounded-full bg-brand-primary px-4 py-2 text-xs font-semibold text-white"
                >
                  Reset Filters
                </button>
              </div>
            )}

            <div className="space-y-3">
              {results?.items.map((place) => (
                <PlaceCard
                  key={place.id}
                  place={place}
                  isSelected={selectedPlace?.id === place.id}
                  onSelect={(p) => setSelectedPlace(p)}
                  onHover={(id) => setHoveredPlaceId(id)}
                />
              ))}
            </div>

            {/* Pagination (10 per page) */}
            {results && results.total_pages > 1 && (
              <div className="flex items-center justify-between pt-2">
                <button
                  type="button"
                  disabled={filters.page <= 1}
                  onClick={() => updateFilters((prev) => ({ ...prev, page: prev.page - 1 }))}
                  className="inline-flex items-center gap-1 rounded-full border border-brand-muted/30 bg-brand-surface px-4 py-2 text-xs text-brand-secondary disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Previous
                </button>
                <span className="text-xs text-brand-muted">
                  Page {results.page} / {results.total_pages}
                </span>
                <button
                  type="button"
                  disabled={filters.page >= results.total_pages}
                  onClick={() => updateFilters((prev) => ({ ...prev, page: prev.page + 1 }))}
                  className="inline-flex items-center gap-1 rounded-full border border-brand-muted/30 bg-brand-surface px-4 py-2 text-xs text-brand-secondary disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </section>

          {showMap && (
            <aside className="lg:col-span-5">
              <div className="lg:sticky lg:top-20">
                <MapOverlay
                  centerLat={filters.lat}
                  centerLon={filters.lon}
                  places={results?.items ?? []}
                  presenceUsers={presenceUsers}
                  selectedPlaceId={selectedPlace?.id ?? null}
                  hoveredPlaceId={hoveredPlaceId}
                  onSelectPlace={(p) => setSelectedPlace(p)}
                />
              </div>
            </aside>
          )}
        </div>
      </main>
    </div>
  );
}

export default function PlacesPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-brand-bg text-sm text-brand-muted">
          Loading Spontaneous discovery...
        </div>
      }
    >
      <PlacesContent />
    </Suspense>
  );
}
