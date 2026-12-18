"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, ChevronDown, Moon, Sun } from "lucide-react";

import { useTheme, type ThemeMode } from "@/shared/theme/ThemeProvider";
import { cn } from "@/shared/utils/format";

interface ThemeToggleProps {
  compact?: boolean;
  className?: string;
}

const THEME_OPTIONS: Array<{
  value: ThemeMode;
  label: string;
  description: string;
  icon: typeof Sun;
}> = [
  {
    value: "light",
    label: "Light",
    description: "Warm ivory & monochrome CTA",
    icon: Sun,
  },
  {
    value: "dark",
    label: "Dark",
    description: "Obsidian warm carbon & ivory",
    icon: Moon,
  },
];

export function ThemeToggle({ compact = false, className }: ThemeToggleProps) {
  const { theme, mounted, setTheme } = useTheme();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);

  const activeTheme: ThemeMode = mounted ? theme : "light";
  const ActiveIcon = activeTheme === "dark" ? Moon : Sun;

  useEffect(() => {
    if (!open) return;

    const onPointerDown = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        buttonRef.current?.focus();
      }
    };

    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className={cn("relative inline-block", className)}>
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Theme: ${activeTheme === "dark" ? "Dark" : "Light"}`}
        className={cn(
          "glass-secondary inline-flex h-9 items-center gap-1.5 rounded-lg border border-hairline px-2.5 text-xs font-medium text-ink transition-colors hover:border-hairline-strong hover:bg-subtle/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
          compact && "px-2 sm:px-2.5"
        )}
      >
        <ActiveIcon
          className="h-3.5 w-3.5 shrink-0 text-accent-label"
          aria-hidden="true"
        />
        <span className={cn(compact ? "hidden sm:inline" : "inline")}>
          {activeTheme === "dark" ? "Dark" : "Light"}
        </span>
        <ChevronDown
          className={cn(
            "h-3 w-3 shrink-0 text-ink-muted transition-transform duration-150",
            open && "rotate-180"
          )}
          aria-hidden="true"
        />
      </button>

      <AnimatePresence>
        {open ? (
          <motion.div
            role="menu"
            aria-label="Choose color theme"
            initial={{ opacity: 0, y: 4, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 3, scale: 0.97 }}
            transition={{ duration: 0.14, ease: "easeOut" }}
            className="glass-surface absolute right-0 top-full z-50 mt-1.5 w-44 overflow-hidden rounded-xl border border-hairline-strong bg-surface/95 p-1 shadow-card-hover"
          >
            {THEME_OPTIONS.map((option) => {
              const Icon = option.icon;
              const isSelected = activeTheme === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="menuitemradio"
                  aria-checked={isSelected}
                  onClick={() => {
                    setTheme(option.value);
                    setOpen(false);
                  }}
                  className={cn(
                    "flex w-full items-center justify-between gap-2.5 rounded-lg px-2.5 py-2 text-left text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                    isSelected
                      ? "bg-accent-soft font-semibold text-ink"
                      : "text-ink-secondary hover:bg-subtle/60 hover:text-ink"
                  )}
                >
                  <span className="flex items-center gap-2">
                    <Icon
                      className={cn(
                        "h-3.5 w-3.5 shrink-0",
                        isSelected ? "text-accent-label" : "text-ink-muted"
                      )}
                      aria-hidden="true"
                    />
                    <span>
                      <span className="block leading-tight text-ink">
                        {option.label}
                      </span>
                      <span className="block text-[10px] font-normal text-ink-muted">
                        {option.description}
                      </span>
                    </span>
                  </span>
                  {isSelected ? (
                    <Check
                      className="h-3.5 w-3.5 shrink-0 text-accent-label"
                      aria-hidden="true"
                    />
                  ) : null}
                </button>
              );
            })}
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
