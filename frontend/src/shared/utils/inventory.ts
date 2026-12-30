import type { GraphNode } from "@/shared/types/graph";

/**
 * Resolves live on-hand stock units from a BOM part node, supporting both
 * canonical dataset fields (`stock_on_hand`) and imported hourly-simulation schemas
 * (`initial_stock_units`) where `stock_on_hand` may default to 0.
 */
export function getPartStockUnits(part: GraphNode): number {
  const soh = Number(part.stock_on_hand ?? 0);
  if (Number.isFinite(soh) && soh > 0) return soh;
  const init = Number(part.initial_stock_units ?? 0);
  return Number.isFinite(init) && init > 0 ? init : 0;
}

/**
 * Resolves daily consumption units, falling back to `hourly_consumption_units * 24`.
 */
export function getPartDailyBurn(part: GraphNode): number {
  const daily = Number(part.daily_consumption ?? 0);
  if (Number.isFinite(daily) && daily > 0) return daily;
  const hourly = Number(part.hourly_consumption_units ?? 0);
  return Number.isFinite(hourly) && hourly > 0 ? hourly * 24 : 0;
}

/**
 * Resolves days of supply coverage, computing `stock / dailyBurn` if `days_of_supply` is 0.
 */
export function getPartDaysOfSupply(part: GraphNode): number {
  const explicit = Number(part.days_of_supply ?? 0);
  if (Number.isFinite(explicit) && explicit > 0) return explicit;
  const stock = getPartStockUnits(part);
  const daily = getPartDailyBurn(part);
  if (daily > 0 && stock > 0) {
    return stock / daily;
  }
  return 0;
}
