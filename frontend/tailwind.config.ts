import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/features/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/shared/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/AppRoutes.tsx",
  ],
  theme: {
    extend: {
      fontFamily: {
        display: ["var(--font-display)"],
        sans: ["var(--font-sans)"],
        serif: ["var(--font-display)"],
        mono: ["var(--font-mono)"],
      },
      colors: {
        canvas: "var(--color-canvas)",
        surface: "var(--color-surface)",
        "warm-surface": "var(--color-warm-surface)",
        elevated: "var(--color-warm-surface)",
        rail: "var(--color-rail)",
        subtle: {
          DEFAULT: "var(--color-subtle)",
          hover: "var(--color-subtle-hover)",
        },
        ink: {
          DEFAULT: "var(--color-ink)",
          secondary: "var(--color-ink-secondary)",
          muted: "var(--color-ink-muted)",
          subtle: "var(--color-ink-subtle)",
          deep: "var(--color-deep-neutral)",
        },
        signal: {
          orange: "var(--color-signal-orange)",
          blue: "var(--color-signal-blue)",
          "deep-blue": "var(--color-deep-blue)",
        },
        accent: {
          DEFAULT: "var(--color-accent)",
          hover: "var(--color-accent-hover)",
          active: "var(--color-accent-active)",
          ink: "var(--color-accent-ink)",
          label: "var(--color-accent-label)",
          soft: "var(--color-accent-soft)",
          border: "var(--color-accent-border)",
        },
        "block-charcoal": "var(--color-block-charcoal)",
        "block-charcoal-ink": "var(--color-block-charcoal-ink)",
        carbon: {
          950: "var(--color-carbon-950)",
          900: "var(--color-carbon-900)",
          800: "var(--color-carbon-800)",
          ink: "var(--color-carbon-ink)",
        },
        hairline: {
          DEFAULT: "var(--color-hairline)",
          strong: "var(--color-border-strong)",
        },
        status: {
          feasible: "var(--color-feasible)",
          "feasible-bg": "var(--color-feasible-bg)",
          "feasible-border": "var(--color-feasible-border)",
          breached: "var(--color-danger-ink)",
          "breached-bg": "var(--color-danger-bg)",
          "breached-border": "var(--color-danger-border)",
          critical: "var(--color-warning-ink)",
          "critical-bg": "var(--color-warning-bg)",
          "critical-border": "var(--color-warning-border)",
          warning: "var(--color-warning-ink)",
          "warning-bg": "var(--color-warning-bg)",
          "warning-border": "var(--color-warning-border)",
          danger: "var(--color-danger-ink)",
          "danger-bg": "var(--color-danger-bg)",
          "danger-border": "var(--color-danger-border)",
          info: "var(--color-info-ink)",
          "info-bg": "var(--color-info-bg)",
          "info-border": "var(--color-info-border)",
        },
      },
      boxShadow: {
        card: "var(--shadow-card)",
        "card-hover": "var(--shadow-card-hover)",
      },
    },
  },
  plugins: [],
};

export default config;
