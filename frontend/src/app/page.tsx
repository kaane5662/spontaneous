"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { motion } from "motion/react";
import {
  AlertCircle,
  ArrowRight,
  Compass,
  LocateFixed,
  MapPin,
  Sparkles,
} from "lucide-react";
import { SplashScreen } from "@/components/SplashScreen";
import { IngestionLoader } from "@/components/IngestionLoader";
import { createIngestion, parseAIQuery, pollIngestion } from "@/lib/api";
import { aiOutputToSearchParams } from "@/lib/urlFilters";
import type { AIQueryResponse, PollJobResponse } from "@/types/spontaneous";

const SUGGESTED_PROMPTS = [
  "Cozy aesthetic cafe for studying under $$",
  "Romantic upscale dinner with skyline views",
  "Lively outdoor bar to meet friends",
  "Quiet scenic park or bookstore to unwind",
];

const DEMO_CITIES = [
  { label: "San Francisco, CA", lat: 37.7749, lon: -122.4194 },
  { label: "New York, NY", lat: 40.7306, lon: -73.9866 },
  { label: "Austin, TX", lat: 30.2672, lon: -97.7431 },
];

const POLL_INTERVAL_MS = 2000;

export default function LandingPage() {
  const router = useRouter();
  const [showSplash, setShowSplash] = useState(true);
  const [query, setQuery] = useState("");
  const [coords, setCoords] = useState<{ lat: number; lon: number; label: string } | null>(null);
  const [locLoading, setLocLoading] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);

  const [isDiscovering, setIsDiscovering] = useState(false);
  const [pollJob, setPollJob] = useState<PollJobResponse | null>(null);
  const [discoveryError, setDiscoveryError] = useState<string | null>(null);

  const aiFiltersRef = useRef<AIQueryResponse>({});
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setShowSplash(false), 1650);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    };
  }, []);

  const requestLocation = () => {
    setLocationError(null);
    if (!navigator.geolocation) {
      setLocationError("Geolocation is not supported by your browser. Choose a demo city below.");
      return;
    }
    setLocLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({
          lat: pos.coords.latitude,
          lon: pos.coords.longitude,
          label: `${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`,
        });
        setLocLoading(false);
      },
      (err) => {
        setLocLoading(false);
        if (err.code === err.PERMISSION_DENIED) {
          setLocationError(
            "Location permission was denied. Enable browser location access or pick a demo city to preview discovery.",
          );
        } else {
          setLocationError("Unable to determine your GPS position. Try again or pick a demo city.");
        }
      },
      { enableHighAccuracy: false, timeout: 10000 },
    );
  };

  const navigateToPlaces = (jobId?: string) => {
    if (!coords) return;
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    const params = aiOutputToSearchParams(aiFiltersRef.current, coords, query, jobId);
    router.push(`/places?${params.toString()}`);
  };

  const startDiscovery = async (customPrompt?: string) => {
    if (!coords) return;
    const activeQuery = (customPrompt ?? query).trim();
    if (customPrompt) setQuery(customPrompt);

    setDiscoveryError(null);
    setIsDiscovering(true);
    setPollJob(null);

    try {
      const [ingestion, aiOutput] = await Promise.all([
        createIngestion(coords.lat, coords.lon),
        activeQuery ? parseAIQuery(activeQuery) : Promise.resolve<AIQueryResponse>({}),
      ]);
      aiFiltersRef.current = aiOutput;

      if (ingestion.status === "completed") {
        navigateToPlaces(ingestion.job_id);
        return;
      }

      const checkStatus = async () => {
        try {
          const status = await pollIngestion(ingestion.job_id);
          setPollJob(status);
          if (status.status === "completed" || status.status === "partial") {
            navigateToPlaces(ingestion.job_id);
          } else if (status.status === "failed") {
            if (pollTimerRef.current) {
              clearInterval(pollTimerRef.current);
              pollTimerRef.current = null;
            }
          }
        } catch (err) {
          setDiscoveryError(err instanceof Error ? err.message : "Failed to poll job status");
          if (pollTimerRef.current) {
            clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
          }
        }
      };

      await checkStatus();
      pollTimerRef.current = setInterval(checkStatus, POLL_INTERVAL_MS);
    } catch (err) {
      setDiscoveryError(err instanceof Error ? err.message : "Discovery could not be started");
      setIsDiscovering(false);
    }
  };

  return (
    <>
      <SplashScreen visible={showSplash} onComplete={() => setShowSplash(false)} />

      <main className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-brand-bg px-5 py-12">
        {/* Ambient background glow */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-40 left-1/2 h-[420px] w-[720px] -translate-x-1/2 rounded-full bg-brand-primary/15 blur-[130px]"
        />

        {isDiscovering ? (
          <div className="relative z-10 w-full max-w-xl">
            <IngestionLoader
              job={pollJob}
              onViewPartial={() => navigateToPlaces(pollJob?.job_id)}
              onRetry={() => startDiscovery()}
              onCancel={() => {
                if (pollTimerRef.current) clearInterval(pollTimerRef.current);
                setIsDiscovering(false);
              }}
            />
            {discoveryError && (
              <p className="mt-4 text-center text-sm text-red-400">{discoveryError}</p>
            )}
          </div>
        ) : (
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="relative z-10 mx-auto flex w-full max-w-2xl flex-col items-center text-center"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-brand-primary/35 bg-brand-surface px-4 py-1.5 text-xs font-medium text-brand-secondary">
              <Sparkles className="h-3.5 w-3.5 text-brand-primary" />
              H3 Spatial Indexing · AI Vibe Matching
            </div>

            <h1 className="mt-6 text-4xl font-bold tracking-tight text-brand-text sm:text-6xl">
              <span className="text-brand-primary">Spontaneous</span>
            </h1>

            <p className="mt-4 max-w-xl text-base leading-relaxed text-brand-secondary/85 sm:text-lg">
              Describe your mood, budget, or vibe in plain language. Discover nearby spots ranked
              mathematically for how you actually feel right now.
            </p>

            {/* Location access gate */}
            <div className="mt-7 w-full rounded-2xl border border-brand-muted/25 bg-brand-surface/90 p-4 text-left">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-primary/15">
                    <MapPin className="h-4 w-4 text-brand-primary" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-brand-text">
                      {coords ? "Discovery location ready" : "Location required for discovery"}
                    </p>
                    <p className="text-xs text-brand-muted">
                      {coords
                        ? `Using ${coords.label} (separate from optional social sharing)`
                        : "Grant location access to index nearby H3 hexagons"}
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={requestLocation}
                  disabled={locLoading}
                  className="inline-flex items-center gap-2 rounded-full bg-brand-primary px-4 py-2 text-xs font-semibold text-white transition hover:brightness-110 disabled:opacity-60"
                >
                  <LocateFixed className="h-3.5 w-3.5" />
                  {locLoading ? "Locating..." : coords ? "Update GPS" : "Enable Location"}
                </button>
              </div>

              {locationError && (
                <div className="mt-3 flex items-start gap-2 rounded-xl border border-red-400/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-400" />
                  <span>{locationError}</span>
                </div>
              )}

              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-brand-muted/15 pt-3 text-xs text-brand-muted">
                <span>Or preview in:</span>
                {DEMO_CITIES.map((city) => (
                  <button
                    key={city.label}
                    type="button"
                    onClick={() => {
                      setLocationError(null);
                      setCoords({ lat: city.lat, lon: city.lon, label: city.label });
                    }}
                    className={`rounded-full px-3 py-1 transition ${
                      coords?.label === city.label
                        ? "bg-brand-primary/25 text-brand-secondary ring-1 ring-brand-primary"
                        : "bg-brand-bg text-brand-muted hover:text-brand-text"
                    }`}
                  >
                    {city.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Natural-language query input */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                startDiscovery();
              }}
              className="mt-5 flex w-full flex-col gap-3 sm:flex-row"
            >
              <div className="relative flex-1">
                <Compass className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-brand-muted" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="e.g. Cozy aesthetic cafe to study, under $$..."
                  className="w-full rounded-2xl border border-brand-muted/30 bg-brand-surface py-3.5 pl-11 pr-4 text-sm text-brand-text placeholder:text-brand-muted focus:border-brand-primary focus:outline-none"
                />
              </div>

              <button
                type="submit"
                disabled={!coords}
                className="inline-flex items-center justify-center gap-2 rounded-2xl bg-brand-primary px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-brand-primary/25 transition hover:brightness-110 disabled:cursor-not-allowed disabled:bg-brand-muted/40 disabled:text-white/50 disabled:shadow-none"
              >
                Discover
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>

            {discoveryError && (
              <p className="mt-3 text-xs text-red-400">{discoveryError}</p>
            )}

            {/* Suggested prompts */}
            <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  disabled={!coords}
                  onClick={() => startDiscovery(prompt)}
                  className="rounded-full border border-brand-muted/30 bg-brand-surface/70 px-3.5 py-1.5 text-xs text-brand-secondary transition hover:border-brand-primary/60 hover:text-white disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </motion.div>
        )}
      </main>
    </>
  );
}
