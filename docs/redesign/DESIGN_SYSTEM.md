# RE:Flow — Monochromatic Design System Specification (ElevenLabs-Inspired Reference)

**Visual Checkpoint Status:** `VERIFIED` (Implemented centrally in [globals.css](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/globals.css), [tailwind.config.ts](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/tailwind.config.ts), `frontend/src/shared/components/`, and D3 visualizations)  
**Design Identity:** Minimal Monochromatic Enterprise — `#FDFCFC` canvas, `#FFFFFF` workspace panels, `#F5F3F1` secondary surfaces, `#000000` primary text & actions, `rgba(0, 0, 0, 0.08)` hairline borders, single-font Inter with light-weight tight-tracked headings, and restrained signal/semantic color strictly for supply-chain telemetry.

---

## 1. Design Principles

1. **Precision over decoration**: Calm monochromatic workspace chrome (`#FFFFFF` / `#F5F3F1` / `#000000`) ensures complex BOM ripple paths, stockout inflection curves, and OR-Tools rankings command immediate attention without visual noise.
2. **Whitespace & crisp hierarchy**: Light-weight `400` page titles (`-0.03em` tracking), generous margins, and subtle `rgba(0, 0, 0, 0.08)` rules replace heavy borders, shadows, and decorative containers.
3. **Restrained signal color**: Brand/accent highlights (`#FF4704`, `#0447FF`, `#052F70`) and semantic status tokens (`#15803D`, `#C93600`, `#B91C1C`) are reserved strictly for operational health, disruption severity, stockout inflection, and selection focus.
4. **WCAG readability**: Readable secondary copy uses `#777169` (`~4.85:1` on `#FFFFFF`) or `#44403B` (`#A59F97` reserved for muted placeholders/hints); warning small text uses `#C93600` alongside `#FF4704` graph strokes.

---

## 2. Centralized Color Tokens (`VERIFIED`)

Defined as CSS custom properties in `:root` ([globals.css](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/globals.css)) and mapped in [tailwind.config.ts](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/tailwind.config.ts):

### Surfaces & Borders
| Role | Tailwind Token | CSS Variable | Value | Usage |
|---|---|---|---|---|
| Canvas | `bg-canvas` | `--color-canvas` | `#FDFCFC` | Page background |
| Primary Surface | `bg-surface` | `--color-surface` | `#FFFFFF` | Workspace panels, cards, tables, top bar, dialogs |
| Secondary / Rail | `bg-rail`, `bg-subtle` | `--color-rail`, `--color-subtle` | `#F5F3F1` (Hover `#EAE7E3`) | Sidebar rail, table headers, secondary callouts, neutral tags |
| Hairline Border | `border-hairline` | `--color-hairline` | `rgba(0, 0, 0, 0.08)` | Card, table, input, and divider `1px` rules |
| Strong Border | `border-hairline-strong` | `--color-border-strong` | `rgba(0, 0, 0, 0.16)` | Dashed empty states, hover outlines, dividers |

### Typography & Ink
| Role | Tailwind Token | CSS Variable | Value | Usage |
|---|---|---|---|---|
| Primary Ink | `text-ink` | `--color-ink` | `#000000` | Headings, primary copy, metric values |
| Deep Neutral | `text-ink-deep` | `--color-deep-neutral` | `#44403B` | Neutral badge labels, secondary graph nodes, high-contrast metadata |
| Secondary / Muted Ink | `text-ink-secondary`, `text-ink-muted` | `--color-ink-secondary`, `--color-ink-muted` | `#777169` | Descriptions, field hints, table headers, nav links |
| Subtle Ink | `text-ink-subtle` | `--color-ink-subtle` | `#A59F97` | Input placeholders, disabled states, decorative icons |

### Primary Action, Signal References & Semantic Statuses
| Role | Tailwind Tokens | CSS Variables | Value (Ink / Bg / Border) | Usage |
|---|---|---|---|---|
| Primary Action | `bg-accent`, `text-accent`, `border-accent` | `--color-accent*` | `#000000` / hover `#2A2825` / text `#FFFFFF` | Primary monochrome buttons, active nav dot, focus ring (`--ring-focus`) |
| Signal Accents | `signal-orange`, `signal-blue`, `signal-deep-blue` | `--color-signal-*`, `--color-deep-blue` | `#FF4704`, `#0447FF`, `#052F70` | Restrained D3 selection/ripple strokes & active hour cursor |
| Success (`FEASIBLE`) | `status-feasible` (+ `-bg`, `-border`) | `--color-feasible*` | `#15803D` / `#F0FDF4` / `#BBF7D0` | Feasible $\Delta T$, safe orders, committed imports, backend connected |
| Warning (`CRITICAL`) | `status-warning`, `status-critical` (+ `-bg`, `-border`) | `--color-warning*` | Stroke `#FF4704` / Ink `#C93600` / `#FFF5F0` / `#FFD4C2` | `CRITICAL` ($\Delta T = 0$), downstream affected ripple, import warnings |
| Danger (`BREACHED`) | `status-danger`, `status-breached` (+ `-bg`, `-border`) | `--color-danger*` | `#DC2626` (Ink `#B91C1C`) / `#FEF2F2` / `#FECACA` | `BREACHED`, `FAILED`, disrupted root, blocking errors, delete actions |
| Informational (`INFO`) | `status-info` (+ `-bg`, `-border`) | `--color-info*` | Stroke `#0447FF` / Ink `#052F70` / `#F0F4FF` / `#C4D4FF` | Direct lookup badges, informational notices, syncing state |

---

## 3. Typography System (`VERIFIED`)

Defined in [globals.css](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/app/globals.css) and [tailwind.config.ts](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/tailwind.config.ts) using offline/static-export-safe font stacks (`next/font/google` avoided so `NEXT_EXPORT=true` builds never depend on outbound network access; no Waldenburg or SF Pro bundled):

- **Single-Font Policy (`Inter`)**: `--font-sans` (`"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`) is the **sole typeface** across every heading, body copy, button, form input, table, metric, D3 visualization, and technical identifier (`--font-serif`, `--font-mono`, and `--font-geist-*` alias to `--font-sans`).
- **Light-Weight Typographic Hierarchy**:
  - `PageHeader` titles use `font-normal` (`400`) at `24px–28px` with tight `-0.03em` letter spacing and `1.15` line-height.
  - `MetricStrip` primary readouts use `font-normal` (`400`) at `20px` (`text-xl`) with `-0.02em` tracking and `.tabular-nums`.
  - Section headers (`CardHeader`) use `font-medium` (`500`) with `-0.015em` tracking; body copy uses `font-normal` (`400`).
- **Tabular Numerals (`.tabular-nums`)**: Applied across telemetry, metrics, timestamps, quantities, costs, percentages, badges, and `TableCell` (`numeric` / `mono`).

---

## 4. Spacing, Layout & Navigation Architecture (`VERIFIED`)

- **Shell Structure** ([AppShell.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/AppShell.tsx)):
  - Skip-to-content link (`#main-content`) for keyboard navigation.
  - Persistent collapsible left rail (`w-60` expanded / `w-16` collapsed on `lg+`) + native `<dialog>` mobile drawer on `<1024px`.
  - Sticky `56px` (`h-14`) `TopNav` with semantic breadcrumb (`RE:Flow / Group / Page`), connection `StatusIndicator`, compact `tabular-nums` telemetry (`Nodes · Edges · Sim state`), and `Sync` button.
  - Main content container: `max-w-[1440px]`, `px-4 py-5 sm:px-6 sm:py-6 lg:px-8`.
- **Grouped Navigation** ([Sidebar.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Sidebar.tsx)):
  - **Workspace**: `Dashboard` (`/dashboard`, active on `/` & `/dashboard`), `Supply Chain Overview` (`/overview`), `Data Import` (`/import`).
  - **Analysis**: `Disruption Simulation` (`/simulation`), `Recovery Engine` (`/recovery`).
  - **System**: `Settings` (`/settings`).

---

## 5. Shared UI Component Inventory & Variants (`VERIFIED`)

| Component | File | Variants / Subcomponents | Purpose |
|---|---|---|---|
| **Button** | [Button.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Button.tsx) | `variant`: `primary`, `secondary`, `tertiary`, `destructive`; `size`: `sm`, `md`, `icon`; `loading` | Standardized actions & `buttonClasses()` helper |
| **Form Controls** | [FormControls.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/FormControls.tsx) | `FormField`, `Input`, `SearchInput`, `Select`, `Checkbox` | Accessible labels (`for`/`id`), `aria-invalid`, optional `?` `helpText` tooltip, validation errors |
| **Card** | [Card.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Card.tsx) | `Card`, `CardHeader`, `CardBody`, `CardFooter` | Flat white containers with `1px` `rgba(0, 0, 0, 0.08)` hairline borders and optional `helpText` |
| **PageHeader** | [PageHeader.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/PageHeader.tsx) | `title` (`font-normal`, `-0.03em`), `helpText?`, `meta`, `actions` | Compact workspace title bar across routes (no permanent subtitle paragraphs) |
| **MetricStrip** | [MetricStrip.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/MetricStrip.tsx) | `items: MetricItem[]` | Hairline-divided horizontal KPI strip (`<dl>`) |
| **Badge** | [Badge.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Badge.tsx) | `neutral`, `feasible`, `breached`, `critical`, `info`, `accent`, `dark` | Semantic status and entity identifier tags |
| **StatusIndicator** | [StatusIndicator.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/StatusIndicator.tsx) | `feasible`, `warning`, `danger`, `info`, `neutral` + `pulse` | Dot + text state indicator without pill clutter |
| **DataTable** | [DataTable.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/DataTable.tsx) | `TableContainer`, `Table`, `TableHead`, `TableBody`, `TableRow`, `TableHeaderCell`, `TableCell` | Keyboard-scrollable region, semantic `<th scope>`, `tabular-nums` numeric alignment |
| **Dialog / ConfirmDialog** | [Dialog.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Dialog.tsx) | `Dialog`, `ConfirmDialog` (`destructive`, `lightDismiss`) | Native `<dialog>` (`showModal()`), `Esc`, backdrop dismiss, `autoFocus` on Cancel |
| **Drawer** | [Drawer.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Drawer.tsx) | Right-aligned contextual panel | Native `<dialog>` (`showModal()`) side sheet |
| **LoadingState / ErrorAlert** | [LoadingState.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/LoadingState.tsx) | `LoadingState`, `SkeletonBlock`, `ErrorAlert` | Accessible `role="status"` loading, skeletons, dismissible `role="alert"` banners |
| **EmptyState** | [EmptyState.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/EmptyState.tsx) | `icon`, `title`, `action` | Minimal dashed monochrome empty state without verbose prose |
| **Tooltip & HelpTip** | [Tooltip.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/Tooltip.tsx) | `Tooltip`, `HelpTip` | Hover/keyboard-focus tooltips and accessible `?` progressive-disclosure triggers |
| **ErrorBoundary** | [ErrorBoundary.tsx](file:///c:/Users/adika/OneDrive/Desktop/Experiments/EPAM-SPRINTS/frontend/src/shared/components/ErrorBoundary.tsx) | Class error boundary | Catches render failures with `Recover View` button |

---

## 6. Interaction, Accessibility & Responsive Rules (`VERIFIED`)

- **Focus & Keyboard**: Global `:focus-visible` `2px` `#000000` outline; skip link to `#main-content`; keyboard-scrollable `TableContainer` (`tabIndex={0}`, `role="region"`).
- **Active Route & Landmarks**: Single `<main>` landmark, `<nav aria-label="Primary">` (`aria-current="page"` + left accent indicator so active state never relies on color alone), `<nav aria-label="Breadcrumb">`.
- **Modals & Drawers**: Native `<dialog>` via `showModal()` provides top-layer isolation, background inertness, `Esc` dismissal, focus restoration to invoker, and `overscroll-behavior: contain` scroll containment (`dialog:modal` + `dialog::backdrop`). Includes pointer-position outside-click fallback where `closedby="any"` is unsupported.
- **Reduced Motion**: `@media (prefers-reduced-motion: reduce)` suppresses transitions and animations globally in `globals.css`.
- **Responsive Breakpoints**:
  - `< 1024px` (`< lg`): Desktop sidebar collapses to mobile menu button opening the `<dialog>` drawer (`w-72 max-w-[85vw]`).
  - `>= 1024px` (`lg+`): Persistent collapsible `Sidebar` (`w-60` / `w-16`) paired with sticky `TopNav` and `max-w-[1440px]` workspace.

---

## 7. Pre-Phase 6 UX Simplification & Visual Interaction Principles (`VERIFIED`)

1. **Zero Subtitle Paragraphs & Deduplicated Headers**: `TopNav` renders breadcrumb context, live connection indicator, compact telemetry (`{nodes}N · {edges}E`), and `Sync`; `PageHeader` renders the sole `<h1>` per page without permanent subtitle paragraphs below page titles, `CardHeader`, `MetricStrip`, `FormField`, or `EmptyState`.
2. **Progressive Disclosure via `HelpTip`**: Non-obvious technical definitions (e.g., $\Delta T = T_{\text{stockout}} - T_{\text{current}} - t_{\text{recovery}}$, CSV entity override, strict validation, weight presets) use an interactive keyboard-focusable `?` icon (`HelpTip`) rather than permanent inline paragraphs.
3. **Developer Jargon Ban**: Internal stack identifiers (`FastAPI`, `Redux`, `OR-Tools CP-SAT`, `NEXT_PUBLIC_API_BASE_URL`, `json_fallback`, raw UUIDs, millisecond SLA cards, raw `/api/v1/*` endpoint strings) are excluded from primary operational views and consolidated into a collapsed **Advanced / Debug** disclosure on `/settings`.
4. **Visuals Over Text Boxes**: Real backend data is surfaced through compact KPI strips, horizontal intervention window timelines, stacked blast-radius / row-integrity distribution bars, a graph-first 4-tier DAG canvas with inside-canvas floating controls and inline tier filter counts, synchronized delay slider + segmented icon controls, segmented strategy selectors with Cost ↔ Speed balance meters, and a visual `1 Upload -> 2 Validate -> 3 Commit` workflow stepper.
5. **One Primary Action Per Screen State**: Duplicate workflow triggers across dashboards, simulation results, recovery plans, and import steps were consolidated into single unambiguous primary CTAs.
