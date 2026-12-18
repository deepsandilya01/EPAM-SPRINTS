"use client";

import { useId } from "react";
import { motion, useReducedMotion } from "framer-motion";

import { cn } from "@/shared/utils/format";

export type BrandLogoVariant = "navbar" | "sidebar" | "preloader" | "footer";

interface BrandLogoProps {
  variant?: BrandLogoVariant;
  collapsed?: boolean;
  showWordmark?: boolean;
  subtitle?: string;
  animateEntrance?: boolean;
  className?: string;
}

/**
 * Circular RE:Flow industrial transportation emblem:
 * Midnight Slate base (#151F2A -> #263747), Burnished Copper ring/truck (#D58A60 -> #C9784E),
 * and Flow Teal sea corridor (#42A997).
 */
function CircularTransportEmblemSvg({
  sizeClass,
  animate,
}: {
  sizeClass: string;
  animate: boolean;
}) {
  const uid = useId().replace(/:/g, "");
  const medallionId = `reflow-medallion-${uid}`;
  const copperId = `reflow-copper-${uid}`;
  const prefersReducedMotion = useReducedMotion();
  const shouldAnimate = animate && !prefersReducedMotion;

  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className={cn("block shrink-0 select-none", sizeClass)}
    >
      <defs>
        <linearGradient id={medallionId} x1="10" y1="8" x2="54" y2="56" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#22201D" />
          <stop offset="100%" stopColor="#0E0D0C" />
        </linearGradient>
        <linearGradient id={copperId} x1="16" y1="16" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#F3D49A" />
          <stop offset="100%" stopColor="#E7B45F" />
        </linearGradient>
      </defs>

      <motion.circle
        cx="32"
        cy="32"
        r="29.5"
        fill={`url(#${medallionId})`}
        stroke={`url(#${copperId})`}
        strokeWidth="2.2"
        initial={shouldAnimate ? { pathLength: 0.25, opacity: 0.7 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
      />

      <circle
        cx="32"
        cy="32"
        r="24"
        stroke="#A9B5BF"
        strokeOpacity="0.22"
        strokeWidth="1"
      />

      {/* Air corridor & aircraft */}
      <motion.path
        d="M14 23.5 C21 15.5, 34 12.5, 48.5 18.5"
        stroke="#F1F4F6"
        strokeOpacity="0.48"
        strokeWidth="1.4"
        strokeDasharray="2.5 2.5"
        strokeLinecap="round"
        initial={shouldAnimate ? { pathLength: 0, opacity: 0 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.22, delay: 0.04, ease: "easeOut" }}
      />
      <motion.g
        initial={shouldAnimate ? { x: -3, y: 1, opacity: 0 } : false}
        animate={{ x: 0, y: 0, opacity: 1 }}
        transition={{ duration: 0.2, delay: 0.06, ease: [0.22, 1, 0.36, 1] }}
      >
        <g transform="translate(36.5 16.2) rotate(-14)">
          <path d="M-7.5 0 L4.5 -1.8 L8.5 0 L4.5 1.8 Z" fill="#F1F4F6" />
          <path d="M-1.8 -1.0 L-5.2 -7.2 L-2.1 -7.2 L2.4 -1.0 Z" fill={`url(#${copperId})`} />
          <path d="M-1.8 1.0 L-5.2 7.2 L-2.1 7.2 L2.4 1.0 Z" fill={`url(#${copperId})`} />
          <path d="M-6.2 0 L-8.6 -3.2 L-6.7 -3.2 L-4.4 0 Z" fill="#F1F4F6" />
        </g>
      </motion.g>

      {/* Road freight corridor & truck */}
      <path d="M12.5 35 H51.5" stroke="#E7B45F" strokeOpacity="0.55" strokeWidth="1.5" strokeLinecap="round" />
      <motion.g
        initial={shouldAnimate ? { x: -4, opacity: 0 } : false}
        animate={{ x: 0, opacity: 1 }}
        transition={{ duration: 0.2, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
      >
        <rect x="18" y="25.5" width="13.5" height="7.4" rx="1.3" fill={`url(#${copperId})`} />
        <path d="M32.4 27.1 H37.8 L41.4 30.2 V32.9 H32.4 Z" fill="#F1F4F6" />
        <path d="M34.1 28.4 H37.2 L39.2 30.2 H34.1 Z" fill="#151F2A" />
        <circle cx="22.2" cy="34.2" r="2.1" fill="#F1F4F6" stroke="#151F2A" strokeWidth="1.1" />
        <circle cx="37.4" cy="34.2" r="2.1" fill="#F1F4F6" stroke="#151F2A" strokeWidth="1.1" />
      </motion.g>

      {/* Sea corridor & vessel */}
      <motion.path
        d="M14.5 47.6 Q20.5 45.2 26.5 47.6 T38.5 47.6 T50 47.6"
        stroke="#5BC489"
        strokeWidth="1.8"
        strokeLinecap="round"
        initial={shouldAnimate ? { pathLength: 0, opacity: 0 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.22, delay: 0.12, ease: "easeOut" }}
      />
      <motion.g
        initial={shouldAnimate ? { x: -3, opacity: 0 } : false}
        animate={{ x: 0, opacity: 1 }}
        transition={{ duration: 0.2, delay: 0.14, ease: [0.22, 1, 0.36, 1] }}
      >
        <path d="M19.5 41.8 H44.8 L42.2 46.1 H22.1 Z" fill="#F5F3F1" />
        <rect x="23.2" y="38.5" width="4.5" height="3.1" rx="0.6" fill="#E7B45F" />
        <rect x="28.4" y="38.5" width="4.5" height="3.1" rx="0.6" fill="#F3D49A" />
        <rect x="34.1" y="37.6" width="5.2" height="4.0" rx="0.7" fill="#5BC489" />
      </motion.g>

      {/* Waypoint nodes */}
      <circle cx="14" cy="23.5" r="2.0" fill="#F5F3F1" />
      <circle cx="12.5" cy="35" r="2.1" fill="#E7B45F" />
      <circle cx="50" cy="47.6" r="2.1" fill="#5BC489" />
    </svg>
  );
}

export function BrandLogo({
  variant = "navbar",
  collapsed = false,
  showWordmark = true,
  subtitle,
  animateEntrance = false,
  className,
}: BrandLogoProps) {
  const isPreloader = variant === "preloader";
  const isSidebar = variant === "sidebar";
  const isFooter = variant === "footer";
  const prefersReducedMotion = useReducedMotion();

  const showText = showWordmark && !(isSidebar && collapsed);

  const emblemSizeClass = isPreloader
    ? "h-20 w-20 sm:h-24 sm:w-24"
    : isSidebar
      ? "h-8 w-8"
      : isFooter
        ? "h-10 w-10"
        : "h-9 w-9 sm:h-10 sm:w-10";

  const content = (
    <span
      className={cn(
        "group/logo inline-flex items-center",
        isPreloader ? "flex-col gap-3.5" : "gap-2.5",
        className
      )}
    >
      <motion.span
        whileHover={isPreloader || prefersReducedMotion ? undefined : { scale: 1.04 }}
        transition={{ duration: 0.16, ease: "easeOut" }}
        className="inline-flex shrink-0 items-center justify-center rounded-full shadow-sm"
      >
        <CircularTransportEmblemSvg sizeClass={emblemSizeClass} animate={animateEntrance} />
      </motion.span>

      {showText ? (
        <span
          className={cn(
            "min-w-0 leading-tight",
            isPreloader ? "text-center" : "text-left"
          )}
        >
          <span
            className={cn(
              "font-display block font-bold tracking-tight text-ink transition-colors group-hover/logo:text-accent-label",
              isPreloader
                ? "text-2xl tracking-[-0.025em]"
                : isSidebar
                  ? "text-sm"
                  : "text-base"
            )}
          >
            RE:Flow
          </span>
          {subtitle ? (
            <span className="mt-0.5 block truncate font-mono text-[10px] font-medium uppercase tracking-wider text-ink-secondary">
              {subtitle}
            </span>
          ) : null}
        </span>
      ) : null}
    </span>
  );

  if (!animateEntrance || prefersReducedMotion) {
    return content;
  }

  return (
    <motion.span
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
      className="inline-flex items-center"
    >
      {content}
    </motion.span>
  );
}
