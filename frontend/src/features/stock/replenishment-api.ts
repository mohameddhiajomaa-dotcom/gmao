import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { stockKeys } from "./api";

export type Replenishment = components["schemas"]["Replenishment"];
export type ReplenishmentProposal = components["schemas"]["Proposal"];
export type ReplenishmentNeed = components["schemas"]["Need"];
export type ForceValues = components["schemas"]["PatchedForceRequest"];
export type ProposalRow = components["schemas"]["ProposalRow"];
export type ProposalReason = components["schemas"]["ReasonEnum"];
export type SupplyRisks = components["schemas"]["SupplyRisks"];
export type RiskRow = components["schemas"]["RiskRow"];
export type Packaging = components["schemas"]["Packaging"];
export type ReplenishmentSettings = components["schemas"]["ReplenishmentSettings"];
export type ReplenishmentSettingsInput = components["schemas"]["ReplenishmentSettingsRequest"];

export const REASONS: ProposalReason[] = [
  "SAFETY_STOCK",
  "REORDER_POINT",
  "CALENDAR",
  "JUST_IN_TIME",
  "ON_DEMAND",
];

export const replenishmentKeys = {
  all: ["replenishment"] as const,
  line: (id: string) => ["replenishment", "line", id] as const,
  proposals: (params: ProposalParams) => ["replenishment", "proposals", params] as const,
  risks: () => ["supply-risks"] as const,
  settings: () => ["replenishment", "settings"] as const,
};

export function useReplenishment(lineId: string) {
  return useQuery({
    queryKey: replenishmentKeys.line(lineId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/stock/{id}/replenishment/", {
        params: { path: { id: lineId } },
      });
      if (error || !data) throw error ?? new Error("Seuils indisponibles");
      return data;
    },
  });
}

/** Recalculer, appliquer la proposition ou forcer ses valeurs ; l'erreur garde ses champs. */
export function useReplenishmentAction(lineId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (
      action: { kind: "recompute" } | { kind: "apply" } | { kind: "force"; values: ForceValues },
    ) => {
      const path = { params: { path: { id: lineId } } };
      if (action.kind === "force") {
        const { data, error } = await api.PATCH("/api/v1/stock/{id}/replenishment/", {
          ...path,
          body: action.values,
        });
        if (error || !data) throw error ?? new Error("Action impossible");
        return data;
      }
      const { data, error } =
        action.kind === "apply"
          ? await api.POST("/api/v1/stock/{id}/replenishment/apply/", path)
          : await api.POST("/api/v1/stock/{id}/replenishment/recompute/", path);
      if (error || !data) throw error ?? new Error("Action impossible");
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(replenishmentKeys.line(lineId), data);
      void queryClient.invalidateQueries({ queryKey: stockKeys.all });
    },
  });
}

export type ProposalParams = { site?: string; warehouse?: string };

export function useProposals(params: ProposalParams) {
  return useQuery({
    queryKey: replenishmentKeys.proposals(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/replenishment/proposals/", {
        params: {
          query: { site: params.site || undefined, warehouse: params.warehouse || undefined },
        },
      });
      if (error || !data) throw error ?? new Error("Propositions indisponibles");
      return data;
    },
  });
}

export function useCreateRequests() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (keys: string[]) => {
      const { data, error } = await api.POST("/api/v1/replenishment/proposals/create-requests/", {
        body: { keys },
      });
      if (error || !data) throw error ?? new Error("DA impossibles");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: replenishmentKeys.all });
      void queryClient.invalidateQueries({ queryKey: ["purchase-requests"] });
    },
  });
}

export function useSupplyRisks() {
  return useQuery({
    queryKey: replenishmentKeys.risks(),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/supply-risks/");
      if (error || !data) throw error ?? new Error("Risques indisponibles");
      return data;
    },
  });
}

export function useReplenishmentSettings() {
  return useQuery({
    queryKey: replenishmentKeys.settings(),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/replenishment/settings/");
      if (error || !data) throw error ?? new Error("Paramètres indisponibles");
      return data;
    },
  });
}

export function useSaveReplenishmentSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ReplenishmentSettingsInput) => {
      const { data, error } = await api.PUT("/api/v1/replenishment/settings/", { body });
      if (error || !data) throw error ?? new Error("Paramètres non enregistrés");
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(replenishmentKeys.settings(), data);
      void queryClient.invalidateQueries({ queryKey: replenishmentKeys.all });
    },
  });
}
