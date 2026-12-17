"use client";

import { motion } from "motion/react";
import { ExternalLink, MapPin, Star } from "lucide-react";
import { VIBE_LABELS, type PlaceSummary, type VibeAttribute } from "@/types/spontaneous";

interface PlaceCardProps {
  place: PlaceSummary;
  isSelected: boolean;
  onSelect: (place: PlaceSummary) => void;
  onHover: (placeId: number | null) => void;
}

function formatDistance(meters: number | null): string | null {
  if (meters === null) return null;
  if (meters < 1000) return `${Math.round(meters)} m`;
  return `${(meters / 1000).toFixed(1)} km`;
}

function formatPrice(priceLevel: number | null): string {
  if (priceLevel === null) return "N/A";
  if (priceLevel === 0) return "Free";
  return "$".repeat(Math.min(4, Math.max(1, priceLevel)));
}

export function PlaceCard({ place, isSelected, onSelect, onHover }: PlaceCardProps) {
  const distanceLabel = formatDistance(place.distance_meters);
  const topVibes = Object.entries(place.vibes)
    .filter((entry): entry is [VibeAttribute, number] => typeof entry[1] === "number" && entry[1] >= 0.55)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4);

  return (
    <motion.article
      layout
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      onMouseEnter={() => onHover(place.id)}
      onMouseLeave={() => onHover(null)}
      onClick={() => onSelect(place)}
      className={`group cursor-pointer rounded-2xl border p-5 transition ${
        isSelected
          ? "border-brand-primary bg-brand-surface shadow-lg shadow-brand-primary/15"
          : "border-brand-muted/25 bg-brand-surface/90 hover:border-brand-secondary/50"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-brand-bg px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wider text-brand-secondary">
              {place.category}
            </span>
            {place.compatibility_percent !== null && (
              <span className="rounded-full bg-brand-primary/20 px-2.5 py-0.5 text-xs font-semibold text-brand-primary">
                {place.compatibility_percent}% Match
              </span>
            )}
          </div>
          <h3 className="mt-2 text-lg font-semibold text-brand-text group-hover:text-brand-secondary">
            {place.name}
          </h3>
        </div>

        <div className="flex shrink-0 flex-col items-end text-right">
          {place.rating !== null && (
            <div className="inline-flex items-center gap-1 rounded-full bg-brand-bg px-2.5 py-1 text-xs font-semibold text-brand-text">
              <Star className="h-3.5 w-3.5 fill-brand-primary text-brand-primary" />
              <span>{place.rating.toFixed(1)}</span>
              {place.review_count !== null && (
                <span className="text-brand-muted">({place.review_count})</span>
              )}
            </div>
          )}
          <div className="mt-1.5 flex items-center gap-2 text-xs text-brand-muted">
            <span className="font-medium text-brand-secondary">{formatPrice(place.price_level)}</span>
            {distanceLabel && (
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3 w-3 text-brand-primary" />
                {distanceLabel}
              </span>
            )}
          </div>
        </div>
      </div>

      {place.match_labels.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {place.match_labels.map((label) => (
            <span
              key={label}
              className="rounded-full border border-brand-primary/35 bg-brand-primary/10 px-2.5 py-0.5 text-xs font-medium text-brand-secondary"
            >
              {label}
            </span>
          ))}
        </div>
      )}

      {place.description && (
        <p className="mt-3 line-clamp-2 text-sm leading-relaxed text-gray-200/90">
          {place.description}
        </p>
      )}

      {topVibes.length > 0 && (
        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {topVibes.map(([attr, score]) => (
            <div key={attr} className="rounded-xl bg-brand-bg/80 px-2.5 py-1.5">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-brand-muted">{VIBE_LABELS[attr]}</span>
                <span className="font-medium text-brand-text">{Math.round(score * 100)}%</span>
              </div>
              <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-brand-surface">
                <div
                  className="h-full rounded-full bg-brand-primary"
                  style={{ width: `${Math.round(score * 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="mt-4 flex items-center justify-between border-t border-brand-muted/15 pt-3 text-xs text-brand-muted">
        <span className="font-mono text-[11px]">H3: {place.h3_index}</span>
        {place.maps_url && (
          <a
            href={place.maps_url}
            target="_blank"
            rel="noopener noreferrer"
            onClick={(e) => e.stopPropagation()}
            className="inline-flex items-center gap-1 font-medium text-brand-secondary transition hover:text-brand-primary"
          >
            Open in Maps
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
    </motion.article>
  );
}
