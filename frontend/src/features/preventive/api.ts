import { useMutation, useQuery, keepPreviousData, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type JobPlan = components["schemas"]["JobPlan"];
export type JobPlanInput = components["schemas"]["JobPlanRequest"];
export type PMPlan = components["schemas"]["PMPlan"];
export type PMPlanInput = components["schemas"]["PMPlanRequest"];

const key = ["preventive"] as const;
const fail = (message: string) => new Error(message);

export function useJobPlans() {
  return useQuery({
    queryKey: [...key, "job-plans"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/job-plans/", {
        params: { query: { page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Gammes indisponibles");
      return data.results;
    },
  });
}

export function usePmPlans(site: string | null, filter: { where?: string; search?: string } = {}) {
  return useQuery({
    queryKey: [...key, "pm-plans", site ?? "all", filter],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/pm-plans/", {
        params: {
          query: {
            site: site ?? undefined,
            page_size: 200,
            where: filter.where,
            search: filter.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? fail("Plans indisponibles");
      return data.results;
    },
    placeholderData: keepPreviousData,
  });
}

/** Tuiles des plans préventifs (bloc 5.1) : mêmes filtres que la liste. */
export function usePmSummary(site: string | null, filter: { where?: string; search?: string }) {
  return useQuery({
    queryKey: [...key, "pm-plans", "summary", site ?? "all", filter],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/pm-plans/summary/", {
        params: {
          query: {
            site: site ?? undefined,
            where: filter.where,
            search: filter.search || undefined,
          },
        },
      });
      if (error || !data) throw error ?? fail("Synthèse indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

function useInvalidating<TInput, TOutput>(run: (input: TInput) => Promise<TOutput>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useSaveJobPlan() {
  return useInvalidating(async ({ id, body }: { id?: string; body: JobPlanInput }) => {
    const { data, error } = id
      ? await api.PATCH("/api/v1/job-plans/{id}/", { params: { path: { id } }, body })
      : await api.POST("/api/v1/job-plans/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useJobPlanAction() {
  return useInvalidating(async ({ id, verb }: { id: string; verb: "activate" | "obsolete" }) => {
    const { data, error } =
      verb === "activate"
        ? await api.POST("/api/v1/job-plans/{id}/activate/", { params: { path: { id } } })
        : await api.POST("/api/v1/job-plans/{id}/obsolete/", { params: { path: { id } } });
    if (error || !data) throw error ?? fail("Action impossible");
    return data;
  });
}

export function useSavePmPlan() {
  return useInvalidating(async ({ id, body }: { id?: string; body: PMPlanInput }) => {
    const { data, error } = id
      ? await api.PATCH("/api/v1/pm-plans/{id}/", { params: { path: { id } }, body })
      : await api.POST("/api/v1/pm-plans/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function usePmPlanAction() {
  return useInvalidating(async ({ id, verb }: { id: string; verb: "suspend" | "resume" }) => {
    const { data, error } =
      verb === "suspend"
        ? await api.POST("/api/v1/pm-plans/{id}/suspend/", { params: { path: { id } } })
        : await api.POST("/api/v1/pm-plans/{id}/resume/", { params: { path: { id } } });
    if (error || !data) throw error ?? fail("Action impossible");
    return data;
  });
}

export function useGenerateNow() {
  return useInvalidating(async (id: string) => {
    const { data, error } = await api.POST("/api/v1/pm-plans/{id}/generate/", {
      params: { path: { id } },
    });
    if (error) throw error;
    return data as unknown as { id: string; code: string };
  });
}

// Lot 16.2 : prévisionnel, échéancier, routes, plans des modèles.
export type PMForecast = components["schemas"]["PMForecast"];
export type PMOccurrence = components["schemas"]["PMOccurrence"];
export type PMSchedule = components["schemas"]["PMSchedule"];
export type InspectionRoute = components["schemas"]["InspectionRoute"];
export type InspectionRouteInput = components["schemas"]["InspectionRouteRequest"];
export type TemplatePmPlan = components["schemas"]["TemplatePmPlan"];
export type TemplatePmPlanInput = components["schemas"]["TemplatePmPlanRequest"];

export function useForecast(site: string | null, start: string | null) {
  return useQuery({
    queryKey: [...key, "forecast", site ?? "all", start ?? "default"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/pm-plans/forecast/", {
        params: { query: { site: site ?? undefined, start: start ?? undefined } },
      });
      if (error || !data) throw error ?? fail("Prévisionnel indisponible");
      return data;
    },
  });
}

export function usePlanSchedule(id: string) {
  return useQuery({
    queryKey: [...key, "schedule", id],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/pm-plans/{id}/schedule/", {
        params: { path: { id } },
      });
      if (error || !data) throw error ?? fail("Échéancier indisponible");
      return data;
    },
  });
}

export function useSiteMachines(site: string) {
  return useQuery({
    queryKey: ["assets", "machines", site],
    enabled: Boolean(site),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/assets/", {
        params: { query: { site, node_type: "MACHINE", page_size: 200 } as never },
      });
      if (error || !data) throw error ?? fail("Machines indisponibles");
      return data.results;
    },
  });
}

export function useRoutes(site: string | null) {
  return useQuery({
    queryKey: [...key, "routes", site ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inspection-routes/", {
        params: { query: { site: site ?? undefined, page_size: 200 } },
      });
      if (error || !data) throw error ?? fail("Routes indisponibles");
      return data.results;
    },
  });
}

export function useSaveRoute() {
  return useInvalidating(async ({ id, body }: { id?: string; body: InspectionRouteInput }) => {
    const { data, error } = id
      ? await api.PATCH("/api/v1/inspection-routes/{id}/", { params: { path: { id } }, body })
      : await api.POST("/api/v1/inspection-routes/", { body });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useTemplatePmPlans(templateId: string) {
  return useQuery({
    queryKey: [...key, "template", templateId],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/machine-templates/{template_pk}/pm-plans/", {
        params: { path: { template_pk: templateId } },
      });
      if (error || !data) throw error ?? fail("Plans du modèle indisponibles");
      return data;
    },
  });
}

export function useAddTemplatePmPlan(templateId: string) {
  return useInvalidating(async (body: TemplatePmPlanInput) => {
    const { data, error } = await api.POST("/api/v1/machine-templates/{template_pk}/pm-plans/", {
      params: { path: { template_pk: templateId } },
      body,
    });
    if (error || !data) throw error ?? fail("Enregistrement impossible");
    return data;
  });
}

export function useDeleteTemplatePmPlan(templateId: string) {
  return useInvalidating(async (id: string) => {
    const { error } = await api.DELETE("/api/v1/machine-templates/{template_pk}/pm-plans/{id}/", {
      params: { path: { template_pk: templateId, id } },
    });
    if (error) throw error;
  });
}
