"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  Boxes,
  CornerDownLeft,
  Factory,
  Loader2,
  Package,
  Search,
  ShieldCheck,
  ShoppingCart,
  Warehouse,
  X,
} from "lucide-react";

import { dashboardApi } from "@/features/dashboard/services/dashboardApi";
import type { WarehouseRecord } from "@/shared/types/graph";
import { cn } from "@/shared/utils/format";
import { useAppSelector } from "@/store";

type SearchCategory =
  | "Suppliers"
  | "Components"
  | "Products"
  | "Orders"
  | "Warehouses"
  | "Simulations"
  | "Recovery Plans";

interface SearchResultItem {
  id: string;
  category: SearchCategory;
  title: string;
  subtitle: string;
  href: string;
  searchable: string;
}

const CATEGORY_ORDER: SearchCategory[] = [
  "Suppliers",
  "Components",
  "Products",
  "Orders",
  "Warehouses",
  "Simulations",
  "Recovery Plans",
];

function CategoryIcon({ category }: { category: SearchCategory }) {
  switch (category) {
    case "Suppliers":
      return <Factory className="h-3.5 w-3.5" aria-hidden="true" />;
    case "Components":
      return <Boxes className="h-3.5 w-3.5" aria-hidden="true" />;
    case "Products":
      return <Package className="h-3.5 w-3.5" aria-hidden="true" />;
    case "Orders":
      return <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />;
    case "Warehouses":
      return <Warehouse className="h-3.5 w-3.5" aria-hidden="true" />;
    case "Simulations":
      return <Activity className="h-3.5 w-3.5" aria-hidden="true" />;
    case "Recovery Plans":
      return <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />;
  }
}

function HighlightMatch({ text, query }: { text: string; query: string }) {
  const q = query.trim();
  if (!q) return <>{text}</>;
  const lower = text.toLowerCase();
  const idx = lower.indexOf(q.toLowerCase());
  if (idx === -1) return <>{text}</>;
  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + q.length);
  const after = text.slice(idx + q.length);
  return (
    <>
      {before}
      <mark className="rounded bg-accent-soft px-0.5 font-semibold text-accent-label">
        {match}
      </mark>
      {after}
    </>
  );
}

export function GlobalSearch() {
  const router = useRouter();
  const nodes = useAppSelector((state) => state.dashboard.nodes);
  const sessionRuns = useAppSelector((state) => state.simulation.sessionRuns);
  const recoveryResult = useAppSelector((state) => state.recovery.result);

  const [open, setOpen] = useState(false);
  const [rawQuery, setRawQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [warehouses, setWarehouses] = useState<WarehouseRecord[]>([]);
  const [warehousesLoading, setWarehousesLoading] = useState(false);
  const fetchedWarehousesRef = useRef(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(rawQuery.trim());
    }, 150);
    return () => window.clearTimeout(timer);
  }, [rawQuery]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((prev) => !prev);
        return;
      }
      if (event.key === "/" && !open) {
        const target = event.target as HTMLElement | null;
        const tag = target?.tagName;
        if (
          tag !== "INPUT" &&
          tag !== "TEXTAREA" &&
          tag !== "SELECT" &&
          !target?.isContentEditable
        ) {
          event.preventDefault();
          setOpen(true);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const raf = window.requestAnimationFrame(() => {
      inputRef.current?.focus();
    });

    if (!fetchedWarehousesRef.current) {
      fetchedWarehousesRef.current = true;
      setWarehousesLoading(true);
      dashboardApi
        .getWarehouses()
        .then((list) => setWarehouses(list))
        .catch(() => setWarehouses([]))
        .finally(() => setWarehousesLoading(false));
    }

    return () => window.cancelAnimationFrame(raf);
  }, [open]);

  const allItems = useMemo<SearchResultItem[]>(() => {
    const items: SearchResultItem[] = [];

    for (const node of nodes) {
      const tier = String(node.kind || node.tier || "").toLowerCase();
      let category: SearchCategory = "Orders";
      if (tier === "supplier") category = "Suppliers";
      else if (tier === "part") category = "Components";
      else if (tier === "product") category = "Products";

      const displayName = node.name ?? node.label ?? node.id;
      const metaParts = [
        node.id,
        node.location,
        node.customer,
        node.product_id,
        node.parts_needed,
      ]
        .filter(Boolean)
        .join(" · ");

      items.push({
        id: `node-${node.id}`,
        category,
        title: displayName !== node.id ? `${node.id} · ${displayName}` : node.id,
        subtitle: metaParts || category,
        href: `/overview?node=${encodeURIComponent(node.id)}`,
        searchable: [node.id, node.name, node.label, node.location, node.customer, node.product_id]
          .filter(Boolean)
          .join(" ")
          .toLowerCase(),
      });
    }

    for (const wh of warehouses) {
      items.push({
        id: `wh-${wh.warehouse_code}`,
        category: "Warehouses",
        title: `${wh.warehouse_code} · ${wh.name}`,
        subtitle: wh.location ? `${wh.location} · ${wh.is_active ? "Active" : "Inactive"}` : "Warehouse",
        href: "/import",
        searchable: `${wh.warehouse_code} ${wh.name} ${wh.location ?? ""}`.toLowerCase(),
      });
    }

    for (const run of sessionRuns) {
      items.push({
        id: `sim-${run.event.event_id}`,
        category: "Simulations",
        title: `${run.event.supplier_id} (${run.event.delay_duration_hours}h delay)`,
        subtitle: `${run.intervention.status} · ${run.stockout.total_breached} breached orders`,
        href: "/simulation",
        searchable: `${run.event.event_id} ${run.event.supplier_id} ${run.intervention.status} ${run.stockout.part_id}`.toLowerCase(),
      });
    }

    if (recoveryResult) {
      items.push({
        id: `rec-${recoveryResult.plan_id}`,
        category: "Recovery Plans",
        title: `${recoveryResult.plan_id} · ${recoveryResult.part_id}`,
        subtitle: `${recoveryResult.total_feasible_options} feasible options · ${recoveryResult.status}`,
        href: "/recovery",
        searchable: `${recoveryResult.plan_id} ${recoveryResult.part_id} ${recoveryResult.current_supplier_id ?? ""} ${recoveryResult.status}`.toLowerCase(),
      });
    }

    return items;
  }, [nodes, recoveryResult, sessionRuns, warehouses]);

  const filteredItems = useMemo(() => {
    const q = debouncedQuery.toLowerCase();
    if (!q) {
      return allItems.slice(0, 12);
    }
    return allItems.filter((item) => item.searchable.includes(q)).slice(0, 24);
  }, [allItems, debouncedQuery]);

  const grouped = useMemo(() => {
    const map = new Map<SearchCategory, SearchResultItem[]>();
    for (const cat of CATEGORY_ORDER) {
      const group = filteredItems.filter((item) => item.category === cat);
      if (group.length > 0) map.set(cat, group);
    }
    return map;
  }, [filteredItems]);

  const flatResults = useMemo(() => {
    const list: SearchResultItem[] = [];
    for (const cat of CATEGORY_ORDER) {
      const group = grouped.get(cat);
      if (group) list.push(...group);
    }
    return list;
  }, [grouped]);

  useEffect(() => {
    setActiveIndex(0);
  }, [debouncedQuery, open]);

  const selectItem = useCallback(
    (item: SearchResultItem) => {
      setOpen(false);
      setRawQuery("");
      router.push(item.href);
    },
    [router]
  );

  const handlePaletteKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      return;
    }
    if (flatResults.length === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => (prev + 1) % flatResults.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => (prev - 1 + flatResults.length) % flatResults.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      const target = flatResults[activeIndex];
      if (target) selectItem(target);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Open global search"
        className="flex h-9 w-9 items-center justify-center gap-2 rounded-full border border-hairline bg-surface px-0 text-xs text-ink-secondary transition-colors hover:border-hairline-strong hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent sm:w-auto sm:min-w-[240px] sm:justify-between sm:px-3.5 md:min-w-[300px]"
      >
        <span className="inline-flex items-center gap-2 truncate">
          <Search className="h-3.5 w-3.5 shrink-0 text-ink-subtle" aria-hidden="true" />
          <span className="hidden truncate sm:inline">Search suppliers, SKUs, orders…</span>
        </span>
        <kbd className="hidden rounded-full border border-hairline bg-elevated px-1.5 py-0.5 font-mono text-[10px] font-medium text-ink-secondary sm:inline-block">
          ⌘K
        </kbd>
      </button>

      <AnimatePresence>
        {open ? (
          <div
            className="fixed inset-0 z-50 flex items-start justify-center bg-black/45 px-4 pt-16 backdrop-blur-[2px] sm:pt-24"
            onClick={() => setOpen(false)}
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-label="Global entity search"
              initial={{ opacity: 0, y: -8, scale: 0.99 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -6, scale: 0.99 }}
              transition={{ duration: 0.16, ease: "easeOut" }}
              onClick={(e) => e.stopPropagation()}
              className="glass-surface w-full max-w-xl overflow-hidden rounded-xl border border-hairline-strong bg-surface shadow-xl"
            >
              <div className="flex items-center gap-2.5 border-b border-hairline px-3.5 py-2.5">
                <Search className="h-4 w-4 shrink-0 text-ink-muted" aria-hidden="true" />
                <input
                  ref={inputRef}
                  type="text"
                  value={rawQuery}
                  onChange={(e) => setRawQuery(e.target.value)}
                  onKeyDown={handlePaletteKeyDown}
                  placeholder="Search suppliers, components, products, orders, simulations…"
                  aria-label="Search supply chain entities and analyses"
                  className="h-8 flex-1 bg-transparent text-xs text-ink placeholder:text-ink-subtle focus:outline-none"
                />
                {warehousesLoading ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-label" aria-hidden="true" />
                ) : null}
                {rawQuery ? (
                  <button
                    type="button"
                    onClick={() => setRawQuery("")}
                    aria-label="Clear search"
                    className="rounded p-1 text-ink-muted hover:bg-subtle hover:text-ink"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="rounded border border-hairline px-1.5 py-0.5 text-[10px] font-medium text-ink-muted hover:bg-subtle hover:text-ink"
                >
                  ESC
                </button>
              </div>

              <div className="max-h-[360px] overflow-y-auto p-2">
                {flatResults.length === 0 ? (
                  <div className="px-4 py-8 text-center text-xs text-ink-muted">
                    {debouncedQuery
                      ? `No matching entities found for "${debouncedQuery}".`
                      : "No supply chain entities loaded yet."}
                  </div>
                ) : (
                  Array.from(grouped.entries()).map(([category, group]) => (
                    <div key={category} className="mb-2 last:mb-0">
                      <p className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                        {category}
                      </p>
                      <ul role="listbox" aria-label={category} className="space-y-0.5">
                        {group.map((item) => {
                          const flatIdx = flatResults.indexOf(item);
                          const isActive = flatIdx === activeIndex;
                          return (
                            <li key={item.id}>
                              <button
                                type="button"
                                role="option"
                                aria-selected={isActive}
                                onMouseEnter={() => setActiveIndex(flatIdx)}
                                onClick={() => selectItem(item)}
                                className={cn(
                                  "flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-xs transition-colors",
                                  isActive
                                    ? "bg-accent-soft text-ink"
                                    : "text-ink hover:bg-subtle/60"
                                )}
                              >
                                <span className="flex min-w-0 items-center gap-2.5">
                                  <span
                                    className={cn(
                                      "flex h-7 w-7 shrink-0 items-center justify-center rounded-md border",
                                      isActive
                                        ? "border-accent-border bg-accent text-accent-ink"
                                        : "border-hairline bg-rail text-ink-secondary"
                                    )}
                                  >
                                    <CategoryIcon category={item.category} />
                                  </span>
                                  <span className="min-w-0">
                                    <span className="block truncate font-medium">
                                      <HighlightMatch text={item.title} query={debouncedQuery} />
                                    </span>
                                    <span className="block truncate text-[11px] text-ink-muted">
                                      <HighlightMatch text={item.subtitle} query={debouncedQuery} />
                                    </span>
                                  </span>
                                </span>
                                {isActive ? (
                                  <CornerDownLeft
                                    className="h-3.5 w-3.5 shrink-0 text-accent-label"
                                    aria-hidden="true"
                                  />
                                ) : null}
                              </button>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ))
                )}
              </div>

              <div className="flex items-center justify-between border-t border-hairline bg-rail/60 px-3.5 py-2 text-[10px] text-ink-muted">
                <span>↑↓ Navigate · ↵ Open · Esc Close</span>
                <span>{flatResults.length} results</span>
              </div>
            </motion.div>
          </div>
        ) : null}
      </AnimatePresence>
    </>
  );
}
