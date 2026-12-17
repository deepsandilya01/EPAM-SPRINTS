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
 * Circular RE:Flow transportation-mode emblem:
 * integrates Air (airplane), Road (truck), and Sea (cargo ship) routes
 * with unified charcoal-graphite, champagne-amber, and recovery-green colors
 * across both Light and Dark themes.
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
  const amberId = `reflow-amber-${uid}`;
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
          <stop offset="0%" stopColor="#272C28" />
          <stop offset="100%" stopColor="#141815" />
        </linearGradient>
        <linearGradient id={amberId} x1="16" y1="16" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#F3D49A" />
          <stop offset="100%" stopColor="#D99B43" />
        </linearGradient>
      </defs>

      {/* Medallion base + crisp circular ring */}
      <motion.circle
        cx="32"
        cy="32"
        r="29.5"
        fill={`url(#${medallionId})`}
        stroke={`url(#${amberId})`}
        strokeWidth="2.2"
        initial={shouldAnimate ? { pathLength: 0.2, opacity: 0.6 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.48, ease: [0.22, 1, 0.36, 1] }}
      />

      {/* Subtle internal logistics orbit ring */}
      <circle
        cx="32"
        cy="32"
        r="24"
        stroke="#F3D49A"
        strokeOpacity="0.18"
        strokeWidth="1"
      />

      {/* 1. Air Corridor & Airplane */}
      <motion.path
        d="M14 23.5 C21 15.5, 34 12.5, 48.5 18.5"
        stroke="#F4F1EB"
        strokeOpacity="0.45"
        strokeWidth="1.4"
        strokeDasharray="2.5 2.5"
        strokeLinecap="round"
        initial={shouldAnimate ? { pathLength: 0, opacity: 0 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.42, delay: 0.08, ease: "easeOut" }}
      />
      <motion.g
        initial={shouldAnimate ? { x: -4, y: 1.5, opacity: 0 } : false}
        animate={{ x: 0, y: 0, opacity: 1 }}
        transition={{ duration: 0.38, delay: 0.14, ease: [0.22, 1, 0.36, 1] }}
      >
        <g transform="translate(36.5 16.2) rotate(-14)">
          <path d="M-7.5 0 L4.5 -1.8 L8.5 0 L4.5 1.8 Z" fill="#F4F1EB" />
          <path d="M-1.8 -1.0 L-5.2 -7.2 L-2.1 -7.2 L2.4 -1.0 Z" fill={`url(#${amberId})`} />
          <path d="M-1.8 1.0 L-5.2 7.2 L-2.1 7.2 L2.4 1.0 Z" fill={`url(#${amberId})`} />
          <path d="M-6.2 0 L-8.6 -3.2 L-6.7 -3.2 L-4.4 0 Z" fill="#F4F1EB" />
        </g>
      </motion.g>

      {/* 2. Road Corridor & Truck */}
      <motion.path
        d="M12.5 35 H51.5"
        stroke="#E7B45F"
        strokeOpacity="0.5"
        strokeWidth="1.5"
        strokeLinecap="round"
        initial={shouldAnimate ? { pathLength: 0, opacity: 0 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.38, delay: 0.16, ease: "easeOut" }}
      />
      <motion.g
        initial={shouldAnimate ? { x: -5, opacity: 0 } : false}
        animate={{ x: 0, opacity: 1 }}
        transition={{ duration: 0.38, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
      >
        <rect x="18" y="25.5" width="13.5" height="7.4" rx="1.3" fill={`url(#${amberId})`} />
        <path d="M32.4 27.1 H37.8 L41.4 30.2 V32.9 H32.4 Z" fill="#F4F1EB" />
        <path d="M34.1 28.4 H37.2 L39.2 30.2 H34.1 Z" fill="#1C201D" />
        <circle cx="22.2" cy="34.2" r="2.1" fill="#F4F1EB" stroke="#1C201D" strokeWidth="1.1" />
        <circle cx="37.4" cy="34.2" r="2.1" fill="#F4F1EB" stroke="#1C201D" strokeWidth="1.1" />
      </motion.g>

      {/* 3. Sea Corridor & Cargo Ship */}
      <motion.path
        d="M14.5 47.6 Q20.5 45.2 26.5 47.6 T38.5 47.6 T50 47.6"
        stroke="#5BC489"
        strokeWidth="1.8"
        strokeLinecap="round"
        initial={shouldAnimate ? { pathLength: 0, opacity: 0 } : false}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.42, delay: 0.22, ease: "easeOut" }}
      />
      <motion.g
        initial={shouldAnimate ? { x: -4, opacity: 0 } : false}
        animate={{ x: 0, opacity: 1 }}
        transition={{ duration: 0.38, delay: 0.26, ease: [0.22, 1, 0.36, 1] }}
      >
        <path d="M19.5 41.8 H44.8 L42.2 46.1 H22.1 Z" fill="#F4F1EB" />
        <rect x="23.2" y="38.5" width="4.5" height="3.1" rx="0.6" fill="#E7B45F" />
        <rect x="28.4" y="38.5" width="4.5" height="3.1" rx="0.6" fill="#D99B43" />
        <rect x="34.1" y="37.6" width="5.2" height="4.0" rx="0.7" fill="#F3D49A" />
      </motion.g>

      {/* Multimodal Relay Waypoint Nodes */}
      <circle cx="14" cy="23.5" r="2.0" fill="#F4F1EB" />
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
    : isSidebar && collapsed
      ? "h-9 w-9"
      : isSidebar
        ? "h-9 w-9"
        : isFooter
          ? "h-10 w-10"
          : "h-10 w-10 sm:h-11 sm:w-11";

  const content = (
    <span
      className={cn(
        "group/logo inline-flex items-center",
        isPreloader ? "flex-col gap-3.5" : "gap-2.5",
        className
      )}
    >
      <motion.span
        whileHover={isPreloader || prefersReducedMotion ? undefined : { scale: 1.05 }}
        transition={{ duration: 0.18, ease: "easeOut" }}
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
              "block font-semibold tracking-tight text-ink transition-colors group-hover/logo:text-accent-label",
              isPreloader
                ? "text-2xl tracking-[-0.025em]"
                : isSidebar
                  ? "text-base"
                  : "text-[17px]"
            )}
          >
            RE:Flow
          </span>
          {subtitle ? (
            <span className="mt-0.5 block text-[10px] font-medium tracking-wide text-ink-muted">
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
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      className="inline-flex items-center"
    >
      {content}
    </motion.span>
  );
}
