"use client";

import { useMemo } from "react";

import { useTheme } from "@/shared/theme/ThemeProvider";
import { cn } from "@/shared/utils/format";

interface OperationalRadialGaugeProps {
  percent: number;
  headline: string;
  sublabel: string;
  statusLabel: string;
  tone: "feasible" | "warning" | "danger";
  stats: Array<{ label: string; value: string }>;
  className?: string;
}

export function OperationalRadialGauge({
  percent,
  headline,
  sublabel,
  statusLabel,
  tone,
  stats,
  className,
}: OperationalRadialGaugeProps) {
  const { theme } = useTheme();
  const isDark = theme === "dark";

  const clampedPct = Math.max(0, Math.min(100, percent));

  const toneColor = useMemo(() => {
    if (tone === "danger") return isDark ? "#F87171" : "#B91C1C";
    if (tone === "warning") return isDark ? "#FF6B35" : "#C93600";
    return isDark ? "#4ADE80" : "#15803D";
  }, [isDark, tone]);

  const trackColor = isDark ? "rgba(255, 252, 247, 0.14)" : "rgba(0, 0, 0, 0.12)";
  const needleColor = isDark ? "#F5F3F1" : "#000000";

  // Semicircle from 180deg (left) to 0deg (right) centered at (110, 108)
  const cx = 110;
  const cy = 108;
  const radius = 80;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - clampedPct / 100);

  // Needle endpoint at angle theta = PI * (1 - clampedPct / 100)
  const needleAngle = Math.PI * (1 - clampedPct / 100);
  const needleInnerR = 24;
  const needleOuterR = 64;
  const nx1 = cx + Math.cos(needleAngle) * needleInnerR;
  const ny1 = cy - Math.sin(needleAngle) * needleInnerR;
  const nx2 = cx + Math.cos(needleAngle) * needleOuterR;
  const ny2 = cy - Math.sin(needleAngle) * needleOuterR;

  return (
    <div className={cn("flex h-full flex-col justify-between gap-4", className)}>
      <div className="flex flex-col items-center justify-center pt-1">
        <div className="relative flex w-full max-w-[248px] flex-col items-center">
          <svg
            viewBox="0 0 220 128"
            className="w-full overflow-visible"
            role="img"
            aria-label={`${statusLabel}: ${headline}`}
          >
            {/* Outer dashed tick arc matching V40 dial */}
            <path
              d={`M ${cx - 90} ${cy} A 90 90 0 0 1 ${cx + 90} ${cy}`}
              fill="none"
              stroke={trackColor}
              strokeWidth="2"
              strokeDasharray="2 5.5"
              strokeOpacity="0.8"
            />
            {/* Background track arc */}
            <path
              d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy}`}
              fill="none"
              stroke={trackColor}
              strokeWidth="12"
              strokeLinecap="round"
            />
            {/* Active value arc */}
            <path
              d={`M ${cx - radius} ${cy} A ${radius} ${radius} 0 0 1 ${cx + radius} ${cy}`}
              fill="none"
              stroke={toneColor}
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              style={{ transition: "stroke-dashoffset 240ms ease, stroke 200ms ease" }}
            />
            {/* Radial tick marks */}
            {[0, 0.25, 0.5, 0.75, 1].map((t) => {
              const a = Math.PI * (1 - t);
              return (
                <line
                  key={t}
                  x1={cx + Math.cos(a) * 63}
                  y1={cy - Math.sin(a) * 63}
                  x2={cx + Math.cos(a) * 68}
                  y2={cy - Math.sin(a) * 68}
                  stroke={trackColor}
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              );
            })}
            {/* V40 dial needle indicator */}
            <line
              x1={nx1}
              y1={ny1}
              x2={nx2}
              y2={ny2}
              stroke={needleColor}
              strokeWidth="2.5"
              strokeLinecap="round"
              style={{ transition: "all 240ms ease" }}
            />
            <circle cx={nx2} cy={ny2} r="3" fill={toneColor} />
          </svg>

          <div className="-mt-14 text-center">
            <p className="font-display text-3xl font-bold tracking-tight text-ink tabular-nums">
              {headline}
            </p>
            <p className="mt-0.5 text-[11px] font-medium text-ink-secondary">
              {sublabel}
            </p>
          </div>
        </div>

        <span
          className="mt-3.5 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[11px] font-semibold"
          style={{
            borderColor: `${toneColor}4D`,
            backgroundColor: `${toneColor}1A`,
            color: toneColor,
          }}
        >
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{ backgroundColor: toneColor }}
            aria-hidden="true"
          />
          {statusLabel}
        </span>
      </div>

      {/* Strictly 3 equal bottom stat boxes matching V40 */}
      <div className="grid grid-cols-3 gap-2">
        {stats.slice(0, 3).map((stat) => (
          <div
            key={stat.label}
            className="rounded-xl border border-hairline bg-elevated px-2.5 py-2.5 text-center"
          >
            <p className="font-display text-sm font-bold text-ink tabular-nums">
              {stat.value}
            </p>
            <p className="mt-0.5 truncate text-[10px] font-medium text-ink-secondary">
              {stat.label}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
