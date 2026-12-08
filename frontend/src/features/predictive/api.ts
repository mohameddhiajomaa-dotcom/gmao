import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

/** Prédictif (lot 29.1, E85) : anomalies (Isolation Forest) et durée de vie résiduelle. */
export type AssetPredictions = components["schemas"]["AssetPredictions"];
export type PointPrediction = components["schemas"]["PointPrediction"];
export type AnomalyStatus = PointPrediction["anomaly"]["status"];
export type RulStatus = PointPrediction["rul"]["status"];

const KEY = ["predictions"] as const;

export function useAssetPredictions(assetId: string, enabled = true) {
  return useQuery({
    queryKey: [...KEY, assetId],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/predictions/", {
        params: { path: { id: assetId } },
      });
      if (error || !data) throw error ?? new Error("Prédictions indisponibles");
      return data;
    },
  });
}

export function useRefreshPredictions(assetId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/assets/{id}/predictions/refresh/", {
        params: { path: { id: assetId } },
      });
      if (error || !data) throw error ?? new Error("Recalcul impossible");
      return data;
    },
    onSuccess: (data) => queryClient.setQueryData([...KEY, assetId], data),
  });
}
