import type { GraphNode } from "@/shared/types/graph";
import { CANONICAL_BENCHMARK_SPEC } from "@/shared/utils/constants";

export interface SupplierSelectOption {
  id: string;
  label: string;
  location?: string;
}

/** Derive sorted Tier-1 supplier select options strictly from live graph nodes. */
export function deriveSupplierOptions(nodes: GraphNode[]): SupplierSelectOption[] {
  return nodes
    .filter((n) => n.kind === "supplier" || n.tier === "supplier")
    .map((node) => {
      const displayName = node.name ?? node.label;
      const locationSuffix = node.location ? ` (${node.location})` : "";
      const label =
        displayName && displayName !== node.id
          ? `${node.id} — ${displayName}${locationSuffix}`
          : `${node.id}${locationSuffix}`;
      return {
        id: node.id,
        label,
        location: node.location,
      };
    })
    .sort((a, b) => a.id.localeCompare(b.id));
}

/** Verify whether the active PostgreSQL graph contains canonical benchmark inputs. */
export function hasCanonicalBenchmarkInputs(nodes: GraphNode[]): boolean {
  const hasSupplier = nodes.some(
    (n) =>
      (n.kind === "supplier" || n.tier === "supplier") &&
      n.id === CANONICAL_BENCHMARK_SPEC.supplierId
  );
  const hasPart = nodes.some(
    (n) =>
      (n.kind === "part" || n.tier === "part") &&
      n.id === CANONICAL_BENCHMARK_SPEC.criticalPartId
  );
  return hasSupplier && hasPart;
}
