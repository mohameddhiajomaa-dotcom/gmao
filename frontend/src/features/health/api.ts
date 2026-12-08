import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Santé des machines (lot 28, E83) : score 0–100, composantes, matrice Santé × Criticité. */
export type HealthBand = components["schemas"]["BandEnum"];
export type HealthMachine = components["schemas"]["HealthMachine"];
export type HealthCell = components["schemas"]["HealthCell"];
export type HealthMatrix = components["schemas"]["HealthMatrix"];

/** Couleurs des bandes (conception 04 § 1) : 0–39 rouge, 40–69 ambre, 70–100 vert. */
export const BAND_TONE: Record<HealthBand, string> = {
  CRITICAL: "bg-red-100 text-red-900",
  WATCH: "bg-amber-100 text-amber-900",
  GOOD: "bg-emerald-100 text-emerald-900",
};

/** Raisons d'un plafond du score (service `monitoring.services.health`). */
export const CAP_REASONS = ["ALARM", "WARNING", "BROKEN_DOWN"] as const;
export type CapReason = (typeof CAP_REASONS)[number];
export const CAP_LIMITS: Record<CapReason, number> = { ALARM: 39, WARNING: 69, BROKEN_DOWN: 39 };

export const COMPONENTS = ["measurements", "failures", "backlog", "wear"] as const;
export type ComponentName = (typeof COMPONENTS)[number];

/** Composantes du score (champ `components`, JSON libre dans le schéma). */
export type HealthComponents = {
  measurements: {
    present: boolean;
    score: number | null;
    alarm: string[];
    warning: string[];
    normal: number;
    stale: string[];
  };
  failures: { present: boolean; score: number; count: number };
  backlog: { present: boolean; score: number; open_correctives: number; overdue_others: number };
  wear: {
    present: boolean;
    score: number | null;
    age_pct: number | null;
    components_pct: number | null;
    tracked_components?: number;
    most_worn?: { code: string; name: string; pct: number } | null;
  };
  caps: CapReason[];
};

export type AssetHealth = Omit<components["schemas"]["AssetHealth"], "components"> & {
  components: HealthComponents;
};

const KEY = ["health"] as const;

export function useAssetHealth(assetId: string, enabled = true) {
  return useQuery({
    queryKey: [...KEY, "asset", assetId],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/health/", {
        params: { path: { id: assetId } },
      });
      if (error || !data) throw error ?? new Error("Santé indisponible");
      return data as AssetHealth;
    },
  });
}

export function useHealthMatrix(site: string | null) {
  return useQuery({
    queryKey: [...KEY, "matrix", site],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/health/matrix/", {
        params: { query: site ? { site } : {} },
      });
      if (error || !data) throw error ?? new Error("Matrice indisponible");
      return data;
    },
  });
}
