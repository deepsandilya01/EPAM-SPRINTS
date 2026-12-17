"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";

import { BrandLogo } from "@/shared/components/BrandLogo";
import { cn } from "@/shared/utils/format";

interface BrandPreloaderProps {
  visible: boolean;
  message?: string;
  subtitle?: string;
  className?: string;
}

const MIN_INITIAL_PRELOADER_MS = 4200;

/**
 * Reusable branded RE:Flow preloader overlay.
 * Theme-aware across Light and Dark palettes.
 * Never displays fake percentage numbers or repeats on internal route navigation.
 */
export function BrandPreloader({
  visible,
  message = "Initializing supply-chain intelligence workspace…",
  subtitle = "Decision, Ripple & Recovery Platform",
  className,
}: BrandPreloaderProps) {
  return (
    <AnimatePresence>
      {visible ? (
        <motion.div
          key="reflow-preloader"
          role="status"
          aria-live="polite"
          aria-label={message}
          initial={{ opacity: 1 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, scale: 0.985 }}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          className={cn(
            "bg-page-gradient fixed inset-0 z-[100] flex items-center justify-center px-4",
            className
          )}
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0"
            style={{
              background:
                "radial-gradient(48% 46% at 50% 42%, var(--color-accent-soft) 0%, transparent 72%)",
            }}
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 8 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, y: -4 }}
            transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
            className="glass-surface relative flex w-full max-w-sm flex-col items-center gap-6 rounded-2xl border border-hairline px-7 pb-8 pt-10"
          >
            {/* Subtle animated circular orbital halo centered cleanly around the circular emblem */}
            <div className="relative flex flex-col items-center">
              <div className="pointer-events-none absolute -top-6 flex h-32 w-32 items-center justify-center sm:h-36 sm:w-36">
                <svg
                  aria-hidden="true"
                  viewBox="0 0 180 180"
                  className="h-full w-full opacity-75"
                  fill="none"
                >
                  <circle
                    cx="90"
                    cy="90"
                    r="82"
                    stroke="var(--color-accent-border)"
                    strokeWidth="1.25"
                    className="reflow-edge-flow"
                  />
                  <circle cx="14" cy="64" r="3.5" fill="var(--color-accent)" />
                  <circle cx="166" cy="116" r="3.5" fill="var(--color-feasible)" />
                  <circle cx="90" cy="8" r="2.75" fill="var(--color-border-strong)" />
                </svg>
              </div>

              <BrandLogo variant="preloader" subtitle={subtitle} animateEntrance />
            </div>

            <div className="w-full space-y-2.5 text-center">
              <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                <motion.div
                  aria-hidden="true"
                  initial={{ x: "-65%" }}
                  animate={{ x: "165%" }}
                  transition={{
                    duration: 1.25,
                    repeat: Infinity,
                    ease: "easeInOut",
                  }}
                  className="h-full w-2/5 rounded-full bg-accent"
                />
              </div>
              <p className="text-xs font-medium text-ink-secondary">{message}</p>
            </div>
          </motion.div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}

let initialBootDone = false;

/**
 * Displays the branded preloader strictly once on initial application load,
 * enforcing a minimum ~4.2s display window while waiting for actual DOM and font readiness.
 */
export function InitialAppPreloader() {
  const [visible, setVisible] = useState(() => !initialBootDone);

  useEffect(() => {
    if (initialBootDone) {
      setVisible(false);
      return;
    }

    let cancelled = false;
    let rafId = 0;
    let minTimerId = 0;

    const minDurationPromise = new Promise<void>((resolve) => {
      minTimerId = window.setTimeout(resolve, MIN_INITIAL_PRELOADER_MS);
    });

    const documentReadyPromise = new Promise<void>((resolve) => {
      const resolveAfterFonts = () => {
        if (document.fonts && typeof document.fonts.ready?.then === "function") {
          void document.fonts.ready.then(() => resolve(), () => resolve());
        } else {
          resolve();
        }
      };

      if (document.readyState === "complete") {
        resolveAfterFonts();
      } else {
        window.addEventListener("load", resolveAfterFonts, { once: true });
      }
    });

    void Promise.all([minDurationPromise, documentReadyPromise]).then(() => {
      if (cancelled) return;
      rafId = window.requestAnimationFrame(() => {
        if (cancelled) return;
        initialBootDone = true;
        setVisible(false);
      });
    });

    return () => {
      cancelled = true;
      window.clearTimeout(minTimerId);
      if (rafId) {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, []);

  return <BrandPreloader visible={visible} />;
}
