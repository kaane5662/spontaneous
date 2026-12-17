"use client";

import { motion, AnimatePresence } from "motion/react";
import { Sparkles } from "lucide-react";

const BRAND_LETTERS = "Spontaneous".split("");

interface SplashScreenProps {
  visible: boolean;
  onComplete: () => void;
}

export function SplashScreen({ visible, onComplete }: SplashScreenProps) {
  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          key="spontaneous-splash"
          initial={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.45, ease: "easeOut" } }}
          className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-brand-bg px-6"
        >
          <motion.div
            initial={{ scale: 0.85, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ duration: 0.4 }}
            className="mb-6 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-primary/15 ring-1 ring-brand-primary/40"
          >
            <Sparkles className="h-7 w-7 text-brand-primary" />
          </motion.div>

          <div
            className="flex items-center text-4xl font-bold tracking-tight text-brand-text sm:text-6xl"
            aria-label="Spontaneous"
          >
            {BRAND_LETTERS.map((char, idx) => (
              <motion.span
                key={`${char}-${idx}`}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{
                  delay: 0.15 + idx * 0.055,
                  duration: 0.28,
                  ease: "easeOut",
                }}
                className={idx === 0 ? "text-brand-primary" : "text-brand-text"}
              >
                {char}
              </motion.span>
            ))}
            <motion.span
              aria-hidden="true"
              animate={{ opacity: [1, 0, 1] }}
              transition={{ repeat: Infinity, duration: 0.8 }}
              className="ml-1 inline-block h-9 w-[3px] rounded-full bg-brand-primary sm:h-12"
            />
          </div>

          <motion.p
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.9, duration: 0.4 }}
            className="mt-4 text-sm tracking-wide text-brand-secondary/80"
          >
            Mood-first places around you
          </motion.p>

          <motion.button
            type="button"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.6 }}
            onClick={onComplete}
            className="mt-10 rounded-full border border-brand-muted/40 px-4 py-1.5 text-xs text-brand-muted transition hover:border-brand-secondary/60 hover:text-brand-text"
          >
            Skip intro
          </motion.button>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
