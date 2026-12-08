import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type KpiSummary = components["schemas"]["KpiSummary"];
export type CostsByMonthRow = components["schemas"]["CostsByMonthRow"];
export type TopAsset = components["schemas"]["TopAsset"];
export type CostBreakdownRow = components["schemas"]["CostBreakdownRow"];
export type FailurePareto = components["schemas"]["FailurePareto"];
export type ComponentTypeRow = components["schemas"]["ComponentTypeRow"];
export type TopAssetSort = "failures" | "downtime" | "cost";

/** Filtres des indicateurs (E34) ; `to` est le dernier jour inclus. */
export type KpiFilters = {
  site?: string;
  location?: string;
  asset?: string;
  includeComponents?: boolean;
  from?: string;
  to?: string;
};

export const PERIOD_PRESETS = ["last30", "last3m", "last12m", "thisYear", "lastYear"] as const;
export type PeriodPreset = (typeof PERIOD_PRESETS)[number];

function iso(day: Date): string {
  const month = String(day.getMonth() + 1).padStart(2, "0");
  return `${day.getFullYear()}-${month}-${String(day.getDate()).padStart(2, "0")}`;
}

/** Bornes d'une période prédéfinie (dates incluses, heure locale). */
export function periodRange(
  preset: PeriodPreset,
  today = new Date(),
): { from: string; to: string } {
  const year = today.getFullYear();
  const month = today.getMonth();
  switch (preset) {
    case "last30":
      return {
        from: iso(new Date(year, month, today.getDate() - 29)),
        to: iso(today),
      };
    case "last3m":
      return { from: iso(new Date(year, month - 2, 1)), to: iso(today) };
    case "thisYear":
      return { from: iso(new Date(year, 0, 1)), to: iso(today) };
    case "lastYear":
      return { from: iso(new Date(year - 1, 0, 1)), to: iso(new Date(year - 1, 11, 31)) };
    default:
      return { from: iso(new Date(year, month - 11, 1)), to: iso(today) };
  }
}

const keys = {
  all: ["kpis"] as const,
  of: (name: string, filters: KpiFilters, extra?: unknown) =>
    ["kpis", name, filters, extra] as const,
};

function query(filters: KpiFilters) {
  return {
    site: filters.site || undefined,
    location: filters.location || undefined,
    asset: filters.asset || undefined,
    include_components: filters.includeComponents,
    from: filters.from || undefined,
    to: filters.to || undefined,
  };
}

export function useKpiSummary(filters: KpiFilters, enabled = true) {
  return useQuery({
    queryKey: keys.of("summary", filters),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/summary/", {
        params: { query: query(filters) },
      });
      if (error || !data) throw error ?? new Error("Indicateurs indisponibles");
      return data;
    },
  });
}

/** Lot 25.1 (E80) : part du préventif, réalisation des PM, backlog, ponctualité fournisseurs. */
export function useAdvancedKpis(filters: KpiFilters, enabled = true) {
  return useQuery({
    queryKey: keys.of("advanced", filters),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/advanced/", {
        params: { query: query(filters) },
      });
      if (error || !data) throw error ?? new Error("Indicateurs indisponibles");
      return data;
    },
  });
}

/** Lot 25.1 (E80) : analyses de stock (valeur, rotation, service, ruptures, ABC, dormant). */
export function useStockAnalyses(site: string | undefined, months = 12, enabled = true) {
  return useQuery({
    queryKey: ["stock-analyses", site ?? "all", months],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock-analyses/", {
        params: { query: { site: site || undefined, months: months as 6 | 12 | 24 } },
      });
      if (error || !data) throw error ?? new Error("Analyses indisponibles");
      return data;
    },
  });
}

export function useCostsByMonth(filters: KpiFilters, enabled = true) {
  return useQuery({
    queryKey: keys.of("costs-by-month", filters),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/costs-by-month/", {
        params: { query: query(filters) },
      });
      if (error || !data) throw error ?? new Error("Coûts indisponibles");
      return data;
    },
  });
}

export function useTopAssets(
  filters: KpiFilters,
  limit = 10,
  enabled = true,
  by: TopAssetSort = "failures",
) {
  return useQuery({
    queryKey: keys.of("top-assets", filters, [limit, by]),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/top-assets/", {
        params: { query: { ...query(filters), limit, by } },
      });
      if (error || !data) throw error ?? new Error("Classement indisponible");
      return data;
    },
  });
}

export function useCostBreakdown(filters: KpiFilters, by: "line" | "machine", enabled = true) {
  return useQuery({
    queryKey: keys.of("cost-breakdown", filters, by),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/cost-breakdown/", {
        params: { query: { ...query(filters), by } },
      });
      if (error || !data) throw error ?? new Error("Répartition indisponible");
      return data;
    },
  });
}

/** Lot 22.2 : Pareto des pannes par machine ou par coût (le Pareto par mode : `failures/`). */
export function useFailureParetoBy(filters: KpiFilters, by: "machine" | "cost", enabled = true) {
  return useQuery({
    queryKey: keys.of("failure-pareto", filters, by),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/failure-pareto/", {
        params: { query: { ...query(filters), by } },
      });
      if (error || !data) throw error ?? new Error("Pareto indisponible");
      return data;
    },
  });
}

/** Lot 22.2 : MTBF et MTTR par type de composant, toutes machines du périmètre. */
export function useComponentTypes(filters: KpiFilters, enabled = true) {
  return useQuery({
    queryKey: keys.of("component-types", filters),
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/kpis/component-types/", {
        params: { query: query(filters) },
      });
      if (error || !data) throw error ?? new Error("Types de composants indisponibles");
      return data;
    },
  });
}
