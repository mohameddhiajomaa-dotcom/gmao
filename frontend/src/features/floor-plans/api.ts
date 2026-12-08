import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "@/lib/api/client";
import { uploadForm } from "@/lib/api/files";
import type { components } from "@/lib/api/schema";

export type FloorPlan = components["schemas"]["FloorPlan"];
export type Layers = components["schemas"]["Layers"];
export type PlacedMachine = components["schemas"]["PlacedMachine"];
export type UnplacedMachine = components["schemas"]["UnplacedMachine"];
export type PlanZone = components["schemas"]["PlanZone"];
export type PlanZoneInput = components["schemas"]["PlanZoneRequest"];
export type PlanSafetyPoint = components["schemas"]["PlanSafetyPoint"];
export type SafetyPointInput = components["schemas"]["SafetyPointRequest"];
export type SafetyPoint = components["schemas"]["SafetyPoint"];
export type PlanWarehouse = components["schemas"]["PlanWarehouse"];
export type LiveMachine = components["schemas"]["LiveMachine"];
export type PlanSummary = components["schemas"]["PlanSummary"];
export type AssetPosition = components["schemas"]["AssetPosition"];
export type PlaceInput = components["schemas"]["PlaceRequest"];

/** Rafraîchissement de l'état des machines sur le plan (D22). */
export const LIVE_INTERVAL_MS = 30_000;

export const floorPlanKeys = {
  all: ["floor-plans"] as const,
  list: (site: string) => ["floor-plans", "list", site] as const,
  detail: (id: string) => ["floor-plans", "detail", id] as const,
  layers: (id: string) => ["floor-plans", "layers", id] as const,
  live: (id: string) => ["floor-plans", "live", id] as const,
  image: (id: string, version: number) => ["floor-plans", "image", id, version] as const,
  summary: (assetId: string) => ["floor-plans", "summary", assetId] as const,
  positions: (assetId: string) => ["floor-plans", "positions", assetId] as const,
  position: (assetId: string) => ["floor-plans", "position", assetId] as const,
  sitePoints: (site: string) => ["floor-plans", "site-points", site] as const,
};

export function useFloorPlans(site: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.list(site ?? ""),
    enabled: Boolean(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/floor-plans/", {
        params: { query: { site: site as string, page_size: 100 } },
      });
      if (error || !data) throw error ?? new Error("Plans indisponibles");
      return data.results;
    },
  });
}

export function useFloorPlan(id: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.detail(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/floor-plans/{id}/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Plan indisponible");
      return data;
    },
    // Un PDF en conversion : on suit son état jusqu'à l'image.
    refetchInterval: (query) => (query.state.data?.status === "CONVERTING" ? 3000 : false),
  });
}

export function useLayers(id: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.layers(id ?? ""),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/floor-plans/{id}/layers/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("Calques indisponibles");
      return data;
    },
  });
}

/** Lot 25.3 : carte de chaleur des pannes ou des coûts par zone (12 derniers mois). */
export function useHeatmap(id: string | null | undefined, metric: "" | "failures" | "costs") {
  return useQuery({
    queryKey: ["floor-plans", id, "heatmap", metric],
    enabled: Boolean(id) && metric !== "",
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/floor-plans/{id}/heatmap/", {
        params: { path: { id: id ?? "" }, query: { metric: metric as "failures" | "costs" } },
      });
      if (error || !data) throw error ?? new Error("Carte de chaleur indisponible");
      return data;
    },
  });
}

export function useLive(id: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.live(id ?? ""),
    enabled: Boolean(id),
    refetchInterval: LIVE_INTERVAL_MS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/floor-plans/{id}/live/", {
        params: { path: { id: id as string } },
      });
      if (error || !data) throw error ?? new Error("État indisponible");
      return data;
    },
  });
}

/** Image du plan chargée en blob (requête authentifiée) ; adresse libérée quand elle change. */
export function usePlanImage(plan: FloorPlan | undefined) {
  const ready = Boolean(plan && plan.status === "READY" && plan.width_px);
  const { data: url } = useQuery({
    queryKey: floorPlanKeys.image(plan?.id ?? "", plan?.version ?? 0),
    enabled: ready,
    gcTime: 0,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/floor-plans/{id}/image/", {
        params: { path: { id: plan?.id as string } },
        parseAs: "blob",
      });
      if (error || !(data instanceof Blob)) throw error ?? new Error("Image indisponible");
      return URL.createObjectURL(data);
    },
  });
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );
  return url ?? null;
}

export function usePlanSummary(assetId: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.summary(assetId ?? ""),
    enabled: Boolean(assetId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/plan-summary/", {
        params: { path: { id: assetId as string } },
      });
      if (error || !data) throw error ?? new Error("Fiche indisponible");
      return data;
    },
  });
}

export function useAssetPositions(assetId: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.positions(assetId ?? ""),
    enabled: Boolean(assetId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/{id}/positions/", {
        params: { path: { id: assetId as string } },
      });
      if (error || !data) throw error ?? new Error("Positions indisponibles");
      return data;
    },
  });
}

/** Position actuelle d'une machine sur un plan (`null` si elle n'est pas placée). */
export function useAssetPosition(assetId: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.position(assetId ?? ""),
    enabled: Boolean(assetId),
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/v1/assets/{id}/position/", {
        params: { path: { id: assetId as string } },
      });
      if (response.status === 404) return null;
      if (error || !data) throw error ?? new Error("Position indisponible");
      return data;
    },
  });
}

/** Sectionneurs et vannes des plans d'un site (fiche sécurité de la machine). */
export function useSiteSafetyPoints(site: string | null | undefined) {
  return useQuery({
    queryKey: floorPlanKeys.sitePoints(site ?? ""),
    enabled: Boolean(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/safety-points/", {
        params: { query: { floor_plan__site: site as string } },
      });
      if (error || !data) throw error ?? new Error("Points indisponibles");
      return data;
    },
  });
}

function useInvalidatePlans() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: floorPlanKeys.all });
}

export function useCreateFloorPlan() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: (body: { location: string; name: string; file: File }) =>
      uploadForm<FloorPlan>("/api/v1/floor-plans/", body),
    onSuccess: invalidate,
  });
}

export function useNewPlanVersion(id: string) {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: (file: File) =>
      uploadForm<FloorPlan>(`/api/v1/floor-plans/${id}/new-version/`, { file }),
    onSuccess: invalidate,
  });
}

export function useRenamePlan(id: string) {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async (name: string) => {
      const { data, error } = await api.PATCH("/api/v1/floor-plans/{id}/", {
        params: { path: { id } },
        body: { name },
      });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeletePlan(id: string) {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async () => {
      const { error } = await api.DELETE("/api/v1/floor-plans/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useCalibrate(id: string) {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async (body: { p1: number[]; p2: number[]; distance_m: string }) => {
      const { data, error } = await api.POST("/api/v1/floor-plans/{id}/calibrate/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Calibrage impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function usePlaceMachine() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async ({ assetId, body }: { assetId: string; body: PlaceInput }) => {
      const { data, error } = await api.PUT("/api/v1/assets/{id}/position/", {
        params: { path: { id: assetId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Placement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useRemoveMachine() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async (assetId: string) => {
      const { error } = await api.DELETE("/api/v1/assets/{id}/position/", {
        params: { path: { id: assetId } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useSaveZone() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: PlanZoneInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/plan-zones/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/plan-zones/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteZone() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/plan-zones/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function useSaveSafetyPoint() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async ({ id, body }: { id?: string; body: SafetyPointInput }) => {
      const { data, error } = id
        ? await api.PATCH("/api/v1/safety-points/{id}/", { params: { path: { id } }, body })
        : await api.POST("/api/v1/safety-points/", { body });
      if (error || !data) throw error ?? new Error("Enregistrement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}

export function useDeleteSafetyPoint() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/safety-points/{id}/", {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: invalidate,
  });
}

export function usePlaceWarehouse() {
  const invalidate = useInvalidatePlans();
  return useMutation({
    mutationFn: async ({
      id,
      body,
    }: {
      id: string;
      body: { floor_plan: string | null; x_m?: string; y_m?: string };
    }) => {
      const { data, error } = await api.PUT("/api/v1/warehouses/{id}/position/", {
        params: { path: { id } },
        body,
      });
      if (error || !data) throw error ?? new Error("Placement impossible");
      return data;
    },
    onSuccess: invalidate,
  });
}
