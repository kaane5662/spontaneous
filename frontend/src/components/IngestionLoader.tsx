"use client";

import { motion } from "motion/react";
import { AlertTriangle, Compass, RefreshCw, Sparkles } from "lucide-react";
import type { PollJobResponse } from "@/types/spontaneous";

interface IngestionLoaderProps {
  job: PollJobResponse | null;
  onViewPartial: () => void;
  onRetry: () => void;
  onCancel: () => void;
}

export function IngestionLoader({
  job,
  onViewPartial,
  onRetry,
  onCancel,
}: IngestionLoaderProps) {
  const progress = job?.progress ?? 8;
  const isFailed = job?.status === "failed";
  const hasPartial = (job?.discovered_count ?? 0) > 0;

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      className="mx-auto w-full max-w-lg rounded-3xl border border-brand-muted/25 bg-brand-surface p-8 text-center shadow-2xl"
    >
      <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-primary/15 ring-1 ring-brand-primary/40">
        {isFailed ? (
          <AlertTriangle className="h-8 w-8 text-brand-primary" />
        ) : (
          <motion.div
            animate={{ rotate: 360 }}
            transition={{ repeat: Infinity, duration: 4, ease: "linear" }}
          >
            <Compass className="h-8 w-8 text-brand-primary" />
          </motion.div>
        )}
      </div>

      <h2 className="text-2xl font-semibold tracking-tight text-brand-text">
        {isFailed ? "Discovery hit a snag" : "Finding your next adventure"}
      </h2>

      <p className="mt-2 text-sm text-brand-muted">
        {isFailed
          ? job?.error || "We could not complete place ingestion for your area."
          : "Scanning nearby H3 hexagons and analyzing place vibes in real time."}
      </p>

      <div className="mt-6">
        <div className="mb-2 flex items-center justify-between text-xs text-brand-secondary">
          <span>
            {job
              ? `${job.completed_cells.length} / ${job.total_cells} hex cells indexed`
              : "Initializing H3 neighborhood..."}
          </span>
          <span className="font-semibold text-brand-primary">{Math.round(progress)}%</span>
        </div>
        <div className="h-2.5 w-full overflow-hidden rounded-full bg-brand-bg">
          <motion.div
            className="h-full rounded-full bg-gradient-to-r from-brand-primary to-brand-secondary"
            initial={{ width: "5%" }}
            animate={{ width: `${Math.max(5, progress)}%` }}
            transition={{ duration: 0.4, ease: "easeOut" }}
          />
        </div>
      </div>

      {job && (
        <div className="mt-4 flex items-center justify-center gap-4 text-xs text-brand-muted">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-bg px-3 py-1 text-brand-text">
            <Sparkles className="h-3.5 w-3.5 text-brand-primary" />
            {job.discovered_count} places discovered
          </span>
          {job.failed_cells.length > 0 && (
            <span className="rounded-full bg-amber-500/15 px-3 py-1 text-amber-300">
              {job.failed_cells.length} cell(s) partial
            </span>
          )}
        </div>
      )}

      <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
        {hasPartial && (
          <button
            type="button"
            onClick={onViewPartial}
            className="rounded-full bg-brand-primary px-5 py-2.5 text-sm font-medium text-white shadow-lg shadow-brand-primary/25 transition hover:brightness-110"
          >
            View {job?.discovered_count} Partial Results
          </button>
        )}
        {isFailed && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-2 rounded-full bg-brand-primary px-5 py-2.5 text-sm font-medium text-white transition hover:brightness-110"
          >
            <RefreshCw className="h-4 w-4" />
            Retry Discovery
          </button>
        )}
        <button
          type="button"
          onClick={onCancel}
          className="rounded-full border border-brand-muted/40 px-4 py-2.5 text-sm text-brand-secondary transition hover:border-brand-secondary hover:text-white"
        >
          Back
        </button>
      </div>
    </motion.div>
  );
}
