import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { purchasingKeys } from "./api";

export type FollowUp = components["schemas"]["FollowUp"];
export type FollowUpInput = components["schemas"]["FollowUpRequest"];
export type FollowUpEvent = components["schemas"]["FollowUpEventEnum"];
export type FollowUpChannel = components["schemas"]["FollowUpChannelEnum"];
export type LineTrackingStatus = components["schemas"]["LineTrackingStatusEnum"];
export type Shipment = components["schemas"]["Shipment"];
export type ShipmentInput = components["schemas"]["ShipmentRequest"];
export type ShipmentPatch = components["schemas"]["PatchedShipmentRequest"];
export type ShipmentStatus = components["schemas"]["ShipmentStatusEnum"];
export type TransportMode = components["schemas"]["TransportModeEnum"];
export type CustomsStatus = components["schemas"]["CustomsStatusEnum"];
export type TrackedLine = components["schemas"]["TrackedLine"];
export type ConfirmInput = components["schemas"]["ConfirmRequest"];

const invalidate = (queryClient: ReturnType<typeof useQueryClient>) =>
  queryClient.invalidateQueries({ queryKey: purchasingKeys.all });

/* Accusé de réception, report, relance */

export function useConfirmOrder(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ConfirmInput) => {
      const { data, error } = await api.POST("/api/v1/purchase-orders/{id}/confirm/", {
        params: { path: { id: orderId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Accusé de réception refusé");
      return data;
    },
    onSuccess: () => invalidate(queryClient),
  });
}

export function useRescheduleLine(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      lineId,
      body,
    }: {
      lineId: string;
      body: { new_promised_on: string; reason: string };
    }) => {
      const { data, error } = await api.POST(
        "/api/v1/purchase-orders/{order_pk}/lines/{id}/reschedule/",
        { params: { path: { order_pk: orderId, id: lineId } }, body },
      );
      if (error || !data) throw error ?? new Error("Report refusé");
      return data;
    },
    onSuccess: () => invalidate(queryClient),
  });
}

export function useRemindOrder(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (comment: string) => {
      const { data, error } = await api.POST("/api/v1/purchase-orders/{id}/remind/", {
        params: { path: { id: orderId } },
        body: { comment },
      });
      if (error || !data) throw error ?? new Error("Relance refusée");
      return data;
    },
    onSuccess: () => invalidate(queryClient),
  });
}

/* Journal de suivi */

export function useFollowUps(orderId: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "follow-ups", orderId] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-orders/{order_pk}/follow-ups/", {
        params: { path: { order_pk: orderId } },
      });
      if (error || !data) throw error ?? new Error("Journal indisponible");
      return data;
    },
  });
}

export function useAddFollowUp(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: FollowUpInput) => {
      const { data, error } = await api.POST("/api/v1/purchase-orders/{order_pk}/follow-ups/", {
        params: { path: { order_pk: orderId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Échange non noté");
      return data;
    },
    onSuccess: () => invalidate(queryClient),
  });
}

/* Expéditions */

export function useShipments(orderId: string) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "shipments", orderId] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/purchase-orders/{order_pk}/shipments/", {
        params: { path: { order_pk: orderId } },
      });
      if (error || !data) throw error ?? new Error("Expéditions indisponibles");
      return data;
    },
  });
}

export function useShipmentActions(orderId: string) {
  const queryClient = useQueryClient();
  const changed = () => invalidate(queryClient);
  const announce = useMutation({
    mutationFn: async (body: ShipmentInput) => {
      const { data, error } = await api.POST("/api/v1/purchase-orders/{order_pk}/shipments/", {
        params: { path: { order_pk: orderId } },
        body,
      });
      if (error || !data) throw error ?? new Error("Expédition non annoncée");
      return data;
    },
    onSuccess: changed,
  });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: string; body: ShipmentPatch }) => {
      const { data, error } = await api.PATCH(
        "/api/v1/purchase-orders/{order_pk}/shipments/{id}/",
        { params: { path: { order_pk: orderId, id } }, body },
      );
      if (error || !data) throw error ?? new Error("Expédition non enregistrée");
      return data;
    },
    onSuccess: changed,
  });
  const cancel = useMutation({
    mutationFn: async (id: string) => {
      const { data, error } = await api.POST(
        "/api/v1/purchase-orders/{order_pk}/shipments/{id}/cancel/",
        { params: { path: { order_pk: orderId, id } } },
      );
      if (error || !data) throw error ?? new Error("Expédition non annulée");
      return data;
    },
    onSuccess: changed,
  });
  return { announce, update, cancel };
}

/* Suivi de tous les fournisseurs */

export type TrackingParams = {
  page?: number;
  supplier?: string;
  tracking_status?: LineTrackingStatus | "";
  late?: boolean;
  at_risk?: boolean;
  expected_before?: string;
  site?: string;
  warehouse?: string;
};

export function useOrderTracking(params: TrackingParams) {
  return useQuery({
    queryKey: [...purchasingKeys.all, "tracking", params] as const,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/order-tracking/", {
        params: {
          query: {
            page: params.page,
            supplier: params.supplier || undefined,
            tracking_status: params.tracking_status || undefined,
            late: params.late || undefined,
            at_risk: params.at_risk || undefined,
            expected_before: params.expected_before || undefined,
            site: params.site || undefined,
            warehouse: params.warehouse || undefined,
          },
        },
      });
      if (error || !data) throw error ?? new Error("Suivi indisponible");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}
